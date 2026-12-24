"""Drawing in Paint by voice (server/painting.py), with a made-up Paint that
takes the keys, and its clipboard. The user: "Draw a triangle" took 20 s;
"Put, this triangle in red" opened Fill, Watercolor and Escape (2026-12-23)."""

import asyncio
import functools
from dataclasses import fields

import pytest
import screens as S
from PIL import Image, ImageDraw
from world import Clip, World, living

from freefall.server import painting as P

T = S.T
VIEW = (0, 0, 900, 560)


def short(wish):
    plain = P.Wish("add")
    return {f.name: getattr(wish, f.name) for f in fields(wish) if getattr(wish, f.name) != getattr(plain, f.name)}


RED, BLUE, YELLOW, GREEN = (P.COLOURS[c] for c in ("red", "blue", "yellow", "green"))


@pytest.mark.parametrize("said, wish", [
    ("Draw a triangle.", {"thing": "triangle"}), ("draw a try angle", {"thing": "triangle"}), ("draw a red triangle in the middle", {"thing": "triangle", "ink": RED, "spot": (0.5, 0.5)}), ("draw a big blue circle at the top left", {"thing": "circle", "ink": BLUE, "size": 1.6, "spot": (0.0, 0.0)}), ("draw three stars", {"thing": "star", "many": 3}),
    ("draw a square of 200 pixels", {"thing": "square", "wide": 200.0}), ("draw a rectangle 300 by 100", {"thing": "rectangle", "wide": 300.0, "high": 100.0}), ("draw a filled green circle", {"thing": "circle", "ink": GREEN, "filled": True}), ("draw a line from the top left to the bottom right", {"thing": "line", "ends": ((0.0, 0.0), (1.0, 1.0))}),
    ("draw a wavy blue line at the bottom", {"thing": "line", "ink": BLUE, "line": "wavy", "spot": (0.5, 1.0)}), ("draw an arrow to the right", {"thing": "arrow", "line": "right"}), ("draw a house", {"thing": "house"}), ("draw a cat next to the house", {"thing": "cat", "side": "right", "beside": "house"}), ("draw a circle inside the square", {"thing": "circle", "side": "in", "beside": "square"}),
    ("dessine un triangle rouge", {"thing": "triangle", "ink": RED}), ("dessine un grand cercle bleu au milieu", {"thing": "circle", "ink": BLUE, "size": 1.6, "spot": (0.5, 0.5)}), ("dessine une maison", {"thing": "maison"}), ("a red circle", {"thing": "circle", "ink": RED}),
    ("Put, this triangle in red.", {"do": "change", "thing": "triangle", "ink": RED, "filled": True}), ("make it red", {"do": "change", "ink": RED, "filled": True}), ("mets-le en rouge", {"do": "change", "ink": RED, "filled": True}), ("fill the circle with yellow", {"do": "change", "thing": "circle", "ink": YELLOW, "filled": True}),
    ("make it bigger", {"do": "change", "size": 1.4}), ("twice as big", {"do": "change", "size": 2}), ("plus petit", {"do": "change", "size": 1 / 1.4}), ("move it to the left", {"do": "change", "move": (-180, 0)}), ("move it up 100 pixels", {"do": "change", "move": (0, -100.0)}), ("déplace-le à droite", {"do": "change", "move": (180, 0)}),
    ("put it in the middle", {"do": "change", "spot": (0.5, 0.5)}), ("put the cat under the tree", {"do": "change", "thing": "cat", "side": "under", "beside": "tree"}), ("rotate it 45 degrees", {"do": "change", "turn": 45.0}), ("erase the circle", {"do": "erase", "thing": "circle"}), ("efface le cercle", {"do": "erase", "thing": "cercle"}), ("erase it", {"do": "erase"}),
    ("clear the page", {"do": "clear"}), ("efface tout", {"do": "clear"}), ("make the background blue", {"do": "back", "ink": BLUE}), ("another one", {"do": "copy"}), ("write hello", {"do": "text", "text": "hello"}), ("write my name is Davis in red at the bottom", {"do": "text", "text": "my name is Davis", "ink": RED, "spot": (0.5, 1.0)}), ("écris bonjour en haut", {"do": "text", "text": "bonjour", "spot": (0.5, 0.0)}),
])  # fmt: skip
def test_what_is_meant(said, wish):
    found = P.match(said)
    assert found is not None and len(found) == 1 and short(found[0]) == wish


