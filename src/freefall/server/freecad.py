"""FreeCAD by voice: “make a box 40 by 30 by 10”, “drill four 4 mm holes in the
corners”, “round the edges 2 mm”, “make it 80 wide”, “export it for printing”.

As for Blender (blender.py): what is said becomes a few fixed actions, done
inside FreeCAD by in_freecad.py without the mouse, after one yes. Sizes are in
millimeters. What is not known here goes on as before, with the screen."""

from __future__ import annotations

import asyncio
import ctypes
import functools
import hashlib
import json
import mmap
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

from ..instant import InstantError, Intent
from . import pc, uimap
from .blender import _COLOUR, _COLOURS, _END, _LEAD, _NUMBER
from .questions import Question

_I = re.I
_IN = re.compile(r"^(?:in|on|dans|sur) free ?cad[\s,]+|[\s,]+(?:in|on|dans|sur) free ?cad$", _I)
UNDO_S = 900.0
_undone_until = float("-inf")
_declined = False
saved = ""  # the file that was written last (printing.py)
_renewed: set[int] = set()
_hole_at = float("-inf")  # when a hole was made last: a size said alone is its size
_last: list[str] = []  # what was made or changed last: "it"

_KINDS = {
    "tube": r"tubes?|pipes?|tuyaux?|hollow cylinders?", "cylinder": r"cylind(?:er|re)s?|rods?|disc?ks?|discs?|pins?|pegs?|posts?|tiges?|disques?", "sphere": r"sph[eè]res?|balls?|boules?|billes?", "cone": r"c[oô]nes?", "pyramid": r"pyramides?|pyramids?",
    "torus": r"torus(?:es)?|tores?|o-?rings?|rings?|do(?:ugh)?nuts?|anneaux?", "ramp": r"ramps?|wedges?|rampes?|coins?", "prism": r"hexagons?|hexagones?|hex(?:agonal)? prisms?|prisms?|prismes?|octagons?|octogones?|pentagons?|pentagones?|triangles?",
    "box": r"cubes?|box(?:es)?|blocks?|bricks?|plates?|slabs?|bars?|panels?|bo[iî]tes?|blocs?|plaques?|barres?|walls?|beams?|planks?|boards?|sheets?|tiles?|murs?|poutres?|planches?|cuboids?|pav[ée]s?|parall[ée]l[ée]pip[èe]des?",
}  # fmt: skip
_KIND = re.compile(rf"\b(?:{'|'.join(f'(?P<{k}>{v})' for k, v in _KINDS.items())})\b", _I)
_SIDES = {"penta": 5, "octa": 8, "octo": 8, "tria": 3}
_PLAIN = {"box": (20, 20, 20), "cylinder": (20, 20, 20), "sphere": (20, 20, 20), "cone": (20, 20, 20), "pyramid": (20, 20, 20), "torus": (40, 40, 8), "ramp": (40, 20, 20), "prism": (20, 20, 10), "tube": (20, 20, 40)}
_N = rf"(?:{_NUMBER})"


def _q(name: str) -> str:
    """A number with its unit, as two groups."""
    return rf"(?P<{name}>{_N})(?P<{name}u>\s?(?:mm|millimet(?:er|re)s?|millim[èe]tres?|cm|centimet(?:er|re)s?|centim[èe]tres?|met(?:er|re)s?|m[èe]tres?|m|inch(?:es)?|pouces?)\b)?"


def value(word: str, unit: str | None = "") -> float:
    """"two and a half", "4 cm": in millimeters."""
    w = word.casefold().replace(",", ".").strip()
    n = float(w) if re.fullmatch(r"-?\d+(?:\.\d+)?", w) else {"half": 0.5, "a half": 0.5, "a couple": 2}.get(w, pc._NUMBERS.get(w, 1))
    u = (unit or "").strip().casefold()
    return n * (10 if u.startswith("c") else 25.4 if u.startswith(("inch", "pouce")) else 1000 if u in ("m",) or u.startswith(("met", "mèt")) else 1)


_FLAT = rf"(?:squared?|rectangles?|circles?|carr[ée]s?|cercles?|ronds?)"
# A flat shape pulled up is a solid: "a 20 by 20 square with an extrusion of
# 5" clicked around for 38 s, and nothing came of it (user's test, 2026-12-23).
_PULLED = re.compile(
    rf"[\s,]*(?:\b(?:and|then|and then|with|that is|which is|et|puis|avec|qui est)\b[\s,]*)*(?:"
    rf"\b(?:an? |une? )?(?:extrusion|extraction|extension|extru[sd]\w*)(?: (?:of|by|to|de|[àa]))? {_q('a')}"
    rf"|\b(?:extrud\w*|extrus\w*|pull(?:ed)?(?: up)?|rais(?:e|ed)|[ée]tir\w*|tir\w*)(?:[ -](?:it|that|this|le|la))?(?: up)?(?: (?:by|to|of|de|sur|[àa]))? {_q('b')}"
    rf"|\b{_q('c')} (?:extrusion|extrud\w*|d'extrusion)\b(?! (?:by|to|of|de|sur|[àa])\b))",
    _I,
)


def _solid(text: str) -> str:
    """"A 20 by 20 square with an extrusion of 5": "a 20 by 20 square 5 high"."""
    m = _PULLED.search(text)
    if m is None or not re.search(rf"\b{_FLAT}\b", text[: m.start()], _I) and not _KIND.search(text[: m.start()]):
        return text
    k = next(k for k in "abc" if m[k])
    return f"{text[: m.start()].rstrip(' ,')}, {m[k]}{m[k + 'u'] or ''} high{text[m.end() :]}"


# What speech recognition writes, with a French accent, for the words that
# stand beside a size. Only in a sentence with a number in it, only in that
# place, and only in FreeCAD: "50 hi" can be nothing but high there.
_HEARD_SHAPES = {
    "box": r"bucks?|books?|bocks?|bogs?|bach|fox|vox|barks|boxe|backs", "cube": r"cues?|cubs?|cubans?|cuba|cute|queues?|coops?|cupe|cubed|qube|koob",
    "cylinder": r"s[iy]l[iea]nd(?:er|re|a|ar|ers)|sealing (?:there|their|der|dare|the)|ceiling (?:there|their|der|dare|the)|sill?inder|celinder|cilinder|salamander|cylander|slender|calendar|see linder|cinder",
    "sphere": r"s?fears?|sphear|spears?|sfere?|sphair|s fear|a fear|spheer|fair", "plate": r"plaits?|plat|played|plait|plates|pleat|late|played", "tube": r"tubs?|tueb|tooth|two b|to be|tuba|toob|tub'",
    "cone": r"corns?|cohn|comb|con|coan|conn|kone|cones", "rod": r"rot|rode?|rods|wrote|rad", "disc": r"disco|desk|this(?=(?: of)? \d)|disk's|disqu[ei]", "ring": r"wring|rink|ringing", "pyramid": r"pira ?mid|pyramide|period mid", "pipe": r"pie|pip|pies|type", "wedge": r"wage|wetch|which|vetch",
}  # fmt: skip
_HEARD_SIZES = {
    "wide": r"whites?|why'?d|wild|wise|wine|weed|vide|y'd", "high": r"hi|eyes?|i|hide|hie|ai|highs|height and|hay|aye|ie|heigh", "thick": r"sick|ticks?|thik|fick|seek|thicc|sic|stick|think|thing", "tall": r"tol|tolls?|tale|told|doll|toe|talls|tool|toll",
    "long": r"lung|along|lone|loan|lungs|longs?|lawn", "deep": r"dip|deeb|dips|diep|tip", "across": r"a cross|cross|accross", "in diameter": r"(?:in |of )?(?:the |a |an )?(?:amateur|diamater|dia ?meter|die a meter|diametre|diamet|dimeter|parameter)", "in radius": r"(?:in |of )?(?:the |a )?(?:radios|ready us|radius's|red ?ius|radiuses)",
}  # fmt: skip
_N_MM = rf"{_N}(?: ?(?:mm|cm|millimet\w+|centimet\w+))?"


def heard(text: str) -> str:
    if not re.search(rf"\b{_NUMBER}\b", text, _I) or re.match(r"\W*(?:open|close|delete|select|hide|show|rename|call|save|export|go|what|why|how|press|click)\b", text, _I):
        return text
    text = re.sub(rf"\b({_N_MM}),? (?:buy|bye|bi|bay|boy|bite|pie|vai|be|my|x|baille|bail) (?={_N}\b)", r"\1 by ", text, flags=_I)
    text = re.sub(r"\b(?:extra (?:john|jean|june|joan|shun|sean|region|gen|jen)|extru(?:tion|sians?|ssion)|extradition|exclusion|extrusions|a trojan|intrusion)\b(?=.{0,12}\d| (?:of|by|to) )", "extrusion", text, flags=_I)
    for right, said in _HEARD_SIZES.items():
        text = re.sub(rf"\b({_N_MM}) (?:{said})(?=$|[\s,.;]+(?:and\b|et\b|with\b|{_N}\b|$))", rf"\1 {right}", text, flags=_I)
    start = r"^(\W*(?:(?:okay|ok|so|now|please|and|can you|could you)[\s,]+)*(?:(?:make|draw|create|add|build|give|put|do|i need|i want|new|fais|dessine)(?: me)?(?: in)? )?(?:an?|one|another|une?|the)? ?)"
    for right, said in _HEARD_SHAPES.items():
        if m := re.match(rf"{start}(?:{said})\b(?=[\s,]+(?:(?:of|that is|that's|with|which is|is)[\s,]+)*(?:a |an )?(?:radius |diameter |height |side )?(?:of )?(?:{_N})\b)", text, _I):
            return f"{m[1]}{right}{text[m.end() :]}"
    return text


def _plain(text: str) -> str:
    text = heard(re.sub(r"[\s,]+(?:please|s'il te pla[iî]t|s'il vous pla[iî]t|thanks?|thank you|for me)$", "", " ".join(text.replace("’", "'").replace("×", " x ").split()).strip(" .!?,"), flags=_I))
    text = re.sub(rf"^((?:make |draw |add |create )?)one (?=(?:{'|'.join(_KINDS.values())}|{_FLAT})\b)", r"\1a ", text, flags=_I)
    text = re.sub(rf"\b(with |of )?an? base (?:of |that is )?({_N_MM})\b", r"\2 wide", text, flags=_I)
    text = re.sub(rf"\b(pull|raise|extrude) (it|that|this) ({_N_MM}) up$", r"\1 \2 up by \3", text, flags=_I)
    text = re.sub(rf"(?<=\w),? (?:that's|that is|that are|which is|it's|qui fait|qui est) (?={_N}\b)", " ", text, flags=_I)
    text = re.sub(r"(?<=\d)\s?x\s?(?=\d)", " by ", text)
    text = re.sub(rf"\b({_N}) (?:and a half|et demie?)\b", lambda m: f"{value(m[1]) + 0.5:g}", text, flags=_I)
    text = _END.sub("", _LEAD.sub("", _IN.sub("", re.sub(r"^(?:(?:yeah|yes|yep|oui|ouais|okay|ok)[\s,.!]+)+", "", text, flags=_I)))).strip(" .!?,")
    text = re.sub(r"^(delete|remove|erase|select|hide|show|copy|make|add|create|draw|supprime|efface|enl[èe]ve|ajoute|fais|dessine)\s*,\s*", r"\1 ", text, flags=_I)
    text = re.sub(rf"\b((?:{_N})(?: ?(?:mm|cm|millimet(?:er|re)s?|centimet(?:er|re)s?))?) (?:on|for|along|de|par) (?:each|every|all|chaque|the) (?:sides?|c[ôo]t[ée]s?)\b", r"\1", text, flags=_I)
    text = _solid(text)
    return re.sub(r"^(\w+)-(le|la|les|moi)\b(?:-moi\b)?", r"\1 \2", text)


# ---------------------------------------------------------------- understanding

_AXES = (
    ("d", r"(?:in |of |de |en )?(?:outer |outside |external |overall )?(?:diam[eè]t(?:er|re))(?: ext[ée]rieur)?|(?:across|thick round)"), ("r", r"(?:in |of |de |en )?(?:radius|rayon)"), ("z", r"high|tall|in height|height|thick|in thickness|thickness|de haut(?:eur)?|haute?|d'[ée]paisseur|[ée]paisse?|hauteur|[ée]paisseur"),
    ("l", r"long|in length|length|de long(?:ueur)?|longueur"), ("x", r"wide|in width|width|broad|de larg(?:e|eur)|large|largeur"), ("y", r"deep|in depth|depth|de profond(?:eur)?|profonde?|profondeur"),
)  # fmt: skip
_BY3 = re.compile(rf"\b(?:of |de )?{_q('a')} (?:by|x|times|sur|par|fois) {_q('b')}(?: (?:by|x|times|sur|par|fois) {_q('c')})?", _I)


def _dims(text: str) -> tuple[dict, str]:
    """{"x": 40, "z": 10, "all": 20}: the sizes that are said, and the rest."""
    out: dict = {}
    if m := re.match(rf"^[^\d]*(?P<n>{_N}) ?(?P<u>cm|centim\w+|in(?:ch(?:es)?)?)\b(?P<rest>.*)$", text, _I):
        carried = re.sub(rf"\b(\d+(?:\.\d+)?)(?= (?:wide|deep|high|tall|long|de large|de haut|de long)\b)", rf"\1 {m['u']}", m["rest"])
        text = text[: m.start("rest")] + carried
    text = re.sub(r"\b(\d+(?:\.\d+)?),? (\d+(?:\.\d+)?),? (\d+(?:\.\d+)?)(?![\d.]| ?(?:wide|high|long|tall|thick|deep|de ))", r"\1 by \2 by \3", text)
    if re.search(r"\b(?:high|tall|height|haut|haute|hauteur)\b", text, _I):  # a wall: 3 thick is not its height
        text = re.sub(r"\bthick(?:ness)?\b|\b(?:d'[ée]paisseur|[ée]paisseur|[ée]paisse?)\b", "deep", text, flags=_I)
    if m := _BY3.search(text):
        unit = m["cu"] or m["bu"] or m["au"]
        out["by"] = [value(m[k], m[k + "u"] or unit) for k in "abc" if m[k]]
        text = text[: m.start()] + " " + text[m.end() :]
    nouns = r"(?:length|width|height|depth|thickness|diameter|radius|longueur|largeur|hauteur|profondeur|[ée]paisseur|diam[èe]tre|rayon)"
    name_first = bool((last := list(re.finditer(rf"\b{nouns}\b", text, _I))) and re.match(rf"(?: (?:of|to|is|de))? ?{_N}", text[last[-1].end() :], _I) and re.search(rf"{_N}(?: ?[mc]m)? {nouns}\b", text, _I))
    for key, words in _AXES:
        patterns = (rf"\b(?:and |by |with |et |of )?{_q('n')} (?:of |in |de )?(?:{words})(?!\w)", rf"\b(?:and |with |et |avec )?(?:a |an |the |une? |la |le |l')?(?:{words})(?: (?:of|to|is|de|[àa]))?,? ?{_q('n')}")
        for pattern in patterns[::-1] if name_first else patterns:
            if m := re.search(pattern, text, _I):
                out[key] = value(m["n"], m["nu"])
                text = text[: m.start()] + " " + text[m.end() :]
                break
    return out, " ".join(text.split())


def _size(kind: str, d: dict) -> list[float] | None:
    x, y, z = _PLAIN[kind]
    if kind == "box" and d.get("l") and len(d.get("by") or ()) == 2 and not d.get("z"):
        return [d["l"], *d["by"]]  # a beam 200 long, 10 by 10
    round_ = kind in ("cylinder", "cone", "tube", "torus", "sphere", "prism")
    by, one = d.get("by"), d.get("all")
    if by and round_ and len(by) == 2:
        x = y = by[0]
        z = by[1]
    elif by:
        x, y = by[0], by[1]
        z = by[2] if len(by) > 2 else (z if d.get("z") else min(by) if kind != "box" else z)
    if one:
        x = y = one
        z = one if kind in ("box", "sphere") else one if kind in ("cone", "pyramid") else z
    if d.get("d") or d.get("r"):
        x = y = d.get("d") or 2 * d["r"]
    if round_:
        if d.get("x"):
            x = y = d["x"]
        z = d.get("z") or d.get("l") or d.get("y") or z
        if kind == "sphere":
            x = y = z = x if (d.get("d") or d.get("r") or d.get("x") or one or by) else d.get("z") or x
    else:
        if d.get("l") and d.get("x"):
            x, y = d["l"], d["x"]
        else:
            x = d.get("l") or d.get("x") or x
        y, z = d.get("y") or y, d.get("z") or z
    if kind == "torus" and not (d.get("z") or by):
        z = x / 5
    return [x, y, z] if min(x, y, z) > 0 else None


_FILL = re.compile(
    r"\b(?:a|an|the|of|with|and|to|it|in|on|at|for|me|my|that|is|are|which|has|have|size|sized|sides?|each|new|solid|simple|small|big|little|tiny|large|huge|gros|grosse|round|square|flat|mm|une?|le|la|les|des?|du|avec|et|qui|fait|taille|c[ôo]t[ée]s?|chaque|petite?|grande?|rond|carr[ée]e?|piece|part|shape|object|measuring|please|like|here|there|dimensions?)\b|[,.;:']|\bl'|\bd'",
    _I,
)


def _left(text: str) -> str:
    return " ".join(_FILL.sub(" ", text).split())


_BESIDE = r"(?P<side>on (?:the )?(?:top|left|right|front|back)(?: side)? of|on(?:to)?|upon|over|above|under(?:neath)?|below|(?:to the |on the )?(?:left|right)(?: side)? of|next to|beside|near|behind|in front of|sur|au[- ]dessus de|sous|en dessous de|[àa] (?:gauche|droite|c[ôo]t[ée]) de|derri[èe]re|devant)"
_WHO = r"(?:(?:the|my|this|that|le|la|les|mon|ma|ce|cette|du|de la) |l')?(?P<who>[\w' ]{1,40}?)"


def _side(words: str) -> str:
    for side, pattern in (("left", r"left|gauche"), ("right", r"right|droite|next|beside|near|c[ôo]t[ée]"), ("back", r"behind|back|derri"), ("front", r"front|devant"), ("under", r"under|below|sous(?! de)|en dessous"), ("top", r".")):
        if re.search(pattern, words, _I) and not (side == "under" and re.search(r"dessus", words, _I)):
            return side
    return "top"


_ADD = re.compile(r"^(?:add|create|make|build|draw|generate|insert|put|place|give me|new|model|i need|i want|i'd like|i would like|can i have|do|je veux|je voudrais|il me faut|ajoute[rz]?|cr[ée]e[rz]?|mets|fais|place[rz]?|dessine[rz]?|rajoute[rz]?)(?: me| moi)? (?P<what>.+)$", _I)


def _colour(text: str) -> tuple[str | None, str]:
    if m := re.search(rf"\b({_COLOUR})\b", text, _I):
        return _COLOURS[m[1].casefold()], text[: m.start()] + " " + text[m.end() :]
    return None, text


