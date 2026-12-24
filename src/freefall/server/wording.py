"""Changes to a text that need no model: the user says the words themselves, or
names the word that is wrong.

"I just want to say yo I'm back" was answered with a new text of the model's,
with a part in it that had been thrown out four times. One message took 25
sentences and was given up (the user's test, 2026-12-23). Here the words they
say are the text, a part they throw out is cut out and stays out, and one word
is put in the place of another."""

from __future__ import annotations

import re

_I = re.IGNORECASE
_LEAD = r"(?:(?:okay|ok|so|please|alright|all right|now|just|then|and|but|no|nah|yes|yeah|hey|well|wait|actually|apollo|sorry|look|listen|bon|alors|maintenant|non|oui|mais|donc|en fait)[\s,.!…]+)*"
_TEXT = r"(?:(?:the|my|this|that|your|le|la|mon|ma|ce|cette) )?(?:whole )?(?:message|text|sentence|draft|texte|phrase|it|[çc]a)"

# What may stand behind the words: "... So change the message."
_BEHIND = re.compile(
    rf"[\s,.;]*\b(?:so |and |then |now |alors |donc |et )*(?:(?:please )?(?:change|fix|correct|rewrite|redo|update|put|write|say|send me|make) (?:{_TEXT}|that|this)(?: (?:instead|again|then|now|for me|please|like that|in (?:the )?(?:message|box|chat)))*|(?:nothing|and nothing) (?:else|more)|that'?s (?:it|all)|only that|just that|instead|please|change (?:le|la)|corrige(?:[- ](?:le|la))?|c'est tout|rien d'autre|juste [çc]a)[\s.!?]*$",
    _I,
)
_WORDS = (
    # "What I wanted to say is that I'm ready", "This is not what I meant. What I meant to say is ..."
    rf"(?:.{{0,60}}[.!,]\s*)?{_LEAD}(?:what|all) i (?:(?:really|actually|just) )?(?:want(?:ed)?|meant?|mean|was trying|tried|would like)(?: (?:you )?to (?:say|write|tell(?: (?:him|her|them))?|put|send))?(?: (?:here|there))?[\s,]+(?:is|was)(?: just| simply| only)?[\s,:]+(?:that )?(?P<a>.+)",
    # "I just want to say yo I'm back", "I only wanted to say ..."
    rf"{_LEAD}i (?:just|only|simply|really just) (?:want(?:ed)?|need|meant)(?: (?:it|you|the message))? to (?:say|write|be|tell (?:him|her|them))[\s,:]+(?:that )?(?P<b>.+)",
    # "No. I meant yo I'm back.", "I said: ..."
    rf"{_LEAD}i (?:meant|mean|said)(?: to say)?[\s,:]+(?:that )?(?P<c>.+)",
    # "It should say ...", "Make it say ...", "just say ...", "write exactly ..."
    rf"{_LEAD}(?:(?:it|the (?:message|text)) should (?:just |only |simply )?(?:say|be|read)|make (?:it|the (?:message|text)) (?:just |only )?(?:say|read)|(?:just|only|simply|exactly) (?:say|write|put)|(?:say|write|put) (?:just|only|exactly|simply)|(?:say|write|put) (?:this|exactly this|the following))[\s,:]+(?:that )?(?P<d>.+)",
    # "Put it more chill, like say. Yo, I'm back.": the example is the text.
    rf"{_LEAD}(?:(?:put|make|write|say) (?:it|that|this|the (?:message|text)|something)|something)\b[^.!?]{{0,60}}?\b(?:like(?: (?:say|saying|this|that|just|for example|just say))*|for example|such as|as in|(?:you can|just) say)\s*[,.:;…]+\s*(?P<e>.+)",
    rf"{_LEAD}(?:ce que je (?:veux|voulais|voudrais)(?: dire)?|tout ce que je (?:veux|voulais) dire)[\s,]+c'(?:est|[ée]tait)(?: juste)?[\s,:]+(?:que |qu')?(?P<f>.+)",
    rf"{_LEAD}je (?:veux|voulais|voudrais) (?:juste|seulement|simplement) (?:dire|[ée]crire)[\s,:]+(?:que |qu')?(?P<g>.+)",
    rf"{_LEAD}(?:je voulais dire|j'ai dit)[\s,:]+(?:que |qu')?(?P<h>.+)",
    rf"{_LEAD}(?:[ée]cris|mets|dis) (?:juste|seulement|simplement|exactement)[\s,:]+(?:que |qu')?(?P<i>.+)",
)
_SAYS = [re.compile(w + r"$", _I | re.S) for w in _WORDS]
# Not words for a text, but what he has to do with one.
_AN_ORDER = re.compile(
    r"(?:the |a |my |your |to )?(?:other one|this one|that one|discord|the \w+ (?:button|window|tab|one))\W*$|(?:to )?(?:open|close|click|delete|remove|erase|cancel|undo|stop|send|make it|change|translate|shorten|play|pause|scroll|go (?:to|on|in|back)|press|ouvre|ferme|clique|supprime|efface|annule|envoie|change|traduis)\b"
    r"|(?:shorter|longer|friendlier|nicer|better|in (?:french|english)|plus (?:court|long|gentil)|en (?:fran[çc]ais|anglais))\W*$",
    _I,
)
_ABOUT_WORDS = re.compile(r"\b(?:is|was|means?|instead of|not|spell\w*|with an?|in (?:lower|upper) ?case)\b", _I)


