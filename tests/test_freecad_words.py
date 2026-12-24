"""Plain shapes in any words, with their sizes (the user's test of 0.4.5: "a 20
by 20mm square with an extrusion of 5mm" took 38 s of clicking, for nothing)."""

import pytest

from freefall.server import freecad

SHAPES = [
("Can you make a 20 by 20mm square with an extrusion of 5mm?","box",[20,20,5]),("a 20 by 20 mm square with an extrusion of 5","box",[20,20,5]),("make a square of 20 by 20 extruded by 5","box",[20,20,5]),("make a square 20 by 20 and extrude it 5 mm","box",[20,20,5]),("draw a 30 mm square and extrude it by 10","box",[30,30,10]),
("a rectangle of 40 by 20 with a height of 3","box",[40,20,3]),("make a rectangle 40 by 20, 3 thick","box",[40,20,3]),("create a circle 30 wide extruded 4 mm","cylinder",[30,30,4]),("make a circle of 25 mm and extrude it 6","cylinder",[25,25,6]),("a circle with a diameter of 12 extruded to 40","cylinder",[12,12,40]),("make a circle with a radius of 10 with an extrusion of 5","cylinder",[20,20,5]),
("a tube 30 wide, 2 thick, 50 long","tube",[30,30,50]),("a tube 30 wide 50 long with 2 mm walls","tube",[30,30,50]),("make a pipe 20 in diameter and 100 long","tube",[20,20,100]),("make a box 60 by 40 by 20","box",[60,40,20]),("a box of 60 40 20","box",[60,40,20]),("make a box with a length of 20, a width of 20 and a height of 5","box",[20,20,5]),("box length 20 width 20 height 5","box",[20,20,5]),
("make a plate, 100 by 50, 4 mm thick","box",[100,50,4]),("can you make me a cube of two centimeters please","box",[20,20,20]),("I want a cylinder 10 in diameter and 30 tall","cylinder",[10,10,30]),("I need a 20 by 20 by 5 block","box",[20,20,5]),("could you create a sphere with a 15 mm radius","sphere",[30,30,30]),("make a disc of 50 with a thickness of 3","cylinder",[50,50,3]),("a cone 20 wide and 40 high","cone",[20,20,40]),
("make a hexagon 20 wide extruded 8","prism",[20,20,8]),("make a triangle 20 wide with an extrusion of 5","prism",[20,20,5]),("a ring 40 wide and 5 thick","torus",[40,40,5]),("make a square, 20 by 20, extrusion 5","box",[20,20,5]),("20 by 20 square, 5 mm extrusion","box",[20,20,5]),("make a square that is 20 by 20 and 5 millimeters high","box",[20,20,5]),
("fais un carré de 20 par 20 avec une extrusion de 5 mm","box",[20,20,5]),("un carré de 20 par 20 extrudé de 5","box",[20,20,5]),("crée un rectangle de 40 par 20 et extrude-le de 3","box",[40,20,3]),("fais un cercle de 30 de diamètre extrudé de 4","cylinder",[30,30,4]),("fais une boîte de 60 par 40 par 20","box",[60,40,20]),("un cube de 3 cm","box",[30,30,30]),("je veux un cylindre de 10 de diamètre et 30 de haut","cylinder",[10,10,30]),("un tube de 30 de large, 50 de long, parois de 2","tube",[30,30,50]),("fais un disque de 50 épaisseur 3","cylinder",[50,50,3]),
("make a 20 by 20 millimeter square with an extrusion of 5 millimeter","box",[20,20,5]),("make a twenty by twenty square with an extrusion of five","box",[20,20,5]),("make a square 2 cm by 2 cm, 5 mm thick","box",[20,20,5]),("Can you do a 20 by 20 mm square, and then extrude it to 5 mm?","box",[20,20,5]),("Okay, so make a 20 by 20 square with extrusion of 5","box",[20,20,5]),("Can you make a 20 by 20mm square with an extraction of 5mm?","box",[20,20,5]),("make a 20x20x5 square","box",[20,20,5]),("make a square of 20 with 5 of height","box",[20,20,5]),("make a 20 by 20 squared with an extension of 5 mm","box",[20,20,5]),("make a cylinder with diameter 10 height 30","cylinder",[10,10,30]),
("a block 20 by 20 and 5 high","box",[20,20,5]),("give me a flat plate 80 by 60","box",[80,60,3]),("make a wall 100 long, 3 thick and 40 high","box",[100,3,40]),("make a beam 200 long 10 by 10","box",[200,10,10]),("a pin 5 wide and 20 long","cylinder",[5,5,20]),("make a ball 30 mm across","sphere",[30,30,30]),("a square 20 by 20 pulled up 5","box",[20,20,5]),("make a square 20 mm on each side and 5 mm deep","box",[20,20,5]),
]  # fmt: skip


