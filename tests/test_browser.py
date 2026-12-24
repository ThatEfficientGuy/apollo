"""The browser by voice (server/browser.py): what is meant, and what is done
with the tabs, against a made-up window that opens and closes them."""

import asyncio
import functools
import re

import pytest
from real_lines import real

from freefall.instant import InstantError, Intent
from freefall.server import browser, onscreen, player
from freefall.server.questions import Question


def waits(f):
    @functools.wraps(f)
    def run(*a, **k):
        return asyncio.run(f(*a, **k))

    return run


@pytest.mark.parametrize(
    "said, how",
    [
        ("which tabs are open", ("list",)), ("what tabs do I have open", ("list",)), ("quels onglets sont ouverts", ("list",)), ("how many tabs are open", ("count",)),
        ("go to the YouTube tab", ("go", "YouTube")), ("Can you switch to my Gmail tab, please?", ("go", "Gmail")), ("the invoice tab", ("go", "invoice")), ("go to the tab with the weather", ("go", "weather")),
        ("va sur l'onglet YouTube", ("go", "YouTube")), ("search my tabs for invoice", ("go", "invoice")), ("go to the second tab", ("go", "2")), ("tab 3", ("go", "3")), ("tab number four", ("go", "4")), ("va sur le deuxième onglet", ("go", "2")),
        ("close the YouTube tab", ("close", "YouTube")), ("ferme l'onglet de la météo", ("close", "météo")), ("close the third tab", ("close", "3")), ("close all YouTube tabs", ("close all", "YouTube", False)),
        ("close the other tabs", ("close many", "others", False)), ("close all the other tabs", ("close many", "others", False)), ("ferme les autres onglets", ("close many", "others", False)), ("close the tabs to the right", ("close many", "right", False)),
        ("reopen the last tab", ("reopen", 1)), ("reopen the last three tabs", ("reopen", 3)), ("rouvre l'onglet que j'ai fermé", ("reopen", 1)), ("bring back the tab I just closed", ("reopen", 1)),
        ("pin this tab", ("menu", "", "pin")), ("mute the YouTube tab", ("menu", "YouTube", "mute")), ("coupe le son de l'onglet YouTube", ("menu", "YouTube", "mute")), ("duplicate this tab", ("menu", "", "duplicate")),
        ("move this tab to a new window", ("menu", "", "window")), ("put the invoice tab next to this one", ("menu", "invoice", "split")), ("move this tab to the end", ("shift", "last")),
        ("go back two pages", ("history", "left", 2)), ("zoom to 150 percent", ("zoom", 150)), ("zoom at 80%", ("zoom", 80)), ("find invoice on this page", ("find", "invoice")), ("cherche facture dans la page", ("find", "facture")),
        ("how many times is bread on this page", ("find", "bread")), ("next match", ("match", "control+g")), ("next result", ("match", "control+g")), ("make the page full screen", ("full", "on")), ("exit full screen", ("full", "off")),
        ("open my bookmarks", ("press", "control+shift+o", "Your bookmarks.")), ("show the bookmarks bar", ("bar", "on")), ("cache la barre de favoris", ("bar", "off")), ("translate this page into French", ("translate", "french")),
        ("traduis cette page en français", ("translate", "français")), ("save this page as a PDF", ("pdf", "", "")), ("enregistre la page en PDF dans Documents", ("pdf", "", "Documents")), ("save this page as a PDF called bread in Downloads", ("pdf", "bread", "Downloads")), ("open a new window", ("press", "control+n", "A new window.")),
    ],
)  # fmt: skip
def test_what_is_meant(said, how):
    assert browser.understood(said) == how


@pytest.mark.parametrize(
    "said, page",
    [
        ("open the browser settings", "settings"), ("open the privacy settings of Brave", "settings/privacy"), ("change the search engine", "settings/search"), ("show my extensions", "extensions/"),
        ("search my history for bread", "history/?q="), ("find the page about bread I visited yesterday", "history/?q="), ("search my bookmarks for recipes", "bookmarks/?q="),
    ],
)  # fmt: skip
def test_the_browsers_own_pages(said, page):
    assert browser.understood(said)[:2] == ("page", page)


@pytest.mark.parametrize(
    "said",
    ["open Discord", "close Brave", "close the window", "mute", "mute it", "open Spotify", "go to YouTube", "new tab", "next tab", "close this tab", "close the tab", "go to workspace 2", "open settings", "open the settings", "open my downloads",
     "search for blue shoes", "open a new tab and search for cats", "open github.com in a new tab", "translate this into French", "summarize this page", "go back", "find my keys", "pin this message", "move this window to workspace 3", "copy the link",
     "open the first result", "search my files for invoice", "scroll down", "save the file as a PDF", "write a message to Tom about the tabs", "open a private window", "what's on this page"],
)  # fmt: skip
def test_the_rest_goes_the_usual_way(said):
    assert browser.understood(said) is None


