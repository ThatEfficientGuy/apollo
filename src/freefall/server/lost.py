"""“I cannot see Brave”: where is it, and is it really on the screen? A
complaint about a window is looked into, never searched on the web (the user's
second test of 0.4.4: GlazeWM had given Brave the keyboard and left it
invisible, and the answer was a Google search)."""

import asyncio
import re
import sys
import time

from ..instant import InstantError, Intent
from . import misheard

_I = re.IGNORECASE
_NOT_NAME = r"(?:any ?more|for now|right now|now|at all|anywhere|either|again|yet|actually|though|please|bro|on (?:my|the|this) (?:screen|pc|computer|desktop|monitor)|window|app|program|plus|nulle part|du tout|pour l'instant|maintenant|[àa] l'[ée]cran|sur (?:mon|l') ?[ée]cran|la fen[êe]tre)"
_NAME = rf"(?:the |my |a |le |la |mon |ma |l'|that |this )?(?P<n>[\w+.' -]{{1,30}}?)(?:[\s,]+{_NOT_NAME})*"
_SEES_NOT = (
    rf"(?:.*\b)?(?:i|we)(?: still| also)? (?:can't|cannot|can not|don't|do not|couldn't|could not|didn't)(?: really| even| actually| just)? (?:see|find|locate|get to) {_NAME}",
    rf"(?:.*\b)?(?:je|j'|on)(?: ne| n'| n)? ?(?:arrive pas [àa] (?:voir|trouver)|(?:vois|voit|trouve)(?: toujours)? (?:pas|plus)) {_NAME}",
    rf"(?:(?:hey|ok|okay|so|but|and|wait|no|non|mais|euh|well)[\s,]+)*(?:where(?: is|'s| did| has)|o[ùu] (?:est|a disparu|est pass[ée]e?)) {_NAME}(?: (?:go|gone|went|disappear|pass[ée]e?))?",
    rf"(?:.*[\s,.])?{_NAME} (?:is|has|isn't|est|n'est|a)(?: just| still| toujours| encore)? (?:invisible|hidden|gone|disappeared|vanished|missing|cach[ée]e?|disparu|(?:not |pas )?(?:visible|(?:showing|on|in front|there|here)(?: (?:on )?(?:my|the) screen)?|l[àa]|devant))",
)
_SHOWS = re.compile(r"\b(?:is|est) (?:still |toujours |encore )?(?:visible|showing|on|in front|there|here|l[àa]|devant)\b", _I)
_IT = re.compile(r"(?:it|that|this|anything|nothing|her|him|le|la|[çc]a|rien|window|app|program|the window|fen[êe]tre)$", _I)


def _known(name: str) -> str | None:
    """The program that is called so. Heard a little wrong counts, a word of a page does not."""
    from . import windows_tasks as tasks

    name = name.strip(" .,'")
    if (app := misheard.app_called(name)) is not None:
        return app
    return next((app for app in tasks._PRODUCT.values() if app and app.casefold() == name.casefold()), None)


def read(session, text: str) -> Intent | None:
    said = " ".join(text.replace("’", "'").split()).strip(" .!?…,")
    if len(said) > 160:
        return None
    for way in _SEES_NOT:
        m = re.fullmatch(way, said, _I)
        if m is None or _SHOWS.search(said[m.end("n") :]):
            continue
        name = m["n"].strip()
        if (app := _known(name)) is not None:
            return Intent("lost", text=app)
        if _IT.match(name) and (last := _just_opened(session)):
            return Intent("lost", text=last)
    return None


def _just_opened(session) -> str:
    """What he brought up a moment ago: "I don't see it"."""
    at, intent = getattr(session, "last_direct", None) or (float("-inf"), None)
    if intent is None or time.monotonic() - at > 90 or intent.kind not in ("open", "window", "lost") or not intent.text or ":" in intent.text:
        return ""
    name = intent.keys[0] if intent.kind == "window" and intent.keys else intent.text
    return _known(str(name)) or ""


async def run(session, b, intent: Intent) -> str:
    from . import windows_tasks as tasks
    from .questions import Question

    name = intent.text
    rows = [w for w in await tasks.windows() if tasks._is_ordinary(w)]
    exact, maybe = tasks.find(rows, name)
    found = exact or maybe
    if not found:
        raise Question(f"{name} is not open: none of the windows is its own. Shall I open it? Say yes or no.", [("", f"open {name}")])
    window = next((w for w in found if w.get("hasFocus")), found[0])
    small = (window.get("state") or {}).get("type") == "minimized"
    home = next((s["name"] for s in await tasks.spaces() if tasks.inside(s, window["id"])), "")
    was_there = tasks.seen(window) and window.get("hasFocus") and tasks.really_in_front(window)
    tasks.check(session)
    await tasks.bring_up(window)
    for _ in range(12):
        now = next((w for w in await tasks.windows() if w.get("id") == window["id"]), {})
        if now.get("hasFocus") and tasks.seen(now) and tasks.really_in_front(now):
            break
        await asyncio.sleep(0.08)
    else:
        raise InstantError(f"{name} is open, but Windows does not put it on the screen. Shall we try “close {name}” and open it again?")
    space = f" on workspace {home}" if home and sys.platform == "win32" and await asyncio.to_thread(tasks.tiles) else ""
    if was_there:
        return f"{name} is in front of you now{space}. If its window is empty, say “close {name}” and I open it again."
    return f"Here is {name}. It was {'minimized' if small else 'out of sight'}{space}."
