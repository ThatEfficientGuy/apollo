"""Nothing false is told as done.

"I have fixed the script", said a small model that had fixed nothing, and told
the same story five times, also as the answer to "close Godot" (the user's
test, 2026-12-23). What it writes is only words. What was really done is known
by the program: every result it reports itself is kept here, and a sentence
that claims something is held against that before the user hears it.

`said(...)` keeps what Apollo told (recollect.replied calls it), `false(...)`
finds the sentence that is not true, `asked(...)` answers "did you ...?" from
what was done, without a model."""

from __future__ import annotations

import re
import time
from collections import deque
from dataclasses import dataclass

from ..instant import Intent

_I = re.IGNORECASE
KEEP_S = 3600.0


@dataclass
class Deed:
    at: float
    request: str
    note: str
    ok: bool


_deeds: deque[Deed] = deque(maxlen=150)
_words: deque[tuple[float, str, str]] = deque(maxlen=40)  # (when, request, what was only said)

FAILED = re.compile(
    r"^(?:I (?:could(?:n't| not)|can(?:'t|not)|did(?:n't| not)|tried|don't (?:see|find|have|know)|see no|find no|lost)\b|There is no\b|That (?:has no|took too long)|Nothing was done|It did not work|not finished|Task (?:stopped|exceeded)|Stopped after)|did not run\b|but nothing (?:on the screen )?changed|not sure what you want"
    r"|^Je (?:n'(?:ai pas|arrive)|ne (?:vois|trouve|sais|peux)\b)",
    _I,
)


def forget() -> None:
    _deeds.clear()
    _words.clear()


def said(session, text: str, only_words: bool | None = False) -> None:
    """`only_words`: written by the model, nothing was done for it. None: an
    answer about a page or about himself, which is neither."""
    from . import recollect

    text = " ".join(str(text).split())[:400]
    if only_words is None or not text or text.startswith(recollect.SEEN):
        return
    request = recollect.last_request(session) if recollect._kept(session) else ""
    if only_words:
        _words.append((time.monotonic(), request, text))
    else:
        _deeds.append(Deed(time.monotonic(), request, recollect.plainly(text).removeprefix("Done: "), not FAILED.search(text)))


def deeds(within: float = KEEP_S) -> list[Deed]:
    return [d for d in _deeds if time.monotonic() - d.at < within]


def only_said(text: str) -> bool:
    text = " ".join(text.split())[:400]
    return any(t == text for _, _, t in _words)


# ------------------------------------------------------------- what is claimed

