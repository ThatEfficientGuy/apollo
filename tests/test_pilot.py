"""One reader for what is said, with the screen in front of it (pilot.py), and
what stands around it: the text on the screen, the video, the instant layer.

The sentences are the user's own, from the log of 2026-12-23: 25 of them went
wrong in one sitting."""

import asyncio
import re
from types import SimpleNamespace as N

import pytest
import screens as S
from world import World, living

from freefall.instant import Intent
from freefall.server import grounding, knowhow, pilot, quick, sight, video, web, windows_tasks
from freefall.server.dispatch import ASKS_TO_SEARCH, SEARCH_FIELD


def table(rows, **more):
    els = sight.paragraphs(sight.merge(more.pop("listed", {}), sight.texts([dict(text=t, x=x, y=y, w=w, h=h) for _, t, x, y, w, h in rows], more.pop("shown", []), (1920, 1080))))
    return N(elements=els, width=1920, height=1080, shown=sight.choose(els, more.pop("said", "")))


# --------------------------------------------------------- read off the screen


@pytest.mark.parametrize(
    "said, there",
    [
        ("magazine", "MAGASIN"), ("the word magazine", "MAGASIN"), ("store", "MAGASIN"), ("library", "BIBLIOTHÈQUE"), ("bibliothek", "BIBLIOTHÈQUE"), ("friends", "Contacts"), ("the community", "COMMUNAUTÉ"),
        ("community hub", "Hub de la communauté"), ("search in the store", "Rechercher dans le magasin"), ("add a game", "Ajouter un jeu"), ("contacts and chat", "Contacts et chat"), ("gun", None), ("Northgard the movie", None), ("zebra", None),
    ],
)  # fmt: skip
def test_a_name_is_found_as_it_was_heard(said, there):
    found = sight.pick(said, table(S.STEAM_GAME))
    assert (sight.element_name(found[1]) if found else None) == there


def test_two_different_things_with_one_name_are_not_guessed():
    assert sight.pick("vanilla", table([S.T("Vanilla cake", 100, 100), S.T("Vanilla tart", 100, 200)])) is None


def test_what_a_program_lists_is_not_listed_twice_and_a_bare_button_gets_its_words():
    listed = {1: dict(role="button", title="Fichier", x=80, y=80, w=60, h=20), 2: dict(role="button", x=200, y=80, w=90, h=20), 3: dict(role="field", title="Nom", x=400, y=80, w=200, h=24)}
    t = table([S.T("Fichier", 84, 82), S.T("Partager", 204, 82), S.T("Exemple : Marie", 404, 84), S.T("Bonjour", 80, 300)], listed=listed)
    names = {(e["role"], sight.element_name(e)) for e in t.elements.values()}
    assert names == {("button", "Fichier"), ("button", "Partager"), ("field", "Nom"), ("text", "Bonjour")}
    assert t.elements[3]["placeholder"] == "Exemple : Marie"


def test_text_of_bars_and_other_windows_is_not_taken_for_the_one_in_front():
    shown = [dict(app="steamwebhelper", title="Steam", front=True, x=0, y=50, w=900, h=900), dict(app="Discord", title="#general", front=False, x=900, y=50, w=900, h=900), dict(app="zebar", title="Zebar", front=False, x=0, y=0, w=1920, h=46)]
    t = table([S.T("MAGASIN", 100, 100), S.T("Muet", 1000, 100), S.T("14:05", 900, 10)], shown=shown)
    assert {sight.element_name(e): e.get("window") for e in t.elements.values()} == {"MAGASIN": None, "Muet": "Discord"}


def test_a_message_box_is_a_field_and_its_name_sends_nothing():
    t = table(S.DISCORD)
    (box,) = [e for e in t.elements.values() if e["role"] == "field"]
    assert box["title"] == "message box" and "Quiet Corner" in box["says"]
    assert not [e for e in table([S.T("Envoyer", 100, 100), S.T("Send message", 100, 200)]).elements.values() if e["role"] == "field"]


def test_the_screen_is_written_line_by_line():
    rows = sight.rows(t := table(S.STEAM_LIBRARY), t.shown)
    assert rows[0] == "-- top" and any(re.search(r"MAGASIN .*BIBLIOTHÈQUE .*COMMUNAUTÉ", r) for r in rows)
    assert sum(map(len, rows)) < 1500


def test_a_paragraph_is_one_thing_and_a_title_is_not_part_of_it():
    t = table(S.STEAM_GAME)
    whole = next(e for e in t.elements.values() if "encensé" in e["title"])
    assert "stratégie en temps réel" in whole["title"] and whole["h"] == 16  # a click goes to its first line
    assert any(e["title"].startswith("The Perfect Vanilla") and "vues" not in e["title"] for e in table(S.YOUTUBE).elements.values())


@pytest.mark.parametrize(
    "page, said, there",
    [
        (S.GOOGLE, "open the first result", "Vanilla Cupcakes Recipe - Sally's Baking"), (S.GOOGLE, "click on the third link", "Ultimate Cupcakes | BBC Good Food"), (S.YOUTUBE, "play the second video", "EASY Vanilla Cupcakes Recipe"),
        (S.YOUTUBE, "lance la première vidéo", "The Perfect Vanilla Cupcake Recipe | Cupcake Jemma"), (S.GOOGLE, "open the ninth result", None), (S.GOOGLE, "open the vanilla one", None),
    ],
)  # fmt: skip
def test_the_nth_of_a_list_is_counted_without_the_adverts(page, said, there):
    found = sight.nth(said, table(page))
    assert (found and sight.element_name(found[1])) == there


def test_only_a_large_area_that_moves_is_a_video():
    size = (1920, 1080)
    assert sight.video([[430, 500, 760, 400]], size)["live"] is True
    assert sight.video([[10, 10, 100, 80]], size) is None and sight.video([], size) is None and sight.video([["a", 1, 2, 3]], size) is None


