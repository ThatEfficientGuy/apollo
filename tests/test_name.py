"""Apollo since 0.3.20. It was called Freefall, and still answers to that."""

import pytest

from freefall.server import cues, listening, windows_tasks


@pytest.mark.parametrize("name", ["Apollo", "Apolo", "Appollo", "Apollon", "Freefall", "Free fall"])
@pytest.mark.parametrize(
    "said, left", [("{}, open Discord.", "open Discord."), ("Hey {}, what time is it?", "what time is it?"), ("Open Discord, {}.", "Open Discord."), ("OK {} mute the sound", "mute the sound")]
)
def test_it_answers_to_both_names(name, said, left):
    assert cues.called(said.format(name)) == (True, left)


@pytest.mark.parametrize(
    "text",
    ["Apollo 13 is a great movie", "Search for Apollo", "Search for Apollo 11 on YouTube", "We talked about Apollo today", "The Apollo program was expensive",
     "I watched Apollo 13 yesterday", "Apollo is slow", "Play a song by Apollo", "I bought a polo shirt"],
)  # fmt: skip
def test_not_every_apollo_is_this_one(text):
    assert cues.called(text)[0] is False


@pytest.mark.parametrize("text", ["Search for Apollo", "Search for Apollo 11 on YouTube", "Search for Apollo 13"])
def test_what_is_searched_keeps_its_name(text):
    verdict, said = cues.classify(text, listening.not_for_us)
    assert verdict == cues.REQUEST and "Apollo" in said and "Apollo" in cues.called(text)[1]


@pytest.mark.parametrize(
    "text, kind",
    [("Close Apollo", "close_companion"), ("Quit Apollo", "quit_app"), ("Close Apollo completely", "quit_app"), ("Close the Apollo app", "quit_app"), ("Ferme Apollon", "quit_app"),
     ("Close yourself", "close_companion"), ("Close Freefall", "close_companion"), ("Quit Freefall", "quit_app"), ("Hey Apollo", "chat"), ("Thanks Apollo", "chat")],
)  # fmt: skip
def test_close_and_quit_by_name(text, kind):
    assert windows_tasks.match(text).kind == kind


@pytest.mark.parametrize("said", ["{} scroll down", "{} open Discord", "hey {} press enter", "{} click on Settings", "{} type hello", "{} mute", "Good night {}"])
def test_the_new_name_does_what_the_old_one_did(said):
    from freefall.server import everyday, extras, here, onscreen

    new, old = said.format("apollo"), said.format("freefall")
    found = [(windows_tasks.match(t), everyday.match(t, "Brave"), here.parse(t), extras.match(t, "Brave")) for t in (new, old)]
    assert str(found[0]).replace("apollo", "") == str(found[1]).replace("freefall", "")
    assert bool(onscreen.request(new)) == bool(onscreen.request(old))
