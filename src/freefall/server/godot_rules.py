"""Rules of a game that are said in a sentence: "I win when I have all the
coins", "a game over screen", "when I touch the spikes I go back to the start",
"make me shoot with X". Each is a part of in_godot/parts that was played in a
real Godot (NIGHT/tools/godot_wishes.py), so it works the first time, at once,
and "undo" takes it back. What is not here goes to the model, as before."""

from __future__ import annotations

import re

_I = re.I
_ME = r"(?:i|the player|my player|the character|my character|he|she|it|the hero|je|le joueur|il)"
_WHEN = r"(?:when(?:ever)?|if|once|as soon as|every time|each time|quand|si|d[èe]s que)"
_ALL_COINS = rf"{_ME} (?:have|has|had|get|gets|got|collect|collects|collected|take|takes|find|finds|picked up|pick up|ai|a|ramasse|prends|prend)(?: collected| picked up| found| got)? (?:all|every|each)(?: of)?(?: the| my)? (?:single )?coins?|(?:all|every)(?: the| of the| single)? coins? (?:is|are|were|have been|has been) (?:collected|taken|gone|picked up|found)|{_ME} (?:ai|a) (?:toutes les|ramass[ée] toutes les) pi[èe]ces|there are no (?:more )?coins(?: left)?"
_WIN = rf"(?:{_ME} (?:should |can |will |to )?(?:wins?|gagnes?|gagne)(?: the game| the level)?|the (?:game|level) (?:is|should be) (?:won|over|finished|done)|(?:say|show|write|display|tell me|it says|it should say|affiche|dis|[ée]cris) (?:that )?(?:me )?[\"“]?(?P<w>(?:you|i|we) (?:win|won|have won|did it|made it)|victory|well done|congratulations|bravo|gagn[ée]|tu as gagn[ée]|vous avez gagn[ée])!?[\"”]?(?: on (?:the )?screen)?|(?:the )?victory(?: screen)?)"
_BACK = r"(?:(?:should |must |have to |has to |to )?(?:go|goes|be sent|am sent|is sent|get sent|gets sent|are sent|start|starts|restart|restarts|respawn|respawns|be|am|is|come|comes|return|returns|revien[st]|retourne|recommence|repars|repart)(?: back| all the way back| again| over)* ?(?:to|at|from|in|au|du|[àa])? ?(?:the |le |la )?(?:start|beginning|first position|starting (?:point|position|place)|spawn(?: point)?|d[ée]but|d[ée]part)|(?:start|starts|restart|restarts|respawn|respawns) (?:over|again)?)"
_TOUCH = r"(?:touch|touches|hit|hits|fall (?:on|in|into)|falls (?:on|in|into)|step on|steps on|land on|lands on|run into|runs into|walk (?:on|into)|walks (?:on|into)|touche|tombe (?:sur|dans)|marche sur)"
_HURT = r"(?:gets? |is |am |are |be |being |got )?(?:hurt|hit|damaged|touched|attacked|injured|wounded)|(?:take|takes|taking|get|gets|getting) (?:a )?(?:damage|hit)|lose(?:s)? (?:a |one )?(?:life|heart|health)|(?:est |suis )?(?:bless[ée]|touch[ée])|perds? une vie|an enemy (?:touches|hits) (?:me|him|the player)|(?:touch|touches) an enemy"
_PLAYER = r"(?:the |my )?(?:player|character|hero|guy)|me|him|her|it|le joueur|mon personnage"


def _full(pattern: str, t: str) -> re.Match | None:
    return re.fullmatch(pattern, t, _I)


def _seconds(n: str, unit: str | None, number) -> float:
    return number(n) * (60 if (unit or "").casefold().startswith("min") else 1)