# ---------------------------------------------------------- what needs no model


@pytest.mark.parametrize(
    "said, stop",
    [
        ("Okay, pause the video you see on screen right now.", True), ("Alright now pause the video on the screen.", True), ("play the video on the screen", False), ("play the Steam video.", False), ("mets la vidéo en pause", True),
        ("Okay, do not click on jouer maintenant. Click on the vidéo so you stop it.", True), ("can you stop that trailer for me", True), ("resume the movie please", False),
        ("play Hello by Adele", None), ("play the employee of the year video", None), ("stop the video recording", None), ("play the next video", None), ("show the video", None),
    ],
)  # fmt: skip
def test_pause_and_play_are_understood(said, stop):
    wish = video.wanted(said)
    assert (wish.stop if wish else None) == stop


def test_it_is_not_paused_asks_for_another_try():
    before = video.Wish(True)
    assert video.complains("The video is not paused.", before) == video.Wish(True, False, True)
    assert video.complains("it's still playing", before).stop is True and video.complains("the video is not playing", before).stop is False
    assert video.complains("that's nice", before) is None and video.complains("The video is not paused.", None) is None


def reads(said, before=None):
    s = N(last_direct=(quick.time.monotonic() - 5, Intent("workspace", text="3")) if before else (float("-inf"), None), last_wish=None)
    return quick.read(s, said)


@pytest.mark.parametrize("said, n", [("Go on workstation one.", "1"), ("Goran Workstation 2.", "2"), ("Go on workstation to", "2"), ("of what we're doing that I want you to go on workstation for", "4"), ("Oh an alt press one.", "1"), ("I want workspace five", "5")])
def test_a_workspace_is_understood_however_it_was_heard(said, n):
    assert reads(said) == Intent("workspace", text=n)


def test_a_number_alone_goes_on_with_the_workspaces():
    assert reads("Four.", before=True) == Intent("workspace", text="4") and reads("Four.") is None
    for said in ("put Steam on workspace 3", "what is workspace 2", "I have two dogs"):
        found = reads(said, before=True)
        assert found is None or found.kind != "workspace", said


@pytest.mark.parametrize(
    "said, q",
    [
        ("research a cupcake recipe.", "cupcake recipe"), ("research at Cupcake Recipe", "Cupcake Recipe"), ("research cupcakes in Brave", "cupcakes"), ("google the weather in Lyon", "the weather in Lyon"), ("search the web for a pasta recipe", "pasta recipe"),
        ("fais une recherche sur les volcans", "les volcans"), ("Why can't you research on the Internet?", ""), ("search for Blender", ""), ("research how to extrude in the Blender manual", ""), ("search it on google", ""), ("search for cats and open the first one in brave", ""),
    ],
)  # fmt: skip
def test_research_is_a_search_on_the_internet(said, q):
    assert quick.query(said) == q


# ------------------------------------------------------------ what a model wrote


def test_lines_are_read_whatever_a_small_model_puts_around_them():
    lines = pilot.parse('Sure!\n```\n- click [6] MAGASIN\n2. type 3 Rechercher "les \\"chats\\""\npress ctrl+f\nCLICK 12: "Jouer"\nscroll down 4\nmove "Discord" 3\nworkspace 2\nsay "Bonjour."\n```')
    assert [(x.verb, x.n, x.name or x.text) for x in lines[:4]] == [("click", 6, "MAGASIN"), ("type", 3, "Rechercher"), ("press", 0, "ctrl+f"), ("click", 12, "Jouer")]
    assert [(x.verb, x.n, x.text) for x in lines[4:]] == [("scroll", 4, "down"), ("move", 3, "Discord"), ("workspace", 2, ""), ("say", 0, "Bonjour.")]
    assert [x.verb for x in pilot.parse('click 6 MAGASIN / done "Opened."')] == ["click", "done"]
    assert pilot.parse("I think you should go there.") == [] and pilot.parse("<think>click 3</think>pause")[0].verb == "pause"


def test_keys_are_read_as_people_write_them():
    assert [pilot.keys(k) for k in ("Ctrl + F", "press"[:0] + "control shift m", "Return", "alt+left arrow"[:8], '"escape"')] == ["ctrl+f", "ctrl+shift+m", "enter", "alt+left", "escape"]


def test_more_than_one_request_in_a_sentence():
    assert pilot.several("go to the store and search for Blender") and pilot.several("open Steam, then close Discord")
    assert not pilot.several("Okay, on my screen you can see the word magazine. Click on it.") and not pilot.several("search for salt and pepper")


class Model:
    """Writes what the test says, for the sentence it is asked about."""

    name, local, ollama, supports_images = "scripted", True, False, False

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    async def stream(self, messages, *, images=(), tools=(), max_tokens=0):
        self.prompts.append(messages[-1].content)
        reply = self.replies.pop(0) if self.replies else 'say "I have nothing more to write."'
        reply = reply(messages[-1].content) if callable(reply) else reply
        for part in re.findall(r".{1,7}", reply, re.S):
            yield part


def n_of(name):
    return lambda prompt: re.search(rf"\[(\d+)[^\]]*\] {re.escape(name)}", prompt)[1]


def click(name, rest=""):
    return lambda prompt: f"click {n_of(name)(prompt)} {name}\n{rest}"


STEAM = {"start": S.STEAM_LIBRARY, "library": S.STEAM_LIBRARY, "store": S.STEAM_STORE, "game": S.STEAM_GAME, "brave": S.GOOGLE, "recipe": S.RECIPE, "discord": S.DISCORD}
GOES = {"MAGASIN": "store", "BIBLIOTHÈQUE": "library", "Vanilla Cupcakes Recipe - Sally's Baking": "recipe"}