@pytest.mark.parametrize("said", ["open the file menu", "make a new file", "put the music on", "make it full screen", "draw attention to it", "save it", "draw a conclusion", "add a door to the house", "undo", "close it", "make a phone call", "put it on my desktop", "what time is it", "", "draw a line under this subject and move on with your life"])
def test_what_is_something_else(said):
    assert P.match(said) is None


def test_a_picture_of_several_things():
    found = P.match("draw a house with a tree next to it and a sun at the top right")
    assert [w.thing for w in found] == ["house", "tree", "sun"] and found[1].beside == "it" and found[2].spot == (1.0, 0.0)


def test_every_small_picture_can_be_read_and_drawn():
    seen = {id(parts): (name, wide, parts) for name, (wide, parts) in P.library().items()}
    assert len(seen) >= 70
    for name, wide, parts in seen.values():
        out = P.paint(Image.new("RGB", (int(200 * wide) + 40, 240), "white"), P.Thing(name, parts, 20, 20, 200 * wide, 200))
        assert out.convert("L").point(lambda v: 255 if v < 250 else 0).getbbox(), name


def page(*story):
    p, out = P.Page(Image.new("RGB", (900, 560), "white")), []
    for said in story:
        out.append(P.do(p, P.match(said), VIEW))
    return p, out


def test_make_it_red_is_the_same_triangle_filled():
    p, _ = page("draw a triangle", "put this triangle in red")
    (t,) = p.things
    assert t.filled and p.shown().getpixel((int(t.x + t.w / 2), int(t.y + t.h * 0.7))) == (0xD9, 0x2B, 0x2B)


def test_where_things_go():
    p, _ = page("draw a house", "draw a tree to the left of the house", "draw a small circle at the bottom right", "draw a cat next to the house")
    house, tree, circle, cat = p.things
    assert tree.x + tree.w <= house.x and circle.x > 600 and circle.y > 300 and cat.x >= house.x + house.w
    assert all(t.x >= 0 and t.y >= 0 and t.x + t.w <= 900 and t.y + t.h <= 560 for t in p.things)


def test_the_first_is_in_the_middle_and_the_next_not_on_top_of_it():
    p, _ = page("draw a circle", "draw a square", "draw a star")
    a, b, c = (t.box for t in p.things)
    assert abs((a[0] + a[2]) / 2 - 450) < 2
    for q, r in ((a, b), (a, c), (b, c)):
        assert min(q[2], r[2]) <= max(q[0], r[0]) or min(q[3], r[3]) <= max(q[1], r[1])


def test_what_the_user_drew_stays_when_mine_changes():
    p, _ = page("draw a circle")
    p.now = p.shown()
    his = p.now.copy()
    ImageDraw.Draw(his).rectangle((10, 10, 60, 60), fill="green")
    q = P.met(p, his)
    P.do(q, P.match("erase the circle"), VIEW)
    out = q.shown()
    assert out.getpixel((30, 30)) == (0, 128, 0) and out.convert("L").point(lambda v: 255 if v < 250 else 0).getbbox() == (10, 10, 61, 61)


def test_after_ctrl_z_he_knows_what_is_there():
    p, _ = page("draw a circle")
    p.now = p.shown()
    was = (p.now, list(p.things), p.under)
    P.do(p, P.match("draw a star"), VIEW)
    p.now, p.before = p.shown(), [was]
    assert [t.name for t in P.met(p, was[0]).things] == ["circle"]


def test_a_picture_goes_over_the_clipboard_and_back():
    im = Image.new("RGB", (123, 45), "white")
    ImageDraw.Draw(im).line((0, 0, 122, 44), fill="red")
    assert P.same(P.from_dib(P.to_dib(im)), im) and P.from_dib(b"") is None


# ------------------------------------------------- the whole way, a made-up Paint


class Paint(World):
    def line(self, line):
        if line.startswith("press "):
            self.did.append(line)
            self.clip.pressed(line[6:])
            return None
        return super().line(line)


SCREEN = [("menuitem", "Fichier", 10, 32, 60, 20), T("Accueil", 80, 32), T("Affichage", 160, 32), T("Coller", 30, 80), T("Pinceaux", 300, 80), ("button", "Triangle", 420, 60, 24, 24), ("button", "Rouge", 900, 60, 20, 20)]


def waits(f):
    @functools.wraps(f)
    def go(*a, **k):
        return asyncio.run(asyncio.wait_for(f(*a, **k), 40))

    return go


def paint():
    w = Paint("mspaint", {"mspaint": SCREEN, "Discord": [T("Amis", 100, 90)]}, {}, "mspaint", windows=[("Discord", "#general")])
    w.clip = Clip()
    return w


