"""What one part of the program calls in another is really there.

On 2026-12-24 a new file was written over plainly.py, which words every safety
question. The tests of the new file were green; the questions were gone. This
takes a second and runs before every commit (NIGHT/tools/ok.sh)."""

import ast
import importlib
from pathlib import Path

import pytest

import freefall.server as server

HERE = Path(server.__file__).parent
FILES = sorted(HERE.glob("*.py"))


def _missing(path: Path) -> list[str]:
    tree = ast.parse(path.read_text("utf-8"))
    siblings = {p.stem for p in FILES}
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 1 and not node.module:
            names |= {a.asname or a.name: a.name for a in node.names if a.name in siblings}
    # A name that is also something else in this file is not surely the module.
    other = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {a.arg for a in ast.walk(tree) if isinstance(a, ast.arg)}
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load) and isinstance(node.value, ast.Name) and node.value.id in names and node.value.id not in other:
            module = importlib.import_module(f"freefall.server.{names[node.value.id]}")
            if not hasattr(module, node.attr):
                out.append(f"{path.name}:{node.lineno} {names[node.value.id]}.{node.attr}")
    return out


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_what_is_called_exists(path):
    assert _missing(path) == []


def test_it_sees_what_is_gone(tmp_path):
    bad = tmp_path / "x.py"
    bad.write_text("from . import plainly\nplainly.question\nplainly.not_there\n", "utf-8")
    assert _missing(bad) == ["x.py:3 plainly.not_there"]
