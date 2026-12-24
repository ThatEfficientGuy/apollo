"""Windows planner profile isolation and compaction."""

import asyncio
from types import SimpleNamespace

import pytest

from freefall.brain.planner_context import assemble, recall, validate_profile
from freefall.providers.fake import FakeProvider

from test_companion import prompt_text
from test_server import ack, client, send, until

PROFILE = {"model": "fake", "skills": False, "budget": 32768, "user": "GlazeWM preference"}


@pytest.mark.parametrize(
    "bad",
    [
        dict(budget=True),
        dict(budget=1024),
        dict(model="other"),
        dict(skills=1),
        dict(user="a" * 2001),
        dict(unknown="x"),
    ],
)
def test_profile_invalid(bad):
    with pytest.raises(ValueError):
        validate_profile(PROFILE | bad, "fake")


def test_retrieval():
    saved = "Stated preferences: French\nRecent requests (newest first): Play music | Read mail | Start Brave"
    assert recall(saved, "open Notepad") == "Stated preferences: French"
    assert recall(saved, "open Brave").endswith("first): Start Brave")
    assert recall(saved, "do that again").endswith("first): Play music")


def test_budget():
    frame = SimpleNamespace(width=1920, height=1080, display=None, t=0)
    parts = dict(
        task="original objective",
        frame=frame,
        turn=7,
        max_turns=10,
        held="",
        confirmed=["open (ok)"],
        feedback=["latest refusal"],
        hints=[],
        elements=["field" * 50] * 100,
    )
    text, report = assemble(
        parts,
        "system",
        [frame],
        600,
        PROFILE | {"budget": 2048},
        {"RECALL": "hidden preference"},
        {1: ("open", "verified")},
        "background",
        "Brave",
    )
    assert "original objective" in text and "latest refusal" in text and "#1 open verified" in text
    assert "reply only done" in text and "first unmet step" in text
    assert "hidden preference" not in text and "GlazeWM" not in text and "fieldfield" not in text
    assert "Compacted" in report["summary"] and report["image_tokens"] > 2048


def test_blocked_step_stays_in_progress():
    from freefall.brain.planner_context import progress

    hint = progress(
        {"confirmed": ["type SECRET (refused: private mode)"]}, {1: ("type", "refused")}, "background", "Brave"
    )
    assert "SECRET" not in hint and "incomplete" in hint and "#1 type refused" in hint


def test_planner_isolation(monkeypatch):
    planner = FakeProvider(script='done "ok"\n')
    monkeypatch.setattr("freefall.server.session.get_provider", lambda *_: planner)
    logs = []
    monkeypatch.setattr("freefall.brain.loop.Brain._log", lambda self, kind, **kw: logs.append(kw))

    async def check():
        async with client() as (ws, session):
            await send(
                ws, "memory.set", text="Recent requests (newest first): Start Brave | Check mail", profile=PROFILE
            )
            await send(ws, "input.text.append", text="summarize the Brave page for me")
            report = await until(ws, "planner.context")
            assert report["budget"] == 32768 and "USER.md" in report["summary"]
            assert "GlazeWM" not in str(report)
            await ack(ws, (await until(ws, "computer.commands"))["cmds"][0])
            await until(ws, "task.updated", state="done")
            assert session.brain().profile is None
            assert session.brain(planning=True, provider="other").profile is None
            assert session.brain(planning=True).app_notes is None
            await send(ws, "memory.set", text="")
            await send(ws, "memory.set", text="", profile={"model": "wrong"})
            await until(ws, "error", code="bad_event")
            assert session.profile is None

    asyncio.run(check())
    text = prompt_text(planner)
    assert "GlazeWM" in text and "Start Brave" in text and "Check mail" not in text
    assert "GlazeWM" not in planner.calls[0]["messages"][0].content
    assert "GlazeWM" not in str(logs)
