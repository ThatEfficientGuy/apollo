"""French to who speaks French. He understood it and answered in English
("Je sais pas", "expliquez à moi ce que c'est": the user's test of 0.4.4,
2026-12-23). The sentences written in the code go through french.md in one
place, right before they are said; the model is told which language to use.

A sentence that is not in the table, whole or piece by piece, stays English:
half of each would be worse."""

import functools
import re
from pathlib import Path

_I = re.IGNORECASE
_FR = re.compile(
    r"\b(?:le|la|les|une?|des|du|de|est|et|je|j'\w+|tu|te|t'\w+|moi|toi|mon|ma|mes|ton|ta|tes|dans|sur|pour|avec|ce|cet|cette|ces|[çc]a|c'est|c'\w+|qu'\w+|d'\w+|l'\w+|s'\w+|n'\w+|qui|que|quoi|pas|plus|ouvre|ferme|mets|[ée]cris|cherche|peux|fais|va|aller?|oui|non|merci"
    r"|lance|clique|montre|lis|dis|joue|baisse|monte|coupe|remets|arr[êe]te|appuie|descends|remonte|reviens|retourne|agrandis|r[ée]duis|enl[èe]ve|supprime|efface|rouvre|explique[rz]?|r[ée]sume|combien|quel(?:le)?s?|pourquoi|comment|o[ùu]|onglets?|fen[êe]tre|bureau|musique|chanson|vid[ée]o|jeux?|page|bas|haut|gauche|droite|encore|maintenant|aussi|bonjour|salut)\b|[éèêàçùœ]",
    _I,
)
_EN = re.compile(
    r"\b(?:the|a|an|is|are|was|it|its|this|that|these|those|i|i'm|you|your|my|me|to|of|in|on|at|and|for|with|what|what's|which|how|why|where|who|do|does|did|don't|can|could|would|please|open|close|click|go|put|show|play|pause|stop|start|read|write|search|find|scroll|move|make|turn|switch|bring|back|down|up|left|right|top|bottom|next|yes|no|not|okay|now|again|there|here|tab|window|song|volume|one|by)\b",
    _I,
)
_VERB = re.compile(
    r"^\W*(?:(?:ok(?:ay)?|so|now|please|and|then|well|hey|apollo|alors|donc|et|puis|bon|non|no|yes|oui|yeah|ouais|maintenant|stp|can you|could you|tu peux|peux[- ]tu)[\s,.!]+)*(?:"
    r"(?P<fr>ouvre|ferme|lance|mets|joue|cherche|clique|montre|lis|va|coupe|baisse|monte|remets|rouvre|appuie|descends|remonte|reviens|retourne|[ée]cris|supprime|efface|explique|r[ée]sume|agrandis|r[ée]duis|d[ée]place|arr[êe]te|quelle? |qu'|est-ce|combien|pourquoi|c'est|je |tu |il |on |j')"
    r"|(?P<en>open|close|click|search|find|play|go|put|show|type|write|read|move|make|turn|bring|scroll|start|launch|look|what|which|how|why|who|is |are |do |i |i'm|you |tell|give|set|mute|delete|remove|add)\b)",
    _I,
)
_BOTH = {"on", "a", "me", "page", "video", "de", "la", "pause", "stop", "non", "volume", "do", "an", "plus", "son"}
_ASKED = re.compile(r"\b(?:in|into|en) (?P<to>english|french|anglais|fran[çc]ais)\b", _I)


def speaks(said: str, before: bool = False) -> bool:
    """Whether an answer to this is to be French. "Steam." says nothing about
    it: then it is as `before`."""
    said = said.replace("’", "'")
    if (m := _ASKED.search(said)) and re.search(r"\b(?:answer|reply|talk|speak|say|tell|explain|r[ée]ponds?|parle|dis|explique)\b", said, _I):
        return m["to"].casefold()[0] == "f"
    # The verb it begins with says it: "joue Shape of You", "search for crème
    # brûlée". So does the one after a word before it: "Non, open Blender".
    if m := _VERB.match(said):
        return bool(m["fr"])
    fr = [w for w in _FR.findall(said) if w.casefold() not in _BOTH]
    en = [w for w in _EN.findall(said) if w.casefold() not in _BOTH]
    return before if len(fr) == len(en) else len(fr) > len(en)


@functools.cache
def table() -> list[tuple[re.Pattern, str]]:
    rows = []
    for line in Path(__file__).with_name("french.md").read_text("utf-8").splitlines():
        english, sep, french = line.partition(" = ")
        if not sep or "{} is what is filled in" in line or line.startswith("One line each"):
            continue
        n = iter(range(1, 9))
        if "{}" in french:
            french = re.sub(r"\{\}", lambda _: f"{{{next(n)}}}", french)
        # What is filled in is a name or a number, never a second sentence.
        rows.append((english.count("{}"), len(english), re.compile(r"((?:(?!(?<!\d)[.!?] [A-Z“]).)*?)".join(re.escape(p) for p in english.split("{}")), re.S), french))
    # Whose own words are the most first: "Closed the tab." and "Closed {} tab{}." before "Closed {}."
    rows.sort(key=lambda r: 2 * r[0] - r[1])
    return [(pattern, french) for _, _, pattern, french in rows]


@functools.cache
def reasons() -> dict[str, str]:
    return {pattern.pattern.replace("\\", ""): french for pattern, french in table() if pattern.pattern[:1].islower()}


def _one(text: str) -> str | None:
    for pattern, french in table():
        if (m := pattern.fullmatch(text)) is not None:
            # A reason inside a sentence ("it was stopped") has its own line.
            return re.sub(r"\{(\d)\}", lambda n: reasons().get(m[int(n[1])], m[int(n[1])]), french)
    return None


def told(text: str) -> str:
    """The French of what the code says; the same text when it has none."""
    if not text or (whole := _one(text.strip())) is not None:
        return whole if text else text
    pieces = re.split(r"(?<=[.!?…])\s+(?=[A-Z“])", text.strip())
    if len(pieces) < 2:
        return text
    french = [_one(p) for p in pieces]
    return " ".join(french) if all(french) else text
