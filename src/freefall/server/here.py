"""Plain requests about a control in the window in front, without the model.

"Type Paris in the city field", "clear the email field", "replace the name
with Bob", "tick the newsletter box", "add the blue mug to my cart": the
window's own list (server/front.py) says which control is meant, and the field
is read back afterwards. The planner took three to nine turns of four seconds
for these and often did them wrong.

Only when exactly one control fits. Anything else goes to the planner.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace

from ..commands import element_name, element_role
from . import misheard

_I = re.I
_LEAD = (
    r"(?:(?:okay|ok|so|please|now|then|just|alright|hey|freefall|apollo|can you|could you|would you|will you|i want you to|i need you to|go ahead and"
    r"|bon|alors|donc|tu peux|peux[- ]tu|je veux que tu|est[- ]ce que tu peux|s'il te pla[iî]t)[\s,]+)*"
)
_THE = r"(?:the |my |this |that |a |an |le |la |les |l'|mon |ma |mes |ce |cette )?"
_BOX = r"(?: (?:text ?)?(?:field|box|bar|input|area|champ|case|zone))"
_TEXT = r"(?P<text>\"[^\"\r\n]{1,300}\"|.{1,300}?)"
_NAME = r"(?P<field>[^\"]{1,48}?)"
_END = r"(?: please| for me| s'il te pla[iî]t)*[\s.!?]*"


_PLACES = (
    r"conversations?|convos?|convoys?|converse|conversion|chats?|group(?: chats?)?|channels?|servers?|dms?|threads?|rooms?|messages?|e-?mails?|contacts?|playlists?|albums?|projects?|documents?|discussions?"
    r"|sections?|categor(?:y|ies)|posts?|articles?|salons?|serveurs?|groupes?|fils?|projets?|cat[ée]gories?"
)


def _full(pattern: str) -> re.Pattern:
    return re.compile(rf"{_LEAD}{pattern}{_END}", _I)


# (what, pattern): "add" keeps what the field holds, "set" replaces it.
_WRITES = (
    ("set", _full(rf"(?:fill(?: in| out)?|remplis|compl[èe]te) {_THE}{_NAME}{_BOX}? (?:with|avec|par) {_TEXT}")),
    ("set", _full(rf"(?:change|set|update|edit|modifie|mets) {_THE}(?:text (?:in|of) (?:the )?)?{_NAME}{_BOX}? (?:to|as|[àa]|en|pour|par) {_TEXT}")),
    ("replace", _full(rf"(?:replace|change|swap|remplace) {_THE}{_NAME}{_BOX}? (?:with|by|for|par|avec) {_TEXT}")),
    ("set", _full(rf"(?:enter|put|entre|mets) {_TEXT} (?:in|into|inside|as|on|dans|comme) {_THE}{_NAME}{_BOX}?")),
    ("set", _full(rf"(?:write|type|enter|put|[ée]cris|entre|mets) (?:my|the|mon|ma|le|la|l') ?{_NAME} (?:as|comme) {_TEXT}")),
    ("add", _full(rf"(?:type|write|add|tape|[ée]cris|ajoute) {_TEXT} (?:in|into|inside|on|to|dans|sur|[àa]) {_THE}{_NAME}{_BOX}?")),
    ("set", _full(rf"(?:erase|clear|delete|remove|efface|vide|supprime) {_THE}{_NAME}{_BOX}? (?:and|then|and then|et|puis) (?:write|type|put|enter|say|[ée]cris|tape|mets) {_TEXT}(?: instead| [àa] la place)?")),
    ("copy", _full(rf"(?:copy|copie) (?:the text (?:in|of) )?{_THE}{_NAME}{_BOX}?")),
    ("clear", _full(rf"(?:clear|empty|erase|blank|vide|efface) (?:out )?(?:the text (?:in|of) )?{_THE}{_NAME}{_BOX}?")),
    ("clear", _full(rf"(?:delete|remove|supprime|enl[èe]ve) (?:everything|all(?: the text)?|the text|what's|le texte|tout) (?:in|from|inside|dans|de) {_THE}{_NAME}{_BOX}?")),
)  # fmt: skip
_PRESS = _full(
    r"(?P<verb>(?:left )?click(?: on)?|press(?: on)?|tap(?: on)?|hit|push|tick|check|untick|uncheck|toggle|select|choose|pick|open(?: up)?|go (?:back )?(?:in(?:to|side)?|to|on)|enter|join|show me|clique(?: sur)?|appuie(?: sur)?|coche|d[ée]coche"
    rf"|s[ée]lectionne|choisis|ouvre|va(?:s)? (?:sur|dans|[àa])|(?:r?entre) dans) {_THE}(?P<name>.{{1,60}}?)(?P<kind> (?:button|link|check ?box|box|tab|option|icon|menu|page|item|bouton|lien|case|onglet|{_PLACES}))?"
)
# "The conversation called Quiet Corner", "my chat with Sarah": Quiet Corner
# and Sarah are what the screen shows (user report).
_CALLED = re.compile(
    rf"^(?P<verb>{_LEAD}[^\W\d_]+(?: (?:up|on|in|into|inside|to|back to|me|sur|dans|[àa]))?) (?:(?:the|my|this|that|a|la|le|ma|mon|une?) |l')?(?:{_PLACES})"
    r"(?:,? (?:that is |that's |which is |qui est )?(?:called|named|titled|labell?ed|with|qui s'appelle|appel[ée]e?|nomm[ée]e?|intitul[ée]e?|avec|de),?)? (?P<name>[^\s\"].{0,58}?)[\s.!?]*$",
    _I,
)
_SMALL = frozenset(
    "the a an my your this that to in on of for with into and me it le la les un une des du de mon ma mes ce cette au aux dans sur pour avec et moi l d".split()
)
# "La page des commandes" is the "commandes page".
_KIND_FIRST = re.compile(
    r"^(?P<verb>(?:ouvre|va (?:sur|[àa])|clique(?: sur)?|appuie(?: sur)?|s[ée]lectionne|choisis) )(?:la |le |l')(?P<kind>page|onglet|bouton|lien|menu|case)"
    r"(?: des?| du| de la| de l'| d')? ?(?!pr[ée]c|suiv|d'avant|d'accueil)(?P<name>[^\"]{2,50}?)[\s.!?]*$",
    re.I,
)
_MORE = re.compile(r"\b(?:and|then|after|before|until|unless|except|not|without|never|every|all|each|both|et|puis|ensuite|tous|toutes|chaque|sans|pas)\b|n't\b|[;]", _I)
# "Accept all", "mark all as read": a button's own name. Pressed only when a
# button is called exactly that.
_ALL = re.compile(r"\b(?:accept|reject|allow|decline|refuse|select|deselect|clear|show|see|view|expand|collapse|mark|play|shuffle|tout) (?:all|accepter|refuser)\b", _I)
_SECRET = re.compile(r"\b(?:password|passcode|pin|cvv|card number|security code|mot de passe|code secret)\b", _I)
_VAGUE = re.compile(r"^(?:it|this|that|something|anything|here|there|text|words?|one|ça|cela|quelque chose|ici|first|second|third|last|next|premi.*|derni.*)$", _I)
# "Write a poem about cats", "type my name", "enter today's date": what to
# write is described, not said. Quotes make it exact.
_DESCRIBED = re.compile(r"^(?:an?|some|my|your|his|her|their|our|the|today'?s?|tomorrow'?s?|what|whatever|how|random|un|une|des|du|mon|ma|mes|ton|ta|votre|le|la|les)\b", _I)
FIELDS = ("field", "combobox", "document")
PRESSED = ("button", "link", "checkbox", "radio", "menuitem", "tab")
ROWS = ("row", "cell")


_SEARCH = _full(
    rf"(?:search|look|find|cherche|recherche)(?: for| up)? {_TEXT} (?:in|on|inside|within|dans|sur) (?:this|the|that|my|here|ce|cet|cette|le|la)(?: (?:shop|store|site|web ?site|page|app|window|list|boutique|magasin|liste|fen[êe]tre))?"
)
_CHOOSE = _full(rf"(?:choose|select|pick|choisis|s[ée]lectionne) {_TEXT} (?:as|for|in|from|on|comme|pour|dans) {_THE}{_NAME}(?: (?:list|menu|drop ?down|field|box|liste|champ))?")
_AND = re.compile(r"\s*(?:,\s*(?:and then|and|then|et puis|et|puis)?|\b(?:and then|and|then|et puis|et|puis|ensuite)\b)\s+(?=(?:[^\"]*\"[^\"]*\")*[^\"]*$)", _I)
_VERB = re.compile(rf"{_LEAD}([\w'-]+)\s", _I)
_TO = re.compile(r"\s(?:to|in|into|on|from|as|dans|sur|au)\s[^\"]{2,40}$", _I)


@dataclass
class Step:
    line: str
    element: dict
    done: str  # what to say once it is
    holds: str | None = None  # what the field shows afterwards
    then: str | None = None  # the lines after it


_DIGITS = dict(zip("0123456789", "zero one two three four five six seven eight nine".split()))


def words(text: str) -> list[str]:
    s = unicodedata.normalize("NFKD", text.casefold().replace("'", " ").replace("’", " "))
    s = "".join(c for c in s if not unicodedata.combining(c))
    # A calculator calls its keys "Five" and "Plus".
    found = [_DIGITS.get(w, w) for w in re.findall(r"[^\W_]+", s)]
    # "Message number 3" is "Message 3".
    found = [w for w, after in zip(found, [*found[1:], ""]) if not (w in ("number", "numero", "no") and (after.isdigit() or after in _DIGITS.values()))]
    return [w for w in found if w not in _SMALL] or found


# A French request, an English page: the common words of forms and menus.
_ENGLISH = {
    "ville": "city", "pays": "country", "nom": "name", "adresse": "address", "recherche": "search", "chercher": "search", "telephone": "phone",
    "commande": "orders", "commandes": "orders", "panier": "cart", "parametres": "settings", "reglages": "settings", "compte": "account", "aide": "help",
    "accueil": "home", "enregistre": "save", "enregistrer": "save", "sauvegarde": "save", "annule": "cancel", "annuler": "cancel", "courriel": "email",
    "titre": "title", "sujet": "subject", "objet": "subject", "fermer": "close", "suivant": "next", "suivante": "next", "precedent": "previous",
    "precedente": "previous", "ajoute": "add", "ajouter": "add", "rouge": "red", "rouges": "red", "bleu": "blue", "bleue": "blue", "bleues": "blue",
    "bleus": "blue", "vert": "green", "verte": "green", "verts": "green", "vertes": "green", "telecharger": "download", "partager": "share",
    "messages": "messages", "connexion": "login", "france": "france", "allemagne": "germany", "japon": "japan",
    "bibliotheque": "library", "magasin": "store", "boutique": "store", "communaute": "community", "nouveau": "new", "nouvelle": "new", "nouveaux": "new", "supprimer": "delete", "effacer": "delete", "corbeille": "trash", "ouvrir": "open", "modifier": "edit", "edition": "edit", "fichier": "file", "fichiers": "files",
    "dossier": "folder", "dossiers": "folders", "affichage": "view", "afficher": "show", "masquer": "hide", "muet": "mute", "sourdine": "mute", "envoyer": "send", "repondre": "reply", "appeler": "call", "appel": "call", "raccrocher": "hang up", "amis": "friends", "ami": "friend", "salon": "channel", "salons": "channels", "serveur": "server", "serveurs": "servers",
    "rechercher": "search", "retour": "back", "avancer": "forward", "reprendre": "resume", "lire": "play", "lecture": "play", "jouer": "play", "installer": "install", "desinstaller": "uninstall", "acheter": "buy", "gratuit": "free", "souhaits": "wishlist", "telechargements": "downloads", "telecharge": "download", "gerer": "manage", "utilisateur": "user",
    "utilisateurs": "users", "profil": "profile", "langue": "language", "imprimer": "print", "copier": "copy", "coller": "paste", "couper": "cut", "renommer": "rename", "proprietes": "properties", "outils": "tools", "fenetre": "window", "onglet": "tab", "historique": "history", "favoris": "favorites", "image": "picture", "images": "pictures", "couleur": "color",
    "couleurs": "colors", "police": "font", "taille": "size", "gras": "bold", "accepter": "accept", "refuser": "refuse", "confirmer": "confirm", "valider": "confirm", "continuer": "continue", "terminer": "finish", "quitter": "quit", "deconnexion": "log out", "deconnecter": "log out", "abonner": "subscribe", "abonnements": "subscriptions", "commentaires": "comments",
    "commentaire": "comment", "partage": "share", "actualiser": "refresh", "reinitialiser": "reset", "appliquer": "apply", "choisir": "choose", "selectionner": "select", "tout": "all", "toutes": "all", "tous": "all", "aucun": "none", "applications": "apps", "installees": "installed", "systeme": "system", "reseau": "network", "ecran": "screen", "son": "sound", "joindre": "attach",
    "publicite": "ad", "signaler": "report", "bloquer": "block", "membres": "members", "prive": "private", "prives": "private", "epingles": "pinned", "conversation": "conversation", "trier": "sort", "filtrer": "filter", "succes": "achievements", "jeux": "games", "jeu": "game", "actualites": "news", "promotions": "deals", "offres": "deals",
    "classer": "sort", "tri": "sort", "duree": "duration", "longueur": "length", "largeur": "width", "hauteur": "height", "annee": "year", "sortie": "release", "abonnement": "subscription", "facturation": "billing", "facture": "invoice", "factures": "invoices",
    "paiement": "payment", "paiements": "payments", "controle": "controls", "soustitres": "subtitles", "vitesse": "speed", "qualite": "quality", "anglais": "english", "francais": "french", "allemand": "german", "espagnol": "spanish", "japonais": "japanese",
    "lecteur": "player", "securite": "security", "confidentialite": "privacy", "apparence": "appearance", "clair": "light", "sombre": "dark", "sons": "sounds", "micro": "microphone", "recents": "recent", "recente": "recent", "activite": "activity", "activites": "activities", "recentes": "recent", "populaires": "popular",
    "auteur": "author", "pseudo": "nickname", "dernier": "last", "derniere": "last", "premier": "first", "premiere": "first", "deplacer": "move", "dupliquer": "duplicate", "aligner": "align", "grille": "grid", "liste": "list", "calque": "layer", "calques": "layers",
    "pinceau": "brush", "gomme": "eraser", "remplir": "fill", "forme": "shape", "formes": "shapes", "clavier": "keyboard", "souris": "mouse", "raccourcis": "shortcuts", "demarrage": "startup", "alimentation": "power", "veille": "sleep", "luminosite": "brightness",
    "fond": "background", "bureau": "desktop", "taches": "tasks", "barre": "bar", "autoriser": "allow", "activer": "enable", "desactiver": "disable", "stockage": "storage", "sauvegardes": "saves", "amitie": "friendship", "avis": "reviews", "prix": "price", 
}  # fmt: skip
_PHRASES = {
    "plus": "More options", "en savoir plus": "Learn more", "passer": "Skip", "ignorer": "Skip", "mettre en pause": "Pause", "mettre a jour": "Update", "liste de souhaits": "Wishlist", "tout refuser": "Reject all", "tout accepter": "Accept all", "se connecter": "Log in", "se deconnecter": "Log out", "s abonner": "Subscribe",
    "ce pc": "This PC", "mise en page": "Layout", "affichage": "View (text size, zoom)", "insertion": "Insert", "format": "Format", "suivant": "Next", "annuler": "Cancel or undo",
}  # fmt: skip


def in_english(name: str) -> str:
    """What a French button says, "" when none of its words is known."""
    import unicodedata

    plain = "".join(c for c in unicodedata.normalize("NFKD", name.casefold().replace("’", " ").replace("'", " ")) if not unicodedata.combining(c))
    said = re.findall(r"[^\W_]+", plain.replace("sous-titres", "soustitres").replace("sous titres", "soustitres"))
    if (whole := _PHRASES.get(" ".join(said))) is not None:
        return whole
    small = {"de", "du", "des", "la", "le", "les", "l", "d", "un", "une", "a", "au", "aux", "en", "et", "se", "s", "mes", "mon", "ma"}
    out = [_ENGLISH.get(w, w) for w in said if w not in small]
    return " ".join(out).capitalize() if len(said) < 8 and any(w in _ENGLISH and _ENGLISH[w] != w for w in said) else ""


def _like(a: str, b: str) -> bool:
    if _ENGLISH.get(a) == b or _ENGLISH.get(b) == a:
        return True
    if a == b or a.rstrip("s") == b.rstrip("s"):
        return True
    return min(len(a), len(b)) >= 5 and misheard.sound(a) == misheard.sound(b)


def _covers(some: list[str], others: list[str]) -> bool:
    return bool(some) and all(any(_like(w, o) for o in others) for w in some)


def _named(said: str) -> str:
    """"Press the conversation called Quiet Corner" -> "press Quiet Corner"."""
    said = _KIND_FIRST.sub(r"\g<verb>\g<name> \g<kind>", said)
    m = _CALLED.match(said)
    if m is None or _PRESS.fullmatch(f"{m['verb']} x") is None or _MORE.search(m["name"]):
        return said
    return f"{m['verb']} {m['name'].strip(' \"')}"


_CHAT_APPS = r"discord|slack|teams|microsoft teams|whatsapp|telegram|messenger|signal|spotify|steam|notion"
_INSIDE = (
    re.compile(rf"^(?P<rest>.+?),? (?:in|on|inside|from|sur|dans) (?:the |my )?(?P<app>{_CHAT_APPS})(?: app)?[\s.!?]*$", _I),
    re.compile(rf"^{_LEAD}(?:in|on|inside|sur|dans) (?:the |my )?(?P<app>{_CHAT_APPS})(?: app)?,? (?P<rest>.+)$", _I),
)


def inside(request: str) -> tuple[str, str] | None:
    """(the app, what is asked there) of "open Quiet Corner in Discord"."""
    said = " ".join(request.replace("’", "'").split())
    for pattern in _INSIDE:
        m = pattern.match(said)
        if m is None or (app := misheard.app_called(m["app"])) is None:
            continue
        rest = m["rest"].strip(" ,")
        press = _PRESS.fullmatch(_named(rest))
        if press and not _MORE.search(rest) and not _VAGUE.match(press["name"].strip()):
            return app, rest
    return None


_A_CHAT = re.compile(
    r"\b(?:conversations?|convos?|convoys?|converse|dms?|channels?|servers?|discussions?|salons?|serveurs?)\b", _I
)


def a_chat(request: str) -> bool:
    """A conversation is named: it is in the chat program, whatever is in front."""
    said = " ".join(request.replace("’", "'").split())
    m = _CALLED.match(said) or _PRESS.fullmatch(said)
    return m is not None and place(request) is not None and _A_CHAT.search(said) is not None and not _MORE.search(said)


def parse(request: str):
    """The first reading of the request, None when it is not one of these."""
    return next(iter(readings(request)), None)


def readings(request: str) -> list[tuple[str, str, str]]:
    """(what, field, text) or ("press", name, whole request), in the order to
    try them: "add the blue mug to my cart" is a field or a button."""
    out = []
    said = " ".join(request.replace("’", "'").replace("“", '"').replace("”", '"').split())
    if not said or len(said) > 400:
        return out
    said = _named(said)
    for what, pattern in (("search", _SEARCH), ("choose", _CHOOSE), *_WRITES):
        m = pattern.fullmatch(said)
        if m is None:
            continue
        name, text = ("search" if what == "search" else m["field"].strip()), (m["text"].strip() if "text" in m.groupdict() else "")
        if words(name) in (["pays"], ["country"], ["langue"], ["language"]):
            text = re.sub(r"^(?:la |le |les |l')", "", text, flags=_I)  # "pour la France"
        quoted = len(text) > 1 and text[0] == text[-1] == '"'
        text = text[1:-1] if quoted else text.rstrip(" .!?")
        if what == "search" and not quoted:
            text = re.sub(r"^(?:an?|some|the|une?|des|du) ", "", text, flags=_I)
        if _VAGUE.match(name) or (not quoted and _VAGUE.match(text)) or _SECRET.search(name) or (not quoted and _MORE.search(name + " " + text)):
            continue
        if what not in ("clear", "copy") and not (text and text.isprintable() and (quoted or what in ("search", "choose") or not _DESCRIBED.match(text))):
            continue
        out.append((what, name, text))
        if what == "set" and re.match(rf"{_LEAD}(?:change|modifie)\b", said, _I):
            out.append(("replace", name, text))  # "change birds to fish": in the text
        if what not in ("search", "choose"):
            break
    if _MORE.search(_ALL.sub("", said)):
        if len(said.split()) <= 6:  # "don't save", "press save and close": a button's whole name
            out.append(("exactly", _PRESS.fullmatch(said)["name"] if _PRESS.fullmatch(said) else said, said))
        return out
    m = _PRESS.fullmatch(said)
    if m and not _VAGUE.match(m["name"].strip()):
        out.append(("press", m["name"].strip(), said))
    elif not m and 2 <= len(words(said)) <= 9:
        # "Add the blue mug to my cart": a button may be called just that.
        out.append(("press", said, said))
    return out


def _overlap(a: dict, b: dict) -> bool:
    return abs((a["x"] + a["w"] / 2) - (b["x"] + b["w"] / 2)) <= max(a["w"], b["w"]) / 2 and abs((a["y"] + a["h"] / 2) - (b["y"] + b["h"] / 2)) <= max(a["h"], b["h"]) / 2


def _best(hits: list, wanted: list[str] = ()) -> tuple | None:
    """The only one, or the only one whose name has nothing more. With
    `wanted`, one that starts with those words is before one that has them."""
    if len(hits) > 1 and wanted:
        first = [h for h in hits if _covers(words(element_name(h[1]))[: len(wanted)], wanted)]
        hits = first or hits
    if len(hits) > 1:
        fewest = min(len(words(element_name(e))) for _, e in hits)
        hits = [h for h in hits if len(words(element_name(h[1]))) == fewest]
    if len(hits) > 1 and all(_overlap(hits[0][1], e) for _, e in hits[1:]):
        hits = [min(hits, key=lambda h: h[1]["w"] * h[1]["h"])]  # a row and the link in it
    return hits[0] if len(hits) == 1 and hits[0][1].get("enabled") is not False else None


def _field(table, name: str):
    wanted = words(name)

    def called(wanted):
        return [
            (n, e)
            for n, e in table.elements.items()
            if element_role(e) in FIELDS and _covers(wanted, words(element_name(e))) and not _SECRET.search(element_name(e))
        ]

    # "The email address" is the field Email.
    return _best(called(wanted) or called([w for w in wanted if w not in ("address", "number", "adresse", "numero")]))


def resolve(request: str, table) -> Step | None:
    from .front import closes_window, page_of

    if table is None:
        return None
    page = page_of(table.elements)
    if any(closes_window(e, page, request) for e in table.elements.values()):
        table = replace(table, elements={n: e for n, e in table.elements.items() if not closes_window(e, page, request)})
    step = next((s for reading in readings(request) if (s := _step(*reading, table)) is not None), None)
    if step is not None and any(in_dialog(e) and e.get("dialog") != step.element.get("dialog") for e in table.elements.values()):
        return None  # a question is open over it: the planner looks first
    return step


def several(request: str) -> bool:
    return 2 <= len(_AND.split(request.strip())) <= 5 and bool(_VERB.match(request))


_KEYS = dict(zip("0123456789", _DIGITS.values())) | {"+": "plus", "-": "minus", "*": "multiply by", "/": "divide by", "=": "equals", ".": "decimal separator"}
_ON_CALCULATOR = re.compile(
    rf"{_LEAD}(?:(?:use|in|on|with|utilise|avec|sur) (?:the |my |a |la |une )?calculat(?:or|rice)(?: to| and| pour|,)? (?P<a>.+)"
    r"|(?P<b>.+?)[?.!,]? (?:(?:and )?do (?:it|that|this) )?(?:in|on|with|using|sur|avec|dans) (?:the |my |a |la )?calculat(?:or|rice))[\s.!?]*",
    _I,
)


def on_calculator(request: str) -> str | None:
    """The keys of "use the calculator to multiply 55 by 55": "55*55="."""
    from .answers import written_sum

    m = _ON_CALCULATOR.fullmatch(" ".join(request.replace("’", "'").split()))
    said = m and re.sub(r"^(?:do|make|type|compute|calculate|work out|fais|calcule) ", "", (m["a"] or m["b"]).casefold().strip(" .!?,"))
    text = written_sum(said) if said else None
    return text.replace(" ", "") + "=" if text and "%" not in text and not re.search(r"(?:^| )-\d", text) else None


def _calculator(keys: str, table) -> list[Step]:
    named = {element_name(e).casefold(): (n, e) for n, e in table.elements.items() if element_role(e) == "button"}
    if not all(_KEYS[k] in named for k in {*keys, "0", "="}):
        return []
    clear = named.get("clear") or named.get("clear entry")
    pressed = ([clear] if clear else []) + [named[_KEYS[k]] for k in keys]
    return [Step(f"press #{n}", e, "") for n, e in pressed[:-1]] + [Step(f"press #{pressed[-1][0]}", pressed[-1][1], "Done on the calculator.")]


_COUNT = {"one": 1, "twice": 2, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5}
_TIMES = re.compile(r",? (?:(twice)|(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten) times|(\d{1,2}|deux|trois|quatre|cinq) fois)$", _I)


_FORM = _full(r"(?:fill|complete|remplis)(?: in| out| up)? (?:the |this |my |le |ce )?(?:form|formulaire)(?: with| avec|,|:)? (?P<rest>.+)")
_FINISH = re.compile(r"(?:then |puis )?(save|submit|send|enregistre|envoie)(?:[- ](?:it|le)| (?:the |le )?(?:form|formulaire))?", _I)


def _form(rest: str, table) -> list[Step]:
    """"Fill in the form with name Bob and email bob@test.com and save it":
    each part starts with the name of a field."""
    steps: list[Step] = []
    for part in (p.strip(" .!") for p in _AND.split(rest) if p.strip(" .!")):
        step = None
        if (end := _FINISH.fullmatch(part)) is not None:
            step = resolve(f"press {end[1]}", table)
        elif re.fullmatch(r"(?:then )?(?:press|click) .+", part, _I):
            step = resolve(part, table)
        else:
            said = re.sub(r"^(?:the|my|a|le|la|mon|ma|l') ?", "", part, flags=_I).split(" ")
            for n in range(min(3, len(said) - 1), 0, -1):
                value = re.sub(r"^(?:is|as|to|=|:|est) ", "", " ".join(said[n:]), flags=_I)
                name = " ".join(said[:n]).rstrip(":")
                if (step := resolve(f"set the {name} to {value}", table)) is not None:
                    break
        if step is None or any(step.element is s.element for s in steps):
            return []
        steps.append(step)
    return steps


_SEVERAL_OF = re.compile(rf"{_LEAD}(?:add |ajoute )?(\d{{1,2}}|one|two|three|four|five|six|seven|eight|nine|ten|deux|trois|quatre|cinq) (?!times\b|fois\b)(?P<what>[^\d\"]{{2,40}}?)(?: (?:to|in|into|dans|au) (?:the |my |le |mon )?(?:cart|basket|panier))?[\s.!?]*", _I)


def _times(step: Step, n: int) -> list[Step]:
    return [replace(step, done=step.done.rstrip(".") + f" {n} times." if n > 1 else step.done)] * n


def counted(request: str) -> bool:
    return re.match(rf"{_LEAD}(?:add|ajoute)\b", request.strip(), _I) is not None and _SEVERAL_OF.fullmatch(request.strip()) is not None


def _several_of(part: str, table) -> list[Step]:
    """"Add two green lamps": its Add button, twice. The planner's double
    click there counted once."""
    m = _SEVERAL_OF.fullmatch(part.strip())
    if m is None or table is None:
        return []
    n = int(m[1]) if m[1].isdigit() else _COUNT[m[1].casefold()]
    one = resolve(f"add {m['what']}", table)
    if one is None or not one.line.startswith("press ") or one.holds or one.then or not 1 <= n <= 10:
        return []
    return _times(one, n) if re.match(r"(?:add|ajouter)\b", element_name(one.element), _I) else []


def resolve_all(request: str, table) -> list[Step]:
    """The steps of "put Bob as the name and Paris as the city": each part
    names a control of its own, or none is done."""
    if table is not None and (form := _FORM.fullmatch(" ".join(request.split()))) is not None and not re.search(r"\b(?:or|unless|if|except|not|never|without|ou|si|sauf|sans)\b|n't\b", request, _I):
        return _form(form["rest"], table)
    if table is not None and (keys := on_calculator(request)):
        return _calculator(keys, table)
    if counted(request) and (many := _several_of(request, table)):
        return many
    if (one := resolve(request, table)) is not None:
        return [one]
    if (more := _TIMES.search(request.rstrip(" .!"))) is not None:
        # "Press save twice": counted here. The planner pressed it four times.
        n = next(int(g) if g.isdigit() else _COUNT[g.casefold()] for g in more.groups() if g)
        one = resolve(request.rstrip(" .!")[: more.start()], table)
        return _times(one, n) if one is not None and one.holds is None and one.then is None and 1 <= n <= 20 else []
    if table is None or not several(request) or re.search(r"\b(?:or|unless|if|except|not|never|without|every|all|each|ou|si|sauf|sans|pas)\b|n't\b", request, _I):
        return []
    parts = [p for p in _AND.split(request.strip()) if p.strip()]
    verb, where = _VERB.match(request)[1], _TO.search(parts[-1].rstrip(" .!?"))
    steps: list[Step] = []
    seen: list[dict] = []
    for part in parts:
        many = _several_of(part, table)
        if many:
            if any(many[0].element is e for e in seen):
                return []
            seen.append(many[0].element)
            steps += many
            continue
        # What a part leaves out is the first one's verb, the last one's place.
        end = _FINISH.fullmatch(part.strip(" .!"))
        ways = [part, f"press {end[1]}"] if end else [part, f"{verb} {part}"]
        if where and not _TO.search(part):
            ways += [part + where[0], f"{verb} {part}{where[0]}"]
        step = next((s for way in ways if (s := resolve(way, table)) is not None), None)
        if step is None or any(step.element is e for e in seen):
            return []
        seen.append(step.element)
        steps.append(step)
    return steps


def in_dialog(e: dict) -> bool:
    """In a dialog. A browser's notice bar is one by name only: it stays
    there for days and covers nothing."""
    said = str(e.get("dialog") or "")
    return bool(said) and not re.match(r"(?:info ?bar|barre d'info\w*)\b", said, _I)


_LEAVES = re.compile(
    rf"{_LEAD}(?:(?:close|dismiss|hide|get rid of|ferme[sz]?|enl[eè]ve) (?:the |this |that |le |la |ce |cette |cet )?"
    r"(?:cookies? )?(?:pop[- ]?up|dialog(?:ue)?(?: box)?|banner|ad|advert|offer|notice|message|overlay|modal|publicit[ée]|pub|banni[eè]re|fen[êe]tre pop[- ]?up)"
    r"|(?:press|click)(?: on)?(?: the)? close(?: button)?|dismiss(?: it| this| that)?)[\s.!?]*",
    _I,
)


def leaves(request: str) -> bool:
    """"Close the popup", "press close": what lies over the page goes."""
    return bool(_LEAVES.fullmatch(" ".join(request.replace("’", "'").split())))


def without_dialogs(table):
    """The page behind an open dialog. None: no dialog is open."""
    if table is None or not any(in_dialog(e) for e in table.elements.values()):
        return None
    return replace(table, elements={n: e for n, e in table.elements.items() if not in_dialog(e)})


def on_the_page(request: str) -> bool:
    """"Open the orders page", "open the settings tab": what is in front is
    looked at before the apps of this computer."""
    m = _PRESS.fullmatch(_KIND_FIRST.sub(r"\g<verb>\g<name> \g<kind>", " ".join(request.replace("’", "'").split())))
    return bool(m and m["kind"] and not _MORE.search(request))


def _step(what: str, name: str, text: str, table) -> Step | None:
    from ..brain.loop import is_list, one_line_field
    from ..commands import quote

    if what == "exactly":
        hits = [(n, e) for n, e in table.elements.items() if n in table.shown and element_role(e) in PRESSED and words(element_name(e)) == words(name)]
        if len(hits) != 1 or hits[0][1].get("enabled") is False:
            return None
        return Step(f"press #{hits[0][0]}", hits[0][1], f"Pressed “{element_name(hits[0][1])[:80]}”.")
    if what == "press":
        verb = _PRESS.fullmatch(text)
        wanted = words(name if verb else re.sub(rf"^{_LEAD}", "", name, flags=_I))
        # "Save the form" is the button Save.
        wanted = [w for i, w in enumerate(wanted) if not i or w not in ("form", "changes", "formulaire")]
        hits = []
        for n, e in table.elements.items():
            if n not in table.shown or element_role(e) not in (*PRESSED, *ROWS):
                continue
            called = words(element_name(e))
            # Named by its whole name, or by words only it has. "Add the red
            # mug" is Add Red mug to cart: nothing else is added to on a page.
            rest = [w for w in called if w not in ("cart", "basket", "bag", "panier")]
            if _covers(wanted, called) and (verb or _covers(rest, wanted)):
                hits.append((n, e))
        # A list's row only when no button or link is called that.
        found = _best([h for h in hits if element_role(h[1]) in PRESSED] or hits, wanted if verb else ())
        if found is None:
            return None
        n, e = found
        return Step(f"press #{n}", e, f"{'Opened' if element_role(e) in ('link', 'tab') else 'Pressed'} “{element_name(e)[:80]}”.")
    found = _field(table, name)
    if found is None and what == "replace":
        # "Replace Ada with Bob": the one field that holds it.
        holding = [
            (n, e)
            for n, e in table.elements.items()
            if element_role(e) in FIELDS and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", str(e.get("value") or ""), _I)
        ]
        exactly = [h for h in holding if str(h[1]["value"]).strip().casefold() == name.casefold()]
        holding = exactly or holding
        whole = len(holding) == 1 and (
            one_line_field(holding[0][1]) or (getattr(table, "plain", False) and len(str(holding[0][1]["value"])) < 200 and str(holding[0][1]["value"]).isprintable())
        )
        if not whole or element_name(holding[0][1]).casefold().startswith("address"):
            return None
        n, e = holding[0]
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", lambda _: text, str(e["value"]), flags=_I)
        return Step(f"set #{n} {quote(text)}", e, f"{element_name(e) or 'The field'}: “{text}”.", text)
    if found is None:
        return None
    n, e = found
    if what == "search":
        if element_name(e).casefold().startswith("address") or not one_line_field(e):
            return None
        # The page's own Search button when it has one: Enter in a field may
        # send something, and is asked about.
        go = [k for k, b in table.elements.items() if element_role(b) == "button" and words(element_name(b)) in (["search"], ["go"], ["rechercher"])]
        after = f"press #{go[0]}" if len(go) == 1 and go[0] in table.shown else "press return"
        return Step(f"{'set' if e.get('value') else 'type'} #{n} {quote(text)}", e, f"Searched for “{text[:80]}”.", None, after)
    if is_list(e):
        # Typed, then taken with Tab; what it shows afterwards decides.
        return Step(f"type #{n} {quote(text)}", e, f"{element_name(e)[:60]}: “{text[:80]}”.", text) if text else None
    if what == "choose":
        return None
    if what == "copy":
        if not e.get("value") or not one_line_field(e):
            return None
        return Step(f"press #{n}", e, f"Copied “{str(e['value'])[:80]}”.", None, "press control+a\npress control+c")
    now, label = str(e.get("value") or ""), element_name(e)[:60]
    if what == "clear":
        if not one_line_field(e):
            return None
        return Step(f'set #{n} ""', e, f"{label} is empty.", "")
    if what == "add" or not now:
        return Step(f"type #{n} {quote(text)}", e, f"{label}: “{(now + text)[:120]}”.", now + text)
    if not one_line_field(e):
        return None
    return Step(f"set #{n} {quote(text)}", e, f"{label}: “{text[:120]}”.", text)


_ASKING = frozenset(
    "what who when where which why how much many does do did is are was were can could would should tell know about cost costs price make made mean"
    " quel quelle quels quelles qui que quoi quand comment pourquoi combien est sont fait coute prix you your there have has any".split()
)


def speaks_of(question: str, table) -> bool:
    """Two or more of the question's words name one thing in the window."""
    asked = [w for w in words(question) if w not in _ASKING and len(w) > 2]
    if table is None or len(asked) < 2:
        return False
    return any(
        sum(any(_like(w, o) for o in called) for w in asked) >= 2
        for n in table.shown
        if element_role(table.elements[n]) != "tab" and (called := words(element_name(table.elements[n])))
    )


