"""Learns from being corrected: "open discourse" ... "no, I said Discord" ...
and the next time "open discourse" opens Discord at once.

What was asked, and what was meant, are both the user's own words. When the
second one worked, the pair is kept with what he was taught (taught.py), so it
stands under Skills, can be listed, and goes with "forget that".

"No, this is not what I meant" says no more than that, and is what is said the
most: he asks what was wanted, and the answer belongs to the first words. A
request that failed, and worked when it was said once more, teaches as well.

Not every correction is his mistake. "Open the second tab ... no, the third" is
the user's own slip: numbers, colours, directions, titles and names that he
heard rightly teach nothing. A word that was only misheard is kept at once and
said so; when two different things are meant by the same words, he asks once."""

from __future__ import annotations

import asyncio
import difflib
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from . import cues, learned, menus, misheard, reading
from .questions import Question

log = logging.getLogger(__name__)
_I = re.I
HOW = "meant"
WITHIN_S = 45.0  # a correction follows what it corrects

_LEAD = r"(?:(?:no|nope|non|wait|hey|but|sorry|wrong|actually|mais|attends|pardon)[\s,.!]+)*"
_MEANT = re.compile(
    rf"^{_LEAD}(?:what )?(?:i (?:just |actually |really )?(?:said|meant|mean|told you|asked (?:you )?(?:for)?|was saying|wanted(?: you)?|was talking about|was thinking of)(?: is| was)?(?: to| that you| for you to)?"
    r"|j'ai dit(?: de)?|je t'ai (?:dit|demand[ée])(?: de)?|je voulais(?: dire| que tu)?|je parlais d(?:e|u|es)|je pensais [àa])[\s,:]+(?P<new>\S.*)$",
    _I,
)
# "Not Discord, Discourse": the wrong word is named.
_NOT_THAT = re.compile(rf"^{_LEAD}(?:not|pas) (?P<old>.{{2,40}}?)[,.]? (?:but |mais |i (?:said|meant) |j'ai dit |je voulais dire )?(?P<new>.{{2,60}})$", _I)
_ALWAYS = re.compile(r"[\s,.]*\b(?:(?:and )?(?:please )?remember (?:that|this|it)|(?:for )?(?:the )?next time|from now on|always|(?:et )?retiens[- ](?:le|[çc]a)|la prochaine fois|toujours|dor[ée]navant)[\s.!]*$", _I)
_FORGET = re.compile(r"^(?:(?:no|non|please|ok(?:ay)?)[\s,.]+)*(?:forget (?:that|it|this)|don't (?:remember|keep|learn) (?:that|this|it)|unlearn (?:that|this|it)|that's wrong,? forget (?:it|that)|oublie(?:[- ][çc]a| cela)?|ne retiens pas [çc]a)[\s.!]*$", _I)
_REMEMBER = re.compile(r"^(?:(?:yes|please|ok(?:ay)?|and|oui)[\s,.]+)*(?:remember (?:that|this|it)(?: for (?:the )?next time)?|(?:do|keep) (?:that|it|this) (?:that way )?(?:from now on|next time)|learn (?:that|this|it)|retiens[- ](?:[çc]a|le)|souviens-toi de [çc]a)[\s.!]*$", _I)
_NOT_IT = re.compile(
    rf"^{_LEAD}(?:(?:this|that|it)(?:'s| is| was|'s really| is really)? ?(?:not|n't|isn't|wasn't) (?:it|right|correct|good|what i (?:meant|said|asked(?: for| you)?|wanted|want|told you))|(?:this|that|it) (?:isn't|wasn't) (?:it|right|what i \w+(?: for| you)?)|not (?:that|this|it|right|what i (?:meant|said|asked(?: for)?|wanted|want))"
    r"|(?:that's |it's |this is )?(?:wrong|the wrong (?:one|thing|window|app|page))|(?:i )?didn't (?:mean|say|ask(?: for)?|want) (?:that|this|it)|(?:c'est|ce n'est|[çc]a c'est) pas (?:[çc]a|bon|ce que (?:je (?:voulais|veux)|j'ai (?:dit|demand[ée])).*)|pas [çc]a|je (?:n'ai )?(?:voulais )?pas (?:dit |demand[ée] )?[çc]a)[\s.!]*$",
    _I,
)
_JUST_NO = re.compile(r"^(?:no|nope|non)(?:[\s,.!]+(?:no|nope|non))*[\s.!]*$", _I)
_NOTHING = re.compile(r"^(?:(?:no|non|oh|ok(?:ay)?|it's (?:fine|okay))[\s,.]*)*(?:nothing|never ?mind|forget it|leave it|it's (?:fine|okay|ok)|stop|cancel|no|non|rien|laisse(?: tomber)?|c'est bon|tant pis)?[\s.!]*$", _I)
# Of one kind, and heard rightly: the user changed their mind or misspoke.
_KINDS = (
    r"\d+|one|two|three|four|five|six|seven|eight|nine|ten|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix",
    r"first|second|third|fourth|fifth|last|next|previous|other|premi[eè]re?|deuxi[èe]me|troisi[èe]me|derni[èe]re?|suivante?|pr[ée]c[ée]dente?|autre",
    r"red|blue|green|yellow|orange|purple|pink|black|white|gr[ae]y|brown|rouge|bleue?|verte?|jaune|violette?|rose|noire?|blanc(?:he)?|grise?|marron",
    r"left|right|up|down|top|bottom|middle|center|gauche|droite|haut|bas|milieu",
    r"on|off|in|out|more|less|bigger|smaller|big|small|louder|quieter|faster|slower|full|half|plus|moins",
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|yesterday|morning|evening|tonight",
)  # fmt: skip
_KIND = [re.compile(rf"(?:{k})", _I) for k in _KINDS]
# What comes after these is content, new every time: a song, a text, a search.
_CONTENT = re.compile(r"^(?:(?:please|can you|could you|now|and|then)[\s,]+)*(?:play|search|look (?:up|for)|google|type|write|say|tell|ask|send|find|translate|add|call it|rename|name|remind|what|who|joue|cherche|[ée]cris|dis|demande|trouve|traduis|ajoute|rappelle)\b", _I)
_GO = re.compile(r"^(?:open|launch|start|go (?:to|on|in(?:to)?)|show(?: me)?|close|bring (?:up|back)|switch to|take me to|ouvre|lance|va (?:sur|dans|[àa])|montre(?:-moi)?|ferme|affiche)\b\s*(?P<name>.*)$", _I)
_SMALL = {"the", "a", "an", "my", "please", "to", "le", "la", "les", "un", "une", "mon", "ma", "mes", "can", "you", "could", "now", "app", "for", "me", "up"}  # fmt: skip


