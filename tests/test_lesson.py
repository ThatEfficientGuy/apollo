"""A lesson is a conversation (server/lesson.py). The sentences are the user's
own, from the lesson in which Apollo said nothing and kept nothing."""

import asyncio
import json
from types import SimpleNamespace as N

import pytest
from test_conversation import FILE, hears
from test_keeps_listening import Judge, Session, listener, say

from freefall.instant import Intent
from freefall.server import answers, converse, cues, learned, lesson, listening, misheard, recollect, rewrite, taught

FACTS = {"brave": "Brave", "discord": "Discord", "steam": "Steam"}


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(misheard, "installed", lambda: FACTS)
    monkeypatch.setattr(misheard, "known_names", lambda: FACTS)
    monkeypatch.setattr(lesson, "QUIET_S", 0.05)
    monkeypatch.setattr(listening, "HOLD_S", 0.05)
    taught.just_now.clear()


def pupil(tmp_path, monkeypatch, model=lambda system, user: ""):
    """A session with a model that says what `model` gives."""
    s = N(platform="windows", owner=True, mode="drive", cfg=N(data_dir=str(tmp_path)), lesson=None, memory="", remembers=None, says=[], app=[], ring=None, asked=[], busy=False)
    s.listener = N(speaking=False, held="", unheard=float("-inf"))
    s.front_app, s.turn_busy = lambda: "Discord", lambda: s.busy

    async def emit(kind, /, **data):
        if kind == "say":
            recollect.replied(s, data["text"])
            s.says.append(data["text"])
        elif data.get("label") == "Apollo":
            s.app.append(data["detail"])

    async def ask(session, system, user, most, shot=None, seconds=0):
        s.asked.append(user)
        return model(system, user)

    s.emit = emit
    monkeypatch.setattr(lesson, "_model", ask)
    return s


async def tell(s, text):
    intent = taught.hear(s, text)
    if intent is None:
        return None
    if intent.keys[0] == "told":
        lesson.told(s, text)
        return "told"
    recollect.heard(s, text)
    out = await taught.answer(s, intent)
    if isinstance(out, str) and out:
        await s.emit("say", text=out)
    return out


def test_the_users_lesson(tmp_path, monkeypatch):
    def model(system, user):
        if system.startswith("You are Apollo"):
            return "Okay, so only the English part of the text has to go."
        return "NAME: delete the English part\nSTEP: delete the English part of the text"

    s = pupil(tmp_path, monkeypatch, model)

    async def go():
        recollect.heard(s, "Delete the English part.")
        recollect.replied(s, "Stopped after 10 turns without finishing")
        first = await tell(s, "Okay, so let me teach you what I meant.")
        assert "I'm listening" in first and "“Delete the English part”" in first and s.app == ["teach_on"]
        s.lesson.add({"kind": "click", "name": "Envoyer un message dans Quiet Corner", "app": "Discord"})
        for said in ("You see there is an English part of the text.", "And then you translated it?", "I want you to delete the English part of the text, which is this part."):
            assert await tell(s, said) == "told"
        await asyncio.sleep(0.4)
        assert s.says[-1].startswith("Okay, so only the English part") and len(s.says) == 2  # one answer to all three
        # What he only asks Apollo is no part of the lesson, and gets an answer.
        assert await tell(s, "Do you remember what I just asked you?") is None and await tell(s, "Can you hear me?") is None
        assert taught.expects(s, "Can you hear me?")
        back = await tell(s, "Okay, I finished teaching you.")
        assert "When you say “Delete the English part”, I do this: delete the English part of the text. Is that right?" in back
        assert taught.load(s.cfg) == []  # nothing is kept before a yes
        assert "Learned" in await tell(s, "Yes, this is what I want.")
        assert s.lesson is None and s.app[-1] == "teach_off"
        run = taught.hear(s, "All right, do what you just learned.")
        assert run.keys == ("run",) and taught.steps_of(s.cfg, run.text) == ["Delete the English part of the text"]

    asyncio.run(go())


