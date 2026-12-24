"""Timers, screenshots, the battery, settings pages and turning the computer
off: done directly, and asked first where it matters (server/pc.py)."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from test_windows_direct import session

from freefall.instant import InstantError
from freefall.server import chain, everyday, pc, windows_tasks as tasks
from freefall.server.questions import Question


@pytest.mark.parametrize(
    "said, long, what",
    [
        ("Set a timer for 5 minutes.", 300, ""),
        ("set a 10 minute timer", 600, ""),
        ("set a timer for an hour and a half", 5400, ""),
        ("Remind me in ten minutes to call my mom.", 600, "call my mom"),
        ("remind me to take the pizza out in 12 minutes", 720, "take the pizza out"),
        ("timer 1 minute and 30 seconds", 90, ""),
        ("mets un minuteur de 5 minutes", 300, ""),
        ("rappelle-moi dans 2 heures de sortir le chien", 7200, "sortir le chien"),
    ],
)
def test_timers_are_understood(said, long, what):
    found = tasks.match(said)
    assert found.kind == "pc" and found.keys == (str(long), what)


@pytest.mark.parametrize("said", ["set a timer", "the timer went off 5 minutes ago", "I will be there in 5 minutes", "remind me who that is", "turn off the light", "shut the door", "turn it off", "open the settings menu", "write set a timer for 5 minutes"])
def test_other_words_are_not(said):
    found = tasks.match(said)
    assert found is None or found.kind != "pc"


def test_a_timer_rings_and_can_be_cancelled(monkeypatch):
    shown = []
    monkeypatch.setattr(pc, "_sound", lambda: None)
    monkeypatch.setattr(pc, "_box", shown.append)

    async def go():
        s = SimpleNamespace(emit=AsyncMock(), mode="drive")
        assert "remind you: call your mom" in pc.set_timer(0, "call my mom")
        pc.joined(s)  # another session than the one that asked: that one is over
        await asyncio.sleep(0.05)
        pc.left(s)
        s.emit.assert_awaited_once_with("say", text="Reminder: call your mom.")
        assert shown == ["Reminder: call your mom."]
        pc.set_timer(600, "")
        assert "left" in await pc.run(s, tasks.match("how long is left on the timer"))
        assert await pc.run(s, tasks.match("cancel the timer")) == "Cancelled 1 timer."
        assert await pc.run(s, tasks.match("cancel the timer")) == "No timer is running."

    asyncio.run(go())


def test_turning_off_is_asked_and_can_be_called_off(monkeypatch):
    sent = []
    monkeypatch.setattr(pc, "_shutdown", lambda *args: sent.append(args) or True)
    monkeypatch.setattr(pc.sys, "platform", "win32")

    async def go():
        s = session()
        with pytest.raises(Question, match="turn off the computer") as asked:
            await tasks.run(s, tasks.match("shut down the computer"))
        assert sent == [] and asked.value.answer("no") is False and asked.value.answer("maybe") is None
        assert "30 seconds" in await asked.value.answer("yes")(s)
        assert sent == []  # counted here, not by Windows (see below)
        assert "stays on" in await tasks.run(s, everyday.match("cancel"))
        assert sent == [] and all(t.cancelled() or t.cancelling() for t in pc._off)
        assert await tasks.run(s, everyday.match("cancel")) == "Okay."

    asyncio.run(go())


@pytest.mark.parametrize("restart, sent", [(False, ("/s", "/t", "0")), (True, ("/r", "/t", "0"))])
def test_turning_off_never_forces_programs_closed(monkeypatch, restart, sent):
    """`shutdown /t 30` forces them, as "shutdown /?" says: unsaved work was
    lost. With /t 0 a program can still stop it."""
    got, real = [], asyncio.sleep
    monkeypatch.setattr(pc, "_shutdown", lambda *args: got.append(args) or True)
    monkeypatch.setattr(pc.asyncio, "sleep", lambda s: real(0))

    async def go():
        s = session()
        pc._count_down(s, restart)
        await pc._off[0]
        assert got == [sent]

    asyncio.run(go())


def test_turning_off_later(monkeypatch):
    from datetime import datetime, timedelta

    from freefall.server import taught

    monkeypatch.setattr(pc, "_shutdown", lambda *args: pytest.fail("not yet"))

    async def go():
        s = session()
        asked = taught._planned("turn off the PC at 5") or __import__("freefall.server.rhythm", fromlist=["x"]).parse("turn off the PC in one hour")
        assert asked["say"].casefold() == "turn off the pc"
        assert "say “cancel the shutdown”" in (await pc.turn_off_at(s, datetime.now() + timedelta(hours=1), False)).casefold()
        assert not pc.call_off(s)  # "stop" said to something else leaves it
        assert pc.call_off(s, planned=True)
        await asyncio.sleep(0)

    asyncio.run(go())


def test_only_settings_pages_open():
    for uri in ("https://example.com", "ms-settings:sound&x", "calc.exe", "ms-settings:../x"):
        with pytest.raises(InstantError):
            pc._start(uri)


def test_what_is_playing_is_read_from_the_title():
    rows = [dict(title="Docs - Brave", processName="brave", hasFocus=True), dict(title="(3) One More Time - YouTube - Brave", processName="brave")]
    assert pc.playing(rows) == "This is “One More Time”, on YouTube."
    assert "don't see" in pc.playing(rows[:1])


@pytest.mark.parametrize("said, keys", [("print this", ("control", "p")), ("open a private window", ("control", "shift", "n")), ("make the text bigger", ("control", "=")), ("bookmark this page", ("control", "d"))])
def test_browser_keys(said, keys):
    assert everyday.match(said, "Brave").keys == keys


def test_louder_and_quieter():
    assert everyday.match("a bit louder please").text == "volume +10"
    assert everyday.match("it's too loud").text == "volume -10"


def test_the_verb_is_shared_and_a_place_is_a_second_step():
    known = {"close steam", "close brave", "open brave", "move brave to workspace 2"}
    assert chain.split("Close Steam and Brave.", lambda p, last: p.lower() in known)[0] == ["Close Steam", "Close Brave"]
    assert chain.split("open Brave on workspace 2", lambda p, last: p.lower() in known)[0] == ["open Brave", "move Brave to workspace 2"]
    assert chain.split("close the door and the window", lambda p, last: p.lower() in known) == ([], "")


@pytest.mark.parametrize(
    "said, answer",
    [
        ("convert 10 miles to kilometers", "10 miles is 16.09 kilometers."),
        ("what's 100 fahrenheit in celsius", "100 degrees Fahrenheit is 37.78 degrees Celsius."),
        ("how many feet are in 10 meters", "10 meters is 32.81 feet."),
        ("how many days until christmas", "3 days: it is on Friday, December 25."),
        ("combien de jours avant noël", "Dans 3 jours : le vendredi 25 décembre."),
        ("how many days until march 1st", "69 days: it is on Monday, March 1."),
        ("what day is it tomorrow", "Tomorrow is Wednesday, December 23, 2026."),
        ("what's 5 in french", None),
        ("how long until the video ends", None),
        ("how many days until february 30", None),
        ("what is love in french", None),
    ],
)
def test_dates_and_units(said, answer):
    from datetime import date

    from freefall.server import facts

    assert (facts.convert(said) or facts.day(said, date(2026, 12, 22))) == answer


def test_close_all_but_one_asks_and_keeps_it(monkeypatch):
    from test_windows_close import Desk, window

    desk = Desk(window("brave", "Cats - Brave", focus=True), window("discord", "Discord"), window("notepad", "a.txt - Notepad", "Notepad"))
    monkeypatch.setattr(tasks, "cli", desk.cli)
    with pytest.raises(Question, match=r"these 2 windows \(Discord, Notepad\)"):
        asyncio.run(tasks.run(session(), tasks.match("close everything except Brave")))
    with pytest.raises(InstantError, match="closed nothing"):
        asyncio.run(tasks.run(session(), tasks.match("close everything except Photoshop")))
    assert desk.sent == []
