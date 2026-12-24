"""The window in front, listed for Drive over the whole screen: which control
is meant, where it is now, and nothing pressed that was not asked for."""

import asyncio
import time
from types import SimpleNamespace as N

import pytest

from freefall.brain.loop import Brain, asked_for, is_list
from freefall.brain.prompt import system_prompt
from freefall.commands import Command, Rejected, parse_line
from freefall.elements import ElementTable
from freefall.instant import InstantError
from freefall.server import asked, here, popup
from freefall.server.dispatch import recoverable, takes_effect_once
from freefall.server.front import FrontElements, FrontTable, choose, closes_window, page_of, still_there
from freefall.server.session import Session


def el(role, name, x=100, y=100, w=80, h=24, **more):
    return dict(role=role, title=name, x=x, y=y, w=w, h=h, **more)


ROWS = [
    el("field", "Search products", y=200),
    el("button", "Search", x=300, y=200),
    el("link", "Orders", y=230),
    el("field", "Name", y=260, value="Ada"),
    el("field", "Email", y=290, value="ada@example.com"),
    el("field", "City", y=320),
    el("combobox", "Country", y=350, value="Canada"),
    el("checkbox", "Send me the newsletter", y=380),
    el("button", "Save", y=410),
    el("button", "Delete account", x=300, y=410),
    el("button", "Add Red mug to cart", y=500),
    el("button", "Add Blue mug to cart", x=300, y=500),
    el("button", "Add Green lamp to cart", x=500, y=500),
    el("field", "Password", y=600),
]


def table(rows=ROWS):
    rows = dict(enumerate(rows, 1))
    front = FrontTable("t", 1, 1920, 1080, rows, False)
    front.shown = list(rows)
    return front


@pytest.mark.parametrize(
    "said, lines",
    [
        ("add the blue mug to my cart", ["press #12"]),
        ("add the red mug and the green lamp to my cart", ["press #11", "press #13"]),
        ("replace the name with Bob", ['set #4 "Bob"']),
        ("Replace Ada with Bob", ['set #4 "Bob"']),  # the email only contains it
        ("type Paris in the city field", ['type #6 "Paris"']),
        ("clear the email field", ['set #5 ""']),
        ("choose France as the country", ['type #7 "France"']),
        ("open the orders page", ["press #3"]),
        ("put Bob as the name and Paris as the city", ['set #4 "Bob"', 'type #6 "Paris"']),
        ("type Paris in the city field and press save", ['type #6 "Paris"', "press #9"]),
        ('type "rock and roll" in the city field', ['type #6 "rock and roll"']),
        ("search for a lamp in this shop", ['type #1 "lamp"']),
        # Not one control, not the user's words, or not an order: the planner's.
        ("add a mug to my cart", None),
        ("click add to cart", None),
        ("write a poem about my name in the city field", None),
        ("type my name in the name field", None),
        ("type salt and pepper in the search box", None),
        ("put secret in the password field", None),
        ("press save and close the window", None),
        ("don't press save", None),
        ("should I add the blue mug to my cart?", None),
        ("how do I save this", None),
        ("save", None),
    ],
)
def test_a_plain_request_names_its_control(said, lines):
    assert [s.line for s in here.resolve_all(said, table())] == (lines or [])


def test_a_search_uses_the_pages_own_button_not_enter():
    (step,) = here.resolve_all("search for a lamp in this shop", table())
    assert step.then == "press #2"


def test_an_open_question_is_looked_at_first_but_a_notice_bar_is_not_one():
    bar = el("button", "Got it", y=80, dialog="Infobar Brave uses product analytics")
    asks = el("button", "Allow", y=80, dialog="shop.test wants to know your location")
    assert here.resolve_all("add the blue mug to my cart", table([*ROWS, bar]))
    assert not here.resolve_all("add the blue mug to my cart", table([*ROWS, asks]))


def test_scroll_to_something():
    assert here.scroll_to("scroll down and press load more products") == (False, "load more products", True)
    assert here.scroll_to("scroll up until you see the reviews") == (True, "reviews", False)
    for other in ("scroll down", "scroll to the bottom", "scroll down and tell me what you see", "go down to the shop"):
        assert here.scroll_to(other) is None


def test_a_question_about_the_page_is_read_on_the_page():
    assert here.speaks_of("what does the green lamp cost?", table())
    assert not here.speaks_of("what is the capital of France?", table())
    assert not here.speaks_of("who made Python", table())


def test_the_page_comes_before_the_browser_around_it():
    rows = {
        1: el("button", "Minimize", x=1800, y=5),
        2: el("tab", "Test shop", y=5),
        3: el("document", "Test shop", x=0, y=120, w=1920, h=900),
        4: el("button", "Save", y=400),
    }
    assert choose(rows, "press save") == [4, 2]
    assert choose(rows, "minimize this") == [4, 1, 2]


def test_a_named_element_is_found_again_and_a_twin_is_not_guessed():
    old = el("button", "Add", y=100)
    assert still_there(old, {1: el("button", "Add", y=300)})["y"] == 300
    assert still_there(old, {1: el("button", "Add", y=300), 2: el("button", "Add", y=500)}) is None
    tab = el("tab", "Shop")
    assert still_there(tab, {1: el("tab", "Shop - Memory usage - 25.2 MB")})


class Client:
    """Answers each ax.query with the next of `tables`, then the last one."""

    def __init__(self, *tables):
        self.tables, self.state = list(tables), {}

    def front(self):
        front = FrontElements(self)

        async def query(frame):
            rows = self.tables.pop(0) if len(self.tables) > 1 else self.tables[0]
            return ElementTable("t", 1, 1920, 1080, dict(enumerate(rows, 1)), False)

        front._query = query
        return front


