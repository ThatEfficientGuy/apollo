"""He solves a puzzle of boxes by looking at it (server/puzzle.py and
playing.py): the user's dream, "he plays Steam games", first step."""

import asyncio
import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace as N

import pytest
from PIL import Image, ImageDraw

from freefall.server import godot, playing, puzzle
from freefall.server import windows_tasks as tasks

LEVELS = [
    ["#######", "#     #", "# @$. #", "#     #", "#######"],
    ["########", "#  .   #", "# $ #  #", "#  @$ .#", "#      #", "########"],
    ["  #####  ", "###   ###", "#.@$  . #", "### $ ###", "  #   #  ", "  #$ .#  ", "  #   #  ", "  #####  "],
]
LOOKS = {
    "warm": ("#20242E", "#D9C9A3", "#6B4A3A", "#C98A2B", "#D23B3B", "#2F7DE0", 70),
    "dark": ("#0F1115", "#2B2F3A", "#5C6B8A", "#8FD14F", "#F2C14E", "#FF5DA2", 48),
    "green": ("#88AA77", "#A9CC94", "#4E6B3E", "#8B5A2B", "#FFFFFF", "#222222", 37),
    "full boxes": ("#000000", "#C0C0C0", "#803020", "#E0A030", "#208020", "#3030C0", 56),
}


