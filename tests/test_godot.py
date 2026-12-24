"""Godot by voice (server/godot.py, server/pieces.py)."""

import asyncio
import functools
import json
import re
from types import SimpleNamespace

import pytest

from freefall.instant import InstantError
from freefall.server import godot, pieces


def waits(f):
    @functools.wraps(f)
    def run(*a, **k):
        return asyncio.run(f(*a, **k))

    return run


def does(text):
    how = godot.understood(text)
    return json.loads(how[1]) if how and how[0] == "do" else how


# ------------------------------------------------------------- the ready-made pieces


def test_every_piece_can_be_read_and_its_files_are_there():
    for names, kind, body in pieces._all():
        t = pieces.tree(body)
        assert t["type"] and t["name"], names
        for file, text in pieces.files(t).items():
            assert text.startswith("<svg") if file.endswith(".svg") else re.search(r"^extends ", text, re.M), file
        assert kind in ("2d", "3d", "ui", "back", "child", "scene", "on"), names


def test_a_name_means_one_piece():
    for space in ("2d", "3d"):
        seen = {}
        for names, kind, _ in pieces._all():
            if pieces._fits(kind, space, names[0]):
                for n in names:
                    assert seen.setdefault(n, names[0]) == names[0], n


def test_a_line_becomes_what_the_helper_builds():
    n = pieces.node('Label Words; text "a; b"; font_size 40; color #FF0000; position 10 -4; unique; texture {new Gradient; colors PackedColorArray(1, 2)}')
    assert n["props"]["text"] == "=a; b"
    assert n["props"]["theme_override_font_sizes/font_size"] == 40
    assert n["props"]["color"] == "Color(1, 0, 0, 1)" and n["props"]["position"] == "Vector2(10, -4)"
    assert n["props"]["unique_name_in_owner"] == "true"
    assert n["props"]["texture"] == {"new": "Gradient", "colors": "PackedColorArray(1, 2)"}


def test_the_games_use_only_pieces_that_there_are():
    for name, text in godot._games().items():
        space = "3d" if name == "3d world" else "2d"
        for line, _ in godot.script_lines(text):
            verb, _, rest = line.partition(" ")
            assert verb in ("add", "node", "root", "say", "script"), line
            if verb == "add":
                assert godot.what(rest.split(";")[0], space), line
            if m := re.search(r"script (\w+\.gd)", line):
                assert (pieces.HOME / "parts" / m[1]).exists()
    assert set(godot._GAMES) == set(godot._games())


# ----------------------------------------------------------------- what is meant


@pytest.mark.parametrize(
    "said, thing, count",
    [
        ("add a player", "player", 1),
        ("add a square that moves with the arrows", "square that moves", 1),
        ("make a square that I can move with the arrow keys", "square that moves", 1),
        ("add a player that can jump", "platform player", 1),
        ("add an enemy that chases the player", "enemy", 1),
        ("add five coins", "coin", 5),
        ("ajoute trois pièces", "coin", 3),
        ("ajoute un joueur qui saute", "platform player", 1),
        ("ajoute un carré qui bouge avec les flèches", "square that moves", 1),
        ("add another enemy", "enemy", 1),
        ("add a camera that follows the player", "camera that follows the player", 1),
        ("add a health bar", "health", 1),
        ("add rain", "rain", 1),
        ("add a boss", "boss", 1),
        ("ajoute un joueur de plateforme", "platform player", 1),
        ("ajoute de l'eau", "water", 1),
        ("ajoute la pluie", "rain", 1),
        ("ajoute une caméra qui suit le joueur", "camera that follows the player", 1),
        ("mets un feu de camp", "fire", 1),
        ("ajoute deux diamants", "gem", 2),
    ],
)
def test_pieces_by_name(said, thing, count):
    (op,) = does(said)
    assert op["do"] == "add" and godot.what(op["thing"], "2d") == ("piece", thing) and op["count"] == count


