"""The windows in which a file is saved or chosen, in any program.

"Save it as bread in Downloads", "call it report", "go to the desktop", "new
folder called Trips", "choose the last screenshot", "cancel". Nearly every
program uses Windows' own window for this. Its parts have the same numbers in
every language: the name of the file, the button that says Save or Open.
A place is reached by writing it where the name goes, as Windows allows.

Nothing is written over an existing file without a yes.
"""

from __future__ import annotations

import asyncio
import ctypes
import re
import sys
from pathlib import Path

from ..instant import InstantError, Intent
from . import player
from .questions import Question

_I = re.IGNORECASE
_TYPES = {  # what is said: (its ending, how the list of types may call it)
    "pdf": ("pdf", r"pdf"), "png": ("png", r"png"), "jpg|jpeg": ("jpg", r"jpe?g"), "gif": ("gif", r"gif"), "bmp|bitmap": ("bmp", r"bitmap|bmp"), "webp": ("webp", r"webp"), "svg": ("svg", r"svg"),
    "text|txt|plain text|texte": ("txt", r"text|texte|txt"), "word|docx|word document": ("docx", r"word doc|document word|docx"), "excel|xlsx": ("xlsx", r"excel|xlsx"), "csv": ("csv", r"csv"), "html|web page": ("html", r"html|web ?page"),
    "markdown|md": ("md", r"markdown|\*\.md"), "rtf|rich text": ("rtf", r"rich text|rtf"), "odt": ("odt", r"opendocument|odt"), "mp3": ("mp3", r"mp3"), "wav": ("wav", r"wav"), "mp4": ("mp4", r"mp4"), "zip": ("zip", r"zip"),
    "all files|any file|every file|tous les fichiers": ("", r"all files|tous les fichiers|\*\.\*"),
}  # fmt: skip
_TYPE = "|".join(_TYPES)
_IT = r"(?:it|this|that|the (?:file|document|picture|image|page)|this (?:file|document|picture|image|page)|le|la|ça|ce (?:fichier|document)|cette (?:image|page)|le (?:fichier|document))"
_SAVE = r"(?:save|store|keep|enregistre[rz]?|sauvegarde[rz]?|sauve)"
_IN = r"(?:in|on|to|into|inside|under|dans|sur|à)"
_AS = r"(?:as|under(?: the name(?: of)?)?|with the name|and (?:call|name) it|and the name is|sous(?: le nom(?: de)?)?|et (?:appelle|nomme)-le|comme)"
_PLACE = (
    r"[A-Za-z]:\\.*|(?:the |my |le |la |les |mon |mes |a )?(?:(?:new )?folder .+|(?:\w+ ){1,4}folder|dossier .+|desktop|bureau|documents?|downloads?|t[ée]l[ée]chargements|pictures|images|photos|music|musique|videos?|vid[ée]os)"
)
_NTH = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1, "premier": 1, "première": 1, "deuxième": 2, "troisième": 3, "quatrième": 4, "dernier": -1, "dernière": -1}
# The keys for "Save as" where they are not Ctrl+Shift+S.
_KEYS = ((r"winword|word|excel|powerpnt|powerpoint|wordpad|mspaint|paint", "f12"), (r"brave|chrome|edge|firefox|vivaldi|opera", "control+s"), (r"notepad\+\+", "control+option+s"))


# ---------------------------------------------------------- the window in front


def _user():
    u = ctypes.WinDLL("user32")
    u.GetForegroundWindow.restype = u.GetParent.restype = u.GetWindow.restype = ctypes.c_void_p
    return u


def _text(u, h) -> str:
    text = ctypes.create_unicode_buffer(600)
    done = ctypes.c_size_t()
    u.SendMessageTimeoutW(ctypes.c_void_p(h), 0x0D, ctypes.c_size_t(600), text, 2, 150, ctypes.byref(done))
    return text.value


