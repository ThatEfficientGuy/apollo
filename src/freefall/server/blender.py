"""Blender by voice: "add a red sphere on top of the cube", "make it twice as
big", "cut a hole", "look from the front", "export it for printing". What is
said becomes a few fixed actions, done inside Blender by in_blender.py without
the mouse. For more ("build a small castle") the model makes the list, and
each part appears as soon as it is thought of. A request is one undo step."""

from __future__ import annotations

import asyncio
import ctypes
import difflib
import hashlib
import json
import math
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
from . import pc
from .questions import Question

_I = re.I
_LEAD = re.compile(r"^(?:(?:okay|ok|so|now|then|and|also|hey|apollo|please|can you|could you|i want you to|i want to|i'd like to|i would like to|let's|just|alors|tu peux|peux[- ]tu|je veux que tu|je veux|j'aimerais|maintenant|puis|et|bon)[\s,]+)+", _I)
_END = re.compile(r"(?:[\s,]+(?:please|now|for me|again|s'il te pla[iî]t|stp|maintenant))+$", _I)
_IN = re.compile(r"^(?:in|on|dans|sur) blender[\s,]+|[\s,]+(?:in|on|dans|sur) blender$", _I)
_THE = r"(?:(?:the|my|this|that|a|an|le|la|les|mon|ma|mes|ce|cet|cette|un|une|to|of|du|de|des) +|l'|d')*"

_KINDS = {
    "cube": r"cubes?|box(?:es)?|blocks?|bricks?|bo[iî]tes?|blocs?|briques?|cuboids?", "sphere": r"(?:uv )?sph[eè]res?|balls?|boules?|balles?", "icosphere": r"ico ?spheres?", "cylinder": r"cylind(?:er|re)s?|columns?|pillars?|colonnes?|piliers?", "cone": r"c[oô]nes?|kones?",
    "pyramid": r"pyramids?|pyramides?", "torus": r"torus(?:es)?|tores?|do(?:ugh)?nuts?|rings?|anneaux?|beignets?", "tube": r"tubes?|pipes?|tuyaux?", "plane": r"planes?|plans?|floors?|grounds?|sols?", "circle": r"circles?|dis[ck]s?|cercles?|disques?",
    "monkey": r"monkeys?(?: heads?)?|suzannes?|singes?|t[êe]tes? de singe", "text": r"texts?|words?|textes?", "camera": r"cameras?|cam[ée]ras?", "sun": r"suns?|sun ?lights?|soleils?", "spot": r"spots?|spot ?lights?", "area": r"area ?lights?", "point": r"(?:point )?(?:lights?|lamps?|bulbs?)|lumi[èe]res?|lampes?",
    "empty": r"empt(?:y|ies)|vides?", "star": r"stars?|[ée]toiles?", "heart": r"hearts?|c(?:oe|œ)urs?", "arrow": r"arrows?|fl[èe]ches?", "hexagon": r"hexagons?|hexagones?", "roof": r"roofs?|wedges?|prisms?|toits?|prismes?", "dome": r"domes?|hemispheres?|half spheres?|d[ôo]mes?", "grid": r"grids?|grilles?", "gear": r"gears?|cogs?|engrenages?",
}  # fmt: skip
_KIND = re.compile(rf"\b(?:{'|'.join(f'(?P<{k}>{v})' for k, v in _KINDS.items())})\b", _I)
_COLOURS = {
    "light blue": "#7EC8F2", "sky blue": "#87CEEB", "bleu clair": "#7EC8F2", "bleu ciel": "#87CEEB", "dark blue": "#12306B", "navy blue": "#12306B", "navy": "#12306B", "bleu foncé": "#12306B", "light green": "#8EDB7C", "vert clair": "#8EDB7C", "dark green": "#1F5B2A", "vert foncé": "#1F5B2A",
    "dark red": "#7A1010", "rouge foncé": "#7A1010", "light grey": "#D0D3D6", "light gray": "#D0D3D6", "gris clair": "#D0D3D6", "dark grey": "#3C4043", "dark gray": "#3C4043", "gris foncé": "#3C4043", "light brown": "#B07B4A", "dark brown": "#4A2C17", "marron clair": "#B07B4A",
    "red": "#D92B2B", "rouge": "#D92B2B", "green": "#2E9E44", "vert": "#2E9E44", "verte": "#2E9E44", "blue": "#1F6FEB", "bleu": "#1F6FEB", "bleue": "#1F6FEB", "yellow": "#FFD21F", "jaune": "#FFD21F", "orange": "#F58220", "purple": "#8E3BC9", "violet": "#8E3BC9", "violette": "#8E3BC9",
    "pink": "#FF6FB5", "rose": "#FF6FB5", "black": "#0B0B0C", "noir": "#0B0B0C", "noire": "#0B0B0C", "white": "#FFFFFF", "blanc": "#FFFFFF", "blanche": "#FFFFFF", "grey": "#8A8D91", "gray": "#8A8D91", "gris": "#8A8D91", "grise": "#8A8D91", "brown": "#7A4B25", "marron": "#7A4B25", "brun": "#7A4B25", "beige": "#E3D3B0",
    "turquoise": "#23C9C0", "cyan": "#19D3E6", "magenta": "#E0218A", "tan": "#D2B48C", "cream": "#F5EBD0", "crème": "#F5EBD0", "maroon": "#6B1A22", "bordeaux": "#6B1A22", "lime": "#9BE22D", "teal": "#0F8B8D", "salmon": "#FA8072", "lavender": "#B9A7E8", "khaki": "#9A8F5B",
}  # fmt: skip
_COLOUR = rf"(?:{'|'.join(sorted(_COLOURS, key=len, reverse=True))})"
_LOOKS = {  # what is said: (look, colour of it)
    "gold": ("metal", "#F2B632"), "golden": ("metal", "#F2B632"), "or": ("metal", "#F2B632"), "silver": ("metal", "#D7DADD"), "argent": ("metal", "#D7DADD"), "chrome": ("metal", "#E8EAEC"), "copper": ("metal", "#C4703C"), "cuivre": ("metal", "#C4703C"), "bronze": ("metal", "#A8743A"), "steel": ("metal", "#9AA3AB"),
    "wood": ("matte", "#8A5A2B"), "wooden": ("matte", "#8A5A2B"), "bois": ("matte", "#8A5A2B"), "stone": ("matte", "#8B8880"), "pierre": ("matte", "#8B8880"), "concrete": ("matte", "#A5A5A0"), "béton": ("matte", "#A5A5A0"), "glass": ("glass", None), "verre": ("glass", None), "transparent": ("glass", None), "see-through": ("glass", None), "water": ("glass", "#7EC8F2"),
    "metal": ("metal", None), "metallic": ("metal", None), "métal": ("metal", None), "métallique": ("metal", None), "shiny": ("shiny", None), "glossy": ("shiny", None), "brillant": ("shiny", None), "brillante": ("shiny", None), "matte": ("matte", None), "mat": ("matte", None), "plastic": ("plastic", None), "plastique": ("plastic", None),
    "glow": ("glow", None), "glowing": ("glow", None), "luminous": ("glow", None), "neon": ("glow", None), "lumineux": ("glow", None), "lumineuse": ("glow", None),
}  # fmt: skip
_LOOK = rf"(?:{'|'.join(sorted(_LOOKS, key=len, reverse=True))})"
_NUMBER = r"(?:-?\d+(?:[.,]\d+)?|" + "|".join(sorted((re.escape(w) for w in pc._NUMBERS if w not in ("a", "an", "un", "une", "half an", "a couple of", "une demi")), key=len, reverse=True)) + r"|half|a half|a couple)"
_UNIT = r"(?:(?P<{0}>mm|millimet(?:er|re)s?|millim[èe]tres?|cm|centimet(?:er|re)s?|centim[èe]tres?|m|met(?:er|re)s?|m[èe]tres?|units?|unit[ée]s?|blender units?|inch(?:es)?))?"
_ALL = r"(?:everything|every(?:thing| object)s?|all(?: (?:of (?:it|them)|(?:the )?objects?|the things))?|the whole (?:scene|thing)|tout(?:es? les objets| les objets)?)"
_IT = r"(?:it|this|that|them|these|those|this one|that one|the (?:selection|selected (?:one|objects?|things?|parts?))|(?:the |this |that )?object|le|la|les|l'|[çc]a|celui-[cl][ia]|la s[ée]lection|l'objet)"

ADDON = "apollo_blender.py"
_undone_until = 0.0  # what Apollo did last can be taken back until then
_declined = False
saved = ""  # the file that was written last (printing.py)
_renewed: set[int] = set()
UNDO_S = 900.0


def _plain(text: str) -> str:
    text = " ".join(text.replace("’", "'").replace("“", '"').replace("”", '"').split()).strip(" .!?,")
    text = _END.sub("", _LEAD.sub("", _IN.sub("", text))).strip(" .!?,")
    text = re.sub(r"^(\w+)-(le|la|les|moi)\b(?:-moi\b)?", r"\1 \2", text)  # "rends-le rouge"
    text = re.sub(r"\b(slowly|quickly|fast) (?=(?:around|on|along) )", "", text) + (" " + m[1] if (m := re.search(r"\b(slowly|quickly|fast) (?=(?:around|on|along) )", text)) else "")
    return _END.sub("", _LEAD.sub("", _IN.sub("", text))).strip(" .!?,")


def value(word: str, unit: str = "") -> float:
    """"two and a half", "20 cm": in metres (1 when no unit is said)."""
    w = word.casefold().replace(",", ".").strip()
    n = float(w) if re.fullmatch(r"-?\d+(?:\.\d+)?", w) else {"half": 0.5, "a half": 0.5, "a couple": 2}.get(w, pc._NUMBERS.get(w, 1))
    u = (unit or "").casefold()
    return n * (0.001 if u.startswith("mm") or u.startswith("milli") else 0.01 if u.startswith("c") else 0.0254 if u.startswith("inch") else 1)


def look_of(words: str) -> dict:
    """The colour and the surface in "a shiny red" or "dark blue glass"."""
    out: dict = {}
    if m := re.search(rf"\b({_LOOK})\b", words, _I):
        out["look"], colour = _LOOKS[m[1].casefold()]
        if colour:
            out["color"] = colour
    if m := re.search(rf"\b({_COLOUR})\b", words, _I):
        out["color"] = _COLOURS[m[1].casefold()]
    return out


# ---------------------------------------------------------------- understanding

_ADD = re.compile(r"^(?:add|create|make|build|construct|draw|generate|insert|construis|dessine[rz]?|put(?: in)?|place|give me|spawn|new|model|i need|ajoute[rz]?|cr[ée]e[rz]?|mets(?:-moi)?|fais(?:-moi)?|place[rz]?|rajoute[rz]?)(?: me| moi)? (?P<what>.+)$", _I)
_COUNT = re.compile(rf"^(?:(?:a|an|the|one|another|some|un|une|le|la|encore un|encore une|un autre|une autre)\b|(?P<n>{_NUMBER})\b)?\s*(?:more |new |other |autres? |nouve(?:au|lle)s? )?", _I)
_BIGNESS = {"tiny": 0.4, "very small": 0.4, "small": 1.0, "little": 1.0, "medium": 2.0, "big": 4.0, "large": 4.0, "huge": 10.0, "very big": 8.0, "giant": 10.0, "petit": 1.0, "petite": 1.0, "grand": 4.0, "grande": 4.0, "gros": 4.0, "grosse": 4.0, "énorme": 10.0, "minuscule": 0.4}
_BIG = rf"(?:{'|'.join(sorted(_BIGNESS, key=len, reverse=True))})"
_BESIDE = r"(?P<side>(?:to the |on the |[àa] )?(?:left|right|gauche|droite)(?: side)?(?: of)?|next to|beside|near|by|behind|in front of|under(?:neath)?|below|above|over|[àa] c[ôo]t[ée](?: de)?|derri[èe]re|devant|sous|au[- ]dessus(?: de)?)"
_SIDES = (("left", r"left|gauche"), ("right", r"right|droite|next|beside|near|by|c[ôo]t[ée]"), ("back", r"behind|derri"), ("front", r"front|devant"), ("bottom", r"under|below|sous"), ("top", r"above|over|dessus"))


def _side(words: str) -> str:
    return next(side for side, pattern in _SIDES if re.search(pattern, words, _I))


def _where(words: str) -> dict | None:
    """"on top of the cube", "on the floor", "in the middle"."""
    w = words.strip(" ,")
    if re.fullmatch(rf"(?:on|onto|down (?:on|to)|to|sur|au) {_THE}(?:floor|ground|sol|terre)|(?:down )?par terre", w, _I):
        return {"on": "floor"}
    if re.fullmatch(rf"(?:in|at|to|into|au|dans) {_THE}(?:very )?(?:middle|cent(?:er|re)|origin|milieu|z[ée]ro)(?: of (?:the )?(?:scene|world|grid))?", w, _I):
        return {"at": [0, 0, None]}
    if m := re.fullmatch(rf"(?:at|to|[àa]|en) (?P<x>{_NUMBER})[ ,]+(?P<y>{_NUMBER})(?:[ ,]+(?P<z>{_NUMBER}))?", w, _I):
        return {"at": [value(m["x"]), value(m["y"]), value(m["z"]) if m["z"] else None]}
    if m := re.fullmatch(rf"(?:on|onto|to|against|sur|[àa]) (?:the |la |le )?(?P<side>front|back|left|right|bottom|devant|derri[èe]re|gauche|droite)(?: side| face)? (?:of|de|du) (?P<who>.+)", w, _I):
        return {"stick": m["who"], "side": _side(m["side"]) if not re.match("bottom", m["side"], _I) else "bottom"}
    if m := re.fullmatch(rf"(?:on(?:to)?(?: the)? (?:top|tip) of|on(?:to)?|upon|sur|en haut de|au sommet de) (?P<who>.+)", w, _I):
        return {"on": m["who"]}
    if m := re.fullmatch(rf"{_BESIDE} (?P<who>.+)", w, _I):
        return {"beside": m["who"], "side": _side(m["side"])}
    return None


def _size(words: str) -> dict | None:
    """"2 meters tall", "3 by 2 by 1", "20 cm"."""
    w = words.strip(" ,")
    if m := re.fullmatch(rf"(?P<x>{_NUMBER})\s?{_UNIT.format('ux')} (?:by|x|times|sur|par|fois) (?P<y>{_NUMBER})\s?{_UNIT.format('uy')}(?: (?:by|x|times|sur|par|fois) (?P<z>{_NUMBER})\s?{_UNIT.format('uz')})?", w, _I):
        unit = m["uz"] or m["uy"] or m["ux"] or ""
        x, y = value(m["x"], m["ux"] or unit), value(m["y"], m["uy"] or unit)
        return {"size": [x, y, value(m["z"], m["uz"] or unit) if m["z"] else y]}
    if m := re.fullmatch(rf"(?P<n>{_NUMBER})\s?{_UNIT.format('u')} (?P<how>tall|high|wide|long|deep|thick|across|big|de haut(?:eur)?|de large(?:ur)?|de long(?:ueur)?|de profondeur|d'[ée]paisseur)", w, _I):
        return {"side_size": [_axis_of(m["how"]), value(m["n"], m["u"] or "")]}
    if m := re.fullmatch(rf"(?P<n>{_NUMBER})\s?{_UNIT.format('u')}", w, _I):
        return {"size": value(m["n"], m["u"] or "")}
    return None


def _axis_of(how: str) -> str:
    h = how.casefold()
    return "z" if re.search(r"tall|high|thick|haut|[ée]pais|height", h) else "y" if re.search(r"deep|profond|depth", h) else "all" if re.search(r"across|big", h) else "x"


