"""App names as speech recognition writes them, and requests said in two goes.

"Pen Notepad" and "open rave" went to the planner, or opened nothing (user
report). Only the names of installed apps correct anything, and only when one
of them fits: "open Teams" must never become Steam. A name that only sounds
like an app ("Gesture Agents" for Jester Agent) leads to a question, and the
user's yes is remembered."""

from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path

from . import games
from .questions import Question

_KEEP_S = 300.0
_CLOSE_ENOUGH = 0.85
_SOUNDS_LIKE = 0.74  # below, it is not worth a question
_OPEN = re.compile(r"^(?P<lead>(?:(?:okay|ok|so|please|now|can you|could you)[\s,]+)*)(?P<verb>[\w' ]+?)\s+(?P<name>[\w .'&+-]+?)[\s.!?]*$", re.I)
_VERBS = {"open", "launch", "start"}
_HEARD_AS_OPEN = {"pen", "a pen", "oh pen", "o pen", "upon", "hopen", "happen", "oben", "opened", "opening", "op and", "hoping"}
_FOLDERS = {"downloads", "documents", "desktop", "pictures", "music", "videos"}
# "Open the app called "Jester Agent"."
_NAMED = re.compile(
    r"\b(?:the |an |my |this |that |l'|une |mon )?(?:desktop |windows )?(?:app|application|program|programme|software|game|jeu|logiciel)"
    r"(?: that is| that's| which is)?,? (?:called|named|qui s'appelle|appel[ée]e?|nomm[ée]e?),?\s+",
    re.I,
)
_QUOTED_LAST = re.compile(r"[\"“”«»]\s*([^\"“”«»]+?)\s*[\"“”«»](?=[\s.!?]*$)")
# "Open the employee of the month, um, I wanted to say open the employee of
# the year": what comes last is what was meant.
_HESITATION = re.compile(r"(?:^|(?<=[\s,.…]))(?:u+m+|u+h+m*|e+r+m+|euh+|hum+)(?=[\s,.!?…]|$)[,.…]*\s*", re.I)
_INSTEAD = re.compile(
    r"^(?P<first>.+?)[\s,.;…-]+(?:(?:no|oh|sorry|wait|actually|well|non|pardon)[\s,.]+)*"
    r"(?:(?:i|what i) (?:(?:just )?(?:wanted|meant|want|was trying) to say|meant?)(?: (?:is|was))?|sorry i meant?|no wait|scratch that"
    r"|je voulais dire|je veux dire)\b[\s,.:]*(?P<last>\S.*)$",
    re.I | re.S,
)
_VERB = re.compile(
    r"(?:open|close|launch|start|play|click(?: on)?|go (?:to|on)|switch to|search(?: for)?|find|show(?: me)?|ouvre|ferme|lance|joue|va sur|cherche)\b",
    re.I,
)
_LITERAL = re.compile(r"^\W*(?:(?:please|can you|could you)\s+)?(?:type|write|put|say|send|reply|tape|[ée]cris|envoie)\b", re.I)
_LAUNCHER = re.compile(
    r"^\s*URL=(?:steam|com\.epicgames\.launcher|goggalaxy|uplay|origin2|battlenet)://", re.I | re.M
)  # as clients/windows/src/open.rs opens them
_NOT_AN_APP = re.compile(r"\b(?:uninstall\w*|d[ée]sinstall\w*|readme|read me|manual|license|website|site web|support|documentation|release notes)\b", re.I)
_seen: tuple[float, dict[str, str]] = (float("-inf"), {})
_store: dict[str, str] = {}  # the Windows app list, read in the background
_store_at = float("-inf")
_lock = threading.Lock()


# What people call a program that is listed under another name: the first one
# this PC has.
_CALLED = {
    "chrome": ("Google Chrome",),
    "googlechrome": ("Google Chrome",),
    "edge": ("Microsoft Edge",),
    "vscode": ("Visual Studio Code",),
    "code": ("Visual Studio Code",),
    "terminal": ("Windows Terminal", "Terminal", "Windows PowerShell", "Command Prompt"),
    "powershell": ("Windows PowerShell", "PowerShell"),
    "cmd": ("Command Prompt",),
    "store": ("Microsoft Store",),
    "windowsstore": ("Microsoft Store",),
    "obs": ("OBS Studio", "OBS Studio (64bit)"),
    "vlc": ("VLC media player",),
    "explorer": ("File Explorer",),
    "files": ("File Explorer",),
    "myfiles": ("File Explorer",),
    "windowsexplorer": ("File Explorer",),
    "explorateurdefichiers": ("File Explorer",),
    "epic": ("Epic Games Launcher",),
    "epicgames": ("Epic Games Launcher",),
    "roblox": ("Roblox Player",),
    "calc": ("Calculator",),
    "calculatrice": ("Calculator",),
    "blocnotes": ("Notepad",),
    "notepadplusplus": ("Notepad++",),
    "gestionnairedestaches": ("Task Manager",),
    "panneaudeconfiguration": ("Control Panel",),
    "settingsapp": ("Settings",),
    "windowssettings": ("Settings",),
    "pcsettings": ("Settings",),
    "computersettings": ("Settings",),
    "systemsettings": ("Settings",),
    "réglages": ("Settings",),
    "paramètres": ("Settings",),
}
# The first word is enough for these: "bring Godot here" (Godot Engine).
_SHORT = {"godot", "arduino", "unity", "unreal", "pycharm", "creality", "crealityprint", "davinci", "davinciresolve", "resolve", "comfy", "comfyui", "nvidia", "blockbench", "freecad", "fusion", "affinity"}
# Sites everybody means by their name, when no installed app has it.
SITES = {
    "youtube": "https://www.youtube.com", "you tube": "https://www.youtube.com", "google": "https://www.google.com",
    "gmail": "https://mail.google.com", "github": "https://github.com", "reddit": "https://www.reddit.com",
    "twitch": "https://www.twitch.tv", "netflix": "https://www.netflix.com", "wikipedia": "https://www.wikipedia.org",
    "amazon": "https://www.amazon.com", "twitter": "https://x.com", "x": "https://x.com", "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com", "whatsapp": "https://web.whatsapp.com", "tiktok": "https://www.tiktok.com",
    "linkedin": "https://www.linkedin.com", "pinterest": "https://www.pinterest.com", "google maps": "https://www.google.com/maps",
    "maps": "https://www.google.com/maps", "google drive": "https://drive.google.com", "google docs": "https://docs.google.com",
    "google translate": "https://translate.google.com", "google calendar": "https://calendar.google.com",
    "google photos": "https://photos.google.com", "youtube music": "https://music.youtube.com", "ebay": "https://www.ebay.com",
    "stack overflow": "https://stackoverflow.com", "hugging face": "https://huggingface.co", "spotify": "https://open.spotify.com",
    "discord": "https://discord.com/app",
}  # fmt: skip


