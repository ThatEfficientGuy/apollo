"""The game shops, Steam and Epic Games, by voice: their pages, their search,
and a game's own page, guides, achievements and news.

They work by the shops' own addresses, so nothing on their screen has to be
found first: on the user's PC the Epic window gives no names at all and shows
nothing to a picture (2026-12-23), and Steam's takes seconds to read.

Nothing here buys, installs or starts anything. An address is made from the
fixed lists below, a number from Steam's own files, or the words of a search,
of which only letters, digits and spaces are kept. A price on Steam and the
free games of the week on Epic are read from the shops' own public lists and
said, with nothing opened."""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import httpx

from ..instant import InstantError, Intent
from . import games, web

_I = re.I
NAMES = {"steam": "Steam", "epic": "Epic Games"}
_WINDOWS = {"steam": {"steam", "steamwebhelper"}, "epic": {"epicgameslauncher"}}
_FRONT = {"steam": re.compile(r"^steam(?:webhelper)?\b", _I), "epic": re.compile(r"\bepic ?games", _I)}
_STORE = "steam://openurl/https://store.steampowered.com/"

# page: (how it is called, Steam's address, Epic's address)
_PAGES = {
    "library": ("library", "steam://open/games", "com.epicgames.launcher://store/library"),
    "store": ("store", "steam://store", "com.epicgames.launcher://store"),
    "wishlist": ("wishlist", _STORE + "wishlist/", "com.epicgames.launcher://store/wishlist"),
    "deals": ("deals", _STORE + "specials/", "com.epicgames.launcher://store/browse?priceTier=tierDiscouted"),
    "new": ("new releases", _STORE + "explore/new/", "com.epicgames.launcher://store/browse?sortBy=releaseDate&sortDir=DESC"),
    "top": ("top sellers", _STORE + "charts/topselling/", "com.epicgames.launcher://store/collection/top-sellers"),
    "played": ("most played games", _STORE + "charts/mostplayed/", "com.epicgames.launcher://store/collection/most-played"),
    "free": ("free games", _STORE + "genre/Free%20to%20Play/", "com.epicgames.launcher://store/free-games"),
    "workshop": ("workshop", "steam://openurl/https://steamcommunity.com/workshop/", ""),
    "friends": ("friends", "steam://open/friends", ""),
    "downloads": ("downloads", "steam://open/downloads", ""),
    "settings": ("settings", "steam://open/settings", ""),
    "screenshots": ("screenshots", "steam://open/screenshots", ""),
    "big picture": ("big picture", "steam://open/bigpicture", ""),
}
# A page of one game, from its number in Steam's own files.
_OF_GAME = {
    "library": ("{} in your library", "steam://nav/games/details/{}"),
    "store": ("the store page of {}", "steam://store/{}"),
    "guides": ("the guides for {}", "steam://openurl/https://steamcommunity.com/app/{}/guides/"),
    "news": ("the news of {}", "steam://openurl/https://store.steampowered.com/news/app/{}"),
    "workshop": ("the workshop of {}", "steam://openurl/https://steamcommunity.com/app/{}/workshop/"),
    "discussions": ("the discussions about {}", "steam://openurl/https://steamcommunity.com/app/{}/discussions/"),
    "achievements": ("your achievements in {}", "steam://openurl/https://steamcommunity.com/my/stats/{}/achievements/"),
}
_LINK = re.compile(r"steam://(?:store(?:/\d{1,10})?|open/[a-z]+|nav/games/details/\d{1,10}|openurl/https://(?:store\.steampowered\.com|steamcommunity\.com)/[\w/%?=&-]*)|com\.epicgames\.launcher://store(?:/[\w/%?=&-]*)?")

