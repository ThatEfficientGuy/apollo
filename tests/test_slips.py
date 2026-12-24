"""Slips of a French speaker and of speech recognition (113 sentences,
2026-12-24): put right only where they cannot be meant otherwise."""

import pytest

from freefall.server import ordinary, slips


@pytest.mark.parametrize(
    "front, said, meant",
    [
        ("mspaint", "Drew a red car.", "draw a red car."), ("mspaint", "draw a blue scare", "draw a blue square"), ("mspaint", "draw a wed circle", "draw a red circle"), ("mspaint", "draw a big hurt", "draw a big heart"),
        ("mspaint", "put a three next to the house", "put a tree next to the house"), ("mspaint", "draw a cat blue", "draw a blue cat"), ("mspaint", "right hello in the middle", "write hello in the middle"), ("mspaint", "write hello at the medal", "write hello at the middle"),
        ("freecad", "drill a whole in the middle", "drill a hole in the middle"), ("freecad", "round the hedges", "round the edges"), ("freecad", "make a gear with 20 tease", "make a gear with 20 teeth"), ("freecad", "put it on the flour", "put it on the floor"),
        ("freecad", "cut it in too", "cut it in two"), ("freecad", "make it eighty whites", "make it 80 wide"), ("freecad", "hollow eat out", "hollow it out"), ("freecad", "how big his it", "how big is it"),
        ("godot.windows", "had three coins", "add three coins"), ("godot.windows", "run the gain", "run the game"), ("godot.windows", "make him jump more high", "make him jump higher"), ("godot.windows", "the player don't jump", "why doesn't the player jump"),
        ("godot.windows", "make the player read", "make the player red"), ("godot.windows", "when i touch the enemy i dead", "when i touch the enemy i die"), ("godot.windows", "make the player going faster", "make the player go faster"),
        ("brave", "remember me to call mom at 6", "remind me to call mom at 6"), ("brave", "take a screen", "take a screenshot"), ("brave", "put the volume more low", "turn it down"), ("brave", "i want to listen music", "play music"), ("brave", "open the browser brave", "open brave"),
        ("brave", "open the note pad and right hello", "open the note pad and write hello"),
    ],
)  # fmt: skip
def test_put_right(front, said, meant):
    assert slips.mended(said, front) == meant


@pytest.mark.parametrize(
    "front, said",
    [
        # What is to be written, sent, looked up or remembered stays word for word.
        ("Discord", "tell Sarah I had a whole day off"), ("mspaint", "write the whole day in the corner"), ("mspaint", "draw a sign that says more high"), ("godot.windows", "add a label that says the gain is more big"), ("brave", "search for more high mountains"),
        ("brave", "remind me to read the whole book"), ("Discord", "answer had a great time, make it hit the wall"),
        # It means that in this program.
        ("brave", "drill a whole in the middle"), ("Discord", "had a coin"), ("brave", "round the hedges"), ("mspaint", "make a new page"), ("freecad", "it does not work"), ("godot.windows", "it does not work"),
        ("mspaint", "And 5 more."), ("brave", "open the browser settings"), ("brave", "Scroll down."), ("freecad", "make the car red"), ("mspaint", "make the background blue"), ("mspaint", "draw three trees"), ("mspaint", "make it hit the wall"),
    ],
)  # fmt: skip
def test_left_alone(front, said):
    assert slips.mended(said, front) == said


def test_it_comes_before_the_everyday_words():
    assert ordinary.known("start a new paint", "mspaint") == "start a new picture"
