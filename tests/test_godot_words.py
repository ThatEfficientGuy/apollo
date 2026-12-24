"""Godot in the words people use (109 sentences, 2026-12-24): 94 were taken for
something, and "make him jump twice" made the player twice as big."""

import json

import pytest

from freefall.server import godot, pieces


def ops(said):
    how = godot.understood(said)
    assert how is not None and how[0] == "do", (said, how)
    return json.loads(how[1])


@pytest.mark.parametrize(
    "said, ours",
    [
        ("make him jump twice", {"do": "number", "who": "the player", "name": "jumps", "value": "2"}),
        ("make the enemy chase me", {"do": "ability", "name": "chase", "who": "the enemy"}),
        ("let the zombies attack the player", {"do": "ability", "name": "chase", "who": "the zombies"}),
        ("make the enemies walk back and forth", {"do": "ability", "name": "patrol", "who": "the enemies"}),
        ("add some text that says hello", {"do": "add", "text": "Hello", "count": 1, "thing": "text"}),
        ("show it again", {"do": "set", "who": "it", "props": {"visible": "true"}}),
        ("the game is too hard", {"do": "numbers", "who": "the enemies", "props": ["speed"], "by": 0.67}),
        ("it's too easy", {"do": "numbers", "who": "the enemies", "props": ["speed"], "by": 1.5}),
        ("slow down the game", {"do": "tempo", "by": 0.75}),
        ("the game is too slow", {"do": "tempo", "by": 1.33}),
        ("the game is too fast", {"do": "tempo", "by": 0.75}),
        ("make the game faster", {"do": "tempo", "by": 1.33}),
        ("the player falls through the floor", {"do": "solid", "who": "the floor"}),
        ("he keeps falling through the platforms", {"do": "solid", "who": "the platforms"}),
        ("make the wall solid", {"do": "solid", "who": "the wall"}),
        ("let me pause the game", {"do": "add", "count": 1, "thing": "pause menu"}),
        ("where is the player in the tree", {"do": "select", "who": "the player"}),
    ],
)
def test_in_the_words_people_use(said, ours):
    assert ops(said) == [ours]


def test_once_more():
    assert [o["do"] for o in ops("restart the game")] == ["stop", "run"]


def test_a_camera_that_follows_does_not_chase():
    assert all(o.get("name") != "chase" for o in ops("make the camera follow the player"))


@pytest.mark.parametrize("said", ["stop", "make the window bigger", "the video is too slow", "play music in the background"])
def test_that_is_not_for_the_game(said):
    how = godot.understood(said)
    assert how is None or json.loads(how[1])[0]["do"] not in ("tempo", "solid")


def test_its_new_parts_are_there():
    for name, script in (("chase", "chase.gd"), ("patrol", "patrol.gd"), ("tempo", "tempo.gd")):
        assert "scripts/" + script in pieces.files(pieces.piece(name))


def test_another_scene_is_open_than_the_game_starts_with():
    """Seen for real: the slowdown went into a level that the game never shows."""
    look = {"main": "res://platformer.tscn", "scene": "res://level.tscn", "scenes": ["res://level.tscn", "res://platformer.tscn"]}
    assert "starts with “platformer”" in godot._starts_with(look)
    assert godot._starts_with({**look, "scene": "res://platformer.tscn"}) == "" == godot._starts_with({**look, "main": ""})


@pytest.mark.parametrize(
    "said, op",
    [
        ("go to the next level when he reaches the door", {"do": "next level", "to": "", "who": "the door"}),
        ("the door leads to level 2", {"do": "next level", "to": "2", "who": "the door"}),
        ("open level 2 when the player reaches the goal", {"do": "next level", "to": "2", "who": "the goal"}),
        ("when I have all the coins go to the next level", {"do": "next level", "to": "", "coins": True}),
        ("la porte mène au niveau 2", {"do": "next level", "to": "2", "who": "la porte"}),
        ("make a second level", {"do": "new level", "number": "2"}),
        ("add another level", {"do": "new level", "number": ""}),
        ("open level 2", {"do": "open", "name": "2"}),
    ],
)
def test_levels(said, op):
    """Played in the real Godot without a window: flag, last coin, locked door."""
    assert ops(said) == [op]


def test_levels_in_their_order_without_the_menus():
    look = {"scenes": ["res://level_10.tscn", "res://main_menu.tscn", "res://level.tscn", "res://level_2.tscn"]}
    assert godot._levels(look) == ["res://level.tscn", "res://level_2.tscn", "res://level_10.tscn"]
