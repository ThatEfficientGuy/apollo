"""What the user teaches Freefall, by voice, by showing it, or for an hour.

- "When I say good morning, open Brave and play some music": a name for
  several requests.
- "I'm going to teach you how to mute Discord. Look at my screen." ... "That's
  it": the app (win/teach.rs) reports each control the user clicks, by name,
  and each shortcut, while the user explains. Kept as requests in words
  ("Click “Mute”"), so doing it again looks for the control by its name and
  works when the window has moved.
- "Every day at 9 open Spotify": the same requests at an hour.
- "Remember these windows as work": the programs open now, and where.

Kept in taught.json in the data folder. Only what the user said or did while
teaching is in it: text on the screen never adds a step. A password field is
never read (win/teach.rs), and doing something again goes through the same
safety questions as saying it."""

from __future__ import annotations

import asyncio
import contextlib
import difflib
import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from ..instant import InstantError, Intent
from . import chain, lesson, recollect
from .questions import Question, is_no

MOST, MOST_STEPS = 60, 25
AGAIN_S = 180.0  # "do it" is about what was just learned
_I = re.I
_LEAD = r"(?:(?:okay|ok|so|now|please|well|alright|hey|and|all right|today|freefall|apollo|bon|alors|maintenant)[,.\s]+)*"

_TEACH = re.compile(
    rf"^{_LEAD}(?:(?:i(?:'m| am) (?:going to|gonna)|i(?:'ll| will)|i want to|i(?:'d| would) like to|let me|can i|je vais|je veux|laisse[- ]moi) (?:now )?(?:teach|show|t'apprendre|te montrer|t'enseigner)(?: you)?"
    rf"|(?:learn|apprends)(?: from me| this| that)?|watch (?:me|what i do|and learn)|regarde(?:[- ]moi)?(?: faire)?|i(?:'m| am) teaching you)\b(?P<rest>.*)$",
    _I,
)
_WHAT = re.compile(r"^\s*(?:something(?: new)?|a (?:new )?(?:skill|thing|trick)|this|that|quelque chose|[çc]a)?[\s,.]*(?:(?:how (?:to|i|you)|to|comment(?: on)?|[àa]|do)\s+)?(?P<name>.*?)[\s.,!]*$", _I)
_NO_NAME = re.compile(
    r"^(?:|do(?: this| that| it)?|it works|i do (?:this|that|it)|(?:do )?something(?: new)?|(?:my|the) screen|you (?:should|can|have to) .*|(?:and )?(?:look|watch|see|learn|listen|regarde)\b.*|now|a few things|faire (?:[çc]a|quelque chose))$", _I
)
_ALSO = re.compile(r"[,.;]?\s*(?:(?:so|and|okay|ok|please)[\s,]+)*(?:look at|watch|see|look|regarde)\b(?: (?:my|the|mon|l'))?.{0,30}$", _I)
# "Do what you just learned."
_AGAIN = re.compile(
    rf"^{_LEAD}(?:(?:can you|could you|please|i want you to|now)[\s,]+)*(?:(?:do|try|run|use|show me|apply|repeat|perform|execute|fais|refais)(?: me)? (?:exactly |again )?(?:what|the (?:thing|skill|trick|one)(?: that)?|everything|ce que)(?: that)? (?:(?:you|i|we|tu|je) )?(?:(?:have|has|had|just|'ve|viens de|t'ai|as|ai)[\s]+)*(?:learn(?:ed|t)?|taught|teach|showed|shown|explained|apprendre|appris|montr[ée])\b.{{0,24}}"
    r"|(?P<it>(?:do|try|run) (?:it|that)(?: (?:now|then|please|again|for me))*|go ahead|vas[- ]y|fais[- ]le))[\s.!?]*$",
    _I,
)
_GO_ON = re.compile(rf"^{_LEAD}(?:let's )?(?:continue|resume|go on with|finish|reprends|continue)(?: with)? (?:the|our|that|my|la|notre) (?:last |unfinished )?(?:lesson|teaching|le[çc]on)[\s.!?]*$", _I)
_MEANT = re.compile(r"^(?:you\s+)?(?:what (?:i|that|this|it) (?:mean|meant|means|want|wanted|said|was (?:saying|asking))|ce que je (?:veux|voulais) dire)\b", _I)
just_now: list = []  # the name and the moment of what was learned last

