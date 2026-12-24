"""Files by voice: "rename this to holiday", "move the last download to my
desktop", "zip these", "undo". What is meant is what is selected in the folder
in front, a file by its name, or the newest one. Everything can be taken back
for ten minutes, and what is deleted goes to the recycle bin, after a yes."""

from __future__ import annotations

import asyncio
import ctypes
import os
import re
import shutil
import sys
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..instant import InstantError, Intent
from . import host
from .questions import Question

_I = re.I
UNDO_S = 600.0

_LEAD = r"(?:(?:now|then|and|please|okay|ok|just|maintenant|puis|et|alors)[\s,]+)*"
_KIND = r"(?:files?|folders?|documents?|fichiers?|dossiers?|downloads?|t[ée]l[ée]chargements?|screenshots?|captures?(?: d'[ée]cran)?|pdfs?|pictures?|photos?|images?|videos?|vid[ée]os?|zips?|archives?|songs?|spreadsheets?|presentations?)"
_NEWEST = rf"(?:the |my |le |la |mon |ma )?(?:very )?(?:last|latest|newest|most recent|recent|derni[èe]re?) (?:(?:thing|one|{_KIND})(?: (?:that )?(?:i|i've|i have|we|j'ai|que j'ai) (?:just )?(?:downloaded|got|saved|took|taken|made|t[ée]l[ée]charg[ée]e?|fait|prise?))?|downloaded (?:file|thing|one)|fichier t[ée]l[ée]charg[ée])"
_THESE = rf"(?:it|this|that|them|these|those|this one|[çc]a|celui[- ]ci|(?:this|that|these|those|the|the selected|the (?:two|three|four|five)|my|ce|cet|cette|ces|le|la|les|mon) (?:selected )?(?:selection|files?|folders?|documents?|fichiers?|dossiers?|items?|things?|pictures?|photos?|images?|videos?)(?: s[ée]lectionn[ée]e?s?)?)"
_CALLED = rf"(?:the |my |a |le |la |mon |ma )?(?:{_KIND} )?(?:called |named |nomm[ée]e? |appel[ée]e? )?[\"“«']?(?P<n>[\w][^\"“”«»<>:|?*\\/]{{0,70}}?)[\"”»']?(?: {_KIND})?"
_DESKTOPS = re.compile(r"\b(?:workspace|desktop|bureau|station) (?:\d|one|two|three|four|five|six|seven|eight|nine)\b", _I)

