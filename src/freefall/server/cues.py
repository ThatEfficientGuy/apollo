"""Is this speech an instruction, or someone thinking aloud?

With the microphone always on, most of what is heard is not for Freefall. The
words settle most of it at once, with no model: how a request starts ("I want
you to", "can you", "make me"), what it asks the computer to do, and how
thinking aloud starts ("maybe I should", "I wonder"). Only what the words
leave open goes to the local judge (listening.py).

This reads words, not voices: it cannot tell the user from a video or a guest.
"""

from __future__ import annotations

import difflib
import re
import time

from .. import instant

REQUEST, THINKING, UNSURE = "request", "thinking", "unsure"

_I = re.I
_SENTENCES = re.compile(r"(?<=[.!?…])\s+")
# Its name, as speech recognition writes it: Apollo since 0.3.20, and Freefall,
# as it was called before. "Apollo 13" is somebody else.
NAME = r"(?:app?oll?on?\b(?!\s*(?:\d|eleven|thirteen|onze|treize|creed|program|programme|mission|theat))|free[\s-]?fall?s?|fre?e?fall?|free[\s-]?full?|free[\s-]file|fifall?|fee[\s-]?fall|three[\s-]?fall|fri[\s-]?f[ao]ll?e?s?)"  # the last one in French
_WAKE_INSIDE = re.compile(rf"^(.*?)\b(?:hey[,\s]+|ok(?:ay)?[,\s]+)?{NAME}\b[\s,!.:?-]+(.+)$", _I | re.S)
_WAKE_FIRST = re.compile(rf"^\s*(?:(?:hey|hi|hello|yo|ok|okay|so|well|um+|uh+|please|now|alors|bon)[,\s]+)*{NAME}\b[\s,!.:?-]*", _I)
_WAKE_LAST = re.compile(rf"[\s,]+(?:hey\s+)?{NAME}\s*([.!?]*)\s*$", _I)
# Talking about it is not talking to it: "we talked about Freefall today".
_ABOUT_IT = re.compile(
    rf"\b(?:about|with|like|use[ds]?|using|of|in|on|for|by|watch|google|pour|par|called|named|is|the|my|install(?:ed|ing)?|test(?:ed|ing)?|and|to|from"
    rf"|de|avec|utilise|appelle|close|quit|exit|shut down|open|restart|ferme[rz]?|quitte[rz]?|ouvre[rz]?)\s+{NAME}\b"
    rf"|{NAME}(?:'s)?\s+(?:is|was|has|does|did|will|can|should|would|doesn't|didn't|isn't|est|a|fait)\b(?!\s+you)",
    _I,
)
# A request after some thinking in one breath: "this is slow, can you close it".
_OPENS = (
    r"(?:(?:can|could|would|will) you(?: please)?|please|i(?: want|'d like| would like| need) you to|go ahead and"
    r"|(?:est[- ]ce que )?tu peux|peux[- ]tu|je veux que tu|j'aimerais que tu|s'il te pla[iî]t)"
)
_NEW_CLAUSE = re.compile(rf"[,;]\s+(?=(?:and |so |ok(?:ay)? |then |et |donc )?{_OPENS}\b)", _I)
_FILLER = re.compile(
    r"^(?:(?:hey(?=[\s,]+\w)|u+m+|u+h+|e+r+|h+m+|mm+|euh|hum|ah|oh|well|so|okay|ok|alright|all right|now|then|and|yeah|yes|right|like"
    r"|actually|bon|ben|bah|alors|donc|et|oui|ouais|voilà)\b[\s,.…-]*)+",
    _I,
)
_OPENER = re.compile(rf"^(?:{_OPENS}[\s,]+|(?:do|just|fais)\s+)", _I)
_THINKING = re.compile(
    r"^(?:(?:next|now|then|today|tomorrow|later|first)?,? ?(?:we|they|he|she)(?:'re| are|'s| is) (?:going to|gonna|about to)"
    # The house, not the computer.
    r"|(?:turn|switch|put) (?:on |off )?the (?:lights?|lamps?|heat(?:ing|er)?|oven|stove|tv|telly|fan|tap|water|kettle)\b|(?:[ée]teins|allume) (?:la lumi[èe]re|les lumi[èe]res|le four|la t[ée]l[ée])"
    r"|maybe|perhaps|i wonder|i'm wondering|i (?:think|guess|suppose|bet|believe|feel|hope|wish|remember|forgot|mean)"
    r"|i (?:should|could|might|may|must|can|can't|cannot|will|would|have to|need to|want to|gotta|got to)\b(?! you)"
    r"|i(?:'ll|'d| am going to|'m going to|'m gonna|'m not sure|'m trying| don't know| do not know| was| did| had| just)"
    r"|let me|let's see|let us see|what if|if i|if we|we (?:should|could|might|need|have|will|can)|should i|do i|do we|can i|could i"
    r"|how (?:do|can|should) i|where (?:is|did|was|are)|why (?:is|did|does|do|was)|what (?:was|did|should|do) i"
    r"|it (?:would|could|might|should)|that (?:would|could|might)|this (?:is|was|looks|seems)|that's|it's"
    r"|peut[- ]être|je me demande|je (?:pense|crois|devrais|dois|vais|peux|voudrais|sais pas|ne sais pas)"
    r"|il faut que je|faut que je|voyons|et si|si je|attends|est[- ]ce que je|qu'est[- ]ce que je|on devrait|on pourrait)\b",
    _I,
)
_CANCEL = re.compile(
    r"^(?:no|nope|wait|never ?mind|forget (?:it|that|about it)|don't|do not|actually no|scratch that|non|laisse(?: tomber)?|oublie)\b"
    r"(?:[\s,.!]*(?:no|wait|don't|do that|do it|it|that|never ?mind|actually|stop|non|ça|tomber))*[\s.!]*$",
    _I,
)
# What only a computer is asked to do.
_STRONG = re.compile(
    r"^(?:open|re-?open|close|quit|exit|launch|click|double[- ]click|right[- ]click|press|type|scroll|search|google|look up"
    r"|switch|minimi[sz]e|maximi[sz]e|zoom|copy|paste|undo|redo|rename|download|mute|unmute"
    r"|ouvre[sz]?|ferme[sz]?|lance[sz]?|clique[sz]?|appuie[sz]?|tape[sz]?|cherche[sz]?|défile[sz]?|copie[sz]?|colle[sz]?)\b",
    _I,
)
# What a person may be asked too: only with something on the computer.
# Whole orders that name their thing, which the model took for talk (judge
# test, 2026-12-22).
_PLAIN = re.compile(
    r"^(?:can you |could you |please )?(?:"
    r"play (?:something|some music|a song|a video|music|songs) (?:by|from) .+"
    r"|(?:reply|answer|respond) to (?:the |that |this |my |his |her |their )?(?:last |latest |newest )?(?:message|email|mail|comment|chat|dm)\b.*"
    r"|(?:put|place|add|move) (?:the|a|this|that) (?:cube|sphere|cone|cylinder|torus|text box|tab|icon|file|folder|layer)s? (?:on|in|to|under|above|below|next|behind|over|into)\b.*"
    r")$",
    _I,
)
_WEAK = re.compile(
    r"^(?:go|move|put|take|make|create|add|show|play|pause|resume|find|write|draw|send|reply|save|delete|remove|erase|change|replace"
    r"|select|drag|turn|set|start|stop|bring|insert|edit|use|give|read|check|do|a|an"
    r"|translate|choose|pick|enter|join|rewrite|rephrase|fix|correct|compose|draft|keep|traduis|corrige|choisis|r[ée]dige|entre|rentre"
    r"|va|vas|mets|met|fais|crée|ajoute|montre|joue|trouve|écris|envoie|supprime|change|remplace|sélectionne|enlève|bouge|déplace)\b",
    _I,
)
_ON_COMPUTER = re.compile(
    r"\b(?:work ?spaces?|work ?stations?|desktop|screen|windows?|tabs?|apps?|application|browser|brave|chrome|firefox|edge|blender"
    r"|you ?tube|google|chat ?gpt|steam|discord|spotify|notepad|explorer|files?|folders?|pages?|website|site|link|button|menu|mouse|cursor"
    r"|volume|video|song|music|playlist|cube|sphere|mesh|email|mail|text|document|settings|alt|control|enter|search"
    r"|(?:this|the|that|my) (?:conversation|convo|chat|channel|server|message|field|box|draft|cell|row)|text ?box|message box|(?:cette|la|ma) conversation|ce (?:salon|message|champ)"
    r"|fenêtres?|onglets?|bureau|espace|écran|dossiers?|fichiers?|vidéo|musique|navigateur|souris|bouton|lien|réglages)\b",
    _I,
)
# "Open the window" is asked of people too.
_AROUND_THE_ROOM = re.compile(
    r"^(?:open|close|press|ouvre|ferme)\s+(?:the|that|this|your|my|la|le|les|ta|tes)\s*"
    r"(?:window|windows|door|doors|curtains?|blinds?|fridge|lights?|box|bottle|car|eyes|mouth|book|oven"
    r"|fenêtre|porte|rideaux?|frigo|lumière|yeux|bouche|livre)\b",
    _I,
)
# Nothing on a screen is called these.
_ONLY_IN_THE_ROOM = re.compile(
    r"\b(?:the|that|this|your|my|la|le|les|ta|tes)\s+(?:front |back |car |bedroom |kitchen )?(?:doors?|curtains?|blinds?|fridge|oven|bottle|mouth|eyes|portes?|rideaux?|frigo|four|yeux|bouche)\b",
    _I,
)
# What people in videos tell their viewers.
_TO_VIEWERS = re.compile(
    r"\b(?:in the description|(?:link|comments?) (?:down )?below|subscribe|smash (?:that|the)|hit (?:that|the) (?:like|bell)|like and (?:share|follow)|dans la description|abonne[zr][- ]?vous|mets? un (?:like|pouce)"
    r"|(?:today|in this video|in the next video),? (?:we|i)(?:'re|'ll|'m| are| will| am)?)\b",
    _I,
)
# Programs and sites by name: "write a story in Notepad" is for the computer.
_PROGRAM = re.compile(
    r"\b(?:notepad|blender|brave|chrome|firefox|edge|you ?tube|google|chat ?gpt|steam|discord|spotify|explorer|gmail|github"
    r"|excel|photoshop|vs ?code|wikipedia|reddit|twitch|netflix|amazon|work ?spaces?|work ?stations?|bloc[- ]notes)\b",
    _I,
)
# Only an assistant is asked these. The answer is words on the screen: it
# cannot act, so a mistake costs little.
_TO_AN_ASSISTANT = re.compile(
    r"^(?:who are you|what are you|what(?:'s| is) your name|what can you do|how are you(?: (?:today|doing))?"
    r"|(?:can|do) you (?:see|hear|understand|read)(?: me| (?:my|the) screen| what (?:i'm doing|i am doing|is on my screen))(?: now)?"
    r"|are you (?:there|listening|ready|working|awake)|(?:can you )?(?:tell|give) me (?:a|another|one)(?: \w+){0,2} (?:story|joke)"
    r"|qui es[- ]tu|tu m'entends|raconte[- ]moi une (?:histoire|blague))$",
    _I,
)
# Even clearly asked, these are read back first when nobody said its name.
RISKY = re.compile(
    r"\b(?:delete|erase|remove|uninstall|send|submit|post|publish|buy|purchase|order|pay|checkout|transfer|format|shut ?down"
    r"|restart|reboot|log ?out|sign ?out|empty|everything|supprime|efface|envoie|publie|achète|paie|paye|commande|éteins|redémarre|vide|tout)\b",
    _I,
)