def _key(name: str) -> str:
    # Notepad++ is not Notepad.
    return re.sub(r"[^\w+]|_", "", name.casefold())


# Names of programs as speech recognition writes them, with a French accent
# (user's test, 2026-12-23). Only for a program that is on this PC.
_HEARD_AS = {
    **dict.fromkeys(("freecom", "freecome", "freecam", "freecon", "freecat", "freecard", "freecald", "freecar", "freekad", "freecadd", "ficad", "fricad", "frikad", "frecad", "phicad", "friecad", "freequad"), "freecad"),
    **dict.fromkeys(("gado", "gadot", "godo", "goddo", "godeau", "gudo", "goddot", "guado", "gotdot"), "godot"),
}

_FINDS = re.compile(
    r"^\W*(?:(?:okay|ok|so|please|now|then|nah|no|well|can you|could you|i want you to|alors|bon|maintenant)[\s,.]+)*(?:(?:search|look|check|go|cherche|regarde) (?:(?:in|on|through|dans|sur) )?(?:my |the |this |all (?:of )?my |mon |le |l')?(?:whole )?(?:computer|pc|machine|ordinateur)[\s,]+(?:and |to |for |et |pour )?(?:then )?)?"
    r"(?:(?:find|locate|search(?: for)?|look for|get|trouve[rz]?|cherche[rz]?)[\s,]+|(?<=\bfor ))(?:me )?(?:the |my |le |la |mon )?(?:(?:app|program|application|programme) )?(?P<name>[\w .'+-]{3,30}?)(?: (?:app|program|application|on (?:my|the|this) (?:computer|pc)|sur (?:mon|le) pc))?(?P<opens>[\s,]+(?:and|then|et|puis)(?: then)? (?:open|launch|start|run|ouvre|lance)(?:[ -](?:it|that|this|le|la))?(?: (?:up|for me|please))*)?[\s.!?]*$",
    re.I,
)


def finds_app(text: str) -> str | None:
    """The program in "search my computer and find FreeCAD and open it", or in
    "find FreeCard" when nothing else is called so."""
    m = _FINDS.match(text.replace("’", "'"))
    if m is None:
        return None
    name = m["name"].strip()
    if (app := app_called(name)) is not None:
        return app
    near = alike(name) if m["opens"] else []
    return near[0] if near and likeness(name, near[0]) >= 0.86 else None


def app_called(name: str) -> str | None:
    """The installed app people mean by `name`, under the name Windows has."""
    apps, key = installed(), _key(name)
    if key in apps:
        return apps[key]
    if (real := _HEARD_AS.get(key)) and real in apps:
        return apps[real]
    if (app := next((apps[_key(app)] for app in _CALLED.get(key, ()) if _key(app) in apps), None)) is not None:
        return app
    if key in _SHORT:  # of two versions the later one
        return max((n for k, n in apps.items() if k.startswith(key) or key == "resolve" and k.endswith("resolve")), default=None)
    return None


def _start_apps() -> list[str]:
    """What Windows Search lists as apps, Store apps too. Web links are not."""
    script = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        "Get-StartApps | Where-Object { $_.AppID -like '*!*' } | ForEach-Object { $_.Name }"
    )
    out = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=True,
    )
    return [n.strip() for n in out.stdout.decode("utf-8", "replace").splitlines() if n.strip()][:2000]


def refresh() -> None:
    """Read the Windows app list again, off the event loop (half a second)."""
    global _store_at
    if sys.platform != "win32" or time.monotonic() - _store_at < _KEEP_S:
        return
    _store_at = time.monotonic()

    def read():
        global _store, _seen
        try:
            names = _start_apps()
        except (OSError, subprocess.SubprocessError):
            return
        with _lock:
            _store = {_key(n): n for n in names if len(_key(n)) >= 3 and not _NOT_AN_APP.search(n)}
            _seen = (float("-inf"), {})

    threading.Thread(target=read, name="app-list", daemon=True).start()


