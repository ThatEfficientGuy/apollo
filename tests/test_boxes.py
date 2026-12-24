"""His own message box, changed by talking to him. The app draws it
(clients/windows-app/src/look.rs, message.rs); here is what he understands."""

import asyncio
import time

import pytest
import screens as S
from freefall.server import boxes
from freefall.server.listening import on_a_text
from freefall.server.questions import Question
from world import World, living


@pytest.fixture(autouse=True)
def fresh():
    boxes.forget()
    yield
    boxes.forget()


def heard(said, before="", app="brave"):
    found = boxes.read(said, before, app)
    return "?" if isinstance(found, Question) else found and found.text


NAMED = [
    ("Ok, your box of messages is way too small.", "size ++"),
    ("Alright then increase the size of your text box on my screen.", "size +"),
    ("your text is too small, I can't read it", "size +"),
    ("make the messages you write bigger", "size +"),
    ("your text books is too small", "size +"),
    ("make your tax box a bit smaller", "size -"),
    ("I want your messages in black text on a white background", "colors #000000 #ffffff"),
    ("change the color of your text to yellow", "colors #ffd84d -"),
    ("make your box light blue", "colors - #aac0e2"),
    ("white text on a blue background for your box", "colors #ffffff #1e5ab4"),
    ("change the font of your messages to Georgia", "font georgia"),
    ("I want you to use Comic Sans for your messages", "font comic"),
    ("move your message box to the bottom right corner", "place bottom-right"),
    ("make your box see-through", "solid -"),
    ("can your messages be in dark mode", "colors #ffffff #1f2024"),
    ("your message box should be wider", "width +"),
    ("size 24 for your text", "size 24"),
    ("put your box back to normal", "reset"),
    ("make your box bigger, black on white and on the right", "size +; colors #000000 #ffffff; place right"),
    ("make your text bold and red", "bold on; colors #c62828 -"),
    ("close your message", "hide"),
    ("bring back your last message", "show"),
    ("keep your message there", "keep"),
    ("ta bulle est trop petite", "size +"),
    ("agrandis ta boîte de texte", "size +"),
    ("mets ton texte en noir sur fond blanc", "colors #000000 #ffffff"),
    ("les messages que tu écris sont trop petits", "size +"),
    ("mets tes messages à gauche", "place left"),
    ("ferme ton message", "hide"),
    ("make your message box look better", "?"),
    ("I don't like your box", "?"),
    ("change the colors of your box", "?"),
    ("move your box somewhere else", "?"),
    ("rends ta bulle plus belle", "?"),
]


@pytest.mark.parametrize("said, told", NAMED)
def test_his_box_by_its_name(said, told):
    assert heard(said) == told
    assert on_a_text(said)  # and it is for him, music or not


@pytest.mark.parametrize(
    "said, told",
    [("can you make it like bigger on my screen?", "size +"), ("And change the colors, put black and white.", "colors #000000 #ffffff"), ("Or blue and white.", "colors #1e5ab4 #ffffff"), ("even bigger", "size ++"), ("no, smaller", "size -"), ("no, the other way around", "swap"), ("undo that", "undo"), ("on the left", "place left"), ("make it look better", "?"), ("en bleu", "colors - #1e5ab4"), ("keep it there", "keep")],
)
def test_it_goes_on(said, told):
    assert heard(said) is None
    boxes.state.at = boxes.time.monotonic()
    assert heard(said) == told


OTHERS = ["open Steam", "make the video bigger", "pause the video", "click on the left button", "close it", "close yourself", "search for blue shoes", "translate it in French", "put Brave on the left", "turn it up", "go back", "next video", "thanks", "no", "Okay, globally, your capabilities are way better right now."]
COLD = ["bigger", "make the text bigger", "write your message to Sarah", "translate the message", "make the message shorter", "put your answer in the text box", "type your answer in the chat", "send your message", "delete your message", "click on the text box", "make the text you wrote shorter", "your last message was wrong", "close your window", "show me the message from Sarah", "what does your message say", "make my message box bigger", "continue"]


@pytest.mark.parametrize("said", OTHERS + COLD)
def test_what_is_about_something_else(said):
    assert heard(said) is None
    boxes.wrote("A summary of the page, some lines long.")
    assert heard(said) is None
    if said in OTHERS:
        boxes.state.at = boxes.time.monotonic()
        assert heard(said) is None


def test_colours_alone_when_his_words_are_in_sight():
    assert heard("black text on white") is None
    boxes.wrote("A summary.")
    assert heard("Black text on white.") == "colors #000000 #ffffff"
    assert heard("Black text on white.", app="WINWORD") is None  # his own letter, maybe
    assert heard("close the message") == "hide"
    assert heard("next") is None
    boxes.wrote("A long story. " * 300)
    assert heard("next") == heard("show me the rest") == "next"


def test_he_meant_the_box_before_already():
    said = "I was talking about the messages you write on my screen right now."
    assert heard(said, "can you make it bigger on my screen?") == "size +"
    assert heard(said, "open Steam") == "?"


def run(story):
    async def go():
        w = World("brave", {"page": S.NEW_TAB}, {}, "page", windows=[("Discord", "#general")], listed=True)
        with pytest.MonkeyPatch.context() as patch:
            async with living(w, patch, "fake:none") as (s, ask):
                return [(said, *(await ask(said))) for said in story]

    return asyncio.run(go())


