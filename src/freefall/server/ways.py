"""A way that worked is gone again at once, without the model (E09).

"Show me who is online" in a program took the model 3 to 7 seconds: it read
the screen and pressed two buttons. What it pressed, and what was seen to
work, is kept with the words that asked for it and the program it was in. The
same wish, also in other words or in the other language, goes the same way in
half a second. It is kept in taught.json ("worked"), so it is seen under
Skills and can be removed there, and the rules of learned.py hold: names of
buttons, keys, programs and the user's own words; nothing risky.

- Every step looks for its button on the screen first. One that is not there,
  or that changes nothing, ends it: the way is forgotten and the model goes on
  from there.
- Each click goes through pilot.Pilot.act: the same checks as a new one.
- Only a way whose end has to do with the wish is kept, or one the user said
  yes to ("Is that what you wanted?"). "That was wrong" drops it."""

from __future__ import annotations

import re
import time

from . import here, learned, misheard, sight, spots, taught

MOST = 6  # steps
ASKED_S = 40.0  # a yes to "Is that what you wanted?" is one for so long
_I = re.I
_FILL = frozenset(
    "please can could would you i me my we want need like go get take bring let lets us now just then so okay ok hey apollo the a an to in on of at for with by it is are be do does up out into onto here there and thanks"
    " s d ll m re ve that which some again quickly for il elle je tu moi mon ma mes te toi veux veut voudrais peux peut s'il plait stp le la les l un une des du de par au aux dans sur pour avec et est ce cette va vas aller maintenant puis alors bon put mets mettre met set en".split()
)
# Verbs that only say: let me see it.
_SEE = frozenset("open show see view display look bring visit enter reach access check ouvre ouvrir ouvres montre montrer affiche afficher voir regarde regarder accede".split())
# Off is never dropped.
_SETS = frozenset("change switchon switch make choose select pick use changer choisir choisis utilise".split())
_TWO = (
    (re.compile(r"\b(?:turn|switch|put)(?P<x>(?: \w+){0,4}?) (?P<o>on|off)\b"), r"switch\g<o>\g<x>"),
    (re.compile(r"\b(?:enable|activate|active[rz]?|allume[rz]?)\b"), "switchon"),
    (re.compile(r"\b(?:disable|deactivate|desactive[rz]?|eteins|eteindre)\b"), "switchoff"),
    (re.compile(r"\b(?:cut|coupe[rz]?) (?=(?:the |le |la )?(?:sound|son|mic|micro))"), "switchoff "),
    (re.compile(r"\b(?:get rid of|enleve[rz]?|efface[rz]?|supprime[rz]?|erase|retire[rz]?)\b"), "delete"),
    (re.compile(r"\b(?:order|arrange|classe[rz]?|range[rz]?|trie[rz]?)(?= .*\b(?:by|par)\b)"), "sort"),
    (re.compile(r"\b(?:look for|search for|recherche[rz]?|cherche[rz]?)\b"), "search"),
    (re.compile(r"\b(?:ajoute[rz]?)\b"), "add"),
    (re.compile(r"\b(?:who is|who's|qui est) (?:online|connected|en ligne|connecte)\b"), "online people"),
)  # fmt: skip
_TURNS = re.compile(r"\b(?:from|not|never|without|except|but|pas|sans|sauf|depuis|jamais)\b", _I)


def words(text: str) -> list[str]:
    """What a wish is about, one form for each word, without the politeness."""
    said = sight.plain(re.sub(r"['’]", " ", text)).replace("sous titres", "subtitles")
    for pattern, put in _TWO:
        said = pattern.sub(put, said)
    out = []
    for w in said.split():
        if w in _FILL or w in _SEE or w in ("captions",) and out[-1:] == ["subtitles"]:
            continue
        out.append(here._ENGLISH.get(w, w))
    # "Change the language to French", "put the language in French"; "turn on
    # dark mode", "dark mode": the verb adds nothing to two words that say it all.
    rest = [w for w in out if w not in _SETS]
    return rest if len(rest) >= 2 else out


def _same(a: str, b: str) -> bool:
    if a == b or (g := sight._GROUP.get(a)) is not None and g == sight._GROUP.get(b):
        return True
    if a.isdigit() or b.isdigit() or a.startswith("switch") or b.startswith("switch"):
        return False
    if len(a) > 3 and len(b) > 3 and a.rstrip("sx") == b.rstrip("sx"):
        return True
    return min(len(a), len(b)) >= 5 and a[0] == b[0] and abs(len(a) - len(b)) <= 2 and misheard.sound(a) == misheard.sound(b)


