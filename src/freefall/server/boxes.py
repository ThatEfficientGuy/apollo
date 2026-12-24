"""His own message box: what he writes on the screen, and how it looks.

"Your box of messages is way too small", "black text on white", "put it on the
left", "keep it there", "make it look better". None of it did anything: he
looked for a box in the program in front, and changed that (user's log,
2026-12-23). The box belongs to the app, which draws it (message.rs); here the
words become the few it knows (look.rs).

A request counts when it names the box ("your box", "the messages you write"),
or goes on about it within a minute ("or blue and white"), and nothing else
is left of the sentence: "make the video bigger" is about something else."""

from __future__ import annotations

import re
import time

from freefall.instant import Intent

from .questions import Question, is_no

_I = re.I
GOES_ON_S = 60.0
# So long that it may go on, on a second page.
_PAGES = 2500


class _State:
    at = float("-inf")  # the last request about the box
    said = ("", float("-inf"))  # what he last wrote in it


state = _State()


def forget() -> None:
    state.at, state.said = float("-inf"), ("", float("-inf"))


def wrote(text: str) -> None:
    state.said = (text, time.monotonic())


# ---------------------------------------------------------------- its names

_KIND = r"(?:text|tax|tex|texte?s|message|messages|messaging|chat|speech|answer|answers|reply|response|talking|dialog(?:ue)?|little|small|big|black|white|own|message's)"
_BOX = r"(?:box|boxes|books?|bubbles?|cards?|pop[- ]?ups?|banners?|rectangles?|notifications?|overlay|frame|textbox(?:es)?)"
_WRITES = r"(?:write|writing|say|saying|show|showing|give|display|displaying|type|typing|speak|talk|answer|reply|respond|put|are writing)"
_ON_SCREEN = r"(?: (?:on|at|in|sur) (?:my|the|mon|l')? ?(?:screen|[ée]cran|monitor|desktop))?"
_TO_ME = r"(?:(?: to)? me)?(?: with)?(?: (?:things|text|messages|words|it|them))?"
_FR_WRITES = r"(?:[ée]cris|dis|affiches?|montres?|parles?|r[ée]ponds|mets|marques?)"
# Nobody else's.
_STRONG = re.compile(
    rf"\b(?:your|apollo'?s?|yours) (?:{_KIND} )*{_BOX}(?: of (?:the )?(?:messages?|texts?|answers?|chat))?{_ON_SCREEN}\b"
    rf"|\b(?:the|those|these|this|that|all the) (?:{_KIND} )*(?:{_BOX}|messages?|texts?|words|answers?|things|stuff|letters|writing)(?: (?:that|which|where|in which|with which))? you(?:'re| are)? (?:always )?{_WRITES}{_TO_ME}(?: in)?{_ON_SCREEN}\b"
    rf"|\bwhere you {_WRITES}{_TO_ME}{_ON_SCREEN}\b"
    rf"|\b(?:ta|tes) (?:petites? )?(?:bo[iî]tes?|bulles?|cadres?|cartes?|zones?|notifications?)(?: (?:de|[àa]|du) (?:textes?|messages?|dialogues?))?{_ON_SCREEN}(?!\w)"
    rf"|\bton (?:cadre|encadr[ée]|panneau)(?: (?:de|[àa]) (?:textes?|messages?))?{_ON_SCREEN}(?!\w)"
    rf"|\b(?:la|les|le) (?:bo[iî]tes?|bulles?|cadre|messages?|textes?|r[ée]ponses?)(?: (?:que|o[uù]|dans laquelle|dans lequel))? tu (?:m')?{_FR_WRITES}{_ON_SCREEN}(?!\w)",
    _I,
)
_WEAK = re.compile(rf"\b(?:your|tes|ton|ta) (?:last )?(?:messages?|answers?|repl(?:y|ies)|responses?|r[ée]ponses?|dernier message|derni[èe]re r[ée]ponse){_ON_SCREEN}(?!\w)", _I)
_LETTERS = re.compile(r"\b(?:(?:your|the|ton|ta|tes|le|la|les|its|du|de la) )(?:text|texts|texte|letters?|lettres?|writing|[ée]criture|font|fonts|police|words|mots|characters|caract[èe]res)(?: size| colou?r)?(?!\w)", _I)
# "Close the message": the one he shows, when he shows one.
_THE_BOX = re.compile(rf"\b(?:the|this|that|la|le|cette|ce) (?:{_KIND} )*(?:{_BOX}|messages?|answers?|bulle|bo[iî]te|r[ée]ponse)(?: (?:de|[àa]) (?:textes?|messages?))?{_ON_SCREEN}(?!\w)", _I)

# --------------------------------------------------------------- its colours

