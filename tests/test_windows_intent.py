import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from brain_host import as_brain_host
from test_instant import client, send, until
from test_windows_direct import session

from freefall.brain.planner_context import recall
from freefall.config import Config
from freefall.instant import InstantError
from freefall.providers import get_provider
from freefall.server import answers, windows_tasks as tasks

THINK = "Okay, do you have like thinking mod activated or are you answering directly to me?"
FOLLOW = "So as a model, you do not have the thinking mode activated."
PREF = "Okay, when I say like remember this when I say open brave that does not mean open YouTube or open excuses channel it means open brave"
HEAR = "Okay, can you hear me?"


@pytest.mark.parametrize(
    ("phrase", "kind", "target"),
    [
        ("Okay, go on brave.", "open", "Brave"),
        ("Open Brave", "open", "Brave"),
        ("Go an alt plus five", "workspace", "5"),
        ("Go on workspace too.", "workspace", "2"),
        ("Open chatgt the app.", "open", "ChatGPT"),
        ("Open the chat g p t app", "open", "ChatGPT"),
        ("Switch to workspace 5", "workspace", "5"),
        ("Go an alt press file.", "unclear_workspace", ""),
    ],
)
def test_exact_target(phrase, kind, target):
    intent = tasks.match(phrase)
    assert (intent.kind, intent.text) == (kind, target)


@pytest.mark.parametrize(
    "phrase",
    [
        "don't go on Brave",
        "I told him to open Brave",
        "go on Brave and open YouTube",
        "Open Brave.exe --profile",
        "Open chatgt the app and close the window",
    ],
)
def test_never_infer_an_app_from_a_fragment(phrase):
    assert tasks.match(phrase) is None


def test_context_isolation():
    saved = "Stated preferences: when I say open Brave that does not mean YouTube | French\nRecent requests (newest first): Okay search YouTube (done) | Brave (stopped)"
    assert recall(saved, "Okay, can you see that?", explicit=True) == "Stated preferences: French"
    assert "YouTube" in recall(saved, "do that again", explicit=True)
    assert "stopped" not in recall(saved, "do that again", explicit=True)


@pytest.mark.parametrize("enabled", [False, True])
def test_profile_switch(monkeypatch, enabled):
    monkeypatch.setenv("FREEFALL_APP_THINKING", str(enabled).lower())
    cfg = Config(provider="ollama:qwen3.5:9b")
    model = get_provider(cfg.provider, cfg)
    s = SimpleNamespace(cfg=cfg, profile={"budget": 16384})
    assert answers.configure_local(s, model) is enabled
    body = model.payload([], [], 2048)
    assert body["think"] is enabled and body["options"]["num_ctx"] == 16384
    assert get_provider(cfg.provider, cfg).think_off
    assert ("is on" if enabled else "is off") in asyncio.run(answers.answer(s, tasks.match(THINK)))


def test_conversation_never_dispatches(monkeypatch):
    as_brain_host(monkeypatch, "windows")

    async def check():
        async with client("drive") as (ws, s):
            s.platform = "windows"
            s.cfg.provider = "ollama:qwen3.5:9b"
            s.memory = "Recent requests (newest first): Open Brave | Search YouTube"
            for question, expected in [
                (HEAR, "I can hear you"),
                (THINK, "Thinking is"),
                (FOLLOW, "Thinking is"),
                (PREF, "I'll remember that"),
            ]:
                await send(ws, "input.text.append", text=question)
                assert expected in (await until(ws, "say"))["text"]
                await until(ws, "task.updated", state="done")
                assert s.serial == 0

    asyncio.run(check())


@pytest.mark.parametrize("denied", [True, False])
def test_focus_only(monkeypatch, denied):
    monkeypatch.setattr(tasks.sys, "platform", "win32")
    s = session()
    window = dict(
        processName="brave", className="Chrome_WidgetWin_1", hasFocus=False, id="00000000-0000-0000-0000-000000000012"
    )
    mock = AsyncMock(side_effect=[{"windows": [window]}, {}, {"windows": [dict(window, hasFocus=True)]}])
    monkeypatch.setattr(tasks, "cli", mock)
    s.consent = not denied
    job = tasks.focus_running(s, tasks.match("go on brave"))
    if denied:
        with pytest.raises(InstantError):
            asyncio.run(job)
        mock.assert_not_awaited()
    else:
        assert asyncio.run(job)
        mock.assert_any_await("command", "focus", "--container-id", window["id"])


