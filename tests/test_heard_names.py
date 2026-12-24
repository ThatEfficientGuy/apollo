"""Programs under the name speech recognition gives them, and "Discard" that
is heard as "Discord" (the user's test of 0.4.5, 2026-12-23)."""

import asyncio

import pytest
import screens as S
from world import World, living

from freefall.server import dialogs, misheard

HERE = {misheard._key(n): n for n in ("Steam", "Discord", "Brave", "Blender", "FreeCAD", "Godot", "Paint")}


@pytest.fixture(autouse=True)
def apps(monkeypatch):
    monkeypatch.setattr(misheard, "installed", lambda: HERE)


@pytest.mark.parametrize("name, app", [("freecom", "FreeCAD"), ("Freecard", "FreeCAD"), ("free cald", "FreeCAD"), ("FICAD", "FreeCAD"), ("Gado", "Godot"), ("go dot", "Godot"), ("discard", None), ("garden", None), ("card", None)])
def test_a_name_heard_wrong(name, app):
    assert misheard.app_called(name) == app


def test_only_a_program_that_is_on_this_pc(monkeypatch):
    monkeypatch.setattr(misheard, "installed", lambda: {"steam": "Steam"})
    assert misheard.app_called("freecard") is None


@pytest.mark.parametrize("said, app", [
    ("search my computer and find FreeCAD and open it.", "FreeCAD"), ("Find FreeCard.", "FreeCAD"), ("look on my PC for Godot and launch it", "Godot"), ("find the program Blender and open it please", "Blender"), ("cherche FreeCAD et ouvre-le", "FreeCAD"), ("cherche sur mon ordinateur et trouve Godot", "Godot"),
    ("find my shopping list", None), ("find the file report and open it", None), ("search for cats", None), ("find a video about FreeCAD", None), ("find Steam games on sale", None), ("open FreeCAD", None),
])  # fmt: skip
def test_find_a_program_opens_it(said, app):
    assert misheard.finds_app(said) == app


class Window:
    asking = None

    def __init__(self, *elements):
        self.elements = list(elements)

    def front_elements(self):
        return self.elements

    async def ax_query(self):
        return self.elements


def button(name, dialog=""):
    return {"role": "button", "title": name, **({"dialog": dialog} if dialog else {})}


ASKS = [button("Save"), button("Discard"), button("Cancel")]


@pytest.mark.parametrize("said, elements, name", [
    ("Discord.", ASKS, "Discard"), ("click on Discord", ASKS, "Discard"), ("Discord", [button(e["title"], "Unsaved document") for e in ASKS], "Discard"),
    ("Discord.", [], None), ("Discord.", [button("Discard changes"), button("File")], None), ("open Discord", ASKS, None), ("Discard.", ASKS, None), ("When I want Discord, you open Discord", ASKS, None), ("Steam", ASKS, None),
])  # fmt: skip
def test_discord_is_discard_only_where_that_is_asked(said, elements, name):
    assert asyncio.run(dialogs.sounds_like_a_button(Window(*elements), said)) == name


def test_a_name_with_other_spaces_is_opened_under_its_own(monkeypatch):
    apps = {**HERE, "mfgsupermotion": "MFG SUPER MOTION"}
    monkeypatch.setattr(misheard, "installed", lambda: apps)
    monkeypatch.setattr(misheard, "known_names", lambda: apps)
    assert misheard.repair("Open MFG Supermotion") == "Open MFG SUPER MOTION" and misheard.repair("open steam") == "open steam"


@pytest.mark.parametrize("said, thing", [
    ("Alright, so you need to be better at free cald.", "FreeCAD"), ("Using the tools in FICAD also need to be better at Godot. You need to be able to play the game, code the game help me around Godot.", "Godot"), ("you're not good at Paint", "Paint"), ("you should get better at drawing", "drawing"), ("tu dois être meilleur avec Godot", "Godot"),
    ("make it better", ""), ("I need to be faster", ""), ("this picture has to look better on Discord", ""), ("open Godot", ""),
])  # fmt: skip
def test_you_need_to_be_better_at_it(said, thing):
    from freefall.server import smalltalk

    assert smalltalk.better_at(said) == thing


@pytest.mark.parametrize("said, what", [("Ok, you clicked.", "quiet"), ("Anyway, man.", "quiet"), ("Anyways", "quiet"), ("okay you did it", "quiet"), ("Anyway, open Discord", ""), ("you clicked the wrong one", ""), ("you closed Discord", "")])
def test_remarks_get_no_question(said, what):
    from freefall.server import smalltalk

    assert smalltalk.kind(said) == what


UNSAVED = [S.T("Unsaved document", 760, 420), S.T("The document 'Unnamed' has been modified. Do you want to save your changes?", 760, 470, 600), ("button", "Save", 800, 560, 90, 28), ("button", "Discard", 910, 560, 90, 28), ("button", "Cancel", 1020, 560, 90, 28)]


@pytest.mark.parametrize("answer, pressed", [("yes", True), ("oui", True), ("no", False), ("Discard.", True)])
def test_what_throws_work_away_is_asked_first(answer, pressed, monkeypatch, tmp_path):
    """ "Discord." with Save, Discard and Cancel in front: not pressed for a
    word that only sounds like it, and not left without a word either."""

    async def go():
        w = World("freecad", {"freecad": UNSAVED}, {}, "freecad", windows=[("freecad", "FreeCAD 1.1.4")], listed=True)
        async with living(w, monkeypatch, "ollama:test", tmp_path) as (s, ask):
            monkeypatch.setattr(misheard, "installed", lambda: HERE)
            monkeypatch.setattr(misheard, "known_names", lambda: HERE)
            did, says = await ask("Discord.")
            assert "Did you mean “Discard”?" in says and "lost" in says and not [d for d in did if "click" in d], (did, says)
            did, says = await ask(answer)
            assert (did == ["click Discard"]) is pressed, (did, says)

    asyncio.run(go())


@pytest.mark.parametrize("said, elements, name", [
    ("Discard.", ASKS, "Discard"), ("Okay, discard", ASKS, "Discard"), ("Save.", ASKS, "Save"), ("don't save", [button("Save"), button("Don't Save"), button("Cancel")], "Don't Save"), ("Ne pas enregistrer.", [button("Enregistrer"), button("Ne pas enregistrer"), button("Annuler")], "Ne pas enregistrer"),
    ("Save.", [button("Save"), button("File")], None), ("don't save", ASKS, None), ("don't discard it", ASKS, None), ("Discard.", [], None), ("save it as a pdf", ASKS, None),
    # A French Windows, and what is said in English.
    ("Don't save.", [button("Enregistrer"), button("Ne pas enregistrer"), button("Annuler")], "Ne pas enregistrer"), ("click on don't save", [button("Enregistrer"), button("Ne pas enregistrer"), button("Annuler")], "Ne pas enregistrer"),
    ("Cancel", [button("Enregistrer"), button("Ne pas enregistrer"), button("Annuler")], "Annuler"), ("Save it", [button("Enregistrer"), button("Ne pas enregistrer"), button("Annuler")], "Enregistrer"), ("Cancel", [button("Cancel"), button("File")], None),
    ("don't touch it", [button("Enregistrer"), button("Ne pas enregistrer"), button("Annuler")], None),
])  # fmt: skip
def test_the_name_of_a_button_answers_the_window(said, elements, name):
    assert asyncio.run(dialogs.answers_it(Window(*elements), said)) == name
