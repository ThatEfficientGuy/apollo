"""Continuous listening for app clients (`listen.start` / `listen.stop`).

The microphone streams to the brain as PCM16 media (kind 2). The voice
pipeline (audio/voice.py) finds each utterance with its VAD, transcribes it
with the configured speech-to-text, and asks whether it was meant for the
assistant (`addressed_to_agent`) before anything happens:

- meant for it and nothing running: a new task, as if typed;
- meant for it while a task runs: a request of its own waits its turn and runs
  next; a correction like "no, the other one" goes to the running task; "stop"
  stops it all, as Esc twice;
- cut by a pause ("open the conversation called..."): kept for a moment and
  joined to what comes next;
- not meant for it (talking to someone, a call, thinking aloud): reported
  and dropped.

The words decide most of it at once (cues.py); the judge gets only what they
leave open, and a doubtful or risky request is asked about in words first.

Only with speech-to-text on this computer: a hosted one would receive every
conversation in the room. With a planner on this computer, the same model
judges the speech (`structured:<planner>`), so nothing leaves the computer.
"Freefall" is optional. Said to it by name, a request is not judged at all,
and anything else gets an answer in words. When the judge cannot say, or
fails, the user is asked: a request is never dropped in silence.
"""

from __future__ import annotations

import asyncio
import re
import sys
import time
from collections import deque
from contextlib import suppress

from ..audio import local_speech
from ..audio.ears import Ears
from ..audio.stt import make_stt, voice_stays_local
from ..commands import element_name, element_role
from ..audio.utterance import clean_transcript, is_stop
from ..audio.voice import VoicePipeline
from ..config import _is_loopback, split_spec
from ..decide import get_decider
from ..decide.base import Answer
from ..decide.base import Question as Asked
from ..decide.structured import StructuredDecider
from .. import instant
from ..instant import Intent
from ..providers.base import Message
from . import boxes, closing, corrections, cues, dictation, drafts, everyday, here, hints, lesson, marks, misheard, noting, quick, recollect, rewrite, sight, taught, wording
from .questions import Half, Question, is_no

# The Windows client batches microphone callbacks, so a wire packet can
# contain up to 500 ms. VAD pre-roll and the queue both count frames.
SAMPLE_RATE = 24_000
FRAME_MS = 20
FRAME_BYTES = SAMPLE_RATE * 2 * FRAME_MS // 1000  # mono PCM16
QUEUE_CHUNKS = 30_000 // FRAME_MS
# The fast small Whisper, used for listening when it is downloaded.
FAST_STT = "whisper:small"
# After Freefall was spoken to, or did what it was asked, what is said without
# its name is still for it.
ATTENTIVE_S = 60.0
# So many sentences in a row that only the conversation made for it: a video
# or a call may have taken over. Then the judge is asked again.
LOOSE = 5
_STATUS = re.compile(
    r"^(?:(?:okay|ok|so|hey|and|but)[,\s]+)*(?:what are you doing|what's (?:going on|happening|taking so long)|are you (?:done|finished|still (?:working|there|doing it|on it)|working(?: on it)?|doing it|stuck)|is it (?:done|finished|ready)|did you (?:do|finish) (?:it|that)|how long|tu fais quoi|c'est (?:fait|fini)|t'as fini|tu as fini)\b[^,]{0,25}$",
    re.I,
)
# These wait for the second ear, however clear they sound.
_ENDS_SOMETHING = re.compile(r"\b(?:close|quit|exit|kill|end|leave|stop listening|turn (?:it |the \w+ )?off|clear|discard|cut|replace|write|type|say|ferme[rz]?|quitte[rz]?|termine|[ée]cris|tape|remplace|coupe)\b", re.I)
_MEDIA = re.compile(r"\b(?:play|watch|listen to|resume|unpause|joue|regarde|[ée]coute|video|vid[ée]o|song|music|musique|movie|film|podcast|twitch|netflix)\b", re.I)
# How long half a sentence waits for its other half, and how long a finished
# request may still be completed ("open the settings" ... "in Discord").
HOLD_S = 2.2
RULE_S = 6.0  # for something to remember: said slowly, a part at a time
COMPLETES_S = 7.0
WORDS_S = 4.0  # the longest wait for the words of speech that has ended
TAKES_S = 0.4  # what he does may end by itself; then the new order takes over
SHORT_S = 2.5  # opening a program and such: that ends soon
WAITING_S = 120.0  # a request that waited longer is not run any more
JUDGE_S = 4.0  # inside the pipeline's own 5 s, so a stall still leads to a question
# Speech recognition can lose apostrophes and punctuation. In Listen mode,
# reject common indirect or negated requests even when the model is confident.
_INDIRECT = re.compile(
    r"\b(?:don['’]?t|do not|never|shouldn['’]?t|please not|not now|said|says|told|asked|quoted)\b",
    re.I,
)
# Only exempt a quoted search or dictation payload when it is the
# entire object. A second instruction must still be checked.
_LITERAL_REQUEST = re.compile(
    r'(?:please[,\s]+)?(?:type|write|search for|look up|find)\s+(?:"[^"]+"|“[^”]+”)[.!?]?',
    re.I,
)
_OTHER_ADDRESSEE = re.compile(
    r"^(?:hey[,\s]+)?(?!(?:hey|please|okay|ok|now|then|can|could|will|would|wouldn['’]?t)\b)"
    r"[\w'-]+(?:\s*,\s*|\s+)(?:(?:can|could|will|would)\s+you\b|please\b)"
    r"|^(?:hey[,\s]+)?(?!(?:hey|please|okay|ok|now|then|yes)\b)[\w'-]+,\s*"
    r"(?:open|close|click|type|scroll|search|play|move|switch|write|go)\b",
    re.I,
)
LOCAL_PLANNERS = {"ollama", "lmstudio"}
# The stock addressed_to_agent question suits push to talk, where the user
# already chose to speak to the assistant. With the microphone always on it
# let small talk through: Qwen3.5 9B took "Yeah I'll call you back later" and
# "No no, I told him to come at eight" as requests (7/10).
ALWAYS_ON = Asked(
    name="addressed_to_agent",
    kind="predicate",
    instructions=(
        "A microphone is always on next to a person at their computer. Is the latest speech an instruction for "
        "the computer assistant to do something on this computer right now (open, close, click, type, scroll, "
        "search, play, move or switch a window, write, go to a site)? Answer false for: talking to other people "
        "or on a call, quoted or negated commands, thinking aloud, describing the past, filler, and "
        "anything that is not a request to operate the computer. When unsure, answer false."
    ),
)


