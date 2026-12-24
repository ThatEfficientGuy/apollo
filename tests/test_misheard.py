"""Requests with a pause in the middle, or with a longer beginning
(server/misheard.py; the user's test of 0.4.5, 2026-12-23)."""

import pytest

from freefall.server import misheard, smalltalk


@pytest.mark.parametrize(
    "said, meant",
    [
        ("Open.carre.", "Open carre."),
        ("Go in, Steam.", "Go in Steam."),
        ("Open, Viande, En poche.", "Open Viande En poche."),
        ("When I want Discord, you need to open Discord.", "Open Discord"),
        ("whenever I say Steam, you should open it", "Open Steam"),
        ("You need to close Discord", "Close Discord"),
        ("so you should open Steam", "Open Steam"),
    ],
)
def test_a_pause_or_a_longer_beginning_changes_nothing(said, meant):
    # The user's test of 0.4.5: 4 to 10 s through the model.
    assert misheard.accent(said) == meant


@pytest.mark.parametrize("said", ["When I say chat, you open Discord.", "You should open Steam?", "You should have opened Discord.", "Open it. Then close it.", "Close it, this is bad", "If I want Spotify, open Discord"])
def test_what_means_something_else_stays(said):
    assert misheard.accent(said) == said


def test_no_program_is_asked_about_with_its_own_name(monkeypatch):
    monkeypatch.setattr(misheard, "known_names", lambda: {"steam": "Steam"})
    assert misheard.did_you_mean("Steam") is None


@pytest.mark.parametrize("said", ["You need to understand the context when you see Discord on the screen.", "You should be more careful", "Tu dois faire plus attention"])
def test_advice_is_no_task(said):
    assert smalltalk._advice(said)


@pytest.mark.parametrize("said", ["You need to understand that when I say chat you open Discord", "Should you be more careful?", "You need to open Discord", "you be better"])
def test_other_words_are_no_advice(said):
    assert not smalltalk._advice(said)
