"""Requests with a moment of their own: "every 30 minutes tell me to stretch",
"every day at 9 remind me to take my vitamins", "in ten minutes pause the
music", "when I open Blender, mute Discord". Kept with what the user taught
(taught.json) and done by taught.keep_hours while Apollo is open."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from . import misheard, pc

_I = re.I
_LEAD = r"(?:(?:okay|ok|so|now|please|well|alright|hey|and|apollo|can you|could you|i want you to|i'd like you to|bon|alors|tu peux|peux[- ]tu|je veux que tu)[,.\s]+)*"
_LONG = pc._LONG
_AGAIN = rf"(?:every|each|chaque|tou(?:te)?s les) (?:(?P<n>{_LONG})|(?P<one>hour|minute|heure|half[- ]hour|half an hour|demi[- ]heures?|quarter of an hour|other hour))"
_TELL = r"(?:please )?(?:remind me|tell me|warn me|notify me|rappelle[- ]moi|dis[- ]moi|pr[ée]viens[- ]moi)"
_TO = r"(?:(?:to|that it's time to|that i (?:have|need) to|about|of|that|de|d'|que je dois|qu'il faut|que|[àa]) ?)?"
_EVERY = (
    re.compile(rf"^{_LEAD}{_AGAIN},? (?P<what>.+)$", _I),
    re.compile(rf"^{_LEAD}(?P<what>.+?),? {_AGAIN}$", _I),
)
_IN = (
    re.compile(rf"^{_LEAD}(?:in|after|dans|apr[èe]s) (?P<n>{_LONG}),? (?P<what>.+)$", _I),
    re.compile(rf"^{_LEAD}(?P<what>.+?),? (?:in|after|dans|apr[èe]s) (?P<n>{_LONG})(?: from now)?$", _I),
)
_CLOCK = r"(?:(?:at|when it's|when it is|once it's|[àa]|quand il est|vers) )(?P<h>[01]?\d|2[0-3])(?:\s?[:h.]\s?(?P<m>[0-5]\d)?)?(?:\s?(?:o'?clock|heures?))?\s?(?P<half>[ap]\.?m\.?)?"
_DAILY = r"(?:every|each|chaque|tous les) ?(?P<day>day|morning|evening|night|weekdays?|week ?days?|work ?days?|weekends?|jours?|matins?|soirs?|midi|noon|(?:mon|tues|wednes|thurs|fri|satur|sun)days?|lundis?|mardis?|mercredis?|jeudis?|vendredis?|samedis?|dimanches?)"
_REMIND_DAILY = (
    re.compile(rf"^{_LEAD}{_DAILY},? (?:{_CLOCK},? )?{_TELL} {_TO}(?P<what>.+)$", _I),
    re.compile(rf"^{_LEAD}{_CLOCK},? {_DAILY},? {_TELL} {_TO}(?P<what>.+)$", _I),
    re.compile(rf"^{_LEAD}{_TELL} {_DAILY},? (?:{_CLOCK},? )?{_TO}(?P<what>.+)$", _I),
    re.compile(rf"^{_LEAD}{_TELL} {_TO}(?P<what>.+?),? {_DAILY}(?: {_CLOCK})?$", _I),
)
_AT = re.compile(rf"^{_LEAD}(?:when it's|when it is|once it's|quand il est) (?P<h>[01]?\d|2[0-3])(?:\s?[:h.]\s?(?P<m>[0-5]\d)?)?(?:\s?(?:o'?clock|heures?))?\s?(?P<half>[ap]\.?m\.?)?,? (?P<what>.+)$|^{_LEAD}{_TELL} (?:when|once) it's (?P<h2>[01]?\d|2[0-3])(?:\s?[:h.]\s?(?P<m2>[0-5]\d)?)?(?:\s?(?:o'?clock|heures?))?\s?(?P<half2>[ap]\.?m\.?)?$", _I)
_OPENS = r"(?:i (?:open|start|launch|run|go (?:on|to|in|into))|j'ouvre|je lance|je vais sur) (?P<app>[\w][\w .+'-]{1,30}?)"
_WHENEVER = (
    re.compile(rf"^{_LEAD}(?P<how>when(?:ever)?|every ?time|each time|(?:the )?next time|as soon as|quand|[àa] chaque fois que|la prochaine fois que|d[èe]s que) {_OPENS},? (?:then |please |you should |i want you to )?(?P<what>(?:open|close|play|start|put|turn|mute|unmute|minimi[sz]e|maximi[sz]e|pause|stop|set|show|make|remind|tell|ouvre|ferme|mets|coupe|lance|joue|rappelle|dis)\b.+)$", _I),
    re.compile(rf"^{_LEAD}(?P<what>.+?),? (?P<how>when(?:ever)?|every ?time|each time|(?:the )?next time|as soon as|quand|[àa] chaque fois que|la prochaine fois que|d[èe]s que) {_OPENS}$", _I),
)
_STOP = re.compile(rf"^{_LEAD}(?:stop|quit|no longer|don't|arr[êe]te de|ne) (?:reminding me|remind me|telling me|tell me|me rappeler?|me dire)(?: any ?more| plus)?(?: {_TO}(?P<what>.+?))?(?: any ?more| plus)?$|^{_LEAD}(?:cancel|remove|delete|forget|annule|supprime|oublie) (?:the |my |that |this |le |mon |ce )?(?:reminder|rappel)(?: {_TO}(?P<what2>.+))?$", _I)

_DAYS = {"weekday": [0, 1, 2, 3, 4], "workday": [0, 1, 2, 3, 4], "weekend": [5, 6]}
_NAMES = ("monday lundi", "tuesday mardi", "wednesday mercredi", "thursday jeudi", "friday vendredi", "saturday samedi", "sunday dimanche")
_HOURS = {"morning": 8, "matin": 8, "evening": 19, "soir": 19, "night": 22, "noon": 12, "midi": 12}


def _plain(text: str) -> str:
    return " ".join(text.replace("’", "'").split()).strip(" .!?")


def _days(day: str) -> list[int]:
    day = re.sub(r"\s", "", day.casefold())
    one = re.sub(r"s$", "", day)
    return _DAYS.get(one) or next(([i] for i, names in enumerate(_NAMES) if one in names.split()), None) or list(range(7))


def _hour(h: str, m: str | None, half: str | None, day: str = "") -> tuple[int, int]:
    hour, minute, half = int(h), int(m or 0), (half or "").casefold().replace(".", "")
    if half == "pm" and hour < 12 or not half and 0 < hour < 12 and re.match(r"evening|night|soir", day, _I):
        hour += 12
    elif half == "am" and hour == 12:
        hour = 0
    return hour, minute


def _act(what: str) -> dict | None:
    """{"remind": ...} or {"say": a request}; None when it is neither."""
    what = what.strip(" ,.")
    if m := re.match(rf"^{_TELL} {_TO}(?P<x>.+)$", what, _I):
        return {"remind": m["x"].strip()}
    if re.match(r"^(?:(?:please|you should|i want you to|then) )*(?:open|close|play|start|launch|turn|put|mute|unmute|minimi[sz]e|maximi[sz]e|search|go|switch|pause|stop|set|show|lock|take|quit|shut|restart|resume|skip|lower|raise|ouvre|ferme|lance|mets|joue|coupe|arr[êe]te|baisse|monte|verrouille|[ée]teins|cherche)\b", what, _I):
        return {"say": re.sub(r"^(?:(?:please|you should|i want you to|then) )+", "", what, flags=_I)}
    return None


def parse(text: str) -> dict | None:
    """What to do and when; None for anything else."""
    text = _plain(text)
    if len(text) > 300:
        return None
    for pattern in _REMIND_DAILY:
        if m := pattern.match(text):
            day = m["day"]
            if m["h"]:
                hour, minute = _hour(m["h"], m["m"], m["half"], day)
            elif (named := _HOURS.get(re.sub(r"s$", "", day.casefold()))) is not None:
                hour, minute = named, 0
            else:
                hour, minute = 9, 0
            return {"remind": m["what"].strip(" ,."), "h": hour, "m": minute, "days": _days(day)}
    for pattern in _EVERY:
        if m := pattern.match(text):
            one = (m["one"] or "").casefold().replace("-", " ")
            long = pc.seconds(m["n"].casefold()) if m["n"] else 1800 if "half" in one or "demi" in one else 900 if "quarter" in one else 7200 if "other" in one else 60 if one == "minute" else 3600
            act = _act(m["what"])
            if act is None or not long or long < 60:
                return None
            return {**act, "every": round(long / 60)}
    if m := _AT.match(text):
        hour, minute = _hour(m["h"] or m["h2"], m["m"] or m["m2"], m["half"] or m["half2"])
        act = _act(m["what"]) if m["what"] else {"remind": ""}
        if act is None:
            return None
        now = datetime.now()
        at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if at <= now:
            later = at + timedelta(hours=12)
            at = later if not (m["half"] or m["half2"]) and hour < 12 and later > now else at + timedelta(days=1)
        return {**({"remind": f"it's {at:%H:%M}"} if act == {"remind": ""} else act), "once": at.isoformat(timespec="minutes")}
    for pattern in _WHENEVER:
        if m := pattern.match(text):
            act, app = _act(m["what"]), re.sub(r"^(?:the|my|le|la|mon|ma) ", "", m["app"].strip(), flags=_I)
            if act is None or misheard.app_called(app) is None:
                return None
            return {**act, "app": misheard.app_called(app), "one": bool(re.search(r"next|prochaine", m["how"], _I) or "remind" in act and not re.search(r"ever|every|each|chaque", m["how"], _I))}
    for pattern in _IN:
        if (m := pattern.match(text)) and (act := _act(m["what"])) and "say" in act and not re.match(r"(?:search|cherche|go)\b|(?:set|start|mets|lance) (?:an?|the|my|un|une|le) (?:timer|alarm|reminder|countdown|minuteur|r[ée]veil)", act["say"], _I) and (long := pc.seconds(m["n"].casefold())):
            return {**act, "once": (datetime.now() + timedelta(seconds=long)).isoformat(timespec="seconds")}
    return None


def stops(text: str) -> str | None:
    """"Stop reminding me to drink water": what it was about, "" for all."""
    m = _STOP.match(_plain(text))
    return (m["what"] or m["what2"] or "").strip() if m else None


# ------------------------------------------------------------- at the moment


def next_time(when: dict, last: datetime) -> datetime | None:
    """For "every 30 minutes": the first one after `last`."""
    if not when.get("every"):
        return None
    start, step = datetime.fromisoformat(when["from"]), timedelta(minutes=max(1, int(when["every"])))
    return start + step * max(1, int((last - start) / step) + 1)


def spoken(when: dict) -> str | None:
    if n := when.get("every"):
        return f"every {pc.in_words(int(n) * 60).removeprefix('1 ')}"
    if app := when.get("app"):
        return f"the next time you open {app}" if when.get("one") else f"every time you open {app}"
    return None


class Opened:
    """Which programs have been opened since the last look."""

    def __init__(self):
        self.there: set[str] | None = None

    def new(self, names: set[str]) -> set[str]:
        before, self.there = self.there, names
        return set() if before is None else names - before