def _add(what: str) -> list[dict] | None:
    """"two small red cubes on top of the sphere". None when a word is left
    that this does not know: then it is for the model."""
    what, name, text = what.strip(), None, None
    if m := re.search(r"[ ,]+(?:called|named|nomm[ée]e?|appel[ée]e?|that says|saying|reading|with the (?:word|text)s?|qui dit|avec le texte)[: ]+\"?(?P<x>[^\"]+?)\"?$", what, _I):
        said = re.search(r"called|named|nomm|appel", m[0], _I)
        name, text, what = (m["x"], None, what[: m.start()]) if said else (None, m["x"], what[: m.start()])
    if m := re.match(r"^(?:(?:a|the|some|un|du|le) )?(?:3d )?(?:text|word|texte|mot)s? \"?(?P<x>[^\"]+?)\"?$", what, _I):
        text, what = m["x"], "text"
    m = _KIND.search(what)
    if thing := _thing(what, name if not text else None):
        return thing
    if not m:
        return None
    kind = next(k for k, v in m.groupdict().items() if v)
    many = re.search(r"s$|x$", m[0], _I) and kind not in ("torus",)
    before, after = what[: m.start()].strip(), what[m.end() :].strip(" ,")
    op: dict = {"do": "add", "kind": kind}
    c = _COUNT.match(before)
    n = value(c["n"]) if c["n"] else 1
    if c["n"]:
        op["count"] = int(n)
    elif many and re.match(r"some|des", before, _I):
        op["count"] = 3
    rest = before[c.end() :]
    if big := re.search(rf"\b({_BIG})\b", rest, _I):
        op["size"] = _BIGNESS[big[1].casefold()]
        rest = rest.replace(big[0], " ", 1)
    op.update(look_of(rest))
    rest = re.sub(rf"\b(?:{_COLOUR}|{_LOOK}|and|very|nice|simple|3d|new|of|coloured|colored|made|primitive|mesh|de|en)\b", " ", rest, flags=_I)
    if rest.strip(" ,"):
        return None
    while after:
        after = after.strip(" ,")
        if m := re.match(rf"^(?:primitive|mesh|shape|object|light)\b", after, _I):
            after = after[m.end() :]
        elif m := re.match(rf"^(?:in|en|of|made of|that is|which is|painted|de couleur|with a)? ?(?P<c>(?:(?:light|dark|shiny|bright) )?(?:{_COLOUR}|{_LOOK})(?: (?:colou?r|glass|metal|material|plastic|wood))?)\b", after, _I):
            if not (found := look_of(m["c"])):
                return None
            op.update(found)
            after = after[m.end() :]
        elif m := re.match(r"^(?:all )?(?:in a|en) (?:(?P<row>row|line|ligne|rang[ée]e)|(?P<ring>circle|ring|cercle|rond))\b", after, _I):
            if m["ring"]:
                op["ring"] = True
            after = after[m.end() :]
        elif m := re.match(rf"^(?:(?:of|with a|with|that is|which is|de|d'une|avec une?) )?(?:size|height|width|radius|diameter|length|taille|hauteur|largeur|rayon|diam[èe]tre|longueur)?(?: (?:of|de|is))? ?(?P<s>(?:{_NUMBER})\s?{_UNIT.format('u1')}(?:(?: (?:by|x|sur|par) {_NUMBER}\s?{_UNIT.format('u2')})+| (?:tall|high|wide|long|deep|thick|across|big|de haut|de large|de long))?)(?= |$)", after, _I):
            if (size := _size(m["s"])) is None:
                return None
            if re.search(r"radius|rayon", m[0], _I) and isinstance(size.get("size"), float | int):
                size["size"] *= 2
            if m2 := re.search(r"height|hauteur|width|largeur|length|longueur", m[0], _I):
                size = {"side_size": ["z" if re.match(r"h", m2[0], _I) else "x", size.get("size")]}
            op.update(size)
            after = after[m.end() :]
        elif m := re.match(rf"^(?P<w>(?:on|onto|upon|sur|at|in|au|[àa]|en haut de|next to|beside|near|behind|in front of|under|below|above|over|to the|dans|derri[èe]re|devant|sous|par terre)\b.*)$", after, _I):
            if (where := _where(m["w"])) is None:
                return None
            op.update(where)
            after = ""
        else:
            return None
    if name:
        op["name"] = name.strip()[:40]
    if text:
        op["text"] = text.strip()
    if kind == "text" and not text:
        return None
    return [op]


def _thing(what: str, name: str | None) -> list[dict] | None:
    """"three small blue cars next to the house", "a house with a red roof"."""
    from . import shapes

    c = _COUNT.match(what)
    count = int(value(c["n"])) if c["n"] else 1
    rest = what[c.end() :]
    if c["n"] is None and (m := re.match(r"(?:some|a few|a couple of|several|des|quelques|plusieurs) ", what, _I)):
        count, rest = 2 if "couple" in m[0] else 4, what[m.end() :]
    elif c["n"] is None and (m := re.match(r"(?:a |an |une )?(?:forest|for[êe]t|bunch|group|lot|crowd|row|line|circle|village|herd)(?: (?:of|d'|de) ?| )", what, _I)):
        count, rest = {"f": 14, "b": 5, "g": 5, "l": 10, "c": 10, "r": 5, "v": 6, "h": 6}[re.sub(r"^(?:a|an|une) ", "", m[0], flags=_I)[0].casefold()], what[m.end() :]
        rest = rest + (" in a row" if re.search(r"row|line", m[0], _I) else " in a circle" if "circle" in m[0].casefold() else " scattered")
    words = rest.split()
    for start in range(min(4, len(words))):
        for end in range(min(len(words), start + 5), start, -1):
            kind = shapes.called(" ".join(words[start:end]).strip(" ,"))
            if kind is None:
                continue
            before, after = " ".join(words[:start]), " ".join(words[end:]).strip(" ,")
            op: dict = {"do": "thing", "kind": kind, "name": name or kind.capitalize()}
            if big := re.search(rf"\b({_BIG})\b", before, _I):
                op["scale"] = {0.4: 0.35, 1.0: 0.6, 4.0: 1.8, 8.0: 2.5, 10.0: 3.0}.get(_BIGNESS[big[1].casefold()], 1.0)
                before = before.replace(big[0], " ", 1)
            op.update(look_of(before))
            if re.sub(rf"\b(?:{_COLOUR}|{_LOOK}|and|very|nice|cute|pretty|beautiful|simple|3d|new|low ?poly|little|old|cool|model|joli|jolie|beau|belle)\b", " ", before, flags=_I).strip(" ,"):
                continue
            if count == 1 and c["n"] is None and c[0].strip().casefold() in ("", "some") and re.search(r"[^s]s$|x$", words[end - 1].strip(" ,"), _I) and shapes.called(words[end - 1].strip(" ,")[:-1]):
                count = 3  # "add trees"
            if count > 1:
                op["count"] = count
            extra: list[dict] = []
            if op["kind"] in ("crown", "hat", "wizard hat") and re.fullmatch(r"(?:on|sur|to) .+", after, _I) and (where := _where(re.sub(r"^to ", "on ", after))):
                return [{**op, **where}]
            while after:
                after = after.strip(" ,")
                if m := re.match(r"^(?:and|et|with|avec|that has|having|de)\b(?: (?:a|an|the|its|un|une|le|la|les|des|du))? ?(?P<c>(?:light |dark |bright )?(?:\w+)) (?P<p>\w+)\b|^(?:with|avec|and|et)(?: (?:a|an|the|its|un|une|le|la|les|des|du))? ?(?P<p2>\w+) (?P<c2>\w+(?: (?:clair|fonc[ée])e?)?)\b", after, _I):
                    colour, part = (m["c"], m["p"]) if m["c"] else (m["c2"], m["p2"])
                    found, known = look_of(colour), shapes.part_called(kind, part)
                    if (not found or not known) and m["c"] and (known := shapes.part_called(kind, m["c"])):
                        found = look_of(m["p"])  # "un toit rouge"
                    if not found or not known:
                        if (extra := _along(after)) is None:
                            return None  # more than that: for the model
                        after = ""
                        continue
                    op.setdefault("more", {})[known] = found
                    after = after[m.end() :]
                elif m := re.match(rf"^(?:in|en|of|made of|painted)? ?(?P<c>(?:{_COLOUR}|{_LOOK}))\b", after, _I):
                    op.update(look_of(m["c"]))
                    after = after[m.end() :]
                elif m := re.match(r"^(?:all )?(?:in a|en) (?:(?P<row>row|line|ligne|rang[ée]e)|(?P<ring>circle|ring|cercle|rond))\b|^(?P<s>scattered|randomly|at random|everywhere|all over|here and there|around|partout|au hasard|[ée]parpill[ée]s?)(?: (?:placed|scattered|around|everywhere))?(?: (?:the )?(?:scene|ground|floor))?\b", after, _I):
                    if m["s"] and count > 1:
                        op["scatter"] = True
                    elif m["ring"]:
                        op["ring"] = True
                    after = after[m.end() :]
                elif m := re.match(rf"^(?:(?:of|with a|that is|which is|de) )?(?P<s>{_NUMBER}\s?{_UNIT.format('u')}(?: (?:tall|high|wide|long|big|de haut|de large|de long))?)(?= |$)", after, _I):
                    size = _size(m["s"]) or {}
                    if "side_size" in size and size["side_size"][0] == "z":
                        op["high"] = size["side_size"][1]
                    else:
                        op["size"] = size["side_size"][1] if "side_size" in size else size.get("size")
                    after = after[m.end() :]
                elif (where := _where(after)) is not None and "stick" not in where:
                    op.update(where)
                    after = ""
                else:
                    return None
            return [op, *extra]
    return None


def _along(words: str) -> list[dict] | None:
    """What comes with it: "with a lamp on it", "with two trees next to it",
    "with a hat"."""
    m = re.match(r"^(?:with|and|avec|et) (?P<x>.+?)(?: (?P<w>on (?:it|top(?: of it)?|the top)|(?:next to|beside|near|behind|in front of|around) it|dessus|[àa] c[ôo]t[ée]|autour))?$", words, _I)
    made = _thing(m["x"], None) if m else None
    if not made or len(made) > 1 or any(k in made[0] for k in ("on", "beside", "at")):
        return None
    if m["w"] is None:
        return [{**made[0], "on": "it"}] if made[0]["kind"] in ("crown", "hat", "wizard hat") else None
    if re.match(r"around|autour", m["w"], _I):
        return [{**made[0], "ring": True, "count": max(4, made[0].get("count", 1))}]
    return [{**made[0], **({"on": "it"} if re.match(r"on|dessus", m["w"], _I) else {"beside": "it", "side": _side(m["w"])})}]


_WAY = {"up": (0, 0, 1), "down": (0, 0, -1), "left": "left", "right": "right", "back": "away", "forward": "near", "haut": (0, 0, 1), "bas": (0, 0, -1), "gauche": "left", "droite": "right"}
_TO = r"(?:(?:to the |on the |towards? (?:the )?|vers (?:la |le )?|[àa] |en |to )?(?P<way>up(?:wards?)?|higher|down(?:wards?)?|lower|left|right|back(?:wards?)?|away(?: from me)?|forwards?|front|closer(?: to me)?|towards? me|haut|bas|gauche|droite|arri[èe]re|avant|plus haut|plus bas))"
_BY = rf"(?:(?:by |of |de |d')?(?:(?P<n>{_NUMBER})\s?{_UNIT.format('u')}|(?P<bit>a (?:little|tiny|small)? ?bit|slightly|a little|un peu|a lot|much|far|beaucoup)))"
_ON = r"(?:(?:on|around|along|about|over|sur|autour de|selon) (?:the |its |l'axe |l'|the axis )?(?P<axis>[xyz])(?:[- ]?axis| axe)?)"
_MOVE = re.compile(rf"^(?:move|push|pull|shift|slide|bring|put|lift|raise|lower|drag|d[ée]place[rz]?|bouge[rz]?|monte[rz]?|descends?|pousse[rz]?|l[èe]ve[rz]?|avance[rz]?|recule[rz]?)(?: (?P<who>.+?))??(?: {_ON.replace('<axis>', '<axis0>')})?(?:,? {_BY})?(?: {_TO})?(?:,? {_BY.replace('<n>', '<n2>').replace('<u>', '<u2>').replace('<bit>', '<bit2>')})?(?: {_ON})?$", _I)
_TURN = re.compile(rf"^(?P<verb>rotate|turn|spin|tilt|roll|tourne[rz]?|fais tourner|incline[rz]?|penche[rz]?)(?: (?P<who>.+?))??(?:,? (?:by |of |de )?(?P<n>-?\d+(?:[.,]\d+)?|{_NUMBER}) ?(?:°|degrees?|degr[ée]s?))?(?: {_TO})?(?: {_ON})?(?:,? (?:by |of |de )?(?P<n2>-?\d+(?:[.,]\d+)?) ?(?:°|degrees?|degr[ée]s?))?$", _I)
_MAKE = r"(?:make|turn|paint|colou?r|put|set|change|rends?|mets|peins|colorie[rz]?|fais|passe[rz]?)"
_BIGGER = {
    "bigger": 1.5, "larger": 1.5, "smaller": 1 / 1.5, "twice as big": 2, "two times bigger": 2, "twice the size": 2, "double the size": 2, "twice as large": 2, "three times bigger": 3, "three times as big": 3, "four times bigger": 4, "half the size": 0.5, "half as big": 0.5, "twice as small": 0.5, "two times smaller": 0.5,
    "plus grand": 1.5, "plus grande": 1.5, "plus gros": 1.5, "plus grosse": 1.5, "plus petit": 1 / 1.5, "plus petite": 1 / 1.5, "deux fois plus grand": 2, "deux fois plus grande": 2, "deux fois plus gros": 2, "deux fois plus petit": 0.5, "deux fois plus petite": 0.5, "huge": 5, "tiny": 0.2,
}  # fmt: skip
_LONGER = {"taller": "z+", "higher": "z+", "shorter": "z-", "flatter": "z--", "wider": "x+", "longer": "x+", "narrower": "x-", "thinner": "xy-", "thicker": "xy+", "slimmer": "xy-", "deeper": "y+", "plus haut": "z+", "plus haute": "z+", "plus large": "x+", "plus long": "x+", "plus longue": "x+", "plus fin": "xy-", "plus fine": "xy-", "plus plat": "z--", "plus épais": "xy+", "moins haut": "z-"}
_HOW_MUCH = r"(?P<much>a (?:little|tiny|small)? ?bit |slightly |a little |much |a lot |way |even |un peu |beaucoup |encore )?"


def _much(words: str | None) -> float:
    """How far a wish without a number goes: 1 is the usual."""
    w = (words or "").casefold()
    return 0.4 if re.search(r"bit|slight|little|peu", w) else 2.0 if re.search(r"lot|much|way|far|beaucoup", w) else 1.0


def _grown(words: str) -> dict | None:
    """"twice as big", "a bit taller", "20 percent smaller": how to scale."""
    w = words.casefold().strip()
    if m := re.fullmatch(rf"(?P<n>{_NUMBER}) ?(?:%|percent|pour ?cent) (?P<how>bigger|larger|smaller|taller|shorter|wider|narrower|plus grande?|plus petite?)", w):
        by = value(m["n"]) / 100
        by = 1 - by if re.search(r"small|short|narrow|petit", m["how"]) else 1 + by
        axis = "z" if re.search(r"tall|short", m["how"]) else "x" if re.search(r"wide|narrow", m["how"]) else ""
        return {"scale": [by if axis in ("", a) else 1 for a in "xyz"]} if by > 0 else None
    if m := re.fullmatch(rf"(?P<n>{_NUMBER}) times (?:as )?(?P<how>big(?:ger)?|large(?:r)?|small(?:er)?|tall(?:er)?|high(?:er)?|wide(?:r)?|long(?:er)?)", w):
        by, how = value(m["n"]), m["how"]
        by = 1 / by if how.startswith("small") and by else by
        axis = "z" if re.match(r"tall|high", how) else "x" if re.match(r"wide|long", how) else ""
        return {"scale": [by if axis in ("", a) else 1 for a in "xyz"]}
    if w in ("twice as tall", "twice as high", "deux fois plus haut", "deux fois plus haute"):
        return {"scale": [1, 1, 2]}
    if w in ("twice as wide", "twice as long", "deux fois plus large", "deux fois plus long"):
        return {"scale": [2, 1, 1]}
    m = re.fullmatch(rf"{_HOW_MUCH}(?P<how>.+)", w)
    much = _much(m["much"])
    if (by := _BIGGER.get(m["how"])) is not None:
        return {"scale": round(by if much == 1 else 1 + (by - 1) * much if by > 1 else max(0.1, 1 - (1 - by) * much), 3)}
    if how := _LONGER.get(m["how"]):
        axes, way = re.match(r"([xyz]+)(.+)", how).groups()
        by = {"+": 1 + 0.5 * much, "-": 1 / (1 + 0.5 * much), "--": 1 / (1 + 2 * much)}[way]
        return {"scale": [round(by, 3) if a in axes else 1 for a in "xyz"]}
    return None


_VIEWS = {"front": r"front|devant|face", "back": r"back|behind|derri[èe]re|dos", "right": r"right(?: side)?|droite|side|c[ôo]t[ée]|profile?", "left": r"left(?: side)?|gauche", "top": r"top|above|dessus|haut", "bottom": r"bottom|below|underneath|dessous|bas", "camera": r"camera|cam[ée]ra", "corner": r"corner|isometric|3d|perspective|angle|normal|coin"}
_VIEW = re.compile(
    rf"^(?:(?:go|switch|change|come)(?: back)?(?: to| into)? |look(?: at (?:it|this|the \w+))? |show(?: me)?(?: (?:it|this|the \w+))? |view(?: it)? |see(?: it)? |give me |set |use |open |passe[rz]? en |montre[- ]moi |mets(?:-toi)? |vue |regarde[rz]? )?(?:from |in |through |in the |the |a |de |du |au |[àa] |la |en |par )*(?P<v>{'|'.join(_VIEWS.values())})(?: (?:view|side view|vue))?$", _I
)
_MODIFY = {
    "subdivide": r"subdivi(?:sion|de)(?: surface)?s?|sub ?d|subsurf(?:ace)?|sub ?surf(?:ace)?", "bevel": r"bevels?|biseaux?|chanfreins?", "mirror": r"mirrors?|miroirs?|symmetry|sym[ée]trie", "array": r"arrays?|r[ée]seaux?", "solidify": r"solidify|thickness|[ée]paisseur", "wireframe": r"wire ?frame|fil de fer", "decimate": r"decimate|decimation",
    "remesh": r"remesh", "twist": r"twist", "bend": r"bend", "taper": r"taper",
}  # fmt: skip
_MOD = rf"(?:{'|'.join(f'(?P<{k}>{v})' for k, v in _MODIFY.items())})"


def _seconds(words: str) -> float | None:
    m = re.search(rf"(?:in|for|over|every|during|en|pendant|toutes les) (?P<n>{_NUMBER}) (?:seconds?|secs?|secondes?)", words, _I)
    return value(m["n"]) if m else None


