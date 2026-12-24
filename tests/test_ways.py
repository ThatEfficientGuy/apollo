"""A way that worked is gone again at once, without the model (server/ways.py)."""

import asyncio

import pytest
import screens as S
from test_pilot import Model, click
from world import World, living

from freefall.server import taught, ways

# A program of films: the options are behind a button that no word leads to.
START = [S.T("Ma collection", 100, 100), S.T("Alien", 100, 300), S.T("Heat", 100, 400), S.T("Plus d'options", 1500, 60)]
MENU = [*START, S.T("Classer par durée", 1500, 120), S.T("Classer par titre", 1500, 160), S.T("Sous-titres anglais", 1500, 200)]
SORTED = [S.T("Ma collection", 100, 100), S.T("Heat, 170 min", 100, 300), S.T("Alien, 117 min", 100, 400), S.T("Plus d'options", 1500, 60)]
OTHER = [S.T("Une page de texte", 100, 100), S.T("Rien d'autre", 100, 300), S.T("Accueil", 1500, 60)]
PAGES = {"start": START, "menu": MENU, "sorted": SORTED, "other": OTHER}
GOES = {"Plus d'options": "menu", "Classer par durée": "sorted", "Classer par titre": "start", "Accueil": "start"}
OPTIONS = click("Plus d'options", "click 99 what comes then")  # a second line, as the model writes it: the first was not all
BY_LENGTH = (OPTIONS, click("Classer par durée", 'done "Sorted."'))


def tell(monkeypatch, tmp_path, *asked, model, pages=PAGES, goes=GOES, app="Films", keep=False):
    """`asked`: sentences, or what to do to the world between them."""
    from freefall.server import session as session_module

    w = World(app, pages, dict(goes), "start")
    monkeypatch.setattr(session_module, "get_provider", lambda *a, **k: model)

    async def go():
        out = []
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            for said in asked:
                if callable(said):
                    said(w)
                    await asyncio.sleep(0.45)
                    continue
                before = len(model.prompts)
                did, says = await ask(said, 12)
                out.append((did, says, len(model.prompts) - before))
            out.append(taught.load(s.cfg))
        return out

    return asyncio.run(asyncio.wait_for(go(), 60)), w


def back(w):
    w.page = "start"


THE_WAY = ["click Plus d'options", "click Classer par durée"]


def test_the_second_time_goes_without_the_model(monkeypatch, tmp_path):
    (first, second, words, rows), w = tell(monkeypatch, tmp_path, "sort the films by duration", back, "sort the films by duration", back, "please order my movies by duration", model=Model(*BY_LENGTH))
    assert first[0] == THE_WAY and first[2] > 0
    assert second[0] == THE_WAY and second[2] == 0
    assert words[0] == THE_WAY and words[2] == 0 and w.page == "sorted"
    assert [(r["name"], r["app"], r["how"], r["steps"]) for r in rows] == [("sort the films by duration", "Films", "worked", ['Click "Plus d\'options"', 'Click "Classer par durée"'])]


def test_a_near_wish_is_another_one(monkeypatch, tmp_path):
    (_, other, rows), w = tell(monkeypatch, tmp_path, "sort the films by duration", back, "sort the films by title", model=Model(*BY_LENGTH, OPTIONS, click("Classer par titre", 'done "Sorted."')))
    assert other[0] == ["click Plus d'options", "click Classer par titre"] and other[2] > 0 and len(rows) == 2


def test_a_button_that_is_gone_is_not_guessed(monkeypatch, tmp_path):
    def renamed(w):
        w.page = "start"
        w.pages = {**PAGES, "menu": [*START, S.T("Trier : les plus longs", 1500, 120), S.T("Classer par titre", 1500, 160)]}
        w.goes["Trier : les plus longs"] = "sorted"

    (_, second, rows), w = tell(monkeypatch, tmp_path, "sort the films by duration", renamed, "sort the films by duration", model=Model(*BY_LENGTH, click("Trier : les plus longs", 'done "Sorted."')))
    assert second[0] == ["click Plus d'options", "click Trier : les plus longs"] and w.page == "sorted"
    assert rows == []  # half of it was the old way: worked out as a whole the next time


