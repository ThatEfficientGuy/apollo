"""Discord by voice (server/discord.py): what is understood, and what it does
in a made-up window that writes its names as the real one does (French, looked
at on 2026-12-23) and in English. No model, no real window, nothing sent."""

import asyncio
import functools
import re

import pytest
from real_lines import real

from freefall.instant import InstantError, Intent
from freefall.server import discord, misheard, onscreen
from freefall.server.questions import Question


def waits(test):
    @functools.wraps(test)
    def run(*a, **k):
        return asyncio.run(asyncio.wait_for(test(*a, **k), 20))

    return run


@pytest.fixture(autouse=True)
def apps(monkeypatch):
    monkeypatch.setattr(misheard, "installed", lambda: {misheard._key(a): a for a in ("Notepad", "Brave", "Discord", "Steam")})
    monkeypatch.setattr(misheard, "learned", lambda cfg: {})


@pytest.mark.parametrize(
    "said, how",
    [
        ("mute me", ("mic", "off")), ("Mute my mic.", ("mic", "off")), ("turn my mic off", ("mic", "off")), ("coupe mon micro", ("mic", "off")), ("unmute me please", ("mic", "on")),
        ("turn my mic back on", ("mic", "on")), ("réactive mon micro", ("mic", "on")), ("deafen me", ("deaf", "on")), ("defend me", ("deaf", "on")), ("undeafen", ("deaf", "off")),
        ("am I muted?", ("state",)), ("can they hear me", ("state",)), ("what did I miss", ("news",)), ("do I have new messages", ("news",)), ("j'ai des nouveaux messages ?", ("news",)),
        ("next unread", ("next unread",)), ("go to the next unread channel", ("next unread",)), ("search for invoice in this conversation", ("search", "invoice")),
        ("cherche facture dans cette conversation", ("search", "facture")), ("show me the pinned messages", ("pins",)), ("montre les messages épinglés", ("pins",)), ("show the members", ("members", "show")),
        ("hide the member list", ("members", "hide")), ("open the inbox", ("inbox",)), ("open the settings", ("settings", "")), ("open the voice settings", ("settings", "voice and video")),
        ("ouvre les paramètres de notifications", ("settings", "notifications")), ("edit my last message", ("edit last",)), ("attach the last screenshot", ("attach", "the last screenshot")),
        ("send the last screenshot here", ("attach", "the last screenshot")), ("add the file invoice march to this message", ("attach", "invoice march")), ("ajoute la dernière capture d'écran", ("attach", "la dernière capture d'écran")),
        ("upload a file", ("upload",)), ("hang up", ("hang up",)), ("raccroche", ("hang up",)), ("answer the call", ("answer",)), ("reply to the last message", ("reply", "")), ("reply to Sarah's message", ("reply", "Sarah")),
        ("réponds au message de Bob", ("reply", "Bob")), ("go to the general channel", ("go", "general", "sure")), ("open Quiet Corner", ("go", "Quiet Corner", "")), ("join the gaming voice channel", ("go", "gaming", "voice")),
        ("find a gif of a dancing cat", ("gif", "dancing cat")), ("go to the last message", ("newest",)), ("start a voice call", ("call", "voice")), ("mark this server as read", ("read all",)), ("remove the attachment", ("detach",)), ("take the picture out of the message", ("detach",)), ("retire la pièce jointe", ("detach",)),
    ],
)  # fmt: skip
def test_what_is_meant_in_discord(said, how):
    assert discord.understood(said, True) == how


@pytest.mark.parametrize("said, how", [("mute me on Discord", ("mic", "off")), ("coupe mon micro sur Discord", ("mic", "off")), ("what's new on Discord", ("news",)), ("open Quiet Corner on Discord", ("go", "Quiet Corner", "sure")), ("open Discord settings", ("settings", "")), ("unmute my mic in discord", ("mic", "on")), ("search Discord for the invoice", ("search", "the invoice"))])
def test_named_from_another_program(said, how):
    assert discord.understood(said, False) == how


@pytest.mark.parametrize(
    "said",
    ["mute", "mute the sound", "open Discord", "close Discord", "minimize Discord", "open Notepad", "open YouTube", "open a new tab", "go to workspace 3", "open my downloads", "send it", "send hello to Sarah", "tell Sarah I will be late", "scroll down",
     "go back", "open it", "turn Discord down a bit", "mute Discord", "make it shorter", "take a screenshot", "type hello", "put Discord on the left", "when I open Discord, mute me", "read the last message", "undo"],
)  # fmt: skip
def test_the_rest_goes_the_usual_way(said):
    assert discord.understood(said, True) is None


