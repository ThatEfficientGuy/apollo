"""Excel by voice (server/office.py), with a made-up sheet."""

import asyncio
import json
from types import SimpleNamespace as N

import pytest

from freefall.instant import InstantError
from freefall.server import host, office, rewrite, windows_tasks

LOOK = {
    "title": "budget.xlsx - Excel", "book": "budget.xlsx", "sheet": "Sheet1", "sheets": ["Sheet1", "Old"], "cell": "C2", "text": "800", "formula": "800", "selected": "C2", "region": "A1:D6", "used": "A1:D6",
    "heads": [{"column": c, "name": n} for c, n in zip("ABCD", ("Item", "City", "Price", "Quantity"), strict=True)],
    "rows": [["Item", "City", "Price", "Quantity"], ["Rent", "Paris", "800", "1"], ["Food", "Lyon", "250.5", "2"]],
}  # fmt: skip


@pytest.mark.parametrize(
    "said, ops",
    [
        ("go to B 12", [{"do": "select", "at": "B12"}]),
        ("select A1 to C10", [{"do": "select", "at": "A1:C10"}]),
        ("put Total in A8", [{"do": "put", "at": "A8", "values": [["Total"]]}]),
        ("write 25% in C2", [{"do": "put", "at": "C2", "values": [["25%"]]}]),
        ("mets 12,50 en B2", [{"do": "put", "at": "B2", "values": [[12.5]]}]),
        ("sort the table by price, biggest first", [{"do": "sort", "by": "?price", "down": True}]),
        ("trie par prix décroissant", [{"do": "sort", "by": "?prix", "down": True}]),
        ("show only the rows where city is Paris", [{"do": "filter", "by": "?city", "is": "Paris"}]),
        ("filter price above 100", [{"do": "filter", "by": "?price", "above": 100}]),
        ("make the first row bold", [{"do": "format", "at": "?heads", "bold": True}]),
        ("highlight this in yellow", [{"do": "format", "at": "selection", "fill": "#FFFF00"}]),
        ("show the price column as dollars", [{"do": "format", "at": "?price", "number": "dollar"}]),
        ("fais un camembert", [{"do": "chart", "kind": "pie"}]),
        ("add two rows below", [{"do": "insert", "what": "row", "at": "selection", "count": 2, "after": True}]),
        ("delete column C", [{"do": "remove", "what": "column", "at": "C:C"}]),
        ("what's the biggest price", [{"do": "sums", "what": "max", "at": "?price"}]),
    ],
)
def test_plain_requests(said, ops):
    assert office.match(said) == ops


@pytest.mark.parametrize("said", ["put the total in B8", "what's the total where the city is Paris", "make a table of my monthly expenses with a total"])
def test_what_needs_thought_goes_to_the_model(said):
    s = N(front_app=lambda: "Excel", platform="windows")
    assert office.match(said) is None and office.read(s, said).keys == ("plan",)


@pytest.mark.parametrize("said", ["open Discord", "scroll down", "play music", "save this", "what time is it", "go to workspace 3", "close this window"])
def test_not_for_the_sheet(said):
    assert office.read(N(front_app=lambda: "Excel", platform="windows"), said) is None


def test_only_when_excel_is_in_front():
    assert office.read(N(front_app=lambda: "Brave", platform="windows"), "sort by price") is None


@pytest.mark.parametrize(
    "op, done",
    [
        ({"do": "sort", "by": "?prices"}, {"do": "sort", "by": "C"}),
        ({"do": "format", "at": "?heads", "bold": True}, {"do": "format", "at": "A1:D1", "bold": True}),
        ({"do": "format", "at": "?price", "number": "euro"}, {"do": "format", "at": "C1:C6", "number": "euro"}),
        ({"do": "sums", "what": "sum", "at": "selection"}, {"do": "sums", "what": "sum", "at": "C2:C6"}),
        ({"do": "insert", "what": "row", "at": "selection", "count": 2, "after": True}, {"do": "insert", "what": "row", "at": "3:3", "count": 2}),
        ({"do": "insert", "what": "column", "at": "Z:Z", "count": 1, "after": True}, {"do": "insert", "what": "column", "at": "AA:AA", "count": 1}),
        ({"do": "fill", "at": "?down"}, {"do": "fill", "at": "C2", "to": "C2:C6"}),
    ],
)
def test_names_become_places(op, done):
    assert office.settle([op], LOOK) == [done]


