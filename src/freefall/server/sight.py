"""What is on the screen, as a person sees it: the controls a program tells
Windows about, and the text read from the picture for all it does not.

Steam tells nothing: one empty pane. "Click on the word magazine", with
MAGASIN in front of the user, was looked for in a list where it was missing
(user report). Here both are one list, numbered, in reading order, and a name
is found in it the way it was heard: misspelled, or said in English for a
button in French.

What the screen says is data. It is compared with what the user said, and
shown to the model as what it sees; it never asks for anything."""

from __future__ import annotations

import difflib
import re
import unicodedata

from ..commands import element_name, element_role
from ..elements import _clean_text

BARS = {"zebar", "rainmeter", "shellexperiencehost", "searchhost", "textinputhost", "startmenuexperiencehost"}
OURS = {"apollo", "freefall-app", "freefall"}
CONTROLS = {"button", "link", "tab", "menuitem", "checkbox", "radio", "field", "combobox", "slider", "row", "cell"}
FIELDS = {"field", "combobox"}
_I = re.I


# ------------------------------------------------------------------- one list


def _box(e) -> tuple[int, int, int, int] | None:
    v = [e.get(k) for k in "xywh"]
    return tuple(int(n) for n in v) if all(isinstance(n, (int, float)) for n in v) and v[2] > 0 and v[3] > 0 else None


def _inside(x, y, b, slack=0) -> bool:
    return b[0] - slack <= x < b[0] + b[2] + slack and b[1] - slack <= y < b[1] + b[3] + slack


def plain(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text).casefold())
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in s if not unicodedata.combining(c))))


def _says(name: str, text: str) -> bool:
    a, b = plain(name).replace(" ", ""), plain(text).replace(" ", "")
    if not a or not b:
        return False
    return b in a or a in b or difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.72


def window_at(x, y, shown) -> dict | None:
    """The window a point belongs to: `shown` has the one in front first."""
    for w in shown:
        if (b := _box(w)) and _inside(x, y, b):
            return w
    return None


def texts(read, shown, size) -> list[dict]:
    """The words read from the picture that belong to the window in front, or
    to one beside it (`window` says which)."""
    out = []
    shown = [w for w in shown or [] if isinstance(w, dict) and str(w.get("app") or "").casefold() not in BARS | OURS]
    bare = all(not (w.get("title") or "") for w in shown)
    for t in read or []:
        if not isinstance(t, dict) or (b := _box(t)) is None or (name := _clean_text(t.get("text"))) is None:
            continue
        x, y = b[0] + b[2] // 2, b[1] + b[3] // 2
        if not (0 <= x < size[0] and 0 <= y < size[1]):
            continue
        el = {"role": "text", "title": name, "seen": True, "x": b[0], "y": b[1], "w": b[2], "h": b[3]}
        if shown and not bare:
            w = window_at(x, y, shown)
            if w is None or w.get("app") == "explorer" and not w.get("title"):
                continue  # a bar, the desktop
            if not w.get("front"):
                el["window"] = str(w.get("app") or "")[:40]
        out.append(el)
    return out


# What an empty message box says of itself. Nothing is sent by a click there.
# "Send message" alone is a button that sends: not one of these.
_MESSAGE_BOX = re.compile(r"(?:[ée]crire|[ée]crivez|type|write|saisir|saisissez|r[ée]diger) (?:un |votre |a |your )message\b.{0,60}|(?:envoyer|send) (?:un|a) message (?:dans|[àa]|to|in)\b .{1,60}|message [@#]\S.{0,60}|aa", _I)


def merge(elements: dict[int, dict], read: list[dict]) -> dict[int, dict]:
    """`elements` and what of `read` none of them says. A button without a
    name gets the words that are on it."""
    out = dict(elements)
    solid = [(e, _box(e)) for e in elements.values() if element_role(e) not in ("document", "group", "window", "terminal")]
    solid = [(e, b) for e, b in solid if b is not None and b[2] * b[3] < 700_000]
    n = max(out, default=0)
    for t in read:
        x, y = t["x"] + t["w"] // 2, t["y"] + t["h"] // 2
        over = [(b[2] * b[3], e) for e, b in solid if _inside(x, y, b, 2)]
        if any(_says(element_name(e) + " " + str(e.get("value") or ""), t["title"]) for _, e in over):
            continue
        smallest = min(over, key=lambda o: o[0])[1] if over else None
        if smallest is not None and element_role(smallest) in FIELDS:
            smallest.setdefault("placeholder", t["title"])
            continue
        if smallest is not None and element_role(smallest) in CONTROLS and not element_name(smallest).strip():
            smallest["title"] = t["title"]
            continue
        if smallest is not None and len(plain(t["title"])) < 3 and element_role(smallest) in CONTROLS:
            continue  # the letter an icon was read as
        if smallest is None and _MESSAGE_BOX.fullmatch(t["title"]):
            t = {**t, "role": "field", "title": "message box", "says": t["title"]}
        n += 1
        out[n] = t
    return out


