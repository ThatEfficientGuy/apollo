"""OpenAI-compatible Chat Completions streaming: Ollama, LM Studio, vLLM, any
server that speaks /v1/chat/completions. OpenRouter subclasses this."""

from __future__ import annotations

import os
import re
import time
from dataclasses import replace
from io import BytesIO
from typing import AsyncIterator, Sequence
from urllib.parse import urlsplit

import httpx
from PIL import Image

from ..commands import NORM1000, model_space
from ..config import _is_loopback
from ..redact import redact_provider_text
from ._http import post_json, sse_json
from .base import Frame, Message, ProviderError, StreamTiming, ToolSpec

OLLAMA_PORT = 11434
# Thinking off on Ollama. /v1/chat/completions reads `reasoning_effort`
# ("none" turns thinking off; GPT-OSS maps it to "low"); the native /api/chat
# reads `think`. Ollama ignores fields it does not know, so both are sent and
# whichever this Ollama version reads takes effect.
OLLAMA_THINK_OFF = {"reasoning_effort": "none", "think": False}
# Ollama unloads a model after 5 idle minutes; loading it again costs seconds
# before the first step. Keep it for half an hour after each request.
OLLAMA_KEEP_ALIVE = "30m"
# Only the Windows app's private brain invokes the release hook. Never follow
# redirects or involve a proxy, private prompts, API keys or remote endpoints.
_local_models: set[str] = set()

# Instructions Ollama has read by themselves: (model, context, text) and when.
# Qwen3.5 can only go back to a saved point, and the server saves none where
# the instructions end: every step read them again (1.8 s of 4 on a GTX 1080
# Ti). Reading them once alone saves that point; later steps start from it.
_read: dict[tuple[str, int, str], float] = {}
_READ_FOR_S = 25 * 60  # under OLLAMA_KEEP_ALIVE: later the model may be gone
_READS_ALONE = re.compile(r"(?:^|/)qwen3\.5\b", re.I)


class _Ahead:
    """What the model reads, or has read, before it is asked: the screen, while
    the user still speaks. 125 lines take 3 s to read and 0.1 s to answer; read
    before, 0.2 s are left (GTX 1080 Ti, 2026-12-23)."""

    def __init__(self):
        self.text, self.task, self.at, self.unused = "", None, 0.0, 0

    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def drop(self) -> None:
        if self.running():
            self.task.cancel()  # the server stops reading as well
        self.text, self.task = "", None


_ahead = _Ahead()
_AHEAD_KEPT_S = 120.0
_UNUSED = 4  # read for nothing so often: people talk, but not to Apollo
_REST_S = 20.0


def remember_local_model(provider):
    if (
        os.environ.get("FREEFALL_EXIT_WITH_APP") == "1"
        and provider.ollama
        and provider.local
        and provider.base_url.rstrip("/")
        in {f"http://{host}:11434{suffix}" for host in ("localhost", "127.0.0.1") for suffix in ("", "/v1")}
    ):
        _local_models.add(provider.model)


def release_local_models():
    import http.client
    import json
    import time
    import warnings

    _read.clear()
    end = time.monotonic() + 3
    for model in _local_models.copy():
        remaining = end - time.monotonic()
        if remaining <= 0:
            break
        conn = http.client.HTTPConnection("127.0.0.1", OLLAMA_PORT, timeout=remaining)
        try:
            data = json.dumps({"model": model, "keep_alive": 0, "stream": False})
            conn.request("POST", url="/api/generate", body=data, headers={"Content-Type": "application/json"})
            if conn.getresponse().status != 200:
                warnings.warn("Ollama could not release a local model", stacklevel=1)
        except (OSError, http.client.HTTPException):
            warnings.warn("Local Ollama was unavailable on quit", stacklevel=1)
        finally:
            conn.close()


def shrink(frame: Frame, edge: int, quality: int = 80) -> Frame:
    """The frame with its long edge at most `edge`, for the model only. A
    local vision model reads image tokens slowly: on a GTX 1080 Ti a
    1920x1080 screenshot costs about 7 s per step with Qwen3.5 9B, 1024 px
    about 1.5 s. Only for models that point on the 0-1000 grid, where the
    image size does not change what a coordinate means."""
    if edge <= 0 or max(frame.width, frame.height) <= edge:
        return frame
    scale = edge / max(frame.width, frame.height)
    size = (max(1, round(frame.width * scale)), max(1, round(frame.height * scale)))
    with Image.open(BytesIO(frame.jpeg), formats=["JPEG"]) as im:
        out = BytesIO()
        im.convert("RGB").resize(size, Image.Resampling.LANCZOS).save(out, "JPEG", quality=quality)
    return replace(frame, jpeg=out.getvalue(), width=size[0], height=size[1])


