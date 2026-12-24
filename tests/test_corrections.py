"""Learning from being corrected (server/corrections.py): what a correction
means, which ones teach something, that it is right the next time, and that it
can be seen and taken back."""

import asyncio
from types import SimpleNamespace

import pytest

from freefall.server import corrections, misheard, taught


@pytest.mark.parametrize(
    "before, said, request_",
    [
        ("open discourse", "no, I said Discord", "open Discord"),
        ("open discourse", "No, I meant Discord.", "open Discord"),
        ("open discourse", "I said open Discord", "open Discord"),
        ("open discourse", "not discourse, Discord", "open Discord"),
        ("open the music", "no I meant open Spotify, remember that", "open Spotify"),
        ("ouvre le discours", "non, je voulais dire Discord", "ouvre Discord"),
        ("ouvre la musique", "non, je voulais dire ouvre Spotify", "ouvre Spotify"),
        ("open the music", "that's nice", None),
        ("open the music", "I said that yesterday to my friend and he laughed about it", None),
        ("open the music", "no", None),
        ("open the music", "open Spotify", None),
    ],
)
def test_what_was_meant(before, said, request_):
    found = corrections.meant(before, said)
    assert (found and found[0]) == request_


def test_for_always():
    assert corrections.meant("open the music", "no, I meant open Spotify, remember that") == ("open Spotify", True)
    assert corrections.meant("open the music", "no, I meant open Spotify") == ("open Spotify", False)


@pytest.fixture(autouse=True)
def apps(monkeypatch):
    corrections.reset()
    names = {"discord": "Discord", "steam": "Steam", "brave": "Brave", "spotify": "Spotify", "blender": "Blender"}
    monkeypatch.setattr(misheard, "app_called", lambda name: names.get(name.casefold().strip()))
    yield
    corrections.reset()


@pytest.mark.parametrize(
    "before, after, how",
    [
        ("open discourse", "open Discord", "learn"),  # misheard
        ("give me big letters", "put everything in capitals", "ask"),
        ("clean my desk", "delete everything", ""),
        ("open spot if i", "open Spotify", "learn"),
        ("go to quiet corn", "go to quiet corner", "learn"),
        ("open the music", "open Spotify", "ask"),  # two things by one name
        ("open my work", "open Blender", "ask"),
        ("go in the shop", "click on MAGASIN", "ask"),  # "in" and "on" are no slip here
        ("open the second tab", "open the third tab", ""),  # the user's own slips
        ("make the car red", "make the car blue", ""),
        ("move it left", "move it right", ""),
        ("open Brave", "open Discord", ""),
        ("open Steam", "open stream", ""),
        ("play Thriller", "play Billie Jean", ""),
        ("search for cats", "search for dogs", ""),
        ("write hello to Tom", "write goodbye to Tom", ""),
        ("open this", "open Discord", ""),  # depends on the moment
        ("close everything", "close Discord", ""),  # not without asking anyway
        ("open Discord", "open Discord", ""),
    ],
)
def test_what_a_correction_teaches(before, after, how):
    assert corrections.lesson(before, after) == how


class Session(SimpleNamespace):
    async def aside(self, text):
        self.said.append(text)

    async def emit(self, kind, **data):
        self.said.append(data["text"])

    def turn_busy(self):
        return False


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.delenv("FREEFALL_APP_LEARNING", raising=False)
    s = Session(cfg=SimpleNamespace(data_dir=str(tmp_path)), said=[], question=None, stopping=False, front="Notepad")
    s.front_app = lambda: s.front
    return s


def say(session, *texts, fault=False):
    """The requests one after the other, each as it was understood."""

    async def go():
        out = []
        for text in texts:
            asked = corrections.read(session, text)
            out.append(asked)
            corrections.after(session)
            if fault:
                corrections.fault()
            await asyncio.sleep(0.7)
        return out

    return asyncio.run(go())


def test_a_misheard_word_is_right_the_next_time(session):
    assert say(session, "open discourse", "no, I said Discord") == ["open discourse", "open Discord"]
    assert session.said == ["I'll remember: “open discourse” is “open Discord”. Say “forget that” if it isn't."]
    assert say(session, "Please open discourse.") == ["open Discord"]
    assert misheard.learned(session.cfg).get("discourse") == "Discord"  # "close discourse" as well
    # Under Skills, and listed with what was taught.
    row = taught.load(session.cfg)[0]
    assert (row["name"], row["steps"], row["how"]) == ("open discourse", ["open Discord"], "meant") and "app" not in row


def test_said_out_loud(session):
    """The listener has cut off "no, I said" before the request begins."""
    say(session, "open discourse")
    corrections.heard("Apollo, no, I said Discord")
    assert say(session, "open Discord") == ["open Discord"]
    assert taught.load(session.cfg)[0]["steps"] == ["open Discord"]