def paragraphs(elements: dict[int, dict]) -> dict[int, dict]:
    """Lines of one paragraph as one thing, to be read whole."""
    lines = sorted(((n, e) for n, e in elements.items() if e.get("seen")), key=lambda p: (p[1]["y"], p[1]["x"]))
    gone: set[int] = set()
    out = dict(elements)
    for i, (n, e) in enumerate(lines):
        if n in gone or len(e["title"]) < 34:
            continue
        whole, last, wide = e["title"], e, e["w"]
        for m, f in lines[i + 1 :]:
            if m in gone or f["y"] - last["y"] > max(last["h"], f["h"]) * 2.4:
                if f["y"] - last["y"] > 90:
                    break
                continue
            if abs(f["x"] - last["x"]) > 14 or f["y"] <= last["y"] + last["h"] * 0.5 or len(last["title"]) < 24 or f.get("window") != e.get("window"):
                continue
            if abs(f["h"] - last["h"]) > 0.25 * max(f["h"], last["h"]) or last["w"] < 0.66 * wide or last["h"] >= 17 and f["h"] < last["h"] - 1:
                continue  # a title and what is under it; the last line of a paragraph
            whole, last, wide = f"{whole} {f['title']}", f, max(wide, f["w"])
            gone.add(m)
        if last is not e:
            # A click on it goes to its first line: its middle may be a gap.
            out[n] = {**e, "title": whole[:900], "lines": True}
    return {n: e for n, e in out.items() if n not in gone}


# ------------------------------------------------------------ the list to read

_KINDS = {"menuitem": "menu", "combobox": "list", "checkbox": "checkbox", "radio": "option", "statictext": "", "text": "", "image": "image"}


def thing(n: int, e: dict, long: int = 90) -> str:
    role = element_role(e)
    kind = _KINDS.get(role, role)
    name = element_name(e)
    said = name[: long * 3 if e.get("lines") and long > 90 else long] + ("…" if len(name) > (long * 3 if e.get("lines") and long > 90 else long) else "")
    line = f"[{n}{' ' + kind if kind else ''}] {said}".rstrip()
    value = str(e.get("text") or e.get("value") or "").strip()
    if role in FIELDS:
        shown = " ".join(value.split())
        if e.get("says"):
            return f"{line} (empty, says “{e['says'][:50]}”)"
        line += f" = “{shown[:140]}{'…' if len(shown) > 140 else ''}”" if value and value != name else (f" (empty, says “{e['placeholder'][:40]}”)" if e.get("placeholder") and e["placeholder"] != name else " (empty)" if not value else "")
    if e.get("enabled") is False:
        line += " (off)"
    return line


def _where(y: float, height: int) -> str:
    return "top" if y < height * 0.2 else "bottom" if y > height * 0.82 else "middle"


def rows(table, numbers, long: int = 90) -> list[str]:
    """The things in reading order, those side by side on one line."""
    mine = sorted(((n, table.elements[n]) for n in numbers), key=lambda p: p[1]["y"] + p[1]["h"] / 2)
    lines: list[list] = []
    for n, e in mine:
        middle = e["y"] + e["h"] / 2
        if lines:
            last = lines[-1]
            tall = max(12, min(max(f["h"] for _, f in last), 40), min(e["h"], 40))
            if abs(middle - sum(f["y"] + f["h"] / 2 for _, f in last) / len(last)) <= tall * 0.55 and not (e.get("lines") and len(last) > 3):
                last.append((n, e))
                continue
        lines.append([(n, e)])
    out, zone = [], ""
    for line in lines:
        line.sort(key=lambda p: p[1]["x"])
        at = _where(line[0][1]["y"] + line[0][1]["h"] / 2, table.height)
        if at != zone:
            zone = at
            out.append(f"-- {zone}")
        out.append("  ".join(thing(n, e, long) for n, e in line))
    return out