@dataclass
class Asked:
    text: str
    at: float
    app: str
    faults: int = 0  # told before it began: more of them now, and it did not work
    stopped: int = 0  # the same for requests that ended without being done


@dataclass
class Fix:
    before: str
    after: str
    app: str
    always: bool
    at: float
    again: bool = False  # nobody said that it corrects: the first one failed, and this sounds like it


_last: Asked | None = None
_fix: Fix | None = None  # what the last request set right, until it is known to have worked
_unclear: Asked | None = None  # "this is not what I meant": what was wanted comes next
_kept: tuple[str, float] | None = None  # what was learned last, for "forget that"
_offered: Fix | None = None  # seen to work and not kept: "remember that" still keeps it
_heard: tuple[str, float] = ("", float("-inf"))  # as it was said, before "no, I said" was cut off
_faults = 0  # errors told to the user so far


def reset() -> None:
    global _last, _fix, _kept, _offered, _heard, _unclear
    _last = _fix = _kept = _offered = _unclear = None
    _heard = ("", float("-inf"))


def _on(session) -> bool:
    """The same switch as for the skills he works out himself (learned.py)."""
    return getattr(session, "remembers", None) is not False and os.getenv("FREEFALL_APP_LEARNING") != "false"


def heard(text: str) -> None:
    global _heard
    _heard = (cues.called(text)[1] or text, time.monotonic())


