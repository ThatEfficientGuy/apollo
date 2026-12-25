"""Godot by voice: "add a player that jumps", "five coins", "make the player
faster", "run the game", "what does the error say". A small helper of Apollo's
in the project (in_godot/plugin.gd) does it inside the editor, without the
mouse, and each request is one step for Ctrl+Z. Players, enemies, coins, menus
and whole small games are ready-made (pieces.py); the model writes the rest,
and its scripts are checked by Godot before anything uses them."""

from __future__ import annotations

import asyncio
import ctypes
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

from ..instant import InstantError, Intent
from . import godot_rules, blender, pc, pieces, playing, uimap
from .questions import Question

_I = re.I
_LEAD = re.compile(
    r"^(?:(?:okay|ok|so|now|then|and|also|hey|apollo|please|can you|could you|i want you to|i want to|i'd like to|i would like to|let's|just|alright|in the (?:game|scene|project)|in godot|dans godot|dans le jeu|dans la sc[èe]ne|bon|alors|maintenant|et|puis|tu peux|peux[- ]tu|je veux que tu|je veux|j'aimerais)[\s,]+)+",
    _I,
)
_END = re.compile(r"(?:[\s,]+(?:please|now|for me|in godot|dans godot|to (?:the|my) (?:scene|game|project|level)|in (?:the|my) (?:scene|game|level)|dans (?:la sc[èe]ne|le jeu)|[àa] la sc[èe]ne|s'il te pla[iî]t|stp|maintenant))+$", _I)
_IN = re.compile(r"\b(?:in|on|dans|sur) godot\b", _I)
_THE = r"(?:(?:the|my|this|that|a|an|le|la|les|mon|ma|mes|ce|cet|cette|un|une|du|de|des) +|l'|d')*"
_IT = r"(?:it|this|that|them|these|those|le|la|les|l'|[çc]a|the selected (?:one|node|thing)|the selection)"
_ADD = r"(?:add|create|make|put(?: in)?|insert|give me|spawn|place|i need(?! to)|i want(?! to)|draw|build|new|another|ajoute[rz]?|cr[ée]e[rz]?|mets|met|fais|dessine[rz]?|place[rz]?|encore)"
_SET = r"(?:make|turn|paint|colou?r|put|set|change|rends?|mets|peins|colorie[rz]?|fais|passe[rz]?)"
_NAME = r"[\w][\w ]{0,40}?"
_N = blender._NUMBER

_CLASSES = {  # what is said: (in 2D, in 3D)
    "sprite": ("Sprite2D", "Sprite3D"), "picture": ("Sprite2D", "Sprite3D"), "image": ("Sprite2D", "Sprite3D"), "animated sprite": ("AnimatedSprite2D", "AnimatedSprite3D"), "node": ("Node2D", "Node3D"), "empty node": ("Node2D", "Node3D"), "group": ("Node2D", "Node3D"),
    "collision shape": ("CollisionShape2D", "CollisionShape3D"), "collision": ("CollisionShape2D", "CollisionShape3D"), "collider": ("CollisionShape2D", "CollisionShape3D"), "hitbox": ("CollisionShape2D", "CollisionShape3D"), "area": ("Area2D", "Area3D"), "trigger": ("Area2D", "Area3D"),
    "character body": ("CharacterBody2D", "CharacterBody3D"), "rigid body": ("RigidBody2D", "RigidBody3D"), "static body": ("StaticBody2D", "StaticBody3D"), "camera": ("Camera2D", "Camera3D"), "marker": ("Marker2D", "Marker3D"), "ray cast": ("RayCast2D", "RayCast3D"), "raycast": ("RayCast2D", "RayCast3D"),
    "path": ("Path2D", "Path3D"), "particles": ("CPUParticles2D", "CPUParticles3D"), "particle effect": ("CPUParticles2D", "CPUParticles3D"), "light": ("PointLight2D", "OmniLight3D"), "point light": ("PointLight2D", "OmniLight3D"), "lamp": ("PointLight2D", "OmniLight3D"), "spot light": ("PointLight2D", "SpotLight3D"),
    "mesh": ("MeshInstance2D", "MeshInstance3D"), "tile map": ("TileMapLayer", "GridMap"), "tilemap": ("TileMapLayer", "GridMap"), "line": ("Line2D", "Node3D"), "sound": ("AudioStreamPlayer2D", "AudioStreamPlayer3D"), "audio player": ("AudioStreamPlayer2D", "AudioStreamPlayer3D"), "music": ("AudioStreamPlayer", "AudioStreamPlayer"),
    "timer": ("Timer", "Timer"), "animation player": ("AnimationPlayer", "AnimationPlayer"), "label": ("Label", "Label"), "text": ("Label", "Label"), "button": ("Button", "Button"), "panel": ("Panel", "Panel"), "text box": ("LineEdit", "LineEdit"), "text field": ("LineEdit", "LineEdit"), "slider": ("HSlider", "HSlider"),
    "progress bar": ("ProgressBar", "ProgressBar"), "check box": ("CheckBox", "CheckBox"), "checkbox": ("CheckBox", "CheckBox"), "color rect": ("ColorRect", "ColorRect"), "rectangle": ("ColorRect", "ColorRect"), "canvas layer": ("CanvasLayer", "CanvasLayer"), "polygon": ("Polygon2D", "CSGPolygon3D"), "navigation agent": ("NavigationAgent2D", "NavigationAgent3D"),
}  # fmt: skip
_FRENCH = {
    "joueur qui saute": "platform player", "joueur": "player", "personnage qui saute": "platform player", "personnage": "player", "héros": "player", "ennemi qui suit le joueur": "enemy", "ennemi qui marche": "walking enemy", "ennemi": "enemy", "monstre": "enemy", "pièce": "coin", "piece": "coin", "sol": "ground", "plateforme qui bouge": "moving platform", "plateforme": "platform",
    "mur": "wall", "drapeau": "goal", "arrivée": "goal", "clé": "key", "porte": "door", "pics": "spikes", "piques": "spikes", "étoile": "star", "coeur": "heart", "cœur": "heart", "caisse": "crate", "ballon": "ball", "balle": "ball", "arbre": "tree", "buisson": "bush", "rocher": "rock", "nuage": "cloud", "maison": "house", "voiture": "car",
    "vaisseau": "spaceship", "vaisseau spatial": "spaceship", "ciel": "sky", "ciel étoilé": "stars", "étoiles": "stars", "vies": "health", "barre de vie": "health", "compte à rebours": "countdown", "caméra": "camera", "carré qui bouge": "square that moves", "carré": "square that moves", "cube qui bouge": "cube that moves", "soleil": "sun", "bombe": "bomb", "coffre": "chest",
    "lave": "lava", "piège": "spikes", "bouton": "button", "texte": "label", "menu pause": "pause menu", "menu principal": "main menu", "écran titre": "main menu", "lumière": "light", "minuteur": "countdown", "chronomètre": "clock", "rampe": "ramp", "boîte": "box", "arme": "gun", "pistolet": "gun", "score": "score", "météorite": "asteroid", "extraterrestre": "alien",
    "joueur de plateforme": "platform player", "joueur plateforme": "platform player", "joueur qui marche et saute": "platform player", "joueur qui peut sauter": "platform player", "personnage qui peut sauter": "platform player", "personnage de plateforme": "platform player", "rond qui bouge": "circle that moves", "cercle qui bouge": "circle that moves", "rond": "circle that moves", "cercle": "circle that moves",
    "ennemi qui poursuit le joueur": "enemy", "ennemi qui me suit": "enemy", "ennemi qui me poursuit": "enemy", "méchant": "enemy", "ennemi qui patrouille": "walking enemy", "ennemi qui se promène": "walking enemy", "générateur d'ennemis": "enemy spawner", "boss final": "boss", "caméra qui suit le joueur": "camera", "caméra qui me suit": "camera",
    "trampoline": "trampoline", "eau": "water", "piscine": "water", "lac": "water", "échelle": "ladder", "feu": "fire", "feu de camp": "fire", "flammes": "fire", "fumée": "smoke", "pluie": "rain", "neige": "snow", "gemme": "gem", "diamant": "gem", "rubis": "gem", "trésor": "chest", "coffre au trésor": "chest", "fusée": "spaceship", "soucoupe volante": "alien", "herbe": "grass", "prairie": "grass",
    "bords": "edges", "murs autour de l'écran": "edges", "points": "score", "compteur de points": "score", "coeurs": "health", "cœurs": "health", "vie": "heart", "vie supplémentaire": "heart", "points de vie": "health", "horloge": "clock", "titre": "title", "fond étoilé": "stars", "ciel bleu": "sky", "jour et nuit": "day and night", "pièces qui tombent": "falling coins", "pluie de pièces": "falling coins", "bulle de dialogue": "speech bubble",
    "écran d'accueil": "main menu", "ascenseur": "moving platform", "bombes": "bomb", "drapeau d'arrivée": "goal", "ligne d'arrivée": "goal", "pierre": "rock", "caillou": "rock", "boule": "ball", "sphère": "ball",
}  # fmt: skip
_GAMES = {
    "platformer": r"platform(?:er|ing)?(?: game)?|jump(?: and |'n'| n' )run(?: game)?|mario(?:[- ](?:like|style))?(?: game)?|jeu de plate[- ]?formes?",
    "coin hunt": r"coin (?:hunt|collect\w*)(?: game)?|top[- ]down(?: game)?|collect\w*(?: game)?|game where (?:i|you) collect (?:coins|things)|jeu (?:de|avec des) pi[èe]ces",
    "pong": r"pong(?: game)?|ping[- ]pong(?: game)?|table tennis(?: game)?",
    "breakout": r"break ?out(?: game)?|brick[- ]?breaker(?: game)?|arkanoid(?: game)?|casse[- ]briques?",
    "snake": r"snake(?: game)?|(?:jeu du )?serpent",
    "space shooter": r"space (?:shooter|invaders?|game)(?: game)?|shoot(?:er|'em up|ing game)(?: game)?|jeu (?:de tir|dans l'espace|spatial)",
    "flappy bird": r"flappy(?: bird)?(?: game)?",
    "3d world": r"(?:small |little |simple )?3 ?d (?:world|game|level|platformer|platform game)|(?:petit )?(?:monde|jeu) (?:en )?3 ?d",
}
_undone_until = 0.0
_declined: set[str] = set()
_used: Path | None = None  # the project of the last request
_opened: set[Path] = set()  # projects Apollo opened or made since it started
_last: list[str] = []  # what was made or changed last: "it"
UNDO_S = 900.0


def _plain(text: str) -> str:
    text = " ".join(text.replace("’", "'").replace("“", '"').replace("”", '"').split()).strip(" .!?,")
    return _END.sub("", _LEAD.sub("", text)).strip(" .!?,")


def _full(pattern: str, text: str) -> re.Match | None:
    return re.fullmatch(pattern, text, _I)


def number(word: str) -> float:
    return blender.value(word)


# ------------------------------------------------------------------- what is meant

_ARROWS = re.compile(
    r",? (?:(?:when i press|with|using|by pressing|avec|quand j'appuie sur) (?:the |my |les |le )?(?:arrows?(?: keys?)?|keyboard|wasd|zqsd|w a s d|keys|space(?: ?bar)?|fl[èe]ches|clavier|touches)(?: (?:of|on) (?:the |my )?keyboard)?(?: (?:du|sur le) clavier)?(?: (?:and|or|et|ou) (?:the )?(?:space(?: ?bar)?|wasd|arrows?(?: keys)?|espace))?)",
    _I,
)


def what(words: str, space: str) -> tuple[str, str] | None:
    """("piece", its name) or ("class", Godot's own word) for what is said."""
    w = " ".join(_ARROWS.sub("", " " + words.casefold()).replace("-", " ").split())
    w = re.sub(r"^(?:simple|basic|new|little|small|big|red|nice|other|nouveau|nouvelle|petit|petite|simple) (?=\w)", "", w)
    w = re.sub(r"\b(?:that|which|who) (?:i can|can|you can) (?:move|control)(?: around)?$", "that moves", w)
    w = re.sub(r"\b(?:that|which|who)(?:'s| is| are)? (?:moving|moves around|move|moves in all directions|can move)$", "that moves", w)
    w = re.sub(r"\bi can (?:move|control)$", "that moves", w)
    w = re.sub(r"\b(?:that|which|who) can jump$|\b(?:that|which) (?:walks|moves|runs) (?:and|et) jumps?$", "that jumps", w)
    w = re.sub(r"^(controllable|movable|moveable|moving) (\w+)$", r"\2 that moves", w)
    tries = [w]
    if w.endswith(" that moves") and w.split()[0] in ("player", "character", "hero"):
        tries.append(w.split()[0])
    if re.search(r"^(?:player|character|hero) that ", w) and "jump" in w:
        tries.append("platform player")
    if re.search(r"^(?:enemy|enemies|monster|zombie|alien|robot|ghost)\b.* (?:follow|chase|attack|run)s?", w):
        tries.append("enemy")
    if re.search(r"^camera\b.*(?:follow|suit)", w):
        tries.append("camera" if space == "2d" else "")
    for t in (*tries, _FRENCH.get(w, ""), _FRENCH.get(re.sub(r"s\b", "", w), "")):
        if not t:
            continue
        for form in dict.fromkeys((t, re.sub(r"ies\b", "y", t), re.sub(r"(?<=[a-z]{2})s$", "", t))):
            if p := pieces.called(form, space):
                return "piece", p
            if form in _CLASSES:
                return "class", _CLASSES[form][space == "3d"]
    squashed = re.sub(r"\W", "", w)
    if m := re.fullmatch(r"(\w+?)(?:2d|3d)?(?:node)?", squashed):
        for two, three in _CLASSES.values():
            for c in (two, three):
                if c.casefold() in (squashed, m[1] + ("3d" if space == "3d" else "2d"), m[1]):
                    return "class", c
    return None


_WHERE = (
    r"(?:(?P<side>(?:to the |on the |[àa] )?(?:left|right|gauche|droite)(?: side)? of|next to|clos(?:e|er) to|beside|near(?:er to)?|by|(?:right )?above|over|below|under(?:neath)?|on top of|on|onto|in front of|behind|[àa] c[ôo]t[ée] (?:de|du)|au[- ]dessus (?:de|du)|en[- ]dessous (?:de|du)|sous|sur|devant|derri[èe]re) (?P<by>.+)"
    r"|(?:at|to|in|on|[àa]|en|dans|au) (?:the |le |la )?(?P<spot>(?:middle|cent(?:er|re)|milieu)(?: of the screen)?|top left(?: corner)?|top right(?: corner)?|bottom left(?: corner)?|bottom right(?: corner)?|left(?: side)?|right(?: side)?|top|bottom|(?:en )?(?:haut|bas) [àa] (?:gauche|droite)|haut|bas|gauche|droite)(?: (?:of|de) (?:the screen|l'[ée]cran))?"
    rf"|(?:at|to|[àa]|en) (?:position |x )?(?P<x>{_N})(?:,| and| et| by|,? y)? (?P<y>{_N})(?:(?:,| and|,? z)? (?P<z>{_N}))?)"
)


def _where(m: dict) -> dict:
    """Where it is to be: {"beside": words, "side"}, {"spot": ...} or {"at": [...]}."""
    if m.get("by"):
        s = m["side"].casefold()
        side = "left" if re.search("left|gauche", s) else "above" if re.search("above|over|dessus", s) else "below" if re.search("below|under|dessous|sous", s) else "on" if re.fullmatch("on|onto|on top of|sur", s) else "front" if re.search("front|devant", s) else "behind" if re.search("behind|derri", s) else "right"
        return {"beside": m["by"], "side": side}
    if m.get("spot"):
        s = m["spot"].casefold()
        x = 0.1 if re.search("left|gauche", s) else 0.9 if re.search("right|droite", s) else 0.5
        y = 0.12 if re.search("top|haut", s) else 0.85 if re.search("bottom|bas", s) else 0.5
        return {"spot": [x, y]}
    if m.get("x"):
        return {"at": [number(m[k]) for k in "xyz" if m.get(k)]}
    return {}


def _adds(t: str) -> list[dict] | None:
    """"add 5 coins", "a red platform called Bridge next to the player"."""
    m = _full(rf"{_ADD} (?P<rest>.+)", t)
    if not m:
        return None
    rest, op = m["rest"], {"do": "add"}
    if n := re.search(r",? (?:in|en) (?P<d>[23]) ?d$", rest, _I):
        op["space"] = n["d"] + "d"
        rest = rest[: n.start()]
    if n := re.search(r",? (?:called|named|with the name|nomm[ée]e?|qui s'appelle|appel[ée]e?) \"?(?P<n>[\w][\w ]{0,30}?)\"?(?= (?:next to|above|below|on|at|under|in|to)\b|$)", rest, _I):
        op["name"] = _node_name(n["n"])
        rest = rest[: n.start()] + rest[n.end() :]
    if n := re.search(r",? (?:that says|saying|with the (?:text|words?)|with text|qui dit|avec le texte|o[ùu] il est [ée]crit) \"?(?P<t>.+?)\"?$", rest, _I):
        op["text"] = n["t"][:1].upper() + n["t"][1:]
        rest = rest[: n.start()]
    if (n := re.search(rf" {_WHERE}$", rest, _I)) and not (n["by"] and re.match(r"(?:under|in|sous)", n["side"], _I) and re.search(r"collision|camera|sprite|node", rest, _I)):
        op |= _where(n.groupdict())
        rest = rest[: n.start()]
    elif n := re.search(r" (?:to|as (?:a )?child of|inside|into|under|in|[àa]|au|dans) (?P<u>(?:the |my |le |la |l')(?!scene|game|screen|middle|cent|top|bottom|left|right|milieu|haut|bas|gauche|droite)[\w ]+)$", rest, _I):
        op["under"] = n["u"]
        rest = rest[: n.start()]
    if n := re.search(r" (?:in a (?:row|line)|en ligne|d'affil[ée]e)$", rest, _I):
        rest = rest[: n.start()]
    c = _full(rf"(?:(?P<n>{_N}|a few|some|several|quelques|des) (?:more )?|(?:another|one more|(?:encore )?une? autre|{_THE})\s*(?:more |other )?)(?P<what>.+)", rest)
    if not c:
        return None
    op["count"] = min(20, int({"a few": 3, "some": 3, "several": 4, "quelques": 3, "des": 3}.get((c["n"] or "one").casefold()) or number(c["n"])) if c["n"] else 1)
    thing = c["what"]
    if look := re.search(rf"\b({blender._COLOUR})\b", thing, _I):
        plain = " ".join((thing[: look.start()] + thing[look.end() :]).split())
        op["color"], thing = blender._COLOURS[look[1].casefold()], plain
    if big := re.match(r"(?:(very |really |tr[èe]s )?(big|large|huge|giant|small|tiny|little|gros|grosse|grande?|petite?|[ée]norme) )(?=\w)", thing, _I):
        op["scale"] = {"big": 1.6, "large": 1.6, "gros": 1.6, "grosse": 1.6, "grand": 1.6, "grande": 1.6, "huge": 3.0, "giant": 3.0, "énorme": 3.0, "enorme": 3.0}.get(big[2].casefold(), 0.6 if big[2].casefold() != "tiny" else 0.35)
        thing = thing[big.end() :]
    if what(thing, "2d") is None and what(thing, "3d") is None:
        return None
    if op["count"] == 1 and c["n"] is None and re.search(r"[^s]s$", re.split(r" (?:that|which|who|i can|with|qui|avec) ", thing)[0]) and not (pieces.called(thing, "2d") or pieces.called(thing, "3d")):
        op["count"] = 3  # "add coins"
    op["thing"] = thing
    return [op]


