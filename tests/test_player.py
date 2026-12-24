"""YouTube by voice (server/player.py)."""

import asyncio

import pytest
from real_lines import real

from freefall.instant import InstantError
from freefall.server import onscreen, player


def way(text, here=True):
    m = player.page(text, here) or player.match(text, here)
    return m and (m.text, *m.keys)


@pytest.mark.parametrize(
    "said, meant",
    [
        ("faster", ("", "speed", "+", "1")),
        ("a lot faster please", ("", "speed", "+", "2")),
        ("he talks too fast", ("", "speed", "-", "1")),
        ("slow it down", ("", "speed", "-", "1")),
        ("play it at one point five speed", ("", "speed", "1.5")),
        ("set the speed to 1.75", ("", "speed", "1.75")),
        ("2x", ("", "speed", "2")),
        ("put the speed back to normal", ("", "speed", "1")),
        ("vitesse 1,5", ("", "speed", "1.5")),
        ("vitesse normale", ("", "speed", "1")),
        ("go to 3 minutes 20", ("", "at", "200")),
        ("go to 3:20", ("", "at", "200")),
        ("go to minute five", ("", "at", "300")),
        ("passe à 2 minutes 30", ("", "at", "150")),
        ("go to 1:02:15", ("", "at", "3735")),
        ("skip ahead 2 minutes", ("", "by", "120")),
        ("recule de 10 secondes", ("", "by", "-10")),
        ("go to the middle", ("", "part", "50")),
        ("go to 80 percent", ("", "part", "80")),
        ("start over", ("", "part", "0")),
        ("turn the captions off", ("", "captions", "off")),
        ("subtitles in French", ("French", "captions", "on")),
        ("enlève les sous-titres", ("", "captions", "off")),
        ("1080p", ("", "quality", "1080")),
        ("put it in 4K", ("", "quality", "2160")),
        ("la vidéo est floue", ("", "quality", "best")),
        ("next chapter", ("", "chapter", "next")),
        ("chapitre précédent", ("", "chapter", "back")),
        ("autoplay off", ("", "autoplay", "off")),
        ("play it on repeat", ("", "loop", "on")),
        ("show me the comments", ("", "comments")),
        ("back to the video", ("", "top")),
        ("open the description", ("", "description")),
        ("go to the channel", ("", "channel")),
        ("what video is this", ("", "ask", "title")),
        ("who made this video", ("", "ask", "channel")),
        ("il reste combien de temps", ("", "ask", "left")),
        ("how many views does it have", ("", "ask", "views")),
        ("copy the link", ("", "link", "")),
        ("copy the link of this video at this time", ("", "link", "at")),
        ("go to my subscriptions", ("your subscriptions", "page", "feed/subscriptions")),
        ("watch later", ("your Watch later list", "page", "playlist?list=WL")),
    ],
)
def test_heard(said, meant):
    assert way(said) == meant


@pytest.mark.parametrize(
    "said",
    ["go to 3", "go to workspace 3", "go to the second tab", "play the next video", "play cats on YouTube", "pause", "scroll faster", "half", "two", "1080", "go to the top", "open Discord", "next", "full screen",
     "what is this", "who is this", "how much is it", "like this video", "go to settings", "open the comments and reply hello", "play at 3", "yes", "go home"],
)  # fmt: skip
def test_not_for_the_video(said):
    assert way(said) is None


def test_youtube_pages_from_anywhere_only_by_name():
    assert way("open my YouTube history", here=False) == ("what you watched", "page", "feed/history")
    assert way("show me my subscriptions on YouTube", here=False) == ("your subscriptions", "page", "feed/subscriptions")
    assert way("go to my subscriptions", here=False) is None
    assert way("faster", here=False) is None
    assert way("copy the link of this page", here=False) == ("", "link", "")  # any page has one


def el(role, title, x=100, y=500, w=60, h=40, **more):
    return {"role": role, "title": title, "x": x, "y": y, "w": w, "h": h, **more}


def page(at="0 Minutes 41 Seconds", captions="Subtitles/CC turned off", url="youtube.com/watch?v=aqz-KE-bpKQ"):
    return [
        el("textfield", "Address and search bar", value=url),
        el("button", f"{at} of 10 Minutes 34 Seconds"), el("slider", "Seek slider", 0, 800, 1000, 8), el("button", captions, 900, 850), el("button", "Autoplay is on", 800, 850), el("button", "Settings", 960, 850),
        el("text", "Big Buck Bunny", 20, 950), el("button", "Subscribe to Blender.", 300, 990), el("text", "1.26M subscribers"), el("button", "like this video along with 111,081 other people"), el("text", "23M views"), el("text", "12y ago"),
    ]  # fmt: skip


class Brain:
    def __init__(self):
        self.lines, self.timings = [], []

    async def raw(self, lines):
        real(lines)
        self.lines += lines