_THE_SCREEN = re.compile(r"\b(?:this|that|my|the whole) (?:window|app|program|screen|tab)\b|^(?:move|put|bring|close|open|minimi[sz]e|maximi[sz]e) blender\b|\bwork ?(?:space|station)\b", _I)


def match(text: str) -> list[dict] | None:
    """As _match; "add a monkey" and "add a sun" are in Blender's own Add menu,
    "make a monkey" is an animal."""
    ops = _match(text)
    if ops and re.match(r"(?:add|insert|ajoute[rz]?)\b", _plain(text), _I):
        for op in ops:
            if op["do"] == "thing" and op["kind"] in ("monkey", "sun") and not {"more", "count", "scatter"} & set(op):
                op["do"], named = "add", op.pop("name")
                op.pop("high", None)
                if named.casefold() not in ("monkey", "sun"):
                    op["name"] = named
                if by := op.pop("scale", None):
                    op["size"] = round(2 * by, 2)
    return ops


def _match(text: str) -> list[dict] | None:
    """The actions of a plain request, its objects still in words. None: more
    than that, or something else."""
    t = _plain(text)
    if not t or len(t) > 200 or "\n" in t or _THE_SCREEN.search(t):
        return None
    full = lambda pattern: re.fullmatch(pattern, t, _I)  # noqa: E731

    if m := full(r"(?:render|do a render|make a render|fais (?:un|le) rendu|rends l'image)(?: (?:it|this|the (?:scene|image|picture)|an? (?:image|picture)|la sc[èe]ne|now))?"):
        return [{"do": "render"}]
    if m := full(r"(?:save|keep|enregistre[rz]?|sauvegarde[rz]?) (?:the |this |my |le |l')?(?:render(?:ed)?|picture|image|rendu)(?: (?:image|picture))?(?: as (?P<n>[\w -]{1,40}))?"):
        return [{"do": "picture", "name": m["n"] or "render"}]
    if m := full(r"(?:save|enregistre[rz]?|sauvegarde[rz]?) (?:it|this|that|the (?:scene|file|project)|my (?:scene|file|project|work)|le (?:fichier|projet)|la sc[èe]ne|[çc]a)?(?: ?(?:as|under(?: the name)?|with the name|called|sous(?: le nom)?|comme) (?P<n>[\w][\w -]{0,40}))"):
        return [{"do": "save", "name": m["n"]}]
    if m := full(rf"(?:export|exporte[rz]?|save|enregistre[rz]?)(?P<who> .+?)??(?: (?:as|to|for|in|into|en|pour)(?: an?| the| un| l')? ?(?P<k>stl|obj|glb|gltf|fbx|3d print(?:er|ing)?|print(?:er|ing)|impression(?: 3d)?|unity|godot|unreal|the web|a game)(?: file| format)?)(?:,? (?P<big>{_NUMBER}\s?(?P<bu>mm|cm|millim\w+|centim\w+|inch(?:es)?)(?: (?P<bh>wide|tall|high|big|long|de haut|de large))?))?(?: (?:as|called|named|sous le nom) (?P<n>[\w -]{{1,40}}))?"):
        k = m["k"].casefold()
        kind = k if k in ("stl", "obj", "glb", "fbx") else "stl" if "print" in k or "impression" in k else "fbx" if k in ("unity", "unreal") else "glb"
        who = (m["who"] or "").strip()
        big = {"big": [_axis_of(m["bh"] or "big"), value(re.match(_NUMBER, m["big"], _I)[0], m["bu"])]} if m["big"] else {}
        return [{"do": "export", "kind": kind, "name": m["n"] or "", **big, **({"selected": True, "who": who} if who and not re.fullmatch(_ALL, who, _I) and who.casefold() not in ("it", "the scene", "this scene", "la scène") else {})}]
    if m := full(rf"(?:set )?(?:the )?(?:resolution|size of the (?:picture|render|image))(?: (?:to|at|of))? (?P<r>full ?hd|1080p?|4 ?k|720p?|hd|square|vertical|(?P<w>\d{{3,4}}) (?:by|x) (?P<h>\d{{3,4}}))|render in (?P<r2>4 ?k|full ?hd|1080p?|hd)"):
        r = (m["r"] or m["r2"]).casefold().replace(" ", "")
        w, h = (int(m["w"]), int(m["h"])) if m["w"] else {"4k": (3840, 2160), "720": (1280, 720), "720p": (1280, 720), "square": (1080, 1080), "vertical": (1080, 1920)}.get(r, (1920, 1080))
        return [{"do": "scene", "width": w, "height": h}]
    if m := full(r"(?:use|switch to|render with|change to|utilise[rz]?|passe[rz]? (?:en|sur)) (?P<e>cycles|eevee|evy|evie|ev)(?: render(?:er)?| engine)?"):
        return [{"do": "scene", "engine": "cycles" if m["e"].casefold() == "cycles" else "eevee"}]
    if full(rf"(?:light (?:up )?(?:it|the scene|this|everything)(?: up| nicely| well| properly)?|(?:add|make|set up|do|put|give me)(?: me)?(?: some| a| an| the| better| nice| good)* (?:studio light(?:s|ing)?|light(?:s|ing)|three[- ]point light(?:s|ing)?)(?: (?:for|to|in) (?:the scene|it))?|[ée]claire[rz]? (?:la sc[èe]ne|[çc]a))"):
        return [{"do": "studio"}]
    if m := full(rf"(?:{_MAKE} |the )?(?:the |le |l')?(?:background|world|sky|fond|ciel|arri[èe]re-plan)(?: (?:to|in|into|en))? (?P<c>{_COLOUR})"):
        return [{"do": "world", "color": _COLOURS[m["c"].casefold()]}]
    if m := full(r"(?:make the )?(?:background|world|sky) (?:a bit |much )?(?P<h>brighter|darker)"):
        return [{"do": "world", "strength": 2.0 if m["h"].casefold() == "brighter" else 0.3}]

    # the camera and the view
    if m := full(rf"(?:point|aim|turn|direct|oriente[rz]?|pointe[rz]?) (?:the |la )?cam[ée]ra (?:at|to(?:wards?)?|on|vers|sur) (?P<who>.+)"):
        return [{"do": "camera", "stay": True, "to": "all" if re.fullmatch(_ALL, m["who"], _I) else m["who"]}]
    if full(r"(?:put|move|place|set|align|bring) (?:the )?camera (?:here|to (?:the |my )?(?:view|where i am)|where i am|to what i see|like this)|(?:use this|this) (?:view|angle) (?:for|as) the camera|(?:camera|cam) to view|mets la cam[ée]ra ici"):
        return [{"do": "camera", "to": "view"}]
    if m := full(rf"(?:make (?:the )?camera (?:see|show)|(?:frame|fit|get|put) (?P<a>.+?) (?:in|into) (?:the )?(?:camera|picture|shot)|(?:camera|move the camera) (?:to )?(?:see|show|frame))(?: (?P<b>.+))?"):
        who = (m["a"] or m["b"] or "everything").strip()
        return [{"do": "camera", "to": "all" if re.fullmatch(_ALL, who, _I) else who}]
    if m := full(rf"(?:zoom|frame|focus|center|centre)(?: in)?(?: on| to| the view on| sur)? (?P<who>(?!in\b|out\b|avant|arri).+)|(?:show me|look at|go to|regarde[rz]?|montre-moi|zoome[rz]? sur) (?P<w2>{_ALL}|{_IT}|the selected .+)"):
        who = m["who"] or m["w2"]
        return [{"do": "view", "frame": "all" if re.fullmatch(_ALL, who, _I) else who}]
    if m := full(rf"(?:zoom|get|come|go|move)(?: the view)? (?P<b>a (?:little )?bit |a lot |much |way )?(?P<h>in|out|closer|back|further(?: away)?|away)(?: (?P<b2>a (?:little )?bit|a lot|more|much))?|(?P<f>d[ée]zoome[rz]?|zoome[rz]?|zoom (?:avant|arri[èe]re))"):
        out = bool(re.match(r"out|back|further|away", m["h"] or "", _I) or re.match(r"d[ée]|zoom arr", m["f"] or "", _I))
        by = 1 + 0.6 * _much(m["b"] or m["b2"])
        return [{"do": "view", "closer": round(1 / by if out else by, 3)}]
    if m := full(rf"(?:turn|rotate|orbit|spin|tourne[rz]?)(?: the| my| la)? (?:view|vue)(?: {_TO})?(?:(?: by)? (?P<n>\d+) degrees)?|(?:turn|rotate|orbit|go|look) around(?: (?:it|this))?|orbit(?: (?P<w2>left|right|up|down))?|look (?:at it )?(?:a bit )?(?:more )?from (?P<w3>above|below|the left|the right)"):
        way = (m["way"] or m["w2"] or m["w3"] or "left").casefold()
        by = float(m["n"] or 30)
        return [{"do": "view", "orbit": [by if "left" in way or "gauche" in way else -by if "right" in way or "droite" in way else 0, by if re.search(r"down|below|bas", way) else -by if re.search(r"up|above|haut", way) else 0]}]
    if m := full(r"(?:(?:switch to|go (?:in|to|into)|use|show(?: me)?|turn on|passe[rz]? en|mets (?:en )?|vue) )?(?:the |a |le |la )?(?P<s>render(?:ed)?|material(?: preview)?|solid|wire ?frame|texture|final|rendu|mat[ée]riau|solide|fil de fer)(?: (?:view|mode|shading|preview|vue))|(?P<s1>rendered|material preview|wire ?frame|solid)"):
        s = (m["s"] or m["s1"]).casefold()
        return [{"do": "view", "shading": "rendered" if re.match(r"rend|final", s) else "material" if re.match(r"mat|text", s) else "wireframe" if re.match(r"wire|fil", s) else "solid"}]
    if m := full(r"(?:(?:switch to|go to|use|make it|passe[rz]? en) )?(?P<l>ortho(?:graphic|graphique)?|flat|perspective)(?: view| mode| vue)?"):
        return [{"do": "view", "lens": "flat" if not m["l"].casefold().startswith("p") else "deep"}]
    if (m := _VIEW.match(t)) and re.search(r"view|vue|look|from|show|see|camera|regarde|through", t, _I) and not re.search(r"\bback (?:to )?(?:the )?(?:camera|front|top)\b.*\b(?:tab|page)", t, _I):
        side = next(k for k, v in _VIEWS.items() if re.fullmatch(v, m["v"], _I))
        return [{"do": "view", "from": side}]

    # modes, and work on the faces
    if m := full(r"(?:(?:go|switch|get|come|change|be)(?: back)?(?: in(?:to)?| to)? |enter |passe[rz]? en |va en |mets(?:-toi)? en )?(?:the )?(?:mode )?(?P<m>edit|object|sculpt(?:ing)?|vertex paint|weight paint|texture paint|pose|[ée]dition|objet|sculpture)(?: mode)?") if re.search(r"\bmode\b|^(?:enter|sculpt)", t, _I) else None:
        w = m["m"].casefold()
        return [{"do": "mode", "mode": "edit" if re.match(r"edit|[ée]dition", w) else "object" if w.startswith("obj") else "sculpt" if w.startswith("sculpt") else w}]
    if m := full(r"(?:select|pick|let me (?:select|pick)|switch to|edit) (?:the )?(?P<p>vert(?:ex|ices)|edges?|faces?|points?|sommets?|ar[êe]tes?)(?: (?:mode|select(?:ion)?))?"):
        w = m["p"].casefold()
        return [{"do": "mode", "mode": "edit", "pick": "face" if w.startswith("f") else "edge" if re.match(r"edge|ar", w) else "vertex"}]
    if m := full(rf"(?P<how>extrude[rz]?|inset|subdivide|subdivise[rz]?|bevel|round(?: off)?)(?: (?P<x>.+?))??(?:,? (?:by |of |de |inward |outward |up )*(?P<n>{_NUMBER})\s?{_UNIT.format('u')}(?: times)?)?(?P<b> a (?:little )?bit| a lot)?"):
        how = m["how"].casefold()
        how = "extrude" if how.startswith("extr") else "subdivide" if how.startswith("subdiv") else "bevel" if re.match(r"bevel|round", how) else "inset"
        x = re.sub(rf"^{_THE}", "", (m["x"] or "").strip(), flags=_I)
        op: dict = {"do": "mesh", "how": how}
        if m["n"]:
            op["by"] = value(m["n"], m["u"] or "")
        if f := re.fullmatch(r"(?P<side>top|bottom|left|right|front|back)(?: (?:side|face|part))?(?: of (?P<who>.+))?|(?:selected )?(?:face|faces|edges?|corners?|sides?|it all|selection)(?: of (?P<w2>.+))?", x, _I):
            if f["side"]:
                op["side"] = f["side"].casefold()
            if who := f["who"] or f["w2"]:
                op["who"] = who
        elif x and not re.fullmatch(_IT, x, _I):
            op["who"] = x
        if how == "bevel" and not op.get("side"):  # of an object: can be changed later
            return [{"do": "modify", "kind": "bevel", "or_mesh": True, **{k: op[k] for k in ("who",) if k in op}, **({"amount": op["by"]} if "by" in op else {})}]
        return [op]

    # what an object is and looks like
    if m := full(rf"(?:delete|remove|erase|get rid of|supprime[rz]?|efface[rz]?|enl[èe]ve[rz]?) (?:the |les |le )?(?:animations?|keyframes?|movements?)(?: (?:of|from|on) (?P<who>.+))?|stop (?P<w2>.+?) (?:from )?(?:moving|spinning|rotating|bouncing|turning)"):
        return [{"do": "animate", "how": "still", "who": m["who"] or m["w2"] or "it"}]
    if m := full(rf"(?:delete|remove|clear|enl[èe]ve[rz]?|supprime[rz]?) (?:all )?(?:the |its |les )?modif(?:ier|icateur)s?(?: (?:of|from|on|de) (?P<who>.+))?"):
        return [{"do": "unmodify", "who": m["who"] or "it"}]
    if m := full(rf"apply (?:all )?(?:the |its )?modifiers?(?: (?:of|on|to) (?P<who>.+))?|applique[rz]? les modificateurs"):
        return [{"do": "apply", "who": m["who"] or "it"}]
    if m := full(r"(?:delete|remove|erase|clear|get rid of|supprime[rz]?|efface[rz]?|enl[èe]ve[rz]?|vire[rz]?) (?P<who>.+)"):
        return [{"do": "delete", "who": m["who"]}]
    if full(r"(?:deselect|unselect|d[ée]s[ée]lectionne[rz]?)(?: (?:it|everything|all|them|tout))?|select (?:nothing|none)"):
        return [{"do": "select", "who": "nothing"}]
    if m := full(r"(?:select|s[ée]lectionne[rz]?|pick) (?P<who>.+)"):
        return [{"do": "select", "who": m["who"]}]
    if m := full(rf"(?:duplicate|copy|clone|duplique[rz]?|copie[rz]?|make (?P<n0>{_NUMBER}|a) cop(?:y|ies) of)(?: (?P<who>.+?))??(?: (?P<n>{_NUMBER}) (?:times|fois))?(?P<ring>,? (?:in a|en) (?:circle|ring|cercle))?(?:,? in a (?:row|line))?(?: {_TO})?"):
        n = m["n"] or m["n0"]
        op = {"do": "copy", "who": m["who"] or "it", "count": int(value(n)) if n and n.casefold() != "a" else 1}
        if m["ring"]:
            op["ring"] = True
        if m["way"]:
            op["way"] = _direction(m["way"])
        return [op]
    if m := full(rf"(?:hide|cache[rz]?) (?P<who>.+)|(?P<s>unhide|show|reveal|affiche[rz]?|montre[rz]?) (?P<w2>(?:{_ALL}|the hidden .+)(?: again)?)"):
        return [{"do": "set", "who": "hidden" if m["s"] else m["who"], "hide": not m["s"]}]
    if m := full(r"(?:rename|call|name|renomme[rz]?|appelle[rz]?)(?: (?P<who>it|this|that|.+? (?=to|as|en)))? ?(?:to |as |en )?\"?(?P<n>[\w][\w .-]{0,40}?)\"?") if re.match(r"(?:rename|renomme|(?:call|name|appelle) (?:it|this|that|the|le|la))", t, _I) else None:
        return [{"do": "set", "who": (m["who"] or "it").strip(), "name": m["n"].strip()}]
    if m := full(rf"(?:shade |make (?P<w1>.+?) )(?P<s>smooth|flat)(?P<w2> .+)?|(?:smooth|lisse[rz]?)(?: (?P<w3>.+?))?(?: out)?"):
        return [{"do": "set", "who": (m["w1"] or m["w2"] or m["w3"] or "it").strip(), "smooth": (m["s"] or "smooth").casefold() == "smooth"}]
    if m := full(rf"(?:cut|make|drill|carve|punch|poke) (?:a |an )?holes? (?:in|into|through|out of) (?P<in>.+?) (?:with|using|where|in the shape of) (?P<with>.+?)(?: is)?|(?:cut|subtract|remove|carve) (?P<w2>.+?) (?:out of|from) (?P<i2>.+)|(?:use|take) (?P<w3>.+?) to (?:cut|make a hole)(?: (?:in|into|through|out of))? (?P<i3>.+)|(?:fais|perce) un trou dans (?P<i4>.+?) avec (?P<w4>.+)"):
        g = m.groupdict()
        return [{"do": "cut", "who": g["in"] or g["i2"] or g["i3"] or g["i4"], "with": g["with"] or g["w2"] or g["w3"] or g["w4"]}]
    if m := full(rf"(?:join|merge|combine|unite|fuse|fusionne[rz]?|joins|joindre)(?: (?P<who>.+?))?(?: (?:together|into one(?: object)?|ensemble))?"):
        return [{"do": "join", "who": m["who"] or "it"}]
    if m := full(rf"(?:attach|parent|stick|glue|fix|link|attache[rz]?|colle[rz]?) (?P<who>.+?) (?:to|on(?:to)?|[àa]|sur|with) (?P<to>.+)"):
        return [{"do": "parent", "who": m["who"], "to": m["to"]}]
    if m := full(r"(?:detach|unparent|unlink|d[ée]tache[rz]?)(?: (?P<who>.+))?"):
        return [{"do": "parent", "who": m["who"] or "it", "to": ""}]
    if m := full(rf"(?:add|put|give|use|apply|ajoute[rz]?|mets)(?: (?P<w1>it|{_THE}[\w ]+?))??(?: a| an| some| the| un| une| de l'| du)* {_MOD}(?: modifier| modificateur)?(?: (?:on|to|sur|[àa]) (?P<who>(?!the [xyz]\b|[xyz]\b).+?))?(?:,? (?:of|by|with|at|de|to) (?P<n>{_NUMBER})\s?{_UNIT.format('u')}(?: (?:levels?|copies|times|degrees))?)?(?: {_ON})?"):
        kind = next(k for k in _MODIFY if m[k])
        return [{"do": "modify", "kind": kind, "who": m["who"] or m["w1"] or "it", **({"amount": value(m["n"], m["u"] or "")} if m["n"] else {}), **({"axis": m["axis"].casefold()} if m["axis"] else {})}]
    if m := full(rf"(?P<k>mirror|twist|bend|taper)(?: (?P<who>.+?))??(?:,? (?:by |of )?(?P<n>\d+)(?: degrees|°)?)?(?: {_ON})?"):
        return [{"do": "modify", "kind": m["k"].casefold(), "who": m["who"] or "it", **({"amount": float(m["n"])} if m["n"] else {}), **({"axis": m["axis"].casefold()} if m["axis"] else {})}]
    if m := full(rf"(?:round|soften)(?: off)? (?P<who>.+?)(?:'s)? (?:edges|corners)|round(?: off)? the (?:edges|corners)(?: of (?P<w2>.+))?|arrondis (?:les (?:bords|coins) (?:de |du )?)?(?P<w3>.+)"):
        return [{"do": "modify", "kind": "bevel", "who": m["who"] or m["w2"] or m["w3"] or "it"}]
    if m := full(rf"make (?P<who>.+?) hollow|(?:hollow out|creuse[rz]?) (?P<w2>.+)"):
        return [{"do": "modify", "kind": "solidify", "who": m["who"] or m["w2"]}]

    # ordinary words (80 sentences, 2026-12-24): "make the animation longer"
    # went for an object called "the animation"
    if m := full(rf"(?:make|let) (?:the |my |this )?animation(?: go| run| play)? {_HOW_MUCH}(?P<h>longer|shorter|slower|faster|quicker|twice as (?:long|slow|fast))|(?P<v>slow down|speed up) (?:the |my )?animation|l'animation (?:est )?(?:trop )?(?P<f>lente|rapide)"):
        h = (m["h"] or m["v"] or m["f"]).casefold()
        by = 2.0 if "twice" in h else 1.5
        return [{"do": "pace", "times": by if re.search(r"long|slow|rapide", h) else round(1 / by, 3)}]
    if m := full(rf"(?:make|set|let) (?:the |my )?animation(?: last| be| take| to)* (?P<n>{_NUMBER}) ?(?:s|seconds?|secondes?)(?: long)?"):
        return [{"do": "pace", "seconds": value(m["n"])}]
    if m := full(r"(?:go to |jump to |show(?: me)? )?(?:the )?(?P<w>first|last|next|previous) (?:frame|image)(?: of the animation)?"):
        return [{"do": "play", "to_frame": m["w"].casefold()}]
    if m := full(r"(?:make|set) (?P<who>(?:the |this |my )?(?:3d )?(?:text|words?|title|letters?|writing|name)) (?:(?:much |a (?:bit|little) |a lot )?)(?P<h>thicker|deeper|thinner|flatter|flat)"):
        return [{"do": "set", "who": m["who"], "deeper": {"thicker": 2.0, "deeper": 2.0, "flat": 0.0}.get(m["h"].casefold(), 0.5)}]
    if m := full(r"(?:write|put|[ée]cris|mets) \"?(?P<x>.{1,60}?)\"? (?:in|en) (?:3 ?d|three ?d)(?: (?:text|letters))?"):
        return [{"do": "add", "kind": "text", "text": m["x"][:1].upper() + m["x"][1:]}]
    if m := full(r"(?:(?:the |my |this )?(?P<w>scene|picture|image|render|it|this|everything|[\w ]{2,20}?)(?: is|'s) )?(?:(?:way|much|a bit|a little) )?too (?P<h>dark|bright|light)|(?:c'est|l'image est) trop (?P<f>sombre|clair|lumineux)"):
        if m["f"] or m["w"] and not re.search(r"\b(?:screen|monitor|display|window|blender|room|desktop|video|text)\b", m["w"], _I):
            return [{"do": "set", "who": "the lights", "stronger": 1.8 if (m["h"] or m["f"]).casefold() in ("dark", "sombre") else 0.55}]
    if m := full(rf"make (?P<n>two|three|four|five|six|seven|eight|nine|ten|\d{{1,2}}) (?:copies )?of (?:them|it|these|those|this)(?: (?:in a (?:row|line)|side by side|next to each other))?"):
        return [{"do": "copy", "who": "it", "count": max(1, int(value(m["n"])) - (0 if "copies" in t.casefold() else 1))}]
    if full(r"(?:make it smooth(?:er)?|turn it smooth|adoucis[- ]le)"):
        return [{"do": "set", "who": "it", "smooth": True}]
    if full(r"(?:turn|spin) (?:it|this|that) around"):
        return [{"do": "set", "who": "it", "turn": [0, 0, 180]}]
    if full(r"(?:take|make|prends|fais) (?:a |une )?(?:picture|photo|image) (?:of (?:it|this|that|the scene)|de (?:[çc]a|la sc[èe]ne))"):
        return [{"do": "render"}]
    if m := full(r"(?:make|let) (?P<who>.+?) (?:move|go|slide|fly) from (?:the )?(?:(?P<l>left) to (?:the )?right|right to (?:the )?left)"):
        return [{"do": "animate", "who": m["who"], "how": "move", "way": "right" if m["l"] else "left", "by": 4, "seconds": 3}]

    # movement in time
    if m := full(rf"(?:make|let|have|fais|animate) (?P<who>.+?) (?P<how>spin(?:ning)?|rotate|turn(?: around)?|bounce|jump|grow(?: from nothing)?|appear|tourner|rebondir|sauter|grandir)(?: {_ON})?(?P<rest>(?:,? (?:forever|slowly|fast|quickly|in a loop|(?:in|for|over|every|en) {_NUMBER} (?:seconds?|secondes?)))*)"):
        how = "spin" if re.match(r"spin|rot|turn|tour", m["how"], _I) else "bounce" if re.match(r"boun|jump|reb|saut", m["how"], _I) else "grow"
        long = _seconds(m["rest"]) or (8 if "slow" in m["rest"] else 2 if re.search(r"fast|quick", m["rest"]) else 1 if how == "bounce" else 4)
        return [{"do": "animate", "who": m["who"], "how": how, "seconds": long, **({"axis": m["axis"].casefold()} if m["axis"] else {})}]
    if m := full(rf"(?:make|let|animate|fais) (?P<who>.+?) (?:move|go|fly|slide|fall|bouger|avancer)(?: {_BY})?(?: {_TO})?(?: {_BY.replace('<n>', '<n2>').replace('<u>', '<u2>').replace('<bit>', '<bit2>')})?(?P<rest>,? (?:in|over|for|en) {_NUMBER} (?:seconds?|secondes?))?"):
        n = value(m["n"] or m["n2"] or "4", (m["u"] if m["n"] else m["u2"]) or "")
        return [{"do": "animate", "who": m["who"], "how": "move", "way": _direction(m["way"] or "right"), "by": n, "seconds": _seconds(m["rest"] or "") or 3}]
    if full(r"(?:play|start|run|lance[rz]?|joue[rz]?) (?:the |this |my |l')?animation"):
        return [{"do": "play", "on": True}]
    if full(r"(?:stop|pause|arr[êe]te[rz]?) (?:the |this |l')?animation"):
        return [{"do": "play", "on": False}]
    if m := full(r"(?:go to |jump to |va [àa] l'|va [àa] la )?(?:the )?(?:frame|image) (?:number )?(?P<n>\d+)|(?:go to|back to) the (?P<s>start|beginning)(?: of the animation)?"):
        return [{"do": "play", "frame": int(m["n"] or 1)}]

    # place, turn, size, colour
    if (m := _MOVE.match(t)) and (m["way"] or m["axis"] or m["axis0"] or re.match(r"lift|raise|lower|mont|desc|l[èe]ve", t, _I)):
        verb = t.split()[0].casefold()
        n, u, bit = (m["n"], m["u"], m["bit"]) if m["n"] or m["bit"] else (m["n2"], m["u2"], m["bit2"])
        by = value(n, u or "") if n else _much(bit)
        way = m["way"] or ("down" if re.match(r"lower|desc", verb) else "up")
        if axis := (m["axis"] or m["axis0"] or "").casefold():
            return [{"do": "set", "who": m["who"] or "it", "move": [by if a == axis else 0 for a in "xyz"]}]
        return [{"do": "set", "who": m["who"] or "it", "way": _direction(way), "by": by}]
    if m := full(rf"(?P<verb>put|place|move|set|bring|stand|drop|mets|place[rz]?|pose[rz]?|d[ée]place[rz]?) (?P<who>{_IT}|.+?) (?P<where>(?:on|onto|down on|to|at|in|into|next to|beside|near|behind|in front of|under|below|above|over|sur|au|dans|[àa]|en|par terre|derri[èe]re|devant|sous|en haut de)\b.*)"):
        if (where := _where(m["where"])) is not None and not re.fullmatch(_TO, m["where"], _I) and not (kind := re.match(r"(?:a|an|another|un|une|two|three|some)\b", m["who"], _I)):
            return [{"do": "set", "who": m["who"], **where}]
    if m := full(rf"(?:cent(?:er|re)|centre[rz]?) (?P<who>.+)"):
        return [{"do": "set", "who": m["who"], "at": [0, 0, None]}]
    if m := full(rf"(?:flip|turn|retourne[rz]?)(?: (?P<who>.+?))? (?:upside down|over|[àa] l'envers)|(?:lay|put) (?P<w2>.+?) (?:down|on its side)"):
        return [{"do": "set", "who": m["who"] or m["w2"] or "it", "turn": [180, 0, 0] if not m["w2"] else [90, 0, 0]}]
    if m := full(rf"(?:reset|clear|undo) (?:the |its )?rotation(?: of (?P<who>.+))?|(?:make|stand|put) (?P<w2>.+?) (?:straight|upright)(?: again)?"):
        return [{"do": "set", "who": m["who"] or m["w2"] or "it", "face": [0, 0, 0]}]
    if (m := _TURN.match(t)) and (m["n"] or m["n2"] or m["way"] or m["axis"] or m["verb"].casefold() in ("rotate", "tilt")):
        n = value(m["n"] or m["n2"] or ("15" if m["verb"].casefold().startswith(("tilt", "inclin", "pench")) else "90"))
        way, tilt = (m["way"] or "").casefold(), re.match(r"tilt|inclin|pench|roll", m["verb"], _I)
        axis = (m["axis"] or ("z" if not tilt else "y" if re.search(r"left|right|gauche|droite", way) else "x")).casefold()
        if re.search(r"right|droite", way) and axis == "z" or re.search(r"left|gauche", way) and axis == "y" or re.search(r"back|arri", way) and axis == "x":
            n = -n
        return [{"do": "set", "who": m["who"] or "it", "turn": [n if a == axis else 0 for a in "xyz"]}]
    if m := full(rf"(?:scale|resize|grow|shrink|enlarge|redimensionne[rz]?|agrandis|r[ée]duis|r[ée]tr[ée]cis)(?: (?P<d0>up|down)(?= ))?(?: (?P<who>.+?))??(?: (?P<d>up|down))?(?:,? (?:by|to|de|[àa]|par)? ?(?P<s>{_NUMBER}(?:\s?(?:%|percent|times))?|{_NUMBER}\s?(?:mm|cm|m|meters?|centimeters?|millimeters?)|{_NUMBER}\s?\w* (?:by|x|par) .+))?(?: {_ON})?|(?P<dbl>double|doublez?|halve)(?: the size of| its size| la taille de)?(?: (?P<w2>.+?))?(?: in size)?|double (?P<w4>.+?)(?:'s)? size"):
        who = m["who"] or m["w2"] or m["w4"] or "it"
        less = bool((m["d"] or m["d0"] or "").casefold() == "down" or re.match(r"shrink|r[ée]duis|r[ée]tr|halve", t, _I))
        if m["s"] and (re.search(r"\b(?:by|x|par)\b", m["s"], _I) or re.search(r"\d\s?(?:mm|cm|m\b|met|cent|mill)", m["s"], _I)):
            if (size := _size(m["s"])) is not None:
                return [{"do": "set", "who": who, **size}]
        else:
            by = 2.0 if m["dbl"] or not m["s"] and re.match(r"doubl", t, _I) else 1.5
            if m["s"]:
                n = re.match(_NUMBER, m["s"], _I)
                by = value(n[0]) * (0.01 if re.search(r"%|percent", m["s"]) else 1)
            by = 1 / by if less and by > 1 else by
            if by > 0:
                axis = (m["axis"] or "").casefold()
                return [{"do": "set", "who": who, "scale": [round(by, 4) if axis in ("", a) else 1 for a in "xyz"] if axis else round(by, 4)}]
    if m := full(rf"{_MAKE}(?: (?P<who>{_IT}|.+?))?(?: (?:in|into|to|as|en|look(?: like)?|be|made of|out of|de))? (?P<how>(?:(?:a |an |un |une )?(?:shiny |matte |bright |very )*(?:{_COLOUR}|{_LOOK})(?: (?:{_COLOUR}|{_LOOK}))?)(?: (?:colou?r|material|again))?)"):
        if (found := look_of(m["how"])) and not re.match(r"(?:a|an|another|un|une|some|two|three)\b", m["who"] or "", _I):
            return [{"do": "set", "who": m["who"] or "it", **found}]
    if m := full(rf"(?:make|fais|rends?) (?P<who>.+?) (?P<how>{_HOW_MUCH}(?:{'|'.join(sorted(map(re.escape, [*_BIGGER, *_LONGER]), key=len, reverse=True))})|(?:{_NUMBER} times|twice|{_NUMBER} ?(?:%|percent)|deux fois) .+)"):
        if grown := _grown(m["how"]):
            return [{"do": "set", "who": m["who"], **grown}]
    if m := full(rf"(?P<how>{_HOW_MUCH}(?:bigger|larger|smaller|taller|wider|thinner|thicker|flatter|longer|plus (?:grand|petit|gros|haut|large)e?|half the size|twice as big|twice the size))"):
        if grown := _grown(m["how"]):
            return [{"do": "set", "who": "it", **grown}]
    if m := full(rf"(?:make|set|fais) (?P<who>.+?)(?: to(?: be)?| de)? (?P<s>{_NUMBER}\s?{_UNIT.format('u')}(?: (?:tall|high|wide|long|deep|thick|across|big|de haut|de large|de long)| (?:by|x|sur|par) .+)?)"):
        if (size := _size(m["s"])) is not None and (m["u"] or "side_size" in size or isinstance(size.get("size"), list)):
            return [{"do": "set", "who": m["who"], **size}]
    if m := full(rf"(?:make|turn) (?P<who>.+?) (?P<much>much |a lot |a bit |a little |twice as )?(?P<h>brighter|stronger|bright|strong|darker|weaker|dimmer|up|down)") if re.search(r"light|lamp|sun|spot", t, _I) else None:
        by = 1 + 1.0 * _much(m["much"])
        return [{"do": "set", "who": m["who"], "stronger": round(by if re.match(r"bright|strong|up", m["h"], _I) else 1 / by, 3)}]
    if m := _ADD.match(t):
        return _add(m["what"])
    if re.match(r"(?:an?|une?|two|three|four|five|\d+|some) ", t, _I) and (made := _thing(t, None)):
        return made  # "a snowman", and nothing more
    if m := re.match(rf"^(?:replace|change|turn|swap) (?P<who>.+?) (?:with|by|into|to|for|for) (?P<what>an? .+)$", t, _I):
        if (made := _add(m["what"])) and len(made) == 1 and not {"on", "beside", "at"} & set(made[0]):
            return [{**made[0], "instead": m["who"]}]
    return None


