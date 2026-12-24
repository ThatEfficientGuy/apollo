"""The YouTube video in front, by voice: its speed, any time in it, subtitles,
quality, chapters, autoplay, repeat, its comments and channel, and what it is
("how long is left", "who made this"). YouTube names its buttons and says the
time and the state in those names, so what is said afterwards is what is true.
Its own keys do most of it: nothing has to be found on the screen."""

from __future__ import annotations

import asyncio
import re
import sys
import time

from ..instant import InstantError, Intent, is_browser
from . import pc

_I = re.I
OPEN_S = 25.0  # the menu of the wheel, opened by Apollo, is taken to be open for so long
_LEAD = r"(?:(?:okay|ok|so|now|hey|apollo|please|can you|could you|i want you to|i want to|i'd like to|let's|just|and|then|alright|bon|alors|tu peux|peux[- ]tu|je veux que tu|je veux)[\s,]+)*"
_END = r"(?:[\s,]+(?:please|now|for me|on you ?tube|in the video|s'il te pla[iî]t|stp|maintenant|sur you ?tube|dans la vid[ée]o))*[\s.!?]*"
_V = r"(?:(?:the|this|that|my|la|cette|le) )?(?:you ?tube )?(?:video|vid[ée]o|clip|film|movie|playback|lecture)"
_IT = rf"(?:it|this|that|[çc]a|la|{_V})"
_WORDS = {
    **pc._NUMBERS, "one and a half": 1.5, "a half": 0.5, "half": 0.5, "one and a quarter": 1.25, "three quarters": 0.75, "one point five": 1.5, "one point two five": 1.25, "one point seven five": 1.75, "zero point five": 0.5, "zero point seven five": 0.75,
    "point five": 0.5, "point seven five": 0.75, "un et demi": 1.5, "un virgule cinq": 1.5, "un point cinq": 1.5, "zéro virgule cinq": 0.5, "one point two": 1.25, "one twenty five": 1.25,
}  # fmt: skip
_N = r"(?:\d+(?:[.,]\d+)?|" + "|".join(sorted((re.escape(w) for w in _WORDS if w not in ("a", "an", "un", "une")), key=len, reverse=True)) + ")"


def number(word: str | None) -> float | None:
    if not word:
        return None
    word = word.casefold().strip()
    if word in _WORDS:
        return float(_WORDS[word])
    try:
        return float(word.replace(",", "."))
    except ValueError:
        return None


# ------------------------------------------------------------ what was said

