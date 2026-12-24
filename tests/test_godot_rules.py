"""Rules of a game in a sentence (server/godot_rules.py). That each part works
is played in a real Godot: NIGHT/tools/godot_wishes.py."""

import pytest
from test_godot import PLAYER, does, helper, row, say, scene, waits  # noqa: F401

from freefall.instant import InstantError
from freefall.server import godot, godot_rules, pieces


def short(text):
    got = does(text)
    if not isinstance(got, list):
        return got
    return [" ".join(str(op[k]) for k in ("do", "name", "thing", "who", "key", "value", "count", "seconds", "by") if op.get(k) is not None and not (k == "count" and op["do"] == "add")) for op in got]


@pytest.mark.parametrize(
    "said, ours",
    [
        ("say you win when I have all the coins", "add all coins"),
        ("when all the coins are collected, show you win", "add all coins"),
        ("I win when I collect all the coins", "add all coins"),
        ("add a timer that counts down from 60", "time 60.0"),
        ("add a 30 second timer", "time 30.0"),
        ("add a two minute timer", "time 120"),
        ("add five lives", "lives 5"),
        ("give me 5 lives", "lives 5"),
        ("set the lives to 1", "lives 1"),
        ("I want a double jump", "number jumps the player 2"),
        ("give the player a triple jump", "number jumps the player 3"),
        ("make me shoot when I press X", "ability gun the player x"),
        ("when I touch the spikes I go back to the start", "ability back to start the spikes"),
        ("the lava sends me back to the start", "ability back to start the lava"),
        ("quand je touche les piques je reviens au début", "ability back to start les piques"),
        ("lower the gravity", "numbers player 0.6"),
        ("make the gravity stronger", "numbers player 1.5"),
        ("let me climb a ladder", "add ladder"),
        ("let the player wall jump", "ability wall jump player"),
        ("restart the game when I press R", "add restart key r"),
        ("add a restart button", "add restart key r"),
        ("make him jump higher", "numbers him 1.25"),
    ],
)
def test_a_rule_is_one_ready_made_part(said, ours):
    assert short(said) == [ours]


@pytest.mark.parametrize(
    "said, ours",
    [
        ("add a game over screen", "add game over screen"),
        ("show game over when I die", "add game over screen"),
        ("make the player blink when he gets hurt", "ability blink player"),
        ("shake the screen when I get hit", "ability shake player"),
    ],
)
def test_what_needs_lives_brings_them(said, ours):
    assert short(said) == ["needs lives", ours]


@pytest.mark.parametrize("said", ["restart the game", "restart the computer", "set a timer for 5 minutes", "give me a 5 minute timer", "shake my hand", "give me five minutes", "lower the volume", "I win", "what is a double jump"])
def test_other_sentences_are_no_rules(said):
    got = short(said)
    assert not isinstance(got, list) or not any(g.startswith(("time", "lives", "ability", "add")) for g in got), got


@waits
async def test_the_lives_that_are_there_get_another_number(helper):  # noqa: F811
    h = helper(scene(PLAYER, row("Health/Lives", "Label", script="res://scripts/health.gd")))
    assert await say("add five lives", h.look) == ["5 lives now."]
    assert not h.ops("tree") and h.ops("set")[0]["props"] == {"lives": "5", "text": "=♥ ♥ ♥ ♥ ♥", "grow_horizontal": "0"}  # to the left: seen in the real game, the fifth heart was outside
    assert await say("add a game over screen", h.look) != []
    assert [t["tree"]["name"] for t in h.ops("tree")] == ["GameOver"]  # the lives were there


@waits
async def test_lives_and_time_come_with_their_number(helper):  # noqa: F811
    h = helper(scene(PLAYER))
    await say("give me 7 lives", h.look)
    await say("add a 30 second timer", h.look)
    lives, time = (t["tree"]["nodes"][0]["props"] for t in h.ops("tree"))
    assert lives["lives"] == "7" and time["seconds"] == "30" and time["text"] == "=30"


@waits
async def test_all_the_coins_need_coins(helper):  # noqa: F811
    with pytest.raises(InstantError, match="add five coins"):
        await say("say you win when I have all the coins", helper(scene(PLAYER)).look)


def test_him_is_who_runs_around():
    look = scene(PLAYER, row("Coin", "Area2D", groups=["coin"]))
    look["selected"] = ["Coin"]
    godot._last.clear()
    assert godot.resolve("him", look) == ["Player"] == godot.resolve("me", look)

