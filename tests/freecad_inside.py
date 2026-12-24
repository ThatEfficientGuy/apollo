"""Run by FreeCAD itself (test_in_freecad.py): what in_freecad.py builds has the
size and the volume that can be worked out on paper."""

import json
import math
import os
import sys
import traceback

sys.path.insert(0, os.environ["IN_FREECAD"])
import in_freecad as F  # noqa: E402


def go(*ops, bad=None):
    got = F.do(list(ops), "test")
    if bad is None:
        assert not got["failed"], got["failed"]
    else:
        assert got["failed"] and bad in got["failed"][0][1], got
    return got["new"]


def part(name="Box"):
    return next(r for r in F.look()["objects"] if r["name"] == name)


def near(a, b, by=0.5):
    assert abs(a - b) <= by, (a, b)


def new_ways():
    """Halves, cut off sides, mirrors, letters, lids, laid flat (2026-12-24): measured."""
    App = F.App
    box, set_ = {"do": "add", "kind": "box"}, {"do": "set", "who": ["Box"]}
    size = lambda *v, name="Box": [near(a, b, 0.01) for a, b in zip(part(name)["size"], v, strict=True)]  # noqa: E731
    vol = lambda name="Box": F.named(name).Shape.Volume  # noqa: E731
    middle = lambda name="Box": F.named(name).Shape.Solids[0].CenterOfMass  # noqa: E731

    App.newDocument("Off")
    go({**box, "size": [60, 40, 20]}, {"do": "slice", "who": ["Box"], "side": "top", "by": 5})
    size(60, 40, 15)
    go({**set_, "size": [80, None, None]})  # what was cut off stays off
    size(80, 40, 15), near(vol(), 80 * 40 * 15)
    go({**set_, "size": [None, None, 30]})
    size(80, 40, 30), near(vol(), 80 * 40 * 30)
    go({"do": "slice", "who": ["Box"], "side": "left", "by": 90}, bad="only 80 mm")

    App.newDocument("Half")
    go({**box, "size": [60, 40, 20]}, {"do": "hole", "who": ["Box"], "wide": 5, "where": "corners"}, {"do": "slice", "who": ["Box"]})
    size(30, 40, 20), size(30, 40, 20, name="Box 2")
    near(vol(), vol("Box 2"), 0.01), near(vol(), 30 * 40 * 20 - 2 * math.pi * 2.5**2 * 20)
    assert abs(middle().x - middle("Box 2").x) > 29
    go({**set_, "size": [50, None, None]})
    size(50, 40, 20), near(vol(), 50 * 40 * 20 - 2 * math.pi * 2.5**2 * 20)

    App.newDocument("Sunk")  # countersunk: a cone of 90 degrees, twice as wide as the hole at its mouth
    cone = lambda rr: math.pi * rr * (4 * rr**2 + 2 * rr**2 + rr**2) / 3 - math.pi * rr**3  # noqa: E731  what it takes beside the hole
    go({**box, "size": [60, 40, 10]}, {"do": "hole", "who": ["Box"], "wide": 4, "where": "corners", "sink": True})
    near(vol(), 60 * 40 * 10 - 4 * (math.pi * 4 * 10 + cone(2)), 0.5)
    assert part()["holes"] == 4
    go({"do": "drill", "who": ["Box"], "wide": 6})  # the cones grow with the holes
    near(vol(), 60 * 40 * 10 - 4 * (math.pi * 9 * 10 + cone(3)), 0.5)
    go({**set_, "size": [80, None, 20]})  # and stay at their mouth when the part grows
    near(vol(), 80 * 40 * 20 - 4 * (math.pi * 9 * 20 + cone(3)), 0.5)
    go({"do": "sink", "who": ["Box"]}, bad="already")
    go({**set_, "move": [50, 0, 0], "turn": {"axis": [1, 0, 0], "by": 180}})
    near(vol(), 80 * 40 * 20 - 4 * (math.pi * 9 * 20 + cone(3)), 0.5)
    go({"do": "fill", "who": ["Box"]})
    near(vol(), 80 * 40 * 20)
    go({"do": "hole", "who": ["Box"], "wide": 5}, {"do": "sink", "who": ["Box"]})  # one that is there already
    near(vol(), 80 * 40 * 20 - math.pi * 6.25 * 20 - cone(2.5), 0.5)
    App.newDocument("Thin")
    go({**box, "size": [60, 40, 2]}, {"do": "hole", "who": ["Box"], "wide": 6, "sink": True}, bad="too thin")

    App.newDocument("Mirror")
    go({"do": "add", "kind": "ramp", "size": [40, 20, 20]}, {"do": "mirror", "who": ["Ramp"], "copy": True})
    size(40, 20, 20, name="Ramp"), size(40, 20, 20, name="Ramp 2")
    left, right, b = middle("Ramp"), middle("Ramp 2"), F.box([F.named("Ramp")]).Center
    near(left.x - b.x, -(right.x - F.box([F.named("Ramp 2")]).Center.x), 0.01)
    go({"do": "set", "who": ["Ramp 2"], "move": [20, 0, 0]})
    near(middle("Ramp 2").x, right.x + 20, 0.01), near(middle("Ramp").x, left.x, 0.01)
    was, about = middle("Ramp 2"), F.box([F.named("Ramp 2")]).Center
    go({"do": "set", "who": ["Ramp 2"], "turn": {"axis": [0, 0, 1], "by": 90}})  # to the left, like everything else
    near(middle("Ramp 2").y - about.y, was.x - about.x, 0.01)

    App.newDocument("Lay")
    go({**box, "size": [10, 20, 60]}, {"do": "hole", "who": ["Box"], "wide": 5}, {"do": "lay", "who": ["Box"], "how": "flat"})
    size(60, 20, 10), near(F.box([F.named("Box")]).ZMin, 0, 0.01)
    go({**set_, "size": [90, None, None]})
    size(90, 20, 10), near(vol(), 90 * (200 - math.pi * 2.5**2)), near(F.box([F.named("Box")]).ZMin, 0, 0.01)
    go({"do": "drill", "who": ["Box"], "wide": 4})
    near(vol(), 90 * (200 - math.pi * 4))
    go({"do": "lay", "who": ["Box"], "how": "up"})
    size(10, 20, 90)
    go({**set_, "turn": {"axis": [0, 1, 0], "by": 30}})
    go({**set_, "size": [70, None, None]}, bad="while it is turned")

    App.newDocument("Lid")
    go({**box, "size": [50, 40, 30]}, {"do": "lid", "who": ["Box"]}, bad="not hollow")
    go({**box, "size": [50, 40, 30]}, {"do": "hollow", "who": ["Box"], "wall": 2}, {"do": "lid", "who": ["Box"]})
    size(50, 40, 5, name="Lid"), near(vol("Lid"), 50 * 40 * 2 + 45.6 * 35.6 * 3)

    App.newDocument("Words")
    go({**box, "size": [60, 40, 20]}, {"do": "words", "who": ["Box"], "text": "Anna", "face": "top"})
    cut = 60 * 40 * 20 - vol()
    assert 50 < cut < 1000, cut
    go({**set_, "size": [90, None, None]})
    near(90 * 40 * 20 - vol(), cut, 0.5)
    go({"do": "round", "who": ["Box"], "by": 2, "edges": "all"})  # not the letters
    size(90, 40, 20)
    go({**set_, "size": [10, None, None]}, bad="bigger than that side")
    App.newDocument("Out")
    go({**box, "size": [60, 40, 20]}, {"do": "words", "who": ["Box"], "text": "HI", "face": "front", "raise": True, "deep": 2})
    size(60, 42, 20)
    go({**set_, "size": [None, 52, None]})
    size(60, 52, 20)
    go({"do": "add", "kind": "sphere", "size": [30, 30, 30]}, {"do": "words", "who": ["Sphere"], "text": "HI", "face": "top"}, bad="not flat")

    App.newDocument("Next")
    go({**box, "size": [60, 40, 20]}, {"do": "hole", "who": ["Box"], "wide": 5}, {"do": "hole", "who": ["Box"], "next": True})
    near(vol(), 60 * 40 * 20 - 2 * math.pi * 2.5**2 * 20)
    go({"do": "hole", "who": ["Box"], "next": True, "wide": 8})
    near(vol(), 60 * 40 * 20 - (2 * math.pi * 2.5**2 + math.pi * 16) * 20)


