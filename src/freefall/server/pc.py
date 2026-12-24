"""Small things about the computer that need no look at the screen: a timer, a
screenshot, the battery, what is playing, a page of Windows' settings, the
lock. The model has no clock and no sensors: asked, it made an answer up or
clicked around for half a minute.

Turning the computer off is always asked in words first, and leaves 30 seconds
in which "cancel" or "stop" calls it off."""

from __future__ import annotations

import asyncio
import ctypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from ..instant import InstantError, Intent
from . import facts, games, machine
from .questions import Question

_NUMBERS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())} | {
    "a": 1, "an": 1, "twenty": 20, "thirty": 30, "forty": 40, "forty-five": 45, "fifty": 50, "sixty": 60, "ninety": 90, "half an": 0.5, "a couple of": 2,
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "quinze": 15, "vingt": 20, "trente": 30, "quarante": 40, "une demi": 0.5,
}  # fmt: skip
_N = r"(?:\d{1,3}(?:[.,]\d)?|" + "|".join(sorted(map(re.escape, _NUMBERS), key=len, reverse=True)) + ")"
_UNIT = r"(?:seconds?|secs?|secondes?|minutes?|mins?|hours?|heures?)"
_LONG = rf"{_N}[ -]{_UNIT}(?:(?: and| et)? {_N}[ -]{_UNIT})?(?: and a half| et demie?)?"
_TIMER = re.compile(
    rf"(?:(?:set|start|put|create|make|give me|mets|lance|d[ée]marre)(?:[- ]moi)? )?(?:(?:a|an|the|my|un|une|le) )?(?:"
    rf"(?:timer|countdown|alarm|minuteur|minuterie|compte [àa] rebours)(?: (?:for|of|in|to|de|pour|dans))? (?P<a>{_LONG})(?: from now)?|(?P<b>{_LONG}) (?:timer|countdown|alarm))"
    r"(?: (?:for|to|called|named|pour) (?P<what>.{2,80}))?"
)
_REMIND = (
    re.compile(rf"(?:remind me|tell me|let me know|rappelle[- ]moi|pr[ée]viens[- ]moi) (?:in|after|dans) (?P<a>{_LONG})(?: (?:to|that|about|of|de|d'|que) ?(?P<what>.{{2,120}}))?"),
    re.compile(rf"(?:remind me|rappelle[- ]moi) (?:to |that |about |de |d'|que )(?P<what>.{{2,120}}?) (?:in|after|dans) (?P<a>{_LONG})"),
    re.compile(rf"wake me(?: up)? in (?P<a>{_LONG})"),
)
_ANY_TIMER = r"(?:(?:the|my|all|every|le|les|mes|mon|all the|all my) )*(?:timers?|countdowns?|reminders?|alarms?|minuteurs?|rappels?)"
_PAGES = (  # (what people call it, ms-settings page, can be "turned on")
    (r"bluetooth", "bluetooth", True),
    (r"wi-?fi", "network-wifi", True),
    (r"(?:network|internet|r[ée]seau)", "network-status", False),
    (r"night ?(?:light|mode)|[ée]clairage nocturne", "nightlight", True),
    (r"(?:dark|light) (?:mode|theme)|colou?rs?|themes?|mode sombre", "colors", True),
    (r"airplane mode|mode avion", "network-airplanemode", True),
    (r"sound|audio|speakers?|son", "sound", False),
    (r"display|screen|resolution|monitor|affichage|[ée]cran", "display", False),
    (r"notifications?", "notifications", True),
    (r"(?:windows )?updates?|mises? [àa] jour", "windowsupdate", False),
    (r"power|battery|sleep|alimentation|batterie", "powersleep", False),
    (r"mouse|souris", "mousetouchpad", False),
    (r"storage|stockage", "storagesense", False),
    (r"(?:installed )?apps(?: and features)?|applications", "appsfeatures", False),
    (r"startup(?: apps)?|d[ée]marrage", "startupapps", False),
    (r"default apps?|applications par d[ée]faut", "defaultapps", False),
    (r"background|wallpaper|fond d'[ée]cran", "personalization-background", False),
    (r"language|region|langue", "regionlanguage", False),
    (r"date and time|date|time|heure", "dateandtime", False),
    (r"printers?|imprimantes?", "printers", False),
    (r"microphone|mic", "privacy-microphone", False),
    (r"taskbar|barre des t[âa]ches", "taskbar", False),
)
_SETTINGS = re.compile(
    r"(?:open|show(?: me)?|go to|take me to|ouvre|affiche|va dans)(?: up)? (?:(?:the|my|les|mes) )?(?:(?:windows|pc|computer(?:'s)?) )?(?:(?P<a>.+?) settings|settings (?:for|of) (?:the |my )?(?P<b>.+)|param[èe]tres (?:de |du |d'|de la |de l')?(?P<c>.+))"
)
_SWITCH = re.compile(r"(?:(?:turn|switch) (?:on|off) (?:the |my )?(?P<a>.+)|(?:turn|switch) (?:the |my )?(?P<b>.+) (?:on|off)|(?:enable|disable|activate|deactivate|active|d[ée]sactive) (?:the |my |le |la |l')?(?P<c>.+))")
_THE_PC = r"(?:(?:the|my|this|le|la|mon) )?(?:computer|pc|machine|laptop|ordinateur|ordi|windows)"
_ASKED = (
    ("lock", rf"lock (?:{_THE_PC}|(?:the |my )?(?:screen|session))|verrouille {_THE_PC}|verrouille l'(?:[ée]cran|ordinateur)"),
    ("off", rf"(?:shut ?down|shut off|turn off|power off|switch off) {_THE_PC}|(?:shut|turn|power|switch) {_THE_PC} (?:down|off)|[ée]teins (?:{_THE_PC}|l'(?:ordinateur|ordi))"),
    ("restart", rf"(?:restart|reboot) {_THE_PC}|red[ée]marre (?:{_THE_PC}|l'(?:ordinateur|ordi))"),
    ("stay on", r"(?:cancel|abort|stop|don't|annule) (?:the |l')?(?:shut ?down|restart|reboot|arr[êe]t|red[ée]marrage)"),
    ("screenshot", r"(?:take|make|grab|do|fais|prends)(?: me)? (?:a |an |another |une )?(?:screen ?shot|screen ?grab|capture d'[ée]cran|picture of (?:the|my) screen)(?: of (?:the|my) (?:whole |entire |full )?screen)?|screen ?shot(?: this| it)?"),
    ("screenshot window", r"(?:take|make|grab)(?: me)? (?:a |an )?screen ?shot of (?:this|the|my|that)(?: current)? (?:window|app|page|game|tab)|screen ?shot (?:this|the) (?:window|app|page|game)"),
    ("battery", r"(?:what's|what is|how's|how is|how much|check|show me) ?(?:the |my )?(?:battery(?: level| life| percentage| left)?)(?: do i have(?: left)?| (?:is )?left| at)?|(?:combien de|il reste combien de) batterie.*"),
    ("memory", r"how much (?:ram|memory) (?:do i have|have i got|is (?:there|used|free|left|available)|am i using)(?: left| free)?|(?:what's|check) (?:the |my )?(?:ram|memory)(?: usage)?|combien (?:de ram|de m[ée]moire) .{2,20}"),
    ("disk", r"how much (?:disk |storage |free |hard drive )?(?:space|storage) (?:do i have|have i got|is (?:there|free|left|available))(?: left| free)?(?: on (?:my|the) .{2,20})?|(?:check|what's) (?:the |my )?(?:disk|storage)(?: space| usage)?|combien (?:d'espace|de place) .{2,30}"),
    ("playing", r"what(?:'s| is) (?:(?:currently |now )?playing|this (?:song|video|music|track)(?: called)?|the (?:name|title) of (?:this|the) (?:song|video|music|track))(?: right now)?|what (?:song|video|music|track) is (?:this|that|playing|it)(?: called)?|what am i (?:listening to|watching)|(?:c'est quoi|quelle est) (?:cette |la )?(?:chanson|musique|vid[ée]o)"),
    ("games", rf"(?:what|which) (?:steam )?games (?:do i have|have i got|are installed|can i play)(?: (?:installed|on steam|on this pc))?|(?:list|show me) (?:all )?my (?:installed )?games|(?:open|launch|start|play) (?:a|any|some) game|(?:quels|c'est quoi les) jeux .{2,30}|lance un jeu"),
    ("timers", rf"(?:how (?:much time|long)|combien de temps)(?: is| do i have| reste)?(?: (?:left|remaining|t-il))?(?: (?:on|for|sur) {_ANY_TIMER})?|(?:check|show me|list|what are) {_ANY_TIMER}|(?:what|which) (?:timers|reminders) (?:do i have|are (?:set|running))"),
    ("no timers", rf"(?:cancel|stop|delete|remove|clear|turn off|annule|arr[êe]te|supprime) {_ANY_TIMER}"),
)  # fmt: skip
_LEAST, _MOST_S, _MOST = 1, 24 * 3600, 20