_SPEED = re.compile(
    rf"(?:(?:play|watch|set|put|make|run|turn|change|mets?|passe[rz]?|joue[rz]?|lis|regarde[rz]?)(?: {_IT})?(?: (?:the |its |la )?(?:playback )?(?:speed|vitesse)(?: of (?:it|the video)|de (?:la )?(?:vid[ée]o|lecture))?)?(?: (?:at|to|in|on|[àa]|en|sur))?(?: (?:the |a |une |la )?(?:playback )?(?:speed|vitesse)(?: of| de)?)? )?"
    rf"(?:(?:go |put it )?back to (?:the )?)?(?:(?:set|put|change|turn|r[èe]gle|mets) (?:the |its |la )?(?:playback )?(?:speed|vitesse) (?:to|at|on|[àa]|sur) (?P<n5>{_N})|(?:set|put|change|turn|bring|remets|mets) (?:the |its |la )?(?:playback )?(?:speed|vitesse) (?:back )?(?:to|[àa]) (?P<w2b>normale?)|(?:play|watch|run)(?: {_IT})? at (?P<n6>\d[.,]\d+|one point \w+(?: five)?|one and a half)|(?:vitesse|speed) (?P<w2>normale?|double|half)|(?P<w>normal|regular|original|double|triple|half|twice|normale)(?: the| la)?(?: (?:normal|usual))? ?(?:speed|vitesse)(?: normale)?|(?:speed|vitesse|x)(?: (?:of|to|de|[àa]))? ?(?P<n>{_N})(?: ?x| times)?|x ?(?P<n2>{_N})|(?P<n3>{_N}) ?(?:x|times|fois)(?: (?:the )?(?:normal )?(?:speed|faster|plus vite))?|(?P<n4>{_N}) (?:speed|vitesse))",
    _I,
)
_FASTER = re.compile(
    rf"(?:(?:play|make|run|speed|go|mets?|joue[rz]?) )?(?:{_IT} )?(?:go |play )?(?:up )?(?P<much>(?:a (?:little )?bit|a little|slightly|much|a lot|way|even|un peu|beaucoup|encore) )?(?:faster|quicker|plus vite|plus rapide)(?: again| still)?|speed (?:{_IT} )?up(?: {_IT})?(?P<much2> (?:a (?:little )?bit|a lot))?|acc[ée]l[èe]re[rz]?(?: {_IT})?(?: un peu)?|(?:increase|raise|augmente) (?:the |la )?(?:playback )?(?:speed|vitesse)",
    _I,
)
_SLOWER = re.compile(
    rf"(?:(?:play|make|run|go|mets?|joue[rz]?) )?(?:{_IT} )?(?:go |play )?(?P<much>(?:a (?:little )?bit|a little|slightly|much|a lot|way|even|un peu|beaucoup|encore) )?(?:slower|moins vite|plus lentement|plus lente?)(?: again| still)?|slow (?:{_IT} )?down(?: {_IT})?(?P<much2> (?:a (?:little )?bit|a lot))?|ralenti[srt]*(?: {_IT})?(?: un peu)?|(?:decrease|lower|reduce|diminue|r[ée]duis) (?:the |la )?(?:playback )?(?:speed|vitesse)|(?:it|he|she|they|{_V})(?:'s|'re| is| are)? (?:going |goes |go |talking |speaking |talks? |speaks? )?(?:way )?too (?:fast|quick(?:ly)?)|(?:[çc]a|il|elle) (?:va|parle) trop vite",
    _I,
)
_GO = r"(?:go|skip|jump|move|fast[- ]?forward|rewind|seek|take me|start(?: (?:it|the video))?(?: again)?|play(?: (?:it|the video))?|put (?:it|the video)|bring (?:it|me)|va|vas|avance|saute|mets?(?:[- ]moi)?|passe|aller?|commence|reviens|retourne|reprends|recule)"
_CLOCK = re.compile(
    rf"(?:{_GO}(?: {_IT})?(?: back| ahead| forward)? (?:directly |straight )?(?:to|at|from|until|[àa]|jusqu'[àa]|au|depuis) (?:the |la |le )?(?:minute |time |timestamp |time code )?|(?:minute|timestamp) )"
    rf"(?:(?P<h>\d{{1,2}}):(?P<hm>\d{{2}}):(?P<hs>\d{{2}})|(?P<cm>\d{{1,3}})[:.](?P<cs>\d{{2}})|(?:(?P<th>{_N}) ?(?:h|hours?|heures?)(?: and| et)?,? ?)?(?:(?P<tm>{_N}) ?(?:m|min|minutes?|minuttes?)(?: and| et)?,? ?)?(?:(?P<ts>{_N}) ?(?:s|sec|seconds?|secondes?)?)?)(?: (?:mark|minute mark|in|minutes? in))?",
    _I,
)
_PART = re.compile(
    rf"(?:{_GO}(?: {_IT})?(?: back)? (?:to |at |from |[àa] |au |de |du |depuis )(?:the |la |le )?)?(?:(?P<p>\d{{1,3}}) ?(?:%|percent|pour ?cent)(?: of {_V}| in)?|(?P<mid>(?:the |la )?(?:middle|half ?way(?: point)?|half of(?= )|moiti[ée]|milieu)(?: (?:of|de|du) {_V})?)|(?P<end>(?:the |la )?(?:very )?(?:end|fin)(?: (?:of|de|du) {_V}))|(?P<beg>(?:the |le )?(?:very )?(?:beginning|start|d[ée]but)(?: (?:of|de|du) {_V})))|(?P<again>(?:re-?start|replay|start over|recommence[rz]?|relance[rz]?|remets) {_V}(?: (?:from|to|au|depuis le) (?:the )?(?:beginning|start|d[ée]but))?|(?:play|start|watch) {_IT} (?:again )?from the (?:beginning|start)|start {_IT} (?:over|again)|(?:start over|from the (?:beginning|start|top)|depuis le d[ée]but|recommence du d[ée]but))",
    _I,
)
_BY = re.compile(
    rf"(?:(?P<back>(?:go |jump |skip |move )?(?:back|backwards?)|rewind|recule[rz]?|reviens(?: en arri[èe]re)?|retourne en arri[èe]re)|(?P<on>(?:skip|jump|go|move)(?: (?:forwards?|ahead|on))?|fast[- ]?forward|forward|avance[rz]?|saute[rz]?))(?: {_IT})?(?: by| of| de)? (?P<n>{_N}|a few|a couple of|a|an|une?|quelques|half a) ?(?P<u>s|sec(?:ond)?s?|secondes?|min(?:ute)?s?|hours?|heures?)(?P<way>(?: (?:forwards?|ahead|further|back|backwards?|en avant|en arri[èe]re|plus loin))?)",
    _I,
)
_CAPTIONS = re.compile(
    r"(?:(?P<on>turn on|put on|switch on|show|enable|activate|add|start|i want|i need|mets?|active[rz]?|affiche[rz]?|ajoute[rz]?)|(?P<off>turn off|take off|switch off|hide|disable|remove|stop|no(?: more)?|enl[èe]ve[rz]?|d[ée]sactive[rz]?|retire[rz]?|cache[rz]?|coupe[rz]?))?(?: me)? ?(?:the |any |some |les |des |mes )?(?:subtitles?|captions?|closed captions|sub ?titles?|cc|sous[- ]titres?)(?P<way> (?:on|off))?(?: (?:in|to|en) (?P<lang>[^\W\d_]+))?"
    r"|(?:turn|put|switch) (?:the )?(?:subtitles?|captions?|sub ?titles?)(?P<way2> (?:on|off))",
    _I,
)
_QUALITY = re.compile(
    rf"(?:(?:set|change|put|switch|make|play|turn|watch|mets?|passe[rz]?|r[èe]gle)(?: {_IT})?(?: (?:the |la )?(?:video |picture |image )?(?:quality|resolution|qualit[ée]|r[ée]solution))?(?: (?:to|at|in|on|en|[àa]|sur))? )?(?:the |la )?"
    r"(?:quality |qualit[ée] )?(?:(?P<p>4320|2160|1440|1080|720|480|360|240|144) ?p?(?: ?hd)?(?: quality)?|(?P<k>[248] ?k|full ?hd|hd|auto(?:matic)?|automatique)(?: quality| qualit[ée])?|(?P<best>best|highest|maximum|max|meilleure?|haute)(?: possible)?(?: (?:quality|resolution|qualit[ée]|r[ée]solution))|(?P<low>lowest|worst|minimum|plus basse|low|lower|basse)(?: (?:quality|resolution|qualit[ée]|r[ée]solution))|(?P<best2>(?:(?:i want|give me|je veux) )?(?:a )?(?:better|higher) (?:quality|resolution)|(?:une )?meilleure (?:qualit[ée]|r[ée]solution)))|(?P<up>(?:the )?(?:video|quality|image|it)(?: is|'s) (?:too )?(?:blurry|bad|pixelated|low)|(?:make|get) (?:it|the video) (?:sharper|clearer|less blurry)|(?:increase|improve|raise|better) (?:the )?(?:video )?quality|(?:la vid[ée]o|c'est|l'image est) (?:est )?flou[e]?|am[ée]liore la qualit[ée])",
    _I,
)
_CHAPTER = re.compile(r"(?:go to |skip to |jump to |skip |va au |passe au )?(?:the |this |le )?(?:(?P<next>next|following|this)|(?P<back>previous|last)) (?:chapter|section|part)|(?:va au |passe au )?(?:le )?chapitre (?P<fr>suivant|pr[ée]c[ée]dent)|(?:skip|next) chapter", _I)
_AUTOPLAY = re.compile(r"(?:(?P<off>turn off|stop|disable|no(?: more)?|d[ée]sactive[rz]?|enl[èe]ve[rz]?)|(?P<on>turn on|enable|active[rz]?|mets?))? ?(?:the |la |l')?(?:auto ?play|lecture automatique)(?P<way> (?:on|off))?", _I)
_LOOP = re.compile(rf"(?:loop|repeat) {_IT}|(?:play|put) {_IT} (?:on|in) (?:a )?(?:loop|repeat)|mets {_IT} en boucle|(?P<off>stop (?:looping|repeating)(?: {_IT})?|(?:turn off|stop) (?:the )?loop)", _I)
_COMMENTS = re.compile(rf"(?:(?:show|open|see|read|go to|scroll(?: down)? to|take me to|let me see|montre|affiche|ouvre|va aux|va voir|lis)(?:[- ]moi| me)? ?)(?:the |les |down to the )?(?:comments?|comment section|commentaires)(?: (?:section|of {_V}|below))?", _I)
_BACK_UP = re.compile(rf"(?:go |scroll |take me |get )?(?:back )?(?:up )?to {_V}|(?:show|see) {_V} again|(?:retourne|remonte|reviens) (?:[àa] |sur )?{_V}", _I)
_ABOUT = re.compile(rf"(?:show|open|read|expand|see|montre|ouvre|affiche|lis)(?: me)? (?:the |la )?(?:full |whole )?description(?: (?:of|de) {_V})?", _I)
_CHANNEL = re.compile(r"(?:go to|open|show(?: me)?|see|visit|take me to|va sur|ouvre|montre(?:-moi)?) (?:the |this |his |her |their |la |cette |sa )?(?:channel|cha[iî]ne)(?: (?:of|de) (?:this|the|cette) (?:video|vid[ée]o))?|(?:show me |see )?more (?:videos |stuff )?(?:from|by) (?:this|the same|him|her|them)(?: (?:channel|guy|person|creator|youtuber))?", _I)
_ASKS = (
    ("title", rf"what(?:'s| is) (?:this|the (?:name|title) of (?:this|the)|the) (?:video|vid[ée]o)(?: called)?|what video is this|what(?:'s| is) (?:the )?(?:title|name)(?: of {_V})?|what am i watching|what(?:'s| is) playing(?: (?:here|now|right now))?|(?:c'est|quelle est|quel est) (?:quoi )?(?:cette vid[ée]o|le (?:titre|nom)(?: de la vid[ée]o)?)|what(?:'s| is) (?:playing|on)"),
    ("channel", rf"who (?:made|uploaded|posted|did) {_IT}|who(?:'s| is) (?:this (?:guy|youtuber|creator)|the (?:channel|creator|youtuber))|(?:what|which) channel (?:is (?:this|it)|am i watching)|whose (?:video|channel) is (?:this|it)|(?:c'est|qui a fait) (?:qui|quelle cha[iî]ne|cette vid[ée]o)|c'est la vid[ée]o de qui"),
    ("left", rf"how (?:much|long)(?: time)? (?:is |do i have )?(?:left|remaining|until (?:the end|it ends|it's over))(?: (?:in|on|of) {_V})?|when does (?:{_IT}) end|how much (?:longer|more)(?: is there)?|(?:il |[çc]a )?(?:reste|dure encore) combien(?: de temps)?|combien (?:de temps )?(?:il )?reste(?:-t-il)?"),
    ("long", rf"how long is {_IT}|what(?:'s| is) the (?:length|duration)(?: of {_V})?|combien (?:de temps )?dure (?:la|cette) vid[ée]o|quelle est la dur[ée]e(?: de la vid[ée]o)?"),
    ("where", rf"where (?:am i|are we) (?:in|at in) {_V}|what (?:time|minute|second) (?:is (?:{_V}) at|am i at|are we at)|(?:o[ùu] (?:en )?(?:suis-je|on est|j'en suis)|on est [àa] combien) ?(?:dans la vid[ée]o)?"),
    ("views", rf"how many (?:views|people (?:watched|saw|have (?:seen|watched)))(?: (?:does |has |is )?(?:{_IT})(?: (?:have|has|got|gotten))?)?|combien de (?:vues|gens ont vu)(?: .{{0,20}})?|how popular is {_IT}"),
    ("likes", rf"how many (?:likes|people (?:liked|like))(?: (?:does |has |is )?(?:{_IT})(?: (?:have|has|got))?)?|combien de (?:likes|pouces|j'aime)(?: .{{0,20}})?"),
    ("subscribers", r"how many (?:subscribers|subs|followers)(?: (?:does |has |do )?.{1,24}? (?:have|has|got))?|combien d'abonn[ée]s(?: .{0,24})?"),
    ("date", rf"when (?:was|is|did) {_IT} (?:posted|uploaded|published|made|released|from|come out)|how old is {_IT}|(?:elle|[çc]a) date de quand|(?:quand|quel jour) (?:est[- ]ce que )?(?:la|cette) vid[ée]o (?:est sortie|a [ée]t[ée] (?:post[ée]e|publi[ée]e|mise en ligne))"),
)  # fmt: skip
_PAGES = (
    ("feed/subscriptions", "your subscriptions", r"(?:my |the |mes )?(?:subscriptions?(?: feed| page| videos)?|abonnements)|(?:the )?(?:new|latest|newest) videos (?:from|of) (?:my subscriptions|people i follow|the channels i follow)|les nouvelles vid[ée]os de mes abonnements"),
    ("playlist?list=WL", "your Watch later list", r"(?:my |the |ma )?watch(?:[- ]it)? later(?: list| playlist| videos)?|(?:my |the )?(?:videos )?(?:to watch|saved for) later|(?:ma liste )?[àa] regarder plus tard"),
    ("playlist?list=LL", "the videos you liked", r"(?:my |the |mes )?liked videos|(?:the )?videos i liked|(?:mes )?vid[ée]os (?:que j'ai )?(?:aim[ée]es|lik[ée]es)"),
    ("feed/history", "what you watched", r"(?:my |the |mon |l')?(?:(?:watch(?:ing)?|you ?tube|viewing) )?(?:history|historique)|(?:the )?(?:last )?videos i (?:already )?(?:watched|saw|have seen)(?: .{0,16})?|(?:mon )?historique(?: (?:de|sur) you ?tube)?"),
    ("feed/playlists", "your playlists", r"(?:my |the |mes )(?:you ?tube )?playlists"),
    ("feed/you", "your page", r"(?:my |the )?(?:you ?tube )?(?:library|you page)"),
    ("feed/trending", "what is popular", r"(?:the )?(?:trending|trends|what(?:'s| is) (?:trending|popular)|tendances)(?: videos| page)?"),
    ("shorts", "Shorts", r"(?:the |some |you ?tube |les |des )?shorts"),
    ("", "YouTube's first page", r"(?:the |my )?(?:you ?tube )?(?:home ?page|home(?: feed| screen)?|recommendations|recommended videos|first page|page d'accueil|accueil)"),
)  # fmt: skip
_OPENS = r"(?:(?:go(?: back)? to|open|show(?: me)?|see|watch|take me to|pull up|bring up|va (?:sur|dans|[àa]|aux?)|ouvre|montre(?:-moi)?|affiche) )"
_LINK = re.compile(rf"(?:copy|give me|get|grab|copie[rz]?|donne-moi) (?:me )?(?:the |this |a |its |le |l')?(?:video |page |youtube |web ?site |video's )?(?:link|url|address|lien|adresse)(?: (?:of|to|for|from|de|du) (?:{_V}|(?:this|the|cette|la|ce) (?:page|site|tab|website|video|one)))?(?P<at> (?:at|with|from|[àa]|avec) (?:this|the|the current|ce|cette|le) (?:time|moment|second|minute|temps|position))?|copy (?:this|the) (?:page|video|tab)(?:'s (?:link|address|url))?", _I)