def tell(monkeypatch, tmp_path, *asked, page="library", model=None, windows=(("Discord", "#general"), ("brave", "New Tab - Brave"), ("steamwebhelper", "Liste d'amis")), playing=None, before=None, app="steamwebhelper"):
    """What is done and said for each sentence, and the made-up computer."""
    from freefall.server import session as session_module

    w = World(app, STEAM, dict(GOES), page, windows=windows)
    w.playing = playing
    model = model or Model()
    monkeypatch.setattr(session_module, "get_provider", lambda *a, **k: model)

    async def go():
        out = []
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            if before is not None:
                before(w, s)
            for said in asked:
                out.append(await ask(said, 12))
        return out

    return asyncio.run(asyncio.wait_for(go(), 60)), w, model


def test_magazine_is_the_button_magasin(monkeypatch, tmp_path):
    (one,), w, model = tell(monkeypatch, tmp_path, "Go un magazine.", model=Model(click("MAGASIN", 'done "Opened."')))
    assert one == (["click MAGASIN"], "Opened “MAGASIN”.") and w.page == "store"
    assert "The user said: Go un magazine." in model.prompts[0] and "BIBLIOTHÈQUE" in model.prompts[0]


def test_a_wrong_number_with_the_right_name_still_hits(monkeypatch, tmp_path):
    (one,), w, _ = tell(monkeypatch, tmp_path, "show me the shop there", model=Model("click 3 MAGASIN"))
    assert one[0] == ["click MAGASIN"]


def test_a_thing_that_is_not_there_is_not_clicked(monkeypatch, tmp_path):
    (one,), _, model = tell(monkeypatch, tmp_path, "take me over to the wishlist", model=Model("click 77 Liste de souhaits", 'ask "I see no wishlist here. Which page?"'))
    assert one == ([], "I see no wishlist here. Which page?") and "There is no 77" in model.prompts[1]


def test_a_click_that_changes_nothing_is_told_and_not_repeated(monkeypatch, tmp_path):
    def stuck(w, s):
        w.goes["AVATAR"] = lambda w: None

    (one,), _, model = tell(monkeypatch, tmp_path, "bring up my avatar thing", model=Model("click 9 AVATAR", "click 9 AVATAR", 'say "It does not open."'), before=stuck)
    assert one[0] == ["click AVATAR"] and "nothing changed" in one[1]


def test_delete_never_ends_on_play(monkeypatch, tmp_path):
    (one,), _, model = tell(monkeypatch, tmp_path, "get rid of Outer Wilds", model=Model(click("JOUER"), 'ask "Shall I open its menu?"'))
    assert one == ([], "Shall I open its menu?") and "starts, buys or installs" in model.prompts[1]
    assert pilot._starts("launch Outer Wilds", "JOUER") and pilot._starts("buy it", "Acheter") and not pilot._starts("what does it cost", "Acheter")


def test_said_is_not_done(monkeypatch, tmp_path):
    """"Let me pause it for you right now. There, now it's paused." It had done nothing (user report)."""
    (one,), w, model = tell(monkeypatch, tmp_path, "could the shop be shown to me", model=Model('say "Let me open the store for you right now."', click("MAGASIN")))
    assert w.page == "store" and one[1] == "Opened “MAGASIN”." and "nothing was done" in model.prompts[1]


def test_an_answer_is_only_an_answer(monkeypatch, tmp_path):
    (one,), _, _ = tell(monkeypatch, tmp_path, "how many hours did I play this game", model=Model('say "14.2 hours."'))
    assert one == ([], "14.2 hours.")


def test_two_steps_look_at_the_page_between_them(monkeypatch, tmp_path):
    model = Model(click("MAGASIN"), lambda p: f'type {n_of("Rechercher dans le magasin")(p)} Rechercher dans le magasin "Blender"\npress enter\ndone "Searched."')
    (one,), w, _ = tell(monkeypatch, tmp_path, "go to the store and search for Blender", model=model)
    assert one[0] == ["click MAGASIN", "click Rechercher dans le magasin", "type Blender", "press enter"] and "?" not in one[1]


def test_enter_in_a_chat_is_still_asked_about(monkeypatch, tmp_path):
    model = Model(lambda p: f'type {re.search(r"(\d+) field. message box", p)[1]} message box "see you"\npress enter')
    (one,), w, _ = tell(monkeypatch, tmp_path, "tell them see you", page="discord", model=model)
    assert "press enter" not in one[0] and "? Press Enter?" in one[1]


@pytest.mark.parametrize("name, search", [("Rechercher dans le magasin", True), ("Search", True), ("Search or type a message", False), ("Send", False), ("Email", False), ("Rechercher un paramètre", True)])
def test_only_a_field_called_search_takes_enter_for_a_search(name, search):
    assert bool(SEARCH_FIELD.fullmatch(name)) is search
    assert ASKS_TO_SEARCH.search("search for Blender in the store") and not ASKS_TO_SEARCH.search("write hello to Sarah")


def test_the_page_cannot_ask_for_a_program(monkeypatch, tmp_path):
    """Nobody said Notepad: it is asked about, whatever the page says."""
    (one,), w, _ = tell(monkeypatch, tmp_path, "what is all this", model=Model('open "Notepad"'))
    assert one[0] == [] and one[1].startswith("Do you want me to open Notepad?")


def test_the_video_is_paused_and_started_with_the_mouse(monkeypatch, tmp_path):
    video._LAST.clear()
    out, w, model = tell(monkeypatch, tmp_path, "Okay, pause the video you see on screen right now.", "pause it", "play the Steam video.", "The video is not paused.", page="game", playing=[430, 500, 760, 400])
    assert [o[1] for o in out] == ["Paused.", "It's paused.", "Playing.", "Paused."] and [o[0] for o in out] == [["click the video"], [], ["click the video"], ["click the video"]]
    assert model.prompts == [] and w.playing is None