@pytest.mark.parametrize("said, kind", [("add a sprite", "Sprite2D"), ("add a Sprite2D", "Sprite2D"), ("add a rigid body 2D", "RigidBody2D"), ("add a timer", "Timer"), ("add a button that says start", "Button")])
def test_plain_nodes(said, kind):
    assert godot.what(does(said)[0]["thing"], "2d") == ("class", kind)


def test_where_and_how_it_is_to_be():
    (op,) = does("add a red platform called Bridge next to the player")
    assert (op["name"], op["beside"], op["side"], op["color"]) == ("Bridge", "the player", "right", "#D92B2B")
    assert does("add a big enemy in the top right corner")[0]["spot"] == [0.9, 0.12]
    assert does("add a tree at 200 300")[0]["at"] == [200, 300]
    assert does("add a collision shape under the player")[0]["under"] == "the player"
    assert [o["thing"] for o in does("add a ground, a platform player and five coins")] == ["ground", "platform player", "coins"]


@pytest.mark.parametrize(
    "said, op",
    [
        ("run the game", {"do": "run", "scene": ""}),
        ("lance le jeu", {"do": "run", "scene": ""}),
        ("stop the game", {"do": "stop"}),
        ("make a platformer", {"do": "game", "game": "platformer"}),
        ("make me a simple pong game", {"do": "game", "game": "pong"}),
        ("fais un jeu de plateforme", {"do": "game", "game": "platformer"}),
        ("create a new 3D scene called Cave", {"do": "scene", "space": "3d", "name": "Cave"}),
        ("rename the player to Hero", {"do": "rename", "who": "the player", "name": "Hero"}),
        ("make the player faster", {"do": "numbers", "who": "the player", "props": ["speed"], "by": 1.5}),
        ("mets le joueur plus vite", {"do": "numbers", "who": "le joueur", "props": ["speed"], "by": 1.5}),
        ("fais sauter le joueur plus haut", {"do": "numbers", "who": "le joueur", "props": ["jump"], "by": 1.25}),
        ("set the player's jump to 700", {"do": "number", "who": "player", "name": "jump", "value": "700"}),
        ("let the player double jump", {"do": "number", "who": "the player", "name": "jumps", "value": "2"}),
        ("change the color of the enemy to green", {"do": "color", "who": "the enemy", "color": "#2E9E44"}),
        ("put the coin on the platform", {"do": "place", "who": "the coin", "beside": "the platform", "side": "on"}),
        ("make the player dash when I press shift", {"do": "ability", "name": "dash", "who": "the player", "key": "shift"}),
        ("when I press F the player dashes", {"do": "ability", "name": "dash", "who": "the player", "key": "f"}),
        ("make the coins fly to the player", {"do": "ability", "name": "magnet", "who": "the player"}),
        ("make the enemies shoot", {"do": "ability", "name": "enemy gun", "who": "the enemies"}),
        ("the player can't leave the screen", {"do": "ability", "name": "stay on screen", "who": "the player"}),
        ("fais tourner la pièce", {"do": "ability", "name": "spin", "who": "la pièce"}),
    ],
)
def test_changes(said, op):
    assert does(said) == [op]


@pytest.mark.parametrize("said", ["when I press E the player gets big", "make the enemy explode into three small ones", "the enemy should need five hits to die", "fix it", "fix the error", "show a message at the beginning that says find the coins", "every 5 seconds a coin appears"])
def test_the_rest_is_for_the_model(said):
    assert godot.understood(said) == ("plan",)


@pytest.mark.parametrize(
    "said",
    ["open Discord", "what time is it", "play music on Spotify", "scroll down", "close Godot", "maximize the window", "make the window bigger", "go to workspace 3", "turn the volume down", "take a screenshot", "write down buy milk",
     "improve this prompt", "click on Project", "what do you see", "open the file menu", "send a message to Tom", "I should call my mother", "I need to go", "the music is too loud", "never mind", "stop"],
)  # fmt: skip
def test_not_for_the_scene(said):
    assert godot.understood(said) is None