def _direction(way: str) -> str:
    w = way.casefold()
    return next(k for k, p in (("up", r"up|higher|haut"), ("down", r"down|lower|bas"), ("left", r"left|gauche"), ("right", r"right|droite"), ("near", r"forward|front|closer|toward|avant"), ("away", r"back|away|arri")) if re.search(p, w))


# ------------------------------------------------------------ which objects


def _hue(rgb) -> str:
    """The plain colour nearest to what an object has, to find "the red one"."""
    best, name = 9.0, ""
    for word in ("red", "green", "blue", "yellow", "orange", "purple", "pink", "black", "white", "grey", "brown", "beige", "turquoise"):
        raw = [int(_COLOURS[word][i : i + 2], 16) / 255 for i in (1, 3, 5)]
        want = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in raw]
        off = math.dist([v**0.45 for v in want], [max(0, v) ** 0.45 for v in rgb])
        if off < best:
            best, name = off, word
    return name


_FRENCH = {"rouge": "red", "vert": "green", "verte": "green", "bleu": "blue", "bleue": "blue", "jaune": "yellow", "violet": "purple", "violette": "purple", "rose": "pink", "noir": "black", "noire": "black", "blanc": "white", "blanche": "white", "gris": "grey", "grise": "grey", "gray": "grey", "marron": "brown"}


