"""He gets to know a game: "learn how to play Northgard", then "what are the
controls?", "how do I heal in Valheim", "what should I build first?" while it
is in front (X02).

The small model on this PC knows little about games and makes the rest up:
keys that do something else, buildings of another game. So he reads first. What
he read about a game is kept as text in games/<name>.json, on this PC, and a
question is answered from those pages, or from new ones when they do not tell
it. The answer goes through research.py: each sentence names its page, and
each number is looked for there.

- Nothing is looked up about a game before the user said yes to it once: by
  "learn how to play ...", or to the question whether he may. Only the name of
  the game and the words of the question leave this PC.
- A page counts only when its title names this very game: "Slay the Spire 2"
  is another one than "Slay the Spire".
- No game is started, and nothing in it is touched."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote, quote_plus

from ..instant import InstantError, Intent
from . import games, reading, research
from .research import _LEAD, Source

log = logging.getLogger(__name__)
_I = re.I
MOST_PAGES, MOST_LETTERS = 14, 40_000
# In Steam's list, but no games.
_TOOLS = {"blender", "godotengine", "wallpaperengine", "retroarch"}
_THIS = r"(?:this|the|my|ce|le) (?:game|jeu)|it|this|[çc]a"
_LEARN = re.compile(
    rf"^{_LEAD}(?:(?:please )?(?:learn|teach yourself|study|find out|get to know|read up on|read about|learn about|(?:do (?:some |a bit of |a little )?)?research(?: on| into)?)(?: (?:about|all about|everything about))?(?: (?:how to play|how (?:you|one) plays?|the (?:rules|controls|keys|basics)(?: and (?:the )?(?:rules|controls|keys|basics))?(?: of| for| in)?|to play))? (?P<name>.+?)"
    rf"|(?:apprends|renseigne[- ]toi sur|lis sur)(?: (?:comment jouer|[àa] jouer|les r[èe]gles|les (?:touches|commandes)))?(?: (?:[àa]|de|du|sur))? (?P<nom>.+?))(?: (?:and|then|et) (?:tell me|help me|dis[- ]moi|aide[- ]moi)(?:[:,]? (?P<ask>.+))?)?$",
    _I,
)
_KNOWS = re.compile(rf"^{_LEAD}(?:what (?:do|did) you (?:know|learn|read)(?: about)?|show (?:me )?(?:your|the) notes (?:on|about|for)|(?:que|qu'est[- ]ce que tu) sais(?:[- ]tu)? (?:de|sur)) (?P<name>.+)$", _I)
_FORGET = re.compile(rf"^{_LEAD}(?:forget (?:everything |all |what )?(?:you (?:know|learned|read) )?(?:about )?|delete (?:your|the) notes (?:on|about|for) |oublie (?:tout |ce que tu sais )?(?:sur |de )?)(?P<name>.+)$", _I)
_ASKS = re.compile(rf"^{_LEAD}(?:(?:do you know|tell me|explain(?: to me)?|show me|dis[- ]moi|explique[- ]moi) )?(?P<q>(?:what|which|how|where|when|why|who|is|are|can|could|do (?:i|you|we|they|the|enemies)|does|should|the (?:controls|keys|rules|goal)|quel(?:le)?s?|comment|o[ùu]|quand|pourquoi|qui|est[- ]ce|que|qu'|[àa] quoi|les (?:touches|commandes|r[èe]gles))\b.+)$", _I)
# What Steam and this PC know themselves, and what is to be done, not told.
_NOT_THE_GAME = re.compile(
    r"\b(?:price|prices|cost|costs|on sale|sale|discount|cheap\w*|buy|refund|hours|playtime|played|install\w*|uninstall|updates?|updated|download\w*|gigabytes?|gb|disk|storage|fps|frames?|resolution|graphics|lag\w*|crash\w*|friends?|online now|wishlist|library|steam|store|dlc|news|reviews?|review|trailer|soundtrack|window|workspace|volume|sound|muted?|time is it|weather|"
    r"prix|co[ûu]te|solde|heures|jou[ée]|install[ée]\w*|mise [àa] jour|t[ée]l[ée]charg\w*|amis|fen[êe]tre|son|m[ée]t[ée]o|discord|spotify|browser|this pc|my pc|computer|running|open|opened|close|closed|start|launch(?! codes?\b)|lance[rz]?|screenshot|release[ds]?|come out|came out)\b",
    _I,
)
# While a game is in front, only what is plainly about playing.
_PLAYS = re.compile(
    r"^(?:(?:what are |which are |tell me |show me )?the (?:controls|keys|rules|goal)|(?:what|which) (?:key|button)s?\b.*|how (?:do|can|should|could) (?:i|you|we)\b.*|(?:what|which|where|when|who|should|can|do)\b.*\b(?:should|can|do|could|must) i\b.*|(?:should|can|could|do|must) i\b.*|what (?:does|do|is|are)\b.*\b(?:do|for|good for|mean|the (?:goal|point|aim)(?: of (?:this|the) game)?)|what(?:'s| is| are) the (?:goal|point|aim|best|strongest|fastest|controls|keys|rules)\b.*|how does .+ work|where (?:is|are|do i find|can i find)\b.*|"
    r"quelles? (?:sont les )?(?:touches?|commandes)\b.*|comment (?:je |on |puis[- ]je )?\b.*|[àa] quoi (?:sert|servent)\b.*|(?:que|qu'est[- ]ce que) (?:je |dois[- ]je ).*|quel est le but\b.*|o[ùu] (?:est|sont|trouver|je trouve|puis[- ]je)\b.*)$",
    _I,
)
_ALL_KEYS = re.compile(r"^(?:what are |which are |tell me |show me |quelles sont )?(?:the |all the |les )?(?:controls|keys|keybinds|shortcuts|touches|commandes)$", _I)
_KEYS = re.compile(r"\b(?:controls?|keys?|keybinds?|buttons?|shortcuts?|press|touches?|commandes)\b", _I)


# ------------------------------------------------------------------ the book


def _file(cfg, name: str) -> Path | None:
    if cfg is None:
        return None
    return Path(cfg.data_dir).expanduser() / "games" / f"{games.key(name)[:60]}.json"


def book(cfg, name: str) -> dict | None:
    """What he read about a game: {"name", "day", "rules", "pages"}."""
    path = _file(cfg, name)
    try:
        got = json.loads(path.read_text("utf-8")) if path is not None else None
    except (OSError, ValueError):
        return None
    return got if isinstance(got, dict) and isinstance(got.get("pages"), list) else None


def _write(cfg, name: str, sources: list[Source], rules: str | None = None) -> None:
    path = _file(cfg, name)
    if path is None:
        return
    old = book(cfg, name) or {"name": name, "rules": "", "pages": []}
    new = [{"url": s.url, "title": s.title[:200], "text": s.text[:MOST_LETTERS], "written": s.written} for s in sources]
    # The tables of its keys stay: they are asked for all the time.
    old["pages"].sort(key=lambda p: not _FOR_KEYS.search(str(p.get("title"))))
    pages = new + [p for p in old["pages"] if p.get("url") not in {n["url"] for n in new}]
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps({"name": name, "day": date.today().isoformat(), "rules": rules if rules is not None else old.get("rules", ""), "pages": pages[:MOST_PAGES]}, ensure_ascii=False), "utf-8")
    part.replace(path)


def _pages(have: dict | None) -> list[Source]:
    return [Source(str(p["url"]), str(p.get("title") or ""), str(p.get("text") or ""), str(p.get("written") or "")) for p in (have or {}).get("pages", []) if p.get("url")]


# --------------------------------------------------------- which game is meant


def _short(name: str) -> str:
    """"Northgard" for "Northgard: Definitive Edition": what pages call it."""
    return re.split(r"\s*[:–—]\s*|\s+-\s+", name)[0] if len(games.key(re.split(r"\s*[:–—]\s*|\s+-\s+", name)[0])) >= 4 else name


def _game(name: str, sure: bool = False) -> str | None:
    """The installed game people mean; `sure`: by its very name only."""
    name = re.sub(r"^(?:the game|le jeu) ", "", name.strip(" .!?"), flags=_I)
    found = games.called(name) if len(name) > 2 else None
    if found is None or games.key(found[0]) in _TOOLS:
        return None
    if sure and games.key(name) not in (games.key(found[0]), games.key(_short(found[0]))):
        return None
    return found[0]


def in_front(session) -> str | None:
    """The installed game whose window is in front, by its program's name."""
    program = games.key(re.sub(r"(?:-win64-shipping|-win64|_x64|x64|64|\.x86_64)?(?:\.exe)?$", "", str(session.front_app() or "") if hasattr(session, "front_app") else "", flags=_I))
    if len(program) < 4:
        return None
    for key, (name, _) in games.installed().items():
        if key not in _TOOLS and (program == key or program == games.key(_short(name))):
            return name
    return None