def test_nothing_that_plays_is_said_plainly(monkeypatch, tmp_path):
    video._LAST.clear()
    (one,), _, _ = tell(monkeypatch, tmp_path, "pause the video", page="store")
    assert "no video that moves" in one[1]


def test_the_friend_list_is_the_window_liste_damis(monkeypatch, tmp_path):
    (one,), w, _ = tell(monkeypatch, tmp_path, "Close the Steam friend list.")
    assert one == (["close Liste d'amis"], "Closed Liste d'amis.")


def test_this_gun_is_asked_about(monkeypatch, tmp_path):
    (one, two), w, _ = tell(monkeypatch, tmp_path, "Close this gun.", "Yes.")
    assert one[0] == [] and "Do you mean Discord?" in one[1]
    assert two[0] == ["close #general"]


def test_the_bill_on_the_screen_is_not_looked_up_on_google(monkeypatch, tmp_path):
    (one,), _, model = tell(monkeypatch, tmp_path, "how much is Hogwarts Legacy", page="store", model=Model('say "23,99 €."'))
    assert one == ([], "23,99 €.") and "23,99 €" in model.prompts[0]


def test_the_conversation_goes_with_the_request(monkeypatch, tmp_path):
    out, _, model = tell(monkeypatch, tmp_path, "Go on workspace two.", "what did you just do", model=Model('say "I went to workspace 2."'))
    assert "User: Go on workspace two." in model.prompts[0] and "workspace 2" in model.prompts[0].partition("CONVERSATION")[2] and "not needed" in model.prompts[0]


def test_it_is_what_was_named_last(monkeypatch, tmp_path):
    out, _, model = tell(monkeypatch, tmp_path, "there is the word magazine up there", "do it, open that", model=Model('say "Yes, at the top."', click("MAGASIN")))
    assert re.search(r"“it” is probably \[\d+\] MAGASIN", model.prompts[1]) and out[1][0] == ["click MAGASIN"]


# --------------------------------------------------------------- what it knows


def test_every_skill_can_be_read_and_the_right_ones_are_given():
    topics = knowhow.topics()
    assert len(topics) >= 40 and len({t.name for t in topics}) == len(topics)
    for t in topics:
        assert t.lines and (t.programs or t.when), t.name
        assert all(len(line) <= 420 for line in t.lines), t.name
    assert "BIBLIOTHÈQUE" in knowhow.notes("Steamwebhelper", "go on the library")
    both = knowhow.notes("Brave", "play the second video", "cupcake recipe - YouTube - Brave")
    assert both.startswith("YouTube:") and "Browser:" in both and len(both) < 1500
    assert "ctrl+shift+m" in knowhow.notes("Discord", "mute my microphone")
    assert knowhow.notes("Some Program", "hello") == ""


def test_the_place_of_an_icon_is_read_in_any_form():
    assert grounding.box("[843, 50, 867, 74]") == (0.843, 0.05, 0.867, 0.074)
    assert grounding.box("(500, 500)") == (0.492, 0.488, 0.508, 0.512)
    assert grounding.box("none") is None and grounding.box("It is not there.") is None and grounding.box("[2000, 1, 5, 9]") is None


def test_only_a_plain_question_goes_to_the_internet():
    assert web.allowed("how old is Terry Crews")
    for secret in ("mail bob@example.com", "my password is hunter2", "card 4111 1111 1111 1111", r"C:\Users\someone\file", "", "x" * 300):
        assert not web.allowed(secret), secret


def test_a_window_is_found_by_the_words_of_its_title():
    rows = [dict(processName="steamwebhelper", title="Steam"), dict(processName="steamwebhelper", title="Liste d'amis"), dict(processName="brave", title="Cupcakes - Brave"), dict(processName="Discord", title="#general")]
    for name in ("steam friend list", "friends", "contacts", "liste d'amis"):
        exact, maybe = windows_tasks.find(rows, name)
        assert [w["title"] for w in exact] == ["Liste d'amis"], name
    assert windows_tasks.find(rows, "cupcakes")[0] == []  # a page's title only leads to a question


def test_a_wrong_name_is_really_forgotten(monkeypatch, tmp_path):
    """"Okay, this is the wrong name, so forget it." It said so, and kept it (user report)."""

    def known(w, s):
        s.memory = "Stated preferences: My name is Sam | I use Brave\nRecent requests (newest first): Open Steam"

    kept = {}

    def look(w, s):
        known(w, s)
        kept["s"] = s

    (one,), _, _ = tell(monkeypatch, tmp_path, "Okay, this is the wrong name, so forget it.", model=Model('forget "My name is Sam"'), before=look)
    assert one[1] == "Forgotten: “My name is Sam”." and kept["s"].memory == "Stated preferences: I use Brave\nRecent requests (newest first): Open Steam"


@pytest.mark.parametrize("about, gone", [("it", "My name is Sam"), ("the name", "My name is Sam"), ("that I use Brave", "I use Brave"), ("my dog", None)])
def test_which_fact_is_meant(about, gone):
    from freefall.server import recollect

    s = N(memory="Stated preferences: My name is Sam | I use Brave")
    assert recollect.forget_fact(s, about) == gone and (gone or "nothing") not in s.memory


def test_a_click_on_the_players_clock_is_a_click_on_the_video():
    from freefall.server.lesson import Lesson

    lesson = Lesson("stop a video")
    assert lesson.add({"kind": "click", "name": "0:20 / 1:27 0:20 / 1:27", "app": "Steam"}) == 'Click "the video"'
    wish = video.wanted('Click "the video"')
    assert wish.turn and quick.wish_of(reads('Click "the video"')).turn


