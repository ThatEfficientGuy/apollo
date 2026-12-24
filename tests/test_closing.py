"""What was closed comes back when the user did not want that (server/closing.py)."""

import asyncio

import pytest
import screens as S
from world import World, living

from freefall.server import browser, closing

T = S.T


@pytest.fixture(autouse=True)
def nothing_closed_before():
    closing.forget()
    yield
    closing.forget()


@pytest.mark.parametrize("said", [
    "No, don't close.", "No", "no, bring it back", "bring Brave back", "I didn't want you to close it", "I didn't mean that", "undo", "wrong window", "reopen it", "open it again", "why did you close Brave?", "you closed the wrong one",
    "rouvre-le", "non ferme pas", "je voulais pas que tu fermes", "No, don't clothes the browser.", "bring back my tabs", "hey, don't close the app!", "No, you shouldn't have closed it",
])  # fmt: skip
def test_they_want_it_back(said):
    closing.windows(["Brave"], 22)
    assert closing.read(said) is not None


@pytest.mark.parametrize("said", ["open Steam", "close Steam too", "no, open Discord", "bring Discord back", "don't close Steam", "No, it's fine", "go back to YouTube", "I didn't sleep well", "Nope, close the tab"])
def test_that_is_something_else(said):
    closing.windows(["Brave"], 22)
    assert closing.read(said) is None


def test_undo_and_no_mean_it_only_right_after():
    closing.windows(["Brave"], 22)
    assert closing.read("open Steam") is None
    assert [closing.read(s) for s in ("undo", "no", "go back")] == [None] * 3 and closing.read("bring it back") is not None


def test_dont_is_about_the_last_thing_that_was_to_be_closed():
    closing.tabs(1)
    assert closing.read("Okay, close the app.") is None  # and that one failed
    assert closing.read("No, don't close.") is None


def test_nothing_was_closed_or_long_ago():
    assert closing.read("No, don't close.") is None
    closing.windows(["Brave"], 22)
    closing._last[0].at -= 600
    assert closing.read("bring it back") is None


@pytest.mark.parametrize("said, how", [
    ("Close the tab you were in", ("here",)), ('Yeah, close the tab "URN" right now.', ("here",)), ("I close the current tab.", ("here",)), ("close the tab I'm in", ("here",)), ("close the tab that I'm on right now", ("here",)), ("close the one I'm looking at", ("here",)),
    ("ferme l'onglet où je suis", ("here",)), ("ferme l'onglet actuel", ("here",)), ("close that tab we're in", ("here",)), ("close the page I was on", ("here",)),
    ("close the tab about urns", ("close", "urns")), ("close the YouTube tab", ("close", "YouTube")), ("close the first tab", ("close", "1")), ("close the one about cats", None), ("close the other tabs", ("close many", "others", False)),
])  # fmt: skip
def test_the_tab_in_front_is_not_called_so(said, how):
    assert browser.understood(said) == how


class Browser(World):
    """A browser that keeps what was closed last."""

    def __init__(self, tabs):
        self.tabs, self.gone, self.there = list(tabs), [], True
        super().__init__("brave", {"start": []}, windows=[("Steam", "Steam")], listed=True)
        self.windows[0]["title"] = "voir-anime.to 8 - Brave"

    def things(self):
        if self.windows[self.front]["processName"] != "brave":
            return []
        return [dict(role="tab", title=t, x=20 + 150 * i, y=10, w=140, h=24) for i, t in enumerate(self.tabs)] + [dict(role="document", title="page", x=0, y=90, w=1900, h=900)]

    async def cli(self, *args):
        if args[:2] == ("command", "--id") and args[3:] == ("close",) and self.windows[0]["id"] == args[2]:
            self.gone.append(self.tabs)
        return await super().cli(*args)

    def line(self, line):
        if line == 'open "Brave"' and self.windows[0]["processName"] != "brave":
            self.did.append("open Brave")
            self.windows.insert(0, dict(id="00000000-0000-0000-0000-000000000077", processName="brave", title="New Tab - Brave"))
            self.front, self.tabs = 0, ["New Tab"]
            return None
        if line == "press control+w":
            self.gone.append([self.tabs.pop()])
        if line == "press control+shift+t" and self.gone:
            self.tabs = self.tabs + self.gone.pop()
        return super().line(line)