def test_the_user_s_own_words():
    out = run(["Ok, your box of messages is way too small.", "can you make it like bigger on my screen?", "And change the colors, put black and white.", "Or blue and white."])
    did = [d for _, d, _ in out]
    assert did == [["itself box:size ++"], ["itself box:size +"], ["itself box:colors #000000 #ffffff"], ["itself box:colors #1e5ab4 #ffffff"]]


def test_better_is_asked_back_and_answered_in_any_words():
    out = run(["make your message box look better", "2", "white on blue"])
    assert "What should I change?" in out[0][2] and "Which colours?" in out[1][2]
    assert out[0][1] == out[1][1] == [] and out[2][1] == ["itself box:colors #ffffff #1e5ab4"]
    out = run(["make your message box look better", "bigger, and black on white"])
    assert out[1][1] == ["itself box:size +; colors #000000 #ffffff"]


def test_the_box_and_something_else():
    out = run(["make your text bigger and open Discord"])
    assert out[0][1][0] == "itself box:size +" and any("iscord" in x for x in out[0][1][1:])


@pytest.mark.parametrize(
    "said, kind",
    [("For now, close yourself.", "close_companion"), ("thanks, close yourself", "close_companion"), ("ferme-toi pour l'instant", "close_companion"), ("Apollo, disappear", "close_companion"), ("good night, go to sleep", "sleep"), ("that's it for now, go to sleep", "sleep"), ("shut up", "sleep"), ("tais-toi", "sleep"), ("stop listening", "listen_off"), ("close Claude", "close_app"), ("close the window for now", None)],
)
def test_leave_and_sleep_whatever_is_said_around_it(said, kind):
    from freefall.server import windows_tasks

    found = windows_tasks.match(said)
    assert (found.kind if found else None) == kind or kind is None and found.kind not in windows_tasks.ABOUT_FREEFALL


def test_close_yourself_never_closes_the_program_in_front():
    out = run(["For now, close yourself."])
    assert out[0][1] == ["itself close_companion"]


def test_a_little_further_and_so_much_from_a_side():
    """He knew nine places only: "a little bit to the right" jumped to the far
    right, and what he did not understand clicked Close in the window in front
    (user's log, 2026-12-23)."""
    talk = [
        ("I want you to make your text box a little bit bigger, like 15% bigger. I want to have a wide background. And black text", "size *1.15; colors #000000 #ffffff"),
        ("put this to the left of my screen.", "place left"), ("A little bit to the right.", "nudge 8 0"), ("No, not completely to the right, like left of my screen, but 25% to the right.", "at 25 -"),
        ("Can you put it to the top again? Top center.", "place top"), ("a bit lower", "nudge 0 8"), ("un peu plus à gauche", "nudge -8 0"), ("plus haut", "nudge 0 -12"), ("too far to the left", "nudge 12 0"),
        ("30 percent wider", "width *1.3"), ("make it 10% smaller", "size *0.9"), ("a quarter from the left", "at 25 -"), ("put it back where it was", "undo"), ("at the top, on the left", "place top-left"),
        ("it's too low", "nudge 0 -12"), ("trop à droite", "nudge -12 0"), ("half way down", "at - 50"), ("20% du haut", "at - 20"), ("no, I mean on the left", "place left"), ("beaucoup plus à droite", "nudge 30 0"),
        ("your box should be a bit lower and to the left", "nudge 0 8; nudge -8 0"), ("25% from the right", "at 75 -"), ("in the middle", "place middle"), ("déplace ta bulle un peu vers la droite", "nudge 8 0"),
    ]  # fmt: skip
    boxes.forget()
    for said, told in talk:
        assert boxes.read(said).text == told, said
        boxes.state.at = time.monotonic()


@pytest.mark.parametrize("said", ["a little to the right", "scroll down a little", "put Blender 25% to the right", "move the window to the left", "go up"])
def test_it_is_not_his_box_when_nobody_spoke_of_it(said):
    boxes.forget()
    assert boxes.read(said) is None


def test_it_is_something_else_after_something_else_was_named():
    boxes.forget()
    boxes.state.at = time.monotonic()
    boxes.heard("Okay, that's good")
    assert boxes.read("put it on the left").text == "place left"
    boxes.heard("open Steam")
    assert boxes.read("put it on the left") is None


def test_what_he_can_do_about_it_is_shown_when_more_power_is_wished_for():
    boxes.forget()
    asks = boxes.read("I need you to have more power on your textbox. Control.TextBox. Be well")
    assert "What should I change?" in str(asks)


@pytest.mark.parametrize("said, app, there", [
    ("Can you put it to the top again? Top center.", "Brave", "place top"), ("No, not completely to the right, like left of my screen, but 25% to the right.", "Brave", "at 25 -"), ("put it bottom center", "Discord", "place bottom"), ("mets-le en haut au milieu", "Brave", "place top"),
    ("put it top center", "PowerPoint", None), ("Move it 25% to the right", "Blender", None), ("put it on the left", "Brave", None), ("move Discord to the top", "Brave", None), ("put Brave 25% to the right", "Brave", None), ("skip 25 percent of the video", "Brave", None), ("go to the top", "Brave", None),
    ("put the window in the middle", "Brave", None), ("click on the top center button", "Brave", None), ("scroll to the bottom center", "Brave", None), ("put the title top center", "Brave", None),
])  # fmt: skip
def test_a_place_only_his_box_can_go_to(monkeypatch, said, app, there):
    """Real Brave, 2026-12-23: with no talk of the box before, he clicked a tab nobody had named."""
    monkeypatch.setattr(boxes.state, "at", float("-inf"))
    monkeypatch.setattr(boxes.state, "said", ("", float("-inf")))
    found = boxes.read(said, "", app)
    assert (found and found.text) == there
