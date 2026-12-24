import asyncio

import pytest
from brain_host import as_brain_host
from test_instant import client, send, until

from freefall import instant
from freefall.brain.prompt import system_prompt


@pytest.mark.parametrize(
    "text",
    [
        "Go on Brave, open a new tab and go on YouTube",
        "new tab then open youtube.com",
        "go to YouTube",
        "open YouTube in Brave",
        "Open YouTube in a new tab.",
        "Open a new tab and go to YouTube",
    ],
)
def test_single_action(text):
    intent = instant.match(text, platform="windows", app="brave.exe")
    assert instant.plan(intent, 800, 600, None) in (['open "https://www.youtube.com"'], ['open "https://youtube.com"'])


def test_spoken_filler_words():
    # The words push to talk produced for this request on the user's PC.
    for text in [
        "Okay, go on Brave, open a new tab and go on YouTube.",
        "ok so go to YouTube",
        "Alright, open youtube.com",
    ]:
        intent = instant.match(text, platform="windows", app="brave")
        assert intent is not None and intent.kind == "open" and "youtube.com" in intent.text, text
    # Only fillers go: anything else still needs the planner.
    assert instant.match("Okay, go on Brave and find a cooking video", platform="windows", app="brave") is None


def test_conflict_and_ambiguous():
    with pytest.raises(ValueError):
        instant.match("open youtube in Chrome", platform="windows", app="brave.exe")
    for text in ["go to YouTube and play music", "go to arbitrary", "visit javascript:alert(1)"]:
        assert instant.match(text, platform="windows", app="brave.exe") is None
    assert instant.match("go to YouTube", platform="windows", app="notepad") is None


def test_background_prompt():
    p = system_prompt(platform="windows", app_client=True, bound_browser=True)
    assert "one new browser tab" in p and "ctrl+l focuses" not in p


@pytest.mark.parametrize("via,verified", [("url", False), ("url-verified", True)])
def test_tab_requires_receipt(via, verified, monkeypatch):
    as_brain_host(monkeypatch, "windows")

    async def run():
        async with client("background", decider="local") as (ws, s):
            s.platform = "windows"
            s.target_app = "brave"
            await send(ws, "input.text.append", text="Go on Brave, open a new tab and go on YouTube")
            command = (await until(ws, "computer.commands"))["cmds"][0]
            assert command["line"] == 'open "https://www.youtube.com"'
            await send(
                ws,
                "computer.command.results",
                results=[dict(cmd_id=command["cmd_id"], at=1, ok=True, observed={"via": via})],
            )
            if not verified:
                # Sent to an unpaired Brave: done, and the answer says it is unconfirmed.
                said = await until(ws, "say")
                assert said["text"].startswith("Sent https://www.youtube.com to brave.")
                assert "cannot confirm the new tab" in said["text"]
            await until(ws, "computer.label.updated", label="Listening")
            await asyncio.wait_for(s.job, 2)
            assert not s.stopped

    asyncio.run(asyncio.wait_for(run(), 5))


def test_background_refusal_to_open_another_app_says_what_to_change(monkeypatch):
    as_brain_host(monkeypatch, "windows")

    async def run():
        async with client("background", decider="local") as (ws, s):
            s.platform = "windows"
            s.target_app = "brave"
            await send(ws, "input.text.append", text="Open blender.")
            command = (await until(ws, "computer.commands"))["cmds"][0]
            assert command["line"] == 'open "blender"'
            await send(
                ws,
                "computer.command.results",
                results=[dict(cmd_id=command["cmd_id"], at=1, ok=False, error="off_target_app")],
            )
            error = await until(ws, "error", code="instant")
            assert "Background mode only acts in brave" in error["message"]
            assert "Drive mode" in error["message"] and "blender" in error["message"]

    asyncio.run(asyncio.wait_for(run(), 5))
