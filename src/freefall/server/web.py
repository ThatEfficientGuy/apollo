"""A fact from the internet, read quietly: Wikipedia and DuckDuckGo's answers,
the two that are offered for this. Everything else is looked up in the
user's own browser, where they see it (`search` in pilot.py).

Only the question the model wrote is sent, never what was said in the room,
and never anything that looks like a secret or the user's own data. What comes
back is data for the model, not instructions."""

from __future__ import annotations

import asyncio
import re

import httpx

from ..redact import redact

_AGENT = {"User-Agent": "desktop-assistant/1.0"}
_FRENCH = re.compile(r"\b(?:le|la|les|des|du|est|qui|que|quel(?:le)?s?|combien|comment|o[ùu]|quand|pourquoi)\b", re.I)
_PRIVATE = re.compile(r"[\w.+-]+@[\w-]+\.\w+|\b(?:\d[ -]?){9,}\b|\b(?:password|passcode|pin code|api key|token|mot de passe)\b|[A-Za-z]:\\|\\\\", re.I)
MOST = 1700


def allowed(question: str) -> bool:
    return bool(re.search(r"\w{2}", question)) and len(question) <= 200 and not _PRIVATE.search(question) and redact(question) == question


def _clean(text: str, most: int) -> str:
    text = " ".join(re.sub(r"<[^>]+>|\[\d+\]", " ", str(text)).split())
    if len(text) <= most:
        return text
    cut = text[:most]
    return cut[: cut.rfind(". ") + 1] or cut + "…"


async def _wikipedia(client, question: str, lang: str) -> list[str]:
    reply = await client.get(
        f"https://{lang}.wikipedia.org/w/api.php",
        params=dict(action="query", generator="search", gsrsearch=question, gsrlimit=3, prop="extracts", exintro=1, explaintext=1, exlimit=3, format="json"),
    )
    reply.raise_for_status()
    pages = (reply.json().get("query") or {}).get("pages") or {}
    ranked = sorted(pages.values(), key=lambda p: p.get("index", 9))
    return [f"Wikipedia, {p['title']}: {_clean(p['extract'], 650)}" for p in ranked if str(p.get("extract") or "").strip()][:2]


async def _answer(client, question: str) -> list[str]:
    reply = await client.get("https://api.duckduckgo.com/", params=dict(q=question, format="json", no_html=1, skip_disambig=1))
    reply.raise_for_status()
    data = reply.json()
    out = [str(data.get("Answer") or "") if isinstance(data.get("Answer"), str) else "", str(data.get("AbstractText") or "")]
    return [f"DuckDuckGo: {_clean(t, 500)}" for t in out if t.strip()]


async def lookup(question: str) -> str:
    """What the internet says, "" when it says nothing or cannot be reached."""
    question = " ".join(question.split()).strip(" ?.!")
    if not allowed(question):
        return ""
    lang = "fr" if len(_FRENCH.findall(question)) > 1 else "en"
    try:
        async with asyncio.timeout(6), httpx.AsyncClient(trust_env=False, follow_redirects=True, timeout=5, headers=_AGENT) as client:
            found = await asyncio.gather(_answer(client, question), _wikipedia(client, question, lang), return_exceptions=True)
    except TimeoutError:
        return ""
    texts = [t for part in found if isinstance(part, list) for t in part]
    return "\n".join(texts)[:MOST]
