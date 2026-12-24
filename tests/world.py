"""A small computer to try requests on: windows, what each shows, and what a
click there does. The real session, matchers, safety check and pilot run on it;
only the screen and the mouse are made up."""

import asyncio
import io
import json
import os
import subprocess
from contextlib import asynccontextmanager

from brain_host import as_brain_host
from PIL import Image, ImageDraw
from test_instant import client

from freefall.server import extras, pc, windows_tasks

W, H = 1920, 1080


class World:
    """`pages`: name -> list of (kind, text, x, y[, w, h]); `goes`: what a click on
    a text does: another page, or a function of the world. `windows`: (program, title)."""

    def __init__(self, app, pages, goes=None, first="start", windows=(), listed=False):
        self.app, self.pages, self.goes, self.page = app, pages, goes or {}, first
        self.last_cmd = ""  # the last line that ran, as the real app reports it
        self.windows = [dict(p, id=f"00000000-0000-0000-0000-{i:012d}") for i, p in enumerate([dict(processName=app, title=app), *[dict(processName=a, title=t) for a, t in windows]])]
        self.front = 0
        self.listed = listed  # the program tells Windows about its controls
        self.did: list[str] = []
        self.said: list[str] = []
        self.partly: list[str] = []  # an answer while it was being written
        self.typed: dict[str, str] = {}
        self.focus = None
        self.playing = None  # [x, y, w, h] of a video that plays
        self.paused = None
        self.workspace = "1"
        self.opened = ""  # the last thing clicked that leads nowhere else
        self.pointer = None  # where the user's pointer rests
        self.seq, self.salt, self.at = 30, 0, None
        self.refuses: list[str] = []  # what the app answers to the next lines
        self.scrolled = 0
        self.marked = False  # all of the text in the box is selected
        self.before: list[tuple[str, str]] = []  # for Ctrl+Z

    # ------------------------------------------------------------ what shows
    def things(self):
        out = []
        for row in [*self.pages[self.page], *([("text", f"({self.opened} is open)", 880, 1012, 300, 16)] if self.opened else [])]:
            kind, text, x, y, *size = row
            w, h = size or (max(20, 9 * len(text)), 16)
            out.append(dict(role=kind, title=text, x=x, y=y, w=w, h=h))
        return out

    def reply(self, q):
        things = self.things()
        read = [dict(text=self.typed.get(t["title"], t["title"]), x=t["x"], y=t["y"], w=t["w"], h=t["h"]) for t in things if t["role"] == "text" or not self.listed]
        listed = [dict(t, n=i, **({"value": self.typed.get(t["title"], "")[:200], "text": self.typed.get(t["title"], "")} if t["role"] in ("field", "document") else {})) for i, t in enumerate([t for t in things if t["role"] != "text"], 1)] if self.listed else []
        r = dict(query_id=q["query_id"], app=None, elements=listed, frame=[W, H])
        if q.get("text"):
            r["text"] = read
        if q.get("moving"):
            r["moving"] = [self.playing] if self.playing else []
        if q.get("text") or q.get("moving"):
            r["shown"] = [dict(title=self.windows[self.front]["title"], app=self.windows[self.front]["processName"], front=True, x=0, y=0, w=W, h=H)]
        return r

    def frame(self):
        img = Image.new("RGB", (W, H), (30, 30, 34))
        d = ImageDraw.Draw(img)
        self.salt += bool(self.playing)
        for t in self.things():
            d.text((t["x"], t["y"]), self.typed.get(t["title"], t["title"]), fill=(225, 225, 230), font_size=max(13, min(t["h"], 40)))
        if self.playing:
            x, y, w, h = self.playing
            d.rectangle([x, y, x + w, y + h], fill=(40 + self.salt * 31 % 160, 90, 60))
        d.rectangle([60, 300 + self.scrolled // 4 % 500, 700, 420 + self.scrolled // 4 % 500], fill=(90, 90, 160))
        d.rectangle([0, 1000, 60, 1060], fill=(self.salt * 40 % 255, len(self.did) * 37 % 255, len("".join(self.typed.values())) * 11 % 255))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=70)
        return out.getvalue()

    # --------------------------------------------------------- what acts on it
    def click(self, x, y):
        self.at = (x, y)
        if self.playing and self.playing[0] <= x < self.playing[0] + self.playing[2] and self.playing[1] <= y < self.playing[1] + self.playing[3]:
            self.did.append("click the video")
            self.playing, self.paused = None, self.playing
            return
        if self.paused and self.paused[0] <= x < self.paused[0] + self.paused[2] and self.paused[1] <= y < self.paused[1] + self.paused[3]:
            self.did.append("click the video")
            self.playing, self.paused = self.paused, None
            return
        hit = next((t for t in self.things() if t["x"] <= x < t["x"] + t["w"] and t["y"] <= y < t["y"] + t["h"]), None)
        self.did.append(f"click {hit['title'] if hit else (x, y)}")
        if hit is None:
            return
        self.focus = hit["title"] if hit["role"] in ("field", "document") or "earch" in hit["title"] or "echercher" in hit["title"] else None
        go = self.goes.get(hit["title"])
        if callable(go):
            go(self)
        elif go:
            self.page = go
        else:
            self.opened = hit["title"]

    def line(self, line):
        verb, _, rest = line.partition(" ")
        if self.refuses:
            self.did.append(f"refused {verb}")
            return self.refuses.pop(0)
        if verb in ("click", "double"):
            parts = rest.split()
            if len(parts) > 2 and parts[2] == "right":
                self.did.append("right click")
            if verb == "double":
                self.did.append("double click")
            self.click(int(parts[0]), int(parts[1]))
        elif verb == "type":
            text = json.loads(rest)
            self.did.append(f"type {text}")
            self.write(text)
        elif verb == "press":
            self.did.append(f"press {rest}")
            self.keys(rest)
            if rest == "space" and (self.playing or self.paused):
                self.playing, self.paused = self.paused, self.playing
            go = self.goes.get(f"press {rest}")
            if callable(go):
                go(self)
            elif go:
                self.page = go
        elif verb == "open":
            name = json.loads(rest)
            self.did.append(f"open {name}")
            known = next((i for i, w in enumerate(self.windows) if w["processName"].casefold() == name.casefold()), None)
            if known is not None:
                self.show(known)
            elif name.startswith("http"):
                self.show(next((i for i, w in enumerate(self.windows) if w["processName"] == "brave"), self.front))
            elif self.goes.get(f"open {name}") is None:
                return "open_not_found"
        else:
            if verb == "scroll":
                self.scrolled += int(rest.split()[3])
            self.did.append(line)

    def write(self, text, over=False):
        if self.focus:
            old = self.typed.get(self.focus, "")
            self.before.append((self.focus, old))
            self.typed[self.focus] = text if self.marked or over else old + text
        self.marked = False

    def keys(self, name):
        name = name.casefold().replace("ctrl", "control")
        if name == "control+a":
            self.marked = bool(self.focus)
        elif (many := name.split(" x"))[0] in ("backspace", "delete") and self.focus:
            self.write("" if self.marked else self.typed.get(self.focus, "")[: -int(many[1]) if many[1:] else -1], over=True)
        elif name in ("return", "shift+return") and self.focus:
            self.write("\n")
        elif name == "control+z" and self.before:
            box, old = self.before.pop()
            self.typed[box] = old
        else:
            self.marked = False

    def show(self, i):
        self.front = i
        name = self.windows[i]["processName"]
        self.page = name if name in self.pages else "start" if name == self.app else self.page

    # ------------------------------------------------------- Windows' own part
    async def cli(self, *args):
        if args[:2] == ("query", "windows"):
            return {"windows": [dict(w, hasFocus=i == self.front, handle=i + 1, className="CabinetWClass" if w["processName"] == "explorer" else "W", state={"type": w.get("type", "tiling")}, displayState="shown", x=0, y=0, width=W, height=H) for i, w in enumerate(self.windows)]}
        if args[:2] == ("query", "workspaces"):
            return {"workspaces": [dict(name=str(n), hasFocus=str(n) == self.workspace, children=[]) for n in range(10)]}
        if args[:3] == ("command", "focus", "--workspace"):
            self.workspace = args[3]
            self.did.append(f"workspace {args[3]}")
            return {}
        if args[:2] == ("command", "focus") and args[2].endswith("-workspace"):
            used = sorted({"1", *getattr(self, "used", ()), self.workspace})
            now, was = used.index(self.workspace), self.workspace
            self.workspace = {"--next-active-workspace": used[(now + 1) % len(used)], "--prev-active-workspace": used[now - 1], "--recent-workspace": getattr(self, "recent", self.workspace)}[args[2]]
            self.recent = was
            self.did.append(f"workspace {self.workspace}")
            return {}
        if args[:2] == ("command", "focus"):
            self.show(next(i for i, w in enumerate(self.windows) if w["id"] == args[3]))
            self.did.append(f"focus {self.windows[self.front]['processName']}")
            return {}
        at = next(i for i, w in enumerate(self.windows) if w["id"] == args[2])
        what = " ".join(args[3:])
        self.did.append(f"{what} {self.windows[at]['title']}")
        if what == "close":
            del self.windows[at]
            # Closing another window leaves the front one where it is, as Windows does.
            self.front = 0 if at == self.front else self.front - (at < self.front)
        elif what == "set-minimized":
            self.windows[at]["type"] = "minimized"
        elif what.startswith("set-fullscreen"):
            self.windows[at]["type"] = "fullscreen"
        elif what == "toggle-minimized":
            self.windows[at]["type"] = "tiling"
        return {}


class Clip:
    """A made-up clipboard, and the picture in a made-up Paint."""

    def __init__(self, size=(1100, 700)):
        from PIL import Image

        self.held, self.n, self.im = [(13, b"what the user copied")], 0, None
        self.paper, self.steps, self.deaf = Image.new("RGB", size, "white"), [], False

    def number(self):
        return self.n

    def all(self):
        return list(self.held)

    def put(self, what):
        self.held, self.n = list(what), self.n + 1

    def picture(self):
        return self.im

    def put_picture(self, im):
        self.im, self.held, self.n = im, ["picture"], self.n + 1

    def pressed(self, key):
        """What Paint does with it."""
        if key == "control+c":
            self.put_picture(self.paper.copy())
        elif key == "control+v" and not self.deaf:
            self.steps.append(self.paper)
            self.paper = self.im.copy()
        elif key == "control+z" and self.steps:
            self.paper = self.steps.pop()


@asynccontextmanager
async def living(world, monkeypatch, provider="ollama:test", tmp=None):
    """The session of `world`, with everything it says kept in `world.said`."""
    from freefall.server import everyday, misheard, painting, playing, recollect

    async def control(kind, what, *more):
        if (kind, what) in (("menu", "list"), ("text", "state"), ("text", "page")):  # looks, changes nothing: this PC has no such menus
            return {"ok": False, "error": "no_menu" if kind == "menu" else "no_text"}
        world.did.append(f"{kind} {what}") if what != "state" else None
        return {"ok": what == "state", "playing": False, "players": 0, "error": "nothing_playing"}

    def sealed(*a, **k):
        raise AssertionError(f"a test reached the real computer: {str(a)[:120]}")

    # A replay once started a real game: nothing leaves this made-up computer.
    monkeypatch.setattr(os, "startfile", lambda what, *a: world.did.append(f"start {what}"), raising=False)
    monkeypatch.setattr(subprocess, "run", sealed)
    monkeypatch.setattr(subprocess, "Popen", sealed)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", sealed)
    monkeypatch.setattr(pc, "_shutdown", sealed)
    # A dry run once saved a picture of the real screen in the user's OneDrive.
    monkeypatch.setattr(pc, "screenshot", lambda window=None: world.did.append("screenshot" + " window" * (window is not None)) or "Saved in your Pictures, in Screenshots: “Apollo.png”.")
    monkeypatch.setattr(extras, "_empty_bin", sealed)
    as_brain_host(monkeypatch, "windows")
    monkeypatch.setattr(windows_tasks, "cli", world.cli)
    monkeypatch.setattr(windows_tasks, "tiles", lambda: True)
    if getattr(world, "clip", None) is None:
        world.clip = Clip()
    monkeypatch.setattr(painting, "clipboard", world.clip)
    painting._pages.clear()
    # The real window in front was asked for: a test lost its page when the user changed windows (2026-12-24).
    monkeypatch.setattr(painting, "_here", lambda session: {"id": world.front + 1, "x": 0, "y": 0, "w": 1400, "h": 900})
    monkeypatch.setattr(playing, "places", lambda: getattr(world, "games", []))
    # Its windows have made-up numbers: Windows itself is not asked about them.
    monkeypatch.setattr(windows_tasks, "really_in_front", lambda w: w.get("handle") == world.front + 1)
    monkeypatch.setattr(everyday, "control", control)
    apps = {misheard._key(n): n for n in ("Steam", "Discord", "Brave", "Notepad", "Calculator", "Spotify", "Blender", "Claude")}
    monkeypatch.setattr(misheard, "installed", lambda: apps)
    monkeypatch.setattr(misheard, "known_names", lambda: apps)
    recollect.forget()
    monkeypatch.setattr(recollect, "_file", lambda s: None)
    async with client("drive", decider="local") as (ws, s):
        s.platform, s.capabilities, s.owner = "windows", {"ax.query", "ax.text", "paste", "press.times"}, True
        s.cfg.provider = provider
        s.company = asyncio.get_running_loop().create_future()  # no small talk here
        if tmp is not None:
            s.cfg.data_dir = str(tmp)

        async def send(kind, **data):
            world.seq += 1
            await ws.send(json.dumps(dict(type=kind, id=f"c{world.seq}", ts=world.seq * 0.1, data=data)))

        async def show():
            world.seq += 1
            seq = world.seq
            from test_instant import HEADER

            await ws.send(HEADER.pack(1, float(seq), seq) + world.frame())
            await send("media.frame.meta", seq=seq, display=7)
            now = world.windows[world.front]["processName"]
            await send("client.state", frontmost_bundle="windows.browser" if now == "brave" else f"windows.{now.casefold()}", ax_focus={"role": "field", "title": world.focus, "after_cmd": world.last_cmd} if world.focus and world.listed else None, **({"pointer": {"x": 100 + world.pointer[0] * 64 / W, "y": 50 + world.pointer[1] * 48 / H}} if world.pointer else {}))  # the screen of test_instant.client: 64 x 48 points

        async def answers():
            async for raw in ws:
                if not isinstance(raw, str):
                    continue
                e = json.loads(raw)
                kind, d = e["type"], e.get("data", {})
                if kind == "ax.query":
                    await send("ax.result", **world.reply(d))
                elif kind == "computer.commands":
                    for c in d["cmds"]:
                        error = world.line(c["line"])
                        world.last_cmd = c["cmd_id"]
                        await send("computer.command.results", results=[dict(cmd_id=c["cmd_id"], ok=not error, **({"error": error} if error else {"observed": {"via": "hid-events"}}))])
                    await show()
                elif kind == "computer.label.updated" and d.get("label") == "Apollo":
                    world.did.append(f"itself {d.get('detail', '')}")
                elif kind == "say" and d.get("partial"):
                    world.partly.append(d["text"])
                elif kind == "say":
                    world.said.append(d["text"])
                elif kind == "error":
                    world.said.append("! " + d.get("message", ""))
                elif kind == "confirm.request":
                    world.said.append("? " + d.get("summary", ""))
                    await send("confirm.reply", confirm_id=d["confirm_id"], approved=False)

        async def film():
            while True:
                await asyncio.sleep(0.2)
                await show()

        def ended(job):
            # A fault in this file would only look like a silent Apollo.
            if not job.cancelled() and job.exception() is not None:
                world.said.append(f"!! the made-up computer broke: {job.exception()!r}")

        jobs = [asyncio.create_task(answers()), asyncio.create_task(film())]
        for job in jobs:
            job.add_done_callback(ended)
        await show()
        await asyncio.sleep(0.15)
        try:

            async def ask(text, most=30.0):
                world.did.clear()
                world.said.clear()
                await s.start(text, user=True)
                for _ in range(int(most / 0.02)):
                    await asyncio.sleep(0.02)
                    if not s.turn_busy():
                        break
                await asyncio.sleep(0.05)
                return list(world.did), " | ".join(world.said)

            yield s, ask
        finally:
            for j in jobs:
                j.cancel()