def _add(what: str) -> list[dict] | None:
    if re.match(r"(?:the|this|that|it|le|la|les|ce|cette)\b|l'", what, _I):
        return None  # one that is there
    op: dict = {"do": "add"}
    if m := re.search(rf"[\s,]+{_BESIDE} (?!{_N}\b){_WHO}(?:$|(?=, | (?:that|which|with|of|and|avec|qui|de|d'|et)\b.*\d|(?<= it) .*\d))", what, _I):
        if not re.search(r"\b(?:floor|ground|sol|middle|cent(?:er|re))\b", m["who"], _I):
            op["beside"], op["side"] = m["who"].strip(), _side(m["side"])
        what = what[: m.start()] + " " + what[m.end() :]
    elif m := re.search(r"[\s,]+(?:in|at) (?:the )?(?:middle|cent(?:er|re)|origin)$|[\s,]+au (?:milieu|centre)$", what, _I):
        op["at"], what = [0, 0, 0], what[: m.start()]
    if m := re.search(r"[\s,]+(?:called|named|appel[ée]e?|nomm[ée]e?) (?P<name>[\w -]{1,30})$", what, _I):
        op["name"], what = m["name"].strip().capitalize(), what[: m.start()]
    colour, what = _colour(what)
    if colour:
        op["color"] = colour
    if re.search(r"\b(?:tubes?|pipes?|tuyaux?)\b", what, _I) and re.search(r"\b(?:long|high|tall|length|height|longueur|haut|hauteur)\b", what, _I):
        what = re.sub(rf"({_N}(?: ?(?:mm|cm|millim\w+))?) (?:thick|d'[ée]paisseur)\b", r"\1 walls", what, flags=_I)
    if not re.match(r"(?:an? |une? )?(?:walls?|murs?)\b", what, _I) and (m := re.search(rf"\b(?:with |avec )?(?:a |an |une? )?(?:walls?|wall thickness|parois?)(?: (?:of|de|thickness(?: of)?))? {_q('w')}|{_q('v')} (?:thick )?(?:walls?|parois?)\b|\b(?:de )?parois? (?:de )?{_q('p')}", what, _I)):
        k = "w" if m["w"] else "v" if m["v"] else "p"
        op["thick"], what = value(m[k], m[k + "u"]), what[: m.start()] + " " + what[m.end() :]
    what = re.sub(rf"\b((?:d')?[ée]paisseur|hauteur|largeur|longueur) (?={_N}\b)", r"\1 de ", what, flags=_I) if re.match(r"une? ", what, _I) else what
    dims, rest = _dims(what)
    found = _KIND.search(rest)
    flat = None if found else re.search(rf"\b{_FLAT}\b", rest, _I)
    if found is None and flat is None:
        return None
    kind, word = (found.lastgroup, found[0].casefold()) if found else ("cylinder" if re.match(r"c(?:i|er)|ro", flat[0], _I) else "box", "plate")
    if flat is not None:
        found = flat
        if "y" in dims and "z" not in dims:
            dims["z"] = dims.pop("y")  # a square "5 deep"
        op["flat"] = "z" not in dims and len(dims.get("by") or ()) < 3  # in an open sketch it stays flat
        if kind == "cylinder" and "z" not in dims and "l" not in dims and len(dims.get("by") or ()) < 2:
            dims["z"] = 3
    rest = rest[: found.start()] + " " + rest[found.end() :]
    if m := re.search(rf"\b{_q('n')}", rest, _I):
        n = value(m["n"], m["nu"])
        rest = rest[: m.start()] + " " + rest[m.end() :]
        if m["nu"] or not set(dims) - {"z"} and not word.endswith("s"):
            dims["all"] = n
        elif word.endswith("s") and n == int(n) and 1 < n <= 60:
            op["count"] = int(n)
        else:
            return None
        if m := re.search(rf"\b{_q('n')}", rest, _I):  # "three 20 mm cubes"
            two = value(m["n"], m["nu"])
            rest = rest[: m.start()] + " " + rest[m.end() :]
            if "all" in dims and not m["nu"] and two == int(two) and 1 < two <= 60:
                op["count"] = int(two)
            elif "count" in op:
                dims["all"] = two
            else:
                return None
    if _left(rest):
        return None
    if kind == "prism":
        op["sides"] = next((n for w, n in _SIDES.items() if word.startswith(w)), 6)
    if kind == "torus" and dims.get("z"):
        op["thick"] = dims["z"]
    if (size := _size(kind, dims)) is None:
        return None
    if not dims and (m := re.search(r"\b(?:(tiny|small|little|petite?)|(big|large|huge|grande?|grosse?|gros))\b", what, _I)):
        size = [v * (0.5 if m[1] else 2) for v in size]
    if kind == "box" and re.match(r"plate|slab|panel|plaque", word) and not dims.get("z") and len(dims.get("by") or ()) < 3:
        size[2] = 3 if "all" not in dims else 3
    if kind == "box" and dims.get("by") and len(dims["by"]) == 2 and not dims.get("z") and not re.match(r"plate|slab|panel|plaque", word):
        size[2] = min(dims["by"])
    return [{**op, "kind": kind, "size": size}]


_M_HOLE = {2: 2.4, 2.5: 2.9, 3: 3.4, 4: 4.5, 5: 5.5, 6: 6.6, 8: 9.0, 10: 11.0, 12: 13.5}  # what a screw goes through
_HOLE = re.compile(r"^(?:drill|make|put|add|cut|bore|punch|create|i need|perce[rz]?|fais|ajoute[rz]?|mets|cr[ée]e[rz]?)(?: me| moi)? (?P<what>.*\b(?:holes?|trous?)\b.*)$", _I)


def _hole(what: str) -> list[dict] | None:
    op: dict = {"do": "hole", "face": "top"}
    edge = ""
    if m := re.search(rf",? ?\b(?:(?:and |that (?:is|are) |with (?:a )?|for (?:a )?)?(?:{_SUNK})(?: (?:heads?|screws?|bolts?))?)\b", what, _I):
        what = " ".join((what[: m.start()] + " " + what[m.end() :]).split())
        what = re.sub(r"\b(?:it|them)$", "", what).strip()
        if (sunk := _hole(what)) is None or sunk[0].get("next"):
            return None
        return [{**sunk[0], "sink": True}]
    if m := re.search(r"\b(?:next to|beside|right of|[àa] c[ôo]t[ée] de) (?:it|the (?:first|last|other)(?: (?:one|hole))?|that(?: one)?|lui|l'autre)$", what, _I):
        # "another hole next to it": like the last one, a little further.
        rest = re.sub(r"\b(?:an?|another|one more|second|une?|autre|holes?|trous?)\b", " ", what[: m.start()], flags=_I)
        n = re.search(rf"\b{_q('n')}", rest, _I)
        if _left(re.sub(rf"\b{_q('n')}", " ", rest, flags=_I)):
            return None
        return [{**op, "next": True, **({"wide": value(n["n"], n["nu"])} if n else {})}]
    what = re.sub(r"^(?:another|one more) (?=.*\bhole\b)", "a ", what, flags=_I)
    # "In the middle of Box 2" is in Box 2, where a hole goes to the middle anyway.
    what = re.sub(r"\b(?:in|at|on|through|into) (?:the )?(?:very |exact )?(?:middle|cent(?:er|re)) of (?=\w)|\bau (?:milieu|centre) (?:de |du )(?=\w)", "in ", what, flags=_I)
    if re.search(r"\b(?:screw|bolt|mounting) ?(?=holes?\b)", what, _I) and not re.search(r"\bm ?\d", what, _I):
        what = re.sub(r"\b(?:screw|bolt|mounting) ?(?=holes?\b)", "", what, flags=_I)  # for M4, the usual one
        if not re.search(r"\d ?mm\b", what):
            op["wide"] = _M_HOLE[4]
        if re.match(r"(?:four|4) holes\b(?!.*\b(?:row|line|circle|ring|corner)s?\b)", what, _I):
            what += " in the corners"
    if m := re.search(rf"[,]? ?\b(?:and )?{_q('n')} (?:away )?(?:from|to|de|des|du) (?:the |its |les? |la |l')?(?P<edge>(?:left |right |front |back )?(?:edges?|borders?|sides?|bords?|c[ôo]t[ée]s?)(?: (?:gauche|droite?))?)\b", what, _I):
        edge = m["edge"]
        op["margin"], what = value(m["n"], m["nu"]), what[: m.start()] + " " + what[m.end() :]
    if m := re.search(r"\b(?:for (?:an? )?|pour (?:une? )?(?:vis )?)?m ?(?P<m>2[.,]5|\d{1,2})\b(?! ?m)(?: (?:screws?|bolts?|vis))?", what, _I):
        op["wide"] = _M_HOLE.get(float(m["m"].replace(",", ".")))
        if op["wide"] is None:
            return None
        what = what[: m.start()] + " " + what[m.end() :]
    if m := re.search(r"\b(?:(?:in|at|on|into|near|[àa]|dans|aux?) )?(?:each|every|all|all four|the|the four|its|chaque|les|les quatre|quatre)?(?: (?:of|de) (?:the|its|the four|ses))? ?(?:corners?|coins?|angles)\b", what, _I):
        op["where"], what = "corners", what[: m.start()] + " " + what[m.end() :]
    elif m := re.search(r"\b(?:(?:arranged |placed )?(?:in|around) (?:a |the )?(?:circle|ring)|en (?:cercle|rond))\b", what, _I):
        op["where"], what = "circle", what[: m.start()] + " " + what[m.end() :]
    elif m := re.search(r"\b(?:in|along) (?:a|one) (?:row|line)|en ligne\b", what, _I):
        what = what[: m.start()] + " " + what[m.end() :]
    if m := re.search(r"\b(?:(?:in|on|at|to|from|through|into|sur|dans|par) (?:the |its |la |le |l')?)?(?P<f>front|back|left|right|bottom|underside|top|devant|derri[èe]re|gauche|droite|dessous|dessus)(?: (?:side|face))?(?: (?:of|de|du))?\b", what, _I):
        op["face"] = {"front": "front", "devant": "front", "back": "back", "left": "left", "gauche": "left", "right": "right", "droite": "right", "bottom": "under", "underside": "under", "dessous": "under"}.get(m["f"].casefold(), "back" if m["f"].casefold().startswith("derri") else "top")
        what = what[: m.start()] + " " + what[m.end() :]
    what = re.sub(r"\b(?:(?:all the way|right|straight|completely) )?through(?: (?:it|the (?:middle|cent(?:er|re))|all of it))?\b|\b(?:in|at|through|to|into) (?:the |its )?(?:middle|cent(?:er|re))(?: of)?\b|\bau (?:milieu|centre)(?: de)?\b|[àa] travers|traversant", " ", what, flags=_I)
    dims, rest = _dims(what)
    who = ""
    if m := re.search(rf"\b(?:holes?|trous?)\b(?:.*?\b(?:in|into|on|of|dans|sur) {_WHO})?$", rest, _I):
        if (who := (m["who"] or "").strip()) and _left(who) and not re.match(rf"{_N}(?: ?mm| ?cm)?$", who, _I):
            op["who"] = who
        rest = rest[: m.start()]
    else:
        rest = re.sub(r"\b(?:holes?|trous?)\b", " ", rest, flags=_I)
    if who and "who" not in op and re.match(_N, who, _I):
        rest += " " + who
    numbers = [(value(m["n"], m["nu"]), bool(m["nu"])) for m in re.finditer(rf"\b{_q('n')}", rest, _I)]
    rest = re.sub(rf"\b{_q('n')}", " ", rest, flags=_I)
    if _left(rest) or len(numbers) > 2:
        return None
    many = re.search(r"\b(?:holes|trous)\b", what, _I) is not None
    if many and numbers and not numbers[0][1] and numbers[0][0] == int(numbers[0][0]):
        op["count"], numbers = int(numbers[0][0]), numbers[1:]
    if numbers:
        op["wide"] = numbers.pop()[0]
    if numbers:
        return None
    if dims.get("d") or dims.get("r") or dims.get("x"):
        op["wide"] = dims.get("d") or dims.get("x") or 2 * dims["r"]
    if dims.get("y"):
        op["deep"] = dims["y"]
    if "margin" in op and op.get("where") is None and op.get("count", 1) == 1:
        # "10 mm from the left edge": from that side, in the middle of it.
        side = (re.search(r"left|right|front|back|gauche|droite|devant|derri", edge, _I) or ["left"])[0].casefold()
        end = 1 if re.match(r"right|back|droite|derri", side) else 0
        op["y" if re.match(r"front|back|dev|derri", side) else "x"] = [end, op.pop("margin")]
    if op.get("where") == "corners" and op.get("count", 4) != 4 or not 0 < op.get("count", 1) <= 60:
        return None
    op.setdefault("wide", 5.0)
    return [op] if op["wide"] > 0 else None


