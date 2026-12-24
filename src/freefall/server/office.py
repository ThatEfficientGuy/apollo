"""Excel by voice: "go to B12", "sort by price", "how much is it in total",
"make a table of my expenses with a total". Plain requests are done directly.
For the others the model picks from the same few actions, and Excel does the
sums, never the model. "Undo" takes a whole request back (host.ps1)."""

from __future__ import annotations

import json
import re
import time

from ..instant import InstantError, Intent
from . import host

_I = re.I
UNDO_S = 600.0

_LEAD = r"(?:(?:okay|ok|so|now|then|and|hey|apollo|please|can you|could you|i want you to|i want to|i'd like to|alors|tu peux|peux[- ]tu|je veux que tu|je veux|maintenant|puis|et)[\s,]+)*"
_END = r"(?:[\s,]+(?:please|now|for me|s'il te pla[iî]t|stp|maintenant))*[\s.!?]*"
_THE = r"(?:(?:the|my|this|that|these|those|all|of|le|la|les|l'|mon|ma|mes|ce|cette|ces|du|des|de) ?)*"
_CELL = r"[a-z]{1,2} ?[1-9]\d{0,5}"
_COLUMN = r"(?:column|colonne)"
_ROW = r"(?:row|line|ligne|rang[ée]e)"
_HERE = rf"(?:{_THE}(?:selection|s[ée]lection|cells?|cellules?|selected (?:cells?|rows?|columns?))|it|this|that|them|these|[çc]a|here|ici)"

_COLOURS = {
    "red": "#FF0000", "rouge": "#FF0000", "green": "#00B050", "vert": "#00B050", "verte": "#00B050", "blue": "#0070C0", "bleu": "#0070C0", "bleue": "#0070C0", "yellow": "#FFFF00", "jaune": "#FFFF00",
    "orange": "#FFC000", "purple": "#7030A0", "violet": "#7030A0", "violette": "#7030A0", "pink": "#FF66CC", "rose": "#FF66CC", "black": "#000000", "noir": "#000000", "noire": "#000000", "white": "#FFFFFF",
    "blanc": "#FFFFFF", "blanche": "#FFFFFF", "grey": "#BFBFBF", "gray": "#BFBFBF", "gris": "#BFBFBF", "grise": "#BFBFBF", "light blue": "#BDD7EE", "bleu clair": "#BDD7EE", "light green": "#C6E0B4", "vert clair": "#C6E0B4",
    "light yellow": "#FFF2CC", "light grey": "#EDEDED", "light gray": "#EDEDED", "dark blue": "#1F3864", "bleu foncé": "#1F3864", "dark green": "#375623", "dark red": "#C00000", "brown": "#833C0B", "marron": "#833C0B",
}  # fmt: skip
_COLOUR = rf"(?P<c>{'|'.join(sorted(_COLOURS, key=len, reverse=True))})"
_KINDS = {
    "euro": r"euros?|€", "dollar": r"dollars?|\$", "pound": r"pounds?|livres?|£", "percent": r"percent(?:ages?)?|per cent|%|pour ?cent(?:ages?)?", "date": r"dates?", "text": r"texte?", "number": r"numbers?|nombres?|two decimals|deux d[ée]cimales",
    "whole": r"whole numbers?|no decimals|without decimals|entiers?|sans d[ée]cimales?",
}  # fmt: skip
_CHARTS = {"pie": r"pie|camembert|secteurs?", "line": r"line|courbes?|lignes?", "bar": r"bar|barres?", "column": r"column|colonnes?|histogram(?:me)?", "scatter": r"scatter|nuage(?: de points)?", "area": r"area|aires?", "doughnut": r"dou?gh?nut|anneau"}
_SUMS = {
    "sum": r"sum|total|add(?:ed)? up|somme", "average": r"average|mean|moyenne", "max": r"max(?:imum)?|biggest|highest|largest|plus (?:grand|haut)e?", "min": r"min(?:imum)?|smallest|lowest|plus (?:petit|bas)(?:se|e)?", "numbers": r"how many numbers",
}  # fmt: skip
_DOWN = re.compile(r"\b(?:descending|decreasing|high(?:est)?(?: to low(?:est)?| first)|big(?:gest)?(?: to small(?:est)?| first)|largest first|most expensive|newest first|latest first|z to a|from z|reverse|d[ée]croissant|plus (?:grand|cher|r[ée]cent)s? (?:d'abord|en premier)|du plus (?:grand|cher|r[ée]cent))\b", _I)


def _plain(text: str) -> str:
    return " ".join(text.replace("’", "'").split())


def _at(cell: str) -> str:
    return re.sub(r"\s+", "", cell).upper()


def number(text: str):
    """What is written in a cell: 25, 12.5, "25%", or the words themselves."""
    t = text.strip().strip("\"“”«»").strip()
    if re.fullmatch(r"-?\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?", t):
        return float(re.sub(r"[ ,]", "", t)) if "." in t else int(re.sub(r"[ ,]", "", t))
    if re.fullmatch(r"-?\d+", t):
        return int(t) if len(t) < 16 and not re.match(r"-?0\d", t) else "'" + t
    if re.fullmatch(r"-?\d+[.,]\d+", t):
        return float(t.replace(",", "."))
    if m := re.fullmatch(r"(-?\d+(?:[.,]\d+)?) ?(?:%|percent|per cent|pour ?cent)", t, _I):
        return m[1].replace(",", ".") + "%"
    return t


