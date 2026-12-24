"""Windows' own settings, by a plain wish: "the mouse is too slow", "switch
the sound to my headphones", "never turn off the screen", "which program uses
the most memory".

What Windows can be asked directly is done directly, read back, and can be
taken back with "undo". The rest opens the right page of Windows' settings.
Nothing here turns off a protection: those pages are only opened."""

from __future__ import annotations

import asyncio
import ctypes
import os
import re
import subprocess
import sys
import threading
import time
from functools import lru_cache
from pathlib import Path

from ..instant import InstantError, Intent
from .questions import Question

_I = re.I
_THE = r"(?:(?:the|my|a|an|our|this|these|all|le|la|les|mon|ma|mes|un|une|des|du|de|cet?|cette) |l'|d')*"
_PC = rf"(?:{_THE}(?:pc|computer|laptop|windows|machine|ordinateur|ordi|system))"
_MUCH = r"(?P<much>a (?:little|tiny)(?: bit)?|a bit|slightly|un peu|much|a lot|way|beaucoup|bien)"
_BIT = r"^(?:a (?:little|tiny)|a bit|slightly|un peu)"

# ------------------------------------------------------- what is only a page
# (what people call it, the page of Windows' settings, how it is said)
_PAGES = (
    (r"(?:screen )?resolution|r[ée]solution(?: de l'[ée]cran)?|(?:screen |display |monitor )?(?:scale|scaling)|size of everything|(?:second|other|external|multiple|two|both) (?:screens?|monitors?|displays?)|(?:screen|display|monitor)s?(?: layout| arrangement| order)?|[ée]crans?|affichage", "display", "screen"),
    (r"refresh rate|hertz|hz|taux de rafra[iî]chissement|fr[ée]quence(?: de l'[ée]cran)?|hdr", "display-advanced", "screen"),
    (r"night ?-?(?:light|mode)(?: strength| hours| schedule)?|blue light(?: filter)?|(?:colou?r )?warmth|[ée]clairage nocturne|lumi[èe]re bleue", "nightlight", "night light"),
    (r"sounds?|audio(?: devices?)?|output(?: device)?|input(?: device)?|sound (?:output|input)|speakers?|headphones?|headset|microphones?|mic|son|haut-parleurs?|casque|micro", "sound", "sound"),
    (r"(?:app|program|game)s? volumes?|volume (?:mixer|of each (?:app|program))|mixer|m[ée]langeur", "apps-volume", "volume mixer"),
    (r"notifications?(?: sounds?)?|notification (?:cent(?:er|re))", "notifications", "notification"),
    (r"focus(?: assist| mode)?|do not disturb|quiet hours|ne pas d[ée]ranger|assistant de concentration", "quiethours", "focus"),
    (r"power(?: (?:plan|mode|options|saving))?|sleep(?: (?:time|timer))?|battery|alimentation|veille", "powersleep", "power and sleep"),
    (r"storage(?: space)?|disk space|stockage|espace disque|temporary files|fichiers temporaires|storage sense", "storagesense", "storage"),
    (r"multitasking|snapping|snap windows|virtual desktops|multit[âa]che", "multitasking", "multitasking"),
    (r"clipboard(?: history)?|presse-papiers", "clipboard", "clipboard"),
    (r"(?:pc|computer|device|machine)(?:'s)? name|name of (?:this |my |the )?(?:pc|computer)|(?:pc |computer |system |windows )?(?:specs?|specifications?|information|info|version|edition)|nom (?:du|de mon|de ce) (?:pc|ordinateur)", "about", "about this PC"),
    (r"bluetooth(?: devices?)?|wireless (?:headphones|mouse|keyboard|devices?)|appareils? bluetooth", "bluetooth", "Bluetooth"),
    (r"printers?|scanners?|imprimantes?", "printers", "printer"),
    (r"mouse(?: (?:buttons?|settings?|sensitivity|speed))?|souris|touchpad", "mousetouchpad", "mouse"),
    (r"typing|auto-?correct(?:ion)?|spell(?:ing)? check(?:er)?|spelling|text suggestions?|correction automatique|saisie", "typing", "typing"),
    (r"autoplay|usb(?: devices?)?|cl[ée]s? usb", "autoplay", "AutoPlay"),
    (r"(?:network|internet)(?: connection| status)?|r[ée]seau", "network-status", "network"),
    (r"wi-?fi(?: networks?| password)?", "network-wifi", "Wi-Fi"),
    (r"ethernet|network card|cable connection", "network-ethernet", "Ethernet"),
    (r"proxy", "network-proxy", "proxy"),
    (r"(?:mobile )?hot ?spot|point d'acc[èe]s", "network-mobilehotspot", "hotspot"),
    (r"airplane mode|mode avion", "network-airplanemode", "airplane mode"),
    (r"(?:desktop )?(?:wallpapers?|backgrounds?)(?: (?:image|picture))?|desktop picture|fonds? d'[ée]cran|arri[èe]re-plan", "personalization-background", "background"),
    (r"accent colou?rs?|(?:windows |theme )?colou?rs?|transparency(?: effects?)?|couleurs?(?: d'accentuation)?|transparence", "colors", "colour"),
    (r"lock ?-?screen(?: (?:picture|image|background))?|[ée]cran de verrouillage|screen ?savers?|[ée]cran de veille", "lockscreen", "lock screen"),
    (r"themes?|desktop icons?|ic[ôo]nes du bureau", "themes", "theme"),
    (r"fonts?|polices?(?: de caract[èe]res?)?", "fonts", "font"),
    (r"start ?-?menu|menu d[ée]marrer", "personalization-start", "Start menu"),
    (r"task ?bar(?: (?:position|icons|size))?|barre des t[âa]ches|system tray(?: icons)?", "taskbar", "taskbar"),
    (r"(?:installed )?(?:apps|programs|software|applications|programmes|logiciels)(?: (?:and|&) features)?|(?:app|program)s? list", "appsfeatures", "installed programs"),
    (r"default (?:apps?|programs?|(?:web )?browser|(?:photo|picture|image) viewer|(?:music|video) player|(?:e-?)?mail(?: app)?|pdf (?:reader|viewer))|file associations?|(?:which|what) (?:program|app) opens .+|navigateur par d[ée]faut|(?:applications?|programmes?) par d[ée]faut", "defaultapps", "default program"),
    (r"start ?-?up(?: (?:apps?|programs?|items?))?|programs? (?:that|which) start with windows|(?:applications?|programmes?) (?:au|de|du) d[ée]marrage", "startupapps", "startup"),
    (r"optional features|windows features", "optionalfeatures", "optional features"),
    (r"account(?: picture| photo)?|profile picture|user picture|photo de profil|(?:mon )?compte", "yourinfo", "account"),
    (r"(?:windows |login |sign-?in |log ?in )?(?:password|pin(?: code)?)|sign-?in options?|fingerprint|windows hello|mot de passe(?: windows)?", "signinoptions", "sign-in"),
    (r"(?:other |family |new )?users?|family|(?:autres )?utilisateurs", "otherusers", "user"),
    (r"time ?zone|date(?: and time)?|time|clock|(?:l')?heure|fuseau horaire|horloge", "dateandtime", "date and time"),
    (r"(?:windows |display |system )?languages?|region|country|keyboard (?:language|layout)s?|(?:french|english|spanish|german|arabic|another|canadian|us|new|second) keyboards?|clavier(?: fran[çc]ais| anglais)?|langues?(?: du clavier| de windows)?|disposition du clavier", "regionlanguage", "language and keyboard"),
    (r"speech|voice recognition|reconnaissance vocale", "speech", "speech"),
    (r"game ?bar|xbox (?:game )?bar", "gaming-gamebar", "Game Bar"),
    (r"game mode|mode jeu", "gaming-gamemode", "game mode"),
    (r"(?:game )?(?:captures?|recordings?)|game dvr", "gaming-gamedvr", "recording"),
    (r"(?:text|font) size(?: (?:in|of|on) windows)?|size of (?:the )?text|taille du texte", "easeofaccess-display", "text size"),
    (r"(?:mouse )?(?:pointer|cursor)(?: (?:size|colou?r))?|curseur|pointeur", "easeofaccess-mousepointer", "mouse pointer"),
    (r"magnifier|loupe", "easeofaccess-magnifier", "magnifier"),
    (r"colou?r (?:filters?|blind(?:ness)?(?: mode)?)|filtres? de couleurs?|grayscale", "easeofaccess-colorfilter", "colour filter"),
    (r"high contrast|contraste [ée]lev[ée]", "easeofaccess-highcontrast", "high contrast"),
    (r"accessibility|ease of access|accessibilit[ée]", "easeofaccess", "accessibility"),
    (r"sticky keys|filter keys|touches r[ée]manentes", "easeofaccess-keyboard", "keyboard accessibility"),
    (r"privacy|confidentialit[ée]", "privacy", "privacy"),
    (r"camera(?: (?:access|permissions?))?|webcam|cam[ée]ra", "privacy-webcam", "camera"),
    (r"microphone (?:access|permissions?)|(?:which|what) (?:apps|programs) can use my (?:mic|microphone)|acc[èe]s au micro(?:phone)?", "privacy-microphone", "microphone access"),
    (r"location(?: (?:access|services))?|localisation", "privacy-location", "location"),
    (r"(?:windows )?updates?|mises? [àa] jour", "windowsupdate", "Windows Update"),
    (r"(?:windows )?(?:security|defender)|anti-?virus|firewall|s[ée]curit[ée](?: windows)?|pare-feu", "windowsdefender", "security"),
    (r"troubleshoot(?:er|ing)?|d[ée]pannage", "troubleshoot", "troubleshooting"),
    (r"recovery|reset this pc|r[ée]cup[ée]ration", "recovery", "recovery"),
    (r"backups?|sauvegardes? windows", "backup", "backup"),
    (r"activation|(?:product|licen[cs]e) key|cl[ée] de (?:produit|licence)", "activation", "activation"),
    (r"developer (?:mode|options)|mode d[ée]veloppeur", "developers", "developer"),
)  # fmt: skip
_CHANGE = r"(?:change|set(?: up)?|choose|pick|edit|modify|configure|customi[sz]e|personali[sz]e|adjust|fix|manage|add|pair|connect|install|remove|rename|see|check|find|update|reset|move|calibrate|changer?|r[èe]gler?|modifier?|choisir?|configurer?|ajouter?|connecter?|g[ée]rer?|voir|trouver?|renommer?|personnaliser?)"
_WISH = (
    rf"(?:(?:i (?:want|need|would like|wanna)(?: to)?|i'd like to|let me|help me(?: to)?|(?:how|where) (?:do|can|could|should) i|how to|je (?:veux|voudrais|souhaite)|comment (?:je |on )?|o[ùu] (?:je )?(?:peux|puis)?(?:-je)? ?) ?)?{_CHANGE}(?: (?:the |my )?settings (?:for|of))?",
    r"(?:open(?: up)?|show(?: me)?|go to|take me to|bring me to|where(?:'s| is| are)|ouvre(?:[- ]moi)?|montre(?:[- ]moi)?|affiche|va dans|o[ùu] (?:est|sont))",
)
_ONLY_OPENED = re.compile(r"settings?|options?|preferences|param[èe]tres|page", _I)

