"""French to who speaks French (server/french.py, server/french.md)."""

import asyncio
import re
from pathlib import Path

import pytest
from world import World, living

from freefall.server import french

FR = """Je sais pas.|expliquez à moi ce que c'est|ouvre Steam|ferme l'onglet|mets la musique en pause|Est-ce que c'est un bossado?|T'avais raison.|va dans ma bibliothèque|monte le son|quelle heure est-il|clique sur Jouer|Pas de temps d'informations là, mais... Ok, expliquez à moi ce que c'est.|descends un peu|lance Northgard|remets la page|qu'est-ce que tu vois|ouvre The Witcher|joue Shape of You|cherche the best pizza in Paris sur Google mais en français|réponds en français: what is this"""
EN = """Open Steam|close the tab|Go in my library.|what time is it|click on Jouer|open the bibliothèque|play La Vie en rose|Non, open Blender.|put Blender on workspace 5|scroll down|Go on Brave|type bonjour in the box|answer in English: c'est quoi ça|search for crème brûlée|Put your text box to the top|pause the video"""


@pytest.mark.parametrize("said", FR.split("|"))
def test_french(said):
    assert french.speaks(said) and french.speaks(said, True)


@pytest.mark.parametrize("said", EN.split("|"))
def test_english(said):
    assert not french.speaks(said) and not french.speaks(said, True)


@pytest.mark.parametrize("said", ["Steam.", "Discord", "Northgard", "Pause", "5"])
def test_a_name_alone_keeps_the_language(said):
    assert french.speaks(said, True) and not french.speaks(said, False)


@pytest.mark.parametrize("english, there", [
    ("Closed Brave.", "J'ai fermé Brave."), ("Closed the tab.", "Onglet fermé."), ("Closed 3 tabs.", "3 onglets fermés."), ("Closed 1 tab.", "1 onglet fermé."),
    ("I clicked “Jouer”, but nothing changed on the screen.", "J'ai cliqué sur « Jouer », mais rien n'a changé à l'écran."),
    ("Brave has 7 tabs open. Close all of it? Say yes, no, or “only this tab”.", "Brave a 7 onglets ouverts. Je ferme tout ? Dis oui, non, ou « seulement cet onglet »."),
    ("I don't have “North Yarn”. Did you mean Northgard: Definitive Edition? Say yes or no.", "Je n'ai pas « North Yarn ». Tu veux dire Northgard: Definitive Edition ? Dis oui ou non."),
    ("Volume at 30%.", "Volume à 30 %."), ("I could not search: it was stopped.", "Je n'ai pas réussi : ça a été arrêté."), ("Paused. Volume at 30%.", "En pause. Volume à 30 %."),
    # Not known, whole or in part: all of it stays as it was, never half of each.
    ("Closed Brave. The moon is made of cheese.", "Closed Brave. The moon is made of cheese."), ("La tour mesure 330 mètres.", "La tour mesure 330 mètres."), ("", ""),
])  # fmt: skip
def test_what_is_told(english, there):
    assert french.told(english) == there


def test_every_line_of_the_table_is_whole():
    lines = [r for r in Path(french.__file__).with_name("french.md").read_text("utf-8").splitlines()[3:] if r.strip()]
    assert len(lines) == len(french.table()) > 250
    for line in lines:
        english, french_ = line.split(" = ")
        gaps, used = english.count("{}"), re.findall(r"\{(\d?)\}", french_)
        assert (all(used) or not any(used)) and all(int(u) <= gaps for u in used if u) and (any(used) or len(used) <= gaps), line
        filled = english
        for i in range(gaps):
            filled = filled.replace("{}", f"X{i}", 1)
        assert french.told(filled) != filled and "{" not in french.told(filled), line


def test_the_english_of_the_table_is_what_the_code_says():
    """A sentence changed in the code and not here would be English again."""
    code = "".join(p.read_text("utf-8") for p in Path(french.__file__).parent.glob("*.py")).replace('\\"', '"')
    plain = re.sub(r"\{[^{}]*\}", "{}", code)
    filled = [re.compile(".*?".join(re.escape(p) for p in t.split("{}"))) for t in set(re.findall(r'f"([A-Z“{][^"\n]{4,200})"', plain)) if "{}" in t and len(t.replace("{}", "")) > 5]
    lost = []
    for line in Path(french.__file__).with_name("french.md").read_text("utf-8").splitlines()[3:]:
        english = line.split(" = ")[0]
        there = not english or english.strip(" .?!") in plain + code or any(len(p) > 7 and p in plain for p in re.split(r"\{\}|(?<=[.?]) ", english))
        if not there and not any(t.fullmatch(english.replace("{}", "X")) for t in filled):
            lost.append(english)
    assert lost == [], "\n".join(lost)


def talk(monkeypatch, tmp_path, *asked):
    w = World("Steam", {"start": [("text", "Accueil", 90, 130)]}, windows=[("brave", "Google")])

    async def run():
        async with living(w, monkeypatch, tmp=tmp_path) as (_, ask):
            return [(await ask(a))[1] for a in asked]

    return asyncio.run(asyncio.wait_for(run(), 40))


def test_the_same_request_twice(monkeypatch, tmp_path):
    fr, en, desk = talk(monkeypatch, tmp_path, "ferme le jeu", "close the game", "va sur le bureau 5")
    assert fr.removeprefix("! ").startswith("Je ne vois aucun jeu") and en.removeprefix("! ").startswith("I don't see a game") and desk == "Bureau 5."