@pytest.mark.parametrize("no", ["No, this is not what I meant.", "that's not what I asked for", "No this is not right.", "wrong", "I didn't mean that", "No.", "that's not it", "non, c'est pas ça", "that isn't what I wanted"])
def test_not_what_i_meant_asks_what_was(session, no):
    """What the user really says (their own sentences of 22 and 23 December)."""
    out = say(session, "open my music", no, "open Spotify")
    assert out[1][0] == "told" and ("What did you want?" in out[1][1] or "Qu'est-ce que tu voulais" in out[1][1]) and out[2] == "open Spotify"
    assert session.said == ["Next time you say “open my music”, should I always do “open Spotify”? Say yes or no."]


def test_only_the_name_is_enough_and_nothing_is_fine_too(session):
    assert say(session, "open discourse", "this is not what I meant", "Discord")[2] == "open Discord"
    assert taught.load(session.cfg)[0]["steps"] == ["open Discord"]
    corrections.reset()
    assert say(session, "open my music", "that's wrong", "never mind")[2] == ("told", "Okay.")


@pytest.mark.parametrize("said", ["no problem", "not now", "that's right", "it's not on the screen", "no way", "that's not bad", "this is not a request"])
def test_other_sentences_are_left_alone(session, said):
    assert say(session, "open my music", said)[1] == said


def test_said_again_after_it_failed(session):
    async def go(first, second, failed=True):
        corrections.reset()
        corrections.read(session, first)
        if failed:
            corrections.fault()
        corrections.read(session, second)
        corrections.after(session)
        await asyncio.sleep(0.7)

    asyncio.run(go("open the rebel tab", "open the revel tab"))
    assert [(r["name"], r["steps"]) for r in taught.load(session.cfg)] == [("open the rebel tab", ["open the revel tab"])]
    taught.save(session.cfg, [])
    asyncio.run(go("open the rebel tab", "open the revel tab", failed=False))  # both worked: two requests
    asyncio.run(go("open the rebel tab", "close the window"))
    asyncio.run(go("open my music", "open Spotify"))  # may be something else: not asked about
    assert taught.load(session.cfg) == [] and session.question is None


def test_the_switch_for_learning_counts(session, monkeypatch):
    monkeypatch.setenv("FREEFALL_APP_LEARNING", "false")
    assert say(session, "open discourse", "no, I said Discord") == ["open discourse", "open Discord"]  # done all the same
    assert session.said == [] and taught.load(session.cfg) == []


def test_forget_that(session):
    say(session, "open discourse", "no, I said Discord")
    assert say(session, "forget that") == [("told", "Okay, “open discourse” means what it did before.")]
    assert taught.load(session.cfg) == [] and "discourse" not in misheard.learned(session.cfg)
    assert say(session, "open discourse") == ["open discourse"]


def test_two_things_by_one_name_are_asked_about_once(session):
    say(session, "open the music", "no, I meant open Spotify")
    assert session.said == ["Next time you say “open the music”, should I always do “open Spotify”? Say yes or no."]
    assert say(session, "open the music") == ["open the music"]  # not before a yes
    assert "from now on" in asyncio.run(session.question.answer("yes")(session))
    session.question = None
    assert say(session, "open the music") == ["open Spotify"]


def test_a_no_is_not_asked_again_but_can_be_changed(session):
    say(session, "open the music", "no, I meant open Spotify")
    session.question, session.said = None, []
    say(session, "open the music", "no, I meant open Spotify")
    assert session.said == [] and session.question is None
    assert say(session, "remember that")[0][0] == "told" and say(session, "open the music") == ["open Spotify"]


def test_what_did_not_work_teaches_nothing(session):
    say(session, "open discourse", "no, I said Discord", fault=True)
    assert session.said == [] and taught.load(session.cfg) == []


def test_a_request_that_ended_undone_teaches_nothing(session):
    session.stopped = set()

    async def go():
        corrections.read(session, "open discourse")
        corrections.read(session, "no, I said Discord")
        corrections.after(session)
        session.stopped.add("t2")  # nothing was told as an error (real Notepad)
        await asyncio.sleep(0.7)

    asyncio.run(go())
    assert session.said == [] and taught.load(session.cfg) == []


def test_corrected_twice_keeps_the_first_words(session):
    async def go():
        for text in ("open discourse", "no, I said the disc", "no, I said Discord"):
            corrections.read(session, text)
            corrections.after(session)
        await asyncio.sleep(0.8)

    asyncio.run(go())
    assert [(r["name"], r["steps"]) for r in taught.load(session.cfg)] == [("open discourse", ["open Discord"])]


def test_inside_a_program_it_counts_only_there(session):
    say(session, "click the gears", "no, I meant click the gear, remember that")
    assert taught.load(session.cfg)[0]["app"] == "notepad"
    session.front = "Blender"
    assert say(session, "click the gears") == ["click the gears"]
    session.front = "Notepad"
    assert say(session, "click the gears") == ["click the gear"]


def test_a_late_remark_is_no_correction(session, monkeypatch):
    say(session, "open discourse")
    monkeypatch.setattr(corrections._last, "at", corrections._last.at - 60)
    assert say(session, "I said Discord") == ["I said Discord"]
