"""“Click on this”: what the pointer rests on. “Double click on the library”,
“right click on that file”: how, and on what. “Click and play” is how “click
on Play” is heard (the user's test of 0.4.4)."""

import re
from dataclasses import dataclass

from ..commands import element_name, element_role

_I = re.IGNORECASE
_LEAD = r"(?:(?:okay|ok|so|then|and|now|well|please|alright|all right|yeah|yes|no|hey|just|alors|donc|puis|ensuite|et|maintenant|bon|non|oui|to|for)[\s,]+)*"
_ASKS = r"(?:(?:you(?:'ll| will)? (?:just )?(?:need|have|got) to|you (?:must|should|can)|i (?:want|need) you to|(?:can|could|would|will) you|go ahead and|try to|tu (?:dois|peux|devrais)|il faut(?: que tu)?|(?:peux|pourrais)[- ]tu|je veux que tu|faut) (?:just |please )?)?"
_WAY = r"(?:(?P<way>double|right|left|droit)[- ]?)?(?:click(?:ing)?|clique[rs]?|press|tap|appuie[rz]?)(?P<droit> droit)?|(?:fais |do |make )?(?:un |a )?(?P<way2>double|right)[- ]cli(?:c|ck)|(?:fais |do )?(?:un |a )?clic (?P<way3>droit)"
_THIS = r"(?:(?:right |just )?(?:here|there)|this(?: one| thing| button| here| right here)?|that(?: one| thing| button| right there)?|(?:where|what) (?:my |the )?(?:mouse|pointer|cursor|i(?:'m| am)?)(?: am| is)?(?: pointing| at| on| right now| now)*|under (?:my|the) (?:mouse|pointer|cursor)|ici|l[àa](?:[- ]dessus)?|dessus|[çc]a|ceci|celui[- ](?:l[àa]|ci)|celle[- ](?:l[àa]|ci)|ce bouton)"
_HERE = re.compile(rf"^{_LEAD}(?:(?:to|pour) (?P<goal>.{{3,60}}?),? )?{_LEAD}{_ASKS}(?:{_WAY})(?: (?:on|at|sur))?(?: (?:the )?)?(?P<this>{_THIS})(?: (?:now|please|for me|right now|maintenant|stp|s'il te pla[iî]t))*$", _I)
_HOW = re.compile(rf"^(?P<lead>{_LEAD}{_ASKS})(?:{_WAY})(?: (?:on|sur|at))? (?P<what>.{{2,60}})$", _I)
_AND = re.compile(rf"^(?P<lead>{_LEAD})(?P<verb>click|clique|press) (?:and|an|en|et) (?P<what>play|jouer|start|install|download|continue|next|okay|ok|accept|close|cancel|back|save|open|skip|resume|stop|settings|library|store)$", _I)


def _said(text: str) -> str:
    return " ".join(text.replace("’", "'").split()).strip(" .!?…,")


def _way(m) -> str:
    way = (m["way"] or m["way2"] or m["way3"] or m["droit"] or "").strip().casefold()
    return {"double": "double", "right": "right", "droit": "right"}.get(way, "click")


@dataclass(frozen=True)
class Here:
    way: str  # click, double, right
    goal: str = ""  # "to open Northgard, click on this": what it is good for


def here(text: str) -> Here | None:
    m = _HERE.match(_said(text))
    return Here(_way(m), (m["goal"] or "").strip(" ,")) if m else None


# Inside a longer sentence: "so basically you need to click on this button right
# there", "you click on this", "it's this one", "right there".
_CLICKS = r"\b(?:(?:double|right|left|droit)[- ]?)?(?:click(?:ing|s)?|clique[rsz]?|press|tap|hit|appuie[rsz]?|appuyer|cli[ck] droit|clic)\b"
_PLACE = r"\b(?:here|there|this|that|ici|l[àa]|dessus|[çc]a|celui[- ](?:ci|l[àa])|celle[- ](?:ci|l[àa])|ce bouton|cette ic[ôo]ne)(?!\w)"
_IN_IT = re.compile(
    rf"{_CLICKS}(?:[ ,]+[\w']+){{0,6}}?[ ,]+{_PLACE}"
    r"|^\W*(?:(?:it'?s|that'?s|this is|is|c'est|see|look|you see|voil[àa]|and|then|so|okay|ok|just|yes|no|on|you|et|puis|sur)[\s,]+)*(?:(?:right |just |over )?(?:here|there)|(?:this|that) (?:one|button|icon|thing)|ici|juste l[àa]|l[àa]|ce bouton|cette ic[ôo]ne|celui[- ](?:ci|l[àa]))(?:,? (?:right |just |over )?(?:here|there|l[àa]))?[\s.!]*$",
    _I,
)
_NOT_IT = re.compile(r"\b(?:not|don't|do not|never|instead of|pas|jamais)\b", _I)


