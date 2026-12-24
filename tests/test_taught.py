"""Teaching Freefall: by voice, by showing it, and for an hour (server/taught.py)."""

import asyncio
import json
from datetime import datetime, timedelta
from types import SimpleNamespace as N

import pytest

from freefall.server import recollect, taught

from test_instant import client, send, until


def session(tmp_path, **more):
    async def emit(kind, /, **data):
        s.sent.append((kind, data))

    s = N(platform="windows", owner=True, mode="drive", cfg=N(data_dir=str(tmp_path)), lesson=None, listener=object(), memory="", remembers=None, sent=[], emit=emit, **more)
    return s


def tell(s, text):
    intent = taught.hear(s, text)
    assert intent is not None, text
    if intent.keys[0] == "told":
        s.lesson.tell(text)
        return ""
    return asyncio.run(taught.answer(s, intent))


@pytest.mark.parametrize(
    "said, name",
    [
        ("Okay, so I'm going to teach you how to do this. Look at my screen.", ""),
        ("I'm going to teach you how to mute Discord.", "mute Discord"),
        ("I want to teach you something", ""),
        ("Let me show you how to export a video", "export a video"),
        ("Watch me", ""),
        ("I'll show you how to open a voice channel, look at my screen", "open a voice channel"),
        ("Je vais t'apprendre à couper le micro", "couper le micro"),
    ],
)
def test_a_lesson_begins(tmp_path, said, name):
    intent = taught.hear(session(tmp_path), said)
    assert intent.keys == ("teach",) and intent.text == name


@pytest.mark.parametrize("said", ["Show me the weather", "Let me show you my dog", "I teach a class", "Watch the video", "I will show him the house", "Open Discord", "I'm going to the store"])
def test_these_teach_nothing(tmp_path, said):
    assert taught.hear(session(tmp_path), said) is None


def test_shown_once_then_done_by_its_name(tmp_path):
    s = session(tmp_path)
    tell(s, "I'm going to teach you how to mute Discord.")
    assert ("computer.label.updated", {"label": "Apollo", "detail": "teach_on"}) in s.sent
    tell(s, "First you click on the little microphone at the bottom.")
    for step in ({"kind": "click", "name": "Mute", "app": "Discord"}, {"kind": "click", "name": "Mute", "app": "Discord"}, {"kind": "keys", "name": "control+s", "app": "Discord"}, {"kind": "text", "name": "hello", "app": "Discord"}, {"kind": "text", "name": "my password is x", "app": "Discord"}, {"kind": "click", "name": "", "app": "Discord"}):
        s.lesson.add(step)
    said = tell(s, "That's it.")
    assert "When you say “mute Discord”" in said and "Is that right?" in said and taught.load(s.cfg) == []
    assert "Learned “mute Discord”" in tell(s, "Yes, that's right.")
    assert taught.steps_of(s.cfg, "mute Discord") == ["Open Discord", 'Click "Mute"', "Press control+s", 'Type "hello"']
    assert "microphone" in taught.tip(s.cfg, "mute Discord")
    for said in ("Mute Discord.", "Can you mute Discord", "mute discord please"):
        assert taught.hear(s, said).keys == ("run",)
    assert taught.hear(s, "Mute the TV") is None and taught.hear(s, "Open Discord") is None


def test_the_name_may_come_last(tmp_path):
    s = session(tmp_path)
    tell(s, "Look at my screen, I'm going to teach you how to do this" if False else "I'm going to teach you how to do this")
    s.lesson.add({"kind": "click", "name": "Export", "app": "Photos"})
    assert "What should I call it?" in tell(s, "I'm done")
    assert "Learned “export the picture”" in tell(s, "Call it export the picture.")


def test_only_explained_is_learned_too(tmp_path):
    s = session(tmp_path)
    recollect.forget()
    tell(s, "I'm going to teach you how to put Discord in full screen")
    tell(s, "you click on the square at the top right of the window")
    assert "click on the square at the top right of the window. Is that right?" in tell(s, "That's how you do it")
    assert "Learned" in tell(s, "yes")
    assert taught.steps_of(s.cfg, "put Discord in full screen") == ["Click on the square at the top right of the window"]


def test_a_lesson_can_be_dropped(tmp_path):
    s = session(tmp_path)
    tell(s, "I'm going to teach you how to mute Discord.")
    tell(s, "Forget it")
    assert s.lesson is None and taught.load(s.cfg) == []


