"""“Open Godot” on an empty workspace: Windows starts it, GlazeWM puts its
window on another workspace, and nobody sees anything (measured 2026-12-24, 2
of 3 times). So what was opened is looked for a little longer, beside
everything else, and brought to the workspace that is shown."""

from __future__ import annotations

import asyncio
import uuid

from ..instant import InstantError
from . import windows_tasks as tasks

MOST_S, STEP_S = 14.0, 0.4


def _shown(spaces) -> list[str]:
    return sorted(w["name"] for w in spaces if w.get("isDisplayed", w.get("hasFocus")))


async def watch(session, name: str, job) -> bool:
    """True: a window that was out of sight is on the screen now."""
    if not await asyncio.to_thread(tasks.tiles):
        return False
    try:
        where, there = _shown(await tasks.spaces()), {w["id"] for w in await tasks.windows()}
        waited, hidden = 0.0, 0
        while waited < MOST_S:
            await asyncio.sleep(STEP_S)
            waited += STEP_S
            if session.job is not job or _shown(await tasks.spaces()) != where:
                return False  # the user went on, or looks elsewhere: nothing is moved behind his back
            rows = await tasks.windows()
            mine = tasks.find(rows, name)[0]
            if any(tasks.seen(w) and not tasks.cloaked(w) for w in mine):
                if any(w["id"] not in there for w in mine) or waited > 3:
                    return False  # it is on the screen
                continue
            hidden = hidden + 1 if mine else 0
            if hidden < 2:  # a splash screen comes and goes
                continue
            new = [w for w in mine if w["id"] not in there]
            window = (new or mine)[-1]
            tasks.check(session)
            if new and window.get("state", {}).get("type") != "minimized":
                await tasks.cli("command", "--id", str(uuid.UUID(window["id"])), "move", "--workspace", where[0])
            await tasks.bring_up(next((w for w in await tasks.windows() if w["id"] == window["id"]), window))
            return True
    except (InstantError, KeyError, ValueError, OSError):
        return False
    return False
