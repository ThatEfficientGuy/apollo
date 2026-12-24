"""Windows on a normal Windows 10 or 11, without the GlazeWM window manager.

`run` takes the few fixed GlazeWM commands that windows_tasks.py uses and
answers in the same shape, through Windows itself. Workspaces are the virtual
desktops of Windows. Windows lets no program move another program's window to
another desktop, nor touch one that runs as administrator: both are said."""

from __future__ import annotations

import ctypes
import re
import sys
import time
import uuid
from ctypes import wintypes as wt
from pathlib import PureWindowsPath

from ..instant import InstantError

_IDS = uuid.UUID("6f6b1c1e-6b8e-4c57-9c1a-0b1a4a1b7a55")
_DESKTOPS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops"
_SW_MAXIMIZE, _SW_MINIMIZE, _SW_RESTORE = 3, 6, 9
_WM_CLOSE = 0x10
_apis = None


def window_id(handle: int) -> str:
    return str(uuid.uuid5(_IDS, str(int(handle))))


def _api():
    """user32, kernel32 and dwmapi of our own: argument types set on the
    shared ones would change them for every other module."""
    global _apis
    if _apis is None:
        if sys.platform != "win32":
            raise InstantError("Windows can only be managed on Windows.")
        u, k, d = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "kernel32", "dwmapi"))
        for f in (u.IsWindow, u.IsWindowVisible, u.IsIconic, u.IsZoomed, u.GetWindowTextLengthW, u.BringWindowToTop, u.SetForegroundWindow):
            f.argtypes = [wt.HWND]
        u.GetWindow.argtypes, u.GetWindow.restype = [wt.HWND, wt.UINT], wt.HWND
        u.GetAncestor.argtypes, u.GetAncestor.restype = [wt.HWND, wt.UINT], wt.HWND
        u.GetForegroundWindow.restype = wt.HWND
        u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
        u.GetWindowTextW.argtypes = u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
        u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        u.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        u.ShowWindowAsync.argtypes = [wt.HWND, ctypes.c_int]
        u.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        u.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
        u.MonitorFromWindow.argtypes, u.MonitorFromWindow.restype = [wt.HWND, wt.DWORD], wt.HMONITOR
        u.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.c_void_p]
        u.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
        d.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
        k.OpenProcess.argtypes, k.OpenProcess.restype = [wt.DWORD, wt.BOOL, wt.DWORD], wt.HANDLE
        k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
        k.CloseHandle.argtypes = [wt.HANDLE]
        _apis = u, k, d
    return _apis


def _physical() -> None:
    """Places in real pixels, as the screenshot has them, on a scaled screen too."""
    try:
        f = _api()[0].SetThreadDpiAwarenessContext
        f.argtypes, f.restype = [ctypes.c_void_p], ctypes.c_void_p
        f(ctypes.c_void_p(-4))
    except AttributeError:
        pass  # before Windows 10 1607


def _text(call, handle: int, size: int = 512) -> str:
    buffer = ctypes.create_unicode_buffer(size)
    call(handle, buffer, size)
    return buffer.value


def _program(handle: int) -> str:
    u, k, _ = _api()
    pid = wt.DWORD()
    u.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    process = k.OpenProcess(0x1000, False, pid.value)  # only its name: also given for an administrator's
    if not process:
        return ""
    try:
        size, buffer = wt.DWORD(1024), ctypes.create_unicode_buffer(1024)
        return PureWindowsPath(buffer.value).stem if k.QueryFullProcessImageNameW(process, 0, buffer, ctypes.byref(size)) else ""
    finally:
        k.CloseHandle(process)


def _attribute(handle: int, which: int, into) -> bool:
    return _api()[2].DwmGetWindowAttribute(handle, which, ctypes.byref(into), ctypes.sizeof(into)) == 0


def _handles() -> list[int]:
    u, found = _api()[0], []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(handle, _):
        found.append(int(handle))
        return True

    u.EnumWindows(each, 0)
    return found


def _on_taskbar(handle: int) -> bool:
    """A window as the user counts them: those with a button on the taskbar."""
    u = _api()[0]
    if not u.IsWindowVisible(handle) or not u.GetWindowTextLengthW(handle):
        return False
    style = u.GetWindowLongW(handle, -20)
    if style & 0x80 or style & 0x08000000 and not style & 0x40000:  # tool window; never takes the keyboard
        return False
    return not u.GetWindow(handle, 4) or bool(style & 0x40000)