def _node_name(words: str) -> str:
    return "".join(w[:1].upper() + w[1:] for w in re.findall(r"\w+", words)) or "Node"


_DIRECTION = {"up": (0, -1), "higher": (0, -1), "haut": (0, -1), "down": (0, 1), "lower": (0, 1), "bas": (0, 1), "left": (-1, 0), "gauche": (-1, 0), "right": (1, 0), "droite": (1, 0), "forward": (0, 2), "closer": (0, 2), "back": (0, -2), "backwards": (0, -2)}
_MORE = {  # what is said of a thing: the numbers of its script that change, and how
    "faster": (("speed",), 1.5), "quicker": (("speed",), 1.5), "plus vite": (("speed",), 1.5), "plus rapide": (("speed",), 1.5), "slower": (("speed",), 0.67), "moins vite": (("speed",), 0.67), "plus lent": (("speed",), 0.67), "plus lente": (("speed",), 0.67),
    "jump higher": (("jump",), 1.25), "sauter plus haut": (("jump",), 1.25), "jump lower": (("jump",), 0.8), "jump less": (("jump",), 0.8), "sauter moins haut": (("jump",), 0.8), "shoot faster": (("each",), 0.6), "shoot slower": (("each",), 1.6), "heavier": (("gravity", "mass"), 1.5), "lighter": (("gravity", "mass"), 0.67),
    "move faster": (("speed",), 1.5), "run faster": (("speed",), 1.5), "walk faster": (("speed",), 1.5), "go faster": (("speed",), 1.5), "aller plus vite": (("speed",), 1.5), "move slower": (("speed",), 0.67), "go slower": (("speed",), 0.67), "walk slower": (("speed",), 0.67), "run slower": (("speed",), 0.67),
    "bounce more": (("physics_material_override:bounce",), 1.2), "bounce less": (("physics_material_override:bounce",), 0.7),
}  # fmt: skip
_BIGGER = {"bigger": 1.5, "larger": 1.5, "smaller": 0.67, "plus grand": 1.5, "plus grande": 1.5, "plus gros": 1.5, "plus grosse": 1.5, "plus petit": 0.67, "plus petite": 0.67, "wider": (1.5, 1), "longer": (1.5, 1), "narrower": (0.67, 1), "shorter": (0.67, 1), "taller": (1, 1.5), "higher": (1, 1.5), "flatter": (1, 0.67), "plus large": (1.5, 1), "plus long": (1.5, 1), "plus longue": (1.5, 1), "plus haut": (1, 1.5)}


def match(text: str) -> list[dict] | None:
    """The fixed actions a request is, or None."""
    t = _plain(text)
    if not t or len(t) > 200:
        return None
    return godot_rules._to_level(t) or _editor(t) or _whole_game(t) or godot_rules.match(t, number, _N, _PRESS) or _ability(t) or _changes(t) or _adds(t)


def _whole_game(t: str) -> list[dict] | None:
    m = _full(r"(?:make|create|build|start|new|give me|fais|cr[ée]e[rz]?)(?:[- ]moi| me)? (?:(?:a|an|the|un|une|le|la) )?(?:new |small |little |simple |petit |nouveau )*(?P<g>.+)", t)
    if m:
        for name, pattern in _GAMES.items():
            if _full(pattern, m["g"]):
                return [{"do": "game", "game": name}]
    return None


def _editor(t: str) -> list[dict] | None:
    """What is done with the editor, not in the scene."""
    game = r"(?:the |my |le |mon )?(?:game|project|jeu|projet|it)"
    if _full(rf"(?:run|play|start|launch|test|try|lance[rz]?|joue[rz]?|teste[rz]?|d[ée]marre[rz]?|essaie|essaye[rz]?)(?: {game})?(?: again)?", t) and not _full(r"(?:play|start|try|test|joue)", t):
        return [{"do": "run", "scene": ""}]
    if _full(r"(?:run|play|start|launch|test|try|lance[rz]?|joue[rz]?|teste[rz]?) (?:only )?(?:this|the|the current|cette|la) (?:scene|level|sc[èe]ne)", t):
        return [{"do": "run", "scene": "current"}]
    if _full(rf"(?:stop|close|quit|end|exit|arr[êe]te[rz]?|ferme[rz]?|quitte[rz]?) (?:running |playing )?(?:the |my |le |mon )?(?:game|jeu)|stop running(?: {game})?|stop (?:the )?(?:run|scene)", t):
        return [{"do": "stop"}]
    if _full(r"(?:save|enregistre[rz]?|sauvegarde[rz]?)(?: (?:it|this|the scene|my scene|the project|my project|everything|all|la sc[èe]ne|le projet|tout|[çc]a))?", t):
        return [{"do": "save"}]
    if m := _full(rf"(?:(?:go|switch|change) (?:back )?to|show(?: me)?|open|va (?:en|dans|sur)|passe en|montre(?:-moi)?|ouvre) (?:the |la |le |les )?(?P<w>2 ?d|3 ?d|scripts?(?: editor)?|code(?: editor)?|asset (?:store|library|lib))(?: (?:view|mode|editor|tab|screen|vue))?|(?P<w2>[23] ?d)(?: (?:view|mode|vue))?", t):
        w = (m["w"] or m["w2"]).casefold().replace(" ", "")
        return [{"do": "screen", "to": "2D" if w == "2d" else "3D" if w == "3d" else "AssetLib" if w.startswith("asset") else "Script"}]
    if m := _full(rf"(?:create|make|add|new|start|cr[ée]e[rz]?|fais|ajoute[rz]?|nouvelle)(?: me)?(?: (?:a|an|une?))?(?: (?:new|empty|nouvelle))* ?(?P<d>2 ?d|3 ?d|ui|user interface)? ?(?:scene|level|sc[èe]ne|niveau)(?: (?:in|en) (?P<d2>2 ?d|3 ?d))?(?: (?:called|named|nomm[ée]e?|qui s'appelle|appel[ée]e) \"?(?P<n>{_NAME})\"?)?", t):
        d = (m["d"] or m["d2"] or "").casefold().replace(" ", "")
        return [{"do": "scene", "space": {"2d": "2d", "3d": "3d", "ui": "ui", "userinterface": "ui"}.get(d, ""), "name": _node_name(m["n"]) if m["n"] else ""}]
    if m := _full(rf"(?:open|show(?: me)?|go to|edit|ouvre|montre(?:-moi)?|va (?:sur|dans)) (?:the |my |la |le )?(?:(?:scene|sc[èe]ne|level|niveau) (?:called |named )?(?P<a>{_NAME})|(?P<b>{_NAME}) (?:scene|level))", t):
        return [{"do": "open", "name": m["a"] or m["b"]}]
    if m := _full(rf"(?:open|show(?: me)?|go to|edit|read|ouvre|montre(?:-moi)?|modifie) (?:the |my |le |la )?(?:(?:script|code) (?:of |for |de |du |d')(?:the |my |la |le |l')?(?P<a>{_NAME})|(?P<b>{_NAME})(?:'s)? (?:script|code)|(?P<c>(?:its |the |this |son |le )?(?:script|code)))", t):
        return [{"do": "edit", "who": m["a"] or m["b"] or "it"}]
    if m := _full(rf"(?:set|make|use|choose|mets) (?:(?:this(?: scene)?|the current scene|cette sc[èe]ne)|(?:the )?(?P<n>{_NAME})(?: scene)?) (?:as |the |as the |to be the |comme )+(?:main scene|start(?:ing)? scene|first scene|sc[èe]ne principale)", t):
        return [{"do": "main", "name": m["n"] or ""}]
    if m := _full(rf"(?:set|make|change) (?:the )?(?:window|game|screen)(?: size)?(?: to)? (?P<w>\d{{3,4}}) ?(?:by|x|×|par) ?(?P<h>\d{{3,4}})", t):
        return [{"do": "window", "size": [int(m["w"]), int(m["h"])]}]
    if m := _full(rf"(?:rename|call|name) (?:the |my )?(?:game|project)(?: to| as)? \"?(?P<n>{_NAME})\"?", t):
        return [{"do": "title", "name": m["n"]}]
    return None


def _changes(t: str) -> list[dict] | None:
    """What happens to things that are there."""
    who = rf"(?P<who>{_IT}|(?:{_THE})[\w][\w' ]{{0,40}}?)"
    if m := _full(rf"(?:delete|remove|erase|get rid of|take away|supprime[rz]?|enl[èe]ve[rz]?|efface[rz]?|retire[rz]?|vire) {who}", t):
        return None if re.search(r"\b(?:project|file|folder|game|projet|fichier|dossier)\b", m["who"], _I) else [{"do": "delete", "who": m["who"]}]
    if m := _full(rf"(?:rename|call|name|renomme[rz]?|appelle) {who} (?:to |as |en )?\"?(?P<n>[\w][\w ]{{0,30}})\"?", t):
        return [{"do": "rename", "who": m["who"], "name": _node_name(m["n"])}]
    if m := _full(rf"(?:duplicate|copy|clone|duplique[rz]?|copie[rz]?) {who}(?: (?P<n>{_N}) (?:times|fois))?", t):
        return [{"do": "copy", "who": m["who"], "count": int(number(m["n"])) if m["n"] else 1}]
    if m := _full(rf"(?:select|s[ée]lectionne[rz]?) {who}", t):
        return [{"do": "select", "who": m["who"]}]
    if m := _full(rf"(?:(?:put|move|mets|d[ée]place[rz]?) {who} (?:inside(?: of)?|into|under|as (?:a )?child of|dans)|make {who.replace('who', 'who2')} (?:a |the )?(?:child|part) of) (?P<to>.+)", t):
        return [{"do": "under", "who": m["who"] or m["who2"], "to": m["to"]}]
    if m := _full(rf"(?P<v>hide|show|cache[rz]?|montre[rz]?|affiche[rz]?)(?: me)? {who}", t):
        return [{"do": "set", "who": m["who"], "props": {"visible": "false" if re.match("hide|cache", m["v"], _I) else "true"}}]
    if m := _full(rf"(?:move|push|shift|bring|nudge|d[ée]place[rz]?|bouge[rz]?|monte[rz]?|descends?|raise|lower)(?: {who})?(?: (?:by )?(?:(?P<n>{_N}) ?(?:pixels?|px|units?|met(?:er|re)s?|m)?|(?P<bit>a (?:little )?bit|a little|slightly|a lot|un peu|beaucoup)))?(?: (?:to the |towards the |vers (?:la |le )?|[àa] |en )?(?P<w>{'|'.join(_DIRECTION)}))?(?: (?:by )?(?:(?P<n2>{_N}) ?(?:pixels?|px|units?|met(?:er|re)s?|m)?|(?P<bit2>a (?:little )?bit|a little|slightly|a lot|un peu|beaucoup)))?", t):
        way = m["w"] or ("up" if re.match("raise|monte", t, _I) else "down" if re.match("lower|descend", t, _I) else "")
        if way:
            much = m["n"] or m["n2"]
            return [{"do": "move", "who": m["who"] or "it", "way": list(_DIRECTION[way.casefold()]), "by": number(much) if much else 0, "much": 0.4 if re.search("bit|little|slight|peu", m["bit"] or m["bit2"] or "", _I) else 3 if m["bit"] or m["bit2"] else 1}]
    if (m := _full(rf"(?:move|put|place|bring|set|mets|place[rz]?|d[ée]place[rz]?|pose[rz]?) {who} {_WHERE}", t)) and not re.match(rf"(?:an?|une?|some|des|another|{_N}) (?!of)", m["who"], _I):
        return [{"do": "place", "who": m["who"], **_where(m.groupdict())}]
    if m := _full(rf"(?:rotate|turn|spin|tilt|tourne[rz]?|incline[rz]?) {who}(?: (?:by |of |de )?(?P<n>{_N}) ?(?:degrees?|°|deg|degr[ée]s?))?(?: (?:to the )?(?P<w>left|right|clockwise|counter[- ]?clockwise|gauche|droite))?", t):
        if m["n"] or m["w"]:
            return [{"do": "turn", "who": m["who"], "by": (number(m["n"]) if m["n"] else 90) * (-1 if m["w"] and re.match("left|counter|gauche", m["w"], _I) else 1)}]
    much = r"(?P<much>a (?:little )?bit |a little |slightly |much |a lot |way |even |un peu |beaucoup |encore )?"
    if m := _full(rf"(?:fais|faire) sauter {who} {much}(?P<how>plus|moins) haut", t):
        return [{"do": "numbers", "who": m["who"], "props": ["jump"], "by": 1.25 if m["how"].casefold() == "plus" else 0.8}]
    if m := _full(rf"(?:make|let|have|rends?|fais|mets) {who} {much}(?:to )?(?P<how>{'|'.join(sorted(map(re.escape, _MORE), key=len, reverse=True))})", t):
        props, by = _MORE[m["how"].casefold()]
        return [{"do": "numbers", "who": m["who"], "props": list(props), "by": _more(by, m["much"])}]
    if m := _full(rf"(?:make|rends?|fais) {who} {much}(?P<how>{'|'.join(sorted(map(re.escape, _BIGGER), key=len, reverse=True))})", t):
        by = _BIGGER[m["how"].casefold()]
        return [{"do": "size", "who": m["who"], "by": [_more(b, m["much"]) for b in (by if isinstance(by, tuple) else (by, by))]}]
    if m := _full(rf"(?:make|scale|resize) {who} (?:(?P<n>{_N}) times|(?P<w>twice|half|double|three times)(?: as)?) ?(?:as )?(?:big(?:ger)?|large[r]?|size|its size|the size|small(?:er)?)?(?: (?:as (?:big|large)|the size))?", t):
        by = {"twice": 2, "double": 2, "half": 0.5, "three times": 3}.get((m["w"] or "").casefold()) or number(m["n"])
        return [{"do": "size", "who": m["who"], "by": [1 / by if re.search("small", t, _I) and by > 1 else by] * 2}]
    if m := _full(rf"{_SET} (?!(?:the )?colou?r of){who} (?:to |in |en )?(?:be )?(?P<c>{blender._COLOUR})", t):
        return [{"do": "color", "who": m["who"], "color": blender._COLOURS[m["c"].casefold()]}]
    if m := _full(rf"(?:change|set|make) (?:the )?colou?r of {who} (?:to |in )?(?P<c>{blender._COLOUR})|(?:change|set|make) {who.replace('who', 'who2')}(?:'s)? colou?r (?:to )?(?P<c2>{blender._COLOUR})", t):
        return [{"do": "color", "who": m["who"] or m["who2"], "color": blender._COLOURS[(m["c"] or m["c2"]).casefold()]}]
    if m := _full(rf"(?:change|set|make|write|mets|change[rz]?)(?: the| le)? (?:text|words|title|texte|titre)(?: (?:of|on|in|de|du|sur) {who})? (?:to |say |en |[àa] )?(?:say )?\"?(?P<x>.+?)\"?|(?:make|let) {who.replace('who', 'who2')} say \"?(?P<x2>.+?)\"?", t):
        words = m["x"] or m["x2"]
        return [{"do": "text", "who": m["who"] or m["who2"] or "", "text": words[:1].upper() + words[1:]}]
    if m := _full(rf"(?:set|change|put|mets|r[èe]gle[rz]?) (?:the |its |his |le |la |sa |son )?(?P<p>[\w][\w ]{{1,30}}?)(?: (?:of|de|du) {who})? (?:to|at|on|[àa]|sur) (?P<v>-?\d+(?:[.,]\d+)?|{_N}|true|false|off|yes|no)(?: ?(?:pixels|px|degrees|seconds|percent|%))?|(?:set|change|put) (?:the |my )?(?P<who2>[\w]+)(?:'s)? (?P<p2>[\w][\w ]{{1,30}}?) (?:to|at) (?P<v2>-?\d+(?:[.,]\d+)?|{_N}|true|false)", t):
        v = (m["v"] or m["v2"]).casefold()
        return [{"do": "number", "who": m["who"] or m["who2"] or "it", "name": m["p"] or m["p2"], "value": "true" if v in ("true", "on", "yes") else "false" if v in ("false", "off", "no") else f"{number(v):g}"}]
    if m := _full(rf"(?:give|let|make|have|donne[rz]?) {who} (?:a )?(?P<n>double|triple|{_N}) (?:jumps?|sauts?)|(?:let|make|allow) {who.replace('who', 'who2')} (?:to )?(?:double[- ]jump|jump twice)", t):
        n = {"double": 2, "triple": 3}.get((m["n"] or "double").casefold()) or int(number(m["n"]))
        return [{"do": "number", "who": m["who"] or m["who2"], "name": "jumps", "value": str(n)}]
    return None


_KEY = r"(?:shift|space(?: ?bar)?|control|ctrl|alt|tab|enter|[a-z0-9]|maj|espace)"
_PRESS = rf",? (?:(?:when|while|if|as long as|by|quand|si|en) ?(?:ever )?(?:i |the player |j'|you )?(?:press(?:es|ing)?|hold(?:s|ing)?|push(?:es)?|appui[es]?|appuyant)(?: down)?(?: on| sur)? |with |using |on |avec )(?:the |la touche |la |le )?(?:letter )?(?P<key>{_KEY})(?: key| button| bar)?"
_ABILITIES = (  # (ready-made ability, what is said, who has it when nobody is named)
    ("dash", r"(?:do a |a )?dash(?:es|ing)?(?: ability| move| forward)?|foncer|un dash", "player"),
    ("sprint", r"(?:a )?sprint(?:s|ing)?(?: ability| button)?|run(?:s)?(?: faster)?|courir(?: plus vite)?", "player"),
    ("trail", r"(?:leaves?|has|have) (?:a )?(?:trail|dots|traces)(?: (?:behind|of) ?.{0,30})?|(?:a )?trail(?: (?:behind|of) ?.{0,30})?|(?:laisse[rz]? )?(?:une )?tra[iî]n[ée]e(?: .{0,20})?", "player"),
    ("spin", r"(?:spin|rotate|turn)(?:s|ing)?(?: around)?(?: (?:all the time|forever|constantly|slowly|on itself|by itself|itself|non[- ]?stop))?|tourner(?: sur (?:elle|lui)[- ]m[êe]me)?(?: tout le temps)?", "it"),
    ("float", r"(?:float|hover|bob)(?:s|ing)?(?: up and down)?(?: a bit)?|(?:move|go)(?:es|s)? up and down|flotter|monter et descendre", "it"),
    ("pulse", r"(?:pulse|pulsate|breathe|throb)(?:s)?|(?:get|become)s? bigger and smaller(?: all the time)?|pulser", "it"),
    ("rainbow", r"(?:have |a )?rainbow(?: colou?rs?)?(?: effect)?|change(?:s)? (?:its )?colou?rs?(?: (?:over time|all the time|constantly|slowly))?|arc[- ]en[- ]ciel|changer de couleur(?: tout le temps)?", "it"),
    ("look at mouse", r"(?:look|aim|point|face|turn)(?:s)? (?:at|to|towards?) (?:the |my )?(?:mouse|cursor|pointer)|regarder la souris|viser la souris", "player"),
    ("follow mouse", r"follow(?:s)? (?:the |my )?(?:mouse|cursor|pointer)|suivre la souris", "it"),
    ("wrap around", r"wrap(?:s)? around(?: the (?:screen|edges?))?|(?:come|appear)(?:s)? (?:back )?(?:out )?(?:on|at|from) the other side(?: .{0,30})?", "player"),
    ("stay on screen", r"(?:stay|remain|be kept)(?:s)? (?:on|in|inside|within)(?: the)? (?:screen|view|window)|(?:not|never) (?:be able to )?(?:leave|go off|exit) the screen|rester (?:sur|dans) l'[ée]cran", "player"),
    ("wander", r"(?:walk|move|run|go)(?:s)? (?:around )?(?:randomly|at random|by (?:itself|themselves)|on (?:its|their) own|aimlessly|around)|wander(?:s)?(?: around)?|se (?:promener|balader)(?: au hasard)?", "enemy"),
    ("chase", r"(?:chase|hunt|follow|attack|come after|run after|go after|run towards?|come (?:at|towards?))(?:s)? (?:me|the player|him|her|the hero)|(?:poursuivre|suivre|attaquer) (?:moi|le joueur|le h[ée]ros)|(?:me )?(?:poursuivre|suivre)", "enemy"),
    ("patrol", r"(?:walk|move|go|run|fly|swim|slide)(?:s)? (?:back and forth|to and fro|from (?:side to side|left to right|one side to the other)|left and right|between two points)|patrol(?:s)?(?: around)?|patrouiller|faire des allers[- ]retours|aller et venir", "enemy"),
    ("run away", r"(?:run|move|go)(?:s)? away(?: from (?:me|the player))?|flee(?:s)?(?: from (?:me|the player))?|(?:avoid|escape from)(?:s)? (?:me|the player)|fuir(?: le joueur)?|s'enfuir", "enemy"),
    ("magnet", r"(?:attract|pull|suck in|collect)(?:s)? (?:the |nearby |all |near )*coins?(?: (?:from far away|that are near|nearby|like a magnet))?|(?:a )?(?:coin )?magnet(?: ability)?|un aimant", "player"),
    ("enemy gun", r"(?:shoot|fire)(?:s|ing)?(?: bullets)?(?: back)? at (?:me|the player)|tirer sur (?:moi|le joueur)", "enemy"),
    ("gun", r"(?:shoot|fire)(?:s|ing)?(?: bullets?)?(?: (?:with|at) the mouse| when i click| at the cursor)?|tirer", "player"),
    ("explosion", r"(?:explode|burst|blow up)(?:s)?(?: (?:when|if|once) (?:it|they|he|she) (?:dies?|is (?:dead|hit|killed|shot|destroyed)|are (?:hit|killed|shot)|disappears?|goes? away))?|(?:an? )?explosion(?: (?:effect|when it dies))?|exploser(?: quand .{0,20})?", "enemy"),
    ("respawn", r"(?:respawn|come back|reappear)(?:s)?(?: after (?P<sec>\d+|a few|one|two|three|five|ten) seconds?| after a while)?|r[ée]appara[iî]tre(?: .{0,20})?", "it"),
)  # fmt: skip


