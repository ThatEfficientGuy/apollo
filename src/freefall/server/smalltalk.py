"""“Great.”, “Okay, that's okay.”, “Bye, it's alright.”, “Bro, what the
hell.”: said to him or beside him, and nothing to do. They got "I'm not sure
what you want" after 2 to 8 seconds of the model (both tests of 0.4.4,
2026-12-23). Now: one short word at once, or silence. In their language."""

import random
import re

from ..instant import Intent
from . import cues

_I = re.IGNORECASE
_LEAD = r"(?:(?:okay|ok|oh|ah|eh|so|well|yeah|yep|yes|no|nah|and|but|hey|alright|all right|right|bro|man|dude|mate|bon|ben|bah|oui|ouais|non|alors|mais|et|euh|um|uh|hmm+|mm+|haha|lol)[\s,.!…]+)*"
_TAIL = r"(?:[\s,]+(?:man|bro|dude|mate|buddy|apollo|then|now|really|very much|so much|a lot|for (?:that|now|it)|mec|merci|thanks|beaucoup|vraiment|alors|hein))*"
_ONE = r"(?:{0})(?:[\s,.!…]+(?:{0}))*"

_THANKS = _ONE.format(r"(?:many )?thanks|thank you|thx|cheers|merci|merci bien|i appreciate (?:it|that|you)")
_PRAISE = _ONE.format(
    r"(?:wow[\s,]+)?(?:he|she|it|that|this|you|[çc]a|c'|il)(?:'s| is| was| did (?:that|it|this)| went| works?| worked| [ée]tait| est| va|est)? (?:very |so |really |pretty |super |tr[èe]s |vraiment )*(?:fast|quick|quickly|impressive|smart|clever|well|crazy|good|great|cool|nice|rapide|vite|fort|impressionnant)"
    r"|great|nice(?: one)?|perfect|excellent|awesome|amazing|cool|sweet|beautiful|wonderful|fantastic|brilliant|good(?: job| work| boy| one)?|well done|that(?:'s| is| was) (?:it|great|good|perfect|nice|cool|right|correct|better|awesome|amazing|exactly it|what i wanted)|(?:way |much )?better|exactly|correct|you(?:'re| are) (?:the (?:best|goat|man)|right|awesome|amazing|good|great)"
    r"|you were right|i (?:like|love) (?:it|that|this|you)|love it|it works|it worked|super|g[ée]nial|parfait|excellent|bravo|bien(?: jou[ée])?|tr[èe]s bien|trop bien|c'est (?:bien|bon|parfait|super|[çc]a|cool|g[ée]nial|exactement [çc]a)|t(?:'|u )(?:avais|as) raison|exactement|j'adore|nickel|impeccable|[çc]a marche"
)
_FINE = _ONE.format(
    r"(?:that(?:'s| is)|it(?:'s| is)) (?:okay|ok|fine|alright|all right|all good|no problem|nothing)|okay|ok|alright|all right|fine|sure|right|i see|got it|understood|whatever|no (?:problem|worries|matter)|it doesn't matter|i don't know|i dunno|dunno|no idea|any ?ways?|you (?:just |have |already )?(?:clicked|opened|found|moved|got|did|pressed)(?: (?:it|that|this|on it|there))?|bye|goodbye|see you|later|hmm+|mm+|uh|um|ah|oh"
    r"|je (?:ne )?sais pas|j'sais pas|chais pas|aucune id[ée]e|laisse(?: tomber)?|c'est pas grave|tant pis|peu importe|d'accord|entendu|je vois|[çc]a (?:va|se fait|ira)|bof|bref|voil[àa]|bon|ouais|oui|okay|salut|[àa] plus|i pass(?: (?:for|on) (?:them|it|this|that|now))?|je passe"
)
_ANGRY = _ONE.format(
    r"what the (?:hell|heck|fuck)(?: (?:is (?:this|that|going on|wrong with you)|are you doing|man|bro|dude))?|wtf|are you (?:kidding(?: me)?|serious|stupid|dumb)|seriously|come on|oh my god|damn(?: it)?|for god's sake|this is (?:annoying|bad|terrible|stupid|frustrating)|you(?:'re| are) (?:stupid|dumb|useless|terrible|annoying)|that(?:'s| is) (?:annoying|stupid|bad)"
    r"|c'est quoi ce (?:bordel|d[ée]lire)|putain|merde|n'importe quoi|t'es (?:nul|s[ée]rieux|con)|s[ée]rieux|s[ée]rieusement|tu te fous de moi|c'est (?:nul|chiant|p[ée]nible)"
)
# "Are you ready?", "Did you hear me?", "Tu m'entends ?"
_THERE = (
    r"(?:are you|you) (?:still )?(?:ready|there|here|listening|awake|alive|with me|on|up)|(?:can|do|did|could) you (?:even |still )?(?:hear|heard) (?:me|that|what i (?:said|say))|(?:have )?you heard me|anybody (?:here|there|home)|is anyone there"
    r"|(?:est-ce que )?(?:tu es|t'es|es[- ]tu|vous [êe]tes|[êe]tes[- ]vous) (?:toujours |encore )?(?:l[àa]|pr[êe]t|r[ée]veill[ée]|[àa] l'[ée]coute)|(?:est-ce que )?(?:tu m'|vous m')(?:entends|entendez|as entendu|[ée]coutes|avez entendu)|m'entends[- ]tu"
)
# Said to him so that he keeps out of it.
_NOT_NOW = _ONE.format(
    r"not (?:right )?now|not yet|one (?:second|sec|minute|moment)|(?:just )?(?:a|one) (?:second|sec|minute|moment)|give me a (?:second|sec|minute|moment)|hold on|hang on|i(?:'m| am) (?:on the phone|on a call|in a call|in a meeting|(?:talking|speaking) (?:to|with) (?!you\b|apollo\b)(?:my |a |the )?\w+(?: else)?|not (?:talking|speaking) (?:to|with) you|busy)|(?:that|this|it) (?:was|is)(?: not|n't) (?:for|to) you|(?:not|wasn't) (?:for|to) you"
    r"|pas (?:maintenant|tout de suite|encore)|(?:attends? )?(?:une|deux) (?:seconde|minute)s?|un (?:instant|moment)|je (?:suis (?:au t[ée]l[ée]phone|en appel|en r[ée]union|occup[ée]e?)|parle (?:[àa]|avec) (?!toi\b|apollo\b)(?:un |une |mon |ma )?[\w']+(?: d'autre)?|(?:ne )?(?:te )?parle pas(?: [àa] toi)?)|c'(?:est|[ée]tait) pas (?:pour|[àa]) toi|pas (?:pour|[àa]) toi"
)
# "Ferme pas ça.", "don't touch it": nothing to do, and that is what he says.
_DO_NOT = (
    r"(?:please )?(?:do not|don'?t|never) (?P<en>close|touch|click(?: on)?|press|delete|send|quit|move|remove|change|open|do) ?(?:it|that|this|them|anything|this one|that one|the (?:window|tab|page|app)|this (?:window|tab|page|app))(?: yet| now| please)?"
    r"|(?:ne |n')?(?:(?:le |la |les |y )?(?P<fr>ferme|touche|clique|appuie|supprime|efface|envoie|quitte|bouge|d[ée]place|change|ouvre|fais) (?:pas|rien)(?: (?:[àa] )?(?:[çc]a|cela|celui-l[àa]|celle-l[àa]|dessus|(?:la|cette) (?:fen[êe]tre|page)|l'onglet|cet onglet))?|(?:ne )?touche [àa] rien)"
)
# "So you know how to do that.", "So you've had a good time.": a remark about him.
_ABOUT_HIM = re.compile(rf"^{_LEAD}(?:so|well|then|oh|ah|alors|wow)[\s,]+you(?!.*\b(?:not|no|never|wrong|didn't|don't|can't|haven't|aren't|fail\w*|mistake|error|broke|closed|opened|deleted|stopped|stuck|slow|bad|forgot)\b)(?:'ve| have| had|'re| are| do| did| know| knew| understand| understood| learned| got| can)\b(?! you\b).{{2,60}}$", _I)
# "Quatre heures je vais fermer ça.", "I'm going to bed": what they will do themselves.
_THEIR_OWN = re.compile(
    rf"^{_LEAD}(?:(?:[àa] )?(?:\w+ ){{0,3}}(?:heures?|minutes?|o'?clock)[\s,]+)?(?:je vais|je dois|il faut que j(?:e|')|i(?:'m| am) (?:going to|gonna|about to)|i(?:'ll| will| have to| need to|'ve got to| gotta)) (?:just |juste )?(?!(?:ask|tell|say|try|show|demander|dire|essayer|te |have you|need you))"
    r"(?:close|eat|go|sleep|leave|take|make|get|call|have|do|finish|stop|be|work|fermer|manger|aller|dormir|partir|prendre|faire|appeler|finir|arr[êe]ter|travailler|bosser|[êe]tre)\b.{0,60}$",
    _I,
)
_FRENCH = re.compile(r"\b(?:je|tu|c'est|merci|t'avais|t'as|t'es|bien|parfait|g[ée]nial|super|bravo|laisse|tant pis|voil[àa]|d'accord|[çc]a|putain|merde|quoi|s[ée]rieux|s[ée]rieusement|nickel|exactement|j'\w+|ouais|oui|bof|salut|pas (?:maintenant|encore|pour toi|à toi)|attends|es|êtes|vous|m'entends|(?:ferme|touche|clique|appuie|supprime|efface|envoie|quitte|bouge|déplace|change|ouvre|fais) (?:pas|rien))\b", _I)

