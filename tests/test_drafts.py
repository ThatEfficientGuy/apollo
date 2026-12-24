"""A message from a rough idea, a better prompt, and every change to them, on
a made-up computer. The model's part is written here; how well the real one
writes is measured with NIGHT/tools/ideas.py."""

import asyncio

import pytest
import screens as S
from freefall.server import chain, drafts, places, quick, rewrite, sight
from freefall.instant import Intent
from world import World, living

BOX = "Envoyer un message dans Quiet Corner"
CHAT = [*[t for t in S.DISCORD if not t[1].startswith("Envoyer")], ("field", BOX, 430, 1010, 1100, 40)]


def chat():
    w = World("Discord", {"chat": CHAT}, {}, "chat", windows=[("brave", "New Tab - Brave")], listed=True)
    w.focus = BOX
    return w


@pytest.fixture(autouse=True)
def fresh():
    drafts.forget()
    drafts.spoken.clear()
    rewrite._last.clear()
    yield
    drafts.forget()
    drafts.spoken.clear()
    rewrite._last.clear()


def model(monkeypatch, *replies):
    asked = []

    async def ask(session, system, user, most, warmth=0.2):
        asked.append((system, user))
        return replies[min(len(asked), len(replies)) - 1]

    monkeypatch.setattr(rewrite, "_ask", ask)
    return asked


@pytest.mark.parametrize(
    "said, who",
    [
        ("tell Sarah I can't come on Friday, something came up, maybe next week", "Sarah"),
        ("write a message to my boss saying that I'm sick today and I'll work from home tomorrow", "my boss"),
        ("dis à Marie que je peux pas venir vendredi, j'ai un truc, peut-être la semaine prochaine", "Marie"),
        ("réponds-lui que je suis d'accord mais pas avant lundi, et qu'il doit amener la perceuse", ""),
        ("Alright, I want to explain to someone how to play League of Legends, but I don't know how to say that, so explain it for me.", ""),
    ],
)
def test_a_rough_idea_is_heard(said, who):
    found = drafts.idea(said)
    assert found is not None and found[0].casefold() == who.casefold()


@pytest.mark.parametrize("said", ["open Discord", "what did Sarah say", "tell me a joke", "go to the store", "scroll down", "how do I write a message in Discord?", "click on Sarah", "read the last message"])
def test_other_requests_are_no_idea(said):
    assert drafts.idea(said) is None and not drafts.improves(said)


@pytest.mark.parametrize(
    "said, how",
    [("make it shorter", "alter"), ("more details", "alter"), ("friendlier", "alter"), ("in French", "alter"), ("start again", "again"), ("put back the one before", "back"), ("Alright, delete what we wrote.", "clear"), ("I want you to erase the text in the chat.", "clear"), ("plus court", "alter"), ("remove the last sentence", "alter")],
)
def test_changes(said, how):
    drafts.begin(drafts.MESSAGE, "x", "Hi Sarah, I can't come.", "Discord", BOX)
    assert drafts.change(said) == how


def test_what_the_writer_gets_does_not_say_tell_sarah():
    assert drafts.brief("tell Sarah I can't come on Friday, maybe next week") == "For: Sarah. What they want to say: I can't come on Friday, maybe next week"
    assert drafts.brief("I want to explain to someone how to play chess, but I don't know how to say that, so explain it for me.") == "What they want to say: explain how to play chess."


def run(monkeypatch, tmp_path, w, *said, before=None):
    async def main():
        out = []
        async with living(w, monkeypatch, "ollama:test", tmp_path) as (s, ask):
            await asyncio.sleep(0.3)
            if before:
                before(s)
            for one in said:
                did, says = await ask(one)
                out.append((did, says, w.typed.get(BOX, "")))
        return out

    return asyncio.run(main())


