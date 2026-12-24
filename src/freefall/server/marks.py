"""A number on everything that can be clicked: "show numbers", then "seven".
A grid for what has no name and no edge: "show the grid", "forty two", "five".

Any place of any program can be reached this way, whatever it is called and
however its name is heard. The app draws the numbers over the screen
(message.rs draws his words, marks.rs these); what each stands for is kept
here, and it is pressed the way everything else is, through the same checks."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

_I = re.I
STAY_S = 120.0
MOST = 180
COLUMNS, ROWS = 16, 9

_LEAD = r"(?:(?:okay|ok|so|please|alright|all right|now|just|then|and|hey|apollo|freefall|can you|could you|would you|i want you to|you can|i want|i need|bon|alors|maintenant|tu peux|peux[- ]tu|est[- ]ce que tu peux|je veux que tu|je veux)[\s,.]+)*"
_END = r"(?:[\s,]+(?:please|now|again|for me|stp|s'il te pla[iî]t|maintenant|encore))*[\s.!?]*"
_SHOW = r"(?:show|display|put|give|turn on|add|open|bring up|draw|see|affiche[rz]?|montre[rz]?|mets?|mettre|voir)(?:[- ](?:me|us|moi|nous))?"
_THE = r"(?:(?:the|some|your|a|all the|all|les|des|la|le|une?) )?"
_ON = r"(?: (?:on|over|for|next to|of|sur|[àa] c[ôo]t[ée] de|partout)(?: (?:everything|all|it|this|(?:all )?(?:the |my )?(?:screen|page|window|buttons?|things?|links?|items?|elements?|icons?)|tout|(?:l'|la |le |les |mon )?(?:[ée]cran|page|fen[êe]tre|boutons?|liens?|choses?)))?(?: (?:i can click|that can be clicked|on (?:the |my )?screen))?)?"
_NUMBERS = r"(?:numbers?|numbering|labels?|tags|badges|hints|num[ée]ros?|chiffres|nombres)"
_WANT_NUMBERS = re.compile(
    rf"^{_LEAD}(?:{_SHOW} {_THE}{_NUMBERS}{_ON}|(?:the )?{_NUMBERS}{_ON}|number (?:everything|all|(?:all )?the (?:buttons|things|links|items))|num[ée]rote(?:[rz])? (?:tout|les (?:boutons|liens|choses))|(?:what|where) can i click(?: (?:on|here|on here))?|o[uù] (?:est-ce que )?je peux cliquer|sur quoi je peux cliquer){_END}$", _I
)
_WANT_GRID = re.compile(rf"^{_LEAD}(?:{_SHOW} )?{_THE}(?P<sure>(?:mouse|click(?:ing)?|number(?:ed)?|screen) )?(?:grid|grille|quadrillage)(?: (?:de clics?|de souris))?{_ON}{_END}$", _I)
_HIDE = re.compile(
    rf"^{_LEAD}(?:(?:hide|remove|clear|close|turn off|take away|get rid of|stop|no(?: more)?|delete|cache[rz]?|enl[èe]ve[rz]?|retire[rz]?|ferme[rz]?|plus de) {_THE}(?:{_NUMBERS}|grid|grille|quadrillage){_ON}|(?:hide|remove|close|clear|cancel|cache|enl[èe]ve)(?:[- ](?:them|it|les|la|tout|all))?|never ?mind|cancel|laisse tomber){_END}$", _I
)  # fmt: skip
_CANVAS = re.compile(r"blender|godot|photoshop|gimp|krita|figma|excel|unity|freecad|blockbench", _I)

# ---------------------------------------------------------------- numbers said

_ONES = {
    "zero": 0, "one": 1, "won": 1, "two": 2, "to": 2, "too": 2, "three": 3, "tree": 3, "free": 3, "four": 4, "for": 4, "fore": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "ate": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
    "first": 1, "second": 2, "third": 3,
}  # fmt: skip
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "vingt": 20, "vingts": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "septante": 70, "huitante": 80, "nonante": 90}  # fmt: skip


def number(said: str) -> int | None:
    """"37", "thirty seven", "3 7", "trente-sept", "soixante-dix-sept"."""
    words = re.findall(r"[^\W_]+", said.casefold())
    if not words:
        return None
    if all(w.isdigit() for w in words):
        # "1 24" is how a hundred and twenty-four is sometimes written.
        return int("".join(words)) if len(words) == 1 or len("".join(words)) <= 3 else None
    if any(w in ("and", "et") and i and words[i - 1].isdigit() for i, w in enumerate(words)):
        return None  # "9 and 10" are two
    total, some = 0, False
    for i, w in enumerate(words):
        if w in ("and", "et", "number"):
            continue
        some = True
        if w.isdigit():
            total += int(w)
        elif w in ("hundred", "cent", "cents"):
            total = max(total, 1) * 100
        elif w in ("vingt", "vingts") and total % 100 == 4:
            total += 76  # quatre-vingts
        elif w in _TENS:
            total += _TENS[w]
        elif w in _ONES:
            total += _ONES[w]
        else:
            return None
    return total if some else None


_NUMBER = r"(?:(?:the )?(?:number|numero|num[ée]ro|no\.?|n°|#|le|la|the) ?)?(?P<n>[\w -]+?)"
_VERBS = {
    "right": r"right[- ]?click(?: on)?|cli(?:c|que[rz]?) droit(?: sur)?|(?:open )?(?:the )?menu (?:of|for|on)",
    "double": r"double[- ]?click(?: on)?|double[- ]?clique[rz]?(?: sur)?|double[- ]?clic(?: sur)?|open",
    "hover": r"hover(?: (?:over|on))?|point (?:at|to)|move (?:the mouse |the cursor )?(?:to|on|over)|go over|survole|pointe(?: sur)?",
    "click": r"(?:left[- ]?)?click(?: on)?|press(?: on)?|tap(?: on)?|hit|select|choose|pick|take|go (?:to|on|in|into)|activate|clique[rz]?(?: sur)?|appuie[rz]?(?: sur)?|choisi[srt]?|prends|va (?:sur|[àa])|ouvre[rz]?|",
}  # fmt: skip
_PICK = {v: re.compile(rf"^{_LEAD}(?:{p}) ?{_NUMBER}{_END}$", _I) for v, p in _VERBS.items()}
_TYPE = re.compile(rf"^{_LEAD}(?:type|write|put|enter|[ée]cris|tape|mets) (?P<text>.+?) (?:in|into|on|at|dans|sur) (?:the )?(?:number |field |box |le |la |num[ée]ro )*(?P<n>[\w -]+?){_END}$", _I)
_HERE = re.compile(rf"^{_LEAD}(?:click|press|tap|(?P<double>double[- ]?click)|(?P<right>right[- ]?click)|clique|ici|here|there)(?: (?:here|there|it|ici|l[àa]))?{_END}$", _I)


@dataclass
class Marks:
    kind: str  # "numbers" or "grid"
    size: tuple[int, int]
    at: float = field(default_factory=time.monotonic)
    things: dict[int, dict] = field(default_factory=dict)
    # The part of the picture the grid is on, and its columns and rows.
    area: tuple[float, float, float, float] = (0, 0, 0, 0)
    cells: tuple[int, int] = (COLUMNS, ROWS)

    def cell(self, n: int) -> tuple[float, float, float, float] | None:
        cols, rows = self.cells
        if not 1 <= n <= cols * rows:
            return None
        x, y, w, h = self.area
        c, r = (n - 1) % cols, (n - 1) // cols
        return x + w * c / cols, y + h * r / rows, w / cols, h / rows


_shown: Marks | None = None


def shown() -> Marks | None:
    return _shown if _shown is not None and time.monotonic() - _shown.at < STAY_S else None


def forget() -> None:
    global _shown
    _shown = None


@dataclass(frozen=True)
class Asked:
    what: str  # numbers, grid, hide, click, double, right, hover, type
    n: int = 0
    text: str = ""


def read(said: str, app: str = "") -> Asked | None:
    said = " ".join(said.replace("’", "'").split())
    if not said or len(said) > 160:
        return None
    if _WANT_NUMBERS.match(said):
        return Asked("numbers")
    if (m := _WANT_GRID.match(said)) and (m["sure"] or not _CANVAS.search(app)):
        return Asked("grid")
    there = shown()
    if there is None:
        return None
    if _HIDE.match(said):
        return Asked("hide")
    if there.kind == "grid" and (m := _HERE.match(said)):
        return Asked("right" if m["right"] else "double" if m["double"] else "click")
    if (m := _TYPE.match(said)) and (n := number(m["n"])) is not None and n in there.things:
        return Asked("type", n, m["text"].strip(" \"'“”"))
    for verb in ("right", "double", "hover", "click"):
        if (m := _PICK[verb].match(said)) and (n := number(m["n"])) is not None:
            if there.kind == "grid" and there.cell(n) is None or there.kind == "numbers" and not 0 < n < 1000:
                return None
            plain = verb == "click" and re.fullmatch(rf"{_LEAD}{_NUMBER}{_END}", said, _I) and not re.search(r"click|press|tap|clique|appuie", said, _I)
            if there.kind == "grid" and plain and there.cells == (COLUMNS, ROWS):
                return Asked("closer", n)
            # "Open 7": only a file or an icon on the desktop needs two clicks.
            return Asked("click" if verb == "double" and re.search(r"\bopen\b", said, _I) else verb, n)
    return None


def about(said: str) -> bool:
    return read(said) is not None


# ------------------------------------------------------------ what gets one

_PRESSED = frozenset("button link tab menuitem menu_item checkbox radio combobox field listitem list_item treeitem tree_item cell slider switch image icon splitbutton hyperlink".split())


def worth(e: dict) -> bool:
    """A thing one clicks. Text read off the picture may be a link."""
    from ..commands import element_name

    if e.get("role") == "video" or e["w"] < 3 or e["h"] < 3:
        return False
    if str(e.get("role")) in _PRESSED and not e.get("seen"):
        return True
    name = " ".join(element_name(e).split())
    return bool(re.search(r"\w", name)) and len(name) <= 90 and len(name.split()) <= 14


def icons(jpeg: bytes, taken: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """Small shapes that stand alone on the picture and that nothing listed:
    a cross, three dots, a gear. Boxes in pixels of the picture."""
    try:
        import io

        import numpy as np
        from PIL import Image, ImageFilter
    except ImportError:
        return []
    if not jpeg:
        return []
    gray = Image.open(io.BytesIO(jpeg)).convert("L")
    # Edges, grown until the strokes of one icon touch each other.
    edges = np.asarray(gray, dtype=np.int16)
    strong = np.zeros(edges.shape, dtype=bool)
    strong[:, 1:] |= np.abs(edges[:, 1:] - edges[:, :-1]) > 34
    strong[1:, :] |= np.abs(edges[1:, :] - edges[:-1, :]) > 34
    grown = np.asarray(Image.fromarray(strong.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(5))) > 0
    small = grown[: grown.shape[0] // 2 * 2, : grown.shape[1] // 2 * 2]
    small = small[::2, ::2] | small[1::2, ::2] | small[::2, 1::2] | small[1::2, 1::2]
    boxes = _shapes(small)
    out = []
    for x0, y0, x1, y1 in boxes:
        x, y, w, h = x0 * 2, y0 * 2, (x1 - x0) * 2, (y1 - y0) * 2
        if not (9 <= w <= 62 and 9 <= h <= 62 and 0.3 < w / h < 3.4):
            continue
        cx, cy = x + w / 2, y + h / 2
        if any(a - 4 <= cx <= a + c + 4 and b - 4 <= cy <= b + d + 4 for a, b, c, d in taken):
            continue
        out.append((x, y, w, h))
    return out


def _shapes(on) -> list[tuple[int, int, int, int]]:
    """The box of each connected shape: runs of each row, joined to the ones
    they touch in the row above."""
    import numpy as np

    parent: list[int] = []
    box: list[list[int]] = []

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    before: list[tuple[int, int, int]] = []
    padded = np.zeros((on.shape[0], on.shape[1] + 2), dtype=np.int8)
    padded[:, 1:-1] = on
    steps = np.diff(padded, axis=1)
    for y in range(on.shape[0]):
        starts, ends = np.flatnonzero(steps[y] == 1), np.flatnonzero(steps[y] == -1)
        now, k = [], 0
        for a, b in zip(starts.tolist(), ends.tolist()):
            mine = len(parent)
            parent.append(mine)
            box.append([a, y, b, y + 1])
            while k < len(before) and before[k][1] < a:
                k += 1
            j = k
            while j < len(before) and before[j][0] <= b:
                r, m = root(before[j][2]), root(mine)
                if r != m:
                    parent[m] = r
                    p, q = box[r], box[m]
                    box[r] = [min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3])]
                j += 1
            now.append((a, b, mine))
        before = now
    return [tuple(box[i]) for i in range(len(parent)) if parent[i] == i]


def _taken(table) -> list[tuple[int, int, int, int]]:
    return [(e["x"], e["y"], e["w"], e["h"]) for e in table.elements.values() if e["w"] * e["h"] < 60000 and e.get("role") != "video"]


def things(table, jpeg: bytes = b"", windows=()) -> dict[int, dict]:
    """Numbered as one reads, the program in front first: it gets the short
    numbers, then what stands beside it, then bars and the desktop."""
    from . import sight

    def turn(e: dict) -> int:
        w = sight.window_at(e["x"] + e["w"] // 2, e["y"] + e["h"] // 2, windows) if windows else None
        if e.get("window") or w is not None and not w.get("front"):
            return 1 if str((w or {}).get("app") or "").casefold() not in sight.BARS else 2
        return 0 if w is not None or not windows else 2

    found = [e for e in table.elements.values() if worth(e)]
    found.sort(key=lambda e: e["w"] * e["h"])
    kept: list[dict] = []
    for e in found:
        x, y = e["x"] + e["w"] / 2, e["y"] + e["h"] / 2
        # The words on a button and the button are one thing: the small one.
        if any(abs(x - (k["x"] + k["w"] / 2)) < max(10, k["w"] * 0.4) and abs(y - (k["y"] + k["h"] / 2)) < 11 for k in kept):
            continue
        kept.append(e)
    if jpeg:
        for x, y, w, h in icons(jpeg, _taken(table)):
            kept.append({"role": "image", "title": "", "found": True, "live": True, "x": x, "y": y, "w": w, "h": h})
    kept.sort(key=lambda e: (turn(e), (e["y"] + e["h"] // 2) // 26, e["x"]))
    return dict(enumerate(kept[:MOST], 1))


# ------------------------------------------------------------------- at work


async def _draw(session, detail: str) -> None:
    await session.emit("computer.label.updated", label="Apollo", detail=f"marks:{detail}")


async def hide(session) -> None:
    if _shown is not None:
        forget()
        await _draw(session, "")


def _spot(v: float, of: int) -> int:
    return round(10000 * v / max(of, 1))


async def show(p, kind: str, area=None, cells=(COLUMNS, ROWS)) -> int:
    """Draw them, from what the pilot sees now. How many there are."""
    global _shown
    w, h = p.frame.width, p.frame.height
    marks = Marks(kind, (w, h), area=area or (0, 0, w, h), cells=cells)
    if kind == "numbers":
        marks.things = things(p.table, getattr(p.frame, "jpeg", b""), [w for w in getattr(p.s, "ax_shown", None) or () if isinstance(w, dict)]) if p.table is not None else {}
        if marks.things:
            await _draw(p.s, "numbers " + ";".join(f"{n} {_spot(e['x'], w)} {_spot(e['y'] + e['h'] / 2, h)}" for n, e in marks.things.items()))
    else:
        x, y, a, b = marks.area
        await _draw(p.s, f"grid {_spot(x, w)} {_spot(y, h)} {_spot(a, w)} {_spot(b, h)} {cells[0]} {cells[1]}")
    _shown = marks if kind == "grid" or marks.things else None
    return len(marks.things) or cells[0] * cells[1]


def _again(p, e: dict) -> int | None:
    """The thing as it stands on the screen now, by its name and place."""
    from ..commands import element_name
    from . import sight

    x, y = e["x"] + e["w"] / 2, e["y"] + e["h"] / 2
    name = sight.plain(element_name(e))
    if not name or p.table is None:
        return None
    near = [
        (abs(o["x"] + o["w"] / 2 - x) + abs(o["y"] + o["h"] / 2 - y), n)
        for n, o in p.table.elements.items()
        if sight.reads_alike(sight.plain(element_name(o)), name) or name in sight.plain(element_name(o))
    ]
    near = [d for d in near if d[0] < 60]
    return min(near)[1] if near else None


async def run(p, asked: Asked):
    """One of them on the made-up or real screen; `p` is the pilot, which has
    just looked."""
    from .drafts import is_french
    from .pilot import Line, Outcome

    french = is_french(p.said) or bool(re.search(r"num[ée]ro|chiffre|grille|clique|affiche|montre|cache", p.said, _I))
    if asked.what == "hide":
        await hide(p.s)
        return Outcome("Numéros cachés." if french else "Hidden.")
    if asked.what in ("numbers", "grid"):
        n = await show(p, asked.what)
        if asked.what == "grid":
            return Outcome("Dites un numéro pour vous approcher, ou « clique 42 »." if french else "Say a number to go closer, or “click 42”.")
        if not n or not shown():
            await show(p, "grid")
            return Outcome("Je ne lis rien ici, alors voici une grille. Dites un numéro." if french else "I can't read anything here, so here is a grid. Say a number.")
        return Outcome(f"{n} choses. Dites un numéro." if french else f"{n} things. Say a number.")
    there = shown()
    if there is None:
        return None
    if asked.what == "closer":
        x, y, w, h = there.cell(asked.n)
        # A bit of what is around it, for what stands on a line.
        area = (max(0.0, x - w * 0.25), max(0.0, y - h * 0.25), w * 1.5, h * 1.5)
        await show(p, "grid", area, (4, 4))
        return Outcome("Quelle case ?" if french else "Which one?")
    if there.kind == "grid":
        x, y, w, h = there.cell(asked.n) if asked.n else there.area
        el = {"role": "image", "title": f"number {asked.n}" if asked.n else "the middle", "found": True, "live": True, "x": int(x + w / 2 - 4), "y": int(y + h / 2 - 4), "w": 8, "h": 8}
        n = _named_at(p, x + w / 2, y + h / 2)
        if n is None and p.table is not None:
            # What stands in that cell is meant, not the exact middle of it.
            near = [
                (abs(a + c / 2 - x - w / 2) + abs(b + d / 2 - y - h / 2), (a, b, c, d))
                for a, b, c, d in [*icons(getattr(p.frame, "jpeg", b""), []), *((e["x"], e["y"], e["w"], e["h"]) for e in p.table.elements.values() if e["w"] < w * 1.5 and e["h"] < h * 1.5)]
                if x <= a + c / 2 <= x + w and y <= b + d / 2 <= y + h
            ]
            if near:
                a, b, c, d = min(near)[1]
                el.update(x=int(a), y=int(b), w=int(c), h=int(d))
                n = _named_at(p, a + c / 2, b + d / 2)
    else:
        el = there.things.get(asked.n)
        if el is None:
            return Outcome(f"Il n'y a pas de {asked.n}. Le dernier est {max(there.things)}." if french else f"There is no {asked.n}. The last one is {max(there.things)}.", "unverified")
        n = _again(p, el)
        if n is None and not el.get("found") and p.table is not None:
            await show(p, "numbers")
            return Outcome("La page a changé. Voici les nouveaux numéros." if french else "The page has changed. Here are the new numbers.", "unverified")
        if n is None:
            el = {**el, "title": f"number {asked.n}"}
    if p.table is None:
        return Outcome("I can't read the screen just now. Say it again?", "unverified")
    if n is None:
        n = p._add(el)
    await hide(p.s)
    from ..commands import element_name

    name = " ".join(element_name(p.table.elements[n]).split())[:70]
    if asked.what == "type":
        did = await p.act(Line("type", n, asked.text, name, raw=f'type {n} "{asked.text}"'))
    else:
        # The user pointed at it with their own words: "Play" is no guess.
        p.said = f"{p.said} {name}"
        did = await p.act(Line(asked.what, n, "", name, raw=f"{asked.what} {n}"))
    if did.ok and asked.what == "click" and (len(name) < 3 or name.startswith(("number ", "the middle"))):
        return Outcome(f"J'ai cliqué sur le {asked.n}." if french else f"Clicked {asked.n}." if asked.n else "Clicked there.")  # it has no name to tell
    return Outcome(did.note or did.tell, "done" if did.ok else "unverified")


def _named_at(p, x: float, y: float) -> int | None:
    """What is listed at that point, so that the checks know what it is."""
    if p.table is None:
        return None
    here = [(e["w"] * e["h"], n) for n, e in p.table.elements.items() if e["x"] <= x <= e["x"] + e["w"] and e["y"] <= y <= e["y"] + e["h"] and e["w"] * e["h"] < 9000 and e.get("role") != "video"]
    return min(here)[1] if here else None
