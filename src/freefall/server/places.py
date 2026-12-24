"""Where on the screen a thing is, in the user's words: "on the complete left
of the screen, there is the Brave icon, click on it".

The place was not used at all: the reader of the screen took a thing at the
other end that sounded alike, or talked about something else (user's log,
2026-12-23)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from types import SimpleNamespace

_I = re.I
_LEAD = r"(?:(?:okay|ok|so|please|alright|all right|now|just|then|and|but|no|yes|hey|well|can you|could you|would you|i want you to|i need you to|on (?:the |my )?screen|bon|alors|donc|maintenant|tu peux|peux[- ]tu|sur l'[ée]cran)[\s,.]+)*"
_WORD = {
    "left": "left", "gauche": "left", "right": "right", "droite": "right", "top": "top", "up": "top", "upper": "top", "haut": "top",
    "bottom": "bottom", "down": "bottom", "lower": "bottom", "bas": "bottom", "middle": "middle", "center": "middle", "centre": "middle", "milieu": "middle",
}  # fmt: skip
_SIDE = r"(?:left|right|top|bottom|middle|center|centre|upper|lower|gauche|droite|haut|bas|milieu)"
_VERY = r"(?:complete(?:ly)?|very|far|extreme|absolute|total(?:ly)?|all the way|tout|compl[èe]tement)"
_OF = r"(?: (?:of|de|du|in|on|dans|sur) (?:the |my |this |l'|la |le |mon )?(?:screen|page|window|app|bar|list|menu|desktop|taskbar|[ée]cran|fen[êe]tre|bureau|barre|liste))?"
PLACE = rf"(?:(?:which|that|qui) (?:is|are|est) )?(?:(?:all the way |up |down |over )?(?:on|at|in|to|towards|sur|[àa]|en|au|dans)|up|down) (?:the |my |your |l'|la |le )?(?:{_VERY} )?(?:(?:the )?{_SIDE}(?:[- ]hand)?(?: (?:side|corner|part|edge|c[ôo]t[ée]|coin))?)(?:[ -](?:(?:and|et|[àa]|en|on the|to the) )?{_SIDE})?(?: (?:side|corner|part|edge|coin))?{_OF}"
_A_PLACE = re.compile(rf"(?:^|(?<=[\s,])){PLACE}(?=\s*(?:$|[,.;!?]|(?:there|you|i|we|il|tu|on|and|so|then|please|now|click|press|et|donc|clique|for|stp)\b))", _I)
_THERE = r"(?:there(?:'s| is| are| should be)|you (?:can |could |should |will |'ll )?(?:see|read|find|have|notice)|i (?:can )?(?:see|read|have)|we (?:can )?(?:see|have)|il y a|tu (?:peux |vas )?(?:vois|voir|lis|lire|trouve[rs]?)|on (?:peut )?(?:voit|voir))"
_PRESS = r"(?:(?:left[- ])?click|double[- ]click|press|tap|hit|open|select|choose|go|clique[rz]?|appuie[rz]?|ouvre[rz]?|s[ée]lectionne[rz]?|va)"
_IT = r"(?:it|that|this|that one|this one|them|there|dessus|[çc]a|le|la|l[àa])"
_SHOWN = re.compile(rf"^{_LEAD}(?P<a>[^,.;]{{0,60}}?)[\s,]*{_THERE}[\s,:]+(?P<name>.+?)[\s,.;]+(?:(?:so|and|then|now|please|et|donc|alors|can you|could you|just|i want you to|you can)[\s,]+)*{_PRESS}(?:[- ](?:on|in|into|sur|dans))?[- ]?{_IT}?(?: (?:please|now|for me|stp|again))*[\s.!?]*$", _I)
_NAMED = re.compile(rf"^{_LEAD}{_PRESS}(?: (?:on|in|into|to|sur|dans|[àa]))? (?P<name>.+?)(?: (?:please|now|for me|stp|again))*[\s.!?]*$", _I)
_NOUN = r"(?:icon|logo|symbol|ic[ôo]ne|button|link|tab|word|text|title|picture|image|entry|item|option|field|box|menu|bouton|lien|onglet|mot|texte|titre|case)"
_ICON = re.compile(r"\b(?:icon|logo|symbol|ic[ôo]ne)s?\b", _I)
_ONLY_NOUN = re.compile(rf"^(?:{_NOUN}|thing|one|truc|chose)s?$", _I)


@dataclass(frozen=True)
class Pointed:
    name: str
    sides: frozenset
    icon: bool = False
    far: bool = False


def sides(said: str) -> frozenset:
    return frozenset(_WORD[w.casefold()] for m in _A_PLACE.finditer(said) for w in re.findall(rf"\b{_SIDE}\b", m[0], _I))


def pointed(said: str) -> Pointed | None:
    """What to press when the request says where it is, or that it is an icon,
    or names it first ("there is ..., click on it"). None for the others."""
    said = " ".join(said.replace("’", "'").split())
    if len(said.split()) > 32:
        return None
    m = _SHOWN.match(said)
    first = m is not None
    m = m or _NAMED.match(said)
    if m is None:
        return None
    where = sides(said)
    name = _A_PLACE.sub(" ", " " + m["name"] + " ").strip(" ,.;")
    if not where and not first and not _ICON.search(name):
        return None
    icon = bool(_ICON.search(name))
    name = re.sub(r"^(?:the|a|an|this|that|my|your|le|la|les|l'|un|une|ce|cette|mon|ma)(?<!') |^l'", "", name, flags=_I).strip(" ,.")
    if called := re.search(rf"\b{_NOUN}s? (?:that (?:says?|is called)|which (?:says?|is called)|called|named|labell?ed|saying|with|of|for|de|du|d'|qui (?:dit|s'appelle)|appel[ée]e?|nomm[ée]e?)\s*(?P<n>.+)$", name, _I):
        name = called["n"]
    else:
        name = re.sub(rf"^(?:{_NOUN}) (?=\S)|(?<=\S) {_NOUN}s?$", "", name, flags=_I)
    name = re.sub(r"^(?:the|a|an|le|la|les|un|une) ", "", name, flags=_I).strip(" \"'“”,.")
    if not name or len(name.split()) > 9 or re.search(r"\b(?:and|then|et|puis) \w+", name, _I) and not first:
        return None
    if _ONLY_NOUN.match(name) and not where or re.fullmatch(_SIDE, name, _I):
        return None
    return Pointed(name, where, icon, bool(re.search(rf"\b{_VERY}\b", said, _I)))


def holds(where: frozenset, e: dict, width: int, height: int, far: bool = False) -> bool:
    """Whether the middle of `e` is on that side of the screen."""
    x, y = (e["x"] + e["w"] / 2) / max(width, 1), (e["y"] + e["h"] / 2) / max(height, 1)
    edge = 0.3 if far else 0.45
    ok = {"left": x <= edge, "right": x >= 1 - edge, "top": y <= edge, "bottom": y >= 1 - edge, "middle": 0.2 <= x <= 0.8 and 0.15 <= y <= 0.85}
    return all(ok[s] for s in where)


def part(table, where: frozenset, far: bool = False):
    """The table with only what is on that side."""
    inside = {n: e for n, e in table.elements.items() if holds(where, e, table.width, table.height, far)}
    return SimpleNamespace(elements=inside, shown=[n for n in table.shown if n in inside], width=table.width, height=table.height)


def told(where: frozenset) -> str:
    order = [s for s in ("top", "bottom", "middle", "left", "right") if s in where]
    return " ".join(order)
