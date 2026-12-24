"""Programs of Windows that take requests from others (COM): Explorer, Word,
Excel. A hidden Windows PowerShell stays for a few minutes and does what
`host.ps1` knows, so that a request takes milliseconds and not a second."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from ..instant import InstantError

_REST_S = 600.0  # nothing asked for so long: it ends
_SCRIPT = Path(__file__).with_name("host.ps1")


class Refused(InstantError):
    """The program said no, or is not there. The text is a code or its words."""


class _Host:
    def __init__(self):
        self.proc: asyncio.subprocess.Process | None = None
        self.loop = None
        self.lock: asyncio.Lock | None = None
        self.at = 0.0
        self.n = 0
        self.rest: asyncio.Task | None = None

    async def _start(self) -> None:
        exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        path = str(_SCRIPT).replace("'", "''")
        self.proc = await asyncio.create_subprocess_exec(
            str(exe), "-NoLogo", "-NoProfile", "-NonInteractive", "-Sta", "-Command", f"& ([scriptblock]::Create([IO.File]::ReadAllText('{path}')))",
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, limit=2**24, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )  # fmt: skip
        async with asyncio.timeout(12):
            if b"ready" not in await self.proc.stdout.readline():
                raise InstantError("Windows PowerShell did not start, and I need it for that.")

    async def ask(self, fn: str, args: dict, most: float) -> object:
        loop = asyncio.get_running_loop()
        if self.loop is not loop:
            self.loop, self.lock, self.proc = loop, asyncio.Lock(), None
        async with self.lock:
            self.at = time.monotonic()
            if self.proc is None or self.proc.returncode is not None:
                await self._start()
                self.rest = loop.create_task(self._ends())
            self.n += 1
            line = json.dumps({"id": self.n, "fn": fn, "args": args}, ensure_ascii=False) + "\n"
            try:
                self.proc.stdin.write(line.encode("utf-8"))
                await self.proc.stdin.drain()
                async with asyncio.timeout(most):
                    reply = json.loads(await self.proc.stdout.readline())
            except (TimeoutError, ValueError, OSError) as exc:
                self.stop()
                raise Refused("busy") from exc
        if not reply.get("ok"):
            raise Refused(str(reply.get("error") or "refused")[:300])
        return reply.get("value")

    async def _ends(self) -> None:
        while self.proc is not None and self.proc.returncode is None:
            await asyncio.sleep(20)
            if time.monotonic() - self.at > _REST_S:
                self.stop()

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None and proc.returncode is None:
            proc.kill()


_host = _Host()


async def ask(fn: str, most: float = 8.0, **args) -> object:
    """What `fn` of host.ps1 answers. Refused: the program said no."""
    if sys.platform != "win32":
        raise InstantError("That works on Windows only.")
    return await _host.ask(fn, args, most)


def stop() -> None:
    _host.stop()