def its_words(said: str) -> str | None:
    """The whole text, when they say it themselves."""
    text = " ".join(said.replace("’", "'").split())
    for way in _SAYS:
        m = way.fullmatch(text)
        if m is None:
            continue
        words = next(v for v in m.groupdict().values() if v)
        if m.groupdict().get("a") and not re.search(r"\b(?:say|write|tell|put|send|mean\w*|trying|tried|that)\b", text[: m.start("a")], _I):
            return None  # "what I want is a pizza place"
        words = _BEHIND.sub("", words).strip(" ,;:\"“”«»")
        if not words or _AN_ORDER.match(words) or len(words.split()) > 60:
            return None
        if m.groupdict().get("c") or m.groupdict().get("h"):
            # "I meant Discord", "I said close it": one word is no message.
            if len(words.split()) < 3:
                return None
        return written(words)
    return None


def written(words: str) -> str:
    """Said out loud, as one writes it: a capital first, a stop at the end."""
    words = re.sub(r"\bi\b(?=['\s,.!?]|$)", "I", words.strip())
    words = re.sub(r"^(yo|hey|hi|hello|salut|coucou|bonjour)[\s,]+(?=\w)", lambda m: m[1].capitalize() + ", ", words, flags=_I) if len(words.split()) > 1 and not re.match(r"(?:hey|hi|hello|salut|coucou|bonjour) (?:[A-ZÀ-Ý]|everyone|guys|all|there|tout|les)", words) else words
    words = words[:1].upper() + words[1:]
    return words if words[-1] in ".!?…" or not words[-1].isalnum() else words + "."


# --------------------------------------------------------- one word for another

_MEANS = (
    r"(?:.{0,40}[.!,]\s*)?i (?:do not|don't|didn't|did not) (?:mean|say|want)[\s,]+(?P<a>[^,.!?]{1,30}?)[\s,.!?]+(?:but |and )?(?:i (?:mean|meant|said|say|want)[\s,:]+)?(?P<b>[^,.!?]{1,30})",
    r"(?:i (?:said|meant) |it'?s )?not[\s,]+(?P<a>[^,.!?]{1,30}?)[\s,.!?]+(?:but |it'?s |i (?:mean|meant|said) )?(?P<b>[^,.!?]{1,30})",
    r"(?:it'?s |i (?:said|meant) )(?P<b>[^,.!?]{1,30}?)[\s,.]+(?:and )?not (?P<a>[^,.!?]{1,30})",
    r"(?:the word )?(?P<a>[^,.!?]{1,30}?) (?:should be|means|is supposed to be|has to be|must be) (?P<b>[^,.!?]{1,30})",
    r"(?:change|replace|swap|correct|remplace|change) (?:the words? )?(?P<a>[^,.!?]{1,30}?) (?:with|by|to|for|into|par|en) (?:the word )?(?P<b>[^,.!?]{1,30})",
    r"(?:c'est )?pas[\s,]+(?P<a>[^,.!?]{1,30}?)[\s,.!?]+(?:mais |c'est )?(?P<b>[^,.!?]{1,30})",
)
_MEANT = [re.compile(rf"{_LEAD}{w}(?: (?:in|dans) {_TEXT})?[\s.!?]*$", _I) for w in _MEANS]
# What speech recognition writes for a word that the user says with an accent.
_SOUNDS = {"ider": "idea", "id": "idea", "i.d": "idea", "i.d.": "idea", "idear": "idea", "aider": "idea"}
_CASE = re.compile(
    rf"{_LEAD}(?:put|make|write|turn|change|set|mets|[ée]cris) (?:the word )?[\"“]?(?P<w>[^\"”]{{1,40}}?)[\"”]? (?:in|into|to|en) (?:all )?(?P<how>lower ?case|small letters|upper ?case|capitals?|caps|capital letters|big letters|minuscules?|majuscules?)[\s.!?]*$|{_LEAD}(?:no |without )(?:a )?capital (?:letter )?(?:on|for|in|at) (?:the word )?(?P<x>[\w' -]{{1,40}}?)[\s.!?]*$",
    _I,
)


