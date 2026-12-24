"""Per-run bridge from the streaming planner to an acknowledging client."""

import asyncio
import base64
import math
import os
import re
import time
import uuid
from contextlib import suppress
from io import BytesIO

from PIL import Image
from .. import draw, instant
from ..controls import named_actions
from ..act.quartz import DryRunBackend
from ..act.executor import Executor, ExecResult
from ..brain.loop import STOPPED_BEFORE_SEND, Brain
from ..clock import ActionTiming
from ..commands import (
    element_describe,
    COORD_VERBS,
    ELEMENT_REF_VERBS,
    GUIDE_VERBS,
    MUTATING,
    Command,
    describe_command,
    element_name,
    element_role,
    parse_line,
    quote,
)
from ..decide.local import risky
from ..elements import _clean_text
from ..instant import is_browser
from ..platforms import resolve_platform
from ..act.keys import normalize_key
from ..safety.gate import MODIFIER_KEYS, SafetyGate, Verdict, _unside, presses_return
from ..tasks.routines import Recording
from . import asked, harm, here, misheard, onscreen, plainly, rewrite, shortcuts
from .questions import Confirm
from .front import closes_window


ASKED_TAB = "the tab the user asked to close"


def is_ctrl_w(cmd) -> bool:
    return cmd.verb == "press" and cmd.args.get("times", 1) == 1 and sorted(str(k).casefold() for k in cmd.args.get("keys", ())) == ["control", "w"]


