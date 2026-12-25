"""Any command of a program's own menus, in plain words: "turn on word wrap",
"comment this line", "show the line numbers", "convert to UTF-8". Programs with
Windows' own menus (Notepad, Notepad++, many older ones) tell all of their
entries at once (`--control menu`, win/menu.rs), with what is ticked and what
is grey: nothing has to be opened, read and clicked. The words are looked for
as they stand there; said another way or in another language, the model picks
the entry. What ends, deletes, prints or sends is asked about first."""

from __future__ import annotations

import asyncio
import difflib
import json
import re
import time
from pathlib import Path

from ..instant import InstantError
from .questions import Question

_I = re.I
_without: dict[str, float] = {}  # programs without such menus, and when that was seen
_LEAD = r"(?:(?:hey |ok(?:ay)?,? |so,? |now,? |and |then |please,? |can you |could you |would you |i want (?:you )?to |i'd like (?:you )?to |apollo,? |tu peux |est-ce que tu peux |peux-tu )*)"
_ON = r"(?:turn|switch|put) on|enable|activate|show(?: me)?|display|tick|check|affiche[rz]?|active[rz]?|montre[rz]?(?:-moi)?|coche[rz]?"
_OFF = r"(?:turn|switch) off|disable|deactivate|hide|untick|uncheck|d[ée]sactive[rz]?|cache[rz]?|masque[rz]?|d[ée]coche[rz]?|remove|enl[èe]ve[rz]?"
_DO = r"choose|click(?: on)?|press|select|pick|use|run|do|open|go to|start|launch|make|ouvre[rz]?|choisis|clique[rz]? sur|s[ée]lectionne[rz]?|fais|lance[rz]?"
_SAID = re.compile(rf"^{_LEAD}(?:(?P<on>{_ON})|(?P<off>{_OFF})|(?P<do>{_DO}))? ?(?P<what>.+?)(?: (?P<after>on|off))?$", _I)
_IN = re.compile(r",? (?:in|from|under|of|dans|du|de) (?:the |le |la |l')?(?:menu (?P<a>.+)|(?P<b>.+?) menu)$", _I)
_LIST = re.compile(rf"^{_LEAD}(?:what(?:'s| is| can i do| do i have)? (?:in|under|on)|show me|list|read(?: me)?|tell me|qu'est-ce qu'il y a dans|que contient|montre-moi) (?:what's in )?(?:the |le |all (?:the )?|la )?(?:menu (?P<a>.+)|(?P<b>.+?) menu|(?P<all>menus?|menu commands|commands in the menus?))$", _I)
# Nothing of a menu: said to him, about other programs, or words to write.
_NOT = re.compile(
    r"^\W*(?:what|who|when|why|how|where|which|is|are|do|does|did|am|qu\w*|quel\w*|comment (?:on|je|tu|[çc]a|c'|est|faire|puis|peut|marche|vas?)|pourquoi|o[ùu]|write|type|tell|say|explain|draft|remind|wake|play|pause|search|google|scroll|click|double|move the mouse|go to workspace|close|quit|exit|open (?!the )|[ée]cris|tape|dis|explique|rappelle|joue|cherche|clique|ferme)\b"
    r"|\b(?:workspace|browser|youtube|website|apollo|mouse|cursor|volume|music|desktop|internet)\b", _I)  # fmt: skip
_ASKS = re.compile(r"\b(?:exit|quit|close|delete|erase|remove|clear|print|send|mail|reset|restore defaults?|uninstall|format|empty|revert|discard|rename|move to|run|reload|update|purge|quitter|fermer|supprimer|effacer|vider|imprimer|envoyer|r[ée]initialiser|d[ée]sinstaller|renommer|recharger|ex[ée]cuter|mise? [àa] jour)\b", _I)
_NO_EDIT = re.compile(r"\b(?:lines?|lignes?|spaces?|blancs?|espaces?|comments?|bookmarks?|marques?|signets?|bold|formatting)\b", _I)  # "remove empty lines": undo brings them back


_opened: list = []  # the program whose menu opened a window last, and when


async def dismiss() -> bool:
    """"That's not what I wanted": the window he opened by mistake goes, as with
    its Cancel button. Only that one, and only while it is in front."""
    from . import everyday

    if not _opened or time.monotonic() - _opened[1] > 90 or not _opened[0]:
        return False
    owner = _opened[0]
    _opened.clear()
    return bool((await everyday.control("menu", "dismiss", str(owner))).get("ok"))