def click(element):
    cmd = parse_line(f"click {element['x'] + 40} {element['y'] + 12} left", width=1920, height=1080)
    cmd.element = element
    return cmd


FRAME = N(width=1920, height=1080, seq=1)


def test_a_click_follows_its_button_and_waits_until_it_stands_still():
    at = [el("button", "Load more", y=y) for y in (900, 700, 600, 600)]
    front = Client(*([e] for e in at)).front()
    front.scrolled_at = time.monotonic()
    sent = asyncio.run(front.follow(click(at[0]), FRAME))
    assert (sent.args["x"], sent.args["y"]) == (140, 612)


def test_a_click_whose_button_is_gone_is_not_sent():
    front = Client([el("button", "Buy now")]).front()
    assert asyncio.run(front.follow(click(el("button", "Cancel")), FRAME)) is None


def by_pointer(line, request, rows=ROWS):
    front = table(rows)
    me = N(table=front, task=request, _hit=lambda x, y: None, _already=0)
    return Brain._by_pointer(me, [parse_line(line, width=1920, height=1080, elements=front)])


@pytest.mark.parametrize(
    "line, request_, raw",
    [
        ("press #9", "press save", ["click 140 422 left"]),
        ("click #12 left x2", "the blue mug", ["click 340 512 left"]),
        ('type #6 "Paris"', "I live in Paris", ["click 140 332 left", 'type "Paris"']),
        ('type #4 "Bob"', "replace the name with Bob", ["click 140 272 left", "press control+a", 'type "Bob"']),
        ('type #4 "Ada Lovelace"', "write my full name", ["click 140 272 left", "press control+a", 'type "Ada Lovelace"']),
        ('set #5 ""', "clear the email", ["click 140 302 left", "press control+a", "press backspace"]),
        ('type #7 "France"', "I moved to France", ["click 140 362 left", 'type "France"', "press tab"]),
    ],
)
def test_a_numbered_line_becomes_real_clicks_and_keys(line, request_, raw):
    assert [c.raw.replace("ctrl", "control") for c in by_pointer(line, request_)] == raw


def test_what_the_field_holds_is_not_typed_again():
    rows = [el("field", "Name", value="Ada Lovelace")]
    (out,) = by_pointer('type #1 "Ada Lovelace"', "write my name", rows)
    assert isinstance(out, Rejected) and "already holds" in out.reason
    assert all(isinstance(c, Command) for c in by_pointer('type #1 "Ada Lovelace"', "write my name again", rows))


def test_a_number_that_is_no_field_or_another_button_is_refused():
    for line in ('type #9 "Bob"', 'press #9 "Delete account"'):
        assert isinstance(parse_line(line, width=1920, height=1080, elements=table()), Rejected)


@pytest.mark.parametrize(
    "request_, name, refused",
    [
        ("put Bob as the name", "Save", True),
        ("type hello in the chat", "Send", True),
        ("type Bob in the name field and save", "Save", False),
        ("fill the form and submit it", "Submit order", False),
        ("change my name to Bob", "Save", False),
        ("type Bob in the name field", "Search", False),
    ],
)
def test_writing_is_not_saving(request_, name, refused):
    assert asked.uninvited_press(request_, name) is refused


def test_youtube_is_not_a_shop():
    url = "https://www.youtube.com/results?search_query=lamp"
    assert asked.uninvited_site("search for a lamp in this shop", url)
    assert not asked.uninvited_site("find a video about lamps", url)
    assert not asked.uninvited_site("search for a lamp in this shop", "https://example.com/")


def test_what_happens_twice_when_pressed_twice():
    assert takes_effect_once(el("button", "Add Blue mug to cart"))
    assert takes_effect_once(el("checkbox", "Newsletter"))
    for name in ("Next", "Five", "Increase volume", "+"):
        assert not takes_effect_once(el("button", name))


def test_small_judgements():
    assert is_list(el("combobox", "Country", value="Canada"))
    assert not is_list(el("combobox", "Search", value="cats")) and not is_list(el("combobox", "Country"))
    assert asked_for(el("button", "Add Blue mug to cart"), "add the blue mug to my cart")
    assert not asked_for(el("button", "Delete account"), "add the blue mug to my cart")


def test_the_prompt_says_how_the_list_works_only_there():
    front = system_prompt(platform="windows", elements=True, front_window=True)
    assert "set #N" in front and "Do only what was asked" in front
    assert "set #N" not in system_prompt(platform="windows", elements=True)


def test_a_browser_in_front_is_known_by_its_kind_alone():
    """"Search for cats", "full screen" and the tab shortcuts have to know that
    a browser is in front; any other app is known by its program's name."""
    from freefall.instant import is_browser
    from freefall.server.session import Session

    def front(**state):
        return Session.front_app(N(state=state))

    assert is_browser(front(frontmost_bundle="windows.browser"))
    assert front(frontmost_bundle="windows.notepad") == "Notepad" and front() is None
    assert front(frontmost_bundle="windows.discord") == "Discord" and front(frontmost_bundle="windows.code") == "Visual Studio Code"
    assert front(frontmost_app="Notes", frontmost_bundle="windows.browser") == "Notes"


@pytest.mark.parametrize(
    "said, seconds",
    [
        ("skip forward 10 seconds", 10),
        ("go back 10 seconds", -10),
        ("rewind", -10),
        ("jump ahead two minutes", 120),
        ("recule de 10 secondes", -10),
        ("go 5 minutes", None),
        ("go back 3 tabs", None),
        ("skip the intro", None),
        ("skip this", None),
    ],
)
def test_jumping_in_a_video(said, seconds):
    from freefall.server import everyday

    intent = everyday.match(said, "Brave")
    assert (int(intent.text) if intent and intent.kind == "seek" else None) == seconds
    if seconds:
        assert everyday.match(said, None) is None  # no browser in front