@pytest.mark.parametrize("said", ["mute me", "what did I miss", "open the settings", "open Quiet Corner", "hang up", "reply to the last message", "attach the last screenshot"])
def test_elsewhere_discord_must_be_named(said):
    assert discord.understood(said, False) is None


# ------------------------------------------------------------- a made-up window


def el(role, title, x, y, w=40, h=40, **more):
    return {"role": role, "title": title, "x": x, "y": y, "w": w, "h": h, **more}


FRENCH = dict(mute="Rendre muet", deaf="Mettre en sourdine", box="Envoyer un message dans Quiet Corner", reply="Répondre", call="Démarrer un appel vocal", hang="Se déconnecter")
ENGLISH = dict(mute="Mute", deaf="Deafen", box="Message #general", reply="Reply", call="Start Voice Call", hang="Disconnect")
LISTS = [
    ("text", "Bob , 2 messages non lus", 115, 231, 318, 27), ("text", "3 mentions, Card Players, Appel vocal actif", 115, 482, 420, 27), ("text", "Messages non lus, V.A Proxy", 115, 662, 238, 27),
    ("link", "non lu, Bob (message privé), En ligne", 172, 474, 353, 54), ("link", "Quiet Corner (message de groupe), 1 membre", 172, 639, 353, 54), ("link", "gaming (salon vocal), 0 membres", 172, 700, 353, 40),
    ("link", "recipes (text channel)", 172, 760, 353, 40),
]  # fmt: skip


class Window:
    capabilities = {"ax.query"}

    def __init__(self, words=FRENCH, stuck=False, title="Quiet Corner - Discord"):
        self.words, self.stuck, self.title, self.on, self.lines, self.pressed, self.timings = words, stuck, title, {"mute": False, "deaf": False}, [], [], []
        self.call, self.ends = False, True

    def front_app(self):
        return "Discord"

    def rows(self):
        w = self.words
        out = [el("window", self.title, 70, 50, 1840, 1020), el("button", w["mute"], 331, 1003, value="on" if self.on["mute"] else "off"), el("button", w["deaf"], 402, 1003, value="on" if self.on["deaf"] else "off")]
        out += [el(*row[:4], *row[4:]) for row in LISTS] + [el("field", w["box"], 629, 988, 1014, 70, value=""), el("button", w["call"], 1339, 101)]
        for who, y in (("Bob", 300), ("Sarah", 500), ("Bob", 700)):
            out += [el("button", who, 629, y, 67, 27), el("button", w["reply"], 1763, y - 19, 35, 36)]
        return out + ([el("button", w["hang"], 480, 940)] if self.call else [])

    async def look(self, session=None):
        return self.rows()

    async def raw(self, lines):
        real(lines)
        for line in lines:
            self.lines.append(line)
            for key, what in (("control+shift+m", "mute"), ("control+shift+d", "deaf")):
                if line == f"press {key}" and not self.stuck:
                    self.on[what] = not self.on[what]
            if m := re.fullmatch(r"click (\d+) (\d+)", line):
                x, y = int(m[1]), int(m[2])
                self.pressed += [(e["title"], e["y"]) for e in self.rows() if e["role"] in ("button", "link", "text") and e["x"] <= x < e["x"] + e["w"] and e["y"] <= y < e["y"] + e["h"]]
                if self.pressed and self.pressed[-1][0] == self.words["hang"] and self.ends:
                    self.call = False


@pytest.fixture
def window(monkeypatch):
    def make(*a, **k):
        w = Window(*a, **k)
        monkeypatch.setattr(onscreen, "look", w.look)

        async def click(session, b, item):
            await b.raw([f"click {item.x} {item.y}"])

        monkeypatch.setattr(onscreen, "click", click)
        return w

    return make


async def do(w, text):
    return await discord.run(w, w, Intent("discord", text=text, keys=discord.understood(text, True)))