def test_from_the_idea_to_the_box_and_every_change(monkeypatch, tmp_path):
    asked = model(monkeypatch, "Hey Sarah, I can't make it on Friday. Maybe next week?", "Hey Sarah, not Friday. Next week?", "Salut Sarah, pas vendredi. La semaine prochaine ?")
    out = run(monkeypatch, tmp_path, chat(), "tell Sarah I can't come on Friday, something came up, maybe next week", "shorter", "in French", "put back the one before", "delete what we wrote", "undo")
    boxes = [o[2] for o in out]
    assert boxes[0] == "Hey Sarah, I can't make it on Friday. Maybe next week?"
    assert boxes[1] == "Hey Sarah, not Friday. Next week?"
    assert boxes[2] == "Salut Sarah, pas vendredi. La semaine prochaine ?"
    assert boxes[3] == boxes[1]
    assert boxes[4] == ""
    assert boxes[5] == boxes[1]
    assert not any("?" == s[:1] or "| ?" in s for _, s, _ in out), "nothing here has to be asked"
    assert not any("return" in line for did, _, _ in out for line in did), "never sent"
    assert "Friday" in asked[1][1] and "You shorten a message" in asked[1][0]  # "shorter" has instructions of its own since 2026-12-23
    assert "Translate the whole TEXT into French" in asked[2][1]


def test_a_spoken_prompt_is_improved_without_losing_its_end(monkeypatch, tmp_path):
    asked = model(monkeypatch, "Make a website for my game.\n\n- It is dark.\n- It works on phones.")
    long = "So I want a website for my game Iron Vale, " + "and it should be dark, like medieval, " * 20 + "and the last thing is that it works on phones"
    out = run(monkeypatch, tmp_path, chat(), "Apollo, improve this prompt.", before=lambda s: drafts.heard(long))
    assert "works on phones" in asked[0][1]
    assert out[0][2].startswith("Make a website for my game.") and "phones" in out[0][2]


def test_no_prompt_yet(monkeypatch, tmp_path):
    model(monkeypatch, "never asked")
    out = run(monkeypatch, tmp_path, chat(), "improve this prompt")
    assert "Say the prompt first" in out[0][1] and not out[0][2]


def test_a_message_box_is_no_send_button():
    from freefall.server.dispatch import only_to_write_in

    for name in (BOX, "Message @sarah", "Send a message to #general", "Write a comment", "Add a comment...", "Write a reply"):
        assert only_to_write_in(name) or name.startswith("Message"), name
    for name in ("Send", "Envoyer", "Send money to Tom", "Delete message", "Send a message and delete my account", "Password", "Pay now"):
        assert not only_to_write_in(name), name


# --------------------------------------------------------- where it stands


@pytest.mark.parametrize(
    "said, name, sides",
    [
        ("On the complete left of the screen, there is the Brave icon, click on it.", "Brave", {"left"}),
        ("click the settings icon in the top right corner", "settings", {"top", "right"}),
        ("À gauche il y a l'icône de Brave, clique dessus", "Brave", {"left"}),
        ("Okay, on screen, you can read, à la une, click on it.", "à la une", set()),
        ("ouvre le dossier en haut à droite", "dossier", {"top", "right"}),
    ],
)
def test_places(said, name, sides):
    found = places.pointed(said)
    assert found is not None and found.name == name and found.sides == sides


@pytest.mark.parametrize("said", ["click on the left", "go to the right", "scroll to the bottom", "go to the top", "move the window to the left", "press the left arrow", "open Steam", "go on the right workspace", "click on the top result", "press enter"])
def test_no_places(said):
    assert places.pointed(said) is None


def test_the_one_on_that_side_is_taken(monkeypatch, tmp_path):
    w = World("steamwebhelper", {"start": [S.T("Options", 40, 300), S.T("Options", 1700, 300), S.T("Something else", 800, 500)]}, {}, "start")
    out = run(monkeypatch, tmp_path, w, "Click on Options on the right.")
    assert out[0][0] == ["click Options"] and w.at[0] > 1500


def test_one_letter_off(monkeypatch, tmp_path):
    assert sight.mended("Stork") == "store" and sight.mended("MapleStory") == "" and sight.mended("store") == ""
    w = World("steamwebhelper", {"library": S.STEAM_LIBRARY, "store": S.STEAM_STORE}, {"MAGASIN": "store"}, "library")
    run(monkeypatch, tmp_path, w, "Go in Stork.")
    assert w.page == "store"


# ------------------------------------------------------ "continue", and more


def test_continue_is_one_more_scroll():
    before = Intent("scroll", dy=360)
    assert quick.goes_on("Continue.", before, 3).kind == "scroll"
    assert quick.goes_on("keep scrolling", before, 3).kind == "keep_scrolling"
    assert quick.goes_on("Continue.", None, 3) is None
    assert quick.goes_on("Continue.", before, 500) is None


