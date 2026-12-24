"""What "undo" takes back is done, not asked about ("Do you want me to do
this: “Okay, delete the phone stand.”?", the user's test, 2026-12-23)."""

import asyncio
from types import SimpleNamespace as N
from unittest.mock import AsyncMock

import pytest

from freefall.instant import Intent
from freefall.server import freecad, listening, painting


def session(front):
    return N(platform="windows", owner=True, front_app=lambda: front, mode="drive", ax_shown=[], asking=None)


@pytest.fixture(autouse=True)
def cad(monkeypatch):
    monkeypatch.setattr(freecad, "read", lambda s, t: Intent("freecad", text=t, keys=("do", "[]")) if s.front_app() == "freecad" else None)


@pytest.mark.parametrize("front, said, back", [
    ("freecad", "Okay, delete the phone stand.", True), ("freecad", "remove everything", True), ("mspaint", "erase everything", True), ("mspaint", "clear the page", True), ("mspaint", "efface tout", True),
    ("freecad", "delete the file", False), ("freecad", "send it to Paul", False), ("freecad", "delete my project", False), ("freecad", "restart the computer and remove it", False), ("explorer", "delete it", False), ("Discord", "delete the message", False), ("mspaint", "delete all my emails", False),
])  # fmt: skip
def test_what_comes_back(front, said, back):
    assert listening.comes_back(session(front), said) is back


@pytest.mark.parametrize("front, doubtful, asks", [("freecad", False, False), ("freecad", True, True), ("Discord", False, True)])
def test_he_asks_only_where_it_does_not_come_back(front, doubtful, asks, monkeypatch):
    asked, started = [], []

    async def go():
        s = session(front)
        s.emit, s.pilots, s.lesson = AsyncMock(), None, None
        s.ask = lambda text, q: asked.append(q.text)
        s.start = AsyncMock(side_effect=lambda text, **k: started.append(text))
        ears = listening.Listener.__new__(listening.Listener)
        ears.s, ears.ears, ears.asked, ears.last, ears.edits = s, None, ("", float("-inf")), (0.0, ""), AsyncMock(return_value=False)
        await ears._act("Delete the phone stand.", doubtful=doubtful)

    asyncio.run(go())
    assert (bool(asked), bool(started)) == (asks, not asks)


def test_paint_is_paint():
    assert painting.in_paint(session("mspaint"))
