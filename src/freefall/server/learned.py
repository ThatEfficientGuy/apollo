"""What Apollo worked out by itself, kept as a skill.

A request it had to look at the screen for, step by step, is kept with the
steps that worked (taught.py, how "worked"): the next time they run at once,
found again by the name of each button. They go through the same checks as
spoken requests, so what asks first asks again. A skill that no longer works,
or that the user says was wrong, is dropped.

Only what can be found again is kept: buttons with a name, keys, programs.
Words are kept only when the user said them: never the screen's, never the
model's."""

from __future__ import annotations

import os
import re

from ..commands import MUTATING, element_name, element_role
from ..instant import Intent
from ..redact import redact
from . import cues
from .questions import Question

HOW = "worked"
MOST = 12  # a longer way is worked out anew: too much can have changed
# What it means depends on the moment.
_MOMENT = re.compile(
    r"\b(?:it|this|that|these|those|here|there|them|one|other|same|again|next|previous|last|first|second|third|current|selected|today|tomorrow|yesterday|now|[çc]a|cela|ici|celui|celle|autre|premier|derni[èe]re?|suivant)\b"
    r"|\b(?:write|draft|compose|reply|answer|message|text|tell|summari[sz]e|translate|explain|[ée]cris|r[ée]ponds)\b|[\"“”]",
    re.I,
)


# A question has an answer, which changes: not a way to do something.
_QUESTION = re.compile(
    r"^\W*(?:(?:okay|ok|so|and|hey|apollo|alright|et|alors)[\s,]+)*(?:wh(?:at|ich|o|ose|en|ere|y)\b|how (?:many|much|long|old|far|is|are|do|does|did)\b|(?:is|are|was|were|does|did|has) (?:it|the|there|my|this|that|any|you|i|he|she|they|we)\b|(?:do|have) (?:you|i|we|they)\b"
    r"|(?:qu(?:el|elle|els|elles|i|and|oi)|o[ùu]|pourquoi|combien|comment|est-ce que?)\b|qu'est-ce)",
    re.I,
)


def worth(request: str) -> bool:
    words = request.split()
    if _QUESTION.match(request.replace("’", "'")):
        return False
    return 2 <= len(words) <= 14 and not _MOMENT.search(request) and not cues.RISKY.search(request) and redact(request) == request


class Watch:
    """Takes the place of routines.Recording while the planner works."""

    def __init__(self, request: str):
        self.request = request
        self.steps: list[str] = []
        self.eligible = worth(request)

    def _heard(self, words: str) -> bool:
        said = lambda t: " ".join(re.findall(r"\w+", t.casefold()))  # noqa: E731
        return bool(said(words)) and f" {said(words)} " in f" {said(self.request)} "

    def acknowledge(self, cmd, hit: dict | None = None) -> None:
        if not self.eligible or cmd.verb not in MUTATING:
            return
        line, el = None, hit or getattr(cmd, "element", None)
        verb, args = cmd.verb, cmd.args
        name = " ".join(element_name(el).split()) if el else ""
        nameable = 0 < len(name) <= 60 and name.isprintable() and '"' not in name and redact(name) == name and not re.search(r"\d{4}", name)
        if verb == "scroll":
            return  # finding it again scrolls by itself, or the screen is looked at
        if verb in ("click", "double", "el_press") and nameable and args.get("button", "left") == "left" and element_role(el) not in ("text", "document"):
            line = {1: "Click", 2: "Double click"}.get(2 if verb == "double" else args.get("count", 1))
            line = line and f'{line} "{name}"'
        elif verb == "press":
            keys = cmd.raw.split(" ", 1)[-1].replace(" ", "").strip('"').lower()
            line = f"Press {keys}" if re.fullmatch(r"[a-z0-9+]{1,30}", keys) else None
        elif verb in ("type", "el_type") and self._heard(str(args.get("text") or "")):
            line = f'Type "{args["text"]}"' if '"' not in args["text"] else None
        elif verb == "open" and (what := str(args.get("text") or "").strip()):
            line = f"Open {what}" if len(what) <= 80 and what.isprintable() and "?" not in what else None
        if line is None or len(self.steps) >= MOST:
            self.eligible = False  # never a part of the way
            return
        self.steps.append(line)

    def candidate(self, status: str):
        return None  # nothing for the app's own routines


def save(session, watch, result) -> bool:
    """Keep the way that worked. True when it is new."""
    from . import taught

    if not isinstance(watch, Watch) or not watch.eligible or not watch.steps or result.status != "done":
        return False
    if getattr(session, "remembers", None) is False or os.getenv("FREEFALL_APP_LEARNING") == "false":
        return False
    rows = taught.load(session.cfg)
    if (known := taught.find(session.cfg, watch.request)) is not None and known.get("how") != HOW:
        return False  # the user's own way stays
    own = [r for r in rows if r.get("how") == HOW]
    if len(rows) >= taught.MOST:
        if not own:
            return False
        taught.save(session.cfg, [r for r in rows if r is not own[-1]])  # the oldest of its own makes room
    taught.keep(session.cfg, watch.request.strip(" .!?"), watch.steps, HOW)
    return True


def is_own(cfg, name: str) -> bool:
    from . import taught

    return any(r["name"] == name and r.get("how") == HOW for r in taught.load(cfg))


def drop(cfg, name: str) -> None:
    from . import taught

    rows = taught.load(cfg)
    if len(kept := [r for r in rows if not (r["name"] == name and r.get("how") == HOW)]) < len(rows):
        taught.save(cfg, kept)


LEARNED = (
    "Got it, and I'll remember how. Next time will be quicker.",
    "I worked that one out by myself. Next time it goes faster.",
    "New skill learned. Ask me again and watch how quick I am.",
)
_WRONG = re.compile(
    r"^\W*(?:(?:no|nope|non)\b(?!.*\b(?:problem|worries)\b)|(?:that'?s|that is|it'?s|this is) (?:wrong|not (?:it|that|right|what))|not (?:that|what i)|wrong\b|undo\b|you did (?:it|that) wrong|forget (?:that|how you did that)|c'est pas [çc]a|annule)",
    re.I,
)


def was_wrong(text: str) -> bool:
    return bool(_WRONG.search(text.replace("’", "'")))


def stuck(session, request: str, result) -> Question | None:
    """It tried and could not: the user may show it, and then it knows."""
    if result.status not in ("stuck", "unverified", "max_turns") or getattr(result, "failed_model", "") or session.mode != "drive":
        return None
    if session.listener is None or session.question is not None or session.stopping or not worth(request):
        return None
    name = re.sub(r"^(?:(?:please|can you|could you|i want you to|go ahead and|okay|ok|now)[\s,]+)*", "", request.strip(" .!?"), flags=re.I)[:80]

    async def teach(s):
        from . import taught

        return await taught.answer(s, Intent("taught", text=name, keys=("teach",)))

    return Question("I tried, but I'm stuck on this one. Do you want to show me how? Say yes or no.", [("", teach)])
