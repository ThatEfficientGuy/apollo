"""Windows' own window to save or choose a file (server/dialogs.py), against
a made-up one over a real folder."""

import asyncio
import functools
import json
import re
from pathlib import Path

import pytest
from real_lines import real

from freefall.instant import InstantError, Intent
from freefall.server import dialogs, onscreen, player
from freefall.server.questions import Question


def waits(f):
    @functools.wraps(f)
    def run(*a, **k):
        return asyncio.run(f(*a, **k))

    return run


@pytest.mark.parametrize(
    "said, how",
    [
        ("save", ("save", "", "", "")), ("click on save", ("save", "", "", "")), ("enregistre", ("save", "", "", "")), ("save it as bread", ("save", "bread", "", "")), ("save this as my shopping list", ("save", "my shopping list", "", "")),
        ("save it as bread in Downloads", ("save", "bread", "Downloads", "")), ("save it in Downloads as bread", ("save", "bread", "Downloads", "")), ("save it on the desktop", ("save", "", "the desktop", "")),
        ("save it to my documents and call it report", ("save", "report", "my documents", "")), ("enregistre-le sous pain dans Téléchargements", ("save", "pain", "Téléchargements", "")), ("enregistre-le dans Documents", ("save", "", "Documents", "")),
        ("save it as a PDF in Downloads", ("save", "", "Downloads", "pdf")), ("save it as a pdf called bread", ("save", "bread", "", "pdf")), ("save as png", ("type", "png", True)), ("change the type to jpeg", ("type", "jpeg", False)),
        ("call it report", ("name", "report")), ("the name is budget 2026", ("name", "budget 2026")), ("appelle-le recette de pain", ("name", "recette de pain")),
        ("go to the desktop", ("place", "the desktop")), ("va dans documents", ("place", "documents")), ("new folder called Trips", ("new", "Trips", False)), ("make a new folder called Trips and save it there", ("new", "Trips", True)),
        ("go up", ("up",)), ("cancel", ("cancel",)), ("annule", ("cancel",)), ("what's in here", ("list",)), ("scroll down", None), ("what time is it", None), ("write hello", None),
    ],
)  # fmt: skip
def test_what_is_meant_when_saving(said, how):
    assert dialogs.understood(said, "save") == how


@pytest.mark.parametrize(
    "said, how",
    [
        ("open bread", ("file", "bread")), ("upload the last screenshot", ("file", "the last screenshot")), ("the last screenshot", ("file", "the last screenshot")), ("choose bread and soup", ("file", "bread and soup")), ("ouvre pain", ("file", "pain")),
        ("open the second file", ("nth", 2, "file")), ("pick the first one", ("nth", 1, "")), ("open the last folder", ("nth", -1, "folder")), ("go to Downloads", ("place", "Downloads")), ("open", ("press",)), ("show all files", ("type", "all files", False)), ("what time is it", None),
    ],
)  # fmt: skip
def test_what_is_meant_when_choosing(said, how):
    assert dialogs.understood(said, "open") == how


class Front:
    owner, platform = True, "windows"

    def __init__(self, app):
        self.front_app = lambda: app


def test_without_such_a_window_only_a_name_or_a_place_opens_one(monkeypatch):
    monkeypatch.setattr(dialogs, "shown", lambda: None)
    assert dialogs.read(Front("Notepad"), "save this as hello").keys == ("first", "save", "hello", "", "")
    assert dialogs.read(Front("Notepad"), "save this in Documents").keys[:2] == ("first", "save")
    for text in ("save", "save it", "cancel", "open bread", "go to Downloads", "call it report", "save this in blue"):
        assert dialogs.read(Front("Notepad"), text) is None, text
    assert dialogs.read(Front("Brave"), "save this page as a PDF in Downloads") is None  # browser.py's
    assert dialogs.read(Front("File Explorer"), "save this as hello") is None


def el(role, title, x, y, w=60, h=20, **more):
    return {"role": role, "title": title, "x": x, "y": y, "w": w, "h": h, **more}


