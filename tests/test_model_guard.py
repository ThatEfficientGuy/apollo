"""The switch that keeps Freefall from loading a model on this computer
(freefall.model_guard): for development beside a program that already fills
the GPU."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from freefall import model_guard
from freefall.audio import local_speech
from freefall.providers import _http


@pytest.fixture
def off(monkeypatch):
    monkeypatch.setenv(model_guard.ENV, "1")


@pytest.fixture
def neutral(monkeypatch, tmp_path):
    """No variable and no marker file anywhere above the working folder or the code."""
    monkeypatch.delenv(model_guard.ENV, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(model_guard, "_marker_in", lambda folder: None)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:11434/api/generate",
        "http://127.0.0.1:11434/api/chat",
        "http://localhost:11434/v1/chat/completions",
        "http://localhost:1234/v1/chat/completions",
        "http://127.0.0.1:8178/v1/audio/transcriptions",
        "http://[::1]:8080/completion",
    ],
)
def test_a_request_that_could_load_a_local_model_is_refused(off, url):
    with pytest.raises(model_guard.LocalModelsOff, match="Local models are switched off"):
        model_guard.check_request(url)


@pytest.mark.parametrize(
    "url",
    [
        # Reading what a server has never loads a model.
        "http://localhost:11434/api/tags",
        "http://localhost:11434/api/ps",
        "http://localhost:11434/v1/models",
        "http://localhost:11434/",
        # A server already running its model on another port (Strata).
        "http://127.0.0.1:47831/v1/chat/completions",
        # Hosted models load nothing here.
        "https://api.openai.com/v1/chat/completions",
        # Another computer's Ollama.
        "http://192.168.1.20:11434/api/chat",
    ],
)
def test_reads_other_ports_and_hosted_models_pass(off, url):
    model_guard.check_request(url)


def test_without_the_switch_nothing_is_refused(neutral):
    assert model_guard.switch() is None
    model_guard.check_request("http://localhost:11434/api/generate")
    assert model_guard.speech_problem("whisper:turbo") is None


def test_a_marker_file_above_the_working_folder_turns_it_on(monkeypatch, tmp_path):
    monkeypatch.delenv(model_guard.ENV, raising=False)
    (tmp_path / model_guard.MARKER).write_text("")
    work = tmp_path / "project" / "src"
    work.mkdir(parents=True)
    monkeypatch.chdir(work)
    assert model_guard.switch() == str(tmp_path / model_guard.MARKER)
    # The variable set to 0 overrides the file.
    monkeypatch.setenv(model_guard.ENV, "0")
    assert model_guard.switch() is None


def test_the_shared_client_refuses_before_anything_is_sent(off):
    sent = []

    async def go():
        c = _http.client("http://localhost:11434/v1")
        c._transport = httpx.MockTransport(lambda request: sent.append(request) or httpx.Response(200, json={}))
        with pytest.raises(model_guard.LocalModelsOff):
            await c.post("http://localhost:11434/api/generate", json={"model": "qwen3.5:9b"})
        await c.post("http://localhost:11434/api/tags", json={})
        await _http.aclose_all()

    asyncio.run(go())
    assert [r.url.path for r in sent] == ["/api/tags"]


def test_a_speech_model_is_never_loaded(off, monkeypatch):
    loads = []
    monkeypatch.setattr(local_speech, "Model", lambda spec: loads.append(spec))
    monkeypatch.setattr(local_speech, "_model", None)
    with pytest.raises(local_speech.LocalSpeechError, match="Local models are switched off"):
        local_speech._run("whisper:turbo", b"\0\0" * 1600)
    assert "switched off" in local_speech.problem("whisper:small")
    assert loads == []


def test_a_planner_warm_up_on_ollama_is_refused(off):
    from freefall.config import Config
    from freefall.providers import get_provider

    async def go():
        provider = get_provider("ollama:qwen3.5:9b", Config(provider="ollama:qwen3.5:9b"))
        # Even if the guard failed, this test must never reach a real Ollama.
        c = _http.client(provider.base_url)
        c._transport = httpx.MockTransport(lambda request: sent.append(request) or httpx.Response(200, json={}))
        with pytest.raises(model_guard.LocalModelsOff):
            await provider.warm()
        await _http.aclose_all()

    sent = []
    asyncio.run(go())
    assert sent == []