def _spots(text: str, word: str) -> list[tuple[int, int]]:
    """Where a word or two stand in a text, whole; sounds count as the word."""
    names = {word.casefold(), _SOUNDS.get(word.casefold(), word.casefold())}
    if _SOUNDS.get(word.casefold()) == "idea" or word.casefold() == "idea":
        names |= {"id", "idea", "ider"}
    out = []
    for n in names:
        out += [(m.start(), m.end()) for m in re.finditer(rf"(?<!\w){re.escape(n)}(?!\w)", text, _I)]
    return sorted(set(out))


def swap(old: str, said: str) -> str | None:
    """"I don't mean ID, I mean idea", "put idea in lowercase"."""
    text = " ".join(said.replace("’", "'").split())
    if (m := _CASE.match(text)) is not None:
        word = (m["w"] or m["x"]).strip()
        low = m["x"] or re.match(r"low|small|min", m["how"], _I)
        spots = _spots(old, word) if word.casefold() not in ("it", "this", "that", "everything", "all", "the text", "the message", "ça", "tout") else []
        for start, end in reversed(spots):
            old = old[:start] + (old[start:end].lower() if low else old[start:end].upper()) + old[end:]
        return old if spots else None
    for way in _MEANT:
        if (m := way.match(text)) is None:
            continue
        a, b = m["a"].strip(" \"“”"), m["b"].strip(" \"“”")
        if b.casefold() in _SOUNDS and b.casefold() != "id":
            b = _SOUNDS[b.casefold()]
        spots = [(m2.start(), m2.end()) for m2 in re.finditer(rf"(?<!\w){re.escape(a)}(?!\w)", old, _I)]
        if not spots or not b or a.casefold() == b.casefold():
            continue
        for start, end in reversed(spots):
            was = old[start:end]
            new = b if any(c.isupper() for c in b[1:]) or not (was[:1].isupper() and (start == 0 or old[:start].rstrip()[-1:] in ".!?\n")) else b[:1].upper() + b[1:]
            old = old[:start] + (new.lower() if new.isupper() and new.casefold() in ("idea",) else new) + old[end:]
        return old
    return None


# ------------------------------------------------------------ a part thrown out

_OUT = re.compile(
    rf"(?:.{{0,40}}[.!,]\s*)?{_LEAD}(?:i (?:told|asked) you (?:to )?|i (?:want|need|said) (?:you )?(?:to )?|you (?:have|need) to |can you |please )*(?:to )?"
    rf"(?:(?:not|don't|do not|never|stop) (?:to )?(?:put|putting|say|saying|write|writing|mention|mentioning|include|including|talk(?:ing)? about|use|using|add|adding)|(?:forget|delete|remove|erase|take (?:out|off|away)|cut(?: out)?|get rid of|drop|leave out|skip|without|supprime|enl[èe]ve|efface|retire|oublie|sans)|(?:ne )?(?:mets|parle|dis|[ée]cris) pas)"
    rf"[\s,]+(?:about |de |du )?(?:(?:the|that|this|my|any|le|la|les|l'|cette?|mon|ma) ?)?(?P<p>(?:part|bit|thing|sentence|words?|partie|phrase|mots?|truc|chose) (?:about|with|where (?:it|you) says?|on|sur|de|avec|du) )?(?:the |my |l'|le |la )?[\"“]?(?P<x>[^\"”]{{2,40}}?)[\"”]?(?P<q> (?:part|bit|thing|sentence|words?|stuff|partie|truc))?(?: (?:in|from|of|out of|dans|de) {_TEXT})?(?: (?:please|now|again|anymore|at all|stp|maintenant))*[\s.!?]*$",
    _I,
)
_WHOLE = re.compile(rf"(?:{_TEXT}|what (?:i|you|we) .+|ce qu.+|everything|all|all of it|tout|this|that|it|them|the last|the first|last|first|emojis?|mistakes?|errors?|(?:the )?(?:first|last|second) (?:sentence|word|line|part))", _I)
_JOINS = r"(?:,? (?:and|but|while|so|with|then|also|plus|or|et|mais|avec|puis|ainsi que|en)|[,;:–—]|,? (?:so that|because|as well as|in order))"


