"""“Put Blender in WorkSession 5”, “mets Blender dans le bureau 5”, “move
Brave and Steam to the next workspace”: which windows, and where to. It went
to workspace 5 and left Blender where it was, told as done (the user's test
of 0.4.4)."""

import re

from ..instant import InstantError, Intent
from . import misheard
from .quick import _LEAD, _N, _SURE_N, _digit

_I = re.IGNORECASE
_PLACE = r"(?:work ?(?:spaces?|stations?|shops?)|desktops?|espaces?(?: de travail)?|bureaux?(?: virtuels?)?)"
_VERB = r"(?:put|move|send|bring|take|throw|place|shift|drop|push|transfer|mets?|mettre|d[ée]place[rz]?|envoie[rz]?|bouge[rz]?|passe[rz]?|am[èe]ne[rz]?|balance)"
_TO = r"(?:back )?(?:in|on|to|into|onto|over to|over on|at|sur|dans|[àa]|au|vers|en)(?: (?:the|my|le|la|mon|un)\b| l')?"
_TAIL = r"(?:[\s,]+(?:please|now|for me|right now|maintenant|stp|s'il te pla[iî]t|(?:and|et) (?:then )?(?:go|take me|switch|bring me|follow it|va[- ]y|emm[èe]ne[- ]moi)(?: (?:there|to it|with it|l[àa]))?))*"
_THERE = re.compile(rf"^{_LEAD}{_VERB}(?:[- ]moi)? (?P<name>.+?) {_TO} ?(?:{_PLACE}[\s,]*(?:number |num[ée]ro |n° ?)?(?P<n>{_N})|(?P<way>next|previous|other|last) {_PLACE}|{_PLACE} (?P<way2>suivant|pr[ée]c[ée]dent|d'apr[èe]s|d'avant))(?: {_PLACE})?{_TAIL}[\s.!?]*$", _I)
_SHORT = re.compile(rf"^{_LEAD}{_VERB}(?:[- ]moi)? (?P<name>.+?) {_TO} ?(?:number |num[ée]ro )?(?P<n>{_SURE_N}){_TAIL}[\s.!?]*$", _I)
_WAYS = {"next": "next", "suivant": "next", "d'après": "next", "d'apres": "next", "other": "next"}
_ARTICLE = re.compile(r"^(?:(?:the|my|le|la|les|mon|ma) |l')", _I)
_KIND = re.compile(r" (?:app|application|window|program|software|fen[êe]tre)$", _I)


def _names(said: str) -> tuple[str, ...]:
    return tuple(n for p in re.split(r"\s*,\s*(?:and |et )?|\s+(?:and|et|with|avec)\s+", said.strip()) if (n := _KIND.sub("", _ARTICLE.sub("", p.strip()))))


def _window(name: str) -> bool:
    """A program, or the window in front."""
    from . import windows_tasks as tasks

    low = name.casefold()
    return low in tasks._FRONT or misheard.app_called(name) is not None or tasks._key(name) in tasks._CALLED


def read(text: str) -> Intent | None:
    said = " ".join(text.replace("’", "'").split())
    if len(said) > 160:
        return None
    if m := _THERE.match(said):
        names = _names(m["name"])
        if not names or len(names) > 5 or len(names) > 1 and not all(_window(n) for n in names):
            return None
        way = (m["way"] or m["way2"] or "").casefold()
        return Intent("move_window", text=_digit(m["n"]) if m["n"] else _WAYS.get(way, "previous"), keys=tuple(n.casefold() if n.casefold() in ("it", "this", "that") else n for n in names))
    if (m := _SHORT.match(said)) and (names := _names(m["name"])) and len(names) < 5 and all(_window(n) and n.casefold() not in ("it", "this", "that", "ça") for n in names):
        return Intent("move_window", text=_digit(m["n"]), keys=names)  # "mets Blender sur le 5"
    return None


async def number(to: str) -> str:
    """"The next workspace": its number."""
    from . import windows_tasks as tasks

    if re.fullmatch("[0-9]", to):
        return to
    here = next((s["name"] for s in await tasks.spaces() if s.get("hasFocus")), "")
    if not here.isdigit():
        raise InstantError("I can't tell which workspace is in front.")
    n = int(here) + (1 if to == "next" else -1)
    if not 1 <= n <= 9:
        raise InstantError(f"There is no workspace {'after' if to == 'next' else 'before'} {here}.")
    return str(n)


async def window(session, name: str) -> dict:
    """The open window of that name, or the one that sounds like it."""
    from . import windows_tasks as tasks
    from .questions import Question

    try:
        return await tasks.window_called(name.casefold() if name.casefold() in tasks._FRONT else name, session)
    except tasks.NoWindow:
        rows = [w for w in await tasks.windows() if tasks._is_ordinary(w)]
        alike = sorted(((misheard.called_like(name, tasks.app_name(w)), i) for i, w in enumerate(rows)), reverse=True)
        if alike and alike[0][0] >= 0.7 and (len(alike) == 1 or alike[0][0] - alike[1][0] >= 0.1):
            return rows[alike[0][1]]
        if (app := misheard.app_called(name)) is not None:
            raise Question(f"{app} is not open. Shall I open it? Say yes or no.", [("", f"open {app}")]) from None
        raise
