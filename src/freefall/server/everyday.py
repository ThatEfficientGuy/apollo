"""Everyday requests that have one exact meaning, in English and French.

"Pause", "turn the volume down", "copy that", "scroll to the bottom", "what's
the weather": the planner took several turns of a few seconds each to guess
where to click for these, and guessed wrong at times. Windows, the browser or
one key does each of them exactly. What is not said in one of these ways goes
on to the other matchers and the planner, as before.

Only in Drive on the whole screen, for the user's own words (session.start).
Key presses and links still go through the safety check. Media, volume and
minimizing are asked of Windows through the app (`Apollo.exe --control`),
which answers with what really happened."""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote_plus

from .. import instant
from ..instant import InstantError, Intent
from . import answers, onscreen

_LEAD = re.compile(
    r"^(?:(?:okay|ok|so|please|alright|all right|alr|um|uh|hmm|now|just|hey freefall|hey apollo|freefall|apollo|hey|and|then|can you|could you|would you|will you"
    r"|i want you to|i need you to|i(?:'d| would) like you to|go ahead and"
    r"|euh|bon|alors|donc|s'il te pla[iî]t|peux[- ]tu|tu peux|est[- ]ce que tu peux|je veux que tu|j'aimerais que tu) )+"
)
_TAIL = re.compile(r"(?: (?:please|for me|now|right now|again please|thanks|thank you|s'il te pla[iî]t|stp|maintenant))+$")