def build_payload(model: str, messages: list[Message], images: Sequence[Frame], max_tokens: int) -> dict:
    out: list[dict] = [{"role": m.role, "content": m.content} for m in messages]
    if images:
        if not out or out[-1]["role"] != "user":
            out.append({"role": "user", "content": ""})
        text = out[-1]["content"]
        parts: list[dict] = [{"type": "image_url", "image_url": {"url": f.data_url()}} for f in images]
        if text:
            parts.append({"type": "text", "text": text})
        out[-1]["content"] = parts
    return {
        "model": model,
        "messages": out,
        "stream": True,
        "max_tokens": max_tokens,
        "temperature": 0.2,
        "stream_options": {"include_usage": True},
    }


class OpenAICompatibleProvider:
    supports_images = True
    supports_audio_in = False
    vendor = "openai-compatible"

    def __init__(
        self,
        model: str,
        api_key: str | None,
        base_url: str,
        vendor: str | None = None,
        think_off: bool = False,
        reasoning_effort: str = "",
        ollama: bool = False,
        local: bool = False,
        image_edge: int = 0,
    ):
        if vendor:
            self.vendor = vendor
        # Ollama thinking models spend seconds thinking before the first
        # command line; off unless config keeps it on (is_ollama, create).
        self.think_off = think_off
        # Config reasoning_effort, only from create() below: the OpenRouter,
        # DeepSeek and Vercel subclasses build their own and never send it.
        self.reasoning_effort = reasoning_effort.strip()
        self.model = model
        self.name = f"{self.vendor}:{model}"
        self._key = api_key
        self.base_url = base_url
        self.timing = StreamTiming()
        self.coordinate_space = model_space(model)
        self.context_window: int | None = None
        self.ollama = ollama
        self.local = local  # served on this computer (loopback base URL)
        # Long-edge cap on screenshots sent to a model on this computer (0: none).
        self.image_edge = image_edge if local and self.coordinate_space == NORM1000 else 0

    def headers(self) -> dict[str, str]:
        h = {"content-type": "application/json"}
        if self._key:
            h["authorization"] = f"Bearer {self._key}"
        return h

    @property
    def native_chat(self) -> bool:
        return self.local and self.ollama and self.context_window is not None

    def payload(self, messages: list[Message], images: Sequence[Frame], max_tokens: int) -> dict:
        if self.image_edge:
            images = [shrink(f, self.image_edge) for f in images]
        if self.native_chat:
            rows = [{"role": m.role, "content": m.content} for m in messages]
            if images:
                if not rows or rows[-1]["role"] != "user":
                    rows.append({"role": "user", "content": ""})
                rows[-1]["images"] = [frame.data_url().split(",", 1)[1] for frame in images]
            return {
                "model": self.model,
                "messages": rows,
                "stream": True,
                "keep_alive": OLLAMA_KEEP_ALIVE,
                "think": not self.think_off,
                "options": {"num_ctx": self.context_window, "num_predict": max_tokens, "temperature": getattr(self, "warmth", 0.2)},
            }
        p = build_payload(self.model, messages, images, max_tokens)
        if self.ollama:
            p["keep_alive"] = OLLAMA_KEEP_ALIVE
        if self.think_off:
            p.update(OLLAMA_THINK_OFF)
        elif self.reasoning_effort:
            p["reasoning_effort"] = self.reasoning_effort
        return p

    def _instructions_key(self, text: str) -> tuple[str, int, str] | None:
        if not (self.native_chat and len(text) > 2000 and _READS_ALONE.search(self.model)):
            return None
        return self.model, self.context_window, text

    async def _read_raw(self, prompt: str) -> None:
        await post_json(
            self.base_url.rstrip("/").removesuffix("/v1") + "/api/generate",
            headers=self.headers(),
            payload={
                "model": self.model,
                "prompt": prompt,
                "raw": True,
                "stream": False,
                "keep_alive": OLLAMA_KEEP_ALIVE,
                "options": {"num_ctx": self.context_window, "num_predict": 1, "temperature": 0.2},
            },
            base_url=self.base_url,
        )

    async def read_instructions(self, text: str, again: bool = False) -> None:
        """Have Ollama read the planner's instructions by themselves, in the
        very words the chat request starts with. Costs what the next step then
        saves, or 0.1 s when they are still there. A failure only costs time."""
        key = self._instructions_key(text)
        if key is None or (not again and time.monotonic() - _read.get(key, -_READ_FOR_S) < _READ_FOR_S):
            return
        remember_local_model(self)
        try:
            await self._read_raw(f"<|im_start|>system\n{text.strip()}<|im_end|>\n<|im_start|>user\n")
        except (ProviderError, httpx.HTTPError):
            _read.pop(key, None)
            return
        if len(_read) > 16:
            _read.clear()
        _read[key] = time.monotonic()

    def read_ahead(self, system: str, start: str) -> bool:
        """Begin to read what the next question will start with. Returns at
        once; False: not possible, or not worth it now."""
        import asyncio

        key, now = self._instructions_key(system), time.monotonic()
        if key is None or len(start) < 400:
            return False
        if _ahead.text == start and (_ahead.running() or now - _ahead.at < _AHEAD_KEPT_S):
            return True
        if _ahead.unused >= _UNUSED and now - _ahead.at < _REST_S:
            return False
        _ahead.drop()
        _ahead.text, _ahead.at, _ahead.unused = start, now, _ahead.unused + 1
        _ahead.task = asyncio.create_task(self._read_ahead(system, start))
        return True

    async def _read_ahead(self, system: str, start: str) -> None:
        await self.read_instructions(system)
        try:
            await self._read_raw(f"<|im_start|>system\n{system.strip()}<|im_end|>\n<|im_start|>user\n{start}")
        except (ProviderError, httpx.HTTPError):
            if _ahead.text == start:
                _ahead.text = ""

    async def _settle(self, messages: list[Message], max_tokens: int) -> None:
        """Before a question: what is being read for it is read to the end,
        what is read for another one is given up."""
        import asyncio

        if messages and _ahead.text and str(messages[-1].content).startswith(_ahead.text):
            _ahead.unused, _ahead.at = 0, time.monotonic()
        elif _ahead.running() and max_tokens > 8:
            _ahead.drop()  # a yes or no comes just before the request itself: that waits
        if _ahead.running():
            await asyncio.wait({_ahead.task})

    async def stream(
        self,
        messages: list[Message],
        *,
        images: Sequence[Frame] = (),
        tools: Sequence[ToolSpec] = (),
        max_tokens: int = 800,
    ) -> AsyncIterator[str]:
        if not self.base_url:
            raise ProviderError(f"no base URL for {self.vendor}")
        remember_local_model(self)
        self.timing = StreamTiming()
        if images and messages and messages[0].role == "system":  # the planner
            await self.read_instructions(messages[0].content)
        await self._settle(messages, max_tokens)
        async for ev in sse_json(
            self.base_url.rstrip("/").removesuffix("/v1") + "/api/chat"
            if self.native_chat
            else f"{self.base_url}/chat/completions",
            headers=self.headers(),
            payload=self.payload(messages, images, max_tokens),
            timing=self.timing,
            base_url=self.base_url,
            model_spec=self.name,
        ):
            if "error" in ev:
                err = ev["error"]
                msg = err.get("message", "") if isinstance(err, dict) else str(err)
                raise ProviderError(f"{self.vendor} error: {redact_provider_text(msg)[:200]}")
            if self.native_chat:
                if text := (ev.get("message") or {}).get("content"):
                    self.timing.mark_token()
                    yield text
                if ev.get("done"):
                    self.timing.input_tokens = ev.get("prompt_eval_count")
                    self.timing.output_tokens = ev.get("eval_count")
                    self.timing.truncated = ev.get("done_reason") == "length"
                continue
            for choice in ev.get("choices") or []:
                text = (choice.get("delta") or {}).get("content")
                if text:
                    self.timing.mark_token()
                    yield text
                if choice.get("finish_reason") == "length":
                    self.timing.truncated = True
            usage = ev.get("usage")
            if usage:
                self.timing.input_tokens = usage.get("prompt_tokens")
                self.timing.output_tokens = usage.get("completion_tokens")
        self.timing.mark_done()

    async def warm(self) -> None:
        """Load a model on this computer before the first step needs it.
        Ollama and LM Studio load on demand, which costs seconds on the first
        step. Ollama gets a load-only request: no prompt is evaluated, so the
        instructions it cached from the last step stay cached (a prompt here
        would make the next step read them again, about 1.3 s on a GTX 1080
        Ti). Other local servers get a one-token request. Nothing about the
        screen is sent, and a hosted model is never called here."""
        if not self.local:
            return
        if self.ollama:
            remember_local_model(self)
            root = self.base_url.rstrip("/").removesuffix("/v1")
            await post_json(
                f"{root}/api/generate",
                headers=self.headers(),
                payload={"model": self.model, "keep_alive": OLLAMA_KEEP_ALIVE},
                base_url=self.base_url,
            )
            return
        async for _ in self.stream([Message("user", "ok")], max_tokens=1):
            break

    @property
    def warm_keeps_cache(self) -> bool:
        """Warming again costs nothing on the next step (load-only Ollama)."""
        return self.ollama


def is_ollama(vendor: str, base_url: str) -> bool:
    """The `ollama:` spec, or any compatible spec at Ollama's port on this Mac."""
    if vendor == "ollama":
        return True
    try:
        parts = urlsplit(base_url)
        return parts.port == OLLAMA_PORT and _is_loopback(parts.hostname)
    except ValueError:
        return False


def create(model: str, config, vendor: str = "openai-compatible") -> OpenAICompatibleProvider:
    key_vendor = vendor if vendor in config.key_envs else "openai-compatible"
    base_url = config.base_url(vendor)
    ollama = is_ollama(vendor, base_url)
    think_off = ollama and not config.ollama_think(model)
    try:
        local = _is_loopback(urlsplit(base_url).hostname)
    except ValueError:
        local = False
    return OpenAICompatibleProvider(
        model,
        config.api_key(key_vendor),
        base_url,
        vendor=vendor,
        think_off=think_off,
        reasoning_effort=config.reasoning_effort,
        ollama=ollama,
        local=local,
        image_edge=config.local_image_edge,
    )
