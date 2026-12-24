"""Requests with a moment of their own (server/rhythm.py, taught.keep_hours)."""

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace as N

import pytest

from freefall.server import misheard, pc, rhythm, taught

ALL = list(range(7))


@pytest.fixture(autouse=True)
def programs(monkeypatch):
    here = {"blender": "Blender", "discord": "Discord", "steam": "Steam", "brave": "Brave"}
    monkeypatch.setattr(misheard, "app_called", lambda name: here.get(name.casefold()))


@pytest.mark.parametrize(
    "said, plan",
    [
        ("remind me every day at 9 to take my vitamins", {"remind": "take my vitamins", "h": 9, "m": 0, "days": ALL}),
        ("every evening at 10 tell me to go to bed.", {"remind": "go to bed", "h": 22, "m": 0, "days": ALL}),
        ("remind me every monday at 8:30 to take the trash out", {"remind": "take the trash out", "h": 8, "m": 30, "days": [0]}),
        ("tous les soirs à 22h dis-moi d'aller dormir", {"remind": "aller dormir", "h": 22, "m": 0, "days": ALL}),
        ("every hour remind me to drink water", {"remind": "drink water", "every": 60}),
        ("Every two hours, remind me to stand up", {"remind": "stand up", "every": 120}),
        ("toutes les 30 minutes rappelle-moi de bouger", {"remind": "bouger", "every": 30}),
        ("when I open Blender, mute Discord", {"say": "mute Discord", "app": "Blender", "one": False}),
        ("remind me to call mum when I open Discord", {"remind": "call mum", "app": "Discord", "one": True}),
        ("mute Discord every time I open Blender", {"say": "mute Discord", "app": "Blender", "one": False}),
    ],
)
def test_understood(said, plan):
    assert rhythm.parse(said) == plan


@pytest.mark.parametrize("said, what, minutes", [("in 10 minutes open Discord", "open Discord", 10), ("stop the music in half an hour", "stop the music", 30), ("dans une heure coupe le son", "coupe le son", 60), ("set the volume to 30 in 5 minutes", "set the volume to 30", 5)])
def test_a_while_from_now(said, what, minutes):
    plan = rhythm.parse(said)
    assert plan["say"] == what and abs((datetime.fromisoformat(plan["once"]) - datetime.now()).total_seconds() - 60 * minutes) < 5


@pytest.mark.parametrize(
    "said",
    ["open Discord in 2 tabs", "remind me in 10 minutes to check the oven", "set a timer in 5 minutes", "search for how to sleep in 10 minutes", "when I open the door it makes noise", "when I open Discord it is slow", "every day I open Discord", "what happens every hour", "in 10 minutes the game starts"],
)
def test_left_to_the_others(said):
    assert rhythm.parse(said) is None


def test_every_half_hour_from_when_it_was_said():
    start = datetime(2026, 12, 23, 8, 0)
    when = {"every": 30, "from": start.isoformat()}
    assert rhythm.next_time(when, start) == start + timedelta(minutes=30)
    assert rhythm.next_time(when, start + timedelta(minutes=30)) == start + timedelta(minutes=60)
    assert rhythm.next_time(when, start + timedelta(minutes=71)) == start + timedelta(minutes=90)


@pytest.fixture
def session(monkeypatch, tmp_path):
    told, asked = [], []

    async def emit(kind, **data):
        told.append(data.get("text"))

    async def next_up(text, user):
        asked.append(text)

    async def tell(text):
        told.append(text)

    async def watch(session):
        return None

    monkeypatch.setattr(pc, "_tell", tell)
    monkeypatch.setattr(pc, "_sound", lambda: None)
    monkeypatch.setattr(taught.lesson, "watch", watch)
    return N(cfg=N(data_dir=str(tmp_path)), platform="windows", owner=True, mode="drive", lesson=None, emit=emit, listener=N(next_up=next_up), told=told, asked=asked)


def say(session, text):
    intent = taught.hear(session, text)
    return asyncio.run(taught.answer(session, intent)) if intent else None


def hours(session, monkeypatch, seconds=0.4):
    real = asyncio.sleep
    monkeypatch.setattr(taught.asyncio, "sleep", lambda s: real(0.02))

    async def go():
        job = asyncio.create_task(taught.keep_hours(session))
        await real(seconds)
        job.cancel()

    asyncio.run(go())


def test_reminded_again_and_again_until_told_to_stop(session, monkeypatch):
    assert "every hour I remind you: drink water" in say(session, "every hour remind me to drink water")
    rows = taught.load(session.cfg)
    rows[0]["when"]["from"] = (datetime.now() - timedelta(minutes=60) + timedelta(seconds=1)).isoformat(timespec="seconds")
    taught.save(session.cfg, rows)
    hours(session, monkeypatch, 1.5)
    assert session.told.count("Reminder: drink water.") == 1 and len(taught.load(session.cfg)) == 1
    assert say(session, "stop reminding me to drink water") == "Okay, no more: drink water."
    assert taught.load(session.cfg) == []


def test_done_when_a_program_is_opened(session, monkeypatch):
    say(session, "whenever I open Blender, mute Discord")
    say(session, "remind me to call Sarah when I open Discord")
    looks = [{"brave"}, {"brave"}, {"brave", "blender"}, {"brave", "blender"}, {"brave", "blender", "discord"}, {"brave"}, {"brave", "discord"}]

    async def open_now():
        return looks.pop(0) if len(looks) > 1 else looks[0]

    monkeypatch.setattr(taught, "_open_now", open_now)
    hours(session, monkeypatch, 0.8)
    assert session.asked == ["Mute Discord"]
    assert session.told.count("Reminder: call Sarah.") == 1  # once, then it is gone
    assert [r.get("remind") for r in taught.load(session.cfg)] == [None]


def test_my_reminders_are_listed(session):
    say(session, "remind me every day at 9 to take my vitamins")
    said = asyncio.run(pc.run(session, pc.match("what are my reminders")))
    assert "Every day at 09:00: take your vitamins." in said


def test_turning_the_pc_off_later_is_asked_now(session):
    from freefall.server.questions import Question

    with pytest.raises(Question, match="Turn off the computer .* at "):
        say(session, "turn off the PC in one hour")
    assert taught.load(session.cfg) == []
