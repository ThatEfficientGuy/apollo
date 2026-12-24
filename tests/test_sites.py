"""The menus of the well-known websites (server/sites.py) and of YouTube's
player: what is meant, and where it goes, against a made-up browser whose
address bar works like the real one."""

import asyncio

import pytest
from real_lines import real

from freefall.instant import InstantError
from freefall.server import onscreen, player, sites


def el(role, title, x=100, y=500, w=60, h=30, **more):
    return {"role": role, "title": title, "x": x, "y": y, "w": w, "h": h, **more}


class Browser:
    """One tab. What is typed in the address bar and entered is where it is."""

    app = "brave"

    def __init__(self, address, things=(), title=""):
        self.address, self.things, self.title = address, list(things), title
        self.bar, self.lines, self.timings, self.opened, self.back = None, [], [], [], []
        self.state, self.ax_frame, self.stopping = {}, (1920, 1080), False

    # the session
    def front_app(self):
        return self.app

    def front_elements(self):
        return True

    async def ax_query(self, *a, **k):
        return [el("field", "Address and search bar", 300, 50, 900, 30, value=(self.bar if self.bar is not None else self.address)[:200]), el("document", self.title, 0, 100, 1920, 980), *self.things]

    # the hands
    async def raw(self, lines):
        real(lines)
        for line in lines:
            self.lines.append(line)
            if line == "press control+l":
                self.bar = self.address
            elif line.startswith("type "):
                self.bar = line[6:-1]
            elif line == "press enter" and self.bar is not None:
                self.back.append(self.address)
                self.address, self.bar = self.bar.removeprefix("https://").removeprefix("www."), None
            elif line.startswith("open "):
                self.opened.append(line[6:-1])


def ask(b, text, monkeypatch):
    async def click(session, brain, item):
        hit = next((e for e in b.things if e["x"] <= item.x <= e["x"] + e["w"] and e["y"] <= item.y <= e["y"] + e["h"]), None)
        b.lines.append(f"click {hit and hit['title']}")

    monkeypatch.setattr(onscreen, "click", click)
    monkeypatch.setattr(player, "_title", lambda: b.address)

    async def go():
        intent = await sites.read(b, text)
        return None if intent is None else await sites.run(b, b, intent)

    return asyncio.run(go())