def seconds(said: str) -> int:
    total = last = 0.0
    for n, unit in re.findall(rf"({_N})[ -]({_UNIT})", said):
        value = _NUMBERS[n] if n in _NUMBERS else float(n.replace(",", "."))
        last = 3600 if unit[0] == "h" else 60 if unit[0] == "m" else 1
        total += value * last
    if re.search(r"(?:and a half|et demie?)$", said):
        total += last / 2
    return round(total)


def in_words(s: float) -> str:
    s = max(0, round(s))
    parts = [(s // 3600, "hour"), (s % 3600 // 60, "minute"), (s % 60 if s < 3600 else 0, "second")]
    return " and ".join(f"{n} {unit}{'s' * (n != 1)}" for n, unit in parts if n) or "0 seconds"


def match(phrase: str) -> Intent | None:
    """`phrase` as windows_tasks.match reads it: lowercase, no "please"."""
    if (m := _TIMER.fullmatch(phrase)) or (m := next((m for p in _REMIND if (m := p.fullmatch(phrase))), None)):
        found = m.groupdict()
        long = seconds(found.get("a") or found.get("b") or "")
        if _LEAST <= long <= _MOST_S:
            return Intent("pc", text="timer", keys=(str(long), found.get("what") or ""))
        return None
    if facts.answer(phrase) is not None:
        return Intent("pc", text="fact", keys=(phrase,))
    if (asked := machine.understood(phrase)) is not None:
        return Intent("pc", text="machine", keys=asked)
    for what, said in _ASKED:
        if re.fullmatch(said, phrase):
            return Intent("pc", text=what)
    if re.fullmatch(r"(?:open|show me|go to) (?:the |my )?(?:windows|pc|computer) settings", phrase):
        return Intent("pc", text="settings", keys=("",))
    for pattern, switch in ((_SETTINGS, False), (_SWITCH, True)):
        if m := pattern.fullmatch(phrase):
            name = m["a"] or m["b"] or m["c"]
            for called, page, turns in _PAGES:
                if re.fullmatch(called, name) and (turns or not switch):
                    return Intent("pc", text="switch" if switch else "settings", keys=(page,))
    if m := re.fullmatch(r"(?:what time is it|what's the time|what is the time|quelle heure est[- ]il|il est quelle heure) (?:in|at|[àa]|au|en) (?P<q>.{2,40})", phrase):
        from .everyday import google

        return Intent("open", text=google(f"time in {m['q']}"))
    return None


# ------------------------------------------------------------------- timers


def _sound() -> None:
    if sys.platform != "win32":
        return
    import winsound

    try:
        winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
    except RuntimeError:
        pass  # a computer without sound


# {task: (when it ends, what it is for)}. Of the brain, not of a session: the
# app ends its session after each typed request, and the timer goes on.
_timers: dict[asyncio.Task, tuple[float, str]] = {}
_sessions: list = []  # those that can say it, the newest last


def joined(session) -> None:
    from . import extras

    _sessions.append(session)
    extras.bring_back(session)


def left(session) -> None:
    if session in _sessions:
        _sessions.remove(session)


_NOTICE_S = 25


def _notice(text: str) -> None:
    """A small window at the top of the screen, over the others. It cannot
    take the keyboard: what is being typed goes on where it was. A click
    closes it, or 25 seconds."""
    from ctypes import wintypes as w

    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    user.CreateWindowExW.restype = w.HWND
    user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    user.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    gdi.CreateFontW.restype = w.HFONT
    width, height = min(760, 180 + 11 * len(text)), 76
    x = (user.GetSystemMetrics(0) - width) // 2
    # Over all, in no list of windows, never active; centred text, one border.
    hwnd = user.CreateWindowExW(0x8 | 0x80 | 0x8000000, "STATIC", text, 0x80000000 | 0x800000 | 0x1 | 0x200 | 0x100, x, 48, width, height, None, None, None, None)
    if not hwnd:
        return
    font = gdi.CreateFontW(-22, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    user.SendMessageW(hwnd, 0x30, font or 0, 1)
    user.ShowWindow(w.HWND(hwnd), 4)  # shown, not activated
    user.SetTimer(w.HWND(hwnd), 1, _NOTICE_S * 1000, None)
    msg = w.MSG()
    while user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message in (0x113, 0x201):  # its time is up, or a click
            break
        user.DispatchMessageW(ctypes.byref(msg))
    user.DestroyWindow(w.HWND(hwnd))
    gdi.DeleteObject(w.HFONT(font))


def _box(text: str) -> None:
    if sys.platform == "win32":
        threading.Thread(target=_notice, args=(text[:120],), daemon=True).start()


async def _tell(text: str) -> None:
    """In a small window of Windows' own, over the others: the panel may be
    closed, and a reminder nobody sees is none. Also a line in Freefall."""
    _box(text)
    for session in reversed(_sessions):
        try:
            return await session.emit("say", text=text)
        except Exception:  # its connection is going away
            continue


def _yours(what: str) -> str:
    """"Call my mom" is said back as "call your mom"."""
    swap = {"my": "your", "me": "you", "i": "you", "i'm": "you're", "mine": "yours", "myself": "yourself", "i've": "you've"}
    return " ".join(swap.get(w, w) for w in what.split())


def set_timer(long: int, what: str, done=None) -> str:
    if len(_timers) >= _MOST:
        raise InstantError(f"There are {_MOST} timers already. Say “cancel the timers” first.")
    what = _yours(what)

    async def ring():
        # In pieces: one long sleep does not count the hours the PC slept.
        ends = time.time() + long
        while (left := ends - time.time()) > 0:
            await asyncio.sleep(min(left, 30))
        if done:
            done()
        _sound()
        await _tell(f"Reminder: {what}." if what else f"Time's up: {in_words(long)}.")
        await asyncio.sleep(3)
        _sound()

    job = asyncio.create_task(ring())
    _timers[job] = (time.monotonic() + long, what)
    job.add_done_callback(lambda j: (_timers.pop(j, None), j.cancelled() or j.exception()))
    at = (datetime.now() + timedelta(seconds=long)).strftime("%H:%M")
    return f"Okay, in {in_words(long)}{f' ({at})' if long >= 300 else ''}{f' I remind you: {what}' if what else ' I tell you'}. It only works while Apollo is open."


def cancel_timers() -> int:
    now = time.monotonic()
    running = [job for job, (end, _) in _timers.items() if end > now]
    for job in running:
        job.cancel()
        _timers.pop(job, None)
    return len(running)


# -------------------------------------------------------------------- facts


class _Memory(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("load", ctypes.c_uint32), *((n, ctypes.c_uint64) for n in ("total", "free", "a", "b", "c", "d", "e"))]


class _Power(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_uint8), ("flag", ctypes.c_uint8), ("percent", ctypes.c_uint8), ("saver", ctypes.c_uint8), ("left", ctypes.c_uint32), ("full", ctypes.c_uint32)]


def memory() -> str:
    m = _Memory(size=ctypes.sizeof(_Memory))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise InstantError("Windows did not say how much memory there is.")
    gb = 1024**3
    return f"{m.total / gb:.0f} GB of memory, {(m.total - m.free) / gb:.1f} GB in use and {m.free / gb:.1f} GB free."


def battery() -> str:
    p = _Power()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(p)) or p.flag == 255:
        raise InstantError("Windows did not say how the battery is.")
    if p.flag & 128 or p.percent > 100:
        return "This computer has no battery: it runs on mains power."
    left = f", about {in_words(p.left // 60 * 60)} left" if p.ac == 0 and p.left < 360000 else ""
    return f"The battery is at {p.percent}%{', charging' if p.flag & 8 else ''}{left}."


def disks() -> str:
    said = []
    for letter in "CDEFGH":
        try:
            use = shutil.disk_usage(f"{letter}:\\")
        except OSError:
            continue
        said.append(f"{letter}: {use.free / 1e9:.0f} GB free of {use.total / 1e9:.0f} GB")
    return "; ".join(said) + "." if said else "I could not read the disks."


def playing(rows: list[dict]) -> str:
    """From the titles of the open windows. They are only said, never obeyed."""
    for w in sorted(rows, key=lambda w: not w.get("hasFocus")):
        title, process = " ".join((w.get("title") or "").split()), (w.get("processName") or "").lower()
        if process == "spotify" and " - " in title:
            return f"This is “{title[:150]}”, on Spotify."
        if m := re.fullmatch(r"(?:\(\d+\+?\) )?(.+) - YouTube(?: Music)? - .+", title):
            return f"This is “{m[1][:150]}”, on YouTube."
    return "I don't see a song or a video in the open windows."


# ------------------------------------------------------------------ actions


def _pictures() -> Path:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            path = Path(os.path.expandvars(winreg.QueryValueEx(k, "My Pictures")[0]))
    except OSError:
        path = Path.home() / "Pictures"
    return (path if path.is_dir() else Path.home() / "Pictures") / "Screenshots"


def screenshot(window: dict | None = None) -> str:
    from PIL import ImageGrab

    box = None
    if window is not None:
        x, y, w, h = (int(window.get(k) or 0) for k in ("x", "y", "width", "height"))
        if w < 10 or h < 10:
            raise InstantError("I could not tell where that window is.")
        box = (x, y, x + w, y + h)
    folder = _pictures()
    path = folder / f"Apollo {datetime.now():%Y-%m-%d %H-%M-%S}.png"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        ImageGrab.grab(bbox=box, all_screens=box is not None).save(path)
    except OSError as exc:
        raise InstantError("Windows did not let me take a screenshot.") from exc
    return f"Saved in your Pictures, in Screenshots: “{path.name}”."


def _start(uri: str) -> None:
    if not re.fullmatch(r"ms-settings:[a-z-]*", uri):
        raise InstantError("That is not a page of Windows' settings.")
    os.startfile(uri)


def _shutdown(*args: str) -> bool:
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "shutdown.exe"
    return subprocess.run([str(exe), *args], capture_output=True, timeout=10, creationflags=0x08000000).returncode == 0


_off: list[asyncio.Task] = []  # the countdown, or the hour it was planned for


def call_off(session, planned: bool = False) -> bool:
    """"Cancel" or "stop" while the computer is about to turn off. `planned`:
    also when that is later ("cancel the shutdown")."""
    soon = time.monotonic() < getattr(session, "turning_off", 0.0)
    if not soon and not (planned and any(not t.done() for t in _off)):
        return False
    session.turning_off = 0.0
    for task in _off:
        task.cancel()
    _off.clear()
    return True


def _count_down(session, restart: bool, wait: float = 0.0) -> None:
    """The 30 seconds are counted here: with a delay of its own (/t 30)
    Windows closes programs by force, unsaved work and all. At once (/t 0) a
    program with unsaved work can still stop it, as from the Start menu."""
    for task in _off:
        task.cancel()
    _off.clear()

    async def go():
        ends = time.time() + wait
        while (left := ends - time.time()) > 0:
            await asyncio.sleep(min(left, 20))
        if wait:
            _sound()
            await _tell(f"The computer {'restarts' if restart else 'turns off'} in 30 seconds. Say “cancel” to keep it on.")
        for s in {id(s): s for s in (session, *_sessions)}.values():
            s.turning_off = time.monotonic() + 30
        await asyncio.sleep(30)
        if not await asyncio.to_thread(_shutdown, "/r" if restart else "/s", "/t", "0"):
            await _tell("Windows refused. Nothing was turned off.")

    _off.append(asyncio.create_task(go()))
    session.turning_off = time.monotonic() + 30 if not wait else 0.0


async def turn_off_at(session, at: datetime, restart: bool) -> str:
    from .windows_tasks import check

    check(session)
    wait = (at - datetime.now()).total_seconds()
    if wait <= 0:
        return await _turn_off(session, restart)
    _count_down(session, restart, wait)
    return f"Okay, the computer {'restarts' if restart else 'turns off'} at {at:%H:%M}, if Apollo is open. Say “cancel the shutdown” to keep it on."


async def _turn_off(session, restart: bool) -> str:
    from .windows_tasks import check

    check(session)
    _count_down(session, restart)
    return f"The computer {'restarts' if restart else 'turns off'} in 30 seconds. Say “cancel” to keep it on."


async def run(session, intent) -> str | None:
    """What to say; None: the planner does the rest on the screen."""
    from . import windows_tasks as tasks

    what = intent.text
    if what == "extra":
        from . import extras

        return await extras.run(session, *intent.keys)
    if session.mode in {"dry-run", "guide"} and what in {"lock", "off", "restart", "stay on", "screenshot", "screenshot window", "settings", "switch"}:
        return {"lock": "Lock the computer.", "off": "Turn the computer off, after asking you.", "restart": "Restart the computer, after asking you."}.get(what, f"{what.capitalize()}.")
    if what == "timer":
        return set_timer(int(intent.keys[0]), intent.keys[1])
    if what == "fact":
        return facts.answer(intent.keys[0]) or "I could not work that out."
    if what == "games":
        names = sorted((n for n, _ in (await asyncio.to_thread(games.installed)).values()), key=str.casefold)
        shown = ", ".join(names[:40])
        return f"Steam has {len(names)} here: {shown}{' and more' if len(names) > 40 else ''}. Say “open” and a name." if names else "I found no game that Steam has installed."
    if what == "timers":
        from . import taught

        now = time.monotonic()
        rows = [f"{in_words(end - now)} left{f': {name}' if name else ''}." for end, name in sorted(_timers.values()) if end > now]
        rows += [f"{taught.spoken(r['when']).capitalize()}: {_yours(r['remind']) if 'remind' in r else ', '.join(r['steps'])}." for r in taught.load(session.cfg) if "when" in r] if getattr(session, "cfg", None) else []
        return " ".join(rows[:8]) or "No timer is running, and there is no reminder."
    if what == "no timers":
        from . import extras

        n = cancel_timers()
        extras.forget_reminders(session)
        return f"Cancelled {n} timer{'s' * (n != 1)}." if n else "No timer is running."
    if sys.platform != "win32":
        raise InstantError("That works on Windows only.")
    if what == "machine":
        return await machine.run(session, intent.keys)
    if what in ("battery", "memory", "disk"):
        return await asyncio.to_thread({"battery": battery, "memory": memory, "disk": disks}[what])
    if what == "playing":
        return playing(await tasks.windows())
    tasks.check(session)
    if what == "screenshot":
        return await asyncio.to_thread(screenshot)
    if what == "screenshot window":
        return await asyncio.to_thread(screenshot, await tasks.window_called("this window"))
    if what == "stay on":
        if not call_off(session, planned=True):
            return "The computer was not about to turn off."
        return "Okay, the computer stays on."
    if what in ("off", "restart"):
        verb = "restart" if what == "restart" else "turn off"
        raise Question(f"Do you want me to {verb} the computer? Say yes or no.", [("", lambda s: _turn_off(s, what == "restart"))])
    if what == "lock":
        await tasks.aim(session, "Locking the computer")
        if not ctypes.windll.user32.LockWorkStation():
            raise InstantError("Windows did not lock the computer.")
        return "Locked."
    page = intent.keys[0]
    await tasks.aim(session, "Opening the settings")
    await asyncio.to_thread(_start, f"ms-settings:{page}")
    if what == "switch":
        await asyncio.sleep(1.5)
        return None  # its switch is on that page
    return "Here are the settings."