_SCROLL_TO = _full(
    r"(?:scroll|go|d[ée]file|descends|monte|remonte)(?P<way> up| down| en haut| en bas| vers le haut| vers le bas)?"
    r"(?:(?: (?:to|until|till|jusqu'[àa]|jusqu'au)(?: (?:you (?:see|find|reach)|i (?:can )?see|there is|tu vois))?)|(?P<press>(?: and| then|,| et| puis)+ (?:press|click|tap|hit|open|clique|appuie|ouvre)(?: on| sur)?))"
    rf" {_THE}(?P<name>.{{1,60}}?)(?: (?:button|link|section|bouton|lien))?"
)
_ENDS = frozenset("top bottom end start beginning haut bas fin debut".split())


def scroll_to(request: str):
    """(up, name, whether to press it) for "scroll down and press Load more",
    "scroll down until you see the reviews"; None for anything else."""
    said = " ".join(request.replace("’", "'").split())
    m = _SCROLL_TO.fullmatch(said)
    if m is None or not re.match(rf"{_LEAD}(?:scroll|d[ée]file)", said, _I) or _MORE.search(m["name"]) or _VAGUE.match(m["name"]) or set(words(m["name"])) & _ENDS:
        return None
    way = m["way"] or ""
    return "up" in way or "haut" in way or "monte" in said.casefold().split()[0], m["name"].strip(), bool(m["press"])