def test_projects_by_name():
    assert godot._NEW.match("create a new Godot project called Space Game")["n"] == "Space Game"
    assert godot._NEW.match("new project called Cat Run")["n"] == "Cat Run"
    assert godot._OPEN.match("open the project Space Game")["a"] == "Space Game"
    assert godot._OPEN.match("open Space Game in Godot")["on"]
    assert not godot._NEW.match("make a platformer")


# ------------------------------------------------------------------ in the scene


def row(path, kind, at=None, size=None, **more):
    return {"path": path, "name": path.rsplit("/", 1)[-1], "type": kind, "parent": "" if path == "." else path.rsplit("/", 1)[0] if "/" in path else ".", "script": "", **({"at": at} if at else {}), **({"size": size} if size else {}), **more}


def scene(*rows, **more):
    return {"nodes": [{**row(".", "Node2D"), "name": "Main"}, *rows], "selected": [], "playing": False, "scene": "res://main.tscn", "scenes": ["res://main.tscn", "res://level_2.tscn"], "scripts": [], "main": "", "view": [1152, 648], **more}


PLAYER = row("Player", "CharacterBody2D", [100, 100], [56, 64], script="res://scripts/top_down.gd", groups=["player"])
COINS = [row(n, "Area2D", [200 + i * 50, 100], [36, 36], groups=["coin"]) for i, n in enumerate(("Coin", "Coin2", "Coin3"))]


def test_who_is_meant():
    look = scene(PLAYER, row("Player/Picture", "Sprite2D"), *COINS, row("RedBox", "ColorRect"))
    godot._last.clear()
    assert godot.resolve("the player", look) == ["Player"]
    assert godot.resolve("le joueur", look) == ["Player"]
    assert godot.resolve("all coins", look) == ["Coin", "Coin2", "Coin3"]
    assert godot.resolve("the coins", look) == ["Coin", "Coin2", "Coin3"]
    assert godot.resolve("the last coin", look) == ["Coin3"]
    assert godot.resolve("the red box", look) == ["RedBox"]
    with pytest.raises(InstantError, match="click on it"):
        godot.resolve("it", look)
    godot._last[:] = ["Coin2"]
    assert godot.resolve("it", look) == ["Coin2"]
    assert godot.resolve("the coin", look) == ["Coin"]  # its whole name
    with pytest.raises(InstantError, match="I don't see “dragon”.*Player"):
        godot.resolve("the dragon", look)


class Helper:
    """Plays the editor: keeps what it is asked."""

    def __init__(self, look, answers=None):
        self.look, self.asked, self.answers = look, [], answers or {}

    async def ask(self, folder, request, most=20.0, **more):
        self.asked.append((request, more))
        if request == "look":
            return self.look
        if request in self.answers:
            a = self.answers[request]
            return a(more) if callable(a) else a
        if request == "do":
            done, new = [], []
            for op in more["ops"]:
                if op["do"] == "files":
                    done.append({"names": {f: "res://" + f for f in op["files"]}})
                elif op["do"] == "tree":
                    n = ("" if op.get("under", ".") == "." else op["under"] + "/") + op["tree"]["name"]
                    new.append(n)
                    kind = op["tree"]["type"]
                    self.look["nodes"].append(row(n, kind, groups=op["tree"].get("groups", []), script=op["tree"].get("script", "")))
                    done.append({"path": n})
                elif op["do"] == "scene":
                    done.append({"path": op["path"]})
                elif op["do"] == "set":
                    done.append({"now": dict.fromkeys(op.get("props", {}), "450")})
                else:
                    done.append({})
            return {"new": new, "done": done}
        return {}

    def ops(self, kind):
        return [op for r, more in self.asked if r == "do" for op in more["ops"] if op["do"] == kind]


@pytest.fixture
def helper(monkeypatch):
    def make(look, **answers):
        h = Helper(look, answers)
        monkeypatch.setattr(godot, "ask", h.ask)
        godot._last.clear()
        return h

    return make


async def say(text, look):
    return [await godot._one(None, op, "t", look) for op in does(text)]