def row(name):
    return next(r for r in F.look()["steps"] if r["name"] == name)


def sketches():
    pi, App = math.pi, F.App
    App.newDocument("Steps")
    body = lambda: F.named("Body").Shape.Volume  # noqa: E731
    assert go({"do": "draw", "kind": "rectangle", "size": [40, 20]}) == ["Sketch"]
    assert row("Sketch")["free"] == 0 and row("Sketch")["used"] == [] and "wrong" not in row("Sketch")
    assert go({"do": "pad", "step": "Sketch", "by": 10}) == ["Pad"]
    near(body(), 8000)
    assert row("Pad")["value"] == 10 and row("Pad")["in"] == "Body" and row("Sketch")["used"] == ["Pad"]
    go({"do": "step", "step": "Pad", "grow": 5})
    near(body(), 12000)
    F.undo()
    near(body(), 8000)
    go({"do": "draw", "kind": "circle", "size": [5, 5], "step": "Sketch"}, bad="made from")
    # On the top of the pad, and one on the floor, which cuts the wrong way by itself.
    second = go({"do": "draw", "kind": "circle", "size": [6, 6], "at": [10, 0], "on": "top"})[0]
    go({"do": "pocket", "step": second, "by": 4})
    near(body(), 8000 - pi * 9 * 4)
    third = go({"do": "draw", "kind": "slot", "size": [12, 4], "at": [-10, 0], "on": "xy"})[0]
    go({"do": "pocket", "step": third})
    near(body(), 8000 - pi * 9 * 4 - (8 * 4 + pi * 4) * 10)
    pocket = [r["name"] for r in F.look()["steps"] if r["kind"] == "pocket"]
    go({"do": "step", "step": pocket[0], "to": 2})
    near(body(), 8000 - pi * 9 * 2 - (8 * 4 + pi * 4) * 10)
    go({"do": "unstep", "steps": [third]}, bad="is made from it")
    go({"do": "unstep", "steps": [pocket[1]]})
    near(body(), 8000 - pi * 9 * 2)
    go({"do": "unstep", "steps": [third]})
    assert third not in [r["name"] for r in F.look()["steps"]]
    count = len(App.ActiveDocument.Objects)
    go({"do": "unstep", "steps": ["Pad"]}, bad="stands on it")  # and nothing is half gone
    assert len(App.ActiveDocument.Objects) == count
    near(body(), 8000 - pi * 9 * 2)
    # A sketch with a gap: said, not padded.
    import Part

    fourth = go({"do": "draw", "kind": "polygon", "sides": 6, "size": [10, 10], "on": "xz"})[0]
    F.step(fourth).delGeometry(0)
    App.ActiveDocument.recompute()
    assert row(fourth)["wrong"]["why"] == "open" and row(fourth)["wrong"]["count"] == 2, row(fourth)
    before = body()
    go({"do": "pad", "step": fourth, "by": 5}, bad="not closed")
    assert body() == before
    empty = go({"do": "sketch"})[0]
    go({"do": "pad", "step": empty, "by": 5}, bad="is empty")
    # A body made by hand: the dimension that sets its size is found.
    go({"do": "set", "who": ["Body"], "size": [60, None, None]})
    assert part("Body")["size"] == [60, 20, 10], part("Body")
    go({"do": "set", "who": ["Body"], "grow": [0, 0, 3]})
    assert part("Body")["size"] == [60, 20, 13] and row("Pad")["value"] == 13
    App.newDocument("Round")
    go({"do": "pad", "step": go({"do": "draw", "kind": "circle", "size": [20, 20]})[0], "by": 5})
    go({"do": "set", "who": ["Body"], "times": 2})
    assert part("Body")["size"] == [40, 40, 10], part("Body")
    F.step("Sketch").delConstraint(1)
    go({"do": "set", "who": ["Body"], "size": [50, None, None]}, bad="no dimension")
    assert part("Body")["size"] == [40, 40, 10]
    # On a plain box, which is no body: cut into, and padded onto.
    App.newDocument("Plain")
    go({"do": "add", "kind": "box", "size": [30, 30, 10]})
    on = go({"do": "draw", "kind": "circle", "size": [10, 10], "on": "top"})[0]
    go({"do": "pocket", "step": on, "by": 3})
    near(part("Box")["volume"], 9000 - pi * 25 * 3)
    assert F.look()["count"] == 1
    go({"do": "set", "who": ["Box"], "size": [50, None, None]})
    near(part("Box")["volume"], 15000 - pi * 25 * 3)
    go({"do": "add", "kind": "box", "size": [10, 10, 10], "at": [100, 50, 0], "name": "Far"})
    go({"do": "pad", "step": go({"do": "draw", "kind": "rectangle", "size": [4, 4], "on": "top"})[0], "by": 5})
    assert part("Pad")["at"] == [100, 50, 10], part("Pad")
    go({"do": "slot", "size": [8, 4], "by": 2})
    near(part("Pad")["volume"] if "Pad" in [r["name"] for r in F.look()["objects"]] else 0, 0, 1000)
    go({"do": "press"}, bad="no panel")
    assert isinstance(Part, object)


