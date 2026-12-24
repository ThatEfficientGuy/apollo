"""Questions about the PC itself (server/machine.py). Windows and the graphics
card are made up, but for the last tests, which only read."""

import asyncio
import sys
import time
from datetime import datetime, timezone

import pytest

from freefall.instant import InstantError
from freefall.server import machine, pc


@pytest.mark.parametrize("said, want", [
    ("is my graphics card hot", ("heat",)), ("how hot is my pc", ("heat",)), ("how hot is my cpu", ("heat", "cpu")), ("gpu temperature", ("heat",)), ("est-ce que ma carte graphique chauffe", ("heat",)), ("quelle est la température du pc", ("heat",)),
    ("how long has my pc been on", ("uptime",)), ("depuis quand mon pc est allumé", ("uptime",)), ("what graphics card do i have", ("card",)), ("quelle est ma carte graphique", ("card",)), ("what processor do i have", ("processor",)), ("what windows version do i have", ("version",)),
    ("what are my specs", ("inside",)), ("how good is my pc", ("inside",)), ("what's taking up space on my disk", ("space",)), ("what is taking up all my space", ("space",)), ("which are the biggest folders", ("space",)), ("qu'est-ce qui prend toute la place", ("space",)),
    ("combien il me reste de place", ("free",)), ("is my disk full", ("free",)), ("how much vram is used", ("card use",)),
    ("how much memory is brave using", ("of one", "brave", "memory")), ("how much cpu does discord use", ("of one", "discord", "cpu")), ("is steam using a lot of memory", ("of one", "steam", "memory")), ("combien de mémoire utilise discord", ("of one", "discord", "memory")),
    ("what time is it in tokyo", ("time in", "tokyo")), ("quelle heure est-il à paris", ("time in", "paris")), ("what's the time in new york right now", ("time in", "new york")),
])  # fmt: skip
def test_understood(said, want):
    assert machine.understood(said) == want
    assert pc.match(said).text == "machine"


@pytest.mark.parametrize("said", "what time is it|what time is it in Atlantis|what's the weather|is it hot|how hot is it in Montreal|how much memory is this using|open the windows settings|what's in my cart|play time|dinner time|what is this|how long is this video|make some space|the biggest box|what is Steam|which games do i have|how much is this|clean my disk".split("|"))
def test_not_about_the_pc(said):
    assert machine.understood(said) is None


def ask(*keys):
    return asyncio.run(machine.run(None, keys))


@pytest.mark.parametrize("heat, word", [("46", "cool"), ("70", "normal"), ("85", "still allowed"), ("95", "too hot")])
def test_heat(monkeypatch, heat, word):
    monkeypatch.setattr(machine, "_card", lambda: ["NVIDIA GeForce GTX 1080 Ti", heat, "3", "1024", "11264"])
    assert f"at {heat} °C" in ask("heat") and word in ask("heat") and ask("heat", "cpu").startswith("Windows does not tell me the heat of the processor.")
    assert ask("card use") == "The graphics card is 3% busy, with 1.0 of its 11 GB in use."


def test_without_such_a_card_it_is_said(monkeypatch):
    monkeypatch.setattr(machine, "_card", lambda: None)
    with pytest.raises(InstantError, match="found none"):
        ask("heat")


def test_uptime_and_the_time_there():
    now = datetime(2026, 12, 23, 20, 0)
    assert machine.uptime(44 * 3600_000, now) == "This PC has been on for 1 day and 20 hours, since Tuesday 00:00."
    assert machine.time_in("tokyo", datetime(2026, 12, 24, 10, 0), now) == "It is 10:00 in Tokyo, tomorrow: 14 hours later than here."
    assert machine.time_in("Vancouver", datetime(2026, 12, 23, 17, 0), now).endswith("3 hours earlier than here.") and "same as here" in machine.time_in("Montreal", now, now)


def test_sizes_are_counted_and_the_limit_holds(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "one").write_bytes(b"x" * 5000)
    (tmp_path / "two").write_bytes(b"x" * 700)
    sums = {}
    machine._size(tmp_path, time.monotonic() + 5, sums, "all")
    machine._size(tmp_path, time.monotonic() - 1, sums, "late")
    assert sums["all"] == (5700, True) and sums["late"][1] is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own table of times")
def test_every_place_is_known_to_windows_with_summer_time():
    winter, summer = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc), datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)
    assert [z for z in machine._ZONES if machine._there(z, winter) is None] == []
    assert [machine._there(machine.zone_of(c), t).hour for c, t in (("paris", winter), ("paris", summer), ("tokyo", summer), ("montréal", winter), ("Montreal", summer), ("sydney", winter))] == [13, 14, 21, 7, 8, 23]


@pytest.mark.skipif(sys.platform != "win32", reason="reads this PC")
def test_a_program_that_is_not_running():
    with pytest.raises(InstantError, match="is not running"):
        ask("of one", "Quorblezak", "memory")


@pytest.mark.parametrize("said, page", [("Quelle heure est-il à Tokyo", False), ("Combien de place reste-t-il", False), ("Quand est-ce qu'il est né", True), ("How many visitors does it get", True), ("Pourquoi est-ce qu'ils ont fermé", True)])
def test_est_il_is_not_about_the_page(said, page):
    from freefall.server import reading

    assert bool(reading.understood(said, True)) is page