@waits
async def test_a_piece_brings_its_files(helper):
    h = helper(scene())
    assert await say("add a red player at 200 300", h.look) == ["Added a player. It moves with the arrows."]
    files = h.ops("files")[0]["files"]
    assert set(files) == {"scripts/top_down.gd", "art/player_d92b2b.svg"} and "#D92B2B" in files["art/player_d92b2b.svg"]
    (tree,) = h.ops("tree")
    assert tree["at"] == [200, 300] and tree["tree"]["script"] == "res://scripts/top_down.gd"
    assert tree["tree"]["nodes"][0]["props"]["texture"] == "res://art/player_d92b2b.svg"


@waits
async def test_what_belongs_to_a_player_goes_under_it(helper):
    h = helper(scene())
    with pytest.raises(InstantError, match="add a player"):
        await say("add a camera", h.look)
    h = helper(scene(PLAYER))
    await say("add a camera that follows the player", h.look)
    assert h.ops("tree")[0]["under"] == "Player"
    assert await say("make the player leave a trail", h.look) == ["It leaves a trail."]
    assert await say("make the player leave a trail", h.look) == ["It does that already."]


@waits
async def test_3d_things_stay_out_of_a_2d_scene(helper):
    h = helper(scene())
    with pytest.raises(InstantError, match="new 3D scene"):
        await say("add a first person player", h.look)


@waits
async def test_the_size_of_a_body_is_the_size_of_its_parts(helper):
    # Godot's physics puts the size of a body itself back.
    h = helper(scene(PLAYER, row("Player/Picture", "Sprite2D", [0, 0], [56, 64], pic="res://art/player.svg"), row("Player/Shape", "CollisionShape2D"), row("Player/Camera", "Camera2D")))
    await say("make the player twice as big", h.look)
    parts, up = h.ops("set")
    assert parts["who"] == ["Player/Picture", "Player/Shape"] and parts["props"]["scale"] == "Vector2(2, 2)" and parts["times"]
    assert up["who"] == ["Player"] and up["props"]["position"] == "Vector2(0, -32)" and up["add"]


@waits
async def test_faster_is_the_number_of_its_script(helper):
    h = helper(scene(PLAYER), numbers={"speed": "300.0", "position": "Vector2(1, 1)"})
    assert await say("make the player faster", h.look) == ["Its speed is 450 now."]
    assert h.ops("set")[0]["props"] == {"speed": "1.5"} and h.ops("set")[0]["times"]


# --------------------------------------------------------------------- the model


def test_code_ends_also_when_the_model_forgets_to_say_so():
    text = "node Node A; under Player\nscript A\nextends Node\n\nvar x := 1\nnode Timer B\nscript B\nextends Timer\nend\ndelete C"
    assert [(line, code.count("\n")) for line, code in godot.script_lines(text)] == [("node Node A; under Player", 0), ("script A", 3), ("node Timer B", 0), ("script B", 1), ("delete C", 0)]


def test_the_nearest_recipe_comes_last():
    assert godot.recipes("the player should blink when he loses a life").rsplit("Example, ", 1)[1].startswith('"the player blinks')
    assert godot.recipes("I win when all enemies are dead").rsplit("Example, ", 1)[1].startswith('"I win when all enemies')


def _model(monkeypatch, *answers):
    asked = []

    async def written(session, system, user, most, warmth=0.2):
        asked.append(user)
        for line in answers[min(len(asked), len(answers)) - 1].split("\n"):
            yield line

    monkeypatch.setattr(godot.blender, "written", written)
    return asked


class Session:
    stopping = writing = False

    def guard_tripped(self):
        return False


GROW = "node Node Grow; under Player\nscript Grow\nextends Node\n\nfunc _process(_d: float) -> void:\n\tpass\nend"


