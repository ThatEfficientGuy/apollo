"""Explicit Windows desktop requests. GlazeWM, or Windows itself where it does
not run (desktop.py), receives only validated IDs and fixed verbs."""

import asyncio
import contextlib
import difflib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

from .. import instant
from ..instant import InstantError, Intent
from . import answers, desktop, everyday, games, here, misheard, pc
from .questions import Question, Unsaved

KINDS = {
    "close_app",
    "close_window",
    "chosen",
    "answered",
    "ask",
    "unclear_channel",
    "workspace",
    "move_blender",
    "move_window",
    "open_blender",
    "unclear_workspace",
    "control",
    "arrange",
    "game",
    "steam_page",
    "pc",
}
# About the app itself: it does these, no input is sent to the computer.
ABOUT_FREEFALL = {"listen_on", "listen_off", "quit_app", "close_companion", "sleep", "wake"}
_ITSELF = r"(?:yourself|(?:(?:the|this) app )?(?:free ?fall|apollon?)|toi)"
_ABOUT = (
    # Asleep, Listen hears only its wake words (listening.py).
    (
        "sleep",
        r"(?:you can )?(?:go (?:back )?to sleep|sleep|fall asleep|take a nap|stop listening(?: to me)? (?:until|till) i (?:wake you(?: up)?|call you|say so|tell you(?: to)?)"
        r"|shut up|be quiet|(?:be )?silen(?:t|ce)|hush|tais[- ]toi|chut|(?:arr[êe]te|cesse) (?:de m')?[ée]couter|(?:re)?dors|(?:va|vas) dormir|(?:r)?endors[- ]toi)(?: now| (?:until|till) i wake you(?: up)?| maintenant)?",
    ),
    ("wake", r"(?:hey |it's time to |you can )?(?:wake up|wake up now|wake yourself up|wakey wakey|r[ée]veille[- ]toi|debout)(?: now| again)?"),
    ("listen_on", r"(?:turn on|switch on|enable|start|activate|active) (?:the )?listen(?:ing)?(?: mode)?|turn (?:the )?listen(?:ing)?(?: mode)? on"),
    ("listen_off", r"(?:turn off|switch off|disable|stop|deactivate) (?:the )?listen(?:ing)?(?: mode)?|turn (?:the )?listen(?:ing)?(?: mode)? off"),
    # The cursor and Listen go; the window stays, to start again from.
    ("close_companion", r"(?:you can )?(?:close|hide|dismiss|shut) (?:yourself|free ?fall|apollon?|toi|the companion|the cloud|your cloud)(?: (?:now|please|down|away|up|off))*|(?:go away|disappear|get lost|hide|get out of (?:the|my) way)|leave me alone|disparais|ferme[- ]toi|cache[- ]toi|va[- ]t'en"),
    ("quit_app", rf"(?:close|quit|exit|shut down|ferme|quitte) {_ITSELF}(?: (?:completely|entirely|fully|for good|compl[èe]tement))?|(?:close|quit|exit|ferme|quitte) (?:the )?(?:whole |entire )?(?:free ?fall|apollon?) (?:app|application|program|window)|(?:close|quit) everything (?:of|about) (?:free ?fall|apollon?)"),
)
# "Write hello world in Notepad": the words themselves, nothing to compose.
_WRITE_IN = re.compile(r"(?:type|write|put)\s+(.+?)\s+(?:in|into|inside|on)\s+(?:the\s+|my\s+)?(?:notepad|note pad)", re.I)
_COMPOSE = re.compile(
    r"\b(?:stor(?:y|ies)|poems?|letters?|e?-?mails?|essays?|songs?|lyrics|jokes?|summar(?:y|ies)|lists?|recipes?|code|scripts?|program"
    r"|texts?|paragraphs?|sentences?|words|notes?|something|anything|stuff|it|more|about|translation|reply|answer|date|time|what|how)\b",
    re.I,
)
_PREFIX = re.compile(
    r"^(?:(?:okay|ok|so|please|alright|all right|alr|um|uh|hmm|now|just|no|nope|well|but|actually|non|mais|hey freefall|hey apollo|freefall|apollo|can you|could you"
    r"|would you|will you|i want you to|i need you to|i(?:'d| would) like you to|go ahead and"
    r"|euh|bon|alors|donc|s'il te pla[iî]t|peux[- ]tu|tu peux|est[- ]ce que tu peux|je veux que tu"
    r"|j'aimerais que tu) )+"
)
_OPEN_ONE = re.compile(r"(?:open|launch|start|go (?:back )?(?:to|on)|switch (?:back )?to|bring up|focus(?: on)?|ouvre[sz]?|lance[sz]?|va sur) (?:up )?(?:the |my |le |la )?(.+?)(?: (?:app|website|site))?")
_LEAD_IN = re.compile(r"^(?:okay|ok|so|please|now|just|hey|freefall|apollo|can you|could you|i want you to|go ahead and)[\s,]+", re.I)
_NUMBERS = "zero one two three four five six seven eight nine".split()
# What speech recognition writes for a number at the end of a workspace
# request. Only ever read after a workspace word, never in free text.
_HEARD_AS = {"to": "2", "too": "2", "for": "4", "fore": "4", "ate": "8", "won": "1"} | {
    w: str(i) for i, w in enumerate("zéro un deux trois quatre cinq six sept huit neuf".split())
}
# Near misses that are asked about, never acted on.
_MAYBE = {"file": "5", "fife": "5", "hive": "5", "fire": "5", "tree": "3", "free": "3", "sex": "6", "sick": "6"}
_NUMBER = "([0-9]|" + "|".join([*_NUMBERS, *_HEARD_AS]) + ")"
_PLACE = r"(?:work ?spaces?|work ?stations?|desktop|espace(?: de travail)?|bureau)"
_SPACE = rf"(?:alt (?:plus |press )?|alt\+|{_PLACE} (?:number |num[eé]ro )?){_NUMBER}"
_GO = (
    r"(?:go (?:in|on|to|an|into)|switch to|move to|focus|press|take me to|bring me to"
    r"|va(?:s)? (?:sur|dans|[aà]|au)|passe (?:sur|[aà]|au)|mets[- ]toi sur|(?:retourne|reviens) sur)"
)
_APP = re.compile(
    r"(?:go (?:to|on|in)|switch to|bring up|focus|open|launch|start) (?:the )?"
    r"(brave(?: browser)?|chat ?g ?p ?t|chat ?gt)(?: the)?(?: (?:app|application|window))?"
)
_FOCUS = re.compile(rf"(?:{_GO} (?:the |my |l'|le )?(?:window )?)?{_SPACE}")
_UNCLEAR = re.compile(rf"(?!press){_GO} (?:the |my |l'|le )?(?:window )?(?:{_PLACE}|alt)(?:\b|\+)(?!.* (?:and|then|et) )(.*)")
_CLOSE = re.compile(r"(?:close|quit|exit|shut|ferme[rsz]?|quitte[rsz]?)(?: down| out of| out)? (.+)")
_FRONT = {
    "it", "this", "that", "window", "this window", "that window", "the window", "this app", "current window",
    "the current window", "the window in front", "ça", "la fenêtre", "cette fenêtre", "this program", "this application",
    "the app", "current app", "the current app", "this software", "this thing", "cette application", "ce programme",
}  # fmt: skip
_EXCEPT = re.compile(r"(?:everything|all(?: of)?(?: the| my)?(?: other)?(?: windows| apps)?|every window|tout|toutes les fenêtres) (?:except|but|besides|apart from|other than|sauf|à part)(?: for)? (.+)")
_GAME = re.compile(rf"(?:(?:the|this|that|my|current|le|la|ce|mon) )*{games.GAME}(?: window)?")
# "Minimize Brave": looked for with the mouse, it took 35 seconds (user report).
_ARRANGE = (
    ("minimize", r"(?:minimi[sz]e|r[ée]dui[st]|r[ée]duire)", True),
    ("maximize", r"(?:maximi[sz]e|agrandi[st]?)", True),
    ("minimize", r"(?:hide|put away|cache)", False),
    ("focus", r"(?:restore|un-?minimi[sz]e|bring back|show me|show|go (?:back )?to|switch (?:back )?to|focus(?: on)?|bring up|return to|affiche|retourne (?:sur|[àa])|reviens (?:sur|[àa]))", False),
)
_NEW_TAB = re.compile(
    r"(?:open |make |create |start |give me |go to |ouvre |ouvrir )?(?:up )?(?:a |an |another |one more |un |le )?(?:brand )?(?:(?:new|empty|blank|nouvel) (?:(?:brave|chrome|browser|web|internet|google) )?(?:tab|onglet)|(?:brave|chrome|browser) (?:new )?tab)"
    r"(?: (?:in|on|with|dans|sur) (?:the |my |le |mon )?(?:brave|chrome|browser|navigateur|edge|firefox))?"
)
_NEW_TABS = re.compile(r"(?:open|make|create|give me|ouvre) (2|3|4|5|two|three|four|five) (?:more |other )?(?:new |empty )?(?:brave |browser )?tabs")
_CLOSE_TAB = re.compile(r"(?:close|ferme) (?:the |my |this |that |l'onglet )?(?P<name>(?!(?:de|this|that|the|my|it|other|last|first|next|previous|new|current|left|right|second|third)\b)[\w .'-]{3,40}?) tab")
_SIDE = re.compile(r"(?:put|move|snap|place|mets|d[ée]place) (?P<name>.+?) (?:on|to|at|[àa]) (?:the |my |la )?(?P<side>left|right|gauche|droite)(?: (?:side|half))?(?: of (?:the |my )?screen)?")
_PLAY_GAME = re.compile(rf"(?:open|launch|start|run|play|boot(?: up)?|ouvre|lance|d[ée]marre|joue [àa]) (?:up )?(?:the |my |le |la )?(?:{games.GAME} )?(?P<name>.+?)(?: {games.GAME})?(?: (?:on|in|from|with|sur|dans) steam)?")
_EVERYTHING = re.compile(
    r"everything|(?:all|every)(?: of)?(?: the| my)?(?: open)? (?:windows?|apps?|applications?|programs?)"
    r"|tout|toutes les (?:fenêtres|applications)"
)
# Parts of a window, documents and the computer itself: not a window to close.
_NOT_A_WINDOW = re.compile(
    r"\b(?:tabs?|onglets?|menus?|dialogs?|pop ?ups?|panels?|sidebars?|toolbars?|bars?|files?(?! explorer)|documents? \w+"
    r"|projects?|notifications?|messages?|ads?|full ?screen|computer|pc|laptop|ordinateur|session|account|door|eyes"
    r"|chats?(?! ?g)|your|conversations?|videos?|page|website|site)\b"
)
_MOVE = re.compile(rf"(?:move|put|take) (?:the )?blender(?: window)?(?: and put it)? (?:on|to|into) {_SPACE}")
_MOVE_ANY = re.compile(rf"(?:move|put|send|take|bring|d[ée]place|mets) (?:the |my |la |le )?(.+?)(?: window| app)? (?:on|to|into|in|onto|sur|dans|vers|au) (?:the |l')?{_SPACE}")
_OPEN = re.compile(rf"(?:go (?:in|on|to)|switch to) {_SPACE} (?:and |then )open blender")


