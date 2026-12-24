"""“What can I say here?”: the most useful requests for the program in front.

Only sentences that work. tests/test_hints.py gives every one of them to the
part of Apollo that would do it, so a sentence that stops being understood
stops the tests: the list never promises what he cannot do."""

from __future__ import annotations

import re
import time

from ..instant import Intent

_I = re.I

# subject: (what the program in front is called, how it is asked for by name,
#           title, [requests], [requests in French])
SUBJECTS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...]]] = {
    "video": (r"(?!)", r"youtube|(?:a |the |my )?videos?|une vid[ée]o", "With a video",
        ("pause", "go to 3 minutes 20", "skip ahead 30 seconds", "speed 1.5", "turn on subtitles", "full screen", "how long is left", "next video", "copy the link", "show the comments"),
        ("mets pause", "va à 3 minutes 20", "avance de 30 secondes", "vitesse 1.5", "active les sous-titres", "plein écran", "copie le lien")),
    "browser": (r"\b(?:brave|chrome|edge|firefox|vivaldi|opera)\b", r"(?:the |my |a )?(?:browser|brave|chrome|web|internet|tabs?|web ?(?:sites?|pages?))|(?:le |mon )?navigateur|internet", "In the browser",
        ("which tabs are open", "summarize this page", "what does it say about the price", "find the phone number", "do some research on heat pumps", "go to the YouTube tab", "reopen the last tab", "zoom to 150", "find bread in the page", "open my history", "save this page as a PDF", "put this tab on the left and Discord on the right"),
        ("ferme cet onglet", "résume cette page", "combien ça coûte", "fais des recherches sur les pompes à chaleur", "rouvre le dernier onglet", "zoome à 150", "cherche pain dans la page", "enregistre la page en PDF")),
    "files": (r"\bexplorer\b", r"(?:the |my )?(?:files?|folders?|explorer|file explorer|documents|downloads)|(?:mes |les )?(?:fichiers|dossiers)|l'explorateur", "With your files",
        ("rename this to holiday", "move this to Documents", "copy this to the desktop", "zip this", "new folder called Trips", "select all the pictures", "sort by date", "how big is this", "delete this", "undo"),
        ("renomme ça en vacances", "déplace ça dans Documents", "trie par date", "nouveau dossier Voyages", "supprime ça")),
    "dialog": (r"(?!)", r"(?:saving|opening) (?:a )?files?|(?:the )?(?:save|open) window", "In the window to save or open a file",
        ("call it bread", "save it in Documents", "save it as bread in Downloads", "new folder called Recipes", "go up", "cancel"),
        ("appelle-le pain", "enregistre-le dans Documents", "annule")),
    "spotify": (r"\bspotify\b", r"spotify|(?:the |my )?music|la musique", "With Spotify",
        ("play some jazz on Spotify", "play my liked songs", "next song", "add Bohemian Rhapsody to the queue", "what's next in the queue", "turn on shuffle", "repeat this song", "turn Spotify down a bit"),
        ("mets du jazz sur Spotify", "chanson suivante", "mets la lecture aléatoire")),
    "steam": (r"\bsteam\b", r"steam|(?:my |the )?games?|mes jeux", "With your games",
        ("open my Steam library", "what's on sale on Steam", "search Steam for co-op games", "how much is Hollow Knight on Steam", "open my Steam wishlist", "go to downloads on Steam", "what's free on Epic", "what games do I have"),
        ("ouvre ma bibliothèque Steam", "montre-moi les promotions sur Steam", "combien coûte Hollow Knight sur Steam")),
    "epic": (r"\bepic ?games", r"epic(?: games)?", "With Epic Games",
        ("what's free on Epic", "open my Epic library", "open the Epic store", "search for rocket league on Epic", "what games do I have on Epic"),
        ("quels sont les jeux gratuits sur Epic", "ouvre ma bibliothèque Epic")),
    "blender": (r"\bblender\b", r"blender|3d(?: things| objects| models)?", "In Blender",
        ("make a snowman", "make a table with a cake on it", "make it blue", "make it twice as big", "move it up", "replace the snowman with a penguin", "add a light", "render the picture", "save it", "undo"),
        ("fais un bonhomme de neige", "mets-le en bleu", "ajoute une lumière", "annule")),
    "godot": (r"\bgodot\b", r"godot|(?:making|building|creating) (?:a |my )?games?", "In Godot",
        ("make a platformer", "add three coins", "add an enemy", "make the player jump higher", "make the player blue", "add a door", "game over when the player falls", "run the game", "make him jump", "solve this level", "win this fight", "stop the game", "undo"),
        ("fais un jeu de plateforme", "ajoute trois pièces", "lance le jeu")),
    "freecad": (r"free ?cad", r"free ?(?:cad|card|cat|cam|com|kad|car)|fri?cad|(?:3d )?parts?|(?:3d )?print(?:ing|s)?", "In FreeCAD",
        ("make a box 40 by 30 by 10", "drill a 4 mm hole in each corner", "round the edges 2 mm", "make it 80 wide", "hollow it out with 2 mm walls", "put a cylinder on top of the box", "engrave Anna on top", "put a lid on it", "cut it in half", "mirror it", "lay it flat", "how big is it", "what does it weigh", "show it from the top", "export it for printing", "undo"),
        ("fais une boîte de 40 par 30 par 10", "perce un trou de 5 mm au milieu", "arrondis les bords de 2 mm", "exporte-le pour l'impression 3D")),
    "excel": (r"\bexcel\b", r"excel|(?:a |my |the )?(?:spreadsheets?|sheets?|workbook)|un tableau", "In Excel",
        ("what's the total of column B", "what's the average of column C", "go to cell D5", "sort by column B", "make a chart of this", "make the first row bold", "undo"),
        ("quel est le total de la colonne B", "va à la cellule D5", "trie par la colonne B")),
    "discord": (r"\bdiscord\b", r"discord", "On Discord",
        ("tell Sarah I will be late but I bring the dessert", "mute me", "what did I miss", "go to the general channel", "attach the last screenshot", "search for invoice in this conversation", "reply to the last message", "edit my last message", "find a gif of a cat", "show the pinned messages", "open the voice settings", "hang up"),
        ("coupe mon micro", "réactive mon micro", "va dans le salon général", "ajoute la dernière capture d'écran", "cherche facture dans cette conversation", "raccroche")),
    "text": (r"notepad|\b(?:bloc-notes|wordpad|word|writer)\b", r"(?:a |the |my |this )?(?:text|document|note)|editing|word|notepad(?: ?\+\+)?|wordpad|(?:un |le |ce )?(?:texte|document)", "With this text",
        ("select the second paragraph", "correct the spelling", "translate the last sentence into French", "replace Monday with Tuesday", "add milk to the list", "sort these lines", "make the title bold", "find banana", "delete the last line", "put a comma after bread", "how many words are there", "summarize this text", "what's in the Format menu", "write what I say", "undo"),
        ("sélectionne le deuxième paragraphe", "corrige les fautes", "traduis la dernière phrase en anglais", "remplace lundi par mardi", "ajoute du lait à la liste", "mets le titre en majuscules")),
    "writing": (r"\b(?:onenote|sticky notes|slack|whatsapp|telegram|messenger|signal|chatgpt|claude|codex|outlook|thunderbird|mail)\b", r"(?:writing|typing|messages?|(?:my )?texts?|prompts?|emails?|dictation|chatgpt|claude)|[ée]crire|mes messages", "For writing",
        ("tell Sarah I will be late but I bring the dessert", "shorter", "friendlier", "in French", "improve this prompt", "write what I say", "stop writing", "replace Monday with Tuesday", "delete the last sentence", "undo"),
        ("dis à Sarah que je serai en retard", "plus court", "plus gentil", "en anglais", "améliore ce prompt", "écris ce que je dis")),
    "paint": (r"\b(?:ms)?paint\b", r"(?:ms )?paint|drawing|dessin", "In Paint",
        ("draw a red car on a green field", "make it bigger", "move it to the left", "put a cloud above the car", "write happy birthday at the top in red", "make the background blue", "draw a row of five hearts", "flip it", "draw a frame", "what can you draw", "delete the car", "undo"),
        ("dessine une maison avec un soleil", "mets le fond en bleu", "efface tout")),
    "windows": (r"(?!)", r"(?:my |the |open )?windows|(?:the |my )?(?:desktop|workspaces?|screen)|(?:mes |les )?fen[êe]tres", "With your windows",
        ("put Brave on the left and Discord on the right", "swap them", "make this window wider", "minimize Spotify", "go to workspace 3", "move this to workspace 2", "what windows are open", "which workspace am I on", "go to an empty workspace", "bring Spotify here", "show my desktop", "close Notepad"),
        ("mets Brave à gauche et Discord à droite", "va sur l'espace 3", "ferme Notepad")),
    "pc": (r"\b(?:settings|param[èe]tres|task manager|control panel)\b", r"(?:the |my |this )?(?:pc|computer|laptop|settings|sound|volume)|windows' settings|(?:le |mon )?(?:pc|ordinateur|ordi)|les param[èe]tres", "With this PC",
        ("turn on dark mode", "the mouse is too slow", "never turn off the screen", "turn on night light", "why is my PC slow", "is my graphics card hot", "what's taking up space on my disk", "how much memory is Brave using", "which programs start with Windows", "turn Discord down a bit", "how much space do I have left", "take a screenshot", "undo"),
        ("mets le mode sombre", "la souris est trop lente", "n'éteins jamais l'écran", "pourquoi mon pc rame")),
    "time": (r"(?!)", r"(?:timers?|reminders?|time|alarms?|routines?)|(?:des |les |mes )?(?:rappels|minuteurs|alarmes)", "For reminders",
        ("set a timer for 10 minutes", "remind me in 20 minutes to call mom", "every 30 minutes remind me to stretch", "when I open Blender, mute Discord", "what are my reminders", "cancel the timers"),
        ("mets un minuteur de 10 minutes", "rappelle-moi dans 20 minutes d'appeler maman")),
}  # fmt: skip
EVERYWHERE = ("show numbers", "scroll down", "open Discord", "write what I say", "take a screenshot", "set a timer for 10 minutes")
PARTOUT = ("ouvre Discord", "écris ce que je dis", "mets un minuteur de 10 minutes")
_FIRST = 6