_CALLED = (
    ("library", r"(?:games? )?librar(?:y|ies)|biblioth[eèé](?:que|k|c)(?: de jeux)?|(?:my|mes) (?:games|jeux)|list of (?:my )?games|games list"),
    ("wishlist", r"wish ?-?lists?|liste de (?:souhaits?|voeux|vœux)"),
    ("deals", r"(?:store )?(?:specials?|deals?|sales?|discounts?|special offers|offers|promos?|promotions?|soldes|offres(?: sp[ée]ciales)?|r[ée]ductions)|games on sale|discounted games|jeux en (?:promo(?:tion)?|solde)"),
    ("new", r"new (?:releases?|games)|latest (?:releases|games)|nouveaut[ée]s|nouveaux jeux|derni[èe]res sorties"),
    ("top", r"(?:top|best) ?-?sell(?:ers|ing games)|meilleures ventes"),
    ("played", r"(?:most|top) played(?: games)?|(?:most )?popular games|jeux (?:les plus jou[ée]s|populaires)"),
    ("free", r"free (?:games?|to play(?: games)?|stuff)(?: (?:of|this|for this|of this) (?:the )?week)?|jeux? gratuits?(?: de la semaine)?"),
    ("workshop", r"workshop"),
    ("friends", r"friends?(?: list)?|(?:liste d')?amis"),
    ("downloads", r"downloads?(?: page| list)?|t[ée]l[ée]chargements?"),
    ("settings", r"settings?|preferences|param[èe]tres"),
    ("screenshots", r"screenshots?|captures(?: d'[ée]cran)?"),
    ("big picture", r"big picture(?: mode)?"),
    ("store", r"(?:games? )?(?:store|shop)(?: page| front)?|magasin|boutique"),
)
# "Stream library" is what the recogniser writes for it.
_SHOP = r"(?P<shop>steam|stream|epic(?:'?s)?(?: games?)?(?: launcher)?)"
_IN = rf"(?:(?: (?:on|in|from|at|with|sur|dans|chez|de|d'))? (?:the |my |le |la |l')?(?:(?:magasin|boutique)(?: de)? )?{_SHOP}(?:'s)?(?: (?:store|shop|app|launcher|library|magasin|boutique))?(?: (?:this week|today|right now|cette semaine|aujourd'hui))?)"
_GO = r"(?:open(?: up)?|show(?: me)?|see|check(?: out)?|look at|go (?:to|on|in|into|back to)|bring up|take me to|switch to|what(?:'s| is| are)|which (?:games )?are|is there|are there|any|ouvre(?:[- ]moi)?|montre(?:[- ]moi)?|affiche|va (?:sur|dans|[àa]|aux?)|vas (?:sur|dans)|quels sont|c'est quoi|voir)"
_THE = r"(?:(?:the|my|a|la|le|les|ma|mon|mes|all|any|some|this week's|today's|current|des|aux?) |l')*"
_SEARCH = r"(?:search(?: up)?(?: for)?|look(?: up| for)?(?: for)?|find(?: me)?|cherche(?:[- ]moi)?|recherche|trouve(?:[- ]moi)?)"


def _shop(word: str | None) -> str:
    word = (word or "").casefold()
    return "epic" if word.startswith("epic") else "steam" if word else ""


def in_front(app: str) -> str:
    return next((shop for shop, name in _FRONT.items() if name.search(app)), "")


def _page_called(words: str) -> str:
    words = re.sub(rf"^{_THE}", "", words.strip(), flags=_I)
    return next((page for page, said in _CALLED if re.fullmatch(said, words, _I)), "")