_FOR_NOW = r"(?:for (?:now|today|tonight|the moment|the time being|an? (?:\w+ )?(?:moment|bit|while|minute|second|sec|hour))|pour (?:l'instant|le moment|aujourd'hui|ce soir)|now|then|maintenant|alors|thanks|thank you|merci|apollo|apollon|freefall)"
_WELL = rf"(?:okay|ok|alright|all right|great|perfect|good job|good night|goodnight|good|nice|cool|well done|thanks|thank you(?: (?:very|so) much)?|(?:that's|that is|that was|that'll be) (?:all|it|good|enough|great|perfect)|i'm (?:done|good|finished)|we're done|bon|parfait|merci(?: beaucoup)?|bonne nuit|c'est (?:tout|bon|fini)|voil[àa]|and|so|but|et|{_FOR_NOW})"


def about_itself(phrase):
    """Sleep, wake, leave: whatever is said around it. "For now, close
    yourself" closed the program in front, Claude (user's log, 2026-12-23)."""
    while True:
        for kind, regex in _ABOUT:
            if re.fullmatch(regex, phrase):
                return kind
        bare = re.sub(rf"^{_WELL}[ .;:!]+(?=\S)|(?<=\S)[ .;:!]+{_FOR_NOW}$", "", phrase)
        if bare == phrase:
            return None
        phrase = _PREFIX.sub("", bare)