def _ability(t: str) -> list[dict] | None:
    """"make the player dash when I press shift", "let the enemies shoot at me"."""
    key = ""
    if m := re.search(rf"{_PRESS}$", t, _I):
        key, t = m["key"], t[: m.start()]
    elif m := re.match(rf"(?:{_PRESS[3:]})[, ]+(?P<rest>.+)$", t, _I):
        key, t = m["key"], m["rest"]
    if m := _full(rf"(?:fais|faire) (?P<v>tourner|flotter|exploser|tirer|fuir|pulser|sauter) (?P<w>.+)", t):
        t = f"fais {m['w']} {m['v']}"
    if m := _full(r"(?P<w>.+?) (?:can't|cannot|can not|should not|shouldn't|must not) (?:be able to )?(?:leave|go off|exit|get out of) the (?:screen|window|view)", t):
        t = f"{m['w']} should stay on screen"
    if m := _full(r"(?:make |let |have )?(?:the |my |all the )?coins? (?:that are near )?(?:fly|flies|come|go|move)s? to(?:wards?)? (?P<w>.+)", t):
        t = f"give {m['w'] if m['w'].casefold() != 'me' else 'the player'} a magnet"
    who = r"(?P<who>(?:the |my |all |every |each |it|them|this|that|le |la |les |l'|mon )[\w ]*?|it|them|[\w]+)"
    for name, said, nobody in _ABILITIES:
        for frame in (rf"(?:make|let|have|allow|help|fais|laisse|permets [àa]) {who} (?:to |be able to |can )*(?:{said})", rf"{who} (?:should |can |must |needs to |has to |peut |doit )(?:be able to |also )*(?:{said})", rf"(?:add|give|ajoute|donne|put|mets) (?:{said}) (?:to|on|for|[àa]|au|sur) {who}", rf"(?:give|donne) {who} (?:the ability to |the power to )?(?:{said})", rf"(?:add|ajoute|i want to|let me|i can) (?:{said})", *((rf"(?:{who} )(?:{said})",) if key else ())):
            if m := _full(frame, t):
                w = (m.groupdict().get("who") or "").strip()
                if w.casefold() in ("me", "i", "to"):
                    w = "the player"
                if name == "gun" and re.search(r"enem|alien|monster|zombie|ennemi", w, _I):
                    return [{"do": "ability", "name": "enemy gun", "who": w}]
                if name in ("spin", "sprint") and not w or name == "chase" and re.search(r"\bcam[ée]ra\b", w, _I):
                    return None  # a camera that follows is another thing
                op = {"do": "ability", "name": name, "who": w or nobody}
                if key:
                    if name not in ("dash", "sprint", "gun"):
                        return None  # a key for something else: the model
                    op["key"] = key.casefold()
                if name == "sprint" and not key and "sprint" not in t.casefold():
                    return None
                if m.groupdict().get("sec"):
                    op["seconds"] = number({"a few": "4"}.get(m["sec"].casefold(), m["sec"]))
                return [op]
    return None


def _more(by: float, much: str | None) -> float:
    if not much:
        return by
    if re.search("bit|little|slight|peu", much, _I):
        return 1 + (by - 1) * 0.4
    return 1 + (by - 1) * 2 if by > 1 else by * by if re.search("much|lot|way|beaucoup", much, _I) else by


_ASKS = (
    ("scene", r"what(?:'s| is| do i have| have i got) in (?:the|my|this) (?:scene|level|game)|what (?:nodes|things|objects) (?:are there|do i have)(?: in (?:the|my) (?:scene|game))?|(?:describe|read|tell me about) (?:the|my|this) scene|qu'est[- ]ce qu'il y a dans (?:la|ma) sc[èe]ne"),
    ("scenes", r"(?:what|which) (?:scenes|levels) (?:are there|do i have)|list (?:the |my )?scenes|quelles sc[èe]nes"),
    ("error", r"what(?:'s| is| does| are) (?:the |this |that )?(?:errors?|problem|mistake|bug|wrong)(?: (?:say|mean|with (?:the|my) (?:game|script|code)))?|why (?:does(?:n't| not)|is(?:n't| not)|won't|did) (?:it|the game|my game|this|that|the script)(?: not)? ?(?:work(?:ing)?|run(?:ning)?|start|crash(?:ed|ing)?|close)?|(?:are there|do i have|is there) (?:any |an )?(?:errors?|problems?|mistakes?)|read (?:me )?the errors?|(?:quelle est|c'est quoi) (?:l'erreur|le probl[èe]me)|pourquoi (?:[çc]a|le jeu) ne (?:marche|fonctionne|se lance) pas"),
    ("numbers", r"what can i change (?:on|about|in|for) (?P<who>.+)|(?:how fast|how big) is (?P<who2>.+)|what(?:'s| is) the (?P<p>[\w ]+?) of (?P<who3>.+)"),
    # "OK, read the code." (user's test, 2026-12-23: "Say which one, or click on it first")
    ("code", r"(?:read|explain|understand|look at|check|go through|describe|tell me about|summari[sz]e|lis|explique|regarde|comprends)(?:[- ]moi| me| to me)? (?:the |this |that |its |my |all the |le |la |ce |mon |ma )?(?:(?P<who>[\w' ]{2,30}?)(?:'s)? )?(?:code|scripts?)(?: (?:of|for|from|on|de|du|des) (?:the |my |la |le )?(?P<who2>[\w' ]{2,30}))?"
        r"|what (?:does|do|is) (?:the |this |that |my |its )?(?:(?P<who4>[\w' ]{2,30}?)(?:'s)? )?(?:code|scripts?) (?:do|does|for|about|doing)(?: here)?|(?:what is|what's) (?:this |the )?(?:code|script)(?: (?:for|about))?"
        r"|how (?:does|do) (?P<who3>(?:the |this |that |my )?[\w' ]{2,30}?) (?:work|move|jump|walk|shoot|die|fly|behave)s?(?: here| now)?|why (?:does|do|can|is|are|won't|doesn't|don't|can't|isn't)(?: (?P<who5>(?:the |this |that |my )?[\w']{2,20}(?: \w+)??))? ?(?:not )?(?:move|jump|walk|shoot|fall|fly|moving|jumping|falling|stuck)(?:ing)?(?: .{1,30})?"
        r"|(?:what|which) (?:keys|buttons|controls)(?: (?:do|does|can|should|move|moves|make|makes|to|are there|are used|is) ?.{0,40})?|how (?:do|can) (?:i|you|we) (?:play|move|control|jump|shoot)(?: .{1,30})?|comment (?:marche|fonctionne|bouge|saute) (?P<who6>.{2,30})|que fait (?:le|ce) (?:code|script)|quelles (?:touches|commandes)(?: .{1,30})?"),
)  # fmt: skip


def _asked(t: str) -> tuple[str, ...] | None:
    for how, pattern in _ASKS:
        if m := _full(pattern, t):
            g = m.groupdict()
            return ("ask", how, next((g[k] for k in ("who", "who2", "who3", "who4", "who5", "who6") if g.get(k)), ""), g.get("p") or ("speed" if g.get("who2") and "fast" in t.casefold() else ""))
    return None


_UNDO = re.compile(r"^(?:undo|undo (?:it|that|this|the last (?:one|thing|change))|take (?:it|that) back|annule(?: [çc]a)?|(?P<redo>redo(?: (?:it|that))?|refais(?: [çc]a)?))(?: (?P<n>twice|\d|two|three|four|five|deux|trois|quatre|cinq)(?: (?:times|fois))?)?$", _I)
_BIG = re.compile(rf"^(?:{_ADD}|make|let|have|when(?:ever)?|if|every|each|write|program|script|code|connect|give|change|fix|repair|replace|implement|quand|si|[ée]cris|programme|r[ée]pare|corrige|donne|show|display|after|as soon as|once|while|until|there (?:should|must|has to) be|play|use|allow|start with|affiche|apr[èe]s|d[èe]s que|toutes les) .+"
    r"|^i (?:can|should be able to|must be able to|win|lose|die)\b.+"
    r"|^(?:the |my |all |each |every |it |they |le |la |les |l'|mon |je )(?:.{1,60}? )?(?:should|shouldn't|must|needs?|has to|have to|can|can't|cannot|turns?|gets?|becomes?|appears?|disappears?|dies?|loses?|wins?|starts?|stops?|doit|doivent|peut|peuvent|devient|appara[iî]t|dispara[iî]t|meurt|gagne|perd)\b.*", _I)
_NOT_IT = re.compile(r"\b(?:windows? (?:bigger|smaller|full)|volume|brightness|music|spotify|youtube|discord|browser|tab|desktop|reminder|remind me|screenshot|prompt|(?<!show a )(?<!display a )(?<!show the )message|mail|e-mail|note|the pc|the computer|workspace|apollo)\b|^(?:write|[ée]cris) (?:down|this|that)\b|^give me (?:an?|the) (?:idea|answer|example|second|minute)", _I)


def _several(text: str) -> list[dict] | None:
    """"add a ground, a platform player and five coins": each part."""
    if (ops := match(text)) is not None:
        return ops
    t = _plain(text)
    parts = [p.strip(" ,.") for p in re.split(r",? (?:and then|then|and also|and|puis|et puis|et|with|avec) |, |\. ", t) if p.strip(" ,.")]
    if not 2 <= len(parts) <= 12:
        return None
    ops, verb = [], ""
    for p in parts:
        here = match(p)
        if m := re.match(rf"({_ADD}) ", p, _I):
            verb = m[1]
        elif here is None and verb:
            here = match(f"{verb} {p}")
        if here is None:
            return None
        ops += here
    return ops


_SAME_AS = (  # ordinary words for what is there already (109 sentences, 2026-12-24)
    (r"(?:make|let|have|allow) (?P<w>.+?) (?:to )?jump (?:twice|two times|2 times|again in the air|in mid[- ]air)", "let {w} double jump"),
    (r"(?P<v>show|hide) (?P<w>.+?) again", "{v} {w}"),
    (r"add gravity|(?:turn|switch) on (?:the )?gravity", "add gravity to the player"),
    (r"attach a script to (?P<w>.+)", "add a script to {w}"),
    (r"(?:restart|reset|reload) (?:the |my )?game|(?:run|start|play) (?:it|the game) (?:again|over)|relance le jeu|recommence le jeu", "stop the game and start the game"),
    (r"(?:pause|stop) (?:the |my )?game (?:when|if) (?:i |you )?(?:press|hit|push) (?:the )?esc(?:ape)?(?: key)?|(?:let me|i want to(?: be able to)?|make it possible to) pause (?:the |my )?game", "add a pause menu"),
    (r"(?:the |my |this )?(?:game|level|enemies|it)(?: is|'s|s are| are) (?:way |much |a (?:bit|little) )?too (?:hard|difficult|strong)|make (?:the |my )?(?:game|level) (?:a bit |a little |much )?easier|(?:c'est|le jeu est) trop (?:dur|difficile)", "make the enemies slower"),
    (r"(?:the |my |this )?(?:game|level|enemies|it)(?: is|'s|s are| are) (?:way |much |a (?:bit|little) )?too (?:easy|weak)|make (?:the |my )?(?:game|level) (?:a bit |a little |much )?(?:harder|more difficult)|(?:c'est|le jeu est) trop facile", "make the enemies faster"),
    (r"(?:add|give me|write|put)(?: me)? some (?P<w>(?:text|music|gravity|water|sound|space|fog|rain|snow)\b.*)", "add a {w}"),
    (r"where(?: is|'s) (?P<w>(?:the |my )?[\w ]{2,30}?)(?: in the (?:scene|tree|scene tree|level|editor|list))|(?:find|show me) (?P<w2>(?:the |my )?[\w ]{2,30}?) in the (?:scene|tree|scene tree|list)", "select {w}"),
)  # fmt: skip
_SAME_AS = tuple((re.compile(rf"(?:{p})", _I), by) for p, by in _SAME_AS)
_TEMPO = re.compile(r"(?:make |let )?(?:the |my |whole )*game (?:go |run |play |a bit |a little |much |is (?:way |much |a bit )?too )*(?P<a>slower|faster|slow|fast)|(?P<b>slow down|speed up) (?:the |my )?(?:whole )?game|(?P<c>slow down|speed up) time|(?:ralentis|acc[ée]l[èe]re) le jeu", _I)
_SOLID = re.compile(r"(?:the |my )?(?:player|hero|character|he|she|i|it|ball|enemy|enemies|coins?)(?:'s)? (?:is |are |keeps? )?(?:fall(?:s|ing)?|go(?:es|ing)?|walk(?:s|ing)?|pass(?:es|ing)?|drop(?:s|ping)?) (?:right |straight )?through (?P<w>(?:the |my )?[\w ]{2,30}|it)|make (?P<w2>.{2,30}?) solid|(?:le joueur|il) (?:tombe|passe) [àa] travers (?P<w3>.{2,30})", _I)


def _in_our_words(t: str) -> str:
    for pattern, by in _SAME_AS:
        if m := pattern.fullmatch(t):
            g = {k: v or "" for k, v in m.groupdict().items()}
            return by.format(v=g.get("v", ""), w=g.get("w") or g.get("w2", ""))
    return t


def understood(text: str) -> tuple[str, ...] | None:
    t = _plain(text)
    if m := _SOLID.fullmatch(t):
        return ("do", json.dumps([{"do": "solid", "who": m["w"] or m["w2"] or m["w3"]}]))
    if m := _TEMPO.fullmatch(t):
        said = next((m[k] for k in "abc" if m[k]), t).casefold()
        slower = bool(re.match("slow|ralentis", said)) != bool(re.search(r"\btoo\b", t, _I))
        return ("do", json.dumps([{"do": "tempo", "by": 0.75 if slower else 1.33}]))
    if m := _UNDO.match(t):
        return ("redo" if m["redo"] else "undo", str(2 if (m["n"] or "").casefold() == "twice" else int(number(m["n"])) if m["n"] else 1))
    if how := _asked(t) or _asked(" ".join(text.replace("’", "'").split()).strip(" .!?,")):
        return None if how[1] == "code" and re.search(r"\b(?:editor|inspector|dock|viewport|[ée]diteur)\b", t, _I) else how
    if _full(r"(?:fix|repair|corrige[rz]?|r[ée]pare[rz]?)(?: it| that| this| the (?:error|mistake|bug|problem)s?| (?:l'erreur|le bug|[çc]a))?", t):
        return ("plan",)
    if re.search(r"\b(?:window|editor|taskbar|screen brightness|browser|desktop|fen[êe]tre|[ée]diteur)\b", t, _I) and not re.search(r"\d{3,4} ?(?:by|x|×|par) ?\d{3,4}", t):
        return None  # Godot's window, not the game
    if (ops := _several(_in_our_words(t))) is not None:
        return ("do", json.dumps(ops))
    if (who := _about_the_game(text)) is not None:
        return ("ask", "code", who, "")
    if _BIG.match(t) and not _NOT_IT.search(t) and len(t.split()) > 2:
        return ("plan",)
    return None


# Questions whose answer stands in the scripts: "What happens when I fall
# down?", "Why does it get faster?", "Is there a boss in this game?".
_GAME_ASKS = re.compile(
    r"^(?:(?:so|and|okay|ok|but|hey|alors|et|mais)[, ]+)*(?:"
    r"what (?:happens|will happen|would happen|does it do|do i get|makes .{2,40}) ?(?:when|if|once|after|for)?\b.*"
    r"|why (?:do|does|did|is|are|am|isn't|aren't|doesn't|don't|didn't|can't|can|won't|will)\b .+"
    r"|how (?:do|can|could|does one) (?:i|you|we)? ?(?:win|lose|die|move|jump|shoot|attack|run|dash|play|score|heal|fly|swim|climb|get|collect|kill|beat|hit|hurt|escape|reach|finish|restart)\b.*"
    r"|how (?:does|do|did|is|are) (?:the|my|it|he|she|this|that|those|these|they|an?|enem(?:y|ies)|coins?)\b.*"
    r"|how (?:many|much|high|far|big|long|often|strong|fast|quick|quickly|slow|tall|small|hard|heavy|old|wide|deep) .+|what(?:'s| is| are) (?:the |my |its |his |her )?(?:(?:player|enemy|character|jump|walk|run)'?s? )?(?:speed|gravity|jump (?:force|height|strength)|health|goal|score|damage|strength|max(?:imum)? \w+)\b.*|(?:which|what) (?:keys?|buttons?) .+"
    r"|(?P<yes>(?:can|could|does|do|is|are|has|have|will|did) (?:the|my|there|it|he|she|i|this|that|they|an?|enem(?:y|ies)|coins?)\b .+)"
    r"|(?:que|qu'est-ce qui) se passe(?:-t-il)? .+|pourquoi .+|combien .+|comment (?:est-ce qu(?:e |'))?(?:le|la|les|l'|mon|ma|mes|je|il|elle|on|ça|un|une)\b.+|(?P<oui>(?:est-ce qu(?:e |')|y a-t-il |peut-on ).+)"
    r")$", _I)
