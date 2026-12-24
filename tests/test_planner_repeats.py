"""Repeat detection also applies to failed completion checks and app sessions (#95)."""

import asyncio

import pytest

from freefall.commands import Command
from freefall.config import Config
from freefall.providers.fake import FakeProvider
from freefall.server.session import Session
from freefall.types import Frame
from test_brain import _clicks, _live, _screen_moves_after_each_action


@pytest.mark.parametrize("limit", [3, 6])
def test_a_failed_done_check_does_not_reset_repeated_clicks(limit):
    brain, provider, backend, _ = _live('click 746 519\ndone "opened"\n', max_turns=limit)
    result = asyncio.run(brain.run("open the video"))
    assert result.status == "stuck" and result.turns == 3
    assert _clicks(backend) == 2 and len(provider.calls) == 3
    assert "click 746 519" in result.error
    feedback = provider.calls[2]["messages"][1].content
    # The click changed nothing, so done was refused before the verifier (public #624).
    assert "changed nothing on screen" in feedback and "exactly the same actions" in feedback


def test_a_failed_verifier_check_does_not_reset_repeated_actions():
    """Typing is outside the no-change check: the verifier refuses the done."""
    brain, provider, backend, _ = _live('type "video"\ndone "opened"\n', max_turns=6)
    result = asyncio.run(brain.run("open the video"))
    assert result.status == "stuck" and result.turns == 3 and len(provider.calls) == 3
    feedback = provider.calls[2]["messages"][1].content
    assert "Verifier thinks" in feedback and "exactly the same actions" in feedback


def test_shorter_third_attempt_reports_only_the_skipped_prefix():
    pair = "click 1 1\nclick 20 20\n"
    brain, _, backend, _ = _live([pair, pair, "click 1 1\n"])
    result = asyncio.run(brain.run("select"))
    assert result.status == "stuck" and _clicks(backend) == 4
    assert "third attempt" in result.error and "click 1 1" in result.error and "click 20 20" not in result.error


def test_retries_with_a_changed_screen_can_make_progress():
    brain, _, backend, _ = _live('click 746 519\ndone "finished"\n', max_turns=4)
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run("finish the setup wizard"))
    assert result.status == "unverified" and _clicks(backend) == 4


def test_a_single_named_button_press_is_dispatched_once_not_three():
    """Case 4 (bench_windows_live): "Press the Press me button." asks for ONE press.

    The named button reacts to the press, so the frame changes after each step.
    That screen change is the trigger for the bug: the cross-turn repeat guard
    in _after_repeat sees the screen move and resets its streak, so _repeats
    never fires and the identical press is re-dispatched every turn until
    max_turns. One press was asked for; it must be dispatched exactly once.
    """
    brain, _, backend, _ = _live("click 900 700\n", background=True, max_turns=3)
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("Press the Press me button."))
    presses = _clicks(backend)
    assert presses == 1, f"expected 1 press, got {presses}"


PRESS = "Press the Preview button."


def _presses(task, script="click 900 700\n", turns=3, moves=True):
    brain, provider, backend, _ = _live(script, background=True, max_turns=turns)
    if moves:
        _screen_moves_after_each_action(brain)
    return asyncio.run(brain.run(task)), _clicks(backend), provider


@pytest.mark.parametrize(
    "task",
    [
        "finish the setup wizard",
        "Click the Next button twice",
        "Click the Next button 3 times",
        "Click every Next button",
        "Click the Preview button then the Save button",
        "Click the Preview button and the Next button",
        "Click Next",
    ],
)
def test_other_requests_may_press_the_same_place_again(task):
    assert _presses(task)[1] == 3


def test_one_press_still_allows_another_target():
    # The first click missed: a different place is a new attempt, not a repeat.
    assert _presses(PRESS, ["click 900 700\n", "click 100 200\n", "click 100 200\n"])[1] == 2


