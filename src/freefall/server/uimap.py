"""The windows of Godot and FreeCAD, as the programs themselves tell them:
where a thing is, what it does, its keys, what a menu holds, what is under the
mouse, how something is done; and opened or pressed when that is asked.

Nothing is guessed. The names, places and keys are read from the program that
is open now, in its own language (in_godot/screen.gd, in_freecad.py); what a
node or a setting of Godot means stands in Godot's own handbook. The plain
words for the panels are in godot_words.md and freecad_words.md, the usual
ways in godot_help.md and freecad_help.md: tests look all of them up in the
real programs. What is not known here is None, and goes on as before."""

from __future__ import annotations

import asyncio
import contextlib
import difflib
import functools
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from ..instant import InstantError
from .questions import Question

_I = re.I
_THE = r"(?:(?:the|an?|my|this|that|its|some|les?|la|une?|mon|ma|mes|ce|cette|du|des)(?: |$)|l')?"
_NOUN = r"(?:things?|stuff|tools?|buttons?|icons?|commands?|options?|settings?|modes?|features?|functions?|constraints?|nodes?|outils?|boutons?|commandes?|n[œo]e?uds?)"
_PLACE = r"(?:panels?|docks?|tabs?|windows?|views?|menus?|editors?|screens?|sections?|areas?|workbench(?:es)?|panneaux?|onglets?|fen[êe]tres?|ateliers?)"
_LEAD = re.compile(
    r"^(?:(?:okay|ok|so|hey|and|but|now|well|apollo|please|alors|bon|et|dis|um+|uh+)[, ]+|(?:can|could|would|will) you (?:please |also )?(?:tell me (?=wh|how|if))?|(?:tell|show) me (?=what|where|how|which)|do you know (?=what|where|how|which)"
    r"|i (?:want|need|would like|'d like) to know (?=what|where|how|which)|(?:est-ce que )?tu peux (?:me dire )?|peux-tu (?:me dire )?|dis-moi )+",
    _I,
)
_TOUR = re.compile(
    r"^(?:show me around(?: .*)?|give me (?:a|the) (?:quick |short |little )?tour(?: .*)?|(?:explain|describe|introduce|walk me through|show me|teach me)(?: to)?(?: me)? (?:the |this |its |your )?(?:whole |basic )?(?:godot |freecad |godot's |freecad's )?(?:interface|ui|user interface|layout|editor|program|software)(?: to me)?"
    r"|what(?:'s| are| is| do) all (?:of )?(?:these|those|this|the)(?: (?:panels?|buttons?|windows?|things?|tabs?|stuff|docks?|menus?|icons?))*(?: for| do| mean)?(?: here)?|(?:i'm|i am) (?:completely |totally |a bit |really )?(?:new|lost|a beginner)\b.*|how does (?:this|the|it|godot|freecad)(?: (?:program|app|software|editor|interface|thing|whole thing))? work"
    r"|explique(?:-moi)? (?:l'interface|la fen[êe]tre|ce logiciel|ce programme)|fais-moi (?:visiter|une visite)|c'est quoi tous ces (?:panneaux|boutons|trucs)|je suis perdue?.*)$",
    _I,
)
_HERE = re.compile(r"^(?:what am i (?:looking at|seeing)|where am i|what(?:'s| is) this (?:view|screen|window|page|panel|workbench)|(?:which|what) (?:workbench|view|editor) (?:is this|am i in|is open)|qu'est-ce que je (?:vois|regarde))(?: here| now| right now)?$", _I)
_UNDER = re.compile(
    r"^(?:what(?:'s| is| are| does| do) (?:this|that|these)(?: (?:one|thing|button|icon|tool|option|setting|menu|symbol|property|value|field|right|here|there))*(?: (?:do|mean|for|used for))*(?: here| there)?|what am i pointing (?:at|to)|what(?:'s| is) (?:under|below) (?:my |the )?(?:mouse|cursor|pointer)"
    r"|(?:explain|describe) (?:this|that)(?: (?:one|button|icon|tool|option|setting))?(?: to me)?|what does (?:this|that|it) do|c'est quoi (?:[çc]a|ce bouton|cette ic[ôo]ne|cet outil)|[àa] quoi (?:[çc]a sert|sert (?:[çc]a|ce bouton|cet outil))|que fait (?:ce bouton|cet outil|[çc]a))$",
    _I,
)
_X = r"(?P<x>[\w' /+&.-]{2,60}?)"
_LISTED = re.compile(rf"^(?:what(?:'s| is| are| do i have| does it have)? (?:in|under|inside) (?:the )?{_X} menu|(?:read|list|show)(?: me)? (?:everything in )?(?:the )?{_X.replace('<x>', '<y>')} menu(?: entries| items)?|what does the {_X.replace('<x>', '<z>')} menu (?:have|contain|do)|qu'est-ce qu'il y a dans le menu {_X.replace('<x>', '<f>')})$", _I)
_IN_MENU = re.compile(rf"^(?:what(?:'s| is| are| do i have)? (?:in|under|inside|behind) (?:the )?{_X}|(?:open|show(?: me)?|ouvre|affiche|montre) (?:the |le )?{_X.replace('<x>', '<y>')} menu|(?:ouvre|affiche|montre) le menu {_X.replace('<x>', '<z>')})$", _I)
_KINDS = re.compile(r"^(?:(?:what|which)(?: other)? (?P<k>menus|panels|docks|tabs|workbenches|tools)(?: (?:are there|does it have|do i have|can i (?:open|use)|exist|has it got))?(?: here| in here)?|(?:list|show me|name) (?:all )?(?:the )?(?P<k2>menus|panels|docks|workbenches)|quels (?:sont les )?(?P<k3>menus|panneaux|ateliers).*)$", _I)
_AT = re.compile(r"^what(?:'s| is| are| does| do)(?: all)? (?:(?:the|that|this|these|those) )?(?:(?:panels?|things?|tabs?|windows?|parts?|areas?|lists?|stuff|buttons?|box(?:es)?)(?: that(?:'s| is| are))? )?(?:here |there )?(?:on|at|in) the (?P<at>left|right|bottom|top)(?: (?:side|hand side|corner|of the (?:window|screen)))?(?: (?:for|do|mean|there|here))*$", _I)
_KEYED = re.compile(
    r"^what(?:'s| does| do| is| happens (?:when|if) i (?:press|hit|push))(?: the)?(?: keys?| shortcut)? ?(?P<k>(?:(?:ctrl|control|shift|alt)[ +-]*(?:and |plus )?)+(?:f\d{1,2}|[a-z\d]|delete|del|space|tab|enter|escape|esc|comma)|f\d{1,2}|(?:delete|space(?: ?bar)?|tab|escape|[a-z\d])(?= (?:key|do)\b))(?: key| button)?(?: (?:do|for))?$",
    _I,
)
_WHICH = re.compile(rf"^(?:what do i (?:press|click(?: on)?|hit|push) (?:to|for|if i want to)|(?:which|what) (?:button|icon|tool|menu|command) (?:is (?:for|to|the one (?:for|to|that))|(?:do|should|can) i (?:press|click(?: on)?|use|need|take) (?:to|for)|(?P<v>[a-z]+s))) ?{_THE}{_X}$", _I)
_BENCH = re.compile(r"^(?:which|what) workbench (?:(?:do|should|can|must) i (?:use|need|take|open|choose|pick)|is (?:the )?(?:best|good|right|one|there)?)(?: one)? ?(?:for|to|if i want to|when i want to) (?P<x>.+)$", _I)
_CLOSE = re.compile(rf"^(?:close|leave|exit|get out of|ferme[rz]?) {_THE}{_X}(?: again| now)?$", _I)
_CAN = re.compile(rf"^what (?:can|could) (?:i|you|one) (?:do|make) (?:in|with|on) (?:the )?{_X}(?: workbench)?$", _I)
_SET = re.compile(rf"^(?:where (?:do|can|could) i (?:change|set|turn on|turn off|switch on|switch off|choose|edit|adjust|enable|disable|find the settings? (?:for|of))|where(?:'s| is| are) the settings? (?:for|of|to)|where (?:is|are) (?P<s>[\w ]+?) settings?$|o[ùu] (?:est-ce que je |je )?(?:change|r[èe]gle|mets)) ?{_THE}{_X}?$", _I)
_WHERE = re.compile(rf"^(?:where(?:'s| is| are| did| do i (?:find|see|get)| can i (?:find|see|get)| has)|how do i (?:find|get to)|i (?:can't|cannot|don't) (?:find|see)|find|o[ùu] (?:est|sont|se trouve(?:nt)?|je trouve)|je (?:ne )?trouve pas) {_THE}{_X}(?: (?:gone|go|went|is|located|hidden|hiding|any ?more|now|disappeared?|been))*$", _I)
_SPOT = re.compile(rf"^(?:the )?(?:things?|buttons?|options?|settings?|places?|menus?|switch|spot) (?:to|for|where (?:i|you) (?:can )?|that (?:lets me |can )?)(?P<x>.+)$", _I)
_KEYS = re.compile(
    rf"^(?:(?:what(?:'s| is| are) )?(?:the )?(?:keyboard )?(?:shortcuts?|hotkeys?|keys?) (?:for|of|to)|(?:what|which) (?:keyboard )?(?:keys?|shortcuts?|hotkeys?) (?:is|for|(?:do|can) i (?:press|use) (?:for|to)|does|do i need (?:for|to)|(?P<v>runs?|starts?|stops?|opens?|saves?|adds?|plays?|closes?|shows?|undoes|pauses?))|quel(?:le)? est (?:le raccourci|la touche) (?:de|du|pour|d')) ?{_THE}{_X}$",
    _I,
)
_DIFF = re.compile(rf"^(?:what(?:'s| is) the difference between|how (?:is|are)|quelle est la diff[ée]rence entre) {_THE}(?P<a>[\w' -]{{2,40}}?) (?:and|different from|et) {_THE}(?P<b>[\w' -]{{2,40}}?)(?: different)?$", _I)
_DOES = re.compile(
    rf"^(?:what (?:does|do) {_THE}{_X}(?: (?:do|does|mean|stand for))+|what(?:'s| is| are) {_THE}(?!(?:use|point|purpose|job) of ){_X.replace('<x>', '<y>')}(?: (?:for|used for|good for|here for))?|(?:explain|describe)(?: to me)? {_THE}{_X.replace('<x>', '<z>')}(?: to me)?|what do i use {_THE}{_X.replace('<x>', '<u>')} for|what(?:'s| is) the (?:use|point|purpose|job) of {_THE}{_X.replace('<x>', '<w>')}"
    rf"|[àa] quoi (?:sert|servent) {_THE}{_X.replace('<x>', '<f>')}|c'est quoi {_THE}{_X.replace('<x>', '<g>')}|que fait {_THE}{_X.replace('<x>', '<h>')}|qu'est-ce qu(?:e c'est qu')?(?:'|e )?{_THE}{_X.replace('<x>', '<i>')})$",
    _I,
)
_HOW = re.compile(r"^(?:how (?:do|can|would|should|could|to) ?(?:i|you|we|one)?|what(?:'s| is) the (?:best |right |easiest )?way to|what do i (?:do|click|press|need) to|(?:show|tell|teach) me how to|explain how to|comment (?:je |on |est-ce qu'on |est-ce que je |tu |faire (?:pour )?)?(?:peux |peut |fait |fais )?)\b ?(?P<x>.+)$", _I)
_ON = r"(?:turn|switch|put) on|enable|activate|active[rz]?|coche[rz]?|tick|check"
_OFF = r"(?:turn|switch) off|disable|deactivate|hide|untick|uncheck|d[ée]sactive[rz]?|cache[rz]?|masque[rz]?"
_PRESS = re.compile(
    rf"^(?:(?P<on>{_ON})|(?P<off>{_OFF})|(?P<do>open(?: up)?|show(?: me)?|go (?:back )?(?:in)?to|switch (?:back |over )?to|change to|bring (?:up|back)|get(?: me)?(?: back)?|take me to|click(?: on)?|press|select|choose|pick|use|start|toggle|ouvre[rz]?|affiche[rz]?|montre[rz]?(?:-moi)?|va (?:dans|sur|[àa])|passe[rz]? (?:[àa]|sur|en|au)|clique[rz]? sur|choisis))"
    rf" {_THE}(?P<x>[\w' /+&.>-]{{2,60}}?)(?: (?P<after>on|off))?$",
    _I,
)
_FRENCH = re.compile(r"^(?:comment|o[ùu]|quel|quelle|quels|pourquoi|qu'est|c'est|est-ce|[àa] quoi|que |je |montre|explique|ouvre|affiche|passe|va )", _I)
# What ends, throws away or changes many things at once is asked about first.
_RISKY = re.compile(r"\b(?:quit|exit|reload|clear|delete|remove|close all|close scene|reset|upgrade|pack|set ?up|create/override|uninstall|merge|revert|export project)\b", _I)


