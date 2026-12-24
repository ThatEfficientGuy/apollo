"""What a request asks for, read from its words alone.

A planner sees the whole screen, and a small one mixes up what it reads there
with what it was told. These rules hold it to the request (user reports):

- `uninvited_type`: "Pen Notepad" opened Notepad and then wanted to type "Pen
  Notepad" into it;
- `met`: a request for one thing is over once that thing is done. The planner
  took up to 37 s of extra turns to say so, or did it again.

Both are cautious: a request with a second part, or words they do not know,
is left to the planner."""

from __future__ import annotations

import re

_I = re.I
_LEAD = re.compile(
    r"^(?:(?:okay|ok|so|please|now|then|just|alright|um+|uh+|hey|freefall|apollo|can you|could you|would you|will you"
    r"|i want you to|i need you to|i(?:'d| would) like you to|go ahead and"
    r"|bon|alors|donc|tu peux|peux[- ]tu|je veux que tu|s'il te pla[iî]t)[\s,]+)+",
    _I,
)
_TAIL = re.compile(r"(?:[\s,]+(?:please|now|for me|again|thanks|thank you|s'il te pla[iî]t|stp))+$", _I)
_MORE = re.compile(r"\b(?:and|then|after|before|until|et|puis|ensuite)\b|[,;]", _I)
_OPEN = re.compile(r"^(?:open|re-?open|launch|start|bring up|go to|go on|ouvre[sz]?|lance[sz]?|va sur)\s+(.+)$", _I)
_WRITE = re.compile(r"^(?:type|write|enter|put|tape[sz]?|écri[st]|écrivez)\s+(.+)$", _I)
_INTO = re.compile(r"\s+(?:in|into|on|inside|dans|sur)\s+(?:the |my |a |le |la |mon |ma )?[\w .'-]{2,40}$", _I)
# Requests that are over without a letter typed.
_NO_TEXT = re.compile(
    r"^(?:close|quit|exit|press|click|double[- ]click|right[- ]click|scroll|minimi[sz]e|maximi[sz]e|move|drag|focus"
    r"|switch|ferme[sz]?|clique[sz]?|appuie[sz]?)\b",
    _I,
)
_ABOUT_TEXT = re.compile(
    r"\b(?:type|write|enter|search|find|look|text|word|letters?|name|rename|say|fill|number|value|tape|écri\w*|cherche)\b", _I
)
# "The page about cats", "a file in Notepad": more than a name to open.
_WHICH = re.compile(r"\b(?:in|on|with|to|about|for|of|from|by|at|latest|last|first|next|dans|avec|sur|de|pour)\b", _I)
_SAME_AGAIN = re.compile(r"\b(?:again|twice|times|forms?|fields?|boxes|sign up|register|confirm|each|every|both|all|formulaire|champs?|repeat|several|copies|lines?|more|encore|fois)\b", _I)
_FILLER = frozenset(
    "the a an my this that app application program browser website site page web window folder up le la les un une mon ma"
    " appli navigateur dossier".split()
)


def _core(request: str) -> str:
    text = " ".join(request.replace("’", "'").split()).strip(" .!?")
    return _TAIL.sub("", _LEAD.sub("", text)).strip(" .!?,")


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def single(request: str) -> bool:
    """One thing to do: no "and", "then" or comma."""
    core = _core(request)
    return bool(core) and len(core) <= 200 and not _MORE.search(core)


def _names(request: str) -> set[str] | None:
    """The words that name what to open, when opening is the whole request."""
    core = _core(request)
    m = _OPEN.match(core)
    if m is None or not single(request) or _ABOUT_TEXT.search(m[1]) or _WHICH.search(m[1]):
        return None
    words = {w for w in re.split(r"[\W_]+", m[1].casefold()) if w} - _FILLER
    return words if 0 < len(words) <= 4 else None


def uninvited_type(request: str, text: str, opened: bool = False) -> bool:
    """True when typing `text` cannot be what the user asked for: the request
    itself, or anything at all for a request that needs no typing."""
    if len(_letters(text)) >= 4 and _letters(text) in {_letters(request), _letters(_core(request))}:
        return True
    if not single(request):
        return False
    core = _core(request)
    if _NO_TEXT.match(core) and not _ABOUT_TEXT.search(core):
        return True
    return opened and _names(request) is not None


