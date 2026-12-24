"""A long idea said out loud, with pauses in it, is heard whole before
anything is done with it, and is not taken for a request.

"So I want a website for my game ... and it should be dark ... oh and it has
to work on phones" came in as five sentences, and each of them was acted on.
Said after "I'm going to say a prompt", all of it is kept until "that's it" or
"improve this prompt". Without those words a long idea is noted all the same,
and he says what he can do with it."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

_I = re.I
PAUSE_S, MESSAGE_PAUSE_S = 2.8, 1.5  # how long the next part may take to begin
SILENCE_S = 25.0  # after "I'm going to say a prompt", and then nothing more
LONG = 22  # words

_LEAD = r"(?:(?:okay|ok|so|yeah|yes|well|alright|all right|now|hey|apollo|please|um+|uh+|euh+|basically|like|actually|listen|bon|alors|donc|ouais|en fait|du coup|voil[àa])[\s,.…]+)*"
_WHAT = r"(?P<what>prompts?|messages?|e?-?mails?|letters?|ideas?|notes?|texts?|speech|something(?: long)?|long (?:text|message|prompt|sentence|thing)|lettres?|id[ée]es?|textes?|courriels?|quelque chose(?: de long)?|un truc(?: long)?)"
_BEGINS = re.compile(
    rf"^{_LEAD}(?:(?:i'm (?:going to|gonna|about to)|i am (?:going to|about to)|i will|i'll|i want to|i need to|let me|i would like to|i'd like to) (?:now )?(?:say|tell(?: you)?|give(?: you)?|dictate(?: you)?|speak|read(?: you)?|explain(?: you| to you)?|describe) (?:you )?(?:to you )?(?:a|an|my|the|some|out loud)? ?(?:(?:big|long|quick|new|little|rough|messy) )*{_WHAT}(?: (?:for|to) [\w ]{{2,20}}?)?"
    rf"|(?:here(?:'s| is| comes)|this is) (?:a|my|the) (?:(?:long|new|rough|messy) )*(?P<what2>prompt|idea|message)|(?:take|make|write down) (?:a |some )?(?P<what3>notes?)(?: of (?:this|that|what i say))?|note (?:this|that)(?: down)?|(?:start|begin) (?:noting|taking notes|the prompt|a prompt|listening to my (?:prompt|idea))|listen (?:carefully|well|to (?:this|my) (?P<what4>prompt|idea|message))"
    rf"|(?:je vais|je veux|j'aimerais|laisse[- ]moi) (?:te |t'|vous )?(?:dire|donner|dicter|lire|expliquer|d[ée]crire) (?:un|une|mon|ma|des|le|la)? ?(?:(?:long|longue|nouveau|nouvelle|petit|petite|gros) )*(?P<what5>prompts?|messages?|mails?|id[ée]es?|notes?|textes?|lettres?|truc|quelque chose)(?: pour [\w ]{{2,20}}?)?|(?:voici|voil[àa]) (?:mon|un|le) (?P<what6>prompt|message)|(?:prends?|prenez) (?:des |une )?(?P<what7>notes?)|note (?:[çc]a|ceci)|[ée]coute bien)"
    r"(?=[\s.,:;!?…]|$)[\s.,:;!…-]*(?P<rest>.*)$",
    _I | re.S,
)
_ENDS = re.compile(
    r"(?:^|(?<=[\s.,;!?…]))(?:(?:okay|ok|so|and|alright|there|well|bon|et|voil[àa])[\s,.]+)*(?:that(?:'s| is| was) (?:it|all|everything|the (?:end|prompt|message|idea|whole (?:prompt|message|idea|thing)))(?: (?:for now|i think|i wanted to say|the prompt|i have))?|(?:i'm|i am) (?:done|finished)(?: (?:now|talking|with (?:it|that|the prompt)))?|(?:end|stop) (?:of (?:the )?)?(?:the )?(?:prompt|message|note|notes|idea|noting|recording)|(?:(?<=[.!?…] )|(?<![\s\S]))(?:finished|done|the end)|c'est (?:tout|bon|fini)|j'ai (?:fini|termin[ée])|fin (?:du|de la|de l') ?(?:prompt|message|note|id[ée]e)|voil[àa])[\s.!…]*$",
    _I,
)
_DROPS = re.compile(rf"^{_LEAD}(?:stop|cancel|forget (?:it|that|about it|everything)|never ?mind|drop it|delete (?:it|that)|annule|oublie(?: [çc]a)?|laisse tomber|arr[êe]te)[\s.!]*$", _I)

# How an idea begins, when nothing announced it.
_PC = r"(?:click|double|scroll|open|close|go|play|pause|stop|minimi[sz]e|maximi[sz]e|search|look|type|press|switch|move|put|turn|set|mute|unmute|launch|start|show|select|find|read|take|focus|resume|skip|clique|ouvre|ferme|va|mets|joue|cherche|lance|appuie|monte|baisse|passe|montre|lis)"
_OPENS = re.compile(
    rf"^{_LEAD}(?:i (?:want|need|would like|wanna|would love)(?! (?:to (?:{_PC}|see|hear|watch|listen|know|talk|sleep|eat)|you to (?:{_PC}|tell|explain|answer|say|know|be quiet|wait)|it|that|this)\b)|i'd (?:like|love)(?! (?:to (?:{_PC}|see|hear|watch|know)|you to {_PC})\b)|what i (?:want|need) is|i(?:'ve| have) (?:this|an?|got (?:this|an?)) (?!question|look)|(?:the|my) (?:idea|plan|goal|project|prompt|problem|concept|website|game|app) (?:is|would be|should)|i was thinking|imagine|picture this|i'm (?:making|building|creating|working on|trying to (?:make|build|create|write|do))|(?:make|create|build|design|code|program|develop|generate|act as|you are|you're) (?:me )?(?:an?|the|my|one) "
    r"|(?:je (?:veux|voudrais|souhaite)|j'aimerais|il me faut|j'ai besoin)(?! (?:que tu )?(?:cliques?|ouvres?|fermes?|ailles?|mettes?|joues?|cherches?|lances?|ouvrir|fermer|aller|voir|savoir|[çc]a)\b)|(?:l'|mon |ma )(?:id[ée]e|projet|plan|but|probl[èe]me) (?:c'est|est)|j'ai (?:un|une) (?:id[ée]e|projet|jeu|site|probl[èe]me)|imagine|(?:fais|cr[ée]e|code|d[ée]veloppe|g[ée]n[èe]re)[- ]moi (?:un|une) )",
    _I,
)
_FOR_AN_AI = re.compile(r"\b(?:claude|chat ?gpt|gpt|hermes|codex|gemini|copilot|midjourney|an? (?:ai|llm)|une ia|prompts?)\b", _I)
_WISHES = re.compile(r"\b(?:it (?:should|must|has to|needs to|can(?:not|'t)?|will)|there (?:should|must|has to|needs to) be|should (?:be|have|look|work)|must (?:be|have|not)|make sure|don't (?:use|make|add|touch|change|rewrite)|people can|users? can|the (?:user|player)s?|[çc]a (?:doit|devrait)|il (?:faut|faudrait|doit|devrait)|n'utilise pas|ne (?:touche|change) pas)\b", _I)
_ORDER = re.compile(rf"(?:^|[.!?;]\s+|\b(?:i (?:want|need) you to|can you|could you|je veux que tu|tu peux)\s+){_LEAD}(?:please )?{_PC}\b", _I)


@dataclass
class Notes:
    kind: str  # "prompt", "message" or ""
    parts: list[str] = field(default_factory=list)
    at: float = field(default_factory=time.monotonic)

    def text(self) -> str:
        return joined(self.parts)

    def words(self) -> int:
        return len(self.text().split())


def joined(parts: list[str]) -> str:
    out = ""
    for part in (p.strip() for p in parts):
        if not part:
            continue
        if out and out[-1] not in ".!?…,;:":
            out += "." if part[:1].isupper() else ""
        out = f"{out} {part}" if out else part
    return out


def _kind(what: str) -> str:
    what = (what or "").casefold()
    if "prompt" in what:
        return "prompt"
    return "message" if re.search(r"message|mail|letter|lettre|courriel", what) else ""


def begins(said: str) -> tuple[str, str] | None:
    """("prompt", what came after it) of "I'm going to say a prompt"."""
    m = _BEGINS.match(" ".join(said.replace("’", "'").split()))
    if m is None:
        return None
    what = next((v for k, v in m.groupdict().items() if k.startswith("what") and v), "")
    rest = m["rest"].strip()
    if rest and re.match(r"(?:to|for|that|about|and|pour|que|[àa]) ", rest, _I) and _kind(what) == "message":
        return None  # "I want to tell a message to Sarah that ...": the message itself (drafts.py)
    return _kind(what or ("prompt" if re.search(r"\bprompt\b", m[0][: m.start("rest")], _I) else "")), rest


def ends(said: str) -> str | None:
    """What stands before "that's it"; None when it goes on."""
    said = " ".join(said.replace("’", "'").split())
    m = _ENDS.search(said)
    return said[: m.start()].strip(" ,") if m else None


def drops(said: str) -> bool:
    return bool(_DROPS.match(" ".join(said.replace("’", "'").split())))


def opens(said: str) -> float:
    """How long to wait for more of it: an idea seldom comes in one breath.
    0 for what may be done at once."""
    from . import drafts

    said = " ".join(said.replace("’", "'").split())
    if drafts.improves(drafts.sentences(said)[-1] if drafts.sentences(said) else said):
        return 0.0
    if drafts.idea(said) is not None:
        return MESSAGE_PAUSE_S
    if len(said.split()) >= 5 and _OPENS.match(said) and not _ORDER.search(said):
        return PAUSE_S
    return 0.0


def is_idea(said: str) -> bool:
    """Long, and about something to be made or thought through, not about
    this screen: nothing to do now."""
    said = " ".join(said.replace("’", "'").split())
    if len(said.split()) < LONG or said.endswith("?") and len(said.split()) < 2 * LONG or _ORDER.match(said):
        return False
    points = 2 * bool(_OPENS.match(said)) + 2 * bool(_FOR_AN_AI.search(said)) + min(3, len(_WISHES.findall(said))) + (len(said.split()) >= 2 * LONG) - 2 * len(_ORDER.findall(said))
    return points >= 3


# ------------------------------------------------------- what was noted last

_noted: list[tuple[float, str]] = []

_AS_MESSAGE = re.compile(
    rf"^{_LEAD}(?:(?:can|could) you )?(?:(?:write|make|turn|put|rewrite|transform|change|send|type) (?:it|this|that|all (?:of )?(?:this|that|it)|what i (?:just )?said) (?:as|into|in|to|down as|like) (?:a |an |one )?(?:(?:good|nice|proper|clean|real|well written) )*(?:message|e?-?mail|text|post|letter|note|the (?:text ?)?box|the chat)|write (?:it|this|that)(?: down)?(?: (?:properly|nicely|here|for me|in the (?:text ?)?box|in the chat))?|make (?:a|the) (?:message|mail|text) (?:out )?(?:of|from|with) (?:it|this|that)"
    r"|(?:[ée]cris|mets|fais)[- ](?:le|la|[çc]a|en|tout [çc]a) ?(?:en|dans un|comme un|dans le)? ?(?:message|mail|texte|chat|champ|propre)?|fais[- ]en un (?:message|mail|texte))[\s.!]*$",
    _I,
)
_GO_AHEAD = re.compile(rf"^{_LEAD}(?:(?:just )?do (?:it|that|this)(?: (?:now|for me|yourself|please))*|go ahead|it(?:'s| is) for you|that(?:'s| was| is) for you|i was talking to you|i want you to do it|(?:fais[- ]le|vas[- ]y|c'est pour toi|c'[ée]tait pour toi))[\s.!]*$", _I)


def note(text: str) -> None:
    _noted[:] = [(time.monotonic(), text)]


def noted(within: float = 600.0) -> str:
    return _noted[0][1] if _noted and time.monotonic() - _noted[0][0] < within else ""


def forget() -> None:
    _noted.clear()


def as_message(said: str) -> bool:
    return bool(_AS_MESSAGE.match(" ".join(said.replace("’", "'").split())))


def go_ahead(said: str) -> bool:
    return bool(_GO_AHEAD.match(" ".join(said.replace("’", "'").split())))


def told(text: str, kind: str = "") -> str:
    """What he says when he has it all."""
    from .drafts import is_french

    n = len(text.split())
    if is_french(text):
        return f"C'est noté, {n} mots. Dis « améliore ce prompt », « écris-le en message », ou continue."
    return f"I noted all of it, {n} words. Say “improve this prompt”, “write it as a message”, or just go on."


_MORE = re.compile(rf"^{_LEAD}(?:(?:and|also|oh|plus|but|then|or|another thing|one more thing|wait|no wait|et|aussi|oh|mais|puis|ou)\b[\s,]*)+", _I)


def continues(said: str) -> bool:
    """"Oh, and it should have music" goes on with what was just noted."""
    said = " ".join(said.replace("’", "'").split())
    if len(said.split()) < 4 or said.endswith("?") or _ORDER.search(said):
        return False
    return bool(_WISHES.search(said) or _MORE.match(said) and len(said.split()) >= 5)


def read(session, said: str):
    """The request as something to keep, for the session; None otherwise."""
    from . import drafts
    from ..instant import Intent

    if drafts.improves(said) or drafts.idea(said) is not None or drafts.change(said):
        return None
    before = noted(90.0)
    if is_idea(said) or before and continues(said):
        return Intent("noted", text=joined([before, said]) if before and continues(said) else said)
    return None