def test_requests_in_one_breath():
    one = lambda part, last: " and " not in part and "then" not in part and "," not in part  # noqa: E731
    assert chain.split("Minimize Brave, then open it again.", lambda p, last: one(p, last) and not p.endswith("it again")) == (["Minimize Brave", "open Brave"], "")
    assert chain.split("go into Workstation 3 alright, in a new tab, open YouTube.", one) == (["go into Workstation 3", "open YouTube in a new tab"], "")


def test_long_texts_keep_their_lines_and_are_never_sent(monkeypatch, tmp_path):
    new = "Make a website for my game.\n\nWhat I want\n" + "- It works on phones and it is dark, like a castle at night.\n" * 30 + "- No forum."
    model(monkeypatch, new)
    out = run(monkeypatch, tmp_path, chat(), "Apollo, improve this prompt.", before=lambda s: drafts.heard("So I want a website for my game Iron Vale and it should work on phones"))
    assert out[0][2] == new
    assert "?" not in out[0][1][:3] and not any("return" in line for line in out[0][0])


def test_parts_never_end_in_a_line_break():
    for text in ("Line one here\n\n" * 200, "word " * 500, "a" * 2500, "x\n" * 1500):
        parts = rewrite.pieces(text.strip())
        assert "".join(parts) == text.strip() and all(len(p) <= 900 and p[-1] != "\n" for p in parts)


def test_a_console_gets_no_line_breaks():
    from types import SimpleNamespace as N

    for app, keeps in (("Discord", True), ("Windows Terminal", False), ("powershell", False), ("cmd", False), ("Brave", True)):
        assert rewrite.pastes(N(capabilities={"paste"}, front_app=lambda app=app: app)) is keeps
    assert not rewrite.pastes(N(capabilities=set(), front_app=lambda: "Discord"))


# ---------------------------------------------- shorter, and more fully: counted


@pytest.mark.parametrize(
    "said, way",
    [("shorter", True), ("make it shorter", True), ("Plus court.", True), ("that's too long", True), ("more details", False), ("make it longer please", False), ("plus de détails", False),
     ("shorter and friendlier", None), ("shorter, and say I'm sorry", None), ("more details about the train", None), ("friendlier", None), ("in French", None)],
)  # fmt: skip
def test_only_the_length(said, way):
    assert drafts._length_only(said) is way


def test_what_a_shorter_text_may_not_lose():
    assert drafts.anchors("Hey Tom, are you free tonight at nine? I think Sarah comes on Friday.") == ["tonight", "friday", "nine", "tom", "sarah"]
    assert "vendredi" in drafts.anchors("Je ne peux pas venir vendredi") and "la semaine prochaine" in drafts.anchors("Peut-être la semaine prochaine ?")


LATE = "I will be late tonight because of the train, but I'll bring the dessert. You can start without me!"


@pytest.mark.parametrize(
    "answers, said, best, asked",
    [
        # The first one is good: one question to the model.
        (["Late tonight because of the train. I'll bring dessert, start without me!"], "shorter", 0, 1),
        # As long as before, and "tonight" is gone: asked again.
        (["I'm running late due to the train, but I'll bring the dessert so you can start without me.", "I'm late tonight, the train. I bring dessert, start without me!"], "shorter", 1, 2),
        # The second one loses "tonight": the first stays.
        (["I'll be late tonight due to the train, but I'll bring dessert. You can start without me!", "Late, the train. Start!"], "shorter", 0, 2),
        # Never longer when shorter was asked for, nor in another language.
        (["Je serai en retard ce soir à cause du train, mais j'apporte le dessert.", "I'm late tonight, the train. I bring dessert, start!"], "shorter", 1, 2),
    ],
)
def test_the_better_one_wins(monkeypatch, answers, said, best, asked):
    left = list(answers)

    async def ask(session, system, user, most, warmth=0.2):
        return left.pop(0)

    monkeypatch.setattr(drafts.rewrite, "_ask", ask)
    assert asyncio.run(drafts.changed(None, None, LATE, said, "change")) == answers[best]
    assert len(answers) - len(left) == asked