class Tiler:
    """GlazeWM as it really is (watched with Discord, 2026-12-23): a window
    restored while its workspace is out of sight gets the keyboard and stays
    invisible until that workspace is shown anew."""

    def __init__(self, state="minimized", process="Discord"):
        self.id, self.state, self.process = "00000000-0000-0000-0000-000000000012", state, process
        self.shown_space, self.visible, self.focus = "1", False, False

    async def cli(self, *args):
        if args == ("query", "windows"):
            row = dict(id=self.id, processName=self.process, className="Chrome_WidgetWin_1", title="Quiet Corner - Discord", hasFocus=self.focus, state={"type": self.state}, displayState="shown" if self.visible else "hidden")
            other = dict(id="00000000-0000-0000-0000-000000000034", processName="notepad", className="Notepad", title="a - Notepad", hasFocus=not self.focus, state={"type": "tiling"}, displayState="shown")
            return {"windows": [row, other]}
        if args == ("query", "workspaces"):
            return {"workspaces": [dict(name=n, hasFocus=n == self.shown_space, isDisplayed=n == self.shown_space, children=[{"id": self.id}] if n == "3" else []) for n in "13"]}
        if args[1:3] == ("focus", "--workspace"):
            self.shown_space = args[3]
            self.visible = args[3] == "3" and self.state == "tiling"
        elif args[-1] == "toggle-minimized":
            self.state = "tiling"
            self.visible = self.shown_space == "3"
        elif args[1:3] == ("focus", "--container-id"):
            self.focus, self.shown_space = True, "3"
        return {}


@pytest.mark.parametrize("said", ["open Discord", "bring back Discord", "restore Discord"])
def test_a_minimized_window_comes_back_into_sight(monkeypatch, said):
    """"Discord is in front", and the screen stayed empty."""
    tiler = Tiler()
    monkeypatch.setattr(tasks.sys, "platform", "win32")
    monkeypatch.setattr(tasks, "cli", tiler.cli)
    monkeypatch.setattr(tasks, "tiles", lambda: True)
    monkeypatch.setattr(tasks.misheard, "app_called", lambda name: "Discord" if name.casefold() == "discord" else None)
    s = session()
    s.consent = True
    intent = tasks.match(said) or tasks.instant.match(said, platform="windows")
    if intent.kind == "open":
        assert asyncio.run(tasks.focus_running(s, intent))
    else:
        asyncio.run(tasks.arrange_window(s, intent.text, intent.keys[0]))
    assert tiler.visible and tiler.focus and tiler.state == "tiling"


@pytest.mark.parametrize("process, said", [("brave", "go on brave"), ("ChatGPT", "open ChatGPT"), ("brave", "bring back Brave"), ("Steam", "restore Steam")])
def test_a_window_of_another_workspace_comes_into_sight(monkeypatch, process, said):
    """"I cannot see Brave": not minimized, on workspace 3. Only its workspace shows it."""
    tiler = Tiler("tiling", process)
    monkeypatch.setattr(tasks.sys, "platform", "win32")
    monkeypatch.setattr(tasks, "cli", tiler.cli)
    monkeypatch.setattr(tasks, "tiles", lambda: True)
    s = session()
    s.consent = True
    intent = tasks.match(said) or tasks.instant.match(said, platform="windows")
    if intent.kind == "open":
        assert asyncio.run(tasks.focus_running(s, intent))
    else:
        asyncio.run(tasks.arrange_window(s, intent.text, intent.keys[0]))
    assert tiler.visible and tiler.focus


def test_a_program_in_sight_is_opened_the_ordinary_way(monkeypatch):
    tiler = Tiler("tiling")
    monkeypatch.setattr(tasks.sys, "platform", "win32")
    monkeypatch.setattr(tasks, "cli", tiler.cli)
    monkeypatch.setattr(tasks, "tiles", lambda: True)
    s = session()
    s.consent = True
    assert not asyncio.run(tasks.focus_running(s, tasks.instant.Intent("open", text="Discord")))
    assert not asyncio.run(tasks.focus_running(s, tasks.instant.Intent("open", text="Blender")))
