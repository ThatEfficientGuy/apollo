import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest
from brain_host import as_brain_host
from test_instant import client, send, until

from freefall import learning as learn
from freefall.server import windows_tasks as tasks
from freefall.commands import parse_line


@pytest.fixture(autouse=True)
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("FREEFALL_APP_LEARNING", "true")


def result(status="done", p=None):
    return Obj(status=status, verified_p=p)


def approve(row, **fields):
    return learn.review(dict(op="approve", id=row["id"], **fields))[0]


def test_cycle():
    task = "Find the next item in Notepad"
    run = learn.Cycle(task)
    run.observe(None, parse_line("press ctrl+f"))
    run.finish(result(p=0.91), {1: ("press", "unverified")}, task)
    row = learn.review({})[0]
    assert row["state"] == "pending" and "ctrl+f" in row["body"]
    assert learn.best(None, task) is None
    approve(row)
    assert learn.best(None, task) and learn.best("Notepad.exe", "Search for another item")
    assert not learn.best("Brave", task)
    assert not learn.best(None, task + " and Excel")
    assert not learn.best("notepad", "Open a new file")
    for outcome in ["done", "unverified", "stuck"]:
        run = learn.Cycle(task)
        assert run.hint(None, task)
        run.included("no lesson survived context compaction")
        assert not run.used
        run.included(run.hint(None, task))
        run.included(run.hint(None, task))
        run.finish(result(outcome), {1: ("press", "verified")}, task)
    row = learn.review({})[0]
    assert (row["uses"], row["successes"], row["failures"], row["state"]) == (3, 1, 2, "paused")
    assert learn.best(None, task) is None
    revised = approve(row, body="Use Find, then check the selected match.")
    assert revised["uses"] == 0 and revised["state"] == "active"
    assert learn.review(dict(op="forget", id=row["id"])) == []


@pytest.mark.parametrize(
    ("line", "status", "effect", "p"),
    [
        ("press ctrl+f", "done", "unverified", None),
        ("press ctrl+f", "done", "simulated", 0.99),
        ("press ctrl+f", "stopped", "verified", 0.99),
        ("press ctrl+f", "done", "failed", 0.99),
        ('type "example"', "done", "verified", 0.99),
        ("click 12 23", "done", "verified", 0.99),
        ("press ctrl+f", "done", "unverified", 0.3),
    ],
)
def test_cannot_learn_unsafe_or_unverified(line, status, effect, p):
    run = learn.Cycle()
    run.observe("Brave", parse_line(line))
    run.finish(result(status, p), {1: ("press", effect)}, "Find a button")
    assert not learn.review({})


def test_blocked_details():
    for text in ("secret key", "password something", "my@email.invalid", r"C:\Users\me", "one\ntwo", "api_key=abc"):
        assert not learn.propose("Brave", "Find", text, "Example")
    assert not learn.location().exists()


def test_pause_and_version():
    assert learn.propose("Brave", "find", "Use Find.", "Test")
    assert not learn.propose("Brave", "find", "Use Find.", "Test")
    row = approve(learn.review({})[0])
    run = learn.Cycle()
    run.included(run.hint("Brave", "Find a tab"))
    learn.review(dict(op="failed", id=row["id"]))
    assert not learn.best("Brave", "Find a tab")
    approve(row, body="Search in the current tab.")
    run.finish(result("stuck"), {}, "Find a tab")
    assert learn.review({})[0]["failures"] == 0
    assert learn.review(dict(op="clear")) == []


def test_verified_shortcut():
    learn.verified_shortcut(tasks.match("switch to workspace five"), False)
    learn.verified_shortcut(tasks.match("switch to workspace three"), False)
    rows = learn.review({})
    assert len(rows) == 1 and rows[0]["state"] == "pending"
    approve(rows[0])
    assert learn.best(None, "Move to workspace two")


def test_owner_and_switch(monkeypatch):
    s = Obj(owner=True, platform="windows", local=False, profile={"model": "a", "skills": True}, cfg=Obj(provider="a"))
    assert learn.enabled(s)
    for key, value in [
        ("owner", False),
        ("local", True),
        ("platform", "linux"),
        ("profile", {"model": "a", "skills": False}),
    ]:
        assert not learn.enabled(Obj(**(vars(s) | {key: value})))
    monkeypatch.setenv("FREEFALL_APP_LEARNING", "false")
    assert not learn.enabled(s)


