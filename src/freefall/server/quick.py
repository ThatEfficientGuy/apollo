"""What needs no model at all, however it was said or misheard: the video in
front, a workspace, a search on the internet.

"Go on workstation three" ... "Four." ... "I want you to go on workstation
for" was answered three times with "tell me once more what to do" (user
report)."""

from __future__ import annotations

import re
import time
from dataclasses import replace

from ..instant import Intent
from . import video

_I = re.I
_NUMBERS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine".split())} | {w: str(i) for i, w in enumerate("zéro un deux trois quatre cinq six sept huit neuf".split())}
_HEARD = {"to": "2", "too": "2", "for": "4", "fore": "4", "ate": "8", "won": "1", "tree": "3", "free": "3", "sex": "6", "sick": "6", "hive": "5", "fife": "5", "tow": "2", "tu": "2", "wan": "1", "once": "1"}
_N = "[0-9]|" + "|".join(sorted({*_NUMBERS, *_HEARD}, key=len, reverse=True))
_SURE_N = "[0-9]|" + "|".join(sorted(_NUMBERS, key=len, reverse=True))
_PLACE = r"(?:work ?(?:space|station|spaces|stations|shop)|espace(?: de travail)?|bureau virtuel)"
_TO_SPACE = re.compile(rf"\b{_PLACE}[\s,]*(?:number |num[ée]ro |n° ?)?(?P<n>{_N})[\s.!?]*$", _I)
_MOVES = re.compile(r"\b(?:put|move|send|bring|take|place|throw|open|launch|start|mets|d[ée]place|envoie|ouvre|what|which|how|who|when|why|don't|not|never|quel\w*|combien)\b", _I)
_ALT = re.compile(rf"\balt(?:ernate)?\b[\s,+]*(?:and |plus |then |key )?(?:press(?:ing)? |hit |number )?(?P<n>{_N})[\s.!?]*$", _I)
_ONLY_N = re.compile(rf"^\W*(?:(?:and|then|now|okay|ok|so|no|number|go|to|on|et|puis)[\s,]+)*(?P<n>{_SURE_N})(?:[\s,]+(?:please|now|then|again|instead))*\W*$", _I)

_LEAD = r"(?:(?:okay|ok|so|please|alright|all right|now|just|then|and|but|no|yes|hey|well|can you|could you|would you|will you|i want you to|i need you to|i(?:'d| would) like you to|go ahead and|let's|bon|alors|tu peux|peux[- ]tu|je veux que tu)[\s,.]+)*"
_WEB = r"(?:(?:in|on|with|using|sur|dans|avec|from|via)\s+)?(?:(?:the|my|a|new|le|mon)\s+)*(?:brave(?: browser| search)?|google|chrome|internet|web|browser|net|navigateur|new tab|online|en ligne)"
_RESEARCH = re.compile(
    rf"^{_LEAD}(?:do (?:some |a )?(?:quick )?research(?:es)?|research|make (?:some |a )?research(?:es)?|google|(?:search|look) (?:the (?:web|internet)|online|{_WEB})|(?:fais|fait) (?:une |des )?recherches?|recherche[rz]?|renseigne[- ]toi)"
    rf"(?:\s+(?:up|for|about|on|at|into|of|regarding|sur|[àa] propos (?:de|du)|pour)\b)*[\s,:]+(?P<q>.+?)[\s.!?]*$",
    _I,
)
_ON_WEB = re.compile(rf"^{_LEAD}(?:search|look|find|check|cherche[rz]?|trouve[rz]?)(?: me| up| for| out)*[\s,]+(?P<q>.+?)[\s,]+(?:in|on|with|using|sur|dans|avec|online|en ligne)\b(?<=.) ?(?:the |my |le |mon )?(?:brave(?: browser| search)?|google|chrome|internet|web|browser|net|navigateur)?[\s.!?]*$", _I)
_TAIL_WEB = re.compile(rf"[\s,]+{_WEB}[\s.!?]*$", _I)
_DOCS = re.compile(r"\b(?:manual|docs?|documentation|manuel)\b", _I)
_NO_QUERY = re.compile(r"^(?:it|this|that|something|anything|[çc]a|on|in|for|about|the|a)$", _I)


