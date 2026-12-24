"""in_freecad.py in the real FreeCAD, without its window, with settings of its
own. Only where FreeCAD is installed."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from freefall.server import freecad

FOUND = sorted(Path(os.environ.get("ProgramFiles", "C:/none")).glob("FreeCAD*/bin/freecadcmd.exe"))


@pytest.mark.skipif(sys.platform != "win32" or not FOUND, reason="FreeCAD is not installed")
@pytest.mark.parametrize("share", ["steps", 0, 1, 2, 3])
def test_what_it_builds_is_right(tmp_path, share):
    home = tmp_path / "home"
    home.mkdir()
    here = Path(__file__).parent
    plans, seen = [], set()
    for name, rows in freecad._recipes().items():
        if id(rows) not in seen:
            seen.add(id(rows))
            for wish in ({}, {"W": 70.0, "D": 70.0, "H": 60.0}, {"W": 200.0, "N": 9.0}):
                plans.append({**freecad.plan(rows, wish), "name": name, "solids": 2 if "lid" in name else 1})
    if share != "steps":  # every ready part, in four shares: they can run side by side
        plans = plans[share::4]
    (tmp_path / "plans.json").write_text(json.dumps([] if share == "steps" else plans), "utf-8")
    env = {**os.environ, "FREECAD_USER_HOME": home.as_posix(), "IN_FREECAD": (here.parent / "src/freefall/server").as_posix(), "IN_FREECAD_OUT": tmp_path.as_posix(), "IN_FREECAD_SHARE": str(share), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("PYTHONPATH", None)
    script = f"exec(compile(open(r'{(here / 'freecad_inside.py').as_posix()}', encoding='utf-8').read(), 'freecad_inside', 'exec'))"
    ran = subprocess.run([str(FOUND[-1]), "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=90)
    told = (ran.stdout + ran.stderr).decode("utf-8", "replace")
    assert "ALL RIGHT" in told, told[-1500:]
