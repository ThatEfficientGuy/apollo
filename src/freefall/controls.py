"""Resolve a complete, explicit request against one fresh UIA table.

Only plain requests that name their controls are handled here ("type Rome in
the City field, then click the Preview button"). Anything else goes to the
planner. A named control the table does not hold is refused, not guessed.
"""

import re

from .commands import element_name, element_role, quote

_ONCE = r"(?: (?:just )?once)?"
_PRESS = r"(?P<pverb>click|press|hit|tap)(?: on)? (?:the )?(?P<target>[\w -]{1,56}?)" + _ONCE
_WRITE = (
    r"(?:type|write|enter|put) (?P<text>\"[^\"\r\n]{1,128}\"|[\w-]+(?: [\w-]+){0,3}) (?:in|into) "
    r"(?:the )?(?P<field>[\w -]{1,48}?)(?P<fsuffix> (?:field|box))?"
)
_TYPE_TASK = re.compile(rf"{_WRITE}(?:,? (?:and then|and|then) (?P<press>{_PRESS}))?[.!]?", re.I)
_BUTTON_TASK = re.compile(rf"(?P<press>{_PRESS})[.!]?", re.I)
_PRESS_PART = re.compile(_PRESS, re.I)
# Fields whose content must never come from a spoken or typed request.
_SECRET_FIELDS = {"password", "pin", "passcode"}
# "the Preview button then the Save button", "every Next button": more than one press.
_MANY = re.compile(r"\b(?:and|then|or|every|each|all|both|until|again|repeatedly|twice|thrice|times)\b", re.I)


def _button(press: str):
    """(name, explicit) for a press: name None means the only button.
    explicit: the request said "button", so a missing one is refused."""
    m = _PRESS_PART.fullmatch(press)
    if not m:
        return None
    target = m["target"].strip()
    low = target.casefold()
    if low in {"button", "only button"}:
        return None, True
    if low.endswith(" button"):
        return target[: -len(" button")].strip(), True
    # "press X" without "button" may be a key ("press enter"): keys stay instant.
    return (target, False) if m["pverb"].lower() in {"click", "tap"} else False


def _squeeze(seg):
    """Collapse runs of whitespace in a plain (unquoted) segment, keeping one
    space where the segment touched a quote boundary."""
    mid = " ".join(seg.split())
    if not mid:
        return " " if seg else ""
    return (" " if seg[0].isspace() else "") + mid + (" " if seg[-1].isspace() else "")


def _normalize(task):
    """Collapse runs of whitespace outside quoted spans; quoted text is kept
    exactly as written (FF-001: the user's spacing inside quotes is data).
    A quote holding a tab or a line break is refused (None): such text is
    never typed from a request."""
    out, plain, quoted = [], [], []
    in_quote = False
    for ch in task:
        if ch == '"':
            if in_quote:
                if any(c in "\t\r\n" for c in quoted):
                    return None
                out.append('"' + "".join(quoted) + '"')
                quoted = []
                in_quote = False
            else:
                out.append(_squeeze("".join(plain)))
                plain = []
                in_quote = True
        elif in_quote:
            quoted.append(ch)
        else:
            plain.append(ch)
    if in_quote:
        return None  # a quote that never closes is not a plain request
    out.append(_squeeze("".join(plain)))
    return "".join(out).strip()


def _parse(task):
    """The request's parts, or None when it is not a plain named-control request."""
    task = _normalize(task)
    if task is None:
        return None
    if len(task) > 300:
        return None
    write = _TYPE_TASK.fullmatch(task)
    match = write or _BUTTON_TASK.fullmatch(task)
    if not match:
        return None
    parts = {}
    if write:
        text = match["text"]
        if not text.startswith('"') and re.search(r"\b(and|then|or|my|the|password|secret)\b", text, re.I):
            return None
        # Without "field" or "box" the field name must stand alone ("Put Blue in Name").
        parts["field"] = (match["field"], bool(match["fsuffix"]))
        parts["text"] = text[1:-1] if text.startswith('"') else text
    if match["press"]:
        button = _button(match["press"])
        if button is False or button is None:
            return None
        parts["button"] = button
    return parts


def single_press(task):
    """The button's name when the whole request is one press of one button it
    names ("Press the Preview button."), else None."""
    parts = _parse(task)
    if not parts or set(parts) != {"button"}:
        return None
    name, explicit = parts["button"]
    return name if explicit and name and not _MANY.search(name) else None


def _hits(table, role, name):
    return [
        (n, el)
        for n, el in table.elements.items()
        if element_role(el) == role and (name is None or element_name(el).casefold() == name.casefold())
    ]


def _usable(table):
    return (
        bool(table and table.elements)
        and not table.truncated
        and not any(el.get("layer") for el in table.elements.values())
    )


def named_actions(task, table):
    parts = _parse(task)
    if not parts or not _usable(table):
        return []

    def resolve(role, name):
        hits = _hits(table, role, name)
        if len(hits) != 1:
            return None
        n, el = hits[0]
        return n if el.get("enabled") is not False else None

    lines = []
    if "field" in parts:
        field, _ = parts["field"]
        text = parts["text"]
        n = resolve("field", field)
        if not n or not text.isprintable() or field.casefold() in _SECRET_FIELDS:
            return []
        if table.elements[n].get("value"):
            return []
        lines.append(f"type #{n} {quote(text)}")
    if "button" in parts:
        n = resolve("button", parts["button"][0])
        if not n:
            return []
        lines.append(f"press #{n}")
    return lines


def missing_control(task, table):
    """The name of a control the request names explicitly ("the Export
    button", "the City field") that no element on screen carries, else None.
    Such a request is refused: a planner would guess another control."""
    parts = _parse(task)
    if not parts or not _usable(table):
        return None
    if "field" in parts:
        field, explicit = parts["field"]
        if explicit and not any(element_name(el).casefold() == field.casefold() for el in table.elements.values()):
            return f"{field} field"
    if "button" in parts:
        name, explicit = parts["button"]
        if name is None and not _hits(table, "button", None):
            return "button"
        if (
            name is not None
            and explicit
            and not any(element_name(el).casefold() == name.casefold() for el in table.elements.values())
        ):
            return f"{name} button"
    return None
