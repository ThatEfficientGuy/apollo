"""Commands of a program's own menus by voice (server/menus.py). The entries
are the real ones of Notepad++ in French and of Notepad, read on 2026-12-23."""

import asyncio

import pytest

from freefall.instant import InstantError
from freefall.server import everyday, menus, rewrite, texts, windows_tasks
from freefall.server.questions import Question

NPP = """Fichier > Nouveau|Fichier > Enregistrer sous|Fichier > Fermer|Fichier > Fermer tout|Fichier > Supprimer|Fichier > Imprimer|Fichier > 1: C:\\notes.txt|Fichier > Quitter|Édition > MAJUSCULE/minuscule > EN MAJUSCULE|Édition > Ligne > Dupliquer la ligne actuelle|Édition > Ligne > Enlever les lignes vides|Édition > Ligne > Trier les lignes dans l’ordre lexicographique croissant|Édition > Commentaire > Commenter/décommenter (mode ligne)|Recherche > Rechercher|Affichage > Retour à la ligne automatique|Affichage > Toujours au premier plan|Affichage > Zoom > Zoom avant (Ctrl+Molette avant)|Encodage > UTF-8|Encodage > Convertir en UTF-8""".split("|")
PAD = """File > New|File > Save As|File > Print|File > Exit|Edit > Undo|Edit > Find|Edit > Find Next|Edit > Replace|Edit > Time/Date|Format > Word Wrap|Format > Font|View > Zoom > Zoom In|View > Status Bar|Help > About Notepad""".split("|")


def entries(paths, on=(), off=()):
    return [{"path": p, "id": 100 + i, "keys": "", "on": p in on, "off": p in off} for i, p in enumerate(paths)]


@pytest.mark.parametrize(
    "said, path, want",
    [
        ("turn on word wrap", "Format > Word Wrap", True), ("word wrap off", "Format > Word Wrap", False), ("word wrap", "Format > Word Wrap", None), ("hide the status bar", "View > Status Bar", False), ("show me the status bar please", None, None), ("show the status bar", "View > Status Bar", True),
        ("click on font in the format menu", "Format > Font", None), ("find next", "Edit > Find Next", None), ("choose save as", "File > Save As", None), ("choose find in the file menu", None, None), ("make me a coffee", None, None), ("open the window", None, None),
    ],
)  # fmt: skip
def test_the_words_of_an_entry_are_the_entry(said, path, want):
    found = menus.named(said, entries(PAD))
    assert (found and (found[0]["path"], found[1])) == (path and (path, want))


def test_french_entries_by_their_own_words():
    for said, path in (("affiche rechercher", "Recherche > Rechercher"), ("retour à la ligne automatique", "Affichage > Retour à la ligne automatique"), ("active toujours au premier plan", "Affichage > Toujours au premier plan"), ("enlève les lignes vides", "Édition > Ligne > Enlever les lignes vides"), ("trie tout", None), ("enlever les lignes vides", "Édition > Ligne > Enlever les lignes vides"), ("convertir en utf-8", "Encodage > Convertir en UTF-8")):
        found = menus.named(said, entries(NPP))
        assert (found and found[0]["path"]) == path, said


class Program:
    """A program with menus: what is chosen toggles, writes or opens."""

    cfg = None  # set by the test: where he remembers
    owner = True
    capabilities = {"paste"}

    def __init__(self, paths, on=(), off=(), app="Notepad++"):
        self.rows, self.app, self.picked, self.window, self.text, self.asked = entries(paths, on, off), app, [], 7, "b\na", 0

    def front_app(self):
        return self.app

    async def control(self, *a):
        if a == ("menu", "list"):
            self.asked += 1
            return {"ok": True, "entries": [dict(r) for r in self.rows], "window": self.window, "program": "x.exe"} if self.rows else {"ok": False, "error": "no_menu"}
        if a == ("text", "state"):
            return {"ok": True, "text": self.text, "selected": "", "before": 0, "program": "x.exe"}
        assert a[:2] == ("menu", "pick")
        row = next(r for r in self.rows if str(r["id"]) == a[2] and r["path"] == a[3])
        self.picked.append(row["path"])
        if "Wrap" in row["path"] or "premier plan" in row["path"] or "Status" in row["path"]:
            row["on"] = not row["on"]
        elif "Trier" in row["path"]:
            self.text = "a\nb"
        elif row["path"].endswith(("Font", "Rechercher")):
            self.window = 8
        return {"ok": True}


@pytest.fixture
def program(monkeypatch, tmp_path):
    from types import SimpleNamespace

    def make(*a, model=0, **k):
        p = Program(*a, **k)
        p.cfg = SimpleNamespace(data_dir=str(tmp_path))
        monkeypatch.setattr(everyday, "control", p.control)
        monkeypatch.setattr(windows_tasks, "check", lambda s: None)
        menus._without.clear()
        texts._done.clear()
        p.model = []

        async def ask(session, system, user, most, warmth=0.2):
            p.model.append(user)
            return str(model)

        monkeypatch.setattr(rewrite, "_ask", ask)
        return p

    return make


