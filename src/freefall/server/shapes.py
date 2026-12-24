"""Ready-made things for Blender (shapes.md): "a snowman", "three small red
cars", "une maison avec un toit bleu". They stand there at once, without a
model, and the model may use them as parts of what it builds."""

from __future__ import annotations

import functools
import re
from pathlib import Path

_I = re.I
FILE = Path(__file__).with_name("shapes.md")


@functools.cache
def _all() -> tuple[dict[str, list[dict]], dict[str, str], dict[str, float]]:
    """({first name: its parts}, {every name: the first name}, {first name:
    its true height in meters})."""
    from . import blender

    things: dict[str, list[dict]] = {}
    names: dict[str, str] = {}
    high: dict[str, float] = {}
    for block in FILE.read_text("utf-8").split("\n## ")[1:]:
        head, body = block.split("\n", 1)
        head, _, tall = head.partition(" = ")
        said = [n.strip() for n in head.split("|")]
        if tall:
            high[said[0]] = float(tall)
        things[said[0]] = [op for line in body.splitlines() if line.strip() for op in blender.lines(line)]
        for n in said:
            names.setdefault(n.casefold(), said[0])
    return things, names, high


def names() -> list[str]:
    return list(_all()[0])


def height(name: str) -> float:
    """The true height in meters, 0 for a place or a lawn."""
    return _all()[2].get(name, 0.0)


def is_place(name: str) -> bool:
    return any(op["do"] == "thing" for op in _all()[0][name])


def called(words: str) -> str | None:
    """The first name of the thing that is called this, one or several of it."""
    key = " ".join(words.casefold().split())
    known = _all()[1]
    for k in (key, re.sub(r"(?<=\w)(?:es|s|x)$", "", key), re.sub(r"(?<=\w)s$", "", key), re.sub(r"ies$", "y", key), re.sub(r"ves$", "f", key), re.sub(r"men$", "man", key), re.sub(r"^mice$", "mouse", key), re.sub(r"^people$", "person", key), re.sub(r"\b(\w+?)s\b", r"\1", key)):
        if k in known:
            return known[k]
    return None


def parts(name: str, colour: str | None = None, look: str | None = None, more: dict[str, dict] | None = None) -> list[dict]:
    """Its parts; `colour` for the main part and all in the same colour,
    `more`: {"roof": {"color": ...}} for the parts with that word in their name."""
    rows = [dict(op) for op in _all()[0][name]]
    main = rows[0].get("color")
    for op in rows:
        if op["do"] == "add" and op.get("color") == main:
            if colour:
                op["color"] = colour
            if look:
                op["look"] = look
        for word, how in (more or {}).items():
            if op["do"] == "add" and re.search(rf"\b{re.escape(word)}", op["name"], _I):
                op.update(how)
    return rows


_WORDS = {"toit": "roof", "porte": "door", "fenetre": "window", "fenêtre": "window", "mur": "wall", "roue": "wheel", "feuille": "leaves", "feuillage": "leaves", "tronc": "trunk", "pied": "leg", "chapeau": "hat", "echarpe": "scarf", "écharpe": "scarf", "nez": "nose", "cheveux": "hair", "yeux": "eye", "oreille": "ear", "drapeau": "flag", "tour": "tower", "eyes": "eye", "leaf": "leaves", "tires": "wheel", "tire": "wheel", "shirt": "body", "pants": "leg", "trousers": "leg", "shoes": "shoe", "handle": "handle", "lid": "lid"}


def part_called(name: str, word: str) -> str | None:
    """The word for a part of this thing: "wheels" of a car is "wheel"."""
    key = word.casefold().strip()
    key = _WORDS.get(key) or _WORDS.get(re.sub(r"s$", "", key)) or key
    for k in (key, re.sub(r"s$", "", key)):
        if any(op["do"] == "add" and re.search(rf"\b{re.escape(k)}", op["name"], _I) for op in _all()[0][name]):
            return k
    return None


def near(text: str, most: int = 2) -> list[str]:
    """Things named in a request, to show the model how they are made."""
    words = re.findall(r"[^\W\d_]+", text.casefold())
    out: list[tuple[int, str]] = []
    taken: set[int] = set()  # "round table" is not also "table"
    for n in (3, 2, 1):
        for i in range(len(words) - n + 1):
            found = called(" ".join(words[i : i + n]))
            if found and not taken & {*range(i, i + n)}:
                taken |= {*range(i, i + n)}
                out.append((i, found))
    return list(dict.fromkeys(name for _, name in sorted(out)))[:most]


def written(name: str) -> str:
    """The lines of a thing as they are in the file."""
    for block in FILE.read_text("utf-8").split("\n## ")[1:]:
        head, body = block.split("\n", 1)
        if head.partition(" = ")[0].split("|")[0].strip() == name:
            return body.strip()
    return ""