def _said(text: str) -> str:
    said = " ".join(text.replace("’", "'").replace("“", "").replace("”", "").split()).strip(" .!?,")
    said = re.sub(rf"^{_LEAD}", "", said, flags=_I)
    return re.sub(r"(?:[\s,]+(?:please|now|for me|s'il te pla[iî]t|stp|maintenant))+$", "", said, flags=_I)


def _much(m: re.Match) -> str:
    much = next((g for k, g in m.groupdict().items() if k.startswith("much") and g), "") or ""
    return "2" if re.search(r"much|lot|way|beaucoup", much, _I) else "1"


def page(text: str, here: bool) -> Intent | None:
    """One of YouTube's own pages; from anywhere when YouTube is named."""
    said = _said(text)
    bare = re.sub(r"[\s,]+(?:on|in|from|of|sur|dans|de) (?:my )?you ?tube$", "", said, flags=_I)
    named = bare != said or bool(re.search(r"you ?tube", said, _I))
    if not (here or named):
        return None
    for where, what, pattern in _PAGES:
        if (m := re.fullmatch(rf"(?P<v>{_OPENS})?(?:{pattern})", bare, _I)) and (m["v"] or where in ("feed/subscriptions", "playlist?list=WL", "playlist?list=LL")):
            return Intent("player", text=what, keys=("page", where))
    return None


def match(text: str, video: bool = True) -> Intent | None:
    """What a request does to the video in front. `video`: a video's page is
    in front; else another page of YouTube, or of the browser."""
    said = _said(text)
    if not said or len(said) > 110:
        return None
    full = lambda pattern: re.fullmatch(rf"(?:{pattern.pattern if isinstance(pattern, re.Pattern) else pattern}){_END}", said, _I)  # noqa: E731
    if m := full(_LINK):
        return Intent("player", keys=("link", "at" if m["at"] else ""))
    if not video:
        return None
    # Ordinary words of a day with YouTube (2026-12-24).
    if m := full(r"(?:(?P<back>(?:go |skip |jump )?back|rewind|recule|reviens(?: en arri[èe]re)?)|(?:go |skip |jump |move )?(?:forward|ahead)|fast[- ]?forward|skip|avance)(?: (?:it|the video))? (?:just )?(?:a (?:little )?bit|a little|slightly|a few seconds|un peu)(?P<f> (?:forward|ahead))?"):
        return Intent("player", keys=("by", "-10" if m["back"] else "10"))
    if full(r"(?:skip|jump over|passe|saute) (?:the |this |l'|le )?(?:intro(?:duction)?|sponsor(?:ship)?|sponsored (?:part|segment|section)|promo(?:tion)?|recap|générique)"):
        return Intent("player", keys=("by", "30"))
    if full(rf"what(?:'s| is) {_IT} (?:all )?about|what (?:does|do) (?:he|she|they) (?:talk|say) about in (?:it|this|the video)|(?:de quoi (?:parle|[çc]a parle)(?: (?:cette|la) vid[ée]o)?|(?:elle|[çc]a) parle de quoi)"):
        return Intent("reading", text="what is this page about", keys=("sum", "what is this page about"))
    if m := full(_FASTER):
        return Intent("player", keys=("speed", "+", _much(m)))
    if m := full(_SLOWER):
        return Intent("player", keys=("speed", "-", _much(m)))
    if m := full(_SPEED):
        n = {"normal": 1, "regular": 1, "original": 1, "normale": 1, "double": 2, "twice": 2, "triple": 3, "half": 0.5}.get((m["w"] or m["w2"] or m["w2b"] or "").casefold()) or number(next((m[k] for k in ("n", "n2", "n3", "n4", "n5", "n6") if m[k]), None))
        return Intent("player", keys=("speed", f"{n:g}")) if n and 0.1 <= n <= 4 else None
    if m := full(_BY):
        n = {"a few": 10, "a couple of": 10, "quelques": 10, "a": 1, "an": 1, "un": 1, "une": 1, "half a": 0.5}.get(m["n"].casefold()) or number(m["n"])
        if n is None:
            return None
        n *= 3600 if m["u"][0].casefold() == "h" else 60 if m["u"].casefold().startswith("m") else 1
        back = bool(m["back"]) or bool(re.search(r"back|arri", m["way"] or "", _I))
        return Intent("player", keys=("by", str(round(-n if back else n))))
    if m := full(_PART):
        part = 0 if m["again"] or m["beg"] else 50 if m["mid"] else 100 if m["end"] else int(m["p"])
        return Intent("player", keys=("part", str(part))) if part <= 100 else None
    if (m := full(_CLOCK)) and any(m[k] for k in ("h", "cm", "th", "tm", "ts")):
        if m["h"]:
            at = int(m["h"]) * 3600 + int(m["hm"]) * 60 + int(m["hs"])
        elif m["cm"]:
            at = int(m["cm"]) * 60 + int(m["cs"])
        else:
            h, mins, s = (number(m[k]) or 0 for k in ("th", "tm", "ts"))
            unit = bool(re.search(r"\d ?(?:s|sec|seconds?|secondes?)\b|seconds?|secondes?", said, _I))
            if not m["th"] and not m["tm"] and not unit:
                if not re.search(r"minute|timestamp|mark", said, _I):
                    return None  # "go to 3" is a tab or a workspace
                h, mins, s = 0, s, 0  # "go to minute 5"
            at = h * 3600 + mins * 60 + s
        return Intent("player", keys=("at", str(round(at))))
    if m := full(_CAPTIONS):
        way = (m["way"] or m["way2"] or "").strip()
        way = way.casefold() or ("off" if m["off"] else "on" if m["on"] or m["lang"] else "")
        return Intent("player", text=m["lang"] or "", keys=("captions", way))
    if m := full(_QUALITY):
        if re.fullmatch(r"\d+|auto|hd|low|lower|(?:the )?(?:video|it).*", said, _I) and not re.search(r"p$|quality|blur|bad|pixel", said, _I):
            return None
        want = m["p"] or ({"4k": "2160", "2k": "1440", "8k": "4320", "hd": "720", "fullhd": "1080"}.get(m["k"].casefold().replace(" ", ""), "auto") if m["k"] else "low" if m["low"] else "best")
        return Intent("player", keys=("quality", want))
    if m := full(_CHAPTER):
        return Intent("player", keys=("chapter", "back" if m["back"] or (m["fr"] or "").casefold().startswith("pr") else "next"))
    if m := full(_AUTOPLAY):
        way = (m["way"] or "").strip().casefold() or ("off" if m["off"] else "on" if m["on"] else "")
        return Intent("player", keys=("autoplay", way)) if way else None
    if m := full(_LOOP):
        return Intent("player", keys=("loop", "off" if m["off"] else "on"))
    for what, pattern in (("comments", _COMMENTS), ("top", _BACK_UP), ("description", _ABOUT), ("channel", _CHANNEL)):
        if full(pattern):
            return Intent("player", keys=(what,))
    for what, pattern in _ASKS:
        if full(pattern):
            return Intent("player", keys=("ask", what))
    if m := full(r"(?:open|show(?: me)?|change|choose|see|go to|ouvre|change[rz]?|montre) (?:the |la )?(?:video |playback )?(?P<q>quality|resolution|qualit[ée]|speed|vitesse)(?: (?:of (?:the |this )?video|menu|settings?|options?|de la vid[ée]o))*"):
        return Intent("player", keys=("settings", "speed" if re.match(r"speed|vit", m["q"], _I) else "quality"))
    return _about(said)


