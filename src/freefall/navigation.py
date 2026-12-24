"""Exact Windows browser requests. Only the bound browser can satisfy an explicit target."""

import re

from .open_links import instant_link, link_error

SITES = {
    "youtube": "www.youtube.com",
    "github": "github.com",
    "google": "www.google.com",
    "reddit": "www.reddit.com",
    "wikipedia": "www.wikipedia.org",
    "twitch": "www.twitch.tv",
}
_BROWSER = r"brave|(?:google )?chrome|(?:microsoft )?edge|firefox|chromium|vivaldi|opera"
_NAV = re.compile(
    rf"(?:(?:go (?:on|to)|open) (?P<first>{_BROWSER})(?:, (?:and )?| and ))?"
    r"(?:(?:open )?(?:a )?new tab(?:,? (?:and|then) |, ))?"
    r"(?:open|go (?:to|on)|visit) (?P<site>[a-z0-9.-]+)"
    rf"(?: in (?P<last>{_BROWSER}))?(?: in (?:a )?new tab)?[.!]?",
    re.I | re.ASCII,
)


def browser_name(app: str) -> str:
    name = app.lower().removesuffix(".exe").removesuffix(" browser")
    return {"google chrome": "chrome", "msedge": "edge", "microsoft edge": "edge"}.get(name, name)


# Dictation often starts with a filler word: "Okay, go on Brave, ...".
_FILLER = re.compile(r"^(?:(?:okay|ok|alright|all right|so|well|hey|um|uh)[,.!]?\s+)+", re.I)


def destination(request: str, app: str) -> str | None:
    match = _NAV.fullmatch(_FILLER.sub("", " ".join(request.split())))
    if not match:
        return None
    site = match["site"].lower().removesuffix(".")
    link = instant_link(SITES.get(site, site))
    if not link or not link.startswith("https://") or link_error(link):
        return None
    for name in (match["first"], match["last"]):
        if name and browser_name(name) != browser_name(app):
            raise ValueError("The requested browser differs from the shared app.")
    return link
