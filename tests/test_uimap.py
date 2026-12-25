"""The windows of Godot and FreeCAD: what is asked about them, and that every
name in the word lists is one of the real programs (tests/godot_names.txt and
freecad_menus.txt were read from them by NIGHT/tools)."""

import asyncio
import re
from pathlib import Path

import pytest

from freefall.instant import InstantError
from freefall.server import freecad, godot, uimap
from freefall.server.questions import Question
from freefall.server.uimap import Thing

ASKED = {
    "show me around": ("tour",),
    "Explain the interface": ("tour",),
    "I'm lost, how does this program work?": ("tour",),
    "what am I looking at?": ("here",),
    "what is this": ("under",),
    "what does this button do?": ("under",),
    "à quoi sert ce bouton": ("under",),
    "what's in the Project menu?": ("menu", "Project"),
    "which panels are there": ("kinds", "panels"),
    "Where is the inspector?": ("where", "inspector"),
    "I can't find the file system": ("where", "file system"),
    "où est l'inspecteur": ("where", "inspecteur"),
    "what does the lock button do": ("does", "lock button"),
    "what is an Area2D for": ("does", "Area2D"),
    "what's the shortcut for save scene": ("keys", "save scene"),
    "which key runs the current scene": ("keys", "run current scene"),
    "where can I change the gravity": ("setting", "gravity"),
    "show me the setting for gravity": ("change", "gravity"),
    "how do I export my game": ("how", "export my game"),
    "open the project settings": ("press", "project settings", ""),
    "turn off visible collision shapes": ("press", "visible collision shapes", "off"),
    "what is the difference between a pad and a pocket": ("difference", "pad", "pocket"),
}


@pytest.mark.parametrize("said,want", ASKED.items())
def test_what_is_asked_about_the_window(said, want):
    assert uimap.asks(said) == want


@pytest.mark.parametrize("said", ["make a red ball", "add a player and make it jump", "what's the weather today in Paris and in London, and what should I wear to the party tonight?", "", "open the project settings and then change the gravity"])
def test_what_is_no_question_about_the_window(said):
    assert (uimap.asks(said) or ("name",))[0] == "name"  # looked up by its very name, and nothing else


def names() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for line in Path(__file__).with_name("godot_names.txt").read_text("utf-8").splitlines():
        kind, name, *_ = line.split(" | ")
        out.setdefault(kind, set()).add(name)
    return out


def test_every_thing_in_godots_words_is_in_godot():
    real = names()
    leaves = {m.split(" > ")[-1] for m in real["menu"]}
    for w in uimap.words_of("godot"):
        if w.kind == "panel":
            assert w.name in real["panel"] | leaves, w.name
        elif w.kind == "menu":
            assert w.name in leaves, w.name
        elif w.kind == "button":
            assert any(uimap._key(b).startswith(uimap._key(w.name)) for b in real["button"]), w.name


def test_every_way_in_godot_goes_through_real_menus():
    real = names()
    known = {uimap._key(p) for m in real["menu"] for p in m.split(" > ")} | {uimap._key(p) for s in real["setting"] for p in s.split("/")}
    texts = [w.text for w in uimap.words_of("godot")] + [told for _, told, _ in uimap.ways_of("godot")]
    paths = [m[0][v.end() if (v := freecad._VERB.match(m[0])) else 0 :] for t in texts for m in freecad._PATH.finditer(t)]
    assert len(paths) > 30
    for path in paths:
        parts = path.split(" > ")
        assert path in real["menu"] or " > ".join(parts[:2]) in real["menu"] or all(uimap._key(p) in known for p in parts), path


def test_every_thing_in_freecads_words_is_in_freecad():
    benches, leaves = {wb for wb, _ in uimap._elsewhere()}, {line.split(" > ")[-1] for _, line in uimap._elsewhere()}
    docks = {"Model", "Property View", "Tasks", "Report View", "Python Console", "Selection View"}
    for w in uimap.words_of("freecad"):
        if w.kind == "panel":
            assert w.name in docks, w.name
        elif w.kind == "menu":
            assert w.name in leaves, w.name
        elif w.kind == "workbench" and w.name not in ("Material", "OpenSCAD", "Reverse Engineering", "Points", "Robot", "Inspection"):
            assert w.name in benches, w.name


@pytest.mark.parametrize("app", ["godot", "freecad"])
def test_what_he_offers_to_do_he_understands(app):
    understood = {"godot": godot.understood, "freecad": freecad.understood}[app]
    for _, told, say in uimap.ways_of(app):
        if say:
            asked = uimap.asks(say)
            own = asked and (asked[0] != "name" or any(uimap._of_it(say, thing(m)) for m in names()["menu"]))
            assert understood(say) is not None or own, (told, say)


def thing(path: str, kind: str = "menu", **more) -> Thing:
    parts = path.split(" > ")
    return Thing(parts[-1], more.pop("shown", parts[-1]), parts, parts, kind, **more)


