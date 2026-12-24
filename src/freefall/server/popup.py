"""Something lies over the control the user named: an offer, a cookie notice.

The element list still holds what is behind a popup, so Freefall clicked the
popup's backdrop and said "Pressed Add to cart". Now the client is asked what
lies under the click (`ax.at`). A covered control is not clicked; the popup is
closed by its own way out ("No thanks", "Close"), never by agreeing to it.
"""

from __future__ import annotations

import re

from ..commands import element_name, element_role

# How to leave, the clearest refusal first. Nothing here agrees to anything.
_WAYS_OUT = [
    re.compile(rf"(?:{words})[\s.!]*", re.I)
    for words in (
        r"no,? thanks?(?: you)?|no thank you|non,? merci|reject(?: all)?(?: cookies)?|refuse(?: all)?|decline(?: all)?|(?:tout )?refuser(?: tout)?"
        r"|continue without accepting|continuer sans accepter|(?:use )?(?:only )?(?:strictly )?necessary (?:cookies )?only|only necessary(?: cookies)?",
        r"not now|maybe later|later|remind me later|skip|dismiss|plus tard|pas maintenant|ignorer",
        r"close|close (?:this )?(?:dialog|popup|pop-up|modal|window|banner|message)|fermer|×|✕|✖|x",
    )
]


def lies_over(el: dict, spots: list | None) -> bool:
    """Whether what is under the middle of `el` is something else, over it."""
    spots = [s for s in spots or [] if isinstance(s, dict) and all(isinstance(s.get(k), int) for k in "xywh")]
    if not spots:
        return False

    def within(s, e, slack=3):
        return s["x"] >= e["x"] - slack and s["y"] >= e["y"] - slack and all(
            s[a] + s[b] <= e[a] + e[b] + slack for a, b in (("x", "w"), ("y", "h"))
        )

    if any(within(s, el) for s in spots):
        return False  # the control, or a part of it
    # A label over its own checkbox is about as large and presses it. Only a
    # much larger thing is a popup or its backdrop. A whole window says
    # nothing: the browser did not look closer.
    top = spots[0]
    # Steam says nothing about its inside: at every point Windows answers with
    # the one empty sheet its page is drawn on, as large as the window. "Click
    # on CONTACTS" was refused for it, three times (real Steam, 2026-12-23).
    # What a page puts over itself always lies in a document.
    window = next((s for s in spots if s.get("role") == "window"), None)
    if window and not any(s.get("role") == "document" for s in spots) and top["w"] * top["h"] >= 0.8 * window["w"] * window["h"]:
        return False
    return top.get("role") != "window" and top["w"] * top["h"] > 4 * el["w"] * el["h"]


def inside(e: dict, page: dict) -> bool:
    x, y = e["x"] + e["w"] // 2, e["y"] + e["h"] // 2
    return page["x"] <= x < page["x"] + page["w"] and page["y"] <= y < page["y"] + page["h"]


def ways_out(table, page: dict | None) -> list[int]:
    """Buttons of the page that may close its popup, the best first. The caller
    checks that the button itself is on top. None of a form that holds the
    user's words. Never one outside the page: "Close" there is the browser's."""
    if page is None:
        return []
    if any(element_role(e) in ("field", "combobox") and e.get("dialog") and str(e.get("value") or "").strip() for e in table.elements.values()):
        return []
    found = []
    for n, e in table.elements.items():
        if element_role(e) not in ("button", "link") or e.get("enabled") is False or not inside(e, page):
            continue
        for rank, way in enumerate(_WAYS_OUT):
            if way.fullmatch(element_name(e).strip()):
                found.append((rank, n))
    return [n for _, n in sorted(found)]