_ONE_WORD = """You hear every sentence spoken in a room with a computer. Someone there gives spoken commands to the computer's assistant, and also talks to people, on calls, thinks aloud, and plays videos.
For each sentence, reply with one word:
yes = a command or question for the computer's assistant
no = anything else: talking to a person, thinking aloud, telling a story, a video, a remark
maybe = it could well be either

put the browser on the left side -> yes
pass me that plate -> no
rewind ten seconds -> yes
she told me to open it yesterday -> no
baisse un peu la musique -> yes
tu viens ce soir ? -> no
what does this message mean -> yes
in this video I will show you how to close a file -> no
rename that file to budget -> yes
I want you to go in the general chat -> yes
write a little story in this conversation -> yes
I want you to come home early -> no
come here for a second -> no
affiche mes téléchargements -> yes
this game is hard -> no
open it -> maybe
look at that -> maybe"""
_JUST_NOW = """
The person was giving the assistant commands a moment ago. Their last one was: "{last}".
Feedback, corrections and questions about that are for the assistant: yes."""


def asks_for_help(text: str) -> bool:
    """"What can you do in FreeCAD?" is for him; it was taken for talk twice
    (user, 2026-12-24)."""
    asks = hints.understood(text)
    return asks is not None and asks[0] == "show" and bool(asks[1])


class OneWord:
    """Asks a small local model for one word. The JSON form of the other
    judge is too much for it: Qwen3.5 9B named its answer "false" or left the
    number out for one sentence in ten, and refused plain requests."""

    WORDS = {"yes": 0.97, "maybe": 0.5, "no": 0.0}

    def __init__(self, provider, last=lambda: ""):
        self.provider = provider
        self.last = last  # what Freefall was asked a moment ago, "" when nothing
        self.name = f"one-word:{provider.name}"

    async def decide(self, questions, *, text="", images=(), state=None):
        # One line, so that what was said cannot add an example of its own.
        said = " ".join(text.replace("->", " ").split())[:400]
        before = " ".join(self.last().replace("->", " ").replace('"', "").split())[:120]
        system = _ONE_WORD + (_JUST_NOW.format(last=before) if before else "")
        messages = [Message("system", system), Message("user", f"{said} ->")]
        reply = "".join([c async for c in self.provider.stream(messages, max_tokens=4)])
        word = re.sub(r"[^a-z]", "", (reply.casefold().split() or [""])[0])
        if word not in self.WORDS:
            raise ValueError("The judge did not answer yes or no")
        return [Answer(q.name, q.kind, probability=self.WORDS[word], backend=self.name) for q in questions]


def listen_stt_spec(cfg) -> str:
    """The speech-to-text for listening: the fast small model when it is on
    this computer and the user's own pick is the slower local Whisper."""
    if cfg.stt == "whisper:turbo" and local_speech.installed(FAST_STT):
        return FAST_STT
    return cfg.stt


def listen_decider_spec(cfg) -> str:
    """Never forward room conversation to a hosted judge."""
    from urllib.parse import urlsplit

    vendor = split_spec(cfg.provider)[0]
    if vendor in LOCAL_PLANNERS or vendor == "openai-compatible":
        if not _is_loopback(urlsplit(cfg.base_url(vendor)).hostname):
            raise ValueError("continuous listening requires a local model endpoint")
        return f"structured:{cfg.provider}"
    if cfg.decider in {"local", "heuristic", "none", "fake"}:
        return cfg.decider
    raise ValueError("continuous listening needs a local speech judge")


def request_text(text: str) -> str:
    """The words without Freefall's name, a misheard app name put right."""
    named, said = cues.called(text)
    if named and re.fullmatch(r"(?:right|rite)[\s.…,]*", said, re.I):
        return "Write"  # "Freefall, write..." and a pause
    return misheard.repair(cues.inside(said))


def _kind(text: str) -> str | None:
    from .windows_tasks import match

    intent = match(text)
    return intent.kind if intent else None


def not_for_us(text: str) -> bool:
    """Negated, reported, or said to somebody else by name."""
    indirect = _INDIRECT.search(text) and not _LITERAL_REQUEST.fullmatch(text)
    return bool(indirect or _OTHER_ADDRESSEE.match(text))


def _runs_directly(text: str) -> bool:
    """One exact request that needs no model: right after another one, "go on
    my library" is for it too (user report)."""
    from .windows_tasks import KINDS, match

    intent = match(text)
    return intent is not None and intent.kind in KINDS - {"ask", "chosen", "answered"} and not cues.RISKY.search(text)


def _answered_in_words(text: str) -> bool:
    """Its answer is text only: this route cannot act on the computer."""
    from .answers import TEXT_ONLY
    from .windows_tasks import match

    intent = match(text)
    return intent is not None and intent.kind in TEXT_ONLY


def on_a_text(text: str) -> bool:
    """"Shorter", "in French", "improve this prompt": about the text he and
    the user are writing. Nobody else in the room was told that."""
    return boxes.about(text) or marks.about(text) or dictation.starts(text) is not None or drafts.improves(text) or drafts.current() is not None and bool(drafts.change(text)) or bool(noting.noted()) and (noting.as_message(text) or noting.go_ahead(text))


