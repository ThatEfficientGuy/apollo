"""What was said and done: this conversation, and the ones before it.

After each sentence it had forgotten the one before: "you should remember what
I just said" was not even taken for a request (user report). The app opens a
new session for each typed request, so this belongs to the brain and not to a
session. What the user wants kept for good ("remember that...") is the app's
own memory file (memory.rs), which it sends with each session, and which the
user can read and change.

The conversation is also written to a file on this PC (`conversations.jsonl`),
so that it survives a restart and can be searched later: "what did we do
yesterday?". What Apollo saw on the screen is not written, nor passwords.
The user can say "forget our conversations", or clear them in Memory.

Only for the owner of this PC, and not with "Remember me" turned off."""

from __future__ import annotations

import json
import re
import time
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

from ..redact import redact

KEEP_S = 3600.0
USER, FREEFALL = "user", "assistant"
_talk: deque[tuple[float, str, str]] = deque(maxlen=60)
SEEN = "(about the screen) "  # what was read there is never the user's word
FILE = "conversations.jsonl"
MOST_KEPT, KEEP_DAYS = 6000, 120
_loaded: set[str] = set()
_written: set[str] = set()
_SECRET = re.compile(r"\b(?:password|passcode|passphrase|pin(?: code| number)?|api key|secret|token|card number|cvv|mot de passe|code secret)\b|\d[\d -]{8,}\d", re.I)


def _kept(session) -> bool:
    if not getattr(session, "owner", False) or getattr(session, "platform", None) != "windows":
        return False
    if getattr(session, "remembers", None) is False:
        _talk.clear()
        return False
    return True


def note(session, who: str, text: str) -> None:
    text = " ".join(str(text).split())[:400]
    if not text or not _kept(session):
        return
    _bring_back(session)
    if _talk and _talk[-1][1:] == (who, text):
        return
    _talk.append((time.monotonic(), who, text))
    if not text.startswith(SEEN) and not _SECRET.search(text):
        _write(session, who, text)


# ------------------------------------------------------------------ on this PC


def _file(session) -> Path | None:
    base = getattr(getattr(session, "cfg", None), "data_dir", None)
    return Path(base).expanduser() / FILE if base else None


def _write(session, who: str, text: str) -> None:
    path = _file(session)
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps([round(time.time()), who, redact(text)], ensure_ascii=False) + "\n")
        _written.add(str(path))
    except OSError:
        pass  # remembered until Apollo closes, as before


def _read(session) -> list[tuple[float, str, str]]:
    path, rows = _file(session), []
    try:
        lines = path.read_text("utf-8").splitlines() if path else []
    except (OSError, UnicodeDecodeError):
        return []
    for line in lines:
        try:
            at, who, text = json.loads(line)
            if who in (USER, FREEFALL):
                rows.append((float(at), who, str(text)))
        except (ValueError, TypeError):
            continue
    return rows


def kept_rows(cfg) -> int:
    """How many things said are on this PC, for the Memory page."""
    from types import SimpleNamespace

    return len(_read(SimpleNamespace(cfg=cfg)))


