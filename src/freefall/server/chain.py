"""Several requests in one breath, each of them one that runs directly.

"Go on alt 5, then open Brave and go on YouTube" took 24 seconds of looking at
the screen and then failed, while each of its parts takes no thinking at all
(user report). The parts run in order; the first that does not work ends it.
When only the last part needs a look at the screen, only that part is planned."""

from __future__ import annotations

import re
from collections.abc import Callable

_AND = re.compile(r"\s*[,;]?\s*\b(?:and then|and after that|after that|then|and also|and|et puis|et ensuite|et apr[èe]s|puis|ensuite|et)\b\s*,?\s*|\s*[,;.]\s+(?=\w)", re.I)
_CONDITION = re.compile(r"\b(?:or|unless|if|until|while|when|whenever|except|not|never|without|instead|ou|si|sauf|sans|quand|jusqu'[àa]|every time)\b|n't\b", re.I)
_LEAD = re.compile(r"^(?:(?:so|okay|ok|please|first(?: of all)?|now|also|just|can you|could you|i want you to|d'abord|maintenant|aussi)[\s,]+)+", re.I)
_VERB = re.compile(
    r"(?:open|close|launch|start|go|switch|move|put|take|press|hit|play|pause|resume|stop|skip|search|look|google|find|scroll|type|write|minimi[sz]e|maximi[sz]e|hide|show|restore|mute|unmute|turn|set|volume|copy|paste|save|undo|redo|select|refresh|reload|zoom|click|make|create|add|delete|send|translate|read|tell|focus|bring"
    r"|ouvre|ferme|lance|va|vas|passe|mets|joue|cherche|[ée]cris|tape|appuie|monte|baisse|coupe|r[ée]duis|agrandis|clique|copie|colle|enregistre)\b",
    re.I,
)
# What is written goes into what was just opened: one job for the planner.
_INTO_IT = re.compile(r"(?:type|write|paste|[ée]cris|tape|colle)\b", re.I)
_SAME = re.compile(r"(?:open|close|launch|quit|minimi[sz]e|maximi[sz]e|ouvre|ferme|lance)\b", re.I)
_IT_AGAIN = re.compile(r"(open|close|launch|start|minimi[sz]e|maximi[sz]e|restore|show|focus|ouvre|ferme|lance|r[ée]duis|agrandis)(?:[- ](?:it|that|this|them|le|la))?(?: (?:up|again|back|once more|[àa] nouveau|de nouveau))*$", re.I)
_NAMES = re.compile(r"(?:open|close|launch|start|minimi[sz]e|maximi[sz]e|restore|show|focus|ouvre|ferme|lance|r[ée]duis|agrandis) (?:the |my |le |la )?(.{2,40})$", re.I)
_OPEN_ON = re.compile(r"(?:open|launch|start|put) (?P<name>[\w .+-]{2,40}?) (?:on|in|at) (?:the )?(?:workspace|workstation|desktop|alt) ?(?P<n>[1-9]|one|two|three|four|five|six|seven|eight|nine)", re.I)
# "In a new tab, open YouTube" is one request, its place said first.
_PLACE_FIRST = re.compile(r"(?<![\w])(?P<place>in (?:a|another) (?:new )?(?:tab|window)|dans un (?:nouvel|autre) onglet|dans une (?:nouvelle|autre) fen[êe]tre)\s*[,;:]?\s+(?P<do>(?:open|go (?:to|on)|search(?: for)?|look up|play|ouvre|va sur|cherche) [^,;.]+)", re.I)
_TRAIL = re.compile(r"[\s,]+(?:alright|all right|okay|ok|please|right|now|for me|d'accord|stp|s'il te pla[iî]t)$", re.I)
MOST = 6


def pieces(text: str) -> list[str]:
    return [p for p in (_LEAD.sub("", part).strip(" ,.;") for part in _AND.split(text)) if p]


def split(text: str, direct: Callable[[str, bool], bool]) -> tuple[list[str], str]:
    """(the parts to run one after the other, what is left for the planner).
    `direct(part, last)` says whether a part runs by itself. ([], "") when the
    request is not of that kind, and nothing is taken out of it."""
    said = " ".join(text.replace("’", "'").split()).strip(" .!?")
    said = _PLACE_FIRST.sub(lambda m: f"{m['do']} {m['place']}", said)
    if len(said) > 300 or _CONDITION.search(said) or any(q in said for q in "\"“”«»"):
        return [], ""
    if m := _OPEN_ON.fullmatch(_LEAD.sub("", said)):
        both = [f"open {m['name']}", f"move {m['name']} to workspace {m['n']}"]
        return (both, "") if direct(both[0], False) and direct(both[1], True) else ([], "")
    marks = [0, *(m.end() for m in _AND.finditer(said))]
    ends = [*(m.start() for m in _AND.finditer(said)), len(said)]
    if not 2 <= len(marks) <= 2 * MOST:
        return [], ""
    parts, i = [], 0
    while i < len(marks) and len(parts) < MOST:
        # The longest run of words that is one request: "salt and pepper".
        for j in range(len(marks) - 1, i - 1, -1):
            part = _TRAIL.sub("", _LEAD.sub("", said[marks[i] : ends[j]]).strip(" ,.;"))
            if part and (j > i or i > 0 or len(marks) > 1) and direct(part, j == len(marks) - 1):
                parts.append(part)
                i = j + 1
                break
        else:
            # "Minimize Brave, then open it again": "it" is Brave.
            part = said[marks[i] : ends[i]].strip(" ,.;")
            if parts and (again := _IT_AGAIN.match(_LEAD.sub("", part))) and (first := _NAMES.match(parts[-1])) and direct(f"{again[1]} {first[1]}", i == len(marks) - 1):
                parts.append(f"{again[1]} {first[1]}")
                i += 1
                continue
            # "Close Steam and Brave": the second one is closed as well.
            verb = _SAME.match(parts[-1]) if parts else None
            if verb and len(part.split()) <= 3 and not _VERB.match(part) and direct(f"{verb[0]} {part}", i == len(marks) - 1):
                parts.append(f"{verb[0]} {part}")
                i += 1
                continue
            break
    if i >= len(marks):
        return (parts, "") if len(parts) > 1 else ([], "")
    rest = _LEAD.sub("", said[marks[i] :]).strip(" ,.;")
    # "it" in the rest is what the parts before it opened: still to be seen.
    if parts and _VERB.match(rest) and not _INTO_IT.match(rest):
        return parts, rest
    return [], ""
