"""The session of 22 December: what was said, and what should have happened."""

import asyncio
from types import SimpleNamespace as N

import pytest

from freefall.commands import Command, parse_line
from freefall.server import asked, cues, front, here, listening, misheard, plainly, rewrite
from freefall.server.front import FrontTable


def el(role, title, x=100, y=100, w=200, h=40, **more):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, **more)


CHAT = [
    el("row", "Quiet Corner1 membre", 172, 473, 358, 56),
    el("link", "Quiet Corner (message de groupe), 1 membre", 172, 474, 353, 54),
    el("row", "Sarah", 172, 530, 358, 56),
    el("link", "Sarah (message privé)", 172, 531, 353, 54),
    el("button", "Appel vocal", 1500, 60),
    el("field", "Envoyer un message à Quiet Corner", 600, 1000, 1000, 44, value="\ufeff\n"),
    el("combobox", "Rechercher", 1700, 60),
]


def table(rows, request=""):
    rows = {n: dict(e) for n, e in enumerate(rows, 1)}
    first = front.choose(rows, request)
    order = first + [n for n in rows if n not in first]
    t = FrontTable("t", 1, 1920, 1080, {i: rows[n] for i, n in enumerate(order, 1)})
    t.shown = list(range(1, len(first) + 1))
    return t


@pytest.mark.parametrize(
    "said",
    [
        "press the conversation called quiet corner.",
        "I want you to go in quiet corner.",
        "go into the quiet corner chat",
        "open my conversation with quiet corner",
        "enter quiet corner",
        "ouvre la conversation quiet corner",
        "va dans quiet corner",
    ],
)
def test_a_conversation_named_on_screen_is_pressed_once(said):
    (step,) = here.resolve_all(said, table(CHAT, said))
    assert step.element["title"].startswith("Quiet Corner (") and step.done.startswith("Opened")
    assert here.is_the_request(said, step.element)


def test_a_button_with_a_number_in_its_name():
    rows = [el("button", f"React to message {n}", 900, 60 * n, 30, 30) for n in range(5)]
    (step,) = here.resolve_all("react to message number 3", table(rows))
    assert step.element["title"] == "React to message 3"


def test_a_list_names_each_conversation_once():
    t = table(CHAT)
    names = [t.elements[n]["title"] for n in t.shown]
    assert names.count("Quiet Corner1 membre") == 0 and "Sarah (message privé)" in names


def test_the_best_fit_starts_with_the_name():
    rows = [el("button", "Options for Sarah", 10), el("link", "Sarah Connor", 300), el("link", "Message to Sarah", 600)]
    (step,) = here.resolve_all("open Sarah", table(rows))
    assert step.element["title"] == "Sarah Connor"
    assert here.resolve_all("open Sarah", table([el("link", "Sarah Ann", 10), el("link", "Sarah Bell", 600)])) == []


@pytest.mark.parametrize(
    "said, one",
    [
        ("press the conversation called quiet corner", True),
        ("go in quiet corner", True),
        ("double click the file", False),
        ("press plus three times", False),
        ("open the menu and press save", False),
        ("open it and tell me what it says", False),
    ],
)
def test_one_press_is_the_whole_request(said, one):
    assert asked.one_press(said) is one


def test_a_story_that_was_written_ends_the_request():
    assert asked.composed("Write a story in this conversation.", "Once upon a time there was a knight")
    assert not asked.composed("write a story and send it", "Once upon a time there was a knight")
    assert not asked.composed("write a story", "Once")


@pytest.mark.parametrize(
    "said, where",
    [
        ("Write a story in this conversation.", ""),
        ("Write in quiet corner a little story.", "quiet corner"),
        ("write a poem about cats in notepad", "notepad"),
        ("write me a short email to my boss about being late", ""),
        ("écris une histoire dans cette conversation", ""),
        ("write a story and send it", None),
        ("write hello world in notepad", None),
        ("write my name in the name field", None),
        ("write a message to Sarah in Discord saying I'm late", None),
    ],
)
def test_what_is_written_and_where(said, where):
    found = rewrite.composes(said)
    assert (found and found[1]) == where


@pytest.mark.parametrize(
    "said, yes",
    [
        ("delete all the English words.", True), ("remove the French part", True), ("keep only the French", True), ("efface les mots anglais", True), ("translate this in French.", True),
        ("delete my account", False), ("delete all the emails", False), ("translate this page to French", False), ("keep it", False),
    ],
)  # fmt: skip
def test_a_change_to_what_is_written(said, yes):
    assert rewrite.wanted(said) is yes


def session(focus=None):
    return N(state={"ax_focus": focus} if focus else {})


