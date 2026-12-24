"""Spotify by voice (server/spotify.py)."""

import io

import pytest
from PIL import Image, ImageDraw

from freefall.server import spotify


def way(text, front="", playing=False):
    m = spotify.match(text, front, playing)
    return m and (m.text, *m.keys)


@pytest.mark.parametrize(
    "said, front, meant",
    [
        ("Play One More Time by Daft Punk on Spotify.", "Brave", ("One More Time by Daft Punk", "play", "")),
        ("open Spotify and play Daft Punk", "Brave", ("Daft Punk", "play", "")),
        ("put on some jazz on Spotify", "Brave", ("jazz", "play", "Some")),
        ("mets du Stromae sur Spotify", "Brave", ("Stromae", "play", "Some")),
        ("joue la chanson Papaoutai sur Spotify", "Brave", ("Papaoutai", "play", "Track")),
        ("play my workout playlist", "Spotify", ("workout", "play", "Playlist")),
        ("play the album Discovery", "Spotify", ("Discovery", "play", "Album")),
        ("on Spotify play my liked songs", "Brave", ("Liked Songs", "play", "Liked")),
        ("play some music on Spotify", "Brave", ("", "resume")),
        ("search for Queen on Spotify", "Brave", ("Queen", "search")),
        ("add Bohemian Rhapsody to the queue", "Spotify", ("Bohemian Rhapsody", "queue up")),
        ("what's next", "Spotify", ("", "press", "queue", "on")),
        ("turn shuffle off", "Spotify", ("", "press", "shuffle", "off")),
        ("repeat this song", "Spotify", ("", "press", "repeat one", "on")),
        ("turn off repeat", "Spotify", ("", "press", "repeat", "off")),
    ],
)
def test_heard(said, front, meant):
    assert way(said, front) == meant


def test_a_song_that_plays_can_be_kept_from_any_program():
    assert way("like this song", "Brave", playing=True) == ("", "press", "like", "on")
    assert way("like this song", "Brave") is None


@pytest.mark.parametrize("said", ["play Bohemian Rhapsody", "play a video on YouTube", "shuffle the cards", "open Spotify", "close Spotify", "play Northgard"])
def test_not_for_spotify(said):
    assert way(said, "Brave") is None


@pytest.mark.parametrize("said", ["next song", "play the next song", "pause", "play", "open Discord", "play a video of cats on YouTube"])
def test_in_front_and_still_not_for_it(said):
    assert way(said, "Spotify") is None


def _text(name, x, y, h=14):
    return {"role": "text", "title": name, "x": x, "y": y, "w": 8 * len(name), "h": h}