def shown() -> tuple[int, str, str] | None:
    """(the window, "save" or "open", its folder), when one is in front."""
    if sys.platform != "win32":
        return None
    u = _user()
    front = int(u.GetForegroundWindow() or 0)
    name = ctypes.create_unicode_buffer(80)
    u.GetClassNameW(ctypes.c_void_p(front), name, 80)
    if name.value != "#32770":
        return None
    parts: dict[str, int] = {}

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(h, _):
        u.GetClassNameW(ctypes.c_void_p(h), name, 80)
        kind, number = name.value, u.GetDlgCtrlID(ctypes.c_void_p(h))
        if kind == "ToolbarWindow32" and number == 1001:
            parts["address"] = h
        elif kind in ("DUIViewWndClassName", "SHELLDLL_DefView"):
            parts["files"] = h
        elif kind == "ComboBoxEx32" and number == 1148:
            parts["open"] = h
        return True

    u.EnumChildWindows(ctypes.c_void_p(front), each, None)
    if "files" not in parts:
        return None
    where = re.sub(r"^[^:]{2,20}: ", "", _text(u, parts["address"])) if "address" in parts else ""
    return front, "open" if "open" in parts else "save", where


def _there(handle: int) -> bool:
    u = _user()
    return bool(u.IsWindow(ctypes.c_void_p(handle)) and u.IsWindowVisible(ctypes.c_void_p(handle)))


# ------------------------------------------------------------- what is meant


def _name(words: str) -> str:
    words = words.strip(" \"“”'.,")
    return re.sub(r"^(?:the name |a file called |called |named |simply |just )", "", words, flags=_I)


def _typed(name: str, place: str) -> tuple[str, str, str]:
    """(name, place, ending): "a PDF called bread" is bread, and a PDF."""
    for t, (end, _) in _TYPES.items():
        if m := re.fullmatch(rf"(?:an? |un |une )?(?:{t})(?: (?:file|document|fichier|image))?(?:,? (?:called|named|and call it|nomm[ée]e?|appel[ée]e?) (?P<n>.+))?", name, _I):
            return _name(m["n"] or ""), place, end
    return name, place, ""


