"""Drawing in Paint by voice: "draw a red triangle in the middle", "make it
bigger", "a house with a tree next to it", "write hello under it", "undo".

He picked a tool and a colour and never drew, for 20 seconds (the user's test
of 0.4.5, 2026-12-23). Now he takes the picture out of Paint (select all,
copy), draws into it, puts it back (paste) as one step that Ctrl+Z takes
back, and looks at Paint's picture again before he says that it is done. The
same in the old and the new Paint, in any language, at any size. What was on
the clipboard comes back afterwards.

Every thing he drew is remembered with the picture that was under it: "make it
red" draws it again. The small pictures are in drawings.md."""

from __future__ import annotations

import asyncio
import math
import random
import re
import sys
import time
from dataclasses import dataclass, field, replace
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from ..instant import InstantError, Intent
from .blender import _COLOUR, _COLOURS, _NUMBER
from .freecad import value

_I = re.IGNORECASE
INK = "#1B1B1B"
MORE = {"light pink": "#FFC4DD", "rose clair": "#FFC4DD", "dark orange": "#D9621A", "gold": "#F2B632", "golden": "#F2B632", "doré": "#F2B632", "silver": "#C9CDD1", "skin": "#F3C9A5", "light purple": "#C79BEA", "light yellow": "#FFF1A0", "dark purple": "#4B1D70"}
COLOURS = {**_COLOURS, **MORE}
COLOUR = rf"(?:{'|'.join(sorted(map(re.escape, COLOURS), key=len, reverse=True))})(?:e?s)?"


def colour(word: str) -> str | None:
    w = " ".join(word.casefold().split())
    return COLOURS.get(w) or COLOURS.get(re.sub(r"s$", "", w)) or COLOURS.get(re.sub(r"es$", "", w))


@dataclass
class Part:
    kind: str
    at: list[float]
    fill: str | None = None
    edge: str | None = INK
    wide: float = 1.6
    main: bool = False  # its filling is the colour that is asked for
    main_edge: bool = False


@dataclass
class Thing:
    """One thing on the picture: its parts in a box of 100 by 100, and where
    that box lies, in pixels of the picture."""

    name: str
    parts: list[Part]
    x: float = 0
    y: float = 0
    w: float = 0
    h: float = 0
    turn: float = 0
    text: str = ""
    shape: bool = False  # one plain shape: its colour is its line until it is filled
    ink: str | None = None  # the colour that was asked for
    filled: bool | None = None
    wide: float | None = None
    rim: str | None = None  # the colour of its outline, when one was asked for
    flip: str = ""  # "x": left and right changed over, "y": top and bottom

    @property
    def box(self) -> tuple[float, float, float, float]:
        return (self.x, self.y, self.x + self.w, self.y + self.h)


# --------------------------------------------------------- the small pictures

_library: dict[str, tuple[float, list[Part]]] = {}


def library() -> dict[str, tuple[float, list[Part]]]:
    if not _library:
        for block in Path(__file__).with_name("drawings.md").read_text("utf-8").split("\n## ")[1:]:
            head, *rows = [r.strip() for r in block.strip().splitlines() if r.strip()]
            names, _, wide = head.partition("=")
            parts = [part(r) for r in rows]
            for name in names.split("|"):
                _library[name.strip().casefold()] = (float(wide or 100) / 100, parts)
    return _library


def part(row: str) -> Part:
    """One line of drawings.md. What cannot be read is an error."""
    kind, *words = row.split()
    numbers = []
    while words and re.fullmatch(r"-?\d+(?:\.\d+)?", words[0]):
        numbers.append(float(words.pop(0)))
    rest = " ".join(words)
    wide = float(m[1]) if (m := re.search(r"\bwide ([\d.]+)", rest)) else 1.6
    rest = re.sub(r"\bwide [\d.]+", "", rest).strip()
    fill, _, edge = rest.partition("edge")
    fill, edge = fill.strip(), edge.strip()
    if kind not in _KINDS or len(numbers) not in _KINDS[kind] and (_KINDS[kind] or len(numbers) < 4 or len(numbers) % 2):
        raise ValueError(f"“{row[:60]}” is not a line of a picture")
    for w in (fill, edge):
        if w and w != "none" and colour(w.lstrip("*")) is None:
            raise ValueError(f"“{w}” is no colour in “{row[:60]}”")
    return Part(kind, numbers, colour(fill.lstrip("*")) if fill and fill != "none" else None, None if edge == "none" else colour(edge.lstrip("*")) if edge else INK, wide, fill.startswith("*"), edge.startswith("*"))


_KINDS = {"box": (4,), "round": (4,), "oval": (4,), "heart": (4,), "star": (4,), "moon": (4,), "arch": (4,), "arc": (6,), "poly": (), "line": (), "curve": ()}


# ------------------------------------------------------------------ drawing it


def outline(p: Part) -> list[tuple[float, float]]:
    """The corners of a part, in its box of 100 by 100."""
    a = p.at
    if p.kind in ("poly", "line"):
        return list(zip(a[::2], a[1::2]))
    if p.kind == "curve":
        return _smooth(list(zip(a[::2], a[1::2])))
    x, y, w, h = a[:4]
    ring = lambda f, t, n=120: [(x + w / 2 + w / 2 * math.cos(math.radians(f + (t - f) * i / n)), y + h / 2 + h / 2 * math.sin(math.radians(f + (t - f) * i / n))) for i in range(n + 1)]  # noqa: E731
    if p.kind == "box":
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    if p.kind == "round":
        r, out = min(w, h) * 0.2, []
        for cx, cy, f in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
            out += [(cx + r * math.cos(math.radians(f + d)), cy + r * math.sin(math.radians(f + d))) for d in range(0, 91, 6)]
        return out
    if p.kind == "oval":
        return ring(0, 360)
    if p.kind == "arc":
        f, t = a[4], a[5]
        return ring(f, t if t > f else t + 360)
    if p.kind == "arch":
        top = ring(180, 360)
        n, out = 4, list(top)
        for i in range(n):  # the scallops under it
            left = x + w - i * w / n
            out += [(left - w / n / 2 + w / n / 2 * math.cos(math.radians(d)), y + h / 2 - h * 0.09 * math.sin(math.radians(d))) for d in range(0, 181, 12)]
        return out
    if p.kind == "star":
        out = []
        for i in range(10):
            r = 1.0 if i % 2 == 0 else 0.40
            out.append((math.sin(math.pi * i / 5) * r, -math.cos(math.pi * i / 5) * r))
        return _fit(out, x, y, w, h)
    if p.kind == "heart":
        out = [(16 * math.sin(t) ** 3, -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))) for t in (math.tau * i / 160 for i in range(160))]
        return _fit(out, x, y, w, h)
    if p.kind == "moon":
        outer = [(math.cos(math.radians(d)), math.sin(math.radians(d))) for d in range(-60, -301, -4)]
        cx = 0.62
        r = math.dist((cx, 0), outer[0])
        a0, a1 = math.atan2(outer[-1][1], outer[-1][0] - cx), math.atan2(outer[0][1], outer[0][0] - cx)
        a0, a1 = (a0 if a0 > 0 else a0 + math.tau), (a1 if a1 > 0 else a1 + math.tau)
        inner = [(cx + r * math.cos(a0 + (a1 - a0) * i / 50), r * math.sin(a0 + (a1 - a0) * i / 50)) for i in range(51)]
        return _fit(outer + inner, x, y, w, h)
    raise ValueError(p.kind)


def _fit(points, x, y, w, h):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return [(x + (a - min(xs)) / (max(xs) - min(xs)) * w, y + (b - min(ys)) / (max(ys) - min(ys)) * h) for a, b in points]


