"""Windows: may a file or folder be changed only by this user and the system?

The macOS and Linux check (`chatgpt._safe_owner`) reads the owner and the
mode bits. Windows has neither; it has an owner SID and an access control
list (DACL). A path is trusted when:

- its owner is this user, SYSTEM, the Administrators group or TrustedInstaller
  (anyone else who owns it can rewrite its permissions), and
- no access-allowed entry in its DACL gives any other account a right that
  can change it: write or append data (for a folder: add a file or folder),
  delete it or a child, write its attributes, or change its permissions or
  owner (also through GENERIC_WRITE, GENERIC_ALL or MAXIMUM_ALLOWED).

Entries that only pass down to new children (INHERIT_ONLY) do not apply to
the path itself and are skipped; deny entries never widen access. A missing
DACL (everyone may do anything), an entry this code cannot read, or any API
failure means "not trusted": the check fails closed.

Only ctypes and the Windows API: no pywin32 module, so the MSI's trimmed
brain (pywin32 reduced to what mcp imports) runs it too.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Well-known SIDs that can already act as the system.
SYSTEM = "S-1-5-18"
ADMINISTRATORS = "S-1-5-32-544"
TRUSTED_INSTALLER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"

# Rights that let an account change what runs.
_WRITE_RIGHTS = (
    0x0002  # FILE_WRITE_DATA / FILE_ADD_FILE
    | 0x0004  # FILE_APPEND_DATA / FILE_ADD_SUBDIRECTORY
    | 0x0010  # FILE_WRITE_EA
    | 0x0040  # FILE_DELETE_CHILD
    | 0x0100  # FILE_WRITE_ATTRIBUTES
    | 0x00010000  # DELETE
    | 0x00040000  # WRITE_DAC
    | 0x00080000  # WRITE_OWNER
    | 0x02000000  # MAXIMUM_ALLOWED
    | 0x10000000  # GENERIC_ALL
    | 0x40000000  # GENERIC_WRITE
)
_INHERIT_ONLY = 0x08
_ACCESS_ALLOWED = 0x0
_ACCESS_ALLOWED_CALLBACK = 0x9
# Allow entries whose SID sits at a variable offset (object ACEs): not parsed,
# so any write right in them fails closed.
_ACCESS_ALLOWED_OBJECT_TYPES = (0x5, 0xB)
_DENY_TYPES = (0x1, 0x6, 0xA, 0xC)


def available() -> bool:
    """Whether this check can run (Windows with advapi32)."""
    if sys.platform != "win32":
        return False
    try:
        _api()
    except OSError:
        return False
    return True


_API = None


def _api():
    global _API
    if _API is None:
        import ctypes
        from ctypes import wintypes

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
        advapi32.GetNamedSecurityInfoW.argtypes = (
            wintypes.LPCWSTR,
            ctypes.c_int,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
        )
        advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
        advapi32.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR))
        advapi32.GetAclInformation.restype = wintypes.BOOL
        advapi32.GetAclInformation.argtypes = (ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_int)
        advapi32.GetAce.restype = wintypes.BOOL
        advapi32.GetAce.argtypes = (ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p))
        advapi32.IsValidSid.restype = wintypes.BOOL
        advapi32.IsValidSid.argtypes = (ctypes.c_void_p,)
        advapi32.OpenProcessToken.restype = wintypes.BOOL
        advapi32.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
        advapi32.GetTokenInformation.restype = wintypes.BOOL
        advapi32.GetTokenInformation.argtypes = (
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
        )
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        _API = (ctypes, wintypes, advapi32, kernel32)
    return _API


def _sid_string(sid) -> str | None:
    ctypes, wintypes, advapi32, kernel32 = _api()
    if not sid or not advapi32.IsValidSid(sid):
        return None
    out = wintypes.LPWSTR()
    if not advapi32.ConvertSidToStringSidW(sid, ctypes.byref(out)):
        return None
    try:
        return out.value
    finally:
        kernel32.LocalFree(out)


_USER: str | None = None


def current_user_sid() -> str | None:
    """This process's user SID (S-1-5-21-...), or None."""
    global _USER
    if _USER is not None:
        return _USER
    ctypes, wintypes, advapi32, kernel32 = _api()
    token = wintypes.HANDLE()
    token_query, token_user = 0x0008, 1
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), token_query, ctypes.byref(token)):
        return None
    try:
        size = wintypes.DWORD()
        advapi32.GetTokenInformation(token, token_user, None, 0, ctypes.byref(size))
        if not size.value:
            return None
        buf = ctypes.create_string_buffer(size.value)
        if not advapi32.GetTokenInformation(token, token_user, buf, size, ctypes.byref(size)):
            return None
        # TOKEN_USER { SID_AND_ATTRIBUTES User { PSID Sid; DWORD Attributes } }
        sid = ctypes.c_void_p.from_buffer(buf).value
        _USER = _sid_string(sid)
        return _USER
    finally:
        kernel32.CloseHandle(token)


