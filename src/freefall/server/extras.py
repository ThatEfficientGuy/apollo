"""Everyday things an assistant is expected to know how to do, that need no
look at the screen and no model: notes and lists, a reminder at an hour, a
stopwatch, a new folder, the brightness, two windows side by side, "do that
again". Each one has an exact meaning; anything else goes on as before.

What cannot be taken back (emptying the bin, sleep, logging out, clearing a
list) is asked in words first."""

from __future__ import annotations

import asyncio
import ctypes
import json
import os
import random
import re
import socket
import subprocess
import sys
import time
from collections import Counter, deque
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from ..instant import InstantError, Intent
from .questions import Question

_MY = r"(?:the |my |a |an |our |le |la |les |mes |ma |mon |l')?"
_LIST = rf"{_MY}(?P<list>(?:[\w-]+ ){{0,2}}list|notes?|liste(?: de| des| d')? ?[\w-]*)"
_SOON = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
         "lundi": 0, "mardi": 1, "mercredi": 2, "jeudi": 3, "vendredi": 4, "samedi": 5, "dimanche": 6}  # fmt: skip
_DAY = rf"(?:(?:on |this |next |ce )?(?P<day>today|tonight|tomorrow(?: morning| evening| night| afternoon)?|this (?:evening|afternoon|morning)|demain(?: matin| soir)?|ce soir|{'|'.join(_SOON)}))"
_HOUR = (
    r"(?:(?P<at>at|for|à|a|pour|around|vers) )?(?:(?P<named>noon|midnight|midi|minuit)"
    r"|(?P<h>\d{1,2})(?: ?[:h.] ?(?P<m>[0-5]\d)| (?P<m2>[0-5]\d)(?= ?(?:am|pm|a\.m|p\.m)))?(?P<clock> ?(?:h|heures?|o'clock)\b)?(?: ?(?P<half>am|pm|a\.m|p\.m)\.?)?)"
)
_WHEN = rf"(?:{_DAY} ?)?(?:{_HOUR})?(?: ?{_DAY.replace('<day>', '<day2>')})?"
_REMIND = (
    re.compile(rf"(?:remind me|rappelle[- ]moi) {_WHEN}"),  # "at 7:30 am" was 19:30, to say "am"
    re.compile(rf"(?:remind me|tell me|rappelle[- ]moi) {_WHEN} (?:to |that |about |of |de |d'|que )?(?P<what>.{{2,120}})"),
    re.compile(rf"(?:remind me|rappelle[- ]moi) (?:to |that |about |de |d'|que )(?P<what>.{{2,120}}?) {_WHEN}"),
    re.compile(rf"(?:(?:set|put|create|make|mets) )?(?:an? |the |my |une? )?(?:alarm|reminder|alarme|r[ée]veil|rappel) {_WHEN}(?: (?:to|for|about|pour) (?P<what>.{{2,120}}))?"),
    re.compile(rf"(?:wake me(?: up)?|r[ée]veille[- ]moi) {_WHEN}"),
)
_FOLDERS = {
    "desktop": "Desktop", "bureau": "Desktop", "documents": "Personal", "document": "Personal", "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "download": "{374DE290-123F-4565-9164-39C4925E467B}", "téléchargements": "{374DE290-123F-4565-9164-39C4925E467B}", "pictures": "My Pictures", "photos": "My Pictures",
    "images": "My Pictures", "music": "My Music", "musique": "My Music", "videos": "My Video", "vidéos": "My Video",
}  # fmt: skip
_PLACE = r"(?:the |my |mes |mon |le |les )?(?P<where>" + "|".join(sorted(_FOLDERS, key=len, reverse=True)) + r")(?: folder)?"
_NAMED = r"(?:(?:called|named|with the name|nomm[ée]|appel[ée]) (?P<name>.{1,60}?))"
_PC = r"(?:the |my |this |le |la |mon |l')?(?:computer|pc|machine|laptop|ordinateur|ordi)"
_BRIGHT = r"(?:the |my |la )?(?:(?:screen|monitor|display)(?:'s)? )?(?:brightness|luminosit[ée])(?: (?:of|de) (?:the |my |l')?(?:screen|monitor|[ée]cran))?"
_SCREEN = r"(?:the |my |l')(?:screen|monitor|display|[ée]cran)"
_MORE = r"(?: a (?:little |lot )?(?:bit )?| a lot| much| un peu)?"