def inked(im):
    return im.convert("L").point(lambda v: 255 if v < 250 else 0).getbbox()


@waits
async def test_from_the_sentence_to_the_picture(monkeypatch, tmp_path):
    w = paint()
    async with living(w, monkeypatch, "ollama:test", tmp_path) as (s, ask):
        for said, told in (("Draw a triangle.", "A triangle."), ("Put, this triangle in red.", "Done."), ("make it bigger", "Done."), ("draw a small star at the top right", "A star."), ("move it to the left", "Done."), ("write hello at the bottom", "hello"), ("erase the triangle", "gone")):
            before = w.clip.paper
            _, says = await ask(said)
            assert told in says and not P.same(before, w.clip.paper), (said, says)
    assert w.clip.held == [(13, b"what the user copied")]


@waits
async def test_when_paint_does_not_take_it_he_says_so(monkeypatch, tmp_path):
    w = paint()
    w.clip.deaf = True
    async with living(w, monkeypatch, "ollama:test", tmp_path) as (s, ask):
        _, says = await ask("Draw a triangle.")
    assert "did not take it" in says and inked(w.clip.paper) is None and w.clip.held == [(13, b"what the user copied")]


@waits
async def test_undo_and_then_on(monkeypatch, tmp_path):
    w = paint()
    async with living(w, monkeypatch, "ollama:test", tmp_path) as (s, ask):
        await ask("draw a circle")
        one = w.clip.paper
        await ask("draw a square")
        await ask("undo")
        assert P.same(w.clip.paper, one), w.did
        await ask("make it blue")
        assert [t.name for t in P._pages[next(iter(P._pages))].things] == ["circle"]


# ------------------------------------------------------- what is in no list


@pytest.mark.parametrize("said, name", [("draw a unicorn", "unicorn"), ("Draw a big green unicorn at the top left.", "unicorn"), ("dessine un hamster", "hamster"), ("draw me a wizard please", "wizard"), ("draw the Eiffel Tower", "eiffel tower"), ("draw a picture of a wizard", "wizard")])
def test_a_thing_that_is_in_no_list(said, name):
    assert P.match(said) is None
    (wish,) = P.match(said, True)
    assert wish.thing == name and wish.more["new"] == name


@pytest.mark.parametrize("said, name", [("draw a dragon", "dragon"), ("dessine un dinosaure", "dinosaure"), ("sketch a cup of coffee", "cup of coffee"), ("draw a picture of my cat", "cat"), ("draw a red bike", "bike"), ("draw a football", "football"), ("draw a pirate ship and a shark", "pirate ship"), ("draw two penguins", "penguin")])
def test_more_things_he_can_draw(said, name):
    assert P.match(said)[0].thing == name


@pytest.mark.parametrize("said", ["draw a conclusion", "draw attention to it", "draw a card", "draw something", "draw it on the right", "draw with the brush", "draw what you want", "open the file menu", "draw a line under this subject and move on with your life", "a unicorn", "close the dragon"])
def test_what_is_no_thing_to_draw(said):
    assert P.match(said, True) is None


@waits
async def test_he_says_what_he_cannot_draw_and_what_he_can(monkeypatch, tmp_path):
    w = paint()
    async with living(w, monkeypatch, "ollama:test", tmp_path) as (s, ask):
        did, says = await ask("draw a unicorn")
    assert "I can't draw a unicorn yet. I can draw a" in says and inked(w.clip.paper) is None and not did and len(says) < 160


def test_a_name_that_is_nearly_one_is_named_first():
    assert "I can draw an elephant," in P.cannot("elefant")


def test_he_calls_the_program_by_the_name_people_have_for_it():
    """ "Looking at Mspaint." was said for real on 2026-12-24."""
    from freefall.server import company

    assert [company._called(a) for a in ("Mspaint", "godot.windows.opt.tools.64", "Discord")] == ["Paint", "Godot", "Discord"]


def test_do_not_is_no_drawing():
    # "I can't draw a not save yet", with Paint's own question in front.
    assert P.re.match(P._DRAW, "do not save", P.re.I) is None and P.re.match(P._DRAW, "do a dragon", P.re.I)