# About Godot, the PC or Apollo, and wishes that sound like questions.
_NOT_GAME = re.compile(r"\b(?:godot|editor|inspector|export\w*|plugins?|add-?ons?|nodes?|tabs?|page|screen|dock|viewport|install\w*|download\w*|update\w*|steam|apollo|freefall|you|your|computer|pc|files?|folders?|projects?|internet|weather|time is it|today|tomorrow|vous|tu|toi|[ée]diteur|n[œo]e?uds?|fichiers?|projet)\b", _I)


def _about_the_game(text: str) -> str | None:
    """The one that is asked about ("" for the game itself), or None."""
    said = " ".join(text.replace("’", "'").split()).strip(" .!,")
    asks = said.endswith("?")
    said = said.rstrip(" ?")
    if not (m := _GAME_ASKS.match(said)) or len(said.split()) < 3 or (m["yes"] or m["oui"]) and not asks or _NOT_GAME.search(re.sub(r"\bhow (?:do|can|could) you\b", "", said, flags=_I)) or _NOT_IT.search(said):
        return None
    who = re.search(r"\b(?:the|my|this|that|le|la|mon|ma|un|une|an?) (?!game|jeu|level|niveau)(?P<n>[\w']+)", said, _I)
    return who["n"] if who else ""


_PROJECT = r"(?:godot )?(?:projects?|games?|projets?|jeux?)"
_NEW = re.compile(rf"^(?:create|make|start|set up|new|cr[ée]e[rz]?|fais|commence)(?: me)?(?: (?:a|an|un))? ?(?:new |nouveau |empty |vide )*(?P<g>godot )?(?P<d>2 ?d |3 ?d )?{_PROJECT}(?: (?:in|on|with|using|dans|avec) godot)?(?: (?:called|named|nomm[ée]|qui s'appelle|appel[ée]) \"?(?P<n>[\w][\w '-]{{0,40}}?)\"?)?(?: (?:in|on|with|using|dans|avec) godot)?$", _I)
_OPEN = re.compile(rf"^(?:open|load|start|ouvre[rz]?|charge[rz]?|lance[rz]?) (?:my |the |mon |le )?(?:godot )?(?:(?:{_PROJECT}) (?:called |named )?(?P<a>[\w][\w '-]{{0,40}}?)|(?P<b>[\w][\w '-]{{0,40}}?)(?: (?P<w>project|projet|game))?)(?P<on> (?:in|with|on|dans|avec|sur) godot)?$", _I)
_LIST = re.compile(r"^(?:what|which|list|show(?: me)?|quels)(?: are)?(?: my| all my| the| mes| sont mes)? godot (?:projects|games|projets|jeux)(?: do i have| are there| have i got)?$|^(?:what|which) (?:projects|games) do i have in godot$|^quels sont mes projets godot$", _I)


_PICK = re.compile(
    r"^(?:(?:double|dubble)[ -]?cli(?:c|cks?|cked|que[rz]?)(?:,? (?:and|on|onto|in|sur|et))*|(?:open|load|start|launch|pick|choose|select|edit|ouvre[rz]?|charge[rz]?|lance[rz]?|choisis)(?: up)?),? (?:the |my |le |la |mon )?(?:(?:project|game|projet|jeu) )?(?:called |named )?(?P<n>[\w][\w '-]{1,40}?)(?: (?:project|projet|please|now))*$",
    _I,
)


_OWN = {"run", "stop", "save", "screen", "scene", "open", "edit", "main", "window", "title", "new level"}  # done as before
_NOT_GODOT = re.compile(r"\b(?:apollo|freefall|computer|pc|discord|spotify|steam|brave|browser|internet|wi-?fi|weather|e-?mail|message|friend|volume|money|cook|recipe|minecraft|unity|blender|paint|excel|word|youtube|google|chatgpt|phone number|today|tomorrow|ordinateur|m[ée]t[ée]o|he|she|they|president|capital)\b", _I)


def _of_the_window(text: str, how: tuple[str, ...] | None) -> tuple[str, ...] | None:
    """What is asked about Godot's own window, its words and its ways."""
    if (about := uimap.asks(text)) is None or _NOT_GODOT.search(re.sub(r"\b(?:run|test|start) .{0,20}on (?:my |the )?pc\b", "", text, flags=_I)):
        return None
    if how is None:
        return about
    if about[0] == "name":
        return None
    if about[0] == "menu" or about[0] == "press" and uimap.word("godot", about[1], "panel") and how[0] == "do" and not any(o["do"] in ("screen", "open", "edit") for o in json.loads(how[1])):
        return about  # "hide the output panel" is no node called so
    if how[0] == "do" and any(o["do"] in _OWN for o in json.loads(how[1])) or how[0] in ("undo", "redo"):
        return None
    if about[0] == "how":  # "how do I jump?" is about the game, "how do I run it?" is not
        return about if any(p.search(uimap._plain(text)) for p, *_ in uimap.ways_of("godot")) and not re.search(r"\b(?:play|win|lose|jump|shoot|score|die|dash|attack)\b", text, _I) else None
    return about


def read(session, text: str, window: bool = True) -> Intent | None:
    """Godot is in front, or named in the request, and this is for it.
    `window`: also what is asked about Godot's own window (uimap.py)."""
    if getattr(session, "platform", None) != "windows" or not getattr(session, "owner", False) or len(text) > 700:
        return None
    here = str(session.front_app() or "").casefold().startswith("godot")
    named = bool(re.search(r"\bgodot\b", text, _I))
    if not here and not named:
        return None
    t = _LEAD.sub("", " ".join(text.replace("’", "'").split()).strip(" .!?,"))
    if _LIST.match(t):
        return Intent("godot", text=text, keys=("projects",))
    if (m := _NEW.match(t)) and (named or here):
        return Intent("godot", text=text, keys=("new", m["n"] or "", (m["d"] or "").replace(" ", "").casefold()))
    if (m := _OPEN.match(t)) and (m["on"] or m["a"] or m["w"]):
        for name in (m["a"], f"{m['b']} {m['w']}" if m["b"] and m["w"] else None, m["b"]):
            if name and _project(name) is not None:
                return Intent("godot", text=text, keys=("open", name))
    # In its list of projects a name alone is enough: "Open No Helper", "Double click, and No Helper".
    if here and (m := _PICK.match(t)) and _project(m["n"]) is not None and _in_manager():
        return Intent("godot", text=text, keys=("open", m["n"]))
    how = understood(text)
    if here and (steps := playing.wants(text)) is not None and link() is not None:
        # In the game that runs, or else as before: "move the player to the left"
        # is a change of the scene while nothing runs.
        return Intent("godot", text=text, keys=("play", json.dumps(steps), json.dumps(how or None)))
    if window and here and (about := _of_the_window(text, how)) is not None and link() is not None:
        return Intent("godot", text=text, keys=("window", json.dumps(about), json.dumps(how)))
    if how is None:
        return None
    if how[0] in ("undo", "redo") and time.monotonic() > _undone_until:
        return None  # Ctrl+Z does the user's own
    if link() is None:
        if how[0] == "do" and all(o["do"] in ("run", "stop", "save", "screen") for o in json.loads(how[1])) and here:
            return None  # its keys do these
        front = _front_project()
        if front is None or str(front) in _declined or not here:
            return None  # as before: with the mouse and the keys
    return Intent("godot", text=text, keys=how)


# ------------------------------------------------------------ projects and editors


def _running() -> dict[int, Path]:
    """The Godots that run: {process: its file}."""
    if sys.platform != "win32":
        return {}
    from . import desktop

    return {p: _file_of(p) for p, name in desktop.programs().items() if re.match(r"godot(?!-ai)", name, _I)}


def _file_of(pid: int) -> Path:
    from ctypes import wintypes as w

    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = w.HANDLE
    if not (h := k.OpenProcess(0x1000, False, pid)):
        return Path()
    try:
        name, size = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
        k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
        return Path(name.value) if k.QueryFullProcessImageNameW(h, 0, name, ctypes.byref(size)) else Path()
    finally:
        k.CloseHandle(w.HANDLE(h))


def exe() -> Path | None:
    """Godot itself: the one that runs, else the one from Steam."""
    from . import games

    if there := next((p for p in _running().values() if p.name), None):
        return there
    steam = games._steam()
    for base in _libraries(steam) if steam else []:
        if found := sorted((base / "steamapps/common/Godot Engine").glob("godot*.exe")):
            return found[0]
    return None


def _libraries(steam: Path) -> list[Path]:
    out = [steam]
    try:
        out += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', (steam / "steamapps/libraryfolders.vdf").read_text("utf-8", "replace"))]
    except OSError:
        pass
    return out


def projects() -> dict[Path, str]:
    """The projects Godot knows, with their names, the last opened first."""
    homes = [Path(os.environ.get("APPDATA") or "") / "Godot"]
    if there := exe():
        homes.insert(0, there.parent / "editor_data")
    found = [*_editors().values(), *_opened]
    for h in homes:
        try:
            found += [Path(p) for p in re.findall(r"^\[(.+)\]$", (h / "projects.cfg").read_text("utf-8", "replace"), re.M)]
        except OSError:
            pass
    out: dict[Path, str] = {}
    for f in dict.fromkeys(found):
        try:
            text = (f / "project.godot").read_text("utf-8", "replace")
        except OSError:
            continue
        out[f] = m[1] if (m := re.search(r'^config/name="(.*)"$', text, re.M)) else f.name
    return dict(sorted(out.items(), key=lambda p: -_when(p[0])))


def _when(folder: Path) -> float:
    try:
        return max((folder / n).stat().st_mtime for n in ("project.godot", ".godot") if (folder / n).exists())
    except (OSError, ValueError):
        return 0.0


def _project(name: str) -> Path | None:
    k = lambda s: re.sub(r"\W|_", "", s.casefold())  # noqa: E731
    have = projects()
    exact = [f for f, n in have.items() if k(name) in (k(n), k(f.name))]
    part = exact or [f for f, n in have.items() if len(k(name)) >= 4 and k(name) in k(n)]
    if not part:
        near = difflib.get_close_matches(k(name), [k(n) for n in have.values()], 1, 0.75)
        part = [f for f, n in have.items() if near and k(n) == near[0]]
    return part[0] if part else None


def _command(pid: int) -> str:
    """The line a program was started with."""
    from ctypes import wintypes as w

    k, nt = ctypes.WinDLL("kernel32"), ctypes.WinDLL("ntdll")
    k.OpenProcess.restype = w.HANDLE
    if not (h := k.OpenProcess(0x1000, False, pid)):
        return ""
    try:
        room, size = ctypes.create_string_buffer(66000), w.ULONG()
        if nt.NtQueryInformationProcess(w.HANDLE(h), 60, room, len(room), ctypes.byref(size)):
            return ""
        length = int.from_bytes(room.raw[:2], "little")
        return room.raw[16 : 16 + length].decode("utf-16-le", "replace")
    finally:
        k.CloseHandle(w.HANDLE(h))


def project_of(command: str) -> Path | None:
    """The project in "godot.exe --editor --path D:/Games/Cat"."""
    words = [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', command)][1:]
    for i, a in enumerate(words):
        if a == "--path" and i + 1 < len(words):
            return Path(words[i + 1])
        if a.casefold().endswith("project.godot"):
            return Path(a).parent
    return None


def _editors() -> dict[int, Path]:
    """The editors that are open: {process: its project}."""
    out = {}
    for pid in _running():
        line = _command(pid)
        if re.search(r" (?:-e|--editor)\b", line) or "project.godot" in line:
            if (folder := project_of(line)) is not None and (folder / "project.godot").exists():
                out[pid] = folder
    return out


def _in_front() -> int:
    """The process whose window is in front."""
    if sys.platform != "win32":
        return 0
    pid, u = ctypes.c_ulong(), ctypes.windll.user32
    u.GetWindowThreadProcessId(ctypes.c_void_p(u.GetForegroundWindow()), ctypes.byref(pid))
    return pid.value


def _front_project() -> Path | None:
    """The project whose editor is in front."""
    return _editors().get(_in_front())


def _in_manager() -> bool:
    """Godot's own list of projects is in front, no project."""
    pid = _in_front()
    return pid in _running() and project_of(line := _command(pid)) is None and not re.search(r" (?:-e|--editor)\b", line)


def link() -> Path | None:
    """The open project whose helper listens: the one in front (its editor or
    its running game), else the one used last."""
    there = _editors()
    front = project_of(_command(_in_front())) if len(there) > 1 else None
    for pid in sorted(there, key=lambda p: (there[p] != front, there[p] != _used)):
        try:
            if json.loads((there[pid] / ".godot/apollo/here.json").read_text("utf-8")).get("pid") == pid:
                return there[pid]
        except (OSError, ValueError):
            pass
    return None


async def ask(folder: Path, request: str, most: float = 20.0, **more):
    """One request to in_godot/plugin.gd, and its answer."""
    home, key = folder / ".godot/apollo", uuid.uuid4().hex
    try:
        (home / "answer.json").unlink(missing_ok=True)
        (home / "ask.new").write_text(json.dumps({"id": key, "what": request, **more}), "utf-8")
        os.replace(home / "ask.new", home / "ask.json")
        ends = time.monotonic() + most
        while time.monotonic() < ends:
            await asyncio.sleep(0.01)
            try:
                said = json.loads((home / "answer.json").read_text("utf-8"))
            except (OSError, ValueError):
                continue
            if said.get("id") == key:
                if "error" in said:
                    raise InstantError(f"Godot could not do it: {said['error']}.")
                return said["ok"]
        (home / "ask.json").unlink(missing_ok=True)
    except OSError as exc:
        raise InstantError("I cannot write in the folder of this project.") from exc
    raise InstantError("Godot does not answer. It may be busy, or wait for you in a window of its own.")


ADDON = "res://addons/apollo/plugin.cfg"
_OURS = ("plugin.cfg", "screen.gd", "plugin.gd", "try.gd")


def put_in(folder: Path) -> None:
    """The helper into a project that is not open now."""
    there = folder / "addons/apollo"
    there.mkdir(parents=True, exist_ok=True)
    for f in _OURS:
        shutil.copyfile(pieces.HOME / f, there / f)
    path = folder / "project.godot"
    text = path.read_bytes().decode("utf-8")
    if ADDON in text:
        return
    nl = "\r\n" if "\r\n" in text else "\n"
    if m := re.search(r"^enabled=PackedStringArray\((.*?)\)", text, re.M):
        inside = f'{m[1]}, "{ADDON}"' if m[1].strip() else f'"{ADDON}"'
        text = text[: m.start(1)] + inside + text[m.end(1) :]
    elif "[editor_plugins]" in text:
        text = text.replace("[editor_plugins]", f'[editor_plugins]{nl}{nl}enabled=PackedStringArray("{ADDON}")', 1)
    else:
        text = text.rstrip() + f'{nl}{nl}[editor_plugins]{nl}{nl}enabled=PackedStringArray("{ADDON}"){nl}'
    path.write_bytes(text.encode("utf-8"))


def _renew(folder: Path) -> None:
    """The helper a project already has is the one of this Apollo."""
    for f in _OURS:
        there, new = folder / "addons/apollo" / f, pieces.HOME / f
        try:
            if there.exists() and there.read_bytes() != new.read_bytes():
                shutil.copyfile(new, there)
        except OSError:
            pass


def _listed_in(folder: Path, program: Path) -> None:
    """Godot's own list of projects knows this one too."""
    if any("--project-manager" in (line := _command(p)) or project_of(line) is None for p in _running()):
        return  # its project manager is open and writes that list itself
    home = program.parent / "editor_data" if any((program.parent / f).exists() for f in ("._sc_", "_sc_")) else Path(os.environ.get("APPDATA") or "") / "Godot"
    try:
        path, name = home / "projects.cfg", folder.as_posix()
        text = path.read_text("utf-8") if path.exists() else ""
        if home.is_dir() and f"[{name}]".casefold() not in text.casefold():
            path.write_text(f"{text.rstrip()}\n\n[{name}]\n\nfavorite=false\n".lstrip("\n"), "utf-8")
    except OSError:
        pass


async def _start(folder: Path, program: Path | None = None) -> bool:
    """Opens a project in Godot's editor; True when the helper listens."""
    program = program or await asyncio.to_thread(exe)
    if program is None:
        raise InstantError("I did not find Godot on this PC.")
    _opened.add(folder)
    await asyncio.to_thread(_listed_in, folder, program)
    await asyncio.to_thread(_renew, folder)
    shutil.rmtree(folder / ".godot/apollo", ignore_errors=True)
    try:
        subprocess.Popen([str(program), "--editor", "--path", str(folder)], cwd=program.parent, creationflags=0x8 | 0x200 if sys.platform == "win32" else 0, close_fds=True)
    except OSError as exc:
        raise InstantError("Windows did not start Godot. Open it yourself, then ask me again.") from exc
    if not (folder / "addons/apollo/plugin.gd").exists():
        return False
    for _ in range(300):
        await asyncio.sleep(0.1)
        if (folder / ".godot/apollo/here.json").exists():
            return True
    return False


def _shelf() -> Path:
    """Where new projects go: where most of the others are, else Documents."""
    parents = [f.parent for f in projects()]
    if parents:
        best = max(dict.fromkeys(parents), key=parents.count)
        if best.is_dir() and len(best.parts) > 1:
            return best
    return Path.home() / "Documents" / "Godot"


async def _new(name: str, space: str) -> str:
    name = " ".join(w[:1].upper() + w[1:] for w in (name or "My game").split())
    shelf = await asyncio.to_thread(_shelf)
    base = re.sub(r"[^\w -]", "", name).strip() or "Game"
    folder, n = shelf / base, 2
    while folder.exists():
        folder, n = shelf / f"{base} {n}", n + 1
    folder.mkdir(parents=True)
    (folder / "project.godot").write_text(
        "; Engine configuration file.\n\nconfig_version=5\n\n[application]\n\n" + f'config/name="{folder.name}"\nconfig/features=PackedStringArray("4.3")\n\n[display]\n\nwindow/stretch/mode="canvas_items"\nwindow/stretch/aspect="keep"\n', "utf-8"
    )
    (folder / ".gitignore").write_text(".godot/\n", "utf-8")
    put_in(folder)
    if await _start(folder):
        await ask(folder, "do", title="new scene", ops=[{"do": "scene", "path": "res://main.tscn", "tree": {"type": "Node3D" if space == "3d" else "Node2D", "name": "Main"}}])
        await ask(folder, "do", title="main scene", ops=[{"do": "setting", "name": "application/run/main_scene", "value": "=res://main.tscn"}])
        return f"Your project “{folder.name}” is open, in {folder.parent}. Say what to add: “a platform player”, “the ground”, “five coins”, or “make a platformer”."
    return f"I made “{folder.name}” in {folder.parent}. Godot is still opening it."


# ------------------------------------------------------------------- in the scene


def _spaced(name: str) -> str:
    """"PlatformEnemy2" as people say it: "platform enemy 2"."""
    return " ".join(re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)).casefold() or name.casefold()


