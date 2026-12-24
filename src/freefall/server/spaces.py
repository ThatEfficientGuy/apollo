"""Workspaces, or Windows' own desktops: "the next workspace", "which one am
I on", "what windows are open", "bring Notepad here", "a new desktop". The
model needed 2 to 4 seconds for these and often had no way to do them. The
same with GlazeWM and without (windows_tasks.cli); where Windows cannot do
what GlazeWM does, he says it in a word."""

from __future__ import annotations

import re
import time

from ..instant import InstantError, Intent
from .moving import _PLACE
from .quick import _LEAD, _N, _digit

_I = re.IGNORECASE
_END = r"(?:[\s,]+(?:please|now|for me|again|maintenant|stp|s'il te pla[iî]t))*[\s.!?]*$"
_GO = r"(?:(?:go|switch|move|take me|bring me|get me|jump|change|show me|show|va|vas|passe|emm[èe]ne[- ]moi|reviens|retourne|montre[- ]moi|montre)(?: back)?(?: (?:to|on|in|into|[àa]|au|sur|dans|vers))?(?: (?:the|my|a|an|le|la|mon|un))?)"
_ONE = rf"(?:{_PLACE}|(?:virtual )?desktop)"
_NEXT = re.compile(rf"^{_LEAD}(?:{_GO} )?(?:the |le |l')?(?:next {_ONE}|{_ONE} (?:suivant|d'apr[èe]s|after(?: this(?: one)?)?|to the right|on the right|[àa] droite)|one {_ONE} (?:to the right|further|up)){_END}", _I)
_PREV = re.compile(rf"^{_LEAD}(?:{_GO} )?(?:the |le |l')?(?:{_ONE} (?:pr[ée]c[ée]dent|to the left|on the left|[àa] gauche)|one {_ONE} (?:to the left|down)){_END}", _I)
_LAST = re.compile(rf"^{_LEAD}(?:{_GO} )?(?:the |le |l')?(?:(?:previous|last|other) {_ONE}|{_ONE} (?:before|i was (?:on|in)(?: before)?|(?:where )?i came from|d'avant|o[ùu] j'[ée]tais)(?: that)?|(?:the )?one (?:before|i was on)){_END}", _I)
_WHICH = re.compile(rf"^{_LEAD}(?:(?:which|what) {_ONE} (?:am i|are we|is this|do i have|i am|i'm)(?: (?:on|in|at))?|where am i|(?:on|in) which {_ONE} (?:am i|are we)|what(?:'s| is) (?:this|my|the current) {_ONE}(?: number)?|(?:je suis|on est) (?:sur|dans) quel {_ONE}|(?:sur |dans )?quel {_ONE} (?:suis[- ]je|je suis|est[- ]ce)){_END}", _I)
_ON = re.compile(rf"^{_LEAD}(?:what(?:'s| is| do i have| have i got| is open| windows are)|which (?:apps?|windows?|programs?) (?:are|is)|qu'est[- ]ce (?:qu'il y a|que j'ai)|qu'y a[- ]t[- ]il|il y a quoi)(?: (?:open|there|ouvert|running))? (?:on|in|sur|dans) (?:the |my |le |mon )?(?:{_ONE} (?:number |num[ée]ro )?(?P<n>{_N})|(?P<here>this|ce) {_ONE}){_END}", _I)
_OPEN = re.compile(
    rf"^{_LEAD}(?:(?:what|which) (?:windows|apps|applications|programs)(?: (?:are|do i have|have i got))?(?: (?:open|running|opened))?(?: right now| at the moment| on (?:my|this) (?:pc|computer))?|what(?:'s| is| do i have| have i got) (?:open|running)(?: right now| at the moment| on (?:my|this) (?:pc|computer))?"
    rf"|(?:list|show|tell)(?: me)? (?:all )?(?:the |my )?(?:open (?:windows|apps|programs)|(?:windows|apps|programs) that are open)|qu'est[- ]ce qui est ouvert|(?:quelles|quels) (?:fen[êe]tres|applications|programmes|applis) sont ouverte?s|(?:liste|montre)(?:[- ]moi)? les (?:fen[êe]tres|applications) ouvertes){_END}",
    _I,
)
_NEW = re.compile(rf"^{_LEAD}(?:(?:add|make|create|open|give me|start|ajoute|cr[ée]e|ouvre|fais)(?: me)? (?:a |an |another |one more |un |une )?(?:new |other |nouvel |nouveau |autre )?(?:empty |free |vide )?{_ONE}(?: vide)?|{_GO} (?:(?:new|nouveau|nouvel|empty|free|unused) (?:empty |free )?{_ONE}|{_ONE} (?:vide|libre|with nothing on it))|(?:a )?(?:new|empty|free) {_ONE}){_END}", _I)
_SHUT = re.compile(rf"^{_LEAD}(?:close|remove|delete|kill|get rid of|ferme|supprime|enl[èe]ve) (?:this|the current|ce|le|this virtual) {_ONE}{_END}", _I)
_HERE = re.compile(rf"^{_LEAD}(?:(?:bring|get|move|pull|send|put|fetch|am[èe]ne|ram[èe]ne|mets|apporte) (?P<name>.{{2,40}}?) (?:over )?(?:here|to me|(?:to|on|onto|in) this {_ONE}|ici|sur ce {_ONE})){_END}", _I)
_SIDE = re.compile(rf"^{_LEAD}(?:{_GO} |focus (?:on )?(?:the )?|select (?:the )?|la )?(?:the )?(?:window|fen[êe]tre|app|one) (?:on the |to the |to my |at the |[àa] |de |du )?(?P<way>right|left|top|bottom|above|below|droite|gauche|haut|bas|dessus|dessous)(?: side)?{_END}|^{_LEAD}{_GO} (?P<way2>right|left) (?:window|app){_END}", _I)
_WAYS = {"right": "right", "droite": "right", "left": "left", "gauche": "left", "top": "up", "above": "up", "haut": "up", "dessus": "up", "bottom": "down", "below": "down", "bas": "down", "dessous": "down"}


