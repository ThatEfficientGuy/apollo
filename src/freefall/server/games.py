"""Games: which open window is one, and the ones Steam has installed.

"Close this game" found no window called "game" (user report), and "every
Steam app is a game" was kept as a note nothing read. A program that runs from
a game library is a game, without being told. "Remember that X is a game" adds
one, and the user's word on Steam apps counts for the tools Steam has too.

Steam's own pages and games open through Steam's links, from a fixed list and
the ids in Steam's own files: no words from a request ever go into one."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

from ..instant import InstantError

_KEEP_S = 300.0
_LIBRARY = re.compile(
    r"[\\/](?:steamapps[\\/]common|epic games|xboxgames|gog galaxy[\\/]games|gog games|riot games|ubisoft game launcher[\\/]games|ea games|battle\.net games|itch[\\/]apps)[\\/]",
    re.I,
)
# In those folders, and no game: the shops themselves and the tools Steam has.
_NO_GAME = re.compile(
    r"^(?:blender|godot\w*|krita|aseprite|obs(?:32|64)?|wallpaper(?:32|64)?|ui32|ui64|soundpad|vrserver|vrmonitor|epicgameslauncher|riotclient\w*|galaxyclient\w*|unrealeditor|retroarch)$",
    re.I,
)
# Listed by Steam, and nothing to play.
_NOT_LISTED = re.compile(r"\b(?:redistributables?|dedicated server|runtime|proton|sdk|soundtrack)\b", re.I)
GAME = r"(?:(?:steam |video ?)?games?|jeux?(?: vid[ée]os?)?)"

_PAGES = {
    "library": "steam://open/games",
    "store": "steam://store",
    "friends": "steam://open/friends",
    "downloads": "steam://open/downloads",
    "settings": "steam://open/settings",
    "big picture": "steam://open/bigpicture",
}
_PAGE_NAMES = (
    ("library", r"(?:games? )?librar(?:y|ies)|biblioth[eèé](?:que|k|c)(?: de jeux)?|my games|mes jeux|list of (?:my )?games|games list"),
    ("store", r"(?:game )?store|shop|magasin|boutique"),
    ("friends", r"friends?(?: list)?|amis|liste d'amis"),
    ("downloads", r"downloads?(?: page| list)?|t[ée]l[ée]chargements?"),
    ("settings", r"settings?|preferences|param[èe]tres"),
    ("big picture", r"big picture(?: mode)?"),
)
_GO = r"(?:open|show(?: me)?|go (?:to|on|in|into|back to)|launch|bring up|take me to|switch to|click(?: on)?|ouvre|montre(?:[- ]moi)?|affiche|va (?:sur|dans|[àa])|vas (?:sur|dans))"

_seen: tuple[float, dict[str, tuple[str, str]]] = (float("-inf"), {})


def key(name: str) -> str:
    return re.sub(r"[\W_]", "", name.casefold())


# --------------------------------------------------------------- Steam's files


def _steam() -> Path | None:
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            path = Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        return None
    return path if path.is_absolute() else None


def read(steam: Path) -> dict[str, tuple[str, str]]:
    """{letters: (name, id)} of what Steam has installed, from its own files."""
    try:
        listed = (steam / "steamapps" / "libraryfolders.vdf").read_text("utf-8", "replace")
    except OSError:
        return {}
    found: dict[str, tuple[str, str]] = {}
    folders = [steam, *(Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', listed))]
    for folder in dict.fromkeys(folders):
        try:
            manifests = list((folder / "steamapps").glob("appmanifest_*.acf"))
        except OSError:
            continue  # a drive that is not connected
        for manifest in manifests[:3000]:
            number = re.fullmatch(r"appmanifest_(\d{1,10})\.acf", manifest.name)
            try:
                name = re.search(r'"name"\s+"([^"]{1,120})"', manifest.read_text("utf-8", "replace"))
            except OSError:
                continue
            if number and name and not _NOT_LISTED.search(name[1]) and key(name[1]):
                found.setdefault(key(name[1]), (name[1], number[1]))
    return found


def installed() -> dict[str, tuple[str, str]]:
    global _seen
    if time.monotonic() - _seen[0] >= _KEEP_S:
        steam = _steam()
        _seen = (time.monotonic(), read(steam) if steam else {})
    return _seen[1]


def called(name: str) -> tuple[str, str] | None:
    """(name, id) of the Steam game people mean: its whole name, or the part
    before the colon when only one game starts so ("Northgard")."""
    have, k = installed(), key(re.sub(rf"^(?:the |le |la )?{GAME} ", "", name.strip(), flags=re.I))
    if not k:
        return None
    if k in have:
        return have[k]
    short = [v for v in have.values() if k in {key(part) for part in re.split(r"\s*[:–—]\s*", v[0])}]
    if len(short) == 1 and len(k) >= 4:
        return short[0]
    return sounds(name)


SURE, APART = 0.86, 0.12


def sounds(name: str) -> tuple[str, str] | None:
    """The one game that sounds like this: "Northcard", "North Guard" and
    "NorthGuard" for Northgard went to Google and to clicks nobody asked for
    (the user's test, 2026-12-23). Less sure than that is asked about
    (misheard.did_you_mean)."""
    from . import misheard

    said = re.sub(rf"^(?:the |le |la )?{GAME} | {GAME}$", "", name.strip(" .!?"), flags=re.I)
    if len(key(said)) < 5 or len(said.split()) > 7 or misheard.app_called(said) is not None or said.casefold() in misheard.SITES:
        return None
    plain = key(said.replace("&", " and "))
    begin = [v for v in installed().values() if key(v[0].replace("&", " and ")).startswith(plain)]
    if len(begin) == 1:
        return begin[0]  # "Kerbal", "Deep Rock", "Mount and Blade"
    scored = sorted(((misheard.called_like(said, v[0]), v) for v in installed().values()), reverse=True)
    if not scored or scored[0][0] < SURE or len(scored) > 1 and scored[0][0] - scored[1][0] < (0.05 if misheard.numbers(said) or misheard.numbers(scored[1][1][0]) else APART):
        return None
    return scored[0][1]


def page(phrase: str, in_steam: bool) -> str | None:
    """The page of Steam that is asked for. Without "Steam" in the request,
    only when Steam is in front: every program has settings."""
    m = re.fullmatch(rf"{_GO} (?:the |my |a |la |le |les |ma |mon |mes |l')?(?P<what>.+)", phrase)
    if m is None:
        return None
    what = m["what"]
    bare = re.sub(r"(?:^(?:steam(?:'s)?|the|my) |(?: (?:of|in|on|de|dans|sur))? steam$| (?:page|tab|window|section)$)", "", what)
    bare = re.sub(r"(?:^(?:steam(?:'s)?|the|my) |(?: (?:of|in|on|de|dans|sur))? steam$)", "", bare).strip()
    if "steam" not in what.split() and not in_steam and "steam's" not in what:
        return None
    return next((name for name, said in _PAGE_NAMES if re.fullmatch(said, bare)), None)


def start(link: str) -> None:
    """Hand Steam one of its own links."""
    if not re.fullmatch(r"steam://(?:rungameid/\d{1,10}|store|open/[a-z]+)", link):
        raise InstantError("That is not a link of Steam. Nothing was opened.")
    if sys.platform != "win32":
        raise InstantError("Steam is only opened on Windows.")
    try:
        os.startfile(link)
    except OSError as exc:
        raise InstantError("Windows could not open Steam. Is it installed?") from exc


def page_link(name: str) -> str:
    return _PAGES[name]


# ------------------------------------------------------------------- windows


def program(handle) -> str:
    """The full path of the program a window belongs to, "" when unknown."""
    if sys.platform != "win32" or not isinstance(handle, int) or handle <= 0:
        return ""
    import ctypes
    from ctypes import wintypes

    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    kernel.OpenProcess.restype = wintypes.HANDLE
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(wintypes.HWND(handle), ctypes.byref(pid))
    if not pid.value:
        return ""
    process = kernel.OpenProcess(0x1000, False, pid.value)  # read its name, nothing else
    if not process:
        return ""
    try:
        size = wintypes.DWORD(1024)
        name = ctypes.create_unicode_buffer(size.value)
        return name.value if kernel.QueryFullProcessImageNameW(wintypes.HANDLE(process), 0, name, ctypes.byref(size)) else ""
    finally:
        kernel.CloseHandle(wintypes.HANDLE(process))


def is_game(window: dict, taught: dict) -> bool:
    process, title = window.get("processName") or "", key(window.get("title") or "")
    if {key(process), title} & set(taught.get("games", ())):
        return True
    path = program(window.get("handle"))
    from_library = bool(_LIBRARY.search(path))
    if _NO_GAME.fullmatch(process):
        return from_library and bool(taught.get("every_steam_app")) and "steamapps" in path.lower()
    return from_library or (bool(title) and title in installed())


# ---------------------------------------------------------- what the user said

_EVERY_STEAM_APP = re.compile(rf"(?:every|all|any|each|tou(?:te)?s les|chaque)(?: of)?(?: the| my)? ?steam (?:apps?|applications?|programs?|things?) (?:is|are|count as|sont|est)(?: an?| des| un)? {GAME}s?")
_ONE_IS = re.compile(rf"(?P<name>.{{2,60}}?) (?:is|are|est)(?: also| aussi)? (?:an?|une?|my|mon) {GAME}")


def _file(cfg) -> Path:
    return Path(cfg.data_dir).expanduser() / "games.json"


def taught(cfg) -> dict:
    try:
        data = json.loads(_file(cfg).read_text("utf-8"))
        games = [g for g in data.get("games", []) if isinstance(g, str)][:200]
        return {"games": games, "every_steam_app": data.get("every_steam_app") is True}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def teach(cfg, said: str) -> str | None:
    """What to answer when `said` is about what counts as a game, else None."""
    said = " ".join(said.lower().replace("’", "'").rstrip(" .!").split())
    known = {"games": [], "every_steam_app": False} | taught(cfg)
    if _EVERY_STEAM_APP.fullmatch(said):
        known["every_steam_app"] = True
        reply = "Got it: every Steam app is a game. Say “close the game” and I close the one that is open."
    elif m := _ONE_IS.fullmatch(said):
        name = re.sub(r"^(?:the |my |le |la )", "", m["name"]).strip()
        if name in {"it", "this", "that", "life", "ça", "c'"} or not key(name):
            return None
        known["games"] = list(dict.fromkeys([*known["games"], key(name)]))[-200:]
        reply = f"Got it: {name} is a game. “Close the game” closes it too."
    else:
        return None
    path = _file(cfg)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(known, ensure_ascii=False, indent=1), "utf-8")
        spare.replace(path)
    except OSError as exc:
        raise InstantError("I couldn't write that down, so I won't remember it.") from exc
    return reply