# Typing asks for no more than typing: what a form does with it is a second
# request. "Put Bob as the name" pressed Save.
_ONLY_WRITES = re.compile(
    r"^(?:type|write|put|enter|fill|clear|empty|erase|replace|tape[sz]?|écri[st]|écrivez|remplis|mets|vide|efface|remplace)\b", _I
)
_COMMITS = re.compile(
    r"\b(?:save|submit|send|post|publish|pay|buy|order|check ?out|delete|remove|sign ?up|register|subscribe|apply|confirm|reset"
    r"|enregistrer|envoyer|publier|payer|acheter|commander|supprimer|s'inscrire|valider|confirmer)\b",
    _I,
)
_ASKS_TO_COMMIT = re.compile(
    r"\b(?:sav\w*|submit\w*|send\w*|post\w*|publish\w*|pay\w*|buy\w*|order\w*|check ?out|delet\w*|remov\w*|sign|register\w*|subscrib\w*|appl\w+|confirm\w*"
    r"|reset|press\w*|click\w*|hit|button|finish\w*|complete|enregistr\w*|envo\w+|publi\w*|pay\w+|achet\w*|command\w*|supprim\w*|inscri\w*|valid\w*|appui\w*|cliqu\w*|bouton)\b",
    _I,
)
_VIDEOS = re.compile(
    r"\b(?:you ?tube|videos?|vid[ée]os?|watch\w*|songs?|music\w*|play\w*|channel|cha[iî]ne|stream\w*|trailer|clips?|tutorial|tuto\w*|movie|film|episode|podcast|chanson|musique|regard\w*"
    r"|joue\w*|[ée]cout\w*|listen\w*|shorts?|subscri\w*|abonn\w*|creator|youtuber|it|him|her|them)\b",
    _I,
)


# What a press of these does is hard to take back, and a request that wants it
# has a word for it.
_BINDS = (
    (r"add .*\b(?:cart|basket|bag)\b|ajouter au panier|buy|purchase|checkout|check out|place (?:your )?order|pay|acheter|commander", r"add|cart|basket|bag|buy|purchase|order(?!s\b)|check ?out|pay|get|want|ajoute|panier|ach[eè]t|command|pa(?:ie|ye)|prends|veux"),
    (r"delete|remove|erase|supprimer|effacer", r"delet|remov|eras|clear|clean|empty|rid|trash|supprim|efface|enl[eè]v|vide|retir"),
    (r"subscribe|s'abonner", r"subscri|abonn|follow|channel|cha[iî]ne"),
    (r"sign out|log out|se d[ée]connecter", r"sign|log|out|account|d[ée]conn|compte"),
)


def uninvited_press(request: str, name: str) -> bool:
    """A button that saves, sends or deletes, for a request that only writes;
    or one that buys or deletes when nothing of the kind was asked: a search
    for a lamp put the lamp in the cart."""
    for button, asked in _BINDS:
        if re.match(rf"(?:{button})\b", name.strip(), _I):
            return not re.search(rf"\b(?:{asked})|\b(?:press|click|tap|everything|all|button|it|that|clique|appuie|bouton|tout)\b", request, _I) and _said_little(request, name)
    return bool(_ONLY_WRITES.match(_core(request)) and _COMMITS.search(name) and not _ASKS_TO_COMMIT.search(request))


def uninvited_enter(request: str) -> bool:
    """Enter after writing, when only the writing was asked for: in a chat it
    sends. "Go to the family chat and write good night" asked to send it."""
    writes = re.search(r"\b(?:write|type|put|add|draft|[ée]cri[st]|tape|mets|ajoute)\b", request, _I)
    sends = r"\b(?:enter|return|search\w*|find|look|google|reply|answer|respond|tell|ask|text|chat with|say to|run|log ?in|then|lines?|entr[ée]e|cherche\w*|r[ée]pond\w*|dis|demande\w*|lignes?)\b"
    return bool(writes) and not _ASKS_TO_COMMIT.search(request) and not re.search(sends, request, _I)


def _said_little(request: str, name: str) -> bool:
    """No word of the button itself is in the request, but for what it is on."""
    verb = re.match(r"[^\W_]+", name.strip())
    return verb is None or verb[0].casefold() not in request.casefold()


_COMPARES = re.compile(
    r"\b(?:cheap(?:est|er)|least expensive|most expensive|priciest|lowest|highest|best[- ]rated|biggest|smallest|largest|longest|shortest|newest|oldest|less than|more than|under \$?\d"
    r"|(?:le|la|les) (?:moins|plus) (?:ch[eè]re?s?|grande?s?|petite?s?|longue?s?|courte?s?|r[ée]cente?s?))\b",
    _I,
)


def compares(request: str) -> str | None:
    """"The cheapest mug" went for the $9 one next to the $8 one: written down
    first, the numbers are compared right."""
    if not _COMPARES.search(request):
        return None
    return (
        "The request compares things. Make your FIRST line say \"NAME: NUMBER, NAME: NUMBER, so NAME\" with the number you read for each "
        "thing of the kind the user named, one by one, left to right. Only then act on that one."
    )


