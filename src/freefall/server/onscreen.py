"""A song, a video, a link or a tab the user names, found without the model.

"Open the employee of the year song" took ten turns of the planner and found
nothing, with the video open in a tab (user report): the planner only sees a
picture, and guesses where to click. The client reads the names of the links
and tabs of the window in front, so the one that was named is clicked at once.
A song or a video that is not there is looked for on YouTube, in the current
tab when YouTube is in front (the client opens it there).

Names on the screen are written by web pages. They are only ever compared
with what the user said, never followed."""

from __future__ import annotations

import asyncio
import difflib
import re
import time
import unicodedata
from dataclasses import dataclass
from urllib.parse import quote_plus

from ..instant import InstantError, Intent
from . import cues, misheard
from .questions import Question

_I = re.I
_LEAD = re.compile(
    r"^(?:(?:okay|ok|so|please|now|just|alright|hey|freefall|apollo|and|then|can you|could you|would you|will you|i want you to|i need you to"
    r"|i(?:'d| would) like you to|i want to|i(?:'d| would) like to|let's|go ahead and|tu peux|peux[- ]tu|je veux que tu|s'il te pla[iî]t)[\s,]+)+",
    _I,
)
_ASK = re.compile(
    r"^(?P<verb>open(?: up)?|start|launch|play|put on|watch|listen to|click(?: on)?|show me|go (?:back )?to|switch(?: back)? to"
    r"|(?:search|look)(?: up)?(?: youtube)?(?: for)?|find|ouvre[sz]?|lance[sz]?|joue[sz]?|mets|regarde[sz]?|[ée]coute[sz]?|clique[sz]? sur|cherche[sz]?)"
    r"(?: me)?\s+(?P<rest>.+)$",
    _I,
)
_PLAYS = re.compile(r"play|put on|watch|listen|joue|mets|regarde|[ée]coute", _I)
_SEARCHES = re.compile(r"search|look|find|cherche", _I)
_CLICKS = re.compile(r"click|clique", _I)
_GOES = re.compile(r"go |switch", _I)
_NEW_TAB = re.compile(
    r"[\s,]*\b(?:(?:in|on|into|with|as|dans)\s+)?(?:a |an |the |un |une )?(?:new|another|other|separate|different|second|nouvel(?:le)?|autre)\s+(?:brave |browser )?(?:tab|window|onglet|fen[eê]tre)\b"
    r"|[\s,]*\bin (?:\d+|two|three|four|five|several|many) (?:new |different |separate )?(?:tabs|windows)\b",
    _I,
)
_ON_YOUTUBE = re.compile(r"[\s,]*\b(?:on|in|from|at|sur|dans)\s+(?:my |the )?you ?tube\b|\byou ?tube\s+(?=video|song|channel)", _I)
# It has its own way to play things: the planner's work.
_ELSEWHERE = re.compile(r"\b(?:on|in|from|with|sur|dans|avec)\s+(?:spotify|netflix|twitch|deezer|sound ?cloud|vlc|disney|prime|steam|google|bing|wikipedia|reddit|amazon)\b", _I)
_KIND = r"(?:songs?|music videos?|videos?|clips?|tracks?|trailers?|chansons?|vid[ée]os?|musiques?|morceaux?)"
_KIND_FIRST = re.compile(rf"^(?:the |a |that |this |la |le |une? )?(?:youtube )?{_KIND}\s+(?:called |named |titled |about |of |by |qui s'appelle |de )?(?=\S)", _I)
_KIND_LAST = re.compile(rf"[\s,]+(?:youtube )?{_KIND}$", _I)
_TAB_LAST = re.compile(r"\s+(?:tab|onglet)$", _I)
_LINK_LAST = re.compile(r"\s+(?:link|lien)$", _I)
_ARTICLE = re.compile(r"^(?:the|a|an|my|that|this|le|la|les|l'|un|une|mon|ma)\s+", _I)
# Controls, places and files: other code or the planner knows what to do.
_NOT_A_NAME = re.compile(
    r"\b(?:buttons?|menus?|fields?|bars?|icons?|box|boxes|checkbox|files?|folders?|windows?|work ?spaces?|work ?stations?|desktop|apps?"
    r"|latest|newest|most recent|application|settings|page|results?|cursor|mouse|screen|everything|corner|top|bottom|left|right|bouton|fichier|dossier|fen[eê]tre)\b",
    _I,
)
_NO_NAME = re.compile(
    r"^(?:it|this|that|one|them|something|anything|some|more|again|next|previous|first|second|third|last|other|another|same|new|here|there"
    r"|music|videos?|songs?|youtube|you tube|random|a|ça|le|la|tab|link)(?: (?:one|videos?|songs?|music|tab|link))?$",
    _I,
)
_MORE_TO_DO = re.compile(
    r"(?:\b(?:and|then|et|puis)\b|[,;.])\s+(?:then |please |also )?(?:open|close|click|type|write|search|play|pause|press|go|scroll|tell|show|turn|make|send|ouvre|ferme|clique|cherche)\b",
    _I,
)
_SMALL = frozenset("the a an of to my your in on for and or is by with le la les l un une de du des et mon ma d".split())
# What a browser adds to a tab's name, and YouTube to a link's.
_TAB_NOTES = re.compile(
    r"\s+[-–—]\s+(?:youtube|audio playing|audio muted|muted|memory usage|high memory usage|inactive tab|network error|crashed|pinned|part of group|camera|microphone)\b.*$",
    _I | re.S,
)
_LENGTH = re.compile(r"[\s,]+(?:\d+\s+(?:hours?|minutes?|seconds?|heures?|secondes?)\b[\s,]*(?:and |et )?)+$", _I)
_SURE = 0.8  # of the words said are in the name
_CLEAR = 0.12  # better than the next one by this: not asked about


