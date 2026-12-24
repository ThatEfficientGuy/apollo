"""Blender by voice (server/blender.py, shapes.py). What runs inside Blender
itself (in_blender.py) is tried with NIGHT/tools/live.py and own_blender.py."""

import asyncio
import functools
import json
import re
from pathlib import Path
from types import SimpleNamespace as N

import pytest

import freefall.server.session  # noqa: F401  (blender.py needs its modules)
from freefall.instant import InstantError, Intent
from freefall.server import blender, shapes
from freefall.server.questions import Question


def waits(test):
    @functools.wraps(test)
    def run(*a, **k):
        asyncio.run(test(*a, **k))

    return run


WORDS = json.loads((Path(__file__).parent / "fixtures" / "blender_words.json").read_text("utf-8"))


@pytest.mark.parametrize("said, meant", WORDS, ids=[w[0] for w in WORDS])
def test_understood(said, meant):
    """Each of these was tried in Blender or read one by one, in English, in
    French and as the speech model mishears it."""
    got = blender.understood(said)
    if got and got[0] == "do":
        got = ["do", *json.loads(got[1])]
    assert (list(got) if got else None) == meant


def part(name, group="", at=(0, 0, 1), size=(2, 2, 2), color=None, **more):
    return {"name": name, "type": "mesh", "shape": "cube", "light": "", "group": group, "at": list(at), "size": list(size), "color": color, "selected": False, "hidden": False, "parent": "", "modifiers": [], "turn": [0, 0, 0], **more}


RED, BLACK, WHITE = [0.85, 0.17, 0.17], [0.04, 0.04, 0.05], [1, 1, 1]
SCENE = {
    "objects": [
        part("Body", "Car", (5, 0, 1), (2, 4, 1), RED), part("Wheel", "Car", (4, 1, 0.3), (0.3, 0.6, 0.6), BLACK), part("Wheel.001", "Car", (6, 1, 0.3), (0.3, 0.6, 0.6), BLACK), part("Roof", "Car", (5, 0, 1.6), (1.6, 1.6, 0.2), RED),
        part("Body.001", "Snowman", (0, 0, 0.7), (1.4, 1.4, 1.4), WHITE), part("Hat", "Snowman", (0, 0, 2.5), (0.6, 0.6, 0.6), BLACK),
        part("Trunk", "Tree", (-4, 0, 1)), part("Trunk.001", "Tree.001", (-8, 0, 1)), part("Cube", at=(0, 5, 1)),
    ],
    "active": "", "unit": 1.0, "mode": "object", "right": [1, 0, 0], "count": 9,
}  # fmt: skip


def test_a_thing_is_all_its_parts():
    assert blender.resolve("the snowman", SCENE) == ["Body.001", "Hat"]
    assert blender.resolve("all the trees", SCENE) == ["Trunk", "Trunk.001"]
    assert blender.resolve("the cube", SCENE) == ["Cube"]
    with pytest.raises(InstantError, match="dragon"):
        blender.resolve("the dragon", SCENE)


def test_a_blue_car_keeps_its_black_tires():
    op = blender.settle([{"do": "set", "who": "the car", "color": "#1F6FEB"}], SCENE)[0]
    assert op["who"] == ["Body", "Roof"]
    assert blender.told(op, [], SCENE) == "The car is blue now."


def test_what_replaces_something_is_as_high_and_on_the_same_spot():
    gone, new = blender.settle([{"do": "thing", "kind": "penguin", "name": "Penguin", "instead": "the snowman"}], SCENE)
    assert gone == {"do": "delete", "who": ["Body.001", "Hat"]}
    assert new["at"] == [0, 0, 0] and new["high"] == pytest.approx(2.8)


def test_a_taller_tree_is_a_bigger_tree():
    op = blender.settle([{"do": "set", "who": "the snowman", "side_size": ["z", 5.6]}], SCENE)[0]
    assert op["scale"] == pytest.approx(2.0)
    assert blender.settle([{"do": "set", "who": "the cube", "side_size": ["z", 4.0]}], SCENE)[0]["scale"] == [1, 1, 2.0]


def test_true_size_among_other_things_and_a_visible_one_when_alone():
    mug = {"do": "thing", "kind": "mug", "name": "Mug"}
    assert blender.settle([mug], SCENE)[0]["high"] == pytest.approx(0.1)
    assert not blender.settle([mug], {"objects": []})[0].get("high")