def match(text):
    if len(text) > 256 or "\n" in text:
        prefix = _PREFIX.sub("", " ".join(text.lower().replace(",", " ").split()))
        reply = answers.match(prefix[:1000])
        if reply:
            return reply
        return None
    phrase = " ".join(text.lower().replace(",", " ").replace("’", "'").rstrip(".!? ").split())
    phrase = re.sub(r"(?: (?:please|for me|s'il te pla[iî]t|stp|pour moi))+$", "", _PREFIX.sub("", phrase))
    phrase = re.sub(r"alt\s*\+\s*", "alt+", phrase)
    if (kind := about_itself(phrase)) is not None:
        return Intent(kind)
    if writing := write_request(text):
        return writing
    if _NEW_TAB.fullmatch(phrase):
        return Intent("new_tab")
    if m := _NEW_TABS.fullmatch(phrase):
        return Intent("new_tab", count=int(_digit(m[1])))
    if m := _CLOSE_TAB.fullmatch(phrase) or re.fullmatch(r"ferme l'onglet (?P<name>[\w .'-]{3,40})", phrase):
        return Intent("close_tab", text=m["name"])
    if found := pc.match(phrase):
        return found
    if app := _APP.fullmatch(phrase):
        return Intent("open", text="Brave" if app[1].startswith("brave") else "ChatGPT")
    if arranged := full_screen(phrase) or arrange(phrase):
        return arranged
    if (name := games.page(phrase, True)) and ("steam" in phrase or name in {"library", "friends"}):
        return Intent("steam_page", text=name, keys=() if "steam" in phrase else ("bare",))
    if (m := _PLAY_GAME.fullmatch(phrase)) and (game := games.called(m["name"])):
        if app := misheard.app_called(m["name"]):
            return Intent("open", text=app)  # by its shortcut: Windows checks that it came to the front
        return Intent("game", text=game[1], keys=(game[0],))
    if (one := _OPEN_ONE.fullmatch(phrase)) and (where := _place_to_open(one[1])):
        # "Open Blender" already runs directly as it was said (instant.py).
        if where.startswith("https://") or instant.match(text, platform="windows") is None:
            return Intent("open", text=where)
    if reply := answers.match(phrase):
        return Intent(reply.kind, text=text.strip()) if reply.kind in {"chat", "correction"} else reply
    if re.fullmatch(
        r"(?:press|click)(?: on)? the x (?:on|in|at) the top right(?: corner)? of blender",
        phrase.replace("top-right", "top right"),
    ):
        return Intent("close_app", text="blender")
    if closing := close_request(phrase):
        return closing
    channel = re.fullmatch(
        r"(?:(?:open (?:a new brave tab|youtube(?: in a new tab)?) and )?(?:go (?:to|on)|open|show me) |i meant (?:like )?(?:go (?:an|on|to) )?)(?:the )?(x ?q ?c|excuses)(?:'s|’s|s)?(?: three letters x ?q ?c)?(?: youtube)?(?: channel)?(?: on youtube)?",
        phrase,
    )
    if channel:
        if channel[1] == "excuses":
            return Intent("unclear_channel")
        return Intent("open", text="https://www.youtube.com/channel/UCmDTrq0LNgPodDOFZiSbsww")
    if re.fullmatch(r"(?:go (?:to|on)|open|show me|watch) (?:the )?x ?q ?c(?:'s|s)?(?:(?: stream| channel)? on)? twitch(?: channel| stream| page)?", phrase):
        return Intent("open", text="https://www.twitch.tv/xqc")
    for regex, kind in ((_FOCUS, "workspace"), (_MOVE, "move_blender"), (_OPEN, "open_blender")):
        if m := regex.fullmatch(phrase):
            return Intent(kind, text=_digit(m[1]))
    if (m := _MOVE_ANY.fullmatch(phrase)) and " and " not in m[1]:
        return Intent("move_window", text=_digit(m[2]), keys=(m[1],))
    from . import moving

    if (there := moving.read(text)) is not None:
        return there
    if m := _UNCLEAR.fullmatch(phrase):
        # The number that may have been meant goes in `keys`: it is asked about.
        guess = _MAYBE.get((m[1].split() or [""])[-1])
        return Intent("unclear_workspace", keys=(guess,) if guess else ())
    if m := re.fullmatch(
        r"(?:ouvre[sz]?|ouvrir|lance[rsz]?|d[eé]marre[rsz]?)(?:[- ]moi)? (?:(?:le|la|les|mon|ma) |l')?(.+)", phrase
    ):
        if re.search(r" (?:puis|et|ensuite) ", m[1]):
            return None  # more than one thing (chain.py)
        return instant.match("open " + m[1], platform="windows")
    return None


def _digit(word):
    return str(_NUMBERS.index(word)) if word in _NUMBERS else _HEARD_AS.get(word, word)


# "Put Discord in full screen": the planner looked for a button for 27 s and
# gave up (user report). "Maximize like put Discord in full screen", too.
_FULL = re.compile(
    r"(?:maximi[sz]e(?: it)?,? (?:like|i mean|so|by|meaning)(?: to)? )?(?:(?:put|make|set|turn|get|take|have|bring|mets|passe) (?P<a>.+?) (?:(?:in|on|to|into|as|en) )?(?:the |a )?(?:full ?(?:screen|size)|big ?screen|plein [ée]cran)(?: mode)?"
    r"|full ?screen (?P<b>.+?)|open (?P<c>.+?) (?:in|on) full ?screen(?: mode)?)"
)


def full_screen(phrase):
    m = _FULL.fullmatch(phrase)
    if m is None:
        return None
    said = m["a"] or m["b"] or m["c"]
    name = re.sub(r"^(?:(?:the|my|le|la|mon|ma) |l')", "", said)
    game = _GAME.fullmatch(said)
    name = "game" if game else re.sub(r" (?:app|application|windows?|program|game)$", "", name)
    if said in _FRONT or name in {"mode", "video", "movie"} or not (game or misheard.app_called(name) or _key(name) in _CALLED or games.called(name)):
        return None  # "put it in full screen": what is in front says how
    return Intent("arrange", text="maximize", keys=(name,))


def in_front(session, rows):
    """The window a request is about: the one with the keyboard, or the one
    behind Freefall's own while that has it (user report: "I can't tell which
    window you mean")."""
    front = [w for w in rows if w.get("hasFocus")]
    if front or session is None:
        return front
    program = str(getattr(session, "state", {}).get("frontmost_bundle") or "").removeprefix("windows.")
    wanted = _BROWSERS if program == "browser" else {program}
    there = [w for w in rows if _process(w) in wanted and w.get("state", {}).get("type") != "minimized"]
    shown = [w for w in there if w.get("displayState") in (None, "shown", "showing")] or there
    return shown if len(shown) == 1 else []


def _place_to_open(name):
    """An installed app by its whole name, else a site everybody means by it."""
    return misheard.app_called(name) or misheard.SITES.get(name)


def arrange(phrase):
    """"Minimize Brave", "bring back Discord", "switch to the game": one
    window by its name. None for a part of a window or the one in front."""
    if m := _SIDE.fullmatch(phrase):
        name = re.sub(r"^(?:(?:the|my|le|la) |l')", "", m["name"])
        if m["name"] in _FRONT or _GAME.fullmatch(m["name"]) or misheard.app_called(name) or _key(name) in _CALLED:
            side = "left" if m["side"] in ("left", "gauche") else "right"
            return Intent("arrange", text=side, keys=(m["name"] if m["name"] in _FRONT else "game" if _GAME.fullmatch(m["name"]) else name,))
        return None
    for what, verb, alone in _ARRANGE:
        m = re.fullmatch(rf"{verb} (?P<name>.+?)", phrase)
        if m is None:
            continue
        name = re.sub(r"^(?:(?:the|my|le|la|mon|ma) |l')", "", m["name"])
        game = _GAME.fullmatch(m["name"])
        name = "game" if game else re.sub(r" (?:app|application|windows?|program|game)$", "", name)
        if what == "focus" and not game and not re.match(r"restore|un-?minimi|bring back|reviens|retourne", phrase):
            return None  # "go to Discord", "show Brave": opened by its name (match)
        known = game or _key(name) in _MYSELF or misheard.app_called(name) or _key(name) in _CALLED or games.called(name)
        if m["name"] in _FRONT or name in {"everything", "all", "tout", "desktop", "bureau"} or len(name.split()) > 4 or re.match(r"(?:all|every|toutes)\b", name):
            return None
        if not known and (not alone or _NOT_A_WINDOW.search(name) or instant._TASKY.search(name)):
            return None
        return Intent("arrange", text=what, keys=(name,))
    return None


