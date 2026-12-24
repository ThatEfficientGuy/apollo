"""Native messaging for an explicitly paired Brave process. No persistent listener."""

import ctypes
import json
import threading
import os
import socket
import struct
import sys
from ctypes import wintypes


def browser():
    # On Windows Brave may launch a cmd wrapper before the native host.
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    parent = os.getppid()
    for _ in range(3):
        handle = wintypes.HANDLE(k.OpenProcess(0x1400, False, parent))
        if not handle:
            break
        try:
            path = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(path))
            if not k.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
                break
            name = os.path.basename(path.value).lower()
            if name == "brave.exe":
                times = (ctypes.c_ulonglong * 4)()
                if k.GetProcessTimes(handle, *(ctypes.byref(times, 8 * i) for i in range(4))):
                    return parent, times[0]
                break
            if name not in ("cmd.exe", "python.exe"):
                break
            info = (ctypes.c_size_t * 6)()
            if ctypes.WinDLL("ntdll").NtQueryInformationProcess(handle, 0, info, ctypes.sizeof(info), None):
                break
            parent = info[5]
        finally:
            k.CloseHandle(handle)
    raise RuntimeError("No parent Brave process")


def watch_session(pid):
    # A native host launched through cmd can outlive the browser pipe on
    # Windows. Treat either owner exiting as revocation, even during a read.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    owners = {pid, os.getppid(), int(os.environ["FREEFALL_PAIR_OWNER"])}
    handles = (wintypes.HANDLE * len(owners))(*(kernel.OpenProcess(0x100000, False, n) for n in owners))
    if not all(handles):
        raise RuntimeError("Pairing owner unavailable")

    def wait():
        kernel.WaitForMultipleObjects(len(handles), handles, False, 0xFFFFFFFF)
        # This process owns only transient sockets and browser pipes.
        os._exit(0)

    threading.Thread(target=wait, daemon=True).start()


def main():
    pid, created = browser()
    watch_session(pid)
    token = os.environ["FREEFALL_PAIR_KEY"]
    if len(token) != 64 or not all(c in "0123456789abcdef" for c in token):
        raise ValueError("Invalid pairing key")
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        server.bind(("127.0.0.1", int(os.environ["FREEFALL_PAIR_PORT"])))
        server.listen(1)
        while True:
            with server.accept()[0] as peer:
                peer.settimeout(2)
                try:
                    stream = peer.makefile("rb")
                    if stream.readline(66) != (token[:32] + "\n").encode():
                        continue
                    peer.sendall(f"{token[32:]} {pid} {created}\n".encode())
                    data = stream.readline(16384)
                    if not data.endswith(b"\n"):
                        continue
                    request = data.decode("utf8").rstrip("\n")
                    if request == "ping":
                        message = {"kind": "ping"}
                    elif request.lower().startswith(("https://", "http://")):
                        message = {"kind": "open", "url": request}
                    else:
                        parts = request.split("\t")
                        if len(parts) != 3 or parts[0] not in ("fill", "press"):
                            continue
                        message = {
                            "kind": parts[0],
                            "label": bytes.fromhex(parts[1]).decode(),
                            "text": bytes.fromhex(parts[2]).decode(),
                        }
                except (OSError, ValueError):
                    continue
                payload = json.dumps(message).encode()
                sys.stdout.buffer.write(struct.pack("<I", len(payload)) + payload)
                sys.stdout.buffer.flush()
                header = sys.stdin.buffer.read(4)
                if len(header) != 4:
                    return
                (size,) = struct.unpack("<I", header)
                if size > 256:
                    return
                response = json.loads(sys.stdin.buffer.read(size))
                try:
                    peer.sendall(b"1" if response.get("verified") is True else b"0")
                except OSError:
                    # A cancelled command must never be retried.
                    continue


if __name__ == "__main__":
    main()
