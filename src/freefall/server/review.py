"""“What did you get wrong today?”: his own mistakes, out of what was said and
done (recollect.py), without the model. The user had to remember them and tell
them one by one after each test.

A request went wrong when he could not do it, when it had to be said again,
when the user complained right after it, or when it took long."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import datetime

from ..instant import Intent
from . import recollect, smalltalk

_I = re.IGNORECASE
SLOW_S, SOON_S, MOST = 7, 75, 7

_ASKS = re.compile(
    r"^(?:(?:okay|ok|so|and|hey|apollo|please|now|well|tell me|can you tell me|do you know|show me|list|alors|bon|dis-moi|et)[\s,]+)*(?:"
    r"what (?:did|have) you (?:get|got|do|done|gotten|make|made) wrong|what (?:went|goes|was|has gone) wrong(?: with you)?|(?:what|which|where) (?:(?:are|were) )?(?:your|the) (?:last |latest )?(?:mistakes?|errors?|bugs?|failures?)|(?:what|which|any|all|how many) (?:mistakes?|errors?|bugs?)(?: (?:did|have|do) you (?:make|made|do|done|have))?"
    r"|(?:your|the) (?:mistakes?|errors?|bugs?)|(?:did|have) you (?:make|made|do|done) (?:any |many |some |a )?(?:mistakes?|errors?|bugs?|(?:any|some)thing wrong)|what (?:did(?:n't| not) work|failed|could(?:n't| not) you do|did you fail)"
    r"|(?:qu'est-ce que|quest-ce que) tu (?:as|a) (?:rat[ée]e?s?|mal fait|loup[ée]e?s?|fait de (?:mal|travers))|(?:quelles? (?:sont|ont [ée]t[ée]) )?(?:tes|les) (?:erreurs?|fautes?|bugs?|rat[ée]s)|(?:qu'est-ce qui|quest-ce qui) (?:n'a pas (?:march[ée]|fonctionn[ée])|a (?:rat[ée]|plant[ée]))|tu as fait (?:des|quelles?) (?:erreurs?|fautes?))"
    r"(?: (?:today|yesterday|this (?:morning|week|time|session)|last (?:time|night|week)|so far|lately|recently|in (?:this|the last) (?:session|test)|with me|since .{3,20}|aujourd'hui|hier|ce matin|cette semaine|tout [àa] l'heure|la derni[èe]re fois))*[\s.!?]*$",
    _I,
)
_FAILED = re.compile(
    r"I (?:could(?:n't| not)|can(?:'t|not)|did not|didn't|tried|don't (?:see|find|have))\b|but nothing (?:on the screen )?changed|and I'm not sure what you want|^No open \w+ is called|it did not work|That took too long|not finished"
    r"|Je n'(?:ai pas|arrive)|Je ne (?:vois|trouve|sais) (?:pas|aucun)|mais rien n'a chang|je ne suis pas s[ûu]r de ce que",
    _I,
)
_UNHEARD = re.compile(r"I'm not sure what you want|pas s[ûu]r de ce que tu veux", _I)
_COMPLAINS = re.compile(
    r"^\W*(?:no|nah|nope|non|mais non|hey)\b[\s,.!]*(?:no\b|not\b|don't|do not|that's (?:not|wrong)|this is (?:not|wrong)|wrong|i (?:said|meant|asked)|you\b|pas\b|c'est pas|ne\b|ce n'est|j'ai dit|je voulais)"
    r"|^\W*(?:this is wrong|that's wrong|that's not (?:it|what)|wrong (?:one|app|window|button)|not (?:that|this)(?: one)?\b|i (?:said|meant)\b|why did you\b|you (?:did not|didn't|closed|opened|clicked)\b|c'est (?:pas [çc]a|faux)|j'ai dit|je voulais dire|pourquoi tu)",
    _I,
)
_WHEN = re.compile(r"\b(?:today|yesterday|this|last|so far|lately|recently|session|test|aujourd'hui|hier|matin|semaine|fois)\b", _I)
_SMALL = set("the a an my your this that it to in on of and or for with now please can you okay ok so want i need just open click go put close le la les un une mon ma sur dans et je tu veux ouvre ferme va mets".split())


@dataclass
class Mistake:
    at: float
    said: str
    did: str = ""  # what he answered or did
    why: str = ""  # failed, unheard, again, complaint, slow
    complaint: str = ""
    times: int = 1
    slow: float = 0.0
    words: set = field(default_factory=set)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W_]{2,}", text.casefold()) if w not in _SMALL}


def _same(a: set[str], b: set[str]) -> bool:
    """Asked again: the same thing by name, also with letters heard otherwise."""
    from .sight import same_word

    if not a or not b:
        return False
    small, big = sorted((a, b), key=len)
    return sum(any(same_word(w, v) >= 0.75 for v in big) for w in small) >= max(1, 0.6 * len(small))


def asks(text: str) -> bool:
    text = " ".join(text.replace("’", "'").split())
    if re.fullmatch(r"\W*(?:what (?:went|goes|was) wrong|what (?:did(?:n't| not) work|failed)|(?:qu'est-ce qui|quest-ce qui) .*)\W*", text, _I) and not _WHEN.search(text):
        return False  # right after a request: about that one (answers.py)
    return _ASKS.match(text) is not None


def find(rows: list[tuple[float, str, str]]) -> list[Mistake]:
    """The requests that went wrong, in the order they were said."""
    turns: list[tuple[float, str, list[tuple[float, str]]]] = []
    for at, who, text in rows:
        if who == recollect.USER:
            turns.append((at, text, []))
        elif turns:
            turns[-1][2].append((at, text))
    out: list[Mistake] = []
    for i, (at, said, replies) in enumerate(turns):
        if smalltalk.kind(said) or asks(said):
            continue
        m = Mistake(at, said, words=_words(said))
        text = " ".join(recollect.plainly(t) for _, t in replies)
        text = text.removeprefix("Done: ") if text.startswith("Done: ") else text
        if _FAILED.search(text):
            m.why, m.did = "unheard" if _UNHEARD.search(text) else "failed", text
        after = turns[i + 1] if i + 1 < len(turns) else None
        if after is not None and after[0] - (replies[-1][0] if replies else at) < SOON_S:
            if smalltalk.kind(after[1]) == "angry" or _COMPLAINS.match(after[1].replace("’", "'")):
                m.why, m.did, m.complaint = "complaint", text, after[1]
            elif not m.why and _same(m.words, _words(after[1])) and not re.search(r"\b(?:again|encore)\b", after[1], _I) and after[1].rstrip(" .!?").split()[:1] == said.split()[:1]:
                m.why, m.did = "again", text
        if replies and (took := replies[0][0] - at) >= SLOW_S:
            m.slow = took
            m.why = m.why or "slow"
        if not m.why:
            continue
        last = out[-1] if out else None
        if last is not None and last.why != "slow" and m.why != "slow" and at - last.at < 4 * SOON_S and _same(last.words, m.words):
            last.times += 1
            last.did, last.complaint, last.slow = m.did or last.did, m.complaint or last.complaint, max(m.slow, last.slow)
            last.why = "complaint" if "complaint" in (last.why, m.why) else "failed" if "failed" in (last.why, m.why) else last.why
            continue
        out.append(m)
    return out


def _short(text: str, most: int = 90) -> str:
    text = " ".join(text.split()).replace(": something lies over it: close that first", ": something lay over it")
    first = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý“])", text)[0]
    text = first if len(first) > 12 else text
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def told(mistakes: list[Mistake], when: str = "today", french: bool = False) -> str:
    serious = [m for m in mistakes if m.why in ("complaint", "failed", "again")]
    unheard, slow = [m for m in mistakes if m.why == "unheard"], [m for m in mistakes if m.slow]
    if not mistakes:
        return f"Rien que j'aie remarqué {when}. Si tu en as vu une, dis-la-moi." if french else f"Nothing that I noticed {when}. If you saw something, tell me."
    # The worst are those the user was annoyed about, then those said most often.
    shown = sorted(sorted(serious, key=lambda m: (m.why != "complaint", -m.times, -m.at))[:MOST], key=lambda m: m.at)
    n = len(serious)
    head = (f"{n} chose{'s ont' if n > 1 else ' a'} mal tourné {when}." if french else f"{n} thing{'s' if n != 1 else ''} went wrong {when}.") if n else ""
    lines = [head] if head else []
    for i, m in enumerate(shown, 1):
        clock = datetime.fromtimestamp(m.at).strftime("%H:%M")
        parts = [_short(m.did).rstrip(".") if m.did else ("je n'ai rien répondu" if french else "I gave no answer")]
        if m.times > 1:
            parts.append(f"tu l'as demandé {m.times} fois" if french else f"you asked {m.times} times")
        if m.complaint:
            parts.append(f"tu as dit “{_short(m.complaint, 50)}”" if french else f"you said “{_short(m.complaint, 50)}”")
        lines.append(f"{i}. “{_short(m.said, 60).rstrip('.')}” ({clock}): {'; '.join(parts)}.")
    if n > len(shown):
        lines.append(f"Et {n - len(shown)} de plus." if french else f"And {n - len(shown)} more.")
    if unheard:
        lines.append((f"{len(unheard)} fois je n'ai pas compris, par exemple “{_short(unheard[0].said, 50).rstrip('.')}”." if french else f"{len(unheard)} time{'s' if len(unheard) > 1 else ''} I did not understand you, like “{_short(unheard[0].said, 50).rstrip('.')}”."))
    if slow:
        worst = max(slow, key=lambda m: m.slow)
        lines.append((f"{len(slow)} fois j'ai mis plus de {SLOW_S} secondes ; le plus long : {round(worst.slow)} s pour “{_short(worst.said, 50).rstrip('.')}”." if french else f"{len(slow)} time{'s' if len(slow) > 1 else ''} I took more than {SLOW_S} seconds; the longest was {round(worst.slow)} s for “{_short(worst.said, 50).rstrip('.')}”."))
    return "\n".join(lines)


def read(session, text: str) -> Intent | None:
    return Intent("review", text=text) if asks(text) else None


async def run(session, b, intent: Intent) -> str:
    french = bool(getattr(session, "french", False))
    span = recollect._span(intent.text) or recollect._span("today")
    said = intent.text.casefold()
    when = next((w for k, w in (("yesterday", "yesterday"), ("last night", "yesterday"), ("hier", "hier"), ("last week", "in the last two weeks"), ("this week", "this week"), ("semaine", "cette semaine")) if k in said), "aujourd'hui" if french else "today")
    if re.search(r"\b(?:last time|session|test|derni[èe]re fois|tout [àa] l'heure|just now)\b", said):
        rows, when = _last_stretch(recollect._read(session)), "la dernière fois" if french else "last time"
    else:
        rows = [r for r in recollect._read(session) if span[0] <= r[0] <= min(span[1], time.time())]
    return told(find(rows), when, french)


def _last_stretch(rows: list) -> list:
    """The last use of him that is over or going on: no pause of half an hour in it."""
    start = len(rows)
    while start > 0 and (start == len(rows) or rows[start][0] - rows[start - 1][0] < 1800):
        start -= 1
    return rows[start:]
