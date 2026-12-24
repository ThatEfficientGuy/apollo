"""FreeCAD by voice (server/freecad.py). What it does inside FreeCAD was tried
in FreeCAD itself: tests/freecad_inside.py says how."""

import asyncio
import json

import pytest
from world import World, living

from freefall.server import french, freecad


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(freecad, "_declined", False)
    monkeypatch.setattr(freecad, "_undone_until", float("-inf"))
    freecad._last.clear()


def op(said):
    found = freecad.match(said)
    assert found is not None, said
    return found[0] if len(found) == 1 else found


@pytest.mark.parametrize("said, kind, size", [
    ("Make a box 40 by 30 by 10", "box", [40, 30, 10]), ("add a 20 mm cube", "box", [20, 20, 20]), ("make a plate 100 by 60, 4 mm thick", "box", [100, 60, 4]), ("make a 60x40x20 box", "box", [60, 40, 20]), ("Can you make a box that is 5 cm wide, 3 cm deep and 2 cm high?", "box", [50, 30, 20]),
    ("create a cylinder 20 mm wide and 50 high", "cylinder", [20, 20, 50]), ("Make me a cylinder with a radius of 5 and a height of 30", "cylinder", [10, 10, 30]), ("add a 30 mm long cylinder, 8 mm in diameter", "cylinder", [8, 8, 30]), ("make a hexagon 20 wide and 5 thick", "prism", [20, 20, 5]),
    ("fais une boîte de 40 par 30 par 10", "box", [40, 30, 10]), ("ajoute un cylindre de 20 mm de diamètre et 50 de haut", "cylinder", [20, 20, 50]), ("crée un cube de 2 cm", "box", [20, 20, 20]), ("make a 2 inch cube", "box", [50.8, 50.8, 50.8]), ("make a tube 30 mm in diameter, 50 long with 2 mm walls", "tube", [30, 30, 50]),
    ("put a red cylinder on top of it, 20 wide and 15 high", "cylinder", [20, 20, 15]),
])  # fmt: skip
def test_shapes_with_their_sizes(said, kind, size):
    found = op(said)
    assert (found["do"], found["kind"]) == ("add", kind) and found["size"] == pytest.approx(size)


@pytest.mark.parametrize("said, want", [
    ("drill a 5 mm hole in the middle", {"wide": 5}), ("put a 4 mm hole in each corner, 5 mm from the edge", {"wide": 4, "where": "corners", "margin": 5}), ("drill 4 holes of 3 mm in the corners", {"wide": 3, "where": "corners"}), ("drill a hole for an M4 screw in the front", {"wide": 4.5, "face": "front"}),
    ("drill six 3 mm holes in a circle", {"wide": 3, "count": 6, "where": "circle"}), ("make a 10 mm deep hole, 6 wide", {"wide": 6, "deep": 10}), ("put a 3 mm hole 10 mm from the right edge", {"wide": 3, "x": [1, 10]}), ("perce un trou de 5 mm au milieu", {"wide": 5}), ("fais 4 trous de 3 mm dans les coins", {"wide": 3, "where": "corners"}), ("drill a 5 mm hole in the box", {"wide": 5, "who": "box"}),
])  # fmt: skip
def test_holes(said, want):
    found = op(said)
    assert found["do"] == "hole" and {k: found.get(k) for k in want} == want and ("who" in found) == ("who" in want)