_RENAME = re.compile(rf"^{_LEAD}(?:(?:rename|renomme[rz]?|change the name of|re-?name) (?P<what>.+?) (?:to|as|into|en|par|with) (?P<new>.+)|(?:rename|renomme)(?: (?:it|this|that|[çc]a|-le))? (?P<new2>(?!it\b|this\b|that\b).+)|(?:call|name|appelle) (?P<what2>(?:this|that|the|my|ce|cet|cette|le|la|mon) {_KIND}|it|this|that) (?P<new3>.+))$", _I)
_MOVE = re.compile(rf"^{_LEAD}(?P<verb>move|transfer|d[ée]place[rz]?|mets|met|put|send|place|bring|copy|copie[rz]?|save a copy of|put a copy of) (?P<what>.+?) (?:back )?(?:to|in|into|inside|on|onto|dans|sur|vers|[àa]|au) (?P<where>(?:the |my |a |le |la |mon |mes |un |les )?.+?)$", _I)
_TWICE = re.compile(rf"^{_LEAD}(?:duplicate|make a (?:copy|duplicate) of|copy|duplique[rz]?|fais une copie de) (?P<what>.+?)(?: here| ici)?$", _I)
_ZIP = re.compile(rf"^{_LEAD}(?:zip|compress|archive|make a zip (?:of|with|from)|compresse[rz]?|zippe[rz]?)(?: up)? (?P<what>.+?)(?: (?:as|into|to|called|named|en) (?:a zip (?:called |named )?)?(?P<new>.+))?$", _I)
_UNZIP = re.compile(rf"^{_LEAD}(?:unzip|un-?compress|decompress|extract|unpack|d[ée]compresse[rz]?|d[ée]zippe[rz]?|extrai[st]) (?P<what>.+?)(?: (?:here|ici))?$", _I)
_DELETE = re.compile(rf"^{_LEAD}(?:delete|remove|trash|bin|throw(?: away)?|get rid of|supprime[rz]?|jette|efface|enl[èe]ve) (?P<what>.+?)(?: away)?$|^{_LEAD}(?:put|move|throw|send|mets|jette) (?P<what2>.+?) (?:in|into|to|dans|[àa]) (?:the |la )?(?:trash|bin|recycle bin|trash can|corbeille|poubelle)$", _I)
_OPEN = re.compile(rf"^{_LEAD}(?:open|show(?: me)?|play|launch|run|ouvre[rz]?|montre[- ]moi|lance) (?P<what>.+?)$", _I)
_SHOW_IT = re.compile(rf"^{_LEAD}(?:where (?:is|did) (?P<what>{_NEWEST}|it|this|that)(?: go| saved?)?|show (?:me )?(?P<what2>{_NEWEST}|it|this file) in (?:the |its |my )?(?:folder|explorer|files?)|open the folder (?:of|with) (?P<what3>{_NEWEST}|it|this file))$", _I)
_SIZE = re.compile(r"^(?:how (?:big|large|heavy) (?:is|are)|what(?:'s| is) the size of|quelle est la taille d[eu]) (?P<what>.+?)$|^how many (?:files|things|items|pictures|documents)(?: (?:are|do i have))?(?: there)?(?: (?:in|here|on) ?(?P<where>.*))?$|^combien de fichiers.*$", _I)
_TIDY = re.compile(r"^(?:sort|organi[sz]e|tidy(?: up)?|clean(?: up)?|arrange|range|trie[rz]?) (?:out )?(?P<where>.+?)(?: (?:by|into|in|par) (?P<how>type|kind|folders?|cat[ée]gor(?:y|ie)|dossiers?))?$", _I)
_ORDER = re.compile(r"^(?:sort|order|arrange|trie[rz]?|classe[rz]?) (?:(?:(?:them|it|this|everything|[çc]a|tout)|(?:the |these |my |all (?:the )?|this |les |ces )?(?:files|folder|things|fichiers|dossier|list|liste)) )?(?:by|par) (?:the )?(?P<by>date|name|size|type|kind|nom|taille|newest|oldest|time)(?: (?:modified|first))?$|^(?:(?:put |show )(?:me )?)?(?:the )?(?P<first>newest|oldest|biggest|largest|smallest|latest)(?: files| ones)? (?:first|on top|at the top)$", _I)
_VIEW = re.compile(r"^(?:(?:show|view|display|switch|change|affiche|mets)(?: (?:me|it|them|this|to|as|the files|the view|les))*(?: (?:in|as|to|with|en))? )?(?:the |a |des )?(?P<how>(?:extra |very )?(?:big|large|huge|medium|small|grandes?|petites?|moyennes?)(?: icons?| ic[ôo]nes?| pictures| thumbnails)|details?(?: view)?|d[ée]tails?|list(?: view)?|liste|tiles?(?: view)?|thumbnails|previews)$", _I)
_SELECT = re.compile(r"^(?:select|pick|choose|highlight|s[ée]lectionne[rz]?) (?:(?:the |les )?first (?P<n>two|three|four|five|six|seven|eight|nine|ten|\d+)(?: files| ones| items)?|all (?:of )?(?:the |my )?(?P<kind>pictures|photos|images|pdfs?|videos|documents|zips?|folders|songs|text files|word (?:files|documents)|excel (?:files|sheets))|tou(?:te)?s les (?P<kind2>images|photos|pdfs?|vid[ée]os|documents|dossiers)|(?P<name>.+?))$", _I)
_UP = re.compile(rf"^{_LEAD}(?:(?:go |move )?(?:back )?up(?: (?:one|a|1))?(?: (?:folder|level|directory))?|(?:go |back )*(?:to )?(?:the )?(?:parent|folder above)(?: (?:folder|directory))?|(?:va |retourne |remonte )*(?:au |dans le )?dossier parent|remonte(?: d'un (?:dossier|niveau))?)$", _I)
_UNDO = re.compile(rf"^{_LEAD}(?:undo(?: (?:it|that|this|the (?:last )?(?:rename|renaming|move|copy|zip|delete|change|thing)))?|put (?:it|them|that|everything) back(?: where (?:it|they) (?:was|were))?|(?:bring|get) (?:it|them|that) back|restore (?:it|them|that|the files?)|take (?:it|that) back|annule(?: [çc]a)?|remets(?:[- ](?:le|les|la))?(?: [oàa][ùu]? .*)?|restaure(?:[- ]le)?)$", _I)
_PATH = re.compile(rf"^{_LEAD}(?:copy|get|give me|copie[rz]?|donne[- ]moi) (?:me )?(?:the |its |this |le |son )?(?:full |file )?(?:path|address|location|chemin|adresse)(?: (?:of|to|de|du) (?P<of>.+))?$", _I)
_WHAT_IS = re.compile(rf"^{_LEAD}(?:what(?:'s| is) (?P<a>this file|this|it)|what kind of file is (?P<b>this|it)|(?:tell me|info(?:rmation)?) about (?:this|the) file|c'est quoi (?:ce fichier|[çc]a))$", _I)
_WHICH = re.compile(r"^(?:which|what|quel)(?: (?:one|file|fichier))?(?: is|'s| est) (?:the |le (?:plus )?)?(?:(?P<newest>newest|latest|most recent|r[ée]cent)|(?P<oldest>oldest|ancien)|(?P<biggest>biggest|largest|heaviest|gros|lourd)|(?P<smallest>smallest|lightest|petit))(?: (?:one|file))?(?: (?:here|in here|in this folder))?$", _I)
_NOT_A_FILE = re.compile(r"\b(?:tabs?|windows?|workspace|messages?|text|word|line|sentence|paragraph|cube|sphere|object|layer|mesh|column|row|cell|bookmark|video call|volume|cursor|mouse|chat|conversation|reminder|timer|note|playlist|queue|cart|list|bold|music|song on|everything i said|calendar)\b", _I)

_TYPES = {
    "Pictures": "jpg jpeg png gif bmp webp svg heic ico tif tiff psd kra",
    "Documents": "pdf doc docx odt rtf txt md xls xlsx ods csv ppt pptx odp epub",
    "Music": "mp3 wav flac ogg m4a aac",
    "Videos": "mp4 mkv mov avi webm",
    "Archives": "zip rar 7z tar gz",
    "Programs": "exe msi msix appx bat",
    "3D": "blend fbx obj stl 3mf fcstd step gltf glb",
}
_GROUP = {e: k for k, es in _TYPES.items() for e in es.split()}
_KINDS = {
    "pictures": "Pictures", "photos": "Pictures", "images": "Pictures", "videos": "Videos", "vidéos": "Videos", "documents": "Documents", "songs": "Music", "zip": "Archives", "zips": "Archives",
}  # fmt: skip
_COUNT = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}


@dataclass
class Done:
    text: str  # "renamed “a” to “b”"
    back: Callable[[], object]
    paths: list[Path]
    at: float


_done: list[Done] = []


def _did(text: str, back: Callable[[], object], paths: list[Path]) -> None:
    _done.append(Done(text, back, paths, time.monotonic()))
    del _done[:-20]


def undoes(text: str) -> bool:
    """"Undo", and the last thing done was to a file."""
    from . import rewrite

    if not _done or time.monotonic() - _done[-1].at > UNDO_S or not _UNDO.match(_plain(text)):
        return False
    return not rewrite._last or _done[-1].at > rewrite._last[0]