WORDS = {
    "thanks": (["You're welcome.", "Anytime.", "Happy to help."], ["De rien.", "Avec plaisir.", "Je t'en prie."]),
    "praise": (["Glad you like it.", "Good.", "Happy it worked."], ["Content que ça te plaise.", "Tant mieux.", "Avec plaisir."]),
    "right": (["Good.", "I thought so."], ["Ah, tant mieux.", "Je me disais bien."]),
    "there": (["Yes, I'm here.", "Yes. Go ahead.", "I'm listening."], ["Oui, je suis là.", "Oui, vas-y.", "Je t'écoute."]),
    "not": (["Okay, I won't.", "Okay, I leave it."], ["D'accord, je n'y touche pas.", "D'accord, je le laisse."]),
    "him": (["Yes.", "I do my best."], ["Oui.", "Je fais de mon mieux."]),
}


_BE_BETTER = re.compile(
    r"\b(?:(?:need|needs|have|has|got|ought) to|should|must|gotta) (?:also )?(?:(?:be|get|become|do) (?:much |a lot |way |even )*better|improve(?: yourself)?|learn more) (?:at|with|in|on|about|when it comes to) (?P<a>[\w' .+-]{2,30}?)(?=[.!,?]|$| (?:and|so|because|also|you)\b)"
    r"|\byou(?:'re| are) (?:not (?:very |that |so )?(?:good|great)|bad|terrible|weak) (?:at|with|in) (?P<b>[\w' .+-]{2,30}?)(?=[.!,?]|$)"
    r"|\b(?:tu dois|il faut que tu|tu devrais) (?:[êe]tre|sois|devenir|t'am[ée]liorer|t'am[ée]liores)(?: (?:bien |beaucoup )?meilleure?)? (?:en|avec|dans|sur|[àa]) (?P<c>[\w' .+-]{2,30}?)(?=[.!,?]|$)",
    _I,
)