def talk(monkeypatch, tmp_path, w, *asked):
    async def run():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            return [await ask(a) for a in asked]

    return asyncio.run(asyncio.wait_for(run(), 60))


MANY = [f"voir-anime.to {i}" for i in range(9)]


def test_close_the_app_with_many_tabs_is_asked_and_no_keeps_it(monkeypatch, tmp_path):
    first, second = talk(monkeypatch, tmp_path, w := Browser(MANY), "Okay, close the app.", "No, don't close.")
    assert first[0] == [] and "9 tabs" in first[1] and second[0] == [] and len(w.windows) == 2


def test_only_this_tab_is_an_answer(monkeypatch, tmp_path):
    _, second = talk(monkeypatch, tmp_path, w := Browser(MANY), "close the app", "only this tab")
    assert second[0] == ["press control+w"] and len(w.tabs) == 8


def test_no_dont_close_brings_the_browser_back_with_its_tabs(monkeypatch, tmp_path):
    closed, _, back = talk(monkeypatch, tmp_path, w := Browser(MANY), "close Brave", "Hmm, wait a second", "No, don't close Brave.")
    assert "9 tabs" in closed[1] and "bring it back" in closed[1]
    assert back[0][:2] == ["open Brave", "press control+shift+t"] and set(MANY) <= set(w.tabs) and "is back, with its 9 tabs" in back[1]


def test_a_browser_that_brings_its_tabs_by_itself_gets_no_second_set(monkeypatch, tmp_path):
    class Brave(Browser):
        def line(self, line):
            error = super().line(line)
            if line == 'open "Brave"':
                asyncio.get_running_loop().call_later(0.8, lambda: setattr(self, "tabs", self.gone.pop()))
            return error

    _, back = talk(monkeypatch, tmp_path, w := Brave(MANY), "close Brave", "No, don't close.")
    assert back[0] == ["open Brave"] and w.tabs == MANY and "with its 9 tabs" in back[1]


def test_a_tab_comes_back_too(monkeypatch, tmp_path):
    one, two = talk(monkeypatch, tmp_path, w := Browser(MANY), "Close the tab you were in", "no, bring it back")
    assert one[0] == ["press control+w"], one
    assert "press control+shift+t" in two[0] and len(w.tabs) == 9


def test_another_program_is_opened_again(monkeypatch, tmp_path):
    w = World("Notepad", {"start": []}, {"open Notepad": "start"}, windows=[("Steam", "Steam")])
    one, two = talk(monkeypatch, tmp_path, w, "close Notepad", "no no, I didn't want that")
    assert "Closed Notepad" in one[1] and two[0], two
    assert "open Notepad" in two[0] and "open again" in two[1]


@pytest.mark.parametrize("said, asks", [("close this tab", False), ("I close the current tab", False), ("Close the tab you were in", False), ("ferme l'onglet où je suis", False)])
def test_closing_one_tab_needs_no_second_yes(monkeypatch, tmp_path, said, asks):
    (one,) = talk(monkeypatch, tmp_path, w := Browser(MANY), said)
    assert ("?" in one[1]) is asks and one[0] == ["press control+w"] and len(w.tabs) == 8


def test_a_plan_that_closes_a_tab_is_still_asked_about(monkeypatch, tmp_path):
    """The planner presses it by itself: the safety check asks as before, or it is not done at all."""
    from test_pilot import Model

    from freefall.server import session as session_module

    monkeypatch.setattr(session_module, "get_provider", lambda *a, **k: Model("press ctrl+w", 'say "Done."'))
    (one,) = talk(monkeypatch, tmp_path, w := Browser(MANY), "hmm, do something about those cartoons over there for me")
    assert one[0] == [] and len(w.tabs) == 9