@pytest.mark.parametrize("said, kind, size", SHAPES)
def test_a_shape_and_its_sizes(said, kind, size):
    ops = freecad.match(said)
    assert ops and len(ops) == 1 and ops[0]["do"] == "add" and ops[0]["kind"] == kind and [round(v) for v in ops[0]["size"]] == size, ops


@pytest.mark.parametrize("said", ["make a square dance", "raise the volume 5", "make a wall hook", "draw a circle around the word", "make a circle of friends", "a square meal", "extrude", "what is an extrusion of 5"])
def test_no_shape(said):
    assert not [o for o in freecad.match(said) or [] if o["do"] == "add"]


def _look(*names):
    return {"objects": [{"name": n, "kind": "part", "size": [10, 10, 10], "color": "#cccccc", "volume": 1.0, "selected": False, "shown": True} for n in names]}


@pytest.mark.parametrize("said, who", [
    ("Ok, delete the current body.", ["Body"]), ("Yeah, delete, body.", ["Body"]), ("I can still see body, so it was not deleted.", ["Body"]), ("the body is still there", ["Body"]), ("body was not deleted", ["Body"]), ("supprime le corps actuel", ["Body"]), ("je vois encore body", ["Body"]),
    ("delete the body please", ["Body"]), ("I can still see the plate", ["Plate"]), ("delete it", ["Plate"]), ("delete everything", ["Body", "Plate"]),
])  # fmt: skip
def test_which_part_is_deleted(monkeypatch, said, who):
    """“Body” was there and he said there is no “current body”; and the last one made is not the body."""
    monkeypatch.setattr(freecad, "_last", [])
    ops, look = freecad.match(said), _look("Body", "Plate")
    assert [o["do"] for o in ops] == ["delete"] and freecad.settle(ops[0], look)["who"] == who


def test_what_is_still_there_is_not_told_as_gone(monkeypatch):
    import asyncio
    from types import SimpleNamespace as N

    from freefall.instant import InstantError
    from freefall.server import windows_tasks

    async def ask(pid, what, most=0, **more):
        return _look("Body") if what == "look" else {"new": [], "failed": []}

    async def same(pid, look):
        return look

    monkeypatch.setattr(windows_tasks, "check", lambda s: None)
    monkeypatch.setattr(freecad, "ask", ask)
    monkeypatch.setattr(freecad, "renew", same)
    monkeypatch.setattr(freecad, "linked", lambda: 7)
    session = N(platform="windows", owner=True, front_app=lambda: "freecad")
    with pytest.raises(InstantError, match="could not delete “Body”"):
        asyncio.run(freecad.run(session, None, freecad.read(session, "delete the body")))


@pytest.mark.parametrize(
    "said, plain",
    [
        ("Make a cylinder 20 white and 50 hi.", "Make a cylinder 20 wide and 50 high"),
        ("a tube 30 wide, 2 sick, 50 lung", "a tube 30 wide, 2 thick, 50 long"),
        ("Make a bucks 40 buy 30 bye 10", "Make a box 40 by 30 by 10"),
        ("A 20 by 20 square with an extra John of 5", "A 20 by 20 square, 5 high"),
        ("make a corn 30 wide", "make a cone 30 wide"),
    ],
)
def test_words_beside_a_size(said, plain):
    assert freecad._plain(said) == plain


@pytest.mark.parametrize("said", ["I think 3 times about it", "open the calendar 2025", "what is a desk", "hide 2 of them", "why is it sick", "make me a list of 5 books", "I read 3 books", "say hi to 2 friends", "write 3 lines", "play 2 songs"])
def test_words_that_stay(said):
    assert freecad.heard(said) == said and freecad.match(said) is None


