"""The video on the screen: found by what moves, paused with the real mouse,
and looked at again to see that it stands still.

"Pause the video you see on screen" was answered with "It's already paused",
because no player had told Windows of itself, while the video of a Steam page
played on; and every click on that video was refused, since the picture under
the pointer never stayed the same (user report)."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass

from ..commands import element_name, element_role
from ..instant import InstantError, is_browser
from . import everyday, sight

_I = re.I
_THING = r"(?:videos?|vid[ée]os?|vids?|movies?|films?|clips?|trailers?|streams?|bandes?[- ]annonces?|teasers?|tiktoks?|reels?|shorts?|episodes?|[ée]pisodes?|animes?|gameplay)"
_SOUND = r"(?:songs?|music|musique|chansons?|tracks?|podcasts?|sound|audio|playback|lecture|media)"
_WHERE = (
    r"(?:\s+(?:that )?(?:(?:i|we|you)(?: can)? (?:see|are (?:seeing|watching)|have)|you're (?:seeing|watching)|is (?:playing|on|running)|(?:que )?(?:tu|je) vois(?: l[àa])?|(?:which|that)(?: is|'s) (?:playing|on)|playing|running|(?:on|in|at|of|sur|dans|[àa]) (?:the |my |this |that |l'|le |la |mon |ma )?"
    r"(?:screen|[ée]cran|page|front|window|fen[êe]tre|background|steam|brave|you ?tube|discord|browser|navigateur|game|jeu|tab|onglet|twitch|netflix|twitter|instagram|tiktok|facebook|store|magasin|website|site|left|right|top|bottom|middle|center|corner)(?: (?:page|store|app|tab|screen|window|right now))?|right now|now|here|again|please|for me|maintenant|l[àa]|ici|stp|s'il te pla[iî]t|on|too|as well|instead|at the moment))*"
)
_LEAD = (
    r"(?:(?:okay|ok|so|please|alright|all right|now|just|then|and|but|no|yes|hey|well|bon|alors|donc|maintenant|can you|could you|would you|will you|i want you to|i need you to|i(?:'d| would) like you to|you (?:can|should|have to|need to|must)|go ahead and|try to|tu peux|peux[- ]tu|je veux que tu|i said|i told you to)[\s,.]+)*"
)
_ONE = rf"(?:the |this |that |my |a |la |le |les |cette |ce |cet |l'|ma |mon )?(?:steam |you ?tube |brave |playing |current |whole |twitch |big |small )*(?:{_THING}|{_SOUND})(?: (?:player|itself|elle-m[êe]me))?"
_STOPS = re.compile(rf"^{_LEAD}(?:pause|stop|freeze|halt|hold|(?:mets|met|mettre)(?: en)? pause(?: sur)?|arr[êe]te[rz]?|stoppe[rz]?|coupe)(?: (?:playing|the playback of))? (?:on )?{_ONE}(?: (?:on|en) pause)?{_WHERE}[\s.!?]*$", _I)
_PAUSES = re.compile(rf"^{_LEAD}(?:put|mets|met) {_ONE} (?:on|in|en|sur) pause{_WHERE}[\s.!?]*$", _I)
_PLAYS = re.compile(rf"^{_LEAD}(?:un-?pause|resume|play|start|continue|restart|launch|run|keep playing|press play on|hit play on|lance[rz]?|reprends|relance[rz]?|joue[rz]?|remets|d[ée]marre[rz]?|continue[rz]?|(?:mets|fais) (?:play sur|jouer|marcher))(?: (?:playing|watching))? {_ONE}{_WHERE}[\s.!?]*$", _I)
# "Do not click on play now. Click on the video so you stop it."
_CLICK_TO = re.compile(rf"\b(?:click|press|tap|clique|appuie) (?:on |sur )?{_ONE}\b.{{0,24}}\b(?:to|so|and|pour|et)\b.{{0,24}}\b(?P<what>stops?|pauses?|plays?|starts?|arr[êe]te\w*|jouer?|lancer?|mettre? (?:en )?pause)\b", _I)
_STILL = re.compile(rf"^{_LEAD}(?:{_ONE}|it|[çc]a|elle|il)(?:'s| is| are| isn't| was| n'est| est)?(?: still| not| toujours| encore| pas)* (?:playing|running|going|paused|stopped|en pause|arr[êe]t[ée]e?|en train de jouer|joue|tourne)(?: (?:yet|though|at all|right now|now|pas|encore))*[\s.!?]*$", _I)
_NOT = re.compile(r"\b(?:not|isn't|n't|still|didn't|toujours|encore|pas)\b", _I)


MENTIONS = re.compile(rf"\b(?:{_THING}|playing|joue)\b", _I)


@dataclass(frozen=True)
class Wish:
    stop: bool
    sound: bool = False  # music rather than a picture
    again: bool = False  # "it is not paused": the last try did nothing
    turn: bool = False  # "click on the video": whichever it is not doing


def wanted(text: str) -> Wish | None:
    """Pause or play what is there; None for a title ("play Hello by Adele")
    and everything else."""
    said = " ".join(text.replace("’", "'").split())
    if len(said) > 160:
        return None
    if m := _CLICK_TO.search(said):
        return Wish(bool(re.match(r"stop|pause|arr|mett", m["what"], _I)))
    if re.fullmatch(rf"{_LEAD}(?:click|press|tap|clique|appuie)(?: on| sur)? \W?{_ONE}\W?{_WHERE}[\s.!?]*", said, _I):
        return Wish(True, turn=True)
    sound = bool(re.search(rf"\b{_SOUND}\b", said, _I)) and not re.search(rf"\b{_THING}\b", said, _I)
    if _STOPS.match(said) or _PAUSES.match(said):
        return Wish(True, sound)
    if _PLAYS.match(said):
        return Wish(False, sound)
    return None


def complains(text: str, before: Wish | None) -> Wish | None:
    """"The video is not paused", "it's still playing", after a pause."""
    said = " ".join(text.replace("’", "'").split())
    if before is None or not _STILL.match(said) or not _NOT.search(said):
        return None
    playing = bool(re.search(r"\b(?:playing|running|going|joue|jouer|tourne)\b", said, _I))
    still = bool(re.search(r"\b(?:still|toujours|encore)\b", said, _I))
    not_ = bool(re.search(r"\b(?:not|isn't|n't|pas)\b", said, _I))
    if playing:
        stop = still and not not_  # still playing: stop it. Not playing: start it.
    else:
        stop = not_ and not still  # not paused: stop it. Still paused: start it.
    return Wish(stop, before.sound, True)


# ------------------------------------------------------------------ doing it

# The reader takes a small colon for a dash at times: "0:20 / 1-27".
_CLOCK = re.compile(r"\b\d{1,2}[:.-]\d{2}(?:[:.-]\d{2})?\s*/\s*\d{1,2}[:.-]\d{2}(?:[:.-]\d{2})?\b")
_PLAY_BUTTON = re.compile(r"(?:play|lecture|lire|jouer|resume|reprendre|watch|regarder|play video|lire la vid[ée]o)(?: \((?:k|space|espace)\))?(?: .{0,12})?$", _I)
_LAST: dict = {}  # where the video was that was paused last


async def _look(session, front, frame, said, watch=True):
    table = await front.read(frame, said, whole=True, watch=watch)
    video = next((e for e in table.elements.values() if e.get("live")), None) if table is not None else None
    return table, video


def _clock(table) -> tuple[str, dict] | None:
    """The player's "0:20 / 1:27", which says that it plays by changing."""
    for e in table.elements.values() if table is not None else ():
        if m := _CLOCK.search(f"{element_name(e)} {e.get('value') or ''}"):
            return m[0], e
    return None