COLORS = {
    "black": "#000000", "noire?s?": "#000000", "white": "#ffffff", "blanc(?:he)?s?": "#ffffff", "gr[ae]y": "#6b7280", "grise?s?": "#6b7280",
    "blue": "#1e5ab4", "bleue?s?": "#1e5ab4", "sky(?: blue)?": "#7cc4f5", "navy(?: blue)?": "#14274e", "bleu marine": "#14274e", "bleu ciel": "#7cc4f5", "red": "#c62828", "rouges?": "#c62828",
    "green": "#1f7a43", "verte?s?": "#1f7a43", "yellow": "#ffd84d", "jaunes?": "#ffd84d", "orange": "#f28c28", "pink": "#f48fb1", "roses?": "#f48fb1",
    "purple": "#6a3fb5", "violet(?:te)?s?": "#6a3fb5", "brown": "#6d4c35", "marron": "#6d4c35", "beige": "#f3e9d2", "cream": "#fbf5e6", "cr[èe]me": "#fbf5e6",
    "gold(?:en)?": "#d4a72c", "dor[ée]e?s?": "#d4a72c", "turquoise": "#1fa7a0", "teal": "#12706c", "cyan": "#22b8cf", "lime": "#a4de3a", "silver": "#c5cad3", "argent[ée]?": "#c5cad3",
    "magenta": "#c2188b", "bordeaux": "#6e1423", "burgundy": "#6e1423", "mint": "#b8ecd4", "lavender": "#d9ccf5", "lavande": "#d9ccf5",
}  # fmt: skip
_NAME = "|".join(sorted(COLORS, key=len, reverse=True))
_COLOR = re.compile(rf"\b(?:(light|pale|soft|pastel|bright|dark|deep) )?({_NAME})(?:[- ](clair|p[âa]le|fonc[ée]|sombre|vif))?(?!\w)", _I)
_LIGHTER, _DARKER = {"light", "pale", "soft", "pastel", "clair", "pâle", "pale"}, {"dark", "deep", "foncé", "fonce", "sombre"}


def color(m: re.Match) -> str:
    name = m[2].casefold()
    code = next(c for n, c in COLORS.items() if re.fullmatch(n, name))
    how = (m[1] or m[3] or "").casefold()
    rgb = [int(code[i : i + 2], 16) for i in (1, 3, 5)]
    if how in _LIGHTER:
        rgb = [round(v + (255 - v) * 0.62) for v in rgb]
    elif how in _DARKER:
        rgb = [round(v * 0.55) for v in rgb]
    elif how in ("bright", "vif"):
        rgb = [min(255, round(v * 1.25)) for v in rgb]
    return "#" + "".join(f"{v:02x}" for v in rgb)


_ON_TEXT = r"(?:text|texts|texte|letters?|lettres?|writing|written|[ée]criture|[ée]crit|font|police|words|mots|characters|caract[èe]res|LETTERS)"
_ON_BACK = r"(?:background|backdrop|back|behind|box|bubble|fond|bulle|bo[iî]te|arri[èe]re[- ]plan|BOX)"
_LINK = r"(?:should be|must be|to be|to|in|be|is|are|en|soit|sur|with|:|,)"


def _colors(said: str) -> tuple[str | None, str]:
    """`colors #text #back` for the colours named, and what is left."""
    found = list(_COLOR.finditer(said))[:2]
    if not found:
        return None, said
    text = back = None
    free = []
    for m in found:
        before, after = said[: m.start()], said[m.end() :]
        code = color(m)
        if re.match(rf"[- ](?:colou?r(?:ed)? )?{_ON_TEXT}\b", after, _I) and text is None:
            text = code
        elif re.match(rf"[- ](?:colou?r(?:ed)? )?{_ON_BACK}\b", after, _I) and back is None:
            back = code
        elif re.search(rf"\b{_ON_TEXT}(?: colou?r)? (?:{_LINK} )*$", before, _I) and text is None and not re.search(rf"\bon (?:a |an |the )?$|\bsur (?:un |fond |du )?$", before, _I):
            text = code
        elif re.search(rf"\b{_ON_BACK}(?: colou?r)? (?:{_LINK} )*$", before, _I) and back is None and not (len(found) == 2 and "BOX" in before):
            back = code
        elif re.search(r"\b(?:on|over|sur)(?: a| an| the| un| du)? (?:fond )?$", before, _I) and back is None:
            back = code
        else:
            free.append(code)
    for code in free:
        # "Black and white": the letters first, as one says it.
        if len(found) == 2 and text is None:
            text = code
        elif text is None and "LETTERS" in said and "BOX" not in said:
            text = code
        elif back is None:
            back = code
        elif text is None:
            text = code
    left = _COLOR.sub(" ", said, count=len(found))
    return f"colors {text or '-'} {back or '-'}", left


# --------------------------------------------------------------- the changes

_MUCH = r"(?:way|much|a lot|lots|very|really|far|super|so|even|twice(?: as)?|double|huge(?:ly)?|beaucoup|bien|vraiment|tr[èe]s)"
_LITTLE = r"(?:a (?:little|tiny)?(?: bit)?|slightly|just a bit|un (?:tout )?petit peu|un peu|l[ée]g[èe]rement)"
_BIGGER = r"(?:bigg?er|larger|enlarge|increase|grow|big enough|bigger size|more big|too (?:small|little|tiny)|so small|tiny|small to read|(?:can(?:'t|not| not)|hard to|difficult to) (?:even )?read|zoom in|plus (?:grande?s?|grosse?s?|gros)|agrandi[srt]?|agrandir|trop petite?s?|augmente[rz]?|grossi[srt]?|huge)"
_SMALLER = r"(?:smaller|reduce|decrease|shrink|too (?:big|large|huge)|less big|zoom out|tinier|plus petite?s?|r[ée]dui[srt]e?|r[ée]duire|trop (?:grande?s?|grosse?s?|gros)|diminue[rz]?|r[ée]tr[ée]ci[srt]?)"
FONTS = {
    r"comics?(?: sans?)?(?: ms)?": "comic", "arial": "arial", "calibri": "calibri", "verdana": "verdana", "tahoma": "tahoma", "trebuchet": "trebuchet", r"times?(?: new)?(?: romans?)?": "times",
    "georgia": "georgia", "consolas": "consolas", r"courier(?: new)?|type ?writer|machine [àa] [ée]crire": "courier", r"segoe(?: ui)?": "segoe", r"hand ?writ(?:ing|ten)|manuscrite?|[àa] la main|by hand": "handwriting",
    r"ink(?: free)?": "ink", "impact": "impact", r"mono ?space|code|coding|programming": "consolas", r"serif|book|livre": "georgia",
}  # fmt: skip
_FONT = r"(?:font|police|letters|writing|lettres|[ée]criture|typeface|LETTERS)"
_SIDE = {"left": "left", "gauche": "left", "right": "right", "droite": "right", "top": "top", "upper": "top", "up": "top", "higher": "top", "haut": "top", "bottom": "bottom", "lower": "bottom", "down": "bottom", "bas": "bottom", "middle": "middle", "center": "middle", "centre": "middle", "milieu": "middle"}  # fmt: skip
_S = r"(?:left|right(?! now\b)|top|bottom|middle|center|centre|upper|lower|higher|up|down|gauche|droite|haut|bas|milieu)"
_PLACE = re.compile(
    rf"\b(?:(?:all the way |back )?(?:on|to|at|in|into|towards?|sur|[àa]|en|au|dans|vers) )?(?:the |my |la |le |l')?(?:very |far |complete(?:ly)? |tout )?({_S})(?:[- ](?:hand[- ]?)?(?:(?:and|et|[àa]|en|to the|on the) )?(?:the )?({_S}))?(?: (?:side|corner|part|edge|coin|c[ôo]t[ée]))?(?: (?:of|de) (?:the |my |l')?(?:screen|[ée]cran|monitor))?(?!\w)",
    _I,
)