# (keys, field: only while a text is being written, what is said)
_PRESSES = (
    ("win+v", "", r"(?:open |show(?: me)? )?(?:the |my )?clipboard(?: history)?|(?:ouvre |montre |affiche )?(?:l')?historique du presse[- ]papiers?"),
    ("control+shift+v", "text", r"paste (?:it |this |that )?(?:without (?:the )?(?:formatting|format|style)|as (?:plain )?text)|colle (?:ça )?sans (?:la )?mise en forme"),
    ("win+.", "", r"(?:open |show(?: me)? )?(?:the |an? )?emojis?(?: panel| picker| keyboard| menu| list)?|(?:ouvre |montre )?les [ée]mojis?"),
    ("win+shift+s", "", r"(?:take |make )?(?:a )?(?:screen ?shot|picture|capture) of (?:a |one )?(?:part|area|piece|section|region|bit)(?: of (?:the|my) screen)?|capture (?:a |one )?(?:part|area) of (?:the|my) screen"),
    ("win", "", r"(?:open|show(?: me)?|press) (?:the )?(?:windows |start )(?:menu|button|key)|ouvre le menu d[ée]marrer"),
    ("win+p", "", r"(?:duplicate|extend|project|mirror) (?:the |my )?(?:screens?|displays?|monitors?)"),
    ("win+a", "", r"(?:open |show(?: me)? )?(?:the |my )?(?:quick settings|action cent(?:er|re)|notifications?(?: panel| cent(?:er|re))?)"),
    ("option+tab", "", r"(?:switch|go|change|go back|switch back) to the (?:other|last|previous) (?:window|app|program)|switch (?:windows?|apps?)|change (?:windows?|de fen[êe]tre)|(?:previous|last) window"),
    ("control+b", "text", r"(?:make|put|turn) (?:it|this|that|the (?:text|selection|title|word)) (?:in )?bold|bold(?: (?:it|this|that))?|mets (?:ça |le texte )?en gras"),
    ("control+i", "text", r"(?:make|put|turn) (?:it|this|that|the (?:text|selection|title|word)) (?:in )?italics?|italics?|mets (?:ça |le texte )?en italique"),
    ("control+u", "text", r"underline(?: (?:it|this|that|the (?:text|selection|title|word)))?|souligne (?:ça|le texte)"),
    ("f11", "other", r"(?:go (?:in |to )?|make (?:it|this|the (?:window|app)) |(?:put|set|get|have) (?:it|this|that|(?:the|this|my) (?:window|app|program))(?: (?:in|on|to|into))? )?(?:the )?full ?screen(?: mode)?|(?:mets (?:ça )?en )?plein [ée]cran"),
)  # fmt: skip
_AGAIN = re.compile(
    r"(?:(?:please )?(?:do|try|run) (?:that|it|this|the same(?: thing)?)(?: again| once more| one more time)|(?:do|try) (?:again|the same thing(?: again)?)|same (?:thing )?again|repeat (?:that|the last (?:request|command))|one more time|once more"
    r"|(?:refais|recommence)(?:[- ]le| ça| la m[êe]me chose)?|encore une fois)"
)
_CHATS = re.compile(r"discord|whatsapp|telegram|messenger|slack|teams|signal|chatgpt|claude", re.I)
_BEFORE = re.compile(r"what (?:did i (?:just )?(?:ask|say|tell)(?: (?:you|to you))?(?: (?:before|last|earlier|just now|to do))*|(?:was|were) my last (?:requests?|commands?))|qu'est[- ]ce que je t'ai demand[ée].*")

# What the user asked last. Of the brain, not of a session: the app ends its
# session after each typed request. In memory only, and never written down.
asked: deque[tuple[float, str]] = deque(maxlen=6)
_watch: list[float] = []  # when the stopwatch started


def remember(text: str) -> None:
    if text.strip() and not _AGAIN.fullmatch(_low(text)) and not _BEFORE.fullmatch(_low(text)):
        asked.append((time.monotonic(), text.strip()))


def again(text: str) -> str | None:
    """The request "do that again" stands for: the last one, for 10 minutes."""
    if not _AGAIN.fullmatch(_low(text)) or not asked or time.monotonic() - asked[-1][0] > 600:
        return None
    return asked[-1][1]


def _low(text: str) -> str:
    return " ".join(text.lower().replace("’", "'").replace(",", " ").rstrip(" .!?").split())


# ------------------------------------------------------------------- hours


def moment(found: dict, now: datetime, early: bool = False) -> datetime | None:
    """"Tomorrow at 9", "at 5 pm", "monday": the next time it is that.
    `early`: to wake up, so in the morning."""
    day, half = (found.get("day") or found.get("day2") or ""), (found.get("half") or "").replace(".", "")
    evening = bool(re.search(r"tonight|evening|night|soir", day))
    if named := found.get("named"):
        hour, minute = (12, 0) if named in ("noon", "midi") else (0, 0)
    elif found.get("h"):
        hour, minute = int(found["h"]), int(found.get("m") or found.get("m2") or 0)
        if half and not 1 <= hour <= 12:
            return None
        if half:
            hour = hour % 12 + (12 if half == "pm" else 0)
        elif (evening or "afternoon" in day) and 1 <= hour < 12:
            hour += 12
        elif 1 <= hour < 7 and not early and not re.search("morning|matin", day) and not (found.get("clock") or "").strip().startswith("h"):
            hour += 12  # nobody calls their mother at 5 in the morning
    else:
        if day in ("today", "aujourd'hui"):
            return None
        hour, minute = (19 if evening else 14 if "afternoon" in day else 9), 0
    if hour > 23:
        return None
    at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if day.startswith(("tomorrow", "demain")):
        return at + timedelta(days=1)
    if day in _SOON:
        ahead = (_SOON[day] - now.weekday()) % 7
        at += timedelta(days=ahead)
        return at if at > now else at + timedelta(days=7)
    if at > now:
        return at
    if day:
        return None  # "today at 9", and it is ten
    # "At 5", said at three in the afternoon: at five in the afternoon.
    if not half and not early and not found.get("named") and 1 <= hour < 12 and (later := at + timedelta(hours=12)) > now:
        return later
    return at + timedelta(days=1)


def spoken(at: datetime, now: datetime) -> str:
    day = (at.date() - now.date()).days
    return ("today" if day == 0 else "tomorrow" if day == 1 else f"on {at:%A}" if day < 7 else f"on {at:%B} {at.day}") + f" at {at:%H:%M}"


# ------------------------------------------------------------------ reading


def _pc(name: str, *args: str) -> Intent:
    return Intent("pc", text="extra", keys=(name, *args))


def match(text: str, app: str | None = None, field: bool = False) -> Intent | None:
    """`text` in the user's own letters; `app` is the program in front."""
    from .everyday import _TERMINALS, plain

    if len(text) > 240 or "\n" in text:
        return None
    own = plain(text).replace("“", '"').replace("”", '"').strip(' "')
    said = _low(own)
    if not said:
        return None
    for keys, where, pattern in _PRESSES:
        if re.fullmatch(pattern, said):
            from .. import instant

            if (where == "text" and (not field or _TERMINALS.search(app or ""))) or (where == "other" and (app is None or instant.is_browser(app))):
                break
            if keys == "f11":
                # The window fills the screen. F11 did nothing in Discord.
                return Intent("control", text="window maximize")
            return Intent("press", keys=tuple(keys.split("+")))
    if field and (m := re.fullmatch(r"(?:type|write|put|add|insert|[ée]cris|mets) (?:down )?(?:today's |the (?:current )?|la |l')(date|time|heure|day)(?: (?:here|of today|today|du jour|d'aujourd'hui))?", said)):
        now = datetime.now()
        return Intent("type", text=f"{now:%H:%M}" if m[1] in ("time", "heure") else f"{now:%A}" if m[1] == "day" else f"{now:%B} {now.day}, {now.year}")
    if field and app and _CHATS.search(app) and re.fullmatch(r"(?:okay )?(?:send|post)(?: (?:it|this|that|(?:the|my|this) message))?|envoie(?:[- ](?:le|la|ça))?|envoie (?:le|mon) message", said):
        return Intent("press", keys=("return",))  # the safety check asks first
    from . import comfort, files, spaces

    if (found := spaces.match(text)) is not None:
        return found
    return _notes(own, said) or _reminders(said) or files.match(own, app) or _files(own, said, app) or comfort.match(said) or _computer(said) or _small(said)