def do(p, said):
    return asyncio.run(asyncio.wait_for(menus.run(p, None, said), 10))


def test_what_is_said_is_what_was_seen(program):
    p = program(PAD, app="Notepad")
    assert do(p, "turn on word wrap") == "“Word Wrap” is on now." and do(p, "turn on word wrap") == "“Word Wrap” is on already." and p.picked == ["Format > Word Wrap"]
    assert do(p, "word wrap off") == "“Word Wrap” is off now."
    assert do(p, "open font") == "“Font” is open." and not p.model
    p = program(NPP, model=NPP.index("Édition > Ligne > Trier les lignes dans l’ordre lexicographique croissant"))  # the recent file is not in the list
    assert "Trier" in do(p, "sort it all alphabetically") and p.text == "a\nb" and texts._done[-1].before == "b\na"


def test_what_was_opened_by_mistake_is_closed_again(program, monkeypatch):
    p = program(PAD, app="Notepad")
    assert do(p, "open font") == "“Font” is open."
    asked = []

    async def control(*a):
        asked.append(a)
        return {"ok": True}

    monkeypatch.setattr(everyday, "control", control)
    assert asyncio.run(menus.dismiss()) and asked == [("menu", "dismiss", "7")]
    assert not asyncio.run(menus.dismiss()) and len(asked) == 1  # once


def test_the_words_find_the_entries_among_many():
    many = entries([f"Outils > Commande {i} de {w}" for i in range(80) for w in ("fenêtre", "ligne")] + NPP)
    for words, said, path in (("retour automatique ligne", "turn on word wrap", "Affichage > Retour à la ligne automatique"), ("commenter commentaire ligne", "comment this line", "Édition > Commentaire > Commenter/décommenter (mode ligne)"), ("trier lignes ordre croissant", "sort the lines", "Édition > Ligne > Trier les lignes dans l’ordre lexicographique croissant")):
        near = menus._nearest(many, words, said)
        assert len(near) <= menus._NEAR and path in [e["path"] for e in near[:5]], said


def test_delete_is_only_for_who_asks_for_it(program):
    """"Clean the list" was “Edit > Delete” for the model (real Notepad)."""
    assert do(program(NPP, model=NPP.index("Fichier > Supprimer")), "clean the list") is None


def test_what_ends_or_deletes_is_asked_first(program):
    p = program(NPP)
    for said in ("choose fermer tout", "choose supprimer", "choose imprimer"):
        with pytest.raises(Question, match="Say yes or no"):
            do(p, said)
    assert p.picked == []
    with pytest.raises(Question) as asked:
        do(p, "choose fermer tout")
    p.emit = None
    assert "chose" in asyncio.run(asked.value.choices[0][1](p)) and p.picked == ["Fichier > Fermer tout"]
    assert "chose" in do(p, "enlever les lignes vides")  # its undo brings them back


def test_found_once_it_is_known_until_it_was_wrong(program):
    p = program(NPP, model=NPP.index("Affichage > Toujours au premier plan"))
    assert "is on now" in do(p, "keep this above everything") and len(p.model) == 1
    assert "is on already" in do(p, "Keep this above everything.") and len(p.model) == 1
    assert "is off now" in do(p, "turn off toujours au premier plan") and len(p.model) == 1
    do(p, "keep this above everything")
    menus.wrong(p.cfg)  # "no, not that"
    do(p, "keep this above everything")
    assert len(p.model) == 2


def test_comment_is_a_command_in_english_and_a_question_in_french(program):
    p = program(NPP, model=1)
    do(p, "comment this line")
    assert len(p.model) == 1 and do(p, "comment on fait ça") is None and len(p.model) == 1


def test_grey_none_and_not_for_a_menu(program):
    p = program(NPP, off=["Édition > MAJUSCULE/minuscule > EN MAJUSCULE"])
    with pytest.raises(InstantError, match="grey"):
        do(p, "en majuscule")
    assert do(p, "make the cat purple") is None and p.model  # the model says 0: the usual way
    p.model.clear()
    for said in ("what time is it", "write hello", "open YouTube", "scroll down", "close the program", "go to workspace 3", "why is it blue"):
        assert do(p, said) is None and not p.model, said
    assert p.picked == []


def test_a_program_without_menus_is_asked_once(program):
    p = program([])
    assert do(p, "turn on word wrap") is None and do(p, "turn on word wrap") is None and p.asked == 1


def test_what_is_in_a_menu(program):
    p = program(PAD, app="Notepad")
    assert do(p, "what's in the format menu") == "Format: Word Wrap, Font." and "File, Edit, Format, View, Help" in do(p, "list the menus")
    assert do(p, "show me the view menu") == "View: Zoom, Status Bar."