# In the words people use (2026-12-24): 71 of 95 were understood, four of them wrongly.
@pytest.mark.parametrize(
    "said, ours",
    [
        ("cut it in half", {"do": "slice", "who": "it"}),
        ("split the box into two parts", {"do": "slice", "who": "the box"}),
        ("cut off the top 10 mm", {"do": "slice", "who": "it", "side": "top", "by": 10.0}),
        ("shave 2 mm off the bottom", {"do": "slice", "who": "it", "side": "under", "by": 2.0}),
        ("enlève 5 mm du haut", {"do": "slice", "who": "it", "side": "top", "by": 5.0}),
        ("mirror it", {"do": "mirror", "who": "it", "axis": "x"}),
        ("make a mirrored copy of the hook", {"do": "mirror", "who": "the hook", "axis": "x", "copy": True}),
        ("lay it flat", {"do": "lay", "who": "it", "how": "flat"}),
        ("stand the hook up", {"do": "lay", "who": "the hook", "how": "up"}),
        ("put a lid on it", {"do": "lid", "who": "it"}),
        ("fais un couvercle pour la boîte", {"do": "lid", "who": "la boîte"}),
        ("write John on it", {"do": "words", "text": "John", "face": "top"}),
        ("put raised letters on the front that say HELLO", {"do": "words", "text": "HELLO", "face": "front", "raise": True}),
        ("engrave “Best mum” on the front, 8 mm high and 2 deep", {"do": "words", "text": "Best mum", "face": "front", "size": 8.0, "deep": 2.0}),
        ("grave Anna dessus", {"do": "words", "text": "Anna", "face": "top"}),
        ("add another hole next to it", {"do": "hole", "face": "top", "next": True}),
        ("put four screw holes in it", {"do": "hole", "face": "top", "wide": 4.5, "where": "corners", "count": 4}),
        ("round only the top edges", {"do": "round", "by": 2.0, "edges": "top"}),
        ("make it hollow with 2 mm walls and open on top", {"do": "hollow", "wall": 2.0, "who": "it"}),
        ("I want a box that is 5 centimetres long, 3 wide and 2 high", {"do": "add", "kind": "box", "size": [50.0, 30.0, 20.0]}),
        ("make a pipe 30 outside and 26 inside, 100 long", {"do": "add", "kind": "tube", "size": [30.0, 30.0, 100.0], "thick": 2.0}),
        ("make five of them in a row", {"do": "copy", "who": "it", "count": 5, "side": "right"}),
        ("rends-le deux fois plus long", {"do": "set", "who": "it", "times": [2, 1, 1]}),
    ],
)
def test_in_the_words_people_use(said, ours):
    (op,) = freecad.match(said)
    assert op == ours


@pytest.mark.parametrize(
    "said",
    ["put the music down", "put the volume up", "mirror my screen", "mirror my screen to the TV", "split the screen in half", "cut the volume in half", "put Spotify down", "put a cover on the song", "write a letter to Anna", "write hello", "write a message to John on Discord", "carve a pumpkin", "reflect on this", "set it up", "how much material do we need for the exam"],
)
def test_that_is_not_for_the_drawing(said):
    assert freecad.understood(said) is None


def test_questions_about_printing():
    look = {"objects": [{"name": "Box", "size": [60, 40, 20], "volume": 48000, "holes": 0, "shown": True, "selected": False, "kind": "box"}], "count": 1}
    assert freecad.understood("is it printable") == freecad.understood("how much plastic does it need") == ("ask",)
    assert "fits on a usual printer" in freecad.answers("is it printable", look) and "60 g" in freecad.answers("how much plastic does it need", look).replace("59.5", "60")
    look["objects"][0]["size"] = [400, 40, 20]
    assert "too big" in freecad.answers("is it printable", look)


def test_my_name_is_asked_for():
    with pytest.raises(Exception, match="Which name"):
        freecad.settle(freecad.match("engrave my name on top")[0], {"objects": []})


def test_a_wheel_has_its_hole():
    assert freecad.makes("make a wheel with a hole in the middle")[0] == "wheel"
    what, wish, _ = freecad.makes("make a wheel 80 wide with an 8 mm hole in the middle")
    assert (what, wish["W"], wish["T"]) == ("wheel", 80, 8)


def test_the_size_of_the_part_that_is_named():
    """"What is the size of the box" told the lid's (seen in the real FreeCAD, 2026-12-24)."""
    part = lambda name, size, chosen=False: {"name": name, "size": size, "volume": 1000, "holes": 0, "shown": True, "selected": chosen, "kind": "box"}  # noqa: E731
    look = {"objects": [part("Box", [60, 40, 30]), part("Lid", [60, 40, 5], True)], "count": 2}
    for said in ("what is the size of the box", "how big is the box", "what are the dimensions of the box", "how high is the box", "what does the box weigh"):
        assert freecad.answers(said, look).startswith("Box"), said
    assert freecad.answers("how big is it", look).startswith("Lid") and freecad.answers("how much plastic does the lid need", look).startswith("Lid")
    with pytest.raises(Exception, match="hook"):
        freecad.answers("how big is the hook", look)


@pytest.mark.parametrize(
    "said, op",
    [
        ("countersink the holes", {"do": "sink"}),
        ("make the holes countersunk", {"do": "sink"}),
        ("counter sink them", {"do": "sink"}),
        ("fraise les trous", {"do": "sink"}),
        ("drill a countersunk hole", {"do": "hole", "face": "top", "wide": 5.0, "sink": True}),
        ("drill four countersunk M4 holes in the corners", {"do": "hole", "face": "top", "wide": 4.5, "where": "corners", "count": 4, "sink": True}),
    ],
)
def test_countersunk_holes(said, op):
    assert freecad.match(said) == [op]