@pytest.mark.parametrize("said, want", [
    ("round the edges 2 mm", {"do": "round", "by": 2, "edges": "all"}), ("round the corners by 5 mm", {"do": "round", "by": 5, "edges": "vertical"}), ("chamfer the top edges 1 mm", {"do": "round", "flat": True, "edges": "top"}), ("arrondis les bords de 2 mm", {"do": "round", "by": 2}), ("hollow it out with 3 mm walls", {"do": "hollow", "wall": 3, "who": "it"}), ("évide-le avec des parois de 2 mm", {"do": "hollow", "wall": 2}),
    ("make it 80 wide", {"do": "set", "size": [80, None, None]}), ("make it 10 mm taller", {"do": "set", "grow": [0, 0, 10]}), ("set the height to 20", {"do": "set", "size": [None, None, 20]}), ("make it twice as big", {"do": "set", "times": 2}), ("make the hole bigger", {"do": "drill", "times": 1.25}), ("make the holes 6 mm", {"do": "drill", "wide": 6}), ("remove the holes", {"do": "fill"}),
    ("move it 10 mm to the right", {"do": "set", "move": [10, 0, 0]}), ("raise it 20 mm", {"do": "set", "move": [0, 0, 20]}), ("tourne-le de 90 degrés", {"do": "set", "turn": {"axis": [0, 0, 1], "by": 90}}), ("copy it 3 times 50 mm apart", {"do": "copy", "count": 3, "step": 50}), ("copy it 4 times with 5 mm between them", {"do": "copy", "count": 4, "gap": 5}),
    ("put the cylinder on the box", {"do": "set", "who": "the cylinder", "beside": "box", "side": "top"}), ("cut the cylinder out of the box", {"do": "cut", "who": "the box", "with": "the cylinder"}), ("join the box and the cylinder", {"do": "join"}), ("make it blue", {"do": "set", "color": "#1F6FEB"}), ("show it from the top", {"do": "view", "to": "top"}), ("vue de dessus", {"do": "view", "to": "top"}),
    ("export it for printing", {"do": "export", "kind": "stl"}), ("export it as step", {"do": "export", "kind": "step"}), ("save it as bracket", {"do": "save", "name": "bracket"}), ("turn it upside down", {"do": "set", "turn": {"axis": [1, 0, 0], "by": 180}}), ("call it holder", {"do": "set", "name": "Holder"}),
])  # fmt: skip
def test_changes(said, want):
    found = op(said)
    assert {k: found.get(k) for k in want} == want


def test_several_in_one_sentence():
    assert [o["do"] for o in op("make a 50 mm cube, hollow it out with 2 mm walls and round the corners 3 mm")] == ["add", "hollow", "round"]


@pytest.mark.parametrize("said", "open Discord|scroll down|click on File|give me a break|I need a break|make a joke|make a summary of this|close it|play some music|go to the left tab|save this page as a PDF|make a list|show me the files|copy the text|remove the last word|name three planets|select all the text|make a hole in my schedule|copy this link|make the text bigger|turn the volume up|call mom|hide the toolbar|make the window wider|delete the message|put a song on|close the panel|round the numbers|put a comma after it".split("|"))
def test_that_is_something_else(said):
    assert freecad.understood(said) is None


ROWS = [
    {"name": "Box", "kind": "box", "size": [60, 40, 20], "at": [0, 0, 0], "volume": 11696.5, "holes": 1, "color": [0.12, 0.44, 0.92], "shown": True, "selected": False},
    {"name": "Box 2", "kind": "box", "size": [20, 20, 20], "at": [50, 0, 0], "volume": 8000, "holes": 0, "color": [0.8, 0.8, 0.8], "shown": True, "selected": False},
    {"name": "Holder", "kind": "cylinder", "size": [20, 20, 15], "at": [90, 0, 0], "volume": 4712, "holes": 0, "color": [0.85, 0.17, 0.17], "shown": True, "selected": False},
]  # fmt: skip
LOOK = {"made": "", "document": "Unnamed", "file": "", "objects": ROWS, "count": 3}


@pytest.mark.parametrize("words, names", [("it", ["Holder"]), ("the box", ["Box"]), ("the cylinder", ["Holder"]), ("the holder", ["Holder"]), ("the blue one", ["Box"]), ("the smallest box", ["Box 2"]), ("box 2", ["Box 2"]), ("everything", ["Box", "Box 2", "Holder"]), ("the last one", ["Holder"])])
def test_who_is_meant(words, names):
    assert freecad.resolve(words, LOOK) == names


