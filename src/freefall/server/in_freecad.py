"""Runs inside FreeCAD, not in Apollo (freecad.py puts it in FreeCAD's own Mod
folder, after a yes). Apollo writes one request in memory they share, and this
does it: only the actions listed in DO below, never code or a program. A whole
request is one step for Ctrl+Z. Nothing goes over the network.

Everything is in millimeters. What is made stays FreeCAD's own: a box with its
length in the panel, a cut with its two parts, so the user can go on by hand."""

import ctypes
import hashlib
import json
import math
import mmap
import os
import types

import FreeCAD as App
import Part

V = App.Vector
try:
    with open(__file__, "rb") as _me:
        MADE = hashlib.sha256(_me.read()).hexdigest()[:16]
except (OSError, NameError):
    MADE = ""
SIZE = 1 << 20
CHANNEL = rf"Local\Apollo.FreeCAD.{os.getpid()}"
MOST = 120
_shared = _timer = None
_busy = False  # FreeCAD runs its timers also in the middle of a long step
_wakes = 0  # looks more, quickly, before it only listens now and then


def gui():
    if not App.GuiUp:
        return None
    import FreeCADGui

    return FreeCADGui


def document(make=False):
    doc = App.ActiveDocument
    if doc is None and make:
        doc = App.newDocument("Unnamed")
        if gui():
            gui().ActiveDocument.ActiveView.viewIsometric()
    if doc is None:
        raise ValueError("no drawing is open")
    return doc


# ------------------------------------------------------------------- finding


def parts(ob):
    """What it is made of, one step down."""
    out = []
    for name in ("Base", "Tool", "Source"):
        p = getattr(ob, name, None)
        if hasattr(p, "TypeId") and hasattr(p, "Shape"):
            out.append(p)
    out += [p for p in getattr(ob, "Shapes", None) or [] if hasattr(p, "Shape")]
    faces = getattr(ob, "Faces", None)
    if isinstance(faces, tuple) and faces and hasattr(faces[0], "Shape"):
        out.append(faces[0])
    return out


def leaves(ob):
    below = parts(ob) if ob.TypeId != "PartDesign::Body" else []
    return [x for p in below for x in leaves(p)] if below else [ob]


def root(ob):
    """The first shape it was: its length and height are changed there."""
    while ob.TypeId != "PartDesign::Body" and (below := parts(ob)):
        ob = below[0]
    return ob


def things():
    """What stands in the drawing: not what a cut or a body is made of."""
    out = []
    for ob in document().Objects:
        if not hasattr(ob, "Shape") or ob.Shape.isNull() or ob.TypeId.startswith(("App::", "Sketcher::")):
            continue
        if any(ob in parts(user) or user.TypeId == "PartDesign::Body" and ob in user.Group for user in ob.InList):
            continue
        out.append(ob)
    return out


def named(name):
    found = next((ob for ob in things() if ob.Label == str(name)), None)
    if found is None:
        raise ValueError(f"there is no “{name}”")
    return found


def several(who):
    return [named(n) for n in who]


def box(objects):
    b = App.BoundBox()
    for ob in objects:
        # The true size: the quick one is a little too big for round things.
        b.add(ob.Shape.optimalBoundingBox(False) if hasattr(ob.Shape, "optimalBoundingBox") else ob.Shape.BoundBox)
    return b


def free(name, me=None):
    used = {ob.Label for ob in document().Objects if ob is not me and (me is None or ob.Name != me.Name)}
    if name not in used:
        return name
    n = 2
    while f"{name} {n}" in used:
        n += 1
    return f"{name} {n}"


# -------------------------------------------------------------------- making

_SIZES = {  # which property is how wide, deep and high; "2": half of it is kept
    "Part::Box": ("Length", "Width", "Height"),
    "Part::Cylinder": ("2Radius", "2Radius", "Height"),
    "Part::Sphere": ("2Radius", "2Radius", "2Radius"),
    "Part::Cone": ("2Radius1", "2Radius1", "Height"),
    "Part::Prism": ("2Circumradius", "2Circumradius", "Height"),
}


def shape(kind, size, op):
    doc, (x, y, z) = document(True), (float(s) for s in size)
    if min(x, y, z) <= 0 or max(x, y, z) > 100_000:
        raise ValueError("that size is not possible")
    if kind == "box":
        ob = doc.addObject("Part::Box", "Box")
        ob.Length, ob.Width, ob.Height = x, y, z
        ob.Placement.Base = V(-x / 2, -y / 2, 0)
    elif kind == "cylinder":
        ob = doc.addObject("Part::Cylinder", "Cylinder")
        ob.Radius, ob.Height = x / 2, z
    elif kind == "sphere":
        ob = doc.addObject("Part::Sphere", "Sphere")
        ob.Radius = x / 2
        ob.Placement.Base = V(0, 0, x / 2)
    elif kind == "cone":
        ob = doc.addObject("Part::Cone", "Cone")
        ob.Radius1, ob.Radius2, ob.Height = x / 2, float(op.get("tip") or 0) / 2, z
    elif kind in ("prism", "pyramid"):
        sides = int(op.get("sides") or (6 if kind == "prism" else 4))
        if kind == "prism":
            ob = doc.addObject("Part::Prism", "Prism")
            ob.Polygon, ob.Circumradius, ob.Height = sides, x / 2, z
        else:
            ob = doc.addObject("Part::Wedge", "Pyramid")
            ob.Xmin = ob.Ymin = ob.Zmin = 0
            ob.Xmax, ob.Zmax, ob.Ymax = x, y, z  # it grows along Y: stood up below
            ob.X2min = ob.X2max = x / 2
            ob.Z2min = ob.Z2max = y / 2
            ob.Placement = App.Placement(V(-x / 2, y / 2, 0), App.Rotation(V(1, 0, 0), 90))
    elif kind == "ramp":
        ob = doc.addObject("Part::Wedge", "Ramp")
        ob.Xmin = ob.Ymin = ob.Zmin = ob.Z2min = ob.X2min = 0
        ob.Xmax, ob.Zmax, ob.Ymax = x, y, z
        ob.X2max, ob.Z2max = 0, y
        ob.Placement = App.Placement(V(-x / 2, y / 2, 0), App.Rotation(V(1, 0, 0), 90))
    elif kind == "torus":
        ob = doc.addObject("Part::Torus", "Ring")
        thick = min(float(op.get("thick") or x / 5), x / 2.01)
        ob.Radius1, ob.Radius2 = (x - thick) / 2, thick / 2
        ob.Placement.Base = V(0, 0, thick / 2)
    elif kind == "gear":
        from PartDesign import InvoluteGearFeature

        teeth = max(5, min(int(op.get("teeth") or 20), 200))
        flat = InvoluteGearFeature.makeInvoluteGear("Teeth")
        flat.NumberOfTeeth, flat.Modules = teeth, f"{x / (teeth + 2)} mm"
        ob = doc.addObject("Part::Extrusion", "Gear")
        ob.Base, ob.DirMode, ob.LengthFwd, ob.Solid = flat, "Normal", z, True
        hide(flat)
    elif kind == "tube":
        wall = min(float(op.get("thick") or max(x / 10, 1)), x / 2.01)
        inner = doc.addObject("Part::Cylinder", "Inside")
        inner.Radius, inner.Height = x / 2 - wall, z
        outer = doc.addObject("Part::Cylinder", "Outside")
        outer.Radius, outer.Height = x / 2, z
        ob = cut(outer, inner, "Tube")
    else:
        raise ValueError(f"unknown shape {kind}")
    doc.recompute()
    return ob


def cut(base, tool, label):
    doc = document()
    ob = doc.addObject("Part::Cut", "Cut")
    ob.Base, ob.Tool = base, tool
    hide(base, tool)
    ob.Label = free(label, ob)
    look_like(ob, base)
    return ob


def hide(*objects):
    for ob in objects:
        ob.Visibility = False


def look_like(ob, other):
    if gui() and hasattr(other.ViewObject, "ShapeColor"):
        ob.ViewObject.ShapeColor = other.ViewObject.ShapeColor
        ob.ViewObject.Transparency = other.ViewObject.Transparency


def follow(ob, new):
    """The result takes the name of what it was made from: "it" stays "Box"."""
    label = ob.Label
    ob.Label = free(f"{label} before", ob)
    new.Label = label
    hide(ob)
    look_like(new, ob)
    document().recompute()
    if new.Shape.isNull() or not new.isValid() or not new.Shape.Solids and ob.Shape.Solids:
        raise ValueError("FreeCAD could not calculate it")
    return new


def _mirrors(ob):
    below = parts(ob) if ob.TypeId != "PartDesign::Body" else []
    return ([ob] if ob.TypeId == "Part::Mirroring" else []) + [x for p in below for x in _mirrors(p)]


def shift(ob, by):
    for leaf in leaves(ob):
        leaf.Placement = App.Placement(V(*by), App.Rotation()).multiply(leaf.Placement)
    for mirror in _mirrors(ob):  # its mirror goes with it, or it would run the other way
        mirror.Base = mirror.Base + V(*by)


def turn(ob, axis, degrees, about=None):
    _spin(ob, App.Rotation(V(*axis), degrees), about)


def _spin(ob, r, about=None):
    about = about or box([ob]).Center
    for leaf in leaves(ob):
        leaf.Placement = App.Placement(about - r.multVec(about), r).multiply(leaf.Placement)
    for mirror in _mirrors(ob):
        mirror.Base, mirror.Normal = about + r.multVec(mirror.Base - about), r.multVec(mirror.Normal)


def paint(ob, colour=None, clear=None):
    if gui():
        if colour:
            ob.ViewObject.ShapeColor = tuple(float(c) for c in colour)
        if clear is not None:
            ob.ViewObject.Transparency = int(clear)


_SIDE = {"left": (-1, 0, 0), "right": (1, 0, 0), "front": (0, -1, 0), "back": (0, 1, 0), "top": (0, 0, 1), "under": (0, 0, -1)}


