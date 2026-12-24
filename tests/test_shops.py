"""The game shops by voice (server/shops.py): what is meant, which addresses
can be opened, what is said about prices. Nothing goes online here."""

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from freefall.instant import InstantError, Intent
from freefall.server import games, shops, windows_tasks


@pytest.fixture(autouse=True)
def this_pc(monkeypatch):
    have = [("Northgard: Definitive Edition", "466560"), ("Hollow Knight", "367520")]
    monkeypatch.setattr(games, "installed", lambda: {games.key(n): (n, i) for n, i in have})


@pytest.mark.parametrize(
    "said, how",
    [
        ("open my Epic library", ("page", "epic", "library")), ("open the Epic Games store", ("page", "epic", "store")), ("open the stream library", ("page", "steam", "library")), ("show me the free games on Epic", ("page", "epic", "free")),
        ("open my Steam wishlist", ("page", "steam", "wishlist")), ("show me the Steam specials", ("page", "steam", "deals")), ("what's on sale on Steam", ("page", "steam", "deals")), ("new releases on Steam", ("page", "steam", "new")), ("top sellers on Steam", ("page", "steam", "top")),
        ("go to downloads on Steam", ("page", "steam", "downloads")), ("open steam's friends list", ("page", "steam", "friends")), ("ouvre ma bibliothèque Epic", ("page", "epic", "library")), ("montre-moi les promotions sur Steam", ("page", "steam", "deals")), ("ouvre ma liste de souhaits Steam", ("page", "steam", "wishlist")),
        ("search for rocket league on Epic", ("search", "epic", "rocket league")), ("search Steam for hollow knight", ("search", "steam", "hollow knight")), ("find hades in the steam store", ("search", "steam", "hades")), ("cherche hades dans la boutique steam", ("search", "steam", "hades")),
        ("open the epic store and search for rocket league", ("search", "epic", "rocket league")), ("show me co-op games on steam", ("search", "steam", "co-op games")),
        ("how much is Palworld on Steam", ("price", "steam", "Palworld")), ("is hades on sale on steam", ("price", "steam", "hades")), ("combien coûte hades sur steam", ("price", "steam", "hades")),
        ("what are the free games on Epic this week", ("free", "epic")), ("what's free on epic", ("free", "epic")), ("quels sont les jeux gratuits sur epic", ("free", "epic")), ("what games do I have on Epic", ("have", "epic")),
        ("open the store page of Hollow Knight", ("game", "store", "Hollow Knight", "367520")), ("show me Northgard in my library", ("game", "library", "Northgard: Definitive Edition", "466560")), ("patch notes for Hollow Knight", ("game", "news", "Hollow Knight", "367520")), ("open the guides for Hollow Knight", ("game", "guides", "Hollow Knight", "367520")),
    ],
)  # fmt: skip
def test_what_is_meant(said, how):
    assert shops.understood(said) == how


@pytest.mark.parametrize(
    "said",
    ["play epic music", "epic fail", "steam", "open steam", "close steam", "open epic games", "write steam library", "the steam engine", "search for steam", "search for steam trains on youtube", "how much is a steam deck on amazon", "patch notes of windows", "search the store for hades", "open the store", "my wishlist", "what's on sale", "open guides", "stop the stream", "install hades on steam", "buy hades on steam", "uninstall northgard", "is steam open", "search for bread", "news"],
)  # fmt: skip
def test_what_is_not_for_a_shop(said):
    assert shops.understood(said) is None


def test_with_the_shop_in_front_its_name_is_not_needed():
    for said, how in {"open the store": ("page", "steam", "store"), "my wishlist": ("page", "steam", "wishlist"), "what's on sale": ("page", "steam", "deals"), "search the store for hades": ("search", "steam", "hades")}.items():
        assert shops.understood(said, "steam") == how
    assert shops.understood("how much is hades", "steam") is None  # its price may be on the screen
    assert shops.understood("how much is it", "steam") is None and shops.understood("search for hades", "steam") is None
    assert shops.in_front("Steam") == "steam" and shops.in_front("Epic Games Launcher") == "epic" and shops.in_front("Brave") == ""


def test_a_game_that_is_here_is_started_and_not_searched():
    session = SimpleNamespace(owner=True, front_app=lambda: "Brave")
    assert shops.read(session, "play Hollow Knight on Steam") == Intent("game", text="367520", keys=("Hollow Knight",))
    assert shops.read(session, "play hades on steam") is None and shops.read(SimpleNamespace(owner=False, front_app=lambda: ""), "open my steam library") is None