def _desktops() -> list[Path]:
    """The user's desktop (where Windows says it is: OneDrive moves it) and
    everybody's."""
    import winreg

    places = [Path(os.environ.get("PUBLIC") or r"C:\Users\Public") / "Desktop"]
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        ) as key:
            places.append(Path(os.path.expandvars(winreg.QueryValueEx(key, "Desktop")[0])))
    except OSError:
        places.append(Path.home() / "Desktop")
    return places


def _shortcuts(files):
    for path in files:
        stem, ext = os.path.splitext(path.name)
        if len(_key(stem)) < 3 or _NOT_AN_APP.search(stem):
            continue
        if ext.lower() == ".url":
            try:
                if path.stat().st_size > 8192 or not _LAUNCHER.search(path.read_text("utf-8", "replace")):
                    continue
            except OSError:
                continue
        elif ext.lower() != ".lnk":
            continue
        yield _key(stem), stem


def installed() -> dict[str, str]:
    """{letters: name} of the apps Windows Search finds: the Start menu, Store
    apps, and the shortcuts on the desktop. Empty off Windows."""
    global _seen
    if sys.platform != "win32":
        return {}
    refresh()
    if time.monotonic() - _seen[0] < _KEEP_S:
        return _seen[1]
    found: dict[str, str] = {}
    for base in (os.environ.get("ProgramData"), os.environ.get("APPDATA")):
        if not base:
            continue
        for folder, _, files in os.walk(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"):
            for key, name in _shortcuts(Path(folder) / f for f in files):
                found.setdefault(key, name)
    for desktop in _desktops():
        try:
            for key, name in _shortcuts(p for p in desktop.iterdir()):
                found.setdefault(key, name)
        except OSError:
            pass
    with _lock:
        for key, name in _store.items():
            found.setdefault(key, name)
        _seen = (time.monotonic(), found)
    return found


def known_names() -> dict[str, str]:
    """The installed apps, and the games only Steam lists."""
    return {k: name for k, (name, _) in games.installed().items()} | installed()


# --------------------------------------------------------------- by its sound

_ALIKE = (
    (r"tch|dge|dj|sch|ch|sh|zh|j|g(?=[eiy])|tu(?=re)", "J"),
    (r"ph|v", "f"),
    (r"qu|ck|q|c(?![eiy])", "k"),
    (r"x", "ks"),
    (r"c|z", "s"),
    (r"th|d", "t"),
    (r"b", "p"),
    (r"gh?", "k"),
    (r"wh", "w"),
    (r"ee|ea|ie|ei|ey|ay|ai|y", "i"),
    (r"oo|ou|ow|u|o", "o"),
    (r"e|a", "a"),
)


def sound(name: str) -> str:
    """Letters that sound alike, written alike: Gesture and Jester meet."""
    s = unicodedata.normalize("NFKD", name.casefold())
    s = re.sub(r"[\W_]", "", "".join(c for c in s if not unicodedata.combining(c)))
    for pattern, alike in _ALIKE:
        s = re.sub(pattern, alike, s)
    return re.sub(r"(.)\1+", r"\1", s)


def likeness(heard: str, name: str) -> float:
    """0 to 1: how alike two names sound, their consonants most of all."""

    def ratio(a, b):
        return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0

    a, b = sound(heard), sound(name)
    bones = [re.sub(r"[aio]", "", s) for s in (a, b)]
    return max(0.45 * ratio(a, b) + 0.35 * ratio(*bones) + 0.2 * ratio(_key(heard), _key(name)), ratio(_key(heard), _key(name)) - 0.02)


def parts(name: str) -> list[str]:
    """What people call a thing by: "Northgard" is "Northgard: Definitive
    Edition", "Bannerlord" is "Mount & Blade II: Bannerlord"."""
    some = [p.strip() for p in re.split(r"\s*[:–—]\s*|\s+-\s+", name) if len(_key(p)) >= 5]
    if (bare := _EDITION_AFTER.sub("", name)) != name and len(_key(bare)) >= 5:
        some.append(bare)  # the Start menu writes it without the colon
    return list(dict.fromkeys([name, *(p for p in some if not _EDITION.fullmatch(p))]))


_EDITION = re.compile(r"(?:the )?(?:\w+ )?(?:edition|remastered|remake|simulator|stock market simulator|goty)", re.I)
_EDITION_AFTER = re.compile(r"[\s:–—-]+(?:the )?(?:definitive|deluxe|ultimate|complete|gold|premium|enhanced|special|game of the year|goty|anniversary) ?(?:edition)?$", re.I)
_NUMBERS = {"one": "1", "two": "2", "too": "2", "to": "2", "three": "3", "four": "4", "for": "4", "five": "5", "deux": "2", "trois": "3", "ii": "2", "iii": "3"}


def numbers(name: str) -> set[str]:
    """The number of a sequel. "Slay the Spire" is not "Slay the Spire 2"."""
    words = re.findall(r"[a-z]+|\d+", name.casefold())
    return {w for w in words if w.isdigit()} | {_NUMBERS[w] for w in words[-1:] if w in _NUMBERS}


def called_like(heard: str, name: str) -> float:
    """How much `heard` sounds like `name`, or like the part it goes by."""
    words = heard.replace("&", " and ").split()
    if len(words) > 1 and words[-1].casefold() in _NUMBERS:
        heard = " ".join([*words[:-1], _NUMBERS[words[-1].casefold()]])  # "Risk of Rain two"
    best = max(likeness(heard, p) - (0.01 if i else 0.0) for i, p in enumerate(parts(name)))
    return best - (0.12 if numbers(name) != numbers(heard) and (numbers(heard) or re.search(r"\d", name)) else 0.0)


def alike(heard: str) -> list[str]:
    """Installed apps that sound like `heard`, the most alike first."""
    if len(_key(heard)) < 3:
        return []
    # "Gester Agents": recognition adds an s, and "app" to what is one.
    said = {heard, re.sub(r"s\b", "", heard), re.sub(r"\s+(?:app|application|game|program)$", "", heard, flags=re.I)}
    key = _key(heard)

    def score(name):
        # "Palworld" when there are four of them: which one is asked.
        return 0.9 if _key(name).startswith(key) else max(called_like(h, name) for h in said)

    scored = sorted(((score(name), name) for name in known_names().values()), reverse=True)
    best = scored[0][0] if scored else 0.0
    return [name for s, name in scored if s >= max(_SOUNDS_LIKE, best - 0.08)][:3]


def did_you_mean(heard: str) -> Question | None:
    """The question to ask when no app is called `heard`. A yes opens it."""
    names = alike(heard)
    if not names or _key(names[0]) == _key(heard):  # "I don't have Steam. Did you mean Steam?"
        return None
    if len(names) == 1:
        question = Question(f"I don't have “{heard}”. Did you mean {names[0]}? Say yes or no.", [("", f"Open {names[0]}")])
    else:
        listed = " ".join(f"{i}. {name}." for i, name in enumerate(names, 1))
        question = Question(
            f"I don't have “{heard}”. Did you mean one of these? {listed} Say its number or “no”.",
            [(name, f"Open {name}") for name in names],
        )
    question.heard = heard
    return question


# "I suppose I'm out of front of the open North Guard": speech that came out
# wrong, with a program's name after "open" at its end. It clicked a search
# result (the user's test of 0.4.4); a question costs one word.
_ENDS_OPENING = re.compile(r"^(?P<lead>.*?)\b(?P<verb>open|launch|start|play|ouvre|ouvrir|lance|lancer)(?: up| the| my| le| la)* (?P<name>[\w'&:. -]{4,40}?)[\s.!]*$", re.I)
_NOT_ASKING = re.compile(r"\b(?:not|don't|didn't|never|no|why|how|when|what|which|who|did|does|do|if|because|you|he|she|they|we|was|were|has|had|have|yesterday|later|tomorrow|tonight|pas|jamais|pourquoi|comment|quand|si|parce|il|elle|on|demain|plus tard)\b", re.I)


def opens_at_the_end(said: str) -> Question | None:
    from . import games

    m = _ENDS_OPENING.match(" ".join(said.replace("’", "'").split()))
    if m is None or len(m["lead"].split()) < 4 or said.rstrip().endswith("?") or _NOT_ASKING.search(m["lead"]):
        return None
    game = games.called(m["name"])
    name = game[0] if game else app_called(m["name"])
    if not name:
        return None
    return Question(f"Did you want me to {'start' if game else 'open'} {name}? Say yes or no.", [("", f"Open {name}")])


# ------------------------------------------------------- names learned by a yes


def _file(cfg) -> Path:
    return Path(cfg.data_dir).expanduser() / "app-names.json"


def learned(cfg) -> dict[str, str]:
    """{letters heard: the app the user said it was}."""
    try:
        data = json.loads(_file(cfg).read_text("utf-8"))
        return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def learn(cfg, heard: str, name: str) -> None:
    known = learned(cfg)
    known.pop(_key(heard), None)
    known[_key(heard)] = name
    path = _file(cfg)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(dict(list(known.items())[-200:]), ensure_ascii=False, indent=1), "utf-8")
        spare.replace(path)
    except OSError:
        pass