WATCH = el("field", "Address and search bar", x=400, y=100, value="youtube.com/watch?v=abc")


def onscreen_run(what, rows, *args, state=None):
    from freefall.server import onscreen

    sent = []

    async def ax_query():
        return rows

    async def raw(lines):
        sent.extend(lines)

    session = N(ax_query=ax_query, ring=N(newest=lambda: None), ax_frame=None, state=state or {})
    return asyncio.run(getattr(onscreen, what)(session, N(raw=raw), *args)), sent


def test_a_jump_needs_a_video_and_no_text_box():
    assert onscreen_run("seek", [WATCH], 30) == ("30 seconds ahead.", ["press l"] * 3)
    assert onscreen_run("seek", [WATCH], -10) == ("10 seconds back.", ["press j"])
    assert onscreen_run("seek", [dict(WATCH, value="youtube.com/results?search_query=a")], 30) == (None, [])
    assert onscreen_run("seek", [WATCH], 30, state={"ax_focus": {"role": "field"}}) == (None, [])


def test_go_back_presses_the_browsers_button_not_alt_left():
    """GlazeWM takes Alt+Left for itself."""
    from freefall.server import onscreen

    back, page = el("button", "Back", x=80, y=100), el("button", "Back", x=500, y=600)
    assert onscreen.history(("alt", "left")) == onscreen.history(("option", "left")) == "left"
    assert onscreen.history(("control", "left")) is None
    assert onscreen_run("go_through_history", [page, back], "left") == ("", ["click 120 112"])
    assert onscreen_run("go_through_history", [dict(back, enabled=False)], "left") == ("There is no page to go back to.", [])
    assert onscreen_run("go_through_history", [page, back], "right") == (None, [])


CALCULATOR = [el("button", n, x=20 * i) for i, n in enumerate(
    ["Clear", "Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Plus", "Minus", "Multiply by", "Divide by", "Equals", "Decimal separator"], 1)]  # fmt: skip


@pytest.mark.parametrize(
    "said, keys",
    [
        ("use the calculator to multiply 55 by 55", ["Clear", "Five", "Five", "Multiply by", "Five", "Five", "Equals"]),
        ("what is 12 plus 30? do it in the calculator", ["Clear", "One", "Two", "Plus", "Three", "Zero", "Equals"]),
        ("press the plus button and then press 5", ["Plus", "Five"]),
        ("open the calculator", []),
    ],
)
def test_a_sum_on_the_calculators_own_keys(said, keys):
    assert [s.element["title"] for s in here.resolve_all(said, table(CALCULATOR))] == keys


@pytest.mark.parametrize(
    "said, answer",
    [
        ("compute 55 times 55", "3,025."),
        ("what's 15% of 80", "12."),
        ("10 divided by 4", "2.5."),
        ("10 divided by 3", "About 3.333333."),
        ("2 + 3 * 4", "14."),
        ("what is 5 over 0", "That divides by zero, so there is no answer."),
        ("multiply 6 by 7", "42."),
        ("subtract 3 from 10", "7."),
        ("combien font 12 fois 12", "144."),
        ("what is 3 minutes", None),
        ("12/22", None),
        ("2026-12-22", None),
        ("tab 5", None),
    ],
)
def test_sums_are_worked_out(said, answer):
    from freefall.server import answers

    assert answers.arithmetic(said) == answer


def test_words_go_in_as_said_where_the_keyboard_is():
    from freefall.server import everyday

    def match(said, field=True):
        intent = everyday.match(said, None, field)
        return intent and (intent.kind, intent.text, intent.keys)

    assert match("type I like cats and dogs") == ("type", "I like cats and dogs", ())
    assert match("new line") == ("press", "", ("shift", "return"))
    assert match("delete that") == ("press", "", ("backspace",))
    # Without a field "delete that" may be a file.
    assert match("delete that", False) is None and match("new line", False) is None
    for said in ("type what I say", "type hello and send it", "type hello in the search box", "type an email to bob"):
        assert match(said) is None


PAGE_ = [el("field", "Text Editor", w=1500, h=900, value="I like cats and dogs")]


def test_a_word_is_replaced_in_a_short_notepad_page():
    page = table(PAGE_)
    page.plain = True
    for said in ("replace cats with birds", "change cats to birds"):
        assert [s.line for s in here.resolve_all(said, page)] == ['set #1 "I like birds and dogs"']
    assert not here.resolve_all("replace cats with birds", table(PAGE_))  # Word: not written over


def test_the_page_is_not_written_out_a_second_time():
    page, line = table(PAGE_), 'type #1 "I like birds and dogs"'
    me = N(table=page, task="fix the text", _hit=lambda x, y: None)
    (out,) = Brain._by_pointer(me, [parse_line(line, width=1920, height=1080, elements=page)])
    assert isinstance(out, Rejected) and "there already" in out.reason
    page.plain = True
    out = Brain._by_pointer(me, [parse_line(line, width=1920, height=1080, elements=page)])
    assert [c.raw for c in out][1:] == ["press control+a", 'type "I like birds and dogs"']


@pytest.mark.parametrize(
    "heard, meant",
    [
        ("Free fall stop.", "stop."),
        ("Hey free fall pause the video.", "pause the video."),
        ("Freefal ouvre le bloc-notes.", "ouvre le bloc-notes."),
        ("open Blender, Freefall", "open Blender"),
        ("Close Freefall", "Close Freefall"),
        ("what is free fall", "what is free fall"),
        ("search for free fall on YouTube", "search for free fall on YouTube"),
    ],
)
def test_the_name_is_not_part_of_the_request(heard, meant):
    from freefall.server import cues

    assert cues.called(heard)[1] == meant