@dataclass(frozen=True)
class Wanted:
    what: str  # the name, as it was said
    verb: str  # open, click, go or search
    media: bool = False  # a song or a video: YouTube has it if the screen does not
    new_tab: bool = False
    query: str = ""  # for YouTube, with "song" when it was said
    sure: bool = True  # "play chess" may well mean a game: asked first


@dataclass(frozen=True)
class Item:
    name: str
    role: str
    x: int
    y: int
    video: bool = False


def new_tab(text: str) -> bool:
    return bool(_NEW_TAB.search(text))


def parse(text: str) -> Wanted | None:
    """What to look for on the screen, or None when it is not that kind of request."""
    said = " ".join(text.replace("’", "'").split()).strip(" .!?")
    said = re.sub(r"(?:[\s,]+(?:please|for me|now|thanks|s'il te pla[iî]t))+$", "", _LEAD.sub("", said), flags=_I)
    m = _ASK.match(said)
    if m is None or len(said) > 200 or _MORE_TO_DO.search(m["rest"]) or _ELSEWHERE.search(said):
        return None
    verb, rest = m["verb"].lower(), m["rest"]
    separate = new_tab(rest)
    rest = _NEW_TAB.sub("", rest).strip(" ,.")
    youtube = bool(_ON_YOUTUBE.search(" " + rest)) or "youtube" in verb
    rest = _ON_YOUTUBE.sub("", " " + rest).strip(" ,.")
    quoted = re.search(r"[\"“«]\s*(.+?)\s*[\"”»]", rest)
    tab, link = _TAB_LAST.search(rest), _LINK_LAST.search(rest)
    rest = _LINK_LAST.sub("", _TAB_LAST.sub("", rest))
    kind = _KIND_FIRST.match(rest) or _KIND_LAST.search(rest)
    what = quoted[1] if quoted else _KIND_LAST.sub("", _KIND_FIRST.sub("", rest))
    what = _ARTICLE.sub("", what).strip(" ,.\"“”«»")
    named = re.search(r"song|music video|trailer|chanson", kind[0], _I) if kind else None
    query = f"{what} {named[0].lower()}" if named else what
    if not what or len(what.split()) > 14 or _NO_NAME.match(what) or len(re.sub(r"\W", "", what)) < 2:
        return None
    if not quoted and _NOT_A_NAME.search(what):
        return None
    if _SEARCHES.match(verb):
        # Any other search box is the planner's to find.
        return Wanted(what, "search", True, separate, query) if youtube else None
    if _GOES.match(verb):
        return Wanted(what, "go") if tab else None
    if _CLICKS.match(verb):
        return Wanted(what, "click", bool(kind), separate, query)
    media = youtube or bool(kind) or bool(_PLAYS.match(verb))
    return Wanted(what, "open", media and not (tab or link), separate, query, youtube or bool(kind))


# ------------------------------------------------------------ what is on screen


def plain_name(name: str) -> str:
    """A link's or tab's name without the browser's notes and the length."""
    return _LENGTH.sub("", _TAB_NOTES.sub("", " ".join(name.split()))).strip()