# Whole sentences that mean one page.
_SAID = (
    (r"make everything(?: on (?:the|my) screen)? (?:bigger|larger|smaller)|everything(?: on (?:the|my) screen)? is too (?:small|big|tiny)|(?:tout est|c'est) trop (?:petit|gros)(?: [àa] l'[ée]cran)?", "display"),
    (rf"make (?:the |all )?text (?:bigger|larger|smaller) (?:in|on|everywhere in|across) {_PC}|make (?:the )?text (?:bigger|larger|smaller) everywhere|{_PC}(?:'s)? text is too (?:small|big)", "easeofaccess-display"),
    (r"(?:free up|make|clear|get back|clean up|lib[èe]re) (?:some |more |de l'|du )?(?:disk |storage )?(?:space|room|espace|place)(?: on (?:my|the|this) .{1,20})?|(?:what(?:'s| is)|which (?:apps?|programs?) (?:is|are)) (?:using|taking(?: up)?|filling) (?:up )?(?:all )?(?:my |the )?(?:disk|space|storage|drive)(?: space)?|my (?:disk|drive|pc) is (?:full|almost full)", "storagesense"),
    (r"(?:check for|look for|search for|install|download|are there(?: any)?|see(?: if there are)?|cherche|v[ée]rifie|installe) (?:any |new |the |my |les |des )*(?:windows )?(?:updates?|mises? [àa] jour)|is (?:my )?windows up to date|(?:pause|stop|postpone|delay) (?:the )?(?:windows )?updates?|update (?:windows|my (?:pc|computer))", "windowsupdate"),
    (r"(?:uninstall|remove|d[ée]sinstalle[rz]?) (?:a |an |some |un |une )(?:program|app|software|programme|logiciel|application)s?|i want to (?:uninstall|remove) (?:something|a program|an app|programs|apps)", "appsfeatures"),
    (rf"(?:stop|prevent|keep) (?:programs|apps|things|them|some programs|some apps) from (?:starting|opening|launching)(?: (?:with|when|at|by).*)?|(?:my )?{_PC} (?:is slow to start|starts slowly|takes (?:too long|forever|ages) to start)", "startupapps"),
    (r"(?:make|set) (?P<app>[\w .+-]{2,30}?) (?:as |to be )?(?:my |the )?default (?:browser|app|program|player|viewer|mail app)|(?:mets|d[ée]finis) .{2,30} (?:comme |par )(?:navigateur )?(?:par )?d[ée]faut", "defaultapps"),
    (r"use (?:two|both|a second|another|my second) (?:screens?|monitors?)|(?:my |the )?(?:second|other) (?:screen|monitor) (?:is not|isn't|doesn't|does not) (?:work(?:ing)?|detected|there|show(?:ing)?).*", "display"),
    (r"(?:move|put) (?:the |my )?task ?bar (?:to|on|at) (?:the )?(?:top|bottom|left|right)(?: side)?|(?:show|hide) (?:the |my )?task ?bar", "taskbar"),
    (r"(?:add|connect|pair|use) (?:a |an |my |the |some )?(?:new |other )?(?:bluetooth|wireless) (?:device|headphones|headset|speaker|mouse|keyboard|controller)s?|(?:connect|pair) (?:my |the |a )?(?:headphones|headset|ear(?:phones|buds)|airpods|controller|phone)|connecte (?:mon|mes|ma) (?:casque|[ée]couteurs|manette)", "bluetooth"),
    (rf"(?:rename|renomme) (?:{_PC}|this|it)", "about"),
    (r"(?:my |the )?(?:screen|display|monitor|[ée]cran) (?:is|est) (?:too |very |trop )?(?:yellow|orange|blue|jaune|bleu)|(?:my |the )?screen (?:hurts|is hurting) my eyes|my eyes hurt", "nightlight"),
    (r"(?:change|set) (?:the |my )?(?:windows )?(?:accent |theme )?colou?r (?:of windows )?to \w+", "colors"),
    (r"what (?:graphics card|processor|cpu|gpu|windows(?: version)?) (?:do i have|is this|have i got)|which version of windows (?:do i have|is this)|quelle version de windows.*", "about"),
)  # fmt: skip

# What can be on or off on a page: (page, what is said, how the switch is called there).
_SWITCHES = {
    r"night ?-?(?:light|mode)|blue light(?: filter)?|[ée]clairage nocturne": ("nightlight", "night light", r"turn (?:on|off) now|(?:d[ée]s)?activer maintenant"),
    r"blue ?tooth": ("bluetooth", "Bluetooth", r"blue ?tooth"),
    r"wi-?fi|wireless(?: internet)?": ("network-wifi", "Wi-Fi", r"wi-?fi"),
    r"(?:windows )?notifications?": ("notifications", "notifications", r"(?:get )?notifications(?: from apps and other senders)?|obtenir les notifications.*|notifications"),
    r"transparency(?: effects?)?|(?:effets de )?transparence": ("colors", "transparency", r"transparency effects|effets de transparence"),
    r"game mode|mode jeu": ("gaming-gamemode", "game mode", r"game mode|mode jeu"),
    r"(?:the )?(?:xbox )?game ?bar": ("gaming-gamebar", "the Game Bar", r"enable xbox game bar.*|(?:xbox )?game bar"),
    r"clipboard history|historique du presse-papiers": ("clipboard", "the clipboard history", r"clipboard history|historique du presse-papiers"),
    r"storage sense": ("storagesense", "Storage Sense", r"storage sense.*"),
    r"snap(?:ping)?(?: windows)?": ("multitasking", "snapping windows", r"snap windows|ancrer les fen[êe]tres"),
    r"auto ?play": ("autoplay", "AutoPlay", r"use autoplay.*"),
    r"auto-?correct(?:ion)?|correction automatique": ("typing", "autocorrect", r"autocorrect misspelled words.*"),
    r"colou?r filters?|grayscale|black and white mode": ("easeofaccess-colorfilter", "the colour filter", r"turn on colou?r filters.*"),
}

# Windows' own small programs.
_TOOLS = {
    r"(?:the )?task ?manager|gestionnaire des t[âa]ches": ("Taskmgr.exe", "Task Manager"),
    r"(?:the )?(?:old |classic )?control panel|panneau de configuration": ("control.exe", "The Control Panel"),
    r"(?:the )?device manager|gestionnaire de p[ée]riph[ée]riques": ("devmgmt.msc", "Device Manager"),
    r"(?:the )?system information|informations? syst[èe]me": ("msinfo32.exe", "System Information"),
    r"(?:the )?resource monitor|moniteur de ressources": ("resmon.exe", "The Resource Monitor"),
    r"(?:the )?(?:character map|special characters)|table des caract[èe]res": ("charmap.exe", "The character map"),
}