def same_wish(a: str, b: str) -> bool:
    """The same thing asked for, never a near one: every word that is not
    small talk has its partner. "Sort by name" is not "sort by size"."""
    if sight.plain(a) == sight.plain(b):
        return True
    if _TURNS.search(a) or _TURNS.search(b):
        return False
    one, two = words(a), words(b)
    if not one or len(one) != len(two):
        return False
    left = list(two)
    for w in one:
        mate = next((x for x in left if x == w), None) or next((x for x in left if _same(w, x)), None)
        if mate is None:
            return False
        left.remove(mate)
    return True


# ------------------------------------------------------------------- keeping


def _name(el: dict | None) -> str:
    name = " ".join(sight.element_name(el or {}).split())
    fine = 0 < len(name) <= 60 and name.isprintable() and not re.search(r'["“”]|\d{4}', name) and learned.redact(name) == name
    return name if fine else ""


def step(line, el: dict | None, said: str) -> str | None:
    """A line of the model that was done and seen to work, as it is kept.
    None: it is no part of a way, and neither is what it belongs to."""
    if line.verb in ("click", "double", "right"):
        name = _name(el)
        role = str((el or {}).get("role"))
        if not name or role in ("document",) or line.verb == "right" and role == "text":
            return None
        return f'{ {"click": "Click", "double": "Double click", "right": "Right click"}[line.verb]} "{name}"'
    if line.verb in ("type", "replace"):
        heard = f" {sight.plain(said)} "
        if '"' in line.text or not sight.plain(line.text) or f" {sight.plain(line.text)} " not in heard:
            return None
        box = _name(el)
        return f'Type "{line.text}"' + (f' into "{box}"' if box else "")
    if line.verb == "press":
        from .pilot import keys

        k = keys(line.text)
        return f"Press {k}" if re.fullmatch(r"[a-z0-9+]{1,30}", k) else None
    if line.verb == "open":
        return f"Open {line.text}" if 0 < len(line.text) <= 60 and line.text.isprintable() and "?" not in line.text else None
    return None


def _on(session) -> bool:
    return not (getattr(session, "remembers", None) is False or learned.os.getenv("FREEFALL_APP_LEARNING") == "false")


def _rows(cfg, app: str) -> list[dict]:
    return [r for r in taught.load(cfg) if r.get("how") == learned.HOW and str(r.get("app") or "").casefold() == app.casefold() and r.get("app")]


def find(cfg, app: str, said: str) -> dict | None:
    return next((r for r in _rows(cfg, app) if same_wish(r["name"], said)), None) if app and 1 < len(said.split()) < 20 else None


def keep(session, app: str, said: str, steps: list[str]) -> bool:
    name = said.strip(" .!?")
    if not _on(session) or not app or not 0 < len(steps) <= MOST or not learned.worth(said) or not words(said):
        return False
    rows = taught.load(session.cfg)
    old = [r for r in _rows(session.cfg, app) if same_wish(r["name"], name)]
    if old and old[0]["steps"] == steps:
        return False
    if any(taught._plain(r["name"]) == taught._plain(name) and r.get("how") != learned.HOW for r in rows):
        return False  # the user's own way stays
    rest = [r for r in rows if r not in old]
    if len(rest) >= taught.MOST:
        own = [r for r in rest if r.get("how") == learned.HOW]
        if not own:
            return False
        rest.remove(own[-1])  # the oldest of his own makes room
    at = taught.datetime.now().isoformat(timespec="seconds")
    taught.save(session.cfg, [{"name": name, "steps": steps, "how": learned.HOW, "at": at, "app": app}, *rest])
    session.learned_run = (name, time.monotonic())
    return True


def drop(cfg, row: dict) -> None:
    rows = taught.load(cfg)
    kept = [r for r in rows if not (r.get("how") == learned.HOW and r["name"] == row["name"] and r.get("app") == row.get("app"))]
    if len(kept) < len(rows):
        taught.save(cfg, kept)


