"""The model reads the screen while the user still speaks (pilot.read_ahead,
sight.carried, openai_compatible.read_ahead)."""

import asyncio
import re

import pytest
import screens as S
from test_pilot import Model, click, table
from world import World, living

from freefall.config import Config
from freefall.providers import get_provider, openai_compatible
from freefall.providers.base import Message
from freefall.server import pilot, sight
from freefall.server import session as session_module

T = S.T
LONG = "A long line about bread, with flour, water, salt and yeast, that goes on and on until nobody wants to read it any more, but the end counts"
PAGE = [T("Library", 100, 100), T("Store", 100, 200), T("Friends", 100, 300), T("Downloads", 100, 400), T("20:21", 1500, 60), T(LONG, 100, 500, 900)]


def seen(rows):
    t = table(rows)
    t.base, t.rows = t.shown, None
    return t


def test_nothing_changed_and_little_changed():
    old, same = seen(PAGE), seen(PAGE)
    numbers, rows, news = sight.carried(old, same.elements, same.base)
    assert news == [] and rows == sight.rows(old, old.base) and all(sight.element_name(same.elements[m]) == sight.element_name(old.elements[n]) for n, m in numbers.items())
    later = seen([*[r for r in PAGE if r[1] not in ("20:21", "Friends")], T("20:22", 1500, 60), T("News", 100, 600)])
    numbers, rows, news = sight.carried(old, later.elements, later.base)
    clock, friends = (next(n for n in old.base if sight.element_name(old.elements[n]) == name) for name in ("20:21", "Friends"))
    assert f"[{clock}] 20:22" in news and f"[{friends}] is gone" in news and friends not in numbers and len(news) == 2
    assert all(sight.element_name(later.elements[m]) == sight.element_name(old.elements[n]) for n, m in numbers.items() if n != clock)


def test_another_page_is_read_again():
    assert sight.carried(seen(PAGE), (new := seen([T(f"Row {i}", 400, 100 + 40 * i) for i in range(12)])).elements, new.base) is None


class Reader(Model):
    def __init__(self, *replies):
        super().__init__(*replies)
        self.ahead = []

    def read_ahead(self, system, start):
        self.ahead.append(start)
        return True


def told(monkeypatch, tmp_path, said, reply, change=None):
    """What the model had read when `said` came, what it was asked, what was done."""

    async def run():
        w, model = World("Steam", {"start": PAGE}, windows=[("brave", "Google")]), Reader(reply)
        monkeypatch.setattr(session_module, "get_provider", lambda *a, **k: model)
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            front = s.front_elements()
            pilot.read_ahead(s, model, await front.read(s.ring.newest(), "", whole=True))
            if change:
                w.pages["start"] = change(PAGE)
            done, says = await ask(said, most=12)
            return model.ahead, model.prompts, done, says

    return asyncio.run(asyncio.wait_for(run(), 40))


@pytest.mark.parametrize("said", ["would you take me to where my pals are", "what does the long line say at its end?", "emmène-moi voir mes copains", "I'd rather have the thing about downloading"])
def test_whatever_is_said_it_starts_the_same(monkeypatch, tmp_path, said):
    ahead, prompts, _, _ = told(monkeypatch, tmp_path, said, 'say "Fine."')
    assert len(ahead) == 1 and "Library" in ahead[0] and prompts and prompts[0].startswith(ahead[0])
    assert ("but the end counts" in prompts[0]) is said.endswith("?")  # a question gets the long texts, after the list


def test_a_clock_does_not_make_it_read_again_and_the_click_is_right(monkeypatch, tmp_path):
    def later(page):
        return [T("New here", 100, 40), *[T("20:22", 1500, 60) if r[1] == "20:21" else r for r in page]]

    ahead, prompts, done, _ = told(monkeypatch, tmp_path, "would you take me to where my pals are", click("Friends"), later)
    assert prompts[0].startswith(ahead[0]) and "20:22" in prompts[0].split("ALSO ON SCREEN")[1] and "New here" in prompts[0].split("ALSO ON SCREEN")[1]
    assert done == ["click Friends"]


