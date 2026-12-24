"""Closing by name on Windows: at once when it is clear, a question in words
when it is not, and never by force (server/windows_tasks.py, questions.py)."""

import asyncio
import uuid
from unittest.mock import AsyncMock

import pytest
from brain_host import as_brain_host
from test_instant import client, send, until
from test_windows_direct import session

from freefall.instant import InstantError
from freefall.server import questions, windows_tasks as tasks
from freefall.server.questions import Question


def window(process, title="", cls="Chrome_WidgetWin_1", focus=False, handle=None):
    return dict(
        processName=process,
        title=title or process,
        className=cls,
        hasFocus=focus,
        handle=handle or uuid.uuid4().int % 99999,
        id=str(uuid.uuid4()),
        displayState="shown",
        x=100,
        y=50,
        width=800,
        height=600,
    )


BRAVE = "Cats - YouTube - Brave"


class Desk:
    """GlazeWM with these windows. `stays` ignore a request to close."""

    def __init__(self, *rows, stays=()):
        self.rows, self.stays, self.sent = list(rows), stays, []

    async def cli(self, *args):
        if args == ("query", "windows"):
            return {"windows": [dict(w) for w in self.rows]}
        assert args[0] == "command" and args[1] == "--id" and args[3:] == ("close",), args
        self.sent.append(args[2])
        self.rows = [w for w in self.rows if w["id"] != args[2] or w["processName"] in self.stays]
        return {}


def run(desk, phrase, monkeypatch, s=None):
    monkeypatch.setattr(tasks, "cli", desk.cli)
    return asyncio.run(tasks.run(s or session(), tasks.match(phrase)))


@pytest.mark.parametrize(
    "phrase, process",
    [
        ("Close Blender.", "blender"),
        ("Okay, can you close the Brave browser please?", "brave"),
        ("quit chat gpt", "ChatGPT"),
        ("Ferme Brave s'il te plaît", "brave"),
        ("close steam", "steamwebhelper"),
        ("Okay, close the file explorer.", "explorer"),
        ("close this window", "brave"),
    ],
)
def test_a_clear_name_closes_at_once(phrase, process, monkeypatch):
    s = session()
    desk = Desk(
        window("blender", "untitled - Blender 5.3"),
        window("brave", BRAVE, focus=True),
        window("ChatGPT", "ChatGPT"),
        window("steamwebhelper", "Steam", "SDL_app"),
        window("explorer", "Documents", "CabinetWClass"),
        window("explorer", "", "Shell_TrayWnd"),
    )
    target = next(w["id"] for w in desk.rows if w["processName"] == process)
    assert run(desk, phrase, monkeypatch, s).startswith("Closed")
    assert desk.sent == [target]
    s.request.assert_not_awaited()  # no approval window


@pytest.mark.parametrize(
    "phrase, rows, words",
    [
        ("close brave", [window("brave", "Mail - Brave"), window("brave", BRAVE)], "Which one"),
        ("close blander", [window("blender", "Blender")], "Did you mean"),
        ("close youtube", [window("brave", BRAVE)], "Did you mean Brave"),
        ("close it", [window("brave", BRAVE, focus=True)], "Do you want me to close Brave"),
        ("close everything", [window("brave"), window("blender")], "all 2 open windows"),
        ("close the terminal", [window("WindowsTerminal", "build")], "still be running"),
        ("close palworld", [window("PalServer", "Palworld", "ConsoleWindowClass")], "still be running"),
    ],
)
def test_a_doubt_is_asked_in_words_and_closes_nothing(phrase, rows, words, monkeypatch):
    desk = Desk(*rows)
    with pytest.raises(Question, match=words):
        run(desk, phrase, monkeypatch)
    assert desk.sent == []


def test_a_web_page_cannot_name_itself_blender(monkeypatch):
    """A page writes its own title: words in one only lead to a question."""
    desk = Desk(window("brave", "Blender - tutorial - Brave"))
    with pytest.raises(Question):
        run(desk, "close blender", monkeypatch)
    assert desk.sent == []


def test_a_save_dialog_is_left_to_the_user(monkeypatch):
    desk = Desk(window("blender"), stays=("blender",))
    with pytest.raises(InstantError, match="asking to save"):
        run(desk, "close blender", monkeypatch)
    assert len(desk.sent) == 1  # asked once, never forced


def test_unknown_names_list_what_is_open(monkeypatch):
    with pytest.raises(InstantError, match="Open now: Brave"):
        run(Desk(window("brave", BRAVE)), "close photoshop", monkeypatch)


def test_freefall_never_closes_itself_or_the_bar(monkeypatch):
    desk = Desk(window("freefall-app", "Freefall", focus=True), window("zebar", "zebar"))
    with pytest.raises(InstantError):
        run(desk, "close freefall app", monkeypatch)
    with pytest.raises(InstantError):
        run(desk, "close this window", monkeypatch)
    assert desk.sent == []


@pytest.mark.parametrize(
    "phrase",
    ["close this tab", "close the menu", "close your eyes", "Don't close Brave",
     "close Brave and delete my files", "he said close Brave", "close the file", "close the popup in Brave"],
)  # fmt: skip
def test_what_is_not_a_window_is_not_closed_here(phrase):
    assert tasks.match(phrase) is None