# People do not speak in patterns: "put the subtitle in English", "la piste
# audio en anglais", "change the audio track for French" (user, 2026-12-24).
# What it is about decides, when no other word is left over.
_ABOUT_SUBS = r"sub ?-?titles?|closed captions?|captions?|cc|sous[- ]titres?(?: cod[ée]s)?"
_ABOUT_AUDIO = r"audio(?: ?tracks?| languages?| version)?|sound ?tracks?|(?:la |les )?pistes? audio|dub(?:s|bing|bed)?|doublages?|voices?(?: track)?|voix|languages?|langues?"
_ABOUT_WHEEL = r"settings?|param[èe]tres?|r[ée]glages?|gear(?: icon)?|cog(?: ?wheel)?|options?"
_TONGUE_NAMES = {
    "English": "anglais", "French": "français", "Spanish": "espagnol", "German": "allemand", "Italian": "italien", "Japanese": "japonais", "Portuguese": "portugais", "Arabic": "arabe", "Chinese": "chinois", "Korean": "coréen", "Russian": "russe", "Dutch": "néerlandais", "Hindi": "hindi", "Turkish": "turc", "Polish": "polonais",
    "Swedish": "suédois", "Danish": "danois", "Norwegian": "norvégien", "Finnish": "finnois", "Greek": "grec", "Czech": "tchèque", "Hungarian": "hongrois", "Romanian": "roumain", "Ukrainian": "ukrainien", "Vietnamese": "vietnamien", "Thai": "thaï", "Indonesian": "indonésien", "Hebrew": "hébreu", "Bengali": "bengali",
}  # fmt: skip
_TONGUES = "|".join([*(k.casefold() for k in _TONGUE_NAMES), *_TONGUE_NAMES.values(), "francais"])
_AWAY = r"close|shut|hide|remove|turn(?:ed)? off|take off|switch off|off|no|stop|disable|get rid of|without|leave|exit|ferme[rz]?|enl[èe]ve[rz]?|cache[rz]?|retire[rz]?|d[ée]sactive[rz]?|coupe[rz]?|sans|quitte[rz]?"
_SHOW = r"open|show|see|change|choose|pick|select|look at|go|press|click|give|switch|check|ouvre[rz]?|montre[rz]?|affiche[rz]?|change[rz]?|choisi[srt]*|va|clique[rz]?|appuie"
_REST = (
    r"(?:the|this|that|it|its|these|those|of|for|on|in|to|into|at|up|out|back|with|by|as|a|an|and|video|videos|vid[ée]o|player|you|you ?tube|put|set|change|changed|make|switch|turn|turned|press|click|open|go|show|give|me|my|i|we|want|need|would|like|play|watch|choose|select|pick|use|have|get|be|is|please|now|just|instead|can|could|menu|button|icon|"
    r"track|language|add|enable|activate|see|look|start|le|la|les|l|du|de|des|d|un|une|en|sur|dans|[àa]|au|aux|pour|et|mets?|mettre|passe[rz]?|change[rz]?|choisi[srt]*|ouvre[rz]?|va|vas|aller|clique[rz]?|appuie|active[rz]?|affiche[rz]?|montre[rz]?|moi|je|veux|cette|ce|cet|lecteur|bouton|stp|s|te|pla[iî]t|allez|ok|okay|alright|so|then|all|right)"
)
_SWITCHES = (  # in the menu of the wheel: (how it is said, its name there, what is said back)
    (r"(?:stable volume|volume (?:stable|normali[sz]ation)|normali[sz]e the volume|stabili[sz]e (?:the )?volume)", r"stable volume|volume stable", "Stable volume"),
    (r"(?:voice boost|boost (?:the )?voices?|clearer voices?|am[ée]liorer? (?:la |les )?voix|amplification (?:de la |des )?voix)", r"voice boost|mise en valeur des voix|.*voix", "Voice boost"),
    (r"(?:ambient(?: light)? mode|cinematic light(?:ing)?|mode (?:ambiant|ambiance)|lumi[èe]re ambiante)", r"ambient mode|mode ambiant|cinematic lighting", "Ambient mode"),
    (r"(?:annotations?|cards)", r"annotations?", "Annotations"),
)


def _about(said: str) -> Intent | None:
    words = re.sub(r"[’'`,.!?]", " ", said)
    has = lambda pattern: re.search(rf"(?<!\w)(?:{pattern})(?!\w)", words, _I)  # noqa: E731
    subs, wheel, tongue, away = has(_ABOUT_SUBS), has(_ABOUT_WHEEL), has(_TONGUES), has(_AWAY)
    audio = None if subs else has(_ABOUT_AUDIO)
    for called, name, _ in _SWITCHES:
        if has(called) and _left(words, called, _AWAY, _SHOW) == "":
            return Intent("player", keys=("switch", name, "off" if away else "on"))
    if m := re.fullmatch(rf"(?:(?:set|start|put|turn on|mets) )?(?:a |the |un |le )?(?:sleep timer|minuteur(?: de mise en veille)?|minuterie)(?: (?:to|for|of|at|on|in|[àa]|de|sur|dans))?(?: (?P<n>\d+|{_N})(?: (?:minutes?|min))?|(?P<e> (?:the )?end of (?:the |this )?video| (?:la )?fin de la vid[ée]o)|(?P<o> off))?", said, _I):
        minutes = number(m["n"]) if m["n"] else None
        return Intent("player", keys=("sleep", "off" if m["o"] else "end" if m["e"] else str(int(minutes)) if minutes else ""))
    if not (subs or wheel or audio or tongue) or _left(words, _ABOUT_SUBS, _ABOUT_AUDIO, _ABOUT_WHEEL, _TONGUES, _AWAY, _SHOW, r"on") != "":
        return None
    if wheel and not (subs or audio or tongue):
        if away:
            return Intent("player", keys=("settings", "close"))
        # "Open settings" is Windows; "open the settings" with a video in front is the video's.
        return Intent("player", keys=("settings", "open")) if re.search(r"\b(?:the|this|video|vid[ée]o|les?|du|des|its)\b", words, _I) else None
    if subs and tongue:
        return Intent("player", text=tongue[0], keys=("captions", "on"))
    if subs and away:
        return Intent("player", keys=("captions", "off"))
    if subs and has(_SHOW) and re.search(r"\b(?:change|choose|pick|select|language|langue|menu|settings?|options?|choisi\w*)\b", words, _I):
        return Intent("player", keys=("settings", "subtitles"))
    if tongue and not away and (audio or has(r"play|watch|put|switch|change|set|make|mets?|passe[rz]?|regarde[rz]?|want|veux") and has(r"it|this|that|video|vid[ée]o|la|[çc]a")):
        return Intent("player", text=tongue[0], keys=("audio", "only" if audio else ""))
    if audio and not away and has(_SHOW) and re.search(r"track|piste|dub|doubl|audio|lang", audio[0], _I):
        return Intent("player", keys=("settings", "audio"))
    return None


