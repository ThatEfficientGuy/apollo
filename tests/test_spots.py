"""What the user points at is remembered as the thing itself, and found again
where it is now (server/spots.py, lesson.py, ways.py). The sentences and the
small clock without a name are the user's own, from Steam, 2026-12-24."""

import asyncio
import io
import time
from types import SimpleNamespace as N

import pytest
import screens as S
from PIL import Image, ImageDraw
from test_pilot import Model
from world import W, World, living

from freefall.server import lesson, pointing, spots, taught, ways


class Shelf(World):
    """Steam's list: a clock and a funnel beside the search box. They tell
    nothing about themselves, and the clock sorts the games."""

    def __init__(self, **k):
        super().__init__("steam", {"start": [], "other": [S.T("Une page", 500, 300), S.T("Rien ici", 500, 340)]}, **k)
        self.shift, self.sorted, self.gone, self.swapped = (0, 0), 0, False, False

    def things(self):
        if self.page != "start":
            return super().things()
        x, y = self.shift
        games = ["Northgard", "Outer Wilds", "Dub Night Live"][:: -1 if self.sorted % 2 else 1]
        rows = [S.T("Rechercher par nom", 100 + x, 185 + y, 140), *[S.T(g, 100 + x, 260 + 30 * i + y) for i, g in enumerate(games)], S.T("TRIER PAR", 900, 500)]
        return [dict(role="text", title=t, x=a, y=b, w=w, h=h) for _, t, a, b, w, h in rows]

    def clock(self):
        return 304 + self.shift[0], 193 + self.shift[1]

    def frame(self):
        im = Image.open(io.BytesIO(super().frame())).convert("RGB")
        d, (x, y) = ImageDraw.Draw(im), self.clock()
        if self.page == "start" and not self.gone:
            c = (90, 170, 250) if self.sorted % 2 else (190, 190, 190)
            if self.swapped:
                d.rectangle([x - 8, y - 8, x + 8, y + 8], fill=(200, 40, 40))
            else:
                d.ellipse([x - 8, y - 8, x + 8, y + 8], outline=c, width=2)
                d.line([x, y, x, y - 5], fill=c, width=2)
                d.line([x, y, x + 4, y], fill=c, width=2)
            d.polygon([(x + 38, y - 8), (x + 54, y - 8), (x + 46, y + 6)], outline=(190, 190, 190))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=85)
        return out.getvalue()

    def click(self, x, y):
        cx, cy = self.clock()
        if self.page == "start" and not self.gone and abs(x - cx) < 10 and abs(y - cy) < 10:
            self.did.append("the clock")
            self.sorted += 1
            return
        super().click(x, y)


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(lesson, "RESTS_S", 0.6)

    async def silent(*a, **k):
        return ""

    monkeypatch.setattr(lesson, "_model", silent)


async def nothing(*a):
    pass


def sitting(monkeypatch, tmp_path, w, script, model=None):
    from freefall.server import session as session_module

    model = model or Model('say "I do not know."')
    monkeypatch.setattr(session_module, "get_provider", lambda *a, **k: model)

    async def go():
        async with living(w, monkeypatch, tmp=tmp_path) as (s, ask):
            s.listener = N(speaking=False, held="", unheard=float("-inf"), finished=lambda: None, asleep=False, waiting=[], stop=nothing)

            async def say(text):
                """As in the ear: a sentence of the lesson is only noted."""
                if s.lesson is not None and (h := taught.hear(s, text)) is not None and h.keys[0] == "told":
                    w.said.clear()
                    lesson.told(s, text)
                    for _ in range(60):
                        await asyncio.sleep(0.05)
                        if w.said:
                            break
                    return [], " | ".join(w.said)
                return await ask(text, 12)

            async def rest(x, y):
                w.pointer = (x, y)
                await asyncio.sleep(1.0)

            await script(s, say, rest)
            s.listener = None  # noqa
            return taught.load(s.cfg)

    return asyncio.run(asyncio.wait_for(go(), 60))


TEACHES = "Okay, so I will teach you how to create our activity results."


def test_the_users_lesson_about_a_button_without_a_name(monkeypatch, tmp_path):
    w, out = Shelf(), []

    async def script(s, say, rest):
        s.stuck_on = (time.monotonic(), "Trier par activité récente.", "Steam")  # it had just gone wrong
        await say(TEACHES)
        await rest(306, 195)
        out.append((await say("So basically you need to click on this button right there."))[1])
        await say("Quand j'ai dit \"triez\" par \"activité récente\" click.")
        out.append((await say("You just click here."))[1])  # the same place again: no second click
        out.append((await say("I'm finished"))[1])
        out.append((await say("Yes."))[1])
        await rest(1200, 800)  # the mouse is somewhere else now
        for said in ("Trier par activité récente.", "Sort by Recent Activity.", "Tried by recent activities."):
            before = w.sorted
            did, says = await say(said)
            assert "the clock" in did and w.sorted == before + 1, (said, did, says)
            out.append(says)

    (row,) = sitting(monkeypatch, tmp_path, w, script)
    assert "I see it" in out[0] and "right of “Rechercher par nom”" in out[0]
    assert out[1].startswith(("Yes", "Oui"))
    assert "je fais ceci" in out[2] or "I do this" in out[2]
    assert len(row["spots"]) == 1 and row["steps"][-1] in row["spots"] and "activité récente" in row["name"].casefold()
    assert "Tried by recent activities" in row["also"]  # heard so once: known from now on