_ROUND = re.compile(
    rf"^(?P<verb>round|fillet|soften|smooth|chamfer|bevel|arrondis|arrondir|cong[ée]|chanfreine[rz]?|biseaute[rz]?)(?: (?:off|out))?(?: (?:the|its|all(?: (?:the|its))?|every|les|ses|tous les))?(?: (?P<which>top|upper|bottom|lower|vertical|outer|outside|sharp|haut|bas|verticales?))?(?: ?(?P<what>edges?|corners?|sides?|bords?|ar[êe]tes?|coins?))?(?: (?:du )?(?P<fr>haut|bas))?"
    rf"(?: (?:of|on|de|du|sur) {_WHO})??(?:,? (?:by |with |of |to |de |[àa] |d'un rayon de |with a radius of |a radius of )?{_q('n')}(?: (?:radius|round|de rayon))?)?$",
    _I,
)
_WITH_ROUND = re.compile(rf"^(?:make|give|put|add|fais|mets|ajoute)(?: it| the| me)?(?: (?:edges|corners|bords|coins))? (?:a |an |un |some )?(?:{_q('n')} )?(?P<verb>rounded|round|chamfer(?:ed)?|fillets?|cong[ée]|chanfrein|arrondis?)(?: (?:edges?|corners?|bords|coins))?(?: (?:of |de )?{_q('m')})?(?: (?:to|on|sur|[àa]) (?:the |les |all )?(?:edges?|corners?|it|bords|coins))?$", _I)
_HOLLOW = re.compile(rf"^(?:(?:hollow|shell|empty)(?: (?P<a>.+?))?(?: out)?|make (?P<b>.+?) hollow|[ée]vide[rz]?(?: (?P<c>.+?))?|(?:rends|fais) (?P<d>.+?) creu(?:x|se)|creuse (?P<e>.+?))(?:,? (?:with|and leave|avec|leaving|to|[àa])?(?: (?:a|an|des|une?))? ?(?:walls? (?:of |that are )?|parois? de )?{_q('n')}(?: (?:thick )?(?:walls?|parois?)| thick(?:ness)?| d'[ée]paisseur)*)?$", _I)
_SETS = r"(?:make|set|change|turn|scale|resize|rends?|mets|fais|passe[rz]?|change[rz]?)"
_AXIS = r"(?P<axis>wide|width|long|length|deep|depth|high|height|tall|thick|thickness|diameter|large|largeur|longueur|long|profondeur|haut|hauteur|[ée]paisse?|[ée]paisseur|diam[èe]tre|radius|rayon)"
_SET_TO = re.compile(rf"^{_SETS} (?P<who>.+?)(?: to| at| [àa]| de| of)? {_q('n')} (?:de |d'|in )?{_AXIS}$", _I)
_SET_AXIS = re.compile(rf"^{_SETS} (?:the |its |la |sa |son |l')?{_AXIS}(?: (?:of|de|du) {_WHO})? (?:to|at|[àa]|of|de) {_q('n')}$", _I)
_BIGGER = {"taller": (2, 1), "higher": (2, 1), "thicker": (2, 1), "longer": (0, 1), "wider": (0, 1), "deeper": (1, 1), "shorter": (2, -1), "lower": (2, -1), "thinner": (2, -1), "narrower": (0, -1), "plus haut": (2, 1), "plus haute": (2, 1), "plus épais": (2, 1), "plus épaisse": (2, 1), "plus large": (0, 1), "plus long": (0, 1), "plus longue": (0, 1), "plus fin": (2, -1), "plus fine": (2, -1), "plus court": (0, -1), "plus courte": (0, -1), "plus étroit": (0, -1), "plus profond": (1, 1)}  # fmt: skip
_GROW = re.compile(rf"^{_SETS} (?P<who>.+?) (?:{_q('n')} )?(?P<how>{'|'.join(sorted(_BIGGER, key=len, reverse=True))})(?: (?:by |de )?{_q('m')})?$", _I)
_TIMES = re.compile(rf"^(?:(?:{_SETS} (?P<who>.+?) )?(?:(?P<w>twice|double|half|two times|three times|deux fois|trois fois|{_N} times|{_N} fois) (?:as |plus |the )?(?P<how>big|large|size|wide|long|high|tall|thick|small|grande?|haute?|large|longue?|petite?|[ée]paisse?)?|(?P<p>much |a (?:bit|little|lot) |un peu |beaucoup |even )?(?P<c>bigger|larger|smaller|plus grande?|plus petite?|plus gros(?:se)?))|(?:scale|resize|agrandis|double)(?: (?P<who2>.+?))?(?: (?:(?:by|to|de|par) )?(?P<n>{_N})(?: times| fois|x)?)?)$", _I)
_WAYS = {"right": (1, 0, 0), "droite": (1, 0, 0), "left": (-1, 0, 0), "gauche": (-1, 0, 0), "back": (0, 1, 0), "backwards": (0, 1, 0), "arrière": (0, 1, 0), "forward": (0, -1, 0), "forwards": (0, -1, 0), "front": (0, -1, 0), "avant": (0, -1, 0), "up": (0, 0, 1), "upwards": (0, 0, 1), "higher": (0, 0, 1), "haut": (0, 0, 1), "down": (0, 0, -1), "downwards": (0, 0, -1), "lower": (0, 0, -1), "bas": (0, 0, -1)}  # fmt: skip
_WAY = rf"(?:(?:to (?:the )?|towards? the |vers (?:la |le |l')?|[àa] |en |on )?(?P<way>{'|'.join(sorted(_WAYS, key=len, reverse=True))}))"
_MOVE = re.compile(rf"^(?:move|push|shift|slide|bring|lift|raise|lower|d[ée]place[rz]?|bouge[rz]?|monte[rz]?|descends?|pousse[rz]?|d[ée]cale[rz]?)(?: (?P<who>.+?))??(?: (?:by |de )?{_q('n')}(?: {_WAY})?| {_WAY.replace('<way>', '<way2>')}(?: (?:by |de )?{_q('m')})?)$", _I)
_PUT = re.compile(rf"^(?:move|put|place|set|bring|mets|place[rz]?|pose[rz]?|d[ée]place[rz]?) (?P<it>.+?) {_BESIDE} {_WHO}$", _I)
_TURN = re.compile(rf"^(?:rotate|turn|spin|tilt|tourne[rz]?|incline[rz]?|fais tourner|pivote[rz]?)(?: (?P<who>.+?))??(?: (?:by |de )?(?P<n>{_N}) ?(?:°|degrees?|degr[ée]s?)?)?(?: (?:on|around|about|along|autour de|sur|selon) (?:the |its |l'(?:axe )?)?(?P<axis>[xyz])(?:[ -]?axis)?)?(?: (?:to the |vers la |[àa] )?(?P<way>left|right|gauche|droite))?$", _I)
_COPY = re.compile(rf"^(?:copy|duplicate|clone|repeat|copie[rz]?|duplique[rz]?|make (?:an?other |a )?cop(?:y|ies) of|make (?P<k>{_N}) copies of|(?:make|give me|add) (?P<j>{_N}) (?:more )?(?:copies|of (?:them|those|it)))(?: (?P<who>.+?))??(?: (?P<n>{_N}|twice|once) ?(?:times|fois)?)?(?:,? (?:with |every |spaced |avec )?{_q('g')}(?: (?P<gap>between(?: them| each)?|apart|d'[ée]cart|entre(?: elles| eux| chaque)?|of space(?: between(?: them)?)?))?)?(?: (?:to the |on the |[àa] |vers (?:la |le )?)?(?P<way>right|left|back|front|droite|gauche))?$", _I)
_DELETE = re.compile(r"^(?:delete|remove|erase|get rid of|throw away|supprime[rz]?|efface[rz]?|enl[èe]ve[rz]?) (?P<who>.+)$", _I)
_CUT = re.compile(r"^(?:(?:cut|subtract|remove|take|soustrais|retire[rz]?|enl[èe]ve[rz]?) (?P<tool>.+?) (?:out of|from|off|de|du|[àa]) (?P<base>.+)|(?:cut|perce[rz]?|coupe[rz]?) (?P<base2>.+?) (?:with|using|avec) (?P<tool2>.+))$", _I)
_JOIN = re.compile(r"^(?:join|unite|fuse|merge|combine|weld|glue|assemble|fusionne[rz]?|unis|soude[rz]?|colle[rz]?|joins|r[ée]unis)(?: (?P<who>.+?))?(?: together| ensemble)?(?: (?:in)?to (?:one|a single)(?: \w+)?)?$", _I)
_PAINT = re.compile(rf"^(?:(?:make|paint|colou?r|turn|rends?|peins|colorie[rz]?|mets) (?P<who>.+?) (?:in |en )?(?P<c>{_COLOUR})(?: colou?r)?)$", _I)
_VIEW = re.compile(r"^(?:(?:show|view|see|look at|display|go to|give me|switch to|montre|affiche|vue|regarde|voir)(?: me| moi)? ?)?(?:(?:it|that|this|everything|the (?:part|thing|model|object|box)|le|la|[çc]a|tout) )?(?:(?:from |in |de |du |depuis |d'|en )?(?:the |an? |le |la |l'|une? )?)(?P<to>front|back|behind|left|right|top|above|bottom|below|under(?:neath)?|side|corner|isometric|iso|3d|angle|devant|derri[èe]re|gauche|droite|haut|dessus|dessous|bas|face|isom[ée]trique)(?: (?:view|side|vue))?$", _I)
_FIT = re.compile(r"^(?:zoom (?:to )?(?:fit|all|everything|extents?)|(?:fit|show|see|frame|affiche|montre|voir) (?:me )?(?:all(?: of it)?|everything|it all|the whole (?:thing|model|part)|tout)(?: (?:in|on|into) (?:the )?(?:view|screen))?|zoom (?P<z>in|out|avant|arri[èe]re)(?: (?:a (?:bit|little)|more|un peu))?|(?:zoom|focus) (?:on|in on|sur) (?P<who>.+)|recentre)$", _I)
_EXPORT = re.compile(r"^(?:export|save|exporte[rz]?|enregistre[rz]?|sauvegarde[rz]?|make|prepare|get)(?: (?P<who>.+?))??(?: (?:as|to|in|into|for|en|pour|au format)(?: an?| the| l'| la| une?)? ?(?P<kind>stl|step|stp|3mf|3d[- ]?print(?:ing|er)?|print(?:ing|er)?|(?:l')?impression(?: 3d)?|(?:l')?imprimante(?: 3d)?|imprimer))(?: file| fichier)?(?:,? (?:called|named|as|sous le nom(?: de)?|appel[ée]e?) (?P<name>.+))?$", _I)
_SAVE = re.compile(r"^(?:save|enregistre[rz]?|sauvegarde[rz]?)(?: (?:it|this|that|the (?:drawing|file|model|part|project|document)|my (?:work|drawing)|le (?:dessin|fichier|projet)|la pi[èe]ce|[çc]a))?(?: (?:as|called|under(?: the name)?|sous(?: le nom(?: de)?)?) (?P<name>.+))?$", _I)
_RENAME = re.compile(r"^(?:rename|call|name|renomme[rz]?|appelle[rz]?)(?: (?P<who>it|this|that|le|la|.+?(?= (?:to|as|en) )|(?:the|my) \w+))? (?:to |as |en )?(?P<name>[\w -]{2,30})$", _I)
_HIDE = re.compile(r"^(?P<verb>hide|show|unhide|cache[rz]?|montre[rz]?|affiche[rz]?) (?P<who>.+)$", _I)
_SELECT = re.compile(r"^(?:select|s[ée]lectionne[rz]?) (?P<who>.+)$", _I)
_STILL = re.compile(
    r"^(?:(?:but |and )?i (?:can |do )?still see (?P<a>[\w' -]{2,30}?)(?:[\s,]+(?:so|it|and|on|in|there|you|because)\b.*)?|(?:but |and )?(?P<b>[\w' -]{2,30}?) (?:is still (?:there|here|visible|in the drawing)|(?:was|is|has) (?:not|n't) (?:been )?(?:deleted|gone|removed))\b.*"
    r"|(?:mais )?je vois (?:encore|toujours) (?P<c>[\w' -]{2,30}?)(?:[\s,]+(?:donc|il|elle|et)\b.*)?)$",
    _I,
)
_CLEAR = re.compile(r"^(?:make|turn|rends?) (?P<who>.+?) (?P<c>transparent|see[- ]through|solid|opaque|transparente)(?: again)?$", _I)
_NEW = re.compile(r"^(?:(?:make|create|open|start|new|cr[ée]e|ouvre|commence)(?: me)? ?(?:a |an |un |une )?(?:new |blank |empty |another |nouve(?:au|lle) )?(?:free ?cad )?(?:drawing|document|part file|design|project|dessin|projet)|(?:start|begin|open|commence)(?: with)? (?:a |an |une? )?(?:new|nouvelle) (?:part|model|pi[èe]ce|one))$", _I)
_ASKS = re.compile(
    r"^(?:how much (?:plastic|filament|material|pla|petg|abs) (?:does|do|will|would|is) (?:it|this|that|the [\w ]+?|my [\w ]+?)(?: (?:need|take|use|cost|be))?|combien de (?:plastique|filament).+|(?:is|are|can) (?:it|this|that|the [\w ]+?) (?:printable|be (?:3d[- ])?printed|too big (?:for (?:the|my) printer|to print))|(?:can i|could i|will it|does it) (?:3d[- ])?(?:print (?:it|this|that)|fit (?:on|in) (?:the|my) printer)|how (?:big|large|wide|long|high|tall|thick|heavy|deep|many)\b.*|what(?:'s| is| are) (?:the |its |their )?(?:size|sizes|dimensions?|measurements?|volume|weight|height|width|length)\b.*|(?:what|how much) (?:does|do|will|would) .+ weigh\b.*|what (?:is|are|do i have|have i|things? (?:is|are)) (?:in|on|there)?.*(?:drawing|here|there|scene|document)"
    r"|(?:combien (?:[çc]a |il |elle )?(?:p[èe]se|mesure|y a[- ]t[- ]il|de)\b.*|quel(?:le)?s? (?:est|sont) (?:la |le |les |sa |son |ses )?(?:taille|dimensions?|volume|poids|hauteur|largeur|longueur)\b.*))$",
    _I,
)
_UNDO = re.compile(r"^(?:undo|undo (?:it|that|this|the last (?:one|thing|change|step))|take (?:it|that) back|(?:bring|put|get) (?:it|that|them) back|annule(?: [çc]a)?|remets?[- ](?:le|la|les)|(?P<redo>redo(?: (?:it|that))?|refais(?:-le| [çc]a)?|r[ée]tablis))(?: (?P<n>\d+|twice|two|three) ?(?:times|steps|fois)?)?$", _I)
_FIRST = re.compile(r"(?:[\s,]+(?:and then|then|and|puis|et puis|et)[\s,]+)|(?:[,;.]\s+)", _I)


def _axis(word: str, kind: str = "") -> int | str:
    w = word.casefold()
    if re.match(r"diam", w):
        return "d"
    if w in ("radius", "rayon"):
        return "r"
    return 2 if re.match(r"high|height|tall|thick|haut|[ée]pais", w) else 1 if re.match(r"deep|depth|profond", w) else 0


def _to_axis(word: str, n: float) -> dict:
    axis = _axis(word)
    if axis in ("d", "r"):
        n = n if axis == "d" else 2 * n
        return {"size": [n, n, None]}
    return {"size": [n if axis == i else None for i in range(3)], "round": axis == 0 or axis == 1}


# Sketches, pads and pockets: FreeCAD's own way of working (in_freecad.py, steps).
_STEP_KINDS = {
    "sketch": r"sketch(?:es)?|esquisses?|scotch|skech|sketched", "pad": r"pads?|protrusions?|extrusions?|extru[ds]e|path|pat", "pocket": r"pockets?|poches?|cavit(?:y|[ée]s?)|cut-?outs?|pocked", "fillet": r"fillets?|filets?|cong[ée]s?|rounding|filled|fillits?",
    "chamfer": r"chamfers?|chanfreins?|bevels?", "shell": r"shell|thickness", "revolution": r"revolutions?|r[ée]volutions?", "groove": r"grooves?|gorges?", "pattern": r"patterns?", "mirror": r"mirror(?:ed)?(?: copy)?",
}  # fmt: skip
_STEP_WORD = "|".join(f"(?P<{k}>{v})" for k, v in _STEP_KINDS.items())
_STEP = re.compile(rf"^(?:(?:the|this|that|my|its|all|every|last|latest|first|second|third|current|selected|tous les|toutes les|le|la|les|ce|cette|mon|ma|l'|derni[èe]re?) ?)*(?:(?P<at>first|second|third|last) )?(?:{_STEP_WORD})(?: (?P<n>\d{{1,3}}|one|two|three|four|five))?$", _I)
_S = r"(?:(?:the|this|that|my|la|le|cette|cet|l'|ce) ?)?(?:current |last |selected |open )?(?:sketch|esquisse|scotch|it|this|that|la|le|[çc]a|circle|square|rectangle|shape|drawing|outline|profile|face|cercle|carr[ée]|forme|contour)"
_FAR = rf"(?:(?:,? (?:up |out )?(?:by |to |of |for |de |sur |[àa] )?{_q('n')}(?: (?:high|deep|tall|thick|up|down|de haut|de profondeur|de profond))?))"
_PAD = re.compile(rf"^(?:pad|pat|extrude|extrudes?r?|extrud[ée]z?|pull(?: up)?|make (?:a |an )?(?:pad|extrusion)(?: (?:of|from|with|out of))?|(?:fais|cr[ée]e) une (?:extrusion|protrusion)(?: de)?)(?: (?P<s>{_S}))?(?: up| out)?(?P<both>,? (?:to |on |in )?both (?:sides|ways|directions))?{_FAR}?(?P<both2>,? (?:to |on |in )?both (?:sides|ways|directions))?$", _I)
_POCKET = re.compile(
    rf"^(?:pocket|(?:make|cut|create|do) (?:a |an )?(?:pocket|cavity)(?: (?:of|from|with|out of|in it))?|cut out|(?:fais|cr[ée]e) une (?:poche|cavit[ée])(?: (?:de|avec))?|cut(?= (?:the |this |that |my )?(?:sketch|circle|outline|profile)\b))(?: (?P<s>{_S}))?(?: out| in)?(?P<all>,? (?:(?:all the way |right |straight |completely )?through(?: (?:it|all|the (?:part|body|whole thing)|everything))?|[àa] travers(?: tout)?))?{_FAR}?$",
    _I,
)
_NEW_SKETCH = re.compile(
    r"^(?:(?:make|create|start|add|open|new|begin|cr[ée]e|commence|ajoute|fais|nouvelle)(?: me)? ?(?:a |an |une )?(?:new |blank |empty |another |nouvelle )?(?:sketch|esquisse|scotch)|sketch)(?: (?:on|onto|at|sur)(?: (?:the|its|this|that|le|la|son|ce|cette))? ?(?P<on>top(?: (?:face|side|of (?:it|this|that|the \w+)))?|dessus|selected face|face(?: s[ée]lectionn[ée]e)?|floor|ground|sol|(?P<plane>x ?y|x ?z|y ?z)(?: (?:plane|plan))?|front(?: plane)?|side(?: plane)?|(?:plan )?(?P<plane2>x ?y|x ?z|y ?z)|part|box|body|it))?$",
    _I,
)
_EDIT_SKETCH = re.compile(r"^(?:(?:edit|open|change|modify|go (?:back )?(?:in)?to|[ée]dite[rz]?|ouvre|modifie[rz]?) (?P<s>(?:the |this |that |my |last |first |second |third |l'|la |cette )*(?:sketch|esquisse|scotch)(?: \w+)?))$", _I)
_PRESS = re.compile(
    r"^(?:(?:press|click|hit|push|appuie sur|clique(?: sur)?) (?:on )?(?:the )?(?P<b>ok|okay|o\.k\.|close|cancel|annuler|fermer)(?: button)?|(?:close|finish|leave|exit|quit|end|stop|get out of|i'm done with|i am done with|ferme|quitte|termine|finis|sors de) (?:editing )?(?:the |this |that |my |l'|la |cette )?(?:sketch|esquisse|scotch|task(?: panel)?|task window)|(?:accept|confirm|valide)(?: (?:it|this|that|[çc]a))?)$",
    _I,
)
_THING = "part|model|body|edges?|lines?|faces?|tree|icon|box|cylinder|constraints?|dimensions?|drawing|" + "|".join(_STEP_KINDS.values())
_WRONG = re.compile(
    rf"^(?:(?:why|how come) (?:is|are|does|do|did|can't|cannot|won't|can) (?:it|this|that|i|everything|there|(?:the|my|this|that) (?:last |little |whole )?(?:{_THING}))\b.*\b(?:red|broken|wrong|fail\w*|work\w*|error|errors|invalid|orange|pad|extrude|pocket|close|closed)\b.*|what(?:'s| is| does)(?: the)? (?:wrong|problem|error|matter|this error|that error|the error)(?: mean| here| now| with (?:it|this|that|(?:the |my |this |that )?(?:{_THING}))(?: \w+)?)?|(?:is|are) (?:the |my |this |that )?(?:sketch|part|model|body|everything|it) (?:closed|okay|ok|fine|valid|broken|right|all right)|(?:check|fix|repair) (?:the |my |this )?(?:sketch|part|model|errors?)|(?:where|what) (?:is|are) the (?:gaps?|holes? in the sketch|errors?|problems?)|pourquoi (?:c'est|est-ce|[çc]a|il|elle|l'esquisse)\b.*|(?:quel est le|c'est quoi le|qu'est-ce qui) (?:probl[èe]me|cloche|va pas)\b.*)$",
    _I,
)
_CHOSEN = re.compile(r"^(?:what(?:'s| is| do i have| have i(?: got)?) (?:selected|chosen)|what did i (?:select|choose)|qu'est-ce qui est s[ée]lectionn[ée])(?: (?:here|now|right now))?$", _I)
_STEP_IS = re.compile(rf"^(?:the |la |le )?{_AXIS.replace('<axis>', '<ax>')} (?:of|de|du) (?P<who>.+?) (?:should be|must be|has to be|needs to be|shall be|is|becomes|doit (?:[êe]tre|faire)|fait) {_q('n')}(?: now)?$", _I)
_STEP_TO = re.compile(rf"^{_SETS} (?P<who>(?:the |my |this |that |last |le |la |l')*(?:{_STEP_WORD})(?: \d{{1,3}})?)(?: to| at| [àa]| de| of)? {_q('n')}$", _I)
_PERCENT = re.compile(rf"^(?:make|rends?) (?P<who>.+?) (?P<n>{_N}) ?(?:%|percent|per cent|pour ?cent) (?:(?P<up>bigger|larger|plus grande?)|smaller|plus petite?|(?P<of>of (?:its|the) size))$", _I)
_IN_SKETCH = re.compile(r"^(?P<what>.+?) (?:in|into|inside|on|onto|to|dans|sur) (?:(?:the|this|that|my|la|cette|l') ?)?(?:current |open |last )?(?:sketch|esquisse|scotch)(?P<tail>[\s,]+(?:of |with |de |avec )?[^,]*\d[^,]*)?$", _I)
_SCALE = re.compile(rf"^(?:scale|resize|shrink|enlarge|redimensionne[rz]?|agrandis|r[ée]duis)(?: (?P<who>.+?))?(?: (?:to|by|down to|up to|[àa]|de))? (?P<n>{_N}) ?(?:%|percent|per cent|pour ?cent)(?: (?:bigger|smaller|of (?:its|the) size))?$", _I)
_SLOT = re.compile(rf"^(?:cut|make|drill|mill|put|add|fais|perce)(?: me)? (?:a |an |une |un )?(?:slot|slit|groove|fente|rainure)(?: of)? {_q('a')} (?:by|x|on|times|sur|par) {_q('b')}(?:,? (?:(?P<deep>{_N})(?: ?mm)? (?:deep|de profondeur)))?(?: (?:through|in|into|on|at|dans|sur|[àa] travers)(?: (?:it|the .+|le .+|la .+))?)?$", _I)


def step_kind(words: str) -> tuple[str, str] | None:
    """“The last pocket”: which kind of step, and which one of them."""
    m = _STEP.match(" ".join(words.split()))
    if m is None:
        return None
    n = m["n"] or next((w for w in ("first", "second", "third") if re.search(rf"\b{w}\b", words, _I)), "")
    if not n and (d := re.fullmatch(r"\D+?(\d{1,3})", words.strip())):
        n = d[1]
    return next(k for k in _STEP_KINDS if m[k]), str({"first": 1, "second": 2, "third": 3, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}.get(n.casefold(), n))


