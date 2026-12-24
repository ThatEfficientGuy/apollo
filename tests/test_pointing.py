"""“Click on this” with the pointer resting on it, double and right clicks by name (server/pointing.py)."""

import asyncio

import pytest
import screens as S
from world import World, living

from freefall.server import pointing, recollect
from freefall.server.pointing import Here


@pytest.mark.parametrize("said, wanted", [
    ("click on this", Here("click")), ("Okay, so to open North Guard, you need to click on this.", Here("click", "open North Guard")), ("click here", Here("click")), ("double click on this", Here("double")), ("clique ici", Here("click")), ("clique là-dessus", Here("click")),
    ("right click here", Here("right")), ("click where my mouse is", Here("click")), ("fais un clic droit ici", Here("right")), ("press this button", Here("click")), ("can you click there", Here("click")), ("pour ouvrir Northgard, il faut cliquer ici", Here("click", "ouvrir Northgard")), ("click on that", Here("click")),
])  # fmt: skip
def test_what_the_pointer_is_on(said, wanted):
    assert pointing.here(said) == wanted


@pytest.mark.parametrize("said", ["click on the library", "click on it", "click on this page's first link", "this is good", "press enter", "press escape", "click and drag", "I clicked on this yesterday", "don't click on this", "what happens if I click on this"])
def test_that_is_something_else(said):
    assert pointing.here(said) is None


@pytest.mark.parametrize("said, how", [
    ("Double click on the library.", ("double", "click on the library")), ("right click on the file", ("right", "click on the file")), ("double-clique sur la bibliothèque", ("double", "click on la bibliothèque")), ("clique droit sur le fichier", ("right", "click on le fichier")), ("click on the library", None),
])  # fmt: skip
def test_how_to_click(said, how):
    assert pointing.how(said) == how


def test_click_and_play_is_click_on_play():
    assert pointing.mended("Then click and play.") == "click on play" and pointing.mended("clique et jouer") == "clique sur jouer"
    assert pointing.mended("click and drag") == "click and drag" and pointing.mended("click on the video and play it") == "click on the video and play it"


def talk(monkeypatch, tmp_path, w, *asked):
    async def run():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            return [await ask(a) for a in asked], s

    return asyncio.run(asyncio.wait_for(run(), 60))


def game(at=None):
    w = World("Steam", {"start": [*S.STEAM_GAME, S.T("JOUER", 472, 482)], "library": S.STEAM_LIBRARY}, {"BIBLIOTHÈQUE": "library"})
    w.pointer = at
    return w


def middle(name):
    kind, text, x, y, *size = next(r for r in S.STEAM_GAME if r[1] == name)
    return x + (size[0] if size else 9 * len(text)) // 2, y + 8


@pytest.mark.parametrize("said, before", [("click on this", []), ("clique ici", []), ("double click on this", ["double click"]), ("right click here", ["right click"]), ("Okay, you need to click on this.", [])])
def test_this_is_where_the_pointer_rests(monkeypatch, tmp_path, said, before):
    ((acts, told),), _ = talk(monkeypatch, tmp_path, game(middle("BIBLIOTHÈQUE")), said)
    assert acts == [*before, "click BIBLIOTHÈQUE"] and "BIBLIOTHÈQUE" in told


def test_shown_once_it_is_remembered(monkeypatch, tmp_path):
    kept = []
    monkeypatch.setattr(recollect, "keep", lambda s, fact: kept.append(fact) or True)
    ((acts, told),), _ = talk(monkeypatch, tmp_path, game(middle("BIBLIOTHÈQUE")), "Okay, so to open my games, you need to click on this.")
    assert acts[0] == "click BIBLIOTHÈQUE" and len(acts) == 2 and acts[1].startswith("itself remember:") and kept == ["To open my games, click on “BIBLIOTHÈQUE” in Steam"] and "remember" in told


def test_without_a_pointer_nothing_is_clicked(monkeypatch, tmp_path):
    results, _ = talk(monkeypatch, tmp_path, game(), "click on this", "click here", "click")
    assert all(acts == [] and "pointer" in told and "talk keys" not in told and "Freefall" not in told for acts, told in results)


@pytest.mark.parametrize("said, acts", [("Double click on the library.", ["double click", "click BIBLIOTHÈQUE"]), ("right click on the library", ["right click", "click BIBLIOTHÈQUE"]), ("click on the community", ["click COMMUNAUTÉ"]), ("Then click and play.", ["click JOUER"])])
def test_by_its_name(monkeypatch, tmp_path, said, acts):
    ((did, _),), _ = talk(monkeypatch, tmp_path, game(), said)
    assert did == acts