class _Found(dict):
    """The named parts of a sentence, None for one that was not said."""

    def groupdict(self) -> dict:
        return dict(self)


@lru_cache(maxsize=None)
def _compiled(pattern: str) -> re.Pattern:
    """A name may stand in several branches of a pattern: `much`, `much__2`."""
    seen: dict[str, int] = {}

    def name(m) -> str:
        seen[m[1]] = seen.get(m[1], 0) + 1
        return f"(?P<{m[1]}{f'__{seen[m[1]]}' if seen[m[1]] > 1 else ''}>"

    return re.compile(re.sub(r"\(\?P<(\w+)>", name, pattern), _I)


def _full(pattern: str, said: str) -> _Found | None:
    if (m := _compiled(pattern).fullmatch(said)) is None:
        return None
    found = _Found()
    for k, v in m.groupdict().items():
        found[k.split("__")[0]] = found.get(k.split("__")[0]) or v
    found[""] = said  # never empty: a match is true
    return found


def understood(text: str) -> tuple | None:
    """What a wish is about; None when it is not for Windows' settings."""
    said = " ".join(text.replace("’", "'").replace(",", " ").split()).strip(" .!?")
    said = re.sub(r"^(?:hey |ok(?:ay)? |so |now |and |then |please |can you |could you |would you |will you |i want you to |apollo |est-ce que tu peux |peux-tu |tu peux )+", "", said, flags=_I)
    said = re.sub(r"(?: (?:please|for me|right now|now|s'il te pla[iî]t|stp|pour moi))+$", "", said, flags=_I)
    return _direct(said) or _page(said)


def _step(m, least: int, normal: int, most: int) -> int:
    much = m.groupdict().get("much") or ""
    return least if re.search(_BIT, much, _I) else most if much else normal