def _steps_of(said: str) -> list[dict] | None:
    """What is said about sketches and what is made of them."""
    if m := _PRESS.match(said):
        return [{"do": "press", "button": "cancel" if re.match(r"cancel|annul", m["b"] or "", _I) else "ok"}]
    if m := _NEW_SKETCH.match(said):
        on = (m["on"] or "").casefold()
        plane = re.sub(r"\W", "", m["plane"] or m["plane2"] or "").casefold()
        return [{"do": "sketch", "on": plane or ("top" if re.match(r"top|dessus|part|box|body|it", on) else "xz" if on.startswith("front") else "yz" if on.startswith("side") else "xy" if re.match(r"floor|ground|sol", on) else "")}]
    if m := _EDIT_SKETCH.match(said):
        return [{"do": "edit", "step": m["s"]}]
    if m := _PAD.match(said):
        if not (m["s"] or m["n"] or re.search(r"\bpad|extru|protru", said, _I)):
            return None
        return [{"do": "pad", "step": m["s"] or "", "by": value(m["n"], m["nu"]) if m["n"] else 10.0, **({"both": True} if m["both"] or m["both2"] else {})}]
    if m := _POCKET.match(said):
        return [{"do": "pocket", "step": m["s"] or "", **({"by": value(m["n"], m["nu"])} if m["n"] and not m["all"] else {})}]
    if m := _SLOT.match(said):
        a, b = sorted((value(m["a"], m["au"]), value(m["b"], m["bu"])), reverse=True)
        return [{"do": "slot", "size": [a, b], **({"by": value(m["deep"])} if m["deep"] else {})}]
    if m := _STEP_IS.match(said):
        return [{"do": "set", "who": m["who"], **_to_axis(m["ax"], value(m["n"], m["nu"]))}]
    if m := _STEP_TO.match(said):
        n = value(m["n"], m["nu"])
        return [{"do": "set", "who": m["who"], "size": [None, None, n], **({"else": {"do": "round", "by": n, "edges": "all", **({"flat": True} if m["chamfer"] else {})}} if m["fillet"] or m["chamfer"] else {})}]
    if (m := _IN_SKETCH.match(said)) and (add := _ADD.match(m["what"] + (m["tail"] or ""))) and re.search(rf"\b{_FLAT}\b", add["what"], _I) and (ops := _add(add["what"])):
        return [{"do": "draw", "in": "sketch", "kind": "circle" if ops[0]["kind"] == "cylinder" else "rectangle", "size": ops[0]["size"][:2]}]
    if m := _PERCENT.match(said):
        n = value(m["n"]) / 100
        return [{"do": "set", "who": m["who"], "times": round(1 + n if m["up"] else n if m["of"] else 1 - n, 4)}] if m["up"] or 0 < n < 1 else None
    if m := _SCALE.match(said):
        n = value(m["n"]) / 100
        n = 1 + n if re.search(r"bigger$", said, _I) or re.match(r"enlarge(?!.* to )", said, _I) and n < 1 else 1 - n if re.search(r"smaller$", said, _I) else n
        return [{"do": "set", "who": m["who"] or "it", "times": round(n, 4)}] if 0 < n <= 100 else None
    return None


def step_named(words: str, look: dict, want: str = "") -> dict:
    """The one that is meant: named, selected, open, or made last."""
    rows = look.get("steps") or []
    kind, n = step_kind(words) or (want, "")
    if want and kind != want:
        kind, n = want, ""
    if (not step_kind(words) or re.search(r"\d", words)) and (exact := [r for r in rows if r["name"].casefold() == re.sub(r"^(?:the|my|this) ", "", words.casefold()) and (not want or r["kind"] == want)]):
        return exact[0]
    mine = [r for r in rows if r["kind"] == kind]
    if not mine:
        raise InstantError(f"There is no {kind} in the drawing yet." + (" Say “make a new sketch” and draw the shape first." if kind == "sketch" else ""))
    if n:
        if int(n) > len(mine):
            raise InstantError(f"There {'is' if len(mine) == 1 else 'are'} only {len(mine)}: {_and([r['name'] for r in mine[:6]])}.")
        return mine[int(n) - 1]
    if hit := [r for r in mine if r.get("edited")] or [r for r in mine if r.get("selected")]:
        return hit[-1]
    if want == "sketch" and (fresh := [r for r in mine if not r.get("used") and not r.get("empty")]):
        return fresh[-1]  # the one nothing is made of yet
    return mine[-1]


_NUMBER_OF = {"pad": "high", "pocket": "deep", "fillet": "round", "chamfer": "wide", "hole": "wide", "shell": "thick"}


def _settle_steps(op: dict, look: dict) -> dict | None:
    """“The pad” is one of FreeCAD's steps, not a part: then it is that
    one's number that changes. None: it is about a part."""
    did, who = op["do"], op.get("who")
    rows = look.get("steps") or []
    if did in ("pad", "pocket"):
        return {**op, "step": step_named(op.get("step") or "", look, "sketch")["name"]}
    if did == "edit":
        return {**op, "step": step_named(op["step"], look, "sketch")["name"]}
    if did == "draw" and "in" in op:
        now = next((r for r in reversed(rows) if r["kind"] == "sketch" and (r.get("edited") or r.get("selected"))), None) or next((r for r in reversed(rows) if r["kind"] == "sketch" and not r.get("used")), None)
        return {**{k: v for k, v in op.items() if k != "in"}, **({"step": now["name"]} if now else {})}
    if did in ("sketch", "press", "draw", "slot"):
        return op
    if did == "add" and op.get("flat") and (now := next((r for r in rows if r.get("edited")), None)):
        # A sketch is open: "draw a 20 mm circle" belongs in it.
        return {"do": "draw", "step": now["name"], "kind": "circle" if op["kind"] == "cylinder" else "rectangle", "size": op["size"][:2]}
    if other := op.get("else"):  # "make the fillet 3 mm": FreeCAD's own, or the edges Apollo rounds
        if not any(r["kind"] == step_kind(str(who))[0] for r in rows):
            return settle(other, look)
    if who and re.fullmatch(r"(?:it|this|that|le|la|[çc]a)", str(who), _I) and did in ("set", "delete") and _last and not any(r.get("selected") for r in look.get("objects") or []):
        # "Make it 3 higher", right after the pad: the pad.
        if (row := next((r for r in rows if r["name"] == _last[-1] and "value" in r), None)) and not any(r["name"] == _last[-1] for r in look.get("objects") or []):
            if did == "delete" and not row.get("edited") or op.get("times") or any((op.get(k) or [None] * 3)[2] or row["kind"] == "pocket" and (op.get(k) or [None] * 3)[1] for k in ("size", "grow")):
                who = row["name"]
                rows = look["steps"] = [row]
    if not isinstance(who, str) or (kind := step_kind(who)) is None or any(r["name"].casefold() == re.sub(r"^(?:the|my) ", "", who.casefold()) for r in look.get("objects") or []) and not any(r["kind"] == kind[0] for r in rows):
        return None
    if not any(r["kind"] == kind[0] for r in rows) and kind[0] not in ("sketch", "pad", "pocket"):
        return None  # Apollo's own rounding is no step, and is told so further on
    if did in ("delete", "show", "select"):
        many = re.search(r"\b(?:sketches|esquisses|pads|pockets|fillets|chamfers|poches)\b", who, _I) and not kind[1]
        names = [r["name"] for r in rows if r["kind"] == kind[0]] if many else []
        names = names or [step_named(who, look)["name"]]
        return {"do": {"delete": "unstep", "show": "hide", "select": "pick"}[did], "steps": names, **({"hide": True} if op.get("hide") else {})}
    if did == "set":
        row = step_named(who, look)
        out: dict = {"do": "step", "step": row["name"], "kind": row["kind"], "was": row.get("value")}
        if "value" not in row:
            raise InstantError(f"“{row['name']}” has no height of its own. Pad it first, or tell me the size of what is in it.")
        for key, to in (("size", "to"), ("grow", "grow")):
            if op.get(key) and (n := next((v for v in op[key] if v), None)):
                return {**out, to: n}
        if t := op.get("times"):
            return {**out, "times": next((v for v in t if v != 1), 1) if isinstance(t, list) else t}
    return None


def _why(row: dict) -> str:
    bad, name = row["wrong"], row["name"]
    if bad["why"] == "open":
        x, y = bad["which"][0]
        return f"“{name}” is not closed: {bad['count']} ends of lines are loose, the first at {_mm(x)}, {_mm(y)}. Drag the ends onto each other until the dot is one."
    if bad["why"] == "conflict":
        return f"In “{name}” some constraints contradict each other: number {_and([str(n) for n in bad['which']])}. Delete one of them."
    if bad["why"] == "double":
        return f"In “{name}” a constraint says what is fixed already: number {_and([str(n) for n in bad['which']])}. Delete it."
    if bad["why"] == "nothing":
        return f"“{name}” makes nothing: its sketch is probably not closed, or empty."
    return f"“{name}” could not be calculated. FreeCAD says: {bad.get('text') or 'an error'}."


def problems(look: dict) -> str:
    rows = look.get("steps") or []
    bad = [r for r in rows if r.get("wrong")]
    if bad:
        return " ".join(_why(r) for r in bad[:2]) + (f" There are {len(bad) - 2} more." if len(bad) > 2 else "")
    if not rows and not look.get("objects"):
        return "There is nothing in the drawing yet."
    if empty := [r["name"] for r in rows if r.get("empty")]:
        return f"I find no mistake, but “{empty[-1]}” is empty: nothing is drawn in it."
    return "I find no mistake in it: everything is closed and calculated."


def chosen(look: dict) -> str:
    names = [r["name"] for r in [*(look.get("objects") or []), *(look.get("steps") or [])] if r.get("selected")]
    return f"{_and([f'“{n}”' for n in dict.fromkeys(names)])} {'is' if len(set(names)) == 1 else 'are'} selected." if names else "Nothing is selected."


# Help, from FreeCAD itself: its own list of commands says where a thing is,
# what it does and its keys, in the version and the language that is there.
_TOOL = r"(?P<x>[\w' /-]{2,40}?)"
_WHERE = re.compile(rf"^(?:where(?:'s| is| are| do i find| can i find| do i get)|show me where|how do i (?:find|get to)|o[ùu] (?:est|sont|se trouve(?:nt)?|je trouve)|je trouve o[ùu]) (?:the |a |an |my |le |la |les |l')?{_TOOL}(?: (?P<k>tool|button|command|constraint|menu|function|feature|option|outil|bouton|commande|contrainte|fonction))?(?: (?:is|in the menus?|est))?$", _I)
_KEYS_OF = re.compile(rf"^(?:what(?:'s| is) the (?:shortcut|key|hotkey|keyboard shortcut) (?:for|of|to)|(?:which|what) keys? (?:is|for|do i press (?:for|to))|quel(?:le)? est (?:le raccourci|la touche) (?:de|du|pour)) (?:the |a |le |la |l')?{_TOOL}(?: (?:tool|button|command|constraint))?$", _I)
_DOES = re.compile(rf"^(?:what does (?:the |a |an )?{_TOOL.replace('<x>', '<a>')}(?: (?:tool|button|command|constraint|do|mean|feature))+|what(?:'s| is| are) (?:the |a |an )?{_TOOL.replace('<x>', '<b>')}(?: (?:tool|button|command|constraint|feature)| for| used for)|[àa] quoi sert (?:le |la |l')?{_TOOL.replace('<x>', '<c>')}|que fait (?:le |la |l')?{_TOOL.replace('<x>', '<d>')})$", _I)
_USE = re.compile(rf"^(?:(?:use|take|start|activate|run|pick|choose|select|give me|get|utilise|prends|lance|active) (?:the |a |le |la |l')?{_TOOL.replace('<x>', '<a>')} (?:tool|command|constraint|outil|commande|contrainte)|(?:add|put|make|set|ajoute|mets) (?:a |an |the |une? )?{_TOOL.replace('<x>', '<b>')} (?P<c>constraint|dimension|contrainte)|(?P<t>toggle (?:the )?(?:construction(?: geometry| mode)?|visibility|transparency|axis cross)))$", _I)
_HOW = re.compile(r"^(?:(?:how (?:do|can|would|should|could) (?:i|you|we|one)|how to|what(?:'s| is) the (?:best )?way to|what do i (?:do|click|press|need) to|show me how to|tell me how to|explain (?:to me )?how to|teach me (?:how )?to|comment (?:je |on |est-ce qu'on |est-ce que je |tu |faire (?:pour )?)?(?:peux |peut |fait |fais )?)\b(?P<x>.+)|(?:what(?:'s| is) the difference between|quelle est la diff[ée]rence entre) (?P<d>.+))$", _I)
# In whose words people ask for what FreeCAD calls otherwise.
_CALLED = {
    "extrude": "pad", "extrusion": "pad", "pull": "pad", "cut": "pocket", "cut out": "pocket", "round": "fillet", "rounded edge": "fillet", "round edges": "fillet", "bevel": "chamfer", "hollow": "thickness", "shell": "thickness", "coque": "thickness",
    "circle": "circle from center", "arc": "arc from center", "union": "union", "join": "union", "subtract": "cut", "coincident": "coincident constraint", "parallel": "parallel constraint", "perpendicular": "perpendicular constraint", "tangent": "tangent/collinear constraint", "equal": "equal constraint",
    "horizontal": "horizontal constraint", "vertical": "vertical constraint", "symmetric": "symmetric constraint", "symmetry": "symmetric constraint", "block": "block constraint", "radius": "radius dimension", "diameter": "diameter dimension", "angle": "angle dimension", "distance": "distance dimension", "length": "dimension",
    "horizontal distance": "horizontal dimension", "vertical distance": "vertical dimension", "trim": "trim edge", "extend": "extend edge", "split": "split edge", "construction": "toggle construction geometry", "construction geometry": "toggle construction geometry", "construction line": "toggle construction geometry",
    "external geometry": "external projection", "array": "linear pattern", "pattern": "linear pattern", "circular pattern": "polar pattern", "repeat": "linear pattern", "mirror": "mirror", "revolve": "revolve", "lathe": "revolve", "sweep": "additive pipe", "loft": "additive loft", "helix": "additive helix", "thread": "hole", "screw hole": "hole",
    "gear": "involute gear", "body": "new body", "sketch": "new sketch", "measure": "measure", "ruler": "measure", "color": "appearance", "colour": "appearance", "export": "export", "stl": "export", "import": "import", "undo": "undo", "wireframe": "3 wireframe", "poche": "pocket", "protrusion": "pad", "congé": "fillet", "chanfrein": "chamfer",
    "esquisse": "new sketch", "perçage": "hole", "cotation": "dimension", "mesure": "measure", "couleur": "appearance", "couper": "pocket", "miroir": "mirror", "révolution": "revolve", "addon manager": "addon manager", "settings": "preferences", "options": "preferences", "axis": "toggle axis cross", "transparency": "toggle transparency",
}  # fmt: skip


def tool_named(words: str, rows: list[dict], kind: str = "") -> dict | None:
    """The command that is meant, or None. One that can be used now is meant
    before one of the same name elsewhere."""
    from . import sight

    said = " ".join(re.sub(r"\b(?:the|a|an|my|tool|button|command|view|mode|le|la|les|une?)\b", " ", words.casefold()).split()).strip(" .?!'")
    if not said:
        return None
    wanted = [w for w in ((f"{said} {kind}" if kind in ("constraint", "dimension") else ""), _CALLED.get(said, ""), said) if w]
    plain = lambda t: re.sub(r"^\d ", "", t.casefold())  # noqa: E731
    french = [r for r in rows if r.get("en") and r["en"] != r["path"][-1]]  # its window is not in English
    if french and (hit := [r for r in rows if plain(r["path"][-1]) == said]):
        return max(hit, key=lambda r: (bool(r["on"]), len(r["path"])))
    if french and (own := tool_named(words, [{"path": [r["en"]], "on": r["on"], "row": r} for r in rows if r.get("en")], kind)) is not None:
        return own["row"]
    for w in wanted:
        if hit := [r for r in rows if plain(r["path"][-1]) in (w, w.removesuffix("s")) or r["path"][-1].casefold() == w]:
            return max(hit, key=lambda r: (bool(r["on"]), len(r["path"])))
    for w in wanted:
        if hit := [r for r in rows if w in plain(r["path"][-1]).split("/") or re.search(rf"\b{re.escape(w)}\b", plain(r["path"][-1]))]:
            return max(hit, key=lambda r: (bool(r["on"]), -len(r["path"][-1])))
    if len(said) < 4:
        return None
    best = max(rows, key=lambda r: sight.likeness(said, plain(r["path"][-1])), default=None)
    return best if best is not None and sight.likeness(said, plain(best["path"][-1])) >= 0.8 else None


def _in_menu(row: dict) -> str:
    if len(row["path"]) > 1:
        where = f"in the menu {row['path'][0]}" + (f", under {', then '.join(row['path'][1:-1])}" if len(row["path"]) > 2 else "")
    else:
        where = {"Sketcher": "in the menu Sketch, once a sketch is open", "PartDesign": "in the Part Design workbench", "Part": "in the Part workbench", "Mesh": "in the Mesh workbench"}.get(row.get("in", ""), "in another workbench")
    keys = row["keys"].replace(", ", " then ").replace("+", " + ")
    return where + (f". Its keys: {keys}" if keys else "")


def _tip(row: dict) -> str:
    name = row["path"][-1]
    tip = re.sub(r"\s*\b(?:Sketcher|PartDesign|Part|Std|Mesh|Draft)_\w+$", "", re.sub(rf"^{re.escape(name)}(?![a-z])", "", row["tip"]).strip())
    tip = re.sub(r"^\((?:[^()]{1,16})\)\s*", "", tip).strip(" :.-")
    tip = re.split(r"(?<=[.!])\s", tip)[0].strip(" .")
    return tip if len(tip) > 8 and tip.casefold() != name.casefold() else ""


_HELPER = """You help someone who uses FreeCAD {version} and is new to it. Answer in one to three short sentences, at most 55 words, in plain words that can be read out loud: which commands to use, in which order, and what to select first. Use only commands from the list below, with exactly these names; if none fits, say so. No lists, no headings. Answer in the language of the question.

FreeCAD's commands (menu > command: what FreeCAD says about it):
{commands}

In the drawing now: {drawing}"""


def _fitting(text: str, rows: list[dict], most: int = 34) -> list[dict]:
    """The commands a question may be about, the likely ones first."""
    said = re.sub(r"[^\w ]", " ", text.casefold())
    words = {w.removesuffix("s") for w in said.split() if len(w) > 2} - {"how", "the", "make", "can", "you", "want", "what", "does", "this", "that", "with", "from", "into", "for", "and", "une", "faire", "comment", "les", "des", "pour"}
    names = {n for w, n in _CALLED.items() if re.search(rf"\b{re.escape(w)}", said)}
    always = {"new body", "new sketch", "leave sketch", "pad", "pocket", "dimension", "fillet", "validate sketch"}

    def score(r):
        name, tip = r["path"][-1].casefold(), r["tip"].casefold()
        return 6 * (name in names) + 3 * sum(w in name for w in words) + sum(w in tip for w in words) + 2 * (name in always)

    ranked = sorted(rows, key=score, reverse=True)
    return [r for r in ranked if score(r) > 0][:most]