_GO = re.compile(rf"^{_LEAD}(?:go to|select|jump to|take me to|va (?:[àa]|en|dans|sur)|s[ée]lectionne[rz]?|click(?: on)?|clique[rz]? (?:sur|en)) {_THE}(?:cells? |cellules? )?(?P<a>{_CELL})(?: ?(?:to|through|until|:|-|[àa]|jusqu'[àa]|and|et) ?(?P<b>{_CELL}))?{_END}$", _I)
_PICK = re.compile(rf"^{_LEAD}(?:go to|select|highlight|s[ée]lectionne[rz]?|va [àa]) {_THE}(?:(?:whole|entire|enti[èe]re?) )?(?:{_COLUMN} (?P<col>[\w' ]{{1,40}}?)|(?P<col2>[\w' ]{{1,40}}?) column|{_ROW} (?P<row>\d+)|(?P<all>table(?:au)?|data|donn[ée]es|everything|tout)){_END}$", _I)
_PUT = re.compile(rf"^{_LEAD}(?:write|put|type|enter|set|[ée]cri[st]|mets|met|entre|tape|saisi[st]) (?P<v>.+?) (?:in|into|to|at|en|dans|[àa]) {_THE}(?:cells? |cellules? )?(?P<a>{_CELL}){_END}$|^{_LEAD}(?:(?:in|en|dans) )?(?:cell |cellule )?(?P<a2>{_CELL}),? (?:write|put|type|enter|is|equals|[ée]cri[st]|mets|met|=) (?P<v2>.+?){_END}$", _I)
_HOW_MUCH = re.compile(rf"^{_LEAD}(?:what(?:'s| is| are)|give me|tell me|calculate|compute|show me|quel(?:le)? est|c'est quoi|donne[- ]moi|calcule) {_THE}(?P<k>{'|'.join(_SUMS.values())})(?: {_THE}(?:values?|numbers?|valeurs?|nombres?))?(?: (?:of|in|for|de|du|dans)? ?(?P<of>.+?))?{_END}$|^{_LEAD}(?:how much is (?:it|this|that)|[çc]a fait combien)(?: (?:in total|all together|altogether|en tout|au total))?{_END}$", _I)
_SORT = re.compile(rf"^{_LEAD}(?:sort|order|arrange|trie[rz]?|classe[rz]?|ordonne[rz]?)(?: {_THE}(?:table(?:au)?|rows?|data|list|it|them|everything|lignes|donn[ée]es|tout|[çc]a|sheet|feuille))? (?:by|on|par|selon) {_THE}(?:{_COLUMN} )?(?P<by>.+?)(?: {_COLUMN})?{_END}$", _I)
_FILTER = re.compile(rf"^{_LEAD}(?:filter|show(?: me)?|keep|filtre[rz]?|affiche[rz]?|montre[- ]moi|garde[rz]?)(?: (?:the |les )?(?:table|rows|lines|lignes|tableau|only|just|seulement|que|uniquement))*(?: (?:where|whose|with|on|by|for|o[ùu]|dont|avec|par|sur))? {_THE}(?:{_COLUMN} )?(?P<by>.+?) (?:(?:is|are|equals?|=|est|sont|vaut) |(?=above|over|more than|greater|bigger|at least|below|under|less than|smaller|plus (?:de|gr)|sup[ée]r|moins|plus pet|inf[ée]r))(?P<op>(?:above|over|more than|greater than|bigger than|at least|below|under|less than|smaller than|plus (?:de|grande? que)|sup[ée]rieure?s? [àa]|moins (?:de|que)|plus petite? que|inf[ée]rieure?s? [àa]|not empty) ?)?(?P<v>.*?){_END}$", _I)
_UNFILTER = re.compile(rf"^{_LEAD}(?:(?:clear|remove|reset|undo|take off|enl[èe]ve|supprime|efface) {_THE}filt(?:er|re)s?|show (?:everything|all(?: the)? rows|all)(?: again)?|(?:r[ée])?affiche tout){_END}$", _I)
_LOOK = re.compile(
    rf"^{_LEAD}(?:make|put|set|turn|format|colou?r|highlight|show|display|write|fill|mets?|rends?|colorie|surligne|affiche|formate)(?: (?P<what>{_HERE}|{_THE}(?:first|top|header|title|premi[èe]re) (?:row|line|ligne)|{_THE}(?:headers?|titles?|en-?t[êe]tes?|titres?)|{_THE}{_COLUMN} [\w' ]{{1,30}}?|{_THE}[\w' ]{{1,30}}? column|{_THE}{_ROW} \d+|{_CELL}(?: ?(?:to|:|[àa]) ?{_CELL})?))?"
    rf" (?:(?:in|as|to|with|into|en|comme|de|avec) )?{_THE}(?P<how>bold|italics?|underlined?|normal|gras|italique|soulign[ée]e?|(?:(?:in|a|with a|on|fond|background|un fond) )*{_COLOUR}(?: background| cells?)?|{'|'.join(_KINDS.values())}|centered|cent(?:er|re|r[ée]e?s?)){_END}$",
    _I,
)
_BOLD = re.compile(rf"^{_LEAD}(?P<how>bold|italics?|underline|center|centre){_END}$", _I)
_CHART = re.compile(rf"^{_LEAD}(?:make|create|draw|add|insert|show|give me|fais|cr[ée]e|dessine|ajoute|ins[èe]re)(?: me| moi|[- ]moi)? (?:an?|the|un|une|le) (?:(?P<k>[\w ]{{2,20}}?) )?(?:chart|graph|diagram|graphique|graphe|diagramme|camembert)(?: (?:en|de|[àa]|in) (?P<k2>[\w ]{{3,20}}?))?(?: (?:of|from|with|for|de|avec|pour) (?P<of>.+?))?{_END}$", _I)
_LINES = re.compile(rf"^{_LEAD}(?P<do>insert|add|put|ajoute|ins[èe]re|delete|remove|supprime|enl[èe]ve|efface) (?:(?P<n>an?|one|two|three|four|five|six|ten|\d+|une?|deux|trois|quatre|cinq|the|this|that|la|cette|ces|these|les) )?(?:(?:empty|blank|new|selected|vide|nouvelle) )*(?P<what>rows?|lines?|columns?|lignes?|colonnes?)(?: (?P<which>[a-z]{{1,2}}|\d{{1,6}}))?(?: (?:vides?))?(?: (?P<side>above|below|before|after|here|on top|under|underneath|left|to the left|right|to the right|au-dessus|en dessous|avant|apr[èe]s|ici|[àa] gauche|[àa] droite)(?: (?:this|it|here|[çc]a|celle-ci))?)?{_END}$", _I)
_SHEET = re.compile(rf"^{_LEAD}(?:(?P<go>go to|open|show|switch to|va (?:[àa]|sur|dans)|ouvre|montre) {_THE}(?:sheet|tab|feuille|onglet)(?: (?:called|named|nomm[ée]e?|appel[ée]e?))? (?P<n>.+?)|(?P<new>add|create|make|new|insert|ajoute|cr[ée]e|nouvelle)(?: (?:an?|une))?(?: (?:new|nouvelle|blank))? (?:sheet|tab|feuille|onglet)(?: (?:called|named|nomm[ée]e?|appel[ée]e?) (?P<n2>.+?))?|(?:rename|call|name|renomme|appelle) {_THE}(?:sheet|tab|feuille|onglet)(?: (?:to|as|en))? (?P<n3>.+?)){_END}$", _I)
_FIT = re.compile(rf"^{_LEAD}(?:(?:auto ?)?fit|adjust|resize|widen|ajuste|adapte|[ée]largis)(?: {_THE}(?:columns?|width|widths|colonnes?|largeurs?|column widths?|everything))*(?: (?:to (?:fit|the text)|au texte))?{_END}$|^{_LEAD}make {_THE}columns? (?:fit|wider|wide enough){_END}$", _I)
_FREEZE = re.compile(rf"^{_LEAD}(?:(?P<un>unfreeze|lib[èe]re)|freeze|lock|pin|fige|bloque) {_THE}(?:(?P<w>first|top|header|premi[èe]re) )?(?P<what>rows?|lines?|headers?|columns?|panes?|lignes?|en-?t[êe]tes?|colonnes?|volets?){_END}$", _I)
_TABLE = re.compile(rf"^{_LEAD}(?:make|turn|format|convert|transforme|mets|fais)(?: {_THE}(?:it|this|that|data|selection|[çc]a|en|donn[ée]es))? (?:(?:into|as|en|a|un|une|real|proper|vrai|nice) )+(?:table|tableau){_END}$", _I)
_FILL = re.compile(rf"^{_LEAD}(?:(?:fill|copy|drag|extend|recopie|[ée]tends|tire|copie) (?:it|this|that|the formula|la formule|[çc]a)? ?(?:down|to the bottom|vers le bas|en bas|jusqu'en bas)){_END}$", _I)
_CLEAR = re.compile(rf"^{_LEAD}(?:clear|empty|erase|delete|remove|efface|vide|supprime) (?:{_HERE}|{_THE}(?:contents?|contenu)(?: (?:of|de) .+)?|(?P<a>{_CELL})(?: ?(?:to|:|[àa]) ?(?P<b>{_CELL}))?){_END}$", _I)
_UNDO = re.compile(rf"^{_LEAD}(?:undo(?: (?:it|that|this))?|(?:take|put) (?:it|that) back|annule(?: [çc]a)?|reviens en arri[èe]re){_END}$", _I)