# ------------------------------------------ what happens, and when: any order
_NOT_A_RULE = re.compile(r"^(?:what|why|how|who|where|which|is|are|does|do|did|can you (?:tell|explain)|pourquoi|comment|qu|est-ce|combien)\b|n't\b|\b(?:not|never|no longer|without|remove|delete|take away|get rid|instead|anymore|stop|enl[èe]ve|supprime|jamais|sans|ne|plus de)\b|\bn'", _I)
_WINS = re.compile(r"\b(?:win|wins|won|winning|victory|gagn\w*|victoire)\b", _I)
_LOSES = re.compile(r"\b(?:game[- ]?over|(?:i|you|he|she|it|player|we) (?:should )?los(?:e|es|t)|perd(?:s|u|ent)?|the game (?:is|should be) over|game ends)\b", _I)
_ALL_THERE = re.compile(r"\b(?:all|every|each|toutes?)\b[\w' ]{0,14}\b(?:coins?|pi[èe]ces?)\b|\bno (?:more )?coins?\b|\blast coin\b|\bcoins? (?:are|is) (?:all )?(?:gone|collected|taken)\b|\bderni[èe]re pi[èe]ce\b", _I)
_FALLS = re.compile(r"\b(?:falls?|fell|falling|tomb\w*|chute)\b", _I)
_DIES = re.compile(r"\b(?:dies?|dead|death|killed|out of lives|no (?:more )?li(?:fe|ves)(?: left)?|meur[ts]|mort|plus de vies?)\b", _I)
_TOUCHES = re.compile(r"\bfalls? (?:in|on|into|onto) (?!the (?:hole|void|water below)\b)|\btombe\w* (?:sur|dans) ", _I)
_LIVES = r"(?:lives|life|hearts?|vies?|c(?:œ|oe)urs?)"
_SHOOTS = re.compile(r"\b(?:shoots?|shooting|fires?|tir(?:e|es|er)|tirez)\b", _I)
_RESTARTS = re.compile(r"\b(?:restarts?|starts? (?:again|over)|play again|recommence\w*|red[ée]marre\w*|relance\w*)\b", _I)
_BY_KEY = re.compile(r"\b(?:with|avec|press(?:es|ing)?|hit(?:s|ting)?|push|using|appuie sur|appuyer sur|touche) (?:on )?(?:the |la )?(?:key |touche |letter )?(?P<key>[b-z]|a(?= key| button| to\b|$|,)|space(?: ?bar)?|espace|enter|shift|control|ctrl)(?: key| button)?\b|^(?:the )?(?P<key2>[a-z])(?: key)? (?:should )?(?=shoots?|fires?|restarts?|starts?|tire|recommence)", _I)
_CLOCK = re.compile(r"\b(?:countdown|time limit|time is up|time'?s up|limit|compte [àa] rebours)\b|\b(?:to|for) (?:win|finish|complete|beat|reach)\b|\bpour (?:gagner|finir|terminer)\b|\bgame over after\b|\b(?:i|you|he|she|we|player) (?:only |just )?(?:have|has) (?:only )?(?:a|one|\d+|\w+) (?:minutes?|seconds?)\b", _I)
_SPACE = {"spacebar": "space", "space bar": "space", "espace": "space", "ctrl": "control"}