@pytest.mark.parametrize("shift", [(500, 260), (0, 90), (900, 0)])
def test_the_page_moved_and_the_same_button_is_pressed(monkeypatch, tmp_path, shift):
    w = Shelf()

    async def script(s, say, rest):
        await say("I'm going to teach you how to sort my games")
        await rest(304, 193)
        await say("You click on this button")
        await say("I'm finished")
        await say("yes")
        w.shift = shift
        await rest(304, 193)  # the old place, where nothing is now
        did, says = await say("Sort my games")
        assert did == ["the clock"], (did, says)

    sitting(monkeypatch, tmp_path, w, script)


@pytest.mark.parametrize("change", [dict(gone=True), dict(swapped=True), dict(page="other")])
def test_what_is_not_there_is_never_guessed(monkeypatch, tmp_path, change):
    w = Shelf()

    async def script(s, say, rest):
        await say("I'm going to teach you how to sort my games")
        await rest(304, 193)
        await say("You click on this button")
        await say("I'm finished")
        await say("yes")
        for k, v in change.items():
            setattr(w, k, v)
        await rest(304, 193)
        did, says = await say("Sort my games")
        assert not [d for d in did if "click" in d or "clock" in d] and "can't find" in says and "click here" in says, (did, says)

    sitting(monkeypatch, tmp_path, w, script)


def test_click_here_after_he_could_not_do_it_teaches_him(monkeypatch, tmp_path):
    w, out = Shelf(), []

    async def script(s, say, rest):
        await say("Trier par activité récente.")
        assert s.stuck_on and s.stuck_on[1] == "Trier par activité récente."
        await rest(304, 193)
        did, says = await say("Clique ici.")
        out.append(says)
        assert did == ["the clock"]
        await rest(1300, 900)
        assert (await say("trier par activité récente"))[0] == ["the clock"]

    (row,) = sitting(monkeypatch, tmp_path, w, script)
    assert row["how"] == "shown" and row["name"] == "Trier par activité récente" and ("remember" in out[0] or "souviens" in out[0])


def test_that_was_wrong_forgets_what_was_just_shown(monkeypatch, tmp_path):
    w = Shelf()

    async def script(s, say, rest):
        await say("Trier par activité récente.")
        assert s.stuck_on
        await rest(304, 193)
        await say("Clique ici.")
        assert [r["how"] for r in taught.load(s.cfg)] == ["shown"]
        await say("No, that's wrong.")
        assert taught.load(s.cfg) == []

    sitting(monkeypatch, tmp_path, w, script)


def test_a_real_click_on_a_button_without_a_name(monkeypatch, tmp_path):
    """They click it themselves: the app tells only where."""
    w = Shelf()

    async def script(s, say, rest):
        await say("I'm going to teach you how to sort my games")
        await rest(304, 193)
        x, y = s.trail[-1][1:]
        assert lesson.did(s, {"kind": "click", "name": "", "app": "steam", "x": x, "y": y})
        assert lesson.did(s, {"kind": "click", "name": "", "app": "steam", "x": x, "y": y}) is None  # the same one
        await say("I'm finished")
        await say("yes")
        w.shift = (300, 200)
        await rest(900, 900)
        assert (await say("Sort my games"))[0] == ["the clock"]

    sitting(monkeypatch, tmp_path, w, script)


def test_a_named_button_is_known_by_its_name(monkeypatch, tmp_path):
    pages = {"start": [S.T("Export", 300, 400), S.T("Cancel", 500, 400)], "later": [S.T("Cancel", 300, 400), S.T("Export", 1300, 700)]}
    w = World("Photos", pages, {"Export": lambda w: w.did.append("exported")})

    async def script(s, say, rest):
        await say("I'm going to teach you how to get my picture out")
        await rest(320, 407)
        assert "“Export”" in (await say("you click on this"))[1]
        await say("I'm finished")
        await say("yes")
        w.page = "later"  # what stands at the old place is Cancel now
        await asyncio.sleep(0.5)
        did, says = await say("Get my picture out")
        assert did == ["click Export", "exported"], (did, says)

    sitting(monkeypatch, tmp_path, w, script)


@pytest.mark.parametrize(
    "said, way",
    [
        ("So basically you need to click on this button right there.", "click"), ("Right there.", "click"), ("You just click here.", "click"), ("Tu cliques juste là", "click"), ("you right click on this", "right"), ("then you double-click here", "double"), ("And then this one.", "click"),
        ("Click once.", None), ("don't click on that", None), ("this is the library", None), ("you see this text here is wrong", None), ("click on the button called Save", None), ("there is a menu", None), ("look at that", None),
    ],
)  # fmt: skip
def test_when_they_point(said, way):
    assert pointing.shows(said) == way


def test_where_the_hand_rested_and_not_where_it_went():
    trail = [(0.0, 5, 5), (7.0, 300, 190), (7.3, 303, 192), (9.4, 700, 700), (9.5, 900, 900)]
    assert lesson.rested(trail, 9.7) == (303, 192)
    assert lesson.rested([(0.0, 40, 40)], 100.0) == (40, 40)
    assert lesson.rested([], 1.0) is None


def test_a_picture_of_a_button_never_holds_a_page():
    w = Shelf()
    frame = N(jpeg=w.frame(), width=W, height=1080)
    spot = spots.take(None, frame, (304, 193))
    assert len(spot["look"]) < 4000 and spots.take(None, N(jpeg=w.frame(), width=W, height=1080), (1500, 900)) is None  # nothing there


def test_the_names_of_a_lesson():
    one = lesson.Lesson("create our activity results")
    one.asked = "Trier par activité récente."
    for said in ("Okay, what I say triggered by recent activities.", "When I say it trilé par Activité Récentes.", "In French."):
        one.tell(said)
    found = lesson.names(one)
    assert len(found) == 4 and "triggered by recent activities" in found and "ctivit" in found[0]
    assert ways._on(N(remembers=None))