# The same rules in the words people use (2026-12-24): 31 of 89 at first.
IN_OTHER_WORDS = [
    ('add all coins', ['you win when all coins are collected', 'you win when you collect all the coins', 'the player wins when he has all the coins', 'win when all coins are collected', 'when you have every coin you win', 'you should win after collecting all the coins', 'the game is won when all the coins are taken', 'winning means getting all the coins', 'to win you need to collect all the coins', 'if I get all the coins I win the game', 'make me win when I get every coin', 'when there are no more coins you win', 'once all the coins are gone, show you win', 'on gagne quand on a toutes les pièces', 'tu gagnes quand tu as ramassé toutes les pièces', "je gagne quand j'ai toutes les pièces", 'le joueur gagne quand il a toutes les pièces']),
    ('add game over screen', ['game over when the player falls', 'game over when he falls', "it's game over when I die", "when I die it's game over", 'when the player dies show game over', 'the game is over when the player dies', 'make a game over screen when I lose', 'I lose when I fall', 'you lose when you fall', 'show a game over when he falls off', "if the player falls it's game over", 'game over quand je tombe', "quand le joueur tombe c'est game over", 'je perds quand je tombe', 'on perd quand on tombe']),
    ("lives 3", ["give him three lives", "the player has three lives", "I want three lives", "start with 3 lives", "he should have 3 lives", "you have three lives", "let the player have three lives", "make it three lives", "add 3 hearts", "donne-lui trois vies", "le joueur a trois vies", "je veux trois vies"]),
    ('ability gun', ['shoot with F', 'shoot when I press F', 'let me shoot with F', 'press F to shoot', 'F shoots', 'make him shoot with the F key', 'the player shoots when I press F', 'I want to shoot with F', 'when I press F he shoots', 'tirer avec F', 'je veux tirer avec F', "quand j'appuie sur F il tire"]),
    ('time 60', ['add a countdown of one minute', 'you have one minute', 'you have 60 seconds to win', 'give me a minute to finish the level', 'game over after 60 seconds', 'the time is up after one minute', 'time limit of 60 seconds', 'put a 60 second time limit', "j'ai une minute pour finir", 'ajoute un compte à rebours de 60 secondes']),
    ('restart key r', ['R restarts the game', 'press R to restart', 'restart with R', 'when I press R the game restarts', 'let me restart with R', 'I want to restart when I press R', 'recommencer avec R', "quand j'appuie sur R ça recommence"]),
    ("back to start", ["the spikes send me back to the start", "when he hits the spikes he starts again", "touching the spikes puts me back at the start", "if I touch the spikes I start over", "the player goes back to the beginning when he touches the spikes", "les piques me renvoient au début"]),
    ("checkpoint", ["add a checkpoint", "make this a checkpoint", "I want a checkpoint in the middle", "save my progress when I touch the flag", "respawn at the flag", "put a checkpoint here", "ajoute un point de contrôle"]),
    ("ability hurts", ["spikes kill the player", "the lava hurts me", "make the spikes hurt the player", "the player dies when he touches the lava", "I die when I touch the spikes", "when he touches the lava he loses a life", "if I touch the lava I die", "make the player die when he touches a platform", "les piques me tuent", "la lave me fait mal", "je meurs quand je touche la lave"]),
    ("ability falls", ["he loses a life when he falls", "falling costs a life", "the player dies when he falls", "when I fall I lose a life", "the player should die when he falls off", "je perds une vie quand je tombe", "I die when I fall"]),
]  # fmt: skip


@pytest.mark.parametrize("ours, said", [(o, s) for o, many in IN_OTHER_WORDS for s in many])
def test_a_rule_in_other_words(ours, said):
    got = " ; ".join(short(said))
    assert all(w in got for w in ours.split()), got


@pytest.mark.parametrize(
    "said",
    [
        "what happens when the player falls",
        "how do I win the game",
        "why do I lose a life when I fall",
        "remove the game over screen",
        "don't restart the game when I press R",
        "does the player have three lives",
        "play the game for 30 seconds",
        "wait 5 seconds",
        "run the game for one minute",
        "shoot every two seconds",
        "make the enemy shoot every 3 seconds",
        "make the enemies shoot at me",
        "shoot",
        "restart the game",
        "restart the scene",
        "start the game",
        "stop the game",
        "play again",
        "add three coins",
        "move all the coins to the right",
        "make all the coins blue",
        "delete all the coins",
        "collect all the coins",
        "the player falls too fast",
        "make the player fall slower",
        "when the player falls play a sound",
        "he won't jump",
        "press R",
        "press F",
        "play with the arrow keys",
        "I want to win",
        "I lost",
        "the player is dead",
        "the coin goes to the player",
        "save the scene",
        "save the project",
        "add a flag",
        "make the background blue",
        "the enemy has three lives",
        "make the platform move with the player",
        "open the player script",
        "I want a red button",
        "add a button with the letter R",
        "make the enemy fall when I touch it",
        "the timer is too fast",
        "change the timer to 30",
        "how many lives do I have",
        "win this fight",
        "shoot faster with F",
        "the spikes are too big",
        "hit the enemy with a sword",
    ],
)
def test_what_is_no_new_rule(said):
    assert godot_rules._meant(godot._plain(said), godot.number, godot._N) is None


def test_who_falls_loses_once_and_the_game_is_over_at_the_first_fall():
    assert does("he loses a life when he falls") == [{"do": "needs lives"}, {"do": "ability", "name": "falls", "who": "player"}]
    assert does("game over when he falls")[-1] == {"do": "ability", "name": "falls", "who": "player", "harm": 99}
    assert does("game over when he dies")[-1]["thing"] == "game over screen"


def test_every_ability_a_rule_names_is_there():
    for name in ("hurts", "falls", "back to start", "gun"):
        assert pieces.called(name) == name and name in godot._GIVEN
