"""What a safety question says, in words anybody understands.

It used to show the line of the plan: `type "\\n"`, `click 723 871 left`. The
user could not tell what was asked (user report). Now it says what will
happen, where, and why it is asked. `kind` picks the card's icon."""

from __future__ import annotations

import re

from ..commands import element_name, element_role

_KEYS = {
    "control": "Ctrl", "ctrl": "Ctrl", "option": "Alt", "alt": "Alt", "shift": "Shift", "cmd": "Windows", "win": "Windows", "return": "Enter", "enter": "Enter", "escape": "Escape",
    "delete": "Delete", "forwarddelete": "Delete", "backspace": "Backspace", "space": "Space", "tab": "Tab", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
}  # fmt: skip
_CLOSES = ({"alt", "f4"}, {"control", "w"}, {"control", "shift", "w"}, {"control", "q"}, {"control", "f4"})
_ROLES = {"checkbox": "the checkbox ", "tab": "the tab ", "field": "the box ", "combobox": "the list ", "document": "the page ", "link": "", "button": ""}


def _cut(text: str, most: int = 160) -> str:
    text = " ".join(re.sub(r"[“”\"]", "'", text).split())
    return text if len(text) <= most else text[: most - 1].rstrip() + "…"


def keys(names) -> str:
    order = {"control": 0, "ctrl": 0, "option": 1, "alt": 1, "shift": 2, "cmd": 3, "win": 3}
    return "+".join(_KEYS.get(k, k.upper() if len(k) < 4 else k.capitalize()) for k in sorted((str(n).lower() for n in names), key=lambda k: order.get(k, 9)))


def question(cmd, reason: str, app: str | None, target: dict | None, down=()) -> tuple[str, str, str]:
    """(what will happen, as a question; why it is asked; kind). `down`: the
    keys held already, which make a shortcut of the next one."""
    where = f" in {_cut(app, 40)}" if app else ""
    verb, name = cmd.verb, _cut(element_name(target), 70) if target else ""
    dialog = _cut(str((target or {}).get("dialog") or ""), 120)
    if verb == "type" and set(down) - {"shift"}:
        names = [*down, *(["return"] if cmd.args["text"][-1:] in "\r\n" else []), *cmd.args["text"].strip()[:1].lower()]
        return f"Press {keys(names)}{where}?", "This may send or submit what is written.", "keys"
    if verb in ("type", "el_type"):
        text = cmd.args["text"]
        if not text.strip():
            if re.search(r"[\r\n]", text):
                return f"Press Enter{where}?", "In a chat, Enter sends the message.", "send"
            return f"Type a space{where}?", "It may press the selected button.", "type"
        into = f" in “{name}”" if name and element_role(target) in ("field", "combobox", "document") else where
        why = "Nothing is sent, only typed."
        if re.search(r"[\r\n]", text.strip("\r\n")) or text[-1:] in "\r\n":
            why = "It has line breaks: in a chat, each one sends a message."
        elif "Freefall" in reason or "escape codes" in reason or "Defender" in reason:
            why = "It looks like a command for this computer. Say no unless you asked for it."
        return f"Type this{into}? “{_cut(text)}”", why, "type"
    if verb in ("press", "hold"):
        held = {str(k).lower() for k in (*(cmd.args.get("keys") or [cmd.args.get("key")]), *down) if k}
        held = {{"ctrl": "control", "option": "alt", "enter": "return"}.get(k, k) for k in held}
        if held in _CLOSES:
            return f"Close this window or tab{where}?", "What is not saved could be lost.", "close"
        if reason.startswith("deletes") or held & {"delete", "forwarddelete"}:
            return f"Delete what is selected{where}?", "I press the Delete key for that.", "delete"
        if "return" in held:
            return f"Press {keys(held)}{where}?", "This may send or submit what is written." if held != {"return"} or not name else f"“{name}” is selected: this may send it.", "send"
        why = f"“{name}” is selected: this presses it." if name else "This shortcut can change more than this window." if reason.startswith("system") else "I am not sure what it does here."
        return f"Press {keys(held)}{where}?", why, "keys"
    if verb in ("click", "double", "el_press", "right"):
        does = "Double-click" if verb == "double" else "Click"
        if name:
            why = f"It answers: “{dialog}”" if dialog and dialog.casefold() != name.casefold() else "I ask before buttons that send, delete, pay or save."
            return f"{does} {_ROLES.get(element_role(target), '')}“{name}”{where}?", why, _kind(name)
        return f"{does} the spot I am pointing at{where}?", "It has no name I can read, so look at my cloud first.", "click"
    if verb == "drag":
        return f"Drag from one place to another{where}?", "This can move or change something.", "click"
    if verb == "open":
        return f"Open {_cut(cmd.args.get('text', ''), 90)}?", "You did not name it, so I ask first.", "open"
    return f"Do the next step{where}?", _cut(cmd.raw, 90), "keys"


def _kind(name: str) -> str:
    for kind, words in (
        ("delete", r"delete|remove|erase|clear|empty|supprim|effac|enlever|vider"),
        ("pay", r"pay|buy|order|purchase|checkout|check out|achet|command|payer"),
        ("send", r"send|submit|post|publish|reply|share|envoy|publi|partag|r[ée]pond"),
        ("close", r"close|quit|exit|discard|don't save|ferm|quitt"),
    ):
        if re.search(rf"\b(?:{words})", name, re.I):
            return kind
    return "click"
