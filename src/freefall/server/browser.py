"""Brave, Chrome, Edge and their relatives by voice.

Tabs by their name ("go to the Gmail tab", "close the YouTube tab", "mute it",
"which tabs are open"), and what a browser does with a page: zoom to a number,
the next match, history and bookmarks with a word in them, its settings pages,
translate, save as PDF. The keys and the menus are the browser's own; its tabs
and menus are read through Windows, so nothing here needs a model, and what was
done is looked up afterwards: the title of the window says which tab is shown.

What a site wrote in a title is only compared with the words of the user. It
never decides what is done.
"""

from __future__ import annotations

import asyncio
import json
import re

from ..instant import InstantError, Intent
from . import player
from .questions import Question

_I = re.IGNORECASE
BROWSER = re.compile(r"\b(?:brave|chrome|chromium|edge|msedge|vivaldi|opera)\b", _I)
_N = r"\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix"
_NTH = {
    w: i + 1
    for i, words in enumerate(("first 1st premier première premiere", "second 2nd deuxième deuxieme", "third 3rd troisième troisieme", "fourth 4th quatrième quatrieme", "fifth 5th cinquième cinquieme", "sixth 6th sixième sixieme", "seventh 7th septième septieme", "eighth 8th huitième huitieme", "ninth 9th neuvième neuvieme", "tenth 10th dixième dixieme"))
    for w in words.split()
}  # fmt: skip
_ONTO = (
    r"(?:(?:go|switch|jump|move|change|get|come|return)(?: back| over)? to|(?:take|bring) me(?: back)? to|show(?: me)?|open|find|select|focus(?: on)?|activate|look (?:at|for)|where is|where's"
    r"|(?:va|passe|retourne|reviens) (?:sur|à|a|au|dans)|ouvre|montre(?:-moi)?|affiche|trouve|cherche|sélectionne|remets?)"
)
_THE = r"(?:(?:the|my|this|that|le|la|les|mon|ma|mes|cet|cette|ce) |l')?"
_SHUT = r"(?:close|shut|kill|get rid of|remove|ferme[rz]?|enl[èe]ve)"
# Tabs that instant.py and everyday.py already reach with one key.
_KEYED = re.compile(r"(?:a |an |the |un |une )?(?:new|another|empty|blank|next|previous|last|following|private|incognito|nouvel|nouveau|autre|vide|suivant|pr[ée]c[ée]dent|dernier|priv[ée]e?)", _I)
_THIS = re.compile(r"(?:this|that|the|current|this one|it|cet|cette|ce|l'|actuel|courant|the current|celui-ci)", _I)

_SETTINGS = {  # what is said: (its page, how it is called)
    r"privacy(?: and security)?|security|cookies?|confidentialit[ée]|vie priv[ée]e|s[ée]curit[ée]": ("settings/privacy", "privacy and security"),
    r"site permissions?|site settings|permissions?|notifications?(?: permissions?)?|autorisations?": ("settings/content", "what sites may do"),
    r"appearance|themes?|dark mode|look|apparence|th[èe]mes?": ("settings/appearance", "the look of the browser"),
    r"search engines?|default search engine|search|moteurs? de recherche|recherche": ("settings/search", "the search engine"),
    r"languages?|translation|spell ?check|langues?|traduction": ("settings/languages", "languages"),
    r"downloads?|t[ée]l[ée]chargements?": ("settings/downloads", "downloads"),
    r"system|performance|memory|syst[èe]me|m[ée]moire": ("settings/system", "the system page"),
    r"start-?up|on start-?up|home ?page|d[ée]marrage|page d'accueil": ("settings/getStarted", "what opens at the start"),
    r"default browser|navigateur par d[ée]faut": ("settings/defaultBrowser", "the default browser"),
    r"shields?|ad ?block(?:er|ing)?|ads?|bloqueur de (?:pub|publicit[ée])s?": ("settings/shields", "Shields"),
    r"extensions?|add-?ons?|plugins?": ("extensions/", "your extensions"),
    r"shortcuts?|keyboard shortcuts?|raccourcis(?: clavier)?": ("settings/system/shortcuts", "the shortcuts"),
}
_ITS = r"(?:(?:the |my |your )?(?:browser|brave|chrome|edge|navigateur)(?:'s)?)"
_ZOOMS = (25, 33, 50, 67, 75, 80, 90, 100, 110, 125, 133, 150, 175, 200, 250, 300, 400, 500)
_LANGUAGE = r"english|french|spanish|german|italian|portuguese|dutch|anglais|fran[çc]ais|espagnol|allemand|italien|portugais|n[ée]erlandais"


def _full(pattern: str, said: str) -> re.Match | None:
    return re.fullmatch(pattern, said, _I)


def _count(word: str | None) -> int:
    word = (word or "1").casefold()
    if word in ("a", "couple", "a couple", "a couple of"):
        return 2
    return int(player.number(word) or 1)


def _wanted(words: str) -> str:
    """"the one about bread from the shop" -> "bread shop"."""
    w = re.sub(r"\b(?:the|a|an|of|on|in|with|about|from|for|that|says?|called|named|where|is|are|my|website|web|site|page|one|le|la|les|l'|un|une|du|de|des|d'|sur|avec|qui|dit|appel[ée]e?|mon|ma)\b|l'|d'", " ", words, flags=_I)
    return " ".join(w.split())


