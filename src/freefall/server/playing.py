"""He plays the game: "move to the left", "jump over it", "use the arrow
keys", "play it for me". He finds the keys in the project and its scripts,
goes to the game's own window, holds them, lets them go, and looks whether
anything moved. The user asked for it nine times in one test (2026-12-23), and
got "I cannot press the arrow keys on your keyboard".

Only for the game that runs from Godot; never into the editor."""

from __future__ import annotations

import re
import time
from io import BytesIO
from pathlib import Path

from ..instant import InstantError

_I = re.IGNORECASE
_LEAD = re.compile(
    r"^(?:(?:okay|ok|so|now|then|and|and then|alright|all right|well|please|apollo|yes|no|just|can you|could you|try to|i want you to|i'd like you to|you (?:have|need) to|you should|let'?s|alors|maintenant|puis|et|bon|est-ce que tu peux|tu peux|je veux que tu)\b[\s,.!]*)+"
    r"|^(?:(?:do not|don't|no need to|without) (?:re)?start(?:ing)? (?:the |it|again)?\s*(?:game)?(?: again)?[\s,.;]+(?:but |and |just )*)",
    _I,
)
# What may stand before it: "understand how that character works, then move the character on the screen".
_BEFORE = re.compile(r"^.{3,80}?[,.]? (?:and then|then|and|puis|et) (?=(?:move|make|walk|jump|play|use|press|go|bouge|fais|saute|joue|utilise|avance)\b)", _I)
_WHO = r"(?:(?:it|him|her|me|them|(?:the |my |this |that |our )?(?:character|player|guy|man|hero|cat|car|ship|robot|ball|paddle|snake|sprite|little (?:guy|man)|perso(?:nnage)?|joueur|bonhomme)|le|la|(?:le |la |mon |ton )(?:perso(?:nnage)?|joueur|bonhomme|h[ée]ros))\b)"
_WAYS = {"left": r"left|gauche", "right": r"right|droite|forwards?|ahead|en avant", "up": r"up|upwards?|haut", "down": r"down|downwards?|bas"}
_WAY = r"(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _WAYS.items()) + r")"
_DOES = r"(?:move|walk|run|go|step|head|turn|steer|drive|fly|swim|keep (?:going|moving|walking|running)|bring|make|let|take|send|push|get|slide|d[ée]place|bouge|avance|va|marche|cours|fais(?:[- ](?:le|la))?(?: (?:avancer|bouger|marcher|courir|aller))?)"
_MOVES = re.compile(rf"\b{_DOES}\b(?: {_WHO})?(?: (?:move|go|walk|run|step|back|again|a (?:bit|little)|more|un peu))*(?: (?:to|towards?|on|vers|[àa]|en|sur))?(?: (?:the|la|le|your|its))?(?: far)? {_WAY}\b", _I)
_ONLY_WAY = re.compile(rf"^(?:to |on |[àa] |vers )?(?:the |la |le )?{_WAY}(?: (?:a (?:bit|little)|more|again|now|un peu|encore))*$", _I)
_ARROW = re.compile(rf"\b(?:{_WAY} (?:arrow|key)(?: keys?)?|(?:arrow|fl[èe]che)(?: key)? (?:du |de |la )?(?P<way2>left|right|up|down|haut|bas|gauche|droite))\b", _I)
_ARROWS = re.compile(r"\b(?:arrow(?:s| keys?)|fl[èe]ches?|w ?a ?s ?d|keyboard|keys)\b", _I)
_JUMP = re.compile(r"\b(?:jump(?:s|ing)?|hop|leap|saut(?:e[rz]?|er)|space ?bar)\b", _I)
_SHOOT = re.compile(r"\b(?:shoot|fire|attack|tire[rz]?|attaque[rz]?)\b", _I)
_DASH = re.compile(r"\b(?:dash|sprint)\b", _I)
_ANY_MOVE = re.compile(rf"^(?:move|walk|control|bouge|d[ée]place|contr[ôo]le|fais bouger|make|use)(?: {_WHO})?(?: (?:move|walk|around|on the screen|in the game|now|again|a (?:bit|little)|with .{{3,30}}|bouger|[àa] l'[ée]cran|dans le jeu))*$|^(?:make|let) {_WHO} (?:move|walk|run)(?: around)?$", _I)
_PLAY = re.compile(
    r"^(?:(?:play|try|test|beat|finish|win|joue(?:[rz])?(?: [àa])?|essaie|teste) (?:the |this |that |my |a (?:bit of )?(?:the )?|au |le |ce |mon )?(?:game|level|it|jeu|niveau|platformer)|play|joue|jouer)(?: (?P<me>for me|yourself|by yourself|on your own|a (?:bit|little)|pour moi|tout seul|un peu))?(?: (?:for|pendant) (?P<n>\d+|ten|twenty|thirty|a few|dix|vingt|trente) (?:seconds?|secondes?))?(?: now| please)*$",
    _I,
)
# "Solve this level", "finish the puzzle for me", "résous les trois niveaux".
_SOLVE = re.compile(
    r"^(?P<do>solve|do|finish|beat|complete|win|clear|r[ée]sou(?:s|dre|ds)|termine[rz]?|fini(?:s|r|ssez)|gagne[rz]?|r[ée]ussi(?:s|r)) (?:(?:the|this|that|my|these|those|next|all|every|each|of|le|la|les|ce|cet|cette|tous|toutes|prochains?) )*(?:(?P<n>\d+|one|two|three|four|five|deux|trois|quatre|cinq) )?(?:(?:next|other|remaining|box|boxes|pushing|sokoban) )*"
    r"(?P<what>levels?|puzzles?|games?|it|niveaux?|casse-t[êe]te|jeu|[ée]nigme)(?: (?:for me|now|please|pour moi|maintenant|by yourself|yourself|on your own|tout seul))*$"
    r"|^(?:push|put|move|get|pousse|mets) (?:all |tous |toutes )?(?:the |these |les )?(?:boxes|crates|bo[iî]tes|caisses) (?:on|onto|to|in|into|sur|dans) (?:all |their |the |les |leurs? )*(?:\w+ )?(?:dots?|marks?|goals?|spots?|places?|targets?|points?|circles?|cibles?|marques?|ronds?|emplacements?)$",
    _I,
)
# "Play my turn", "win this fight", "joue mon tour".
_TURN = re.compile(
    r"^(?:(?:play|do|take|make|finish|joue[rz]?|fais) (?:the |my |this |that |one |a |next |mon |ce |un |le )+(?:next )?(?:turn|move|round|tour|coup)|(?P<win>win|beat|play|finish|gagne[rz]?|bats|joue[rz]?) (?:the |this |that |my |le |la |ce |cette |cet |mon |ma )*(?:card )?(?:fight|battle|match|duel|combat|bataille|partie|enemy|ennemi|card game|jeu de cartes|boss))"
    r"(?: (?:for me|now|please|pour moi|maintenant|yourself|tout seul))*$",
    _I,
)
_FOR = re.compile(r"\b(?:for|during|pendant) (?P<n>\d+(?:[.,]\d+)?|a|an|one|two|three|four|five|ten|une?|deux|trois|quatre|cinq|dix) ?(?:s|secs?|seconds?|secondes?)\b", _I)
_NUMBERS = {"a": 1, "an": 1, "one": 1, "un": 1, "une": 1, "two": 2, "deux": 2, "three": 3, "trois": 3, "four": 4, "quatre": 4, "five": 5, "cinq": 5, "ten": 10, "dix": 10, "twenty": 20, "vingt": 20, "thirty": 30, "trente": 30, "a few": 6}
_IN_THE_SCENE = re.compile(r"^(?:what|how|why|where|who|which|does|do you|is|are|pourquoi|comment|quoi|qu'est|o[ùu])\b|\b(?:higher|lower|double jump|double saut|plus haut|plus vite|tabs?|windows?|settings?|panel|menu|onglet|fen[êe]tre|pixels?|px|units?|\d+ (?:to|left|right|up|down)|node|scene|script|speed|faster|slower|bigger|smaller|in the (?:editor|tree)|sc[èe]ne|when|whenever|if|quand|si|should|can(?:not|'t)?|able|every|so that|key(?:s)? (?:to|for)|with (?:the )?(?:mouse|wasd)|add|create|write|code|instead of)\b", _I)