def test_clearing_the_history_only_opens_the_page_for_it():
    act, where, _, said = browser.understood("clear my browsing data")
    assert act == "page" and where == "settings/clearBrowserData" and "cleared nothing" in said


def test_only_in_a_browser():
    class S:
        owner, platform = True, "windows"

        def __init__(self, app):
            self.front_app = lambda: app

    assert browser.read(S("Brave"), "which tabs are open").kind == "browser"
    assert browser.read(S("Google Chrome"), "which tabs are open") and browser.read(S("Microsoft Edge"), "which tabs are open")
    assert browser.read(S("Notepad"), "which tabs are open") is None and browser.read(S("Discord"), "zoom to 150 percent") is None


def test_the_title_without_what_the_browser_adds():
    assert browser.plain("Inbox (3) - Test Mail - Memory usage - 18.4 MB") == "Inbox (3) - Test Mail"
    assert browser.plain("Jazz radio - Right view - Memory usage - 23.1 MB") == "Jazz radio"
    assert browser.plain("Cats - YouTube - Audio playing") == "Cats - YouTube"
    assert browser.shown("Cats - YouTube - Brave") == "Cats - YouTube" and browser.shown("News - Google Chrome") == "News"
    assert browser.shown("Plans and 3 more pages - Personal - Microsoft​ Edge") == "Plans and 3 more pages"


# ------------------------------------------------------------- a made-up window


def el(role, title, x, y, w=30, h=28, **more):
    return {"role": role, "title": title, "x": x, "y": y, "w": w, "h": h, **more}