def put(ob, op, others):
    """Where it stands: a place, or a side of something else."""
    document().recompute()
    b = box([ob])
    if op.get("at"):
        x, y, z = (float(v) for v in op["at"])
        z = float(z)
        shift(ob, (x - b.Center.x, y - b.Center.y, z - b.ZMin))
        return
    if op.get("beside"):
        near, side = box([named(op["beside"])]), op.get("side") or "right"
    elif others:
        near, side = box(others), "right"
    else:
        return
    d = _SIDE[side]
    gap = float(op.get("gap") if op.get("gap") is not None else 0 if side in ("top", "under") else 10)
    c, n = b.Center, near.Center
    to = [n.x, n.y, near.ZMin + b.ZLength / 2]
    for i, (half, mine) in enumerate(((near.XLength, b.XLength), (near.YLength, b.YLength), (near.ZLength, b.ZLength))):
        if d[i]:
            to[i] = (n.x, n.y, n.z)[i] + d[i] * (half / 2 + mine / 2 + gap)
    off = op.get("off") or (0, 0, 0)
    shift(ob, (to[0] - c.x + off[0], to[1] - c.y + off[1], to[2] - c.z + off[2]))


def do_add(op, new):
    kind, count = op["kind"], max(1, min(int(op.get("count") or 1), MOST))
    for i in range(count):
        others = things() if App.ActiveDocument else []
        ob = shape(kind, op["size"], op)
        ob.Label = free(op.get("name") or ob.Label.rstrip("0123456789 "), ob)
        put(ob, op if not i else {"beside": new[-1].Label, "side": "right"}, others)
        paint(ob, op.get("colour"))
        new.append(ob)


# "In the middle", "in the corners", "10 from the left": kept with the hole,
# so that it is still there after "make it 80 wide".
_KEPT = "ApolloPlace"
_REST = "ApolloAway"  # the same for what was cut off one side
_WORDS = "ApolloWords"  # and for letters


def _keep(tool, name, what, ob):
    """`what` says where the tool belongs; "turn": how the part lay when it was made."""
    if not hasattr(tool, name):
        tool.addProperty("App::PropertyString", name, "Apollo", "Where this belongs")
    setattr(tool, name, json.dumps({**what, "turn": list(root(ob).Placement.Rotation.Q)}))


def _told_of(leaf):
    name = next((n for n in (_KEPT, _REST, _WORDS) if hasattr(leaf, n)), None)
    return json.loads(getattr(leaf, name)) if name else {}


def _same(a, b):
    return a.isSame(b, 1e-6) or (a * b.inverted()).Angle < 1e-6


def _turned_since(ob):
    """How it was turned since its holes and cuts were made. None: not at all."""
    first = root(ob)
    now = first.Placement.Rotation
    were = [App.Rotation(*k["turn"]) for leaf in leaves(ob) if (k := _told_of(leaf)).get("turn")]
    if not were:
        were = [App.Rotation()] if first.TypeId in _SIZES else [now]
    if any(not _same(w, were[0]) for w in were):
        raise ValueError("it was turned between two of its steps, so its size can't be changed any more")
    since = now * were[0].inverted()
    return None if _same(since, App.Rotation()) else since


def _axis_of(r, axis):
    """Which axis `axis` is after `r`, when it is turned by quarters."""
    v = r.multVec(V(*(float(i == axis) for i in range(3))))
    return next((i for i, x in enumerate((v.x, v.y, v.z)) if abs(x) > 1 - 1e-6), None)


def _as_made(ob, since, work):
    """Turned back to how it was made, worked on, its holes and cuts put
    where they belong, and turned again: a laid down box gets longer too."""
    before = box([ob])
    if since is not None:
        _spin(ob, since.inverted())
    work()
    refresh(ob)
    if since is not None:
        _spin(ob, since)
        document().recompute()
        now = box([ob])
        shift(ob, (before.Center.x - now.Center.x, before.Center.y - now.Center.y, before.ZMin - now.ZMin))
        document().recompute()


def _spots(op):
    m = op.get("margin")
    if op.get("where") == "corners":
        return [{"x": [sx, m], "y": [sy, m]} for sx in (0, 1) for sy in (0, 1)]
    n = max(1, min(int(op.get("count") or 1), 60))
    if n == 1:
        return [{"x": op.get("x") or [0.5, 0], "y": op.get("y") or [0.5, 0]}]
    if op.get("where") == "circle":
        return [{"ring": [i / n, m]} for i in range(n)]
    way = "y" if op.get("along") == "y" else "x"
    return [{way: [(i + 0.5) / n, 0], "y" if way == "x" else "x": [0.5, 0]} for i in range(n)]


def _spot(spot, low, high, r):
    """One of the two coordinates of a hole, between two sides."""
    part, margin = spot
    if part in (0, 1):
        margin = max(2 * r, min((high - low) / 8, 10)) if margin is None else margin
        return low + margin if part == 0 else high - margin
    return low + part * (high - low) + (margin or 0)


_SINK, _SINKS = "ApolloSink", "ApolloIsSink"  # the drill's cone for a screw's head, and the mark on that cone


def _sink_size(tool):
    """90 degrees, twice as wide as the hole: what a flat screw head needs."""
    cone, r = getattr(tool, _SINK, None), float(tool.Radius)
    if cone is not None:
        cone.Radius1, cone.Radius2, cone.Height = 2 * r + 0.5, r, r + 0.5  # it begins half a millimeter outside


def _sink_at(tool, face, surface, axis):
    cone = getattr(tool, _SINK, None)
    if cone is not None:
        out = V(axis) * (-1 if face in ("under", "front", "left") else 1)
        cone.Placement = App.Placement(surface + out * 0.5, App.Rotation(V(0, 0, 1), out * -1))
        _sink_size(tool)


def _aim(tool, ob, kept):
    """The drill on its place: `ob` is what it goes through."""
    b, r, face, spot = box([ob]), float(tool.Radius), kept["face"], kept["spot"]
    lows = {"top": (b.XMin, b.XMax, b.YMin, b.YMax), "front": (b.XMin, b.XMax, b.ZMin, b.ZMax), "right": (b.YMin, b.YMax, b.ZMin, b.ZMax)}[kept["plane"]]
    if "ring" in spot:
        part, m = spot["ring"]
        far = min(lows[1] - lows[0], lows[3] - lows[2]) / 2
        far -= max(2 * r, far / 4) if m is None else m
        u = (lows[0] + lows[1]) / 2 + far * math.cos(2 * math.pi * part)
        v = (lows[2] + lows[3]) / 2 + far * math.sin(2 * math.pi * part)
    else:
        u, v = _spot(spot["x"], lows[0], lows[1], r), _spot(spot["y"], lows[2], lows[3], r)
    start, end, axis = {"top": (b.ZMin, b.ZMax, V(0, 0, 1)), "front": (b.YMin, b.YMax, V(0, 1, 0)), "right": (b.XMin, b.XMax, V(1, 0, 0))}[kept["plane"]]
    deep = kept.get("deep")
    over = max((end - start) * 0.05, 1)
    # From the side that is named; through all of it without a depth.
    first = face in ("under", "front", "left")
    tool.Height = (end - start) + 2 * over if not deep else deep + over
    begin = start - over if not deep or first else end - deep
    at = {"top": V(u, v, begin), "front": V(u, begin, v), "right": V(begin, u, v)}[kept["plane"]]
    tool.Placement = App.Placement(at, App.Rotation(V(0, 0, 1), axis))
    side = start if first else end
    _sink_at(tool, face, {"top": V(u, v, side), "front": V(u, side, v), "right": V(side, u, v)}[kept["plane"]], axis)


def do_sink(op, new):
    """Its holes get a cone at their mouth, so that the screws sit flush."""
    doc = document()
    for ob in several(op["who"]):
        tools = [t for t in _holes(ob) if getattr(t, _SINK, None) is None]
        if not tools:
            raise ValueError("its holes are countersunk already" if _holes(ob) else f"I made no holes in “{ob.Label}”")
        b = box([ob])
        for tool in tools:
            thick = {"top": b.ZLength, "front": b.YLength, "right": b.XLength}[_told_of(tool)["plane"]]
            if float(tool.Radius) > 0.8 * thick:
                raise ValueError(f"it is too thin there: a screw head for that hole needs {float(tool.Radius) / 0.8:.1f} mm")

        def work(tools=tools, ob=ob):
            for cut in [c for c in [ob, *_below(ob)] if c.TypeId == "Part::Cut"]:
                mine = [t for t in leaves(cut.Tool) if t in tools]
                if not mine:
                    continue
                cones = []
                for tool in mine:
                    cone = doc.addObject("Part::Cone", "Sink")
                    cone.Label = free("Sink", cone)
                    cone.addProperty("App::PropertyString", _SINKS, "Apollo", "For the head of a screw")
                    tool.addProperty("App::PropertyLink", _SINK, "Apollo", "For the head of a screw")
                    setattr(tool, _SINK, cone)
                    _aim(tool, cut.Base, _told_of(tool))
                    cones.append(cone)
                if cut.Tool.TypeId == "Part::MultiFuse":
                    cut.Tool.Shapes = [*cut.Tool.Shapes, *cones]
                else:
                    both = doc.addObject("Part::MultiFuse", "Holes")
                    both.Label = free("Holes", both)
                    both.Shapes = [cut.Tool, *cones]
                    hide(both)
                    cut.Tool = both
                hide(*cones)
            doc.recompute()

        before, since = ob.Shape.Volume, _turned_since(ob)
        _as_made(ob, since, work)
        if not ob.isValid() or not ob.Shape.Solids or ob.Shape.Volume > before - 1e-6:
            raise ValueError("FreeCAD could not make that")


def _below(ob):
    return [x for p in parts(ob) for x in (p, *_below(p))]