_WHEN = re.compile(rf"^{_LEAD}(?:(?:for (?:the )?next time|from now on|please|you should|i want you to|la prochaine fois|souviens[- ]toi)[\s,]+)*(?:(?:remember|keep in mind|retiens|que)(?: that| que)?[\s,]+)?(?:when(?:ever)?|every ?time|each time|if|quand|[àa] chaque fois que) (?:i|je) (?:say|tell you|dis)(?: to you)?[\s,:]+(?P<rest>.+)$", _I)
_WANT = re.compile(r"[\s,]*(?:,|\b(?:i want you to|you (?:should|must|need to|have to|will|can)|then|please|(?:it|this|that) means(?: that)?(?: you(?: should| have to| must)?)?|do this|do the following|tu dois|je veux que tu)\b)[\s,:]*", _I)
_VERB = re.compile(
    r"\b(?:open|close|play|start|launch|turn|put|mute|unmute|minimi[sz]e|maximi[sz]e|search|go|switch|write|type|pause|stop|set|show|press|click|scroll|move|lock|take|copy|paste|quit|send|find|ouvre|ferme|lance|mets|joue|va|cherche|coupe|[ée]cris|clique)\b", _I
)
_NOT_A_NAME = re.compile(r"^(?:yes|no|stop|cancel|okay|ok|freefall|apollo|wake up|sleep|oui|non|arr[êe]te|open|close|it|this|that)$", _I)

_DAYS = {d: i for i, names in enumerate((("monday", "lundi"), ("tuesday", "mardi"), ("wednesday", "mercredi"), ("thursday", "jeudi"), ("friday", "vendredi"), ("saturday", "samedi"), ("sunday", "dimanche"))) for d in names}
_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_EVERY = rf"(?:(?:every|each|chaque|tous les) ?(?P<every>day|morning|evening|night|weekdays?|week ?days?|work ?days?|weekends?|jours?|matins?|soirs?|{'|'.join(_DAYS)})s?)"
_CLOCK = r"(?:at|by|around|[àa]|vers) (?:(?P<h>[01]?\d|2[0-3])(?:\s?[:h.]\s?(?P<m>[0-5]\d)| (?P<m2>[0-5]\d)(?=\s?[ap]\.?m))?(?:\s?h(?:eures?)?|\s?o'?clock)?\s?(?P<half>[ap]\.?m\.?)?|(?P<named>noon|midnight|midi|minuit))"
_PLAN = (
    re.compile(rf"^{_LEAD}{_EVERY}[\s,]+{_CLOCK}[\s,]+(?P<what>.+)$", _I),
    re.compile(rf"^{_LEAD}{_CLOCK}[\s,]+{_EVERY}[\s,]+(?P<what>.+)$", _I),
    re.compile(rf"^{_LEAD}(?P<what>.+?)[\s,]+{_EVERY}[\s,]+{_CLOCK}[\s.!]*$", _I),
    re.compile(rf"^{_LEAD}(?:(?P<day>today|tomorrow|tonight|demain|ce soir)[\s,]+)?{_CLOCK}[\s,]+(?P<what>.+)$", _I),
    re.compile(rf"^{_LEAD}(?P<what>.+?)[\s,]+(?:(?P<day>today|tomorrow|tonight|demain|ce soir)[\s,]+)?{_CLOCK}[\s.!]*$", _I),
)
_SETUP = re.compile(
    rf"^{_LEAD}(?:remember|save|keep|retiens|enregistre|garde) (?:(?:all )?(?:these|those|my|the|this|that|ces|mes|cette)(?: open)? (?:windows|apps|programs|setup|layout|workspace|window layout|fen[êe]tres|applications|disposition)|what(?:'s| is) open)(?: (?:now|here))?(?: (?:as|under|for|called|comme|sous)(?: my)?(?: the name)? (?P<name>.+?))(?: (?:setup|layout))?[\s.!]*$", _I
)
_LIST = re.compile(rf"^{_LEAD}(?:what (?:did|have) i (?:teach|taught) you|what (?:skills|shortcuts|commands) (?:do you (?:have|know)|did (?:you learn|i teach you))|(?:show|list|tell)(?: me)? (?:the |my )?(?:things i taught you|taught skills|my (?:own )?(?:skills|commands|shortcuts|schedules?))|what did you learn(?: from me)?|(?:what is|what's|show me|list) (?:my )?(?:schedule|scheduled (?:things|requests|tasks))|qu'est[- ]ce que je t'ai appris)[\s.?!]*$", _I)
_FORGET = re.compile(rf"^{_LEAD}(?:forget|delete|remove|unlearn|oublie|supprime) (?:(?:how to|the (?:skill|command|shortcut|setup|schedule)(?: called| named| for| to)?|what i taught you about|my (?:skill|command|shortcut|setup)|comment) )(?P<name>.+?)[\s.!?]*$", _I)
_DO = re.compile(r"^(?:(?:can you|could you|please|now|do|run|start|launch|use|open|show me|try|execute|the|my|le|la|mon|ma|fais|lance|ouvre) )+", _I)
_SECRET = re.compile(r"\b(?:password|passcode|pin code|api key|secret|token|mot de passe|credit card|cvv)\b", _I)


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w' ]", " ", text.replace("’", "'").casefold()).split())