def test_stop_between_two_windows(monkeypatch):
    s = session()
    desk = Desk(window("brave", "a"), window("brave", "b"))
    real = desk.cli

    async def cli(*args):
        out = await real(*args)
        s.stopping = s.stopping or args[0] == "command"
        return out

    desk.cli = cli
    with pytest.raises(InstantError):
        run(desk, "close all brave windows", monkeypatch, s)
    assert len(desk.sent) == 1


# ---- the answer


def ask():
    return Question("?", [("Mail - Brave", "mail"), ("Cats - YouTube - Brave", "cats")], every="all")


@pytest.mark.parametrize(
    "said, chosen",
    [
        ("The second one.", "cats"), ("2", "cats"), ("Two.", "cats"), ("the first", "mail"), ("one", "mail"),
        ("the YouTube one", "cats"), ("all of them", "all"), ("No.", False), ("no don't", False),
        ("yes", None), ("Brave", None), ("open Steam", None),
    ],
)  # fmt: skip
def test_which_one(said, chosen):
    assert ask().answer(said) == chosen


@pytest.mark.parametrize(
    "said, chosen",
    [
        ("Yes.", "go"), ("Yeah, do it", "go"), ("Oui", "go"), ("yes please", "go"), ("nope", False), ("non", False),
        ("don't do it", False), ("yes but not that one", None), ("yesterday I went out", None), ("open Brave", None),
    ],
)  # fmt: skip
def test_yes_or_no(said, chosen):
    assert Question("?", [("", "go")]).answer(said) == chosen


async def rest(s):
    while s.turn_busy():
        await asyncio.sleep(0.01)


async def ask_and_answer(ws, s, desk, answer):
    s.platform = "windows"
    await send(ws, "input.text.append", text="close blander")
    assert "Did you mean Blender" in (await until(ws, "say"))["text"]
    await until(ws, "task.updated", state="done")
    await rest(s)
    assert desk.sent == [] and s.asking is not None
    await send(ws, "input.text.append", text=answer)


@pytest.mark.parametrize("answer, closed", [("yes", 1), ("no", 0)])
def test_the_next_request_answers(answer, closed, monkeypatch):
    as_brain_host(monkeypatch, "windows")
    desk = Desk(window("blender", "Blender"))
    monkeypatch.setattr(tasks, "cli", desk.cli)

    async def check():
        async with client("drive") as (ws, s):
            await ask_and_answer(ws, s, desk, answer)
            assert ("Closed" if closed else "left it") in (await until(ws, "say"))["text"]
            await until(ws, "task.updated", state="done")
            assert len(desk.sent) == closed and s.asking is None

    asyncio.run(asyncio.wait_for(check(), 20))


def test_a_changed_window_is_not_closed_by_a_late_yes(monkeypatch):
    as_brain_host(monkeypatch, "windows")
    desk = Desk(window("blender", "Blender"))
    monkeypatch.setattr(tasks, "cli", desk.cli)

    async def check():
        async with client("drive") as (ws, s):
            s.platform = "windows"
            await send(ws, "input.text.append", text="close blander")
            await until(ws, "say")
            await rest(s)
            desk.rows[0]["title"] = "thesis - Blender"
            await send(ws, "input.text.append", text="yes")
            assert "changed" in (await until(ws, "error"))["message"]
            assert desk.sent == []

    asyncio.run(asyncio.wait_for(check(), 20))


def test_a_question_lapses(monkeypatch):
    q = Question("?", [("", "go")])
    assert not q.lapsed
    monkeypatch.setattr(questions.time, "monotonic", lambda: q.asked + questions.WAIT_S + 1)
    assert q.lapsed


def test_the_cursor_is_sent_to_the_close_button(monkeypatch):
    s = session()
    s.aim = AsyncMock()
    run(Desk(window("blender", "Blender")), "close blender", monkeypatch, s)
    s.aim.assert_awaited_once_with("Closing Blender", (100 + 800 - 24, 50 + 16))


# ---- workspaces, as they were heard on 2026-12-22


@pytest.mark.parametrize(
    "phrase, number",
    [
        ("Go in the workstation for.", "4"),
        ("Go in Alt press 5.", "5"),
        ("Switch to workstation 5", "5"),
        ("Go in alt plus four.", "4"),
        ("Go on workspace too.", "2"),
        ("Switch to workspace number three", "3"),
        ("Va sur l'espace de travail quatre", "4"),
    ],
)
def test_misheard_workspaces(phrase, number):
    intent = tasks.match(phrase)
    assert (intent.kind, intent.text) == ("workspace", number)


def test_a_near_miss_is_asked_about(monkeypatch):
    with pytest.raises(Question, match="workspace 5"):
        run(Desk(), "Go an alt press file.", monkeypatch)


@pytest.mark.parametrize("phrase", ["press alt+tab", "go to work", "wait for four seconds"])
def test_other_requests_are_no_workspace(phrase):
    assert tasks.match(phrase) is None