@functools.cache
def ways() -> list[tuple[re.Pattern, str, str]]:
    """freecad_help.md: the usual ways, each looked up in FreeCAD itself."""
    out = []
    for line in Path(__file__).with_name("freecad_help.md").read_text("utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            words, way, *say = (p.strip() for p in line.split(" | "))
            out.append((re.compile(words, _I), way.removesuffix(" |").strip(), say[0].strip() if say else ""))
    return out


def way(text: str) -> tuple[str, str] | None:
    said = _plain(text)
    return next(((told, say) for words, told, say in ways() if words.search(said)), None)


_FRENCH = re.compile(r"^(?:comment|o[ùu]|quel|quelle|pourquoi|qu'est|c'est|est-ce|[àa] quoi|que |je |montre|explique)", _I)


# "Part Design > Subtractive Features > Pocket", also in the middle of a sentence.
_WORD_ = r"(?:[A-Z][\w/-]*|\d[\w]*)"
_PATH = re.compile(rf"{_WORD_}(?: (?:{_WORD_}|to|by|per|and)(?= |$|[.,:;)\"”]))*(?: > {_WORD_}(?: (?:{_WORD_}|(?:to|by|per|and|From|from)(?= [A-Z])))*)+")


async def _in_french(session, told: str) -> str:
    """The names of the commands stay what is on the screen: the model made
    “Gouffre” of Pocket. Without them all it is told in English."""
    from . import lesson

    names = list(dict.fromkeys([*_PATH.findall(told), *re.findall(r"\b(?:Ctrl|Delete|Standard|Find|Close)\b", told)]))
    put = told
    for i, name in enumerate(names):
        put = put.replace(name, f"[{i}]")
    put = await lesson._model(session, "Translate into French that is spoken to a beginner (vous). [0], [1] and so on stand for names: keep each of them as it is, in its place. Only the translation.", put, 160)
    put = " ".join(put.split())
    if not put or any(f"[{i}]" not in put for i in range(len(names))):
        return told
    for i, name in enumerate(names):
        put = put.replace(f"[{i}]", name)
    return put


def true_names(told: str, rows: list[dict]) -> str:
    """Without the sentences that name a command FreeCAD does not have."""
    there = {" > ".join(r["path"]).casefold() for r in rows} | {r["path"][-1].casefold() for r in rows}
    ends = {" > ".join(r["path"][i:]).casefold() for r in rows for i in range(len(r["path"]))} | there

    def known(path: str) -> bool:
        path = re.sub(r"\b(?:Sketcher|PartDesign|Part|Std|Mesh) workbench > ", "", path).casefold()
        words = path.split(" ")
        return any(" ".join(words[k:]) in ends for k in range(min(4, len(words)))) or path.rsplit(" > ", 1)[-1] in there and path.count(" > ") < 2

    return " ".join(s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9“\"])", told) if all(known(p) for p in re.findall(r"[A-Z][\w ]*? workbench > [A-Z][\w -]*\w|" + _PATH.pattern, s)))


_VERB = re.compile(r"^(?:Choose|Open|Press|Take|Click|Use|Pick|Turn on|Then) (?=[A-Z])")


def _here_called(told: str, rows: list[dict]) -> str:
    """The menus of a written way as they stand on a screen in French."""
    if not any(r.get("en") and r["en"] != r["path"][-1] for r in rows):
        return told

    def there(m: re.Match) -> str:
        verb = _VERB.match(m[0])
        said = m[0][verb.end() :].split(" > ") if verb else m[0].split(" > ")
        row = next((r for r in rows if len(r["path"]) == len(said) and r.get("en") == said[-1]), None)
        return (verb[0] if verb else "") + " > ".join(row["path"]) if row is not None else m[0]

    return _PATH.sub(there, told)


async def helped(session, text: str, look: dict, rows: list[dict]) -> str:
    from . import lesson

    if (known := way(text)) is not None:
        told, say = _here_called(known[0], rows), known[1]
        if _FRENCH.match(text.strip()):
            return await _in_french(session, told) + (f" Ou dites “{say}”, et je le fais." if say else "")
        return told + (f" Or say “{say}” and I do it." if say else "")
    shown = "\n".join(f"{' > '.join(r['path']) if len(r['path']) > 1 else r.get('in', '') + ' workbench > ' + r['path'][0]}{': ' + _tip(r) if _tip(r) else ''}" for r in _fitting(text, rows))
    steps, parts = look.get("steps") or [], look.get("objects") or []
    drawing = "; ".join([f"{r['name']} ({_by(r['size'])})" for r in parts[:6]] + [f"{s['name']}{', open for drawing' if s.get('edited') else ''}{', selected' if s.get('selected') else ''}" for s in steps[-8:]]) or "nothing"
    told = await lesson._model(session, _HELPER.format(version="1.1", commands=shown, drawing=drawing), text, 160)
    told = " ".join(re.sub(r"[*_`#]+", "", told).split())
    if not told:
        raise InstantError("I can't think about that right now: the local model does not answer.")
    sure = true_names(told, rows)
    if len(sure) < 0.6 * len(told):
        return "I don't know a sure way to do that in FreeCAD. Say “search the web for” and your question, and I look."
    return sure


async def tools(session, pid: int, how: str, text: str, look: dict) -> str:
    rows = await ask(pid, "commands")
    said = _plain(text)
    if how == "how":
        return await helped(session, text, look, rows)
    m = {"where": _WHERE, "keys": _KEYS_OF, "does": _DOES, "use": _USE}[how].match(said)
    g = m.groupdict()
    words = next(g[k] for k in ("x", "a", "b", "t", "c", "d") if g.get(k))
    row = tool_named(words.removeprefix("toggle the ").strip(), rows, "constraint" if re.match(r"constraint|contrainte", g.get("k") or g.get("c") or "", _I) else "dimension" if g.get("c") == "dimension" else "")
    if row is None and (about := uimap.asks(text)) is not None and (told := await uimap.answer(uimap.FreeCAD(pid), session, about, text)) is not None:
        return told  # in another workbench, or a word and no command
    if row is None:
        if how in ("where", "does"):
            return await helped(session, text, look, rows)
        raise InstantError(f"FreeCAD has no command called “{words}”.")
    name = row["path"][-1]
    if how == "use":
        if len(row["path"]) < 2:
            raise InstantError(f"{name} can't be used now. It is {_in_menu(row)}.")
        if not row["on"] and name in ("Pad", "Pocket", "Hole", "Revolve", "Groove") and any(r["kind"] == "sketch" for r in look.get("steps") or []):
            # It is grey until a sketch is selected: the one that is free.
            await ask(pid, "do", ops=[{"do": "pick", "steps": [step_named("", look, "sketch")["name"]]}], title="")
            await asyncio.sleep(0.15)
        got = await ask(pid, "do", ops=[{"do": "command", "path": row["path"]}], title=text[:50])
        if got["failed"]:
            raise InstantError(f"FreeCAD could not do it: {got['failed'][0][1]}.")
        return f"{name}. {_tip(row)}.".replace(". .", ".") if _tip(row) else f"{name}."
    if how == "keys":
        return f"{name}: {row['keys'].replace(', ', ' then ').replace('+', ' + ')}." if row["keys"] else f"{name} has no keys of its own. It is {_in_menu(row)}."
    tip = _tip(row)
    if how == "does":
        return f"{name}: {tip[0].lower() + tip[1:]}. It is {_in_menu(row)}." if tip else await helped(session, text, look, rows)
    return f"{name} is {_in_menu(row)}."


def match(text: str) -> list[dict] | None:
    """The fixed actions a sentence asks for, or None."""
    said = _plain(text)
    if not said or len(said) > 260:
        return None
    return _one(said) or _several(said)


def _several(said: str) -> list[dict] | None:
    """"Make a box and drill a hole in it": each part is one of these."""
    marks = [m.span() for m in _FIRST.finditer(said)]
    if not 0 < len(marks) <= 8:
        return None
    starts, ends = [0, *(z for _, z in marks)], [*(a for a, _ in marks), len(said)]
    out, i = [], 0
    while i < len(starts):
        for j in range(len(starts) - 1, i - 1, -1):
            if (i, j) != (0, len(starts) - 1) and (ops := _one(_plain(said[starts[i] : ends[j]]))):
                out += ops
                i = j + 1
                break
        else:
            return None
    return out


# "Put a hole" ... "A 5mm diameter": the size came after it.
_SIZE_ALONE = re.compile(rf"^(?:(?:with |of |make it |it's |avec )?(?:an? |un )?(?:(?:diameter|width|diam[èe]tre) (?:of |de )?)?{_q('n')}(?: ?(?:in )?(?:diameter|wide|de diam[èe]tre|de large))?)$", _I)
_HOLES = r"(?:the |its |les? |tous les |all the )?(?:holes?|trous?)"
_HOLE_SIZE = re.compile(rf"^(?:{_SETS}|drill|open) {_HOLES}(?: (?:of|in|de|du) {_WHO})?(?: (?:to|at|[àa]|up to))? (?:{_q('n')}(?: (?:wide|in diameter|de diam[èe]tre|de large))?|(?P<more>(?:a bit |a little |much |un peu )?(?:bigger|larger|wider|smaller|narrower|plus (?:grande?s?|gros|larges?|petite?s?))))$", _I)
_SUNK = r"counter[- ]?s[ui]nk(?:ed|ing)?|flush|frais[ée](?:e?s?|r)"
_SINK = re.compile(rf"^(?:counter[- ]?s[iu]nk|fraise[rz]?) (?:{_HOLES}|it|them|les|le)(?: (?:of|in|de|du) {_WHO})?$|^(?:make|rends?) {_HOLES}(?: (?:of|in|de|du) (?P<w2>.+?))? (?:{_SUNK})$|^(?:make|let) (?:the |my )?screws?(?: heads?)? (?:sit |be )?(?:flush|flat)$|^(?:add|make) (?:a )?counter[- ]?sinks?(?: (?:to|for|on|in) {_HOLES})?$", _I)
_NO_HOLE = re.compile(rf"^(?:delete|remove|erase|fill(?: in)?|close|get rid of|supprime[rz]?|enl[èe]ve[rz]?|bouche[rz]?) {_HOLES}(?: (?:of|in|from|de|du) {_WHO})?$", _I)
_FLOOR = re.compile(r"^(?:(?:put|place|stand|set|drop|pose[rz]?|mets) (?P<who>.+?) (?:back )?(?:down )?(?:on|to|onto|sur|au|par) (?:the |le )?(?:floor|ground|bed|plate|sol|plateau|terre))$", _I)
_FLIP = re.compile(r"^(?:(?:turn|flip|put) (?P<who>.+?) (?:upside[- ]down|over|around)|flip (?P<who2>.+?)|retourne[rz]?(?: (?P<who3>.+))?)$", _I)
_CENTER = re.compile(r"^(?:(?:cent(?:er|re)|centre[rz]?) (?P<who>(?!on\b|sur\b).+?)|(?:put|move|place|mets|d[ée]place) (?P<who2>.+?) (?:in|to|at|au|dans le) (?:the )?(?:middle|cent(?:er|re)|origin|milieu))$", _I)

# Not the name of a part: a sentence for something else on the screen.
_NO_PART = re.compile(
    rf"\b(?:and|et|then|out|with|avec|me|mm|cm|words?|texts?|sentences?|lines?|paragraphs?|files?|folders?|e-?mails?|messages?|tabs?|windows?|pages?|menus?|lists?|sketch(?:es)?|workbench|toolbar|panel|settings|app|screen|video|music|links?|schedule|calendar|day|pictures?|images?|photos?|liens?|songs?|mots?|textes?|phrases?|fichiers?|dossiers?|onglets?|fen[êe]tres?|esquisses?|{_N} ?(?:mm|cm))\b"
    r"|^(?:an?|une?|some|des|\d+|two|three|four)\b",
    _I,
)


_WORDED = (  # the same in the words the rest knows
    (re.compile(r"^((?:round|fillet|chamfer|bevel|smooth)(?: off)?) (?:only|just) ", _I), r"\1 "),
    (re.compile(r"^(make (?:(?:five|two|three|four|six|\w+) )?(?:copies|of them|of those|of it)) (?:in a (?:row|line)|side by side)$", _I), r"\1"),
    (re.compile(r"^(?:make|add|put|create) (?:a|another|one more) copy(?: of it)? (?:next to|beside|by) (?:it|this|that)$", _I), "make a copy of it"),
    (re.compile(r"^(?:stick|attach|connect|fix|put) ((?:the|these|those|both|them|all)\b.*) together$", _I), r"join \1 together"),
    (re.compile(r"^(?:rends|fais)(?:[- ](?:le|la))? (?P<n>deux|trois) fois plus (?P<w>long|large|haut|[ée]pais|grand)(?:ue|e|se)?$", _I), lambda m: f"make it {dict(deux='two', trois='three')[m['n'].casefold()]} times as {dict(long='long', large='wide', haut='high', grand='big').get(m['w'].casefold(), 'thick')}"),
    (re.compile(rf"\b(?P<a>\d+(?:\.\d+)?)(?: ?mm)? (?:outside|outer|outside diameter|on the outside)(?: and|,)? (?P<b>\d+(?:\.\d+)?)(?: ?mm)? (?:inside|inner|inside diameter|on the inside)\b", _I), lambda m: f"{m['a']} across with a {(float(m['a']) - float(m['b'])) / 2:g} mm wall"),
    (re.compile(r"^zoom (?:in )?(?:to|on|onto) (?:it|(?:the|my|this) (?:part|thing|object|model))$", _I), "show everything"),
)
_FACE = r"(?:the )?(?:(?P<top>top|lid|upper side)|(?P<front>front)|(?P<it>it|this|that|the (?:part|box|plate|cube|block)))(?: (?:side|face|of (?:it|the \w+)))?"
_LETTERS = re.compile(
    rf"^(?:(?P<verb>engrave|carve|etch|emboss|write|grave[rz]?|[ée]cris)|(?:put|add|make|cut|mets|ajoute)(?= (?:an? |the |some |my |le |la |un )?(?:raised |engraved |embossed |carved |sunk(?:en)? )?(?:words?|texts?|letters?|letterings?|names?|mots?|textes?|lettres?|noms?)\b))"
    rf"(?: (?:an? |the |some |le |la |un )?(?P<how>raised |engraved |embossed |carved |sunk(?:en)? )?(?:words?|texts?|letters?|letterings?|name(?! on\b| in\b)|mots?|textes?|lettres?|noms?)\b)?(?: (?:on|in|into|sur|dans) {_FACE.replace('<top>', '<top2>').replace('<front>', '<front2>').replace('<it>', '<it2>')})?(?: (?:that (?:says?|reads?)|which says?|saying|with|qui (?:dit|disent)))?[\s:,]*(?P<t>.+?)(?: (?:on|in|into|sur|dans) {_FACE})?"
    rf"(?P<raised>,? (?:raised|embossed|in relief|en relief|standing out))?(?:,? {_q('h')} (?:high|tall|big|de haut))?(?:,? (?:and )?{_q('d')} (?:deep|de profondeur))?$",
    _I,
)
_HALF = re.compile(r"^(?:cut|split|slice|saw|divide|coupe[rz]?) (?P<who>.+?) (?:in(?:to)? (?:half|two(?: halves| parts| pieces)?|halves)|down the middle|through the middle|en deux)$", _I)
_OFF = re.compile(rf"^(?:cut|slice|trim|saw|take|shave|remove|coupe[rz]?|enl[èe]ve[rz]?)(?: off)? (?:(?:the )?(?P<side>top|bottom|left|right|front|back)(?: side)? {_q('n')}|{_q('k')} (?:off|from|of) (?:the )?(?P<side2>top|bottom|left|right|front|back)(?: side)?)(?: off)?(?: (?:of|from) (?P<who>it|the .+))?$", _I)
_MIRROR = re.compile(r"^(?:mirror|reflect|make a mirror(?:ed)? (?:image|copy) of|make (?P<who2>.+?) mirrored|(?:fais un )?miroir(?: de)?)(?: (?P<who>.+?))?(?: (?P<way>left (?:to|and) right|front to back|horizontally|vertically|sideways|to the (?:left|right)|next to it|beside it))?$", _I)
_LAY = re.compile(r"^(?:(?:lay|put|place|set|pose|mets) (?P<a>.+?) (?:down )?(?P<flat>flat(?: on (?:its|the) \w+)?|on its (?:back|side|flat side)|[àa] plat)|lay (?P<a2>.+?) down|stand (?P<b>.+?) up(?:right)?(?: straight)?|(?:stand|put|place|set|mets) (?P<b2>.+?) (?:upright|on its end|debout))$", _I)
_LID = re.compile(r"^(?:make|put|add|create|design|fais|ajoute|mets)(?: me)? (?:a|an|the|un) (?:matching |fitting )?(?:lid|cover|top|cap|couvercle) (?:for|on|onto|to|that fits|over|pour|sur|[àa]) (?P<who>it|this|that|the [\w ]+|my [\w ]+|la [\w ]+|le [\w ]+)$", _I)
_SIDE_OF = {"top": "top", "bottom": "under", "left": "left", "right": "right", "front": "front", "back": "back"}


# "Put the music down", "mirror my screen", "a cover for my book": no part of a drawing.
_NOT_HERE = re.compile(
    r"\b(?:screens?|monitor|tv|windows?|tabs?|volume|sound|music|songs?|playlist|album|book|phone|light|brightness|call|meeting|desktop|pages?|files?|folders?|lists?|time|results?|words?|text|paragraph|video|picture|image|photo"
    r"|[ée]crans?|fen[êe]tres?|son|musique|chanson|livre|lumi[èe]re|appel|r[ée]union|bureau|fichiers?|dossiers?|image)\b",
    _I,
)


def _new_ways(said: str) -> list[dict] | None:
    ops = _new_way(said)
    who = str(ops[0].get("who") or "") if ops else ""
    if _NOT_HERE.search(who) or _SOMETHING_ELSE.search(who) or re.match(r"(?:on|in|at|to|for|with) ", who, _I):
        return None
    return ops


