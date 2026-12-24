"""He plays the game that runs (server/playing.py). The user asked nine times
in one test (2026-12-23), and was told to press the keys himself."""

import asyncio
import json
from io import BytesIO
from types import SimpleNamespace as N

import pytest
from PIL import Image

from freefall.instant import InstantError
from freefall.server import godot, playing
from freefall.server import windows_tasks as tasks


def short(found):
    if found is None:
        return None
    return " ".join("+".join([*s.get("hold", []), *([s["tap"]] if s.get("tap") else [])]) if "play" not in s else "play" for s in found[0])


@pytest.mark.parametrize("said, does", [
    ("Now I want you to play the game.", "play"), ("Do not restart the game, move the character.", "right left"), ("And then understand how that character works, then move the character on the screen.", "right left"), ("Move it to the left.", "left"), ("Okay, use the arrow key.", "right left"),
    ("And left arrow key to move the character.", "left"), ("Alright, move the character now.", "right left"), ("move to the left", "left"), ("jump", "jump"), ("jump over it", "right+jump"), ("use the arrow keys", "right left"), ("play it for me", "play"), ("go right for two seconds and jump", "right jump"),
    ("walk to the right", "right"), ("go left", "left"), ("left", "left"), ("a bit to the right", None), ("go a bit to the right", "right"), ("jump to the right", "right+jump"), ("jump twice", "jump jump"), ("press the right arrow", "right"), ("hold the left arrow key for 3 seconds", "left"), ("make him jump", "jump"), ("keep going right", "right"),
    ("play the game for twenty seconds", "play"), ("shoot", "shoot"), ("run right then jump then go left", "right jump left"), ("move the character with the arrow keys", "right left"), ("make it move", "right left"), ("go up", "up"),
    ("va à gauche", "left"), ("saute", "jump"), ("bouge le personnage", "right left"), ("joue au jeu", "play"), ("utilise les flèches", "right left"), ("déplace-le à droite", "right"), ("va à droite et saute", "right jump"), ("appuie sur la flèche gauche", "left"), ("avance vers la droite pendant deux secondes", "right"),
])  # fmt: skip
def test_what_he_does_with_the_keys(said, does):
    assert short(playing.wants(said)) == does


@pytest.mark.parametrize("said", [
    "make the player faster", "add a coin to the left of the player", "make the player jump higher", "move the player 100 pixels to the left", "let the player double jump", "make the player move with the arrow keys when I press shift", "the player should jump", "open the left panel", "what does the left arrow do", "why does it not move",
    "write a script so that the player can jump", "play some music", "play a song", "make the ground green", "move the coin up in the scene", "save", "stop the game", "start the game", "delete the player", "go to the left tab of the settings window please",
])  # fmt: skip
def test_what_is_for_the_scene_or_something_else(said):
    assert playing.wants(said) is None


def test_how_long_he_holds_them():
    s = lambda t: playing.wants(t)[0][0]["s"]  # noqa: E731
    assert (s("go right for two seconds"), s("go a bit to the left"), s("hold the left arrow for 90 seconds"), s("va à droite pendant 3 secondes")) == (2.0, 0.4, 30.0, 3.0)


PROJECT = """config_version=5
[application]
config/name="Own keys"
[input]
walk_left={
"deadzone": 0.2,
"events": [Object(InputEventKey,"resource_local_to_scene":false,"device":-1,"keycode":0,"physical_keycode":81,"key_label":0,"unicode":113)
]
}
walk_right={
"deadzone": 0.2,
"events": [Object(InputEventKey,"keycode":68,"physical_keycode":0)
]
}
hop={
"events": [Object(InputEventKey,"keycode":4194320,"physical_keycode":0)
]
}
[rendering]
"""


def test_the_keys_come_from_the_project_and_its_scripts():
    mine = 'func _process(d):\n\tvar way = Input.get_axis("walk_left", "walk_right")\n\tif Input.is_action_just_pressed("jump"): pass'
    assert playing.keys_of(PROJECT, [mine]) == {"left": "q", "right": "d"}  # "jump" is no action of this project
    built_in = 'var way := Input.get_axis("ui_left", "ui_right")\nif Input.is_action_just_pressed("ui_accept"): jump()'
    assert playing.keys_of("", [built_in]) == {"left": "left", "right": "right", "jump": "space"}
    raw = "if Input.is_physical_key_pressed(KEY_A): way = -1\nif Input.is_key_pressed(KEY_D): way = 1\nif event.keycode == KEY_SPACE: hop()"
    assert playing.keys_of("", [raw]) == {"left": "a", "right": "d", "jump": "space"}
    assert playing.keys_of("", [])["left"] == "left"