@pytest.mark.parametrize(
    "address, said, goes",
    [
        ("google.com/search?q=quantum+physics&sca_esv=1", "show me the images", "https://www.google.com/search?q=quantum+physics&udm=2"),
        ("google.com/search?q=quantum+physics", "go to the videos", "https://www.google.com/search?q=quantum+physics&udm=7"),
        ("google.com/search?q=quantum+physics", "click on news", "https://www.google.com/search?q=quantum+physics&tbm=nws"),
        ("google.fr/search?q=chat", "les images", "https://google.fr/search?q=chat&udm=2"),
        ("google.com/search?q=godot", "go to the maps tab", "https://www.google.com/maps/search/godot"), ("google.com/search?q=godot", "show me only recent results", "https://www.google.com/search?q=godot&tbs=qdr:w"),
        ("google.com/search?q=godot", "only the results of this week", "https://www.google.com/search?q=godot&tbs=qdr:w"),
        ("google.com/search?q=godot", "next page", "https://google.com/search?q=godot&start=10"),
        ("google.com/search?q=godot&start=20", "previous page", "https://google.com/search?q=godot&start=10"),
        ("google.com/search?q=godot", "go to page three", "https://google.com/search?q=godot&start=20"),
        ("en.wikipedia.org/wiki/Quantum_mechanics", "go to the talk page", "https://en.wikipedia.org/wiki/Talk:Quantum_mechanics"),
        ("en.wikipedia.org/wiki/Quantum_mechanics", "show the history of this page", "https://en.wikipedia.org/w/index.php?title=Quantum_mechanics&action=history"),
        ("github.com/godotengine/godot/issues", "next page", "https://github.com/godotengine/godot/issues?page=2"),
        ("fr.wikipedia.org/wiki/Paris", "random article", "https://fr.wikipedia.org/wiki/Special:Random"),
        ("fr.wikipedia.org/wiki/Paris", "search for the moon on this site", "https://fr.wikipedia.org/w/index.php?search=the+moon"),
        ("github.com/godotengine/godot", "open the issues", "https://github.com/godotengine/godot/issues"),
        ("github.com/godotengine/godot/issues/12", "show me the pull requests", "https://github.com/godotengine/godot/pulls"),
        ("github.com/godotengine/godot", "the latest release", "https://github.com/godotengine/godot/releases/latest"),
        ("github.com/godotengine/godot", "go to trending", "https://github.com/trending"),
        ("youtube.com/@Brackeys", "go to the videos", "https://youtube.com/@Brackeys/videos"),
        ("youtube.com/@Brackeys/videos", "open the playlists", "https://youtube.com/@Brackeys/playlists"),
        ("youtube.com/results?search_query=godot", "only long videos", "https://youtube.com/results?search_query=godot&sp=EgIYAg%253D%253D"),
        ("youtube.com/results?search_query=godot", "sort by popularity", "https://youtube.com/results?search_query=godot&sp=CAM%253D"),
        ("amazon.fr/s?k=usb+cable&ref=nb", "cheapest first", "https://amazon.fr/s?k=usb+cable&s=price-asc-rank"),
        ("amazon.fr/s?k=usb+cable", "go to my cart", "https://amazon.fr/gp/cart/view.html"),
        ("reddit.com/r/godot/comments/1", "show me the newest posts", "https://reddit.com/r/godot/new/"),
        ("twitch.tv/xqc", "show the past broadcasts", "https://twitch.tv/xqc/videos"),
        ("twitch.tv/xqc", "the channels I follow", "https://twitch.tv/directory/following"),
        ("mail.google.com/mail/u/1/#inbox", "open the drafts", "https://mail.google.com/mail/u/1/#drafts"),
        ("google.com/maps/@45.76,4.83,13.5z", "satellite view", "https://google.com/maps/@?api=1&map_action=map&basemap=satellite&center=45.76%2C4.83&zoom=13"),
        ("example.org/a/b", "go to the homepage of this site", "https://example.org/"),
        ("huggingface.co/Qwen/Qwen3-8B", "show the files", "https://huggingface.co/Qwen/Qwen3-8B/tree/main"),
    ],
)  # fmt: skip
def test_a_menu_is_one_step_in_the_same_tab(monkeypatch, address, said, goes):
    b = Browser(address)
    assert ask(b, said, monkeypatch), said
    assert "https://" + b.address.removeprefix("https://") == goes.replace("https://www.", "https://") and not b.opened
    assert len(b.lines) == 4 and b.back == [address]  # the bar, the address, no completion, enter


@pytest.mark.parametrize(
    "said, goes",
    [
        ("search Wikipedia for white dwarfs", "https://en.wikipedia.org/w/index.php?search=white+dwarfs"), ("open my orders on Amazon", "https://www.amazon.com/gp/css/order-history"), ("show me trending on GitHub", "https://github.com/trending"), ("open Gmail drafts", "https://mail.google.com/mail/u/0/#drafts"),
        ("go to r slash godot", "https://www.reddit.com/r/godot/"), ("directions to Lyon by train", "https://www.google.com/maps/dir/?api=1&destination=Lyon&travelmode=transit"), ("itinéraire de Lyon à Paris", "https://www.google.com/maps/dir/?api=1&destination=Paris&origin=Lyon"), ("open my list on Netflix", "https://www.netflix.com/browse/my-list"),
    ],
)  # fmt: skip
def test_a_site_that_is_named_is_opened_from_anywhere(monkeypatch, said, goes):
    b = Browser("")
    b.app = "notepad"
    assert ask(b, said, monkeypatch) and b.opened == [goes]


@pytest.mark.parametrize("address, said", [
    ("example.org/shop", "open the images"), ("github.com/trending", "open the issues of the project"), ("google.com", "open the images"), ("youtube.com/watch?v=1", "go to the videos"), ("example.org", "show it in French"),
    ("en.wikipedia.org/wiki/Paris", "open my orders"), ("google.com/search?q=a", "play a video"), ("google.com/search?q=a", "show me the news and read it"), ("google.com/search?q=a", "what is on this page"), ("github.com/a/b", "close the issue"), ("amazon.com/s?k=a", "buy the first one"), ("youtube.com/@Brackeys/videos", "open the most viewed video"), ("youtube.com/@Brackeys/videos", "open the latest video"),
])  # fmt: skip
def test_what_a_site_does_not_have_goes_the_usual_way(monkeypatch, address, said):
    b = Browser(address)
    assert ask(b, said, monkeypatch) is None and b.lines == []


