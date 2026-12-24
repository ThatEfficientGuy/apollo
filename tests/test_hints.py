"""“What can I say here?” (server/hints.py). The list promises only what works:
every request in it is given to the part of Apollo that would do it. No model,
no real window."""

import re

import pytest

from freefall import instant
from freefall.server import blender, browser, comfort, dialogs, dictation, discord, drafts, everyday, extras, freecad, godot, hints, marks, menus, misheard, office, painting, player, reading, research, rhythm, shops, spotify, taught, texts, tuning, windows_tasks, playing

IN_FRONT = {
    "files": "File Explorer", "spotify": "Spotify", "steam": "Steam", "epic": "Epic Games Launcher", "blender": "Blender",
    "godot": "Godot", "freecad": "FreeCAD", "excel": "Excel", "writing": "Slack", "text": "Notepad", "discord": "Discord", "dialog": "Notepad",
}  # fmt: skip


@pytest.fixture(autouse=True)
def nothing_shown(monkeypatch):
    apps = ["Notepad", "Brave", "Blender", "Steam", "Discord", "Spotify"]
    monkeypatch.setattr(misheard, "installed", lambda: {misheard._key(a): a for a in apps})
    monkeypatch.setattr(misheard, "learned", lambda cfg: {})
    monkeypatch.setattr(hints, "_last", [])


def _own(subject: str, text: str):
    """What the part for this very program makes of it."""
    if subject == "video":
        return player.match(text, True)
    if subject == "browser":
        return browser.understood(text) or research.understood(text) or reading.understood(text, True)
    if subject == "dialog":
        return dialogs.understood(text, "save")
    if subject == "blender":
        return blender.match(text) or blender.understood(text)
    if subject == "godot":
        return godot.match(text) or godot.understood(text) or playing.wants(text)
    if subject == "paint":
        return painting.match(text) or painting.match(text, True)
    if subject == "freecad":
        return freecad.understood(text)
    if subject == "excel":
        return office.match(text)
    if subject == "discord":
        return discord.understood(text, True) or drafts.idea(text)
    if subject == "text":
        return reading.understood(text, True) or texts.understood(text) or texts._in_editor(text, "Notepad") or menus._LIST.match(text) or dictation._UNDO.match(text)
    if subject == "writing":
        return drafts.change(text) or drafts.idea(text) or drafts.improves(text) or next((r for r in (dictation._STARTS, dictation._STOPS, dictation._SWAPS, dictation._ALL, dictation._UNDO, dictation._TAKE_BACK, dictation._LAST) if r.match(text)), None)
    if subject == "time":
        return rhythm.parse(text) or taught._planned(text)
    return None


def understood_by(subject: str, text: str):
    app = IN_FRONT.get(subject, "Brave")
    return (
        _own(subject, text)
        or shops.understood(text)
        or spotify.match(text, app if subject == "spotify" else "", True)
        or tuning.understood(text)
        or marks.read(text, app)
        or comfort.match(text)
        or dictation._STARTS.match(text)
        or extras.match(text, app)
        or everyday.match(text, app)
        or windows_tasks.match(text)
        or instant.match(text, platform="windows")
    )


ALL = [(s, r) for s, (_, _, _, english, french) in hints.SUBJECTS.items() for r in english + french] + [("", r) for r in hints.EVERYWHERE + hints.PARTOUT]


@pytest.mark.parametrize("subject, request_", ALL)
def test_every_request_in_the_list_is_understood(subject, request_):
    assert understood_by(subject, request_), f"the list promises “{request_}”"


@pytest.mark.parametrize(
    "said, subject, french",
    [
        ("What can I say here?", "", False), ("what can you do", "", False), ("Apollo, what can you do with my files?", "files", False),
        ("what can you do in Blender", "blender", False), ("help me with Excel", "excel", False), ("show me what you can do", "", False),
        ("what can you help me with", "", False), ("tu peux faire quoi", "", True), ("Qu'est-ce que je peux dire ici ?", "", True),
        ("help", "", False), ("what can I say in this program", "", False), ("que peux-tu faire avec mes fichiers", "files", True),
    ],
)  # fmt: skip
def test_ways_to_ask(said, subject, french):
    assert hints.understood(said) == ("show", subject, french)


@pytest.mark.parametrize("said", ["what can you do about the noise", "help me write a letter to my landlord", "what else", "more", "what can I do to sleep better", "help my mother", "what can I say to Sarah", "show me my files", "what can you see here"])
def test_not_about_the_list(said):
    assert hints.understood(said) is None


def test_what_else_goes_on_until_the_end():
    first = hints.answer(hints.understood("what can I say here"), "Brave", "", now=10.0)
    assert "which tabs are open" in first and "what else" in first and "open my history" not in first
    assert hints.understood("what else", now=20.0) == ("more",)
    assert "open my history" in hints.answer(("more",), now=20.0)
    assert "That was all of it" in hints.answer(("more",), now=30.0)
    assert hints.understood("what else", now=500.0) is None  # said much later it is about something else


@pytest.mark.parametrize(
    "app, title, first",
    [
        ("Brave", "Cats - YouTube", "pause"), ("Brave", "Weather", "which tabs are open"), ("Blender", "", "make a snowman"), ("File Explorer", "", "rename this"),
        ("Notepad++", "", "select the second paragraph"), ("Slack", "", "tell Sarah"), ("Epic Games Launcher", "", "what's free on Epic"), ("Steam", "", "library"), ("Calculator", "", "show numbers"), ("Paint", "", "draw a red car"), ("", "", "show numbers"),
    ],
)  # fmt: skip
def test_the_list_is_about_the_program_in_front(app, title, first):
    assert first in hints.answer(("show", "", False), app, title).split("\n")[1]


def test_short_enough_to_read_at_a_glance():
    for subject in hints.SUBJECTS:
        for french in (False, True):
            lines = hints.answer(("show", subject, french)).split("\n")
            assert len(lines) <= 8 and all(len(re.sub("[•“”]", "", x)) < 160 for x in lines)