def test_a_key_that_goes_down_comes_up_again():
    keys = {"left": "left", "right": "right", "jump": "space"}
    for said in ("go left", "jump over it", "jump", "use the arrow keys", "run right then jump then go left"):
        down = []
        for line in [x for s in playing.wants(said)[0] for x in playing.lines(s, keys)]:
            verb, what = line.split()
            down.append(what) if verb == "hold" else down.remove(what) if verb == "release" else None
        assert not down
    assert playing.lines({"hold": ["right"], "tap": "jump", "s": 0.9}, keys) == ["hold space", "wait 140", "release space", "hold right", "wait 760", "release right"]
    both = playing.lines({"hold": ["up", "right"], "s": 0.5}, {"up": "w", "right": "d"})
    assert both == ["hold w", "wait 120", "release w", "hold d", "wait 120", "release d"] * 2 and playing.lines({"hold": ["up", "right"], "s": 0.5}, {"up": "up", "right": "right"})[:2] == ["hold up", "hold right"]


def _frame(x):
    im = Image.new("RGB", (480, 270), "black")
    im.paste("white", (x, 100, x + 30, 130))
    out = BytesIO()
    im.save(out, "JPEG")
    return N(jpeg=out.getvalue())


class Game:
    """A game of the project at `folder`; `works`: something moves in it."""

    def __init__(self, monkeypatch, folder, playing_now=True, works=True, rows=None):
        self.sent, self.ops, self.x, self.on, self.clis = [], [], 10, playing_now, []
        (folder / "scripts").mkdir()
        (folder / "scripts/player.gd").write_text('var way := Input.get_axis("ui_left", "ui_right")\nif Input.is_action_just_pressed("ui_accept"): pass', "utf-8")
        self.rows = rows if rows is not None else [{"processName": "godot.windows.opt.tools.64", "title": "main.tscn - Cat - Godot Engine", "id": "00000000-0000-0000-0000-0000000000ee", "hasFocus": True}, {"processName": "godot.windows.opt.tools.64", "title": "Cat (DEBUG)", "id": "00000000-0000-0000-0000-0000000000aa", "hasFocus": False}]

        async def ask(where, request, most=20.0, **more):
            if request == "do":
                self.ops += [o["do"] for o in more["ops"]]
                self.on = self.on or "run" in self.ops
                return {"new": [], "done": []}
            return {"look": {"playing": self.on, "nodes": [], "selected": []}, "log": {"log": "", "playing": self.on, "old": 1e9}}.get(request, {})

        async def windows():
            return self.rows

        async def cli(*a):
            self.clis.append(a)
            self.there = [{**g, "focus": True} for g in self.there]
            return {}

        async def raw(lines):
            self.sent += lines
            if lines[0].startswith("click"):
                self.there = [{**g, "focus": True} for g in self.there]
            else:
                assert self.there[0]["focus"], "a key into the editor"
                self.x += 60 * works

        monkeypatch.setattr(godot, "ask", ask)
        monkeypatch.setattr(godot, "link", lambda: folder)
        monkeypatch.setattr(tasks, "windows", windows)
        self.there = [{"hwnd": 5, "inside": False, "rect": (0, 0, 480, 270), "focus": False}]
        monkeypatch.setattr(playing, "places", lambda: self.there)
        monkeypatch.setattr(tasks, "cli", cli)
        monkeypatch.setattr(tasks, "check", lambda s: None)
        self.session = N(platform="windows", owner=True, front_app=lambda: "godot.windows.opt.tools.64", stopping=False, ring=N(newest=lambda: _frame(self.x)), emit=None)
        self.b = N(raw=raw, timings=[], gate=N(held=set()))

    def say(self, text):
        intent = godot.read(self.session, text)
        assert intent is not None
        return asyncio.run(godot.run(self.session, self.b, intent))


def test_he_moves_the_character_in_the_games_own_window(monkeypatch, tmp_path):
    g = Game(monkeypatch, tmp_path)
    assert g.say("Move it to the left.") == "I went to the left."
    assert g.sent == ["hold left", "wait 1000", "release left"] and g.clis[-1] == ("command", "focus", "--container-id", "00000000-0000-0000-0000-0000000000aa") and not g.ops


def test_nothing_moves_and_he_says_so(monkeypatch, tmp_path):
    assert "nothing move" in Game(monkeypatch, tmp_path, works=False).say("jump")


def test_he_starts_the_game_first_only_when_it_is_meant(monkeypatch, tmp_path):
    g = Game(monkeypatch, tmp_path, playing_now=False)
    g.say("play it for me")
    assert g.ops == ["run"] and any(x.startswith("hold") for x in g.sent)