MOST_S = 30.0


def _number(word: str | None) -> float:
    w = (word or "").casefold().replace(",", ".")
    return float(_NUMBERS.get(w, 0) or (w if re.fullmatch(r"\d+(?:\.\d+)?", w) else 0))


def _way(m: re.Match) -> str:
    found = next((k for k in _WAYS if m.groupdict().get(k)), "")
    if not found and (w := m.groupdict().get("way2")):
        found = next(k for k, v in _WAYS.items() if re.fullmatch(v, w, _I))
    return found


def wants(text: str) -> tuple[list[dict], bool] | None:
    """(what to do with the keys, sure that it is the game that is meant).
    Each step: {"hold": ["left"], "s": 1.0}, its keys still as what they do."""
    said = " ".join(re.sub(r"(?<=\w)-(?=(?:le|la|moi|toi|les)\b)", " ", text.replace("’", "'")).split()).strip(" .!?")
    said = _LEAD.sub("", said).strip(" ,.")
    said = _LEAD.sub("", said).strip(" ,.")
    if not said or len(said.split()) > 24:
        return None
    if (m := _BEFORE.match(said)) and re.match(r"(?:understand|learn|read|look|find out|see|figure out|comprends|apprends|regarde|lis)\b", said, _I):
        return (found[0], True) if (found := wants(said[m.end() :])) else None
    if m := _TURN.match(said):
        return [{"turns": 60 if m["win"] else 1, "play": 10.0}], True
    if m := _SOLVE.match(said):
        what, all_of = m["what"] or "", bool(re.search(r"\b(?:all|every|each|tous|toutes)\b", said, _I)) and m["do"]
        n = int(_number(m["n"])) or (99 if all_of or re.match(r"game|jeu", what, _I) else 1)
        # What can be won in another way than by thinking is tried as before.
        other = {"play": 10.0} if re.match(r"(?:finish|beat|win|clear|complete|termine|fini|gagne|r[ée]uss)", said, _I) and not re.match(r"puzzle|casse|[ée]nigme", what, _I) else {}
        return None if m["do"] and m["do"].casefold() == "do" and what.casefold() in ("it", "game", "jeu") else ([{"solve": n, **other}], what.casefold() != "it")
    if m := _PLAY.match(said):
        for_me = bool(m["me"] or m["n"] or re.match(r"(?:try|test|beat|finish|win|essaie|teste)", said, _I))
        return [{"play": min(_number(m["n"]) or 10.0, MOST_S)}], for_me
    if (scene := _IN_THE_SCENE.search(said)) and (not _ARROW.search(said) or scene.start() == 0):
        return None
    steps, sure = [], bool(_ARROWS.search(said) or _ARROW.search(said) or re.search(r"\b(?:on the screen|in the game|[àa] l'[ée]cran|dans le jeu)\b", said, _I))
    for part in re.split(r",? (?:and then|then|and|puis|et) |, ", said):
        found = _step(part)
        if found is None:
            return None
        steps += found
    return (steps, sure) if steps else None


