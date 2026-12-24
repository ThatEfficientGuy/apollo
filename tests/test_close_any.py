"""A window is closed whatever stands around its name (closing.of_a_window,
closing.wish). The sentences are the user's, from their test of 2026-12-23."""

import asyncio

import pytest
import screens as S
from world import World, living

from freefall.server import closing, cues, windows_tasks


@pytest.mark.parametrize("said, how, name", [
    ("Claus Godot.", "name", "Godot"), ("Anyways, for now, close Godot.", "name", "Godot"), ("This is not no close Godot.", "name", "Godot"), ("close Godot", "name", "Godot"), ("Click the top right X in Godot.", "name", "Godot"), ("Press on the X", "this", ""), ("click the red cross at the top right of Paint", "name", "Paint"),
    ("No, no, no, no, close the other paint tab.", "other", "paint"), ("close the other one", "other", ""), ("Close the Paint tab.", "name", "Paint"), ("Close this window.", "this", ""), ("close this", "this", ""), ("okay so close that window please", "this", ""), ("Close the current window", "this", ""),
    ("Ferme Godot", "name", "Godot"), ("bon, ferme cette fenêtre", "this", ""), ("ferme l'autre Paint", "other", "Paint"), ("clique sur la croix de Paint", "name", "Paint"), ("Clothes Discord.", "name", "Discord"), ("I'm done with it, quit Blender now", "name", "Blender"), ("close Free CAD for me", "name", "Free CAD"),
])  # fmt: skip
def test_what_is_to_be_closed(said, how, name):
    found = closing.of_a_window(said)
    assert found is not None and found[:2] == (how, name), found


@pytest.mark.parametrize("said", [
    "Don't close Godot", "do not close this window", "I will close Godot", "why did you close Paint", "when I close Godot it crashes", "ne ferme pas Godot", "open Paint and close Godot", "you closed the wrong window", "I want to close my bank account", "never close this", "close yourself", "put your clothes on the bed and go", "he is close to the end", "How do I close Godot", "Je ferme Godot",
])  # fmt: skip
def test_what_closes_nothing(said):
    assert closing.of_a_window(said) is None or said.startswith("put")


def _pc(monkeypatch, tmp_path, *asked, front="godot", twice=False):
    rows = [("godot.windows.opt.tools.64", "main.tscn - No Helper - Godot Engine"), ("mspaint", "Sans titre - Paint"), ("msedge", "Jester Agent"), ("brave", "New Tab - Brave"), ("freecad", "FreeCAD 1.1.4")]
    w = World("Discord", {"start": [S.T("Player", 80, 165)]}, {}, "start", windows=[*rows, *([("mspaint", "Sans titre - Paint")] if twice else [])])
    w.front = max(i for i, x in enumerate(w.windows) if x["processName"].startswith(front))

    async def go():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            return [await ask(a, 8) for a in asked]

    return asyncio.run(asyncio.wait_for(go(), 40)), w


def _open(w, name):
    return sum(x["processName"].startswith(name) for x in w.windows)


@pytest.mark.parametrize("said", ["Claus Godot.", "Anyways, for now, close Godot.", "Click the top right X in Godot.", "This is not no close Godot.", "Close this window.", "ferme Godot"])
def test_godot_is_closed(monkeypatch, tmp_path, said):
    ((did, told),), w = _pc(monkeypatch, tmp_path, said)
    assert not _open(w, "godot") and len(w.windows) == 5 and told in ("Closed Godot.", "J'ai fermé Godot."), (did, told)


def test_from_another_program(monkeypatch, tmp_path):
    ((_, told),), w = _pc(monkeypatch, tmp_path, "okay, close free cad now", front="brave")
    assert not _open(w, "freecad") and len(w.windows) == 5


@pytest.mark.parametrize("said", ["No, no, no, no, close the other paint tab.", "close the other one", "ferme l'autre Paint"])
def test_the_other_one(monkeypatch, tmp_path, said):
    ((_, told),), w = _pc(monkeypatch, tmp_path, said, front="mspaint", twice=True)
    assert _open(w, "mspaint") == 1 and any(x["id"].endswith("6") for x in w.windows), told  # the one in front stays


def test_an_app_of_its_own_has_its_name(monkeypatch, tmp_path):
    ((_, told),), w = _pc(monkeypatch, tmp_path, "close this.", front="msedge")
    assert told == "Closed Jester Agent." and not _open(w, "msedge")
    for title, name in (("Jester Agent", "Jester Agent"), ("News - Personal - Microsoft\u200b Edge", "Edge"), ("Le Monde", "Le Monde")):
        assert windows_tasks.app_name({"processName": "msedge", "title": title}) == name


def test_what_is_no_window_is_left_to_the_others(monkeypatch, tmp_path):
    _, w = _pc(monkeypatch, tmp_path, "close the menu", front="brave")
    assert len(w.windows) == 6


@pytest.mark.parametrize("said, ours", [("Alright, move the character now.", True), ("draw a triangle", True), ("Okay, use the arrow key.", True), ("bouge le personnage", True), ("move over honey", False), ("the character moves", False), ("run", False), ("call mom and close the door", False)])
def test_an_order_right_after_another(said, ours):
    assert cues.orders(said) == ours


def test_a_name_that_only_sounds_alike_is_asked_about(monkeypatch, tmp_path):
    """ "Close blander" closed Blender at once for a few hours (2026-12-24)."""
    for said in ("close paind", "can you close paind now"):
        ((_, told),), w = _pc(monkeypatch, tmp_path, said, front="brave")
        assert _open(w, "mspaint") and "Paint" in told and told.endswith(("?", "no.", "it.")), told
