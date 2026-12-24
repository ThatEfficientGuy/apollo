"""A long idea is heard whole, through its pauses, and is not taken for a request."""

import asyncio

import pytest
from freefall.server import drafts, listening, misheard, noting, recollect
from test_drafts import BOX, chat, model
from test_drafts import run as at_the_screen
from test_keeps_listening import Judge, say
from test_keeps_listening import run as play

PROMPT = [
    "So I want a website for my game, it's called Iron Vale.",
    "There should be a page for the news.",
    "And a page where people can download it.",
    "It should be dark, like medieval, but not ugly.",
]


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    known = {"discord": "Discord", "brave": "Brave"}
    monkeypatch.setattr(misheard, "installed", lambda: known)
    monkeypatch.setattr(misheard, "known_names", lambda: known)
    monkeypatch.setattr(listening, "HOLD_S", 0.15)
    for thing in (recollect, noting, drafts):
        thing.forget()
    drafts.spoken.clear()
    yield
    for thing in (recollect, noting, drafts):
        thing.forget()
    drafts.spoken.clear()


def run(script):
    return play(script, judge=Judge(0.95))  # with no video on, what is said is for him


def said(s):
    return [d["text"] for k, d in s.sent if k == "say"]


@pytest.mark.parametrize(
    "words, kind, rest",
    [
        ("I'm going to say a prompt", "prompt", ""),
        ("Okay, I'm gonna give you a prompt for Claude. I want a website", "prompt", "I want a website"),
        ("Je vais te dire un prompt", "prompt", ""),
        ("take notes", "", ""),
        ("let me tell you an idea", "", ""),
        ("je vais te dicter un message", "message", ""),
    ],
)
def test_it_is_announced(words, kind, rest):
    assert noting.begins(words) == (kind, rest)


@pytest.mark.parametrize("words", ["open the notes", "I'm going to bed", "I want to say thank you", "take a screenshot", "let me explain", "I want to tell a message to Sarah that I'm late"])
def test_nothing_is_announced(words):
    assert noting.begins(words) is None


def test_the_end():
    assert noting.ends("That's it.") == "" and noting.ends("c'est tout") == ""
    assert noting.ends("and it works on phones. That's it") == "and it works on phones."
    assert noting.ends("that's it for the news page, and then the forum") is None
    assert noting.ends("the player is finished") is None


@pytest.mark.parametrize(
    "words",
    [
        "I need you to click on the word magazine at the top of the Steam page because I want to see the store and look at the new games there",
        "I want you to go on the store and then search for Northgard and open the first result because I would like to see how much it costs right now",
        "Can you tell me what is written at the top of the page, because I don't really understand it, and what I should do with it after that?",
        "open Discord",
    ],
)
def test_long_requests_stay_requests(words):
    assert not noting.is_idea(words)


def test_an_announced_prompt_is_kept_until_the_end():
    async def script(s, ear):
        await say(ear, "Apollo, I'm going to say a prompt.")
        for part in PROMPT:
            await asyncio.sleep(0.03)
            await say(ear, part)
        await asyncio.sleep(0.4)  # longer than any other pause that ends a request
        assert not s.done and not s.job
        await say(ear, "And open the menu with M. That's it.")

    s = run(script)
    assert s.done == ["improve this prompt"]
    assert noting.noted().startswith("So I want a website") and noting.noted().endswith("And open the menu with M.")
    assert any("that's it" in t for t in said(s))


def test_improve_this_prompt_ends_it_too():
    async def script(s, ear):
        await say(ear, "I'm going to say a prompt. " + PROMPT[0])
        await say(ear, PROMPT[1] + " Apollo, improve this prompt.")

    assert run(script).done == ["improve this prompt."]
    assert noting.noted() == " ".join(PROMPT[:2])


def test_it_can_be_dropped():
    async def script(s, ear):
        await say(ear, "Take notes.")
        await say(ear, PROMPT[0])
        await say(ear, "Forget it.")
        await say(ear, "Open Discord.")

    s = run(script)
    assert s.done == ["Open Discord."] and not noting.noted()


def test_an_idea_with_pauses_is_one():
    async def script(s, ear):
        for part in PROMPT:
            await say(ear, part)
            await asyncio.sleep(0.03)
        assert not s.done

    s = run(script)
    assert [t.rstrip(".") for t in s.done] == [" ".join(PROMPT).rstrip(".")]


def test_a_message_with_pauses_is_one():
    async def script(s, ear):
        await say(ear, "Tell Sarah I can't come on Friday.")
        await asyncio.sleep(0.03)
        await say(ear, "Something came up, maybe next week.")

    assert run(script).done == ["Tell Sarah I can't come on Friday. Something came up, maybe next week"]


def test_a_command_does_not_wait_for_more():
    async def script(s, ear):
        await say(ear, "I want you to open Discord.")
        assert [a for a, _ in s.heard()] == ["task"]

    run(script)


def test_a_long_idea_is_noted_and_then_used(monkeypatch, tmp_path):
    asked = model(monkeypatch, "Make a website for my game Iron Vale.", "Hey, I'd like a website for my game.")
    w = chat()
    out = at_the_screen(monkeypatch, tmp_path, w, " ".join(PROMPT), "Oh, and it should have music.", "Apollo, improve this prompt.", "write it as a message")
    assert not out[0][0] and "I noted all of it" in out[0][1], out[0]
    assert not out[1][0] and "noted" in out[1][1], out[1]
    assert out[2][2] == "Make a website for my game Iron Vale." and "music" in asked[0][1] and "news" in asked[0][1]
    assert w.typed[BOX] == "Hey, I'd like a website for my game."