class Boxes:
    """The game itself, drawn like one."""

    def __init__(self, look="warm", levels=LEVELS, turns=False, lost=(), at_once=False):
        self.look, self.levels, self.turns, self.lost, self.at_once, self.pressed = look, levels, turns, set(lost), at_once, []
        self.n, self.won, self.way = 0, False, "down"
        self.start()

    def start(self):
        rows = self.levels[self.n]
        find = lambda c: {(x, y) for y, r in enumerate(rows) for x, k in enumerate(r) if k in c}  # noqa: E731
        self.walls, self.boxes, self.marks, self.me, self.waits = find("#"), find("$*"), find(".*+"), next(iter(find("@+"))), 0

    def key(self, k):
        self.pressed.append(k)
        if len(self.pressed) in self.lost or self.won or self.solved:
            return
        if k == "r":
            return self.start()
        dx, dy = puzzle.WAYS[k]
        self.way = k
        to, on = (self.me[0] + dx, self.me[1] + dy), (self.me[0] + 2 * dx, self.me[1] + 2 * dy)
        if to in self.walls or to in self.boxes and (on in self.walls or on in self.boxes):
            return
        if to in self.boxes:
            self.boxes = self.boxes - {to} | {on}
        self.me = to
        if self.solved and self.at_once:
            self.next()

    @property
    def solved(self):
        return self.boxes <= self.marks

    def next(self):
        if self.n + 1 < len(self.levels):
            self.n += 1
            self.start()
        else:
            self.won = True

    def frame(self):
        if self.solved and not self.won:
            self.waits += 1
            if self.waits > 4:
                self.next()
        back, floor, wall, box, dot, me, s = LOOKS[self.look]
        im = Image.new("RGB", (800, 620), back)
        d = ImageDraw.Draw(im)
        d.text((12, 8), f"Level {self.n + 1}   Moves {len(self.pressed)}", fill="white")
        if not self.won:
            rows = self.levels[self.n]
            ox, oy = (800 - len(rows[0]) * s) // 2, (620 - len(rows) * s) // 2 + 10
            for y, r in enumerate(rows):
                for x, c in enumerate(r):
                    p, x0, y0 = (x, y), ox + x * s, oy + y * s
                    if c == " " and (not any(q in self.walls for q in ((i, y) for i in range(x))) or not any((i, y) in self.walls for i in range(x, len(r))) or not any((x, j) in self.walls for j in range(y))):
                        continue
                    whole = (x0, y0, x0 + s - 1, y0 + s - 1)
                    if p in self.walls:
                        d.rectangle(whole, fill=wall)
                        d.line((x0, y0 + s // 2, x0 + s, y0 + s // 2), fill=back, width=2)
                        continue
                    d.rectangle(whole, fill=floor)
                    if p in self.marks:
                        d.ellipse((x0 + s * 0.35, y0 + s * 0.35, x0 + s * 0.65, y0 + s * 0.65), fill=dot)
                    if p in self.boxes:
                        g = 0 if self.look == "full boxes" else s * 0.1
                        d.rectangle((x0 + g, y0 + g, x0 + s - 1 - g, y0 + s - 1 - g), fill=box if p not in self.marks else "#F0E0B0", outline="black", width=3)
                        d.line((x0 + g, y0 + g, x0 + s - g, y0 + s - g), fill="black", width=3)
                    if p == self.me:
                        d.ellipse((x0 + s * 0.15, y0 + s * 0.12, x0 + s * 0.85, y0 + s * 0.88), fill=me)
                        ex, ey = puzzle.WAYS[self.way] if self.turns else (0, -1)
                        d.ellipse((x0 + s * (0.42 + ex * 0.2), y0 + s * (0.42 + ey * 0.2), x0 + s * (0.58 + ex * 0.2), y0 + s * (0.58 + ey * 0.2)), fill="white")
        out = BytesIO()
        im.save(out, "JPEG", quality=80)
        return N(jpeg=out.getvalue())


def plays(monkeypatch, folder, game, text, script="KEY_LEFT KEY_RIGHT KEY_UP KEY_DOWN KEY_R"):
    (folder / "game.gd").write_text(script, "utf-8")
    down = []

    async def raw(lines):
        for x in lines:
            verb, _, what = x.partition(" ")
            if verb == "hold":
                assert not down, "two keys at once"
                down.append(what)
                game.key(what)
            elif verb == "release":
                down.remove(what)

    async def ask(where, request, most=20.0, **more):
        return {"playing": True, "nodes": [], "selected": []} if request == "look" else {"new": [], "done": []}

    monkeypatch.setattr(godot, "ask", ask)
    monkeypatch.setattr(godot, "link", lambda: folder)
    monkeypatch.setattr(tasks, "check", lambda s: None)
    monkeypatch.setattr(playing, "places", lambda: [{"hwnd": 5, "inside": False, "rect": (0, 0, 800, 620), "focus": True}])
    session = N(platform="windows", owner=True, front_app=lambda: "godot.windows.opt.tools.64", stopping=False, ring=N(newest=game.frame), emit=None)
    intent = godot.read(session, text)
    assert intent is not None
    said = asyncio.run(godot.run(session, N(raw=raw, timings=[], gate=N(held=set())), intent))
    assert not down
    return said


@pytest.mark.parametrize("look", LOOKS)
def test_he_reads_a_level_from_its_picture(look):
    for n, rows in enumerate(LEVELS):
        g = Boxes(look)
        g.n = n
        g.start()
        b = puzzle.read(Image.open(BytesIO(g.frame().jpeg)))
        assert b is not None and abs(b.size - LOOKS[look][-1]) < 1.6
        found = [puzzle.level(b, r) for r, _ in puzzle.roles(b)]
        assert any(lv.boxes == g.boxes and lv.marks == g.marks and lv.player == g.me for lv in found), (look, n, len(found))


def test_the_shortest_pushes_and_no_way():
    g = Boxes()
    lv = lambda rows: puzzle.Level(frozenset((x, y) for y, r in enumerate(rows) for x, c in enumerate(r) if c != "#"), *(frozenset((x, y) for y, r in enumerate(rows) for x, c in enumerate(r) if c in s) for s in (".*+", "$*")), next((x, y) for y, r in enumerate(rows) for x, c in enumerate(r) if c in "@+"))  # noqa: E731
    assert puzzle.solve(lv(LEVELS[0])) == ["right"]
    for rows in LEVELS:
        at = lv(rows)
        end = puzzle.after(at, puzzle.solve(at))
        assert end.boxes <= end.marks
    assert puzzle.solve(lv(["#####", "#$  #", "# @.#", "#####"])) is None  # in the corner for good
    assert g.me == (2, 2)


@pytest.mark.parametrize("look", LOOKS)
def test_he_plays_three_levels(monkeypatch, tmp_path, look):
    g = Boxes(look)
    said = plays(monkeypatch, tmp_path, g, "solve all the levels")
    assert g.won and said.startswith("I solved 3 levels, with ") and len(g.pressed) < 60


def test_only_the_level_he_was_asked_for(monkeypatch, tmp_path):
    g = Boxes()
    said = plays(monkeypatch, tmp_path, g, "solve this level for me")
    assert said == "I solved 1 level, with 1 move." and g.n == 0 and g.solved


@pytest.mark.parametrize("more", [{"turns": True}, {"lost": (4, 9, 17)}, {"at_once": True}])
def test_what_is_different_in_other_games(monkeypatch, tmp_path, more):
    """The player turns round, a key is lost, the next level is there at once."""
    g = Boxes(**more)
    said = plays(monkeypatch, tmp_path, g, "finish the game")
    assert g.won, said


def test_what_is_no_such_puzzle_is_not_touched(monkeypatch, tmp_path):
    g = Boxes()
    g.won = True
    said = plays(monkeypatch, tmp_path, g, "solve this level")
    assert "I pressed nothing" in said and not g.pressed


@pytest.mark.parametrize("said, does", [
    ("Solve this level.", {"solve": 1}), ("Can you solve the puzzle for me?", {"solve": 1}), ("solve the next three levels", {"solve": 3}), ("Okay, solve all the levels.", {"solve": 99}), ("Beat this level.", {"solve": 1, "play": 10.0}),
    ("finish the game", {"solve": 99, "play": 10.0}), ("résous ce niveau", {"solve": 1}), ("Finis le jeu pour moi", {"solve": 99, "play": 10.0}), ("push all the boxes onto the dots", {"solve": 1}), ("pousse les caisses sur les cibles", {"solve": 1}),
    ("play it for me", {"play": 10.0}), ("play my turn", {"turns": 1, "play": 10.0}), ("Win this fight.", {"turns": 60, "play": 10.0}), ("beat the boss for me", {"turns": 60, "play": 10.0}), ("joue mon tour", {"turns": 1, "play": 10.0}), ("gagne le combat", {"turns": 60, "play": 10.0}),
])  # fmt: skip
def test_how_it_is_asked(said, does):
    assert playing.wants(said)[0] == [does]


def test_what_is_something_else():
    assert all(playing.wants(t) is None or "solve" not in playing.wants(t)[0][0] for t in ("do it", "finish it later", "solve this equation", "move the box to the left", "put a box on the floor", "make a new level"))
    assert json.dumps(playing.wants("solve this level")[0])


def test_the_real_window_of_godot():
    """The first try for real, 2026-12-24: read as tiles of half the size, and
    "I can't make one out here"."""
    b = puzzle.read(Image.open(Path(__file__).parent / "pictures/boxes_in_godot.jpg"))
    lv = puzzle.level(b, puzzle.roles(b)[0][0])
    assert (lv.player, set(lv.boxes), set(lv.marks)) == ((2, 2), {(3, 2)}, {(4, 2)}) and 79 < b.size < 81