# What the model may be asked for: words of a sheet, or work to be done in it.
_SHEET_WORDS = re.compile(
    r"\b(?:cells?|rows?|columns?|tables?|sheets?|formulas?|charts?|graphs?|sum|total|average|percent(?:age)?|headers?|budget|expenses|spreadsheet|planning|schedule|calculate|compute|multiply|divide|subtract|add up|duplicates?"
    r"|cellules?|lignes?|colonnes?|tableaux?|feuilles?|formules?|graphiques?|somme|moyenne|pourcentages?|en-?t[êe]tes?|d[ée]penses|calcule[rz]?|multiplie[rz]?|divise[rz]?|doublons?|values?|numbers?|prices?|prix|valeurs?|nombres?)\b|\b[A-Z]{1,2}\d{1,5}\b",
    _I,
)
_NOT_THE_SHEET = re.compile(r"^(?:\W*(?:okay|ok|so|now|apollo|please),? )*(?:open|close|launch|start|quit|play|pause|scroll|search|google|minimi[sz]e|maximi[sz]e|save|print|ouvre|ferme|lance|joue|enregistre|imprime|cherche|remind|rappelle)\b|\b(?:workspace|desktop|window|volume|brightness|youtube|website|browser|discord|steam)\b", _I)


def _kind(words: str, table: dict[str, str], default: str = "") -> str:
    return next((k for k, p in table.items() if re.search(rf"\b(?:{p})(?!\w)|(?<!\w)(?:{p})(?!\w)", words or "", _I)), default)