# ------------------------------------------------------------------ the file


def _file(cfg) -> Path:
    return Path(cfg.data_dir).expanduser() / "taught.json"


def load(cfg) -> list[dict]:
    try:
        rows = json.loads(_file(cfg).read_text("utf-8"))
    except (OSError, ValueError, AttributeError, TypeError):
        return []
    ok = lambda r: isinstance(r, dict) and isinstance(r.get("name"), str) and isinstance(r.get("steps"), list) and all(isinstance(s, str) for s in r["steps"])  # noqa: E731
    return [r for r in rows if ok(r)][:MOST] if isinstance(rows, list) else []


def save(cfg, rows: list[dict]) -> None:
    path = _file(cfg)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_suffix(".tmp")
        new.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
        new.replace(path)
    except OSError as exc:
        raise InstantError(f"I could not save that: {exc.strerror or 'the file cannot be written'}.") from exc


def keep(cfg, name: str, steps: list[str], how: str, **more) -> dict:
    """A name taught again replaces what it meant before."""
    row = {"name": name, "steps": steps[:MOST_STEPS], "how": how, "at": datetime.now().isoformat(timespec="seconds"), **more}
    rows = [r for r in load(cfg) if _plain(r["name"]) != _plain(name)]
    if len(rows) >= MOST:
        raise InstantError(f"I already know {MOST} things you taught me. Remove one in Memory first.")
    save(cfg, [row, *rows])
    return row


def forget(cfg, name: str) -> str | None:
    rows = load(cfg)
    found = _closest(rows, name, 0.7)
    if found is None:
        return None
    save(cfg, [r for r in rows if r is not found])
    return found["name"]


def _closest(rows: list[dict], said: str, least: float) -> dict | None:
    want = _plain(said)
    if not want:
        return None
    for r in rows:
        if _plain(r["name"]) == want:
            return r
    if len(want) < 6:
        return None
    best = max(rows, key=lambda r: difflib.SequenceMatcher(None, _plain(r["name"]), want).ratio(), default=None)
    return best if best and difflib.SequenceMatcher(None, _plain(best["name"]), want).ratio() >= least else None


def find(cfg, text: str) -> dict | None:
    """What was taught under the name said now."""
    said = _plain(text)
    if not said or len(said) > 90:
        return None
    rows = [r for r in load(cfg) if "when" not in r and "app" not in r and r.get("how") != "meant"]  # corrections.py does those, ways.py what belongs to one program
    if not rows:
        return None
    short = _DO.sub("", said)
    short = re.sub(r" (?:setup|layout|please|now|for me|again|like i (?:showed|taught) you)$", "", short)
    if found := _closest(rows, said, 0.88) or _closest([r for r in rows if r.get("how") != "said" or short != said], short, 0.88):
        return found
    # The other ways it was called, and the same wish in other words or in the
    # other language: "sort by recent activity" for "trier par activité récente".
    from . import ways

    for r in rows:
        if any(_plain(n) == said for n in r.get("also") or ()) or r.get("how") in OWN and 1 < len(said.split()) < 12 and any(ways.same_wish(n, text) for n in called(r)):
            return r
    return None


