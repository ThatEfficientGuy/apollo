"""Shortcuts that never reach the program in front: GlazeWM takes them first.
"Go back" pressed Alt+Left, which moved to another window here, and Spotify's
Alt+Shift+Q for its queue closed Spotify (both seen on 2026-12-23)."""

from __future__ import annotations

import os
import re
from pathlib import Path

_NAMES = {
    "ctrl": "control", "lctrl": "control", "rctrl": "control", "control": "control", "alt": "option", "lalt": "option", "ralt": "option", "menu": "option", "option": "option", "lshift": "shift", "rshift": "shift",
    "win": "cmd", "lwin": "cmd", "rwin": "cmd", "super": "cmd", "command": "cmd", "enter": "return", "esc": "escape", "back": "delete", "backspace": "delete", "del": "forwarddelete", "delete": "forwarddelete",
    "page_up": "pageup", "page_down": "pagedown", "prior": "pageup", "next": "pagedown",
}  # fmt: skip
_HELD = {"control", "option", "shift", "cmd"}
# Keys of their own on many keyboards, which every browser and Explorer know.
_SAME = {frozenset({"option", "left"}): "browserback", frozenset({"option", "right"}): "browserforward"}

_read: tuple[str, float, frozenset] = ("", 0.0, frozenset())


def _chord(text: str) -> frozenset[str]:
    return frozenset(_NAMES.get(k, k) for k in (p.strip().casefold() for p in text.split("+")) if k)


def parse(config: str) -> frozenset[frozenset[str]]:
    """The shortcuts of a GlazeWM config.yaml. Single keys belong to one of its
    modes (resizing), which is off most of the time."""
    out = set()
    lines = [re.sub(r"(?:^|\s)#.*$", "", line) for line in config.splitlines()]
    for m in re.finditer(r"^\s*(?:- )?bindings:\s*(?:\[(?P<one>[^\]]*)\]|(?P<many>(?:\n\s*- [^\n:]+)+))", "\n".join(lines), re.M):
        for key in re.findall(r"['\"]([^'\"]+)['\"]", m["one"] or "") or re.findall(r"-\s*['\"]?([\w+]+)", m["many"] or ""):
            chord = _chord(key)
            if chord & _HELD and chord - _HELD:
                out.add(chord)
    return frozenset(out)


def taken() -> frozenset[frozenset[str]]:
    """What the window manager that runs now takes for itself."""
    global _read
    from . import windows_tasks as tasks

    if not tasks.tiles():
        return frozenset()
    path = Path(os.environ.get("GLAZEWM_CONFIG_PATH") or Path.home() / ".glzr" / "glazewm" / "config.yaml")
    try:
        at = path.stat().st_mtime
        if _read[:2] != (str(path), at):
            _read = str(path), at, parse(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return frozenset()
    return _read[2]


def _spoken(keys) -> str:
    names = {"control": "Ctrl", "option": "Alt", "shift": "Shift", "cmd": "Windows", "return": "Enter"}
    order = ("control", "option", "shift", "cmd")
    return "+".join(names.get(k, k.capitalize()) for k in sorted(keys, key=lambda k: (order.index(k) if k in order else 9, k)))


def instead(keys, line: str, asked: str = "", back: bool = True) -> tuple[str, str]:
    """(the line to send, why it is not sent). `asked`: the user's words; when
    they name the keys themselves, they mean their window manager. `back`: the
    app knows the Back and Forward keys."""
    chord = frozenset(_NAMES.get(str(k).casefold(), str(k).casefold()) for k in keys)
    if not chord & _HELD or chord not in taken() or re.search(r"\b(?:alt|option|ctrl|control|shift|win|windows key)\b", asked, re.I):
        return line, ""
    if back and (same := _SAME.get(chord)):
        return re.sub(r"^(\s*press\s+)\S+", rf"\g<1>{same}", line), ""
    return line, f"{_spoken(chord)} belongs to the window manager of this PC, the program would never get it. Use a button, a menu or another shortcut"