def test_every_address_is_one_that_only_shows_something(monkeypatch):
    opened = []
    monkeypatch.setattr(shops.sys, "platform", "win32")
    monkeypatch.setattr(shops.os, "startfile", opened.append, raising=False)
    asked = [("page", shop, page) for page, (_, *a) in shops._PAGES.items() for shop, one in zip(("steam", "epic"), a, strict=True) if one]
    asked += [("game", page, "X", "10") for page in shops._OF_GAME] + [("search", s, "co-op d'été & calc") for s in shops.NAMES]
    for how in asked:
        shops.start(shops.link(how)[0])
    assert len(opened) == len(asked) and not any(w in a for a in opened for w in ("run", "install", "cart", "checkout", "action=", " "))
    for bad in ("steam://run/10", "steam://rungameid/10", "steam://install/10", "steam://uninstall/10", "com.epicgames.launcher://apps/x?action=launch", "steam://openurl/https://example.com/", "https://store.steampowered.com/", "steam://store/10\n"):
        with pytest.raises(InstantError):
            shops.start(bad)
    with pytest.raises(InstantError, match="no address for its downloads"):
        shops.link(("page", "epic", "downloads"))


def item(name, final=None, initial=None):
    return {"name": name, **({"price": {"currency": "CAD", "final": final, "initial": initial or final}} if final is not None else {})}


def test_prices_are_said_as_the_shop_gives_them():
    told = {"items": [item("Hollow Knight Soundtrack", 500), item("Hollow Knight: Silksong", 2599), item("Hollow Knight", 974, 1949), item("Counter-Strike 2")]}
    assert shops.said_price(told, "hollow knight") == "Hollow Knight is C$9.74 on Steam, 50% off. The normal price is C$19.49."
    assert shops.said_price(told, "Hollow Knight Silk") == "Hollow Knight: Silksong is C$25.99 on Steam. It is not on sale."
    assert "no price on Steam" in shops.said_price(told, "counter strike 2")
    assert shops.said_price(told, "hades") is None and shops.said_price({}, "hades") is None


def test_free_games_with_their_hours():
    def offer(name, group, start, end, percent=0):
        return {"title": name, "promotions": {group: [{"promotionalOffers": [{"startDate": start, "endDate": end, "discountSetting": {"discountPercentage": percent}}]}]}}

    rows = [
        offer("Dungeon Clawler", "promotionalOffers", "2026-12-22T16:00:00.000Z", "2026-12-23T16:00:00.000Z"),
        offer("Only cheaper", "promotionalOffers", "2026-12-22T16:00:00.000Z", "2026-12-30T16:00:00.000Z", 30),
        offer("Fortune Seller", "upcomingPromotionalOffers", "2026-12-23T16:00:00.000Z", "2026-12-24T16:00:00.000Z"),
        {"title": "No offer", "promotions": None},
    ]
    now = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)
    said = shops.said_free({"data": {"Catalog": {"searchStore": {"elements": rows}}}}, now)
    assert said == "Free on Epic now: Dungeon Clawler, until 4:00 PM today. Next: Fortune Seller, from 4:00 PM today."
    assert "no free game" in shops.said_free({}, now)


def test_epic_games_are_read_from_its_own_files(tmp_path):
    for i, told in enumerate(({"DisplayName": "Rocket League"}, {"DisplayName": "Engine part", "bIsApplication": False}, ["odd"])):
        (tmp_path / f"{i}.item").write_text(json.dumps(told), "utf-8")
    (tmp_path / "broken.item").write_text("{", "utf-8")
    assert shops.epic_games(tmp_path) == ["Rocket League"] and shops.epic_games(tmp_path / "none") == []


def test_the_window_is_brought_forward_and_a_missing_one_is_said(monkeypatch):
    opened, moved = [], []
    rows = [{"id": "s", "processName": "steamwebhelper", "hasFocus": False}]

    async def windows():
        return rows

    async def arrange(session, what, chosen):
        moved.append((what, chosen[0]["id"]))

    monkeypatch.setattr(windows_tasks, "windows", windows)
    monkeypatch.setattr(windows_tasks, "_arrange", arrange)
    monkeypatch.setattr(windows_tasks, "check", lambda s: None)
    monkeypatch.setattr(shops, "start", opened.append)
    session = SimpleNamespace(mode="drive")
    assert asyncio.run(shops.run(session, None, Intent("shop", keys=("page", "steam", "deals")))) == "Here are the Steam deals."
    assert len(opened) == 1 and moved == [("focus", "s")]
    rows.clear()
    clock = iter(range(0, 1000, 20))
    monkeypatch.setattr(shops.time, "monotonic", lambda: next(clock))
    assert "has not come up yet" in asyncio.run(shops.run(session, None, Intent("shop", keys=("page", "steam", "library"))))


def test_a_price_that_is_not_in_the_list_opens_the_search(monkeypatch):
    async def ask(address, **what):
        return {"items": []}

    monkeypatch.setattr(shops, "_ask", ask)
    assert asyncio.run(shops.run(SimpleNamespace(mode="guide"), None, Intent("shop", keys=("price", "steam", "asdf")))) == "I would open what Steam has for “asdf”."
