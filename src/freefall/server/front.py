"""The buttons and fields of the window in front, for Drive over the whole screen.

A session bound to one app gets an element table with every frame. Drive over
the whole screen got none, so the planner guessed the pixels of every click
from a picture, and the safety gate did not know what a click landed on. Here
the table is read from the front window (`ax.query`) before each planner turn.

The planner writes `press #5`. The real pointer does it: a click on the
element's centre, so the client needs nothing new. Just before the click is
sent (also after the user confirmed it) the element is read again: it is
followed when it moved, and the click is not sent when it is gone.
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field, replace

from ..commands import element_name, element_role
from ..instant import is_browser
from ..elements import ElementStore, ElementTable, parse_table
from . import popup, sight

AHEAD_S = 60.0  # so long the numbers of a screen read ahead are kept
PAGE_S = 1.6  # a browser starts to describe its page when first asked
GLIDE_S = 1.5  # how long a scrolled page may take to stand still
READ_S = 1.5  # a page with thousands of nodes: go on with the picture alone
FRESH_S = 0.15  # read this recently: no need to read again before the click
SHOWN = 60  # lines in the prompt; every one costs the local model time
LISTED = 300  # controls kept for the checks and for finding what is named
FIELDS = {"field", "combobox", "document", "textfield", "textarea", "searchfield"}
CONTENT = {"text", "image", "group", "statictext"}
_WORD = re.compile(r"[^\W_]{3,}")
# The window's and the browser's own buttons: only when the request names them.
_FRAME = re.compile(
    r"(?:minimi[sz]e|maximi[sz]e|restore|close|tab search|search tabs|reload|back|forward|bookmark this tab.*|view site information|brave\b.*|leo ai|vpn"
    r"|show sidebar|side ?panel|extensions|customi[sz]e .*|you|profile.*|downloads|action required|new tab|r[ée]duire|agrandir|fermer|pr[ée]c[ée]dent|suivant)$",
    re.I,
)
_BAR = re.compile(r"(?:address and search bar|search or enter address|barre d.adresse)", re.I)
# Programs that are web pages in a window of their own.
_WEB_APPS = re.compile(r"discord|slack|teams|spotify|visual studio code|whatsapp|notion|chatgpt|claude|obsidian|signal|messenger|telegram", re.I)
# What a browser adds to a tab's name while it is open.
_TAB_NOTE = re.compile(r"\s+-\s+(?:memory usage|utilisation de la m[ée]moire|audio playing|audio muted|part of group|inactive tab|pinned|crashed)\b.*$", re.I)


_INTO_A_BOX = re.compile(
    r"\b(?:type|write|writ\w+|enter|fill|clear|empty|replace|rewrite|rephrase|translate|correct|fix|shorten|text|message|messages|reply|answer|field|box|form|draft|compose|undo|tick|check|untick|select|choose|copy|delete|erase|remove|add|put|set|change"
    r"|[ée]cri[st]\w*|tape[rz]?|remplis|vide|efface\w*|remplace\w*|tradui\w+|corrige\w*|r[ée]pond\w*|champ|texte|coche\w*|choisis|copie|supprime\w*|ajoute\w*|mets|change)\b",
    re.I,
)


@dataclass
class FrontTable(ElementTable):
    """All elements, for the gate; `shown` are the ones the planner reads."""

    shown: list[int] = field(default_factory=list)
    base: list[int] | None = None  # of those: the same ones, whatever was asked
    rows: list[str] | None = None  # how these were written when they were read ahead
    news: list[str] = field(default_factory=list)  # and what is different since
    pointer = True

    def lines(self, space: str = "pixels", limit: int = SHOWN) -> list[str]:
        part = ElementTable(self.table, self.frame_seq, self.width, self.height, {n: self.elements[n] for n in self.shown[:limit]})
        # All the client sent. Shown the first 60 letters, the planner wrote
        # those back over a longer text: its end was lost.
        part.value_chars = 199
        return part.lines(space, limit)


def page_of(elements: dict[int, dict]) -> dict | None:
    pages = [e for e in elements.values() if element_role(e) == "document"]
    return max(pages, key=lambda e: e["w"] * e["h"], default=None)


_WINDOW = re.compile(
    r"\b(?:windows?|tabs?|browser|app(?:lication)?|program|brave|chrome|edge|firefox|fen[êe]tres?|onglets?|navigateur|appli)\b", re.I
)


def closes_window(e: dict, page: dict | None, request: str) -> bool:
    """The Close of the browser's window or tab, for a request that names
    neither: "press close" with a dialog open on the page went for it."""
    return (
        page is not None
        and bool(re.fullmatch(r"(?:close|fermer)(?: (?:tab|window))?", element_name(e).strip(), re.I))
        and not popup.inside(e, page)
        and not _WINDOW.search(request)
    )


def choose(elements: dict[int, dict], request: str, limit: int = SHOWN) -> list[int]:
    """The elements worth reading: the page before the browser around it, and
    of too many those the request names, the fields, then the rest."""
    wanted = set(_WORD.findall(request.casefold()))
    page = page_of(elements)

    def worth(e):
        name, role = element_name(e), element_role(e)
        if role in CONTENT and not e.get("seen") or not (name or role in FIELDS) or e is page and role == "document":
            return False
        if page is not None and popup.inside(e, page):
            return True
        return not _FRAME.match(name) or bool(wanted & set(_WORD.findall(name.casefold())))

    acts = [n for n, e in elements.items() if worth(e) and not closes_window(e, page, request)]
    acts = _once(acts, elements)
    if page is not None:
        acts.sort(key=lambda n: not popup.inside(elements[n], page))
    if len(acts) <= limit:
        return acts

    def rank(n):
        e = elements[n]
        named = len(wanted & set(_WORD.findall(element_name(e).casefold())))
        return (-named, element_role(e) not in FIELDS)

    kept = set(sorted(acts, key=rank)[:limit])
    return [n for n in acts if n in kept]


def _once(acts: list[int], elements: dict[int, dict]) -> list[int]:
    """Without a list's row around the link or button that says the same:
    Discord names each conversation twice, and every line costs time."""
    inner = [elements[n] for n in acts if element_role(elements[n]) in ("link", "button")]

    def told(n):
        e = elements[n]
        if element_role(e) not in ("row", "cell"):
            return False
        name = re.sub(r"[\W_]+", "", element_name(e).casefold())[:12]
        return any(
            e["x"] - 2 <= i["x"] and e["y"] - 2 <= i["y"] and i["x"] + i["w"] <= e["x"] + e["w"] + 2 and i["y"] + i["h"] <= e["y"] + e["h"] + 2
            and re.sub(r"[\W_]+", "", element_name(i).casefold()).startswith(name[: max(4, len(name) - 4)])
            for i in inner
        )

    return [n for n in acts if not told(n)]


def same(a: dict, b: dict) -> bool:
    if a.get("seen") or b.get("seen"):
        # Read from the picture: a letter may differ from one look to the next.
        return bool(a.get("seen") and b.get("seen")) and sight.reads_alike(element_name(a), element_name(b))
    names = [_TAB_NOTE.sub("", element_name(e)) for e in (a, b)]
    return element_role(a) == element_role(b) and names[0] == names[1] and a.get("id") == b.get("id")


def still_there(old: dict, now: dict[int, dict]) -> dict | None:
    """The element `old` as it is now. Among several with one name (a list
    of "More actions" buttons) only the one that did not move is it."""
    alike = [e for e in now.values() if same(old, e)]
    slack = 12 if old.get("seen") else 3
    placed = [e for e in alike if all(abs(e[k] - old[k]) <= slack for k in "xywh")]
    if placed:
        return placed[0]
    return alike[0] if len(alike) == 1 and element_name(old) else None


class FrontElements(ElementStore):
    def __init__(self, session):
        super().__init__()
        self.s = session
        self.read_at = 0.0
        self.page = None  # where the web page is: a browser, or an app made like one
        self.over = False
        self.clear_at = -60.0  # when a control was last seen with nothing over it
        self.scrolled_at = -60.0  # a page glides for a moment after a scroll

    @property
    def reads(self) -> bool:
        """This app can read the text on the screen itself."""
        return "ax.text" in getattr(self.s, "capabilities", ())

    async def _query(self, frame, look: bool = False, watch: bool = False) -> ElementTable | None:
        more = {"text": look, "moving": watch} if self.reads and (look or watch) else {}
        try:
            async with asyncio.timeout(READ_S + (2.0 if more else 0)):
                found = await self.s.ax_query(**more)
            size = self.s.ax_frame
            if not (found or more and self.s.ax_text) or not (isinstance(size, (list, tuple)) and len(size) == 2):
                return None
            rows = [{**e, "n": n} for n, e in enumerate((found or [])[:LISTED], 1)]
            table = parse_table(dict(table="front", frame_seq=frame.seq, frame=list(size), elements=rows), LISTED, whole=True)
            if more and look:
                table.elements = sight.paragraphs(sight.merge(table.elements, sight.texts(self.s.ax_text, self.s.ax_shown, size)))
            if more and watch and (video := sight.video(self.s.ax_moving, size)) is not None:
                table.elements[max(table.elements, default=0) + 1] = video
        except (TimeoutError, ValueError, TypeError):
            return None
        if not table.fits(frame.width, frame.height):
            sx, sy = frame.width / table.width, frame.height / table.height
            for e in table.elements.values():
                e.update(x=round(e["x"] * sx), y=round(e["y"] * sy), w=max(1, round(e["w"] * sx)), h=max(1, round(e["h"] * sy)))
            table.width, table.height = frame.width, frame.height
        return table

    async def read(self, frame, request: str = "", whole: bool = False, watch: bool = False) -> FrontTable | None:
        """The table for one planner turn; None: only the picture. `whole`:
        all there is to read, numbered in reading order (pilot.py)."""
        self.latest = None
        table = await self._query(frame, True, watch)
        if whole and table is not None and sum(bool(e.get("seen")) for e in table.elements.values()) >= 5:
            # What a program does not list is read from the picture: no wait.
            return self._whole(frame, table, request)
        app = self.s.front_app()
        if self.reads and table is not None and not _INTO_A_BOX.search(request) and sum(bool(e.get("seen")) for e in table.elements.values()) >= 5:
            # What the page itself lists comes a second or two later; only a
            # text box has to be waited for.
            return self._shown(frame, table, choose(table.elements, request))
        if _WEB_APPS.search(app or "") and (table is None or len(table.elements) < 12):
            # Built on a browser: it lists what it shows only once asked, a
            # moment later. The first look saw an empty Discord.
            end = time.monotonic() + 1.2
            while time.monotonic() < end and (table is None or len(table.elements) < 12):
                await asyncio.sleep(0.15)
                table = await self._query(frame, True) or table
        if is_browser(app) or (table is not None and any(_BAR.match(element_name(e)) for e in table.elements.values())):
            end = time.monotonic() + PAGE_S
            while time.monotonic() < end and (table is None or page_of(table.elements) is None):
                await asyncio.sleep(0.15)
                table = await self._query(frame, True) or table
        if table is None or not table.elements:
            return None
        return self._whole(frame, table, request) if whole else self._shown(frame, table, choose(table.elements, request))

    def _whole(self, frame, table, request: str) -> FrontTable:
        """First what is shown whatever the request is, so that it can be read
        before the request is there; then what the request names besides."""
        base = sight.choose(table.elements, "")
        named = [n for n in sight.choose(table.elements, request) if n not in set(base)] if request else []
        app, old = self.s.front_app(), getattr(self.s, "read_ahead_table", None)
        if old is not None and old[0] == app and time.monotonic() - old[1] < AHEAD_S and (kept := sight.carried(old[2], table.elements, base)) is not None:
            numbers, rows, news = kept
            front = self._shown(frame, table, list(numbers.values()) + [n for n in base + named if n not in set(numbers.values())], list(numbers), max(old[2].base))
            front.rows, front.news = rows, news
            front.base = list(numbers)
            return front
        front = self._shown(frame, table, base + named)
        front.base = front.shown[: len(base)]
        return front

    def _shown(self, frame, table, first, numbers=(), top: int = 0) -> FrontTable:
        """`numbers`: the first ones keep these, the others follow after `top`."""
        self.read_at = time.monotonic()
        self.page = page_of(table.elements)
        # The ones shown are numbered from 1, in the order they are shown.
        order = first + [n for n in table.elements if n not in set(first)]
        called = [*numbers, *(i + top for i in range(1, len(order) - len(numbers) + 1))]
        rows = {i: table.elements[n] for i, n in zip(called, order, strict=True)}
        front = FrontTable(table.table, frame.seq, table.width, table.height, rows, table.truncated)
        front.shown = called[: len(first)]
        front.plain = self.s.state.get("frontmost_bundle") == "windows.notepad"
        self.put(front)
        return front

    async def wait_for(self, seq, width, height, timeout=0.3):
        """What was read a moment ago; every click reads again (`follow`)."""
        table = self.for_frame(width, height)
        return table if table is not None and (table.frame_seq >= seq or time.monotonic() - self.read_at < 3) else None

    async def now(self, el: dict, frame) -> dict | None:
        """The element as it is at this moment."""
        table = await self._query(frame, bool(el.get("seen")))
        return still_there(el, table.elements) if table is not None else None

    @property
    def has_page(self) -> bool:
        return self.page is not None

    async def spot(self, el: dict, frame) -> tuple[int, int]:
        """Where to click to get into the text box `el`. A long text scrolls in
        its box, and the box is listed with its full height: its middle was a
        message far above it, and what was typed went after the old text
        instead of over it (user report)."""
        x, top, bottom = el["x"] + el["w"] // 2, max(el["y"], 0), min(el["y"] + el["h"], frame.height)
        middle = (top + bottom) // 2
        if el["h"] < 90 or "ax.at" not in self.s.capabilities or not frame.width or not frame.height:
            return x, el["y"] + el["h"] // 2 if 0 <= el["y"] + el["h"] // 2 < frame.height else middle
        for y in dict.fromkeys((middle, bottom - 14, bottom - 40, top + 14, (middle + bottom) // 2, (top + middle) // 2)):
            size = self.s.ax_frame if isinstance(self.s.ax_frame, (list, tuple)) and len(self.s.ax_frame) == 2 else (frame.width, frame.height)
            sx, sy = size[0] / frame.width, size[1] / frame.height
            for wait in (0.04, 0):  # a browser answers the first question from memory
                try:
                    async with asyncio.timeout(READ_S):
                        await self.s.ax_query(at=(round(x * sx), round(y * sy)))
                except TimeoutError:
                    return x, middle
                await asyncio.sleep(wait)
            spots = [s for s in self.s.ax_at or [] if isinstance(s, dict)]
            if any(s.get("role") in ("field", "document") and abs(s.get("w", 0) / sx - el["w"]) <= 6 and abs(s.get("x", 0) / sx - el["x"]) <= 6 and s.get("h", 0) / sy >= 10 and s.get("y", 0) / sy + s.get("h", 0) / sy <= el["y"] + el["h"] + 6 for s in spots):
                return x, y
        return x, bottom - 14

    async def covered(self, el: dict, frame) -> bool:
        """Whether something lies over the middle of `el` (popup.py)."""
        if "ax.at" not in self.s.capabilities or not frame.width or not frame.height:
            return False
        for wait in (0.04, 0):
            # A browser answers the first question from memory, and looks.
            size = self.s.ax_frame if isinstance(self.s.ax_frame, (list, tuple)) and len(self.s.ax_frame) == 2 else (frame.width, frame.height)
            sx, sy = size[0] / frame.width, size[1] / frame.height
            at = round((el["x"] + el["w"] / 2) * sx), round((el["y"] + el["h"] / 2) * sy)
            try:
                async with asyncio.timeout(READ_S):
                    await self.s.ax_query(at=at)
            except TimeoutError:
                return False
            await asyncio.sleep(wait)
        spots = [{**s, "x": round(s["x"] / sx), "y": round(s["y"] / sy), "w": round(s["w"] / sx), "h": round(s["h"] / sy)} for s in self.s.ax_at or []]
        over = popup.lies_over(el, spots)
        if not over:
            self.clear_at = time.monotonic()
        return over

    async def follow(self, cmd, frame):
        """The click as it has to be sent now, or None: its target is gone, or
        something lies over it (`over`)."""
        self.over = False
        if cmd.element.get("live"):
            return cmd  # a playing video never looks the same twice
        now = await self._follow(cmd, frame)
        # A page asks for its popup at any moment. Not looked at twice within
        # a blink.
        if now is not None and not now.element.get("seen") and self.page is not None and popup.inside(now.element, self.page) and time.monotonic() - self.clear_at > 0.4 and await self.covered(now.element, frame):
            self.over = True
            return None
        return now

    async def _follow(self, cmd, frame):
        gliding = time.monotonic() - self.scrolled_at < GLIDE_S
        seen = bool(cmd.element.get("seen"))
        if not gliding and time.monotonic() - self.read_at < (0.8 if seen else FRESH_S):
            return cmd
        now = await (self._query(frame, True) if seen else self._query(frame))
        if now is None:
            return cmd  # cannot be read (it was, a moment ago): the picture check still applies
        found = still_there(cmd.element, now.elements)
        if found is None:
            return None
        # A click on a page that still glides lands beside the button (Freefall
        # said it pressed "Load more" and the page got nothing).
        was, end = cmd.element, time.monotonic() + GLIDE_S
        while gliding or any(abs(found[k] - was[k]) > 2 for k in "xy"):
            if time.monotonic() > end:
                return None
            gliding, was = False, found
            await asyncio.sleep(0.1)
            if (now := await (self._query(frame, True) if seen else self._query(frame))) is None or (found := still_there(was, now.elements)) is None:
                return None
        # From the middle of where it was to the middle of where it is: a
        # button that only moved is hit at the same place within it.
        old = cmd.element
        dx = round(found["x"] + found["w"] / 2 - old["x"] - old["w"] / 2)
        dy = round(found["y"] + found["h"] / 2 - old["y"] - old["h"] / 2)
        if abs(dx) <= 2 and abs(dy) <= 2:
            return cmd
        x, y = cmd.args["x"] + dx, cmd.args["y"] + dy
        if not (0 <= x < frame.width and 0 <= y < frame.height):
            return None
        line = re.sub(r"^(\w+) \S+ \S+", rf"\1 {x} {y}", cmd.raw)
        return replace(cmd, args={**cmd.args, "x": x, "y": y}, raw=line, source=cmd.as_written, element=found)
