"""What went wrong on 2026-12-22 with 0.3.16: "close this game" found no
window, "every Steam app is a game" was forgotten, "minimise Brave" took 35
seconds, and requests said in one breath failed (server/games.py, chain.py)."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from test_windows_close import BRAVE, Desk, window
from test_windows_direct import session

from freefall.config import Config
from freefall.instant import InstantError
from freefall.server import answers, chain, cues, games, listening, misheard, onscreen, questions, windows_tasks as tasks
from freefall.server.questions import Confirm, Half, Question
from freefall.server.session import Session

APPS = ["Brave", "Steam", "Discord", "Blender", "Notepad", "Valheim", "ChatGPT", "Claude"]
STEAM = r"D:\SteamLibrary\steamapps\common"


@pytest.fixture(autouse=True)
def this_pc(monkeypatch):
    have = [("Northgard: Definitive Edition", "466560"), ("Dub Night Live", "5099290"), ("Valheim", "892970")]
    monkeypatch.setattr(misheard, "installed", lambda: {misheard._key(a): a for a in APPS})
    monkeypatch.setattr(misheard, "learned", lambda cfg: {})
    monkeypatch.setattr(games, "installed", lambda: {games.key(n): (n, i) for n, i in have})
    paths = {}
    monkeypatch.setattr(games, "program", lambda handle: paths.get(handle, r"C:\Program Files\X\x.exe"))
    return paths


@pytest.fixture
def cfg(tmp_path):
    return Config(data_dir=tmp_path)


class Wm(Desk):
    async def cli(self, *args):
        if args[0] == "command" and args[1] == "--id" and args[3] != "close":
            self.sent.append(args[2:])
            row = next(w for w in self.rows if w["id"] == args[2])
            row["state"] = {"type": {"set-minimized": "minimized", "set-fullscreen": "fullscreen"}.get(args[3], "tiling")}
            return {}
        if args[:3] == ("command", "focus", "--container-id"):
            for w in self.rows:
                w["hasFocus"] = w["id"] == args[3]
            return {}
        if args == ("query", "workspaces"):  # the real one tells which is on the screen
            return {"workspaces": [{"name": "1", "hasFocus": True, "isDisplayed": True, "children": self.rows}]}
        return await super().cli(*args)


def do(desk, phrase, monkeypatch, cfg, s=None):
    monkeypatch.setattr(tasks, "cli", desk.cli)
    s = s or session()
    s.cfg = cfg
    return asyncio.run(tasks.run(s, tasks.match(phrase)))


# ------------------------------------------------------------------- games


@pytest.mark.parametrize("phrase", ["Close this game.", "close the game", "Can you close my game?", "ferme le jeu", "close the Steam game"])
def test_the_game_that_is_open_closes(phrase, this_pc, cfg, monkeypatch):
    game = window("DubNightLive", "DUB NIGHT LIVE", "UnityWndClass", focus=True, handle=7)
    this_pc[7] = STEAM + r"\Dub Night Live\DubNightLive.exe"
    desk = Desk(window("brave", BRAVE), game, window("steamwebhelper", "Steam", "SDL_app"))
    assert do(desk, phrase, monkeypatch, cfg).startswith("Closed")
    assert desk.sent == [game["id"]]


def test_no_game_or_several(this_pc, cfg, monkeypatch):
    desk = Desk(window("brave", BRAVE, focus=True))
    with pytest.raises(InstantError, match="don't see a game"):
        do(desk, "close the game", monkeypatch, cfg)
    this_pc.update({1: STEAM + r"\A\a.exe", 2: r"C:\XboxGames\B\b.exe"})
    desk = Desk(window("brave", BRAVE, focus=True), window("a", "Alpha", handle=1), window("b", "Beta", handle=2))
    with pytest.raises(Question, match="Several games"):
        do(desk, "close the game", monkeypatch, cfg)
    assert desk.sent == []


def test_a_tool_from_steam_is_a_game_only_when_the_user_says_so(this_pc, cfg):
    this_pc[3] = STEAM + r"\Blender\blender.exe"
    blender = window("blender", "Blender", handle=3)
    assert not games.is_game(blender, games.taught(cfg))
    said = asyncio.run(answers.answer(SimpleNamespace(cfg=cfg), answers.match(misheard.repair("remember that every STEM app is a game").lower())))
    assert "every Steam app is a game" in said
    assert games.taught(cfg)["every_steam_app"] and games.is_game(blender, games.taught(cfg))


def test_one_more_game_is_remembered(cfg):
    assert "Roblox".lower() in games.teach(cfg, "Roblox is a game.").lower()
    assert games.is_game(window("RobloxPlayerBeta", "Roblox"), games.taught(cfg))
    assert games.teach(cfg, "I prefer dark mode") is None and games.teach(cfg, "it is a game") is None


def test_steam_files_are_read(tmp_path):
    other = tmp_path / "other"
    for folder, number, name in ((tmp_path, 10, "Hades"), (other, 20, "Palworld"), (other, 30, "Palworld Dedicated Server")):
        (folder / "steamapps").mkdir(parents=True, exist_ok=True)
        (folder / "steamapps" / f"appmanifest_{number}.acf").write_text(f'"AppState"\n{{\n "appid" "{number}"\n "name"  "{name}"\n}}')
    path = str(other).replace("\\", "\\\\")
    (tmp_path / "steamapps" / "libraryfolders.vdf").write_text(f'"libraryfolders"\n{{ "0" {{ "path" "{path}" }} "1" {{ "path" "Q:\\\\gone" }} }}')
    assert games.read(tmp_path) == {"hades": ("Hades", "10"), "palworld": ("Palworld", "20")}


def test_only_steams_own_links_open():
    for link in ("steam://run/1//-x", "https://example.com", "steam://rungameid/1 & calc", "steam://open/games\n"):
        with pytest.raises(InstantError):
            games.start(link)


@pytest.mark.parametrize(
    "phrase, kind, text",
    [
        ("launch Northgard", "game", "466560"),
        ("play the game Northgard", "game", "466560"),
        ("launch Valheim", "open", "Valheim"),
        ("open my Steam library", "steam_page", "library"),
        ("open the library", "steam_page", "library"),
        ("open the Steam store", "steam_page", "store"),
        ("open the store", None, None),
        ("minimize Brave", "arrange", "minimize"),
        ("Minimise the breath.", "arrange", "minimize"),
        ("bring back Discord", "arrange", "focus"),
        ("minimize the video", None, None),
        ("hide the sidebar", None, None),
        ("open a new Brave tab", "new_tab", ""),
        ("open a new tab in Brave", "new_tab", ""),
    ],
)
def test_said_and_understood(phrase, kind, text):
    found = tasks.match(phrase)
    if kind is None:
        assert found is None or found.kind not in {"game", "steam_page", "arrange", "new_tab"}
    else:
        assert found is not None and (found.kind, found.text) == (kind, text)


# ---------------------------------------------------------- windows by name


def test_minimize_by_name(cfg, monkeypatch):
    brave, steam = window("brave", BRAVE, focus=True), window("steamwebhelper", "Steam", "SDL_app")
    desk = Wm(brave, steam)
    assert do(desk, "minimize Brave", monkeypatch, cfg) == "Brave is minimized."
    assert desk.sent == [(brave["id"], "set-minimized")]
    assert do(desk, "bring back Brave", monkeypatch, cfg) == "Brave is in front."
    assert desk.sent[1:] == [(brave["id"], "toggle-minimized")] and brave["state"]["type"] == "tiling" and brave["hasFocus"]


def test_a_name_heard_wrong_is_asked_about(cfg, monkeypatch):
    desk = Wm(window("brave", BRAVE), window("discord", "Discord"), window("steamwebhelper", "Steam", "SDL_app"))
    with pytest.raises(Question, match="Did you mean Brave"):
        do(desk, "Minimise the breath.", monkeypatch, cfg)
    assert desk.sent == []


# --------------------------------------------------------- several requests


@pytest.fixture
def direct():
    s = SimpleNamespace(front_app=lambda: "Brave", state={}, last_scroll=None, clock=SimpleNamespace(now=lambda: 0), platform="windows")
    s.direct = lambda text, app=None: Session.direct(s, text, app)
    s._runs_alone = lambda part, last: Session._runs_alone(s, part, last)
    return s._runs_alone


@pytest.mark.parametrize(
    "said, parts, rest",
    [
        ("Go on Alt press 5, then open Brave and go on YouTube.", ["Go on Alt press 5", "open Brave and go on YouTube"], ""),
        ("open Steam and minimize Brave", ["open Steam", "minimize Brave"], ""),
        ("mute the sound and pause the video", ["mute the sound", "pause the video"], ""),
        ("ouvre Brave et va sur YouTube", ["ouvre Brave", "va sur YouTube"], ""),
        ("open Discord and click on the blue button", ["open Discord"], "click on the blue button"),
        ("search for cats and dogs", [], ""),
        ("go to YouTube and search for cats", [], ""),
        ("open Notepad and write a story about a dog", [], ""),
        ("don't open Brave and close Steam", [], ""),
        ("if Brave is open, close it and open Steam", [], ""),
        ("open the green one and the red one", [], ""),
        ("open Steam", [], ""),
    ],
)
def test_split(said, parts, rest, direct):
    found, left = chain.split(said, direct)
    if parts and rest and not left:  # "click on ..." is direct as well
        assert found == [*parts, rest]
    else:
        assert (found, left) == (parts, rest)


# ------------------------------------------------------- words between turns


def test_half_a_request_waits_for_the_rest():
    half = Half.of("Open.")
    assert half.text == "Open what?"
    assert half.answer("Dead night live.") == "Open Dead night live"
    assert half.answer("Close the window") is None and half.answer("no") is False
    assert Half.of("Open Brave") is None and Half.of("Stop") is None


def test_a_spoken_yes_to_a_confirmation():
    ask = Confirm("c1")
    assert ask.answer("Yes.") is True and ask.answer("No, the other one") is False
    for text in ("yes but only the second", "the page says yes", "maybe", "okay so what is this"):
        assert ask.answer(text) is None, text


def test_dont_say_that_asks_before_it_discards():
    q = questions.Unsaved.shown("Notepad", ["Save", "Don't Save", "Cancel"])
    assert q.answer("don't save") == "press Don't Save"
    with pytest.raises(Question, match="without saving") as again:
        asyncio.run(q.answer("Don't say that.")(None))
    assert again.value.answer("yes") == "press Don't Save" and again.value.answer("no") is False


@pytest.mark.parametrize("said, yes", [("Nah, you're doing too many tabs.", True), ("That's not what I asked.", True), ("No, the other one", False), ("I have too many friends coming over for dinner tonight and they all want something else to eat", False)])
def test_complaints(said, yes):
    assert cues.complains(said) is yes


@pytest.mark.parametrize("said, kind", [("tell me what's the capital of Japan", "chat"), ("can you tell me what's the capital of Japan?", "chat"), ("do you know what time it is", "clock"), ("tell me what's on my screen", "sees_screen")])
def test_tell_me(said, kind):
    found = tasks.match(said)
    assert (found.kind if found else None) == kind


def test_who_a_question_is_for():
    assert cues.classify("Can you tell me what's the capital of Japan?", listening.not_for_us)[0] == cues.REQUEST
    assert cues.classify("Can you tell me what your mom said?", listening.not_for_us)[0] != cues.REQUEST


def test_a_name_the_user_gives(cfg, monkeypatch):
    kept = []
    monkeypatch.setattr(misheard, "learn", lambda cfg, heard, app: kept.append((heard, app)))
    assert "opens Discord" in misheard.teach(cfg, "When I say the chat, open Discord.")
    assert kept == [("chat", "Discord")]
    assert misheard.teach(cfg, "when I say stop, stop talking") is None


def test_two_requests_are_no_title():
    assert onscreen.request("ouvre Brave et va sur YouTube") is None


# ------------------------------------------------------------- whole session


def in_session(monkeypatch, desk, text, check):
    from brain_host import as_brain_host
    from test_instant import client, send, until

    as_brain_host(monkeypatch, "windows")
    monkeypatch.setattr(tasks, "cli", desk.cli)
    monkeypatch.setattr(tasks, "aim", AsyncMock())

    async def go():
        async with client(mode="drive") as (ws, s):
            s.platform = "windows"
            await send(ws, "input.text.append", text=text)
            await check(ws, s, until)

    asyncio.run(asyncio.wait_for(go(), 30))


def test_two_requests_run_in_order_in_one_task(monkeypatch):
    desk = Wm(window("brave", BRAVE, focus=True), window("discord", "Discord"))

    async def check(ws, s, until):
        assert "Brave is minimized" in (await until(ws, "say"))["text"]
        assert "Discord is minimized" in (await until(ws, "say"))["text"]
        await until(ws, "task.updated", state="done")
        assert [sent[1] for sent in desk.sent] == ["set-minimized"] * 2 and desk.sent[0][0] == desk.rows[0]["id"]

    in_session(monkeypatch, desk, "Minimize Brave, then minimize Discord.", check)


def test_a_part_that_fails_does_not_take_the_other_one_with_it(monkeypatch):
    """"He does half the thing" (user report)."""
    desk = Wm(window("discord", "Discord", focus=True))

    async def check(ws, s, until):
        assert "don't see" in (await until(ws, "error", code="instant"))["message"]
        await asyncio.sleep(0.6)
        assert len(desk.sent) == 1 and not s.turn_busy()

    in_session(monkeypatch, desk, "Minimize Brave, then minimize Discord.", check)


@pytest.mark.parametrize("answer, minimized", [("The first one.", ["1", "3"]), ("No.", ["3"])])
def test_the_other_half_waits_behind_the_question(monkeypatch, answer, minimized):
    """"Close Epic Games and Task Manager": it asked about the first, and the
    second was forgotten (user report)."""
    rows = {"1": window("brave", "One - Brave", handle=1), "2": window("brave", "Two - Brave", handle=2), "3": window("discord", "Discord", handle=3)}
    desk = Wm(*rows.values())

    async def check(ws, s, until):
        assert "Which one" in (await until(ws, "say"))["text"]
        while s.turn_busy():
            await asyncio.sleep(0.02)
        assert desk.sent == [] and s.question.then
        await s.start(answer, user=True)
        for _ in range(60):
            await asyncio.sleep(0.05)
            if len(desk.sent) == len(minimized) and not s.turn_busy():
                break
        assert [n for n, w in rows.items() if w.get("state", {}).get("type") == "minimized"] == minimized
        assert s.then == []

    in_session(monkeypatch, desk, "Minimize Brave and minimize Discord.", check)


def test_what_needs_the_first_part_stops_with_it(monkeypatch):
    desk = Wm(window("discord", "Discord", focus=True))

    async def check(ws, s, until):
        assert "don't see" in (await until(ws, "error", code="instant"))["message"]
        await asyncio.sleep(0.6)
        assert desk.sent == [] and not s.turn_busy()

    in_session(monkeypatch, desk, "Maximize Brave, then press enter.", check)


def test_a_lone_open_asks_what_and_takes_the_answer(monkeypatch):
    desk = Wm(window("brave", BRAVE, focus=True))

    async def check(ws, s, until):
        assert (await until(ws, "say"))["text"] == "Minimize what?"
        await until(ws, "task.updated", state="done")
        await s.start("Brave.", user=True)
        assert "Brave is minimized" in (await until(ws, "say"))["text"]

    in_session(monkeypatch, desk, "Minimize", check)


@pytest.mark.parametrize("said, sent", [("Yes.", True), ("No.", False), ("I told her yes already", None)])
def test_a_confirmation_is_answered_by_voice(said, sent, monkeypatch):
    monkeypatch.setattr(listening.Listener, "running", True)

    async def go():
        events = []

        async def emit(kind, **data):
            events.append((kind, data))

        s = SimpleNamespace(cfg=Config(provider="ollama:qwen3.5:9b", stt="fake:search"), emit=emit, platform="windows", confirming=Confirm("c7"), asking=None, turn_busy=lambda: True, stop=AsyncMock(), brain=None, planning=None)
        with __import__("contextlib").suppress(AttributeError):  # what follows needs a whole session
            await listening.Listener(s).addressed(said)
        return [d for k, d in events if k == "confirm.heard"]

    heard = asyncio.run(go())
    assert heard == ([] if sent is None else [dict(confirm_id="c7", approved=sent)])