def _plain(words: str) -> str:
    return " ".join(re.sub(r"[^\w&+#]+", " ", words.replace("’", "'").casefold()).split())


async def _entries(session=None) -> dict | None:
    from . import everyday, uimap

    if session is not None and (own := await uimap.entries(session)) is not None:
        return own  # Godot and FreeCAD tell theirs from inside
    told = await everyday.control("menu", "list")
    return told if told.get("ok") and told.get("entries") else None


def named(said: str, entries: list[dict]) -> tuple[dict, bool | None] | None:
    """(the entry whose own words were said, on or off). None: none, or two."""
    said = " ".join(said.replace("’", "'").split()).strip(" .!?")
    where = _IN.search(said)
    menu = _plain((where["a"] or where["b"]).removesuffix(" menu")) if where else ""
    m = _SAID.match(said[: where.start()] if where else said)
    if m is None:
        return None
    want = True if m["on"] or (m["after"] or "").casefold() == "on" else False if m["off"] or (m["after"] or "").casefold() == "off" else None
    whole = _plain(said[: where.start()] if where else said)
    words = re.sub(r"^(?:the|a|an|le|la|les|l|un|une|my|mon|ma) ", "", _plain(m["what"]))
    found = []
    for e in entries:
        *above, leaf = e["path"].split(" > ")
        leaf = _plain(leaf)
        if menu and not any(difflib.SequenceMatcher(a=menu, b=_plain(a)).ratio() > 0.8 for a in above):
            continue
        # "Show Symbol > Show All Characters": the verb may be part of its name.
        leaves = (leaf, _plain(e["shown"].rsplit(" > ", 1)[-1])) if e.get("shown") else (leaf,)
        for spoken in (whole, words):
            if spoken and any(spoken == n or len(n) > 5 and difflib.SequenceMatcher(a=spoken, b=n).ratio() >= 0.9 for n in leaves):
                found.append((spoken != leaf, len(above), e, None if spoken == whole and whole != words else want))
                break
    found.sort(key=lambda f: f[:2])
    if not found or len(found) > 1 and found[0][:2] == found[1][:2] and found[0][2]["path"] != found[1][2]["path"]:
        return None
    return found[0][2], found[0][3]


_WORDER = """A program has the menus listed below. The user asks for something, said out loud, maybe misheard, maybe in another language. Write the names such a menu command usually has, in {language}: two or three names, the most usual first, with a comma between them. Say what is to be done ("convert", "remove", "go to") when that matters. Nothing else.

Examples (in {language})
{examples}

MENUS: {menus}"""
_EXAMPLES = {
    "French": "Request: make the lines break at the window's edge\nretour automatique à la ligne, renvoi à la ligne\nRequest: comment this out\ncommenter, mettre en commentaire\nRequest: jump to line 20\natteindre, aller à la ligne\nRequest: show two views next to each other\ncloner dans l'autre vue, fractionner la vue",
    "English": "Request: make the lines break at the window's edge\nword wrap, wrap lines\nRequest: mets ça en commentaire\ncomment line, toggle comment\nRequest: jump to line 20\ngo to, go to line\nRequest: show two views next to each other\nclone to other view, split view",
}
_PICKER = """You find the menu command of a program that does what the user asks. The request was said out loud, maybe misheard, maybe in another language than the commands.
Reply with the number of the one command that does what is asked, and nothing else. When something is to be switched off or hidden, the command that shows or switches that same thing is right too. When no command does it, or the user talks about something else, reply 0. Never pick one that only sounds alike: "convert to X" is not "show as X", and "make it read only" is not "remove read only"."""
_SMALL = 45  # so many entries are read whole
_NEAR = 24  # of more, so many are read, the likeliest first