def windows() -> list[dict]:
    _physical()
    u = _api()[0]
    front = u.GetForegroundWindow()
    front = u.GetAncestor(front, 3) if front else None
    rows = []
    for handle in _handles():
        if not _on_taskbar(handle):
            continue
        cloaked = wt.DWORD()
        _attribute(handle, 14, cloaked)
        away = False
        if cloaked.value:
            # Another desktop, or a Store app Windows keeps asleep out of sight.
            if desktop_of(handle) in (None, current()):
                continue
            away = True
        rect = wt.RECT()
        if not _attribute(handle, 9, rect):
            u.GetWindowRect(handle, ctypes.byref(rect))
        kind = "minimized" if u.IsIconic(handle) else "fullscreen" if u.IsZoomed(handle) else "floating"
        rows.append(
            {
                "type": "window", "id": window_id(handle), "handle": handle, "processName": _program(handle), "className": _text(u.GetClassNameW, handle), "title": _text(u.GetWindowTextW, handle),
                "x": rect.left, "y": rect.top, "width": rect.right - rect.left, "height": rect.bottom - rect.top,
                "hasFocus": handle == front, "state": {"type": kind}, "displayState": "hidden" if away else "shown",
            }
        )  # fmt: skip
    return rows


# ------------------------------------------------------------ virtual desktops


def _registry(name: str) -> bytes:
    import winreg

    session = wt.DWORD()
    _api()[1].ProcessIdToSessionId(_api()[1].GetCurrentProcessId(), ctypes.byref(session))
    # The one in front is kept per session on Windows 10, with the others on 11.
    for path in (_DESKTOPS, rf"Software\Microsoft\Windows\CurrentVersion\Explorer\SessionInfo\{session.value}\VirtualDesktops"):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                value = winreg.QueryValueEx(key, name)[0]
                if isinstance(value, bytes) and value:
                    return value
        except OSError:
            continue
    return b""


def desktops() -> list[bytes]:
    ids = _registry("VirtualDesktopIDs")
    return [ids[i : i + 16] for i in range(0, len(ids) - 15, 16)] or [b""]


def current() -> bytes:
    """The desktop in front. Never used: it is the only one."""
    now, known = _registry("CurrentVirtualDesktop"), desktops()
    return now if now in known else known[0]


class _Guid(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]

    @classmethod
    def of(cls, text: str):
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


