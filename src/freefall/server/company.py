"""Apollo is never silent while it works.

"He needs to always give a feedback, so that the user doesn't feel like it's
lagging or bugged" (user report). While a request is being worked on: a word
soon, then news: where he looks, how long it takes, what the user can do. The
lines are written here: a model asked for them would slow down the
very work they are about. Every fact in one is looked up, never guessed.

Silent when asleep, while a question waits for its answer and while the user
speaks. These words are not part of the conversation (recollect.py)."""

from __future__ import annotations

import asyncio
import json
import random
import re
import time
from collections import deque
from pathlib import Path

FIRST_S = 2.6  # most requests are done by then
NEXT_S = (6.0, 9.0, 12.0, 15.0, 20.0)  # after each word, longer every time; then the last one
_I = re.I

_FRENCH = re.compile(r"\b(?:le|la|les|une?|des|du|est|je|tu|moi|mon|ma|dans|sur|pour|avec|ouvre|ferme|mets|[ée]cris|cherche|peux|s'il|qu'est|c'est|fais|va)\b|[éèêàçùœ]", _I)

# News and nothing else: what he does, in which program, for how long, and what
# to do about it. "I haven't fallen asleep", "No, I'm not frozen" and "taking
# its time. So am I" came 20 times in ten minutes, the same ones again (the
# user's test of 0.4.4, 2026-12-23).
LINES = {
    "en": {
        "new": ["Looking at {app}.", "Let me look at {app}."],
        "plan": ["Looking for it in {app}.", "Looking at {app} for that."],
        "known": ["You showed me this one. Doing it now."],
        "write": ["Writing it.", "Finding the words."],
        "read": ["Reading it.", "Reading the page."],
        "chat": ["Let me think.", "Thinking about it."],
        "do": ["On it.", "Doing it now."],
        "still": ["Still on it: {t} seconds so far.", "{t} seconds, not done yet."],
        "steps": ["{n} steps done, {t} seconds so far.", "Step {n} is done. Going on."],
        "app": ["Still looking in {app}: {t} seconds.", "Not found in {app} yet. {t} seconds."],
        "long": ["This is hard for me: {t} seconds. Say stop, or put the pointer on it and say “click on this”.", "{t} seconds. If you show me once, I remember it: put the pointer on it and say “click on this”."],
        "joke": [
            "I'd go faster, but your graphics card asked me to be gentle.",
            "I'm not slow. I'm building suspense.",
            "If I were any slower, I'd be a Windows update.",
            "I asked the loading bar for advice. It's still thinking.",
            "Somewhere, a robot vacuum is doing better than me. Not for long.",
            "I think with one graphics card. You have a whole brain. Unfair.",
        ],
    },
    "fr": {
        "new": ["Je regarde {app}."],
        "plan": ["Je cherche ça dans {app}.", "Je regarde dans {app}."],
        "known": ["Tu me l'as montré. Je le fais."],
        "write": ["J'écris.", "Je cherche les mots."],
        "read": ["Je lis.", "Je lis la page."],
        "chat": ["Je réfléchis.", "Laisse-moi réfléchir."],
        "do": ["Je m'en occupe.", "Je le fais."],
        "still": ["J'y suis encore : {t} secondes.", "{t} secondes, ce n'est pas fini."],
        "steps": ["{n} étapes de faites, {t} secondes."],
        "app": ["Je cherche encore dans {app} : {t} secondes.", "Pas encore trouvé dans {app}. {t} secondes."],
        "long": ["C'est difficile pour moi : {t} secondes. Dis stop, ou mets le pointeur dessus et dis « clique ici »."],
        "joke": ["Je ne suis pas lent, je crée du suspense.", "Encore plus lent, et je serais une mise à jour Windows.", "J'ai demandé conseil à la barre de chargement. Elle réfléchit encore."],
    },
}
JOKE_S = 600.0  # one at most in ten minutes, and none twice in a session

_lately: deque[str] = deque(maxlen=24)

_LESS = re.compile(
    r"(?:(?:please|can you|could you|you can) )*(?:(?:stop|no more|quit|enough)(?: with)?(?: making| telling| saying| the| your)* (?:jokes?|joking|comments?|commenting|chatting|chit ?chat)(?: while you work)?|(?:be quiet|talk less|don'?t talk|stop talking|shut up|be silent) while (?:you(?:'re| are)? )?work(?:ing)?|arr[êe]te (?:tes|les|avec tes) blagues)(?: please| now)*",
    _I,
)
_MORE = re.compile(r"(?:(?:please|can you|could you|you can) )*(?:(?:make|tell|start) (?:the )?jokes? again|joke again|(?:you can )?(?:talk|chat) while you work(?:ing)?(?: again)?|refais des blagues)(?: please| now)*", _I)