def resolve(words: str, look: dict) -> list[str]:
    """The nodes people mean by "the player", "all coins", "it"."""
    rows = [r for r in look["nodes"] if r["path"] != "."]
    w = re.sub(rf"^{_THE}", "", " ".join(words.casefold().split()), flags=_I).strip()
    if w in ("him", "her", "he", "she", "me", "guy", "hero", "man", "lui", "moi"):
        # Who runs around was made last, or else the player.
        who = {r["path"]: r for r in rows if r["type"].startswith("CharacterBody")}
        if some := [p for p in _last if p in who and w != "me" and w != "moi"] or [p for p, r in who.items() if "player" in r.get("groups", [])]:
            return some[:1]
        w = "player"
    if _full(_IT, words.strip()) or w in ("", "it"):
        here = {r["path"] for r in rows}
        if some := [p for p in look["selected"] if p in here]:
            return some
        if some := [p for p in _last if p in here]:
            return some
        raise InstantError("Say which one, or click on it first.")
    if w in ("everything", "all", "tout", "all of it"):
        return [r["path"] for r in rows if r["parent"] == "."]
    if w in ("background", "arrière-plan", "fond", "décor"):
        if some := [r["path"] for r in rows if r["name"] in ("Sky", "Field", "Space") or "background" in r.get("groups", [])]:
            return some[:1]
    many = bool(re.match(r"(?:all|every|each|both|tous|toutes|chaque)\b", w))
    w = re.sub(r"^(?:all|every|each|both|tous|toutes|chaque)(?: (?:of|the|my|les|mes|des))*\s+", "", w)
    top = lambda some: sorted(some, key=lambda r: r["path"].count("/"))  # noqa: E731
    w = _FRENCH.get(w, _FRENCH.get(re.sub(r"s$", "", w), w))
    forms = list(dict.fromkeys((w, re.sub(r"ies$", "y", w), re.sub(r"(?<=[a-z]{2})s$", "", w))))
    # "coin 2", "the second coin"
    if m := re.match(r"(first|second|third|fourth|fifth|last) (.+)", w):
        some = [r for r in top(rows) if re.sub(r"[ \d]+$", "", _spaced(r["name"])) in (m[2], m[2].rstrip("s"))]
        i = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "last": -1}[m[1]]
        if some and (i == -1 or i < len(some)):
            return [some[i]["path"]]
    for form in forms:
        k = re.sub(r"\W|_", "", form)
        if some := [r for r in top(rows) if re.sub(r"\W|_", "", r["name"].casefold()) == k]:
            if form == w and not many and not (form != words and form.endswith("s")):
                return [some[0]["path"]]
        if group := [r for r in top(rows) if re.sub(r"[ \d]+$", "", _spaced(r["name"])).replace(" ", "") == k]:
            shallow = min(r["path"].count("/") for r in group)
            group = [r for r in group if r["path"].count("/") == shallow]
            if many or form != w or len(group) == 1:
                return [r["path"] for r in group]
            chosen = [r["path"] for r in group if r["path"] in (*look["selected"], *_last)]
            return chosen[:1] or [group[0]["path"]]
    if (kind := what(w, _space(look))) is not None:
        want = pieces.piece(kind[1], pieces_space(kind[1], _space(look))) if kind[0] == "piece" else {"type": kind[1], "name": kind[1]}
        for test in (lambda r: r["name"].rstrip("0123456789") == want["name"], lambda r: r["type"] == want["type"] and kind[0] == "class", lambda r: "player" in r.get("groups", []) and "player" in want.get("groups", [])):
            if some := top([r for r in rows if test(r)]):
                return [r["path"] for r in some] if many or any(f != w for f in forms if f == w[:-1]) else [some[0]["path"]]
    names = {_spaced(r["name"]): r["path"] for r in reversed(top(rows))}
    if near := difflib.get_close_matches(w, names, 1, 0.72):
        return [names[near[0]]]
    if part := [r for r in top(rows) if set(w.split()) <= set(_spaced(r["name"]).split())]:
        return [part[0]["path"]]
    raise InstantError(f"I don't see “{w}” in this scene. There is: {_listed([r['name'] for r in rows if r['parent'] == '.']) or 'nothing yet'}.{_starts_with(look)}")


def pieces_space(name: str, space: str) -> str:
    return space if name in pieces.names(space) else "2d" if space == "3d" else "3d"


def _space(look: dict) -> str:
    kind = look["nodes"][0]["type"] if look["nodes"] else "Node2D"
    if kind.endswith("3D"):
        return "3d"
    return "2d"


def _listed(names: list[str], most: int = 8) -> str:
    names = list(dict.fromkeys(names))
    if len(names) > most:
        names = [*names[: most - 1], f"{len(names) - most + 1} more"]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}" if names else ""


_MAIN = {  # the colour of each drawing that is changed for another
    "player": "#4da6ff", "enemy": "#e5484d", "coin": "#ffc83d", "gem": "#19c2b0", "star": "#ffd43b", "heart": "#ff4d6d", "key": "#e0a100", "door": "#8b5a2b", "flag": "#2fbf71", "tree": "#2f9e44", "bush": "#2f9e44", "rock": "#868e96", "house": "#f1d3a1", "crate": "#b9803f", "ball": "#ff7a1a",
    "ship": "#dfe6ee", "alien": "#7950f2", "bird": "#ffd43b", "car": "#e5484d", "chest": "#a86d35", "cloud": "#fff", "spikes": "#9aa4b2", "asteroid": "#8d8378", "bomb": "#2b2f3a",
}  # fmt: skip


def recoloured(svg: str, colour: str, text: str | None = None) -> tuple[str, str]:
    """(file, drawing) of "player.svg" in another colour."""
    base = re.sub(r"_[0-9a-f]{6}$", "", Path(svg).stem)
    plain = (pieces.HOME / "parts" / f"{base}.svg").read_text("utf-8")
    return f"art/{base}_{colour.strip('#').casefold()}.svg", plain.replace(f'"{_MAIN[base]}"', f'"{colour}"')


def _tinted(t: dict, colour: str, there: dict[str, str]) -> None:
    """The colour of a piece that is not made yet; what files it needs."""
    pic = str(t["props"].get("texture") or "")
    if pic.startswith("pic:") and Path(pic[4:]).stem in _MAIN:
        file, text = recoloured(pic[4:], colour)
        there[file] = text
        t["props"]["texture"] = "file:" + file
    elif t["type"] in ("Polygon2D", "ColorRect") and t["name"] not in ("Grass", "Glow", "Dark"):
        t["props"]["color"] = pieces.colour(colour)
    elif t["type"] == "MeshInstance3D" and t["name"] not in ("Eyes", "Trunk"):
        t["props"]["material_override"] = {**(t["props"].get("material_override") or {"new": "StandardMaterial3D"}), "albedo_color": pieces.colour(colour)}
    elif t["type"] in ("Label", "Button"):
        t["props"]["theme_override_colors/font_color"] = pieces.colour(colour)
    for c in t.get("nodes", []):
        _tinted(c, colour, there)


def _files(t: dict) -> dict[str, str]:
    return pieces.files(t)


def _placed(t: dict, there: dict[str, str]) -> dict:
    out = pieces.with_files(t, there)

    def go(n: dict) -> None:
        pic = str(n["props"].get("texture") or "")
        if pic.startswith("file:"):
            n["props"]["texture"] = there[pic[5:]]
        for c in n.get("nodes", []):
            go(c)

    go(out)
    return out


def _sized(t: dict, by: float) -> None:
    """A piece bigger or smaller: its parts, never the body itself (Godot's
    physics puts the size of a body back)."""
    three = t["type"].endswith("3D")
    v = f"Vector3({by:g}, {by:g}, {by:g})" if three else f"Vector2({by:g}, {by:g})"
    parts = t.get("nodes") or []
    if not parts or not re.search(r"Body|Area", t["type"]):
        t["props"]["scale"] = v
        return
    for c in parts:
        if re.search(r"Camera|Timer|Gun", c["type"] + c["name"]):
            continue
        c["props"]["scale"] = v
        if m := re.match(r"(Vector[23])\((.+)\)", str(c["props"].get("position") or "")):
            c["props"]["position"] = f"{m[1]}({', '.join(f'{float(x) * by:g}' for x in m[2].split(','))})"


_TELLS = {
    "game over screen": "It comes when no life is left, with a button to play again.", "all coins": "It says so when the last coin is collected.", "restart key": "The scene starts again with it.", "checkpoint": "Who fell comes back there, once it was touched.", "speed boost": "It makes the player faster for five seconds.",
    "player": "It moves with the arrows.", "platform player": "It walks with the arrows and jumps with space.", "square that moves": "It moves with the arrows.", "circle that moves": "It moves with the arrows.", "enemy": "It runs after the player.", "walking enemy": "It walks to and fro. The player can jump on it.",
    "3d player": "It walks with the arrows and jumps with space.", "first person player": "You look with the mouse and walk with WASD.", "cube that moves": "It moves with the arrows and jumps with space.", "gun": "It shoots at the mouse with a click or space.", "spaceship": "It flies with the arrows and shoots with space.", "door": "It needs a key.",
    "spawner": "It makes a copy of the first enemy every 2 seconds.", "pause menu": "It opens with Escape.", "goal": "Who touches it wins.", "health": "Three lives.", "camera": "It follows the player.", "crate": "It falls and can be pushed.", "main menu": "It is a scene of its own. Its Play button starts the game.",
}  # fmt: skip


async def _add(folder: Path, op: dict, title: str, look: dict) -> str:
    """A ready-made piece, or a plain node, once or several times."""
    space = _space(look)
    found = what(op["thing"], space)
    if found is None and what(op["thing"], other := "2d" if space == "3d" else "3d") is not None:
        raise InstantError(f"That is for a {other.upper()} scene, and this is a {space.upper()} one. Say “new {other.upper()} scene” first.")
    if found is None:
        raise InstantError(f"I don't know “{op['thing']}” yet.")
    how, name = found
    here = name
    if how == "piece":
        own = pieces_space(name, space)
        plain = re.sub(rf"^{_THE}", "", op["thing"].casefold(), flags=_I).strip()
        here = plain if pieces.called(plain, own) == name else name  # "health bar", as it was said
        kind = pieces.kind(name, own)
        t = pieces.piece(name, own)
    else:
        kind, t = "node", {"type": name, "name": re.sub(r"(?:Instance)?[23]D$", "", name) or name, "props": {}}
        here = re.sub(r"\s+", " ", op["thing"])
        if name in ("Label", "Button"):
            t["props"]["text"] = "=" + (op.get("text") or name)
        if name in ("Panel", "ColorRect"):
            t["props"]["size"] = "Vector2(200, 100)"
        if name.startswith("CollisionShape"):
            t["props"]["shape"] = {"new": "RectangleShape2D", "size": "Vector2(64, 64)"} if space == "2d" else {"new": "BoxShape3D"}
        if name == "Sprite2D":
            t["props"]["texture"] = {"new": "PlaceholderTexture2D", "size": "Vector2(64, 64)"}
        if name == "MeshInstance3D":
            t["props"]["mesh"] = {"new": "BoxMesh"}
    if kind == "ui" and any(r["name"] == t["name"] for r in look["nodes"]):
        return f"There is a {here} already."
    more: dict[str, str] = {}
    if op.get("color"):
        _tinted(t, op["color"], more)
    if op.get("scale"):
        _sized(t, float(op["scale"]))
    if op.get("text"):
        label = next((c for c in t.get("nodes", []) if "text" in c["props"]), t)
        label["props"]["text"] = "=" + op["text"]
    for k, v in (op.get("props") or {}).items():
        t["props"][k] = v
    for part, props in (op.get("inner") or {}).items():
        next(c for c in (t, *t.get("nodes", [])) if part in (".", c["name"]))["props"].update(props)
    if op.get("key"):
        t["props"]["key"] = _keycode(op["key"])
    if name == "all coins" and not any("coin" in r.get("groups", []) for r in look["nodes"]):
        raise InstantError("There are no coins yet. Say “add five coins” first.")
    if op.get("name"):
        t["name"] = op["name"]
    there = (await ask(folder, "do", title=title, ops=[{"do": "files", "files": {**_files(t), **more}}]))["done"][0].get("names", {})
    t = _placed(t, there)
    where: dict = {}
    if kind == "scene":
        main = look.get("main") or look.get("scene") or ""
        t["props"]["game"] = "=" + (look.get("scene") or main)
        made = await ask(folder, "do", title=title, ops=[{"do": "scene", "path": f"res://{t['name'].lower()}.tscn", "tree": t}])
        await ask(folder, "do", title=title, ops=[{"do": "setting", "name": "application/run/main_scene", "value": "=" + made["done"][0]["path"]}])
        return f"Made a {here}, and the game starts with it now. {_TELLS.get(name, '')}".strip()
    parent = "."
    if op.get("under"):
        parent = resolve(op["under"], look)[0]
        where["still"] = True
    elif kind == "child" or kind == "node" and name in ("Camera2D", "CollisionShape2D", "CollisionShape3D"):
        hero = next((r for r in look["nodes"] if "player" in r.get("groups", [])), None)
        if name.startswith("Collision"):
            hero = next((r for r in look["nodes"] if r["path"] in (*look["selected"], *_last) and r["path"] != "."), None)
        if hero is None and kind == "child":
            raise InstantError(f"A {here} belongs to a player. Say “add a player” first.")
        parent, where["still"] = (hero["path"], True) if hero else (".", False)
    elif kind in ("ui", "back"):
        where["still"] = True
        if kind == "back":
            where["order"] = 0
    elif op.get("beside"):
        where |= {"beside": resolve(op["beside"], look)[0], "side": op.get("side", "right")}
        if t.get("at") and space == "3d":  # how high it stands or floats
            t["props"]["position"] = f"Vector3(0, {t['at'][1]:g}, 0)"
    elif op.get("spot"):
        where["at"] = _spot(op["spot"], look)
    elif op.get("at"):
        where["at"] = op["at"]
    elif t.get("at"):
        t["props"]["position"] = f"Vector{len(t['at'])}({', '.join(f'{x:g}' for x in t['at'])})"
        where["at"] = t["at"] if int(op.get("count") or 1) == 1 and not any(r["name"].rstrip("0123456789") == t["name"] for r in look["nodes"]) else None
        if where["at"] is None:
            where.pop("at")
    at = where.pop("at", None)
    ops = []
    for i in range(int(op.get("count") or 1)):
        one = {"do": "tree", "tree": t, "under": parent, **where}
        if at:
            one["at"] = [at[0] + i * _wide(t), *at[1:]]
        ops.append(one)
    got = await ask(folder, "do", title=title, ops=ops)
    _last[:] = got["new"]
    n = len(got["new"])
    named = f" called {op['name']}" if op.get("name") else ""
    a = "an" if here[:1] in "aeiou" else "a"
    here = "health bar" if here == "health" else here
    if name in ("all coins", "restart key"):
        return "It says so when the last coin is collected." if name == "all coins" else f"Press {str(op.get('key') or 'r').upper()} to start again."
    said = f"Added {n} {blender._plural(here)}." if n > 1 else f"Added {'the' if kind in ('ui', 'back') and 'menu' not in here or name in ('ground', 'floor', 'sky', 'sun') else a} {here}{named}."
    return f"{said} {_TELLS.get(name, '') if n == 1 else ''}".strip()


def _wide(t: dict) -> float:
    if t["type"].endswith("3D"):
        return 1.5
    for c in (t, *t.get("nodes", [])):
        s = c["props"].get("shape")
        if isinstance(s, dict):
            return (float(re.findall(r"[\d.]+", s["size"])[1]) if "size" in s else 2 * float(s["radius"])) + 24
    return 90.0


def _spot(spot: list[float], look: dict) -> list[float]:
    if _space(look) == "3d":
        return [round((spot[0] - 0.5) * 16, 1), 1.0, round((spot[1] - 0.5) * 16, 1)]
    return [round(spot[0] * look["view"][0]), round(spot[1] * look["view"][1])]


async def _paint(folder: Path, who: list[str], colour: str, title: str, look: dict) -> None:
    ops: list[dict] = []
    files: dict[str, str] = {}
    rows = look["nodes"]
    for w in who:
        parts = [r for r in rows if r["path"] == w or r["path"].startswith(w + "/")]
        did = False
        for r in parts:
            pic = r.get("pic") or ""
            if pic.startswith("res://art/") and re.sub(r"_[0-9a-f]{6}$", "", Path(pic).stem) in _MAIN:
                file, text = recoloured(pic, colour)
                files[file] = text
                ops.append({"do": "set", "who": [r["path"]], "props": {"texture": "res://" + file}})
            elif r["type"] in ("Polygon2D", "ColorRect") and r["name"] not in ("Grass", "Glow", "Dark"):
                ops.append({"do": "set", "who": [r["path"]], "props": {"color": pieces.colour(colour)}})
            elif r["type"] == "MeshInstance3D" and r["name"] not in ("Eyes", "Trunk"):
                ops.append({"do": "set", "who": [r["path"]], "props": {"material_override": {"new": "StandardMaterial3D", "albedo_color": pieces.colour(colour)}}})
            elif r["type"] in ("Label", "Button"):
                ops.append({"do": "set", "who": [r["path"]], "props": {"theme_override_colors/font_color": pieces.colour(colour)}})
            else:
                continue
            did = True
        if not did:
            ops.append({"do": "set", "who": [w], "props": {"modulate": pieces.colour(colour)}})
    if files:
        await ask(folder, "do", title=title, ops=[{"do": "files", "files": files}])
    await ask(folder, "do", title=title, ops=ops)


