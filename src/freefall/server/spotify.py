"""Spotify by voice: "play One More Time by Daft Punk on Spotify", "put on my
chill playlist", "like this song", "shuffle". Its own quick search (Ctrl+K)
lists songs, artists, albums and playlists with their kind. The right one is
pressed: a song starts at once, and the page of anything else has one big
button that plays it. No key that could send something is needed, so the safety
check stays as it is. Spotify names what it shows only some of the time; the
picture says the rest."""

from __future__ import annotations

import asyncio
import re
import sys
import time
from urllib.parse import quote as escaped

from ..commands import element_name, element_role, quote
from ..instant import InstantError, Intent

_I = re.I
_LEAD = r"(?:(?:okay|ok|so|now|hey|apollo|please|can you|could you|i want you to|i want to|i'd like to|alright|bon|alors|tu peux|peux[- ]tu|je veux que tu|je veux)[\s,]+)*"
_ON = r"(?:on|in|from|with|using|sur|dans|avec) (?:my |the |mon )?spotify"
_END = r"(?:[\s,]+(?:please|now|for me|s'il te pla[iî]t|stp|maintenant))*[\s.!?]*"
_PLAY = re.compile(rf"^{_LEAD}(?:play|put on|start|listen to|hear|throw on|joue[rz]?|mets|met|lance[rz]?|[ée]coute[rz]?|fais jouer)(?: me| us|[- ]moi)? (?P<q>.+?)(?P<on>(?:,)? {_ON})?{_END}$", _I)
_PLAY_ON = re.compile(rf"^{_LEAD}(?:{_ON}|(?:open|go (?:to|on)|ouvre|va sur) spotify),?(?: and| then| et| puis)? (?:play|put on|start|listen to|joue[rz]?|mets|lance[rz]?|[ée]coute[rz]?) (?P<q>.+?){_END}$", _I)
_SEARCH = re.compile(rf"^{_LEAD}(?:search|look|find|cherche[rz]?|trouve[rz]?)(?: me)?(?: for| up)? (?P<q>.+?) {_ON}{_END}$|^{_LEAD}(?:search|look (?:in|on)|cherche[rz]? (?:dans|sur)) spotify (?:for |pour )?(?P<q2>.+?){_END}$", _I)
_KINDS = {"playlist": "Playlist", "album": "Album", "artist": "Artist", "podcast": "Podcast", "song": "Track", "track": "Track", "music": "", "chanson": "Track", "titre": "Track", "morceau": "Track", "artiste": "Artist", "band": "Artist", "groupe": "Artist", "radio": "Playlist", "show": "Podcast", "episode": "Episode"}
_KIND_FIRST = re.compile(rf"^(?:(?:the|my|a|an|some|this|le|la|l'|mon|ma|un|une) ?)?(?P<k>{'|'.join(_KINDS)})s? (?:called |named |by |of |nomm[ée]e? |de |d')?(?P<q>.+)$", _I)
_KIND_LAST = re.compile(rf"^(?:(?:the|my|a|an|some|this|le|la|mon|ma|un|une) )?(?P<q>.+?) (?P<k>{'|'.join(_KINDS)})s?$", _I)
_LIKED = re.compile(r"^(?:my |all my |the |mes |les )?(?:liked (?:songs|music|tracks)|likes|favou?rites?(?: songs| music)?|saved songs|songs i like(?:d)?|titres lik[ée]s|chansons (?:pr[ée]f[ée]r[ée]es|que j'aime)|favoris|coups de c(?:oe|œ)ur)$", _I)
_ANY = re.compile(r"^(?:(?:some |any |the |my |de la |la |un peu de )?(?:music|songs?|something|anything|musique|quelque chose)|it|this|that|spotify|[çc]a)$", _I)
_OFF = r"(?:turn off|stop|disable|no|d[ée]sactive[rz]?|enl[èe]ve|arr[êe]te|coupe)"
# What is pressed in the bar at the bottom, by its name. Its shortcuts hold
# Alt+Shift, which a window manager may take: Alt+Shift+Q closed Spotify.
_PRESSED = (
    ("shuffle", rf"(?:(?:turn on|turn|switch|put|start|toggle|enable|put (?:it )?(?:on|in)|mets (?:en |le )?|active[rz]?|{_OFF}) )?(?:the )?(?:shuffle|random|al[ée]atoire|(?:mode|lecture) al[ée]atoire)(?: (?:on|off|mode|play|it|this|the (?:playlist|songs|music)))?"),
    ("repeat one", r"(?:repeat|loop) (?:this(?: (?:song|track|one))?|the (?:song|track)|it|[çc]a)|(?:play|put) (?:this|it|this song|the song) (?:on|in) (?:repeat|loop|a loop)|mets (?:cette (?:chanson|musique)|[çc]a|la chanson) en boucle"),
    ("repeat", rf"(?:(?:turn on|turn|switch|put|toggle|enable|mets (?:en )?|{_OFF}) )?(?:the )?(?:repeat|loop|r[ée]p[ée]tition)(?: (?:on|off|mode|(?:the|this) (?:playlist|album)))?|(?:repeat|loop) (?:the|this) (?:playlist|album)|{_OFF} (?:repeating|looping|la boucle)"),
    ("like", r"(?:like|love|save|heart|favou?rite|aime|like[rz]?) (?:this|the|that|cette|la|ce) (?:song|track|music|one|chanson|musique|titre|morceau)|(?:save|add) (?:this|it|the|that)(?: (?:song|track|one))? to (?:my )?(?:liked songs|likes|favou?rites|library|songs)|(?:ajoute|mets) (?:[çc]a|cette chanson|-la) (?:[àa]|dans) (?:mes )?(?:favoris|titres lik[ée]s|coups de c(?:oe|œ)ur)"),
    ("liked", r"(?:show|open|go to|ouvre|montre|va (?:dans|sur))(?: me)? (?:my |the |mes |les )?(?:liked songs|likes|favou?rites|titres lik[ée]s|favoris)"),
    ("queue", r"(?:show|open|see|go to|ouvre|montre)(?: me)? (?:my |the |la )?(?:queue|file(?: d'attente)?)|what(?:'s| is) (?:next|in the queue|coming(?: up)?(?: next)?|the next (?:song|one|track))|which song (?:is|comes) next|quelle est la prochaine(?: chanson)?|c'est quoi la prochaine(?: chanson)?"),
    ("library", r"(?:show|open|go to|ouvre|montre|va dans)(?: me)? (?:my |the |ma )?(?:library|playlists|biblioth[èe]que)"),
)  # fmt: skip
_QUEUE = re.compile(rf"^{_LEAD}(?:add|put|queue(?: up)?|ajoute[rz]?|mets) (?P<q>.+?) (?:to|in|on|[àa]|dans) (?:the |my |la |ma )?(?:queue|file(?: d'attente)?)(?: {_ON})?{_END}$|^{_LEAD}(?:queue(?: up)?|play next) (?P<q2>.+?){_END}$", _I)
_TAGS = {
    "track": "Track", "titre": "Track", "song": "Track", "chanson": "Track", "artist": "Artist", "artiste": "Artist", "playlist": "Playlist", "album": "Album", "single": "Album", "ep": "Album",
    "podcast": "Podcast", "show": "Podcast", "episode": "Episode", "épisode": "Episode", "audiobook": "Audiobook", "profile": "Profile", "profil": "Profile", "genre": "Genre",
}  # fmt: skip