def _look_of(how: str) -> dict:
    low = how.casefold()
    if m := re.search(rf"\b{_COLOUR}\b", low, _I):
        colour = _COLOURS[m["c"].casefold()]
        return {"fill": colour} if re.search(r"background|cell|fond|highlight", low) else {"color": colour}
    if re.search(r"bold|gras", low):
        return {"bold": True}
    if re.search(r"itali", low):
        return {"italic": True}
    if re.search(r"underl|soulign", low):
        return {"underline": True}
    if re.search(r"cent(?:er|re|r[ée])", low):
        return {"align": "center"}
    if low == "normal":
        return {"bold": False, "italic": False, "underline": False}
    return {"number": k} if (k := _kind(low, _KINDS)) else {}


def match(text: str) -> list[dict] | None:
    """A plain request as actions. Columns may still be called by their title
    ("by": "?price"); `settle` finds their letter."""
    said = _plain(text)
    if m := _GO.match(said):
        return [{"do": "select", "at": _at(m["a"]) + (f":{_at(m['b'])}" if m["b"] else "")}]
    if m := _PUT.match(said):
        value = m["v"] or m["v2"]
        titled = re.fullmatch(r"[\"“«]?(?:total|sum|average|somme|moyenne|(?-i:[A-Z])(?!he\b)\w+ (?:total|average))[\"”»]?", value.strip(), _I)
        if not titled and (re.search(r"\b(?:sum|total|average|formula|somme|moyenne|formule|times|plus|minus|divided|multiplied|fois)\b", value, _I) or re.fullmatch(_HERE, value, _I) or not re.search(r"\d", value) and _look_of(value)):
            return None  # "put the total in B8": the model writes the formula
        return [{"do": "put", "at": _at(m["a"] or m["a2"]), "values": [[number(value)]]}]
    if m := _PICK.match(said):
        if m["all"]:
            return [{"do": "select", "at": "?table"}]
        return [{"do": "select", "at": f"{m['row']}:{m['row']}" if m["row"] else f"?{(m['col'] or m['col2']).strip()}"}]
    if m := _SORT.match(said):
        by = re.sub(r"[\s,]*(?:\(|,|\b(?:in|from|by|de|du|en|par|and|et)\b)?\s*(?:ordre |order )?(?:ascending|croissant|smallest first|a to z|lowest first|low to high|cheapest first|oldest first|first)?$", "", _DOWN.sub("", m["by"]), flags=_I).strip(" ,.")
        by = re.sub(rf"^{_THE}(?:{_COLUMN} )?|,.*$|\s+(?:in|from|en|de|order|ordre|the)$", "", by, flags=_I).strip()
        return [{"do": "sort", "by": f"?{by}", "down": bool(_DOWN.search(said))}] if by else None
    if _UNFILTER.match(said):
        return [{"do": "unfilter"}]
    if (m := _FILTER.match(said)) and len(m["by"].split()) <= 4 and (m["v"] or m["op"]):
        value, op = number(m["v"].strip()), (m["op"] or "").casefold()
        if not op:
            return [{"do": "filter", "by": f"?{m['by']}", "is": value}]
        low = bool(re.search(r"below|under|less|small|moins|petit|inf", op))
        return [{"do": "filter", "by": f"?{m['by']}", "below" if low else "above": value}] if isinstance(value, (int, float)) else None
    if m := _TABLE.match(said):
        return [{"do": "table"}]
    if m := _LOOK.match(said):
        look = _look_of(m["how"])
        if not look:
            return None
        if "color" in look and re.match(rf"^{_LEAD}(?:highlight|fill|colou?r|surligne|colorie)\b", said, _I) and not re.search(r"\btexte?\b", said, _I):
            look = {"fill": look["color"]}
        what = (m["what"] or "selection").strip()
        if re.fullmatch(_HERE, what, _I) or what == "selection":
            at = "selection"
        elif re.search(r"\b(?:first|top|header|headers|titles?|premi[èe]re|en-?t[êe]tes?|titres?)\b", what, _I):
            at = "?heads"
        elif c := re.search(rf"\b{_COLUMN} (.+)$", what, _I) or re.search(r"^(.+?) column$", re.sub(rf"^{_THE}", "", what, flags=_I), _I):
            at = f"?{c[1].strip()}"
        elif r := re.search(rf"\b{_ROW} (\d+)$", what, _I):
            at = f"{r[1]}:{r[1]}"
        elif c := re.fullmatch(rf"({_CELL})(?: ?(?:to|:|[àa]) ?({_CELL}))?", what, _I):
            at = _at(c[1]) + (f":{_at(c[2])}" if c[2] else "")
        else:
            return None
        return [{"do": "format", "at": at, **look}]
    if (m := _BOLD.match(said)) or (m := re.match(rf"^{_LEAD}(?P<how>center|centre|underline|bold|centrer?|souligne[rz]?) {_HERE}{_END}$", said, _I)):
        return [{"do": "format", "at": "selection", **_look_of(m["how"])}]
    if (m := _CHART.match(said)) and not (m["of"] and not re.fullmatch(rf"{_THE}(?:table(?:au)?|data|donn[ée]es|{_HERE})", m["of"], _I)):
        return [{"do": "chart", "kind": _kind(f"{m['k'] or ''} {m['k2'] or ''} {'camembert' if 'camembert' in said.casefold() else ''}", _CHARTS, "column")}]
    if (m := _LINES.match(said)) and (m["n"] or m["which"] or m["what"].endswith("s")):
        column = bool(re.match(r"col", m["what"], _I))
        if m["which"] and column == m["which"].isdigit():
            return None
        at = "selection" if not m["which"] else f"{m['which']}:{m['which']}".upper()
        if re.match(r"delete|remove|supprime|enl|efface", m["do"], _I):
            return [{"do": "remove", "what": "column" if column else "row", "at": at}]
        n = {"two": 2, "deux": 2, "three": 3, "trois": 3, "four": 4, "quatre": 4, "five": 5, "cinq": 5, "six": 6, "ten": 10}.get((m["n"] or "").casefold()) or (int(m["n"]) if (m["n"] or "").isdigit() else 1)
        after = bool(re.search(r"below|after|under|right|dessous|apr|droite", m["side"] or "", _I))
        return [{"do": "insert", "what": "column" if column else "row", "at": at, "count": min(n, 200), "after": after}]
    if (m := _SHEET.match(said)) and not re.search(r"\band\b|\bet\b", m["n2"] or m["n3"] or "", _I):
        name = (m["n"] or m["n2"] or m["n3"] or "").strip(" \"“”")
        return [{"do": "sheet", "how": "go" if m["go"] else "new" if m["new"] else "rename", "name": name[:31]}]
    if _FIT.match(said):
        return [{"do": "fit"}]
    if m := _FREEZE.match(said):
        column = bool(re.match(r"col", m["what"], _I))
        return [{"do": "freeze", "rows": 0 if m["un"] or column else 1, "columns": 1 if column and not m["un"] else 0}]
    if _FILL.match(said):
        return [{"do": "fill", "at": "?down"}]
    if m := _CLEAR.match(said):
        return [{"do": "clear", "at": _at(m["a"]) + (f":{_at(m['b'])}" if m["b"] else "") if m["a"] else "selection"}]
    if (m := _HOW_MUCH.match(said)) and not re.search(r"\b(?:where|when|if|with|for each|per|o[ùu]|par)\b", m["of"] or "", _I):
        of = re.sub(rf"^{_THE}|(?: {_COLUMN})$", "", m["of"] or "", flags=_I).strip()
        of = re.sub(rf"^{_COLUMN} ", "", of, flags=_I)
        return [{"do": "sums", "what": _kind(m["k"] or "total", _SUMS, "sum"), "at": f"?{of}" if of and not re.fullmatch(_HERE, m["of"], _I) else "selection"}]
    return None