def do_hole(op, new):
    doc = document()
    face = op.get("face") or "top"
    plane = {"top": "top", "under": "top", "front": "front", "back": "front", "left": "right", "right": "right"}[face]
    for ob in several(op["who"]):
        before, tools = ob.Shape.Volume, []
        if op.get("next"):
            made = _holes(ob)
            if not made:
                raise ValueError(f"I made no hole in “{ob.Label}” yet")
            last, wide = max(made, key=lambda t: int(t.ID)), op.get("wide")
            told_, b = _told_of(last), box([ob])
            face, plane, wide = told_["face"], told_["plane"], float(wide) if wide else 2 * float(last.Radius)
            if "ring" in told_["spot"]:
                raise ValueError("it is one of a ring. Say where the new one goes, like “10 mm from the left edge”")
            low, high = (b.XMin, b.XMax) if plane != "right" else (b.YMin, b.YMax)
            at = _spot(told_["spot"]["x"], low, high, float(last.Radius)) - (low + high) / 2
            step, room = wide / 2 + float(last.Radius) + max(3.0, wide / 2), (high - low) / 2 - wide / 2
            at = at + step if at + step <= room else at - step
            if abs(at) > room:
                raise ValueError("there is no room next to it")
            op = {**op, "wide": wide, "deep": told_.get("deep"), "x": [0.5, at], "y": told_["spot"]["y"]}
        if op.get("sink") and op.get("where") == "corners" and not op.get("margin"):
            b = box([ob])
            op = {**op, "margin": max(1.5 * float(op["wide"]), min(b.XLength / 8, b.YLength / 8, 10))}  # the cone is twice as wide
        for spot in _spots(op):
            tool = doc.addObject("Part::Cylinder", "Hole")
            tool.Radius = float(op["wide"]) / 2
            tool.Label = free("Hole", tool)
            kept = {"face": face, "plane": plane, "spot": spot, "deep": op.get("deep")}
            _keep(tool, _KEPT, kept, ob)
            _aim(tool, ob, kept)
            tools.append(tool)
        doc.recompute()
        tool = tools[0]
        if len(tools) > 1:
            tool = doc.addObject("Part::MultiFuse", "Holes")
            tool.Label = free("Holes", tool)
            tool.Shapes = tools
        hide(*tools)
        done = doc.addObject("Part::Cut", "Cut")
        done.Base, done.Tool = ob, tool
        hide(tool)
        follow(ob, done)
        if done.Shape.Volume > before - 1e-6:
            raise ValueError("the hole misses it")
        if op.get("sink"):
            do_sink({"who": [done.Label]}, [])
        new.append(done)


def _holes(ob):
    return [leaf for leaf in leaves(ob) if hasattr(leaf, _KEPT)]


def _solid(step):
    """One solid of a plan, as FreeCAD's own object."""
    ob = shape(step["kind"], step["size"], step)
    b = box([ob])
    x, y, z = (float(v) for v in step["at"])
    shift(ob, (x - b.Center.x, y - b.Center.y, z - b.ZMin))
    if step.get("flip"):
        turn(ob, (1, 0, 0), 180, V(x, y, z))
    if step.get("turn"):
        turn(ob, step["turn"]["axis"], float(step["turn"]["by"]), V(x, y, z))
    return ob


def do_build(op, new):
    """A plan: what is added becomes one, then what is taken away is cut out."""
    doc, others = document(True), things() if App.ActiveDocument else []
    add = [_solid(s) for s in op["steps"] if not s.get("cut")]
    away = [_solid(s) for s in op["steps"] if s.get("cut")]
    if not add:
        raise ValueError("there is nothing to build")
    ob = add[0]
    if len(add) > 1:
        ob = doc.addObject("Part::MultiFuse", "Parts")
        ob.Shapes = add
        ob.Refine = True
        hide(*add)
    if away:
        tool = away[0]
        if len(away) > 1:
            tool = doc.addObject("Part::MultiFuse", "Away")
            tool.Label = free("Away", tool)
            tool.Shapes = away
            hide(*away)
        done = doc.addObject("Part::Cut", "Cut")
        done.Base, done.Tool = ob, tool
        done.Refine = True
        hide(ob, tool)
        ob = done
    doc.recompute()
    if ob.Shape.isNull() or not ob.Shape.Solids or not ob.Shape.isValid():
        raise ValueError("the parts do not fit together")
    if len(ob.Shape.Solids) > int(op.get("solids") or 1):
        raise ValueError(f"it falls apart into {len(ob.Shape.Solids)} pieces")
    ob.Label = free(str(op.get("name") or "Part")[:40], ob)
    if op.get("round"):
        small = [t for t in away if min(box([t]).XLength, box([t]).YLength, box([t]).ZLength) < 12]
        r, edges = float(op["round"]), _away_from(ob, _edges(ob, op.get("edges") or "all"), small)
        for by in (r, r / 2):  # nicer with it, and good without
            try:
                tried = ob.Shape.makeFillet(by, [ob.Shape.Edges[i - 1] for i in edges])
                good = tried.isValid() and 0 < tried.Volume < ob.Shape.Volume * 1.2
            except Exception:
                good = False
            if good:
                done = doc.addObject("Part::Fillet", "Fillet")
                done.Base = ob
                done.Edges = [(i, by, by) for i in edges]
                ob = follow(ob, done)
                break
    put(ob, op, others) if op.get("beside") or others else None
    paint(ob, op.get("colour"))
    new.append(ob)


def do_drill(op, new):
    """Its holes get another size."""
    for ob in several(op["who"]):
        tools = _holes(ob)
        if not tools:
            raise ValueError(f"I made no holes in “{ob.Label}”")
        for tool in tools:
            tool.Radius = float(op["wide"]) / 2 if op.get("wide") else float(tool.Radius) * float(op["times"])
            _sink_size(tool)
        try:
            since = _turned_since(ob)
        except ValueError:  # they stay where they are, only wider
            document().recompute()
        else:
            _as_made(ob, since, lambda: document().recompute())
        if not ob.isValid() or not ob.Shape.Solids:
            raise ValueError("that is too big for it")


def do_fill(op, new):
    """The holes that were drilled last are closed again."""
    doc = document()
    for ob in several(op["who"]):
        top, done = ob, 0
        while top.TypeId == "Part::Cut" and all(hasattr(t, _KEPT) or hasattr(t, _SINKS) for t in leaves(top.Tool)):
            base, tool, label = top.Base, top.Tool, top.Label
            pieces_ = [tool, *parts(tool)]
            doc.removeObject(top.Name)
            for p in pieces_:
                doc.removeObject(p.Name)
            base.Label = free(label, base)
            base.Visibility = True
            top, done = base, done + 1
        if not done:
            raise ValueError("other things were done after the holes: say “undo” instead" if _holes(ob) else f"I made no holes in “{ob.Label}”")
        doc.recompute()
        new.append(top)


def _edges(ob, which):
    b, out = box([ob]), []
    for i, e in enumerate(ob.Shape.Edges, 1):
        if e.Length < 1e-6 or e.Degenerated or len(ob.Shape.ancestorsOfType(e, Part.Face)) < 2 and e.isSeam(ob.Shape.ancestorsOfType(e, Part.Face)[0]):
            continue
        eb = e.BoundBox
        up = eb.ZLength > 0.99 * e.Length
        if which == "all" or which == "vertical" and up or which == "top" and eb.ZMin > b.ZMax - 1e-3 or which == "bottom" and eb.ZMax < b.ZMin + 1e-3:
            out.append(i)
    return out


def _outside(ob, edges):
    """Without the rims of its holes and its letters: "round the edges" means the outside."""
    return _away_from(ob, edges, [leaf for leaf in leaves(ob) if hasattr(leaf, _KEPT) or hasattr(leaf, _WORDS)])


def _away_from(ob, edges, tools):
    if not tools:
        return edges
    out = []
    for i in edges:
        e = ob.Shape.Edges[i - 1]
        middle = e.valueAt((e.FirstParameter + e.LastParameter) / 2)
        if not any(abs(t.Shape.distToShape(Part.Vertex(middle))[0]) < 1e-3 for t in tools):
            out.append(i)
    return out


def do_round(op, new):
    doc, r = document(), float(op["by"])
    for ob in several(op["who"]):
        edges = _outside(ob, _edges(ob, op.get("edges") or "all"))
        if not edges:
            raise ValueError("there are no such edges on it")
        some = [ob.Shape.Edges[i - 1] for i in edges]
        try:
            tried = ob.Shape.makeChamfer(r, some) if op.get("flat") else ob.Shape.makeFillet(r, some)
            good = tried.isValid() and tried.Volume > 0
        except Exception:
            good = False
        if not good:
            raise ValueError(f"{r:g} mm is too much for its edges")
        done = doc.addObject("Part::Chamfer" if op.get("flat") else "Part::Fillet", "Chamfer" if op.get("flat") else "Fillet")
        done.Base = ob
        done.Edges = [(i, r, r) for i in edges]
        new.append(follow(ob, done))


def do_hollow(op, new):
    doc, wall = document(), float(op["wall"])
    for ob in several(op["who"]):
        b, face, side = box([ob]), None, op.get("open") or "top"
        for i, f in enumerate(ob.Shape.Faces, 1):
            fb = f.BoundBox
            if isinstance(f.Surface, Part.Plane) and (fb.ZMin > b.ZMax - 1e-3 if side == "top" else fb.ZMax < b.ZMin + 1e-3) and (face is None or f.Area > ob.Shape.Faces[face - 1].Area):
                face = i
        if face is None:
            raise ValueError("it has no flat side to open")
        if 2 * wall >= min(b.XLength, b.YLength) or wall >= b.ZLength:
            raise ValueError(f"walls of {wall:g} mm do not fit in it")
        done = doc.addObject("Part::Thickness", "Hollow")
        done.Faces = (ob, [f"Face{face}"])
        done.Value = -wall
        done.Join = 2  # sharp corners stay sharp
        new.append(follow(ob, done))


# ------------------------------------------------------------------ changing