def _new_way(said: str) -> list[dict] | None:
    """Words on a side, in two halves, mirrored, laid flat, a lid (2026-12-24)."""
    if m := _HALF.match(said):
        return [{"do": "slice", "who": m["who"]}]
    if m := _OFF.match(said):
        n, unit = (m["n"], m["nu"]) if m["n"] else (m["k"], m["ku"])
        return [{"do": "slice", "who": m["who"] or "it", "side": _SIDE_OF[(m["side"] or m["side2"]).casefold()], "by": value(n, unit)}]
    if m := _LID.match(said):
        return [{"do": "lid", "who": m["who"]}]
    if m := _LAY.match(said):
        return [{"do": "lay", "who": m["a"] or m["a2"] or m["b"] or m["b2"], "how": "flat" if m["a"] or m["a2"] else "up"}]
    if m := _MIRROR.match(said):
        way = (m["way"] or "").casefold()
        return [{"do": "mirror", "who": m["who"] or m["who2"] or "it", "axis": "y" if "front" in way else "z" if "vertical" in way else "x", **({"copy": True} if re.search(r"copy|image|next|beside|to the", said, _I) else {})}]
    if (m := _LETTERS.match(said)) and (m["verb"] or m["how"] or re.search(r"\b(?:says?|saying|reads?|qui dit)\b|[\"“]", said, _I)):
        raised = bool(m["raised"]) or bool(re.search(r"raised|emboss", f"{m['how'] or ''} {m['verb'] or ''}", _I))
        text = m["t"].strip(" \"“”'")
        if m["verb"] and re.match(r"(?:an?|some|the|une?|des|le|la) ", text, _I) and not re.search(r"[\"“]", said):
            return None  # "carve a pumpkin"
        if not text or m["verb"] and re.match(r"write|[ée]cris", m["verb"], _I) and not any(m[k] for k in ("top", "front", "it", "top2", "front2", "it2", "raised")):
            return None  # "write a letter to Anna"
        op = {"do": "words", "text": text, "face": "front" if m["front"] or m["front2"] else "top"}
        if raised:
            op["raise"] = True
        if m["h"]:
            op["size"] = value(m["h"], m["hu"])
        if m["d"]:
            op["deep"] = value(m["d"], m["du"])
        return [op]
    return None


_IN_FRENCH = (
    (re.compile(r"^((?:grave|[ée]cris)\w* .+?) (?:dessus|sur le (?:dessus|haut))$", _I), r"\1 on top"),
    (re.compile(r"^((?:grave|[ée]cris)\w* .+?) (?:devant|sur (?:le |la )?(?:devant|face avant|face))$", _I), r"\1 on the front"),
    (re.compile(rf"^(?:enl[èe]ve|coupe|retire)[rz]? (?P<n>{_N}(?: ?[mc]m)?) (?:du|de la|en|[àa]) (?:la )?(?P<s>haut|bas|gauche|droite|devant|derri[èe]re)$", _I), lambda m: f"take {m['n']} off the {dict(haut='top', bas='bottom', gauche='left', droite='right', devant='front').get(m['s'].casefold(), 'back')}"),
)


def _one(said: str) -> list[dict] | None:
    for pattern, by in _IN_FRENCH:
        said = pattern.sub(by, said)
    for pattern, by in _WORDED:
        said = pattern.sub(by, said)
    if m := re.match(r"^(?P<a>.*\b(?:hollow|creux|creuse|shell)\b.*?),? (?:and |but |et )?(?:open|leave (?:it )?open|ouverte?) (?:on|at|en|to) (?:the )?(?P<s>top|bottom|haut|bas)$", said, _I):
        if (ops := _read(m["a"])) and ops[0]["do"] == "hollow":
            return [{**ops[0], **({"open": "under"} if m["s"].casefold() in ("bottom", "bas") else {})}]
    if ops := _new_ways(said):
        return ops
    ops = _read(said)
    for op in ops or ():
        if op["do"] == "join" or op["do"] == "add" and "beside" not in op:
            continue
        if any(isinstance(who := op.get(k), str) and (_NO_PART.search(re.sub(r"^(?:the (?:last|two|three)|these|those|both|all) ", "", who)) or len(who.split()) > 5) and not (k == "who" and step_kind(who)) for k in ("who", "with", "beside")):
            return None
    return ops


def _read(said: str) -> list[dict] | None:
    if ops := _steps_of(said):
        return ops
    if _NEW.match(said):
        return [{"do": "new"}]
    if m := _HOLE_SIZE.match(said):
        who = {"who": m["who"]} if m["who"] else {}
        if m["n"]:
            return [{"do": "drill", "wide": value(m["n"], m["nu"]), **who}]
        return [{"do": "drill", "times": 0.8 if re.search(r"small|narrow|petit", m["more"], _I) else 1.25, **who}]
    if m := _SINK.match(said):
        return [{"do": "sink", **({"who": m["who"] or m["w2"]} if m["who"] or m["w2"] else {})}]
    if m := _NO_HOLE.match(said):
        return [{"do": "fill", **({"who": m["who"]} if m["who"] else {})}]
    if m := _FLOOR.match(said):
        return [{"do": "set", "who": m["who"], "floor": True}]
    if m := _FLIP.match(said):
        return [{"do": "set", "who": m["who"] or m["who2"] or m["who3"] or "it", "turn": {"axis": [1, 0, 0], "by": 180.0}}]
    if (m := _CENTER.match(said)) and not re.search(r"\b(?:holes?|trous?)\b", said, _I):
        return [{"do": "set", "who": m["who"] or m["who2"], "at": [0, 0, 0]}]
    if m := _HOLE.match(said):
        return _hole(m["what"])
    for pattern in (_ROUND, _WITH_ROUND):
        if m := pattern.match(re.sub(r"^(\w+) (?:it|le|la)(?: off)?$", r"\1 the edges", said, flags=_I)):
            groups = m.groupdict()
            if pattern is _ROUND and not (groups.get("what") or groups.get("n") or groups.get("who")):
                break
            n = groups.get("n") or groups.get("m")
            unit = groups.get("nu") or groups.get("mu")
            which = f"{groups.get('which') or ''} {groups.get('fr') or ''}".casefold()
            what = (groups.get("what") or "").casefold()
            edges = "top" if re.search(r"top|upper|haut", which) else "bottom" if re.search(r"bottom|lower|bas", which) else "vertical" if "vertical" in which or re.match(r"corner|coin", what) else "all"
            op = {"do": "round", "by": value(n, unit) if n else 2.0, "edges": edges}
            if re.match(r"chamfer|bevel|chanfr|biseau", m["verb"], _I):
                op["flat"] = True
            if groups.get("who"):
                op["who"] = groups["who"]
            return [op]
    if (m := _ADD.match(said) or re.match(rf"(?P<what>(?:an?|another|une?|{_N}) .*(?:\d|\b{_NUMBER}\b).*|(?:{'|'.join(_KINDS.values())}|{_FLAT})\b.*(?:\d|\b{_NUMBER}\b).*)$", said, _I)) and (ops := _add(m["what"])):
        return ops
    if m := _HOLLOW.match(said):
        who = next((m[k] for k in "abcde" if m[k]), None)
        return [{"do": "hollow", "wall": value(m["n"], m["nu"]) if m["n"] else 2.0, **({"who": who} if who else {})}]
    if m := _CUT.match(said):
        base, tool = m["base"] or m["base2"], m["tool"] or m["tool2"]
        return [{"do": "cut", "who": base, "with": tool}]
    if m := _PAINT.match(said):
        return [{"do": "set", "who": m["who"], "color": _COLOURS[m["c"].casefold()]}]
    if m := _CLEAR.match(said):
        return [{"do": "set", "who": m["who"], "clear": 0 if re.match(r"solid|opaque", m["c"], _I) else 60}]
    if m := _SET_TO.match(said) or _SET_AXIS.match(said):
        return [{"do": "set", "who": m["who"] or "it", **_to_axis(m["axis"], value(m["n"], m["nu"]))}]
    if m := _GROW.match(said):
        n, unit = (m["n"], m["nu"]) if m["n"] else (m["m"], m["mu"])
        axis, sign = _BIGGER[m["how"].casefold()]
        if n:
            return [{"do": "set", "who": m["who"], "grow": [sign * value(n, unit) if i == axis else 0 for i in range(3)]}]
        return [{"do": "set", "who": m["who"], "times": [(1.25 if sign > 0 else 0.8) if i == axis else 1 for i in range(3)]}]
    if m := _TIMES.match(said):
        by = _times(m)
        if by:
            return [{"do": "set", "who": m["who"] or m["who2"] or "it", "times": by}]
    if m := _PUT.match(said):
        return [{"do": "set", "who": m["it"], "beside": m["who"], "side": _side(m["side"])}]
    if m := _MOVE.match(said):
        n, unit = (m["n"], m["nu"]) if m["n"] else (m["m"], m["mu"])
        way = (m["way"] or m["way2"] or ("up" if re.match(r"lift|raise|monte", said, _I) else "down" if re.match(r"lower|descend", said, _I) else "")).casefold()
        if not way:
            return None
        by = value(n, unit) if n else 10.0
        return [{"do": "set", "who": m["who"] or "it", "move": [by * v for v in _WAYS[way]]}]
    if m := _TURN.match(said):
        if not (m["n"] or m["way"] or m["axis"]):
            return None
        by = value(m["n"]) if m["n"] else 90.0
        by = -by if (m["way"] or "").casefold() in ("right", "droite") else by
        return [{"do": "set", "who": m["who"] or "it", "turn": {"axis": {"x": [1, 0, 0], "y": [0, 1, 0]}.get((m["axis"] or "z").casefold(), [0, 0, 1]), "by": by}}]
    if m := _COPY.match(said):
        n = m["k"] or m["j"] or m["n"]
        count = {"twice": 2, "once": 1}.get(n or "", None) or (int(value(n)) if n else 1)
        op = {"do": "copy", "who": m["who"] or "it", "count": count, "side": {"left": "left", "gauche": "left", "back": "back", "front": "front"}.get((m["way"] or "").casefold(), "right")}
        if m["g"]:
            # "50 mm apart" is from one to the next, "with 5 mm between them" is the room.
            op["step" if m["gap"] == "apart" else "gap"] = value(m["g"], m["gu"])
        return [op] if 0 < count <= 60 else None
    if m := _JOIN.match(said):
        return [{"do": "join", "who": m["who"] or "everything"}]
    if m := _EXPORT.match(said):
        kind = re.sub(r"^l'", "", m["kind"].casefold())
        return [{"do": "export", "kind": "step" if kind in ("step", "stp") else "3mf" if kind == "3mf" else "stl", **({"who": m["who"]} if m["who"] else {}), **({"name": m["name"]} if m["name"] else {})}]
    if m := _SAVE.match(said):
        return [{"do": "save", **({"name": m["name"]} if m["name"] else {})}]
    if m := _VIEW.match(said):
        w = m["to"].casefold()
        for to, pattern in (("front", r"front|devant|face"), ("back", r"back|behind|derri"), ("left", r"left|gauche"), ("right", r"right|droite|side"), ("bottom", r"bottom|below|under|dessous|bas"), ("top", r"top|above|haut|dessus")):
            if re.match(pattern, w):
                return [{"do": "view", "to": to}]
        return [{"do": "view", "to": "corner"}]
    if m := _FIT.match(said):
        if m["z"]:
            return [{"do": "view", "zoom": "in" if m["z"] in ("in", "avant") else "out"}]
        return [{"do": "view", **({"who": m["who"]} if m["who"] else {})}]
    if m := _SELECT.match(said):
        return [{"do": "select", "who": m["who"]}]
    if m := _DELETE.match(said):
        return [{"do": "delete", "who": m["who"]}]
    if m := _STILL.match(said):
        # What he said was gone is there: once more, and looked at again.
        return [{"do": "delete", "who": next(m[k] for k in "abc" if m[k])}]
    if m := _HIDE.match(said):
        return [{"do": "show", "who": m["who"], **({"hide": True} if re.match(r"hide|cache", m["verb"], _I) else {})}]
    if re.match(r"rename|(?:name|call) (?:it|this|that|the)\b|renomme|appelle", said, _I) and (m := _RENAME.match(said)):
        return [{"do": "set", "who": m["who"] or "it", "name": m["name"].strip().capitalize()}]
    return None


def _times(m: re.Match) -> float | list[float] | None:
    how, w = (m["how"] or "").casefold(), (m["w"] or "").casefold()
    if m["c"]:
        small = bool(re.search(r"small|petit", m["c"], _I))
        much, little = bool(re.search(r"much|lot|beaucoup", m["p"] or "")), bool(re.search(r"bit|little|peu", m["p"] or ""))
        by = 1.5 if much else 1.1 if little else 1.25
        return round(1 / by, 4) if small else by
    if m["n"]:
        by = value(m["n"])
    elif not w:
        return 2.0 if re.match(r"double", m[0], _I) else None
    else:
        first = w.split()[0]
        by = 2.0 if first in ("twice", "double") else 0.5 if first == "half" else value(first)
        by = 1 / by if re.match(r"small|petit", how) and by > 1 else by
    if not 0 < by <= 100:
        return None
    axis = 2 if re.match(r"high|tall|thick|haut|[ée]pais", how) else 0 if re.match(r"wide|long|large$", how) and how != "large" else None
    return [by if i == axis else 1 for i in range(3)] if axis is not None else by


# ------------------------------------------------------------------ who is meant

_SAID_KIND = {"box": "box", "cylinder": "cylinder", "sphere": "sphere", "cone": "cone", "prism": "prism", "torus": "torus", "wedge": "ramp"}


def resolve(words: str | None, look: dict, many: bool = False) -> list[str]:
    """The names of what is meant."""
    from . import sight

    rows = look.get("objects") or []
    if not rows:
        raise InstantError("There is nothing in the drawing yet.")
    said = re.sub(r"^(?:(?:the|my|this|that|these|those|all|both|le|la|les|mon|ma|ce|cette|tous|toutes|two|deux) |l')+", "", " ".join((words or "it").casefold().split())).strip(" .,")
    said = re.sub(r"^(?:(?:current|active|open|actual|whole|entire|same|only) )+|(?<=\w) (?:actuel(?:le)?|courante?|active?|entière?)$", "", said)
    names = [r["name"] for r in rows]
    chosen, last = [r["name"] for r in rows if r.get("selected")], [n for n in _last if n in names]
    said = re.sub(r"^corps$", "body", said)
    if hit := [n for n in names if n.casefold() == said]:
        return hit  # a part called Body is "the body", whatever was made last
    if re.fullmatch(r"(?:every ?thing|everything|all|all of (?:it|them)|whole (?:thing|part|model)|tout|parts|objects|pieces|shapes|pi[èe]ces|objets)?", said) and (words or "").strip() and not re.fullmatch(r"(?:the|this|that)", said) and re.search(r"all|every|both|whole|tout|these|those|parts|objects|two|deux|pieces|shapes|pi[èe]ces|objets", words or "", _I):
        return names
    if re.fullmatch(r"(?:it|this|that|them|these|those|this one|that one|one|part|piece|object|shape|thing|model|solid|body|le|la|les|[çc]a|celui-ci|pi[èe]ce|objet|forme|selection|selected (?:one|part|object)|)", said):
        return chosen or last or names[-1:]
    if m := re.fullmatch(r"(?:last|latest|newest|dernier|derni[èe]re)(?: \w+)?", said):
        return names[-1:]
    if m := re.search(rf"\b({_COLOUR})\b", said, _I):
        said = " ".join((said[: m.start()] + said[m.end() :]).split())
        want = [int(_COLOURS[m[1].casefold()][i : i + 2], 16) / 255 for i in (1, 3, 5)]
        rows = [r for r in rows if sum(abs(a - b) for a, b in zip(r["color"], want, strict=True)) < 0.35]
        if not rows:
            raise InstantError(f"Nothing in the drawing is {m[1]}.")
        if said in ("one", "part", "thing", "object", ""):
            return [r["name"] for r in rows] if many else [rows[-1]["name"]]
    for word, pick in (("biggest", max), ("largest", max), ("big", max), ("smallest", min), ("small", min), ("grand", max), ("grande", max), ("petit", min), ("petite", min)):
        if said.startswith(word + " "):
            said, order = said.removeprefix(word + " "), pick
            break
    else:
        order = None
    # "The first cube", "the second one": in the order they were made.
    nth = None
    if m := re.match(r"(?:(?P<a>first|premi[eè]re?)|(?P<b>second|2nd|deuxi[eè]me)|(?P<c>third|3rd|troisi[eè]me)|(?P<d>fourth|4th|quatri[eè]me)|(?P<e>fifth|5th|cinqui[eè]me)) (?=\w)", said):
        nth, said = "abcde".index(m.lastgroup), said[m.end() :]
        if said in ("one", "part", "thing", "object", "shape", "pièce", "objet"):
            found = rows
        else:
            found = [r for r in rows if re.sub(r" \d+$", "", r["name"].casefold()) in (said, said.rstrip("s"))] or ([r for r in rows if _SAID_KIND.get(r["kind"]) == k.lastgroup or r["name"].casefold().startswith(k.lastgroup)] if (k := _KIND.fullmatch(said)) else [])
        if nth < len(found):
            return [found[nth]["name"]]
        raise InstantError(f"I see no “{(words or '').strip()}” in the drawing. There is {_and(names[:6])}.")
    plural = said.endswith("s")
    found = [r for r in rows if re.sub(r" \d+$", "", r["name"].casefold()) in (said, said.rstrip("s"))]
    if not found and (m := _KIND.fullmatch(said)):
        found = [r for r in rows if _SAID_KIND.get(r["kind"]) == m.lastgroup or r["name"].casefold().startswith(m.lastgroup)]
    if not found:
        scored = sorted(((min((max((sight.same_word(w, v) for v in r["name"].casefold().split()), default=0) for w in said.split()), default=0), r) for r in rows), key=lambda s: -s[0])
        found = [r for s, r in scored if s >= 0.8]
    if not found:
        raise InstantError(f"I see no “{said}” in the drawing. There is {_and(names[:6])}.")
    if order:
        return [order(found, key=lambda r: r["volume"])["name"]]
    if len(found) == 1 or plural or many:
        return [r["name"] for r in found]
    known = [r["name"] for r in found if r["name"] in chosen] or [n for n in last if any(r["name"] == n for r in found)]
    return known[-1:] or [found[-1]["name"]]


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else "nothing"


def settle(op: dict, look: dict) -> dict:
    """The words for things become their names, the colour numbers."""
    if step := _settle_steps(op, look):
        return step
    op = {k: v for k, v in op.items() if k != "flat"}
    if op["do"] in ("add", "new", "save") or op["do"] == "view" and "who" not in op:
        pass
    elif op["do"] == "cut":
        op["with"] = resolve(op["with"], look, True)
        others = {**look, "objects": [r for r in look["objects"] if r["name"] not in op["with"]]}
        op["who"] = resolve(op["who"], others)[:1]
    elif op["do"] == "export" and "who" not in op:
        op["who"] = [r["name"] for r in look.get("objects") or [] if r["shown"]] or resolve(None, look)
    elif op["do"] == "words" and re.fullmatch(r"(?:my|our|the|his|her|mon|le|notre) (?:own )?(?:name|nom)", op["text"], _I):
        raise InstantError("Which name? Say it like this: “engrave Anna on top”.")
    elif op["do"] == "join":
        op["who"] = _pair(op["who"], look)
    else:
        op["who"] = resolve(op.get("who"), look, op["do"] in ("delete", "select", "show"))
    if "beside" in op:
        rest = {**look, "objects": [r for r in look.get("objects") or [] if r["name"] not in (op.get("who") or [])]}
        op["beside"] = resolve(op["beside"], rest)[0]
        op.setdefault("side", "right")
    if colour := op.pop("color", None):
        op["colour"] = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    if op.pop("round", False) and op.get("who"):
        # "20 wide" of a round thing is both ways.
        kind = next((r["kind"] for r in look["objects"] if r["name"] == op["who"][0]), "")
        if kind in ("cylinder", "cone", "sphere", "prism"):
            n = op["size"][0] or op["size"][1]
            op["size"] = [n, n, None] if kind != "sphere" else [n, None, None]
    return op