def _plain(text: str) -> str:
    return " ".join(text.replace("’", "'").split())


def _wish(q: str) -> tuple[str, str] | None:
    """(what to look for, its kind): "my chill playlist" is ("chill",
    "Playlist"). None: nothing by name."""
    q = q.strip(" .,!?\"“”")
    if _LIKED.match(q):
        return "Liked Songs", "Liked"
    if _ANY.match(q):
        return "", ""
    kind = ""
    if m := _KIND_FIRST.match(q) or _KIND_LAST.match(q):
        kind, q = _KINDS[m["k"].casefold()], m["q"]
    if not kind and re.match(r"(?:some|a bit of|songs (?:by|from|of)|music (?:by|from|of)|du|de la|des|un peu de) ", q, _I):
        kind = "Some"
    q = re.sub(r"^(?:some|a bit of|a song (?:by|from|of)|songs? (?:by|from|of)|music (?:by|from|of)|du|de la|des|un peu de) ", "", q, flags=_I)
    return q.strip(" .,!?\"“”"), kind


def match(text: str, front: str = "", playing: bool = False) -> Intent | None:
    """`front`: the program in front; `playing`: Spotify plays a song now."""
    said = _plain(text)
    here = "spotify" in (front or "").casefold()
    named = "spotify" in said.casefold()
    if not (here or named or playing):
        return None
    if named and (m := _SEARCH.match(said)):
        return Intent("spotify", text=(m["q"] or m["q2"]).strip(" .,\"“”"), keys=("search",))
    if (here or named or playing) and (m := _QUEUE.match(said)) and not re.search(r"\b(?:video|you ?tube)\b", said, _I):
        q = (m["q"] or m["q2"]).strip()
        if not re.fullmatch(r"(?:it|this|that|[çc]a)", q, _I):
            return Intent("spotify", text=_wish(q)[0], keys=("queue up",))
    bare = re.sub(rf"^{_LEAD}|,? {_ON}|{_END}$", "", said, flags=_I).strip(" .!?")
    for what, pattern in _PRESSED:
        if re.fullmatch(pattern, bare, _I) and (here or named or playing and what in ("shuffle", "repeat", "repeat one", "like")):
            off = bool(re.match(rf"{_OFF}\b", bare, _I) or re.search(r"\boff$", bare, _I))
            return Intent("spotify", keys=("press", what, "off" if off else "on"))
    if m := _PLAY_ON.match(said) or _PLAY.match(said):
        on = m.groupdict().get("on") or _PLAY_ON.match(said)
        if not (on or here) or re.search(r"\b(?:you ?tube|netflix|twitch|video|steam|deezer|soundcloud|game)\b", said, _I) and not on:
            return None
        if here and not on and re.fullmatch(r"(?:the )?(?:next|previous|last|first|second|third)(?: (?:one|song|track))?|next|previous|pause", m["q"], _I):
            return None
        q, kind = _wish(m["q"])
        if not q:
            return Intent("spotify", keys=("resume",)) if on else None
        return Intent("spotify", text=q, keys=("play", kind))
    return None


