"""Games said badly, as speech recognition writes them (games.sounds, misheard.alike)."""

import asyncio

import pytest
from world import World, living

from freefall.server import games, misheard

GAMES = [
    "Blender", "Godot Engine", "Wallpaper Engine", "RetroArch", "Ready or Not", "The Powder Toy", "Songs of Syx", "OpenTTD", "STONKS-9800: Stock Market Simulator", "Vampire Survivors", "Kerbal Space Program", "Your Only Move Is HUSTLE", "Mount & Blade II: Bannerlord", "Age of History 3",
    "Slay the Spire 2", "Screencheat", "How to Fish", "Probably Stolen", "Northgard: Definitive Edition", "MECCHA CHAMELEON", "Order of the Sinking Star", "Dub Night Live", "Deep Rock Galactic", "Risk of Rain 2", "Slay the Spire", "Outer Wilds", "Valheim",
]  # fmt: skip
SAID = {
    "Northgard: Definitive Edition": "Northgard|NorthGuard|North Guard|Northcard|North Garde|Northgard Definitive Edition", "Blender": "blunder|blender|Blenda|the blender", "Godot Engine": "go dot engine|Godot|godo engine|goddo engine", "Wallpaper Engine": "wallpaper engines|wall paper engine|wallpaper|wallpaper engin",
    "RetroArch": "retro arc|retro arch|retro ark|retroarch", "Ready or Not": "ready or knot|ready or not|reddy or not|ready are not", "The Powder Toy": "the powder toys|powder toy|the powda toy|powder toi", "Songs of Syx": "songs of six|songs of sicks|song of six|songs of syx",
    "OpenTTD": "open TTD|open TD|open T T D|openTTD", "STONKS-9800: Stock Market Simulator": "stonks|stocks 9800|stonks 9800|stonks 9 800", "Vampire Survivors": "vampire survivor|vampires survivors|vampire surviver|vampir survivors", "Kerbal Space Program": "kerbal|kerbel space program|curb all space program|kerbal space",
    "Your Only Move Is HUSTLE": "your only move is hustle|your only move|you're only move is hustle|your only move is hassle", "Mount & Blade II: Bannerlord": "bannerlord|banner lord|mount and blade|mount and blade two bannerlord", "Age of History 3": "age of history three|age of history|age of history 3|edge of history 3",
    "Slay the Spire 2": "slay the spire two|slay the spire 2|sleigh the spire 2|slay the spyre two", "Slay the Spire": "slay the spire|slay the spyre|sleigh the spire|slay the spires", "Screencheat": "screen cheat|screencheat|screen cheats|screen sheet", "How to Fish": "how to fish|how two fish|how to fishes|how to phish",
    "Probably Stolen": "probably stolen|probably stollen|probably|probable stolen", "MECCHA CHAMELEON": "mecha chameleon|meccha cameleon|mecca chameleon|mecha camellion", "Order of the Sinking Star": "order of the sinking star|order of the sinking stars|order of the sinking|order of a sinking star",
    "Dub Night Live": "dub night live|dub night life|dub knight live|dubnight live", "Deep Rock Galactic": "deep rock|deep rock galactic|deep rock galactics|deep rok galactic", "Risk of Rain 2": "risk of rain|risk of rain two|risk of rein 2|risk of rain 2", "Outer Wilds": "outer wilds|outer wiles|out her wilds|outer wild", "Valheim": "valheim|val heim|valheem|vallheim",
}  # fmt: skip


@pytest.fixture(autouse=True)
def mine(monkeypatch):
    monkeypatch.setattr(games, "installed", lambda: {games.key(n): (n, str(i + 100)) for i, n in enumerate(GAMES)})
    apps = {"discord": "Discord", "spotify": "Spotify", "notepad": "Notepad", "weather": "Weather", "settings": "Settings", "brave": "Brave", "steam": "Steam"}
    monkeypatch.setattr(misheard, "installed", lambda: apps)