@waits
async def test_a_script_is_checked_and_tried_before_it_is_said_to_work(helper, monkeypatch, tmp_path):
    runs = [["in grow.gd, line 5: Nonexistent function"], []]
    h = helper(scene(PLAYER), check={"good": True, "wrong": []})

    async def tried(folder, code):
        return runs.pop(0)

    monkeypatch.setattr(godot, "_tried", tried)
    asked = _model(monkeypatch, GROW, GROW.split("\n", 1)[1].replace("pass", "return"))
    said = await godot._plan(Session(), tmp_path, "when I press E the player gets big", "t", h.look)
    assert "without mistakes" in said and len(asked) == 2 and "Nonexistent function" in asked[1]
    assert len([t for t in h.ops("tree") if t["tree"]["name"] == "Grow"]) == 1


@waits
async def test_nothing_broken_stays(helper, monkeypatch, tmp_path):
    h = helper(scene(PLAYER), check={"good": False, "wrong": [{"line": 5, "text": "Parse Error: oh no"}]})
    _model(monkeypatch, GROW)
    with pytest.raises(InstantError, match="took it back"):
        await godot._plan(Session(), tmp_path, "when I press E the player gets big", "t", h.look)
    assert h.asked[-1][0] == "undo"


@waits
async def test_a_script_that_works_is_not_written_over(helper, monkeypatch):
    h = helper(scene(PLAYER), check={"good": True, "wrong": []})
    with pytest.raises(godot._Bad, match="leave it"):
        await godot._line(None, "script Player", "extends CharacterBody2D\n" * 3, "t", h.look, [], may=False)
    assert not h.ops("over")


def test_mistakes_are_said_as_one_says_them():
    log = (
        "SCRIPT ERROR: Invalid access to property or key 'x' on a base object of type 'Nil'.\n   at: _process (res://scripts/player.gd:12)\n   GDScript backtrace (most recent call first):\n       [0] _process (res://scripts/player.gd:12)\n"
        "ERROR: Condition \"p_elem->_root != this\" is true.\n   at: remove (./core/templates/self_list.h:80)\n"
    )
    assert godot.mistakes(log) == ["in player.gd, line 12: Invalid access to property or key 'x' on a base object of type 'Nil'."]


# ------------------------------------------------------------------- the projects


def test_the_helper_goes_into_a_project_once(tmp_path):
    p = tmp_path / "project.godot"
    p.write_bytes(b'config_version=5\r\n\r\n[application]\r\n\r\nconfig/name="A"\r\n')
    godot.put_in(tmp_path)
    godot.put_in(tmp_path)
    text = p.read_bytes().decode()
    assert text.count(godot.ADDON) == 1 and text.startswith("config_version=5\r\n") and (tmp_path / "addons/apollo/plugin.gd").exists()


def test_other_plugins_stay_on(tmp_path):
    (tmp_path / "project.godot").write_text('[editor_plugins]\n\nenabled=PackedStringArray("res://addons/godot_ai/plugin.cfg")\n')
    godot.put_in(tmp_path)
    assert 'PackedStringArray("res://addons/godot_ai/plugin.cfg", "res://addons/apollo/plugin.cfg")' in (tmp_path / "project.godot").read_text()


@waits
async def test_the_helper_and_apollo_talk_through_files(tmp_path):
    home = tmp_path / ".godot/apollo"
    home.mkdir(parents=True)

    async def editor():
        while not (home / "ask.json").exists():
            await asyncio.sleep(0.005)
        asked = json.loads((home / "ask.json").read_text())
        (home / "answer.json").write_text(json.dumps({"id": asked["id"], "ok": {"said": asked["what"]}}))

    task = asyncio.create_task(editor())
    assert await godot.ask(tmp_path, "look") == {"said": "look"}
    await task
    with pytest.raises(InstantError, match="does not answer"):
        await godot.ask(tmp_path, "look", 0.05)
    assert not (home / "ask.json").exists()  # it is not done later, when nobody waits for it