def unlearn(cfg, heard: str) -> None:
    known = learned(cfg)
    if known.pop(_key(heard), None) is not None:
        path = _file(cfg)
        try:
            spare = path.with_suffix(".tmp")
            spare.write_text(json.dumps(known, ensure_ascii=False, indent=1), "utf-8")
            spare.replace(path)
        except OSError:
            pass


_MEANS = re.compile(
    r"when i say (?P<said>.{2,60}?),? (?:i mean|it means|that means|i(?: want you to| would like you to)? open|(?:you )?(?:should |must |have to |can )?(?:open|launch)|i want you to open|open|launch)(?: to open)? (?P<app>.{2,60})"
)


def teach(cfg, said: str) -> str | None:
    """"When I say the editor, open Notepad++": kept with the names a yes
    taught. None when it is not that, or no installed app is meant."""
    m = _MEANS.fullmatch(" ".join(said.lower().replace("’", "'").rstrip(" .!").split()))
    if m is None or re.search(r"\bnot\b|n't\b|\b(?:and|then)\b", said):
        return None
    heard = re.sub(r"^(?:open|launch|start) ", "", m["said"]).strip()
    heard = re.sub(r"^(?:the|my) ", "", heard)
    name = re.sub(r"^(?:open|launch|start) ", "", m["app"]).strip()
    app = app_called(re.sub(r"^(?:the|my) ", "", name)) or next((n for k, n in known_names().items() if k == _key(name)), None)
    if app is None or not _key(heard):
        return None
    learn(cfg, heard, app)
    return f"Got it: “open {heard}” opens {app} from now on."


# ---------------------------------------------------------------- the request


def last_said(text: str) -> str:
    """The request without hesitations, and only the last go at it. Words to
    write or send are left alone: they may well hold "I mean"."""
    if _LITERAL.match(text) or len(text) > 400:
        return text
    said = " ".join(_HESITATION.sub("", text).split())
    m = _INSTEAD.match(said)
    if m is None:
        return said or text
    first, last = m["first"].strip(), m["last"].strip()
    if _VERB.match(last):
        return last[0].upper() + last[1:]
    lead = _VERB.search(first)
    if lead is None or len(last.split()) > 12:
        return said
    return f"{first[: lead.end()]} {last}"