# "Left of my screen, but 25% to the right", "a little to the right": so much
# further than where it is, or so far from a side (user's log, 2026-12-23: he
# knew nine places only, and jumped to the far right).
_TO = r"(?:(?:move |put |shift |push |slide )?(?:it |this |that |them )?)?(?:more |further |farther |plus |over |back )*(?:to |on |towards? |sur |[àa] |vers )?(?:the |your |my |la |le |l')?"
_PER = r"(?: ?(?:percent|per cent|pour ?cents?))"
_NUM = rf"(?P<n>\d{{1,3}}(?={_PER})|(?:a |one |un )?(?:quarter|quart)|(?:a |one |un )?(?:third|tiers)|half(?: ?way)?|(?:la )?moiti[ée]|[àa] mi-chemin){_PER}?"
_BIT = r"(?:(?:just |only |maybe )?(?:a (?:little|tiny|small)?(?: ?(?:bit|tad|touch|more))?|slightly|little|juste un peu|un (?:tout )?petit peu|un peu|l[ée]g[èe]rement|encore un peu)(?: more| further| plus)?)"
_LOT = r"(?:(?:much|way|a lot|far|beaucoup|bien|nettement)(?: more| further| plus)?)"
_FAR_FROM = re.compile(rf"\b{_NUM}(?: of (?:the |my )?(?:screen|way))? (?:away )?(?:from|of|depuis|[àa] partir de|du|de) (?:the |my |la |le |l')?(?P<s>{_S})(?: (?:side|edge|bord|c[ôo]t[ée]))?(?!\w)", _I)
_BY = re.compile(rf"\b(?:by |de )?{_NUM}(?: of the (?:screen|way))? {_TO}(?P<s>{_S})(?!\w)|\b{_TO}(?P<s2>{_S}) (?:by |of |de )(?P<n2>\d{{1,3}}){_PER}(?!\w)", _I)
_TOO = re.compile(rf"\b(?:too|trop) (?:far |much |loin )?(?:(?:to|on|[àa]|sur) )?(?:the |la |le )?(?P<s>{_S}|high|low)(?!\w)", _I)
_STEP = re.compile(rf"\b(?:(?P<lot>{_LOT})|(?P<bit>{_BIT})|(?P<more>more|further|farther|plus)) {_TO}(?P<s>{_S})(?!\w)|\b{_TO}(?P<s2>{_S}) (?:(?P<lot2>{_LOT})|(?P<bit2>{_BIT}))(?!\w)|\b(?P<s3>higher|lower)(?!\w)", _I)
_NOT_THERE = re.compile(rf"\b(?:not|pas) (?:(?:completely|entirely|totally|fully|all the way|that far|so far|too far|so much|too much|exactly|just|really|compl[èe]tement|enti[èe]rement|tout|trop|si) )*(?:to |on |at |in |[àa] |sur |en )?(?:the |la |le |l')?{_S}(?!\w)", _I)
_MORE_OR_LESS = re.compile(rf"\b(?:(?P<up>{_BIGGER}|wider|plus large)|(?P<down>{_SMALLER}|narrower|moins large))(?: (?:by|of|de|like|d'environ|about|maybe))* (?P<n>\d{{1,3}}){_PER}(?!\w)|\b(?P<n2>\d{{1,3}}){_PER} (?:de )?(?:(?P<up2>{_BIGGER}|wider|plus large)|(?P<down2>{_SMALLER}|narrower|moins large))(?!\w)", _I)
_OTHER = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}


def _count(said: str) -> int:
    if said.isdigit():
        return min(int(said), 100)
    return 25 if "quar" in said else 33 if re.search("third|tiers", said) else 50


