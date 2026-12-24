"""Ordinary ways to say what he can do already: "that's too loud", "mute
that", "go back to the browser", "set an alarm for seven".

Of 109 sentences of a normal day, written down without a look at the code
(2026-12-24), about twenty went to the model: four seconds, and sometimes the
wrong thing, for something that needs none. Here such a sentence becomes the
one the rest of the program knows. Nothing is done here, and a sentence that
could mean something else in the program in front is left alone."""

from __future__ import annotations

import re
import sys
import time
from collections import deque

from ..instant import Intent
from . import slips

_I = re.I
_LEAD = re.compile(r"^(?:(?:please|can you|could you|would you|hey|okay|ok|so|now|and|apollo|s'il te pla[îi]t|tu peux|est-ce que tu peux)[\s,]+)+", _I)
_TAIL = re.compile(r"(?:[\s,]+(?:please|now|for me|thanks|thank you|s'il te pla[îi]t|stp|maintenant))+$", _I)
_BROWSER = re.compile(r"brave|chrome|edge|firefox|opera|vivaldi", _I)
_CHAT = re.compile(r"discord|whatsapp|telegram|messenger|slack|teams|signal|chatgpt|claude", _I)
_NUMBER = {w: str(i) for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
_NOMBRE = {w: str(i) for i, w in enumerate("une deux trois quatre cinq six sept huit neuf dix onze douze".split(), 1)}
_WORD = "|".join({**_NUMBER, **_NOMBRE})
_UNIT = r"(?:minutes?|mins?|seconds?|secs?|hours?|heures?|days?|times?|percent|jours?)"
_CLOCK = re.compile(r"^(?:remind me|tell me|wake me|(?:set|put|make|create)\b.*\b(?:alarm|reminder)|alarm|r[ée]veille[- ]moi|rappelle[- ]moi|(?:mets|r[èe]gle|programme)\b.*\b(?:r[ée]veil|alarme|rappel))\b", _I)

# The last things he said, for "what did you say?". In memory only.
told: deque[tuple[float, str]] = deque(maxlen=3)


def note(text: str) -> None:
    if text.strip():
        told.append((time.monotonic(), text.strip()))


def _hour(said: str) -> str:
    """"at seven", "at half past seven", "at 7 in the evening": as a clock shows it."""
    digits = lambda w: _NUMBER.get(w.casefold()) or _NOMBRE.get(w.casefold()) or w  # noqa: E731
    n = rf"(?P<n>{_WORD}|\d{{1,2}})"
    said = re.sub(rf"\b(?P<lead>at|for|around|by) (?:a )?half past {n}\b", lambda m: f"{m['lead']} {digits(m['n'])}:30", said, flags=_I)
    said = re.sub(rf"\b(?P<lead>at|for|around|by) (?:a )?quarter past {n}\b", lambda m: f"{m['lead']} {digits(m['n'])}:15", said, flags=_I)
    said = re.sub(rf"\b(?P<lead>at|for|around|by) (?:a )?quarter to {n}\b", lambda m: f"{m['lead']} {(int(digits(m['n'])) - 2) % 12 + 1}:45", said, flags=_I)
    said = re.sub(rf"\b(?P<lead>at|for|around|by|[àa]|pour) (?P<n>{_WORD})(?P<m> (?:thirty|fifteen|forty[- ]five|trente|quinze|et demie?|et quart))?\b(?! {_UNIT}(?<!heures)(?<!heure)\b)",
                  lambda m: f"{m['lead']} {digits(m['n'])}" + (":" + ("30" if re.search(r"thirty|trente|demi", m["m"], _I) else "15" if re.search(r"fifteen|quinze|quart", m["m"], _I) else "45") if m["m"] else ""), said, flags=_I)  # fmt: skip
    said = re.sub(rf"\b(?P<lead>[àa]|pour|vers) (?P<n>\d{{1,2}}) heures? (?P<m>et demie?|et quart|trente|quinze|moins le quart)\b", lambda m: f"{m['lead']} {(int(m['n']) - 2) % 12 + 1}h45" if m["m"].casefold().startswith("moins") else f"{m['lead']} {m['n']}h{'30' if re.match(r'et d|tre', m['m'], _I) else '15'}", said, flags=_I)
    said = re.sub(r"(?<=\d) (?:in the morning|du matin)\b", " am", said, flags=_I)
    said = re.sub(r"(?<=\d) (?:in the (?:evening|afternoon)|at night|du soir|de l'apr[èe]s[- ]midi)\b", " pm", said, flags=_I)
    said = re.sub(r"\b(alarm|reminder) for (?=(?:today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b)", r"\1 ", said, flags=_I)
    said = re.sub(r"^(?:mets|r[èe]gle|programme)(?:[- ]moi)? (?:un |le |mon |une |l')?(?:r[ée]veil|alarme) ", "réveille-moi ", said, flags=_I)
    if m := re.match(rf"^(?P<r>remind me|rappelle[- ]moi) (?P<what>(?:to |de |d').+?) (?P<when>(?:in|dans) (?:an?|une?|\d+|half an|{_WORD})(?: ?(?:and a half))? {_UNIT}(?: and a half)?)$", said, _I):
        said = f"{m['r']} {m['when']} {m['what']}"
    return said


def default_browser() -> str:
    """The browser that Windows opens links with; "" when it is none he knows."""
    if sys.platform != "win32":
        return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as key:
            its = str(winreg.QueryValueEx(key, "ProgId")[0])
    except OSError:
        return ""
    return next((name for part, name in (("brave", "Brave"), ("chrome", "Chrome"), ("firefox", "Firefox"), ("msedge", "Edge"), ("opera", "Opera"), ("vivaldi", "Vivaldi")) if part in its.casefold()), "")


_FILE = r"(?:cv|c\.v\.|resume|r[ée]sum[ée]|thesis|essay|homework|contract|invoice|tax return|cover letter|contrat|facture|devoirs?|m[ée]moire|lettre de motivation)"
_SOUND = r"(?:sound|audio|son)"
_CURRENCY = r"(?:euros?|dollars?|bucks|pounds?|yen|francs?|swiss francs?|canadian dollars?|bitcoins?|crowns?|zloty|rupees?|yuan|won|pesos?)"
# (what is said, what the rest of the program knows, where it does not count)
_SAME = (
    (r"(?:(?:that|it|this|the (?:sound|music|video|volume))(?:'s| is) |way )?(?:way |much |a bit |a little |still )?too loud|not so loud|(?:a bit |a little )?quieter|(?:c'est |le son est )?(?:beaucoup |un peu )?trop fort|moins fort", "turn it down", None),
    (r"(?:(?:that|it|this|the (?:sound|music|video|volume))(?:'s| is) )(?:way |much |a bit |a little |still )?too quiet|i (?:can't|cannot|can barely|can hardly) hear (?:it|anything|a thing|the (?:video|music|sound|movie|film))|(?:a bit |a little )?louder|(?:c'est |le son est )?pas assez fort|plus fort|je n'entends rien", "turn it up", None),
    (r"mute (?:that|it|this|everything|the (?:sound|video|music|pc|computer|audio))|coupe (?:ça|le son)", "mute", _CHAT),
    (rf"(?:put|turn|bring|switch|get) the {_SOUND} (?:back )?on(?: again)?|(?:put|bring|get|turn) the {_SOUND} back(?: on)?|i want the {_SOUND} back|remets le son", "unmute", None),
    # The user's own words, 2026-12-24.
    (r"(?:lower|decrease|reduce|turn down) the (?:volume|sound) of the (?:video|music|song|film|movie)|baisse le (?:son|volume) de la (?:vid[ée]o|musique)", "volume down", None),
    (r"(?:raise|increase|turn up) the (?:volume|sound) of the (?:video|music|song|film|movie)|(?:monte|augmente) le (?:son|volume) de la (?:vid[ée]o|musique)", "volume up", None),
    (r"(?:open|show(?: me)?|focus|ouvre|affiche) (?:the |my |le |mon )?(?:work ?(?:space|station)|espace de travail) (?:number )?(?P<x>[1-9]|one|two|three|four|five|six|seven|eight|nine|un|deux|trois|quatre|cinq)", "go to workspace {x}", None),
    (r"(?:cross|x) (?:this|that|it|the window)(?: (?:up|out|off))?|(?:close|shut) (?:this|that|it) (?:up|off|out|down)", "close this", re.compile(r"word|notepad|docs|excel", _I)),
    (r"(?:look|watch|see) out (?:my|the|this) screen", "look at my screen", None),
    (r"(?:tell me |say )?what (?:are you|you(?:'re| are)|do you|you) (?:reading|read|see|seeing)(?: (?:now|here|there|on (?:the|my|this) (?:screen|page)))?", "tell me what you see", None),
    (r"play (?:something|anything|me something|a song|some songs?|some music|some tunes)|put (?:on )?(?:some |a bit of )?music(?: on)?|put something on|mets (?:de la|un peu de) musique|joue quelque chose", "play music", None),
    (r"(?:write (?:this|that) down|write down|note(?: (?:this|that))?(?: down)?|note[- ]moi|note (?:ça|que))[:,] ?(?P<x>.{2,200})", "take a note: {x}", None),
    (rf"(?:find|look for|where(?:'s| is)|search for|get(?: me)?|cherche|trouve|o[ùu] est) (?:my|the|mon|ma|mes|le|la) (?P<x>{_FILE})(?: (?:on (?:my|this|the) (?:computer|pc)|sur (?:mon|l')ordinateur))?", "find the file {x}", None),
    (r"(?:open|go to|start) (?:youtube|you tube) and (?:search|look)(?: for)? (?P<x>.{2,80})|ouvre youtube et cherche (?P<y>.{2,80})", "search {x} on YouTube", None),
    (r"(?:find|show|look for|get|cherche|trouve)(?:[- ]moi| me)? (?:a |an |some |une? |des )?(?:good |funny |youtube )?(?:videos?|vid[ée]os?|tutorials?|tuto(?:riel)?s?) (?:about|on|of|for|sur) (?P<x>(?!this\b|that\b|it\b|my\b).{2,80})", "search {x} on YouTube", None),
    (r"scroll (?P<x>down|up) (?:slowly|gently|a little(?: bit)?|just a bit)", "scroll {x} a bit", None),
    (r"zoom (?P<x>in|out) on (?:the|this|that) (?:picture|page|image|photo|text)", "zoom {x}", None),
    (r"(?:open|go to|show(?: me)?|switch to) the last tab", "go to the last tab", None),
    (r"(?:make it |go to |put it in |switch to |use )?(?:the )?(?:theatre|cinema|wide) mode", "theater mode", None),
    # French (100 sentences, 2026-12-24)
    (r"(?:quel temps (?:fait[- ]il|il fait)|(?:il|[çc]a) (?:va )?(?:fait|faire) quel temps|(?:c'est quoi |quelle est )?la m[ée]t[ée]o)(?P<x> demain)?(?: (?:aujourd'hui|dehors|ici))?", "google météo{x}", None),
    (r"(?:baisse|diminue|r[ée]duis) un peu (?:le (?:son|volume)|[çc]a)", "turn it down a bit", None),
    (r"(?:monte|augmente) un peu (?:le (?:son|volume)|[çc]a)", "turn it up a bit", None),
    (r"(?:je n'|j')entends (?:rien|pas)|on (?:n')?entend (?:rien|pas)", "i can't hear anything", None),
    (r"(?:remets |va [àa] |passe [àa] )?(?:la )?(?:chanson|musique|piste) (?:d'avant|pr[ée]c[ée]dente)", "previous song", None),
    (r"(?:descends|va|d[ée]file) (?:jusqu'en|tout en|jusqu'au) bas|(?:va|descends) (?:[àa] la|jusqu'[àa] la) fin(?: de la page)?", "scroll to the bottom", None),
    (r"(?:passe|bascule|retourne|reviens) sur (?P<x>discord|spotify|steam|brave|chrome|firefox|blender|godot|freecad|paint|(?:le )?bloc[- ]notes)", "switch to {x}", None),
    (r"(?:mets|passe) (?:la|cette) fen[êe]tre en plein [ée]cran", "make the window full screen", None),
    (r"ouvre (?:mes|les) t[ée]l[ée]chargements|ouvre (?:le )?dossier t[ée]l[ée]chargements", "open my downloads", None),
    (r"(?:qu'est[- ]ce que tu (?:sais|peux) faire|tu (?:sais|peux) faire quoi|que (?:sais|peux)[- ]tu faire)", "what can you do", None),
    (r"(?:tu peux )?r[ée]p[èe]te(?:r)?(?: (?:[çc]a|s'il te pla[iî]t))?|redis(?:[- ](?:le|moi [çc]a))?|(?:tu as|t'as) dit quoi|qu'est[- ]ce que tu as dit", "say that again", None),
    (r"qu'est[- ]ce qui (?:prend|utilise|bouffe|mange)(?: (?:toute?|autant de))?(?: (?:de la|la|ma))? (?:m[ée]moire|ram)", "what is using my memory", None),
    (r"ne l'envoie pas|n'envoie (?:pas|rien)|l'envoie pas", "don't send it", None),
    (r"envoie(?:[- ]le|[- ]la|[- ][çc]a)?", "send it", None),
    (r"non,? pas (?:[çc]a|celui[- ]l[àa]|celle[- ]l[àa])|c'est pas [çc]a", "no, not that", None),
    (r"arr[êe]te d'[ée]couter|(?:n')?[ée]coute plus|ne m'[ée]coute plus", "stop listening", None),
    (r"(?:montre|ouvre|affiche)(?:[- ]moi)? mes notes", "show my notes", None),
    (rf"convertis (?P<x>.{{1,30}}?{_CURRENCY}) en (?P<y>{_CURRENCY})", "google {x} en {y}", None),
    (r"(?:mets|joue|passe)(?:[- ]moi)? (?:du|un peu de) (?P<x>jazz|rock|rap|blues|reggae|metal|funk|soul|classique|lo-?fi)", "play some {x} music", None),
    (r"(?:open|go to|start) google and (?:search|look)(?: for)? (?P<x>.{2,80})", "search for {x}", None),
    (rf"how (?:many|much) {_CURRENCY} (?:is|are|do i get for|in|make) .{{1,30}}{_CURRENCY}|how much is .{{1,30}}{_CURRENCY} in {_CURRENCY}|convert .{{1,30}}{_CURRENCY} (?:in)?to {_CURRENCY}|combien font .{{1,30}}{_CURRENCY} en {_CURRENCY}", "look up {all}", None),
    (r"(?:what(?:'s| is|'ll be| will be) the date tomorrow|what date is (?:it )?tomorrow|what day is (?:it )?tomorrow|quel jour (?:on est|sommes-nous) demain)", "what's tomorrow's date", None),
    (r"(?:close|kill|quit|stop) (?:whatever|what|the (?:app|program|thing)(?: that)?)(?:'s| is)? (?:using|eating|taking)(?: up)? (?:the most|all(?: my| the)?|so much) (?P<x>memory|ram|cpu)", "what's using the most memory", None),
    (r"(?:show(?: me)?|list|what are) (?:my |the |all my )?(?:reminders|alarms|timers)|what (?:alarms|timers) (?:do i have|are (?:there|set|running))|(?:montre|quels sont) mes (?:rappels|r[ée]veils|minuteurs)", "what reminders do I have", None),
    (r"set (?:a|an|the) (?P<x>(?!alarm\b)[a-z]+) timer (?:for|of|to) (?P<y>.{3,40})", "set a timer for {y} for the {x}", None),
)  # fmt: skip
_SAME = tuple((re.compile(rf"^(?:{p})$", _I), means, no) for p, means, no in _SAME)
# (the program in front, what is said, what the rest of the program knows)
_HERE = (  # 140 sentences for Spotify, Steam and Notepad, 2026-12-24
    (r"paint", r"(?:try|drop|now|do|and|give me|throw(?: in)?|trawl|draws?)[\s,]+(?:(?:with|to draw|drawing) )?(?P<x>(?:a|an|the|some|two|three|four|five|\d+) .{2,60})", "draw {x}"),
    (r"paint", r"(?:drop|draw|trawl)[\s,]+(?P<x>(?!(?:a|an|the|it|this|that|on|in|me|some|my|with)\b)(?:red|blue|green|yellow|black|white|orange|purple|pink|brown|grey|gray|big|small|large|little|sun|house|tree|star|heart|circle|square|triangle|car|boat|flower|cat|dog)\b.{0,50})", "draw a {x}"),
    (r"discord", r"(?:answer|pick up|accept|take|join|press answer(?:ing)?|r[ée]ponds? [àa]|d[ée]croche|prends|accepte)(?: (?:the|this|that|his|her|my|l'|le|cet|son))? ?(?:call|phone|appel|t[ée]l[ée]phone)", "click on join call"),
    # Only in a browser: a shop has a search field of its own.
    (r"brave|chrome|edge|firefox|opera|vivaldi", r"search (?:on |in |through )?(?:this|the) (?:page|site|article) for (?:the word )?(?P<x>.{1,60})|(?:look|search) for (?:the word )?(?P<y>.{1,60}) on this page", "find the word {x} on this page"),
    (r"spotify", r"(?:play (?:it|this|that|this (?:song|one)|the song) (?:again|over)|(?:start|play) (?:it|this|the (?:song|track)) (?:over|from the (?:start|beginning))(?: again)?|restart (?:it|this|the (?:song|track)))", "previous song"),
    (r"spotify", r"(?:play|put on) (?:something|anything|some songs?|the (?:best|top|greatest|biggest) (?:songs?|hits)|the hits|songs) (?:by|of|from) (?P<x>.{2,50})", "play the artist {x}"),
    (r"spotify", r"shuffle (?:my |the |these )?(?:songs?|music|playlist)|play (?:them|it|this|these) (?:in )?(?:a )?random(?:ly| order)?", "shuffle"),
    (r"spotify", r"(?:stop|no more|quit) shuffling|(?:stop|no more) (?:the )?shuffle|play (?:them|it) in order", "turn off shuffle"),
    (r"spotify", r"go back (?:one|a) (?:song|track)", "previous song"),
    (r"spotify", r"(?:search|look) for (?P<x>(?!.* (?:on|in|sur) (?:spotify|steam|you ?tube|google|epic(?: games)?|the (?:web|internet)|amazon|discord|twitch)\b).{2,60})", "search for {x} on Spotify"),
    (r"steam", r"(?:show(?: me)?|open|see|go to) (?:all )?my games", "open my library on Steam"),
    (r"steam", r"(?:who(?:'s| is)|which friends are|are any friends|is any(?:one|body)) (?:online|playing)(?: now| right now)?", "show my friends on Steam"),
    (r"steam", r"what(?:'s| is) (?:downloading|being downloaded)|(?:pause|resume|stop|show(?: me)?|open|check) (?:the |my )?downloads?|update (?:all )?my games|(?:is there|are there)(?: an?| any)? updates?|check for updates|how long until (?:it|the download)(?:'s| is) (?:done|finished|ready)", "open the downloads on Steam"),
    (r"steam", r"(?:search|look) for (?:an? |some )?(?P<x>(?!.* (?:on|in|sur) (?:spotify|steam|you ?tube|google|epic(?: games)?|the (?:web|internet)|amazon|discord|twitch)\b).{2,50}?)(?: games?)?", "search for {x} on Steam"),
    (r"steam", r"is (?P<x>(?!(?:it|this|that|there|the game|this game)\b)[\w:' ]{2,40}?) (?:on sale|cheaper|cheap)(?: now| right now)?", "how much is {x} on Steam"),
    (r"notepad|winword|wordpad|write", r"(?:fix|check|correct) (?:my |the )?(?:spelling|typos?|grammar|mistakes|errors)", "correct the mistakes"),
    (r"", r"close (?:it |this |the window |the file )?without saving(?: it)?|don't save and close|ferme(?:r)? sans enregistrer", "close this window"),
    (r"", r"undo (?:the|my) last (?:thing|action|step|change)(?: (?:i did|you did))?", "undo"),
    (r"", r"who(?:'s| is)? (?:sings?|singing|playing) (?:this|that|it|this (?:song|one))|who(?:'s| is) (?:singing|the singer)|what album is (?:this|it) (?:from|on)|qui chante(?: (?:[çc]a|cette chanson))?", "what song is this"),
)  # fmt: skip
_HERE = tuple((re.compile(front, _I), re.compile(rf"^(?:{p})$", _I), means) for front, p, means in _HERE)
_BIGGER = re.compile(r"^(?:make (?:the |this |that )?(?:text|letters|page|website|site|font|writing|words) (?:a (?:bit|little|lot) |much )?(?P<how>bigger|larger|smaller)|(?:it's|that's|the (?:text|page)(?: is|'s)|this is) (?:way |much |a bit )?too (?P<how2>small|big)(?: (?:to read|for me))?|i can't read (?:this|that|it)[,:]? (?:it's )?too small|(?:c'est|le texte est) trop petit|(?:agrandis|grossis) (?:le texte|la page))$", _I)  # fmt: skip
_TO_BROWSER = re.compile(r"^(?:go (?:back )?to|(?:go )?back to|open|switch (?:back )?to|show me|bring up|(?:retourne|reviens|va) (?:sur|dans|au)|ouvre) (?:the |my |le |mon )?(?:web |internet )?(?:browser|navigateur|internet)$", _I)
_SAID = re.compile(r"^(?:what did you (?:just )?(?:say|tell me)|(?:say|repeat) (?:that|it|this)(?: (?:again|slower|more slowly|again slower|once more|one more time))?|say again|i (?:didn't|did not) (?:hear|catch|get|read) (?:that|it|you)|come again|qu'est[- ]ce que tu (?:as|viens de) (?:dit|dire)|r[ée]p[èe]te(?: ça)?|redis(?:[- ](?:le|ça))?)$", _I)
_SPELL = re.compile(r"^(?:how (?:do (?:you|i|we)|would you) (?:spell|write)|how is|spell(?: out)?|comment (?:ça |on )?(?:s'[ée]crit|[ée]crit(?:-on)?)|[ée]pelle) (?:the word |le mot )?[\"“']?(?P<w>[^\W\d_]{2,30})[\"”']?(?P<s> spelled| spelt| written)?$", _I)


def _bare(text: str) -> str:
    said = " ".join(text.replace("’", "'").split()).strip(" .!?")
    return _TAIL.sub("", _LEAD.sub("", said))


def known(text: str, front: str = "", field: bool = False) -> str:
    """The same request in words the rest knows, or `text`. `front`: the
    program in front; `field`: the keyboard is in a text field."""
    text = slips.mended(text, front)
    said = _bare(text)
    if not said or len(said) > 220:
        return text
    if _CLOCK.match(said) and not re.match(r"tell me what (?:are |do )?you\b", said, _I):
        return new if (new := _hour(said)) != said else text
    for pattern, means, no in _SAME:
        if (m := pattern.match(said)) and not (no and no.search(front)):
            parts = {k: v or "" for k, v in m.groupdict().items()}
            parts["x"] = parts.get("x") or parts.get("y", "")
            return means.format(**{"y": "", **parts, "all": said})
    for which, pattern, means in _HERE:
        if which.search(front) and (m := pattern.match(said)):
            return means.format(x=(m.groupdict().get("x") or m.groupdict().get("y") or "").strip())
    if m := re.match(r"^write down (?!what|how|why|where|when|who|this|that|the |my |a |an )(?P<x>.{2,200})$", said, _I):
        return f"write {m['x']}" if field else f"take a note: {m['x']}"
    if _BROWSER.search(front) and not field and (m := _BIGGER.match(said)):
        return "zoom out" if (m["how"] or "").casefold() == "smaller" or (m["how2"] or "").casefold() == "big" else "zoom in"
    if _TO_BROWSER.match(said) and (name := default_browser()):
        return f"open {name}"
    if field and re.fullmatch(r"(?:new line|next line|line break|(?:nouvelle|[àa] la) ligne)", said, _I):
        # Enter alone would send a message.
        return "press shift enter" if _CHAT.search(front) else "press enter"
    return text


def read(text: str) -> Intent | None:
    """What needs no more than an answer."""
    said = _bare(text)
    if _SAID.match(said):
        if not told or time.monotonic() - told[-1][0] > 900:
            return None if re.match(r"repeat|r[ée]p[èe]te", said, _I) else Intent("answered", text="I haven't said anything for a while.")
        if re.match(r"repeat|r[ée]p[èe]te", said, _I) and len(told[-1][1]) < 40:
            return None  # "repeat that" after "Opened a new tab": once more, it means
        return Intent("answered", text=told[-1][1])
    if (m := _SPELL.match(said)) and (m["s"] or not said.casefold().startswith("how is")) and m["w"].casefold() not in ("it", "that", "this", "them", "code", "music", "ça"):
        return Intent("answered", text=f"{m['w']}: {'-'.join(m['w'].upper())}.")
    return None