def _pair(words: str, look: dict) -> list[str]:
    """"The box and the cylinder", "everything", "them"."""
    parts = [p for p in re.split(r",| and | with | et | avec | to ", words) if p.strip()]
    if len(parts) > 1:
        return list(dict.fromkeys(n for p in parts for n in resolve(p, look)))
    found = resolve(words, look, True)
    shown = [r["name"] for r in look["objects"] if r["shown"]]
    return found if len(found) > 1 else shown


# ---------------------------------------------------- things made of many parts

_OWN_SIZES = re.compile(r"^((?:[A-Z] [\d.]+ ?)+)$")
_SUM = re.compile(r"[-+*/().\d WDHTN]+")
_MADE = {"box": 3, "ramp": 3, "pyramid": 3, "cylinder": 2, "cone": 2, "tube": 2, "prism": 2, "torus": 2, "sphere": 1, "gear": 2}


def _recipes() -> dict[str, list[str]]:
    """The names of a ready part: its lines (parts.md)."""
    global _ready
    if not _ready:
        for block in Path(__file__).with_name("parts.md").read_text("utf-8").split("\n## ")[1:]:
            head, *rows = [r.strip() for r in block.strip().splitlines() if r.strip()]
            for name in head.split(","):
                _ready[name.strip().casefold()] = rows
    return _ready


_ready: dict[str, list[str]] = {}