class AddressedDecider:
    """Judge one finished utterance. Prior conversations can bias a new command."""

    # Between these the judge is not sure: the user is asked in words.
    DOUBT = (0.35, 0.7)

    def __init__(
        self, inner, *, chat=False, asking=lambda: None, attentive=lambda: False, called=lambda: False, asleep=None, busy=lambda: False, in_sight=None, playing=None
    ):
        self.playing = playing  # whether a video or music is heard: only then is it in doubt who speaks
        self.in_sight = in_sight  # whether the words name something on the screen
        self.busy = busy  # a task is running: "you're doing too many tabs" is about it
        self.asleep = asleep or (lambda text: None)  # while asleep: does this wake it?
        self.chat = chat
        self.called = called  # its name was just said on its own
        self.attentive = attentive
        self.asking = asking
        self.ours = lambda text: False  # taught by the user, or being taught (taught.py)
        self.doubtful = False
        self.talking = False  # taken for ours by the conversation, not by its words
        self.loose = 0
        self.inner = inner
        self.name = f"listen:{getattr(inner, 'name', 'decider')}"

    async def decide(self, questions, *, text="", images=(), state=None):
        def settled(p):
            return [Answer(q.name, q.kind, probability=p, backend="listen") for q in questions]

        self.doubtful = self.talking = False
        if (wakes := self.asleep(text)) is not None:
            return settled(1.0 if wakes else 0.0)
        named = cues.called(text)[0]
        text = request_text(text)
        question = self.asking()
        if is_stop(text) or (question is not None and question.answer(text) is not None):
            return settled(1.0)
        if self.chat and (Half.of(text) is not None or self.busy() and cues.complains(text)):
            return settled(1.0)
        if self.chat and (self.ours(text) or on_a_text(text)):
            self.loose = 0
            return settled(1.0)
        if self.chat and not not_for_us(text) and (shuts := closing.of_a_window(text)) is not None and shuts[0] in ("this", "other") and shuts[2]:
            self.loose = 0  # "Close this window." was taken for talk (user's test, 2026-12-23)
            return settled(1.0)
        whole = cues.said_before(text) if self.chat else text
        verdict, text = cues.classify(whole, not_for_us)
        if verdict == cues.REQUEST:
            self.loose = 0
            return settled(1.0)
        attentive = self.chat and (self.busy() or self.attentive()) and self.loose < LOOSE
        if self.chat and not _OTHER_ADDRESSEE.match(whole) and (cues.about_it(whole) or (attentive and cues.goes_on(whole))):
            # "So you did maximize it, then you clicked again", "not that one".
            self.talking = True
            # What it did or sees is said to nobody else: that never runs out.
            self.loose = 0 if cues.about_it(whole) else self.loose + 1
            return settled(1.0)
        if self.chat and not not_for_us(text) and (named or (verdict != cues.THINKING and self.called())):
            return settled(1.0)  # `addressed` answers in words what is no request
        if self.chat and self.playing is not None:
            # Nearly all of it is for Apollo; "go to sleep" is how the user
            # says that it is not (user's own rule).
            if not text or cues.only_filler(whole) or cues.elsewhere(whole) or _OTHER_ADDRESSEE.match(whole):
                return settled(0.0)
            if not await self.playing():
                self.talking, self.loose = True, 0
                return settled(1.0)
        if not text or verdict == cues.THINKING:
            return settled(0.0)
        if attentive and not cues.with_somebody(text) and (_answered_in_words(text) or _runs_directly(text)):
            self.loose += not _runs_directly(text)
            return settled(1.0)
        if attentive and not not_for_us(text) and cues.orders(text):
            self.loose += 1  # "Alright, move the character now.", right after another one
            return settled(1.0)
        if self.chat and self.in_sight is not None and cues.could_be_for_us(text) and not cues.room(text) and await self.in_sight(text):
            return settled(1.0)  # "go in Quiet Corner", with that chat in front
        questions = [ALWAYS_ON if q.name == ALWAYS_ON.name else q for q in questions]
        try:
            async with asyncio.timeout(JUDGE_S):
                answers = await self.inner.decide(questions, text=text, images=images, state=state)
            p = answers[0].probability if len(answers) == 1 else None
        except Exception:
            if not self.chat or not cues.could_be_for_us(text):
                raise
            p = None
        if self.chat and p is None and cues.could_be_for_us(text):
            self.doubtful = True
            return settled(0.5)
        if attentive and p is not None and self.DOUBT[0] <= p:
            self.talking = True
            self.loose += 1
            return settled(1.0)
        if self.chat and p is not None and self.DOUBT[0] <= p < self.DOUBT[1]:
            self.doubtful = True
            return settled(0.5)
        return answers


def agreement(first, second):
    """Cross-model check only. Never turn a secondary hypothesis into a request."""
    a, b = (re.sub(r"[\W_]", "", s.casefold()) for s in (first, second))
    if not a or not b:
        return "Unclear speech · please repeat"
    return "Recognizers agree" if a == b else "Recognizers disagree · check wording"


class CheckedSpeech:
    def __init__(self, primary, report):
        self.primary = primary
        self.name = primary.name
        self.report = report
        self.other = "parakeet:v3" if self.name == FAST_STT else FAST_STT
        self.model = None

    def compare(self, pcm, rate):
        if self.model is None:
            self.model = local_speech.Model(self.other)
        return self.model.transcribe(pcm, rate, self.primary.language_hint)

    async def transcribe(self, pcm, rate):
        text = await self.primary.transcribe(pcm, rate)
        if self.name in (FAST_STT, "parakeet:v3") and local_speech.installed(self.other):
            try:
                second = await asyncio.to_thread(self.compare, pcm, rate)
                message = agreement(text, second)
            except Exception:
                message = "Second recognizer unavailable"
        else:
            message = "One recognizer · confidence unavailable"
        await self.report(message)
        return text


# What no undo takes back, whatever program it is said in.
_FOR_GOOD = re.compile(r"\b(?:shut ?down|restart|reboot|log ?out|sign ?out|format|uninstall|files?|folders?|projects?|recycle bin|[ée]teins|red[ée]marre|d[ée]sinstalle|fichiers?|dossiers?|projets?|corbeille)\b", re.I)


def comes_back(session, text: str) -> bool:
    """It is done inside FreeCAD, Blender, Godot or Paint, as one step that
    "undo" takes back: "Do you want me to do this: “Okay, delete the phone
    stand.”?" was asked where doing it and saying "undo" is enough (user's
    test, 2026-12-23)."""
    from . import blender, freecad, godot, harm, painting

    if harm.asks("send", text) or _FOR_GOOD.search(text):
        return False
    try:
        return any(program.read(session, text) is not None for program in (freecad, painting, godot, blender))
    except (AttributeError, OSError):
        return False


