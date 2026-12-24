"""Where something without a text is on the picture: an icon, a person, a
colour. Asked of the user's own model, only when the list of what can be read
does not have it (`look` in pilot.py)."""

from __future__ import annotations

import re
from dataclasses import replace
from io import BytesIO

from PIL import Image

from ..providers.base import Message, ProviderError

EDGE = 1280  # small icons are lost at 1024, and 1536 takes twice as long
_ASK = (
    "Find in this picture: {what}. Answer only with the box around it as [x1, y1, x2, y2], in thousandths of the picture's width and height (0 to 1000), "
    "or with none when it is not there."
)

_SURE = "This is a small piece of a computer screen. Is {what} in the middle of it? Answer only yes or no."


def box(reply: str) -> tuple[float, float, float, float] | None:
    """The box in a reply, as parts of 1; a point is a small box."""
    if re.search(r"\bnone\b|not (?:there|visible|found)", reply, re.I) and not re.search(r"\d{2,}", reply):
        return None
    found = [float(v) for v in re.findall(r"\d+(?:\.\d+)?", reply)][:4]
    if len(found) == 2:
        x, y = found
        found = [x - 8, y - 12, x + 8, y + 12]
    if len(found) != 4 or max(found) > 1000.5:
        return None
    scale = 1.0 if max(found) <= 1.0 else 1000.0
    x1, y1, x2, y2 = (min(1.0, max(0.0, v / scale)) for v in found)
    return (x1, y1, x2, y2) if x2 > x1 and y2 > y1 else None


async def point(session, provider, what: str, frame, table) -> dict | None:
    """The place as `x, y, w, h` in the frame's pixels, None when it is not
    seen or the model reads no pictures."""
    if frame is None or not getattr(provider, "supports_images", False):
        return None
    front = next((w for w in getattr(session, "ax_shown", None) or [] if isinstance(w, dict) and w.get("front")), None)
    with Image.open(BytesIO(frame.jpeg)) as im:
        im = im.convert("RGB")
        area = (0, 0, im.width, im.height)
        if front is not None and all(isinstance(front.get(k), int) for k in "xywh") and front["w"] > 200 and front["h"] > 150:
            area = (max(0, front["x"]), max(0, front["y"]), min(im.width, front["x"] + front["w"]), min(im.height, front["y"] + front["h"]))
        part = im.crop(area)
        if max(part.size) > EDGE:
            s = EDGE / max(part.size)
            part = part.resize((max(1, round(part.width * s)), max(1, round(part.height * s))), Image.Resampling.LANCZOS)
        out = BytesIO()
        part.save(out, "JPEG", quality=90)
    shot = replace(frame, jpeg=out.getvalue(), width=part.width, height=part.height)
    edge, provider.image_edge = getattr(provider, "image_edge", 0), 0
    try:
        reply = "".join([c async for c in provider.stream([Message("user", _ASK.format(what=what[:120]))], images=[shot], max_tokens=48)])
    except ProviderError:
        return None
    finally:
        provider.image_edge = edge
    if (b := box(reply)) is None:
        return None
    w, h = area[2] - area[0], area[3] - area[1]
    found = dict(x=round(area[0] + b[0] * w), y=round(area[1] + b[1] * h), w=max(4, round((b[2] - b[0]) * w)), h=max(4, round((b[3] - b[1]) * h)))
    return found if await _is_it(provider, what, frame, found) else None


async def _is_it(provider, what: str, frame, found: dict) -> bool:
    """A second look, at the small piece alone. Asked for an icon that is not
    there the model still gave a place, 11 times of 15, and that was clicked;
    looking again it said no to 10 of the 11 (measured 2026-12-23)."""
    m = max(36, found["w"] * 0.6, found["h"] * 0.6)
    cx, cy = found["x"] + found["w"] / 2, found["y"] + found["h"] / 2
    with Image.open(BytesIO(frame.jpeg)) as im:
        piece = im.convert("RGB").crop((int(max(0, cx - m)), int(max(0, cy - m)), int(min(im.width, cx + m)), int(min(im.height, cy + m))))
    if min(piece.size) < 4:
        return False
    if max(piece.size) < 200:
        piece = piece.resize((piece.width * 4, piece.height * 4), Image.Resampling.LANCZOS)
    out = BytesIO()
    piece.save(out, "JPEG", quality=92)
    shot = replace(frame, jpeg=out.getvalue(), width=piece.width, height=piece.height)
    try:
        said = "".join([c async for c in provider.stream([Message("user", _SURE.format(what=what[:120]))], images=[shot], max_tokens=4)])
    except ProviderError:
        return False
    return not re.match(r"\W*no\b", said, re.I)