def fault() -> None:
    """Something was told as an error (session.emit)."""
    global _faults
    _faults += 1


# ------------------------------------------------------------ what was meant


def meant(before: str, said: str) -> tuple[str, bool] | None:
    """(the whole request that was meant, whether it is for always)."""
    text = " ".join(said.replace("’", "'").split())
    cut = _ALWAYS.sub("", text)
    always, text = cut != text and len(cut.split()) > 1, cut if len(cut.split()) > 1 else text
    if m := _MEANT.match(text):
        new = m["new"].strip(" .!?,\"“”")
    elif (m := _NOT_THAT.match(text)) and re.search(rf"\b{re.escape(m['old'])}\b", before, _I):
        return re.sub(rf"\b{re.escape(m['old'])}\b", lambda _: m["new"].strip(" .!?,"), before, count=1, flags=_I), always
    else:
        return None
    if not new or len(new) > 160:
        return None
    first = _words(before)[:1]
    if cues.starts_a_request(new) or len(new.split()) > 1 and _words(new)[:1] == first:
        return new, always
    # "No, I said Discord": the same request, with the name said now.
    if len(new.split()) <= 6 and (whole := cues.meant_instead(before, "no, I said " + new)) != "no, I said " + new:
        return whole, always
    return None


def _words(text: str) -> list[str]:
    return re.findall(r"[\w'+#.-]*\w", text.replace("’", "'").casefold())


def plain(text: str) -> str:
    return " ".join(w for w in _words(text) if w not in _SMALL)


def _parts(before: str, after: str) -> tuple[str, str]:
    """The words that differ, without the common beginning and end."""
    a, b = plain(before).split(), plain(after).split()
    while a and b and a[0] == b[0]:
        a, b = a[1:], b[1:]
    while a and b and a[-1] == b[-1]:
        a, b = a[:-1], b[:-1]
    return " ".join(a), " ".join(b)


def lesson(before: str, after: str) -> str:
    """What a correction that worked teaches: "learn" at once, "ask" first, or
    nothing."""
    # "Everything" alone is no danger, but then he asks first; and what is asked
    # about each time (delete, send) is asked about in the learned way as well.
    wide = re.compile(r"\b(?:everything|tout)\b", _I)
    if not learned.worth(before) or not learned.worth(wide.sub("all", after)) or plain(before) == plain(after):
        return ""
    old, new = _parts(before, after)
    if not new or old and any(all(k.fullmatch(w) for w in (*old.split(), *new.split())) for k in _KIND):
        return ""
    if old and new and misheard.likeness(old, new) >= 0.6:
        # Heard as something that exists all the same: "Steam" for "stream".
        return "" if misheard.app_called(old) else "ask" if wide.search(after) else "learn"
    if _CONTENT.match(before) or _CONTENT.match(after) or not old:
        return ""
    if misheard.app_called(old):
        return ""  # "open Brave ... no, I meant Discord": a slip of the tongue
    return "ask"


# --------------------------------------------------------------- kept in mind


def _file(cfg) -> Path:
    return Path(cfg.data_dir).expanduser() / "not-learned.json"


def _refused(cfg) -> list[str]:
    try:
        rows = json.loads(_file(cfg).read_text("utf-8"))
        return [r for r in rows if isinstance(r, str)]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def refuse(cfg, before: str, after: str) -> None:
    rows = [f"{plain(before)} > {plain(after)}", *_refused(cfg)][:200]
    try:
        _file(cfg).parent.mkdir(parents=True, exist_ok=True)
        _file(cfg).write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    except OSError:
        pass


