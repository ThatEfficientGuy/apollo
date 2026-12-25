"""“How do I …” in FreeCAD: the usual ways are written down (freecad_help.md).
Here: which one is told, and that what he offers to say is understood.
test_freecad_window.py looks every command up in FreeCAD itself."""

import asyncio

from types import SimpleNamespace

import pytest

from freefall.server import freecad

ASKED = [
    ("How do I make a pocket?", "> Pocket."), ("how can I cut a hole for a screw", "> Hole."), ("how do I make a thread", "> Hole."), ("How do I make the edges round?", "Dress-Up Features > Fillet"), ("how do I round the corners", "> Fillet"),
    ("how do I make a hollow box", "> Thickness"), ("how do I repeat this hole in a circle", "Polar Pattern"), ("how do I make five holes in a row", "Linear Pattern"), ("How do I draw a slot?", "Geometries > Slot"), ("how do I put two parts together", "Boolean > Union"),
    ("how do I save it for my 3D printer", "File > Export"), ("how do I make both lines the same length", "Equal Constraint"), ("how do I leave this sketch", "Leave Sketch"), ("how do I find out why my sketch is not closed", "Validate Sketch"), ("how do I draw on top of the box", "Click the flat side"),
    ("What's the difference between a pad and a pocket?", "cuts it away"), ("Comment je fais un trou ?", "> Pocket."), ("how do I turn a drawing into a round thing like a vase", "Revolve"), ("How do I change the color of the part?", "View > Appearance"), ("How do I put text on it?", "Shape From Text"),
    ("how do I extrude this", "> Pad."), ("how do I make it higher", "Double-click"), ("how can I delete a constraint", "press Delete"), ("how do I cut the cylinder out of the box", "Boolean > Cut"), ("how do I open an STL and change it", "Shape From Mesh"),
    ("how do I mirror this", "> Mirror"), ("how do I make a gear", "Involute Gear"), ("how do I see it from the top", "Press 1 to 6"), ("how do I move the part", "straight arrows|pull the arrows"), ("how do I start a new sketch", "New Sketch"),
    ("how do I go back to Part Design", "View > Workbench"), ("how do I go back", "Ctrl + Z"), ("how do I make a technical drawing with dimensions on paper", "TechDraw"), ("how do I make a hexagon", "Polygon"), ("how do I trim a line", "Trim Edge"), ("how do I give the line an exact length", "press D"), ("comment arrondir les coins", "> Fillet"), ("how do I use an existing edge", "External Projection"), ("how do I make a construction line", "Toggle Construction Geometry"),
]  # fmt: skip


@pytest.mark.parametrize("said, told", ASKED)
def test_the_way_that_is_told(said, told):
    assert freecad.understood(said) in (("how",), ("where",))
    way = freecad.way(said)
    assert way is not None and any(t in way[0] for t in told.split("|")), way


def test_what_he_offers_to_do_is_understood(monkeypatch):
    session = SimpleNamespace(platform="windows", owner=True, front_app=lambda: "FreeCAD", cfg=None)
    monkeypatch.setattr(freecad, "linked", lambda: 1)
    for words, told, say in freecad.ways():
        assert told.endswith("."), told
        assert not say or freecad.understood(say) is not None or freecad.read(session, say) is not None, say
        assert len(told.split()) <= 48, (len(told.split()), told)
    assert len(freecad.ways()) > 45


def test_an_answer_needs_no_model():
    told = asyncio.run(freecad.helped(None, "how do I round the edges", {}, []))
    assert told.endswith("Or say “round the edges by 2 mm” and I do it.") and told.startswith("Click the edges")


ROWS = [{"path": p.split(" > "), "tip": "", "keys": "", "on": True} for p in ("Part Design > Subtractive Features > Pocket", "Part Design > Dress-Up Features > Fillet", "Sketch > New Sketch", "Sketch > Geometries > Arc From 3 Points", "Hexagon", "Tools > Measure")]


def test_a_command_that_does_not_exist_is_not_told():
    right = "Click the side, then Sketch > New Sketch. Then choose Part Design > Subtractive Features > Pocket. Use Tools > Measure."
    assert freecad.true_names(right, ROWS) == right
    assert freecad.true_names("Select Sketcher workbench > Hexagon.", ROWS) == "Select Sketcher workbench > Hexagon."
    assert freecad.true_names("First, select both boxes. Then use Part Design > Move Object To and choose the face.", ROWS) == "First, select both boxes."


def test_the_names_stay_in_french(monkeypatch):
    from freefall.server import lesson

    async def model(session, system, user, most):
        assert "Pocket" not in user and "Ctrl" not in user
        return user.replace("Click the edges with", "Cliquez sur les bords avec").replace("held, then", "enfoncé, puis")

    monkeypatch.setattr(lesson, "_model", model)
    told = asyncio.run(freecad.helped(None, "comment arrondir les coins", {}, []))
    assert told.startswith("Cliquez sur les bords avec Ctrl enfoncé, puis Part Design > Dress-Up Features > Fillet"), told

    async def loses(session, system, user, most):
        return "Cliquez sur le gouffre."

    monkeypatch.setattr(lesson, "_model", loses)
    assert asyncio.run(freecad.helped(None, "comment arrondir les coins", {}, [])).startswith("Click the edges")
