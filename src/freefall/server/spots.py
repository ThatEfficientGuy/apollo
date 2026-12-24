"""A place on the screen that the user showed: "click on this button right there".

A lesson was only words: "click on the button" was kept, and the place under
the mouse was lost (user's log, 2026-12-24: the small clock in Steam's list,
which has no name at all). Here the place itself is kept, in several ways, and
found again by the first one that still fits:

1. the name of the thing, when it has one;
2. what it looks like: a small picture of it, looked for near where it was,
   then in the whole window;
3. what stands next to it: "right of “Rechercher par nom”".

The little picture stays on this PC, in taught.json, with what was taught. It
is some 70 pixels wide: a button, never a page."""

from __future__ import annotations

import base64
import io
import re

from ..commands import element_name, element_role
from . import sight

HALF = (36, 26)  # the picture goes this far to each side of the place
NEAR, FAR = 0.72, 0.88  # how alike it must be: where it was, and anywhere else
_BIG = 260_000  # px²: a thing larger than this is a page, not a button


# ----------------------------------------------------------------- what it is


def _named(table, x: int, y: int) -> dict | None:
    """The smallest thing with a name that the pointer is on. Never the one
    beside it: "Rechercher par nom" was said of the button next to it."""
    on = []
    for e in table.elements.values() if table is not None else ():
        name = element_name(e).strip()
        if not name or element_role(e) in ("window", "document", "group") or e.get("live") or e["w"] * e["h"] > _BIG or sight.ghost(e):
            continue
        slack = 3 if e.get("seen") else 0
        if e["x"] - slack <= x < e["x"] + e["w"] + slack and e["y"] - slack <= y < e["y"] + e["h"] + slack:
            on.append(e)
    return min(on, key=lambda e: e["w"] * e["h"], default=None)


def _side(e: dict, x: int, y: int) -> tuple[int, str]:
    right, left = x - e["x"] - e["w"], e["x"] - x
    under, over = y - e["y"] - e["h"], e["y"] - y
    away, side = max((right, "right of"), (left, "left of"), (under, "under"), (over, "above"))
    return max(right, left, 0) + max(under, over, 0), side if away > 0 else "on"


def _beside(table, x: int, y: int) -> tuple[dict, str] | None:
    """What stands next to it, on the same line if there is such a thing."""
    best = None
    for e in table.elements.values() if table is not None else ():
        name = element_name(e).strip()
        if not 2 < len(name) <= 60 or element_role(e) in ("window", "document", "group") or e.get("window") or e.get("live") or sight.ghost(e) or re.search(r"\d", name):
            continue  # "3 new messages" says something else tomorrow
        away, side = _side(e, x, y)
        if side == "on":
            continue
        away += 0 if side.endswith("of") else 40
        if away <= 220 and (best is None or away < best[0]):
            best = (away, e, side)
    return (best[1], best[2]) if best else None


def _gray(frame):
    import numpy as np
    from PIL import Image

    return np.asarray(Image.open(io.BytesIO(frame.jpeg)).convert("L"), dtype=np.float32)


def _snap(frame, table, x: int, y: int) -> tuple[int, int]:
    """The middle of the small shape under the pointer: a hand rests beside it."""
    from . import marks

    try:
        found = [b for b in marks.icons(frame.jpeg, []) if b[0] - 3 <= x <= b[0] + b[2] + 3 and b[1] - 3 <= y <= b[1] + b[3] + 3]
    except (OSError, ValueError):
        return x, y
    if not found:
        return x, y
    a, b, w, h = min(found, key=lambda s: s[2] * s[3])
    return a + w // 2, b + h // 2


def _picture(frame, x: int, y: int) -> str:
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(frame.jpeg)).convert("L")
        box = (max(0, x - HALF[0]), max(0, y - HALF[1]), min(im.width, x + HALF[0]), min(im.height, y + HALF[1]))
        cut = im.crop(box)
        low, high = cut.getextrema()
        if high - low < 24:
            return ""  # one colour: that is found everywhere
        out = io.BytesIO()
        cut.save(out, "PNG", optimize=True)
        return f"{x - box[0]},{y - box[1]};" + base64.b64encode(out.getvalue()).decode("ascii")
    except (ImportError, OSError, ValueError):
        return ""