_WORDS = {
    w: n
    for n, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
} | {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
     "a hundred": 100, "one hundred": 100, "half": 50, "max": 100, "maximum": 100, "full": 100, "the max": 100, "the maximum": 100, "min": 0,
     "minimum": 0, "dix": 10, "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "cent": 100, "la moitié": 50}  # fmt: skip
_NUMBER = r"(\d{1,3}|" + "|".join(sorted(map(re.escape, _WORDS), key=len, reverse=True)) + r")(?: ?%| percent| pour ?cent)?"
_THING = r"(?:the |this |that |my |la |le |cette |ma )?(?:you ?tube )?(?:video|music|song|track|playback|movie|film|audio|podcast|media|vid[ée]o|musique|chanson|morceau)"
_IT = rf"(?:it|this|that|{_THING})"
_SOUND = r"(?:the |my |le |la |du )?(?:computer(?:'s)? |pc(?:'s)? |system )?(?:volume|sound|audio|son|music|video)"
_WINDOW = r"(?:it|this|(?:this |the |that |my |current |the current |la |cette )?(?:window|app|application|fen[êe]tre)|the window in front)"
_PAGE = r"(?:the |this |la |de la |cette )?(?:page|website|site|document|article|screen|list|chat|conversation)"

_MEDIA = (
    ("pause", rf"pause(?: {_IT})?|stop (?:playing|{_THING})|stop {_THING} (?:from )?playing|(?:mets|met|mettre) (?:{_THING} )?(?:(?:en|sur) )?pause|(?:arr[êe]te|stoppe) {_THING}"),
    ("play", rf"play|unpause(?: {_IT})?|un-pause(?: {_IT})?|resume(?: {_IT})?|(?:play|continue|start) (?:it|playing|{_THING})(?: again)?|press play|keep playing"
     rf"|(?:reprends|relance|remets|mets|continue) {_THING}|lecture"),
    ("next", r"(?:next|skip)(?: (?:the|this|that|to the next))?(?: (?:song|track|video|one|music))?|(?:play|go to) the next (?:song|track|video|one)"
     r"|(?:chanson|musique|vid[ée]o|morceau|titre) suivante?|(?:passe|mets) (?:à )?la (?:chanson|musique|vid[ée]o)(?: suivante)?"),
    ("previous", r"(?:the )?(?:previous|last) (?:song|track|video)|(?:play|go (?:back )?to) the (?:previous|last) (?:song|track|video)"
     r"|(?:chanson|musique|vid[ée]o|morceau|titre) pr[ée]c[ée]dente?|(?:remets|mets|repasse|retourne)(?: [àa])? la (?:chanson|musique|vid[ée]o) (?:pr[ée]c[ée]dente|d'avant)"),
)  # fmt: skip
_LITTLE, _LOT = r"a (?:little|tiny)?(?: ?bit)?|a little|slightly|un peu", r"a lot|way|much|beaucoup"
_STEP = rf"(?: (?P<much>{_LITTLE}|{_LOT})(?: more)?| more| by {_NUMBER})?"
_UP = rf"(?:turn|crank|bring) (?:{_SOUND} |it )?up|(?:turn|crank|bring) up {_SOUND}|volume up|(?:increase|raise|up) {_SOUND}|(?:make (?:it|{_SOUND}) )?(?:a (?:little )?bit |a little )?louder|(?:it's |that's |this is |{_SOUND} is )?(?:too|very|so) (?:quiet|low)|i can(?:'t|not) hear (?:it|anything|the (?:video|music|sound))|(?:c'est |le son est )?(?:pas assez fort|trop bas)|(?:monte|augmente|hausse)[rz]? {_SOUND}|plus fort"
_DOWN = rf"(?:turn|bring) (?:{_SOUND} |it )?down|(?:turn|bring) down {_SOUND}|volume down|(?:decrease|lower|reduce) {_SOUND}|(?:make (?:it|{_SOUND}) )?(?:a (?:little )?bit |a little )?quieter|(?:it's |that's |this is |{_SOUND} is )?(?:too|way too|so) loud|(?:c'est |le son est )?trop fort|(?:baisse|diminue)[rz]? {_SOUND}|moins fort"
_SET = re.compile(
    rf"(?:(?:set|put|turn|bring|change|lower|raise|increase|decrease) (?:{_SOUND}|it) (?:down |up )?(?:to|at|on)|volume(?: to| at)?|(?:mets|met|r[èe]gle|baisse|monte) {_SOUND} [àa]) {_NUMBER}"
)
_MUTE = rf"mute(?: (?:it|this|everything|(?:the |my )?(?:computer|pc|speakers?)|{_SOUND}|youtube))?|(?:turn|switch) off {_SOUND}|(?:turn|switch) {_SOUND} off|(?:coupe|enl[èe]ve) {_SOUND}|silence"
_UNMUTE = rf"un-?mute(?: (?:it|this|everything|(?:the |my )?(?:computer|pc|speakers?)|{_SOUND}|youtube))?|(?:turn|switch) (?:{_SOUND} )?(?:back )?on(?: {_SOUND})?|(?:remets|r[ée]tablis) {_SOUND}"

_WINDOWS = (
    ("minimize", rf"minimi[sz]e(?: {_WINDOW})?|(?:r[ée]duis|minimise) {_WINDOW}|hide {_WINDOW}"),
    ("maximize", rf"maximi[sz]e(?: {_WINDOW})?|(?:agrandis|maximise) {_WINDOW}|make (?:the|this|my) (?:window|app) (?:bigger|full size|maximi[sz]ed)"),
    ("restore", rf"(?:un-?maximi[sz]e|restore)(?: {_WINDOW})?|restaure {_WINDOW}"),
    ("minimize-all", r"minimi[sz]e (?:everything|all(?: (?:of )?(?:the |my |these )?(?:windows|apps))?|every window)"
     r"|(?:show|go to|take me to)(?: me)? (?:the|my) desktop|r[ée]duis tout(?:es les fen[êe]tres)?|(?:montre|affiche)(?:[- ]moi)? le bureau"),
)  # fmt: skip

_KEYS = (
    # (keys, where: "" anywhere, "browser" only there, "text" not in a terminal, what is said)
    (("control", "c"), "text", r"copy(?: (?:it|this|that|the (?:selection|selected text|text|link)|what i selected))?|copie(?: (?:ça|[çc]a|le texte|la s[ée]lection))?"),
    (("control", "v"), "text", r"paste(?: (?:it|this|that|here|it here|that here|the text))?|colle(?: (?:ça|le texte|ici))?"),
    (("control", "x"), "text", r"cut(?: (?:it|this|that|the (?:selection|selected text|text)))?|coupe (?:ça|le texte|la s[ée]lection)"),
    (("control", "a"), "text", r"select (?:all|everything|all (?:of )?(?:it|the text|this))|(?:tout s[ée]lectionner|s[ée]lectionne tout)"),
    (("shift", "return"), "field", r"(?:start |add |go to )?(?:a |the )?(?:new|next) line|line break|(?:nouvelle|[àa] la) ligne|retour [àa] la ligne"),
    (("backspace",), "field", r"(?:delete|erase|remove|clear) (?:it|this|that|the (?:selection|selected text|text))|(?:efface|supprime) (?:ça|la s[ée]lection|le texte)"),
    (("control", "y"), "", r"redo(?: (?:it|this|that))?|r[ée]tablis|refais(?: ça)?"),
    (("control", "z"), "", r"annule (?:ça|la derni[èe]re action)"),
    (("control", "s"), "text", r"save(?: (?:it|this|that|(?:the|this|my) (?:file|document|work|project|changes)|my work))?|(?:enregistre|sauvegarde)(?: (?:ça|le fichier|le document))?"),
    (("control", "w"), "browser", r"close (?:the|this|that|my|the current|current) tab|ferme (?:l'|cet )onglet"),
    (("control", "shift", "t"), "browser", r"(?:re-?open|bring back|restore) (?:the |that |my )?(?:last |closed |last closed |previous )?tab(?: i (?:just )?closed)?|undo close tab|(?:rouvre|r[ée]ouvre) (?:l'|le dernier )onglet(?: ferm[ée])?"),
    (("control", "t"), "browser", r"(?:open |make |create |start )?(?:up )?(?:a |an |another )?(?:brand )?(?:new|empty|blank) (?:(?:brave|chrome|browser|web|internet) )?tab(?: (?:in|on) (?:the |my )?(?:brave|chrome|browser))?|open (?:up )?(?:another|a|one more) (?:(?:brave|chrome|browser) )?tab|(?:ouvre )?(?:un )?nouvel onglet"),
    (("control", "tab"), "browser", r"(?:(?:passe|va|change)(?: [àa])? )?(?:l')?onglet suivant|change d'onglet|change tabs?|switch tabs?"),
    (("control", "shift", "tab"), "browser", r"(?:(?:passe|va|retourne|reviens)(?: [àa])? )?(?:l')?onglet pr[ée]c[ée]dent|(?:go )?back to the previous tab"),
    (("control", "9"), "browser", r"(?:go to |switch to )?(?:the )?last tab"),
    (("control", "="), "browser", r"make (?:the |this )?(?:text|page|letters|everything|font)(?: size)? (?:a (?:little )?bit )?(?:bigger|larger)|bigger text"),
    (("control", "-"), "browser", r"make (?:the |this )?(?:text|page|letters|everything|font)(?: size)? (?:a (?:little )?bit )?smaller|smaller text"),
    (("control", "p"), "text", r"print(?: (?:it|this|that|(?:this|the) (?:page|document|file)))?|imprime(?: (?:ça|la page|le document))?"),
    (("control", "d"), "browser", r"(?:bookmark|save) this (?:page|site|website|tab)|add (?:this|this page|it) to (?:my )?(?:bookmarks|favou?rites)|ajoute (?:ça|la page|cette page) aux favoris"),
    (("control", "h"), "browser", r"(?:open|show)(?: me)? (?:the |my )?(?:browser |browsing |brave )?history|ouvre l'historique"),
    (("control", "shift", "n"), "browser", r"(?:open |new |open a |open a new )?(?:private|incognito) (?:window|tab|browsing)|(?:ouvre )?(?:une )?(?:nouvelle )?fen[êe]tre priv[ée]e"),
    (("control", "0"), "", r"(?:reset|normal) (?:the )?zoom|zoom (?:back )?to (?:normal|100(?: ?%| percent)?)|(?:reset|normal) zoom level|actual size"),
    (("control", "="), "", r"zoom(?: in)? (?:a (?:little )?bit|more)|zoome(?: un peu| plus)?"),
    (("control", "-"), "", r"zoom out (?:a (?:little )?bit|more)|d[ée]zoome(?: un peu| plus)?"),
    (("control", "r"), "browser", r"(?:actualise|recharge|rafra[iî]chis)(?: la page)?|reload (?:it|this|the tab)|refresh (?:it|this|the tab)"),
    (("option", "left"), "browser", r"(?:go )?(?:back )?to the (?:previous|last) page|(?:the )?previous page|go back (?:one|1) page|(?:page pr[ée]c[ée]dente|retour|reviens(?: en arri[èe]re)?|(?:va|retourne) en arri[èe]re|(?:va|retourne|reviens) (?:[àa] )?la page (?:pr[ée]c[ée]dente|d'avant))"),
    (("option", "right"), "browser", r"(?:the )?next page in history|page suivante"),
    (("control", "home"), "", rf"(?:scroll |go |jump |take me )?(?:all the way |back )*(?:up )?to the (?:very )?(?:top|beginning|start)(?: of {_PAGE})?|scroll all the way (?:back )?up|(?:va |remonte |retourne )?(?:tout )?en haut(?: de {_PAGE})?"),
    (("control", "end"), "", rf"(?:scroll |go |jump |take me )?(?:all the way )?(?:down )?to the (?:very )?(?:bottom|end)(?: of {_PAGE})?|scroll all the way down|(?:va |descends )?tout en bas(?: de {_PAGE})?|(?:va |descends )en bas(?: de {_PAGE})?"),
)  # fmt: skip
# Nothing is running (session.start), so there is nothing else to undo.
_NEVER_MIND = r"(?:never ?mind|cancel(?: (?:it|that|this))?|forget (?:it|that|about it)|nothing|stop|wait|no|nope|nah|laisse(?: tomber)?|annule|arr[êe]te|rien|non|attends)"
# The player's own buttons, by what a page calls them (onscreen.BUTTONS).
_BUTTONS = (
    ("full screen", rf"(?:go |make (?:it|this|{_THING}) |put (?:it|this|{_THING}) (?:in|on) |enter |in )?full ?screen(?: mode| {_THING}| it)?|(?:mets (?:{_THING} )?en )?plein [ée]cran"
     rf"|(?:make|get|set) {_THING} (?:much |a lot |way )?(?:bigger|larger|huge|as big as (?:possible|the screen))|(?:enlarge|maximi[sz]e|expand|agrandis|agrandir) {_THING}|(?:watch|see|show|play|open)(?: me)? (?:it|this|{_THING}|youtube) (?:in|on) full ?screen|put youtube (?:in|on) full ?screen|{_THING} (?:in|on) (?:the )?(?:full ?screen|whole screen)|(?:mets|met) {_THING} en grand|(?:regarde[rz]?|voir|affiche[rz]?) {_THING} en (?:grand|plein [ée]cran)"),
    ("exit full screen", r"(?:exit|leave|close|quit|get out of|end|stop) full ?screen(?: mode)?|(?:quitte|sors du) (?:le )?plein [ée]cran"),
    # "Minimize the video", in full screen or on its page (onscreen.smaller).
    ("smaller", rf"(?:minimi[sz]e|shrink|reduce|un-?maximi[sz]e|r[ée]duis|minimise|r[ée]tr[ée]cis) {_THING}|make {_THING} (?:small(?:er)?|normal|little)(?: again)?|(?:put|bring|get|set) {_THING} (?:back )?(?:(?:to|in) (?:the |its |a )?(?:normal|small|smaller|original|usual)(?: size| mode| screen)?|(?:out of|off) (?:the )?full ?screen|(?:in|to) (?:the )?(?:corner|mini(?: |-)?player|small window))"
     rf"|(?:mini(?: |-)?player|(?:video )?in the corner)|(?:remets|mets) {_THING} (?:en petit|en taille normale|normalement|dans le coin)|{_THING} (?:is )?too (?:big|large)"),
    ("skip ad", r"skip (?:the |this |that )?(?:ads?|commercials?|advert(?:isement)?s?)|(?:passe|saute) la (?:pub|publicit[ée])"),
    ("captions", rf"(?:turn (?:on|off) |show |hide |enable |disable |toggle )?(?:the )?(?:captions|subtitles)(?: on| off)?|(?:mets|enl[èe]ve|affiche) les sous[- ]titres"),
    ("theater", r"(?:theater|theatre|cinema) mode|mode cin[ée]ma"),
    ("like", rf"(?:like|thumbs up|give a (?:like|thumbs up) to|mets un (?:like|pouce) [àa]|aime) (?:this|the|that|la|cette) (?:video|vid[ée]o|song)|(?:press|click)(?: on)? (?:the )?like(?: button)?"),
    ("dislike", r"(?:dislike|thumbs down) (?:this|the|that) (?:video|song)|(?:press|click)(?: on)? (?:the )?dislike(?: button)?"),
    ("subscribe", r"subscribe(?: to (?:this|the|that) (?:channel|youtuber|creator))?|(?:press|click)(?: on)? (?:the )?subscribe(?: button)?|abonne[- ]toi(?: [àa] (?:la|cette) cha[iî]ne)?"),
    ("share", r"share (?:this|the|that) video|(?:press|click)(?: on)? (?:the )?share(?: button)?"),
)  # fmt: skip
_ORDINALS = {w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth".split(), 1)}
_TAB_NUMBER = re.compile(rf"(?:go to |switch to |open )?(?:the )?(?:({'|'.join(_ORDINALS)}) tab|tab (?:number )?([1-8]|one|two|three|four|five|six|seven|eight))")
_OPEN_AND_WRITE = re.compile(
    r"^(?P<lead>.*?)\b(?:open|launch|start) (?:up )?(?:the |my )?note ?pad,? (?:and|then|and then) (?:type|write|put)(?: down)?\s+(?P<words>.+?)[\s.!?]*$", re.I
)
_PRESS = re.compile(
    r"(?:press|hit|push|tap|appuie(?:z)? sur)(?: the| on| la touche| on the)? (?P<key>.+?)(?: (?:key|button))?"
    r"(?: (?P<n>once|twice|(?:\d{1,2}|two|three|four|five|six|seven|eight|nine|ten) times|(?:deux|trois|quatre|cinq) fois))?"
)
_FOIS = {"deux": 2, "trois": 3, "quatre": 4, "cinq": 5}
_KEY_ONLY = frozenset(
    "enter return escape esc tab space spacebar backspace delete up down left right home end page up page down pageup pagedown f1 f2 f3 f4 f5 f6 f7 f8 f9 f10 f11 f12".split()
)
_SCROLLS = (
    (1, r"(?:keep|continue|start) scrolling(?: down)?|scroll|scroll (?:a (?:little|bit)|some) more|scroll (?:some )?more|(?:go|move) down(?: a (?:little )?bit)?|descends(?: (?:encore )?(?:un peu|un petit peu)| la page| encore| plus bas)?|plus bas|(?:va|descends) (?:un peu )?(?:plus bas|vers le bas)|(?:fais d[ée]filer|d[ée]file|scrolle?)(?: la page)?(?: vers le bas)?"),
    (-1, r"(?:keep|continue) scrolling up|(?:go|move) (?:back )?up(?: a (?:little )?bit)?|(?:re)?monte(?: (?:encore )?(?:un peu|un petit peu)| la page| encore| plus haut)?|plus haut|(?:va|remonte) (?:un peu )?(?:plus haut|vers le haut)|(?:fais d[ée]filer|d[ée]file|scrolle?)(?: la page)? vers le haut"),
)  # fmt: skip
_ON_GOOGLE = r"(?: (?:on|in|with|using|sur|dans) (?:google|the (?:web|internet)|internet|the browser|brave)| online)"
_SEARCH = (
    re.compile(rf"(?:search|look)(?: up)? (?:google|the web|the internet|the net|online|on google|on the web) (?:for )?(?P<q>.+)"),
    re.compile(rf"(?:search|look|find|cherche|recherche)(?: up| me)?(?: for)? (?P<q>.+?){_ON_GOOGLE}"),
    re.compile(r"(?:google|look up) (?P<q>.+)"),
    re.compile(r"(?:search|look)(?: up)?(?: for)? (?P<q>(?:the |today's )?(?:weather|forecast|news)\b.*)"),
    re.compile(r"(?:go (?:to|on)|open) google (?:and |then |and then )(?:search|look)(?: up)?(?: for)? (?P<q>.+)"),
    re.compile(r"(?P<q>(?:what's|what is|how's|how is|show me|check|tell me) the (?:weather|forecast|temperature)\b.*)"),
    re.compile(r"(?P<q>(?:weather|m[ée]t[ée]o)\b.*|(?:quel temps (?:fait|fera)[- ]t?[- ]?il|quelle est la m[ée]t[ée]o)\b.*)"),
    re.compile(r"(?P<q>(?:is it going to|will it|does it|va[- ]t[- ]il) (?:rain|snow|pleuvoir|neiger)\b.*)"),
)
_SEARCH_HERE = re.compile(r"(?:search|look|cherche|recherche)(?: for)? (?P<q>.+)")
_SOMEWHERE = re.compile(
    r"\b(?:on|inside|from|sur) \S+(?: \S+)?$|\b(?:in|into|dans) (?:the |this |my |that |le |la |ma |mon |mes |cette )\S+(?: \S+)?$"
    r"|\b(?:in|dans) (?:steam|discord|blender|notepad|spotify|chat ?gpt|excel|word|explorer|file explorer|settings|gmail|vs ?code)$"
)
_SEARCH_SITE = re.compile(r"\b(?:you ?tube|steam|reddit|amazon|discord|wikipedia|gmail|spotify|notepad|blender|chat ?gpt|this|that|here)\b|^(?:type|write|play|open|click)\b")
_THEN_YOUTUBE = re.compile(r"(?:open|go (?:to|on)|ouvre|va sur) you ?tube (?:and |then |and then |et )(?:(?P<play>play|watch|joue|mets)|search|look|find|cherche)(?: up)?(?: for)? (?P<q>.+)")
# "Search for black holes on Wikipedia": the site's own search page.
_SITES = {
    "wikipedia": "https://en.wikipedia.org/w/index.php?search=",
    "reddit": "https://www.reddit.com/search/?q=",
    "github": "https://github.com/search?q=",
    "ebay": "https://www.ebay.com/sch/i.html?_nkw=",
    "twitch": "https://www.twitch.tv/search?term=",
    "googlemaps": "https://www.google.com/maps/search/?api=1&query=",
    "googleimages": "https://www.google.com/search?udm=2&q=",
}
_ON_SITE = re.compile(r"(?:search(?: for)?|look for|look up|find(?: me)?|cherche) (?P<q>.+?) (?:on|in|sur|dans) (?P<site>wikipedia|reddit|git ?hub|ebay|twitch|google maps|google images)")
_FIND_HERE = re.compile(rf"(?:find|search(?: for)?|look for|cherche) (?P<q>.+?) (?:on|in|sur|dans) (?:this|the|la|cette) (?:web ?)?(?:page|site|website)")
_FIND_WORD = re.compile(r"(?:find|search for|look for|cherche|trouve) (?:the |le |la )(?:words?|text|phrase|mots?|texte) (?P<q>.+?)(?: (?:on|in|sur|dans) (?:this|the|la|cette) (?:web ?)?(?:page|site|website))?")
# "Search my email for ...", "google chrome": something else.
_NOT_A_SEARCH = re.compile(r"^(?:up|for|around|here|it|this|that|chrome|maps|drive|docs|translate|something|ça|the (?:blender|python) (?:manual|docs).*|(?:the |my )?(?:web|internet|files?|computer|pc|emails?|inbox|folder)\b.*)$")
_MORE_TO_DO = re.compile(r"\b(?:and|then|et|puis)\s+(?:then |please |also )?(?:open|close|click|type|write|play|press|go|scroll|tell|show|turn|make|send|copy|save|give|read|ouvre|ferme|clique)\b")
_TERMINALS = re.compile(r"terminal|powershell|command prompt|\bcmd\b|konsole|wezterm|alacritty|console", re.I)
_OPEN_TWO = re.compile(r"(?:open|launch|start|ouvre|lance)(?: up| both)? (?P<names>.+)")


def _phrase(text: str) -> str:
    said = " ".join(text.lower().replace("’", "'").replace(",", " ").rstrip(" .!?").split())
    said = re.sub(r"[.!?]+(?= |$)", "", said)
    return _TAIL.sub("", _LEAD.sub("", said)).strip()


def plain(text: str) -> str:
    """The request without "can you ... please", in its own letters, and
    "scroll down a bit more" as "scroll down a bit"."""
    said = " ".join(text.replace("’", "'").rstrip(" .!?").split())
    said = re.sub(_TAIL.pattern, "", re.sub(_LEAD.pattern, "", said, count=1, flags=re.I), flags=re.I).strip(" ,")
    return re.sub(r"^((?:scroll|page) (?:down|up)\b.*?) (?:some )?(?:more|further|again|encore)$", r"\1", said, flags=re.I)


def _is(pattern: str, said: str) -> bool:
    return re.fullmatch(pattern, said) is not None


def _number(word: str) -> int:
    return int(word) if word.isdigit() else _WORDS[word]


def google(query: str) -> str:
    return "https://www.google.com/search?q=" + quote_plus(query[:200])


def match(text: str, app: str | None = None, field: bool = False) -> Intent | None:
    """`app` is the program in front, when the client says it; `field`: the
    keyboard is in a text field."""
    if len(text) > 200 or "\n" in text or any(q in text for q in "\"“”«»"):
        return None
    said = _phrase(text)
    if not said:
        return None
    browser = instant.is_browser(app)
    if _is(_NEVER_MIND, said) and not re.match(r"stop \w", said):
        return Intent("answered", text="Okay.")
    if browser:
        for what, pattern in _BUTTONS:
            if _is(pattern, said):
                return Intent("button", text=what)
        if seconds := _seek(said):
            return Intent("seek", text=str(seconds))
    for what, pattern in _MEDIA:
        if _is(pattern, said):
            return Intent("control", text=f"media {what}")
    if intent := _volume(said):
        return intent
    for what, pattern in _WINDOWS:
        if _is(pattern, said):
            return Intent("control", text=f"window {what}")
    for keys, where, pattern in _KEYS:
        if _is(pattern, said):
            if (where == "browser" and not browser) or (where == "field" and not field) or (where == "text" and _TERMINALS.search(app or "")):
                return None
            return Intent("press", keys=keys)
    if writing := _write(text, field):
        return writing
    if browser and (m := _TAB_NUMBER.fullmatch(said)):
        n = _ORDINALS.get(m[1] or "") or _number(m[2])
        return Intent("press", keys=("control", str(n)))
    if intent := _press(said):
        return intent
    for sign, pattern in _SCROLLS:
        if _is(pattern, said):
            return Intent("scroll", dy=sign * instant.DEFAULT_NOTCHES * instant.NOTCH_PX)
    return _find(said, browser) or _open_several(said)


_SEEK = re.compile(
    r"(?P<verb>skip|go|jump|move|fast[- ]?forward|rewind|seek|avance|recule|saute)(?P<way>(?: (?:the )?(?:video|it))?(?: (?:forwards?|ahead|backwards?|back|en avant|en arri[èe]re))?)"
    r"(?:(?: by| of| de)? (?P<n>\d{1,3}|" + "|".join(sorted(map(re.escape, _WORDS), key=len, reverse=True)) + r"|a few|a couple of|quelques) ?(?P<unit>s|sec(?:ond)?s?|secondes?|min(?:ute)?s?))?(?P<end>(?: (?:forwards?|ahead|backwards?|back|en avant|en arri[èe]re))?)"
    r"(?: (?:in|on) (?:the |this )?video)?"
)


def _seek(said: str) -> int:
    """Seconds to jump in the video in front, back when negative; 0: not that."""
    m = _SEEK.fullmatch(said)
    if m is None or (m["n"] is None and not re.match(r"fast|rewind", m["verb"])):
        return 0
    way = m["way"] + m["end"]
    back = m["verb"] in ("rewind", "recule") or bool(re.search(r"back|arri", way))
    if m["verb"] in ("go", "move") and not re.search(r"ward|ahead|back|avant|arri", way):
        return 0
    if m["n"] in (None, "a few", "quelques", "a couple of"):
        n = 10
    else:
        n = _number(m["n"])
    seconds = n * (60 if (m["unit"] or "s").startswith("min") else 1)
    return -seconds if back else seconds


def _volume(said: str) -> Intent | None:
    if m := _SET.fullmatch(said):
        n = _number(m[1])
        return Intent("control", text=f"volume {n}") if n <= 100 else None
    if _is(_UNMUTE, said):
        return Intent("control", text="volume unmute")
    if _is(_MUTE, said):
        return Intent("control", text="volume mute")
    for sign, pattern in (("+", _UP), ("-", _DOWN)):
        if m := re.fullmatch(rf"(?:{pattern}){_STEP}", said):
            much, by = m["much"], m.groups()[-1]
            step = min(100, _number(by)) if by else 10 if not much else 25 if re.fullmatch(_LOT, much) else 5
            return Intent("control", text=f"volume {sign}{step}")
    return None


def _press(said: str) -> Intent | None:
    m = _PRESS.fullmatch(said)
    if m is None:
        return None
    n = (m["n"] or "once").split()[0]
    count = {"once": 1, "twice": 2}.get(n) or _FOIS.get(n) or _number(n)
    key = {"entrée": "enter", "entree": "enter", "échap": "escape", "espace": "space"}.get(m["key"], m["key"])
    chord = instant.match(f"press {key}", platform="windows")
    if chord is None or chord.kind != "press" or not 1 <= count <= 20:
        return None
    # "Hit the lights", "tap a": only a key everybody calls one, or a chord.
    if not said.startswith("press") and key not in _KEY_ONLY and len(chord.keys) < 2:
        return None
    if count > 1 and len(chord.keys) > 1:
        return None  # a shortcut said to repeat: the planner sees what each does
    return Intent("press", keys=chord.keys, count=count)


# "Type I like cats and dogs": said word for word, unless more is to be done
# or it says where to write.
_LITERAL = re.compile(r"^(?:type|tape)\b", re.I)
_NOT_LITERAL = re.compile(
    r"^(?:what|whatever|how|something|anything|everything|it|this|that|ce que|quelque chose)\b"
    r"|\b(?:and|then|et|puis)\s+(?:then\s+)?(?:press|hit|click|open|close|send|save|submit|select|delete|go|search|scroll|replace|copy|paste|appuie|clique|ouvre|ferme|envoie|enregistre)\b"
    r"|\b(?:in|into|inside|on|dans|sur)\s+(?:the|my|this|that|le|la|ce|cette|mon|ma)\b|\b(?:notepad|times|twice)\b",
    re.I,
)


def _write(text: str, field: bool = False) -> Intent | None:
    """"Type hello and press enter", "write hello": the words as they were said."""
    said = " ".join(text.replace("’", "'").split()).strip()
    if (m := _OPEN_AND_WRITE.match(said)) and not _phrase(m["lead"]):
        from .windows_tasks import write_request

        return write_request(f"write {m['words']} in notepad")
    m = re.fullmatch(r"(?:(?:please|can you|could you|now|okay|ok|freefall|apollo)[\s,]+)*(?:type|write|enter|tape|[ée]cris) (?P<words>.+?)(?P<enter>,? (?:and|then|and then|et) (?:press|hit|appuie sur) (?:the )?(?:enter|return|entr[ée]e)(?: key)?)?[.!?]*", said, re.I)
    if m is None or not m["words"].isprintable() or re.search(r"\b(?:notepad|note pad)\b", m["words"], re.I):
        return None
    from .windows_tasks import _COMPOSE

    words = m["words"].strip()
    literal = field and _LITERAL.match(_phrase(text)) and not _NOT_LITERAL.search(words)
    if re.search(r"\bdans (?:le |la |l'|ma |mon |ce |cette )[^\s]+(?: de recherche)?$", words, re.I):
        return None  # "écris bonjour dans la recherche": into that field
    if instant._ARTICLE.match(words) or (instant._TASKY.search(words) and not literal) or _COMPOSE.search(words):
        return None
    return Intent("type_enter" if m["enter"] else "type", text=words)


# "Open a mechanical engineering subject", "a page about black holes": any one,
# so what is found is shown. The planner searched too, and then clicked a tab
# nobody had named (replay of the user's test of 0.4.4).
_PAGES = r"(?:subjects?|topics?|(?:web ?)?pages?|articles?|web ?sites?|sites?|tutorials?|courses?|lessons?|blogs?|guides?|sujets?|cours|tutoriels?|le[çc]ons?)"
_ANY_PAGE = re.compile(
    rf"(?:open|find|show|get|pull up|bring up|ouvre|trouve|montre|affiche)(?: me|[- ]moi)?(?: up)? (?:(?:an?|some|any|une?|des) (?:(?:good|nice|random|new|bonne?) )?(?:{_PAGES} (?:about|on|for|of|sur|de|à propos de) (?P<a>.+)|(?P<b>.+?) (?P<kind>{_PAGES}))"
    r"|(?:something|anything|quelque chose) (?:about|on|sur|à propos de) (?P<c>.+))"
)
# "Open a new page", "a private website": the browser's own.
_NO_TOPIC = re.compile(r"(?:(?:new|blank|empty|private|incognito|other|another|different|web|this|that|it|these|those|my|nouvelle?|vide|autre|priv[ée]e?|[çc]a)\b ?)+(?:.* (?:on|in|from) (?:my|the|this) .*)?")


def _any_page(said: str) -> str:
    """What to look for, or ""."""
    m = _ANY_PAGE.fullmatch(said)
    if m is None or _SEARCH_SITE.search(re.sub(r"^\w+ ", "", said)) or re.search(r"\b(?:notion|word|onenote|obsidian|file|folder|document|tab|window|onglet|fichier|dossier)\b", said):
        return ""
    q = (m["a"] or m["b"] or m["c"]).strip()
    q = re.sub(r"^(?:(?:the|la|les?) |l')", "", q)
    if not q or _NO_TOPIC.fullmatch(q) or _NOT_A_SEARCH.match(q):
        return ""
    kind = m["kind"] or ""
    return f"{q} {kind}" if re.match(r"tuto|cour|lesson|guide|blog|le[çc]on", kind) else q


def _find(said: str, browser: bool) -> Intent | None:
    if re.fullmatch(r"(?:show|tell) me the (?:prices?|score|total)", said):
        return None  # of what is on the screen
    if answers.RECENT.search(said) and not _SEARCH_SITE.search(said):
        for pattern in _SEARCH:
            if (m := pattern.fullmatch(said)) and not _MORE_TO_DO.search(said):
                return Intent("open", text=google(m["q"]))
        return None if _MORE_TO_DO.search(said) else Intent("open", text=google(said))
    if (m := _ON_SITE.fullmatch(said)) and not _MORE_TO_DO.search(said) and not _NOT_A_SEARCH.match(m["q"]) and "." not in m["q"]:
        return Intent("open", text=_SITES[re.sub(r"\W", "", m["site"])] + quote_plus(m["q"]))
    if (m := _THEN_YOUTUBE.fullmatch(said)) and not _MORE_TO_DO.search(m["q"]) and not _NOT_A_SEARCH.match(m["q"]):
        return onscreen.request(f"{'play' if m['play'] else 'search'} {m['q']} on youtube")
    if _MORE_TO_DO.search(said):
        return None
    if topic := _any_page(said):
        return Intent("open", text=google(topic), keys=("results", topic))
    if browser and (m := _FIND_WORD.fullmatch(said)):
        return Intent("find_on_page", text=m["q"])
    if browser and (m := _FIND_HERE.fullmatch(said)) and not _NOT_A_SEARCH.match(m["q"]):
        return Intent("find_on_page", text=m["q"])
    for pattern in _SEARCH:
        if (m := pattern.fullmatch(said)) and not _NOT_A_SEARCH.match(m["q"]):
            query = re.sub(r"^(?:show me|check|tell me) ", "", m["q"]).strip()
            return Intent("open", text=google(query)) if "you tube" not in said and "youtube" not in said else None
    if browser and re.search(r"\b(?:right |in )?(?:here|ici)(?: please| now)?$", said):
        return None  # with the page's own search field (pilot.search_here): "bread here" was asked of Google
    if browser and (m := _SEARCH_HERE.fullmatch(said)) and not _NOT_A_SEARCH.match(m["q"]):
        # "... in Steam", "... on Reddit", "... in my files": that one's own search.
        if "youtube" not in said.replace(" ", "") and not _SOMEWHERE.search(m["q"]):
            return Intent("search", text=re.sub(r"(?<=\w) (?:instead|plut[ôo]t|[àa] la place)$", "", m["q"]))  # where: the site in front says (run)
    return None


def _open_several(said: str) -> Intent | None:
    """"Open Notepad and Brave": each a known app or site, else none of them."""
    from . import windows_tasks

    m = _OPEN_TWO.fullmatch(said)
    if m is None or " and " not in m["names"] and " et " not in m["names"]:
        return None
    places = []
    for name in re.split(r" (?:and|et) (?:then )?(?:also )?(?:open |launch |start |ouvre |lance )?|, ", m["names"]):
        place = windows_tasks._place_to_open(re.sub(r"^(?:the|my|le|la) ", "", name.strip()))
        if place is None:
            return None
        places.append(place)
    return Intent("open_all", text="\n".join(places)) if 2 <= len(places) <= 5 else None


# --------------------------------------------------------------- asking Windows

_CANT = {
    "nothing_playing": "Nothing is playing right now.",
    "no_speakers": "I don't find any speakers or headphones on this PC.",
    "no_window": "There is no open window to do that with.",
    "not_confirmed": "I asked Windows for that, but it didn't happen.",
}


async def control(*args: str) -> dict:
    exe = Path(os.environ.get("FREEFALL_APP_EXE", ""))
    if sys.platform != "win32" or not exe.is_absolute() or not exe.is_file():
        return {"ok": False, "error": "no_helper"}
    try:
        proc = await asyncio.create_subprocess_exec(
            str(exe),
            "--control",
            *args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            async with asyncio.timeout(6):
                output, _ = await proc.communicate()
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        reply = json.loads(output)
        return reply if isinstance(reply, dict) else {"ok": False, "error": "no_answer"}
    except (OSError, ValueError, TimeoutError):
        return {"ok": False, "error": "no_answer"}


async def run(session, intent: Intent) -> str | None:
    """Do it and say what happened. None: Windows cannot, the planner may."""
    kind, what = intent.text.split(" ", 1)
    reply = await control(kind, what)
    if not reply.get("ok"):
        error = str(reply.get("error"))
        if error in _CANT and not (kind == "media" and what != "pause"):
            raise InstantError(_CANT[error])
        return None
    already = bool(reply.get("already"))
    if kind == "volume":
        level = round(float(reply.get("level", 0)))
        return "The sound is off." if reply.get("muted") else f"Volume at {level}%."
    if kind == "window":
        if what == "minimize-all":
            return "Everything is minimized."
        return {"minimize": "Minimized.", "maximize": "Maximized.", "restore": "Back to its size."}[what]
    if already:
        return "It's already paused." if what == "pause" else "It's already playing."
    return {"pause": "Paused.", "play": "Playing.", "next": "Next one.", "previous": "Previous one."}[what]


def in_words(intent: Intent) -> str:
    """For a dry run: what would be done."""
    return f"Ask Windows for: {intent.text.replace('-', ' ')}."