def test_a_request_said_by_name_starts_without_it():
    """Speech recognition writes "Free fall": by name, "stop" did not stop."""
    started, stopped = [], []

    async def start(text, user=False):
        started.append(text)

    async def stop():
        stopped.append(True)

    me = N(start=start, stop=stop, guard_tripped=lambda: False, telemetry=None)
    asyncio.run(Session.listen(me, b"", transcript="Free fall open Blender."))
    asyncio.run(Session.listen(me, b"", transcript="Hey free fall stop."))
    assert started == ["open Blender."] and stopped == [True]


# ------------------------------------------------- something lies over the page
PAGE = el("document", "Shop", x=70, y=180, w=1800, h=880)
MUG = el("button", "Add Blue mug to cart", x=390, y=720, w=90, h=30)


def spot(role, x, y, w, h):
    return dict(role=role, x=x, y=y, w=w, h=h)


@pytest.mark.parametrize(
    "under, covered",
    [
        ([spot("button", 390, 720, 90, 30), spot("document", 70, 180, 1800, 880)], False),
        ([spot("text", 400, 725, 60, 20), spot("button", 390, 720, 90, 30)], False),  # the words on it
        ([spot("group", 70, 180, 1790, 880), spot("document", 70, 180, 1800, 880)], True),  # a backdrop
        ([spot("text", 380, 715, 110, 40), spot("document", 70, 180, 1800, 880)], False),  # its label
        ([spot("window", 0, 0, 1920, 1080)], False),  # nothing was looked at
        ([spot("group", 70, 50, 1840, 1020)] * 3 + [spot("window", 70, 50, 1840, 1020), spot("group", 0, 0, 1920, 1080)], False),  # Steam: the sheet it draws on, measured
        ([spot("group", 300, 400, 900, 500), spot("window", 70, 50, 1840, 1020)], True),  # a bubble of the browser itself
        ([spot("group", 70, 180, 1790, 880), spot("document", 70, 180, 1800, 880), spot("window", 70, 50, 1840, 1020)], True),  # a backdrop, the whole way up
        ([], False),
        (None, False),
    ],
)
def test_what_lies_over_a_button(under, covered):
    assert popup.lies_over(MUG, under) is covered


def test_a_popup_is_left_by_refusing_and_never_by_the_browsers_own_close():
    """The only "Close" on top was the browser's: it closed the browser."""
    rows = [
        PAGE,
        el("button", "Close", x=1880, y=10, w=30, h=20),
        el("button", "Accept all", x=500, y=400),
        el("button", "Close", x=600, y=400),
        el("button", "Reject all", x=700, y=400),
        MUG,
    ]
    t = table(rows)
    page = page_of(t.elements)
    assert [n for n in popup.ways_out(t, page)] == [5, 4]
    assert popup.ways_out(table(rows[:3]), page) == []
    assert popup.ways_out(t, None) == []
    # A form with the user's words in it is not thrown away.
    form = [*rows, el("field", "Message", x=500, y=300, value="Dear Bob", dialog="New message")]
    assert popup.ways_out(table(form), page) == []


def covered_session(rows, on_top):
    """A session whose page has `rows`; `on_top()` says what lies under a point."""
    sent = []

    async def ax_query(at=None):
        s.ax_at = on_top(at) if at else None
        return [dict(e) for e in rows]

    async def raw(lines):
        sent.extend(lines)

    s = N(ax_query=ax_query, ax_frame=[1920, 1080], ax_at=None, capabilities={"ax.query", "ax.at"}, state={}, ring=N(newest=lambda: FRAME), front_app=lambda: "Brave")
    front = FrontElements(s)
    s._close_popup = lambda *a: Session._close_popup(s, *a)
    s._do_step = lambda b, front, step, frame: Session._do_step(s, b, front, step, frame)
    b = N(elements=front, raw=raw, timings=[], cfg=N(dry_run=False))
    return s, b, sent


def test_a_popup_is_closed_and_then_the_button_is_pressed():
    no = el("button", "No thanks", x=600, y=400)
    rows, sent = [PAGE, no, MUG], []

    def on_top(at):
        if no in rows and sent:
            rows.remove(no)
        hit = [spot(**{k: e[k] for k in ("role", *"xywh")}) for e in (no, MUG) if e in rows and e["x"] <= at[0] <= e["x"] + e["w"] and e["y"] <= at[1] <= e["y"] + e["h"]]
        return hit if hit and (no not in rows or hit[0]["y"] == 400) else [spot("group", 70, 180, 1790, 880)]

    s, b, sent = covered_session(rows, on_top)

    async def raw(lines):
        sent.extend(lines)
        if no in rows:
            rows.remove(no)

    b.raw = raw
    said = asyncio.run(Session.do_here(s, b, "add the blue mug to my cart", FRAME))
    assert len(sent) == 2 and said.startswith("I closed") and "Pressed “Add Blue mug to cart”" in said


def test_a_popup_with_no_way_out_is_told_and_nothing_is_pressed():
    rows = [PAGE, el("button", "Accept all", x=600, y=400), el("button", "Close", x=1880, y=10, w=30, h=20), MUG]
    s, b, sent = covered_session(rows, lambda at: [spot("group", 70, 180, 1790, 880)])
    with pytest.raises(Exception, match="lies over “Add Blue mug to cart”"):
        asyncio.run(Session.do_here(s, b, "add the blue mug to my cart", FRAME))
    assert not sent


def test_a_covered_click_of_the_planner_is_not_sent():
    s, b, _ = covered_session([PAGE, MUG], lambda at: [spot("group", 70, 180, 1790, 880)])
    front = b.elements

    async def go():
        t = await front.read(FRAME, "")
        line = next(f"press #{n}" for n, e in t.elements.items() if e["title"] == MUG["title"])
        return await front.follow(click(MUG), FRAME), line

    got, _ = asyncio.run(go())
    assert got is None and front.over
    assert recoverable("covered", "drive")


