import asyncio
import sys
from types import SimpleNamespace

import pytest

from freefall.instant import InstantError
from freefall.server import blender_cube
from test_instant import client, send, until

SPOKEN = "Okay in Blender I want you to remove the cube and replace it to a sphere."


@pytest.mark.parametrize(
    "text", [SPOKEN, "Replace the default cube with a sphere", "Remove the cube and put a sphere."]
)
def test_explicit_request(text):
    assert blender_cube.matches(text)


@pytest.mark.parametrize(
    "text",
    [
        "Don't replace the cube with a sphere",
        "Replace the cube with a sphere and save",
        "delete everything",
        "He said replace the cube with a sphere",
    ],
)
def test_unrelated(text):
    assert not blender_cube.matches(text)


@pytest.mark.parametrize(
    "change",
    [
        {"owner": False},
        {"consent": False},
        {"local": True},
        {"target_app": "Brave"},
        {"mode": "background"},
        {"listener": True},
    ],
)
def test_no_unapproved_dispatch(change):
    settings = dict(
        mode="drive", owner=True, consent=True, local=False, target_app=None, platform="windows", listener=None
    )
    with pytest.raises(InstantError):
        asyncio.run(blender_cube.request(SimpleNamespace(**(settings | change))))


def test_dry_run_and_typed_routing(monkeypatch):
    from brain_host import as_brain_host

    as_brain_host(monkeypatch, "windows")

    async def check():
        async with client() as (ws, s):
            s.platform = "windows"
            await send(ws, "input.text.append", text=SPOKEN)
            assert "Object Mode" in (await until(ws, "say"))["text"]
            await until(ws, "task.updated", state="done")

    asyncio.run(check())


@pytest.mark.skipif(sys.platform != "win32", reason="Windows named mappings")
def test_success_requires_acknowledgement(monkeypatch):
    import mmap
    import os

    monkeypatch.setattr(blender_cube, "foreground_blender", os.getpid)

    async def respond(*args, **kwargs):
        with mmap.mmap(-1, 32, tagname=rf"Local\Freefall.Cube.{os.getpid()}") as channel:
            assert channel[0] == 1
            channel[0] = 3

    s = SimpleNamespace(
        mode="drive",
        owner=True,
        consent=True,
        local=False,
        target_app=None,
        platform="windows",
        listener=None,
        emit=respond,
    )
    assert "Ctrl+Z" in asyncio.run(blender_cube.request(s))
