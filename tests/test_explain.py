"""“Simpler”, “give me an example”, “and in French” after an explanation (server/explain.py)."""

import asyncio
import time

import pytest
from world import World, living

from freefall.server import explain, rewrite, texts

TOLD = "Mechanical engineering is the study of machines, using physics and mathematics.\n- It began with the wheel and the screw of Archimedes.\n- James Watt improved the steam engine in 1776.\n- Today it includes robots and planes."


@pytest.fixture(autouse=True)
def _clean():
    explain.forget()
    yield
    explain.forget()


@pytest.mark.parametrize("want, said", [(w, s) for w, some in {
    "simple": "simpler|Explain it simpler.|in simple words please|explain it like I'm five|I don't understand|I don't get it.|That's too complicated|Okay, can you explain it in simpler words?|I don't get it, explain it simpler|Sorry, I didn't understand. Simpler please.|plus simple|je comprends pas|Je n'ai pas compris.",
    "more": "more details|tell me more|give me more details about it|go deeper|plus de détails|dis-m'en plus|more", "example": "give me an example|for example?|another example|donne-moi un exemple", "in": "and in French|In English please|say it in French|en français|et en anglais ?",
    "point": "explain the second point|what about the third one|point 2|explique le deuxième point", "short": "shorter|in one sentence|that's too long|en une phrase", "this": "explain this sentence|what does this word mean|explain what I selected|explique cette phrase",
}.items() for s in some.split("|")])  # fmt: skip
def test_what_is_wanted(want, said):
    assert explain.kind(said)[0] == want


@pytest.mark.parametrize("said", "open the second one|click on the third one|next|play another example song|show me more videos|translate the message in French|type it in French|the first video|go to the second tab|scroll down more|a shorter video|search for simpler recipes|explain why the sky is blue|give me the recipe|I don't understand why Discord is closed|write it in French|make the text shorter|I don't get it, open Discord|simpler, then close the tab".split("|"))
def test_that_is_something_else(said):
    assert explain.kind(said) is None


def test_nothing_was_explained():
    assert explain.kind("simpler", before=False) is None and explain.kind("explain this sentence", before=False) == ("this", "")


def talk(monkeypatch, tmp_path, *asked, told=TOLD, reply="It is about making machines work, like the brakes of your bike when you pull them hard.", selected=""):
    w, prompts = World("Discord", {"start": [("text", "Accueil", 90, 130)]}), []

    async def model(session, system, user, most, warmth=0.2, so_far=None):
        prompts.append((system, user))
        return reply

    async def helper(*a):
        return {"ok": True, "text": "Heat flows. Entropy never decreases in a closed system. That is a law.", "selected": selected} if selected else {"ok": False}

    async def go():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            monkeypatch.setattr(rewrite, "_ask", model)
            monkeypatch.setattr(texts, "_helper", helper)
            if told:
                explain._told[:] = [explain.Told(time.monotonic(), "what is this page about", told, told)]
            return [await ask(a) for a in asked]

    return asyncio.run(asyncio.wait_for(go(), 40)), prompts


def test_one_after_the_other_builds_on_what_was_told(monkeypatch, tmp_path):
    out, prompts = talk(monkeypatch, tmp_path, "simpler", "give me an example", "more details", "and in French")
    assert all(acts == [] and "brakes of your bike" in said for acts, said in out) and len(prompts) == 4
    simple, example, more, french = prompts
    assert "ten-year-old" in simple[1] and "steam engine in 1776" in simple[1]
    assert "brakes of your bike" in example[1] and "steam engine in 1776" not in example[1]  # of the last version
    assert "NOT told yet" in more[1] and "steam engine in 1776" in more[1]  # nothing of all this again
    assert "Write in French" in french[0] and "nothing left out" in french[1]


def test_a_point_by_its_number(monkeypatch, tmp_path):
    out, prompts = talk(monkeypatch, tmp_path, "explain the second point")
    assert "this part only: “James Watt improved the steam engine in 1776.”" in prompts[0][1]
    out, prompts = talk(monkeypatch, tmp_path, "explain the fifth point")
    assert out[0][1] == "There are only 3 points." and prompts == []


def test_the_point_of_the_list_also_after_an_example(monkeypatch, tmp_path):
    out, prompts = talk(monkeypatch, tmp_path, "give me an example", "explain the second point")
    assert "this part only: “James Watt improved the steam engine in 1776.”" in prompts[1][1]


def test_the_words_that_are_selected(monkeypatch, tmp_path):
    out, prompts = talk(monkeypatch, tmp_path, "explain this sentence", told="", selected="Entropy never decreases in a closed system.")
    assert "<words>Entropy never decreases in a closed system.</words>" in prompts[0][1] and "Heat flows." in prompts[0][1] and "bike" in out[0][1]


def test_what_is_kept_as_an_explanation():
    from types import SimpleNamespace as N

    s = N(asked_words="what is this")
    for text in ("Opened Discord.", "I don't have “North Yarn” on this computer here now. Did you mean Northgard? Say yes or no.", "I tried, but I can't find how to do that here on this screen right now. Tell me what to click.", "I could not click on that one because something lies over it on the page right now."):
        explain.note(s, text)
    assert explain.last() is None
    explain.note(s, TOLD)
    assert explain.last().asked == "what is this" and explain.points(TOLD)[1].startswith("James Watt")