def _tabs(said: str) -> tuple | None:
    """What a sentence asks of the tabs."""
    tab, tabs = r"(?:tab|onglet)(?: (?:page|window))?", r"(?:tabs|onglets)"
    if _full(rf"(?:(?:which|what) {tabs} (?:are|do i have|have i|are there)(?: open(?:ed)?)?(?: (?:right )?now| in \w+)?|(?:list|show(?: me)?|tell me|read(?: me)?|what are)(?: all)? (?:my|the)(?: open)? {tabs}|(?:quels|quelles) (?:onglets|sont mes onglets|sont les onglets)(?: (?:sont|j'ai|ai-je))?(?: ouverts?)?|(?:liste|montre|affiche)(?:-moi)? (?:mes|les) onglets)", said):
        return ("list",)
    if _full(rf"how many {tabs}(?: (?:are|do i have|have i|are there))?(?: open(?:ed)?)?(?: (?:right )?now)?|combien d'onglets(?: (?:sont ouverts|j'ai|ai-je|il y a|ouverts))*", said):
        return ("count",)
    # Closing more than one.
    if m := _full(rf"{_SHUT} (?:all |all of |every |tous? |toutes? )?(?:the |my |les |mes )?(?:other|others|autres?|all others?)(?: open)?(?: {tabs}|{tab})?(?: (?:but|except) (?:this|this one|the current one))?(?P<sure>, yes)?", said):
        return ("close many", "others", bool(m["sure"])) if re.search(r"tab|onglet", said, _I) else None
    if m := _full(rf"{_SHUT} (?:all |every |tous |toutes )?(?:the |my |les |mes )?(?:{tabs}|{tab}) (?:(?:to|on) (?:the|my) (?P<w>right|left)|(?:à|a) (?P<w2>droite|gauche))(?: of (?:this|this one|it))?(?P<sure>, yes)?", said):
        return ("close many", "right" if (m["w"] or m["w2"]).casefold() in ("right", "droite") else "left", bool(m["sure"]))
    if m := _full(rf"{_SHUT} (?:all (?:the |my )?|the |my |any |tous les |toutes les |les )?(?:duplicated?|double|duplicate open|identical) {tabs}|{_SHUT} (?:les |mes )?onglets (?:en double|identiques)|{_SHUT} {tabs} that are open twice", said):
        return ("menu", "", "duplicates")
    if m := _full(rf"{_SHUT} (?:all |every )(?:the |my |of the |of my )?(?P<t>.+?) (?:{tabs}|{tab})(?P<sure>, yes)?|{_SHUT} (?:tous |toutes )?(?:les |mes )onglets (?P<t2>.+?)(?P<sure2>, yes)?", said):
        if name := _wanted(m["t"] or m["t2"]):
            return ("close all", name, bool(m["sure"] or m["sure2"]))
    if m := _full(rf"(?:reopen|re-open|open(?: up)? again|bring back|restore|rouvre|r[ée]ouvre|remets?) (?:the |my |les? |l'|mes |mon )?(?:last |derni(?:er|ers) )?(?P<n>{_N})? ?(?:last |closed |derniers? )*(?:{tabs}|{tab})(?: (?:that )?(?:i|we|you) (?:just )?(?:had )?closed| (?:que )?(?:j'ai|tu as|tu viens de|je viens de) ferm\w+| ferm[ée]s?)?(?: again)?", said):
        return ("reopen", _count(m["n"]))
    # What the tab's own menu does.
    one = rf"(?:{_THE}(?P<t>.+?) {tab}|{_THE}{tab}(?: (?P<t2>(?!(?:to|in|into|out|again|dans|vers|en)\b).+?))?|(?P<t3>it))"
    acts = (
        ("duplicate", rf"(?:duplicate|clone|copy|double|duplique[rz]?|dupliquer) {one}|open {one.replace('<t', '<x')} (?:twice|again|a second time)"),
        ("unpin", rf"(?:unpin|un-pin|d[ée]s?[ée]pingle[rz]?) {one}"),
        ("pin", rf"(?:pin|[ée]pingle[rz]?) {one}"),
        ("unmute", rf"(?:unmute|un-mute|turn (?:the )?sound (?:back )?on (?:in|for|of)|remets? le son (?:de|dans|sur)) {one}"),
        ("mute", rf"(?:mute|silence|turn (?:the )?sound off (?:in|for|of)|turn off the sound (?:in|for|of)|coupe le son (?:de|dans|sur)|rends? muet) {one}"),
        ("window", rf"(?:move|put|open|take|pull|d[ée]place[rz]?|mets|ouvre) {one} (?:in|into|to|out to|dans|vers|en) (?:a |its own |an? own |another |une? )?(?:new |separate |own |different |nouvelle |autre )*(?:window|fen[êe]tre)(?: of its own)?"),
        ("reading list", rf"(?:add|save|put|ajoute|mets) {one} (?:to|in|on|à|dans) (?:the |my |ma |la )?(?:reading list|liste de lecture)"),
        ("split", rf"(?:(?:put|show|open|view|place) {one} (?:next to|beside|side by side with|alongside) (?:this|this one|this tab|the current one|it)|(?:split (?:the )?(?:view|screen|tab|window)|side by side|split view) with {one.replace('<t', '<y')}|(?:mets|affiche) {one.replace('<t', '<z')} à côté(?: de celui-ci)?)"),
    )  # fmt: skip
    for act, pattern in acts:
        if m := _full(pattern, said):
            name = next((v for k, v in m.groupdict().items() if v and k[0] in "txyz"), "")
            if m.groupdict().get("t3") or _THIS.fullmatch(name) or not name:
                if not re.search(r"\b(?:tab|onglet)\b", said, _I):
                    return None  # "mute it" is the sound of the PC
                name = ""
            return ("menu", _wanted(name) or name, act)
    if _full(rf"(?:close|leave|exit|end|stop|quit|ferme|quitte) (?:the )?(?:split (?:view|screen)|side by side(?: view)?)|(?:unsplit|un-split)(?: the)?(?: view| screen| tabs?)?", said):
        return ("split", r"unsplit tabs?|separate (?:views|tabs)|s[ée]parer.*|annuler.*", "One tab again.")
    if _full(r"(?:swap|switch|exchange|inverse[rz]?|[ée]change[rz]?) (?:the )?(?:two )?(?:sides?|halves|views|split (?:view|screen)|sides of the split view|c[ôo]t[ée]s)", said):
        return ("split", r"swap tab positions?|inverser.*|permuter.*", "Swapped.")
    if m := _full(rf"(?:move|put|d[ée]place[rz]?) {_THE}{tab} (?:(?:to|at|towards?|on) the |(?:à|a|vers la|vers le|au|tout (?:à|au)) ?)?(?:very )?(?P<w>left|right|beginning|start|front|end|gauche|droite|d[ée]but|fin)", said):
        way = m["w"].casefold()
        return ("shift", "first" if re.match(r"b|st|f|d[ée]b", way) and way != "fin" else "last" if way in ("end", "fin") else "left" if way in ("left", "gauche") else "right")
    if m := _full(rf"(?:bookmark|save) (?:all|all of|every|these|all these) (?:the |my )?(?:open )?(?:{tabs}|{tab})|ajoute tous les onglets aux favoris", said):
        return ("press", "control+shift+d", "Choose where to keep them, then Save.")
    # "Close the tab you were in", heard as "the tab URN" the second time: the
    # one in front, and not one that is called so (user's log, 2026-12-23).
    where = r"(?:(?:that |which |where |o[ùu] |que )*(?:i|you|we|he|it|he's|you'?re|your|i'?m|we'?re|it'?s|that'?s|je|tu|on|t'es|j'ai|tu as)(?: (?:am|are|was|were|is|have|had|just|now|suis|es|est|[ée]tais|[ée]tait|sommes|regarde|vois|look(?:ing)?|watch(?:ing)?|see(?:ing)?|read(?:ing)?|using|on|in|at|inside|open(?:ed)?|here|there|right|currently|avant|before|dessus|dedans|ouvert|ici))+|urn|you in|your in|(?:right |just )?(?:here|now|in front(?: of (?:me|you|us))?|on (?:my|the) screen)|ici|devant(?: moi)?|qui est ouvert|(?:that is|that's|which is) (?:open|in front|here|on (?:my|the) screen)(?: now| right now)?)(?: (?:right )?now| right| maintenant)?"
    mine = r"(?:i |you |we |let'?s |let me |je |tu |on )"
    if _full(rf"{mine}?{_SHUT} (?:the |this |that |my |le |la |l'|cet |ce |mon )?(?:current |same |actual |open |first )?(?:{tab}|one|page) {where}|{mine}{_SHUT} (?:the |this |that |my |l'|cet )?(?:current |actual |open )?{tab}|{_SHUT} (?:the |my |that )?(?:actual|same|active|present|open|visible) {tab}|{_SHUT} l'?{tab} (?:actuel|courant|ouvert|actif)", said):
        return ("here",)
    # One tab, by its number or its name.
    if m := _full(rf"(?:{_ONTO} )?{_THE}(?:(?P<nth>{'|'.join(_NTH)}) {tab}|{tab} (?:number |num[ée]ro )?(?P<n>\d{{1,2}}|{_N}))", said):
        return ("go", str(_NTH.get((m["nth"] or "").casefold()) or _count(m["n"])))
    if m := _full(rf"{_SHUT} {_THE}(?:(?P<nth>{'|'.join(_NTH)}) {tab}|{tab} (?:number |num[ée]ro )?(?P<n>\d{{1,2}}|{_N}))", said):
        return ("close", str(_NTH.get((m["nth"] or "").casefold()) or _count(m["n"])))
    if _full(rf"{_ONTO} {_THE}(?:other|autre) {tab}", said):
        return ("other",)
    name = rf"(?:{_THE}(?P<t>.+?) {tab}|{_THE}{tab} (?:(?:with|of|for|about|called|named|that says|where|on|de|du|avec|sur|qui|appel[ée]) )*(?:the |le |la |l')?(?P<t2>.+))"
    if m := _full(rf"{_SHUT} {name}", said):
        what = (m["t"] or m["t2"]).strip()
        if _KEYED.fullmatch(what) or _THIS.fullmatch(what) or re.search(r"\b(?:tabs|onglets)\b", what, _I):
            return None
        return ("close", _wanted(what) or what)
    if m := _full(rf"{_ONTO} {name}", said) or _full(rf"(?:the |my )(?P<t>.+?) (?P<t2>){tab}", said):
        what = (m["t"] or m["t2"]).strip()
        if _KEYED.fullmatch(re.sub(r"^(?:a|an|un|une) ", "", what, flags=_I)) or _THIS.fullmatch(what) or re.search(r"\b(?:tabs|onglets|new|private|workspace|in a|dans un)\b", what, _I) or re.match(r"(?:in|on|to|dans)\b", what, _I):
            return None
        return ("go", _wanted(what) or what)
    if m := _full(rf"(?:search|look|find|cherche)(?: (?:in|through|for))? (?:my |the |all my |mes |dans mes |in my )?(?:open )?{tabs} (?:for|with|about|pour|sur) (?P<t>.+)|(?:find|look for|search|cherche) (?P<t2>.+?) in (?:my |the |all my )(?:open )?{tabs}|cherche (?P<t3>.+?) dans mes onglets", said):
        return ("go", _wanted(m["t"] or m["t2"] or m["t3"]))
    return None


