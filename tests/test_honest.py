"""Nothing false is told as done (honest.py). The false sentences are Apollo's
own, from the user's test of 2026-12-23."""

from types import SimpleNamespace as N

import pytest
import screens as S

from freefall.server import honest, misheard

EDITOR = [S.T("Player", 80, 165), S.T("Ground", 80, 190), S.T("Script", 900, 34), S.T("Inspector", 1600, 120)]
STORY = "I see the errors in the script for the Player node. The variable 'way' has no set type, and 'move_and_slide()' is not found. I will fix the script to make the character move with the arrow keys."


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    honest.forget()
    monkeypatch.setattr(misheard, "app_called", lambda n: {"freecad": "FreeCAD", "freecom": "FreeCAD", "discord": "Discord"}.get(n.casefold()))
    yield
    honest.forget()


def did(*rows):
    for request, note in rows:
        honest._deeds.append(honest.Deed(honest.time.monotonic(), request, note, not honest.FAILED.search(note)))


def false(text, said, notes=()):
    return honest.false(N(), text, said, notes)


@pytest.mark.parametrize("text, said", [
    (STORY, "Claus Godot."),
    ("I have fixed the script so the character can move with the arrow keys. Try moving it now.", "Okay, okay. Did you learn how to move the character?"),
    ("I am working on Godot, not FreeCAD. I see errors in the Player script preventing movement. I will fix the 'way' variable type now.", "Alright, so you need to be better at free cald."),
    ("It wasn't found on your computer.", "Why can't you open freecom?"), ("FreeCAD is not installed on this PC.", "Why did it not open?"), ("I could not find FreeCAD on your computer.", "Find FreeCard."),
    ("Okay! I deleted the phone stand.", "delete the phone stand"), ("The body is deleted now.", "I can still see body"), ("The script has been corrected.", "the player falls"), ("Let me look into it.", "it does not work"), ("I'm fixing it now.", "it does not work"),
    ("J'ai corrigé le script.", "ça marche pas"), ("Je vais corriger le script.", "ça marche pas"), ("Le script est corrigé.", "ça marche pas"), ("I'll try again.", "it was not moved"),
])  # fmt: skip
def test_what_was_not_done_is_not_told(text, said):
    did(("Okay, use the arrow key.", "I tried it three times and it still had a mistake. I took it back, your game is as before."), ("Open Godot.", "Opened Godot."))
    assert false(text, said) is not None


@pytest.mark.parametrize("text, said", [
    ("Yes, I opened Godot for you.", "did you open it"), ("I closed Discord a minute ago.", "what did you do"), ("I started the game, and I could not move the character.", "what happened"), ("I could not fix the script.", "did it work"), ("I didn't delete anything.", "what did you delete"),
    ("The game was created in 2015 by Shiro Games.", "tell me about Northgard"), ("If you say yes, I will close it.", "is it safe"), ("Tell me when you are ready and I'll start.", "wait"), ("You opened FreeCAD yourself.", "who opened it"), ("I'm here.", "hello"), ("I think you made a good choice.", "I bought a bike"), ("I will not touch it.", "leave it"),
    ("Do you want me to open it?", "FreeCAD"), ("Minecraft is not installed on this PC.", "do I have Minecraft"), ("I'm sorry about that.", "it was wrong"), ("J'ai ouvert Godot.", "tu as fait quoi"), ("You said “I will fix the script”.", "what did I say"), ("The window is closed.", "why don't I see it"), ("I love that game too.", "I love Northgard"), ("Your message is about being ready to play.", "what is my message about"),
])  # fmt: skip
def test_what_is_true_or_no_claim_is_told(text, said):
    did(("Open Godot.", "Opened Godot."), ("close Discord", "Closed Discord."), ("start the game", "The game runs."))
    assert false(text, said) is None


def test_what_was_just_done_may_be_told():
    assert false("I opened the settings of Discord.", "go to the settings", ["Opened “Paramètres utilisateur”."]) is None
    assert false("I sent the message.", "go to the settings", ["Opened “Paramètres utilisateur”."]) is not None


