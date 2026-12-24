"""Slips of a French speaker and of speech recognition, put right before a
request is read: "make him jump more high", "had a coin", "drill a whole".

Only what cannot be meant otherwise in the program in front: a hole is a whole
in FreeCAD, not in a letter. What is to be written, sent, looked up or
remembered stays word for word."""

from __future__ import annotations

import re

_I = re.I
_COLOUR = r"(?:light |dark )?(?:red|blue|green|yellow|orange|purple|pink|black|white|gr[ae]y|brown)"
_NUMBER = r"(?:\d+(?:[.,]\d+)?|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|a hundred)"

# The user's own words follow: they are not touched.
_CONTENT = re.compile(
    r"^(?:(?:okay|ok|so|now|then|and|please|can you|could you|apollo)[\s,]+)*(?:tell|write|type|say|send|reply|answer|respond|search|google|look up|note|remind|ask|translate|spell|define|dictate|correct|message|text|call|name|rename|find|save .* as|what does|what is the meaning"
    r"|dis|[ée]cris|r[ée]ponds|cherche|note|rappelle|traduis|demande)\b|[\"“«]|\b(?:that says|saying|called|named|with the (?:text|words?))\b",
    _I,
)

_MORE = {
    "high": "higher", "low": "lower", "big": "bigger", "large": "larger", "small": "smaller", "fast": "faster", "quick": "quicker", "slow": "slower", "long": "longer", "short": "shorter", "wide": "wider", "thick": "thicker", "thin": "thinner",
    "tall": "taller", "deep": "deeper", "loud": "louder", "quiet": "quieter", "dark": "darker", "bright": "brighter", "light": "lighter", "strong": "stronger", "round": "rounder", "easy": "easier", "hard": "harder", "near": "nearer", "far": "further",
}  # fmt: skip
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_ONES = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
_VERB = r"(?:make|flip|hollow|turn|rotate|delete|remove|erase|move|put|copy|cut|mirror|resize|scale|paint|colou?r|center|centre|double|drag|hide|show|close|open|save|undo|export|print|select|lift|drop|round|rename|duplicate)"