class Session:
    ax_frame = (1920, 1080)

    def __init__(self):
        self.state = {}


@pytest.fixture
def youtube(monkeypatch):
    """Runs a request; gives (what is said, what was pressed or clicked)."""
    looks = []

    def ask(text, *pages):
        looks[:] = list(pages) or [page()]
        b = Brain()

        async def look(session):
            return looks.pop(0) if len(looks) > 1 else looks[0]

        async def click(session, brain, item):
            brain.lines.append(f"click {item.x} {item.y}")

        monkeypatch.setattr(onscreen, "look", look)
        monkeypatch.setattr(onscreen, "click", click)
        monkeypatch.setattr(onscreen, "address", lambda elements: next((e["value"] for e in elements if "value" in e), ""))
        monkeypatch.setattr(onscreen, "youtube_in_front", lambda elements: True)
        monkeypatch.setattr(onscreen, "page_title", lambda elements: "Big Buck Bunny - YouTube", raising=False)
        return asyncio.run(player.run(Session(), b, player.match(text))), b.lines

    player._repeats.clear()
    return ask


def test_an_exact_speed_never_depends_on_the_one_before(youtube):
    said, keys = youtube("speed 1.5")
    assert said == "1.5 times the normal speed." and keys == ["press shift+,"] * 8 + ["press shift+."] * 5
    assert youtube("speed 3")[0].endswith("That is the fastest YouTube goes.")


def test_a_time_is_a_click_on_the_bar_and_a_near_one_is_keys(youtube):
    said, did = youtube("go to 5:17", page(), page("5 Minutes 17 Seconds"))
    assert said == "At 5:17 of 10:34." and did == ["click 500 804"]
    assert youtube("go to 1:01")[1] == ["press l", "press l"]


def test_the_click_that_landed_beside_is_put_right(youtube):
    assert youtube("go to 5:17", page(), page("5 Minutes 7 Seconds"))[1] == ["click 500 804", "press l"]


def test_a_time_after_the_end_is_refused(youtube):
    with pytest.raises(InstantError, match="only 10 minutes 34 seconds long"):
        youtube("go to 15 minutes")


def test_subtitles_say_how_they_really_are(youtube):
    on, off = page(captions="Subtitles/CC turned on"), page()
    assert youtube("subtitles on", on) == ("The subtitles are on already.", [])
    assert youtube("subtitles on", off, on) == ("Subtitles on.", ["press c"])
    assert youtube("turn off subtitles", on, off) == ("Subtitles off.", ["press c"])
    with pytest.raises(InstantError, match="no subtitles"):
        youtube("subtitles on", page(captions="Subtitles/CC unavailable"))


def test_repeat_is_turned_off_only_when_it_was_turned_on(youtube):
    with pytest.raises(InstantError, match="did not put this video on repeat"):
        youtube("stop looping")
    menu = page() + [el("menuitemcheckbox", "Loop", 420, 560)]
    assert youtube("loop this video", menu) == ("It repeats from now on.", ["click 400 550 right", "click 450 580"])
    assert youtube("loop this video", menu) == ("It repeats already.", [])
    assert youtube("stop looping", menu)[0] == "It no longer repeats."


@pytest.mark.parametrize(
    "asked, answer",
    [
        ("how long is left", "9 minutes 53 seconds left."),
        ("how long is this video", "10 minutes 34 seconds."),
        ("where am I in the video", "At 0:41 of 10:34."),
        ("who made this video", "Blender, with 1.26 million subscribers."),
        ("how many views does it have", "23 million views."),
        ("how many likes", "111,081 likes."),
        ("when was this video posted", "12 years ago."),
    ],
)
def test_answers_come_from_the_page(youtube, asked, answer):
    assert youtube(asked) == (answer, [])


def test_letters_are_not_typed_into_a_page_without_a_video(youtube, monkeypatch):
    with pytest.raises(InstantError, match="no YouTube video"):
        youtube("faster", page(url="youtube.com/results?search_query=cats"))


def test_the_link_is_the_short_one(youtube, monkeypatch):
    from freefall.server import comfort

    copied = []
    monkeypatch.setattr(comfort, "put", copied.append)
    assert youtube("copy the link at this time")[0] == "The link to this video at 0:41 is copied."
    youtube("copy the link", page(url="example.org/a?b=1"))
    assert copied == ["https://youtu.be/aqz-KE-bpKQ?t=41", "https://example.org/a?b=1"]


@pytest.mark.parametrize("said, keys", [("go back a bit", ("by", "-10")), ("skip a bit", ("by", "10")), ("go forward a few seconds", ("by", "10")), ("skip the intro", ("by", "30")), ("skip the sponsor", ("by", "30")), ("what is this video about", ("sum", "what is this page about"))])
def test_ordinary_words_of_a_day_with_youtube(said, keys):
    assert player.match(said).keys == keys and player.match(said, False) is None
