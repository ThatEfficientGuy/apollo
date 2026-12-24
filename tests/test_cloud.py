import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from brain_host import as_brain_host
from test_instant import client, send, until

from freefall.instant import InstantError
from freefall.providers import openai_compatible as api
from freefall.server import answers, listening, windows_tasks as tasks


@pytest.mark.parametrize(
    ("request_text", "kind"),
    [
        ("Go in alt plus five.", "workspace"),
        ("Okay, close blender.", "close_app"),
        ("Okay, I want you to press the X on the top right corner of Blender.", "close_app"),
        ("Okay so open a new Brave tab and go on excuses channel", "unclear_channel"),
        ("Open YouTube and go on excuses channel.", "unclear_channel"),
        ("Okay, open YouTube in a new tab and go on excuses channel", "unclear_channel"),
        ("Okay, I meant like go an XQC three letters XQC", "open"),
        (
            "Okay now take that sphere and put two eyes one nose and one mouth to make it into the shape of a face",
            "unsupported_face",
        ),
        ("Okay, so this does not look like a face. I want a face.", "unsupported_face"),
        (
            "Okay, stop saying that you are done until I see two eyes, one nose and one mouth and make this fear look like a face. Alright?",
            "unsupported_face",
        ),
        ("Tell me a joke", "chat"),
        ("Hey Freefall, what's gravity?", "chat"),
        ("How do I sculpt a face in Blender?", "chat"),
        ("Research how to sculpt a face in Blender.", "research"),
    ],
)
def test_recorded(request_text, kind):
    intent = tasks.match(request_text)
    assert intent.kind == kind
    if kind == "open":
        assert intent.text == "https://www.youtube.com/channel/UCmDTrq0LNgPodDOFZiSbsww"


@pytest.mark.parametrize(
    "phrase",
    [
        "Don't close Blender",
        "he said close blender",
        "close blender and discard changes",
        "don't research blender",
        "Open Blender",
    ],
)
def test_no_shortcut(phrase):
    assert tasks.match(phrase) is None


def test_close_without_force(monkeypatch):
    from test_windows_direct import session

    w = dict(id="00000000-0000-0000-0000-000000000012", processName="blender", handle=123, title="draft")
    mock = AsyncMock(side_effect=[{"windows": [w]}, {"windows": [w]}, {}, {"windows": []}])
    monkeypatch.setattr(tasks, "cli", mock)
    s = session()
    assert "Blender" in asyncio.run(tasks.run(s, tasks.match("close blender")))
    s.request.assert_not_awaited()  # a clear name closes at once; the window's own Save dialog still shows
    mock.assert_any_await("command", "--id", w["id"], "close")


def test_cannot_claim_done():
    result = SimpleNamespace(status="done", summary="Finished", verified_p=None)
    brain = SimpleNamespace(cfg=SimpleNamespace(guide=False, dry_run=False), said=[], evidence={})
    assert tasks.completion_problem("Create a shape", result, brain)
    brain.evidence[1] = ("click", "unverified")
    brain.said = ["I'll do it."]
    assert tasks.completion_problem("Create a shape", result, brain)
    brain.said = []
    brain.evidence[2] = ("type", "verified")
    assert not tasks.completion_problem("Type this text", result, brain)


def test_local_only(monkeypatch):
    monkeypatch.setattr(api, "_local_models", set())
    monkeypatch.setenv("FREEFALL_EXIT_WITH_APP", "1")
    client_mock = MagicMock()
    client_mock.getresponse.return_value.status = 200
    monkeypatch.setattr("http.client.HTTPConnection", lambda *a, **kw: client_mock)
    for url in ["https://elsewhere.invalid", "http://localhost:11434/v1", "http://127.0.0.1:9999"]:
        api.remember_local_model(SimpleNamespace(local=True, ollama=True, base_url=url, model=url))
    api.release_local_models()
    client_mock.request.assert_called_once()
    call = client_mock.request.call_args
    assert call.args == ("POST",) and call.kwargs["url"] == "/api/generate"
    assert json.loads(call.kwargs["body"]) == {"model": "http://localhost:11434/v1", "keep_alive": 0, "stream": False}


def test_named_chat():
    judge = listening.AddressedDecider(None, chat=True)
    for phrase, expected in [("Freefall, tell me a joke", 1), ("Freefall, don't research Blender", 0)]:
        a = asyncio.run(judge.decide([listening.ALWAYS_ON], text=phrase))
        assert a[0].probability == expected


def test_manual_links_and_private_query():
    index = '<a href="mesh/cube.html">Cube</a><a href="//x.invalid/x.html">Cube</a><a href="../escape.html">Cube</a>'
    assert answers.pages(index, "research Blender cube", "blender") == ["mesh/cube.html"]
    with pytest.raises(InstantError):
        asyncio.run(answers.references("research private business names"))


def test_chat_output_is_inert(monkeypatch):
    as_brain_host(monkeypatch, "windows")

    async def stream(messages, *, max_tokens):
        assert len(messages) == 2
        yield "click 10 10"

    monkeypatch.setattr(answers, "get_provider", lambda *a: SimpleNamespace(stream=stream, local=True))

    async def check():
        async with client("drive") as (ws, s):
            s.platform = "windows"
            await send(ws, "input.text.append", text="Tell me a joke")
            assert (await until(ws, "say"))["text"] == "click 10 10"
            await until(ws, "task.updated", state="done")
            assert s.serial == 0
            await send(ws, "input.text.append", text="Make this sphere a face")
            assert "can't reliably" in (await until(ws, "error"))["message"]
            await until(ws, "task.updated", state="stopped")
            assert s.serial == 0

    asyncio.run(check())


def test_python_library_links_stay_under_index(monkeypatch):
    async def read(client, url):
        if url == "https://docs.python.org/3/library/index.html":
            return '<a href="json.html">json</a>'
        assert url == "https://docs.python.org/3/library/json.html"
        return '<div role="main">' + "Reference " * 12 + "</div>"

    monkeypatch.setattr(answers, "fetch", read)
    sources = asyncio.run(answers.references("Research Python JSON"))
    assert sources[0][0].endswith("/library/json.html")