# In the words people use (2026-12-24): 64 of 89 were taken for something, some of them for the wrong thing.
IN_OTHER_WORDS = [
    ("I want a blue square on the left", [("add", "square")]),
    ("put a yellow star in the top right corner", [("add", "star")]),
    ("put a cloud above the house", [("add", "cloud")]),
    ("draw a row of five hearts", [("add", "heart")]),
    ("draw a sun in the corner", [("add", "sun")]),
    ("add a second circle next to the first one", [("add", "circle")]),
    ("draw the same thing on the right", [("copy", "")]),
    ("copy the circle to the right", [("copy", "circle")]),
    ("give it a black outline", [("change", "")]),
    ("give the house a red outline", [("change", "house")]),
    ("make the outline thicker", [("change", "")]),
    ("flip it", [("change", "")]),
    ("flip the car horizontally", [("change", "car")]),
    ("mirror the picture", [("picture", "mirror")]),
    ("turn the picture black and white", [("picture", "grey")]),
    ("invert the colours", [("picture", "negative")]),
    ("draw a border around the picture", [("add", "frame")]),
    ("draw a tic tac toe board", [("add", "grid")]),
    ("draw a grid of 4 by 2", [("add", "grid")]),
    ("draw a speech bubble that says hi", [("add", "speech bubble"), ("text", "")]),
    ("draw a red car on a green field", [("add", "ground"), ("add", "car")]),
    ("draw a cat on a blue background", [("back", ""), ("add", "cat")]),
    ("draw a landscape with mountains and a sun", [("add", "mountains"), ("add", "sun")]),
    ("make the house blue and the car red", [("change", "house"), ("change", "car")]),
    ("dessine une maison avec un soleil", [("add", "maison"), ("add", "soleil")]),
    ("draw something funny", [("any", "")]),
    ("what can you draw", [("list", "")]),
]


@pytest.mark.parametrize("said, ours", IN_OTHER_WORDS)
def test_in_other_words(said, ours):
    assert [(w.do, w.thing) for w in P.match(said) or P.match(said, True)] == ours


def drawn(*said, size=(900, 540)):
    from PIL import Image

    page = P.Page(Image.new("RGB", size, "white"))
    page.now, told = page.under, []
    for one in said:
        told.append(P.do(page, P.match(one) or P.match(one, True), (0, 0, *size)))
        page.now = page.shown()
    return page, told


def test_the_words_the_place_and_the_colour():
    (one,) = P.match("write happy birthday at the top in red")
    assert (one.text, one.spot, one.ink) == ("happy birthday", (0.5, 0.0), P.colour("red"))


def test_what_stands_upright_keeps_its_ends():
    """An arrow that points down had no head: its tile was cut off (seen in a picture, 2026-12-24)."""
    page, _ = drawn("draw an arrow pointing down")
    im, (left, top, right, bottom) = page.now.convert("L"), page.now.convert("L").point(lambda v: 255 if v < 128 else 0).getbbox()
    assert bottom - top > 380 and right - left > 30, (left, top, right, bottom)
    assert im.size == (900, 540)


def test_a_scene_stands_on_its_ground_in_the_middle():
    page, told = drawn("draw a red car on a green field")
    car = page.things[-1]
    assert [t.name for t in page.things] == ["ground", "car"] and told == ["A red car."]
    assert abs(car.x + car.w / 2 - 450) < 5 and car.y + car.h < 540


def test_outline_mirror_and_the_whole_picture():
    page, told = drawn("draw a red circle with a blue outline")
    assert page.things[0].rim == P.colour("blue") and page.things[0].filled
    page, told = drawn("draw a car", "flip it", "flip it", "flip it")
    assert page.things[0].flip == "x"
    page, told = drawn("draw a red circle in the top left corner", "mirror the picture")
    assert page.now.convert("L").point(lambda v: 255 if v < 200 else 0).getbbox()[0] > 450 and told[-1] == "Left and right are changed over."


def test_a_part_that_cannot_be_coloured_alone_is_told():
    assert drawn("draw a house with a green roof")[1] == ["A house. I can't change its roof on its own."]
    assert drawn("draw a house", "make the house blue and the roof brown")[1][1] == "Done. I can't change its roof on its own."


@pytest.mark.parametrize("said", ["start a new picture", "new page", "give me a blank page", "nouvelle image", "start over"])
def test_a_new_picture(said):
    assert [w.do for w in P.match(said)] == ["clear"]


def test_the_file_that_is_open_is_told_when_the_page_is_emptied():
    assert P._file_of({"title": "cat.png - Paint"}) == "cat.png"
    assert P._file_of({"title": "Untitled - Paint"}) == P._file_of({"title": "Sans titre - Paint"}) == P._file_of(None) == ""
