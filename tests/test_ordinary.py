"""Ordinary ways to say what he can do already (server/ordinary.py): of 109
sentences of a normal day about twenty went to the model for nothing."""

from datetime import datetime

import pytest

from freefall.server import extras, ordinary


@pytest.fixture(autouse=True)
def _browser(monkeypatch):
    monkeypatch.setattr(ordinary, "default_browser", lambda: "Brave")
    ordinary.told.clear()


@pytest.mark.parametrize(
    "said, means",
    [
        ("That's too loud.", "turn it down"), ("it's still too quiet", "turn it up"), ("I can't hear the video", "turn it up"), ("mute that please", "mute"), ("put the sound back", "unmute"), ("c'est trop fort", "turn it down"),
        ("play something", "play music"), ("write this down: buy milk", "take a note: buy milk"), ("write down buy milk", "take a note: buy milk"), ("find my CV", "find the file CV"),
        ("open YouTube and search for lofi", "search lofi on YouTube"), ("how many euros is 50 dollars", "look up how many euros is 50 dollars"), ("what's the date tomorrow", "what's tomorrow's date"),
        ("close whatever is using the most memory", "what's using the most memory"), ("go back to the browser", "open Brave"), ("make the text bigger", "zoom in"), ("make the text smaller", "zoom out"), ("this is too small to read", "zoom in"),
        ("set an alarm for seven", "set an alarm for 7"), ("wake me up at half past seven", "wake me up at 7:30"), ("wake me at quarter to one", "wake me at 12:45"), ("remind me at seven in the evening to eat", "remind me at 7 pm to eat"),
        ("remind me to drink in an hour", "remind me in an hour to drink"), ("set a pizza timer for 12 minutes", "set a timer for 12 minutes for the pizza"), ("set an alarm for tomorrow at 8", "set an alarm tomorrow at 8"),
        ("find a video about black holes", "search black holes on YouTube"), ("search on this page for shipping", "find the word shipping on this page"), ("scroll down slowly", "scroll down a bit"), ("open the last tab", "go to the last tab"), ("make it theatre mode", "theater mode"),
        ("mets un réveil à 7h30", "réveille-moi à 7h30"), ("rappelle-moi à huit heures et demie de partir", "rappelle-moi à 8h30 de partir"),
    ],
)  # fmt: skip
def test_in_words_the_rest_knows(said, means):
    assert ordinary.known(said, "brave") == means


@pytest.mark.parametrize(
    "said",
    ["I can't hear you", "set a timer for five minutes", "remind me in five minutes to call", "find my phone", "find my ticket", "write a letter to Anna", "write down the address", "make this window bigger", "how do you write a letter", "play the first one",
     "remind me at 7:30 to call mom", "note the difference", "mute Anna", "how much is this", "open the browser settings", "the music is great"],
)  # fmt: skip
def test_the_rest_stays_as_it_was_said(said):
    assert ordinary.known(said, "brave") == said and ordinary.read(said) is None


def test_the_program_in_front_counts():
    assert ordinary.known("mute that", "Discord") == "mute that"  # a person or a channel there
    assert ordinary.known("make the text bigger", "WINWORD") == "make the text bigger" and ordinary.known("make the text bigger", "brave", True) == "make the text bigger"
    assert ordinary.known("new line", "notepad", True) == "press enter" and ordinary.known("new line", "Discord", True) == "press shift enter" and ordinary.known("new line", "notepad") == "new line"
    assert ordinary.known("write down buy milk", "notepad", True) == "write buy milk"


def test_what_he_said_last_is_said_again():
    assert "for a while" in ordinary.read("what did you say").text and ordinary.read("repeat that") is None
    ordinary.note("Kröwns are the money in Northgard, and you need them for buildings.")
    for said in ("What did you say?", "say that again slower", "repeat that", "I didn't catch that"):
        assert ordinary.read(said).text.startswith("Kröwns are the money")
    ordinary.note("Opened a new tab.")
    assert ordinary.read("repeat that") is None  # that is the request, once more


def test_a_word_is_spelled():
    assert ordinary.read("How do you spell necessary?").text == ordinary.read("how is necessary spelled").text == "necessary: N-E-C-E-S-S-A-R-Y."
    assert ordinary.read("how is Anna") is None and ordinary.read("how do you spell it") is None


def test_an_hour_with_am_is_the_morning():
    """"Remind me at 7:30 am" was half past seven in the evening, to say "am" (2026-12-24)."""
    when = lambda said: extras.match(said).keys  # noqa: E731
    what, at, note = when("remind me at 7:30 am")
    assert (what, datetime.fromisoformat(at).hour, note) == ("remind", 7, "")
    assert datetime.fromisoformat(when("remind me at 7 pm")[1]).hour == 19 and when("remind me at 7 pm")[2] == ""
    assert when("remind me at 7:30 am to call mom")[2] == "call mom"


@pytest.mark.parametrize(
    "said, means",
    [
        ("il fait quel temps demain", "google météo demain"), ("quel temps fait-il ?", "google météo"), ("convertis 10 dollars en euros", "google 10 dollars en euros"), ("baisse un peu le son", "turn it down a bit"),
        ("la chanson d'avant", "previous song"), ("descends jusqu'en bas", "scroll to the bottom"), ("passe sur Discord", "switch to Discord"), ("ouvre mes téléchargements", "open my downloads"),
        ("qu'est-ce que tu sais faire", "what can you do"), ("ne l'envoie pas", "don't send it"), ("non pas ça", "no, not that"), ("arrête d'écouter", "stop listening"), ("mets la fenêtre en plein écran", "make the window full screen"),
    ],
)  # fmt: skip
def test_french_of_a_normal_day(said, means):
    assert ordinary.known(said) == means


@pytest.mark.parametrize("said", ["envoie cette fenêtre sur l'espace 2", "envoie-le à Paul", "passe sur l'espace 3", "ouvre le dernier fichier que j'ai téléchargé", "répète après moi", "mets du rouge", "écris que la chanson d'avant était mieux"])
def test_other_french_stays_as_it_is(said):
    assert ordinary.known(said) == said


@pytest.mark.parametrize(
    "front, said, means",
    [
        ("Spotify", "play it again", "previous song"), ("Spotify", "start the song over", "previous song"), ("Spotify", "play something by Daft Punk", "play the artist Daft Punk"), ("Spotify", "shuffle my songs", "shuffle"),
        ("Spotify", "search for lofi", "search for lofi on Spotify"), ("steamwebhelper", "show my games", "open my library on Steam"), ("steamwebhelper", "who is online", "show my friends on Steam"),
        ("steamwebhelper", "check for updates", "open the downloads on Steam"), ("steamwebhelper", "is Hades on sale", "how much is Hades on Steam"), ("steamwebhelper", "search for a racing game", "search for racing on Steam"),
        ("notepad", "fix my spelling", "correct the mistakes"), ("notepad", "close without saving", "close this window"), ("brave", "who sings this", "what song is this"),
    ],
)  # fmt: skip
def test_in_the_program_in_front(front, said, means):
    assert ordinary.known(said, front) == means


@pytest.mark.parametrize("front, said", [("brave", "play it again"), ("brave", "show my games"), ("brave", "check for updates"), ("steamwebhelper", "how much is this game"), ("steamwebhelper", "is it on sale"), ("notepad", "is this correct"), ("Spotify", "search for lofi on YouTube")])
def test_elsewhere_or_about_something_else(front, said):
    assert ordinary.known(said, front) == said