def test_correction_and_prompt(monkeypatch):
    as_brain_host(monkeypatch, "windows")
    correction = "Remember this for Blender: Hover over the viewport before selecting the sphere."

    async def run():
        async with client("drive") as (ws, s):
            s.platform = "windows"
            s.profile = dict(model=s.cfg.provider, skills=True, budget=32768)
            assert s.owner
            await send(ws, "input.text.append", text=correction)
            assert "Review" in (await until(ws, "say"))["text"]
            await until(ws, "task.updated", state="done")
            assert s.serial == 0
            b = s.brain(planning=True)
            b.learning = learn.Cycle()
            goal = "Select a sphere in Blender"
            assert "LESSON" not in b.planner_private(goal)
            approve(learn.review({})[0])
            assert "viewport" in b.planner_private(goal)["LESSON"]
            assert "LESSON" not in b.planner_private("Select a sphere in Paint")

    asyncio.run(run())


def test_verified_instant_through_session(monkeypatch):
    as_brain_host(monkeypatch, "windows")
    rows = {"workspaces": [{"name": "5", "hasFocus": True}]}
    mock = AsyncMock(return_value=rows)
    monkeypatch.setattr(tasks, "cli", mock)

    async def run():
        async with client("drive") as (ws, s):
            s.platform = "windows"
            s.profile = dict(model=s.cfg.provider, skills=True, budget=32768)
            await send(ws, "input.text.append", text="Go on workspace five")
            await until(ws, "task.updated", state="done")
            assert learn.review({})[0]["app"] == "glazewm"
            mock.assert_awaited_once_with("query", "workspaces")

    asyncio.run(run())


def test_refusal_drafts_never_copy_errors_and_new_revision_replaces_old():
    cycle = learn.Cycle("Find a name in Brave")
    cycle.refused(None, "background_focus: secret data")
    cycle.finish(result("stuck"), {1: ("el_focus", "failed")}, "Find a name in Brave")
    row = learn.review({})[0]
    assert row["state"] == "pending" and "secret" not in row["body"]
    approve(row)
    assert learn.propose("Brave", "find", "Use Find and check the result.", "Your correction")
    newer = learn.review({})[0]
    approve(newer)
    assert learn.best("Brave", "Find a name")["id"] == newer["id"]
    assert [r["state"] for r in learn.review({}) if r["id"] == row["id"]] == ["paused"]


def test_no_raw_actions_or_typed_values():
    assert learn.step(
        Obj(verb="el_type", args={"element": {"role": "AXSearchField", "label": "search"}, "text": "sensitive"})
    ) in (None, "enter the requested value in search")
    assert learn.step(Obj(verb="el_press", args={"element": {"role": "AXButton", "label": "Private project"}})) is None


@pytest.mark.parametrize("status", ["timeout", "error"])
def test_timeout_and_error_leave_the_store_untouched(status):
    # A task that times out or errors is not evidence about a recipe: under a
    # slow/contended planner a timeout usually means the server was busy, not
    # that the procedure was wrong. The cycle must therefore neither propose a
    # lesson for such an outcome nor mark an active lesson failed or bump any
    # counter (which would wrongly pause good lessons). Locks in the
    # deliberate-conservative behaviour.
    learn.propose("Brave", "find", "Use Find.", "Test")
    approve(learn.review({})[0])
    run = learn.Cycle()
    run.observe("Brave", parse_line("press ctrl+f"))
    # The approved lesson must actually reach the planner context, otherwise
    # the neutral-outcome guarantee is never exercised.
    run.included(run.hint("Brave", "Find a button"))
    assert run.used
    run.finish(result(status), {1: ("press", "unverified")}, "Find a button")
    rows = learn.review({})
    assert len(rows) == 1
    assert rows[0]["state"] == "active" and rows[0]["failures"] == 0 and rows[0]["uses"] == 0


def test_explicit_failure_and_verified_still_score():
    # Neutral interruptions must not mute genuine evidence: an explicit failed
    # action still counts even under timeout/error, two consecutive failed uses
    # still pause the lesson, and a verified completion still scores a success.
    learn.propose("Brave", "find", "Use Find.", "Test")
    approve(learn.review({})[0])
    for status in ["error", "timeout"]:
        run = learn.Cycle()
        run.included(run.hint("Brave", "Find a button"))
        assert run.used
        run.finish(result(status), {1: ("press", "failed")}, "Find a button")
    rows = learn.review({})
    assert (rows[0]["uses"], rows[0]["failures"], rows[0]["state"]) == (2, 2, "paused")
    learn.review(dict(op="clear"))
    learn.propose("Brave", "find", "Use Find.", "Test")
    approve(learn.review({})[0])
    run = learn.Cycle()
    run.included(run.hint("Brave", "Find a button"))
    run.finish(result("done", 0.99), {1: ("press", "verified")}, "Find a button")
    rows = learn.review({})
    assert (rows[0]["uses"], rows[0]["successes"], rows[0]["state"]) == (1, 1, "active")