def ready_parts():
    # Every ready part (parts.md), in three sizes: one solid piece on the floor.
    for op in json.load(open(os.environ["IN_FREECAD_OUT"] + "/plans.json", encoding="utf-8")):
        F.App.newDocument("Part")
        name = go(op)[0]
        ob = F.named(name)
        assert ob.Shape.isValid() and len(ob.Shape.Solids) == op["solids"], (name, len(ob.Shape.Solids))
        assert "shelf" in name or part(name)["at"][2] > -0.01, (name, part(name)["at"])
        F.App.closeDocument(F.App.ActiveDocument.Name)


def main():
    if os.environ["IN_FREECAD_SHARE"] != "steps":
        ready_parts()
        print("ALL RIGHT")
        return
    pi = math.pi
    go({"do": "add", "kind": "box", "size": [40, 30, 10]})
    go({"do": "hole", "who": ["Box"], "wide": 4, "where": "corners", "margin": 5})
    near(part()["volume"], 12000 - 4 * pi * 4 * 10)
    go({"do": "round", "who": ["Box"], "by": 2, "edges": "vertical"})
    go({"do": "set", "who": ["Box"], "size": [80, None, None]})
    assert part()["size"] == [80, 30, 10] and part()["holes"] == 4
    near(part()["volume"], 24000 - 4 * pi * 4 * 10 - (4 - pi) * 4 * 10)
    assert sorted(round(h.Placement.Base.x) for h in F._holes(F.named("Box"))) == [-35, -35, 35, 35]  # still 5 from the edge
    F.undo()
    assert part()["size"] == [40, 30, 10]
    F.undo()
    go({"do": "drill", "who": ["Box"], "wide": 6})
    near(part()["volume"], 12000 - 4 * pi * 9 * 10)
    go({"do": "fill", "who": ["Box"]})
    assert part()["volume"] == 12000 and F.look()["count"] == 1 and len(F.App.ActiveDocument.Objects) == 1
    go({"do": "hole", "who": ["Box"], "wide": 4, "face": "front", "deep": 5})
    near(part()["volume"], 12000 - pi * 4 * 5)
    before = part()["volume"]
    go({"do": "round", "who": ["Box"], "by": 60}, bad="too much")
    assert part()["volume"] == before
    go({"do": "add", "kind": "cylinder", "size": [20, 20, 30], "beside": "Box", "side": "top"})
    assert part("Cylinder")["at"] == [0, 0, 10]
    go({"do": "join", "who": ["Box", "Cylinder"]})
    near(part("Joined")["volume"], before + pi * 100 * 30)
    go({"do": "set", "who": ["Joined"], "move": [0, 0, 5], "turn": {"axis": [0, 0, 1], "by": 90}})
    assert part("Joined")["size"] == [30, 40, 40] and part("Joined")["at"][2] == 5
    go({"do": "delete", "who": ["Joined"]})
    assert F.look()["count"] == 0 and F.App.ActiveDocument.Objects == []
    F.undo()
    assert F.look()["count"] == 1
    go({"do": "delete", "who": ["Joined"]})
    go({"do": "add", "kind": "box", "size": [50, 50, 20], "name": "Tray"})
    go({"do": "hollow", "who": ["Tray"], "wall": 2})
    near(part("Tray")["volume"], 50 * 50 * 20 - 46 * 46 * 18)
    go({"do": "copy", "who": ["Tray"], "count": 2, "gap": 5})
    assert [part(n)["at"][0] for n in ("Tray 2", "Tray 3")] == [55, 110]
    go({"do": "add", "kind": "cylinder", "size": [10, 10, 40], "at": [0, 0, 0]})
    go({"do": "cut", "who": ["Tray"], "with": ["Cylinder"]})
    near(part("Tray")["volume"], 50 * 50 * 20 - 46 * 46 * 18 - pi * 25 * 2)
    for kind, size, volume in (("sphere", [10, 10, 10], pi * 1000 / 6), ("cone", [10, 10, 20], pi * 25 * 20 / 3), ("pyramid", [20, 10, 15], 1000), ("ramp", [30, 20, 10], 3000), ("tube", [20, 20, 30], pi * (100 - 64) * 30)):
        name = go({"do": "add", "kind": kind, "size": size})[0]
        near(part(name)["volume"], volume)
        assert part(name)["size"] == size and part(name)["at"][2] == 0
    for kind in ("stl", "step", "3mf"):
        path = os.path.join(os.environ["IN_FREECAD_OUT"], "tray." + kind)
        go({"do": "export", "who": ["Tray"], "path": path, "kind": kind})
        assert os.path.getsize(path) > 500
        go({"do": "export", "who": ["Tray"], "path": path, "kind": kind}, bad="there already")
    go({"do": "add", "kind": "box", "size": [0, 1, 1]}, bad="not possible")
    sketches()
    new_ways()
    print("ALL RIGHT")


try:
    main()
except BaseException:
    traceback.print_exc()
