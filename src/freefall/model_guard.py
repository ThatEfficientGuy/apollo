"""A switch that stops Freefall from loading a model on this computer.

For development next to another program that already fills the GPU (for
example an agent served by Strata): loading Qwen3.5 9B or a speech model as
well would push both onto the CPU and freeze the PC. With the switch on:

- no request that could load a model reaches a local model server on its
  usual port (Ollama, LM Studio, vLLM, llama.cpp, the local Whisper server
  and others in MODEL_PORTS). Listing models and health checks still work,
  and so does releasing a model (that unloads, it never loads);
- the speech models (Whisper, Parakeet) are never loaded;
- a model server on another port, such as the one the other program already
  runs, can still be used: it has its model loaded already.

The switch is on when FREEFALL_NO_LOCAL_MODELS is set (not "" or "0"), or
when a file named `.no-local-models` is in the working folder, the folder
this code runs from, or any folder above them. FREEFALL_NO_LOCAL_MODELS=0
turns it off even where such a file exists.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlsplit

from .config import _is_loopback
from .providers.base import ProviderError

ENV = "FREEFALL_NO_LOCAL_MODELS"
MARKER = ".no-local-models"
# The usual ports of servers that load a model when asked to answer.
MODEL_PORTS = {
    11434: "Ollama",
    1234: "LM Studio",
    8000: "vLLM",
    8080: "llama.cpp",
    8178: "the local Whisper server",
    5000: "text-generation-webui",
    5001: "KoboldCpp",
    1337: "Jan",
    4891: "GPT4All",
}
# Requests that only read what a server has: they never load a model.
READ_ONLY = ("/api/tags", "/api/ps", "/api/version", "/models", "/health", "/v1/health")


class LocalModelsOff(ProviderError):
    """A request that would load a model on this computer while the switch is on."""


def _marker_in(folder: Path) -> Path | None:
    for d in (folder, *folder.parents):
        if (d / MARKER).is_file():
            return d / MARKER
    return None


def switch() -> str | None:
    """What turned the switch on (for messages), or None when it is off."""
    env = os.environ.get(ENV, "").strip()
    if env == "0":
        return None
    if env:
        return ENV
    for folder in (Path.cwd(), Path(__file__).resolve().parent):
        try:
            found = _marker_in(folder)
        except OSError:
            continue
        if found:
            return str(found)
    return None


def _why(what: str, source: str) -> str:
    return (
        f"Local models are switched off ({source}), so Freefall did not load {what}. "
        "Use a model server that is already running on another port, or remove the switch."
    )


def check_request(url: str) -> None:
    """Raise LocalModelsOff before a request that could load a local model."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return
    if port not in MODEL_PORTS or not _is_loopback(parts.hostname):
        return
    path = parts.path.rstrip("/")
    if path in ("", "/v1") or path.endswith(READ_ONLY):
        return
    if source := switch():
        raise LocalModelsOff(_why(f"a model through {MODEL_PORTS[port]}", source))


def speech_problem(spec: str) -> str | None:
    """Why a speech model must not load now, or None."""
    if source := switch():
        return _why(f"the speech model {spec}", source)
    return None