def test_it_is_what_is_selected_then_what_was_made_last():
    freecad._last[:] = ["Box"]
    assert freecad.resolve("it", LOOK) == ["Box"]
    assert freecad.resolve("it", {**LOOK, "objects": [ROWS[0], {**ROWS[1], "selected": True}]}) == ["Box 2"]
    with pytest.raises(freecad.InstantError, match="There is Box, Box 2 and Holder"):
        freecad.resolve("the gear", LOOK)


def test_questions_in_both_languages():
    freecad._last[:] = ["Box"]
    assert freecad.answers("how big is it", LOOK) == "Box measures 60 × 40 × 20 mm, with 1 hole."
    assert "92.1 g in steel" not in (told := freecad.answers("how heavy is the box in steel", LOOK)) and told == "Box is about 91.8 g in steel."
    assert freecad.answers("what does the holder weigh", LOOK).startswith("Holder is about 5.84 g in PLA")
    assert freecad.answers("how many parts are there", LOOK) == "3 parts: Box, Box 2 and Holder."
    assert french.told("Box measures 60 × 40 × 20 mm, with 1 hole.") == "Box mesure 60 × 40 × 20 mm, avec 1 trou."
    assert french.told("4 holes of 4 mm in “Box”.") == "4 trous de 4 mm dans “Box”."


def _talk(monkeypatch, tmp_path, *asked, linked=7, front="FreeCAD", failed=None):
    sent, w = [], World(front, {"start": [("text", "Model", 90, 130)]})

    async def ask(pid, what, most=25.0, **more):
        if what == "do":
            sent.append(more["ops"][0])
            return {"new": ["Box 2"] if more["ops"][0]["do"] in ("add", "copy", "build") else [], "failed": failed or []}
        if what == "undo":
            sent.append("undo")
        return LOOK if what == "look" else {}

    async def renew(pid, look):
        return look

    async def go():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, say):
            monkeypatch.setattr(freecad, "ask", ask)
            monkeypatch.setattr(freecad, "renew", renew)
            monkeypatch.setattr(freecad, "linked", lambda: linked)
            monkeypatch.setattr(freecad, "running", lambda: [7])
            return [await say(a) for a in asked]

    return asyncio.run(asyncio.wait_for(go(), 40)), sent


def test_all_the_way_without_the_mouse(monkeypatch, tmp_path):
    out, sent = _talk(monkeypatch, tmp_path, "make a box 20 by 20 by 20", "drill a 5 mm hole in the middle", "bring it back", "how big is it")
    assert [o if o == "undo" else o["do"] for o in sent] == ["add", "hole", "undo"] and sent[1]["who"] == ["Box 2"]
    assert all(acts == [] for acts, _ in out) and "20 × 20 × 20 mm" in out[0][1] and out[2][1] == "Taken back."


def test_what_does_not_work_is_said(monkeypatch, tmp_path):
    out, _ = _talk(monkeypatch, tmp_path, "round the edges 30 mm", failed=[[0, "30 mm is too much for its edges"]])
    assert "30 mm is too much for its edges" in out[0][1]


def test_asks_once_before_it_puts_anything_into_freecad(monkeypatch, tmp_path):
    monkeypatch.setattr(freecad, "installed", lambda: False)
    monkeypatch.setattr(freecad, "install", lambda: (_ for _ in ()).throw(AssertionError("installed without a yes")))
    out, sent = _talk(monkeypatch, tmp_path, "make a box 20 by 20 by 20", linked=None)
    assert sent == [] and "Shall I put it there" in out[0][1]


def test_in_another_program_it_stays_out_of_the_way(monkeypatch, tmp_path):
    from types import SimpleNamespace as N

    s = N(platform="windows", owner=True, front_app=lambda: "Brave")
    assert freecad.read(s, "make a box 40 by 30 by 10") is None and freecad.read(s, "delete it") is None
    assert json.loads(freecad.read(s, "make a box 40 by 30 by 10 in FreeCAD").keys[1])[0]["do"] == "add"