class Window:
    """Windows' own: a folder written as the name goes there, an existing
    file is asked about, the program writes the file when it closes."""

    def __init__(self, folder: Path, kind="save", name="note.txt", types="Text (*.txt)"):
        self.folder, self.kind, self.name, self.types = folder, kind, name, types
        self.open, self.asks, self.focus, self.lines, self.got, self.timings, self.state = True, False, False, [], None, [], {}

    capabilities = {"ax.query"}

    def front_app(self):
        return "Notepad"

    def shown(self):
        return (7, self.kind, str(self.folder)) if self.open and not self.asks else None

    def there(self, handle):
        return self.open

    async def look(self, session=None):
        if self.asks:
            return [el("text", "note.txt already exists. Do you want to replace it?", 400, 300), el("button", "Yes", 400, 400, id="CommandButton_6"), el("button", "No", 500, 400, id="CommandButton_7")]
        rows = [el("row", p.name, 10, 100 + i * 20, 200, id=str(i)) for i, p in enumerate(sorted(self.folder.iterdir(), key=lambda p: (p.is_file(), p.name)))]
        return [*rows, el("field", "File name:", 100, 700, 600, id="1001", value=self.name), el("combobox", "Save as type:", 100, 740, 600, id="FileTypeControlHost", value=self.types), el("button", "Save", 700, 780, id="1")]

    async def raw(self, lines):
        real(lines)
        for line in lines:
            self.lines.append(line)
            if m := re.match(r"click (\d+) (\d+)", line):
                x, y = int(m[1]), int(m[2])
                self.focus = 700 <= y <= 720
                if self.asks and x < 460:
                    self.done(self.goal)
                elif 100 <= y < 700:
                    self.name = sorted(self.folder.iterdir(), key=lambda p: (p.is_file(), p.name))[(y - 100) // 20].name
            elif line.startswith("type ") and self.focus:
                self.name = json.loads(line[5:])
            elif line == "press escape":
                self.open = False
            elif line == "press enter":
                self.goal = path = Path(self.name) if re.match(r"[A-Za-z]:|/", self.name) else self.folder / self.name
                if path.is_dir():
                    self.folder, self.name = path, "" if self.kind == "open" else "note.txt"
                elif self.kind == "save" and path.exists():
                    self.asks = True
                else:
                    self.done(path)

    def done(self, path):
        self.open, self.asks, self.got = False, False, path
        if self.kind == "save":
            path.write_text("saved")


@pytest.fixture
def window(monkeypatch, tmp_path):
    for name in ("Recipes", "Trips"):
        (tmp_path / name).mkdir()
    for name in ("bread.txt", "soup.txt"):
        (tmp_path / name).write_text(name)

    def make(**k):
        w = Window(tmp_path, **k)
        monkeypatch.setattr(onscreen, "look", w.look)
        monkeypatch.setattr(dialogs, "shown", w.shown)
        monkeypatch.setattr(dialogs, "_there", w.there)

        async def objection(session, handle):
            return ("note.txt already exists.", await w.look()) if w.asks else ("", [])

        async def click(session, b, item):
            await b.raw([f"click {item.x} {item.y}"])

        monkeypatch.setattr(dialogs, "_objection", objection)
        monkeypatch.setattr(onscreen, "click", click)
        return w

    return make


async def say(w, text):
    return await dialogs.run(w, w, dialogs.read(w, text))


@waits
async def test_save_with_a_name(window, tmp_path):
    w = window()
    assert await say(w, "save it as holiday plan") == f"Saved as “holiday plan.txt” in {tmp_path.name}." and (tmp_path / "holiday plan.txt").exists() and not w.open


@waits
async def test_the_ending_comes_from_the_list_of_types(window, tmp_path):
    w = window(name="Weather in Lyon", types="PDF Document (*.pdf)")
    await say(w, "save it as lyon")
    assert w.got == tmp_path / "lyon.pdf"
    w = window(name="note", types="All files (*.*)")
    await say(w, "save it as lyon2")
    assert w.got == tmp_path / "lyon2"


@waits
async def test_nothing_is_written_over_without_a_yes(window, tmp_path):
    w = window()
    with pytest.raises(Question) as q:
        await say(w, "save it as bread")
    assert w.open and (tmp_path / "bread.txt").read_text() == "bread.txt" and "bread.txt" in q.value.text
    assert "Saved" in await say(w, q.value.answer("yes")) and (tmp_path / "bread.txt").read_text() == "saved"
    w = window(name="soup.txt")
    with pytest.raises(Question):
        await say(w, "save")
    assert (tmp_path / "soup.txt").read_text() == "soup.txt"


@waits
async def test_into_a_folder_and_back(window, tmp_path):
    w = window()
    assert await say(w, "open the Recipes folder") == "In Recipes." and w.folder == tmp_path / "Recipes"
    assert await say(w, "go up") == f"In {tmp_path.name}."
    assert "Beach" in await say(w, "new folder called Beach") and w.folder == tmp_path / "Beach"
    await say(w, "save")
    assert w.got == tmp_path / "Beach" / "note.txt"


@waits
async def test_a_name_alone_does_not_save(window):
    w = window()
    assert "report.txt" in await say(w, "call it report") and w.open and w.name == "report.txt"
    assert "Nothing was saved" in await say(w, "cancel") and not w.open and w.got is None


@waits
async def test_choosing(window, tmp_path):
    w = window(kind="open", name="")
    await say(w, "open the soup file")
    assert w.got == tmp_path / "soup.txt"
    w = window(kind="open", name="")
    await say(w, "open the second file")
    assert w.got == tmp_path / "soup.txt"  # the folders above are not files
    w = window(kind="open", name="")
    assert await say(w, "open the first folder") == "In Recipes." and w.open


@waits
async def test_another_program_can_still_be_opened(window, monkeypatch):
    from freefall.server import files

    monkeypatch.setattr(files, "_by_name", lambda *a, **k: [])
    assert await say(window(), "open Discord") is None and await say(window(kind="open"), "open Discord") is None
    with pytest.raises(InstantError, match="no folder called"):
        await say(window(), "save it in the Dragons folder")


def test_the_button_is_never_a_guess():
    assert dialogs._part([el("button", "Don't save", 1, 1, id="7"), el("button", "Save", 1, 1, id="1")], "1", role="button")["title"] == "Save"
    assert dialogs._part([el("row", "1", 1, 1, id="1")], "1", role="button") is None


def test_intent_carries_the_kind_of_window(monkeypatch):
    monkeypatch.setattr(dialogs, "shown", lambda: (7, "open", "C:\\"))
    assert dialogs.read(Front("Brave"), "the last screenshot") == Intent("dialog", text="the last screenshot", keys=("open", "file", "the last screenshot"))