def test_the_message_box_is_the_text_meant():
    t = table(CHAT)
    assert rewrite.box(session(), t, True) is None  # nothing is written in it
    assert rewrite.box(session(), t, False)["title"].startswith("Envoyer un message")
    full = table([{**e, "value": "Once upon a time"} if e["role"] == "field" else e for e in CHAT])
    assert rewrite.box(session(), full, True)["value"] == "Once upon a time"
    two = table([el("field", "Name", value="Bob"), el("field", "City", y=300, value="Paris")])
    assert rewrite.box(session(), two, True) is None
    assert rewrite.box(session({"role": "field", "title": "City"}), two, True)["value"] == "Paris"
    assert rewrite.box(session(), table([el("field", "Password", value="hunter2")]), True) is None


def written(before, text, **how):
    """The lines that go to the client for a text in a chat."""
    t = table([{**e, "value": before} if e["role"] == "field" else e for e in CHAT])
    box, sent = rewrite.box(session(), t, False), []

    async def raw(lines):
        sent.extend(lines)

    async def now(e, frame):
        return {**box, "value": text if not how else f"{before} {text}"}

    b = N(raw=raw, timings=[], cfg=N(dry_run=False))
    s = N(ring=N(newest=lambda: None))
    async def spot(e, frame):
        return e["x"] + e["w"] // 2, e["y"] + e["h"] // 2

    told = asyncio.run(rewrite._write(s, b, N(now=now, spot=spot), t, box, None, text, **how))
    return sent, told, b


def test_a_translation_takes_the_place_of_the_text():
    sent, told, b = written("Once upon a time", "Il était une fois")
    assert sent == ["click 1100 1022 left", "press control+a", 'type "Il était une fois"']
    assert told.startswith("Done") and b.own_text == {"Il était une fois"}


def test_a_story_goes_after_what_is_there_and_nothing_is_sent():
    sent, _, _ = written("Hello", "Once upon a time", after="Hello")
    assert sent[1:] == ["press control+end", 'type " Once upon a time"']
    assert not any("return" in line or "\\n" in line for line in sent)


def test_a_long_text_is_typed_in_parts():
    text = "word " * 500
    parts = rewrite.pieces(text)
    assert "".join(parts) == text and all(len(p) <= 900 for p in parts) and all(p.endswith(" ") for p in parts[:-1])


# ------------------------------------------------------- what a question says


@pytest.mark.parametrize(
    "line, reason, target, says, kind",
    [
        ('type "\\n"', "multiline text presses Return", None, "Press Enter in Discord?", "send"),
        ("click 723 871 left", "risk 0.8 >= 0.5", None, "Click the spot I am pointing at in Discord?", "click"),
        ("click 723 871 left", "target is", el("button", "Delete message"), "Click “Delete message” in Discord?", "delete"),
        ("press delete", "deletes: delete", None, "Delete what is selected in Discord?", "delete"),
        ("press alt+f4", "closes: alt+f4", None, "Close this window or tab in Discord?", "close"),
        ("press control+return", "sends: control+return", None, "Press Ctrl+Enter in Discord?", "send"),
        ('type "to save the princess"', "risk 0.7 >= 0.5", el("field", "Message Sarah"), "Type this in “Message Sarah”? “to save the princess”", "type"),
    ],
)
def test_a_question_anybody_understands(line, reason, target, says, kind):
    cmd = parse_line(line, width=1920, height=1080)
    assert isinstance(cmd, Command)
    what, why, got = plainly.question(cmd, reason, "Discord", target)
    assert (what, got) == (says, kind)
    assert why.endswith((".", "”")) and not any(c in what + why for c in ("\\n", "723", ">="))


# ------------------------------------------------------------ being spoken to


def test_im_talking_to_you_counts_as_its_name():
    assert cues.called("I'm talking to you. I want you to go in quiet corner.") == (True, "I want you to go in quiet corner.")
    assert cues.called("I’m talking to you.") == (True, "")
    assert cues.for_you("I'm talking to you about the car") is None
    assert not cues.called("I was talking to your brother")[0]


def test_write_heard_as_right():
    assert listening.request_text("Freefall, right") == "Write"
    assert misheard.repair("right a little story in this conversation") == "write a little story in this conversation"
    assert misheard.repair("Right, a little break now") == "Right, a little break now"


def test_go_on_an_app_heard_wrong(monkeypatch):
    monkeypatch.setattr(misheard, "installed", lambda: {"steam": "Steam", "discord": "Discord"})
    assert misheard.repair("Go and Steam.") == "Go on Steam"
    assert misheard.repair("Go and discard.") == "Go on Discord"
    for said in ("go and get lunch", "go and dance", "go in quiet corner"):
        assert misheard.repair(said) == said


def decide(text, sight, judge=0.0):
    class Inner:
        async def decide(self, questions, **_):
            return [N(probability=judge)]

    async def in_sight(_):
        return sight

    d = listening.AddressedDecider(Inner(), chat=True, in_sight=in_sight)
    q = N(name="addressed_to_agent", kind="predicate")
    return asyncio.run(d.decide([q], text=text))[0].probability


def test_what_is_on_screen_settles_who_is_spoken_to():
    assert decide("I want you to go in quiet corner.", True) == 1.0
    assert decide("I want you to go in quiet corner.", False) == 0.0
    assert decide("that was a good day", True) == 0.0  # no request at all
    assert decide("close the door", True) == 0.0