def _known(text: str) -> bool:
    """Exactly one of the requests Freefall runs without a model."""
    from . import everyday, extras, windows_tasks

    more = extras.match(text, "Brave")
    if more is not None and more.kind == "pc" and more.keys[0] not in {"greet", "choose", "before", "tool"}:
        return True
    found = windows_tasks.match(text)
    # "Stop the music", "next tab": one word or "copy that" may be said to
    # anybody, and typing what the room says is never settled by words alone.
    now = everyday.match(text, "Brave")
    if now is not None and now.kind in {"control", "button", "search", "open_all", "find_on_page"} and len(text.split()) > 1:
        return True
    if re.match(r"(?:search|look|cherche|recherche)\b.+ (?:on|sur) you ?tube[\s.!?]*$", _FILLER.sub("", text.strip()), _I):
        return True
    if now is not None and now.kind == "press" and re.search(r"\b(?:tabs?|pages?|press|onglets?)\b", text, _I):
        return True
    # "Wake up" to an awake Freefall is said to someone else.
    if found is not None and found.kind in windows_tasks.ABOUT_FREEFALL - {"wake"}:
        return True
    if re.search(r"\b(?:your|yourself|ton|ta|tes)\b", text, _I):
        return False
    if found is not None:
        if found.kind == "pc":
            # "What song is this?" and "turn off the computer" are said to people too.
            return found.text not in {"playing", "off", "restart", "timers", "games", "fact"}
        if found.kind == "steam_page":
            return not found.keys  # "go to the library" is said to people too
        return found.kind in {"open", "workspace", "move_blender", "open_blender", "close_app", "arrange", "game", "new_tab"} and (found.text != "" or found.kind == "new_tab")
    found = instant.match(text, platform="windows") or instant.match(everyday.plain(text), platform="windows")
    return found is not None and found.kind in {"open", "scroll", "press"}