def _clean(text: str) -> str:
    return re.sub(r"^(?:(?:please|can you|could you|now|okay|ok|so|and)[\s,]+)+", "", text.strip(" .!?,"), flags=_I)[:120]


def keep(session, fix: Fix) -> None:
    global _kept, _offered
    from . import taught

    before, after = _clean(fix.before), _clean(fix.after)
    # Inside a program the same words mean something else in the next one.
    here = {} if _GO.match(after) else {"app": fix.app} if fix.app else {}
    taught.keep(session.cfg, before, [after], HOW, **here)
    if (go := _GO.match(after)) and (name := misheard.app_called(re.sub(r"^(?:the|my) ", "", go["name"], flags=_I))) and (was := _GO.match(before)):
        misheard.learn(session.cfg, was["name"], name)  # "close discourse" too
    _kept, _offered = (before, time.monotonic()), None


def instead(session, text: str) -> str:
    """What the user meant by these words, when they said so before."""
    from . import taught

    said = plain(text)
    if not said or len(said) > 90:
        return text
    app = _app(session)
    for r in taught.load(session.cfg):
        if r.get("how") != HOW or not r["steps"] or r.get("app") and r["app"] != app:
            continue
        name = plain(r["name"])
        if name == said or (
            len(name) > 9 and len(name.split()) == len(said.split()) and re.findall(r"\d+", name) == re.findall(r"\d+", said) and difflib.SequenceMatcher(None, name, said).ratio() >= 0.93
        ):
            log.info("corrected: %r is %r", text, r["steps"][0])
            return r["steps"][0]
    return text


def _later(work) -> None:
    try:
        _tasks.add(task := asyncio.get_running_loop().create_task(work))
        task.add_done_callback(_tasks.discard)
    except RuntimeError:  # no loop: nothing is open either
        work.close()


_tasks: set = set()


def _app(session) -> str:
    front = getattr(session, "front_app", None)
    try:
        return str(front() or "").casefold() if callable(front) else ""
    except Exception:  # nothing in front: then for every program
        return ""


# ----------------------------------------------------------------- a request


def read(session, text: str) -> str | tuple[str, str]:
    """The request as it was meant, or ("told", an answer) for "forget that"."""
    global _last, _fix, _kept, _offered, _heard, _unclear
    from . import taught

    now, before = time.monotonic(), _last
    raw, _heard = _heard[0] if now - _heard[1] < 5 else "", ("", float("-inf"))
    if _kept and now - _kept[1] < 120 and _FORGET.match(text):
        name, _kept, _fix, _last = _kept[0], None, None, None
        gone = taught.load(session.cfg)
        taught.save(session.cfg, [r for r in gone if not (r["name"] == name and r.get("how") == HOW)])
        misheard.unlearn(session.cfg, re.sub(r"^\w+ ", "", name))
        return ("told", f"Okay, “{name}” means what it did before.")
    if _offered and now - _offered.at < 120 and _REMEMBER.match(text):
        fix, _fix, _last = _offered, None, None
        keep(session, fix)
        return ("told", f"Okay. “{_clean(fix.before)}” is “{_clean(fix.after)}” from now on.")
    from . import drafts

    if drafts._just_no(session, text):
        return text  # about the text he just changed: the one before comes back
    asked, waiting, _unclear = text, _unclear, None
    if before and _on(session) and (_NOT_IT.match(text.replace("’", "'")) and now - before.at < 90 or _JUST_NO.match(text) and now - before.at < 12):
        _unclear, _fix = waiting or before, None  # said twice: still about the first one
        _unclear.at, _last = now, None
        _later(menus.dismiss())
        return ("told", "Pardon. Qu'est-ce que tu voulais ? Dis-le autrement." if re.search(r"\b(?:pas|non|[çc]a)\b", text, _I) else "Sorry. What did you want? Say it in other words.")
    if waiting and now - waiting.at < WITHIN_S and _NOTHING.match(text):
        _last = None
        return ("told", "Okay.")
    if waiting and now - waiting.at < WITHIN_S:
        # "Discord", or the whole of it said better.
        found = meant(waiting.text, text) or (None if cues.starts_a_request(text) else meant(waiting.text, "no, I said " + text))
        asked = found[0] if found else text
        _fix = Fix(waiting.text, asked, waiting.app, bool(found and found[1]), now)
    elif before and now - before.at < WITHIN_S and (new := meant(before.text, text) or raw and meant(before.text, raw) or None):
        asked = new[0]
        # Corrected twice: the first words are what is to be understood.
        first = _fix.before if _fix and now - _fix.at < WITHIN_S and plain(_fix.after) == plain(before.text) else before.text
        _fix = Fix(first, asked, before.app, new[1], now) if _on(session) else None
        # What was learned from it a moment ago was wrong.
        if _kept and now - _kept[1] < 120 and plain(_kept[0]) == plain(first):
            taught.save(session.cfg, [r for r in taught.load(session.cfg) if not (r["name"] == _kept[0] and r.get("how") == HOW)])
    else:
        asked = instead(session, text)
        failed = before is not None and now - before.at < WITHIN_S and (_faults > before.faults or _stopped(session) > before.stopped)
        _fix = Fix(before.text, text, before.app, False, now, True) if failed and asked == text and _on(session) else None
    _last = Asked(asked if _fix else text, now, _app(session), _faults, _stopped(session))
    return asked