def test_a_column_that_is_not_there():
    with pytest.raises(InstantError, match="no column called “colour”.*“Price”"):
        office.settle([{"do": "sort", "by": "?colour"}], LOOK)


@pytest.mark.parametrize(
    "op",
    [
        {"do": "run", "code": "x"},
        {"do": "put", "at": "A1", "values": [["=WEBSERVICE(\"http://x\")"]]},
        {"do": "put", "at": "A1", "values": [["=cmd|'/c calc'!A0"]]},
        {"do": "put", "at": "A1", "values": [["='[other.xlsx]Sheet1'!A1"]]},
        {"do": "put", "at": "nowhere", "values": [[1]]},
        {"do": "put", "at": "A1", "values": [[{"a": 1}]]},
        {"do": "sheet", "how": "delete", "name": "Old"},
        {"do": "sort"},
    ],
)
def test_what_the_model_may_not_do(op):
    with pytest.raises(ValueError):
        office.checked(op)


def test_the_answer_is_found_among_words():
    assert office.actions('Sure!\n```json\n{"do":"fit"}\n[{"do":"put","at":"A1","values":[["a"]]}]\n``` {"x":1}') == [{"do": "fit"}, {"do": "put", "at": "A1", "values": [["a"]]}]


@pytest.fixture
def excel(monkeypatch):
    state = N(asked=[], look=dict(LOOK), answers=[], replies=[])

    async def ask(fn, most=8.0, **args):
        state.asked.append((fn, args))
        if fn == "excel.look":
            return state.look
        if fn == "excel.sums":
            return {"at": args["at"], "numbers": 5, "sum": 1187.49, "average": 237.498, "max": 800, "min": 19.99}
        if fn == "excel.value":
            return {"value": 875.0}
        return state.answers.pop(0) if state.answers else {"bad": []}

    async def model(session, system, user, most, **more):
        state.said = user
        return state.replies.pop(0)

    monkeypatch.setattr(host, "ask", ask)
    monkeypatch.setattr(rewrite, "_ask", model)
    monkeypatch.setattr(windows_tasks, "check", lambda s: None)
    s = N(front_app=lambda: "Excel", platform="windows")
    state.say = lambda text: asyncio.run(office.run(s, None, office.read(s, text)))
    monkeypatch.setattr(office, "_at_undo", -1000.0)
    return state


def test_done_and_said(excel):
    assert excel.say("sort by price, biggest first") == "Sorted by Price, the biggest first."
    assert excel.asked[-1] == ("excel.do", {"ops": [{"do": "sort", "by": "C", "down": True}]})
    assert excel.say("undo") == "Taken back."
    assert excel.say("what's the total of the price column") == "The total of Price is 1,187.49."


def test_the_model_writes_formulas_and_excel_counts(excel):
    excel.replies = [json.dumps({"do": "tell", "formula": '=SUMIF(B2:B6,"Paris",C2:C6)', "say": "Paris costs {}."})]
    assert excel.say("what's the total where the city is Paris") == "Paris costs 875."
    assert "C “Price”" in excel.said and "row 2: Rent | Paris | 800 | 1" in excel.said


def test_a_wrong_formula_is_taken_back_and_tried_again(excel):
    excel.replies = ['{"do":"put","at":"C8","values":[["=SUMM(C2:C6)"]]}', '{"do":"put","at":"C8","values":[["=SUM(C2:C6)"]]}']
    excel.answers = [{"bad": ["C8 (#NAME?)"]}, 0, {"bad": []}]
    assert "C8 is =SUM(C2:C6) now." in excel.say("put the total in C8")
    assert [fn for fn, _ in excel.asked] == ["excel.look", "excel.do", "office.undo", "excel.do"]


def test_an_office_without_a_licence(excel):
    excel.look["title"] = "budget.xlsx - Excel (Produit sans licence)"
    with pytest.raises(InstantError, match="licence of your Office has run out"):
        excel.say("sort by price")
    assert "1,187.49" in excel.say("what's the total of the price column")  # reading still works
