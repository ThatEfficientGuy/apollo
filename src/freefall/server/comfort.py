"""Small things of an ordinary day that need no look at the screen: the sound
of one program, two windows side by side, a program that hangs, the clipboard,
and "tell me when the download is finished"."""

from __future__ import annotations

import asyncio
import ctypes
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from ..instant import InstantError, Intent
from .questions import Question

_I = re.I
_NUMBER = r"(?P<n>\d{1,3})(?: ?%| percent| pour ?cent)?"
_NOT_A_PROGRAM = re.compile(
    r"^(?:it|this|that|me|you|him|her|them|everything|all|yourself|(?:the |my |this |that |le |la |mon |ma |ce |cette )?(?:video|music|song|sound|volume|audio|pc|computer|laptop|mic|microphone|micro|screen|tab|page|track|playback|movie|film|speakers?|headphones?|son|musique|vid[ée]o|chanson|ordinateur|[ée]cran|onglet|brightness|light|lights|heat|temperature|luminosit[ée]|notifications?|conversation|chat|channel|server|call|window|friends?)|[çc]a|tout|toi|moi)$",
    _I,
)
_SOUND = r"(?:the |my |le |la )?(?:volume|sound|audio|music|son|musique)"
_OF = rf"(?:{_SOUND} (?:of|on|in|from|for|de|du|sur|dans) )?(?:the |my |le |la )?(?P<app>[\w][\w+' .-]{{1,30}}?)(?:'s)?(?: (?:volume|sound|audio|app|program|music))?"
_MUCH = r"(?P<much>(?: ?(?:just |only )?(?:a (?:little|tiny)(?: bit)?|a bit|slightly|a lot|way|much|more|even more|un peu(?: plus)?|beaucoup|encore))*)"
_SOUNDS = (
    ("unmute", rf"(?:un-?mute|un-?silence|turn (?:the )?(?:sound|volume) (?:back )?on (?:for|of|in|on)|turn on (?:the )?(?:sound|volume) (?:of|for|in|on)|remets le son (?:de|sur|dans)|r[ée]active(?: le son de)?) {_OF}"),
    ("mute", rf"(?:mute|silence|turn off (?:the )?(?:sound|volume) (?:of|for|in|on)|turn (?:the )?(?:sound|volume) off (?:for|of|in|on)|coupe(?: le)? son (?:de|sur|dans)|coupe le son d[eu]|rends muet) {_OF}"),
    ("set", rf"(?:(?:set|put|turn|bring|change|lower|raise|mets|r[èe]gle|baisse|monte) {_OF} (?:down |up )?(?:to|at|[àa]) {_NUMBER}|(?P<app3>[\w][\w+' .-]{{1,30}}?) (?:volume|sound|son) (?:to |at |[àa] )?(?P<n3>\d{{1,3}})(?: ?%| percent)?|{_SOUND} (?:of|de|du) (?P<app2>[\w][\w+' .-]{{1,30}}?) (?:to |at |[àa] )?(?P<n2>\d{{1,3}})(?: ?%| percent)?)"),
    ("down", rf"(?:turn down|lower|quieten|decrease|reduce|baisse|diminue) {_OF}{_MUCH}|(?:turn|bring) {_OF.replace('?P<app>', '?P<app2>')} down{_MUCH.replace('?P<much>', '?P<much2>')}|make {_OF.replace('?P<app>', '?P<app3>')}{_MUCH.replace('?P<much>', '?P<much3>')} (?:quieter|less loud|lower)|{_OF.replace('?P<app>', '?P<app4>')} is (?:way |much |far |a (?:little|bit) )?too loud"),
    ("up", rf"(?:turn up|raise|increase|monte|augmente) {_OF}{_MUCH}|(?:turn|bring) {_OF.replace('?P<app>', '?P<app2>')} up{_MUCH.replace('?P<much>', '?P<much2>')}|make {_OF.replace('?P<app>', '?P<app3>')}{_MUCH.replace('?P<much>', '?P<much3>')} louder|{_OF.replace('?P<app>', '?P<app4>')} is (?:way |much |far |a (?:little|bit) )?too (?:quiet|low)|i can(?:'t|not) hear (?P<app5>[\w][\w+' .-]{{1,30}}?)"),
)  # fmt: skip