def named(text: str) -> str:
    """`Open the app called "Jester Agent".` -> `Open Jester Agent`."""
    short = _NAMED.sub("", text, count=1)
    if short == text:
        return text
    return _QUOTED_LAST.sub(r"\1", short)


# "Every STEM app is a game" (user report).
_STEAM = re.compile(r"\b(?:stem|steem|stim|steams|team's|(?:in |on )?(?:this|the|dis|his) team|this steam)(?= (?:apps?|games?|library|store|friends?|page|window|video)\b)", re.I)


# Discord, as speech recognition writes it: "in this cloud", "put this card
# in full screen", "minimize this curve" (user report). Only where a program
# is meant: something is done with a window, or it is where something is.
_CLOUD = r"(?:this|the|these|dis) ?(?:cloud|clouds|card|cards|curve|cord|chord|court|core|coard|scored?)|discor[ts]?|discards?|disk ?cord|this ?cord|dis ?code"
_AS_A_WINDOW = re.compile(
    rf"\b(?P<verb>(?:open|re-?open|close|quit|launch|start|maximi[sz]e|minimi[sz]e|restore|full ?screen|focus(?: on)?|(?:go|switch)(?: back)? (?:to|on|in|into)|bring (?:back|up)|ouvre|ferme|lance)(?: up)?) (?:{_CLOUD})(?=[\s.!?,]*$|[\s,]+(?:and|then|in|on|to|so|window|app|please|now|again|et|puis)\b)"
    rf"|\b(?P<put>(?:put|make|move|get|take|mets)) (?:{_CLOUD})(?= (?:in|on|to|into|full|en|sur)\b)"
    rf"|\b(?P<where>(?:chat|conversation|convo|channel|server|discussion|message|group|dms?|friends?|this|that|it|app|window|called [\w ]{{2,30}}))(?P<in> (?:in|on|from|sur|dans)) (?:{_CLOUD})(?=[\s.!?,]*$|[\s,]+(?:called|named|and|then|that|which|appel|et)\b)"
    rf"|\b(?P<is>(?:there is|there's|i have) an? (?:chat|conversation|convo|channel|server|discussion|group))(?P<at> (?:in|on)) (?:{_CLOUD})\b",
    re.I,
)


def _discord(text: str) -> str:
    if app_called("discord") is None:
        return text

    def right(m):
        if m["where"]:
            return f"{m['where']}{m['in']} Discord"
        return f"{m['is']}{m['at']} Discord" if m["is"] else f"{m['verb'] or m['put']} Discord"

    return _AS_A_WINDOW.sub(right, text)


# "Now put it in full screen", heard as "Not put it in full screen".
_NOT_NOW = re.compile(r"^(\W*(?:(?:okay|ok|so|and)[\s,]+)*)not (?=(?:open|close|put|go|click|press|play|move|make|type|write|search|scroll|switch|minimi[sz]e|maximi[sz]e|show|take)\b)", re.I)


def _not_now(text: str) -> str:
    return _NOT_NOW.sub(lambda m: f"{m[1]}now ".capitalize() if not m[1] else f"{m[1]}now ", text, count=1)


# "There is a discussion in Discord called Quiet Corner. Open it."
_THERE_IS = re.compile(
    r"^\W*(?:(?:okay|ok|so|now|and|then|well)[\s,]+)*(?:there(?:'s| is| should be)|i(?:'ve got| have| got)|you(?:'ll| will| can| should)? see|il y a|j'ai) (?:an?|the|one|une?|la|le) (?P<what>[\w ]{2,24}?)"
    r"(?P<app> (?:in|on|sur|dans) (?:my |the )?[\w]+(?: (?!called|named|titled|that|which|it's|appel|nomm)[\w]+)?)?,? (?:that is |that's |which is |which's |it's |qui s'appelle |)(?:called|named|titled|appel[ée]e?|nomm[ée]e?|)[ ,]*(?P<name>[^.,;!?]{2,50}?)[.,;!]+ (?:and |so |now |then |please |can you |could you |i want you to |et )*"
    r"(?P<verb>open|go (?:in|on|to|into|inside)|click(?: on)?|press(?: on)?|select|show me|join|ouvre|va (?:dans|sur)|clique(?: sur)?)(?:[- ]?(?: it| that| that one| this one| there| in it| le| la| dessus))?[\s.!?]*$",
    re.I,
)


def _there_is(text: str) -> str:
    m = _THERE_IS.match(text.replace("’", "'"))
    if m is None or not re.search(r"\b(?:called|named|titled|appel|nomm|s'appelle)", text, re.I):
        return text
    return f"{m['verb']} the {m['what'].strip()} called {m['name'].strip()}{(m['app'] or '').rstrip()}"


_GO_ON = re.compile(r"\W*(?:(?:okay|ok|so|please|now|can you|could you|i want you to)[\s,]+)*go (?:and|an|in|on|to|into|onto|back to|back on) (?:the |my )?(?P<name>[\w.'&+-]+(?: [\w.'&+-]+){0,3}?)(?: app)?[\s.!?]*", re.I)