def _left(words: str, *known: str) -> str:
    """The words nobody knows here."""
    for pattern in (*known, _REST):
        words = re.sub(rf"(?<!\w)(?:{pattern})(?!\w)", " ", words, flags=_I)
    return re.sub(r"\W+", " ", words).strip()


def _title() -> str:
    """What the window in front is called now."""
    if sys.platform != "win32":
        return ""
    import ctypes

    u = ctypes.windll.user32
    text = ctypes.create_unicode_buffer(400)
    u.GetWindowTextW(ctypes.c_void_p(u.GetForegroundWindow()), text, 400)
    return text.value


def read(session, text: str) -> Intent | None:
    if not session.front_elements():
        return None
    browser = is_browser(session.front_app())
    title = _title() if browser else ""
    here = bool(re.search(r"\bYouTube\b(?! Music)", title))
    if wants := page(text, here):
        return wants
    if not browser:
        return None
    # "Cats in snow - YouTube - Brave" is a video or a search; "YouTube - Brave" the first page.
    video = here and not re.match(r"(?:\(\d+\) )?(?:YouTube|Subscriptions|Abonnements|Watch history|History|Playlists|Trending|Shorts)\b", title)
    if video and time.monotonic() - getattr(session, "video_menu", float("-inf")) < OPEN_S and (said := _said(text)) and len(said.split()) <= 5:
        # The menu of the wheel is open: "French", "1080", "audio track".
        said = re.sub(r"^(?:(?:click|press|tap|choose|select|pick|take|open|put|set|clique|choisis|prends|mets)(?: on| it on| it to| to| sur)? )?(?:the |in |to |le |la |l'|en |sur )?", "", said, flags=_I)
        if said and not re.match(r"(?:close|stop|pause|play|go back|back|scroll|mute|next|ferme)\b", said, _I) and (now := match(text, video)) is None:
            return Intent("player", text=said, keys=("pick",))
        if now := match(text, video):
            return now
    return match(text, video)


# ------------------------------------------------------------------ doing it


def _name(e: dict) -> str:
    return " ".join(str(e.get("title") or e.get("label") or "").split())


def _seconds(words: str) -> int:
    total = 0
    for n, unit in re.findall(r"(\d+)\s*(h|m|s)", words, _I):
        total += int(n) * {"h": 3600, "m": 60, "s": 1}[unit.casefold()]
    return total


_TIME = re.compile(r"^(?P<now>\d+ (?:hour|minute|second|heure|seconde)s?.*?) (?:of|sur|de) (?P<all>\d+ (?:hour|minute|second|heure|seconde)s?.*)$", _I)


def time_of(elements) -> tuple[int, int] | None:
    """(where it is, how long it is) in seconds, from the player's own words
    "0 Minutes 41 Seconds of 10 Minutes 34 Seconds"."""
    for e in elements:
        if m := _TIME.match(_name(e)):
            return _seconds(m["now"]), _seconds(m["all"])
    return None


def spoken(seconds: int) -> str:
    h, rest = divmod(max(0, int(seconds)), 3600)
    m, s = divmod(rest, 60)
    parts = [f"{n} {unit}{'' if n == 1 else 's'}" for n, unit in ((h, "hour"), (m, "minute"), (s if not h else 0, "second")) if n]
    return " ".join(parts) or "0 seconds"


def clock(seconds: int) -> str:
    h, rest = divmod(max(0, int(seconds)), 3600)
    return f"{h}:{rest // 60:02d}:{rest % 60:02d}" if h else f"{rest // 60}:{rest % 60:02d}"


def _find(elements, pattern: str, roles=("button",)) -> dict | None:
    return next((e for e in elements if e.get("role") in roles and re.match(pattern, _name(e), _I) and all(isinstance(e.get(k), (int, float)) for k in "xywh") and e["w"] >= 4), None)


async def _press(b, *keys: str) -> None:
    """Keys, as many times as given: the guard against a model that repeats
    a shortcut does not count these."""
    from . import onscreen

    executor = getattr(b, "executor", None)
    if executor is not None:
        executor.counted = True
    try:
        await b.raw([f"press {k}" for k in keys])
    finally:
        if executor is not None:
            executor.counted = False
    if onscreen.failed(b):
        raise InstantError("The keys did not go through.")


async def _click(session, b, e: dict, across: float = 0.5) -> None:
    from . import onscreen

    await onscreen.click(session, b, onscreen.Item("", "button", int(e["x"] + e["w"] * across), int(e["y"] + e["h"] / 2)))
    if onscreen.failed(b):
        raise InstantError("I could not click there.")


async def _video(session, b) -> list[dict]:
    """The page, with a video on it whose keys work."""
    from . import onscreen

    for _ in range(4):
        elements = await onscreen.look(session)
        if onscreen.youtube_in_front(elements) and re.search(r"/watch\b|/live/|/shorts/", onscreen.address(elements)):
            break
        await asyncio.sleep(0.25)
    else:
        raise InstantError("I see no YouTube video in front.")
    if session.state.get("ax_focus"):  # a text box would get the letters
        if (name := _find(elements, r".+", ("text",))) is None or (shown := next((e for e in elements if e.get("role") == "text" and _name(e) == _title_of(elements)), name)) is None:
            raise InstantError("The cursor is in a text box. Click on the video first.")
        await _click(session, b, shown, 0.1)
    return elements


def _title_of(elements) -> str:
    from . import onscreen

    return re.sub(r"^\(\d+\) ", "", onscreen.page_title(elements)).removesuffix(" - YouTube").strip()


async def run(session, b, intent: Intent) -> str:
    from . import onscreen

    act, *more = intent.keys
    if act == "page":
        await b.raw([f'open "https://www.youtube.com/{more[0]}"'])
        if onscreen.failed(b):
            raise InstantError("I could not open YouTube.")
        return f"Here {'are' if intent.text.endswith('s') or 'videos' in intent.text else 'is'} {intent.text}."
    if act == "link":
        return await _link(session, b, bool(more[0]))
    elements = await _video(session, b)
    return await {
        "speed": _speed, "by": _by, "part": _part, "at": _at, "captions": _captions, "quality": _quality, "settings": _settings, "audio": _audio, "switch": _switch, "sleep": _sleep, "pick": _pick, "chapter": _chapter, "autoplay": _autoplay,
        "loop": _loop, "comments": _comments, "top": _top, "description": _description, "channel": _channel, "ask": _answer,
    }[act](session, b, elements, intent, *more)  # fmt: skip


_repeats: set[str] = set()  # the addresses of the videos Apollo put on repeat


async def _speed(session, b, elements, intent, how, much="1") -> str:
    """Its keys > and < go one quarter up and down, from 0.25 to 2. From the
    lowest one up, any speed is reached without knowing the one before: it may
    have been changed by hand."""
    if how in "+-":
        await _press(b, *["shift+." if how == "+" else "shift+,"] * int(much))
        return "Faster." if how == "+" else "Slower."
    want = min(2.0, max(0.25, round(float(how) * 4) / 4))
    await _press(b, *["shift+,"] * 8, *["shift+."] * round((want - 0.25) * 4))
    most = " That is the fastest YouTube goes." if float(how) > 2 else ""
    return ("Normal speed." if want == 1 else f"{want:g} times the normal speed.") + most