# The same act by its other names. The first is the one that is used to compare.
_ACTS = (
    ("open", "opened", "launch", "launched", "start", "started", "ouvrir", "ouvre", "ouvert", "lancer", "lance", "lancé", "démarré"),
    ("close", "closed", "quit", "shut", "fermer", "ferme", "fermé", "quitté"),
    ("fix", "fixed", "repair", "repaired", "correct", "corrected", "resolve", "resolved", "solve", "solved", "corriger", "corrigé", "corrige", "réparer", "réparé", "répare", "résolu"),
    ("change", "changed", "edit", "edited", "modify", "modified", "adjust", "adjusted", "update", "updated", "replace", "replaced", "rewrite", "rewrote", "rewritten", "improve", "improved", "set", "convert", "converted", "translate", "translated", "changer", "changé", "change", "modifié", "remplacé", "traduit", "réécrit", "amélioré"),
    ("move", "moved", "shift", "shifted", "drag", "dragged", "déplacer", "déplacé", "déplace", "bougé"),
    ("make", "made", "create", "created", "add", "added", "build", "built", "draw", "drew", "drawn", "paint", "painted", "put", "insert", "inserted", "generate", "generated", "créer", "créé", "crée", "ajouter", "ajouté", "ajoute", "dessiné", "mis", "fabriqué"),
    ("write", "wrote", "written", "type", "typed", "draft", "drafted", "écrire", "écrit", "écris", "tapé", "rédigé"),
    ("delete", "deleted", "remove", "removed", "erase", "erased", "clear", "cleared", "supprimer", "supprimé", "supprime", "effacé", "enlevé", "retiré"),
    ("send", "sent", "post", "posted", "envoyer", "envoyé", "envoie", "publié"),
    ("save", "saved", "export", "exported", "enregistrer", "enregistré", "enregistre", "sauvegardé"),
    ("click", "clicked", "press", "pressed", "select", "selected", "choose", "chose", "cliquer", "cliqué", "clique", "appuyé", "sélectionné"),
    ("play", "played", "jouer", "joué", "joue"),
    ("pause", "paused", "stop", "stopped", "mute", "muted", "arrêté", "coupé"),
    ("install", "installed", "download", "downloaded", "installer", "installé", "téléchargé"),
    ("search", "searched", "chercher", "cherché", "recherché"),
    ("copy", "copied", "duplicate", "duplicated", "paste", "pasted", "copier", "copié", "collé"),
    ("learn", "learned", "learnt", "apprendre", "appris"),
    ("turn", "turned", "switch", "switched", "enable", "enabled", "disable", "disabled", "activate", "activated", "configure", "configured", "activé", "désactivé"),
    ("run", "ran", "execute", "executed", "test", "tested", "exécuté", "testé"),
    ("rename", "renamed", "renommé"),
    ("minimize", "minimized", "minimise", "minimised", "maximize", "maximized", "maximise", "maximised", "réduit", "agrandi"),
    ("schedule", "scheduled", "programmed", "programmé"),
)  # fmt: skip
_ACT = {w: group[0] for group in _ACTS for w in group}
# What is told by what came of it: "The game runs." after "start the game".
_ALSO = {"run": ("open", "play"), "play": ("open", "run"), "open": ("run", "play", "turn"), "turn": ("change", "open", "pause"), "make": ("write", "copy"), "write": ("make", "change"), "change": ("make", "write", "turn", "move", "fix"), "minimize": ("move", "change"), "pause": ("turn",), "delete": ("close",)}  # fmt: skip
_NOTES = {"run": "game runs|script runs", "open": "in front|is open|focused|here (?:is|are)|playing", "close": "gone|out of the way", "delete": "gone|empty now|emptied", "pause": "volume|muted|paused", "make": "measures", "save": "saved", "copy": "clipboard"}

_PAST = "|".join(sorted((w for w in _ACT if re.search(r"(?:ed|made|rew|rewritten|built|drawn|wrote|written|sent|chose|learnt|ran|set|put|quit|shut)$", w)), key=len, reverse=True))
_FAIT = "|".join(sorted((w for w in _ACT if re.search(r"(?:é|ouvert|écrit|appris|mis|traduit|réduit|agrandi|résolu|réécrit)$", w)), key=len, reverse=True))
_BASE = "|".join(sorted((w for w in _ACT if not re.search(r"(?:ed|é)$", w)), key=len, reverse=True))
_FILL = r"(?:(?:now|just|already|also|then|successfully|finally|only|first|simply|all|bien|déjà|maintenant|juste|aussi|enfin)[ ,]+)*"

_DID = re.compile(rf"\b(?:i|we)(?:'ve| have| had| did)? {_FILL}(?P<v>{_PAST})\b(?P<rest>.*)|\bj'ai {_FILL}(?P<w>{_FAIT})\b(?P<reste>.*)", _I)
_IS = re.compile(rf"\b(?:is|are|was|were|has been|have been|'s been|it's|est|sont|a été|ont été) {_FILL}(?P<v>fixed|repaired|corrected|resolved|solved|updated|changed|rewritten|translated|deleted|removed|erased|added|created|sent|saved|renamed|moved|written|closed|corrigée?s?|réparée?s?|modifiée?s?|supprimée?s?|effacée?s?|ajoutée?s?|envoyée?s?|enregistrée?s?|fermée?s?|traduite?s?)\b(?! (?:by|in|on|from|for|with|when|par|en|dans|avec|pour)\b)", _I)
_WILL = re.compile(
    rf"\b(?:i(?:'ll| will| shall|'m going to| am going to|'m about to| am about to)|let me|let's|we(?:'ll| will)|je vais|laisse[- ]moi|on va) {_FILL}(?P<v>{_BASE}|try|look (?:into|for)|check|work on|get|take|do (?:it|that|this)|go|essayer|regarder|vérifier|faire)\b"
    r"|\b(?:i(?:'m| am)|je suis en train d[e']) ?(?:now |currently |already )*(?P<ing>fixing|repairing|opening|closing|changing|editing|updating|moving|making|creating|adding|building|drawing|writing|typing|deleting|removing|sending|saving|clicking|playing|pausing|searching|learning|translating|rewriting|working on|trying to|looking into|checking|corriger|ouvrir|fermer|changer|créer)\b",
    _I,
)
_OPEN_END = re.compile(r"\b(?:if|when(?:ever)?|once|unless|until|as soon as|next time|from now on|si|quand|dès que|la prochaine fois|tell me|say [“\"]|dis[- ]moi)\b", _I)
_NOT = re.compile(r"\b(?:not|never|cannot|no longer|nothing|pas|jamais|rien)\b|n't\b", _I)
_ABSENT = re.compile(
    r"\b(?:is|are|was|were|it's|be)(?: not|n't)(?: \w+)? (?:installed|found|present|available|there)\b|\b(?:is|are|was|were)(?: not|n't) (?:on|in) (?:your|this|the) (?:computer|pc|machine|system)\b|\b(?:could(?: not|n't)|cannot|can't|did(?: not|n't)) (?:find|locate|see) .{1,40} on (?:your|this|the) (?:computer|pc|machine|system)\b"
    r"|\bno (?:program|app|application)? ?.{0,30}(?:installed|on (?:your|this) (?:computer|pc))\b|\bn'est pas (?:installée?|sur (?:ton|votre|ce|l'ordinateur)|présente?)\b|\bne (?:trouve|vois) pas .{1,40} sur (?:ton|votre|ce|l'ordinateur)",
    _I,
)
_LITTLE = set(
    "the a an it its is are was were be to of in on at for with and or so that this these those now i you he she we they me my your his her our their can could will would should may from into by as "
    "not no yes there here again also just only then them him us do does did done have has had le la les un une des de du et est pour dans sur avec que qui ce cette ces ton ta tes mon ma mes je tu il elle".split()
)