def target(cmd, frame):
    if cmd.verb in ELEMENT_REF_VERBS:
        el = cmd.args["element"]
        return dict(x=el["x"] + el["w"] // 2, y=el["y"] + el["h"] // 2, display=frame.meta.get("display", 0))
    if cmd.verb not in COORD_VERBS:
        return None
    a = cmd.args
    return dict(
        x=a.get("x", a.get("x1")),
        y=a.get("y", a.get("y1")),
        display=frame.meta.get("display", 0),
    )


CLIPBOARD_NOTICE = "I copied a picture to your clipboard. It replaced what you had copied before."

# Windows Drive types one character per SendInput call with a 15 ms pause
# (keys.rs TYPE_GAP_MS, public #939, #1129): 1,000 characters take about 15 s,
# inside the 30 s the brain waits for a command. A longer line is refused here
# before it gets a command id, and the model is told to split it.
WINDOWS_DRIVE_TYPE_CHARS = 1_000


def type_too_long(cmd: Command, mode: str, platform: str | None) -> str | None:
    """The refusal for a Windows Drive `type` line over
    WINDOWS_DRIVE_TYPE_CHARS characters, else None."""
    if cmd.verb != "type" or mode != "drive" or resolve_platform(platform) != "windows":
        return None
    n = len(cmd.args.get("text", ""))
    if n <= WINDOWS_DRIVE_TYPE_CHARS:
        return None
    return (
        f"type of {n} characters refused: Windows Drive types at most {WINDOWS_DRIVE_TYPE_CHARS} "
        f"characters in one type line. Nothing was typed. Split the text into type lines of at most "
        f"{WINDOWS_DRIVE_TYPE_CHARS} characters each."
    )


def crop_png(frame, a):
    """`copy X Y W H`: that region of `frame` as a base64 PNG with its size,
    clipped to the frame, or None when nothing of it is inside."""
    try:
        img = Image.open(BytesIO(frame.jpeg))
        box = (max(0, a["x"]), max(0, a["y"]), min(img.width, a["x"] + a["w"]), min(img.height, a["y"] + a["h"]))
        if box[2] - box[0] < 2 or box[3] - box[1] < 2:
            return None
        crop = img.crop(box).convert("RGB")
        buf = BytesIO()
        crop.save(buf, "PNG")
    except Exception:
        return None
    return dict(png=base64.b64encode(buf.getvalue()).decode("ascii"), width=crop.width, height=crop.height)


# Coordinate lines that post no input and read the turn's own frame (the
# brain crops inspect's zoom from it before the client runs the line): a
# screen that changed since cannot make them act on the wrong thing.
READS_ITS_FRAME = frozenset({"inspect"})


def stale(cmd, frame, latest, now):
    if cmd.verb in ELEMENT_REF_VERBS:
        return False  # the client re-reads the element itself before acting
    if cmd.verb in READS_ITS_FRAME:
        return False  # posts no input; its zoom comes from the turn's own frame (public #938)
    point = target(cmd, frame)
    if not point or latest is frame or now - frame.t <= 1.5:
        return False
    if (frame.width, frame.height, frame.meta.get("display")) != (
        latest.width,
        latest.height,
        latest.meta.get("display"),
    ):
        return True
    if frame.jpeg == latest.jpeg:
        return False
    x, y = point["x"], point["y"]
    u, v = cmd.args.get("x2", x), cmd.args.get("y2", y)
    box = (min(x, u) - 8, min(y, v) - 8, max(x, u) + 9, max(y, v) + 9)

    def pixels(f):
        with Image.open(BytesIO(f.jpeg)) as im:
            return im.crop(box).tobytes()

    return pixels(frame) != pixels(latest)


def _reported_name(name: str) -> str:
    """A client's held-key name as the gate names it: mouse_left -> mouse,
    ctrl -> control, alt -> option, win -> cmd, rightctrl -> control. A name
    normalize_key does not know stays as sent, lowercased."""
    k = name.strip().lower()
    if k.startswith("mouse"):
        return "mouse"
    return _unside(normalize_key(k) or k)


def held_names(names) -> list[str]:
    return [k if k.startswith("mouse") else _reported_name(k) for k in names]


SEARCH_FIELD = re.compile(
    r"(?:q |🔍 ?)?(?:search|find|rechercher?|chercher|trouver)(?: (?:in|for|on|the|this|a|an|all|your|steam|youtube|google|store|shop|site|games?|apps?|videos?|music|songs?|files?|settings?|products?|dans|sur|un|une|le|la|les|l'|des|jeux?|magasin|boutique|param[èe]tres?|fichiers?|produits?|vid[ée]os?|musiques?|titres?)){0,6}(?: ?[….]{1,3})?"
    # "Search Wikipedia", "Rechercher dans Amazon.fr": the name of the site, never a second verb.
    r"|(?:search|rechercher)(?: (?:in|on|dans|sur|the|all))*(?: (?!(?:and|or|et|ou|then|delete|remove|replace|send|submit|buy|order|post|publish|supprimer|envoyer|remplacer|acheter)\b)[\w'.&-]{2,24}){1,3}(?: ?[….]{1,3})?",
    re.I,
)
ASKS_TO_SEARCH = re.compile(r"\b(?:search|look(?:ing)? (?:for|up)|find|google|cherche[rz]?|recherche[rz]?|trouve[rz]?)\b", re.I)


def a_title(el: dict) -> bool:
    """"How to delete your Facebook account in 2 minutes" opens a video. A
    button says it in a few words, the first one what it does ("Delete this
    message for everyone")."""
    words = re.findall(r"[^\W_]+", element_name(el))
    if element_role(el) not in ("text", "link") or el.get("dialog") or el.get("layer"):
        return False
    return len(words) >= 7 or len(words) >= 5 and not risky(words[0])


class WireGate(SafetyGate):
    play_keys: frozenset[str] = frozenset()  # plain keys of the user's own game, while its window is in front (playing.py)

    def __init__(self, session, decider):
        self.s = session
        cfg = session.cfg
        live = session.mode != "dry-run"
        super().__init__(
            decider,
            live=live,
            confirm=self.ask,
            threshold=cfg.risk_threshold,
            timeout_s=cfg.risk_timeout_s,
            # risk_check = "off" only applies to dry runs. In background and
            # drive mode, sends, deletes, purchases, payments and credentials
            # are always risk-checked, whatever the config file says; they ask
            # first unless the user turned confirmations off in the app.
            mode=cfg.risk_check if not live else "mutating",
            confirmations=getattr(session, "confirmations", True),
            platform=getattr(session, "platform", None),
            fast_path=cfg.risk_fast_path,
        )

        self.held = session.held
        self.line = session.typed_line
        self.whole = set()  # texts of rewrite.py that the app pastes
        self.ours = ""  # why the next line is harmless: Apollo's own code wrote it, and reads it back before Return

    def fast_allow(self, cmd, held=()):
        """An address in the browser's own bar or a name in Windows' save
        window, on one line, and Return once it was read back there. Nothing
        is sent. Never for a line a model wrote: only browser.py,
        dialogs.py and discord.py (its search field) set `ours`, for one line."""
        if self.ours and not self.mouse_held(held):
            if cmd.verb == "press" and presses_return(cmd) and self.keys_down(cmd, held) <= {"return"}:
                return self.ours
            if cmd.verb == "type" and cmd.args["text"].isprintable() and not self.held_keys(held):
                return self.ours
        # A plain key of the user's own game, alone: never with another key
        # down, never Return or Escape, and only while playing.py plays.
        if self.play_keys and cmd.verb in ("hold", "release") and cmd.args.get("key") in self.play_keys and not self.mouse_held(held) and self.held_keys(held) <= ({cmd.args["key"]} if cmd.verb == "release" else set()):
            return "a key of the game that is played for the user"
        return super().fast_allow(cmd, held)

    def goes_in_whole(self, text):
        """Written for the user into the box they are in, by an app that
        pastes: a line break is a line break, and nothing is sent. The app
        types in consoles and refuses a text it could not paste."""
        s = self.s
        return (
            text in self.whole
            and "paste" in getattr(s, "capabilities", ())
            and s.mode == "drive"
            and getattr(s, "platform", None) == "windows"
            and text[-1:] not in "\r\n"
            and all(c.isprintable() or c == "\n" for c in text)
        )

    def reported_held(self) -> set[str]:
        """Keys the client says are down (client.state `held`), named as the
        gate names them (mouse_left is the mouse). The Windows and Linux
        clients send ctrl, alt and win, the gate's rules say control, option
        and cmd, so each name goes through normalize_key and loses its side
        (rightctrl is control). A report the gate cannot read counts as every
        modifier held."""
        names = self.s.state.get("held") or []
        if not isinstance(names, list) or not all(isinstance(k, str) for k in names):
            return set(MODIFIER_KEYS)
        return {_reported_name(k) for k in names}

    # The gate's own held set holds only keys it approved; the client
    # reports what is really down. After a desync (a reconnect with cmd
    # still down, the set cleared on Paused or Listening) either can miss a
    # key, so a key either one holds counts: `press delete` under a reported
    # cmd asks like `press cmd+delete`.
    def held_keys(self, held=()):
        return super().held_keys(set(held) | self.reported_held())

    def mouse_held(self, held=()):
        return super().mouse_held(set(held) | self.reported_held())

    def lands_on(self, cmd) -> dict | None:
        """The control a line acts on, for the question: its own, the one
        under the click, or the one with the keyboard."""
        if (el := cmd.args.get("element") or cmd.element) is not None:
            return el
        brain = self.brain
        if brain is None:
            return None
        if "x" in cmd.args and (hit := brain._hit(cmd.args["x"], cmd.args["y"])) is not None:
            return hit
        return brain.client_focus() if cmd.verb in ("type", "press", "hold") else None

    brain = None  # the one whose lines are checked (SessionBrain sets it)

    async def ask(self, cmd, verdict):
        s = self.s
        key = uuid.uuid4().hex
        await s.label("Waiting for you")
        # A floor on the target names what the line lands on: `press space
        # (button "Delete selected")`, `press #2 (button "OK" in dialog ...)`.
        target = (
            verdict.reason.removeprefix("target is ")
            if verdict.reason.startswith("target is ")
            else (verdict.reason if verdict.reason.startswith("the focused element") else "")
        )
        what = f"{cmd.raw} ({target})" if target else describe_command(cmd)
        plain = {}
        if getattr(s, "platform", None) == "windows":
            app = s.target_app or s.state.get("frontmost_app")
            what, why, kind = plainly.question(cmd, verdict.reason, app if isinstance(app, str) else None, self.lands_on(cmd), self.held)
            plain = dict(why=why, kind=kind)
        s.confirming = Confirm(key)  # while listening, a spoken yes or no answers it (listening.py)
        try:
            approved = await s.request(
                key,
                "confirm.request",
                60,
                confirm_id=key,
                cmd_id=s.cmd_id,
                summary=what + (" (held: " + ", ".join(sorted(self.held)) + ")" if self.held and not plain else ""),
                countdown_s=60,
                **plain,
            )
        finally:
            s.confirming = None
        await s.label("Working")
        return approved is True

    async def assess(self, cmd, *args, **kwargs):
        v = await super().assess(cmd, *args, **kwargs)
        if v.action == "confirm" and v.reason.endswith("where Return may send") and self.only_searches(cmd, kwargs.get("targets") or ()):
            return Verdict("allow", "the user asked for a search, in a search field", v.risk, v.decision_ms, v.backend)
        targets = kwargs.get("targets") or ()
        if v.action == "confirm" and v.reason.startswith(("target is ", "risk ")) and cmd.verb == "click" and targets and getattr(self.s, "platform", None) == "windows" and all(a_title(el) for el in targets):
            return Verdict("allow", "the title of a page or a video, not a button", v.risk, v.decision_ms, v.backend)
        return v

    def only_searches(self, cmd, targets) -> bool:
        """Enter in a field that is called Search and nothing else, for a
        request that asks to search: "search for Blender in the store" ended
        with "Press Enter?". A field of a chat, a form or without a name asks
        as before."""
        said = getattr(self.brain, "user_said", "") if self.brain is not None else ""
        return (
            getattr(self.s, "platform", None) == "windows"
            and bool(targets)
            and all(element_role(el) in ("field", "combobox") and el.get("h", 99) <= 80 and not el.get("dialog") and SEARCH_FIELD.fullmatch(" ".join(element_name(el).split())) for el in targets)
            and bool(ASKS_TO_SEARCH.search(said))
            and not (self.held_keys() - {"return"})
        )

    def ordered_verdict(self, cmd, v):
        if v.action == "allow" and v.reason == ASKED_TAB and is_ctrl_w(cmd) and not self.held_keys():
            return v  # decided with the user's own words (_with_focus); nothing is held that makes it another chord
        return super().ordered_verdict(cmd, v)

    async def finalize(self, cmd, v):
        v = self.ordered_verdict(cmd, v)
        s = self.s
        await s.emit(
            "computer.safety.finished",
            cmd_id=s.cmd_id,
            outcome="block" if v.action == "deny" else v.action,
            risk=v.risk,
            reason=v.reason,
        )
        return await super().finalize(cmd, v)


class DryRunOnly(ValueError):
    """A scripted (fake:) planner asked to act outside dry-run."""

    MESSAGE = (
        "The Demo model is scripted and runs in dry-run only. "
        "Switch to Dry-run, or pick a real model for Background or Drive."
    )

    def __init__(self, message: str = MESSAGE):
        super().__init__(message)


# How the apps name each keyed vendor (Settings > Models).
VENDOR_NAMES = {
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "gemini": "Gemini",
    "deepseek": "DeepSeek",
    "vercel": "Vercel AI Gateway",
    "typesafe": "Typesafe",
}


class MissingKey(ValueError):
    """The chosen model needs an API key that is not set (code `missing_key`).

    The message leads with "No key for <provider>." so it survives the Mac
    overlay's 40 characters."""

    def __init__(self, vendor: str, env: str, platform: str | None = None):
        """`platform`: the client's, from session.create (the Mac app sends none)."""
        self.vendor, self.env = vendor, env
        name = VENDOR_NAMES.get(vendor, vendor)
        if os.environ.get("FREEFALL_APP_KEYS") is not None:
            # Freefall.app started this brain (cli.APP_KEYS_ENV) and strips
            # inherited keys from it: a variable would never reach it.
            super().__init__(f"No key for {name}. Paste it in Settings > Models.")
        elif platform == "windows":
            # The Windows client has no settings screen. The brain keeps the
            # user's environment, and setx keeps the key for every later start.
            super().__init__(f"No key for {name}. Run setx {env} <your key> in a terminal, then start Freefall again.")
        elif platform == "linux":
            super().__init__(f"No key for {name}. Run export {env}=<your key>, then start Freefall from that terminal.")
        else:
            super().__init__(f"No key for {name}. Add it in Settings > Models, or export {env}=<your key>.")


SCRIPTED_VENDORS = {"fake"}


def scripted(spec: str | None) -> bool:
    """True for providers that replay a fixed script instead of looking at the screen."""
    return (spec or "").partition(":")[0].strip().lower() in SCRIPTED_VENDORS


class WireSink(Executor):
    def __init__(self, session, scripted=False):
        super().__init__(DryRunBackend(), session.clock)
        self.s = session
        # Set when a scripted planner drives this sink: its lines never leave dry-run.
        self.scripted = scripted
        self.clipboard_said = False
        self.writes = {}
        self.presses = {}  # element identity -> session time of its last press
        self.navigation = None
        self.opened = set()  # targets an open already ran for in this task (Windows)
        self.shortcuts = {}  # modifier chord -> times it ran in this task (Windows)
        self.counted = False  # code of ours sends a number of keys it worked out; never set for what a model writes
        self.receipts = []
        self.front = None  # the front window's elements (server/front.py)
        # The brain's stop check (SessionBrain sets it): asked again after the
        # last await before a line is posted.
        self.stopping = lambda: False
        self.releasing = lambda: False

    def repeat_refused(self, pressed_t):
        """A second press of one element in one task: refused when the request
        says once, or when nothing on screen changed since the first press and
        the request asks for no repetition. A wizard's Next on a new page, or
        "press plus 3 times", still runs."""
        current = getattr(self.s, "current", None)
        task = self.s.tasks.get(current) if current is not None else None
        title = task.title if task else ""
        if ONCE.search(title):
            return True
        return self.s.ring.changed_after(pressed_t) is None and not REPEATS.search(title)

    def task_title(self):
        current = getattr(self.s, "current", None)
        task = self.s.tasks.get(current) if current is not None else None
        return task.title if task else ""

    def shortcut_refused(self, cmd):
        """A modifier shortcut (Alt+5, Ctrl+T) that already ran twice in this
        task, unless the request asks for repeats. Each Alt+5 switched GlazeWM
        workspaces, so the screen kept changing and the brain's own repeat
        check saw progress; it ran ten times (user report)."""
        if self.counted:
            return False
        chord = shortcut_chord(cmd)
        return chord is not None and self.shortcuts.get(chord, 0) >= 2 and not REPEATS.search(self.task_title())

    def open_refused(self, target):
        """A second open of one target in one task, unless the request asks
        for more than one ("open YouTube in 3 tabs", "again")."""
        if target.strip().lower() not in self.opened:
            return False
        return not REPEATS.search(self.task_title())

    async def execute(self, cmd, frame):
        s = self.s
        if self.scripted and not s.scripted_ok(s.mode):
            return ExecResult(cmd, error="dry_run_only")
        if s.mode == "guide" and cmd.verb not in GUIDE_VERBS:
            # The brain refuses these first; this holds even if a caller skips it.
            return ExecResult(cmd, error="guide_mode: Guide never acts")
        if cmd.verb == "say":
            await s.emit("say", text=cmd.args["text"])
        if cmd.verb == "task":
            await s.publish_tasks()
        if s.local:
            s.sent_cmd_id = s.cmd_id  # runs here, in the brain: not withdrawn
            res = await super().execute(cmd, frame)
            if cmd.verb == "scroll" and res.error is None:
                s.last_scroll = (s.clock.now(), cmd.args["dx"], cmd.args["dy"])
            return res
        s.validate_mode(s.mode)
        write = None
        press = None
        if cmd.verb == "el_press" or (cmd.verb == "click" and cmd.element is not None and cmd.element["role"] in ("button", "link", "checkbox")):
            el = cmd.args.get("element") or cmd.element or {}
            press = press_identity(el)
            if press in self.presses and not cmd.part and (
                self.repeat_refused(self.presses[press])
                or (s.mode == "drive" and cmd.element is not None and takes_effect_once(el) and not REPEATS.search(self.task_title()))
            ):
                return ExecResult(cmd, error="duplicate_press")
        if (
            cmd.verb == "open"
            and getattr(s, "platform", None) == "windows"
            and s.mode == "drive"
            and uninvited_open(self.task_title(), cmd.args["text"])
        ):
            return ExecResult(cmd, error="uninvited_open")
        if (
            cmd.verb == "open"
            and getattr(s, "platform", None) == "windows"
            and s.mode in ("background", "drive")
            and self.open_refused(cmd.args["text"])
        ):
            # Each open of a link is a new browser tab: a small model that did
            # not see the page change opened the same link five times (user report).
            return ExecResult(cmd, error="duplicate_navigation")
        if (
            getattr(s, "platform", None) == "windows"
            and s.mode in ("background", "drive")
            and self.shortcut_refused(cmd)
        ):
            return ExecResult(cmd, error="repeated_shortcut")
        line = cmd.raw
        if cmd.verb == "press" and getattr(s, "platform", None) == "windows" and s.mode == "drive":
            line, why = shortcuts.instead(cmd.args["keys"], line, self.task_title(), "press.back" in getattr(s, "capabilities", ()))
            if why:
                return ExecResult(cmd, error=why)
        if getattr(s, "platform", None) == "windows" and s.mode == "background":
            if instant.is_browser(s.target_app):
                if cmd.verb == "type" or (
                    cmd.verb == "press" and set(cmd.args["keys"]) in ({"control", "t"}, {"control", "l"})
                ):
                    return ExecResult(cmd, error="background_browser_keys")
            if cmd.verb in {"type", "el_type"}:
                el = cmd.args.get("element", {})
                identity = (el["id"],) if el.get("id") else (el.get("x"), el.get("y"))
                write = (identity, el.get("role"), cmd.args["text"])
                if write in self.writes and (
                    not el
                    or "value" not in el
                    or el.get("value") == self.writes[write]
                    or str(el.get("value", "")).endswith(cmd.args["text"])
                ):
                    return ExecResult(cmd, error="duplicate_write")
        if cmd.element is not None and self.front is not None and cmd.verb in ("click", "double"):
            # Also after the user confirmed it: the page may have moved on.
            if (now := await self.front.follow(cmd, frame)) is None:
                return ExecResult(cmd, error="covered" if self.front.over else "stale_target")
            if self.stopping():
                return ExecResult(cmd, error=STOPPED_BEFORE_SEND)
            cmd = now
        elif stale(cmd, frame, s.ring.newest(), s.clock.now()):
            return ExecResult(cmd, error="stale_target")
        if cmd.verb == "inspect":
            await s.emit("ink.draw", shape="rect", params=cmd.args, color="#4285ff", ttl_ms=1200)
        item = dict(
            cmd_id=s.cmd_id,
            line=line,
            seq=frame.seq,
            frame_seq=frame.seq,
            mode=s.mode,
        )
        if point := target(cmd, frame):
            item["target"] = point
        if cmd.verb == "copy":
            # The picture is cut from the frame the model looked at, so it is
            # exactly what it asked for and nothing the client did not send.
            image = crop_png(frame, cmd.args)
            if image is None:
                return ExecResult(cmd, error="bad_command: nothing to copy in that region")
            item["image"] = image
        if (
            cmd.verb == "open"
            and s.mode == "drive"
            and "open.same_tab" in getattr(s, "capabilities", ())
            and cmd.args["text"].lower().startswith(("https://", "http://"))
            and not onscreen.new_tab(self.task_title())
        ):
            # A page of the site that is in front opens there, not in one
            # more tab (user report). The client knows what is in front.
            item["same_tab"] = True
        if cmd.verb in ELEMENT_REF_VERBS:
            if cmd.args.get("table") is None:
                return ExecResult(cmd, error="no element table")
            # The client resolves #N in this table and re-reads the element.
            item["element"] = dict(table=cmd.args["table"], n=cmd.args["el"])
            if cmd.args.get("ax_only"):
                # The line took the gate's fast path: no click or keys at the
                # element's centre if AX focus fails (ax_focus_failed).
                item["ax_only"] = True
        decided = s.clock.now()
        await s.label("Working")
        if self.stopping():
            # A stop or interrupt landed while the label went out: post nothing.
            return ExecResult(cmd, error=STOPPED_BEFORE_SEND)
        if cmd.verb != "release" and not self.releasing() and s.frame_hold(frame) is not None:
            # A hold can arrive during the gate, confirmation or label. Even
            # after recovery this line still belongs to its pre-hold frame.
            return ExecResult(cmd, error=s.held_message())
        s.sent_cmd_id = s.cmd_id
        reply = await s.request(s.cmd_id, "computer.commands", 30, cmds=[item])
        if not reply or reply.get("ok") is not True:
            return ExecResult(cmd, error=(reply or {}).get("error") or "no acknowledgement")
        if cmd.verb in MUTATING:
            acked = s.clock.now()
            s.acted.append((acked, cmd.verb, cmd.raw))
            s.action_times.append(
                dict(
                    line=cmd.raw,
                    frame_t=frame.t,
                    decided_t=decided,
                    posted_t=client_to_session(reply.get("at"), s.ring.newest()),
                    acked_t=acked,
                )
            )
        if cmd.verb == "copy" and s.mode != "dry-run" and not self.clipboard_said:
            # The picture replaced whatever the user had copied: say so, once per task.
            self.clipboard_said = True
            await s.emit("say", text=CLIPBOARD_NOTICE)
        if cmd.verb == "scroll":  # "again" / "a little more" repeat it (instant.py)
            s.last_scroll = (s.clock.now(), cmd.args["dx"], cmd.args["dy"])
        at = reply.get("at")
        client_t = (
            float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) and math.isfinite(at) else None
        )
        result = ExecResult(cmd, posted_t=s.clock.now(), posted_client_t=client_t)
        observed = reply.get("observed")
        if isinstance(observed, dict) and cmd.verb in {"el_type", "el_press"}:
            self.receipts.append(observed.get("via"))
            if cmd.verb == "el_type" and observed.get("via") == "ax-value-verified":
                result.write_verified = True
        if write is not None:
            self.writes[write] = cmd.args.get("element", {}).get("value")
        if press is not None:
            self.presses[press] = s.clock.now()
        if cmd.verb == "scroll" and self.front is not None:
            self.front.scrolled_at = time.monotonic()
        if cmd.verb == "open" and getattr(s, "platform", None) == "windows":
            self.opened.add(cmd.args["text"].strip().lower())
        if (chord := shortcut_chord(cmd)) is not None:
            self.shortcuts[chord] = self.shortcuts.get(chord, 0) + 1
        if cmd.verb == "open" and getattr(s, "platform", None) == "windows" and s.mode == "background":
            self.navigation = cmd.args["text"]
            if isinstance(observed, dict) and observed.get("via") == "url-verified":
                result.opened_kind = "verified-tab"
        if cmd.verb == "open" and isinstance(observed, dict) and observed.get("open") in OPEN_KINDS:
            result.opened_kind = observed["open"]
        if cmd.verb == "open" and isinstance(observed, dict) and observed.get("via") == "url-front":
            await s.emit("say", text="It's already open, in this tab.")
        if cmd.verb == "open" and s.mode == "drive" and isinstance(observed, dict):
            display = observed.get("opened_app")
            if isinstance(display, str) and display.isprintable() and len(display) <= 256:
                result.opened_app = display
        return result