def test_a_button_called_all_is_pressed():
    t = table([el("button", "Accept all"), el("button", "Reject all", y=200)])
    assert [s.line for s in here.resolve_all("press accept all", t)] == ["press #1"]
    assert not here.resolve_all("press all the buttons", t)


def test_no_site_of_the_models_own_choice_for_something_on_this_page():
    assert asked.uninvited_site("add the blue mug to my cart", "https://www.amazon.com", page=True)
    assert not asked.uninvited_site("add the blue mug to my cart", "https://www.amazon.com")
    assert not asked.uninvited_site("open amazon", "https://www.amazon.com", page=True)
    assert not asked.uninvited_site("put amazon.com in a new tab", "https://www.amazon.com", page=True)


def test_close_about_the_page_never_means_the_window():
    """"Press close" with a dialog on the page went for the browser's Close."""
    rows = [PAGE, el("button", "Close", x=1880, y=10, w=30, h=20), el("tab", "Shop", x=80, y=10), MUG]
    t = table(rows)
    page = page_of(t.elements)
    assert closes_window(rows[1], page, "press close")
    assert not closes_window(rows[1], page, "close the window") and not closes_window(rows[1], page, "close this tab")
    assert not closes_window(el("button", "Close", x=600, y=400), page, "press close")
    assert not closes_window(rows[1], None, "press close")  # no web page: a dialog of Windows
    assert not here.resolve_all("press close", t)
    assert 2 not in choose(t.elements, "press close") and 2 in choose(t.elements, "press close in this window")


@pytest.mark.parametrize("said", ["close the popup", "Close this dialog.", "press close", "dismiss that", "close the cookie banner", "ferme la bannière", "get rid of this ad"])
def test_the_popup_goes(said):
    assert here.leaves(said)


@pytest.mark.parametrize("said", ["close it", "close the window", "close this tab", "close Blender", "send a message", "close the message window"])
def test_something_else_is_closed(said):
    assert not here.leaves(said)


def test_a_popup_without_a_button_gets_escape():
    s, b, sent = covered_session([PAGE, el("button", "Close", x=1880, y=10, w=30, h=20), MUG], lambda at: [spot("group", 70, 180, 1790, 880)])
    asyncio.run(Session.do_here(s, b, "press close", FRAME))
    assert sent == ["press escape"]


@pytest.mark.parametrize(
    "said, name, other",
    [
        ("like this video", "like this video along with 8,658 other people", "Like this comment along with 3 other people"),
        ("dislike this video", "Dislike this video", "Dislike this comment"),
        ("subscribe to this channel", "Subscribe to Lofi Girl.", "Subscriptions"),
        ("press share", "Share", "Share feedback"),
    ],
)
def test_the_buttons_under_a_video(said, name, other):
    from freefall.server import everyday, onscreen

    pressed = []

    async def raw(lines):
        pressed.extend(lines)

    async def go(rows):
        async def ax_query(at=None):
            return rows

        s = N(ax_query=ax_query, capabilities={"ax.query"}, ax_frame=[1920, 1080], ring=N(newest=lambda: FRAME), target_app=None)
        return await onscreen.button(s, N(raw=raw), everyday.match(said, "Brave").text)

    assert asyncio.run(go([el("button", name), el("button", other, y=300)])).split()[0] in ("Pressed", "Here")
    assert pressed == ["click 140 112"]
    with pytest.raises(InstantError, match="on screen"):  # never another button, or the planner's guess
        asyncio.run(go([el("button", other, y=300)]))
    assert len(pressed) == 1


SAVE = [el("button", n, x=300 + 90 * i, y=500, dialog="Notepad Do you want to save changes to notes.txt?") for i, n in enumerate(["Save", "Don't Save", "Cancel"])]


@pytest.mark.parametrize(
    "said, button",
    [("don't save", "Don't Save"), ("press don't save", "Don't Save"), ("Don’t save.", "Don't Save"), ("press save", "Save"), ("press cancel", "Cancel")],
)
def test_a_button_whose_name_says_not(said, button):
    (step,) = here.resolve_all(said, table(SAVE))
    assert step.element["title"] == button


def test_not_is_never_read_past():
    only_save = table([SAVE[0], SAVE[2]])
    for said in ("don't save", "don't press save", "do not save", "never save", "press don't save"):
        assert not here.resolve_all(said, only_save)


@pytest.mark.parametrize(
    "said, does",
    [
        ("save", "press Save"),
        ("Yes, save it.", "press Save"),
        ("don't save", "press Don't Save"),
        ("Do not save.", "press Don't Save"),
        ("close without saving", "press Don't Save"),
        ("cancel", "press Cancel"),
        ("no", "press Cancel"),  # nothing is lost by a plain no
        ("never mind", "press Cancel"),
        ("yes", None),  # yes to what
        ("open Blender", None),
        ("ne pas enregistrer", "press Don't Save"),
    ],
)
def test_the_answer_to_save_changes(said, does):
    from freefall.server.questions import Unsaved

    question = Unsaved.shown("Notepad", ["Save", "Don't Save", "Cancel"])
    assert "Notepad" in question.text and question.answer(said) == does
    assert Unsaved.shown("App", ["Yes", "No", "Cancel"]) is None


@pytest.mark.parametrize(
    "rows, buttons",
    [
        (SAVE, ["Save", "Don't Save", "Cancel"]),
        ([*SAVE, el("field", "File name", dialog="Save As")], []),  # something to fill in
        ([MUG], []),
        ([el("button", "Got it", dialog="Infobar")], []),
    ],
)
def test_a_question_in_front_is_seen(rows, buttons):
    from freefall.server import windows_tasks

    async def ax_query():
        return rows

    assert asyncio.run(windows_tasks.dialog_buttons(N(front_elements=lambda: True, ax_query=ax_query))) == buttons