def _direct(said: str) -> tuple | None:
    # Dark and light.
    if m := _full(rf"(?:turn on|switch (?:{_PC} )?to|enable|activate|use|go|set|put on|change (?:{_PC} )?to|active|passe en|mets(?: windows)?(?: en)?)(?: windows (?:to|in))? {_THE}(?:windows )?(?P<how>dark|light|night|black|white|sombre|clair|jour)(?: (?:mode|theme))(?: (?:in|on|for|everywhere|of) ?{_PC}?)?|(?:mets(?: windows)?(?: en)?|passe(?: en)?|active)(?: le)? (?:mode|th[èe]me) (?P<how2>sombre|clair)|make windows (?P<how3>dark|light|black|white)|(?P<how4>dark|light) (?:mode|theme)", said):
        how = next(v for v in m.groupdict().values() if v).casefold()
        return ("theme", "light" if how in ("light", "white", "clair", "jour") else "dark")
    if m := _full(r"(?:turn|switch) (?P<how>dark|light) mode (?P<on>on|off)|(?:turn off|disable|leave|exit|d[ée]sactive|enl[èe]ve)(?: the| le)? (?P<how2>dark|light)? ?(?:mode|theme)(?P<fr> sombre| clair)?", said):
        how = (m["how"] or m["how2"] or (m["fr"] or "").strip()).casefold()
        if how:
            dark = how in ("dark", "sombre")
            return ("theme", ("dark" if dark else "light") if m["on"] and m["on"].casefold() == "on" else ("light" if dark else "dark"))
    # The mouse.
    mouse = rf"{_THE}(?:mouse|(?:mouse )?(?:cursor|pointer)|souris|curseur)(?: speed| sensitivity)?"
    if m := _full(rf"make {mouse} (?:go |move )?(?:{_MUCH} )?(?P<w>faster|slower|quicker|more sensitive|less sensitive)|{mouse} (?:is|moves|goes|est|va) (?:{_MUCH} )?(?:too|trop|so) (?P<not>slow|fast|quick|sensitive|lente?|rapide|vite)|(?P<up>speed up|increase|raise|augmente|acc[ée]l[èe]re)? ?(?P<down>slow down|decrease|lower|reduce|diminue|ralentis)? ?{mouse}(?: (?:a (?:little )?bit|a lot))?", said):
        word = (m["w"] or "").casefold()
        faster = word in ("faster", "quicker", "more sensitive") or (m["not"] or "").casefold() in ("slow", "lent", "lente") or bool(m["up"])
        if word or m["not"] or bool(m["up"]) != bool(m["down"]):
            return ("mouse", _step(m, 1, 3, 6) * (1 if faster else -1), "")
    if m := _full(rf"(?:set|put|change|mets|r[èe]gle) {_THE}(?:mouse|souris) (?:speed|sensitivity) (?:to|at|on|[àa]) (?P<n>\d{{1,2}})|(?:set|put|mets|r[èe]gle) la vitesse de la souris (?:[àa]|sur) (?P<n2>\d{{1,2}})", said):
        return ("mouse", 0, m["n"] or m["n2"])
    if _full(rf"(?:reset {mouse}|(?:set |put )?{mouse} (?:back )?to (?:normal|default))", said):
        return ("mouse", 0, "10")
    if m := _full(rf"make {_THE}(?:mouse |scroll )?wheel (?:scroll |go )?(?:{_MUCH} )?(?P<w>faster|slower)|(?:{_THE}(?:mouse |scroll )?wheel|scrolling|(?:le )?d[ée]filement) (?:is|scrolls|goes|est) (?:{_MUCH} )?(?:too|trop) (?P<not>slow|fast|lent|rapide)", said):
        faster = (m["w"] or "").casefold() == "faster" or (m["not"] or "").casefold() in ("slow", "lent")
        return ("wheel", _step(m, 1, 2, 4) * (1 if faster else -1))
    pointer = rf"{_THE}(?:mouse(?: (?:cursor|pointer))?|cursor|pointer|pointeur(?: de (?:la )?souris)?|curseur de (?:la )?souris)"
    if m := _full(rf"make {pointer} (?:{_MUCH} )?(?P<w>bigger|larger|smaller|huge)|{pointer} (?:is|est) (?:{_MUCH} )?(?:too|trop) (?P<not>small|big|tiny|petite?|grosse?)|i (?:can't|cannot|can hardly) (?:see|find) {pointer}|(?:agrandis|grossis) (?P<fr>{pointer})", said):
        bigger = (m["w"] or "bigger").casefold() != "smaller" and (m["not"] or "small").casefold() in ("small", "tiny", "petit", "petite")
        return ("pointer", _step(m, 1, 2, 5) * (1 if bigger else -1))
    if _full(rf"(?:make|put|set) {pointer} (?:size )?(?:back to )?(?:normal|its normal size)(?: size| again)?", said):
        return ("pointer", 0)
    # The screen and sleep.
    after = r"(?:after|in|[àa]|apr[èe]s|dans) (?P<n>\d{1,3}|an?|one|two|three|five|ten|fifteen|twenty|thirty|half an) ?(?P<u>min(?:ute)?s?|hours?|heures?|h)"
    screen = rf"{_THE}(?:screen|display|monitor|[ée]cran)"
    if _full(rf"(?:never|don't|do not|ne(?: pas)?|stop) (?:ever )?(?:let )?(?:turn(?:ing)? off|turn|shut off|switch off|[ée]teindre?|[ée]teins) {screen}(?: (?:turn |go )?off| jamais)?|(?:keep|leave) {screen} (?:always )?on(?: (?:all the time|always|forever))?|(?:keep|leave) {screen} from turning off|n'[ée]teins (?:jamais|pas|plus) {screen}|{screen} (?:should|must) never turn off", said):
        return ("screen off", 0)
    if _full(rf"(?:never|don't|do not) (?:let )?(?:{_PC} )?(?:go to |ever )?sleep(?: {_PC})?|(?:never|don't|do not) (?:put|let) {_PC} (?:to |go to |ever )?sleep|(?:keep|leave) {_PC} (?:always )?(?:on|awake)(?: (?:all the time|always|forever|all night|tonight))?|{_PC} (?:should|must) never (?:go to )?sleep|(?:ne )?(?:mets|met) (?:jamais|pas) {_PC} en veille", said):
        return ("sleep after", 0)
    if m := _full(rf"(?:turn off|switch off|shut off|[ée]teins) {screen} {after}|(?:make|let|have) {screen} (?:turn|go|switch) off {after.replace('<n>', '<n2>').replace('<u>', '<u2>')}|{screen} off {after.replace('<n>', '<n3>').replace('<u>', '<u3>')}", said):
        return ("screen off", _minutes(m))
    if m := _full(rf"(?:make|let|have|put) {_PC} (?:to |go to |go in )?sleep(?: mode)? {after}|(?:go to )?sleep {after.replace('<n>', '<n2>').replace('<u>', '<u2>')} (?:of (?:nothing|no use|inactivity)|when i'm (?:away|gone))|mets {_PC} en veille {after.replace('<n>', '<n3>').replace('<u>', '<u3>')}", said):
        return ("sleep after", _minutes(m))
    if _full(rf"when (?:does|will) {screen} (?:turn|go|switch) off|when (?:does|will) {_PC} (?:go to )?sleep|(?:quand|dans combien de temps) .{{0,20}}(?:veille|s'[ée]teint)", said):
        return ("when off",)
    # Where the sound comes from, and where it goes.
    if m := _full(rf"(?:use|switch to|change to|utilise) {_THE}(?P<d>.{{0,40}}?) ?(?:as|for|comme) {_THE}(?:micro(?:phone)?|mic|input)|(?:switch|change|set) {_THE}(?:mic|microphone|input)(?: device)? to {_THE}(?P<d2>(?!\d+ ?(?:%|percent|$)).{{2,40}})|(?:use|switch to) {_THE}(?P<d3>.{{2,30}}? (?:mic|microphone))|(?:utilise|passe sur) le micro (?:du|de la|de l'|de) (?P<d4>.{{2,30}})", said):
        return ("device", "in", next((v for v in m.groupdict().values() if v), "").strip())
    thing = r"(?P<d>.{2,50}?)"
    if m := (
        _full(rf"(?:switch|change|move|send|put|route|set) {_THE}(?:sound|audio|output|sound output|music)(?: output| device)? (?:back )?(?:to|on|through|over|into|onto) {_THE}{thing}", said)
        or _full(rf"(?:play|put) (?:the |my )?(?:sound|audio) (?:on|through|from|over|in) {_THE}{thing}", said)
        # "Put everything in capitals" is about a text (real Notepad, 2026-12-23).
        or _full(rf"(?:play|put) everything (?:on|through|from|over|in) {_THE}(?P<d>[\w' ()-]{{0,30}}?\b(?:head ?phones?|head ?set|ear ?phones?|ear ?buds|speakers?|air ?pods|tv|monitor|bluetooth|casque|enceintes)\b[\w' ()-]{{0,20}}?)", said)
        or _full(rf"(?:use|switch to|change to|go (?:back )?to) {_THE}(?P<d>[\w' ()-]{{0,30}}?\b(?:head ?phones?|head ?set|ear ?phones?|ear ?buds|speakers?|air ?pods)\b[\w' ()-]{{0,20}}?)(?: (?:for (?:the )?(?:sound|audio)|as (?:the )?(?:output|speakers?)|instead))?", said)
        or _full(rf"(?:mets|passe|envoie|change) (?:le )?(?:son|audio) (?:sur|vers|dans) {_THE}{thing}|(?:utilise|passe (?:sur|au[x]?)) {_THE}(?P<d2>casque|[ée]couteurs|haut-parleurs|enceintes)(?: .{{1,20}})?", said)
    ):  # fmt: skip
        return ("device", "out", (m.groupdict().get("d") or m.groupdict().get("d2") or "").strip())
    if _full(r"(?:the )?sound (?:is |comes |is coming )?(?:out of|from|through|on|in) the wrong (?:speakers?|device|place|headphones|output)|(?:change|switch) (?:the )?(?:speakers?|(?:sound |audio )?output(?: device)?|audio device|sound device)|i (?:can't|cannot|don't) hear anything in my (?:headphones|headset|speakers)|(?:le )?son sort (?:du|des|au) mauvais .{3,20}|change (?:de )?(?:haut-parleurs?|sortie audio)", said):
        return ("device", "out", "")
    if _full(r"(?:change|switch) (?:the |my )?(?:mic|microphone|input device|audio input)|(?:the |it's (?:using )?the )?wrong (?:mic|microphone)|change de micro", said):
        return ("device", "in", "")
    if m := _full(rf"(?:which|what) (?P<w>speakers?|headphones|audio devices?|sound devices?|(?:sound |audio )?outputs?|microphones?|mics?) (?:do i have|are (?:there|connected|plugged in|available)|am i using|is (?:it|{_PC}) using|is (?:being used|on|active|in use))|(?:list|show me) (?:the |my )?(?P<w2>speakers|audio devices|sound devices|outputs|microphones|mics)|where (?:is|does) the sound (?:going|go|coming from|come from|playing)|quels (?P<w3>micros|haut-parleurs) .{{2,20}}", said):
        return ("devices", "in" if re.search(r"mic", " ".join(filter(None, m.groupdict().values())), _I) else "out")
    # The microphone's own level.
    mic = rf"{_THE}(?:mic(?:rophone)?|micro)(?: volume| level)?"
    if m := _full(rf"(?:set|put|turn|mets|r[èe]gle) {mic} (?:to|at|up to|down to|[àa]) (?P<n>\d{{1,3}})(?: ?%| percent| pour ?cent)?|{mic} (?:to|at|[àa]) (?P<n2>\d{{1,3}})(?: ?%| percent)?", said):
        return ("mic", str(min(100, int(m["n"] or m["n2"]))))
    if m := _full(rf"(?:turn|make|put|bring) {mic} (?P<w>up|down|louder|quieter)|(?:turn|bring) (?P<w2>up|down) {mic}|{mic} is too (?P<not>loud|quiet|low|weak)|(?P<up>raise|increase|boost|augmente|monte) {mic}|(?P<down>lower|decrease|reduce|baisse|diminue) {mic}", said):
        up = (m["w"] or m["w2"] or "").casefold() in ("up", "louder") or (m["not"] or "").casefold() in ("quiet", "low", "weak") or bool(m["up"])
        return ("mic", "+15" if up else "-15")
    if _full(rf"(?:what(?:'s| is)|how loud is|check) {mic}(?: at| on)?|is {mic} (?:on|muted|off|working)", said):
        return ("mic", "state")
    # Files, as Explorer shows them.
    if m := _full(r"(?P<w>show|display|hide|see|affiche|montre|cache|masque)(?: me)? (?:the |all |les )*(?P<what>file ?(?:name )?extensions?|extensions?(?: (?:of|de) .{2,20})?|hidden (?:files|folders|items)(?: and folders)?|fichiers cach[ée]s)(?: (?:in|on|dans) .{2,20})?|i (?:can't|cannot|don't) see (?:the |my )?(?P<what2>extensions?|file extensions?|hidden files)(?: .{2,20})?", said):
        return ("explorer", "hidden" if re.search(r"hidden|cach", m["what"] or m["what2"], _I) else "extensions", (m["w"] or "show").casefold() not in ("hide", "cache", "masque"))
    # What runs.
    if m := _full(rf"(?:which|what) (?:program|app|process|application|thing)s? (?:is|are|uses?|takes?|eats?|has|have|is using|are using|eating)(?: using| taking| eating| hogging)?(?: up)? (?:the most|most(?: of)?|so much|all|a lot of|too much)?(?: of)? ?{_THE}(?P<w>memory|ram|cpu|processor|power|resources?)|(?:what(?:'s| is)|who(?:'s| is)) (?:using|eating|taking|hogging)(?: up)? (?:all |so much |the most |most of )?{_THE}(?P<w2>memory|ram|cpu|processor)|quel(?:le)?s? (?:programme|application|logiciel)s? (?:utilise|prend|consomme|mange)(?:nt)? (?:le plus (?:de )?|trop de |toute )?{_THE}(?P<w3>m[ée]moire|ram|processeur|cpu)", said):
        return ("busy", "memory" if re.search(r"mem|m[ée]m|ram", m["w"] or m["w2"] or m["w3"], _I) else "cpu")
    if _full(rf"why is (?:my |the |this )?{_PC} (?:so |being |running )*(?:slow|laggy|lagging|hot|loud|noisy)|{_PC} is (?:so |very |really |being )*(?:slow|laggy|lagging)|what(?:'s| is) (?:slowing|making) (?:down )?{_PC}(?: (?:down|slow))?|pourquoi {_PC} (?:est|rame).{{0,30}}|(?:mon |le )?(?:pc|ordi(?:nateur)?) (?:rame|est (?:tr[èe]s |trop )?lent)", said):
        return ("busy", "both")
    # What starts with Windows.
    if _full(rf"(?:which|what|list|show me|tell me)(?: the| my| which| all)*(?: of my)? ?(?:programs?|apps?|things?)? ?(?:start|starts|open|opens|launch|launches|run|runs|starting|that start)(?: up)?(?: automatically| by (?:themselves|itself))? (?:with|when|at|on) (?:{_PC}(?: starts?)?|start-?up|boot)|(?:list|what are|show me) (?:the |my )?start-?up (?:programs?|apps?)|quels (?:programmes|logiciels) (?:d[ée]marrent|se lancent) (?:avec|au d[ée]marrage).{{0,20}}", said):
        return ("starts",)
    if m := _full(rf"(?:stop|prevent|keep) (?P<a>.{{2,40}}?) from (?:starting|opening|launching|running)(?: up| automatically| by itself)*(?: (?:with|when|at|on) .{{2,30}})|don't (?:start|open|launch|let) (?P<b>.{{2,40}}?)(?: start| open)? (?:with|when|at) (?:{_PC}(?: starts?)?|start-?up|boot)|(?:remove|take) (?P<c>.{{2,40}}?) (?:from|out of) (?:the |my )?start-?up(?: (?:apps|programs))?|emp[êe]che (?P<d>.{{2,40}}?) de (?:d[ée]marrer|se lancer) (?:avec|au) .{{2,20}}", said):
        name = next(v for v in m.groupdict().values() if v)
        return None if _full(r"(?:some |all |the |my )*(?:programs?|apps?|things|them|everything)", name) else ("start with", name, False)
    if m := _full(rf"(?:let|make|have) (?P<a>.{{2,40}}?) (?:start|open|launch)(?: again| automatically)*(?: up)? (?:with|when|at) (?:{_PC}(?: starts?)?|start-?up|boot)(?: again)?", said):
        return ("start with", m["a"], True)
    # Which network, which keyboard, which picture on the screen.
    if _full(r"(?:which|what) (?:wi-?fi|network|internet)(?: network| connection)? (?:am i (?:on|using|connected to)|is this|is it|do i use)|(?:what(?:'s| is)) (?:the |my )?(?:wi-?fi|network) name|am i (?:on|connected to) (?:the )?(?:wi-?fi|internet|a cable)|(?:sur )?quel (?:wi-?fi|r[ée]seau) .{2,30}|how (?:good|strong) is (?:my |the )?(?:wi-?fi|signal)", said):
        return ("network",)
    if m := _full(rf"(?:switch|change|go|set|put)(?: {_THE}keyboard)?(?: back)? (?:to|in|into) {_THE}(?P<l>french|english|spanish|german|italian|arabic|canadian(?: french)?|us|uk|american|portuguese|russian|fran[çc]ais|anglais)(?: (?:keyboard|layout)(?: layout)?)|(?:use|passe (?:au|en|sur le)) {_THE}(?:clavier )?(?P<l2>french|english|spanish|german|arabic|canadian|us|american|fran[çc]ais|anglais)(?: (?:keyboard|layout))?|(?:switch|change) {_THE}keyboard to {_THE}(?P<l3>french|english|spanish|german|arabic|canadian|us|american)", said):
        return ("keyboard", next(v for v in m.groupdict().values() if v).casefold()) if re.search(r"keyboard|layout|clavier", said, _I) else None
    if _full(rf"what(?:'s| is) (?:my |the )?(?:screen |display |monitor )?(?:resolution|refresh rate)(?: of (?:my |the |this )?(?:screen|monitor|display))?|how many (?:hertz|hz|fps) (?:is|does|has) {screen}(?: have| run at)?|(?:what|which) (?:resolutions?|refresh rates?) (?:can i (?:use|have|choose)|are (?:there|possible|available))|quelle est (?:la r[ée]solution|la fr[ée]quence).{{0,25}}", said):
        return ("screen is",)
    if m := _full(rf"(?:set|put|change|switch|turn|run|mets|passe) (?:{screen}|{_THE}(?:refresh rate|resolution)(?: of {screen})?|it) (?:to|at|in|[àa]|en) (?P<v>\d{{2,3}} ?(?:hz|hertz)|\d{{3,4}} ?(?:x|by|par|sur|times) ?\d{{3,4}}|(?:4k|1440p?|1080p?|720p?|full hd|qhd))", said):
        # Only shown: on the user's PC 144 Hz comes from the graphics card and
        # is not in Windows' own list, so it could not be put back (2026-12-23).
        return ("page", "display-advanced" if re.search(r"hz|hertz", m["v"], _I) else "display", "screen", "")
    if m := _full(rf"(?:(?:turn|switch) (?P<on>on|off) {_THE}(?P<what>.+?)|(?:turn|switch) {_THE}(?P<what>.+?) (?P<on>on|off)|(?P<on>enable|activate|start|allow|disable|deactivate|stop|block|pause|active|d[ée]sactive|coupe|arr[êe]te) {_THE}(?P<what>.+?))(?: (?:in|on|of|for) {_PC})?", said):
        for name, (page, called, _) in _SWITCHES.items():
            if _full(name, m["what"]):
                return ("switch", page, called, bool(re.fullmatch(r"on|enable|activate|active|start|allow", m["on"], _I)))
    for name, (exe, called) in _TOOLS.items():
        if _full(rf"(?:open(?: up)?|show(?: me)?|start|launch|go to|bring up|ouvre|lance|affiche) {_THE}(?:{name})", said):
            return ("tool", exe, called)
    return None


