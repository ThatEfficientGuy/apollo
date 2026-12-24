import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from freefall.controls import missing_control, named_actions, single_press
from freefall.commands import Command
from freefall.server.dispatch import WireSink


@pytest.fixture
def table():
    return SimpleNamespace(
        truncated=False,
        elements={
            1: {"role": "field", "label": "Name"},
            2: {"role": "button", "title": "Press me"},
        },
    )


def test_named_request(table):
    assert named_actions("Type Ada Lovelace in the Name field, then click the Press me button.", table) == [
        'type #1 "Ada Lovelace"',
        "press #2",
    ]
    # "the button" is the only button on screen.
    assert named_actions("Write hello in the name box and then press the button.", table) == [
        'type #1 "hello"',
        "press #2",
    ]
    assert named_actions("Click the Press me button.", table) == ["press #2"]
    assert named_actions("Enter Ada into Name field", table) == ['type #1 "Ada"']


def test_quoted_text_is_typed_exactly(table):
    # FF-001: inside quotes the user's spacing is data, not noise: the two
    # spaces of "Ada  Lee" must reach the type command unchanged.
    assert named_actions('Type "Ada  Lee" in the Name field', table) == ['type #1 "Ada  Lee"']
    # Outside quotes, runs of whitespace are still collapsed.
    assert named_actions("Type    Rome   in   the   Name    field", table) == ['type #1 "Rome"']
    # Embedded newlines and tabs inside a quoted value are refused, never typed.
    assert not named_actions('Type "Ada\nLee" in the Name field', table)
    assert not named_actions('Type "Ada\tLee" in the Name field', table)
    # Inside quotes those words are ordinary text, not ambiguity.
    assert named_actions('Type "Ben and Jerry" in the Name field', table) == ['type #1 "Ben and Jerry"']
    # Ambiguous wording is still refused.
    assert not named_actions("Type my name in Name", table)
    # A secret field is still refused even for innocuous text.
    table.elements[3] = {"role": "field", "label": "Password"}
    assert not named_actions("Type hello in the Password field", table)
    del table.elements[3]


def test_untrusted_or_ambiguous(table):
    task = "Type Ada in the Name field then click the Press me button"
    table.elements[3] = table.elements[2]
    assert not named_actions(task, table)
    del table.elements[3]
    for change in ({"value": "Ada"}, {"enabled": False}, {"layer": "dialog"}):
        table.elements[1].update(change)
        assert not named_actions(task, table)
        table.elements[1].pop(next(iter(change)))
    table.truncated = True
    assert not named_actions(task, table)


def test_background_duplicate_never_reaches_client():
    async def run():
        frame = SimpleNamespace(seq=1, t=0, width=100, height=100, meta={})
        session = SimpleNamespace(
            platform="windows",
            mode="background",
            local=False,
            target_app="brave",
            clock=SimpleNamespace(now=lambda: 1),
            ring=SimpleNamespace(newest=lambda: frame),
            validate_mode=lambda mode: None,
            frame_hold=lambda frame: None,
            label=AsyncMock(),
            request=AsyncMock(return_value={"ok": True, "observed": {"via": "ax-value-verified"}}),
            cmd_id="c_1",
            acted=[],
            action_times=[],
        )
        sink = WireSink(session)
        args = dict(table="t", el=1, text="Ada", element=dict(role="field", id="name", x=1, y=1, w=10, h=10))
        cmd = Command("el_type", args, 'type #1 "Ada"', 0)
        assert (await sink.execute(cmd, frame)).write_verified
        args["element"]["value"] = "Ada"
        assert (await sink.execute(cmd, frame)).error == "duplicate_write"
        assert (
            await sink.execute(Command("type", {"text": "Ada"}, 'type "Ada"', 0), frame)
        ).error == "background_browser_keys"
        assert session.request.await_count == 1

    asyncio.run(run())


def test_wordings_from_the_live_benchmark(table):
    # Each of these fell through to the planner before, which pressed twice or
    # did nothing (benchmark, qwen3.5:9b).
    both = ['type #1 "Blue"', "press #2"]
    assert named_actions("Put Blue in Name, then click Press me once.", table) == both
    assert named_actions("Enter Blue in Name and then click the button once.", table) == both
    assert named_actions("Click the only button once.", table) == ["press #2"]
    assert named_actions("Tap the Press me button just once!", table) == ["press #2"]
    # "press X" without "button" may name a key: it stays an instant key press.
    assert named_actions("press enter", table) == []
    # More than one button: "the button" names none of them.
    table.elements[3] = {"role": "button", "title": "Cancel"}
    assert named_actions("Click the only button once.", table) == []


def test_missing_named_controls_are_refused_not_guessed(table):
    assert missing_control("Click the Export button.", table) == "Export button"
    assert missing_control("Type Rome in the City field", table) == "City field"
    assert missing_control("Type Rome in the City field, then click the Press me button", table) == "City field"
    # Present, or not named explicitly as a control: the planner decides.
    assert missing_control("Click the Press me button.", table) is None
    assert missing_control("Click Export", table) is None
    assert missing_control("Type Rome in City", table) is None
    assert missing_control("Export the report as a PDF", table) is None
    # A name on another kind of element is not missing.
    table.elements[3] = {"role": "link", "title": "Export"}
    assert missing_control("Click the Export button.", table) is None
    # An incomplete table cannot prove that something is absent.
    table.truncated = True
    assert missing_control("Click the Settings button.", table) is None
    table.truncated = False
    assert (
        missing_control("Click the only button.", SimpleNamespace(truncated=False, elements={1: table.elements[1]}))
        == "button"
    )