SHORTCUT_MODIFIERS = frozenset({"control", "ctrl", "alt", "option", "win", "cmd", "command", "super", "meta"})


def shortcut_chord(cmd):
    """The keys of a `press` with a modifier and another key (alt+5), else None."""
    if cmd.verb != "press":
        return None
    keys = frozenset(str(k).lower() for k in cmd.args.get("keys", ()))
    if not keys & SHORTCUT_MODIFIERS or not keys - SHORTCUT_MODIFIERS - {"shift"}:
        return None
    return keys


# A request that limits or asks for repeated presses of one control.
ONCE = re.compile(r"\b(once|one time|only one time)\b", re.I)
# A bare number is no count: "put Blender in Alt+5" names a key (user report:
# Alt+5 pressed ten times). A count says what it counts: "3 times", "3 tabs".
REPEATS = re.compile(
    r"\b(twice|thrice|times|again|repeatedly|each|every|all|until|several)\b"
    r"|\b\d+\s*(?:x\b|times\b|tabs?\b|windows?\b|clicks?\b|presses\b)",
    re.I,
)

# Requests about a window or a place on the screen. Opening an app is never
# part of them unless they name it.
_IN_PLACE = re.compile(
    r"^(?:(?:okay|ok|so|please|now|can you|could you|i want you to|freefall|apollo)[\s,]+)*"
    r"(?:(?:press|click|close|scroll|select|minimi[sz]e|maximi[sz]e|move|drag)\b"
    r"|(?:go|switch|move|take me|bring me)\b.*\b(?:work ?spaces?|work ?stations?|desktop|alt|tab|window)\b)",
    re.I,
)
_MORE_THAN_ONE = re.compile(r"\b(?:and|then|open|launch|start|et|puis|ouvre|lance)\b", re.I)