def _exactly(said: str) -> tuple[list[str], str]:
    """Places and sizes told as so much, and what is left of the sentence."""
    out: list[str] = []

    def nudge(side: str, n: int) -> None:
        n = n if side in ("right", "bottom") else -n
        out.append(f"nudge {n} 0" if side in ("left", "right") else f"nudge 0 {n}")

    def at(side: str, n: int) -> None:
        n = n if side in ("left", "top") else 100 - n
        out.append(f"at {n} -" if side in ("left", "right") else f"at - {n}")

    def side_of(m, *names) -> str:
        word = next(m[k] for k in names if m[k]).casefold()
        return {"high": "top", "low": "bottom"}.get(word) or _SIDE[word]

    if m := _MORE_OR_LESS.search(said):
        n, up, word = int(m["n"] or m["n2"]), bool(m["up"] or m["up2"]), m["up"] or m["up2"] or m["down"] or m["down2"]
        what = "width" if re.search(r"wid|narrow|large$", word, _I) else "size"
        out.append(f"{what} *{1 + n / 100 if up else max(0.1, 1 - n / 100):g}")
        said = said[: m.start()] + " " + said[m.end() :]
        # "A little bit bigger, like 15% bigger" is said once.
        said = re.sub(rf"\b(?:{_LITTLE} |{_MUCH} )*(?:{_BIGGER if up else _SMALLER})(?!\w)", " ", said, flags=_I)
    said = _NOT_THERE.sub(" ", said)
    if (m := _FAR_FROM.search(said)) and (side := side_of(m, "s")) != "middle":
        at(side, _count(m["n"].casefold()))
    elif (m := _BY.search(said)) and (side := side_of(m, "s", "s2")) != "middle":
        n, rest = _count((m["n"] or m["n2"]).casefold()), said[: m.start()] + " " + said[m.end() :]
        if (base := next((p for p in _PLACE.finditer(rest) if _SIDE[p[1].casefold()] == _OTHER[side]), None)) is not None:
            at(_OTHER[side], n)  # so far from the other side of the screen
            return out, rest[: base.start()] + " " + rest[base.end() :]
        # "Half way down" is the middle, wherever it was before.
        (at if n == 50 and not m["n"].isdigit() else nudge)(side, n) if m["n"] else nudge(side, n)
    elif (m := _TOO.search(said)) and (side := side_of(m, "s")) != "middle":
        nudge(_OTHER[side], 12)
    elif (m := _STEP.search(said)) and (side := side_of(m, "s", "s2", "s3")) != "middle":
        nudge(side, 30 if m["lot"] or m["lot2"] else 8 if m["bit"] or m["bit2"] else 12)
    else:
        return out, said
    said = said[: m.start()] + " " + said[m.end() :]
    if out[-1].startswith("nudge") and (m := _PLACE.search(said)) and not m[2] and (more := _SIDE[m[1].casefold()]) != "middle" and (more in ("left", "right")) != out[-1].endswith(" 0"):
        nudge(more, 8)  # "a bit lower and to the left"
        said = said[: m.start()] + " " + said[m.end() :]
    return out, said


# Words, and what the app is told. Tried in this order; each is taken out.
_WAYS: list[tuple[str, str]] = [
    (r"(?:back to (?:the )?normal|normal again|reset|(?:the )?default(?: (?:look|style|one|settings?|colou?rs?))?|original(?: (?:look|style|one|colou?rs?))?|like (?:it was )?(?:at|in) the (?:start|beginning)|as (?:it was )?at the (?:start|beginning)|comme au d[ée]but|(?:remets|remettre)(?:[- ]l[ae])? (?:comme avant|normal)|par d[ée]faut|normale?)", "reset"),
    (r"(?:undo(?: (?:that|this|it))?|(?:put it|change it|switch(?: it)?) back|(?:like|as) (?:it was )?before|(?:the )?(?:one|way it was|look) before|(?:back )?(?:to )?where (?:it|you) (?:was|were)(?: before)?|l[àa] o[ùu] (?:elle|il|[çc]a) [ée]tait|comme avant|annule(?: [çc]a)?|the (?:previous|last) (?:one|look|style))", "undo"),
    (r"(?:(?:the )?other way (?:a)?round|invert(?:ed)?(?: (?:the|your) colou?rs)?|swap(?: (?:the|your) colou?rs| them)?|revers(?:e|ed)(?: (?:the|your) colou?rs)?|the opposite|l'inverse|invers[ée](?:e|r)?(?: les couleurs)?)", "swap"),
    (r"(?:in )?(?:the )?(?:dark|night)(?: (?:mode|theme|colou?rs|style))|(?:mode|th[èe]me) (?:sombre|nuit)", "colors #ffffff #1f2024"),
    (r"(?:in )?(?:the )?(?:light|day|bright)(?: (?:mode|theme|colou?rs|style))|(?:mode|th[èe]me) (?:clair|jour)", "colors #000000 #ffffff"),
    (r"(?:not (?:so )?(?:see[- ]through|transparent|bold)|(?:less|no) transparen(?:t|cy)|solid|opaque|moins transparente?|pas transparente?)", "solid 1"),
    (r"(?:a (?:little )?bit |more |half |semi[- ]?|slightly |plus |un peu |very )*(?:see[- ]through|transparent|translucent|transparente|transparence|see (?:what(?:'s| is) )?(?:behind|through)(?: it)?)", "solid -"),
    (r"(?:not (?:so |in )?bold|(?:less|no) bold|pas (?:en )?gras|thinner(?: (?:text|letters))?)", "bold off"),
    (r"(?:in )?(?:bolder|bold|thicker|en gras|gras)(?: (?:text|letters))?", "bold on"),
    (r"(?:more )?(?:round(?:er|ed)?|arrondie?s?)(?: (?:corners?|edges?|coins?))?", "round +"),
    (r"(?:square|sharp|straight|carr[ée]e?s?)(?: (?:corners?|edges?|coins?))?", "round 4"),
    (rf"(?:(?:{_MUCH} )?(?:wider|broader|too narrow|too thin|plus large|[ée]largi[srt]?))", "width +"),
    (r"(?:narrower|too wide|less wide|thinner|moins large|trop large|plus [ée]troite?)", "width -"),
]
_WAYS_RE = [(re.compile(rf"\b{p}(?!\w)", _I), c) for p, c in _WAYS]
_SIZE_IS = re.compile(r"\b(?:size|taille|to|[àa]) (\d{1,2})(?: (?:points?|pixels?|px|pt))?(?!\w|[ .,]?\d)", _I)