def _notes(own: str, said: str) -> Intent | None:
    def add(pattern: str) -> re.Match | None:
        return re.fullmatch(pattern, own.rstrip(" .!?") if own.count(".") < 2 else own, re.I)

    if m := add(r"(?:take|make|write|leave|save|prends|[ée]cris|fais)(?: down)?(?: me)? (?:a |an |une )?(?:quick |new |short )?note(?::| that| saying| to| de| que|,| -)? ?:? ?(?P<what>.{2,200})"):
        if not re.match(r"(?:in|on|about|for|dans|sur|pad)\b", m["what"], re.I):  # "write a note in Discord"
            return _pc("note", "notes", m["what"])
    if m := add(r"(?:note(?: down)?|write down|jot down|note[- ]moi) (?:that |que |: ?)(?P<what>.{2,200})"):
        return _pc("note", "notes", m["what"])
    if (m := add(rf"(?:add|put|write|ajoute|mets) (?P<what>.{{1,160}}?) (?:to|on|in|onto|[àa]|sur|dans) {_LIST}")) and not re.match(r"(?:it|this|that|ça)$", m["what"], re.I):
        return _pc("note", _list(m["list"]), m["what"]) if _list(m["list"]) else None
    if m := re.fullmatch(rf"(?:what(?:'s| is| are)(?: (?:on|in))?|read(?: me)?|show me|tell me|check|lis(?:[- ]moi)?|qu'est[- ]ce qu'il y a (?:sur|dans)) {_LIST}", said):
        return _pc("notes", _list(m["list"])) if _list(m["list"]) else None
    if (m := re.fullmatch(rf"(?:open|ouvre) {_LIST}", said)) and _list(m["list"]):
        return _pc("open notes", _list(m["list"]))
    if (m := re.fullmatch(rf"(?:clear|empty|delete|erase|vide|efface) (?:all )?(?:of )?{_LIST}", said)) and _list(m["list"]):
        return _pc("clear notes", _list(m["list"]))
    if (m := add(rf"(?:remove|delete|take|cross|erase|enl[èe]ve|retire|supprime) (?P<what>.{{1,120}}?) (?:from|off|out of|de) {_LIST}")) and _list(m["list"]):
        return _pc("unnote", _list(m["list"]), m["what"])
    if re.fullmatch(r"(?:delete|remove|erase|forget|supprime|efface) (?:the |my |la |ma )?last note", said):
        return _pc("unnote", "notes", "")
    return None


def _list(name: str) -> str | None:
    """A list people keep; "the list" of a page is not one."""
    name = " ".join(name.lower().split())
    if name in ("note", "notes"):
        return "notes"
    name = re.sub(r"^liste(?: de| des| d')? ?", "", name) + " list" if name.startswith("liste") else name
    return name if re.fullmatch(r"(?:shopping|grocery|groceries|to[- ]?do|task|wish|packing|reading|watch|movie|gift|courses|t[âa]ches|cadeaux) list", name) else None


def _reminders(said: str) -> Intent | None:
    for pattern in _REMIND:
        if m := pattern.fullmatch(said):
            found = m.groupdict()
            # "Remind me to buy 2": a number alone is no hour.
            if not any(found.get(k) for k in ("named", "day", "day2")) and not (found.get("h") and any(found.get(k) for k in ("at", "m", "clock", "half"))):
                continue
            if at := moment(found, datetime.now(), bool(re.match(r"wake|r[ée]veille|.{0,12}(?:alarm|r[ée]veil)", said))):
                return _pc("remind", at.isoformat(), found.get("what") or "")
    if re.fullmatch(r"(?:remind me|rappelle[- ]moi) (?:to |that |about |de |d'|que ).{2,120}", said):
        return Intent("answered", text="When? Say for example “remind me tomorrow at 9 to call”, or “in 10 minutes”.")
    if re.fullmatch(r"(?:start|launch|begin|lance|d[ée]marre)(?: a| the| my| un| le)? (?:stop ?watch|chronom[èe]tre|chrono)|(?:start )?tim(?:e|ing) me", said):
        return _pc("stopwatch", "start")
    if re.fullmatch(r"(?:stop|end|arr[êe]te)(?: the| my| le)? (?:stop ?watch|chronom[èe]tre|chrono)|stop timing(?: me)?", said):
        return _pc("stopwatch", "stop")
    if re.fullmatch(r"(?:(?:check|show me|what's on|what does) )(?:the |my )?stop ?watch(?: say)?|how long (?:has it been|is the stop ?watch(?: at)?)", said):
        return _pc("stopwatch", "look")
    return None


