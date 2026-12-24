"""A question Freefall asks in words, and the reply to it (typed or spoken).

Used when a request is clear enough to guess but not to act on. The next
request answers it: yes, no, a number or some words of a choice. Anything else
drops the question and counts as a new request, so a question never traps the
user. It lapses after WAIT_S: a late "yes" must not close something."""

from __future__ import annotations

import re
import time
from typing import Awaitable, Callable

WAIT_S = 30.0
_YES = re.compile(
    r"(?:(?:yes|yeah|yep|yup|sure|ok|okay|correct|exactly|right|please|do it|do that|go ahead|go for it|that's right"
    r"|that one|it is|i did|close it|thanks|thank you|oui|ouais|vas y|vas-y|d'accord|c'est ça|exact|ferme la|ferme-la)\s*)+"
)
_NO = re.compile(
    r"(?:(?:no|nope|nah|non|don't|do not|dont|cancel|never mind|nevermind|leave it|leave them|not that|not that one"
    r"|none|neither|thanks|thank you|laisse|annule|pas ça|aucun|aucune|close it|do it|do that)\s*)+"
)
_ALL = re.compile(r"(?:yes )?(?:all|all of them|both|both of them|every one|everything|close (?:them )?all|toutes?|tous|les deux)")
_ORDER = [
    {"1", "one", "won", "first", "un", "une", "premier", "première"},
    {"2", "two", "to", "too", "second", "deux", "deuxième"},
    {"3", "three", "tree", "third", "trois", "troisième"},
    {"4", "four", "for", "fourth", "quatre", "quatrième"},
    {"5", "five", "fifth", "cinq", "cinquième"},
    {"6", "six", "sixth", "sixième"},
]
_AROUND = re.compile(r"\b(?:the|number|window|one|please|close|yes|called|with|le|la|numéro|ferme)\b")


def _plain(text: str) -> str:
    text = re.sub(r"[^\w'\- ]", " ", text.casefold().replace("’", "'"))
    return " ".join(text.split())


def is_no(text: str) -> bool:
    words = _plain(text)
    return bool(_NO.fullmatch(words)) and not re.fullmatch(r"(?:(?:close it|do it|do that|thanks|thank you)\s*)+", words)


class Question(Exception):
    """`choices` is a list of (label, action); a yes-or-no question has one
    choice with no label. `every` is what "all of them" does. An action is a
    function of the session that hears the answer, to await, or a request (str)
    to start as if just said."""

    def __init__(self, text: str, choices: list[tuple[str, Callable[..., Awaitable[str]] | str]], every=None):
        super().__init__(text)
        self.text = text
        self.choices = choices
        self.every = every
        self.then: list[str] = []  # what was asked with it, to do once this is answered
        self.heard = ""  # an app name as it was heard: a yes teaches it (misheard.py)
        self.asked = time.monotonic()

    @property
    def lapsed(self) -> bool:
        return time.monotonic() - self.asked > WAIT_S

    def answer(self, text: str) -> Callable[..., Awaitable[str]] | str | bool | None:
        """The chosen action, False for no, or None when `text` is not an answer."""
        words = _plain(text)
        if not words or len(words) > 80:
            return None
        if is_no(text):
            return False
        if len(self.choices) == 1:
            return self.choices[0][1] if _YES.fullmatch(words) else None
        if self.every is not None and _ALL.fullmatch(words):
            return self.every
        for part in ({words}, set(_AROUND.sub(" ", words).split())):
            if len(part) == 1:
                word = next(iter(part))
                for order, (_, action) in zip(_ORDER, self.choices):
                    if word in order:
                        return action
        said = set(_AROUND.sub(" ", words).split())
        fits = [action for label, action in self.choices if said and said <= set(_plain(label).split())]
        return fits[0] if len(fits) == 1 else None