def _tour() -> list[dict]:
    """"Move the character": both ways, so that it is seen to move."""
    return [{"hold": ["right"], "s": 1.0}, {"hold": ["left"], "s": 1.0}]


def _step(part: str) -> list[dict] | None:
    part = _LEAD.sub("", part.strip(" ,.")).strip(" ,.")
    s = min(_number(m["n"]), MOST_S) if (m := _FOR.search(part)) else 0.4 if re.search(r"\b(?:a (?:bit|little)|un peu|slightly|one step)\b", part, _I) else 2.5 if re.search(r"\b(?:far|a lot|all the way|keep|loin|beaucoup)\b", part, _I) else 1.0
    if m := _FOR.search(part):
        part = " ".join((part[: m.start()] + part[m.end() :]).split())
    way = _way(m) if (m := _ARROW.search(part) or _MOVES.search(part) or _ONLY_WAY.match(part)) else ""
    if _JUMP.search(part):
        if len(part.split()) > 9:
            return None
        way = way or (_way(m) if (m := re.search(rf"\b(?:to|on|towards?|[àa]|vers)(?: the| la| le)? {_WAY}\b", part, _I)) else "")
        over = re.search(r"\b(?:over|across|onto|on (?:it|the)|par-dessus|sur)\b", part, _I)
        times = 2 if re.search(r"\btwice|double|deux fois\b", part, _I) else 3 if re.search(r"\bthree times|trois fois\b", part, _I) else 1
        return [{"hold": [way] if way else ["right"] if over else [], "tap": "jump", "s": 0.9 if way or over else 0.7}] * times
    if _SHOOT.search(part) and len(part.split()) <= 5:
        return [{"hold": [way] if way else [], "tap": "shoot", "s": 0.4}]
    if _DASH.search(part) and len(part.split()) <= 5:
        return [{"hold": [way or "right"], "tap": "dash", "s": 0.8}]
    if way:
        return [{"hold": [way], "s": s}]
    if _ANY_MOVE.match(part) or re.fullmatch(r"(?:use|press|try|utilise|appuie sur) (?:the |les |la )?(?:arrow(?:s| keys?)|fl[èe]ches?|keyboard|keys|w ?a ?s ?d)(?: (?:to|pour) .{3,40})?", part, _I):
        return _tour()
    return None


# ------------------------------------------------------------ the keys of a game

_GIVEN = {"ui_left": "left", "ui_right": "right", "ui_up": "up", "ui_down": "down", "ui_accept": "space", "ui_select": "space", "ui_cancel": "escape"}
_CODES = {32: "space", 4194305: "escape", 4194306: "tab", 4194309: "enter", 4194319: "left", 4194320: "up", 4194321: "right", 4194322: "down", 4194325: "shift", 4194326: "control"}
_MEANS = {
    "left": (r"left|gauche", ("LEFT", "A", "Q"), "left"), "right": (r"right|droite", ("RIGHT", "D"), "right"), "up": (r"up|forward|haut", ("UP", "W", "Z"), "up"), "down": (r"down|back|duck|crouch|bas", ("DOWN", "S"), "down"),
    "restart": (r"restart|reset|recommence", ("R",), ""),
    "jump": (r"jump|saut|flap|accept", ("SPACE", "W", "UP"), "space"), "shoot": (r"shoot|fire|attack|tir", ("CTRL", "X", "F", "ENTER"), ""), "dash": (r"dash|sprint", ("SHIFT",), ""),
}  # fmt: skip
_CALL = re.compile(r"Input\.\w+\(([^)]*)\)|\.is_action\w*\(([^)]*)\)")
_KEY = re.compile(r"\bKEY_(\w+)")