def take(table, frame, at, shown=(), app: str = "") -> dict | None:
    """The place at `at` (pixels of `frame`), so that it can be found again."""
    if at is None or frame is None:
        return None
    x, y = int(at[0]), int(at[1])
    if not (0 <= x < frame.width and 0 <= y < frame.height):
        return None
    on = _named(table, x, y)
    if on is None:
        x, y = _snap(frame, table, x, y)
        on = _named(table, x, y)
    spot: dict = {"app": app, "size": [frame.width, frame.height], "at": [x, y]}
    if on is not None:
        spot |= {"name": " ".join(element_name(on).split())[:120], "role": element_role(on), "in": [x - on["x"], y - on["y"], on["w"], on["h"]]}
    if (near := _beside(table, x, y)) is not None:
        e, side = near
        spot["beside"] = {"name": " ".join(element_name(e).split())[:60], "side": side, "off": [x - e["x"], y - e["y"]], "w": e["w"]}
    window = sight.window_at(x, y, shown or ()) if shown else None
    if window is not None and (b := sight._box(window)):
        spot["window"] = list(b)
    if picture := _picture(frame, x, y):
        spot["look"] = picture
    return spot if on is not None or "look" in spot or "beside" in spot else None


def called(spot: dict, french: bool = False) -> str:
    """How it is spoken of."""
    if spot.get("name"):
        return f"“{spot['name'][:60]}”"
    if near := spot.get("beside"):
        side = {"right of": "à droite de", "left of": "à gauche de", "under": "sous", "above": "au-dessus de"}[near["side"]] if french else near["side"]
        return f"{'le bouton' if french else 'the button'} {side} “{near['name'][:50]}”"
    return "l'endroit que tu m'as montré" if french else "the place you showed me"


def same(a: dict, b: dict) -> bool:
    """Shown twice: "right there", "this button", with the mouse where it was."""
    if a.get("app") != b.get("app"):
        return False
    if a.get("name") or b.get("name"):
        return a.get("name") == b.get("name") and abs(a["at"][1] - b["at"][1]) < 60
    return abs(a["at"][0] - b["at"][0]) <= 16 and abs(a["at"][1] - b["at"][1]) <= 16


# ----------------------------------------------------------------- found again


def _inside(e: dict, spot: dict) -> tuple[int, int]:
    """The same part of it: a cross at the right end stays at the right end."""
    dx, dy, w, h = spot["in"]
    if abs(e["w"] - w) <= 4 or e.get("seen"):
        x = e["x"] + min(dx, e["w"] - 1)
    elif dx < 34 or w - dx < 34:
        x = e["x"] + dx if dx <= w - dx else e["x"] + e["w"] - (w - dx)
    else:
        x = e["x"] + round(e["w"] * dx / max(w, 1))
    return int(max(e["x"], min(x, e["x"] + e["w"] - 1))), int(e["y"] + max(1, min(round(e["h"] * dy / max(h, 1)), e["h"] - 1)))