def test_a_story_is_not_told_again_to_something_else():
    old = "There are errors in the Player script preventing movement: the way variable has no type and the slide function is missing."
    honest._words.append((honest.time.monotonic(), "Claus Godot.", old))
    again = "There are errors in the script preventing movement, the way variable type and the slide function."
    assert false(again, "Anyways, for now, close Paint.") is not None
    assert false(again, "What is wrong with the script?") is None  # asked about it
    assert false(again, "Claus Godot") is None  # the same request again


@pytest.mark.parametrize("said, answer", [
    ("Okay, okay. Did you learn how to move the character?", "No, not yet."), ("Did you open Godot?", "Yes. Opened Godot."), ("did you close it", "Yes. Closed Discord."), ("Have you deleted the phone stand?", "No, I haven't."), ("Did you rename the file?", "No. I could not rename"),
    ("Est-ce que tu as ouvert Godot ?", "Yes. Opened Godot."), ("tu as fermé Discord ?", "Yes. Closed Discord."), ("So, did you start the game?", "Yes. The game runs."), ("Did you fix the script?", "No, it did not work" ), ("Did you send the message?", "No, I haven't."),
])  # fmt: skip
def test_did_you_is_answered_from_what_was_done(said, answer):
    did(("rename the file", "I could not rename it: it is open somewhere."), ("fix the script", "That took too long, so I stopped."), ("Open Godot.", "Opened Godot."), ("start the game", "The game runs."), ("close Discord", "Closed Discord."))
    intent = honest.read(N(asking=None), said)
    assert intent is not None and honest.asked(intent).startswith(answer), honest.asked(intent)


@pytest.mark.parametrize("said", ["Did you hear me?", "did you know that Mars is red", "Did you understand?", "Did you mean Northgard?", "Why did you close it?", "what did you do", "open Godot", "have you seen my message", "did you open Steam or Epic"])
def test_other_questions_go_on(said):
    assert honest.read(N(asking=None), said) is None


def _godot(monkeypatch, tmp_path, *asked, replies):
    import test_pilot as P

    monkeypatch.setitem(P.STEAM, "editor", EDITOR)
    return P.tell(monkeypatch, tmp_path, *asked, page="editor", app="godot", model=P.Model(*replies))


def test_the_story_never_reaches_the_user(monkeypatch, tmp_path):
    # Three times the same invention: then he says that nothing was done.
    out, w, model = _godot(monkeypatch, tmp_path, "the character is falling again", replies=[f'say "{STORY}"'] * 3)
    ((acts, said),) = out
    assert "fix" not in said and "I haven't done that" in said and not acts
    assert "nothing happens after your answer" in model.prompts[1]


def test_after_a_false_word_he_does_it(monkeypatch, tmp_path):
    out, w, model = _godot(monkeypatch, tmp_path, "show me the script of it", replies=['say "I have opened the script for you."', lambda p: "click " + __import__("re").search(r"\[(\d+)[^\]]*\] Script", p)[1] + " Script"])
    ((acts, said),) = out
    assert "click Script" in acts and "I have" not in said


def test_his_own_stories_are_left_out_after_a_false_word(monkeypatch, tmp_path):
    first = "The player stands on the ground and the inspector shows his speed."
    out, w, model = _godot(monkeypatch, tmp_path, "tell me about this scene", "make him jump higher", replies=[f'say "{first}"', 'say "I have changed the jump."', 'say "I can not do that here."'])
    assert first in model.prompts[1] and first not in model.prompts[2]
    assert "I can not do that here" in out[1][1]


def test_what_was_done_is_kept_apart_from_what_was_said(monkeypatch, tmp_path):
    _godot(monkeypatch, tmp_path, "close Discord", "tell me about this scene", replies=['say "I see a player and the ground."'])
    assert any(d.ok and "Closed Discord" in d.note for d in honest.deeds()) and not any("player" in d.note for d in honest.deeds())
    assert [t for *_, t in honest._words] == ["I see a player and the ground."]
