"""What was opened is on the screen, not on a workspace nobody sees."""

import asyncio
from types import SimpleNamespace as N

import pytest

from freefall.server import arrived
from freefall.server import windows_tasks as tasks

GODOT, EDITOR = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"


class Tiler:
    def __init__(self, monkeypatch, comes_on="5", sticks=False):
        self.shown, self.at, self.did, self.step, self.sticks = "9", comes_on, [], 0, sticks
        self.goes = None
        monkeypatch.setattr(arrived, "STEP_S", 0.002)
        monkeypatch.setattr(arrived, "MOST_S", 0.05)
        monkeypatch.setattr(tasks, "tiles", lambda: True)
        monkeypatch.setattr(tasks, "check", lambda s: None)
        monkeypatch.setattr(tasks, "hidden_by_the_tiler", lambda handle: handle == 2 and (self.at != self.shown or self.sticks))
        for name in ("windows", "spaces", "cli"):
            monkeypatch.setattr(tasks, name, getattr(self, name))

    async def windows(self):
        self.step += 1
        row = lambda i, n, h, seen: {"id": i, "processName": n, "title": n, "handle": h, "state": {"type": "tiling"}, "displayState": "shown" if seen else "hidden", "hasFocus": False}  # noqa: E731
        return [row(EDITOR, "code", 1, True)] + ([row(GODOT, "godot", 2, self.at == self.shown)] if self.step > 2 and self.at else [])

    async def spaces(self):
        if self.goes and self.step >= 3:
            self.shown = self.goes
        return [{"name": n, "hasFocus": n == self.shown, "isDisplayed": n == self.shown, "children": [{"id": GODOT}] if n == self.at else []} for n in ("5", "7", "9")]

    async def cli(self, *args):
        self.did.append(" ".join(a for a in args if a not in ("command", "--id", GODOT)))
        if "--workspace" in args:
            if "move" in args:
                self.at = args[-1]
            else:
                self.shown = args[-1]
        if "toggle-minimized" in args:
            self.sticks = False


def go(job=1, now=1):
    return asyncio.run(arrived.watch(N(job=now), "godot", job))


@pytest.fixture(autouse=True)
def _windows(monkeypatch):
    monkeypatch.setattr(tasks.sys, "platform", "win32")


def test_a_window_on_a_hidden_workspace_is_brought_here(monkeypatch):
    t = Tiler(monkeypatch)
    assert go() and t.at == "9" and t.did == ["move --workspace 9", "focus --container-id"]


def test_one_that_stays_hidden_is_made_small_and_back(monkeypatch):
    t = Tiler(monkeypatch, sticks=True)
    assert go() and t.did[2:] == ["toggle-minimized", "toggle-minimized", "focus --container-id"] and not t.sticks


def test_what_is_on_the_screen_is_left_alone(monkeypatch):
    t = Tiler(monkeypatch, comes_on="9")
    assert not go() and t.did == []


def test_nothing_is_moved_behind_the_users_back(monkeypatch):
    t = Tiler(monkeypatch)
    assert not go(job=1, now=2) and t.did == []  # another request came
    t = Tiler(monkeypatch)
    t.goes = "7"
    assert not go() and t.did == []  # he looks at another workspace


def test_a_program_that_shows_no_window_ends_quietly(monkeypatch):
    t = Tiler(monkeypatch, comes_on="")
    assert not go() and t.did == []