def _files(own: str, said: str, app: str | None) -> Intent | None:
    own = own.rstrip(" .!?")
    make = r"(?:(?:create|make|add|cr[ée]e|fais)(?: me)? (?:a |an |un )?(?:new |nouveau )?|(?:a |un )?(?:new|nouveau) )(?:folder|directory|dossier)"
    m = re.fullmatch(rf"{make} {_NAMED}(?: (?:on|in|inside|sur|dans) {_PLACE})?", own, re.I) or re.fullmatch(rf"{make} (?:on|in|inside|sur|dans) {_PLACE} {_NAMED}", own, re.I)
    in_a_folder = bool(re.search(r"explorer", app or "", re.I))
    if m is None and in_a_folder:
        m = re.fullmatch(rf"{make} (?P<name>(?!(?:here|ici|on|in|inside|sur|dans|for|with|and|then|et)\b)[\w'-]+(?: [\w'-]+){{0,3}})(?P<where>)", own, re.I)  # "new folder Trips"
    if m and not re.search(r"\b(?:and|then|et|puis)\b", m["name"], re.I):
        name = re.sub(r" (?:here|in here|right here|ici)$", "", m["name"].strip("\"' "), flags=re.I)
        return _pc("new folder", name, (m["where"] or ("here" if in_a_folder else "desktop")).lower())
    if m := re.fullmatch(rf"(?:show me|open|montre[- ]moi) (?:my |mes ){_PLACE}", said):
        return _pc("folder", m["where"])
    if re.fullmatch(rf"{make.lower()}(?: here| ici)?", said):
        # In a folder, there; elsewhere on the desktop.
        return Intent("press", keys=("control", "shift", "n")) if in_a_folder else _pc("new folder", "New folder", "desktop")
    if m := re.fullmatch(rf"(?:open|show me|go to|ouvre|montre[- ]moi) (?:(?:the |my )?folder (?:where|with|that has|containing) (?:are |i (?:keep|have|put|save) )?{_PLACE}(?: (?:are|is|go))?(?: (?:in(?: it)?|stored|saved))?|(?:the )?(?:folder )?where {_PLACE.replace('?P<where>', '?P<other>')} are(?: (?:stored|saved))?)", said):
        return _pc("folder", m["where"] or m["other"])
    if re.match(r"(?:search|look) (?!for )(?:in |on |through )?(?:the |my |this )?(?:computer|pc|files|documents) for ", said):
        name = re.sub(r"^.*? for (?:the |my |a |files? (?:called |named )?)?", "", said, count=1)
        return _pc("find file", name) if 2 <= len(name) <= 60 else None
    if m := re.fullmatch(r"(?:find|search(?: for)?|look for|where is|where's|locate|cherche|trouve|o[ùu] est)(?: me)? (?:the |my |a |le |mon |ma |la )?(?:files? |document |fichier )?(?:called |named )?(?P<name>[\w][\w .'-]{0,60}?\.(?:docx?|xlsx?|pptx?|pdf|txt|png|jpe?g|gif|mp[34]|zip|csv|blend|psd|py|wav))(?: .{0,30}(?:computer|pc|ordinateur|files|documents))?", said) or re.fullmatch(
        r"(?:search|look (?:in|on|through)|cherche (?:dans|sur)) (?:the |my |this |mon |mes |l')?(?:computer|pc|files|documents|ordinateur|fichiers) (?:for|pour)? ?(?:the |my |a |files? (?:called |named )?)?(?P<name>[\w][\w .'-]{1,60})", said
    ) or re.fullmatch(r"(?:find|search(?: for)?|look for|locate|cherche|trouve) (?:the |my |a |le |mon |un )?(?:files?|documents?|fichiers?) (?:called |named |nomm[ée] )?(?P<name>[\w][\w .'-]{1,60}?)(?: (?:on|in|sur|dans) (?:the |my |this |mon |l')?(?:computer|pc|files|ordinateur))?", said):
        return _pc("find file", m["name"])
    if re.fullmatch(r"(?:open|show me|ouvre) (?:the |my |le )?(?:last|latest|most recent|dernier) (?:file|document|fichier)(?: (?:that )?(?:i|we) (?:was|were|have been|used|opened|worked|edited)(?: (?:working|on|with|editing))*)?", said):
        return _pc("last file")
    if re.fullmatch(r"(?:empty|clear|clean(?: out)?|vide)(?: out)? (?:the |my |la )?(?:recycle bin|recycling bin|trash|bin|trash can|corbeille)", said):
        return _pc("empty bin")
    return None