# "Can you tell me what's the capital of Japan?", with nobody in it.
_TELL_ME = re.compile(r"^(?:tell me|explain|give me|dis[- ]moi|explique(?:[- ]moi)?)\b", _I)
_PEOPLE = re.compile(
    r"\b(?:you|your|yours|you're|we|us|our|he|him|his|she|her|they|them|their|mom|mum|dad|tu|toi|ton|ta|tes|vous|votre|nous|notre|il|elle|ils|elles|maman|papa|happened|going on)\b", _I
)


def asks_a_fact(asked: str) -> bool:
    from . import answers

    if not _TELL_ME.match(asked) or _PEOPLE.search(asked):
        return False
    found = answers.match(" ".join(asked.lower().replace("’", "'").replace(",", " ").rstrip(" .!?").split()))
    return found is not None and found.kind in {"chat", "clock", "sum"}


# Said to a Freefall that is doing the wrong thing. "No, the other one" is a
# correction, which the running task takes.
_COMPLAINS = re.compile(
    r"\b(?:too many|too much|that's not (?:what|it)|not what i (?:asked|said|want(?:ed)?)|what are you doing|you're (?:doing|opening|clicking|typing|going)\b.*\b(?:wrong|too|again|crazy)"
    r"|stop (?:doing|opening|clicking|typing|that|it)|trop d|c'est pas (?:ça|ce que)|qu'est[- ]ce que tu fais|tu fais n'importe quoi|arr[êe]te (?:de|ça))\b",
    _I,
)


def complains(text: str) -> bool:
    return len(text.split()) <= 14 and bool(_COMPLAINS.search(text.replace("’", "'")))


def to_an_assistant(text: str) -> bool:
    return bool(_TO_AN_ASSISTANT.match(_FILLER.sub("", " ".join(text.replace("’", "'").replace(",", " ").split())).strip(" .!?")))


# "I'm talking to you", after it took no notice of three requests (user
# report). It counts as its name.
_TO_YOU = re.compile(
    r"^\W*(?:(?:hey|no|yes|yeah|okay|ok|oui|non|well|but|mais|so|and|basically|actually|look|listen)[\s,]+)*"
    r"(?:i(?:'m| am| was) (?:talking|speaking) to you|(?:that|this|it) (?:was|is) for you|that's for you|yes,? you|c'est [àa] toi que je parle|je te parle(?: [àa] toi)?|c'(?:est|[ée]tait) pour toi)\b"
    r"(?:[\s,]+(?:freefall|apollo|now|please|computer|by the way))*(?:\s*[.!?,:;]+\s*|\s*$|\s+(?=(?:can|could|will|would) you\b|i (?:want|need) you\b|(?:please |now )?(?:re-?open|open|close|launch|minimi[sz]e|maximi[sz]e|go (?:to|on|in|back)|click|press|type|write|scroll|search|play|pause|stop|skip|put|show|turn|remove|delete|add|make|switch|ouvre|ferme|mets|tu peux)\b))",
    _I,
)


# ------------------------------------------------------- a conversation with it

# Said of what an assistant on a computer does or sees: nobody else presses
# buttons and maximizes windows for the user.
_WHAT_IT_DOES = re.compile(
    r"\byou(?:'re| are| were|'ve| have| did| just| should| need to| have to| can| can't| cannot| can not| didn't| did not| don't| do not| aren't| keep| never| always)*(?: not| also| just| only| still| again| even)*"
    r" (?:press|click|maximi[sz]|minimi[sz]|scroll|typ(?:e|ing)|re-?open|select(?:ed|ing)?|double)\w*\b"
    r"|\byou(?:'re| are)? (?:can't|cannot|can not|don't|do not|not able to|not) (?:see|seeing|look at|read) (?:my|the|this|what)\b|\b(?:see|look at|looking at|watch) (?:my|the) screen\b"
    r"|\b(?:do|can|did|don't|can't) you (?:not )?see (?:this|the|that|my|what)\b.*\b(?:right now|now|here|screen|window|app|page|button|conversation|tab|discord|brave)\b|\btu (?:vois|as (?:cliqu|ferm|ouver|appuy))\w*\b.*",
    _I,
)
# "Remember that...", "I prefer...": told to somebody who keeps notes.
_KEEP_IN_MIND = re.compile(
    r"^(?:for (?:the )?next time,? )?(?:(?:please|you (?:should|have to|need to|must)|i want you to|can you|could you) )*(?:remember (?:that|this|what|to|:|my|i|when i say|for)|keep in mind|don't forget (?:that|what)|souviens[- ]toi|rappelle[- ]toi|retiens)\b(?! when we| the time| that time)",
    _I,
)
# Still thinking aloud, however lately it was spoken to.
_MUSING = re.compile(
    r"^(?:maybe|perhaps|i wonder|i'm wondering|i (?:think|guess|suppose|bet|feel|hope|wish|forgot)|let me|let's see|let us see|what if|should i|i (?:should|could|might|may|must|gotta|got to|have to)\b"
    r"|i(?:'ll| will| am going to|'m going to|'m gonna| was| had| just)|(?:next|now|then|today|tomorrow|later)?,? ?(?:we|they|he|she)\b|peut[- ]être|je me demande|je (?:pense|crois|devrais|dois|vais)|voyons|on (?:devrait|pourrait|va))\b",
    _I,
)
_SOMEBODY = re.compile(
    r"\b(?:he|him|his|she|her|they|them|their|we|us|our|mom|mum|mommy|dad|daddy|bro|bruh|dude|guys|man|babe|baby|honey|sweetie|sir|madam|elle|ils|elles|lui|leur|nous|maman|papa|mec|ch[ée]ri[e]?|mon (?:amour|c[œo]eur))\b"
    r"|\b(?:call|see|love|miss|meet|text|marry|kiss|hug|thank) you\b|\b(?:dinner|lunch|breakfast|groceries|tonight|homework|bedtime|je t'aime|ce soir|on mange|[àa] table)\b|\bhow (?:are|have) you (?:been|doing)|\bare you (?:coming|hungry|tired|home|okay|ok)\b",
    _I,
)
_ANSWERS_IT = re.compile(
    r"^(?:no|nope|not|wrong|wait|actually|instead|the other|the one|another|again|yes|yeah|i (?:said|meant|mean|want|need|told|asked|don't want|didn't)|it(?:'s| is| was| did| didn't| does| doesn't| still)|that(?:'s| is| was| one)|this (?:is|one)|there(?:'s| is)"
    r"|what|why|how|where|which|who|when|is|are|do|does|did|can|could|have|has|nothing|try|look|listen|perfect|good|great|nice|thanks|thank you|sorry|on the|in the|in this|to the|non|pas|c'est|pourquoi|comment|o[ùu]|qu(?:i|and|oi|el|elle)|est[- ]ce|parfait|merci|l'autre|celui|celle)\b"
    r"|\b(?:you|your|you're|tu|toi|ton|ta|tes|t'as|t'es)\b|\bwhat(?:'s| is) (?:happening|going on|wrong|that|this)\b|\bqu'est[- ]ce qui se passe\b",
    _I,
)
_I_SAID = re.compile(
    r"^(?:(?:no|non|hey|but|yes|wrong)[\s,.!]+)*(?:what )?(?:i (?:just )?(?:said|meant|mean|told you|asked you|was saying|wanted you)(?: is| was)?(?: to| that you| for you to)?|j'ai dit(?: de)?|je t'ai (?:dit|demand[ée])(?: de)?|je voulais dire)[\s,:]+(?=\S)", _I
)
# "No, the other one", "the one on the left", "instead": about what was just done.
_CORRECTS = re.compile(
    r"^(?:(?:no|nope|non|wait|actually|not (?:this|that)(?: one)?|wrong(?: one)?|pas (?:[çc]a|celui[- ]l[àa]|celle[- ]l[àa]))[\s,.!]+)*(?:the (?:other|one|first|second|third|last|next|previous|top|bottom|left|right|big|small|blue|red|green)\b.*(?:one|on|in|at|called|with|above|below|under|next to|left|right|that)?"
    r"|(?:it's|it is|i mean|i meant) (?:the|on|in|at|under|above|below)\b.*|on the (?:left|right|top|bottom)\b.*|l'autre\b.*|cel(?:ui|le)\b.*|.{1,60} instead)[\s.!]*$",
    _I,
)