def understood(text: str, kind: str = "save") -> tuple | None:
    """("save", name, place, type) with "" for what was not said; ("name",
    name); ("place", where); ("file", which); ("new", folder); ("type", t);
    ("cancel",); ("list",); ("up",)."""
    said = player._said(text)
    full = lambda pattern: re.fullmatch(pattern, said, _I)  # noqa: E731
    if not said or len(said) > 160:
        return None
    if full(r"cancel(?: it| that)?|never ?mind|close (?:this|the|it)(?: (?:window|dialog|box))?|don't save(?: it)?|annule[rz]?|laisse tomber|ferme (?:ça|la fen[êe]tre)"):
        return ("cancel",)
    if full(r"what(?:'s| is| are)(?: (?:in )?here| in (?:this|the) folder| the files(?: here)?)|which (?:files|folders)(?: are| do you see)?(?: (?:there|here))?|(?:list|show me|read) the (?:files|folders)|qu'est-ce qu'il y a (?:ici|l[àa]|dedans)|quels fichiers.*"):
        return ("list",)
    if full(r"(?:go )?(?:up|back up)(?: (?:one|a) (?:folder|level))?|(?:go to )?the (?:parent|folder above|upper)(?: folder)?|(?:remonte|dossier parent)(?: d'un (?:niveau|dossier))?"):
        return ("up",)
    if m := full(rf"(?:make|create|add|cr[ée]e[rz]?|fais|ajoute) (?:a |me a |un )?(?:new |nouveau )?(?:folder|dossier) (?:called |named |nomm[ée] |appel[ée] )?(?P<n>.+?)(?P<s> (?:and|et) {_SAVE} (?:{_IT} )?(?:there|in it|inside|dedans|l[àa]))?|new folder (?:called |named )?(?P<n2>.+)|nouveau dossier (?P<n3>.+)"):
        return ("new", _name(m["n"] or m["n2"] or m["n3"]), bool(m["s"]))
    if kind == "save":
        if full(rf"(?:ok(?:ay)?,? |yes,? |and )?(?:(?:press|click(?: on)?|hit|clique sur|appuie sur) )?{_SAVE}(?:-le)?(?: {_IT})?(?: (?:here|now|there|ici))?"):
            return ("save", "", "", "")
        if m := full(rf"(?:{_SAVE}(?: {_IT})? (?:as|in|en|au format|comme)|(?:change|set|switch) (?:the )?(?:type|format)(?: of the file)? to|(?:make|use) it|as|en) (?:an? |un |une )?(?:type )?(?P<t>{_TYPE})(?: (?:file|format|document|type|image))?"):
            return ("type", m["t"].casefold(), bool(re.match(_SAVE, said, _I)))
        if m := full(rf"(?:yes,? )?(?:replace|overwrite|write over|remplace[rz]?|[ée]crase[rz]?)(?: (?:it|the file|the old one|that|le|le fichier|l'ancien))?"):
            return ("replace",)
        if m := full(rf"{_SAVE}(?:-le)?(?: {_IT})? {_IN} (?P<p>.+?),? {_AS} (?P<n>.+)|(?:{_SAVE}(?:-le)?(?: {_IT})? {_AS}|(?:call|name) {_IT}|(?:appelle|nomme)(?:-le)?) (?P<n2>.+?),? (?:(?:and|et) (?:(?:put|save|store) it|mets-le|enregistre-le) )?{_IN} (?P<p2>{_PLACE})"):
            name, place = _name(m["n"] or m["n2"]), m["p"] or m["p2"]
            return ("save", *_typed(name, place))
        if m := full(rf"{_SAVE}(?:-le)?(?: {_IT})? {_AS} (?P<n>.+)"):
            return ("save", *_typed(_name(m["n"]), ""))
        if m := full(rf"(?:{_SAVE}(?:-le)?|put|mets)(?: {_IT})? {_IN} (?P<p>.+)"):
            return ("save", "", m["p"], "")
        if m := full(rf"(?:call|name|rename|title) {_IT} (?P<n>.+)|(?:the )?(?:file ?)?name (?:is|should be|will be) (?P<n2>.+)|(?:appelle|nomme|renomme)(?:-le|-la| (?:le|la|ça))? (?P<n3>.+)|(?:change|set) the (?:file ?)?name to (?P<n4>.+)|le nom (?:est|sera) (?P<n5>.+)"):
            return ("name", _name(next(n for n in (m["n"], m["n2"], m["n3"], m["n4"], m["n5"]) if n)))
        if m := full(rf"(?:go(?: in| on)?(?: to| into| inside)?|switch to|show(?: me)?|open|browse to|va (?:dans|sur|à|au|aux)|ouvre|montre) (?P<p>.+)"):
            return ("place", m["p"])
        return None
    if full(r"(?:ok(?:ay)?,? |yes,? )?(?:(?:press|click(?: on)?|hit|clique sur) )?(?:open|open it|choose it|that one|this one|ouvre(?:-le)?|celui-l[àa])"):
        return ("press",)
    if m := full(rf"(?:show|only|show only|change the type to|affiche) (?:the )?(?P<t>{_TYPE})(?: files?)?"):
        return ("type", m["t"].casefold(), False)
    if m := full(rf"(?:open|choose|pick|select|take|use|upload|attach|send|give it|insert|add|import|load|ouvre|choisis|prends|s[ée]lectionne|envoie|joins|ajoute|importe) (?:the |this |my |le |la |l'|mon |ma )?(?P<n>{'|'.join(_NTH)}) (?P<w>one|file|picture|image|photo|item|fichier|dossier|folder|document)"):
        return ("nth", _NTH[m["n"].casefold()], "folder" if m["w"].casefold() in ("folder", "dossier") else "" if m["w"].casefold() in ("one", "item") else "file")
    if m := full(r"(?:go(?: in| on)?(?: to| into| inside)|switch to|browse to|look in|va (?:dans|sur|à|au|aux)) (?P<p>.+)"):
        return ("place", m["p"])
    if m := full(r"(?:open|choose|pick|select|take|use|upload|attach|send|give it|insert|add|import|load|ouvre|choisis|prends|s[ée]lectionne|envoie|joins|ajoute|importe) (?P<f>.+)|(?P<f2>(?:the |my )?(?:last|latest|newest) (?:screenshot|screen shot|download|file|picture|photo|pdf).*)"):
        return ("file", (m["f"] or m["f2"]).strip())
    return None