def test_things_are_said_by_their_name():
    assert blender._names(["Body.001", "Hat"], SCENE) == "the snowman"
    assert blender._names(["Trunk", "Trunk.001"], SCENE) == "Trunk and Trunk.001" or blender._names(["Trunk", "Trunk.001"], SCENE) == "the 2 trees"
    assert blender._names(["Hat"], SCENE) == "Hat"
    assert blender._counted(["castle", "knight", "knight", "axe"]) == "a castle, two knights and an axe"
    assert blender._counted(["person", "person"]) == "two people"


@pytest.mark.parametrize(
    "op",
    [
        {"do": "run", "code": "import os"}, {"do": "add", "kind": "python"}, {"do": "set", "who": "Cube", "color": "url(x)"}, {"do": "set", "who": "Cube", "scale": -1},
        {"do": "add", "kind": "cube", "size": float("nan")}, {"do": "set", "who": "Cube", "at": "here"}, {"do": "add", "kind": "cube", "size": 1e9},
    ],
)  # fmt: skip
def test_only_known_actions_and_sane_numbers(op):
    with pytest.raises(ValueError):
        blender.checked(op)


def test_unknown_fields_never_reach_blender():
    assert blender.checked({"do": "add", "kind": "cube", "path": "C:/x", "script": "1"}) == {"do": "add", "kind": "cube"}


def test_every_ready_made_thing_is_whole():
    seen: dict[str, str] = {}
    for block in shapes.FILE.read_text("utf-8").split("\n## ")[1:]:
        names = [n.strip().casefold() for n in block.split("\n")[0].partition(" = ")[0].split("|")]
        for n in names:
            assert n not in seen, f"{n} is a {names[0]} and a {seen[n]}"
            seen[n] = names[0]
    assert len(shapes.names()) > 260
    for name in shapes.names():
        op = blender.settle([{"do": "thing", "kind": name, "name": name}], {"objects": []})[0]
        assert op["parts"], name
        blender.checked(op)
        assert shapes.is_place(name) or name == "grass" or shapes.height(name) > 0, name


@pytest.mark.parametrize("said, name", [("cats", "cat"), ("people", "person"), ("mice", "mouse"), ("chat", "cat"), ("maisons", "house"), ("voiture", "car"), ("gâteau", "cake"), ("cherries", "cherry"), ("nothing", None)])
def test_called(said, name):
    assert shapes.called(said) == name


def test_named_in_a_request():
    assert shapes.near("make a round table with a cake on it") == ["round table", "cake"]


@pytest.mark.parametrize(
    "line, meant",
    [
        ("thing pine tree; at -4 2 0; scattered; times 6", {"do": "thing", "kind": "pine tree", "name": "Pine tree", "at": [-4.0, 2.0, 0.0], "scatter": True, "count": 6}),
        ("thing tree Bob; 3; on Home", {"do": "thing", "kind": "tree", "name": "Bob", "high": 3.0, "on": "Home"}),
        ("kind cube Body; 1 2 3; on floor; tan", {"do": "add", "kind": "cube", "name": "Body", "size": [1.0, 2.0, 3.0], "on": "floor", "color": "#D2B48C"}),
        ("cone Hat; 1 1 2; on Home; tip 0.5", {"do": "add", "kind": "cone", "name": "Hat", "size": [1.0, 1.0, 2.0], "on": "Home", "tip": 0.5}),
    ],
)
def test_what_the_model_writes(line, meant):
    assert blender.lines(line) == [meant]


def test_a_garage_stands_beside_a_house_and_a_clock_hangs_on_a_wall():
    garage = blender._with_parts({"do": "thing", "kind": "garage", "name": "Garage", "stick": "House", "side": "right"})
    assert garage["beside"] == "House" and "stick" not in garage
    clock = blender._with_parts({"do": "thing", "kind": "clock", "name": "Clock", "on": "Wall"})
    assert clock["stick"] == "Wall" and "on" not in clock
    assert "drop" not in blender._with_parts({"do": "thing", "kind": "cloud", "name": "Cloud", "drop": True})


# ----------------------------------------------------------- with a made-up Blender


class Fake:
    """Remembers what it was asked, and says that it did it."""

    def __init__(self, scene):
        self.scene, self.asked, self.done = scene, [], []

    async def __call__(self, pid, what, most=0.0, **more):
        self.asked.append((what, more))
        if what == "look":
            return {**self.scene, "made": blender.made()}
        if what != "do":
            return {}
        new = []
        for op in more["ops"]:
            self.done.append(op)
            if op["do"] in ("add", "thing"):
                new.append(op.get("name") or op["kind"].capitalize())
        return {"new": new, "failed": []}