# "Did you see the game last night", "where did you put my keys".
_SMALL_TALK = re.compile(
    r"\b(?:did|have) you (?:ever )?(?:see|seen|hear|heard|watch|watched|eat|eaten|sleep|slept)\b|\bt'as (?:vu|entendu|mang[ée]|dormi)\b|\byou go first\b|\bmy (?:keys|wallet|shoes|jacket|glasses|coat|bag|dog|cat|phone|car)\b"
    r"|\b(?:last night|this morning|yesterday|this weekend|hier|ce matin)\b|^(?:wait|what|wait,? what|attends|hein|quoi)[\s.!?]*$",
    _I,
)


def _said(text: str) -> str:
    return _FILLER.sub("", " ".join(text.replace("’", "'").split())).strip()


def about_it(text: str) -> bool:
    """Said to Freefall whoever is in the room: about its clicks, or something
    to keep in mind for the computer."""
    said = _said(text)
    if _SOMEBODY.search(said) or _TO_VIEWERS.search(said):
        return False
    if _WHAT_IT_DOES.search(said):
        return True
    return bool(_KEEP_IN_MIND.match(said) and (_ON_COMPUTER.search(said) or _PROGRAM.search(said) or re.search(r"\bwhat i (?:just )?(?:said|told|asked)|when i say\b", said, _I)))


def goes_on(text: str) -> bool:
    """Right after it was spoken to, this goes on with the conversation:
    feedback, a correction, a question, what it did wrong. Sentences like
    these were taken for talking to somebody else (user report)."""
    said = _said(text)
    if not said or _MUSING.match(said) or _SOMEBODY.search(said) or room(said) or _TO_VIEWERS.search(said):
        return False
    if opener := re.match(rf"(?:{_OPENS}|i (?:want|need|have) to|j'ai besoin de)[\s,]+", said, _I):
        # "Can you pass me the salt", "I need to go to the store".
        asked = said[opener.end() :]
        return bool(_STRONG.match(asked) or _ON_COMPUTER.search(asked) or (_WEAK.match(asked) and re.search(r"\b(?:it|this|that|one|here|back|again)\b", asked, _I)))
    if _SMALL_TALK.search(said):
        return False  # the judge decides
    if _WEAK.match(said):
        return bool(_ON_COMPUTER.search(said) or re.search(r"\b(?:it|this|that|these|those|one|here|back|again)\b", said, _I))
    return bool(_KEEP_IN_MIND.match(said) or _ANSWERS_IT.search(said) or _STRONG.match(said))


_PERSON = r"(?:mom|mum|mommy|dad|daddy|babe|baby|honey|sweetie|darling|guys|maman|papa|ch[ée]ri[e]?|mon (?:amour|c[œo]eur))"
_ELSEWHERE = re.compile(
    rf"^(?:(?:hey|hi|ok|okay|no|yes|yeah|oh|look|non|oui)[\s,]+)*{_PERSON}\b[\s,!?.]|[\s,]{_PERSON}[\s.!?]*$"
    r"|\b(?:i love you|love you|miss you|je t'aime|marry me|are you (?:coming|hungry|home)|(?:i'll )?call you (?:back|later|tomorrow|tonight)|see you (?:later|soon|tomorrow|tonight|there)|dinner(?:'s| is) ready|on mange|[àa] table|did you (?:eat|sleep))\b",
    _I,
)
_HOUSE = re.compile(
    r"\b(?:turn|switch|put) (?:on |off )?the (?:lights?|lamps?|heat(?:ing|er)?|oven|stove|tv|telly|fan|tap|water|kettle)\b|\bpass (?:me )?the (?:salt|pepper|water|plate|remote|bread)\b"
    r"|(?:[ée]teins|allume) (?:la lumi[èe]re|les lumi[èe]res|le four|la t[ée]l[ée])|\b(?:passe|donne)[- ]moi (?:le|la) (?:sel|poivre|t[ée]l[ée]commande|pain)\b",
    _I,
)


def elsewhere(text: str) -> bool:
    """The few things that are not for Apollo, though nearly all it hears is
    ("a lot of times, he thinks that I'm not talking to him", user report): a
    person called or spoken to, the house, a video talking to its viewers."""
    said = " ".join(text.replace("’", "'").split())
    return bool(_ELSEWHERE.search(said) or _HOUSE.search(said) or _TO_VIEWERS.search(said) or (room(said) and not _PROGRAM.search(said)))


