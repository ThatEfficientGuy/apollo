"""What was just closed, and how it comes back.

"Okay, close the app" closed Brave with 22 tabs in it, and "No, don't close"
got "I will not close anything", with Brave gone already (user's log,
2026-12-23). A browser keeps what was closed last: opened again, one shortcut
brings all of it back. Another program is opened again; what stood in it is
its own affair, and he says so."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field

from ..instant import InstantError, Intent
from . import harm

_I = re.I
KEPT_S = 180.0
MANY = 4  # tabs: "close the app" is asked about first


@dataclass
class Closed:
    at: float
    kind: str  # "window" or "tab"
    apps: list[str] = field(default_factory=list)
    tabs: int = 0  # how many were open in the browser, or were closed
    fresh: bool = True  # nothing else was asked since


_last: list[Closed] = []


def forget() -> None:
    _last.clear()


def windows(apps: list[str], tabs: int = 0) -> None:
    _last[:] = [Closed(time.monotonic(), "window", list(apps), tabs)]


def tabs(n: int = 1) -> None:
    _last[:] = [Closed(time.monotonic(), "tab", [], max(1, n))]


_LEAD = r"(?:(?:no+|non|nope|nah|hey|wait|oh|stop|oops|ups|whoops|shit|damn|bro|dude|please|sorry|attends?|mais|but|hé|apollo|euh|okay|ok)[\s,.!]+)*"
_IT = r"(?:it|that|this|them|those|these|ça|cela|celui-l[àa]|(?:the |my |that |this |la |le |l'|les |ma |mon |mes |cette |cet )?(?P<name>[\w .'-]{2,30}?))"
_CLOSE = r"(?:close[ds]?|closing|quit|shut|clothes|fermer?|ferm[ée]e?s?|fermes)"
_BACK = [
    re.compile(p, _I)
    for p in (
        rf"{_LEAD}(?:(?:you )?(?:do not|don'?t|didn'?t|did not|never|not|shouldn'?t(?: have)?|should not(?: have)?|weren'?t supposed to|were not supposed to)[\s,]+)(?:(?:have )?to )?{_CLOSE}(?: {_IT})?",
        rf"{_LEAD}(?:i (?:didn'?t|did not|never|don'?t|do not) (?:want(?:ed)?|mean|meant|ask(?:ed)?|sa(?:y|id)|tell|told)|i (?:meant|said|wanted) not|that(?:'s| is|'s| was) not what i (?:meant|wanted|said|asked))(?: (?:for )?(?:you|this|that|it))?(?: (?:to|for))?(?: {_CLOSE})?(?: {_IT})?",
        rf"{_LEAD}why (?:did|have|would) you {_CLOSE}(?: {_IT})?",
        rf"{_LEAD}(?:you (?:just )?(?:closed|shut)) (?:the wrong (?:one|thing|window|app|tab)|{_IT})",
        rf"{_LEAD}(?:bring|get|give|put|take) (?:me )?{_IT} back(?: up| again| please| now)*",
        rf"{_LEAD}(?:bring|get|give|put) (?:me )?back {_IT}(?: up| again| please| now)*",
        rf"{_LEAD}(?:(?:re-?open|restore|rouvre|r[ée]ouvre|remets|ram[èe]ne|redonne)(?:[- ](?:moi|le|la|les))*(?: {_IT})?|open (?:it|that|them|this) (?:up )?again|open (?:it|that|them|this) back(?: up)?)(?: please| now| again)*",
        rf"{_LEAD}(?:undo|undo (?:it|that|this)|go back|annule(?: [çc]a)?|reviens(?: en arri[èe]re)?|wrong (?:one|window|app|tab|button)|not (?:this|that)(?: one)?|pas (?:ça|celui-l[àa]|celle-l[àa]|cette fen[êe]tre))",
        rf"{_LEAD}(?:ne |n')?(?:le |la |les |l')?ferme[rsz]? (?:pas|rien)(?: {_IT})?|{_LEAD}(?:je (?:ne )?(?:voulais|veux|t'ai|t'avais) pas (?:demand[ée] )?(?:que tu |de |[çc]a|la |le )?.{{0,24}}|fallait pas (?:la |le )?fermer|pourquoi (?:tu (?:l'as|as)|t'as) ferm[ée].{{0,24}})",
    )
]
# These fit anything that was just done: only right after the closing itself.
_ONLY_RIGHT_AFTER = re.compile(rf"{_LEAD}(?:undo|undo (?:it|that|this)|go back|annule.*|reviens.*|wrong .*|not (?:this|that).*|pas (?:ça|cel).*|i (?:didn'?t|did not|don'?t|do not|never|meant|said|wanted)\b(?!.*(?:clos|quit|shut)).*|that.*not what.*|je .*pas (?!.*ferm).*|no+|non|nope|nah)", _I)
_JUST_NO = re.compile(r"(?:(?:no+|non|nope|nah|wait|stop|hey|oops|bro|shit)[\s,.!]*)+", _I)


def read(text: str) -> Intent | None:
    """They want back what was closed a moment ago."""
    if not _last or time.monotonic() - _last[0].at > KEPT_S:
        return None
    was = _last[0]
    said = " ".join(text.replace("’", "'").split()).strip(" .!?")
    fresh, was.fresh = was.fresh, False
    if fresh and _JUST_NO.fullmatch(said):
        return Intent("closing", text=text)
    for way in _BACK:
        m = way.fullmatch(said)
        if m is None:
            continue
        if not fresh and _ONLY_RIGHT_AFTER.fullmatch(said):
            return None
        name = (m.groupdict().get("name") or "").strip().casefold()
        if name and not _means(name, was):
            return None
        return Intent("closing", text=text)
    if harm.asks("close", said):
        _last.clear()  # something else is being closed now: "don't" is about that
    return None


def _means(name: str, was: Closed) -> bool:
    from . import misheard

    if re.fullmatch(r"(?:last |same |whole |right |wrong )?(?:one|app|application|window|program|page|browser|thing|fen[êe]tre|programme|navigateur|anything|everything|all|again|now|please)s?", name):
        return True
    if re.search(r"\b(?:tabs?|onglets?)\b", name):
        return was.kind == "tab" or was.tabs > 0
    return any(misheard.likeness(name, a) >= 0.6 or name in a.casefold() for a in was.apps)


def said_how(note: str, count: int) -> str:
    """What is told after a closing that took a lot with it."""
    return f"{note[:-1]}, with its {count} tabs. Say “bring it back” if you need it." if count >= MANY and note.endswith(".") else note


async def open_tabs(session) -> int:
    """How many tabs the browser in front has; 0 when nobody can tell."""
    from . import browser

    if not hasattr(session, "ax_query"):
        return 0  # nothing that can look at the screen
    try:
        async with asyncio.timeout(1.5):
            return len((await browser._look(session))[1])
    except (InstantError, TimeoutError):
        return 0


async def run(session, b, intent: Intent) -> str:
    from . import browser, player

    if not _last:
        raise InstantError("I have closed nothing lately.")
    was = _last.pop()
    if was.kind == "tab":
        return await browser._reopen(session, b, intent, was.tabs)
    names, back = [], 0
    for app in was.apps:
        await b.raw([f'open "{app}"'])
        if any(t.extra.get("error") for t in b.timings[-1:]):
            raise InstantError(f"I could not open {app} again.")
        names.append(app)
        if not browser.BROWSER.search(app):
            continue
        for _ in range(60):  # it starts, and may bring its tabs by itself
            await asyncio.sleep(0.1)
            if browser.BROWSER.search(str(session.front_app() or "")) and (back := await open_tabs(session)):
                break
        # Brave opens all of them by itself, a moment later: the shortcut on
        # top of that opened each tab twice (real Brave, 2026-12-23).
        for _ in range(25):
            if back >= was.tabs:
                break
            await asyncio.sleep(0.1)
            back = max(back, await open_tabs(session))
        if was.tabs and back < was.tabs:
            await player._press(b, "control+shift+t")
            for _ in range(30):
                await asyncio.sleep(0.1)
                if (back := await open_tabs(session)) >= was.tabs:
                    break
    if was.tabs:
        if back >= was.tabs:
            return f"Sorry. {names[0]} is back, with its {was.tabs} tabs."
        return f"Sorry. {names[0]} is open again, but I see {back} of its {was.tabs} tabs. Its history has the others: say “open my history”."
    if len(names) > 1:
        return f"Sorry. {', '.join(names[:-1])} and {names[-1]} are open again."
    return f"Sorry. {names[0]} is open again."


# ------------------------------------------------------- "close Godot", in any words

# "Close" as it is heard: "Claus Godot", "Clothes this window".
_HEARD = r"(?:clos(?:e|es|ing|ed)?|claus|klaus|clause|claws|clothes?|cloths?|cloze|clo's|quit|exit|shut(?: down)?|get rid of|kill|end|ferme[rsz]?|quitte[rsz]?|coupe)"
_SURE = re.compile(r"(?:close|quit|exit|shut|ferme|quitte)", _I)
_DO_CLOSE = re.compile(rf"(?:^|(?<=[\s,.;:!?]))(?P<verb>{_HEARD})[\s,]+(?:out of |out |down )?(?P<name>[^,.;:!?]{{2,60}}?)(?P<end>(?:[\s,]+(?:please|now|right now|for me|for now|thanks|thank you|man|bro|again|then|completely|stp|s'il te pla[iî]t|maintenant|merci|apollo|instead))*)[\s.!?]*$", _I)
_THE_X = re.compile(
    r"(?:click|press|hit|tap|clique[rz]?|appuie)(?: (?:on|sur))? (?:the |that |le |la )?(?:(?:top[- ]right|upper[- ]right|top|right|little|small|red|petite?|rouge) )*(?:x|ex|eggs|cross|croix|close(?: button)?)(?: button)?(?: (?:(?:at|in|on|to|en|[àa]) )?(?:the |la |le )?(?:(?:top|upper|haut)(?: (?:right|[àa] droite))?|right|droite)(?: corner| side)?)?(?: (?:in|of|on|for|from|de|dans|sur) (?:the |my )?(?P<name>[\w .'-]{2,40}?))?(?: window)?[\s.!?]*$",
    _I,
)
_NOT_TO = re.compile(r"\b(?:do not|don't|didn't|did not|never|not to|won't|can't|cannot|couldn't|shouldn't|to|i|you|it|he|she|we|they|will|when|if|before|after|why|how|ne|pas|je|tu|il|elle|on|pour|avant|quand|si)$", _I)
_OTHER = re.compile(r"(?:the |my |l'|la |le )?(?:other|second|autre|deuxi[èe]me)(?: (?!(?:one|tab|window|app|program)$)(?P<name>[\w .'-]+?))?(?: (?:tab|window|one|app|program|fen[êe]tre|onglet))?", _I)
_WINDOW = re.compile(r"(?:(?:the|this|that|my|le|la|cette|ce|l'|mon|ma) ?)*(?P<name>[\w .'-]+?)?(?: (?:tab|window|app|application|program|game|fen[êe]tre|onglet|programme))?", _I)
_HERE = re.compile(r"(?:this|that|it|this one|that one|[çc]a|(?:the|this|that|my|la|cette|le|ce) (?:(?:current|open|whole|entire) )?(?:window|app|application|program|thing|fen[êe]tre|programme))", _I)


def of_a_window(text: str) -> tuple[str, str, bool] | None:
    """(how, the name, sure of the verb): "this", "other" or "name", whatever
    stands around it: "Anyways, for now, close Godot"."""
    said = " ".join(text.replace("’", "'").split())
    if (m := _THE_X.search(said)) and (m.start() == 0 or not _NOT_TO.search(said[: m.start()].rstrip(" ,"))) and len(said[: m.start()].split()) < 7:
        return ("name", m["name"].strip(), True) if m["name"] else ("this", "", True)
    m = None
    for m in _DO_CLOSE.finditer(said):
        pass
    if m is None or len(said[: m.start()].split()) > 12 or _NOT_TO.search(said[: m.start()].rstrip(" ")):
        return None
    from . import chain

    before = re.split(r"[,.;:!?]+", said[: m.start()])
    if any(chain._VERB.match(chain._LEAD.sub("", p.strip() + " ")) for p in before):
        return None  # "open Paint and close Godot": two requests
    name, sure = " ".join(m["name"].split()), bool(_SURE.match(m["verb"]))
    if _HERE.fullmatch(name):
        return ("this", "", sure) if sure else None
    if (o := _OTHER.fullmatch(name)) is not None:
        return "other", (o["name"] or "").strip(), sure
    if re.match(r"to\b", name, _I) or re.search(r"\b(?:and|et|then|puis|with|if|because|yourself|toi)\b", name, _I):
        return None
    w = _WINDOW.fullmatch(name)
    return "name", (w["name"] if w and w["name"] else name).strip(), sure


async def wish(session, text: str) -> Intent | None:
    """An open window is to be closed, and it is plain which one."""
    from . import misheard
    from . import windows_tasks as w

    found = of_a_window(text)
    if found is None or getattr(session, "target_app", None):
        return None
    how, name, sure = found
    try:
        rows = [r for r in await w.windows() if w._is_ordinary(r)]
    except (InstantError, TimeoutError, OSError):
        return None
    if how == "this":
        return Intent("close_window", text="", keys=("",))
    if how == "name" and w._key(name) in w._MYSELF:
        return None
    if name:
        exact, _ = w.find(rows, name)
        if not exact and (app := misheard.app_called(name)):
            exact, _ = w.find(rows, app)
        if not exact:
            near = sorted(((max(misheard.likeness(name, w.app_name(r)), misheard.likeness(name, r.get("title") or "")), i) for i, r in enumerate(rows)), reverse=True)
            if near and near[0][0] >= 0.8 and (len(near) == 1 or near[0][0] - near[1][0] >= 0.1 or w.app_name(rows[near[0][1]]) == w.app_name(rows[near[1][1]])):
                if how == "name":
                    # "Close blander": a name that only sounds alike is asked about, always.
                    return Intent("close_app", text=name.casefold())
                exact = [rows[near[0][1]]]
    else:
        front = next((r for r in rows if r.get("hasFocus")), None)
        exact = [r for r in rows if front is not None and w._process(r) == w._process(front)]
    if not exact or re.search(r"\b(?:tabs?|onglets?)\b", text, _I) and any(r.get("hasFocus") and w._process(r) in w._BROWSERS for r in rows):
        return None  # "close the Discord tab", in a browser
    if how == "other":
        others = [r for r in exact if not r.get("hasFocus")]
        if len(exact) < 2 or len(others) != len(exact) - 1 or len(others) > 1:
            return None if len(exact) > 2 or not others else Intent("close_window", text=w.app_name(others[0]), keys=(str(others[0]["id"]),))
        return Intent("close_window", text=w.app_name(others[0]), keys=(str(others[0]["id"]),))
    several = len({r["id"] for r in exact})
    if several > 1:
        ahead = [r for r in exact if r.get("hasFocus")]
        if len(ahead) != 1:
            return None  # which one is asked about
        exact = ahead
    return Intent("close_window", text=w.app_name(exact[0]), keys=(str(exact[0]["id"]),))


async def close_window(session, intent: Intent) -> str:
    """`intent` of wish(): the same questions as for any other closing."""
    from . import windows_tasks as w

    if not intent.keys[0]:
        return await w.close_app(session, Intent("close_app", text=""))
    rows = await w.windows()
    chosen = [r for r in rows if str(r["id"]) == intent.keys[0]]
    if not chosen:
        return "It was already closed."
    if w._risky(chosen[0]):
        return await w.close_app(session, Intent("close_app", text=intent.text.casefold()))
    return await w.close_windows(session, chosen)