_A = r"(?:the |my |le |la )?(?P<a>[\w][\w+' .-]{1,34}?)"
_B = r"(?:the |my |le |la )?(?P<b>[\w][\w+' .-]{1,34}?)"
_LEFT = r"(?:on|to|at|[àa]) (?:the |my |la )?(?:left|gauche)(?: (?:side|half))?(?: of (?:the |my )?screen)?"
_RIGHT = r"(?:on|to|at|[àa]) (?:the |my |la )?(?:right|droite)(?: (?:side|half))?(?: of (?:the |my )?screen)?"
_PUT = r"(?:(?:put|place|snap|move|show|open|have|i want|mets|place)(?: me)? )?"
_AND = r",?(?: and| et|,)? "
_SIDES = (
    ("ab", rf"{_PUT}{_A} {_LEFT}{_AND}{_B} {_RIGHT}"),
    ("ba", rf"{_PUT}{_A} {_RIGHT}{_AND}{_B} {_LEFT}"),
    ("ab", rf"(?:split|divide|share|partage)(?: up)? (?:the |my |l')?(?:screen|[ée]cran) (?:between|with|entre) {_A} (?:and|et) {_B}"),
)
_BOTH = re.compile(
    r"(?:put|place|arrange|tile|show|make|set|mets)(?: me)? (?:(?:them|these|those|both|the two|the 2|les(?: deux)?)(?: (?:windows?|apps?|programs?|fen[êe]tres?))?|(?:the |my |these |both (?:the )?|all (?:the )?|les )?(?:two |2 |deux )?(?:windows|apps|programs|fen[êe]tres)) (?:side by side|next to each other|c[ôo]te [àa] c[ôo]te)|split (?:the |my )?screen|split screen"
)
_SWAP = re.compile(r"(?:swap|switch|exchange|flip|invert|inverse|[ée]change)(?: around)? (?:(?:the |these |both |les )*(?:two |2 |deux )?(?:windows|apps|programs|sides|places|fen[êe]tres)|them(?: around)?)(?: around)?|(?:swap|switch) (?:the )?(?:left and (?:the )?right|right and (?:the )?left)")
_THIS = r"(?:(?:it|this|that|[çc]a)(?: (?:one|window|app|program))?|(?:the|this|that|my|la|cette) (?:window|app|program|fen[êe]tre))"
_WINDOW = r"(?:the|this|that|my|la|cette) (?:window|app|program|fen[êe]tre)"  # "make it bigger" may be the text, or a cube
_SHAPE = (
    ("float", rf"(?:make|let|set|have) {_THIS} (?:float|floating|loose)|(?:float|un-?tile) {_THIS}|(?:take|get) {_THIS} out of the (?:tiles|tiling|grid)|fais flotter {_THIS}"),
    ("tile", rf"(?:tile|dock) {_THIS}|(?:make|set) {_THIS} (?:tiled|tile(?: again)?)|(?:put|place) {_THIS} (?:back )?in(?:to)? the (?:tiles|tiling|grid)|(?:stop|un-?)float(?:ing)? {_THIS}"),
    ("wider", rf"(?:make|get) {_WINDOW}(?: a (?:little|bit)| much| a little bit)? (?:wider|larger|bigger)|(?:widen|enlarge) {_WINDOW}|give {_WINDOW} more (?:room|space)|[ée]largis {_WINDOW}"),
    ("narrower", rf"(?:make|get) {_WINDOW}(?: a (?:little|bit)| much| a little bit)? (?:narrower|smaller|thinner)|(?:shrink|narrow) {_WINDOW}|r[ée]tr[ée]cis {_WINDOW}"),
    ("taller", rf"(?:make|get) {_WINDOW}(?: a (?:little|bit)| much| a little bit)? (?:taller|higher)"),
    ("shorter", rf"(?:make|get) {_WINDOW}(?: a (?:little|bit)| much| a little bit)? (?:shorter|lower|less (?:tall|high))"),
)  # fmt: skip