# Nothing to act on without what was said before it.
_LEANS = re.compile(
    r"^(?:(?:do|finish|continue|complete|redo|retry|try|handle|fix) (?:it|that|this|so|them|both)|go ahead|go on|continue|try again|keep going|do what i (?:said|asked|told you)|(?:and )?(?:the )?(?:other|second|rest)(?: one| ones)?(?: too| as well)?"
    r"|(?:do|finish) the (?:rest|other(?: one)?)|(?:fais|finis|continue)[- ](?:le|[çc]a)|vas[- ]y|(?:et )?l'autre)(?: (?:now|then|please|for me|again|too|as well))*$",
    _I,
)


def same_again(text: str, before: str, at: float, within: float = 90.0) -> bool:
    """The sentence that was just asked about, said once more, is a yes: it
    was asked about a second time (user's log, 2026-12-23)."""
    if not before or time.monotonic() - at > within:
        return False
    a, b = (re.findall(r"[^\W_]+", _said(t).casefold()) for t in (text, before))
    return bool(a) and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.7


def leans_back(text: str) -> bool:
    return bool(_LEANS.match(_said(text).strip(" .!?,")))


_DOES = re.compile(r"(?:open|close|click|press|move|play|pause|stop|start|run|draw|paint|make|add|put|delete|remove|erase|undo|redo|save|scroll|show|hide|select|zoom|write|type|change|turn|rotate|copy|paste|search|jump|use|minimi[sz]e|maximi[sz]e|ouvre|ferme|clique|appuie|bouge|d[ée]place|joue|arr[êe]te|lance|dessine|peins|fais|ajoute|mets|supprime|efface|annule|enregistre|montre|cache|s[ée]lectionne|[ée]cris|change|tourne|copie|colle|cherche|saute|utilise)\b(?=.*\w)", _I)


def orders(text: str) -> bool:
    """An order by its verb, to nobody by name: right after another request
    it is for Apollo as well."""
    said = re.sub(r"^(?:(?:okay|ok|alright|all right|now|then|so|and|please|alors|bon|maintenant|et|puis)[\s,.]+)+", "", _said(text), flags=_I)
    return bool(_DOES.match(said)) and len(said.split()) > 1 and not (elsewhere(text) or with_somebody(text) or room(text) or RISKY.search(text))


# A verb that says nothing without what comes after it: "Put," ... "this
# triangle in red" was done as two requests (the user's test, 2026-12-23).
_ONLY_A_VERB = re.compile(r"^(?:research|recherche|drop|put|set|move|drag|draw|make|write|type|paint|place|add|create|select|choose|find|turn|change|rename|colou?r|build|search(?: for)?|look for|mets|mettre|dessine|[ée]cris|place|ajoute|cr[ée]e|change|cherche|trouve|d[ée]place|choisis)[\s.,…!-]*$", _I)

_NOS = re.compile(r"^(?:(?:no+|nope|nah|non|wait|actually|hold on|okay|ok|oh|hey|please|well|sorry|instead|anyways?|for now|(?:forget|drop|leave|cancel) (?:that|it)|never ?mind|laisse tomber|attends|en fait|plut[ôo]t|bref|apollo|now|so|just|maintenant|alors|bon)\b[\s,.!]*)+", _I)
_AFTER_IT = re.compile(r"^(?:and|then|after|afterwards|next|once|when|also|plus|add|include|with|finally|later|before|et|puis|ensuite|apr[èe]s|quand|aussi|ajoute|avec)\b", _I)
_AFTER_AT_THE_END = re.compile(r"\b(?:after(?:wards| that| this)?|then|when (?:you're|you are|it's|that's) (?:done|finished|ready)|once .{2,30} (?:done|finished|ready)|ensuite|apr[èe]s(?: [çc]a)?|quand (?:tu as fini|c'est fini))[\s.!]*$", _I)
_OF_WHAT_HE_MAKES = re.compile(r"^(?:make|paint|colou?r|turn|move|rotate|put|change|scale|resize|give|shorten|translate|improve|mets|rends?|fais|tourne|d[ée]place|peins|change)\b.*\b(?:it|this|that|them|its|[çc]a|le|la|les|lui)\b", _I)


def takes_over(text: str, not_for_us=None) -> bool:
    """A new order, said while he works on another one: he lets go of that
    and does this. Not what comes after it ("then ..."), and not what is
    about the thing he is making ("make it red")."""
    said = " ".join(text.replace("’", "'").split())
    begun = _NOS.match(said)
    bare = said[begun.end() :] if begun else said
    if not bare or _AFTER_IT.match(bare) or _AFTER_AT_THE_END.search(bare) or elsewhere(said) or with_somebody(said):
        return False
    no = bool(begun and re.search(r"\b(?:no+|nope|nah|non|wait|actually|instead|attends|en fait|plut[ôo]t)\b", begun[0], _I))
    if _OF_WHAT_HE_MAKES.match(bare) and not no:
        return False
    if bare.endswith("?") and not re.match(r"(?:can|could|will|would) you\b|(?:peux|pourrais)[- ]tu\b|tu (?:peux|pourrais)\b", bare, _I):
        return False
    return len(bare.split()) > 1 and (bool(_DOES.match(bare) or re.match(r"(?:find|look for|trouve|cherche) ", bare, _I)) or classify(bare, not_for_us)[0] == REQUEST)


_MINE = re.compile(
    r"(?:(?:leave|drop|forget) (?:it|that)[\s,.]+(?:i'?ll|i will|i can|let me) (?:do|finish|handle|take care of) (?:it|that|this)|(?:i'?ll|i will|i'm going to|i am going to|i'm gonna|i can|let me) (?:just )?(?:do|finish|handle|take care of) (?:it|that|this|the rest)(?: (?:myself|by myself|by hand|on my own|now|instead))*|let me(?: do it)?|leave it to me|i'?ve got (?:it|this)|(?:never ?mind|forget it)(?:[\s,.]+.{0,25})?"
    r"|(?:laisse[\s,.]+)?je (?:vais le faire|le fais|m'en occupe|m'en charge|vais m'en occuper)(?: (?:moi[- ]m[êe]me|maintenant))?|laisse(?:[- ]moi (?:faire|le faire)| tomber)?)[\s.!]*",
    _I,
)


def lets_go(text: str) -> bool:
    """"I will do it": he stops, and leaves it to them."""
    said = " ".join(text.replace("’", "'").split())
    begun = _NOS.match(said)
    return bool(_MINE.fullmatch(said) or begun and _MINE.fullmatch(said[begun.end() :]))