class Small(uimap.Window):
    app, title = "godot", "Godot"

    def __init__(self):
        self.pressed, self.window = [], [0, 0, 1920, 1080]
        self.things = [
            thing("Project > Project Settings", keys="Ctrl+Shift+Comma"), thing("Project > Quit to Project List"), thing("Debug > Visible Collision Shapes", ticked=False, tip="When this option is enabled, collision shapes are drawn."),
            thing("Scene > Undo", on=False), thing("Inspector", "panel", shown="Inspecteur", at=[1500, 80, 400, 900]), thing("Output", "panel", at=[300, 800, 1200, 250]), thing("Move Mode", "button", keys="W", at=[500, 40, 30, 30], panel="2D"),
        ]  # fmt: skip

    async def read(self):
        pass

    async def press(self, t, want):
        self.pressed.append(t.name)
        return f"Done: {t.name}."

    async def doc(self, said):
        return {"class": {}, "property": {}, "settings": []}


def say(text: str, window=None) -> str | None:
    w = window or Small()
    return asyncio.run(uimap.answer(w, None, uimap.asks(text), text))


def test_where_something_is():
    assert say("where is the inspector").startswith("The “Inspecteur” panel is on the right.")
    assert "at the bottom" in say("where is the output")
    assert "Ctrl + Shift + comma" in say("where are the project settings")
    assert "at the top" in say("where is the move tool")
    assert "grey" in say("where is the undo")
    assert say("where is the pancake recipe") is None


def test_what_ends_or_throws_away_is_asked_first():
    w = Small()
    with pytest.raises(Question) as asked:
        say("quit to project list", w)
    assert w.pressed == [] and "Quit to Project List" in str(asked.value)
    with pytest.raises(InstantError, match="grey"):
        say("press undo", w)
    assert say("turn on visible collision shapes", w) == "Done: Visible Collision Shapes." and w.pressed == ["Visible Collision Shapes"]


def test_a_name_alone_has_to_be_the_whole_name():
    assert say("quit smoking tomorrow") is None
    assert say("the project is going well") is None


def test_the_handbook_is_read_out_in_plain_words():
    assert uimap.brief("A [b]2D[/b] body, see [method Node.free] and [Area2D]. [codeblock]x = 1[/codeblock]") == "A 2D body, see Node.free and Area2D."
    assert len(uimap.brief("Word " * 40 + ". " + "More words here. " * 30).split()) < 75


ROUTES = [
    ("play the game", "mine"), ("open the project settings", "mine"), ("where is the inspector", "godot"), ("turn on visible collision shapes", "godot"), ("show me around", "godot"),
    ("open Spotify", ""), ("open the calculator", ""), ("turn off the wifi", ""), ("take a screenshot", ""), ("what is a black hole", ""), ("where did I save my homework", ""), ("open the settings", ""),
]  # fmt: skip


@pytest.mark.parametrize("said,to", ROUTES)
def test_what_was_taught_comes_first_and_what_the_window_has_not_goes_on(tmp_path, monkeypatch, said, to):
    import screens
    from world import World, living

    from freefall.server import taught

    monkeypatch.setattr(godot, "link", lambda: tmp_path)
    went = []

    async def small(session):
        return Small()

    monkeypatch.setattr(uimap, "in_front", small)

    async def go():
        async with living(World("Godot", {"start": [screens.T("A page", 100, 100)]}), monkeypatch, tmp=str(tmp_path)) as (s, _):
            for name in ("play the game", "open the project settings"):
                taught.keep(s.cfg, name, ["click “Run”"], "shown")
            monkeypatch.setattr(s, "front_app", lambda: "Godot")
            s.start_instant = lambda text, intent, *a, **k: went.append((intent.kind, intent.text))
            s.start_taught = lambda text, name, *a, **k: went.append(("mine", name))
            await asyncio.wait_for(s._start(said, user=True), 10)

    asyncio.run(go())
    assert went == [(to, said)] if to else not went or went[0][0] not in ("mine", "godot")


def test_side_of_the_window():
    assert uimap.side([0, 60, 300, 400], [0, 0, 1920, 1080]).startswith("on the left")
    assert uimap.side([1850, 10, 30, 30], [0, 0, 1920, 1080]) == "at the top, on the right"
    assert uimap.side(None, [0, 0, 1920, 1080]) == ""


def test_the_word_lists_are_in_the_installer():
    import tomllib

    root = Path(uimap.__file__).parents[1]
    kept = tomllib.loads((root.parents[1] / "pyproject.toml").read_text("utf-8"))["tool"]["setuptools"]["package-data"]["freefall"]
    packed = {f for pattern in kept for f in root.glob(pattern)}
    for name in ("godot_words.md", "godot_help.md", "freecad_words.md", "freecad_help.md", "freecad_menus.txt", "in_godot/screen.gd", "in_godot/plugin.gd"):
        assert root / "server" / name in packed, name


def test_a_command_by_its_name_on_the_screen_and_by_its_english_one():
    row = lambda en, *path: {"path": list(path), "en": en, "on": True, "keys": "", "tip": ""}  # noqa: E731
    rows = [row("Save", "Fichier", "Enregistrer"), row("Enregistrer les vues", "Affichage", "Enregistrer les vues"), row("Pocket", "Part Design", "Cavité")]
    assert freecad.tool_named("enregistrer", rows)["en"] == "Save"
    assert freecad.tool_named("the save", rows)["path"][-1] == "Enregistrer"
    assert freecad.tool_named("pocket tool", rows)["path"][-1] == "Cavité"