def _meant(t: str, number, n: str) -> list[dict] | None:
    """By what happens and when, whatever the order and the words between:
    "you win when all coins are collected", "R restarts the game", "tu perds
    quand tu tombes". A third of 89 plain wordings were understood by whole
    sentences alone (2026-12-24). Only short sentences with both parts, and
    never a question or something that is to go away."""
    if len(t.split()) > 16 or _NOT_A_RULE.search(re.sub(r"\bno (?:more )?(?:coins?|li(?:fe|ves))\b|\bplus de vies?\b", " ", t, flags=_I)) and not re.match(r"(?:can|could) (?:i|he|you|the player)\b", t, _I):
        return None
    key = (m["key"] or m["key2"]).casefold() if (m := _BY_KEY.search(t)) else ""
    key = _SPACE.get(key, key)
    if _WINS.search(t) and _ALL_THERE.search(t):
        return [{"do": "add", "count": 1, "thing": "all coins", "inner": {".": {"words": "=You win!"}}}]
    t = re.sub(r"\b(?:an?|une) (?=(?:minute|second|hour)\b)", "one ", t, flags=_I)
    if m := re.search(rf"(?<![\w-])(?P<n>{n})[ -](?P<u>seconds?|secs?|minutes?|mins?|secondes?)\b", t, _I):
        # "Shoot every 2 seconds", "blink for 3 seconds" are no clocks.
        return [{"do": "time", "seconds": _seconds(m["n"], m["u"], number)}] if _CLOCK.search(t) and not re.search(r"\b(?:every|each|toutes les|for \w+ seconds?$)\b", t, _I) else None
    if _FALLS.search(t) and re.search(r"\b(?:los(?:e|es)|costs?|takes?(?: away)?|perd\w*|co[ûu]te|dies?|meur[ts])\b", t, _I) and (_DIES.search(t) or re.search(rf"\b(?:an?|one|une) {_LIVES}\b", t, _I)) and not _TOUCHES.search(t):
        return [{"do": "needs lives"}, {"do": "ability", "name": "falls", "who": "player"}]
    if _LOSES.search(t) and (_FALLS.search(t) or _DIES.search(t)):
        ops = [{"do": "needs lives"}, {"do": "add", "count": 1, "thing": "game over screen"}]
        if _FALLS.search(t):  # at the first fall, however many lives there are: that was asked for
            ops = [{"do": "needs lives", "count": 1}, ops[1], {"do": "ability", "name": "falls", "who": "player", "harm": 99}]
        return ops
    if key and _SHOOTS.search(t) and not re.search(r"\b(?:enem\w+|ennemis?|monsters?|faster|slower|\w+ times|plus vite)\b", t, _I):
        return [{"do": "ability", "name": "gun", "who": "the player", "key": key}]
    if key and _RESTARTS.search(t):
        return [{"do": "add", "count": 1, "thing": "restart key", "key": key}]
    if m := re.fullmatch(rf"(?:(?:.{{0,24}} )?(?:have|has|a|ai|veux|want|give|gives?|donne|donne[- ](?:lui|moi)|mets|start with|commence avec)(?: (?:him|her|me|lui|moi|the player|le joueur))? )?(?P<n>{n}) {_LIVES}(?: (?:at the start|to start with|au d[ée]but))?", t, _I):
        many = int(number(m["n"]))
        return [{"do": "lives", "count": many}] if 0 < many <= 20 and not re.search(r"\b(?:enem\w+|ennemis?|boss|monsters?)\b", t, _I) else None
    harm = r"(?:hurts?|kills?|damages?|harms?|bless\w*|tue\w*|fait mal [àa])"
    dies = rf"{_ME} (?:should )?(?:dies?|(?:loses?|lose) (?:a |one )?(?:life|heart)|gets? hurt|(?:takes?|gets?) damage|meur[ts]|perds? une vie)"
    if m := re.fullmatch(rf"(?:make |let |have )?(?P<x>(?:the |my |all the |les |la |le )?[\w]+(?: [\w]+)?) (?:should )?{harm}(?: (?:me|him|her|it|the player|my player|le joueur))|(?:make |let )?{dies},? {_WHEN} {_ME} {_TOUCH} (?P<y>[\w' ]{{2,30}})|{_WHEN} {_ME} {_TOUCH} (?P<z>[\w' ]{{2,30}}?),? (?:then )?{dies}|(?:les |la |le )?(?P<v>[\w]+) (?:me|le) (?:tuent?|blessent?|fait mal|font mal)", t, _I):
        who = re.sub(r"^(?:an?|any|une?) ", "the ", next(g for g in m.groups() if g), flags=_I)
        if not re.search(r"\b(?:i|he|she|you|player|character|joueur|je|tu|il)\b", who, _I):
            return [{"do": "ability", "name": "hurts", "who": who}]
    if m := re.fullmatch(rf"(?P<x>[\w' ]{{3,30}}?) (?:should )?(?:me )?(?:sends?|puts?|renvoie(?:nt)?|ram[èe]ne(?:nt)?)(?: (?:me|him|the player|le joueur))?(?: back)?(?: (?:to|at|au) (?:the )?(?:start|beginning|d[ée]but|d[ée]part))", t, _I):
        who = re.sub(r"^(?:touching|toucher|if|when|make|let) ", "", m["x"], flags=_I)
        if not re.search(r"\b(?:i|he|she|you|player|character|key|joueur|je|tu|il)\b", who, _I) and re.search(r"\b(?:me|him|the player|le joueur)\b", t, _I):
            return [{"do": "ability", "name": "back to start", "who": who}]
    if re.search(r"\b(?:save|respawn|checkpoint|check point|point de (?:contr[ôo]le|sauvegarde)|sauvegarde)\b", t, _I) and re.search(r"\b(?:flag|check ?point|drapeau|point)\b", t, _I) and not re.search(r"\b(?:scene|project|file)\b", t, _I) and len(t.split()) < 12:
        return [{"do": "add", "count": 1, "thing": "checkpoint"}]
    return None