def resolve(words: str, look: dict, many: bool = True) -> list[str]:
    """The names of the objects meant by "the red cube" or "all the lights"."""
    rows = look.get("objects") or []
    if whole := _groups(words, look, many):
        return whole
    said = " ".join(re.sub(r"[\"“”]", "", words).split()).strip(" .,")
    key = said.casefold()
    selected = [o["name"] for o in rows if o["selected"]]
    if re.fullmatch(_IT, said, _I):
        if selected:
            return selected
        if look.get("active"):
            return [look["active"]]
        raise InstantError("Nothing is selected. Click on an object, or say its name.")
    if re.fullmatch(_ALL, said, _I):
        found = [o["name"] for o in rows if not o["hidden"]]
        if not found:
            raise InstantError("The scene is empty.")
        return found
    if key == "hidden":
        return [o["name"] for o in rows if o["hidden"]]
    exact = [o["name"] for o in rows if o["name"].casefold() == key or re.sub(rf"^{_THE}", "", key) == o["name"].casefold().replace(".", " ")]
    if m := re.fullmatch(r"(.+?)(?:,| and| et) (.+)", said, _I):
        if not exact:
            return list(dict.fromkeys(resolve(m[1], look) + resolve(m[2], look)))
    if exact:
        return exact[:1]
    every = bool(re.match(r"(?:all|both|every|tous|toutes|les deux)\b", key))
    rest = re.sub(rf"^(?:all |both |every |each |tous |toutes )?{_THE}(?:other )?", "", key)
    order = None
    if m := re.match(r"(first|second|third|fourth|last|newest|premi[èe]re?|deuxi[èe]me|troisi[èe]me|derni[èe]re?)\b ?", rest):
        order = {"first": 0, "second": 1, "third": 2, "fourth": 3, "last": -1, "newest": -1}.get(m[1], 0 if m[1].startswith("prem") else 1 if m[1].startswith("deux") else 2 if m[1].startswith("trois") else -1)
        rest = rest[m.end() :]
    size = None
    if m := re.match(r"(big(?:gest|ger)?|larg(?:e|est)|tall(?:est)?|small(?:est|er)?|little|plus grande?|plus petite?|grande?|petite?)\b ?", rest):
        size = -1 if re.search(r"small|little|petit", m[1]) else 1
        rest = rest[m.end() :]
    pool, colour = list(rows), None
    if m := re.search(rf"\b({_COLOUR})\b", rest, _I):
        colour = _FRENCH.get(m[1].casefold(), m[1].casefold())
        colour = _FRENCH.get(colour.split()[-1], colour.split()[-1])
        rest = " ".join((rest[: m.start()] + rest[m.end() :]).split())
    if place := re.search(r" ?(?:on|to|at) the (left|right|top|bottom|front|back)$", rest):
        rest = rest[: place.start()]
    number = None
    if m := re.fullmatch(r"(.+?) (?:number )?(\d+)", rest):
        rest, number = m[1], int(m[2])
    if rest and rest not in ("one", "ones", "object", "objects", "thing", "things", "part", "parts", "objet", "objets"):
        kind = _KIND.fullmatch(rest)
        k = next((k for k, v in kind.groupdict().items() if v), None) if kind else None
        singular = re.sub(r"(?<=\w{3})s$", "", rest)
        named = [o for o in pool if re.sub(r"[._ ]\d+$", "", o["name"]).casefold().replace("_", " ") in (rest, singular)]
        inside = [o for o in pool if re.search(rf"\b{re.escape(singular)}", o["name"].casefold().replace("_", " "))]
        shaped = [o for o in pool if k and (o["shape"] == k or k == "point" and o["type"] == "light" or o["light"] == k or o["type"] == {"text": "font"}.get(k, k))]
        if named and rest != singular and k == "point":
            named = shaped  # "the lights" with a lamp called "Light" and a sun: all of them
        near = difflib.get_close_matches(singular, [o["name"].casefold() for o in pool], 1, 0.75)
        pool = named or shaped or inside or [o for o in pool if near and o["name"].casefold() == near[0]]
        every = every or bool(kind or named) and rest != singular
    if colour:
        pool = [o for o in pool if o["color"] and o["type"] not in ("light", "camera") and _hue(o["color"]) == colour]
    if number is not None:
        pool = [o for o in pool if re.search(rf"\D0*{number}$", o["name"])] or pool[number - 1 : number]
    if not pool:
        there = ", ".join(o["name"] for o in rows[:8])
        raise InstantError(f"I don't see “{said}” in this scene. " + (f"There is: {there}{' and more' if len(rows) > 8 else ''}." if rows else "It is empty."))
    if size is not None:
        pool = [max(pool, key=lambda o: size * math.prod(max(s, 0.01) for s in o["size"]))]
    if place:
        axis, way = {"left": (0, -1), "right": (0, 1), "top": (2, 1), "bottom": (2, -1), "front": (1, -1), "back": (1, 1)}[place[1]]
        pool = [max(pool, key=lambda o: way * o["at"][axis])]
    if order is not None:
        pool = pool[order : order + 1] if order >= 0 else pool[-1:]
    if len(pool) > 1 and not (every and many):
        picked = [o for o in pool if o["selected"]]
        plain = [o for o in pool if o["name"].casefold() == re.sub(rf"^{_THE}", "", key)]
        if len(picked) == 1 or len(plain) == 1:
            pool = picked if len(picked) == 1 else plain
        else:
            raise InstantError(f"There are {len(pool)}: {', '.join(o['name'] for o in pool[:6])}. Which one?")
    return [o["name"] for o in pool]


def _groups(words: str, look: dict, many: bool) -> list[str] | None:
    """The parts of "the snowman" or of "all the trees", things that were
    built in one go. None: no thing is called that."""
    key = re.sub(r"[\"“”.]", "", " ".join(words.casefold().split()))
    every = bool(re.match(r"(?:all|both|every|tous|toutes|les deux)\b", key))
    key = re.sub(rf"^(?:all |both |every |each |tous |toutes )?{_THE}(?:other )?", "", key).strip()
    last = re.match(r"(first|last|newest|premi[èe]re?|derni[èe]re?) ", key)
    key = key[last.end() :] if last else key
    things: dict[str, list[dict]] = {}
    for o in look.get("objects") or []:
        if o.get("group"):
            things.setdefault(o["group"], []).append(o)
    from . import shapes

    plain = lambda n: re.sub(r"[._ ]\d+$", "", n).casefold()  # noqa: E731
    same = shapes.called(key)
    found = [g for g in things if g.casefold() == key] or [g for g in things if plain(g) == key or same and shapes.called(plain(g)) == same]
    if not found:
        return None
    if len(found) > 1 and not (every or many and re.search(r"(?<!s)s$", key)):
        picked = [g for g in found if all(o["selected"] for o in things[g])]
        if last:
            found = found[:1] if re.match(r"f|prem", last[1]) else found[-1:]
        elif len(picked) == 1:
            found = picked
        else:
            raise InstantError(f"There are {len(found)}: {', '.join(found[:6])}. Which one?")
    return [o["name"] for g in found for o in things[g]]


def _main(names: list[str], look: dict) -> list[str]:
    """The parts of a thing that give it its colour: "make the car blue" does
    not paint the wheels."""
    rows = [o for o in look.get("objects") or [] if o["name"] in names and o["color"]]
    if len(rows) < 2 or len({o.get("group") for o in rows}) > 1 or not rows[0].get("group"):
        return names
    big = max(rows, key=lambda o: math.prod(max(s, 0.02) for s in o["size"]))
    return [o["name"] for o in rows if o["color"] == big["color"]]


def _world_way(way: str, look: dict) -> list[float]:
    """"Left" is left on the screen: the axis of the world nearest to it."""
    if way in ("up", "down"):
        return [0, 0, 1 if way == "up" else -1]
    right = look.get("right") or [1, 0, 0]
    # A corner view is between two axes: x is then the one people mean.
    axis = 0 if abs(right[0]) * 1.35 >= abs(right[1]) else 1
    sign = 1 if right[axis] >= 0 else -1
    if way in ("left", "right"):
        sign *= 1 if way == "right" else -1
        return [sign if i == axis else 0 for i in range(3)]
    away = [0, 1, 0] if axis == 0 and sign > 0 else [0, -1, 0] if axis == 0 else [-1, 0, 0] if sign > 0 else [1, 0, 0]
    return away if way == "away" else [-v for v in away]


def settle(ops: list[dict], look: dict) -> list[dict]:
    """The words of the objects become names, "left" a direction."""
    from . import shapes

    out = []
    unit = float(look.get("unit") or 1) or 1.0
    for op in ops:
        op = dict(op)
        todo = op["do"]
        if "who" in op and op["who"] != "nothing" and not (todo in ("select", "delete") and re.fullmatch(_ALL, str(op["who"]), _I)):
            op["who"] = resolve(op["who"], look)
        elif "who" in op and op["who"] != "nothing":
            op["who"] = "everything"
        if "with" in op:
            op["with"] = resolve(op["with"], look, False)[0]
        for k in ("on", "beside", "stick"):
            if todo in ("add", "set", "thing") and k in op and op[k] != "floor":
                op[k] = resolve(op[k], look, False)
                if not (todo == "add" and "do" in op) and len(op[k]) == 1:
                    op[k] = op[k][0]
        if todo == "set" and op.get("color") and isinstance(op.get("who"), list):
            op["who"] = _main(op["who"], look)
        if gone := op.pop("instead", None):  # as high as what it replaces, on the same spot
            names = resolve(gone, look)
            some = [o for o in look["objects"] if o["name"] in names]
            low, high = [min(o["at"][i] - o["size"][i] / 2 for o in some) for i in range(3)], [max(o["at"][i] + o["size"][i] / 2 for o in some) for i in range(3)]
            middle = [(a + b) / 2 for a, b in zip(low, high)]
            if todo == "thing":
                op["at"], op["high"] = [middle[0], middle[1], low[2]], op.get("high") or (high[2] - low[2]) * unit
            else:
                op["at"], op["size"] = middle, op.get("size") or max(h - a for a, h in zip(low, high))
            out.append({"do": "delete", "who": names})
        if todo == "thing":
            if op.pop("ring", None):
                op["around"] = max(3.0, 1.2 * op.get("count", 6))
            groups = {o.get("group") for o in look.get("objects") or []} - {None, ""}
            if not op.get("size") and not op.get("high") and (groups or op.get("on") not in (None, "floor") or op.get("beside")):
                # Among other things it has its true size: a mug on a table.
                # Alone in an empty scene it is as big as Blender's own cube.
                op["high"] = shapes.height(op["kind"]) * op.pop("scale", 1.0) or None
            out.append(_with_parts(op, unit))
            continue
        if op.get("to") and todo == "parent":
            op["to"] = resolve(op["to"], look, False)[0]
        if todo == "camera" and op.get("to") not in (None, "all", "view"):
            op["to"] = resolve(op["to"], look)[0]
        if todo == "view" and op.get("frame") not in (None, "all"):
            op["frame"] = resolve(op["frame"], look)
        if way := op.pop("way", None):
            axis = _world_way(way, look)
            if todo == "copy":
                op["way"] = axis
            else:
                far = float(op.pop("by", 1))
                op["by" if todo == "animate" else "move"] = [round(a * far, 4) for a in axis]
        rows = {o["name"]: o for o in look.get("objects") or []}
        if todo == "copy":
            low = [max(rows[n]["size"][i] for n in op["who"]) for i in range(3)] if all(n in rows for n in op["who"]) else [2, 2, 2]
            if op.pop("ring", None):
                op["around"] = round(max(max(low) * 1.4, max(low) * 1.3 * (op["count"] + 1) / (2 * math.pi)), 3)
            else:
                axis = op.pop("way", [1, 0, 0])
                op["step"] = [round(a * (s * 1.25 or 1), 3) for a, s in zip(axis, low)]
        if side := op.pop("side_size", None):
            axis, long = side
            if todo == "add":
                op["size"] = long if axis == "all" else [long if a == axis else {"cylinder": 0.5, "cone": 0.5, "tube": 0.5}.get(op["kind"], 1.0) * long for a in "xyz"]
            elif len(op["who"]) > 1:  # a tree of 5 meters is a whole tree, not a long one
                now = _spread([rows[n] for n in op["who"]]) or [1, 1, 1]
                op["scale"] = round(long / unit / (max(now) if axis == "all" else now["xyz".index(axis)] or max(now)), 5)
            elif axis == "all":
                op["size"] = long
            else:
                now = rows[op["who"][0]]["size"]
                op["scale"] = [round(long / unit / now[i], 5) if a == axis and now[i] else 1 for i, a in enumerate("xyz")]
        if unit != 1 and "size" in op:
            op["size"] = [v / unit for v in op["size"]] if isinstance(op["size"], list) else op["size"] / unit
        if todo == "add" and op.pop("ring", None):
            n, wide = op.pop("count", 6), op["size"] if isinstance(op.get("size"), (int, float)) else 2.0
            out.append(op)
            out.append({"do": "copy", "who": ["*"], "count": n - 1, "around": round(max(wide * 1.4, wide * 1.3 * n / (2 * math.pi)), 3)})
            continue
        if todo == "modify" and op.pop("or_mesh", None):
            if look.get("mode") in ("edit", "edit_mesh") and "who" not in op:
                op = {"do": "mesh", "how": "bevel", **({"by": op["amount"]} if "amount" in op else {})}
            elif "who" not in op:
                op["who"] = resolve("it", look)
        out.append(op)
    return out


_HANGS = {"picture", "mirror", "clock", "window", "door", "wall shelf", "shield", "tv", "sign", "stop sign", "lantern", "sword", "crown", "flag", "speaker", "heart balloon", "watch"}
_FLIES = {"cloud", "balloon", "heart balloon", "hot air balloon", "plane model", "rocket", "ufo", "planet", "earth", "moon", "sun", "satellite", "solar system", "butterfly", "bee", "bird", "helicopter", "dragon", "ghost", "spaceship", "kite", "rainbow", "crystal", "diamond", "ring", "coin", "fish", "shark", "whale", "picture", "clock", "mirror", "window", "wall shelf"}


def _with_parts(op: dict, unit: float = 1.0) -> dict:
    """A ready-made thing with its parts, in the colours that were asked for."""
    from . import shapes

    op = dict(op)
    kind = shapes.called(op.pop("kind")) or ""
    if not kind:
        raise ValueError("I do not know how to make that")
    rows = shapes.parts(kind, op.pop("color", None), op.pop("look", None), op.pop("more", None))
    op["parts"] = [checked(_with_parts(p)) if p["do"] == "thing" else {**checked(p), **({"ring": p["ring"]} if "ring" in p else {})} for p in rows]
    if kind in _HANGS and isinstance(op.get("on"), (str, list)) and re.search(r"\bwall", str(op["on"]), _I):
        op["stick"], op["side"] = op.pop("on"), "front"
    if op.get("stick") and kind not in _HANGS:  # a garage stands beside a house, only a clock hangs on it
        side = op.get("side", "front")
        if side == "top":
            op["on"] = op.pop("stick")
        else:
            op["beside"], op["side"] = op.pop("stick"), side
    if op.get("drop") and kind in _FLIES:
        del op["drop"]
    if shapes.is_place(kind):
        op["place"] = True
        op.pop("high", None)
    for k in ("size", "high"):
        if op.get(k):
            op[k] = op[k] / unit
    return op


# --------------------------------------------------------- only what is allowed