def _measure_body(body, axis, value):
    """A body made by hand: the pad or the dimension in a sketch that sets this
    size is looked for by trying, and what does not fit is put back."""
    doc, bad = document(), broken()

    def size():
        b = box([body])
        return (b.XLength, b.YLength, b.ZLength)[axis]

    more, seen = value - size(), {}

    def fits():
        doc.recompute()
        return not (broken() - bad) and body.isValid() and volume(body) > 0 and abs(size() - value) < 1e-3

    pads = [ob for ob in reversed(body.Group) if step_kind(ob)[0] == "pad"]
    for ob in pads:
        was = float(ob.Length)
        if was + more > 0:
            ob.Length = was + more
            if fits():
                return True
            ob.Length = was
    for ob in pads:
        profile = ob.Profile[0] if isinstance(ob.Profile, (tuple, list)) else ob.Profile
        if profile.Name in seen or not profile.TypeId.startswith("Sketcher::"):
            continue
        seen[profile.Name] = True
        for i, c in enumerate(profile.Constraints):
            if c.Type not in ("DistanceX", "DistanceY", "Distance", "Diameter", "Radius") or not c.Driving or i > 60:
                continue
            was = c.Value
            step_ = math.copysign(more / 2 if c.Type == "Radius" else more, more if was >= 0 else -more)
            if (was + step_) * was <= 0:
                continue
            try:
                profile.setDatum(i, App.Units.Quantity(was + step_, "deg" if c.Type == "Angle" else "mm"))
                if fits():
                    return True
            except Exception:  # noqa: S110  the sketch does not take it: the next one
                pass
            profile.setDatum(i, App.Units.Quantity(was, "mm"))
    doc.recompute()
    return False


def _measure(ob, axis, value):
    """Its size along one axis: in the first shape, where the user sees it."""
    first = root(ob)
    # What was cut off or stands out is not in the first shape.
    at = ob
    while at.TypeId != "PartDesign::Body" and (below := parts(at)):
        for tool in below[1:]:
            k = _told_of(tool)
            if hasattr(tool, _REST) and k["axis"] == axis:
                value = value / (1 - k["part"]) if k.get("part") else value + k["far"]
            elif hasattr(tool, _WORDS) and k["raise"] and axis == (2 if k["face"] == "top" else 1):
                value -= k["deep"]
        at = below[0]
    if first.TypeId == "PartDesign::Body":
        return _measure_body(first, axis, value)
    names, own = _SIZES.get(first.TypeId), _axis_of(first.Placement.Rotation.inverted(), axis)
    if names is None or own is None:
        return False
    name = names[own]
    half = name.startswith("2")
    before = box([first])
    setattr(first, name.lstrip("2"), value / 2 if half else value)
    first.recompute()
    now = box([first])
    # It grows from its middle, and stands where it stood.
    shift(first, (before.Center.x - now.Center.x, before.Center.y - now.Center.y, before.ZMin - now.ZMin))
    return True


def refresh(ob):
    """The holes go where they belong on the new size, the first one first."""
    for below in parts(ob):
        refresh(below)
    if ob.TypeId == "Part::Cut":
        for tool in leaves(ob.Tool):
            if hasattr(tool, _KEPT):
                _aim(tool, ob.Base, _told_of(tool))
            elif hasattr(tool, _REST):
                _aim_rest(tool, ob.Base, _told_of(tool))
            elif hasattr(tool, _WORDS):
                _aim_words(tool, ob.Base, _told_of(tool))
    elif ob.TypeId == "Part::MultiFuse":
        for tool in ob.Shapes[1:]:
            if hasattr(tool, _WORDS):
                _aim_words(tool, ob.Shapes[0], _told_of(tool))
    elif ob.TypeId == "Part::Mirroring":
        ob.Base = box([ob.Source]).Center
    # Only this one: the whole drawing at each step took seconds with letters in it.
    for one in [*parts(ob)[1:], ob]:
        one.recompute()


def _resize(ob, want, now):
    first, since = root(ob), _turned_since(ob)

    def work():
        for axis, w in enumerate(want):
            if w is None or abs(w - now[axis]) <= 1e-6:
                continue
            own = axis if since is None else _axis_of(since.inverted(), axis)
            if own is not None and _measure(ob, own, w):
                continue
            if first.TypeId == "PartDesign::Body":
                raise ValueError("no pad and no dimension in its sketches sets that size alone. Open the sketch and change it there")
            slanted = first.TypeId in _SIZES and (own is None or _axis_of(first.Placement.Rotation, 0) is None or _axis_of(first.Placement.Rotation, 1) is None)
            raise ValueError("its size can't be changed while it is turned" if slanted else "its size can't be changed: it was not made from one simple shape")

    _as_made(ob, since, work)
    document().recompute()
    if not ob.isValid():
        raise ValueError("FreeCAD could not calculate it with that size")


def do_set(op, new):
    objects = several(op["who"])
    if op.get("name") and len(objects) == 1:
        objects[0].Label = free(str(op["name"])[:60], objects[0])
    if op.get("colour") or op.get("clear") is not None:
        for ob in objects:
            paint(ob, op.get("colour"), op.get("clear"))
    for ob in objects:
        b = box([ob])
        now = [b.XLength, b.YLength, b.ZLength]
        want = list(op.get("size") or (None, None, None))
        if op.get("grow"):
            want = [n + g if g else w for n, g, w in zip(now, op["grow"], want)]
        if op.get("times"):
            t = op["times"] if isinstance(op["times"], list) else [op["times"]] * 3
            want = [n * f if f != 1 else w for n, f, w in zip(now, t, want)]
        if any(w is not None and not 0 < w <= 100_000 for w in want):
            raise ValueError("that size is not possible")
        if any(w is not None and abs(w - n) > 1e-6 for w, n in zip(want, now)):
            _resize(ob, want, now)
    if op.get("move"):
        for ob in objects:
            shift(ob, op["move"])
    if op.get("turn"):
        for ob in objects:
            turn(ob, op["turn"]["axis"], float(op["turn"]["by"]))
    if op.get("floor"):
        for ob in objects:
            shift(ob, (0, 0, -box([ob]).ZMin))
    if op.get("beside") or op.get("at"):
        for ob in objects:
            put(ob, op, [])
    document().recompute()


def do_delete(op, new):
    doc = document()

    def drop(ob):
        below = parts(ob) if ob.TypeId != "PartDesign::Body" else []
        if ob.TypeId == "PartDesign::Body":
            ob.removeObjectsFromDocument()
        name = ob.Name
        doc.removeObject(name)
        for p in below:
            if not p.InList:
                drop(p)

    for ob in several(op["who"]):
        drop(ob)


def do_copy(op, new):
    doc, count = document(), max(1, min(int(op.get("count") or 1), 60))
    for ob in several(op["who"]):
        b, d = box([ob]), _SIDE[op.get("side") or "right"]
        size = (b.XLength, b.YLength, b.ZLength)
        step = float(op["step"]) if op.get("step") else None
        for i in range(1, count + 1):
            made = doc.copyObject(ob, True)
            made = made if hasattr(made, "Label") else made[-1]
            made.Label = free(ob.Label.rstrip("0123456789 ") or ob.Label, made)
            for leaf in leaves(made):
                hide(leaf) if leaf is not made else None
            by = [i * x * ((step if step else size[k] + float(op.get("gap") if op.get("gap") is not None else 10))) for k, x in enumerate(d)]
            shift(made, by)
            made.Visibility = True
            look_like(made, ob)
            new.append(made)


def do_join(op, new):
    objects = several(op["who"])
    if len(objects) < 2:
        raise ValueError("that needs two parts")
    ob = document().addObject("Part::MultiFuse" if not op.get("common") else "Part::MultiCommon", "Joined")
    ob.Shapes = objects
    label = objects[0].Label
    hide(*objects)
    ob.Label = free("Joined" if not op.get("common") else "Overlap", ob)
    look_like(ob, objects[0])
    document().recompute()
    if ob.Shape.isNull() or not ob.Shape.Solids:
        raise ValueError(f"“{label}” and the other do not touch")
    new.append(ob)


def do_cut(op, new):
    base, tools = named(op["who"][0]), several(op["with"])
    for tool in tools:
        before = base.Shape.Volume
        done = document().addObject("Part::Cut", "Cut")
        done.Base, done.Tool = base, tool
        hide(tool)
        follow(base, done)
        if done.Shape.Volume > before - 1e-6:
            raise ValueError(f"“{tool.Label}” does not touch it")
        base = done
    new.append(base)


def _block(low, high, label):
    tool = document().addObject("Part::Box", label)
    tool.Length, tool.Width, tool.Height = (h - w for w, h in zip(low, high))
    tool.Placement = App.Placement(V(*low), App.Rotation())
    return tool


def _aim_rest(tool, ob, rest):
    """The block that takes a side of `ob` away."""
    b, axis = box([ob]), rest["axis"]
    low, high = [b.XMin, b.YMin, b.ZMin], [b.XMax, b.YMax, b.ZMax]
    size = high[axis] - low[axis]
    far = size * rest["part"] if rest.get("part") else rest["far"]
    if far >= size:
        raise ValueError("that is smaller than what was cut off it")
    side = (low[axis], high[axis])
    low, high = [v - 1 for v in low], [v + 1 for v in high]
    if rest["high"]:
        low[axis] = side[1] - far
    else:
        high[axis] = side[0] + far
    tool.Length, tool.Width, tool.Height = (h - w for w, h in zip(low, high))
    tool.Placement = App.Placement(V(*low), App.Rotation())


def _without(ob, side, **far):
    """`ob` without what lies on `side`: `far` mm of it, or a `part`."""
    tool = document().addObject("Part::Box", "Away")
    axis = next(i for i, d in enumerate(_SIDE[side]) if d)
    rest = {"axis": axis, "high": _SIDE[side][axis] > 0, **far}
    _keep(tool, _REST, rest, ob)
    _aim_rest(tool, ob, rest)
    done = document().addObject("Part::Cut", "Cut")
    done.Base, done.Tool = ob, tool
    hide(tool)
    return follow(ob, done)


def _twin(ob):
    made = document().copyObject(ob, True)
    made = made if hasattr(made, "Label") else made[-1]
    for leaf in leaves(made):
        hide(leaf) if leaf is not made else None
    made.Label = free(ob.Label.rstrip("0123456789 ") or ob.Label, made)
    look_like(made, ob)
    document().recompute()
    return made