def _pages(said: str) -> tuple | None:
    """What a sentence asks of the page or of the browser itself."""
    if m := _full(rf"(?:go |move |get )?(?P<w>back|forward)s? (?P<n>{_N}|a couple(?: of)?) (?:pages?|times|steps?)|(?:recule|reviens|retourne)(?: en arri[èe]re)? de (?P<n2>{_N}) pages?|(?P<w2>avance) de (?P<n3>{_N}) pages?|go back (?P<n4>twice)", said):
        n = 2 if m["n4"] else _count(m["n"] or m["n2"] or m["n3"])
        return ("history", "right" if m["w2"] or (m["w"] or "").casefold() == "forward" else "left", max(1, min(n, 15)))
    if _full(r"(?:(?:hard|force|full|complete)[- ]?(?:reload|refresh)|(?:reload|refresh|recharge|actualise)(?: (?:the |this |la )?(?:page|tab|site)| it)? (?:without (?:the |any )?cache|completely|from scratch|again completely|sans (?:le )?cache|complètement))(?: (?:the |this )?page)?", said):
        return ("press", "control+shift+r", "")
    if _full(r"stop (?:loading|the loading)(?: (?:the |this )?page)?|(?:cancel|stop) (?:the )?(?:page )?load(?:ing)?|arr[êe]te (?:de charger|le chargement)(?: la page)?", said):
        return ("press", "escape", "")
    if m := _full(r"(?:set (?:the )?zoom (?:to|at)|zoome?[rz]?(?: (?:the |this |it |la )?(?:page)?)?(?: ?(?:in|out))?(?: to| at| level| à| a)*|(?:make|put|show|mets) (?:it|the page|this page|la page|le zoom) (?:at|to|à|a)(?: zoom)?) ?(?P<n>\d{2,3}) ?(?:%|percent|per cent|pour ?cents?)?", said):
        return ("zoom", int(m["n"])) if 20 <= int(m["n"]) <= 500 else None
    if _full(r"(?:(?:go to |show(?: me)? )?(?:the )?next (?:match|hit|occurrence|one found|found word|result(?: (?:on|in) (?:the |this )?page)?)|find (?:the )?next(?: one)?|(?:r[ée]sultat|occurrence|mot) suivante?)", said):
        return ("match", "control+g")
    if _full(r"(?:(?:go to |show(?: me)? )?(?:the )?(?:previous|last) (?:match|hit|occurrence)|find (?:the )?previous(?: one)?|(?:occurrence) pr[ée]c[ée]dente)", said):
        return ("match", "control+shift+g")
    if _full(r"(?:close|stop|end|leave|exit|hide) (?:the )?(?:find bar|search bar|find|search|search box|finder|search(?:ing)? (?:on|in) (?:the |this )?page|page search)|ferme la recherche", said):
        return ("press", "escape", "")
    if m := _full(r"(?:find|search(?: for)?|look for|highlight|cherche|trouve|surligne) (?:the (?:words?|text|name) |le (?:mot|nom|texte) |les mots )?(?P<w>.+?) (?:(?:in|on) (?:this|the|that) (?:web ?)?page|on (?:this|the) (?:website|site)|(?:dans|sur) (?:la|cette) page)", said):
        return ("find", m["w"].strip(" \"“”'"))
    if m := _full(r"(?:how (?:many times|often) (?:does|is|do) (?:the word )?(?P<a>.+?) (?:appear|there|mentioned|written|come up|show up|said|used|(?=(?:on|in) (?:the |this )?page))(?: ?(?:on|in) (?:the |this )?page| here)?|how many (?P<b>.+?) are (?:there )?(?:on|in) (?:the |this )page|combien de fois (?:il y a |y a-t-il |appara[iî]t )?(?:le mot )?(?P<c>.+?)(?: (?:appara[iî]t|est [ée]crit))?(?: (?:sur|dans) (?:la |cette )?page)?)", said):
        return ("find", (m["a"] or m["b"] or m["c"]).strip(" \"“”'"))
    if m := _full(rf"(?:search|look|find|check|cherche|regarde)(?: (?:in|through|into|dans))? (?:my |the |mon |l')?(?:{_ITS} )?(?:browsing |web )?(?:history|historique) (?:for|about|with|pour|sur) (?P<t>.+)|(?:find|look for|search(?: for)?|cherche|trouve) (?P<t2>.+?) (?:in|dans) (?:my |the |mon |l')?(?:{_ITS} )?(?:browsing )?(?:history|historique)|(?:find|open|show me|what was) (?:me )?(?:the |that )(?:page|site|website|article) (?:about |on |with |of )?(?P<t3>.+?) (?:that )?(?:i|we) (?:saw|visited|read|was on|had open|looked at|opened|was reading)(?: (?:before|earlier|yesterday|today|last week|recently|the other day|this morning))?", said):
        return ("page", "history/?q=", (m["t"] or m["t2"] or m["t3"]).strip(" \"“”'"), "Here is your history with “{}”.")
    if m := _full(rf"(?:open|show(?: me)?|see|ouvre|montre(?:-moi)?|affiche)?(?: me)? ?(?:the |my |l'|mon )?(?:{_ITS} |browsing )?(?:history|historique)(?: (?:from|of|for|de|d') ?(?:today|yesterday|this week|last week|hier|aujourd'hui))?|what (?:did i|have i) (?:visit|look at|open|browse)(?:ed)?(?: (?:yesterday|today|before))?", said):
        return ("press", "control+h", "Here is your history.") if re.search(r"yesterday|today|week|hier|aujourd|what|affiche|montre", said, _I) else None
    if m := _full(rf"(?:search|look|find|cherche)(?: (?:in|through|dans))? (?:my |the |mes |les )?(?:bookmarks?|favou?rites?|favoris|marque-pages?) (?:for|about|with|pour|sur) (?P<t>.+)|(?:find|look for|search(?: for)?|open|cherche|trouve|ouvre) (?P<t2>.+?) (?:in|from|dans) (?:my |the |mes |les )?(?:bookmarks?|favou?rites?|favoris|marque-pages?)|(?:open|show|ouvre) (?:the |my |le )?(?:bookmark|favou?rite|favori) (?:called |named |for |of )?(?P<t3>.+)|(?:open|show) (?:the |my )?(?P<t4>.+?) (?:bookmark|favou?rite)", said):
        return ("page", "bookmarks/?q=", next(t for t in (m["t"], m["t2"], m["t3"], m["t4"]) if t).strip(" \"“”'"), "Here are your bookmarks with “{}”.")
    if _full(rf"(?:open|show(?: me)?|see|manage|go to|organi[sz]e|ouvre|montre(?:-moi)?|affiche|g[èe]re)(?: me)? (?:all )?(?:the |my |mes |les )?(?:{_ITS} )?(?:bookmarks?|favou?rites?|favoris|marque-pages?)(?: (?:manager|list|page))?", said):
        return ("press", "control+shift+o", "Your bookmarks.")
    if m := _full(r"(?P<v>show|hide|open|close|remove|display|turn (?P<o>on|off)|bring back|affiche|montre|cache|masque|enl[èe]ve) (?:me )?(?:the |my |la )?(?:bookmarks?|favou?rites?) (?:bar|toolbar)|(?P<v2>affiche|montre|cache|masque|enl[èe]ve) la barre (?:de |des )?(?:favoris|marque-pages)", said):
        word = (m["o"] or m["v"] or m["v2"]).casefold()
        return ("bar", "on" if word in ("show", "open", "display", "on", "bring back", "affiche", "montre") else "off")
    if _full(rf"(?:open|show(?: me)?|see|go to|ouvre|montre(?:-moi)?|affiche)(?: me)? (?:the |my |la page des )?(?:{_ITS} )?(?:downloads? (?:page|list|tab|history)|downloads? (?:in|of|from) (?:the )?(?:browser|brave|chrome|edge)|t[ée]l[ée]chargements du navigateur)", said):
        return ("press", "control+j", "Your downloads.")
    if _full(r"(?:open )?(?:a |another |one more )?(?:new|another|second|empty) (?:browser |brave |chrome |edge )?window|(?:ouvre )?(?:une )?(?:nouvelle|autre) fen[êe]tre(?: du navigateur)?", said):
        return ("press", "control+n", "A new window.")
    if m := _full(rf"(?:clear|delete|erase|remove|wipe|empty|clean(?: up)?|efface[rz]?|supprime[rz]?|vide[rz]?) (?:all )?(?:the |my |mes |mon |les |l'|le )?(?:{_ITS} )?(?:browsing |web |search )?(?:data|history|cookies|cache|cookies and cache|donn[ée]es(?: de navigation)?|historique)(?: (?:in|of|from|de) .+)?", said):
        return ("page", "settings/clearBrowserData", "", "This is where it is cleared. I have cleared nothing: choose what and how far back, then press the button yourself.")
    for pattern, (where, name) in _SETTINGS.items():
        if where.startswith("extensions") and _full(rf"(?:open|show(?: me)?|see|manage|go to|what are|ouvre|montre|affiche|g[èe]re) (?:the |my |mes |les )?(?:{_ITS} )?(?:{pattern})(?: (?:page|settings))?|(?:which|what|quelles) (?:{pattern}) (?:do i have|are (?:there|installed)|j'ai)", said):
            return ("page", where, "", f"Here are {name}.")
        if _full(rf"(?:open|show(?: me)?|go to|change|take me to|ouvre|montre|affiche|change) (?:the |my |les |mes )?(?:{_ITS} (?:{pattern})(?: settings)?|(?:{pattern}) settings (?:of|in|for) {_ITS}|(?:settings|param[èe]tres|r[ée]glages) (?:of |for |de |du )?(?:{_ITS} )?(?:for |de |des |du )?(?:{pattern})(?: (?:of|in|du|de) {_ITS})?)", said) or (
            where in ("settings/search", "settings/content", "settings/defaultBrowser", "settings/shields") and _full(rf"(?:change|open|show(?: me)?) (?:the |my )?(?:{pattern.replace('|search|', '|')})(?: settings)?", said) and not re.search(r" search$", said, _I)
        ):
            return ("page", where, "", f"Here is {name}." if not name.endswith("s") else f"Here are the settings for {name}.")
    if _full(rf"(?:open|show(?: me)?|go to|take me to|ouvre|montre|affiche|va dans) (?:the |my |les )?(?:{_ITS} (?:settings|options|preferences|param[èe]tres)|(?:settings|options|preferences|param[èe]tres|r[ée]glages) (?:of|in|for|de|du) {_ITS})", said):
        return ("page", "settings", "", "The settings of the browser.")
    if _full(r"(?:open|show(?: me)?|close|hide|toggle|ouvre|ferme) (?:the )?(?:dev(?:eloper)?[- ]?tools?|inspector|console|outils (?:de|du) d[ée]veloppe\w+)", said):
        return ("press", "control+shift+j" if "console" in said.casefold() else "control+shift+i", "")
    if _full(r"(?:view|show(?: me)?|open|see|affiche|montre) (?:the |le )?(?:page |code )?source(?: code)?(?: (?:of|de) (?:the |this |la |cette )?page)?", said):
        return ("press", "control+u", "The source of the page.")
    if _full(r"(?:open|show(?: me)?) (?:the )?(?:browser|brave|chrome|edge)(?:'s)? task manager", said):
        return ("press", "shift+escape", "")
    if _full(r"(?:(?:go|jump|take me|put the cursor|put me|click) (?:to|in|on|into) |select |focus(?: on)? |va (?:dans|sur) |clique (?:dans|sur) )(?:the |la )?(?:address|url|search and address|barre d')(?: ?bar| ?adresses?)?", said):
        return ("press", "control+l", "")
    if m := _full(rf"translate (?:this|the|that|whole|this whole|the whole|it|cette|la)(?: (?:web ?)?(?:page|site|website|article))?(?: (?:in|into|to) (?P<l>{_LANGUAGE}))?|(?:traduis|traduire|traduisez)(?:-(?:la|le|moi))?(?: (?:cette|la|toute la))?(?: (?:page|site|article))(?: en (?P<l2>{_LANGUAGE}))?", said):
        return ("translate", (m["l"] or m["l2"] or "").casefold()) if re.search(r"page|site|article", said, _I) else None
    if _full(r"(?:show(?: me)?|put|give me|go back to|see) (?:the |this )?(?:page (?:in|back in|back to) (?:the |its )?original(?: language)?|original(?: (?:page|language|version|text))?)|(?:undo|stop|cancel) (?:the )?translat(?:ion|ing)|(?:affiche|montre) (?:la page )?(?:l'original|en version originale)", said):
        return ("translate", "original")
    page = r"(?:this|the|that|cette|la|it)?(?: (?:web ?)?(?:page|site|article|tab))?"
    if m := _full(rf"(?:(?:save|download|export|keep|print|make|turn|enregistre[rz]?|sauvegarde[rz]?|imprime[rz]?) {page} ?(?:as|to|into|in|en)(?: a| an| un)? pdf(?: file)?|make a pdf (?:of|from|out of) (?:this|the)(?: page| site| article)?|fais un pdf de (?:la|cette) page)(?P<rest>(?:,? (?:and )?(?:called|named|call it|name it|with the name|under the name|appel[ée]e?|nomm[ée]e?|et appelle-le|(?:and (?:save|put) it )?(?:in|on|to|into|dans|sur)) .+)?)", said):
        from . import dialogs

        rest = m["rest"].strip(" ,")
        rest = re.sub(r"^(?:and )?(?:called|named|call it|name it|with the name|under the name|et appelle-le|appel[ée]e?|nomm[ée]e?) ", "as ", rest, flags=_I)
        how = dialogs.understood(f"save it {re.sub(r'^(?:and )?(?:save|put) it ', '', rest, flags=_I)}") if rest else ("save", "", "", "")
        if rest and re.search(r" (?:called|named|and call it|appel[ée]) ", rest, _I):  # "in Downloads called bread"
            how = dialogs.understood("save it " + re.sub(r" (?:called|named|and call it|appel[ée]e?) ", " and call it ", rest, flags=_I))
        return ("pdf", how[1], how[2]) if how and how[0] == "save" else None
    if _full(r"(?:save|download) (?:this|the|that) (?:web ?)?page (?:as a file|to (?:the |my )?(?:pc|disk|computer)|on (?:the |my )?(?:pc|disk|computer))|save (?:the |this )?page as|enregistre la page sous", said):
        return ("press", "control+s", "Choose the name and the place, then save.")
    if m := _full(r"(?P<v>leave|exit|quit|close|stop|end|quitte|sors du|enl[èe]ve le)? ?(?:the )?(?:go |make (?:it|this|the (?:page|window|browser)) |put (?:it|this|the page|the browser) (?:in |on )?|mets(?: la page| le navigateur)?(?: en)? ?)?(?:the )?(?:full[- ]?screen|plein [ée]cran)(?: mode)?", said):
        return ("full", "off" if m["v"] else "on")
    if _full(r"(?:(?:open|show(?: me)?|turn on|use|switch to|start|active|affiche) )?(?:(?:the |le )?(?:reader|reading|lecture) (?:mode|view)|(?:the )?(?:speed ?reader|immersive reader)|mode lecture)", said):
        return ("reader",)
    if m := _full(r"(?P<v>use|show|turn on|switch to|enable|stop using|turn off|disable) (?:the )?(?P<w>vertical|horizontal|normal) tabs", said):
        up = (m["w"].casefold() == "vertical") != (m["v"].casefold() in ("stop using", "turn off", "disable"))
        return ("menu", "", "vertical" if up else "horizontal")
    return None