def trusted_sids() -> frozenset[str]:
    user = current_user_sid()
    return frozenset(s for s in (user, SYSTEM, ADMINISTRATORS, TRUSTED_INSTALLER) if s)


def security(path: Path) -> tuple[str, list[tuple[int, int, int, str | None]]] | None:
    """(owner SID, [(ace type, ace flags, access mask, SID or None)]) of `path`,
    or None when it cannot be read or has no DACL."""
    ctypes, wintypes, advapi32, kernel32 = _api()
    owner, dacl, sd = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    se_file_object, owner_info, dacl_info = 1, 0x1, 0x4
    err = advapi32.GetNamedSecurityInfoW(
        str(path),
        se_file_object,
        owner_info | dacl_info,
        ctypes.byref(owner),
        None,
        ctypes.byref(dacl),
        None,
        ctypes.byref(sd),
    )
    if err != 0:
        return None
    try:
        owner_sid = _sid_string(owner.value)
        if owner_sid is None or not dacl.value:
            return None  # no DACL: everyone has every right

        class SizeInfo(ctypes.Structure):
            _fields_ = [
                ("AceCount", wintypes.DWORD),
                ("AclBytesInUse", wintypes.DWORD),
                ("AclBytesFree", wintypes.DWORD),
            ]

        info = SizeInfo()
        acl_size_information = 2
        if not advapi32.GetAclInformation(dacl, ctypes.byref(info), ctypes.sizeof(info), acl_size_information):
            return None
        aces = []
        for i in range(info.AceCount):
            ace = ctypes.c_void_p()
            if not advapi32.GetAce(dacl, i, ctypes.byref(ace)):
                return None
            # ACE_HEADER { BYTE AceType; BYTE AceFlags; WORD AceSize }, then DWORD Mask.
            ace_type = ctypes.c_ubyte.from_address(ace.value).value
            flags = ctypes.c_ubyte.from_address(ace.value + 1).value
            mask = ctypes.c_uint32.from_address(ace.value + 4).value
            sid = None
            if ace_type in (_ACCESS_ALLOWED, _ACCESS_ALLOWED_CALLBACK, _DENY_TYPES[0]):
                sid = _sid_string(ace.value + 8)  # SidStart follows the mask (plain ACE layouts)
            aces.append((ace_type, flags, mask, sid))
        return owner_sid, aces
    finally:
        kernel32.LocalFree(sd)


def judge(owner: str, aces: list[tuple[int, int, int, str | None]], trusted: frozenset[str]) -> bool:
    """The rule itself, on what `security` read (tested on any OS)."""
    if owner not in trusted:
        return False
    for ace_type, flags, mask, sid in aces:
        if flags & _INHERIT_ONLY or ace_type in _DENY_TYPES:
            continue
        if not mask & _WRITE_RIGHTS:
            continue
        if ace_type in (_ACCESS_ALLOWED, _ACCESS_ALLOWED_CALLBACK):
            if sid is None or sid not in trusted:
                return False
        else:
            return False  # an allow entry we cannot read, with write rights
    return True


def safe(path: Path) -> bool:
    """Only this user and the system can change `path` (fails closed)."""
    if not available():
        return False
    try:
        read = security(path)
    except (OSError, ValueError):
        return False
    if read is None:
        return False
    owner, aces = read
    return judge(owner, aces, trusted_sids())
