"""Refine visual annotations only. Never redirect a mouse or keyboard action."""

from io import BytesIO

from PIL import Image

from .. import draw


def borders(frame, rect):
    """Find four continuous contrasting edges near an estimated rectangle."""
    x, y, w, h = rect
    if w < 24 or h < 18:
        return None
    try:
        with Image.open(BytesIO(frame.jpeg), formats=["JPEG"]) as im:
            if im.size != (frame.width, frame.height):
                return None
            crop = im.crop((x, y, x + w, y + h)).convert("L")
    except (OSError, ValueError):
        return None

    # Sample perpendicular to the edge. Demand consistent support across the
    # middle of the box so letters and nearby icons do not win by themselves.
    def sides(image):
        width, height = image.size
        pixels = image.load()
        points = range(width // 3, 2 * width // 3, max(1, width // 96))

        def score(i):
            return sum(abs(pixels[j, i] - pixels[j, i - 1]) >= 40 for j in points)

        above = range(1, height // 3 + 1)
        below = range(height - 1, 2 * height // 3 - 1, -1)
        first, last = max(above, key=score), max(below, key=score)
        if min(score(first), score(last)) < 0.8 * len(points):
            return None
        return first, last

    vertical = sides(crop)
    horizontal = sides(crop.transpose(Image.Transpose.TRANSPOSE))
    if vertical and horizontal:
        left, right = horizontal
        top, bottom = vertical
        if right - left >= 0.45 * w and bottom - top >= 0.45 * h:
            return x + left, y + top, right - left, bottom - top
    return None


def refine_box(cmd, frame, table):
    if cmd.verb != "box" or not (cmd.source or "").startswith("bbox "):
        return cmd
    keys = ("x", "y", "w", "h")
    rect = tuple(cmd.args[k] for k in keys)
    x, y, w, h = rect
    candidates = []
    for el in table.elements.values() if table else ():
        a, b, c, d = (el[k] for k in keys)
        if a < 0 or b < 0 or a + c > frame.width or b + d > frame.height:
            continue
        if not (a <= x + w / 2 < a + c and b <= y + h / 2 < b + d):
            continue
        intersection = max(0, min(a + c, x + w) - max(x, a)) * max(0, min(b + d, y + h) - max(y, b))
        overlap = intersection / (w * h + c * d - intersection)
        if overlap >= 0.55:
            candidates.append((a, b, c, d))
    if len(candidates) > 1:
        return cmd
    corrected = candidates[0] if candidates else borders(frame, rect)
    if corrected:
        cmd.args.update(zip(keys, corrected, strict=True))
        cmd.raw = draw.format_line(cmd)
    return cmd