def understood(text: str, front: str = "") -> tuple | None:
    """("page", shop, page), ("search", shop, words), ("price", shop, words),
    ("game", page, name, id), ("free", shop) or ("have", shop). `front`: the
    shop whose window is in front."""
    said = " ".join(text.replace("’", "'").replace(",", " ").split()).strip(" .!?")
    said = re.sub(r"^(?:hey |ok(?:ay)? |so |now |and |then |please |can you |could you |would you |i want to |i'd like to |i wanna |let'?s |let me |apollo |est-ce que tu peux |peux-tu |tu peux )+", "", said, flags=_I)
    said = re.sub(r"(?: (?:please|for me|right now|now|s'il te pla[iî]t|stp|pour moi))+$", "", said, flags=_I)
    if m := re.fullmatch(rf"(?:(?:what|which) games (?:do i|have i|i) (?:have|got|own|installed)(?: installed)?|(?:list )?(?:my )?games installed|quels jeux (?:j'ai|ai-je)(?: install[ée]s)?){_IN}", said, _I):
        return ("have", "epic") if _shop(m["shop"]) == "epic" else None  # Steam's list is pc.py's
    if found := _of_a_game(said):
        return found
    for how in (
        rf"{_SEARCH} (?P<what>.+?){_IN}",
        rf"{_SEARCH} (?:in |on |sur |dans )?(?:the |le |la )?{_SHOP}(?:'s)?(?: (?:store|shop|library))? (?:for|pour) (?P<what>.+)",
        rf"(?:(?:open|go to|ouvre|va sur) (?:the )?){_SHOP}(?: (?:store|shop))? and {_SEARCH} (?P<what>.+)",
    ):
        if (m := re.fullmatch(how, said, _I)) and m["what"].casefold() not in ("for", "up", "me", "pour", "for the", "the"):
            if page := _page_called(m["what"]):
                return ("page", _shop(m["shop"]), page)
            return ("search", _shop(m["shop"]), _words(m["what"])) if _words(m["what"]) else None
    # What is asked is answered; what is to be shown is opened.
    if re.fullmatch(rf"(?:what(?:'s| is| are)|which|tell me|quels? (?:est|sont)|c'est quoi|qu'est-ce qui est) (?:{_THE})(?:(?:free|gratuits?) (?:games?|jeux?)|(?:games?|jeux?) (?:are |is |sont |est )?(?:free|gratuits?)|free|gratuit)(?: (?:this week|today|now|right now|cette semaine|aujourd'hui))?{_IN}", said, _I) and _shop(re.search(_SHOP, said, _I)["shop"]) == "epic":
        return ("free", "epic")
    for how in (
        r"(?:how much (?:is|are|does|for)|what(?:'s| is) the price (?:of|for)|(?:the )?price of|combien co[uû]te(?:nt)?|(?:c'est )?combien|quel est le prix (?:de|du|d')) ?(?P<what>.+?)(?: costs?)?",
        r"(?:is|are) (?P<what>.+?) (?:on sale|free|cheaper|discounted)(?: (?:right )?now)?",
        r"est-ce que (?P<what>.+?) est (?:en promo(?:tion)?|en solde|gratuit)",
    ):
        # Only with the shop's name: without it, the price may be on the screen.
        if (m := re.fullmatch(how + _IN, said, _I)) and (words := _words(m["what"])) and words.casefold() not in ("it", "this", "that", "this game", "steam"):
            return ("price", _shop(m["shop"]), words)
    if front and (m := re.fullmatch(rf"{_SEARCH} (?:in |on )?the (?:store|shop) for (?P<what>.+)|{_SEARCH} (?P<other>.+?) (?:in|on) the (?:store|shop)|cherche (?P<fr>.+?) dans (?:le magasin|la boutique)", said, _I)):
        words = _words(m["what"] or m["other"] or m["fr"])
        return ("search", front, words) if words else None
    # Its name last ("the deals on Steam"), first ("Steam's deals"), or not said at all.
    for how in (rf"(?:{_GO} )?{_THE}(?P<what>.+?){_IN}", rf"(?:{_GO} )?{_THE}{_SHOP}(?:'s)? (?P<what>.+)", rf"(?P<what>settings|preferences|param[èe]tres|downloads) (?:for|pour) {_SHOP}", *([rf"(?:{_GO} )?{_THE}(?P<what>.+)"] if front else [])):
        if m := re.fullmatch(how, said, _I):
            shop = _shop(m.groupdict().get("shop")) or front
            if page := _page_called(m["what"]) or _kind(m["what"]):
                return ("page", shop, page)
    if (m := re.fullmatch(rf"{_GO} {_THE}(?P<what>.+ (?:games|jeux)|(?:games|jeux) .+){_IN}", said, _I)) and _words(m["what"]):
        return ("search", _shop(m["shop"]), _words(m["what"]))
    return None