def _computer(said: str) -> Intent | None:
    if re.fullmatch(rf"(?:put|send) {_PC} (?:to|in|into) (?:sleep|stand ?by)(?: mode)?|(?:make )?{_PC} (?:go to )?sleep|sleep {_PC}|suspend {_PC}|mets {_PC} en veille", said):
        return _pc("sleep")
    if re.fullmatch(r"(?:log|sign) (?:me )?(?:out|off)(?: of)?(?: (?:the |my )?(?:computer|pc|windows|session))|(?:ferme|d[ée]connecte) (?:ma|la) session", said):
        return _pc("log off")
    if m := re.fullmatch(rf"(?:set|put|turn|change|bring|mets|r[èe]gle) {_BRIGHT} (?:down |up )?(?:to|at|[àa]) (?P<n>\d{{1,3}})(?: ?%| percent| pour ?cent)?|{_BRIGHT} (?:to |at )?(?P<n2>\d{{1,3}})(?: ?%| percent)?", said):
        n = int(m["n"] or m["n2"])
        return _pc("brightness", str(n)) if n <= 100 else None
    if re.fullmatch(rf"(?:increase|raise|turn up|up|augmente|monte) {_BRIGHT}{_MORE}|turn {_BRIGHT} up{_MORE}|make {_SCREEN}{_MORE} ?brighter|(?:the |my )?screen is too dark|brighter", said):
        return _pc("brightness", "+20")
    if re.fullmatch(rf"(?:decrease|lower|reduce|turn down|dim|baisse|diminue) (?:{_BRIGHT}|{_SCREEN}){_MORE}|turn {_BRIGHT} down{_MORE}|make {_SCREEN}{_MORE} ?(?:darker|dimmer|less bright)|(?:the |my )?screen is too bright|dimmer", said):
        return _pc("brightness", "-20")
    if re.fullmatch(rf"what(?:'s| is) (?:using|taking|eating|hogging)(?: up)?(?: (?:all|so much|most))?(?: of)? (?:the |my )?(?:memory|ram|cpu|processor)|which (?:apps?|programs?) (?:is|are|uses?) (?:using )?(?:the )?(?:most|more) (?:memory|ram)|why is {_PC} (?:so |this |being )?slow(?: today| right now)?|{_PC} is (?:so |very |really |too )?slow|pourquoi (?:est[- ]ce que )?{_PC} (?:est|rame).*", said):
        return _pc("busy")
    if re.fullmatch(r"what(?:'s| is) my (?:local )?ip(?: address)?|(?:quelle est|c'est quoi) mon (?:adresse )?ip", said):
        return _pc("ip")
    if re.fullmatch(r"(?:is|check if) (?:my |the )?(?:internet|wi-?fi|connection|network)(?: connection)? (?:is )?(?:working|on|up|down|ok|okay|connected)|am i (?:online|connected(?: to (?:the )?(?:internet|wi-?fi))?)|(?:check|test) (?:my |the )?(?:internet|connection)(?: connection)?|(?:est[- ]ce qu'?(?:e )?)?internet (?:marche|fonctionne)", said):
        return _pc("online")
    if re.fullmatch(r"(?:change|set|pick|choose) (?:my |the |a new )?(?:desktop )?(?:wallpaper|background)(?: picture| image)?|change (?:mon|le) fond d'[ée]cran", said):
        return Intent("pc", text="settings", keys=("personalization-background",))
    if re.fullmatch(r"(?:connect|pair) (?:my |a |the )?(?:bluetooth )?(?:headphones?|earphones?|earbuds|air ?pods|headset|speaker|controller|mouse|keyboard|bluetooth device|device)|connecte (?:mon|mes) (?:casque|[ée]couteurs)", said):
        return Intent("pc", text="settings", keys=("bluetooth",))
    if m := re.fullmatch(r"(?:turn on|start|enable|open|launch|show)(?: the)? (magnifier|narrator|on[- ]screen keyboard|screen reader)", said):
        return _pc("tool", {"screen reader": "narrator"}.get(m[1], m[1].replace("-", " ")))
    if m := re.fullmatch(r"(?:put|place|show|open|arrange|tile|mets|snap)(?: me)? (?P<a>.{2,40}?) (?:and|et|with|next to|beside|[àa] c[ôo]t[ée] de) (?P<b>.{2,40}?)(?: (?P<side>side by side|next to each other|beside each other|on the same screen|c[ôo]te [àa] c[ôo]te))?", said):
        if m["side"] or re.search(r" (?:next to|beside|[àa] c[ôo]t[ée] de) ", said):
            strip = lambda s: re.sub(r"^(?:the|my|le|la) ", "", s)  # noqa: E731
            return _pc("side by side", strip(m["a"]), strip(m["b"]))
    return None


def _small(said: str) -> Intent | None:
    if re.fullmatch(r"(?:flip|toss|throw)(?: me)? (?:a |the )?coin|heads or tails|(?:pile ou face|lance une pi[èe]ce)", said):
        return _pc("coin")
    if m := re.fullmatch(r"(?:roll|throw)(?: me)? (?:a |the |one |(?P<n>two|2|three|3) )?(?:die|dice)|lance (?:un|le) d[ée]", said):
        return _pc("dice", {"two": "2", "three": "3"}.get(m["n"] or "", m["n"] or "1"))
    if m := re.fullmatch(r"(?:pick|choose|give me|say|choisis|donne[- ]moi)(?: a| any| un)?(?: random)? (?:number|nombre|chiffre)(?: at random)?(?: (?:between|from|entre) (?P<a>\d{1,9}) (?:and|to|et) (?P<b>\d{1,9}))?", said):
        return _pc("number", m["a"] or "1", m["b"] or "100")
    if (m := re.fullmatch(r"(?:pick|choose|choisis) (?:one: ?|between )?(?P<all>.{2,80}? (?:or|ou) .{2,40})", said)) and not re.search(r"\b(?:this|that|these|here|button|option)\b", said):
        return _pc("choose", m["all"])
    if _BEFORE.fullmatch(said):
        return _pc("before")
    if re.fullmatch(r"good (?:morning|afternoon|evening|night)(?: (?:freefall|apollo))?|(?:bonne (?:nuit|journ[ée]e|soir[ée]e)|bonsoir)(?: (?:freefall|apollo))?", said):
        return _pc("greet", said)
    if re.fullmatch(r"(?:be|stay|keep) quiet|shut up|sh+|hush|tais[- ]toi|chut", said):
        return Intent("answered", text="Okay.")
    if re.fullmatch(r"(?:speak|talk|answer|reply)(?: to me)?(?: in)? (?:french|english|spanish|german|italian)|parle(?:[- ]moi)?(?: en)? (?:fran[çc]ais|anglais)", said):
        return Intent("chat", text=said)
    if re.fullmatch(r"(?:define|what does) (?!this|that|it\b)[\w' -]{3,40}?(?: mean)?|(?:what's|what is) the (?:meaning|definition) of [\w' -]{3,40}", said) and not re.search(r"\b(?:screen|say|page|button|here)\b", said):
        return Intent("chat", text=said)
    from . import misheard

    if len(said) > 3 and (known := misheard.app_called(said)):  # "Notepad", and nothing else
        return Intent("open", text=known)
    return None


# ------------------------------------------------------------------- doing


