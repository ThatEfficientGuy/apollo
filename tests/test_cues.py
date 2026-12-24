"""Telling an instruction from thinking aloud by its words (server/cues.py),
and what continuous listening does with each."""

import asyncio
from types import SimpleNamespace

import pytest
from brain_host import as_brain_host
from test_instant import client, send, until
from test_listening import Judge, heard, speak  # noqa: F401

from freefall.server import cues, listening
from freefall.server.listening import AddressedDecider


def verdict(text):
    return cues.classify(listening.request_text(text), listening.not_for_us)


@pytest.mark.parametrize(
    "text, request_",
    [
        ("Open Brave.", "Open Brave."),
        ("I want you to close Blender", "I want you to close Blender"),
        ("Make me a cube in Blender", "Make me a cube in Blender"),
        ("Do a search for cats on YouTube", "Do a search for cats on YouTube"),
        ("Okay so scroll down", "scroll down"),
        ("Go in the workstation for", "Go in the workstation for"),
        ("I wonder what time it is. Okay, close Blender.", "close Blender."),
        ("I think this is way too slow, can you close Brave?", "can you close Brave?"),
        ("I was thinking, Freefall, close Brave", "close Brave"),
        ("I don't know what to do. Open Brave.", "Open Brave."),
        ("Je veux que tu ouvres Brave", "Je veux que tu ouvres Brave"),
        ("Tu peux fermer Blender ?", "Tu peux fermer Blender ?"),
        ("Scroll down a bit more.", "Scroll down a bit more."),
        ("Can you open the downloads folder?", "Can you open the downloads folder?"),
        ("Turn off the captions", "Turn off the captions"),
        ("Cherche des recettes de crêpes sur YouTube.", "Cherche des recettes de crêpes sur YouTube."),
        ("Frifal, ouvre Blender", "ouvre Blender"),
    ],
)
def test_instructions(text, request_):
    assert verdict(text) == (cues.REQUEST, request_)


@pytest.mark.parametrize(
    "text",
    [
        "Hmm, maybe I should close Blender.",
        "I'm going to open Blender later",
        "I wonder if I should open Brave",
        "I told him to open Brave",
        "Sarah, can you open the window?",
        "please don't close it",
        "Open Brave. No, wait.",
        "What if I open Blender",
        "so yeah I was closing Blender yesterday",
        "Je me demande si je devrais fermer Blender",
        "Um, okay.",
        "Next we are going to open the settings and turn on the shadows.",  # a video talks
        "Now we're going to close Blender",
        "Turn off the lights before you leave.",
        "Allume la lumière",
    ],
)
def test_thinking_aloud(text):
    assert verdict(text)[0] == cues.THINKING


@pytest.mark.parametrize(
    "text",
    ["Can you open the window?", "Can you pass me the salt", "make me a sandwich", "go to bed",
     "We talked about Freefall today", "delete that file", "make it bigger"],
)  # fmt: skip
def test_open_cases_go_to_the_judge(text):
    assert verdict(text)[0] == cues.UNSURE


def test_listen_acts_in_drive_and_asks_first_when_risky(heard, monkeypatch):  # noqa: F811
    as_brain_host(monkeypatch, "windows")

    async def check():
        async with client("drive", provider="ollama:qwen3.5:9b", decider="local") as (ws, s):
            s.platform = "windows"
            started, real = [], s.start

            async def start(text, **kw):
                if s.asking is not None:
                    return await real(text, **kw)
                started.append(text)

            s.start = start
            await send(ws, "listen.start")
            assert (await until(ws, "listen.state"))["on"] is True
            # Thinking aloud is talked about, never done.
            await speak(ws, s, "Maybe I should open Blender.", heard)
            assert (await until(ws, "listen.heard"))["text"] == "Maybe I should open Blender."
            while s.turn_busy():
                await asyncio.sleep(0.01)
            assert started == []
            await speak(ws, s, "Okay, open Blender.", heard)
            assert await until(ws, "listen.heard") == {"text": "open Blender.", "action": "task"}
            await asyncio.sleep(0.05)
            assert started == ["open Blender."]
            await speak(ws, s, "Can you delete this file?", heard)
            await until(ws, "listen.heard", action="task")
            assert "delete this file" in (await until(ws, "say"))["text"]
            while s.turn_busy():
                await asyncio.sleep(0.01)
            assert started == ["open Blender."]
            await speak(ws, s, "No.", heard)
            assert "left it" in (await until(ws, "say"))["text"]
            assert started == ["open Blender."]

    asyncio.run(asyncio.wait_for(check(), 40))


def test_a_doubtful_judge_leads_to_a_question():
    judge = Judge()

    async def decide(questions, **kw):
        return [SimpleNamespace(probability=0.55)]

    judge.decide = decide
    d = AddressedDecider(judge, chat=True)
    (answer,) = asyncio.run(d.decide([listening.ALWAYS_ON], text="make it bigger"))
    assert answer.probability == 0.5 and d.doubtful
    asyncio.run(d.decide([listening.ALWAYS_ON], text="Open Brave."))
    assert not d.doubtful


@pytest.mark.parametrize(
    "heard, meant",
    [
        ("Mais la vidéo suivante.", "Mets la vidéo suivante."),
        ("Mais en plein écran.", "Mets en plein écran."),
        ("Mais la vidéo est trop longue", "Mais la vidéo est trop longue"),
        ("Mais oui", "Mais oui"),
    ],
)
def test_mets_heard_as_mais(heard, meant):
    from freefall.server import misheard

    assert misheard.repair(heard) == meant


@pytest.mark.parametrize("said", ["Frifale, endors-toi.", "Frifal, réveille-toi.", "Free fall, stop."])
def test_its_name_with_a_french_accent(said):
    assert cues.called(said)[0]


@pytest.mark.parametrize("said, request_", [
    ("Ok, attends, je vais juste demander genre replace the cube with a sphere.", "replace the cube with a sphere."), ("Okay wait, I'm just gonna ask him to open Steam", "open Steam"), ("I'm going to try something: scroll down", "scroll down"), ("let me say like play some music", "play some music"),
    ("je vais lui dire de fermer Discord", "ferme Discord"), ("je vais lui demander d'ouvrir Steam", "ouvre Steam"), ("Je vais juste demander, ouvre Blender", "ouvre Blender"), ("I want to say: click on the store", "click on the store"), ("so I will just tell it to mute the sound", "mute the sound"),
])  # fmt: skip
def test_a_request_inside_the_talk(said, request_):
    from freefall.server import cues, listening

    assert cues.inside(said) == request_ and listening.request_text(said).rstrip(".") == request_.rstrip(".")


@pytest.mark.parametrize("said", [
    "I'm going to ask my mom to open the door later", "I will not ask you to open Steam", "je vais demander à Paul s'il vient", "I want to try the new game", "let me see if it works", "write to Tom that I'm going to ask him to play tonight", "I want to say thank you", "replace the cube with a sphere",
    "je ne vais pas lui dire de fermer Discord",
])  # fmt: skip
def test_talk_with_no_request_inside(said):
    from freefall.server import cues

    assert cues.inside(said) == said
