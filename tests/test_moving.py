"""Any window to any workspace, however it is said or heard (server/moving.py)."""

import asyncio
from types import SimpleNamespace as N

import pytest

from freefall.server import misheard, moving, windows_tasks as tasks
from freefall.server.questions import Question

APPS = {"blender": "Blender", "brave": "Brave", "discord": "Discord", "steam": "Steam", "notepad": "Notepad++"}


@pytest.fixture(autouse=True)
def apps(monkeypatch):
    monkeypatch.setattr(misheard, "installed", lambda: dict(APPS))


SAID = """Put Blender in WorkSession 5.|Mets Blender dans le bureau 5|put Blender on workspace five|move Blender to workstation 5|send Brave to workspace 3|put this on workspace 2|move this window to work station two|Put Blender in work session five|envoie Blender sur l'espace 5|déplace Brave sur le bureau 3|mets cette fenêtre dans l'espace de travail 4|put Steam into workshop 4|bring Discord to workspace 1|move it to workspace 3|put Blender in workspace 5 and go there|can you put Blender on five|Put Blender in WordSpace 5|Put Blunder in workspace 5|move Notepad++ to the next workspace|put Blender to workspace to|send the browser to workspace 2|take Blender to 5|mets Blender sur le 5|Put the Blender in worksession 5 please|Alright now put Blender in work space 5|put Blender and Brave on workspace 4"""


@pytest.mark.parametrize("said", SAID.split("|"))
def test_what_goes_where(said):
    found = tasks.match(misheard.repair(said))
    assert found is not None and found.kind in ("move_window", "move_blender"), found
    n = next((d for w, d in (("next", "next"), ("five", "5"), ("two", "2"), ("space to", "2")) if w in said), None) or "".join(c for c in said if c.isdigit())
    assert found.text == n
    names = " ".join(found.keys).casefold() if found.kind == "move_window" else "blender"
    assert all(w in names for w in ("blender", "brave", "steam", "discord", "notepad++", "browser", "blunder") if w in said.casefold())


@pytest.mark.parametrize("said", ["put the cube on 5", "put the volume on 5", "move the cube to 3", "put a note on my desktop", "move the file to the desktop", "bring the light to 5", "send a message to Tom", "put it on 5", "move the slider to 4", "mets le son sur 5", "put Blender away", "take a break at 5", "move on to chapter 5", "open Blender in workspace 5 and Brave in 3"])
def test_other_things_do_not_move_windows(said):
    found = tasks.match(misheard.repair(said))
    assert found is None or found.kind not in ("move_window", "move_blender"), found


class Tiler:
    def __init__(self):
        self.where = {"blender": "3", "brave": "1", "steam": "1"}
        self.here = "1"

    def id(self, name):
        return f"00000000-0000-0000-0000-{sorted(self.where).index(name) + 1:012d}"

    async def cli(self, *args):
        if args == ("query", "windows"):
            return {"windows": [dict(id=self.id(n), processName={"steam": "steamwebhelper"}.get(n, n), title=n.capitalize(), className="W", hasFocus=n == "brave", state={"type": "tiling"}, displayState="shown" if w == self.here else "hidden") for n, w in self.where.items()]}
        if args == ("query", "workspaces"):
            return {"workspaces": [dict(name=s, hasFocus=s == self.here, isDisplayed=s == self.here, children=[{"id": self.id(n)} for n, w in self.where.items() if w == s]) for s in "123456789"]}
        if args[1:3] == ("focus", "--workspace"):
            self.here = args[3]
        elif args[3:5] == ("move", "--workspace"):
            self.where[next(n for n in self.where if self.id(n) == args[2])] = args[5]
        return {}


def do(monkeypatch, said):
    tiler = Tiler()
    monkeypatch.setattr(tasks, "cli", tiler.cli)
    monkeypatch.setattr(tasks, "tiles", lambda: True)
    monkeypatch.setattr(tasks, "check", lambda s: None)

    async def aim(*a, **k):
        return None

    monkeypatch.setattr(tasks, "aim", aim)
    return tiler, asyncio.run(tasks.run(N(state={}, mode="drive"), tasks.match(misheard.repair(said))))


def test_it_is_there_afterwards(monkeypatch):
    tiler, told = do(monkeypatch, "Put Blender in WorkSession 5.")
    assert tiler.where["blender"] == "5" and tiler.here == "5" and told == "Blender is on workspace 5."
    tiler, told = do(monkeypatch, "Put Blunder in workspace 5")
    assert tiler.where["blender"] == "5"
    tiler, told = do(monkeypatch, "put Blender and Steam on workspace 4")
    assert tiler.where["blender"] == tiler.where["steam"] == "4" and told == "Blender and Steam are on workspace 4."
    tiler, told = do(monkeypatch, "move this window to the next workspace")
    assert tiler.where["brave"] == "2" and tiler.here == "2"
    with pytest.raises(tasks.InstantError, match="no workspace before 1"):
        do(monkeypatch, "move Steam to the previous workspace")


def test_one_that_is_not_open_is_offered(monkeypatch):
    with pytest.raises(Question, match="Discord is not open"):
        do(monkeypatch, "put Discord on workspace 4")