# "You need to understand the context when you see Discord on the screen.":
# advice, and nothing that can be done now. The model answered "I have
# discarded the previous session", which nobody had (the last test replayed).
_ADVICE = re.compile(
    rf"^{_LEAD}(?:apollo[\s,]+)?(?:you|tu|il faut que tu) ?(?:(?:really|also|always|just|vraiment|aussi) )*(?:need to|have to|has to|should|must|gotta|ought to|dois|devrais|)(?: (?:really|also|always|just|vraiment|aussi|toujours))* ?"
    r"(?:understand|pay (?:more )?attention|be (?:more|less|much|a lot|smarter|faster|quicker|careful|better)\b|think (?:more|before|first)|get (?:better|faster|smarter)|listen (?:better|more)|comprendre|comprennes|faire (?:plus )?attention|[êe]tre plus|sois plus|r[ée]fl[ée]chir)\b(?!.*\b(?:when i say|quand je dis|means|veut dire|please open|open the|click)\b).{0,160}$",
    _I,
)


def better_at(text: str) -> str:
    """“You need to be better at FreeCAD”: the thing he should be better at,
    under its right name. It is no request, and nothing to explain about it."""
    from . import misheard

    if text.rstrip().endswith("?"):
        return ""
    found = [next(v for v in m.groups() if v).strip() for m in _BE_BETTER.finditer(" ".join(text.replace("’", "'").split()))]
    names = [misheard.app_called(re.sub(r"^(?:the|my|using) ", "", n, flags=_I)) or n for n in found]
    return " and ".join(dict.fromkeys(names))