def says_stop(text: str) -> bool:
    """"I can't stop.", "I said stop": while he works, a few words that end in
    "stop" are heard as it. Not "don't stop"."""
    said = " ".join(text.replace("’", "'").split()).strip(" .!,")
    return len(said.split()) <= 5 and bool(re.search(r"\b(?:stop|arr[êe]te)$", said, _I)) and not re.search(r"\b(?:don't|do not|never|didn't|did not|won't|bus|pit|full|non[- ]?stop|n'arr|pas)\b", said, _I)


def with_somebody(text: str) -> bool:
    """It names or concerns a person: dinner, mom, "I love you"."""
    return bool(_SOMEBODY.search(_said(text)))


def meant_instead(before: str, text: str) -> str:
    """"Go in quiet corner" ... "no, I said quiet corn": the same request
    with the name said now. `text` when it is not that."""
    said = _said(text)
    rest = _I_SAID.sub("", said, count=1).strip(" .!?")
    if rest == said.strip(" .!?") or not 1 <= len(rest.split()) <= 6 or _OPENER.match(rest) or _STRONG.match(rest) or _WEAK.match(rest):
        return text
    first = re.match(r"(?:go (?:in(?:to)?|to|on)|(?:open|close|play|find|show me|click(?: on)?|press|select|join|minimi[sz]e|maximi[sz]e|ouvre|ferme|joue|va (?:sur|dans))|(?:search|look) for)\b", _OPENER.sub("", _said(before)), _I)
    return f"{first[0]} {rest}" if first else text


def starts_a_request(text: str) -> bool:
    """"Open Discord", and not only "Discord"."""
    said = _said(text)
    return bool(_OPENER.match(said) or _STRONG.match(said) or _WEAK.match(said) and not re.match(r"(?:a|an|the)\b", said, _I))


# "Ok, attends, je vais juste demander genre replace the cube with a sphere":
# it opened a menu and gave up after 15.6 s (the user's test of 0.4.4).
_SAYS_THAT_THEY_SAY = re.compile(
    r"^.{0,80}?\b(?:(?:i'm|i am|we're)(?: just| now| simply)? (?:going to|gonna|about to)|i(?:'ll| will| want to| wanted to| would like to| could| can| need to| have to| should)|let me|let's|je vais|je veux|je voulais|j'aimerais|laisse[- ]moi|on va|il faut que je)(?: just| simply| maybe| juste| simplement| peut-[êe]tre)*"
    r" (?:te |lui |vous )?(?:ask|say|tell|try|see if|test|demander?|dire|essayer|tester|voir si)(?: (?:you|him|her|it|apollo|this|that|something|te|lui|[çc]a|un truc|quelque chose|à apollo))*(?: (?:to|like|for|de|genre|comme|du style|by saying|en disant))*[\s,.:;…\"“«-]+(?P<rest>\S.{3,120}?)[\"”»\s]*$",
    _I,
)
_FOR_YOU = re.compile(r"^(?:(?:hey|ok(?:ay)?|so|please|can you|could you|now|alors)[\s,]+)*(?:open|close|click|press|play|pause|stop|start|launch|go|scroll|search|find|look up|show|read|explain|summari[sz]e|write|type|put|move|make|create|add|delete|remove|replace|change|turn|switch|set|mute|unmute|minimi[sz]e|maximi[sz]e|bring|send|save|copy|paste|undo|translate|rotate|scale|select|ouvre|ferme|clique|mets|joue|lance|va|cherche|montre|lis|explique|[ée]cris|d[ée]place|cr[ée]e|ajoute|supprime|remplace|change|coupe|tourne|baisse|monte|traduis|fais)\b", _I)


_TO_DO = {"ouvrir": "ouvre", "mettre": "mets", "aller": "va", "lire": "lis", "écrire": "écris", "faire": "fais", "traduire": "traduis"}


def inside(text: str) -> str:
    """The request in a sentence that announces it; the sentence itself when
    there is none in it."""
    said = " ".join(text.replace("’", "'").split())
    m = None if _FOR_YOU.match(said) else _SAYS_THAT_THEY_SAY.match(said)
    if m and (to := re.match(r"(?:d'|de )?([a-zà-ÿ]+(?:er|ir|re))\b", m["rest"], _I)) and (does := _TO_DO.get(to[1].casefold()) or (to[1][:-1] if to[1].casefold().endswith("er") else "")) and _FOR_YOU.match(does):
        return f"{does}{m['rest'][to.end() :]}"  # "lui dire de fermer Discord"
    return m["rest"] if m and _FOR_YOU.match(m["rest"]) and not re.search(r"\b(?:don't|not|never|ne|pas)\b", said[: m.start("rest")], _I) else text


def said_before(text: str) -> str:
    """"I said open Discord" -> "open Discord"."""
    said = _said(text)
    rest = _I_SAID.sub("", said, count=1)
    return rest if rest != said and (_OPENER.match(rest) or _STRONG.match(rest) or _WEAK.match(rest)) else text


def corrects(text: str) -> bool:
    return bool(_CORRECTS.match(_said(text)))


def keeps_in_mind(text: str) -> bool:
    return bool(_KEEP_IN_MIND.match(_said(text)))


# ------------------------------------------------------- a pause is not the end

