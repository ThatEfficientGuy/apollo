"""“I cannot see Brave” (server/lost.py), and sentences that wait for their end (cues.unfinished)."""

import asyncio
import time
from types import SimpleNamespace as N

import pytest
from world import World, living

from freefall.instant import Intent
from freefall.server import cues, lost, misheard

APPS = {"brave": "Brave", "discord": "Discord", "steam": "Steam", "glazewm": "GlazeWM"}


@pytest.fixture(autouse=True)
def apps(monkeypatch):
    monkeypatch.setattr(misheard, "installed", lambda: dict(APPS))


def session(last=None, ago=5):
    return N(last_direct=(time.monotonic() - ago, last) if last else (float("-inf"), None))


@pytest.mark.parametrize("said, name", [
    ("I cannot see Brave", "Brave"), ("I think there is a problem with GlazeWM because I cannot see Brave, for now.", "Brave"), ("I think there is a problem with Glaze game because I cannot see Brave", "Brave"), ("I can't see Brave on my screen", "Brave"),
    ("I still don't see Discord", "Discord"), ("I can't find Steam anywhere", "Steam"), ("where is Brave?", "Brave"), ("Where did Discord go?", "Discord"), ("where's my Steam window", "Steam"), ("Brave is not visible", "Brave"), ("Brave is invisible", "Brave"),
    ("No, Brave is not in front", "Brave"), ("Brave has disappeared", "Brave"), ("Discord isn't on the screen", "Discord"), ("je ne vois pas Brave", "Brave"), ("je vois pas Brave", "Brave"), ("je trouve plus Discord", "Discord"), ("où est Steam ?", "Steam"), ("Brave a disparu", "Brave"),
])  # fmt: skip
def test_a_window_they_do_not_see(said, name):
    assert lost.read(session(), said) == Intent("lost", text=name)


@pytest.mark.parametrize("said", [
    "I can't see the button", "I cannot see", "where is Paris", "where is my file about Brave", "Brave is open", "Brave is visible", "Brave is on my screen", "Is Brave visible?", "open Brave", "Discord is there", "I can't find a good recipe", "where is the settings page of Discord",
    "I don't see it", "Brave is a good browser", "je ne vois pas pourquoi", "I can see Brave", "Steam est là",
])  # fmt: skip
def test_that_is_not_about_a_window(said):
    assert lost.read(session(), said) is None


def test_it_is_what_was_just_opened():
    assert lost.read(session(Intent("open", text="Brave")), "I don't see it") == Intent("lost", text="Brave")
    assert lost.read(session(Intent("open", text="Brave"), ago=300), "I don't see it") is None
    assert lost.read(session(Intent("press", text="", keys=("return",))), "I can't see it") is None


@pytest.mark.parametrize("said", ["I think there is a problem with GlazeWM because I cannot see", "because I can't find", "je crois qu'il y a un problème parce que je vois pas", "I'm trying to find", "can you make", "I would like", "what I need is", "I was thinking that maybe", "I want to", "open the", "I can't find", "I think that"])
def test_the_sentence_goes_on(said):
    assert cues.unfinished(said) and cues.unfinished(said + ".")


@pytest.mark.parametrize("said", ["I can't see it", "look at that", "I don't know", "I can see", "open Steam", "scroll down", "can you make it bigger", "what do you think?", "what can you find?", "I cannot see Brave", "show me", "because I can't", "stop"])
def test_the_sentence_is_whole(said):
    assert not cues.unfinished(said)


def talk(monkeypatch, tmp_path, w, *asked):
    async def run():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            return [await ask(a) for a in asked]

    return asyncio.run(asyncio.wait_for(run(), 60))


def test_it_is_brought_up_and_never_searched(monkeypatch, tmp_path):
    w = World("Steam", {"start": [], "brave": []}, windows=[("brave", "Cakes - Brave")])
    (one,) = talk(monkeypatch, tmp_path, w, "I think there is a problem with GlazeWM because I cannot see Brave, for now.")
    assert "Here is Brave" in one[1] and w.windows[w.front]["processName"] == "brave" and not [d for d in one[0] if "http" in d]


def test_a_program_that_is_not_open_is_offered(monkeypatch, tmp_path):
    w = World("Steam", {"start": []}, {"open Discord": "start"})
    one, two = talk(monkeypatch, tmp_path, w, "where is Discord?", "yes")
    assert one[0] == [] and "not open" in one[1] and two[0] == ["open Discord"]
