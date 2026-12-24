"""He solves a puzzle of boxes that are pushed onto marks (the user's dream:
"he plays Steam games", X01).

The model on this PC needs 2 to 3 seconds for a look and cannot plan ten
pushes ahead. So it is not asked at all:

- read(): such a game is drawn with tiles. Their size is found by what fits
  with the fewest different pictures, in a tenth of a second.
- roles(): what is wall, floor, mark, box and player follows from the rules of
  the game: one player, as many marks as boxes, walls all around, a way to win.
- solve(): the pushes, by search.

Which picture is the player is tried with one key when two could be
(playing.py). Nothing here touches the computer."""

from __future__ import annotations

import heapq
import itertools
import time
from collections import Counter, deque
from dataclasses import dataclass, field

WAYS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
SMALL = 10  # a tile is compared as a picture of 10 by 10


@dataclass
class Board:
    cells: list[list[int]]  # the kind of picture of each tile, -1 outside
    size: float  # of a tile, in points of the picture
    at: tuple[float, float]  # the corner of the first tile
    pics: list = field(default_factory=list)  # each kind once, small

    @property
    def wide(self) -> int:
        return len(self.cells[0])

    @property
    def high(self) -> int:
        return len(self.cells)

    def all(self):
        return ((x, y, k) for y, row in enumerate(self.cells) for x, k in enumerate(row) if k >= 0)

    def counts(self) -> Counter:
        return Counter(k for *_, k in self.all())


# ------------------------------------------------------------------- the eyes


def _sums(a):
    import numpy as np

    sums = np.zeros((a.shape[0] + 1, a.shape[1] + 1, 3), np.float64)
    sums[1:, 1:] = a.cumsum(0).cumsum(1)
    return sums


def _small(sums, xs, ys):
    """Each tile as SMALL x SMALL x 3, from sums over the picture."""
    import numpy as np

    lines = lambda starts, size, most: np.clip(np.round(starts[:, None] + np.linspace(0.04, 0.96, SMALL + 1)[None] * size), 0, most).astype(int)  # noqa: E731
    size = xs[1] - xs[0] if len(xs) > 1 else ys[1] - ys[0]
    gx, gy = lines(xs, size, sums.shape[1] - 1), lines(ys, size, sums.shape[0] - 1)
    at = sums[np.ix_(gy.ravel(), gx.ravel())].reshape(len(ys), SMALL + 1, len(xs), SMALL + 1, 3)
    area = np.maximum(1, np.diff(gy, axis=1)[:, :, None, None] * np.diff(gx, axis=1)[None, None])[..., None]
    return (np.diff(np.diff(at, axis=1), axis=3) / area).transpose(0, 2, 1, 3, 4)


def _kinds(tiles, most: int = 44):
    """The number of its picture for each tile, and the pictures."""
    import numpy as np

    flat = tiles.reshape(-1, *tiles.shape[2:]).astype(np.float32)
    ids = np.full(len(flat), -1)
    pics = []
    while (left := np.flatnonzero(ids < 0)).size:
        if len(pics) >= most:
            return None, pics
        d = abs(flat[left] - flat[left[0]]).max(-1)
        same = left[(d.mean((1, 2)) < 7) & ((d > 34).mean((1, 2)) < 0.04)]
        ids[same] = len(pics)
        pics.append(np.median(flat[same], axis=0))
    return ids.reshape(tiles.shape[:2]).tolist(), pics