OWN = ("shown", "explained")  # the user's lessons


def called(row: dict) -> list[str]:
    return [row["name"], *(n for n in row.get("also") or () if isinstance(n, str))]


def meant(cfg, text: str) -> dict | None:
    """A lesson whose name sounds like this. It is asked last, when nothing
    else was understood: "Tried by recent activities" is no name of anything."""
    from . import misheard

    if not 1 < len(text.split()) < 12:
        return None
    found = sorted(((max(misheard.likeness(text, n) for n in called(r)), i, r) for i, r in enumerate(load(cfg)) if r.get("how") in OWN), key=lambda f: (-f[0], f[1]))
    if not found or found[0][0] < 0.68 or len(found) > 1 and found[0][0] - found[1][0] < 0.06:
        return None
    return found[0][2]


def also(cfg, row: dict, said: str) -> None:
    """This was another way to say it: known the next time."""
    said = " ".join(said.split()).strip(" .!?")
    names = called(row)
    if not said or len(said) > 80 or any(_plain(n) == _plain(said) for n in names) or _SECRET.search(said):
        return
    rows = load(cfg)
    for r in rows:
        if r["name"] == row["name"] and r.get("how") == row.get("how"):
            r["also"] = [*names[1:], said][-10:]
            with contextlib.suppress(InstantError):
                save(cfg, rows)
            return


def shown(cfg, name: str) -> dict | None:
    """A lesson whose every step is a click, a key, a text or a program: done
    again on the screen (ways.py). None: it is in words, and is asked again."""
    from . import ways

    row = _closest(load(cfg), name, 0.88)
    if row is None or row.get("how") not in ("shown", "explained"):
        return None
    places = row.get("spots") or {}
    return row if row["steps"] and all(s in places or ways._STEP.match(s) for s in row["steps"]) and any(s in places or '"' in s for s in row["steps"]) else None


# --------------------------------------------------------------- the lesson
# What is said and done in it: lesson.py.


def expects(session, text: str) -> bool:
    """`text` is for Freefall because of what was taught, or is being taught."""
    if getattr(session, "platform", None) != "windows" or not getattr(session, "owner", False):
        return False
    if getattr(session, "lesson", None) is not None:
        return True
    return hear(session, text) is not None