# Pressed twice, these do it twice ("Add to cart") or undo it (a checkbox).
# A focus ring counted as "the screen changed", so the same mug went into the
# cart five times. Next, "+" and a calculator's keys may repeat.
_ONE_TIME = re.compile(
    r"\b(?:add|buy|order|pay|send|submit|post|publish|share|like|dislike|subscribe|follow|save|delete|remove|sign|register|book|create|download|upload"
    r"|ajouter|acheter|commander|payer|envoyer|publier|partager|aimer|abonner|suivre|enregistrer|supprimer|cr[ée]er|t[ée]l[ée]charger)\b",
    re.I,
)


def press_identity(el):
    return (el["id"],) if el.get("id") else (el.get("role"), el.get("name") or element_name(el), el.get("x"), el.get("y"))


_TO_WRITE_IN = re.compile(
    r"\b(?:send|write|post|type|add|envoyer|[ée]crire|publier|ajouter|[ée]crivez|envoyez)\b(?: (?:a|an|your|un|une|votre|ton))?(?: (?:new|nouveau|public|private|direct))? ?(?:messages?|comments?|repl(?:y|ies)|dms?|note|commentaires?|r[ée]ponses?|post|something|text|texte)\b(?: (?:to|in|[àa]|dans|en))?",
    re.I,
)


def only_to_write_in(name: str) -> bool:
    """The name of a chat's text box: nothing in it but "send a message to"
    and whose chat it is."""
    from ..decide.local import risky

    return bool(_TO_WRITE_IN.search(name)) and not risky(_TO_WRITE_IN.sub(" ", name))


def takes_effect_once(el):
    return element_role(el) == "checkbox" or bool(_ONE_TIME.search(element_name(el)))


def uninvited_open(request, name):
    """True when the planner opens something a short, single request about
    the screen never mentioned: "switch to workstation 5" opened Steam."""
    if not _IN_PLACE.search(request) or _MORE_THAN_ONE.search(request):
        return False
    said = re.sub(r"[\W_]", "", request.casefold())
    words = [w for w in re.split(r"[\W_]+", name.casefold()) if len(w) > 2]
    return not any(w in said for w in words)


# Client refusals the planner can work around. Nothing was posted for any of
# them, so another turn is safe. A safety denial, a failed post or anything
# unknown still stops the task, and so does every refusal in Drive mode, where
# the real pointer and keyboard are in play.
# What a client's `observed.open` may say an `open` opened (docs/PROTOCOL.md).
OPEN_KINDS = frozenset({"app", "folder", "url", "draft"})

RECOVERY_HINTS = {
    "uninvited_open": "the user did not ask to open that. Work with what is on screen. If the request is not clear, "
    "tell the user with say what you need to know, then stop.",
    "repeated_shortcut": "that shortcut already ran twice in this task. Pressing it again will not do anything "
    "new: check that it is the right shortcut for what the task asks (see the user's notes), or try another way.",
    "duplicate_press": "that control was already pressed in this task and the screen did not change, or the "
    "request said once. Do not press it again. If the task is complete, write done.",
    "covered": "a popup or a banner lies over that control, so it was not clicked. Close what is in front first (No thanks, Close, "
    "Reject), never agree to it, or scroll. Then press the control.",
    "background_browser_keys": "Use open with a full HTTPS URL, or type #N into a listed writable field.",
    "duplicate_write": "Already dispatched. Inspect the field and continue without repeating the write.",
    "duplicate_navigation": "that page is already open in a tab from this task; opening it again only adds "
    "another tab. Look at the screenshot: to go elsewhere on that site, click its links or use its search box. "
    "If the task is complete, write done.",
    "no_target_app": 'no app is receiving input yet. Write open "App name" for the app you need, or click '
    "inside one of its windows first; system-wide shortcuts such as Spotlight do not work here.",
    "open_focus_failed": "the app is running, but Windows did not focus it. Stop and tell the user. Do not open a URL instead.",
    "open_not_found": "no app or folder has that name on this computer. Use the exact app name, or do the job "
    "in an app that is already open. A chat, a page or a button of the app in front is not opened by its name: press it "
    "where it shows on screen, or scroll to it. Never run open with this name again.",
    "off_target_app": "this session is limited to one app, so another app or a folder cannot be opened. Do the "
    "task inside the shared app, or tell the user with say what you need them to share. If the shared app is a "
    'web browser, open a web page with its full address instead, for example open "https://www.youtube.com": '
    "it opens in a new tab of that browser.",
    "element_disabled": "that element is disabled right now. Look at the screenshot for what must happen first.",
    "off_target_element": "that element is not in the app you are working in. Use the elements listed this turn.",
    "background_focus": "focusing that element would bring its app to the front, which Background mode never "
    "does. Click it by its position, or type into it with type #N; if it really needs focus, say so with say "
    "and ask the user to switch to Drive mode.",
}
DRIVE_RECOVERABLE = frozenset({"uninvited_open", "duplicate_navigation", "repeated_shortcut", "open_not_found", "covered"})
MAX_RECOVERIES = 2  # refusals in a row before the task stops
NOTEPAD = "windows.notepad"  # client.state frontmost_bundle for Windows' own Notepad
FOCUS_REPORT_MAX_AGE_S = 2.0  # older: the app stopped telling, so the field is unknown
FOCUS_REPORT_LAG_S = 1.2  # a client.state this long after a focus move reflects it


def _cmd_serial(cmd_id) -> int:
    """c_000000000012 -> 12; 0 for anything else (no command run yet)."""
    if isinstance(cmd_id, str) and cmd_id.startswith("c_") and cmd_id[2:].isdigit() and len(cmd_id) <= 24:
        return int(cmd_id[2:])
    return 0


def recoverable(error, mode):
    """The planner hint for a client refusal it may recover from, else None."""
    if not isinstance(error, str):
        return None
    code = error.split(":")[0].strip()
    # A repeated open is refused before anything reaches the computer, so even
    # in Drive mode the planner may go on (in the tab it already opened).
    if mode not in ("background", "dry-run") and not (mode == "drive" and code in DRIVE_RECOVERABLE):
        return None
    return RECOVERY_HINTS.get(code)


def client_to_session(at, frame):
    """A client-clock time on the session clock, offset by the newest frame
    (its client timestamp vs when it reached the brain; on loopback the
    upload time, a few ms, is the error). None without both."""
    client_ts = frame.meta.get("client_ts") if frame is not None else None
    if not isinstance(at, (int, float)) or not isinstance(client_ts, (int, float)):
        return None
    return at + (frame.t - client_ts)


def _stays_in_field(cmd, app=None):
    """The caret stays where it is: plain text, and in Notepad a Return too
    (elsewhere Return may close a dialog or send)."""
    if cmd.verb == "type":
        return all(c.isprintable() or (c == "\n" and app == NOTEPAD) for c in cmd.args["text"])
    if cmd.verb == "press":
        return cmd.args["keys"] == ["return"] and app == NOTEPAD
    return cmd.verb in ("wait", "say", "note", "task", "done")


_WANTS_TO_KNOW = re.compile(
    r"\b(?:tell me|let me know|say|read|report|how (?:many|much|long|old)|what|which|who|when|where|is there|are there|check (?:if|whether)|see if|summar\w+"
    r"|dis[- ]moi|lis|combien|quel(?:le)?s?|qui|quand|o[ùu]|r[ée]sume\w*)\b",
    re.I,
)


# "... and tell me what you added": it knows that without another look.
_ITS_OWN_WORK = re.compile(r"\b(?:tell me|say|let me know|dis[- ]moi) (?:what you(?:'ve| have)? (?:did|done|added|chose|picked|changed|wrote|typed|pressed)|when (?:you(?:'re| are)|it(?:'s| is)) (?:done|finished|ready)|ce que tu as \w+)", re.I)


NO_LIST = "There is no Elements list this turn: click by position in the screenshot."


# Pressed on and on: "Next", "+", a page's number, a calculator's key.
_GOES_ON = re.compile(
    r"^\W*[\dA-Za-z]?\W*$|^\W*\d+\W*$|^page \d+|\b(?:next|more|previous|prev|older|newer|back|forward|undo|redo|up|down|increase|decrease|increment|decrement|zoom|louder|quieter|step|skip|minus|plus|roll|spin|draw|deal|hit"
    r"|zero|one|two|three|four|five|six|seven|eight|nine|suivante?|pr[ée]c[ée]dente?|augmenter|diminuer|annuler)\b",
    re.I,
)
PRESSED_ONCE = ("link", "tab", "button", "row", "cell", "menuitem", "radio")