async def _runs(session, front, said, area=None) -> bool | None:
    """Whether a video plays in front now: it moves, or its clock goes on.
    None: neither can be told."""
    frame, at = session.ring.newest(), time.monotonic()
    table, video = await _look(session, front, frame, said)
    if video is not None and (area is None or _same_place(video, area)):
        return True
    if (first := _clock(table)) is None:
        return False if table is not None else None
    # A clock shows another second 1.05 s after it was read; reading it was
    # part of that time.
    await asyncio.sleep(max(0.0, 1.05 - (time.monotonic() - at)))
    table, video = await _look(session, front, session.ring.newest() or frame, said)
    now = _clock(table)
    return video is not None or now is not None and now[0] != first[0]


def _same_place(a: dict, b: dict) -> bool:
    x, y = a["x"] + a["w"] / 2, a["y"] + a["h"] / 2
    return b["x"] - 60 <= x <= b["x"] + b["w"] + 60 and b["y"] - 60 <= y <= b["y"] + b["h"] + 60


def _over(clock: dict, table) -> dict:
    """The picture a player's clock belongs to: over it, to its right."""
    w = min(700, table.width - clock["x"])
    h = min(360, clock["y"])
    return {"role": "video", "title": "the video", "live": True, "x": clock["x"], "y": clock["y"] - h, "w": max(w, 120), "h": max(h - 30, 40)}