def _pc(*args: str) -> Intent:
    return Intent("pc", text="extra", keys=("spaces", *args))


def match(text: str) -> Intent | None:
    said = " ".join(text.replace("’", "'").split())
    if len(said) > 110:
        return None
    for pattern, what in ((_WHICH, "which"), (_OPEN, "open"), (_NEXT, "next"), (_PREV, "previous"), (_LAST, "before"), (_SHUT, "shut"), (_NEW, "new")):
        if pattern.match(said):
            return _pc(what)
    if m := _ON.match(said):
        return _pc("on", _digit(m["n"]) if m["n"] else "")
    if m := _SIDE.match(said):
        return _pc("side", _WAYS[(m["way"] or m["way2"]).casefold()])
    if (m := _HERE.match(said)) and not re.match(r"(?:it|this|that|them|me|[çc]a|le|la|les)\b(?!.* )", m["name"], _I):
        from . import moving

        name = moving._names(m["name"])
        if len(name) == 1 and moving._window(name[0]):
            return _pc("here", name[0])
    return None


def _listed(names: list[str]) -> str:
    names = [f"{n} ({names.count(n)})" if names.count(n) > 1 else n for n in dict.fromkeys(names)]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


async def _by_space() -> tuple[list[dict], dict[str, list[str]], str]:
    """The spaces, the windows of each by the user's names, and the one in front."""
    from . import windows_tasks as tasks

    spaces, rows = await tasks.spaces(), [w for w in await tasks.windows() if tasks._is_ordinary(w) and not tasks.is_own(w)]
    there = {s["name"]: [tasks.app_name(w) for w in rows if tasks.inside(s, w["id"])] for s in spaces}
    return spaces, there, next((s["name"] for s in spaces if s.get("hasFocus")), "")


async def run(session, what: str, arg: str = "") -> str:
    from . import desktop
    from . import windows_tasks as tasks

    glaze = tasks.tiles()
    word = "workspace" if glaze else "desktop"
    if what == "side":
        return await _beside(session, arg, glaze)
    if what == "here":
        return await _here(session, arg, glaze)
    spaces, there, now = await _by_space()
    if what == "which":
        if not now:
            raise InstantError(f"I can't tell which {word} is in front.")
        return f"You are on {word} {now}" + (f", with {_listed(there[now])}." if there[now] else ". It is empty.")
    if what == "on":
        name = arg or now
        if name not in there:
            return f"Nothing is on workspace {name}." if glaze else f"You have {len(spaces)} desktop{'s' * (len(spaces) > 1)}, no number {name}."
        return f"On {word} {name}: {_listed(there[name])}." if there[name] else f"Nothing is on {word} {name}."
    if what == "open":
        if not any(there.values()):
            return "No window is open."
        parts = [f"Here: {_listed(there[now])}." if there.get(now) else "Nothing is open here."]
        return " ".join([*parts, *(f"On {word} {n}: {_listed(names)}." for n, names in there.items() if names and n != now)])
    tasks.check(session)
    if what in ("next", "previous", "before"):
        return await _step(session, what, glaze, spaces, now)
    if what == "new":
        if glaze:
            busy = {n for n, names in there.items() if names}
            free = next((str(n) for n in range(1, 10) if str(n) not in busy and str(n) != now), "")
            if not free:
                return "All nine workspaces are in use."
            if not there.get(now):
                return f"This one is empty already: workspace {now}."
            await tasks.focus(session, free)
            return f"Workspace {free}, an empty one."
        import asyncio

        await asyncio.to_thread(desktop.add)
        return f"Desktop {len(spaces) + 1}, a new one."
    if glaze:
        return "A workspace closes by itself when no window is on it."
    if len(spaces) < 2:
        return "This is the only desktop, so it stays."
    import asyncio

    left = there.get(now)
    await asyncio.to_thread(desktop.remove)
    return "Closed that desktop." + (f" {_listed(left)} moved to the one beside it." if left else "")