def _bring_back(session) -> None:
    """The conversation goes on after the brain was started again."""
    path = _file(session)
    if path is not None and str(path) in _written and not path.exists():
        _talk.clear()  # forgotten on the Memory page meanwhile
        _written.discard(str(path))
    if path is None or str(path) in _loaded:
        return
    _loaded.add(str(path))
    rows, now = _read(session), time.time()
    if len(rows) > MOST_KEPT or rows and now - rows[0][0] > KEEP_DAYS * 86400:
        kept = [r for r in rows if now - r[0] <= KEEP_DAYS * 86400][-MOST_KEPT * 3 // 4 :]
        try:
            fresh = path.with_suffix(".tmp")
            fresh.write_text("".join(json.dumps([round(a), w, t], ensure_ascii=False) + "\n" for a, w, t in kept), "utf-8")
            fresh.replace(path)
        except OSError:
            pass
    if not _talk:
        _talk.extend((time.monotonic() - (now - at), who, text) for at, who, text in rows if -60 < now - at < KEEP_S)


_THEN = re.compile(
    r"\b(?:yesterday|last (?:time|night|week|month|monday|tuesday|wednesday|thursday|friday|saturday|sunday|conversation)|the other day|this (?:morning|week)|earlier|before|remember|(?:previous|past|our) conversations?"
    r"|(?:did|have) (?:i|we|you)|a (?:while|week|month) ago|days? ago|hier|la derni[èe]re fois|ce matin|avant|tu te souviens)\b",
    re.I,
)
_LITTLE = set(
    "the a an and or but i you we he she it they my your our his her its their me him them us is are was were be been do does did have has had can could will would should may might to of in on at for "
    "with from about what when where who why how that this these those there here not no yes so just like want need tell told said say know think remember yesterday before earlier last time today "
    "apollo please okay open close go get make le la les un une des de du et que qui est pas dans sur pour".split()
)


def _span(text: str) -> tuple[float, float] | None:
    """The time a question is about, in seconds since 1970."""
    day = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    said = text.casefold()
    if re.search(r"\b(?:yesterday|last night|hier)\b", said):
        return (day - timedelta(days=1)).timestamp(), (day + timedelta(hours=4)).timestamp()
    if re.search(r"\b(?:this morning|earlier today|today|ce matin)\b", said):
        return day.timestamp(), time.time()
    if re.search(r"\b(?:this|last|a) week\b", said):
        return (day - timedelta(days=14 if "last week" in said else 7)).timestamp(), time.time()
    return None


def past(session, text: str, most: int = 8, shown: int = 0) -> str:
    """What was said in earlier conversations about this, as dated notes; ""
    when nothing fits. The conversation going on is not in it. `shown`: how
    many of its last lines the model reads anyway; what came before those in
    the same hour was looked for nowhere."""
    if not _kept(session):
        return ""
    then, wanted = _THEN.search(text) is not None, {w for w in re.findall(r"[^\W\d_]{3,}", text.casefold()) if w not in _LITTLE}
    if not then and len(wanted) < 2:
        return ""
    before = time.time() - KEEP_S
    rows = _read(session)
    recent = sum(r[0] >= before for r in rows)
    rows = rows[: len(rows) - (min(recent, shown) if shown else recent)]
    if (span := _span(text)) is not None:
        rows = [r for r in rows if span[0] <= r[0] <= span[1]]
    scored = []
    for i, (at, who, said) in enumerate(rows):
        hits = len(wanted & set(re.findall(r"[^\W\d_]{3,}", said.casefold())))
        if hits >= (1 if then else 2) or (then and not wanted) or span:
            scored.append((hits, who == USER, i))
    # The best ones, then in the order they were said.
    best = sorted(i for *_, i in sorted(scored, reverse=True)[:most])
    return "\n".join(f"- {datetime.fromtimestamp(rows[i][0]):%a %d %b %H:%M}, {'the user said' if rows[i][1] == USER else 'Apollo'}: {rows[i][2][:160]}" for i in best)


def forget_talk(session, everything: bool) -> bool:
    """This conversation, or all of them, also in the file. False: it could not."""
    from . import honest

    honest.forget()
    _talk.clear()
    path = _file(session)
    if path is None or not path.exists():
        return True
    try:
        if everything:
            path.unlink()
        else:
            rows, now = _read(session), time.time()
            path.write_text("".join(json.dumps([round(a), w, t], ensure_ascii=False) + "\n" for a, w, t in rows if now - a >= KEEP_S), "utf-8")
    except OSError:
        return False
    return True


def heard(session, text: str) -> None:
    note(session, USER, text)


def replied(session, text: str, only_words: bool | None = False) -> None:
    from . import honest

    honest.said(session, text, only_words)
    note(session, FREEFALL, text)


def lately(session, most: int = 16, within: float = KEEP_S) -> list[tuple[str, str]]:
    """(who, text), the oldest first."""
    if not _kept(session):
        return []
    _bring_back(session)
    now = time.monotonic()
    return [(who, text) for at, who, text in _talk if now - at < within][-most:]


def last_request(session, within: float = 600.0) -> str:
    return next((text for who, text in reversed(lately(session, 60, within)) if who == USER), "")


_PREFS, _RECENT = "Stated preferences: ", "\nRecent requests"


def keep(session, fact: str) -> bool:
    """Something the user wants remembered, from this moment on. The app
    writes it to its own file (memory.rs) and sends it with later sessions."""
    if getattr(session, "remembers", None) is False:
        return False
    fact = " ".join(fact.replace("|", "/").split())[:300]
    memory = str(getattr(session, "memory", "") or "")
    first, _, rest = memory.partition(_RECENT)
    known = [p for p in first.removeprefix(_PREFS).strip().split(" | ") if p and p.casefold() != fact.casefold()]
    session.memory = (_PREFS + " | ".join([fact, *known]) + (_RECENT + rest if rest else ""))[:2000]
    return True


def facts(session) -> list[str]:
    """What the user wanted kept, the newest first."""
    first = str(getattr(session, "memory", "") or "").partition(_RECENT)[0].removeprefix(_PREFS).strip()
    return [p for p in first.split(" | ") if p]


def forget_fact(session, about: str) -> str | None:
    """Drop the fact that is meant; its words, or None when there is none.
    "It" is the one that was told last."""
    from . import sight

    known = facts(session)
    if not known:
        return None
    if re.fullmatch(r"\W*(?:it|that|this|the last (?:one|thing)|[çc]a|le dernier)?\W*", about, re.I):
        gone = known[0]
    else:
        wanted = [w for w in sight.words(about) if len(w) > 2]
        scored = sorted(((sum(any(sight.same_word(w, t) >= 0.9 for t in sight.words(f)) for w in wanted), -i) for i, f in enumerate(known)), reverse=True)
        if not scored or scored[0][0] == 0 or scored[0][0] * 2 < len(wanted):
            return None
        gone = known[-scored[0][1]]
    memory = str(session.memory)
    first, mark, rest = memory.partition(_RECENT)
    left = [f for f in known if f != gone]
    session.memory = (_PREFS + " | ".join(left) if left else "") + (mark + rest if mark else "")
    return gone


def forget() -> None:
    from . import honest

    honest.forget()
    _talk.clear()
    _loaded.clear()
    _written.clear()


# "Click it again", "the other one", "do what I told you": what it is about was
# said before.
_BEFORE = re.compile(
    r"\b(?:again|before|earlier|previous(?:ly)?|continue|repeat|same|instead|other one|another one|not (?:this|that)(?: one)?|the one|those|them|it|that|there|i (?:said|told|asked|meant)|you (?:did|said|opened|clicked|closed|were)"
    r"|encore|pr[ée]c[ée]dent|reprends|l'autre|avant|[çc]a|celui|celle|j'ai (?:dit|demand[ée]))\b",
    re.I,
)


def refers_back(text: str) -> bool:
    return bool(_BEFORE.search(text.replace("’", "'")))


_FAILED = re.compile(r"(?:Stopped after \d+ turns|Task stopped|command failed)\b.*")


def _outcome(texts: list[str]) -> str:
    """What came of one request, once and in plain words."""
    out: list[str] = []
    for text in texts:
        if text.startswith("not finished (") or _FAILED.fullmatch(text):
            # "not finished (asked); Which one?" was also said on its own.
            text = text.partition("); ")[2] if text.startswith("not finished (") else ""
            text = "it did not work" if not text or _FAILED.fullmatch(text) else text
        elif text.startswith("Done"):
            text = text.removeprefix("Done").strip(" :.").replace(" (ok)", "")
            text = f"did: {text}" if text else "it was done"
        if text and not any(text in o or o in text for o in out):
            out.append(text)
    if len(out) > 1 and "it was done" in out:
        out.remove("it was done")
    return "; ".join(out)


_LINE = re.compile(r"^(?:Done: )?(?P<verb>open|press|click|type|say|done|wait|scroll|set|move) .*$", re.I | re.S)


def plainly(text: str) -> str:
    """One thing Apollo said or did, without what only the log needs."""
    text = re.sub(r"\s*\((?:ok|no_change|unverified)\)", "", text)
    if text.startswith("not finished ("):
        text = text.partition("); ")[2]
    if _FAILED.fullmatch(text) or text.startswith("I tried, but I'm stuck on this one"):
        return "It did not work."
    if text.startswith("Done: ") and "https://www.google.com/search?q=" in text:
        from urllib.parse import unquote_plus

        return "Done: searched Google for " + unquote_plus(text.partition("search?q=")[2].strip('"'))
    return text


def told(session, request: str, most: int = 8, chars: int = 2600) -> str:
    """What was said and done before `request`, for the planner, the newest
    exchanges whole; "" when there is none.

    It was shown only for words like "it" or "again". For "delete the English
    part" the planner did not know that it had just translated a text, looked
    at the screen for a minute and gave up (user report). It is written as what
    is over, a line for each request, so that nothing is done once more."""
    rows = lately(session, 4 * most, 1800.0)
    if rows and rows[-1] == (USER, " ".join(request.split())[:400]):
        rows = rows[:-1]
    turns: list[tuple[str, list[str]]] = []
    for who, text in rows:
        if who == USER:
            turns.append((text, []))
        elif turns:
            turns[-1][1].append(text)
        else:
            turns.append(("", [text]))
    lines: list[str] = []
    for said, texts in reversed(turns[-most:]):
        after = _outcome(texts)
        line = f"- User: {said}\n  Apollo: {after or '(nothing)'}" if said else f"- Apollo: {after}"
        if sum(map(len, lines)) + len(line) > chars:
            break
        lines.append(line)
    return "\n".join(reversed(lines))


def wrote(session, where: str, text: str, instead: bool = False) -> None:
    """What Apollo wrote for the user, so that it can be talked about next."""
    where = " ".join(where.split())[:60]
    note(session, FREEFALL, f"Done: {'changed the text' if instead else 'wrote a text'}{f' in “{where}”' if where else ''}, which now {'reads' if instead else 'has'}: “{' '.join(text.split())[:220]}{'…' if len(text) > 220 else ''}”")