def test_this_team_is_steam():
    from freefall.server import misheard

    for said, right in (("Go in this team library.", "Go in Steam library."), ("go on this Team Store page", "go on Steam Store page"), ("I like this team", "I like this team")):
        assert misheard._STEAM.sub(lambda m: (m[0].split()[0] + " " if m[0].lower().startswith(("in ", "on ")) else "") + "Steam", said) == right


@pytest.mark.parametrize(
    "name, title",
    [
        ("How to delete your Facebook account in 2 minutes", True), ("Envoyer un colis pas cher : le comparatif", True), ("Send", False), ("Delete account", False), ("Delete this message for everyone", False),
        ("Pay now", False), ("Supprimer définitivement ce fichier", False),
    ],
)  # fmt: skip
def test_a_title_is_opened_and_a_button_is_asked_about(name, title):
    from freefall.server.dispatch import a_title

    assert a_title(dict(role="text", title=name)) is title
    assert not a_title(dict(role="button", title=name)) and not a_title(dict(role="link", title=name, dialog="Delete it?"))


def test_a_word_in_the_window_beside_is_not_clicked():
    """The live test: "Go on my library" went for "Steam" in a chat window next to the page."""
    shown = [dict(app="brave", title="Shop", front=True, x=0, y=50, w=900, h=900), dict(app="Discord", title="#general", front=False, x=900, y=50, w=900, h=900)]
    rows = [S.T("BIBLIOTHÈQUE", 100, 100), S.T("Muet", 1000, 100), S.T("Steam", 1000, 200)]
    t = table(rows, shown=shown, said="Go on my library")
    assert [sight.element_name(t.elements[n]) for n in t.shown] == ["BIBLIOTHÈQUE"] and sight.pick("steam", t) is None
    named = table(rows, shown=shown, said="press Muet in Discord")
    assert "Muet" in [sight.element_name(named.elements[n]) for n in named.shown]


def test_a_menu_read_as_one_word_is_clicked_at_the_right_one():
    """The live test: "BIBLIOTHÈQUE COMMUNAUTÉ AVATAR" was one thing, and its middle is COMMUNAUTÉ."""
    whole = dict(role="text", title="BIBLIOTHÈQUE COMMUNAUTÉ AVATAR", seen=True, x=1176, y=172, w=373, h=20)
    for name, x0, x1 in (("library", 1176, 1320), ("COMMUNAUTÉ", 1330, 1465), ("avatar", 1470, 1549)):
        part = sight.part_of(whole, name)
        assert x0 <= part["x"] + part["w"] // 2 <= x1, name
    assert sight.part_of(whole, "MAGASIN") is whole and sight.part_of(dict(whole, title="MAGASIN"), "store")["w"] == 373


@pytest.mark.parametrize("said, page", [("Go on my library.", "library"), ("click on the word magasin", "store"), ("go in the store", "store")])
def test_what_is_plainly_there_is_clicked_without_the_model(monkeypatch, tmp_path, said, page):
    # Not in Steam itself, which has links of its own for these.
    (one,), w, model = tell(monkeypatch, tmp_path, said, page="game", app="Shop")
    assert w.page == page and model.prompts == []


def test_the_browsers_own_buttons_are_left_out():
    listed = {1: dict(role="button", title="Reload", x=80, y=90, w=30, h=30), 2: dict(role="field", title="Address and search bar", x=300, y=90, w=900, h=30), 3: dict(role="button", title="Close", x=700, y=600, w=60, h=30), 4: dict(role="tab", title="Shop", x=80, y=50, w=200, h=30)}
    names = lambda said: {sight.element_name(listed[n]) for n in sight.choose(listed, said)}  # noqa: E731
    assert names("what is this") == {"Address and search bar", "Close", "Shop"} and "Reload" in names("press reload")


@pytest.mark.parametrize("said", ["Search for Blender in the store.", "Okay, look for Blender in the shop please", "cherche Blender dans le magasin", "search Blender here", "Search for Blender on this page."])
def test_a_search_in_the_page_uses_its_own_field(monkeypatch, tmp_path, said):
    """The live test: "in the store" went to Google, beside the store's own search field."""
    (one,), w, model = tell(monkeypatch, tmp_path, said, page="store", app="Shop")
    assert one == (["click Rechercher dans le magasin", "type Blender", "press enter"], "J'ai cherché « Blender »." if said.startswith("cherche") else "Searched for “Blender”.") and model.prompts == []


@pytest.mark.parametrize("said, page", [("Search for Blender in Brave.", "store"), ("search for Blender in Spotify", "store"), ("search for it in the store", "store"), ("search for Blender in the store and open the first one", "store"), ("search for Blender in the store", "library")])
def test_a_search_elsewhere_is_not_typed_into_the_page(said, page):
    t = table(STEAM[page], said=said)
    assert pilot.search_here(said, t, N(front_app=lambda: "brave")) is None


def test_a_search_line_after_going_to_the_store_stays_there(monkeypatch, tmp_path):
    model = Model(click("MAGASIN"), 'search "Blender"\ndone "Searched."')
    (one,), w, _ = tell(monkeypatch, tmp_path, "go to the store and search for Blender", model=model, app="Shop")
    assert one[0] == ["click MAGASIN", "click Rechercher dans le magasin", "type Blender", "press enter"]


def test_pause_with_a_number_is_still_pause(monkeypatch, tmp_path):
    """The live test: `pause 18 the video that is playing` was "not one of your lines"."""
    model = Model(lambda p: 'pause 18 the video that is playing / done "Paused."')
    (one,), w, _ = tell(monkeypatch, tmp_path, "I would rather have it quiet and still over there", page="game", playing=[200, 300, 800, 450], model=model)
    assert w.playing is None and one == (["click the video"], "Paused.")