def _sum(word: str, sizes: dict[str, float]) -> float:
    """"W/2-3": only numbers, the sizes and + - * / ( )."""
    import ast
    import operator as o

    if not _SUM.fullmatch(word) or len(word) > 40:
        raise ValueError(f"“{word[:20]}” is no number")
    does = {ast.Add: o.add, ast.Sub: o.sub, ast.Mult: o.mul, ast.Div: o.truediv, ast.USub: o.neg, ast.UAdd: o.pos}

    def go(n) -> float:
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id in sizes:
            return sizes[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in does and type(n.op) is not ast.Pow:
            return does[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in does:
            return does[type(n.op)](go(n.operand))
        raise ValueError(f"“{word[:20]}” is no number")

    try:
        return go(ast.parse(word, mode="eval"))
    except (SyntaxError, ZeroDivisionError) as exc:
        raise ValueError(f"“{word[:20]}” is no number") from exc


def plan(rows: list[str], wish: dict[str, float] | None = None) -> dict:
    """The lines of a part as one action for FreeCAD. What cannot be read is an
    error: half a part is worse than none."""
    sizes, op = {}, {"do": "build", "steps": []}
    for row in rows:
        row = re.sub(r"\s+", " ", row.strip().strip("`").rstrip(";.").strip())
        if not row:
            continue
        if _OWN_SIZES.match(row) and not op["steps"]:
            words = row.split()
            sizes = {k: float(v) for k, v in zip(words[::2], words[1::2], strict=True)}
            sizes.update({k: v for k, v in (wish or {}).items() if k in sizes and v > 0})
            continue
        if m := re.fullmatch(r"round ([\d.]+)(?: (all|vertical|top|bottom))?", row, _I):
            op["round"], op["edges"] = float(m[1]), (m[2] or "all").lower()
            continue
        m = re.fullmatch(r"(?P<sign>[-+]) ?(?P<kind>\w+) (?P<size>[^a-z]+?)(?: top (?P<top>\S+))?(?: at (?P<at>\S+ \S+ \S+))?(?: turn (?P<axis>[xyz]) (?P<by>-?[\d.]+))?(?P<flip> flip)?(?: teeth (?P<teeth>\S+)(?: at (?P<at2>\S+ \S+ \S+))?)?(?: times (?P<times>\S+) (?P<step>\S+ \S+ \S+))?", row)
        kind = m["kind"].lower() if m else ""
        if m is None or kind not in _MADE:
            raise ValueError(f"“{row[:50]}” is not one of the lines")
        numbers = [_sum(w, sizes) for w in m["size"].split()]
        if len(numbers) != _MADE[kind] or min(numbers) <= 0:
            raise ValueError(f"“{row[:50]}” has the wrong sizes")
        step: dict = {"kind": kind, "size": numbers if len(numbers) == 3 else [numbers[0], numbers[0], numbers[-1]], "at": [_sum(w, sizes) for w in (m["at"] or m["at2"] or "0 0 0").split()]}
        if m["sign"] == "-":
            step["cut"] = True
        if m["top"]:
            step["tip"] = _sum(m["top"], sizes)
        if kind == "torus":
            step["thick"] = numbers[1]
        if m["axis"]:
            step["turn"] = {"axis": [int(m["axis"] == a) for a in "xyz"], "by": float(m["by"])}
        if m["flip"]:
            step["flip"] = True
        if m["teeth"]:
            step["teeth"] = int(_sum(m["teeth"], sizes))
        n = int(_sum(m["times"], sizes)) if m["times"] else 1
        if not 1 <= n <= 60:
            raise ValueError(f"{n} of them do not work")
        apart = [_sum(w, sizes) for w in m["step"].split()] if m["times"] else [0, 0, 0]
        op["steps"] += [{**step, "at": [a + (i - (n - 1) / 2) * d for a, d in zip(step["at"], apart, strict=True)]} for i in range(n)]
    if not any(not s.get("cut") for s in op["steps"]) or len(op["steps"]) > 200:
        raise ValueError("there is nothing to build")
    return op


_MAKES = re.compile(r"^(?:make|build|design|create|draw|model|construct|generate|give me|i need|i want|add|print|cr[ée]e[rz]?|fais|construis|dessine[rz]?|con[çc]ois|mod[ée]lise[rz]?|ajoute[rz]?)(?: me| moi)? (?P<what>(?:an?|another|some|une?|des|the|my) .+)$", _I)
_NOT_MADE = re.compile(r"\b(?:sketch|drawing|list|note|copy|cop(?:y|ies)|picture|render|screenshot|video|song|playlist|message|email|call|reminder|timer|alarm|joke|story|poem|website|page|tab|window|folder|file|backup|account|table of|search|decision|summary|translation|question|guess|wish|change|choice|break|plan|résumé|traduction|noise|sound|mistake|esquisse|dessin|liste|blague|histoire|pause|dossier|fichier)\b", _I)


def makes(text: str) -> tuple[str, dict[str, float], str | None] | None:
    """(what, its sizes, its colour) for "make a phone stand 80 wide"."""
    m = _MAKES.match(_plain(text))
    if m is None or _NOT_MADE.search(m["what"]) or len(m["what"].split()) > 40:
        return None
    colour, what = _colour(m["what"])
    bore = re.search(rf"^(?P<w>(?:an? |the |une? |la )?(?:\w+ )?(?:wheel|roue)\b.*?) (?:with|avec) (?:an? |une? )?(?:{_q('n')} )?(?:hole|trou)(?: (?:of|de) {_q('k')})?(?: (?:in|through|at|au|dans) (?:the |its |le )?(?:middle|cent(?:er|re)|milieu))?$", what, _I)
    what = bore["w"] if bore else what  # a wheel has one; its size may be said
    d, rest = _dims(what)
    if hit := re.search(rf"\b(?:walls?|parois?)(?: of| de)? {_q('n')}|{_q('v')} (?:thick )?(?:walls?|parois?)", rest, _I):
        d["t"] = value(hit["n"] or hit["v"], hit["nu"] or hit["vu"])
        rest = rest[: hit.start()] + " " + rest[hit.end() :]
    wish: dict[str, float] = dict(zip("WDH", d.get("by") or (), strict=False))
    if bore and (bore["n"] or bore["k"]):
        d["t"] = value(bore["n"] or bore["k"], bore["nu"] or bore["ku"])
    for key, to in (("l", "W"), ("x", "W"), ("y", "D"), ("z", "H"), ("t", "T")):
        if d.get(key):
            wish[to] = d[key]
    if one := d.get("d") or 2 * d.get("r", 0):
        wish["W"] = wish["D"] = one
    if hit := re.search(rf"\b(?:(?:with|for|avec|pour|of|de|[àa]) )?(?P<n>{_N}) (?:\w+ )?(?:hooks?|teeth|tooth|slots?|cards?|holes?|brushes|toothbrush(?:es)?|batter(?:y|ies)|cells?|cables?|wires?|crochets?|dents?|brosses?(?: [àa] dents)?|piles?|c[âa]bles?|fentes?|cartes?)\b", rest, _I):
        n = value(hit["n"])
        if n == int(n) and 0 < n <= 60:
            wish["N"] = n
            rest = rest[: hit.start()] + " " + rest[hit.end() :]
    rest = re.sub(r"\b(?:that is|which is|with|and|of|de|avec|et|with a|in)\s*$", "", " ".join(rest.split()).strip(" ,"), flags=_I).strip(" ,")
    return re.sub(r"^(?:an?|another|some|une?|des|the|my) ", "", rest, flags=_I), wish, colour


def ready(what: str, many: bool = False) -> str:
    """The ready part that is meant, "" for none. "A hook with a shelf" is not one."""
    said = re.sub(r"[^\w' -]", " ", what.casefold())
    said = " ".join(re.sub(r"\b(?:simple|small|little|big|basic|nice|good|new|3d|printable|printed|solid|plain|for me|petite?|grande?|joli[e]?|please)\b", " ", said).split())
    for name in (said, re.sub(r"s$", "", said)):
        if name in _recipes():
            return name if not many or any(r.startswith("N ") for r in _recipes()[name]) else "hook rail" if re.search(r"hook|crochet|rack|patère", name) else ""
    if m := re.fullmatch(r"(.+?) (?:for|pour) (?:(?:my|the|a|an|mon|ma|mes|le|la|un|une) )?[\w' -]{2,30}", said):
        return m[1] if m[1] in _recipes() else ""
    return ""


async def _make(session, pid: int, text: str, look: dict) -> str:
    if makes(text) is None:
        text = f"make {_plain(text)}"
    """A whole thing out of parts.md, with the sizes that are said. The model
    was tried for the others (2026-12-23): half fell apart, a table and a pawn
    were blocks. What cannot be used is not made: he says so instead."""
    global _undone_until
    what, wish, colour = makes(text)
    known = ready(what, "N" in wish)
    if not known:
        near = _nearest(what)
        raise InstantError(f"I have no ready “{what[:40]}”. " + (f"I have {_and(near)}. " if near else "") + "Or tell me its shapes, like “make a box 40 by 30 by 10”, then “drill a 5 mm hole in the middle”.")
    name = known.capitalize()
    op = plan(_recipes()[known], wish)
    op.update(name=name, solids=2 if re.search(r"\blid|couvercle", known) else 1)
    if colour:
        op["colour"] = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    got = await ask(pid, "do", 60.0, ops=[op], title=text[:50])
    if got["failed"]:
        raise InstantError(f"That does not work with these sizes: {got['failed'][0][1]}. Try others, or say only “make a {known}”.")
    _last[:] = got["new"]
    _undone_until = time.monotonic() + UNDO_S
    row = next((r for r in (await ask(pid, "look"))["objects"] if r["name"] == got["new"][0]), None)
    return f"{row['name']} measures {_by(row['size'])}. Say what to change, or “undo”." if row else "It is there."


def _nearest(what: str) -> list[str]:
    """Ready parts that share a word with it, else some to choose from."""
    from .drafts import is_french

    words = {w for w in re.findall(r"[^\W\d_]{3,}", what.casefold())} - {"for", "with", "pour", "avec", "holder", "stand", "porte", "support"}
    names = [n for n, rows in _recipes().items() if next((k for k in _recipes() if _recipes()[k] is rows and words & set(re.findall(r"[^\W\d_]{3,}", k))), "") == n and words & set(re.findall(r"[^\W\d_]{3,}", n))]
    if names:
        return [f"a {n}" for n in names[:3]]
    return [] if is_french(what) else ["a phone stand", "a wall hook", "a box with a lid", "a bracket", "a pen holder", f"{len({id(r) for r in _recipes().values()}) - 5} more"]


# -------------------------------------------------------------- what is told

_GRAMS = {"pla": 1.24, "petg": 1.27, "abs": 1.04, "steel": 7.85, "acier": 7.85, "aluminium": 2.7, "aluminum": 2.7, "alu": 2.7, "wood": 0.65, "bois": 0.65, "brass": 8.5, "laiton": 8.5, "resin": 1.15, "résine": 1.15, "plastic": 1.24, "plastique": 1.24, "gold": 19.3, "or": 19.3, "titanium": 4.5, "copper": 8.96, "nylon": 1.14}


def _mm(v: float) -> str:
    return f"{round(v, 2):g}"


def _by(size: list[float]) -> str:
    return " × ".join(_mm(v) for v in size) + " mm"


def told(op: dict, new: list[str], before: dict, after: dict) -> str:
    """What was done, with the size it really has now."""
    rows = {r["name"]: r for r in after.get("objects") or []}
    who = _and([f"“{n}”" for n in (op.get("who") or [])]) if op.get("who") else ""
    first = rows.get((new or op.get("who") or [""])[0])
    did = op["do"]
    if did in ("pad", "pocket"):
        how = "all the way through" if did == "pocket" and not op.get("by") else f"{_mm(op['by'])} mm {'high' if did == 'pad' else 'deep'}"
        return f"“{op['step']}” is {'padded' if did == 'pad' else 'cut in'}, {how}."
    if did == "step":
        now = next((r.get("value") for r in after.get("steps") or [] if r["name"] == op["step"]), None)
        return f"“{op['step']}” is {_mm(now)} mm {_NUMBER_OF.get(op['kind'], '')} now.".replace("  ", " ") if now is not None else "It is changed."
    if did == "sketch":
        return "A new sketch is open. Say “draw a 20 mm circle”, and “close the sketch” when it is done."
    if did == "edit":
        return f"“{op['step']}” is open."
    if did == "draw":
        return f"A {'circle of ' + _mm(op['size'][0]) if op['kind'] == 'circle' else 'rectangle of ' + _by(op['size']).removesuffix(' mm')} mm is in “{op.get('step') or new[0]}”."
    if did == "slot":
        return "The slot is cut."
    if did == "unstep":
        return f"{_and([f'“{n}”' for n in op['steps']])} {'is' if len(op['steps']) == 1 else 'are'} gone. Say “undo” to take it back."
    if did == "press":
        return "Closed." if not after.get("panel") else "I pressed it, but FreeCAD keeps the panel open: something in it is not right yet."
    if did == "add":
        if len(new) > 1:
            return f"{len(new)} are there, each {_by(first['size'])}."
        return f"{first['name']}: {_by(first['size'])}." if first else "It is there."
    if did == "hole" and op.get("next"):
        return f"One more hole in {who}, next to the last one."
    if did == "hole":
        n = len(op["who"]) * (4 if op.get("where") == "corners" else op.get("count") or 1)
        many = "s" if n > 1 else ""
        if op.get("sink"):
            return f"{n} countersunk hole{many} of {_mm(op['wide'])} mm in {who}, {_mm(2 * op['wide'])} mm wide at the top."
        if op.get("deep"):
            return f"{n} hole{many} of {_mm(op['wide'])} mm, {_mm(op['deep'])} mm deep in {who}."
        return f"{n} hole{many} of {_mm(op['wide'])} mm in {who}."
    if did == "drill":
        return "The holes are changed."
    if did == "sink":
        return f"The holes in {who} are countersunk now: a flat screw head disappears in them."
    if did == "fill":
        return f"No holes in {who} any more."
    if did == "round":
        return f"{'Chamfered' if op.get('flat') else 'Rounded'} by {_mm(op['by'])} mm."
    if did == "hollow":
        return f"{who} is hollow now, open at the top, with walls of {_mm(op['wall'])} mm."
    if did == "set":
        if op.get("name"):
            return f"It is called “{op['name']}” now."
        if op.get("size") or op.get("grow") or op.get("times"):
            return f"{who} measure{'' if len(op['who']) > 1 else 's'} {_by(first['size'])} now." if first else "Its size is changed."
        return "Moved." if op.get("move") or op.get("beside") or op.get("at") else "Turned." if op.get("turn") else "Okay."
    if did == "delete":
        return f"{who} {'is' if len(op['who']) == 1 else 'are'} gone. Say “undo” to take it back."
    if did == "copy":
        return f"{len(new)} cop{'ies' if len(new) > 1 else 'y'} made."
    if did == "join":
        return f"{who} are one part now."
    if did == "cut":
        return f"Cut out of {who}."
    if did == "slice":
        return f"{who} is {_by(first['size'])} now." if op.get("by") and first else f"Two halves, each {_by(first['size'])}." if first else "It is cut."
    if did == "mirror":
        return "A mirrored copy stands beside it." if op.get("copy") else f"{who} {'are' if len(op['who']) > 1 else 'is'} mirrored."
    if did == "lay":
        return f"{who} {'lie' if len(op['who']) > 1 else 'lies'} flat." if op["how"] == "flat" else f"{who} {'stand' if len(op['who']) > 1 else 'stands'} upright."
    if did == "lid":
        return f"{first['name']}: {_by(first['size'])}, with a rim that goes into the box. It has 0.2 mm of room on each side." if first else "The lid is there."
    if did == "words":
        return f"“{op['text']}” {'stands out of' if op.get('raise') else 'is cut into'} the {op['face']}, {_mm(op.get('deep') or 1)} mm {'high' if op.get('raise') else 'deep'}."
    if did == "new":
        return "A new drawing."
    return ""


def answers(text: str, look: dict) -> str:
    """How big, how heavy, what is there."""
    rows, said = look.get("objects") or [], _plain(text).casefold()
    if not rows:
        return "There is nothing in the drawing yet."
    if re.match(r"how many|combien (?:y a|de)", said):
        return f"{look['count']} part{'s' if look['count'] != 1 else ''}: {_and([r['name'] for r in rows[:8]])}."
    if re.match(r"what (?:is|are|do i|have i|things?) (?:in|on|there)?.*(?:drawing|here|there|scene|document)", said) and "size" not in said:
        return "; ".join(f"{r['name']}, {_by(r['size'])}" for r in rows[:8]) + "."
    # "The size of the box" is the box, not "size of the box".
    m = re.search(r"\b(?:size|sizes|dimensions?|measurements?|volume|weight|height|width|length|depth|taille|poids|hauteur|largeur|longueur) (?:of|de|du) (?:the |la |le |l'|my )?(?P<who>[\w ]+?)(?: in \w+| en \w+)?$", said) or re.search(
        r"\b(?:is|are|of|does|do|will|would|est|p[èe]se|mesure|de|du) (?:the |la |le |l'|my )?(?P<who>[\w ]+?)(?: weigh.*| need.*| take.*| use.*| printable| fit .*| in \w+| en \w+)?$", said
    )  # fmt: skip
    who = (m["who"] if m else "it").strip()
    try:
        name = resolve(who, look)[0]
    except InstantError:
        named = re.search(r"\bthe (?P<n>[a-z]+(?: \d+)?)(?: weigh\w*| need\w*| take\w*)?$", said)
        if named and named["n"] not in ("part", "thing", "object", "model", "piece", "whole", "size", "weight", "volume", "drawing", "scene") and re.search(rf"\b{re.escape(named['n'])}$", who):
            raise
        name = resolve("it", look)[0]
    r = next(r for r in rows if r["name"] == name)
    if re.search(r"weigh|heavy|weight|p[èe]se|poids|how much (?:plastic|filament|material|pla|petg|abs)|combien de (?:plastique|filament)", said):
        stuff = next((w for w in _GRAMS if re.search(rf"\b{w}\b", said)), "pla")
        grams = r["volume"] / 1000 * _GRAMS[stuff]
        return f"{name} is about {grams:.3g} g in {stuff.upper() if len(stuff) < 5 and stuff not in ('or', 'alu', 'bois', 'wood', 'gold') else stuff}, printed solid. With less filling it is lighter." if stuff in ("pla", "petg", "abs", "plastic") else f"{name} is about {grams:.3g} g in {stuff}."
    if re.search(r"printable|can (?:i|you|it be) print|fit (?:on|in)|imprim", said):
        fits = sorted(r["size"])[-1] <= 250 and sorted(r["size"])[-2] <= 220
        return f"{name} measures {_by(r['size'])}. " + ("That fits on a usual printer (220 by 220 by 250 mm)." if fits else "That is too big for a usual printer (220 by 220 by 250 mm).") + " I can't tell whether it needs supports. Say “export it for printing”."
    if "volume" in said:
        return f"{name} has a volume of {r['volume'] / 1000:.4g} cubic centimeters."
    if r["holes"]:
        return f"{name} measures {_by(r['size'])}, with {r['holes']} hole{'s' if r['holes'] > 1 else ''}."
    return f"{name} measures {_by(r['size'])}."


# ------------------------------------------------------------- the way into it


def running() -> list[int]:
    from . import desktop

    return [p for p, name in desktop.programs().items() if name.casefold() == "freecad.exe"]


def _linked(pid: int) -> bool:
    if sys.platform != "win32":
        return False
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenFileMappingW.restype = ctypes.c_void_p
    found = kernel.OpenFileMappingW(0x4, False, rf"Local\Apollo.FreeCAD.{pid}")
    if found:
        kernel.CloseHandle(ctypes.c_void_p(found))
    return bool(found)


def linked() -> int | None:
    return next((p for p in running() if _linked(p)), None)


async def ask(pid: int, what: str, most: float = 25.0, **more) -> dict:
    """One request to in_freecad.py, and its answer."""
    key = uuid.uuid4().hex
    data = json.dumps({"id": key, "what": what, **more}).encode()
    if len(data) > (1 << 20) - 5:
        raise InstantError("That is too much at once.")
    with mmap.mmap(-1, 1 << 20, tagname=rf"Local\Apollo.FreeCAD.{pid}") as shared:
        shared[0] = 0
        shared[1:5] = len(data).to_bytes(4, "little")
        shared[5 : 5 + len(data)] = data
        shared[0] = 1
        ends = time.monotonic() + most
        while shared[0] != 2:
            if time.monotonic() > ends:
                shared[0] = 0
                raise InstantError("FreeCAD does not answer. It may be busy, or wait for you in a window of its own.")
            await asyncio.sleep(0.01)
        said = json.loads(shared[5 : 5 + int.from_bytes(shared[1:5], "little")])
        shared[0] = 0
    if said.get("id") != key:
        raise InstantError("FreeCAD answered something else. Say it again.")
    if "error" in said:
        raise InstantError(f"FreeCAD could not do it: {said['error']}.")
    return said["ok"]


_INIT = "# Apollo: does in FreeCAD what is said. Put here after a yes; delete this folder to take it out.\nimport apollo_in_freecad\n\napollo_in_freecad.register()\n"


def _homes() -> list[Path]:
    """Where the FreeCADs this user has used look for add-ons."""
    if own := os.environ.get("FREECAD_USER_HOME"):  # FreeCAD itself goes by it, and by nothing else then
        return [Path(own) / "Mod" / "Apollo"]
    base = Path(os.environ.get("APPDATA") or "") / "FreeCAD"
    versions = [p for p in base.glob("v*-*") if (p / "user.cfg").is_file()]
    return [p / "Mod" / "Apollo" for p in versions or ([base] if (base / "user.cfg").is_file() else [])]


def installed() -> bool:
    homes = _homes()
    return bool(homes) and all((h / "InitGui.py").is_file() and (h / "apollo_in_freecad.py").is_file() for h in homes)


def _me() -> bytes:
    return Path(__file__).with_name("in_freecad.py").read_bytes()


async def install() -> None:
    homes = _homes()
    if not homes:
        raise InstantError("I did not find FreeCAD's own folder. Open FreeCAD once, then ask me again.")
    for home in homes:
        home.mkdir(parents=True, exist_ok=True)
        (home / "apollo_in_freecad.py").write_bytes(_me())
        (home / "InitGui.py").write_text(_INIT, "utf-8")


async def renew(pid: int, look: dict) -> dict:
    """FreeCAD still runs the script of an older Apollo: it takes the new one."""
    if look.get("made") == hashlib.sha256(_me()).hexdigest()[:16] or pid in _renewed:
        return look
    _renewed.add(pid)
    for home in _homes():
        there = home / "apollo_in_freecad.py"
        try:
            if there.exists() and there.read_bytes() != _me():
                there.write_bytes(_me())
        except OSError:
            return look
    try:
        await ask(pid, "renew")
        await asyncio.sleep(0.3)
        return await ask(pid, "look")
    except InstantError:
        return look


# --------------------------------------------------------------- what is for it


_SOMETHING_ELSE = re.compile(r"\b(?:apollo|freefall|you|your|yourself|computer|pc|windows|discord|spotify|steam|brave|browser|internet|wi-?fi|weather|email|e-mail|message|friend|music|song|volume|money|cook|recipe|minecraft|unity|blender|godot|paint|excel|word|youtube|google|chatgpt|phone number|today|tomorrow|vous|ordinateur|m[ée]t[ée]o|musique|he|she|they|president|capital)\b", _I)


def _of_freecad(said: str) -> bool:
    """A question that is about this program, as far as the words tell."""
    return not _SOMETHING_ELSE.search(re.sub(r"^how (?:do|can|would|should|could) you(?= (?:make|create|draw|cut|pad|pocket|extrude|round|chamfer|hollow|mirror|copy|move|turn|rotate|put|add|delete|change|edit|open|close|select|measure|export|attach|join|combine|drill|revolve|constrain|trim)\b)", "how do I", said, flags=_I))


def understood(text: str) -> tuple[str, ...] | None:
    said = _plain(text)
    if m := _UNDO.match(said):
        n = {"twice": 2, "two": 2, "three": 3}.get(m["n"] or "", None) or int(m["n"] or 1)
        return ("redo" if m["redo"] else "undo", str(min(n, 20)))
    if _WRONG.match(said):
        return ("wrong",)
    if _CHOSEN.match(said):
        return ("chosen",)
    if _USE.match(said):
        return ("use",)
    for how, pattern in (("keys", _KEYS_OF), ("does", _DOES), ("where", _WHERE), ("how", _HOW)):
        if pattern.match(said):
            return (how,) if _of_freecad(said) else None
    if _ASKS.match(said):
        return ("ask",)
    if ops := match(text):
        return ("do", json.dumps(ops))
    bare = re.match(r"(?:an?|une?) .*\d", said, _I) and not said.casefold().startswith("a few")
    if bare and (thing := makes(f"make {said}")) and thing[0] and ready(thing[0]):
        return ("make",)  # "an L of 40 by 40"
    if (thing := makes(text)) and thing[0]:
        # "I need a break": only what he has. "Make a hammer": he says that he has none.
        sure = re.match(r"(?:make|build|design|model|construct|create|cr[ée]e|fais|construis|con[çc]ois|mod[ée]lise)", said, _I) and len(thing[0].split()) <= 4 and not _NO_PART.search(thing[0])
        if sure or ready(thing[0], "N" in thing[1]):
            return ("make",)
    return None


def read(session, text: str, window: bool = True) -> Intent | None:
    """FreeCAD is in front, or named in the request, and this is for it.
    `window`: also what is asked about FreeCAD's own window (uimap.py)."""
    if getattr(session, "platform", None) != "windows" or not getattr(session, "owner", False) or len(text) > 400:
        return None
    here = re.sub(r"\W", "", str(session.front_app() or "")).casefold().startswith("freecad")
    if not here and not _IN.search(" ".join(text.split()).strip(" .!?,")):
        return None
    how = understood(text)
    if here and how is None and (about := uimap.asks(text)) is not None and about[0] == "how" and way(about[1]) is not None:
        how = ("how",)  # "where do I record a macro"
    size = _SIZE_ALONE.match(_plain(text))  # "a 5mm diameter": a size, never the name of a menu
    if window and here and not size and not _IN.search(text) and (about := uimap.asks(text)) is not None and about[0] != "how" and (how is None or about[0] != "name") and (linked() is not None or not _declined):
        # Only what the window really has: else as before (run, below).
        if how is None or about[0] == "menu" or about[0] not in ("press", "where", "does", "keys") or uimap.word("freecad", about[1], "panel", "workbench", "word") and how[0] in ("do", "where", "does", "how"):
            return Intent("freecad", text=text, keys=("window", json.dumps(about), json.dumps(how)))
    if how is None and time.monotonic() - _hole_at < 90 and (m := size) and (m["nu"] or re.search(r"diam|wide|width|large", text, _I)):
        how = ("do", json.dumps([{"do": "drill", "wide": value(m["n"], m["nu"])}]))  # "put a hole" ... "a 5mm diameter"
    if how is None:
        return None
    if how[0] in ("undo", "redo") and (time.monotonic() > _undone_until or linked() is None):
        return None  # Ctrl+Z does the user's own
    if linked() is None and (_declined or how[0] == "make" and not here):
        return None  # as before: with the mouse and the keys
    return Intent("freecad", text=text, keys=how)


# ------------------------------------------------------------------- doing it


def _file(name: str, kind: str) -> str:
    """A new file in Documents\\FreeCAD; one that is there is never written over."""
    home = Path.home()
    base = next((p for p in (home / "Documents", home / "OneDrive" / "Documents") if p.is_dir()), home)
    folder = base / "FreeCAD"
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^\w -]", "", name).strip()[:40] or "part"
    path, n = folder / f"{name}.{kind}", 1
    while path.exists():
        n += 1
        path = folder / f"{name} {n}.{kind}"
    return str(path)


def _drawing(title: str) -> str:
    """The name of the drawing in front, "" for none or one never saved."""
    name = re.split(r" [-–—] ", title)[0].strip(" *")
    return "" if re.match(r"(?:FreeCAD\b|Unnamed\d*$|Sans ?nom\d*$|Start page|Page de d[ée]marrage)", name, _I) else name


async def _started_with(pid: int) -> str:
    """The file FreeCAD was opened with, by a double click."""
    if sys.platform != "win32":
        return ""
    ask = f'(Get-CimInstance Win32_Process -Filter "ProcessId={int(pid)}").CommandLine'
    try:
        run = await asyncio.create_subprocess_exec("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ask, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        async with asyncio.timeout(8):
            said = (await run.communicate())[0].decode("utf-8", "replace")
    except (OSError, TimeoutError):
        return ""
    found = re.search(r'"([A-Za-z]:[^"]+\.FCStd)"|(?<=\s)([A-Za-z]:\S+\.FCStd)', said, _I)
    return (found[1] or found[2]) if found else ""


def _recent(name: str) -> str:
    """Its file, out of FreeCAD's own list of the last ones: the title has only
    the name. FreeCAD writes that list when it closes."""
    stem = name.casefold()
    for home in _homes():
        try:
            config = (home.parent.parent / "user.cfg").read_text("utf-8", "replace")
        except OSError:
            continue
        for path in re.findall(r'<FCText Name="MRU\d+">([^<]+\.FCStd)</FCText>', config, _I):
            if stem and Path(path).stem.casefold() == stem.removesuffix(".fcstd") and Path(path).is_file():
                return path
    return ""


def _launch(program: str, file: str) -> None:
    subprocess.Popen([program, *([file] if file else [])], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


async def restart(session) -> None:
    """FreeCAD closed by its own way (it asks about what is not saved) and
    opened again with the same file, joined this time."""
    from . import games
    from . import windows_tasks as tasks

    rows = [w for w in await tasks.windows() if tasks._process(w) == "freecad"]
    window = next((w for w in rows if w.get("hasFocus")), rows[0] if len(rows) == 1 else None)
    if window is None:
        raise InstantError("I can't tell which FreeCAD you mean: there are several. Click the one, and ask me again." if rows else "FreeCAD is not open any more. Say “open FreeCAD”.")
    program = games.program(window.get("handle"))
    if Path(program).name.casefold() != "freecad.exe":
        raise InstantError("I did not find where FreeCAD is installed. Close it and open it again: then I can work inside it.")
    name = _drawing(str(window.get("title") or ""))
    opened = [await _started_with(p) for p in await asyncio.to_thread(running)] if name else []
    tasks.check(session)
    await tasks.cli("command", "--id", str(uuid.UUID(window["id"])), "close")
    for i in range(900):
        if not await asyncio.to_thread(running):
            break
        if i == 20:
            await session.emit("say", text="FreeCAD asks whether to save. Choose there, and I go on.")
        await asyncio.sleep(0.1)
    else:
        raise InstantError("FreeCAD stays open, so I left it. Ask me again when it is closed.")
    file = next((f for f in opened if Path(f).stem.casefold() == name.casefold() and Path(f).is_file()), "") or _recent(name) if name else ""
    await asyncio.to_thread(_launch, program, file)
    joined = False
    for _ in range(600):
        if (pid := await asyncio.to_thread(linked)) is not None:
            joined = True
            await asyncio.sleep(0.5)
            if name and not file:
                raise InstantError(f"FreeCAD is open again, but I did not find the file of “{name}”. Open it, and say it once more.")
            if not file or (await ask(pid, "look")).get("file"):
                return
        await asyncio.sleep(0.1)
    if joined:
        return
    raise InstantError("FreeCAD opens again, but I could not join it yet. Say it once more in a moment.")


async def run(session, b, intent: Intent) -> str | None:
    from . import windows_tasks as tasks

    global _undone_until, _declined, saved, _hole_at
    tasks.check(session)
    how, *more = intent.keys
    pid = await asyncio.to_thread(linked)
    if pid is None:
        if not await asyncio.to_thread(running):
            raise InstantError("FreeCAD is not open. Say “open FreeCAD” first.")
        there = await asyncio.to_thread(installed)

        async def yes(s):
            if not there:
                await install()
            await restart(s)
            return await run(s, None, intent)

        _declined = True  # asked once; without a yes it goes on with the mouse
        if there:
            raise Question("FreeCAD was open before I could join it. Shall I close it, open it again with the same file, and then do it? FreeCAD asks you first if something is not saved. Say yes or no.", [("", yes)])
        raise Question("I can work inside FreeCAD itself, fast and without the mouse, with a small add-on of mine in its own folder. Shall I put it there, open FreeCAD again, and then do it? FreeCAD asks you first if something is not saved. Say yes or no.", [("", yes)])
    if how in ("undo", "redo"):
        for _ in range(int(more[0])):
            await ask(pid, "undo", redo=how == "redo")
        return "Taken back." if how == "undo" else "Done again."
    look = await renew(pid, await ask(pid, "look"))
    if how == "window":
        about, other = json.loads(more[0]), json.loads(more[1])
        if (known := await uimap.answer(uimap.FreeCAD(pid), session, tuple(about), intent.text)) is not None or other is None:
            return known
        how, *more = other
    if how in ("where", "keys", "does", "use", "how"):
        return await tools(session, pid, how, intent.text, look)
    if how in ("ask", "wrong", "chosen"):
        return {"ask": lambda: answers(intent.text, look), "wrong": lambda: problems(look), "chosen": lambda: chosen(look)}[how]()
    if how == "make":
        return await _make(session, pid, intent.text, look)
    said: list[str] = []
    for plain in json.loads(more[0]):
        op = settle(plain, look)
        if "ok" in (look.get("panel") or []) and op["do"] not in ("press", "view", "select", "pick", "save", "export", "command"):
            # A panel of FreeCAD's own waits: its number would win over this one.
            if op["do"] != "step" or not any(r["name"] == op["step"] and r.get("edited") for r in look["steps"]):
                raise InstantError("A panel is still open in FreeCAD. Say “press OK” to keep what is in it, or “press cancel”, and then say it again.")
            await ask(pid, "do", ops=[{"do": "press"}], title="")
            await asyncio.sleep(0.2)
        if op["do"] == "press" and not look.get("panel") and not any(r.get("edited") for r in look.get("steps") or []):
            await asyncio.sleep(0.35)  # it may just be coming up
        if op["do"] == "export":
            op["path"] = _file(op.pop("name", "") or op["who"][0], op["kind"])
        elif op["do"] == "save" and (op.get("name") or not look.get("file")):
            name = op.pop("name", "") or (look["objects"][0]["name"] if look.get("objects") else "drawing")
            op["path"] = _file(name, "FCStd")
        got = await ask(pid, "do", 120.0 if op["do"] == "export" else 40.0, ops=[op], title=intent.text[:50])
        if got["failed"]:
            raise InstantError(f"FreeCAD could not do it: {got['failed'][0][1]}." + (" The rest was done." if said else ""))
        after = await ask(pid, "look")
        if op["do"] in ("hole", "drill"):
            _hole_at = time.monotonic()
        if op["do"] not in ("view", "select", "save", "export", "new", "pick", "press", "edit"):
            _undone_until = time.monotonic() + UNDO_S
        if got["new"] or op.get("who"):
            _last[:] = got["new"] or [n for n in op["who"] if op["do"] != "delete"]
        if op["do"] in ("save", "export"):
            path = Path(op.get("path") or look.get("file") or "")
            if not path.is_file():
                raise InstantError("FreeCAD wrote no file.")
            saved = str(path)
            said.append(f"Saved {path.name} in {path.parent.name}.")
        else:
            if op["do"] == "delete" and (left := [r["name"] for r in after.get("objects") or [] if r["name"] in op["who"]]):
                raise InstantError(f"I could not delete {_and([f'“{n}”' for n in left])}: it is still in the drawing. If a panel with OK is open in FreeCAD, say “press OK” first.")
            said.append(told(op, got["new"], look, after))
        look = after
    return " ".join(x for x in said if x) or "Okay."