def _smooth(points):
    """A soft line through the points (Catmull-Rom)."""
    if len(points) < 3:
        return points
    p, out = [points[0], *points, points[-1]], []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1 : i + 3]
        for s in range(14):
            t = s / 14
            out.append(tuple(0.5 * (2 * b[k] + (c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t * t + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t**3) for k in (0, 1)))
    return [*out, points[-1]]


CLOSED = {"box", "round", "oval", "poly", "heart", "star", "moon", "arch"}


def paint(picture: Image.Image, thing: Thing) -> Image.Image:
    """The picture with the thing on it."""
    out = picture.copy()
    if thing.text:
        return _written(out, thing)
    room = max(8, int(max(thing.w, thing.h) * 0.08))
    if thing.turn:
        # As much as its corners reach out: a line that stood upright lost its
        # ends, an arrow its head.
        room += int(math.hypot(thing.w, thing.h) - min(thing.w, thing.h)) // 2 + 1
    left, top = int(thing.x) - room, int(thing.y) - room
    wide, high = int(thing.w) + 2 * room + 2, int(thing.h) + 2 * room + 2
    s = 4 if max(wide, high) < 700 else 3 if max(wide, high) < 1100 else 2
    tile = Image.new("RGBA", (wide * s, high * s), (0, 0, 0, 0))
    pen = ImageDraw.Draw(tile)
    unit = min(thing.w or thing.h, thing.h or thing.w) / 100 if thing.w and thing.h else max(thing.w, thing.h) / 100
    cos, sin = math.cos(math.radians(thing.turn)), math.sin(math.radians(thing.turn))
    cx, cy = thing.x + thing.w / 2, thing.y + thing.h / 2

    def to(q):
        q = (100 - q[0] if "x" in thing.flip else q[0], 100 - q[1] if "y" in thing.flip else q[1])
        x, y = thing.x + q[0] / 100 * thing.w - cx, thing.y + q[1] / 100 * thing.h - cy
        return ((cx + x * cos - y * sin - left) * s, (cy + x * sin + y * cos - top) * s)

    for p in thing.parts:
        fill, edge = p.fill, p.edge
        if thing.shape:
            fill = (thing.ink or "#FFD21F") if thing.filled else None
            edge = (INK if thing.filled else thing.ink or INK) if p.kind in CLOSED else thing.ink or INK
        elif thing.ink:
            fill = thing.ink if p.main else fill
            edge = thing.ink if p.main_edge else edge
        if thing.rim and p.kind in CLOSED:
            edge = thing.rim
        thick = max(2.0 if not thing.shape else 3.0, (thing.wide or (p.wide * unit if not thing.shape else 3.0))) * s
        points = [to(q) for q in outline(p)]
        closed = p.kind in CLOSED or p.kind == "arc" and p.fill is not None  # the shell of a turtle
        if closed and fill:
            pen.polygon(points, fill=fill)
        if edge:
            line = [*points, points[0]] if closed else points
            pen.line(line, fill=edge, width=max(1, round(thick)))
            r = thick / 2
            for a, b in line if thick > 2 else ():
                pen.ellipse((a - r, b - r, a + r, b + r), fill=edge)
    tile = tile.resize((wide, high), Image.Resampling.BOX)
    out.paste(tile, (left, top), tile)
    return out


def _font(size: int):
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def text_size(text: str, high: float) -> tuple[int, int]:
    box = ImageDraw.Draw(Image.new("L", (4, 4))).multiline_textbbox((0, 0), text, font=_font(max(8, int(high))))
    return int(box[2]) + 2, int(box[3]) + 2


def _written(out: Image.Image, thing: Thing) -> Image.Image:
    size = max(8, int(thing.h))
    while size > 8 and text_size(thing.text, size)[1] > thing.h + 2:
        size -= 1
    ImageDraw.Draw(out).multiline_text((thing.x, thing.y), thing.text, font=_font(size), fill=thing.ink or INK)
    return out


# -------------------------------------------------------------- understanding

_LEAD = re.compile(r"^(?:(?:okay|ok|so|now|then|and|and then|alright|all right|well|please|apollo|yes|yeah|no|just|also|can you|could you|will you|try to|i want you to|i'd like you to|i want to|let'?s|alors|maintenant|puis|et|bon|oui|non|est-ce que tu peux|tu peux|peux-tu|je veux que tu)\b[\s,.!]*)+", _I)
_END = re.compile(r"(?:[\s,]+(?:please|now|for me|in paint|on paint|dans paint|sur paint|with paint|s'il te pla[iî]t|stp|maintenant|again|thanks|man))+$", _I)
_DRAW = r"(?:draw|paint|sketch|make|add|create|put|do(?! not\b)|give me|place|insert|dessine|peins|fais|ajoute|mets|trace|cr[ée]e)(?: moi| me| us)?"
_SHAPES: dict[str, tuple[str, str, float, tuple[float, ...]]] = {  # what is said: (name, kind, wide for its height, corners)
    r"circles?|cercles?|ronds?|disc?ks?|discs?|disques?|balls?": ("circle", "oval", 1, ()), r"ovals?|ellipses?|ovales?": ("oval", "oval", 1.6, ()), r"squares?|carr[ée]s?|squared": ("square", "box", 1, ()), r"(?:rounded|round) (?:rectangles?|squares?|box(?:es)?)|rectangles? arrondis?": ("rounded rectangle", "round", 1.6, ()),
    r"rectangles?|box(?:es)?": ("rectangle", "box", 1.6, ()), r"right(?:[- ]angled?)? triangles?|triangles? rectangles?": ("right triangle", "poly", 1, (2, 2, 98, 98, 2, 98)), r"triangles?|try ?angles?": ("triangle", "poly", 1.12, (50, 2, 98, 98, 2, 98)), r"diamonds?|rhombus(?:es)?|losanges?": ("diamond", "poly", 0.8, (50, 1, 99, 50, 50, 99, 1, 50)),
    r"pentagons?|pentagones?": ("pentagon", "poly", 1.05, (50, 1, 99, 38, 81, 98, 19, 98, 1, 38)), r"hexagons?|hexagones?": ("hexagon", "poly", 1.15, (25, 1, 75, 1, 99, 50, 75, 99, 25, 99, 1, 50)), r"octagons?|octogones?": ("octagon", "poly", 1, (30, 1, 70, 1, 99, 30, 99, 70, 70, 99, 30, 99, 1, 70, 1, 30)),
    r"cross(?:es)?|croix": ("cross", "poly", 1, (35, 1, 65, 1, 65, 35, 99, 35, 99, 65, 65, 65, 65, 99, 35, 99, 35, 65, 1, 65, 1, 35, 35, 35)), r"stars?|[ée]toiles?": ("star", "star", 1, ()), r"hearts?|c(?:oe|œ)urs?": ("heart", "heart", 1.05, ()),
}  # fmt: skip
_SHAPE = re.compile("|".join(f"(?P<s{i}>{p})" for i, p in enumerate(_SHAPES)), _I)
_LINE = re.compile(r"\b(?P<what>lines?|lignes?|traits?|arrows?|fl[èe]ches?)\b", _I)
_LINE_WAY = re.compile(r"\b(?:wavy|curvy|curved|zig ?zag|ondul[ée]e|horizontale?|verticale?|diagonale?|straight|droite?)\b", _I)
_BIG = {"tiny": 0.35, "very small": 0.4, "minuscule": 0.35, "small": 0.55, "little": 0.55, "petit": 0.55, "petite": 0.55, "medium": 1.0, "normal": 1.0, "moyen": 1.0, "big": 1.6, "large": 1.6, "grand": 1.6, "grande": 1.6, "gros": 1.6, "grosse": 1.6, "very big": 2.1, "huge": 2.3, "giant": 2.4, "enormous": 2.4, "énorme": 2.3, "immense": 2.3, "tall": 1.5}
_SIZE = rf"(?:{'|'.join(sorted(_BIG, key=len, reverse=True))})"
_SPOTS = {  # 0 to 1 of what can be seen
    r"(?:the )?(?:top|upper)[- ]left(?:[- ](?:corner|side|hand corner))?|(?:the )?left(?: corner)? (?:at|on) (?:the )?top|en haut [àa] gauche|(?:le )?coin (?:en haut [àa] gauche|sup[ée]rieur gauche)": (0.0, 0.0), r"(?:the )?(?:top|upper)[- ]right(?:[- ](?:corner|side|hand corner))?|en haut [àa] droite|(?:le )?coin (?:en haut [àa] droite|sup[ée]rieur droit)": (1.0, 0.0),
    r"(?:the )?(?:bottom|lower)[- ]left(?:[- ](?:corner|side|hand corner))?|en bas [àa] gauche|(?:le )?coin en bas [àa] gauche": (0.0, 1.0), r"(?:the )?(?:bottom|lower)[- ]right(?:[- ](?:corner|side|hand corner))?|en bas [àa] droite|(?:le )?coin en bas [àa] droite": (1.0, 1.0),
    r"(?:the )?(?:middle|cent(?:er|re))(?: (?:of|on) (?:the )?(?:page|picture|screen|canvas|image|drawing))?|(?:au |le )?(?:milieu|centre)(?: de (?:la page|l'image))?": (0.5, 0.5), r"(?:the )?(?:very )?top(?: (?:of|on) (?:the )?(?:page|picture|screen|canvas|image))?|(?:the )?sky|en haut|(?:le )?ciel": (0.5, 0.0), r"(?:the )?(?:very )?bottom(?: (?:of|on) (?:the )?(?:page|picture|screen|canvas|image))?|(?:the )?ground|en bas|(?:le )?sol": (0.5, 1.0),
    r"(?:the )?left(?:[- ](?:hand )?side)?(?: (?:of|on) (?:the )?(?:page|picture|screen|canvas|image))?|(?:[àa] |la )?gauche": (0.0, 0.5), r"(?:the )?right(?:[- ](?:hand )?side)?(?: (?:of|on) (?:the )?(?:page|picture|screen|canvas|image))?|(?:[àa] |la )?droite": (1.0, 0.5),
}  # fmt: skip
_AT = [(re.compile(rf"(?:[\s,]+(?:in|on|at|to|near|into|towards?|over|up|down|dans|sur|au|vers|[àa]))*\s*\b(?:{p})$", _I), at) for p, at in _SPOTS.items()]
_NEXT = re.compile(
    r"[\s,]+(?P<how>(?:to the |on the |at the )?(?:left|right)(?: side)? (?:of|from)|(?:just |right |directly )?(?:next to|beside|near|close to|by)|(?:just |right |directly )?(?:above|over|on top of)|(?:just |right |directly )?(?:under|underneath|below|beneath)|inside(?: of)?|in the middle of|in|into|within|on|around|(?:[àa] )?(?:gauche|droite) (?:de|du)|[àa] c[ôo]t[ée] (?:de|du)|au[- ]dessus (?:de|du)|sous|en[- ]dessous (?:de|du)|dans|sur) "
    r"(?P<who>(?:the |my |this |that |le |la |les |l'|mon |ma |ce |cette )?[^\W\d][\w' -]{0,30}?)$",
    _I,
)
_MANY = {"a": 1, "an": 1, "un": 1, "une": 1, "the": 1, "some": 3, "several": 4, "a few": 3, "a couple of": 2, "a lot of": 7, "many": 7, "lots of": 7, "des": 3, "quelques": 3, "plusieurs": 4}


@dataclass
class Wish:
    """What is asked for: `do` is add, change, erase, clear, back or text."""

    do: str
    thing: str = ""  # its name, "" for the last one
    many: int = 1
    ink: str | None = None
    filled: bool | None = None
    size: float | None = None  # times the usual size, or in pixels when it is over 9
    wide: float | None = None
    high: float | None = None
    spot: tuple[float, float] | None = None
    side: str = ""
    beside: str = ""
    line: str = ""
    ends: tuple = ()
    text: str = ""
    move: tuple[float, float] | None = None
    turn: float = 0
    thick: float | None = None
    more: dict = field(default_factory=dict)


def _plain(text: str) -> str:
    text = re.sub(r"(?<=\w)-(?=(?:le|la|les|moi|toi)\b)", " ", text.replace("’", "'"))
    said = " ".join(text.replace("×", " x ").split()).strip(" .!?,")
    said = _END.sub("", _LEAD.sub("", said)).strip(" .!?,")
    return re.sub(r"^(draw|paint|put|make|add|write|dessine|fais|mets|ajoute|[ée]cris)\s*,\s*", r"\1 ", said, flags=_I)


def _number(word: str) -> float:
    return value(word)


def _spot(text: str) -> tuple[tuple[float, float] | None, str]:
    for pattern, at in _AT:
        if m := pattern.search(text):
            return at, text[: m.start()].strip(" ,")
    return None, text


def _thing(words: str, new: bool = False) -> Wish | None:
    """"a big red triangle in the middle", "three small stars", "a house next to the tree"."""
    w = " ".join(words.split()).strip(" ,.")
    wish = Wish("add")
    line = _line(w)
    if line is not None:
        return line
    if m := re.search(rf"[\s,]+(?:with|having|avec) (?:a |an |une? )?(?P<c>{COLOUR}) (?:outline|border|edges?|contour|bordure)$", w, _I):
        wish.more["edge"], w = colour(m["c"]), w[: m.start()]
    if m := re.search(r"[\s,]+(?:that is |which is |and )?(?:filled(?: in)?|solid|colou?red in|rempli[es]?|plein[es]?)(?: (?:with|in|de|en) (?P<c>[\w ]+))?$", w, _I):
        if m["c"] and colour(m["c"]) is None:
            return None
        wish.filled, wish.ink, w = True, colour(m["c"]) if m["c"] else None, w[: m.start()]
    wish.spot, w = _spot(w)
    if wish.spot is None and (m := _NEXT.search(w)) and not re.fullmatch(COLOUR, m["who"], _I):
        if not _a_thing(m["who"]):
            return None
        wish.side, wish.beside, w = _side(m["how"]), _bare(m["who"]), w[: m.start()]
    if m := re.search(rf"[\s,]+(?:(?:of|with|that is|which is|about|de|d'environ) )?(?P<a>{_NUMBER})(?: ?(?:pixels?|px))?(?: (?:by|x|par|sur) (?P<b>{_NUMBER})(?: ?(?:pixels?|px))?| (?:wide|across|big|high|tall|de large|de haut))?$", w, _I):
        wish.wide = _number(m["a"])
        wish.high = _number(m["b"]) if m["b"] else None
        w = w[: m.start()]
    if m := re.search(rf"[\s,]+(?:in |of |en |de )?(?P<c>{COLOUR})$", w, _I):
        wish.ink, w = colour(m["c"]), w[: m.start()]
    if m := re.match(rf"(?P<n>a few|a couple of|a lot of|lots of|{'|'.join(k for k in _MANY if ' ' not in k)}|{_NUMBER}|another|one more|encore une?|encore un)\b ?(?:more |other |autres )?", w, _I):
        n = m["n"].casefold()
        wish.many = _MANY.get(n) or (1 if n.startswith(("another", "one more", "encore")) else int(_number(n)))
        w = w[m.end() :]
    if not 1 <= wish.many <= 40:
        return None
    while m := re.match(rf"(?P<f>filled(?:[- ]in)?|solid|colou?red|empty|hollow|outlined?|not filled)\b ?|(?P<s>{_SIZE})\b,? ?|(?P<c>{COLOUR})\b,? ?|(?:nice|simple|cute|beautiful|pretty|cool|little bit|joli[es]?|beau|belle|perfect|new|real|colou?r) ", w, _I):
        if m["s"]:
            wish.size = _BIG[m["s"].casefold()]
        elif m["c"]:
            wish.ink = colour(m["c"])
        elif m["f"]:
            wish.filled = not re.match(r"empty|hollow|outline|not", m["f"], _I)
        w = w[m.end() :]
    if m := re.search(rf" (?P<s>{_SIZE})$", w, _I):
        wish.size, w = _BIG[m["s"].casefold()], w[: m.start()]
    if m := re.search(rf"[ ](?P<c>{COLOUR})$", w, _I):  # "une maison rouge"
        wish.ink, w = wish.ink or colour(m["c"]), w[: m.start()]
    if (name := known(w)) is None:
        w = re.sub(r"^(?:an?|the|une?|le|la|les|des) ", "", w, flags=_I)
        if not new or not re.fullmatch(r"[^\W\d_]{3,}(?:[ '-][^\W\d_]+){0,3}", w) or _NO_PICTURE.search(w) or re.search(r"\b(?:avec|et|with|and)\b", w, _I):
            return None
        name = wish.more["new"] = w.casefold()
    wish.thing = name
    return wish


# "Draw a conclusion", and words that are left over when a sentence was not understood.
_NO_PICTURE = re.compile(
    r"\b(?:conclusions?|attention|blanks?|breaths?|bath|parallels?|comparisons?|distinctions?|cards?|curtains?|money|inspiration|something|anything|nothing|it|that|this|them|what|which|who|how|on|in|at|to|for|from|with|and|or|of my|like|by|about|quelque chose|rien|attention|the|my|your|his|her|picture|drawing|image|dessin|shape|thing|stuff|tool|brush|pencil|file|window|tab|menu|button)\b", _I)


def known(words: str) -> str | None:
    """The shape or the small picture with this name."""
    w = " ".join(re.sub(r"[-]", " ", words.casefold()).split())
    lib = library()
    if m := _SHAPE.fullmatch(w):
        return list(_SHAPES.values())[int(m.lastgroup[1:])][0]
    for form in (w, re.sub(r"s$", "", w), re.sub(r"ies$", "y", w), re.sub(r"es$", "", w), w.replace(" ", "-"), re.sub(r"(?: (?:face|picture|drawing))$", "", w)):
        if form in lib:
            return form
    return None


def _line(w: str) -> Wish | None:
    wish = Wish("add", thing="line")
    ends = re.search(r"[\s,]+(?:from|de|du|depuis) (?P<a>.+?) (?:to|until|[àa]|jusqu'(?:[àa]|au)|au|vers) (?P<b>.+)$", w, _I)
    if ends:
        a, b = _spot("x in " + ends["a"])[0], _spot("x in " + ends["b"])[0]
        if a is None or b is None:
            return None
        wish.ends, w = (a, b), w[: ends.start()]
    elif (across := re.search(r"[\s,]+(?:all the way )?(?:across|through|along)(?: the (?:page|picture|screen|canvas|(?P<at>middle|cent(?:er|re)|top|bottom)))?(?: of the (?:page|picture|canvas))?$", w, _I)) is not None:
        high = {"top": 0.0, "bottom": 1.0}.get((across["at"] or "").casefold(), 0.5)
        wish.ends, w = (((0.5, 0.0), (0.5, 1.0)) if re.search(r"\bvertical", w, _I) else ((0.0, high), (1.0, high))), w[: across.start()]
    else:
        wish.spot, w = _spot(w)
        if wish.spot is None and (m := _NEXT.search(w)):
            wish.side, wish.beside, w = _side(m["how"]), _bare(m["who"]), w[: m.start()]
    m = _LINE.search(w)
    if m is None:
        return None
    rest = (w[: m.start()] + " " + w[m.end() :]).strip()
    way = " ".join(_LINE_WAY.findall(rest)).casefold()
    rest = _LINE_WAY.sub("", rest)
    if c := re.search(rf"\b(?:in |en )?(?P<c>{COLOUR})\b", rest, _I):
        wish.ink, rest = colour(c["c"]), rest[: c.start()] + rest[c.end() :]
    if t := re.search(r"\b(?:(?P<t>thick|fat|bold|[ée]paisse?|large)|(?P<n>thin|fine?))\b", rest, _I):
        wish.thick, rest = (12.0 if t["t"] else 1.5), rest[: t.start()] + rest[t.end() :]
    if s := re.search(rf"\b(?:(?P<s>{_SIZE})|(?P<l>long|longue)|(?P<k>short|courte?))\b", rest, _I):
        wish.size, rest = (_BIG[s["s"].casefold()] if s["s"] else 1.8 if s["l"] else 0.5), rest[: s.start()] + rest[s.end() :]
    if re.sub(r"\b(?:an?|une?|the|la|le|one|another|encore)\b", "", rest, flags=_I).strip(" ,"):
        return None
    if re.match(r"arrow|fl[èe]che", m["what"], _I):
        wish.thing = "arrow"
        if wish.spot and not wish.ends and wish.spot in ((0.0, 0.5), (1.0, 0.5), (0.5, 0.0), (0.5, 1.0)):
            wish.line, wish.spot = {(0.0, 0.5): "left", (1.0, 0.5): "right", (0.5, 0.0): "up", (0.5, 1.0): "down"}[wish.spot], None  # "an arrow to the left"
    wish.line = wish.line or ("wavy" if re.search(r"wav|curv|ondul", way) else "zigzag" if "zig" in way else "vertical" if "vertical" in way else "diagonal" if "diagonal" in way else "")
    return wish


def _a_thing(words: str) -> bool:
    """It can be on the picture: not "my desktop"."""
    w = re.sub(rf"^{COLOUR} | {COLOUR}$", "", _bare(words), flags=_I)
    return bool(re.fullmatch(_IT, words.strip(), _I) or known(w) or re.fullmatch(r"(?:it|text|words?|line|arrow|texte|mots?|ligne|fl[èe]che)", w, _I))


def _side(how: str) -> str:
    for side, pattern in (("around", r"\b(?:a)?round\b|autour"), ("left", r"left|gauche"), ("right", r"right (?:side )?(?:of|from)|right of|droite|next|beside|near|close|\bby\b|c[ôo]t[ée]"), ("top", r"above|over|on top|dessus"), ("under", r"under|below|beneath|sous|dessous"), ("in", r".")):
        if re.search(pattern, how, _I):
            return side
    return "in"


_THE = re.compile(r"^(?:(?:the|my|this|that|these|those|its|all|le|la|les|mon|ma|mes|ce|cette|ces|tous|toutes)\s+|l')(?=\w)", _I)


def _bare(words: str) -> str:
    return _THE.sub("", _THE.sub("", words.strip())).strip()


_IT = r"(?:it|this|that|them|this one|that one|the (?:thing|shape|drawing|picture|last one)|le|la|les|[çc]a|celui-l[àa])"
_WHO = rf"(?P<who>{_IT}|(?:the |this |that |my |all the |le |la |les |l'|mon |ma |ce |cette )?[^\W\d][\w' -]{{1,30}}?)"
_RECOLOUR = re.compile(rf"^(?:make|turn|paint|colou?r|change|put|do|mets|rends|peins|colorie|change|fais)(?: the colou?r of| la couleur (?:de|du))? {_WHO}(?:'s colou?r)?(?: (?:to|in|into|en|with|be))?(?: (?:the colou?r|all|completely|tout))? (?P<c>{COLOUR})(?: (?:instead|colou?r))?$", _I)
_FILL = re.compile(rf"^(?:fill|colou?r|remplis|colorie)(?: in)? {_WHO}(?: in)?(?: (?:with|in|de|en|avec)(?: (?:the colou?r|du|le|la))?)? (?P<c>{COLOUR})$|^(?:fill|remplis)(?: in)? (?P<who2>{_IT})(?: in)?$", _I)
_GROW = re.compile(rf"^(?:make|scale|resize|rends|mets|fais|get|change)(?: {_WHO})? (?:(?P<n>twice|half|double|two times|three times|deux fois|trois fois|{_NUMBER} times)(?: as)? ?(?P<w>big|large|bigger|larger|small|smaller|the size|(?:plus )?(?:grande?|petite?))?|(?P<p>much |a (?:bit|little|lot) |even |way |un peu |beaucoup )?(?P<b>bigger|larger|taller|wider|smaller|tinier|thicker|thinner|plus (?:grande?|grosse?|gros|petite?|large|haute?|[ée]paisse?|fine?)))$|^(?P<b2>bigger|larger|smaller|plus (?:grand|gros|petit))$|^(?P<n2>twice|half|two times|three times|deux fois|trois fois) (?:as |plus )?(?P<w2>big|large|small|grande?|petite?|gros)$|^(?P<v>enlarge|shrink|agrandis|r[ée]tr[ée]cis) (?P<who2>.+)$", _I)
_WAYS = {"left": (-1, 0), "gauche": (-1, 0), "right": (1, 0), "droite": (1, 0), "up": (0, -1), "higher": (0, -1), "haut": (0, -1), "down": (0, 1), "lower": (0, 1), "bas": (0, 1), "upwards": (0, -1), "downwards": (0, 1)}
_MOVE = re.compile(rf"^(?:move|push|shift|slide|put|bring|drag|d[ée]place|bouge|mets|pousse)(?: {_WHO})??(?: (?P<p>a (?:bit|little)|a lot|much|far|un peu|beaucoup))?(?: (?:by )?(?P<n>{_NUMBER}) ?(?:pixels?|px)?)?(?: (?:more|further|plus))?(?: (?:to|towards?|on|vers|[àa]))?(?: (?:the|la|le))? (?P<way>{'|'.join(sorted(_WAYS, key=len, reverse=True))})(?: (?:side|by (?P<m>{_NUMBER})(?: ?(?:pixels?|px))?|(?P<q>a (?:bit|little)|a lot|un peu)|(?P<k>{_NUMBER}) ?(?:pixels?|px)))?$", _I)
_PUT = re.compile(rf"^(?:move|put|place|bring|drag|mets|place|d[ée]place|pose) {_WHO}(?P<where>[\s,]+(?:in|on|at|to|into|near|next|beside|by|above|over|under|below|underneath|inside|left|right|dans|sur|sous|au|[àa]|en|vers)\b.+)$", _I)
_ERASE = re.compile(rf"^(?:erase|delete|remove|get rid of|take (?:away|out|off)|rub out|efface|supprime|enl[èe]ve|gomme) {_WHO}(?: (?:from (?:the )?(?:picture|drawing|page)|out|away))?$", _I)
_CLEAR = re.compile(r"^(?:(?:erase|delete|remove|clear|clean|wipe|efface|supprime|vide|nettoie) (?:everything|it all|all|all of (?:it|this|that)|the (?:whole )?(?:page|picture|canvas|drawing|screen|image|sheet)|tout|la page|l'image|le dessin)(?: (?:out|up|on (?:the |this )?(?:page|picture|canvas)))?|clear|start (?:over|again|fresh)|(?:(?:start|make|open|take|create|begin|give me|i want|let's start)(?: me)? (?:with )?(?:a |an )?)?(?:new|blank|clean|empty|fresh) (?:page|canvas|sheet|picture|drawing|image|painting)|(?:(?:commence|fais|ouvre)[rz]? )?(?:une? )?(?:nouvelle (?:page|image)|nouveau dessin|page blanche)|recommence)$", _I)
_BACK = re.compile(rf"^(?:make|paint|colou?r|turn|fill|set|change|mets|peins|remplis|rends) (?:the |le |l'|la )?(?:whole )?(?:background|page|canvas|sky|fond|arri[èe]re-plan|ciel)(?: (?:in|to|with|en|de|with the colou?r|colou?r to))? (?P<c>{COLOUR})$|^(?:an? |une? )?(?P<c2>{COLOUR}) (?:background|fond)$", _I)
_TURN = re.compile(rf"^(?:rotate|turn|tilt|spin|tourne|incline|fais tourner)(?: {_WHO})?(?: (?:by |de )?(?P<n>{_NUMBER}) ?(?:°|degrees?|degr[ée]s?)?)?(?: (?:to the |vers la |[àa] )?(?P<way>left|right|gauche|droite|clockwise|counter[- ]?clockwise|upside down))?$", _I)
_COPY = re.compile(rf"^(?:copy|duplicate|copie|duplique) {_WHO}$|^(?:draw |make |add )?(?P<n>another|one more|{_NUMBER} more|encore une?)(?: one| of (?:them|those|it))?$", _I)
_WRITE = re.compile(r"^(?:write|type|put|add|[ée]cris|mets|ajoute)(?: the)?(?: (?:words?|text|name|title|mots?|texte|titre))?[\s:,]+(?P<t>.+)$", _I)
_WORDS = re.compile(r"^(?:write|type|[ée]cris)\b|^(?:put|add|mets|ajoute) (?:the |le |un |a )?(?:words?|text|name|title|mots?|texte|titre)\b", _I)


_AN = r"(?:an?|une?|some|another|two|three|four|five|six|seven|eight|nine|ten|\d+|des|deux|trois|quatre|cinq)"
_WORDING = (  # the same in the words the rest knows
    (re.compile(rf"^(?:i want|i'd like|i would like|i need|we need|there should be|let there be|je veux|je voudrais|il faut|il me faut) (?={_AN}\b)", _I), "draw "),
    (re.compile(rf"^(?:put|place|mets|pose) (?={_AN}\b)", _I), "draw "),
    (re.compile(r"\ban? (?:row|line|bunch|group|column|couple) of (?=(?:two|three|four|five|six|seven|eight|nine|ten|\d+)\b)", _I), ""),
    (re.compile(r"\b(?P<n>two|three|four|five|six|seven|eight|nine|ten|\d+) (?P<w>[\w ]+?) (?:in a (?:row|line)|side by side)\b", _I), r"\g<n> \g<w>"),
    (re.compile(r"\b(?:pointing|that points|which points|facing) (?:to(?:wards?)? )?(?:the )?(?P<w>left|right)\b", _I), r"to the \g<w>"),
    (re.compile(r"\b(?:pointing|that points|which points|facing) (?:to(?:wards?)? )?(?:the )?up(?:wards?)?\b", _I), "to the top"),
    (re.compile(r"\b(?:pointing|that points|which points|facing) (?:to(?:wards?)? )?(?:the )?down(?:wards?)?\b", _I), "to the bottom"),
    (re.compile(r"\ban? (?:second|third|fourth|new) (?=\w)", _I), "another "),
    (re.compile(r"\b(?:the )?(?:first|last|other|previous) one\b", _I), "it"),
    (re.compile(r"\b(?:the )same (?:thing|one|shape)(?: again)?\b", _I), "another one"),
    (re.compile(r"\b(?:an? |the )?(?:landscape|scene|scenery|view|un paysage) (?=(?:with|of|avec)\b)", _I), ""),
    (re.compile(r"^(?P<d>draw|paint|dessine|fais|peins) (?:with|of|avec) ", _I), r"\g<d> "),
    (re.compile(r"\b(?:in|into) (?:the|a|one) corner$|\bdans (?:le|un) coin$", _I), "in the top right corner"),
)
_PICTURE_OPS = (
    ("mirror", re.compile(r"^(?:flip|mirror|reverse|retourne|inverse) (?:the |my |this |la |le |l')?(?:whole )?(?:picture|image|drawing|page|canvas|photo|dessin)(?: (?:horizontally|left (?:to|and) right|sideways|horizontalement|around|over))?$", _I)),
    ("upside", re.compile(r"^(?:flip|mirror|turn|retourne) (?:the |my |this |la |le |l')?(?:whole )?(?:picture|image|drawing|page|canvas|photo|dessin) (?:vertically|upside down|verticalement|[àa] l'envers)$", _I)),
    ("grey", re.compile(r"^(?:make|turn|change|convert|put|mets|passe) (?:the |my |this |la |le |l')?(?:whole )?(?:picture|image|drawing|photo|dessin|it|everything|tout)(?: (?:to|in|into|en))? (?:black and white|gr[ea]y(?:scale)?|noir et blanc)$", _I)),
    ("negative", re.compile(r"^(?:(?:invert|reverse|flip) (?:the |all the |all )?colou?rs?(?: of (?:the |this )?(?:picture|image|drawing))?|invert (?:the |this )?(?:picture|image|drawing)|(?:make|turn) (?:it|the (?:picture|image)) (?:in)?to a negative|inverse les couleurs)$", _I)),
    ("lighter", re.compile(r"^(?:make (?:the |this )?(?:whole )?(?:picture|image|drawing|photo) (?:a (?:bit|little) )?(?:brighter|lighter)|brighten (?:up )?(?:the |this )?(?:picture|image|drawing|photo)|[ée]claircis (?:l'image|le dessin))$", _I)),
    ("darker", re.compile(r"^(?:make (?:the |this )?(?:whole )?(?:picture|image|drawing|photo) (?:a (?:bit|little) )?darker|darken (?:the |this )?(?:picture|image|drawing|photo)|assombris (?:l'image|le dessin))$", _I)),
    ("soft", re.compile(r"^(?:blur|soften|floute) (?:the |this |l'|le )?(?:whole )?(?:picture|image|drawing|photo|dessin)$|^make (?:the |this )?(?:whole )?(?:picture|image|drawing|photo) (?:blurry|soft|blurred)$", _I)),
)
_FLIP = re.compile(r"^(?:flip|mirror|turn around|retourne) (?P<who>[\w' ]{2,30}?)(?: (?:over|around))?(?: (?P<way>horizontally|vertically|left to right|sideways|upside down|horizontalement|verticalement))?$", _I)
_RIM = re.compile(rf"^(?:give|add|put|draw|make|change|turn|donne|mets|ajoute)(?: (?:to )?(?P<who>it|(?:the|my) [\w ]{{2,30}}?))? (?:(?:the|its|his) (?:outline|border|edges?|contour)(?: of (?P<who3>[\w' ]{{2,30}}?))? (?P<c2>{COLOUR})|(?:an? |une? )(?P<t>thick |thin )?(?P<c>{COLOUR}) (?:outline|border|edge|contour))(?: (?:to|around|on) (?P<who2>[\w' ]{{2,30}}))?$", _I)
_FRAME = re.compile(rf"^(?:{_DRAW} )?(?:an? |the |une? )?(?:(?P<t>thick|thin|big) )?(?:(?P<c>{COLOUR}) )?(?:border|frame|cadre|bordure)(?: (?P<c2>{COLOUR}))?(?: (?:around|round|along|on|autour (?:de|du)) (?:the |my |this |la |le |l'|it)?(?:whole |edges? of the )?(?:picture|page|image|drawing|canvas|edges?|dessin|everything)?)?$", _I)
_GRID = re.compile(rf"^{_DRAW} (?:an? |une? )?(?:grid|table|grille)(?: (?:of|with|de))?(?: (?P<a>{_NUMBER}) (?:by|x|times|par|sur) (?P<b>{_NUMBER}))?$|^{_DRAW} (?:an? |une? )?(?P<a2>{_NUMBER}) (?:by|x|par) (?P<b2>{_NUMBER}) (?:grid|table|grille)$|^{_DRAW} (?:an? )?(?P<t>tic[- ]?tac[- ]?toe)(?: (?:board|grid|game|field))?$|^{_DRAW} (?:an? )?(?P<c>chess ?board|checker ?board|chess board)$", _I)
_BUBBLE = re.compile(rf"^{_DRAW} (?:an? |une? )?(?:speech |thought |talk |text )?(?:bubble|bulle)(?: (?:that says|saying|with(?: the)?(?: words?| text)?|which says|qui dit|avec))? [\"“']?(?P<t>[^\"”]{{1,80}}?)[\"”']?$", _I)
_GROUNDS = {"grass": "green", "field": "green", "green field": "green", "meadow": "green", "lawn": "green", "hill": "green", "sea": "blue", "ocean": "blue", "water": "light blue", "lake": "light blue", "beach": "sand", "sand": "sand", "snow": "snow", "road": "grey", "street": "grey", "l'herbe": "green", "herbe": "green", "la mer": "blue", "mer": "blue", "plage": "sand", "la plage": "sand", "la neige": "snow", "la route": "grey"}
_GROUND_INK = {"green": "#7CC36B", "blue": "#3C8DD9", "light blue": "#7EC8F2", "sand": "#F0DDA3", "snow": "#EEF3F8", "grey": "#8A8F96"}
_ON_GROUND = re.compile(rf"^(?P<what>.+?) (?:on|in|at|sur|dans|[àa]) (?:an? |the |some |une? |le |la )?(?P<g>{'|'.join(sorted(map(re.escape, _GROUNDS), key=len, reverse=True))})$", _I)
_ON_BACK = re.compile(rf"^(?P<what>.+?) (?:on|with|against|in front of|sur|avec) (?:an? |une? )?(?:(?P<c>{COLOUR}) (?:background|sky)|(?:fond|ciel) (?P<c2>{COLOUR}))$", _I)
_ANY = re.compile(rf"^(?:{_DRAW} (?:something|anything|whatever|quelque chose|n'importe quoi|ce que tu veux)\b(?: (?:funny|nice|cool|cute|pretty|beautiful|else|new|random|you (?:want|like)|for me|de (?:dr[ôo]le|joli|beau)|d'autre|fun|good|simple|easy))+|surprise me|surprends[- ]moi)$", _I)
_LIST = re.compile(r"^(?:what (?:can|could|do) you (?:draw|paint|know how to draw)|what (?:drawings|pictures) (?:can|do) you (?:make|know|draw)|(?:list|show me) (?:what|everything|all (?:the things )?)(?: that)? you can draw|(?:que|qu'est[- ]ce que tu) (?:sais[- ]tu|peux[- ]tu|sais|peux) dessiner)$", _I)
_PARTS_OF = r"(?:roof|door|doors|windows?|chimney|wheels?|eyes?|hat|tail|wings?|ears?|legs?|leaves|nose|mouth|hair|arms?|toit|portes?|fen[êe]tres?|roues?|yeux|chapeau|queue|ailes?|oreilles?)"


def _whole_picture(said: str) -> list[Wish] | None:
    """What is about all of it, or takes more than one thing."""
    for name, pattern in _PICTURE_OPS:
        if pattern.match(said):
            return [Wish("picture", name)]
    if _LIST.match(said):
        return [Wish("list")]
    if _ANY.match(said):
        return [Wish("any")]
    if (m := _RIM.match(said)) and not re.search(r"\b(?:picture|page|image|drawing|canvas)$", said, _I):
        who = next((g for g in (m["who"], m["who2"], m["who3"]) if g), "")
        return [Wish("change", "" if not who or re.fullmatch(_IT, who, _I) else _bare(who), more={"rim": colour(m["c"] or m["c2"])}, thick=None if not m["t"] else 2.0 if "thick" in m["t"].casefold() else 0.6)]
    if m := _FRAME.match(said):
        return [Wish("add", "frame", ink=colour(m["c"] or m["c2"]) if m["c"] or m["c2"] else None, thick={"thick": 24.0, "big": 24.0, "thin": 3.0}.get((m["t"] or "").casefold(), 10.0))]
    if m := _GRID.match(said):
        a, b = (_number(m["a"] or m["a2"]), _number(m["b"] or m["b2"])) if m["a"] or m["a2"] else (8, 8) if m["c"] else (3, 3)
        return [Wish("add", "grid", more={"cells": (int(a), int(b)), "kind": "chess" if m["c"] else "open" if m["t"] else ""})] if 1 <= a <= 40 and 1 <= b <= 40 else None
    if m := _BUBBLE.match(said):
        return [Wish("add", "speech bubble"), Wish("text", text=m["t"].strip(), side="in", beside="speech bubble", size=0.8)]
    if (m := _FLIP.match(said)) and (re.fullmatch(_IT, m["who"], _I) or _a_thing(m["who"])):
        return [Wish("change", "" if re.fullmatch(_IT, m["who"], _I) else _bare(m["who"]), more={"flip": "y" if re.search(r"vertic|upside", m["way"] or "", _I) else "x"})]
    return None


def match(text: str, new: bool = False) -> list[Wish] | None:
    """What is asked for in Paint, or None when it is something else. `new`:
    a thing that is in no list counts too ("draw a unicorn"): he says that he can't."""
    said = _plain(text)
    if not said or len(said.split()) > 60:
        return None
    if _CLEAR.match(said):
        return [Wish("clear")]  # before "a new picture" becomes one to draw
    if not re.search(r"[\"“«]", said) and not _WORDS.match(said):
        for pattern, by in _WORDING:
            said = pattern.sub(by, said)
        said = " ".join(said.split())
    if (whole := _whole_picture(said)) is not None:
        return whole
    if m := re.match(rf"^(?P<v>make|turn|paint|colou?r|peins|mets|rends) (?P<a>.+? (?:{COLOUR}|bigger|smaller)) (?:and|et) (?P<b>.+? (?:{COLOUR}|bigger|smaller))$", said, _I):
        two = [_change(f"{m['v']} {m[k]}") for k in "ab"]
        if all(two):
            if re.fullmatch(_PARTS_OF, two[1].thing, _I):  # "the house blue and the roof brown"
                two[0].more["part"] = f"{re.search(rf'{COLOUR}|bigger|smaller', m['b'], _I)[0]} {two[1].thing}"
                return two[:1]
            return two
    if (m := re.match(rf"^{_DRAW}\b[\s,]+(?P<what>.+)$", said, _I)) and not _WORDS.match(said):
        for pattern in (_ON_BACK, _ON_GROUND):
            if (n := pattern.match(m["what"])) and (things := _things(n["what"], False)):
                if pattern is _ON_BACK:
                    return [Wish("back", ink=colour(n["c"] or n["c2"])), *things]
                return [Wish("add", "ground", ink=_GROUND_INK[_GROUNDS[n["g"].casefold()]]), *things]
    if (one := _change(said)) is not None:
        return [one]
    said = re.sub(rf"^(?P<d>{_DRAW}\b[\s,]+)(?:an? |the |une? |le )?(?:picture|drawing|image|sketch|dessin) (?:of|de|d') ?(?:my |mon |ma )?", lambda m: m["d"], said, flags=_I)
    if _WORDS.match(said) and (m := _WRITE.match(said)):
        return [_words(m["t"])]
    m = re.match(rf"^{_DRAW}\b[\s,]+(?P<what>.+)$", said, _I)
    sure = bool(m) or bool(re.match(r"(?:an?|une?|another|\d+|two|three|four|five|deux|trois|quatre|cinq) ", said, _I))
    if not sure:
        return None
    return _things(m["what"] if m else said, new and bool(m))


def _things(what: str, new: bool = False) -> list[Wish] | None:
    if (one := _thing(what, new)) is not None:
        return [one]
    out: list[Wish] = []
    for piece in re.split(r",? (?:and then|then|and also|and|with|plus|et puis|puis|et|avec) |, |\. ", what):
        piece = re.sub(rf"^(?:{_DRAW})\b[\s,]+", "", piece.strip(" ,."), flags=_I)
        if not piece:
            continue
        if out and out[-1].do == "add" and re.fullmatch(rf"(?:(?:an?|the|some|two|three|four|big|small|its|des|une?|le|la) )*(?:{COLOUR} )?{_PARTS_OF}(?: {COLOUR})?", piece, _I):
            out[-1].more["part"] = re.sub(r"^(?:an?|the|some|its|des|une?|le|la) ", "", piece, flags=_I)  # it has one; he says that he can't change it alone
            continue
        if _WORDS.match(piece) and (m := _WRITE.match(piece)):
            out.append(_words(m["t"]))
        elif (one := _thing(piece)) is not None or new and (one := _thing(piece, True)) is not None or (one := _change(piece)) is not None:
            out.append(one)
        else:
            return None
    return out if 0 < len(out) <= 12 else None


def _words(t: str) -> Wish:
    wish = Wish("text")
    quoted = re.search(r"[\"“«](.+?)[\"”»]", t)
    rest = t[: quoted.start()] + t[quoted.end() :] if quoted else t
    late = re.search(rf"[\s,]+(?:in|en) (?P<c>{COLOUR})$", rest, _I)
    if late and _spot(" " + rest[: late.start()])[0] is not None:  # "happy birthday at the top in red"
        wish.ink, rest = colour(late["c"]), rest[: late.start()]
    if quoted is None or rest.strip():
        wish.spot, rest = _spot(" " + rest)
        if wish.spot is None and (m := _NEXT.search(rest)) and m["how"].casefold() not in ("in", "on", "by", "into", "within", "over", "around", "near", "dans", "sur") and (known(_bare(m["who"])) or re.fullmatch(_IT, m["who"], _I)):
            wish.side, wish.beside, rest = _side(m["how"]), _bare(m["who"]), rest[: m.start()]
    if m := re.search(rf"[\s,]+(?:in|en) (?:(?P<s>big|large|small|huge|grand|grandes|petites?) )?(?:letters?|lettres?)?(?: ?(?P<c>{COLOUR}))?(?: (?:letters?|text|lettres?))?$", rest, _I):
        if m["s"] or m["c"]:
            wish.size, wish.ink, rest = (0.6 if re.match(r"small|petit", m["s"] or "", _I) else 1.8 if m["s"] else None), colour(m["c"]) if m["c"] else wish.ink, rest[: m.start()]
    wish.text = (quoted[1] if quoted else rest).strip(" ,\"“”")
    return wish


def _change(said: str) -> Wish | None:
    who = lambda m: "" if not (w := (m.groupdict().get("who") or m.groupdict().get("who2") or "")) or re.fullmatch(rf"{_IT}|(?:the |its |my )?(?:out)?lines?|(?:the |its )?(?:edges?|borders?|contours?)", w, _I) else _bare(w)  # noqa: E731
    if _CLEAR.match(said):
        return Wish("clear")
    if m := _BACK.match(said):
        return Wish("back", ink=colour(m["c"] or m["c2"]))
    if m := _FILL.match(said):
        return Wish("change", who(m), ink=colour(m["c"]) if m["c"] else None, filled=True)
    if (m := _RECOLOUR.match(said)) and not re.search(r"\b(?:background|text box|window|theme)\b", said, _I):
        return Wish("change", who(m), ink=colour(m["c"]), filled=True)
    if m := _GROW.match(said):
        g = m.groupdict()
        if g["v"]:
            return Wish("change", "" if re.fullmatch(_IT, g["who2"], _I) else _bare(g["who2"]), size=1.4 if re.match(r"enl|agr", g["v"], _I) else 0.7)
        if g["n"] or g["n2"]:
            g["n"], g["w"] = g["n"] or g["n2"], g["w"] or g["w2"]
            n = {"twice": 2, "double": 2, "two times": 2, "deux fois": 2, "three times": 3, "trois fois": 3, "half": 0.5}.get(g["n"].casefold()) or _number(g["n"].split()[0])
            by = 1 / n if re.search(r"small|petit", g["w"] or "", _I) and n > 1 else n
        else:
            b = (g["b"] or g["b2"]).casefold()
            if re.search(r"thick|thin|épais|epais|fin", b):
                return Wish("change", who(m), thick=2.0 if re.search(r"thick|pais", b) else 0.5)
            by = 2.0 if re.search(r"much|lot|way|beaucoup", g["p"] or "", _I) else 1.2 if re.search(r"bit|little|peu", g["p"] or "", _I) else 1.4
            by = 1 / by if re.search(r"small|tini|petit", b) else by
            if re.search(r"wider|large$", b):
                return Wish("change", who(m), wide=by)
            if re.search(r"taller|haut", b):
                return Wish("change", who(m), high=by)
        return Wish("change", who(m), size=by) if 0.05 < by < 20 else None
    if m := _MOVE.match(said):
        x, y = _WAYS[m["way"].casefold()]
        n = _number(m["n"] or m["m"] or m["k"]) if (m["n"] or m["m"] or m["k"]) else 60 if re.search(r"bit|little|peu", m["p"] or m["q"] or "", _I) else 400 if (m["p"] or m["q"]) else 180
        return Wish("change", who(m), move=(x * n, y * n))
    if (m := _PUT.match(said)) and not re.match(rf"{_AN}\b", m["who"], _I):  # "put a star there": a new one
        spot, rest = _spot(" x" + m["where"])
        if spot is not None and rest.strip(" ,") == "x":
            return Wish("change", who(m), spot=spot)
        if (n := _NEXT.search("x" + m["where"])) and n.start() == 1 and _a_thing(n["who"]):
            return Wish("change", who(m), side=_side(n["how"]), beside=_bare(n["who"]))
        return None
    if (m := _TURN.match(said)) and (m["n"] or m["way"] or m["who"]):
        way = (m["way"] or "").casefold()
        by = 180 if "upside" in way else _number(m["n"]) if m["n"] else 45
        return Wish("change", who(m), turn=-by if way in ("left", "gauche") or way.startswith("counter") else by)
    if (m := re.match(rf"^(?:(?:copy|duplicate|copie|duplique) (?P<who>{_IT}|(?:the |my )?[\w ]{{2,30}}?)|(?:draw |make |add |put )?another(?: one)?) (?:(?:to|on|at|[àa]) )?(?:the |la )?(?P<way>left|right|top|bottom|gauche|droite)(?: of it| side)?$|^(?:draw |make |add |put )?another(?: one)? (?P<way2>next to|above|below|under|beside) (?:it|that)$", said, _I)):
        way = (m["way"] or m["way2"]).casefold()
        return Wish("copy", who(m), side={"left": "left", "gauche": "left", "top": "top", "above": "top", "bottom": "under", "below": "under", "under": "under"}.get(way, "right"), beside="it")
    if m := _COPY.match(said):
        n = m["n"]
        return Wish("copy", who(m), many=1 if not n or re.match(r"another|one|encore", n, _I) else int(_number(n.split()[0])))
    if m := _ERASE.match(said):
        return Wish("erase", who(m))
    return None


# ------------------------------------------------------------------ the picture

USUAL, PICTURE = 0.36, 0.46  # of what can be seen
HIGH_UP = {"sun": (1.0, 0.0), "moon": (1.0, 0.0), "cloud": (0.2, 0.02), "bird": (0.35, 0.06), "star": (0.6, 0.02), "rainbow": (0.5, 0.05), "butterfly": (0.75, 0.2), "balloon": (0.8, 0.1), "rocket": (0.8, 0.05)}


def same_name(a: str, b: str) -> bool:
    lib = library()
    return a == b or a in lib and b in lib and lib[a][1] is lib[b][1]


@dataclass
class Page:
    """One picture in Paint, as he left it: what was under his things, the
    things, and all of it together."""

    under: Image.Image
    things: list[Thing] = field(default_factory=list)
    now: Image.Image | None = None
    before: list = field(default_factory=list)  # (the picture, its things, what was under them)
    last: list[Thing] = field(default_factory=list)  # "it"

    def shown(self) -> Image.Image:
        out = self.under
        for t in self.things:
            out = paint(out, t)
        return out if self.things else self.under.copy()


def same(a: Image.Image | None, b: Image.Image | None) -> bool:
    return a is not None and b is not None and a.size == b.size and ImageChops.difference(a, b).getbbox() is None


def met(page: Page | None, picture: Image.Image) -> Page:
    """The page as it is now: the user may have drawn on it, or taken
    something back."""
    if page is None or page.now is None or page.now.size != picture.size:
        return Page(picture, now=picture)
    if same(page.now, picture):
        return page
    for i in range(len(page.before) - 1, -1, -1):
        now, things, under = page.before[i]
        if same(now, picture):  # Ctrl+Z
            return Page(under, [replace(t) for t in things], now, page.before[:i], [t for t in things[-1:]])
    gone = ImageChops.difference(page.now, picture).convert("L").point(lambda v: 255 if v else 0)
    if gone.histogram()[255] > 0.5 * picture.width * picture.height:
        return Page(picture, now=picture)  # another picture
    under = page.under.copy()
    under.paste(picture, (0, 0), gone)
    return Page(under, page.things, picture, page.before, page.last)


def _find(page: Page, name: str) -> list[Thing]:
    if not name:
        return page.last or page.things[-1:]
    many = name.casefold().endswith("s") and name.casefold() not in library()
    want = known(name) or name.casefold()
    found = [t for t in page.things if same_name(t.name, want) or t.text and t.text.casefold() == name.casefold() or t.text and re.fullmatch(r"(?:text|words?|texte|mots?)", name, _I)]
    if not found and (m := re.match(rf"(?P<c>{COLOUR}) (?P<n>.+)$|(?P<n2>.+) (?P<c2>{COLOUR})$", name, _I)):
        ink = colour(m["c"] or m["c2"])
        found = [t for t in _find(page, (m["n"] or m["n2"]) + "s") if t.ink == ink]
    return found if many else found[-1:]


def _wide_of(wish: Wish) -> float:
    if wish.thing in library() and not _plain_shape(wish.thing):
        return library()[wish.thing][0]
    return next((w for name, _, w, _ in _SHAPES.values() if name == wish.thing), 1.0)


def _plain_shape(name: str) -> bool:
    return any(name == n for n, *_ in _SHAPES.values())


def _made(wish: Wish, view: tuple[int, int, int, int]) -> Thing:
    """The thing with its size, not yet in its place."""
    vw, vh = view[2], view[3]
    if wish.thing in ("line", "arrow"):
        return _drawn_line(wish, view)
    shape = _plain_shape(wish.thing)
    ratio = _wide_of(wish)
    high = min(vw, vh) * (USUAL if shape else PICTURE) * (wish.size or 1.0)
    if wish.wide:
        w, h = wish.wide, wish.high or wish.wide / ratio
    else:
        h = min(high, vh * 0.94)
        w = h * ratio
        if w > vw * 0.94:
            w, h = vw * 0.94, vw * 0.94 / ratio
    if shape:
        name, kind, _, corners = next(v for v in _SHAPES.values() if v[0] == wish.thing)
        parts = [Part(kind, list(corners) or [0, 0, 100, 100])]
        fill = wish.filled if wish.filled is not None else False
        return Thing(name, parts, w=w, h=h, shape=True, ink=wish.ink, filled=fill or wish.more.get("edge") is not None and wish.ink is not None, rim=wish.more.get("edge"), wide=5.0 if wish.more.get("edge") else None)
    return Thing(wish.thing, library()[wish.thing][1], w=w, h=h, ink=wish.ink, rim=wish.more.get("edge"))


def _drawn_line(wish: Wish, view) -> Thing:
    x, y, vw, vh = view
    m = 0.05 * min(vw, vh)
    if wish.ends:
        (ax, ay), (bx, by) = ((x + m + a * (vw - 2 * m), y + m + b * (vh - 2 * m)) for a, b in wish.ends)
    else:
        long = min(vw * 0.94, vw * 0.45 * (wish.size or 1.0) if not wish.wide else wish.wide)
        way = {"left": (-1, 0), "up": (0, -1), "down": (0, 1), "vertical": (0, 1), "diagonal": (0.8, 0.6)}.get(wish.line, (1, 0))
        if way[1] and not way[0]:
            long = min(long, vh * 0.8)
        cx, cy = x + vw / 2, y + vh / 2
        ax, ay, bx, by = cx - way[0] * long / 2, cy - way[1] * long / 2, cx + way[0] * long / 2, cy + way[1] * long / 2
    long, turn = math.dist((ax, ay), (bx, by)), math.degrees(math.atan2(by - ay, bx - ax))
    parts, high = [Part("line", [0, 50, 100, 50])], 0.0
    if wish.line == "wavy":
        high, parts = long * 0.09, [Part("curve", [v for i in range(17) for v in (i * 6.25, 50 + (0, 50, 0, -50)[i % 4])])]
    elif wish.line == "zigzag":
        high, parts = long * 0.09, [Part("line", [v for i in range(13) for v in (i * 100 / 12, 0 if i % 2 else 100)])]
    if wish.thing == "arrow":
        head = min(0.25 * long, 46.0)
        high = head
        parts = [Part("line", [0, 50, 100, 50]), Part("line", [100 - 85 * head / long, 0, 100, 50, 100 - 85 * head / long, 100])]
    return Thing(wish.thing, parts, (ax + bx) / 2 - long / 2, (ay + by) / 2 - high / 2, long, high, turn, shape=True, ink=wish.ink, wide=wish.thick or 4.0)


def _place(t: Thing, wish: Wish, page: Page, view, scene: bool = False) -> None:
    """Where it goes: where they said, next to what they said, or where there
    is room."""
    x, y, vw, vh = view
    m = 0.03 * min(vw, vh)
    if wish.beside:
        name = "" if re.fullmatch(_IT, wish.beside, _I) else wish.beside
        others = [o for o in (_find(page, name) if name or not page.things else page.things[-1:]) if o is not t]
        if not others:
            raise InstantError(f"I drew no “{wish.beside}” here, so I don't know where that is.")
        o = others[-1]
        if wish.side == "around":
            more = 1.45 if t.name in ("circle", "oval", "heart", "star") else 1.2
            t.w, t.h = (max(o.w, o.h) * more,) * 2 if t.name in ("circle", "square", "heart", "star") else (o.w * more, o.h * more)
            t.x, t.y = o.x + (o.w - t.w) / 2, o.y + (o.h - t.h) / 2
        elif wish.side == "in":
            if t.w > o.w * 0.6 or t.h > o.h * 0.6:
                by = min(o.w * 0.5 / max(t.w, 1), o.h * 0.5 / max(t.h, 1))
                t.w, t.h = t.w * by, t.h * by
            t.x, t.y = o.x + (o.w - t.w) / 2, o.y + (o.h - t.h) / 2
            if o.name == "speech bubble":
                t.y -= o.h * 0.13
            if o.name == "triangle":
                t.y += o.h * 0.14
        else:
            gap = m
            room = {"left": o.x - x, "right": x + vw - o.x - o.w, "top": o.y - y, "under": y + vh - o.y - o.h}
            side = wish.side
            if side == "right" and not re.search(r"right|droite", wish.beside, _I) and room["right"] < t.w + gap and room["left"] > room["right"]:
                side = "left"  # "next to it": where there is room
            along = room[side] - 2 * gap
            size = t.w if side in ("left", "right") else t.h
            if size > along > 40:
                t.w, t.h = t.w * along / size, t.h * along / size
            t.x = o.x - gap - t.w if side == "left" else o.x + o.w + gap if side == "right" else o.x + (o.w - t.w) / 2
            t.y = o.y - gap - t.h if side == "top" else o.y + o.h + gap if side == "under" else o.y + o.h - t.h
        return
    if wish.spot is not None:
        t.x, t.y = x + m + wish.spot[0] * (vw - t.w - 2 * m), y + m + wish.spot[1] * (vh - t.h - 2 * m)
        return
    if scene and any(o.name == "ground" for o in page.things) and t.name not in HIGH_UP:
        t.x, t.y = x + (vw - t.w) / 2, y + vh * 0.94 - t.h  # it stands on it
        return
    spots = [(0.5, 0.5), (0.12, 0.5), (0.88, 0.5), (0.5, 0.05), (0.5, 0.95), (0.05, 0.05), (0.95, 0.05), (0.05, 0.95), (0.95, 0.95), (0.3, 0.5), (0.7, 0.5)]
    if scene and t.name in HIGH_UP:
        spots.insert(0, HIGH_UP[t.name])
    best = None
    for i, (a, b) in enumerate(spots):
        px, py = x + m + a * (vw - t.w - 2 * m), y + m + b * (vh - t.h - 2 * m)
        over = sum(max(0, min(px + t.w, o.x + o.w) - max(px, o.x)) * max(0, min(py + t.h, o.y + o.h) - max(py, o.y)) for o in page.things if o is not t and o.name not in ("ground", "frame"))
        if best is None or over < best[0] - 1:
            best = (over, px, py)
        if over == 0:
            break
    _, t.x, t.y = best


def _row(t: Thing, n: int, view, wish: Wish) -> list[Thing]:
    """Several of them, side by side."""
    x, y, vw, vh = view
    per = n if n <= 6 else -(-n // 2) if n <= 16 else -(-n // 3)
    rows = -(-n // per)
    by = min(1.0, vw * 0.9 / (per * t.w * 1.15), vh * 0.8 / (rows * t.h * 1.15))
    w, h = t.w * by, t.h * by
    out = []
    wide, high = per * w * 1.15, rows * h * 1.15
    at = wish.spot or (0.5, 0.5)
    left, top = x + at[0] * (vw - wide), y + at[1] * (vh - high)
    for i in range(n):
        r, c = divmod(i, per)
        here = per if r < rows - 1 else n - per * (rows - 1)
        out.append(replace(t, x=left + (per - here) * w * 1.15 / 2 + c * w * 1.15 + w * 0.075, y=top + r * h * 1.15 + h * 0.075, w=w, h=h))
    return out


def do(page: Page, wishes: list[Wish], view) -> str:
    """The wishes on the page; what he says about it."""
    said, new = [], [w for w in wishes if w.do == "add"]
    scene = len(new) > 1
    alone = [w for w in new if w.spot is None and not w.beside and w.thing not in HIGH_UP and w.thing not in ("line", "arrow", "ground", "frame", "grid")]
    drawn = 0
    for w in wishes:
        if w.do == "clear":
            page.things, page.last, page.under = [], [], Image.new("RGB", page.under.size, "white")
            said.append("The page is empty.")
        elif w.do == "back":
            page.under = _background(page.under, w.ink)
            said.append("The background is done.")
        elif w.do == "picture":
            page.under, page.things, page.last = _all_of_it(page.shown(), w.thing), [], []
            said.append(_DONE_TO[w.thing])
        elif w.do == "add" and w.thing in ("frame", "ground", "grid"):
            t = _special(w, view, page)
            if w.thing == "ground":
                page.things.insert(0, t)
            else:
                page.things.append(t)
                page.last = [t]
            drawn += w.thing != "ground"
            said.append({"frame": "A frame around it.", "ground": "", "grid": f"A grid, {w.more.get('cells', (3, 3))[0]} by {w.more.get('cells', (3, 3))[1]}." if w.more.get("kind") != "chess" else "A chessboard."}[w.thing])
        elif w.do == "text":
            high = 48 * (w.size or 1.0)
            wide, tall = text_size(w.text, high)
            t = Thing("text", [], w=wide, h=tall, text=w.text, ink=w.ink)
            _place(t, w, page, view)
            page.things.append(t)
            page.last = [t]
            said.append(f"I wrote “{w.text[:40]}”.")
        elif w.do == "add":
            t = _made(w, view)
            if scene and w.thing in HIGH_UP and w.size is None and not w.wide:
                t.w, t.h = t.w * 0.6, t.h * 0.6
            if scene and w in alone and len(alone) > 1:  # side by side on the ground
                i, n = alone.index(w), len(alone)
                room = view[2] * 0.92 / n
                if t.w > room * 0.92:
                    t.w, t.h = room * 0.92, t.h * room * 0.92 / t.w
                t.x, t.y = view[0] + view[2] * 0.04 + room * (i + 0.5) - t.w / 2, view[1] + view[3] * 0.92 - t.h
                things = [t]
            elif w.many > 1:
                things = _row(t, w.many, view, w)
            else:
                if t.name not in ("line", "arrow") or w.spot is not None or w.beside:
                    _place(t, w, page, view, scene)
                things = [t]
            if scene and w.thing in HIGH_UP and not w.beside:
                page.things = [*page.things[: len(page.things) - drawn], *things, *page.things[len(page.things) - drawn :]]  # the sky is behind
            else:
                page.things += things
            drawn += len(things)
            page.last = things
            said.append(_told(w) + _not_alone(w))
        else:
            said.append(_changed(page, w, view) + _not_alone(w))
    return " ".join(filter(None, dict.fromkeys(said)))


def _not_alone(w: Wish) -> str:
    """"A house with a red roof": the roof cannot be coloured alone, and he says so."""
    part = str(w.more.get("part") or "")
    if not re.search(rf"\b(?:{COLOUR}|bigger|smaller)\b", part, _I):
        return ""
    return f" I can't change its {re.sub(rf'^(?:{COLOUR}|bigger|smaller|big|small) | {COLOUR}$', '', part, flags=_I)} on its own."


_DONE_TO = {"mirror": "Left and right are changed over.", "upside": "It stands on its head.", "grey": "Black and white now.", "negative": "The colours are inverted.", "lighter": "Brighter.", "darker": "Darker.", "soft": "Softer now."}


def _all_of_it(im: Image.Image, how: str) -> Image.Image:
    from PIL import ImageEnhance, ImageFilter, ImageOps

    im = im.convert("RGB")
    if how in ("mirror", "upside"):
        return ImageOps.mirror(im) if how == "mirror" else ImageOps.flip(im)
    if how == "grey":
        return ImageOps.grayscale(im).convert("RGB")
    if how == "negative":
        return ImageOps.invert(im)
    if how == "soft":
        return im.filter(ImageFilter.GaussianBlur(3))
    return ImageEnhance.Brightness(im).enhance(1.25 if how == "lighter" else 0.78)


def _special(w: Wish, view, page: Page) -> Thing:
    """A frame along the edges, the ground under a scene, a grid."""
    x, y, vw, vh = view
    if w.thing == "frame":
        d = (w.thick or 10.0) / 2 + 2
        return Thing("frame", [Part("box", [0, 0, 100, 100])], x + d, y + d, vw - 2 * d, vh - 2 * d, shape=True, ink=w.ink, wide=w.thick)
    if w.thing == "ground":
        return Thing("ground", [Part("box", [0, 0, 100, 100], w.ink, None)], x, y + vh * 0.72, vw, vh * 0.28)
    (across, down), kind = w.more["cells"], w.more.get("kind")
    cell = min(vw * 0.8 / across, vh * 0.8 / down)
    parts = []
    if kind == "chess":
        parts = [Part("box", [100 * i / across, 100 * j / down, 100 / across, 100 / down], "#F2E3C6" if (i + j) % 2 == 0 else "#7A4B25", None) for j in range(down) for i in range(across)]
        parts.append(Part("box", [0, 0, 100, 100]))
    else:
        first = 1 if kind == "open" else 0
        parts = [Part("line", [100 * i / across, 0, 100 * i / across, 100]) for i in range(first, across + 1 - first)] + [Part("line", [0, 100 * j / down, 100, 100 * j / down]) for j in range(first, down + 1 - first)]
    t = Thing("grid", parts, w=cell * across, h=cell * down, wide=4.0)
    _place(t, w, page, view)
    return t


_INKS = {v: k for k, v in reversed(COLOURS.items())}


def _told(w: Wish) -> str:
    ink = f"{_INKS[w.ink]} " if w.ink else ""
    name = next((f for f in first_names() if w.thing in library() and library()[f][1] is library()[w.thing][1]), w.thing)
    if w.many > 1:
        return f"{w.many} {ink}{name if name.endswith('s') else name + 's'}."
    first = (ink + name)[0]
    return f"{'An' if first in 'aeiou' else 'A'} {ink}{name}."


def _background(under: Image.Image, ink: str) -> Image.Image:
    """The paper gets a colour; what is drawn on it stays."""
    corner = under.getpixel((under.width - 1, under.height - 1))
    away = ImageChops.difference(under, Image.new("RGB", under.size, corner)).convert("L").point(lambda v: 0 if v > 6 else 255)
    out = under.copy()
    out.paste(Image.new("RGB", under.size, ink), (0, 0), away)
    return out


def _changed(page: Page, w: Wish, view) -> str:
    found = _find(page, w.thing)
    if not found:
        raise InstantError(f"I drew no “{w.thing}” here." if w.thing else "I have not drawn anything here yet.")
    names = f"The {found[0].name}" + ("s" if len(found) > 1 else "") if w.thing else "It"
    if w.do == "erase":
        page.things = [t for t in page.things if not any(t is f for f in found)]
        page.last = page.things[-1:]
        return f"{names} {'are' if len(found) > 1 else 'is'} gone."
    if w.do == "copy":
        made = []
        for _ in range(min(w.many, 20)):
            t = replace(found[-1])
            _place(t, Wish("add", side=w.side, beside=found[-1].name) if w.side else Wish("add"), page, view)
            page.things.append(t)
            made.append(t)
        page.last = made
        return "One more." if len(made) == 1 else f"{len(made)} more."
    for t in found:
        if w.ink:
            t.ink = w.ink
        if w.more.get("rim"):
            t.rim = w.more["rim"]
            if t.shape and not t.filled:
                t.ink = t.rim  # its line is all there is of it
            if t.shape and not t.wide and not w.thick:
                t.wide = 6.0
        if way := w.more.get("flip"):
            if t.text:
                raise InstantError("I can't mirror words on their own. Say “flip the picture” for all of it.")
            t.flip = "".join(c for c in "xy" if (c in t.flip) != (c == way))
        if w.filled is not None and t.shape and t.parts[0].kind in CLOSED:
            t.filled = w.filled
        for by, both in ((w.size, "wh"), (w.wide, "w"), (w.high, "h")):
            if by:
                cx, cy = t.x + t.w / 2, t.y + t.h / 2
                nw, nh = t.w * (by if "w" in both else 1), t.h * (by if "h" in both else 1)
                if t.text:
                    nw, nh = text_size(t.text, 48 * nh / max(text_size(t.text, 48)[1], 1))
                t.x, t.y, t.w, t.h = cx - nw / 2, cy - nh / 2, nw, nh
        if w.thick:
            t.wide = min(80.0, (t.wide or 3.0) * w.thick)
        if w.move:
            t.x, t.y = t.x + w.move[0], t.y + w.move[1]
        if w.turn:
            t.turn = (t.turn + w.turn) % 360
        if w.spot is not None or w.beside:
            _place(t, w, page, view)
        elif not w.move and not t.turn and t.name not in ("line", "arrow"):  # bigger, but not over the edge
            for at, size, first, room in (("x", t.w, view[0], view[2]), ("y", t.h, view[1], view[3])):
                if size <= room:
                    setattr(t, at, min(max(getattr(t, at), first), first + room - size))
    page.last = found
    # The changed one lies on top of what it now covers, as if drawn last.
    if w.move or w.spot is not None or w.beside:
        page.things = [t for t in page.things if not any(t is f for f in found)] + found
    return "Done."


# ----------------------------------------------------------- Paint and the clipboard


class Clipboard:
    """What is on it, a picture off it, a picture on it. Windows only."""

    MOST = 80_000_000

    def __init__(self):
        import ctypes
        from ctypes import wintypes as w

        self.c = ctypes
        self.u, self.k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        for f, back, args in (
            (self.u.OpenClipboard, w.BOOL, [w.HWND]), (self.u.CloseClipboard, w.BOOL, []), (self.u.EmptyClipboard, w.BOOL, []), (self.u.GetClipboardData, w.HANDLE, [w.UINT]), (self.u.SetClipboardData, w.HANDLE, [w.UINT, w.HANDLE]),
            (self.u.EnumClipboardFormats, w.UINT, [w.UINT]), (self.u.RegisterClipboardFormatW, w.UINT, [w.LPCWSTR]), (self.u.GetClipboardSequenceNumber, w.DWORD, []),
            (self.k.GlobalAlloc, w.HGLOBAL, [w.UINT, ctypes.c_size_t]), (self.k.GlobalLock, w.LPVOID, [w.HGLOBAL]), (self.k.GlobalUnlock, w.BOOL, [w.HGLOBAL]), (self.k.GlobalSize, ctypes.c_size_t, [w.HGLOBAL]), (self.k.GlobalFree, w.HGLOBAL, [w.HGLOBAL]),
        ):  # fmt: skip
            f.restype, f.argtypes = back, args

    def __enter__(self):
        for _ in range(40):
            if self.u.OpenClipboard(None):
                return self
            time.sleep(0.02)
        raise InstantError("Another program holds the clipboard. Try once more.")

    def __exit__(self, *_):
        self.u.CloseClipboard()

    def number(self) -> int:
        return self.u.GetClipboardSequenceNumber()

    def _read(self, kind: int) -> bytes:
        h = self.u.GetClipboardData(kind)
        n = self.k.GlobalSize(h) if h else 0
        if not n or n > self.MOST or not (at := self.k.GlobalLock(h)):
            return b""
        try:
            return self.c.string_at(at, n)
        finally:
            self.k.GlobalUnlock(h)

    def _write(self, kind: int, data: bytes) -> None:
        h = self.k.GlobalAlloc(0x0002, max(1, len(data)))
        self.c.memmove(self.k.GlobalLock(h), data, len(data))
        self.k.GlobalUnlock(h)
        if not self.u.SetClipboardData(kind, h):
            self.k.GlobalFree(h)

    def all(self) -> list[tuple[int, bytes]]:
        """Everything that is plain memory; the handles of pictures are made
        from it again by Windows."""
        with self:
            out, kind = [], self.u.EnumClipboardFormats(0)
            while kind:
                if kind not in (2, 3, 9, 14) and not 0x0080 <= kind <= 0x008E and not 0x0200 <= kind <= 0x03FF and (data := self._read(kind)):
                    out.append((kind, data))
                kind = self.u.EnumClipboardFormats(kind)
            return out

    def put(self, what: list[tuple[int, bytes]]) -> None:
        with self:
            self.u.EmptyClipboard()
            for kind, data in what:
                self._write(kind, data)
            # Not for the clipboard history, and not for the cloud.
            for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
                self._write(self.u.RegisterClipboardFormatW(name), bytes(4))

    def picture(self) -> Image.Image | None:
        with self:
            return from_dib(self._read(8))

    def put_picture(self, picture: Image.Image) -> None:
        self.put([(8, to_dib(picture))])


def from_dib(data: bytes) -> Image.Image | None:
    """A picture as Windows hands it from one program to the other."""
    if len(data) < 40:
        return None
    size, bits, packed = int.from_bytes(data[:4], "little"), int.from_bytes(data[14:16], "little"), int.from_bytes(data[16:20], "little")
    used = int.from_bytes(data[32:36], "little") or (1 << bits if bits <= 8 else 0)
    offset = 14 + size + (12 if packed == 3 and size == 40 else 0) + 4 * used
    head = b"BM" + (14 + len(data)).to_bytes(4, "little") + bytes(4) + offset.to_bytes(4, "little")
    try:
        with Image.open(BytesIO(head + data)) as im:
            return im.convert("RGB")
    except (OSError, ValueError):
        return None


def to_dib(picture: Image.Image) -> bytes:
    out = BytesIO()
    picture.convert("RGB").save(out, "BMP")
    return out.getvalue()[14:]


def _an(name: str) -> str:
    return f"{'an' if name[0] in 'aeiou' and not name.startswith(('uni', 'eu', 'one')) else 'a'} {name}"


def first_names() -> list[str]:
    """The first name of each small picture."""
    first: list[str] = []
    for n, (_, parts) in library().items():
        if not any(library()[f][1] is parts for f in first):
            first.append(n)
    return first


def can_draw() -> str:
    some = random.sample(first_names(), 14)
    return f"{len(first_names())} small pictures, like {', '.join(_an(n) for n in some[:-1])} or {_an(some[-1])}. Shapes, lines, arrows, words, a frame, a grid. Each with its place, size and colour: “a small red car next to the house”. Then: “make it bigger”, “move it to the left”, “flip it”, “delete the car”."


def cannot(name: str) -> str:
    """What is in no list. The model on this PC was tried for it (2026-12-24):
    of ten things, none could be recognised. So he says it."""
    import difflib

    first: list[str] = []  # the first name of each picture
    for n, (_, parts) in library().items():
        if not any(library()[f][1] is parts for f in first):
            first.append(n)
    near = [next(f for f in first if library()[f][1] is library()[n][1]) for n in difflib.get_close_matches(name, library(), 1, 0.75)]
    turn = sum(map(ord, name)) % max(1, len(first) - 5)
    some = list(dict.fromkeys([*near, *first[turn : turn + 5]]))[:5]
    return f"I can't draw {_an(name)} yet. I can draw {', '.join(_an(n) for n in some[:-1])} or {_an(some[-1])}, and {len(first) - len(some)} other things, or tell me its shapes."


_pages: dict[str, Page] = {}
clipboard = None  # one of these, made when it is first needed


def _here(session) -> dict | None:
    shown = next((w for w in getattr(session, "ax_shown", None) or [] if isinstance(w, dict) and w.get("front")), None)
    if shown is not None or sys.platform != "win32":
        return shown
    import ctypes
    from ctypes import wintypes as w

    u, r = ctypes.WinDLL("user32"), w.RECT()
    u.GetForegroundWindow.restype = w.HWND
    front = u.GetForegroundWindow()
    if not front or not u.GetWindowRect(w.HWND(front), ctypes.byref(r)):
        return None
    return {"id": front, "x": r.left, "y": r.top, "w": r.right - r.left, "h": r.bottom - r.top}


def in_paint(session) -> bool:
    return re.sub(r"\W", "", str(session.front_app() or "")).casefold() in ("mspaint", "paint", "mspaintexe")


def read(session, text: str) -> Intent | None:
    """Paint is in front, and this is for the picture."""
    if getattr(session, "platform", None) != "windows" or not getattr(session, "owner", False) or len(text) > 400:
        return None
    if not in_paint(session) or (wishes := match(text) or match(text, True)) is None:
        return None
    page = _pages.get(_title(session))
    for w in wishes:
        if w.do in ("change", "erase", "copy") and not (page and _find(page, w.thing)) and not (w.thing and known(w.thing)):
            return None  # not one of his things: as before, with Paint's own tools
    return Intent("painting", text=text, keys=())


def _title(session) -> str:
    return str((_here(session) or {}).get("id") or "paint")


def _file_of(window: dict | None) -> str:
    """The file that is open in Paint, "" for a picture that has none yet."""
    name = re.sub(r"\s+[-–] (?:Paint|MSPaint)$", "", str((window or {}).get("title") or "").strip("* "))
    return "" if not name or re.match(r"untitled|sans titre|paint$", name, _I) else name


def view(window: dict | None, size: tuple[int, int]) -> tuple[int, int, int, int]:
    """The part of the picture that can be seen, at 100 %, from its corner."""
    w, h = (window or {}).get("w") or 1400, (window or {}).get("h") or 900
    return (0, 0, max(120, min(size[0], w - 40)), max(120, min(size[1], h - 215)))


async def _keys(b, *keys: str) -> None:
    before = len(b.timings)
    await b.raw([f"press {k}" for k in keys])
    if error := next((str(t.extra["error"]) for t in b.timings[before:] if t.extra.get("error")), ""):
        raise InstantError(f"Paint did not take the keys: {error[:100]}")


async def _take(b) -> Image.Image:
    """The picture out of Paint."""
    for turn in range(2):
        was = clipboard.number()
        await _keys(b, "control+a", "control+c")
        for _ in range(50):
            if clipboard.number() != was and (picture := await asyncio.to_thread(clipboard.picture)) is not None:
                return picture
            await asyncio.sleep(0.03)
    raise InstantError("I could not take the picture out of Paint. Is a window open over it?")


async def run(session, b, intent: Intent) -> str | None:
    global clipboard
    from . import windows_tasks as tasks

    tasks.check(session)
    wishes = match(intent.text) or match(intent.text, True)
    if clipboard is None:
        if sys.platform != "win32":
            return None
        clipboard = Clipboard()
    if wishes[0].do == "list":
        return can_draw()
    if wishes[0].do == "any":
        there = {t.name for t in getattr(_pages.get(_title(session)), "things", [])}
        wishes = [Wish("add", random.choice([n for n in first_names() if n not in there] or ["house"]))]
    if (new := next((w.thing for w in wishes if w.more.get("new") and w.thing not in library()), "")):
        return cannot(new)
    key = _title(session)
    had = await asyncio.to_thread(clipboard.all)
    try:
        picture = await _take(b)
        page = _pages[key] = met(_pages.get(key), picture)
        saved = (page.now, [replace(t) for t in page.things], page.under)
        try:
            note = do(page, wishes, view(_here(session), picture.size))
        except InstantError:
            page.now, page.things, page.under = saved
            await _keys(b, "escape")
            raise
        new = await asyncio.to_thread(page.shown)
        await asyncio.to_thread(clipboard.put_picture, new)
        await _keys(b, "control+v", "escape")
        there = await _take(b)
        await _keys(b, "escape")
        if not same(there, new):
            page.now, page.things, page.under = saved
            if there.size != new.size or not same(there, saved[0]):
                await _keys(b, "control+z")
            raise InstantError("I drew it, but Paint did not take it as it should be, so I took it back.")
        page.before = [*page.before[-14:], saved]
        page.now = new
        if any(w.do == "clear" for w in wishes) and (file := _file_of(_here(session))):
            # Saved now, the old picture would be gone.
            note += f" This is still the file {file}: to keep the old picture, save this one as something else."
        return note
    finally:
        await asyncio.to_thread(clipboard.put, had)
