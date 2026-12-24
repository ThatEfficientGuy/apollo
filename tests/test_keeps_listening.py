"""It keeps listening: through a pause, while it works, and after it is done.
The sentences are the user's own, from the logs of the day they were ignored."""

import asyncio
from types import SimpleNamespace as N

import pytest

from freefall.audio.voice import VoicePipeline
from freefall.decide.base import Answer
from freefall.server import cues, listening, misheard, recollect
from freefall.server.listening import AddressedDecider, Listener
from freefall.server.questions import Question


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    known = {"discord": "Discord", "brave": "Brave", "notepad": "Notepad"}
    monkeypatch.setattr(misheard, "installed", lambda: known)
    monkeypatch.setattr(misheard, "known_names", lambda: known)
    monkeypatch.setattr(listening, "HOLD_S", 0.15)
    recollect.forget()


class Judge:
    name = "judge"

    def __init__(self, p=0.0):
        self.p, self.asked = p, []

    async def decide(self, questions, *, text="", images=(), state=None):
        self.asked.append(text)
        return [Answer(q.name, q.kind, probability=self.p) for q in questions]


class Session(N):
    """What the listener needs of a session; a request takes `long` seconds."""

    def __init__(self, long=0.0):
        super().__init__(platform="windows", mode="drive", owner=True, cfg=N(data_dir="."), asking=None, confirming=None, planning=None, stopping=False)
        self.long, self.job, self.done, self.sent, self.chats = long, None, [], [], []

    def turn_busy(self):
        return self.job is not None and not self.job.done()

    async def emit(self, kind, /, **data):
        self.sent.append((kind, data))

    async def _work(self, text):
        await asyncio.sleep(self.long)
        self.done.append(text)
        self.listener.finished()

    async def start(self, text, user=False):
        assert not self.turn_busy()
        self.job = asyncio.create_task(self._work(text))

    def start_instant(self, text, intent, user=False):
        self.chats.append((intent.kind, text))

    def ask(self, text, question):
        self.asking = question

    async def stop(self):
        self.listener.waiting.clear()
        if self.job:
            self.job.cancel()

    def front_elements(self):
        return None

    def heard(self):
        return [(d["action"], d["text"]) for k, d in self.sent if k == "listen.heard"]


def listener(session, judge=None):
    ear = session.listener = Listener(session)
    ear.decider = AddressedDecider(
        judge or Judge(),
        chat=True,
        asking=lambda: session.confirming or session.asking,
        attentive=lambda: listening.time.monotonic() - ear.spoken_to < listening.ATTENTIVE_S,
        called=lambda: False,
        busy=session.turn_busy,
        asleep=ear.wakes,
    )
    ear.pipe = VoicePipeline(None, ear.decider, continuous=True, on_final=ear.addressed, on_ignored=ear.ignored)
    ear.task = asyncio.get_running_loop().create_future()
    return ear


async def say(ear, text):
    if whole := ear.whole(text):
        await ear.pipe.held(whole)


def run(script, long=0.0, judge=None):
    async def go():
        s = Session(long)
        ear = listener(s, judge)
        await script(s, ear)
        for _ in range(200):
            await asyncio.sleep(0.01)
            if not s.turn_busy() and not ear.waiting and not ear.held:
                break
        return s

    return asyncio.run(go())


def test_a_pause_is_not_the_end_of_the_sentence():
    async def script(s, ear):
        await say(ear, "Open the conversation called")
        await asyncio.sleep(0.02)
        assert not s.heard()
        await say(ear, "Quiet corner.")

    assert run(script).done == ["Open the conversation called quiet corner."]


def test_begun_again_after_the_pause():
    async def script(s, ear):
        await say(ear, "Open the converse")
        await say(ear, "Open the conversation called quiet corner.")

    assert run(script).done == ["Open the conversation called quiet corner."]


def test_a_finished_request_does_not_wait():
    async def script(s, ear):
        await say(ear, "Open Discord.")
        assert s.heard() == [("task", "Open Discord.")]

    run(script)


def test_what_never_goes_on_is_taken_as_it_is():
    async def script(s, ear):
        await say(ear, "Open Notepad and")
        await asyncio.sleep(0.4)

    assert run(script).done == ["Open Notepad"]


def test_the_end_of_a_request_said_after_it():
    async def script(s, ear):
        await say(ear, "Go in quiet corner.")
        await asyncio.sleep(0.03)
        await say(ear, "in this cloud.")

    # Judged: "go in quiet corner" is for it here since it was just spoken to.
    s = run(script, judge=Judge(0.97))
    assert s.done[-1].lower().startswith("go in quiet corner in ")


