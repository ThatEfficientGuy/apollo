"""One typed or spoken request. No scripts, paths, arbitrary arguments or network access."""

import asyncio
import ctypes
import mmap
import os
import re
import secrets
import sys

from ..instant import InstantError

_REQUEST = re.compile(
    r"(?:(?:okay|ok|hey|freefall|apollo|so|please|in blender|on blender|blender|can you|could you|i want you to) )*"
    r"(?:(?:remove|delete|take) (?:the |this |my )?(?:default |selected )?cube "
    r"(?:(?:inside|in) blender )?and "
    r"(?:replace it (?:with|to|by)|put|add|create|insert)|"
    r"(?:replace|change|turn) (?:the |this |my )?(?:default |selected )?cube (?:with|to|into|by)) "
    r"(?:a |an |the )?(?:uv )?sphere(?: instead| in its place)?(?: in blender)?(?: like replace the cube)?(?: please)?"
)


def matches(text):
    if len(text)>256 or "\n" in text:
        return False
    phrase = " ".join(re.sub(r"[,!.?]", " ", text.casefold()).split())
    if re.search(r"\btake (?:the |this |my )?(?:default |selected )?cube\b",phrase) and "replace" not in phrase:
        return False
    return bool(_REQUEST.fullmatch(phrase))


def foreground_blender():
    if sys.platform != "win32":
        return None
    from ctypes import wintypes as w

    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    u.GetForegroundWindow.restype = w.HWND
    u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    pid = w.DWORD()
    u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
    k.OpenProcess.restype = w.HANDLE
    handle = k.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return None
    try:
        path = ctypes.create_unicode_buffer(32768)
        size = w.DWORD(len(path))
        if k.QueryFullProcessImageNameW(w.HANDLE(handle), 0, path, ctypes.byref(size)):
            if os.path.basename(path.value).lower() == "blender.exe":
                return pid.value
    finally:
        k.CloseHandle(w.HANDLE(handle))
    return None


async def request(session):
    """Hold a temporary request only while a permitted Drive task is alive."""
    if (
        session.mode != "drive"
        or not session.owner
        or not session.consent
        or session.local
        or session.target_app
        or session.platform != "windows"
    ):
        raise InstantError("Use a direct Drive request with Blender in front. No scene changes made.")
    pid = foreground_blender()
    if not pid:
        raise InstantError("Bring Blender to the front, select the default cube and use push to talk.")
    token = secrets.token_bytes(16)
    with mmap.mmap(-1, 32, tagname=rf"Local\Freefall.Cube.{pid}") as channel:
        if channel[0]:
            raise InstantError("Blender already has a pending request.")
        channel[1:17] = token
        channel[0] = 1
        try:
            await session.emit("say", text="Confirm the cube replacement in Blender. Esc cancels.")
            for n in range(300):
                await asyncio.sleep(0.1)
                state = channel[0]
                if state == 3:
                    return "Replaced the selected cube with a UV sphere. Ctrl+Z in Blender undoes it."
                if state == 4:
                    raise InstantError("Cancelled in Blender.")
                if state == 5:
                    raise InstantError("Select only the original default Cube in Object Mode. Nothing was changed.")
                if state == 6:
                    raise InstantError("Blender could not complete the replacement. Check the scene.")
                if n >= 45 and state == 1:
                    raise InstantError("Blender did not respond. Restart Blender to load the Freefall integration.")
                if session.guard_tripped() or session.stopping or foreground_blender() != pid:
                    raise InstantError("Blender lost focus or the request stopped. Check the scene.")
            raise InstantError("Blender confirmation expired.")
        finally:
            channel[0] = 0
