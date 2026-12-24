"""What closes, deletes or sends is only done when the user's own words ask for it.

"Can you put it to the top again? Top center" was said about his message box.
The planner took "it" for the window in front, clicked its Close four times
(user's log, 2026-12-23), and closed it in the replay. A model may always
misread a sentence, so this rule stands outside of it: the words are looked for
in what the user said, never in what the model made of it, nor in what stands
on the screen. "Don't close it" asks for nothing."""

from __future__ import annotations

import re

_I = re.I
_THING = r"(?: (?:the |this |that |all |it|now|anyway|without saving|la |le |l'|les |cette |ce |tout|tous|quand m[êe]me|sans enregistrer)?\w{0,14}){0,2}"
# How a button, a menu entry or a window's own sign is called.
_NAMES = {
    "close": re.compile(rf"(?:close|quit|exit|end task|end process|force (?:quit|stop|close)|stop process|sign out|log ?out|log off|shut ?down|restart|reboot|fermer|quitter|fin de t[âa]che|(?:se )?d[ée]connecter|d[ée]connexion|[ée]teindre|arr[êe]ter|red[ée]marrer){_THING}|[x×✕✖⨉]", _I),
    "delete": re.compile(rf"(?:delete|remove|erase|uninstall|discard|clear|empty|reset|trash|don't save|do not save|move to (?:trash|bin|recycle bin)|supprimer|effacer|retirer|d[ée]sinstaller|vider|r[ée]initialiser|ne pas enregistrer|corbeille){_THING}", _I),
    "send": re.compile(rf"(?:send|submit|post|publish|tweet|buy|purchase|place (?:the |your )?order|order now|pay|check ?out|donate|envoyer|publier|poster|acheter|payer|commander|soumettre|faire un don){_THING}", _I),
}
_KEYS = {
    "close": {"alt+f4", "ctrl+w", "ctrl+f4", "ctrl+q", "ctrl+shift+w", "alt+shift+q", "ctrl+shift+q", "win+l"},
    "delete": {"delete", "del", "shift+delete", "shift+del", "ctrl+d", "ctrl+delete", "ctrl+shift+delete"},
    "send": {"ctrl+enter", "ctrl+return"},
}
# How people ask for it, badly heard ones too.
_ASKS = {
    "close": r"clos(?:e|es|ed|ing)|clothes|quit(?:s|ting)?|exit|shut|kill|end (?:it|this|the|that|task)|stop (?:the )?(?:app|program|process)|leave|get rid|get out|dismiss|cancel|sign out|log ?(?:out|off)|(?:log|sign) (?:me|us) (?:out|off)|turn off|restart|reboot|go away|no thanks|skip"
    r"|ferm(?:e|er|ez|es|é|ée)|quitte[rz]?|enl[èe]ve[rz]?|vire[rz]?|arr[êe]te[rz]?|[ée]tei(?:ns|ndre|gnez)|red[ée]marre[rz]?|d[ée]connecte[rz]?|annule[rz]?|passe[rz]? (?:ça|cette)",
    "delete": r"delet(?:e|es|ed|ing)|remov(?:e|es|ing)|eras(?:e|ing)|uninstall|discard|clear|empty|clean|trash|throw|get rid|take (?:it |that |this |them )?(?:out|off|away)|reset|cut|replace|without saving|don't save|wipe|bin"
    r"|supprime[rz]?|efface[rz]?|retire[rz]?|enl[èe]ve[rz]?|d[ée]sinstalle[rz]?|vide[rz]?|jette[rz]?|nettoie|nettoyer|coupe[rz]?|remplace[rz]?|corbeille",
    "send": r"sen(?:d|t|ding)|submit|post|publish|tweet|buy|purchase|order|pay|check ?out|donate|envoie[sz]?|envoye[rz]?|publie[rz]?|poste[rz]?|ach[èe]te[rz]?|paie[sz]?|paye[rz]?|commande[rz]?|donne[rz]?",
}
_NOT = r"(?:(?:do(?:es)?|did|would|should|must|can|could|will)(?:n't| not)|don ?t|never|not|without|instead of|stop|ne|n'|pas|sans|jamais|arr[êe]te[rz]? de)"
_ASKED = {k: re.compile(rf"(?<![\w'])(?P<not>{_NOT}\s+(?:\w+\s+){{0,3}}?)?(?:{v})(?!\w)(?P<pas>\s+(?:pas|jamais)\b)?", _I) for k, v in _ASKS.items()}