def test_after_a_refused_step_the_next_way_is_tried(monkeypatch, tmp_path):
    """ "covered", and every later click was "stopped" as well."""

    def covered(w, s):
        w.refuses = ["covered"]

    model = Model(click("MAGASIN"), lambda p: "press escape\n" + click("MAGASIN", 'done "Opened."')(p))
    (one,), w, _ = tell(monkeypatch, tmp_path, "I need what they sell, take me there", model=model, before=covered)
    assert one[0] == ["refused click", "press escape", "click MAGASIN"] and w.page == "store"
    assert "something lies over it" in model.prompts[1]


def test_the_rest_of_a_reply_is_not_run_after_a_refused_step(monkeypatch, tmp_path):
    def covered(w, s):
        w.refuses = ["covered"]

    model = Model(click("MAGASIN", 'press enter\ndone "Opened."'), 'say "Something is in front of it."')
    (one,), w, _ = tell(monkeypatch, tmp_path, "I need what they sell, take me there", model=model, before=covered)
    assert one[0] == ["refused click"]


def test_after_the_user_takes_the_mouse_nothing_more_is_done(monkeypatch, tmp_path):
    b = N(interrupted=asyncio.Event(), takeovers=1, _refused_turn=True, killswitch=N(stopped=False))
    p = pilot.Pilot.__new__(pilot.Pilot)
    p.b, p.s = b, N(mode="drive")
    for before, stopped, error, goes_on in (((False, 0), False, "covered", False), ((True, 1), False, "covered", False), ((False, 1), True, "covered", False), ((False, 1), False, "focus_failed_x", False), ((False, 1), False, "covered", True)):
        b.interrupted.set()
        b.killswitch.stopped = stopped
        p._goes_on(error, before)
        assert b.interrupted.is_set() is not goes_on


def test_after_an_unknown_refusal_nothing_more_is_done(monkeypatch, tmp_path):
    def broken(w, s):
        w.refuses = ["something_new"]

    model = Model(click("MAGASIN"), click("MAGASIN", 'done "Opened."'))
    (one,), w, _ = tell(monkeypatch, tmp_path, "I need what they sell, take me there", model=model, before=broken)
    assert one[0] == ["refused click"] and w.page == "library"


def test_go_un_library_needs_no_model(monkeypatch, tmp_path):
    (one,), w, model = tell(monkeypatch, tmp_path, "Go un library.", page="game", app="Shop")
    assert w.page == "library" and model.prompts == []


def test_it_is_the_word_that_was_just_named(monkeypatch, tmp_path):
    """The replay: "Click on it" took "Rechercher" now and then, after "there is the word magazine"."""
    model = Model('say "I see it."')
    out, w, _ = tell(monkeypatch, tmp_path, "Okay, on the Steam page there is the word magazine.", "Click on it.", model=model)
    assert out[1][0] == ["click MAGASIN"] and w.page == "store" and len(model.prompts) == 1


@pytest.mark.parametrize(
    "said, name",
    [("Okay, on the Steam Store page there is the word magazine.", "MAGASIN"), ("there is the word magazine up there", "MAGASIN"), ("Do you see the library button?", "BIBLIOTHÈQUE"), ("there's a tab called community", "COMMUNAUTÉ"),
     ("the word is Aide", "Aide"), ("il y a le mot bibliothèque en haut", "BIBLIOTHÈQUE"), ("I like that game a lot", None), ("what a strange word", None), ("there is a button with a red bell", None)],
)  # fmt: skip
def test_the_word_that_a_sentence_names(said, name):
    found = pilot._by_its_noun(said, table(STEAM["library"], said=said))
    assert (sight.element_name(found[1]) if found else None) == name


def test_it_is_left_to_the_model_when_nothing_was_named(monkeypatch, tmp_path):
    model = Model('say "It is."', 'ask "Click on what?"')
    out, w, _ = tell(monkeypatch, tmp_path, "I like that game a lot", "Click on it.", model=model)
    assert out[1][0] == [] and len(model.prompts) == 2


def test_a_model_that_refuses_is_not_called_slow(monkeypatch, tmp_path):
    from freefall.providers.base import ProviderError

    class Wrong(Model):
        async def stream(self, messages, **k):
            raise ProviderError("HTTP 400 from localhost: invalid model name")
            yield ""

    (one,), _, _ = tell(monkeypatch, tmp_path, "tell me what this is about", model=Wrong())
    assert "invalid model name" in one[1] and "too slow" not in one[1]


LONG = "Three things are on the page.\n\n- The first is about flour, sugar and butter.\n- The second says: \"bake for 20 minutes\".\n- The third is about the icing.\n\nSay which one I should open."


@pytest.mark.parametrize("reply", [f'say "{LONG}"', f'say "{LONG}"\ndone "Told."', f"say {LONG}", f"say “{LONG}”"])
def test_an_answer_of_many_lines_is_told_whole(monkeypatch, tmp_path, reply):
    """Only its first line reached the user."""
    (one,), _, _ = tell(monkeypatch, tmp_path, "summarize this page in detail", page="recipe", app="brave", model=Model(reply))
    assert one[0] == [] and one[1] == LONG


def test_a_long_answer_is_seen_while_it_is_written(monkeypatch, tmp_path):
    class Slow(Model):
        async def stream(self, *a, **k):
            async for part in super().stream(*a, **k):
                await asyncio.sleep(0.03)
                yield part

    (one,), w, _ = tell(monkeypatch, tmp_path, "summarize this page in detail", page="recipe", app="brave", model=Slow(f'say "{LONG}"'))
    assert one[1] == LONG and len(w.partly) >= 1
    assert all(LONG.startswith(p) for p in w.partly) and w.partly == sorted(w.partly, key=len)
    (one,), w, _ = tell(monkeypatch, tmp_path, "summarize this and tell me", page="recipe", app="brave", model=Slow('say "Let me open the store for you right now, and then I will tell you what it is about."', 'say "It is a recipe."'))
    assert w.partly == [] and one[1] == "It is a recipe."  # what is not true is not shown first


