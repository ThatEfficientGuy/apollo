"""“What did you get wrong today?” (server/review.py)."""

import asyncio
import time
from datetime import datetime

import pytest
from world import World, living

from freefall.server import recollect, review

T = max(time.time() - 600, datetime.now().replace(hour=0, minute=0, second=1).timestamp())  # today, also right after midnight
TALK = [  # (seconds, who, text): from the user's test of 0.4.4
    (0, "user", "Open Steam."), (1, "assistant", 'Done: open "Steam" (ok)'),
    (10, "user", "Can you click on CONTACTS?"), (12, "assistant", "I could not click on “CONTACTS”: something lies over it: close that first."),
    (20, "user", "Click on CONTACTS."), (21, "assistant", "I could not click on “CONTACTS”: something lies over it: close that first."),
    (30, "user", "Nah, this is wrong. Click on store."), (32, "assistant", "Opened “MAGASIN”."),
    (60, "user", "Okay, close the app."), (60, "assistant", "Closed Brave."), (66, "user", "No, don't close."), (68, "assistant", "I will not close anything."),
    (90, "user", "Great."), (92, "assistant", "I heard “Great”, and I'm not sure what you want. Say it once more?"),
    (100, "user", "Explain the page"), (111, "assistant", "It is about bread."), (120, "user", "Scroll down."), (121, "assistant", "Done: scroll"), (124, "user", "Again."), (125, "assistant", "Done: scroll"),
    (200, "user", "put the glaze thing there"), (202, "assistant", "I heard “put the glaze thing there”, and I'm not sure what you want. Say it once more?"),
]  # fmt: skip
ROWS = [(T + s, w, t) for s, w, t in TALK]


def test_what_went_wrong_and_what_did_not():
    found = review.find(ROWS)
    assert [(m.said, m.why, m.times) for m in found] == [("Can you click on CONTACTS?", "complaint", 2), ("Okay, close the app.", "complaint", 1), ("Explain the page", "slow", 1), ("put the glaze thing there", "unheard", 1)]


def test_told_in_plain_words():
    told = review.told(review.find(ROWS))
    assert told.startswith("2 things went wrong today.\n1. “Can you click on CONTACTS?”") and "you asked 2 times; you said “Nah, this is wrong.”" in told and "Closed Brave; you said “No, don't close.”" in told
    assert "1 time I did not understand you, like “put the glaze thing there”." in told and "the longest was 11 s for “Explain the page”" in told and "close that first" not in told
    assert "2 choses ont mal tourné" in review.told(review.find(ROWS), "aujourd'hui", True)
    assert review.told([]).startswith("Nothing that I noticed today")


def test_the_worst_ones_when_there_are_many():
    names = "red blue green black white pink gold grey lime teal navy plum".split()
    rows = [r for i, n in enumerate(names) for r in ((T + i * 100, "user", f"open the {n} file"), (T + i * 100 + 1, "assistant", f"I could not open {n}."))]
    told = review.told(review.find(rows))
    assert told.startswith("12 things") and "\n7. " in told and "\n8. " not in told and told.endswith("And 5 more.")


@pytest.mark.parametrize("said", "What did you get wrong today?|any mistakes today|Which mistakes did you make yesterday?|qu'est-ce que tu as raté aujourd'hui ?|tes erreurs|did you make mistakes|what went wrong today|What are your mistakes?|Okay, so what did you do wrong in the last test?|qu'est-ce qui n'a pas marché hier".split("|"))
def test_asked(said):
    assert review.asks(said)


@pytest.mark.parametrize("said", "what is wrong with this code|what mistakes did Napoleon make|correct the mistakes|what went wrong with the server?|what went wrong?|open the errors tab|qu'est-ce qui n'a pas marché ?|fix my mistakes in this text|there is a mistake".split("|"))
def test_not_about_him(said):
    assert not review.asks(said)


def test_asked_of_him(monkeypatch, tmp_path):
    w = World("Steam", {"start": [("text", "Accueil", 90, 130)]})
    recollect.forget()

    async def go():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            monkeypatch.setattr(recollect, "_read", lambda s: ROWS)
            return [await ask(x) for x in ("What did you get wrong today?", "what did you get wrong yesterday", "qu'est-ce que tu as raté la dernière fois ?")]

    one, two, three = asyncio.run(asyncio.wait_for(go(), 40))
    assert one[0] == [] and "CONTACTS" in one[1] and "yesterday" in two[1] and "la dernière fois" in three[1]