_FIELDS = {
    "add": {"kind", "name", "size", "at", "on", "beside", "side", "gap", "turn", "color", "look", "bevel", "text", "count", "step", "power", "stick", "across", "up", "tilt", "pair", "inside", "deep_by", "rough", "sides", "tip", "thin"}, "set": {"who", "size", "scale", "move", "turn", "face", "at", "on", "beside", "side", "gap", "stick", "across", "up", "color", "look", "smooth", "power", "stronger", "deeper", "text", "hide", "name"},
    "thing": {"parts", "name", "size", "high", "scale", "turn", "at", "on", "beside", "side", "stick", "across", "up", "gap", "inside", "count", "scatter", "around", "step", "place", "drop", "deep_by"},
    "delete": {"who"}, "copy": {"who", "count", "step", "around", "scatter"}, "select": {"who"}, "modify": {"who", "kind", "amount", "axis", "count"}, "unmodify": {"who"}, "apply": {"who"}, "cut": {"who", "with", "how", "keep"}, "join": {"who"}, "parent": {"who", "to"}, "mode": {"mode", "pick"},
    "mesh": {"who", "how", "side", "by"}, "view": {"from", "lens", "closer", "orbit", "frame", "shading"}, "camera": {"to", "from", "stay"}, "studio": set(), "world": {"color", "strength"}, "render": set(), "picture": {"name"}, "scene": {"width", "height", "engine", "samples", "see_through"},
    "animate": {"who", "how", "seconds", "axis", "turns", "by"}, "play": {"on", "frame", "to_frame"}, "pace": {"times", "seconds"}, "save": {"name"}, "export": {"kind", "name", "selected", "who", "big"},
}  # fmt: skip
_CHOICES = {
    ("add", "kind"): set(_KINDS), ("modify", "kind"): {*_MODIFY, "smooth"}, ("cut", "how"): {"cut", "join", "common"}, ("mesh", "how"): {"extrude", "inset", "subdivide", "bevel", "delete"}, ("mode", "mode"): {"edit", "object", "sculpt", "vertex paint", "weight paint", "texture paint", "pose"},
    ("play", "to_frame"): {"first", "last", "next", "previous"}, ("animate", "how"): {"spin", "bounce", "move", "grow", "still"}, ("export", "kind"): {"stl", "obj", "glb", "fbx"}, ("view", "shading"): {"solid", "material", "rendered", "wireframe"}, ("view", "from"): set(_VIEWS),
}  # fmt: skip


def checked(op: dict) -> dict:
    """An action with only its known parts, each of its kind; ValueError says
    what is wrong, for the model to try again."""
    do = op.get("do")
    if do not in _FIELDS:
        raise ValueError(f"there is no action “{do}”")
    out: dict = {"do": do}
    for k, v in op.items():
        if k == "do" or v is None or k not in _FIELDS[do]:
            continue
        if (allowed := _CHOICES.get((do, k))) and v not in allowed:
            guess = _KIND.fullmatch(str(v)) if k == "kind" and do == "add" else None
            if not guess:
                raise ValueError(f"“{v}” is no {k} for {do}: use one of {', '.join(sorted(allowed))}")
            v = next(x for x, g in guess.groupdict().items() if g)
        if k == "color":
            v = str(v)
            v = _COLOURS.get(v.casefold()) or _LOOKS.get(v.casefold(), ("", None))[1] or v
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
                raise ValueError(f"“{v}” is no colour: write it like #FF8800")
        elif k == "look":
            v = _LOOKS.get(str(v).casefold(), (str(v),))[0]
            if v not in ("metal", "shiny", "matte", "glass", "plastic", "glow"):
                continue
        elif k in ("size", "scale", "at", "turn", "move", "step", "face", "orbit", "by"):
            many = v if isinstance(v, list) else [v]
            if not 1 <= len(many) <= 3 or any(not (x is None and k == "at") and (isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or abs(x) > 1e5) for x in many):
                raise ValueError(f"{k} has to be numbers, like [1, 2, 3]")
            if k in ("size", "scale") and any(x <= 0 for x in many) and not (k == "size" and do == "add"):
                raise ValueError(f"{k} has to be more than 0")
            v = [None if x is None else float(x) for x in many] if isinstance(v, list) else float(v)
            if k in ("at", "move", "step", "turn") and not isinstance(v, list):
                raise ValueError(f"{k} has to be three numbers, like [0, 0, 1]")
            if do == "animate" and k == "by" and op.get("how") == "move" and not isinstance(v, list):
                raise ValueError("by has to be three numbers")
        elif k in ("name", "text"):
            v = re.sub(r"[\x00-\x1f]", " ", str(v)).strip()[:300 if k == "text" else 40]
        elif do == "play" and k == "on" or k in ("hide", "smooth", "stay", "selected", "keep", "see_through", "scatter", "place", "drop"):
            v = bool(v)
        elif k in ("who", "with", "to", "on", "beside", "stick", "inside") or k == "frame" and do == "view":
            v = [str(x)[:80] for x in v][:200] if isinstance(v, list) else str(v)[:80]
        elif k in ("side",):
            if v not in ("left", "right", "front", "back", "top", "bottom"):
                raise ValueError("side is left, right, front, back, top or bottom")
        elif k == "axis":
            v = str(v).casefold()
            if v not in ("x", "y", "z"):
                raise ValueError("axis is x, y or z")
        elif k in ("count", "width", "height", "frame", "samples"):
            v = max(0 if k == "frame" else 1, min(int(float(v)), 10000 if k != "count" else 100))
        elif k == "parts":
            if not isinstance(v, list) or not all(isinstance(p, dict) and p.get("do") in ("add", "cut", "set", "thing") for p in v):
                raise ValueError("those are no parts")
        elif k == "pair":
            v = v if v in ("both", "corners") else None
        elif k in ("power", "stronger", "amount", "bevel", "gap", "strength", "seconds", "turns", "closer", "across", "up", "tilt", "deep_by", "rough", "sides", "tip", "thin", "high", "around"):
            v = float(v)
            if not math.isfinite(v):
                raise ValueError(f"{k} has to be a number")
        out[k] = v
    if do == "add" and "kind" not in out:
        raise ValueError("add needs a kind")
    return out


# -------------------------------------------------------------- telling about it


def _plural(word: str) -> str:
    return word if word.endswith("s") else word[:-1] + "ies" if re.search(r"[^aeiou]y$", word) else word + "es" if re.search(r"(?:x|ch|sh)$", word) else re.sub(r"person$", "people", word) if word.endswith("person") else word + "s"


def _names(who, look: dict | None = None, part: bool = False) -> str:
    """How they are said. `part`: some of a thing's parts stand for all of it."""
    if who in (None, []):
        return "it"
    if who == "everything":
        return "everything"
    who = who if isinstance(who, list) else [who]
    if look:  # "the snowman", not its fourteen parts
        things: dict[str, list[str]] = {}
        for o in look.get("objects") or []:
            if o.get("group"):
                things.setdefault(o["group"], []).append(o["name"])
        home = {n: g for g, some in things.items() for n in some}
        named = list(dict.fromkeys(home.get(n, "") for n in who))
        if "" not in named and (len(who) > 1 and sum(len(things[g]) for g in named) == len(who) or part and len(named) == 1 and len(things[named[0]]) > 1 and set(who) == set(_main(things[named[0]], look))):
            called = [re.sub(r"[._ ]\d+$", "", g).casefold() for g in named]
            if len(called) > 1 and len(set(called)) == 1:
                return f"the {len(called)} {_plural(called[0])}"
            who = [f"the {c}" for c in called]
    return who[0] if len(who) == 1 else f"{', '.join(who[:3])} and {len(who) - 3} more" if len(who) > 4 else f"{', '.join(who[:-1])} and {who[-1]}"


_WORDS = {v: k for k, v in reversed(list(_COLOURS.items())) if k.isascii()}


def told(op: dict, new: list[str], look: dict) -> str:
    do, who = op["do"], _names(op.get("who"), look, part="color" in op or "look" in op)
    are = "are" if isinstance(op.get("who"), list) and len(op["who"]) > 1 and (not who.startswith("the ") or " and " in who or re.match(r"the \d", who)) else "is"
    if do == "add":
        if len(new) > 1:
            return f"Added {len(new)} {op['kind']}s." if not op.get("text") else "Added the text."
        return f"Added {new[0]}." if new else "Added it."
    if do == "thing":
        n, name = op.get("count", 1), op["name"]
        return f"Made {n} {_plural(name.casefold())}." if n > 1 else f"Made {'an' if name[0].casefold() in 'aeiou' else 'a'} {name.casefold()}."
    if do == "delete":
        return f"Deleted {who}."
    if do == "copy":
        return f"Made {op['count']} {'copy' if op['count'] == 1 else 'copies'} of {who}."
    if do == "select":
        return "Nothing is selected now." if op["who"] == "nothing" else f"Selected {who}."
    if do == "set":
        if "name" in op:
            return f"It is called {op['name']} now."
        if "color" in op or "look" in op:
            how = _WORDS.get(op.get("color", ""), "") or {"#F2B632": "gold", "#D7DADD": "silver"}.get(op.get("color", ""), "")
            return f"{who[0].upper() + who[1:]} {are} {how or op.get('look') or 'painted'} now."
        if "hide" in op:
            return f"Hid {who}." if op["hide"] else "Everything is shown again."
        if "smooth" in op:
            return f"{who[0].upper() + who[1:]} {are} {'smooth' if op['smooth'] else 'flat'} now."
        return {"scale": f"Resized {who}.", "size": f"Resized {who}.", "turn": f"Turned {who}.", "face": f"Straightened {who}."}.get(next((k for k in ("scale", "size", "turn", "face") if k in op), ""), f"Moved {who}.")
    if do == "modify":
        return f"{ {'subdivide': 'Smoothed the shape of', 'bevel': 'Rounded the edges of', 'mirror': 'Mirrored', 'array': 'Repeated', 'solidify': 'Gave a thickness to', 'twist': 'Twisted', 'bend': 'Bent', 'taper': 'Tapered', 'wireframe': 'Made a wireframe of', 'decimate': 'Simplified', 'remesh': 'Remeshed', 'smooth': 'Smoothed'}[op['kind']]} {who}."
    if do == "cut":
        return f"Cut {op['with']} out of {who}."
    if do == "mode":
        return f"{op['mode'].capitalize()} mode{', ' + {'vertex': 'vertices', 'edge': 'edges', 'face': 'faces'}[op['pick']] if op.get('pick') else ''}."
    if do == "mesh":
        return {"extrude": "Extruded.", "inset": "Inset.", "subdivide": "Subdivided.", "bevel": "Bevelled.", "delete": "Deleted the faces."}[op["how"]]
    if do == "animate":
        long = f"{op.get('seconds', 0):g} seconds"
        return f"{who} stands still now." if op["how"] == "still" else f"{who} {are} animated, {long} long. Say “play the animation”."
    if do == "view":
        if "shading" in op:
            return {"solid": "Solid view.", "material": "Material preview.", "rendered": "Rendered view.", "wireframe": "Wireframe."}[op["shading"]]
        if "from" in op:
            return "Through the camera." if op["from"] == "camera" else f"{'From the corner' if op['from'] == 'corner' else op['from'].capitalize() + ' view'}."
        if "frame" in op:
            return "Everything is in view." if op["frame"] == "all" else f"Here is {_names(op['frame'], look)}."
        return ("Closer." if op["closer"] > 1 else "Further away.") if "closer" in op else "Without perspective." if op.get("lens") == "flat" else "With perspective." if "lens" in op else "Turned the view."
    if do == "pace":
        return "The animation is longer now." if op.get("times", 0) > 1 else "The animation is shorter now." if "times" in op else f"The animation takes {op['seconds']:g} seconds now."
    if do == "play" and "to_frame" in op:
        return f"The {op["to_frame"]} frame."
    if do == "play":
        return f"Frame {op['frame']}." if "frame" in op else "Playing." if op.get("on") else "Stopped."
    return {
        "apply": f"Applied the modifiers of {who}.", "unmodify": f"Removed the modifiers of {who}.", "join": f"Joined {who}.", "parent": f"Attached {who} to {op.get('to')}." if op.get("to") else f"Detached {who}.", "camera": "The camera sees it now.", "studio": "Added three soft lights.",
        "world": "Changed the background.", "render": "Rendering.", "scene": "Set.",
    }.get(do, "Done.")  # fmt: skip


def answers(text: str, look: dict) -> str | None:
    """What can be read from the scene."""
    t, rows = _plain(text), look.get("objects") or []
    if re.fullmatch(r"(?:how many (?:objects|things)(?: are there| do i have)?(?: in (?:the|this) scene)?|what(?:'s| is) in (?:the|this|my) scene|(?:list|name) (?:the |all the |my )?objects|combien d'objets.*|qu'est-ce qu'il y a dans la sc[èe]ne)", t, _I):
        return f"There {'is 1 object' if len(rows) == 1 else f'are {look.get('count', len(rows))} objects'}: {', '.join(o['name'] for o in rows[:12])}{' and more' if len(rows) > 12 else ''}." if rows else "The scene is empty."
    if re.fullmatch(r"what(?:'s| is| did i) (?:the )?select(?:ed|ion)(?: (?:object|now|right now))*|which (?:one|object) is selected|qu'est-ce qui est s[ée]lectionn[ée]", t, _I):
        found = [o["name"] for o in rows if o["selected"]]
        return f"Selected: {_names(found)}." if found else "Nothing is selected."
    if m := re.fullmatch(rf"how (?:big|large|tall|wide|high|long|deep) (?:is|are) (?P<who>.+)|what(?:'s| is| are) the (?:size|dimensions?) of (?P<w2>.+)|quelle est la taille (?:de |du )(?P<w3>.+)", t, _I):
        row = next(o for o in rows if o["name"] == resolve(m["who"] or m["w2"] or m["w3"], look)[0])
        unit = float(look.get("unit") or 1)
        x, y, z = (v * unit for v in row["size"])
        word, by = ("meters", 1) if max(x, y, z) >= 1 else ("centimeters", 100) if max(x, y, z) >= 0.1 else ("millimeters", 1000)
        return f"{row['name']} is {x * by:.3g} by {y * by:.3g} by {z * by:.3g} {word}, the last one is the height."
    return None


# --------------------------------------------------------------------- the link


def running() -> list[int]:
    """The processes of Blender, the one in front first."""
    from . import blender_cube, desktop

    front = blender_cube.foreground_blender()
    found = [p for p, name in desktop.programs().items() if name.casefold() == "blender.exe"]
    return sorted(found, key=lambda p: p != front)


def _linked(pid: int) -> bool:
    if sys.platform != "win32":
        return False
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenFileMappingW.restype = ctypes.c_void_p
    found = kernel.OpenFileMappingW(0x4, False, rf"Local\Apollo.Blender.{pid}")
    if found:
        kernel.CloseHandle(ctypes.c_void_p(found))
    return bool(found)


def linked() -> int | None:
    return next((p for p in running() if _linked(p)), None)


async def ask(pid: int, what: str, most: float = 20.0, **more) -> dict:
    """One request to in_blender.py, and its answer."""
    key = uuid.uuid4().hex
    data = json.dumps({"id": key, "what": what, **more}).encode()
    if len(data) > (1 << 20) - 5:
        raise InstantError("That is too much at once.")
    with mmap.mmap(-1, 1 << 20, tagname=rf"Local\Apollo.Blender.{pid}") as shared:
        shared[0] = 0
        shared[1:5] = len(data).to_bytes(4, "little")
        shared[5 : 5 + len(data)] = data
        shared[0] = 1
        ends = time.monotonic() + most
        while shared[0] != 2:
            if time.monotonic() > ends:
                shared[0] = 0
                raise InstantError("Blender does not answer. It may be busy, or wait for you in a window of its own.")
            await asyncio.sleep(0.01)
        said = json.loads(shared[5 : 5 + int.from_bytes(shared[1:5], "little")])
        shared[0] = 0
    if said.get("id") != key:
        raise InstantError("Blender answered something else. Say it again.")
    if "error" in said:
        raise InstantError(f"Blender could not do it: {said['error']}.")
    return said["ok"]


def _homes() -> list[Path]:
    """The startup folders of the Blenders this user has used."""
    base = Path(os.environ.get("APPDATA") or "") / "Blender Foundation" / "Blender"
    found = [p for p in base.glob("[0-9]*.[0-9]*") if p.is_dir() and re.fullmatch(r"\d+\.\d+", p.name) and float(p.name.split(".")[0]) >= 4]
    return [p / "scripts" / "startup" for p in found]


def installed() -> bool:
    homes = _homes()
    return bool(homes) and all((h / ADDON).exists() for h in homes)


async def install(session) -> str:
    me = Path(__file__).with_name("in_blender.py")
    homes = _homes()
    if not homes:
        raise InstantError("I did not find Blender's own folder. Open Blender once, then ask me again.")
    for home in homes:
        await asyncio.to_thread(home.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copyfile, me, home / ADDON)
    return "Done. It works from the next time Blender starts. Save your work, close Blender and open it again." if running() else "Done. It works the next time Blender starts."


def made() -> str:
    return hashlib.sha256(Path(__file__).with_name("in_blender.py").read_bytes()).hexdigest()[:16]


async def renew(pid: int, look: dict) -> dict:
    """Blender still runs the script of an older Apollo: it takes the new one,
    without a restart. Once for each Blender."""
    if look.get("made") == made() or pid in _renewed:
        return look
    _renewed.add(pid)
    await asyncio.to_thread(refresh)
    try:
        await ask(pid, "renew")
        await asyncio.sleep(0.2)
        return await ask(pid, "look")
    except InstantError:  # so old that it does not know how: from its next start
        return look


def refresh() -> None:
    """After an update of Apollo: the script the user said yes to is the new one."""
    me = Path(__file__).with_name("in_blender.py")
    try:
        new = me.read_bytes()
        for home in _homes():
            there = home / ADDON
            if there.exists() and there.read_bytes() != new:
                there.write_bytes(new)
    except OSError:
        pass  # the old one still works


# --------------------------------------------------------------- what is for it

