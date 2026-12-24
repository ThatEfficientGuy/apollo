"""Windows trust check for the Codex CLI (providers/_winacl.py): the rule on
any OS, the real owner and access control list on Windows."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from freefall.providers import _winacl as w
from freefall.providers import chatgpt

USER = "S-1-5-21-1-2-3-1001"
OTHER = "S-1-5-21-1-2-3-1002"
EVERYONE = "S-1-1-0"
USERS = "S-1-5-32-545"
TRUSTED = frozenset({USER, w.SYSTEM, w.ADMINISTRATORS, w.TRUSTED_INSTALLER})
FULL, READ_EXECUTE, MODIFY = 0x001F01FF, 0x001200A9, 0x001301BF


def test_owned_by_the_user_and_the_system_only_is_trusted():
    aces = [(0, 0x10, FULL, w.SYSTEM), (0, 0x10, FULL, w.ADMINISTRATORS), (0, 0x10, FULL, USER)]
    assert w.judge(USER, aces, TRUSTED)
    assert w.judge(w.TRUSTED_INSTALLER, aces, TRUSTED)


def test_read_and_execute_for_everyone_is_fine():
    aces = [(0, 0, FULL, USER), (0, 0, READ_EXECUTE, USERS), (0, 0, READ_EXECUTE, EVERYONE)]
    assert w.judge(USER, aces, TRUSTED)


@pytest.mark.parametrize("who", [OTHER, EVERYONE, USERS])
@pytest.mark.parametrize(
    "mask",
    [MODIFY, 0x2, 0x4, 0x40, 0x10000, 0x40000, 0x80000, 0x10000000, 0x40000000, 0x02000000],
)
def test_any_way_to_change_it_for_another_account_is_refused(who, mask):
    assert not w.judge(USER, [(0, 0, FULL, USER), (0, 0, mask, who)], TRUSTED)


def test_another_owner_is_refused_whatever_the_list_says():
    assert not w.judge(OTHER, [(0, 0, FULL, USER)], TRUSTED)


def test_entries_that_only_pass_down_and_deny_entries_do_not_count():
    inherit_only = 0x08
    aces = [(0, 0, FULL, USER), (0, inherit_only, FULL, OTHER), (1, 0, FULL, EVERYONE)]
    assert w.judge(USER, aces, TRUSTED)


def test_an_unreadable_allow_entry_with_write_rights_fails_closed():
    object_ace = 0x5
    assert not w.judge(USER, [(0, 0, FULL, USER), (object_ace, 0, MODIFY, None)], TRUSTED)
    # The same entry with read rights only cannot change anything.
    assert w.judge(USER, [(0, 0, FULL, USER), (object_ace, 0, READ_EXECUTE, None)], TRUSTED)


def test_off_windows_the_check_is_unavailable_and_refuses(tmp_path):
    if sys.platform == "win32":
        pytest.skip("Windows has the real check")
    assert not w.available()
    assert not w.safe(tmp_path)


def test_windows_runs_only_real_executables(tmp_path, monkeypatch):
    monkeypatch.setattr(chatgpt, "_WINDOWS", True)
    assert chatgpt.exe_name("codex") == "codex.exe"
    monkeypatch.setattr(chatgpt, "_WINDOWS", False)
    assert chatgpt.exe_name("codex") == "codex"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows owners and access control lists")
def test_windows_reads_real_permissions(tmp_path):
    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    assert w.safe(system32)
    assert w.safe(system32 / "cmd.exe")
    open_folder = tmp_path / "open"
    open_folder.mkdir()
    subprocess.run(["icacls", str(open_folder), "/grant", "*S-1-1-0:(OI)(CI)M"], check=True, capture_output=True)
    assert not w.safe(open_folder), "a folder everyone may change is never trusted"
    assert not w.safe(tmp_path / "missing")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows file types")
def test_windows_never_trusts_a_shim(tmp_path):
    shim = tmp_path / "codex.cmd"
    shim.write_text("@echo off\r\n", encoding="ascii")
    assert chatgpt.trusted_executable(shim) is None
    ps1 = tmp_path / "codex.ps1"
    ps1.write_text("Write-Host hi", encoding="ascii")
    assert chatgpt.trusted_executable(ps1) is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows environment names")
def test_windows_codex_gets_what_it_needs_to_start_and_no_key(monkeypatch):
    env = {
        "SystemRoot": r"C:\Windows",
        "USERPROFILE": r"C:\Users\me",
        "APPDATA": r"C:\Users\me\AppData\Roaming",
        "PATHEXT": ".EXE",
        "OPENAI_API_KEY": "sk-secret",
        "ANTHROPIC_API_KEY": "sk-ant-secret",
        "PATH": r"C:\evil",
    }
    out = chatgpt.child_env(r"C:\Windows\System32\cmd.exe", env)
    assert out["SystemRoot"] == r"C:\Windows" and out["USERPROFILE"] == r"C:\Users\me"
    assert "OPENAI_API_KEY" not in out and "ANTHROPIC_API_KEY" not in out
    assert r"C:\evil" not in out["PATH"].split(os.pathsep)
