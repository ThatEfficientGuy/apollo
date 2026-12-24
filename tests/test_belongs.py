"""A click has to do with what was asked, and an icon that is not there is not
found (pilot.related, pilot._honest, here.in_english, grounding)."""

import asyncio
import io

import pytest
from PIL import Image

from freefall.server import grounding, here, pilot
from freefall.types import Frame


@pytest.mark.parametrize("said, name, yes", [
    ("go on my library", "BIBLIOTHÈQUE", True), ("open the settings", "Paramètres utilisateur", True), ("Click on this", "Northgard", True), ("click on the second result", "McGill University", True), ("open Hades", "Hades", True),
    ("Delete the last conversation", "Nouvelle session", False), ("Skip the intro", "Close", False), ("Log out", "Close", False), ("Click on the third video", "Mechanical engineering", False), ("Uninstall Dota", "BIBLIOTHÈQUE", False), ("Click on the refund button", "BIBLIOTHÈQUE", False), ("clique sur le bouton rembourser", "Store", False), ("click on that button", "OK", True), ("click the last link", "Terms", True), ("open the page for the shop", "Terms for the wise", False),
])  # fmt: skip
def test_a_word_of_the_name_was_said(said, name, yes):
    assert pilot.related(said, name) is yes


@pytest.mark.parametrize("name, english", [("Nouvelle session", "New session"), ("LISTE DE SOUHAITS", "Wishlist"), ("Tout refuser", "Reject all"), ("Gérer les téléchargements", "Manage downloads"), ("New session", ""), ("Northgard", ""), ("Se déconnecter", "Log out")])
def test_french_buttons_in_english(name, english):
    assert here.in_english(name) == english


@pytest.mark.parametrize("said, note, status, told", [
    ("Go to the chapter about robots", "Scrolled down.", "done", "I looked further on the page, but I did not find it."), ("scroll down", "Scrolled down.", "done", "Scrolled down."),
    ("Uninstall Dota", "I clicked “BIBLIOTHÈQUE”, but nothing changed on the screen.", "unverified", "I don't see how to do that here. I only clicked “BIBLIOTHÈQUE”, and nothing changed."),
    ("Delete the last conversation.", "Pressed escape.", "done", "I don't see how to do that here. Put the mouse on it and say “click here”, and I'll remember."), ("get out of this menu", "Pressed escape.", "done", "Pressed escape."), ("go to the next one", "Pressed right.", "done", "Pressed right."),
    ("Kick this guy", "Opened “robin7”.", "done", "I opened “robin7”. Is that what you wanted?"), ("open the settings", "Opened “Paramètres”.", "done", "Opened “Paramètres”."),
    ("go on my library", "I clicked “BIBLIOTHÈQUE”, but nothing changed on the screen.", "unverified", "I clicked “BIBLIOTHÈQUE”, but nothing changed on the screen."),
])  # fmt: skip
def test_the_end_is_held_against_what_was_asked(said, note, status, told):
    assert pilot._honest(pilot.Outcome(note, status), said).note == told


@pytest.mark.parametrize("second, found", [("yes", True), ("No.", False)])
def test_an_icon_is_looked_at_twice(second, found):
    class Model:
        supports_images = True
        image_edge = 0
        asked = []

        async def stream(self, messages, images=(), max_tokens=0):
            self.asked.append((messages[0].content, images[0].width))
            yield "[400, 400, 450, 450]" if len(self.asked) == 1 else second

    out = io.BytesIO()
    Image.new("RGB", (800, 600), "white").save(out, "JPEG")
    model = Model()
    model.asked = []

    class Session:
        ax_shown = None

    got = asyncio.run(grounding.point(Session(), model, "the skip button", Frame(out.getvalue(), 800, 600, 0.0), None))
    assert (got is not None) is found and len(model.asked) == 2 and "small piece" in model.asked[1][0] and model.asked[0][1] == 800


@pytest.mark.parametrize("said, name, yes", [("Delete the last conversation.", "New session", True), ("Mute it", "Nouveau message", True), ("start over", "New session", False), ("write to Sarah", "Nouveau message", False), ("open a new tab", "New tab", False), ("read the news", "News", False), ("supprime la dernière conversation", "Nouvelle session", True)])
def test_something_new_has_to_be_asked_for(said, name, yes):
    assert pilot.makes_new(said, name) is yes


def test_videos_are_counted_only_where_there_are_some():
    from test_pilot import table
    from freefall.server import sight
    import screens as S

    without, with_ = table([S.T("Mechanical engineering", 100, 100), S.T("McGill", 100, 200)]), table([S.T("Bread in 5 minutes", 100, 100), S.T("12:04", 100, 200)])
    assert sight.no_videos("click on the third video", without) and not sight.no_videos("click on the third video", with_) and not sight.no_videos("click on the third result", without) and not sight.no_videos("open that video", without)


def test_the_numbers_of_his_own_list_are_not_shown():
    assert pilot._shown("l'onglet [7] bread, voir [note](x)") == "l'onglet bread, voir [note](x)"