@waits
async def test_the_microphone_and_its_real_state(window):
    for words in (FRENCH, ENGLISH):
        w = window(words)
        assert "is on" in await do(w, "am I muted")
        assert "are muted" in await do(w, "mute me") and w.on["mute"]
        assert "already" in await do(w, "mute me") and w.on["mute"]  # a second time must not open the microphone
        assert await do(w, "am I muted") == "You are muted on Discord."
        assert "hear you again" in await do(w, "unmute me") and not w.on["mute"]
        assert "deafened" in await do(w, "deafen me") and w.on["deaf"] and "deafened" in await do(w, "can they hear me")


@waits
async def test_a_mute_that_did_not_work_is_never_called_done(window):
    with pytest.raises(InstantError, match="did not change"):
        await do(window(stuck=True), "mute me")


@waits
async def test_what_is_new(window):
    said = await do(window(), "what did I miss")
    assert said.startswith("Unread: Bob") and "Card Players (3)" in said and "V.A Proxy" in said and "En ligne" not in said and "Saving" not in said
    w = window()
    assert await do(w, "next unread") == "Bob." and any(n.startswith("non lu, Bob") for n, _ in w.pressed)


@waits
async def test_go_to_a_place(window):
    w = window()
    assert "open already" in await do(w, "open Quiet Corner") and not w.lines
    assert await do(w, "go to the recipes channel") == "recipes." and w.pressed == [("recipes (text channel)", 760)]
    w = window()
    assert await do(w, "go to the V.A Proxy server") == "V.A Proxy." and w.lines[0].startswith("click 119 ")  # on its picture, not beside it
    w = window()
    assert await do(w, "open my taxes") is None and not w.lines  # not of Discord: the request goes on
    with pytest.raises(Question, match="the others will hear you"):
        await do(w, "go to gaming")
    assert not w.lines
    assert "You are in gaming" in await do(w, "join the gaming voice channel") and w.pressed


@waits
async def test_reply_to_the_message_that_is_meant(window):
    for words in (FRENCH, ENGLISH):
        w = window(words)
        assert "Sarah" in await do(w, "reply to Sarah's message") and w.pressed == [(words["reply"], 481)]
        w = window(words)
        await do(w, "reply to the last message")
        assert w.pressed == [(words["reply"], 681)]
        w = window(words)
        await do(w, "reply to the message from Bob")
        assert w.pressed == [(words["reply"], 681)]  # his last one
        with pytest.raises(InstantError, match="no message from Peter"):
            await do(w, "reply to Peter's message")


@waits
async def test_a_call_rings_only_after_a_yes(window):
    w = window()
    with pytest.raises(Question) as q:
        await do(w, "start a voice call")
    assert not w.pressed and "Quiet Corner" in q.value.text
    again = q.value.answer("yes")
    assert discord.understood(again, True) == ("call", "voice", "sure")
    await do(w, again)
    assert w.pressed == [("Démarrer un appel vocal", 101)]


@waits
async def test_hang_up_only_in_a_call(window):
    w = window()
    with pytest.raises(InstantError, match="no call"):
        await do(w, "hang up")
    w.call, w.ends = True, True
    assert await do(w, "hang up") == "You left the call." and w.pressed == [("Se déconnecter", 940)]
    w.call, w.ends = True, False
    with pytest.raises(InstantError, match="did not change"):  # still in the call: never "you left"
        await do(w, "hang up")


@waits
async def test_from_another_program_and_back(window, monkeypatch):
    """"Mute me on Discord" while working elsewhere: Discord is there for a
    moment, and the program before is in front again."""
    from freefall.server import windows_tasks

    w, order, front = window(), [], ["Brave"]
    w.front_app = lambda: front[0]
    rows = [dict(id="1", processName="Discord", state={"type": "minimized"}), dict(id="2", processName="brave", hasFocus=True, state={"type": "tiling"})]

    async def windows():
        return rows

    async def bring_up(row):
        order.append(row["processName"])
        front[0] = "Discord" if row["id"] == "1" else "Brave"

    async def cli(*a):
        order.append(a[-1])

    monkeypatch.setattr(windows_tasks, "windows", windows)
    monkeypatch.setattr(windows_tasks, "bring_up", bring_up)
    monkeypatch.setattr(windows_tasks, "cli", cli)
    monkeypatch.setattr(windows_tasks, "check", lambda s: None)
    assert "are muted" in await discord.run(w, w, Intent("discord", keys=("mic", "off")))
    assert order == ["Discord", "set-minimized", "brave"] and w.on["mute"]
    rows.pop(0)
    with pytest.raises(InstantError, match="not open"):
        await discord.run(w, w, Intent("discord", keys=("mic", "on")))