FORM = [PAGE, el("field", "Name", y=260, value="Ada"), el("field", "City", y=290), el("button", "Save", y=320), el("field", "Message", y=350, value="Dear Bob")]


@pytest.mark.parametrize(
    "said, steps",
    [
        ("press save twice", ["press #4", "press #4"]),
        ("Click Save three times.", ["press #4"] * 3),
        ("appuie sur save 2 fois", ["press #4", "press #4"]),
        ("press save 90 times", []),
        ("change the city to Rome and save the form", ['type #3 "Rome"', "press #4"]),
        ("save the form", ["press #4"]),
        ("save the form as a file", []),
    ],
)
def test_counted_presses_and_the_form(said, steps):
    assert [s.line for s in here.resolve_all(said, table(FORM))] == steps


def typed(line, task):
    me = N(table=table(FORM), task=task, _hit=lambda x, y: None, _already=0)
    return [c.raw for c in Brain._by_pointer(me, [parse_line(line, width=1920, height=1080, elements=me.table)])], me._already


def test_a_forms_field_is_filled_not_added_to():
    """ "Name Bob" over Ada became AdaBob, and was saved."""
    fill = "fill in the form with name Bob and city Paris, then save"
    assert "press control+a" in typed('type #2 "Bob"', fill)[0]
    assert "press control+a" not in typed('type #5 "See you"', fill)[0]  # a message is written on
    assert "press control+a" not in typed('type #2 "Bob"', "add Bob to the name in the form")[0]
    assert typed('type #2 "Ada"', fill)[1] == 1  # there already


def planning(request, said=(), ran=0):
    out = N(notes=[], cut=[])
    me = N(
        _planned=True, _acts_on_windows=lambda: True, _request=lambda: request, said=list(said), _turn_ran=ran, _already=0, _held_for=None,
        _last_here=N(element=el("link", "Orders")), clock=N(now=lambda: 0.0), _finish_timing=lambda t: None, feedback=out.notes,
        interrupt=out.cut.append, _blocked_step=lambda *a: None, _done_summary="x",
    )  # fmt: skip
    return me, out


def test_an_answer_waits_until_the_page_was_seen():
    from freefall.server.dispatch import SessionBrain

    say = parse_line('say "There is 1 order."')
    hold = lambda me: SessionBrain.holds_blind_answer(me, say, N(extra={}), None)  # noqa: E731
    me, out = planning("open the orders page and tell me how many there are", ran=1)
    assert hold(me) and out.cut and out.notes and me._done_summary is None
    assert not hold(me)  # once: then it has looked
    assert not hold(planning("open the orders page and tell me how many there are")[0])  # nothing changed
    assert not hold(planning("open the orders page", ran=1)[0])  # nobody asked
    me, out = planning("open the orders page", said=["There is 1 order."])
    assert hold(me) and not out.cut  # the same words are not said twice


def test_work_that_is_done_ends():
    from freefall.server.dispatch import SessionBrain

    async def nothing():
        return None

    async def still():
        return me.still

    def turn(me, ran, already, *verbs):
        me._turn_ran, me._already, me._turn_verbs = ran, already, set(verbs)
        return asyncio.run(SessionBrain.request_met(me))

    me = N(owes_answer=lambda: False, _acts_on_windows=lambda: True, _ran=[("click", "")], _refused_turn=False, _idle_turns=0, _skipped_same=False, _done_summary=None, _settle=still, still=True, _did_here=nothing, _request=lambda: "fill in the form and save")
    assert turn(me, 3, 0, "click") is None
    assert turn(me, 0, 2, "click") is None  # told once that it is all done
    assert turn(me, 0, 2, "click") == "Done"
    me._idle_turns = 0
    assert turn(me, 0, 2, "click", "done") == "Done"
    me._idle_turns = 0
    assert turn(me, 0, 1, "say", "click") == "Done"  # its answer, and a press made before
    me._idle_turns, me.still = 0, False
    assert turn(me, 0, 1, "click") == "Done"  # what it pressed showed on the screen


@pytest.mark.parametrize("said, chat", [("what is my email on this page", False), ("how many orders are on this page", False), ("what is the capital of France", True), ("who is on the moon", True), ("what is the most expensive item", False), ("which one is the cheapest one", False), ("how many things are in my cart", False), ("how many chats are there", False), ("how many conversations do I have", False), ("how many planets are there", True), ("what's the total", False), ("how many things can I buy", False), ("how many calories do I need", True), ("what is the best thing to eat", True), ("who was the first president", True), ("what is the largest planet", True), ("quel est le produit le moins cher", False)])
def test_a_question_about_the_page_is_read_there(said, chat):
    from freefall.server import windows_tasks

    found = windows_tasks.match(said)
    assert (found is not None and found.kind == "chat") is chat


@pytest.mark.parametrize(
    "said, line, then",
    [
        ("copy the email address", "press #5", "press control+a\npress control+c"),
        ("erase the name and write Zoe", 'set #4 "Zoe"', None),
        ("clear the email and then type zoe@test.com", 'set #5 "zoe@test.com"', None),
    ],
)
def test_copy_and_write_anew(said, line, then):
    (step,) = here.resolve_all(said, table(ROWS))
    assert (step.line, step.then) == (line, then)


def test_the_clients_key_names_are_the_key_tables():
    """Windows reports "ctrl": `release` then ended the task with a KeyError."""
    from freefall.act.keys import KEY_CODES
    from freefall.server.dispatch import held_names

    assert held_names(["ctrl", "alt", "win", "shift"]) == ["control", "option", "cmd", "shift"]
    assert all(k in KEY_CODES for k in held_names(["ctrl", "alt", "win", "shift"]))
    assert held_names(["mouse_left"]) == ["mouse_left"]