def all_done(request: str, ran) -> bool:
    """Every part of "search for lamp, then go to the orders page" was done, in
    its order, by what ran: (verb, text or the name of what was pressed)."""
    from . import chain, here

    parts = chain.pieces(_core(request))
    if len(parts) < 2 or re.search(r"\b(?:or|unless|if|except|not|never|until|every|each|all|ou|si|sauf|chaque)\b|n't\b", request, _I):
        return False
    at = 0
    for part in parts:
        wants = []
        for what, name, text in here.readings(part):
            if what == "press" and name != text:
                wants.append(("click", here.words(name)))
            elif what in ("set", "write", "add", "replace", "search") and text:
                wants.append(("type", here.words(text)))
        if m := re.match(r"(?:search|look|cherche|recherche)(?: for| up)? (.+)$", part, _I):
            wants.append(("type", here.words(m[1])))
        found = next(
            (
                i
                for i, (verb, text) in enumerate(ran[at:], at)
                for kind, words in wants
                if words and (verb in ("type", "el_type") and kind == "type" and here.words(text) == words or verb == kind == "click" and set(words) <= set(here.words(text)))
            ),
            None,
        )
        if found is None:
            return False
        at = found + 1
    return True


# Done on the page in front, whatever its address.
_ON_THIS_PAGE = re.compile(
    r"^(?:add|remove|press|click|tap|hit|type|write|put|enter|fill|clear|empty|erase|replace|set|change|choose|select|pick|tick|untick|check|uncheck|scroll|close|copy"
    r"|ajoute|enl[eè]ve|appuie|clique|tape|[ée]cri[st]|mets|remplis|vide|efface|remplace|choisis|s[ée]lectionne|coche|d[ée]coche|descends|remonte|ferme|copie)\b",
    _I,
)
_HOST = re.compile(r"^(?:https?://)?(?:www\.)?([\w-]+)\.", _I)


def uninvited_site(request: str, address: str, page: bool = False) -> bool:
    """YouTube, for a request with nothing to watch in it: a search in a shop
    was sent there, copied from an example in the prompt. With a web page in
    front (`page`), also any site not named for something done on a page: "add
    the blue mug to my cart" opened a shop of the model's own choice."""
    site = _HOST.match(address.strip())
    if page and site and _ON_THIS_PAGE.match(_core(request)) and _letters(site[1]) not in _letters(request):
        return True
    return bool(re.match(r"(?:https?://)?(?:\w+\.)?youtube\.com\b", address.strip(), _I)) and not _VIDEOS.search(request)


def may_repeat(request: str) -> bool:
    """Typing the same words again can be the request: a form that asks for
    the address twice, "again", "three times"."""
    return bool(_SAME_AGAIN.search(request))


def typed_before(request: str, text: str, before: set[str]) -> bool:
    """The same words a second time in one task, and nobody said twice."""
    return len(_letters(text)) >= 4 and text.strip() in before and not may_repeat(request)


_PRESSES = re.compile(
    r"^(?:(?:left )?click|press|tap|hit|push|open|go (?:back )?(?:in(?:to|side)?|to|on)|enter|join|select|choose|pick|show me|clique[sz]?|appuie[sz]?|ouvre[sz]?|va|entre|choisis|s[ée]lectionne)\b", _I
)
_KEYS_OR_MORE = re.compile(r"\b(?:double|twice|times|again|until|tell|what|how|why|find|search|look|read|type|write|fois|cherche|dis)\b", _I)
_COMPOSED = re.compile(r"^(?:write|type|compose|draft|make up|[ée]cri[st]|r[ée]dige|compose|invente)\b", _I)


def one_press(request: str) -> bool:
    """One click is the whole request: "press the conversation called Saving
    Stuff" was clicked three times (user report)."""
    core = _core(request)
    return single(request) and len(core.split()) <= 12 and bool(_PRESSES.match(core)) and not _KEYS_OR_MORE.search(core)


def composed(request: str, text: str) -> bool:
    """`text` is the story that was asked for, and nothing else was."""
    core = _core(request)
    return single(request) and bool(_COMPOSED.match(core)) and not _ASKS_TO_COMMIT.search(core) and len(text.split()) >= 4


def met(request: str, ran) -> str | None:
    """What to tell the user when the lines that ran (verb, text) are the
    whole request: the app is open, the words are typed. None: not known."""
    names = _names(request)
    if names is not None:
        for verb, text in ran:
            if verb == "open" and all(n in _letters(text) for n in names):
                return "Opened " + (re.sub(r"^https?://(?:www\.)?", "", text).rstrip("/") or text)
        return None
    m = _WRITE.match(_core(request))
    if m is None:
        return None
    wanted = {_letters(m[1]), _letters(_INTO.sub("", m[1]))}
    if any(verb in ("type", "el_type") and len(_letters(text)) >= 2 and _letters(text) in wanted for verb, text in ran):
        return "Typed it"
    return None
