"""“Open it in Creality Print” (server/printing.py)."""

import asyncio
from pathlib import Path

import pytest
from world import World, living

from freefall.server import blender, freecad, printing


@pytest.mark.parametrize("said, how", [
    ("open it in Creality Print", ("Creality Print", "")), ("send it to the slicer", ("", "")), ("Okay, I want to print this", ("", "")), ("print it", ("", "")), ("slice it in Cura", ("Cura", "")), ("open the phone stand in Creality Print", ("Creality Print", "the phone stand")),
    ("ouvre-le dans Creality Print", ("Creality Print", "")), ("envoie la pièce à l'imprimante 3D", ("", "")), ("imprime-le", ("", "")), ("Put it into Creality please", ("Creality Print", "")),
])  # fmt: skip
def test_understood(said, how):
    assert printing.understood(said) == how


@pytest.mark.parametrize("said", "print the page|open Creality Print|print hello in the console|send it to Sarah|open it in Brave|export it for printing|slice the bread|make it printable|print a picture of it".split("|"))
def test_something_else(said):
    assert printing.understood(said) is None


@pytest.mark.parametrize("front, module", [("FreeCAD", freecad), ("Blender", blender)])
def test_saved_then_opened_there(monkeypatch, tmp_path, front, module):
    file, opened, asked = tmp_path / "Box.stl", [], []

    async def run(session, b, intent):
        asked.append(intent.keys)
        file.write_bytes(b"solid")
        module.saved = str(file)
        return "Saved Box.stl."

    async def go():
        async with living(World(front, {"start": [("text", "Model", 90, 130)]}), monkeypatch, tmp=tmp_path) as (s, ask):
            monkeypatch.setattr(module, "run", run)
            monkeypatch.setattr(printing, "found", lambda: [("Creality Print", Path("C:/x/CrealityPrint.exe"))])
            monkeypatch.setattr(printing, "_launch", lambda program, f: opened.append((program.name, f.name)))
            return [await ask("open it in Creality Print"), await ask("send it to Cura")]

    one, two = asyncio.run(asyncio.wait_for(go(), 40))
    assert opened == [("CrealityPrint.exe", "Box.stl")] and "stl" in str(asked[0]) and "starting the printer stays with you" in one[1]
    assert "I did not find Cura on this PC. There is Creality Print." in two[1]