def read(session, text: str) -> Intent | None:
    """A window to save or choose a file is in front, or "save this as ...
    in ..." opens it."""
    if not getattr(session, "owner", True) or len(text) > 200:
        return None
    if (here := shown()) is not None:
        how = understood(text, here[1])
        return Intent("dialog", text=text, keys=(here[1], *how)) if how else None
    from . import browser

    app = str(session.front_app() or "")
    if browser.BROWSER.search(app) and browser.understood(text):
        return None  # "save this page as a PDF in Downloads"
    how = understood(text, "save")
    if how and how[0] == "save" and (how[1] or how[2] and _is_place(how[2])) and re.match(rf"{_SAVE}", player._said(text), _I) and not re.search(r"explorer|discord|spotify|steam", app, _I):
        return Intent("dialog", text=text, keys=("first", *how))
    return None


def _is_place(words: str) -> bool:
    from . import files

    return files._known_place(words) is not None or bool(re.search(r"\b(?:folder|dossier)\b", words, _I))


# ------------------------------------------------------------------ doing it


def _part(elements, *numbers: str, role: str = "") -> dict | None:
    """A part of the window by its number."""
    return next((e for n in numbers for e in elements if str(e.get("id") or "") == n and (not role or e.get("role") == role) and all(isinstance(e.get(k), (int, float)) for k in "xywh") and e["w"] > 4), None)


async def _field(session) -> tuple[list[dict], dict]:
    from . import onscreen

    for _ in range(8):
        elements = await onscreen.look(session)
        if box := _part(elements, "1148", "1001", role="field"):
            return elements, box
        await asyncio.sleep(0.12)
    raise InstantError("I don't see where the name of the file goes.")


async def _write(session, b, text: str) -> None:
    """The name of the file, or a whole place, in its box; read back."""
    from . import browser

    _, box = await _field(session)
    await player._click(session, b, box, 0.6)
    await player._press(b, "control+a")
    await browser._write(b, text)
    for _ in range(8):
        await asyncio.sleep(0.05)
        _, box = await _field(session)
        if str(box.get("value") or "") == text:
            return
    raise InstantError("The name did not arrive in its box.")


async def _enter(b, why: str) -> None:
    """The window's own button, by the key for it. The list of earlier names
    may lie over the button, so it is not clicked."""
    gate = getattr(b, "gate", None)
    if gate is not None:
        gate.ours = why
    try:
        await player._press(b, "enter")
    finally:
        if gate is not None:
            gate.ours = ""


def _ending(name: str, old: str, elements=()) -> str:
    """"bread" is saved as "bread.txt" when that is what the window offers,
    in the name or in its list of types: "Text (*.txt)"."""
    if re.search(r"\.\w{1,5}$", name):
        return name
    if end := re.search(r"\.\w{1,5}$", old):
        return name + end[0]
    kind = next((str(e.get("value") or "") for e in elements if e.get("role") == "combobox" and re.search(r"\*\.\w|\bpdf\b", str(e.get("value") or ""), _I)), "")
    ends = re.findall(r"\*(\.\w{1,5})", kind) or ([".pdf"] if re.search(r"\bpdf\b", kind, _I) else [])
    return name + (ends[0].lower() if len(ends) == 1 else "")