def _minutes(m) -> int:
    found = {k: v for k, v in m.groupdict().items() if v}
    n = next(v for k, v in found.items() if k.startswith("n")).casefold()
    unit = next(v for k, v in found.items() if k.startswith("u")).casefold()
    words = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "half an": 0.5}
    return round((words[n] if n in words else int(n)) * (60 if unit.startswith("h") else 1))


def _page(said: str) -> tuple | None:
    for whole, page in _SAID:
        if _full(whole, said):
            return ("page", page, next((c for _, p, c in _PAGES if p == page), "Windows"), "")
    named = _full(rf"(?:{'|'.join(_WISH)}) {_THE}(?P<what>.+?)(?P<set> (?:settings?|options?|preferences|page))?(?: (?:on|of|in|for|de|dans|sur) {_PC})?", said) or _full(rf"(?:ouvre|va dans|affiche|montre) {_THE}param[èe]tres (?:de |du |des |d'|de la |de l'|du )?{_THE}(?P<what>.+)", said)
    if named is None:
        return None
    opened = _full(rf"{_WISH[1]} .+", said)
    for called, page, name in _PAGES:
        if _full(called, named["what"]):
            # "Open the time" is a question about something else; "open the
            # time settings" and "change the time" are not.
            if opened and not _ONLY_OPENED.search(said):
                return None
            if page == "dateandtime" and not named["set"] and re.match(r"\W*(?:add|see|check|find|remove|install|connect)\b", said, _I):
                return None  # "add the time" is said in a text
            return ("page", page, name, "")
    return None


def read(session, text: str) -> Intent | None:
    if not getattr(session, "owner", True):
        return None
    how = understood(text)
    return Intent("tuning", text=text, keys=how) if how else None


# ------------------------------------------------------------------- doing it

_PLACES = {
    "theme": r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
    "pointer": r"Software\Microsoft\Accessibility",
    "run": r"Software\Microsoft\Windows\CurrentVersion\Run",
    "run is on": r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run",
    "folder is on": r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder",
}
_SPI = {"mouse": (0x70, 0x71), "wheel": (0x68, 0x69)}  # (read, write)


def _user():
    return ctypes.WinDLL("user32", use_last_error=True)


def _value(place: str, name: str, default=None):
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PLACES[place]) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return default


def _store(place: str, **values) -> None:
    """One of the user's own settings, in one of the places above."""
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _PLACES[place], 0, winreg.KEY_SET_VALUE) as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_BINARY if isinstance(value, bytes) else winreg.REG_DWORD, value)


def _tell_windows(what: str = "") -> None:
    """The open programs read it again (WM_SETTINGCHANGE). Each answers in its
    own time, so nobody waits for the slowest: it took 5 seconds here."""

    def tell() -> None:
        _user().SendMessageTimeoutW(ctypes.c_void_p(0xFFFF), 0x1A, None, ctypes.c_wchar_p(what) if what else None, 2, 1500, None)

    threading.Thread(target=tell, daemon=True).start()


def _spi(what: str, value: int | None = None) -> int:
    read, write = _SPI[what]
    if value is not None:
        # The wheel takes its number in the second place, the mouse in the third.
        ok = _user().SystemParametersInfoW(write, value if what == "wheel" else 0, ctypes.c_void_p(0 if what == "wheel" else value), 1)
        if not ok:
            raise InstantError("Windows did not change it.")
        _tell_windows()
    now = ctypes.c_int()
    if not _user().SystemParametersInfoW(read, 0, ctypes.byref(now), 0):
        raise InstantError("Windows did not say how it is set.")
    return now.value


def _did(text: str, back) -> None:
    from . import files

    files._did(text, back, [])


_UNDO = " Say “undo” to take it back."


def theme(how: str) -> str:
    was = {n: _value("theme", n, 1) for n in ("AppsUseLightTheme", "SystemUsesLightTheme")}
    light = int(how == "light")
    if set(was.values()) == {light}:
        return f"Windows is already {how}."

    def put(values: dict) -> None:
        _store("theme", **values)
        _tell_windows("ImmersiveColorSet")

    put(dict.fromkeys(was, light))
    if _value("theme", "AppsUseLightTheme") != light:
        raise InstantError("Windows did not take the change.")
    _did(f"switched Windows to {how}", lambda: put(was))
    return f"Windows is {how} now.{_UNDO}"


def mouse(step: int, exact: str) -> str:
    was = _spi("mouse")
    goal = max(1, min(20, int(exact) if exact else was + step))
    if goal == was:
        return f"The mouse speed is already {was} of 20." if exact else f"The mouse is already as {'fast' if step > 0 else 'slow'} as Windows allows."
    if (now := _spi("mouse", goal)) != goal:
        raise InstantError(f"I asked Windows for that, but the mouse speed stayed at {now}.")
    _did(f"set the mouse speed to {goal}", lambda: _spi("mouse", was))
    return f"Mouse speed {now} of 20. It was {was}.{_UNDO}"