def _stems(words: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[^\W_]{3,}|\b[a-z]\+*\b", _plain(words)) if w not in ("les", "des", "une", "the", "and", "dans", "pour", "avec", "this", "that", "sur", "cette")}


def _nearest(entries: list[dict], words: str, said: str) -> list[dict]:
    """The entries with most of the words, the rarer words counting more."""
    rows = [(e, _stems(e["path"].rsplit(" > ", 1)[-1]), _stems(e["path"])) for e in entries]
    common: dict[str, int] = {}
    for _, _, every in rows:
        for w in every:
            common[w] = common.get(w, 0) + 1
    want, own = _stems(words), _stems(said)

    def score(row) -> float:
        _, leaf, every = row
        return sum((2 if w in leaf else 1) / common[w] ** 0.5 for w in (want | own) & every)

    best = sorted(rows, key=score, reverse=True)
    return [r[0] for r in best[:_NEAR] if score(r) > 0]


def _file(cfg) -> Path:
    return Path(cfg.data_dir).expanduser() / "menu-commands.json"


def _known(cfg) -> dict[str, str]:
    """{"program: what was said": the entry that did it}: found once, it takes
    no thinking the next time."""
    try:
        data = json.loads(_file(cfg).read_text("utf-8"))
        return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _keep(cfg, key: str, path: str | None) -> None:
    known = _known(cfg)
    known.pop(key, None)
    if path is not None:
        known[key] = path
    try:
        spare = _file(cfg).with_suffix(".tmp")
        spare.write_text(json.dumps(dict(list(known.items())[-400:]), ensure_ascii=False, indent=1), "utf-8")
        spare.replace(_file(cfg))
    except (OSError, AttributeError, TypeError):
        pass


_last: list[tuple[str, float]] = []  # what was chosen by the model last: "that was wrong" forgets it


def wrong(cfg) -> None:
    """The user said that it was not that, or took it back."""
    if _last and time.monotonic() - _last[0][1] < 120:
        _keep(cfg, _last[0][0], None)
        _last.clear()


async def _by_the_model(session, said: str, entries: list[dict]) -> dict | None:
    """Four hundred entries took the model 9 s to read (real Notepad++,
    2026-12-23). It names the words first; the entries with them are read."""
    from . import rewrite

    rows = [e for e in entries if not re.match(r"^[^>]+ > \d+: ", e["path"])]  # the list of recent files is no command
    if len(rows) > _SMALL:
        tops = list(dict.fromkeys(e["path"].split(" > ")[0] for e in rows))
        language = "French" if re.search(r"fichier|édition|affichage", " ".join(tops), _I) else "English"
        words = await rewrite._ask(session, _WORDER.format(language=language, menus=", ".join(tops), examples=_EXAMPLES[language]), f"Request: {said}", 40, warmth=0.0)
        names = [n for n in (_plain(w) for w in (words or "").split(",")) if n]
        for name in names[:2]:  # the very name: read, nothing left to choose
            same = [e for e in rows if difflib.SequenceMatcher(a=name, b=_plain(e["path"].rsplit(" > ", 1)[-1])).ratio() >= 0.93]
            if len(same) == 1:
                return same[0]
        rows = _nearest(rows, words or "", said)
        if not rows:
            return None
        said += f"\n(In {language} this is often called: {' / '.join(names[:3])})"
    out = await rewrite._ask(session, _PICKER, "COMMANDS\n" + "\n".join(f"{i}. {e['path']}" for i, e in enumerate(rows, 1)) + f"\n\nRequest: {said}", 8, warmth=0.0)
    m = re.match(r"\W*(\d{1,3})\b", out or "")
    found = rows[int(m[1]) - 1] if m and 0 < int(m[1]) <= len(rows) else None
    # "Clean the list" is no "Edit > Delete" (real Notepad, 2026-12-23): what
    # cannot be taken back has to be in the user's own words.
    return None if found and _ASKS.search(found["path"].rsplit(" > ", 1)[-1]) and not _ASKS.search(said) else found


def _shown(path: str) -> str:
    return f"“{path}”"


async def choose(session, brain, entry: dict, want: bool | None = None, sure: bool = False) -> str:
    """The entry, chosen; what is said is what is seen afterwards."""
    from . import everyday, texts, uimap
    from . import windows_tasks as tasks

    path = entry["path"]
    shown = entry.get("shown") or path
    leaf = shown.rsplit(" > ", 1)[-1]
    if entry["off"]:
        raise InstantError(f"{_shown(shown)} is grey right now: it does not work here at the moment.")
    if want is not None and entry["on"] is want and entry["on"]:
        return f"“{leaf}” is on already."
    if not sure and (_ASKS.search(leaf) or _ASKS.search(path.rsplit(" > ", 1)[-1])) and not _NO_EDIT.search(leaf):

        async def yes(asked_of):
            tasks.check(asked_of)
            now = await _entries(asked_of)
            again = next((e for e in (now or {}).get("entries", []) if e["path"] == path), None)
            if again is None:
                raise InstantError("That program is not in front any more. Nothing was done.")
            return await choose(asked_of, None, again, want, sure=True)

        raise Question(f"{_shown(shown)}: shall I do that? Say yes or no.", [("", yes)])
    tasks.check(session)
    if "thing" in entry:
        return await uimap.pick(session, entry["thing"], want)
    window = (await _entries() or {}).get("window")
    before = await texts._state()
    told = await everyday.control("menu", "pick", str(entry["id"]), path)
    if not told.get("ok"):
        raise InstantError(f"{_shown(path)} could not be chosen.")
    now = None
    for wait in (0.1, 0.2, 0.3):
        await asyncio.sleep(wait)
        now = await _entries()
        if now is None or now.get("window") != window:
            _opened[:] = [window, time.monotonic()]
            return f"“{leaf}” is open."  # a window of its own came up
        after = next((e for e in now["entries"] if e["path"] == path), entry)
        if after["on"] != entry["on"]:
            return f"“{leaf}” is {'on' if after['on'] else 'off'} now."
        text = await texts._state()
        if before and text and text["text"] != before["text"] and text.get("program") == before.get("program"):
            texts._note(session, dict(text, **{"class": ""}), before["text"], text["text"])
            return f"Done: {_shown(path)}. Say “undo” to take it back."
    return f"I chose {_shown(path)}."


def _listed(m: re.Match, entries: list[dict]) -> str | None:
    tops = list(dict.fromkeys(e["path"].split(" > ")[0] for e in entries))
    if m["all"]:
        return f"The menus are: {', '.join(tops)}. Ask “what's in the {tops[0]} menu”."
    name = _plain(m["a"] or m["b"])
    near = difflib.get_close_matches(name, [_plain(t) for t in tops], 1, 0.72)
    if not near:
        return None
    top = next(t for t in tops if _plain(t) == near[0])
    inside = list(dict.fromkeys(e["path"].split(" > ")[1] for e in entries if e["path"].startswith(top + " > ")))
    return f"{top}: {', '.join(inside)}."


async def run(session, brain, said: str) -> str | None:
    """None: no menu of this program does it, or it has none to read."""
    app = str(session.front_app() or "")
    said = " ".join(said.replace("’", "'").split()).strip(" .!?")
    listed = _LIST.match(said)
    if not listed and len(said.split()) > 16 or time.monotonic() - _without.get(app, -1e9) < 600:
        return None
    if (there := await _entries(session)) is None:
        _without[app] = time.monotonic()
        return None
    entries = there["entries"]
    if listed:
        return _listed(listed, entries)
    if (found := named(said, entries)) is not None:
        return await choose(session, brain, *found)
    if _NOT.search(said) and not _IN.search(said):
        return None
    m = _SAID.match(said)
    # "Turn off word wrap" is about the same entry as "turn it on"; "remove
    # the spaces" is not the opposite of adding them.
    off = bool(m and (re.match(r"(?:turn|switch) off|disable|deactivate|hide|untick|uncheck|d[ée]sactive|cache|masque|d[ée]coche", m["off"] or "", _I) or (m["after"] or "").casefold() == "off"))
    on = bool(m and (m["on"] or (m["after"] or "").casefold() == "on"))
    asked = m["what"] if off or m and (m["after"] or re.match(r"(?:turn|switch) on|enable|activate|active", m["on"] or "", _I)) else said
    key = f"{there.get('program') or app}: {_plain(asked)}"
    _last.clear()
    if (path := _known(session.cfg).get(key)) is not None:
        entry = next((e for e in entries if e["path"] == path), None)
    else:
        entry = await _by_the_model(session, asked, entries)
    if entry is None:
        return None
    # Described and ticked already: "keep this on top" said twice is no wish to
    # switch it off again.
    told = await choose(session, brain, entry, False if off else True if on or not re.search(r"\b(?:toggle|switch|flip|bascule)\b", said, _I) else None)
    if path is None:
        _keep(session.cfg, key, entry["path"])
    _last[:] = [(key, time.monotonic())]
    return told