def _go_on(text: str) -> str | None:
    """"Go and Steam", "go and discard" (user report): "go on" and the name of
    an app, as they were heard. Only for a name one app has or sounds like."""
    m = _GO_ON.fullmatch(text)
    if m is None:
        return None
    name = m["name"]
    if (app := app_called(name)) is not None:
        return app
    if len(name.split()) > 1 or len(name) < 5 or name.lower() in SITES or name.lower() in _FOLDERS:
        return None
    near = [n for n in known_names().values() if likeness(name, n) >= 0.88]
    return near[0] if len(near) == 1 else None


# "Minimize the Apollo app", as it was written on the user's PC: "up a roll",
# "the upper up", "up row up", "the Apollo up".
_ITS_WINDOW = re.compile(
    r"^(?P<verb>\W*(?:(?:okay|ok|so|now|please|and|no|well|but|just|can you|could you|i want you to)[\s,]+)*(?:minimi[sz]e|maximi[sz]e|bring back|un-?minimi[sz]e|restore|hide|r[ée]duis|agrandis))"
    r"\s+(?:the |my |l'|ta |ton )?(?:(?:your (?:own )?|ta |ton )?(?:fen[êe]tre|window|app)(?<=[a-z]{3})(?: of your own)?|a ?p[ao]l+ow?(?: (?:up|app|window))?|up a (?:roll|row|low|lo)(?: (?:up|app|window))?|up row(?: up)?|upper (?:up|app))[\s.!?]*$",
    re.I,
)
_YOUR = re.compile(r"\b(?:your|ta|ton)\b|p[ao]l|\bup\b|\bupper\b", re.I)


# "Put Blender in WorkSession 5", "WordSpace 3": the place with a number.
_SPACES = re.compile(r"\b(?!work ?(?:spaces?|stations?|shops?)\b)(?:work|word|world|walk) ?(?:sessions?|space|spice|spaces|place|stations?|stage|shops?)\b(?=[\s,]*(?:number |num[ée]ro )?(?:\d|one|two|three|four|five|six|seven|eight|nine|to|too|for|un|deux|trois|quatre|cinq|sept|huit|neuf)\b[\s.!?,]*(?:$|please|now|and\b))", re.I)


# ------------------------------------------------------------- a strong accent
#
# "Close ze window", "Scroll done", "Workspace tree": what speech recognition
# writes for a French accent. Only whole commands are put right, never a word
# inside of what is dictated, searched for or told.

_LEADS = r"(?P<lead>\W*(?:(?:okay|ok|so|please|now|and|can you|could you|just|no)[\s,]+)*)"
_TAIL = r"(?P<tail>(?: please| now| for me| a bit| a little)*[\s.!?]*)"
_ACT = {
    "close": r"clothes|cloths|clothe|clause|claus|claws|cloze|clos|glose|clothing", "open": r"hopen|oh pen|o pen|oben|hoping", "mute": r"moot|mutt|moote|mewt|meute", "unmute": r"un ?moot|a mute|on mute|en mute", "pause": r"poze|pose|paws|posed|pores|pauze|pows",
    "minimize": r"mini ?mice|minimise|mini mize|minim eyes", "maximize": r"maxi ?mice|maximise|maxi mize", "play": r"plait|pley|plez", "stop": r"stup|stope", "resume": r"rezume|re zoom",
}  # fmt: skip
_ACTS = {k: re.compile(rf"{_LEADS}(?:{v})(?= )", re.I) for k, v in _ACT.items()}
_OF = {  # what may stand after a verb that was heard wrong
    "close": r"(?:the |this |that |my |all )?(?:window|windows|tab|tabs|tap|app|program|page|it|this|that|everything)|[A-Z][\w ]{2,24}", "open": r".{2,40}", "mute": r"(?:the |this |my )?(?:sound|volume|music|video|pc|computer|discord|spotify|it|microphone|mic)", "unmute": r"(?:the |this |my )?(?:sound|volume|music|video|pc|computer|discord|spotify|it|microphone|mic)",
    "pause": r"(?:the |this |that )?(?:music|video|song|sound|movie|film|spotify|youtube|it|this|that)", "minimize": r".{2,30}", "maximize": r".{2,30}", "play": r"(?:the )?(?:music|video|song|next|previous).*", "stop": r"(?:the )?(?:music|video|song|game|it|this|that)", "resume": r"(?:the )?(?:music|video|song|it)",
}  # fmt: skip
_COMMANDS = r"(?:open|close|minimi[sz]e|maximi[sz]e|mute|unmute|pause|play|stop|resume|move|put|show|hide|scroll|go|switch|click|press|focus|turn|delete|erase|save|copy|select|make|read|skip|send|take|find|bring|clear|draw)"
_Z = {"ze": "the", "zee": "the", "za": "the", "zis": "this", "dis": "this", "diss": "this", "zat": "that", "dat": "that", "zese": "these", "dese": "these", "zose": "those", "dose": "those", "zem": "them", "zere": "there", "zer": "there", "wiz": "with", "wis": "with"}
_NUM = {
    "one": "won|wan", "two": "too|to|tu|tow", "three": "tree|free|sree|tri|trey|zree", "four": "for|fore|far|foe", "five": "fife|fiv|hive|fine", "six": "sex|sick|sics|seeks|six's", "seven": "sven|heaven|seventh|saven", "eight": "ate|eat|hate|height|ait|it", "nine": "nein|line|mine|nice|nin",
}  # fmt: skip
_TENS = {"ten": "then|tan|den", "twenty": "twenti|tventy|plenty", "thirty": "tirty|sirty|thirsty|dirty|turty|terty|certy|serty", "forty": "fourty|forti|faulty", "fifty": "fifthy|fivety|fifti", "sixty": "sixthy|sexty|sixti", "seventy": "seventi|sevendy", "eighty": "hate tea|ati|heighty|ady", "ninety": "ninty|nineti|ninedy", "hundred": "ondred|hundret|undred|and red"}
_PLACE = r"(?:go to |open |switch to |show |move (?:it|this|that|the window) to |put (?:it|this|that) (?:on|in|to) )?(?:the )?(?:work ?spaces?|work ?stations?|word ?space|works? pace)(?: number)?"
_LEVEL = r"(?:(?:set|put|turn|make|change) )?(?:the |my )?(?:volume|sound|brightness|light)(?: up| down)?(?: (?:at|to|on|2|two|too))?"
_WHOLE = [
    (re.compile(rf"{_LEADS}(?:scroll|scrol|scrawl|squirrel|skroll|scrolled|school|crawl) (?:it |the page |a bit |a little )?(?:done|dawn|don|town|don't|damn|dow|down){_TAIL}", re.I), "scroll down"),
    (re.compile(rf"{_LEADS}(?:scroll|scrol|scrawl|squirrel|skroll|scrolled|school|crawl) (?:it |the page |a bit |a little )?(?:hup|app|op|hop|upp|cup|up){_TAIL}", re.I), "scroll up"),
    (re.compile(rf"{_LEADS}(?:go|goat|coat) (?:bag|bak|beck|bach|buck|pack|bac){_TAIL}", re.I), "go back"),
    (re.compile(rf"{_LEADS}what time (?:is|it's|his) (?:hit|eat|eet|is it|heat|hits|its|it's){_TAIL}", re.I), "what time is it"),
    (re.compile(rf"{_LEADS}(?:play |skip to )?(?:the )?(?P<w>next|previous|last) (?:sung|son|sang|sun|zong|sons){_TAIL}", re.I), "{w} song"),
    (re.compile(rf"{_LEADS}(?:necks|nest|nix|neck's|nixed) (?P<w>song|video|track|tab|page){_TAIL}", re.I), "next {w}"),
    (re.compile(rf"{_LEADS}(?P<w>(?:open|close|reopen|duplicate|go to|switch to|new|next|previous|last|other)(?: (?:a|the|this|that|my|another|new|next|previous|last|other|current|first|second|third))*) (?:tap|tub|tape|tabb|tapp|dab|taps|(?<=new )top){_TAIL}", re.I), "{w} tab"),
]


