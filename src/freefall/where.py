"""The folders the brain keeps its data in.

The Windows app is called Apollo since 0.3.20. It moves what Freefall had kept
(moved.rs) before it starts the brain; here the folder that is there is found,
and nothing is moved. The Mac and Linux clients still use the old name."""

from __future__ import annotations

import sys
from pathlib import Path


def choose(old: Path, new: Path) -> Path:
    """The new folder, unless only the old one is there."""
    return new if sys.platform == "win32" and (new.exists() or not old.exists()) else old


def home() -> Path:
    base = Path.home()
    return choose(base / ".freefall", base / ".apollo")


def under(base: Path) -> Path:
    return choose(base / "Freefall", base / "Apollo")