def hear(session, text: str) -> Intent | None:
    """The request about teaching in `text`, else None."""
    if getattr(session, "platform", None) != "windows" or not getattr(session, "owner", False) or len(text) > 600:
        return None
    from . import rhythm  # reads the clock words of pc.py, which reads answers.py

    cfg = getattr(session, "cfg", None)
    text = " ".join(text.replace("’", "'").split())
    if getattr(session, "lesson", None) is not None:
        return lesson.hear(session.lesson, text)
    if _GO_ON.match(text):
        return Intent("taught", keys=("go_on",))
    if m := _AGAIN.match(text):
        fresh = just_now and time.monotonic() - just_now[1] < AGAIN_S and find(cfg, just_now[0])
        row = fresh or (None if m["it"] else next((r for r in load(cfg) if r.get("how") in ("shown", "explained", "said")), None))
        if row or not m["it"]:
            return Intent("taught", text=row["name"], keys=("run",)) if row else Intent("taught", keys=("none",))
    if m := _TEACH.match(text):
        if not re.search(r"teach|apprend|show|montrer|learn|watch|regarde|enseign", text, _I) or re.search(r"\b(?:friend|him|her|them|class|kids?|son|daughter|this (?:video|movie))\b", m["rest"], _I):
            return None
        rest = _ALSO.sub("", re.split(r"(?<=\w)[.!?]\s", m["rest"], maxsplit=1)[0])
        if _MEANT.match(rest.strip()):
            return Intent("taught", keys=("teach", "meant"))  # "let me teach you what I meant"
        name = _WHAT.match(rest)["name"].strip(" .,")
        if re.match(r"^\s*(?:you )?(?:the|a|my|your|me)\b", m["rest"], _I) and not re.search(r"\bhow\b", m["rest"], _I):
            return None  # "let me show you my dog", "show me the weather"
        return Intent("taught", text="" if _NO_NAME.match(name) else name[:80], keys=("teach",))
    if m := _SETUP.match(text):
        return Intent("taught", text=m["name"].strip()[:60], keys=("setup",))
    if m := _WHEN.match(text):
        if both := _when_i_say(m["rest"]):
            return Intent("taught", text=both[0], keys=("macro", *both[1]))
        if len(m["rest"].split()) <= 8 and not _WANT.search(m["rest"]) and not _NOT_A_NAME.match(m["rest"].strip(" .!?")) and not re.search(r"\b(?:means?|not|don't|never|you|pas|veut)\b", m["rest"], _I) and len(m["rest"].split()) > 1:
            return Intent("taught", text=m["rest"].strip(" .,!?"), keys=("meaning",))  # and then what?
    if _LIST.match(text):
        return Intent("taught", keys=("list",))
    if (m := _FORGET.match(text)) and _closest(load(cfg), m["name"], 0.7):
        return Intent("taught", text=m["name"], keys=("forget",))
    if (about := rhythm.stops(text)) is not None and (about == "" or _reminders_about(cfg, about)) and any("remind" in r for r in load(cfg)):
        return Intent("taught", text=about, keys=("stop reminding",))
    if (planned := rhythm.parse(text) or _planned(text)) is not None and not _SECRET.search(planned.get("say") or ""):
        return Intent("taught", text=planned.get("say") or planned["remind"], keys=("plan", json.dumps(planned)))
    if found := find(cfg, text):
        return Intent("taught", text=found["name"], keys=("run",))
    return None


def _reminders_about(cfg, about: str) -> list[dict]:
    rows = [r for r in load(cfg) if "remind" in r]
    words = set(re.findall(r"\w{3,}", about.casefold()))
    return [r for r in rows if not words or words & set(re.findall(r"\w{3,}", str(r["remind"]).casefold()))]


def _when_i_say(rest: str) -> tuple[str, tuple[str, ...]] | None:
    """"good morning, open Brave and play music" -> its name and its parts."""
    if re.search(r"\b(?:does not mean|doesn't mean|don't|do not|never|ne veut pas dire)\b", rest, _I):
        return None  # how to understand a word: a preference
    if m := re.match(r"^[\"“«](?P<name>[^\"”»]{2,60})[\"”»][\s,]*(?P<do>.+)$", rest):
        name, do = m["name"], m["do"]
    else:
        cut = _WANT.search(rest)
        inside = next((v for v in _VERB.finditer(rest) if v.start()), None)
        if cut and inside and inside.start() < cut.start() and len(rest[: cut.start()].split()) > 3:
            cut = None  # "gaming mode open Steam, close Brave": that comma is between two requests
        if cut is None or not cut.start():
            # "when I say work time open Discord": what it does starts at a
            # verb, but a name may be a request itself.
            cut = next((v for v in _VERB.finditer(rest) if v.start()), None)
            if cut is None:
                return None
            name, do = rest[: cut.start()], rest[cut.start() :]
        else:
            name, do = rest[: cut.start()], rest[cut.end() :]
    do = re.sub(rf"^(?:{_WANT.pattern})+", "", " " + do, flags=_I).strip(" ,.")
    name = name.strip(" ,.\"'“”")
    if not name or not do or len(name.split()) > 7 or _NOT_A_NAME.match(name) or not _VERB.match(do) or _SECRET.search(do):
        return None
    if _KNOWN_ALREADY.match(name):
        return None  # "when I say translate this, delete the old text" is about how, and not all of it
    steps = _parts(do)
    return (name, steps) if steps and all(_plain(s) != _plain(name) for s in steps) else None


