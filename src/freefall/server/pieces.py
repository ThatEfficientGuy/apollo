"""The ready-made game pieces for Godot (in_godot/things.txt with the scripts
and the drawings in in_godot/parts): "a coin" is a tree of nodes, its script
and its picture. Written for people to read; here it becomes what in_godot's
helper builds."""

from __future__ import annotations

import functools
import math
import re
from pathlib import Path

HOME = Path(__file__).with_name("in_godot")
_I = re.I
_LAYOUT = {"full": 15, "top wide": 10, "bottom wide": 12, "top right": 1, "top left": 0, "bottom left": 2, "bottom right": 3, "center": 8, "center top": 5, "center bottom": 7}


def colour(hexed: str) -> str:
    h = hexed.lstrip("#")
    parts = [int(h[i : i + 2], 16) / 255 for i in range(0, len(h), 2)]
    return f"Color({', '.join(f'{p:.4g}' for p in [*parts, 1.0][:4])})"


def _fields(line: str) -> list[str]:
    """Its parts between ";", not those inside braces or quotes."""
    out, deep, quoted, now = [], 0, False, ""
    for c in line:
        if c == '"':
            quoted = not quoted
        elif not quoted and c in "{}":
            deep += 1 if c == "{" else -1
        if c == ";" and not deep and not quoted:
            out.append(now.strip())
            now = ""
        else:
            now += c
    return [f for f in [*out, now.strip()] if f]


def _numbers(words: str) -> str | None:
    n = words.split()
    if len(n) in (2, 3) and all(re.fullmatch(r"-?\d*\.?\d+", w) for w in n):
        return f"Vector{len(n)}({', '.join(n)})"
    return None


def _shape(words: str, flat: bool) -> dict:
    kind, *n = words.split()
    v = [float(x) for x in n]
    if flat:
        if kind == "rect":
            return {"new": "RectangleShape2D", "size": f"Vector2({v[0]:g}, {v[1]:g})"}
        if kind == "circle":
            return {"new": "CircleShape2D", "radius": v[0]}
        return {"new": "CapsuleShape2D", "radius": v[0], "height": v[1]}
    if kind == "box":
        return {"new": "BoxShape3D", "size": f"Vector3({v[0]:g}, {v[1]:g}, {v[2]:g})"}
    if kind == "sphere":
        return {"new": "SphereShape3D", "radius": v[0]}
    return {"new": "CylinderShape3D" if kind == "cylinder" else "CapsuleShape3D", "radius": v[0], "height": v[1]}


def _mesh(words: str) -> dict:
    kind, *n = words.split()
    v = [float(x) for x in n]
    if kind == "box":
        return {"new": "BoxMesh", "size": f"Vector3({v[0]:g}, {v[1]:g}, {v[2]:g})"}
    if kind == "sphere":
        return {"new": "SphereMesh", "radius": v[0], "height": 2 * v[0]}
    if kind == "cylinder":
        return {"new": "CylinderMesh", "top_radius": v[0], "bottom_radius": v[0], "height": v[1]}
    return {"new": "CapsuleMesh", "radius": v[0], "height": v[1]}


def paint(words: str) -> dict:
    hexed, *more = words.split()
    out = {"new": "StandardMaterial3D", "albedo_color": colour(hexed)}
    if "metal" in more:
        out |= {"metallic": 0.9, "roughness": 0.3}
    return out


def _polygon(words: str) -> str:
    kind, *n = words.split()
    v = [float(x) for x in n]
    points = [(-v[0] / 2, -v[1] / 2), (v[0] / 2, -v[1] / 2), (v[0] / 2, v[1] / 2), (-v[0] / 2, v[1] / 2)] if kind == "rect" else [(v[0] * math.cos(i * math.tau / 32), v[0] * math.sin(i * math.tau / 32)) for i in range(32)]
    return f"PackedVector2Array({', '.join(f'{x:.4g}, {y:.4g}' for x, y in points)})"


def _value(words: str):
    if words.startswith("{"):
        first, *rest = _fields(words[1:-1])
        if first.startswith("new "):
            out: dict = {"new": first[4:]}
        else:  # {bounce 0.8}: only known by the property it is for
            out, rest = {"new": "PhysicsMaterial"}, [first, *rest]
        for f in rest:
            k, _, v = f.partition(" ")
            out[k] = _value(v)
        return out
    if words.startswith('"'):
        return "=" + words.strip('"')
    if vector := _numbers(words):
        return vector
    return words


