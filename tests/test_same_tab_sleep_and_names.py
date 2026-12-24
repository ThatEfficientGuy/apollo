"""What the user's test of 0.3.14 got wrong: going to sleep, apps whose name
was heard wrong, songs and tabs that were on the screen, one more YouTube tab
for each link, and questions forgotten between two presses of the talk key.

Fake planner, recognizer and client only."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from brain_host import as_brain_host
from test_instant import ack, client, frame, send, until
from test_listening import heard, speak  # noqa: F401
from test_only_your_words import Planner
from ws_test_server import APP_OWNER_TOKEN, owner_fields, socket_dir, ws_connection

from freefall.audio import local_speech
from freefall.config import Config
from freefall import learning
from freefall.server import Hub, misheard, onscreen, windows_tasks

APPS = ["Jester Agent", "Blender", "Notepad", "Steam", "Outer Wilds", "Palworld Admin", "Palworld Save Pal"]
SONG = "Employee of the Year | Astra Music Video - YouTube"


@pytest.fixture(autouse=True)
def apps(monkeypatch, tmp_path):
    monkeypatch.setattr(misheard, "installed", lambda: {misheard._key(a): a for a in APPS})
    monkeypatch.setattr(misheard, "learned", lambda cfg: {})
    monkeypatch.setattr(windows_tasks, "check", lambda s: None)


# ------------------------------------------------------------------ names
@pytest.mark.parametrize("said", ["Gester Agents", "Gesture Agents", "Chester Eynt", "Just a agent"])
def test_a_name_that_sounds_like_an_app_is_asked_about(said):
    q = misheard.did_you_mean(said)
    assert q.text == f"I don't have “{said}”. Did you mean Jester Agent? Say yes or no."
    assert q.answer("yes") == "Open Jester Agent" and q.answer("no") is False


def test_several_apps_are_numbered_and_no_match_asks_nothing():
    q = misheard.did_you_mean("Palworld")
    assert "1. Palworld" in q.text and q.answer("2").startswith("Open Palworld")
    for other in ("WhatsApp", "the door", "homework", "ab"):
        assert misheard.did_you_mean(other) is None


@pytest.mark.parametrize(
    "said, meant",
    [
        ('Open the app called "Jester Agent".', "Open Jester Agent."),
        ("Open the app called GesterAgent.", "Open Jester Agent"),
        ("Open the employee of the month um uh I wanted to say open the employee of the year uh song",
         "Open the employee of the year song"),
        ("Open Blender, I mean Steam", "Open Steam"),
        ("open notepad no wait open blender", "Open blender"),
        # Left alone: words to write, and requests that only look like it.
        ("Write I mean it in Notepad", "Write I mean it in Notepad"),
        ("type um hello", "type um hello"),
        ("I meant go to xQc", "I meant go to xQc"),
        ("Open the album", "Open the album"),
        ("Open Steam", "Open Steam"),
    ],
)  # fmt: skip
def test_the_request_that_was_meant(said, meant):
    assert misheard.repair(said) == meant


def test_a_yes_is_remembered(tmp_path, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(misheard, "installed", lambda: {misheard._key(a): a for a in APPS})
    cfg = SimpleNamespace(data_dir=str(tmp_path))
    assert misheard.learned(cfg) == {}
    misheard.learn(cfg, "Gesture Asian", "Jester Agent")
    assert misheard.repair("open Gesture Asian", misheard.learned(cfg)) == "Open Jester Agent"
    (tmp_path / "app-names.json").write_text("[broken", "utf-8")
    assert misheard.learned(cfg) == {}


def test_only_apps_and_launchers_count_as_shortcuts(tmp_path):
    from pathlib import Path

    for name, text in {
        "Jester Agent.lnk": "", "Report.docx": "", "Uninstall Foo.lnk": "", "Désinstaller Foo.lnk": "",
        "Blender.url": "[InternetShortcut]\nURL=steam://rungameid/365670\n", "News.url": "URL=https://example.com\n",
    }.items():  # fmt: skip
        (tmp_path / name).write_text(text, "utf-8")
    assert {n for _, n in misheard._shortcuts(Path(tmp_path).iterdir())} == {"Jester Agent", "Blender"}


# --------------------------------------------------------- the other alphabet
def test_english_written_in_cyrillic_is_heard_again_in_latin(monkeypatch):
    np = pytest.importorskip("numpy")
    vocab = {0: "▁O", 1: "pen", 2: "▁Оп", 3: "ен", 4: "<blk>"}

    class Asr:
        _vocab = vocab

        def _decode(self, step):
            best = [[0.5, 0, 0.9, 0, 0], [0, 0.4, 0, 0.8, 0.1]][step]
            return np.array(best), -1, None

    class Adapter:
        asr = Asr()

        def recognize(self, wave, **_):
            return "".join(vocab[int(self.asr._decode(i)[0].argmax())] for i in range(2)).replace("▁", " ")

    model = object.__new__(local_speech.Model)
    model.np, model.spec, model.options, model.asr = np, "parakeet:v3", {}, Adapter()
    pcm = b"\0\0" * local_speech.RATE
    monkeypatch.setattr(local_speech, "other_script_user", lambda: False)
    assert model.transcribe(pcm, local_speech.RATE) == "Open"
    assert "_decode" not in vars(model.asr.asr)  # only for that one pass
    monkeypatch.setattr(local_speech, "other_script_user", lambda: True)
    assert model.transcribe(pcm, local_speech.RATE) == "Опен"


# ------------------------------------------------------- what is on the screen
@pytest.mark.parametrize(
    "said, what, verb, media, new_tab",
    [
        ("Open the employee of the year song", "employee of the year", "open", True, False),
        ("Can you open the video employee of the year on youtube please", "employee of the year", "open", True, False),
        ("play despacito in a new tab", "despacito", "open", True, True),
        ("search for cats on youtube", "cats", "search", True, False),
        ("click on Employee of the Year", "Employee of the Year", "click", False, False),
        ("go to the Kling tab", "Kling", "go", False, False),
        ("play Tom and Jerry", "Tom and Jerry", "open", True, False),
    ],
)
def test_what_is_looked_for(said, what, verb, media, new_tab):
    w = onscreen.parse(said)
    assert (w.what, w.verb, w.media, w.new_tab) == (what, verb, media, new_tab)


@pytest.mark.parametrize(
    "said",
    ["open youtube", "play the next video", "open the first video", "click the search bar", "search for cats", "play",
     "go to workspace 5", "open notepad and type hello", "play despacito on spotify", "open file explorer", "play music",
     "press enter", "open xQc's latest video", "write a song in Notepad", "close the video"],
)  # fmt: skip
def test_what_is_not_a_name_stays_with_the_others(said):
    assert onscreen.parse(said) is None


def named(*names):
    return [onscreen.Item(onscreen.plain_name(n), "link", 1, 1, bool(onscreen._LENGTH.search(n))) for n in names]


def test_the_right_name_is_picked_and_a_tie_is_not():
    page = named(SONG + " - High memory usage - 919 MB", "Employee of the month song 3 minutes, 2 seconds", "xQc",
                 "xQc Takes The Most Diabolical Polygraph Test on Stream 17 minutes")  # fmt: skip
    names = lambda what: [i.name for i in onscreen.pick(what, page)]  # noqa: E731
    assert names("employee of the year") == names("imployee of the year") == ["Employee of the Year | Astra Music Video"]
    assert names("xqc") == ["xQc"]
    assert names("xqc polygraph test")[0].startswith("xQc Takes")
    assert len(names("employee")) == 2
    assert names("despacito") == []


def el(role, title, x=10, y=10, **more):
    return dict(role=role, title=title, x=x, y=y, w=20, h=10, **more)


def tabs_of(address, *elements):
    return [el("field", "Address and search bar", value=address), *elements]


def play(monkeypatch, text, pages, *replies, connect=None, **cfg):
    """(state, lines, said) with a client whose front window reads `pages`,
    one after each command."""
    as_brain_host(monkeypatch, "windows")
    planner = Planner(*replies)
    monkeypatch.setattr("freefall.server.session.get_provider", lambda *a, **kw: planner)

    async def go():
        async with client("drive", provider="ollama:qwen3.5:9b", decider="fake") as (ws, s):
            s.platform = "windows"
            s.capabilities = {"ax.query", "open.same_tab"}
            lines, said, n = [], [], 0
            await send(ws, "input.text.append", text=text)
            while True:
                e = json.loads(await ws.recv())
                d = e["data"]
                if e["type"] == "ax.query":
                    page = pages[min(n, len(pages) - 1)]
                    await send(ws, "ax.result", query_id=d["query_id"], elements=page, frame=[128, 96])
                elif e["type"] == "computer.commands":
                    for c in d["cmds"]:
                        lines.append((c["line"], c.get("same_tab")))
                        missing = c["line"].startswith("open") and "https" not in c["line"]
                        await ack(ws, c, ok=not missing, error="open_not_found" if missing else None)
                        n += 1
                        await ws.send(frame(100 + n, color=["red", "blue", "green"][n % 3], ts=100.0 + n))
                        await send(ws, "media.frame.meta", seq=100 + n, display=7)
                elif e["type"] in ("say", "error"):
                    said.append(d.get("text") or d.get("message"))
                elif e["type"] == "confirm.request":
                    await send(ws, "confirm.reply", confirm_id=d["confirm_id"], approved=True)
                elif e["type"] == "task.updated" and d["state"] in ("done", "stopped"):
                    return d["state"], lines, said, s.asking, planner

    return asyncio.run(asyncio.wait_for(go(), 40))


def test_a_song_open_in_another_tab_is_gone_to(monkeypatch):
    page = tabs_of("https://www.youtube.com/shorts/1", el("tab", "Kling AI", 0), el("tab", SONG, 30, 4), el("document", "Shorts"))
    state, lines, said, asking, planner = play(monkeypatch, "Open the employee of the year song", [page])
    assert (state, lines, planner.asked) == ("done", [("click 40 9", None)], 0)
    assert said == ["Went to the tab “Employee of the Year | Astra Music Video”."] and asking is None


def test_a_song_that_is_not_there_is_searched_in_this_tab(monkeypatch):
    front = tabs_of("https://www.youtube.com/", el("link", "Something else 4 minutes"), el("document", "YouTube"))
    results = tabs_of(
        "https://www.youtube.com/results?search_query=x",
        el("link", "Employee of the month 2 minutes, 1 second", 0, 5),
        el("link", "Employee of the Year (official) 3 minutes, 20 seconds", 20, 20),
    )
    state, lines, said, _, planner = play(monkeypatch, "Open the employee of the year song", [front, results])
    assert (state, planner.asked) == ("done", 0)
    assert lines == [
        ('open "https://www.youtube.com/results?search_query=employee+of+the+year+song"', True),
        ("click 30 25", None),
    ]
    assert said == ["Playing “Employee of the Year (official)”."]


def test_a_new_tab_is_only_for_who_asks(monkeypatch):
    results = tabs_of("https://www.youtube.com/results?search_query=x", el("link", "Despacito 4 minutes"))
    _, lines, *_ = play(monkeypatch, "Open the video despacito in a new tab", [results, results])
    assert lines[0] == ('open "https://www.youtube.com/results?search_query=despacito"', None)


def test_no_clear_result_is_asked_about(monkeypatch):
    results = tabs_of("https://www.youtube.com/results?search_query=x", el("link", "Cats 4 minutes"), el("link", "Dogs 5 minutes"))
    state, lines, said, asking, _ = play(monkeypatch, "Open the zorgblatt song", [results, results])
    assert state == "done" and len(lines) == 1 and "1. Cats. 2. Dogs." in said[-1]
    assert asking.answer("the second") == "Click on “Dogs”"


def test_play_without_youtube_is_asked_first(monkeypatch):
    state, lines, said, asking, _ = play(monkeypatch, "play chess", [tabs_of("https://example.com", el("link", "Home"))])
    assert (state, lines) == ("done", []) and "“chess” on YouTube?" in said[0]
    assert onscreen.parse(asking.answer("yes")).sure


def test_an_installed_game_is_played_as_an_app():
    intent = onscreen.request("play Outer Wilds")
    assert (intent.kind, intent.text) == ("open", "Outer Wilds")


def test_what_is_not_in_sight_goes_to_the_planner(monkeypatch):
    page = tabs_of("https://example.com", el("link", "Home"))
    state, lines, said, _, planner = play(monkeypatch, "click on the zorgblatt", [page], 'say "I do not see it"\ndone "no"')
    assert planner.asked >= 1 and not any("click" in line for line, _ in lines)


def test_a_risky_link_is_never_clicked_by_name_alone(monkeypatch):
    page = tabs_of("https://example.com", el("link", "Delete account"))
    _, lines, _, _, planner = play(monkeypatch, "click on delete account", [page], 'done "no"')
    assert planner.asked >= 1 and lines == [] or all("click" not in line for line, _ in lines)


def test_an_app_that_is_not_there_is_asked_about(monkeypatch):
    state, lines, said, asking, planner = play(monkeypatch, "Open Gesture Agents", [[]])
    assert (state, planner.asked) == ("done", 0) and "Did you mean Jester Agent?" in said[-1]
    assert asking.heard == "Gesture Agents"


def test_nothing_alike_says_where_it_looked(monkeypatch):
    state, _, said, asking, _ = play(monkeypatch, "Open zorgblatt", [[]])
    assert state == "stopped" and asking is None
    assert "Start menu, on the desktop" in said[-1] and "zorgblatt" in said[-1]


# --------------------------------------- the answer comes with the next press
def test_a_question_waits_for_the_next_session(monkeypatch):
    as_brain_host(monkeypatch, "windows")
    learned = []
    monkeypatch.setattr(learning, "enabled", lambda s: True)
    monkeypatch.setattr(learning, "verified_shortcut", lambda *a: None)
    monkeypatch.setattr(misheard, "learn", lambda cfg, heard, name: learned.append((heard, name)))

    async def go():
        hub = Hub(Config(provider="ollama:qwen3.5:9b", decider="fake", stt="fake:x"), owner_token=APP_OWNER_TOKEN)
        lines = []
        with socket_dir() as tmp:
            for text in ("Open Gesture Agents", "yes"):
                async with ws_connection(hub.websocket, tmp + "/ws" + str(len(lines))) as ws:
                    await send(ws, "session.create", mode="drive", modes=["dry-run", "background", "drive"], drive_consent=True,
                               **owner_fields(), displays=[dict(id=7, width_pt=64, height_pt=48, scale=2, origin=[0, 0])])  # fmt: skip
                    await until(ws, "computer.label.updated", label="Listening")
                    await ws.send(frame())
                    await send(ws, "media.frame.meta", seq=17, display=7)
                    s = next(iter(hub.sessions))
                    s.platform = "windows"
                    await s.ring.wait_first()
                    await send(ws, "input.text.append", text=text)
                    while True:
                        e = json.loads(await ws.recv())
                        if e["type"] == "computer.commands":
                            c = e["data"]["cmds"][0]
                            lines.append(c["line"])
                            bad = "Gesture" in c["line"]
                            await ack(ws, c, ok=not bad, error="open_not_found" if bad else None)
                        elif e["type"] == "ax.query":
                            await send(ws, "ax.result", query_id=e["data"]["query_id"], elements=[])
                        elif e["type"] == "task.updated" and e["data"]["state"] in ("done", "stopped"):
                            break
                for _ in range(100):
                    if not hub.sessions:
                        break
                    await asyncio.sleep(0.02)
        return lines

    assert asyncio.run(asyncio.wait_for(go(), 30)) == ['open "Gesture Agents"', 'open "Jester Agent"']
    assert learned == [("Gesture Agents", "Jester Agent")]


# ------------------------------------------------------------- sleep and wake
@pytest.mark.parametrize(
    "said, kind",
    [("Go to sleep.", "sleep"), ("you can go to sleep now", "sleep"), ("Stop listening until I wake you up", "sleep"),
     ("Freefall, go back to sleep".split(", ")[1], "sleep"), ("Dors", "sleep"), ("Wake up!", "wake"), ("Réveille-toi", "wake"),
     ("stop listening", "listen_off"), ("close yourself", "close_companion"), ("quit freefall", "quit_app")],
)  # fmt: skip
def test_sleep_words(said, kind):
    assert windows_tasks.match(said).kind == kind


@pytest.mark.parametrize("said", ["go to bed", "I want to go to sleep", "put the computer to sleep", "he went to sleep"])
def test_not_about_freefall(said):
    found = windows_tasks.match(said)
    assert found is None or found.kind not in windows_tasks.ABOUT_FREEFALL


def test_asleep_it_hears_only_its_wake_words(monkeypatch, heard):  # noqa: F811
    as_brain_host(monkeypatch, "windows")

    async def go():
        async with client("drive", provider="ollama:qwen3.5:9b", decider="local") as (ws, s):
            s.platform = "windows"
            await send(ws, "listen.start")
            await until(ws, "listen.state")
            kinds = []

            async def until_label(detail):
                while True:
                    e = json.loads(await ws.recv())
                    kinds.append((e["type"], e["data"].get("text")))
                    if e["type"] == "computer.label.updated" and e["data"].get("detail") == detail:
                        return

            await speak(ws, s, "Go to sleep.", heard)
            await until_label("sleep")
            await until(ws, "task.updated", state="done")
            assert s.listener.asleep
            kinds.clear()
            for words in ("open Blender", "Freefall, open Blender", "stop", "see you tomorrow"):
                await speak(ws, s, words, heard)
                while not any(words in str(e) for e in s.listener.pipe.events):
                    await asyncio.sleep(0.02)
                await asyncio.sleep(0.1)
            assert s.listener.asleep and not s.turn_busy()
            await speak(ws, s, "Hey Freefall.", heard)
            await until_label("wake")
            # Nothing said while it slept was shown, or acted on.
            assert [t for k, t in kinds if k == "listen.heard"] == ["Hey Freefall."]
            assert not s.listener.asleep

    asyncio.run(asyncio.wait_for(go(), 20))


def test_stop_still_stops_a_task_while_asleep():
    from freefall.server.listening import Listener

    s = SimpleNamespace(turn_busy=lambda: True)
    listener = Listener(s)
    assert listener.wakes("stop") is None
    listener.asleep = True
    assert listener.wakes("stop") is True and listener.wakes("open Steam") is False
    s.turn_busy = lambda: False
    assert listener.wakes("stop") is False