@pytest.mark.parametrize(
    "said",
    ["Okay, I finished teaching you.", "I finished teaching you", "I'm finished", "That's it.", "We're done", "I'm done explaining", "that's what I wanted to teach you", "Okay, the lesson is over", "Do you understand?", "What did you learn?", "J'ai fini.", "C'est tout"],
)
def test_a_lesson_ends_in_many_words(said):
    one = lesson.Lesson("x")
    one.tell("You click there")
    assert lesson.hear(one, said).keys[0] == "end"


@pytest.mark.parametrize("said", ["First you finish the level", "You see there is an English part of the text.", "And then you translated it?", "When it's done you close it", "The end of the text has to go", "Then you open the settings", "It's over there on the left"])
def test_these_belong_to_the_lesson(said):
    assert lesson.hear(lesson.Lesson("x"), said).keys == ("told",)


def test_go_ahead_learns_it_and_does_it(tmp_path, monkeypatch):
    s = pupil(tmp_path, monkeypatch, lambda system, user: "NAME: mute me\nSTEP: A1\nSTEP: A2")

    async def go():
        await tell(s, "I'm going to teach you how to mute me")
        s.lesson.add({"kind": "click", "name": "Mute", "app": "Discord"})
        await tell(s, "you press on the small microphone")
        assert "Is that right?" in await tell(s, "Go ahead.")
        out = await tell(s, "yes")
        assert isinstance(out, converse.Do) and out == ["mute me"] and "Doing it now" in s.says[-1]
        assert taught.steps_of(s.cfg, "mute me") == ["Open Discord", 'Click "Mute"']

    asyncio.run(go())


def test_a_no_and_a_correction_change_it(tmp_path, monkeypatch):
    answers_ = iter(["NAME: x\nSTEP: open Discord", "NAME: x\nSTEP: open Steam", "NAME: x\nSTEP: open Steam\nSTEP: close Brave"])
    s = pupil(tmp_path, monkeypatch, lambda system, user: next(answers_) if "NAME:" in system else "Okay.")

    async def go():
        await tell(s, "I'm going to teach you how to start my evening")
        await tell(s, "you open Discord")
        assert "open Discord" in await tell(s, "that's it")
        assert "open Steam" in await tell(s, "Not Discord, you open Steam")
        assert "What should I change?" in await tell(s, "No.") and s.lesson.plan is None
        await tell(s, "and you close Brave")
        assert "open Steam, close Brave" in await tell(s, "I'm finished")
        assert "“good evening”" in await tell(s, "Call it good evening")
        await tell(s, "yes")
        assert taught.steps_of(s.cfg, "good evening") == ["Open Steam", "Close Brave"]

    asyncio.run(go())


def test_nothing_that_nobody_said_becomes_a_step():
    one = lesson.Lesson("clean up")
    one.tell("you take out the empty lines")
    step = lambda line: lesson._step(line, one, [])  # noqa: E731
    assert step("take out the empty lines") == "Take out the empty lines"
    assert step("open PayPal and send money") is None and step("A1") is None and step("Tell the assistant to wait") is None
    assert step("type my password") is None


def test_a_click_into_the_text_only_points():
    one = lesson.Lesson("x")
    one.add({"kind": "click", "name": "Envoyer un message dans Quiet Corner", "app": "Discord"})
    one.tell("delete the English part")
    assert lesson._counts(one) == [("said", "delete the English part")]
    two = lesson.Lesson("x")
    two.add({"kind": "click", "name": "Message Sarah", "app": "Discord"})
    two.add({"kind": "text", "name": "hello", "app": "Discord"})
    two.tell("like this")
    assert ("did", 'Click "Message Sarah"') in lesson._counts(two)


def test_cut_short_it_goes_on_later(tmp_path, monkeypatch):
    s = pupil(tmp_path, monkeypatch)

    async def go():
        await tell(s, "I'm going to teach you how to mute me")
        s.lesson.add({"kind": "click", "name": "Mute", "app": "Discord"})
        await tell(s, "you press on the microphone")
        await lesson.leave(s, keep=True)  # Listen, or the app, was closed
        assert s.lesson is None and json.loads((tmp_path / lesson.DRAFT).read_text("utf-8"))["name"] == "mute me"
        assert "you press on the microphone" in await tell(s, "Let's continue the lesson")
        assert s.lesson.steps == ["Open Discord", 'Click "Mute"'] and s.lesson.name == "mute me"
        await tell(s, "Forget it")
        assert not (tmp_path / lesson.DRAFT).exists()

    asyncio.run(go())