def _tag(name, y):
    w = 9 * len(name)
    return {"role": "text", "title": name, "x": 1272 - w // 2, "y": y, "w": w, "h": 11}


class Table:
    def __init__(self, *els):
        self.elements = dict(enumerate(els, 1))
        self.height = 1080


# As it was read on 2026-12-23: the page behind shines through the list.
READ = [
    _text("Bohemian Rhapsody", 719, 293), _tag("Track", 304), _text("Queen", 719, 315), _text("Album", 438, 291), _text("605,246,651", 940, 300),
    _text("Bohemian Rhapsody (The Original Soundtrack)", 719, 357), _tag("Album", 368), _text("Queen", 719, 379), _text("Queen • 2018 • 22 songs", 466, 372),
    _text("Bohemian Rhapsody - Remastered", 719, 421), _tag("Track", 432), _text("Queen", 719, 443),
    _text("Bohemia", 719, 495), _tag("Artist", 496),
    _text("Bohemian Rhapsody", 719, 623), _tag("Profile", 624), _text("Queen", 233, 612),
]  # fmt: skip


def test_the_list_of_its_quick_search():
    found = spotify.rows(Table(), READ)
    assert [f[:3] for f in found] == [
        ("Bohemian Rhapsody", "Queen", "Track"),
        ("Bohemian Rhapsody (The Original Soundtrack)", "Queen", "Album"),
        ("Bohemian Rhapsody - Remastered", "Queen", "Track"),
        ("Bohemia", "", "Artist"),
        ("Bohemian Rhapsody", "", "Profile"),
    ]
    assert found[spotify.choose("Bohemian Rhapsody by Queen", "", found)][2] == "Track"
    assert found[spotify.choose("Bohemian Rhapsody", "Album", found)][2] == "Album"
    assert found[spotify.choose("bohemian rapsody", "", found)][:3] == ("Bohemian Rhapsody", "Queen", "Track")


def test_the_names_it_tells_come_first():
    row = {"role": "row", "title": "Bohemian Rhapsody by Queen (Track)", "x": 645, "y": 277, "w": 673, "h": 64}
    found = spotify.rows(Table(row), [{**READ[0], "title": "iohemian Rhapsodyl"}, *READ[1:]])
    assert found[0][:3] == ("Bohemian Rhapsody", "Queen", "Track")


def test_some_music_of_a_kind_is_a_playlist():
    found = [("Jazz", "", "Genre", 0, 300), ("Jazz", "Mick Jenkins", "Track", 0, 330), ("Jazz Classics", "Spotify", "Playlist", 0, 370), ("Jazz Bar", "", "Artist", 0, 430)]
    assert spotify.choose("jazz", "Some", found) == 2
    assert spotify.choose("Stromae", "Some", [("Stromae", "", "Artist", 0, 300), ("This Is Stromae", "Spotify", "Playlist", 0, 370)]) == 0


def _bar(shuffle, repeat, played=0.7, dim=1.0, end=1070):
    img = Image.new("RGB", (1920, 1080), (0, 0, 0))
    d = ImageDraw.Draw(img)
    c = lambda rgb: tuple(round(v * dim) for v in rgb)  # noqa: E731
    d.rectangle((520, 877, 1240, 966), fill=(250, 250, 250))  # an advert
    y = end - 56
    d.ellipse((974, y - 16, 1006, y + 16), fill=c((255, 255, 255)))
    d.rectangle((984, y - 6, 987, y + 6), fill=(0, 0, 0))
    d.rectangle((993, y - 6, 996, y + 6), fill=(0, 0, 0))
    for x, on in ((901, shuffle), (1077, repeat)):
        d.rectangle((x - 8, y - 6, x + 8, y + 6), outline=c((30, 215, 96) if on else (179, 179, 179)), width=2)
    d.rectangle((687, y + 30, 687 + round(606 * played), y + 33), fill=(255, 255, 255))
    o = io.BytesIO()
    img.save(o, "JPEG", quality=85)
    return o.getvalue()


@pytest.mark.parametrize("shuffle, repeat", [(True, False), (False, True), (False, False)])
@pytest.mark.parametrize("dim", [1.0, 0.65])
@pytest.mark.parametrize("bottom", [0, 1070])
def test_shuffle_and_repeat_by_their_colour(shuffle, repeat, dim, bottom):
    icons = spotify.bar_icons(_bar(shuffle, repeat, dim=dim), bottom)
    assert (icons["shuffle"][2], icons["repeat"][2]) == (shuffle, repeat)
    assert abs(icons["shuffle"][0] - 901) < 10 and abs(icons["repeat"][0] - 1077) < 10


def test_no_bar_no_icons():
    o = io.BytesIO()
    Image.new("RGB", (1920, 1080), (20, 20, 20)).save(o, "JPEG")
    assert spotify.bar_icons(o.getvalue()) is None and spotify.green_button(o.getvalue()) is None


def test_the_page_of_what_was_asked_has_the_button():
    def button(name, x, y, w=56, h=56):
        return {"role": "button", "title": name, "x": x, "y": y, "w": w, "h": h}

    table = Table(button("Play", 182, 444), button("More options for Discovery", 492, 444, 32), button("Pause", 974, 997, 32, 33))
    assert spotify.big_button(table, "Discovery") == (210, 472, False)
    assert spotify.big_button(table, "Alive 2007") is None  # the page before


def test_what_comes_next():
    read = [_text("Now playing", 1580, 160), _text("Briganté", 1583, 190), _text("Next in queue", 1523, 325), _text("Bohemian Rhapsody", 1583, 364), _text("El Music video • Queen", 1583, 387), _text("Next from: Liked Songs", 1523, 447), _text("Booska", 1583, 486)]
    assert spotify.next_up(read) == "“Bohemian Rhapsody” by Queen"
    assert spotify.next_up(read[:2]) == ""
