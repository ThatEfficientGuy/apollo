"""What the user said on 2026-12-24 that went wrong, each in one line."""

import json
import re
import time
from types import SimpleNamespace as N

import pytest

from freefall.instant import InstantError
from freefall.server import cues, freecad, listening, ordinary, painting, reading, smalltalk


@pytest.mark.parametrize(
    "said, front, means",
    [
        ("Open Workstation 1", "Brave", "go to workspace 1"), ("open workspace two", "Brave", "go to workspace two"), ("cross this up", "Brave", "close this"), ("look out my screen", "FreeCAD", "look at my screen"),
        ("Try a triangle.", "Paint", "draw a triangle"), ("Drop, Red Sun.", "Paint", "draw a Red Sun"), ("Drop, a Red Sun", "mspaint", "draw a Red Sun"), ("answer the call", "Discord", "click on join call"), ("Alright, now press answering the call.", "Discord", "click on join call"),
        ("Try a triangle.", "Brave", "Try a triangle."), ("drop it here", "Paint", "drop it here"), ("draw it red", "Paint", "draw it red"), ("cross it out", "Word", "cross it out"), ("answer the question", "Discord", "answer the question"),
    ],
)  # fmt: skip
def test_the_same_in_words_he_knows(said, front, means):
    assert ordinary.known(re.sub(r"^Alright, now ", "", said), front) == means
    if front == "Paint" and means.startswith("draw a"):
        assert painting.match(means)


BOXES = {"objects": [{"name": n, "kind": "box", "selected": n == "Box 2", "color": [1, 1, 1], "volume": 1} for n in ("Box", "Box 2")]}


def test_the_first_cube_is_the_one_made_first():
    assert freecad.resolve("the first cube", BOXES) == ["Box"] and freecad.resolve("the second one", BOXES) == ["Box 2"] and freecad.resolve("the second box", BOXES) == ["Box 2"]
    with pytest.raises(InstantError, match="third cube"):
        freecad.resolve("the third cube", BOXES)


def test_a_hole_in_the_middle():
    assert freecad.match("Put a hole in the middle of Box 2")[0] | {"wide": 5.0} == {"do": "hole", "face": "top", "who": "Box 2", "wide": 5.0}
    assert freecad.match("put a hole in the middle")[0]["do"] == "hole"
    assert freecad.match("put the box in the middle")[0]["do"] == "set"


def test_a_size_said_after_the_hole_is_its_size(monkeypatch):
    s = N(platform="windows", owner=True, front_app=lambda: "FreeCAD")
    monkeypatch.setattr(freecad, "linked", lambda *a: True)
    assert freecad.read(s, "A 5mm diameter.") is None  # nothing was drilled
    monkeypatch.setattr(freecad, "_hole_at", time.monotonic())
    assert json.loads(freecad.read(s, "A 5mm diameter.").keys[1]) == [{"do": "drill", "wide": 5.0}]
    assert freecad.read(s, "2.") is None


@pytest.mark.parametrize("said, kind", [("He did that very fast.", "praise"), ("That was fast", "praise"), ("make it fast", ""), ("he talks very fast", "")])
def test_a_remark_presses_nothing(said, kind):
    assert smalltalk.kind(said) == kind


def test_half_a_sentence_waits_for_the_rest():
    assert cues.unfinished("Research") and cues.unfinished("Drop,") and cues.unfinished("I want to") and not cues.unfinished("Research quantum physics")


def test_what_can_you_do_in_freecad_is_for_him():
    assert listening.asks_for_help("What can you do on Freecad?") and listening.asks_for_help("Apollo, what can you do on Freecard?")
    assert not listening.asks_for_help("what can you do about the noise") and not listening.asks_for_help("what can you do")


def test_what_are_you_reading_is_answered():
    assert reading.understood(ordinary.known("tell me what you are reading"), True)