def write_request(text):
    """Words to type as they were said, into Notepad. None when something has
    to be composed, or for any other app: the planner looks at the screen."""
    said = " ".join(text.replace("’", "'").split()).strip()
    while (rest := _LEAD_IN.sub("", said, count=1)) != said:
        said = rest
    said = re.sub(r"(?:[\s,]+please)?[\s.!?]*$", "", said, flags=re.I)
    m = _WRITE_IN.fullmatch(said)
    if m is None:
        return None
    words = m[1].strip()
    quoted = instant._quoted(words)
    if quoted is None and (instant._ARTICLE.match(words) or instant._TASKY.search(words) or _COMPOSE.search(words)):
        return None
    words = quoted if quoted is not None else words
    return Intent("write", text=words) if words and len(words) <= 500 and words.isprintable() else None


def close_request(phrase):
    """"Close X" where X can be a window. None for a tab, a menu, a file or a
    request with more than one part: those stay with the planner."""
    m = _CLOSE.fullmatch(phrase)
    if m is None:
        return None
    name = heard = m[1].strip()
    if name in _FRONT:
        return Intent("close_app", text="", scale=0.5 if name in {"it", "that", "ça"} else 1.0)
    if _EVERYTHING.fullmatch(name):
        return Intent("close_app", text="*")
    if m := _EXCEPT.fullmatch(name):
        kept = [re.sub(r"^(?:(?:the|my|le|la|mon|ma) |l')", "", k.strip()) for k in re.split(r",| and | et ", m[1]) if k.strip()]
        return Intent("close_app", text="*", keys=tuple(kept)) if kept else None
    every = re.match(r"(?:all|every|toutes les)(?: of)?(?: the| my)? ", name)
    name = name[every.end() :] if every else name
    name = re.sub(r"^(?:(?:the|this|that|my|le|la|les|mon|ma|cette) |l')", "", name)
    name = re.sub(r"^fenêtres? (?:de |d')?", "", name)
    if _GAME.fullmatch(name):
        return Intent("close_app", text="game", count=2 if every or re.fullmatch(r"(?:the |my )?(?:games|jeux)", name) else 1)
    name = re.sub(r" (?:app|application|windows?|program|game)$", "", name)
    if re.search(r" (?:and|et|then|puis) ", f" {name} ") and misheard.app_called(name) is None:
        return None  # two windows: each is closed by itself (chain.py)
    if not name or len(name.split()) > 4 or _NOT_A_WINDOW.search(name) or instant._TASKY.search(name):
        return None
    return Intent("close_app", text=name, count=2 if every else 1, keys=(heard,) if heard != name else ())


_glaze: tuple[float, bool] = (-60.0, False)


def _glaze_exe():
    root = Path(os.environ.get("ProgramFiles", ""))
    return root / "glzr.io" / "GlazeWM" / "cli" / "glazewm.exe" if root.is_absolute() else None


def tiles() -> bool:
    """GlazeWM runs here. Most PCs have none: Windows does the same itself."""
    global _glaze
    if time.monotonic() - _glaze[0] > 5:
        exe = _glaze_exe()
        _glaze = time.monotonic(), bool(sys.platform == "win32" and exe and exe.is_file() and desktop.running("glazewm.exe"))
    return _glaze[1]