def thrown_out(said: str) -> str | None:
    """The word of the part that has to go: "ID" in "I told you to not put the ID part"."""
    m = _OUT.match(" ".join(said.replace("’", "'").split()))
    if m is None or _WHOLE.fullmatch(m["x"].strip()) or not (m["p"] or m["q"]) and len(m["x"].split()) > 5:
        return None
    return m["x"].strip()


def without(old: str, word: str) -> str | None:
    """The text without the part that has this word, whole before and after:
    "I'm ready to play and improve my ID." is "I'm ready to play."."""
    spots = _spots(old, word)
    if not spots and len(word.split()) > 1:
        from .rewrite import _place

        spots = [at] if (at := _place(old, word)) else []
    if not spots:
        return None
    for start, _ in reversed(spots):
        if start >= len(old):
            continue
        ends = [m for m in re.finditer(r"[.!?…]+(?=\s|$)|\n", old)]
        begin = max([m.end() for m in ends if m.end() <= start], default=0)
        stop = next((m for m in ends if m.start() >= start), None)
        finish, mark = (stop.start(), stop[0]) if stop else (len(old), "")
        sentence = old[begin:finish]
        at = start - begin
        joins = [m for m in re.finditer(rf"{_JOINS}(?=\s)", sentence, _I) if m.start() > 0]
        first = next((m for m in reversed(joins) if m.end() <= at), None)
        after = next((m for m in joins if m.start() >= at), None)
        if first is None and after is None:
            old = old[:begin].rstrip(" ") + old[finish + len(mark) :]  # the whole sentence is about it
            continue
        if first is None:
            rest = sentence[after.end() :].strip(" ,")
            lead = re.match(r"\s*", sentence)[0]
            if len(rest.split()) < 2:
                return None
            old = old[:begin] + lead + rest[:1].upper() + rest[1:] + old[finish:]
            continue
        left = sentence[: first.start()]
        if after is not None and after.start() > first.start():
            tail = sentence[after.start() :]
            old = old[:begin] + left + (tail if first[0].strip(" ,") or not tail.startswith(",") else tail) + old[finish:]
        else:
            old = old[:begin] + left.rstrip(" ,") + old[finish:]
    old = re.sub(r"[ \t]{2,}", " ", old).strip()
    old = re.sub(r"\s+([,.!?])", r"\1", old)
    if len(re.findall(r"\w+", old)) < 2 or _spots(old, word):
        return None
    # "I want to play and to" is no text any more.
    if re.search(r"\b(?:and|to|my|the|a|with|while|et|de|à|mon|ma|le|la|for|of|i'm|je)[\s.!?]*$", old, _I):
        return None
    return old


# ------------------------------------------------------------- both, for a text


def edit(old: str, said: str) -> tuple[str, str] | None:
    """(the new text, what went out of it) for what needs no model."""
    if (new := swap(old, said)) is not None and new != old:
        return new, ""
    if (new := its_words(said)) is not None:
        return new, ""
    if (word := thrown_out(said)) is not None and (new := without(old, word)) is not None:
        return new, word
    return None


def about(said: str) -> bool:
    """It may be such a change; whether there is a text is another question."""
    text = " ".join(said.replace("’", "'").split())
    return len(text.split()) < 60 and (its_words(text) is not None or thrown_out(text) is not None or _CASE.match(text) is not None or any(w.match(text) for w in _MEANT))


# ------------------------------------------- an order to him inside the message

_ORDER_BEHIND = re.compile(
    r"[\s,.;]*\b(?:and |so |then |please |also |et |donc )*(?:improve|better|polish|fix|correct|sort out|rephrase|reword|clean up|am[ée]liore|corrige|reformule)(?: (?:on )?(?:my|the|this|that|mon|ma|le|la|l'|cette?))? ?(?:id(?:ea|er|ear|ée)?s?|i\.?d\.?|text|message|wording|sentence|it|words|id[ée]e|texte|phrase)(?: (?:please|for me|a (?:bit|little)))*[\s.!?]*$",
    _I,
)


def meant_for_him(said: str) -> str:
    """Without "improve my idea" at the end, which is for Apollo: it was
    written into the message as "improve my ID" (user's test, 2026-12-23)."""
    out = _ORDER_BEHIND.sub("", said).strip()
    return out if len(out.split()) > 4 else said