async def _change(folder: Path, op: dict, title: str, look: dict) -> str:
    """One thing done to nodes that are there; what is said of it."""
    do, rows = op["do"], {r["path"]: r for r in look["nodes"]}
    three = _space(look) == "3d"
    if do == "ability":
        return await _give(folder, op, title, look)
    if do in ("lives", "needs lives", "time"):
        return await _counts(folder, op, title, look)
    if do == "tempo":
        return await _tempo(folder, op, title, look)
    if do == "solid":
        return await _solid(folder, op, title, look)
    if do == "text":
        if op.get("who") and not _full(_IT, op["who"]):
            who = resolve(op["who"], look)
        else:
            labels = [r["path"] for r in look["nodes"] if "text" in r]
            who = [p for p in (*look["selected"], *_last) if p in labels][:1] or labels[:1]
        if who and "text" not in rows[who[0]]:  # "the title": what is written in it
            who = [r["path"] for r in look["nodes"] if "text" in r and r["path"].startswith(who[0] + "/")][:1]
        if not who and op.get("who"):  # "make the enemy say hello"
            return await _give(folder, {"name": "speech bubble", "who": op["who"], "text": op["text"]}, title, look)
        if not who:
            raise InstantError("I see no text in this scene. Say “add a label that says hello”.")
    else:
        who = resolve(op["who"], look)
    alike = {re.sub(r"\d+$", "", rows[p]["name"]) for p in who}
    name = " and ".join(_spaced(rows[p]["name"]) for p in who) if len(who) <= 2 else f"{len(who)} {blender._plural(_spaced(alike.pop())) if len(alike) == 1 else 'things'}"
    simple = {"do": "set", "who": who}
    if do == "delete":
        await ask(folder, "do", title=title, ops=[{"do": "delete", "who": who}])
        return f"Deleted the {name}."
    _last[:] = who
    if do == "rename":
        await ask(folder, "do", title=title, ops=[{"do": "rename", "who": who[:1], "name": op["name"]}])
        _last[:] = [p for p in [who[0].rsplit("/", 1)[0] + "/" + op["name"] if "/" in who[0] else op["name"]]]
        return f"Its name is {op['name']} now."
    if do == "copy":
        got = await ask(folder, "do", title=title, ops=[{"do": "copy", "who": who, "count": min(20, max(1, op["count"]))}])
        _last[:] = got["new"]
        return f"Made {'a copy' if len(got['new']) == 1 else f'{len(got['new'])} copies'} of the {name}."
    if do == "select":
        await ask(folder, "do", title=title, ops=[{"do": "select", "who": who}])
        return f"Selected the {name}."
    if do == "under":
        to = resolve(op["to"], look)[0]
        await ask(folder, "do", title=title, ops=[{"do": "under", "who": who, "to": to}])
        return f"The {name} is part of the {_spaced(rows[to]['name'])} now."
    if do == "place":
        if op.get("beside"):
            by = resolve(op["beside"], look)[0]
            await ask(folder, "do", title=title, ops=[{"do": "place", "who": [p], "beside": by, "side": op.get("side", "right")} for p in who])
        else:
            at = _spot(op["spot"], look) if op.get("spot") else op["at"]
            if len(at) == 2 and three:
                at = [at[0], rows[who[0]].get("at", [0, 0, 0])[1], at[1]]
            await ask(folder, "do", title=title, ops=[{**simple, "props": {"position": f"Vector{len(at)}({', '.join(f'{x:g}' for x in at)})"}}])
        return "Moved."
    if do == "move":
        by = float(op["by"]) or (1.0 if three else 64.0) * op["much"]
        x, y = (v * by for v in op["way"])
        v = (f"Vector3({x:g}, 0, {y / 2:g})" if abs(op["way"][1]) == 2 else f"Vector3({x:g}, {-y:g}, 0)") if three else f"Vector2({x:g}, {y:g})"
        await ask(folder, "do", title=title, ops=[{**simple, "props": {"position": v}, "add": True}])
        return "Moved."
    if do == "turn":
        prop = {"rotation_degrees": f"Vector3(0, {-op['by']:g}, 0)" if three else f"{op['by']:g}"}
        await ask(folder, "do", title=title, ops=[{**simple, "props": prop, "add": True}])
        return "Turned."
    if do == "set":
        await ask(folder, "do", title=title, ops=[{**simple, "props": op["props"]}])
        return f"The {name} is {'hidden' if op['props'].get('visible') == 'false' else 'there again'}." if "visible" in op["props"] else "Done."
    if do == "color":
        await _paint(folder, who, op["color"], title, look)
        return f"The {name} {'are' if len(who) > 1 else 'is'} {next((k for k, v in blender._COLOURS.items() if v == op['color']), 'another colour')} now."
    if do == "text":
        await ask(folder, "do", title=title, ops=[{**simple, "props": {"text": "=" + op["text"]}}])
        return f"It says “{op['text']}” now."
    if do == "size":
        await ask(folder, "do", title=title, ops=_resize(who, op["by"], look, three))
        return "Done."
    if do in ("numbers", "number"):
        return await _numbers(folder, op, who, title, look)
    raise InstantError("I don't know how to do that yet.")


_GIVEN = {
    "back to start": "Who touches it goes back to the start.", "hurts": "Who touches it loses a life.", "falls": "Falling costs a life now.", "blink": "It blinks when a life is lost.", "shake": "The picture shakes when a life is lost.", "wall jump": "It can jump off walls now.",
    "dash": "Press {key} to dash.", "sprint": "Hold {key} to run.", "trail": "It leaves a trail.", "spin": "It turns all the time.", "float": "It floats up and down.", "pulse": "It gets bigger and smaller.", "rainbow": "It changes its colour all the time.", "look at mouse": "It looks at the mouse.",
    "follow mouse": "It follows the mouse.", "wrap around": "It comes back on the other side of the screen.", "stay on screen": "It stays on the screen.", "wander": "It walks around on its own.", "run away": "It runs away from the player.", "chase": "It chases the player.", "patrol": "It goes to and fro.", "magnet": "Coins that are near fly to it.", "enemy gun": "It shoots at the player.",
    "gun": "It shoots at the mouse with a click or space.", "explosion": "It bursts into pieces when it is gone.", "speech bubble": "It says that when the player is near.", "respawn": "It comes back after a while.",
}  # fmt: skip


async def _tempo(folder: Path, op: dict, title: str, look: dict) -> str:
    """The whole game slower or faster: one small node with its number."""
    there = next((r for r in look["nodes"] if str(r.get("script") or "").endswith("/tempo.gd")), None)
    now = float((await ask(folder, "numbers", who=there["path"])).get("tempo", 1.0)) if there else 1.0
    new = round(min(3.0, max(0.25, now * op["by"])), 2)
    if abs(new - 1) < 0.03:
        new = 1.0
    if there:
        await ask(folder, "do", title=title, ops=[{"do": "set", "who": [there["path"]], "props": {"tempo": f"{new:g}"}}])
    else:
        t = pieces.piece("tempo", "2d")
        t["props"]["tempo"] = f"{new:g}"
        names = (await ask(folder, "do", title=title, ops=[{"do": "files", "files": _files(t)}]))["done"][0].get("names", {})
        await ask(folder, "do", title=title, ops=[{"do": "tree", "tree": _placed(t, names), "under": ".", "still": True}])
    if other := _starts_with(look):
        return f"This scene runs at {new * 100:g} % of its speed now.{other}"
    return "The game runs at its normal speed again." if new == 1 else f"The whole game runs at {new * 100:g} % of its speed now. You see it when you start it."


def _starts_with(look: dict) -> str:
    """Another scene is open than the one the game begins with (seen for real
    on 2026-12-24: the slowdown went into the wrong one)."""
    main, here = str(look.get("main") or ""), str(look.get("scene") or "")
    if not main or not here or main == here or main not in (look.get("scenes") or [main]):
        return ""
    name = Path(main).stem.replace("_", " ")
    return f" But the game starts with “{name}”: say “open the {name} scene”."


async def _solid(folder: Path, op: dict, title: str, look: dict) -> str:
    """What one falls through gets a body and a shape as big as it looks."""
    if _space(look) == "3d":
        raise InstantError("I can do that in 2D scenes only for now.")
    who = resolve(op["who"], look)
    rows = {r["path"]: r for r in look["nodes"]}
    done = []
    for w in who:
        inside = [r for r in look["nodes"] if r["path"].startswith(w + "/")]
        size = next((r["size"] for r in (rows[w], *inside) if r.get("size") and len(r["size"]) == 2 and min(r["size"]) > 0), None)
        if any(r["type"].startswith("CollisionShape") for r in inside) or size is None:
            continue
        shape = {"type": "CollisionShape2D", "name": "Shape", "props": {"shape": {"new": "RectangleShape2D", "size": f"Vector2({size[0]:g}, {size[1]:g})"}}}
        body = rows[w]["type"].endswith("Body2D") or rows[w]["type"] == "Area2D"
        corner = rows[w]["type"] in ("ColorRect", "TextureRect", "Panel")  # these are placed by their corner
        if corner:
            shape["props"]["position"] = f"Vector2({size[0] / 2:g}, {size[1] / 2:g})"
        await ask(folder, "do", title=title, ops=[{"do": "tree", "tree": shape if body else {"type": "StaticBody2D", "name": "Solid", "props": {}, "nodes": [shape]}, "under": w, "still": True}])
        done.append(w)
    name = _spaced(rows[who[0]]["name"])
    if not done:
        raise InstantError(f"The {name} is solid already, so it must be something else: maybe the player moves by its position instead of its speed, or their collision layers differ. Say “read the player's script” and I look.")
    _last[:] = who
    return f"The {name} is solid now: nothing falls through it."


async def _counts(folder: Path, op: dict, title: str, look: dict) -> str:
    """The lives and the time: what is there gets another number, else it comes."""
    script = "countdown" if op["do"] == "time" else "health"
    there = next((r for r in look["nodes"] if re.fullmatch(rf"{script}(?:_\w+)?\.gd", str(r.get("script") or "").rsplit("/", 1)[-1])), None)
    if op["do"] == "needs lives":
        if there is not None:
            return ""
        if op.get("count") == 1:
            await _add(folder, {"do": "add", "count": 1, "thing": script, "inner": {"Lives": {"lives": "1", "text": "=♥"}}}, title, look)
            return "He has one life."
        await _add(folder, {"do": "add", "count": 1, "thing": "health"}, title, look)
        return "Three lives came with it."
    props = {"seconds": f"{op['seconds']:g}", "text": f"={op['seconds']:g}"} if script == "countdown" else {"lives": str(op["count"]), "text": "=" + " ".join("♥" * op["count"]), "grow_horizontal": "0"}
    if there is not None:
        await ask(folder, "do", title=title, ops=[{"do": "set", "who": [there["path"]], "props": props}])
    else:
        await _add(folder, {"do": "add", "count": 1, "thing": script, "inner": {"Seconds" if script == "countdown" else "Lives": props}}, title, look)
    if script == "countdown":
        return f"It counts down from {op['seconds']:g} seconds. At zero the scene starts again."
    return f"{op['count']} {'life' if op['count'] == 1 else 'lives'} now."


async def _give(folder: Path, op: dict, title: str, look: dict) -> str:
    """An ability is a small node with its own script under who has it: what
    was there stays as it is, and deleting that node takes it away again."""
    name, space = op["name"], _space(look)
    if space == "3d" and name not in pieces._BOTH:
        raise InstantError("That works in 2D scenes only for now.")
    try:
        who = resolve(op["who"], look)
    except InstantError:
        if op["who"] not in ("player", "enemy"):
            raise
        raise InstantError(f"There is no {op['who']} yet. Say “add {'an' if op['who'] == 'enemy' else 'a'} {op['who']}” first.") from None
    t = pieces.piece(name, space)
    rows = {r["path"]: r for r in look["nodes"]}
    if name in ("dash", "magnet") and not rows[who[0]]["type"].startswith("CharacterBody"):
        raise InstantError(f"The {_spaced(rows[who[0]]['name'])} does not move by itself. Say it for the player.")
    who = [w for w in who if f"{w}/{t['name']}" not in rows and not (name == "hurts" and str(rows[w].get("script") or "").rsplit("/", 1)[-1].startswith("hurts"))]
    if not who:
        return "It does that already."
    if op.get("text"):
        t["props"]["text"] = "=" + op["text"]
    if op.get("harm"):
        t["props"]["harm"] = str(op["harm"])
    if op.get("seconds"):
        t["props"]["seconds"] = f"{op['seconds']:g}"
    key = op.get("key") or "shift"
    if name == "gun" and op.get("key"):
        key = op["key"] = "space" if op["key"].startswith("space") else op["key"]
    if op.get("key"):
        t["props"]["key"] = _keycode(key)
    there = (await ask(folder, "do", title=title, ops=[{"do": "files", "files": _files(t)}]))["done"][0].get("names", {})
    await ask(folder, "do", title=title, ops=[{"do": "tree", "tree": _placed(t, there), "under": w, "still": True} for w in who])
    _last[:] = who
    many = len(who) > 1
    said = "The game is over when it falls." if op.get("harm") else _GIVEN[name].format(key=key.capitalize())
    if name == "gun" and op.get("key"):
        said = f"Press {key.capitalize()} to shoot."
    return said if not many else re.sub(r"^It (\w+?)((?<=sh)es|(?<=ch)es|(?<=o)es|s)\b", r"They \1", said).replace(" its ", " their ")


def _keycode(key: str) -> int:
    return {"shift": 4194325, "maj": 4194325, "space": 32, "spacebar": 32, "space bar": 32, "espace": 32, "control": 4194326, "ctrl": 4194326, "alt": 4194328, "tab": 4194306, "enter": 4194309}.get(key) or ord(key[0].upper())


def _resize(who: list[str], by: list[float], look: dict, three: bool) -> list[dict]:
    ops = []
    for p in who:
        row = next(r for r in look["nodes"] if r["path"] == p)
        parts = [r for r in look["nodes"] if r["parent"] == p]
        v = lambda x, y: f"Vector3({x:g}, {y:g}, {x:g})" if three else f"Vector2({x:g}, {y:g})"  # noqa: E731
        if row["type"] in ("Label", "Button"):
            ops.append({"do": "set", "who": [p], "props": {"scale": v(*by)}, "times": True})
        elif parts and re.search(r"Body|Area", row["type"]):
            round_ = any(r["type"].startswith("CollisionShape") for r in parts) and any("pic" in r for r in parts)
            x, y = (max(by), max(by)) if round_ and by[0] != by[1] and max(by) > 1 else (min(by), min(by)) if round_ and by[0] != by[1] else by
            some = [r["path"] for r in parts if not re.search(r"Camera|Timer|Gun", r["type"] + r["name"])]
            ops.append({"do": "set", "who": some, "props": {"scale": v(x, y), "position": v(x, y)}, "times": True})
        else:
            ops.append({"do": "set", "who": [p], "props": {"scale": v(*by)}, "times": True})
        if by[1] != 1 and row["parent"] == "." and row.get("size") and row.get("at"):  # it grows up from the ground
            up = (by[1] - 1) * row["size"][1] / 2
            ops.append({"do": "set", "who": [p], "props": {"position": f"Vector3(0, {up:g}, 0)" if three else f"Vector2(0, {-up:g})"}, "add": True})
    return ops


async def _numbers(folder: Path, op: dict, who: list[str], title: str, look: dict) -> str:
    """"Faster", "set the jump to 700": the numbers of its script, or its own."""
    first = who[0]
    near = [first, *(r["path"] for r in look["nodes"] if r["parent"] == first)]
    have = {p: await ask(folder, "numbers", who=p) for p in near[:8]}
    if op["do"] == "numbers":
        done = []
        for w in who:
            for p in (w, *(r["path"] for r in look["nodes"] if r["parent"] == w)):
                mine = have.get(p) or await ask(folder, "numbers", who=p)
                props = {k: f"{op['by']:g}" for k in op["props"] if k.split(":")[0] in mine or ":" in k and k.split(":")[0] in str(mine)}
                if props and all(":" not in k or p == w for k in props):
                    got = await ask(folder, "do", title=title, ops=[{"do": "set", "who": [p], "props": props, "times": True}])
                    done += [(k, got["done"][0]["now"][k]) for k in props]
                    break
        if not done:
            raise InstantError(f"The {_spaced(first.rsplit('/', 1)[-1])} has no {op['props'][0].split(':')[-1]} that I can change.")
        k, v = done[0]
        return f"Its {k.split(':')[-1].replace('_', ' ')} is {float(v):g} now." if len(who) == 1 else f"The {blender._plural(_spaced(re.sub(r'[0-9]+$', '', first.rsplit('/', 1)[-1])).lower())} have {'more' if op['by'] > 1 else 'less'} {k.split(':')[-1].replace('_', ' ')} now: {float(v):g}."
    want = re.sub(r"\W", "", op["name"].casefold())
    best = None
    for p in near[:8]:
        names = {re.sub(r"\W|_", "", k.casefold()): k for k in have[p]}
        k = names.get(want) or next((v for n, v in names.items() if want in n and len(want) >= 4), None) or next((names[n] for n in difflib.get_close_matches(want, names, 1, 0.8)), None)
        if k:
            best = (p, k)
            break
    if best is None and _full(_IT, op.get("who") or "it"):
        # "Set the speed to 400", with a gem still chosen: the player has one.
        hero = next((r["path"] for r in look["nodes"] if "player" in r.get("groups", [])), None)
        if hero is not None and hero not in who:
            try:
                return await _numbers(folder, {**op, "who": "the player"}, [hero], title, look)
            except InstantError:
                pass  # told of what was chosen, not of the player
    if best is None:
        own = [k for k in have[first] if have[first][k].replace(".", "").replace("-", "").isdigit()][:0]
        raise InstantError(f"I find no “{op['name']}” on the {_spaced(first.rsplit('/', 1)[-1])}.{_listed(own)}")
    p, k = best
    old, v = have[p][k], op["value"]
    if old.startswith("Vector2"):
        v = f"Vector2({v}, {v})"
    elif old.startswith("Vector3"):
        v = f"Vector3({v}, {v}, {v})"
    elif old in ("true", "false"):
        v = v if v in ("true", "false") else "true" if v != "0" else "false"
    await ask(folder, "do", title=title, ops=[{"do": "set", "who": [p], "props": {k: v}}])
    if k == "jumps":
        return "It jumps once now." if v == "1" else f"It can jump {({'2': 'twice', '3': 'three times'}).get(v, v + ' times')} now."
    return f"The {k.replace('_', ' ')} {'are' if re.search(r'[^s]s$', k) else 'is'} {op['value']} now."


# --------------------------------------------------------- whole games and wishes


def script_lines(text: str) -> list[tuple[str, str]]:
    """[(line, the code that belongs to it)]: "script Name" goes on to "end"."""
    out, name, code = [], None, []
    for line in text.splitlines():
        if name is not None:
            if line.strip() == "end" or line.startswith("```"):
                out.append((name, "\n".join(code).strip("\n") + "\n"))
                name, code = None, []
                continue
            if not re.match(r"(?:node|add|script|delete|set) [A-Z]\w*", line):
                code.append(line)
                continue
            out.append((name, "\n".join(code).strip("\n") + "\n"))  # the model forgot "end"
            name, code = None, []
        if re.match(r"script\s+\S", line.strip()):
            name = line.strip()
        elif line.strip() and not line.strip().startswith("```"):
            out.append((line.strip(), ""))
    if name is not None and code:
        out.append((name, "\n".join(code).strip("\n") + "\n"))
    return out


class _Bad(ValueError):
    """A line that cannot be done, in words for the model."""


class _NoPiece(_Bad):
    """"add trampoline" before the lines that build one."""