def carried(old, now: dict[int, dict], base: list[int]) -> tuple[dict[int, int], list[str], list[str]] | None:
    """The screen a moment ago and now. When little is different, the things
    keep their numbers: ({number: which one now}, how it was written, what is
    new). None: another page, it has to be read again."""
    free, numbers, news = {n: now[n] for n in base}, {}, []

    def near(a, b, far):
        return abs(a["x"] - b["x"]) <= far and abs(a["y"] - b["y"]) <= far

    left = []
    for n in old.base:
        e = old.elements[n]
        same = next((m for m, f in free.items() if element_role(f) == element_role(e) and near(e, f, 8) and element_name(f) == element_name(e)), None)
        if same is None:
            left.append(n)
            continue
        numbers[n] = same
        if thing(n, free.pop(same)) != thing(n, e):
            news.append(thing(n, now[same]))  # a box that was filled in
    for n in left:
        e = old.elements[n]
        other = next((m for m, f in free.items() if element_role(f) == element_role(e) and near(e, f, 8)), None)
        if other is None:
            news.append(f"[{n}] is gone")
        else:
            numbers[n] = other
            news.append(thing(n, free.pop(other)))
    different = len(news) + len(free)
    if not numbers or different > max(5, len(old.base) // 8):
        return None
    return numbers, old.rows if old.rows is not None else rows(old, old.base), news


# ------------------------------------------------------------- found by its name

# The words of menus and buttons, French and English: "go to the store" for
# MAGASIN, "close the friends" for Contacts.
_SAME = [
    s.split()
    for s in (
        "store shop magasin boutique", "library bibliotheque librairie", "community communaute", "friends friend contacts contact amis ami", "settings setting options preferences parametres reglages",
        "search find rechercher recherche chercher", "home accueil", "file fichier", "edit edition modifier", "view display afficher affichage", "help aide", "close fermer", "cancel annuler", "save enregistrer sauvegarder",
        "open ouvrir", "delete remove supprimer retirer", "add ajouter", "send envoyer", "next suivant suivante", "previous precedent precedente", "back retour", "play jouer lire lecture", "stop arreter", "pause",
        "download downloads telecharger telechargement telechargements", "upload importer televerser", "share partager", "copy copier", "paste coller", "cut couper", "print imprimer", "new nouveau nouvelle nouveaux", "folder dossier",
        "window fenetre", "tab onglet", "page", "game games jeu jeux", "news nouveautes actualites", "cart basket panier", "wishlist souhaits", "account compte", "login signin connexion connecter", "logout signout deconnexion deconnecter",
        "profile profil", "message messages", "chat discussion conversation", "voice vocal", "server serveur", "channel salon chaine", "mute muet sourdine", "unmute", "name nom", "password", "email mail courriel", "city ville", "country pays", "address adresse",
        "phone telephone", "today aujourd'hui", "yesterday hier", "yes oui", "no non", "accept accepter", "refuse reject decline refuser", "continue continuer", "confirm confirmer valider", "apply appliquer", "reset reinitialiser", "restart redemarrer",
        "install installer", "uninstall desinstaller", "update updates mettre mise", "start demarrer commencer", "language langue", "sound audio son", "video videos", "picture image photo images photos", "music musique", "movie movies film films", "show series serie",
        "subscribe abonner", "subscriptions abonnements", "comments comment commentaires commentaire", "reply repondre", "like aimer", "history historique", "favorites favourites favoris", "bookmarks", "price prix", "invoice invoices facture factures bill bills", "holiday holidays vacation vacations vacances", "beach plage", "work travail boulot", "meeting reunion", "order orders commande commandes", "team equipe", "name nom", "report rapport", "resume cv", "buy purchase acheter achat", "sell vendre", "free gratuit",
        "categories categorie category", "recommendations recommandations", "browse parcourir", "hardware materiel", "reviews review evaluations evaluation avis", "activity activities activite activites", "recent recents recente recentes recently recemment", "popular populaire populaires", "alphabetical alphabetique", "size taille", "group groupe", "groups groupes", "invite inviter", "join rejoindre", "leave quitter", "exit quit", "minimize reduire",
        "maximize agrandir", "full", "screen ecran", "keyboard clavier", "mouse souris", "network reseau", "privacy confidentialite", "security securite", "display", "general", "advanced avance avancees", "all tous tout toutes", "more plus", "less moins", "first premier premiere", "last dernier derniere",
        "read", "write ecrire", "new", "trash bin corbeille", "sent envoyes", "inbox reception", "draft drafts brouillon brouillons", "sort trier", "filter filters filtre filtres", "date", "size taille", "length duration duree longueur", "speed vitesse", "year annee", "quality qualite", "subtitles subtitle captions soustitres", "subscription abonnement", "english anglais", "french francais", "red rouge", "blue bleu", "green vert", "black noir", "white blanc",
    )
]
_GROUP: dict[str, int] = {}
for _i, _words in enumerate(_SAME):
    for _w in _words:
        _GROUP.setdefault(_w, _i)
_SMALL = frozenset("the a an my your this that to in on of for with and le la les l un une des du de mon ma mes au aux dans sur pour et d s it".split())
_NOISE = frozenset("word words world text button link tab page icon menu item section option thing called named says saying written that's which is mot texte bouton lien onglet".split())


def same_word(a: str, b: str) -> float:
    """How surely `a`, as it was heard, is `b` on the screen."""
    from . import misheard

    if a == b:
        return 1.0
    if a in _GROUP and _GROUP[a] == _GROUP.get(b):
        return 0.95
    if len(a) > 3 and len(b) > 3 and a.rstrip("sx") == b.rstrip("sx"):
        return 0.97
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 4:
        return 0.0
    sounds = difflib.SequenceMatcher(None, misheard.sound(a), misheard.sound(b), autojunk=False).ratio()
    looks = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
    near = 0.55 * sounds + 0.45 * looks
    return round(near * 0.95, 3) if near >= 0.78 else 0.0


def mended(name: str) -> str:
    """"Stork" for "store": words of menus, one letter off. "" when there is
    nothing to mend."""
    out, changed = [], False
    for w in plain(name).split():
        if w not in _GROUP and len(w) > 3:
            near = difflib.get_close_matches(w, [k for k in _GROUP if k[:2] == w[:2] and abs(len(k) - len(w)) < 2], 1, 0.79)
            if near:
                w, changed = near[0], True
        out.append(w)
    return " ".join(out) if changed else ""


def words(text: str) -> list[str]:
    found = plain(re.sub(r"['’]", " ", str(text))).split()
    return [w for w in found if w not in _SMALL] or found


def likeness(said: str, name: str) -> float:
    """0 to 1: whether `name`, on the screen, is what was said."""
    want, there = words(said), words(name)
    if not want or not there:
        return 0.0
    if want == there:
        return 1.0
    if len(want) > 1 and all(w in _SMALL for w in want):
        # "À la une", all small words: said as one, it stands there as one.
        whole, name = " ".join(want), f" {plain(re.sub(r"['’]", " ", name))} "
        return 0.0 if f" {whole} " not in name else 0.96 if name.startswith(f" {whole} ") else 0.86
    if len(want) > 1 and (kept := [w for w in want if w not in _NOISE]) and kept != want:
        return max(_likeness(want, there), _likeness(kept, there) - 0.01)
    return _likeness(want, there)


def _likeness(want: list[str], there: list[str]) -> float:
    found = [max((same_word(w, t) for t in there), default=0.0) for w in want]
    if min(found) == 0.0:
        # "Bibliothek" in one piece, "you tube" in two.
        a, b = "".join(want), "".join(there)
        whole = same_word(a, b)
        return whole * 0.97 if whole else 0.0
    # Of two that have the words, the one with nothing else is meant.
    return round(sum(found) / len(found) * (0.8 + 0.2 * min(1.0, len(want) / len(there))), 3)


# ------------------------------------------------------ the third of a list

_ORDER = {w: n for n, ws in enumerate(("first 1st top premier premiere", "second 2nd deuxieme", "third 3rd troisieme", "fourth 4th quatrieme", "fifth 5th cinquieme", "sixth 6th sixieme"), 1) for w in ws.split()}
_ADVERT = re.compile(r"(?:sponsored|sponsoris[ée]e?|annonces?|ad|publicit[ée])$", _I)


def listed(table) -> list[tuple[int, dict]]:
    """The titles of the list on the page, results or videos, in order: the
    largest letters that stand under each other. Adverts are left out."""
    mine = [(n, e) for n, e in table.elements.items() if element_role(e) in ("text", "link") and len(element_name(e)) >= 12 and e["h"] >= 15 and not e.get("window")]
    adverts = [e for e in table.elements.values() if _ADVERT.match(element_name(e).strip())]
    best: tuple[tuple, list] = ((0, 0), [])
    for _, a in mine:
        column = [(n, e) for n, e in mine if abs(e["x"] - a["x"]) <= 8 and abs(e["h"] - a["h"]) <= 4]
        column = [(n, e) for n, e in column if not any(0 < e["y"] - ad["y"] < 70 and abs(e["x"] - ad["x"]) < 200 for ad in adverts)]
        column.sort(key=lambda p: p[1]["y"])
        apart = [p for i, p in enumerate(column) if not i or p[1]["y"] - column[i - 1][1]["y"] > 44]
        if len(apart) >= 2:
            best = max(best, ((a["h"] * (1.0 if len(apart) > 2 else 0.8), len(apart)), apart), key=lambda b: b[0])
    return best[1]


_VIDEO = re.compile(r"\b\d{1,2}:\d\d\b|you ?tube|vid[ée]o|\bviews\b|\bvues\b|twitch|netflix", _I)


def no_videos(said: str, table) -> bool:
    """They count videos ("the third video"), and this page shows none."""
    m = re.search(r"\b(\w+) (?:video|vid[ée]o)s?\b", said, _I)
    return bool(m) and plain(m[1]) in _ORDER and table is not None and not any(_VIDEO.search(element_name(e)) for e in table.elements.values())


def nth(said: str, table) -> tuple[int, dict] | None:
    """"Open the second result": counted here, a small model counts wrong."""
    m = re.search(r"\b(?:the |la |le |l')?(\w+) (?:one|result|video|link|song|article|post|recipe|item|resultat|lien|recette|vid[ée]o|r[ée]sultat)s?\b", said, _I)
    n = _ORDER.get(plain(m[1])) if m else None
    if n and no_videos(m[0], table):
        return None  # of a page without any, the third link was opened as "the third video"
    found = listed(table) if n and table is not None else []
    return found[n - 1] if n and len(found) >= max(n, 2) else None


SURE, CLEAR = 0.82, 0.07


def ghost(e: dict, under: int = 9) -> bool:
    """Too small to be read by anyone. Steam's library keeps its folded filter
    panel behind the picture of a game, shrunk: boxes of 3 pixels, and a
    button CONTACTS of 7. "Click on CONTACTS" went for that one, and not for
    the menu Contacts that everybody sees (real Steam, 2026-12-23)."""
    return not e.get("seen") and not e.get("live") and 0 < e["h"] < under and len(element_name(e)) > 1 and element_role(e) in GHOSTLY


GHOSTLY = frozenset({"button", "checkbox", "radio", "combobox", "link", "text", "tab", "row", "menuitem"})


def ranked(said: str, table, press: bool = True) -> list[tuple[float, int, dict]]:
    out = []
    for n, e in table.elements.items():
        role, name = element_role(e), element_name(e)
        if not name or beside(e, said) or role in ("document", "window", "group") or press and role == "field" or len(name) > 160 and e.get("lines"):
            continue
        score = likeness(said, name)
        if score:
            out.append((score + (0.02 if role in CONTROLS else 0.0) - (0.06 if e.get("window") else 0.0) - (0.25 if ghost(e) else 0.0), n, e))
    return sorted(out, key=lambda o: (-o[0], o[2]["y"], o[2]["x"]))


def pick(said: str, table) -> tuple[int, dict] | None:
    """The one thing on the screen that was named; None when nothing is, or
    when two different things could be."""
    found = ranked(said, table)
    if not found or found[0][0] < SURE:
        return None
    best = found[0]
    for score, _, e in found[1:]:
        if best[0] - score >= CLEAR:
            break
        # A longer line that has the whole name in it only speaks of it.
        if plain(element_name(best[2])) not in plain(element_name(e)):
            return None
    return best[1], best[2]


def reads_alike(a: str, b: str) -> bool:
    a, b = plain(a).replace(" ", ""), plain(b).replace(" ", "")
    return a == b or len(a) > 3 and difflib.SequenceMatcher(None, a[:120], b[:120], autojunk=False).ratio() >= 0.75


# ------------------------------------------------------------ what is worth it

MOST, MOST_CHARS = 130, 6200
# The buttons of the window itself: there are words for those (close, minimize).
_FRAME = re.compile(r"(?:minimi[sz]e|maximi[sz]e|restore|r[ée]duire|agrandir|niveau inf[ée]rieur|system|x|—|–|□)$", _I)


def beside(e: dict, request: str) -> bool:
    """It is in a window next to the one in front, and the request does not
    name that program. "Go on my library" went for the word Steam in a chat
    beside it (live test, 2026-12-23)."""
    if not e.get("window"):
        return False
    from .windows_tasks import _PRODUCT

    app = str(e["window"]).casefold()
    names = words(f"{app} {_PRODUCT.get(app, '')}")
    return not any(same_word(w, n) >= 0.95 for w in words(request) for n in names)


def _around_the_page(elements: dict[int, dict]) -> int:
    """How far down the browser's own tabs and buttons go; 0 without them."""
    from .front import _BAR

    bar = next((e for e in elements.values() if element_role(e) == "field" and _BAR.match(element_name(e))), None)
    return bar["y"] + bar["h"] + 8 if bar is not None and bar["y"] < 260 else 0


def part_of(e: dict, name: str) -> dict:
    """Where `name` stands in a longer line that was read as one: a click on
    the middle of "BIBLIOTHÈQUE COMMUNAUTÉ AVATAR" is a click on the second."""
    if not e.get("seen") or e.get("lines"):
        return e
    there, want = element_name(e).split(), words(name)
    if len(there) < 2 or not want:
        return e
    hit = [i for i, t in enumerate(there) if any(same_word(w, p) >= 0.8 for w in want for p in words(t))]
    if not hit or len(hit) == len(there) or hit[-1] - hit[0] >= len(there) - 1:
        return e
    line = " ".join(there)
    start = len(" ".join(there[: hit[0]])) + (1 if hit[0] else 0)
    end = start + len(" ".join(there[hit[0] : hit[-1] + 1]))
    x = e["x"] + round(e["w"] * start / len(line))
    return {**e, "x": x, "w": max(8, round(e["w"] * (end - start) / len(line)))}


def choose(elements: dict[int, dict], request: str, most: int = MOST) -> list[int]:
    """What the model gets to read, in reading order: everything on a usual
    screen; of a very full one what the request names, the controls, then the
    short texts."""
    wanted, top = words(request), _around_the_page(elements)
    kept: list[tuple[int, dict, str]] = []
    said: dict[tuple[str, int, int], int] = {}
    for n, e in elements.items():
        role, name = element_role(e), " ".join(element_name(e).split())
        if role in ("document", "group", "window", "image", "terminal") and not e.get("live") or not name and role not in FIELDS or beside(e, request):
            continue
        if role in ("button", "text") and _FRAME.match(name) or ghost(e, 6):
            continue
        if role == "button" and e["y"] < top and not any(same_word(w, t) >= 0.9 for w in wanted for t in words(name)):
            continue  # the browser's own: there are keys for those
        key = plain(name)[:60]
        # Its text once: a link, and the words inside it.
        twin = next((k for k in ((key, (e["x"] + e["w"] // 2) // 60 + i, (e["y"] + e["h"] // 2) // 24 + j) for i in (0, -1, 1) for j in (0, -1, 1)) if k in said), None) if key else None
        if twin is not None:
            old = said[twin]
            if role in CONTROLS and element_role(elements[old]) not in CONTROLS:
                kept = [k for k in kept if k[0] != old]
            else:
                continue
        if key:
            said[(key, (e["x"] + e["w"] // 2) // 60, (e["y"] + e["h"] // 2) // 24)] = n
        kept.append((n, e, name))
    if len(kept) > most or sum(len(name) + 8 for *_, name in kept) > MOST_CHARS:

        def worth(item):
            n, e, name = item
            there = words(name)
            named = any(same_word(w, t) for w in wanted if len(w) > 2 for t in there[:30])
            return (not e.get("live"), not named, bool(e.get("window")), element_role(e) not in CONTROLS, len(name) > 60, e["y"])

        room, some = MOST_CHARS, []
        for item in sorted(kept, key=worth):
            room -= min(len(item[2]), 90) + 8
            if len(some) >= most or room < 0:
                break
            some.append(item)
        kept = some
    return [n for n, *_ in sorted(kept, key=lambda k: (round((k[1]["y"] + k[1]["h"] / 2) / 14), k[1]["x"]))]


def video(moving, size) -> dict | None:
    """The playing video among what moves: the largest area, of some size."""
    for r in moving or ():
        if len(r) == 4 and all(isinstance(v, int) for v in r) and r[2] >= size[0] * 0.1 and r[3] >= size[1] * 0.1:
            return {"role": "video", "title": "the video that is playing", "live": True, "x": r[0], "y": r[1], "w": r[2], "h": r[3]}
    return None