@pytest.mark.parametrize("name", GAMES)
def test_each_game_said_in_four_badly_heard_ways(name):
    asked = []
    for said in SAID[name].split("|"):
        found = games.called(said)
        if found is None and misheard.alike(said)[:1] == [name]:
            asked.append(said)  # "Did you mean ...?"
            continue
        assert found is not None and found[0] == name, (said, found, misheard.alike(said))
    assert len(asked) <= 1, asked


def test_one_that_is_far_off_is_asked_about():
    assert games.called("North Yarn") is None and misheard.alike("North Yarn") == ["Northgard: Definitive Edition"]


@pytest.mark.parametrize("said", "Terraria|Minecraft|Netflix|North Pole|Weather|a recipe|the settings|Northern lights|outer space|fishing|history|hustle culture|star wars|the store|night club|discord|spotify|notepad|YouTube|vampire diaries|age of empires|rain sounds|deep purple|house of cards|the first video|my documents|calculator|a new tab|North Korea|kernel|spire|risk".split("|"))
def test_other_names_are_no_game(said):
    assert games.called(said) is None


@pytest.mark.parametrize("said, start", [("Open NorthGuard.", "start steam://rungameid/118"), ("open North Guard", "start steam://rungameid/118"), ("I suppose I'm out of front of the open North Guard.", None), ("ouvre North Garde", "start steam://rungameid/118"), ("play banner lord", "start steam://rungameid/112")])
def test_said_to_him(monkeypatch, tmp_path, said, start):
    w = World("Steam", {"start": [("text", "Accueil", 90, 130)]}, windows=[("brave", "Google")])

    async def run():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            return await ask(said)

    acts, told = asyncio.run(asyncio.wait_for(run(), 40))
    assert acts == ([start] if start else []), told


@pytest.mark.parametrize("said, name", [
    ("I suppose I'm out of front of the open North Guard.", "Northgard: Definitive Edition"), ("euh je pense à peu près ouvre Northcard", "Northgard: Definitive Edition"), ("and so it is front of the open Discord", "Discord"),
    ("I don't want you to open Northgard", None), ("he said he would open Discord", None), ("why did it open Discord", None), ("Open Northgard", None), ("I suppose it's time to open the window", None), ("I think I will play the piano", None),
])  # fmt: skip
def test_a_garbled_sentence_that_ends_in_opening_something(monkeypatch, said, name):
    monkeypatch.setattr(misheard, "app_called", lambda n: {"discord": "Discord"}.get(n.casefold()))
    asked = misheard.opens_at_the_end(said)
    assert (asked and asked.choices[0][1]) == (name and f"Open {name}")


def test_north_yarn_is_asked_and_yes_starts_it(monkeypatch, tmp_path):
    w = World("Steam", {"start": [("text", "Accueil", 90, 130)]}, windows=[("brave", "Google")])

    async def run():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            monkeypatch.setattr(misheard, "known_names", lambda: {games.key(n): n for n in GAMES} | {"brave": "Brave"})  # the made-up computer has no games
            return [await ask("open North Yarn."), await ask("Yes.")]

    one, two = asyncio.run(asyncio.wait_for(run(), 40))
    assert one[0] in ([], ["open North Yarn"]) and "Did you mean Northgard" in one[1] and two[0] == ["start steam://rungameid/118"]


def test_the_first_word_of_a_program_is_enough(monkeypatch):
    """"Bring Godot here" was not understood: Windows has it as Godot Engine (2026-12-24)."""
    from freefall.server import misheard, spaces

    apps = ["Godot Engine", "Creality Print 7.0", "Creality Print 7.2", "Arduino IDE", "GitHub Desktop"]
    monkeypatch.setattr(misheard, "installed", lambda: {misheard._key(a): a for a in apps})
    assert misheard.app_called("Godot") == "Godot Engine" and misheard.app_called("creality print") == "Creality Print 7.2" and misheard.app_called("Arduino") == "Arduino IDE"
    assert misheard.app_called("GitHub") is None and misheard.app_called("unity") is None  # a site; not installed
    assert spaces.match("bring Godot here").keys == ("spaces", "here", "Godot")