async def _line(folder: Path, line: str, code: str, title: str, look: dict, made: list[str], may: bool = True) -> str:
    """One line of a game or of the model; what it made, or "". `may`: scripts
    that were there before may be written again."""
    verb, _, rest = line.partition(" ")
    verb = verb.casefold()
    fields = pieces._fields(rest)
    if fields and verb == "add" and fields[0] in ("PIECE", "ABILITY"):
        fields = fields[1:]
    if not fields:
        raise _Bad(f"“{line}” says nothing")
    if verb in ("node", "add") and (m := re.match(r"(\w+(?: \w+)?) at (-?[\d.]+[ ,]+-?[\d.]+)$", fields[0])):
        fields[:1] = [m[1], f"at {m[2]}"]
    if verb == "add":
        op: dict = {"do": "add", "thing": fields[0], "count": 1, "props": {}}
        for i, f in enumerate(fields[1:]):
            k, _, v = f.partition(" ")
            if k == "at":
                op["at"] = [float(x) for x in re.findall(r"-?\d*\.?\d+", v)]
            elif k == "color" and re.fullmatch(r"#[0-9A-Fa-f]{6}", v.strip()):
                op["color"] = v.strip()
            elif k == "color":
                op["color"] = blender._COLOURS.get(v.strip().casefold(), "#4DA6FF")
            elif k == "scale":
                op["scale"] = float(v)
            elif k == "under":
                op["under"] = v
            elif k == "text":
                op["text"] = v.strip('" ')
            elif k == "wide":  # a platform of another length
                op["wide"] = float(v)
            elif i == 0 and not v and re.fullmatch(r"\w+", k):
                op["name"] = k
            else:
                op["props"][k] = pieces._value(v)
        if op["thing"] in pieces.abilities(_space(look)):
            await _give(folder, {"name": op["thing"], "who": op.get("under") or "the player", "text": op.get("text")}, title, look)
            return ""
        if what(op["thing"], _space(look)) is None:
            raise _NoPiece(f"there is no piece “{fields[0]}”, build it with node and script lines")
        before = list(_last)
        said = await _add(folder, op, title, look)
        if op.get("wide") and _last:
            now = await ask(folder, "look")
            row = next(r for r in now["nodes"] if r["path"] == _last[0])
            await ask(folder, "do", title=title, ops=_resize(_last, [op["wide"] / row["size"][0], 1], now, _space(look) == "3d"))
        made += [p for p in _last if p not in before]
        return said if said.startswith("Made") else ""
    if verb == "node":
        if any(p.rsplit("/", 1)[-1] == fields[0].partition(" ")[2].strip() for p in made):
            return ""  # the model says it again with its corrected script
        t, under, at = pieces.node("; ".join(f for f in fields if not re.match(r"(?:under|at) ", f))), ".", None
        for f in fields[1:]:
            if f.startswith("under "):
                under = resolve(f[6:], look)[0] if f[6:].strip() not in (".", "Main", "root", look["nodes"][0]["name"]) else "."
            elif f.startswith("at "):
                at = [float(x) for x in re.findall(r"-?\d*\.?\d+", f)]
        there = (await ask(folder, "do", title=title, ops=[{"do": "files", "files": _files(t)}]))["done"][0].get("names", {})
        got = await ask(folder, "do", title=title, ops=[{"do": "tree", "tree": _placed(t, there), "under": under, "still": under != "." or not re.search("2D|3D", t["type"]) or at is None, **({"at": at} if at else {})}])
        made += got["new"]
        return ""
    if verb == "set":
        t = pieces.node("Node2D X; " + "; ".join(fields[1:]))
        await ask(folder, "do", title=title, ops=[{"do": "set", "who": resolve(fields[0], look)[:1], "props": t["props"]}])
        return ""
    if verb == "delete":
        name = fields[0].split()[-1]
        if not any(r["name"] == name for r in look["nodes"]):
            return ""  # it takes back what it did not make
        fields[0] = name
        await ask(folder, "do", title=title, ops=[{"do": "delete", "who": resolve(fields[0], look)[:1]}])
        return ""
    if verb == "root":
        t = pieces.node("Node2D X; " + "; ".join(fields))
        if t.get("script"):
            there = (await ask(folder, "do", title=title, ops=[{"do": "files", "files": _files(t)}]))["done"][0]["names"]
            await ask(folder, "do", title=title, ops=[{"do": "script", "who": ".", "path": there["scripts/" + t["script"]]}])
        return ""
    if verb == "script":
        if not may and fields[0].casefold() not in ("main", "root") and (row := next((r for r in look["nodes"] if r["path"] == resolve(fields[0], look)[0]), None)) and row["script"] and row["path"] not in made:
            raise _Bad(f"{row['name']} has a script that works, leave it. Write “node Node NewName; under {row['name']}” and “script NewName” with a small script that uses get_parent()")
        await _script(folder, fields[0], code, title, look, made)
        return ""
    raise _Bad(f"“{verb}” is not a kind of line")


async def _script(folder: Path, who: str, code: str, title: str, look: dict, made: list[str]) -> None:
    """Code for a node, after Godot found no mistake in it."""
    row = look["nodes"][0] if who.casefold() in ("main", "root", ".", look["nodes"][0]["name"].casefold()) else next(r for r in look["nodes"] if r["path"] == resolve(who, look)[0])
    code = code.replace("    ", "\t") if "\t" not in code else code
    if not re.search(r"^extends ", code, re.M):
        code = f"extends {row['type']}\n\n{code}"
    if len(code) < 30:
        raise _Bad("the script is empty")
    own = re.search(r"^extends (\w+)[ \t]*$", code, re.M)
    if own and own[1] != row["type"] and row["path"] != ".":
        if row["path"] in made and not any(r["parent"] == row["path"] for r in look["nodes"]):  # its node is of another kind: that kind then
            await ask(folder, "do", title=title, ops=[{"do": "delete", "who": [row["path"]]}, {"do": "tree", "tree": {"type": own[1], "name": row["name"], "props": {}}, "under": row["parent"], "still": True}])
        elif row["type"] not in ("Node", "Node2D", "Control"):
            code = code[: own.start(1)] + row["type"] + code[own.end(1) :]
    good = await ask(folder, "check", code=code)
    if not good["good"]:
        raise _Bad("the script of " + who + " has mistakes: " + "; ".join(f"line {w['line']}: {w['text'].removeprefix('Parse Error: ')}" for w in good["wrong"][:4]))
    if row["script"] and row["script"].startswith("res://") and "/addons/" not in row["script"]:
        await ask(folder, "do", title=title, ops=[{"do": "over", "path": row["script"], "text": code}])
        return
    file = f"scripts/{re.sub(r'[^a-z0-9_]', '', _spaced(row['name']).replace(' ', '_'))}.gd"
    there = (await ask(folder, "do", title=title, ops=[{"do": "files", "files": {file: code}}]))["done"][0]["names"]
    await ask(folder, "do", title=title, ops=[{"do": "script", "who": row["path"], "path": there[file]}])


def recipes(text: str, most: int = 5) -> str:
    """The worked examples nearest to a wish: the model does what it is shown."""
    parts = [p.partition("\n") for p in re.split(r"^# ", (pieces.HOME / "recipes.txt").read_text(encoding="utf-8"), flags=re.M)[1:]]
    stem = lambda s: {re.sub(r"(?:ing|es|ed|s|e)$", "", w) for w in re.findall(r"[a-z]{2,}|\d", s.casefold())} - _SMALL  # noqa: E731
    heads = [stem(h) for h, _, _ in parts]
    want = stem(text)
    rare = lambda w: 1 / (1 + sum(w in h for h in heads))  # noqa: E731
    order = sorted(range(len(parts)), key=lambda i: -sum(rare(w) for w in want & heads[i]))
    keep = sorted(order[:most], key=order.index, reverse=True)  # the nearest one last
    return "\n\n".join(f'Example, "{parts[i][0].strip()}":\n{parts[i][2].strip()}' for i in keep)


_SMALL = {"th", "a", "an", "i", "it", "is", "of", "to", "in", "on", "and", "when", "with", "that", "for", "at", "me", "my", "mak", "player", "press", "all", "so", "can", "want", "if"}