def test_what_is_asked_meanwhile_runs_next():
    async def script(s, ear):
        await say(ear, "Open Discord.")
        await say(ear, "Then open Brave.")
        await say(ear, "Open Notepad.")
        assert [a for a, _ in s.heard()] == ["task", "next", "next"]

    s = run(script, long=0.05)
    assert [x.rstrip(".") for x in s.done] == ["Open Discord", "open Brave", "Open Notepad"]


def test_stop_stops_what_was_to_come_too():
    async def script(s, ear):
        await say(ear, "Open Discord.")
        await say(ear, "Open Brave.")
        await say(ear, "Stop.")

    assert run(script, long=0.2).done == []


def test_a_correction_goes_to_the_running_task():
    notes = []

    async def script(s, ear):
        await say(ear, "Open Discord.")
        s.planning = N(add_utterance=notes.append)
        await say(ear, "No, the other one.")
        await say(ear, "Open Brave.")
        s.planning = None

    s = run(script, long=0.05)
    assert notes == ["No, the other one."] and [x.rstrip(".") for x in s.done] == ["Open Discord", "Open Brave"]


@pytest.mark.parametrize(
    "said",
    [
        "So you did maximize this curve, then you clicked again, so now it's minimized.",
        "Okay, you should remember what I just said before.",
        "Okay, do you see this girl right now?",
        "Okay, so you are not pressing in the correct spot.",
        "What do you mean you cannot see my screen?",
        "It didn't work.",
        "That's not the right conversation.",
        "Why did you open Notepad?",
    ],
)
def test_feedback_right_after_a_request_is_for_it(said):
    async def script(s, ear):
        await say(ear, "Open Discord.")
        await asyncio.sleep(0.03)
        await say(ear, said)

    assert "ignored" not in [a for a, _ in run(script).heard()]


@pytest.mark.parametrize(
    "said",
    ["free for I am not talking to anybody else, close Notepad", "FIFA, do you see this card right now?", "FIFA, open Discord", "Free phone, can you open Brave"],
)
def test_its_name_as_it_was_heard(said):
    assert cues.called(said)[0]


@pytest.mark.parametrize("said", ["Open FIFA", "It's free for you", "FIFA is a good game", "free for all"])
def test_other_words_are_not_its_name(said):
    assert not cues.called(said)[0]


@pytest.mark.parametrize(
    "said",
    ["Yeah I'll call you back later", "No no, I told him to come at eight", "Maybe I should call my sister", "Are you coming tonight?", "I love you", "Mom, where is the remote?", "We should order pizza", "Can you pass me the salt", "I need to go to the store"],
)
def test_talk_with_people_stays_theirs(said):
    async def script(s, ear):
        await say(ear, "Open Discord.")
        await asyncio.sleep(0.03)
        await say(ear, said)

    assert [a for a, _ in run(script).heard()] == ["task", "ignored"]


def test_a_video_does_not_talk_to_it_for_ever():
    async def script(s, ear):
        await say(ear, "Open Discord.")
        await asyncio.sleep(0.03)
        for n in range(12):
            await say(ear, f"What is the number {n} thing about it")

    assert [a for a, _ in run(script).heard()].count("ignored") >= 5


def test_the_name_said_again():
    async def script(s, ear):
        await say(ear, "Open the conversation called quiet corn.")
        await asyncio.sleep(0.03)
        await say(ear, "No, I said quiet corner.")

    assert run(script).done[-1] == "Open quiet corner"


def test_a_question_waiting_for_its_answer_gets_it():
    async def script(s, ear):
        s.asking = Question("Yes?", [("", "Open Brave")])
        await say(ear, "Yes.")

    assert run(script).done == ["Yes."]


def test_it_knows_what_was_said_before():
    s = Session()
    recollect.heard(s, "Open Discord")
    recollect.replied(s, "Discord is in front.")
    recollect.heard(s, "click the other one")
    assert recollect.told(s, "click the other one") == "- User: Open Discord\n  Apollo: Discord is in front."
    assert recollect.refers_back("click the other one") and not recollect.refers_back("open Brave")
    s.remembers = False
    assert recollect.lately(s) == []


def test_a_fact_counts_from_now_on():
    s = Session()
    s.memory = "Stated preferences: I use Brave\nRecent requests (newest first): Open Brave (done)"
    assert recollect.keep(s, "my name is Alex")
    assert s.memory == "Stated preferences: my name is Alex | I use Brave\nRecent requests (newest first): Open Brave (done)"