def of_name(name: str) -> str:
    """"close", "delete" or "send" for what pressing a thing with this name
    does, "" for all others: "Close Encounters of the Third Kind" is a film."""
    said = " ".join(str(name).replace("’", "'").split()).strip(" .…!")
    if not said or len(said.split()) > 5:
        return ""
    return next((kind for kind, called in _NAMES.items() if called.fullmatch(said)), "")


def of_keys(keys: str) -> str:
    said = keys.casefold().replace(" ", "").replace("control", "ctrl").replace("windows", "win").replace("cmd", "ctrl").replace("escape", "esc")
    return next((kind for kind, them in _KEYS.items() if said in them), "")


def asks(kind: str, words: str) -> bool:
    """The user's words ask for it, somewhere, and not only not to."""
    said = " ".join(str(words).replace("’", "'").split())
    return any(not m["not"] and not m["pas"] for m in _ASKED[kind].finditer(said))


def of_request(words: str) -> str:
    """What a request, in words, asks for of all this."""
    return next((kind for kind in _ASKS if asks(kind, words)), "")


def words(session, fallback: str = "") -> str:
    """What the user said for what is done now: not Apollo's reading of it."""
    return str(getattr(session, "own_words", "") or fallback)


# Closing a window, leaving an account and turning the computer off are three
# things: "log out" pressed Close, and "close this" could press Restart.
_LEAVES = re.compile(r"\b(?:sign(?:ed|ing)? ?(?:me |us )?(?:out|off)|log(?:ged|ging)? ?(?:me |us )?(?:out|off)|d[ée](?:connect|connexion)\w*|(?:switch|change) (?:the )?(?:user|account)s?)\b", _I)
_POWERS = re.compile(r"\b(?:shut(?:ting)? ?(?:it |this |the (?:pc|computer) )?down|turn(?:ing)? (?:it |this |the (?:pc|computer) |my (?:pc|computer) )?off|restart\w*|reboot\w*|red[ée]marr\w*|[ée]tei(?:ns|nds|ndre|gnez))\b", _I)


def _same_thing(own: str, name: str) -> bool:
    """Of the names that close something: is it that kind of closing?"""
    rest = _POWERS.sub(" ", _LEAVES.sub(" ", own))
    for one in (_LEAVES, _POWERS):
        if one.search(name):
            return bool(one.search(own))
    return asks("close", rest)


def allowed(session, kind: str, said: str = "", name: str = "") -> bool:
    if not kind:
        return True
    own = words(session, said)
    if asks(kind, own) and (kind != "close" or not name or _same_thing(own, name)):
        return True
    # "Click on Exit", "press on Discard": it was named.
    plain, called = (" " + re.sub(r"\W+", " ", t.casefold()).strip() + " " for t in (own, name))
    return len(name) > 2 and called in plain and not re.search(rf"\b{_NOT}\b", own, _I)


def told(name: str, kind: str) -> str:
    """The same to the user: a refusal without a word looks like a program that hangs."""
    does = {"close": "closes something", "delete": "throws something away", "send": "sends or buys something"}[kind]
    return f"I did not press “{name}”: it {does}, and I'm not sure you asked for that. Say “press {name}” if you did."


def why(what: str, kind: str) -> str:
    does = {"close": "closes something", "delete": "deletes something", "send": "sends or buys something"}[kind]
    return f"`{what}` was not done: it {does}, and the user did not ask for that in their own words. Never try it another way. Do what they asked without it, or ask them."