def _start(uri: str) -> None:
    """A page of Spotify, in its own program."""
    import os

    if not re.fullmatch(r"spotify:[\w:%.\-~]+", uri):
        raise InstantError("That is not a page of Spotify.")
    os.startfile(uri)


async def _window() -> dict | None:
    from . import windows_tasks as tasks

    return next((w for w in await tasks.windows() if tasks._process(w) == "spotify"), None)


def song_of(window: dict | None) -> str:
    """"Queen - Bohemian Rhapsody" while it plays; "" when it does not."""
    title = str((window or {}).get("title") or "")
    return title if " - " in title and not title.startswith("Spotify") else ""


def plays_now(session) -> bool:
    """From what the windows were called at the last look (session.ax_shown)."""
    return any("spotify" in str(w.get("app") or "").casefold() and song_of(w) for w in getattr(session, "ax_shown", None) or [] if isinstance(w, dict))


def read(session, text: str) -> Intent | None:
    return match(text, str(session.front_app() or ""), plays_now(session))


async def _in_front(session, b) -> None:
    from . import onscreen

    if "spotify" in str(session.front_app() or "").casefold():
        return
    await b.raw(['open "Spotify"'])
    if onscreen.failed(b):
        raise InstantError("I could not open Spotify. Is it installed?")
    for _ in range(60):
        if "spotify" in str(session.front_app() or "").casefold():
            break
        await asyncio.sleep(0.15)
    else:
        raise InstantError("Spotify did not come to the front.")
    await asyncio.sleep(0.6)


def _at(e: dict) -> tuple[float, float]:
    return e["x"] + e["w"] / 2, e["y"] + e["h"] / 2


_ROW = re.compile(r"^(?P<name>.+?)(?: (?:by|par|de) (?P<who>[^()]+))? \((?:Track|Artist|Titre|Artiste)\)$")


def rows(table, read: list[dict]) -> list[tuple[str, str, str, int, int]]:
    """(name, by whom, kind, x, y) of each result of the quick search, from the
    top. `read`: the words on the picture. The kind stands at the right end of
    each line, one below the other; the page behind shines through."""
    tags = [(*_at(e), _TAGS[n]) for e in read if (n := element_name(e).strip().casefold()) in _TAGS]
    if not tags:
        return []
    middle = max((x for x, _, _ in tags), key=lambda c: sum(abs(x - c) < 7 for x, _, _ in tags))
    tags = sorted((t for t in tags if abs(t[0] - middle) < 7), key=lambda t: t[1])
    words = [e for e in read if e["x"] < middle - 60 and any(abs(_at(e)[1] - y) < 26 for _, y, _ in tags)]
    column = max((e["x"] for e in words), key=lambda c: sum(abs(e["x"] - c) < 8 for e in words), default=0)
    named = [e for e in table.elements.values() if element_role(e) == "row" and e["x"] < column and e["x"] + e["w"] > middle and _ROW.match(element_name(e))]
    out = []
    for _, y, kind in tags:
        if row := next((e for e in named if e["y"] < y < e["y"] + e["h"]), None):
            m = _ROW.match(element_name(row))
            name, who = m["name"], m["who"] or ""
        else:
            here = sorted((e for e in words if abs(e["x"] - column) < 8 and abs(_at(e)[1] - y) < 26), key=lambda e: e["y"])
            if not here:
                continue
            name, who = element_name(here[0]).strip(), " ".join(element_name(e).strip() for e in here[1:])
        out.append((name, who, kind, round(column) + 30, round(y)))
    return out