def test_play_the_game_starts_it_and_only_then_plays(monkeypatch, tmp_path):
    g = Game(monkeypatch, tmp_path, playing_now=False)
    assert g.say("Play the game.") == "The game runs." and not g.sent
    assert g.say("Now I want you to play the game.").startswith("I ") and g.sent


def test_a_game_inside_the_editor_is_clicked_first(monkeypatch, tmp_path):
    g = Game(monkeypatch, tmp_path)
    g.there[0] |= {"inside": True}
    assert g.say("go left") == "I went to the left." and g.sent[0] == "click 240 135"


def test_what_moves_by_itself_is_not_his_doing(monkeypatch, tmp_path):
    """The moving wallpaper behind a game that was not to be seen: "I went to
    the left", said for real on 2026-12-24."""
    g = Game(monkeypatch, tmp_path, works=False)
    at = iter(range(10, 4000, 35))
    g.session.ring = N(newest=lambda: _frame(next(at) % 400))
    said = g.say("go left")
    assert "can't tell" in said and "went" not in said and "hold left" in g.sent


def test_a_little_that_moves_by_itself_hides_nothing(monkeypatch, tmp_path):
    g = Game(monkeypatch, tmp_path)
    turn = iter(range(10**6))

    def newest():  # a coin that blinks in the corner
        im = Image.open(BytesIO(_frame(g.x).jpeg))
        im.paste("white" if next(turn) % 2 else "black", (450, 5, 458, 13))
        out = BytesIO()
        im.save(out, "JPEG", quality=95)
        return N(jpeg=out.getvalue())

    g.session.ring = N(newest=newest)
    assert g.say("go left") == "I went to the left."


def test_no_window_of_the_game_and_no_key(monkeypatch, tmp_path):
    g = Game(monkeypatch, tmp_path)
    g.there = []
    with pytest.raises(InstantError, match="pressed nothing"):
        g.say("go left")
    assert not g.sent


def test_only_the_game_itself_is_looked_at():
    """The user's moving wallpaper beside it counted as "it moved" (tried for real, 2026-12-24)."""
    a, b = _frame(10), _frame(300)
    assert playing.moved(a, b) > 0.005
    assert playing.moved(playing.part(a, (0, 150, 480, 270)), playing.part(b, (0, 150, 480, 270))) == 0


def test_the_keys_of_a_game_pass_and_nothing_else_does():
    from freefall.commands import parse_line
    from freefall.server.dispatch import WireGate

    gate = WireGate.__new__(WireGate)
    gate.ours, gate.held, gate.play_keys = "", set(), playing.PLAIN
    gate.s = N(state={})
    allowed = lambda line, held=(): WireGate.fast_allow(gate, parse_line(line), held)  # noqa: E731
    gate.fast_path, gate.mode = False, "local"
    assert allowed("hold space") and allowed("release right")
    assert not allowed("hold enter") and not allowed("hold control") and not allowed("press right") and not allowed("hold space", ("control",)) and not allowed("click 5 5") and not allowed("hold space", ("right",))
    gate.play_keys = frozenset()
    assert not allowed("hold space")


def test_a_key_that_was_refused_is_not_told_as_pressed(monkeypatch, tmp_path):
    g = Game(monkeypatch, tmp_path)
    raw = g.b.raw

    async def refused(lines):
        await raw(lines)
        g.b.timings.append(N(extra={"verdict": "deny"}))

    g.b.raw = refused
    with pytest.raises(InstantError, match="did not do that"):
        g.say("jump")


def test_a_key_the_game_does_not_have(monkeypatch, tmp_path):
    with pytest.raises(InstantError, match="no key for “shoot”"):
        Game(monkeypatch, tmp_path).say("shoot")


def test_while_nothing_runs_the_scene_is_meant(monkeypatch, tmp_path):
    g = Game(monkeypatch, tmp_path, playing_now=False)
    keys = godot.read(g.session, "move the player to the left").keys
    assert keys[0] != "play" or json.loads(keys[2]), keys


def test_the_next_key_waits_until_the_one_before_is_told_as_up(monkeypatch, tmp_path):
    """"Go right and jump": the app told Right as down a moment after it was
    up, and Space was refused as a pair (the real Godot, 2026-12-24)."""
    g = Game(monkeypatch, tmp_path)
    raw, late = g.b.raw, []

    async def keys(lines):
        assert not late, "a second key while the first is told as down"
        await raw(lines)
        if "hold right" in lines:
            late.extend(["right"] * 4)

    g.b.raw = keys
    g.b.gate = N(held=set(), reported_held=lambda: {late.pop()} if late else set())
    g.say("go right and jump")
    assert "hold right" in g.sent and "hold space" in g.sent