_FIRST_WORDS = (  # also before the user's own words
    (r"^what (?:our|hour|hours) (?:is|his) it\b", "what time is it"),
    (r"^remember me (to|that|in|at)\b", r"remind me \1"),
)
_ANYWHERE = (
    (rf"\bmore ({'|'.join(_MORE)})\b", lambda m: _MORE[m[1].casefold()]),
    (rf"\b({_VERB}) (?:eat|heat|hit)\b(?! (?:the|a|an|on)\b)", r"\1 it"),
    (r"\bbeeg(er)?\b", r"bigg\1"),
    (r"\b(how (?:big|large|long|wide|high|tall|much|old|heavy)|what (?:time|day|size|colou?r)) his (it|that|this)\b", r"\1 is \2"),
    (r"^(make|let) (.{2,30}) going (faster|slower|higher|lower|up|down|left|right)\b", r"\1 \2 go \3"),
    (r"^(?:take|make|do) (?:a |the )?screen$", "take a screenshot"),
    (r"^(?:put|launch) (?:the |some |a )?music$|^i want to (?:listen|hear)(?: to)? (?:some |the )?music$", "play music"),
    (r"^mute the song$", "mute"),
    (r"^(?:put|set|make) the (volume|sound) (higher|louder|up)$", "turn it up"),
    (r"^(?:put|set|make) the (volume|sound) (lower|quieter|down)$", "turn it down"),
    (r"^(open (?:the |my )?(?:note ?pad|word|wordpad|paint).{0,3}) and right (?=\w)", r"\1 and write "),
    (r"^(?!(?:scroll|go) down$)(?:scroll|go) (?:in |to )?(?:the )?down(?: (?:of|in|on) (?:the|this) page)?$", "scroll down"),
    (r"^(?:scroll|go) (?:in |to )?(?:the )?up(?: (?:of|in|on) (?:the|this) page)$", "scroll up"),
    (r"^come back$", "go back"),
    (r"^open (?:the |my )?parameters$", "open the settings"),
    (r"^(open|close|launch|start) the (?:browser|program|app|application|software|game) (brave|chrome|firefox|edge|opera|discord|spotify|steam|blender|godot|free ?cad|paint|notepad|word|excel)$", r"\1 \2"),
    (r"^(copy|cut) (it|this|that) and past(?: it)?$", r"\1 \2 and paste it"),
    (r"^past (it|this|that|here)$", r"paste \1"),
)
_MAKING = (  # Paint, FreeCAD, Blender, Godot
    (rf"^had (an?|another|one|some|{_NUMBER}) ", r"add \1 "),
    (r"^(make|paint|colou?r|turn) (.{2,40}) (?:read|wed|rad)$", r"\1 \2 red"),
    (r"^(make|paint|colou?r|turn) (.{2,40}) (?:bleu|blew|blow)$", r"\1 \2 blue"),
    (r"\byello\b", "yellow"),
    (rf"^(draw|add|erase|delete|remove|put|make) (an?|the) (?!background\b|text\b|it\b)([a-z]{{3,14}}) ({_COLOUR})$", lambda m: m[0] if m[1].casefold() == "make" and m[2].casefold() == "the" else f"{m[1]} {'a' if m[2].casefold() == 'an' else m[2]} {m[4]} {m[3]}"),
    (r"\b(in|at|to) the (?:medal|meddle|metal|needle)$", r"\1 the middle"),
    (r"\b(put|place|drop|stand|lay) (.{2,30}) on the (?:flour|flower|flaw)$", r"\1 \2 on the floor"),
    (r"^cut (it|this|that|the [a-z]+) (?:in|into) (?:to|too|tow)$", r"cut \1 in two"),
)
_PROGRAMS = (
    (
        re.compile(r"paint", _I),
        (
            (r"^(?:drew|drawl|drawn|drow|draws|joe|true) (?=an? |the |two |three |some |me )", "draw "),
            (r"^draw to (?=\w+s\b)", "draw two "),
            (r"\b(draw|put|add) (an?) wed\b", r"\1 \2 red"),
            (rf"\b(draw|put|add) (an?|two|three|four) ((?:big |small |little |{_COLOUR} )*)(?:scare|squares?d|squire)(s?)\b", r"\1 \2 \3square\4"),
            (rf"\b(draw|put|add) (an?|two|three|four) ((?:big |small |little |{_COLOUR} )*)(?:serkle|circuit|sir call|sickle|cercle)(s?)\b", r"\1 \2 \3circle\4"),
            (rf"\b(draw|put|add) (an?) ((?:big |small |little |{_COLOUR} )*)(?:hurt|hart|art)\b", r"\1 \2 \3heart"),
            (rf"\b(draw|put|add) (an?|the) ((?:big |small |little |{_COLOUR} )*)(?:son|sum|some)\b", r"\1 \2 \3sun"),
            (rf"\b(draw|put|add) (an?) ((?:big |small |little |{_COLOUR} )*)(?:three|free)\b", r"\1 \2 \3tree"),
            (r"^right (?=.+ (?:in|at|on|under|above|below|next to) the )(?!click)", "write "),
            (r"^start a new (?:paint|painting)$", "start a new picture"),
        ),
    ),
    (
        re.compile(r"freecad", _I),
        (
            (r"^((?:drill|make|bore|punch|cut|add|put) .{0,60}?)\b(?:whole|hall|haul|hold)(s?)(?= (?:in|through|of|on|at|next)\b|$)", r"\1hole\2"),
            (r"\b(round|chamfer|smooth|bevel|soften)( off)? (all )?(the )?(?:hedges|ages|edge is|hedge)\b", r"\1\2 \3\4edges"),
            (rf"\b({_NUMBER}) (?:tits|tease|teats|tea|tits|teeths|tooths|teas)\b", r"\1 teeth"),
            (rf"\b({_NUMBER}(?: ?mm)?) (?:whites?|why|wives|wild)$", r"\1 wide"),
            (rf"\b({_NUMBER}(?: ?mm)?) (?:eye|hi|tail|tale|tool)$", r"\1 tall"),
            (r"^export it for (?:printing|print) (?:in )?(?:three|3) ?d$|^export it for (?:the )?(?:three|3) ?d printer$", "export it for printing"),
            (r"^(?:turn|lay|put) (it|this|that) on (?:the|its) side$", r"lay \1 on its side"),
            (rf"\b({'|'.join(_TENS)})(?:[- ]({'|'.join(_ONES)}))?\b", lambda m: str(_TENS[m[1].casefold()] + _ONES.get((m[2] or "").casefold(), 0))),
        ),
    ),
    (
        re.compile(r"godot", _I),
        (
            (r"^(run|start|stop|play|launch|restart|close) (the |my )?(?:gain|came|gate|gains|gang|games|cane|dame)$", r"\1 \2game"),
            (r"^(save|open|run|play|close) (the |my |this )?(?:seen|sin|scenes|cine|sen)$", r"\1 \2scene"),
            (r"\bennem(y|ies)\b", r"enem\1"),
            (r"\b(?:who|that|which) follow me\b", "that follows me"),
            (r"^(?:why (?=it )|(?:why )?(?!it ))((?:the |my )[a-z]+|he|it) (?:do not|don't|dont|doesn't|does not|can't|cannot|not) (move|jump|walk|run|shoot|fall|work|die|stop|turn|collide)(?:s|ing)?(?: any ?more)?$", r"why doesn't \1 \2"),
            (r"\bi (?:am |'m )?(?:dead|died|dye|dies)$", "i die"),
        ),
    ),
)


def _ready(rules):
    return tuple((re.compile(pattern, _I), by) for pattern, by in rules)


_FIRST_WORDS = _ready(_FIRST_WORDS)
_ANYWHERE = _ready(_ANYWHERE)
_MAKING = _ready(_MAKING)
_PROGRAMS = tuple((which, _ready(rules)) for which, rules in _PROGRAMS)
_MAKERS = re.compile(r"paint|freecad|blender|godot", _I)


def mended(text: str, front: str = "") -> str:
    """`text` with its slips put right, or `text` itself."""
    said = " ".join(text.replace("’", "'").split())
    end = re.search(r"[\s.!?,]*$", said)[0]
    new = said = said[: len(said) - len(end)]
    if not said or len(said) > 160:
        return text
    rules = list(_FIRST_WORDS)
    if not _CONTENT.search(said):
        rules += _ANYWHERE
        if _MAKERS.search(front):
            rules += _MAKING
        for which, its in _PROGRAMS:
            if which.search(front):
                rules += its
    elif re.search(r"paint", front, _I):  # "write hello at the medal"
        rules += [r for r in _MAKING if "medal" in r[0].pattern]
    for pattern, by in rules:
        new = pattern.sub(by, new)
    return text if new == said else new + end
