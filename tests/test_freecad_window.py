"""The whole FreeCAD, its window drawn nowhere: an open sketch, an open panel
with OK and Cancel, its own commands by name. What tests/test_freecad_steps.py
cannot see without an interface."""

import asyncio
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from freefall.instant import InstantError
from freefall.server import freecad

FOUND = sorted(Path(os.environ.get("ProgramFiles", "C:/none")).glob("FreeCAD*/bin/freecad.exe"))
pytestmark = pytest.mark.skipif(sys.platform != "win32" or not FOUND, reason="FreeCAD is not installed")


class Window:
    def __init__(self, folder: Path):
        here = Path(__file__).parent
        self.dir = folder
        (folder / "home").mkdir()
        env = {**os.environ, "FREECAD_USER_HOME": (folder / "home").as_posix(), "IN_FREECAD": (here.parent / "src/freefall/server").as_posix(), "TALK": folder.as_posix(), "QT_QPA_PLATFORM": "offscreen", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        env.pop("PYTHONPATH", None)
        self.p = subprocess.Popen([str(FOUND[-1]), str(here / "freecad_window.py")], env=env, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    async def ask(self, pid, what, most=25.0, **more):
        new, say = self.dir / "ask.new", self.dir / "say.json"
        new.write_text(json.dumps({"what": what, **more}), "utf-8")
        os.replace(new, self.dir / "ask.json")
        end = time.monotonic() + 60
        while True:
            assert self.p.poll() is None, f"FreeCAD ended at {what} {more}"
            assert time.monotonic() < end, f"no answer to {what} {more}"
            try:
                got = json.loads(say.read_text("utf-8"))
                say.unlink()
                break
            except (OSError, ValueError):
                await asyncio.sleep(0.01)
        if "error" in got:
            raise InstantError(f"FreeCAD says: {got['error']}.")
        return got["ok"]

    def look(self):
        return asyncio.run(self.ask(7, "look"))

    def say(self, text):
        how = freecad.understood(text)
        assert how is not None, f"“{text}” is not understood"
        return asyncio.run(freecad.run(None, None, freecad.Intent("freecad", text=text, keys=how)))

    def until(self, there):
        end = time.monotonic() + 8
        while not there(self.look()):
            assert time.monotonic() < end, self.look()
            time.sleep(0.05)

    def size(self):
        return self.look()["objects"][0]["size"]


@pytest.fixture
def window(tmp_path, monkeypatch):
    w = Window(tmp_path)

    async def same(pid, look):
        return look

    monkeypatch.setattr(freecad, "ask", w.ask)
    monkeypatch.setattr(freecad, "linked", lambda: 7)
    monkeypatch.setattr(freecad, "renew", same)
    monkeypatch.setattr(freecad, "_last", [])
    monkeypatch.setattr("freefall.server.windows_tasks.check", lambda s: None)
    yield w
    try:
        (tmp_path / "ask.json").write_text('{"what": "end"}', "utf-8")
        w.p.wait(10)
    except subprocess.TimeoutExpired:
        w.p.kill()


def test_the_open_sketch_and_the_open_panel(window):
    window.say("make a new sketch")
    assert window.look()["steps"][0]["edited"]
    window.say("draw a 20 by 30 rectangle")  # flat, in the open sketch, no plate of its own
    assert window.look()["objects"] == [] and window.look()["steps"][0]["free"] == 0
    assert "G then T" in window.say("where is the trim tool")
    assert window.say("what is the shortcut for a horizontal constraint") == "Horizontal Constraint: H."
    assert window.say("close the sketch") == "Closed." and not window.look()["steps"][0]["edited"]
    assert window.say("use the pad tool").startswith("Pad.")  # grey until a sketch is selected: he selects it
    window.until(lambda look: "ok" in look["panel"])
    with pytest.raises(InstantError, match="panel is still open"):
        window.say("round the edges by 2 mm")
    assert "25 mm high" in window.say("make the pad 25 high") and window.look()["panel"] == []
    assert window.size() == [20, 30, 25]
    window.say("use the pad tool")
    window.until(lambda look: "ok" in look["panel"])
    assert window.say("press cancel") == "Closed." and window.size() == [20, 30, 25]
    window.say("make the body 50 mm wide")
    assert window.size() == [50, 30, 25]
    with pytest.raises(InstantError, match="no command called “banana”"):
        window.say("use the banana tool")
    assert window.say("what does the pad tool do").startswith("Pad: extrudes the selected sketch")
    window.say("undo")
    assert window.size() == [20, 30, 25]


def test_every_command_in_the_help_is_there(window):
    """freecad_help.md names commands; each is in a menu of this FreeCAD."""
    there = set()
    for wb in ("PartDesignWorkbench", "SketcherWorkbench", "PartWorkbench", "DraftWorkbench"):
        asyncio.run(window.ask(7, "workbench", name=wb))
        there |= {" > ".join(r["path"]) for r in asyncio.run(window.ask(7, "commands"))}
    missing = []
    for _, told, _ in freecad.ways():
        for path in re.findall(r"[A-Z][\w-]*(?: [A-Z][\w-]*)*(?: > [A-Z][\w/-]*(?: (?:[A-Z][\w/-]*|to(?= [A-Z])))*)+", told):
            if not any(path.split(" ", k)[-1] in there for k in range(4)):  # "Choose Sketch > New Sketch"
                missing.append(path)
    assert not missing, missing