def test_outside_a_browser_nothing_is_taken(monkeypatch):
    b = Browser("google.com/search?q=a")
    b.app = "notepad"
    for said in ("open the images", "next page", "open the settings", "go back to the previous website"):
        assert ask(b, said, monkeypatch) is None and b.lines == []


def test_a_long_address_still_knows_what_was_searched(monkeypatch):
    b = Browser("google.com/search?sca_esv=" + "a" * 220 + "&q=quantum+physics", title="quantum physics - Google Search")
    ask(b, "show me the images", monkeypatch)
    assert b.address == "google.com/search?q=quantum+physics&udm=2"


def test_another_site_turns_its_page_with_its_own_link(monkeypatch):
    b = Browser("example.org/blog", [el("link", "Next", 50, 20), el("link", "Next page", 800, 900), el("link", "2", 700, 900)])
    assert ask(b, "next page", monkeypatch) == "The next page." and b.lines == ["click Next page"]
    b.lines.clear()
    assert ask(b, "page 2", monkeypatch) and b.lines == ["click 2"]
    article = Browser("example.org/blog/bread")
    assert ask(article, "next page", monkeypatch) is None and article.lines == []  # it keeps its place
    results = Browser("example.org/search?q=bread")
    ask(results, "next page", monkeypatch)
    assert results.lines == ["press end"]


def test_what_is_only_a_button_is_pressed(monkeypatch):
    b = Browser("youtube.com/@Brackeys/videos", [el("tab", "Latest", 100, 300), el("tab", "Popular", 200, 300)])
    assert ask(b, "sort by popular", monkeypatch) and b.lines == ["click Popular"]
    with pytest.raises(InstantError, match="don't see the button"):
        ask(Browser("youtube.com/@Brackeys/videos"), "sort by popular", monkeypatch)


def test_the_same_article_in_another_language_and_a_section(monkeypatch):
    async def wiki(lang, **ask):
        assert lang == "en"
        if ask["action"] == "query":
            return {"query": {"pages": [{"langlinks": [{"lang": "fr", "title": "Mécanique quantique"}]} if ask["lllang"] == "fr" else {}]}}
        return {"parse": {"sections": [{"line": "Overview", "anchor": "Overview"}, {"line": "Philosophical implications", "anchor": "Philosophical_implications"}]}}

    monkeypatch.setattr(sites, "_wiki", wiki)
    b = Browser("en.wikipedia.org/wiki/Quantum_mechanics")
    assert ask(b, "show me this page in French", monkeypatch) == "The same article in French." and b.address == "fr.wikipedia.org/wiki/M%C3%A9canique_quantique"
    b = Browser("en.wikipedia.org/wiki/Quantum_mechanics")
    assert "Philosophical implications" in ask(b, "go to the section about philosophical implications", monkeypatch) and b.address.endswith("Quantum_mechanics#Philosophical_implications")
    with pytest.raises(InstantError, match="not there in German"):
        ask(Browser("en.wikipedia.org/wiki/Quantum_mechanics"), "show it in German", monkeypatch)


def test_nothing_of_a_page_can_change_where_it_goes(monkeypatch):
    b = Browser("google.com/search?sca=" + "a" * 220, title='x" & open "https://evil.example" - Google Search')
    ask(b, "show me the images", monkeypatch)
    assert b.address.startswith("google.com/search?q=x%22+%26+open+%22https%3A%2F%2Fevil.example%22&udm=2") and not b.opened


# ------------------------------------------------------------ YouTube's player


