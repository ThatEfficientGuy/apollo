"""The Python tests, several files side by side.   python scripts/test.py [name ...]

No model, no microphone and no real window is used.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
files = sorted((ROOT / "tests").glob("test_*.py"), key=lambda f: -f.stat().st_size)
if wanted := sys.argv[1:]:
    files = [f for f in files if any(w in f.stem for w in wanted)]
env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1", "FREEFALL_NO_LOCAL_MODELS": "1"}


def run(file: Path) -> tuple[str, int, str]:
    # pytest's exit code 5: no test in the file runs here.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", f"--basetemp={place}/t", str(file)], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")  # fmt: skip
    return file.stem, r.returncode, r.stdout + r.stderr


began, bad, late = time.monotonic(), [], []
with ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 4) // 2))) as pool:
    failed = [f for f, (_, code, _) in zip(files, pool.map(run, files), strict=True) if code not in (0, 5)]
# Some tests measure hundredths of a second and fail on a busy PC: what failed runs once more, alone, and is named.
for file in failed:
    name, code, out = run(file)
    if code in (0, 5):
        late.append(name)
    else:
        bad.append(name)
        print(f"--- {name}\n{out[-6000:]}", flush=True)
print(f"{len(files) - len(bad)} of {len(files)} test files passed in {time.monotonic() - began:.0f} s")
if late:
    print("only on the second try, alone:", ", ".join(late))
if bad:
    print("failed twice:", ", ".join(bad))
sys.exit(bool(bad))
