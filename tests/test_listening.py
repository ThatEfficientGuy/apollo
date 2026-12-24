"""Continuous listening (server/listening.py): the app streams the mic, the
brain judges each utterance, and only speech meant for the assistant starts a
task. Speech for someone else is reported as ignored, "stop" stops, and
speech-to-text that is not on this computer is refused (it would receive every
conversation in the room)."""

import asyncio
import json
import math
import struct
from types import SimpleNamespace

import pytest

from freefall.audio.stt import FakeSTT
from freefall.config import Config
from freefall.decide.base import Answer
from freefall.server import listening
from freefall.server.listening import AddressedDecider, listen_decider_spec

from test_instant import client, send, until

RATE = 24000


def tone(seconds, amp=9000):
    return b"".join(
        struct.pack("<h", int(amp * math.sin(2 * math.pi * 220 * i / RATE))) for i in range(int(seconds * RATE))
    )


def silence(seconds):
    return b"\x00\x00" * int(seconds * RATE)


class Judge:
    """Says yes to anything with "blender" in it; records what it was asked."""

    name = "judge"

    def __init__(self):
        self.asked = []

    async def decide(self, questions, *, text="", images=(), state=None):
        self.asked.append(text)
        latest = text.rsplit("Latest speech: ", 1)[-1].lower()
        p = 0.9 if "blender" in latest or latest == "stop" else 0.1
        return [Answer(q.name, q.kind, probability=p) for q in questions]


def test_the_planner_on_this_computer_judges_the_speech():
    assert listen_decider_spec(Config(provider="ollama:qwen3.5:9b", decider="local")) == "structured:ollama:qwen3.5:9b"
    assert listen_decider_spec(Config(provider="lmstudio:qwen3-vl-8b", decider="local")).startswith("structured:")
    with pytest.raises(ValueError, match="local speech judge"):
        listen_decider_spec(Config(provider="openai:gpt-6-luna", decider="openai:gpt-6-luna"))


def test_remote_ollama_cannot_receive_room_speech(monkeypatch):
    monkeypatch.setenv("FREEFALL_OLLAMA_BASE_URL", "https://example.com/v1")
    with pytest.raises(ValueError):
        listen_decider_spec(Config(provider="ollama:qwen3.5:9b"))


def test_only_current_request_is_judged_and_a_name_is_not_a_command():
    judge = Judge()
    d = AddressedDecider(judge)
    q = [SimpleNamespace(name="addressed_to_agent", kind="predicate")]

    async def decide(text):
        (a,) = await d.decide(q, text=text)
        return a.probability

    assert asyncio.run(decide("We talked about Freefall today")) < 0.5
    assert asyncio.run(decide("Freefall, see you tomorrow")) < 0.5
    assert asyncio.run(decide("Freefall!")) == 0
    assert asyncio.run(decide("Freefall, stop.")) == 1
    assert asyncio.run(decide("Freefall, open blender")) > 0.5
    # A known request needs no model: its words are enough (server/cues.py).
    assert judge.asked == ["We talked about Freefall today", "see you tomorrow"]


def test_stop_discards_pending_audio(heard):
    async def run():
        entered = asyncio.Event()
        release = asyncio.Event()

        class Delayed(FakeSTT):
            async def transcribe(self, pcm, rate):
                entered.set()
                await release.wait()
                return "open blender"

        async with client("dry-run", provider="ollama:qwen3.5:9b", decider="local") as (ws, s):
            tasks = []

            async def record(text, **kw):
                tasks.append(text)

            s.start = record
            await send(ws, "listen.start")
            await until(ws, "listen.state", on=True)
            s.listener.pipe.stt = Delayed()
            await speak(ws, s, "open blender", heard)
            await entered.wait()
            await send(ws, "listen.stop")
            await until(ws, "listen.state", on=False)
            release.set()
            assert not tasks and s.listener is None

    asyncio.run(asyncio.wait_for(run(), 10))


def test_speech_to_text_off_this_computer_is_refused(monkeypatch):
    async def run():
        async with client("dry-run", stt="openai:gpt-4o-mini-transcribe") as (ws, s):
            await send(ws, "listen.start")
            state = await until(ws, "listen.state")
            assert state["on"] is False and "speech-to-text on this computer" in state["error"]
            assert s.listener is None

    asyncio.run(asyncio.wait_for(run(), 10))


@pytest.fixture
def heard(monkeypatch):
    """Listening with a fake recognizer whose words the test sets, and Judge."""
    said = {"text": ""}

    class Spoken(FakeSTT):
        async def transcribe(self, pcm, rate):
            return said["text"]

    judge = Judge()
    monkeypatch.setattr(listening, "voice_stays_local", lambda cfg: True)
    monkeypatch.setattr(listening, "make_stt", lambda spec, cfg: Spoken())
    monkeypatch.setattr(listening, "get_decider", lambda spec, cfg: judge)
    return said


