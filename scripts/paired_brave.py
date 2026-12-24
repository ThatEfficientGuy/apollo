"""Run the rebuilt Windows CLI against a separate Brave profile.

Use the Python environment with Freefall dependencies. Pass the rebuilt
freefall-windows.exe path. Click the extension in the intended Brave window
to pair, then type requests here. Exit with a blank line. Close the isolated
browser before starting a second session. The profile stays under --state.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import threading
import winreg
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "clients" / "brave"
NAME = "org.freefall.local_bridge_v1"
KEY = "Software\\Google\\Chrome\\NativeMessagingHosts\\" + NAME


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def registration(folder):
    """Bind only the unpacked extension at this path. Never replace an existing host."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY):
            raise RuntimeError("Native host already registered. Close the previous session first.")
    except FileNotFoundError:
        pass
    digest = hashlib.sha256(str(EXT).encode("utf-16le")).hexdigest()[:32]
    extension = "".join(chr(97 + int(c, 16)) for c in digest)
    command = folder / "host.cmd"
    manifest = folder / "manifest.json"
    if any(c in str(ROOT) + sys.executable for c in "%!\r\n"):
        raise ValueError("Use a project and interpreter path without command expansions.")
    command.write_text(f'@echo off\n"{sys.executable}" -I -B "{EXT / "host.py"}"\n', encoding="ascii")
    manifest.write_text(
        json.dumps(
            dict(
                name=NAME,
                path=str(command),
                description="Apollo local Brave session",
                type="stdio",
                allowed_origins=[f"chrome-extension://{extension}/"],
            )
        ),
        encoding="utf8",
    )
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(manifest))
    try:
        yield
    finally:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            own = winreg.QueryValueEx(key, "")[0] == str(manifest)
        if own:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)


def run(args, folder):
    address = port()
    env = dict(
        os.environ,
        FREEFALL_PROVIDER="ollama:qwen3.5:9b",
        FREEFALL_DECIDER="local",
        FREEFALL_DATA_DIR=str(folder / "data"),
    )
    brain = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            "import runpy,sys;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('freefall.cli',run_name='__main__')",
            str(ROOT / "src"),
            "serve",
            "--port",
            str(address),
            "--only-named-hosted",
        ],
        env=env,
    )
    try:
        for _ in range(100):
            if brain.poll() is not None:
                raise RuntimeError("Could not start the isolated brain")
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1", address)) == 0:
                    break
            time.sleep(0.1)
        else:
            raise RuntimeError("Brain startup timed out")
        env.update(
            FREEFALL_PAIR_OWNER=str(os.getpid()),
            FREEFALL_PAIR_KEY=secrets.token_hex(32),
            FREEFALL_PAIR_PORT=str(port()),
        )
        browser = subprocess.Popen(
            [
                args.browser,
                f"--user-data-dir={args.state / 'profile'}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-mode",
                f"--load-extension={EXT}",
                "about:blank",
            ],
            env=env,
        )
        env["FREEFALL_PAIR_PID"] = str(browser.pid)
        print("Click Apollo local browser bridge in the isolated Brave extensions menu. Keep it visible.")
        while request := input("Ask Apollo (blank to exit)> ").strip():
            if browser.poll() is not None or brain.poll() is not None:
                raise RuntimeError("The isolated browser or brain exited")
            result = subprocess.run(
                [
                    args.client,
                    "--brain",
                    f"ws://127.0.0.1:{address}/v1/session",
                    "--mode",
                    "background",
                    "--private",
                    "brave",
                    "--text",
                    request,
                ],
                env=env,
            )
            if result.returncode:
                print("Request did not complete. Check the browser pairing and the workspace.")
    finally:
        brain.terminate()
        brain.wait(timeout=10)


def desktop_session(args, folder):
    """Give the desktop client a private channel. The pipe closing revokes the session."""
    key = secrets.token_hex(32)
    address = port()
    env = dict(os.environ, FREEFALL_PAIR_OWNER=str(os.getpid()), FREEFALL_PAIR_KEY=key, FREEFALL_PAIR_PORT=str(address))
    browser = subprocess.Popen(
        [
            args.browser,
            f"--user-data-dir={args.state / 'profile'}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-mode",
            "--disable-sync",
            f"--load-extension={EXT}",
            "about:blank",
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    stop = threading.Event()

    def wait_for_parent():
        try:
            os.read(sys.stdin.fileno(), 1)
        finally:
            stop.set()

    threading.Thread(target=wait_for_parent, daemon=True).start()
    print(json.dumps(dict(pid=browser.pid, port=address, key=key)), flush=True)
    previous = None
    while browser.poll() is None and not stop.wait(1):
        ready = False
        try:
            with socket.create_connection(("127.0.0.1", address), timeout=0.5) as peer:
                peer.sendall((key[:32] + "\n").encode())
                with peer.makefile("rb") as stream:
                    reply = stream.readline(128).split()
                    if reply[:2] == [key[32:].encode(), str(browser.pid).encode()]:
                        peer.sendall(b"ping\n")
                        ready = stream.read(1) == b"1"
        except OSError:
            pass
        if ready != previous:
            print("paired" if ready else "waiting", flush=True)
            previous = ready
    if not stop.is_set():
        print("closed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=Path, nargs="?")
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--browser", default=r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe")
    args = parser.parse_args()
    args.state = args.state.resolve()
    folder = args.state / secrets.token_hex(12)
    folder.mkdir(parents=True)
    if not args.client and not args.desktop:
        parser.error("supply a CLI executable or --desktop")
    with registration(folder):
        if args.desktop:
            desktop_session(args, folder)
        else:
            run(args, folder)
