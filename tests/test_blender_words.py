"""Blender in the words people use (80 sentences, 2026-12-24): "make the
animation longer" went for an object called "the animation"."""

import pytest

from freefall.server import blender


def row(name, kind, light="", **more):
    return {"name": name, "type": kind, "shape": "", "light": light, "selected": False, "hidden": False, "at": [0, 0, 0], "size": [1, 1, 1], "color": None, "group": "", **more}


@pytest.mark.parametrize(
    "said, op",
    [
        ("make the animation longer", {"do": "pace", "times": 1.5}),
        ("make the animation twice as fast", {"do": "pace", "times": 0.5}),
        ("make the animation 5 seconds long", {"do": "pace", "seconds": 5.0}),
        ("go to the first frame", {"do": "play", "to_frame": "first"}),
        ("write hello in 3D", {"do": "add", "kind": "text", "text": "Hello"}),
        ("make the text thicker", {"do": "set", "who": "the text", "deeper": 2.0}),
        ("the monkey is too dark", {"do": "set", "who": "the lights", "stronger": 1.8}),
        ("the scene is too bright", {"do": "set", "who": "the lights", "stronger": 0.55}),
        ("make five of them in a row", {"do": "copy", "who": "it", "count": 4}),
        ("make two copies of it", {"do": "copy", "who": "it", "count": 2}),
        ("turn it around", {"do": "set", "who": "it", "turn": [0, 0, 180]}),
        ("make it smoother", {"do": "set", "who": "it", "smooth": True}),
        ("take a picture of it", {"do": "render"}),
    ],
)
def test_in_the_words_people_use(said, op):
    assert blender.match(said) == [op]
    assert blender.checked({**op, "who": ["Cube"]} if "who" in op else op)["do"] == op["do"]


@pytest.mark.parametrize("said", ["the screen is too dark", "the video is too bright", "too dark"])
def test_that_is_not_about_the_lamps(said):
    assert blender.match(said) is None


def test_the_lights_are_all_the_lamps():
    look = {"objects": [row("Cube", "mesh"), row("Light", "light", "point"), row("Sun", "light", "sun")]}
    assert blender.resolve("the lights", look) == ["Light", "Sun"]
    assert blender.resolve("the light", look) == ["Light"]