_HIDE = re.compile(
    r"\b(?:close|hide|dismiss|remove|clear|get rid of|take away|take off|put away|ferme[rz]?|cache[rz]?|enl[èe]ve[rz]?|masque[rz]?)(?:[- ](?:it|that|this|la|le|les|[çc]a))?(?: away)?(?!\w)|\b(?:go|goes) away\b|\bi(?:'ve| have)? (?:have )?(?:read|finished reading) (?:it|that)\b", _I
)
_SHOW = re.compile(
    r"\b(?:bring|get|put|have) (?:it |them |that )?back(?: up)?(?: again)?(?!\w)|\b(?:show|give|display|write|open)(?: (?:me|it|us))*(?: (?:again|back|once more))?(?!\w)|\b(?:remontre|r[ée]affiche|remets|affiche|montre)(?:[- ](?:moi|la|le))*(?: encore)?(?!\w)|\b(?:again|encore)(?!\w)", _I
)
_KEEP = re.compile(
    r"\b(?:keep|leave|pin|hold|garde|laisse|[ée]pingle)(?:[- ](?:it|that|this|la|le|[çc]a|them))?(?!\w)|\b(?:don't|do not|never) (?:close|hide|remove)(?: it| that)?(?!\w)|\b(?:should|must) stay(?!\w)|\bne (?:la |le )?(?:ferme|cache|enl[èe]ve) pas(?!\w)", _I
)
_THERE = r"(?: (?:there|here|open|on (?:the |my )?screen|up|visible|l[àa]|ouverte?|affich[ée]e?|[àa] l'[ée]cran|for (?:now|later)|for a while))*"
_NEXT = re.compile(r"(?:(?:show me |give me |go to |read |and |then |et |montre[- ]moi )*(?:the )?(?:next(?: (?:page|part|box|one))?|rest|la suite|suite|suivante?|(?:la )?page suivante|le reste)|continue|go on|turn the page|scroll(?: down)?|tourne la page|more)(?: of (?:it|BOX|that))?", _I)
_PREVIOUS = re.compile(r"(?:(?:show me |go (?:back )?to )*(?:the )?(?:previous|last|first)(?: (?:page|part|box))|go back|scroll up|(?:la )?page (?:pr[ée]c[ée]dente|d'avant))(?: of (?:it|BOX|that))?", _I)
_BETTER = re.compile(
    r"\b(?:(?:look(?:s|ing)? )?(?:better|nicer|prettier|cooler|good|nice|cool|cute|modern|beautiful|cleaner|more (?:beautiful|modern|readable|stylish|professional))|ugl(?:y|ier)|improve(?: the)?(?: (?:look|design|style))?|redesign|(?:don't|do not|didn't) (?:really )?like(?: how)?|hate|awful|horrible|plus (?:belle?|jolie?|beau|lisible|moderne)|mieux|moche|laide?|am[ée]liore[rz]?|j'aime pas|je n'aime pas)(?!\w)", _I
)
_CHANGE = re.compile(r"\b(?:change|changing|another|different|other|new|modify|customi[sz]e|edit|adjust|somewhere else|elsewhere|move|moving|autres?|changer?z?|modifie[rz]?|nouvelles?|ailleurs|d[ée]place[rz]?|bouge[rz]?)(?!\w)", _I)
_FILL = re.compile(
    r"\b(?:okay|ok|so|please|alright|all right|now|right now|just|then|and|or|but|no|yes|yeah|hey|well|um|uh|like|also|too|maybe|actually|instead|again|still|apollo|freefall|can|could|would|will|you|i|i'd|i'm|i am|we|want|need|wish|prefer"
    r"|like to|let's|let|to|be|is|it's|are|it|its|this|that|them|they|there|the|a|an|my|of|for|me|in|with|on|at|by|have|has|having|make|makes|put|set|turn|switch|give|get|use|using|do|does|write|written|display|show|see|have it|go|try|move|moved|change"
    r"|size|sizes|colou?rs?|colou?red|style|look|looks|looking|design|appearance|mode|theme|screen|side|part|corner|corners|background|text|texts|letters?|writing|font|fonts|box|bubble|messages?|way|much|lot|lots|bit|little|more|very|really|even|far|super|less|twice|double|slightly"
    r"|what|how|when|because|cause|thing|things|enough|your|yours|from|as|if|should|think|think that|right|good|first|one|ones|instead of|same|not|don't|time|today|always|only|all|both|everything|globally|overall|for now|read|reading|BOX|LETTERS"
    r"|bon|alors|donc|maintenant|stp|s'il te pla[iî]t|peux|peux-tu|tu|je|j'ai|veux|voudrais|que|qu'|mets?|mettre|met|les?|la|l'|l|en|sur|un|une|du|de|des|et|ou|est|sont|c'est|soit|sois|fais|faire|rends?|rendre|passe|[ée]cris|[ée]cran|taille|couleurs?|fond|texte|police|lettres?|[ée]criture|bulle|bo[iî]te|avec|dans|moi|me|ce|cette|[çc]a|comme|plut[ôo]t|aussi|encore|peu|beaucoup|trop|plus|non|oui|euh|elle|il|ils|elles|soient|toujours|vraiment|bien)\b",
    _I,
)