def items(elements) -> list[Item]:
    found = []
    for e in elements or ():
        role, name = e.get("role"), e.get("title") or e.get("label") or ""
        if role not in ("link", "tab") or not isinstance(name, str) or not name.strip():
            continue
        x, y, w, h = (e.get(k) for k in "xywh")
        if not all(isinstance(v, (int, float)) for v in (x, y, w, h)) or w < 4 or h < 4:
            continue
        found.append(Item(plain_name(name), role, int(x + w / 2), int(y + h / 2), bool(_LENGTH.search(name))))
    return found


def address(elements) -> str:
    """What the browser's address bar reads, or ""."""
    for e in elements or ():
        if e.get("role") == "field" and re.match(r"(?:address and search bar|search or enter address|barre d.adresse)", str(e.get("title") or ""), _I):
            return str(e.get("value") or "")
    return ""


def youtube_in_front(elements) -> bool:
    return bool(re.match(r"(?:https?://)?(?:www\.|m\.)?youtube\.com(?:/|$)", address(elements), _I))


def page_title(elements) -> str:
    return next((plain_name(str(e.get("title") or "")) for e in elements or () if e.get("role") == "document"), "")


def _words(text: str) -> list[str]:
    s = unicodedata.normalize("NFKD", text.casefold())
    words = re.findall(r"[^\W_]+", "".join(c for c in s if not unicodedata.combining(c)))
    return [w for w in words if w not in _SMALL] or words