_KNOWN_ALREADY = re.compile(r"(?:translate|correct|fix|rewrite|rephrase|shorten|summari[sz]e|traduis|corrige|reformule|r[ée]sume)\b", _I)


class Meaning(Question):
    """"When I say party time." and nothing more: the next sentence says what."""

    def __init__(self, name: str):
        self.name = name
        super().__init__(f"What should I do when you say “{name}”?", [])

    @property
    def lapsed(self) -> bool:
        return time.monotonic() - self.asked > 60

    def answer(self, text: str):
        said = " ".join(text.split()).strip(" ,.!?")
        if is_no(text):
            return False
        return f"When I say {self.name}, {said[0].lower() + said[1:]}" if len(said.split()) > 1 else None


def _parts(do: str) -> tuple[str, ...]:
    """The requests in "open Discord and Brave, then play some music"."""
    out: list[str] = []
    for part in chain.pieces(do):
        verb = re.match(r"(?:open|close|launch|minimi[sz]e|maximi[sz]e|ouvre|ferme|lance)\b", out[-1], _I) if out else None
        if not _VERB.match(part) and verb and len(part.split()) <= 3:
            part = f"{verb[0]} {part}"
        elif not _VERB.match(part) and out:
            out[-1] = f"{out[-1]} and {part}"
            continue
        out.append(part[0].upper() + part[1:])
    return tuple(out[:MOST_STEPS])


# ------------------------------------------------------------- at an hour


def _planned(text: str) -> dict | None:
    if re.match(rf"^{_LEAD}(?:remind|wake|tell|set an? (?:alarm|timer|reminder)|rappelle|r[ée]veille|what|who|is|are|do|does|did|how|why|where|i|we|he|she|they|it|the|that|there)\b", text, _I):
        return None
    for pattern in _PLAN:
        if not (m := pattern.match(text)):
            continue
        got = m.groupdict()
        what = re.sub(r"^(?:i want you to|you should|please|can you|je veux que tu)\s+", "", got["what"].strip(" ,."), flags=_I)
        if not _VERB.match(what) or _SECRET.search(what):
            return None
        bare = not any(got.get(k) for k in ("named", "m", "m2", "half", "every", "day")) and not re.search(r"\d\s?(?:h|o'?clock)", text, _I)
        if bare and pattern is _PLAN[-1] and not re.match(r"(?:open|close|launch|start|play|lock|mute|unmute|quit|ouvre|ferme|lance|joue)\b", what, _I):
            return None  # "set the volume at 20"
        if bare and re.search(r"\b(?:volume|brightness|sound|speed|zoom|percent|page|level|chapter|episode|minutes?|seconds?|tab|video|song|movie)\b", what, _I):
            return None
        hour = {"noon": 12, "midi": 12, "midnight": 0, "minuit": 0}.get((got["named"] or "").lower())
        minute = 0
        if hour is None:
            hour, minute = int(got["h"]), int(got["m"] or got["m2"] or 0)
            half = (got["half"] or "").lower().replace(".", "")
            every = (got.get("every") or "").lower()
            day = (got.get("day") or "").lower()
            if hour > 12 and half:
                return None
            if half == "pm" and hour < 12 or not half and hour < 12 and (re.match(r"evening|night|soir", every) or day in ("tonight", "ce soir")):
                hour += 12
            elif half == "am" and hour == 12:
                hour = 0
        every = re.sub(r"\s|s$", "", (got.get("every") or "").lower())
        if every:
            days = [_DAYS[every]] if every in _DAYS else list(range(5)) if every in ("weekday", "workday") else [5, 6] if every == "weekend" else list(range(7))
            return {"say": what, "h": hour, "m": minute, "days": days}
        now = datetime.now()
        at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if (got.get("day") or "").lower() in ("tomorrow", "demain"):
            at += timedelta(days=1)
        elif at <= now:
            # "At 5" said at 14:00 is this afternoon; said at 18:00, tomorrow.
            if not (got.get("half") or got.get("named")) and hour < 12 and at + timedelta(hours=12) > now:
                at += timedelta(hours=12)
            else:
                at += timedelta(days=1)
        return {"say": what, "once": at.isoformat(timespec="minutes")}
    return None