class Window:
    """Tabs that open, close and move as a browser's do."""

    MENU = ["New tab to the right", "Move tab to new window", "Duplicate", "Pin", "Mute tab", "Close other tabs"]

    def __init__(self, *tabs, here=0, stuck=()):
        self.tabs, self.here, self.menu, self.gone, self.lines, self.said, self.stuck, self.timings, self.zoom = list(tabs), here, None, [], [], [], stuck, [], 100

    capabilities = {"ax.query"}

    def front_app(self):
        return "Brave"

    async def look(self, session=None):
        out = [el("document", "page", 0, 80, 1900, 900), el("tab", "a tab of the page", 100, 300), el("button", "New Tab", 1680, 0), el("field", "Address and search bar", 400, 46, 900, value="https://test/")]
        out += [el("tab", t + (" - Memory usage - 12 MB" if i == self.here else ""), 4 + i * 100, 0, 98, 40) for i, t in enumerate(self.tabs)]
        if self.zoom != 100:
            out.append(el("button", f"Zoom: {self.zoom}%", 1400, 46))
        if self.menu is not None:
            out += [el("menuitem", m, 300, 28 * (i + 1), 250) for i, m in enumerate(self.MENU)]
        return out

    async def raw(self, lines):
        real(lines)
        for line in lines:
            self.lines.append(line)
            if m := re.fullmatch(r"click (\d+) (\d+)(?: (\w+))?", line):
                x, y, button = int(m[1]), int(m[2]), m[3]
                if self.menu is not None:
                    self.said.append((self.menu, self.MENU[y // 28 - 1]))
                    self.menu = None
                elif y < 40 and (i := (x - 4) // 100) < len(self.tabs):
                    if button == "middle":
                        if self.tabs[i] not in self.stuck:
                            now = self.tabs[self.here]
                            self.gone.append(self.tabs.pop(i))
                            self.here = self.tabs.index(now) if now in self.tabs else min(i, len(self.tabs) - 1)
                    elif button == "right":
                        self.menu = self.tabs[i]
                    else:
                        self.here = i
            elif line == "press control+shift+t" and self.gone:
                self.tabs.append(self.gone.pop())
                self.here = len(self.tabs) - 1
            elif line in ("press control+0", "press control+=", "press control+-"):
                steps = [67, 75, 80, 90, 100, 110, 125, 133, 150, 175] if self.lines[0] == "with 133" else [67, 75, 80, 90, 100, 110, 125, 150, 175]
                self.zoom = 100 if line[-1] == "0" else steps[steps.index(self.zoom) + (1 if line[-1] == "=" else -1)]


@pytest.fixture
def window(monkeypatch):
    def make(*tabs, **k):
        w = Window(*tabs, **k)
        monkeypatch.setattr(onscreen, "look", w.look)
        monkeypatch.setattr(player, "_title", lambda: w.tabs[w.here] + " - Brave")

        async def click(session, b, item):
            await b.raw([f"click {item.x} {item.y}"])

        monkeypatch.setattr(onscreen, "click", click)
        return w

    return make


async def do(w, text):
    return await browser.run(w, w, Intent("browser", text=text, keys=browser.understood(text)))


TABS = ("Inbox - Mail", "Cats - YouTube", "Invoice 2231", "Dogs - YouTube", "Weather")


@waits
async def test_go_to_a_tab(window):
    w = window(*TABS)
    assert await do(w, "go to the invoice tab") == "“Invoice 2231”." and w.here == 2
    assert await do(w, "go to the invoice tab") == "You are on it: “Invoice 2231”."
    assert "One of 2" in await do(w, "go to the YouTube tab") and w.here == 1
    await do(w, "go to the YouTube tab")
    assert w.here == 3  # said again: the next one
    await do(w, "go to the fifth tab")
    assert w.here == 4
    with pytest.raises(InstantError, match="only 5 tabs"):
        await do(w, "go to tab 8")


@waits
async def test_a_tab_is_closed_only_when_one_is_meant(window):
    w = window(*TABS)
    assert "Closed “Invoice 2231”" in await do(w, "close the invoice tab") and w.gone == ["Invoice 2231"]
    with pytest.raises(Question) as q:
        await do(w, "close the YouTube tab")
    assert "Cats" in q.value.text and w.gone == ["Invoice 2231"]
    assert q.value.answer("the second one") == "close tab 3" and q.value.answer("all of them") == "close all the YouTube tabs, yes"
    assert await do(w, "close all the YouTube tabs, yes") == "Closed 2 tabs." and w.tabs == ["Inbox - Mail", "Weather"]
    with pytest.raises(InstantError, match="No open tab"):
        await do(w, "close the bank tab")
    assert w.tabs == ["Inbox - Mail", "Weather"]


@waits
async def test_closing_many_asks_first_and_keeps_the_one_in_front(window):
    w = window(*TABS, here=2)
    with pytest.raises(Question) as q:
        await do(w, "close the other tabs")
    assert len(w.tabs) == 5 and "4 other tabs" in q.value.text
    await do(w, q.value.answer("yes"))
    assert w.tabs == ["Invoice 2231"]
    w = window(*TABS, here=2)
    assert "2 tabs" in await do(w, "close the tabs to the right, yes") and w.tabs == list(TABS[:3])
    assert "It is back" in await do(w, "reopen the tab I just closed") and len(w.tabs) == 4


@waits
async def test_a_page_that_does_not_want_to_leave_is_told(window):
    w = window(*TABS, stuck=("Weather",))
    with pytest.raises(InstantError, match="still there"):
        await do(w, "close the weather tab")
    with pytest.raises(InstantError, match="3 of 4 closed"):
        await do(w, "close the other tabs, yes")


@waits
async def test_the_menu_of_a_tab(window):
    w = window(*TABS)
    assert await do(w, "pin this tab") == "Pinned." and w.said == [("Inbox - Mail", "Pin")]
    assert "Weather" in await do(w, "mute the weather tab") and w.said[-1] == ("Weather", "Mute tab")
    assert await do(w, "unpin this tab") == "It is not pinned." and w.lines[-1] == "press escape"
    w.menu = None
    with pytest.raises(InstantError, match="does not have that"):
        await do(w, "use vertical tabs")


@waits
@pytest.mark.parametrize("first", ["with 133", "without"])
async def test_zoom_says_what_the_browser_shows(window, first):
    # Brave has a step at 133 % and older ones do not.
    w = window(*TABS)
    w.lines.append(first)
    assert await do(w, "zoom to 150 percent") == "150 percent." and w.zoom == 150
    assert await do(w, "zoom to 60") == "67 percent, the nearest there is." and w.zoom == 67


def test_only_our_own_address_is_loaded_without_a_question():
    from freefall.commands import parse_line
    from freefall.server.dispatch import WireGate

    gate = WireGate.__new__(WireGate)
    gate.fast_path, gate.mode, gate.ours = True, "mutating", ""
    gate.keys_down = lambda cmd, held=(): set(cmd.args["keys"])
    gate.mouse_held = gate.held_keys = lambda held=(): False
    enter, sends = parse_line("press enter", width=100, height=100), parse_line("press control+enter", width=100, height=100)
    assert gate.fast_allow(enter) is None
    gate.ours = "an address"
    assert gate.fast_allow(enter) and gate.fast_allow(sends) is None
    assert gate.fast_allow(parse_line('type "bread.txt"', width=100, height=100)) and gate.fast_allow(parse_line('type "a\\nb"', width=100, height=100)) is None
