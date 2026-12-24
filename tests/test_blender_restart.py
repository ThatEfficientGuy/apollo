"""The yes to the add-on: Blender is closed its own way, opened again with the
same file, and what was asked is done (blender.restart)."""

import asyncio
from types import SimpleNamespace as N

import pytest

from freefall.instant import InstantError, Intent
from freefall.server import blender, games
from freefall.server import windows_tasks as tasks
from freefall.server.questions import Question

ID = "00000000-0000-0000-0000-000000000012"


class Pc:
    def __init__(self, tmp, there, title, asks=0):
        self.file = tmp / "house.blend"
        self.file.write_text("x")
        self.title, self.open, self.there, self.joined, self.asks = title.format(self.file), True, there, False, asks
        self.did, self.said = [], []

    async def windows(self):
        if self.did and self.did[-1] == "close" and self.open:
            self.asks -= 1  # its own "save?" stands there
            self.open = self.asks > 0
        return [dict(id=ID, processName="blender", title=self.title, handle=5, hasFocus=True)] if self.open else []

    async def cli(self, *args):
        self.did.append(args[-1])

    def launch(self, program, file):
        self.did.append(("launch", program, file))
        self.open = self.joined = True

    async def install(self, s):
        self.did.append("install")
        self.there = True

    async def emit(self, kind, **data):
        self.said.append(data["text"])


@pytest.fixture
def pc(monkeypatch, tmp_path):
    def make(there=False, title="house.blend [{}] - Blender 5.3.1", asks=0):
        p = Pc(tmp_path, there, title, asks)
        monkeypatch.setattr(tasks, "windows", p.windows)
        monkeypatch.setattr(tasks, "cli", p.cli)
        monkeypatch.setattr(tasks, "check", lambda s: None)
        monkeypatch.setattr(games, "program", lambda h: r"C:\Blender\blender.exe")
        monkeypatch.setattr(blender, "_launch", p.launch)
        monkeypatch.setattr(blender, "install", p.install)
        monkeypatch.setattr(blender, "installed", lambda: p.there)
        monkeypatch.setattr(blender, "running", lambda: [7])
        monkeypatch.setattr(blender, "linked", lambda: 7 if p.joined else None)
        monkeypatch.setattr(blender, "ask", lambda *a, **k: asyncio.sleep(0, {}))

        async def renew(pid, look):
            return look

        monkeypatch.setattr(blender, "renew", renew)
        monkeypatch.setattr(blender, "answers", lambda text, look: f"did: {text}")
        return p

    return make


def go(p, said="how many objects are there"):
    async def run():
        s = N(emit=p.emit)
        with pytest.raises(Question) as q:
            await blender.run(s, None, Intent("blender", text=said, keys=("ask",)))
        assert "not saved" in q.value.text
        return await q.value.choices[0][1](s)

    return asyncio.run(asyncio.wait_for(run(), 30))


@pytest.mark.parametrize("there", [False, True])
def test_after_the_yes_it_is_done(pc, there):
    p = pc(there)
    assert go(p) == "did: how many objects are there"
    assert p.did == [*([] if there else ["install"]), "close", ("launch", r"C:\Blender\blender.exe", str(p.file))] and p.said == []


def test_a_scene_never_saved_opens_without_a_file_and_blender_asks_first(pc):
    p = pc(title="* (Unsaved) - Blender 5.3.1", asks=25)
    assert go(p).startswith("did") and p.did[-1][2] == "" and "whether to save" in p.said[0]


def test_two_blenders_are_not_guessed(pc, monkeypatch):
    p = pc()

    async def two():
        return [dict(id=ID, processName="blender", title="a", handle=5), dict(id=ID[:-1] + "3", processName="blender", title="b", handle=6)]

    monkeypatch.setattr(tasks, "windows", two)
    with pytest.raises(InstantError, match="several"):
        go(p)
    assert "close" not in p.did