async def _step(session, what: str, glaze: bool, spaces: list[dict], now: str) -> str:
    """The next, the one to the left, or the one the user was on before."""
    import asyncio

    from . import desktop
    from . import windows_tasks as tasks

    word = "Workspace" if glaze else "Desktop"
    if glaze:
        await tasks.cli("command", "focus", {"next": "--next-active-workspace", "previous": "--prev-active-workspace", "before": "--recent-workspace"}[what])
        until = time.monotonic() + 0.8
        while time.monotonic() < until:
            if (new := next((s["name"] for s in await tasks.spaces() if s.get("hasFocus")), now)) != now:
                return f"{word} {new}."
            await asyncio.sleep(0.05)
        return f"There is no other workspace in use than {now}." if what != "before" else "I don't know which one you were on before."
    names = [s["name"] for s in spaces]
    if len(names) < 2:
        return "You have only one desktop. Say “add a new desktop”, and I make a second one."
    at = names.index(now) if now in names else 0
    if what == "before":
        to = desktop.before() or (names[at - 1] if at else names[1])
    else:
        to = names[at + 1] if what == "next" and at + 1 < len(names) else names[at - 1] if what == "previous" and at else ""
    if not to or to == now:
        return f"This is the {'last' if what == 'next' else 'first'} desktop."
    await tasks.focus(session, to)
    return f"{word} {to}."


async def _beside(session, way: str, glaze: bool) -> str:
    """The window to the right of the one in front."""
    from . import windows_tasks as tasks

    tasks.check(session)
    rows = [w for w in await tasks.windows() if tasks._is_ordinary(w) and w.get("displayState") != "hidden" and (w.get("state") or {}).get("type") != "minimized"]
    front = next((w for w in rows if w.get("hasFocus")), None)
    words = {"right": "on the right", "left": "on the left", "up": "above", "down": "below"}[way]
    if front is None:
        raise InstantError("I can't tell which window is in front.")

    def middle(w, axis):
        return (w.get("x") or 0) + (w.get("width") or 0) / 2 if axis == "x" else (w.get("y") or 0) + (w.get("height") or 0) / 2

    axis, sign = ("x" if way in ("left", "right") else "y"), (1 if way in ("right", "down") else -1)
    shown = {w["id"] for w in rows}
    here = next((s for s in await tasks.spaces() if s.get("hasFocus")), None)
    beside = [w for w in rows if w is not front and w["id"] in shown and (here is None or tasks.inside(here, w["id"])) and sign * (middle(w, axis) - middle(front, axis)) > 40]
    if not beside:
        return f"There is no window {words}."
    to = min(beside, key=lambda w: abs(middle(w, axis) - middle(front, axis)))
    await tasks.bring_up(to)
    return f"{tasks.app_name(to)}, {words}."


async def _here(session, name: str, glaze: bool) -> str:
    """A window of another workspace, brought to this one."""
    from . import moving
    from . import windows_tasks as tasks

    row = await moving.window(session, name)
    called, spaces = tasks.app_name(row), await tasks.spaces()
    now, home = next((s["name"] for s in spaces if s.get("hasFocus")), ""), next((s["name"] for s in spaces if tasks.inside(s, row["id"])), "")
    if now and home and home != now:
        if not glaze:
            return f"{called} is on desktop {home}, and Windows does not let me bring it over. Say “go to desktop {home}”, or drag it in Windows key + Tab."
        await tasks.run(session, Intent("move_window", text=now, keys=(name,)))
        return f"{called} is here now."
    tasks.check(session)
    await tasks.bring_up(row)
    return f"{called} is in front."