_ASK = (
    r"what (?:else )?can (?:i|you) (?:say|ask|do|tell you|have you do|make you do)(?: (?:to|for) (?:you|me))?",
    r"what (?:are|is) (?:the |your |my )?(?:commands?|options|abilities|skills|requests)(?: (?:here|now))?",
    r"(?:show|give|tell) me (?:what (?:i can say|you can do)|(?:some |the |your )?(?:commands?|examples|ideas))",
    r"what (?:else )?(?:do you know how to do|are you able to do|works)",
    r"(?:how can you|can you) help(?: me)?|what can you help(?: me)? with",
    r"(?:qu'est-ce que|que) (?:je peux|tu peux|puis-je|peux-tu)(?: te)? (?:dire|faire|demander)",
    r"(?:montre|donne|dis)[- ]moi (?:ce que (?:je peux dire|tu peux faire|tu sais faire)|des exemples|les commandes)",
    r"(?:je peux|tu peux|tu sais) (?:dire|faire) quoi",
    r"quelles sont (?:les|tes) (?:commandes|capacit[ée]s)",
)
_HERE = r"(?: (?:here|now|right now|in (?:this|the current) (?:program|app|window)|with this(?: (?:program|app|window))?|ici|l[àa]|maintenant|dans ce (?:programme|logiciel)))?"
_ABOUT = r"(?: (?:with|in|on|about|for|to|when|while|inside|avec|dans|sur|pour|en|de) (?P<about>.+))?"
_MORE = r"(?:what else(?: can (?:i|you) (?:say|do))?|more(?: (?:examples|commands|ideas|of (?:those|these|them)))?|(?:show|give|tell) me more(?: (?:examples|commands))?|(?:any(?:thing)?|something) else|(?:and )?what (?:else|more)|quoi d'autre|encore|plus d'exemples|autre chose)"