@pytest.fixture
def fake(monkeypatch):
    b = Fake(SCENE)
    monkeypatch.setattr(blender, "ask", b)
    monkeypatch.setattr(blender, "linked", lambda: 7)
    monkeypatch.setattr(blender, "_undone_until", 0.0)
    monkeypatch.setattr("freefall.server.windows_tasks.check", lambda s: None)
    return b


def session(front="blender"):
    return N(platform="windows", owner=True, front_app=lambda: front, stopping=False, guard_tripped=lambda: False)


async def say(text):
    return await blender.run(session(), None, Intent("blender", text=text, keys=blender.understood(text)))


@waits
async def test_a_request_is_one_step_of_undo(fake):
    assert await say("make the car blue and the snowman yellow") == "The car is blue now. The snowman is yellow now."
    assert [w for w, _ in fake.asked].count("commit") == 1
    assert blender.read(session(), "undo").keys == ("undo", "1")


@waits
async def test_the_model_may_name_a_thing_before_it_makes_it(fake, monkeypatch):
    async def written(session, system, text, most):
        for line in ("thing dog; front of Tree house", "thing tree house; at 0 0 5", "sausage", "thing cat; on Tree house"):
            yield line

    monkeypatch.setattr(blender, "written", written)
    said = await say("make a dog next to a tree house with a cat")
    assert said.startswith("Made a tree house, a cat and a dog. 1 part did not work.")
    dog = next(op for op in fake.done if op.get("name") == "Dog")
    assert dog["beside"] == ["Tree house"] and dog["side"] == "front"


@waits
async def test_nothing_is_deleted_that_nobody_asked_to_delete(fake, monkeypatch):
    async def written(session, system, text, most):
        yield "delete Cube"
        yield "thing castle"

    monkeypatch.setattr(blender, "written", written)
    await say("build a castle with a moat around it")
    assert not [op for op in fake.done if op["do"] == "delete"]


@waits
async def test_an_older_script_in_blender_is_renewed_once(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(blender, "_homes", lambda: [tmp_path])
    monkeypatch.setattr(blender, "_renewed", set())
    (tmp_path / blender.ADDON).write_text("old")
    look = await blender.renew(7, {"objects": [], "made": "older"})
    assert look["made"] == blender.made()
    assert (tmp_path / blender.ADDON).read_bytes() == Path(blender.__file__).with_name("in_blender.py").read_bytes()
    await blender.renew(7, {"objects": [], "made": "older"})
    assert [w for w, _ in fake.asked].count("renew") == 1


@waits
async def test_he_asks_once_before_he_puts_anything_in_blenders_folder(monkeypatch, tmp_path):
    home = tmp_path / "5.3" / "scripts" / "startup"
    monkeypatch.setattr(blender, "_homes", lambda: [home])
    monkeypatch.setattr(blender, "linked", lambda: None)
    monkeypatch.setattr(blender, "running", lambda: [7])
    monkeypatch.setattr(blender, "_declined", False)
    monkeypatch.setattr("freefall.server.windows_tasks.check", lambda s: None)
    with pytest.raises(Question) as asked:
        await say("add a cube")
    assert not home.exists()
    assert blender.read(session(), "add a cube") is None  # not asked twice: the mouse does it

    async def restart(s):  # then he opens Blender again: tests/test_blender_restart.py
        raise InstantError("no Blender here")

    monkeypatch.setattr(blender, "restart", restart)
    with pytest.raises(InstantError, match="no Blender here"):
        await asked.value.choices[0][1](session())
    assert (home / blender.ADDON).exists()


def test_undo_is_the_users_own_when_apollo_did_nothing(monkeypatch):
    monkeypatch.setattr(blender, "_undone_until", 0.0)
    assert blender.read(session(), "undo") is None


def test_only_when_blender_is_in_front_or_named(monkeypatch):
    monkeypatch.setattr(blender, "linked", lambda: 7)
    assert blender.read(session("brave"), "add a cube") is None
    assert blender.read(session("brave"), "in Blender add a cube") is not None


def test_what_runs_in_blender_has_no_way_out():
    """No network, no programs, and code only from its own file."""
    code = Path(blender.__file__).with_name("in_blender.py").read_text("utf-8")
    used = set(re.findall(r"^\s*(?:import|from) ([\w.]+)", code, re.M))
    assert used == {"ctypes", "hashlib", "json", "math", "mmap", "os", "types", "bmesh", "bpy", "mathutils"}
    assert not re.search(r"os\.(?:system|popen|startfile|remove|unlink)|\beval\(|__import__", code)
    assert code.count("exec(") == 1 and "open(__file__" in code