_BEFORE = {"in", "of", "for", "on", "playing", "dans", "de", "du", "sur", "pour", "à", "a"}
_AT_THE_START = re.compile(rf"^{_LEAD}(?:(?:in|for|dans|sur|pour) (?P<name>[^,]{{3,50}}?)(?:,| (?=what|which|how|where|when|why|who|is|are|can|do|should|comment|quel|que|o[ùu]))) ?(?P<q>.+)$", _I)


def _about(said: str) -> tuple[str, str] | None:
    """(the game, the question) where the sentence names an installed game."""
    words = said.split()
    for i in range(1, len(words) - 1):  # the longest name first: "how do I heal in Ready or Not"
        if words[i].casefold() in _BEFORE:
            tail = " ".join(words[i + 1 :])
            if name := _game(tail, sure=len(tail.split()) > 4):
                return name, " ".join(words[:i])
    return None


def understood(text: str, front: str | None = None) -> tuple[str, str, str] | None:
    """(what, the game, the question): "learn", "ask", "knows", "forget"."""
    said = " ".join(text.replace("’", "'").split()).strip(" .!?")
    if not said or len(said) > 260:
        return None
    if m := _FORGET.match(said):
        return ("forget", name, "") if (name := _game(m["name"], sure=True)) else None
    if m := _LEARN.match(said):
        what = m["name"] or m["nom"]
        name = front if re.fullmatch(_THIS, what, _I) else _game(what)
        if name:
            return ("learn", name, (m["ask"] or "").strip())
    if m := _KNOWS.match(said):
        name = front if re.fullmatch(_THIS, m["name"], _I) else _game(m["name"])
        return ("knows", name, "") if name else None
    whole = _AT_THE_START.match(said)
    if whole and _ASKS.match(whole["q"]) and not _NOT_THE_GAME.search(said) and (name := _game(whole["name"])):
        return ("ask", name, whole["q"])
    if (m := re.match(rf"^{_LEAD}(?:tell me )?(?:what(?:'s| is| kind of game is)|explain|de quoi parle|c'est quoi) (?P<name>.+?)(?: about| like)?$", said, _I)) and (name := _game(m["name"], sure=True)):
        return ("ask", name, "what is it about and how is it played?")
    if not (m := _ASKS.match(said)) or _NOT_THE_GAME.search(re.sub(r"\b(?:start|open) (?:with|(?:an? |the )?(?:fight|chest|door|portal|gate|map|inventory|raid|war))\b", " ", said)):
        return None
    if there := _about(m["q"]) or _about(said):
        return ("ask", there[0], there[1])
    if front and _PLAYS.match(m["q"]) and not re.search(r"\b(?:this|that|these|those|ce|cette|ces|[çc]a) (?!game\b|jeu\b)", m["q"] + " ", _I):  # "this building": that is looked at
        return ("ask", front, m["q"])
    return None