_ORDER = {"second": "2", "third": "3", "fourth": "4", "fifth": "5", "first": "1", "two": "2", "three": "3", "four": "4", "five": "5", "one": "1", "deux": "2", "trois": "3", "deuxième": "2", "troisième": "3", "suivant": "", "next": ""}
_LEVEL = r"(?:(?:the |a |my |le |au |un )?(?:(?P<{0}w>next|second|third|fourth|fifth|first|deuxi[èe]me|troisi[èe]me) (?:level|scene|stage|map|niveau)|(?:level|scene|stage|map|niveau) (?:number )?(?P<{0}n>\d{{1,2}}|one|two|three|four|five|deux|trois)|(?:niveau|level) (?P<{0}s>suivant)))"
_GET_TO = r"(?:go(?:es)?|lead(?:s)?|take(?:s)?|bring(?:s)?|send(?:s)?|teleport(?:s)?|move(?:s)?|get(?:s)?|come(?:s)?|va|passe|m[èe]ne|am[èe]ne|emm[èe]ne)(?: (?:me|him|her|it|you|us|the player|to be))?(?: (?:to|in|into|on to|onto|[àa]))? ?|(?:open|opens|load|loads|start|starts|ouvre|charge|lance|unlock|unlocks|show) "
_ARRIVES = r"(?:touch(?:es)?|reach(?:es)?|hits?|gets? to|goes? (?:through|in|into|to)|enters?|opens?|takes?|walks? (?:in|into|through|on)|arrives? (?:at|to)|comes? to|is (?:at|on)|touche|atteint|arrive [àa]|entre dans|passe|ouvre|prend)"


def _to_level(t: str) -> list[dict] | None:
    """"Go to the next level when he reaches the door", "the flag leads to level 2"."""
    lead = r"(?:make |let |have )?(?:it |him |the player |me |i |he |she |we |the game )?(?:should |must |will )?"
    go = rf"{lead}(?:{_GET_TO})?{_LEVEL.format('')}"
    for pattern in (
        rf"{go},? {_WHEN} (?:(?P<coins>{_ALL_COINS})|{_ME} {_ARRIVES} (?P<x>[\w' ]{{2,30}}))",
        rf"{_WHEN} (?:(?P<coins>{_ALL_COINS})|{_ME} {_ARRIVES} (?P<x>[\w' ]{{2,30}}?)),? (?:then )?{go}",
        rf"(?:make |let )?(?P<x>(?:the |my |a |le |la |l'|un |une )?[\w]+(?: [\w]+)?) (?:should |must )?(?:{_GET_TO}|(?:is|be) (?:the )?(?:way|exit|door) to ){_LEVEL.format('')}",
        rf"(?:the )?(?P<x>(?:door|flag|goal|exit|portal)) to {_LEVEL.format('')}",
    ):
        if m := _full(pattern, t):
            g = m.groupdict()
            who = (g.get("x") or "").strip()
            if who and re.fullmatch(r"(?:the |my )?(?:player|hero|i|he|she|it|me|him|game|key|button|enter|space|je|il|elle)", who, _I):
                return None
            n = (g.get("n") or g.get("w") or "").casefold()
            return [{"do": "next level", "to": _ORDER.get(n.replace("è", "è"), n), **({"who": re.sub(r"^(?:an?|une?) ", "the ", who, flags=_I)} if who else {"coins": True})}]
    if m := _full(r"(?:make|create|add|build|i want|give me|fais|cr[ée]e|ajoute)(?: me)? (?:an? |another |one more |the |un |le |encore un )?(?:new |other |autre |nouveau )?(?:(?P<w>next|second|third|fourth|fifth|deuxi[èe]me|troisi[èe]me) )?(?:level|stage|niveau)(?: (?P<n>\d{1,2}|two|three|four|five))?", t):
        n = (m["n"] or m["w"] or "").casefold()
        return [{"do": "new level", "number": _ORDER.get(n, n)}]
    return None


def match(t: str, number, n: str, press: str) -> list[dict] | None:
    return _to_level(t) or _whole(t, number, n, press) or _meant(t, number, n)