def _plain(text: str) -> str:
    return _LEAD.sub("", " ".join(text.replace("’", "'").split()).strip(" .!?,")).strip(" ,")


def _key(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("œ", "oe").replace("&", " "))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"(?<=[a-z])'s\b", "", re.sub(r"\b(\d) d\b", r"\1d", text))
    return " ".join(re.sub(r"[^\w+]", " ", text).split())


def asks(text: str) -> tuple[str, ...] | None:
    """What is asked about the window, before it is known whether it has it."""
    said = " ".join(text.replace("’", "'").split()).strip(" .!?,")
    t = _plain(text)
    if not t or len(t) > 160:
        return None
    if _TOUR.match(said) or _TOUR.match(t):
        return ("tour",)
    if _HERE.match(t):
        return ("here",)
    if _UNDER.match(t):
        return ("under",)

    def of(m: re.Match) -> str:
        return next((v for k, v in m.groupdict().items() if v and k not in ("k", "v", "on", "off", "do", "after")), "").strip()

    if m := _AT.match(t):
        return ("at", m["at"].casefold())
    if m := _KEYED.match(t):
        return ("key", m["k"].casefold())
    if m := _BENCH.match(t):
        return ("bench", m["x"])
    if m := _WHICH.match(t):
        return ("which", f"{re.sub('s$', '', m['v'] or '')} {m['x']}".strip())
    if m := _KINDS.match(t):
        return ("kinds", (m["k"] or m["k2"] or m["k3"]).casefold())
    if m := _LISTED.match(t):
        return ("menu", of(m))
    if (m := _IN_MENU.match(t)) and not re.search(r"\b(?:game|scene|project|drawing|script|level|mouse|cursor|box|part)$", of(m), _I) or (m := re.match(r"^(?:open|show(?: me)?) the (?P<x>scene|project|part|script) menu$", t, _I)):
        return ("menu", of(m))
    if m := _CAN.match(t):
        return ("can", of(m))
    if m := _KEYS.match(t):
        return ("keys", f"{(m['v'] or '').rstrip('s')} {m['x']}".strip())
    if m := _DIFF.match(t):
        return ("difference", m["a"], m["b"])
    if (m := _SET.match(t)) and of(m):
        return ("setting", of(m))
    if (m := re.match(rf"^(?:open|show(?: me)?|go to|find)(?: me)? {_THE}(?:settings? (?:for|of) {_THE}{_X}|(?P<y>[\w ]{{3,40}}?) settings?)$", t, _I)) and not re.fullmatch(r"(?:the |my |your )?(?:project|editor|game)|the|my|your|its|windows|apollo'?s?|pc|computer|system", of(m), _I):
        return ("change", of(m))
    if m := _HOW.match(t):
        return ("where", re.sub(rf"^(?:find|get to) {_THE}", "", m["x"], flags=_I)) if re.match(r"(?:find|get to) ", m["x"], _I) else ("how", m["x"])
    if m := re.match(r"^where (?:do|can|could|should|would) (?:i|you|we) (?!find |see |get )(?P<x>.+)$", t, _I):
        return ("how", m["x"])
    if (m := _WHERE.match(re.sub(rf"^where ({_THE}.+?) (is|are|went)$", r"where \2 \1", t, flags=_I).replace("where went", "where is"))) and not re.match(r"(?:i|you|we|he|she|they|it) ", of(m), _I):
        return ("how", re.sub("ing$", "", spot["x"])) if (spot := _SPOT.match(of(m))) and len(spot["x"].split()) > 1 else ("where", of(m))
    if m := _DOES.match(t):
        return ("does", of(m))
    if (m := _CLOSE.match(t)) and not re.search(r"\b(?:and|then|puis|et)\b", of(m), _I):
        return ("close", of(m))
    if (m := _PRESS.match(t)) and not re.search(r"\b(?:and|then|puis|et)\b", m["x"], _I):
        after = (m["after"] or "").casefold()
        return ("press", m["x"].strip(), "on" if m["on"] or after == "on" else "off" if m["off"] or after == "off" else "")
    # "Which one ...?" and the like go on to the model; a name alone is a wish.
    return ("name", t) if not re.match(r"(?:wh\w+|how|why|is|are|do|does|did|can|que|qui|quoi|quel\w*|quand|qu'\w+|o[ùu]|comment|pourquoi)\b", t, _I) and 2 <= len(t.split()) <= 7 and not text.rstrip().endswith("?") else None


# ------------------------------------------------------------- what is there


@dataclass
class Thing:
    name: str  # in English, as the program calls it inside
    shown: str  # as it stands on the screen
    path: list[str]  # the menus it is in, in English
    way: list[str]  # and as they stand on the screen
    kind: str  # menu, button, panel, workbench
    keys: str = ""
    tip: str = ""
    on: bool = True
    ticked: bool | None = None
    at: list[int] | None = None
    panel: str = ""
    elsewhere: str = ""  # the workbench it is in, when that is not the one now
    ref: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Word:
    words: re.Pattern
    kind: str
    name: str
    text: str