async def _where(session, where: str, folder: str) -> Path:
    """The folder that was named: a known one, one in here, one of the user's."""
    from . import extras, files

    words = files._plain(where)
    if re.match(r"[A-Za-z]:\\|\\\\", words) and Path(words).is_dir():
        return Path(words)
    if name := files._known_place(words):
        return extras._known(name)
    if m := re.fullmatch(r"(?:the |le )?(?:disk |drive |disque |lecteur )?(?P<l>[a-z])(?: ?:| drive| disk)?\\?", words, _I):
        if Path(f"{m['l']}:\\").exists():
            return Path(f"{m['l'].upper()}:\\")
    name = files._quiet(re.sub(r"^(?:the |my |a |le |mon |un )?(?:folder |dossier )?(?:called |named |nomm[ée] )?|(?: folder| dossier)$", "", words, flags=_I))
    base = Path(folder) if re.match(r"[A-Za-z]:\\|\\\\", folder) else None
    found = await asyncio.to_thread(files._by_name, name, base, True)
    if not found:
        raise InstantError(f"I find no folder called “{name}”. Say “new folder called {name}” to make it here.")
    return found[0]


async def _gone(handle: int, seconds: float = 3.0) -> bool:
    for _ in range(int(seconds / 0.05)):
        if not _there(handle):
            return True
        await asyncio.sleep(0.05)
    return False


async def _objection(session, handle: int) -> tuple[str, list[dict]]:
    """What a small window over this one says: "bread.txt already exists"."""
    from . import onscreen

    u = _user()
    front, kind = int(u.GetForegroundWindow() or 0), ctypes.create_unicode_buffer(20)
    u.GetClassNameW(ctypes.c_void_p(front), kind, 20)
    if front == handle or kind.value != "#32770" or not _there(handle):
        return "", []  # the program itself, as this window closes
    elements = await onscreen.look(session)
    words = " ".join(player._name(e) for e in elements if e.get("role") == "text")
    return " ".join(words.split())[:240], elements


async def _finish(session, b, handle: int, kind: str, sure: bool) -> None:
    """Enter, and what comes of it."""
    await _enter(b, "the name of a file, written and read back by Apollo")
    for _ in range(60):
        if not _there(handle):
            return
        await asyncio.sleep(0.05)
        said, elements = await _objection(session, handle)
        if not said:
            continue
        yes = _part(elements, "CommandButton_6", "6", role="button")
        if yes is not None and re.search(r"already exists|existe d[ée]j[àa]", said, _I):
            if not sure:
                raise Question("There is a file with that name already. Shall I replace it? Say yes or no.", [("", "yes, replace it")])
            await player._click(session, b, yes)
            if await _gone(handle):
                return
        raise InstantError(f"Windows says: “{said}”")
    raise InstantError("The window is still open. Look at the name and the place.")


async def _save(session, b, handle: int, folder: str, name: str, place: str, ending: str, sure: bool = False) -> str:
    from . import files

    elements, box = await _field(session)
    old = str(box.get("value") or "")
    if ending:
        await _type(session, b, ending)
        elements, box = await _field(session)
        old = str(box.get("value") or old)
    goal = await _where(session, place, folder) if place else None
    file = _ending(files._good_name(name) if name else Path(old).name, old, elements)
    if not Path(file).stem:
        raise InstantError("It has no name yet. Say “save it as …”.")
    here = goal or (Path(folder) if re.match(r"[A-Za-z]:\\|\\\\", folder) else None)
    if (want := str(goal / file) if goal else file) != old and (name or goal):
        await _write(session, b, want)
    path = here / file if here else None
    if path is not None and path.exists() and not sure:
        raise Question(f"“{file}” is in {here.name or here} already. Shall I replace it? Say yes or no.", [("", "yes, replace it")])
    await _finish(session, b, handle, "save", sure)
    where = f" in {here.name or here}" if here else ""
    if path is not None:
        for _ in range(20):
            if path.exists():
                return f"Saved as “{file}”{where}."
            await asyncio.sleep(0.1)
    return f"The program saves it as “{file}”{where}."