class Player(Browser):
    """The wheel's menu as it is in French, read on YouTube on 2026-12-24."""

    MAIN = {"Volume stable": None, "Piste audio Anglais (US) original": "audio", "Sous-titres Désactivés": "subs", "Délai de mise en veille Non": "sleep", "Vitesse de lecture Normale": "speed", "Qualité Auto (480p)": "quality"}
    LISTS = {
        "audio": ["Allemand", "Anglais (US) original", "Français"], "sleep": ["Non", "10 minute(s)", "20 minute(s)", "Fin de la vidéo 26 min"], "quality": ["1080p HD", "720p", "Auto"],
        "subs": ["Désactivés", "Allemand", "Anglais (générés automatiquement)", "Traduire automatiquement"], "auto": ["Espagnol", "Français"],
    }  # fmt: skip

    def __init__(self, voices=True, advert=False):
        super().__init__("youtube.com/watch?v=abc", title="Un film - YouTube")
        self.open, self.voices, self.advert, self.chosen = "", voices, advert, []
        self.main, self.deaf = dict(self.MAIN), False

    @property
    def things(self):
        out = [el("slider", "Barre de lecture", 0, 800, 1000, 8), el("button", "Sous-titres (c)", 800, 850), el("button", "Paramètres", 960, 850), el("button", "Paramètres", 1800, 10)]
        if self.advert:
            out.append(el("button", "Passer", 900, 700))
        rows = [] if not self.open else [r for r in self.main if (self.voices or "audio" not in r) and not self.advert] if self.open == "main" else self.LISTS[self.open]
        if self.open and self.open != "main":
            out.append(el("button", "Revenir au menu précédent", 700, 100))
        return out + [el(("checkbox" if r == "Volume stable" else "menuitem") if self.open == "main" else "radio", r, 700, 200 + 40 * i, 250, 38, **({"value": "on"} if r == "Volume stable" else {})) for i, r in enumerate(rows)]

    @things.setter
    def things(self, value):
        pass

    def press(self, name, y):
        if name == "Paramètres":
            assert y > 800  # the player's, never the page's
            self.open = "" if self.open else "main"
        elif name.startswith("Revenir"):
            self.open = "main"
        elif self.open == "main" and self.main.get(name):
            self.open = self.main[name]
        elif name.startswith("Traduire"):
            self.open = "auto"
        else:
            self.chosen.append((self.open, name))
            which, self.open = "subs" if self.open == "auto" else self.open, "main"
            if not self.deaf and which != "main":
                starts = {"audio": "Piste audio", "subs": "Sous-titres", "sleep": "Délai de mise en veille", "quality": "Qualité"}[which]
                self.main = {f"{starts} {name}" if v == which else k: v for k, v in self.main.items()}


def watch(p, text, monkeypatch):
    async def click(session, brain, item):
        hit = next(e for e in reversed(p.things) if e["x"] <= item.x <= e["x"] + e["w"] and e["y"] <= item.y <= e["y"] + e["h"])
        p.press(hit["title"], item.y)

    monkeypatch.setattr(onscreen, "click", click)
    monkeypatch.setattr(player, "_title", lambda: "Un film - YouTube - Brave")
    intent = player.read(p, text)
    assert intent is not None, text
    return asyncio.run(player.run(p, p, intent))


@pytest.mark.parametrize(
    "said, chosen",
    [
        ("la Piste Audio en anglais", ("audio", "Anglais (US) original")), ("Change the audio track for French", ("audio", "Français")), ("Put the subtitle in English", ("subs", "Anglais (générés automatiquement)")), ("Mets les sous-titres en français", ("auto", "Français")),
        ("Watch it in French", ("audio", "Français")), ("sleep timer 20 minutes", ("sleep", "20 minute(s)")), ("set the quality to 1080p", ("quality", "1080p HD")),
    ],
)  # fmt: skip
def test_the_menus_of_a_video_in_french(monkeypatch, said, chosen):
    p = Player()
    assert watch(p, said, monkeypatch)
    assert p.chosen == [chosen] and p.open == ""  # chosen, and the menu is away again


def test_the_wheel_stays_open_for_the_next_word(monkeypatch):
    p = Player()
    assert watch(p, "Press the setting of the video", monkeypatch) == "The settings of the video." and p.open == "main"
    assert watch(p, "audio track", monkeypatch) == "Which language?" and p.open == "audio"
    assert watch(p, "French", monkeypatch) and p.chosen == [("audio", "Français")] and p.open == ""
    watch(p, "Alright, go on the setting of the video.", monkeypatch)
    assert watch(p, "Close the settings", monkeypatch) == "Closed." and p.open == ""
    assert watch(p, "Close the settings", monkeypatch) == "They are closed." and p.open == ""


def test_without_voices_in_that_language_it_is_the_subtitles(monkeypatch):
    p = Player(voices=False)
    assert "no voices in French" in watch(p, "watch it in French", monkeypatch) and p.chosen == [("auto", "Français")]
    with pytest.raises(InstantError, match="only one audio track"):
        watch(Player(voices=False), "Change the audio track to French", monkeypatch)


def test_an_advert_has_no_such_menu_and_he_says_so(monkeypatch):
    with pytest.raises(InstantError, match="advert"):
        watch(Player(advert=True), "Change the audio track to French", monkeypatch)