class SessionBrain(Brain):
    recording: Recording | None = None
    _recoveries = 0
    stops_on_refused_line = False  # _dispatch below stops or recovers on each line

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._planned = False  # these lines are a planner's, not the user's own
        self._last_here = None  # the last line, when it went to a listed element
        self._raws, self._last_reply, self._turn_no, self._skipped_same = [], [], 0, False
        self._turn_ran = self._already = self._idle_turns = 0
        self._told_to_answer = self._only_boxes = False
        self.user_said = ""  # the request, when it is done without a planner
        self.own_text = set()  # what rewrite.py writes for the user
        self.empties = False  # rewrite.py empties the box they asked it to
        self.breaks = ()  # the keys that begin a new line in the text being dictated
        self.in_text = False  # the app said so a moment ago, and only text keys were pressed since
        self._held_for = None  # what was pressed before an answer that was held back
        self._untrue = False  # an invented answer was held back once
        self._ran = []  # (verb, text) of the planner's lines that ran
        self._typing_in = None  # (field, app) that plain typing goes on in
        self._confirmed_quickly = False
        self._outcomes = 0
        if isinstance(self.gate, WireGate):
            self.gate.brain = self
        if isinstance(self.executor, WireSink):
            self.executor.stopping = self._stopping
            self.executor.front = self.elements if hasattr(self.elements, "follow") else None
            self.executor.releasing = lambda: self._releasing

    def frontmost_app(self):
        """The client's last report (client.state); None in Private mode when
        another app is in front, or before the first report."""
        name = self.executor.s.state.get("frontmost_app")
        return name if isinstance(name, str) else None

    def notes_app(self):
        """The target app when the session has one (input goes only there),
        else the app the client reports in front."""
        return self.executor.s.target_app or self.frontmost_app()

    def clicks_keep_app(self):
        """Keys go to the target's process whatever a click hits: Background
        mode with a target app, or Private capture (Drive posts keys to the
        target's pid there). In Drive with Screen capture, or without a
        target, keys follow the app in front or the app last pointed at, and a
        click on a covered part of a window moves them."""
        s = self.executor.s
        return bool(s.target_app) and (s.mode == "background" or bool(s.private_capture))

    async def front_bundle(self):
        """The bundle id the client reports for the app input goes to
        (client.state `frontmost_bundle`: in Private mode the target's, only
        while it is in front). Trusted only from a report whose focus was read
        after the last command this session sent finished (`after_cmd` is that
        command): an older one may name Notes while a scroll since sent keys
        to Slack (a move or scroll does not mark focus as moved). No report
        that fresh: None, and Return asks."""
        s = self.executor.s
        bundle = s.state.get("frontmost_bundle")
        if not isinstance(bundle, str) or len(bundle) > 255 or self.client_focus() is None:
            return None
        focus = s.state.get("ax_focus")
        if not isinstance(focus, dict) or _cmd_serial(focus.get("after_cmd")) != s.serial:
            return None
        return bundle

    def _note_focus_moved(self):
        # Kept on the session, not this brain: each task (and each Insert)
        # gets a new brain, and the client's report may predate any of them.
        super()._note_focus_moved()
        s = self.executor.s
        s.focus_moved_t = self._focus_moved_t
        s.focus_moved_serial = s.serial

    def client_focus(self):
        """The focused element of the target app (the frontmost app without
        one) from the client's last client.state `ax_focus`: {role, title,
        context?}, where context is the title and text of the dialog around
        it. Untrusted app text, read only by the safety gate.

        None when the report may predate the last line that moved focus.
        `after_cmd` names the last command the client had run when it started
        reading focus; a focus-moving line with a later id makes the report
        stale however recently it arrived (a slow read reports old focus).
        A report without `after_cmd` counts only before any line moved focus.
        Also, a report counts only once it arrived FOCUS_REPORT_LAG_S after
        that line ran."""
        s = self.executor.s
        if getattr(s, "state_t", 0.0) < getattr(s, "focus_moved_t", 0.0) + FOCUS_REPORT_LAG_S:
            return None
        f = s.state.get("ax_focus")
        if not isinstance(f, dict):
            return None
        after = _cmd_serial(f.get("after_cmd"))
        if after < getattr(s, "focus_moved_serial", 0) or after > s.serial:
            # Older than the last focus move, or naming a command this
            # session never sent (c_999999999999): not a report to trust.
            return None
        role, title, context = (_clean_text(f.get(k)) for k in ("role", "title", "context"))
        if not role:
            return None
        el = {"role": role[:64]}
        if title:
            el["title"] = title
        if context:
            el["dialog"] = context
        return el

    async def _dispatch(self, cmd, timing, frame, assessment=None, plan=None):
        if cmd.verb == "point" or self.refuses(cmd):
            # Not sent to the client: the pointer lane returns lines, and each
            # one comes back through this method (cmd id, gate, client ack).
            # Guide mode refuses acting lines before they get a command id.
            return await Brain._dispatch(self, cmd, timing, frame, assessment, plan)
        s = self.executor.s
        if (self.interrupted.is_set() or self.killswitch.stopped) and not self._releasing:
            self._not_run(cmd)
            if assessment:
                assessment.cancel()
            return
        if self.refuses_draw(cmd, timing, assessment):
            return  # over a limit or not drawable on this client: no command id, the run goes on
        if self.skips_past_stroke_limit(cmd, timing, assessment):
            return  # past this turn's mouse-drawing limit: no command id, the run goes on next turn
        if self.refuses_long_type(cmd, timing, assessment):
            return  # too long for Windows Drive: no command id, the model splits it next turn
        if self.skips_done_press(cmd, timing, assessment):
            return  # it was pressed already: a done after it still counts
        if self.holds_blind_answer(cmd, timing, assessment):
            return  # said before the page it is about was seen
        if self.refuses_unasked_text(cmd, timing, assessment):
            return  # not the user's words to type: no command id, nothing asked
        if not s.local:
            # Windows says ctrl, the key tables say control: a "release" while
            # the user's Ctrl was down ended the task with a KeyError.
            self.executor.held.keys = held_names(s.state.get("held", []))
        s.serial += 1
        s.cmd_id = f"c_{s.serial:012d}"
        # Where the line will act, so the overlay can fly there while the gate
        # decides (feedback only: nothing is posted before the gate allows it,
        # and a denied or stopped line never reaches the client).
        preview = target(cmd, frame) if cmd.verb in MUTATING and cmd.verb != "copy" and s.mode != "guide" else None
        cmd_id = s.cmd_id
        if preview:
            await s.emit("computer.safety.started", cmd_id=cmd_id, target=preview, frame_seq=frame.seq)
        else:
            await s.emit("computer.safety.started", cmd_id=cmd_id)
        try:
            await super()._dispatch(cmd, timing, frame, assessment, plan)
        finally:
            if preview and s.sent_cmd_id != cmd_id:
                # It showed where it would act but never went out (blocked,
                # declined, stale target, repeat guard, stopped): the client
                # takes the overlay back instead of leaving it on that target.
                with suppress(Exception):
                    await s.emit("computer.safety.finished", cmd_id=cmd_id, withdrawn=True)
        timing.extra["cmd_id"] = s.cmd_id
        ran = not timing.extra.get("error") and timing.extra.get("verdict") in ("allow", "confirm")
        if ran and cmd.verb in MUTATING:
            self._last_here = cmd if cmd.element is not None else None
        if ran and self._planned and cmd.verb in MUTATING:
            self._raws.append(cmd.raw)
            self._turn_ran += 1
            self._ran.append((cmd.verb, cmd.args.get("text", "") or (element_name(cmd.element) if cmd.element is not None else "")))
        if not (ran and _stays_in_field(cmd, self._typing_in and self._typing_in[1])):
            self._typing_in = None
        await self.report(timing)
        if timing.extra.get("repeat_skipped") or timing.extra.get("skipped"):
            # The repeat guard skipped it, or a stop landed while it was gated
            # and it was never sent: the stop or interrupt already in force
            # decides what happens next.
            return
        error = timing.extra.get("error")
        if error and self.learning is not None:
            self.learning.refused(self.notes_app(), error)
        if error and (cmd.verb in draw.ALL_DRAW_VERBS or cmd.verb in READS_ITS_FRAME):
            # A drawing the client could not show (over a password field, too
            # many on screen, drawing paused), or an inspect the client failed:
            # the model gets the feedback line, nothing was acted on, the run
            # goes on. Interrupting here dropped the turn's `done` (public #938).
            return
        if error or timing.extra.get("verdict") == "deny":
            self._done_summary = None
            # A previous click may have succeeded. Its screen cannot verify the refused step.
            self._refused_turn = True
            self.interrupt("command rejected")
            if error == "stale_target":
                if not await s.ring.wait_for(lambda f: f.seq > frame.seq, 5):
                    self.killswitch.trigger("no fresh frame")
            elif (hint := recoverable(error, s.mode)) and self._recoveries < MAX_RECOVERIES:
                # The client refused the line and posted nothing: tell the
                # planner why and let it try another way on the next turn.
                self._recoveries += 1
                if error.startswith("open_not_found") and (names := misheard.alike(str(cmd.args.get("text", "")))):
                    listed = ", ".join(f'"{n}"' for n in names)
                    hint += f" Installed apps that sound like it: {listed}. Ask the user with say which one they meant, then write done."
                self.feedback.append(f"{cmd.raw} did not run ({error.split(':')[0]}): {hint}")
            else:
                self.killswitch.trigger("command failed or denied")
                if s.platform == "windows" and (why := getattr(s, "INSTANT_ERRORS", {}).get(str(error).split(":")[0])):
                    await s.emit("say", text=f"I stopped at “{cmd.raw[:80]}”: {why}.")
        elif cmd.verb == "note":
            await s.publish_tasks()
        elif cmd.verb in MUTATING:
            self._recoveries = 0
            if self.recording is not None and timing.extra.get("verdict") in ("allow", "confirm"):
                hit = None
                if cmd.verb in COORD_VERBS:
                    x, y = ("x1", "y1") if cmd.verb == "drag" else ("x", "y")
                    hit = self._hit(cmd.args[x], cmd.args[y])
                self.recording.acknowledge(cmd, hit)

    # ------------------------------------------- the request, and nothing else
    def _request(self):
        """The task and anything the user added while it ran."""
        added = [t for t in self.transcript if t != self.task]
        return ", ".join([self.task, *added])

    def _acts_on_windows(self):
        s = self.executor.s
        return getattr(s, "platform", None) == "windows" and s.mode in ("drive", "background")

    def _by_pointer(self, parsed):
        """Also: a text of several lines goes into Notepad line by line. Typed
        as one it asks each time, because a line break presses Return in
        whatever app that is; in Notepad a Return is a new line."""
        s, out = self.executor.s, []
        notepad = self._planned and self._acts_on_windows() and s.mode == "drive" and s.state.get("frontmost_bundle") == NOTEPAD
        for p in super()._by_pointer([self._on_the_page(p) for p in parsed]):
            if not (notepad and isinstance(p, Command) and p.verb == "type" and "\n" in p.args["text"].strip("\n") and isinstance(s.state.get("ax_focus"), dict)):
                out.append(p)
                continue
            for i, line in enumerate(p.args["text"].replace("\r\n", "\n").split("\n")):
                parts = (["press return"] if i else []) + ([f"type {quote(line)}"] if line else [])
                cmds = [parse_line(x, index=p.index) for x in parts]
                if not all(isinstance(c, Command) for c in cmds):
                    return super()._by_pointer(parsed)
                for c in cmds:
                    c.part = True
                out += cmds
        return out

    def _on_the_page(self, p):
        """`open "Orders"` with a link Orders in front and no program of that
        name is a press of that link."""
        if not (self._planned and isinstance(p, Command) and p.verb == "open" and self._acts_on_windows() and getattr(self.table, "pointer", False)):
            return p
        name = p.args["text"]
        if re.search(r"[./:\\]", name) or misheard.app_called(name):
            return p
        step = here.resolve(f"open {name}", self.table)
        if step is None or len(here.words(element_name(step.element))) != len(here.words(name)):
            return p
        table = self.table
        cmd = parse_line(step.line, width=table.width, height=table.height, index=p.index, elements=table)
        return cmd if isinstance(cmd, Command) else p

    def _same_reply(self, cmd) -> bool:
        """The planner writes its last reply again, word for word, though
        each line of it ran: "press plus, then 5" was done eight times."""
        n, self._turn_no = self._turn_no, self._turn_no + 1
        before = self._last_reply
        return len(before) >= 2 and n < len(before) and before[n] == cmd.raw and not REPEATS.search(self._request())

    def _same_spot(self, cmd) -> bool:
        """The very same click, written a third time in a row: "open a new
        tab" pressed the plus at one place until there were four (user report).
        A second time, a few pixels off, when one click is the whole request."""
        if not self._planned or cmd.verb != "click" or cmd.element is not None or not self._acts_on_windows() or REPEATS.search(self._request()):
            return False
        if self._raws[-2:] == [cmd.raw, cmd.raw]:
            return True
        last = re.match(r"click (\d+) (\d+)", self._raws[-1]) if self._raws else None
        return last is not None and asked.one_press(self._request()) and abs(int(last[1]) - cmd.args["x"]) <= 30 and abs(int(last[2]) - cmd.args["y"]) <= 12

    def skips_done_press(self, cmd, timing, assessment) -> bool:
        """`press #12` for a Save that this task pressed already. Refused as
        an error it stopped the task, and a finished job was called failed."""
        el, sink = cmd.element, self.executor
        again = self._planned and cmd.verb in MUTATING and self._acts_on_windows() and self._same_reply(cmd)
        if again and cmd.verb == "click" and el is not None and element_role(el) == "button":
            pass
        elif self._same_spot(cmd):
            again = True
        elif self._planned and cmd.verb == "click" and el is not None and self._acts_on_windows() and element_role(el) in here.FIELDS and self._opened_just_now(el):
            # The box has the keyboard already. With nothing else tried, what
            # was asked for is not there: it pressed the message box 6 times.
            again = True
            self._only_boxes = {v for v, _ in self._ran} <= {"click", "scroll"} and not here.is_the_request(self._request(), el)
        elif self._planned and cmd.verb == "click" and el is not None and self._held_for and press_identity(el) == self._held_for and not REPEATS.search(self._request()):
            pass
        elif self._planned and cmd.verb == "click" and el is not None and self._acts_on_windows() and element_name(el) and element_role(el) in PRESSED_ONCE and self._opened_just_now(el):
            again = True
        elif (
            not self._planned
            or cmd.verb != "click"
            or el is None
            or not self._acts_on_windows()
            or (before := sink.presses.get(press_identity(el))) is None
            or REPEATS.search(self._request())
            or not (takes_effect_once(el) or sink.repeat_refused(before))
        ):
            return False
        self._not_run(cmd)
        if assessment is not None:
            assessment.cancel()
        timing.dispatched_t = self.clock.now()
        timing.extra.update(verdict="deny", soft=True, pressed_before=True)
        self._blocked_step(cmd, "skipped", f"{cmd.as_written} (skipped: pressed already)")
        self.feedback.append(f"{cmd.as_written} was skipped: {f"“{element_name(el)[:60]}”" if el is not None else "that same place"} was pressed already in this task. If nothing else is left, write done.")
        self._skipped_same = self._skipped_same or again
        self._already += 1
        self._finish_timing(timing)
        return True

    def _opened_just_now(self, el) -> bool:
        """The last thing done was a press of this very link: its page is in
        front now. A page that looks like the one before it made the planner
        press "Orders" seven times. Next and More are pressed on and on."""
        last = self._last_here
        return (
            last is not None
            and last.verb == "click"
            and last.element is not el
            and press_identity(last.element) == press_identity(el)
            and not _GOES_ON.search(element_name(el))
            and not REPEATS.search(self._request())
        )

    def holds_blind_answer(self, cmd, timing, assessment) -> bool:
        """`press #4` and `say "There is 1 order."` in one reply: the orders
        page was not even open when that was written. The answer waits for the
        next look. The same words are not said twice either."""
        if cmd.verb != "say" or not self._planned or not self._acts_on_windows():
            return False
        untrue = None
        if getattr(getattr(self, "s", None), "platform", "") == "windows" and not {v for v, _ in self._ran} & (MUTATING - {"scroll"}):
            from . import honest, pilot

            untrue = honest.false(self.s, cmd.args["text"], self._request())
            if untrue and self._untrue:  # again: then the truth, and an end
                cmd.args["text"], untrue = pilot.NOT_DONE, None
        blind = self._turn_ran > 0 and self._held_for is None and bool(_WANTS_TO_KNOW.search(_ITS_OWN_WORK.sub("", self._request())))
        if not blind and not untrue and cmd.args["text"] not in self.said:
            return False
        if assessment is not None:
            assessment.cancel()
        timing.dispatched_t = self.clock.now()
        timing.extra.update(verdict="deny", soft=True)
        if not blind and not untrue:
            self._already += 1
            self._skipped_same = True
        self._blocked_step(cmd, "skipped", f"{cmd.raw[:60]} (skipped: {untrue or ('the screen was not looked at yet' if blind else 'said already')})")
        self._finish_timing(timing)
        if blind:
            # Once: after that look the answer stands, and the press that led
            # there is not made again for it.
            self._held_for = press_identity(self._last_here.element) if self._last_here is not None else ""
            self._done_summary = None
            self.interrupt("answer after looking")
            self.feedback.append("You wrote the answer before the screen changed, so it was not said. Look at this new screenshot and its list, then say what they show.")
        elif untrue:
            self._untrue = True
            self._done_summary = None
            self.interrupt("an answer that is not true")
            self.feedback.append(untrue)
        return True

    def refuses_unasked_text(self, cmd, timing, assessment) -> bool:
        """Typing nobody asked for: the request's own words, words read off
        the screen for a request that needs none, or the same words twice.
        Refused before the gate, so the user is not asked about it either."""
        if not self._planned or not self._acts_on_windows():
            return False
        request = self._request()
        if cmd.verb in ("click", "el_press"):
            el = cmd.element or cmd.args.get("element") or (self._hit(cmd.args["x"], cmd.args["y"]) if cmd.verb == "click" else None) or {}
            name = element_name(el)
            if el and closes_window(el, getattr(self.executor.front, "page", None), request):
                why = "that is the browser's own Close: it closes the tab or the window. To close something on the page write press escape, or press its own button."
                return self._refuse_unasked(cmd, timing, assessment, "close the browser window", why)
            if not asked.uninvited_press(request, name):
                return False
            what = f"press “{name[:60]}”"
            why = f"the user did not ask for “{name[:60]}”. If what they asked is done, write done."
            return self._refuse_unasked(cmd, timing, assessment, what, why)
        if cmd.verb == "open":
            if not asked.uninvited_site(request, cmd.args.get("text", ""), page=self.executor.front is not None and self.executor.front.has_page):
                return False
            why = "the user did not ask for that site. Work with the page on screen, or its own search box."
            return self._refuse_unasked(cmd, timing, assessment, "open another site", why)
        if cmd.verb == "press" and list(cmd.args.get("keys") or ()) == ["return"] and self._ran and self._ran[-1][0] in ("type", "el_type"):
            into = (self._last_here.element if self._last_here is not None and self._last_here.verb in ("type", "el_type") else None) or self.client_focus()
            if into is None or element_role(into) == "document" or rewrite._NOT_IT.search(element_name(into)) or not asked.uninvited_enter(request):
                return False
            return self._refuse_unasked(cmd, timing, assessment, "send it", "the user asked to write it, not to send it. It is written: write done.")
        if cmd.verb not in ("type", "el_type"):
            return False
        text = cmd.args["text"]
        typed = {t for v, t in self._ran if v in ("type", "el_type")}
        typed = {t.strip() for t in typed}
        if not cmd.part and rewrite.wanted(request) and not cmd.args.get("whole") and not any(v == "press" for v, _ in self._ran):
            why = "that would go in the middle of the text that is there. To change a text, write all of the new one with set #N \"...\"."
        elif not cmd.part and asked.typed_before(request, text, typed):
            why = "you already typed these words in this task. Do not type them again. If the task is complete, write done."
        elif asked.uninvited_type(request, text, any(v == "open" for v, _ in self._ran)):
            why = "the user did not ask to type anything here. If the task is complete, write done."
        else:
            return False
        return self._refuse_unasked(cmd, timing, assessment, f"type ({len(text)} characters)", why)

    def _refuse_unasked(self, cmd, timing, assessment, what, why) -> bool:
        self._not_run(cmd)
        if assessment is not None:
            assessment.cancel()
        timing.dispatched_t = self.clock.now()
        timing.extra["verdict"] = "deny"
        timing.extra["unasked_text"] = True
        self._blocked_step(cmd, "refused", f"{what} (refused: not asked for)")
        self._log("unasked", verb=cmd.verb)
        self._finish_timing(timing)
        self._done_summary = None
        self._refused_turn = True
        self.interrupt("command rejected")
        if self._recoveries < MAX_RECOVERIES:
            self._recoveries += 1
            self.feedback.append(f"{what.split(' (')[0]} did not run: {why}")
        else:
            self.killswitch.trigger("command failed or denied")
        return True

    def instructions(self, elements: bool, front_window: bool) -> str:
        """One text for every step of Drive over the whole screen. A window
        without a list had another one, and a local model then read all of it
        again on the next step (1 to 2 s)."""
        if hasattr(self.elements, "follow"):
            if not elements:
                self.hints = [h for h in self.hints if h != NO_LIST] + [NO_LIST]
            else:
                self.hints = [h for h in self.hints if h != NO_LIST]
            elements = front_window = True
        return super().instructions(elements, front_window)

    def step_words(self, cmd) -> str:
        """"press #4" says nothing once the numbers have changed: the planner
        did a finished request all over again."""
        name = element_name(cmd.element)[:50] if cmd.element is not None and cmd.verb == "click" else ""
        return f"{cmd.as_written} “{name}”" if name and self._acts_on_windows() else cmd.as_written

    async def _did_here(self):
        """The last line pressed or filled just what was asked for: say so
        instead of asking the planner for another turn (it repeated it)."""
        last, front = self._last_here, self.executor.front
        if last is None or front is None or self._refused_turn:
            return None
        request, el = self._request(), last.element
        name = element_name(el)[:80]
        if last.verb == "click":
            return f"Pressed “{name}”" if name and here.is_the_request(request, el) else None
        text = last.args.get("text", "")
        if not asked.single(request) or (text and here.words(text) and not set(here.words(text)) <= set(here.words(request))):
            return None
        if not text and (here.parse(request) or ("",))[0] != "clear":
            return None
        await asyncio.sleep(0.2)
        now = await front.now(el, self.ring.newest())
        value = str((now or {}).get("value") or "").strip()
        if now is None or not (value.endswith(text.strip()) if text else not value):
            return None
        return f"{name or 'The field'}: “{value[:120]}”" if text else f"{name or 'The field'} is empty"

    def owes_answer(self) -> bool:
        return self._acts_on_windows() and not self.said and bool(_WANTS_TO_KNOW.search(_ITS_OWN_WORK.sub("", self._request())))

    async def request_met(self):
        ran, already = self._turn_ran, self._already
        self._turn_ran = self._already = 0
        if not self._acts_on_windows() or not self._ran:
            return None
        finished = self._done_summary is not None and len(self._done_summary.split()) < 3 or already and not ran
        if finished and not self._refused_turn and not getattr(self, "_told_to_answer", False) and self.owes_answer():
            # "Open the chat and tell me how many messages there are": opened,
            # opened again or called done, without a word.
            self._told_to_answer, self._done_summary = True, None
            self.feedback.append("That part is done. The user also asked to be told something, and nothing was said yet: read it on the screen now and answer with one say line, then done. Press nothing.")
            return None
        # A whole reply of things that are done already, for the second time:
        # nothing is left. It filled in and saved a form six times.
        self._idle_turns = self._idle_turns + 1 if already and not ran else 0
        told_all = self._skipped_same or bool({"done", "say"} & set(self._turn_verbs))
        if self._idle_turns and not told_all and not self._refused_turn:
            told_all = not await self._settle()  # what it did showed on the screen
        if self._idle_turns >= (1 if told_all else 2) and not self._refused_turn:
            if getattr(self, "_only_boxes", False):
                return "I don't see how to do that on this screen"
            return self._done_summary or "Done"
        if (told := await self._did_here()) is not None:
            return told
        if not self._refused_turn and asked.all_done(self._request(), self._ran):
            return "Done"
        if already and not ran and self._skipped_same and not self._refused_turn and asked.single(self._request()) and {v for v, _ in self._ran} <= {"click", "scroll"}:
            return self._done_summary or "Done"  # it can only think of the press it made
        if not self._refused_turn and ran:
            verb, text = self._ran[-1]
            last = getattr(self, "_last_here", None)
            if verb == "click" and last is not None and element_role(last.element) in ("link", "row", "tab") and asked.one_press(self._request()) and not await self._settle():
                return f"Opened “{element_name(last.element)[:80]}”"
            if verb == "click" and getattr(self, "_last_here", None) is None and asked.one_press(self._request()) and not await self._settle():
                return "Done"  # a click where nothing has a name, and the screen answered
            if verb in ("type", "el_type") and asked.composed(self._request(), text) and not await self._settle():
                return "Written"
        told = asked.met(self._request(), self._ran)
        if told is None or (self._ran[-1][0] != "open" and await self._settle()):
            return None  # typed, but the screen did not change
        return told

    # ------------------------------------------------------ the focused field
    async def _late_focus(self):
        """(field, app) from a report newer than the last line that moved the
        focus, waited for briefly: a click and the typing after it come in
        one turn. The app reports several times a second while a task runs."""
        s = self.executor.s
        until = time.monotonic() + FOCUS_REPORT_LAG_S + 0.8
        while time.monotonic() < until and not self._stopping():
            recent = time.monotonic() - getattr(s, "state_t", 0.0) < FOCUS_REPORT_MAX_AGE_S
            if recent and (el := self.client_focus()) is not None:
                bundle = s.state.get("frontmost_bundle")
                return el, bundle if isinstance(bundle, str) and len(bundle) <= 255 else None
            await asyncio.sleep(0.05)
        return None

    async def _with_focus(self, cmd, assessed, frame, plan):
        """Windows Drive: the app reports which field has the focus, and the
        line is checked again with that. It still asks when the field is not
        known, when Return may send, and for risky words."""
        s = self.executor.s
        if cmd.verb == "press" and cmd.args.get("times", 1) > 1 and set(cmd.args["keys"]) & {"delete", "forwarddelete"} and not self.empties:
            # Many letters back at once: only what he wrote himself (dictation.py).
            return Verdict("deny", "erases more than was asked", assessed.risk, assessed.decision_ms, assessed.backend)
        box = cmd.element if cmd.verb == "click" else None
        if (
            assessed.action == "confirm"
            and box is not None
            and (assessed.reason.startswith("risk ") or assessed.reason == f"target is {element_describe(box)}")
            and element_role(box) in ("checkbox", "radio")
            and not here.in_dialog(box)
            and not self.gate.held_keys()
            and s.mode == "drive"
            and getattr(s, "platform", None) == "windows"
            and self.user_said
            and here.is_the_request(self.user_said, box)
        ):
            # "Check the newsletter box": ticking "Send me the newsletter"
            # sends nothing, and it is the very thing the user named.
            return Verdict("allow", "the box the user named", assessed.risk, assessed.decision_ms, assessed.backend)
        if (
            assessed.action == "confirm"
            and box is not None
            and (assessed.reason.startswith("risk ") or assessed.reason == f"target is {element_describe(box)}")
            and element_role(box) == "field"
            and not box.get("seen")
            and cmd.args.get("button", "left") == "left"
            and not self.gate.held_keys()
            and s.mode == "drive"
            and getattr(s, "platform", None) == "windows"
            and self.user_said
            and only_to_write_in(element_name(box))
        ):
            # "Envoyer un message dans Quiet Corner" is where one writes: the
            # click puts the cursor there and sends nothing. Asked about each
            # time (user's log, 2026-12-23). Enter in it still asks.
            return Verdict("allow", "a text box to write in", assessed.risk, assessed.decision_ms, assessed.backend)
        if (
            assessed.action == "confirm"
            # Longer texts go in parts that may end in a space. The cursor is
            # in the box that rewrite.py clicked just before.
            and (assessed.reason.startswith("risk ") or assessed.reason == "the focused element is unknown")
            and cmd.verb in ("type", "el_type")
            and cmd.args["text"] in self.own_text
            and (cmd.args["text"].isprintable() or self.gate.goes_in_whole(cmd.args["text"]))
            and not self.gate.held_keys()
            and s.mode == "drive"
            and getattr(s, "platform", None) == "windows"
        ):
            # Written because the user asked for it, into the box they are in,
            # and nothing is sent. "To save the princess" was asked about for
            # its "save" (user report). Shell and other rules still hold.
            return Verdict("allow", "the text the user asked for", assessed.risk, assessed.decision_ms, assessed.backend)
        if (
            assessed.action == "confirm"
            and getattr(self, "breaks", ())
            and cmd.verb == "press"
            and tuple(str(k).casefold() for k in cmd.args.get("keys", ())) == self.breaks
            and self.user_said
            and not self.gate.held_keys()
            and s.mode == "drive"
            and getattr(s, "platform", None) == "windows"
            and await self._writes_there()
        ):
            # "New line", said while dictating: Shift+Enter, which sends
            # nothing, or Enter where text is all there is (dictation.py).
            return Verdict("allow", "a new line in the text they dictate", assessed.risk, assessed.decision_ms, assessed.backend)
        if (
            assessed.action == "confirm"
            and getattr(self, "empties", False)
            and cmd.verb == "press"
            and [str(k).casefold() for k in cmd.args.get("keys", ())] == ["delete"]  # Backspace
            and self.user_said
            and not self.gate.held_keys()
            and s.mode == "drive"
            and getattr(s, "platform", None) == "windows"
            and await self._writes_there()
        ):
            # "Delete what we wrote": the words are the yes, the app says that
            # a text box has the keyboard, and "undo" brings the text back.
            return Verdict("allow", "the text the user asked to delete", assessed.risk, assessed.decision_ms, assessed.backend)
        if (
            assessed.action == "confirm"
            and getattr(self, "closes_tab", False)
            and is_ctrl_w(cmd)
            and not self.gate.held_keys()
            and s.mode == "drive"
            and getattr(s, "platform", None) == "windows"
            and is_browser(s.front_app())
            and harm.asks("close", harm.words(s))
        ):
            # "Close the tab I'm in" was asked about again ("Close this window
            # or tab?"): the user's own words are the yes, only one tab goes,
            # and "bring it back" returns it (closing.py).
            self.closes_tab = False
            return Verdict("allow", ASKED_TAB, assessed.risk, assessed.decision_ms, assessed.backend)
        if (
            assessed.action != "confirm"
            or not assessed.reason.startswith("the focused element is")
            or getattr(s, "platform", None) != "windows"
            or s.mode != "drive"
        ):
            return assessed
        found = self._typing_in or await self._late_focus()
        if found is None:
            return assessed
        self._typing_in = found
        context = f"Task: {self.task}\nRecent: {'; '.join(self.confirmed[-4:])}"
        return await self.gate.assess(cmd, frame, context, **{**(plan or {}), "targets": [found[0]], "app": found[1]})

    async def _writes_there(self) -> bool:
        """A text box has the keyboard. Asked once for the keys of one change:
        Backspace and Shift+Enter in a text leave the keyboard where it is."""
        if self.in_text:
            return True
        found = await self._late_focus()
        self.in_text = bool(getattr(self, "breaks", ())) and found is not None and element_role(found[0]) in ("field", "document")
        return found is not None and element_role(found[0]) in ("field", "document")

    async def wait_in_front(self, bundle, timeout=6.0):
        """Until the app reports `bundle` in front, after the last line ran."""
        s = self.executor.s
        until = time.monotonic() + timeout
        while time.monotonic() < until and not self._stopping():
            focus = s.state.get("ax_focus")
            if (
                s.state.get("frontmost_bundle") == bundle
                and isinstance(focus, dict)
                and _cmd_serial(focus.get("after_cmd")) >= s.serial
            ):
                return True
            await asyncio.sleep(0.05)
        return False

    def _only_confirms(self):
        """The last turn did something, the request is one thing, and this
        turn mostly has to say whether it is done: no long thinking for that.
        If it is not done after all, the next turn thinks again."""
        acted = len(self.evidence) > self._outcomes
        self._outcomes = len(self.evidence)
        last = list(self.evidence.values())[-1][1] if self.evidence else ""
        quick = acted and last in ("verified", "unverified") and not self._confirmed_quickly and asked.single(self._request())
        self._confirmed_quickly = quick
        return quick

    def refuses_long_type(self, cmd, timing, assessment) -> bool:
        """A Windows Drive `type` line over WINDOWS_DRIVE_TYPE_CHARS is refused
        before it gets a command id or reaches the gate. The rest of the turn
        is skipped (a Return after it must not submit half a text) and the
        model is told to split the line; refused too often in a row, the task
        stops, as for a client refusal."""
        s = self.executor.s
        why = type_too_long(cmd, s.mode, s.platform)
        if why is None:
            return False
        self._not_run(cmd)
        if assessment is not None:
            assessment.cancel()
        timing.dispatched_t = self.clock.now()
        timing.extra["verdict"] = "deny"
        timing.extra["type_too_long"] = True
        self.confirmed.append(f"type ({len(cmd.args['text'])} characters) (refused: too long for Windows Drive)")
        self.print(f"  REFUSED type of {len(cmd.args['text'])} characters: over {WINDOWS_DRIVE_TYPE_CHARS}")
        self._log("type_too_long", chars=len(cmd.args["text"]))
        self._finish_timing(timing)
        self._done_summary = None
        self._refused_turn = True
        self.interrupt("command rejected")
        if self._recoveries < MAX_RECOVERIES:
            self._recoveries += 1
            self.feedback.append(why)
        else:
            self.killswitch.trigger("command failed or denied")
        return True

    async def report(self, timing):
        cmd_id = timing.extra.get("cmd_id")
        if cmd_id is None:
            # Refused in the brain before it got a command id (a system
            # shortcut in Background mode, guide mode, a drawing past its
            # limit): the client never ran it, so there is nothing to time.
            # Outside dry-run such a line still gets an app-response watcher,
            # and report_updates used to crash the task here (public #1226).
            return
        c = timing.clocks()
        await self.executor.s.emit(
            "clock.report",
            cmd_id=cmd_id,
            obs=c["observation"],
            net=c["transport"],
            inf=c["inference"],
            line=c["line"],
            disp=c["dispatch"],
            app=c["app_response"],
            fb=c["feedback"],
        )

    async def report_updates(self):
        """Re-send clocks that gained app response or feedback since."""
        for t in self.timings:
            if t.app_response_t is not None and t.extra.get("reported") != (
                t.app_response_t,
                t.feedback_t,
            ):
                await self.report(t)
                t.extra["reported"] = (t.app_response_t, t.feedback_t)

    async def _turn(self, turn):
        model, quick = self.provider, False
        if self._only_confirms() and getattr(model, "ollama", False) and getattr(model, "think_off", None) is False:
            quick = model.think_off = True
        self._planned, self._typing_in = True, None
        ran, self._turn_no, self._skipped_same = len(self._raws), 0, False
        try:
            result = await super()._turn(turn)
        finally:
            self._planned = False
            # Skipped once is a hint; the reply after it is taken as meant.
            self._last_reply = [] if self._skipped_same else self._raws[ran:]
            if quick:
                model.think_off = False
        await self.report_updates()
        return result

    async def run(self, task):
        result = await super().run(task)
        await self.report_updates()
        return result

    async def raw(self, lines, *, named_task=None):
        frame = self.ring.newest()
        if not frame or not (lines or named_task):
            raise ValueError("need a frame and at least one command")
        # The table read for this frame, as a planner turn waits for it
        # (BrainLoop._turn): the client sends it just after the frame.
        table = await self.elements.wait_for(frame.seq, frame.width, frame.height) if self.elements else None
        if named_task:
            lines = named_actions(named_task, table) if table and table.frame_seq >= frame.seq else []
            if not lines:
                raise instant.InstantError("The named controls changed. No action was taken.")
        commands = [parse_line(line, width=frame.width, height=frame.height, elements=table) for line in lines]
        if getattr(table, "pointer", False):
            self.table = table
            commands = self._by_pointer(commands)
            lines = [c.raw for c in commands]
            for c in commands:
                if isinstance(c, Command):
                    c.part = True  # 55 is Five twice
        if any(not isinstance(c, Command) or "\n" in line or "\r" in line for c, line in zip(commands, lines)):
            why = "; ".join(getattr(c, "reason", "a line nobody knows") for c in commands if not isinstance(c, Command))
            raise ValueError(f"invalid command batch{': ' + why[:300] if why else ''}")
        self.task = named_task or "Direct commands"
        # Keys an earlier act holds down turn these lines into chords, as in a turn.
        self._planned_held = set(self.gate.held)
        with self.acting():
            try:
                for i, cmd in enumerate(commands, 1):
                    if self.elements:
                        # The gate names what a pixel click lands on from this
                        # table (`_plan`, then the name and dialog floors). A
                        # direct command has no task words for the offline
                        # decider to score, so without it a click on Send ran
                        # as an ordinary click (public #1573). Each line reads
                        # the table for the newest frame: an earlier line of
                        # the batch may have opened a dialog.
                        newest = self.ring.newest() or frame
                        self.table = await self.elements.wait_for(newest.seq, frame.width, frame.height)
                    t = self.clock.now()
                    await self._dispatch(cmd, ActionTiming(1, i, cmd.raw, frame.t, t, t, t, t), frame)
                    last = self.timings[-1].extra
                    if named_task and not self.cfg.dry_run:
                        via = "ax-value-verified" if cmd.verb == "el_type" else "ax-press"
                        if len(self.executor.receipts) != i or self.executor.receipts[-1] != via:
                            break
                    if self.interrupted.is_set() or last["verdict"] == "deny" and not last.get("soft"):
                        break
            finally:
                # MCP act, Live act and Insert end here, and the caller then goes
                # back to Listening: never leave the mouse button down.
                await self._let_go_bounded("direct commands ended")
        return self.confirmed

    async def _release_after_stalled_move(self):
        """The move back stalled: send `release mouse` without waiting for
        its acknowledgement. The client runs lines in order, so the button
        goes up after the move, where it went down."""
        s = self.executor.s
        frame = self.ring.newest()
        if s.local or frame is None:
            return
        s.serial += 1
        s.cmd_id = f"c_{s.serial:012d}"
        item = dict(cmd_id=s.cmd_id, line="release mouse", seq=frame.seq, frame_seq=frame.seq, mode=s.mode)
        await s.emit("computer.commands", cmds=[item])
