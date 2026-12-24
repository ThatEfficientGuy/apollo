"""Every data file the brain reads is in the installed package. The speech
finder's model was not: Listen could not start in any installed Windows app."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_data_file_is_packaged():
    with (ROOT / "pyproject.toml").open("rb") as f:
        patterns = tomllib.load(f)["tool"]["setuptools"]["package-data"]["freefall"]
    package = ROOT / "src" / "freefall"
    packaged = {p for pattern in patterns for p in package.glob(pattern)}
    data = {p for p in package.rglob("*") if p.is_file() and p.suffix not in {".py", ".pyc"}}
    assert {p.name for p in data - packaged} == set()