_KILL = re.compile(
    r"(?:force[- ]?(?:close|quit|stop|kill)|kill|terminate|force (?:the )?closing(?: of)?|end (?:the )?(?:task|process)(?: of| for)?|tue|force (?:l'arr[êe]t|la fermeture) (?:de|d')) (?:the |my |le |la )?(?P<app>[\w][\w+' .-]{1,30}?)(?: (?:app|program|process|task))?"
    r"|(?:the |my )?(?P<app2>[\w][\w+' .-]{1,30}?) (?:is |has |est )?(?:frozen|froze|stuck|crashed|hanging|hung|not responding|not answering|doesn't respond|bloqu[ée]e?|plant[ée]e?|fig[ée]e?|ne r[ée]pond (?:plus|pas))(?:[,.]? ?(?:close|kill|stop|end|quit|force[- ]close|ferme|tue)(?:[- ](?:it|le|la))?)?"
)
_CLIP = (
    ("read", r"(?:what(?:'s| is| do i have| have i got)|read(?: me)?|show(?: me)?|tell me what(?:'s| is)) (?:in |on )?(?:the |my )?(?:clipboard|clip board)|what (?:did i|have i) (?:just )?cop(?:y|ied)|what(?:'s| is) copied|(?:qu'est[- ]ce (?:que j'ai copi[ée]|qu'il y a dans (?:le |mon )?presse[- ]papiers?)|lis (?:le |mon )?presse[- ]papiers?)"),
    ("clear", r"(?:clear|empty|clean|vide) (?:the |my |le |mon )?(?:clipboard|clip board|presse[- ]papiers?)"),
)  # fmt: skip
_GAME = r"(?:the |my |le |mon )?(?:steam )?(?:(?:game |steam )?(?:download|update|install(?:ation)?|t[ée]l[ée]chargement|mise [àa] jour)|game|jeu|file|fichier|steam)s?"
_WAIT = re.compile(
    rf"(?:tell|warn|notify|alert|let|call|pr[ée]viens|dis)(?:[- ]?moi| me)?(?: know)? (?:when|once|as soon as|quand|d[èe]s que|lorsque) (?P<what>{_GAME}) (?:is|are|has|have|est|sont)?(?: been)? ?(?:finished|done|over|complete(?:d)?|ready|downloaded|finish(?:es)?|ends?|installed|fini[es]?|termin[ée]e?s?|pr[êe]te?|t[ée]l[ée]charg[ée]e?)(?: (?:downloading|installing|updating))?"
)
_HOW_FAR = re.compile(rf"(?:how(?:'s| is| far is| far along is)|where is|is|check) (?P<what>{_GAME})(?: (?:doing|going|coming along|at|finished|done|ready|downloaded|over)(?: yet)?)?|how (?:much|long) (?:is )?(?:left|remains|more|until)(?: (?:on|of|for|in|to))? (?P<what2>{_GAME})|o[ùu] en est (?P<what3>{_GAME})")


def _program(name: str) -> str | None:
    """The program that is meant: one he knows, or a word for one that may be
    open. None for "it", "the video", "my mic"."""
    from . import misheard

    name = re.sub(r"^(?:the|my|le|la|l') ?", "", name.strip(" .'"), flags=_I)
    if not name or _NOT_A_PROGRAM.match(name):
        return None
    if known := misheard.app_called(name):
        return known
    from .windows_tasks import _CALLED, _key

    return name if _key(name) in _CALLED or re.fullmatch(r"(?:game|jeu)", name, _I) else None


def match(said: str) -> Intent | None:
    """`said` as extras.match reads it: lower case, no "please"."""
    pc = lambda name, *args: Intent("pc", text="extra", keys=(name, *args))  # noqa: E731
    for what, pattern in _SOUNDS:
        if m := re.fullmatch(pattern, said):
            found = m.groupdict()
            app = next((v for k, v in found.items() if k.startswith("app") and v), "")
            much = next((v for k, v in found.items() if k.startswith("much") and v), "")
            if (app := _program(app)) is None:
                continue
            if what == "set":
                n = int(found.get("n") or found.get("n2") or found.get("n3"))
                return pc("sound", app, str(min(n, 100)))
            step = 40 if re.search(r"lot|way|much|beaucoup", much) else 12 if re.search(r"little|bit|slight|tiny|peu", much) else 25
            return pc("sound", app, {"up": f"+{step}", "down": f"-{step}"}.get(what, what))
    for order, pattern in _SIDES:
        if (m := re.fullmatch(pattern, said)) and not re.search(r"\b(?:cube|sphere|text|image|picture|column|word)s?\b", said):
            a, b = m["a"], m["b"]
            return pc("side by side", *((a, b) if order == "ab" else (b, a)))
    if _BOTH.fullmatch(said):
        return pc("both", "sides")
    if _SWAP.fullmatch(said):
        return pc("both", "swap")
    for what, pattern in _SHAPE:
        if re.fullmatch(pattern, said):
            return pc("shape", what)
    if (m := _KILL.fullmatch(said)) and (app := _program(m["app"] or m["app2"])):
        return pc("kill", app)
    for what, pattern in _CLIP:
        if re.fullmatch(pattern, said):
            return pc("clip", what)
    if m := _WAIT.fullmatch(said):
        return pc("download", "tell", "steam" if re.search(r"steam|game|jeu", m["what"]) else "")
    if m := _HOW_FAR.fullmatch(said):
        return pc("download", "how", "steam" if re.search(r"steam|game|jeu", m["what"] or m["what2"] or m["what3"]) else "")
    return None