def desktop_of(handle: int) -> bytes | None:
    """The desktop a window is on, asked of Windows (IVirtualDesktopManager)."""
    ole = ctypes.WinDLL("ole32")
    ole.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    started = ole.CoInitializeEx(None, 0) in (0, 1)
    manager = ctypes.c_void_p()
    try:
        made = ole.CoCreateInstance(ctypes.byref(_Guid.of("aa509086-5ca9-4c25-8f95-589d3c07b48a")), None, 1, ctypes.byref(_Guid.of("a5cd92ff-29be-454c-8d04-d82879fb3f1b")), ctypes.byref(manager))
        if made != 0 or not manager:
            return None
        table = ctypes.cast(ctypes.cast(manager, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        found = _Guid()
        ask = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wt.HWND, ctypes.c_void_p)(table[4])
        ok = ask(manager, handle, ctypes.byref(found)) == 0
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(manager)
        value = bytes(found.bytes)
        return value if ok and any(value) else None
    finally:
        if started:
            ole.CoUninitialize()


def workspaces() -> list[dict]:
    known, now, rows = desktops(), current(), windows()
    out = [{"type": "workspace", "name": str(i + 1), "hasFocus": d == now, "children": []} for i, d in enumerate(known)]
    for row in rows:
        where = now if row["displayState"] == "shown" else desktop_of(row["handle"])
        if where in known:
            out[known.index(where)]["children"].append({"id": row["id"]})
    return out


def _keys(*codes: int) -> None:
    """Hold them all, then let go, as Windows' own shortcut for a desktop."""
    u = _api()[0]
    for code in codes:
        u.keybd_event(code, 0, 1 if code in (0x25, 0x27, 0x5B) else 0, 0)
    for code in reversed(codes):
        u.keybd_event(code, 0, 2 | (1 if code in (0x25, 0x27, 0x5B) else 0), 0)


_was = b""  # the desktop he left last


def before() -> str:
    """The number of the desktop before this one, "" when he did not change it."""
    known = desktops()
    return str(known.index(_was) + 1) if _was in known else ""


def _changed(count: int, most: float = 1.5) -> bool:
    until = time.monotonic() + most
    while len(desktops()) == count and time.monotonic() < until:
        time.sleep(0.03)
    return len(desktops()) != count


def add() -> None:
    """A new desktop, which Windows also goes to."""
    count = len(desktops())
    _keys(0x11, 0x5B, 0x44)
    if not _changed(count):
        raise InstantError("Windows did not make a new desktop.")


def remove() -> None:
    """The desktop in front goes, its windows move to the one beside it."""
    count = len(desktops())
    _keys(0x11, 0x5B, 0x73)
    if not _changed(count):
        raise InstantError("Windows did not close that desktop.")


def go_to_desktop(number: str) -> None:
    global _was
    known = desktops()
    wanted = int(number) - 1
    if not 0 <= wanted < len(known):
        n = len(known)
        raise InstantError(f"You have {n} desktop{'s' if n > 1 else ''}. Windows key + Tab lets you add one.")
    left = current()
    for _ in range(len(known)):
        here = known.index(current())
        if here == wanted:
            _was = left if left != known[wanted] else _was
            return
        _keys(0x11, 0x5B, 0x27 if wanted > here else 0x25)
        until = time.monotonic() + 1.0
        while known.index(current()) == here and time.monotonic() < until:
            time.sleep(0.03)
        if known.index(current()) == here:
            raise InstantError("Windows did not switch desktops.")


# ------------------------------------------------------------------ one window


def _refused(handle: int, what: str) -> InstantError:
    name = _program(handle) or "That program"
    return InstantError(f"{'Task Manager' if name.casefold() == 'taskmgr' else name} runs as administrator, and Windows does not let me {what} it. You have to do that one.")


def close(handle: int) -> None:
    """As its own X does: it may still ask to save."""
    if not _api()[0].PostMessageW(handle, _WM_CLOSE, 0, 0):
        if ctypes.get_last_error() == 5:
            raise _refused(handle, "close")
        raise InstantError("Windows did not pass that on. The window may be gone.")


def show(handle: int, how: int) -> None:
    ctypes.set_last_error(0)
    if not _api()[0].ShowWindowAsync(handle, how) and ctypes.get_last_error() == 5:
        raise _refused(handle, "change")


def focus(handle: int) -> None:
    u, k, _ = _api()
    if u.IsIconic(handle):
        show(handle, _SW_RESTORE)

    def arrived(most: float) -> bool:
        until = time.monotonic() + most
        while u.GetForegroundWindow() != handle:
            if time.monotonic() > until:
                return False
            time.sleep(0.01)
        return True

    if u.SetForegroundWindow(handle) and arrived(0.3):
        return
    # Windows gives the front only to the program the user is in.
    front, me = u.GetWindowThreadProcessId(u.GetForegroundWindow(), None), k.GetCurrentThreadId()
    if front and front != me and u.AttachThreadInput(me, front, True):
        try:
            u.BringWindowToTop(handle)
            u.SetForegroundWindow(handle)
        finally:
            u.AttachThreadInput(me, front, False)
    if not arrived(0.4):
        raise InstantError("Windows did not bring it to the front.")


class _Monitor(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("all", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]


def half(handle: int, side: str) -> None:
    """The left or right half of its screen, without the taskbar."""
    _physical()
    u = _api()[0]
    if u.IsIconic(handle) or u.IsZoomed(handle):
        show(handle, _SW_RESTORE)
        until = time.monotonic() + 0.6
        while (u.IsIconic(handle) or u.IsZoomed(handle)) and time.monotonic() < until:
            time.sleep(0.02)
    info = _Monitor(size=ctypes.sizeof(_Monitor))
    u.GetMonitorInfoW(u.MonitorFromWindow(handle, 2), ctypes.byref(info))
    work, outer, seen = info.work, wt.RECT(), wt.RECT()
    u.GetWindowRect(handle, ctypes.byref(outer))
    if not _attribute(handle, 9, seen):
        seen = outer
    # Windows 10 and 11 draw an invisible edge around a window: it goes outside.
    width = (work.right - work.left) // 2
    x = work.left if side == "left" else work.left + width
    left, right, bottom, top = seen.left - outer.left, outer.right - seen.right, outer.bottom - seen.bottom, seen.top - outer.top
    if not u.SetWindowPos(handle, None, x - left, work.top - top, width + left + right, work.bottom - work.top + top + bottom, 0x4 | 0x10):
        raise _refused(handle, "move") if ctypes.get_last_error() == 5 else InstantError("Windows did not move it.")


def resize(handle: int, side: str, by: float) -> None:
    """Wider, narrower, taller or shorter, around its middle, on its screen."""
    _physical()
    u = _api()[0]
    if u.IsZoomed(handle):
        show(handle, _SW_RESTORE)
        time.sleep(0.15)
    info, now = _Monitor(size=ctypes.sizeof(_Monitor)), wt.RECT()
    u.GetMonitorInfoW(u.MonitorFromWindow(handle, 2), ctypes.byref(info))
    u.GetWindowRect(handle, ctypes.byref(now))
    work, w, h = info.work, now.right - now.left, now.bottom - now.top
    new_w = max(320, min(round(w * by), work.right - work.left)) if side == "width" else w
    new_h = max(200, min(round(h * by), work.bottom - work.top)) if side == "height" else h
    x = min(max(work.left, now.left - (new_w - w) // 2), work.right - new_w)
    y = min(max(work.top, now.top - (new_h - h) // 2), work.bottom - new_h)
    if not u.SetWindowPos(handle, None, x, y, new_w, new_h, 0x4 | 0x10):
        raise _refused(handle, "resize") if ctypes.get_last_error() == 5 else InstantError("Windows did not resize it.")


def _handle(target: str) -> int:
    for handle in _handles():
        if window_id(handle) == target:
            return handle
    raise InstantError("That window is gone. Nothing was done.")


def run(*args: str) -> dict:
    """One GlazeWM command, done by Windows. Anything else is refused."""
    match args:
        case ("query", "windows"):
            return {"windows": windows()}
        case ("query", "workspaces"):
            return {"workspaces": workspaces()}
        case ("command", "focus", "--workspace", number) if re.fullmatch("[0-9]", number):
            go_to_desktop(number)
        case ("command", "focus", "--container-id", target):
            focus(_handle(target))
        case ("command", "--id", target, "close"):
            close(_handle(target))
        case ("command", "--id", target, "set-minimized"):
            show(_handle(target), _SW_MINIMIZE)
        case ("command", "--id", target, "toggle-minimized"):
            handle = _handle(target)
            show(handle, _SW_RESTORE if _api()[0].IsIconic(handle) else _SW_MINIMIZE)
        case ("command", "--id", target, "set-fullscreen", "--maximized=true"):
            show(_handle(target), _SW_MAXIMIZE)
        case ("command", "--id", target, "set-tiling"):
            show(_handle(target), _SW_RESTORE)
        case ("command", "--id", target, "move", "--direction", ("left" | "right") as side):
            half(_handle(target), side)
        case ("command", "--id", _, "move", "--workspace", number):
            raise InstantError(f"Windows does not let me move another program's window to desktop {number}. Windows key + Tab lets you drag it there.")
        case _:
            raise InstantError("I can't do that with windows here.")
    return {}


def running(program: str) -> bool:
    """Whether a program with this file name runs."""
    return any(name.casefold() == program.casefold() for name in programs().values())


def programs() -> dict[int, str]:
    """{process: its file name} of all that runs."""

    class Entry(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("usage", wt.DWORD), ("pid", wt.DWORD), ("heap", ctypes.c_size_t), ("module", wt.DWORD), ("threads", wt.DWORD), ("parent", wt.DWORD), ("priority", wt.LONG), ("flags", wt.DWORD), ("file", ctypes.c_wchar * 260)]

    k = ctypes.WinDLL("kernel32")
    k.CreateToolhelp32Snapshot.restype = wt.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wt.HANDLE, ctypes.c_void_p]
    k.CloseHandle.argtypes = [wt.HANDLE]
    shot = k.CreateToolhelp32Snapshot(2, 0)
    entry, found = Entry(size=ctypes.sizeof(Entry)), {}
    try:
        more = k.Process32FirstW(shot, ctypes.byref(entry))
        while more:
            found[entry.pid] = entry.file
            more = k.Process32NextW(shot, ctypes.byref(entry))
        return found
    finally:
        k.CloseHandle(shot)