async def cli(*args):
    if sys.platform != "win32":
        raise InstantError("Windows can only be managed on Windows. No keys were sent.")
    if not await asyncio.to_thread(tiles):
        try:
            return await asyncio.to_thread(desktop.run, *args)
        except OSError as exc:
            raise InstantError("Windows did not confirm the request. Check your windows.") from exc
    exe = _glaze_exe()
    try:
        proc = await asyncio.create_subprocess_exec(
            str(exe),
            *args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            async with asyncio.timeout(4):
                output, _ = await proc.communicate()
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        reply = json.loads(output)
        if proc.returncode or not isinstance(reply, dict) or reply.get("success") is not True:
            raise ValueError
        return reply.get("data") or {}
    except (OSError, ValueError, TimeoutError) as exc:
        raise InstantError("GlazeWM did not confirm the request. Check your workspace.") from exc


def select(windows, app):
    choices = [
        w
        for w in windows
        if w.get("processName", "").lower() == app
        and (app != "explorer" or w.get("className") in {"CabinetWClass", "ExploreWClass"})
    ]
    focused = [w for w in choices if w.get("hasFocus")]
    if len(focused) == 1:
        return focused[0]
    if len(choices) != 1:
        raise InstantError(f"Focus one {app} window and try again. No action taken.")
    return choices[0]


def check(session):
    if (
        session.mode != "drive"
        or not session.owner
        or not session.consent
        or session.local
        or session.target_app
        or session.platform != "windows"
        or session.guard_tripped()
        or session.stopping
        or session.frames_held
    ):
        raise InstantError("This desktop action requires a direct Drive request with full-screen access.")


async def windows():
    return (await cli("query", "windows"))["windows"]


async def spaces():
    return (await cli("query", "workspaces"))["workspaces"]


def inside(node, target):
    return node.get("id") == target or any(inside(child, target) for child in node.get("children", []))


def really_in_front(window) -> bool:
    """What Windows itself says; a tiler can be behind it."""
    handle = window.get("handle")
    if sys.platform != "win32" or not isinstance(handle, int):
        return True
    import ctypes

    front = ctypes.windll.user32.GetForegroundWindow
    front.restype = ctypes.c_void_p
    now = front()
    if hidden_by_the_tiler(handle):
        return False
    return now is None or now == handle or bool(ctypes.windll.user32.GetWindow(ctypes.c_void_p(now), 4) == handle)


def hidden_by_the_tiler(handle: int) -> bool:
    """It has the keyboard, and nobody sees it ("cloaked"). GlazeWM hides the
    windows of the other workspaces that way."""
    import ctypes

    value = ctypes.c_int(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(handle), 14, ctypes.byref(value), 4)
    except (OSError, AttributeError):
        return False
    return value.value != 0


def seen(window) -> bool:
    """Shown on the screen, as far as the tiler knows."""
    return window.get("displayState") in (None, "shown", "showing") and window.get("state", {}).get("type") != "minimized"


def cloaked(window) -> bool:
    handle = window.get("handle")
    return sys.platform == "win32" and isinstance(handle, int) and hidden_by_the_tiler(handle)


async def bring_up(window) -> None:
    """A window in front and really visible, also from another workspace. The
    order matters: with its workspace out of sight, GlazeWM gives it the
    keyboard and leaves it invisible, minimized (Discord) or not (Brave, Steam
    and ChatGPT, all measured 2026-12-23: "I cannot see Brave"). Its workspace
    comes first, always."""
    target, small = str(uuid.UUID(window["id"])), window.get("state", {}).get("type") == "minimized"
    if not seen(window) and await asyncio.to_thread(tiles):
        home = next((w for w in await spaces() if inside(w, target)), None)
        if home is not None and not home.get("isDisplayed", home.get("hasFocus")):
            await cli("command", "focus", "--workspace", home["name"])
    if small:
        await cli("command", "--id", target, "toggle-minimized")
    await cli("command", "focus", "--container-id", target)
    # Godot had the keyboard on a shown workspace and stayed hidden; small and
    # back again was what brought it out (2026-12-24).
    for _ in range(6):
        if not await asyncio.to_thread(cloaked, window):
            return
        await asyncio.sleep(0.06)
    await cli("command", "--id", target, "toggle-minimized")
    await cli("command", "--id", target, "toggle-minimized")
    await cli("command", "focus", "--container-id", target)


async def _put_away(session, intent) -> bool:
    """"Open Discord" while it runs minimized: brought back, where Windows'
    own way would leave it out of sight. False: opened the ordinary way."""
    if not await asyncio.to_thread(tiles):
        return False
    key = _key(intent.text)
    if key in ("explorer", "fileexplorer", "files"):
        return False
    try:
        rows = [w for w in await windows() if _process(w) in _CALLED.get(key, {key}) or key in (_key(_process(w)), _key(app_name(w)))]
    except InstantError:
        return False
    if not rows or any(w.get("state", {}).get("type") != "minimized" for w in rows):
        return False
    check(session)
    await bring_up(rows[0])
    for _ in range(12):
        if any(w.get("id") == rows[0]["id"] and w.get("hasFocus") and seen(w) for w in await windows()):
            return True
        await asyncio.sleep(0.08)
    return False


async def focus_running(session, intent):
    """GlazeWM can bring back a window on a hidden workspace. Never use stale coordinates."""
    if (
        intent.kind != "open"
        or session.mode != "drive"
        or session.target_app
        or session.local
        or not session.owner
        or session.platform != "windows"
        or sys.platform != "win32"
    ):
        return False
    check(session)
    if intent.text not in {"Brave", "ChatGPT"}:
        return await _put_away(session, intent)
    try:
        rows = await windows()
    except InstantError:
        return False  # No GlazeWM. Use the normal checked open command.
    name = intent.text.lower()
    matches = [
        w for w in rows if w.get("processName", "").lower() == name and w.get("className") == "Chrome_WidgetWin_1"
    ]
    if not matches:
        return False
    window = select(matches, name)
    if window.get("hasFocus") and seen(window) and really_in_front(window):
        return True  # "No, Brave is not in front" (user report): the tiler said so, Windows did not
    target = str(uuid.UUID(window["id"]))
    check(session)
    await bring_up(window)
    for _ in range(10):
        if any(
            w.get("id") == target and w.get("hasFocus") and seen(w) and w.get("processName", "").lower() == name and really_in_front(w)
            for w in await windows()
        ):
            return True
        await asyncio.sleep(0.08)
    if any(w.get("id") == target and w.get("hasFocus") for w in await windows()):
        return False  # opened the ordinary way, which asks Windows itself
    raise InstantError(f"I couldn't verify that {intent.text} came to the front. I didn't open a page.")


async def focus(session, number):
    if not re.fullmatch("[0-9]", number):
        raise InstantError("Say a workspace number from 0 to 9.")

    def ready(rows):
        return any(w["name"] == number and w["hasFocus"] for w in rows)

    if not ready(await spaces()):
        check(session)
        await cli("command", "focus", "--workspace", number)
        for _ in range(10):
            if ready(await spaces()):
                return
            await asyncio.sleep(0.08)
        raise InstantError("Could not verify the workspace switch. No follow-up actions sent.")


async def aim(session, detail, window=None):
    """Send the Freefall cursor to a window's close button, or just out of
    its cloud for something with no place on the screen."""
    if (show := getattr(session, "aim", None)) is None:
        return
    point = None
    if window and window.get("displayState", "shown") == "shown" and not window.get("state", {}).get("type") == "minimized":
        x, y, w = (window.get(k) for k in ("x", "y", "width"))
        if all(isinstance(v, (int, float)) for v in (x, y, w)):
            point = (x + w - 24, y + 16)
    await show(detail, point)


# Names people say for a program whose process is called something else.
_BROWSERS = {"brave", "chrome", "msedge", "firefox", "opera", "vivaldi"}
_CALLED = {
    "explorer": {"explorer", "files"},
    "fileexplorer": {"explorer", "files"},
    "windowsexplorer": {"explorer", "files"},
    "explorateur": {"explorer", "files"},
    "explorateurdefichiers": {"explorer", "files"},
    "files": {"files", "explorer"},
    "browser": _BROWSERS,
    "navigateur": _BROWSERS,
    "bravebrowser": {"brave"},
    "googlechrome": {"chrome"},
    "edge": {"msedge"},
    "microsoftedge": {"msedge"},
    "chatgt": {"chatgpt"},
    "vscode": {"code"},
    "visualstudiocode": {"code"},
    "word": {"winword"},
    "powerpoint": {"powerpnt"},
    "steam": {"steamwebhelper", "steam"},
    "terminal": {"windowsterminal"},
    "commandprompt": {"cmd"},
    "taskmanager": {"taskmgr"},
}
# Never closed by name: Freefall itself and the bars around the screen.
_OURS = {"apollo", "freefall-app", "freefall", "zebar", "glazewm"}
_TERMINALS = {"windowsterminal", "cmd", "powershell", "pwsh", "conhost", "wezterm-gui", "alacritty"}
_TERMINAL_CLASSES = {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"}


def _key(name):
    return re.sub(r"[\W_]", "", name.casefold())


def _process(window):
    return (window.get("processName") or "").lower()


def _is_ordinary(window):
    process = _process(window)
    if process == "explorer":  # the desktop and the taskbar are explorer too
        return window.get("className") in {"CabinetWClass", "ExploreWClass"}
    return bool(process) and process not in _OURS


_MYSELF = {"apollo", "apollon", "freefall", "yourself", "yourwindow", "yourownwindow", "toi", "tafenetre", "apolloapp"}


def is_own(window):
    """Apollo's main window. Its cursor, cards and questions are not windows to the user."""
    return _process(window) in {"apollo", "freefall-app"} and (window.get("title") or "").strip() in {"Apollo", "Freefall"}


# Programs whose process says little to a person.
_PRODUCT = {
    "steamwebhelper": "Steam", "steam": "Steam", "msedge": "Edge", "winword": "Word", "powerpnt": "PowerPoint", "epicgameslauncher": "Epic Games", "windowsterminal": "Terminal", "applicationframehost": "",
    "systemsettings": "Settings", "obs64": "OBS", "mspaint": "Paint", "calculatorapp": "Calculator", "vlc": "VLC", "ms-teams": "Teams", "olk": "Outlook", "code": "VS Code", "freecad": "FreeCAD", "creality print": "Creality Print", "crealityprint": "Creality Print",
}  # fmt: skip


def product(process: str) -> str:
    """The name people have for a program, "" when it is its own."""
    process = process.casefold()
    if process.startswith("godot") and process[5:6] in ("", ".", "_"):
        return "Godot"  # godot.windows.opt.tools.64
    return _PRODUCT.get(process) or ""


def app_name(window):
    """What to call a window: its program, as its title names it if it does."""
    process = _process(window)
    if process == "steamwebhelper" and (title := (window.get("title") or "").strip()) and _key(title) != "steam" and len(title) <= 40:
        return title  # Steam's friends have a window of their own
    if process in _BROWSERS and (title := " ".join((window.get("title") or "").split())) and len(title) <= 40 and not re.search(r"brave|chrome|edge|firefox|mozilla|opera|vivaldi|picture[- ]in[- ]picture", title, re.I) and re.search(r"\w{3}", title):
        return title  # an app of its own, like Jester Agent: it was "Closed Edge."
    if product(process):
        return product(process)
    if is_own(window):
        return "Apollo"
    if process == "explorer":
        return "File Explorer"
    if process == "taskmgr":
        return "Task Manager"
    tail = re.split(r" [-–—] ", window.get("title") or "")[-1].strip()
    # "Steam" for steamwebhelper, "Blender 5.3" is no name for blender.
    return tail if len(_key(tail)) > 2 and _key(process).startswith(_key(tail)) else (window.get("processName") or "app").capitalize()


def label(window):
    title = " ".join((window.get("title") or "").split())
    return title if len(title) <= 60 else title[:59] + "…"


def find(rows, name):
    """(windows that are what was named, windows that may be). A title is
    written by a web page as easily as by a program, so words inside one only
    ever lead to a question."""
    key = _key(name)
    wanted = _CALLED.get(key, {key})
    exact = [w for w in rows if _process(w) in wanted or _key(_process(w)) in wanted]
    if not exact and len(key) >= 5:
        # "Close Epic Game": it asked about EpicGamesLauncher, and forgot the rest (user report).
        begins = [w for w in rows if _key(_process(w)).startswith(key)]
        exact = begins if len({_process(w) for w in begins}) == 1 else []
    if not exact:
        exact = [w for w in rows if _key(app_name(w)) == key or _key(w.get("title") or "") == key]
    if exact:
        return exact, []
    titled = named(rows, name)
    if len(titled) == 1 and _process(titled[0]) not in _BROWSERS:
        return titled, []  # a program names its own windows; a page only its tab
    maybe = [w for w in rows if re.search(rf"\b{re.escape(name)}\b", (w.get("title") or "").casefold())] or titled
    if not maybe:
        maybe = [
            w
            for w in rows
            if max(difflib.SequenceMatcher(None, key, _key(n)).ratio() for n in (_process(w), app_name(w))) >= 0.7
        ]
    return [], maybe


class NoWindow(InstantError):
    """No open window is called that: something else may be meant."""


def named(rows, name):
    """The window a name means by the words of its title, in English or in
    French: the "Steam friend list" is the window "Liste d'amis" of Steam."""
    from . import sight

    name = re.sub(r"\b(?:window|panel|list|page|app|tab|fen[êe]tre|panneau|liste)s?\b", " ", name)
    scored = []
    for w in rows:
        title = re.sub(r"\b(?:liste|list|fen[êe]tre|window)\b", " ", (w.get("title") or "").casefold())
        there = sight.words(f"{_PRODUCT.get(_process(w)) or app_name(w)} {title}")
        if not all(any(sight.same_word(said, t) >= 0.95 for t in there) for said in sight.words(name)):
            continue  # "close blander" only sounds like Blender: that is asked about
        both = sight.likeness(name, f"{_PRODUCT.get(_process(w)) or app_name(w)} {title}")
        alone = sight.likeness(name, title) if title.strip() else 0.0
        scored.append((max(both, alone), w))
    scored.sort(key=lambda s: -s[0])
    return [w for s, w in scored if s >= 0.72 and scored[0][0] - s < 0.05]


def _same(before, now):
    return all(before.get(k) == now.get(k) for k in ("id", "handle", "processName", "className", "title"))


async def dialog_buttons(session) -> list[str]:
    """The buttons of the question that is open in front, [] when none is:
    one with a way out, and nothing to fill in."""
    if session.front_elements() is None:
        return []
    try:
        async with asyncio.timeout(0.8):
            elements = await session.ax_query() or []
    except TimeoutError:
        return []
    asks = [e for e in elements if here.in_dialog(e)]
    names = [str(e.get("title") or e.get("label") or "").strip() for e in asks if e.get("role") == "button"]
    names = [n for n in dict.fromkeys(names) if n and n.casefold() not in ("close", "fermer")]
    fields = any(e.get("role") in ("field", "combobox", "document") for e in asks)
    return names if 0 < len(names) <= 6 and not fields else []


async def _close_windows(session, chosen, asked=False):
    """Ask each window to close, as its own X does. Never forced: a program
    with unsaved work shows its own dialog, and that one is the user's."""
    closed, left = [], []
    for window in chosen:
        target = str(uuid.UUID(window["id"]))
        now = next((w for w in await windows() if w.get("id") == window["id"]), None)
        if now is None:
            continue  # it closed on its own
        # After a question the window must still be the one that was described.
        same = _same(window, now) if asked else all(window.get(k) == now.get(k) for k in ("handle", "processName"))
        if not same:
            raise InstantError(f"{app_name(window)} changed in the meantime. I left it open.")
        check(session)
        await aim(session, f"Closing {app_name(window)}", now)
        await cli("command", "--id", target, "close")
        for turn in range(25):
            if not any(w["id"] == window["id"] for w in await windows()):
                closed.append(app_name(window))
                break
            if turn >= 2 and (buttons := await dialog_buttons(session)):
                if (question := Unsaved.shown(app_name(window), buttons)) is not None:
                    raise question
                raise InstantError(f"{app_name(window)} asks something before it closes. Tell me which button to press: {', '.join(buttons[:5])}.")
            await asyncio.sleep(0.1)
        else:
            left.append(app_name(window))
    if left:
        raise InstantError(
            f"I asked {', '.join(left)} to close, but it is still open. It may be asking to save. "
            "I won't answer that for you."
        )
    if not closed:
        return "It was already closed."
    return f"Closed {closed[0]}." if len(closed) == 1 else f"Closed {len(closed)} windows."


async def close_windows(session, chosen, asked=False, tabs=None):
    """Closed, and remembered for a while: "no, don't close" brings it back."""
    from . import browser, closing

    names = [app_name(w) for w in chosen]
    if tabs is None:
        tabs = await closing.open_tabs(session) if len(chosen) == 1 and chosen[0].get("hasFocus") and browser.BROWSER.search(names[0]) else 0
    note = await _close_windows(session, chosen, asked)
    if note.startswith("Closed"):
        closing.windows(names, tabs)
    return closing.said_how(note, tabs)


async def game_windows(session, rows):
    """The open games. In front of the others when one has the focus."""
    known = games.taught(session.cfg) if session is not None else {}
    found = await asyncio.to_thread(lambda: [w for w in rows if games.is_game(w, known)])
    front = [w for w in found if w.get("hasFocus")]
    return front, found


def no_game(rows):
    names = ", ".join(dict.fromkeys(app_name(w) for w in rows))
    return InstantError(f"I don't see a game that is open. Open now: {names}. If one of them is a game, say “remember that” and its name “is a game”.")


async def close_app(session, intent):
    """Close what was clearly named at once. Ask in words for the rest."""
    from . import browser, closing

    rows = [w for w in await windows() if _is_ordinary(w)]
    name = intent.text

    def ask(text, choices, every=None):
        # The answer may come in the next session: each press of the talk key
        # opens one. It is handed the session that heard it.
        async def close(session, chosen):
            return await close_windows(session, chosen, asked=True)

        raise Question(
            text,
            [(words, lambda s, chosen=chosen: close(s, chosen)) for words, chosen in choices],
            every and (lambda s: close(s, every)),
        )

    if not rows:
        raise InstantError("I don't see an open window to close.")
    if name == "*" and intent.keys:
        for kept in intent.keys:
            exact, maybe = find(rows, kept)
            if not exact and not maybe:
                raise InstantError(f"I don't see “{kept}” among the open windows, so I closed nothing.")
            rows = [w for w in rows if w not in (exact or maybe)]
        if not rows:
            return "Nothing else is open."
    if name == "*":
        names = ", ".join(dict.fromkeys(app_name(w) for w in rows))
        ask(f"Do you want me to close {f'these {len(rows)}' if intent.keys else f'all {len(rows)} open'} windows ({names})? Say yes or no.", [("", rows)])
    if name == "":
        front = in_front(session, rows)
        if len(front) != 1:
            raise InstantError("I can't tell which window you mean. Say its name, like “close Blender”.")
        if intent.scale < 1 or not front[0].get("hasFocus") or _risky(front[0]):
            ask(f"Do you want me to close {app_name(front[0])} (“{label(front[0])}”)? Say yes or no.", [("", front)])
        tabs = 0
        if browser.BROWSER.search(app_name(front[0])) and (tabs := await closing.open_tabs(session)) >= closing.MANY:
            # "Close the app": all of it was gone at once, with 22 tabs (user's log, 2026-12-23).
            async def close(session):
                return await close_windows(session, front, asked=True, tabs=tabs)

            raise Question(f"{app_name(front[0])} has {tabs} tabs open. Close all of it? Say yes, no, or “only this tab”.", [("", close), ("only this tab just the tab", "close this tab")])
        return await close_windows(session, front, tabs=tabs)
    if name == "game":
        front, found = await game_windows(session, rows)
        if not found:
            raise no_game(rows)
        if intent.count == 1 and not front and len(found) > 1:
            which(ask, found, "Several games are open")
        return await close_windows(session, found if intent.count > 1 else front or found)
    exact, maybe = find(rows, name)
    if exact:
        chosen = exact if intent.count > 1 else [w for w in exact if w.get("hasFocus")] or exact
        if len(chosen) > 1 and intent.count == 1:
            which(ask, chosen, f"{app_name(chosen[0])} has {len(chosen)} windows")
        if any(_risky(w) for w in chosen):
            ask(
                f"{app_name(chosen[0])} may still be running something. Close “{label(chosen[0])}” anyway? Say yes or no.",
                [("", chosen)],
            )
        return await close_windows(session, chosen)
    if len(maybe) == 1:
        window = maybe[0]
        ask(f"Did you mean {app_name(window)} (“{label(window)}”)? Say yes and I'll close it.", [("", maybe)])
    if maybe:
        which(ask, maybe, f"Several windows could be “{name}”")
    # "Close this gun": the open window that sounds like it.
    alike = sorted(((misheard.likeness(intent.keys[0] if intent.keys else name, app_name(w)), i) for i, w in enumerate(rows)), reverse=True)
    if alike and alike[0][0] >= 0.55 and (len(alike) == 1 or alike[0][0] - alike[1][0] >= 0.12):
        window = rows[alike[0][1]]
        ask(f"I heard “{name}”. Do you mean {app_name(window)}? Say yes and I'll close it.", [("", [window])])
    names = ", ".join(dict.fromkeys(app_name(w) for w in rows))
    raise NoWindow(f"I don't see an open window called “{name}”. Open now: {names}.")


async def arrange_window(session, what, name):
    """Minimize, maximize or bring back the window called `name`."""
    rows = [w for w in await windows() if _is_ordinary(w)]
    if _key(name) in _MYSELF:
        # "Minimize the Apollo app": it said that it saw no such window (user report).
        mine = [w for w in await windows() if is_own(w)]
        if not mine:
            raise InstantError("My window isn't open. Click my icon next to the clock to bring it back.")
        return await _arrange(session, what, mine[:1])
    if name == "game":
        front, found = await game_windows(session, rows)
        if not found:
            raise no_game(rows)
        exact, maybe = front or found, []
    elif name in _FRONT:
        exact, maybe = [await window_called(name, session)], []
    else:
        exact, maybe = find(rows, name)
    if what == "minimize":
        exact = [w for w in exact if w.get("state", {}).get("type") != "minimized"] or exact
    chosen = [w for w in exact if w.get("hasFocus")] or exact or (maybe if len(maybe) == 1 and misheard.likeness(name, app_name(maybe[0])) >= 0.86 else [])

    def ask(text, choices, every=None):
        raise Question(text, [(words, lambda s, w=w: _arrange(s, what, w)) for words, w in choices], every and (lambda s: _arrange(s, what, every)))

    if len(chosen) > 1:
        which(ask, chosen, f"{app_name(chosen[0])} has {len(chosen)} windows")
    if chosen:
        return await _arrange(session, what, chosen)
    if not maybe:
        # "Minimise the breath": which open window sounds most like it.
        alike = sorted(((misheard.likeness(name, app_name(w)), i) for i, w in enumerate(rows)), reverse=True)
        if alike and alike[0][0] >= 0.5 and (len(alike) == 1 or alike[0][0] - alike[1][0] >= 0.1):
            maybe = [rows[alike[0][1]]]
    if len(maybe) == 1:
        ask(f"I don't see “{name}”. Did you mean {app_name(maybe[0])}? Say yes or no.", [("", maybe)])
    if maybe:
        which(ask, maybe, f"Several windows could be “{name}”")
    names = ", ".join(dict.fromkeys(app_name(w) for w in rows))
    raise NoWindow(f"I don't see an open window called “{name}”. Open now: {names}.")


async def _arrange(session, what, chosen):
    for window in chosen:
        target, name = str(uuid.UUID(window["id"])), app_name(window)
        now = next((w for w in await windows() if w.get("id") == window["id"]), None)
        if now is None or any(window.get(k) != now.get(k) for k in ("handle", "processName")):
            raise InstantError(f"{name} closed in the meantime. Nothing was done.")
        check(session)
        small = now.get("state", {}).get("type") == "minimized"
        if what in ("left", "right"):
            await aim(session, f"Moving {name} to the {what}", now)
            if small or not seen(now):
                await bring_up(now)
            await cli("command", "--id", target, "move", "--direction", what)
            await cli("command", "focus", "--container-id", target)
            continue
        if what == "minimize":
            if small:
                continue
            await aim(session, f"Minimizing {name}", now)
            await cli("command", "--id", target, "set-minimized")
        else:
            await aim(session, f"Bringing back {name}" if what == "focus" else f"Maximizing {name}", now)
            await bring_up(now)
            if what == "maximize":
                await cli("command", "--id", target, "set-fullscreen", "--maximized=true")
        done = {"minimize": "minimized", "maximize": "fullscreen"}.get(what)
        for _ in range(12):
            now = next((w for w in await windows() if w.get("id") == window["id"]), {})
            if now.get("state", {}).get("type") == done if done else now.get("hasFocus") and seen(now):
                break
            await asyncio.sleep(0.08)
        else:
            raise InstantError(f"I asked for that, but {name} did not change.")
    names = ", ".join(dict.fromkeys(app_name(w) for w in chosen))
    if what in ("left", "right") and not tiles():
        return f"{names} is on the left." if what == "left" else f"{names} is on the right."
    return {"minimize": f"{names} is minimized.", "maximize": f"{names} is maximized.", "focus": f"{names} is in front.", "left": f"{names} is further left.", "right": f"{names} is further right."}[what]


async def steam_page(session, name, bare):
    """A page of Steam. Asked for without "Steam", only when it is in front."""
    if bare:
        rows = [w for w in await windows() if _process(w) in {"steam", "steamwebhelper"}]
        if not any(w.get("hasFocus") for w in rows):
            if not rows and name != "library":
                return None
            raise Question(f"Do you mean your Steam {name}? Say yes or no.", [("", lambda s: steam_page(s, name, False))])
    check(session)
    await aim(session, f"Opening the Steam {name}")
    games.start(games.page_link(name))
    return f"Here is the Steam {name}." if name != "library" else "Here is your Steam library."


async def start_game(session, number, name):
    check(session)
    await aim(session, f"Starting {name}")
    games.start(f"steam://rungameid/{number}")
    return f"Steam is starting {name}."


async def window_called(name, session=None):
    """The one window meant by `name` ("it" and "this window": the one in front)."""
    rows = [w for w in await windows() if _is_ordinary(w)]
    front = in_front(session, rows)
    if _GAME.fullmatch(name):
        front, found = await game_windows(None, rows)
        if len(front or found) != 1:
            raise no_game(rows) if not found else InstantError("Several games are open. Say the name of the one you mean.")
        return (front or found)[0]
    if name in _FRONT | {"window", "app"}:
        if len(front) != 1:
            raise InstantError("I can't tell which window you mean. Say its name, like “move Blender to workspace 5”.")
        return front[0]
    exact, maybe = find(rows, name)
    found = [w for w in exact if w in front] or exact or maybe
    if len(found) == 1:
        return found[0]
    names = ", ".join(dict.fromkeys(app_name(w) for w in rows))
    if found:
        raise InstantError(f"Several windows could be “{name}”. Click the one you mean and say “move this window”.")
    raise NoWindow(f"I don't see an open window called “{name}”. Open now: {names}.")


def which(ask, chosen, intro):
    shown = chosen[:6]
    listed = " ".join(f"{i}. {label(w)}." for i, w in enumerate(shown, 1))
    ask(f"{intro}: {listed} Which one? Say its number, “all” or “no”.", [(label(w), [w]) for w in shown], every=chosen)


def _risky(window):
    return _process(window) in _TERMINALS or window.get("className") in _TERMINAL_CLASSES


async def run(session, intent):
    kind, number = intent.kind, intent.text
    if kind == "answered":
        return "Okay, the computer stays on." if pc.call_off(session) else number
    if kind == "ask":
        question, session.choice = session.choice, None
        raise question
    if kind == "chosen":
        chosen, session.choice = session.choice, None
        if chosen is None:
            raise InstantError("There is nothing waiting for an answer.")
        check(session)
        return await chosen(session)
    if kind == "unclear_channel":
        raise InstantError(
            "I heard “excuses.” Did you mean xQc? Say “Open X Q C on YouTube.” I haven't opened a channel."
        )
    if kind == "unclear_workspace":
        if intent.keys and session.mode == "drive":
            guess = intent.keys[0]
            raise Question(
                f"Did you mean workspace {guess}? Say yes or no.",
                [("", lambda s: run(s, Intent("workspace", text=guess)))],
            )
        raise InstantError("I couldn't identify the workspace. Say “Switch to workspace five”.")
    if kind == "pc":
        return await pc.run(session, intent)
    if session.mode in {"dry-run", "guide"} and kind == "control":
        return everyday.in_words(intent)
    if session.mode in {"dry-run", "guide"}:
        return {
            "workspace": f"Switch to workspace {number}.",
            "move_blender": f"Move Blender to workspace {number}.",
            "move_window": f"Move a window to workspace {number}.",
            "open_blender": f"Focus workspace {number} and open Blender.",
            "arrange": f"{number.capitalize()} {intent.keys[0] if intent.keys else 'a window'}.",
            "game": f"Start {intent.keys[0] if intent.keys else 'a game'} with Steam.",
            "steam_page": f"Open the Steam {number}.",
            "pc": "",
            "close_app": "Close "
            + {"*": "every open window, after asking you", "": "the window in front"}.get(number, number)
            + ". Never discard unsaved work.",
        }[kind]
    check(session)
    if kind == "control":
        what = intent.text.removeprefix("window ")
        if what in ("minimize", "maximize"):
            rows = []
            with contextlib.suppress(InstantError):  # no GlazeWM: Windows does it
                rows = await windows()
            if any(w.get("hasFocus") and _process(w) in _OURS for w in rows):
                front = in_front(session, [w for w in rows if _is_ordinary(w)])
                if len(front) != 1:
                    raise InstantError(f"I can't tell which window you mean. Say its name, like “{what} Brave”.")
                return await _arrange(session, what, front)
        return await everyday.run(session, intent)
    if kind == "close_app":
        return await close_app(session, intent)
    if kind == "close_window":
        from . import closing

        return await closing.close_window(session, intent)
    if kind == "arrange":
        return await arrange_window(session, number, intent.keys[0])
    if kind == "steam_page":
        return await steam_page(session, number, bool(intent.keys))
    if kind == "game":
        return await start_game(session, number, intent.keys[0])
    if kind == "move_window":
        from . import moving

        number = await moving.number(number)
        if len(intent.keys) > 1:
            told = [await run(session, Intent("move_window", text=number, keys=(name,))) for name in intent.keys]
            names = [t.removesuffix(f" is on workspace {number}.") for t in told]
            return f"{', '.join(names[:-1])} and {names[-1]} are on workspace {number}."
    if not re.fullmatch("[0-9]", number):
        raise InstantError("Invalid workspace number.")
    if kind in {"move_blender", "move_window"}:
        window = select(await windows(), "blender") if kind == "move_blender" else await moving.window(session, intent.keys[0])
        name = app_name(window)
        target = str(uuid.UUID(window["id"]))
        check(session)
        await aim(session, f"Moving {name} to {number}")
        await cli("command", "--id", target, "move", "--workspace", number)
        await focus(session, number)
        if not any(w["name"] == number and inside(w, target) for w in await spaces()):
            raise InstantError(f"Could not verify {name}'s workspace. I won't retry the move.")
        return f"{name} is on workspace {number}."
    await aim(session, f"Workspace {number}")
    await focus(session, number)
    return f"Focused workspace {number}."


def completion_problem(task, result, brain):
    """An action request needs more than narration to count as done."""
    if result.status != "done" or brain.cfg.guide or brain.cfg.dry_run:
        return False
    phrase = _PREFIX.sub("", " ".join(task.lower().replace(",", " ").split()))
    if not re.match(
        r"(?:now )?(?:click|press|open|close|move|replace|add|remove|delete|type|make|create|draw|go|switch|put|take|change|send|save|edit|rename|insert)\b",
        phrase,
    ):
        return False
    if re.match(r"(?:make me laugh|make (?:up )?a joke|tell me)\b", phrase):
        return False
    if any(
        re.search(r"\b(?:i will|i'll|i’ll|i am going to|i can’t|i can't|i cannot|i'm unable to)\b", s.lower())
        for s in [result.summary or "", *brain.said[-1:]]
    ) and (result.verified_p is None or result.verified_p < 0.8):
        return True
    return not any(effect in {"verified", "unverified"} for _, effect in brain.evidence.values()) and (
        result.verified_p is None or result.verified_p < 0.8
    )