CART = [PAGE, el("link", "Orders", y=200), *(el("button", f"Add {n} to cart", x=300 * i, y=700) for i, n in enumerate(["Red mug", "Blue mug", "Green lamp"], 1))]


@pytest.mark.parametrize(
    "said, steps",
    [
        ("add the red mug", ["press #3"]),
        ("add a red mug and a blue mug then open the orders page", ["press #3", "press #4", "press #2"]),
        ("add a mug", []),  # which one
        ("add two green lamps and one red mug", ["press #5", "press #5", "press #3"]),
        ("add 3 blue mugs to my cart", ["press #4"] * 3),
        ("add two mugs", []),
        ("add 20 red mugs", []),
        ("add Bob", []),
    ],
)
def test_things_added_by_their_name(said, steps):
    assert [s.line for s in here.resolve_all(said, table(CART))] == steps


@pytest.mark.parametrize("name, verb", [("Orders", "el_press"), ("Order", "el_press"), ("Spotify", "open"), ("https://example.com", "open")])
def test_a_link_in_front_is_pressed_not_opened_as_a_program(name, verb, monkeypatch):
    from freefall.server.dispatch import SessionBrain

    monkeypatch.setattr("freefall.server.misheard.app_called", lambda n: None)
    me = N(table=table(CART), _planned=True, _acts_on_windows=lambda: True)
    assert SessionBrain._on_the_page(me, parse_line(f'open "{name}"')).verb == verb


def test_find_the_word_is_the_browsers_own_find():
    from freefall.server import everyday

    assert everyday.match("find the word lamp", "Brave").text == "lamp"
    assert everyday.match("find the text red mug on this page", "Brave").kind == "find_on_page"


def test_a_link_is_not_followed_again_from_its_own_page():
    from freefall.server.dispatch import SessionBrain

    def again(name, request="put my order history on screen", last=None):
        me = N(_last_here=last or N(verb="click", element=el("link", name)), _request=lambda: request)
        return SessionBrain._opened_just_now(me, el("link", name))

    assert again("Orders")
    assert not again("Next page") and not again("2") and not again("Load more")
    assert not again("Orders", "press orders three times")
    assert not again("Orders", last=N(verb="type", element=el("link", "Orders")))


@pytest.mark.parametrize(
    "said, plain",
    [
        ("Can you open the downloads folder?", "open the downloads folder"),
        ("Scroll down a bit more.", "Scroll down a bit"),
        ("Could you please scroll up more", "scroll up"),
        ("Open Blender", "Open Blender"),
        ("Load more", "Load more"),
    ],
)
def test_politeness_is_left_out(said, plain):
    from freefall.server import everyday

    assert everyday.plain(said) == plain


@pytest.mark.parametrize(
    "said, kind",
    [
        ("Hmm this is boring, can you skip this video?", "control"),
        ("I think it's too loud, can you turn the volume down?", "control"),
        ("Can you open the downloads folder?", "open"),
        ("write to Bob, could you open the door please", "here"),  # the planner's
    ],
)
def test_the_request_after_thinking_aloud(said, kind):
    from test_instant import client

    async def go():
        async with client("drive", provider="fake:demo", decider="fake") as (_, s):
            s.platform, s.state["frontmost_app"], s.capabilities = "windows", "Brave", {"ax.query"}
            got = []
            s.start_instant = lambda text, intent, *a, **k: got.append(intent.kind)
            await s.start(said, user=True)
            return got

    assert asyncio.run(go()) == [kind]


NAMED_FORM = [PAGE, *(el("field", n, y=100 * i, value="") for i, n in enumerate(["Name", "Email address", "City"], 1)), el("button", "Save", y=600)]


@pytest.mark.parametrize(
    "said, steps",
    [
        ("fill in the form with name Bob and email bob@test.com and save it", ['type #2 "Bob"', 'type #3 "bob@test.com"', "press #5"]),
        ("fill out the form: name is Bob Smith, city Rome", ['type #2 "Bob Smith"', 'type #4 "Rome"']),
        ("fill in the form with my details", []),
        ("fill in the form with name Bob and phone 123", []),  # no such field: the planner says so
        ("fill in the form with name Bob or Max", []),
    ],
)
def test_a_form_filled_in_one_go(said, steps):
    assert [s.line for s in here.resolve_all(said, table(NAMED_FORM))] == steps


def test_what_it_did_itself_needs_no_second_look():
    from freefall.server.dispatch import _ITS_OWN_WORK, _WANTS_TO_KNOW

    wants = lambda said: bool(_WANTS_TO_KNOW.search(_ITS_OWN_WORK.sub("", said)))
    assert not wants("add the cheapest thing and tell me what you added")
    assert not wants("save it and tell me when you're done")
    assert wants("add the lamp and tell me what it costs") and wants("open it and tell me what you see")


ANGLAIS = [
    PAGE, el("field", "Name", y=100, value="Ada"), el("field", "Email", y=140, value="a@b.c"), el("field", "City", y=180), el("field", "Search products", y=60),
    el("button", "Save", y=300), el("link", "Orders", y=30), el("link", "Help center", x=300, y=30), el("button", "Search", x=300, y=60), el("combobox", "Country", y=220, value="Canada"),
]  # fmt: skip