def _like(gray, spot: dict):
    """How alike each place of `gray` is to the little picture: (map, the
    place in it) or None."""
    import numpy as np
    from PIL import Image

    where, _, data = spot["look"].partition(";")
    ox, oy = (int(v) for v in where.split(","))
    small = np.asarray(Image.open(io.BytesIO(base64.b64decode(data))).convert("L"), dtype=np.float32)
    h, w = small.shape
    if gray.shape[0] < h or gray.shape[1] < w:
        return None
    small = small - small.mean()
    norm = float(np.sqrt((small * small).sum()))
    if norm < 1:
        return None
    size = (gray.shape[0] + h, gray.shape[1] + w)
    base = gray - gray.mean()
    cross = np.fft.irfft2(np.fft.rfft2(base, size) * np.fft.rfft2(small[::-1, ::-1], size), size)[h - 1 : gray.shape[0], w - 1 : gray.shape[1]]
    # The spread of the picture under it, from running sums.
    one = np.pad(base.astype(np.float64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    two = np.pad((base.astype(np.float64)) ** 2, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    total = lambda s: s[h:, w:] - s[:-h, w:] - s[h:, :-w] + s[:-h, :-w]  # noqa: E731
    spread = np.sqrt(np.maximum(total(two) - total(one) ** 2 / (h * w), 1.0))
    return cross / (spread * norm), ox, oy


CORE = 13  # the button itself, without what stands around it
SAME = 0.68


def _core(gray, spot: dict, x: int, y: int) -> float:
    """How alike the button itself is there. What stands around it is the same
    next to another button too."""
    import numpy as np
    from PIL import Image

    where, _, data = spot["look"].partition(";")
    ox, oy = (int(v) for v in where.split(","))
    small = np.asarray(Image.open(io.BytesIO(base64.b64decode(data))).convert("L"), dtype=np.float32)
    small = small[max(0, oy - CORE) : oy + CORE + 1, max(0, ox - CORE) : ox + CORE + 1]
    h, w = small.shape
    small = small - small.mean()
    best = 0.0
    left, top = x - min(ox, CORE), y - min(oy, CORE)
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            if left + dx < 0 or top + dy < 0:
                continue
            part = gray[top + dy : top + dy + h, left + dx : left + dx + w]
            if part.shape != small.shape:
                continue
            part = part - part.mean()
            norm = float(np.sqrt((part * part).sum() * (small * small).sum()))
            best = max(best, float((part * small).sum()) / norm if norm > 1 else 0.0)
    return best


def _by_look(frame, spot: dict, guess, window=None) -> tuple[int, int] | None:
    if not spot.get("look"):
        return None
    try:
        gray = _gray(frame)
    except (ImportError, OSError, ValueError):
        return None

    def best(x0, y0, x1, y1):
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(gray.shape[1], x1), min(gray.shape[0], y1)
        if x1 - x0 < 8 or y1 - y0 < 8 or (found := _like(gray[y0:y1, x0:x1], spot)) is None:
            return None
        like, ox, oy = found
        y, x = divmod(int(like.argmax()), like.shape[1])
        top = float(like[y, x])
        like[max(0, y - 14) : y + 15, max(0, x - 14) : x + 15] = -1
        return top, float(like.max()), x0 + x + ox, y0 + y + oy

    for at in guess:
        if at and (hit := best(at[0] - 100, at[1] - 80, at[0] + 100, at[1] + 80)) and hit[0] >= NEAR and _core(gray, spot, hit[2], hit[3]) >= SAME:
            return hit[2], hit[3]
    x, y, w, h = window or (0, 0, gray.shape[1], gray.shape[0])
    hit = best(x, y, x + w, y + h)
    # Only when no second place looks the same: a list has twenty such hearts.
    return (hit[2], hit[3]) if hit and hit[0] >= FAR and hit[0] - hit[1] >= 0.06 and _core(gray, spot, hit[2], hit[3]) >= SAME else None


def _guess(spot: dict, frame, shown) -> tuple[int, int] | None:
    """Where it was, measured from the nearer sides of its window."""
    x, y = spot["at"]
    now = next((b for w in shown or () if w.get("front") and (b := sight._box(w))), None)
    was = spot.get("window")
    if now is None or not was:
        return (x, y) if list(spot.get("size", ())) == [frame.width, frame.height] else None
    left, right = x - was[0], was[0] + was[2] - x
    top, under = y - was[1], was[1] + was[3] - y
    at = now[0] + left if left <= right else now[0] + now[2] - right, now[1] + top if top <= under else now[1] + now[3] - under
    return at if sight._inside(*at, now) else None


def find(spot: dict, table, frame, shown=()) -> tuple[int, int] | None:
    """Where it is now, or None: it is not on this screen."""
    at = _guess(spot, frame, shown)
    elements = [e for e in table.elements.values() if not sight.ghost(e) and element_role(e) not in ("window", "document", "group") and not e.get("window")] if table is not None else []
    if name := sight.plain(spot.get("name") or ""):
        mine = [e for e in elements if (n := sight.plain(element_name(e))) == name or e.get("seen") and len(name) > 4 and sight.reads_alike(n, name)]
        exact = [e for e in mine if element_role(e) == spot.get("role")] or mine
        if exact:
            if len(exact) > 1 and at is not None:
                exact.sort(key=lambda e: abs(e["x"] + e["w"] / 2 - at[0]) + abs(e["y"] + e["h"] / 2 - at[1]))
            return _inside(exact[0], spot)
    beside = None
    if near := spot.get("beside"):
        want = sight.plain(near["name"])
        mates = [e for e in elements if (n := sight.plain(element_name(e))) == want or e.get("seen") and len(want) > 4 and sight.reads_alike(n, want)]
        spots = [(e["x"] + near["off"][0] + (e["w"] - near["w"] if near["side"] == "right of" else 0), e["y"] + near["off"][1]) for e in mates]
        if spots:
            beside = min(spots, key=lambda s: abs(s[0] - at[0]) + abs(s[1] - at[1])) if at else spots[0] if len(spots) == 1 else None
    window = next((b for w in shown or () if w.get("front") and (b := sight._box(w))), None)
    if (hit := _by_look(frame, spot, [beside, at], window)) is not None:
        return hit
    if name:
        return None  # it had a name, and nothing here has it
    if beside is not None and 0 <= beside[0] < frame.width and 0 <= beside[1] < frame.height and _still(frame, spot, *beside):
        return beside  # it may look another way when it is switched on
    return None


def _still(frame, spot: dict, x: int, y: int) -> bool:
    """There is a shape there, and it is not quite another one: an empty
    place, or a new button beside the same words, is never pressed."""
    try:
        gray = _gray(frame)
        part = gray[max(0, y - 9) : y + 10, max(0, x - 9) : x + 10]
        if part.size == 0 or float(part.max() - part.min()) < 24:
            return False
        if not spot.get("look"):
            return True
        return _core(gray, spot, x, y) >= SAME
    except (ImportError, OSError, ValueError):
        return False