def test_what_is_new_can_be_clicked(monkeypatch, tmp_path):
    _, _, done, _ = told(monkeypatch, tmp_path, "would you take me to that fresh stuff", click("Party tonight"), lambda page: [T("Party tonight", 700, 300), *page])
    assert done == ["click Party tonight"]


# --------------------------------------------------------------- the provider


class Server:
    """Ollama, made up: what it was asked, and how long it takes to read."""

    def __init__(self, monkeypatch, reads=0.2):
        self.raw, self.given_up, self.chats, self.reads = [], [], [], reads

        async def post(url, *, headers, payload, base_url):
            try:
                await asyncio.sleep(self.reads)
            except asyncio.CancelledError:
                self.given_up.append(payload["prompt"])
                raise
            self.raw.append(payload["prompt"])
            return {}

        async def sse(url, *, payload, **k):
            self.chats.append((payload, len(self.raw)))
            yield {"message": {"content": "ok"}, "done": True}

        monkeypatch.setattr(openai_compatible, "post_json", post)
        monkeypatch.setattr(openai_compatible, "sse_json", sse)
        monkeypatch.setattr(openai_compatible, "_ahead", openai_compatible._Ahead())
        monkeypatch.setattr(openai_compatible, "_read", {})
        self.model = get_provider("ollama:qwen3.5:9b", Config(provider="ollama:qwen3.5:9b"))
        self.model.context_window = 32768  # as answers.configure_local does

    async def ask(self, user, most=100):
        async for _ in self.model.stream([Message("system", RULES), Message("user", user)], max_tokens=most):
            pass


RULES, SCREEN = "You control a computer. " * 200, "SCREEN\n" + "[1] Library\n" * 60


def test_the_request_waits_for_the_rest_and_reads_it_once(monkeypatch):
    async def run():
        o = Server(monkeypatch)
        assert o.model.read_ahead(RULES, SCREEN) and o.model.read_ahead(RULES, SCREEN)
        await asyncio.sleep(0.25)
        await o.ask(SCREEN + "The user said: go")
        return o

    o = asyncio.run(run())
    assert len(o.raw) == 2 and o.raw[1].endswith(SCREEN) and o.chats[0][1] == 2 and not o.given_up


def test_another_question_does_not_wait(monkeypatch):
    async def run():
        o = Server(monkeypatch, reads=5)
        openai_compatible._read[o.model._instructions_key(RULES)] = 1e12
        o.model.read_ahead(RULES, SCREEN)
        await asyncio.sleep(0.05)
        await asyncio.wait_for(o.ask("Rewrite this text."), 1)
        return o

    o = asyncio.run(run())
    assert len(o.given_up) == 1 and len(o.chats) == 1


def test_talk_that_is_not_for_him_makes_him_rest(monkeypatch):
    async def run():
        o = Server(monkeypatch, reads=0)
        begun = [o.model.read_ahead(RULES, SCREEN + str(i)) for i in range(6)]
        openai_compatible._ahead.at -= 30
        return begun, o.model.read_ahead(RULES, SCREEN + "later")

    begun, later = asyncio.run(run())
    assert begun == [True] * 4 + [False] * 2 and later is True


def test_a_server_that_is_gone_stops_nothing(monkeypatch):
    async def run():
        o = Server(monkeypatch)

        async def gone(*a, **k):
            raise openai_compatible.ProviderError("gone")

        monkeypatch.setattr(openai_compatible, "post_json", gone)
        o.model.read_ahead(RULES, SCREEN)
        await o.ask(SCREEN + "go")
        return o

    assert len(asyncio.run(run()).chats) == 1


def test_speech_starts_it():
    import inspect

    from freefall.server import listening

    assert re.search(r"front\.read\(frame, \"\", whole=True\)\s+s\.read_ahead\(table\)", inspect.getsource(listening.Listener.glances))