def understood(text: str) -> tuple | None:
    said = player._said(re.sub(r"[\"“”«»]", "", re.sub(r"^\W*(?:(?:yeah|yes|yep|ouais|oui|bro|no|nah|non)[\s,.!]+)+", "", text, flags=_I)))
    if not said or len(said) > 140:
        return None
    named = re.sub(r" (?:in|on|of|from|dans|sur) (?:the |my )?(?:brave|chrome|edge|browser|navigateur)$", "", said, flags=_I)
    return _tabs(said) or _tabs(named) or _pages(said) or _pages(named)


def read(session, text: str) -> Intent | None:
    """A browser is in front and this is for it."""
    if not getattr(session, "owner", True) or not BROWSER.search(str(session.front_app() or "")):
        return None
    how = understood(text)
    return Intent("browser", text=text, keys=how) if how else None


# ------------------------------------------------------------------ its tabs

_EXTRA = re.compile(
    r"\s+[-–—]\s+(?:Memory usage|High memory usage|Utilisation (?:de la )?m[ée]moire|Audio (?:playing|muted)|Lecture audio|Son (?:coup[ée]|en cours)|Muted|Muet|Pinned|[ÉE]pingl[ée]\w*|Camera|Microphone|Tab content shared|Part of (?:group )?|(?:Left|Right|Top|Bottom) view|Vue (?:de )?(?:gauche|droite|du haut|du bas)|Inactive tab|Unread|Playing|Network error|Crashed).*$",
    _I,
)
_WINDOW = re.compile(r"\s+[-–—]\s+(?:Brave|Google Chrome|Chromium|(?:.{0,40}[-–—]\s+)?Microsoft.? ?Edge|Vivaldi|Opera)(?: (?:Browser|Beta|Nightly|Dev))?(?:\s*\([^)]*\))?$", _I)


