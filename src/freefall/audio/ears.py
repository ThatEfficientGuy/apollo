"""Listening with every speech model that is on this computer.

The small Whisper alone wrote "Close this gun" for Discord, "Openstein" for
Open Steam and once a sentence in Japanese (user report), while the user had
chosen the large one: it was left out because it takes a second and a half.
Here the small one, told which names may be said, and Parakeet, which takes a
tenth of a second, both listen. What they agree on, or what is a plain command,
is done at once. When they do not, the large one listens too. What the others
heard goes along with the text: it often holds the name that was meant."""

from __future__ import annotations

import asyncio
import difflib
import re
import sys
import threading
import unicodedata
from collections.abc import Callable, Iterable

from . import local_speech
from .local_speech import MODELS, RATE, LocalSpeechError, problem

QUICK, SECOND, BEST = "whisper:small", "parakeet:v3", "whisper:turbo"
_loaded: dict[str, local_speech.Model] = {}
_locks: dict[str, threading.Lock] = {spec: threading.Lock() for spec in MODELS}
_NUMBERS = dict(zip("0 1 2 3 4 5 6 7 8 9".split(), "zero one two three four five six seven eight nine".split()))


def kept(spec: str) -> local_speech.Model | None:
    return _loaded.get(spec)


def model(spec: str) -> local_speech.Model:
    """The model, kept for the next sentence. Called with its lock held."""
    if (m := _loaded.get(spec)) is None:
        if why := problem(spec):
            raise LocalSpeechError(why)
        same = local_speech._model
        m = _loaded[spec] = same if same is not None and same.spec == spec else local_speech.Model(spec)
    return m


def forget() -> None:
    _loaded.clear()


def spoken() -> tuple[str, ...]:
    """The languages of this user, the first one first: Windows' own list.
    () when it is not known: the model guesses then."""
    if sys.platform != "win32":
        return ()
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\International\User Profile") as key:
            tags = winreg.QueryValueEx(key, "Languages")[0]
    except OSError:
        return ()
    return tuple(dict.fromkeys(str(t).split("-")[0].lower() for t in tags))[:3]


def plain(text: str) -> str:
    s = unicodedata.normalize("NFKD", text.casefold())
    words = re.findall(r"[^\W_]+", "".join(c for c in s if not unicodedata.combining(c)))
    return " ".join(_NUMBERS.get(w, w) for w in words)


def alike(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, plain(a).replace(" ", ""), plain(b).replace(" ", ""), autojunk=False).ratio()


def repeats(text: str, words: str) -> bool:
    """Noise makes a model write its word list back."""
    said = plain(text).split()
    known = set(plain(words).split())
    return len(said) >= 4 and text.count(",") >= 2 and sum(w in known for w in said) >= 0.8 * len(said)


class Ears:
    """Speech-to-text for listening (the STT protocol). `names`: what may be
    said now; `clear`: whether a text is a plain command by itself; `written`:
    the end of the text that is being dictated, None when none is."""

    AGREE = 0.86  # nearly the same letters: one of them only spells it better
    UNSURE = -0.45  # below, the other language of the user is tried as well

    def __init__(self, spec: str, language: str = "", names: Callable[[], Iterable[str]] = tuple, clear: Callable[[str], bool] = lambda text: False, written: Callable[[], str | None] = lambda: None, certain: Callable[[str], bool] = lambda text: False):
        self.name = spec
        self.certain = certain
        self.language_hint = language
        self.names, self.clear, self.written = names, clear, written
        self.languages = (language,) if language else spoken()
        self.others: tuple[str, ...] = ()  # what else the last sentence may have been
        self.quick = QUICK if problem(QUICK) is None else spec
        self.second = SECOND if problem(SECOND) is None and SECOND != self.quick else ""
        self.best = BEST if spec == BEST and problem(BEST) is None and self.quick != BEST else ""

    def prompt(self) -> str:
        kept, room = [], 230
        for name in self.names():
            name = " ".join(str(name).split())
            if 2 < len(name) <= 28 and name.isprintable() and name.casefold() not in (k.casefold() for k in kept):
                room -= len(name) + 2
                if room < 0:
                    break
                kept.append(name)
        return " " + ", ".join(kept[::-1]) + "." if kept else ""  # the likeliest last: it counts most

    def hear(self, spec: str, pcm: bytes, rate: int, prompt: str) -> tuple[str, float]:
        """(the text, how sure the model is: a log probability, 0 when unknown)."""
        with _locks[spec]:
            m = model(spec)
            wave = m.wave(pcm, rate)
            if len(wave) < RATE // 10:
                return "", 0.0
            if not hasattr(m, "guided") or not spec.startswith("whisper"):
                return m.transcribe(pcm, rate, self.language_hint), 0.0
            text, sure, again = m.guided(wave, prompt, self.languages, self.UNSURE)
            if prompt and repeats(text, prompt):
                text, sure, again = m.guided(wave, "", self.languages, self.UNSURE)
            return text, sure

    async def warm(self) -> None:
        def load(spec):
            with _locks[spec]:
                model(spec)

        for spec in filter(None, (self.quick, self.second, self.best)):
            await asyncio.to_thread(load, spec)

    async def transcribe(self, pcm: bytes, rate: int) -> str:
        if (before := self.written()) is not None:
            # Whole sentences, not commands: the best ear alone, which knows
            # what was written before.
            self.others = ()
            return (await asyncio.to_thread(self.hear, self.best or self.quick, pcm, rate, before))[0]
        prompt = self.prompt()
        jobs = [asyncio.create_task(asyncio.to_thread(self.hear, self.quick, pcm, rate, prompt))]
        if self.second:
            jobs.append(asyncio.create_task(asyncio.to_thread(self.hear, self.second, pcm, rate, "")))
            # 0.1 s against 0.7 s: a harmless plain command with a name that is
            # really there needs no second opinion.
            fast = await jobs[1]
            if fast[0] and self.certain(fast[0]):
                jobs[0].add_done_callback(lambda job: job.cancelled() or job.exception())  # it ends by itself
                self.others = ()
                return fast[0]
        (first, sure), *rest = await asyncio.gather(*jobs)
        second = rest[0][0] if rest else ""
        self.others = tuple(t for t in (second,) if t and plain(t) != plain(first))
        if not second or not first or self.clear(first):
            return first or second
        if alike(first, second) >= self.AGREE:
            return first
        if self.clear(second):
            self.others = (first,)
            return second
        if not self.best:
            return first
        best, _ = await asyncio.to_thread(self.hear, self.best, pcm, rate, prompt)
        if not best:
            return first
        self.others = tuple(dict.fromkeys(t for t in (first, second) if plain(t) != plain(best)))
        return best
