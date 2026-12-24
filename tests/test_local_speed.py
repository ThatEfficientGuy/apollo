"""Speed for models on this computer: smaller screenshots for grid-pointing
local models, Ollama kept loaded, and a warm-up that never calls a hosted
model. Measured on a GTX 1080 Ti with Qwen3.5 9B: a 1920x1080 screenshot
cost about 7 s per step, 1024 px about 1.5 s."""

import asyncio
from io import BytesIO

from PIL import Image

from freefall.config import Config
from freefall.providers import openai_compatible as oc
from freefall.providers.base import Message
from freefall.types import Frame


def screenshot(w=1920, h=1080):
    out = BytesIO()
    Image.new("RGB", (w, h), (30, 90, 200)).save(out, "JPEG")
    return Frame(out.getvalue(), w, h, 1.5, seq=7)


def image_size(payload):
    import base64

    url = payload["messages"][-1]["content"][0]["image_url"]["url"]
    with Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1]))) as im:
        return im.size


def provider(spec, **cfg):
    vendor, _, model = spec.partition(":")
    return oc.create(model, Config(provider=spec, **cfg), vendor)


def test_a_local_grid_model_gets_a_smaller_screenshot():
    p = provider("ollama:qwen3.5:9b")
    payload = p.payload([Message("user", "Task: x")], [screenshot()], 50)
    assert image_size(payload) == (1024, 576)
    assert payload["keep_alive"] == "30m"
    # Already small: sent as captured.
    small = screenshot(800, 450)
    assert p.payload([Message("user", "x")], [small], 50)["messages"][-1]["content"][0]["image_url"]["url"] == (
        small.data_url()
    )


def test_the_cap_follows_config_and_can_be_off():
    assert image_size(provider("ollama:qwen3.5:9b", local_image_edge=768).payload([], [screenshot()], 5)) == (
        768,
        432,
    )
    assert image_size(provider("ollama:qwen3.5:9b", local_image_edge=0).payload([], [screenshot()], 5)) == (
        1920,
        1080,
    )


def test_pixel_models_and_hosted_models_keep_full_frames():
    # A pixel-space model would click in the wrong place on a smaller image.
    assert image_size(provider("ollama:qwen2.5vl:7b").payload([], [screenshot()], 5)) == (1920, 1080)
    # Not on this computer: unchanged, and no Ollama-only fields.
    hosted = oc.OpenAICompatibleProvider("qwen3.5-9b", "k", "https://example.com/v1", image_edge=1024)
    payload = hosted.payload([], [screenshot()], 5)
    assert image_size(payload) == (1920, 1080) and "keep_alive" not in payload


def test_lm_studio_on_this_computer_is_capped_without_ollama_fields():
    p = oc.OpenAICompatibleProvider("qwen3-vl-8b", None, "http://127.0.0.1:1234/v1", local=True, image_edge=1024)
    payload = p.payload([], [screenshot()], 5)
    assert image_size(payload) == (1024, 576) and "keep_alive" not in payload


def test_warm_up_loads_ollama_without_a_prompt_and_never_calls_a_hosted_model(monkeypatch):
    calls = []

    async def fake_post(url, *, payload, **kw):
        calls.append(("post", url, payload))
        return {}

    async def fake_sse(url, *, payload, **kw):
        calls.append(("sse", url, payload))
        yield {"choices": [{"delta": {"content": "o"}}]}

    monkeypatch.setattr(oc, "post_json", fake_post)
    monkeypatch.setattr(oc, "sse_json", fake_sse)
    p = provider("ollama:qwen3.5:9b")
    asyncio.run(p.warm())
    # Load only: no prompt, so Ollama keeps the instructions it cached.
    assert calls == [("post", "http://localhost:11434/api/generate", {"model": "qwen3.5:9b", "keep_alive": "30m"})]
    assert p.warm_keeps_cache
    calls.clear()
    lm = oc.OpenAICompatibleProvider("qwen3-vl-8b", None, "http://127.0.0.1:1234/v1", local=True)
    asyncio.run(lm.warm())
    ((kind, url, payload),) = calls
    assert kind == "sse" and payload["max_tokens"] == 1 and payload["messages"] == [{"role": "user", "content": "ok"}]
    assert not lm.warm_keeps_cache
    calls.clear()
    asyncio.run(oc.OpenAICompatibleProvider("gpt-x", "k", "https://example.com/v1").warm())
    assert calls == []


def test_the_brain_preloads_only_a_model_on_this_computer(monkeypatch):
    from freefall.server import preload

    warmed = []

    class Fake:
        def __init__(self, spec):
            self.spec = spec

        async def warm(self):
            warmed.append(self.spec)

    monkeypatch.setattr("freefall.providers.get_provider", lambda spec, cfg: Fake(spec))
    for spec in ("ollama:qwen3.5:9b", "openai:gpt-6-luna", "chatgpt:default", "fake:demo"):
        asyncio.run(preload(Config(provider=spec)))
    assert warmed == ["ollama:qwen3.5:9b"]

    # A server that is not running only skips the preload.
    class Down(Fake):
        async def warm(self):
            raise OSError("connection refused")

    monkeypatch.setattr("freefall.providers.get_provider", lambda spec, cfg: Down(spec))
    asyncio.run(preload(Config(provider="ollama:qwen3.5:9b")))


def test_the_instructions_are_read_once_alone_before_the_steps(monkeypatch):
    """Without a saved point at their end, every step read them again (1.8 s)."""
    calls = []

    async def fake_post(url, *, payload, **kw):
        calls.append(payload)
        return {}

    async def fake_sse(url, *, payload, **kw):
        calls.append(payload)
        yield {"message": {"content": "done"}, "done": True}

    monkeypatch.setattr(oc, "post_json", fake_post)
    monkeypatch.setattr(oc, "sse_json", fake_sse)
    monkeypatch.setattr(oc, "_read", {})
    system = "Press what is asked.\n" * 200

    def step(p, text=system, images=True):
        async def go():
            async for _ in p.stream([Message("system", text), Message("user", "Task")], images=[screenshot()] if images else []):
                pass

        calls.clear()
        asyncio.run(go())
        return len(calls)

    p = provider("ollama:qwen3.5:9b")
    p.context_window = 32768
    assert step(p) == 2
    first = calls[0]
    assert first["raw"] and first["prompt"].startswith("<|im_start|>system\nPress what") and first["prompt"].endswith("<|im_end|>\n<|im_start|>user\n")
    assert first["options"]["num_ctx"] == 32768 and first["options"]["num_predict"] == 1
    assert step(p) == 1  # still there
    assert step(p, images=False) == 1 and step(p, "Short.") == 1
    # Ahead of a step, asked again: 0.1 s when still there.
    calls.clear()
    asyncio.run(p.read_instructions(system, again=True))
    assert len(calls) == 1
    # Other models have other words around their instructions.
    other = provider("ollama:gemma4:12b")
    other.context_window = 32768
    assert step(other) == 1

    # A server that refuses costs nothing but time.
    async def refuse(url, **kw):
        raise oc.ProviderError("no")

    monkeypatch.setattr(oc, "post_json", refuse)
    oc._read.clear()
    assert step(p) == 1 and not oc._read