def _plain(text: str) -> str:
    return " ".join(text.replace("’", "'").split()).strip(" .!?")


def _quiet(name: str) -> str:
    """A spoken name: "my file underscore two dot txt"."""
    name = re.sub(r"\s*\bunderscore\b\s*", "_", name, flags=_I)
    name = re.sub(r"\s+(?:dot|point)\s+(\w{2,5})$", r".\1", name, flags=_I)
    name = re.sub(r"\s*\b(?:dash|hyphen|tiret)\b\s*", "-", name, flags=_I)
    return name.strip(" .\"“”«»'")


# ----------------------------------------------------------------- what is meant


def _is_ours(what: str, app: str) -> bool:
    """The thing named is a file for sure, also outside of a folder."""
    if _NOT_A_FILE.search(what):
        return False
    if re.fullmatch(_NEWEST, what, _I) or re.search(r"\.\w{2,5}$", what):
        return True
    in_folder = bool(re.search(r"explorer", app or "", _I))
    if re.fullmatch(_THESE, what, _I):
        return in_folder or bool(_done) and time.monotonic() - _done[-1].at < 90  # "this file" in an editor is not ours
    return in_folder or bool(re.search(r"\b(?:file|folder|document|fichier|dossier|download|screenshot|pdf)s?\b", what, _I))


def _known_place(where: str) -> str | None:
    from .extras import _FOLDERS

    name = re.sub(r"^(?:the |my |le |la |mon |mes |les |du |au )+", "", where.casefold()).removesuffix(" folder").removeprefix("dossier ").strip()
    return name if name in _FOLDERS else None


_BACK = re.compile(
    rf"{_LEAD}(?:(?:go|take me|bring me)(?: me)? back(?: (?:one|a) (?:folder|step)| to (?:the (?:folder|one) (?:before|i was in)|where i was|the (?:previous|last) folder))?|back|(?:the )?previous folder|reviens(?: en arri[èe]re)?|retour|retourne en arri[èe]re|(?:le )?dossier (?:pr[ée]c[ée]dent|d'avant)"
    r"|(?P<on>go forward(?: again)?|forward|(?:the )?next folder|avance|(?:le )?dossier suivant))[\s.!?]*$",
    _I,
)


def match(own: str, app: str | None = None) -> Intent | None:
    """`own` in the user's letters. None: not about files."""
    own = _plain(own)
    app = app or ""
    in_folder = bool(re.search(r"explorer", app, _I))
    act = lambda name, *args: Intent("pc", text="extra", keys=("file", name, *(a or "" for a in args)))  # noqa: E731
    if undoes(own):
        return act("undo")
    if re.search(r"explorer", app or "", _I) and _UNDO.match(own) and not re.search(r"\btext\b", own, _I):
        return act("nothing to undo")
    if m := _SHOW_IT.match(own):
        return act("show", m["what"] or m["what2"] or m["what3"])
    if m := _RENAME.match(own):
        what, new = m["what"] or m["what2"] or "it", m["new"] or m["new2"] or m["new3"]
        if m["what"] is None and m["new2"] and re.match(r"(?:the|my|this|a|le|la|mon) ", new, _I):
            return None  # "rename the file": to what?
        return act("rename", what, _quiet(new)) if _is_ours(what, app) else None
    if m := _DELETE.match(own):
        what = m["what"] or m["what2"]
        return act("delete", what) if _is_ours(what, app) and not re.search(r"\b(?:bin|corbeille)\b", what, _I) else None
    if (m := _MOVE.match(own)) and not _DESKTOPS.search(own):
        what, where = m["what"], m["where"]
        if _is_ours(what, app) and (in_folder or _known_place(where) or re.search(r"\b(?:folder|dossier)\b", where, _I)):
            return act("copy" if re.match(r"cop|save|put a copy", m["verb"], _I) else "move", what, where)
    if (m := _ZIP.match(own)) and _is_ours(m["what"], app):
        return act("zip", m["what"], _quiet(m["new"] or ""))
    if (m := _UNZIP.match(own)) and (_is_ours(m["what"], app) or re.search(r"\bzip\b", m["what"], _I)):
        return act("unzip", m["what"])
    if in_folder:  # ordinary words of a day with files (2026-12-24): "copy the path" made a second file
        if m := _PATH.match(own):
            return act("path", "this folder" if re.search(r"folder|dossier", m["of"] or "", _I) else "it")
        if m := _WHAT_IS.match(own):
            return act("about", m["a"] or m["b"])
        if m := _WHICH.match(own):
            return act("which", next(k for k in ("newest", "oldest", "biggest", "smallest") if m[k]))
        if m := re.fullmatch(rf"{_LEAD}show(?: me)? (?:the |my )?(?P<k>biggest|largest|smallest|newest|latest|oldest) (?:files|ones|things)", own, _I):
            return act("sort", m["k"].casefold())
        if m := re.fullmatch(rf"{_LEAD}(?:make|show) (?:the |these |my )?(?:icons|pictures|thumbnails|files) (?:a (?:bit|little) |much )?(?P<k>bigger|larger|smaller)", own, _I):
            return act("view", "small icons" if m["k"].casefold() == "smaller" else "extra large icons")
        if (m := re.fullmatch(rf"{_LEAD}(?:search|look)(?: here| in here)? for (?P<x>.{{2,60}}?)(?: (?:in )?here| in this folder)?", own, _I)) and not re.search(r"\b(?:on|sur) (?:the (?:web|internet)|google|youtube|you tube)\b", own, _I):
            return Intent("pc", text="extra", keys=("find file", m["x"]))
    if (m := _TWICE.match(own)) and _is_ours(m["what"], app) and not re.match(rf"^{_LEAD}copy (?:it|this|that|them|these)$", own, _I):
        return act("twice", m["what"])
    if (m := _TIDY.match(own)) and (place := _known_place(m["where"]) or (in_folder and re.fullmatch(r"(?:this|the|ce) (?:folder|dossier)|here|it", m["where"], _I) and m["how"] and "here")) and not _ORDER.match(own):
        return act("tidy", place)
    if in_folder:
        if _UP.match(own):
            return act("up")
        if m := _BACK.match(own):
            # Its own button (onscreen.go_through_history): Alt+Left belongs to
            # the window manager. With nowhere to go it took 5.8 s of the model
            # to say something about "element #13".
            return Intent("press", keys=("option", "right" if m["on"] else "left"))
        if m := _ORDER.match(own):
            return act("sort", (m["by"] or m["first"]).casefold())
        if m := _VIEW.match(own):
            return act("view", m["how"].casefold())
        if m := _SELECT.match(own):
            if m["name"] and re.fullmatch(r"(?:it|this|that|all(?: of (?:it|them))?|everything|tout|all (?:the )?files|the text)", m["name"], _I):
                return None
            return act("select", (m["n"] or "").casefold(), (m["kind"] or m["kind2"] or "").casefold(), m["name"] or "")
    if m := _SIZE.match(own):
        what = m["what"] or ""
        if what and _is_ours(what, app) or not what and (in_folder or _known_place(m["where"] or "")):
            return act("size", what, m["where"] or "")
    if m := _OPEN.match(own):
        what = m["what"]
        if re.fullmatch(_NEWEST, what, _I) and not re.fullmatch(r"(?:the |my )?(?:last|latest|most recent) (?:file|document)", what, _I):
            return act("open", what)
        if re.search(r"\.\w{2,5}$", what) and not re.search(r"\.(?:com|org|net|fr|io|ca|gg|tv|app|dev|ai)$", what, _I):
            return act("open", what)
        if (m := re.fullmatch(rf"(?:the |my |le |mon |a )?(?:file|document|pdf|picture|photo|spreadsheet|fichier) (?:called |named |nomm[ée] )?(?P<n>[\w].{{1,60}})", what, _I)) and not re.match(r"(?:explorer|manager|menu)\b", m["n"], _I):
            return act("open", what)
        from . import misheard

        if in_folder and not _NOT_A_FILE.search(what) and len(what.split()) <= 6 and not re.search(r"\b(?:and|then|et|puis|in|on|dans|sur)\b", what, _I) and not misheard.app_called(re.sub(r"^(?:the|my|le|la|mon|ma) ", "", what, flags=_I)) and not _known_place(what):
            return act("open here", what)  # "open the invoice", with invoice.pdf in this folder
    return None