def _things(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W_]{3,}", text.casefold()) if w not in _LITTLE and w not in _ACT}


def _verbs(text: str) -> set[str]:
    return {_ACT[w] for w in re.findall(r"[^\W\d_]+", text.casefold()) if w in _ACT}


def _match(act: str, things: set[str], d: Deed) -> bool:
    told = _verbs(d.note)
    if act not in told and not told & set(_ALSO.get(act, ())) and not (act in _NOTES and re.search(_NOTES[act], d.note, _I)):
        if act not in _verbs(d.request) or told:  # "Done." to "rename the file"
            return False
    about = _things(d.note) | _things(d.request)
    from .sight import same_word

    return not things or not about or any(a == t or same_word(a, t) >= 0.85 for a in about for t in things)


def really(act: str, about: str, notes: list[str] = (), said: str = "") -> bool:
    """Something of this kind was done, now (`notes`) or before."""
    act, things = _ACT.get(act.casefold(), act.casefold()), _things(about)
    return any(_match(act, things, d) for d in [*(Deed(0.0, said, n, True) for n in notes), *(d for d in deeds() if d.ok)])


def _sentences(text: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.!?…])\s+|\n+", text.replace("’", "'")) if p.strip()]


_QUOTED = re.compile(r"[“\"«][^”\"»]*[”\"»]")
_GIVEN = re.compile(r"\b(?:for you|your (?:message|text)|(?:here|there) is|voici)\b", _I)


def false(session, text: str, said: str, notes: list[str] = ()) -> str | None:
    """Why `text`, written by the model, may not be told to the user; None when
    nothing in it is known to be false. `notes`: what was done for this request."""
    for whole in _sentences(text):
        s = _QUOTED.sub("“…”", whole)
        if s.rstrip().endswith("?"):
            continue
        if (m := _WILL.search(s)) and not _OPEN_END.search(s) and not _NOT.search(s[: m.end()]):
            return f"“{whole.strip()[:90]}” promises something, and nothing happens after your answer. Write the line that does it, or say that you cannot."
        if (m := _DID.search(s)) and not _NOT.search(s[: m.end()]) and not re.search(r"\b(?:you (?:said|asked|told|wanted) (?:that )?|tu (?:as dit|voulais) (?:que )?)$", s[: m.start()], _I):
            verb, rest = m["v"] or m["w"], m["rest"] if m["v"] else m["reste"]
            if not really(verb, rest or s, notes, said):
                return f"“{whole.strip()[:90]}” is not true: that was not done. Do it, or say that it is not done."
        elif (m := _IS.search(s)) and not _NOT.search(s) and not really(m["v"].casefold().rstrip("s"), s, notes, said) and not _about_before(said):
            return f"“{whole.strip()[:90]}” is not true: you did not do that. Do it, or say that it is not done."
        if _ABSENT.search(s) and (name := _is_here(session, s, said)):
            return f"“{whole.strip()[:90]}” is not true: {name} is on this PC." + (f" What happened: {last.note[:120]}" if (last := next((d for d in reversed(deeds(900.0)) if not d.ok), None)) else "")
    if again(text, said):
        return "You told the same before, to something else they said. Answer this sentence: do what it asks, or say in a few words that you cannot."
    return None