def plain(name: str) -> str:
    """A tab's title without what the browser adds to it."""
    return _EXTRA.sub("", " ".join(name.replace("​", "").split())).strip()


def tabs_in(elements) -> list[dict]:
    """The tabs of the window, not the ones a page draws itself."""
    pages = [e for e in elements if e.get("role") == "document" and all(isinstance(e.get(k), (int, float)) for k in "xywh") and e["w"] > 200]
    out = []
    for e in elements:
        if e.get("role") != "tab" or not all(isinstance(e.get(k), (int, float)) for k in "xywh") or e["w"] < 8:
            continue
        x, y = e["x"] + e["w"] / 2, e["y"] + e["h"] / 2
        if any(p["x"] <= x <= p["x"] + p["w"] and p["y"] <= y <= p["y"] + p["h"] for p in pages):
            continue
        out.append({"name": plain(player._name(e)), "all": player._name(e), "x": int(x), "y": int(y), "w": e["w"]})
    down = len({t["x"] for t in out}) == 1 and len(out) > 1  # vertical tabs
    return sorted(out, key=lambda t: t["y"] if down else t["x"])


def shown(title: str) -> str:
    """The tab in front, from the title of the window."""
    return plain(_WINDOW.sub("", title.strip()))


def _now() -> str:
    return shown(player._title())


def _here(tabs: list[dict], title: str | None = None) -> int:
    """Which tab is in front; -1 when that is not certain."""
    title = _now() if title is None else title
    same = [i for i, t in enumerate(tabs) if t["name"] == title]
    return same[0] if len(same) == 1 else -1


def fits(want: str, name: str) -> bool:
    from . import onscreen

    if onscreen.fit(want, name) >= 0.75:
        return True
    k = lambda s: re.sub(r"[\W_]", "", s.casefold())  # noqa: E731
    return len(k(want)) >= 3 and k(want) in k(name)


async def _look(session) -> tuple[list[dict], list[dict]]:
    from . import onscreen

    elements = await onscreen.look(session)
    return elements, tabs_in(elements)


async def _wait(until, seconds: float = 2.0) -> bool:
    for _ in range(max(1, int(seconds / 0.05))):
        if until():
            return True
        await asyncio.sleep(0.05)
    return False


async def _mouse(b, line: str) -> None:
    from . import onscreen

    await b.raw([line])
    if onscreen.failed(b):
        raise InstantError("The click did not go through.")


async def _write(b, text: str) -> None:
    """Words of ours at once, not letter by letter; the clipboard stays as it is."""
    from . import onscreen

    gate = getattr(b, "gate", None)
    if gate is not None:
        gate.whole.add(text)
        gate.ours = "words of Apollo's own"
    try:
        await b.raw([f"type {json.dumps(text, ensure_ascii=False)}"])
    finally:
        if gate is not None:
            gate.ours = ""
    if onscreen.failed(b):
        raise InstantError("I could not write there.")


def _short(name: str, most: int = 60) -> str:
    return name if len(name) <= most else name[: most - 1].rstrip() + "…"


async def _search(session, b, want: str) -> dict | None:
    """A tab that the strip does not show, or whose site has the name (a
    conversation of ChatGPT): the browser's own tab search lists all of them,
    also those of its other windows, with their addresses."""
    from . import onscreen

    await player._press(b, "control+shift+a")
    rows = []
    for _ in range(16):
        await asyncio.sleep(0.12)
        elements = await onscreen.look(session)
        rows = [e for e in elements if e.get("role") == "row" and re.search(r"Open Tab|Onglet ouvert", player._name(e), _I) and all(isinstance(e.get(k), (int, float)) for k in "xywh")]
        if rows:
            break
    good = [e for e in rows if fits(want, re.sub(r"\s+\S+ (?:\d+ \w+ ago|il y a .*) ?(?:Open Tab|Onglet ouvert).*$", "", player._name(e))) or fits(want, player._name(e))]
    return good[0] if good else None


async def _go(session, b, intent, want: str) -> str:
    elements, tabs = await _look(session)
    if not tabs:
        raise InstantError("I don't see the tabs of this window.")
    if want.isdigit():
        n = int(want)
        if n > len(tabs):
            raise InstantError(f"There {'is' if len(tabs) == 1 else 'are'} only {len(tabs)} tab{'s' * (len(tabs) != 1)}.")
        good = [tabs[n - 1]]
    else:
        good = [t for t in tabs if fits(want, t["name"])]
    before = _now()
    if not good:
        row = await _search(session, b, want)
        if row is None:
            await player._press(b, "escape")
            raise InstantError(f"No open tab is called “{want}”. The tabs are: {_listed([t['name'] for t in tabs])}.")
        name = player._name(row)
        await player._click(session, b, row, 0.3)
        await _wait(lambda: _now() not in ("", before), 1.5)
        now = _now()
        return f"“{_short(now)}”." if now and now != before else f"“{_short(name.split(' Open Tab')[0])}”."
    at = next((i for i, t in enumerate(good) if t["name"] == before), -1)
    if at >= 0 and len(good) == 1:
        return f"You are on it: “{_short(before)}”."
    tab = good[(at + 1) % len(good)]  # said again, the next one of that name
    await _mouse(b, f"click {tab['x']} {tab['y']}")
    if not await _wait(lambda: _now() == tab["name"]):
        raise InstantError("I clicked on that tab, but another one is still shown.")
    many = f" One of {len(good)}. Say it again for the next one." if len(good) > 1 else ""
    return f"“{_short(tab['name'])}”.{many}"


def _listed(names: list[str], most: int = 8) -> str:
    names = [_short(n or "without a name", 40) for n in names]
    # "voir-anime.to" eight times, one after the other, told nobody anything.
    names = [f"{n} ({names.count(n)} times)" if names.count(n) > 1 else n for n in dict.fromkeys(names)]
    return "; ".join(names[:most]) + (f"; and {len(names) - most} more" if len(names) > most else "")


async def _other(session, b, intent) -> str:
    _, tabs = await _look(session)
    here = _here(tabs)
    if len(tabs) != 2 or here < 0:
        raise InstantError(f"There are {len(tabs)} tabs: {_listed([t['name'] for t in tabs])}. Say which one." if tabs else "I don't see the tabs of this window.")
    return await _go(session, b, intent, str(2 - here))


