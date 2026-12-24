"""Discord by voice: the microphone and the sound with their real state, what
is unread, a search in the conversation, pins, members, inbox, settings, a file
or the last screenshot put in the message, a GIF looked for, calls, the last
message taken back into the box to be changed.

Nothing here sends anything: a file waits in the message box, and only "send
it" sends (dispatch.py). Every button is found by its name, in English and in
French, and what it did is read back from the window."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

from ..instant import InstantError, Intent
from . import misheard, player
from .questions import Question

_I = re.I
_APP = re.compile(r"\bdiscord\b", _I)
_NAMED = re.compile(r"(?:^| )(?:(?:on|in|from|for|to|into|with|sur|dans|de|pour|avec) )?(?:(?:the|my|mon|le) )?discord(?:'s)?(?: app)?\b", _I)

_MIC = r"(?:my |the |mon |le )?(?:mic(?:rophone|ro(?:phone)?)?|mike|voice)"
_OPEN = r"(?:(?:open(?: up)?|show(?: me)?|see|go to|bring up|check|look at|take me to|let me see|ouvre(?:[- ]moi)?|montre(?:[- ]moi)?|affiche|va (?:sur|dans|aux?)) )"
_ART = r"(?:(?:the|my|this|all|les?|la|mes|mon|ma|des) |l')*"
_CHAT = r"(?:this |the |that |cette? |la |le |my )?(?:conversation|channel|chat|server|dms?|discussion|salon|serveur|messages?|here|ici)"
_NEWS = r"(?:new|unread|missed|nouveaux?|non lus?)"

_SAID: tuple[tuple[tuple, str], ...] = (
    (("mic", "off"), rf"(?:mute|silence) (?:me|myself|{_MIC})|turn {_MIC} off|turn off {_MIC}|(?:coupe|d[ée]sactive|[ée]teins) {_MIC}|mets?(?:[- ]moi| {_MIC})(?: en)? (?:muet|sourdine|silencieux)|rends?[- ]moi muet"),
    (("mic", "on"), rf"(?:un-?mute|on mute|unmuted) (?:me|myself|{_MIC})|turn {_MIC}(?: back)? on|turn(?: back)? on {_MIC}|(?:r[ée])?active {_MIC}|(?:rallume|remets) {_MIC}|rends?[- ]moi (?:la voix|audible)"),
    (("deaf", "on"), r"(?:deafen|deafened|deaf|defen|defend|deaf and)(?: me| myself)?|rends?[- ]moi sourd|coupe tout(?: le son)?"),
    (("deaf", "off"), r"(?:un-?deafen|un-?deaf|un-?defend|undeafened|and deafen|stop deafening)(?: me| myself)?|(?:je (?:veux|peux)|laisse[- ]moi) (?:les )?entendre(?: [àa] nouveau)?"),
    (("state",), rf"am i (?:still )?(?:muted|deafened|on mute)|is {_MIC} (?:on|off|muted|working)|can they hear me|(?:est-ce que )?(?:je suis (?:en )?(?:muet|mute|sourdine)|mon micro est (?:coup[ée]|activ[ée]|allum[ée])|ils m'entendent)"),
    (("next unread",), rf"(?:{_OPEN}|go to )?{_ART}(?:next|first|prochain|premier) {_NEWS}(?: (?:channel|one|conversation|chat|message|messages|salon))?|{_OPEN}?{_ART}(?:prochain|premier) (?:salon|message) non lu|(?:salon|message) non lu suivant"),
    (("news",), rf"what(?:'s| is) (?:new|unread)|what(?:'d| did) i miss|(?:do i have|have i (?:got )?|i have|got|are there|is there)? ?(?:any |some )?{_NEWS} (?:messages?|notifications?|dms?|mentions?|pings?|stuff)|who (?:wrote|messaged|texted|pinged|mentioned|dm'?e?d) me|quoi de neuf|(?:est-ce que )?j'ai (?:re[çc]u )?(?:des|un|de) (?:nouveaux? )?messages?(?: non lus?)?|(?:qui m'a [ée]crit)"),
    (("oldest unread",), rf"(?:go|jump|scroll|get)(?: back| up)? to (?:the |my )?(?:first |oldest |where )?{_NEWS} messages?(?: here)?|(?:go|scroll)(?: back| up)? to where i (?:stopped|left off)(?: reading)?|(?:va|remonte) (?:au|aux) (?:premier )?messages? non lus?"),
    (("newest",), r"(?:go|jump|scroll|get|take me)(?: back| down)?(?: to)? (?:the )?(?:very )?(?:last|latest|newest|most recent) messages?|(?:va|descends|retourne) (?:au|aux) derniers? messages?"),
    (("pins",), rf"{_OPEN}?{_ART}(?:pinned (?:messages?|stuff|things|ones)|pins|messages? [ée]pingl[ée]s?|[ée]pingles)"),
    (("members", "show"), rf"{_OPEN}{_ART}(?:members?|users?|people|membres)(?: list)?(?: (?:of|in) {_CHAT})?|{_OPEN}{_ART}liste des membres"),
    (("members", "hide"), rf"(?:hide|close|cache|masque|ferme) {_ART}(?:(?:members?|users?|people|membres)(?: list)?|liste des membres)"),
    (("inbox",), rf"{_OPEN}{_ART}(?:inbox|notifications?|mentions|bo[iî]te de r[ée]ception)"),
    (("server", "down"), r"(?:go to |open |switch to )?(?:the )?next server|(?:va au |passe au )?(?:prochain serveur|serveur suivant)"),
    (("server", "up"), r"(?:go (?:back )?to |open |switch to )?(?:the )?(?:previous|last) server|(?:va au |retourne au )?serveur pr[ée]c[ée]dent"),
    (("channel", "down"), r"(?:go to |open |switch to )?(?:the )?next channel|(?:va au |passe au )?(?:prochain salon|salon suivant)"),
    (("channel", "up"), r"(?:go (?:back )?to |open |switch to )?(?:the )?previous channel|(?:va au |retourne au )?salon pr[ée]c[ée]dent"),
    (("members", "show"), r"who(?:'s| is| are)? (?:online|connected|here|in (?:this|the) server)(?: (?:right )?now)?|qui est (?:en ligne|connect[ée]|l[àa])"),
    (("no delete",), r"(?:delete|remove|erase|unsend|supprime|efface) (?:my|the|mon|le) (?:last|latest|previous|dernier) message(?: (?:i sent|envoy[ée]))?|(?:delete|remove|erase|unsend) (?:the|that|this) message i (?:just )?sent"),
    (("no status",), r"(?:change|set|put|switch) (?:my |me |the )?(?:status )?(?:to |on |as |in )(?:online|away|idle|busy|invisible|offline|do not disturb|dnd)|(?:change|set) my status|mets?[- ]moi en (?:ligne|inactif|ne pas d[ée]ranger|invisible)|(?:change|mets) mon statut.*"),
    (("reply", ""), r"(?:reply|respond|answer)(?: to)? (?:the |his |her |their |this |that )?(?:(?:last|latest) )?(?:message|one)|(?:r[ée]ponds?|r[ée]pondre) (?:au|[àa] (?:ce|son)) (?:dernier )?message"),
    (("edit last",), r"(?:edit|change|fix|correct|modify|update|modifie|corrige|[ée]dite) (?:my|the|mon|le) (?:last|latest|previous|dernier) (?:message|one)(?: i (?:sent|wrote))?|(?:modifie|corrige|[ée]dite|change) mon dernier message"),
    (("upload",), r"(?:upload|attach|add|join|send|share|ajoute|joins|envoie|importe) (?:a|an|some|un|une|des) (?:files?|attachments?|pictures?|images?|photos?|documents?|fichiers?|pi[èe]ces? jointes?)"),
    (("detach",), r"(?:remove|take (?:out|off|away)|delete|drop|cancel|enl[èe]ve|retire|supprime|annule) (?:the |that |this |my |l'|la |le |cette |ce )?(?:attachment|attached (?:file|picture|image)|upload|file|picture|photo|image|screenshot|pi[èe]ce jointe|fichier(?: joint)?|capture(?: d'[ée]cran)?)(?: (?:from|of|in|de|du) (?:the |my |this |mon |ce |le )?message)?|take (?:the |that |my )?(?:attachment|file|picture|photo|image|screenshot) (?:out|off|away)(?: (?:of|from) (?:the |my |this )?message)?|don't (?:attach|send) (?:it|that|the (?:file|picture))"),
    (("read all",), r"mark (?:this |the |my )?(?:whole |entire )?(?:server|everything|all(?: channels)?) (?:as )?read|marque (?:ce |le |tout le )?(?:serveur|tout) comme lu"),
    (("read",), rf"mark {_CHAT} (?:as )?read|mark (?:it|everything here) (?:as )?read|marque(?:r)? {_CHAT} comme lue?s?"),
    (("answer",), r"(?:answer|accept|take|pick up|join) (?:the |this |that |my )?(?:voice |video )?call|pick (?:it )?up|d[ée]croche|(?:r[ée]ponds [àa]|accepte|prends|rejoins) (?:l'appel|cet appel)"),
    (("refuse",), r"(?:decline|refuse|reject|ignore) (?:the |this |that )?call|(?:refuse|ignore|rejette) (?:l'appel|cet appel)"),
    (("hang up",), r"hang ?up(?: (?:the|this) call)?|(?:leave|end|quit|exit|stop|get out of|disconnect(?: me)? from) (?:the |this |that )?(?:voice |video )?(?:call|(?:voice )?channel|voice(?: chat)?|vc)|disconnect(?: me)?|raccroche|quitte (?:l'appel|le (?:salon )?vocal|le salon)|d[ée]connecte[- ]moi(?: du vocal)?"),
    (("voice",), r"(?:join|go (?:in|on|to|into)|enter|get in) (?:the |a |my )?voice(?: channel| chat)?|(?:rejoins|va (?:dans|en|sur)|entre dans) (?:le |un )?(?:salon )?vocal"),
    (("call", "voice"), r"(?:start|make|begin) (?:a |the )?(?:voice )?call(?: here)?|call (?:them|him|her|this person)|(?:lance|d[ée]marre|fais) un appel(?: vocal)?|appelle[- ]les?"),
    (("call", "video"), r"(?:start|make|begin) (?:a |the )?video call(?: here)?|(?:lance|d[ée]marre|fais) un appel vid[ée]o"),
    (("screen",), r"(?:share|stream|show) (?:them )?my screen|(?:start )?(?:screen ?sharing|sharing my screen)|go live|partage mon [ée]cran"),
    (("stop screen",), r"stop (?:sharing(?: my screen)?|(?:the |my )?(?:stream(?:ing)?|screen ?share))|arr[êe]te (?:de partager(?: mon [ée]cran)?|le (?:partage|stream))"),
    (("camera", "on"), r"turn (?:my |the )?(?:camera|webcam|cam) on|turn on (?:my |the )?(?:camera|webcam|cam)|(?:active|allume) (?:ma |la )?(?:cam[ée]ra|webcam)"),
    (("camera", "off"), r"turn (?:my |the )?(?:camera|webcam|cam) off|turn off (?:my |the )?(?:camera|webcam|cam)|(?:d[ée]sactive|[ée]teins|coupe) (?:ma |la )?(?:cam[ée]ra|webcam)"),
    (("emoji",), rf"{_OPEN}{_ART}(?:emojis?|emoji (?:picker|list|menu)|smileys?)"),
)  # fmt: skip

# The pages of Discord's settings, as the user calls them and as they are
# written there.
_PAGES: tuple[tuple[str, str, str], ...] = (
    (r"voice(?: (?:and|&) video)?|audio|video|camera|webcam|mic(?:rophone)?|sound|voix(?: et vid[ée]o)?|vid[ée]o|micro|son", r"voice (?:&|and) video|voix (?:&|et) vid[ée]o", "voice and video"),
    (r"notifications?", r"notifications?", "notifications"),
    (r"keybinds?|shortcuts?|hot ?keys?|raccourcis(?: clavier)?", r"keybinds|raccourcis(?: clavier)?|system|syst[èe]me", "keybinds"),
    (r"appearance|theme|look|dark mode|apparence|th[èe]me", r"appearance|apparence", "appearance"),
    (r"language|langue", r"language(?: & time)?|langue(?: et heure)?", "language"),
    (r"account|compte", r"my account|mon compte|account|compte", "your account"),
    (r"privacy(?: (?:and|&) safety)?|data(?: (?:and|&) privacy)?|confidentialit[ée]|donn[ée]es", r"(?:data|privacy) (?:&|and) (?:privacy|safety)|donn[ée]es (?:&|et) confidentialit[ée]|confidentialit[ée] (?:&|et) s[ée]curit[ée]", "privacy"),
    (r"games?|registered games|activity|jeux?(?: enregistr[ée]s)?", r"registered games|jeux enregistr[ée]s", "your games"),
    (r"profile|profil", r"profiles?|profils?", "your profile"),
    (r"accessibility|accessibilit[ée]", r"accessibility|accessibilit[ée]", "accessibility"),
    (r"overlay|game overlay|superposition", r"game overlay|(?:superposition|overlay)(?: en jeu| de jeu)?", "the game overlay"),
    (r"streamer(?: mode)?|mode streame?u?r", r"streamer mode|mode streame?u?r", "streamer mode"),
    (r"advanced|avanc[ée]s?", r"advanced|avanc[ée]s?|developer|d[ée]veloppeur", "advanced"),
)  # fmt: skip

_MUTE = r"(?:un)?mute|rendre muet|(?:d[ée]s|r[ée])?activer? (?:le |ton |votre )?(?:micro(?:phone)?|(?:mode )?muet)|r[ée]tablir (?:le |ton |votre )?(?:micro|son|voix)|(?:re)?donner la (?:voix|parole)|ne plus (?:[êe]tre|rendre) muet|enlever le mode muet"
_DEAF = r"(?:un)?deafen|(?:se )?(?:re)?mettre en sourdine|(?:d[ée]s|r[ée])?activer? (?:le |la |ton )?(?:son|casque|sourdine|mode sourd)|enlever la sourdine|ne plus [êe]tre en sourdine|rendre sourd"
_BACK_ON = r"^(?:un(?:mute|deafen)|r[ée]activer|r[ée]tablir|redonner|ne plus|enlever|remettre|d[ée]sactiver (?:le |la )?(?:mode |sourdine))"


def _plain(text: str) -> str:
    said = " ".join(text.replace("’", "'").replace(",", " ").split()).strip(" .!?")
    said = re.sub(r"^(?:hey |ok(?:ay)? |so |now |and |then |please |can you |could you |would you |will you |i want (?:you )?to |i'd like (?:you )?to |go ahead and |apollo |est-ce que tu peux |peux-tu |tu peux |je veux que tu )+", "", said, flags=_I)
    return re.sub(r"(?: (?:please|for me|right now|now|again|s'il te pla[iî]t|stp|pour moi|maintenant))+$", "", said, flags=_I)


def understood(text: str, front: bool = False) -> tuple | None:
    """What is asked of Discord. With its window in front its name need not be
    said; from another program it must be."""
    said = _plain(text)
    named = _NAMED.search(said)
    if not front and named is None:
        return None
    if named:
        if re.match(r"(?:close|quit|exit|open|launch|start|go to|switch to|minimi[sz]e|ouvre|ferme|lance|va sur)? ?(?:the |my )?discord$", said, _I):
            return None  # the program itself
        rest = " ".join((said[: named.start()] + " " + said[named.end() :]).split())
        rest = re.sub(r"^(?:and|et) | (?:and|et)$", "", rest)
        if _settings(rest) is None:
            rest = re.sub(r"^(?:open|go to|ouvre|va sur) (?:and|et) ", "", rest, flags=_I)
        said = rest
    if (page := _settings(said)) is not None:
        return ("settings", page)
    if m := re.fullmatch(r"start a (voice|video) call yes", said, _I):  # the answer to his own question
        return ("call", m[1].casefold(), "sure")
    if m := re.fullmatch(r"(?:reply|respond|answer)(?: to)? (?:the )?(?:last |latest )?(?:message|one) (?:from|of|by) (?P<a>.{2,40})|(?:reply|respond) to (?P<b>.{2,40}?)(?:'s?)? (?:last |latest )?message|r[ée]ponds? (?:au|[àa]) (?:dernier )?message (?:de |d')(?P<c>.{2,40})", said, _I):
        who = (m["a"] or m["b"] or m["c"]).strip()
        if not re.fullmatch(r"(?:the|this|that|his|her|their|my|the last|the latest|ce|le)", who, _I):
            return ("reply", who)
    for how, pattern in _SAID:
        if re.fullmatch(pattern, said, _I):
            return how
    if m := re.fullmatch(r"(?:find|search|show|look|get|put|add|choose|pick|send|cherche|trouve|mets?|ajoute|envoie)(?:[- ]moi| me)?(?: for)? (?:a |an |some |un |des )?gifs? (?:of|with|for|about|that says|d'|de |du |avec |sur )(?: ?(?:a|an|un|une) )? ?(?P<what>.+)|(?:find|search|get|show|cherche|trouve)(?: for)?(?:[- ]moi| me)? (?:a |an |un |some )?(?P<b>.+) gifs?", said, _I):
        return ("gif", (m["what"] or m["b"]).strip())
    if m := re.fullmatch(r"(?:start|make|begin) (?:a |the )?(?P<k>voice |video )?call (?:with|to) (?P<who>.{2,40})|(?P<v>video )?call (?P<b>(?!(?:them|him|her|it|this|that|me|back)\b).{2,40})", said, _I):
        if named or m["who"]:
            return ("call with", (m["who"] or m["b"]).strip(), "video" if m["k"] and m["k"].strip().casefold() == "video" or m["v"] else "voice")
    if m := re.fullmatch(r"(?:search|look) for (?:the word |messages? (?:about|with|that says?) )(?P<w>.{2,60})", said, _I):
        return ("search", m["w"].strip(" \"'“”"))
    look = r"(?:search|look|find|cherche|recherche|trouve)(?:[- ]moi)?(?: up| for| pour)*"
    if m := re.fullmatch(rf"{look} (?P<what>.+?) (?:in|on|dans|sur) {_CHAT}|(?:search|look (?:in|through)|cherche dans) {_CHAT} (?:for|pour) (?P<b>.+)", said, _I) or (named and re.fullmatch(rf"{look} (?P<what>.+)", said, _I)):
        words = (m["what"] or m.groupdict().get("b") or "").strip(" \"'“”")
        if words and not re.fullmatch(r"(?:the |a )?(?:gifs?|emojis?|person|server|channel)(?: .*)?", words, _I) and not re.search(r"\b(?:and|et) (?:open|click|play|send|ouvre|envoie)\b", words, _I):
            return ("search", words)
    if m := re.fullmatch(r"(?:attach|add|upload|put|join|insert|send|share|post|drop|ajoute|joins|envoie|mets?|partage|importe)(?:[- ]moi| me)? (?P<what>.+?)(?: (?:here|in here|(?:to|in|into|on|with) (?:this |the |my |that )?(?:message|chat|conversation|channel|text ?box)|ici|dans (?:ce |le |la |cette )?(?:message|conversation|salon|discussion)|[àa] (?:ce |mon )?message))?", said, _I):
        if (file := _file_said(m["what"])) is not None:
            return ("attach", file)
    return _place(said, named is not None)


_KIND = r"(?:server|(?:text |voice )?channel|conversation|convo|chat|dms?|messages|group(?: chat)?|discussion|serveur|salon(?: (?:textuel|vocal))?|groupe|vocal)"


def _place(said: str, named: bool) -> tuple | None:
    """"Go to the general channel", "open Quiet Corner": a server, channel or
    conversation. Without such a word, only what is no program, site or other
    thing of the computer; run() then looks whether Discord has it."""
    go = r"(?P<join>join|rejoins)|open(?: up)?|go(?: back)? (?:to|on|in|into)|switch(?: back)? to|take me to|show me|enter|ouvre(?:[- ]moi)?|(?:va|retourne|reviens) (?:sur|dans|[àa]|au)|rejoins"
    m = re.fullmatch(rf"(?:{go}) (?:(?:the|my|le|la|mon|ma|un) |l')?(?:(?P<k>{_KIND})(?: (?:called|named|with|of|de|avec|nomm[ée]e?|appel[ée]e?))? )?(?P<name>.{{2,60}}?)(?:'s)?(?: (?P<k2>{_KIND}))?", said, _I)
    if m is None or re.search(r"\b(?:and|then|et|puis)\b", m["name"], _I):
        return None
    name, kind = m["name"].strip(" \"'“”#@"), (m["k"] or m["k2"] or "").casefold()
    if re.fullmatch(rf"(?:next|previous|last|first|new|other|second|third|same|{_KIND}|voice|text)", name, _I):
        return None
    if not kind and not named and (
        re.search(r"\b(?:tabs?|windows?|settings?|files?|folders?|links?|images?|pictures?|photos?|videos?|menus?|buttons?|messages?|work ?spaces?|work ?stations?|desktop|downloads?|documents?|page|website|site|browser|calls?|\d+|it|this|that|top|bottom|onglets?|fen[êe]tres?|bureau|fichiers?|dossiers?)\b", name, _I)
        or misheard.app_called(name) is not None
        or misheard.SITES.get(name.casefold())
    ):
        return None
    return ("go", name, "voice" if re.search(r"voice|vocal", kind) or m["join"] else kind and "sure" or ("sure" if named else ""))


def _settings(said: str) -> str | None:
    """"Voice settings": the page of the settings, "" for the settings."""
    m = re.fullmatch(rf"{_OPEN}?{_ART}(?:user )?(?P<a>.{{0,30}}?) ?(?:settings?|preferences|options|param[èe]tres)(?: (?:for|of|de|du|des|d'|pour) ?(?:the |my |la |le |l')?(?P<b>.{{2,30}}))?", said, _I)
    if m is None or not re.match(rf"{_OPEN}|settings|.{{2,30}} settings$|param[èe]tres", said, _I):
        return None
    words = (m["a"] or m["b"] or "").strip()
    if not words:
        return ""
    return next((name for heard, _, name in _PAGES if re.fullmatch(heard, words, _I)), None)


def _file_said(words: str) -> str | None:
    """The words name a file, and not a text to write."""
    from . import files

    if re.fullmatch(files._NEWEST, words, _I) or re.fullmatch(r"(?:(?:the|my|la|ma|mon|le) )?(?:last|latest|newest|derni[èe]re?) (?:screenshot|screen ?shot|picture|photo|image|download(?:ed file)?|file|video|recording|capture(?: d'[ée]cran)?|fichier|t[ée]l[ée]chargement|vid[ée]o)(?: i (?:took|made|downloaded))?", words, _I):
        return words
    if m := re.fullmatch(r"(?:the |my |a |le |la |mon |ma |l')?(?:file|picture|photo|image|video|document|pdf|song|fichier|vid[ée]o|chanson)(?: (?:called|named|nomm[ée]e?|appel[ée]e?))? (?P<name>.{2,60})", words, _I):
        return m["name"]
    return words if re.fullmatch(r".{1,80}\.[a-z0-9]{2,4}", words, _I) else None


def read(session, text: str) -> Intent | None:
    if not getattr(session, "owner", True):
        return None
    how = understood(text, bool(_APP.search(str(session.front_app() or ""))))
    return Intent("discord", text=text, keys=how) if how else None


# ------------------------------------------------------------- in its window


def _find(rows, pattern: str, roles=("button", "switch", "checkbox", "toggle", "tab", "menuitem", "listitem", "row", "link")) -> dict | None:
    found = [e for e in rows if e.get("role") in roles and re.fullmatch(pattern, player._name(e), _I)]
    return max(found, key=lambda e: e["y"]) if found else None


async def _rows(session, pattern: str = "", seconds: float = 2.5, roles=None) -> list[dict]:
    """What the window shows; waits for what is looked for, as long as Discord
    takes to show it."""
    from . import onscreen

    rows: list[dict] = []
    for _ in range(max(1, int(seconds / 0.15))):
        rows = await onscreen.look(session)
        if not pattern and len(rows) > 12 or pattern and _find(rows, pattern, *([roles] if roles else [])):
            break
        await asyncio.sleep(0.15)
    return rows


async def _there(session, b):
    """Discord in front. Gives back what returns to the window before, which
    is None when Discord was in front already."""
    from . import windows_tasks as tasks

    if _APP.search(str(session.front_app() or "")):
        return None
    rows = await tasks.windows()
    window = next((w for w in rows if str(w.get("processName") or "").casefold().startswith("discord")), None)
    if window is None:
        raise InstantError("Discord is not open. Say “open Discord” first.")
    before = next((w for w in rows if w.get("hasFocus")), None)
    was_small = window.get("state", {}).get("type") == "minimized"
    tasks.check(session)
    await tasks.bring_up(window)
    for _ in range(25):
        if _APP.search(str(session.front_app() or "")):
            break
        await asyncio.sleep(0.08)
    else:
        raise InstantError("Discord did not come to the front.")

    async def back():
        if was_small:
            await tasks.cli("command", "--id", window["id"], "set-minimized")
        if before is not None:
            await tasks.bring_up(before)

    return back


def _is_on(e: dict) -> bool | None:
    """The microphone is muted, or the sound is off, says this button."""
    if e.get("value") in ("on", "off"):
        return e["value"] == "on"
    return bool(re.match(_BACK_ON, player._name(e), _I))


async def _voice(session, b, which: str, want: str) -> str:
    pattern, key = (_MUTE, "control+shift+m") if which == "mic" else (_DEAF, "control+shift+d")
    goal = (want == "off") if which == "mic" else (want == "on")
    say = {("mic", True): "You are muted on Discord.", ("mic", False): "They can hear you again.", ("deaf", True): "You are deafened: you hear nobody, and nobody hears you.", ("deaf", False): "You hear them again."}[which, goal]
    button = _find(await _rows(session, pattern), pattern)
    if button is None:
        raise InstantError("I don't see Discord's button for that.")
    if _is_on(button) == goal:
        return {("mic", True): "You are muted already.", ("mic", False): "Your microphone is on already.", ("deaf", True): "You are deafened already.", ("deaf", False): "The sound is on already."}[which, goal]
    for way in ("key", "button"):  # with its settings open, Discord does not take the key
        if way == "key":
            await player._press(b, key)
        else:
            await player._click(session, b, button)
        for _ in range(8):
            await asyncio.sleep(0.1)
            if (now := _find(await _rows(session, pattern, 0.2), pattern)) is not None:
                button = now
                if _is_on(now) == goal:
                    return say
    raise InstantError("I asked Discord for that, but its button did not change.")


_NEW = r"(?:(?P<n>\d+) (?:unread |new )?(?:mentions?|messages?)(?: non lus?)?|unread(?: messages?)?|messages? non lus?|non[- ]lue?s?)"
_WHAT = r"\s*[(,]\s*\(?(?P<what>(?:direct|group|private) message|message (?:priv[ée]|de groupe)|(?:text|voice|announcements?|stage|forum|rules|media)(?: channel)?|salon [\w' ]+|forum|channel|thread|fil)\b.*$"


def places(rows) -> list[tuple[str, str, bool, str, dict]]:
    """(name, "server" | "voice" | "chat", unread, how many, element): the
    servers, channels and conversations in the lists on the left. Discord
    writes all of it into one name: "non lu, Bob (message privé), En ligne"."""
    found = []
    for e in rows:
        if e.get("role") not in ("link", "text", "treeitem", "tab", "listitem") or not 0 < e.get("w", 0) < 900:
            continue
        name = player._name(e)
        new = re.match(rf"{_NEW}\s*,\s*", name, _I)
        rest = name[new.end() :] if new else name
        what = re.search(_WHAT, rest, _I)
        late = re.search(r"\s*,\s*(?P<n>\d+) (?:unread|new|messages?)(?: messages?)?(?: non lus?)?$", rest, _I)  # a server's place on the rail: "Bob , 2 messages non lus"
        if not (new or what or late) or e["role"] == "text" and not (new or late):
            continue
        bare = re.sub(r"\s*,\s*(?:appel vocal actif|active voice call|voice call.*|en ligne|online|idle|inactif|ne pas d[ée]ranger|do not disturb)$", "", (rest[: what.start()] if what else rest[: late.start()] if late else rest), flags=_I).strip(" ,")
        kind = "voice" if what and re.match(r"voice|stage|salon (?:vocal|de conf)", what["what"], _I) else "chat" if what or late else "server"
        many = (new and new["n"]) or (late and late["n"]) or ""
        if not bare:
            continue
        # A person stands on the rail with the number, and in the list.
        twin = next((i for i, (n, k, *_) in enumerate(found) if n == bare and k == kind), None)
        if twin is None:
            found.append((bare, kind, bool(new or late), many, e))
        else:
            _, _, unread, n, other = found[twin]
            found[twin] = (bare, kind, unread or bool(new or late), n or many, other if other.get("role") == "link" else e)
    return found


async def _news(session, b, act: str) -> str:
    new = [p for p in places(await _rows(session)) if p[2]]
    chats, servers = [p for p in new if p[1] != "server"], [p for p in new if p[1] == "server"]
    if act == "news":
        if not new:
            return "Nothing unread, as far as the list on the left shows."
        called = lambda ps, most: ", ".join(f"{n} ({many})" if many else n for n, _, _, many, _ in ps[:most]) + (f" and {len(ps) - most} more" if len(ps) > most else "")  # noqa: E731
        named = sorted((p for p in servers if p[3]), key=lambda p: -int(p[3]))
        told = [f"Unread: {called(chats, 6)}." if chats else "No unread conversation here.", f"You are mentioned in {called(named, 5)}." if named else "", f"Also new: {called([p for p in servers if not p[3]], 5)}." if len(named) < len(servers) else ""]
        return " ".join(t for t in told if t) + (" Say “next unread” to open the first one." if chats else "")
    if not new:
        return "Nothing unread, as far as the list on the left shows."
    name, _, _, _, e = (chats or servers)[0]
    await _press_place(session, b, e)
    return f"{name}."


async def _press_place(session, b, e: dict) -> None:
    # A server's name starts at the middle of its round picture.
    await player._click(session, b, e, 0.3 if e.get("role") != "text" else 4 / max(8, e["w"]))


def _here(session, rows) -> str:
    """The conversation that is open: "Quiet Corner" of "Quiet Corner - Discord"."""
    title = next((player._name(e) for e in rows if e.get("role") == "window"), "")
    return re.sub(r"^(?:\(\d+\) |• )?(?:Discord \| )?| - Discord$| \| .*$", "", title).lstrip("#@ ").strip()


async def _go(session, b, name: str, how: str) -> str | None:
    """None: Discord shows nothing of that name, the request is about something else."""
    rows = await _rows(session)
    if (here := _here(session, rows)) and misheard.likeness(name, here) >= 0.9 and how != "voice":
        return f"“{here}” is open already."
    ranked = sorted(((misheard.likeness(name, p[0]), -i, p) for i, p in enumerate(places(rows))), key=lambda x: x[:2], reverse=True)
    ranked = [x for x in ranked if (x[2][1] == "voice") >= (how == "voice")] if how == "voice" else ranked
    if ranked and ranked[0][0] >= 0.8:
        found = ranked[0][2]
        if found[1] == "voice" and how != "voice":
            raise Question(f"“{found[0]}” is a voice channel: the others will hear you. Join it? Say yes or no.", [("", f"join the {found[0]} voice channel on Discord")])
        await _press_place(session, b, found[4])
        return f"You are in {found[0]}." if found[1] == "voice" else f"{found[0]}."
    if not how:
        return None
    if how == "voice":
        raise InstantError(f"I see no voice channel called “{name}” here. Open its server first.")
    return await _switcher(session, b, name)


async def _switcher(session, b, name: str) -> str:
    """Discord's own search for a place (Ctrl+K). Return is pressed only when
    its first line is what was asked for."""
    from . import browser

    await player._press(b, "control+k")
    await asyncio.sleep(0.4)
    await browser._write(b, name)
    first = None
    for _ in range(12):
        await asyncio.sleep(0.15)
        lines = [e for e in await _rows(session, seconds=0.2) if e.get("role") in ("option", "listitem", "row") and e.get("dialog")] or [e for e in await _rows(session, seconds=0.2) if e.get("role") == "option"]
        first = min(lines, key=lambda e: e["y"], default=None)
        if first is not None and _alike(name, player._name(first)):
            await player._click(session, b, first, 0.3)
            return f"{name[:1].upper()}{name[1:]}."
    if first is None:
        return f"I typed “{name}” in Discord's search. Say “the first one”, or “press escape”."
    await player._press(b, "escape")
    raise InstantError(f"Discord knows no “{name}”.")


def _alike(name: str, line: str) -> bool:
    words = re.findall(r"\w+", name.casefold())
    return misheard.likeness(name, line) >= 0.8 or bool(words) and re.search(r"\b" + r"\W+".join(map(re.escape, words)) + r"\b", line.casefold()) is not None


_REPLY = r"reply|r[ée]pondre"


async def _reply(session, b, who: str) -> str:
    """The button of the message itself: every message carries its own, unseen
    until the mouse is there."""
    rows = await _rows(session, _REPLY, 1.5)
    buttons = sorted((e for e in rows if e.get("role") == "button" and re.fullmatch(_REPLY, player._name(e), _I)), key=lambda e: e["y"])
    if not buttons:
        raise InstantError("I see no message of somebody else to reply to.")
    if who:
        left = min(e["x"] for e in rows if e.get("role") == "field" and re.match(r"message|envoyer un message", player._name(e), _I)) if any(e.get("role") == "field" and re.match(r"message|envoyer un message", player._name(e), _I) for e in rows) else 0
        names = sorted((e for e in rows if e.get("role") == "button" and left <= e["x"] < left + 160 and e["h"] < 40 and player._name(e)), key=lambda e: e["y"])
        mine = [i for i, e in enumerate(names) if misheard.likeness(who, player._name(e)) >= 0.75]
        if not mine:
            raise InstantError(f"I see no message from {who} here.")
        top, end = names[mine[-1]]["y"] - 40, names[mine[-1] + 1]["y"] - 40 if mine[-1] + 1 < len(names) else 10**6
        buttons = [e for e in buttons if top <= e["y"] < end]
        if not buttons:
            raise InstantError(f"I see {who}'s message, but no button to reply to it.")
    await player._click(session, b, buttons[-1])
    return f"Replying to {player._name(names[mine[-1]]) if who else 'the last message'}. Say what to write."


async def _field(session, pattern: str, seconds: float = 2.0) -> dict | None:
    rows = await _rows(session, pattern, seconds, ("field", "document", "combobox"))
    return _find(rows, pattern, ("field", "document", "combobox"))


_BOX = r"(?:message|envoyer un message|[ée]crire (?:un message|[àa])).*"


def _text_in(e: dict | None) -> str:
    """What the user wrote in a box: not its grey words, nor the unseen signs
    Discord keeps in an empty one."""
    bare = lambda t: re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", str(t or "")).strip()  # noqa: E731
    value = bare(e.get("value")) if e else ""
    return "" if e and value in (bare(player._name(e)), bare(e.get("placeholder"))) else value


async def _in_the_search(session, words: str) -> bool:
    """The words stand in a field to search, and not in the message box: there
    Return would send them."""
    for _ in range(10):
        rows = await _rows(session, seconds=0.2)
        if words in _text_in(_find(rows, _BOX, ("field", "document"))):
            return False
        if any(words in _text_in(e) for e in rows if e.get("role") in ("combobox", "field", "searchfield") and re.match(r"search|recherche", player._name(e) or str(e.get("placeholder") or ""), _I)):
            return True
        await asyncio.sleep(0.1)
    return False


async def _search(session, b, words: str) -> str:
    from . import browser, dialogs

    if _find(await _rows(session), r"(?:search|recherche).*", ("combobox", "field", "searchfield")) is None:
        raise InstantError("I see no search field here. Open a conversation first.")
    await player._press(b, "control+f")
    await asyncio.sleep(0.35)
    await browser._write(b, words)
    if not await _in_the_search(session, words):
        raise InstantError("I wrote the words, but they are not in the search field, so I did not press Enter. Look before you say “send”.")
    await dialogs._enter(b, "a search inside Discord")
    return f"Looking for “{words}” in this conversation."


async def _gif(session, b, words: str) -> str:
    from . import browser

    await player._press(b, "control+g")
    if await _field(session, r"search tenor|(?:search|rechercher?)(?: (?:sur |on |in )?(?:tenor|klipy|gifs?|des gifs?).*)?|search for gifs?") is None:
        raise InstantError("The GIF window did not come up.")
    await browser._write(b, words)
    return f"GIFs of {words}. Pressing one sends it at once: say “show numbers”, then its number."


async def _attach(session, b, file: str) -> str:
    """The file waits in the message box. Discord's own window to choose one
    is used, so the clipboard stays as it is."""
    from . import dialogs

    if dialogs.shown() is None:
        await player._press(b, "control+shift+u")
        for _ in range(40):
            await asyncio.sleep(0.1)
            if dialogs.shown() is not None:
                break
        else:
            raise InstantError("Discord's window to choose a file did not come up.")
        await asyncio.sleep(0.25)
    if not file:
        return "Which file? Say its name, or “the last screenshot”."
    handle, _, folder = dialogs.shown()
    whole = Path(file) if re.match(r"[A-Za-z]:\\", file) else None
    said = await dialogs._choose(session, b, handle, [whole]) if whole is not None and whole.is_file() else await dialogs._file(session, b, handle, folder, file)
    if said is None:
        await player._press(b, "escape")
        raise InstantError(f"I found no file called “{file}”.")
    return f"{said.rstrip('.')} is in your message. It is not sent: say “send it”."


_TRASH = r"remove attachment|(?:supprimer|retirer|enlever) (?:la |cette )?pi[èe]ce jointe"
_SPOILER = r"(?:spoiler|mark as spoiler|unspoiler) ?(?:attachment)?|pi[èe]ce jointe en spoiler|.*\bspoiler\b.*"


async def _detach(session, b) -> str:
    """Only a file that waits in the message box: it has "spoiler" beside its
    trash. A picture that was sent has a trash too, and that one is for good."""

    async def waiting() -> list[dict]:
        rows = await _rows(session, _TRASH, 0.4)
        beside = [e for e in rows if e.get("role") == "button" and re.fullmatch(_SPOILER, player._name(e), _I)]
        return [e for e in rows if e.get("role") == "button" and re.fullmatch(_TRASH, player._name(e), _I) and any(abs(s["y"] - e["y"]) < 12 and 0 < e["x"] - s["x"] < 160 for s in beside)]

    there = await waiting()
    if not there:
        raise InstantError("There is no file waiting in your message.")
    for _ in range(2):
        await player._click(session, b, there[-1])
        for _ in range(8):
            await asyncio.sleep(0.12)
            if len(now := await waiting()) < len(there):
                return "It is out of the message." if not now else f"The last one is out of the message. {len(now)} still there."
        there = now
    raise InstantError("I pressed its trash, but the file is still in your message.")


async def _open_settings(session, b, page: str) -> str:
    await player._press(b, "control+,")
    first = r"my account|mon compte|account|compte|account info|infos du compte|notifications"
    roles = ("link", "tab", "button", "row", "listitem", "treeitem", "menuitem")
    item = _find(await _rows(session, first, 3.0, roles), first, roles)
    if item is None:
        raise InstantError("Discord's settings did not open.")
    if not page:
        return "Discord's settings. Escape closes them."
    pattern = next(p for _, p, name in _PAGES if name == page)
    for _ in range(14):  # the list is longer than the window
        if (found := _find(await _still(session), pattern, roles)) is not None:
            await player._click(session, b, found)
            return f"The settings for {page}."
        await b.raw([f"scroll {int(item['x'] + item['w'] / 2)} {int(item['y'] + item['h'] / 2)} 0 160"])
        await asyncio.sleep(0.25)
    raise InstantError(f"The settings are open, but I don't see “{page}” there.")


async def _still(session) -> list[dict]:
    """The window once nothing moves in it any more: the settings slide in,
    and a click goes where a line was a moment ago."""
    before = None
    rows: list[dict] = []
    for _ in range(8):
        rows = await _rows(session, seconds=0.2)
        now = [(player._name(e), e["x"], e["y"]) for e in rows]
        if now == before:
            break
        before = now
        await asyncio.sleep(0.12)
    return rows


async def _edit(session, b) -> str:
    box = await _field(session, _BOX)
    if box is None:
        raise InstantError("I don't see the message box.")
    if _text_in(box):
        raise InstantError("There is a text in the message box. Send it or delete it first.")
    await player._click(session, b, box, 0.4)
    await player._press(b, "up")
    await asyncio.sleep(0.4)
    return "Your last message is open. Say what to change, then “send it”, or “press escape” to leave it as it was."


async def _button(session, b, pattern: str, said: str, none: str, goes: bool = False) -> str:
    """`goes`: the button is another one, or gone, once it has worked."""
    item = _find(await _rows(session, pattern, 0.5), pattern)
    if item is None:
        raise InstantError(none)
    await player._click(session, b, item)
    for _ in range(16 if goes else 0):
        await asyncio.sleep(0.12)
        if _find(await _rows(session, seconds=0.2), pattern) is None:
            return said
    if goes:
        raise InstantError("I pressed the button, but Discord did not change. Look at it before you go on.")
    return said


_CALL = {"voice": r"start (?:a )?voice call|d[ée]marrer un appel vocal", "video": r"start (?:a )?video call|d[ée]marrer un appel vid[ée]o"}


async def _call(session, b, kind: str, sure: str = "") -> str:
    rows = await _rows(session, _CALL[kind], 1.0)
    if _find(rows, _CALL[kind]) is None:
        raise InstantError("I see no button to call here. Open the conversation first.")
    if sure != "sure":
        raise Question(f"Call “{_here(session, rows)}” now? It rings for them. Say yes or no.", [("", f"start a {kind} call on Discord, yes")])
    return await _button(session, b, _CALL[kind], "Calling.", "The button is gone.")


async def _join_voice(session, b) -> str:
    there = [p for p in places(await _rows(session)) if p[1] == "voice"]
    if not there:
        raise InstantError("I see no voice channel here. Open its server first.")

    if len(there) == 1:
        await _press_place(session, b, there[0][4])
        return f"You are in {there[0][0]}."
    raise Question(f"Which one? {' '.join(f'{i}. {p[0]}.' for i, p in enumerate(there[:6], 1))}", [(p[0], f"join the {p[0]} voice channel on Discord") for p in there[:6]])


async def _members(session, b, want: str) -> str:
    shows = r"(?:show|afficher) (?:the |la )?(?:member list|liste des membres)|afficher les membres"
    hides = r"(?:hide|masquer|cacher) (?:the |la )?(?:member list|liste des membres)|masquer les membres"
    rows = await _rows(session, f"{shows}|{hides}", 1.0)
    if _find(rows, hides if want == "show" else shows):
        return "The members are shown on the right." if want == "show" else "The members are hidden already."
    await player._press(b, "control+u")
    return "The members." if want == "show" else ""


async def run(session, b, intent: Intent) -> str | None:
    act, *more = intent.keys
    back = await _there(session, b)
    try:
        if act in ("mic", "deaf"):
            return await _voice(session, b, act, *more)
        if act == "state":
            rows = await _rows(session, _MUTE)
            mic, deaf = _find(rows, _MUTE), _find(rows, _DEAF)
            if mic is None:
                raise InstantError("I don't see Discord's microphone button.")
            return "You are deafened: you hear nobody, and nobody hears you." if deaf is not None and _is_on(deaf) else "You are muted on Discord." if _is_on(mic) else "Your microphone is on: they can hear you when you are in a call."
        if act == "news":
            return await _news(session, b, act)
        if act == "hang up":
            return await _button(session, b, r"disconnect|leave call|hang up|se d[ée]connecter|(?:se )?d[ée]connecter|quitter l'appel|raccrocher", "You left the call.", "You are in no call.", True)
        back = None  # what is opened now is to be looked at
        if act == "next unread":
            return await _news(session, b, act)
        if act == "search":
            return await _search(session, b, *more)
        if act == "gif":
            return await _gif(session, b, *more)
        if act == "attach":
            return await _attach(session, b, *more)
        if act == "upload":
            return await _attach(session, b, "")
        if act == "detach":
            return await _detach(session, b)
        if act == "settings":
            return await _open_settings(session, b, *more)
        if act == "edit last":
            return await _edit(session, b)
        if act == "go":
            return await _go(session, b, *more)
        if act == "reply":
            return await _reply(session, b, *more)
        if act == "voice":
            return await _join_voice(session, b)
        if act == "call":
            return await _call(session, b, *more)
        if act == "screen":
            return await _button(session, b, r"share (?:your )?screen|(?:partager|diffuser) (?:ton |votre |l'|mon )?[ée]cran|partage d'[ée]cran", "Choose what they may see.", "Join a call or a voice channel first.")
        if act == "stop screen":
            return await _button(session, b, r"stop (?:streaming|sharing(?: your screen)?)|arr[êe]ter (?:le (?:partage|stream)|de (?:streamer|partager).*|la diffusion)", "They no longer see your screen.", "Your screen is not shared, as far as I see.", True)
        if act == "camera":
            on = r"turn on camera|activer (?:la |ta )?cam[ée]ra"
            off = r"turn off camera|d[ée]sactiver (?:la |ta )?cam[ée]ra"
            return await _button(session, b, on if more[0] == "on" else off, "Your camera is on." if more[0] == "on" else "Your camera is off.", "I don't see that button. Join a call first." if more[0] == "on" else "Your camera is not on, as far as I see.", True)
        if act == "call with":
            name, kind = more
            if (went := await _go(session, b, name, "sure")) is None:
                raise InstantError(f"I don't find {name} in Discord.")
            if isinstance(went, str) and re.match(r"I ", went):
                return went
            await asyncio.sleep(0.6)
            return await _call(session, b, kind)  # asks first: it rings for them
        if act == "no delete":
            raise InstantError("A message that is sent cannot be brought back, so I leave deleting to you: point at it, press the three dots, then Delete. Or say “edit my last message” to change it.")
        if act == "no status":
            raise InstantError("I can't change your status yet. Click on your name at the bottom left: it is in that menu.")
        if act == "channel":
            await player._press(b, f"option+{more[0]}")
            return ""
        if act == "server":
            await player._press(b, f"control+option+{more[0]}")
            return ""
        if act == "members":
            return await _members(session, b, *more)
        if act == "answer":
            return await _button(session, b, r"(?:accept|join|answer)(?: (?:the )?(?:voice |video )?call)?|accepter(?: l'appel)?|rejoindre l'appel|r[ée]pondre", "You are in the call.", "Nobody is calling, as far as I see.")
        if act == "refuse":
            return await _button(session, b, r"(?:decline|dismiss|ignore|reject)(?: (?:the )?call)?|refuser(?: l'appel)?|ignorer|rejeter", "Refused.", "Nobody is calling, as far as I see.")
        key, said = {
            "pins": ("control+p", "The pinned messages."),
            "inbox": ("control+i", "Your inbox."),
            "oldest unread": ("shift+pageup", "The first message you have not read."),
            "newest": ("escape", "The newest message."),
            "read": ("escape", "Marked as read."),
            "read all": ("shift+escape", "The whole server is marked as read."),
            "emoji": ("control+e", "The emojis. Say “show numbers” to choose one."),
        }[act]
        await player._press(b, key)
        return said
    finally:
        if back is not None:
            await back()