def read(session, text: str) -> Intent | None:
    if not getattr(session, "owner", True):
        return None
    how = understood(text, in_front(session))
    if how is None:
        return None
    research._live[:] = [session]
    what, name, asked = how
    if what == "ask" and book(getattr(session, "cfg", None), name) is None:
        # Not a word of it leaves this PC before they said yes, once a game.
        return Intent("gamebook", text=text, keys=("may", name, asked))
    return Intent("gamebook", text=text, keys=how)


def may(name: str, asked: str) -> tuple[str, str]:
    """The question, and what a yes to it does."""
    return (f"I haven't read about {_short(name)} yet, and I'd rather not guess. Shall I look on the web? Only its name and your question leave this PC. Say yes or no.", f"Learn how to play {name} and tell me: {asked}")


# ------------------------------------------------------------------- reading


def fits(s: Source, name: str) -> bool:
    """The page is about this very game: its title or address names it, and no
    other part of the series."""
    short = _short(name)
    want = r"[\W_]*".join(re.escape(w) for w in re.findall(r"\w+", short))
    for where in (s.title, re.sub(r"[-_/+]|%20", " ", s.url)):
        named = list(re.finditer(rf"(?<!\w){want}(?!\w)(?P<another>[\W_]*(?:[2-9]|ii|iii|iv|v)\b)?", where, _I))
        if named:  # the title decides; the address only where the title names no game
            return any(not m["another"] for m in named)
    return False