def _kind(words: str) -> str:
    """ "What's on sale", "what's new", "show me what's popular"."""
    words = re.sub(r"^(?:what(?:'s| is)|ce qui est) ", "", words, flags=_I)
    return next((page for page, said in (("deals", r"on sale|en promo(?:tion)?|en solde"), ("new", r"new|nouveau"), ("free", r"free|gratuit"), ("played", r"popular|populaire|trending")) if re.fullmatch(said, words, _I)), "")


_PAGE_OF = (
    ("store", r"(?:store|shop|steam) page|page (?:du magasin|dans le magasin)"),
    ("guides", r"guides?"),
    ("news", r"(?:patch|update|release) notes?|news|updates|latest update|nouvelles|notes de (?:mise [àa] jour|patch)"),
    ("workshop", r"workshop(?: page)?|mods"),
    ("discussions", r"discussions?|forums?"),
    ("achievements", r"achievements?|succ[èe]s"),
    ("library", r"(?:library )?page"),
)


def _of_a_game(said: str) -> tuple | None:
    """A page of a game Steam has here: never a guess at a name."""
    for page, words in _PAGE_OF:
        for how in (
            rf"(?:{_GO} )?{_THE}(?:steam )?(?:{words}) (?:of|for|in|about|on|de|du|pour|dans|sur) (?:the game |le jeu )?(?P<name>.+?)(?: (?:on|in|sur|dans) steam)?",
            rf"(?:{_GO} )?{_THE}(?P<name>.+?)(?:'s)? (?:steam )?(?:{words})(?: (?:on|in|sur|dans) steam)?",
        ):
            if (m := re.fullmatch(how, said, _I)) and (game := games.called(m["name"])):
                return ("game", page, *game)
    if m := re.fullmatch(rf"(?:{_GO}|find|select|trouve) (?P<name>.+?) (?:in|dans|from) (?:my |the |ma |la )?(?:steam |games? )*(?:library|biblioth[eèé]que)(?: steam)?", said, _I):
        if game := games.called(m["name"]):
            return ("game", "library", *game)
    return None


def _words(what: str) -> str:
    """What is typed in a shop's search: letters, digits and spaces."""
    what = re.sub(r"^(?:for |the game |a game called |the |le jeu |games? (?:like|called) )", "", what.strip(), flags=_I)
    return " ".join(re.sub(r"[^\w' -]", " ", what).split())[:60]


def read(session, text: str) -> Intent | None:
    if not getattr(session, "owner", True):
        return None
    if (m := re.fullmatch(r"(?:play|launch|start|run|open|joue [àa]|lance|ouvre) (?P<name>.+?) (?:on|in|from|with|sur|dans|avec) (?:steam|stream)", text.strip(" .!?"), _I)) and (game := games.called(m["name"])):
        return Intent("game", text=game[1], keys=(game[0],))
    how = understood(text, in_front(str(session.front_app() or "")))
    return Intent("shop", text=text, keys=how) if how else None


# ----------------------------------------------------------------- Epic's files


def epic_games(folder: Path | None = None) -> list[str]:
    """The names of the games Epic has installed, from its own files."""
    folder = folder or Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Epic/EpicGamesLauncher/Data/Manifests"
    names = set()
    try:
        files = list(folder.glob("*.item"))[:500]
    except OSError:
        return []
    for file in files:
        try:
            told = json.loads(file.read_text("utf-8", "replace"))
        except (OSError, ValueError):
            continue
        name = told.get("DisplayName") if isinstance(told, dict) else None
        if isinstance(name, str) and name.strip() and told.get("bIsApplication", True):
            names.add(" ".join(name.split())[:80])
    return sorted(names, key=str.casefold)