class Listener:
    def __init__(self, session):
        self.s = session
        self.queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=QUEUE_CHUNKS)
        self.pending = b""
        self.task: asyncio.Task | None = None
        self.dropped = 0
        self.pipe: VoicePipeline | None = None
        self.signal = ""
        self.decider: AddressedDecider | None = None
        self.spoken_to = float("-inf")  # when Freefall was last spoken to
        self.called_at = float("-inf")  # when its name was said on its own
        # "Go to sleep": nothing heard is acted on, judged, shown or logged
        # until its name alone, "wake up", or the talk key.
        self.asleep = False
        self.passed_over = (float("-inf"), "")  # the last thing it took no notice of
        self.held = ""  # half a sentence, waiting for the rest
        self.half = (float("-inf"), "")  # half a rule it asked the rest of
        self.holding: asyncio.Task | None = None
        self.speaking = False
        self.unheard = float("-inf")  # speech ended then, and its words are still to come
        self.last = (float("-inf"), "")  # the last request, which a pause may have cut
        self.asked = ("", float("-inf"))  # what it asked "do you want me to do this" about, and when
        self._weighed = ("", 0.0)  # what he does now, and how long a new order lets it end
        self.waiting: deque[tuple[float, str, bool, bool]] = deque(maxlen=6)  # asked while it worked
        self.notes: noting.Notes | None = None  # "I'm going to say a prompt": all of it, until "that's it"
        self.asides: set[asyncio.Task] = set()
        self.lines: deque[str] = deque()  # dictated, not written yet
        self.scribe: asyncio.Task | None = None
        self.ears: Ears | None = None
        self.shown: list[str] = []  # names on the screen when the user began to speak
        self.glance: asyncio.Task | None = None
        self.runner: asyncio.Task | None = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def start(self) -> None:
        cfg = self.s.cfg
        if split_spec(cfg.stt)[0] == "off" or not voice_stays_local(cfg):
            raise ValueError(
                "continuous listening needs speech-to-text on this computer (pick one in Voice): "
                "a hosted one would receive every conversation in the room"
            )
        stt = make_stt(listen_stt_spec(cfg), cfg)
        judge = get_decider(listen_decider_spec(cfg), cfg)
        if isinstance(judge, StructuredDecider):
            judge = OneWord(judge.provider, lambda: self.last[1] if time.monotonic() - self.spoken_to < ATTENTIVE_S else "")
        if (model := getattr(judge, "provider", None)) is not None:
            from .answers import configure_local

            # The planner's own context size: with another one Ollama loads the
            # model again for every sentence. A yes or no needs no thinking.
            configure_local(self.s, model)
            model.think_off = True
        decider = self.decider = AddressedDecider(
            judge,
            attentive=lambda: time.monotonic() - self.spoken_to < ATTENTIVE_S,
            called=lambda: time.monotonic() - self.called_at < ATTENTIVE_S,
            chat=getattr(self.s, "platform", None) == "windows",
            asking=lambda: getattr(self.s, "confirming", None) or getattr(self.s, "asking", None),
            asleep=self.wakes,
            busy=lambda: self.s.turn_busy(),
            in_sight=self.in_sight,
            playing=self.playing,
        )
        decider.ours = lambda text: taught.expects(self.s, text) or asks_for_help(text)
        neural = sys.platform == "win32" and isinstance(stt, local_speech.LocalTranscription)
        ears = None
        if neural and getattr(self.s, "platform", None) == "windows" and getattr(self.s, "mode", None) != "dry-run":
            stt = ears = Ears(cfg.stt, stt.language_hint, self.may_be_said, self.plain_command, dictation.prompt, self.certain)
        self.ears = ears
        if neural and getattr(self.s, "mode", None) == "dry-run":
            # A second recognizer doubles the wait before every action: it
            # only runs where nothing is acted on.
            stt = CheckedSpeech(stt, self.recognition)
        whole = self.whole if getattr(self.s, "platform", None) == "windows" else None
        pipe = VoicePipeline(
            stt,
            decider,
            # Begun in the pause at the end of a sentence, not after it.
            early=ears is not None,
            finish=whole,
            # Only whole utterances are judged: a half sentence meant for
            # someone else must never start a task.
            continuous=True,
            neural=neural,
            on_quality=self.quality,
            partial_every_s=3600.0,
            min_words_for_intent=10**6,
            on_final=self.addressed,
            on_ignored=self.ignored,
            on_missed=self.missed,
            on_speech=self.speech,
        )
        self.pipe = pipe  # its events (transcripts, decisions, timings) for diagnosis
        if ears is not None:
            self.warming = asyncio.create_task(self.warm())
        self.task = asyncio.create_task(self._run(pipe))

    async def _chunks(self):
        while True:
            item = await self.queue.get()
            if self.dropped:
                # Do not flush the VAD or join fragments across an audio gap.
                raise BufferError("listening fell behind")
            yield item, SAMPLE_RATE
            if self.pipe is not None:
                # Bound diagnostics even when transcription repeatedly fails.
                del self.pipe.events[:-16]
                del self.pipe.stt_failures[:-16]

    async def _run(self, pipe: VoicePipeline) -> None:
        try:
            await pipe.run(self._chunks())
        except asyncio.CancelledError:
            raise
        except BufferError:
            await self.s.emit("listen.state", on=False, error="Listening fell behind. Restart Listen and try again.")
            return
        except Exception as exc:
            await self.s.emit("listen.state", on=False, error=f"listening stopped: {type(exc).__name__}")
            return
        await self.s.emit("listen.state", on=False)

    def feed(self, pcm: bytes) -> None:
        if self.dropped or not pcm:
            return
        if len(self.pending) + len(pcm) > (QUEUE_CHUNKS - self.queue.qsize()) * FRAME_BYTES:
            # Fail closed even if a transcription is in flight. Do not enqueue
            # part of the packet or splice the next sentence onto a fragment.
            self.dropped += 1
            self.pending = b""
            if self.queue.empty():
                self.queue.put_nowait(b"")  # wake the consumer to report the gap
            return
        data = self.pending + bytes(pcm)
        end = len(data) - len(data) % FRAME_BYTES
        for i in range(0, end, FRAME_BYTES):
            self.queue.put_nowait(data[i : i + FRAME_BYTES])
        self.pending = data[end:]

    async def stop(self) -> None:
        if self.task is None:
            return
        task, self.task = self.task, None
        # Ending Listen revokes pending input. Flushing the VAD here could
        # turn a buffered conversation into a task after the user switched off.
        self.pending = b""
        self.held, self.notes = "", None
        self.waiting.clear()
        for job in (task, self.holding, self.runner, self.glance):
            if job is not None and job is not asyncio.current_task():
                job.cancel()
                with suppress(asyncio.CancelledError):
                    await job

    async def warm(self) -> None:
        """Load the speech models now: the first sentence waited for them."""
        with suppress(Exception):
            await self.ears.warm()

    # ------------------------------------------------ what is likely to be said
    async def glances(self) -> None:
        """The names on the screen, read while the user speaks: "go on
        Magasin" is heard right by who knows that it is there."""
        s = self.s
        try:
            front, frame = s.front_elements(), s.ring.newest()
            if front is None or frame is None or not front.reads:
                return
            async with asyncio.timeout(1.5):
                table = await front.read(frame, "", whole=True)
            s.read_ahead(table)
            names = []
            for n in table.shown if table is not None else ():
                e = table.elements[n]
                name = re.sub(r"[^\w\s'’&+.-]", " ", element_name(e)).strip(" .-")
                if 3 <= len(name) <= 26 and len(name.split()) <= 3 and re.search(r"[^\W\d]{3}", name):
                    names.append((element_role(e) not in sight.CONTROLS, not name[:1].isupper(), len(name), name))
            self.shown = [name for *_, name in sorted(names)][:40]
        except Exception:
            pass  # only a help

    def may_be_said(self) -> list[str]:
        """The likeliest first: the programs that are open, then what the
        screen shows, then the words of common requests."""
        open_now = [str(w.get("app") or "") for w in getattr(self.s, "ax_shown", None) or [] if isinstance(w, dict)]
        front = str(self.s.front_app() or "") if hasattr(self.s, "front_app") else ""
        programs = [a for a in dict.fromkeys([front, *open_now]) if a and a.casefold() not in sight.BARS | sight.OURS | {"explorer", "browser", "steamwebhelper"}]
        return ["workspace 2", "Steam", "Discord", "Brave", *programs, *self.shown, "YouTube", "Claude", "Apollo"]

    def certain(self, text: str) -> bool:
        """Understood without a doubt and harmless: the quickest ear is enough.
        Nothing that closes, deletes, sends or writes, and no yes to a question."""
        from . import boxes, pointing, smalltalk

        said = request_text(clean_transcript(text))
        if is_stop(said):
            return True
        if getattr(self.s, "asking", None) is not None or getattr(self.s, "confirming", None) is not None or cues.unfinished(said):
            return False
        if cues.RISKY.search(said) or _ENDS_SOMETHING.search(said) or self.notes is not None or self.held:
            return False
        if self.plain_command(text) or smalltalk.kind(said) or pointing.here(said) is not None:
            return True
        found = everyday.match(said, "Brave") or instant.match(everyday.plain(said), platform="windows")
        if found is not None and (found.kind == "scroll" or found.kind == "press" and set(found.keys or ()) <= {"home", "end", "control"}):
            return True
        mine = boxes.read(said, getattr(self.s, "asked_words", "") or "", "")
        return mine is not None and not isinstance(mine, Question)

    def plain_command(self, text: str) -> bool:
        """A command by itself, with a name that is really there: nothing
        more to find out about it."""
        from . import windows_tasks

        said = request_text(clean_transcript(text))
        if is_stop(said) or getattr(self.s, "asking", None) is not None and self.s.asking.answer(said) is not None:
            return True
        if (now := quick.read(self.s, said)) is not None:
            return now.kind in ("workspace", "video")
        found = windows_tasks.match(said) or everyday.match(said, "Brave") or instant.match(everyday.plain(said), platform="windows")
        if found is None or cues.unfinished(said):
            return False
        if found.kind == "open":
            return bool(misheard.app_called(found.text)) or found.text in misheard.SITES.values()
        if found.kind in ("close_app", "arrange"):
            name = found.text if found.kind == "close_app" else (found.keys or ("",))[0]
            return bool(misheard.app_called(name)) or name in ("", "it", "this")
        return found.kind in {"control", "new_tab", "steam_page", "sleep", "wake", "press", "game"}

    # ------------------------------------------------------ whole sentences
    def whole(self, text: str) -> str:
        """`text` with the half before it, or "" while the rest may still come."""
        self.unheard = float("-inf")
        held, self.held = self.held, ""
        if not held and time.monotonic() - self.half[0] < 30 and not is_stop(request_text(text)) and not lesson.DROP.match(text):
            held = self.half[1]
        self.half = (float("-inf"), "")
        if self.holding is not None:
            self.holding.cancel()
            self.holding = None
        if self.asleep:
            return text
        if self.notes is not None:
            return self._noted(text)
        if dictation.page() is not None and getattr(self.s, "asking", None) is None and getattr(self.s, "confirming", None) is None:
            return self._dictated(cues.joined(held, text) if held else text)
        if held and noting.opens(request_text(held)):
            text = noting.joined([held, text])  # the parts of an idea, not two halves
        else:
            text = cues.joined(held, text) if held else text
        if not text:
            return ""
        question = getattr(self.s, "confirming", None) or getattr(self.s, "asking", None)
        said = request_text(text)
        if is_stop(said) or (question is not None and question.answer(said) is not None):
            return text
        if (now := getattr(self.s, "lesson", None)) is not None and (heard := lesson.hear(now, said)) is not None and heard.keys[0] in ("yes", "no", "end", "drop"):
            return text  # "yes, this is what I want" is whole, though it ends like a half
        if question is None and getattr(self.s, "lesson", None) is None and dictation.starts(said) is None and (begun := noting.begins(said)) is not None:
            kind, rest = begun
            if (before := noting.ends(rest) if rest else None) is not None:
                return self._keep(noting.Notes(kind, [before]))
            self.notes = noting.Notes(kind, [rest] if rest else [])
            self.holding = asyncio.create_task(self._silence())
            self._aside(text, "J'écoute. Dis « c'est tout » à la fin." if drafts.is_french(text) else "I'm listening. Say “that's it” at the end.")
            return ""
        at, before = self.last
        if not held and time.monotonic() - at < COMPLETES_S and cues.completes(before, said) and cues.classify(said, not_for_us)[0] != cues.REQUEST:
            self.last = (float("-inf"), "")
            return cues.joined(before, said)
        if said and (cues.unfinished(said) or Half.of(said) is not None):
            self.held = text
            self.holding = asyncio.create_task(self._hold(text))
            return ""
        if said and question is None and getattr(self.s, "platform", None) == "windows" and (more := noting.opens(said)):
            self.held = text
            self.holding = asyncio.create_task(self._hold(text, more))
            return ""
        return text

    # -------------------------------------------------- a long idea, whole
    def _aside(self, text: str, say: str = "") -> None:
        async def tell():
            await self.s.emit("listen.heard", text=text[:500], action="note")
            if say:
                await self.s.emit("say", text=say)

        job = asyncio.create_task(tell())
        self.asides.add(job)
        job.add_done_callback(self.asides.discard)

    def _noted(self, text: str) -> str:
        """One more part of what is being dictated, or its end."""
        notes, said = self.notes, request_text(text)
        if noting.drops(said):
            self.notes = None
            self._aside(text, "Okay, I dropped it.")
            return ""
        parts = drafts.sentences(said)
        if (n := next((i for i in range(len(parts) - 1, -1, -1) if drafts.improves(" ".join(parts[i:])) or noting.as_message(" ".join(parts[i:]))), None)) is not None:
            notes.parts.append(" ".join(parts[:n]))
            self.notes = None
            return self._keep(notes, " ".join(parts[n:]))
        if (before := noting.ends(said)) is not None:
            notes.parts.append(before)
            self.notes = None
            return self._keep(notes)
        notes.parts.append(said)
        self.holding = asyncio.create_task(self._silence())
        self._aside(text)
        return ""

    # ------------------------------------------- "write what I say", going on
    def _dictated(self, text: str) -> str:
        """What is said now is a text, and goes where the cursor is. "" once it
        is taken; `text` when it is a request after all."""
        named, bare = cues.called(text)
        said = request_text(text)
        now = dictation.page()
        now.aside = False
        if not dictation.stops(said) and dictation.starts(said) is None:
            if _kind(said) in ("sleep", "quit_app", "close_companion", "listen_off") or not dictation.is_change(now.text, said) and (named or len(said.split()) <= 6 and self.plain_command(said) and not is_stop(said)):
                # "Apollo, make it shorter", "open Brave": for him, and the
                # dictation goes on after it.
                dictation.aside()
                return text
        self.lines.append(bare if named else text)  # the words as they were heard
        if self.scribe is None or self.scribe.done():
            self.scribe = asyncio.create_task(self._write_down())
        return ""

    async def _write_down(self) -> None:
        """One after the other, in the order they were said."""
        s = self.s
        while self.lines:
            for _ in range(1500):
                if not s.turn_busy():
                    break
                await asyncio.sleep(0.02)
            text = self.lines.popleft()
            await s.emit("listen.heard", text=text[:500], action="note")
            try:
                if dictation.page() is None:
                    await self._act(text)  # it ended meanwhile
                else:
                    await s.start(text, user=True)
            except Exception as exc:  # a refused task never ends listening
                await s.emit("error", code="listen", message=f"Heard you, but could not write it: {exc}"[:300])

    def _keep(self, notes: noting.Notes, then: str = "") -> str:
        """All of it is there: what to do with it now, as the words that ask
        for it, or "" when the user says so later."""
        whole = notes.text()
        if len(whole.split()) < 3:
            self._aside(whole, "I heard nothing to keep. Say it again?")
            return ""
        noting.note(whole)
        drafts.heard(whole)
        self.called_at = time.monotonic()  # said to him, whatever the words are
        if then or notes.kind:
            return then or ("improve this prompt" if notes.kind == "prompt" else "write it as a message")
        self._aside(whole, noting.told(whole))
        return ""

    async def _silence(self) -> None:
        """Nobody says "that's it" every time."""
        end = time.monotonic() + noting.SILENCE_S
        while time.monotonic() < end or self.speaking or time.monotonic() - self.unheard < WORDS_S:
            await asyncio.sleep(0.1)
        notes, self.notes, self.holding = self.notes, None, None
        if notes is not None and self.pipe is not None and (then := self._keep(notes)):
            await self.pipe.held(then)

    async def _hold(self, text: str, most: float = 0.0) -> None:
        """No more came: what was said is all of it."""
        rule = cues.dictates(text)
        end = time.monotonic() + (RULE_S if rule and HOLD_S > 1 else min(most, HOLD_S) if most and HOLD_S < 1 else most or HOLD_S)
        while time.monotonic() < end or self.speaking or time.monotonic() - self.unheard < WORDS_S:
            await asyncio.sleep(0.05)
            if time.monotonic() > end + 20:
                break
        if self.held != text or self.pipe is None:
            return
        self.held, self.holding = "", None
        if rule and cues.unfinished(text):
            # Half a rule is nothing to act on: "for next time, remember that
            # when I say" opened Brave, and "when I say" was kept in Memory.
            self.half = (time.monotonic(), text)
            await self.s.emit("listen.heard", text=text[:500], action="note")
            await self.s.emit("say", text=f"I'm listening. “{cues.trimmed(text)[-90:]}…” and then what?")
            return
        if not cues.only_filler(text):
            await self.pipe.held(cues.trimmed(text))

    # --------------------------------------------- asked while it was working
    async def next_up(self, text: str, named: bool = False, doubtful: bool = False) -> None:
        self.waiting.append((time.monotonic(), text, named, doubtful))
        await self.s.emit("listen.heard", text=text[:500], action="next")
        if self.runner is None or self.runner.done():
            self.runner = asyncio.create_task(self._run_waiting())

    async def _run_waiting(self) -> None:
        s = self.s
        while self.waiting:
            await asyncio.sleep(0.05)
            if s.turn_busy() and self.waiting and self._now(*self.waiting[0][:2]):
                # A new order goes before what he is doing: it waited up to
                # 21 s for its turn (the user's test, 2026-12-23).
                line = list(self.waiting)
                await s.stop()
                self.waiting.clear()
                self.waiting.extend(line)
                for _ in range(100):
                    if not s.turn_busy():
                        break
                    await asyncio.sleep(0.02)
            if s.turn_busy() or getattr(s, "confirming", None) is not None or getattr(s, "asking", None) is not None:
                continue  # a question lapses on its own
            if not self.waiting:
                return  # "stop" emptied it meanwhile: an error three times in one evening (user's log, 2026-12-23)
            at, text, named, doubtful = self.waiting.popleft()
            if time.monotonic() - at < WAITING_S and self.running:
                await self._act(text, named=named, doubtful=doubtful)

    def _instead(self, text: str) -> bool:
        """A new order, not a part of what he is doing now."""
        s = self.s
        if getattr(s, "platform", None) != "windows" or getattr(s, "lesson", None) is not None or not cues.takes_over(text, not_for_us):
            return False
        # A second change to the same text is made on top of the first.
        return not (drafts._here(s) and (drafts.change(text) is not None or wording.about(text) or rewrite.edits(text)))

    def _now(self, at: float, text: str) -> bool:
        """It is time for the order that was said at `at`: said during what he
        does now, and that is not nearly done."""
        began, doing = self.last
        if at < began or not self._instead(text):
            return False
        if doing != self._weighed[0]:
            self._weighed = (doing, SHORT_S if self.plain_command(doing) else TAKES_S)
        return time.monotonic() - at > self._weighed[1]

    def busy_with(self) -> str:
        left = len(self.waiting)
        return f"I'm still on “{self.last[1][:80]}”." + (f" Then {left} more." if left else "")

    def finished(self) -> None:
        """What it was asked is done: the user may go on from there."""
        if self.decider is None or self.decider.loose:
            return
        # With a video or a song on, what is heard next may well be that.
        self.spoken_to = float("-inf") if _MEDIA.search(self.last[1]) else time.monotonic()

    async def rest(self, asleep: bool) -> None:
        """Sleep or wake while a task goes on; the app shows it."""
        self.asleep = asleep
        await self.s.emit("computer.label.updated", label="Apollo", detail="sleep" if asleep else "wake")

    def wakes(self, text: str) -> bool | None:
        """Awake: None. Asleep: whether these words are for it all the same."""
        if not self.asleep:
            return None
        if is_stop(text) and self.s.turn_busy():
            return True  # Stop always stops what is running
        named, said = cues.called(text)
        return _kind(said) == "wake" or (named and not said.strip(" .,!?"))

    async def quality(self, message: str) -> None:
        self.signal = message
        await self.s.emit("listen.state", on=True, speaking=False, feedback=message)

    async def recognition(self, message: str) -> None:
        await self.s.emit("listen.state", on=True, speaking=False, feedback=f"{self.signal} · {message}")

    async def speech(self, kind: str) -> None:
        if self.speaking and kind != "start":
            self.unheard = time.monotonic()
        self.speaking = kind == "start"
        if self.asleep:
            return
        if self.speaking and self.ears is not None and (self.glance is None or self.glance.done()) and not self.s.turn_busy():
            self.glance = asyncio.create_task(self.glances())
        await self.s.emit("listen.state", on=True, speaking=kind == "start")

    async def missed(self, message: str) -> None:
        if self.asleep:
            return
        # The window shows an unavailable decision separately from small talk.
        await self.s.emit("listen.state", on=True, speaking=False, error=message)

    async def playing(self) -> bool:
        """A video or music is on and can be heard."""
        try:
            async with asyncio.timeout(0.8):
                reply = await everyday.control("media", "state")
        except TimeoutError:
            return False
        return bool(reply.get("ok") and reply.get("playing"))

    async def in_sight(self, text: str) -> bool:
        """The request names a control of the window in front, or is about the
        text being written there. Read from the window's own list."""
        s = self.s
        try:
            front, frame = s.front_elements(), s.ring.newest()
            if front is None or frame is None:
                return False
            async with asyncio.timeout(1.2):
                table = await front.read(frame, text)
            if table is None:
                return False
            if rewrite.wanted(text):
                return rewrite.box(s, table, True) is not None
            if (found := rewrite.composes(text)) is not None:
                return bool(here.resolve_all(f"open {found[1]}", table)) if found[1] else rewrite.box(s, table, False) is not None
            return bool(here.resolve_all(text, table))
        except Exception:
            return False  # the judge decides, as before

    async def edits(self, text: str) -> bool:
        """A change to the text in front: undo takes it back, so it is not asked about."""
        s = self.s
        try:
            front, frame = s.front_elements(), s.ring.newest()
            if front is None or frame is None or not rewrite.edits(text):
                return False
            async with asyncio.timeout(1.2):
                return rewrite.fits(s, await front.read(frame, text), text)
        except Exception:
            return False

    async def ignored(self, text: str) -> None:
        if self.asleep:
            return  # what is said while it sleeps is kept nowhere
        if cues.only_filler(text):
            return
        if len(text.split()) > 2:
            self.passed_over = (time.monotonic(), text)
        await self.s.emit("listen.heard", text=text[:500], action="ignored")

    async def addressed(self, text: str) -> None:
        wakes, heard = self.wakes(text), text
        named = cues.called(text)[0]
        text = request_text(text)
        if not self.running or self.dropped:
            return
        s = self.s
        if self.asleep and not is_stop(text):
            if not wakes:
                return
            self.spoken_to = self.called_at = time.monotonic()  # what comes next is for it
            if s.turn_busy():  # still finishing what it was told before
                await self.rest(False)
                return
            await s.emit("listen.heard", text=heard[:500], action="task")
            s.start_instant("Wake up", Intent("wake"), user=True)
            return
        talking = self.decider is not None and self.decider.talking
        doubtful = self.decider is not None and self.decider.doubtful
        if not talking or self.decider.loose == 0:
            self.spoken_to = time.monotonic()
        corrections.heard(text)  # "no, I said Discord": what stays of it does not tell that it corrects
        text = cues.said_before(text)
        if time.monotonic() - self.last[0] < ATTENTIVE_S:
            text = cues.meant_instead(self.last[1], text)
        named = named or time.monotonic() - self.called_at < ATTENTIVE_S
        self.called_at = float("-inf")
        if not text:
            at, missed = self.passed_over
            if cues.for_you(heard) is not None and time.monotonic() - at < 45 and not s.turn_busy():
                # "I'm talking to you": then what it let pass was for it.
                self.passed_over = (float("-inf"), "")
                self.called_at = self.spoken_to
                await self.addressed(missed)
                return
            # "Freefall?" on its own: what comes next is for it.
            self.called_at = self.spoken_to
            if not s.turn_busy():
                await s.emit("say", text="Yes?")
            return
        if (confirm := getattr(s, "confirming", None)) is not None and not is_stop(text):
            said = confirm.answer(text)
            if said is not None:
                # The app answers its own question, as if its button was pressed.
                await s.emit("listen.heard", text=text[:500], action="note")
                await s.emit("confirm.heard", confirm_id=confirm.id, approved=said)
                if said or is_no(text):
                    return  # "No, the other one" is for the running task too
        question = getattr(s, "asking", None)
        answering = question is not None and question.answer(text) is not None and not s.turn_busy()
        teaching = getattr(s, "lesson", None) is not None and not s.turn_busy()
        if teaching and is_stop(text) and not lesson.DROP.match(text):
            text = "I'm finished"  # "stop" ends the lesson, and loses nothing of it
        if not answering and is_stop(text) and not teaching:
            self.waiting.clear()
            await s.emit("listen.heard", text=text[:500], action="stop")
            await s.stop()
            return
        if not answering and (heard := taught.hear(s, text)) is not None and heard.keys[0] == "told":
            lesson.told(s, text)
            await s.emit("listen.heard", text=text[:500], action="note")
            return
        verdict, said = cues.classify(text, not_for_us)
        if not answering and not cues.keeps_in_mind(text) and not rewrite.idea(text) and not noting.opens(text) and not noting.is_idea(text) and not drafts.improves(text):
            text = (said if verdict == cues.REQUEST else "") or text
        if s.turn_busy() and _STATUS.match(text):
            await s.emit("listen.heard", text=text[:500], action="note")
            await s.emit("say", text=self.busy_with())
            return
        if s.turn_busy() and _kind(text) == "sleep":
            await self.rest(True)
            return
        if (s.turn_busy() or self.waiting) and not answering and _kind(text) in ("close_companion", "listen_off", "quit_app"):
            # "Close yourself" waited behind a thought about something else;
            # after 3.8 s the user switched listening off by hand (their test
            # of 0.4.4, 2026-12-23). It goes before everything.
            self.waiting.clear()
            if s.turn_busy():
                await s.stop()
                for _ in range(100):
                    if not s.turn_busy():
                        break
                    await asyncio.sleep(0.02)
            await self._act(text, named=True)
            return
        if s.turn_busy() and not answering and (cues.lets_go(text) or cues.says_stop(text)):
            # "I will do it" was put in the line, behind what they wanted to
            # take out of his hands (the user's test, 2026-12-23).
            self.waiting.clear()
            await s.emit("listen.heard", text=text[:500], action="stop")
            await s.stop()
            if cues.lets_go(text):
                await s.emit("say", text="D'accord, je te laisse faire." if drafts.is_french(text) else "Okay, it's yours.")
            return
        if s.turn_busy() and getattr(s, "platform", None) == "windows" and cues.complains(text):
            self.waiting.clear()
            await s.emit("listen.heard", text=text[:500], action="stop")
            await s.stop()
            await s.emit("say", text="I stopped. Tell me what to do instead.")
            return
        if s.turn_busy() or (self.waiting and not answering):
            brain = getattr(s, "planning", None)
            if brain is not None and (verdict != cues.REQUEST or cues.corrects(text)) and not self._instead(text):
                # A remark is remembered; only what changes the task goes to it.
                if verdict != cues.THINKING or cues.corrects(text) or not_for_us(text) or cues.about_it(text):
                    brain.add_utterance(text)
                recollect.heard(s, text)
                await s.emit("listen.heard", text=text[:500], action="note")
            else:
                await self.next_up(text, named, doubtful)
            return
        await self._act(text, named=named, answering=answering, talking=talking, doubtful=doubtful)

    async def _act(self, text: str, *, named: bool = False, answering: bool = False, talking: bool = False, doubtful: bool = False) -> None:
        s = self.s
        verdict = cues.classify(text, not_for_us)[0]
        # For it, but not something to do: answer it, never act on it.
        talk = (
            not answering
            and not taught.expects(s, text)
            and (named or talking)
            and verdict != cues.REQUEST
            and (verdict == cues.THINKING or cues.leans_back(text) or not cues.could_be_for_us(text))
            and not cues.corrects(text)
            and not cues.keeps_in_mind(text)
            and not _answered_in_words(text)
            and not _runs_directly(text)
        )
        # A text he writes is never sent and comes back with "undo"; a long
        # idea is only noted.
        writes = getattr(s, "platform", None) == "windows" and (boxes.about(text) or marks.about(text) or dictation.starts(text) is not None or (noting.read(s, text) or drafts.read(s, text)) is not None)
        talk = talk and not writes and not (noting.noted() and noting.go_ahead(text))
        self.last = (time.monotonic(), text)
        s.also_heard = (text, self.ears.others if self.ears is not None else ())
        await s.emit("listen.heard", text=text[:500], action="task")
        try:
            if talk and getattr(s, "platform", None) == "windows":
                now = None
                if (pilots := getattr(s, "pilots", None)) is not None and pilots():
                    now = quick.read(s, text) or (None if quick.tells(text) else Intent("pilot", text=text))
                s.start_instant(text, now or Intent("chat", text=text), user=True)
                return
            if not answering and getattr(s, "platform", None) == "windows" and s.mode != "dry-run":
                # "No, delete the first one" in a lesson, "remember that ... delete ...":
                # told, and nothing is deleted now.
                teaching = getattr(s, "lesson", None) is not None or cues.keeps_in_mind(text)
                insists = cues.same_again(text, *self.asked)
                self.asked = ("", float("-inf"))
                if not teaching and not insists and not (writes and not doubtful) and (doubtful or (not named and cues.RISKY.search(text) and not rewrite.wanted(text) and not await self.edits(text) and not comes_back(s, text))):
                    self.asked = (text, time.monotonic())
                    ask = "Was that for me" if doubtful else "Do you want me to do this"
                    s.ask(text, Question(f"{ask}: “{text[:120]}”? Say yes or no.", [("", text)]))
                    return
            await s.start(text, user=True)
        except Exception as exc:  # a refused task never ends listening
            await s.emit("error", code="listen", message=f"Heard you, but the task did not start: {exc}"[:300])