async def _type(session, b, said: str) -> str:
    """The kind of file, in its list."""
    from . import onscreen

    end, pattern = next(((e, p) for t, (e, p) in _TYPES.items() if re.fullmatch(t, said, _I) or said == e), (said, re.escape(said)))
    elements = await onscreen.look(session)
    box = next((e for e in elements if e.get("role") == "combobox" and (str(e.get("id") or "") in ("FileTypeControlHost", "1136") or re.match(r"save as type|files of type|type\b", player._name(e), _I)) and e.get("w", 0) > 40), None)
    if box is None:
        raise InstantError("This window has no list of file types.")
    if re.search(pattern, str(box.get("value") or ""), _I):
        return "It is that kind already."
    await player._click(session, b, box, 0.5)
    rows: list[dict] = []
    for _ in range(12):
        await asyncio.sleep(0.08)
        rows = [e for e in await onscreen.look(session) if e.get("role") in ("row", "menuitem") and re.search(r"\*\.|\(.*\)|" + pattern, player._name(e), _I) and e["y"] > box["y"] - 400 and abs(e["x"] - box["x"]) < 60]
        if good := next((e for e in rows if re.search(rf"\*\.{end}\b", player._name(e), _I)), None) or next((e for e in rows if re.search(pattern, player._name(e), _I)), None):
            await player._click(session, b, good, 0.3)
            await asyncio.sleep(0.15)
            return f"{player._name(good)}."
    await player._press(b, "escape")
    raise InstantError(f"It cannot be saved as {said} here." + (f" There is: {'; '.join(player._name(e) for e in rows[:6])}." if rows else ""))


async def _go(session, b, handle: int, folder: str, goal: Path) -> str:
    """Into a folder: written in place of the name, and the name put back."""
    _, box = await _field(session)
    old = str(box.get("value") or "")
    await _write(session, b, str(goal) + ("" if str(goal).endswith("\\") else "\\"))
    await _enter(b, "a folder, written and read back by Apollo")
    for _ in range(30):
        await asyncio.sleep(0.08)
        if (now := shown()) and now[2] != folder:
            break
        if (said := (await _objection(session, handle))[0]) and shown() is None:
            raise InstantError(f"Windows says: “{said}”")
    if old and shown() and shown()[1] == "save":
        _, box = await _field(session)
        if not str(box.get("value") or ""):
            await _write(session, b, Path(old).name)
    return f"In {goal.name or goal}."


async def _choose(session, b, handle: int, paths: list[Path]) -> str:
    one = len(paths) == 1
    await _write(session, b, str(paths[0]) if one else " ".join(f'"{p}"' for p in paths))
    await _finish(session, b, handle, "open", False)
    return f"“{paths[0].name}”." if one else f"{len(paths)} files: {', '.join(p.name for p in paths[:5])}."


async def _file(session, b, handle: int, folder: str, words: str) -> str | None:
    """The file or folder that was named, here first, then the user's own
    places. None when there is none of that name: it may be a program."""
    from . import files

    base = Path(folder) if re.match(r"[A-Za-z]:\\|\\\\", folder) else None
    if re.fullmatch(files._NEWEST, words, _I):
        return await _choose(session, b, handle, [await asyncio.to_thread(files._newest, words)])
    if files._known_place(files._plain(words)):
        return await _go(session, b, handle, folder, await _where(session, words, folder))
    plain = lambda w: files._quiet(re.sub(r"^(?:the |my |le |la |l'|mon |ma )?(?:file |fichier |picture |image |document |folder |dossier )?(?:called |named |nomm[ée]e? )?|(?: file| fichier| folder| dossier)$", "", w.strip(), flags=_I))  # noqa: E731
    many = re.split(r",? and |, | et ", words)
    if len(many) > 1:
        found = [await asyncio.to_thread(files._by_name, plain(w), base) for w in many]
        if all(found) and len({f[0].parent for f in found}) == 1:
            return await _choose(session, b, handle, [f[0] for f in found])
    found = await asyncio.to_thread(files._by_name, plain(words), base, bool(re.search(r"\b(?:folder|dossier)\b", words, _I)))
    if not found:
        return None
    if len(found) > 1 and files._alike(plain(words), found[0].name) < 1.0:
        shown_ = found[:4]
        raise Question(f"Which one? {' '.join(f'{i}. {p.name} ({p.parent.name}).' for i, p in enumerate(shown_, 1))} Say its number or “no”.", [(p.name, f"choose {p.name}") for p in shown_])
    if found[0].is_dir():
        return await _go(session, b, handle, folder, found[0])
    return await _choose(session, b, handle, found[:1])