def choose(q: str, kind: str, found: list[tuple]) -> int | None:
    """The result that was asked for: "one more time by daft punk"."""
    from . import sight

    by = re.split(r"\s+(?:by|from|de|par)\s+", q, maxsplit=1, flags=_I)
    best = None
    for i, (name, who, tag, *_) in enumerate(found):
        bare = _bare(name)
        score = max(sight.likeness(q, name), sight.likeness(q, bare) - 0.02, sight.likeness(q, f"{name} {who}") - 0.02, sight.likeness(q, f"{who} {name}") - 0.02)
        if len(by) == 2:
            score = max(score, 0.5 * max(sight.likeness(by[0], bare), sight.likeness(by[0], name)) + 0.5 * sight.likeness(by[1], who))
        if kind == "Some":  # "some jazz", "du Stromae": many songs, not one of that name
            score += 0.45 if tag == "Artist" and score > 0.9 else 0.35 if tag == "Playlist" else 0
        elif kind:
            score += 0.25 if tag == kind else -0.2
        elif tag in ("Profile", "Genre", "Audiobook"):
            score -= 0.3
        elif tag == "Track":
            score += 0.05  # not the single of the same name
        score -= i * 0.004  # Spotify's own order decides between two alike
        if best is None or score > best[0]:
            best = score, i
    if best is not None and best[0] >= 0.6:
        return best[1]
    # Badly heard, or another language: Spotify forgives more than a comparison.
    return next((i for i, f in enumerate(found) if (f[2] == kind if kind not in ("", "Some") else f[2] not in ("Profile", "Genre"))), None)


_NO_THANKS = re.compile(r"dismiss|not now|no,? thanks|maybe later|not interested|ignorer|pas maintenant|non,? merci|plus tard", _I)


async def _look(session, b, front, request: str = ""):
    """What Spotify shows, and the words on it. An offer that covers it
    ("Get Premium") is waved away first."""
    from . import sight

    for _ in range(3):
        table = await front.read(session.ring.newest(), request, whole=True)
        read = sight.texts(session.ax_text, session.ax_shown, session.ax_frame) if table is not None and session.ax_frame else []
        no = next((e for e in read if _NO_THANKS.fullmatch(element_name(e).strip())), None)
        if no is None or not any(re.search(r"premium", element_name(e), _I) and abs(_at(e)[1] - _at(no)[1]) < 260 for e in read):
            break
        x, y = _at(no)
        await b.raw([f"click {round(x)} {round(y)}"])
        await asyncio.sleep(0.5)
    return table, read


async def _find(session, b, front, looked: str, q: str, kind: str, most: float = 5.0) -> tuple | None:
    """The result that was asked for, once it stands still in the list."""
    last, end = None, time.monotonic() + most
    await asyncio.sleep(0.4)
    while time.monotonic() < end:
        table, read = await _look(session, b, front)
        found = rows(table, read) if table is not None else []
        n = choose(q, kind, found)
        now = found[n] if n is not None else None
        if now is not None and last is not None and now[:3] == last[:3] and abs(now[4] - last[4]) < 6:
            return now
        last = now
        await asyncio.sleep(0.12 if now else 0.35)
    return last


def _bare(name: str) -> str:
    """Without "(feat. ...)" and "- Remastered 2011"."""
    return re.sub(r"\s*(?:[(\[]|- ).*$", "", name).strip() or name


async def _plays(before: str, name: str = "", most: float = 6.0) -> str:
    """The song that plays now, once it is another one than before, or `name`."""
    from . import sight

    start = time.monotonic()
    while time.monotonic() < start + most:
        await asyncio.sleep(0.25)
        window = await _window()
        if window is None:
            return ""
        title = str(window.get("title") or "")
        if re.search(r"\b(?:advertisement|publicit[ée])\b", title, _I) or title == "Spotify":
            return "ad"
        song = song_of(window)
        # A list may begin with the very song that was on.
        same = name and song and sight.likeness(_bare(name), _bare(song.split(" - ", 1)[1])) > 0.8
        if song and (same if name else song != before or time.monotonic() - start > 1.2):
            return song
    return ""


