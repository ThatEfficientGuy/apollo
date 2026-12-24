import pytest

from freefall.audio.neural_vad import NeuralVAD
from freefall.commands import Command, LineParser
from freefall.providers.openai_compatible import OpenAICompatibleProvider
from freefall.server.listening import agreement
from freefall.types import Frame, Message


def test_cross_model_feedback():
    assert agreement("Open Note Pad!", "open notepad") == "Recognizers agree"
    assert "disagree" in agreement("Open notes", "Open Notepad")
    assert "repeat" in agreement("", "")


def test_neural_gate():
    pytest.importorskip("onnxruntime")
    v = NeuralVAD()
    assert not v.feed(bytes(48000))
    assert "Ready" in v.feedback
    v.probability = lambda _: 0.9
    assert [e.kind for e in v.feed(bytes(9600), emit_speech=False)] == ["start"]
    v.probability = lambda _: 0.01
    assert [e.kind for e in v.feed(bytes(32000), emit_speech=False)] == ["end"]
    assert not v.flush()


@pytest.mark.parametrize("width,height", [(880, 480), (1920, 1080), (1000, 2000)])
def test_opposite_corners(width, height):
    parser = LineParser(width, height, space="norm1000")
    (cmd,) = parser.feed('bbox 250 200 750 300 "search"\n')
    assert cmd.verb == "box"
    assert [cmd.args[k] for k in ("x", "y", "w", "h")] == [width // 4, height // 5, width // 2, height // 10]
    assert cmd.source.startswith("bbox")
    assert not any(isinstance(c, Command) for c in parser.feed("bbox 500 500 10 10\n"))


def test_local_context_window():
    p = OpenAICompatibleProvider(
        "qwen3.5:9b", None, "http://localhost:11434/v1", ollama=True, local=True, think_off=True
    )
    p.context_window = 8192
    a = p.payload([Message("user", "test")], [Frame(b"abc", 10, 10, 0)], 64)
    assert a["options"]["num_ctx"] == 8192
    assert a["messages"][0]["images"] == ["YWJj"]
    assert not a["think"]
    p.local = False
    assert "options" not in p.payload([], [], 64)


def test_refine_large_box_and_leave_click_unchanged():
    from io import BytesIO
    from PIL import Image, ImageDraw
    from freefall.brain.grounding import refine_box

    image = Image.new("RGB", (1920, 1080), "white")
    ImageDraw.Draw(image).rounded_rectangle((480, 216, 1440, 324), 12, outline="black", width=3)
    buf = BytesIO()
    image.save(buf, "JPEG")
    f = Frame(buf.getvalue(), 1920, 1080, 0)
    box, click = LineParser(1920, 1080, space="norm1000").feed('bbox 200 150 800 350 "search"\nclick 500 250\n')
    result = refine_box(box, f, None)
    assert all(abs(result.args[k] - v) <= 2 for k, v in zip(("x", "y", "w", "h"), (480, 216, 960, 108), strict=True))
    assert refine_box(click, f, None).raw == "click 960 270 left"