class Half(Question):
    """"Open" ... "Dead Night Live": a pause cut the request in two (user
    report). What comes next is the rest of it."""

    _VERBS = re.compile(
        r"\W*(?:(?:please|okay|ok|so|now|and|can you|could you)[\s,]+)*(open|close|launch|search for|look for|look up|go to|switch to|type|write|minimi[sz]e|maximi[sz]e"
        r"|ouvre|ferme|lance|cherche|va sur|[ée]cris)\s*(?:up|the|my|le|la|les|l')?[\s.…,!?-]*",
        re.I,
    )
    _NEW = re.compile(r"(?:open|close|launch|start|play|click|go|switch|search|find|show|type|write|stop|what|who|how|ouvre|ferme|lance|joue|va|cherche|quel\w*|qui)\b", re.I)

    def __init__(self, verb: str):
        self.verb = verb.capitalize()
        french = re.match(r"ouvre|ferme|lance|cherche|va |[ée]cris", verb, re.I)
        what = {"go to": "Go where?", "switch to": "Switch to what?", "va sur": "Sur quoi ?"}.get(verb.lower())
        super().__init__(what or f"{self.verb} {'quoi ?' if french else 'what?'}", [])

    # "Open the converse...": which one was still to come.
    _WHICH = re.compile(
        r"\W*(?:(?:please|okay|ok|so|now|and|can you|could you)[\s,]+)*(open|go (?:in|to|on|into)|show me|ouvre|va (?:dans|sur))\s+(?:up )?(?:the|a|my|this|that|la|le|une?) "
        r"(?:(?P<talk>conversations?|converse|conversion|convos?|convoy|discussion)|(?P<channel>channel|salon)|(?P<server>server|serveur))(?: (?:called|named|with|in|on|appel[ée]e?))?[\s.…,!?-]*",
        re.I,
    )

    @classmethod
    def of(cls, text: str) -> Half | None:
        if m := cls._WHICH.fullmatch(text):
            kind = "conversation" if m["talk"] else "channel" if m["channel"] else "server"
            half = cls(f"{m[1]} the {kind} called")
            half.text = f"Which {kind}?"
            return half
        m = cls._VERBS.fullmatch(text)
        return cls(m[1]) if m else None

    @property
    def lapsed(self) -> bool:
        return time.monotonic() - self.asked > 12

    def answer(self, text: str):
        said = " ".join(text.split()).strip(" ,.!?…")
        if is_no(text):
            return False
        if not said or len(said.split()) > 7 or self._NEW.match(said) or Half.of(text):
            return None  # a request of its own
        return f"{self.verb} {said}"


class About(Question):
    """"Can you draft a text?": the next sentence says what about."""

    def __init__(self, what: str):
        self.what = what
        super().__init__("What should it say? Give me the idea and I'll write it.", [])

    @property
    def lapsed(self) -> bool:
        return time.monotonic() - self.asked > 60

    def answer(self, text: str):
        said = " ".join(text.split()).strip()
        if is_no(text):
            return False
        if len(said.split()) < 2 or Half._NEW.match(said) or Half.of(text):
            return None
        return f"Write {self.what} about this: {said}"


class Confirm:
    """The safety check's question about one action, open on the screen: a yes
    or no said aloud answers it too. Only plain words for it: "okay", "right"
    and "thanks" are said to anybody."""

    _YES = re.compile(
        r"(?:(?:yes|yeah|yep|yup|oui|ouais|go ahead|go for it|do it|confirm|i confirm|i'm sure|send it|press it|click it|vas[- ]y|fais[- ]le|je confirme|d'accord"
        r"|please|freefall|apollo|s'il te pla[iî]t)\s*)+"
    )
    _ONLY_POLITE = re.compile(r"(?:(?:please|freefall|apollo|s'il te pla[iî]t|d'accord)\s*)+")

    def __init__(self, confirm_id: str):
        self.id = confirm_id

    def answer(self, text: str) -> bool | None:
        words = _plain(text)
        if not words or len(words) > 80:
            return None
        if is_no(text) or re.match(r"(?:no|nope|nah|non|wait|don't|do not|cancel|annule|attends)\b", words):
            return False
        return True if self._YES.fullmatch(words) and not self._ONLY_POLITE.fullmatch(words) else None


_UNSAVED = (  # (what the button is called, what the user may say)
    (
        r"(?:do(?:n't| not) save|discard(?: changes)?|ne pas enregistrer)",
        r"(?:no,? |just )?(?:do(?:n't| not) save(?: it| them| the changes| anything)?|discard(?: it| them| the changes)?|without saving"
        r"|close (?:it )?without saving|throw (?:it|them) away|(?:ne (?:l'|le |la )?)?(?:enregistre|sauvegarde) pas|ne pas enregistrer|sans enregistrer)",
    ),
    (
        r"(?:save(?: all)?|enregistrer)",
        r"(?:yes,? )?(?:please )?(?:save(?: it| them| the changes| the file| all| first| and close(?: it)?)?|enregistrer?(?:[- ]le)?|sauvegarde(?:[- ]le)?)(?: please)?",
    ),
    (r"(?:cancel|annuler)", r"(?:cancel|keep it open|leave it(?: open)?|go back|annuler?|laisse(?: ouvert)?)"),
)


class Unsaved(Question):
    """A program asked to close shows its own "Save changes?". Only the user
    answers that; a plain "no" keeps the program open and loses nothing."""

    @classmethod
    def shown(cls, app: str, buttons: list[str]) -> Unsaved | None:
        found = [next((b for b in buttons if re.fullmatch(named, _plain(b))), None) for named, _ in _UNSAVED]
        if None in found:
            return None
        return cls(f"{app} has changes that are not saved. Say save, don't save, or cancel.", [(b, f"press {b}") for b in found])

    def answer(self, text: str):
        words = _plain(text)
        if re.fullmatch(r"(?:don't|do not) (?:say|see|shave|safe)(?: that| it| this)?", words):
            # "Don't save", as it was heard (user report). It loses what was
            # written, so it is asked once more.
            async def sure(_):
                raise Question("Do you want to close it without saving? Say yes or no.", [("", self.choices[0][1])])

            return sure
        for (_, said), (_, action) in zip(_UNSAVED, self.choices):
            if re.fullmatch(said, words):
                return action
        return self.choices[2][1] if is_no(text) else None
