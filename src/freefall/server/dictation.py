"""Dictation: "write what I say", and everything said from then on is written
where the cursor is, until "stop writing".

Punctuation can be spoken ("comma", "new line", "à la ligne"), and what was
written can be changed by voice: "delete the last sentence", "replace Monday
with Tuesday", "undo". Only his own text is ever touched, from its end: the
letters after the place that changes are taken back and written again, which
works in every program that takes letters."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field

from ..commands import element_name, element_role, quote
from ..instant import InstantError, Intent

_I = re.I
QUIET_S = 150.0  # nothing said for so long: he stops by himself
MOST_BACK = 900  # letters taken back at most

_LEAD = r"(?:(?:okay|ok|so|yeah|yes|well|alright|all right|now|hey|apollo|please|um+|uh+|euh+|can you|could you|i want you to|i'd like you to|start to|bon|alors|donc|maintenant|tu peux|peux[- ]tu|je veux que tu)[\s,.…]+)*"
_END = r"(?:[\s,]+(?:please|now|for me|here|from now on|as i (?:speak|talk|say it)|s'il te pla[iî]t|stp|maintenant|ici))*[\s.!?…]*"
_WHERE = r"(?:\s+(?:in|into|to|on|inside|dans|sur)\s+(?:(?:the|a|my|this|a new|le|la|mon|ce|un|un nouveau)\s+)?(?P<app>[\w+' .-]{2,30}?))?"
_STARTS = re.compile(
    rf"^{_LEAD}(?:(?:write|type|put|take)(?: down)?(?: exactly)? (?:everything |all |exactly |only )?(?:what(?:ever)? i(?:'m| am)?(?: going to| gonna| about to)?|everything i(?:'m| am)?(?: going to)?|the words i|as i) (?:say|saying|tell you|dictate|dictating|speak|talk)"
    rf"|(?:start|begin|turn on|enable|open|go (?:in|into|to)|switch to)(?: the| a)? ?(?:dictation|dictating|dictate|typing mode|writing mode)(?: mode)?|(?:start|begin) (?:writing|typing)(?: what i (?:say|dictate))?|take (?:a )?dictation|dictation(?: mode)?(?: on)?|let me dictate(?: (?:it|something|a text|a message))?|i(?:'ll| will| want to|'m going to| am going to|'d like to) dictate(?: (?:it|something|a text|a message|to you))?"
    rf"|[ée]cri(?:s|re|vez|t)(?: exactement)? (?:tout )?ce que je (?:te )?(?:dis|dicte|vais dire|raconte)|(?:commence|lance|active|d[ée]marre|passe en|mode)(?: la| le| en)? ?(?:dict[ée]e|mode dict[ée]e|dicter)|commence [àa] [ée]crire|(?:mode )?dict[ée]e|je (?:vais|veux) (?:te )?dicter(?: (?:quelque chose|un texte|un message))?|tape ce que je dis){_WHERE}{_END}$",
    _I,
)
_STOPS = re.compile(
    rf"^{_LEAD}(?:(?:stop|end|finish|quit|exit|turn off|leave)(?: the| with the)? (?:writing|typing|dictation|dictating|taking dictation|writing mode|dictation mode)(?: (?:what i say|now|it|mode))?|(?:don't|do not|no longer) write (?:any ?more|any more of this|what i say(?: any ?more)?|this)|dictation off|that(?:'s| is) (?:it|all)(?: for (?:now|the text|the dictation))?|(?:i'm|i am) (?:done|finished)(?: (?:writing|dictating|with (?:it|this|the text)))?|(?:end|stop) of (?:the )?(?:dictation|text)|stop(?: stop)*(?: there)?|finished|done"
    rf"|(?:arr[êe]te|stoppe|finis|termine|cesse|quitte)(?: la| le| d'| de l')? ?(?:[ée]crire|dict[ée]e|dicter|mode dict[ée]e|[ée]criture|taper)|arr[êe]te(?:-toi)?|(?:n'[ée]cris|ne tape) plus(?: rien)?|fin (?:de (?:la )?)?(?:dict[ée]e|texte)|c'est (?:tout|fini|bon)(?: pour (?:l'instant|le texte))?|j'ai (?:fini|termin[ée])|stop dict[ée]e){_END}$",
    _I,
)

_CUT = r"(?:delete|remove|erase|scratch|take (?:out|back|away)|cut|cancel|get rid of|drop|supprime|enl[èe]ve|efface|retire|annule)"
_COUNT = r"(?P<n>one|two|three|four|five|six|seven|eight|nine|ten|\d+|un|une|deux|trois|quatre|cinq|sept|huit|neuf|dix)?"
_NUMBERS = {w: n for n, ws in enumerate(("", "one un une", "two deux", "three trois", "four quatre", "five cinq", "six", "seven sept", "eight huit", "nine neuf", "ten dix")) for w in ws.split()}
_UNDO = re.compile(rf"^{_LEAD}(?:undo(?: (?:that|it|this|the last (?:one|change)))?|put (?:it|that) back|go back|annule(?: [çc]a)?|remets(?:-le| [çc]a)?|reviens en arri[èe]re){_END}$", _I)
_TAKE_BACK = re.compile(rf"^{_LEAD}(?:no[\s,.]+|non[\s,.]+)?(?:{_CUT} (?:that|this|it|the last (?:part|bit|one|thing)|what i (?:just )?said|[çc]a|la derni[èe]re partie|ce que (?:je viens de dire|j'ai dit))|scratch that|strike that|oubli(?:e|ons) [çc]a){_END}$", _I)
_LAST = re.compile(
    rf"^{_LEAD}{_CUT} (?:the |le |la |les |my |mes )?(?:(?:last|derni[èe]re?s?|previous) )?{_COUNT} ?(?:(?:last|derni[èe]re?s?|previous) )?(?P<what>words?|sentences?|lines?|paragraphs?|letters?|characters?|mots?|phrases?|lignes?|paragraphes?|lettres?|caract[èe]res?)(?: (?:i (?:just )?said|que (?:je viens de dire|j'ai dit)|derni[èe]re?s?)){{0,1}}{_END}$",
    _I,
)
_ALL = re.compile(rf"^{_LEAD}(?:{_CUT} (?:everything|all(?: of it| the text| that| this)?|the (?:whole|entire) (?:text|thing)|tout(?: le texte)?)|start (?:over|again)|clear (?:it|everything|the text|all)|recommence(?: tout)?){_END}$", _I)
_SWAPS = re.compile(
    rf"^{_LEAD}(?:no[\s,.]+|non[\s,.]+)?(?:(?:change|replace|swap|correct|remplace|change[rz]?|corrige)\s+(?:the word |le mot )?[\"“«']*(?P<a>.+?)[\"”»']*\s+(?:to|with|by|for|into|par|en|pour)\s+[\"“«']*(?P<b>.+?)|(?:i said|i meant|j'ai dit|je voulais dire)\s+(?P<b2>.+?)[\s,]+(?:not|instead of|pas|au lieu de|et pas)\s+(?P<a2>.+?)|(?:not|pas)\s+(?P<a3>[\w'’-]+(?: [\w'’-]+)?)[\s,]+(?:but|mais)\s+(?P<b3>.+?))[\"”»']*[\s.!?…]*$",
    _I,
)
_CAPITAL = re.compile(rf"^{_LEAD}(?:capitali[sz]e|(?:put|write|make) (?:a capital (?:letter )?(?:on|for|to))|mets une majuscule (?:[àa]|sur)|majuscule [àa]) (?P<a>.+?)[\s.!?…]*$", _I)
_READ = re.compile(rf"^{_LEAD}(?:read (?:it|that|this|me)(?: back)?(?: (?:to me|what (?:you|i) wrote))?|what did (?:i|you) (?:say|write)|what(?:'s| is) written|relis(?:-(?:le|moi))?(?: [çc]a| le texte)?|qu'est-ce que (?:tu as [ée]crit|j'ai (?:dit|[ée]crit))){_END}$", _I)
_WRITE_THIS = re.compile(r"^(?:write|type|the words?|[ée]cris|tape)\s*[:,]\s*(?P<text>.+)$", _I | re.S)

# ----------------------------------------------------------- spoken signs

_NOT_AFTER = r"(?<!\ba )(?<!\bthe )(?<!\bthis )(?<!\bthat )(?<!\bno )(?<!\beach )(?<!\bword )(?<!\bun )(?<!\bune )(?<!\ble )(?<!\bla )(?<!\bce )(?<!\bcette )(?<!\bmot )(?<!\bof )(?<!\bde )(?<!\bdu )(?<!\bmy )(?<!\bmon )(?<!\bau )(?<!\bany )(?<!\bin )"
_GAP = r"[ \t,.;:…]*"
_LINE = r"\s*"  # "Dear Paul, new line": the comma stays
_SIGNS: tuple[tuple[re.Pattern, str], ...] = tuple(
    (re.compile(p, _I), sign)
    for p, sign in (
        (rf"{_LINE}{_NOT_AFTER}\b(?:new paragraph|next paragraph|nouveau paragraphe|autre paragraphe|saute une ligne|skip a line)\b{_GAP}", "\n\n"),
        (rf"{_LINE}{_NOT_AFTER}\b(?:new bullet(?: point)?|next bullet(?: point)?|bullet point|nouvelle puce|nouveau tiret|tiret [àa] la ligne)\b{_GAP}", "\n- "),
        (rf"{_LINE}{_NOT_AFTER}\b(?:new ?line|next line|line break|go to the (?:next|new) line|nouvelle ligne|retour [àa] la ligne|[àa] la ligne|ligne suivante)\b{_GAP}", "\n"),
        (rf"[ \t,.;:…?]*{_NOT_AFTER}\b(?:question mark|point d'interrogation)\b[\s,.;:…?]*", "? "),
        (rf"[ \t,.;:…!]*{_NOT_AFTER}\b(?:exclamation (?:mark|point)|point d'exclamation)\b[\s,.;:…!]*", "! "),
        (rf"{_GAP}{_NOT_AFTER}\b(?:semi-?colon|point[- ]virgule)\b{_GAP}", "; "),
        (rf"{_GAP}{_NOT_AFTER}\b(?:comma|virgule)\b{_GAP}", ", "),
        (rf"{_GAP}{_NOT_AFTER}\b(?:full stop|point final)\b{_GAP}", ". "),
        (rf"{_GAP}\b(?:dot dot dot|trois petits points|points de suspension|ellipsis)\b{_GAP}", "… "),
        (rf"\s*{_NOT_AFTER}\b(?:open(?: the)? (?:quotes?|quotation marks?)|quote|ouvrez les guillemets|ouvre les guillemets|entre guillemets)\b[\s,.:]*", " “"),
        (rf"[\s,]*{_NOT_AFTER}\b(?:(?:close|end)(?: the)? (?:quotes?|quotation marks?)|unquote|end of quote|fermez les guillemets|ferme les guillemets|fin des guillemets)\b", "” "),
        (rf"[\s,.]*\b(?:open(?: the)? (?:parenthes[ie]s|brackets?)|ouvre(?:z)? la parenth[èe]se)\b[\s,.]*", " ("),
        (rf"[\s,.]*\b(?:close(?: the)? (?:parenthes[ie]s|brackets?)|ferme(?:z)? la parenth[èe]se)\b", ") "),
        # These three are words as well: only before a stop or a new sentence.
        (rf"{_GAP}{_NOT_AFTER}(?<!\btime )(?<!\btrial )(?<!\blong )(?<!\bshort )(?<!\bfirst )(?<!\bsecond )\b(?:period)\b(?=[\s,.]*(?:$|\n|(?-i:[A-Z])))[\s,.]*", ". "),
        (rf"{_GAP}{_NOT_AFTER}\b(?:point)\b(?=[\s,.]*(?:$|\n))[\s,.]*", ". "),
        (rf"{_GAP}{_NOT_AFTER}(?<!\bles )(?<!\bdes )\b(?:colon)\b[\s,.:]*", ": "),
        (rf"{_GAP}{_NOT_AFTER}(?<!\bles )(?<!\bdes )(?<!é )(?<!\ba )(?<!\bai )(?<!\ben )\bdeux[- ]points\b(?=[\s,.:]*(?:$|\n|(?-i:[A-Z])|- ))[\s,.:]*", ": "),
    )
)
_FILLERS = re.compile(r"(?:(?<=\s)|^)(?:um+|uh+m*|erm+|euh+|hmm+|mmm+|hum)\b[\s,.…]*", _I)
_SCRATCH = re.compile(r"^.*\b(?:scratch that|strike that|non efface [çc]a)\b[\s,.]*", _I | re.S)
_OPEN_END = re.compile(r"\b(?:the|a|an|to|of|and|or|but|with|for|in|on|at|from|by|my|your|his|her|their|our|is|are|was|were|that|which|who|because|if|when|as|than|so|very|le|la|les|un|une|des|de|du|et|ou|mais|avec|pour|dans|sur|par|mon|ma|mes|ton|ta|son|sa|ses|que|qui|parce que|si|quand|est|sont|tr[èe]s|[àa]|au|aux)$", _I)
_KEEPS_CAPITAL = re.compile(r"^(?:I\b|I'|[A-ZÀ-Ý]{2,}|[A-ZÀ-Ý]\w*[A-ZÀ-Ý])")
_ALWAYS_SMALL = frozenset(
    "the a an and or but so because if when while then than that this these those there it he she we you they my your his her its our their to of in on at for from by with without as is are was were be been have has had do does did not no yes maybe also just only very really what which who where why how can could will would should may might must some any all each every one two three"
    " le la les un une des de du et ou mais donc car si quand alors ce cette ces ça il elle nous vous ils elles on mon ma mes ton ta tes son sa ses notre votre leur à au aux dans sur sous pour par avec sans est sont était pas ne oui non peut-être aussi juste très que qui où pourquoi comment".split()
)


def _said(text: str) -> str:
    return " ".join(str(text).replace("’", "'").split())


def signs(text: str) -> str:
    """The signs that were spoken, as signs."""
    for pattern, sign in _SIGNS:
        text = pattern.sub(lambda m, s=sign: s, text)
    text = re.sub(r"[ \t]+([,.;:!?…”)])", r"\1", text)
    text = re.sub(r"([“(\n]) +", r"\1", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"([,;:])\s*([,.;:])", r"\2", text)
    text = re.sub(r"(?<=[.!?…] )(?:[^\W\d_])|(?<=\n)(?:- )?[^\W\d_]", lambda m: m[0][:-1] + m[0][-1].upper(), text)
    return re.sub(r" *\n *(?!- )", "\n", re.sub(r" *\n *(?=- )", "\n", text)).strip(" ")


def follows(before: str, text: str) -> tuple[int, str]:
    """(how many letters of the end of `before` go, what is written): the
    space, the capital letter and the stop between two breaths."""
    text = _FILLERS.sub("", " ".join(text.replace("’", "'").split()) if "\n" not in text else text)
    if _SCRATCH.match(text):
        text = _SCRATCH.sub("", text)
    text = signs(re.sub(r"^(?:\.\.\.|…)\s*|\s*(?:\.\.\.|…)$", "", text.strip()))
    if not text:
        return 0, ""
    if re.fullmatch(r"[,.;:!?…]+", text):  # only a sign: it takes the place of the stop he heard
        end = len(before) - len(before.rstrip(" .,;:")) if before.rstrip()[-1:] in ".,;:" else 0
        return end, text
    if text[0] in ",.;:!?…":
        end = len(before) - len(before.rstrip(" .,;:"))
        return end, text
    if not before or before.endswith("\n"):
        return 0, text[:1].upper() + text[1:]
    if text.startswith("\n"):
        return 0, text
    gone, last = 0, before.rstrip()
    if last.endswith(".") and not last.endswith("..") and _OPEN_END.search(last[:-1]):
        # Cut by a pause in the middle: "I went to the." "Store with my brother."
        gone, last = len(before) - len(last) + 1, last[:-1]
    small = text
    first = re.match(r"[\w'-]+", text)
    if first and not _KEEPS_CAPITAL.match(text) and (first[0].casefold() in _ALWAYS_SMALL or gone or last[-1:] in ",;:" and first[0].casefold() in _ALWAYS_SMALL):
        small = text[0].lower() + text[1:]
    if last[-1:] in ".!?…":
        return gone, " " + text[:1].upper() + text[1:]
    if last[-1:] in ",;:“(-" or _OPEN_END.search(last) or text[0].islower() or gone:
        return gone, ("" if last[-1:] in "“(" else " ") + small
    return gone, ". " + text if text[0].isupper() and text != small or len(text.split()) > 3 and text[0].isupper() else " " + small


# ----------------------------------------------------------- what is written


@dataclass
class Page:
    app: str
    text: str = ""  # what he has written here since it began, and nothing else
    before: list[str] = field(default_factory=list)  # for "undo"
    at: float = field(default_factory=time.monotonic)
    french: bool = False
    aside: bool = False  # what comes next is a request, not a part of the text

    def words(self) -> int:
        return len(self.text.split())


_page: Page | None = None
_tasks: set[asyncio.Task] = set()


def page() -> Page | None:
    """The dictation that goes on, or None."""
    global _page
    if _page is not None and time.monotonic() - _page.at > QUIET_S:
        _page = None
    return _page


def over() -> Page | None:
    global _page
    last, _page = _page, None
    return last


def aside() -> None:
    """The next thing said is a request, not a part of the text."""
    if (now := page()) is not None:
        now.aside, now.at = True, time.monotonic()


def starts(text: str) -> str | None:
    """The program named with "write what I say", "" for where the cursor is;
    None when it is something else."""
    m = _STARTS.match(_said(text))
    if m is None:
        return None
    where = (m["app"] or "").strip()
    return "" if re.fullmatch(r"(?:here|there|it|(?:text ?)?(?:box|field)|text|message|chat|document|page|ici|champ|texte|english|french|anglais|fran[çc]ais)", where, _I) else where


def stops(text: str) -> bool:
    return bool(_STOPS.match(_said(text)))


def _count(m) -> int:
    n = (m["n"] or "").casefold()
    return min(50, _NUMBERS.get(n) or int(n) if n else 1)


def _without_last(text: str, what: str, n: int) -> str:
    what, bare = what.casefold(), text.rstrip()
    if what.startswith(("word", "mot")):
        return re.sub(rf"(?:\s*\S+){{1,{n}}}\s*$", "", bare)
    if what.startswith(("letter", "character", "lettre", "caract")):
        return text[:-n]
    if what.startswith(("line", "ligne", "paragr")):
        rows = bare.split("\n")
        while n and rows:
            if rows.pop().strip():
                n -= 1
        return "\n".join(rows).rstrip() + ("\n" if rows else "")
    ends = [m.end() for m in re.finditer(r"[.!?…]+[”)\"]*(?=\s|$)|\n+", bare)]
    ends = [e for e in ends if e < len(bare)]
    return bare[: ends[-n]] if len(ends) >= n else ""


def _place(text: str, what: str) -> tuple[int, int] | None:
    """Where `what` was said last, also when it is spelled a little differently."""
    what = what.strip(" .,!?\"“”«»'")
    found = list(re.finditer(rf"(?<!\w){re.escape(what)}(?!\w)", text, _I))
    if found:
        return found[-1].span()
    from .rewrite import _place as near

    return near(text, what)


def changed(text: str, said: str) -> str | None:
    """`text` after "delete the last sentence", "replace X with Y"; None: it
    is something to write. LookupError: the words are not in the text."""
    said = _said(said)
    if _ALL.match(said):
        return ""
    if m := _LAST.match(said):
        return _without_last(text, m["what"], _count(m))
    if m := _CAPITAL.match(said):
        if (at := _place(text, m["a"])) is None:
            raise LookupError(m["a"])
        return text[: at[0]] + text[at[0] : at[0] + 1].upper() + text[at[0] + 1 :]
    if m := _SWAPS.match(said):
        a, b = m["a"] or m["a2"] or m["a3"], (m["b"] or m["b2"] or m["b3"]).strip(" .,\"“”«»'")
        if (at := _place(text, a)) is None:
            if m["a"] and re.match(rf"^{_LEAD}(?:change|replace|swap|correct|remplace|corrige)", said, _I) and len(a.split()) <= 4 and not _OPEN_END.search(text.rstrip(" .")):
                raise LookupError(a)
            return None  # "we change trains to save time" is a sentence of the text
        old = text[at[0] : at[1]]
        b = b[:1].upper() + b[1:] if old[:1].isupper() and (at[0] == 0 or text[: at[0]].rstrip(" ")[-1:] in ".!?…\n") else b
        return text[: at[0]] + b + text[at[1] :]
    return None


def is_change(text: str, said: str) -> bool:
    try:
        return bool(_UNDO.match(_said(said)) or _TAKE_BACK.match(_said(said)) or _READ.match(_said(said))) or changed(text, said) is not None
    except LookupError:
        return True


def prompt() -> str | None:
    """The end of the text, for the ears: the same names, spelled the same.
    None when nothing is being dictated."""
    now = page()
    return now.text[-180:] if now is not None else None


# ----------------------------------------------------------- on the screen

_ROWS = re.compile(r"^(?:notepad(?:\+\+)?|winword|wordpad|write|onenote|code|devenv|pycharm.*|godot.*|excel|powerpnt|soffice.*|stikynot|microsoft\.notes)$", _I)  # Return is a new line there


async def _keys(session, b, lines: list[str]) -> bool:
    from . import onscreen

    await b.raw(lines)
    return not onscreen.failed(b)


async def _put(session, b, gone: int, text: str) -> bool:
    """The last `gone` letters away, then `text`, where the cursor is."""
    from . import rewrite

    down = ("return",) if _ROWS.match(str(session.front_app() or "")) else ("shift", "return")
    b.breaks, b.in_text = down, False
    if gone:
        b.empties = True  # his own letters, and they asked for it
        try:
            lines = [f"press backspace x{gone}"] if "press.times" in getattr(session, "capabilities", ()) and gone > 1 else ["press backspace"] * gone
            if not await _keys(session, b, lines):
                return False
        finally:
            b.empties = False
    if not text:
        return True
    lines, own = [], set()
    whole = rewrite.pastes(session)
    if "\n" in text and rewrite._CONSOLES.search(str(session.front_app() or "")):
        text = " ".join(text.split("\n"))  # each line would run
    for i, row in enumerate(text.split("\n")) if not whole or not text.strip("\n") else [(0, text)]:
        if i:
            lines.append(f"press {'+'.join(down)}")
        parts = rewrite.pieces(row) if row else []
        lines += [f"type {quote(p)}" for p in parts]
        own |= set(parts)
    b.own_text = own
    if whole:
        b.gate.whole = {p for p in own if "\n" in p}
    return await _keys(session, b, lines)


async def _still_there(session, text: str) -> bool:
    """His text stands in the box as he wrote it. True when that cannot be read."""
    from . import rewrite

    front, frame = session.front_elements(), session.ring.newest()
    tail = " ".join(text[-60:].split())
    if front is None or frame is None or not tail:
        return True
    table = await front._query(frame, False)  # the boxes alone: reading all of the screen takes a second
    boxes = [e for e in table.elements.values() if element_role(e) in ("field", "document")] if table is not None else []
    focus = session.state.get("ax_focus")
    name = " ".join(str(focus.get("title") or "").split())[:200] if isinstance(focus, dict) else ""
    mine = [e for e in boxes if name and element_name(e) == name] or (boxes if len(boxes) == 1 else [])
    return not mine or any(tail in " ".join(rewrite.held(e).split()) for e in mine)


async def _find_box(session, b, frame) -> bool:
    """The only text box in front gets the keyboard."""
    from . import rewrite

    front = session.front_elements()
    if front is None:
        return False
    table = await front.read(frame, "")
    el = rewrite.box(session, table, False) if table is not None else None
    if el is None and table is not None:
        pages = [e for e in table.elements.values() if element_role(e) == "document" and e.get("enabled") is not False]
        el = pages[0] if len(pages) == 1 and getattr(table, "plain", False) else None
    if el is None:
        return False
    x, y = await front.spot(el, frame)
    ok = await _keys(session, b, [f"click {x} {y} left", *(["press control+end"] if rewrite.held(el) else [])])
    await asyncio.sleep(0.15)
    return ok


async def begin(session, b, frame, text: str, app: str) -> str:
    """Where it goes is found first; nothing is written yet."""
    global _page
    from . import misheard, onscreen

    french = bool(re.search(r"\b(?:[ée]cri|dict[ée]e|je|tape)", text, _I) and not re.search(r"\b(?:write|dictation)\b", text, _I))
    if app:
        name = misheard.app_called(app) or app
        if name.casefold() not in str(session.front_app() or "").casefold():
            if not await _keys(session, b, [f"open {quote(name)}"]):
                return ""
            for _ in range(40):
                await asyncio.sleep(0.15)
                if isinstance(session.state.get("ax_focus"), dict):
                    break
            frame = session.ring.newest() or frame
    if not isinstance(session.state.get("ax_focus"), dict) and not await _find_box(session, b, frame):
        if onscreen.failed(b):
            return ""
        raise InstantError("Je ne vois pas où écrire. Clique dans le texte, puis redis-le." if french else "I don't see where to write. Click in the text first, then say it again.")
    _page = Page(app=str(session.front_app() or ""), french=french)
    await _shows(session, True)
    task = asyncio.get_running_loop().create_task(_watch(session, _page))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    if french:
        return "Je t'écoute, et j'écris tout ce que tu dis. À la fin, dis « arrête d'écrire »."
    return "Go ahead, I write what you say. Say “stop writing” at the end."


async def _shows(session, on: bool) -> None:
    await session.emit("computer.label.updated", label="Apollo", detail=f"writes:{'on' if on else 'off'}")


async def _watch(session, mine: Page) -> None:
    """The app shows that he writes for as long as it is so."""
    global _page
    while _page is mine:
        await asyncio.sleep(0.5)
        if _page is mine and time.monotonic() - mine.at > QUIET_S:
            _page = None
            await session.emit("say", text="Je n'entends plus rien, alors j'ai arrêté d'écrire. Dis « écris ce que je dis » pour continuer." if mine.french else "You said nothing for a while, so I stopped writing. Say “write what I say” to go on.")
    if _page is None:
        await _shows(session, False)


def _told_end(done: Page) -> str:
    n = done.words()
    if done.french:
        return f"J'ai arrêté d'écrire. {n} mots." if n else "J'ai arrêté d'écrire."
    return f"I stopped writing. {n} word{'s' if n != 1 else ''}." if n else "I stopped writing."


async def run(session, b, frame, intent: Intent) -> str:
    """One breath of the dictation, a change to it, its beginning or its end."""
    kind, text = intent.keys[0], intent.text
    if kind == "start":
        return await begin(session, b, frame, text, intent.keys[1])
    now = page()
    if kind == "stop" or now is None:
        done = over()
        return _told_end(done) if done is not None else "I was not writing."
    now.at = time.monotonic()
    here = str(session.front_app() or "")
    if here.casefold() != now.app.casefold():
        if not (kind == "here" or re.match(rf"^{_LEAD}(?:write |[ée]cris )?(?:here|ici|go on|continue)[\s.!]*$", _said(text), _I)):
            return f"{'Tu es' if now.french else 'You are'} {'dans' if now.french else 'in'} {here or '?'}" + (", je n'y écris rien. Dis « ici » pour continuer là, ou « arrête d'écrire »." if now.french else " now, so I wrote nothing. Say “here” to go on there, or “stop writing”.")
        now.app, now.text = here, ""
        now.before.clear()
        return "D'accord, j'écris ici." if now.french else "Okay, I write here now."
    said = _said(text)
    if _READ.match(said):
        return now.text or "Nothing yet."
    if _UNDO.match(said):
        if not now.before:
            return "Il n'y a rien à annuler." if now.french else "There is nothing to undo."
        return await _change(session, b, now, now.before.pop(), keep=False)
    if _TAKE_BACK.match(said):
        if not now.before:
            return "Il n'y a rien à effacer." if now.french else "I have written nothing yet."
        return await _change(session, b, now, now.before[-1], keep=True)
    try:
        new = changed(now.text, text)
    except LookupError as word:
        return f"Je ne trouve pas « {word} » dans le texte." if now.french else f"I don't find “{word}” in the text."
    if new is not None:
        return await _change(session, b, now, new)
    if m := _WRITE_THIS.match(text.strip()):
        text = m["text"]
    gone, more = follows(now.text, text)
    if not more and not gone:
        return ""
    old = now.text
    if not await _put(session, b, gone, more):
        return ""
    now.before.append(old)
    del now.before[:-30]
    now.text = (old[: len(old) - gone] if gone else old) + more
    return ""


async def _change(session, b, now: Page, new: str, keep: bool = True) -> str:
    """His text becomes `new`: from the first letter that differs."""
    old = now.text
    if old == new:
        return "C'est déjà comme ça." if now.french else "It is like that already."
    same = next((i for i, (x, y) in enumerate(zip(old, new)) if x != y), min(len(old), len(new)))
    gone = len(old) - same
    if gone > MOST_BACK:
        return "C'est trop loin dans le texte. Dis « arrête d'écrire », puis demande-le-moi." if now.french else "That is too far back in the text. Say “stop writing”, then ask me to change it."
    if not await _still_there(session, old):
        now.text, now.before = "", []
        return "Le texte a changé depuis, alors je n'y touche pas." if now.french else "The text was changed since then, so I leave it as it is."
    if not await _put(session, b, gone, new[same:]):
        return ""
    if keep:
        now.before.append(old)
    now.text = new
    return ""


def read(session, text: str) -> Intent | None:
    """What a sentence is for the dictation: its beginning, or with one going
    on, its end, a change or more of the text. None: it is for someone else."""
    now = page()
    if now is None:
        return Intent("dictate", text=text, keys=("start", app)) if (app := starts(text)) is not None else None
    if stops(text):
        return Intent("dictate", text=text, keys=("stop",))
    if (app := starts(text)) is not None:
        return Intent("dictate", text=text, keys=("start", app))
    if now.aside:
        now.aside = False
        now.text, now.before = "", []  # the request may change what stands there
        return None
    return Intent("dictate", text=text, keys=("more",))