async def speak(ws, s, text, said):
    from freefall.server.session import HEADER

    said["text"] = text
    pcm = silence(0.6) + tone(0.8) + silence(1.6)
    for i in range(0, len(pcm), 960):
        await ws.send(HEADER.pack(2, 1.0, i // 960 + 1) + pcm[i : i + 960])
    await asyncio.sleep(0)


def test_only_speech_meant_for_freefall_starts_a_task(heard):
    async def run():
        async with client("dry-run", provider="ollama:qwen3.5:9b", decider="local") as (ws, s):
            started = []

            async def fake_start(text, **kw):
                started.append(text)

            s.start = fake_start
            await send(ws, "listen.start")
            assert (await until(ws, "listen.state"))["on"] is True
            await speak(ws, s, "see you tomorrow then", heard)
            ignored = await until(ws, "listen.heard")
            assert ignored == {"text": "see you tomorrow then", "action": "ignored"}
            await speak(ws, s, "open blender", heard)
            assert (await until(ws, "listen.heard", action="task"))["text"] == "open blender"
            for _ in range(50):
                if started:
                    break
                await asyncio.sleep(0.02)
            assert started == ["open blender"]
            await send(ws, "listen.stop")
            assert (await until(ws, "listen.state", on=False))["on"] is False
            assert s.listener is None

    asyncio.run(asyncio.wait_for(run(), 30))


def test_stop_stops_and_a_running_task_gets_the_rest(heard):
    async def run():
        async with client("dry-run", provider="ollama:qwen3.5:9b", decider="local") as (ws, s):
            stopped, notes = [], []
            s.turn_busy = lambda: True
            s.planning = SimpleNamespace(add_utterance=notes.append)

            async def fake_stop(*a, **kw):
                stopped.append(True)

            s.stop = fake_stop
            await send(ws, "listen.start")
            await until(ws, "listen.state", on=True)
            await speak(ws, s, "no blender the other window", heard)
            assert (await until(ws, "listen.heard", action="note"))["text"] == "no blender the other window"
            assert notes == ["no blender the other window"]
            # "stop" meant for Freefall stops the task, as Esc twice does.
            await speak(ws, s, "stop", heard)
            await until(ws, "listen.heard", action="stop")
            for _ in range(50):
                if stopped:
                    break
                await asyncio.sleep(0.02)
            assert stopped == [True]

    asyncio.run(asyncio.wait_for(run(), 30))


def test_esc_twice_ends_listening(heard):
    async def run():
        async with client("dry-run", provider="ollama:qwen3.5:9b", decider="local") as (ws, s):
            await send(ws, "listen.start")
            await until(ws, "listen.state", on=True)
            await send(ws, "computer.input.nack", scope="escape")
            await until(ws, "listen.state", on=False)
            assert s.listener is None

    asyncio.run(asyncio.wait_for(run(), 15))


def test_audio_gap_stops_without_running_fragments(heard):
    async def run():
        events = []

        async def emit(kind, **data):
            events.append((kind, data))

        session = SimpleNamespace(cfg=Config(provider="ollama:qwen3.5:9b", stt="fake:search"), emit=emit)
        listener = listening.Listener(session)
        listener.start()
        for _ in range(listening.QUEUE_CHUNKS + 1):
            listener.feed(bytes(960))
        await listener.addressed("open blender")
        await listener.task
        assert listener.dropped == 1
        assert len(events) == 1 and events[0][0] == "listen.state"
        assert not events[0][1]["on"] and "fell behind" in events[0][1]["error"]

    asyncio.run(asyncio.wait_for(run(), 5))


@pytest.mark.parametrize(
    "text",
    [
        "Sarah, can you open the window?",
        "Hey Alex please open Blender",
        "Sam, open Blender",
        "He said open Notepad.",
        "Don’t open Notepad.",
        "Freefall, do not open Blender",
        "Dont click that",
    ],
)
def test_listen_blocks_non_requests_before_the_judge(text):
    judge = Judge()
    (answer,) = asyncio.run(AddressedDecider(judge).decide([listening.ALWAYS_ON], text=text))
    assert answer.probability == 0.0 and judge.asked == []


@pytest.mark.parametrize("text", ["Please, open Blender", "Freefall, could you open Blender?", "Open Blender."])
def test_polite_commands_start_without_the_judge(text):
    judge = Judge()
    (answer,) = asyncio.run(AddressedDecider(judge).decide([listening.ALWAYS_ON], text=text))
    assert answer.probability == 1.0 and judge.asked == []


def test_listening_prefers_the_fast_small_whisper_when_it_is_here(monkeypatch):
    cfg = Config(stt="whisper:turbo")
    monkeypatch.setattr(listening.local_speech, "installed", lambda spec: spec == "whisper:small")
    assert listening.listen_stt_spec(cfg) == "whisper:small"
    monkeypatch.setattr(listening.local_speech, "installed", lambda spec: False)
    assert listening.listen_stt_spec(cfg) == "whisper:turbo"
    # A hosted pick is never swapped (and listening refuses it anyway).
    monkeypatch.setattr(listening.local_speech, "installed", lambda spec: True)
    assert listening.listen_stt_spec(Config(stt="openai:gpt-4o-mini-transcribe")) == "openai:gpt-4o-mini-transcribe"


def test_the_queue_outlasts_a_slow_transcription():
    # Whisper turbo took up to 18 s per sentence on the user's CPU: the queue
    # must hold more than that before listening stops for falling behind.
    assert listening.QUEUE_CHUNKS * 0.02 >= 25


@pytest.mark.parametrize("packet", [2, 478, 960, 1440, 4096, 24000])
def test_listen_frames_are_independent_of_transport_packets(packet):
    async def run():
        listener = listening.Listener(None)
        pcm = bytes(range(256)) * 193
        for offset in range(0, len(pcm), packet):
            listener.feed(pcm[offset : offset + packet])
        frames = []
        async for data, rate in listener._chunks():
            assert rate == RATE and len(data) == 960
            frames.append(data)
            if listener.queue.empty():
                break
        assert len(listener.pending) < 960
        assert b"".join(frames) + listener.pending == pcm
        assert not listener.dropped

    asyncio.run(asyncio.wait_for(run(), 2))


@pytest.mark.parametrize("packet", [480, 960, 1440, 24000])
def test_queue_limit_is_thirty_seconds_of_pcm(packet):
    listener = listening.Listener(None)
    for _ in range(30 * RATE * 2 // packet):
        listener.feed(bytes(packet))
    assert not listener.dropped and listener.queue.full()
    listener.feed(bytes(2))
    assert listener.dropped


def test_oversize_first_packet_reports_a_gap():
    async def run():
        listener = listening.Listener(None)
        listener.feed(bytes(30 * RATE * 2 + 2))
        with pytest.raises(BufferError):
            await anext(listener._chunks())

    asyncio.run(asyncio.wait_for(run(), 2))


@pytest.mark.parametrize("spec", ["parakeet:v3", "canary:180m-flash", "whisper:small"])
def test_listening_respects_other_local_models(monkeypatch, spec):
    monkeypatch.setattr(listening.local_speech, "installed", lambda spec: True)
    assert listening.listen_stt_spec(Config(stt=spec)) == spec


@pytest.mark.parametrize("text", ['Search for "Never Gonna Give You Up".', "Type “He said no”", 'Write "Do not enter"'])
def test_quoted_contents_still_require_judgment(text):
    judge = Judge()
    (a,) = asyncio.run(AddressedDecider(judge).decide([listening.ALWAYS_ON], text=text))
    assert judge.asked == [text] and a.probability < 0.5


@pytest.mark.parametrize(
    "text", ['Do not type "Blender"', 'He said "open Blender"', 'Type "yes" then do not open Blender']
)
def test_negation_outside_quotes_is_blocked(text):
    judge = Judge()
    (a,) = asyncio.run(AddressedDecider(judge).decide([listening.ALWAYS_ON], text=text))
    assert not judge.asked and a.probability == 0


def test_fluctuating_room_noise_does_not_merge_requests():
    from freefall.audio.vad import EnergyVAD

    # A 20 ms gate sees the background jump between -38 and -48 dBFS.
    noise = (tone(0.02, 560) + tone(0.02, 185)) * 26
    speech = tone(0.8, 3300)
    audio = silence(0.4) + speech + noise + speech + noise

    def split(vad):
        return [
            ev.pcm
            for i in range(0, len(audio), 960)
            for ev in vad.feed(audio[i : i + 960], emit_speech=False)
            if ev.kind == "end"
        ]

    assert not split(EnergyVAD(rate=RATE))
    segments = split(EnergyVAD(rate=RATE, relative_pause=True, pre_roll_frames=24))
    assert len(segments) == 2
    assert all(speech in segment for segment in segments)


def test_pause_does_not_split_quiet_speech_or_a_hesitation():
    from freefall.audio.vad import EnergyVAD

    for pcm in [tone(1.2, 520), tone(0.6) + silence(0.38) + tone(0.6)]:
        vad = EnergyVAD(rate=RATE, relative_pause=True, pre_roll_frames=24)
        audio = pcm + silence(1)
        events = [e.kind for i in range(0, len(audio), 960) for e in vad.feed(audio[i : i + 960], emit_speech=False)]
        assert events == ["start", "end"]


@pytest.mark.parametrize("failure", ["judge", "speech"])
def test_missing_decision_is_not_reported_as_conversation(heard, failure):
    async def run():
        async with client("dry-run", provider="ollama:qwen3.5:9b", decider="local") as (ws, session):
            await send(ws, "listen.start")
            await until(ws, "listen.state", on=True)
            pipe = session.listener.pipe

            async def fail(*args, **kwargs):
                raise TimeoutError("private detail")

            if failure == "judge":
                pipe.decider.inner.decide = fail
            else:
                pipe.stt.transcribe = fail
            await speak(ws, session, "make the thing rounder", heard)
            async with asyncio.timeout(3):
                while True:
                    event = json.loads(await ws.recv())
                    assert event["type"] not in ("listen.heard", "computer.commands")
                    if event["type"] == "listen.state" and event["data"].get("error"):
                        assert event["data"]["on"]
                        assert "Please repeat" in event["data"]["error"]
                        assert "private detail" not in event["data"]["error"]
                        break
            await send(ws, "listen.stop")
            await until(ws, "listen.state", on=False)

    asyncio.run(asyncio.wait_for(run(), 10))