# ------------------------------------------------------------------- finding


def _front_folder_handle() -> int:
    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = ctypes.c_void_p
    return int(user.GetForegroundWindow() or 0)


def _typed_over_a_folder(handle: int) -> bool:
    """His own window is in front: the request was typed there, and is about
    the folder behind it."""
    from .games import program

    return bool(re.search(r"(?:apollo|freefall)[^\\/]*\.exe$", program(handle) or "", _I))


async def _look(handle: int = 0) -> tuple[Path | None, list[Path], int]:
    """(the folder that is open in front, what is selected there, its window)."""
    handle = handle or _front_folder_handle()
    try:
        seen = await host.ask("explorer.look", handle=handle)
    except host.Refused:
        if not _typed_over_a_folder(handle):
            return None, [], 0
        try:
            seen = await host.ask("explorer.look", handle=0)
        except host.Refused:
            return None, [], 0
    handle = int(seen.get("handle") or handle)
    _sorted[handle] = str(seen.get("sort") or "")
    folder = str(seen.get("folder") or "")
    selected = seen.get("selected") or []
    return (Path(folder) if re.match(r"[A-Za-z]:\\|\\\\", folder) else None), [Path(p) for p in ([selected] if isinstance(selected, str) else selected) if re.match(r"[A-Za-z]:\\|\\\\", str(p))], handle


def _roots() -> list[Path]:
    env = os.environ
    return [Path(p) for p in (env.get("SystemRoot"), env.get("ProgramFiles"), env.get("ProgramFiles(x86)"), env.get("ProgramData"), env.get("APPDATA"), env.get("LOCALAPPDATA")) if p]


def _allowed(path: Path) -> Path:
    """Never a part of Windows, a program, or a whole drive."""
    path = Path(os.path.abspath(path))
    if len(path.parts) < 2 or path == Path.home() or path.parent == Path.home() and path.is_dir() or any(path == r or r in path.parents for r in _roots()):
        raise InstantError(f"“{path.name or path}” belongs to Windows or to a program, so I leave it alone.")
    if not path.exists():
        raise InstantError(f"“{path.name}” is not there any more.")
    return path


def _newest(what: str) -> Path:
    from . import extras

    if re.search(r"screen ?shot|capture", what, _I):
        folders, group = [extras._known("pictures") / n for n in ("Screenshots", "Captures d’écran", "Captures d'écran", "Apollo", "")], "Pictures"
    else:
        folders, group = [extras._known("downloads")], next((k for w, k in _KINDS.items() if re.search(rf"\b{w[:-1]}", what, _I)), "Documents" if re.search(r"\bpdf\b", what, _I) else "")
    if group == "Documents" and not re.search(r"pdf", what, _I):
        group = ""  # "the last document I downloaded" may be anything
    best = None
    for folder in folders:
        try:
            for p in folder.iterdir():
                if p.name.startswith((".", "~")) or p.suffix.lower() in (".crdownload", ".part", ".tmp", ".ini", ".partial") or group and _GROUP.get(p.suffix.lower().lstrip(".")) != group:
                    continue
                if "pdf" in what.casefold() and p.suffix.lower() != ".pdf":
                    continue
                at = max(p.stat().st_mtime, p.stat().st_ctime)
                if best is None or at > best[0]:
                    best = at, p
        except OSError:
            continue
        if best is not None:
            break
    if best is None:
        raise InstantError("I found nothing like that in your Downloads folder." if "Screenshots" not in str(folders[0]) else "I found no screenshot in your Pictures folder.")
    return best[1]