async def _to(session, b, elements, want: int) -> str:
    """To a second of the video: with a click on its bar, then its arrows."""
    from . import onscreen

    if (now := time_of(elements)) is None:
        raise InstantError("I cannot read how long this video is. It may be live.")
    at, long = now
    want = max(0, min(want, long))
    bar = _find(elements, _BAR, ("slider",))
    if want == 0:
        await _press(b, "0")
    elif abs(want - at) <= 60:
        await _keys(b, want - at)
    elif bar is None:  # a tenth of the video, then ten seconds at a time
        await _press(b, str(min(9, want * 10 // long)))
        await _keys(b, want - long * min(9, want * 10 // long) // 10)
    else:
        await _click(session, b, bar, want / long)
        await asyncio.sleep(0.35)
        if (now := time_of(await onscreen.look(session))) and 3 <= abs(now[0] - want) <= 60:
            await _keys(b, want - now[0])
    return f"At {clock(want)} of {clock(long)}." if want < long else "At the end."


async def _keys(b, seconds: int) -> None:
    """L and J go ten seconds, the arrows five."""
    fives = round(abs(seconds) / 5)
    if fives:
        await _press(b, *["l" if seconds > 0 else "j"] * (fives // 2), *["right" if seconds > 0 else "left"] * (fives % 2))


async def _by(session, b, elements, intent, seconds) -> str:
    n = int(seconds)
    if abs(n) <= 60:
        await _keys(b, n if abs(n) >= 5 else 5 * (1 if n > 0 else -1))
        n = max(5, round(abs(n) / 5) * 5) * (1 if n > 0 else -1)
        return f"{spoken(abs(n)).capitalize()} {'ahead' if n > 0 else 'back'}."
    now = time_of(elements)
    return await _to(session, b, elements, (now[0] if now else 0) + n)


async def _at(session, b, elements, intent, second) -> str:
    now = time_of(elements)
    if now and int(second) > now[1]:
        raise InstantError(f"This video is only {spoken(now[1])} long.")
    return await _to(session, b, elements, int(second))


async def _part(session, b, elements, intent, percent) -> str:
    percent = int(percent)
    if percent % 10 == 0 and percent < 100:
        await _press(b, str(percent // 10))
        return "From the beginning." if percent == 0 else "In the middle." if percent == 50 else f"At {percent} percent."
    if (now := time_of(elements)) is None:
        raise InstantError("I cannot read how long this video is. It may be live.")
    return await _to(session, b, elements, max(0, now[1] - 5) if percent == 100 else now[1] * percent // 100)


async def _captions(session, b, elements, intent, way) -> str:
    from . import onscreen

    button = _find(elements, r"subtitles|captions|closed captions|sous-titres")
    if button is None or re.search(r"unavailable|indisponible|not available", _name(button), _I):
        raise InstantError("This video has no subtitles.")
    if intent.text:
        return await _tongue(session, b, elements, intent.text)
    on = _is_on(button)
    if on is None and way:
        # The button does not tell; the line in the menu does: "Subtitles/CC Off".
        rows = await _open_wheel(session, b, elements)
        line = _find(rows, _LINES["subtitles"], tuple(r for r in _ROWS if r != "button"))
        if line is not None:
            on = not re.search(r"\b(?:off|d[ée]sactiv[ée]e?s?|non)$", _name(line), _I)
        await _shut_wheel(session, b)
    if way and on is not None and on == (way == "on"):
        return f"The subtitles are {way} already."
    await _press(b, "c")
    await asyncio.sleep(0.4)
    now = _find(await onscreen.look(session), r"subtitles|captions|closed captions|sous-titres")
    after = _is_on(now) if now else None
    after = after if after is not None else (not on if on is not None else way == "on")
    return f"Subtitles {'on' if after else 'off'}."


def _is_on(e: dict) -> bool | None:
    """What the button says of itself: "Subtitles/CC turned on"."""
    if e.get("value") in ("on", "off"):
        return e["value"] == "on"
    m = re.search(r"\b(?:turned |is |est )?(?P<w>on|off|activ[ée]e?s?|d[ée]sactiv[ée]e?s?)\b", _name(e), _I)
    return None if m is None else m["w"].casefold() in ("on", "active", "activé", "activée", "activés", "activées")


_LANGUAGES = {**{k.casefold(): k for k in _TONGUE_NAMES}, **{v: k for k, v in _TONGUE_NAMES.items()}, "francais": "French", "coreen": "Korean", "neerlandais": "Dutch", "suedois": "Swedish"}


def _language(word: str) -> str:
    return _LANGUAGES.get(word.casefold(), word.capitalize())


_IN_FRENCH = _TONGUE_NAMES


def _written(word: str) -> str:
    """The language as a menu has it: YouTube may be in French itself."""
    name = _language(word)
    return rf"(?:{re.escape(name)}|{re.escape(_IN_FRENCH.get(name, name))})\b"


_BAR = r"seek slider|curseur de recherche|barre de (?:lecture|progression)|slider"
_ROWS = ("menuitem", "menuitemradio", "radio", "menuitemcheckbox", "item", "listitem", "row", "button", "text", "group", "radiobutton", "checkbox", "menu item")
_LINES = {
    "subtitles": r"subtitles|closed captions|sous-titres",
    "audio": r"audio track|piste audio",
    "quality": r"quality|qualit[ée]",
    "speed": r"playback speed|vitesse de lecture|vitesse",
    "sleep": r"sleep timer|minuteur|d[ée]lai de mise en veille|mise en veille|minuterie",
}
_IN_A_LINE = r"(?:back to|return to|go to) (?:the )?previous menu|(?:revenir|retour(?:ner)?) au menu pr[ée]c[ée]dent"


async def _entry(session, pattern: str, wait: float = 1.5) -> dict | None:
    """A line of the player's menu, once it is there."""
    from . import onscreen

    for _ in range(max(1, round(wait / 0.15))):
        elements = await onscreen.look(session)
        if found := _find(elements, pattern, _ROWS):
            return found
        await asyncio.sleep(0.15)
    return None


def _wheel(elements) -> dict | None:
    """The player's own wheel, not the page's: it is under the video's bar."""
    bar = _find(elements, _BAR, ("slider",))
    wheels = [e for e in elements if e.get("role") == "button" and re.fullmatch(r"settings|param[èe]tres", _name(e), _I) and all(isinstance(e.get(k), (int, float)) for k in "xywh") and (bar is None or e["y"] > bar["y"])]
    return max(wheels, key=lambda e: e["y"], default=None)


def _menu_open(elements) -> bool:
    """Lines of the wheel's menu. The button for subtitles has nearly the same
    name as the line, and is no line."""
    rows = [e for e in elements if e.get("role") in ("menuitem", "radio", "menuitemradio", "checkbox", "menuitemcheckbox") and e.get("w", 0) >= 4]
    return any(re.match("|".join([*_LINES.values(), r"stable volume|volume stable|annotations"]), _name(e), _I) for e in rows) or _find(elements, _IN_A_LINE) is not None


def _advert(elements) -> bool:
    return _find(elements, r"skip(?: ads?)?$|passer(?: (?:l'annonce|les annonces))?$|my ad cent(?:er|re)|mon centre d'annonces|visit advertiser|.*site de l'annonceur", ("button", "link")) is not None


async def _open_wheel(session, b, elements) -> list[dict]:
    """The first page of the wheel's menu, open."""
    from . import onscreen

    if _menu_open(elements):
        if (back := _find(elements, _IN_A_LINE)) is None:
            return elements
        await _click(session, b, back)
        await asyncio.sleep(0.35)
        return await onscreen.look(session)
    if (wheel := _wheel(elements)) is None:
        raise InstantError("I don't see the video's settings.")
    await _click(session, b, wheel)
    for _ in range(10):
        await asyncio.sleep(0.12)
        if _menu_open(elements := await onscreen.look(session)):
            session.video_menu = time.monotonic()
            break
    return elements


async def _shut_wheel(session, b) -> None:
    """Escape would leave the full screen too: the wheel closes what it opened."""
    from . import onscreen

    session.video_menu = float("-inf")
    await asyncio.sleep(0.3)
    elements = await onscreen.look(session)
    if _menu_open(elements) and (wheel := _wheel(elements)) is not None:
        await _click(session, b, wheel)


async def _line(session, b, elements, which: str) -> None:
    """Into a line of the menu: "Subtitles", "Audio track"."""
    from . import onscreen

    elements = await _open_wheel(session, b, elements)
    entry = _find(elements, _LINES[which], tuple(r for r in _ROWS if r != "button")) or await _entry(session, _LINES[which], 0.6)
    if entry is None or not _menu_open(elements):
        await _shut_wheel(session, b)
        if _advert(elements):
            raise InstantError("An advert is playing. Ask me again when the video starts.")
        raise InstantError({"audio": "This video has only one audio track.", "subtitles": "This video has no subtitles."}.get(which, "I don't see that in the video's settings."))
    await _click(session, b, entry)
    for _ in range(10):
        await asyncio.sleep(0.12)
        if _find(await onscreen.look(session), _IN_A_LINE) is not None:
            await asyncio.sleep(0.12)  # it slides in
            return
    await _shut_wheel(session, b)
    raise InstantError("The menu of the video did not open.")


def _seen_part(elements) -> tuple[float, float]:
    """From where to where a long list of the menu can be seen: it ends above
    the video's bar. What lies further down has a place too, but not one to click."""
    bar, wheel, back = _find(elements, _BAR, ("slider",)), _wheel(elements), _find(elements, _IN_A_LINE)
    low = bar["y"] if bar is not None else wheel["y"] if wheel is not None else 10**6
    return (back["y"] if back is not None else 0.0), low


async def _choice(session, b, pick: str) -> dict | None:
    """One of the choices, further down the list too."""
    from . import onscreen

    before = None
    for turn in range(14):
        elements = await onscreen.look(session)
        high, low = _seen_part(elements)
        rows = [e for e in elements if e.get("role") in ("radio", "menuitemradio", "menuitem") and all(isinstance(e.get(k), (int, float)) for k in "xywh") and e["w"] >= 4 and e["h"] >= 4]
        if not rows:
            if turn > 3:
                return None
            await asyncio.sleep(0.12)
            continue
        there = _find(rows, pick, ("radio", "menuitemradio", "menuitem"))
        inside = [e for e in rows if high <= e["y"] and e["y"] + e["h"] <= low + 2]
        now = [(_name(e), e["y"]) for e in rows]
        # The head of the list may scroll away with it: far up, it is only
        # sure to be in sight when the list does not go up any more.
        long = max(e["y"] + e["h"] for e in rows) - min(e["y"] for e in rows) > 300
        if there is not None and (not inside or there in inside and (now == before or not long or there["y"] > low - 280)):
            return there
        if now == before or not inside:
            return None
        before, last = now, max(inside, key=lambda e: e["y"])  # the end of the list is always in sight
        far = 240 if there is None else int(there["y"] + there["h"] - low + (30 if there["y"] > low - 60 else 150))
        await b.raw([f"scroll {int(last['x'] + last['w'] / 2)} {int(last['y'] + last['h'] / 2)} 0 {max(-600, min(600, far))}"])
        if onscreen.failed(b):
            return None
        await asyncio.sleep(0.25)
    return None


async def _take(session, b, which: str, choice: dict) -> bool:
    """Click a choice, and look whether the menu has it now: "Audio track French"."""
    from . import onscreen

    word = re.split(r"[\s(]", _name(choice))[0].casefold()
    await _click(session, b, choice)
    for _ in range(10):
        await asyncio.sleep(0.12)
        elements = await onscreen.look(session)
        if not _menu_open(elements):
            return True  # some choices close it
        if _find(elements, _IN_A_LINE) is None and (line := _find(elements, _LINES[which], tuple(r for r in _ROWS if r != "button"))) is not None:
            took = word in _name(line).casefold()
            await _shut_wheel(session, b)
            return took
    await _shut_wheel(session, b)
    return False


async def _menu(session, b, elements, which: str, pick: str, done: str, none: str) -> str:
    """Settings (the wheel), a line of it, then one of its choices."""
    await _line(session, b, elements, which)
    if (choice := await _choice(session, b, pick)) is None:
        await _shut_wheel(session, b)
        raise InstantError(none)
    if not await _take(session, b, which, choice):
        raise InstantError(f"I pressed “{_name(choice)}”, but the video did not take it.")
    return done


async def _tongue(session, b, elements, word: str) -> str:
    """Subtitles in a language; translated by YouTube when they are not there."""
    name = _language(word)
    await _line(session, b, elements, "subtitles")
    made = ""
    if (choice := await _choice(session, b, _written(word))) is None:
        if (other := await _choice(session, b, r"auto-?translate|traduire automatiquement|traduction automatique")) is not None:
            await _click(session, b, other)
            await asyncio.sleep(0.4)
            choice, made = await _choice(session, b, _written(word)), " YouTube translates them itself."
    if choice is None:
        await _shut_wheel(session, b)
        raise InstantError(f"This video has no subtitles in {name}.")
    if not await _take(session, b, "subtitles", choice):
        raise InstantError(f"I pressed “{_name(choice)}”, but the video did not take it.")
    return f"Subtitles in {name}.{made}"


async def _audio(session, b, elements, intent, only) -> str:
    """The voices in another language. "Watch it in French": subtitles when it has no such voices."""
    from . import onscreen

    name = _language(intent.text)
    try:
        return await _menu(session, b, elements, "audio", _written(intent.text), f"The voices are in {name}.", f"This video has no voices in {name}.")
    except InstantError as e:
        if only or "advert" in str(e):
            raise
        told = await _tongue(session, b, await onscreen.look(session), intent.text)
        return f"It has no voices in {name}. {told}"


async def _settings(session, b, elements, intent, which) -> str:
    """The menu of the wheel is left open, for the next word."""
    if which == "close":
        if not _menu_open(elements):
            return "They are closed."
        await _shut_wheel(session, b)
        return "Closed."
    if which == "open":
        if not _menu_open(await _open_wheel(session, b, elements)):
            raise InstantError("The video's settings did not open.")
        return "The settings of the video."
    await _line(session, b, elements, which)
    session.video_menu = time.monotonic()
    return {"audio": "Which language?", "subtitles": "Which language?", "quality": "Which quality?", "speed": "Which speed?"}[which]


async def _switch(session, b, elements, intent, name, way) -> str:
    """A line with a switch of its own: stable volume, ambient mode."""
    said = next(told for _, there, told in _SWITCHES if there == name)
    now = await _open_wheel(session, b, elements)
    if (line := _find(now, name, ("checkbox", "menuitemcheckbox", "menuitem"))) is None:
        await _shut_wheel(session, b)
        raise InstantError("An advert is playing. Ask me again when the video starts." if _advert(now) else f"This video has no “{said}”.")
    if str(line.get("value") or "") == way:
        await _shut_wheel(session, b)
        return f"{said} is {way} already."
    await _click(session, b, line)
    await _shut_wheel(session, b)
    return f"{said} {way}."


async def _sleep(session, b, elements, intent, when) -> str:
    if not when:
        await _line(session, b, elements, "sleep")
        session.video_menu = time.monotonic()
        return "In how many minutes?"
    pick = {"off": r"off\b|non\b|d[ée]sactiv[ée]e?", "end": r"end of video|fin de la vid[ée]o"}.get(when, rf"{when} min")
    said = {"off": "The sleep timer is off.", "end": "It stops at the end of the video."}.get(when, f"It stops in {when} minutes.")
    return await _menu(session, b, elements, "sleep", pick, said, "YouTube has 10, 15, 20, 30, 45 or 60 minutes.")


async def _pick(session, b, elements, intent) -> str | None:
    """A line of the menu that is open, by its name."""
    from . import onscreen

    if not _menu_open(elements):
        return None
    word = intent.text
    for which, line in _LINES.items():
        if re.fullmatch(rf"(?:{line})s?", word, _I) or which == "speed" and re.fullmatch(r"speed", word, _I) or which == "audio" and re.fullmatch(r"audio", word, _I):
            return await _settings(session, b, elements, intent, which)
    if re.fullmatch(r"(?:auto(?:matic)?|automatique)", word, _I):
        pattern = r"auto\b"
    elif word.casefold() in _LANGUAGES:
        pattern = _written(word)
    elif m := re.fullmatch(r"(\d{3,4}) ?p?", word, _I):
        pattern = rf"{m[1]}p"
    else:
        rows = [onscreen.Item(_name(e), "row", int(e["x"] + e["w"] / 2), int(e["y"] + e["h"] / 2)) for e in elements if e.get("role") in ("menuitem", "radio", "menuitemradio", "checkbox", "menuitemcheckbox") and e.get("w", 0) >= 4 and _name(e)]
        found = onscreen.pick(word, rows)
        if len(found) != 1:
            return None
        await onscreen.click(session, b, found[0])
        return f"“{found[0].name}”."
    if (choice := await _choice(session, b, pattern)) is None:
        return None
    name = _name(choice)
    await _click(session, b, choice)
    for _ in range(8):
        await asyncio.sleep(0.12)
        now = await onscreen.look(session)
        if not _menu_open(now) or _find(now, _IN_A_LINE) is None:
            break
    took = not _menu_open(now) or any(name.split()[0].casefold() in _name(e).casefold() for e in now if e.get("role") in ("menuitem", "menu item"))
    await _shut_wheel(session, b)
    if not took:
        raise InstantError(f"I pressed “{name}”, but the video did not take it.")
    return f"“{name}”."


async def _quality(session, b, elements, intent, want) -> str:
    lines = {"auto": (r"auto\b", "The quality is chosen by YouTube."), "best": (r"\d{3,4}p", ""), "low": (r"(?:144|240|360)p", "The lowest quality.")}
    pick, done = lines.get(want, (rf"{want}p", f"{want}p."))
    return await _menu(session, b, elements, "quality", pick, done or "The best quality there is.", f"This video has no {want}p." if want.isdigit() else "I don't see that quality.")


async def _chapter(session, b, elements, intent, way) -> str:
    before = time_of(elements)
    await _press(b, "control+right" if way == "next" else "control+left")
    from . import onscreen

    await asyncio.sleep(0.4)
    after = time_of(await onscreen.look(session))
    if before and after and abs(after[0] - before[0]) <= 2:
        raise InstantError("This video has no chapters, or this is the last one.")
    return f"{'The next' if way == 'next' else 'The previous'} chapter{f', at {clock(after[0])}' if after else ''}."


async def _autoplay(session, b, elements, intent, way) -> str:
    button = _find(elements, r"auto ?play|lecture automatique")
    if button is None:
        raise InstantError("I don't see the autoplay button.")
    if _is_on(button) == (way == "on"):
        return f"Autoplay is {way} already."
    await _click(session, b, button)
    return f"Autoplay is {way}."


async def _loop(session, b, elements, intent, way) -> str:
    """In the menu of the right mouse button. Its tick is not told, and one
    more press would turn it the other way: what Apollo did is remembered."""
    from . import onscreen

    where = onscreen.address(elements)
    if way == "on" and where in _repeats:
        return "It repeats already."
    if way == "off" and where not in _repeats:
        raise InstantError("I did not put this video on repeat. Right-click it: “Loop” has a tick when it is on.")

    bar = _find(elements, _BAR, ("slider",))
    if bar is None or bar["y"] < 150:
        raise InstantError("I don't see the video. Scroll up to it first.")
    # The picture stands right above its bar, about half as high as it is wide.
    await b.raw([f"click {int(bar['x'] + bar['w'] * 0.4)} {int(max(bar['y'] - bar['w'] * 0.25, bar['y'] / 2))} right"])
    if onscreen.failed(b) or (line := await _entry(session, r"loop|lire en boucle|boucle")) is None:
        await _press(b, "escape")
        raise InstantError("I don't see “Loop” in the video's menu.")
    await _click(session, b, line)
    (_repeats.add if way == "on" else _repeats.discard)(where)
    return "It repeats from now on." if way == "on" else "It no longer repeats."


async def _comments(session, b, elements, intent) -> str:
    """They load only when the page gets there."""
    from . import onscreen

    for turn in range(14):
        title = next((e for e in elements if e.get("role") in ("text", "heading", "group") and re.fullmatch(r"(?:[\d.,]+[KM]? )?(?:comments?|commentaires)", _name(e), _I) and isinstance(e.get("y"), (int, float))), None)
        high = (session.ax_frame or (1920, 1080))[1]
        if title is not None and title["y"] < high * 0.45:
            return "Here are the comments."
        far = title["y"] - high * 0.15 if title is not None else high * 0.8
        await b.raw([f"scroll {960 * (session.ax_frame or (1920, 1080))[0] // 1920} {high // 2} 0 {int(min(far, high * 1.5))}"])
        if onscreen.failed(b):
            break
        await asyncio.sleep(0.3)
        after = await onscreen.look(session)
        if turn > 3 and title is None and len(after) == len(elements):
            break
        elements = after
    raise InstantError("I don't find the comments. They may be turned off.")


async def _top(session, b, elements, intent) -> str:
    await _press(b, "home")
    return "Back at the video."


async def _description(session, b, elements, intent) -> str:
    more = next((e for e in elements if e.get("role") == "button" and re.fullmatch(r"(?:\.{3}|…)? ?(?:show )?(?:more|plus|afficher plus)", _name(e), _I) and str(e.get("id") or "") in ("expand", "") and e["w"] >= 4), None)
    if more is None:
        raise InstantError("I don't see the description.")
    if more["y"] > (session.ax_frame or (1920, 1080))[1] - 60:
        await b.raw([f"scroll {more['x']} 500 0 400"])
        await asyncio.sleep(0.4)
        from . import onscreen

        elements = await onscreen.look(session)
        more = next((e for e in elements if e.get("role") == "button" and re.fullmatch(r"(?:\.{3}|…)? ?(?:show )?(?:more|plus|afficher plus)", _name(e), _I) and e["w"] >= 4), more)
    await _click(session, b, more)
    return "Here is the description."


def _creator(elements) -> str:
    for e in elements:
        if e.get("role") == "button" and (m := re.match(r"(?:subscribe to|unsubscribe from|s'abonner [àa]|se d[ée]sabonner de) (.+?)\.?$", _name(e), _I)):
            return m[1]
    return next((_name(e) for e in elements if e.get("role") == "image" and str(e.get("id") or "") == "img" and _name(e)), "")


async def _channel(session, b, elements, intent) -> str:
    who = _creator(elements)
    link = next((e for e in elements if e.get("role") == "link" and who and _name(e).casefold() == who.casefold() and all(isinstance(e.get(k), (int, float)) for k in "xywh") and e["w"] >= 4), None)
    if link is None:
        raise InstantError("I don't see the name of the channel. Scroll up to the video first.")
    await _click(session, b, link)
    return f"Here is {who}."


_BIG = {"K": "thousand", "M": "million", "B": "billion", "k": "thousand", "Md": "billion"}


def _count(words: str) -> str:
    """"1.9M" said in full."""
    return re.sub(r"([\d.,]+) ?(K|M|B|k|Md)\b", lambda m: f"{m[1]} {_BIG[m[2]]}", words)


async def _answer(session, b, elements, intent, what) -> str:
    now, who, title = time_of(elements), _creator(elements), _title_of(elements)
    texts = [_name(e) for e in elements if e.get("role") in ("text", "group", "button")]
    first = lambda pattern: next((m for t in texts if (m := re.search(pattern, t, _I))), None)  # noqa: E731
    if what == "title" and title:
        return f"“{title}”{f' by {who}' if who else ''}."
    if what == "channel" and who:
        fans = first(r"([\d.,]+ ?(?:K|M|B|thousand|million|billion)?) subscribers")
        return f"{who}{f', with {_count(fans[1])} subscribers' if fans else ''}."
    if now and what == "left":
        return f"{spoken(now[1] - now[0]).capitalize()} left."
    if now and what == "long":
        return f"{spoken(now[1]).capitalize()}."
    if now and what == "where":
        return f"At {clock(now[0])} of {clock(now[1])}."
    if what == "views" and (m := first(r"^([\d.,]+ ?(?:K|M|B)?) (?:views|vues)")):
        return f"{_count(m[1])} views."
    if what == "likes" and (m := first(r"like this video along with ([\d.,]+)")):
        return f"{m[1]} likes."
    if what == "subscribers" and (m := first(r"([\d.,]+ ?(?:K|M|B|thousand|million|billion)?) subscribers")):
        return f"{_count(m[1])} subscribers."
    if what == "date" and (m := first(r"^(?:streamed |premiered )?((?:\d+ ?(?:y|mo|w|d|h|min|years?|months?|weeks?|days?|hours?|minutes?)|[A-Z][a-z]{2} \d{1,2}, \d{4})(?: ago)?)$")):
        full = re.sub(r"(\d+) ?(y|mo|w|d|h|min)\b", lambda k: f"{k[1]} {dict(y='year', mo='month', w='week', d='day', h='hour', min='minute')[k[2]]}{'' if k[1] == '1' else 's'}", m[1])
        return f"{full}."
    raise InstantError("I don't see that on this page.")


async def _link(session, b, at_time: bool) -> str:
    """The address of the page in front, to paste anywhere."""
    from . import comfort, onscreen

    elements = await onscreen.look(session)
    where = onscreen.address(elements)
    if not where or " " in where.strip():
        raise InstantError("I don't see the address of this page.")
    url = where if re.match(r"\w+://", where) else "https://" + where
    said = "The link"
    if m := re.search(r"youtube\.com/watch\?(?:.*&)?v=([\w-]{11})", url):
        url, said = f"https://youtu.be/{m[1]}", "The link to this video"
        if at_time and (now := time_of(elements)):
            url, said = f"{url}?t={now[0]}", f"The link to this video at {clock(now[0])}"
    await asyncio.to_thread(comfort.put, url)
    return f"{said} is copied."
