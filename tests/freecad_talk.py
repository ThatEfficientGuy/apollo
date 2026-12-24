"""Run by FreeCAD itself (test_freecad_steps.py): it answers one request per
line, as the add-on does over the shared memory, until its input ends."""

import json
import os
import sys

sys.path.insert(0, os.environ["IN_FREECAD"])
import in_freecad as F  # noqa: E402

for line in iter(sys.stdin.buffer.readline, b""):
    try:
        got = {"ok": F.answer(json.loads(line))}
    except Exception as exc:
        got = {"error": str(exc)}
    sys.stdout.write("\n@@" + json.dumps(got) + "\n")
    sys.stdout.flush()