def do_slice(op, new):
    """In two halves, or a piece off one side."""
    for ob in several(op["who"]):
        b = box([ob])
        size = {"left": b.XLength, "right": b.XLength, "front": b.YLength, "back": b.YLength, "top": b.ZLength, "under": b.ZLength}
        if op.get("by"):
            if not 0 < float(op["by"]) < size[op["side"]]:
                raise ValueError(f"it is only {size[op['side']]:g} mm there")
            new.append(_without(ob, op["side"], far=float(op["by"])))
            continue
        side = op.get("side") or ("right" if b.XLength >= b.YLength else "back")
        other = {"right": "left", "back": "front", "top": "under", "left": "right", "front": "back", "under": "top"}[side]
        twin = _twin(ob)
        new += [_without(ob, side, part=0.5), _without(twin, other, part=0.5)]


def do_mirror(op, new):
    normal = {"x": V(1, 0, 0), "y": V(0, 1, 0), "z": V(0, 0, 1)}[op.get("axis") or "x"]
    for ob in several(op["who"]):
        of = _twin(ob) if op.get("copy") else ob
        done = document().addObject("Part::Mirroring", "Mirrored")
        done.Source, done.Normal, done.Base = of, normal, box([of]).Center
        new.append(follow(of, done))
        if op.get("copy"):
            b = box([ob])
            shift(done, (b.XLength + 10, 0, 0))
            document().recompute()


def do_lay(op, new):
    """Flat: on its biggest side. Up: on its smallest."""
    for ob in several(op["who"]):
        b = box([ob])
        sizes = (b.XLength, b.YLength, b.ZLength)
        want = sizes.index(min(sizes)) if op["how"] == "flat" else sizes.index(max(sizes))
        if abs(sizes[want] - b.ZLength) > 1e-6:
            turn(ob, (0, 1, 0) if want == 0 else (1, 0, 0), 90)
        document().recompute()
        shift(ob, (0, 0, -box([ob]).ZMin))


def do_lid(op, new):
    """A lid for a hollow box: a plate, and a rim that goes into it."""
    doc = document()
    for ob in several(op["who"]):
        steps_ = [ob, *parts(ob)]
        for one in steps_:
            steps_ += [x for x in parts(one) if x not in steps_]
        shell, first = next((x for x in steps_ if x.TypeId == "Part::Thickness"), None), root(ob)
        if shell is None:
            raise ValueError("it is not hollow yet. Say “hollow it out” first")
        if first.TypeId != "Part::Box" or not _same(first.Placement.Rotation, App.Rotation()) or _mirrors(ob):
            raise ValueError("I can only make a lid for a box with straight sides that stands as it was made")
        b, wall, gap = box([ob]), abs(float(shell.Value)), float(op.get("gap") or 0.2)
        rim = max(2.0, wall)
        plate = _block((0, 0, 0), (b.XLength, b.YLength, max(wall, 1.2)), "Plate")
        inner = _block((wall + gap, wall + gap, plate.Height.Value), (b.XLength - wall - gap, b.YLength - wall - gap, plate.Height.Value + rim + 1), "Rim")
        lid = doc.addObject("Part::MultiFuse", "Lid")
        lid.Shapes = [plate, inner]
        hide(plate, inner)
        lid.Label = free("Lid", lid)
        doc.recompute()
        n = box([lid])
        shift(lid, (b.XMax + 10 - n.XMin, b.YMin - n.YMin, b.ZMin - n.ZMin))
        look_like(lid, ob)
        doc.recompute()
        new.append(lid)


def _font():
    import os

    folder = os.path.join(os.environ.get("WINDIR") or "C:\\Windows", "Fonts")
    for name in ("arialbd.ttf", "arial.ttf", "segoeuib.ttf", "verdana.ttf"):
        if os.path.exists(os.path.join(folder, name)):
            return folder.replace("\\", "/") + "/", name
    raise ValueError("I found no letters to write with")


def _aim_words(tool, ob, rest):
    b, top = box([ob]), rest["face"] == "top"
    c, into = b.Center, 0 if rest["raise"] else rest["deep"]
    if rest["wide"] > b.XLength or rest["high"] > (b.YLength if top else b.ZLength):
        raise ValueError("the words are bigger than that side")
    tool.Placement = App.Placement(V(c.x, c.y, b.ZMax - into) if top else V(c.x, b.YMin + into, c.z), App.Rotation() if top else App.Rotation(V(1, 0, 0), 90))


def do_words(op, new):
    """Letters cut into a flat side, or standing out of it."""
    doc, text, side, out = document(), str(op["text"])[:60], op.get("face") or "top", bool(op.get("raise"))
    deep = float(op.get("deep") or 1.0)
    for ob in several(op["who"]):
        b = box([ob])
        wide, high = (b.XLength, b.YLength) if side == "top" else (b.XLength, b.ZLength)
        flat = [f for f in ob.Shape.Faces if isinstance(f.Surface, Part.Plane) and (f.BoundBox.ZMin > b.ZMax - 1e-3 if side == "top" else f.BoundBox.YMax < b.YMin + 1e-3)]
        if not flat:
            raise ValueError(f"its {side} is not flat, and I can only write on a flat side")
        letters = [Part.makeFace(w, "Part::FaceMakerBullseye") for w in Part.makeWireString(text, *_font(), 10.0, 0) if w]
        if not letters:
            raise ValueError("I can't write that")
        flat_text = Part.makeCompound(letters)
        t = flat_text.BoundBox
        by = float(op["size"]) / 10.0 if op.get("size") else min(wide * 0.8 / t.XLength, high * 0.6 / t.YLength)
        flat_text.translate(-t.Center)
        flat_text.scale(by)
        solid = flat_text.extrude(V(0, 0, deep))
        tool = doc.addObject("Part::Feature", "Words")
        tool.Shape = solid
        rest = {"face": side, "raise": out, "deep": deep, "wide": t.XLength * by, "high": t.YLength * by}
        _keep(tool, _WORDS, rest, ob)
        _aim_words(tool, ob, rest)
        before, want = ob.Shape.Volume, solid.Volume
        done = doc.addObject("Part::MultiFuse" if out else "Part::Cut", "Written")
        if out:
            done.Shapes = [ob, tool]
        else:
            done.Base, done.Tool = ob, tool
        hide(tool)
        done = follow(ob, done)
        if abs(abs(done.Shape.Volume - before) - want) > 0.1 * want:
            raise ValueError("the words do not fit on the flat part of that side. Say a smaller size, like “4 mm high”")
        new.append(done)


def do_show(op, new):
    for ob in several(op["who"]):
        ob.Visibility = not op.get("hide")


def do_select(op, new):
    if gui():
        gui().Selection.clearSelection()
        for ob in several(op["who"]):
            gui().Selection.addSelection(ob)


_VIEWS = {"front": "viewFront", "back": "viewRear", "right": "viewRight", "left": "viewLeft", "top": "viewTop", "bottom": "viewBottom", "corner": "viewIsometric"}


def do_view(op, new):
    if not gui() or gui().ActiveDocument is None:
        return
    see = gui().ActiveDocument.ActiveView
    if op.get("to"):
        getattr(see, _VIEWS[op["to"]])()
    if op.get("zoom"):
        (see.zoomIn if op["zoom"] == "in" else see.zoomOut)()
    elif op.get("who"):
        do_select(op, new)
        gui().SendMsgToActiveView("ViewSelection")
    else:
        see.fitAll()


def do_new(op, new):
    App.newDocument(str(op.get("name") or "Unnamed"))
    if gui():
        gui().ActiveDocument.ActiveView.viewIsometric()


def _fresh(path):
    if os.path.exists(path):
        raise ValueError("a file with that name is there already")
    return path


def do_save(op, new):
    doc = document()
    if op.get("path"):
        doc.saveAs(_fresh(op["path"]))
    elif doc.FileName:
        doc.save()
    else:
        raise ValueError("it has no name yet")


def do_export(op, new):
    objects, path = several(op["who"]), _fresh(op["path"])
    if op["kind"] == "step":
        import Import

        Import.export(objects, path)
    else:
        import Mesh
        import MeshPart

        whole = Mesh.Mesh()
        for ob in objects:
            whole.addMesh(MeshPart.meshFromShape(Shape=ob.Shape, LinearDeflection=0.05, AngularDeflection=0.2))
        whole.write(path)


def do_picture(op, new):
    gui().ActiveDocument.ActiveView.saveImage(op["path"], 1000, 700, "White")


# ------------------------------------------------------ sketches, pads, pockets

_STEPS = {  # what a step is called, and where its number is
    "Sketcher::SketchObject": ("sketch", None),
    "PartDesign::Pad": ("pad", "Length"),
    "PartDesign::Pocket": ("pocket", "Length"),
    "PartDesign::Fillet": ("fillet", "Radius"),
    "PartDesign::Chamfer": ("chamfer", "Size"),
    "PartDesign::Hole": ("hole", "Diameter"),
    "PartDesign::Thickness": ("shell", "Value"),
    "PartDesign::Revolution": ("revolution", "Angle"),
    "PartDesign::Groove": ("groove", "Angle"),
    "PartDesign::LinearPattern": ("pattern", None),
    "PartDesign::PolarPattern": ("pattern", None),
    "PartDesign::Mirrored": ("mirror", None),
}


def step_kind(ob):
    if ob.TypeId == "Part::Extrusion" and ob.Base is not None and ob.Base.TypeId.startswith("Sketcher::"):
        return "pad", "LengthFwd"
    return _STEPS.get(ob.TypeId, (None, None))


def step(label):
    found = next((ob for ob in document().Objects if ob.Label == str(label) and step_kind(ob)[0]), None)
    if found is None:
        raise ValueError(f"there is no “{label}”")
    return found


def body_of(ob):
    return next((b for b in ob.InList if b.TypeId == "PartDesign::Body"), None)


def used_by(sketch):
    return [ob for ob in sketch.InList if step_kind(ob)[0] not in (None, "sketch")]


def loose(sketch):
    """The ends that hang free: where the outline is not closed."""
    return [[round(v, 2) for v in p[:2]] for p in getattr(sketch, "OpenVertices", None) or []]