# (subject, French, how many were shown), of the last answer: for "what else".
_last: list[tuple[str, bool, int, float]] = []


def _plain(text: str) -> str:
    said = " ".join(text.replace("’", "'").replace(",", " ").split()).strip(" .!?").casefold()
    return re.sub(r"^(?:hey |ok(?:ay)? |so |and |but |apollo |alors |et )+", "", said)


def understood(text: str, now: float = 0.0) -> tuple | None:
    """("show", subject, French): no subject is the program in front; or
    ("more",) soon after an answer."""
    said = _plain(text)
    if re.fullmatch(_MORE, said) and _last and now - _last[-1][3] < 120:
        return ("more",)
    m = re.fullmatch(rf"(?:{'|'.join(_ASK)}){_HERE}{_ABOUT}{_HERE}", said) or re.fullmatch(r"(?:help(?: me)?|aide(?:[- ]moi)?)(?: (?:with|in|on|avec|dans|sur) (?P<about>.+))?", said)
    if m is None:
        return None
    french = bool(re.search(r"\b(?:que|quoi|qu'est-ce|montre|donne|dis|quelles|aide|peux|sais)\b", said))
    if about := m["about"]:
        subject = next((s for s, (_, called, *_) in SUBJECTS.items() if re.fullmatch(called, about, _I)), None)
        if subject is None and not re.fullmatch(r"(?:this|it|that|[çc]a|moi|me|you|toi)", about):
            return None  # "what can you do about the noise": for the model
        return ("show", subject or "", french)
    return ("show", "", french)


