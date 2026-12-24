"""From the drawing to the 3D printer's own program: “open it in Creality
Print”, “send it to the slicer”, “I want to print this”. The part is saved as a
new STL file and opened there. The printer itself is never started: that stays
the user's click."""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
from pathlib import Path

from ..instant import InstantError, Intent
from . import blender, freecad

_I = re.I
# (how it is said, what it is called, where it is)
SLICERS = (
    (r"creality(?: ?print)?(?: \d(?:\.\d)?)?", "Creality Print", ("Creality/Creality Print*/CrealityPrint.exe", "Creality Print*/CrealityPrint.exe")),
    (r"orca(?: ?slicer)?", "OrcaSlicer", ("OrcaSlicer/orca-slicer.exe",)),
    (r"bambu(?: ?(?:studio|lab))?", "Bambu Studio", ("Bambu Studio/bambu-studio.exe",)),
    (r"prusa(?: ?slicer)?", "PrusaSlicer", ("Prusa3D/PrusaSlicer/prusa-slicer.exe",)),
    (r"(?:ultimaker )?cura", "Cura", ("UltiMaker Cura*/UltiMaker-Cura.exe", "Ultimaker Cura*/*Cura.exe")),
)
_NAMES = "|".join(p for p, _, _ in SLICERS)
_LEAD = r"(?:(?:okay|ok|so|now|then|and|great|good|nice|perfect|apollo|please|can you|could you|i want to|i'd like to|let's|alors|et|maintenant|tu peux|peux[- ]tu|je veux|je voudrais)[\s,]+)*"
_WHAT = r"(?: (?:it|this|that|the (?:part|model|thing|object|box)|(?P<who>(?:the |my )?[\w ]{2,30}?)|[çc]a|le|la|la pi[èe]ce|le mod[èe]le))?"
_TO = re.compile(
    rf"^{_LEAD}(?:open|send|put|load|import|bring|take|show|slice|print|prepare|export|ouvre[rz]?|envoie|envoyer|mets|charge|imprime[rz]?|exporte[rz]?|tranche[rz]?)(?:-(?:le|la))?{_WHAT} (?:(?:up )?(?:in|into|to|with|on|using|over to|dans|sur|avec|[àa]|vers) (?:the |my |le |la |l'|mon )?)(?P<app>{_NAMES}|slicer|slicing (?:program|software)|trancheur|slicer 3d|3d printer|printer|imprimante(?: 3d)?)(?: (?:please|now|stp))?[\s.!?]*$",
    _I,
)
_JUST = re.compile(rf"^{_LEAD}(?:(?:3d[- ])?print (?:it|this|that|the (?:part|model|thing))|slice (?:it|this|that)|imprime(?:[- ](?:le|la|[çc]a))|tranche(?:[- ](?:le|la)))(?: (?:out|in 3d|en 3d|please|now|stp|maintenant))*[\s.!?]*$", _I)


def found() -> list[tuple[str, Path]]:
    """The programs for a 3D printer that are on this PC."""
    out = []
    for base in dict.fromkeys(filter(None, (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA") and os.environ["LOCALAPPDATA"] + "/Programs"))):
        for _, name, places in SLICERS:
            for place in places:
                if name not in [n for n, _ in out] and (hits := sorted(Path(base).glob(place))):
                    out.append((name, hits[-1]))
    return out


def understood(text: str) -> tuple[str, str] | None:
    """(which program, which part): "" for any, and for the one that is meant."""
    said = " ".join(text.replace("’", "'").split())
    if m := _TO.match(said):
        app = next((name for p, name, _ in SLICERS if re.fullmatch(p, m["app"], _I)), "")
        who = (m["who"] or "").strip()
        return app, "" if re.fullmatch(r"(?:the |my |la |le |les |l')?(?:part|model|thing|object|piece|file|drawing|pi[èe]ce|mod[èe]le|objet|fichier|dessin)", who, _I) else who
    return ("", "") if _JUST.match(said) else None


def read(session, text: str) -> Intent | None:
    if getattr(session, "platform", None) != "windows" or not getattr(session, "owner", False):
        return None
    app = re.sub(r"\W", "", str(session.front_app() or "")).casefold()
    if not app.startswith(("blender", "freecad")) or (how := understood(text)) is None:
        return None
    return Intent("printing", text=text, keys=how)


def _launch(program: Path, file: Path) -> None:
    subprocess.Popen([str(program), str(file)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


async def run(session, b, intent: Intent) -> str:
    from . import windows_tasks as tasks

    tasks.check(session)
    app, who = intent.keys
    there = await asyncio.to_thread(found)
    if not there:
        raise InstantError("I found no program for a 3D printer on this PC, like Creality Print or Cura.")
    one = next((t for t in there if t[0] == app), None) if app else there[0]
    if one is None:
        raise InstantError(f"I did not find {app} on this PC. There is {there[0][0]}.")
    cad = re.sub(r"\W", "", str(session.front_app() or "")).casefold().startswith("freecad")
    where = freecad if cad else blender
    where.saved = ""
    keys = where.understood(f"export {who or 'it'} as stl")
    if keys is None:
        raise InstantError(f"I don't know what you mean by “{who}”. Say “open it in {one[0]}”.")
    told = await where.run(session, b, Intent("freecad" if cad else "blender", text=intent.text, keys=keys))
    file = Path(where.saved or "")
    if not where.saved or not file.is_file():
        raise InstantError("The file was not written, so there is nothing to open.")
    await asyncio.to_thread(_launch, one[1], file)
    tiny = " " + m[0] if (m := re.search(r"That is tiny:.*$", told or "")) else ""
    return f"{file.name} opens in {one[0]}. Look at it there: starting the printer stays with you.{tiny}"
