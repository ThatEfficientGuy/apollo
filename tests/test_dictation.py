"""Dictation (server/dictation.py): what is written for what is said."""

import asyncio

import pytest
from test_drafts import BOX, chat
from world import living

from freefall.server import dictation as d


@pytest.fixture(autouse=True)
def nothing_open():
    d.over()
    yield
    d.over()


@pytest.mark.parametrize(
    "said, app",
    [("write what I say", ""), ("Okay, write down what I'm saying.", ""), ("start dictation", ""), ("type what I say in Notepad", "Notepad"), ("let me dictate a message", ""), ("I want you to write what I say", "")]
    + [("écris ce que je dis", ""), ("Écris ce que je dis dans le bloc-notes", "bloc-notes"), ("dictée", ""), ("je vais te dicter un texte", ""), ("write what I say in the text box", "")],
)
def test_it_begins(said, app):
    assert d.starts(said) == app


@pytest.mark.parametrize("said", ["write a message to Sarah", "write what you think", "what did I say", "type hello in Notepad", "start Discord", "start writing a poem about cats", "he will write what I say about him to his boss", "write this down"])
def test_it_does_not_begin(said):
    assert d.starts(said) is None


@pytest.mark.parametrize("said, over", [("stop writing", True), ("that's it", True), ("I'm done.", True), ("arrête d'écrire", True), ("c'est tout", True), ("stop the car before the bridge", False), ("that's it for the first part of the story", False), ("I'm done with my homework so I went out", False)])
def test_it_ends(said, over):
    assert d.stops(said) is over


def play(*parts):
    text = ""
    for part in parts:
        new = d.changed(text, part)
        if new is None:
            gone, more = d.follows(text, part)
            new = text[: len(text) - gone] + more
        text = new
    return text


@pytest.mark.parametrize(
    "want, said",
    [
        ("Hello Sarah, how are you?", ["Hello Sarah comma how are you question mark"]),
        ("Hello, Sarah, how are you?", ["Hello, Sarah, comma, how are you? Question mark."]),
        ("I went to the store with my brother.", ["I went to the.", "Store with my brother."]),
        ("I went to the store with my brother.", ["I went to the...", "...store with my brother."]),
        ("Dear Paul,\nThank you for the gift. It was a long period of time.", ["Dear Paul, new line", "Thank you for the gift.", "It was a long period of time."]),
        ("Dear Paul,\nThank you for the gift.", ["Dear Paul", "comma", "new line", "thank you for the gift period"]),
        ("First idea.\n\nSecond idea.", ["First idea.", "New paragraph.", "Second idea."]),
        ("Shopping:\n- Milk\n- Bread", ["Shopping colon", "new bullet point milk", "next bullet bread"]),
        ("I will come on Tuesday. See you there.", ["I will come on Monday.", "See you there.", "replace Monday with Tuesday"]),
        ("I will come on Monday.", ["I will come on Monday.", "See you there.", "delete the last sentence"]),
        ("I will come on", ["I will come on Monday.", "delete the last word"]),
        ("I will come at six.", ["I will come at five, scratch that, I will come at six."]),
        ("Bonjour Marie, comment vas-tu? À demain.", ["Bonjour Marie virgule comment vas-tu point d'interrogation", "à demain point"]),
        ("Bonjour,\nJe suis en retard.", ["Bonjour virgule à la ligne je suis en retard."]),
        ("Il a marqué deux points dans le match.", ["Il a marqué deux points dans le match."]),
        ("Le point important est là.", ["Le point important est là."]),
        ("I think that we should go. I like it.", ["Um, I think that uh we should go.", "I like it."]),
        ("He said “hello” and left.", ["He said quote hello unquote and left."]),
        ("The meeting is on Friday, but I can't come.", ["The meeting is on Friday,", "But I can't come."]),
        ("The red car.", ["The blue car.", "I said red not blue"]),
        ("I live in Paris.", ["I live in paris.", "capitalize Paris"]),
        ("We change trains to save time.", ["We change trains to save time."]),
        ("We need to replace the battery with a new one.", ["We need to", "replace the battery with a new one."]),
    ],
)
def test_what_is_written(want, said):
    assert play(*said) == want


def talk(monkeypatch, tmp_path, w, *said):
    async def main():
        out = []
        async with living(w, monkeypatch, "ollama:test", tmp_path) as (_, ask):
            await asyncio.sleep(0.3)
            for one in said:
                did, says = await ask(one)
                out.append((did, says, w.typed.get(BOX, "")))
        return out

    return asyncio.run(main())


def test_three_breaths_two_changes_and_the_end(monkeypatch, tmp_path):
    out = talk(
        monkeypatch, tmp_path, chat(), "write what I say", "Hello Sarah comma I will come on Monday.", "See you there.", "replace Monday with Tuesday", "delete the last sentence",
        "undo", "New line.", "Open the door for me.", "stop writing", "undo",
    )  # fmt: skip
    boxes = [o[2] for o in out]
    assert "I write what you say" in out[0][1]
    assert boxes[1] == "Hello Sarah, I will come on Monday."
    assert boxes[2] == "Hello Sarah, I will come on Monday. See you there."
    assert boxes[3] == "Hello Sarah, I will come on Tuesday. See you there."
    assert boxes[4] == "Hello Sarah, I will come on Tuesday."
    assert boxes[5] == boxes[3]
    assert boxes[7] == boxes[3] + "\nOpen the door for me."
    assert "stopped writing" in out[8][1] and d.page() is None
    assert not any("?" == s[:1] or "| ?" in s for _, s, _ in out), "nothing here has to be asked"
    assert not any(line == "press return" for did, _, _ in out for line in did), "never sent"


def test_a_word_that_is_not_there_changes_nothing(monkeypatch, tmp_path):
    out = talk(monkeypatch, tmp_path, chat(), "write what I say", "See you on Monday.", "replace Friday with Tuesday")
    assert out[2][2] == "See you on Monday." and "don't find" in out[2][1]


def test_text_written_by_hand_is_never_erased(monkeypatch, tmp_path):
    w = chat()

    async def main():
        async with living(w, monkeypatch, "ollama:test", tmp_path) as (_, ask):
            await asyncio.sleep(0.3)
            await ask("write what I say")
            await ask("See you on Monday.")
            w.typed[BOX] = "Something else, by hand"
            return await ask("delete the last sentence")

    _, says = asyncio.run(main())
    assert w.typed[BOX] == "Something else, by hand" and "changed" in says


def test_what_is_said_while_he_writes_is_text_not_a_request():
    from test_keeps_listening import Session, listener, say

    async def go():
        s = Session(0.0)
        s.front_app = lambda: "Notepad"
        ear = listener(s)
        d._page = d.Page(app="Notepad", text="Hello.")
        for words in ("I will open the door for you.", "Delete the last sentence.", "Open Brave.", "Apollo, make it shorter.", "Go to the shop and buy some milk, please."):
            await say(ear, words)
            for _ in range(40):
                await asyncio.sleep(0.01)
                if not s.turn_busy() and not ear.lines:
                    break
        return s

    s = asyncio.run(go())
    assert [a for a, _ in s.heard()] == ["note", "note", "task", "task", "note"]
    assert s.done[0] == "I will open the door for you." and s.done[4].startswith("Go to the shop")