def test_it_asks_once_whether_the_lesson_goes_on(tmp_path, monkeypatch):
    s = pupil(tmp_path, monkeypatch)

    async def go():
        await tell(s, "I'm going to teach you how to mute me")
        s.lesson.touched -= lesson.IDLE_S + 1
        await lesson.watch(s)
        await lesson.watch(s)
        assert sum("still in the lesson" in t for t in s.says) == 1

    asyncio.run(go())


def test_nothing_was_taught_yet(tmp_path, monkeypatch):
    s = pupil(tmp_path, monkeypatch)
    assert "haven't taught me anything" in asyncio.run(tell(s, "Do what you just learned"))
    assert taught.hear(s, "do it") is None and taught.hear(s, "Go ahead") is None


def test_stop_ends_the_lesson_and_loses_nothing(tmp_path, monkeypatch):
    async def go():
        s = Session()
        s.lesson, stopped, started = lesson.Lesson("x"), [], []
        s.lesson.tell("you open Discord")

        async def stop():
            stopped.append(1)

        async def start(text, **_):
            started.append(text)

        s.stop, s.start = stop, start
        ear = listener(s, Judge())
        await say(ear, "Stop.")
        await asyncio.sleep(0.2)
        return stopped, started

    stopped, started = asyncio.run(go())
    assert not stopped and started == ["I'm finished"]


# ------------------------------------------------------------- it remembers


def person(*rows):
    s = N(owner=True, platform="windows", remembers=None, cfg=N(data_dir=None))
    for who, text in rows:
        (recollect.heard if who == "u" else recollect.replied)(s, text)
    return s


def test_every_request_knows_what_came_before():
    s = person(("u", "Now translate this in French."))
    recollect.wrote(s, "Message Quiet Corner", "Pour faire un gâteau simple, commencez par préchauffer votre four", instead=True)
    recollect.replied(s, "Done. Say undo to take it back.")
    recollect.heard(s, "Delete the English part.")
    recollect.replied(s, "not finished (max_turns)")
    recollect.replied(s, "Stopped after 10 turns without finishing")
    recollect.heard(s, "try once more")
    before = recollect.told(s, "try once more")
    assert "“Message Quiet Corner”" in before and "Pour faire un gâteau" in before
    assert before.endswith("- User: Delete the English part.\n  Apollo: it did not work")
    assert "try once more" not in before


def test_the_planner_gets_it_for_any_sentence():
    from pathlib import Path

    source = Path(recollect.__file__).with_name("session.py").read_text("utf-8")
    assert 'before = recollect.told(self, task) if self.platform == "windows" else ""' in source


def test_what_it_was_shown_long_ago_in_the_same_hour_is_found(tmp_path, monkeypatch):
    monkeypatch.setattr(recollect, "_file", FILE)
    s = N(owner=True, platform="windows", remembers=None, cfg=N(data_dir=str(tmp_path)))
    recollect.heard(s, "My castle project in Blender is red")
    for i in range(40):
        recollect.heard(s, f"scroll down {i}")
    assert "castle" in recollect.past(s, "do you remember my castle project?", shown=36)
    assert "castle" not in recollect.past(s, "do you remember my castle project?")


def test_it_answers_about_what_it_was_taught(tmp_path):
    cfg = N(data_dir=str(tmp_path))
    taught.keep(cfg, "mute me", ["Open Discord", 'Click "Mute"'], "shown")
    taught.keep(cfg, "open the library", ["Open Steam"], learned.HOW)
    assert "mute me" in taught.notes(cfg, "Do you remember what I taught you?") and "library" not in taught.notes(cfg, "what did you learn")
    assert taught.notes(cfg, "What's the capital of Japan?") == ""


# ----------------------------------------------------- half a sentence, or none


def test_a_rule_said_in_three_parts_is_one(monkeypatch):
    monkeypatch.setattr(listening, "HOLD_S", 0.3)
    assert hears("For next time remember that when I say", "translate this this means you delete", "The old text.").done == ["For next time remember that when I say translate this this means you delete the old text."]