def test_a_choice_the_video_did_not_take_is_not_called_done(monkeypatch):
    p = Player()
    p.deaf = True
    with pytest.raises(InstantError, match="did not take it"):
        watch(p, "Change the audio track to French", monkeypatch)
    assert p.open == ""


def test_the_subtitles_are_not_turned_on_when_they_are(monkeypatch):
    p = Player()
    assert watch(p, "Close the subtitles", monkeypatch) == "The subtitles are off already." and p.open == "" and "press c" not in p.lines


@pytest.mark.parametrize("said", ["I know this is an English video", "open the English book", "open the settings of Brave", "open settings", "play French music", "what language is this video", "close the video", "show the French flag", "open the menu", "stop the music", "translate this into French", "write it in English"])  # fmt: skip
def test_not_a_menu_of_the_video(said):
    assert player.match(said) is None


# ------------------------------------------------------------ whose video it is

HOME = [
    el("link", "On regarde un film 2 hours, 3 minutes", 100, 300), el("link", "Go to channel xQc", 100, 340), el("link", "xQc", 140, 340), el("text", "410K", 100, 360), el("text", "3h ago", 160, 360),
    el("link", "Godot in 100 Seconds 2 minutes, 40 seconds", 500, 300), el("link", "Go to channel Fireship", 500, 340), el("text", "1.9M views", 500, 360), el("text", "4y ago", 560, 360),
    el("link", "J'ai fini le jeu 26 minutes", 900, 300), el("text", "xQc", 900, 340), el("text", "1,2 M de vues", 900, 360), el("text", "il y a 2 jours", 960, 360),
]  # fmt: skip


@pytest.mark.parametrize(
    "said, title",
    [
        ("Open ExQC's video.", "On regarde"), ("open the video by fire ship", "Godot in"), ("play xQc's most viewed video", "J'ai fini"), ("open the most viewed video", "Godot in"), ("open the latest video", "On regarde"), ("play the shortest one", "Godot in"),
        ("open the oldest video", "Godot in"), ("Open the first video you see.", "On regarde"),
    ],
)  # fmt: skip
def test_a_video_by_who_made_it(monkeypatch, said, title):
    b, did = Browser("youtube.com", HOME), []

    async def click(session, brain, item):
        did.append(item.name)

    monkeypatch.setattr(onscreen, "click", click)
    assert onscreen.plays(said) and onscreen.request(said).kind == "find"
    note = asyncio.run(onscreen.run(b, b, said))
    assert note.startswith("Playing “") and len(did) == 1 and did[0].startswith(title) and not b.opened


def test_a_maker_who_is_not_on_the_page_is_looked_up(monkeypatch):
    b, did = Browser("youtube.com", HOME), []

    async def click(session, brain, item):
        did.append(item.name)

    monkeypatch.setattr(onscreen, "click", click)

    async def raw(lines):
        b.opened += lines
        b.address, b.things = "youtube.com/results?search_query=Brackeys", [el("link", "Something 3 minutes"), el("link", "Other"), el("link", "How to make a game 1 hour, 17 minutes", 100, 700), el("link", "Go to channel Brackeys", 100, 740)]

    b.raw = raw
    assert asyncio.run(onscreen.run(b, b, "play Brackeys's video")) == "Playing “How to make a game” by Brackeys." and did == ["How to make a game"]


@pytest.mark.parametrize("said", ["open John's file", "play a video of cats", "show me videos of Lyon", "what's the video", "open the video", "open today's video"])
def test_not_a_makers_video(said):
    assert onscreen.made_by(said) is None


def test_somebodys_channel(monkeypatch):
    did = []

    async def click(session, brain, item):
        did.append(item.name)

    monkeypatch.setattr(onscreen, "click", click)
    b = Browser("youtube.com", HOME)
    assert asyncio.run(onscreen.run(b, b, "open Fireship's channel")) and did == ["Go to channel Fireship"] and not b.opened

    async def raw(lines):
        b.opened += lines
        b.address, b.things = "youtube.com/results?search_query=Squeezie&sp=x", [el("link", "Squeezie Verified @SQUEEZIE•19.5M subscribers", 100, 300), el("link", "Squeezie Gaming @xx•5M subscribers", 100, 400)]

    b.raw = raw
    assert asyncio.run(onscreen.run(b, b, "go to Squeezie's channel")) == "Here is the channel of Squeezie." and did[-1].startswith("Squeezie Verified")
    for said in ("go to the channel", "open this channel", "open the Discord channel", "go to my channel"):
        assert onscreen.channel_of(said) == ""