def _plain(said: str) -> str:
    said = " ".join(re.sub(r"[^\w'’:#\- ]", " ", said.replace("’", "'").replace("%", " percent ")).split())
    return re.sub(r"\b(?:wide|why|wight|wife|wait|why it) (?=background\b)", "white ", said, flags=_I)  # as it was heard


def _left(said: str) -> list[str]:
    return re.findall(r"[^\W\d_][\w'-]+", _FILL.sub(" ", said))


def _named(said: str) -> tuple[str, bool, bool]:
    """The sentence with BOX for its names; whether it is named for sure, and
    whether only as "your message", "your text"."""
    out, strong = _STRONG.subn(" BOX ", said)
    out, letters = _LETTERS.subn(lambda m: " LETTERS " if re.match(r"your|ton|ta|tes", m[0], _I) else m[0], out)
    out, weak = _WEAK.subn(" BOX ", out)
    mine = re.search(r"\bLETTERS\b", out) is not None
    return " ".join(out.split()), bool(strong), bool(weak) or mine


def changes(said: str) -> tuple[list[str], str]:
    """What the app is told, and what is left of the sentence."""
    out, said = _exactly(said)
    moved = any(o.startswith(("at ", "nudge ")) for o in out)
    for way, words in _WAYS_RE:
        if way.search(said):
            said = way.sub(" ", said)
            out.append(words)
            if words in ("reset", "undo"):
                break
    if m := _SIZE_IS.search(said):
        out.append(f"size {m[1]}")
        said = said[: m.start()] + " " + said[m.end() :]
    for way, sign in ((_BIGGER, "+"), (_SMALLER, "-")):
        if m := re.search(rf"\b(?:({_LITTLE}) )?(?:(?:{_MUCH} )*({_MUCH}) )?{way}(?!\w)(?: (?:{_MUCH})(?!\w))?", said, _I):
            strong = bool(m[2]) and not m[1] or re.search(rf"\b(?:{_MUCH})$|huge", m[0], _I)
            out.append(f"size {sign}{sign if strong else ''}")
            said = said[: m.start()] + " " + said[m.end() :]
            said = re.sub(rf"\b{way}(?!\w)", " ", said, flags=_I)
            break
    colors, said = _colors(said)
    if colors:
        out.append(colors)
    for name, font in FONTS.items():
        sure = font not in ("times", "impact", "ink", "consolas", "georgia") or re.search(rf"\b{_FONT}\b|\b(?:new roman|sans)\b", said, _I)
        if sure and (m := re.search(rf"\b(?:in |to |with |en )?(?:{name})(?: (?:font|police|letters))?(?!\w)", said, _I)):
            out.append(f"font {font}")
            said = said[: m.start()] + " " + said[m.end() :]
            break
    else:
        if m := re.search(rf"\b(?:another|a different|the next|a new|une autre|other) (?:font|police|typeface)(?!\w)", said, _I):
            out.append("font next")
            said = said[: m.start()] + " " + said[m.end() :]
    up = across = ""
    found = False
    # "Can you put it to the top again? Top center": said twice, the last one counts.
    while not moved and (m := _PLACE.search(said)) and (m[1].casefold() not in ("up", "down") or m[2] or re.search(r"\b(?:move|put|bring|place|BOX)\b", said)):
        sides = {_SIDE[s.casefold()] for s in (m[1], m[2]) if s}
        up = next((s for s in ("top", "bottom") if s in sides), "" if sides == {"middle"} and across else up)
        across = next((s for s in ("left", "right") if s in sides), "" if "middle" in sides else across)
        found = True
        said = said[: m.start()] + " " + said[m.end() :]
    if found:
        out.append("place " + ("-".join(filter(None, (up, across))) or "middle"))
    return out, said


# ---------------------------------------------------------------- a request


class Taste(Question):
    """"Make it look better": what would be better is the user's to say."""

    def answer(self, text: str):
        if (found := super().answer(text)) is not None or is_no(text):
            return found
        found, left = changes(_plain(text))
        if found and not _left(left):
            return f"Your message box: {text}"
        return None


def _ask(about: str, french: bool) -> Taste:
    if about == "colors":
        if french:
            return Taste("Quelles couleurs ?\n1. Noir sur blanc\n2. Blanc sur bleu\n3. Jaune sur noir\nOu dites les vôtres.", [("noir sur blanc", "Your message box: black on white"), ("blanc sur bleu", "Your message box: white on blue"), ("jaune sur noir", "Your message box: yellow on black")])
        return Taste("Which colours?\n1. Black on white\n2. White on blue\n3. Yellow on black\nOr say your own.", [("black on white", "Your message box: black on white"), ("white on blue", "Your message box: white on blue"), ("yellow on black", "Your message box: yellow on black")])
    if about == "place":
        if french:
            return Taste("Où ?\n1. À gauche\n2. À droite\n3. En bas\nOu dites un autre endroit.", [("à gauche", "Your message box: on the left"), ("à droite", "Your message box: on the right"), ("en bas", "Your message box: at the bottom")])
        return Taste("Where?\n1. On the left\n2. On the right\n3. At the bottom\nOr name another place.", [("on the left", "Your message box: on the left"), ("on the right", "Your message box: on the right"), ("at the bottom", "Your message box: at the bottom")])
    if about == "size":
        if french:
            return Taste("Plus grand ou plus petit ?", [("plus grand", "Your message box: bigger"), ("plus petit", "Your message box: smaller")])
        return Taste("Bigger or smaller?", [("bigger", "Your message box: bigger"), ("smaller", "Your message box: smaller")])
    if french:
        return Taste("Qu'est-ce que je change ?\n1. Des lettres plus grandes\n2. Les couleurs\n3. La police\n4. L'endroit\nOu dites-le avec vos mots.", [("lettres plus grandes", "Your message box: bigger"), ("les couleurs", "change the colors of your message box"), ("la police", "Your message box: another font"), ("l'endroit place", "move your message box somewhere else")])
    return Taste("What should I change?\n1. Bigger letters\n2. The colours\n3. The font\n4. The place\nOr say it in your own words.", [("bigger letters size", "Your message box: bigger"), ("colours colors color", "change the colors of your message box"), ("font letters", "Your message box: another font"), ("place position", "move your message box somewhere else")])