def _games() -> dict[str, str]:
    out = {}
    for part in re.split(r"^# ", (pieces.HOME / "games.txt").read_text(encoding="utf-8"), flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        out[head.strip()] = body
    return out


async def _game(folder: Path, name: str, title: str) -> str:
    """A whole small game in a scene of its own."""
    text = _games()[name]
    space = "3d" if name == "3d world" else "2d"
    scene = re.sub(r"\W", "_", name) if not name[0].isdigit() else "world"
    got = await ask(folder, "do", title=title, ops=[{"do": "scene", "path": f"res://{scene}.tscn", "tree": {"type": "Node3D" if space == "3d" else "Node2D", "name": _node_name(name) if not name[0].isdigit() else "World"}}])
    path = got["done"][0]["path"]
    made: list[str] = []
    tells = []
    # It fills any window, also a tiled one; a choice of the user stays.
    await ask(folder, "do", title=title, ops=[{"do": "setting", "name": "display/window/stretch/mode", "value": "=canvas_items", "only": "disabled"}])
    for line, code in script_lines(text):
        if line.startswith("say "):
            tells.append(line[4:])
            continue
        look = await ask(folder, "look")
        await _line(folder, line, code, title, look, made)
    await ask(folder, "do", title=title, ops=[{"do": "setting", "name": "application/run/main_scene", "value": "=" + path}, {"do": "save"}, {"do": "select", "who": []}])
    return f"Your {name} is ready. {' '.join(tells)} Say “run the game”."


PLANNER = """You build small games in Godot 4 for someone who speaks to you. Answer only with lines of these kinds, nothing else, no explanation:

add PIECE; Name; at x y
  A ready-made piece that already works. PIECE is one of: {pieces}.
  Coins add to a "score" piece by themselves, enemies and spikes take lives from a "health" piece by themselves.
add ABILITY; under Name
  A ready-made ability for a thing that is there. ABILITY is one of: {abilities}.
node TYPE Name; under Parent; property value; property value
  A plain Godot node. Short forms: "shape rect 40 40", "shape circle 20", "polygon rect 64 64", "color #FF0000", "text "Hello"", "position 10 20", "font_size 32", "group enemy".
set Name; property value
delete Name
script Name
...the whole GDScript of that node, indented with tabs...
end

Rules:
- Do only what is asked, with as few lines as possible. Use a ready-made piece when one fits, then no script is needed.
- A new behaviour is a new small node of its own under the thing, with a short script that reaches the thing with get_parent(). Never write the script of a thing again only to add to it. Write it again only when the request is to change or fix what that script does.
- GDScript of Godot 4: @export var, @onready var, velocity then move_and_slide() without arguments, signal.connect(function) and never connect("signal", self, "function"), await get_tree().create_timer(1.0).timeout, Input.is_action_just_pressed("ui_accept") is space. Actions that exist: ui_left ui_right ui_up ui_down ui_accept ui_cancel. For other keys: Input.is_physical_key_pressed(KEY_E).
- The player is in the group "player", enemies in "enemy". Find them with get_tree().get_first_node_in_group("player").
- Points: get_tree().call_group("score", "add", 1); the node in the group "score" has points. Lives: get_tree().call_group("health", "lose", 1); the node in the group "health" has lives, lose(1), gain(1). call_group gives nothing back.
- Players and enemies have speed; a player that jumps also has jump and gravity. All have velocity and global_position. Their drawing is $Picture, their shape $Shape.
- Something once: get_tree().create_timer(2.0).timeout. Something again and again: a Timer node with timeout.connect, or add delta to a var in _process. A key once: _unhandled_key_input. While a key is held: Input.is_physical_key_pressed in _process.
- The script starts with “extends” and the same TYPE as its node.
- Short scripts, no thinking in comments. Each script ends with a line “end”.
- 2D: x goes right, y goes DOWN, the screen is {wide} x {high}. New nodes for a script are made in the script when it runs, or with a "node" line before it.

{recipes}"""


async def _plan(session, folder: Path, text: str, title: str, look: dict, wrong: str = "") -> str:
    """A wish of any size, from the model; its scripts are tried first."""
    space = _space(look)
    system = PLANNER.replace("{pieces}", ", ".join(pieces.names(space))).replace("{abilities}", ", ".join(pieces.abilities(space))).replace("{wide}", str(look["view"][0])).replace("{high}", str(look["view"][1])).replace("{recipes}", recipes(text))
    seen = "\n".join(f"{'  ' * r['path'].count('/') if r['path'] != '.' else ''}{r['type']} {r['name']}" + (f" at {r['at'][0]:g} {r['at'][1]:g}" if r.get("at") and r["parent"] == "." else "") + (f", script {Path(r['script']).name}" if r["script"] else "") + (f", groups {' '.join(r['groups'])}" if r.get("groups") else "") for r in look["nodes"][:60])
    codes, room = [], 5000
    named = text.casefold()
    order = sorted((r for r in look["nodes"] if r["script"]), key=lambda r: (_spaced(r["name"]) not in named, r["path"] not in (*look["selected"], *_last), "player" not in r.get("groups", [])))
    for r in {r["script"]: r for r in reversed(order)}.values() if False else order:
        try:
            code = (folder / r["script"].removeprefix("res://")).read_text("utf-8")
        except OSError:
            continue
        if len(code) < room and not any(c[0] == r["script"] for c in codes):
            codes.append((r["script"], f"Script of {r['name']}:\n{code}"))
            room -= len(code)
    chosen = f"\nSelected: {', '.join(look['selected'])}" if look["selected"] else f"\n“It” is: {', '.join(_last)}" if _last else ""
    user = f"The scene ({space.upper()}):\n{seen}{chosen}\n\n" + "\n".join(c for _, c in codes) + f"\nRequest: {text}{wrong}"
    note, made, did = "", [], 0
    may = bool(wrong) or bool(re.search(r"\b(?:fix|repair|rewrite|change|replace|script|code|instead|corrige|r[ée]pare|modifie|change)\b", text, _I))
    finished: set[str] = set()
    for turn in range(3):
        out = ""
        async for part in blender.written(session, system, user + note, 2600, 0.2 + 0.2 * turn):
            out += part + "\n"
        if session.stopping or session.guard_tripped():
            return "Stopped."
        wrongs = []
        steps = script_lines(out)
        for line, code in steps:
            if line + code in finished:
                continue
            now = await ask(folder, "look")
            try:
                await _line(folder, line, code, title, now, made, may)
                finished.add(line + code)
                did += 1
            except _NoPiece as exc:
                if not any(c or other.startswith("node ") for other, c in steps):
                    wrongs.append(str(exc))
            except (_Bad, InstantError, ValueError, KeyError, StopIteration, IndexError) as exc:
                wrongs.append(str(exc) or type(exc).__name__)
        if not wrongs and did:  # does it run? a copy of the scene, unseen, for two seconds
            wrongs = await _tried(folder, "\n".join(c for _, c in steps))
            if wrongs:
                note = f"\n\nYou answered:\n{out.strip()[:3500]}\n\nIt is in the scene now, but when the game runs there are mistakes: {' | '.join(wrongs[:4])}. Write the wrong script again, whole, with the same name: “script Name” … “end”. No other lines."
                continue
        if not wrongs:
            break
        note = f"\n\nYou answered:\n{out.strip()[:3500]}\n\nThe other lines are done. Not done: {' | '.join(wrongs[:4])}. Answer again with only the corrected lines."
    if not did:
        raise InstantError("I did not find a way to do that. Say it in smaller steps.")
    if wrongs:  # nothing broken stays in the game
        try:
            await ask(folder, "undo")
        except InstantError:
            pass
        _last.clear()
        raise InstantError(f"I tried it three times and it still had a mistake ({wrongs[0][:140].rstrip('.')}). I took it back, your game is as before. Say it another way, or in smaller steps.")
    if made:
        _last[:] = made[:1]
    names = _listed([_spaced(p.rsplit("/", 1)[-1]) for p in made if "/" not in p])
    said = f"Made {names}." if names else "Done."
    return f"{said} I ran it unseen for two seconds, without mistakes. Say “run the game” to see it, or “undo”."


async def _tried(folder: Path, code: str) -> list[str]:
    """The mistakes when a copy of the scene runs without a window."""
    program = await asyncio.to_thread(exe)
    if program is None:
        return []
    try:
        await ask(folder, "pack")
        there = folder / "addons/apollo/try.gd"
        if not there.exists():
            shutil.copyfile(pieces.HOME / "try.gd", there)
        keys = list(dict.fromkeys(k.capitalize() if len(k) > 1 else k for k in re.findall(r"\bKEY_([A-Z0-9]+)\b", code)))[:8]
        run = await asyncio.create_subprocess_exec(
            str(program), "--headless", "--fixed-fps", "60", "--path", str(folder), "--script", "res://addons/apollo/try.gd", "--log-file", str(folder / ".godot/apollo/try.log"), "--", *keys,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, cwd=program.parent, creationflags=0x08000000 if sys.platform == "win32" else 0,
        )  # fmt: skip
        try:
            async with asyncio.timeout(15):
                out, _ = await run.communicate()
        except TimeoutError:
            run.kill()
            return []
    except (InstantError, OSError):
        return []
    return mistakes(out.decode("utf-8", "replace").replace("\r", ""))


# ------------------------------------------------------------------ mistakes, runs

_WRONG = re.compile(r"^(?P<kind>SCRIPT ERROR|USER ERROR|USER WARNING|ERROR): (?P<text>.+)\n(?:\s+at: (?P<at>.+)\n)?(?:\s*GDScript backtrace.*\n\s*\[0\] (?P<first>.+)\n)?", re.M)


def mistakes(log: str) -> list[str]:
    """What went wrong in the game, as one says it: "in player.gd, line 12: ..."."""
    out = []
    for m in _WRONG.finditer(re.sub(r"\x1b\[[0-9;]*m", "", log) + "\n"):
        place = next((re.search(r"res://(?P<f>[\w/. -]+\.gd):(?P<n>\d+)", x) for x in (m["first"] or "", m["at"] or "", m["text"]) if re.search(r"res://[\w/. -]+\.gd:\d+", x)), None)
        if place and place["f"].endswith("addons/apollo/try.gd"):
            place = None
        if m["kind"] == "ERROR" and place is None:
            continue  # of the engine, not of the game
        text = re.sub(r"^(?:Parse Error|Invalid call|Compile Error): ?", "", m["text"]).strip()
        out.append(f"{f'in {Path(place["f"]).name}, line {place["n"]}: ' if place else ''}{text}")
    return list(dict.fromkeys(out))


async def _in_sight(folder: Path, game: bool) -> None:
    """The game that was started, or the editor after it was stopped, on the
    screen: GlazeWM may put the game on another workspace, and then the user
    stood before an empty one when it ended (seen 2026-12-24)."""
    from . import windows_tasks as tasks

    if sys.platform != "win32" or not await asyncio.to_thread(tasks.tiles):
        return
    try:
        pids = {p for p, f in _editors().items() if f == folder}
        if game:
            pids = {p for p in _running() if p not in pids and project_of(_command(p)) == folder}
        for w in await tasks.windows():
            pid = ctypes.c_ulong()
            ctypes.windll.user32.GetWindowThreadProcessId(ctypes.c_void_p(int(w["handle"])), ctypes.byref(pid))
            if pid.value in pids:
                if not tasks.seen(w) or tasks.cloaked(w):
                    await tasks.bring_up(w)
                return
    except (InstantError, KeyError, ValueError, OSError):
        pass  # it runs, or it stopped, all the same


async def _run(folder: Path, scene: str) -> str:
    await ask(folder, "do", title="run", ops=[{"do": "run", "scene": scene}])
    began = time.monotonic()
    seen: list[str] = []
    while time.monotonic() - began < 4.0:
        await asyncio.sleep(0.3)
        log = await ask(folder, "log")
        if log["old"] < time.monotonic() - began + 1.5 and (seen := mistakes(log["log"])):
            break
        if time.monotonic() - began > 1.6 and log["playing"]:
            break
    if seen:
        more = f" There {'is' if len(seen) == 2 else 'are'} {len(seen) - 1} more." if len(seen) > 1 else ""
        return f"It runs, but there is a mistake {seen[0]}.{more} Say “fix it” and I try."
    if not log["playing"]:
        raise InstantError("The game closed at once. Say “what is the error”.")
    await _in_sight(folder, True)
    return "The game runs."


async def _answer(folder: Path, how: str, who: str, prop: str, look: dict) -> str:
    rows = look["nodes"]
    if how == "scene":
        if not rows:
            return "No scene is open. Say “new scene”, or “make a platformer”."
        tops = [re.sub(r"\d+$", "", r["name"]) for r in rows if r["parent"] == "."]
        said = [f"{tops.count(n)} {blender._plural(_spaced(n))}" if tops.count(n) > 1 else f"{'an' if _spaced(n)[0] in 'aeiou' else 'a'} {_spaced(n)}" for n in dict.fromkeys(tops)]
        return f"{rows[0]['name']} has {_listed(said, 12)}." if said else f"{rows[0]['name']} is empty."
    if how == "scenes":
        names = [Path(s).stem.replace("_", " ") for s in look["scenes"]]
        return f"There {'is' if len(names) == 1 else 'are'} {len(names)}: {_listed(names, 12)}." if names else "There are no scenes yet."
    if how == "error":
        found = mistakes((await ask(folder, "log"))["log"])
        if not found:
            return "I see no mistake from the last time the game ran."
        return f"There is a mistake {found[0]}." + (f" And {len(found) - 1} more." if len(found) > 1 else "") + " Say “fix it” and I try."
    path = resolve(who, look)[0]
    have = await ask(folder, "numbers", who=path)
    name = _spaced(path.rsplit("/", 1)[-1])
    if prop:
        k = next((k for k in have if k.replace("_", " ").casefold() == prop.casefold()), None) or next(iter(difflib.get_close_matches(prop.casefold().replace(" ", "_"), have, 1, 0.7)), None)
        return f"The {k.replace('_', ' ')} of the {name} is {re.sub(r"\.0$", "", have[k])}." if k else f"The {name} has no {prop}."
    row = next(r for r in rows if r["path"] == path)
    if row["script"]:
        code = (folder / row["script"].removeprefix("res://")).read_text("utf-8", "replace")
        own = re.findall(r"^@export.*? var (\w+)", code, re.M)
        if own:
            return f"The {name} has {_listed([f'{k.replace("_", " ")} {have.get(k, "")}'.strip() for k in own], 12)}. Say for example “set the {own[0].replace('_', ' ')} to …”."
    return f"You can change its place, size, colour, and all that is in the inspector on the right. Say for example “move the {name} up”."


_READER = """You help someone who makes a game in Godot, and you have read its scripts. Answer the question in one or two short sentences, at most 40 words, in plain words that can be read out loud: what happens in the game, which keys do it, and the numbers that matter. Say how it is NOW, with the values that are set now: something that would only happen with another value does not happen (then the answer is no, and in a few words what to change). When one script is asked about, answer about that one only. Only what the scripts say; what they do not say, you say that you do not see. No code, no lists, no file paths. Answer in the language of the question."""


def _scripts(folder: Path, look: dict, who: str, most: int = 7000, this: bool = False) -> list[tuple[str, str]]:
    """(the node, its script) for what is asked about, the one that is meant first."""
    rows = [r for r in look["nodes"] if r["script"]]
    first: list[str] = []
    if who and not re.fullmatch(r"(?:it|this|that|the|its|he|she|me|character|the (?:character|game)|game|(?:le |mon )?(?:jeu|personnage))", who.strip(), _I):
        try:
            first = resolve(who, look)
        except InstantError:
            first = []
        # "The follow script": by the name of its file. Then only that one is read.
        k = lambda s: re.sub(r"\W|_", "", s.casefold())  # noqa: E731
        named = k(re.sub(r"\b(?:the|this|that|my|script|code|le|la|mon|ce)\b", " ", who, flags=_I))
        if len(named) >= 3 and (same := [r["path"] for r in rows if k(Path(r["script"]).stem) == named] or [r["path"] for r in rows if named in k(Path(r["script"]).stem)]) and not first:
            first, rows = same, [r for r in rows if r["path"] in same]
    order = sorted(rows, key=lambda r: (r["path"] not in first, not this or r["path"] not in look["selected"], "player" not in _spaced(r["name"]).casefold() and "player" not in r.get("groups", [])))
    out: list[tuple[str, str]] = []
    for r in order:
        try:
            code = (folder / r["script"].removeprefix("res://")).read_text("utf-8", "replace")
        except OSError:
            continue
        if code not in [c for _, c in out] and len(code) < most:
            out.append((r["name"], code))
            most -= len(code)
    return out


async def _reads(session, folder: Path, text: str, who: str, look: dict) -> str:
    """A question about the code, answered from the scripts themselves."""
    this = bool(re.search(r"\b(?:this|that|selected|ce|cette)\b", text, _I))
    codes = await asyncio.to_thread(_scripts, folder, look, who, 7000, this)
    if this and codes and re.search(r"\bscripts?\b", text, _I) and any(r["script"] and r["path"] in look["selected"] for r in look["nodes"]):
        codes = codes[:1]  # "what does this script do": the selected one alone
    if not codes:
        return "There is no script in this scene yet. Say for example “make the player move with the arrow keys”."
    keys = ", ".join(f"{k}: {v}" for k, v in playing.read_keys(folder).items())
    wrong = mistakes((await ask(folder, "log"))["log"])
    user = "\n\n".join(f"Script of {n}:\n{c}" for n, c in codes) + (f"\n\nThe keys: {keys}" if keys else "") + (f"\nMistakes when it ran: {' | '.join(wrong[:3])}" if wrong else "")
    asked = text if re.search(r"\?|\b(?:how|why|what|which|comment|pourquoi|quel\w*|que)\b", text, _I) else f"What does the script of {codes[0][0]} do in the game?"
    parts = []
    async for part in blender.written(session, _READER, f"{user}\n\nQuestion: {asked}", 160, 0.0):
        parts.append(part)
    said = " ".join(" ".join(parts).replace("`", "").replace("*", "").split())
    if not said:
        raise InstantError("I read the code, but I could not put it into words. Ask me about one thing in it.")
    return said


async def run(session, b, intent: Intent) -> str | None:
    from . import windows_tasks as tasks

    global _undone_until, _used
    tasks.check(session)
    how, *more = intent.keys
    if how == "projects":
        names = list((await asyncio.to_thread(projects)).values())
        return f"You have {len(names)}: {_listed(names, 12)}. Say “open the project” and its name." if names else "I find no Godot projects yet. Say “make a new Godot project called …”."
    if how == "new":
        return await _new(more[0], more[1])
    if how == "open":
        return await _open(session, more[0])
    folder = await asyncio.to_thread(link)
    if folder is None:
        return await _join(session, intent)
    _used = folder
    look = await ask(folder, "look")
    if how == "window":
        about, other = json.loads(more[0]), json.loads(more[1])
        # "What does the enemy do" is about the enemy that is in the scene.
        node = next((n for n in look["nodes"] if about[0] == "where" and uimap._key(n["name"]) == uimap._key(about[1])), None)
        if node is not None:
            over = str(node.get("parent") or "")
            return f"{node['name']} is in the Scene panel on the left{', right under the top one' if over == '.' else ', under ' + over.rsplit('/', 1)[-1] if over else ', at the very top'}."
        in_scene = other and about[0] in ("does", "where", "press") and any(uimap._key(n["name"]) == uimap._key(about[1]) for n in look["nodes"])
        try:
            told = None if in_scene else await uimap.answer(uimap.Godot(folder), session, tuple(about), intent.text)
        except InstantError as exc:
            if "unknown request" not in str(exc):
                raise
            await asyncio.to_thread(_renew, folder)  # an older helper: there from Godot's next start on
            told = None
        if told is not None or other is None:
            return told
        how, *more = other
    title = f"{int(time.time() * 10) % 100000}: {intent.text[:40]}"
    if how == "play":
        (steps, sure), other = json.loads(more[0]), json.loads(more[1])
        if look["playing"] or sure or not other:
            if not look["playing"]:
                said = await _run(folder, "")
                if "mistake" in said:
                    return said
                await asyncio.sleep(0.6)  # its window comes up
            return await playing.play(session, b, folder, steps)
        how, *more = other
    if how in ("undo", "redo"):
        for _ in range(max(1, min(int(more[0]), 20))):
            await ask(folder, "undo", redo=how == "redo")
        return "Taken back." if how == "undo" else "Done again."
    if how == "ask":
        if more[0] == "code":
            return await _reads(session, folder, intent.text, more[1], look)
        return await _answer(folder, *more, look)
    if how == "plan":
        if not look["nodes"]:
            look = await _first_scene(folder, "3d" if re.search(r"\b3 ?d\b", intent.text, _I) else "2d")
        if emit := getattr(session, "emit", None):  # it takes some seconds, and nothing moves meanwhile
            await emit("say", text="Give me a few seconds, I'm writing it.")
        wrong = ""
        if re.match(r"(?:fix|repair|corrige|r[ée]pare)", _plain(intent.text), _I) and (seen := mistakes((await ask(folder, "log"))["log"])):
            wrong = "\nThe mistakes when the game ran: " + " | ".join(seen[:4])
        note = await _plan(session, folder, intent.text, title, look, wrong)
        _undone_until = time.monotonic() + UNDO_S
        return note
    said: list[str] = []
    for i, op in enumerate(json.loads(more[0])):
        if i:
            look = await ask(folder, "look")
        said.append(await _one(folder, op, title, look))
        if op["do"] not in ("run", "stop", "save", "screen", "open", "edit", "select", "new level"):
            _undone_until = time.monotonic() + UNDO_S
    return " ".join(dict.fromkeys(x for x in said if x)) or "Okay."


async def _first_scene(folder: Path, space: str, name: str = "Main") -> dict:
    kind = {"3d": "Node3D", "ui": "Control"}.get(space, "Node2D")
    tree: dict = {"type": kind, "name": name, "props": {"layout": 15} if space == "ui" else {}}
    file = re.sub(r"\W", "_", _spaced(name))
    await ask(folder, "do", title="new scene", ops=[{"do": "scene", "path": f"res://{file}.tscn", "tree": tree}])
    return await ask(folder, "look")


def _number_of(path: str) -> int:
    return int(m[1]) if (m := re.search(r"(\d+)$", Path(path).stem)) else 1


def _levels(look: dict) -> list[str]:
    """The scenes that are levels, the first one first."""
    found = [s for s in look["scenes"] if not re.search(r"menu|title|over|credits|settings", Path(s).stem, _I)]
    return sorted(found, key=lambda s: (_number_of(s), Path(s).stem.casefold()))


async def _new_level(folder: Path, op: dict, title: str, look: dict) -> str:
    """Another level begins as a copy of this one: a player and a ground are there."""
    here = str(look.get("scene") or "")
    if not here or not look["nodes"]:
        raise InstantError("No scene is open that the new level could start from. Say “make a platformer” first.")
    await ask(folder, "do", title=title, ops=[{"do": "save"}])
    text = (folder / here.removeprefix("res://")).read_text("utf-8")
    text = re.sub(r'^(\[gd_scene[^\]\n]*?) uid="[^"]*"', r"\1", text)  # a scene of its own
    base = re.sub(r"[_ ]?\d+$", "", Path(here).stem)
    taken = {Path(s).stem.casefold() for s in look["scenes"]}
    n = int(op.get("number") or max(map(_number_of, [here, *(s for s in look["scenes"] if re.sub(r"[_ ]?\d+$", "", Path(s).stem) == base)])) + 1)
    while f"{base}_{n}".casefold() in taken:
        n += 1
    name = f"{Path(here.removeprefix('res://')).parent.as_posix()}/{base}_{n}.tscn".removeprefix("./")
    made = (await ask(folder, "do", title=title, ops=[{"do": "files", "files": {name: text}}]))["done"][0].get("names", {})
    await ask(folder, "do", title=title, ops=[{"do": "open", "path": made.get(name, "res://" + name)}])
    _last.clear()
    return f"Level {n} is there and open: “{_spaced(base)} {n}”, a copy of “{_spaced(Path(here).stem)}” for you to change. In the level before, say “the flag leads to the next level”."


async def _next_level(folder: Path, op: dict, title: str, look: dict) -> str:
    """The door, the flag or the last coin: then the next scene comes."""
    here, levels = str(look.get("scene") or ""), _levels(look)
    others = [s for s in levels if s != here]
    want = int(op["to"]) if str(op.get("to") or "").isdigit() else 0
    if want:
        to = next((s for s in levels if re.search(rf"(?<!\d)0*{want}$", Path(s).stem)), None) or (levels[want - 1] if want == 1 and levels else None)
    else:
        after = [s for s in others if (_number_of(s), Path(s).stem.casefold()) > (_number_of(here), Path(here).stem.casefold())]
        to = (after or (others if len(others) == 1 else [None]))[0]
    if to is None or to == here:
        raise InstantError(f"There is no {'level ' + str(want) if want else 'next level'} yet. Say “make a second level”: it starts as a copy of this one." if to is None else "That is this level itself.")
    name = _spaced(Path(to).stem)
    props = {"next_scene": "=" + to}
    if op.get("coins"):
        there = [r["path"] for r in look["nodes"] if str(r.get("script") or "").rsplit("/", 1)[-1].startswith("all_coins")]
        if there:
            await ask(folder, "do", title=title, ops=[{"do": "set", "who": there[:1], "props": props}])
        else:
            await _add(folder, {"do": "add", "count": 1, "thing": "all coins", "inner": {".": props}}, title, look)
        return f"With the last coin, “{name}” comes."
    who = resolve(op["who"], look)
    rows = {r["path"]: r for r in look["nodes"]}
    flags = [p for p, r in rows.items() if str(r.get("script") or "").rsplit("/", 1)[-1].startswith("goal")]
    if len(flags) > 1 and len(who) == 1 and who[0] in flags:  # the one that was just added or is chosen, not the one with the plainest name
        who = [p for p in (*_last, *look["selected"]) if p in flags][:1] or flags
    goals = [w for w in who if str(rows[w].get("script") or "").rsplit("/", 1)[-1].startswith("goal")]
    if goals:
        await ask(folder, "do", title=title, ops=[{"do": "set", "who": goals, "props": props}])
    for w in who:
        if w in goals:
            continue
        if f"{w}/ToLevel" in rows:
            await ask(folder, "do", title=title, ops=[{"do": "set", "who": [f"{w}/ToLevel"], "props": props}])
            continue
        t = pieces.piece("to level", "2d")
        t["props"] |= props
        names = (await ask(folder, "do", title=title, ops=[{"do": "files", "files": _files(t)}]))["done"][0].get("names", {})
        await ask(folder, "do", title=title, ops=[{"do": "tree", "tree": _placed(t, names), "under": w, "still": True}])
    _last[:] = who
    locked = any(str(rows[w].get("script") or "").rsplit("/", 1)[-1].startswith("door") for w in who)
    return f"The {_spaced(rows[who[0]]['name'])} leads to “{name}” now." + (" It needs a key first, as before." if locked else "")


async def _one(folder: Path, op: dict, title: str, look: dict) -> str:
    do = op["do"]
    if do == "game":
        return await _game(folder, op["game"], title)
    if do == "scene":
        space = op["space"] or (_space(look) if look["nodes"] else "2d")
        now = await _first_scene(folder, space, op["name"] or ("Main" if not look["scenes"] else "Level"))
        _last.clear()
        return f"A new {space.upper() if space != 'ui' else 'menu'} scene, {Path(now['scene']).stem.replace('_', ' ')}."
    if do == "run":
        return await _run(folder, op["scene"])
    if do == "new level":
        return await _new_level(folder, op, title, look)
    if do == "next level":
        return await _next_level(folder, op, title, look)
    if do == "stop":
        if not look["playing"]:
            return "The game is not running."
        here = _in_front() in _running()
        await ask(folder, "do", title=title, ops=[op])
        if here:
            await _in_sight(folder, False)
        return "Stopped the game."
    if do == "save":
        await ask(folder, "do", title=title, ops=[op])
        return "Saved."
    if do == "screen":
        await ask(folder, "do", title=title, ops=[op])
        return "Okay."
    if do == "open":
        names = {re.sub(r"\W|_", "", Path(s).stem.casefold()): s for s in look["scenes"]}
        k = re.sub(r"\W|_", "", op["name"].casefold())
        found = names.get(k) or next((names[n] for n in difflib.get_close_matches(k, names, 1, 0.7)), None) or next((s for n, s in names.items() if k in n), None)
        if found is None:
            raise InstantError(f"There is no scene “{op['name']}”. There is: {_listed([Path(s).stem.replace('_', ' ') for s in look['scenes']]) or 'none yet'}.")
        await ask(folder, "do", title=title, ops=[{"do": "open", "path": found}])
        return f"Opened {Path(found).stem.replace('_', ' ')}."
    if do == "edit":
        rows = {r["path"]: r for r in look["nodes"]}
        k = re.sub(r"\W|_", "", re.sub(rf"^{_THE}", "", op["who"], flags=_I).casefold())
        file = next((s for s in look["scripts"] if re.sub(r"\W|_", "", Path(s).stem.casefold()) == k), None)
        if file is None:
            path = resolve(op["who"], look)[0]
            file = rows[path]["script"] or next((r["script"] for r in look["nodes"] if r["path"].startswith(path + "/") and r["script"]), "")
        if not file:
            raise InstantError("That has no script yet. Say what it should do, and I write one.")
        await ask(folder, "do", title=title, ops=[{"do": "edit", "path": file}])
        return f"Here is {Path(file).name}."
    if do == "main":
        path = look["scene"]
        if op["name"]:
            path = next((s for s in look["scenes"] if re.sub(r"\W|_", "", Path(s).stem.casefold()) == re.sub(r"\W|_", "", op["name"].casefold())), "")
        if not path:
            raise InstantError("I don't find that scene.")
        await ask(folder, "do", title=title, ops=[{"do": "setting", "name": "application/run/main_scene", "value": "=" + path}])
        return f"The game starts with {Path(path).stem.replace('_', ' ')} now."
    if do == "window":
        w, h = op["size"]
        await ask(folder, "do", title=title, ops=[{"do": "setting", "name": "display/window/size/viewport_width", "value": str(w)}, {"do": "setting", "name": "display/window/size/viewport_height", "value": str(h)}])
        return f"The game is {w} by {h} now."
    if do == "title":
        await ask(folder, "do", title=title, ops=[{"do": "setting", "name": "application/config/name", "value": "=" + op["name"]}])
        return f"The game is called {op['name']} now."
    if do == "add":
        if not look["nodes"]:
            three = op.get("space") == "3d" or what(op["thing"], "2d") is None or re.search(r"\b3 ?d\b", op["thing"], _I)
            look = await _first_scene(folder, "3d" if three else "2d")
        return await _add(folder, op, title, look)
    if not look["nodes"]:
        raise InstantError("No scene is open. Say “new scene” first.")
    return await _change(folder, op, title, look)


async def _open(session, name: str) -> str:
    folder = await asyncio.to_thread(_project, name)
    if folder is None:
        raise InstantError(f"I find no Godot project called {name}.")
    called = (await asyncio.to_thread(projects)).get(folder, folder.name)
    if await _start(folder):
        return f"“{called}” is open."
    return f"Opening “{called}”."


async def _join(session, intent: Intent) -> str:
    """The project in front has no helper yet: asked once, then it is put in
    while the project is closed, and opened again. Then what was asked is done."""
    folder = await asyncio.to_thread(_front_project)
    if folder is None:
        raise InstantError("No Godot project is open. Say “open the project” and its name, or “make a new Godot project”.")
    if (folder / "addons/apollo/plugin.gd").exists():
        raise InstantError("My helper in this project is not awake. Turn on “Apollo” in Project, Project Settings, Plugins, or open the project again.")

    async def yes(s):
        from . import windows_tasks as tasks

        front = next((w for w in await tasks.windows() if w.get("hasFocus")), None)
        program = _running().get(_in_front())  # the same Godot opens it again
        if front is None or await asyncio.to_thread(_front_project) != folder:
            raise InstantError("I lost sight of Godot's window. Ask me again.")
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(int(front["handle"])), 0x10, 0, 0)  # its own close: it asks about what is not saved
        for _ in range(600):
            await asyncio.sleep(0.1)
            if not ctypes.windll.user32.IsWindow(ctypes.c_void_p(int(front["handle"]))):
                break
        else:
            raise InstantError("Godot stays open. Close the project, then ask me again.")
        await asyncio.sleep(0.5)
        await asyncio.to_thread(put_in, folder)
        if not await _start(folder, program):
            return "The project opens again. Then say what to add."
        return await run(s, None, intent)

    _declined.add(str(folder))  # asked once; without a yes it goes on with the mouse
    raise Question("I can work inside Godot itself, fast and without the mouse, with a small helper of mine in this project (the folder addons/apollo). For that I close the project and open it again; Godot asks you first if something is not saved. Shall I? Say yes or no.", [("", yes)])
