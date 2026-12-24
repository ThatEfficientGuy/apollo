"""Sketches, pads and pockets by voice, in the real FreeCAD without its window:
what is said, what he answers, and the volume that is there afterwards."""

import asyncio
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

from freefall.instant import InstantError
from freefall.server import freecad

FOUND = sorted(Path(os.environ.get("ProgramFiles", "C:/none")).glob("FreeCAD*/bin/freecadcmd.exe"))
real = pytest.mark.skipif(sys.platform != "win32" or not FOUND, reason="FreeCAD is not installed")
PI = math.pi


class Talk:
    def __init__(self, tmp_path, monkeypatch):
        here = Path(__file__).parent
        (tmp_path / "home").mkdir()
        env = {**os.environ, "FREECAD_USER_HOME": (tmp_path / "home").as_posix(), "IN_FREECAD": (here.parent / "src/freefall/server").as_posix(), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        env.pop("PYTHONPATH", None)
        script = f"exec(compile(open(r'{(here / 'freecad_talk.py').as_posix()}', encoding='utf-8').read(), 'freecad_talk', 'exec'))"
        self.p = subprocess.Popen([str(FOUND[-1]), "-c", script], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        monkeypatch.setattr(freecad, "ask", self.ask)
        monkeypatch.setattr(freecad, "linked", lambda: 7)
        monkeypatch.setattr(freecad, "renew", self.same)
        monkeypatch.setattr(freecad, "_last", [])
        monkeypatch.setattr("freefall.server.windows_tasks.check", lambda s: None)
        self.look = {}

    async def same(self, pid, look):
        return look

    async def ask(self, pid, what, most=25.0, **more):
        self.p.stdin.write(json.dumps({"what": what, **more}).encode() + b"\n")
        self.p.stdin.flush()
        for line in self.p.stdout:
            if line.startswith(b"@@"):
                got = json.loads(line[2:])
                if "error" in got:
                    raise InstantError(f"FreeCAD says: {got['error']}.")
                return got["ok"]
        raise AssertionError("FreeCAD ended")

    def say(self, text):
        how = freecad.understood(text)
        assert how is not None, f"“{text}” is not understood"
        told = asyncio.run(freecad.run(None, None, freecad.Intent("freecad", text=text, keys=how)))
        self.look = asyncio.run(self.ask(7, "look"))
        return told

    def volume(self, name=None):
        rows = self.look["objects"]
        return next(r["volume"] for r in rows if name in (None, r["name"]))


@pytest.fixture
def talk(tmp_path, monkeypatch):
    t = Talk(tmp_path, monkeypatch)
    yield t
    t.p.stdin.close()
    t.p.wait(20)


@real
def test_from_a_sketch_to_a_part(talk):
    near = lambda v: pytest.approx(v, abs=0.6)  # noqa: E731
    talk.say("make a new sketch")
    with pytest.raises(InstantError, match="empty"):
        talk.say("pad it 10 mm")
    assert "40 × 20" in talk.say("draw a 40 by 20 rectangle in the sketch")
    assert talk.say("Pad this sketch 10 mm.") == "“Sketch” is padded, 10 mm high."
    assert talk.volume() == near(8000)
    assert "13 mm high" in talk.say("make it 3 higher")
    assert talk.volume() == near(10400)
    assert "10 mm high" in talk.say("the height of the pad should be 10")
    talk.say("make a sketch on top of it")
    talk.say("draw a 10 mm circle in the sketch")
    assert talk.say("pocket it 4 mm deep") .endswith("4 mm deep.")
    assert talk.volume() == near(8000 - PI * 25 * 4)
    talk.say("make the pocket 2 mm deep")
    assert talk.volume() == near(8000 - PI * 25 * 2)
    assert talk.say("undo") == "Taken back."
    assert talk.volume() == near(8000 - PI * 25 * 4)
    talk.say("cut a slot 20 by 4 through it")
    assert talk.volume() < 8000 - PI * 25 * 4 - 200
    assert "Pocket" in talk.say("delete the last pocket")
    assert talk.volume() == near(8000 - PI * 25 * 4)
    with pytest.raises(InstantError, match="stands on it|made from it"):
        talk.say("delete the pad")
    assert talk.volume() == near(8000 - PI * 25 * 4)
    assert talk.say("what is wrong with the sketch").startswith("I find no mistake")
    talk.say("fais une poche de 1 mm")  # the slot's sketch is free again
    assert talk.say("what is selected") == "Nothing is selected."
    with pytest.raises(InstantError, match="no panel"):
        talk.say("press OK")
    with pytest.raises(InstantError, match="no fillet|no “fillet”"):
        talk.say("delete the fillet")


@real
def test_nothing_there_yet(talk):
    with pytest.raises(InstantError):
        talk.say("pad it 5 mm")
    talk.say("make a box 30 by 30 by 10")
    with pytest.raises(InstantError, match="no sketch"):
        talk.say("make a pocket 3 mm deep")
    assert talk.volume() == pytest.approx(9000)
    talk.say("round the edges by 1 mm")
    assert talk.volume("Box") < 9000


def _rows(*names, **more):
    return {"objects": [], "steps": [{"name": n, "kind": k, "in": "Body", "selected": False, "edited": False, **({"used": [], "empty": False, "free": 0} if k == "sketch" else {"value": 5.0}), **more.get(n, {})} for n, k in names]}


def test_which_step_is_meant():
    look = _rows(("Sketch", "sketch"), ("Pad", "pad"), ("Sketch001", "sketch"), ("Pocket", "pocket"), ("Pocket001", "pocket"), Sketch={"used": ["Pad"]})
    one = lambda text: freecad.settle(json.loads(freecad.understood(text)[1])[0], look)  # noqa: E731
    assert one("delete the last pocket")["steps"] == ["Pocket001"] and one("delete the first pocket")["steps"] == ["Pocket"]
    assert one("delete all the pockets")["steps"] == ["Pocket", "Pocket001"]
    assert one("pad it")["step"] == "Sketch001"  # the first is used already
    assert one("make the pocket 3 mm deep") == {"do": "step", "step": "Pocket001", "kind": "pocket", "was": 5.0, "to": 3.0}
    assert one("change the pad to 12 mm")["to"] == 12
    look["steps"][0]["edited"] = True
    assert one("draw a 20 mm circle") == {"do": "draw", "step": "Sketch", "kind": "circle", "size": [20.0, 20.0]}
    look["steps"][0]["edited"] = False
    assert one("draw a 20 mm circle")["do"] == "add"
    with pytest.raises(InstantError, match="only 2"):
        one("delete the third pocket")


@pytest.mark.parametrize(
    "wrong, says",
    [
        ({"why": "open", "which": [[1.5, 2]], "count": 2}, "2 ends of lines are loose, the first at 1.5, 2"),
        ({"why": "conflict", "which": [1, 2]}, "number 1 and 2"),
        ({"why": "error", "text": "Failed to make face"}, "FreeCAD says: Failed to make face"),
    ],
)
def test_why_it_is_red(wrong, says):
    assert says in freecad.problems(_rows(("Sketch", "sketch"), Sketch={"wrong": wrong}))


@pytest.mark.parametrize("said", ["why is the sky red", "what is wrong with you", "say okay", "open the path", "close the window", "press enter", "close the tab", "cancel my meeting"])
def test_not_for_freecad(said):
    assert freecad.understood(said) is None


@pytest.mark.parametrize("said, does", [("make a new sketch", "sketch"), ("open the sketch", "edit"), ("close the sketch", "press"), ("extrude l'esquisse de 5 mm", "pad"), ("raise it 20 mm", "set"), ("sketch on the floor", "sketch")])
def test_what_he_could_not_do_before(said, does):
    assert json.loads(freecad.understood(said)[1])[0]["do"] == does


@pytest.mark.parametrize(
    "said, how",
    [
        ("where is the pocket", "where"), ("where do I find the measure tool", "where"), ("où est la poche", "where"), ("what is the shortcut for pad", "keys"), ("what does the pad tool do", "does"),
        ("how do I make a pocket", "how"), ("how can I cut a hole through it", "how"), ("comment je fais une poche", "how"), ("what's the difference between a pad and a pocket", "how"), ("add a horizontal constraint", "use"), ("use the trim tool", "use"),
        ("where is my phone, Apollo", None), ("how do I cook rice in Minecraft", None), ("how do you feel", None), ("what is the capital of Japan", None), ("where is Discord", None),
    ],
)  # fmt: skip
def test_help_in_freecad(said, how):
    found = freecad.understood(said)
    assert (found and found[0]) == how, found