def _about_before(said: str) -> bool:
    return re.search(r"\b(?:what|when|why|how|who|qu'est|pourquoi|quand|comment)\b", said, _I) is not None


def _is_here(session, sentence: str, said: str) -> str | None:
    """The program that is said to be missing, when it is on this PC."""
    from . import misheard, recollect

    before = [t for who, t in recollect.lately(session, 6, 300.0) if who == recollect.USER][-2:]
    for text in (sentence, said, *reversed(before)):
        ws = re.findall(r"[^\W_][\w'+.-]*", text)
        for n in (3, 2, 1):
            for i in range(len(ws) - n + 1):
                name = " ".join(ws[i : i + n]).strip(".")
                if len(name) > 3 and name.casefold() not in _LITTLE and (app := misheard.app_called(name)) is not None:
                    return app
    return None


_READS = re.compile(r"\W*(?:(?:okay|ok|so|and|now|please|alors|et)[\s,]+)*(?:what|who|why|how|when|where|which|is|are|do|does|read|explain|describe|summari\w*|tell me|repeat|say|qu\w*|pourquoi|comment|o[ùu]|lis|explique|d[ée]cris|r[ée]sume|dis|r[ée]p[èe]te)\b", _I)


def again(text: str, said: str) -> bool:
    """A story of his own, told once more to another sentence."""
    a = _things(text) | _verbs(text)
    if len(a) < 6 or said.rstrip().endswith("?") or _READS.match(said):
        return False
    mine = _things(said)
    for at, request, old in _words:
        if time.monotonic() - at > 900.0:
            continue
        b = _things(old) | _verbs(old)
        if b and len(a & b) >= 0.6 * min(len(a), len(b)) and len(a & b) > 4:
            theirs = _things(request)
            if not mine or not theirs or len(mine & theirs) < 0.5 * min(len(mine), len(theirs)):
                return True
    return False


# --------------------------------------------------------------- "did you ...?"

_LEAD = r"(?:(?:okay|ok|so|and|but|well|hey|apollo|wait|sorry|now|then|alors|et|mais|bon|attends)[\s,.!]+)*"
_ASKS = re.compile(
    rf"^{_LEAD}(?:(?:did|have|had) you (?:(?:already|really|actually|just|even|ever|manage to|managed to|been able to) )*(?P<v>{_BASE}|{_PAST})\b(?P<rest>.*?)"
    rf"|(?:est[- ]ce que )?(?:tu as|t'as|as[- ]tu) (?:(?:déjà|bien|vraiment|réussi à) )*(?P<w>{_FAIT}|{_BASE})\b(?P<reste>.*?))(?: (?:yet|already|for me|or not|déjà|ou pas))*[\s.?!]*$",
    _I,
)
NOT_LEARNED = "No, not yet. Tell me how it is done, or show me once, and I'll keep it."


def read(session, text: str) -> Intent | None:
    text = " ".join(text.replace("’", "'").split())
    m = _ASKS.match(text)
    if m is None or getattr(session, "asking", None) is not None or re.search(r"\bor\b(?! not)|\bwhy\b", text, _I) or len(text.split()) > 16:
        return None
    return Intent("did_you", text=text, keys=((m["v"] or m["w"]).casefold(), (m["rest"] if m["v"] else m["reste"]) or ""))


async def run(session, b, intent: Intent) -> str:
    return asked(intent)


def asked(intent: Intent) -> str:
    """From what was done, never from what was only said."""
    verb, about = intent.keys
    act, things = _ACT.get(verb, verb), _things(about)
    lately = deeds()
    for d in reversed(lately):
        if _match(act, things, d) if d.ok else act in _verbs(d.request) and (not things or things & _things(d.request)):
            note = d.note[:160].rstrip()
            return f"Yes. {note}" if d.ok else f"No. {note}" if note.startswith(("I ", "Je ")) else f"No, it did not work: {note}"
    return NOT_LEARNED if act == "learn" else "No, I haven't."