def _periods(edge, low: int, high: int) -> list[tuple[float, int]]:
    """[(how well it fits, size)]: the borders of tiles come again and again."""
    import numpy as np

    e = np.minimum(edge, np.percentile(edge, 99.5) + 1e-6)
    e = e - e.mean()
    n = len(e)
    f = np.fft.rfft(e, 2 * n)
    auto = np.fft.irfft(abs(f) ** 2)[:n] / (np.arange(n, 0, -1) + 1e-9)
    return [(float(auto[p] / (auto[0] + 1e-9)), p) for p in range(low, min(high, n // 3))]


def _folds(e, size: float) -> list[float]:
    """Where the first border can lie: the strongest line that comes again and
    again, and the next one. A wall may have a line in its middle too."""
    import numpy as np

    offs = np.arange(0, size, 1.0)
    score = e[np.minimum(np.round(offs[:, None] + np.arange(0, len(e) - size, size)[None]).astype(int), len(e) - 1)].mean(1)
    first = int(score.argmax())
    apart = np.minimum(abs(offs - first), size - abs(offs - first))
    second = int(np.where(apart > 0.15 * size, score, -1).argmax())
    return [float(first)] + ([float(second)] if score[second] > 0.35 * score[first] else [])


def read(picture, like: float = 0.0, seconds: float = 2.0) -> Board | None:
    """The tiles of a game in a PIL picture, None when it is drawn otherwise.
    like: the size of the tiles in the level before, tried first."""
    # Half as big is four times as fast; tiles that are too small to be seen so
    # are looked for in a bigger one.
    import numpy as np

    a = np.asarray(picture.convert("RGB"), np.float64)
    whole = a, _sums(a), abs(np.diff(a, axis=1)).max(-1), abs(np.diff(a, axis=0)).max(-1)
    ends = time.monotonic() + seconds
    if like:
        tiles = (b for ox, oy in itertools.product(_folds(np.r_[0, whole[2].mean(0)], like), _folds(np.r_[0, whole[3].mean(1)], like)) if (b := _whole_of(whole, like, ox, oy)) is not None)
        if (first := min(tiles, key=lambda f: f[0], default=None)) is not None and len(first[1].pics) < 30 and (b := _inside(first[1])) is not None and b.wide * b.high >= 12:
            # The size out of a small level is a little off for a wide one.
            better = _exact(whole, b, 1.0)
            return b if better is None or better[0] >= first[0] else _inside(better[1]) or b
    for size in (640, 1000):
        if time.monotonic() > ends:
            return None
        less = max(1.0, max(picture.size) / size)
        small = _read(picture.resize((round(picture.width / less), round(picture.height / less))) if less > 1 else picture, less, ends)
        exact = sorted((f for s in small if (f := _exact(whole, s, less)) is not None), key=lambda f: f[0])
        boards = [b for _, found in exact if (b := _inside(found)) is not None and b.wide * b.high >= 12]
        # A small level fits tiles of half the size as well: the one that is
        # a level by the rules of the game is meant.
        if boards:
            return next((b for b in boards if roles(b, most=1, seconds=0.4)), boards[0])
        if less == 1:
            break
    return None


def _edges(a):
    import numpy as np

    return np.r_[0, abs(np.diff(a, axis=1)).max(-1).mean(0)], np.r_[0, abs(np.diff(a, axis=0)).max(-1).mean(1)]


def _cost(kinds: int, size: float, tiles: int, less: float) -> float:
    """What it takes to describe a picture so: each kind once, and a little
    for every tile."""
    return kinds * (size * less) ** 2 + 60 * tiles


def _whole_of(whole, size: float, ox: float, oy: float) -> tuple[float, Board] | None:
    """The whole picture cut so, and what that costs."""
    import numpy as np

    a, sums, *_ = whole
    xs = np.arange(ox - int(max(ox, 0) // size) * size, a.shape[1] - size + 1, size)
    ys = np.arange(oy - int(max(oy, 0) // size) * size, a.shape[0] - size + 1, size)
    if len(xs) < 3 or len(ys) < 3:
        return None
    ids, pics = _kinds(_small(sums, xs, ys))
    return None if ids is None else (_cost(len(pics), size, len(xs) * len(ys), 1), Board(ids, size, (float(xs[0]), float(ys[0])), pics))


def _exact(whole, small: Board, less: float) -> tuple[float, Board] | None:
    """What was found in the small picture, with the lines to the point."""
    import numpy as np

    _, _, across, down = whole
    x0, y0, size = small.at[0] * less, small.at[1] * less, small.size * less
    rows, cols = slice(max(0, int(y0)), int(y0 + small.high * size) + 1), slice(max(0, int(x0)), int(x0 + small.wide * size) + 1)
    dx, dy = np.r_[0, across[rows, cols].mean(0)], np.r_[0, down[rows, cols].mean(1)]
    fit: list[tuple[float, float, float, float]] = []
    for s in np.arange(size * 0.97, size * 1.03, 0.125):
        fits = []
        for e, n in ((dx, small.wide), (dy, small.high)):
            offs = np.arange(-0.03 * size - 2, 0.03 * size + 2, 0.5)
            at = np.clip(np.round(offs[:, None] + np.arange(1, n)[None] * s), 0, len(e) - 1).astype(int)
            score = e[at].mean(1)
            fits.append((float(score.max()), float(offs[score >= score.max() - 1e-9].mean())))
        fit.append((fits[0][0] + fits[1][0], float(s), fits[0][1], fits[1][1]))
    best = None
    tried: list[float] = []
    for _, size, ox, oy in sorted(fit, reverse=True):
        if any(abs(size - t) < 0.4 for t in tried):
            continue
        if len(tried) == 4:
            break
        tried.append(size)
        found = _whole_of(whole, size, max(0, int(x0)) + ox, max(0, int(y0)) + oy)
        if found is not None and (best is None or found[0] < best[0]):
            best = found
    return best


def again(picture, b: Board) -> Board | None:
    """The same level a moment later: only what stands where is looked at.
    None when another picture is there now (the next level, a menu)."""
    import numpy as np

    a = np.asarray(picture.convert("RGB"), np.float64)
    ends = b.at[0] + b.wide * b.size, b.at[1] + b.high * b.size
    if ends[0] > a.shape[1] + 2 or ends[1] > a.shape[0] + 2:
        return None
    tiles = _small(_sums(a), b.at[0] + np.arange(b.wide) * b.size, b.at[1] + np.arange(b.high) * b.size)
    pics, cells, new = list(b.pics), [], 0
    for y, row in enumerate(b.cells):
        cells.append([])
        for x, was in enumerate(row):
            if was < 0:
                cells[-1].append(-1)
                continue
            off = [float(abs(tiles[y, x] - p).max(-1).mean()) for p in pics]
            k = min(range(len(pics)), key=off.__getitem__)
            if off[k] > 14:
                k, new = len(pics), new + 1
                pics.append(tiles[y, x])
            cells[-1].append(k)
    return Board(cells, b.size, b.at, pics) if new <= 4 else None


def _read(picture, less: float = 1.0, ends: float = 1e18) -> list[Board]:
    """The likeliest ways to see it as tiles, not yet to the point."""
    import numpy as np

    a = np.asarray(picture.convert("RGB"), np.float64)
    high, wide = a.shape[:2]
    if min(high, wide) < 120:
        return []
    dx, dy = _edges(a)
    most = min(high, wide) // 4
    px, py = dict((p, s) for s, p in _periods(dx, 14, most)), dict((p, s) for s, p in _periods(dy, 14, most))
    both = {p: px[p] + py[p] for p in px.keys() & py.keys()}
    peaks = sorted((p for p in both if both[p] >= max(both.get(q, -9) for q in (p - 1, p + 1))), key=lambda p: -both[p])[:14]
    best: dict[int, tuple[float, Board]] = {}  # the best of each size
    sums = _sums(a)
    for p in dict.fromkeys(q for p in peaks for q in (p, *((p // 2,) if p >= 28 else ()))):
        if time.monotonic() > ends:
            break
        for size in (p, p - 0.5, p + 0.5) if p in peaks[:3] else (p,):
            for ox, oy in itertools.product(_folds(dx, size), _folds(dy, size)):
                xs, ys = np.arange(ox, wide - size + 1, size), np.arange(oy, high - size + 1, size)
                if len(xs) < 3 or len(ys) < 3 or len(xs) * len(ys) > 2600:
                    continue
                ids, pics = _kinds(_small(sums, xs, ys))
                if ids is None:
                    continue
                cost, near = _cost(len(pics), size, len(xs) * len(ys), less), next((q for q in best if abs(q - size) <= 0.04 * size + 0.5), size)
                if near not in best or cost < best[near][0]:
                    best[near] = (cost, Board(ids, float(size), (float(xs[0]), float(ys[0])), pics))
    return [b for _, b in sorted(best.values(), key=lambda x: x[0])[:4]]


def _between(pic, colours) -> bool:
    """Where two plain grounds meet: nothing in it but these."""
    import numpy as np

    for i, p in enumerate(colours):
        for q in colours[i + 1 :]:
            way = q - p
            t = np.clip(((pic - p) @ way) / max(float(way @ way), 1e-6), 0, 1)
            if float(abs(pic - (p + t[..., None] * way)).max()) < 8:
                return True
    return False


def _inside(b: Board) -> Board | None:
    """Without what lies around the level, and without the words beside it."""
    edge = Counter(b.cells[0] + b.cells[-1] + [r[0] for r in b.cells] + [r[-1] for r in b.cells])
    out = {k for k, n in edge.items() if n >= 3 and float(b.pics[k].std(axis=(0, 1)).max()) < 5} or {edge.most_common(1)[0][0]}
    out |= {k for k, p in enumerate(b.pics) if k not in out and float(p.std(axis=(0, 1)).max()) >= 5 and _between(p, [b.pics[o].mean((0, 1)) for o in out])}
    left = {(x, y) for y, row in enumerate(b.cells) for x, k in enumerate(row) if k not in out}
    groups: list[set] = []
    while left:
        todo, group = [left.pop()], set()
        while todo:
            x, y = todo.pop()
            group.add((x, y))
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if near in left:
                    left.discard(near)
                    todo.append(near)
        groups.append(group)
    if not groups or len(level := max(groups, key=len)) < 9:
        return None
    x0, x1, y0, y1 = min(x for x, _ in level), max(x for x, _ in level), min(y for _, y in level), max(y for _, y in level)
    # What lies around and is seen through a hole in the level: outside too,
    # unless walls close it in (a floor of the same colour as the ground).
    around = {(x, y) for x in range(x0 - 1, x1 + 2) for y in range(y0 - 1, y1 + 2) if (x, y) not in level}
    seen, todo = {(x0 - 1, y0 - 1)}, [(x0 - 1, y0 - 1)]
    while todo:
        x, y = todo.pop()
        for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if near in around and near not in seen:
                seen.add(near)
                todo.append(near)
    kind = lambda x, y: -1 if (x, y) in seen else b.cells[y][x]  # noqa: E731
    cells = [[kind(x, y) for x in range(x0, x1 + 1)] for y in range(y0, y1 + 1)]
    return Board(cells, b.size, (b.at[0] + x0 * b.size, b.at[1] + y0 * b.size), b.pics)


# -------------------------------------------------------------- what is what


@dataclass(frozen=True)
class Level:
    floor: frozenset
    marks: frozenset
    boxes: frozenset
    player: tuple[int, int]


def _corners(pic):
    import numpy as np

    return np.stack([pic[0, 0], pic[0, -1], pic[-1, 0], pic[-1, -1]])


def _on(pic, floor) -> bool:
    """Something that lies on this floor: its corners are the floor's."""
    return float(abs(_corners(pic) - _corners(floor)).max(-1).mean()) < 12


def level(b: Board, roles: dict[int, str]) -> Level | None:
    at = lambda *names: frozenset((x, y) for x, y, k in b.all() if roles.get(k) in names)  # noqa: E731
    me = at("player", "player on mark")
    if len(me) != 1:
        return None
    return Level(at("floor", "mark", "box", "box on mark", "player", "player on mark"), at("mark", "box on mark", "player on mark"), at("box", "box on mark"), next(iter(me)))


def stands(lv: Level, p: tuple[int, int]) -> str:
    """What is at this place, in the words of roles()."""
    what = "box" if p in lv.boxes else "player" if p == lv.player else ""
    if p not in lv.floor:
        return "wall"
    return f"{what} on mark" if what and p in lv.marks else what or ("mark" if p in lv.marks else "floor")


def learnt(b: Board, r: dict[int, str], lv: Level) -> dict[int, str] | None:
    """The roles, with those of the pictures that are new: a box on a mark
    looks different, the player turns round. None when the level does not
    stand as `lv` says."""
    new: dict[int, str] = {}
    for x, y, k in b.all():
        should = stands(lv, (x, y))
        if r.get(k, new.setdefault(k, should) if k not in r else "") != should:
            return None
    return {**r, **new}


def lost(lv: Level, keys: list[str]) -> list[Level]:
    """How it can stand when one or two of these keys did not arrive, or only
    the first ones did."""
    n = range(len(keys))
    left = [[k for i, k in enumerate(keys) if i not in gone] for gone in itertools.chain(((i,) for i in n), itertools.combinations(n, 2), (tuple(range(i, len(keys))) for i in n))]
    return list(dict.fromkeys(after(lv, ks) for ks in left))


def _closed(lv: Level, b: Board) -> set | None:
    """Where the player and the boxes can come; None when it is open."""
    seen, todo = {lv.player}, [lv.player]
    while todo:
        x, y = todo.pop()
        for dx, dy in WAYS.values():
            p = (x + dx, y + dy)
            if p in seen:
                continue
            if not (0 <= p[0] < b.wide and 0 <= p[1] < b.high) or b.cells[p[1]][p[0]] < 0:
                return None
            if p in lv.floor:
                seen.add(p)
                todo.append(p)
    return seen


def roles(b: Board, known: dict[int, str] | None = None, most: int = 6, seconds: float = 2.0) -> list[tuple[dict[int, str], list[str]]]:
    """[(what each picture is, the keys that solve it)], the likeliest first."""
    known, n = known or {}, b.counts()
    kinds = sorted(n)
    if not 4 <= len(kinds) <= 14:
        return []
    ends = time.monotonic() + seconds
    found: list[tuple[float, dict[int, str]]] = []
    rim = Counter(k for x, y, k in b.all() if any(not (0 <= x + dx < b.wide and 0 <= y + dy < b.high) or b.cells[y + dy][x + dx] < 0 for dx, dy in WAYS.values()))
    differs = lambda k, f: float((abs(b.pics[k] - b.pics[f]).max(-1) > 24).mean())  # noqa: E731
    for f in (k for k in kinds if known.get(k, "floor") == "floor" and not rim[k]):
        things = [k for k in kinds if k != f and not rim[k] and known.get(k) not in ("wall", "floor")]
        off = {k: 0.0 if _on(b.pics[k], b.pics[f]) else 0.7 for k in things}  # a box may fill its tile, a mark or a player seldom does
        for me in (k for k in things if n[k] == 1 and known.get(k, "player") in ("player", "player on mark")):
            rest = [k for k in things if k != me]
            for names in itertools.product(("mark", "box", "box on mark", "wall", "floor"), repeat=len(rest)) if len(rest) <= 5 else ():
                if any(k in known and known[k] != w for k, w in zip(rest, names)):
                    continue
                by = dict(zip(rest, names))
                if names.count("mark") > 1 or names.count("box on mark") > 1 or "box" not in names:
                    continue
                two = [k for k, w in by.items() if w == "box"]
                if len(two) > 2 or len(two) == 2 and float(abs(b.pics[two[0]] - b.pics[two[1]]).max(-1).mean()) > 22:
                    continue  # the same box can look a little different twice, two things are no box
                many = lambda what: sum(n[k] for k, w in by.items() if w == what)  # noqa: B023, E731
                for mine in ("player", "player on mark"):
                    if known.get(me, mine) != mine or many("box") != many("mark") + (mine != "player"):
                        continue
                    r = {**{k: "wall" for k in kinds}, f: "floor", me: mine, **by}
                    # A mark is small, a box fills its tile, the player is neither.
                    mark, box = next((k for k, w in by.items() if w == "mark"), None), next(k for k, w in by.items() if w == "box")
                    cost = 1.0 * (mine != "player") + 0.6 * names.count("wall") + 0.9 * names.count("floor") + 0.4 * names.count("box on mark")
                    cost += (2.0 * max(0, differs(mark, f) - differs(box, f)) + 1.0 * max(0, differs(mark, f) - differs(me, f))) if mark is not None else 0.8
                    cost += off[me] + (off[mark] if mark is not None else 0)
                    cost += 0.5 * max(0, differs(me, f) - differs(box, f)) - 0.02 * n[f]
                    found.append((cost, r))
    out = []
    for _, r in sorted(found, key=lambda x: x[0]):
        if len(out) >= most or time.monotonic() > ends:
            break
        lv = level(b, r)
        if lv is None or (inside := _closed(lv, b)) is None or not lv.boxes <= inside or not lv.marks <= inside:
            continue
        if (way := solve(lv, 0.7)) is not None:
            out.append((r, way))
    return out


# ------------------------------------------------------------------- the head


def _reach(start, floor, boxes) -> dict:
    """{place: (the place before, the key)}: where the player can walk."""
    came = {start: None}
    todo = deque([start])
    while todo:
        x, y = p = todo.popleft()
        for key, (dx, dy) in WAYS.items():
            q = (x + dx, y + dy)
            if q in floor and q not in boxes and q not in came:
                came[q] = (p, key)
                todo.append(q)
    return came


def _alive(lv: Level) -> set:
    """Where a box can stand and still come to a mark, pulled back from there."""
    good = set()
    for m in lv.marks:
        todo, seen = [m], {m}
        while todo:
            x, y = todo.pop()
            for dx, dy in WAYS.values():
                p, behind = (x - dx, y - dy), (x - 2 * dx, y - 2 * dy)
                if p in lv.floor and behind in lv.floor and p not in seen:
                    seen.add(p)
                    todo.append(p)
        good |= seen
    return good


def solve(lv: Level, seconds: float = 6.0) -> list[str] | None:
    """The keys that bring every box onto a mark, or None: there is no way, or
    it was not found in the time."""
    if not lv.boxes or len(lv.boxes) > len(lv.marks):
        return None
    alive, ends = _alive(lv), time.monotonic() + seconds
    if not lv.boxes <= alive:
        return None
    guess = lambda boxes: sum(min(abs(x - a) + abs(y - c) for a, c in lv.marks) for x, y in boxes)  # noqa: E731
    first = (lv.boxes, min(_reach(lv.player, lv.floor, lv.boxes)))
    todo, seen, tie = [(guess(lv.boxes), 0, 0, lv.boxes, lv.player, None)], {first}, 0
    while todo:
        _, pushes, _, boxes, me, trail = heapq.heappop(todo)
        if boxes <= lv.marks:
            out: list[str] = []
            while trail is not None:
                keys, trail = trail
                out[:0] = keys
            return out
        tie += 1
        if tie % 200 == 0 and time.monotonic() > ends:
            return None
        came = _reach(me, lv.floor, boxes)
        for box in boxes:
            for key, (dx, dy) in WAYS.items():
                stand, to = (box[0] - dx, box[1] - dy), (box[0] + dx, box[1] + dy)
                if stand not in came or to not in alive or to in boxes:
                    continue
                now = (boxes - {box}) | {to}
                if _stuck(to, now, lv):
                    continue
                state = (now, min(_reach(box, lv.floor, now)))
                if state in seen:
                    continue
                seen.add(state)
                walk, p = [key], stand
                while came[p] is not None:
                    p, k = came[p]
                    walk.insert(0, k)
                heapq.heappush(todo, (pushes + 1 + guess(now), pushes + 1, len(seen), now, box, (walk, trail)))
    return None


def _stuck(p, boxes, lv: Level) -> bool:
    """Four that lock each other: none of them moves again."""
    for dx in (0, -1):
        for dy in (0, -1):
            four = [(p[0] + dx + i, p[1] + dy + j) for i in (0, 1) for j in (0, 1)]
            if all(q in boxes or q not in lv.floor for q in four) and any(q in boxes and q not in lv.marks for q in four):
                return True
    return False


def after(lv: Level, keys: list[str]) -> Level:
    """How it stands when these keys were pressed."""
    me, boxes = lv.player, set(lv.boxes)
    for k in keys:
        dx, dy = WAYS[k]
        to, beyond = (me[0] + dx, me[1] + dy), (me[0] + 2 * dx, me[1] + 2 * dy)
        if to not in lv.floor or to in boxes and (beyond not in lv.floor or beyond in boxes):
            continue
        if to in boxes:
            boxes.remove(to)
            boxes.add(beyond)
        me = to
    return Level(lv.floor, lv.marks, frozenset(boxes), me)