def wrong(ob):
    """Why FreeCAD shows it in red, or why nothing can be made of it."""
    if ob.TypeId.startswith("Sketcher::"):
        for name, why in (("ConflictingConstraints", "conflict"), ("RedundantConstraints", "double"), ("MalformedConstraints", "broken")):
            if n := list(getattr(ob, name, None) or []):
                return {"why": why, "which": n[:6]}
        if ob.GeometryCount and (ends := loose(ob)):
            return {"why": "open", "which": ends[:6], "count": len(ends)}
    if not ob.isValid():
        return {"why": "error", "text": " ".join(ob.getStatusString().split())[:160]}
    if step_kind(ob)[0] in ("pad", "pocket") and ob.Shape.isNull():
        return {"why": "nothing"}
    return None


def editing():
    if not gui() or gui().ActiveDocument is None:
        return None
    vp = gui().ActiveDocument.getInEdit()
    return getattr(vp, "Object", None)


def steps():
    """The sketches and what was made of them, in the order they were made."""
    chosen = [s.Object.Name for s in gui().Selection.getSelectionEx()] if gui() else []
    now, out = editing(), []
    for ob in document().Objects:
        kind, prop = step_kind(ob)
        if kind is None:
            continue
        body = body_of(ob)
        row = {"name": ob.Label, "kind": kind, "in": body.Label if body else "", "selected": ob.Name in chosen, "edited": now is not None and now.Name == ob.Name}
        if prop:
            row["value"] = round(abs(float(getattr(ob, prop))), 4)
        if kind == "sketch":
            row["used"], row["empty"], row["free"] = [u.Label for u in used_by(ob)], not ob.GeometryCount, int(getattr(ob, "DoF", 0))
        if bad := wrong(ob):
            row["wrong"] = bad
        out.append(row)
    return out[-MOST:]


def volume(ob):
    return 0.0 if ob is None or ob.Shape.isNull() else ob.Shape.Volume


def ready_to_use(sketch):
    if not sketch.GeometryCount:
        raise ValueError(f"“{sketch.Label}” is empty: there is nothing drawn in it")
    if ends := loose(sketch):
        raise ValueError(f"the outline of “{sketch.Label}” is not closed: {len(ends)} ends are loose, the first at {ends[0][0]:g}, {ends[0][1]:g}")
    if sketch.Shape.isNull() or not sketch.Shape.Wires:
        raise ValueError(f"“{sketch.Label}” has no closed outline")


def leave():
    """Out of the sketch that is open for drawing, as with its Close button."""
    if editing() is not None:
        gui().ActiveDocument.resetEdit()


def do_pad(op, new):
    doc, sketch, by = document(), step(op["step"]), float(op["by"])
    if not 0 < by <= 100_000:
        raise ValueError("that size is not possible")
    leave()
    ready_to_use(sketch)
    body = body_of(sketch)
    if body is None:
        ob = doc.addObject("Part::Extrusion", "Pad")
        ob.Base, ob.DirMode, ob.LengthFwd, ob.Solid = sketch, "Normal", by, True
        ob.Symmetric = bool(op.get("both"))
        before = 0.0
    else:
        before = volume(body)
        ob = body.newObject("PartDesign::Pad", "Pad")
        ob.Profile, ob.Length = sketch, by
        if op.get("both"):  # to both sides of the sketch
            if hasattr(ob, "SideType"):
                ob.SideType = "Symmetric"
            else:
                ob.Midplane = True
    hide(sketch)
    doc.recompute()
    if not ob.isValid() or volume(body or ob) <= before + 1e-6:
        raise ValueError("FreeCAD could not make anything of that sketch")
    new.append(ob)


def do_pocket(op, new):
    doc, sketch = document(), step(op["step"])
    by = float(op["by"]) if op.get("by") else 0.0  # 0: all the way through
    leave()
    ready_to_use(sketch)
    body = body_of(sketch)
    if body is None:
        held = [s[0] if isinstance(s, tuple) else s for s in getattr(sketch, "AttachmentSupport", None) or []]
        base = next((ob for ob in things() if any(h is ob or h in tree(ob) for h in held)), None)
        if base is None:
            raise ValueError(f"“{sketch.Label}” lies on no part, so there is nothing to cut into")
        before, deep = volume(base), by or 2 * box([base]).DiagonalLength
        tool = doc.addObject("Part::Extrusion", "Pocket")
        tool.Base, tool.DirMode, tool.LengthFwd, tool.Solid, tool.Reversed = sketch, "Normal", deep, True, True
        hide(sketch)
        doc.recompute()
        done = doc.addObject("Part::Cut", "Cut")
        done.Base, done.Tool = base, tool
        hide(tool)
        follow(base, done)
        if volume(done) > before - 1e-6:
            raise ValueError("the sketch does not touch the part there")
        new.append(tool)
        return
    before = volume(body)
    if before <= 0:
        raise ValueError(f"“{body.Label}” has nothing to cut into yet: pad a sketch first")
    ob = body.newObject("PartDesign::Pocket", "Pocket")
    ob.Profile = sketch
    if by:
        ob.Length = by
    else:
        ob.Type = "ThroughAll"
    hide(sketch)
    # It says "Valid" also when it cut nothing: a sketch on the floor cuts down
    # by itself, away from the part. Then the other way.
    for back in (False, True):
        ob.Reversed = back
        doc.recompute()
        if ob.isValid() and 0 < volume(body) < before - 1e-6:
            new.append(ob)
            return
    raise ValueError("the sketch does not touch the part, or it would cut all of it away")


def tree(ob):
    out = []
    for p in parts(ob):
        out += [p, *tree(p)]
    return out


def broken():
    return {ob.Name for ob in document().Objects if not ob.isValid()}


def do_step(op, new):
    """Another number in a pad, a pocket, a fillet."""
    ob = step(op["step"])
    kind, prop = step_kind(ob)
    if prop is None:
        raise ValueError(f"“{ob.Label}” has no size of its own")
    now, bad = abs(float(getattr(ob, prop))), broken()
    want = float(op["to"]) if op.get("to") else now + float(op["grow"]) if op.get("grow") else now * float(op["times"])
    if not 0 < want <= 100_000:
        raise ValueError("that size is not possible")
    if kind == "pocket" and str(ob.Type) != "Length":
        ob.Type = "Length"
    setattr(ob, prop, want)
    document().recompute()
    if not ob.isValid() or volume(body_of(ob) or ob) <= 0:
        raise ValueError(f"FreeCAD could not calculate it with {want:g}")
    if more := broken() - bad:
        raise ValueError(f"“{document().getObject(sorted(more)[0]).Label}” does not work with that any more")
    new.append(ob)


def do_unstep(op, new):
    """One step less. What stands on it has to stay whole."""
    doc = document()
    leave()
    for label in op["steps"]:
        ob, bad = step(label), broken()
        if users := used_by(ob) if ob.TypeId.startswith("Sketcher::") else []:
            raise ValueError(f"“{users[0].Label}” is made from it. Delete that first")
        if lies := [s for s in ob.InList if s.TypeId.startswith("Sketcher::") and any((h[0] if isinstance(h, tuple) else h) is ob for h in getattr(s, "AttachmentSupport", None) or [])]:
            raise ValueError(f"“{lies[0].Label}” stands on it. Delete that first")
        mine, body = getattr(ob, "Profile", None) or getattr(ob, "Base", None), body_of(ob)
        mine = mine[0] if isinstance(mine, (tuple, list)) and mine else mine
        if body is not None:
            body.removeObject(ob)
        doc.removeObject(ob.Name)
        if getattr(mine, "TypeId", "").startswith("Sketcher::") and not used_by(mine):
            mine.Visibility = True
        doc.recompute()
        if more := broken() - bad:
            raise ValueError(f"“{doc.getObject(sorted(more)[0]).Label}” stands on it. Delete that first")
        if body is not None and volume(body) <= 0 and (rest := [o for o in body.Group if step_kind(o)[0] not in (None, "sketch")]):
            raise ValueError(f"“{rest[0].Label}” stands on it. Delete that first")
        if body is not None and body.Tip is not None:
            body.Tip.Visibility = True


def do_hide(op, new):
    for label in op["steps"]:
        step(label).Visibility = not op.get("hide")


def do_pick(op, new):
    if gui():
        gui().Selection.clearSelection()
        for label in op["steps"]:
            gui().Selection.addSelection(step(label))


_PLANES = {"xy": "XY_Plane", "xz": "XZ_Plane", "yz": "YZ_Plane"}


def new_sketch(on=""):
    """On the flat side that is selected, on top of a part, or on the floor."""
    doc = document(True)
    held = None
    if gui() and not on:
        for s in gui().Selection.getSelectionEx():
            for name in s.SubElementNames:
                if name.startswith("Face") and isinstance(s.Object.Shape.getElement(name).Surface, Part.Plane):
                    held = (s.Object, name)
    if on == "top":
        ob = next(iter(things()[-1:]), None)
        if ob is None:
            raise ValueError("there is no part yet to draw on")
        stands = ob.Tip if ob.TypeId == "PartDesign::Body" else ob
        flat = [(f.BoundBox.ZMax, f.Area, i) for i, f in enumerate(stands.Shape.Faces, 1) if isinstance(f.Surface, Part.Plane) and f.BoundBox.ZLength < 1e-6]
        if not flat:
            raise ValueError("it has no flat top")
        high = max(z for z, _, _ in flat)
        held = (stands, f"Face{max((a, i) for z, a, i in flat if z > high - 1e-6)[1]}")
    if held is not None:
        ob = held[0]
        body = ob if ob.TypeId == "PartDesign::Body" else body_of(ob)
        if body is not None and ob is body:
            held = (body.Tip, held[1])
        sketch = body.newObject("Sketcher::SketchObject", "Sketch") if body else doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = (held[0], [held[1]])
    else:
        body = next((ob for ob in reversed(doc.Objects) if ob.TypeId == "PartDesign::Body"), None) or doc.addObject("PartDesign::Body", "Body")
        plane = next(o for o in body.Origin.OriginFeatures if o.Role == _PLANES.get(on, "XY_Plane"))
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = (plane, [""])
    sketch.MapMode = "FlatFace"
    doc.recompute()
    if held is not None:
        # Its zero in the middle of that side: FreeCAD takes a corner of a box.
        c = held[0].Shape.getElement(held[1]).BoundBox.Center
        c = sketch.Placement.inverse().multVec(held[0].getGlobalPlacement().multiply(held[0].Placement.inverse()).multVec(c) if body is None else c)
        if math.hypot(c.x, c.y) > 1e-6:
            sketch.AttachmentOffset = App.Placement(V(c.x, c.y, 0), App.Rotation())
            doc.recompute()
    return sketch