def wheel(step: int) -> str:
    was = _spi("wheel")
    goal = max(1, min(20, was + step))
    now = _spi("wheel", goal)
    if now == was:
        return f"The wheel already moves {was} line{'s' * (was != 1)} at a time."
    _did(f"set the wheel to {now} lines", lambda: _spi("wheel", was))
    return f"The wheel moves {now} lines at a time. It was {was}.{_UNDO}"


def pointer(step: int) -> str:
    """The size of the mouse pointer, 1 to 15, as Windows' own page sets it."""
    was = int(_value("pointer", "CursorSize", 1) or 1)
    goal = max(1, min(15, was + step)) if step else 1

    def put(size: int) -> None:
        _store("pointer", CursorSize=size)
        if not _user().SystemParametersInfoW(0x2029, 0, ctypes.c_void_p(32 + 16 * (size - 1)), 1):
            raise InstantError("Windows did not change the pointer.")

    if goal == was:
        return "The mouse pointer has that size already." if not step or step < 0 else "The mouse pointer is as big as Windows allows."
    put(goal)
    _did(f"made the mouse pointer size {goal}", lambda: put(was))
    return f"The mouse pointer is {'bigger' if goal > was else 'smaller'}: size {goal} of 15.{_UNDO}"


_OFF = {"screen off": ("SUB_VIDEO", "VIDEOIDLE", "monitor-timeout-ac", "The screen"), "sleep after": ("SUB_SLEEP", "STANDBYIDLE", "standby-timeout-ac", "The computer")}


def _power(*args: str) -> str:
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "powercfg.exe"
    return subprocess.run([str(exe), *args], capture_output=True, timeout=8, creationflags=0x08000000).stdout.decode(errors="replace")


def _idle(what: str) -> int:
    """Minutes until it turns off, on mains power; 0 is never."""
    group, name, _, _ = _OFF[what]
    found = re.findall(r"0x([0-9a-f]{8})\s*$", _power("/q", "SCHEME_CURRENT", group, name), _I | re.M)
    if len(found) < 2:
        raise InstantError("Windows did not say when that turns off.")
    return int(found[-2], 16) // 60  # the last two lines: on mains power, on battery


def idle(what: str, minutes: int) -> str:
    _, _, option, name = _OFF[what]
    does = "turns off" if what == "screen off" else "goes to sleep"
    was = _idle(what)
    if was == minutes:
        return f"{name} already {f'{does} after {_long(minutes)}' if minutes else f'never {does}'}."
    _power("/change", option, str(minutes))
    if _idle(what) != minutes:
        raise InstantError("Windows did not take the change.")
    _did(f"changed when {name.lower()} {does}", lambda: _power("/change", option, str(was)))
    return f"{name} {f'{does} after {_long(minutes)}' if minutes else f'never {does} by itself now'}. It was {_long(was) if was else 'never'}.{_UNDO}"


def _long(minutes: int) -> str:
    from .pc import in_words

    return in_words(minutes * 60)


def when_off() -> str:
    a, b = _idle("screen off"), _idle("sleep after")
    return f"The screen {f'turns off after {_long(a)}' if a else 'never turns off'}, and the computer {f'goes to sleep after {_long(b)}' if b else 'never goes to sleep'} by itself."


def _shell(what: str, show: bool | None = None) -> bool:
    """Whether Explorer shows them, set first when `show` is given. Through
    Windows' own function: written into the registry only, Explorer put its
    remembered state back over it a few minutes later (2026-12-23)."""
    bit = 2 if what == "extensions" else 1
    state = (ctypes.c_uint32 * 16)()
    call = ctypes.WinDLL("shell32").SHGetSetSettings
    if show is not None:
        state[0] = bit if show else 0
        call(state, bit, True)
        state = (ctypes.c_uint32 * 16)()
    call(state, bit, False)
    return bool(state[0] & bit)


def explorer(what: str, show: bool) -> str:
    said = "File name extensions" if what == "extensions" else "Hidden files"
    if _shell(what) == show:
        return f"{said} are already {'shown' if show else 'hidden'}."

    def put(value: bool) -> bool:
        now = _shell(what, value)
        _refresh_folders()
        return now

    if put(show) != show:
        raise InstantError("Windows did not take the change.")
    _did(f"{'shown' if show else 'hidden'} {said.lower()}", lambda: put(not show))
    return f"{said} are {'shown' if show else 'hidden'} now.{_UNDO}"


def _refresh_folders() -> None:
    u, found = _user(), []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(handle, _):
        name = ctypes.create_unicode_buffer(40)
        u.GetClassNameW(ctypes.c_void_p(handle), name, 40)
        if name.value in ("CabinetWClass", "Progman"):
            found.append(handle)
        return True

    u.EnumWindows(each, None)
    for handle in found:
        u.PostMessageW(ctypes.c_void_p(handle), 0x111, ctypes.c_void_p(41504), None)  # Explorer's own "refresh"


# ----------------------------------------------------------- where sound goes

_KINDS = (
    (r"\b(?:head ?phones?|head ?set|ear ?phones?|ear ?buds?|air ?pods?|casque|[ée]couteurs?|cans)\b", r"head|casque|[ée]couteur|ear|buds|pods|airpods|headset"),
    (r"\b(?:speakers?|haut-parleurs?|enceintes?|loudspeakers?)\b", r"speaker|haut-parleur|enceinte"),
    (r"\b(?:tv|t[ée]l[ée]|television|monitor|screen|[ée]cran|hdmi)\b", r"hdmi|display|monitor|nvidia|tv|[ée]cran"),
)  # fmt: skip
# Devices that are only a program. On the user's PC Razer's 7.1 one made
# Windows' sound grow by half a GB a minute, long after switching back.
_NOT_REAL = re.compile(r"virtual|cable|steam streaming|voicemeeter|vb-audio|stereo mix|mixage|surround", _I)


def _device_named(rows: list[dict], said: str) -> list[dict]:
    """The devices a name can mean, the ones that exist outside the PC first."""
    said = re.sub(r"\b(?:the|my|le|la|les|mon|mes|device|output|input|mic(?:rophone)?|one|instead)\b", " ", said, flags=_I)
    real = [r for r in rows if not _NOT_REAL.search(r["name"])] or rows
    kind = next((called for spoken, called in _KINDS if re.search(spoken, said, _I)), None)
    # "Razer headset" is found by its name, "headset" by its kind.
    words = re.findall(r"\w{2,}", re.sub("|".join(spoken for spoken, _ in _KINDS), " ", said, flags=_I).casefold())
    scored = [(sum(w in r["name"].casefold() for w in words), r) for r in rows]
    best = max((n for n, _ in scored), default=0)
    if best:
        named = [r for n, r in scored if n == best]
        return [r for r in named if r in real] or named
    if kind and not words:
        return [r for r in real if re.search(kind, r["name"], _I)] or [r for r in rows if re.search(kind, r["name"], _I)]
    return []


async def _devices(kind: str) -> list[dict]:
    from . import everyday

    reply = await everyday.control("device", kind, "list")
    rows = [r for r in reply.get("devices") or [] if isinstance(r, dict) and r.get("id") and r.get("name")]
    if not reply.get("ok") or not rows:
        raise InstantError("Windows finds no microphone." if kind == "in" else "Windows finds no speakers or headphones.")
    return rows


async def device(session, kind: str, said: str) -> str:
    rows = await _devices(kind)
    now = next((r for r in rows if r.get("default")), None)
    what = "microphone" if kind == "in" else "sound"

    async def use(asked_of, row: dict) -> str:
        from . import everyday

        reply = await everyday.control("device", kind, "use", row["id"])
        if not reply.get("ok"):
            raise InstantError(f"Windows did not switch to {row['name']}.")
        if now is not None and now["id"] != row["id"]:
            _did(f"switched the {what} to {row['name']}", lambda: everyday.control("device", kind, "use", now["id"]))
        return (f"The microphone is now {row['name']}." if kind == "in" else f"The sound goes to {row['name']} now.") + _UNDO

    if said:
        found = _device_named(rows, said)
        if not found:
            shown = [r["name"] for r in rows if not _NOT_REAL.search(r["name"])] or [r["name"] for r in rows]
            raise InstantError(f"I don't find “{said}”. Windows has: {', '.join(shown)}. A device must be on and connected.")
    else:
        found = [r for r in rows if r is not now and not _NOT_REAL.search(r["name"])] or [r for r in rows if r is not now]
        if not found:
            raise InstantError(f"There is only one: {rows[0]['name']}.")
    if now in found and said:
        return f"{'The microphone is' if kind == 'in' else 'The sound goes to'} {now['name']} already."
    if len(found) == 1 and not _NOT_REAL.search(found[0]["name"]):
        return await use(session, found[0])
    if len(found) == 1:
        raise Question(f"“{found[0]['name']}” is not a real device: it belongs to a program, and there may be no sound if that program is off. Switch to it? Say yes or no.", [("", lambda s: use(s, found[0]))])
    raise Question(f"Which one: {', '.join(r['name'] for r in found[:5])}?", [(r["name"], lambda s, r=r: use(s, r)) for r in found[:5]])