_MAKING = re.compile(
    r"^(?:add|create|make|build|model|design|draw|construct|sculpt|generate|give|put|place|turn|change|replace|move|animate|arrange|surround|decorate|scatter|fill|stack|line|cut|carve|paint|colou?r|light|set up|ajoute[rz]?|cr[ée]e[rz]?|construis|fais|mod[ée]lise[rz]?|dessine[rz]?|mets|place[rz]?|remplace[rz]?|remplis|d[ée]core[rz]?)\b", _I
)
_NOT_IT = re.compile(
    r"\b(?:click|button|menu|tab|window|workspace|panel|preferences|settings|editor|add-?on|extension|browser|youtube|discord|spotify|google|full ?screen|volume|sound|music|desktop|folder|note|reminder|timer|prompt|message|email|sentence|paragraph|box you|text box|your|yourself|louder|quieter|sure)\b|\bwork ?(?:space|station)\b|^(?:make|turn) (?:up|down|on|off)\b|^(?:put|turn|switch) (?:(?:it|this|that) )?(?:on|off)\b", _I
)
_UNDO = re.compile(r"^(?:undo|undo (?:it|that|this|the last (?:one|thing|change))|take (?:it|that) back|annule(?: [çc]a)?|(?P<redo>redo(?: (?:it|that))?|refais(?:-le)?))(?: (?P<n>\d+|two|three|four|five) times)?$", _I)
_FIRST = re.compile(r"(?:[\s,]+(?:and then|then|and|puis|et puis|et)[\s,]+)|(?:,\s+)", _I)


def _several(text: str) -> list[dict] | None:
    """"Add a cube and make it red": every part plain, else None."""
    parts = [p for p in _FIRST.split(_plain(text)) if p and p.strip()]
    if not 1 < len(parts) <= 6:
        return None
    out: list[dict] = []
    for part in parts:
        got = match(part)
        if got is None and out and out[-1]["do"] == "add" and re.match(r"(?:an?|one|two|three|four|some|another|une?|deux|trois|des|\d+) ", part, _I):
            got = match(f"add {part}")
        if got is None and out and out[-1]["do"] == "set" and (verb := re.match(r"[^\W\d]+", _plain(text))):
            got = match(f"{verb[0]} {part}")  # "make the car blue and the snowman yellow"
        if got is None:
            return None
        out += got
    return out


# What the speech model writes for words of Blender it rarely hears.
_MISHEARD = (
    (r"\b(?:spear|fear|sphe?er|spheer|sfear|sphera)(s?)\b", r"sphere\1"), (r"\b(?:cue|cute|cub|q|cubed|tube of ice)\b", "cube"), (r"\b(?:tourists?|taurus|tour us|chorus)\b", "torus"), (r"\b(?:cohn|corn|come)\b", "cone"), (r"\b(?:cylinder's|silinder|cylinda|cylindar)\b", "cylinder"),
    (r"\b(?:x|ex)[ -]?(?:rude|trude|troud)\b|\b(?:exclude|extruded|extrudes|intrude)\b", "extrude"), (r"\b(?:beville|bevil|bevelled|beveled|devil|level|bevels)\b", "bevel"), (r"\bin ?sets?\b|\binsect\b", "inset"), (r"\b(?:read|rad|ready)\b", "red"), (r"\bblew\b", "blue"), (r"\b(?:suzanna|susan|susanne)\b", "suzanne"),
    (r"\b(?:eve|evie|evy|ev)\b", "eevee"), (r"\bmod(?:ified|ify|ifies)\b", "modifier"), (r"\bplain\b", "plane"), (r"\bgreene?\b", "green"), (r"\bsub ?divisions?\b", "subdivision"),
)  # fmt: skip


def _heard(text: str) -> str:
    for wrong, right in _MISHEARD:
        text = re.sub(wrong, right, text, flags=_I)
    return text


def understood(text: str) -> tuple[str, ...] | None:
    """How a request for Blender is done: ("do", actions), ("ask",), ("undo",
    n), ("plan",) for the model; None when it is not for the scene."""
    t = _plain(text)
    if m := _UNDO.match(t):
        return ("redo" if m["redo"] else "undo", str(int(value(m["n"])) if m["n"] else 1))
    if re.match(r"(?:how (?:big|large|tall|wide|high|long|deep) (?:is|are)|what(?:'s| is| are) the (?:size|dimensions?) of|quelle est la taille)\b", t, _I) or answers(t, {"objects": []}) is not None:
        return ("ask",)
    for said in dict.fromkeys((text, _heard(text))):
        if (ops := _several(said)) is not None or (ops := match(said)) is not None:
            return ("do", json.dumps(ops))
    if _MAKING.match(t) and not _NOT_IT.search(t) and len(t.split()) > 1:
        return ("plan",)
    return None


def read(session, text: str) -> Intent | None:
    """Blender is in front, or named in the request, and this is for it."""
    if getattr(session, "platform", None) != "windows" or not getattr(session, "owner", False) or len(text) > 600:
        return None
    here = str(session.front_app() or "").casefold() == "blender"
    if not here and not _IN.search(" ".join(text.split()).strip(" .!?,")):
        return None
    if (how := understood(text)) is None:
        return None
    if how[0] in ("undo", "redo") and (time.monotonic() > _undone_until or linked() is None):
        return None  # Ctrl+Z does the user's own
    if linked() is None and (_declined or how[0] == "plan" and not here):
        return None  # as before: with the mouse and the keys
    return Intent("blender", text=text, keys=how)


# ------------------------------------------------------------------- doing it

PLANNER = """You build in a 3D scene in Blender. Answer with one thing a line, nothing else. The fields of a line are separated by ";".

Ready-made things, use them whenever one fits, they look better than what you build:
thing NAME; place; colour; more
NAME is one of: {things}.
They have their true size; a number after the name is another height in meters.
Example, "make a table with two apples on it, a dog in front of it and a tree behind it":
thing table; at 0 0 0
thing apple Apple 1; on Table, left 0.3
thing apple Apple 2; on Table, right 0.3
thing dog; front of Table
thing tree; back of Table

Parts, for what is not in that list:
kind name; size; place; colour; more
- kind: cube, sphere, cylinder, cone, pyramid, dome, torus, tube, plane, roof (its ridge goes left to right), hexagon, star, heart, arrow, text
- size in meters: wide deep high. One number when all are the same. It is the whole size, not half.
- place: "on Body" stands on top of it, "on floor" stands on the ground. "front of Body" is fastened to that side; also back of, left of, right of, top of, under. Then, if it is not in the middle: ", left 0.2" ", right 0.2" ", up 0.1" ", down 0.1". Or "at x y z": for a part its middle, for a thing where it stands. z is the height, the ground is 0, the front is -y.
- colour: a word like dark red, or #8A5A2B; then if needed: metal, glass, shiny, glow
- more, only if needed: "both sides" makes a second one mirrored left and right. "four corners" makes four. "times 5 step 1 0 0" makes a row. "circle 8 radius 2" makes a ring. "turn 0 0 45" in degrees. "tilt 30" raises an arm. "bevel 0.05" rounds the edges.
A cylinder, cone or tube on a side points away from it: its size is thickness thickness length.

Other lines:
change Name; colour, or size, or "move 0 0 1", or "turn 0 0 90"
delete Name
cut Wall; with Hole
spin Name; z; 4
sky light blue
lights

Rules: real proportions. Build only what is asked. For an outdoor place use 6 to 15 ready-made things on a "thing grass", with room between them: a house is 6 wide, a tree 2, a person 0.5. A new object, one that is not in the list, has 5 to 20 parts and no ground: the big ones first, from the ground up, then details fastened to them; every part touches another and has its own short name. Keep what is in the scene. If the request has nothing to do with 3D, answer: no

Example, "make a small robot":
{robot}

Example, "make a dog":
{dog}"""


def _system() -> str:
    from . import shapes

    return PLANNER.replace("{things}", ", ".join(shapes.names())).replace("{robot}", shapes.written("robot")).replace("{dog}", shapes.written("dog"))


_PLACE = re.compile(r"^(?:(?P<at>at)\s+(?P<xyz>-?[\d.]+(?:[ ,]+-?[\d.]+){1,2})|on (?:the )?(?P<floor>floor|ground)|(?:(?:on )?(?:the )?(?P<side>front|back|left|right|top|bottom)(?: side)? of|(?P<under>under)|(?P<on>on)|(?P<inside>inside|in)|(?P<beside>beside|next to))\s+(?P<who>[^,]+))(?P<more>(?:,.*)?)$", _I)


def _part(field: str, op: dict) -> bool:
    """One field of a line of the model into `op`; False: not understood."""
    f = field.strip().strip(".").strip()
    if not f:
        return True
    if m := re.fullmatch(r"(?:size )?(\d*\.?\d+)(?:[ ,x]+(\d*\.?\d+))?(?:[ ,x]+(\d*\.?\d+))?(?: ?m)?", f, _I):
        got = [float(v) for v in m.groups() if v]
        op["size"] = got[0] if len(got) == 1 else got if len(got) == 3 else [got[0], got[0], got[1]]
        return True
    if m := _PLACE.match(f):
        if m["at"]:
            got = [float(v) for v in re.findall(r"-?\d*\.?\d+", m["xyz"])]
            op["at"] = got if len(got) == 3 else [*got, None]
        elif m["floor"]:
            op["on"] = "floor"
        elif m["side"] or m["under"]:
            op["stick"], op["side"] = m["who"].strip(), "bottom" if m["under"] else m["side"].casefold()
        elif m["inside"]:
            op["inside"] = m["who"].strip()
        else:
            op["on" if m["on"] else "beside"] = m["who"].strip()
        for way, by in re.findall(r"(left|right|up|down|front|back|forward)\s+(-?\d*\.?\d+)", m["more"], _I):
            way, by = way.casefold(), float(by)
            if way in ("left", "right"):
                op["across"] = -by if way == "left" else by
            elif way in ("up", "down"):
                op["up"] = by if way == "up" else -by
            else:
                op["deep_by"] = by if way == "back" else -by
        return True
    if m := re.fullmatch(r"(bevel|rough|sides|tip|thin) (\d*\.?\d+)", f, _I):
        op[m[1].casefold()] = int(float(m[2])) if m[1].casefold() == "sides" else float(m[2])
        return True
    if m := re.fullmatch(r"(\d*\.?\d+) (?:high|tall)", f, _I):
        op["high"] = float(m[1])
        return True
    if re.fullmatch(r"scattered|strewn|random(?:ly)?", f, _I):
        op["scatter"] = True
        return True
    if re.fullmatch(r"(?:on )?both sides|mirrored|two|pair", f, _I):
        op["pair"] = "both"
        return True
    if re.fullmatch(r"(?:on |at )?(?:the )?(?:four|4|all)(?: four)? corners", f, _I):
        op["pair"] = "corners"
        return True
    if m := re.fullmatch(r"(?:times|x) (\d+)(?:,? (?:step|every|by) (-?[\d.]+)[ ,]+(-?[\d.]+)[ ,]+(-?[\d.]+))?", f, _I):
        op["count"] = int(m[1])
        if m[2]:
            op["step"] = [float(m[i]) for i in (2, 3, 4)]
        return True
    if m := re.fullmatch(r"circle (?:of )?(\d+)(?:,? radius (\d*\.?\d+))?", f, _I):
        op["ring"] = [int(m[1]), float(m[2] or 1)]
        return True
    if m := re.fullmatch(r"(?:turn|rotate) (-?[\d.]+)(?:[ ,]+(-?[\d.]+)[ ,]+(-?[\d.]+))?", f, _I):
        op["turn"] = [float(m[i]) for i in (1, 2, 3)] if m[2] else [0, 0, float(m[1])]
        return True
    if m := re.fullmatch(r"tilt (-?[\d.]+)", f, _I):
        op["tilt"] = float(m[1])
        return True
    if m := re.fullmatch(r"move (-?[\d.]+)[ ,]+(-?[\d.]+)[ ,]+(-?[\d.]+)", f, _I):
        op["move"] = [float(m[i]) for i in (1, 2, 3)]
        return True
    if m := re.fullmatch(r"(?:text|says?) \"?(.+?)\"?|\"(.+)\"", f, _I):
        op["text"] = m[1] or m[2]
        return True
    found = look_of(f)
    if m := re.search(r"#[0-9a-fA-F]{6}", f):
        found["color"] = m[0]
    if "look" in found and "color" in found and op.get("color") and not re.search(_COLOUR, f, _I):
        del found["color"]  # "light grey; metal": the grey stays
    op.update(found)
    return bool(found)


_reading = False  # shapes.md is read with lines() itself


def _is_thing(head: str) -> bool:
    return _thing_line(head)[0] != ""


def _thing_line(head: str) -> tuple[str, str]:
    """"pine tree Tree 1" -> ("pine tree", "Tree 1")."""
    global _reading
    if _reading:  # shapes.md itself: "thing pine tree" is written out there
        return head, head.capitalize()
    from . import shapes

    _reading = True
    try:
        shapes.names()
    finally:
        _reading = False
    words = head.split()
    for n in range(min(4, len(words)), 0, -1):
        if kind := shapes.called(" ".join(words[:n])):
            return kind, " ".join(words[n:])[:40] or kind.capitalize()
    return "", ""