@pytest.mark.parametrize(
    "said, steps",
    [
        ("mets Lyon comme ville et enregistre", ['type #4 "Lyon"', "press #6"]),
        ("ouvre la page des commandes", ["press #7"]),
        ("ouvre la page d'aide", ["press #8"]),
        ("remplace le nom par Zoé", ['set #2 "Zoé"']),
        ("change le nom pour Zoé", ['set #2 "Zoé"']),
        ("écris bonjour dans la recherche", ['type #5 "bonjour"']),
        ("enregistre le formulaire", ["press #6"]),
        ("remplis le formulaire avec nom Bob et ville Paris et enregistre", ['set #2 "Bob"', 'type #4 "Paris"', "press #6"]),
    ],
)
def test_a_french_request_on_an_english_page(said, steps):
    assert [s.line for s in here.resolve_all(said, table(ANGLAIS))] == steps


@pytest.mark.parametrize(
    "said, kind",
    [
        ("mets Lyon comme ville", None),
        ("mets du jazz", "find"),
        ("mets la vidéo suivante", "control"),
        ("mets pause", "control"),
        ("retourne à la page précédente", "press"),
        ("passe à l'onglet suivant", "press"),
        ("zoome un peu", "press"),
        ("écris bonjour dans la recherche", None),
        ("écris bonjour tout le monde", "type"),
    ],
)
def test_french_everyday_words(said, kind):
    from freefall.server import everyday, onscreen

    found = everyday.match(said, "Brave", True) or onscreen.request(said)
    assert (found.kind if found else None) == kind


LONG = "I like dogs and cats. The waves crash on the shore, a silent song they pour."


@pytest.mark.parametrize(
    "task, text, lost",
    [
        ("make the first word uppercase", LONG[:60], True),
        ("make the first word uppercase", LONG.upper()[:60], True),
        ("make the first word uppercase", "HEY " + LONG[2:], False),
        ("remove the last sentence", LONG[:21], False),
        ("write a poem", "Roses are red and violets are blue", False),
        ("write hello", "hello", False),
    ],
)
def test_a_text_is_never_written_over_by_its_own_beginning(task, text, lost):
    from freefall.brain.loop import loses_text

    assert loses_text(LONG, text, task) is lost


def test_the_planner_sees_the_whole_text_of_a_small_page():
    lines = table([PAGE, el("field", "Text Editor", w=900, h=600, value=LONG)]).lines()
    assert LONG in "\n".join(lines)
    assert "…" in "\n".join(table([PAGE, el("field", "Text Editor", w=900, h=600, value="x" * 200)]).lines())


@pytest.mark.parametrize(
    "said, yes",
    [
        ("make the first word uppercase", True), ("translate it to French", True), ("fix the spelling", True), ("add a title at the top", True),
        ("make it shorter", True), ("delete the last sentence", True), ("capitalize every word", True), ("corrige les fautes", True), ("mets le texte en majuscules", True),
        ("Can you make the text more formal please", False), ("efface tout", True), ("delete everything", True), ("delete the file", False), ("write a poem", False), ("translate hello to French", False), ("make a new folder", False), ("add a red mug", False), ("fix the car", False),
    ],
)  # fmt: skip
def test_a_change_to_the_whole_text(said, yes):
    from freefall.server import rewrite

    assert rewrite.wanted(said) is yes


def test_a_new_text_is_checked_before_it_is_written():
    from freefall.server import rewrite

    ok = lambda reply, request="make the first word uppercase": rewrite.checked(reply, LONG, request)  # noqa: E731
    assert ok("<text>\nI LIKE" + LONG[6:] + "\n</text>") == "I LIKE" + LONG[6:]
    assert ok("```\n" + LONG.upper() + "\n```") == LONG.upper()
    assert ok("I") is None and ok("") is None and ok("bad\x07 " + LONG) is None
    assert ok("I like dogs and cats.", "delete the last sentence") == "I like dogs and cats."
    small = table([PAGE, el("field", "Text Editor", w=900, h=600, value=LONG)])
    assert rewrite.page(small) is None  # not Notepad
    small.plain = True
    assert rewrite.page(small)["value"] == LONG
    small.elements[2]["value"] = "x" * 200  # its end is not known
    assert rewrite.page(small) is None


def test_old_words_are_not_lost_to_a_text_written_again():
    from freefall.brain.loop import loses_text

    old = "i like birds and cats the waves crash on the shore the moon reflects above"
    poem = "the waves crash on the shore the moon reflects above"
    assert loses_text(old, poem, "write a poem about the sea", True)
    assert not loses_text(old, old.replace("cats", "dogs"), "change cats to dogs", True)
    assert not loses_text(old, poem, "remove the first line", True)


def test_a_table_keeps_the_line_breaks_of_a_text():
    from freefall.elements import parse_table

    t = parse_table({"table": "t", "frame_seq": 1, "frame": [100, 100], "elements": [dict(n=1, role="field", title="Text Editor", value="one\r\ntwo\x07\n", x=0, y=0, w=90, h=90)]})
    assert t.elements[1]["value"] == "one two" and t.elements[1]["text"] == "one\ntwo \n"


@pytest.mark.parametrize(
    "said, new",
    [
        ("delete the last word", "The sea is blue.\nIt sings a"),
        ("remove the first word", "sea is blue.\nIt sings a song."),
        ("delete the last line", "The sea is blue."),
        ("delete the first sentence", "It sings a song."),
        ("make the first word uppercase", "THE sea is blue.\nIt sings a song."),
        ("make it all caps", "THE SEA IS BLUE.\nIT SINGS A SONG."),
        ("mets le texte en minuscules", "the sea is blue.\nit sings a song."),
        ("capitalize every word", "The Sea Is Blue.\nIt Sings A Song."),
        ("write good night on a new line", "The sea is blue.\nIt sings a song.\ngood night"),
        ("make it shorter", None),
        ("translate it to French", None),
        ("add a title", None),
    ],
)
def test_changes_that_need_no_model(said, new):
    from freefall.server import rewrite

    assert rewrite.wanted(said)
    assert rewrite.exact("The sea is blue.\nIt sings a song.", said) == new