# "Open.carre.", "Go in, Steam.", "Open, Viande, En poche.": a pause in the
# middle of it, written as a full stop. They went to the model (4 to 6 s).
_PAUSED = re.compile(r"^(?P<lead>\W*(?:(?:okay|ok|so|please|now|and|can you|could you)[\s,.]+)*)(?P<verb>open|go in|go to|go into|go on|launch|start|switch to|close|click on|click|ouvre|ferme|va sur|va dans|clique sur|lance)[.,…]+\s*(?=\w)(?P<rest>[^.!?]{2,40}[\s.!?]*)$", re.I)
# "When I want Discord, you need to open Discord.": it is said because it is
# wanted now, and it is the same program twice.
_WHENEVER = re.compile(
    r"^\W*(?:(?:okay|ok|so|no|and|but)[\s,]+)*(?:when(?:ever)?|if|quand|si) (?:i want|i ask for|i say|i need|je veux|je dis) (?:to (?:open|see|use) )?(?P<a>[\w' ]{2,30}?),? (?:then )?(?:(?:you|tu) )?(?:(?:need to|have to|should|must|just|dois|devrais) )*(?P<verb>open|start|launch|ouvres?|ouvrir|lances?|lancer) (?:up )?(?P<b>[\w' ]{2,30}?|it|that)[\s.!]*$",
    re.I,
)


# "You need to close Discord.": a request, with a longer beginning.
_YOU_SHOULD = re.compile(r"^\W*(?:(?:okay|ok|so|now|then|and|alright)[\s,]+)*you (?:just )?(?:need to|have to|should|must|gotta|ought to) (?:now )?(?P<do>(?:open|close|click|press|scroll|minimi[sz]e|maximi[sz]e|mute|unmute|pause) (?:[^\s,?]+ ?){1,7})$", re.I)


def _whole(said: str) -> str:
    if (m := _PAUSED.match(said)) and not re.match(r"(?:it|this|that|and|then|the \w+,)\b", m["rest"], re.I):
        said = f"{m['lead']}{m['verb']} {re.sub(r', *', ' ', m['rest'])}"
    if (m := _WHENEVER.match(said)) and (m["b"].casefold() in ("it", "that") or _key(m["a"]) == _key(m["b"])):
        said = f"Open {m['a']}"
    if m := _YOU_SHOULD.match(said):
        said = m["do"][0].upper() + m["do"][1:]
    return said


