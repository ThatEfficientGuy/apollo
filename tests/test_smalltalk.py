"""Small talk gets a short word at once, or silence, in its own language (server/smalltalk.py)."""

import asyncio

import pytest
from world import World, living

from freefall.server import recollect, smalltalk

SAID = {
    "praise": "Great.|good job Apollo|perfect, thanks!|nice|c'est bien|super merci|I love it|that's it, great|Yeah, cool|parfait",
    "quiet": "Okay, that's okay. That's okay.|Bye, it's alright.|Je sais pas.|Quatre heures je vais fermer ça.|Okay, I pass for them.|Ah, ça se fait.|ok|whatever|I have to go now|je vais manger|laisse tomber|I'm going to bed",
    "right": "T'avais raison.|You're right.|you were right", "him": "So you've had a good time.|So you know how to do that.", "angry": "bro, what the hell.|wtf|c'est quoi ce bordel|are you kidding me?", "thanks": "thanks|Thank you so much|merci beaucoup|Thanks bro",
}  # fmt: skip
OTHER = """never mind|open Steam|so you can open Discord|okay, open it|you have to click on the store|I'm going to ask you something|great, now close it|good night|you know how to open Blender?|perfect weather today in Paris|that's not it|I need to find my keys|I have to write an email|it's okay to close it|right click|bien sûr ouvre Steam|you should close Brave|play Perfect by Ed Sheeran|Super Mario|I will need the calculator|you're on the wrong page|you did not close it|you opened the wrong one|you are not listening to me|so you didn't do it|you got it wrong|you are wrong|I should get a cheaper plan|stop|scroll down|what do you think?|so you closed it"""


@pytest.mark.parametrize("what, said", [(k, s) for k, some in SAID.items() for s in some.split("|")])
def test_nothing_to_do(what, said):
    found = smalltalk.kind(said)
    assert found == what or {found, what} == {"praise", "thanks"}, found


@pytest.mark.parametrize("said", OTHER.split("|"))
def test_that_is_more_than_small_talk(said):
    assert smalltalk.kind(said) == ""


def talk(monkeypatch, tmp_path, *asked):
    w = World("Steam", {"start": [("text", "Accueil", 90, 130)]})

    async def run():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            return [await ask(a) for a in asked]

    return w, asyncio.run(asyncio.wait_for(run(), 40))


def test_no_model_is_asked_and_the_language_is_theirs(monkeypatch, tmp_path):
    w, told = talk(monkeypatch, tmp_path, "Great.", "Je sais pas.", "T'avais raison.", "merci", "So you know how to do that.")
    assert all(acts == [] for acts, _ in told) and "model" not in " ".join(t for _, t in told)
    great, know, right, thanks, him = (t for _, t in told)
    assert great in smalltalk.WORDS["praise"][0] and know == "" and right in smalltalk.WORDS["right"][1] and thanks in smalltalk.WORDS["thanks"][1] and him in smalltalk.WORDS["him"][0]


def test_anger_is_about_what_failed(monkeypatch, tmp_path):
    recollect.forget()
    _, told = talk(monkeypatch, tmp_path, "scroll down", "bro, what the hell.")
    assert told[1][0] == [] and told[1][1].startswith("Sorry.") and "scroll down" in told[1][1]


@pytest.mark.parametrize("what, all_said", [
    ("there", "are you ready?|can you hear me?|Are you ready?|Did you hear me?|Can you hear me|are you there, Apollo|Tu m'entends ?|T'es là ?|Tu es prêt ?"),
    ("quiet", "not now|I'm on the phone|one second|I'm not talking to you|I'm talking to Sarah|Je te parle pas|Pas maintenant, je parle avec quelqu'un.|deux minutes|je suis au téléphone"),
    ("not", "don't touch it|Ferme pas ça.|No, don't close it|ne touche à rien|ne clique pas dessus|don't send it yet|N'envoie pas"),
    ("", "don't close Brave, close Steam|don't turn off the screen|are you ready to play the song|did you hear the news|not now, open Steam|open it|I'm talking to you|call Sarah|one second forward"),
])  # fmt: skip
def test_said_to_him_with_nothing_to_do(what, all_said):
    assert {said: smalltalk.kind(said) for said in all_said.split("|")} == dict.fromkeys(all_said.split("|"), what)