def named(name: str, table, press: bool):
    """(n, element) of the one thing on screen called that."""
    if table is None:
        return None
    wanted = words(name)
    return _best(
        [
            (n, e)
            for n, e in table.elements.items()
            if (not press or element_role(e) in PRESSED) and element_role(e) not in ("document", "tab") and _covers(wanted, words(element_name(e)))
        ]
    )


def place(request: str) -> str | None:
    """The chat or channel to go to: "open my chat with Sarah", "go in saving
    stuff". None for anything else that may be pressed."""
    if _MORE.search(request):
        return None
    m = _PRESS.fullmatch(_named(" ".join(request.replace("’", "'").split())))
    if m is None or not re.match(r"open|go|enter|join|show me|ouvre|va|r?entre", m["verb"], _I) or re.search(r"button|link|box|tab|option|icon|menu|bouton|lien|case|onglet", m["kind"] or "", _I):
        return None
    name = re.sub(r"^#", "", m["name"].strip(" .!?\"'"))
    return name if 2 <= len(name) <= 50 and name.isprintable() and not _VAGUE.match(name) else None


def is_the_request(request: str, el: dict) -> bool:
    """Pressing this element is all that was asked."""
    if _MORE.search(request):
        return False
    m = _PRESS.fullmatch(_named(" ".join(request.replace("’", "'").split())))
    wanted = words(m["name"] if m else re.sub(rf"^{_LEAD}", "", request, flags=_I))
    return _covers(wanted, words(element_name(el)))