_ENDS_IN = re.compile(
    r"(?:\b(?:and|or|but|because|then|the|a|an|my|your|its|of|into|onto|called|named|titled|if|when|where|which|who|whose|than|as|can|could|would|should|want|need|want you|need you|(?:can|could|would|will|do|did|if|want|when) (?:you|i)"
    # "For next time, remember that when I say" / "translate this, this means you
    # delete" / "the old text": three pieces of one sentence (user report).
    r"|(?:when(?:ever)?|if|each time|every time) (?:i|you) (?:say|ask|tell you|do)|(?:quand|si|[àa] chaque fois que) je (?:dis|demande)"
    r"|(?:you|to|and|then|please|i want you to|you (?:should|must|can|need to|have to)) (?:delete|remove|erase|open|close|replace|put|click|select|translate|explain|rename|minimi[sz]e|maximi[sz]e)"
    # "There is a problem with GlazeWM because I cannot see" ... "Brave, for
    # now." was cut in two, and the first half searched on the web.
    r"|(?:because|since|cause|so|but|and) (?:i|we|you) (?:still )?(?:can't|cannot|can not|don't|do not|couldn't) (?:see|find|open|hear|click|use|get|reach|access)|(?:parce que|car|mais|et) (?:je|on) (?:ne |n')?(?:(?:vois|trouve|peux|entends) (?:pas|plus)|arrive pas [àa] \w+)"
    r"|(?:i|we) (?:can't|cannot|can not) (?:find|open|see|click)|(?:trying|try|tried) to (?:find|open|make|get|see|do|use)|(?:can|could|would) you (?:make|put|find|show|set|add|write|give me)|i would like|i'd like|what i (?:need|want|mean) is|(?:i think|i was thinking|i guess|it seems) that(?: maybe)?|maybe"
    r"|(?:it|this|that) means(?: that)?|instead of|(?:[çc]a|cela) veut dire(?: que)?"
    r"|want(?:ed)? to|need to|have to|going to|you to|like to|remember that|(?:one|button|chat|conversation|video|thing|app|page) (?:that|which|is)|et|ou|mais|le|les|un|une|des|du|de|mon|ma|mes|que|qui|parce que|appel[ée]e?|je veux que tu|est[- ]ce que(?: tu)?))[\s.,…!-]*$",
    _I,
)
_ENDS_WITH_A_PLACE = re.compile(r"\b(?:to|for|with|from|at|about|in|on|inside|dans|sur|avec|pour)[\s.,…!-]*$", _I)
# "Turn it on", "zoom in", "what is this for?": complete all the same.
_WHOLE = re.compile(
    r"^(?:what|who|where|which|how|is|are|do|does|qui|quoi)\b|\b(?:turn|switch|zoom|log|sign|plug|put|come|move|keep|go|scroll|fill|type|bring|hold|lock)\b(?: \w+){0,3} (?:on|in)[\s.,…!-]*$|\b(?:talking|speaking|listening|listen|talk|speak) to[\s.!]*$",
    _I,
)
_ONLY_OPENS = re.compile(rf"^(?:{_OPENS}|(?:the|a|in|on|and|to|open the|go to the)|(?:okay|ok|so|now|well|alors|bon|donc)(?:[\s,]+(?:okay|ok|so|now|well|alors|bon|donc))+)[\s.,…-]*$", _I)


# "So tell Claude" ... "that he cannot see it".
_TELLS = re.compile(rf"^(?:{_OPENS}[\s,]+)?(?:tell|ask|explain to|write to|dis [àa]|demande [àa]) [^\W\d_]+[\s.,…!-]*$", _I)


# "Okay, so on Discord" ... "delete the English part": where, and not yet what.
_ONLY_WHERE = re.compile(r"^(?:in|on|inside|dans|sur) (?:the |my |this |that |le |la |mon |ma |ce |cette )?[\w'’-]+(?: [\w'’-]+){0,2}[\s.,…-]*$", _I)


# "On my screen you can see the word Magasin." ... "Click on it.": where to
# look, and then what to do.
_SETS_THE_SCENE = re.compile(
    r"^(?:(?:on|in|at) (?:my|the|this) [\w ]{2,24}?,? )?(?:you(?:'ll| can| should| will)? (?:can )?see|there(?:'s| is| should be)|(?:sur|dans) (?:mon|l'|la|le) ?[\w ]{2,20}?,? (?:tu (?:vois|peux voir)|il y a)|il y a|tu vois) "
    r"(?:that )?(?:an?|the|this|some|one|une?|le|la|les|l')\b.{2,60}$",
    _I,
)
_THEN_DOES = re.compile(r"\b(?:can you|could you|click|open|press|close|play|pause|select|clique|ouvre|ferme|appuie)\b", _I)


# "Go on workstation" ... "3.": which one is still to come. Heard as "Goal and
# Workstation" as well, and the 3 was then clicked in another window.
_NO_NUMBER = re.compile(rf"^(?:{_OPENS}[\s,]+)?(?:go(?:al)?|switch|take me|bring me|move (?:it|this)|va|passe|aller?)(?: (?:back|on|to|in|into|an|and|un|the|my|sur|dans|[àa]|au|le|la|l'))* ?(?:work ?(?:space|station|shop)|espace(?: de travail)?)(?: (?:number|num[ée]ro))?[\s.,…!-]*$", _I)


def unfinished(text: str) -> bool:
    """The speaker only took a breath: "open the conversation called..."."""
    said = " ".join(text.replace("’", "'").split())
    if not said or said.endswith("?"):
        return False
    if _SETS_THE_SCENE.match(_FILLER.sub("", said)) and not _THEN_DOES.search(re.sub(r"\b(?:called|named|words?|says?|appel[ée]e?|mot) \S+", "", said, flags=_I)):
        return True
    if (begun := _FILLER.match(said)) and re.search(r"\bso\b|\bnow\b|\balors\b|\bdonc\b", begun[0], _I) and _ONLY_WHERE.match(said[begun.end() :]):
        return True
    if _ONLY_OPENS.match(said) or _ONLY_A_VERB.match(_FILLER.sub("", said)):
        return True
    if re.search(r"(?:,|…|\.\.\.|[-–—])$", said) and len(said.split()) > 1:
        return True
    if _ENDS_IN.search(said) or _TELLS.match(_FILLER.sub("", said)) or _NO_NUMBER.match(_FILLER.sub("", said)):
        return True
    return bool(_ENDS_WITH_A_PLACE.search(said)) and not _WHOLE.search(_FILLER.sub("", said))


_GOES_AFTER = re.compile(r"^(?:in|on|from|inside|into|called|named|titled|with|of|at|under|near|next to|by|dans|sur|avec|appel[ée]e?|nomm[ée]e?)\b(?! (?:my|your) (?:way|opinion|own))", _I)
_MAY_BE_REDONE = re.compile(r"^(?:open|go|show|find|search|look|play|put|maximi[sz]e|minimi[sz]e|switch|bring|move|read|click|press|select|focus|ouvre|va|cherche|montre|joue|mets)\b", _I)


def completes(before: str, text: str) -> bool:
    """"Open the settings", a pause, "in Discord": the rest of the request."""
    said, first = _said(text), _said(before)
    if not said or len(said.split()) > 8 or not _GOES_AFTER.match(said):
        return False
    first = _OPENER.sub("", first)
    return bool(_MAY_BE_REDONE.match(first)) and len(first.split()) <= 14


_NOTES = re.compile(r"\b(?:remember|keep in mind|don't forget|souviens[- ]toi|retiens)\b|\b(?:when(?:ever)?|each time|every time|quand) (?:i|je) (?:say|ask|tell you|dis|demande)\b", _I)


def dictates(text: str) -> bool:
    """Half of something to keep in mind: a rule takes longer to say than a
    request, with a pause at each part of it."""
    return bool(_NOTES.search(text.replace("’", "'")))