_after = []  # what the window does once the step for Ctrl+Z is closed


def do_sketch(op, new):
    leave()
    sketch = new_sketch(op.get("on") or "")
    new.append(sketch)
    _after.append(lambda: (gui().ActiveDocument.setEdit(sketch.Name), gui().SendMsgToActiveView("ViewFit")))


def do_edit(op, new):
    leave()
    sketch = step(op["step"])
    _after.append(lambda: gui().ActiveDocument.setEdit(sketch.Name))


def do_draw(op, new):
    """A shape in a sketch, with its sizes as constraints, so they can be
    changed by hand afterwards."""
    import Sketcher

    sketch = step(op["step"]) if op.get("step") else new_sketch(op.get("on") or "")
    if used := used_by(sketch):
        raise ValueError(f"“{used[0].Label}” is made from “{sketch.Label}” already: make a new sketch first")
    x, y = (float(v) for v in op["size"])
    cx, cy = (float(v) for v in op.get("at") or (0, 0))
    if min(x, y) <= 0 or max(x, y) > 100_000:
        raise ValueError("that size is not possible")
    c, line, n = Sketcher.Constraint, lambda a, b: Part.LineSegment(V(*a, 0), V(*b, 0)), sketch.GeometryCount

    def middle(geo, pos):
        if cx == cy == 0:
            return [c("Coincident", geo, pos, -1, 1)]
        return [c("DistanceX", -1, 1, geo, pos, cx) if cx else c("Vertical", -1, 1, geo, pos), c("DistanceY", -1, 1, geo, pos, cy) if cy else c("Horizontal", -1, 1, geo, pos)]

    if op["kind"] == "circle":
        sketch.addGeometry(Part.Circle(V(cx, cy, 0), V(0, 0, 1), x / 2), False)
        sketch.addConstraint([*middle(n, 3), c("Diameter", n, x)])
    elif op["kind"] == "rectangle":
        a, b, d, e = (cx - x / 2, cy - y / 2), (cx + x / 2, cy - y / 2), (cx + x / 2, cy + y / 2), (cx - x / 2, cy + y / 2)
        sketch.addGeometry([line(a, b), line(b, d), line(d, e), line(e, a), Part.Point(V(cx, cy, 0))], False)
        sketch.toggleConstruction(n + 4)
        sketch.addConstraint(
            [c("Coincident", n + i, 2, n + (i + 1) % 4, 1) for i in range(4)]
            + [c("Horizontal", n), c("Vertical", n + 1), c("Horizontal", n + 2), c("Vertical", n + 3)]
            + [c("Symmetric", n, 1, n + 1, 2, n + 4, 1), *middle(n + 4, 1), c("DistanceX", n, 1, n, 2, x), c("DistanceY", n + 1, 1, n + 1, 2, y)]
        )
    elif op["kind"] == "slot":
        r, half = y / 2, (x - y) / 2
        if half <= 0:
            raise ValueError("a slot is longer than it is wide")
        arc = lambda px, a, b: Part.ArcOfCircle(Part.Circle(V(px, cy, 0), V(0, 0, 1), r), a, b)  # noqa: E731
        sketch.addGeometry([arc(cx - half, math.pi / 2, 3 * math.pi / 2), line((cx - half, cy - r), (cx + half, cy - r)), arc(cx + half, -math.pi / 2, math.pi / 2), line((cx + half, cy + r), (cx - half, cy + r))], False)
        sketch.addConstraint([c("Tangent", n, 2, n + 1, 1), c("Tangent", n + 1, 2, n + 2, 1), c("Tangent", n + 2, 2, n + 3, 1), c("Tangent", n + 3, 2, n, 1), c("Horizontal", n + 1), c("Radius", n, r), c("DistanceX", n, 3, n + 2, 3, 2 * half)])
    else:
        sides = max(3, min(int(op.get("sides") or 6), 60))
        at = [(cx + x / 2 * math.cos(2 * math.pi * i / sides + math.pi / 2), cy + x / 2 * math.sin(2 * math.pi * i / sides + math.pi / 2)) for i in range(sides)]
        sketch.addGeometry([line(at[i], at[(i + 1) % sides]) for i in range(sides)], False)
        sketch.addConstraint([c("Coincident", n + i, 2, n + (i + 1) % sides, 1) for i in range(sides)])
    document().recompute()
    if bad := wrong(sketch):
        raise ValueError(f"FreeCAD does not accept it in the sketch ({bad['why']})")
    if not op.get("step"):
        new.append(sketch)
    if gui() and editing() is None and op.get("open"):
        _after.append(lambda: gui().ActiveDocument.setEdit(sketch.Name))


def do_slot(op, new):
    """Drawn on the top and cut in: through, or as deep as was said."""
    made = []
    do_draw({"kind": "slot", "size": op["size"], "on": "top"}, made)
    do_pocket({"step": made[0].Label, "by": op.get("by")}, new)


def panel():
    """The buttons of the panel that waits for OK or Cancel."""
    if not gui() or not gui().Control.activeDialog():
        return {}
    from PySide import QtWidgets

    Box = QtWidgets.QDialogButtonBox
    out = {}
    for buttons in gui().getMainWindow().findChildren(Box):
        if buttons.isVisible():
            for name, which in (("ok", Box.Ok), ("cancel", Box.Cancel), ("close", Box.Close)):
                b = buttons.button(which)
                if b is not None and b.isVisible() and b.isEnabled():
                    out.setdefault(name, b)
    return out


def commands():
    """Every command FreeCAD has now: where it is in the menus, its keys, and
    what FreeCAD says about it."""
    if not gui():
        return []
    import re

    tidy = lambda t: " ".join(re.sub(r"<[^>]+>", " ", t or "").replace("&", "").split())  # noqa: E731
    out, seen = [], set()

    def walk(menu, path):
        for a in menu.actions():
            text = tidy(a.text()).rstrip("…. ")
            if a.menu():
                walk(a.menu(), [*path, text])
            elif text:
                # Its name inside FreeCAD, in English also when the window is not.
                command = gui().Command.get(a.objectName()) if a.objectName() else None
                info = command.getInfo() if command else {}
                english = tidy(info.get("menuText")).rstrip("…. ")
                seen.update((text, english))
                row = {"path": [*path, text], "id": a.objectName(), "en": english or text, "keys": a.shortcut().toString(), "tip": tidy(info.get("toolTip") or a.toolTip())[:160], "on": a.isEnabled()}
                if a.isCheckable():
                    row["ticked"] = a.isChecked()
                out.append(row)

    for a in gui().getMainWindow().menuBar().actions():
        if a.menu() and a.isVisible():
            walk(a.menu(), [tidy(a.text())])
    for name in gui().Command.listAll():
        if name.startswith(("PartDesign_", "Sketcher_", "Part_", "Std_", "Mesh_")):
            # Never isActive(): it was an access violation inside FreeCAD for
            # one of them. What is in no menu now is told, not run.
            command = gui().Command.get(name)
            info = command.getInfo()
            text = tidy(info.get("menuText")).rstrip("…. ")
            if text and text not in seen:
                seen.add(text)
                out.append({"path": [text], "in": name.split("_")[0], "keys": str(command.getShortcut() or ""), "tip": tidy(info.get("toolTip"))[:160], "on": False})
    return out


def _on_screen(widget):
    from PySide import QtCore

    at, by = widget.mapToGlobal(QtCore.QPoint(0, 0)), widget.devicePixelRatioF()
    return [round(v * by) for v in (at.x(), at.y(), widget.width(), widget.height())]


def _docks():
    from PySide import QtWidgets

    out = {}
    for d in gui().getMainWindow().findChildren(QtWidgets.QDockWidget):
        if d.windowTitle() and d.objectName():
            out[{"Combo View": "Model", "Tree view": "Model", "Property view": "Property View", "Report view": "Report View", "Selection view": "Selection View", "Python console": "Python Console"}.get(d.objectName(), d.objectName())] = d
    return out


def _workbenches():
    out = {}
    for key, bench in gui().listWorkbenches().items():
        name = {"PartDesignWorkbench": "Part Design", "TechDrawWorkbench": "TechDraw", "FemWorkbench": "FEM", "OpenSCADWorkbench": "OpenSCAD", "ReverseEngineeringWorkbench": "Reverse Engineering"}.get(key, key.removesuffix("Workbench"))
        if key not in ("NoneWorkbench", "TestWorkbench"):
            out[name] = (key, str(getattr(bench, "MenuText", "") or name))
    return out


def window():
    """The panels, the workbenches and the buttons that can be seen now."""
    from PySide import QtWidgets

    main, now = gui().getMainWindow(), gui().activeWorkbench().name()
    buttons = {}
    for b in main.findChildren(QtWidgets.QToolButton):
        a = b.defaultAction()
        if a is not None and a.objectName() and b.isVisible():
            buttons.setdefault(a.objectName(), _on_screen(b))
    benches = _workbenches()
    return {
        "at": _on_screen(main), "buttons": buttons, "workbenches": {name: shown for name, (_, shown) in benches.items()}, "workbench": next((n for n, (key, _) in benches.items() if key == now), now),
        "docks": [{"name": name, "shown": d.windowTitle(), "seen": d.isVisible(), "at": _on_screen(d)} for name, d in _docks().items()],
    }  # fmt: skip


def about(name, workbench):
    """What a command of a workbench that is not open is for: its commands are
    known once its module is loaded. Nothing changes on the screen."""
    import importlib
    import re

    tidy = lambda t: " ".join(re.sub(r"<[^>]+>", " ", t or "").replace("&", "").split())  # noqa: E731
    module = {"Part Design": "PartDesignGui", "FEM": "FemGui"}.get(workbench, f"{workbench}Gui")
    try:
        importlib.import_module(module)
    except ImportError:
        return {}
    for key in gui().listCommands():
        command = gui().Command.get(key)
        info = command.getInfo() if command else {}
        if tidy(info.get("menuText")).rstrip("…. ") == name:
            return {"tip": tidy(info.get("toolTip"))[:200], "keys": str(info.get("shortcut") or "")}
    return {}