def test_a_select_all_that_came_too_early_does_not_mix_the_two_texts(monkeypatch, tmp_path):
    """The new text stood in the middle of the old one (real Discord,
    2026-12-23): it is seen, and written once more over all of it."""
    model(monkeypatch, "I will be late tonight, but I bring the dessert.", "I'll be a little late tonight, but I will still bring the dessert with me. Please start without me.")
    w = chat()
    keys, lost = w.keys, []

    def early(name):
        if name == "control+a" and w.typed.get(BOX) and not lost:
            lost.append(name)  # the box had not taken the click yet
            return
        keys(name)

    w.keys = early
    out = run(monkeypatch, tmp_path, w, "write a message that says I will be late tonight but I bring the dessert", "friendlier")
    assert lost and out[1][2] == "I'll be a little late tonight, but I will still bring the dessert with me. Please start without me."


# ------------------------------------------- the message of 2026-12-23, 25 sentences

CALLED = "I'm ready to play a game and improve my ID."


def _message(monkeypatch, tmp_path, text, *asked, replies=("",)):
    seen = model(monkeypatch, *replies)
    w = chat()
    w.typed[BOX] = text

    async def go():
        async with living(w, monkeypatch, "ollama:test", tmp_path) as (s, ask):
            drafts.begin("message", "tell him that I'm ready to play a game, improve my ID", text, "Discord", BOX)
            out = []
            for a in asked:
                did, told = await ask(a, 10)
                out.append((w.typed.get(BOX, ""), told, did))
            return out

    return asyncio.run(asyncio.wait_for(go(), 60)), seen


@pytest.mark.parametrize("said, text", [
    ("Okay, now I say ID. I don't mean ID. I mean IDer.", "I'm ready to play a game and improve my idea."), ("Delete the ID part of the message.", "I'm ready to play a game."), ("Okay, forget the ID.", "I'm ready to play a game."), ("I just want to say yo I'm back", "Yo, I'm back."),
    ("This is not what I meant to say. What I meant to say is that I'm ready to play a game. So change the message.", "I'm ready to play a game."), ("Okay, put it like more chill, like say. Yo, I'm back.", "Yo, I'm back."), ("I meant yo I'm back.", "Yo, I'm back."), ("change ID with IDEA", "I'm ready to play a game and improve my idea."),
])  # fmt: skip
def test_his_words_change_the_message_without_the_model(monkeypatch, tmp_path, said, text):
    ((box, told, did),), seen = _message(monkeypatch, tmp_path, CALLED, said)
    assert (box, seen) == (text, []) and "?" not in told and not any("return" in d or "enter" in d for d in did)


def test_what_was_thrown_out_does_not_come_back(monkeypatch, tmp_path):
    out, seen = _message(monkeypatch, tmp_path, CALLED, "Forget the ID.", "make it friendlier", replies=("Hey! I'm ready to play a game and improve my ID!",))
    assert out[0][0] == "I'm ready to play a game." and out[1][0] == "Hey! I'm ready to play a game!"
    assert "ID" not in seen[0][1].replace("IDEA", "")  # and the model is not even shown it


def test_no_brings_the_one_before_back(monkeypatch, tmp_path):
    out, _ = _message(monkeypatch, tmp_path, CALLED, "I just want to say yo I'm back", "No.")
    assert out[1][0] == CALLED and "before" in out[1][1], out


def test_he_never_offers_to_send(monkeypatch, tmp_path):
    from freefall.server import session as session_module
    from test_pilot import Model

    monkeypatch.setattr(session_module, "get_provider", lambda *a, **k: Model("press enter", "press enter", 'say "It stands in the box."'))
    ((_, told, did),), _ = _message(monkeypatch, tmp_path, CALLED, "is it good now with him")
    assert not any("return" in d or "enter" in d for d in did) and "Press" not in told and "send" not in told.casefold()


@pytest.mark.parametrize("said", ["add a page", "add a header", "add page numbers", "insert a table with three columns", "add a table with 2 rows and 4 columns", "add a picture", "ajoute un tableau"])
def test_what_the_program_adds_is_no_change_of_the_text(said):
    assert drafts.change(said) == ""


@pytest.mark.parametrize("said", ["add a sentence about the price", "add that I will be late", "add a few details"])
def test_what_the_text_should_say_still_is(said):
    assert drafts.change(said) == "alter"


def test_hello_is_nobodys_name():
    """"Write hello my name is Paul" became a message to somebody called Hello."""
    assert drafts.idea("write hello my name is Paul") is None and drafts.change("write hello my name is Paul") == ""
    assert drafts.idea("write to Sarah that I will be late")[0] == "Sarah"
