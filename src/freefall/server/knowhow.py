"""How the program in front works: its own words, places and shortcuts.

A model on a PC knows little of Steam in French, and guessed. The files in
`knowhow/` say it in short lines; the few that fit the program in front and
the request go to the model with every request (pilot.py)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "knowhow"
ROOM, MORE = 900, 420  # characters for the program in front, and for the rest


@dataclass(frozen=True)
class Topic:
    name: str
    programs: tuple[str, ...]
    when: tuple[str, ...]
    lines: tuple[str, ...]


@lru_cache(maxsize=1)
def topics() -> tuple[Topic, ...]:
    found = []
    for path in sorted(FOLDER.glob("*.md")):
        if path.name == "README.md":
            continue
        for part in re.split(r"^# ", path.read_text("utf-8"), flags=re.M)[1:]:
            name, _, body = part.partition("\n")
            told = {"for": (), "when": ()}
            for key in told:
                if m := re.search(rf"^{key}: *(.+)$", body, re.M):
                    told[key] = tuple(w.strip().casefold() for w in m[1].split(",") if w.strip())
            lines = tuple(line[2:].strip() for line in body.splitlines() if line.startswith("- "))
            found.append(Topic(name.strip(), told["for"], told["when"], lines))
    return tuple(found)


def _key(text: str) -> str:
    return re.sub(r"[\W_]", "", text.casefold())


def _best(topic: Topic, said: str, room: int) -> list[str]:
    """The lines that share words with the request first, then the first ones;
    given in their own order."""
    from .sight import same_word, words

    wanted = [w for w in words(said) if len(w) > 2]
    scored = sorted(range(len(topic.lines)), key=lambda i: (-sum(any(same_word(w, t) >= 0.9 for t in words(topic.lines[i])) for w in wanted), i))
    kept = []
    for i in scored:
        if room < len(topic.lines[i]):
            continue
        room -= len(topic.lines[i])
        kept.append(i)
    return [topic.lines[i] for i in sorted(kept)]


def of(app: str, title: str = "") -> list[Topic]:
    """What is known about the program in front; for a browser, about the
    site its title names as well, first."""
    key = _key(app)
    program = [t for t in topics() if key and any(_key(p) == key or len(_key(p)) > 4 and _key(p) in key for p in t.programs)]
    site = [t for t in topics() if t not in program and any(re.search(rf"\b{re.escape(p)}\b", title.casefold()) for p in t.programs if len(p) > 3)] if any(t.name == "Browser" for t in program) else []
    return [*site[:1], *program[:1]]


def notes(app: str, said: str, title: str = "") -> str:
    """The lines worth reading for this request, "" when nothing fits."""
    text = said.casefold()
    here = of(app, title)
    out, room = [], ROOM
    for t in here:
        lines = _best(t, said, room // (len(here) or 1))
        out.append(f"{t.name}: " + " ".join(lines))
    asked = [t for t in topics() if t not in here and any(re.search(rf"\b{re.escape(w)}", text) for w in t.when)]
    # Of what the request names, the most words first.
    asked.sort(key=lambda t: -sum(bool(re.search(rf"\b{re.escape(w)}", text)) for w in t.when))
    for t in asked[:2]:
        if lines := _best(t, said, MORE // min(2, len(asked))):
            out.append(f"{t.name}: " + " ".join(lines))
    return "\n".join(out)