@pytest.mark.parametrize("title, name", [("plate - FreeCAD 1.1.4", "plate"), ("* my part - FreeCAD 1.1.4", "my part"), ("* Unnamed - FreeCAD 1.1.4", ""), ("Unnamed1 - FreeCAD 1.1.4", ""), ("FreeCAD 1.1.4", "")])
def test_which_drawing_is_open(title, name):
    assert freecad._drawing(title) == name


def test_its_file_is_found_in_freecads_own_list(monkeypatch, tmp_path):
    there = tmp_path / "plate.FCStd"
    there.write_bytes(b"x")
    (tmp_path / "v1-1/Mod/Apollo").mkdir(parents=True)
    (tmp_path / "v1-1/user.cfg").write_text(f'<FCText Name="MRU0">{tmp_path / "gone.FCStd"}</FCText>\n<FCText Name="MRU1">{there}</FCText>', "utf-8")
    monkeypatch.setattr(freecad, "_homes", lambda: [tmp_path / "v1-1/Mod/Apollo"])
    assert freecad._recent("plate") == str(there) and freecad._recent("gone") == "" and freecad._recent("") == ""


@pytest.mark.parametrize("said, name, wish", [
    ("make a phone stand", "phone stand", {}), ("make a phone stand 90 wide", "phone stand", {"W": 90}), ("make a phone stand for my iPhone", "phone stand", {}), ("make a red box with a lid, 100 by 60 by 40", "box with a lid", {"W": 100, "D": 60, "H": 40}), ("make a box with a lid 80 by 60 by 30 with 3 mm walls", "box with a lid", {"W": 80, "D": 60, "H": 30, "T": 3}),
    ("make a wall hook with three hooks", "hook rail", {"N": 3}), ("make a gear with 30 teeth, 60 wide", "gear", {"N": 30, "W": 60}), ("fais un engrenage de 12 dents", "engrenage", {"N": 12}), ("make a pen holder 80 in diameter and 110 high", "pen holder", {"W": 80, "D": 80, "H": 110}), ("fais un porte clés", "porte clés", {}), ("I need a bracket", "bracket", {}),
])  # fmt: skip
def test_ready_parts_with_their_sizes(said, name, wish):
    what, sizes, _ = freecad.makes(said)
    assert freecad.ready(what, "N" in sizes) == name and sizes == wish and freecad.understood(said) == ("make",)


def test_every_ready_part_can_be_read():
    rows = {id(r): (n, r) for n, r in freecad._recipes().items()}
    assert len(rows) >= 41
    for name, lines in rows.values():
        assert freecad.plan(lines)["steps"], name


@pytest.mark.parametrize("line", ["+ box 1 2", "+ box 1 2 0", "import os", "+ box __import__ 1 2", "- cylinder 5 20", "+ spaceship 1 2 3", "+ box 1 2 3 at 0 0", "+ box 9**9 2 3"])
def test_a_plan_is_whole_or_nothing(line):
    with pytest.raises(ValueError):
        freecad.plan([line])


def test_what_he_has_not_is_said(monkeypatch, tmp_path):
    out, sent = _talk(monkeypatch, tmp_path, "make a hammer", "make a gear with 12 teeth")
    assert "I have no ready “hammer”. I have a phone stand" in out[0][1] and [o["do"] for o in sent] == ["build"] and sent[0]["steps"][0]["teeth"] == 12


def test_a_freecad_with_its_own_folder_gets_the_helper_there(monkeypatch, tmp_path):
    # Or a test writes into the FreeCAD of the user (it did, 2026-12-24).
    monkeypatch.setenv("FREECAD_USER_HOME", str(tmp_path))
    assert freecad._homes() == [tmp_path / "Mod" / "Apollo"]
