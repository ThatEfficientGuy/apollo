"""What the user means is the app behind Freefall's own window, known by its
name, and Discord by the ways speech recognition writes it (user report)."""

from types import SimpleNamespace as N

import pytest

from freefall.server import here, misheard, windows_tasks
from freefall.server.front import FrontTable
from freefall.server.questions import Half


@pytest.fixture(autouse=True)
def apps(monkeypatch):
    known = {"discord": "Discord", "brave": "Brave", "steam": "Steam"}
    monkeypatch.setattr(misheard, "installed", lambda: known)
    monkeypatch.setattr(misheard, "known_names", lambda: known)


@pytest.mark.parametrize(
    "heard, meant",
    [
        ("there is a discussion in this cloud called quiet corner. Open it.", "Open the discussion called quiet corner in Discord"),
        ("Minimize this curve.", "Minimize Discord."),
        ("Put this card in full screen", "Put Discord in full screen"),
        ("close this cloud and open brave", "close Discord and open brave"),
        ("Not put it in full screen.", "Now put it in full screen."),
        ("add this card to my cart", "add this card to my cart"),
        ("Pick a card, this card is nice", "Pick a card, this card is nice"),
        ("Do not put it there", "Do not put it there"),
    ],
)
def test_what_was_heard_is_put_right(heard, meant):
    assert misheard.repair(heard) == meant


def table(*names):
    rows = {n: dict(role="link", title=name, x=10, y=30 * n, w=80, h=24) for n, name in enumerate(names, 1)}
    front = FrontTable("t", 1, 1920, 1080, rows, False)
    front.shown = list(rows)
    return front


@pytest.mark.parametrize(
    "said",
    ["Go in the quiet corner convoy.", "Open the conversation called quiet corner.", "Go in quiet corner.", "Open the discussion called quiet corner"],
)
def test_the_conversation_is_found(said):
    steps = here.resolve_all(said, table("Friends", "Quiet Corner (message de groupe), 1 membre", "general"))
    assert [s.line for s in steps] == ["press #2"]


def test_a_request_inside_another_app():
    assert here.inside("Open the discussion called quiet corner in Discord") == ("Discord", "Open the discussion called quiet corner")
    assert here.inside("in Discord, go in quiet corner") == ("Discord", "go in quiet corner")
    assert here.inside("open notes.txt in Notepad") is None
    assert here.a_chat("open the conversation called quiet corner") and not here.a_chat("open the settings")


@pytest.mark.parametrize("said", ["Put Discord in full screen.", "Full screen Discord", "maximize like put Discord in full screen", "make Discord full screen"])
def test_full_screen_by_name(said):
    found = windows_tasks.match(said)
    assert (found.kind, found.text, found.keys) == ("arrange", "maximize", ("discord",))


def test_which_conversation_is_asked():
    half = Half.of("Open the converse")
    assert half.text == "Which conversation?"
    assert half.answer("quiet corner") == "Open the conversation called quiet corner"


def test_the_window_behind_freefall_is_the_one_meant():
    def window(name, **more):
        return {"processName": name, "displayState": "shown", "state": {"type": "tiling"}, **more}

    rows = [window("Discord"), window("Brave", displayState="hidden"), window("Notepad")]
    s = N(state={"frontmost_bundle": "windows.discord"})
    assert windows_tasks.in_front(s, rows) == [rows[0]]
    rows[2]["hasFocus"] = True
    assert windows_tasks.in_front(s, rows) == [rows[2]]
    assert windows_tasks.in_front(N(state={}), rows[:2]) == []