def front(app: str, title: str = "") -> str:
    """The subject for the program in front, "" when there is none."""
    if re.search(r"\byoutube\b", title, _I):
        return "video"
    # Its own name comes last in a title: "bread - Notepad".
    return next((s for s, (name, *_) in SUBJECTS.items() if re.search(name, app, _I)), "")


def _lines(requests, start: int = 0) -> str:
    return "\n".join(f"• “{r}”" for r in requests[start : start + _FIRST])


def answer(how: tuple, app: str = "", title: str = "", now: float = 0.0) -> str:
    if how[0] == "more":
        subject, french, shown, _ = _last[-1]
    else:
        subject, french, shown = how[1] or front(app, title), how[2], 0
    if subject:
        _, _, name, english, fr = SUBJECTS[subject]
    else:
        name, english, fr = (f"In {app}" if app and not re.search(r"explorer|desktop|apollo", app, _I) else "Anywhere"), EVERYWHERE, PARTOUT
    requests = fr if french else english
    if shown >= len(requests):
        others = [t[:1].lower() + t[1:] for s, (_, _, t, *_) in SUBJECTS.items() if s != subject]
        return f"That was all of it. I can also help {', '.join(others[:-1])} and {others[-1]}. Ask “what can you do with my files”, for example."
    _last[:] = [(subject, french, shown + _FIRST, now)]
    text = f"{'Tu peux dire' if french else f'{name}, you can say'}:\n{_lines(requests, shown)}" if not shown else ("Aussi :" if french else "Also:") + f"\n{_lines(requests, shown)}"
    if len(requests) > shown + _FIRST:
        text += "\n" + ("Dites « quoi d'autre » pour la suite." if french else "Say “what else” for more.")
    elif not subject:
        text += "\n" + ("Je connais aussi : fichiers, fenêtres, navigateur, musique, jeux, Blender, Godot, ce PC." if french else "Ask me the same about files, windows, the browser, videos, music, games, writing, reminders, Blender, Godot or this PC.")
    return text


def read(session, text: str) -> Intent | None:
    how = understood(text, time.monotonic()) if getattr(session, "owner", True) else None
    return Intent("hints", text=text, keys=how) if how else None


async def run(session, b, intent: Intent) -> str:
    from . import onscreen

    app = str(session.front_app() or "")
    title = onscreen.page_title(await onscreen.look(session)) if intent.keys[0] == "show" and not intent.keys[1] and front(app) == "browser" else ""
    return answer(intent.keys, app, title, time.monotonic())