def _alike(said: str, name: str) -> float:
    """How surely a file is the one that was said: "budget" is "Budget 2026.xlsx"."""
    from . import sight

    spaced = re.sub(r"[_\-.]+", " ", Path(name).stem)
    said_ext = re.search(r"\.(\w{2,5})$", said)
    if said_ext and Path(name).suffix.lower() != f".{said_ext[1].lower()}":
        return 0.0
    bare = re.sub(r"\.\w{2,5}$", "", said) if said_ext else said
    bare = re.sub(r"[_\-]+", " ", bare)
    if bare.casefold() == spaced.casefold():
        return 1.0
    return sight.likeness(bare, spaced)


def _by_name(name: str, folder: Path | None, folders_only: bool = False) -> list[Path]:
    """Files called that, the likeliest first: here, then where one keeps them."""
    from . import extras

    if folder is not None and (exact := folder / name).exists() and re.fullmatch(r"[^\\/:*?\"<>|]+", name):
        return [exact]
    places = [(folder, 1)] if folder is not None else []
    for known in ("desktop", "downloads", "documents", "pictures"):
        if (p := extras._known(known)) not in [q for q, _ in places]:
            places.append((p, 3 if known != "downloads" else 1))
    end = time.monotonic() + 2.5
    for place, deep in places:
        found: list[tuple[float, float, Path]] = []
        level = [place]
        for _ in range(deep):
            below = []
            for at in level[:300]:
                try:
                    for p in at.iterdir():
                        if p.name.startswith((".", "~$")) or p.suffix.lower() == ".ini" or time.monotonic() > end:
                            continue
                        is_dir = p.is_dir()
                        if is_dir:
                            below.append(p)
                        if folders_only and not is_dir:
                            continue
                        if (sure := _alike(name, p.name if not is_dir else p.name + ".")) >= 0.78:
                            found.append((sure, p.stat().st_mtime, p))
                except OSError:
                    continue
            level = below
        if found:
            found.sort(key=lambda f: (-round(f[0], 2), -f[1]))
            return [p for s, _, p in found if s > found[0][0] - 0.03][:6]
    return []


async def _meant(session, what: str, again) -> tuple[list[Path], int]:
    """The files that `what` names, and the folder window in front."""
    folder, selected, handle = await _look()
    if re.fullmatch(_NEWEST, what, _I):
        return [_allowed(await asyncio.to_thread(_newest, what))], handle
    if re.fullmatch(_THESE, what, _I):
        if selected:
            if re.search(r"\b(?:folder|dossier)\b", what, _I) and not any(p.is_dir() for p in selected) and folder is not None:
                return [_allowed(folder)], handle
            return [_allowed(p) for p in selected], handle
        if _done and time.monotonic() - _done[-1].at < 300 and (there := [p for p in _done[-1].paths if p.exists()]):
            return [_allowed(p) for p in there], handle  # "now move it to the desktop"
        if folder is not None and re.search(r"\b(?:folder|dossier)\b", what, _I):
            return [_allowed(folder)], handle
        raise InstantError("Which file? Click it once, or say its name." if folder is not None else "I see no folder in front. Say the name of the file, or open its folder.")
    name = re.fullmatch(_CALLED, what, _I)
    name = _quiet(name["n"] if name else what)
    found = await asyncio.to_thread(_by_name, name, folder, bool(re.search(r"\b(?:folder|dossier)\b", what, _I)))
    if not found:
        raise InstantError(f"I found no file called “{name}” {'here, ' if folder else ''}on your desktop, in your documents or in your downloads.")
    if len(found) > 1 and _alike(name, found[0].name) < 1.0:
        shown = found[:4]
        listed = " ".join(f"{i}. {p.name} ({p.parent.name})." for i, p in enumerate(shown, 1))
        raise Question(f"Which one? {listed} Say its number or “no”.", [(p.name, lambda s, p=p: again([p])) for p in shown])
    return [_allowed(found[0])], handle


_sorted: dict[int, str] = {}  # how a folder window is sorted: "the first three" are the first ones there


def _in_order(paths: list[Path], by: str) -> list[Path]:
    """As the folder shows them, folders first except by date."""
    key = {"DateModified": lambda p: p.stat().st_mtime, "Size": lambda p: 0 if p.is_dir() else p.stat().st_size, "ItemTypeText": lambda p: p.suffix.casefold()}.get((re.search(r"System\.(\w+)", by) or ["", ""])[1], lambda p: 0)
    numbers = lambda p: [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.findall(r"\d+|\D+", p.name.casefold())]  # noqa: E731
    paths = sorted(sorted(paths, key=numbers), key=key, reverse="-System" in by)
    return paths if "DateModified" in by else sorted(paths, key=lambda p: not p.is_dir())


def _names(paths: list[Path]) -> str:
    return f"“{paths[0].name}”" if len(paths) == 1 else f"{len(paths)} files"


def _free(path: Path) -> Path:
    """`path`, or "name (2)" when that is taken."""
    n, first = 2, path
    while path.exists():
        path = first.with_name(f"{first.stem} ({n}){first.suffix}" if first.suffix else f"{first.name} ({n})")
        n += 1
    return path


def _good_name(name: str) -> str:
    if not name or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name):
        raise InstantError(f"Windows does not allow the name “{name}”.")
    return name


# --------------------------------------------------------------------- doing


def _rename(path: Path, new: str) -> str:
    new = _good_name(new)
    if path.is_file() and path.suffix and not re.search(r"\.\w{2,5}$", new):
        new += path.suffix
    if new == path.name:
        return "It has that name already."
    goal = path.with_name(new)
    if goal.exists() and goal.name.casefold() != path.name.casefold():
        raise InstantError(f"There is already a “{new}” here.")
    old = path.name
    path.rename(goal)
    _did(f"renamed “{old}” to “{new}”", lambda: goal.rename(goal.with_name(old)), [goal])
    return f"“{old}” is called “{new}” now."