def after(session) -> None:
    """The request that set something right has begun: when it is seen to work,
    it teaches (called once per request, session.start)."""
    if _fix is not None:
        asyncio.get_running_loop().create_task(_settle(session, _fix, _faults, _stopped(session)))


def _stopped(session) -> int:
    return len(getattr(session, "stopped", ()))


async def _settle(session, fix: Fix, faults: int, stopped: int) -> None:
    global _offered
    for _ in range(300):
        await asyncio.sleep(0.2)
        if fix is not _fix:
            return  # corrected again, or something else was asked
        if not session.turn_busy():
            break
    else:
        return
    await asyncio.sleep(0.4)
    if fix is not _fix or _faults != faults or _stopped(session) > stopped or session.question is not None or session.stopping:
        return
    if fix.again and (lesson(fix.before, fix.after) != "learn" or difflib.SequenceMatcher(None, plain(fix.before), plain(fix.after)).ratio() < 0.7):
        return  # only something else that was asked
    how = "learn" if fix.always and learned.worth(fix.before) else lesson(fix.before, fix.after)
    if not how or f"{plain(fix.before)} > {plain(fix.after)}" in _refused(session.cfg):
        _offered = fix
        return
    before, after_ = _clean(fix.before), _clean(fix.after)
    french = reading._french(fix.before) or reading._french(fix.after) or bool(re.match(r"(?:ouvre|ferme|lance|va|mets|montre|clique|affiche)\b", before, _I))
    if how == "learn":
        try:
            keep(session, fix)
        except Exception as exc:  # full, or the disk says no: it only was a convenience
            log.info("not learned: %s", exc)
            return
        await session.aside(f"Je retiens : « {before} », c'est « {after_} ». Dis « oublie ça » si ce n'est pas vrai." if french else f"I'll remember: “{before}” is “{after_}”. Say “forget that” if it isn't.")
        return

    async def yes(s):
        keep(s, fix)
        return f"D'accord. « {before} », c'est « {after_} » à partir de maintenant." if french else f"Okay. “{before}” is “{after_}” from now on."

    ask = Question(f"La prochaine fois que tu dis « {before} », je fais toujours « {after_} » ? Dis oui ou non." if french else f"Next time you say “{before}”, should I always do “{after_}”? Say yes or no.", [("", yes)])
    refuse(session.cfg, before, after_)  # asked once and not again, whatever the answer
    session.question = ask
    await session.emit("say", text=ask.text)
