"""Every example the app shows has to work as it is written."""

import re
from pathlib import Path

import pytest

from types import SimpleNamespace

from freefall.server import answers, everyday, extras, here, onscreen, rewrite, taught, windows_tasks

SOURCE = Path(__file__).parents[1] / "clients/windows-app/src/ui/window.rs"
SHOWN = re.search(r"IDEAS: .*?\n\];", SOURCE.read_text("utf-8"), re.S)[0]
IDEAS = [line for group in re.findall(r"\[\n(.*?)\n\s+\],", SHOWN[SHOWN.index("= [") + 3 :], re.S) for line in re.findall(r'^\s+"(.+)",$', group, re.M)]


def test_they_were_found():
    assert len(IDEAS) >= 28


@pytest.mark.parametrize("said", IDEAS)
def test_an_idea_is_understood_without_guessing(said, tmp_path):
    session = SimpleNamespace(platform="windows", owner=True, cfg=SimpleNamespace(data_dir=str(tmp_path)))
    assert (
        taught.hear(session, said)
        or extras.match(said, "Brave")
        or everyday.match(said, "Brave")
        or windows_tasks.match(said)
        or onscreen.request(said)
        or rewrite.wanted(said)
        or rewrite.composes(said)
        or here.parse(said)
    )
