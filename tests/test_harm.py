"""Nothing is closed, deleted or sent unless the user's own words ask for it (server/harm.py)."""

import asyncio

import pytest
import screens as S
from test_pilot import Model, click
from world import World, living

from freefall.server import converse, harm
from freefall.server import session as session_module

T = S.T


@pytest.mark.parametrize("name, kind", [
    ("Close", "close"), ("Fermer", "close"), ("×", "close"), ("Quit", "close"), ("Quitter Steam", "close"), ("Close tab", "close"), ("Fermer l'onglet", "close"), ("End task", "close"), ("Log out", "close"), ("Se déconnecter", "close"),
    ("Delete", "delete"), ("Supprimer", "delete"), ("Don't save", "delete"), ("Ne pas enregistrer", "delete"), ("Empty Recycle Bin", "delete"), ("Uninstall", "delete"), ("Vider la corbeille", "delete"),
    ("Send", "send"), ("Envoyer", "send"), ("Buy now", "send"), ("Publier", "send"), ("Place order", "send"),
    ("Close Encounters of the Third Kind", ""), ("Library", ""), ("Closed captions", ""), ("BIBLIOTHÈQUE", ""), ("Posts", ""), ("Sender", ""), ("Fermeture éclair", ""), ("", ""),
])  # fmt: skip
def test_what_a_button_does_is_known_by_its_name(name, kind):
    assert harm.of_name(name) == kind


@pytest.mark.parametrize("keys, kind", [("alt+f4", "close"), ("Ctrl + W", "close"), ("control+w", "close"), ("delete", "delete"), ("ctrl+enter", "send"), ("ctrl+c", ""), ("enter", ""), ("backspace", "")])
def test_and_the_keys_that_do_it(keys, kind):
    assert harm.of_keys(keys) == kind


@pytest.mark.parametrize("kind, said, yes", [
    ("close", "close it", True), ("close", "Okay, can you quit this app", True), ("close", "ferme la fenêtre", True), ("close", "clothes the window", True), ("close", "tu peux fermer ça", True), ("close", "no thanks", True),
    ("close", "Can you put it to the top again? Top center.", False), ("close", "No, not completely to the right, like left of my screen, but 25% to the right.", False),
    ("close", "No, don't close.", False), ("close", "do not close it", False), ("close", "I don't want you to close it", False), ("close", "ne ferme pas la fenêtre", False), ("close", "never close Brave", False), ("close", "minimize it without closing", False),
    ("close", "don't close Brave, close Steam", True), ("close", "open Steam", False), ("close", "it's close to the left", True),
    ("delete", "remove the last line", True), ("delete", "supprime ce fichier", True), ("delete", "open the file", False), ("delete", "don't delete it", False),
    ("send", "send it", True), ("send", "envoie le message", True), ("send", "write a message to Sarah", False), ("send", "don't send it yet", False), ("send", "n'envoie pas", False),
])  # fmt: skip
def test_only_the_users_words_ask_for_it(kind, said, yes):
    assert harm.asks(kind, said) is yes


PAGE = [T("Claude", 100, 40), ("button", "Close", 940, 62, 44, 20), ("button", "Delete", 940, 162, 60, 20), ("button", "Send", 940, 262, 60, 20), T("Fork from here", 900, 600)]


def tries(monkeypatch, tmp_path, said, *replies, before=()):
    """What is done when a model answers `said` with these lines, whatever they are."""

    async def run():
        w = World("Claude", {"start": PAGE}, windows=[("brave", "Brave")], listed=True)
        model = Model(*replies)
        monkeypatch.setattr(session_module, "get_provider", lambda *a, **k: model)
        monkeypatch.setattr(converse, "get_provider", lambda *a, **k: model, raising=False)
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            for one in before:
                await ask(one)
            model.replies = list(replies)
            done, says = await ask(said, most=12)
            return done, says, [x["processName"] for x in w.windows]

    return asyncio.run(run())


BOX = "Hmm, that thing of yours, can you put it higher on the wall again?"


@pytest.mark.parametrize("reply", [click("Close"), 'close "Claude"', 'close "this"', "press alt+f4", "press ctrl+w", click("Delete"), "press delete", click("Send"), "press ctrl+enter"])
def test_a_model_that_tries_does_not_get_it_done(monkeypatch, tmp_path, reply):
    done, _, windows = tries(monkeypatch, tmp_path, BOX, reply, reply, 'say "I could not."')
    assert done == [] and windows == ["Claude", "brave"]


def test_said_a_moment_ago_and_taken_back_is_not_asked(monkeypatch, tmp_path):
    done, _, windows = tries(monkeypatch, tmp_path, "No, don't close it, just look at that thing for me", 'close "Claude"', 'say "Okay."')
    assert done == [] and len(windows) == 2


def test_what_is_asked_for_is_done(monkeypatch, tmp_path):
    done, _, _ = tries(monkeypatch, tmp_path, "Hmm, that thing at the top there, could you maybe press the button that closes it for me", click("Close"), 'done "Closed."')
    assert "click Close" in done


@pytest.mark.parametrize("said, name, yes", [
    ("Log out.", "Close", False), ("log me out", "Log out", True), ("sign out of this account", "Se déconnecter", True), ("déconnecte-moi", "Déconnexion", True), ("close this", "Restart", False), ("close this", "Shut down", False), ("close this", "Log out", False), ("ferme ça", "Éteindre", False),
    ("restart it", "Restart", True), ("restart it", "Close", False), ("restart the download", "Quitter", False), ("close it and log out", "Close", True), ("close it", "Close", True), ("ferme la fenêtre", "Fermer", True), ("shut it down", "Shut down", True), ("turn off the computer", "Close", False), ("redémarre", "Redémarrer", True), ("quit the game", "Exit", True),
])  # fmt: skip
def test_closing_leaving_and_turning_off_are_three_things(said, name, yes):
    from types import SimpleNamespace

    assert harm.allowed(SimpleNamespace(own_words=said), harm.of_name(name), said, name) is yes