def lines(text: str) -> list[dict]:
    """The actions in what the model wrote. ValueError tells it what is wrong."""
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", re.sub(r"[`*]{1,3}", "", line)).strip()
        if not line or line.casefold().startswith(("example", "here", "sure", "#")):
            continue
        head, *fields = [f.strip() for f in line.split(";")]
        head = re.sub(r"^kind (?=\w)", "", head, flags=_I)  # copied from the explanation
        word, _, rest = head.partition(" ")
        word, rest = word.casefold().strip(".:"), rest.strip()
        if word == "no" and not rest and not fields:
            out.append({"do": "no"})
        elif word == "sky":
            out.append({"do": "world", **look_of(rest or " ".join(fields)), **({"color": m[0]} if (m := re.search(r"#[0-9a-fA-F]{6}", line)) else {})})
        elif word in ("lights", "camera"):
            out.append({"do": "studio"} if word == "lights" else {"do": "camera", "to": "all"})
        elif word == "delete" and rest:
            out.append({"do": "delete", "who": rest})
        elif word == "cut" and rest and fields:
            out.append({"do": "cut", "who": rest, "with": re.sub(r"^with ", "", fields[0], flags=_I)})
        elif word == "spin" and rest:
            axis = next((f.casefold() for f in fields if f.casefold() in ("x", "y", "z")), "z")
            out.append({"do": "animate", "how": "spin", "who": rest, "axis": axis, "seconds": next((float(n[0]) for f in fields if (n := re.search(r"\d+(?:\.\d+)?", f))), 4.0)})
        elif word == "change" and rest:
            op = {"do": "set", "who": rest}
            for f in fields:
                _part(f, op)
            out.append(op)
        elif word == "thing" and rest or not _reading and not _KIND.fullmatch(word) and _is_thing(head):
            kind, name = _thing_line(rest if word == "thing" else head)
            op = {"do": "thing", "kind": kind, "name": name}
            for f in fields:
                _part(f, op)
            if size := op.pop("size", None):
                op["high"] = max(size) if isinstance(size, list) else size
            if ring := op.pop("ring", None):
                op["count"], op["around"] = ring
            out.append(op)
        elif (m := _KIND.fullmatch(word)) or word in ("cube", "ico"):
            kind = next(k for k, v in m.groupdict().items() if v) if m else "cube"
            op: dict = {"do": "add", "kind": kind, "name": rest[:40] or kind.capitalize()}
            for f in fields:
                _part(f, op)
            if kind == "text":
                op.setdefault("text", rest or "Text")
            out.append(op)
        elif len(line) > 3:
            raise ValueError(f"I do not know the line “{line[:60]}”")
    return out


def seen(look: dict) -> str:
    rows = look.get("objects") or []
    if not rows:
        return "The scene is empty."
    things: dict[str, list[dict]] = {}
    for o in rows:
        if o.get("group"):
            things.setdefault(o["group"], []).append(o)
    whole = [f"{g}: made of {len(some)} parts, at {[round(sum(o['at'][i] for o in some) / len(some), 1) for i in range(3)]}, size {[round(max(o['at'][i] + o['size'][i] / 2 for o in some) - min(o['at'][i] - o['size'][i] / 2 for o in some), 1) for i in range(3)]}{', selected' if all(o['selected'] for o in some) else ''}" for g, some in things.items()]
    parts, rows = [o for o in rows if o.get("group") and o["selected"]], [o for o in rows if not o.get("group")]
    rows += parts if len(parts) <= 6 else []
    lines = whole[:40] + [f"{o['name']}: {o['light'] or (o['shape'] if o['type'] == 'mesh' else o['type'])}, at {o['at']}, size {o['size']}{', ' + _hue(o['color']) if o['color'] else ''}{', selected' if o['selected'] else ''}{', part of ' + o['parent'] if o['parent'] else ''}" for o in rows[:40]]
    return "In the scene:\n" + "\n".join(lines) + (f"\nand {len(rows) - 40} more" if len(rows) > 40 else "")


def _folder(kind: str) -> Path:
    home = Path.home()
    base = home / ("Pictures" if kind == "png" else "Documents")
    for one in (base, home / "OneDrive" / base.name):
        if one.is_dir():
            return one / "Blender"
    return home / "Blender"


def _file(name: str, kind: str) -> str:
    """A new file; one that is there is never written over."""
    folder = _folder(kind)
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^\w -]", "", name).strip()[:40] or "scene"
    path, n = folder / f"{name}.{kind}", 1
    while path.exists():
        n += 1
        path = folder / f"{name} {n}.{kind}"
    return str(path)


def _with_files(op: dict, look: dict) -> dict:
    op = dict(op)
    if op["do"] == "picture":
        op["path"] = _file(op.pop("name", "render"), "png")
    elif op["do"] == "save":
        op["path"] = _file(op.pop("name", "scene"), "blend")
    elif op["do"] == "export":
        if who := op.pop("who", None):
            op["only"] = who
        name = op.pop("name", "") or (op.get("only") or [Path(look.get("file") or "").stem or "scene"])[0]
        op["path"] = _file(name, op["kind"])
        big = op.pop("big", None)
        if op["kind"] == "stl":
            op["scale"] = 1000 * float(look.get("unit") or 1) if _real_size(look, op.get("only")) else 1
            if big and (size := _spread([o for o in look.get("objects") or [] if o["type"] in ("mesh", "font", "curve") and (not op.get("only") or o["name"] in op["only"])])):
                now = max(size) if big[0] == "all" else size["xyz".index(big[0])]
                op["scale"] = 1000 * big[1] / now if now else 1
    return op


def _spread(rows: list[dict]) -> list[float]:
    """How big these objects are together."""
    return [max(o["at"][i] + o["size"][i] / 2 for o in rows) - min(o["at"][i] - o["size"][i] / 2 for o in rows) for i in range(3)] if rows else []


def _real_size(look: dict, only) -> bool:
    """Drawn in its true size (a 40 mm box is 0.04): a printer counts in mm.
    Something of 2 units stays 2, times ten or a thousand is a guess."""
    rows = [o for o in look.get("objects") or [] if o["type"] in ("mesh", "font", "curve") and (not only or o["name"] in only)]
    return bool(rows) and max(max(o["size"]) for o in rows) * float(look.get("unit") or 1) <= 0.6


async def written(session, system: str, user: str, most: int, warmth: float = 0.2):
    """What the model writes, a line at a time, as soon as each is complete."""
    from . import answers as talk
    from .rewrite import Message, ProviderError, get_provider

    provider = get_provider(session.cfg.provider, session.cfg)
    if not getattr(provider, "local", False):
        return  # nothing is sent elsewhere from here: the planner has its own way
    talk.configure_local(session, provider)
    if hasattr(provider, "think_off"):
        provider.think_off = True
    provider.warmth = warmth
    out, session.writing = "", True
    try:
        async with asyncio.timeout(120):
            async for part in provider.stream([Message("system", system), Message("user", user)], max_tokens=most):
                out += part
                while "\n" in out:
                    line, out = out.split("\n", 1)
                    yield line
        yield out
    except (TimeoutError, ProviderError):
        return
    finally:
        session.writing = False


def _like(text: str) -> str:
    """The ready-made things that the request names."""
    from . import shapes

    found = shapes.near(text, 6)
    return f"\n\nReady-made for this: {', '.join('thing ' + n for n in found)}" if found else ""


class _NotThere(ValueError):
    """Something is fastened to a part that is not made (yet)."""


def _whole(op: dict, names: dict[str, str | list[str]], there: set[str]) -> dict:
    """A part as the model means it, as Blender needs it: the names as they are
    in the scene, and what stands beside the middle of something."""

    def real(name: str) -> str | list[str]:
        if name in names:
            return names[name]
        low = {n.casefold(): v for n, v in {**{t: t for t in there}, **names}.items()}  # objects, groups and what was just made
        if (key := name.strip().casefold()) in low:
            return low[key]
        near = difflib.get_close_matches(key, low, 1, 0.8)
        if near:
            return low[near[0]]
        raise _NotThere(f"there is no “{name}”")

    op = dict(op)
    for k in ("who", "with", "to", "stick", "beside", "inside", "on"):
        if isinstance(op.get(k), str) and not (k == "on" and op[k] == "floor") and not (k == "to" and op["do"] == "camera"):
            op[k] = real(op[k])
    return op


async def _build(session, pid: int, text: str, look: dict) -> str | None:
    """A wish of any size: the parts appear while the model thinks of them."""
    from . import shapes

    names: dict[str, str | list[str]] = {}
    there = {n for o in look.get("objects") or [] for n in (o["name"], o.get("group")) if n}
    solid = [o for o in look.get("objects") or [] if o["type"] in ("mesh", "font", "curve") and not o["hidden"] and max(o["size"]) < 40]
    made: list[str] = []
    wrong: list[str] = []
    lawn: list[str] = []
    did, joined, note = 0, False, ""
    clears = re.search(r"\b(?:delete|remove|clear|empty|replace|start over|instead|supprime|efface|vide|remplace)", text, _I)
    unit = float(look.get("unit") or 1) or 1.0
    wait: list[dict] = []
    things: list[str] = []
    parts = 0

    async def one(op: dict) -> None:
        nonlocal did, joined, parts
        if op["do"] == "delete" and not clears and op["who"] in there:
            return  # nobody asked for that
        old, plain = op.get("who"), op
        op = _whole(op, names, there)
        joined = joined or any(isinstance(op.get(k), str) and op[k] in there for k in ("on", "stick", "beside", "inside", "who", "with"))
        ring = op.pop("ring", None)
        if op["do"] == "set" and ("color" in op or "look" in op):  # a blue car keeps its black tires
            whole = [o["name"] for o in look.get("objects") or [] if o.get("group") and o["group"] == op["who"]]
            op["who"] = _main(whole, look) if whole else op["who"]
        kind = shapes.called(op["kind"]) if op["do"] == "thing" else None
        for k in ("beside", "stick") if kind else ():  # in front of a desert is in the front of it
            if isinstance(old_at := plain.get(k), str) and (base := shapes.called(re.sub(r"[._ ]\d+$", "", old_at))) and (base == "grass" or shapes.is_place(base)):
                away = {"front": (0, -1), "back": (0, 1), "left": (-1, 0), "right": (1, 0)}.get(op.pop("side", "front"), (0, 0))
                op.pop(k, None)
                op["at"] = [away[0] * 6 + float(op.pop("across", 0) or 0), away[1] * 6.0, 0.0]
        if kind:
            if not op.get("size") and not op.get("high"):
                op["high"] = shapes.height(kind) or None
            op = _with_parts({**op, "drop": True}, unit)
        got = await ask(pid, "do", ops=[checked(op)], last=False)
        if got["failed"]:
            raise ValueError(got["failed"][0][1])
        did += 1
        if kind:
            names[op["name"]] = got["new"]
            made.extend(got["new"])
            lawn.extend(got["new"] if kind == "grass" else [])
            things.extend([kind] * int(op.get("count") or 1))
        elif op["do"] in ("add", "copy") and got["new"]:
            names[op.get("name") or got["new"][0]] = got["new"][0]
            if ring:
                more = await ask(pid, "do", ops=[{"do": "copy", "who": got["new"], "count": ring[0] - 1, "around": ring[1]}], last=False)
                got["new"] += more["new"]
            made.extend(got["new"])
            parts += len(got["new"])
        elif old:
            changed.append(str(old))

    changed: list[str] = []
    for _ in range(2):
        async for line in written(session, _system(), f"{seen(look)}{_like(text)}\n\nRequest: {text}{note}", 1800):
            if session.stopping or session.guard_tripped():
                break
            try:
                ops = lines(line)
            except (ValueError, TypeError) as exc:
                wrong.append(str(exc))
                continue
            if any(o["do"] == "no" for o in ops):
                if not did:
                    return None
                continue
            for op in ops:
                try:
                    await one(op)
                except _NotThere:
                    wait.append(op)  # "a dog in front of the tree", and the tree comes in the next line
                except (ValueError, TypeError) as exc:
                    wrong.append(str(exc))
        for op in wait:
            try:
                await one(op)
            except (ValueError, TypeError) as exc:
                if op["do"] == "thing":  # then at least it is there
                    try:
                        await one({k: v for k, v in op.items() if k not in ("on", "stick", "beside", "inside", "side")})
                        continue
                    except (ValueError, TypeError):
                        pass
                wrong.append(str(exc))
        wait.clear()
        if did or not wrong:
            break
        note = f"\n\nYour last answer could not be used: {wrong[0]}. Answer again, only the lines."
    if not did:
        raise InstantError("I did not find a way to build that. Say it in smaller steps.")
    if made:
        if lawn:
            await _lawn(pid, made, lawn)
        if solid and not joined:
            await _beside(pid, made, solid)
        await ask(pid, "do", ops=[{"do": "select", "who": made}, *([{"do": "view", "frame": "selected"}] if len(there) <= 12 else [])], last=False)
    await ask(pid, "commit", title=text[:50])
    short = f" {len(wrong)} {'part' if len(wrong) == 1 else 'parts'} did not work." if wrong else ""
    if not made:
        return f"Done.{short}"
    what = _counted([t for t in things if t != "grass"] or things)
    if what and parts:
        what += f", and {parts} more part{'s' if parts > 1 else ''}"
    said = f"Made {what}." if what else f"Built it from {len(made)} parts." if len(made) > 1 else f"Added {made[0]}."
    return f"{said}{short} Say what to change, or “undo” to take it all back." if len(made) > 1 else said + short


def _counted(things: list[str]) -> str:
    """"a castle, two knights and a tree"."""
    words = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}
    each = [(t, things.count(t)) for t in dict.fromkeys(things)]
    said = [f"{'an' if t[0] in 'aeiou' else 'a'} {t}" if n == 1 else f"{words.get(n, n)} {_plural(t)}" for t, n in each]
    if len(said) > 5:
        said = [*said[:4], f"{len(said) - 4} other things"]
    return said[0] if len(said) == 1 else f"{', '.join(said[:-1])} and {said[-1]}" if said else ""


async def _lawn(pid: int, made: list[str], lawn: list[str]) -> None:
    """The ground under a scene is as wide as the scene needs."""
    rows = [o for o in (await ask(pid, "look"))["objects"] if o["name"] in made]
    grass, rest = [o for o in rows if o["name"] in lawn], [o for o in rows if o["name"] not in lawn]
    if not grass or not rest:
        return
    low, high = [min(o["at"][i] - o["size"][i] / 2 for o in rest) for i in (0, 1)], [max(o["at"][i] + o["size"][i] / 2 for o in rest) for i in (0, 1)]
    want = max(high[0] - low[0], high[1] - low[1]) * 1.35
    by = want / max(max(o["size"][:2]) for o in grass)
    middle = [(low[i] + high[i]) / 2 for i in (0, 1)]
    await ask(pid, "do", ops=[{"do": "set", "who": lawn, "scale": [by, by, 1.0], "at": [*middle, None]}], last=False)


async def _beside(pid: int, made: list[str], old: list[dict]) -> None:
    """The model builds around the middle. When something stands there
    already, all of it goes to the right of that."""
    rows = [o for o in (await ask(pid, "look"))["objects"] if o["name"] in made]
    ends = lambda some, i, way: (max if way > 0 else min)(o["at"][i] + way * o["size"][i] / 2 for o in some)  # noqa: E731
    old = [o for o in old if o["size"][2] > 0.1 * max(o["size"][:2])]  # not the ground
    if not rows or not old or any(ends(rows, i, 1) <= ends(old, i, -1) or ends(rows, i, -1) >= ends(old, i, 1) for i in (0, 1)):
        return
    wide = ends(rows, 0, 1) - ends(rows, 0, -1)
    by = ends(old, 0, 1) - ends(rows, 0, -1) + max(0.3, wide * 0.25)
    await ask(pid, "do", ops=[{"do": "set", "who": made, "move": [by, 0, 0]}], last=False)


_FILE = re.compile(r"\[([A-Za-z]:\\[^\]]+\.blend)\]")


def _launch(program: str, file: str) -> None:
    subprocess.Popen([program, *([file] if file else [])], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


async def restart(session) -> None:
    """Blender closed by its own way (it asks about what is not saved) and
    opened again with the same file, joined this time. The user had to do it
    alone, and what they had asked for was forgotten (their test of 0.4.4)."""
    from . import games
    from . import windows_tasks as tasks

    rows = [w for w in await tasks.windows() if tasks._process(w) == "blender"]
    window = next((w for w in rows if w.get("hasFocus")), rows[0] if len(rows) == 1 else None)
    if window is None:
        raise InstantError("I can't tell which Blender you mean: there are several. Click the one, and ask me again." if rows else "Blender is not open any more. Say “open Blender”.")
    program = games.program(window.get("handle"))
    if Path(program).name.casefold() != "blender.exe":
        raise InstantError("I did not find where Blender is installed. Close it and open it again: then I can work inside it.")
    title = str(window.get("title") or "")
    file = found[1] if (found := _FILE.search(title)) else ""
    tasks.check(session)
    await tasks.cli("command", "--id", str(uuid.UUID(window["id"])), "close")
    told = False
    for i in range(900):
        if not any(w.get("id") == window["id"] for w in await tasks.windows()):
            break
        if i == 15 and not told:
            told = True
            await session.emit("say", text="Blender asks whether to save. Choose there, and I go on.")
        await asyncio.sleep(0.1)
    else:
        raise InstantError("Blender stays open, so I left it. Ask me again when it is closed.")
    await asyncio.sleep(0.4)
    await asyncio.to_thread(_launch, program, file if file and Path(file).is_file() else "")
    for _ in range(300):
        if await asyncio.to_thread(linked) is not None:
            await asyncio.sleep(0.3)
            return
        await asyncio.sleep(0.1)
    raise InstantError("Blender opens again, but I could not join it yet. Say it once more in a moment.")


async def run(session, b, intent: Intent) -> str | None:
    from . import windows_tasks as tasks

    global _undone_until, _declined
    tasks.check(session)
    how, *more = intent.keys
    pid = await asyncio.to_thread(linked)
    if pid is None:
        if not await asyncio.to_thread(running):
            raise InstantError("Blender is not open. Say “open Blender” first.")
        there = await asyncio.to_thread(installed)

        async def yes(s):
            if not there:
                await install(s)
            await restart(s)
            return await run(s, None, intent)

        _declined = True  # asked once; without a yes it goes on with the mouse
        if there:
            raise Question("Blender was open before I could join it. Shall I close it, open it again with the same file, and then do it? Blender asks you first if something is not saved. Say yes or no.", [("", yes)])
        raise Question("I can work inside Blender itself, fast and without the mouse, with a small add-on of mine in its startup folder. Shall I put it there, open Blender again, and then do it? Blender asks you first if something is not saved. Say yes or no.", [("", yes)])
    if how in ("undo", "redo"):
        for _ in range(max(1, min(int(more[0]), 20))):
            await ask(pid, "undo", redo=how == "redo")
        return "Taken back." if how == "undo" else "Done again."
    look = await renew(pid, await ask(pid, "look"))
    if how == "ask":
        return answers(intent.text, look)
    if how == "plan":
        note = await _build(session, pid, intent.text, look)
        if note:
            _undone_until = time.monotonic() + UNDO_S
        return note
    said: list[str] = []
    made: list[str] = []
    todo = json.loads(more[0])
    if _names_new(todo, look):  # "a knight in front of a castle": both are to be made
        note = await _build(session, pid, intent.text, look)
        if note:
            _undone_until = time.monotonic() + UNDO_S
            return note
    for i, plain in enumerate(todo):
        if i:
            look = await ask(pid, "look")
        for op in settle([plain], look):
            if op.get("who") == ["*"]:
                op["who"] = made
            op = _with_files(checked(op), look)
            if op.get("only"):
                await ask(pid, "do", ops=[{"do": "select", "who": op.pop("only")}], last=False)
            got = await ask(pid, "do", 600.0 if op["do"] in ("render", "export", "cut") else 30.0, ops=[op], title=intent.text[:50], last=False)
            if got["failed"]:
                raise InstantError(f"Blender could not do it: {got['failed'][0][1]}." + (" The rest was done." if said else ""))
            made = got["new"] or made
            if op["do"] in ("picture", "save", "export"):
                said.append(await _saved(pid, op, look))
            else:
                said.append(told(op, got["new"], look))
    if any(o["do"] not in ("view", "play", "render", "picture", "save", "export") for o in todo):
        await ask(pid, "commit", title=intent.text[:50])
        _undone_until = time.monotonic() + UNDO_S
    return " ".join(x for x in said if x) or "Okay."


def _names_new(todo: list[dict], look: dict) -> bool:
    """Something is to stand next to "a castle", and there is none yet."""
    for op in todo:
        for k in ("on", "beside", "inside", "stick"):
            who = op.get(k)
            if op["do"] in ("add", "thing") and isinstance(who, str) and re.match(r"(?:an?|une?|some|des|two|three|four|deux|trois|quatre) ", who, _I):
                try:
                    resolve(who, look)
                except InstantError:
                    return True
    return False


async def _saved(pid: int, op: dict, look: dict) -> str:
    global saved
    path = Path(op["path"])
    if not path.is_file():
        raise InstantError("Blender wrote no file.")
    saved = str(path)
    where = f"{path.name} in {path.parent.parent.name}\\{path.parent.name}"
    if op["do"] == "export" and op["kind"] == "stl":
        rows = [o for o in look.get("objects") or [] if o["type"] in ("mesh", "font", "curve") and (o["selected"] or not op.get("selected"))]
        by = float(op.get("scale") or 1)
        size = [v * by for v in _spread(rows) or [0, 0, 0]]
        tiny = " That is tiny: say for example “export it for printing, 5 centimeters wide”." if max(size) < 8 else ""
        return f"Saved {where}. For the printer it is {' by '.join(f'{v:.3g}' for v in size)} millimeters.{tiny}"
    return f"Saved {where}."
