"""Notes, reminders at an hour, folders, "do that again": without a model."""

import asyncio
from datetime import datetime
from types import SimpleNamespace as N

import pytest

from freefall.server import cues, extras, here, onscreen, pc
from freefall.server.front import FrontTable
from freefall.server.questions import Question
from freefall.server.session import Session

NOW = datetime(2026, 12, 22, 15, 10)  # a Tuesday


def extra(text, app="Brave", field=False):
    found = extras.match(text, app, field)
    return None if found is None else found.keys if found.kind == "pc" and found.text == "extra" else (found.kind, found.text or found.keys)


@pytest.mark.parametrize(
    "said, keys",
    [
        ("Take a note: call the dentist", ("note", "notes", "call the dentist")),
        ("write down that I need milk", ("note", "notes", "I need milk")),
        ("add milk and eggs to my shopping list", ("note", "shopping list", "milk and eggs")),
        ("what's on my shopping list?", ("notes", "shopping list")),
        ("what are my notes", ("notes", "notes")),
        ("remove milk from my shopping list", ("unnote", "shopping list", "milk")),
        ("create a new folder called School in my documents", ("new folder", "School", "documents")),
        ("open the folder where my pictures are", ("folder", "pictures")),
        ("search my computer for budget.xlsx", ("find file", "budget.xlsx")),
        ("where is my resume.docx", ("find file", "resume.docx")),
        ("empty the recycle bin", ("empty bin",)),
        ("make the screen brighter", ("brightness", "+20")),
        ("set the brightness to 40%", ("brightness", "40")),
        ("why is my computer so slow", ("busy",)),
        ("put Discord and Brave side by side", ("side by side", "discord", "brave")),
        ("start a stopwatch", ("stopwatch", "start")),
        ("pick a number between 5 and 9", ("number", "5", "9")),
        ("what did I ask you before", ("before",)),
        ("show my clipboard history", ("press", ("win", "v"))),
        ("switch to the other window", ("press", ("option", "tab"))),
    ],
)
def test_what_is_understood(said, keys):
    assert extra(said) == keys


@pytest.mark.parametrize(
    "said",
    [
        "write a note in Discord", "add the blue mug to my cart", "add this video to my playlist", "put salt and pepper together",
        "show the menu and the list", "make it bold", "write the date", "send it", "open the file", "what does this button mean",
        "delete this file", "log out", "clear the list", "translate this in French", "write a story about notes",
    ],
)  # fmt: skip
def test_what_is_left_to_the_others(said):
    assert extra(said) is None


def test_writing_keys_only_while_writing():
    assert extra("make it bold", "Discord", True) == ("press", ("control", "b"))
    assert extra("send it", "Discord", True) == ("press", ("return",))
    assert extra("send it", "Notepad", True) is None  # Enter there is a new line
    assert extra("write the date", "Notepad", True)[0] == "type"
    assert extra("make it bold", "Windows Terminal", True) is None