_at_undo = 0.0


def read(session, text: str) -> Intent | None:
    """Excel is in front and this is for it."""
    if str(session.front_app() or "").casefold() not in ("excel", "microsoft excel") or getattr(session, "platform", None) != "windows":
        return None
    if _UNDO.match(_plain(text)) and time.monotonic() - _at_undo < UNDO_S:
        return Intent("office", keys=("undo",))
    if (ops := match(text)) is not None:
        return Intent("office", text=text, keys=("do", json.dumps(ops)))
    if _SHEET_WORDS.search(text) and not _NOT_THE_SHEET.search(_plain(text)):
        return Intent("office", text=text, keys=("plan",))
    return None


# ------------------------------------------------------------ from words to cells


def _column(name: str, look: dict) -> str:
    """The letter of the column called `name`."""
    from . import sight

    said = name.strip().strip("\"“”")
    heads = [h for h in look.get("heads") or [] if str(h.get("name") or "").strip()]
    if heads:
        ranked = sorted(((sight.likeness(said, str(h["name"])), h["column"]) for h in heads), key=lambda r: -r[0])
        if ranked[0][0] >= 0.72:
            return ranked[0][1]
        singular = re.sub(r"s$", "", said.casefold())
        if len(near := [h["column"] for h in heads if len(singular) > 2 and singular in str(h["name"]).casefold()]) == 1:
            return near[0]
    if re.fullmatch(r"[a-z]{1,2}", said, _I):
        return said.upper()
    names = ", ".join(f"“{h['name']}”" for h in heads[:8])
    raise InstantError(f"I see no column called “{said}”." + (f" There are {names}." if names else " The first row of the table holds no titles."))


def _corners(area: str) -> tuple[str, int, str, int] | None:
    m = re.fullmatch(r"([A-Z]+)(\d+)(?::([A-Z]+)(\d+))?", area or "")
    return (m[1], int(m[2]), m[3] or m[1], int(m[4] or m[2])) if m else None