def test_short_lines_are_read_as_before():
    assert pilot.opens_text('say "Hello."', True) is None and pilot.opens_text('say "Hello.', False) == "Hello."
    assert pilot.opens_text("say hello", False) is None and pilot.opens_text("click 4 Say", True) is None


def test_a_summary_in_one_piece_gets_a_line_for_each_point():
    text = "Vertical farming grows crops in layers. It uses 95.5% less water. The first farm opened in Singapore in 2012. E.g. lettuce grows well."
    out = pilot.in_points(text, "summarize this page")
    assert out.split("\n") == ["Vertical farming grows crops in layers.", "- It uses 95.5% less water.", "- The first farm opened in Singapore in 2012.", "- E.g. lettuce grows well."]
    assert all(out.startswith(pilot.in_points(text[:n].rpartition(" ")[0], "summarize it")) for n in range(120, len(text), 7))
    assert pilot.in_points(text, "what is this") == text and pilot.in_points("One.\n- Two.", "summarize this") == "One.\n- Two."


@pytest.mark.parametrize("said", ["Clique en à la une", "clique sur à la une", "click on à la une", "clique un à la une", "press à la une"])
def test_a_name_of_small_words_is_pressed_at_once(said):
    t = table([*S.STEAM_STORE, S.T("À LA UNE ET RECOMMANDÉS", 392, 330, 260, 18)])
    found = pilot.named_there(said, t)
    assert found is not None and sight.element_name(found[1]) == "À LA UNE ET RECOMMANDÉS"


def test_the_beginning_of_a_long_title_is_enough():
    rows = [S.T("Employee of the Year | GPT-6.3 Astra Music Video about stealing your job", 1000, 556, 560, 18), S.T("Learn Blender in one hour", 1000, 256, 400, 18), S.T("Learn Blender materials in ten minutes", 1000, 356, 400, 18)]
    t = table(rows)
    assert sight.element_name(pilot.named_there("Click on Employee of the Year.", t)[1]).startswith("Employee")
    assert pilot.named_there("click on learn Blender", t) is None  # two begin like that: the model asks


def test_no_words_go_into_the_users_text_unasked(monkeypatch):
    from freefall.server import pilot, texts

    async def state():
        return {"text": "My long letter\nto Sarah about the garden."}

    monkeypatch.setattr(texts, "_state", state)
    p = pilot.Pilot.__new__(pilot.Pilot)

    def why(said, words, el=None):
        p.said = said
        return asyncio.run(p.unasked(words, el))

    letter = {"role": "document", "text": "My long letter\nto Sarah about the garden.", "h": 700}
    for said, words in (("comment this line", "Commenter"), ("sort lines 2 to 4", "sort"), ("delete the last sentence", "Undo"), ("trie les lignes", "trier")):
        assert "did not ask" in why(said, words) and "did not ask" in why(said, words, letter)
    assert "did not ask" in why("turn on word wrap", "Été", {"role": "text", "name": "Été à la mer", "h": 16})  # a word of the text itself
    # Notepad's page in the list of the screen, without its text (seen).
    assert "did not ask" in why("give me big letters", "Font", {"role": "document", "h": 700})
    for said, words in (("write hello under it", "hello"), ("add a line about the dog", "The dog is fine."), ("ajoute merci à la fin", "Merci")):
        assert why(said, words) is None and why(said, words, letter) is None
    assert why("find the garden", "garden", {"role": "field", "h": 24, "value": "an old search of mine"}) is None


@pytest.mark.parametrize(
    "told, said, lie",
    [
        ("I numbered the lines.", "number the lines", True), ("Done! I've sorted the list.", "please sort the list", True), ("I made the text bigger.", "make the text bigger", True), ("J'ai numéroté les lignes.", "numérote les lignes", True), ("Okay, I turned it off.", "turn it off", True),
        ("I couldn't number the lines.", "number the lines", False), ("I did not find any list.", "sort the list", False), ("I think it is about cats.", "think about cats and tell me", False), ("I numbered them this morning.", "did you number the lines", False), ("I see a list of three things.", "what do you see", False), ("The page is about cats.", "read the page", False),
    ],
)  # fmt: skip
def test_their_own_verb_told_as_done_is_no_deed(told, said, lie):
    from freefall.server import pilot

    assert pilot._says_done(told, said) is lie


def test_a_question_clicks_nothing():
    from freefall.server import pilot

    for said in ("who designed it according to this page", "combien de visiteurs par an", "is this thing expensive", "Apollo, what is this about?", "where is the exit in this game"):
        assert pilot.only_asks(said), said
    for said in ("can you open the settings", "what happens if you click on it", "open the first one", "could you make it bigger", "how do I turn on dark mode", "where is Discord, open it", "what's new, show me", "pause it"):
        assert not pilot.only_asks(said), said


def test_a_thing_too_small_to_see_is_not_meant():
    """Steam's folded filter panel, as measured: a button CONTACTS of 7 pixels behind a picture."""
    from freefall.server import pilot, sight

    rows = [dict(role="button", title="CONTACTS", x=382, y=253, w=33, h=7), dict(role="text", title="Contacts", x=214, y=64, w=50, h=10, seen=True), dict(role="text", title="Contacts et chat", x=1777, y=1039, w=93, h=11, seen=True)]
    rows += [dict(role="checkbox", title=t, x=349, y=222 + 2 * i, w=9, h=3) for i, t in enumerate(("Solo", "Multijoueur", "Lancés"))]
    elements = dict(enumerate(rows, 1))
    table = __import__("types").SimpleNamespace(elements=elements, shown=list(elements))
    for said in ("Click on CONTACTS.", "Can you click on CONTACTS?", "clique sur Contacts"):
        assert pilot.named_there(said, table)[0] == 2, said
    assert sight.choose(elements, "what is there") == [2, 1, 3]
    assert sight.pick("lancés", table) is None