def test_one_press_that_changed_nothing_is_tried_again():
    result, clicks, _ = _presses(PRESS, moves=False)
    assert clicks == 2 and result.status == "stuck"


def test_a_failed_press_is_retried():
    brain, _, backend, _ = _live("click 900 700\n", background=True, max_turns=2)
    _screen_moves_after_each_action(brain)
    brain.stops_on_refused_line = False  # as in the app: the planner may retry
    run, calls = brain.executor.execute, []

    async def execute(cmd, frame):
        calls.append(cmd.raw)
        res = await run(cmd, frame)
        if len(calls) == 1:
            res.error = "target refused the press"
        return res

    brain.executor.execute = execute
    asyncio.run(brain.run(PRESS))
    assert len(calls) == 2


def test_a_button_with_a_new_number_is_the_same_button():
    brain, *_ = _live("")
    brain.task = PRESS

    def key(n, label):
        el = {"role": "button", "label": label}
        return brain._press_key(Command("el_press", {"el": n, "element": el}, f"press #{n}", 0))

    assert key(3, "Preview") == key(8, "Preview") != key(8, "Save")
    brain.task = "finish the setup wizard"
    assert key(3, "Preview") is None


def test_the_planner_is_told_once_then_the_run_stops():
    result, clicks, provider = _presses(PRESS, turns=6)
    assert clicks == 1 and result.status == "stuck" and result.turns == 3
    assert "already pressed once" in result.error
    assert "reply with done alone" in provider.calls[2]["messages"][1].content


def test_a_failed_done_check_does_not_settle_twice():
    brain, _, _, _ = _live('click 746 519\ndone "opened"\n', max_turns=2)
    calls = []

    async def settle():
        calls.append(True)

    brain._settle = settle
    result = asyncio.run(brain.run("open the video"))
    assert result.status == "unverified" and len(calls) == 2


@pytest.mark.parametrize("verb", ["type", "write"])
def test_stuck_error_omits_typed_text(verb):
    # Regression suggested by @5aranx in #274. Keep comparison on the original lines.
    brain, _, _, _ = _live(f'click 1 1\n{verb} "sample message"\n')
    result = asyncio.run(brain.run("fill the box"))
    assert result.status == "stuck" and "click 1 1" in result.error
    assert "type [redacted]" in result.error and "sample message" not in result.error


def test_different_text_after_two_attempts_is_still_a_new_action():
    brain, _, backend, _ = _live(['type "one"\n', 'type "one"\n', 'type "two"\n'], max_turns=3)
    asyncio.run(brain.run("fill the box"))
    assert [e.text for e in backend.posted if e.kind == "unicode"] == ["one", "one", "two"]


@pytest.mark.parametrize("rest", ["", 'click 30 10\ndone "selected"\n'])
def test_app_skips_just_the_repeated_line_and_finishes_the_check(rest):
    async def run():
        s = Session(Config(provider="fake", decider="fake"))
        s.local = False
        s.ring.push(Frame(b"test", 80, 60, 0))
        sent, started, finished = [], [], []

        async def emit(kind, **data):
            if kind == "computer.safety.started":
                started.append(data["cmd_id"])
            if kind == "computer.safety.finished":
                finished.append((data["cmd_id"], data["outcome"]))

        async def request(key, kind, timeout, *, cmds):
            sent.append(cmds[0]["line"])
            return {"ok": True}

        s.emit, s.request = emit, request
        try:
            click = "click 1 1\n"
            brain = s.brain(model=FakeProvider(script=[click, click, click + rest]))
            result = await brain.run("select the button")
            assert result.status == ("done" if rest else "stuck")
            assert sent == ["click 1 1", "click 1 1", *rest.splitlines()]
            assert [cmd_id for cmd_id, _ in finished] == started
            assert finished[2][1] == "block"
            assert not brain.killswitch.stopped
        finally:
            await s.close()

    asyncio.run(run())