# --------------------------------------------------------------- the sound


async def _processes(app: str) -> list[str]:
    """The process names of a program: of its open windows, else what it is
    known to be called."""
    from . import windows_tasks as tasks

    rows = await tasks.windows()
    if re.fullmatch(r"(?:game|jeu)", app, _I):
        front, found = await tasks.game_windows(None, rows)
        return [str(w.get("processName")) for w in (front or found)[:1]]
    exact, _ = tasks.find([w for w in rows if tasks._is_ordinary(w)], app.casefold())
    names = {str(w.get("processName")).casefold() for w in exact}
    key = tasks._key(app)
    names |= {key, *tasks._CALLED.get(key, set())} | {p for p, n in tasks._PRODUCT.items() if tasks._key(n) == key}
    return sorted(n for n in names if n)


async def set_sound(app: str, what: str) -> str:
    from . import everyday

    names = await _processes(app)
    name = app[:1].upper() + app[1:]
    if not names:
        raise InstantError("No game is running.")
    reply = await everyday.control("sound", "|".join(names), what)
    if not reply.get("ok"):
        if reply.get("error") == "no_sound":
            everything = await everyday.control("sound", "*", "state")
            heard = sorted({str(r.get("program")).capitalize() for r in everything.get("lines", ()) if r.get("active")})
            raise InstantError(f"{name} makes no sound right now, so Windows has no volume for it." + (f" These do: {', '.join(heard[:5])}." if heard else ""))
        raise InstantError(everyday._CANT.get(str(reply.get("error")), f"Windows did not change the sound of {name}."))
    lines = reply.get("lines") or [{}]
    line = next((r for r in lines if r.get("active")), lines[0])
    if line.get("muted"):
        return f"{name} is muted."
    return f"{name} has its sound back, at {round(line.get('level', 0))}%." if what == "unmute" else f"{name} at {round(line.get('level', 0))}%."


# ------------------------------------------------------------- the windows


async def _here(tasks) -> list[dict]:
    """The windows on the screen now, from left to right."""
    here = next((w for w in await tasks.spaces() if w.get("hasFocus")), None)
    rows = [w for w in await tasks.windows() if tasks._is_ordinary(w) and w.get("state", {}).get("type") != "minimized"]
    if here is not None and here.get("children"):
        rows = [w for w in rows if tasks.inside(here, w["id"])]
    return sorted(rows, key=lambda w: (w.get("x") or 0, w.get("y") or 0))


async def both(session, what: str) -> str:
    from . import extras
    from . import windows_tasks as tasks

    rows = await _here(tasks)
    if len(rows) < 2:
        raise InstantError(f"Only {tasks.app_name(rows[0]) if rows else 'nothing'} is open here. Say which two: “put Brave on the left and Discord on the right”.")
    front = [w for w in rows if w.get("hasFocus")]
    two = rows if len(rows) == 2 else sorted([*(front or rows[:1]), next(w for w in rows if w not in (front or rows[:1]))], key=lambda w: w.get("x") or 0)
    if what == "swap":
        two = two[::-1]
    return await extras.beside(session, two[0], two[1])


async def shape(session, what: str) -> str:
    from . import windows_tasks as tasks

    window = await tasks.window_called("this window", session)
    tasks.check(session)
    name = tasks.app_name(window)
    if what in ("float", "tile"):
        if not tasks.tiles():
            return "Windows are free to move already." if what == "float" else "On this PC windows are not tiled. Say “put it on the left” instead."
        await tasks.cli("command", "--id", window["id"], "set-floating" if what == "float" else "set-tiling")
        return f"{name} floats now." if what == "float" else f"{name} is back in the tiles."
    side, by = {"wider": ("width", "+8%"), "narrower": ("width", "-8%"), "taller": ("height", "+8%"), "shorter": ("height", "-8%")}[what]
    before = window.get(side)
    if tasks.tiles():
        await tasks.cli("command", "--id", window["id"], "resize", f"--{side}={by}")
    else:
        from . import desktop

        await asyncio.to_thread(desktop.resize, int(window["handle"]), side, 1.15 if by[0] == "+" else 0.87)
    for _ in range(10):
        await asyncio.sleep(0.06)
        now = next((w for w in await tasks.windows() if w.get("id") == window["id"]), {})
        if now.get(side) != before:
            return f"{name} is {what} now."
    return f"{name} fills its place already. Put another window next to it, or say “make it float” first."