async def _in_wiki(client, host: str, words: str) -> list[Source]:
    """What the game's own wiki finds, by the search every wiki has."""
    import httpx

    try:
        told = json.loads(await research.get(client, f"https://{host}/api.php?action=query&list=search&format=json&srlimit=4&srsearch={quote_plus(words)}") or "{}")
        titles = [str(r["title"]) for r in told["query"]["search"]]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return []
    return [Source(f"https://{host}/wiki/{quote(t.replace(' ', '_'))}", t) for t in titles]


async def _look(name: str, searches: list[str], french: bool, so_far=None, most: int = 6, wikis: list[str] | None = None, words: str = "") -> list[Source]:
    """Pages about this game from some searches, one search after the other.
    `wikis`: asked for `words` when that finds none."""
    async with research._client() as client:
        got_ = [await research.search(client, q, french) for q in searches]
        found = [[s for s in f if fits(s, name)] for f, _ in got_]
        if not any(found) and wikis:
            found = [[s for s in f if fits(s, name)] for f in await asyncio.gather(*(_in_wiki(client, h, words) for h in wikis))]
        if not any(found) and not any(answered for _, answered in got_):
            raise InstantError("The search page did not answer just now. Ask me again in a minute." if not french else "La page de recherche n'a pas répondu. Redemande-moi dans une minute.")
        chosen = research.choose(found, most + 3)
        if chosen and so_far is not None:
            await so_far(f"{'Je lis' if french else 'Reading'} {', '.join(s.site for s in chosen[:5])}…")
        got = [s for s in await research._read_all(client, chosen, most) if fits(s, name)]
        if not got and wikis and chosen:  # found, but none lets itself be read: the wiki is asked
            rows = await asyncio.gather(*(_in_wiki(client, h, words) for h in wikis))
            again = [s for f in rows for s in f[:2] if fits(s, name) and s.url not in {c.url for c in chosen}]
            got = [s for s in await research._read_all(client, again[:most], most) if fits(s, name)]
    return got


def _stems(text: str) -> set[str]:
    """"Opens" and "opening" are "open" here."""
    return {re.sub(r"(?:ing|ed|es|s)$", "", w) if len(w) > 4 else w[:-1] if len(w) == 4 and w[-1] == "s" and w[-2] != "s" else w for w in reading._stems(text)}


def _words(asked: str, name: str) -> set[str]:
    return _stems(asked) - _stems(name) - {"can", "should", "could", "game", "best", "first", "use", "get", "make", "know", "touche", "jeu", "faire", "dois", "peux", "key", "button", "pres", "press", "control", "keyboard", "pc"}


_WIKI = re.compile(r"wiki", _I)


def best_first(sources: list[Source], asked: str, name: str) -> list[Source]:
    """The game's wiki before a guide, and the page about this very thing
    before all others: general guides told four trophies where it is two, and
    a rest that heals all (2026-12-24)."""
    want = _words(asked, name)
    return sorted(sources, key=lambda s: (-len(want & _stems(s.title)), not _WIKI.search(s.site + " " + s.title)))


def told_there(pages: list[Source], asked: str, name: str) -> list[Source]:
    """The kept pages that speak of all of the question in one place, the best
    first; none when only a part of it is there."""
    want = _words(asked, name)
    keys = bool(_KEYS.search(asked))
    out = []
    for s in pages:
        if keys and not re.search(r"\b(?:controls?|keys?|keybinds?|hotkeys?|keyboard)\b", s.title + " " + s.url, _I):
            continue
        rows = [_stems(r) for r in reading.lines(s.text)]
        if not keys and not want <= _stems(s.title):
            continue  # only beside other things: the page about it is looked for
        best = max((len(want & set().union(*rows[i : i + 4])) for i in range(len(rows))), default=0)
        if best >= len(want) and (want or keys):  # "what are the controls": any page about them
            in_title = len(want & _stems(s.title))
            out.append((in_title, sum(len(want & r) for r in rows), s))
    return [s for *_, s in sorted(out, key=lambda x: (-x[0], -x[1]))][:4]