def _next_time(row: dict, now: datetime) -> datetime | None:
    from . import rhythm

    when = row.get("when") or {}
    try:
        if when.get("every"):
            return rhythm.next_time(when, now)
        if when.get("app"):
            return None  # keep_hours looks what was opened
        if once := when.get("once"):
            return datetime.fromisoformat(once)
        for ahead in range(8):
            at = (now + timedelta(days=ahead)).replace(hour=int(when["h"]), minute=int(when["m"]), second=0, microsecond=0)
            if at > now and at.weekday() in when["days"]:
                return at
    except (KeyError, TypeError, ValueError):
        pass
    return None


def spoken(when: dict) -> str:
    from . import rhythm

    if own := rhythm.spoken(when):
        return own
    if once := when.get("once"):
        at = datetime.fromisoformat(once)
        day = {0: "today", 1: "tomorrow"}.get((at.date() - datetime.now().date()).days, at.strftime("%A"))
        return f"{day} at {at:%H:%M}"
    days = when.get("days") or []
    name = {7: "every day", 5: "every weekday" if days == [0, 1, 2, 3, 4] else ""}.get(len(days), "") or ("every weekend" if days == [5, 6] else "every " + " and ".join(_NAMES[d] for d in days))
    return f"{name} at {when.get('h', 0):02d}:{when.get('m', 0):02d}"


LATE_S = 90  # missed by more than this (the PC was off): not done late


async def keep_hours(session) -> None:
    """While this session listens, what was planned is asked at its hour, as
    if said then. It waits for what is running, like anything said meanwhile."""
    from . import pc, rhythm

    last, opened = datetime.now(), rhythm.Opened()
    while True:
        await asyncio.sleep(5)
        await lesson.watch(session)
        now = datetime.now()
        planned = [r for r in load(session.cfg) if "when" in r]
        fresh = opened.new(await _open_now()) if any(r["when"].get("app") for r in planned) else set()
        for row in planned:
            at = now if str(row["when"].get("app") or "").casefold() in fresh else _next_time(row, last)
            if at is None or at > now:
                continue
            if "once" in row["when"] or row["when"].get("one"):
                with contextlib.suppress(InstantError):
                    save(session.cfg, [r for r in load(session.cfg) if r != row])
            if "remind" in row:
                if "every" not in row["when"] or (now - at).total_seconds() <= LATE_S:
                    pc._sound()
                    await pc._tell(f"Reminder: {pc._yours(row['remind'])}.")
                continue
            if (now - at).total_seconds() > LATE_S:
                await session.emit("say", text=f"I was not running at {at:%H:%M}, so I did not do this: {row['steps'][0]}.")
                continue
            await session.emit("say", text=f"It's {at:%H:%M}: {row['steps'][0]}.")
            if session.listener is not None:
                for step in row["steps"]:
                    await session.listener.next_up(step, True)
        last = now


# ----------------------------------------------------------------- answers


_steps_in_words = lesson.in_words
_ABOUT_LEARNING = re.compile(r"\b(?:teach|taught|learn\w*|lesson|skills?|show(?:ed|n) you|explained|trick|apprendre|appris|montr[ée]|le[çc]on)\b", _I)


def notes(cfg, said: str) -> str:
    """What was taught, for an answer about it: "do you remember how to...?"."""
    rows = [r for r in load(cfg) if r.get("how") != "worked"]
    if not _ABOUT_LEARNING.search(said):
        words = set(re.findall(r"[^\W\d_]{4,}", said.casefold()))
        rows = [r for r in rows if len(words & set(re.findall(r"[^\W\d_]{4,}", r["name"].casefold()))) > 1]
    return " | ".join(f"“{r['name']}”: {_steps_in_words(r['steps'])}"[:260] for r in rows[:6])