_ONLY_A_BOX = re.compile(
    r"\b(?:(?:top|bottom|upper|lower)[- ](?:cent(?:er|re)|middle)|(?:cent(?:er|re)|middle) (?:of the |at the |on the )?(?:top|bottom)|(?:en haut|en bas) au (?:milieu|centre)|(?:au )?(?:milieu|centre) (?:en |du )?(?:haut|bas)|\d+ ?percent (?:to|from|of|vers|[àa]) )", _I
)
# Programs in which "it" is a thing of theirs that has a place.
_HAS_THINGS = re.compile(r"blender|godot|unity|roblox|freecad|blockbench|creality|paint|photoshop|gimp|powerpoint|word|excel|onenote|figma|inkscape|resolve|obs", _I)


def read(said: str, before: str = "", app: str = "") -> Intent | Question | None:
    """What a sentence wants of the box: what to tell the app, a question back,
    or None when it is about something else."""
    from .drafts import is_french

    now = time.monotonic()
    text = _plain(said)
    if not text or len(text.split()) > 34:
        return None
    text, strong, weak = _named(text)
    going = now - state.at < GOES_ON_S
    shown = bool(state.said[0]) and now - state.said[1] < 600
    french = is_french(said) or bool(re.search(r"\b(?:ta|tes|ton) (?:bulle|bo[iî]te|messages?|texte|cadre)|[éèçà]", said, _I))
    # Hide, show, keep, next: only of the box itself, and nothing more is said.
    bare = _THE_BOX.sub(" BOX ", text) if shown or going else text
    has = "BOX" in bare
    said_it = has or going
    if m := _KEEP.search(bare):
        rest = re.sub(_THERE + "$", "", (bare[: m.start()] + " " + bare[m.end() :]).strip(), flags=_I)
        if said_it and not _left(rest) and (has or re.search(_THERE[:-1] + "+$", bare, _I)):
            return Intent("box", "keep")
    if has and (m := _HIDE.search(bare)) and not _left(bare[: m.start()] + " " + bare[m.end() :]):
        return Intent("box", "hide")
    if has and (m := _SHOW.search(bare)) and re.search(r"\b(?:back|again|last|remets|remontre|r[ée]affiche|encore|dernier|derni[èe]re)\b", said, _I):
        if not _left(re.sub(r"\b(?:last|derni[èe]re?|previous)\b", " ", bare[: m.start()] + " " + bare[m.end() :], flags=_I)):
            return Intent("box", "show")
    long = len(state.said[0]) > _PAGES and now - state.said[1] < 300
    turn = " ".join(re.sub(r"^(?:(?:okay|ok|and|please|now|et)\b ?)+|(?: please| now)+$", "", bare, flags=_I).split())
    if (has or long) and _PREVIOUS.fullmatch(turn):
        return Intent("box", "previous")
    if (has or long) and _NEXT.fullmatch(turn):
        return Intent("box", "next")

    if not (strong or weak or going):
        # "Black text on white", with his words in sight and no page to write in front.
        found, left = changes(text)
        if shown and len(found) == 1 and found[0].startswith("colors #") and " -" not in found[0] and not _left(left) and re.search(rf"\b{_ON_TEXT}\b", text, _I) and not _WRITERS.search(app or ""):
            return Intent("box", found[0])
        # "Put it to the top again, top center", "25% to the right": no window
        # goes there, and a tab nobody had named was clicked (real Brave).
        if found and not _left(left) and not _HAS_THINGS.search(app or "") and _ONLY_A_BOX.search(text) and all(o.startswith(("at ", "place ")) for o in found):
            return Intent("box", "; ".join(found))
        return None
    if going and not (strong or weak) and len(text.split()) > 24:
        return None
    if re.search(r"\b(?:translate|traduis|send|envoie|summari[sz]e|what (?:did|do|does|is|was)|why|who|pourquoi|qui|read (?:it|them)? ?(?:out|aloud)|repeat|r[ée]p[èe]te)\b", text, _I) and not strong:
        return None
    found, left = changes(text)
    words = _left(left if strong else re.sub(r"\b(?:i (?:mean|meant|said|want)|(?:mean|not|but|like|said|then|okay|je (?:veux dire|voulais dire)|mais|genre))\b", " ", left, flags=_I))
    if found and len(words) <= (2 if strong else 0):
        # "Make your box bigger and open Steam" is two requests.
        if words and re.search(r"\b(?:open|close|launch|play|click|search|type|scroll|ouvre|ferme|lance|joue|cherche|clique)\b", " ".join(words), _I):
            return None
        return Intent("box", "; ".join(found))
    if found:
        return None
    better, change = _BETTER.search(left), _CHANGE.search(left)
    rest = _left(_CHANGE.sub(" ", _BETTER.sub(" ", left)))
    if (better or change) and len(rest) <= (2 if strong else 0) and (strong or weak or better or re.search(r"\b(?:colou?rs?|couleurs?|size|taille|font|police)\b", text, _I)):
        about = "" if better else "colors" if re.search(r"\b(?:colou?rs?|couleurs?)\b", said, _I) else "place" if re.search(r"\b(?:move|moving|elsewhere|somewhere else|place|position|ailleurs|d[ée]place|bouge|endroit)", said, _I) else "size" if re.search(r"\b(?:size|taille)\b", said, _I) else ""
        if about == "" and re.search(r"\b(?:font|police)\b", said, _I):
            return Intent("box", "font next")
        return _ask(about, french)
    if strong and not found and re.search(r"\b(?:power|control|able|abilit\w+|capab\w+|manage|handle|options?|what can (?:you|i)|pouvoir|contr[ôo]le\w*|capable)\b", said, _I) and not re.search(r"\b(?:open|close|launch|click|search)\b", said, _I):
        return _ask("", french)  # "you need more power on your text box": this is what can be done with it
    if strong and re.search(r"\b(?:i (?:was|am|'m)|i'm|i meant?|je parl\w+|not (?:the|that|this)|about)\b", text, _I) and len(rest) <= 4:
        # "I was talking about the messages you write": the request before was meant for the box.
        found, left = changes(_named(_plain(before))[0])
        if found and not going:
            return Intent("box", "; ".join(found))
        return _ask("", french)
    return None