def _digit(word: str) -> str:
    word = word.casefold()
    return word if word.isdigit() else _NUMBERS.get(word) or _HEARD[word]


def workspace(text: str, before: Intent | None, since: float) -> Intent | None:
    said = " ".join(text.replace("’", "'").split())
    m = _TO_SPACE.search(said)
    asked = m and re.search(r"\b(?:go|switch|be|get|take me|bring me|va|aille|passe) (?:on|to|in|onto|into|back to|sur|dans|[àa]|au) (?:the |my |l')?$", said[: m.start()], _I)
    if m and (asked or not _MOVES.search(said[: m.start()])) and len(said.split()) <= 22:
        return Intent("workspace", text=_digit(m["n"]))
    if (m := _ALT.search(said)) and not _MOVES.search(said[: m.start()]) and len(said.split()) <= 9:
        return Intent("workspace", text=_digit(m["n"]))
    if before is not None and before.kind in ("workspace", "unclear_workspace") and since < 60 and (m := _ONLY_N.match(said)):
        return Intent("workspace", text=_digit(m["n"]))
    return None


_CONTINUE = re.compile(rf"^{_LEAD}(?:(?:continue|go on|keep going|again|once more|one more(?: time)?|more|further|next|encore(?: une fois)?|continue[rz]?|vas[- ]y)(?: (?:please|down|up|scrolling|s'il te pla[iî]t|stp))*)[\s.!?]*$", _I)
_NON_STOP = re.compile(rf"^{_LEAD}(?:(?:keep|continue|start|go on) scrolling|scroll (?:non[- ]?stop|slowly|continuously|automatically|by yourself|until i (?:say|tell you)(?: to)? stop)|auto ?scroll|continue (?:de|[àa]) (?:d[ée]filer|descendre|scroller)|d[ée]file (?:tout seul|en continu|lentement))(?P<up> up(?:wards?)?| vers le haut)?(?: down| slowly| please| until i (?:say|tell you)(?: to)? stop| jusqu'[àa] ce que je dise stop)*[\s.!?]*$", _I)


def goes_on(text: str, before: Intent | None, since: float) -> Intent | None:
    """"Continue" after "scroll down" is one more scroll. It scrolled on until
    "stop" (user's log, 2026-12-23): that is "keep scrolling"."""
    said = " ".join(text.replace("’", "'").split())
    if m := _NON_STOP.match(said):
        return Intent("keep_scrolling", text="up" if m["up"] else "down")
    if before is not None and before.kind in ("scroll", "repeat", "keep_scrolling") and since < 120 and _CONTINUE.match(said):
        if before.kind == "keep_scrolling":
            return Intent("scroll", dy=(-1 if before.text == "up" else 1) * 360)
        return replace(before, kind="scroll") if before.kind == "scroll" else before
    return None


def query(text: str) -> str:
    """What to look up on the internet, "" when it is not asked for."""
    said = " ".join(text.replace("’", "'").split())
    if _DOCS.search(said) and re.search(r"\b(?:blender|python)\b", said, _I):
        return ""
    m = _RESEARCH.match(said)
    if m is None and (m := _ON_WEB.match(said)) is not None and not re.search(r"(?:brave|google|chrome|internet|web|browser|net|online|en ligne|navigateur)[\s.!?]*$", said, _I):
        m = None
    if m is None:
        return ""
    q = _TAIL_WEB.sub("", " " + m["q"]).strip(" .,!?\"'“”")
    q = re.sub(r"^(?:for|about|on|at|sur|the internet for|internet for)\s+", "", q, flags=_I)
    q = re.sub(r"^(?:an?|some|une?|des) (?=\S)", "", q, flags=_I)
    return "" if _NO_QUERY.match(q) or len(q) < 2 or re.search(r"\b(?:and|then|et|puis) (?:open|click|play|tell|read|close|ouvre|clique|lis)\b", q, _I) else q[:180]


