"""He reads up on a game and answers from what he read (server/gamebook.py)."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_research import Session, web  # noqa: F401

from freefall.server import gamebook, games, research
from freefall.server.research import Source

GAMES = ["Valheim", "Northgard: Definitive Edition", "Slay the Spire", "Slay the Spire 2", "Ready or Not", "Outer Wilds", "Citizen Sleeper 2: Starward Vector", "Blender", "Godot Engine"]


@pytest.fixture(autouse=True)
def mine(monkeypatch):
    monkeypatch.setattr(games, "installed", lambda: {games.key(n): (n, str(i)) for i, n in enumerate(GAMES)})


@pytest.mark.parametrize(
    "said, how",
    [
        ("learn how to play Northgard", ("learn", "Northgard: Definitive Edition", "")),
        ("can you learn the rules of Slay the Spire", ("learn", "Slay the Spire", "")),
        ("do some research on Outer Wilds", ("learn", "Outer Wilds", "")),
        ("Learn how to play Slay the Spire 2 and tell me: what does Bash do", ("learn", "Slay the Spire 2", "what does Bash do")),
        ("apprends à jouer à Northgard", ("learn", "Northgard: Definitive Edition", "")),
        ("what are the controls of Valheim?", ("ask", "Valheim", "what are the controls")),
        ("what does Bash do in Slay the Spire?", ("ask", "Slay the Spire", "what does Bash do")),
        ("how do I heal in Ready or Not", ("ask", "Ready or Not", "how do I heal")),
        ("in Northgard, how do I get more food", ("ask", "Northgard: Definitive Edition", "how do I get more food")),
        ("comment je me soigne dans Valheim", ("ask", "Valheim", "comment je me soigne")),
        ("what is Citizen Sleeper 2 about", ("ask", "Citizen Sleeper 2: Starward Vector", "what is it about and how is it played?")),
        ("what do you know about Northgard", ("knows", "Northgard: Definitive Edition", "")),
        ("forget what you know about Northgard", ("forget", "Northgard: Definitive Edition", "")),
    ],
)
def test_what_is_about_a_game(said, how):
    assert gamebook.understood(said) == how


@pytest.mark.parametrize("said", ["what are the controls", "how do I heal", "what should I build first", "where do I find iron", "which key opens the map", "comment je construis une maison"])
def test_a_question_while_a_game_is_in_front(said):
    assert gamebook.understood(said, "Valheim") == ("ask", "Valheim", said)
    assert gamebook.understood(said) is None


@pytest.mark.parametrize(
    "said",
    ["how much is Northgard on Steam", "how long have I played Valheim", "open Valheim", "is Valheim running", "learn how to play the guitar", "what is the weather in Lyon", "how do I make a snowman in Blender", "how do I export in Godot Engine", "forget it", "forget that", "what do you know about France", "how big is Valheim", "when did Valheim come out"],
)
def test_what_is_not(said):
    assert gamebook.understood(said) is None


@pytest.mark.parametrize("said", ["what time is it", "how do I turn down the volume", "what can you do", "what is the weather", "pause the music", "what windows are open", "what does this building do"])
def test_not_everything_said_beside_a_game_is_about_it(said):
    assert gamebook.understood(said, "Valheim") is None


@pytest.mark.parametrize(
    "title, url, name, right",
    [
        ("Bash | Slay the Spire Wiki", "https://a.example/Bash", "Slay the Spire", True),
        ("Bash | Slay the Spire 2", "https://slaythespire.example/Bash", "Slay the Spire", False),
        ("Slay the Spire 2 guide", "https://a.example/x", "Slay the Spire 2", True),
        ("Slay the Spire guide", "https://a.example/x", "Slay the Spire 2", False),
        ("The Outer Worlds controls", "https://a.example/x", "Outer Wilds", False),
        ("Controls", "https://a.example/outer-wilds/controls", "Outer Wilds", True),
        ("Northgard - 5 tips", "https://a.example/x", "Northgard: Definitive Edition", False),
        ("Tips for Northgard", "https://a.example/x", "Northgard: Definitive Edition", True),
    ],
)
def test_a_page_is_about_this_very_game(title, url, name, right):
    assert gamebook.fits(Source(url, title), name) is right


def test_the_game_in_front_by_its_program():
    s = lambda p: SimpleNamespace(front_app=lambda: p)  # noqa: E731
    assert gamebook.in_front(s("valheim")) == "Valheim" and gamebook.in_front(s("Northgard")) == "Northgard: Definitive Edition"
    assert gamebook.in_front(s("SlayTheSpire2.exe")) == "Slay the Spire 2" and gamebook.in_front(s("blender")) is None and gamebook.in_front(s(None)) is None


CONTROLS = "<title>Controls | Valheim Wiki</title><p>" + "These are the controls of the game. " * 30 + "</p><table><tr><td>Open the map</td><td>M</td></tr><tr><td>Jump</td><td>Space</td></tr></table>"
GUIDE = "<title>Valheim beginner guide</title><p>" + "You are a viking in the tenth world. " * 25 + "</p><p>Build a workbench from 10 wood before anything else.</p>"


@pytest.fixture
def valheim(web, monkeypatch, tmp_path):  # noqa: F811
    pages = {"https://wiki.example/controls": CONTROLS, "https://guide.example/valheim": GUIDE}
    real = research.get

    async def get(client, url):
        if url in pages:
            web["fetched"].append(url)
            return pages[url]
        return await real(client, url)

    monkeypatch.setattr(research, "get", get)
    web["list"] = "".join(f'<a class="result__a" href="//duckduckgo.com/l/?uddg={u}">{t}</a>' for u, t in (("https%3A%2F%2Fwiki.example%2Fcontrols", "Controls | Valheim Wiki"), ("https%3A%2F%2Fguide.example%2Fvalheim", "Valheim beginner guide"), ("https%3A%2F%2Fother.example%2Fx", "Valheim 2 rumours")))
    s = Session()
    s.cfg = SimpleNamespace(data_dir=str(tmp_path))
    return s


def say(s, text):
    async def go():
        told = await gamebook.run(s, None, gamebook.read(s, text))
        while research._going:
            await asyncio.sleep(0.01)
        return told

    return asyncio.run(asyncio.wait_for(go(), 20))


def test_nothing_is_looked_up_before_a_yes(web, valheim):  # noqa: F811
    how = gamebook.read(valheim, "how do I open the map in Valheim")
    assert how.keys == ("may", "Valheim", "how do I open the map") and web["fetched"] == []
    question, then = gamebook.may(*how.keys[1:])
    assert "Say yes or no" in question and gamebook.understood(then) == ("learn", "Valheim", "how do I open the map")


def test_he_reads_then_answers_from_what_he_read(web, valheim):  # noqa: F811
    web["replies"] = ["You survive as a viking [1].\n- Build a workbench from 10 wood first [1]."]
    assert "reading up on Valheim" in say(valheim, "learn how to play Valheim")
    assert "I read 2 pages about Valheim" in valheim.said[0] and "10 wood first [1]" in valheim.said[0] and "guide.example" in valheim.said[0]
    assert "https://other.example/x" not in web["fetched"]
    # The key is told in the pages he has: nothing more is fetched.
    before = list(web["fetched"])
    web["replies"] = ["M opens the map [1]."]
    say(valheim, "which key opens the map in Valheim")
    assert web["fetched"] == before and "M opens the map [1]" in valheim.said[1] and "1 wiki.example" in valheim.said[1]
    # Later: what he knows, and gone again.
    assert "workbench" in say(valheim, "what do you know about Valheim")
    assert "forgot" in say(valheim, "forget what you know about Valheim") and gamebook.book(valheim.cfg, "Valheim") is None


def test_what_the_pages_do_not_tell_is_looked_up_with_the_games_name(web, valheim):  # noqa: F811
    web["replies"] = ["You survive [1]."]
    say(valheim, "learn how to play Valheim")
    n = len(web["fetched"])
    web["replies"] = ["The pages do not tell where iron is [1]."]
    say(valheim, "where do I find iron in Valheim")
    assert any("?q=Valheim+wiki+where+do+I+find+iron" in u for u in web["fetched"][n:])


def test_through_the_whole_session(monkeypatch, tmp_path):
    """The kind "game" was Steam's already: "learn how to play Northgard" was
    told to be no link of Steam (2026-12-24)."""
    import screens
    from world import World, living

    asked = []

    async def answer(session, name, asked_, so_far=None):
        asked.append((name, asked_))
        return research.Done(asked_, "Hold E near food [1].", [Source("https://wiki.example/x", "Valheim food")], False)

    monkeypatch.setattr(gamebook, "_learn", answer)

    async def go():
        async with living(World("brave", {"start": [screens.T("A page", 100, 100)]}), monkeypatch, tmp=tmp_path) as (_, ask):
            return [(await ask(x))[1] for x in ("how do I heal in Valheim", "yes", "what do you know about Valheim")]

    first, second, third = asyncio.run(go())
    assert "Say yes or no" in first and "Hold E near food" in second and "wiki.example" in second and "learn how to play Valheim" in third
    assert asked == [("Valheim", "how do I heal")]


def test_the_wiki_before_a_guide_and_the_page_about_it_first():
    pages = [Source("https://tips.example/a", "Valheim beginner guide"), Source("https://valheim.wiki.example/b", "Meadows"), Source("https://more.example/c", "Eikthyr guide"), Source("https://valheim.wiki.example/d", "Eikthyr - Valheim Wiki")]
    assert [s.url[-1] for s in gamebook.best_first(pages, "how do I summon Eikthyr", "Valheim")] == ["d", "c", "b", "a"]
    # A guide that only mentions it is no reason not to look.
    guide = Source("https://tips.example/a", "Valheim beginner guide", "Summon Eikthyr with trophies.")
    assert gamebook.told_there([guide], "how do I summon Eikthyr", "Valheim") == []


def test_without_the_search_page_the_games_own_wiki_is_asked(web, valheim, monkeypatch):  # noqa: F811
    """Four of ten questions about a game got "no page" (2026-12-24): the search page had not answered."""
    page = "<title>Health | Valheim Wiki</title><p>" + "Health is what keeps a viking alive. " * 25 + "</p><p>You start with 25 health.</p>"
    web["replies"] = ["You survive as a viking [1]."]
    say(valheim, "learn how to play Valheim")
    file = next((Path(valheim.cfg.data_dir) / "games").glob("*.json"))
    file.write_text(file.read_text("utf-8").replace("https://wiki.example/", "https://valheim.fandom.com/"), "utf-8")
    asked = []

    async def get(client, url):
        asked.append(url)
        if "valheim.fandom.com/api.php" in url:
            return json.dumps({"query": {"search": [{"title": "Health"}]}})
        return page if url == "https://valheim.fandom.com/wiki/Health" else ""

    monkeypatch.setattr(research, "get", get)
    web["replies"] = ["You start with 25 health [1]."]
    say(valheim, "how much health does the viking start with in Valheim")
    assert "25 health [1]" in valheim.said[-1] and any("srsearch=health+viking+start" in u for u in asked)


def test_a_search_page_that_does_not_answer_is_told(web, valheim, monkeypatch):  # noqa: F811
    web["replies"] = ["You survive as a viking [1]."]
    say(valheim, "learn how to play Valheim")

    async def get(client, url):
        return ""

    monkeypatch.setattr(research, "get", get)
    told = say(valheim, "where do I find iron in Valheim")
    assert "did not answer just now" in " ".join([str(told), *valheim.said])


TABLE = Source("https://keys.example/ksp", "Kerbal Space Program Controls: Default PC Keybinds", "\n".join(["32 shortcuts", " Misc 9 ", " Action Shortcut ", " Toggle Landing Gear G ", " Custom Action Groups 1-0 1 ", " Throttle Up Shift ", " Cut Throttle X ", " SAS/Navigation 3 ", " Toggle SAS T ", " Toggle Map View M ", " Staging 2 ", " Stage / Launch Space ", " Quicksave F5 ", "Mouse wheel: Zoom the camera"]))


@pytest.mark.parametrize(
    "asked, key",
    [
        ("which key is the next stage", "Space"), ("how do I turn on SAS", "T"), ("which key cuts the engine", "X"), ("how do I open the map", "M"),
        ("which key puts out the landing gear", "G"), ("which key is for quicksave", "F5"), ("which key zooms the camera", "Mouse wheel"), ("which key opens the parachute", None),
    ],
)  # fmt: skip
def test_a_key_is_read_from_the_table_word_for_word(asked, key):
    """The small model took one line for the other: "the flashlight is Y" (2026-12-24)."""
    told = gamebook.key_told([TABLE], asked, "Kerbal Space Program")
    assert (told and told[0]) == key


def test_a_key_that_stands_nowhere_is_not_told():
    page = Source("https://keys.example/ow", "Outer Wilds Controls", "Signalscope: Y\nMap: M\nThe flashlight helps in dark places.")
    up = lambda told: gamebook.key_made_up(told, [page], "which key turns on the flashlight", "Outer Wilds")  # noqa: E731
    assert up("The default key to turn on the flashlight in Outer Wilds is Y [1].") and up("Press the F key [1].")
    assert not up("The pages do not tell it.") and not gamebook.key_made_up("Press M [1].", [page], "how do I open the map", "Outer Wilds")


def test_a_page_that_asks_whether_he_is_a_person_is_no_page(monkeypatch):
    async def get(client, url):
        return "<title>Making sure you're not a bot!</title><p>" + "Loading. This site uses a proof of work check against scrapers. " * 20 + "</p>"

    monkeypatch.setattr(research, "get", get)
    assert asyncio.run(research._read_all(None, [Source("https://wiki.example/a", "Key bindings")])) == []


def test_the_launch_codes_are_a_question_about_the_game():
    assert gamebook.understood("where do I get the launch codes in Outer Wilds") == ("ask", "Outer Wilds", "where do I get the launch codes")
    assert gamebook.understood("how do I launch Outer Wilds") is None