@pytest.mark.parametrize(
    "said, name, steps",
    [
        ("When I say good morning, open Brave and play some music.", "good morning", ["Open Brave", "Play some music"]),
        ("When I say work time I want you to open Discord and Brave", "work time", ["Open Discord", "Open Brave"]),
        ("when I say gaming mode open Steam, close Brave and mute the sound", "gaming mode", ["Open Steam", "Close Brave", "Mute the sound"]),
        ("Quand je dis bonne nuit, ferme Discord", "bonne nuit", ["Ferme Discord"]),
    ],
)
def test_a_name_for_several_requests(tmp_path, said, name, steps):
    s = session(tmp_path)
    assert name in tell(s, said)
    assert taught.steps_of(s.cfg, name) == steps
    assert taught.hear(s, name.capitalize() + ".").text == name


@pytest.mark.parametrize(
    "said",
    ["When I say open brave, that does not mean open YouTube, it means open Brave", "When I say this you should listen", "when I say hello", "When I say stop, close everything"],
)
def test_no_shortcut_out_of_these(tmp_path, said):
    found = taught.hear(session(tmp_path), said)
    assert found is None or found.keys[0] != "macro"


@pytest.mark.parametrize(
    "said, when, step",
    [
        ("Every day at 9 open Spotify", {"h": 9, "m": 0, "days": list(range(7))}, "Open Spotify"),
        ("Open Discord every weekday at 6:30 pm.", {"h": 18, "m": 30, "days": [0, 1, 2, 3, 4]}, "Open Discord"),
        ("every evening at 8, close Steam", {"h": 20, "m": 0, "days": list(range(7))}, "Close Steam"),
        ("on" and "every monday at 10 am open Brave", {"h": 10, "m": 0, "days": [0]}, "Open Brave"),
    ],
)
def test_asked_for_an_hour(tmp_path, said, when, step):
    s = session(tmp_path)
    tell(s, said)
    (row,) = taught.load(s.cfg)
    assert row["when"] == when and row["steps"] == [step]


def test_once_at_an_hour(tmp_path):
    s = session(tmp_path)
    tell(s, "Tomorrow at 5 pm open Discord")
    (row,) = taught.load(s.cfg)
    assert datetime.fromisoformat(row["when"]["once"]) == (datetime.now() + timedelta(days=1)).replace(hour=17, minute=0, second=0, microsecond=0)


@pytest.mark.parametrize("said", ["Remind me at 5 to open the door", "What happens at 5", "I open at 9", "Set an alarm at 7", "Open Discord", "Look at 5 videos", "It starts at 8 pm", "play the video at 2 times speed", "Set the volume at 20", "Put the brightness at 10", "Start the video at 3", "Scroll down at 5"])
def test_no_hour_in_these(tmp_path, said):
    found = taught.hear(session(tmp_path), said)
    assert found is None or found.keys[0] != "plan"


def test_the_hour_comes(tmp_path, monkeypatch):
    s = session(tmp_path)
    asked = []

    async def next_up(text, named=False, doubtful=False):
        asked.append(text)

    s.listener = N(next_up=next_up)
    at = datetime.now() - timedelta(seconds=1)
    taught.keep(s.cfg, "x", ["Open Discord"], "hour", when={"once": at.isoformat()})
    taught.keep(s.cfg, "y", ["Open Brave"], "hour", when={"once": (at - timedelta(minutes=10)).isoformat()})
    real = asyncio.sleep

    async def soon(_):
        await real(0)

    monkeypatch.setattr(taught.asyncio, "sleep", soon)

    async def go():
        job = asyncio.create_task(taught.keep_hours(s))
        for _ in range(20):
            await real(0.01)
        job.cancel()

    asyncio.run(go())
    assert asked == ["Open Discord"] and taught.load(s.cfg) == []
    assert any("was not running" in d["text"] for k, d in s.sent if k == "say")


def test_listed_and_forgotten(tmp_path, capsys):
    from freefall.cli import main

    s = session(tmp_path)
    assert "Nothing yet" in tell(s, "What did I teach you?")
    tell(s, "When I say good night, close Discord")
    assert "good night" in tell(s, "What have I taught you")
    assert "forgot" in tell(s, "Forget the command good night")
    assert taught.load(s.cfg) == []


def test_another_client_teaches_nothing(tmp_path):
    s = session(tmp_path)
    s.owner = False
    assert taught.hear(s, "When I say good night, close Discord") is None


def test_over_the_wire(tmp_path):
    async def check():
        async with client("drive") as (ws, s):
            s.platform, s.cfg.data_dir = "windows", str(tmp_path)
            await send(ws, "input.text.append", text="When I say good night, open Discord and close Brave")
            assert "good night" in (await until(ws, "say"))["text"]
            await send(ws, "input.text.append", text="My name is Alex")
            assert "remember" in (await until(ws, "say"))["text"]
            ran = []

            async def nexts(t, more, decider):
                ran.append(more)
                s.tasks.done(t.id)
                s.current = None

            s._next = nexts
            await s.start("Good night", user=True)
            await s.job
            assert ran == [(["Open Discord", "Close Brave"], "")]

    asyncio.run(check())