def shows(text: str) -> str | None:
    """How ("click", "double", "right") the thing under the pointer is used,
    when the user speaks of it in a lesson; None when they speak of no place."""
    said = " ".join(text.replace("’", "'").split())
    if (whole := here(said)) is not None:
        return whole.way
    m = _IN_IT.search(said)
    if m is None or _NOT_IT.search(said[: m.end()]):
        return None
    way = re.search(r"\b(double|right|droit)[- ]?(?:click|clic|clique)|\bcli\w+ (droit)\b", m[0], _I)
    return "click" if way is None else "double" if (way[1] or "").casefold() == "double" else "right"


def how(text: str) -> tuple[str, str] | None:
    """("double", "click on the library") for "Double click on the library";
    None for a usual click."""
    m = _HOW.match(_said(text))
    return (way, f"click on {m['what']}") if m and (way := _way(m)) != "click" else None


def mended(text: str) -> str:
    """"Then click and play" -> "click on play"."""
    m = _AND.match(_said(text))
    return f"{m['verb']} {'sur' if m['verb'].casefold() == 'clique' else 'on'} {m['what']}" if m else text


def under(table, at) -> dict | None:
    """The smallest thing with a name where the pointer is; what stands right
    beside it when there is none (the name of a game's picture)."""
    if table is None or at is None:
        return None
    x, y = at
    named = [e for e in table.elements.values() if element_name(e).strip() and element_role(e) not in ("window", "document") and not e.get("window")]
    on = [e for e in named if e["x"] <= x < e["x"] + e["w"] and e["y"] <= y < e["y"] + e["h"]]
    if on:
        return min(on, key=lambda e: e["w"] * e["h"])

    def away(e):
        return max(e["x"] - x, 0, x - e["x"] - e["w"]) + max(e["y"] - y, 0, y - e["y"] - e["h"])

    near = min(named, key=away, default=None)
    return near if near is not None and away(near) <= 24 else None


async def run(p, wanted: Here):
    """Clicks where the pointer is (`p`: the pilot of this request)."""
    from . import spots, ways
    from .pilot import Outcome, in_front

    at = p.s.pointer_px(p.frame)
    if at is None:
        return Outcome("I don't know where your pointer is. Put it on the thing and say “click on this”.", "unverified")
    shown = [w for w in getattr(p.s, "ax_shown", None) or () if isinstance(w, dict)]
    spot = spots.take(p.table, p.frame, at, shown, in_front(p.s))
    # Only what is under it: "Clicked “Rechercher par nom”" was said of the
    # button next to it (user's log, 2026-12-24).
    thing = spots._named(p.table, *at)
    name = " ".join(element_name(thing).split())[:60] if thing else ""
    before = p.what_shows()
    error = await p.raw([f"double {at[0]} {at[1]}" if wanted.way == "double" else f"click {at[0]} {at[1]}" + (" right" if wanted.way == "right" else "")])
    if error:
        return Outcome(p.failed(error, f"click on “{name}”" if name else "click there").note, "unverified")
    p.acts += 1
    changed = await p.settled(before, but=name)
    did = {"click": "Clicked", "double": "Double-clicked", "right": "Right-clicked"}[wanted.way]
    note = f"{did} “{name}”." if name else f"{did} {spots.called(spot)}." if spot is not None and spot.get("beside") else f"{did} there."
    if not changed:
        return Outcome(note.rstrip(".") + ", but nothing changed on the screen.", "unverified")
    if spot is not None and not wanted.goal and (more := ways.showed(p.s, spot, wanted.way)):
        note += more
        p.way = None
    if wanted.goal and name:
        kept = await p.keep("remember", f"To {wanted.goal}, click on “{name}” in {in_front(p.s) or 'that program'}")
        if kept.ok:
            note += f" I'll remember that this is how to {wanted.goal}."
    return Outcome(note)