async def _list(session, b, intent) -> str:
    _, tabs = await _look(session)
    if not tabs:
        raise InstantError("I don't see the tabs of this window.")
    if len(tabs) == 1:
        return f"One tab: “{_short(tabs[0]['name'])}”."
    here = _here(tabs)
    return f"{len(tabs)} tabs: " + "; ".join(f"{i + 1}. {_short(t['name'] or 'without a name', 45)}{' (this one)' if i == here else ''}" for i, t in enumerate(tabs[:20])) + ("; and more." if len(tabs) > 20 else ".")


async def _how_many(session, b, intent) -> str:
    _, tabs = await _look(session)
    if not tabs:
        raise InstantError("I don't see the tabs of this window.")
    return f"{len(tabs)} tab{'s' * (len(tabs) != 1)} in this window."


async def _shut(session, b, some: list[dict]) -> int:
    """Closes tabs with the middle button, the last one first so that the
    others keep their place. Says how many are gone."""
    from . import closing

    _, before = await _look(session)
    for t in sorted(some, key=lambda t: (-t["x"], -t["y"])):
        await _mouse(b, f"click {t['x']} {t['y']} middle")
        await asyncio.sleep(0.12)
    for _ in range(12):
        await asyncio.sleep(0.1)
        _, now = await _look(session)
        if len(before) - len(now) >= len(some):
            break
    if len(before) > len(now):
        closing.tabs(len(before) - len(now))
    return len(before) - len(now)


async def _close_here(session, b, intent) -> str:
    """The tab in front."""
    from . import closing

    _, before = await _look(session)
    if len(before) == 1:
        raise InstantError("It is the only tab: closing it closes the window. Say “close the window” for that.")
    b.closes_tab = True
    await player._press(b, "control+w")
    if not before:
        closing.tabs(1)
        return "Closed the tab."
    for _ in range(15):
        await asyncio.sleep(0.08)
        _, now = await _look(session)
        if len(now) < len(before):
            closing.tabs(len(before) - len(now))
            return "Closed the tab. Say “bring it back” if you need it."
    raise InstantError("The tab is still there. The page may be asking whether you really want to leave.")


async def _close(session, b, intent, want: str) -> str:
    _, tabs = await _look(session)
    if want.isdigit():
        good = tabs[int(want) - 1 : int(want)]
        if not good:
            raise InstantError(f"There {'is' if len(tabs) == 1 else 'are'} only {len(tabs)} tab{'s' * (len(tabs) != 1)}.")
    else:
        good = [t for t in tabs if fits(want, t["name"])]
    if not good:
        raise InstantError(f"No open tab is called “{want}”. The tabs are: {_listed([t['name'] for t in tabs])}.")
    if len(good) > 1:
        names = [f"close tab {tabs.index(t) + 1}" for t in good]
        ends = [(t["name"], n) for t, n in zip(good, names)]
        raise Question(f"There are {len(good)}: {_listed([t['name'] for t in good])}. Which one, the first, the second…, or all of them?", ends[:5], f"close all the {want} tabs, yes")
    if len(tabs) == 1:
        raise InstantError("It is the only tab: closing it closes the window. Say “close the window” for that.")
    if not await _shut(session, b, good):
        raise InstantError("The tab is still there. The page may be asking whether you really want to leave.")
    return f"Closed “{_short(good[0]['name'])}”. Say “reopen the tab” to get it back."


async def _close_all(session, b, intent, want: str, sure: bool) -> str:
    _, tabs = await _look(session)
    good = [t for t in tabs if fits(want, t["name"])]
    if not good:
        raise InstantError(f"No open tab is called “{want}”.")
    if len(good) == len(tabs):
        raise InstantError("Those are all the tabs of this window. Say “close the window” for that.")
    if len(good) > 1 and not sure:
        raise Question(f"Close these {len(good)} tabs: {_listed([t['name'] for t in good])}? Say yes or no.", [("", f"close all the {want} tabs, yes")])
    gone = await _shut(session, b, good)
    if gone < len(good):
        raise InstantError(f"{gone} of {len(good)} closed. A page may be asking whether you really want to leave.")
    return f"Closed {gone} tab{'s' * (gone != 1)}."


async def _close_many(session, b, intent, which: str, sure: bool) -> str:
    _, tabs = await _look(session)
    here = _here(tabs)
    if here < 0:
        raise InstantError("I am not sure which tab you are on, so I closed nothing.")
    some = {"others": tabs[:here] + tabs[here + 1 :], "right": tabs[here + 1 :], "left": tabs[:here]}[which]
    if not some:
        return "There are no other tabs." if which == "others" else f"There are no tabs on the {which}."
    if not sure:
        what = "other tab" if which == "others" else "tab"
        side = "" if which == "others" else f" on the {which}"
        again = "close the other tabs, yes" if which == "others" else f"close the tabs to the {which}, yes"
        raise Question(f"Close the {len(some)} {what}{'s' * (len(some) != 1)}{side}: {_listed([t['name'] for t in some], 6)}? Say yes or no.", [("", again)])
    gone = await _shut(session, b, some)
    if gone < len(some):
        raise InstantError(f"{gone} of {len(some)} closed. A page may be asking whether you really want to leave.")
    return f"Closed {gone} tab{'s' * (gone != 1)}. Say “reopen the last {gone} tabs” to get them back." if gone > 1 else "Closed it. Say “reopen the tab” to get it back."


async def _reopen(session, b, intent, n: int) -> str:
    _, before = await _look(session)
    n = max(1, min(n, 20))
    for _ in range(n):
        await player._press(b, "control+shift+t")
        await asyncio.sleep(0.25)
    for _ in range(10):
        await asyncio.sleep(0.1)
        _, now = await _look(session)
        if len(now) >= len(before) + n:
            break
    if len(now) <= len(before):
        return "The browser has no closed tab left to open again."
    await _wait(lambda: bool(_now()), 0.5)
    return f"It is back: “{_short(_now())}”." if n == 1 else f"{len(now) - len(before)} tabs are back."


_ITEMS = {  # what is asked: (the line of the menu, what to say)
    "duplicate": (r"duplicate(?: tabs?)?|dupliquer", "Here it is a second time."),
    "pin": (r"pin(?: tab)?|[ée]pingler.*", "Pinned."),
    "unpin": (r"unpin(?: tab)?|(?:retirer|d[ée]tacher|ne plus [ée]pingler).*", "Unpinned."),
    "mute": (r"mute (?:tab|site)s?|(?:couper|d[ée]sactiver) le son.*", "That tab is silent now."),
    "unmute": (r"unmute (?:tab|site)s?|(?:r[ée]activer|activer) le son.*", "It has its sound back."),
    "window": (r"move tabs? to (?:a )?new window|move tabs? to another window|d[ée]placer l'onglet vers une nouvelle fen[êe]tre", "It has a window of its own."),
    "reading list": (r"add tabs? to reading list|ajouter l'onglet [àa] la liste de lecture", "It is in your reading list."),
    "duplicates": (r"close duplicate tabs|fermer les onglets en double", "The doubles are closed."),
    "split": (r"new split view with current tab|(?:afficher|nouvelle vue).*(?:fractionn|partag).*", "Side by side."),
"vertical": (r"use vertical tabs|(?:show|turn on) tabs vertically|utiliser les onglets verticaux", "The tabs are on the side now."),
    "horizontal": (r"use horizontal tabs|turn off vertical tabs|show tabs (?:at the top|horizontally)|utiliser les onglets horizontaux", "The tabs are at the top again."),
}
_ALREADY = {"pin": ("unpin", "It is pinned already."), "unpin": ("pin", "It is not pinned."), "mute": ("unmute", "It is silent already."), "unmute": ("mute", "Its sound is on already.")}