def _known(name: str) -> Path:
    """One of the user's own folders, where Windows says it is."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                path = Path(os.path.expandvars(winreg.QueryValueEx(k, _FOLDERS[name])[0]))
                if path.is_dir():
                    return path
        except OSError:
            pass
    plain = {"Personal": "Documents", "My Pictures": "Pictures", "My Music": "Music", "My Video": "Videos", "Desktop": "Desktop"}
    return Path.home() / plain.get(_FOLDERS[name], "Downloads")


def _note_file(name: str) -> Path:
    docs = _known("documents")
    old, new = docs / "Freefall", docs / "Apollo"
    if old.is_dir() and not new.exists():
        try:
            old.rename(new)  # Freefall is called Apollo since 0.3.20
        except OSError:
            new = old  # a note is open: next time
    return new / f"{name.capitalize()}.txt"


def _lines(name: str) -> list[str]:
    try:
        return [x.strip() for x in _note_file(name).read_text("utf-8-sig").splitlines() if x.strip()]
    except OSError:
        return []


def _write(name: str, lines: list[str]) -> None:
    path = _note_file(name)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_suffix(".tmp")
        new.write_text("".join(f"{x}\n" for x in lines), "utf-8")
        new.replace(path)
    except OSError as exc:
        raise InstantError(f"I could not write in {path}.") from exc


def _of(name: str) -> str:
    return "your notes" if name == "notes" else f"your {name}"


def add_note(name: str, what: str) -> str:
    what = " ".join(what.split()).strip(" .\"'")
    what = what[:1].upper() + what[1:]
    items = [what] if name == "notes" else [x.strip().capitalize() for x in re.split(r", (?:and )?| and | et ", what) if x.strip()]
    _write(name, _lines(name) + items)
    return f"Noted: “{what}”." if name == "notes" else f"Added to {_of(name)}: {', '.join(items)}."


def read_notes(name: str) -> str:
    lines = _lines(name)
    if not lines:
        return f"{_of(name).capitalize()} {'are' if name == 'notes' else 'is'} empty."
    shown = lines[-12:]
    more = f" and {len(lines) - len(shown)} older ones" if len(lines) > len(shown) else ""
    return f"{_of(name).capitalize()}: " + "; ".join(x.rstrip(".") for x in shown) + f"{more}."


def drop_note(name: str, what: str) -> str:
    lines = _lines(name)
    if not lines:
        return read_notes(name)
    key = what.casefold().strip(" .")
    found = [len(lines) - 1] if not key else [n for n, x in enumerate(lines) if x.casefold().strip(" .") == key] or [n for n, x in enumerate(lines) if key in x.casefold()]
    if len(found) != 1:
        return f"I don't see “{what}” in {_of(name)}." if not found else f"Several lines have “{what}” in {_of(name)}. Say more of the one you mean."
    gone = lines.pop(found[0])
    _write(name, lines)
    return f"Removed “{gone}”."


def _reminder_file(cfg) -> Path:
    return Path(cfg.data_dir).expanduser() / "reminders.json"


def _kept(cfg) -> list[dict]:
    try:
        rows = json.loads(_reminder_file(cfg).read_text("utf-8"))
        return [r for r in rows if isinstance(r, dict) and isinstance(r.get("at"), str) and isinstance(r.get("what"), str)][:50]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def _keep(cfg, rows: list[dict]) -> None:
    path = _reminder_file(cfg)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_suffix(".tmp")
        new.write_text(json.dumps(rows, ensure_ascii=False), "utf-8")
        new.replace(path)
    except OSError:
        pass  # it still rings while Freefall is open


def set_reminder(session, at: datetime, what: str) -> str:
    from . import pc

    now = datetime.now()
    long = round((at - now).total_seconds())
    if long < 1:
        raise InstantError("That time has passed.")
    row = {"at": at.isoformat(), "what": what}
    pc.set_timer(long, what, done=lambda: _keep(session.cfg, [r for r in _kept(session.cfg) if r != row]))
    _keep(session.cfg, _kept(session.cfg) + [row])
    return f"Okay, {spoken(at, now)}{f': {pc._yours(what)}' if what else ''}. Keep Apollo open, or I tell you when it opens again."


_brought = False


def bring_back(session) -> None:
    """The reminders of before Freefall was closed, once. One whose hour has
    passed is told now."""
    global _brought
    if _brought or not getattr(session, "cfg", None):
        return
    _brought = True
    from . import pc

    now, rows = datetime.now(), _kept(session.cfg)
    for row in rows:
        try:
            at = datetime.fromisoformat(row["at"])
        except ValueError:
            continue
        gone = lambda row=row: _keep(session.cfg, [r for r in _kept(session.cfg) if r != row])  # noqa: E731
        try:
            pc.set_timer(max(2, round((at - now).total_seconds())), row["what"], done=gone)
        except InstantError:
            return


def forget_reminders(session) -> None:
    if getattr(session, "cfg", None) and _reminder_file(session.cfg).exists():
        _keep(session.cfg, [])


# ---- the screen's own light


def _monitors() -> list:
    """The physical monitors that let themselves be asked over their cable."""
    from ctypes import wintypes as w

    class Physical(ctypes.Structure):
        _fields_ = [("handle", w.HANDLE), ("name", w.WCHAR * 128)]

    user, dx, found = ctypes.WinDLL("user32"), ctypes.WinDLL("dxva2"), []
    proc = ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)

    def each(monitor, _dc, _rect, _data):
        n = w.DWORD()
        if dx.GetNumberOfPhysicalMonitorsFromHMONITOR(w.HMONITOR(monitor), ctypes.byref(n)) and n.value:
            many = (Physical * n.value)()
            if dx.GetPhysicalMonitorsFromHMONITOR(w.HMONITOR(monitor), n, many):
                found.extend(m.handle for m in many)
        return True

    user.EnumDisplayMonitors(None, None, proc(each), 0)
    return found


def set_brightness(said: str) -> int | None:
    """The new level, 0 to 100. None: no screen here can be told."""
    from ctypes import wintypes as w

    dx, level = ctypes.WinDLL("dxva2"), None
    for handle in _monitors():
        low, now, high = w.DWORD(), w.DWORD(), w.DWORD()
        if dx.GetMonitorBrightness(w.HANDLE(handle), ctypes.byref(low), ctypes.byref(now), ctypes.byref(high)) and high.value > low.value:
            span = high.value - low.value
            here = round(100 * (now.value - low.value) / span)
            want = max(0, min(100, here + int(said) if said[0] in "+-" else int(said)))
            if dx.SetMonitorBrightness(w.HANDLE(handle), low.value + round(want * span / 100)):
                level = want
        dx.DestroyPhysicalMonitor(w.HANDLE(handle))
    return level if level is not None else _panel_brightness(said)


def _panel_brightness(said: str) -> int | None:
    """A laptop's own screen, which Windows itself sets."""
    want = f"$b.CurrentBrightness + ({int(said)})" if said[0] in "+-" else str(int(said))
    script = (
        "$ErrorActionPreference='Stop';$b=Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness;"
        f"$n=[Math]::Max(0,[Math]::Min(100,{want}));"
        "Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=1;Brightness=[byte]$n} | Out-Null;$n"
    )
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    try:
        out = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=8, creationflags=0x08000000)
        return int(out.stdout.strip()) if out.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def busiest() -> str:
    from . import pc

    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tasklist.exe"
    use: Counter = Counter()
    try:
        import csv

        out = subprocess.run([str(exe), "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace", timeout=10, creationflags=0x08000000).stdout
        for row in csv.reader(out.splitlines()):
            if len(row) >= 5 and (kb := re.sub(r"\D", "", row[4])):
                use[re.sub(r"\.exe$", "", row[0], flags=re.I)] += int(kb)
    except (OSError, subprocess.SubprocessError):
        pass
    top = [f"{name} ({kb / 1024**2:.1f} GB)" for name, kb in use.most_common(8) if name.lower() not in ("memory compression", "system", "svchost") and kb > 150 * 1024][:4]
    return pc.memory() + (f" The biggest: {', '.join(top)}." if top else "")


def online() -> str:
    try:
        # The address Windows itself asks to know whether it is online.
        socket.create_connection(("www.msftconnecttest.com", 80), timeout=4).close()
        return "Yes, the internet works."
    except OSError:
        return "No, I can't reach the internet right now."


def address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # nothing is sent: it only picks the way out
            return f"On your own network, this PC is {s.getsockname()[0]}."
        except OSError:
            return "This PC is on no network right now."


_DOCUMENTS = frozenset("doc docx odt rtf txt md pdf xls xlsx ods csv ppt pptx odp png jpg jpeg gif webp bmp svg psd kra blend mp3 wav flac ogg mp4 mkv mov avi fcstd stl obj".split())


def last_file() -> Path | None:
    """The document opened last, from Windows' own list of recent ones."""
    folder = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Recent"
    try:
        links = [p for p in folder.glob("*.lnk") if Path(p.stem).suffix.lower().lstrip(".") in _DOCUMENTS]
        return max(links, key=lambda p: p.stat().st_mtime, default=None)
    except OSError:
        return None


def new_folder(name: str, where: str | Path) -> str:
    from . import files

    if re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name.strip(" .") != name or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name):
        raise InstantError(f"Windows does not allow a folder called “{name}”.")
    path = (where if isinstance(where, Path) else _known(where)) / name
    if path.exists():
        return f"There is already a “{name}” there."
    try:
        path.mkdir()
    except OSError as exc:
        raise InstantError(f"I could not make a folder in {path.parent}.") from exc
    files._did(f"made the folder {name}", lambda: files._to_bin([path]), [path])
    place = f"in {path.parent.name or path.parent}" if isinstance(where, Path) else "on your desktop" if _FOLDERS[where] == "Desktop" else f"in your {path.parent.name}"
    return f"Made the folder “{name}” {place}. Say “undo” to take it back."