# --------------------------------------------------------- the shops' own lists

_MONEY = {"CAD": "C${}", "USD": "${}", "EUR": "{} €", "GBP": "£{}", "AUD": "A${}", "CHF": "{} CHF"}


def _country() -> str:
    """The country set in Windows, as shops name it: prices differ."""
    if sys.platform == "win32":
        import ctypes

        name = ctypes.create_unicode_buffer(8)
        try:
            ctypes.windll.kernel32.GetUserDefaultGeoName(name, 8)
        except (AttributeError, OSError):
            return "US"
        if re.fullmatch(r"[A-Z]{2}", name.value):
            return name.value
    return "US"


async def _ask(address: str, **what) -> dict:
    """One question to a shop's public list, with no account and no cookie."""
    try:
        async with asyncio.timeout(7), httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=6, headers=web._AGENT) as client:
            reply = await client.get(address, params=what)
            reply.raise_for_status()
            told = reply.json()
    except (TimeoutError, httpx.HTTPError, ValueError) as exc:
        raise InstantError("The shop did not answer. Is the internet working?") from exc
    return told if isinstance(told, dict) else {}


def _money(cents: int, currency: str) -> str:
    return _MONEY.get(currency, "{} " + currency).format(f"{cents / 100:.2f}")


def said_price(told: dict, words: str) -> str | None:
    """The price of the game that was named; None when it is not in the list."""
    rows = [r for r in told.get("items") or [] if isinstance(r, dict) and isinstance(r.get("name"), str)]
    k = games.key(words)
    row = next((r for r in rows if games.key(r["name"]) == k), None) or next((r for r in rows if games.key(r["name"]).startswith(k) and not re.search(r"soundtrack|\bdlc\b|artbook", r["name"], _I)), None)
    if row is None:
        return None
    name, price = " ".join(row["name"].split())[:80], row.get("price")
    if not isinstance(price, dict) or not isinstance(price.get("final"), int):
        return f"{name} has no price on Steam: it is free to play, or not out yet."
    now, was = price["final"], price.get("initial")
    text = f"{name} is {_money(now, str(price.get('currency') or ''))} on Steam"
    if isinstance(was, int) and was > now:
        return f"{text}, {round(100 - 100 * now / was)}% off. The normal price is {_money(was, str(price.get('currency') or ''))}."
    return f"{text}. It is not on sale."


def _at(moment: datetime, now: datetime) -> str:
    clock = moment.strftime("%I:%M %p").lstrip("0")
    days = (moment.date() - now.date()).days
    return f"{clock} today" if days == 0 else f"{clock} tomorrow" if days == 1 else moment.strftime("%A %B ") + str(moment.day)


def said_free(told: dict, now: datetime) -> str:
    """What Epic gives away now, and what comes next."""
    rows = (((told.get("data") or {}).get("Catalog") or {}).get("searchStore") or {}).get("elements") or []
    given, coming = [], []
    for row in rows:
        promotions = row.get("promotions") or {}
        for group, into in (("promotionalOffers", given), ("upcomingPromotionalOffers", coming)):
            for offer in (o for g in promotions.get(group) or [] for o in g.get("promotionalOffers") or []):
                if (offer.get("discountSetting") or {}).get("discountPercentage") != 0:
                    continue  # cheaper, not free
                start, end = (datetime.fromisoformat(offer[k].replace("Z", "+00:00")).astimezone(now.tzinfo) for k in ("startDate", "endDate"))
                if start <= now < end:
                    given.append((end, str(row.get("title"))))
                elif start > now and into is coming:
                    coming.append((start, str(row.get("title"))))
    if not given and not coming:
        return "Epic's list shows no free game right now."
    text = "Free on Epic now: " + ", ".join(f"{name}, until {_at(end, now)}" for end, name in sorted(set(given))) + "." if given else "Nothing is free on Epic at this moment."
    if coming:
        text += " Next: " + ", ".join(f"{name}, from {_at(start, now)}" for start, name in sorted(set(coming))[:3]) + "."
    return text