async def _click(brain, front, table, area) -> None:
    n = next((n for n, e in table.elements.items() if e is area), None)
    if n is None:
        n = max(table.elements, default=0) + 1
        table.elements[n] = area
    front.read_at = time.monotonic()
    await brain.raw([f"press #{n}"])


async def _by_windows(stop: bool) -> dict:
    return await everyday.control("media", "pause" if stop else "play")


async def run(session, brain, wish: Wish, said: str) -> str:
    """Do it, see that it is so, and return what to say. Raises InstantError
    with the plain reason when it cannot."""
    from . import onscreen

    front, frame = brain.elements or session.front_elements(), session.ring.newest()
    state = await everyday.control("media", "state")
    if wish.sound or front is None or frame is None or not getattr(front, "reads", False):
        return await _elsewhere(session, wish, state)
    table, video = await _look(session, front, frame, said)
    if wish.turn:
        playing = video is not None or (_clock(table) is not None and bool(await _runs(session, front, said)))
        wish = Wish(playing)
    session.last_wish = wish
    app = str(session.front_app() or "")
    if wish.stop:
        if video is None and (clock := _clock(table)) is not None and await _runs(session, front, said):
            table, video = await _look(session, front, session.ring.newest() or frame, said)
            video = video or _over(clock[1], table)
        if video is None:
            if _LAST and _LAST["app"] == app and time.monotonic() - _LAST["at"] < 300 and not state.get("playing"):
                return "It's paused."
            return await _elsewhere(session, wish, state)
        ways = (["windows"] if state.get("playing") and is_browser(app) and not wish.again else []) + ["click", "key"]
        area = video
        for way in ways:
            if way == "windows":
                if not (await _by_windows(True)).get("ok"):
                    continue
            elif way == "click":
                await _click(brain, front, table, area)
            else:
                await brain.raw(["press space"])
            if onscreen.failed(brain):
                return ""
            await asyncio.sleep(0.5)
            if await _runs(session, front, said, area) is False:
                _LAST.update(area=area, app=app, at=time.monotonic(), size=(table.width, table.height))
                return "Paused."
            table, now = await _look(session, front, session.ring.newest() or frame, said)
            area = now or area
        raise InstantError("I clicked on the video and pressed space, and it still plays. Which button stops it?")
    # Play it.
    if video is not None and not wish.again:
        return "It's playing."
    ways: list[tuple[str, dict | None]] = []
    if table is not None:
        if _LAST and _LAST["app"] == app and time.monotonic() - _LAST["at"] < 1800 and _LAST["size"] == (table.width, table.height):
            ways.append(("click", _LAST["area"]))
        button = next((e for e in table.elements.values() if element_role(e) in ("button", "text", "link", "menuitem") and _PLAY_BUTTON.match(element_name(e).strip())), None)
        if button is not None:
            ways.append(("click", button))
        if (clock := _clock(table)) is not None:
            ways.append(("click", _over(clock[1], table)))
    if state.get("players"):
        ways.insert(0 if is_browser(app) else len(ways), ("windows", None))
    for way, area in ways:
        if way == "windows":
            if not (await _by_windows(False)).get("ok"):
                continue
        else:
            await _click(brain, front, table, area)
            if onscreen.failed(brain):
                return ""
        await asyncio.sleep(0.6)
        if await _runs(session, front, said):
            _LAST.clear()
            return "Playing."
        table, _ = await _look(session, front, session.ring.newest() or frame, said, watch=False)
        if table is None:
            break
    if ways and ways[-1][0] == "windows":
        return "Playing."
    raise LookupError("no video to start")


async def _elsewhere(session, wish: Wish, state: dict) -> str:
    """No video in sight: what Windows knows of, music or a tab behind."""
    if not wish.stop and state.get("playing") and not wish.again:
        return "It's playing."
    if state.get("ok") and (state.get("playing") if wish.stop else state.get("players")):
        reply = await _by_windows(wish.stop)
        if reply.get("ok"):
            return "Paused." if wish.stop else "Playing."
    if not wish.stop:
        raise LookupError("nothing to play")
    if state.get("ok") and state.get("players") and not wish.again:
        return "Nothing is playing now: it is paused already."
    raise InstantError("I see no video that moves on the screen, and nothing plays in the background.")