def _empty_bin() -> str:
    # No window of its own to confirm (it was asked), no progress bar.
    code = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2)
    return "The recycle bin is empty." if code in (0, -2147418113) else "Windows did not empty the recycle bin."


async def _side_by_side(session, a: str, b: str) -> str:
    from . import windows_tasks as tasks

    found = []
    for name in (a, b):
        try:
            found.append(await tasks.window_called(name, session))
        except tasks.NoWindow:
            # "Put Brave on the left and Discord on the right", and Discord is
            # not open yet: it is opened first.
            from . import misheard

            if (app := misheard.app_called(name)) is None:
                raise
            if time.monotonic() - _opening.pop(app, float("-inf")) > 30:
                _opening[app] = time.monotonic()
                session.then = [f"open {app}", f"put {a} on the left and {b} on the right", *session.then]
                return f"Opening {app} first."
            found.append(await _comes(session, name))
    return await beside(session, *found)


_opening: dict[str, float] = {}  # opened a moment ago to stand beside another


async def _comes(session, name: str) -> dict:
    from . import windows_tasks as tasks

    for _ in range(40):
        await asyncio.sleep(0.25)
        try:
            return await tasks.window_called(name, session)
        except tasks.NoWindow:
            continue
    raise InstantError(f"{name.capitalize()} is slow to open. Say it again when it is there.")


async def beside(session, one: dict, two: dict) -> str:
    """`one` on the left, `two` on the right."""
    from . import windows_tasks as tasks

    if one["id"] == two["id"]:
        raise InstantError("That is the same window.")
    tasks.check(session)
    here = next((w for w in await tasks.spaces() if w.get("hasFocus")), None)
    if here is None:
        raise InstantError("I can't tell which workspace is in front.")
    names = tasks.app_name(one), tasks.app_name(two)
    await tasks.aim(session, f"Putting {names[0]} and {names[1]} side by side", one)
    if not tasks.tiles():
        if not (tasks.inside(here, one["id"]) and tasks.inside(here, two["id"])):
            raise InstantError("One of them is on another desktop, and Windows does not let me bring it here. Windows key + Tab lets you drag it.")
        for window, side in ((one, "left"), (two, "right")):
            await tasks.cli("command", "--id", window["id"], "move", "--direction", side)
            await tasks.cli("command", "focus", "--container-id", window["id"])
        return f"{names[0]} and {names[1]} are side by side."
    for window in (one, two):
        kind = window.get("state", {}).get("type")
        if kind == "minimized":
            await tasks.cli("command", "--id", window["id"], "toggle-minimized")
        if not tasks.inside(here, window["id"]):
            await tasks.cli("command", "--id", window["id"], "move", "--workspace", here["name"])
        if kind in ("fullscreen", "floating"):
            await tasks.cli("command", "--id", window["id"], "set-tiling")
    now = next((w for w in await tasks.spaces() if w.get("name") == here["name"]), {})
    if not all(tasks.inside(now, w["id"]) for w in (one, two)):
        raise InstantError("I asked for that, but the windows did not both come here.")
    for _ in range(4):  # GlazeWM puts a new one where it likes
        at = {w["id"]: w.get("x") or 0 for w in await tasks.windows() if w["id"] in (one["id"], two["id"])}
        if len(at) < 2 or at[one["id"]] < at[two["id"]]:
            break
        await tasks.cli("command", "--id", one["id"], "move", "--direction", "left")
        await asyncio.sleep(0.12)
    return f"{names[0]} is on the left, {names[1]} on the right."


