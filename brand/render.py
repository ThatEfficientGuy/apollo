"""The README's pictures, from the pages in this folder.   python brand/render.py [name ...]

Needs Pillow and a Chromium browser (Edge, Chrome, or BROWSER=path). It runs without a window.
"""

import os, subprocess, sys, tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = next(p for p in (HERE.parent / "public/docs/images", HERE.parent / "docs/images") if p.is_dir())
KNOWN = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
BROWSER = os.environ.get("BROWSER") or next(p for p in KNOWN if Path(p).is_file())
PAGES = {"how": ("how-it-works", 900), "learn": ("learning", 820), "hero": ("hero", 860), "gallery": ("gallery", 1130)}

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
    for page in sys.argv[1:] or PAGES:
        name, high = PAGES[page]
        for look in ("light", "dark"):
            to = OUT / f"{name}-{look}.png"
            to.unlink(missing_ok=True)
            flags = ["--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--allow-file-access-from-files", f"--user-data-dir={profile}", "--force-device-scale-factor=1.5", f"--window-size=1600,{high + 200}", f"--screenshot={to}"]
            p = subprocess.Popen([BROWSER, *flags, f"{(HERE / (page + '.html')).as_uri()}#{look}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                p.wait(20)
            except subprocess.TimeoutExpired:
                p.kill()
            if not to.is_file():
                sys.exit(f"{BROWSER} made no picture of {page}")
            im = Image.open(to).convert("RGB").crop((0, 0, 2400, int(high * 1.5)))
            im.save(to, optimize=True)
            print(to.name, im.size, to.stat().st_size // 1000, "KB")