async def play(session, b, q: str, kind: str) -> str:
    from . import onscreen

    if kind == "Liked":
        return await _play_page(session, b, "spotify:collection:tracks", "your liked songs")
    before = song_of(await _window())
    await _in_front(session, b)
    front = session.front_elements()
    if front is None:
        return ""
    await b.raw(["press control+k"])
    if onscreen.failed(b):
        return ""
    await asyncio.sleep(0.45)
    looked = re.sub(r"\s+(?:by|from|par)\s+", " ", q, flags=_I)
    b.own_text = {looked}
    await b.raw(["press control+a", f"type {quote(looked)}"])
    if onscreen.failed(b):
        return ""
    chosen = await _find(session, b, front, looked, q, kind)
    if chosen is None:
        await b.raw(["press escape", "press escape"])
        raise InstantError(f"Spotify found no {kind.lower() if kind not in ('', 'Some') else 'song'} called “{q}”.")
    name, who, tag, x, y = chosen
    await b.raw([f"click {x} {y}"])
    if onscreen.failed(b):
        return ""
    if tag not in ("Track", "Episode"):
        pressed = await _press_play(session, b, front, name)
        if pressed is None:
            return "" if onscreen.failed(b) else f"Here is “{name}”. I don't see how to play it."
        if pressed == "plays":
            return f"“{name}” is playing already."
    song = await _plays(before, name if tag == "Track" else "", 1.5 if tag == "Track" else 6.0)
    if not song and tag == "Track" and await _press_line(session, b, front, name, who):
        song = await _plays(before, name, 5.0)
    if tag == "Artist":
        who = ""
    said = f"“{name}”{f' by {who}' if who and tag in ('Track', 'Album') else ''}{f', the {tag.lower()}' if tag in ('Playlist', 'Album', 'Podcast') else ''}"
    if song == "ad":
        return f"An advert comes first, then {said}."
    if not song:
        return f"I asked Spotify for {said}, but I can't see that it plays."
    return f"Playing {said}." if tag == "Track" else f"Playing {said}. Now: {song}."


async def _play_page(session, b, uri: str, what: str) -> str:
    """Open one of the user's own lists and press its green button."""
    before = song_of(await _window())
    await asyncio.to_thread(_start, uri)
    await _in_front(session, b)
    front = session.front_elements()
    pressed = await _press_play(session, b, front, "") if front is not None else None
    if pressed is None:
        return f"Here are {what}. I don't see the play button."
    if pressed == "plays":
        return f"{what[0].upper()}{what[1:]} are playing already."
    song = await _plays(before)
    return f"Playing {what}. Now: {song}." if song and song != "ad" else f"An advert comes first, then {what}." if song else f"I pressed play on {what}, but I can't see that it plays."


def big_button(table, name: str) -> tuple[int, int, bool] | None:
    """The page's own Play button and whether it plays now, once the page of
    `name` is there: its other buttons say "More options for <name>"."""
    from . import sight

    big = [e for e in table.elements.values() if re.fullmatch(r"play|pause|lecture|lire|[ée]couter", element_name(e).strip(), _I) and 44 <= e["w"] <= 76 and abs(e["w"] - e["h"]) < 8]
    for e in big:
        beside = [m[1] for o in table.elements.values() if abs(_at(o)[1] - _at(e)[1]) < 14 and (m := re.fullmatch(r"(?:more options for|plus d[e']\s?options pour|explore|explorer) (.+)", element_name(o).replace("’", "'").strip(), _I))]
        if not name or any(sight.likeness(name, b) > 0.8 or b.casefold().startswith(name.casefold()[:24]) for b in beside):
            return round(_at(e)[0]), round(_at(e)[1]), element_name(e).strip().casefold() == "pause"
    return None


async def _press_line(session, b, front, name: str, who: str) -> bool:
    """The album opened while something else plays: the song's own line."""
    from . import onscreen, sight

    for _ in range(8):
        table, read = await _look(session, b, front, name)
        if table is not None:
            wanted = f"{name} {who}"
            marks = [(sight.likeness(wanted, f"{m['n']} {m['w'] or ''}"), e) for e in table.elements.values() if (m := re.fullmatch(r"(?:play|lire|lecture de|[ée]couter) (?P<n>.+?)(?: (?:by|par|de) (?P<w>.+))?", element_name(e).strip(), _I)) and element_role(e) == "button" and e["w"] < 40]
            mark = max(marks, key=lambda m: m[0], default=(0, None))
            if mark[0] > 0.7:
                x, y = _at(mark[1])
                await b.raw([f"click {round(x)} {round(y)}"])
                return not onscreen.failed(b)
            lines = [e for e in read if 380 < e["y"] < session.ax_frame[1] - 90 and e["x"] < session.ax_frame[0] * 0.4 and e["h"] < 30 and sight.likeness(name, element_name(e)) > 0.85]
            if lines and any(re.fullmatch(r"title|titre", element_name(e).strip(), _I) for e in read):
                x, y = _at(lines[0])
                await b.raw([f"double {round(x)} {round(y)}"])
                return not onscreen.failed(b)
        await asyncio.sleep(0.25)
    return False