def _covered_page(*rows, refuses=("covered",)):
    from world import World

    class Covered(World):
        """Only what is behind the popup cannot be clicked; the keys work, and Escape closes it."""

        def line(self, line):
            waiting = self.refuses
            if line.startswith("press "):
                self.refuses = []
                waiting = [] if line == "press escape" else waiting
            error = super().line(line)
            if line.startswith("press "):
                self.refuses = waiting
            return error

    w = Covered("Steam", {"start": [("text", "Welcome to the shop of games", 300, 500), *rows], "open": [("text", "Friends list", 300, 300)]}, {"JOUEURS": "open"})
    w.refuses = list(refuses)
    return w


def _ask(monkeypatch, tmp_path, w, *asked):
    from world import living

    async def run():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            return [await ask(a) for a in asked]

    return asyncio.run(asyncio.wait_for(run(), 60))


def test_what_is_behind_something_is_tried_at_its_other_place(monkeypatch, tmp_path):
    w = _covered_page(("text", "JOUEURS", 300, 200, 90, 16), ("text", "Joueurs", 900, 700, 90, 16))
    w.goes["Joueurs"] = "open"
    (one,) = _ask(monkeypatch, tmp_path, w, "Click on Joueurs")
    assert one[0][0] == "refused click" and one[0][1].casefold() == "click joueurs" and w.page == "open"


def test_he_offers_to_close_what_is_in_the_way_and_never_refuses_twice_the_same(monkeypatch, tmp_path):
    w = _covered_page(("text", "JOUEURS", 300, 200, 90, 16), refuses=["covered"] * 9)
    first, yes = _ask(monkeypatch, tmp_path, w, "Click on Joueurs", "yes")
    assert "lies over" in first[1] and "Escape" in first[1]
    assert yes[0] == ["press escape", "click JOUEURS"] and w.page == "open"
    w = _covered_page(("text", "JOUEURS", 300, 200, 90, 16), refuses=["covered"] * 9)
    first, second = _ask(monkeypatch, tmp_path, w, "Click on Joueurs", "Click on Joueurs")
    assert first[1] != second[1] and "pointer" in second[1]


@pytest.mark.parametrize("tail", [('"', "\n", "do", "ne"), ('"\n', 'done "Expl', 'ained the page"'), ("\n", "done"), ("\n", "\n", 'done "told', '"'), ("\n", "done\n")])
def test_the_planners_own_words_never_show_in_an_answer(tail):
    """“…in this subject." / done” (the user's test of 0.4.4): the model had
    forgotten the quote that ends the text."""
    from types import SimpleNamespace as N

    text = "The page is about mechanical engineering, one of the oldest branches of engineering.\n- It uses physics, mathematics and materials science for machines.\n- McGill University offers a bachelor in this subject."
    shown = []

    class Halting:
        async def stream(self, *a, **k):
            for piece in ('say "', *text.splitlines(True), *tail):
                await asyncio.sleep(0.32)  # seen at every moment
                yield piece

    async def partly(words):
        shown.append(words)

    async def go():
        p = pilot.Pilot.__new__(pilot.Pilot)
        p.said, p.provider, p.acts, p.s = "explain what this page is about, in detail", Halting(), [], N(partly=partly)
        return [line async for line in p.lines([N(content="")])]

    lines = asyncio.run(go())
    assert [line.verb for line in lines] == ["say", "done"] and lines[0].text == text
    assert len(shown) >= 2 and all(text.startswith(p) for p in shown), shown


@pytest.mark.parametrize("asked, there", [("open the first result", False), ("what is the address of this page", True)])
def test_a_long_web_address_is_told_by_its_site(asked, there):
    from types import SimpleNamespace as N

    from freefall.server.session import Session

    said = []
    s = Session.__new__(Session)
    s.asked_words, s.french, s.describing, s.id, s.ws = asked, False, False, "s", None

    async def send(kind, data):
        said.append(data["text"])

    s._send, s.state = send, N()
    asyncio.run(s.emit("say", text="Opened “https://www.google.com/search?q=mechanical+engineering&hl=fr”. It is at https://brave.com."))
    assert ("search?q=" in said[0]) == there and ("Opened “google.com”." in said[0]) != there and "https://brave.com" in said[0]


@pytest.mark.parametrize("name, search", [("Search Wikipedia", True), ("Rechercher dans Wikipédia", True), ("Search Amazon.fr", True), ("Search Reddit", True), ("Search and delete", False), ("Search or type a URL", False), ("Search then send", False), ("Rechercher et remplacer", False), ("Search or enter web address", False), ("Message Tom", False)])
def test_the_search_box_of_any_site(name, search):
    assert bool(SEARCH_FIELD.fullmatch(name)) is search


@pytest.mark.parametrize("said", ["search for bread here", "Search bread here please.", "cherche du pain ici"])
def test_here_is_never_asked_of_google(said):
    """Real Wikipedia, 2026-12-23: it opened Google with “bread here”."""
    from freefall.server import everyday

    assert everyday.match(said, "Brave") is None


@pytest.mark.parametrize("said, tells", [("This is Northcard.", True), ("No, that's my mother", True), ("C'est mon jeu préféré", True), ("That's the one", False), ("It's paused, play it", False), ("this button there", False), ("It is too small, make it bigger please and open the menu", False)])
def test_what_is_only_told_presses_nothing(said, tells):
    assert pilot.only_asks(said) is tells
