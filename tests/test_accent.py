"""What speech recognition writes for a strong French accent (server/misheard.py:
accent, surely). The user: "I need him to understand me better"."""

import pytest

from freefall.server import misheard

APPS = ("Steam", "Discord", "Brave", "Notepad", "Calculator", "Spotify", "Blender", "FreeCAD", "Godot", "Paint", "ChatGPT", "Creality Print", "Claude", "Settings", "File Explorer", "Epic Games Launcher", "Northgard", "Palworld", "Photos", "Maps", "Calendar", "Mail")


@pytest.mark.parametrize("heard, meant", [
    ("Clothes the window.", "Close the window."), ("Close ze window", "Close the window"), ("Claus Discord", "Close Discord"), ("Hopen Steam", "Open Steam"), ("Scroll done", "scroll down"), ("okay, scroll dawn", "okay, scroll down"), ("Scroll hup", "scroll up"), ("Go bag", "go back"), ("Mute ze sound", "Mute the sound"), ("Moot the sound", "Mute the sound"),
    ("Volume at tirty", "Volume at thirty"), ("Put the volume to sirty percent", "Put the volume to thirty percent"), ("Next sung", "Next song"), ("Poze the music", "Pause the music"), ("Pose the video please", "Pause the video please"), ("Workspace tree", "Workspace three"), ("Go to workspace for", "Go to workspace four"), ("Move it to workspace too", "Move it to workspace two"),
    ("Minimize zis window", "Minimize this window"), ("Open a new tap", "Open a new tab"), ("Close the tap", "Close the tab"), ("Clothes zis tap", "Close this tab"), ("What time is hit?", "what time is it?"), ("open a new top", "open a new tab"),
])  # fmt: skip
def test_what_was_meant(heard, meant):
    assert misheard.accent(heard) == meant and misheard.accent(meant) in (meant, meant.capitalize(), meant.casefold())


@pytest.mark.parametrize("said", [
    "Write clothes for the window", "I like this song", "Pose for the picture", "open the top", "go to the top", "go to the bag shop", "search for ze best pizza", "school is done", "The next son of the king", "open a tape recorder", "open the last tape", "tell Paul I need new clothes", "volume", "play free fall",
    "Pause", "open mine craft", "take this", "move it to the top", "send zis to Paul", "type ze window", "Open Discord", "what time is the game", "", "clothes", "I bought clothes and a bag", "stop", "goat", "close the door",
])  # fmt: skip
def test_what_stays_as_it_is(said):
    assert misheard.accent(said) == said


@pytest.fixture
def apps(monkeypatch):
    here = {misheard._key(a): a for a in APPS}
    monkeypatch.setattr(misheard, "installed", lambda: here)
    monkeypatch.setattr(misheard, "known_names", lambda: here)


@pytest.mark.parametrize("heard, app", [
    ("stim", "Steam"), ("Steem", "Steam"), ("Spotty fi", "Spotify"), ("not bad", "Notepad"), ("calculate her", "Calculator"), ("pent", "Paint"), ("pains", "Paint"), ("brev", "Brave"), ("god oh", "Godot"), ("north guard", "Northgard"), ("chat gipity", "ChatGPT"),
    ("the video", None), ("a banana", None), ("my school", None), ("google", None), ("chrome", None), ("word", None), ("excel", None), ("the pod bay doors", None), ("music", None), ("images", None), ("the menu", None), ("firefox", None), ("a new window", None), ("it", None),
])  # fmt: skip
def test_the_one_program_that_is_meant(heard, app, apps):
    assert misheard.surely(heard) == app