def _same_word(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if len(a) < 4 or len(b) < 3:
        return 0.0
    if a.rstrip("s") == b.rstrip("s"):
        return 0.95
    pairs = (misheard.sound(a), misheard.sound(b)), (a, b)
    r = max(difflib.SequenceMatcher(None, *pair, autojunk=False).ratio() for pair in pairs)
    return 0.85 if r >= 0.86 else 0.0


def fit(what: str, name: str) -> float:
    """How well `name` is what was said: over _SURE, it is. A name with
    little else in it is better than one that only contains the words."""
    said, there = _words(what), _words(name)
    if not said or not there:
        return 0.0
    found = sum(max(_same_word(w, t) for t in there) for w in said) / len(said)
    together = " ".join(_words(what)), " ".join(there)
    return found + 0.25 * difflib.SequenceMatcher(None, *together, autojunk=False).ratio() if found >= _SURE else found


def pick(what: str, choices: list[Item]) -> list[Item]:
    """The item that was named, several when that is not clear, or none."""
    best: dict[str, tuple[float, Item]] = {}
    for item in choices:
        score = fit(what, item.name)
        key = " ".join(_words(item.name))
        if score >= _SURE and (key not in best or score > best[key][0]):
            best[key] = (score, item)
    ranked = sorted(best.values(), key=lambda pair: -pair[0])
    if not ranked:
        return []
    return [item for score, item in ranked if ranked[0][0] - score < _CLEAR]


# -------------------------------------------------------------------- doing it


def results_url(query: str) -> str:
    return "https://www.youtube.com/results?search_query=" + quote_plus(query[:150])


def ask_which(what: str, choices: list[Item], intro: str) -> Question:
    names = [re.sub(r"[\"“”«»]", "", item.name)[:90] for item in choices[:4]]
    listed = " ".join(f"{i}. {name}." for i, name in enumerate(names, 1))
    return Question(f"{intro} {listed} Which one? Say its number or “no”.", [(n, f"Click on “{n}”") for n in names])


async def look(session):
    try:
        return await session.ax_query() or []
    except (ValueError, TypeError):
        return []


async def click(session, brain, item: Item) -> None:
    x, y = item.x, item.y
    frame, seen = session.ring.newest(), session.ax_frame
    if frame and isinstance(seen, (list, tuple)) and len(seen) == 2 and all(seen):
        x, y = round(x * frame.width / seen[0]), round(y * frame.height / seen[1])
    await brain.raw([f"click {x} {y}"])


# The player's buttons, by their names on YouTube and most players.
BUTTONS = {
    "full screen": r"(?:enter )?full ?screen\b|plein [ée]cran\b",
    "exit full screen": r"(?:exit|leave) full ?screen\b|quitter le (?:mode )?plein [ée]cran\b",
    "skip ad": r"skip(?: (?:ads?|navigation ad))?$|passer(?: (?:l'annonce|les annonces))?$",
    "captions": r"(?:turn (?:on|off) )?(?:subtitles|captions|closed captions)\b|sous-titres\b",
    "theater": r"(?:theater|theatre|cinema) mode\b|default view\b|mode cinéma\b",
    # Under the video. Never a comment's: those say "this comment".
    "like": r"(?:i )?like this(?: video)?\b(?! comment)|j'aime cette vid[ée]o\b",
    "dislike": r"(?:i )?dislike this(?: video)?\b(?! comment)|je n'aime pas cette vid[ée]o\b",
    "subscribe": r"subscribe(?: to\b.*)?$|s'abonner(?: [àa]\b.*)?$",
    "share": r"share$|partager$",
}
# Not left to the planner: it opened another video for "like this video".
_ONLY_IN_SIGHT = {"like": "Like", "dislike": "Dislike", "subscribe": "Subscribe", "share": "Share"}
_SAID = {"full screen": "Full screen.", "exit full screen": "Out of full screen.", "skip ad": "Skipped the ad.", "captions": "Changed the subtitles.", "theater": "Changed the size of the player.", "like": "Pressed Like.", "dislike": "Pressed Dislike.", "subscribe": "Pressed Subscribe.", "share": "Here is Share."}  # fmt: skip


async def button(session, brain, what: str) -> str | None:
    """Press a player's button if the window in front has exactly one."""
    if what == "exit full screen":
        await brain.raw(["press escape"])
        return _SAID[what]
    elements = await look(session)
    if what == "smaller":
        return await smaller(session, brain, elements)
    there = [
        e
        for e in elements
        if e.get("role") == "button" and re.match(BUTTONS[what], str(e.get("title") or e.get("label") or "").strip(), _I)
        and all(isinstance(e.get(k), (int, float)) for k in "xywh")
        and e["w"] >= 4
    ]
    if len(there) != 1:
        if what in _ONLY_IN_SIGHT and (there or elements):
            raise InstantError(f"I see {'more than one' if there else 'no'} {_ONLY_IN_SIGHT[what]} button on screen. Scroll until it shows, then ask again.")
        return None
    e = there[0]
    await click(session, brain, Item("", "button", int(e["x"] + e["w"] / 2), int(e["y"] + e["h"] / 2)))
    return _SAID[what]


async def smaller(session, brain, elements) -> str:
    """"Minimize the video": out of full screen, where no address bar shows;
    on its page YouTube puts it in the corner (its key I)."""
    if youtube_in_front(elements) and re.search(r"/watch\b", address(elements)) and not session.state.get("ax_focus"):
        await brain.raw(["press i"])
        return "The video is in the corner."
    await brain.raw(["press escape"])
    return _SAID["exit full screen"]


async def seek(session, brain, seconds: int) -> str | None:
    """Jump in the YouTube video in front with its own keys: J and L go ten
    seconds back and forward. None: no such video, or a text box has the
    keyboard and would get the letters."""
    elements = await look(session)
    steps = max(1, round(abs(seconds) / 10))
    if not youtube_in_front(elements) or not re.search(r"/watch\b|/live/", address(elements)) or steps > 30 or session.state.get("ax_focus"):
        return None
    await brain.raw([f"press {'l' if seconds > 0 else 'j'}"] * steps)
    return f"{steps * 10} seconds {'ahead' if seconds > 0 else 'back'}."


_TOOLBAR = {
    "left": (r"back|pr[ée]c[ée]dente?|reculer(?: d'une page)?|page pr[ée]c[ée]dente", "There is no page to go back to."),
    "right": (r"forward|suivante?|avancer(?: d'une page)?|page suivante", "There is no page to go forward to."),
}


def history(keys) -> str | None:
    """"left" for Alt+Left, a browser's Back; "right" for Forward."""
    names = {"option": "alt"}
    held = {names.get(k, k) for k in keys}
    return next((way for way in _TOOLBAR if held == {"alt", way}), None)


async def go_through_history(session, brain, way: str) -> str | None:
    """Press the browser's own Back or Forward button. A window manager may
    own Alt+Left (GlazeWM goes to the window on the left with it), so "go
    back" left the page as it was and moved to another window. "" once done,
    what to say when it cannot, None when the button is not found."""
    name, nowhere = _TOOLBAR[way]
    there = [
        e
        for e in await look(session)
        if e.get("role") == "button"
        and re.fullmatch(name, re.sub(r"\s*\([^()]*\)$", "", str(e.get("title") or e.get("label") or "").strip()), _I)  # "Back (Alt + Left Arrow)"
        and all(isinstance(e.get(k), (int, float)) for k in "xywh")
    ]
    if not there:
        return None
    e = min(there, key=lambda e: (e["y"], e["x"]))  # the toolbar is above the page
    if e.get("enabled") is False:
        return nowhere
    await click(session, brain, Item("", "button", int(e["x"] + e["w"] / 2), int(e["y"] + e["h"] / 2)))
    return ""


_NTH = re.compile(
    r"(?:open|play|click(?: on)?|watch|start|launch|select|ouvre|lance|joue|mets|clique sur) (?:me )?(?:the |la |le )?"
    r"(?P<n>first|second|third|fourth|fifth|1st|2nd|3rd|4th|5th|top|premi[èe]re?|deuxi[èe]me|troisi[èe]me) (?:you ?tube )?(?:videos?|results?|one|songs?|vid[ée]o|r[ée]sultat)"
    r"(?: (?:on (?:the |this |my )?(?:page|screen|list|youtube)|here|there|(?:that )?you (?:see|find|can see|have)|(?:that )?i see|que tu (?:vois|trouves)|[àa] l'[ée]cran))?",
    _I,
)
_COUNT = {"first": 1, "1st": 1, "top": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5}


async def nth(session, brain, n: int) -> str | None:
    """The first, second... video YouTube shows."""
    elements = await look(session)
    if not youtube_in_front(elements):
        return None
    videos = list({" ".join(_words(i.name)): i for i in reversed(items(elements)) if i.role == "link" and i.video}.values())[::-1]
    if len(videos) < n:
        return None
    await click(session, brain, videos[n - 1])
    return f"Playing “{videos[n - 1].name}”."


# "Open xQc's video" (user, 2026-12-24): by who made it, not by its title.
_PLAY = r"(?:open|play|click(?: on)?|watch|start|launch|select|put(?: on)?|show(?: me)?|ouvre|lance|joue|mets|clique sur|regarde|montre(?:-moi)?)(?: me)?"
_WHICH = r"(?P<w{n}>latest|newest|last|most recent|first|top|next|oldest|most (?:viewed|watched|popular)|longest|shortest|derni[èe]re|premi[èe]re|plus (?:vue|r[ée]cente|longue|courte))"
_ITS_VIDEO = re.compile(
    rf"{_PLAY} (?:the |a |any |one of |la |une )?(?:{_WHICH.format(n=1)} )?(?:(?P<a>(?!it's|that's|what's|let's|today's)[\w .&-]{{2,40}}?)(?:'s|s') (?:{_WHICH.format(n=2)} )?(?:you ?tube )?(?:videos?|clips?|streams?)|(?:you ?tube )?(?:videos?|vid[ée]os?|clips?|one)(?: (?P<w3>la plus (?:vue|r[ée]cente|longue|courte)))? (?:of|by|from|made by|uploaded by|de|du) (?P<b>[\w .&-]{{2,40}}?))(?: (?:here|on (?:the |this )?(?:page|screen|you ?tube)))?",
    _I,
)
_BEST = re.compile(rf"{_PLAY} (?:the |la )?(?:(?:video|vid[ée]o|one|celle)(?: (?:with|that has|avec))? (?:the |la |le )?(?P<a>most views|fewest views|plus de vues)|(?P<b>most (?:viewed|watched|popular)|longest|shortest|newest|latest|most recent|oldest) (?:video|one|vid[ée]o)|(?:vid[ée]o |celle )?(?:la )?(?P<c>plus (?:vue|regard[ée]e|longue|courte|r[ée]cente|ancienne))(?: vid[ée]o)?)(?: (?:here|on (?:the |this )?(?:page|screen|list)))?", _I)


@dataclass
class Video:
    item: Item
    raw: str
    texts: list


def videos_in(elements) -> list[Video]:
    """The videos a page of YouTube shows, each with what stands beside it:
    who made it, how often it was seen, how old it is."""
    out: list[Video] = []
    for e in elements or ():
        name = " ".join(str(e.get("title") or e.get("label") or "").split())
        if not name:
            continue
        if e.get("role") == "link" and _LENGTH.search(name) and (found := items([e])):
            if out and out[-1].item.name == found[0].name:
                continue  # the picture and the title of one video
            out.append(Video(found[0], name, []))
        elif out and e.get("role") in ("link", "text", "button", "group") and len(out[-1].texts) < 12 and len(name) < 60 and not _LENGTH.search(name):
            out[-1].texts.append(name)
    return out


def _spelled(name: str) -> str:
    """"ExQC" and "xQc" are one name when said."""
    k = re.sub(r"[\W_]", "", "".join(c for c in unicodedata.normalize("NFKD", name.casefold()) if not unicodedata.combining(c)))
    return re.sub(r"^e?x|ex(?=q)", "x", re.sub(r"^mister", "mr", k)).replace("ck", "k").replace("ph", "f").replace("y", "i").replace("z", "s")


def by_whom(who: str, name: str) -> float:
    """How much a name on the page is who was said."""
    a, b = _spelled(who), _spelled(re.sub(r"^(?:go to channel|acc[ée]der [àa] la cha[iî]ne(?: de)?) ", "", name, flags=_I))
    if len(a) < 2 or not b:
        return 0.0
    if a == b:
        return 1.0
    whole = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
    return max(whole, 0.9 if len(a) >= 4 and (b.startswith(a) or a.startswith(b) and len(b) >= 4) else 0.0, 0.85 if len(name.split()) <= 4 and fit(who, name) >= 1 else 0.0)


def _seen(v: Video) -> float:
    for t in v.texts:
        if m := re.search(r"^([\d.,\u202f\xa0 ]+) ?(thousand|million|billion|mille|k|m|b|md)?\b(?: ?(?:de )?(?:views?|vues?))?$", t, _I):
            by = {"thousand": 1e3, "mille": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "billion": 1e9, "b": 1e9, "md": 1e9}.get((m[2] or "").casefold(), 1)
            digits = re.sub(r"[\s\u202f\xa0]", "", m[1])
            try:
                return float(digits.replace(",", ".") if by > 1 else re.sub(r"[.,]", "", digits)) * by
            except ValueError:
                continue
    return -1.0


_UNIT = {"s": 1, "m": 60, "h": 3600, "d": 86400, "j": 86400, "w": 604800, "mo": 2592000, "y": 31536000, "a": 31536000}


def _old(v: Video) -> float:
    """In seconds; -1 when it is not told."""
    for t in v.texts:
        if m := re.search(r"(\d+) ?(seconds?|minutes?|min|hours?|heures?|h|days?|jours?|d|j|weeks?|semaines?|w|sem|months?|mois|mo|years?|ans?|y)\b(?: ago)?$", t, _I):
            if re.search(r"ago|il y a", t, _I):
                u = m[2].casefold()
                return int(m[1]) * _UNIT["mo" if u.startswith("mo") else "w" if u.startswith(("w", "sem")) else "y" if u.startswith(("y", "an")) else u[0]]
    return -1.0


def _long(v: Video) -> float:
    total = 0
    for n, u in re.findall(r"(\d+)\s+(h|m|s)\w*", _LENGTH.search(v.raw)[0], _I):
        total += int(n) * _UNIT[u.casefold()]
    return total


def _best(videos: list[Video], which: str) -> Video | None:
    """Of several, the one that is meant by "the newest", "the most viewed"."""
    if not videos or not which or re.match(r"first|top|premi|next", which, _I):
        return videos[0] if videos else None
    if re.search(r"view|watch|popular|vue|regard", which, _I):
        known = [v for v in videos if _seen(v) >= 0]
        return (min if re.match("fewest", which, _I) else max)(known, key=_seen, default=None)
    if re.search(r"long|short|court", which, _I):
        return (max if re.search("long", which, _I) else min)(videos, key=_long)
    known = [v for v in videos if _old(v) >= 0]
    return (max if re.search(r"old|ancien", which, _I) else min)(known, key=_old, default=videos[0])


def made_by(text: str) -> tuple[str, str, bool] | None:
    """("xQc", "latest", True) of "open xQc's latest video"; ("", "most viewed", False)
    without a name. The last one: it can only be a name ("the video of the cat" is not sure)."""
    said = _LEAD.sub("", " ".join(text.replace("’", "'").split())).strip(" .!?")
    if m := _BEST.fullmatch(said):
        return "", (m["a"] or m["b"] or m["c"]), False
    if m := _ITS_VIDEO.fullmatch(said):
        who = re.sub(r"^(?:the|la|le|les) ", "", (m["a"] or m["b"]).strip(), flags=_I)
        if not re.fullmatch(r"(?:this|that|the|it|him|her|them|his|my|same|a|an|you ?tube|cats?|dogs?|music)(?: .*)?", who, _I):
            sure = bool(m["a"]) or bool(re.search(r" (?:by|from) ", said, _I))
            if not sure and re.search(r"\b(?:videos|vid[ée]os|clips|a video|une vid[ée]o)\b", said, _I):
                return None  # "videos of Lyon": what they are about
            return who, (m["w1"] or m["w2"] or m["w3"] or ""), sure
    return None


async def its_video(session, brain, who: str, which: str, sure: bool = True) -> str | None:
    """A video by who made it: on this page, else among what YouTube finds."""
    elements = await look(session)
    here = youtube_in_front(elements)
    if not who and not here:
        return None

    def of(elements) -> list[Video]:
        return [v for v in videos_in(elements) if not who or any(by_whom(who, t) >= 0.8 for t in v.texts)]

    found = _best(of(elements), which) if here else None
    if found is None:
        if not sure:
            return None
        await brain.raw([f'open "{results_url(who)}"'])
        if failed(brain):
            return ""
        until = time.monotonic() + 8
        while found is None and time.monotonic() < until and not session.stopping:
            await asyncio.sleep(0.3)
            now = await look(session)
            if "youtube.com/results" in address(now) and videos_in(now):
                found = _best(of(now), which)
                if found is None and time.monotonic() > until - 4:
                    break
        if found is None:
            return f"Here is what YouTube has for “{who}”. I don't see a video of theirs."
    await click(session, brain, found.item)
    name = max((re.sub(r"^(?:go to channel|acc[ée]der [àa] la cha[iî]ne(?: de)?) ", "", t, flags=_I) for t in found.texts), key=lambda t: by_whom(who, t), default="") if who else ""
    return f"Playing “{found.item.name}”{f' by {name}' if name else ''}."


_ITS_CHANNEL = re.compile(r"(?:open|go (?:to|on)|show(?: me)?|visit|see|find|take me to|ouvre|va sur|montre(?:-moi)?) (?:the )?(?:(?P<a>(?!it's|that's|what's|discord)[\w .&-]{2,40}?)(?:'s|s') (?:you ?tube )?(?:channel|page)|(?:you ?tube )?(?:channel (?:of |called |named )?|(?:la )?cha[iî]ne (?:de |d')?)(?P<b>[\w .&-]{2,40}?))(?: on you ?tube| sur you ?tube)?", _I)


def channel_of(text: str) -> str:
    """"MrBeast" of "open MrBeast's channel"."""
    m = _ITS_CHANNEL.fullmatch(_LEAD.sub("", " ".join(text.replace("’", "'").split())).strip(" .!?"))
    who = (m["a"] or m["b"] or "").strip() if m else ""
    return "" if re.fullmatch(r"(?:this|that|the|it|him|her|them|his|my|tab|window|video|cette|ma|sa)(?: .*)?", who, _I) else who


async def its_channel(session, brain, who: str) -> str:
    """Somebody's channel: from this page, else from YouTube's list of channels."""

    def there(elements) -> Item | None:
        links = [(max(by_whom(who, i.name), by_whom(who, re.split(r" (?=@|•|[\d.,]+ ?[KM]?\b)| (?:verified|valid[ée])", i.name, flags=_I)[0])), i) for i in items(elements) if i.role == "link" and not i.video]
        score, best = max(links, key=lambda s: s[0], default=(0, None))
        return best if score >= 0.8 else None

    elements = await look(session)
    found = there(elements) if youtube_in_front(elements) else None
    if found is None:
        await brain.raw([f'open "{results_url(who)}&sp=EgIQAg%253D%253D"'])  # only channels
        if failed(brain):
            return ""
        until = time.monotonic() + 7
        while found is None and time.monotonic() < until and not session.stopping:
            await asyncio.sleep(0.3)
            now = await look(session)
            if "youtube.com/results" in address(now):
                found = there(now)
        if found is None:
            return f"Here are the channels YouTube has for “{who}”."
    await click(session, brain, found)
    return f"Here is the channel of {who}."


def _risky(item: Item) -> bool:
    """A link like "Delete" or "Buy now", not a title that has such a word."""
    return item.role == "link" and not item.video and len(item.name.split()) <= 4 and bool(cues.RISKY.search(item.name))


async def on_screen(session, brain, wanted: Wanted) -> str | None:
    """Click what was named if the window in front shows it. Returns what to
    say, or None when it is not there. Raises a Question between several."""
    elements = await look(session)
    if elements and not items(elements):
        await asyncio.sleep(0.6)  # a browser starts to list its page when first asked
        elements = await look(session)
    choices = items(elements)
    if wanted.verb == "go":
        choices = [i for i in choices if i.role == "tab"]
    here = page_title(elements)
    if here and wanted.verb != "click" and fit(wanted.what, here) >= _SURE and "results?" not in address(elements):
        rivals = pick(wanted.what, choices)
        if not rivals or any(_words(i.name) == _words(here) for i in rivals):
            return f"“{here}” is already in front of you."
    found = [i for i in pick(wanted.what, choices)]
    if not found or any(_risky(i) for i in found):
        return None
    if len(found) > 1:
        raise ask_which(wanted.what, found, f"I see several that could be “{wanted.what}”.")
    await click(session, brain, found[0])
    return f"{'Went to the tab' if found[0].role == 'tab' else 'Opened'} “{found[0].name}”."


async def on_youtube(session, brain, wanted: Wanted, wait: float = 10.0) -> str:
    """Search YouTube and open the first video that is what was said."""
    await brain.raw([f'open "{results_url(wanted.query or wanted.what)}"'])
    if failed(brain):
        return ""
    if wanted.verb == "search":
        return f"Here is what YouTube has for “{wanted.query or wanted.what}”."
    until, videos, since = time.monotonic() + wait, [], None
    while time.monotonic() < until and not session.stopping:
        await asyncio.sleep(0.4)
        elements = await look(session)
        if "youtube.com/results" not in address(elements):
            continue
        links = [i for i in items(elements) if i.role == "link"]
        videos = [i for i in links if i.video]
        found = next((i for i in videos if fit(wanted.what, i.name) >= _SURE), None)
        if found:
            await click(session, brain, found)
            return f"Playing “{found.name}”."
        if videos:
            since = since or time.monotonic()
            if time.monotonic() - since > 2.0:
                break  # the results are there, and it is not one of them
    unique = list({" ".join(_words(v.name)): v for v in videos}.values())
    if not unique:
        return f"I searched YouTube for “{wanted.query or wanted.what}”, but I can't read the results. Tell me which one to open."
    raise ask_which(wanted.what, unique[:3], f"I'm not sure which video is “{wanted.what}”.")


def failed(brain) -> bool:
    return any(t.extra.get("error") or t.extra.get("verdict") == "deny" for t in brain.timings)


async def run(session, brain, text: str) -> str | None:
    """Do it, and return what to say; None: the planner has to look."""
    if n := _nth(text):
        return await nth(session, brain, n)
    if who := channel_of(text):
        return await its_channel(session, brain, who)
    if (by := made_by(text)) is not None and (note := await its_video(session, brain, *by)) is not None:
        return note
    wanted = parse(text)
    if wanted is None:
        return None
    if not wanted.new_tab and wanted.verb != "search":
        if note := await on_screen(session, brain, wanted):
            return note
    if not wanted.media:
        return None
    if not wanted.sure and not youtube_in_front(await look(session)):
        name = re.sub(r"[\"“”«»]", "", wanted.what)
        raise Question(f"Do you want me to look for “{name}” on YouTube? Say yes or no.", [("", f"Play “{name}” on YouTube")])
    return await on_youtube(session, brain, wanted)


def _nth(text: str) -> int:
    m = _NTH.fullmatch(_LEAD.sub("", " ".join(text.split())).strip(" .!?"))
    if m is None:
        return 0
    return _COUNT.get(m["n"].lower()) or {"pre": 1, "deu": 2, "tro": 3}[m["n"].lower()[:3]]


def guesses(text: str) -> bool:
    """Words after "open" that may be a title, or two requests in one."""
    return (wanted := parse(text)) is not None and not wanted.sure and not wanted.media


def plays(text: str) -> bool:
    """A song or a video, which no app is called."""
    return bool(_nth(text)) or made_by(text) is not None or bool(channel_of(text)) or (wanted := parse(text)) is not None and wanted.media


# "Mets Lyon comme ville": a form's field, not a video.
_AS_FIELD = re.compile(r"^\W*mets?\b.+\b(?:comme|dans|en) (?:le |la |l')?(?:champ|case|ville|(?:pr[ée])?nom|e-?mail|courriel|adresse|pays|titre|sujet|objet|t[ée]l[ée]phone|num[ée]ro|code|date|message|description|recherche|panier)\b", _I)


# "Ouvre Brave et va sur YouTube" looked for a video called "Brave et va".
_TWO = re.compile(r"\b(?:et|puis|and|then) (?:va|vas|ferme|ouvre|lance|go|open|close|launch) (?:sur|dans|to|on)\b", _I)


def request(text: str) -> Intent | None:
    """The request as an intent, when it names something to find. "Play Outer
    Wilds" is an installed game."""
    if _nth(text) or made_by(text) is not None or channel_of(text):
        return Intent("find", text=text)
    wanted = parse(text)
    if wanted is None or _AS_FIELD.search(text) or _TWO.search(text):
        return None
    if not wanted.sure and (app := misheard.app_called(wanted.what)):
        return Intent("open", text=app)
    return Intent("find", text=text)