def asks(phrase: str) -> str | None:
    """"less" for "stop joking while you work", "more" to have it back."""
    return "less" if _LESS.fullmatch(phrase) else "more" if _MORE.fullmatch(phrase) else None


def _file(cfg) -> Path | None:
    base = getattr(cfg, "data_dir", None)
    return Path(base).expanduser() / "manner.json" if base else None


def plain(cfg) -> bool:
    """The user wants the updates without the jokes."""
    try:
        return json.loads(_file(cfg).read_text("utf-8")).get("jokes") is False
    except (OSError, ValueError, AttributeError):
        return False


def choose(cfg, jokes: bool) -> bool:
    path = _file(cfg)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"jokes": jokes}), "utf-8")
        return True
    except (OSError, AttributeError):
        return False


_joked: list = [float("-inf")]  # when, and which were told


def _called(app: str) -> str:
    """The name people have for it: "Looking at Paint", not "at Mspaint"."""
    from .windows_tasks import product

    return product(app.removesuffix(".exe")) or app


def line(kind: str, said: int, *, french=False, app="", steps=0, seconds=0, jokes=True, pick=random.choice) -> str:
    """The next thing to say: `said` words were said about this request already."""
    lines = LINES["fr" if french else "en"]
    if said == 0:
        kinds = [kind if app or kind not in ("new", "plan") else "do"]
    elif said == 1:
        kinds = ["steps" if steps > 1 else "app" if app and kind in ("new", "plan") else "still"]
    else:
        kinds = ["long"]
        jests = [t for t in lines["joke"] if t not in _joked]
        if jokes and jests and said == 3 and time.monotonic() - _joked[0] > JOKE_S:
            _joked[0] = time.monotonic()
            _joked.append(pick(jests))
            return _joked[-1]
        if said > 3:
            kinds = ["still", "app"] if app else ["still"]
    choices = [t for k in kinds for t in lines[k]]
    chosen = pick([t for t in choices if t not in list(_lately)[-3:]] or choices)
    _lately.append(chosen)
    return chosen.format(n=steps, app=app, t=round(seconds))


def _kind(s) -> str:
    if s.current in s.taught_runs:
        return "known"
    if getattr(s, "reads", False):
        return "read"
    if s.writing:
        return "write"
    if s.planning is not None:
        return "new" if s.unknown else "plan"
    return "chat" if s.thinking_aloud else "do"


_FAILED = re.compile(r"I (?:could not|couldn't|can't|cannot|did not|didn't|tried)\b|I clicked .* but|nothing (?:on the screen )?(?:changed|moved)|There is no", _I)


def so_far(step: str, french: bool) -> str:
    """A step that failed is not read out with its reason: another way is
    tried, and only the end counts."""
    if _FAILED.match(step):
        return "Ça n'a pas marché, j'essaie autrement." if french else "That didn't work. I'm trying another way."
    return f"{step} {'Je continue.' if french else 'Going on.'}"


def may_speak(s) -> bool:
    listener = s.listener
    return bool(
        s.owner
        and s.platform == "windows"
        and s.turn_busy()
        and not s.stopping
        and s.question is None
        and s.confirming is None
        and not (listener is not None and (listener.asleep or listener.speaking))
    )


async def keep(s) -> None:
    """Runs as long as the session does."""
    about, since, said = None, 0.0, 0
    while True:
        await asyncio.sleep(0.2)
        now = time.monotonic()
        if not s.turn_busy():
            about = None
            continue
        if about != s.current:
            about, since, said = s.current, now, 0
        # Its own words count too: an answer is feedback enough for a while.
        quiet = now - max(since, s.spoke_at)
        if quiet < (FIRST_S if said == 0 else NEXT_S[min(said - 1, len(NEXT_S) - 1)]) or not may_speak(s):
            continue
        step, s.latest = getattr(s, "latest", ""), ""
        # What it just did says more than any remark.
        words = so_far(step, s.french) if step else line(
            _kind(s), said, french=s.french, app=_called(str(s.front_app() or ""))[:40], seconds=now - since,
            steps=len(getattr(s.planning, "confirmed", None) or []), jokes=not plain(s.cfg),
        )  # fmt: skip
        said += 1
        try:
            await s.aside(words)
        except Exception:
            return  # the app is gone