def test_from_another_page_the_way_stays(monkeypatch, tmp_path):
    def away(w):
        w.page = "other"

    (_, _, third, rows), _ = tell(monkeypatch, tmp_path, "sort the films by duration", away, "sort the films by duration", back, "sort the films by duration", model=Model(*BY_LENGTH, 'say "I see no films here."'))
    assert third[0] == THE_WAY and third[2] == 0 and len(rows) == 1


def test_what_did_not_work_is_not_kept(monkeypatch, tmp_path):
    goes = {**GOES, "Classer par durée": lambda w: None}
    (_, rows), _ = tell(monkeypatch, tmp_path, "sort the films by duration", model=Model(*BY_LENGTH, 'say "It does not sort."'), goes=goes)
    assert rows == []


def test_that_was_wrong_drops_it(monkeypatch, tmp_path):
    (*_, rows), _ = tell(monkeypatch, tmp_path, "sort the films by duration", "that's wrong", model=Model(*BY_LENGTH))
    assert rows == []


def test_a_yes_makes_it_the_way(monkeypatch, tmp_path):
    ask = "put English words under the film"
    pages = {**PAGES, "start": [*START, S.T("Vostfr", 900, 60)]}
    model = lambda: Model(click("Vostfr", 'done "Here."'))  # noqa: E731
    goes = {**GOES, "Vostfr": "other"}
    (one, rows), _ = tell(monkeypatch, tmp_path, ask, model=model(), pages=pages, goes=goes)
    assert "Is that what you wanted?" in one[1] and rows == []
    (_, yes, again, rows), _ = tell(monkeypatch, tmp_path, ask, "Yes, exactly.", back, ask, model=model(), pages=pages, goes=goes)
    assert "remember" in yes[1] and again[0] == ["click Vostfr"] and again[2] == 0 and len(rows) == 1


@pytest.mark.parametrize(
    "one, two",
    [
        ("sort the films by size", "Can you sort my films by size, please?"), ("show me the achievements", "open my achievements"), ("turn on the subtitles", "enable subtitles"), ("turn the subtitles off", "disable the subtitles"),
        ("open the settings", "ouvre les paramètres"), ("show my wishlist", "go to the wishlist"), ("search for the friends list", "look for the friend list"), ("mute the channel", "please mute channel"), ("trie par nom", "sort by name"),
        ("sort the films by duration", "trie les films par durée"), ("mets les sous-titres en anglais", "put the subtitles in English"), ("montre-moi mes amis en ligne", "affiche les amis en ligne"),
    ],
)  # fmt: skip
def test_the_same_wish(one, two):
    assert ways.same_wish(one, two) and ways.same_wish(two, one)


@pytest.mark.parametrize(
    "one, two",
    [
        ("sort the films by size", "sort the films by name"), ("turn on the subtitles", "turn off the subtitles"), ("mute the channel", "unmute the channel"), ("open the settings", "open the settings of the channel"), ("add a friend", "delete a friend"),
        ("show page 2", "show page 3"), ("sort by name", "do not sort by name"), ("move the film from Heat to Alien", "move the film from Alien to Heat"), ("open", "show"), ("show the first film", "show the last film"), ("open the inbox", "open the outbox"), ("hide the panel", "show the panel"),
    ],
)  # fmt: skip
def test_not_the_same_wish(one, two):
    assert not ways.same_wish(one, two) and not ways.same_wish(two, one)


# ------------------------------------------- the way behind a button (pilot.py)

FILMS = [S.T("Ma collection", 100, 100), S.T("Alien", 100, 300), S.T("Tri", 1300, 60), S.T("Compte", 1500, 60)]
DEEP = {
    "start": FILMS, "sort": [*FILMS, S.T("Durée", 1300, 120), S.T("Titre", 1300, 160)], "sorted": [S.T("Du plus long au plus court", 100, 100), S.T("Tri", 1300, 60)],
    "account": [*FILMS, S.T("Mon profil", 1500, 120), S.T("Contrôle parental", 1500, 160)], "parental": [S.T("Âge maximum", 100, 200), S.T("Accueil", 100, 60)],
}  # fmt: skip
LEADS = {"Tri": "sort", "Durée": "sorted", "Compte": "account", "Contrôle parental": "parental"}