def settle(ops: list[dict], look: dict) -> list[dict]:
    """The places that were named become addresses."""
    region = _corners(str(look.get("region") or ""))
    out = []
    for op in ops:
        op = dict(op)
        if str(op.get("by") or "").startswith("?"):
            op["by"] = _column(op["by"][1:], look)
        at = str(op.get("at") or "")
        if at == "?table":
            op["at"] = look.get("region")
        elif at == "?heads" and region:
            op["at"] = f"{region[0]}{region[1]}:{region[2]}{region[1]}"
        elif at == "?down" and region:
            cell = _corners(str(look.get("selected") or look.get("cell") or ""))
            if cell is None or region[3] <= cell[3]:
                raise InstantError("There is nothing beside it that shows how far down it should go.")
            op["at"], op["to"] = look["selected"], f"{cell[0]}{cell[1]}:{cell[2]}{region[3]}"
        elif at.startswith("?"):
            letter = _column(at[1:], look)
            inside = region and op["do"] in ("sums", "format") and region[3] > region[1]
            op["at"] = f"{letter}{region[1] + (op['do'] == 'sums')}:{letter}{region[3]}" if inside else f"{letter}:{letter}"
        if op["do"] == "sums" and op.get("at") == "selection" and _corners(str(look.get("selected") or "")) and ":" not in str(look.get("selected")) and region and region[3] > region[1]:
            # One cell is selected: its whole column is meant.
            op["at"] = f"{_corners(look['cell'])[0]}{region[1] + 1}:{_corners(look['cell'])[0]}{region[3]}"
        if op["do"] == "insert" and op.pop("after", False):
            op["at"] = _next_to(str(look.get("selected") if op["at"] == "selection" else op["at"]), op["what"] == "column")
        out.append(op)
    return out


def _next_to(area: str, column: bool) -> str:
    ends = re.findall(r"([A-Z]*)(\d*)", area.split(":")[-1])[0]
    if column:
        n = 0
        for c in ends[0] or "A":
            n = n * 26 + ord(c) - 64
        n, letters = n + 1, ""
        while n:
            n, r = divmod(n - 1, 26)
            letters = chr(65 + r) + letters
        return f"{letters}:{letters}"
    row = int(ends[1] or 1) + 1
    return f"{row}:{row}"


_AREA = re.compile(r"\$?[A-Z]{0,3}\$?\d{0,7}(?::\$?[A-Z]{0,3}\$?\d{0,7})?")
# Formulas that reach out of the sheet.
_REACHES_OUT = re.compile(r"\|.*!|\b(?:WEBSERVICE|CALL|REGISTER(?:\.ID)?|EXEC|RTD|HYPERLINK|IMAGE|FILTERXML|INDIRECT\.EXT)\s*\(|\[[^\]]+\.xls|https?:|\\\\", _I)
_FIELDS = {
    "select": {"at"}, "put": {"at", "values"}, "fill": {"at", "to"}, "clear": {"at"}, "format": {"at", "bold", "italic", "underline", "size", "font", "color", "fill", "number", "align", "wrap"}, "fit": {"at"}, "border": {"at"},
    "sort": {"at", "by", "down", "heads"}, "filter": {"at", "by", "is", "has", "above", "below"}, "unfilter": set(), "insert": {"what", "at", "count"}, "remove": {"what", "at"}, "chart": {"at", "kind", "title"}, "table": {"at"},
    "sheet": {"how", "name"}, "freeze": {"rows", "columns"},
}  # fmt: skip


def checked(op: dict) -> dict:
    """One action, with nothing in it that host.ps1 does not expect. The model
    wrote it, so everything is looked at."""
    do = op.get("do")
    if do not in _FIELDS:
        raise ValueError(f"no action {do!r}")
    out = {"do": do, **{k: v for k, v in op.items() if k in _FIELDS[do] and v is not None}}
    for key in ("at", "to"):
        if key in out:
            area = str(out[key]).split("!")[-1].replace("$", "").upper().strip()
            if area.casefold() == "selection":
                area = "selection"
            elif not area or not _AREA.fullmatch(area):
                raise ValueError(f"{key} {out[key]!r} is no cell")
            elif do == "sums" or re.fullmatch(r"[A-Z]+|\d+", area):
                area = area if re.search(r"[A-Z]\d|:", area) else f"{area}:{area}"
            out[key] = area
    if do in ("put", "clear", "fill", "format", "insert", "remove") and "at" not in out:
        out["at"] = "selection"
    if "by" in out and not re.fullmatch(r"[A-Z]{1,3}", str(out["by"]).upper()):
        raise ValueError(f"by {out['by']!r} is no column letter")
    if "by" in out:
        out["by"] = str(out["by"]).upper()
    if do == "put":
        rows = out.get("values", op.get("value"))
        rows = rows if isinstance(rows, list) else [[rows]]
        rows = [r if isinstance(r, list) else [r] for r in rows]
        if not rows or sum(map(len, rows)) > 4000:
            raise ValueError("too many cells")
        for row in rows:
            for v in row:
                if isinstance(v, str) and (len(v) > 8000 or v.lstrip("'").startswith(("=", "+", "-", "@")) and _REACHES_OUT.search(v)):
                    raise ValueError("a formula that reaches out of the sheet")
                if not isinstance(v, (str, int, float, bool, type(None))):
                    raise ValueError("a cell holds one value")
        out["values"] = rows
    for key in ("color", "fill"):
        if key in out:
            colour = _COLOURS.get(str(out[key]).casefold(), str(out[key]))
            if key == "fill" and colour.casefold() == "none":
                out[key] = "none"
            elif not re.fullmatch(r"#?[0-9A-Fa-f]{6}", colour):
                out.pop(key)
            else:
                out[key] = colour
    if "number" in out and out["number"] not in _KINDS and out["number"] not in ("time", "general"):
        out.pop("number")
    if "align" in out and out["align"] not in ("left", "center", "right"):
        out.pop("align")
    if do == "chart":
        out["kind"] = out.get("kind") if out.get("kind") in _CHARTS else "column"
    if do in ("insert", "remove") and out.get("what") not in ("row", "column"):
        out["what"] = "column" if re.match(r"col", str(out.get("what")), _I) else "row"
    if do == "insert":
        out["count"] = max(1, min(200, int(out.get("count") or 1)))
    if do == "sheet" and (out.get("how") not in ("new", "go", "rename") or re.search(r"[\[\]:*?/\\]", str(out.get("name") or "")) or out.get("how") != "new" and not out.get("name")):
        raise ValueError("no such sheet")
    if do in ("filter", "sort") and "by" not in out:
        raise ValueError(f"{do} by which column?")
    return out