def after(session, p, out, app: str) -> None:
    """The model did it: is it a way worth keeping?"""
    from . import pilot

    steps = p.way
    if not steps or p.wrong or p.menu:  # a menu that is open is no end
        return
    if (m := re.search(r"Is that what you wanted\?$", out.note)) and out.status == "unverified":
        session.way_waits = (time.monotonic(), app, p.said, list(steps), m[0])
        return
    if out.status != "done" or out.words:
        return
    names = [m[1] for s in steps if (m := re.search(r'"([^"]+)"', s))]
    # The end has to do with the wish: by its words, or the model was asked
    # about that one click alone and said so (pilot.belongs, right 38 of 40).
    if names and not any(pilot.related(p.said, n) for n in names) and not p.asked_for.get(names[-1][:70]):
        return
    if keep(session, app, p.said, steps) and _worth_telling(steps) and not out.note.rstrip().endswith("?"):
        # It was kept without a word, and nobody knew (user, 2026-12-24).
        out.note = f"{out.note.rstrip()} {REMEMBERS}"


def _worth_telling(steps: list[str]) -> bool:
    """One button with that name on it is nothing to be proud of."""
    return len(steps) > 1 and not any(s.startswith("Type") for s in steps)


REMEMBERS = "I'll remember how."
KNOWS = "I remembered how."
_YES = re.compile(r"\W*(?:(?:yes|yeah|yep|yup|exactly|perfect|that's it|that is it|it is|right|correct|oui|ouais|c'est [çc]a|exactement|parfait|voil[àa])[\s,.!]*)+(?:(?:it is|that's (?:it|right|what i wanted)|thanks|thank you|merci|c'est [çc]a)[\s,.!]*)*", _I)


def said_yes(session, text: str) -> bool:
    """"Yes" to "Is that what you wanted?": then it was the way."""
    waits, session.way_waits = getattr(session, "way_waits", None), None
    if waits is None or time.monotonic() - waits[0] > ASKED_S or not _YES.fullmatch(text.replace("’", "'")):
        session.way_waits = waits
        return False
    keep(session, *waits[1:4])
    return True


def wrong(session) -> None:
    """"That was wrong", said right after: what "click here" has just taught is
    forgotten, and so is the wording that led to another lesson."""
    now = time.monotonic()
    shown, also = getattr(session, "shown_now", None), getattr(session, "also_now", None)
    session.shown_now = session.also_now = None
    rows = taught.load(session.cfg)
    if shown and now - shown[0] < 120:
        rows = [r for r in rows if r["name"] != shown[1]]
    if also and now - also[0] < 120:
        for r in rows:
            if r["name"] == also[1] and r.get("also"):
                r["also"] = [a for a in r["also"] if a.strip(" .!?").casefold() != also[2].strip(" .!?").casefold()]
    if shown or also:
        taught.save(session.cfg, rows)


def went_on(session, text: str) -> None:
    """"Is that what you wanted?", and they went on to something else: then it
    was. Not when they complain, or ask for the same again."""
    from . import cues

    waits, session.way_waits = getattr(session, "way_waits", None), None
    if waits is None or time.monotonic() - waits[0] > ASKED_S or len(text.split()) < 2:
        return
    if learned.was_wrong(text) or cues.complains(text) or cues.corrects(text) or same_wish(text, waits[2]) or misheard.likeness(text, waits[2]) > 0.6:
        return
    keep(session, *waits[1:4])


# --------------------------------------------------------------------- going


_STEP = re.compile(r'^(?:(?P<how>Click|Double click|Right click) "(?P<name>[^"]+)"|Type "(?P<text>[^"]+)"(?: into "(?P<box>[^"]+)")?|Press (?P<keys>\S+)|Open (?P<open>.+))$')