async def _menu(session, b, intent, want: str, act: str) -> str:
    """A line of the menu that a right click on the tab opens."""
    from . import onscreen

    _, tabs = await _look(session)
    if want:
        good = [t for t in tabs if fits(want, t["name"])]
        if not good:
            raise InstantError(f"No open tab is called “{want}”. The tabs are: {_listed([t['name'] for t in tabs])}.")
        tab = good[0]
    else:
        here = _here(tabs)
        if here < 0:
            same = [t for t in tabs if t["name"] == _now()]
            if not same:
                raise InstantError("I am not sure which tab you are on.")
            here = tabs.index(same[0])
        tab = tabs[here]
    before = _now()
    await _mouse(b, f"click {tab['x']} {tab['y']} right")
    lines: list[dict] = []
    for _ in range(14):
        await asyncio.sleep(0.08)
        lines = [e for e in await onscreen.look(session) if e.get("role") == "menuitem" and all(isinstance(e.get(k), (int, float)) for k in "xywh")]
        if lines:
            break
    find = lambda pattern: next((e for e in lines if re.fullmatch(rf"(?:{pattern})(?: (?:Ctrl|Maj|Shift)\+.*)?", player._name(e), _I)), None)  # noqa: E731
    pattern, done = _ITEMS[act]
    line = find(pattern)
    if line is None or line.get("enabled") is False:
        await player._press(b, "escape")
        if act in _ALREADY and find(_ITEMS[_ALREADY[act][0]][0]) is not None:
            return _ALREADY[act][1]
        if act == "duplicates":
            return "No page is open twice."
        raise InstantError("The menu of this tab does not have that." if lines else "The menu of the tab did not open.")
    await player._click(session, b, line, 0.3)
    if act in ("pin", "unpin", "mute", "unmute", "duplicates", "reading list"):
        return done if not want or act == "duplicates" else f"{done.rstrip('.')}: “{_short(tab['name'])}”."
    await _wait(lambda: _now() != before, 0.6)
    return done


async def _split(session, b, intent, pick: str, done: str) -> str:
    """The button of a split view, left of the address, and its menu."""
    from . import onscreen

    elements, _ = await _look(session)
    button = next((e for e in elements if e.get("role") == "button" and re.match(r"arrange split view|(?:organiser|disposer|r[ée]organiser).*(?:partag|fractionn|scind)", player._name(e), _I)), None)
    if button is None:
        raise InstantError("The tabs are not side by side here.")
    await player._click(session, b, button)
    for _ in range(12):
        await asyncio.sleep(0.08)
        line = next((e for e in await onscreen.look(session) if e.get("role") == "menuitem" and re.fullmatch(pick, player._name(e), _I)), None)
        if line:
            await player._click(session, b, line, 0.3)
            return done
    await player._press(b, "escape")
    raise InstantError("The menu of the split view does not have that.")


async def _shift(session, b, intent, way: str) -> str:
    """The tab itself moves along the strip."""
    _, tabs = await _look(session)
    here = _here(tabs)
    if here < 0:
        raise InstantError("I am not sure which tab you are on.")
    n = {"left": -1, "right": 1, "first": -here, "last": len(tabs) - 1 - here}[way]
    if n == 0 or not 0 <= here + n < len(tabs):
        return "It is there already."
    await player._press(b, *["control+shift+pageup" if n < 0 else "control+shift+pagedown"] * abs(n))
    await asyncio.sleep(0.25)
    _, now = await _look(session)
    if (at := _here(now)) != here + n:
        raise InstantError("The tab did not move. A pinned tab stays with the pinned ones." if at == here else "The tab moved, but not to where it should be.")
    return f"It is tab {at + 1} of {len(now)} now."


# ------------------------------------------------------- the page, the browser


async def _keys(session, b, intent, keys: str, said: str) -> str:
    await player._press(b, *keys.split())
    return said


async def _history(session, b, intent, way: str, n: int) -> str:
    from . import onscreen

    for i in range(n):
        note = await onscreen.go_through_history(session, b, way)
        if note is None:
            raise InstantError("I don't see the button for that.")
        if note:
            return note if i == 0 else f"{i} page{'s' * (i != 1)}: that is as far as it goes."
        await asyncio.sleep(0.35)
    return f"{n} pages {'back' if way == 'left' else 'forward'}." if n > 1 else ""


async def _zoom(session, b, intent, want: int) -> str:
    """From 100 % in the browser's own steps. Some have one at 133 % and some
    not, so the button that shows the zoom has the last word."""
    from . import onscreen

    steps = _ZOOMS.index(min(_ZOOMS, key=lambda z: abs(z - want))) - _ZOOMS.index(100)
    await player._press(b, "control+0", *["control+=" if steps > 0 else "control+-"] * abs(steps))
    now = _ZOOMS[_ZOOMS.index(100) + steps]
    for _ in range(3 if steps else 0):
        await asyncio.sleep(0.15)
        shown = next((int(m[1]) for e in await onscreen.look(session) if e.get("role") == "button" and (m := re.search(r"zoom.{0,12}?(\d{2,3}) ?%", player._name(e), _I))), None)
        if shown is None or shown == now:
            break
        here = min(_ZOOMS, key=lambda z: abs(z - shown))
        now = shown
        if abs(here - want) <= min(abs(z - want) for z in _ZOOMS):
            break
        await player._press(b, "control+=" if want > shown else "control+-")
        now = _ZOOMS[_ZOOMS.index(here) + (1 if want > shown else -1)]
    return f"{now} percent." if now == want else f"{now} percent, the nearest there is."


def _bar(elements) -> tuple[dict | None, str]:
    """The browser's find bar: its box, and "3/12"."""
    shut = next((e for e in elements if e.get("role") == "button" and re.fullmatch(r"close find bar|fermer la barre de recherche", player._name(e), _I)), None)
    if shut is None:
        return None, ""
    near = [e for e in elements if isinstance(e.get("y"), (int, float)) and abs(e["y"] + e["h"] / 2 - shut["y"] - shut["h"] / 2) < 24 and e["x"] < shut["x"]]
    box = next((e for e in near if e.get("role") == "field"), None)
    for e in near:
        for words in (player._name(e), str(e.get("value") or ""), str(e.get("label") or "")):
            if m := re.search(r"(\d+)\s*(?:/|of|sur)\s*(\d+)", words):
                return box, f"{m[1]}/{m[2]}"
            if re.fullmatch(r"no results?|aucun r[ée]sultat", words, _I):
                return box, "0/0"
    return box, ""


async def _match(session, b, intent, keys: str) -> str | None:
    from . import onscreen

    box, before = _bar(await onscreen.look(session))
    if box is None:
        return None  # nothing is being looked for in the page
    if before == "0/0":
        return "It is not on this page."
    await player._press(b, keys)
    for _ in range(5):
        await asyncio.sleep(0.1)
        _, count = _bar(await onscreen.look(session))
        if count and (count != before or count.endswith("/1")):
            break
    return f"{count.replace('/', ' of ')}." if count else ""


async def _find(session, b, intent, words: str) -> str:
    from . import onscreen

    await player._press(b, "control+f")
    await asyncio.sleep(0.15)
    await _write(b, words)
    count = ""
    for _ in range(8):
        await asyncio.sleep(0.12)
        _, count = _bar(await onscreen.look(session))
        if count and not count.endswith("/0"):
            break
    if not count:
        return f"“{words}” is marked in the page, if it is there. I cannot read the browser's count."
    n = int(count.split("/")[1])
    return f"“{words}” is not on this page." if n == 0 else f"“{words}” is here {'once' if n == 1 else f'{n} times'}. Say “next match” to go through them."


async def _page(session, b, intent, where: str, words: str, said: str) -> str:
    """One of the browser's own pages, in a tab of its own."""
    from urllib.parse import quote

    app = str(session.front_app() or "").casefold()
    scheme = "edge" if "edge" in app else "brave" if "brave" in app else "chrome"
    if where.startswith("settings/shields") and scheme != "brave":
        raise InstantError("Only Brave has that page.")
    if where.startswith("bookmarks") and scheme == "edge":
        where = where.replace("bookmarks", "favorites")
    from . import onscreen

    await player._press(b, "control+t")
    await asyncio.sleep(0.15)
    target = f"{scheme}://{where}{quote(words) if words else ''}"
    await _write(b, target)
    for _ in range(6):  # is it really in the address bar?
        if there := onscreen.address(await onscreen.look(session)).startswith(target):
            break
        await asyncio.sleep(0.08)
    gate = getattr(b, "gate", None)
    if there and gate is not None:
        gate.ours = "an address, written and read back by Apollo"
    try:
        await player._press(b, "enter")
    finally:
        if gate is not None:
            gate.ours = ""
    start = re.escape(target.partition("?")[0].rstrip("/"))
    for _ in range(25):
        await asyncio.sleep(0.12)
        if re.match(rf"(?:{start}|(?:chrome|edge|brave)://{re.escape(where.partition('?')[0].rstrip('/'))})", onscreen.address(await onscreen.look(session)), _I):
            break
    else:
        raise InstantError("The page did not open.")
    return said.format(words)


