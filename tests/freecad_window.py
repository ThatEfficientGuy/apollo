"""Run by the whole FreeCAD, its window drawn nowhere (Qt's own "offscreen"):
it answers requests that are laid down as files, as the add-on does over the
shared memory. For test_freecad_window.py and by hand."""

import json
import os
import sys

from PySide import QtCore

sys.path.insert(0, os.environ["IN_FREECAD"])
import in_freecad as F  # noqa: E402

ASK, SAY = os.environ["TALK"] + "/ask.json", os.environ["TALK"] + "/say.json"


def look():
    if not os.path.exists(ASK):
        return
    try:
        asked = json.load(open(ASK, encoding="utf-8"))
        os.remove(ASK)
    except (OSError, ValueError):
        return  # still being written
    if asked.get("what") == "end":
        os._exit(0)
    try:
        if asked["what"] == "workbench":
            got = {"ok": F.gui().activateWorkbench(asked["name"])}
        else:
            got = {"ok": F.answer(asked)}
    except Exception as exc:
        got = {"error": f"{type(exc).__name__}: {exc}"}
    with open(SAY + ".new", "w", encoding="utf-8") as f:
        json.dump(got, f)
    os.replace(SAY + ".new", SAY)


timer = QtCore.QTimer()
timer.timeout.connect(look)
QtCore.QTimer.singleShot(1500, lambda: timer.start(10))