def node(line: str) -> dict:
    """One line of a tree, without what is under it."""
    head, *fields = _fields(line)
    kind, _, name = head.partition(" ")
    out: dict = {"type": kind, "name": name.strip() or kind, "props": {}}
    p = out["props"]
    flat = not kind.endswith("3D")
    for f in fields:
        k, _, v = f.partition(" ")
        if k == "script":
            out["script"] = v
        elif k == "group":
            out.setdefault("groups", []).append(v)
        elif k == "at":
            out["at"] = [float(x) for x in v.split()]
        elif k == "pic":
            p["texture"] = "pic:" + v
        elif k == "unique":
            p["unique_name_in_owner"] = "true"
        elif k == "layout":
            p["layout"] = _LAYOUT[v]
        elif k == "shape":
            p["shape"] = _shape(v, flat)
        elif k == "mesh":
            p["mesh"] = _mesh(v)
        elif k == "paint":
            p["material_override"] = paint(v)
        elif k == "polygon":
            p["polygon"] = _polygon(v)
        elif k == "font_size":
            p["theme_override_font_sizes/font_size"] = int(v)
        elif k == "font_color":
            p["theme_override_colors/font_color"] = colour(v)
        elif k == "outline":
            p["theme_override_constants/outline_size"] = int(v)
            p["theme_override_colors/font_outline_color"] = "Color(0, 0, 0, 1)"
        elif k == "gap":
            p["theme_override_constants/separation"] = int(v)
        elif v.startswith("#"):
            p[k] = colour(v)
        else:
            p[k] = _value(v)
    return out


def tree(text: str) -> dict:
    """Lines, each two spaces deeper than what it is under."""
    top: dict = {}
    way: list[dict] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        deep = (len(line) - len(line.lstrip())) // 2
        now = node(line.strip())
        if deep == 0:
            top = now
        else:
            way[deep - 1].setdefault("nodes", []).append(now)
        way[deep:] = [now]
    return top


@functools.cache
def _all() -> list[tuple[list[str], str, str]]:
    """[(its names, its kind, its lines)]."""
    out = []
    for part in re.split(r"^# ", (HOME / "things.txt").read_text(encoding="utf-8"), flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        names, _, kind = head.partition(" | ")
        out.append(([n.strip() for n in names.split(",")], kind.strip(), body))
    return out


def names(space: str = "2d") -> list[str]:
    """The first name of each piece that fits a 2D or a 3D scene."""
    return [n[0] for n, kind, _ in _all() if _fits(kind, space, n[0]) and kind != "on"]


_BOTH = ("spin", "float", "pulse")  # abilities for 2D and 3D


def _fits(kind: str, space: str, name: str = "") -> bool:
    return kind in ("ui", "scene") or kind == "on" and (space == "2d" or name in _BOTH) or kind != "on" and (kind == "3d") == (space == "3d")


def called(name: str, space: str = "2d") -> str | None:
    """The first name of the piece that has this name."""
    want = " ".join(name.casefold().replace("-", " ").split())
    for pool in (True, False):  # a 3D scene has its own player; a goal there is none of
        for n, kind, _ in _all():
            if _fits(kind, space, n[0]) == pool and (pool or space not in ("2d", "3d")) and want in n:
                return n[0]
    return None


def abilities(space: str = "2d") -> list[str]:
    """What can be hung under a player, an enemy or a coin."""
    return [n[0] for n, kind, _ in _all() if kind == "on" and _fits(kind, space, n[0])]


def _entry(name: str, space: str) -> tuple[list[str], str, str]:
    return next(e for e in _all() if e[0][0] == name and _fits(e[1], space, name))


def kind(name: str, space: str = "2d") -> str:
    return _entry(name, space)[1]


def files(t: dict) -> dict[str, str]:
    """The scripts and drawings a tree needs, by the name they get."""
    out: dict[str, str] = {}
    if (s := t.get("script")) and not s.startswith("res://"):
        out["scripts/" + s] = (HOME / "parts" / s).read_text(encoding="utf-8")
    pic = str(t["props"].get("texture") or "")
    if pic.startswith("pic:"):
        out["art/" + pic[4:]] = (HOME / "parts" / pic[4:]).read_text(encoding="utf-8")
    for c in t.get("nodes", []):
        out |= files(c)
    return out


def with_files(t: dict, there: dict[str, str]) -> dict:
    """The tree with the places its files really got."""
    out = {**t, "props": dict(t["props"])}
    if (s := t.get("script")) and not s.startswith("res://"):
        out["script"] = there["scripts/" + s]
    pic = str(t["props"].get("texture") or "")
    if pic.startswith("pic:"):
        out["props"]["texture"] = there["art/" + pic[4:]]
    if t.get("nodes"):
        out["nodes"] = [with_files(c, there) for c in t["nodes"]]
    return out


def piece(name: str, space: str = "2d") -> dict:
    return tree(_entry(name, space)[2])