@pytest.mark.parametrize("line", ['click 3 Tri "Durée"', 'click 3 Tri "Durée"\ndone "Sorted."', "click 3 Tri Durée"])
def test_a_button_and_what_is_wanted_in_it(monkeypatch, tmp_path, line):
    """The model wrote where to go and what for in one line, and it was
    refused as a name that is not there (11 of 11 requests, 2026-12-24)."""
    reply = lambda p: line.replace("3", click("Tri")(p).split()[1])  # noqa: E731
    (one, _), w = tell(monkeypatch, tmp_path, "sort the films by length", model=Model(reply, 'done "Sorted."'), pages=DEEP, goes=LEADS)
    assert one[0] == ["click Tri", "click Durée"] and one[1] == "Chose “Durée”. I'll remember how." and w.page == "sorted"


def test_an_open_menu_is_not_the_end(monkeypatch, tmp_path):
    # "Sorted the films by length.", and only the menu was open.
    model = Model(click("Tri", 'done "Sorted the films by length."'), click("Durée", 'done "Sorted."'))
    (one, rows), w = tell(monkeypatch, tmp_path, "sort the films by length", model=model, pages=DEEP, goes=LEADS)
    assert one[0] == ["click Tri", "click Durée"] and w.page == "sorted" and len(rows) == 1
    assert "holds" in model.prompts[1] and "Durée" in model.prompts[1].split("holds")[1][:60]


def test_what_is_not_there_may_be_behind_a_button(monkeypatch, tmp_path):
    model = Model('say "I don\'t see any parental controls on this screen."', click("Compte"), click("Contrôle parental", 'done "Open."'))
    (one, _), w = tell(monkeypatch, tmp_path, "bring up the parental controls", model=model, pages=DEEP, goes=LEADS)
    assert one[0] == ["click Compte", "click Contrôle parental"] and w.page == "parental"
    assert "Compte (Account)" in model.prompts[1] and "Alien" not in model.prompts[1].split("behind one of these")[1][:90]


def test_when_nothing_leads_there_he_says_so(monkeypatch, tmp_path):
    model = Model('say "I see no refund button here."', 'say "I see no refund button here."')
    (one, _), _ = tell(monkeypatch, tmp_path, "press the refund button", model=model, pages=DEEP, goes=LEADS)
    assert one[0] == [] and "no refund button" in one[1] and one[2] <= 2


def test_a_menu_is_not_pressed_twice(monkeypatch, tmp_path):
    model = Model(click("Tri"), lambda p: click("Tri")(p).strip().replace("click", "type") + ' "Durée"', 'done "Sorted."')
    (one, _), w = tell(monkeypatch, tmp_path, "sort the films by length", model=model, pages=DEEP, goes=LEADS)
    assert one[0] == ["click Tri", "click Durée"] and w.page == "sorted"


def test_after_two_looks_without_a_step_he_says_what_he_saw(monkeypatch, tmp_path):
    """"That is not here" took up to 12 seconds: four looks (2026-12-24)."""
    from freefall.server import pilot

    monkeypatch.setattr(pilot, "LONG_ENOUGH", 0.0)
    model = Model('say "I see no refund button here."', 'click 99 "Refund"', 'click 98 "Refund"', 'say "never reached"')
    (one, _), _ = tell(monkeypatch, tmp_path, "press the refund button", model=model, pages=DEEP, goes=LEADS)
    assert len(model.prompts) == 2 and one[0] == [] and "no refund button" in one[1]


@pytest.mark.parametrize(
    "one, other, same",
    [
        ("change the language to French", "put the language in French", True), ("turn on dark mode", "put it in dark mode", True), ("sort my games by recent activity", "trie mes jeux par activité récente", True), ("open the friends list", "go to my friends list", True),
        ("turn on dark mode", "turn off dark mode", False), ("change the language to French", "change the language to English", False), ("change the language", "show the language", False), ("mute this channel", "unmute this channel", False), ("sort by size", "sort by name", False), ("delete the message", "open the message", False), ("select all the files", "delete all the files", False),
    ],
)  # fmt: skip
def test_the_same_wish_in_other_words(one, other, same):
    assert ways.same_wish(one, other) is same and ways.same_wish(other, one) is same