async def _nth(session, b, handle: int, folder: str, n: int, kind: str) -> str:
    from . import onscreen

    rows = [e for e in await onscreen.look(session) if e.get("role") == "row" and str(e.get("id") or "").isdigit()]
    at = lambda e: Path(folder) / player._name(e)  # noqa: E731
    if kind and re.match(r"[A-Za-z]:\\|\\\\", folder):
        rows = [e for e in rows if at(e).is_dir() == (kind == "folder")]
    if len(rows) < abs(n):
        raise InstantError(f"I see {len(rows)} here." if rows else "I see no files here.")
    rows.sort(key=lambda e: int(e["id"]))
    row = rows[n - 1 if n > 0 else n]
    if at(row).is_dir():
        return await _go(session, b, handle, folder, at(row))
    await player._click(session, b, row, 0.2)
    await asyncio.sleep(0.12)
    _, box = await _field(session)
    if player._name(row).casefold() not in str(box.get("value") or "").casefold() and Path(str(box.get("value") or "")).stem.casefold() != Path(player._name(row)).stem.casefold():
        raise InstantError(f"I clicked on “{player._name(row)}”, but it was not taken.")
    await _finish(session, b, handle, "open", False)
    return f"“{player._name(row)}”."


async def _open_it(session, b) -> None:
    """The program's own "Save as"."""
    app = str(session.front_app() or "")
    await player._press(b, next((k for p, k in _KEYS if re.search(p, app, _I)), "control+shift+s"))
    for _ in range(40):
        await asyncio.sleep(0.1)
        if shown() is not None:
            await asyncio.sleep(0.25)
            return
    raise InstantError("No window to save in came up. This program may keep it in its File menu.")


async def sounds_like_a_button(session, text: str) -> str | None:
    """“Discord.”, with a window in front that asks "Save, Discard, Cancel":
    what stands there is what was said (user's test, 2026-12-23)."""
    from . import misheard, windows_tasks

    said = re.sub(r"^\W*(?:(?:okay|ok|no|yes|just|click(?: on)?|press|say|the|then)[\s,]+)*|[\s.!?]+$", "", text, flags=re.I)
    if not said or len(said.split()) > 2 or getattr(session, "asking", None) is not None:
        return None
    if misheard.app_called(said) is None:
        return None  # any other word is looked for on the screen anyway
    buttons = await windows_tasks.dialog_buttons(session)
    if not buttons:
        buttons = await _asks_here(session)
    near = sorted(((misheard.likeness(said, b), b) for b in buttons), reverse=True)
    return near[0][1] if near and near[0][0] >= 0.8 and near[0][1].casefold() != said.casefold() else None


