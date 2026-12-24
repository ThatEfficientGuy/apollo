"""Files by voice (server/files.py), in a folder made for the test."""

import asyncio
import os
from types import SimpleNamespace as N

import pytest

from freefall.instant import InstantError
from freefall.server import extras, files, windows_tasks
from freefall.server.questions import Question


def way(text, app="explorer"):
    m = extras.match(text, app, False)
    return m.keys[1:] if m is not None and m.keys[:1] == ("file",) else None


@pytest.mark.parametrize(
    "said, keys",
    [
        ("rename this to holiday", ("rename", "this", "holiday")),
        ("call this file budget", ("rename", "this file", "budget")),
        ("renomme ce fichier en vacances", ("rename", "ce fichier", "vacances")),
        ("rename this file to my trip underscore two dot txt", ("rename", "this file", "my trip_two.txt")),
        ("move it to a new folder called Trips", ("move", "it", "a new folder called Trips")),
        ("déplace ça sur le bureau", ("move", "ça", "le bureau")),
        ("copy this to my documents", ("copy", "this", "my documents")),
        ("zip these files", ("zip", "these files", "")),
        ("put this in the trash", ("delete", "this")),
        ("sort by date", ("sort", "date")),
        ("show big icons", ("view", "big icons")),
        ("select the first three files", ("select", "three", "", "")),
        ("open the invoice", ("open here", "the invoice")),
        ("go up one folder", ("up",)),
        ("remonte d'un dossier", ("up",)),
        ("tidy my downloads", ("tidy", "downloads")),
    ],
)
def test_heard_in_a_folder(said, keys):
    assert way(said) == keys


@pytest.mark.parametrize(
    "said, keys",
    [
        ("open the last file I downloaded", ("open", "the last file I downloaded")),
        ("move the last download to my desktop", ("move", "the last download", "my desktop")),
        ("open budget.xlsx", ("open", "budget.xlsx")),
        ("where is the last file I downloaded", ("show", "the last file I downloaded")),
        ("delete the last screenshot", ("delete", "the last screenshot")),
    ],
)
def test_heard_anywhere(said, keys):
    assert way(said, "Brave") == keys


@pytest.mark.parametrize(
    "said",
    ["rename the cube to head", "move this window to the left", "move this to workspace 3", "delete the last sentence", "delete this", "delete what we wrote", "move the cube to the right", "copy this", "open youtube.com", "put it in French", "open the file menu", "remove the third tab", "put the video on full screen", "undo"],
)
def test_not_about_files(said):
    assert way(said, "Brave") is None


@pytest.fixture
def folder(monkeypatch, tmp_path):
    here = tmp_path / "work" / "files"
    here.mkdir(parents=True)
    for i, name in enumerate(("invoice march.pdf", "holiday.jpg", "beach.png", "notes.txt", "Budget 2026.xlsx")):
        (here / name).write_text(name)
        os.utime(here / name, (1_700_000_000 + i, 1_700_000_000 + i))
    for name in ("desktop", "downloads", "documents", "pictures"):
        (tmp_path / name).mkdir()
    state = N(path=here, selected=[], asked=[], binned=[])

    async def look(handle=0):
        return here, [here / n for n in state.selected], 7

    async def ask(fn, most=8.0, **args):
        state.asked.append((fn, args))
        if fn == "explorer.select":
            state.selected = args["names"]
            return len(args["names"])
        return 0

    def to_bin(paths):
        for p in paths:
            state.binned.append(p)
            p.rename(tmp_path / f"bin-{p.name}")

    monkeypatch.setattr(files, "_look", look)
    monkeypatch.setattr(files.host, "ask", ask)
    monkeypatch.setattr(files, "_to_bin", to_bin)
    monkeypatch.setattr(files, "_roots", lambda: [])
    monkeypatch.setattr(files.sys, "platform", "win32")
    monkeypatch.setattr(extras, "_known", lambda name: tmp_path / name)
    monkeypatch.setattr(windows_tasks, "check", lambda session: None)
    files._done.clear()
    files._sorted.clear()

    def say(text, answer=None):
        async def go():
            m = extras.match(text, "explorer", False)
            assert m is not None, text
            try:
                return await files.run(N(), *m.keys[1:])
            except Question as q:
                assert answer, q.text
                return q.text + " " + await q.answer(answer)(N())

        return asyncio.run(go())

    state.say = say
    state.there = lambda: sorted(str(p.relative_to(here)).replace("\\", "/") for p in here.rglob("*"))
    yield state
    files._done.clear()


def test_renamed_moved_and_taken_back(folder):
    folder.say("select the invoice")
    assert folder.selected == ["invoice march.pdf"]
    assert "is called “march bill.pdf” now" in folder.say("rename it to march bill")
    assert "march bill.pdf" in folder.there()
    folder.say("undo")
    assert "invoice march.pdf" in folder.there()
    assert "I see no folder called “Trips”" in folder.say("move the file called holiday to the folder Trips", "yes")
    assert "Trips/holiday.jpg" in folder.there()
    folder.say("undo")
    assert "holiday.jpg" in folder.there()