def test_which_project_a_running_godot_has():
    assert godot.project_of(r'"C:\\Godot\\godot.exe" --editor --path "D:\\My games\\Cat run"') == godot.Path(r"D:\\My games\\Cat run")
    assert godot.project_of(r'godot.exe "D:\\Cat\\project.godot"') == godot.Path(r"D:\\Cat")
    assert godot.project_of("godot.exe --project-manager") is None


def test_the_editor_in_front_is_the_one_that_is_asked(tmp_path, monkeypatch):
    lines = {}
    for pid, name in ((11, "One"), (22, "Two"), (33, "Three")):
        folder = tmp_path / name
        (folder / ".godot/apollo").mkdir(parents=True)
        (folder / "project.godot").write_text(f'config/name="{name}"\n')
        (folder / ".godot/apollo/here.json").write_text(json.dumps({"pid": pid if pid != 33 else 5}))  # an old file: that editor is closed
        lines[pid] = f'"godot.exe" --editor --path "{folder}"'
    monkeypatch.setattr(godot, "_running", lambda: dict.fromkeys(lines, godot.Path("godot.exe")))
    lines[44] = f'"godot.exe" --path "{tmp_path / "Two"}" --remote-debug tcp://127.0.0.1:6007'  # a game that runs, in its own window
    monkeypatch.setattr(godot, "_command", lambda pid: lines.get(pid, ""))
    monkeypatch.setattr(godot, "_in_front", lambda: 22)
    assert godot.link() == tmp_path / "Two" and godot._front_project() == tmp_path / "Two"
    monkeypatch.setattr(godot, "_in_front", lambda: 44)
    assert godot.link() == tmp_path / "Two" and godot._front_project() is None
    monkeypatch.setattr(godot, "_in_front", lambda: 99)  # another program is in front: the project used last
    monkeypatch.setattr(godot, "_used", tmp_path / "Two")
    assert godot.link() == tmp_path / "Two"
    monkeypatch.setattr(godot, "_used", None)
    monkeypatch.setattr(godot, "_in_front", lambda: 33)
    assert godot.link() == tmp_path / "One" and godot._front_project() == tmp_path / "Three"
    assert {"One", "Two", "Three"} <= set(godot.projects().values()) and godot._project("two") == tmp_path / "Two"


def test_french_names_are_names_of_pieces():
    for french, name in godot._FRENCH.items():
        assert godot.what(french, "2d") or godot.what(french, "3d"), (french, name)


@pytest.mark.parametrize("said, who", [
    ("OK, read the code.", ""), ("read the player's code", "player"), ("what does this script do", ""), ("how does the player work", "the player"), ("how does the enemy move?", "the enemy"), ("why does it not move", "it"), ("which keys do I use", ""), ("how do I play", ""), ("comment marche le joueur", "le joueur"), ("lis le code", ""),
])  # fmt: skip
def test_questions_about_the_code(said, who):
    assert godot.understood(said) == ("ask", "code", who, "")


@pytest.mark.parametrize("said", ["how do I add an enemy", "why is my computer slow", "what buttons are on this page", "make the player jump"])
def test_no_question_about_the_code(said):
    assert (godot.understood(said) or ("",))[:2] != ("ask", "code")