def accent(text: str) -> str:
    """The command a strong accent was most likely meant as, else `text`."""
    if (better := _whole(" ".join(text.replace("’", "'").split()))) != " ".join(text.replace("’", "'").split()):
        text = better
    said = " ".join(text.replace("’", "'").split())
    if not said or len(said.split()) > 9 or _LITERAL.match(said) and not re.match(r"\W*(?:(?:please|can you|could you) )?put (?:the |my )?(?:volume|sound|brightness|light|window|it|this|that)\b", said, re.I):
        return text
    for pattern, means in _WHOLE:
        if (m := pattern.fullmatch(said)) and not re.fullmatch(r"(?:open|go to|switch to) (?:a|the|the last|my) (?:top|tap|tape|tub)", m[0].strip(" .!?"), re.I):
            g = {k: v or "" for k, v in m.groupdict().items()}
            said = f"{g['lead']}{means.format(w=g.get('w', ''))}{g['tail']}"
            break
    if m := re.match(rf"{_LEADS}{_COMMANDS}\b", said, re.I):
        said = said[: m.end()] + re.sub(r"\b(?:" + "|".join(_Z) + r")\b(?=[ .!?]|$)", lambda z: _Z[z[0].casefold()], said[m.end() :], flags=re.I)
    for verb, heard in _ACTS.items():
        if m := heard.match(said):
            rest = re.sub(r"\b(?:" + "|".join(_Z) + r")\b", lambda z: _Z[z[0].casefold()], said[m.end() :].strip(), flags=re.I)
            if re.fullmatch(_OF[verb], re.sub(r"(?: please| now)*[\s.!?]*$", "", rest)):
                said = f"{m['lead']}{verb if m['lead'].strip() else verb.capitalize()} {rest}"
                said = re.sub(r"\b(close|open)( (?:a|the|this|that|my|new))+ tap\b", lambda t: t[0][:-3] + "tab", said, flags=re.I)
            break
    for place, numbers in ((_PLACE, _NUM), (_LEVEL, _TENS)):
        if m := re.fullmatch(rf"{_LEADS}(?P<p>{place}) (?P<n>[a-z][a-z ']*?)(?P<per>(?: ?percent| ?%)?){_TAIL}", said, re.I):
            if number := next((n for n, heard in numbers.items() if re.fullmatch(heard, m["n"], re.I)), None):
                said = f"{m['lead']}{m['p']} {number}{m['per']}{m['tail']}"
    return text if said == " ".join(text.replace("’", "'").split()) else said


def surely(heard: str) -> str | None:
    """The one installed program that is meant by a name that is on this PC
    nowhere: "stim", "not bad", "Spotty fi". Any other is far less alike; a
    wrong guess costs "close it", a question costs more."""
    if len(_key(heard)) < 4:
        return None
    said = {heard, re.sub(r"\s+(?:app|application|game|program)$", "", heard, flags=re.I)}
    scored = sorted(((max(called_like(h, n) for h in said), n) for n in set(known_names().values())), reverse=True)
    if not scored or scored[0][0] < 0.78 or len(scored) > 1 and scored[0][0] - scored[1][0] < 0.12:
        return None
    return scored[0][1]


def repair(text: str, known: dict[str, str] | None = None) -> str:
    """`text`, or the request to open an app it was most likely meant as.
    `known`: the names a yes taught (learned)."""
    text = accent(text)
    if (its := _ITS_WINDOW.match(text)) and _YOUR.search(text[its.end("verb") :]):
        return f"{its['verb'].strip()} Apollo"
    if re.fullmatch(r"\W*(?:claus|clause|claws|clothes|cloths|clothe) your ?self[\s.!?]*", text, re.I):
        return "Close yourself"
    text = _SPACES.sub("workspace", text)
    text = re.sub(r"(?<=\w) dot (com|org|net|io|fr|ca|tv|gg|dev)\b", r".\1", named(last_said(text)), flags=re.I)
    if mets := re.match(r"\s*mais (?=\S)", text, flags=re.I):
        # "Mets la vidéo suivante", heard as "Mais la vidéo suivante".
        from . import everyday

        said = "Mets " + text[mets.end() :]
        if (found := everyday.match(said, "Brave")) is not None and found.kind in ("control", "button"):
            return said
    if (glued := re.match(r"(?:Open|open|Launch|Start)(?=[A-Z])", text)) and app_called(text[glued.end() :].strip(" .!?")):
        text = f"{glued[0]} {text[glued.end():]}"  # "OpenChat GPT"
    text = _STEAM.sub(lambda m: (m[0].split()[0] + " " if m[0].lower().startswith(("in ", "on ")) else "") + "Steam", _there_is(_not_now(_discord(text))))
    if (app := _go_on(text)) is not None:
        return f"Go on {app}"
    if (right := re.match(r"\W*(?:(?:okay|ok|so|now|please|and)[\s,]+)*(?P<w>right|rite|ride)\s+(?=\S)", text, re.I)) is not None:
        from . import rewrite

        said = text[: right.start("w")] + "write " + text[right.end() :]
        if rewrite.composes(said) is not None:
            return said
    m = _OPEN.match(text.strip())
    if m is None or len(text) > 80:
        return text
    verb, name = " ".join(m["verb"].lower().split()), m["name"].strip()
    name = re.sub(r"^(?:the|my)\s+", "", name, flags=re.I)
    if verb not in _VERBS and verb not in _HEARD_AS_OPEN:
        return text
    key, apps = _key(name), known_names()
    if key in apps:
        # "MFG Supermotion" is "MFG SUPER MOTION": the name Windows has.
        return text if verb in _VERBS and " ".join(name.casefold().split()) == " ".join(apps[key].casefold().split()) else f"Open {apps[key]}"
    if app := app_called(name):
        return f"Open {app}"
    if name.lower() in SITES:
        return text if verb in _VERBS else f"Open {name}"
    if known and (app := known.get(key)) and _key(app) in apps:
        return f"Open {app}"
    if len(key) < 4 or key in _FOLDERS or any(k.startswith(key) for k in apps):
        return text
    near = [k for k in apps if difflib.SequenceMatcher(None, key, k).ratio() >= _CLOSE_ENOUGH]
    return f"Open {apps[near[0]]}" if len(near) == 1 else text