def joined(first: str, rest: str) -> str:
    """The two halves of a sentence. Begun again after the pause ("Open the...
    Open Discord"), only the second try counts."""
    a, b = first.rstrip(" .,…!-–—"), rest.strip()
    if not a or not b:
        return a or b
    start, again = _said(a).split(), _said(b).split()
    if len(start) <= 5 and again and len(again) > len(start) and [w.strip(",.").casefold() for w in again[: max(1, len(start) - 1)]] == [w.casefold() for w in start[: max(1, len(start) - 1)]]:
        return b
    if not re.match(r"I\b|I'", b) and not (b.split()[0][1:].lower() != b.split()[0][1:]):
        b = b[0].lower() + b[1:]
    return f"{a} {b}"


def trimmed(text: str) -> str:
    """Nothing came after "open Notepad and": that is the request."""
    return re.sub(r"[\s,;.…–—-]+(?:and|or|but|then|so|also|and then|et|ou|puis|alors)?[\s,.…–—-]*$", "", text) or text


def only_filler(text: str) -> bool:
    return not _FILLER.sub("", text.strip() + " ").strip(" .,!?…")


def for_you(text: str) -> str | None:
    """The words after "I'm talking to you"; "" when there are none, None when it was not said."""
    text = text.replace("’", "'")
    m = _TO_YOU.match(text)
    return text[m.end() :].strip() if m else None


# Its name in other words: "free for I am talking to you", "FIFA, do you see
# this?" (user report). Only first, and with something said to it after.
_NAME_HEARD = re.compile(
    r"^(\s*(?:(?:hey|hi|ok|okay|so|well|no|yo|and|but|please|now)[,\s]+)*)(?:free ?fore?|fifa|free ?(?:fold|fault|phone|ball|four|foot|form|flow|falling|fill|foil|food)|re?e?f ?all|pre ?fall|free of all)\b(?=[\s,.!?]+"
    r"(?:i|you|can|could|would|will|do|did|are|what|why|how|where|who|please|stop|wait|no|not|now|look|listen|remember|tell|give|help|come|wake|sleep|say|let|if|when|that|this"
    r"|re-?open|open|close|go|put|click|type|write|play|pause|search|scroll|show|switch|minimi[sz]e|maximi[sz]e|make|move|press|select|turn|undo|ouvre|ferme|mets|va|cherche|joue|[ée]cris|tu|est)\b)",
    _I,
)


def called(text: str) -> tuple[bool, str]:
    """(whether it is spoken to by name, the words without the name)."""
    text = _NAME_HEARD.sub(r"\1Apollo,", text, count=1)
    if (rest := for_you(text)) is not None:
        return True, rest
    first = _WAKE_FIRST.sub("", text, count=1).strip()
    if first != text.strip() and not _ABOUT_IT.search(text):
        return True, first
    last = _WAKE_LAST.sub(r"\1", text, count=1).strip()
    if last != text.strip() and last.strip(" .!?") and not _ABOUT_IT.search(text):
        return True, last
    inside = _WAKE_INSIDE.match(text)
    return bool(inside and not _ABOUT_IT.search(text) and re.search(r"[,.!?]\s*$", inside[1])), text.strip()


def could_be_for_us(text: str) -> bool:
    """Worth a question when the judge cannot say: it starts like a request
    or asks something of "you"."""
    said = _FILLER.sub("", text.replace("’", "'").strip()).strip()
    return bool(_OPENER.match(said) or _STRONG.match(said) or (_WEAK.match(said) and len(said.split()) > 1))


def room(text: str) -> bool:
    """About a door or a fridge, whatever the screen shows."""
    asked = _OPENER.sub("", _FILLER.sub("", text.replace("’", "'").strip())).strip()
    return bool(_ONLY_IN_THE_ROOM.search(asked) or _AROUND_THE_ROOM.match(asked) or _TO_VIEWERS.search(asked))


def _judge(sentence: str, blocked) -> tuple[str, str]:
    said = _FILLER.sub("", sentence.replace("’", "'").strip()).strip()
    if not said:
        return THINKING, ""
    if blocked(said):
        return THINKING, said
    opener = _OPENER.match(said)
    asked = said[opener.end() :].strip() if opener else said
    if not opener and _THINKING.match(said):
        return THINKING, said
    if _TO_VIEWERS.search(said) or (_ONLY_IN_THE_ROOM.search(asked) and not _ON_COMPUTER.search(asked)):
        return THINKING, said
    if _AROUND_THE_ROOM.match(asked):
        return UNSURE, said
    if opener and asks_a_fact(asked):
        return REQUEST, said
    if opener and (_STRONG.match(asked) or (_WEAK.match(asked) and _ON_COMPUTER.search(asked))):
        return REQUEST, said
    if (_WEAK.match(asked) and _PROGRAM.search(asked)) or to_an_assistant(said) or _PLAIN.match(said):
        return REQUEST, said
    if re.match(r"(?:make|give|show|get|find) me\b", said, _I) and _ON_COMPUTER.search(said):
        return REQUEST, said
    return (REQUEST, said) if _known(said) else (UNSURE, said)


def classify(text: str, blocked=lambda s: False) -> tuple[str, str]:
    """(verdict, the words to act on or to judge). `blocked` says when a
    sentence is negated, reported, or said to somebody else."""
    if (m := _WAKE_INSIDE.match(text)) and m[1].strip() and not blocked(m[1]) and not blocked(m[2]):
        verdict, said = classify(m[2], blocked)
        if verdict == REQUEST:
            return verdict, said
    parts = []
    for sentence in _SENTENCES.split(text.strip()):
        clause = _NEW_CLAUSE.search(sentence)
        # Two words before a comma may be a name: "Sarah, can you...".
        if clause and len(sentence[: clause.start()].split()) >= 3 and not blocked(sentence[: clause.start()]):
            parts += [sentence[: clause.start()], sentence[clause.end() :]]
        else:
            parts.append(sentence)
    kept: list[tuple[str, str]] = []
    for part in parts:
        if _CANCEL.match(_FILLER.sub("", part.replace("’", "'")).strip()):
            kept = [(THINKING, "")]  # "Open Brave. No, wait." asks for nothing
            continue
        kept.append(_judge(part, blocked))
    for i, (verdict, _) in enumerate(kept):
        if verdict == REQUEST:
            return REQUEST, " ".join(said for v, said in kept[i:] if v != THINKING)
    unsure = " ".join(said for v, said in kept if v == UNSURE)
    return (UNSURE, unsure) if unsure else (THINKING, text.strip())