@pytest.mark.parametrize(
    "said, kind",
    [
        ("What did I just ask you to open?", "chat"), ("Why did you open Notepad?", "chat"), ("Do you remember what I told you?", "chat"), ("You clicked the wrong button", "chat"),
        ("What was my last request?", "chat"), ("What do you remember about me", "chat"), ("That was not what I asked", "chat"), ("Can you see my screen?", "sees_screen"),
        ("What do you mean you cannot see my screen?", "sees_screen"), ("Do you see Discord right now?", "sees_screen"), ("What's on my screen", "sees_screen"),
        ("Remember that I use Brave", "preference"), ("You should remember what I just said before.", "preference"),
    ],
)  # fmt: skip
def test_talk_about_the_talk_is_answered(said, kind):
    from freefall.server import windows_tasks

    assert windows_tasks.match(said).kind == kind


@pytest.mark.parametrize("said", ["Open Discord", "How do you open a file in Blender", "Where did I put my notes file", "What did you do and then click the button", "Look at the screen and click the red one"])
def test_other_requests_are_not_talk_about_it(said):
    from freefall.server import answers, windows_tasks

    found = windows_tasks.match(said)
    assert not answers.of_us(said.lower()) and (found is None or found.kind != "sees_screen")


def test_nothing_remembered_is_said_and_a_password_is_not_kept(tmp_path):
    import asyncio
    from types import SimpleNamespace

    from freefall.server import answers, recollect
    from freefall.instant import Intent

    recollect.forget()
    s = SimpleNamespace(cfg=SimpleNamespace(data_dir=tmp_path), owner=True, platform="windows", memory="", profile=None)
    assert "nothing from before" in asyncio.run(answers.answer(s, Intent("chat", text="Why did you open Blender?")))
    assert "don't keep passwords" in asyncio.run(answers.answer(s, Intent("preference", text="Remember that my password is hunter2")))
    assert s.memory == ""


@pytest.mark.parametrize(
    "said, ours",
    [
        ("Play something by Daft Punk", True), ("Reply to the last message saying thanks", True), ("Put the cube on top of the sphere", True),
        ("Put the plate on the table", False), ("He said to reply to the last message", False), ("Play it cool man", False), ("In the next video we will add a new cube", False),
        ("Move the light to the left", False),
    ],
)  # fmt: skip
def test_plain_orders_need_no_guess(said, ours):
    from freefall.server import cues, listening

    assert (cues.classify(said, listening.not_for_us)[0] == cues.REQUEST) == ours


def test_a_workspace_waits_for_its_number():
    """"Go on workstation" ... "3." clicked a 3 in another window (user's log, 2026-12-23)."""
    async def script(s, ear):
        await say(ear, "Go on workstation")
        await asyncio.sleep(0.05)
        assert not s.heard()
        await say(ear, "3.")

    assert run(script).done == ["Go on workstation 3."]


def test_stop_empties_the_line_while_it_is_being_read():
    """An error three times in one evening: pop from an empty deque."""
    async def script(s, ear):
        await ear.next_up("Open Brave")
        await asyncio.sleep(0)
        ear.waiting.clear()
        await asyncio.wait_for(ear.runner, 2)
        assert ear.runner.exception() is None

    assert run(script).done == []


def test_the_sentence_said_again_is_a_yes():
    async def script(s, ear):
        await ear._act("Delete the second file in there.")
        assert s.asking is not None and not s.done
        s.asking = None  # it lapsed, unanswered
        await ear._act("Delete the second file in there.")
        assert s.asking is None

    assert run(script).done == ["Delete the second file in there."]


def test_a_failed_step_is_not_read_out():
    from freefall.server.company import so_far

    assert so_far("I couldn't find “x”.", False) == "That didn't work. I'm trying another way."
    assert so_far("Opened Brave.", False) == "Opened Brave. Going on."


@pytest.mark.parametrize("said", ["Close yourself.", "you can close yourself", "Clothes yourself", "ferme-toi", "turn off listening"])
def test_close_yourself_does_not_wait_behind_a_thought(said):
    """It was queued; 3.8 s later the user switched listening off by hand (user's log, 2026-12-23)."""
    async def script(s, ear):
        await say(ear, "Open Brave")
        await asyncio.sleep(0.05)
        assert s.turn_busy()
        await ear.next_up("Open Discord")
        await asyncio.wait_for(ear.addressed(misheard.repair(said)), 1)
        await asyncio.sleep(0.05)
        s.quick = asyncio.get_running_loop().time()

    s = run(script, long=5.0)
    assert "Open Brave" not in s.done and "Open Discord" not in s.done and not s.listener.waiting
    assert s.heard()[-1][0] == "task"