async def _press_play(session, b, front, name: str, most: float = 7.0) -> str | None:
    """On the page that opens: its big button. None: not found. "plays": it
    was playing already."""
    from . import onscreen, sight

    start, last = time.monotonic(), None
    while time.monotonic() < start + most:
        await asyncio.sleep(0.25)
        frame = session.ring.newest()
        table, read = await _look(session, b, front, name)
        if table is None or frame is None:
            continue
        at = big_button(table, name)
        if at is None:
            green = await asyncio.to_thread(green_button, frame.jpeg)
            titled = not name or any(e["h"] > 30 and sight.likeness(name, element_name(e)) > 0.6 for e in read)
            if green is None or not titled and time.monotonic() - start < 2.5 or last is None or abs(green[0] - last[0]) + abs(green[1] - last[1]) > 6:
                last = green  # the page before, or it still slides into its place
                continue
            at = (*green, False)
        if at[2]:
            return "plays"
        await b.raw([f"click {at[0]} {at[1]}"])
        return None if onscreen.failed(b) else "pressed"
    return None


def green_button(jpeg: bytes) -> tuple[int, int] | None:
    """The middle of Spotify's big round green Play button."""
    import io

    import numpy as np
    from PIL import Image

    img = np.asarray(Image.open(io.BytesIO(jpeg)).convert("RGB")).astype(int)
    r, g, bl = img[..., 0], img[..., 1], img[..., 2]
    green = (g > 170) & (r < 90) & (bl > 60) & (bl < 150) & (g - r > 110)
    ys, xs = np.nonzero(green)
    if len(xs) < 300:
        return None
    best = None
    for x0 in range(0, img.shape[1], 20):  # the largest round patch of it
        column = (xs >= x0) & (xs < x0 + 70)
        if column.sum() < 300:
            continue
        for y0 in range(int(ys[column].min()), int(ys[column].max()) + 1, 20):
            inside = column & (ys >= y0) & (ys < y0 + 70)
            n = int(inside.sum())
            if n < 700:
                continue
            cx, cy = xs[inside].mean(), ys[inside].mean()
            wide, high = np.ptp(xs[inside]) + 1, np.ptp(ys[inside]) + 1
            if 34 <= wide <= 68 and 34 <= high <= 68 and abs(wide - high) < 8 and (best is None or n > best[0]):
                best = n, round(cx), round(cy)
    return best[1:] if best else None


async def queue_up(session, b, q: str) -> str:
    """Right click on the song in the results, and "Add to queue"."""
    from . import onscreen, sight

    await asyncio.to_thread(_start, f"spotify:search:{escaped(q)}")
    await _in_front(session, b)
    front = session.front_elements()
    at = None
    for _ in range(10):
        await asyncio.sleep(0.4)
        table = await front.read(session.ring.newest(), q, whole=True)
        if table is None:
            continue
        head = next((e for e in table.elements.values() if element_name(e).strip().casefold() in ("songs", "titres", "chansons", "tracks")), None)
        if head is None:
            continue
        below = [e for e in table.elements.values() if abs(e["x"] - head["x"]) < 140 and 10 < e["y"] - head["y"] < 330 and sight.likeness(re.sub(r"\s+(?:by|from|par)\s+.*$", "", q, flags=_I), element_name(e)) > 0.6]
        if below:
            at = min(below, key=lambda e: e["y"])
            break
    if at is None:
        raise InstantError(f"I don't see “{q}” in what Spotify found.")
    name = element_name(at).strip()
    await b.raw([f"click {at['x'] + at['w'] // 2} {at['y'] + at['h'] // 2} right"])
    for _ in range(6):
        await asyncio.sleep(0.3)
        table = await front.read(session.ring.newest(), "queue", whole=True)
        item = next((e for e in table.elements.values() if re.fullmatch(r"add to queue|ajouter [àa] la file d'attente", element_name(e).strip(" +≡=").replace("’", "'"), _I)), None) if table is not None else None
        if item is not None:
            await b.raw([f"click {item['x'] + item['w'] // 2} {item['y'] + item['h'] // 2}"])
            return "" if onscreen.failed(b) else f"“{name}” comes next in the queue."
    await b.raw(["press escape"])
    raise InstantError("Spotify's menu shows no “Add to queue” here.")


async def _in_bar(session, b, front, pattern: str, most: float = 3.0) -> dict | None:
    """The control at the bottom of Spotify that says `pattern`."""
    end = time.monotonic() + most
    while time.monotonic() < end:
        table, _ = await _look(session, b, front)
        if table is not None:
            low = [e for e in table.elements.values() if e["y"] > table.height * 0.85 and re.fullmatch(pattern, element_name(e).strip(), _I)]
            if low:
                return low[0]
        await asyncio.sleep(0.3)
    return None