async def answers_it(session, text: str) -> str | None:
    """“Discard.”, “Don't save.”: the very name of a button of the window that
    asks. It went to the model first, 1.6 to 4.9 s (user's test replayed)."""
    from . import windows_tasks
    from .questions import _UNSAVED, _plain

    key = lambda s: re.sub(r"\W", "", s.replace("’", "'").casefold())  # noqa: E731
    said = re.sub(r"^\W*(?:(?:okay|ok|just|then|now|(?:click|press|hit|clique|appuie)(?: on| sur)?)[\s,]+)*(?:the )?|(?: button)?[\s.!?]+$|(?<=\w) button$", "", text, flags=re.I)
    words = _plain(said)
    if (which := next((i for i, (_, may) in enumerate(_UNSAVED) if re.fullmatch(may, words)), None)) is None and not re.fullmatch(r"save all|discard all|abandonner", words):
        return None
    buttons = await windows_tasks.dialog_buttons(session) or await _asks_here(session)
    if len(buttons) < 2:
        return None
    same = [b for b in buttons if key(b) == key(said).replace("donotsave", "dontsave")]
    if not same and which is not None:
        # “Don't save” where the button says “Ne pas enregistrer” (a French
        # Windows: 4.3 s through the model, or “I can't draw a not save”).
        # The three must stand there: a lone “Cancel” may belong to anything.
        found = [[b for b in buttons if re.fullmatch(called, _plain(b))] for called, _ in _UNSAVED]
        same = found[which] if all(found[:2]) or which == 2 and any(found[:2]) else []
        if which == 0 and re.search("discard", " ".join(same), re.I) and "discard" not in words:
            same = []  # another word than theirs, and work is lost by it: asked first
    return same[0] if len(same) == 1 else None


async def _asks_here(session) -> list[str]:
    """The buttons of a small window that asks something, when the program
    does not tell that it is a dialog: Save, Discard and Cancel side by side."""
    try:
        async with asyncio.timeout(0.8):
            elements = await session.ax_query() or []
    except TimeoutError:
        return []
    names = [" ".join(str(e.get("title") or e.get("label") or "").split()) for e in elements if e.get("role") == "button"]
    asks = [n for n in names if re.fullmatch(r"(?:save(?: all)?|don'?t save|discard(?: all)?|cancel|enregistrer|ne pas enregistrer|annuler|abandonner)", n.replace("’", "'"), re.I)]
    return asks if len(asks) >= 2 else []


async def run(session, b, intent: Intent) -> str | None:
    from . import files

    kind, act, *more = intent.keys
    if kind == "first":
        await _open_it(session, b)
    if (here := shown()) is None:
        raise InstantError("The window to save or choose a file is gone.")
    handle, kind, folder = here
    if act == "cancel":
        await player._press(b, "escape")
        return "Cancelled. Nothing was saved." if kind == "save" else "Cancelled."
    if act == "list":
        names = [player._name(e) for e in (await _field(session))[0] if e.get("role") == "row" and str(e.get("id") or "").isdigit()]
        return f"{len(names)} here: {', '.join(names[:10])}{'…' if len(names) > 10 else ''}." if names else "This folder is empty, or shows nothing of this kind."
    if act == "save":
        return await _save(session, b, handle, folder, *more)
    if act == "replace":
        return await _save(session, b, handle, folder, "", "", "", True)
    if act == "press":
        await _finish(session, b, handle, kind, False)
        return ""
    if act == "name":
        elements, box = await _field(session)
        name = _ending(files._good_name(more[0]), str(box.get("value") or ""), elements)
        await _write(session, b, name)
        return f"“{name}”. Say “save” when it is right."
    if act == "type":
        note = await _type(session, b, more[0])
        return await _save(session, b, handle, folder, "", "", "") if more[1] else note
    if act == "up":
        if not re.match(r"[A-Za-z]:\\.+", folder):
            raise InstantError("There is nothing above this.")
        return await _go(session, b, handle, folder, Path(folder).parent)
    if act == "new":
        if not re.match(r"[A-Za-z]:\\|\\\\", folder):
            raise InstantError("Go to a folder first.")
        goal = Path(folder) / files._good_name(more[0])
        goal.mkdir(exist_ok=True)
        await _go(session, b, handle, folder, goal)
        return await _save(session, b, handle, str(goal), "", "", "") if more[1] and kind == "save" else f"In the new folder “{goal.name}”."
    if act == "nth":
        return await _nth(session, b, handle, folder, *more)
    if act == "file":
        return await _file(session, b, handle, folder, more[0])
    if act == "place":
        try:
            return await _go(session, b, handle, folder, await _where(session, more[0], folder))
        except InstantError:
            if not _is_place(more[0]) and re.match(r"(?:open|ouvre|show)", player._said(intent.text), _I):
                return None  # "open Discord", with this window in front
            raise
    return None
