"""Skills: notes for the whole computer ("Everywhere") and for apps a request
names, so a full-screen session (where the client never names the app in
front) still gets them; one note can be deleted; and the guards that a user's
"put Blender in Alt+5" run went past."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from freefall.app_notes import EVERYWHERE, AppNotes, AppNotesError
from freefall.brain.prompt import build_context
from freefall.commands import Command, parse_line
from freefall.server.dispatch import REPEATS, RECOVERY_HINTS, WireSink, recoverable
from freefall.types import Frame

GLAZE = "GlazeWM: Alt+Shift+N moves the focused window to workspace N; Alt+N only switches to workspace N."
BLENDER = "Add a sphere: Shift+A, then Mesh, then UV Sphere."


@pytest.fixture
def notes(tmp_path):
    store = AppNotes(tmp_path / "app-notes.json")
    store.add(EVERYWHERE, GLAZE)
    store.add("Blender", BLENDER)
    store.add("Mail", "Sign emails with Best, Sam")
    return store


def test_a_turn_gets_everywhere_then_the_front_app_then_apps_the_task_names(notes):
    # Full screen: nothing in front is known. The task names Blender.
    assert notes.for_turn(None, "In blender delete the cube and put a sphere") == [
        (EVERYWHERE, [GLAZE]),
        ("Blender", [BLENDER]),
    ]
    # The user's other request: Everywhere carries the GlazeWM shortcut.
    assert notes.for_turn(None, "Put blender in Alt + 5")[0] == (EVERYWHERE, [GLAZE])
    # The app in front comes before named ones, and nothing is given twice.
    assert [a for a, _ in notes.for_turn("mail", "copy this into Blender")] == [EVERYWHERE, "Mail", "Blender"]
    assert [a for a, _ in notes.for_turn("Blender", "in blender add a cube")] == [EVERYWHERE, "Blender"]
    # Whole words only: "mailbox" is not Mail.
    assert [a for a, _ in notes.for_turn(None, "empty the mailbox")] == [EVERYWHERE]


def test_a_broken_file_gives_no_notes_not_a_failed_task(tmp_path):
    path = tmp_path / "app-notes.json"
    path.write_text("{not json", encoding="utf-8")
    assert AppNotes(path).for_turn("Blender", "blender") == []


def test_one_note_can_be_deleted_and_the_app_goes_with_its_last(notes):
    notes.add("Blender", "Delete with X, then Delete.")
    assert notes.delete("blender", 1) == ("Blender", ["Delete with X, then Delete."])
    assert notes.delete("Blender", 1) == ("Blender", [])
    assert "Blender" not in notes.all()
    with pytest.raises(AppNotesError):
        notes.delete("Mail", 5)
    with pytest.raises(AppNotesError):
        notes.delete("Nothing", 1)


def test_the_cli_deletes_one_note_as_json(tmp_path, monkeypatch, capsys):
    from freefall import cli

    monkeypatch.setenv("FREEFALL_DATA_DIR", str(tmp_path))
    assert cli.main(["notes", "--json", "add", "Blender", BLENDER]) == 0
    assert cli.main(["notes", "--json", "add", "Blender", "Two"]) == 0
    capsys.readouterr()
    assert cli.main(["notes", "--json", "delete", "Blender", "1"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and out["apps"] == {"Blender": ["Two"]}


def test_everywhere_notes_are_labelled_for_this_computer():
    frame = Frame(b"jpg", 100, 100, 0.0)

    def ctx(task, notes):
        return build_context(
            task=task, frame=frame, turn=1, max_turns=5, held="", confirmed=[], feedback=[], app_notes=notes
        )

    text = ctx("put blender in alt+5", [(EVERYWHERE, [GLAZE]), ("Blender", [BLENDER])])
    assert "The user's notes for this computer" in text and f"- {GLAZE}" in text
    assert "The user's notes for Blender" in text and f"- {BLENDER}" in text
    # The old single pair still works.
    assert "notes for Mail" in ctx("x", ("Mail", ["Sign"]))


@pytest.mark.parametrize(
    "title, repeats",
    [
        ("Put blender in Alt + 5", False),  # names a key, counts nothing
        ("Move it to workspace 3", False),
        ("Open YouTube in 3 tabs", True),
        ("press plus 3 times", True),
        ("click it again", True),
        ("click 2x", True),
    ],
)
def test_only_a_count_or_a_repeat_word_allows_repeats(title, repeats):
    assert bool(REPEATS.search(title)) is repeats


def _session(title):
    frame = SimpleNamespace(seq=1, t=0, width=100, height=100, meta={})
    return SimpleNamespace(
        platform="windows",
        mode="drive",
        local=False,
        target_app="",
        clock=SimpleNamespace(now=lambda: 1),
        ring=SimpleNamespace(newest=lambda: frame, changed_after=lambda t: frame),
        tasks=SimpleNamespace(get=lambda i: SimpleNamespace(title=title)),
        current=1,
        validate_mode=lambda mode: None,
        frame_hold=lambda frame: None,
        label=AsyncMock(),
        request=AsyncMock(return_value={"ok": True, "observed": {"via": "hid-events"}}),
        cmd_id="c_1",
        acted=[],
        action_times=[],
    ), frame


def test_a_shortcut_runs_at_most_twice_unless_the_task_asks(monkeypatch):
    async def run(title, line):
        session, frame = _session(title)
        sink = WireSink(session)
        cmd = parse_line(line, width=100, height=100)
        return [(await sink.execute(cmd, frame)).error for _ in range(4)]

    # The user's run: Alt+5 ten times. Now the third is refused.
    assert asyncio.run(run("Put blender in Alt + 5", "press alt+5")) == [
        None,
        None,
        "repeated_shortcut",
        "repeated_shortcut",
    ]
    assert asyncio.run(run("press ctrl+z 4 times", "press ctrl+z")) == [None] * 4
    # Plain keys are not shortcuts: arrows and Return move through lists.
    assert asyncio.run(run("go down the list", "press down")) == [None] * 4
    assert asyncio.run(run("type capitals", "press shift+a")) == [None] * 4


def test_a_refused_shortcut_lets_the_planner_go_on_even_in_drive():
    assert recoverable("repeated_shortcut", "drive") == RECOVERY_HINTS["repeated_shortcut"]
    assert "user's notes" in RECOVERY_HINTS["repeated_shortcut"]


def test_a_shortcut_line_parses_as_expected():
    assert isinstance(parse_line("press alt+shift+5", width=10, height=10), Command)