# A key as pages write it: "G", "Left Shift", "Space", "Ctrl + C", "W/A/S/D".
_ONE = r"(?:(?:Left |Right |L\.? ?|R\.? ?)?(?:Shift|SHIFT|Ctrl|CTRL|Control|Alt|ALT)|Space(?: ?bar)?|SPACE|Tab|TAB|Enter|ENTER|Return|Esc(?:ape)?|ESC|Caps ?Lock|Backspace|Delete|Del|Insert|Page ?(?:Up|Down)|F\d{1,2}|WASD|(?:Left|Right|Middle)[- ](?:Mouse(?: Button)?|[Cc]lick)|LMB|RMB|MMB|Mouse ?(?:[Ww]heel|[1-5])|Scroll ?[Ww]heel|(?:Up|Down|Left|Right) Arrow|Arrow [Kk]eys|[A-Z])"
_SOME = rf"{_ONE}(?:\s*(?:\+|/|,|or|&)\s*{_ONE}){{0,3}}"
_ROW = (re.compile(rf"^(?P<what>[A-Za-z][^:=|]{{1,58}}?)\s*[\s:=|–—-]\s*(?P<key>{_SOME})$"), re.compile(rf"^(?P<key>{_SOME})\s*[:=|–—-]\s*(?P<what>[A-Za-z][^:=|]{{1,58}})$"))
_FOR_KEYS = re.compile(r"\b(?:controls?|keys?|key ?binds?|key ?bindings?|hotkeys?|keyboard|shortcuts?|commands)\b", _I)
# "How do I open the map" is asked for a key as much as "which key opens the map".
_DO = re.compile(r"^(?:how (?:do|can|should) (?:i|you|we)|comment (?:je|on)(?: peux| fais pour)?) (?:open|turn (?:on|off)|toggle|switch (?:on|off)|jump|crouch|sprint|run|dodge|roll|block|kick|reload|aim|zoom|pause|quick ?save|quick ?load|cut|put (?:out|away|down|up)|lower|raise|extend|retract|rotate|ouvr\w*|saut\w*|cour\w*|allum\w*)\b", _I)
_SAME_AS = {"engine": "throttle", "motor": "throttle", "torch": "flashlight", "sneak": "crouch", "run": "sprint", "gear": "gear", "bag": "inventory"}
_SMALL = {"turn", "on", "off", "out", "put", "open", "toggle", "switch", "next", "the", "do", "i", "which", "what", "up", "down", "new", "my", "show", "extend", "lower", "bring", "for", "is", "it", "go", "to"}


def _is_for_a_key(asked: str) -> bool:
    return bool(_KEYS.search(asked) and not _ALL_KEYS.search(asked) or _DO.match(asked))


def key_told(pages: list[Source], asked: str, name: str) -> tuple[str, str, list[Source]] | None:
    """(the key, what the page calls it, the pages) from a table of keys, read
    word for word. The small model took one line for the other: "the flashlight
    is Y" (2026-12-24)."""
    want = _words(asked, name) - _SMALL
    if not want:
        return None
    same = {x for w in want for x in _stems(next((b for a, b in _SAME_AS.items() if _stems(a) == {w}), w))}
    hits: dict[str, list[tuple[int, str, Source]]] = {}
    for s in pages:
        if not _FOR_KEYS.search(f"{s.title} {re.sub(r'[-_/]', ' ', s.url)}"):
            continue
        for line in s.text.split("\n"):
            line = " ".join(line.split())
            m = next((m for p in _ROW if (m := p.match(line))), None) if 3 < len(line) < 80 else None
            if m is None:
                continue
            row = _stems(m["what"])
            if want <= row or same <= row:
                key = re.sub(r"\s*([+/])\s*", r" \1 ", m["key"]).strip()
                hits.setdefault(key.casefold(), []).append((len(row - want - _SMALL), m["what"].strip(), s))
    if not hits:
        return None
    nearest = min(min(h)[0] for h in ([(x[0],) for x in v] for v in hits.values()))
    if nearest > 2:
        return None
    # The key that most pages name, among the lines that say just this.
    best = max((k for k, v in hits.items() if any(x[0] == nearest for x in v)), key=lambda k: len({x[2].site for x in hits[k]}))
    said = min(hits[best], key=lambda x: x[0])[1]
    sure = [x[2] for x in hits[best]]
    key = next(re.sub(r"\s*([+/])\s*", r" \1 ", m["key"]) for s in sure for line in s.text.split("\n") for p in _ROW if (m := p.match(" ".join(line.split()))) and re.sub(r"\s*([+/])\s*", r" \1 ", m["key"]).casefold() == best)
    return key, said, list({s.site: s for s in sure}.values())[:3]