def test_half_a_rule_is_asked_about():
    s = hears("For next time remember that when I say")
    assert not s.done and "and then what?" in [d["text"] for k, d in s.sent if k == "say"][-1]


def test_half_a_rule_is_not_kept():
    s = person(("u", "Remember that when I say"))
    s.memory = ""
    assert "only heard the beginning" in asyncio.run(answers.answer(s, Intent("preference", text="remember that when i say"))) and s.memory == ""


@pytest.mark.parametrize("said, half", [("Okay so on Discord", True), ("I want you to explain", True), ("Open Discord", False), ("So open Discord", False), ("What should I open?", False), ("How do I delete", False)])
def test_what_is_only_half(said, half):
    assert cues.unfinished(said) == half


def test_a_sentence_without_sense_closes_nothing():
    """"Oké, altijd longen." closed Discord and minimized Steam."""
    s = person(("u", "open brave."), ("a", "Brave is in front."))
    got = converse.parse("DO: close Discord\nDO: minimize Steam\nDO: move Apollo to the front", s, "Oké, altijd longen.", ["Discord", "Steam", "Apollo"])
    assert not isinstance(got, converse.Do) and "Oké, altijd longen" in got
    assert converse.parse("DO: close Discord", s, "Close Diskord", ["Discord"]) == ["close Discord"]


# ------------------------------------------------- a long text in a small box


def test_a_long_text_is_still_found_and_clicked_where_it_shows():
    """The French went after the English: the click on the middle of the box
    landed on a message far above it, and then the box looked gone."""
    from freefall.elements import parse_table
    from freefall.server.front import FrontElements

    row = {"n": 1, "role": "field", "label": "Message Quiet Corner", "x": 400, "y": -1000, "w": 800, "h": 1900, "value": "x"}
    data = dict(table="front", frame_seq=1, frame=[1920, 1080], elements=[row])
    assert not parse_table(data).elements  # a client's own table: what is off the frame stays out
    (el,) = parse_table(data, 300, whole=True).elements.values()
    assert (el["y"], el["h"]) == (0, 900)

    asked = []

    async def ax_query(at=None):
        asked.append(at[1])
        inside = at[1] > 760  # only the lowest part is on the screen
        s.ax_at = [{"role": "field", "x": 400, "y": -1000, "w": 800, "h": 1900}] if inside else [{"role": "text", "x": 400, "y": at[1] - 5, "w": 300, "h": 20}]

    s = N(capabilities={"ax.at"}, ax_frame=[1920, 1080], ax_query=ax_query)
    frame = N(width=1920, height=1080)
    x, y = asyncio.run(FrontElements(s).spot(el, frame))
    assert x == 800 and 760 < y < 900 and asked[0] == 450
    # A small box is clicked in its middle, with no questions.
    asked.clear()
    assert asyncio.run(FrontElements(s).spot({**el, "y": 990, "h": 44}, frame)) == (800, 1012) and not asked


def test_when_i_say_and_nothing_more_is_asked_about(tmp_path):
    s = N(platform="windows", owner=True, mode="drive", cfg=N(data_dir=str(tmp_path)), lesson=None, memory="", remembers=None)
    intent = taught.hear(s, "When I say party time.")
    with pytest.raises(taught.Meaning) as asked:
        asyncio.run(taught.answer(s, intent))
    assert "What should I do when you say “party time”?" == asked.value.text
    again = taught.hear(s, asked.value.answer("Open Steam and close Brave."))
    assert again.keys == ("macro", "Open Steam", "Close Brave") and again.text == "party time"


def test_a_rule_about_something_it_can_do_replaces_nothing(tmp_path):
    """Kept as a rule: as a skill, "translate this" would only have deleted."""
    s = N(platform="windows", owner=True, mode="drive", cfg=N(data_dir=str(tmp_path)), lesson=None)
    said = "For next time remember that when I say translate this this means you delete the old text."
    assert taught.hear(s, said) is None
    assert answers.match(said.lower().strip(" .")).kind == "preference"
    assert taught.hear(s, "From now on, when I say good night, close Discord").keys == ("macro", "Close Discord")