def _advice(text: str) -> bool:
    said = " ".join(text.replace("’", "'").split())
    return not said.endswith("?") and re.search(r"\b(?:need to|have to|should|must|gotta|ought to|dois|devrais|faut que)\b", said, _I) is not None and _ADVICE.match(said) is not None


def is_french(said: str) -> bool:
    return bool(_FRENCH.search(said))


def kind(text: str) -> str:
    """"thanks", "praise", "right", "angry", "him", "quiet" (nothing to say), or "" for all else."""
    said = " ".join(text.replace("’", "'").split()).strip(" .!?…,")
    if not said or len(said.split()) > 14:
        return ""
    for name, what in (("there", _THERE), ("quiet", _NOT_NOW), ("not", _DO_NOT), ("angry", _ANGRY), ("quiet", _FINE), ("thanks", _THANKS), ("praise", _PRAISE)):
        if re.fullmatch(rf"{_LEAD}(?:{what}){_TAIL}", said, _I):
            if name == "angry" and not re.search(r"\?$|hell|heck|fuck|wtf|stupid|dumb|useless|annoying|terrible|bad|nul|bordel|n'importe|kidding|serious|damn|god|merde|putain|chiant", text.strip(), _I):
                return ""
            return "right" if name == "praise" and re.search(r"\bright\b|\braison\b|correct", said, _I) else name
    # "Thanks, that's great", "Bye, it's alright": pieces of the above.
    pieces = [p for p in re.split(r"\s*[,.!…]+\s*", said) if p]
    if len(pieces) > 1 and all(kinds := [kind(p) for p in pieces]):
        return next((k for k in ("angry", "thanks", "right", "praise") if k in kinds), "quiet")
    if text.rstrip().endswith("?") or cues._FOR_YOU.search(said):
        return ""
    if _ABOUT_HIM.match(said) and not re.search(r"\b(?:can|could|have to|need to|should|must)\b(?! (?:do|see|hear) (?:that|this|it|me)$)", said, _I):
        return "him"
    if _THEIR_OWN.match(said) or re.fullmatch(rf"{_LEAD}i(?:'m| am) (?:going|off) to (?:bed|sleep|work|school|eat|lunch|dinner)(?: now)?", said, _I):
        return "quiet"
    return ""


def read(session, text: str) -> Intent | None:
    """Only when no question waits: "okay" and "no" answer one."""
    what = "better" if better_at(text) else "advice" if _advice(text) else kind(text)
    if not what or getattr(session, "asking", None) is not None or getattr(session, "confirming", None) is not None:
        return None
    return Intent("smalltalk", text=text, keys=(what,))


async def run(session, b, intent: Intent) -> str:
    what, french = intent.keys[0], is_french(intent.text)
    if what == "quiet":
        return ""
    if what == "better":
        thing = better_at(intent.text)
        return f"C'est vrai, je ne suis pas encore assez bon avec {thing}. Dis-moi une chose que tu veux y faire, et j'essaie." if french else f"You're right, I'm not good enough with {thing} yet. Tell me one thing you want to do there, and I'll try it."
    if what == "advice":
        return "Tu as raison, je ne suis pas encore assez bon là-dessus. Dis-moi ce que tu veux maintenant, et je le fais." if french else "You're right, I'm not good enough at that yet. Tell me what you want now, and I'll try it."
    if what == "angry":
        from . import recollect

        failed = next((t for who, t in reversed(recollect.lately(session, 6, 180.0)) if who == recollect.USER and t.strip() != intent.text.strip() and not kind(t)), "")
        if not failed:
            return "Désolé. Dis-moi ce que tu veux, je m'y prends autrement." if french else "Sorry. Tell me what you want, and I'll do it another way."
        failed = " ".join(failed.split())[:70].rstrip(" .")
        return f"Désolé. C'était « {failed} » ? Dis-le autrement, ou montre-le avec la souris et dis « clique ici »." if french else f"Sorry. Was it “{failed}”? Say it in other words, or point at it and say “click on this”."
    if what == "there" and re.search(r"\bhear|entend|[ée]cout", intent.text, _I):
        return "Oui, je t'entends." if french else "Yes, I can hear you."
    return random.choice(WORDS[what][french])