def _there(p, name: str, field: bool = False) -> int | None:
    """The one button of that very name; None for none, or two at once."""
    want = sight.plain(name)
    found = [n for n, e in p.table.elements.items() if sight.plain(sight.element_name(e)) == want and not sight.ghost(e) and str(e.get("role")) != "document"] if p.table is not None else []
    if field:
        found = [n for n in found if str(p.table.elements[n].get("role")) in ("field", "combobox")] or found
    if len(found) > 1:  # a button and the text on it are one thing
        spots = {(p.table.elements[n]["x"] // 60, p.table.elements[n]["y"] // 30) for n in found}
        listed = [n for n in found if str(p.table.elements[n].get("role")) != "text"]
        found = found[:1] if len(spots) == 1 else listed if len(listed) == 1 else []
    return found[0] if len(found) == 1 else None


async def _press_spot(p, spot: dict, verb: str, first: bool) -> str | None:
    """A place the user showed, wherever it is now. The reason, when it could
    not be pressed."""
    at = None
    for turn in range(3 if first else 8):  # what the step before opened comes a moment later
        if turn:
            await p.settled(p.what_shows(), 0.4)
            await p.see()
        shown = [w for w in getattr(p.s, "ax_shown", None) or () if isinstance(w, dict)]
        if p.frame is not None and (at := spots.find(spot, p.table, p.frame, shown)) is not None or p.s.stopping:
            break
    if at is None:
        return "not there"
    before = p.what_shows()
    line = f"double {at[0]} {at[1]}" if verb == "double" else f"click {at[0]} {at[1]}" + (" right" if verb == "right" else "")
    if error := await p.raw([line]):
        return error
    p.acts += 1
    await p.settled(before, 0.7)
    await p.see()
    return None


async def again(p, row: dict, said: str):
    """What the user showed, done as they showed it. It never guesses: when a
    place is not on the screen, it says which one and asks to be shown."""
    from .pilot import Line, Outcome, in_front

    places, french = row.get("spots") or {}, bool(getattr(p.s, "french", False))
    p.way = None  # it is kept already
    told = f"“{row['name'][:60]}”"
    for i, step in enumerate(row["steps"]):
        if p.s.stopping:
            return Outcome("", "stopped")
        spot = places.get(step)
        if spot is not None:
            verb = "double" if step.startswith("Double") else "right" if step.startswith("Right") else "click"
            why = await _press_spot(p, spot, verb, first=not p.acts)
            if why is None:
                continue
            name = spots.called(spot, french)
            if why == "not there":
                p.s.stuck_on = (time.monotonic(), said, in_front(p.s), (row["name"], step))
                return Outcome(f"Je ne trouve pas {name} sur cet écran. Mets la souris dessus et dis « clique ici » : je m'en souviendrai." if french else f"I can't find {name} on this screen. Put the mouse on it and say “click here”, and I'll remember it.", "unverified")
            return Outcome(p.failed(why, f"click on {name}").note, "unverified")
        m = _STEP.match(step)
        if m["open"]:
            did = await p.act(Line("open", text=m["open"], raw=step)) if m["open"].casefold() not in (in_front(p.s) or "").casefold() else None
        elif m["keys"]:
            did = await p.act(Line("press", text=m["keys"], raw=step))
        else:
            name, n = m["name"] or m["box"] or "", None
            for _ in range(8 if name else 0):
                if (n := _there(p, name, bool(m["box"]))) is not None:
                    break
                await p.settled(p.what_shows(), 0.4)
                await p.see()
            if name and n is None:
                p.s.stuck_on = (time.monotonic(), said, in_front(p.s), (row["name"], step))
                return Outcome(f"Je ne vois pas « {name} » ici. Montre-moi : mets la souris dessus et dis « clique ici »." if french else f"I don't see “{name}” here. Show me: put the mouse on it and say “click here”.", "unverified")
            p.asked_for[" ".join(name.split())[:70]] = True
            verb = {"Double click": "double", "Right click": "right"}.get(m["how"] or "", "click")
            did = await p.act(Line("type", n or 0, m["text"], name, raw=step) if m["text"] else Line(verb, n, name=name, raw=step))
        if did is not None and not did.ok and not (did.fresh and p.acts):
            return Outcome(did.note or f"I stopped at this step of {told}: {step}.", "unverified")
        await p.see()
    p.s.stuck_on = None
    if taught._plain(said) != taught._plain(row["name"]):
        taught.also(p.s.cfg, row, said)
        p.s.also_now = (time.monotonic(), row['name'], said)
    return Outcome(f"Fait, comme tu me l'as montré : « {row['name'][:60]} »." if french else f"Done, the way you showed me: {told}.")


def showed(session, spot: dict, way: str) -> str:
    """"Click here", said after he could not do it: that is how. What to add
    to the answer."""
    from .pilot import in_front

    failed, last = getattr(session, "stuck_on", None), getattr(session, "shown_now", None)
    now, french = time.monotonic(), bool(getattr(session, "french", False))
    verb = {"click": "Click", "double": "Double click", "right": "Right click"}[way]
    line = f'{verb} "{spot["name"][:80]}"' if spot.get("name") else f"{verb} {spots.called(spot, french)}"
    app = in_front(session)
    if not _on(session):
        return ""
    if failed is not None and now - failed[0] < SHOW_S and failed[2] == app:
        session.stuck_on = None
        rows, mends = taught.load(session.cfg), failed[3] if len(failed) > 3 else None
        if mends:  # one place of a lesson was not found: only that one is new
            for r in rows:
                if r["name"] == mends[0] and mends[1] in r["steps"]:
                    r["steps"] = [line if s == mends[1] else s for s in r["steps"]]
                    r["spots"] = {**{k: v for k, v in (r.get("spots") or {}).items() if k != mends[1]}, line: spot}
                    taught.save(session.cfg, rows)
                    return f" C'est noté pour « {r['name']} »." if french else f" I've changed that in “{r['name']}”."
        name = re.sub(r"^(?:(?:okay|ok|please|can you|could you|now|so|and|alors|bon)[\s,]+)*", "", failed[1].strip(" .!?"), flags=_I)[:80]
        if not name or taught._SECRET.search(name) or learned._QUESTION.match(name):
            return ""
        row = next((r for r in rows if r.get("how") in taught.OWN and any(taught._plain(n) == taught._plain(name) for n in taught.called(r))), None)
        kept = taught.keep(session.cfg, row["name"] if row else name, [f"Open {app}", line], "shown", spots={line: spot}, **({"also": row["also"]} if row and row.get("also") else {}))
        session.shown_now = (now, kept["name"])
        return f" Je m'en souviens : « {kept['name']} », c'est ça." if french else f" I'll remember: that is how to “{kept['name']}”."
    if last is not None and now - last[0] < 25:
        for r in (rows := taught.load(session.cfg)):
            if r["name"] == last[1] and r.get("how") == "shown" and len(r["steps"]) < taught.MOST_STEPS:
                while line in r["steps"]:
                    line += " again"
                r["steps"].append(line)
                r["spots"] = {**(r.get("spots") or {}), line: spot}
                taught.save(session.cfg, rows)
                session.shown_now = (now, r["name"])
                return f" C'est la suite de « {r['name']} »." if french else f" Added to “{r['name']}”."
    return ""


SHOW_S = 180.0  # after "I can't find that" they have so long to show it


async def go(p, row: dict):
    """The way again, each step looked for first. The outcome, or None: the
    model goes on, from where it stands now."""
    from . import pilot

    done: list[str] = []
    for raw in row["steps"]:
        m = _STEP.match(raw)
        if m is None or p.s.stopping:
            break
        n = None
        if name := m["name"] or m["box"]:
            for _ in range(5):  # what the step before opened comes a moment later
                if (n := _there(p, name, bool(m["box"]))) is not None:
                    break
                if not done:
                    break
                await p.settled(p.what_shows(), 0.4)
                await p.see()
            if n is None:
                break
        if m["how"]:
            verb = {"Click": "click", "Double click": "double", "Right click": "right"}[m["how"]]
            line = pilot.Line(verb, n, name=m["name"], raw=raw)
        elif m["text"]:
            line = pilot.Line("type", n or 0, m["text"], m["box"] or "", raw=raw)
        elif m["keys"]:
            line = pilot.Line("press", text=m["keys"], raw=raw)
        else:
            line = pilot.Line("open", text=m["open"], raw=raw)
        p.asked_for[" ".join((m["name"] or "").split())[:70]] = True  # belongs to it: that was found out the first time
        did = await p.act(line)
        if not did.ok:
            break
        done.append(raw)
        (p.did.append(did.tell) if did.tell else None)
        if did.note:
            p.notes.append(did.note)
        if did.fresh:
            await p.see()
    if len(done) == len(row["steps"]):
        p.s.learned_run = (row["name"], time.monotonic())
        told, times = p.told_together() or "Done.", int(row.get("times") or 0)
        rows = taught.load(p.s.cfg)
        for r in rows:
            if r["name"] == row["name"] and r.get("app") == row.get("app") and r.get("how") == learned.HOW:
                r["times"] = times + 1
                taught.save(p.s.cfg, rows)
        return pilot.Outcome(f"{told} {KNOWS}" if times < 2 and _worth_telling(row["steps"]) else told)
    if done:  # moved, renamed or gone in the middle: found anew the next time
        drop(p.s.cfg, row)
        p.way = None
    else:  # another page of it: the model finds the way from here, and that one is kept instead
        p.way, p.wrong = [], False
    return None