@waits
async def test_the_code_is_read_and_told(monkeypatch, tmp_path):
    """"OK, read the code." got "Say which one, or click on it first" (user's test, 2026-12-23)."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/player.gd").write_text('@export var speed := 300.0\nvar way := Input.get_axis("ui_left", "ui_right")\n', "utf-8")
    (tmp_path / "scripts/coin.gd").write_text("func _on_body(b): queue_free()\n", "utf-8")
    seen = []

    async def written(session, system, user, most, warmth=0.2):
        seen.append(user)
        yield "You walk with the *left* and right arrows, at speed 300."

    async def ask(folder, request, most=20.0, **more):
        return {"log": ""}

    monkeypatch.setattr(godot.blender, "written", written)
    monkeypatch.setattr(godot, "ask", ask)
    look = {"nodes": [{**row("Coin", "Area2D"), "script": "res://scripts/coin.gd"}, {**row("Player", "CharacterBody2D"), "script": "res://scripts/player.gd"}], "selected": []}
    assert await godot._reads(None, tmp_path, "OK, read the code.", "", look) == "You walk with the left and right arrows, at speed 300."
    assert seen[0].startswith("Script of Player") and "left: left" in seen[0]
    await godot._reads(None, tmp_path, "how does the coin work", "the coin", look)
    assert seen[1].startswith("Script of Coin")
    assert "no script" in await godot._reads(None, tmp_path, "read the code", "", {"nodes": [], "selected": []})


@pytest.mark.parametrize(
    "said",
    ["Open No Helper.", "Double click, and No Helper.", "double click on no helper", "Open the project No Helper", "open no helpers", "dubble click no helper please", "launch my no helper", "ouvre no helper", "double-clique sur No Helper", "Start up No Helper"],
)
def test_in_the_list_of_projects_a_name_is_enough(said, monkeypatch, tmp_path):
    """0.4.5 clicked "D:/games/no helper" once, and nothing opened (2026-12-23)."""
    s = SimpleNamespace(platform="windows", owner=True, front_app=lambda: "godot.windows.opt.tools.64")
    monkeypatch.setattr(godot, "projects", lambda: {tmp_path / "no helper": "No Helper", tmp_path / "Cat": "Cat run"})
    monkeypatch.setattr(godot, "_running", lambda: {7: godot.Path("godot.exe")})
    monkeypatch.setattr(godot, "_in_front", lambda: 7)
    monkeypatch.setattr(godot, "_command", lambda pid: '"godot.exe"')
    intent = godot.read(s, said)
    assert intent.keys[0] == "open" and godot._project(intent.keys[1]) == tmp_path / "no helper"
    if "project" not in said:  # with a project in front the same words may mean a scene or a piece
        monkeypatch.setattr(godot, "_command", lambda pid: f'"godot.exe" --editor --path "{tmp_path}"')
        assert (godot.read(s, said) or SimpleNamespace(keys=("",))).keys[0] != "open"


@pytest.mark.parametrize("said", ["open the file menu", "double click", "open discord", "open settings", "pick the second one"])
def test_other_names_open_no_project(said, monkeypatch, tmp_path):
    s = SimpleNamespace(platform="windows", owner=True, front_app=lambda: "godot")
    monkeypatch.setattr(godot, "projects", lambda: {tmp_path: "No Helper"})
    monkeypatch.setattr(godot, "_running", lambda: {7: godot.Path("godot.exe")})
    monkeypatch.setattr(godot, "_in_front", lambda: 7)
    monkeypatch.setattr(godot, "_command", lambda pid: '"godot.exe" --project-manager')
    assert (godot.read(s, said) or SimpleNamespace(keys=("",))).keys[0] != "open"


@pytest.mark.parametrize(
    "said",
    ["What happens when I touch the goal?", "What happens if I fall down", "How many lives do I have?", "Why does the walker turn around?", "why can't I jump", "Can the player do a double jump?", "Is there a boss in this game?", "How does the enemy hurt me?", "Why does it get faster?", "How do I win?", "how do you win?",
     "Comment est-ce que le joueur saute ?", "Pourquoi l'ennemi me suit ?", "Que se passe-t-il quand je tombe ?", "Est-ce qu'il y a un boss ?", "Combien de vies j'ai ?", "So how do I shoot?", "does the enemy follow me?"],
)  # fmt: skip
def test_questions_about_the_game(said):
    how = godot.understood(said)
    assert how is not None and how[:2] == ("ask", "code"), how


@pytest.mark.parametrize(
    "said",
    ["How do I export my game?", "why is Godot so slow?", "Where is the inspector?", "can you make the player jump higher?", "is the computer hot?", "How many projects do I have?", "Why did you do that?", "can the player jump twice", "How do I add a node?", "what time is it?", "why", "how does this editor work?", "Is there an update?", "make the enemy follow me", "the player can jump twice"],
)  # fmt: skip
def test_questions_about_something_else(said):
    how = godot.understood(said)
    assert how is None or how[:2] != ("ask", "code"), how


def test_the_script_that_is_named_is_read_alone(tmp_path):
    """ "How does the follow script work?" told the whole game (2026-12-24)."""
    (tmp_path / "scripts").mkdir()
    rows = []
    for node, stem in (("Player", "top_down"), ("Enemy", "follow"), ("Coin", "coin"), ("Timer", "faster")):
        (tmp_path / f"scripts/{stem}.gd").write_text(f"extends Node # {stem}", "utf-8")
        rows.append({"path": node, "name": node, "type": "Node2D", "parent": ".", "script": f"res://scripts/{stem}.gd", "groups": [], "at": [0, 0], "size": [1, 1]})
    look = {"nodes": rows, "selected": []}
    assert [n for n, _ in godot._scripts(tmp_path, look, "the follow script")] == ["Enemy"]
    assert [n for n, _ in godot._scripts(tmp_path, look, "top down")] == ["Player"]
    assert [n for n, _ in godot._scripts(tmp_path, look, "")][0] == "Player" and len(godot._scripts(tmp_path, look, "")) == 4


@pytest.mark.parametrize("said, ours", [("How fast is the player?", True), ("what is the speed of the player", True), ("what's the player's speed?", True), ("how tall is the enemy", True), ("how fast is my computer", False), ("how fast is my internet", False), ("what is the goal of this project", False)])
def test_how_fast_is_the_player(said, ours):
    assert (godot._about_the_game(said) is not None) is ours


@waits
async def test_after_the_game_the_editor_is_on_the_screen(helper, monkeypatch, tmp_path):
    # Seen for real 2026-12-24: the game had come on another workspace, and
    # when it was stopped there was only the wallpaper.
    from freefall.server import windows_tasks as tasks

    brought = []

    async def windows():
        return [{"id": "g", "handle": 1, "displayState": "hidden"}]

    async def bring_up(w):
        brought.append(w["id"])

    monkeypatch.setattr(godot.sys, "platform", "win32")
    monkeypatch.setattr(tasks, "tiles", lambda: True)
    monkeypatch.setattr(tasks, "windows", windows)
    monkeypatch.setattr(tasks, "bring_up", bring_up)
    monkeypatch.setattr(godot, "_running", lambda: {7: tmp_path, 8: tmp_path})
    monkeypatch.setattr(godot, "_editors", lambda: {7: tmp_path})
    monkeypatch.setattr(godot.ctypes, "windll", SimpleNamespace(user32=SimpleNamespace(GetWindowThreadProcessId=lambda h, p: setattr(p._obj, "value", 7))), raising=False)
    h = helper({**scene(PLAYER), "playing": True})
    for front, said in ((8, ["g"]), (99, [])):  # the user is in the game; the user is elsewhere
        brought.clear()
        monkeypatch.setattr(godot, "_in_front", lambda f=front: f)
        assert await godot._one(tmp_path, {"do": "stop"}, "t", h.look) == "Stopped the game."
        assert brought == said


@waits
async def test_a_number_that_is_not_there_is_the_players(helper):
    # "Set the speed to 400" with a gem still chosen (the real Godot, 2026-12-24).
    look = scene(PLAYER, row("Gem", "Area2D"))
    look["selected"] = ["Gem"]
    h = helper(look, numbers=lambda more: {"speed": "300"} if more["who"] == "Player" else {"points": "5"})
    assert await say("Set the speed to 400", h.look) == ["The speed is 400 now."]
    assert h.ops("set")[0]["who"] == ["Player"]
    assert await say("Set the points to 9", h.look) == ["The points are 9 now."] and h.ops("set")[1]["who"] == ["Gem"]
    with pytest.raises(InstantError, match="no “luck” on the gem"):
        await say("Set the luck to 9", h.look)


def test_2d_alone_is_the_page():
    assert does("2D") == [{"do": "screen", "to": "2D"}] and does("3D view") == [{"do": "screen", "to": "3D"}]