def under():
    """What the mouse is on: a button, an entry of an open menu, a tab, a panel."""
    import re

    from PySide import QtGui, QtWidgets

    at = QtGui.QCursor.pos()
    widget, told = QtWidgets.QApplication.widgetAt(at), {}
    tidy = lambda t: " ".join(re.sub(r"<[^>]+>", " ", t or "").replace("&", "").split())  # noqa: E731
    while widget is not None:
        action = widget.actionAt(widget.mapFromGlobal(at)) if isinstance(widget, (QtWidgets.QMenu, QtWidgets.QMenuBar)) else widget.defaultAction() if isinstance(widget, QtWidgets.QToolButton) else None
        if not told and action is not None and tidy(action.text()):
            command = gui().Command.get(action.objectName()) if action.objectName() else None
            info = command.getInfo() if command else {}
            shown = tidy(action.text()).rstrip("…. ")
            told = {"kind": "button", "name": tidy(info.get("menuText")).rstrip("…. ") or shown, "shown": shown, "tip": tidy(info.get("toolTip") or action.toolTip())[:200], "keys": action.shortcut().toString(), "menu": action.menu() is not None and isinstance(widget, QtWidgets.QMenuBar)}
        elif not told and isinstance(widget, QtWidgets.QTabBar) and widget.tabAt(widget.mapFromGlobal(at)) >= 0:
            name = tidy(widget.tabText(widget.tabAt(widget.mapFromGlobal(at))))
            told = {"kind": "tab", "name": name, "shown": name}
        elif not told and isinstance(widget, QtWidgets.QAbstractButton) and tidy(widget.text() or widget.toolTip()):
            told = {"kind": "button", "name": tidy(widget.text() or widget.toolTip()), "shown": tidy(widget.text()), "tip": tidy(widget.toolTip())}
        if isinstance(widget, QtWidgets.QDockWidget):
            told["panel"] = next((n for n, d in _docks().items() if d is widget or d.objectName() == widget.objectName()), widget.windowTitle())
            break
        widget = widget.parentWidget()
    return told


def do_dock(op, new):
    dock = _docks().get(op["name"])
    if dock is None:
        raise ValueError(f"there is no panel “{op['name']}”")
    dock.setVisible(bool(op.get("show", True)))
    if op.get("show", True):
        dock.raise_()


def do_workbench(op, new):
    there = _workbenches().get(op["name"])
    if there is None:
        raise ValueError(f"there is no workbench “{op['name']}” here")
    gui().activateWorkbench(there[0])


def do_command(op, new):
    """One of the commands above, as if it was picked in the menu."""
    from PySide import QtCore

    menu = gui().getMainWindow().menuBar()
    for text in op["path"]:
        found = next((a for a in menu.actions() if " ".join(a.text().replace("&", "").split()).rstrip("…. ") == text), None)
        if found is None:
            raise ValueError(f"“{text}” is not in the menu now")
        menu = found.menu()
    if not found.isEnabled():
        raise ValueError(f"“{text}” can't be used now: FreeCAD shows it in grey")
    QtCore.QTimer.singleShot(0, found.trigger)


def do_press(op, new):
    from PySide import QtCore

    there = panel()
    want = ("ok", "close") if op.get("button") != "cancel" else ("cancel", "close")
    button = next((there[w] for w in want if w in there), None)
    if button is not None:
        QtCore.QTimer.singleShot(0, button.click)  # it may ask something itself: not from in here
    elif editing() is not None:
        leave()
    else:
        raise ValueError("no panel with OK is open")


DO = {f.__name__[3:]: f for f in (do_dock, do_workbench, do_pad, do_pocket, do_step, do_unstep, do_hide, do_pick, do_sketch, do_edit, do_draw, do_slot, do_command, do_press, do_add, do_hole, do_build, do_drill, do_fill, do_sink, do_round, do_hollow, do_set, do_delete, do_copy, do_join, do_cut, do_slice, do_mirror, do_lay, do_lid, do_words, do_show, do_select, do_view, do_new, do_save, do_export, do_picture)}
_ONLY_LOOKS = {"view", "select", "save", "export", "picture", "new", "pick", "press", "edit", "command", "dock", "workbench"}


# -------------------------------------------------------------------- asking


def look():
    doc = App.ActiveDocument
    told = {"made": MADE, "document": doc.Label if doc else "", "file": doc.FileName if doc else "", "objects": [], "count": 0, "steps": [], "panel": []}
    if doc is None:
        return told
    chosen = [s.Object for s in gui().Selection.getSelectionEx()] if gui() else []
    found = things()
    told["count"], told["steps"], told["panel"] = len(found), steps(), sorted(panel())
    for ob in found[:MOST]:
        b, first = box([ob]), root(ob)
        colour = ob.ViewObject.ShapeColor[:3] if gui() and hasattr(ob.ViewObject, "ShapeColor") else (0.8, 0.8, 0.8)
        told["objects"].append(
            {
                "name": ob.Label,
                "kind": first.TypeId.rpartition("::")[2].lower(),
                "size": [round(v, 4) for v in (b.XLength, b.YLength, b.ZLength)],
                "at": [round(v, 4) for v in (b.Center.x, b.Center.y, b.ZMin)],
                "volume": round(ob.Shape.Volume, 3),
                "holes": sum(hasattr(leaf, _KEPT) for leaf in leaves(ob)),
                "color": [round(c, 3) for c in colour],
                "shown": bool(ob.Visibility),
                "selected": any(c is ob or c in leaves(ob) or ob.Name == c.Name for c in chosen),
            }
        )
    return told


def do(ops, title=""):
    new, failed = [], []
    _after.clear()
    if not any(op.get("do") in ("add", "new", "build", "sketch", "draw") for op in ops):
        document()
    doc = document(True)
    changes = any(op.get("do") not in _ONLY_LOOKS for op in ops)
    if changes:
        doc.UndoMode = 1
        doc.openTransaction(f"Apollo: {title}"[:60])
    try:
        for i, op in enumerate(ops):
            try:
                DO[op["do"]](op, new)
            except Exception as exc:  # told to Apollo, who says it
                failed.append([i, str(exc).strip()[:200] or type(exc).__name__])
                break
        if changes:
            document().recompute()
    finally:
        if changes:
            # One that failed leaves nothing half done behind.
            doc.abortTransaction() if failed else doc.commitTransaction()
            if failed:
                doc.recompute()
    names = [] if failed else [ob.Label for ob in new]
    if not failed and gui():
        for then in _after:
            then()
    if changes and not failed and gui():
        if editing() is None:
            gui().Selection.clearSelection()  # its own colour is seen, not the one of what is selected
        if any(op.get("do") in ("add", "copy", "build", "pad") for op in ops):
            gui().ActiveDocument.ActiveView.fitAll()
    return {"new": names, "failed": failed}


def undo(redo=False):
    doc = document()
    (doc.redo if redo else doc.undo)()
    doc.recompute()
    return {}


def answer(asked):
    what = asked.get("what")
    if what == "look":
        return look()
    if what == "commands":
        return commands()
    if what == "window":
        return window()
    if what == "under":
        return under()
    if what == "about":
        return about(str(asked["name"]), str(asked["workbench"]))
    if what == "do":
        return do(asked["ops"][:MOST], str(asked.get("title") or ""))
    if what == "undo":
        return undo(bool(asked.get("redo")))
    if what == "renew":
        from PySide import QtCore

        QtCore.QTimer.singleShot(50, renew)
        return None
    raise ValueError("unknown request")


# ----------------------------------------------------------- the shared memory


def apollo_runs():
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenEventW.restype = ctypes.c_void_p
    event = kernel.OpenEventW(0x100000, False, r"Local\Freefall.App.Quit")
    if event:
        kernel.CloseHandle(ctypes.c_void_p(event))
    return bool(event)


def poll():
    """[state, length, JSON]. State: 0 nothing, 1 asked, 2 answered."""
    global _wakes, _busy
    if _shared is None or _busy:
        return
    if _shared[0] != 1:
        _wakes = max(0, _wakes - 1)
        _timer.setInterval(25 if _wakes or apollo_runs() else 1000)
        return
    _wakes = 2400
    _timer.setInterval(25)
    asked, _busy = {}, True
    try:
        asked = json.loads(_shared[5 : 5 + int.from_bytes(_shared[1:5], "little")])
        said = {"id": asked.get("id"), "ok": answer(asked)}
    except Exception as exc:
        said = {"id": asked.get("id"), "error": str(exc)[:300] or type(exc).__name__}
    finally:
        _busy = False
    data = json.dumps(said).encode()
    if len(data) > SIZE - 5:
        data = json.dumps({"id": said["id"], "error": "too much to tell"}).encode()
    if _shared is not None and _shared[0] == 1:  # still wanted
        _shared[1:5] = len(data).to_bytes(4, "little")
        _shared[5 : 5 + len(data)] = data
        _shared[0] = 2


def register():
    global _shared, _timer
    if not App.GuiUp or os.name != "nt" or _shared is not None:
        return
    from PySide import QtCore

    _shared = mmap.mmap(-1, SIZE, tagname=CHANNEL)
    _timer = QtCore.QTimer()
    _timer.timeout.connect(poll)
    _timer.start(500)


def renew():
    """This same file again, as it is on the disk now: Apollo was updated."""
    import sys

    with open(__file__, encoding="utf-8") as me:
        code = compile(me.read(), __file__, "exec")
    new = types.ModuleType(__name__)
    new.__file__ = __file__
    exec(code, new.__dict__)
    unregister()
    sys.modules[__name__] = new
    new.register()


def unregister():
    global _shared, _timer
    if _timer is not None:
        _timer.stop()
        _timer = None
    if _shared is not None:
        _shared.close()
        _shared = None
