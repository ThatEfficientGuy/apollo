"""A number on everything that can be clicked, and a grid (marks.py)."""

import io

import pytest
import screens as S
from freefall.server import listening, marks
from PIL import Image, ImageDraw
from test_pilot import tell


@pytest.fixture(autouse=True)
def fresh():
    marks.forget()
    yield
    marks.forget()


@pytest.mark.parametrize("said, n", [("37", 37), ("thirty seven", 37), ("Thirty-seven.", 37), ("trente-sept", 37), ("soixante-dix-sept", 77), ("quatre-vingt-douze", 92), ("one hundred and twelve", 112), ("cent deux", 102), ("1 24", 124), ("for", 4), ("vingt et un", 21), ("hello", None), ("9 and 10", None), ("", None)])
def test_numbers_as_they_are_said(said, n):
    assert marks.number(said) == n


@pytest.mark.parametrize(
    "said, what",
    [("Show numbers.", "numbers"), ("show me the numbers please", "numbers"), ("put numbers on everything", "numbers"), ("what can I click on?", "numbers"), ("affiche les numéros", "numbers"), ("show the grid", "grid"), ("affiche la grille", "grid")]
    + [(t, None) for t in ("show me the numbers in the spreadsheet", "numbers are important", "open the grid view", "show me the phone number of Sarah", "seven", "click 7", "hide them", "cancel")],
)
def test_asked_for(said, what):
    found = marks.read(said, "brave")
    assert (found and found.what) == what


def test_a_grid_in_blender_is_blender_s():
    assert marks.read("show the grid", "blender") is None and marks.read("show the mouse grid", "blender").what == "grid"


SHOWN = [("seven", "click", 7), ("click on number 12", "click", 12), ("double click 7", "double", 7), ("right click thirty seven", "right", 37), ("clique droit sur 4", "right", 4), ("clique sur le 12", "click", 12), ("open 7", "click", 7), ("hover over 3", "hover", 3), ("type hello world in 8", "type", 8), ("hide the numbers", "hide", 0)]


@pytest.mark.parametrize("said, what, n", SHOWN)
def test_while_they_are_shown(said, what, n):
    marks._shown = marks.Marks("numbers", (1920, 1080), things={i: {} for i in range(1, 60)})
    found = marks.read(said)
    assert (found.what, found.n) == (what, n) and listening.on_a_text(said)
    if what != "hide" and what != "type":
        marks._shown.at -= marks.STAY_S + 1
        assert marks.read(said) is None  # long gone


@pytest.mark.parametrize("said", ["scroll down", "open Steam", "close 3 tabs", "go to workspace 3", "volume 40", "wait 5 minutes", "what is 5 plus 4", "thanks"])
def test_other_requests_while_they_are_shown(said):
    marks._shown = marks.Marks("numbers", (1920, 1080), things={i: {} for i in range(1, 60)})
    assert marks.read(said) is None


def n_of(w, name):
    return next(n for n, e in marks.shown().things.items() if name in (e.get("title") or e.get("value") or ""))


def test_seven_is_pressed(monkeypatch, tmp_path):
    out, w, model = tell(monkeypatch, tmp_path, "show numbers")
    assert out[0][0][0].startswith("itself marks:numbers 1 ") and "Say a number" in out[0][1] and model.prompts == []
    n = n_of(w, "MAGASIN")
    marks.forget()
    out, w, model = tell(monkeypatch, tmp_path, "show numbers", str(n))
    assert "click MAGASIN" in out[1][0] and "itself marks:" in out[1][0] and w.page == "store" and model.prompts == []


def test_another_request_takes_them_away(monkeypatch, tmp_path):
    out, w, _ = tell(monkeypatch, tmp_path, "show numbers", "scroll down")
    assert "itself marks:" in out[1][0] and marks.shown() is None and any(d.startswith("scroll") for d in out[1][0])


def test_a_number_that_is_not_there(monkeypatch, tmp_path):
    out, _, _ = tell(monkeypatch, tmp_path, "show numbers", "999")
    assert "There is no 999" in out[1][1] and marks.shown() is not None


def test_what_moved_away_is_numbered_again(monkeypatch, tmp_path):
    def other(w, s):
        w.goes["next"] = "store"

    from test_pilot import STEAM

    out, w, _ = tell(monkeypatch, tmp_path, "show numbers")
    n = n_of(w, "Outer Wilds") if any("Outer Wilds" in str(e) for e in marks.shown().things.values()) else 5
    kept = marks.shown()
    marks.forget()

    def before(w, s):
        marks._shown = kept
        w.page = "recipe"

    out, w, _ = tell(monkeypatch, tmp_path, str(n), before=before)
    assert "The page has changed" in out[0][1] and not any(d.startswith("click") for d in out[0][0]) and STEAM


def test_the_grid_in_two_steps(monkeypatch, tmp_path):
    out, w, model = tell(monkeypatch, tmp_path, "show the grid", "42", "6")
    assert out[0][0] == ["itself marks:grid 0 0 10000 10000 16 9"]
    assert out[1][0][0].startswith("itself marks:grid ") and out[1][0][0].endswith(" 4 4")
    clicks = [d for d in out[2][0] if d.startswith("click")]
    # 42 is the tenth cell of the third row; 6 is just left of and above its middle.
    assert len(clicks) == 1 and model.prompts == []


def test_shapes_without_a_name_are_found():
    im = Image.new("RGB", (1280, 720), (24, 26, 33))
    d = ImageDraw.Draw(im)
    for x in (300, 420, 540):
        d.line((x, 300, x + 16, 316), fill="white", width=2)
        d.line((x + 16, 300, x, 316), fill="white", width=2)
    for i in range(3):
        d.ellipse((700 + i * 6, 306, 703 + i * 6, 309), fill="white")
    d.rectangle((900, 200, 1200, 500), outline="white")  # a panel is no icon
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    found = marks.icons(b.getvalue(), [])
    middles = sorted((round(x + w / 2, -1), round(y + h / 2, -1)) for x, y, w, h in found)
    assert middles == [(310, 310), (430, 310), (550, 310), (710, 310)]
    assert len(marks.icons(b.getvalue(), [(296, 296, 26, 26)])) == 3  # the first one has a name