def _whole(t: str, number, n: str, press: str) -> list[dict] | None:
    """`t`: the sentence without please and the like; `number`: the value of a
    word; `n`, `press`: the patterns of godot.py for a number and a key."""
    # -------------------------------------------------- winning and losing
    for m in (_full(rf"{_WIN},? {_WHEN} (?:{_ALL_COINS})", t), _full(rf"{_WHEN} (?:{_ALL_COINS}),?(?: then)? {_WIN}", t)):
        if m:
            said = (m["w"] or "You win!").strip()
            return [{"do": "add", "count": 1, "thing": "all coins", "inner": {".": {"words": "=" + said[:1].upper() + said[1:].rstrip("!") + "!"}}}]
    over = r"(?:(?:a |the |une? |l')?(?:game[- ]?over|death|you (?:died|lose|lost)|[ée]cran de fin)(?: (?:screen|menu|page|message|text|sign))?)"
    if _full(rf"(?:add|make|create|put|show|display|give me|i want|i need|ajoute|fais|affiche|mets|cr[ée]e)(?: me)? {over}(?: ,?{_WHEN} {_ME} (?:die|dies|lose|loses|lost|have no (?:more )?lives(?: left)?|has no (?:more )?lives(?: left)?|run out of lives|am dead|is dead|meurs|meurt|perds|perd))?", t) or _full(rf"{_WHEN} {_ME} (?:die|dies|lose|loses|have no (?:more )?lives(?: left)?|has no (?:more )?lives(?: left)?|run out of lives|meurs|meurt),? (?:show|display|add|say|it says|there (?:is|should be)|affiche|i want)(?: me)? {over}", t):
        return [{"do": "needs lives"}, {"do": "add", "count": 1, "thing": "game over screen"}]
    # ------------------------------------------------------------ lives, time
    lives = r"(?:lives|life|hearts?|health points|vies?|c(?:œ|oe)urs?)"
    if m := _full(rf"(?:add|give|make|set|put|i want|start with|let|ajoute|donne|mets)(?: (?:{_PLAYER}))?(?: (?:have|start with|the lives to|the number of lives to))? (?P<n>{n}) {lives}(?: (?:to|for) (?:{_PLAYER}))?|(?:{_PLAYER}|i) (?:should |must )?(?:has|have|starts? with|get|gets) (?P<n2>{n}) {lives}|(?:set|change|put) (?:the )?(?:number of )?(?:lives|hearts|health) (?:to|at) (?P<n3>{n})|(?:change|set) (?:the )?(?:number of )?lives (?P<n4>{n})", t):
        many = int(number(next(m[k] for k in ("n", "n2", "n3", "n4") if m[k])))
        return [{"do": "lives", "count": many}] if 0 < many <= 20 else None
    clock = r"(?:timer|clock|countdown(?: timer)?|time limit|minuteur|compte [àa] rebours|chrono(?:m[èe]tre)?)"
    if m := _full(rf"(?:add|make|create|put|ajoute|mets|cr[ée]e) (?:a |an |the |un |une |le )?(?:{clock} (?:that (?:counts?|goes|starts?|runs?) (?:down )?|counting down |which (?:counts?|goes) (?:down )?|qui (?:compte|part) )?(?:from |of |with |at |to |for |de |[àa] )?(?P<a>{n})(?: ?(?P<au>seconds?|secs?|minutes?|mins?|secondes?))?(?: (?:to (?:zero|0)|down|on the screen))?|(?P<b>{n})[- ](?P<bu>seconds?|minutes?|secondes?) {clock})|(?:i|the player|you) (?:should |must )?(?:only )?(?:have|has) (?:only )?(?P<c>{n}) (?P<cu>seconds?|minutes?|secondes?)(?: to (?:win|finish|play|do it|collect them))?", t):
        k = next(k for k in "abc" if m[k])
        return [{"do": "time", "seconds": _seconds(m[k], m[k + "u"], number)}]
    # ----------------------------------------------------- what happens when
    if m := _full(rf"{_WHEN} {_ME} {_TOUCH} (?P<x>[\w' ]{{2,30}}?),? (?:then )?(?:{_ME}|i|me|send me|send him|send the player|put me) ?{_BACK}|(?:{_ME}|send me|send the player) ?{_BACK},? {_WHEN} {_ME} {_TOUCH} (?P<y>[\w' ]{{2,30}})|(?:make |let )?(?P<z>[\w' ]{{2,30}}?) (?:should )?(?:sends?|puts?|brings?) (?:me|him|the player) {_BACK.replace('(?:should |must |have to |has to |to )?(?:go|', '(?:go|')}|(?:make |let )?(?P<v>[\w' ]{{2,30}}?) (?:should )?(?:sends?|puts?|brings?) (?:me|him|the player) back to (?:the )?(?:start|beginning)", t):
        return [{"do": "ability", "name": "back to start", "who": m["x"] or m["y"] or m["z"] or m["v"]}]
    if m := _full(rf"(?:make |let |have )?(?P<w>{_PLAYER}) (?:should )?(?P<d>blink|blinks|flash|flashes|flicker|flickers|clignote[rz]?),? {_WHEN} (?:{_ME} )?(?:{_HURT})|{_WHEN} {_ME} (?:{_HURT}),? (?:{_ME}|the player|make (?:{_PLAYER})) (?:should )?(?P<d2>blink|blinks|flash|flashes|flicker|flickers|clignote)", t):
        return [{"do": "needs lives"}, {"do": "ability", "name": "blink", "who": "player"}]
    if _full(rf"(?:add |make |i want )?(?:a |the |some )?(?:screen|camera|picture)[- ]?(?: to )?(?:shake|shakes|shaking|tremble)(?: effect)?(?:,? {_WHEN} (?:{_ME} )?(?:{_HURT}))?|{_WHEN} {_ME} (?:{_HURT}),? (?:shake the (?:screen|camera)|the (?:screen|camera) (?:should )?shakes?)|shake the (?:screen|camera),? {_WHEN} (?:{_ME} )?(?:{_HURT})|(?:fais )?trembler l'[ée]cran(?:,? {_WHEN} .{{3,30}})?", t):
        return [{"do": "needs lives"}, {"do": "ability", "name": "shake", "who": "player"}]
    # ------------------------------------------------------ what he can do
    if m := _full(rf"(?:give|let|make|have|allow)? ?(?:{_PLAYER})? ?(?:to |a |an |have a |do a |i want a |i want to |i can |add a |add |be able to |should )*(?P<k>double|triple)[- ]?jump(?:s|ing)?(?: ability)?|(?:i want to|i can|let me|make me|{_PLAYER} (?:can|should)) (?:be able to )?jump (?P<n>twice|two times|three times|again)(?: in the air)?(?: in the air)?|(?:je veux |ajoute )?(?:un )?double saut", t):
        return [{"do": "number", "who": "the player", "name": "jumps", "value": "3" if re.search(r"tripl|three", t, _I) else "2"}]
    if _full(rf"(?:give|let|make|have|allow|add|i want|i can|ajoute|je veux)? ?(?:{_PLAYER}|i)? ?(?:to |a |an |have a |do a |can |be able to |should )*(?:wall[- ]?jump(?:s|ing)?|jump (?:off|from|on) (?:the )?walls?|saut mural)(?: ability)?", t):
        return [{"do": "ability", "name": "wall jump", "who": "player"}]
    if _full(rf"(?:let|allow|make|give|help) (?:{_PLAYER}) (?:to )?(?:be able to )?climb(?: up)?(?: (?:a |the |on a |on |some )?(?:ladders?|things|up))?|(?:i want to|i can|{_PLAYER} (?:can|should)) (?:be able to )?climb(?: up)?(?: (?:a |the |on )?ladders?)?", t):
        return [{"do": "add", "count": 1, "thing": "ladder"}]
    if (m := _full(rf"(?:add |make |i want |let me |i can )?(?:a )?(?:key to )?(?:re)?start (?:the )?(?:game|level|scene|it)?(?: again| over)?{press}|(?:add )?a restart (?:key|button)(?:{press.replace('<key>', '<key3>')})?|(?:press(?:ing)?|when i press|if i press) (?P<key2>[a-z]) (?:should |to )?(?:re)?starts?(?: the)?(?: game| level| scene)?(?: again| over)?", t)) and re.search(r"restart|again|over", t, _I):
        key = m["key"] or m["key2"] or m["key3"] or "r"
        return [{"do": "add", "count": 1, "thing": "restart key", "key": key.casefold()}]
    # ---------------------------------------------------------- the world
    if m := _full(r"(?:(?P<v>lower|reduce|decrease|weaken|raise|increase|strengthen|less|more|stronger|weaker|baisse|diminue|augmente) (?:the )?(?:gravity|gravit[ée]|la gravit[ée])|(?:make|set) (?:the )?gravity (?:a (?:bit|little) |much )?(?P<w>lower|weaker|less|smaller|higher|stronger|bigger|more)|(?:make|let) (?:me|him|it|the player) (?:fall|float down) (?P<x>slower|faster|more slowly|slowly|more quickly)|(?:like|as if|make it like) (?:it (?:is|was) |i (?:am|was) )?on the (?P<y>moon))", t):
        word = next(g for g in m.groups() if g).casefold()
        return [{"do": "numbers", "who": "player", "props": ["gravity"], "by": 0.6 if re.match(r"lower|reduc|decreas|weak|less|small|slow|more slow|moon|baiss|dimin", word) else 1.5}]
    return None