def _transfer(paths: list[Path], to: Path, copy: bool) -> str:
    done: list[tuple[Path, Path]] = []
    for p in paths:
        if to == p or p in to.parents:
            raise InstantError("A folder can't go into itself.")
        if not copy and p.parent == to:
            continue
        goal = _free(to / p.name)
        if copy:
            shutil.copytree(p, goal) if p.is_dir() else shutil.copy2(p, goal)
        else:
            shutil.move(str(p), str(goal))
        done.append((p, goal))
    if not done:
        return f"{'It is' if len(paths) == 1 else 'They are'} there already."

    def back():
        for was, now in reversed(done):
            if copy:
                _to_bin([now])
            else:
                was.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(now), str(_free(was)))

    _did(f"{'copied' if copy else 'moved'} {_names(paths)} to {to.name}", back, [g for _, g in done])
    return f"{'Copied' if copy else 'Moved'} {_names(paths)} to {to.name or to}."


def _zip(paths: list[Path], new: str) -> str:
    base = _good_name(re.sub(r"\.zip$", "", new, flags=_I) or (paths[0].stem if len(paths) == 1 else paths[0].parent.name or "files"))
    goal = _free(paths[0].parent / f"{base}.zip")
    with zipfile.ZipFile(goal, "w", zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            if p.is_dir():
                for f in p.rglob("*"):
                    if f != goal:
                        z.write(f, Path(p.name) / f.relative_to(p))
            else:
                z.write(p, p.name)
    _did(f"made {goal.name}", lambda: _to_bin([goal]), [goal])
    return f"Here is “{goal.name}”, {_size(goal.stat().st_size)}."


def _unzip(path: Path) -> str:
    if path.suffix.lower() != ".zip":
        raise InstantError(f"I can open zip files. “{path.name}” is another kind.")
    goal = _free(path.with_suffix(""))
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if any(Path(n).is_absolute() or ".." in Path(n).parts or ":" in n for n in names):
            raise InstantError("That archive wants to write outside of its folder, so I leave it closed.")
        if sum(i.file_size for i in z.infolist()) > shutil.disk_usage(path.parent).free * 0.9:
            raise InstantError("There is not enough room on that disk for what is in it.")
        z.extractall(goal)
    _did(f"extracted {path.name}", lambda: _to_bin([goal]), [goal])
    count = len([n for n in names if not n.endswith("/")])
    return f"Extracted into the folder “{goal.name}”: {count} file{'s' * (count != 1)}."


class _FileOp(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("func", ctypes.c_uint), ("src", ctypes.c_wchar_p), ("dst", ctypes.c_wchar_p), ("flags", ctypes.c_ushort), ("aborted", ctypes.c_int), ("maps", ctypes.c_void_p), ("title", ctypes.c_wchar_p)]


def _to_bin(paths: list[Path]) -> None:
    """Into the recycle bin, never gone at once."""
    # Delete; to the bin, without windows of its own, and no "it is too big: delete for good?" passed over.
    names = ctypes.create_unicode_buffer("\0".join(str(p) for p in paths) + "\0\0")
    op = _FileOp(None, 3, ctypes.cast(names, ctypes.c_wchar_p), None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, 0, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if code or op.aborted or any(p.exists() for p in paths):
        raise InstantError("Windows did not put it in the recycle bin. It may be open in a program.")


def _size(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("bytes", "KB") or n >= 10 else f"{n:.1f} {unit}"
        n /= 1024
    return ""


def _weigh(path: Path) -> tuple[int, int]:
    if path.is_file():
        return path.stat().st_size, 1
    total = count = 0
    end = time.monotonic() + 6
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.stat(os.path.join(root, f)).st_size
                count += 1
            except OSError:
                pass
        if time.monotonic() > end:
            break
    return total, count


def _plan(folder: Path) -> dict[str, list[Path]]:
    out: dict[str, list[Path]] = {}
    for p in folder.iterdir():
        if p.is_file() and not p.name.startswith((".", "~")) and p.suffix.lower() not in (".ini", ".crdownload", ".part", ".tmp", ".lnk", ".url"):
            out.setdefault(_GROUP.get(p.suffix.lower().lstrip("."), "Other"), []).append(p)
    return out


async def _place_for(where: str, folder: Path | None, move) -> Path:
    """The folder a file goes to, by what it was called. Question: it is not
    there, shall I make it?"""
    from . import extras

    where = _plain(where)
    if name := _known_place(where):
        return extras._known(name)
    if re.fullmatch(r"here|ici|this folder|ce dossier", where, _I) and folder is not None:
        return folder
    new = re.fullmatch(r"(?:a |un )?(?:new |nouveau )?(?:folder|dossier) (?:called |named |nomm[ée] |appel[ée] )(?P<n>.+)|(?:a |un )(?:new |nouveau )(?:folder|dossier)", where, _I)
    name = _quiet(new["n"] or "New folder") if new else _quiet(re.sub(r"^(?:the |my |a |le |mon |un )?(?:folder |dossier )?(?:called |named |nomm[ée] )?|(?: folder| dossier)$", "", where, flags=_I))
    base = folder or extras._known("desktop")
    if not new or not re.search(r"\bnew\b|\bnouveau\b", where, _I):
        found = await asyncio.to_thread(_by_name, name, folder, True)
        if found:
            return found[0]
        if not new:
            goal = base / _good_name(name)

            async def make(_session):
                goal.mkdir(exist_ok=True)
                return await move(goal)

            raise Question(f"I see no folder called “{name}”. Shall I make it in {base.name}? Say yes or no.", [("", make)])
    goal = _free(base / _good_name(name))
    goal.mkdir()
    return goal


async def _show(handle: int, paths: list[Path]) -> None:
    """The result is selected in the folder in front, when it lies there."""
    if not handle:
        return
    try:
        await asyncio.sleep(0.25)  # Explorer notices a new name by itself
        await host.ask("explorer.select", handle=handle, names=[p.name for p in paths[:50]])
    except InstantError:
        pass


async def run(session, name: str, *args: str) -> str | None:
    from . import extras
    from . import windows_tasks as tasks

    if sys.platform != "win32":
        raise InstantError("That works on Windows only.")
    tasks.check(session)

    async def with_these(paths: list[Path], handle: int = 0) -> str:
        """The act on files that are known now."""
        try:
            if name == "rename":
                if len(paths) > 1:
                    raise InstantError(f"{len(paths)} files are selected. Select the one that gets the name “{args[1]}”.")
                said = await asyncio.to_thread(_rename, paths[0], args[1])
            elif name in ("move", "copy"):
                folder, _, _ = await _look(handle)

                async def go(to: Path) -> str:
                    return await asyncio.to_thread(_transfer, paths, to, name == "copy")

                said = await go(await _place_for(args[1], folder, go))
            elif name == "twice":
                said = await asyncio.to_thread(_transfer, paths, paths[0].parent, True)
            elif name == "zip":
                said = await asyncio.to_thread(_zip, paths, args[1])
            elif name == "unzip":
                said = await asyncio.to_thread(_unzip, paths[0])
            elif name == "open":
                await tasks.aim(session, f"Opening {paths[0].name}")
                await asyncio.to_thread(os.startfile, paths[0])
                return f"Opening “{paths[0].name}”."
            elif name == "show":
                await asyncio.to_thread(os.startfile, paths[0].parent)
                await asyncio.sleep(1.0)
                await _show(_front_folder_handle(), paths)
                return f"“{paths[0].name}” is in {paths[0].parent.name}."
            elif name == "path":
                from . import comfort

                await asyncio.to_thread(comfort.put, "\n".join(str(p) for p in paths))
                return f"The path of {_names(paths)} is copied."
            elif name == "about":
                p = paths[0]
                total, count = await asyncio.to_thread(_weigh, p)
                kind = "a folder" if p.is_dir() else next((f"{'an' if k[0] in 'AEIOU' else 'a'} {k.lower().removesuffix('s')}" for k, ends in _TYPES.items() if p.suffix.lower().lstrip(".") in ends.split()), f"a {p.suffix.lstrip('.').upper()} file" if p.suffix else "a file")
                return f"{_names(paths[:1])} is {kind}, {_size(total)}{f' in {count} files' if count > 1 else ''}, last changed on {time.strftime('%d %B %Y at %H:%M', time.localtime(p.stat().st_mtime))}."
            elif name == "size":
                total, count = map(sum, zip(*[await asyncio.to_thread(_weigh, p) for p in paths], strict=True))
                return f"{_names(paths)}: {_size(total)}{f' in {count} files' if count > 1 else ''}."
            else:
                raise InstantError("I can't do that with files yet.")
        except PermissionError as exc:
            raise InstantError(f"Windows does not let me: {_names(paths)} may be open in a program.") from exc
        except zipfile.BadZipFile as exc:
            raise InstantError("That zip file is damaged.") from exc
        except OSError as exc:
            raise InstantError(f"Windows did not do it: {exc.strerror or exc}.") from exc
        await _show(handle, _done[-1].paths if _done else paths)
        return f"{said} Say “undo” to take it back." if _done and time.monotonic() - _done[-1].at < 5 else said

    if name == "nothing to undo":
        # Explorer's own undo takes back the last thing done to any file, days
        # ago perhaps, and does not say which (2026-12-23).
        return "I have nothing of mine to take back here. Explorer can undo the last thing done to a file, but it does not say what that was. If you want it, say “press control Z”."
    if name == "undo":
        last = _done.pop()
        try:
            again = last.back()
            if asyncio.iscoroutine(again):
                await again
        except OSError as exc:
            raise InstantError(f"I could not take that back: {exc.strerror or exc}.") from exc
        return f"Taken back: I had {last.text}."
    if name == "delete":

        async def ask(paths: list[Path], handle: int = 0) -> str:
            async def sure(asked_of):
                tasks.check(asked_of)
                await asyncio.to_thread(_to_bin, paths)
                _did(f"deleted {_names(paths)}", lambda: host.ask("bin.restore", paths=[str(p) for p in paths]), paths)
                return f"{_names(paths)} {'is' if len(paths) == 1 else 'are'} in the recycle bin. Say “undo” to get {'it' if len(paths) == 1 else 'them'} back."

            where = f" from {paths[0].parent.name}" if paths[0].parent.name else ""
            raise Question(f"Put {_names(paths)}{where} in the recycle bin? Say yes or no.", [("", sure)])

        return await ask(*await _meant(session, args[0], ask))
    if name == "tidy":
        folder, _, handle = await _look()
        place = folder if args[0] == "here" else extras._known(args[0])
        if place is None:
            raise InstantError("I see no folder in front.")
        plan = await asyncio.to_thread(_plan, place)
        count = sum(map(len, plan.values()))
        if count < 2:
            return f"{place.name} is tidy already."

        async def sure(asked_of):
            tasks.check(asked_of)
            moved = []

            def work():
                for group, paths in plan.items():
                    to = place / group
                    to.mkdir(exist_ok=True)
                    for p in paths:
                        if p.exists():
                            goal = _free(to / p.name)
                            shutil.move(str(p), str(goal))
                            moved.append((p, goal))

            def back():
                for was, now in reversed(moved):
                    shutil.move(str(now), str(was))
                for group in plan:
                    try:
                        (place / group).rmdir()
                    except OSError:
                        pass

            try:
                await asyncio.to_thread(work)
            except OSError as exc:
                _did(f"sorted a part of {place.name}", back, [])
                raise InstantError(f"I stopped halfway, a file is in use: {exc.strerror}. Say “undo” to take it back.") from exc
            _did(f"sorted {place.name}", back, [])
            return f"{len(moved)} files are in {len(plan)} folders now. Say “undo” to take it back."

        listed = ", ".join(f"{g} ({len(p)})" for g, p in sorted(plan.items(), key=lambda g: -len(g[1])))
        raise Question(f"Put the {count} files of {place.name} into folders by kind: {listed}? Say yes or no.", [("", sure)])
    if name == "up":
        folder, _, handle = await _look()
        if folder is None or folder.parent == folder:
            raise InstantError("There is nothing above this." if folder else "I see no folder in front.")
        await host.ask("explorer.go", handle=handle, path=str(folder.parent))
        return f"This is {folder.parent.name or folder.parent}."
    if name in ("sort", "view", "select"):
        folder, _, handle = await _look()
        if not handle:
            raise InstantError("I see no folder in front.")
        if name == "sort":
            by = args[0]
            column = {"name": "+System.ItemNameDisplay", "nom": "+System.ItemNameDisplay", "size": "-System.Size", "taille": "-System.Size", "biggest": "-System.Size", "largest": "-System.Size", "smallest": "+System.Size", "type": "+System.ItemTypeText", "kind": "+System.ItemTypeText", "oldest": "+System.DateModified"}.get(by, "-System.DateModified")
            _sorted[handle] = str(await host.ask("explorer.sort", handle=handle, by=f"prop:{column};") or "")
            return {"+System.ItemNameDisplay": "Sorted by name.", "-System.Size": "The biggest first.", "+System.Size": "The smallest first.", "+System.ItemTypeText": "Sorted by kind.", "+System.DateModified": "The oldest first."}.get(column, "The newest first.")
        if name == "view":
            how = args[0]
            mode, size = (4, 0) if "detail" in how or "détail" in how else (3, 0) if how.startswith("list") else (6, 0) if "tile" in how else (1, 256) if re.search("extra|very|huge", how) else (1, 48) if re.search("medium|moyen", how) else (1, 16) if re.search("small|petit", how) else (1, 96)
            await host.ask("explorer.view", handle=handle, mode=mode, size=size)
            return "Done."
        count, kind, called = args
        if folder is None:
            raise InstantError("I can't select there.")
        there = _in_order([p for p in folder.iterdir() if not p.name.startswith((".", "~")) and p.suffix.lower() != ".ini"], _sorted.get(handle, ""))
        if count:
            names = [p.name for p in there][: _COUNT.get(count) or int(count) if count.isdigit() or count in _COUNT else 1]
        elif kind:
            wanted = {"pdf": ("pdf",), "pdfs": ("pdf",), "text files": ("txt", "md"), "word files": ("doc", "docx"), "word documents": ("doc", "docx"), "excel files": ("xls", "xlsx", "csv"), "excel sheets": ("xls", "xlsx", "csv")}.get(kind) or tuple(e for e, g in _GROUP.items() if g == _KINDS.get(kind))
            names = [p.name for p in there if p.is_dir()] if kind in ("folders", "dossiers") else [p.name for p in there if p.suffix.lower().lstrip(".") in wanted]
        else:
            found = [p for p in await asyncio.to_thread(_by_name, _quiet((re.fullmatch(_CALLED, called, _I) or {"n": called})["n"]), folder) if p.parent == folder]
            if not found:
                return None  # what the program shows may have that name: the pilot looks
            names = [found[0].name]
        if not names:
            raise InstantError(f"There are no {kind} here.")
        n = await host.ask("explorer.select", handle=handle, names=names[:300])
        return f"“{names[0]}” is selected." if n == 1 else f"{n} are selected."
    if name == "open here":
        folder, selected, handle = await _look()
        what = _quiet((re.fullmatch(_CALLED, args[0], _I) or {"n": args[0]})["n"])
        if re.fullmatch(_THESE, args[0], _I):
            found = selected
        else:
            found = [p for p in await asyncio.to_thread(_by_name, what, folder) if p.parent == folder] if folder is not None else []
        if not found:
            return None  # a program, or something else that shows: the pilot looks
        if found[0].is_dir():
            await host.ask("explorer.go", handle=handle, path=str(found[0]))
        else:
            await asyncio.to_thread(os.startfile, found[0])
        return f"Opening “{found[0].name}”."
    if name == "which":
        folder, _, handle = await _look()
        there = [p for p in folder.iterdir() if p.is_file() and not p.name.startswith((".", "~")) and p.suffix.lower() != ".ini"] if folder is not None else []
        if not there:
            raise InstantError("There are no files in front.")
        key = (lambda p: p.stat().st_mtime) if args[0] in ("newest", "oldest") else (lambda p: p.stat().st_size)
        best = (max if args[0] in ("newest", "biggest") else min)(there, key=key)
        await host.ask("explorer.select", handle=handle, names=[best.name])
        return f"“{best.name}”, " + (f"from {time.strftime('%d %B %Y at %H:%M', time.localtime(best.stat().st_mtime))}." if args[0] in ("newest", "oldest") else f"{_size(best.stat().st_size)}.")
    if name == "path" and args[0] == "this folder":
        from . import comfort

        folder, _, _ = await _look()
        if folder is None:
            raise InstantError("I see no folder in front.")
        await asyncio.to_thread(comfort.put, str(folder))
        return "The path of this folder is copied."
    if name == "size" and not args[0]:
        folder, _, _ = await _look()
        place = extras._known(p) if (p := _known_place(args[1])) else folder
        if place is None:
            raise InstantError("I see no folder in front.")
        files = [p for p in place.iterdir() if not p.name.startswith(".") and p.suffix.lower() != ".ini"]
        dirs = sum(p.is_dir() for p in files)
        return f"{len(files) - dirs} file{'s' * (len(files) - dirs != 1)} and {dirs} folder{'s' * (dirs != 1)} in {place.name}."
    return await with_these(*await _meant(session, args[0], with_these))
