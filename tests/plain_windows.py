"""The made-up computer of world.py as a plain Windows: no GlazeWM, no Zebar
(the user's wish of 2026-12-24, for Windows 10 and 11). What server/desktop.py
asks of Windows is made up; everything above it is the real code."""

from contextlib import asynccontextmanager

import screens as S
from world import World, living

from freefall.instant import InstantError
from freefall.server import desktop
from freefall.server import windows_tasks as tasks

_HOW = {6: "minimized", 3: "fullscreen", 9: "floating"}


class Plain(World):
    """`away`: the windows that are on the second desktop, by their number."""

    def __init__(self, app="brave", pages=None, goes=None, windows=(), away=(), desktops=2):
        super().__init__(app, pages or {"start": [S.T("A page", 100, 100)]}, goes, "start", windows)
        self.now, self.many = 0, desktops
        for i, w in enumerate(self.windows):
            w.update(handle=i + 1, on=1 if i in away else 0, type="floating")
        self.stack = [w["handle"] for w in self.windows]  # the one in front first

    def by(self, handle):
        if (w := next((w for w in self.windows if w["handle"] == handle), None)) is None:
            raise InstantError("That window is gone. Nothing was done.")
        return w

    def in_front(self):
        return next((h for h in self.stack if self.by(h)["on"] == self.now and self.by(h)["type"] != "minimized"), None)

    # what desktop.py asks
    def rows(self):
        front = self.in_front()
        return [dict(type="window", id=w["id"], handle=w["handle"], processName=w["processName"], className="CabinetWClass" if w["processName"] == "explorer" else "W", title=w["title"], x=0, y=0, width=1200, height=800,
                     hasFocus=w["handle"] == front, state={"type": w["type"]}, displayState="shown" if w["on"] == self.now else "hidden") for w in self.windows]  # fmt: skip

    def spaces(self):
        return [dict(type="workspace", name=str(n + 1), hasFocus=n == self.now, children=[{"id": w["id"]} for w in self.windows if w["on"] == n]) for n in range(self.many)]

    def go(self, number):
        if not 0 < int(number) <= self.many:
            raise InstantError(f"You have {self.many} desktop{'s' if self.many > 1 else ''}. Windows key + Tab lets you add one.")
        self.now = int(number) - 1
        self.did.append(f"desktop {number}")

    def add(self):
        self.many, self.now = self.many + 1, self.many
        self.did.append("new desktop")

    def remove(self):
        gone, self.now = self.now, max(0, self.now - 1)
        for w in self.windows:
            w["on"] = self.now if w["on"] == gone else w["on"] - (w["on"] > gone)
        self.many -= 1
        self.did.append("close desktop")

    def bring(self, handle):
        w = self.by(handle)
        self.now, w["type"] = w["on"], "floating" if w["type"] == "minimized" else w["type"]
        self.stack.remove(handle)
        self.stack.insert(0, handle)
        self.did.append(f"front {w['processName']}")
        self.show(self.windows.index(w))

    def shut(self, handle):
        w = self.by(handle)
        self.did.append(f"close {w['processName']}")
        self.windows.remove(w)
        self.stack.remove(handle)
        if (f := self.in_front()) is not None:
            self.show(self.windows.index(self.by(f)))

    def state(self, handle, how):
        self.by(handle)["type"] = _HOW[how]
        self.did.append(f"{_HOW[how]} {self.by(handle)['processName']}")

    def side(self, handle, side):
        self.did.append(f"half {side} {self.by(handle)['processName']}")

    async def cli(self, *args):
        return desktop.run(*args)


@asynccontextmanager
async def plain(world, monkeypatch, provider="ollama:test", tmp=None):
    async with asynccontextmanager(living)(world, monkeypatch, provider, tmp) if not hasattr(living, "__wrapped__") else living(world, monkeypatch, provider, tmp) as got:
        monkeypatch.setattr(tasks, "tiles", lambda: False)
        monkeypatch.setattr(tasks, "really_in_front", lambda w: w.get("handle") == world.in_front())
        for name, what in dict(windows=world.rows, workspaces=world.spaces, go_to_desktop=world.go, add=world.add, remove=world.remove, before=lambda: "", focus=world.bring, close=world.shut, show=world.state, half=world.side, _handle=lambda t: next((w["handle"] for w in world.windows if w["id"] == t), -1),
                               resize=lambda h, side, by: world.did.append(f"resize {side} {by} {world.by(h)['processName']}")).items():  # fmt: skip
            monkeypatch.setattr(desktop, name, what)
        yield got
