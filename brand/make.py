"""Draws Apollo's icon, logo and the pictures of the Windows installer.

    python brand/make.py            (needs Pillow)

The cloud is the companion's own outline (clients/windows-app/src/ui/pointer.rs),
so the icon and the pointer on the screen are one shape.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
PACKAGING = HERE.parent / "clients/windows/packaging"
ACCENT, LIGHT, INK = (31, 134, 199), (59, 167, 232), (16, 33, 48)
EDGE = (18, 84, 128)


def arc(a, b, r, out, steps=24):
    """From a to b round a circle of radius r, bulging outwards (as SVG's A r r 0 0 1)."""
    (x0, y0), (x1, y1) = a, b
    mx, my, dx, dy = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    d = math.hypot(dx, dy)
    r = max(r, d / 2)
    h = math.sqrt(max(0.0, r * r - d * d / 4))
    cx, cy = mx - dy / d * h, my + dx / d * h
    t0, t1 = math.atan2(y0 - cy, x0 - cx), math.atan2(y1 - cy, x1 - cx)
    while t1 < t0:
        t1 += 2 * math.pi
    out += [(cx + r * math.cos(t0 + (t1 - t0) * k / steps), cy + r * math.sin(t0 + (t1 - t0) * k / steps)) for k in range(1, steps + 1)]


def outline():
    p = [(7.0, 3.0), (38.0, 34.0)]
    arc((38, 34), (31, 45), 6.5, p)
    arc((31, 45), (17, 48.5), 7.5, p)
    arc((17, 48.5), (7, 42), 6.5, p)
    return p


def cloud(high: int) -> Image.Image:
    """The mark alone, `high` pixels tall."""
    big = 4
    unit = high * big / 56
    w, h = int(42 * unit), high * big
    pts = [((x - 4.5) * unit, (y - 1) * unit) for x, y in outline()]
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    fill = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(fill)
    for y in range(h):
        k = y / h
        d.line([(0, y), (w, y)], fill=tuple(round(a + (b - a) * k) for a, b in zip((96, 190, 245), ACCENT)))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(fill, (0, 0), mask)
    line = ImageDraw.Draw(out)
    line.line([*pts, pts[0], pts[1]], fill=(*EDGE, 255), width=max(1, round(1.7 * unit)), joint="curve")
    shine = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    s = ImageDraw.Draw(shine)
    s.line([((11.2 - 4.5) * unit, 14 * unit), ((11.2 - 4.5) * unit, 27 * unit)], fill=(255, 255, 255, 150), width=round(1.8 * unit))
    return Image.alpha_composite(out, shine).resize((w // big, high), Image.LANCZOS)


def sky(size, top=(250, 253, 255), low=(205, 232, 250)) -> Image.Image:
    im = Image.new("RGB", size)
    d = ImageDraw.Draw(im)
    for y in range(size[1]):
        k = y / max(1, size[1] - 1)
        d.line([(0, y), (size[0], y)], fill=tuple(round(a + (b - a) * k) for a, b in zip(top, low)))
    return im


def icon(size: int) -> Image.Image:
    big = 1024
    out = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if size >= 40:  # a tile behind it; smaller, the mark alone reads better
        tile = Image.new("L", (big, big), 0)
        ImageDraw.Draw(tile).rounded_rectangle([24, 24, big - 24, big - 24], 230, fill=255)
        out.paste(sky((big, big)), (0, 0), tile)
        ImageDraw.Draw(out).rounded_rectangle([24, 24, big - 24, big - 24], 230, outline=(150, 208, 243, 255), width=14)
        mark = cloud(660)
    else:
        mark = cloud(1000)
    at = ((big - mark.width) // 2 + (18 if size >= 40 else 0), (big - mark.height) // 2)
    shadow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    shadow.paste((20, 84, 130, 90), (at[0] + 6, at[1] + 22), mark.getchannel("A"))
    if size >= 40:
        out = Image.alpha_composite(out, shadow.filter(ImageFilter.GaussianBlur(22)))
    out.paste(mark, at, mark)
    return out.resize((size, size), Image.LANCZOS)


def font(size: int, bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/" + ("seguisb.ttf" if bold else "segoeui.ttf"), size)


def logo(ink) -> Image.Image:
    im = Image.new("RGBA", (1000, 280), (0, 0, 0, 0))
    mark = cloud(230)
    im.paste(mark, (20, 24), mark)
    ImageDraw.Draw(im).text((226, 140), "Apollo", font=font(200, True), fill=ink, anchor="lm")
    return im.crop(im.getbbox())


def installer():
    # WiX: a 493x312 page whose words stand on the right, and a 493x58 band
    # whose words stand on the left. Drawn twice as large it would be cut.
    page = Image.new("RGB", (493, 312), "white")
    page.paste(sky((164, 312), (244, 250, 255), (178, 219, 246)), (0, 0))
    mark = cloud(120)
    page.paste(mark, (40, 74), mark)
    d = ImageDraw.Draw(page)
    d.text((82, 224), "Apollo", font=font(25, True), fill=INK, anchor="mm")
    d.text((82, 249), "You talk. I do it.", font=font(12), fill=(70, 100, 122), anchor="mm")
    page.save(PACKAGING / "dialog.bmp")
    band = Image.new("RGB", (493, 58), "white")
    mark = cloud(42)
    band.paste(mark, (445, 8), mark)
    band.save(PACKAGING / "banner.bmp")


def svg() -> str:
    path = "M7 3 L38 34 A6.5 6.5 0 0 1 31 45 A7.5 7.5 0 0 1 17 48.5 A6.5 6.5 0 0 1 7 42 Z"
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="3 0 44 56" width="88" height="112">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#60bef5"/><stop offset="1" stop-color="#1f86c7"/></linearGradient></defs>'
        f'<path d="{path}" fill="url(#g)" stroke="#125480" stroke-width="1.7" stroke-linejoin="round"/>'
        '<path d="M11.2 15 V28" stroke="#fff" stroke-opacity=".6" stroke-width="1.8" stroke-linecap="round"/></svg>\n'
    )


if __name__ == "__main__":
    sizes = [256, 128, 64, 48, 40, 32, 24, 20, 16]
    all_ = [icon(s) for s in sizes]
    all_[0].save(HERE / "apollo.ico", sizes=[(s, s) for s in sizes], append_images=all_[1:])
    icon(512).save(HERE / "icon.png", optimize=True)
    logo((*INK, 255)).save(HERE / "logo-light.png", optimize=True)
    logo((238, 246, 252, 255)).save(HERE / "logo-dark.png", optimize=True)
    (HERE / "mark.svg").write_text(svg(), "utf-8")
    installer()
    print("drawn")