def _press_session(title, changed):
    frame = SimpleNamespace(seq=1, t=0, width=100, height=100, meta={})
    return SimpleNamespace(
        platform="windows",
        mode="background",
        local=False,
        target_app="notepad",
        clock=SimpleNamespace(now=lambda: 1),
        ring=SimpleNamespace(newest=lambda: frame, changed_after=lambda t: frame if changed else None),
        tasks=SimpleNamespace(get=lambda i: SimpleNamespace(title=title)),
        current=7,
        validate_mode=lambda mode: None,
        frame_hold=lambda frame: None,
        label=AsyncMock(),
        request=AsyncMock(return_value={"ok": True, "observed": {"via": "ax-press"}}),
        cmd_id="c_1",
        acted=[],
        action_times=[],
    ), frame


@pytest.mark.parametrize(
    "title, changed, second",
    [
        ("Click the Press me button", False, "duplicate_press"),  # nothing changed: a repeat is a loop
        ("Press the button once", True, "duplicate_press"),  # once means once
        ("Click Next", True, None),  # a wizard's Next on a new page
        ("Press plus 3 times", False, None),  # asked for
        ("Click it again", False, None),
    ],
)
def test_a_second_press_of_one_control(title, changed, second):
    async def run():
        session, frame = _press_session(title, changed)
        sink = WireSink(session)
        element = dict(role="button", id="press", name="Press me", x=1, y=1, w=10, h=10)
        cmd = Command("el_press", dict(table="t", el=2, element=element), "press #2", 0)
        assert (await sink.execute(cmd, frame)).error is None
        assert (await sink.execute(cmd, frame)).error == second
        assert session.request.await_count == (1 if second else 2)
        # Another control is never affected.
        other = Command("el_press", dict(table="t", el=3, element=dict(element, id="other")), "press #3", 0)
        assert (await sink.execute(other, frame)).error is None

    asyncio.run(run())


def _open_session(mode, title, platform="windows"):
    frame = SimpleNamespace(seq=1, t=0, width=100, height=100, meta={})
    return SimpleNamespace(
        platform=platform,
        mode=mode,
        local=False,
        target_app="",
        clock=SimpleNamespace(now=lambda: 1),
        ring=SimpleNamespace(newest=lambda: frame, changed_after=lambda t: None),
        tasks=SimpleNamespace(get=lambda i: SimpleNamespace(title=title)),
        current=3,
        validate_mode=lambda mode: None,
        frame_hold=lambda frame: None,
        label=AsyncMock(),
        request=AsyncMock(return_value={"ok": True, "observed": {"via": "url"}}),
        cmd_id="c_1",
        acted=[],
        action_times=[],
    ), frame


@pytest.mark.parametrize(
    "mode, title, platform, second",
    [
        # The user's report: five tabs of one guessed channel in Drive mode.
        ("drive", "Open another YouTube tab and go on XQC's channel.", "windows", "duplicate_navigation"),
        ("background", "go to youtube", "windows", "duplicate_navigation"),
        ("drive", "open youtube in 3 tabs", "windows", None),  # asked for
        ("drive", "Open another YouTube tab and go on XQC's channel.", "macos", None),  # Windows only
    ],
)
def test_one_task_opens_a_link_once(mode, title, platform, second):
    async def run():
        session, frame = _open_session(mode, title, platform)
        sink = WireSink(session)
        cmd = Command("open", {"text": "https://www.youtube.com/@xqc"}, 'open "https://www.youtube.com/@xqc"', 0)
        assert (await sink.execute(cmd, frame)).error is None
        assert (await sink.execute(cmd, frame)).error == second
        assert session.request.await_count == (1 if second else 2)
        other = Command("open", {"text": "https://www.youtube.com/results?search_query=xqc"}, "open x", 0)
        assert (await sink.execute(other, frame)).error is None

    asyncio.run(run())


def test_a_refused_repeat_open_lets_the_planner_go_on_even_in_drive():
    from freefall.server.dispatch import RECOVERY_HINTS, recoverable

    assert recoverable("duplicate_navigation", "drive") == RECOVERY_HINTS["duplicate_navigation"]
    assert "click its links" in RECOVERY_HINTS["duplicate_navigation"]
    # Everything else still fails closed in Drive.
    for error in ("off_target_app", "duplicate_press", "background_focus: x", "no_target_app"):
        assert recoverable(error, "drive") is None


def test_windows_planner_is_told_to_search_and_stay_in_the_tab():
    from freefall.brain.prompt import system_prompt

    p = system_prompt(platform="windows", app_client=True)
    assert "makes a new browser tab" in p and "Never guess the address of a channel" in p
    assert "https://www.youtube.com/results?search_query=" in p
    assert "Never guess the address" not in system_prompt(platform="macos", app_client=True)


@pytest.mark.parametrize(
    "task,name",
    [
        ("Press the Preview button.", "Preview"),
        ("Click the Press me button once", "Press me"),
        ("Click Next", None),
        ("Click the button", None),
        ("Click the Next button twice", None),
        ("Click every Next button", None),
        ("Click the Preview button then the Save button", None),
        ('Type "Ada" into the Name field, then click the Preview button', None),
        ("Finish the setup wizard", None),
    ],
)
def test_single_press(task, name):
    assert single_press(task) == name