_THEN = re.compile(r"[,.;]? (?:and then|and also|and|then|et puis|puis|et)[ ,]+|[.;] ", _I)


def first(said: str, before: str = "", app: str = "") -> tuple[Intent | Question, str] | None:
    """The box, and what else is asked in the same breath: "make your text
    bigger and open Steam"."""
    if (whole := read(said, before, app)) is not None:
        return whole, ""
    if len(said.split()) > 40:
        return None
    for m in _THEN.finditer(said):
        a, b = said[: m.start()], said[m.end() :].strip()
        if len(b.split()) > 1 and (mine := read(a, before, app)) is not None and isinstance(mine, Intent):
            return mine, b
    return None


# "Open Steam" ... "put it on the left": it is Steam now.
_ELSE = re.compile(r"\b(?:open|close|launch|start|go (?:to|on|in|into|back)|switch|click|play|pause|search|look|minimi[sz]e|maximi[sz]e|scroll|type|write|read|delete|ouvre|ferme|lance|va|vas|clique|joue|cherche|r[ée]duis|[ée]cris|lis)\b", _I)


def heard(said: str, app: str = "") -> None:
    """Each thing the user says: whether "it" may still be the box."""
    if state.at > float("-inf") and _ELSE.search(said) and read(said, "", app) is None:
        state.at = float("-inf")


_WRITERS = re.compile(r"word|excel|powerpoint|onenote|libre|writer|blender|photoshop|gimp|paint|figma|canva|notepad|code|docs", _I)


def about(said: str) -> bool:
    """Said to him, whoever else is in the room: it is his own box."""
    return read(said) is not None


# ------------------------------------------------------------------ and done

_TOLD = {
    "size +": ("Bigger", "Plus grand"), "size ++": ("Much bigger", "Beaucoup plus grand"), "size -": ("Smaller", "Plus petit"), "size --": ("Much smaller", "Beaucoup plus petit"),
    "width +": ("Wider", "Plus large"), "width -": ("Narrower", "Moins large"), "reset": ("Back to normal", "Comme au début"), "undo": ("As it was before", "Comme avant"), "swap": ("The other way round", "Inversé"),
    "bold on": ("Bold", "En gras"), "bold off": ("Not bold", "Plus de gras"), "solid 1": ("Solid", "Opaque"), "solid -": ("A bit see-through", "Un peu transparent"), "round +": ("Rounder", "Plus arrondi"), "round 4": ("Square corners", "Coins carrés"),
    "font next": ("Another font", "Une autre police"), "hide": ("Closed my message", "Message fermé"), "show": ("Here it is again", "Le revoilà"), "keep": ("It stays there until you close it", "Il reste là jusqu'à ce que vous le fermiez"),
    "next": ("The next page", "La page suivante"), "previous": ("The page before", "La page d'avant"),
}  # fmt: skip


def told(words: str, french: bool = False) -> str:
    out = []
    for part in words.split("; "):
        if part in _TOLD:
            out.append(_TOLD[part][french])
        elif part.startswith("colors"):
            out.append("Ces couleurs" if french else "New colours")
        elif part.startswith(("place", "at ", "nudge")):
            out.append("Je vous écris ici" if french else "I write to you here")
        elif part.startswith("font"):
            out.append("Une autre police" if french else "Another font")
        else:
            out.append("C'est changé" if french else "Changed")
    done = ", ".join([out[0], *(o[0].lower() + o[1:] if o[:2] not in ("I ", "Je") else o for o in out[1:])])
    if words in ("hide", "show", "keep", "next", "previous"):
        return done + "."
    return f"{done}. {'Voici à quoi ressemblent mes messages maintenant.' if french else 'This is how my messages look now.'}"


async def run(session, intent) -> str:
    """The app changes its box; what it says is shown in the new look."""
    state.at = time.monotonic()
    await session.emit("computer.label.updated", label="Apollo", detail=f"box:{intent.text}"[:300])
    from .drafts import is_french

    return told(intent.text, is_french(getattr(session, "asked_words", "") or ""))


__all__ = ["first", "Taste", "about", "changes", "forget", "heard", "read", "run", "told", "wrote"]