async def answer(session, intent: Intent):
    from . import pc

    what, cfg, text = intent.keys[0], session.cfg, intent.text or ""
    if what in ("teach", "go_on"):
        if session.mode != "drive" or getattr(session, "listener", None) is None:
            return "I learn best while Listen is on in Drive mode. Turn both on, and tell me again."
        return await (lesson.go_on(session) if what == "go_on" else lesson.begin(session, text, "meant" in intent.keys))
    if what == "meaning":
        raise Meaning(text)
    if what == "none":
        return "You haven't taught me anything yet. Say “let me teach you something”, and I'll listen."
    if getattr(session, "lesson", None) is not None:
        return await lesson.answer(session, intent)
    if what == "macro":
        steps = list(intent.keys[1:])
        keep(cfg, text, steps, "said")
        return f"Okay. When you say “{text}”, I do this: {_steps_in_words(steps)}."
    if what == "stop reminding":
        gone = _reminders_about(cfg, text)
        save(cfg, [r for r in load(cfg) if r not in gone])
        return f"Okay, no more: {', '.join(pc._yours(r['remind']) for r in gone[:4])}."
    if what == "plan":
        when = json.loads(intent.keys[1])
        if when.get("every"):
            when["from"] = datetime.now().isoformat(timespec="seconds")
        if about := when.pop("remind", None):
            keep(cfg, f"Reminder {about} {spoken(when)}", [f"remind you: {pc._yours(about)}"], "hour", when=when, remind=about)
            return f"Okay, {spoken(when)} I remind you: {pc._yours(about)}. Say “stop reminding me” when you've had enough." if when.get("every") else f"Okay, {spoken(when)}: {pc._yours(about)}."
        steps = list(_parts(when.pop("say"))) or [text]
        if (off := pc.match(steps[0].casefold())) is not None and off.text in ("off", "restart"):
            if "once" not in when or len(steps) > 1:
                return "I only turn the computer off once at a time. Say for example “turn off the PC in one hour”."
            at, again = datetime.fromisoformat(when["once"]), off.text == "restart"
            raise Question(f"{'Restart' if again else 'Turn off'} the computer {spoken(when)}? Say yes or no.", [("", lambda s: pc.turn_off_at(s, at, again))])
        name = f"{steps[0]} {spoken(when)}"
        keep(cfg, name, steps, "hour", when=when)
        return f"Okay, {spoken(when)}: {_steps_in_words(steps)}. Listen has to be on then."
    if what == "setup":
        steps = await _windows_now()
        if not steps:
            return "I see no windows to remember."
        keep(cfg, text, steps, "setup")
        return f"Okay. Say “open my {text} setup” and I do this: {_steps_in_words(steps)}."
    if what == "forget":
        gone = forget(cfg, text)
        return f"I forgot “{gone}”." if gone else "I don't know that one."
    if what == "list":
        rows = load(cfg)
        if not rows:
            return "Nothing yet. Say “I'm going to teach you how to…”, or “when I say good night, close Discord and Brave”."
        return "You taught me: " + "; ".join(f"“{r['name']}”" + (f" is “{r['steps'][0]}”" if r.get("how") == "meant" else "") for r in rows[:10]) + (f" and {len(rows) - 10} more" if len(rows) > 10 else "") + "."
    raise InstantError("I did not understand that.")


async def _open_now() -> set[str]:
    """The programs that have a window, by the name Windows has for them."""
    from . import misheard, windows_tasks

    try:
        found = {windows_tasks.app_name(w) for w in await windows_tasks.windows() if windows_tasks._is_ordinary(w)}
    except InstantError:
        return set()
    return {str(misheard.app_called(n) or n).casefold() for n in found if n}


async def _windows_now() -> list[str]:
    """The programs in the windows open now, and on which workspace."""
    from . import windows_tasks

    out: list[str] = []
    seen = set()
    for w in await windows_tasks.windows():
        name = windows_tasks.app_name(w) if windows_tasks._is_ordinary(w) else None
        if not name or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        out.append(f"Open {name}")
    return out[:12]


def steps_of(cfg, name: str) -> list[str]:
    row = _closest(load(cfg), name, 0.88)
    return list(row["steps"]) if row else []


def tip(cfg, name: str) -> str:
    """What the user explained while showing it, for the planner."""
    row = _closest(load(cfg), name, 0.88)
    return str((row or {}).get("said") or "")