def _name(code: int) -> str:
    return _CODES.get(code) or (chr(code).casefold() if 48 <= code <= 90 else "")


def actions(project: str) -> dict[str, str]:
    """The input actions of a project.godot, each with its first key."""
    part = re.search(r"^\[input\]\s*$(.*?)(?=^\[|\Z)", project, re.M | re.S)
    out: dict[str, str] = {}
    for m in re.finditer(r"^([\w/ .-]+)=\{(.*?)^\}", part[1] if part else "", re.M | re.S):
        codes = [int(c) for c in re.findall(r"\"(?:physical_)?keycode\":(\d+)", m[2])]
        if key := next((n for c in codes if c and (n := _name(c))), ""):
            out[m[1].strip()] = key
    return out


def keys_of(project: str, scripts: list[str]) -> dict[str, str]:
    """What a game listens to: {"left": "a", "jump": "space"}. Only what is
    really read by a script, or else what most games use."""
    own = {**_GIVEN, **actions(project)}
    code = "\n".join(scripts)
    named = [a for m in _CALL.finditer(code) for a in re.findall(r"[\"']([\w/ .-]+)[\"']", m[1] or m[2] or "")]
    pressed = {k.upper() for k in _KEY.findall(code)}
    out: dict[str, str] = {}
    for what, (words, codes, usual) in _MEANS.items():
        for action in dict.fromkeys(named):
            if re.search(rf"(?:^|[^a-z])(?:{words})", action, _I) and action in own:
                out[what] = own[action]
                break
        else:
            if hit := next((c for c in codes if c in pressed), ""):
                out[what] = {"CTRL": "control"}.get(hit, hit.casefold())
            elif usual and not named and not pressed:
                out[what] = usual
    return out


def read_keys(folder: Path) -> dict[str, str]:
    scripts = []
    for f in sorted(folder.rglob("*.gd"))[:200]:
        if "addons" not in f.relative_to(folder).parts and f.stat().st_size < 200_000:
            scripts.append(f.read_text("utf-8", "replace"))
    try:
        project = (folder / "project.godot").read_text("utf-8", "replace")
    except OSError:
        project = ""
    return keys_of(project, scripts)


# ------------------------------------------------------------------ the hands