@functools.cache
def _lines(file: str) -> tuple[tuple[str, ...], ...]:
    out = []
    for line in Path(__file__).with_name(file).read_text("utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            out.append(tuple(p.strip() for p in line.removesuffix("|").split(" | ")))
    return tuple(out)


@functools.cache
def words_of(app: str) -> tuple[Word, ...]:
    return tuple(Word(re.compile(rf"(?:{w})", _I), kind, name, text) for w, kind, name, text in _lines(f"{app}_words.md"))


@functools.cache
def ways_of(app: str) -> tuple[tuple[re.Pattern, str, str], ...]:
    return tuple((re.compile(row[0], _I), row[1], row[2] if len(row) > 2 else "") for row in _lines(f"{app}_help.md"))


@functools.cache
def _elsewhere() -> tuple[tuple[str, str], ...]:
    """(workbench, "Part > Boolean > Union"), of every workbench of FreeCAD."""
    out, wb = [], "All"
    for line in Path(__file__).with_name("freecad_menus.txt").read_text("utf-8").splitlines():
        if line.startswith("== "):
            wb = line[3:]
        elif line and not line.startswith("#"):
            out.append((wb, line))
    return tuple(out)


_HEAD = re.compile(r"^(?:panneau|onglet|fen[êe]tre|bouton|outil|menu) (?:(?:de la|des?|du|de) |de l'|d')", _I)


def word(app: str, said: str, *kinds: str) -> Word | None:
    said = _HEAD.sub("", re.sub(rf"^{_THE}", "", said.strip(), flags=_I))
    said = re.sub(rf"^{_PLACE} (?:for|of|with) {_THE}", "", said, flags=_I)  # "the tab for groups"
    for s in dict.fromkeys((said, _TAIL.sub("", said))):
        if (hit := next((w for w in words_of(app) if (not kinds or w.kind in kinds) and w.words.fullmatch(s)), None)) is not None:
            return hit
    return None


def by_name(app: str, name: str) -> Word | None:
    """What is written of the thing that has this name in the program."""
    key = _key(name)
    return next((w for w in words_of(app) if w.kind != "word" and key and (_key(w.name) == key or len(key) > 9 and key.startswith(_key(w.name)))), None)


def _as(named: Word, called: str) -> str:
    """"The Inspector panel", "the Part workbench", "Move Mode"."""
    noun = {"panel": " panel", "workbench": " workbench"}.get(named.kind, "")
    return f"The {called}{'' if noun and re.search(r'(?:View|Console|Map|Store|Editor)$', named.name) else noun}" if noun else called


_TAIL = re.compile(rf"(?: (?:{_NOUN}|{_PLACE}))+$", _I)


def find(said: str, things: list[Thing], loose: bool = True) -> Thing | None:
    """The thing whose own name was said, in English or as it stands on the
    screen. Without `loose`, only its very name."""
    full = _key(_HEAD.sub("", re.sub(rf"^{_THE}", "", said.strip(), flags=_I)))
    bare = _TAIL.sub("", full).strip() or full
    if not full:
        return None

    def names(t: Thing) -> set[str]:
        own = {_key(re.sub(r"^\d ", "", n)) for n in (t.name, t.shown) if n}
        return own | {_TAIL.sub("", n) for n in own if _TAIL.sub("", n)}

    def rank(t: Thing) -> tuple:
        return (bool(t.elsewhere), not t.on, {"panel": 0, "workbench": 1, "menu": 2, "button": 3}[t.kind], len(t.path))

    for want in dict.fromkeys((full, bare)):
        if hit := [t for t in things if want in names(t) or want.removesuffix("s") in names(t)]:
            return min(hit, key=rank)
    if not loose or len(bare) < 4 or bare in ("this", "that", "here", "thing", "things"):
        return None
    noun = bare != full
    parts = [w.removesuffix("s") for w in bare.split() if len(w) > 2 and w not in ("the", "and", "for", "with", "turn", "make")]
    things = [t for t in things if not t.elsewhere]
    if (hit := [t for t in things if len(_key(t.name).split()) > 1 and all(x in bare.split() for x in _key(t.name).split())]) and len(bare.split()) < 8:
        return min(hit, key=lambda t: (-len(_key(t.name).split()), *rank(t)))
    if parts and (hit := [t for t in things if any(all(re.search(rf"\b{re.escape(w)}", n) for w in parts) for n in names(t))]) and (len(parts) > 1 or len(bare) > 4 or noun):
        return min(hit, key=lambda t: (len(_key(t.name).split()), *rank(t)))
    near = max(things, key=lambda t: max((difflib.SequenceMatcher(a=bare, b=n).ratio() for n in names(t)), default=0), default=None)
    return near if near is not None and max((difflib.SequenceMatcher(a=bare, b=n).ratio() for n in names(near)), default=0) >= 0.86 else None


# ------------------------------------------------------------- how it is said


def _keys(keys: str) -> str:
    return keys.replace(", ", " then ").replace("+", " + ").replace("Comma", "comma")


def _called(t: Thing) -> str:
    return f"“{t.shown}”" if t.shown and _key(t.shown) != _key(t.name) else t.name


def side(at: list[int] | None, window: list[int] | None) -> str:
    """Where in the window something is, for somebody who looks at it."""
    if not at or not window or window[2] < 100 or window[3] < 100:
        return ""
    x, y = (at[0] + at[2] / 2 - window[0]) / window[2], (at[1] + at[3] / 2 - window[1]) / window[3]
    if at[2] < window[2] * 0.12 and at[3] < window[3] * 0.12:  # a button
        across = "left" if x < 0.33 else "right" if x > 0.67 else "middle"
        return f"at the {'top' if y < 0.34 else 'bottom' if y > 0.8 else 'side'}, {'in the middle' if across == 'middle' else f'on the {across}'}" if y < 0.34 or y > 0.8 else f"on the {across}" if across != "middle" else "in the middle"
    if x < 0.3 or x > 0.7:
        return f"on the {'left' if x < 0.3 else 'right'}" + (", at the top" if y < 0.4 and at[3] < window[3] * 0.7 else ", at the bottom" if y > 0.6 and at[3] < window[3] * 0.7 else "")
    return "at the bottom" if y > 0.55 and at[3] < window[3] * 0.75 else "in the middle"


def _place(t: Thing, window: list[int] | None = None) -> str:
    """"in the menu Part Design, under Subtractive Features. Its keys: ..."."""
    if t.kind == "menu" and len(t.way) > 1:
        where = f"in the menu {t.way[0]}" + (f", under {', then '.join(t.way[1:-1])}" if len(t.way) > 2 else "")
        if t.elsewhere:
            where = f"in the {t.elsewhere} workbench, {where}"
    elif t.kind == "workbench":
        where = "in the list of workbenches at the top, and in View > Workbench"
    else:
        where = side(t.at, window) or "in the window"
        if t.kind == "button" and t.panel:
            where = f"{where}, in the part “{t.panel}”"
    return where + (f". Its keys: {_keys(t.keys)}" if t.keys else "")


def brief(text: str, most: int = 45) -> str:
    """The first sentence or two of a handbook, to be read out loud."""
    text = re.sub(r"\[codeblocks?\].*?\[/codeblocks?\]", " ", text, flags=re.S)
    text = re.sub(r"\[(?:method|member|signal|constant|enum|param|annotation|constructor|operator|theme_item) ([^\]]+)\]", r"\1", text)
    for short, whole in (("LMB", "left mouse button"), ("RMB", "right mouse button"), ("MMB", "middle mouse button")):
        text = text.replace(short, whole)
    text = re.sub(r"\[/?(?:b|i|code|kbd|url|center|br|codeblock)(?:[ =][^\]]*)?\]", "", text)
    text = re.sub(r"\[([A-Za-z@]\w*)\]", r"\1", text).replace("$DOCS_URL", "")
    text = " ".join(text.split())
    out = ""
    for part in re.split(r"(?<=[a-z\d)”\"]\.)\s+(?=[A-Z])", text):
        if out and len((out + " " + part).split()) > most:
            break
        out = f"{out} {part}".strip()
        if len(out.split()) > 11:
            break
    return " ".join(out.split()[: most + 25]).rstrip(" :,") if out else ""


def _low(text: str) -> str:
    return text if re.match(r"[A-Z]{2}|[A-Z]\w*[A-Z]", text) else text[:1].lower() + text[1:]


async def point(session, at: list[int] | None, words: str) -> None:
    """Apollo's cloud flies to it: seen is quicker than said."""
    if not at or getattr(session, "aim", None) is None:
        return
    with contextlib.suppress(KeyError, TypeError, ValueError, IndexError, AttributeError):
        d = next(iter(getattr(session, "displays", {}).values()))
        by = float(d.get("scale") or 1) or 1
        # A wide panel is shown at its head, not in its middle.
        x, y = at[0] + at[2] / 2, at[1] + min(at[3] / 2, 40)
        await session.aim(words[:40], (float(d["origin"][0]) + x / by, float(d["origin"][1]) + y / by))


def in_its_words(told: str, things: list[Thing]) -> str:
    """The menus of a written way, as they stand on this screen."""
    from .freecad import _PATH, _VERB

    if not any(_key(t.name) != _key(t.shown) for t in things):
        return told

    def there(m: re.Match) -> str:
        verb = _VERB.match(m[0])
        said = [_key(p) for p in (m[0][verb.end() :] if verb else m[0]).split(" > ")]
        t = next((t for t in things if t.kind == "menu" and [_key(p) for p in t.path] == said), None)
        if t is None and len(said) > 1:  # "Project > Project Settings, under Display"
            t = next((t for t in things if t.kind == "menu" and len(t.path) == 2 and [_key(p) for p in t.path] == said[:2]), None)
            said = said[2:]
            return (verb[0] if verb else "") + " > ".join([*t.way, *m[0].split(" > ")[2:]]) if t is not None else m[0]
        return (verb[0] if verb else "") + " > ".join(t.way) if t is not None else m[0]

    return _PATH.sub(there, told)


# ---------------------------------------------------------------- the programs


class Window:
    """One of the two programs, as it is now."""

    app = ""
    title = ""
    things: list[Thing] | None = None
    window: list[int] | None = None

    async def read(self) -> None: ...
    async def press(self, t: Thing, want: bool | None) -> str: ...

    async def under(self) -> dict:
        return {}

    async def doc(self, said: str) -> dict:
        return {}

    async def tip(self, t: Thing) -> str:
        return t.tip

    async def close(self, said: str) -> str | None:
        return None

    def tops(self) -> list[str]:
        return list(dict.fromkeys(t.way[0] for t in self.things if t.kind == "menu" and not t.elsewhere))

    def inside(self, top: str) -> list[str]:
        return list(dict.fromkeys(t.way[1] for t in self.things if t.kind == "menu" and not t.elsewhere and t.way[0] == top and len(t.way) > 1))


class Godot(Window):
    app, title = "godot", "Godot"
    MAIN = ("Scene", "Project", "Debug", "Editor", "Help")

    def __init__(self, folder: Path):
        self.folder = folder

    async def _ask(self, what: str, **more):
        from . import godot

        return await godot.ask(self.folder, what, **more)

    async def read(self) -> None:
        told = await self._ask("screen")
        self.window, self.things = told["window"], []
        for t in told["tabs"]:  # the window holds at least what is in it
            if t["seen"] and t["at"][0] >= self.window[0] and t["at"][1] >= self.window[1]:
                self.window[2:] = [max(self.window[k + 2], t["at"][k] + t["at"][k + 2] - self.window[k]) for k in (0, 1)]
        tidy = lambda n: re.sub(r"\s*(?:\.\.\.|…)$", "", n)  # noqa: E731
        docks = {}
        for m in told["menus"]:
            if not m["seen"] or m["path"][0].startswith("Sort") or m["path"][-1] in ("?", ""):
                continue
            path, way = [tidy(p) for p in m["path"]], [tidy(p) for p in m["shown"]]
            ref = {"from": m["from"], "n": m["n"], "name": m["path"][-1]}
            if path[:2] == ["Editor", "Editor Docks"]:
                docks[path[-1]] = (ref, m)
                continue
            self.things.append(Thing(path[-1], way[-1], path, way, "menu", m["keys"], m["tip"], m["on"], m.get("ticked"), None, "", "", ref))
        for t in told["tabs"]:
            if t["name"] in docks:
                ref, m = docks.pop(t["name"])
                self.things.append(Thing(t["name"], t["shown"], [t["name"]], [t["shown"]], "panel", m["keys"], "", True, t["now"], t["at"], "", "", ref))
            elif t["seen"] and t["name"] and not t["name"].startswith("@"):
                self.things.append(Thing(t["name"], t["shown"], [t["name"]], [t["shown"]], "panel", "", "", True, t["now"], t["at"], "", "", {"from": t["from"], "n": t["n"], "name": t["name"]}))
            elif t["name"] in ("Input Map", "Localization", "Globals", "Addons"):  # of a window that is closed
                self.things.append(Thing(t["name"], t["shown"], [t["name"]], [t["shown"]], "panel", "", "", True, False, None, "", "", {"from": t["from"], "n": t["n"], "name": t["name"], "in": "Project Settings"}))
        for name, (ref, m) in docks.items():
            self.things.append(Thing(name, tidy(m["shown"][-1]), [name], [tidy(m["shown"][-1])], "panel", m["keys"], "", True, None, None, "", "", ref))
        for b in told["buttons"]:
            name = tidy(b["name"]) or re.split(r"[.\n]", b["tip"])[0][:60]
            if name:
                self.things.append(Thing(name, tidy(b["shown"]) or name, [name], [name], "button", b["keys"], b["tip"], b["on"], b["down"], b["at"], b["panel"], "", {"from": b["from"], "name": name}))

    async def press(self, t: Thing, want: bool | None) -> str:
        if want is not None and t.kind == "menu" and t.ticked is want:
            return f"{_called(t)} is {'on' if want else 'off'} already."
        if t.ref.get("in") and (over := next((x for x in self.things if x.kind == "menu" and x.name == t.ref["in"]), None)) is not None:
            await self._ask("press", **over.ref)
        got = await self._ask("press", **t.ref)
        if got.get("window"):
            return f"{_called(t)} is open."
        if t.kind == "panel":
            return f"Here is the {_called(t)} panel."
        if "ticked" in got:
            return f"{_called(t)} is {'on' if got['ticked'] else 'off'} now."
        if "down" in got:
            return f"{_called(t)}: {'on' if got['down'] else 'off'}."
        return f"Done: {_called(t) if t.name != 'Default' else ' > '.join(t.way[-2:])}."

    async def under(self) -> dict:
        return await self._ask("under")

    async def doc(self, said: str) -> dict:
        return await self._ask("doc", words=said)

    async def close(self, said: str) -> str | None:
        shut = await self._ask("close", name="" if re.fullmatch(r"(?:it|this|that|(?:this |that )?(?:window|dialog|box|popup))", said, _I) else _key(_TAIL.sub("", said)))
        return f"I closed “{shut['closed']}”." if shut.get("closed") else None


class FreeCAD(Window):
    app, title = "freecad", "FreeCAD"

    def __init__(self, pid: int):
        self.pid = pid

    async def _ask(self, what: str, **more):
        from . import freecad

        return await freecad.ask(self.pid, what, **more)

    async def read(self) -> None:
        rows, now = await self._ask("commands"), await self._ask("window")
        self.window, self.things, self.now, self.rows = now["at"], [], now["workbench"], rows
        there = {}
        for wb, line in _elsewhere():
            there.setdefault(line.rsplit(" > ", 1)[-1], (wb, line.split(" > ")))
        known = set()
        for r in rows:
            if len(r["path"]) < 2:  # only a button in a toolbar
                if r["tip"] and r.get("id"):
                    self.things.append(Thing(r.get("en") or r["path"][0], r["path"][0], [r["path"][0]], r["path"], "button", r["keys"], r["tip"], r["on"], None, now["buttons"].get(r["id"]), "", "", {"path": r["path"]}))
                continue
            name = r.get("en") or r["path"][-1]
            if r["path"][0] == "View" and name in now["workbenches"]:
                continue  # View > Workbench: they are things of their own, below
            known.add(name)
            path = [*there[name][1][:-1], name] if name in there else [*r["path"][:-1], name]
            self.things.append(Thing(name, r["path"][-1], path, r["path"], "menu", r["keys"], r["tip"], r["on"], r.get("ticked"), now["buttons"].get(r.get("id", "")), "", "", {"path": r["path"]}))
        for d in now["docks"]:
            self.things.append(Thing(d["name"], d["shown"], [d["name"]], [d["shown"]], "panel", "", "", True, d["seen"], d["at"] if d["seen"] else None, "", "", {"dock": d["name"]}))
        for name, shown in now["workbenches"].items():
            self.things.append(Thing(name, shown, [name], [shown], "workbench", "", "", True, name == self.now, None, "", "", {"workbench": name}))
        for wb, line in _elsewhere():
            path = line.split(" > ")
            if path[-1] not in known and wb != "All":
                known.add(path[-1])
                self.things.append(Thing(path[-1], path[-1], path, path, "menu", "", "", False, None, None, "", wb))

    async def press(self, t: Thing, want: bool | None) -> str:
        if t.kind == "panel":
            show = want is not False
            await self._ask("do", ops=[{"do": "dock", "name": t.ref["dock"], "show": show}], title="")
            return f"Here is the {_called(t)}{'' if re.search('View|Console', t.name) else ' panel'}." if show else f"{_called(t)} is hidden."
        if t.kind == "workbench":
            await self._ask("do", ops=[{"do": "workbench", "name": t.name}], title="")
            about = word("freecad", f"{t.name} workbench", "workbench")
            return f"{_called(t)}." + (f" It {about.text}." if about else "")
        if t.elsewhere:
            raise InstantError(f"{t.name} is {_place(t)}. Say “go to the {t.elsewhere} workbench” first.")
        if want is not None and t.ticked is want:
            return f"{_called(t)} is {'on' if want else 'off'} already."
        got = await self._ask("do", ops=[{"do": "command", "path": t.ref["path"]}], title="")
        if got["failed"]:
            raise InstantError(f"FreeCAD could not do it: {got['failed'][0][1]}.")
        return f"Done: {_called(t)}." if want is None else f"{_called(t)} is {'on' if want else 'off'} now."

    async def under(self) -> dict:
        return await self._ask("under")

    async def tip(self, t: Thing) -> str:
        if t.elsewhere and not t.tip:  # known only once that workbench is loaded
            t.tip = str((await self._ask("about", name=t.name, workbench=t.elsewhere)).get("tip") or "")
        return t.tip

    async def close(self, said: str) -> str | None:
        t = next((t for t in _written(self, said) if t.kind == "panel" and t.ticked), None)
        return await self.press(t, False) if t is not None else None

    def tops(self) -> list[str]:
        return list(dict.fromkeys(r["path"][0] for r in self.rows if len(r["path"]) > 1))

    def inside(self, top: str) -> list[str]:
        return list(dict.fromkeys(r["path"][1] for r in self.rows if len(r["path"]) > 1 and r["path"][0] == top))


async def in_front(session) -> Window | None:
    """The program in front, when it is one of these two and can be asked."""
    from . import freecad, godot

    app = str(getattr(session, "front_app", str)() or "").casefold()
    with contextlib.suppress(InstantError, OSError, ValueError):
        if app.startswith("godot") and (folder := await asyncio.to_thread(godot.link)) is not None:
            return Godot(Path(folder))
        if app.startswith("freecad") and (pid := await asyncio.to_thread(freecad.linked)) is not None:
            return FreeCAD(pid)
    return None


async def entries(session) -> dict | None:
    """Its menus and panels as menus.py knows those of other programs: the
    model then finds what was said in quite other words."""
    if (w := await in_front(session)) is None:
        return None
    try:
        await w.read()
    except (InstantError, KeyError, TypeError, ValueError):  # an older helper
        return None
    rows, seen = [], set()
    for t in w.things:
        path = " > ".join(t.path) if len(t.path) > 1 else f"{ {'panel': 'Panels', 'workbench': 'Workbenches'}.get(t.kind, 'Tools') } > {t.name}"
        if t.elsewhere or path in seen or t.kind == "button" and len(t.name.split()) > 6:
            continue
        seen.add(path)
        rows.append({"id": len(rows), "path": path, "shown": " > ".join(t.way) if len(t.way) > 1 else t.shown, "on": t.ticked is True, "off": not t.on, "thing": (w, t)})
    return {"ok": True, "program": w.title, "window": w.title, "entries": rows} if rows else None


async def pick(session, thing: tuple[Window, Thing], want: bool | None) -> str:
    w, t = thing
    told = await w.press(t, want)
    await point(session, t.at, t.shown or t.name)
    return told


# ----------------------------------------------------------------- the answers


def _pressed(keys: str) -> frozenset[str]:
    names = {"control": "ctrl", "comma": "comma", "del": "delete", "escape": "esc", "spacebar": "space", "enter": "return"}
    return frozenset(names.get(k, k) for k in re.findall(r"[a-z\d]+", re.sub(r"\b(?:and|plus)\b|space bar", lambda m: "space" if "bar" in m[0] else " ", keys.casefold())))


async def _keyed(w: Window, session, keys: str) -> str | None:
    """What a key does, of all that the program tells the keys of."""
    want = _pressed(keys)
    hit = [t for t in w.things if t.keys and "," not in t.keys and _pressed(t.keys) == want]
    if not hit:  # keys that stand in no menu
        named = word(w.app, "key " + " ".join(sorted(want, key=lambda k: (k not in ("ctrl", "shift", "alt"), k))), "word")
        return named.text if named else None
    t = min(hit, key=lambda t: (t.kind != "button" and not t.on, len(t.path)))
    known = by_name(w.app, t.name)
    tip = known.text if known and known.kind == t.kind else ""
    return f"{_keys(t.keys)}: {_called(t)}." + (f" It {tip}." if tip else "") + (f" It is {_place(t, w.window).split('. Its keys')[0]}." if t.kind != "panel" else "")


async def _at(w: Window, session, where: str) -> str | None:
    """The panels on one side of the window, and what the open one is for."""
    if where == "top":
        return f"At the top are the menus: {', '.join(t for t in w.tops() if w.app != 'godot' or any(x.way[0] == t and x.path[0] in Godot.MAIN for x in w.things if x.kind == 'menu'))}." + (" Beside them you change between 2D, 3D, Script and Game, and at the right are the buttons that start and stop the game." if w.app == "godot" else " Under them are the tools of the workbench that is open.")
    there = [t for t in w.things if t.kind == "panel" and t.at and (w.app == "godot" or t.ticked) and side(t.at, w.window).split(",")[0].endswith(where) and by_name(w.app, t.name)]
    if not there:
        return f"I see no panel {'at' if where == 'bottom' else 'on'} the {where} now. Say “which panels are there”."
    first = [t for t in there if t.ticked] or there[:1]
    await point(session, first[0].at, first[0].shown)
    others = [_called(t) for t in there if t not in first]
    told = " ".join(f"{_as(known, _called(t))} {known.text}." for t in first[:2] if (known := by_name(w.app, t.name)))
    return told + (f" Beside it: {', '.join(others[:5])}." if others else "")


def _inside(w: Window, said: str) -> str | None:
    """A menu inside a menu: what it holds."""
    want = {_key(said), _key(_TAIL.sub("", said))}
    for t in w.things:
        for k in range(1, len(t.path) - 1):
            if t.kind == "menu" and not t.elsewhere and (_key(t.path[k]) in want or _key(t.way[k]) in want):
                rows = list(dict.fromkeys(x.way[k + 1] for x in w.things if x.kind == "menu" and x.way[: k + 1] == t.way[: k + 1] and len(x.way) > k + 1))
                return f"{t.way[k]} is in the menu {t.way[0]}. In it are: {', '.join(rows[:14])}{' and more' if len(rows) > 14 else ''}. Say one of them and I choose it."
    return None


_FOR = tuple((re.compile(rf"\b(?:{a})", _I), b) for a, b in (
    (r"hous|build(?:ing|s\b)|wall|room|roof|stair|window|architect|garage|maison", "BIM"), (r"paper|blueprint|technical draw|dimension(?:ed|s)? draw|print(?:ed)? (?:plan|page)|plans?\b", "TechDraw"),
    (r"strong|strength|force|stress|break|bend|load|weight it can", "FEM"), (r"mill|cnc|router|g-?code|machine (?:it|a|the)|engrav", "CAM"), (r"stl|mesh|scan|repair|triangle", "Mesh"),
    (r"assembl|put .*together|joints?|hinge|moving|move|turn against", "Assembly"), (r"table|numbers|spreadsheet|formula", "Spreadsheet"), (r"curved|skin|car body|surface", "Surface"),
    (r"2d|flat|lines", "Draft"), (r"join|boolean|combine|simple shapes", "Part"), (r"sketch|constraint", "Sketcher"), (r"print|solid|part|bracket|box|gear|holder|case|screw|hole|design|start|begin|model", "Part Design"),
))  # fmt: skip


async def _close(w: Window, session, said: str, text: str) -> str | None:
    if (told := await w.close(said)) is not None:
        return told
    own = next((t for t in _written(w, said) if t.kind == "panel"), None)
    if own is not None and w.app == "godot":
        return await _open(w, session, said, "off", text)
    if own is not None:
        return f"The {_called(own)} is closed already."
    return await _open(w, session, f"close {said}", "", text, True)


async def _open(w: Window, session, said: str, want: str, text: str, whole: bool = False) -> str | None:
    """Opened or pressed. `whole`: nothing says that it is to be pressed but
    its own name ("reload the project"), so it has to be a menu's."""
    said = said.strip()
    if ">" in said:  # "Project > Project Settings", as it was read out
        said = said.rsplit(">", 1)[-1].strip()
    only = _written(w, said)
    t = only[0] if only else find(said, [t for t in w.things if t.kind == "menu" and not t.elsewhere] if whole else w.things, loose=len(_key(said).split()) > 1)
    if whole and (t is None or not only and not _of_it(said, t)):
        t = next((t for t in w.things if t.kind == "button" and len(_key(t.name).split()) > 1 and t.at and _of_it(said, t) and len(_key(t.name).split()) <= len(_key(said).split())), None)
        if t is None:
            return None
    if w.app == "godot" and re.fullmatch(r"(?:the )?grid(?: lines)?", said, _I):  # an entry each for on and off
        flat = any(x.name == "2D" and x.ticked for x in w.things if x.kind == "panel")
        t = next((x for x in w.things if x.path == (["View", "Grid", "Hide" if want == "off" else "Show"] if flat else ["View", "View Grid"])), t)
        if flat and t is not None:
            await w.press(t, None)
            return f"The grid is {'hidden' if want == 'off' else 'there'} now."
    if t is None and not whole:
        return _inside(w, said)
    if t is None or t.kind == "button" and re.match(r"(?:Run|Stop|Pause) ", t.name):
        return None  # the game is run as before: what goes wrong is told then
    if not t.on and not t.elsewhere:
        raise InstantError(f"{_called(t)} is grey now: it can't be used here at the moment. It is {_place(t, w.window)}.")
    if t.kind == "panel" and want == "off" and w.app == "godot":
        if t.at and side(t.at, w.window) == "at the bottom":
            await w._ask("hide")
            return f"The {_called(t)} panel is hidden. Say “show the {t.name.casefold()}” and it is back."
        return None

    async def go(_session=None) -> str:
        return await w.press(t, {"on": True, "off": False}.get(want))

    if _RISKY.search(t.name):
        raise Question(f"“{t.shown or t.name}”: shall I do that? Say yes or no.", [("", go)])
    told = await go()
    await point(session, t.at, t.shown or t.name)
    return told


def _written(w: Window, said: str) -> list[Thing]:
    """What the word lists know under these words, as far as it is there now."""
    named = word(w.app, said, "panel", "workbench", "menu", "button")
    if named and named.name == "Property View" and not any(t.name == named.name for t in w.things):
        named = by_name("freecad", "Model")  # they are its lower half
    return [t for t in sorted(w.things, key=lambda t: bool(t.elsewhere)) if named and t.kind == named.kind and (t.name == named.name or t.kind == "button" and _key(t.name).startswith(_key(named.name)))]


def _of_it(said: str, t: Thing) -> bool:
    """Every word that was said is one of the name, but for one."""
    one = lambda words: [x.removesuffix("s") for x in _key(words).split()]  # noqa: E731
    own, said = set(one(t.name)) | set(one(t.shown)), _TAIL.sub("", _key(said)) or said
    left = [x for x in one(said) if x not in own and x not in ("the", "a", "an", "of", "my", "this", "to", "le", "la", "les", "du", "de")]
    return not left and len(own) <= len(_key(said).split()) + 1


async def _setting(w: Window, session, said: str, go: bool) -> str | None:
    """A setting of Godot, by its words in Godot's own handbook."""
    if w.app != "godot":
        return None
    found: list[dict] = []
    said = re.sub(r"\bfull ?screen\b", "window size mode", re.sub(r"\b(?:window|screen|game) size\b|\bsize of the (?:window|game|screen)\b|\bresolution\b", "viewport width", said, flags=_I), flags=_I)
    for t in dict.fromkeys((_key(said), _key(_TAIL.sub("", said)), re.sub(r"\b(?:of|the|for|my|godot|editor|in|to|game)\b", " ", _key(said)))):
        found = [s for s in (await w.doc(" ".join(t.split())))["settings"] if not re.search(r"\.\w+$|^debug/|^input/|sensors", s["path"])]
        if found:
            break
    if not found:
        return None
    asked = set(_key(said).split())
    best = min(found, key=lambda s: (s["editor"] != bool(re.search(r"\b(?:editor|godot|language|theme)\b", said, _I)), -len(asked & set(_key(s["path"].rsplit("/", 1)[-1]).split())), len(set(_key(s["path"]).split()) - asked), len(s["path"])))
    *groups, last = best["path"].split("/")
    title = lambda p: re.sub(r"\b([23])d\b", r"\1D", p.replace("_", " ")).title().replace("2d", "2D").replace("3d", "3D")  # noqa: E731
    where = f"{'Editor > Editor Settings' if best['editor'] else 'Project > Project Settings'}, under {' > '.join(title(g) for g in groups)}: {title(last)}"
    about = brief(best["text"], 30)
    if go:
        t = next((t for t in w.things if t.name == ("Editor Settings" if best["editor"] else "Project Settings")), None)
        if t is not None:
            await w.press(t, None)
            await w._ask("setting", words=last if len(last) > 6 else best["path"], editor=best["editor"])
            return f"Here it is: {title(last)}. {about}".strip()
    return f"In {where}." + (f" {about}" if about else "")


_OF_BENCH = re.compile(r"^(?P<x>.+?) (?:of|in|from|on|de|dans) (?:the |l'atelier )?(?P<wb>[\w ]+?)(?: workbench| menu)?$", _I)


async def _where(w: Window, session, said: str) -> str | None:
    if w.app == "freecad" and (m := _OF_BENCH.match(said)) and (bench := word("freecad", f"{m['wb']} workbench", "workbench")):
        there = [Thing(p[-1], p[-1], p, p, "menu", elsewhere=bench.name) for wb, line in _elsewhere() if wb == bench.name and (p := line.split(" > "))]
        if (t := find(m["x"], there)) is not None:
            return f"{t.name} is {_place(t)}."
    for named, t in ((word(w.app, said, x.kind), x) for x in _written(w, said)[:1]):
        if named.kind == "workbench":
            return f"{named.name} is a workbench. Choose it in the list at the top, or in View > Workbench. Say “go to {named.name}” and I open it."
        if named.kind != "panel":
            await point(session, t.at, t.shown)
            return f"{_called(t)} is {_place(t, w.window)}."
        if named.name != t.name:
            await point(session, t.at, t.shown)
            return f"The {named.name} is the lower half of the {_called(t)} panel, {side(t.at, w.window) or 'on the left'}. It {named.text}."
        if t.ref.get("in"):
            return f"{_called(t)} is a tab of Project > {t.ref['in']}. It {named.text}. Say “open the {t.name.casefold()}” and I open it."
        if t.at is None or t.ticked is False and w.app == "freecad":
            return f"{_as(named, _called(t))} is closed now. Say “show the {t.name.casefold()}” and I open it." + (" By hand it is in View > Panels." if w.app == "freecad" else " By hand it is in Editor > Editor Docks.")
        await point(session, t.at, t.shown)
        return f"{_as(named, _called(t))} is {side(t.at, w.window) or 'open'}. It {named.text}."
    if w.app == "freecad" and (named := word(w.app, said, "panel")) and named.name == "Property View":
        return f"The properties are in the lower half of the Model panel, where you see Data and View. It {named.text}."
    if named := word(w.app, said, "word"):
        if m := re.search(r"It is (?:set |chosen )?in (.+?)(?:, that .+)?\.$|The list is (.+?)\.$", named.text):
            return f"{named.name} is in {m[1]}." if m[1] else f"The list is {m[2]}."
    if (t := find(said, w.things)) is not None:
        await point(session, t.at, t.shown)
        return f"{_called(t)} is {_place(t, w.window)}." + (" It is grey now." if not t.on and not t.elsewhere else "")
    if (told := _inside(w, said)) is not None:
        return told
    # A setting only when all of its words were said, or it was called one.
    asked = len(_key(_TAIL.sub("", said)).split()) > 1 or re.search(r"\bsettings?\b", said, _I)
    return (await _setting(w, session, said, False) if asked and named is None else None) or (named.text if named else None)


async def _of_the_book(w: Window, said: str) -> str | None:
    """A kind of node, or a value of one, by its very name."""
    told = await w.doc(_key(said))
    if c := told.get("class"):
        return f"{c['name']}: {_low(brief(c['text'])) or brief(c['more'])}".rstrip(".") + "."
    if p := told.get("property"):
        return f"{p['name'].replace('_', ' ').capitalize()}: {_low(brief(p['text']))}".rstrip(".") + "."
    return None


async def _does(w: Window, session, said: str) -> str | None:
    named, bare = word(w.app, said), _TAIL.sub("", said)
    if w.app == "godot" and named is None or named is not None and bare != said and named.kind == "word" and not named.words.fullmatch(said):
        exact = find(said, w.things, loose=False)
        for k in dict.fromkeys((said, bare) if named is None else (said,)):
            if (exact is None or not exact.tip) and (told := await _of_the_book(w, k)) is not None:
                return told
    if named is not None:
        if named.kind == "word":
            return named.text
        t = next(iter(_written(w, said)), None)
        if t is not None and session is not None:
            await point(session, t.at, t.shown)
        told = f"{_as(named, _called(t) if t is not None else named.name)} {named.text}."
        return told + (f" It is {_place(t, w.window)}." if t is not None and named.kind in ("button", "menu") else "")
    t = find(said, w.things, loose=len(_key(said).split()) > 1)
    if t is not None:
        await w.tip(t)
    if t is not None and (known := by_name(w.app, t.name)) is not None and known.kind == t.kind:
        await point(session, t.at, t.shown)
        return f"{_as(known, _called(t))} {known.text}. It is {_place(t, w.window)}."
    if w.app == "godot":
        if (told := await _of_the_book(w, f"{bare} 2d")) is not None:
            return told
    if t is not None and t.tip and _key(t.tip) != _key(t.name):
        from .freecad import _tip

        tip = _tip({"path": [t.name], "tip": t.tip}) if w.app == "freecad" else brief(t.tip)
        if tip:
            await point(session, t.at, t.shown)
            return f"{_called(t)}: {_low(tip)}".rstrip(".") + f". It is {_place(t, w.window)}."
    if (told := _inside(w, said)) is not None:
        return told
    return await _setting(w, session, said, False) if len(_key(_TAIL.sub("", said)).split()) > 1 else None


async def _key_of(w: Window, said: str) -> str | None:
    said = re.sub(r"^(?:show|use|do|choose) ", "", said, flags=_I)
    said = {"run current scene": "run current scene", "play": "run project", "play the game": "run project", "run the game": "run project", "run": "run project", "stop game": "stop running project", "stop the game": "stop running project", "stop": "stop running project", "pause": "pause running project", "pause the game": "pause running project", "add node": "add child node",
            "add a node": "add child node", "script editor": "script", "code": "script", "help": "search help", "run the current scene": "run current scene", "run this scene": "run current scene", "play this scene": "run current scene"}.get(_key(re.sub(rf"\b{_THE}", "", said, flags=_I)) if w.app == "godot" else "", said) if w.app == "godot" else said  # fmt: skip
    t = next(iter(_written(w, said)), None) or find(said, w.things)
    if t is None:
        return None
    if t.elsewhere:
        return f"{t.name} is {_place(t)}. FreeCAD tells its keys only in there."
    return f"{_called(t)}: {_keys(t.keys)}." if t.keys else f"{_called(t)} has no keys of its own. It is {_place(t, w.window)}."


async def _menu(w: Window, said: str) -> str | None:
    tops = w.tops()
    english = {t.way[0]: t.path[0] for t in w.things if t.kind == "menu" and not t.elsewhere}
    want = _key(said)
    top = next((t for t in tops if want in (_key(t), _key(english.get(t, "")))), None) or next(iter(difflib.get_close_matches(said, tops, 1, 0.75)), None)
    if top is None:
        return None
    inside = w.inside(top)
    return f"{top}: {', '.join(inside[:22])}{' and more' if len(inside) > 22 else ''}."


async def _kinds(w: Window, kind: str) -> str | None:
    if kind.startswith(("panel", "dock", "tab", "panneau")):
        rows = [t for t in w.things if t.kind == "panel" and (w.app != "godot" or word("godot", f"{t.name} panel", "panel") or t.name in ("2D", "3D", "Script", "Game", "Asset Store", "Scene"))]
        return f"The panels are: {', '.join(dict.fromkeys(t.shown for t in rows))}. Ask me what one of them is for."
    if kind.startswith(("workbench", "atelier")):
        return f"The workbenches are: {', '.join(t.shown for t in w.things if t.kind == 'workbench')}. Ask me what one of them is for." if w.app == "freecad" else None
    if kind.startswith("menu"):
        tops = [t for t in w.tops() if w.app != "godot" or any(x.way[0] == t and x.path[0] in Godot.MAIN for x in w.things if x.kind == "menu")]
        return f"The menus are: {', '.join(tops)}. Ask me what is in one of them."
    return None


async def _under(w: Window, session) -> str | None:
    got = await w.under()
    name = got.get("shown") or got.get("name") or ""
    if got.get("kind") == "property":
        told = (await w.doc(got["property"].replace("_", " "))).get("property") or {}
        return f"This is the setting {name} of a {got['class']}" + (f": {_low(brief(told['text']))}".rstrip(".") if told.get("text") else "") + "."
    if name and (named := by_name(w.app, got["name"])):
        return f"This is {name}. It {named.text}."
    if name and got.get("menu") and (inside := await _menu(w, name)):
        return f"This is the menu {inside}"
    tip = got.get("tip") or ""
    if w.app == "freecad" and tip:
        from .freecad import _tip

        tip = _tip({"path": [got.get("name", "")], "tip": tip})
    tip = brief(tip)
    if tip or got.get("kind") in ("button", "entry"):
        if not got.get("name") or got["name"] == got.get("tip"):
            name, _, tip = (tip or name).strip(" .").partition(". ")
        return f"This is {name}" + (f": {_low(tip)}".rstrip(".") if tip and _key(tip) != _key(name) else "") + (f". Its keys: {_keys(got['keys'])}" if got.get("keys") else "") + "."
    if named := word(w.app, f"{got.get('panel') or ''} panel", "panel"):
        return f"This belongs to the {named.name} panel. It {named.text}."
    return None


_STOPS = {"godot": ("Scene", "FileSystem", "2D", "Inspector", "Output"), "freecad": ("Model", "Property View", "Tasks")}


async def _tour(w: Window, session) -> str:
    """The main parts one after the other; the cloud flies along."""
    if w.app == "godot":
        first = "At the top left are the menus, and in the middle of the top you change between 2D, 3D, Script and Game. The triangle at the top right starts the game."
        last = "Start with a node: say “add a player”. Ask me what any button is: point at it and say “what is this”."
    else:
        first = f"At the top is the list of workbenches: each is a set of tools for one kind of work, and it changes the menus. You are in {w.now} now."
        last = "To begin, say “make a box 40 by 30 by 10” or “make a new sketch”. Ask me what any button is: point at it and say “what is this”."
    said = [first]
    for name in _STOPS[w.app]:
        t, about = next((t for t in w.things if t.name == name and t.kind == "panel"), None), next(x for x in words_of(w.app) if x.name == name and x.kind == "panel")
        where = side(t.at, w.window) if t is not None and t.at and (t.ticked is not False or w.app == "godot") else ""
        called = _called(t) if t is not None else name
        said.append(f"{where[:1].upper()}{where[1:]}: {called}. It {about.text}." if where and name != "2D" else f"{called}: it {about.text}." if name != "2D" else "In the middle is what you build.")
    said.append(last)
    if getattr(session, "aim", None) is None or getattr(session, "emit", None) is None:
        return " ".join(said)
    from . import windows_tasks as tasks

    for i, line in enumerate(said[:-1]):
        tasks.check(session)
        if i:
            t = next((t for t in w.things if t.name == _STOPS[w.app][i - 1] and t.kind == "panel"), None)
            await point(session, t.at if t is not None else None, t.shown if t is not None else "")
        await session.emit("say", text=line)
        for _ in range(int(len(line.split()) / 2.6 / 0.2) + 2):
            await asyncio.sleep(0.2)
            tasks.check(session)
    return said[-1]


_HELPER = """You help someone who uses {title} and is new to it. Answer in one to three short sentences, at most 55 words, in plain words that can be read out loud: which menus, buttons or nodes to use, in which order. Use only names from the list below, exactly as they stand there; if none fits, say that you are not sure. No lists, no code.

What {title} has (where > name: what it does):
{things}"""


async def _how(w: Window, session, text: str, written: bool = False) -> str | None:
    """`written`: only what is written down, without the model."""
    from . import freecad, lesson

    french = bool(_FRENCH.match(text.strip()))
    said = _plain(text)
    way = next(((told, say) for pattern, told, say in ways_of(w.app) if pattern.search(said)), None)
    if way is not None:
        told, say = in_its_words(way[0], w.things), way[1]
        if french and session is not None:
            return await freecad._in_french(session, told) + (f" Ou dis “{say}”, et je le fais." if say else "")
        return told + (f" Or say “{say}” and I do it." if say else "")
    if w.app != "godot" or session is None or written:
        return None
    rows = [{"path": t.path if len(t.path) > 1 else [t.panel or "Window", t.name], "tip": t.tip, "keys": t.keys, "on": t.on} for t in w.things if t.name]
    fits = freecad._fitting(text, rows, 24)
    told = await lesson._model(session, _HELPER.format(title=w.title, things="\n".join(f"{' > '.join(r['path'])}{': ' + brief(r['tip'], 16) if r['tip'] else ''}" for r in fits)), text, 160)
    told = " ".join(re.sub(r"[*_`#]+", "", told or "").split())
    sure = freecad.true_names(told, rows) if told else ""
    if not told or len(sure) < 0.6 * len(told) or re.search(r"\bnot sure\b", told, _I):
        return "I don't know a sure way to do that in Godot. Say “search the web for” and your question, and I look."
    nodes = set(re.findall(r"\b(?:[A-Z][a-z]+){2,}(?:[23]D)?\b", sure))
    if nodes and not nodes <= set(await w._ask("classes")):
        return "I don't know a sure way to do that in Godot. Say “search the web for” and your question, and I look."
    return sure


# Names that mean something of Windows, whatever program is in front.
_OF_WINDOWS = re.compile(
    r"(?:the |my |a |an |this |new |windows |take (?:a )?|turn |switch )*(?:file explorer|explorer|task ?(?:manager|bar)|start(?: menu)?|desktop|downloads?|documents?|music|pictures|videos|calculator|recycle bin|trash|control panel|microphone|mic|sound|volume|speakers?|free ?cad|godot|wi-?fi|bluetooth|internet|screens?|monitor|computer|pc|laptop|dark (?:mode|theme)|light (?:mode|theme)|night light"
    r"|screen ?shots?|workspace(?: \w+)?|tabs?|browser|settings|notifications?|enter|escape|file|files|folder|window|it|this|that|everything|(?:the )?(?:first|second|third|last|next|other) (?:one|file|window|tab)|timer.*)(?: (?:on|off|up|down))?",
    _I,
)
_ready: list = []  # the window that was looked at to see whether it knows this, and when


def _names_it(w: Window, said: str) -> bool:
    """It was called by its name, not only by a word of it."""
    if _written(w, said) or find(said, w.things, loose=False) is not None or _inside(w, said):
        return True
    t = find(said, w.things)
    return t is not None and _of_it(said, t)


async def _knows(w: Window, about: tuple[str, ...], text: str) -> bool:
    kind, *more = about
    if kind in ("tour", "here", "kinds", "at"):
        return True
    if kind == "how":
        said = _plain(text)
        return any(p.search(said) for p, *_ in ways_of(w.app)) or re.search(rf"\b(?:{w.app}|here|in this (?:program|app)|nodes?|scenes?|scripts?|sprites?|tile ?maps?|signals?|inspector|resources?|shaders?|raycasts?)\b", said, _I) is not None
    if kind in ("press", "name", "close", "where", "change", "menu") and not (kind == "where" and re.fullmatch(r"my files?", more[0], _I)) and _OF_WINDOWS.fullmatch(more[0].strip()) and not (w.app == "freecad" and kind == "press" and re.fullmatch(r"(?:the )?(?:settings|preferences)", more[0], _I)):
        return False
    await w.read()
    _ready[:] = [w, asyncio.get_running_loop().time()]
    match kind:
        case "press":
            return _names_it(w, more[0]) or w.app == "godot" and re.fullmatch(r"grid(?: lines)?", more[0], _I) is not None
        case "name":
            t = find(more[0], [t for t in w.things if t.kind == "menu" and not t.elsewhere])
            return bool(_written(w, more[0])) or t is not None and _of_it(more[0], t) or any(t.kind == "button" and t.at and len(_key(t.name).split()) > 1 and _of_it(more[0], t) for t in w.things)
        case "close":
            return word(w.app, more[0], "panel") is not None or re.fullmatch(r"(?:the )?(?:\w+ )?(?:settings|dialog|popup|box)|all \w+", more[0], _I) is not None and (w.app == "godot")
        case "change":
            return bool(_written(w, f"{more[0]} settings")) or await _setting(w, None, more[0], False) is not None
        case "under":
            return await _under(w, None) is not None
    return await answer(w, None, about, text) is not None


async def settled(session, intent):
    """The request, when the window in front really has what it is about. Else
    what else it can mean to that program, or None: then it goes on as if the
    program were not there, "open Spotify" as fast as ever."""
    from . import freecad, godot

    about = tuple(json.loads(intent.keys[1]))
    known, w = False, await in_front(session)
    if w is not None:
        try:
            known = await _knows(w, about, intent.text)
        except InstantError as exc:  # an older helper: told, and renewed, when it is run
            known = "unknown request" in str(exc) and about[0] in ("tour", "at", "kinds")
        except (KeyError, TypeError, ValueError, IndexError):
            known = False
    elif intent.kind == "freecad":  # without his helper only by what is written down
        known = about[0] in ("tour", "at", "kinds", "can", "bench") or len(about) > 1 and word("freecad", about[1]) is not None
    return intent if known else {"godot": godot, "freecad": freecad}[intent.kind].read(session, intent.text, window=False)


async def answer(w: Window, session, how: tuple[str, ...], text: str) -> str | None:
    """What is said or done; None when this window knows nothing of it."""
    kind, *more = how
    if w.things is None:
        if _ready and type(_ready[0]) is type(w) and asyncio.get_running_loop().time() - _ready[1] < 2:
            w.__dict__.update(_ready[0].__dict__)  # looked at a moment ago (settled, below)
        else:
            await w.read()
    match kind:
        case "how":
            return await _how(w, session, more[0] if re.match(r"where|find", _plain(text), _I) else text, w.app == "freecad")
        case "name":
            return await _open(w, session, more[0], "", text, True)
        case "tour":
            return await _tour(w, session)
        case "here":
            return await _here(w)
        case "under":
            return await _under(w, session) or "I can't tell what you point at. Put the mouse on it, leave it there, and ask again."
        case "kinds":
            return await _kinds(w, more[0])
        case "menu":
            return await _menu(w, more[0]) or _inside(w, more[0])
        case "can":
            named = word(w.app, f"{more[0]} workbench", "workbench") or word(w.app, more[0], "workbench", "panel")
            if named is None:
                return None
            tools = list(dict.fromkeys(line.split(" > ")[-1] for wb, line in _elsewhere() if wb == named.name))
            return f"{_as(named, named.name)} {named.text}." + (f" Some of its tools: {', '.join(tools[:: max(1, len(tools) // 8)][:8])}." if tools else "")
        case "keys":
            return await _key_of(w, more[0]) or await _how(w, session, more[0], True)
        case "difference":
            a, b = await _does(w, None, more[0]), await _does(w, None, more[1])
            return f"{a} {b}" if a and b else None
        case "at":
            return await _at(w, session, more[0])
        case "key":
            return await _keyed(w, session, more[0])
        case "which":
            return (await _where(w, session, more[0]) if _written(w, more[0]) else None) or await _how(w, session, more[0], True) or await _where(w, session, more[0])
        case "bench":
            bench = next((b for pattern, b in _FOR if pattern.search(more[0])), None) if w.app == "freecad" else None
            return f"{bench}. It {named.text}. Say “go to {bench}” and I open it." if bench and (named := by_name("freecad", bench)) else None
        case "close":
            return await _close(w, session, more[0], text)
        case "setting" if w.app == "freecad":
            return await _where(w, session, more[0]) or await _how(w, session, f"change the {more[0]}", True)
        case "setting":
            if (own := _written(w, f"{more[0]} settings")) or (own := [] if re.search(r"\bfull ?screen\b", more[0], _I) else _written(w, more[0])):
                return f"{_called(own[0])} is {_place(own[0], w.window)}."  # "the project settings" are a window
            if (named := word(w.app, more[0], "word")) and " is in " in named.text:
                return await _where(w, session, more[0])
            return await _setting(w, session, more[0], False) or await _where(w, session, more[0]) or await _how(w, session, f"change the {more[0]}", True)
        case "change" if _written(w, f"{more[0]} settings"):
            return await _open(w, session, f"{more[0]} settings", "", text)
        case "change":
            return await _setting(w, session, more[0], True)
        case "where":
            return await _where(w, session, more[0]) or await _how(w, session, f"see the {more[0]}", True)
        case "does":
            return await _does(w, session, more[0])
        case "press":
            return await _open(w, session, more[0], more[1], text)
    return None


async def _here(w: Window) -> str:
    if w.app == "godot":
        look = await w._ask("look")
        page = next((t for t in w.things if t.kind == "panel" and t.name in ("2D", "3D", "Script", "Game", "Asset Store") and t.ticked), None)
        about = word("godot", f"{page.name} view", "panel") if page else None
        n = len(look["nodes"])
        scene = f"The scene “{look['nodes'][0]['name']}” has {n} node{'s' if n != 1 else ''}." if n and look["nodes"][0].get("name") else f"The scene has {n} nodes." if n else "No scene is open yet."
        return f"This is Godot. {'The part ' + about.name + ' ' + about.text if about else 'Here games are made'}. {scene} Say “show me around” for a tour."
    look = await w._ask("look")
    about = word("freecad", f"{w.now} workbench", "workbench")
    names = [o["name"] for o in look["objects"]][:4]
    drawing = f"The drawing “{look['document']}” has {look['count']} part{'s' if look['count'] != 1 else ''}{': ' + ', '.join(names) if names else ''}." if look["document"] else "No drawing is open yet."
    return f"This is FreeCAD. {'The ' + w.now + ' workbench ' + about.text if about else 'Here parts are made'}. {drawing} Say “show me around” for a tour."