async def run(session, name: str, *args: str) -> str | None:
    from . import pc
    from . import windows_tasks as tasks

    if session.mode in {"dry-run", "guide"} and name not in {"notes", "coin", "dice", "number", "choose", "before", "greet", "busy", "ip", "online"}:
        return f"{name.capitalize()}{': ' + ', '.join(a for a in args if a) if any(args) else ''}."
    if name == "spaces":
        from . import spaces

        return await spaces.run(session, *args)
    if name == "note":
        return add_note(*args)
    if name == "notes":
        return read_notes(*args)
    if name == "unnote":
        return drop_note(*args)
    if name == "clear notes":
        if not (n := len(_lines(args[0]))):
            return read_notes(args[0])

        async def clear(_session):
            _write(args[0], [])
            return f"{_of(args[0]).capitalize()} {'are' if args[0] == 'notes' else 'is'} empty now."

        raise Question(f"Delete all {n} lines of {_of(args[0])}? Say yes or no.", [("", clear)])
    if name == "remind":
        return set_reminder(session, datetime.fromisoformat(args[0]), args[1])
    if name == "stopwatch":
        long = pc.in_words(time.monotonic() - _watch[0]) if _watch else ""
        if args[0] == "start":
            _watch[:] = [time.monotonic()]
            return "The stopwatch is running. Say “stop the stopwatch”."
        if not _watch:
            return "The stopwatch is not running."
        if args[0] == "stop":
            _watch.clear()
        return f"{long}."
    if name == "coin":
        return random.choice(("Heads.", "Tails."))
    if name == "dice":
        rolled = [random.randint(1, 6) for _ in range(int(args[0]))]
        return f"{rolled[0]}." if len(rolled) == 1 else f"{' and '.join(map(str, rolled))}: {sum(rolled)}."
    if name == "number":
        return f"{random.randint(*sorted(map(int, args)))}."
    if name == "choose":
        return f"{random.choice(re.split(r', (?:or |ou )?| or | ou ', args[0])).strip().capitalize()}."
    if name == "before":
        said = [q for _, q in asked][-3:]
        return "You asked: " + "; then ".join(f"“{q.rstrip('.')}”" for q in said) + "." if said else "You have not asked me anything since I opened."
    if name == "greet":
        french, said = "bon" in args[0], args[0].removesuffix(" freefall")
        return f"{said.capitalize()}{' ! Que puis-je faire' if french else '! What can I do for you'}{' ?' if french else '?'}" if "ni" not in said.split()[-1] else f"{said.capitalize()}."
    if sys.platform != "win32":
        raise InstantError("That works on Windows only.")
    if name in ("busy", "ip", "online"):
        return await asyncio.to_thread({"busy": busiest, "ip": address, "online": online}[name])
    tasks.check(session)
    if name == "open notes":
        path = _note_file(args[0])
        if not path.exists():
            return read_notes(args[0])
        await tasks.aim(session, "Opening your notes")
        await asyncio.to_thread(os.startfile, path)
        return f"Here {'are your notes' if args[0] == 'notes' else f'is {_of(args[0])}'}."
    if name == "new folder":
        from . import files

        await tasks.aim(session, "Making a folder")
        # "Here" is the folder that is open in front; it used to go to the
        # desktop, out of sight.
        folder, _, handle = await files._look() if args[1] == "here" else (None, [], 0)
        said = await asyncio.to_thread(new_folder, args[0], folder or ("desktop" if args[1] == "here" else args[1]))
        if said.startswith("Made"):
            await files._show(handle, files._done[-1].paths)
        return said
    if name == "folder":
        await tasks.aim(session, "Opening the folder")
        await asyncio.to_thread(os.startfile, _known(args[0]))
        return "Here it is."
    if name == "find file":
        await tasks.aim(session, f"Looking for {args[0]}")
        await asyncio.to_thread(os.startfile, f"search-ms:query={quote(args[0])}&crumb=location:{quote(str(Path.home()))}")
        return f"Here are the files called “{args[0]}”."
    if name == "last file":
        link = await asyncio.to_thread(last_file)
        if link is None:
            return "Windows shows no document you opened lately."
        await tasks.aim(session, f"Opening {link.stem}")
        await asyncio.to_thread(os.startfile, link)
        return f"Opening “{link.stem}”."
    if name == "tool":
        exe = {"magnifier": "Magnify.exe", "narrator": "Narrator.exe", "on screen keyboard": "osk.exe"}[args[0]]
        await asyncio.to_thread(os.startfile, Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / exe)
        return f"The {args[0]} is on."
    if name == "brightness":
        level = await asyncio.to_thread(set_brightness, args[0])
        if level is not None:
            return f"Brightness at {level}%."
        await asyncio.to_thread(pc._start, "ms-settings:display")
        return "This screen does not let me change its brightness. Use the buttons on the screen itself."
    if name == "side by side":
        return await _side_by_side(session, *args)
    if name == "file":
        from . import files

        return await files.run(session, *args)
    if name in ("sound", "both", "shape", "kill", "clip", "download"):
        from . import comfort

        return await comfort.run(session, name, *args)

    async def sure(asked_of):
        tasks.check(asked_of)
        if name == "empty bin":
            return await asyncio.to_thread(_empty_bin)
        if name == "log off":
            await asyncio.to_thread(pc._shutdown, "/l")
            return "Signing out."
        # As from the Start menu: programs may refuse, and the PC wakes on a key.
        asyncio.get_running_loop().call_later(2, lambda: ctypes.windll.powrprof.SetSuspendState(0, 0, 0))
        return "Good night."

    ask = {"empty bin": "Empty the recycle bin? What is in it is gone for good.", "sleep": "Put the computer to sleep?", "log off": "Sign out of Windows? Programs that are open will close."}
    raise Question(f"{ask[name]} Say yes or no.", [("", sure)])