# ------------------------------------------------------------------- doing it


def link(how: tuple) -> tuple[str, str]:
    """(address, what it shows)."""
    kind, *more = how
    if kind == "game":
        page, name, number = more
        said, address = _OF_GAME[page]
        return address.format(number), said.format(name)
    shop, what = more
    if kind == "search":
        words = quote(what.replace("'", " "), safe="")
        return (f"{_STORE}search/?term={words}" if shop == "steam" else f"com.epicgames.launcher://store/browse?q={words}"), f"what {NAMES[shop]} has for “{what}”"
    said, *addresses = _PAGES[what]
    address = addresses[shop == "epic"]
    if not address:
        raise InstantError(f"The {NAMES[shop]} launcher has no address for its {said}. I can open its store or its library.")
    return address, f"{'your' if what in ('library', 'wishlist', 'friends', 'downloads', 'screenshots') else 'the'} {NAMES[shop]} {said}"


def start(address: str) -> None:
    """Hand a shop one of its own addresses."""
    if not _LINK.fullmatch(address):
        raise InstantError("That is not an address of a game shop. Nothing was opened.")
    if sys.platform != "win32":
        raise InstantError("The game shops are only opened on Windows.")
    try:
        os.startfile(address)
    except OSError as exc:
        raise InstantError("Windows could not open it. Is that shop installed?") from exc


async def _window(shop: str) -> dict | None:
    from . import windows_tasks as tasks

    rows = [w for w in await tasks.windows() if tasks._process(w) in _WINDOWS[shop]]
    return next((w for w in rows if w.get("hasFocus")), rows[0] if rows else None)


async def run(session, b, intent: Intent) -> str | None:
    from . import windows_tasks as tasks

    how = intent.keys
    if how[0] == "have":
        names = await asyncio.to_thread(epic_games)
        return f"Epic Games has {len(names)} here: {', '.join(names[:40])}." if names else "Epic Games has no game installed here."
    if how[0] == "free":
        told = await _ask("https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions", locale="en-US", country=_country(), allowCountries=_country())
        return said_free(told, datetime.now().astimezone())
    if how[0] == "price":
        if how[1] == "steam" and web.allowed(how[2]):
            if said := said_price(await _ask("https://store.steampowered.com/api/storesearch/", term=how[2], l="english", cc=_country()), how[2]):
                return said
        how = ("search", *how[1:])  # its page shows the prices
    shop = "steam" if how[0] == "game" else how[1]
    address, what = link(how)
    if session.mode in {"dry-run", "guide"}:
        return f"I would open {what}."
    tasks.check(session)
    was_open = await _window(shop) is not None
    await tasks.aim(session, f"Opening {what}")
    await asyncio.to_thread(start, address)
    until = time.monotonic() + (6 if was_open else 30)
    while (window := await _window(shop)) is None:
        if time.monotonic() > until:
            return f"I asked {NAMES[shop]} for {what}, but its window has not come up yet. It may still be starting."
        await asyncio.sleep(0.25)
    for _ in range(8):  # it comes forward by itself, or is brought
        if (window := await _window(shop)) is None or window.get("hasFocus"):
            break
        await asyncio.sleep(0.15)
    else:
        await tasks._arrange(session, "focus", [window])
    return f"Here {'are' if re.search(r'(?:deals|releases|sellers|games|friends|downloads|settings|screenshots)$|^(?:the (?:guides|discussions)|your achievements)', what) else 'is'} {what}."