@pytest.mark.parametrize(
    "said, at",
    [
        ("remind me tomorrow at 9 to call mom", "2026-12-23 09:00"),
        ("remind me to call mom at 5", "2026-12-22 17:00"),
        ("remind me at 5:30 pm to leave", "2026-12-22 17:30"),
        ("remind me on friday to pay rent", "2026-12-25 09:00"),
        ("remind me tonight to call Sam", "2026-12-22 19:00"),
        ("wake me up at 7", "2026-12-23 07:00"),
        ("wake me up tomorrow at 5", "2026-12-23 05:00"),
        ("set an alarm for 7 am", "2026-12-23 07:00"),
        ("remind me at 3 to eat", "2026-12-23 15:00"),
        ("rappelle-moi demain à 9h d'appeler maman", "2026-12-23 09:00"),
    ],
)
def test_the_hour_that_is_meant(said, at, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(*NOW.timetuple()[:5])

    monkeypatch.setattr(extras, "datetime", Clock)
    name, when, _ = extra(said)
    assert name == "remind" and when[:16].replace("T", " ") == at


def test_a_reminder_without_an_hour_is_asked_about():
    assert extra("remind me to buy 2 apples")[0] == "answered"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(extras, "_known", lambda name: tmp_path)
    return tmp_path


def test_notes_are_kept_in_a_file_people_can_open(home):
    assert extras.read_notes("notes") == "Your notes are empty."
    extras.add_note("notes", "call the dentist.")
    extras.add_note("shopping list", "milk, eggs and bread")
    assert (home / "Apollo" / "Notes.txt").read_text("utf-8") == "Call the dentist\n"
    assert extras.read_notes("shopping list") == "Your shopping list: Milk; Eggs; Bread."
    assert extras.drop_note("shopping list", "eggs") == "Removed “Eggs”."
    assert "don't see" in extras.drop_note("shopping list", "salt")
    extras.drop_note("notes", "")
    assert extras.read_notes("notes") == "Your notes are empty."


def test_a_list_is_cleared_only_after_a_yes(home):
    extras.add_note("notes", "one")
    session = N(mode="drive")
    with pytest.raises(Question) as asked:
        asyncio.run(extras.run(session, "clear notes", "notes"))
    assert extras._lines("notes") == ["One"]
    assert asyncio.run(asked.value.answer("yes")(session)) == "Your notes are empty now."


def test_a_folder_is_made_once_and_only_with_a_real_name(home):
    assert "Made the folder “School”" in extras.new_folder("School", "documents")
    assert (home / "School").is_dir() and "already" in extras.new_folder("School", "documents")
    for name in ("a/b", "..", "con", "x."):
        with pytest.raises(extras.InstantError):
            extras.new_folder(name, "documents")


def test_a_new_folder_goes_into_the_folder_in_front(home, monkeypatch, tmp_path):
    """With a folder open, "new folder called Trips" went to the desktop."""
    from freefall.server import files

    here = tmp_path / "open one"
    here.mkdir()
    seen, shown, binned = [(here, [], 7)], [], []

    async def look(handle=0):
        return seen[0]

    async def show(handle, paths):
        shown.append((handle, paths))

    async def aim(*a):
        return None

    monkeypatch.setattr(files, "_look", look)
    monkeypatch.setattr(files, "_show", show)
    monkeypatch.setattr(files, "_to_bin", binned.extend)
    monkeypatch.setattr(extras, "_known", lambda name: home)
    from freefall.server import windows_tasks

    monkeypatch.setattr(windows_tasks, "aim", aim)
    monkeypatch.setattr(windows_tasks, "check", lambda s: None)
    asked = extras.match("New folder called Trips.", "File Explorer")
    assert asked.keys == ("new folder", "Trips", "here")
    said = asyncio.run(extras.run(N(mode="drive"), *asked.keys))
    assert (here / "Trips").is_dir() and not (home / "Trips").exists() and "in open one" in said and shown == [(7, [here / "Trips"])]
    files._done.pop().back()
    assert binned == [here / "Trips"]
    assert "already" in asyncio.run(extras.run(N(mode="drive"), *asked.keys)) and len(shown) == 1
    seen[0] = (None, [], 0)  # the bare desktop is also called Explorer
    assert "on your desktop" in asyncio.run(extras.run(N(mode="drive"), *asked.keys)) and (home / "Trips").is_dir()


def test_a_reminder_outlives_the_app(tmp_path, monkeypatch):
    said = []
    monkeypatch.setattr(pc, "_sound", lambda: None)
    monkeypatch.setattr(pc, "_box", said.append)
    session = N(cfg=N(data_dir=str(tmp_path)))

    async def main():
        extras.set_reminder(session, datetime.now().replace(year=2099), "call my mom")
        assert len(extras._kept(session.cfg)) == 1
        for job in list(pc._timers):  # Freefall is closed
            job.cancel()
        pc._timers.clear()
        extras._keep(session.cfg, [{"at": "2020-01-01T09:00:00", "what": "feed the cat"}])
        monkeypatch.setattr(extras, "_brought", False)
        extras.bring_back(session)
        await asyncio.sleep(2.5)
        assert said == ["Reminder: feed the cat."] and extras._kept(session.cfg) == []
        for job in list(pc._timers):
            job.cancel()

    asyncio.run(main())


def test_do_that_again(monkeypatch):
    monkeypatch.setattr(extras, "asked", type(extras.asked)(maxlen=6))
    assert extras.again("do that again") is None
    extras.remember("open Discord")
    extras.remember("do that again")
    assert extras.again("Do that again.") == "open Discord" and extras.again("open Brave") is None
    assert "open Discord" in asyncio.run(extras.run(N(mode="drive"), "before"))


def test_spoken_ones_are_requests():
    for said in ("add milk to my shopping list", "remind me tomorrow at 9 to call mom", "make the screen brighter"):
        assert cues._known(said)
    assert not cues._known("good morning")


# ------------------------------------------- a chat that is not on the screen


def el(role, title, y, **more):
    return dict(role=role, title=title, x=100, y=y, w=300, h=40, **more)


def test_the_place_to_go_to():
    assert here.place("I want you to go in the conversation called quiet corner") == "quiet corner"
    assert here.place("open my chat with Sarah") == "Sarah"
    assert here.place("press save") is None and here.place("open the file menu") is None


@pytest.mark.parametrize(
    "result, said, lines",
    [
        ("Quiet Corner, message de groupe", "Opened quiet corner.", ["press control+k", 'type "quiet corner"', "press #2"]),
        ("Shaving tips", None, ["press control+k", 'type "quiet corner"', "press escape"]),
        ("Quiet Corner, voice channel", None, ["press control+k", 'type "quiet corner"', "press escape"]),
    ],
)
def test_a_hidden_discord_chat_is_found_with_its_own_search(result, said, lines, monkeypatch):
    def table(*rows):
        return FrontTable("t", 1, 1920, 1080, dict(enumerate(rows, 1)))

    first = [el("link", "Sarah", 100)]
    box = el("combobox", "Quick switcher", 10)
    shown = [table(*first, box)] + [table(box, el("row", result, 60), *first)] * 8

    class Front:
        async def read(self, frame, request):
            return shown.pop(0)

    sent = []

    class Brain:
        async def raw(self, batch):
            sent.extend(batch)

    async def quick(_):
        return None

    monkeypatch.setattr(asyncio, "sleep", quick)
    monkeypatch.setattr(onscreen, "failed", lambda b: False)
    me = N(front_app=lambda: "Discord", ring=N(newest=lambda: None))
    assert asyncio.run(Session._jump(me, Brain(), Front(), None, table(*first), "go in quiet corner")) == said
    assert sent == lines
