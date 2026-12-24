"""A new order while he works takes over at once; "I will do it" makes him let
go; a sentence said in halves is one (the user's test of 0.4.5, 2026-12-23)."""

import asyncio

import pytest

from freefall.server import cues, listening
from freefall.server.listening import not_for_us
from test_keeps_listening import N, listener, quiet, run, say  # noqa: F401  (quiet: a fixture)


@pytest.fixture(autouse=True)
def soon(monkeypatch):
    monkeypatch.setattr(listening, "TAKES_S", 0.05)
    monkeypatch.setattr(listening, "SHORT_S", 0.3)


@pytest.mark.parametrize("said", [
    "Find FreeCard.", "Close file explorer", "Open Paint", "No, no, no, no, close the other paint tab.", "No, no, close the other one", "Anyways, close Godot.", "ouvre Discord", "non, ferme Godot", "Go to workspace 5", "actually, open Brave instead", "No, make it blue", "can you open Steam", "forget that, open Spotify",
])  # fmt: skip
def test_what_takes_over(said):
    assert cues.takes_over(said, not_for_us)


@pytest.mark.parametrize("said", [
    "Then open Brave", "and open Brave", "open Brave after that", "open Brave when you're done", "make it red", "make it bigger", "add a door", "colour it blue", "Yo, I'm back.", "This is good.", "no blender the other window", "No, the other one.", "Nope.", "Put,", "What time is it?",
    "puis ouvre Brave", "ouvre Brave après", "mets-le en rouge", "the width of 20", "And left arrow key to move the character.", "mom, open the door", "",
])  # fmt: skip
def test_what_waits_or_is_a_remark(said):
    assert not cues.takes_over(said, not_for_us)


@pytest.mark.parametrize("said, goes", [
    ("I will do it.", True), ("I'll do it myself", True), ("leave it, I'll do it", True), ("okay, let me do it", True), ("never mind", True), ("Laisse, je vais le faire", True), ("laisse tomber", True), ("je le fais moi-même", True), ("No, no, I'll do it", True),
    ("I will do it with you tomorrow", False), ("I'll do the dishes", False), ("let me see it", False), ("open it", False), ("I will tell you", False),
])  # fmt: skip
def test_i_will_do_it(said, goes):
    assert cues.lets_go(said) is goes


@pytest.mark.parametrize("said, stops", [("I can't stop.", True), ("I said stop", True), ("no no stop", True), ("j'ai dit arrête", True), ("don't stop", False), ("at the bus stop", False), ("the song will never stop", False), ("stop the music in ten minutes", False), ("I want you to go on and then to stop", False)])
def test_stop_inside_a_few_words(said, stops):
    assert cues.says_stop(said) is stops


def _long(script):
    return run(script, long=1.2)


@pytest.mark.parametrize("said", ["Close Notepad.", "No, no, no, no, close the other paint tab.", "Open Brave", "ferme Notepad"])
def test_the_new_order_runs_instead(said):
    async def script(s, ear):
        await ear.addressed("move the character now")
        await asyncio.sleep(0.02)
        assert s.turn_busy()
        await ear.addressed(said)
        await asyncio.sleep(0.25)
        assert ear.last[1].casefold().strip(" .") in said.casefold() and s.turn_busy()  # it works on the new one now

    done = _long(script).done
    assert len(done) == 1 and "character" not in done[0]


def test_even_when_the_planner_is_at_work():
    notes = []

    async def script(s, ear):
        await ear.addressed("move the character now")
        s.planning = N(add_utterance=notes.append)
        await ear.addressed("Close Notepad.")
        s.planning = None
        await asyncio.sleep(0.25)

    assert _long(script).done == ["Close Notepad."] and not notes


def test_the_two_that_were_said_after_it_both_run():
    async def script(s, ear):
        await ear.addressed("move the character now")
        await ear.addressed("Open Brave")
        await ear.addressed("Open Notepad")
        s.long = 0.4

    assert run(script, long=1.2).done == ["Open Brave", "Open Notepad"]


def test_what_is_nearly_done_is_not_cut():
    async def script(s, ear):
        await ear.addressed("Open Discord")
        await ear.addressed("Open Brave")

    assert run(script, long=0.2).done == ["Open Discord", "Open Brave"]


def test_i_will_do_it_ends_the_work_and_he_says_so():
    async def script(s, ear):
        await ear.addressed("move the character now")
        await asyncio.sleep(0.02)
        await ear.addressed("I will do it.")
        await asyncio.sleep(0.05)
        assert not s.turn_busy()

    s = _long(script)
    assert not s.done and ("say", {"text": "Okay, it's yours."}) in s.sent


HALVES = [
    ("Put,", "This triangle in red.", "put this triangle in red"), ("Put", "the volume at thirty", "put the volume at thirty"), ("Draw", "a red circle", "draw a red circle"), ("Move,", "this window to workspace 5", "move this window to workspace 5"), ("Okay, open,", "Notepad", "open notepad"), ("Write", "hello everyone", "write hello everyone"),
    ("Go on workstation", "3.", "go on workstation 3"), ("Dessine", "un cercle", "dessine un cercle"), ("Change", "the color to blue", "change the color to blue"), ("Search for", "cats on YouTube", "search for cats on youtube"), ("Select", "the first one", "select the first one"),
]  # fmt: skip


@pytest.mark.parametrize("one, two, whole", HALVES)
def test_two_halves_are_one_sentence(one, two, whole):
    async def script(s, ear):
        ear.spoken_to = listening.time.monotonic()
        await say(ear, one)
        await asyncio.sleep(0.05)
        assert not s.heard()
        await say(ear, two)

    s = run(script)
    told = [*s.done, *s.chats, *(t for _, t in s.heard())]
    assert any(whole in t.casefold().replace(",", "").strip(" .") for t in told), told


@pytest.mark.parametrize("said", ["stop", "Yes.", "No.", "Save", "Undo", "Play", "Pause", "Click", "Close"])
def test_a_whole_word_is_not_kept_waiting(said):
    assert not cues.unfinished(said)