def _by_table(pages: list[Source], asked: str, name: str, french: bool) -> research.Done | None:
    if (hit := key_told(pages, asked, name)) is None:
        return None
    key, said, from_ = hit
    marks = "".join(f"[{i}]" for i in range(1, len(from_) + 1))
    if m := re.match(r"(?:which|what) (?:key|button)s? (?P<does>.+)$", asked, _I):
        told = f"{key} {m['does']} {marks}."
    elif m := re.match(r"how (?:do|can|should) (?:i|you|we) (?P<do>.+)$", asked, _I):
        told = f"Press {key} to {m['do']} {marks}."
    else:
        told = f"{'Appuie sur' if french else 'Press'} {key} {marks}."
    if not _stems(said) <= _stems(asked):
        told += f" {'La page dit' if french else 'The page calls it'} “{said}”."
    return research.Done(asked, told, from_, french)


def key_made_up(answer: str, sources: list[Source], asked: str, name: str) -> bool:
    """The answer names a key, and no line of the pages has it beside what was asked."""
    want = _words(asked, name) - _SMALL
    first = re.sub(r"\[\d\]", "", answer.split("\n")[0])
    named = [k for k in re.findall(rf"(?<![\w'’]){_ONE}(?![\w'’])", first) if k not in ("A", "I") or re.search(rf"\b(?:key|press|touche|sur) [\"“']?{k}\b|\b{k}[\"”']? key", first)]
    if not named or not want:
        return False
    for s in sources:
        for line in s.text.split("\n"):
            if len(line) < 400 and want & _stems(line) and any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", line) for k in named):
                return False
    return True


async def _answer(session, name: str, asked: str, points: int, so_far=None) -> research.Done:
    """The answer from the kept pages, or from new ones, which are kept too."""
    french = reading._french(asked)
    cfg, short = getattr(session, "cfg", None), _short(name)
    whole = f"{'Dans le jeu' if french else 'In the game'} {short}: {asked}"
    have = _pages(book(cfg, name))
    for_key = _is_for_a_key(asked)
    if for_key:
        if done := _by_table(have, asked, name, french):
            return done
        if _KEYS.search(asked) and not any(_FOR_KEYS.search(s.title) for s in have):
            # First the tables of its keys: that search always finds some.
            more = await _look(name, [f"{short} PC controls keyboard"], french, so_far, 4)
            _write(cfg, name, more)
            have = _pages(book(cfg, name))
            if done := _by_table(have, asked, name, french):
                return done
    if near := told_there(have, asked, name):
        done = await research.answer(session, whole, so_far, points, near)
        if not _NOTHING.search(done.answer.split("\n")[0]) and not (for_key and key_made_up(done.answer, near, asked, name)):
            return done
    question = re.sub(r"^(?:do you know|tell me|what (?:are|is|does|do)|what's|the|how (?:do|can|should) (?:i|you|we)|quelles? (?:sont|est)|comment)\s+|\s+do$", "", asked, flags=_I)
    # Only the words that matter: the search page did not answer to long questions (2026-12-24).
    want = _words(asked, name)
    bare = " ".join(w for w in re.findall(r"[\w'-]+", question) if _stems(w) & want) or question
    wikis = list(dict.fromkeys(s.site for s in have if re.search(r"(?:\.fandom\.com|\.wiki\.gg)$", s.site)))[:3]
    plain = re.sub(r"[^a-z0-9]+", "-", short.casefold()).strip("-")
    wikis = list(dict.fromkeys([*wikis, f"{plain.replace('-', '')}.fandom.com", f"{plain}.fandom.com", f"{plain.replace('-', '')}.wiki.gg"]))[:4]
    new = await _look(name, [f"{short} {question} keyboard PC" if _KEYS.search(asked) else f"{short} wiki {question if len(question.split()) <= 5 else bare}"], french, so_far, 5, wikis, bare)
    sources = best_first([*new, *(s for s in have if s.url not in {n.url for n in new} and _words(asked, name) & _stems(s.title))], asked, name)[:5]
    if not sources:
        raise InstantError(f"I found no page about that for {short} that I can read. Try other words?")
    _write(cfg, name, new)
    if for_key and (done := _by_table(sources, asked, name, french)):
        return done
    done = await research.answer(session, whole, None, points, sources)
    if for_key and key_made_up(done.answer, sources, asked, name):
        done.answer = f"J'ai lu {len(sources)} pages sur {short}, mais aucune ne dit quelle touche c'est. Regarde dans les options du jeu, sous les commandes." if french else f"I read {len(sources)} pages about {short}, but none of them tells which key that is. Look in the game's own options, under controls."
    return done


