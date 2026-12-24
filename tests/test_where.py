"""Freefall's folders are Apollo's on Windows since 0.3.20 (where.py, moved.rs)."""

import sys
from pathlib import Path

import pytest

from freefall import where


@pytest.mark.parametrize("platform, old, new, used", [
    ("win32", False, False, "Apollo"), ("win32", True, False, "Freefall"), ("win32", True, True, "Apollo"), ("win32", False, True, "Apollo"),
    ("darwin", False, False, "Freefall"), ("linux", True, True, "Freefall"),
])  # fmt: skip
def test_the_folder_that_is_there_is_used(tmp_path, monkeypatch, platform, old, new, used):
    monkeypatch.setattr(sys, "platform", platform)
    for name, there in (("Freefall", old), ("Apollo", new)):
        if there:
            (tmp_path / name).mkdir()
    before = sorted(tmp_path.iterdir())
    assert where.under(tmp_path) == tmp_path / used
    assert sorted(tmp_path.iterdir()) == before  # looking moves and makes nothing


def test_the_brain_uses_the_moved_home(tmp_path, monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows only")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    (tmp_path / ".freefall").mkdir()
    assert where.home() == tmp_path / ".freefall"
    (tmp_path / ".freefall").rename(tmp_path / ".apollo")
    assert where.home() == tmp_path / ".apollo"


def test_notes_taken_before_are_kept(tmp_path, monkeypatch):
    from freefall.server import extras

    monkeypatch.setattr(extras, "_known", lambda name: tmp_path)
    (tmp_path / "Freefall").mkdir()
    (tmp_path / "Freefall" / "Notes.txt").write_text("Call the dentist\n", "utf-8")
    assert extras._note_file("notes").read_text("utf-8") == "Call the dentist\n"
    assert extras._note_file("notes") == tmp_path / "Apollo" / "Notes.txt" and not (tmp_path / "Freefall").exists()