# ------------------------------------------------------- a program that hangs


def _end(pid: int) -> None:
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
    subprocess.run([str(exe), "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=10, creationflags=0x08000000)


async def kill(session, app: str) -> str:
    from . import windows_tasks as tasks

    rows = [w for w in await tasks.windows() if tasks._is_ordinary(w) and not tasks.is_own(w)]
    if re.fullmatch(r"(?:game|jeu)", app, _I):
        front, found = await tasks.game_windows(session, rows)
        exact = front or found[:1]
    else:
        exact, maybe = tasks.find(rows, app.casefold())
        exact = exact or maybe[:1]
    if not exact:
        raise InstantError(f"{app} has no open window. Say “open the task manager” to see everything that runs.")
    name = tasks.app_name(exact[0])
    if tasks._process(exact[0]) in ("explorer", "glazewm", "zebar"):
        raise InstantError(f"{name} belongs to Windows itself, so I leave it alone.")

    async def sure(asked_of):
        tasks.check(asked_of)
        user = ctypes.WinDLL("user32")
        for w in exact:
            pid = ctypes.c_ulong()
            user.GetWindowThreadProcessId(ctypes.c_void_p(int(w["handle"])), ctypes.byref(pid))
            if pid.value > 4:
                await asyncio.to_thread(_end, pid.value)
        for _ in range(30):
            await asyncio.sleep(0.1)
            left = {w.get("id") for w in await tasks.windows()}
            if not any(w["id"] in left for w in exact):
                return f"{name} is closed."
        return f"Windows did not let me close {name}. It may run as administrator."

    named = "; ".join(tasks.label(w) for w in exact[:4])
    many = f" It has {len(exact)} windows open: {named}. All of them close." if len(exact) > 1 else ""
    raise Question(f"Force {name} to close?{many} What is not saved in it is lost. Say yes or no.", [("", sure)])


# ------------------------------------------------------------ the clipboard


def _clipboard(clear: bool = False) -> str | None:
    """The text on it; None when it holds something else. `clear` empties it."""
    from ctypes import wintypes as w

    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user.GetClipboardData.restype = w.HANDLE
    kernel.GlobalLock.restype, kernel.GlobalLock.argtypes = ctypes.c_void_p, [w.HANDLE]
    kernel.GlobalUnlock.argtypes = [w.HANDLE]
    for _ in range(20):
        if user.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        raise InstantError("Another program holds the clipboard right now. Try again.")
    try:
        if clear:
            user.EmptyClipboard()
            return ""
        if user.IsClipboardFormatAvailable(15):
            return "\x00files"
        if not (h := user.GetClipboardData(13)):
            return "\x00picture" if user.IsClipboardFormatAvailable(2) or user.IsClipboardFormatAvailable(8) else None
        if not (p := kernel.GlobalLock(h)):
            return None
        try:
            return ctypes.wstring_at(p)
        finally:
            kernel.GlobalUnlock(h)
    finally:
        user.CloseClipboard()


def put(text: str) -> None:
    """Text on the clipboard, for the next paste."""
    from ctypes import wintypes as w

    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    kernel.GlobalAlloc.restype, kernel.GlobalAlloc.argtypes = w.HANDLE, [w.UINT, ctypes.c_size_t]
    kernel.GlobalLock.restype, kernel.GlobalLock.argtypes = ctypes.c_void_p, [w.HANDLE]
    kernel.GlobalUnlock.argtypes = kernel.GlobalFree.argtypes = [w.HANDLE]
    user.SetClipboardData.restype, user.SetClipboardData.argtypes = w.HANDLE, [w.UINT, w.HANDLE]
    data = text.encode("utf-16-le") + b"\0\0"
    for _ in range(20):
        if user.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        raise InstantError("Another program holds the clipboard right now. Try again.")
    try:
        user.EmptyClipboard()
        h = kernel.GlobalAlloc(2, len(data))
        ctypes.memmove(kernel.GlobalLock(h), data, len(data))
        kernel.GlobalUnlock(h)
        if not user.SetClipboardData(13, h):
            kernel.GlobalFree(h)
            raise InstantError("Windows did not take it on the clipboard. Try again.")
    finally:
        user.CloseClipboard()


async def clip(what: str) -> str:
    text = await asyncio.to_thread(_clipboard, what == "clear")
    if what == "clear":
        return "The clipboard is empty."
    if text in (None, ""):
        return "The clipboard is empty."
    if text.startswith("\x00"):
        return {"files": "Files are copied. Go where they belong and say “paste”.", "picture": "A picture is copied."}[text[1:]]
    return f"This is copied: “{text.strip()[:1500]}{'…' if len(text.strip()) > 1500 else ''}”"


# ------------------------------------------------------------- the downloads

_PARTLY = (".crdownload", ".part", ".partial", ".opdownload", ".download")


def _going_on(folder: Path) -> dict[Path, int]:
    """Files a browser is still writing."""
    try:
        return {p: p.stat().st_size for p in folder.iterdir() if p.suffix.lower() in _PARTLY}
    except OSError:
        return {}


def steam_downloads() -> dict[str, tuple[str, float]]:
    """{number: (game, share that is there)} of what Steam still downloads."""
    from . import games

    out: dict[str, tuple[str, float]] = {}
    if (steam := games._steam()) is None:
        return out
    try:
        listed = (steam / "steamapps" / "libraryfolders.vdf").read_text("utf-8", "replace")
    except OSError:
        return out
    folders = {steam, *(Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', listed))}
    for folder in folders:
        try:
            manifests = list((folder / "steamapps").glob("appmanifest_*.acf"))
        except OSError:
            continue
        for path in manifests:
            try:
                text = path.read_text("utf-8", "replace")
            except OSError:
                continue
            field = lambda k, t=text: (re.search(rf'"{k}"\s+"([^"]*)"', t) or [None, ""])[1]  # noqa: E731
            need, have = (int(field(k) or 0) for k in ("BytesToDownload", "BytesDownloaded"))
            if need and have < need:
                out[field("appid")] = (field("name"), have / need)
    return out


_waits: set[asyncio.Task] = set()


async def download(session, what: str, whose: str) -> str:
    from . import extras, pc

    folder = extras._known("downloads")
    files = await asyncio.to_thread(_going_on, folder)
    games_ = await asyncio.to_thread(steam_downloads) if whose == "steam" or not files else {}
    if not files and not games_:
        return "I see no download going on, neither in your Downloads folder nor in Steam."
    named = [f"{name}, {share:.0%}" for name, share in games_.values()]
    if what == "how":
        big = [f"{p.stem if not p.stem.startswith('Unconfirmed') else 'a file'}, {size / 1024**2:.0f} MB so far" for p, size in files.items()]
        return "Still going on: " + "; ".join([*named, *big][:4]) + ". Say “tell me when it's finished”."

    async def watch():
        there, playing = set(files), dict(games_)
        quiet = 0
        while there or playing:
            await asyncio.sleep(3)
            left = await asyncio.to_thread(_going_on, folder)
            for gone in there - set(left):
                there.discard(gone)
                if not files or gone.with_suffix("").exists() or not there:
                    pc._sound()
                    name = gone.stem if gone.with_suffix("").exists() else ""
                    await pc._tell(f"The download is finished{f': {name}' if name else ''}.")
            if playing:
                now = await asyncio.to_thread(steam_downloads)
                for number in [n for n in playing if n not in now]:
                    quiet += 1
                    pc._sound()
                    await pc._tell(f"Steam is done with {playing.pop(number)[0]}.")

    task = asyncio.get_running_loop().create_task(watch())
    _waits.add(task)
    task.add_done_callback(_waits.discard)
    return "Okay, I tell you when " + (named[0].split(",")[0] + " is there." if named and not files else "the download is finished." if len(files) == 1 else "they are finished.")


async def run(session, name: str, *args: str) -> str:
    if sys.platform != "win32":
        raise InstantError("That works on Windows only.")
    if name == "sound":
        return await set_sound(*args)
    if name == "both":
        return await both(session, *args)
    if name == "shape":
        return await shape(session, *args)
    if name == "kill":
        return await kill(session, *args)
    if name == "clip":
        return await clip(*args)
    return await download(session, *args)
