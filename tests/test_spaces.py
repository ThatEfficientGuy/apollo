"""Workspaces and windows in plain words (server/spaces.py), with GlazeWM and
on a plain Windows (plain_windows.py): the user wants Apollo on a Windows 10
and 11 without GlazeWM and Zebar too (2026-12-24)."""

import asyncio

import pytest
import screens as S
from plain_windows import Plain, plain
from world import World, living

from freefall.server import spaces

WINDOWS = [("Discord", "General - Discord"), ("Spotify", "Spotify Free"), ("notepad", "list.txt - Notepad")]


def on_plain(monkeypatch, tmp_path, *said, desktops=2, away=(3,)):
    w = Plain(windows=WINDOWS, away=away, desktops=desktops)
    w.windows[0]["title"] = "A page - Brave"

    async def go():
        async with plain(w, monkeypatch, tmp=tmp_path) as (_, ask):
            return [await ask(x) for x in said]

    out = asyncio.run(go())
    told = " ".join(says for _, says in out).casefold()
    assert not any(x in told for x in ("glaze", "zebar", "did not answer")), told
    return out, w


@pytest.mark.parametrize("said, what", [
    ("go to the next workspace", ("next",)), ("Next desktop.", ("next",)), ("va sur le bureau suivant", ("next",)), ("go to the previous workspace", ("before",)), ("go back to the workspace I was on", ("before",)), ("workspace to the left", ("previous",)),
    ("Which workspace am I on?", ("which",)), ("sur quel bureau je suis ?", ("which",)), ("what windows are open?", ("open",)), ("What do I have open right now?", ("open",)), ("quelles fenêtres sont ouvertes ?", ("open",)), ("what's on workspace three?", ("on", "3")),
    ("what is on this workspace", ("on", "")), ("bring Discord here", ("here", "Discord")), ("amène Discord ici", ("here", "Discord")), ("add a new desktop", ("new",)), ("go to an empty workspace", ("new",)), ("ferme ce bureau", ("shut",)), ("go to the window on the right", ("side", "right")), ("la fenêtre de gauche", ("side", "left")),
])  # fmt: skip
def test_how_it_is_said(said, what):
    found = spaces.match(said)
    assert found is not None and found.keys == ("spaces", *what)


@pytest.mark.parametrize("said", ["go to the desktop", "show me my desktop", "show the desktop", "go to the next tab", "next", "go back", "bring it here", "put this window on the right", "what is open source", "make a new folder on the desktop", "where am I going tonight", "open Discord", "what is on my desk", "bring me the news"])
def test_what_is_something_else(said):
    assert spaces.match(said) is None


def test_a_day_without_glazewm(monkeypatch, tmp_path):
    says = lambda *a, **k: on_plain(monkeypatch, tmp_path, *a, **k)[0][-1]  # noqa: E731
    assert says("go to the next workspace") == (["desktop 2"], "Desktop 2.")
    assert says("go to the next workspace", desktops=1, away=())[1].startswith("You have only one desktop.")
    assert says("which workspace am I on?")[1] == "You are on desktop 1, with Brave, Discord and Spotify."
    assert says("what windows are open?")[1] == "Here: Brave, Discord and Spotify. On desktop 2: Notepad."
    assert says("add a new desktop") == (["new desktop"], "Desktop 3, a new one.")
    assert says("close this desktop", desktops=1, away=())[1] == "This is the only desktop, so it stays."
    assert "Windows does not let me bring it over" in says("bring Notepad here")[1]
    assert says("bring Discord here") == (["front Discord"], "Discord is in front.")
    assert says("va sur le bureau suivant")[1] == "Bureau 2."


@pytest.mark.parametrize("said, did", [
    ("go to workspace 2", "desktop 2"), ("close Discord", "close Discord"), ("put Discord on the right", "half right Discord"), ("where is Spotify?", "front Spotify"), ("swap the two windows", "half right brave"), ("ferme Discord", "close Discord"),
])  # fmt: skip
def test_windows_does_it_itself(monkeypatch, tmp_path, said, did):
    assert did in on_plain(monkeypatch, tmp_path, said)[0][0][0]


def test_with_glazewm_the_same_words(monkeypatch, tmp_path):
    w = World("brave", {"start": [S.T("A page", 100, 100)]}, windows=WINDOWS)
    w.used = ["1", "3"]

    async def go():
        async with living(w, monkeypatch, tmp=tmp_path) as (_, ask):
            return [(await ask(x))[1] for x in ("go to the next workspace", "which workspace am I on?", "go back to the workspace before", "close this workspace")]

    out = asyncio.run(go())
    assert out[0] == "Workspace 3." and out[1].startswith("You are on workspace 3") and out[2] == "Workspace 1." and "closes by itself" in out[3]