async def _bookmarks_bar(session, b, intent, way: str) -> str:
    """Its key shows it and hides it. Which of the two it was is seen by the
    page, which moves down or up."""

    async def top() -> float:
        elements, _ = await _look(session)
        return min((e["y"] for e in elements if e.get("role") == "document" and isinstance(e.get("y"), (int, float)) and e.get("w", 0) > 200), default=0)

    async def turn(was: float) -> float:
        await player._press(b, "control+shift+b")
        for _ in range(8):
            await asyncio.sleep(0.1)
            if (now := await top()) != was:
                return now
        raise InstantError("I pressed its key, but the page did not move. It may be shown on new tabs only.")

    was = await top()
    now = await turn(was)
    if (now > was) == (way == "on"):
        return "The bookmarks bar is there." if way == "on" else "The bookmarks bar is hidden."
    await turn(now)
    return "It is there already." if way == "on" else "It is hidden already."


async def _full_screen(session, b, intent, way: str) -> str:
    """The video, when one is there; else the whole window."""
    from . import onscreen

    if way == "on" and (note := await onscreen.button(session, b, "full screen")):
        return note
    _, tabs = await _look(session)
    if way == "off" and tabs:
        return "It is not in full screen."
    if way == "on" and not tabs:
        return "It fills the screen already. Say “exit full screen” to go back."
    for key in ("f11",) if way == "on" else ("escape", "f11"):  # a video leaves with Escape, the window with F11
        await player._press(b, key)
        for _ in range(6):
            await asyncio.sleep(0.15)
            _, now = await _look(session)
            if bool(now) != bool(tabs):
                return "Full screen. Say “exit full screen” to go back." if way == "on" else "Back to normal."
    raise InstantError("The window did not change.")


_TONGUE = {"anglais": "english", "français": "french", "francais": "french", "espagnol": "spanish", "allemand": "german", "italien": "italian", "portugais": "portuguese", "néerlandais": "dutch", "neerlandais": "dutch"}
_IN_FRENCH = {"english": "anglais", "french": "français", "spanish": "espagnol", "german": "allemand", "italian": "italien", "portuguese": "portugais", "dutch": "néerlandais"}


async def _translate(session, b, intent, tongue: str) -> str | None:
    """With the browser's own translation, from the menu of the page."""
    from . import onscreen

    elements, _ = await _look(session)
    if tongue == "original":  # the page as it came
        await player._press(b, "control+r")
        return "The page as it was written."
    page = max((e for e in elements if e.get("role") == "document" and all(isinstance(e.get(k), (int, float)) for k in "xywh")), key=lambda e: e["w"] * e["h"], default=None)
    if page is None:
        raise InstantError("I don't see the page.")
    # Beside the text, where a right click means the page and not a link or a picture.
    x, y = int(page["x"] + 6), int(page["y"] + page["h"] * 0.6)
    await _mouse(b, f"click {x} {y} right")
    lines: list[dict] = []
    for _ in range(14):
        await asyncio.sleep(0.08)
        lines = [e for e in await onscreen.look(session) if e.get("role") == "menuitem"]
        if lines:
            break
    line = next((e for e in lines if re.match(r"translate to|traduire en", player._name(e), _I)), None)
    if line is None:
        await player._press(b, "escape")
        raise InstantError("The browser offers no translation for this page. It may be in your language already.")
    into = re.sub(r"^(?:translate to|traduire en)\s+", "", player._name(line), flags=_I).casefold()
    await player._click(session, b, line, 0.3)
    for _ in range(12):  # its small window says so when it cannot
        await asyncio.sleep(0.1)
        if re.search(r"(?:couldn't|could not|can't|cannot) be translated|n'a pas pu|impossible de traduire", player._title(), _I):
            await player._press(b, "escape")
            raise InstantError("The browser could not translate this page.")
    want = _TONGUE.get(tongue, tongue)
    if want and want != "original" and want not in into and _IN_FRENCH.get(want, want) not in into:
        return f"The browser translates into {into.capitalize()}. To have {want.capitalize()}, open the three dots of its translation box and choose another language."
    return f"The browser translates the page into {into.capitalize()}."


async def _pdf(session, b, intent, name: str, place: str) -> str:
    """The browser's print window, with "Save as PDF" as its printer; then
    Windows' window for the name and the place (dialogs.py)."""
    from . import dialogs, onscreen

    await player._press(b, "control+p")
    kind = None
    for _ in range(40):
        await asyncio.sleep(0.15)
        kind = next((e for e in await onscreen.look(session) if e.get("role") == "combobox" and re.match(r"destination|imprimante|printer", player._name(e), _I)), None)
        if kind:
            break
    if kind is None:
        raise InstantError("The print window did not open.")
    pdf = r"save as pdf|enregistrer au format pdf|enregistrer en pdf"
    if not re.search(pdf, str(kind.get("value") or ""), _I):
        await player._click(session, b, kind)
        choice = None
        for _ in range(12):
            await asyncio.sleep(0.1)
            choice = next((e for e in await onscreen.look(session) if e.get("role") in ("row", "menuitem", "text", "option", "cell") and re.fullmatch(pdf, player._name(e), _I)), None)
            if choice:
                break
        if choice is None:
            await player._press(b, "escape", "escape")
            raise InstantError("I don't find “Save as PDF” in the print window.")
        await player._click(session, b, choice)
    for _ in range(25):
        await asyncio.sleep(0.15)
        save = next((e for e in await onscreen.look(session) if e.get("role") == "button" and re.fullmatch(r"save|enregistrer", player._name(e), _I)), None)
        if save and save.get("enabled") is not False:
            await player._click(session, b, save)
            for _ in range(80):
                await asyncio.sleep(0.1)
                if (window := dialogs.shown()) is not None:
                    break
            else:
                raise InstantError("The window for the name did not come up.")
            await asyncio.sleep(0.2)
            if name or place:
                return await dialogs._save(session, b, window[0], window[2], name, place, "")
            _, box = await dialogs._field(session)
            return f"It will be called “{box.get('value')}”, in {window[2].rstrip(chr(92)).rpartition(chr(92))[2] or 'this folder'}. Say “save”, or another name or place."
    raise InstantError("The print window is open. Press Save there.")


async def _reader(session, b, intent) -> str:
    elements, _ = await _look(session)
    if "edge" in str(session.front_app() or "").casefold():
        await player._press(b, "f9")
        return "The reader."
    button = next((e for e in elements if e.get("role") == "button" and re.search(r"speedreader|reading mode|reader mode|mode lecture", player._name(e), _I)), None)
    if button is None:
        raise InstantError("The browser has no reader for this page. It has one for articles only.")
    await player._click(session, b, button)
    return "The reader."


async def run(session, b, intent: Intent) -> str | None:
    """What to say, "" for nothing, None when it is not the browser's after all."""
    act, *more = intent.keys
    return await {
        "list": _list, "count": _how_many, "go": _go, "other": _other, "close": _close, "here": _close_here, "close all": _close_all, "close many": _close_many, "reopen": _reopen, "menu": _menu, "split": _split, "shift": _shift,
        "press": _keys, "history": _history, "zoom": _zoom, "match": _match, "find": _find, "page": _page, "bar": _bookmarks_bar, "full": _full_screen, "translate": _translate, "pdf": _pdf, "reader": _reader,
    }[act](session, b, intent, *more)  # fmt: skip