def test_zipped_and_opened_again(folder):
    folder.selected = ["notes.txt", "beach.png"]
    folder.say("zip these as my things")
    assert "my things.zip" in folder.there()
    folder.say("unzip my things.zip")
    assert {"my things/notes.txt", "my things/beach.png"} <= set(folder.there())


def test_deleting_asks_and_uses_the_bin(folder):
    said = folder.say("delete the file called notes", "yes")
    assert said.startswith("Put “notes.txt” from files in the recycle bin?") and "undo" in said
    assert [p.name for p in folder.binned] == ["notes.txt"]


def test_tidy_asks_and_can_be_taken_back(folder):
    before = folder.there()
    assert "Put the 5 files of files into folders by kind" in folder.say("tidy this folder by type", "yes")
    assert "Pictures/beach.png" in folder.there() and "Documents/notes.txt" in folder.there()
    folder.say("undo")
    assert folder.there() == before


def test_the_first_ones_are_the_first_on_the_screen(folder):
    files._sorted[7] = "prop:-System.DateModified;"
    folder.say("select the first two files")
    assert folder.selected == ["Budget 2026.xlsx", "notes.txt"]
    files._sorted[7] = ""
    folder.say("select the first two files")
    assert folder.selected == ["beach.png", "Budget 2026.xlsx"]


def test_windows_itself_is_left_alone(monkeypatch, tmp_path):
    monkeypatch.setattr(files, "_roots", lambda: [tmp_path / "Windows"])
    (tmp_path / "Windows" / "System32").mkdir(parents=True)
    for path in (tmp_path / "Windows", tmp_path / "Windows" / "System32"):
        with pytest.raises(InstantError, match="leave it alone"):
            files._allowed(path)


def test_an_archive_cannot_write_elsewhere(tmp_path):
    import zipfile

    with zipfile.ZipFile(tmp_path / "bad.zip", "w") as z:
        z.writestr("../outside.txt", "x")
    with pytest.raises(InstantError, match="outside"):
        files._unzip(tmp_path / "bad.zip")
    assert not (tmp_path.parent / "outside.txt").exists()


@pytest.mark.parametrize("said, way_", [("go back", "left"), ("Go back to the previous folder.", "left"), ("reviens en arrière", "left"), ("dossier précédent", "left"), ("go forward", "right"), ("take me back", "left")])
def test_back_in_a_folder(said, way_):
    found = files.match(said, "File Explorer")
    assert found.kind == "press" and found.keys == ("option", way_) and files.match(said, "Discord") is None


@pytest.mark.parametrize("name", ["Back (Alt + Left Arrow)", "Précédent (Alt + Flèche gauche)", "Back"])
@pytest.mark.parametrize("enabled", [True, False])
def test_the_back_button_by_its_long_name(monkeypatch, name, enabled):
    from freefall.server import onscreen

    clicked = []

    async def look(session):
        return [{"role": "button", "title": name, "x": 20, "y": 60, "w": 30, "h": 30, "enabled": enabled}, {"role": "button", "title": "Back up now (files)", "x": 1, "y": 1, "w": 9, "h": 9}]

    async def click(session, brain, item):
        clicked.append((item.x, item.y))

    monkeypatch.setattr(onscreen, "look", look)
    monkeypatch.setattr(onscreen, "click", click)
    note = asyncio.run(onscreen.go_through_history(None, None, "left"))
    assert (note, clicked) == (("", [(35, 75)]) if enabled else ("There is no page to go back to.", []))


# Ordinary words of a day with files (2026-12-24). "Copy the path" made a second file.
def test_the_path_is_copied_and_no_file_is_made(folder, monkeypatch):
    from freefall.server import comfort

    put = []
    monkeypatch.setattr(comfort, "put", put.append)
    folder.selected = ["notes.txt"]
    before = folder.there()
    assert folder.say("copy the path") == "The path of “notes.txt” is copied."
    assert folder.say("copy the path of this folder") == "The path of this folder is copied."
    assert put == [str(folder.path / "notes.txt"), str(folder.path)] and folder.there() == before


def test_which_one_and_what_is_it(folder):
    assert folder.say("which one is the newest").startswith("“Budget 2026.xlsx”, from ")
    assert folder.selected == ["Budget 2026.xlsx"]
    assert folder.say("which file is the biggest") == "“invoice march.pdf”, 17 bytes."
    folder.selected = ["notes.txt"]
    assert folder.say("what is this file").startswith("“notes.txt” is a document, ")


@pytest.mark.parametrize("said, keys", [("show the biggest files", ("sort", "biggest")), ("make the icons bigger", ("view", "extra large icons")), ("make the icons a bit smaller", ("view", "small icons"))])
def test_shown_another_way(said, keys):
    assert way(said) == keys


def test_a_search_in_a_folder_is_for_a_file():
    assert extras.match("search for invoice", "explorer", False).keys == ("find file", "invoice")
    assert extras.match("search for invoice", "Brave", False) is None
