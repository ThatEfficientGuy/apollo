"""Changes to a message that need no model (wording.py): the user's own 25
sentences of 2026-12-23, and others like them."""

import pytest

from freefall.server import wording as W

A = "I'm ready to play a game and improve my ID."


@pytest.mark.parametrize("said, new", [
    ("I just want to say yo I'm back", "Yo, I'm back."), ("No. I meant yo I'm back.", "Yo, I'm back."), ("Okay, put it like more chill, like say. Yo, I'm back.", "Yo, I'm back."),
    ("Ok, what I wanted to say is that I'm ready to play again.", "I'm ready to play again."), ("This is not what I meant to say. What I meant to say is that I'm ready to play a game. So change the message.", "I'm ready to play a game."),
    ("make it say see you tonight at eight", "See you tonight at eight."), ("just say: thanks for yesterday!", "Thanks for yesterday!"), ("it should say I can't come, sorry", "I can't come, sorry."), ("Je voulais juste dire que je suis prêt", "Je suis prêt."), ("Ce que je voulais dire c'est que je suis en retard", "Je suis en retard."), ("Écris juste : j'arrive", "J'arrive."),
    ("what I want to say is hey Marc I'm on my way, that's it", "Hey Marc I'm on my way."),
])  # fmt: skip
def test_the_words_they_say_are_the_text(said, new):
    assert W.edit(A, said) == (new, "") and W.about(said)


@pytest.mark.parametrize("old, said, new", [
    (A, "Okay, now I say ID. I don't mean ID. I mean IDer.", "I'm ready to play a game and improve my idea."), (A, "OK, change ID with IDEA.", "I'm ready to play a game and improve my idea."), ("Improve my IDEA today.", "Ok, put idea in lowercase.", "Improve my idea today."),
    ("See you Tuesday at 5.", "not Tuesday, Friday", "See you Friday at 5."), ("See you Tuesday at 5.", "it's Friday, not Tuesday", "See you Friday at 5."), ("I like discord.", "put discord in capitals", "I like DISCORD."), ("On se voit mardi.", "pas mardi, jeudi", "On se voit jeudi."), ("My cat is ill.", "I didn't say cat, I said car", "My car is ill."),
])  # fmt: skip
def test_one_word_for_another(old, said, new):
    assert W.edit(old, said) == (new, "")


@pytest.mark.parametrize("old, said, new", [
    (A, "Okay, forget the ID.", "I'm ready to play a game."), ("I'm ready to play a game and improve my idea.", "Forget the idea.", "I'm ready to play a game."), (A, "Delete the ID part of the message.", "I'm ready to play a game."),
    ("Yo, I'm back at Point Carré, ready to jump into a game and get my ID improved!", "Ok, I told you to not put the ID part.", "Yo, I'm back at Point Carré, ready to jump into a game!"), ("Yo, I'm back and ready to play while improving my ID!", "Forget the ID in the message.", "Yo, I'm back and ready to play!"),
    ("Hi Tom. My car is broken. Can you pick me up?", "remove the part about the car", "Hi Tom. Can you pick me up?"), ("I'm late because of the bus, start without me.", "don't talk about the bus", "I'm late, start without me."), ("Salut, je suis prêt et je veux améliorer mon ID.", "enlève la partie sur l'ID", "Salut, je suis prêt."),
    ("Hey, I'm sick, so I can't come.", "without the sick part", "Hey, so I can't come."),
])  # fmt: skip
def test_a_part_goes_and_the_rest_stays_whole(old, said, new):
    found = W.edit(old, said)
    assert (found[0] if found else None) == new and (found is None or found[1])


@pytest.mark.parametrize("said", ["I meant Discord", "I said close it", "I just want to say", "make it shorter", "delete the message", "delete everything", "delete the last sentence", "I meant the other one", "I just wanted to open Steam", "say it in French", "forget it", "what I want is a pizza place", "Ok, delete the message.", "remove the emojis"])
def test_what_is_no_such_change(said):
    assert W.edit(A, said) is None


@pytest.mark.parametrize("said, left", [
    ("I want to tell Point Carré that I'm ready to play a game, improve my ID", "I want to tell Point Carré that I'm ready to play a game"), ("tell Sarah I can't come tonight, please improve my idea.", "tell Sarah I can't come tonight"), ("dis à Paul que je serai en retard, améliore mon texte", "dis à Paul que je serai en retard"),
    ("tell my teacher I want to improve my English", "tell my teacher I want to improve my English"), ("improve my text", "improve my text"),
])  # fmt: skip
def test_an_order_to_him_is_not_in_the_message(said, left):
    assert W.meant_for_him(said) == left