async def press(session, b, what: str, way: str) -> str:
    from . import onscreen

    await _in_front(session, b)
    front = session.front_elements()
    if front is None:
        return ""

    async def click(e: dict) -> bool:
        x, y = _at(e)
        await b.raw([f"click {round(x)} {round(y)}"])
        return not onscreen.failed(b)

    if what.startswith(("shuffle", "repeat")):
        return await _by_picture(session, b, what, way)
    if what == "like":
        song = song_of(await _window())
        found = await _in_bar(session, b, front, r"add to liked songs|ajouter (?:aux|[àa] vos) (?:titres lik[ée]s|coups de c(?:oe|œ)ur)|add to playlist|ajouter [àa] (?:la|une) playlist")
        if found is None:
            raise InstantError("I don't see which song is on.")
        if re.search(r"playlist", element_name(found), _I):
            return "It is in your liked songs already."
        return f"Saved{f' “{song}”' if song else ''} in your liked songs." if await click(found) else ""
    if what == "library":
        table, _ = await _look(session, b, front)
        found = next((e for e in table.elements.values() if re.fullmatch(r"open your library|ouvrir (?:votre|la) biblioth[èe]que", element_name(e).strip(), _I)), None) if table is not None else None
        if found is not None and not await click(found):
            return ""
        return "Here is your library."
    _, read = await _look(session, b, front)
    if after := next_up(read):
        return f"Next is {after}."  # the queue stands open already
    found = await _in_bar(session, b, front, r"queue|file d['’]attente")
    if found is None:
        raise InstantError("I don't see Spotify's queue button.")
    for turn in range(2):  # a second press opens it again when it was open
        if not await click(found):
            return ""
        for _ in range(5):
            await asyncio.sleep(0.3)
            _, read = await _look(session, b, front)
            if after := next_up(read):
                return f"Next is {after}."
    return "Here is the queue."


def bar_icons(jpeg: bytes, bottom: int = 0) -> dict[str, tuple[int, int, bool]] | None:
    """`_icons_above`, also when it is not known where Spotify's window ends:
    at the edge of the screen, above a gap, above the taskbar."""
    import io

    from PIL import Image

    img = Image.open(io.BytesIO(jpeg)).convert("RGB")
    ends = [bottom] if bottom else []
    ends += [img.height - gap for gap in (0, 10, 20, 40, 48) if img.height - gap != bottom]
    return next((found for end in ends if (found := _icons_above(img, end))), None)


