import asyncio
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from brain_host import as_brain_host
from test_instant import client, send, until

from freefall.instant import InstantError
from freefall.server import blender_cube, windows_tasks as tasks

FOCUS = "Okay, I want you to go on the window Alt plus 5"
CLOSE = "Okay, close the file explorer."


def session():
    return SimpleNamespace(
        mode="drive",
        owner=True,
        consent=True,
        local=False,
        target_app=None,
        platform="windows",
        listener=None,
        guard_tripped=lambda: False,
        stopping=False,
        frames_held=False,
        label=AsyncMock(),
        request=AsyncMock(return_value=True),
        front_elements=lambda: None,
    )


def test_recorded():
    assert blender_cube.matches("Okay, take the cube inside Blender and put a sphere. Like replace the cube.")
    assert not blender_cube.matches("Take the cube inside Blender and put a sphere.")
    assert tasks.match(FOCUS).text == "5"
    assert tasks.match("Okay, so go an alt press file.").kind == "unclear_workspace"
    assert tasks.match("Okay, why did you open Blender?").kind == "chat"  # from what was said and done
    for text in ("Don't close Explorer", "Close Explorer and delete", "press alt+tab", "He said close Explorer"):
        assert tasks.match(text) is None


def test_dry(monkeypatch):
    as_brain_host(monkeypatch, "windows")

    async def check():
        async with client() as (ws, s):
            s.platform = "windows"
            await send(ws, "input.text.append", text=FOCUS)
            assert "workspace 5" in (await until(ws, "say"))["text"]
            await until(ws, "task.updated", state="done")

    asyncio.run(check())


@pytest.mark.parametrize(
    "change",
    [
        dict(consent=False),
        dict(owner=False),
        dict(local=True),
        dict(mode="background"),
        dict(stopping=True),
        dict(target_app="Brave"),
        dict(frames_held=True),
    ],
)
def test_guard(change, monkeypatch):
    s = session()
    vars(s).update(change)
    mock = AsyncMock()
    monkeypatch.setattr(tasks, "cli", mock)
    with pytest.raises(InstantError):
        asyncio.run(tasks.run(s, tasks.match(FOCUS)))
    mock.assert_not_awaited()


def test_move(monkeypatch):
    w = dict(processName="blender", id=str(uuid.uuid4()))
    result = {"workspaces": [dict(name="5", hasFocus=True, children=[w])]}
    mock = AsyncMock(side_effect=[{"windows": [w]}, {}, {"workspaces": []}, {}, result, result])
    monkeypatch.setattr(tasks, "cli", mock)
    assert "workspace 5" in asyncio.run(tasks.run(session(), tasks.match("Move Blender to Alt+5")))
    mock.assert_any_await("command", "--id", w["id"], "move", "--workspace", "5")
    mock.assert_any_await("command", "focus", "--workspace", "5")