def _num(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 1e15 else f"{v:.4g}"


def told(op: dict, look: dict) -> str:
    """What was done, in a few words."""
    names = {h["column"]: h["name"] for h in look.get("heads") or [] if h.get("name")}
    do, at = op["do"], op.get("at", "")
    if do == "select":
        return f"{at} is selected."
    if do == "put":
        rows = op["values"]
        if len(rows) == 1 and len(rows[0]) == 1:
            return f"{at.split(':')[0]} is {str(rows[0][0]).lstrip(chr(39))} now."
        return f"{len(rows)} rows from {at.split(':')[0]}."
    if do == "sort":
        return f"Sorted by {names.get(op['by'], op['by'])}{', the biggest first' if op.get('down') else ''}."
    if do == "filter":
        what = f"above {op['above']}" if "above" in op else f"below {op['below']}" if "below" in op else f"with “{op['has']}”" if "has" in op else f"“{op.get('is')}”"
        return f"Only {names.get(op['by'], op['by'])} {what} is shown."
    if do in ("insert", "remove"):
        n = op.get("count", 1)
        return f"{n} {op['what']}{'s' * (n > 1)} added." if do == "insert" else f"The {op['what']} is gone."
    if do == "sheet":
        return {"new": f"A new sheet{' “' + op['name'] + '”' if op.get('name') else ''}.", "go": f"This is “{op.get('name')}”.", "rename": f"The sheet is called “{op.get('name')}” now."}[op["how"]]
    return {"unfilter": "Everything is shown again.", "chart": f"The {op.get('kind')} chart is there.", "table": "It's a table now.", "fit": "The columns fit.", "fill": "Filled down.", "clear": "Emptied.", "border": "It has borders.", "format": "Done.", "freeze": "It stays in place when you scroll." if op.get("rows") or op.get("columns") else "Nothing is frozen now."}[do]


# --------------------------------------------------------------- the model plans

PLANNER = """You work in the Excel sheet that is open. Turn the user's request into actions, one JSON object a line, nothing else.
{"do":"put","at":"A1","values":[["Item","Price"],["Rent",800],["Total","=SUM(B2:B2)"]]}   write cells, from "at" to the right and down. Formulas are in English and begin with "=".
{"do":"fill","at":"D2","to":"D2:D9"}   copy a formula down
{"do":"format","at":"A1:D1","bold":true,"fill":"#BDD7EE","color":"#000000","number":"euro","align":"center"}   only what is wanted; number: euro, dollar, pound, percent, date, number, whole, text
{"do":"sort","by":"B","down":true}   {"do":"filter","by":"A","is":"Paris"} or "has", "above", "below"   {"do":"unfilter"}
{"do":"insert","what":"row","at":"5:5","count":1}   {"do":"remove","what":"column","at":"C:C"}   {"do":"clear","at":"A1:B2"}
{"do":"chart","kind":"pie","at":"A1:B6","title":"Expenses"}   kind: column, bar, line, pie, area, scatter
{"do":"table","at":"A1:C9"}   {"do":"fit"}   {"do":"border","at":"A1:C9"}   {"do":"freeze","rows":1}   {"do":"sheet","how":"new","name":"Budget"}
{"do":"tell","formula":"=MAX(B2:B9)","say":"The highest price is {}."}   answer a question: Excel works it out, {} is the result
Rules:
- Never work out a number yourself: write a formula.
- Keep what is there. New things go into empty cells, beside or below the table, unless the user wants a cell changed.
- Titles in the first row, bold. No example numbers for facts the user did not give: leave those cells empty.
- As few actions as possible. If the request is not for a sheet, answer {"do":"no"}."""


def _seen(look: dict) -> str:
    rows = look.get("rows") or []
    region = _corners(str(look.get("region") or ""))
    first = region[1] if region else 1
    listed = "\n".join(f"row {first + i}: " + " | ".join(str(c) for c in row) for i, row in enumerate(rows))
    heads = ", ".join(f"{h['column']} “{h['name']}”" for h in look.get("heads") or [] if h.get("name"))
    empty = not any(str(c).strip() for row in rows for c in row)
    return f"Sheet “{look.get('sheet')}” (all sheets: {', '.join(look.get('sheets') or [])}). Selected: {look.get('selected') or look.get('cell')}, which holds “{look.get('formula') or ''}”.\n" + ("The sheet is empty." if empty else f"The table is {look.get('region')}, used cells {look.get('used')}. Columns: {heads}.\n{listed}")


def actions(reply: str) -> list[dict]:
    """The JSON objects of an answer, one a line or in a list."""
    text = re.sub(r"```\w*", "", reply or "")
    out, decoder, i = [], json.JSONDecoder(), 0
    while (i := text.find("{", i)) >= 0:
        try:
            found, end = decoder.raw_decode(text, i)
        except ValueError:
            i += 1
            continue
        if isinstance(found, dict) and "do" in found:
            out.append(found)
        i = end
    return out[:40]


_UNLICENSED = re.compile(r"unlicen[sc]ed|sans licence|licen[cs]e.{0,60}expir", _I)
_EXPIRED = "The licence of your Office has run out, so Excel only shows files and lets nobody change them. Renew it, then I can do that."

_WHY = {
    "not_open": "Excel is not open.", "no_document": "No workbook is open in Excel.", "busy": "Excel is busy: a cell is being typed in, or a window of it waits for an answer.", "no_cells": "No cells are selected.", "nothing": "There is nothing to take back.",
}  # fmt: skip


def _why(exc: Exception) -> InstantError:
    text = str(exc)
    if text in _WHY:
        return InstantError(_WHY[text])
    if _UNLICENSED.search(text):
        return InstantError(_EXPIRED)
    if re.search(r"0x800AC472|0x80010001|rejected|call was", text, _I):
        return InstantError(_WHY["busy"])
    if re.search(r"protected|prot[ée]g", text, _I):
        return InstantError("This sheet is protected, Excel does not let me change it.")
    return InstantError(f"Excel did not do it: {text.split(': ', 1)[-1][:140]}")


async def _do(ops: list[dict]) -> dict:
    global _at_undo
    try:
        done = await host.ask("excel.do", most=25.0, ops=ops)
    except host.Refused as exc:
        raise _why(exc) from exc
    if any(o["do"] != "select" for o in ops):
        _at_undo = time.monotonic()
    return done


async def run(session, b, intent: Intent) -> str | None:
    from . import rewrite
    from . import windows_tasks as tasks

    global _at_undo
    tasks.check(session)
    how, *more = intent.keys
    try:
        if how == "undo":
            left = await host.ask("office.undo")
            _at_undo = time.monotonic() if left else 0.0
            return "Taken back."
        look = await host.ask("excel.look")
    except host.Refused as exc:
        raise _why(exc) from exc
    if how == "do":
        ops = settle(json.loads(more[0]), look)
        if ops[0]["do"] == "sums":
            return await _sums(ops[0], look)
        if _UNLICENSED.search(str(look.get("title") or "")):
            raise InstantError(_EXPIRED)
        ops = [checked(o) for o in ops]
        await _do(ops)
        return " ".join(told(o, look) for o in ops)
    request, note = f"{_seen(look)}\n\nRequest: {intent.text}", ""
    for _ in range(2):
        reply = await rewrite._ask(session, PLANNER, request + note, 1600)
        try:
            found = actions(reply or "")
            if not found:
                raise ValueError("there was no action")
            if any(o["do"] == "no" for o in found):
                return None  # not for the sheet: the others have a go
            tells = [o for o in found if o["do"] == "tell"]
            ops = [checked(o) for o in found if o["do"] != "tell"]
        except (ValueError, TypeError) as exc:
            note = f"\n\nYour last answer could not be used: {exc}. Answer again, only the JSON lines."
            continue
        said = []
        if ops and _UNLICENSED.search(str(look.get("title") or "")):
            raise InstantError(_EXPIRED)
        if ops:
            done = await _do(ops)
            bad = done.get("bad") or []
            if bad and not note:
                await host.ask("office.undo")
                note = f"\n\nYour last answer gave errors in these cells: {', '.join(bad[:6])}. Answer again with formulas that work."
                continue
            said = [told(o, look) for o in ops if o["do"] not in ("fit", "format", "border")] or ["Done."]
            if bad:
                said.append(f"But there is an error in {bad[0]}.")
        for t in tells[:3]:
            said.append(await _tell(t))
        return " ".join(said[:4]) + (" Say “undo” to take it back." if ops else "")
    raise InstantError("I did not find a way to do that in this sheet. Say it in smaller steps.")


async def _sums(op: dict, look: dict) -> str:
    try:
        got = await host.ask("excel.sums", at=op["at"])
    except host.Refused as exc:
        raise _why(exc) from exc
    if not got.get("numbers"):
        return f"There are no numbers in {got.get('at')}."
    word = {"sum": "The total", "average": "The average", "max": "The biggest", "min": "The smallest", "numbers": "There are"}[op["what"]]
    column = _corners(str(got["at"]).split(":")[0])
    name = next((h["name"] for h in look.get("heads") or [] if column and h["column"] == column[0] and h.get("name")), "")
    of = f" of {name}" if name else f" of {got['at']}"
    return f"{word}{of} is {_num(got[op['what']])}." if op["what"] != "numbers" else f"There are {got['numbers']} numbers."


async def _tell(op: dict) -> str:
    formula, say = str(op.get("formula") or ""), str(op.get("say") or "{}")
    if not formula.startswith("=") or _REACHES_OUT.search(formula) or len(formula) > 1000:
        return ""
    try:
        got = await host.ask("excel.value", formula=formula)
    except host.Refused as exc:
        raise _why(exc) from exc
    value = got.get("value")
    if got.get("error") or value is None:
        return "I could not work that out from this sheet."
    value = _num(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)
    return say.replace("{}", value)[:400] if "{}" in say else f"{say[:300]} {value}"