def read(session, text: str) -> Intent | None:
    """The request as something done at once, or None."""
    from .everyday import google

    at, before = getattr(session, "last_direct", (float("-inf"), None))
    since = time.monotonic() - at
    wish = video.wanted(text) or (video.complains(text, before_wish) if (before_wish := getattr(session, "last_wish", None)) is not None and since < 180 else None)
    if wish is not None:
        return Intent("video", text=text, keys=tuple(k for k, on in (("stop", wish.stop), ("sound", wish.sound), ("again", wish.again), ("turn", wish.turn)) if on))
    if (found := workspace(text, before, since)) is not None:
        return found
    if (found := goes_on(text, before, since)) is not None:
        return found
    if q := query(text):
        return Intent("open", text=google(q), keys=("results", q))
    return None


_EXPLICIT = re.compile(r"\b(?:google|internet|web|online|brave|chrome|browser|navigateur|weather|forecast|m[ée]t[ée]o|news|you ?tube)\b", _I)
_SEARCHES = re.compile(rf"^{_LEAD}(?:search|look up|cherche|recherche)\b", _I)


def unsure(session, intent: Intent, text: str) -> bool:
    """A shortcut that only guessed what a name is: with the screen in front
    of it the pilot knows better. "How much is my Netflix bill", with the bill
    on the screen, was looked up on Google."""
    from . import misheard, onscreen
    from ..instant import is_browser

    if intent.kind == "open":
        name = intent.text
        if name.startswith("https://www.google.com/search") and intent.keys[:1] != ("results",):
            return not _EXPLICIT.search(text) and not (_SEARCHES.match(text.strip()) and is_browser(session.front_app()))
        if name.startswith(("http://", "https://")):
            return False
        known = name in ("Brave", "ChatGPT", "Calculator") or misheard.app_called(name) or misheard.learned(session.cfg).get(misheard._key(name)) or name.casefold() in misheard.SITES or name.casefold() in misheard._FOLDERS
        return not known and not misheard.alike(name)
    if intent.kind == "search":
        return False
    if intent.kind == "find":
        return not onscreen._ON_YOUTUBE.search(" " + text)
    if intent.kind == "steam_page":
        return bool(intent.keys) and "steam" not in str(session.front_app() or "").casefold()
    return intent.kind == "pc" and intent.text == "playing" and not re.search(r"\b(?:song|music|musique|chanson|track)\b", text, _I)


def wish_of(intent: Intent) -> video.Wish:
    return video.Wish("stop" in intent.keys, "sound" in intent.keys, "again" in intent.keys, "turn" in intent.keys)


# Words, not an act: these answers are long, or made up on purpose.
_TELLS = re.compile(r"\b(?:stor(?:y|ies)|poems?|jokes?|histoires?|blagues?|po[èe]mes?|sing|chante|rap)\b", _I)
_DRAWS = re.compile(r"\b(?:draw|sketch|paint|sculpt|model|dessine|peins|trace)\b", _I)
_CANVAS = re.compile(r"blender|paint|photoshop|krita|gimp|illustrator|figma|freecad|fusion|zbrush|maya|unity|godot|unreal", _I)


def tells(text: str) -> bool:
    return bool(_TELLS.search(text))


_VISUAL = re.compile(
    r"\b(?:pictures?|photos?|images?|drawings?|paintings?|girls?|boys?|man|woman|guy|person|people|face|animals?|cat|dog|colou?rs?|look(?:s)? like|wearing|logo|icon|character|skin|landscape|wallpaper|meme"
    r"|photo|dessin|fille|gar[çc]on|homme|femme|personne|visage|animal|chat|chien|couleurs?|ressemble|porte|personnage|fond d'[ée]cran)\b",
    _I,
)


def visual(text: str) -> bool:
    """Asked about something that has no letters."""
    return bool(_VISUAL.search(text))


def on_a_canvas(text: str, app: str | None) -> bool:
    """Drawing on a picture or in a 3D scene: only the planner that looks at
    the picture can do that. All else goes to who reads the screen: in Godot,
    FreeCAD and Paint every sentence without “open” or “click” went to the
    planner, took 9 to 78 s, and got invented stories for an answer (the
    user's test, 2026-12-23)."""
    return bool(_DRAWS.search(text) and _CANVAS.search((app or "") + " " + text))