async def devices(kind: str) -> str:
    rows = await _devices(kind)
    now = next((r["name"] for r in rows if r.get("default")), None)
    others = [r["name"] for r in rows if not r.get("default")]
    first = f"{'The microphone is' if kind == 'in' else 'The sound goes to'} {now}." if now else ""
    return f"{first} Also here: {', '.join(others)}.".strip() if others else first or "None."


async def mic(what: str) -> str:
    from . import everyday

    before = await everyday.control("mic", "state")
    reply = before if what == "state" else await everyday.control("mic", what)
    if not reply.get("ok"):
        raise InstantError("Windows finds no microphone.")
    level = round(float(reply.get("level", 0)))
    if what != "state" and (was := round(float(before.get("level", 0)))) != level:
        _did(f"set the microphone to {level}%", lambda: everyday.control("mic", str(was)))
        return f"Microphone at {level}%. It was {was}%.{_UNDO}"
    return f"The microphone is at {level}%{', and muted' if reply.get('muted') else ''}."


# ---------------------------------------------------------------- what runs


def _all_processes() -> dict[int, tuple[str, int, float]]:
    """{pid: (name, bytes of memory, seconds of processor)}, for those Windows
    lets the user see."""
    from ctypes import wintypes as w

    class Counters(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("faults", w.DWORD), *((n, ctypes.c_size_t) for n in ("peak", "working", "a", "b", "c", "d", "pagefile", "peakfile", "private"))]

    k, ps = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
    k.OpenProcess.restype = w.HANDLE
    ids, got = (w.DWORD * 4096)(), w.DWORD()
    ps.EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(got))
    out = {}
    for pid in ids[: got.value // 4]:
        if not pid or not (h := k.OpenProcess(0x1000, False, pid)):
            continue
        try:
            name, size = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
            m, t = Counters(cb=ctypes.sizeof(Counters)), [ctypes.c_uint64() for _ in range(4)]
            if k.QueryFullProcessImageNameW(w.HANDLE(h), 0, name, ctypes.byref(size)) and ps.GetProcessMemoryInfo(w.HANDLE(h), ctypes.byref(m), m.cb):
                k.GetProcessTimes(w.HANDLE(h), *(ctypes.byref(x) for x in t))
                out[pid] = (Path(name.value).stem, m.working, (t[2].value + t[3].value) / 1e7)
        finally:
            k.CloseHandle(w.HANDLE(h))
    return out


_NICE = {"msedgewebview2": "Edge pages inside programs", "explorer": "File Explorer", "steamwebhelper": "Steam", "steam": "Steam", "ollama": "my own model (Ollama)", "llama-server": "my own model (Ollama)", "ollama_llama_server": "my own model (Ollama)", "freefall-app": "Apollo", "apollo": "Apollo", "dwm": "Windows' own drawing", "svchost": "Windows' services", "audiodg": "Windows' sound", "msmpeng": "Windows' antivirus"}  # fmt: skip


def _called(name: str) -> str:
    from .windows_tasks import _PRODUCT

    return _NICE.get(name.casefold()) or _PRODUCT.get(name.casefold()) or (name[:1].upper() + name[1:])


async def busy(what: str) -> str:
    first = await asyncio.to_thread(_all_processes)
    start = time.monotonic()
    await asyncio.sleep(1.0 if what != "memory" else 0)
    last = await asyncio.to_thread(_all_processes) if what != "memory" else first
    passed, cores = max(0.1, time.monotonic() - start), os.cpu_count() or 1
    memory, work = {}, {}
    for pid, (name, size, used) in last.items():
        memory[_called(name)] = memory.get(_called(name), 0) + size
        if pid in first:
            work[_called(name)] = work.get(_called(name), 0) + max(0.0, used - first[pid][2]) / passed / cores * 100
    big = sorted(memory.items(), key=lambda x: -x[1])[:4]
    hard = [(n, p) for n, p in sorted(work.items(), key=lambda x: -x[1])[:3] if p >= 1]
    odd = " Windows' sound should use far less than that. Restarting the PC puts it right." if memory.get("Windows' sound", 0) > 1024**3 else ""
    by_memory = "Most memory: " + ", ".join(f"{n} {s / 1024**3:.1f} GB" for n, s in big) + "." + odd
    by_work = ("Working the most: " + ", ".join(f"{n} {p:.0f}%" for n, p in hard) + ".") if hard else "No program is working hard: the processor is almost idle."
    if what == "memory":
        return by_memory
    if what == "cpu":
        return by_work
    from .pc import memory as free

    return f"{by_work} {by_memory} In all, {(await asyncio.to_thread(free))[:1].lower()}{(await asyncio.to_thread(free))[1:]}"


# ------------------------------------------------------ what starts with Windows


def _starting() -> list[tuple[str, str, bool]]:
    """(name, where it is noted, is it on): the user's own, as Task Manager
    lists them. Those of all users belong to Windows and are only named."""
    import winreg

    def names(root, place: str) -> list[str]:
        try:
            with winreg.OpenKey(root, place) as key:
                return [winreg.EnumValue(key, i)[0] for i in range(winreg.QueryInfoKey(key)[1])]
        except OSError:
            return []

    def on(place: str, name: str) -> bool:
        mark = _value(place, name)
        return not (isinstance(mark, bytes) and mark and mark[0] & 1)  # an odd first byte is "disabled"

    out = [(n, "run is on", on("run is on", n)) for n in names(winreg.HKEY_CURRENT_USER, _PLACES["run"])]
    folder = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
    if folder.is_dir():
        out += [(p.name, "folder is on", on("folder is on", p.name)) for p in folder.iterdir() if p.suffix.casefold() in (".lnk", ".url", ".exe", ".bat", ".cmd")]
    out += [(n, "", True) for n in names(winreg.HKEY_LOCAL_MACHINE, _PLACES["run"])]
    return out


def _start_name(name: str) -> str:
    name = re.sub(r"\.(?:lnk|url|exe|bat|cmd)$|_[0-9A-F]{6,}$|electron\.app\.|com\.(?:\w+\.)?|GoogleChromeAutoLaunch.*", "", name, flags=_I).strip()
    return name or "Chrome"


def starts() -> str:
    rows = _starting()
    on, off = ([_start_name(n) for n, _, is_on in rows if is_on == which] for which in (True, False))
    if not rows:
        return "No program of yours starts with Windows."
    text = f"{len(on)} start with Windows: {', '.join(on)}." if on else "No program starts with Windows."
    return text + (f" Turned off: {', '.join(off)}." if off else "") + (" Say “stop … from starting with Windows”." if on else "")


def start_with(said: str, wanted: bool) -> str:
    from .misheard import likeness

    rows = [(max(likeness(said, _start_name(n)), 1.0 if re.sub(r"\W", "", said.casefold()) in re.sub(r"\W", "", n.casefold()) else 0), n, place, on) for n, place, on in _starting()]
    rows.sort(key=lambda r: -r[0])
    if not rows or rows[0][0] < 0.75:
        raise InstantError(f"“{said}” is not in the list of what starts with Windows. That list has: {', '.join(_start_name(r[1]) for r in rows) or 'nothing'}.")
    _, name, place, on = rows[0]
    nice = _start_name(name)
    if not place:
        raise InstantError(f"{nice} starts for every user of this PC, so only an administrator can change it: in Task Manager, under Startup.")
    if on == wanted:
        return f"{nice} {'already starts' if wanted else 'does not start'} with Windows{'' if wanted else ' already'}."
    was = _value(place, name)

    def put(mark) -> None:
        _store(place, **{name: mark if isinstance(mark, bytes) else bytes([2] + [0] * 11)})

    put(bytes([2 if wanted else 3] + [0] * 11))
    if next((o for n, p, o in _starting() if (n, p) == (name, place)), on) != wanted:
        raise InstantError("Windows did not take the change.")
    _did(f"{'let' if wanted else 'stopped'} {nice} {'start' if wanted else 'from starting'} with Windows", lambda: put(was))
    return f"{nice} {'starts' if wanted else 'no longer starts'} with Windows.{_UNDO}"


# -------------------------------------------------------- network, keyboard, screen


def network() -> str:
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "netsh.exe"
    said = subprocess.run([str(exe), "wlan", "show", "interfaces"], capture_output=True, timeout=8, creationflags=0x08000000).stdout.decode("mbcs" if sys.platform == "win32" else "utf-8", errors="replace")
    name, signal = re.search(r"^\s*SSID\s*:\s*(.+?)\s*$", said, re.M), re.search(r":\s*(\d{1,3})%", said)
    if name:
        return f"You are on the Wi-Fi “{name[1]}”{f', with a signal of {signal[1]}%' if signal else ''}."
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # nothing is sent: only which card would be used
            here = s.getsockname()[0]
    except OSError:
        return "This PC is not connected to a network."
    return f"You are not on Wi-Fi: this PC is connected by cable, at {here}."


_LANGUAGES = {"french": (0x0C,), "français": (0x0C,), "francais": (0x0C,), "canadian": (0x0C0C, 0x1009), "canadian french": (0x0C0C,), "english": (0x09,), "anglais": (0x09,), "us": (0x0409,), "american": (0x0409,), "uk": (0x0809,), "spanish": (0x0A,), "german": (0x07,), "italian": (0x10,), "arabic": (0x01,), "portuguese": (0x16,), "russian": (0x19,)}  # fmt: skip


def keyboard(language: str) -> str | None:
    """The keyboard of the window in front. None: it is not installed."""
    u = _user()
    u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetKeyboardLayout.restype = ctypes.c_void_p
    n = u.GetKeyboardLayoutList(0, None)
    have = (ctypes.c_void_p * n)()
    u.GetKeyboardLayoutList(n, have)
    ids = [int(h or 0) & 0xFFFFFFFF for h in have]
    wanted = _LANGUAGES[language]
    goal = next((h for w in wanted for h in ids if (h & 0xFFFF) == w or w < 0x100 and (h & 0x3FF) == w), None)
    if goal is None:
        return None
    front = ctypes.c_void_p(u.GetForegroundWindow())
    thread = u.GetWindowThreadProcessId(front, None)
    now = lambda: int(u.GetKeyboardLayout(thread) or 0) & 0xFFFFFFFF  # noqa: E731
    was = now()
    if was == goal:
        return f"The keyboard is already {language}."
    signed = goal - (1 << 32) if goal & 0x80000000 else goal
    u.PostMessageW(front, 0x50, None, ctypes.c_void_p(signed))
    for _ in range(20):
        time.sleep(0.03)
        if now() == goal:
            _did(f"switched the keyboard to {language}", lambda: u.PostMessageW(front, 0x50, None, ctypes.c_void_p(was - (1 << 32) if was & 0x80000000 else was)))
            return f"The keyboard is {language} now.{_UNDO}"
    raise InstantError("This window did not take the other keyboard. Click in it, and say it again.")


def _mode():
    from ctypes import wintypes as w

    class Mode(ctypes.Structure):
        _fields_ = [("name", w.WCHAR * 32), ("spec", w.WORD), ("driver", w.WORD), ("size", w.WORD), ("extra", w.WORD), ("fields", w.DWORD), ("x", w.LONG), ("y", w.LONG), ("orientation", w.DWORD), ("fixed", w.DWORD), ("color", w.SHORT), ("duplex", w.SHORT), ("yres", w.SHORT), ("tt", w.SHORT), ("collate", w.SHORT), ("form", w.WCHAR * 32), ("log", w.WORD), ("bits", w.DWORD), ("wide", w.DWORD), ("high", w.DWORD), ("flags", w.DWORD), ("hz", w.DWORD), *((f"r{i}", w.DWORD) for i in range(8))]  # fmt: skip

    m = Mode()
    m.size = ctypes.sizeof(Mode)
    return m


def _modes() -> tuple[tuple[int, int, int], set[tuple[int, int, int]]]:
    u, m, all_, i = _user(), _mode(), set(), 0
    while u.EnumDisplaySettingsW(None, i, ctypes.byref(m)):
        all_.add((m.wide, m.high, m.hz))
        i += 1
    if not u.EnumDisplaySettingsW(None, -1, ctypes.byref(m)):
        raise InstantError("Windows did not say how the screen is set.")
    return (m.wide, m.high, m.hz), all_


def screen_is() -> str:
    (wide, high, hz), have = _modes()
    rates = sorted({r for w, h, r in have if (w, h) == (wide, high)} | {hz})
    sizes = sorted({(w, h) for w, h, _ in have if w >= 1280} - {(wide, high)}, reverse=True)[:4]
    return f"The screen is {wide} by {high}, at {hz} Hz. Windows also lists {', '.join(str(r) for r in rates if r != hz)} Hz, and {', '.join(f'{w} by {h}' for w, h in sizes)}."


# ---------------------------------------------------------- a switch on a page


async def _switch_on_page(session, label: str) -> tuple[dict | None, dict | None]:
    """(the switch, its window) once the page has stopped moving: it slides in,
    and a click on where it was a moment ago goes beside it."""
    from . import onscreen

    before = None
    for _ in range(24):
        rows = await onscreen.look(session)
        item = next((e for e in rows if e.get("role") in ("switch", "button", "checkbox", "toggle") and re.fullmatch(label, " ".join(str(e.get("title") or "").split()), _I)), None)
        if item is not None and before == (item["x"], item["y"]):
            return item, next((e for e in rows if e.get("role") == "window"), None)
        before = item and (item["x"], item["y"])
        await asyncio.sleep(0.12)
    return None, None


async def switch(session, b, page: str, called: str, on: bool) -> str | None:
    """Opens the page and presses its switch; None: the model looks for it."""
    from . import pc, player

    label = next(pattern for p, c, pattern in _SWITCHES.values() if (p, c) == (page, called))
    said = f"{called[:1].upper()}{called[1:]} {'are' if called in ('notifications', 'snapping windows') else 'is'}"
    await asyncio.to_thread(pc._start, f"ms-settings:{page}")
    item, window = await _switch_on_page(session, label)
    if item is None:
        return None
    # Night light has a button there that says what it would do.
    state = _is_on(item) if _is_on(item) is not None or page != "nightlight" else not re.search(r"\bon\b|^activer", str(item["title"]), _I)
    if state is None:
        return None
    if state == on:
        return f"{said} already {'on' if on else 'off'}."
    for _ in range(4):  # under the edge of the window: bring it up
        if window is None or item["y"] + item["h"] <= window["y"] + window["h"] - 4:
            break
        await b.raw([f"scroll {int(window['x'] + window['w'] * 0.6)} {int(window['y'] + window['h'] * 0.6)} 0 300"])
        item, window = await _switch_on_page(session, label)
        if item is None:
            return None
    await player._click(session, b, item)
    for _ in range(3):
        await asyncio.sleep(0.15)
        after, _ = await _switch_on_page(session, label)
        now = None if after is None else _is_on(after) if page != "nightlight" or _is_on(after) is not None else not re.search(r"\bon\b|^activer", str(after["title"]), _I)
        if now == on:
            return f"{said} {'on' if on else 'off'}."
    raise InstantError(f"I pressed the switch for {called}, but it did not change. It is on the page in front.")


def _is_on(item: dict) -> bool | None:
    value = str(item.get("value") or "").casefold()
    return True if value in ("on", "1", "true", "checked", "activé") else False if value in ("off", "0", "false", "unchecked", "désactivé") else None


async def run(session, b, intent: Intent) -> str | None:
    from . import pc
    from . import windows_tasks as tasks

    kind, *more = intent.keys
    if session.mode in {"dry-run", "guide"} and kind not in ("devices", "busy", "starts", "network", "screen is", "when off"):
        return f"I would change Windows' settings: {intent.text}."
    if sys.platform != "win32":
        raise InstantError("That works on Windows only.")
    tasks.check(session)
    if kind in ("page", "switch", "tool"):
        await tasks.aim(session, "Opening Windows' settings" if kind != "tool" else f"Opening {more[1]}")
    if kind == "page":
        page, name, _ = more
        await asyncio.to_thread(pc._start, f"ms-settings:{page}")
        return f"Here are the {name} settings." if name != "about this PC" else "Here is what Windows says about this PC."
    if kind == "tool":
        await asyncio.to_thread(os.startfile, str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / more[0]))
        return f"{more[1]} is open."
    if kind == "switch":
        if more[0] == "clipboard" and not more[2]:
            raise Question("Turning the clipboard history off also forgets what you copied before. Turn it off? Say yes or no.", [("", lambda s: switch(s, b, *more))])
        return await switch(session, b, *more)
    if kind == "device":
        return await device(session, *more)
    if kind == "devices":
        return await devices(*more)
    if kind == "mic":
        return await mic(*more)
    if kind == "busy":
        return await busy(*more)
    if kind == "keyboard":
        said = await asyncio.to_thread(keyboard, *more)
        if said is None:
            await asyncio.to_thread(pc._start, "ms-settings:regionlanguage")
            return f"There is no {more[0]} keyboard on this PC yet. Here is where one is added."
        return said
    if kind in ("screen off", "sleep after"):
        return await asyncio.to_thread(idle, kind, *more)
    return await asyncio.to_thread({"theme": theme, "mouse": mouse, "wheel": wheel, "pointer": pointer, "when off": when_off, "explorer": explorer, "starts": starts, "start with": start_with, "network": network, "screen is": screen_is}[kind], *more)