def _icons_above(img, bottom: int) -> dict[str, tuple[int, int, bool]] | None:
    """Shuffle and repeat, left and right of the round white button at the
    bottom, and whether they are on (green). `bottom`: where its window ends."""
    import numpy as np

    img = np.asarray(img).astype(int)
    high, wide = img.shape[:2]
    bottom = min(bottom, high)
    top, left = max(0, bottom - 74), wide // 4  # above it, adverts and the names of buttons
    white = (img[top:bottom].min(axis=2) > 130)[:, left : wide * 3 // 4]
    best = None
    # The line of the song's progress runs right below it: only what is at
    # least 8 pixels high counts.
    tall = white.copy()
    for step in range(1, 8):
        tall[:-step] &= white[step:]
        tall[-step:] = False
    thick = tall.copy()
    for step in range(1, 8):
        thick[step:] |= tall[:-step]
    columns, x = thick.any(axis=0), 0
    while x < len(columns):
        if not columns[x]:
            x += 1
            continue
        end = x
        while end < len(columns) and columns[end]:
            end += 1
        ys = np.nonzero(thick[:, x:end].any(axis=1))[0]
        size, deep = end - x, int(ys[-1] - ys[0]) + 1
        if 24 <= size <= 64 and abs(size - deep) <= 6 and 0.45 < thick[ys[0] : ys[-1] + 1, x:end].mean() < 0.9:
            best = left + x + size / 2, top + ys[0] + deep / 2, size
        x = end
    if best is None:
        return None
    cx, cy, size = best
    out = {}
    for name, side in (("shuffle", -2.95), ("repeat", 2.95)):
        x, y, r = cx + side * size, cy, size * 0.5
        box = img[max(0, round(y - r)) : round(y + r), max(0, round(x - r)) : round(x + r)]
        # The shadow of a menu or of a button's name dims it: the hue counts.
        green = (box[..., 1] > 60) & (box[..., 1] > 1.7 * box[..., 0]) & (box[..., 1] > 1.25 * box[..., 2])
        out[name] = round(x), round(y), bool(green.sum() > size)
    return out


async def _plain_shuffle(session, b) -> bool:
    """The button may open a menu of two kinds: "Shuffle", "Smart Shuffle"."""
    from . import onscreen

    await asyncio.sleep(0.3)
    _, read = await _look(session, b, session.front_elements())
    kinds = {element_name(e).strip().casefold(): e for e in read}
    smart = next((k for k in kinds if re.fullmatch(r"smart shuffle|lecture al[ée]atoire intelligente|smart shuffle.*", k)), None)
    plain = next((k for k in kinds if re.fullmatch(r"shuffle|(?:lecture )?al[ée]atoire", k)), None)
    if not smart or not plain or not 0 < kinds[smart]["y"] - kinds[plain]["y"] < 80:
        return True
    x, y = _at(kinds[plain])
    await b.raw([f"click {round(x)} {round(y)}"])
    return not onscreen.failed(b)


async def _by_picture(session, b, what: str, way: str) -> str:
    """Shuffle and repeat, by the colour of their icons: Spotify stops telling
    what its buttons are called now and then, in the middle of it too."""
    from . import onscreen

    name = what.split()[0]

    async def state():
        frame = session.ring.newest()
        window = next((w for w in session.ax_shown or [] if isinstance(w, dict) and w.get("front")), None)
        bottom = round((window["y"] + window["h"]) * frame.height / session.ax_frame[1]) if window and session.ax_frame and frame is not None else 0
        icons = await asyncio.to_thread(bar_icons, frame.jpeg, bottom) if frame is not None else None
        if icons is None:
            raise InstantError(f"I don't see Spotify's {name} button.")
        return icons[name]

    async def settled(want: bool, most: float = 1.4) -> bool:
        end = time.monotonic() + most
        while time.monotonic() < end:
            await asyncio.sleep(0.2)
            if (await state())[2] == want:
                await asyncio.sleep(0.25)
                if (await state())[2] == want:  # not only while it moves
                    return True
        return False

    x, y, on = await state()
    if name == "shuffle":
        want = way == "on"
        if on == want:
            return f"Shuffle is {way} already."
        # Three positions, one after the other: off, on, "smart".
        for how in ("key", "button", "key") if want else ("key", "key", "button"):
            await b.raw(["press control+s"] if how == "key" else [f"click {x} {y}"])
            if onscreen.failed(b) or how == "button" and not await _plain_shuffle(session, b):
                return ""
            if await settled(want):
                return f"Shuffle is {way}."
        return "I pressed shuffle, but it did not change."
    # Its button goes round: off, all of them, this one.
    presses = {"off": 0, "all": 1, "one": 2}["off" if way == "off" else "one" if what == "repeat one" else "all"]
    if on and presses == 1:
        return "Repeat is on already."
    if not on and not presses:
        return "Repeat is off already."
    for _ in range(3):
        if not on:
            break
        await b.raw([f"click {x} {y}"])
        if onscreen.failed(b):
            return ""
        on = not await settled(False, 0.9)
    if on:
        return "I pressed repeat, but it did not change."
    for _ in range(presses):
        await b.raw([f"click {x} {y}"])
        if onscreen.failed(b):
            return ""
        if not await settled(True):
            return "I pressed repeat, but it did not change."
    return ("Repeat is off.", "Repeat is on.", "This song repeats.")[presses]


def next_up(read: list[dict]) -> str:
    """The first song under "Next in queue" or "Next from: ..."."""
    head = min((e for e in read if re.match(r"next (?:in queue|from|up)|[àa] suivre|prochains? titres?|suivants? (?:dans|de)", element_name(e).strip(), _I)), key=lambda e: e["y"], default=None)
    if head is None:
        return ""
    below = sorted((e for e in read if 12 < e["y"] - head["y"] < 110 and head["x"] - 10 <= e["x"] < head["x"] + 130), key=lambda e: e["y"])
    if not below:
        return ""
    who = next((element_name(e) for e in below[1:] if 10 < e["y"] - below[0]["y"] < 34), "")
    who = re.sub(r"^(?:(?:(?:El|E)\b|\W|music video\b|clip vid[ée]o\b)\s*)+(?=\w)", "", who, flags=_I).strip()
    return f"“{element_name(below[0]).strip()}”" + (f" by {who}" if who else "")


async def run(session, b, intent: Intent) -> str:
    from . import onscreen

    if sys.platform != "win32":
        raise InstantError("That works on Windows only.")
    act, *more = intent.keys
    if act == "play":
        return await play(session, b, intent.text, more[0])
    if act == "queue up":
        return await queue_up(session, b, intent.text)
    if act == "search":
        await asyncio.to_thread(_start, f"spotify:search:{escaped(intent.text)}")
        await _in_front(session, b)
        return f"Here is what Spotify has for “{intent.text}”."
    if act == "resume":
        from . import everyday

        if await _window() is None:
            await _in_front(session, b)
        elif song_of(await _window()):
            return "It's already playing."
        await _in_front(session, b)
        reply = await everyday.control("media", "play")
        return "Playing." if reply.get("ok") else "Tell me what to play: a song, an artist or a playlist."
    if more[0] == "liked":
        await asyncio.to_thread(_start, "spotify:collection:tracks")
        await _in_front(session, b)
        return "Here are your liked songs."
    return await press(session, b, *more)