def test_a_question_really_reaches_the_app(monkeypatch):
    """Its `kind` had the name of a parameter: no question was ever sent, and
    the task stopped without a word."""
    from test_gate_bypasses import FIELD, replay
    from freefall.server import session

    sent = []
    emit = session.Session.emit

    async def seen(self, kind, /, **data):
        sent.append((kind, data))
        return await emit(self, kind, **data)

    monkeypatch.setattr(session.Session, "emit", seen)
    asyncio.run(replay(monkeypatch, [FIELD], 'press ctrl+enter\ndone "sent"\n', platform="windows"))
    (data,) = [d for k, d in sent if k == "confirm.request"]
    assert data["summary"].startswith("Press Ctrl+Enter") and data["kind"] == "send" and data["why"]


@pytest.mark.parametrize(
    "said, who, app, words, send",
    [
        ("write a message to Sarah saying happy birthday", "Sarah", "", "Happy birthday", False),
        ("send a message to Sarah on Discord saying I'm late", "Sarah", "discord", "I'm late", True),
        ("write a message to mom saying that I love her and send it", "mom", "", "I love her", True),
        ("text mom saying I'll be there in 10 minutes", "mom", "", "I'll be there in 10 minutes.", True),
        ("write to Jules: see you tomorrow!", "Jules", "", "See you tomorrow!", False),
        ("write a message to Sarah asking if she is free tonight", "Sarah", "", None, False),
        ("écris un message à Sarah pour dire que j'arrive", "Sarah", "", "J'arrive", False),
    ],
)
def test_a_message_and_whom_it_is_for(said, who, app, words, send):
    found = rewrite.message_to(said)
    assert found is not None and (found[0], found[1], found[4]) == (who, app, send)
    assert rewrite.its_words(found[2], found[3]) == words


@pytest.mark.parametrize("said", ["write a story about Sarah", "write a message here saying hello", "write to the file and save", "type hello", "write a message", "make a list of fruits"])
def test_no_message_to_anybody(said):
    assert rewrite.message_to(said) is None


def test_whose_box_it_is():
    assert rewrite.for_whom(table(CHAT), "quiet corner") is True
    assert rewrite.for_whom(table(CHAT), "Sarah") is False
    assert rewrite.for_whom(table([el("field", "Type a message", 600, 1000)]), "Sarah") is None


def test_a_list_is_written_where_the_user_is():
    assert rewrite.composes("make a list of five fruits") == ("a list of five fruits", "")
    assert rewrite.composes("make it a list") is None and rewrite.composes("make a folder") is None


def test_written_is_not_sent():
    for said in ("go to the family chat and write good night", "type hello in the chat", "écris bonjour dans le salon"):
        assert asked.uninvited_enter(said)
    for said in ("write good night and send it", "type hello and press enter", "reply that I am late", "search for a lamp", "type three lines"):
        assert not asked.uninvited_enter(said)


def test_a_filled_field_is_replaced_and_not_added_to():
    rows = [el("field", "Email", 300, 300, 200, 30, value="ada@example.com"), el("field", "Search products", 300, 60)]
    (step,) = here.resolve_all("write my email as bob@example.com", table(rows))
    assert step.line.startswith("set #") and step.holds == "bob@example.com"


def test_a_long_text_is_written_over_whole():
    """`set #N` is for one short line: any change to a longer Notepad text
    ended in an internal error."""
    page = el("field", "Text editor", 100, 100, 900, 700, value="a " * 150)
    t = table([page])
    t.plain = True
    sent = []

    class Brain:
        cfg, timings = N(dry_run=True), []

        async def raw(self, lines):
            sent.extend(lines)

    async def spot(e, frame):
        return e["x"] + e["w"] // 2, e["y"] + e["h"] // 2

    asyncio.run(rewrite._write(None, Brain(), N(spot=spot), t, t.elements[1], None, "one\ntwo"))
    assert sent == ["click 550 450 left", "press control+a", 'type "one"', "press return", 'type "two"']


@pytest.mark.parametrize(
    "role, name, said, asks",
    [
        ("checkbox", "Send me the newsletter", "check the newsletter box", False),
        ("checkbox", "Send me the newsletter", "", True),
        ("button", "Send", "press send", True),
        ("button", "Delete account", "press delete account", True),
    ],
)
def test_ticking_a_named_box_is_not_asked_about(role, name, said, asks):
    from freefall.safety.gate import Verdict
    from freefall.server.dispatch import SessionBrain

    box = el(role, name)
    me = N(executor=N(s=N(mode="drive", platform="windows")), gate=N(held_keys=lambda: set()), user_said=said, own_text=set(), _typing_in=None)
    cmd = parse_line("click 200 120 left", width=1920, height=1080)
    cmd.element = box
    out = asyncio.run(SessionBrain._with_focus(me, cmd, Verdict("confirm", "risk 1.00 >= 0.6", 1.0), None, None))
    assert (out.action == "confirm") is asks