@waits
async def test_only_a_file_that_waits_is_taken_out(window, monkeypatch):
    """A picture that was sent has the same trash: pressing that one is for good."""
    w = window()
    rows, more = w.rows, [el("button", "Supprimer la pièce jointe", 1272, 450)]
    w.rows = lambda: rows() + more
    with pytest.raises(InstantError, match="no file waiting"):
        await do(w, "remove the attachment")
    assert not w.pressed
    waiting = [el("button", "Pièce jointe en spoiler", 734, 704), el("button", "Supprimer la pièce jointe", 814, 704)]
    w.rows = lambda: rows() + more + ([] if ("Supprimer la pièce jointe", 704) in w.pressed and works else waiting)
    works = True
    assert "out of the message" in await do(w, "remove the attachment") and w.pressed == [("Supprimer la pièce jointe", 704)]
    works, w.pressed = False, []
    with pytest.raises(InstantError, match="still in your message"):
        await do(w, "remove the attachment")


class Searching(Window):
    """Ctrl+F puts the keyboard in the search field, unless `lost`: then the
    words land in the message box, where Return would send them."""

    def __init__(self, lost=False):
        super().__init__()
        self.lost, self.box, self.field, self.gate = lost, "", "", type("Gate", (), {"whole": set(), "ours": ""})()

    def rows(self):
        return [e | ({"value": self.box or e["title"] + "\ufeff"} if e["role"] == "field" else {}) for e in super().rows()] + [el("combobox", "Rechercher Quiet Corner", 1595, 107, 273, 28, value=self.field or "Rechercher Quiet Corner \ufeff")]

    async def raw(self, lines):
        await super().raw(lines)
        for line in lines:
            if line.startswith("type "):
                if self.lost:
                    self.box = line[6:-1]
                else:
                    self.field = line[6:-1]


@waits
async def test_return_is_pressed_only_in_the_search_field(window, monkeypatch):
    for lost in (False, True):
        w = Searching(lost)
        monkeypatch.setattr(onscreen, "look", w.look)
        if lost:
            with pytest.raises(InstantError, match="did not press Enter"):
                await do(w, "search for bread in this conversation")
        else:
            assert "bread" in await do(w, "search for bread in this conversation")
        assert ("press enter" in w.lines) is not lost


@waits
async def test_an_empty_box_is_seen_as_empty(window, monkeypatch):
    w = Searching()
    monkeypatch.setattr(onscreen, "look", w.look)

    async def click(session, b, item):
        await b.raw([f"click {item.x} {item.y}"])

    monkeypatch.setattr(onscreen, "click", click)
    assert "last message is open" in await do(w, "edit my last message") and "press up" in w.lines
    w.box, w.lines = "half a message", []
    with pytest.raises(InstantError, match="There is a text"):
        await do(w, "edit my last message")
    assert not w.lines


@pytest.mark.parametrize(
    "said, how",
    [
        ("who is online", ("members", "show")), ("qui est en ligne", ("members", "show")), ("go to the next channel", ("channel", "down")), ("previous channel", ("channel", "up")),
        ("search for the word invoice", ("search", "invoice")), ("start a call with Quiet Corner", ("call with", "Quiet Corner", "voice")), ("start a video call with Quiet Corner", ("call with", "Quiet Corner", "video")),
        ("delete my last message", ("no delete",)), ("supprime mon dernier message", ("no delete",)), ("change my status to away", ("no status",)), ("set me to do not disturb", ("no status",)),
    ],
)  # fmt: skip
def test_ordinary_words_of_a_day_with_discord(said, how):
    assert discord.understood(said, True) == how
    assert discord.understood(said, False) is None


@waits
async def test_a_call_with_somebody_asks_first_too(window):
    w = window()
    with pytest.raises(Question) as q:
        await do(w, "start a call with Quiet Corner")
    assert not w.pressed and "Quiet Corner" in q.value.text


@waits
async def test_a_message_that_is_sent_stays(window):
    w = window()
    with pytest.raises(InstantError, match="cannot be brought back"):
        await do(w, "delete my last message")
    assert not w.pressed


def test_the_message_in_the_box_is_no_sent_one():
    """"Ok, delete the message" (the user's test of 0.4.4): the text that waits."""
    assert discord.understood("Ok, delete the message.", True) is None
    assert discord.understood("delete that message I sent", True) == ("no delete",)
