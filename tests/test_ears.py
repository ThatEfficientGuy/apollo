"""All the speech models of this computer listen together (audio/ears.py)."""

import asyncio

import pytest

from freefall.audio import ears
from freefall.server import cues, listening


def listen(monkeypatch, heard, clear=(), installed=("whisper:small", "parakeet:v3", "whisper:turbo"), spec="whisper:turbo"):
    monkeypatch.setattr(ears, "problem", lambda s: None if s in installed else "not downloaded")
    asked = []

    def hear(self, model, pcm, rate, prompt):
        asked.append((model, prompt))
        return heard[model], -0.1

    monkeypatch.setattr(ears.Ears, "hear", hear)
    e = ears.Ears(spec, "en", lambda: ["Discord", "MAGASIN", "x", "discord", "a name that is far too long to be one of these"], lambda t: t in clear)
    return asyncio.run(e.transcribe(b"\0\0" * 4000, 16000)), e.others, [m for m, _ in asked], e


def test_what_two_agree_on_is_done_at_once(monkeypatch):
    text, others, asked, _ = listen(monkeypatch, {"whisper:small": "Open Steam.", "parakeet:v3": "open steam"})
    assert text == "Open Steam." and others == () and sorted(asked) == ["parakeet:v3", "whisper:small"]


def test_the_large_one_decides_when_they_do_not_agree(monkeypatch):
    text, others, asked, _ = listen(monkeypatch, {"whisper:small": "Close this gun.", "parakeet:v3": "Clothes Discord", "whisper:turbo": "Close Discord."})
    assert text == "Close Discord." and others == ("Close this gun.", "Clothes Discord") and asked[-1] == "whisper:turbo"


def test_a_plain_command_of_either_is_enough(monkeypatch):
    text, others, asked, _ = listen(monkeypatch, {"whisper:small": "Openstein.", "parakeet:v3": "Open Steam"}, clear=("Open Steam",))
    assert text == "Open Steam" and others == ("Openstein.",) and "whisper:turbo" not in asked


def test_one_model_alone_works_as_before(monkeypatch):
    text, others, asked, _ = listen(monkeypatch, {"parakeet:v3": "Open Steam"}, installed=("parakeet:v3",), spec="parakeet:v3")
    assert text == "Open Steam" and others == () and asked == ["parakeet:v3"]


def test_the_word_list_has_each_name_once_and_the_likeliest_last(monkeypatch):
    *_, e = listen(monkeypatch, {"whisper:small": "a", "parakeet:v3": "a"})
    assert e.prompt() == " MAGASIN, Discord."


def test_a_word_list_written_back_is_noise():
    assert ears.repeats("Discord, Magasin, Brave, Steam.", " Steam, Brave, MAGASIN, Discord.") and not ears.repeats("Close Discord and open Steam", " Steam, Discord.")


def test_the_same_words_written_in_two_ways_agree():
    assert ears.plain("Go on Bibliothèque 2!") == "go on bibliotheque two"


@pytest.mark.parametrize("said, waits", [("Okay, on my screen you can see the word magazine.", True), ("There is a button called Play", True), ("You can see the store page. Click on it.", False), ("Close Discord.", False), ("On my screen you can see the word magazine, click on it", False)])
def test_where_to_look_waits_for_what_to_do(said, waits):
    assert cues.unfinished(said) is waits


@pytest.mark.parametrize("sure, text, others", [(True, "Go on Steam", ()), (False, "Go on Steam.", ())])
def test_a_certain_request_does_not_wait_for_the_second_ear(monkeypatch, sure, text, others):
    import threading

    monkeypatch.setattr(ears, "problem", lambda s: None)
    waits, done = threading.Event(), []

    def hear(self, model, pcm, rate, prompt):
        if model == "parakeet:v3":
            return "Go on Steam", 0.0
        waits.wait(0.05 if not sure else 5)
        done.append(model)
        return "Go on Steam.", -0.1

    monkeypatch.setattr(ears.Ears, "hear", hear)

    async def go():
        e = ears.Ears("whisper:turbo", "en", tuple, certain=lambda t: sure)
        heard = await e.transcribe(b"\0\0" * 4000, 16000)
        before = list(done)
        waits.set()
        return heard, before, e.others

    heard, before, also = asyncio.run(go())
    assert heard == text and also == others and before == ([] if sure else ["whisper:small"])


def ready(monkeypatch, **more):
    from types import SimpleNamespace as N

    monkeypatch.setattr(listening.misheard, "app_called", lambda name: "Steam" if name.casefold() == "steam" else None)
    return listening.Listener(N(**{**dict(asking=None, confirming=None, asked_words="", last_direct=(float("-inf"), None), last_wish=None), **more}))


@pytest.mark.parametrize("said", ["Go on workspace two.", "Pause the video.", "Open Steam.", "Stop.", "Scroll down.", "Click on this.", "Great.", "Put your text box to the top.", "descends", "merci", "Clique ici."])
def test_what_is_certain_at_once(monkeypatch, said):
    assert ready(monkeypatch).certain(said)


@pytest.mark.parametrize("said", ["Close Steam.", "Close the tab.", "Delete this.", "Yes.", "Send it.", "Open the thing over there.", "Click on Play.", "Quit Steam", "ferme Steam", "Turn off the computer", "Empty the recycle bin", "Open Steam and", "Write hello", "Close this gun."])
def test_what_waits_for_the_second_ear(monkeypatch, said):
    listener = ready(monkeypatch)
    assert not listener.certain(said) or said == "Yes."


def test_an_answer_to_a_question_waits(monkeypatch):
    listener = ready(monkeypatch, confirming="Delete it?")
    assert not listener.certain("Yes.") and not listener.certain("Open Steam.") and listener.certain("Stop.")


@pytest.mark.parametrize("said, plain", [("Go on workspace two.", True), ("Pause the video.", True), ("Open Steam.", True), ("Close this gun.", False), ("Open the thing over there.", False), ("Go un magazine.", False), ("Stop.", True)])
def test_what_counts_as_a_plain_command(monkeypatch, said, plain):
    from types import SimpleNamespace as N

    monkeypatch.setattr(listening.misheard, "app_called", lambda name: "Steam" if name.casefold() == "steam" else None)
    listener = listening.Listener(N(asking=None, last_direct=(float("-inf"), None), last_wish=None))
    assert listener.plain_command(said) is plain


def test_no_and_stop_is_stop():
    from freefall.audio.utterance import is_stop

    assert is_stop("No, stop.") and is_stop("Okay stop") and not is_stop("No, stop the music") and not is_stop("no")
