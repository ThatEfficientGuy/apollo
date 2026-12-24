"""What the planner did wrong on 2026-12-22: it opened Steam for a workspace
request, and pointed at the middle of the screen for ten turns."""

from types import SimpleNamespace

import pytest

from freefall import instant
from freefall.brain.loop import Brain
from freefall.server.dispatch import uninvited_open


@pytest.mark.parametrize(
    "request_, name, refused",
    [
        ("Switch to workstation 5", "Steam", True),
        ("Press the gray background in Blender.", "Steam", True),
        ("Okay, click on the Brave icon to the left", "Brave", False),
        ("Close the tab and open Steam", "Steam", False),
        ("Write me a note about cats", "Notepad", False),
        ("Go to my email", "Outlook", False),
        ("Play some music", "Spotify", False),
    ],
)
def test_uninvited_open(request_, name, refused):
    assert uninvited_open(request_, name) is refused


def test_pointing_at_one_place_stops_on_the_third_turn():
    ring = SimpleNamespace(changes=4)
    b = SimpleNamespace(ring=ring, feedback=[], _turn_moves=["move 960 540"], _prev_moves=[], _move_streak=0)
    turns = [Brain._only_points(b, 4) for _ in range(3)]
    assert turns == [False, False, True] and len(b.feedback) == 1
    ring.changes = 5  # the screen changed: a hover menu, say
    assert Brain._only_points(b, 4) is False


@pytest.mark.parametrize("text", ["Press the Tab key once.", "press the tab key", "press tab one time"])
def test_one_named_key_is_pressed_without_the_planner(text):
    assert instant.match(text, platform="windows") == instant.Intent("press", keys=("tab",))


@pytest.mark.parametrize(
    "request_, ran, done",
    [
        ("search for lamp then go to the orders page", [("type", "lamp"), ("click", "Search"), ("click", "Orders")], True),
        ("search for lamp then go to the orders page", [("type", "lamp"), ("click", "Search")], False),
        ("search for lamp then go to the orders page", [("click", "Orders"), ("type", "lamp")], False),
        ("press Save and open Orders", [("click", "Save"), ("click", "Orders")], True),
        ("press Save and tell me the price", [("click", "Save"), ("click", "Price")], False),
        ("press Save", [("click", "Save")], False),
    ],
)
def test_a_request_is_over_when_each_part_was_done(request_, ran, done):
    from freefall.server import asked

    assert asked.all_done(request_, ran) is done


@pytest.mark.parametrize(
    "request_, name, refused",
    [
        ("search for lamp then go to the orders page", "Add Green lamp to cart", True),
        ("find a green lamp", "Buy now", True),
        ("scroll down and open my profile", "Delete account", True),
        ("put the green lamp in my cart", "Add Green lamp to cart", False),
        ("add the green lamp", "Add Green lamp to cart", False),
        ("get rid of the last message", "Delete", False),
        ("click the green lamp button", "Add Green lamp to cart", False),
        ("search for lamp", "Search", False),
        ("ajoute la lampe verte", "Add Green lamp to cart", False),
    ],
)
def test_nothing_is_bought_or_deleted_unasked(request_, name, refused):
    from freefall.server import asked

    assert asked.uninvited_press(request_, name) is refused