def lines(step: dict, keys: dict[str, str]) -> list[str]:
    """One step as keys that go down and up again. A key that is no arrow is
    never held together with another one: the safety check asks about every
    such pair, rightly, so he jumps first and steers in the air."""
    held = [keys[k] for k in step.get("hold") or [] if k in keys]
    ms = int(1000 * step["s"])
    out: list[str] = []
    if tap := step.get("tap"):
        out += [f"hold {keys[tap]}", "wait 140", f"release {keys[tap]}"]
        ms = max(300 if held else 0, ms - 140)
    if len(held) > 1 and not set(held) <= {"left", "right", "up", "down"}:  # W and D: in turns
        for i in range(max(1, ms // 120)):
            k = held[i % len(held)]
            out += [f"hold {k}", "wait 120", f"release {k}"]
        return out
    out += [f"hold {k}" for k in held] + [f"wait {ms}"]
    return out + [f"release {k}" for k in reversed(held)]


def game_window(rows: list[dict]) -> dict | None:
    """The game's own window: Godot writes (DEBUG) behind its title."""
    return next((w for w in rows if str(w.get("processName") or "").casefold().startswith("godot") and re.search(r"\(DEBUG\)\s*$", str(w.get("title") or ""))), None)


def moved(before, after) -> float:
    """How much of the picture is another one now, 0 to 1."""
    from PIL import Image, ImageChops

    if before is None or after is None:
        return 1.0
    a, b = (Image.open(BytesIO(f.jpeg)).convert("L").resize((240, 135)) for f in (before, after))
    changed = ImageChops.difference(a, b).point(lambda v: 255 if v > 24 else 0).histogram()[255]
    return changed / (240 * 135)


_SAYS = {"left": "to the left", "right": "to the right", "up": "up", "down": "down"}


def told(steps: list[dict], keys: dict[str, str]) -> str:
    did = []
    for s in steps:
        way = next((_SAYS[h] for h in s.get("hold") or []), "")
        tap = {"jump": "jumped", "shoot": "shot", "dash": "dashed"}.get(s.get("tap", ""), "")
        did.append(" ".join(x for x in (tap or "went", way) if x))
    did = list(dict.fromkeys(did))
    return "I " + (did[0] if len(did) == 1 else ", ".join(did[:-1]) + " and " + did[-1]) + "."


PLAIN = frozenset({"left", "right", "up", "down", "space", *"abcdefghijklmnopqrstuvwxyz", *"0123456789"})


def places() -> list[dict]:
    """The windows of games that Godot runs, its own and those it shows inside
    the editor: where each lies, and whether the keyboard goes to it."""
    import sys

    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes as w

    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    u.GetForegroundWindow.restype = u.GetAncestor.restype = w.HWND
    u.GetAncestor.argtypes = [w.HWND, w.UINT]
    each = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    k.OpenProcess.restype = w.HANDLE
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    k.CloseHandle.argtypes = [w.HANDLE]

    class Gui(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("flags", w.DWORD), *((n, w.HWND) for n in ("active", "focus", "capture", "menu", "move", "caret")), ("rect", w.RECT)]

    gui = Gui(size=ctypes.sizeof(Gui))
    u.GetGUIThreadInfo(0, ctypes.byref(gui))
    found: list[dict] = []

    def name_of(pid: int) -> str:
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return ""
        out, n = ctypes.create_unicode_buffer(600), w.DWORD(600)
        ok = k.QueryFullProcessImageNameW(h, 0, out, ctypes.byref(n))
        k.CloseHandle(h)
        return out.value.rsplit("\\", 1)[-1].casefold() if ok else ""

    names: dict[int, str] = {}

    def look(hwnd, top) -> bool:
        pid = w.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        name = names.setdefault(pid.value, "") or names.update({pid.value: name_of(pid.value)}) or names[pid.value]
        if name.startswith("godot") and u.IsWindowVisible(hwnd):
            text = ctypes.create_unicode_buffer(300)
            u.GetWindowTextW(hwnd, text, 300)
            if re.search(r"\(DEBUG\)\s*$", text.value):
                r = w.RECT()
                u.GetWindowRect(hwnd, ctypes.byref(r))
                if r.right - r.left > 60 and r.bottom - r.top > 60:
                    found.append({"hwnd": hwnd, "inside": bool(top), "rect": (r.left, r.top, r.right, r.bottom), "focus": hwnd in (gui.focus, u.GetForegroundWindow())})
        return True

    def each_top(hwnd, _):
        look(hwnd, 0)
        u.EnumChildWindows(hwnd, each(look), hwnd)
        return True

    u.EnumWindows(each(each_top), 0)
    return found


def part(frame, rect):
    """Only the game of a picture of the screen."""
    from types import SimpleNamespace

    from PIL import Image

    if frame is None or rect is None:
        return frame
    with Image.open(BytesIO(frame.jpeg)) as im:
        im = im.convert("RGB")
        box = (max(0, rect[0]), max(0, rect[1]), min(im.width, rect[2]), min(im.height, rect[3]))
        if box[2] - box[0] < 60 or box[3] - box[1] < 60:
            return frame
        out = BytesIO()
        im.crop(box).save(out, "JPEG", quality=88)
    return SimpleNamespace(jpeg=out.getvalue())


async def in_front(session, b) -> tuple | None:
    """The keyboard goes to the game: its own window comes to the front, one
    inside the editor is clicked. Where it lies. An error when there is none:
    never a key into the editor."""
    import asyncio

    from . import windows_tasks as tasks

    for _ in range(12):
        there = await asyncio.to_thread(places)
        if there:
            break
        await asyncio.sleep(0.25)
    if not there:
        raise InstantError("The game runs, but I don't see its window, so I pressed nothing.")
    game = next((g for g in there if g["focus"]), there[0])
    if game["focus"]:
        return game["rect"]
    row = None
    if not game["inside"]:
        try:
            row = game_window(await tasks.windows())
        except InstantError:
            pass  # a plain Windows, without GlazeWM
    if row is not None:
        await tasks.bring_up(row)
    else:
        x, y = (game["rect"][0] + game["rect"][2]) // 2, (game["rect"][1] + game["rect"][3]) // 2
        await b.raw([f"click {x} {y}"])
    for _ in range(10):
        await asyncio.sleep(0.1)
        if now := next((g for g in await asyncio.to_thread(places) if g["focus"]), None):
            return now["rect"]
    raise InstantError("I could not bring the game to the front, so I pressed nothing.")


async def play(session, b, folder: Path, steps: list[dict]) -> str:
    """Does the steps in the game that runs, and says what came of it."""
    import asyncio

    keys = await asyncio.to_thread(read_keys, folder)
    if (todo := next((s for s in steps if {"solve", "play", "turns"} & s.keys()), None)) is not None:
        # "Play it for me" too, in a game without a jump: it may be a puzzle.
        if "turns" not in todo and ("solve" in todo or "jump" not in keys and {"left", "right", "up", "down"} <= keys.keys()):
            if (said := await solves(session, b, keys, todo.get("solve", 99))) is not None:
                return said
        if not {"left", "right", "up", "down", "jump"} & _own_keys(folder, keys):
            return await by_turns(session, b, rect_of=lambda: in_front(session, b), most=todo.get("turns", 60))
        if "play" not in todo:
            return "I can only solve puzzles where boxes are pushed onto marks yet, and I can't make one out here. So I pressed nothing."
        steps = _some_play(next(s["play"] for s in steps if "play" in s), keys)
    lack = next((k for s in steps for k in [*(s.get("hold") or []), *([s["tap"]] if s.get("tap") else [])] if k not in keys), None)
    if lack is not None:
        there = ", ".join(f"{k} is {v}" for k, v in keys.items())
        raise InstantError(f"This game has no key for “{lack}”." + (f" I found: {there}." if there else " I found no keys in its scripts at all. Say “make the player move with the arrow keys”, and I write it."))
    rect = await in_front(session, b)
    await asyncio.sleep(0.15)
    before, most = part(session.ring.newest(), rect), 0.0
    # What moves there without a key: water, coins, a moving wallpaper behind
    # a window that is not to be seen ("I went to the left" was said of that,
    # tried for real on 2026-12-24).
    first, alone = before, 0.0
    for _ in range(3):
        await asyncio.sleep(0.15)
        now = part(session.ring.newest(), rect)
        alone, before = max(alone, moved(first, now)), now
    gate = getattr(b, "gate", None)
    done: list[dict] = []
    try:
        for step in steps:
            if getattr(session, "stopping", False):
                break
            await _press(b, set(keys.values()), lines(step, keys))
            done.append(step)
            after = part(session.ring.newest(), rect)
            most = max(most, moved(before, after))
            before = after
    finally:
        await _let_go(b, [keys[k] for s in steps for k in [*(s.get("hold") or []), *([s["tap"]] if s.get("tap") else [])]])
    note = told(done, keys)
    if most < 0.0008:
        used = ", ".join(dict.fromkeys(keys[k] for s in done for k in [*(s.get("hold") or []), *([s["tap"]] if s.get("tap") else [])]))
        return f"I pressed {used}, but I see nothing move in the game. Is it paused, or over?"
    if alone > 0.0008 and most < 2 * alone + 0.002:
        used = ", ".join(dict.fromkeys(keys[k] for s in done for k in [*(s.get("hold") or []), *([s["tap"]] if s.get("tap") else [])]))
        return f"I pressed {used}. So much moves there by itself that I can't tell what it did."
    return note


async def _press(b, ours: set[str], what: list[str]) -> None:
    """These lines, and an error when one of them did not go through."""
    import asyncio

    # The key of the step before is up, but the app tells it a moment later:
    # until then the next one would be a pair ("go right and jump" was refused
    # in the real Godot, 2026-12-24).
    gate = b.gate
    told_by = getattr(gate, "reported_held", None)
    for _ in range(40):
        if told_by is None or not told_by() & ours:
            break
        await asyncio.sleep(0.02)
    gate.play_keys, at = PLAIN, len(b.timings)
    try:
        await b.raw(what)
    finally:
        gate.play_keys = frozenset()
    if error := next((str(t.extra["error"]) for t in b.timings[at:][-8:] if t.extra.get("error")), ""):
        raise InstantError(f"I could not press the keys: {error[:120]}")
    if any(t.extra.get("verdict") == "deny" for t in b.timings[at:]):  # "I pressed right, space" was said of a key that was refused
        raise InstantError("The safety check stopped a key, so I did not do that in the game.")


# ------------------------------------------------------------ a puzzle of boxes


async def solves(session, b, keys: dict[str, str], levels: int = 1, seconds: float = 240.0) -> str | None:
    """Reads the level from the picture, finds the pushes and does them, and
    looks after every few keys whether it stands as it should (puzzle.py).
    None when there is no such puzzle to be seen; then nothing was pressed."""
    import asyncio

    from PIL import Image, ImageChops

    from . import puzzle

    if not {"left", "right", "up", "down"} <= keys.keys():
        return None
    rect = await in_front(session, b)
    await asyncio.sleep(0.2)
    ends, ours = time.monotonic() + seconds, set(keys.values())
    stopped = lambda: getattr(session, "stopping", False)  # noqa: E731

    def picture():
        frame = part(session.ring.newest(), rect)
        return Image.open(BytesIO(frame.jpeg)).convert("RGB") if frame is not None else None

    known: list[tuple] = []  # (a picture, what it is), from the level before
    done, pause, moves, size = 0, 60, 0, 0.0
    perhaps = 0  # a level that was gone with its last key, before he saw it solved

    nothing = [None]  # a picture without a level in it: not gone through twice

    async def read():
        im = await asyncio.to_thread(picture)
        small = im.resize((96, 54)).convert("L") if im is not None else None
        if small is not None and nothing[0] is not None and max(ImageChops.difference(small, nothing[0]).getextrema()) < 24:
            return None, [], False
        board = await asyncio.to_thread(puzzle.read, im, size) if im is not None else None
        if board is None:
            nothing[0] = small
            return None, [], False
        names = {}
        for k, p in enumerate(board.pics):
            off, name = min(((float(abs(p - q).max(-1).mean()), name) for q, name in known), default=(99.0, ""))
            if off < 13:
                names[k] = name
        found = await asyncio.to_thread(puzzle.roles, board, names)
        # The same pieces as in the level before: not the words at the end of the game.
        same = len(set(names.values()) & {"wall", "floor", "box", "player", "mark"}) >= 4
        return board, found or (await asyncio.to_thread(puzzle.roles, board) if names else []), same

    async def stands_as(board, readings, wanted, most: float):
        """Looks until the level is as one of the readings says; what it
        looks like in the end, and that reading."""
        until, now = time.monotonic() + most, None
        while True:
            await asyncio.sleep(0.05)
            im = await asyncio.to_thread(picture)
            now = await asyncio.to_thread(puzzle.again, im, board) if im is not None else None
            if now is not None:
                for r, lv in zip(readings, wanted):
                    if (names := puzzle.learnt(now, r, lv)) is not None:
                        return now, names, lv
            if time.monotonic() > until or stopped():
                return now, None, None

    def told(more: str = "") -> str:
        many = f"I solved {done} level{'s' * (done != 1)}, with {moves} move{'s' * (moves != 1)}." if done else ""
        return " ".join(x for x in (many, more) if x)

    try:
        while done < levels:
            board, found, same = await read()
            tries = 0
            while (done or perhaps) and (not found or not found[0][1] or not same) and tries < 1 and not stopped():  # the next one comes up
                await asyncio.sleep(0.6)
                tries, size = tries + 1, 0.0
                board, found, same = await read()
            if perhaps and same:
                done += perhaps
            begun, perhaps = done or perhaps, 0
            if done >= levels:
                break
            if not done and found and not found[0][1]:
                return "This level is solved already: every box is on its mark."
            if not found or not found[0][1] or begun and not same:  # the one before is still to be seen, or the end of the game
                return told("That was the last one I could make out." if levels < 99 else "I see no more of them.") if done else "Something else is on the screen now, so I stopped." if begun else None
            sure, wrong, gone = False, 0, False
            while True:
                r, way = found[0]
                lv = puzzle.level(board, r)
                if not way:
                    return told("I lost track of this level, so I stopped.")
                # Until one key showed that he reads it right, one at a time.
                now_keys = way[: 10 if sure else 1]
                for k in now_keys:
                    if stopped() or time.monotonic() > ends:
                        return told("I stopped in the middle of a level.")
                    await _press(b, ours, [f"hold {keys[k]}", "wait 45", f"release {keys[k]}", f"wait {pause}"])
                    moves += 1
                readings = [q for q, _ in found]
                wanted = [puzzle.after(puzzle.level(board, q), now_keys) for q in readings]
                last = len(now_keys) == len(way)
                now, names, at = await stands_as(board, readings, wanted, 1.2)
                if names is None and last and (now is None or _another(board, now, wanted[0])):
                    gone = not sure and not same
                    break  # the next level was there at once
                if names is not None:
                    board, sure = now, True
                    if at.boxes <= at.marks:
                        r = names
                        break
                    rest = way[len(now_keys) :] if names.items() >= r.items() else await asyncio.to_thread(puzzle.solve, at)
                    if rest is None:
                        return told("Now I see no way to finish this level any more.")
                    found = [(names, rest)]
                    continue
                # It stands in another way than it should: a key was lost, or
                # he took one thing for another.
                wrong += 1
                pause = min(300, pause * 2)
                if wrong > 6:
                    return told("The game does not do what I expect, so I stopped. " + ("" if done else "The rules may be others than pushing boxes onto marks."))
                if now is not None:
                    before = puzzle.level(board, r)
                    names, here_ = next(((x, one) for one in puzzle.lost(before, now_keys) if (x := puzzle.learnt(now, r, one)) is not None), (None, None))
                    if here_ is not None and (sure or here_ != before) and (rest := await asyncio.to_thread(puzzle.solve, here_)) is not None:
                        board, found, sure = now, [(names, rest)], True
                        continue
                if now is not None and not sure and now.cells == board.cells and len(found) > 1:
                    found = found[1:]  # nothing moved: the player is another one
                    continue
                if wrong > 1 and "restart" in keys:
                    await _press(b, ours, [f"hold {keys['restart']}", "wait 45", f"release {keys['restart']}", "wait 400"])
                board, found, _ = await read()
                sure = False
                if not found:
                    return told("I lost track of this level, so I stopped.")
            size = board.size
            if gone:
                perhaps = 1
            else:
                done += 1
                session.latest = f"Niveau {done} réussi." if getattr(session, "french", False) else f"Level {done} solved."  # company.py tells it
            known = [(board.pics[k], name) for k, name in r.items() if k < len(board.pics)]
            if done < levels or perhaps:
                await _next_level(session, picture, board)
        return told()
    finally:
        await _let_go(b, list(ours))


def _another(before, now, wanted) -> bool:
    """Another level than the one that was solved: its walls are elsewhere."""
    return sum(a != c for x, y, a in before.all() for c in (now.cells[y][x],)) > 2 * len(wanted.boxes) + 4


async def _next_level(session, picture, board, most: float = 4.0) -> None:
    """Until something else is there and stays as it is."""
    import asyncio

    from . import puzzle

    until, last = time.monotonic() + most, board.cells
    while time.monotonic() < until and not getattr(session, "stopping", False):
        await asyncio.sleep(0.15)
        im = await asyncio.to_thread(picture)
        now = await asyncio.to_thread(puzzle.again, im, board) if im is not None else None
        cells = now.cells if now is not None else None
        if cells != board.cells and cells == last:
            return
        last = cells


def _own_keys(folder: Path, keys: dict[str, str]) -> set[str]:
    """What the scripts of a game really listen to: nothing for one that is
    played with the mouse (read_keys then tells what most games use)."""
    for f in sorted(folder.rglob("*.gd"))[:200]:
        if "addons" not in f.relative_to(folder).parts and f.stat().st_size < 200_000:
            code = f.read_text("utf-8", "replace")
            if _KEY.search(code) or _CALL.search(code):
                return set(keys)
    return set()


async def by_turns(session, b, rect_of, most: int = 60) -> str:
    """A game that waits for him, with cards or buttons: turns.py thinks, here
    is what it sees and presses. Only inside the game's own window."""
    from . import pilot, rewrite, sight, turns
    from .answers import get_provider

    rect, spots = await rect_of(), {}
    p = pilot.Pilot(session, b, "play the game", get_provider(session.cfg.provider, session.cfg))

    async def look() -> turns.Look:
        await p.see()
        found = []
        for n, e in p.table.elements.items() if p.table is not None else ():
            name, box = " ".join(pilot.element_name_of(e).split()), sight._box(e)
            if name and box and rect[0] <= box[0] < rect[2] and rect[1] <= box[1] < rect[3]:
                found.append((n, name + (" (off)" if e.get("enabled") is False else ""), box))
        # Numbered from the top anew: the same thing keeps its number while nothing moves.
        there = sorted(turns.cards(found), key=lambda t: (t[2][1] // 16, t[2][0]))
        spots.clear()
        spots.update({i: box for i, (_, _, box) in enumerate(there, 1)})
        names = {i: name for i, (_, name, _) in enumerate(there, 1)}
        lines: dict[int, list[str]] = {}
        for i, (_, _, y, h) in ((i, (b[0], b[2], b[1], b[3])) for i, b in spots.items()):
            row = next((k for k in lines if abs(k - y - h // 2) <= max(6, h // 3)), y + h // 2)
            lines.setdefault(row, []).append(names[i])
        cards = [name for name in names.values() if turns._COST.search(name) and ", " in name]
        return turns.Look([f"[{i}] {name}" for i, name in names.items()], names, lines=[*(" ".join(x for x in row if x not in cards) for row in lines.values()), *cards])

    async def click(n: int, now) -> None:
        nonlocal rect
        rect = await rect_of()  # never a click into another window that came up
        x, y = spots[n][0] + spots[n][2] // 2, spots[n][1] + spots[n][3] // 2
        if rect[0] <= x < rect[2] and rect[1] <= y < rect[3] and (error := await p.raw([f"click {x} {y}"])):
            raise InstantError(f"I could not click there in the game: {error[:100]}.")

    async def key(name: str) -> None:
        await rect_of()
        await _press(b, {name}, [f"hold {name}", "wait 60", f"release {name}"])

    async def ask(system: str, user: str) -> str:
        return await rewrite._ask(session, system, user, 260, 0.1) or ""

    async def say(why: str) -> None:
        session.latest = f"Tour {game.turns} joué." if getattr(session, "french", False) else f"Turn {game.turns} played."

    game = turns.Game(look, click, key, ask, lambda: getattr(session, "stopping", False), say)
    return await game.play(most)


async def _let_go(b, keys: list[str]) -> None:
    held = [k for k in dict.fromkeys(keys) if k in getattr(getattr(b, "gate", None), "held", ())]
    if held:
        await b.raw([f"release {k}" for k in held])


def _some_play(seconds: float, keys: dict[str, str]) -> list[dict]:
    """Without looking yet: on and on to the right with jumps, and back a
    little, as one tries a game out."""
    way = "right" if "right" in keys else next((k for k in ("up", "left", "down") if k in keys), "")
    jump = "jump" if "jump" in keys else "shoot" if "shoot" in keys else ""
    round_ = [{"hold": [way] if way else [], "s": 0.7}, {"hold": [way] if way else [], "tap": jump, "s": 0.9} if jump else {"hold": [way] if way else [], "s": 0.6}]
    if way == "right" and "left" in keys:
        round_ += [round_[0], round_[1], {"hold": ["left"], "s": 0.5}]
    steps, left = [], seconds
    while left > 0 and (way or jump):
        for s in round_:
            steps.append(s)
            left -= s["s"]
            if left <= 0:
                break
    return steps