_NOTHING = re.compile(r"\b(?:do(?:es)? not (?:answer|tell|say|mention|explain|provide|contain|specify|state|describe|give)|don't (?:answer|tell|say|mention)|not (?:mentioned|told|explained|answered|specified)|no (?:information|mention)|ne (?:r[ée]pond\w*|di[st]\w*|mentionne\w*|pr[ée]cise\w*) pas)\b", _I)


async def _learn(session, name: str, asked: str, so_far=None) -> research.Done:
    """Reads up on a game: the keys, how it is played, what beginners get
    wrong. What it told is kept with the pages."""
    short = _short(name)
    french = bool(asked) and reading._french(asked)
    pages = await _look(name, [f"{short} PC controls keyboard", f"{short} beginner guide how to play", f"{short} wiki tips for beginners"], False, so_far, 8)
    if not pages:
        raise InstantError(f"I found no page about {short} that I can read.")
    cfg = getattr(session, "cfg", None)
    _write(cfg, name, pages)
    if asked:
        return await _answer(session, name, asked, 2, so_far)
    guides = [s for s in pages if not _KEYS.search(s.title)] or pages
    done = await research.answer(session, f"{'Dans le jeu' if french else 'In the game'} {short}: what is the goal, how is it played, and what should a beginner do first?", None, 6, guides[:5])
    _write(cfg, name, pages, done.answer)
    done.answer = f"I read {len(pages)} page{'s' * (len(pages) > 1)} about {short}.\n{done.answer}\nAsk me anything about it, like “what are the controls of {short}?”."
    return done


async def run(session, b, intent: Intent) -> str:
    what, name, asked = intent.keys
    cfg, short = getattr(session, "cfg", None), _short(name)
    if what == "forget":
        path = _file(cfg, name)
        if path is None or not path.exists():
            return f"I have no notes about {short}."
        path.unlink()
        return f"I forgot what I read about {short}."
    if what == "knows":
        have = book(cfg, name)
        if have is None:
            return f"Nothing I have read. Say “learn how to play {short}”."
        rules = re.sub(r" ?\[\d\]", "", str(have.get("rules") or "")).strip()
        sites = ", ".join(dict.fromkeys(s.site for s in _pages(have)[:6]))
        return f"{rules or f'I read pages about {short}.'}\n\nFrom {len(have['pages'])} pages, read on {have.get('day')}: {sites}."
    for t in research._going:
        t.cancel()  # one at a time: the newer question counts
    research._going.clear()
    french = reading._french(asked) if asked else False
    beside = getattr(session, "listener", None) is not None

    async def gather(so_far) -> research.Done:
        return await (_learn(session, name, asked, so_far) if what == "learn" else _answer(session, name, asked, 2 if not _ALL_KEYS.search(asked) else 9, so_far))

    if what == "learn":
        first = f"{'Je lis ce qu’il y a sur' if french else 'I am reading up on'} {short}." + ((" Tu peux continuer." if french else " Go on playing or working, I will tell you.") if beside else "")
    else:
        first = "Je regarde." if french else "Let me look."
    return await research._start(session, first, asked, gather)
