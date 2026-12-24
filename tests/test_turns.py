"""He plays a game in turns (server/turns.py): cards and buttons on the
screen, one thought for a whole turn."""

import asyncio

import pytest

from freefall.server import turns

NAMES = {1: "Slime", 2: "Health 38 of 38", 3: "Next: attacks for 14", 4: "Energy 3 of 3", 5: "Strike Damage 6 Cost 1", 6: "Defend Block 6 Cost 1", 7: "Defend Block 6 Cost 1", 8: "End turn", 9: "Main menu"}


def look(names=NAMES):
    return turns.Look([f"[{n}] {x}" for n, x in names.items()], dict(names))


@pytest.mark.parametrize("reply, does", [
    ("think: it hits for 14, two Defend block 12.\nclick 6 Defend\nclick 7 Defend\nclick 5 Strike\nclick 8 End turn", ["Defend Block 6 Cost 1", "Defend Block 6 Cost 1", "Strike Damage 6 Cost 1", "End turn"]),
    ("click [5] Strike", ["Strike Damage 6 Cost 1"]), ("- click 5", ["Strike Damage 6 Cost 1"]), ("play Strike\npress space", ["Strike Damage 6 Cost 1", "space"]), ("click 2 End turn", ["End turn"]),
    ("click 9 Main menu", []), ("click 77 Potion", []), ("press alt+f4", []), ("press enter", []), ("I would attack now.", []),
])  # fmt: skip
def test_what_his_words_do(reply, does):
    assert [m.name or m.key for m in turns.read(reply, look())[1]] == does


@pytest.mark.parametrize("text, end", [("Victory! Both enemies are beaten.", "won"), ("You win", "won"), ("Tu as gagné !", "won"), ("You lost. The Ogre was too strong.", "lost"), ("GAME OVER", "lost"), ("Partie terminée", "lost"), ("It's a draw", "draw"), ("Wins 3 Losses 2", ""), ("Next: attacks for 14", ""), ("If you win you get 5 coins", ""), ("Slime | You win when the ogre is dead | Next: attacks", "")])
def test_the_end_is_read_on_the_screen(text, end):
    assert turns.ended(text) == end


def test_what_changed_is_told_with_its_numbers():
    after = {**NAMES, 2: "Health 32 of 38", 4: "Energy 2 of 3"}
    del after[5]
    assert turns.happened(look(), look(after)) == "Health 38 of 38 -> Health 32 of 38; Energy 3 of 3 -> Energy 2 of 3"


class Fight:
    """One enemy, and two cards that move when one of them is played."""

    def __init__(self, dead=False):
        self.foe, self.cards, self.clicked, self.asked, self.dead = 12, ["Strike", "Strike", "Defend"], [], [], dead

    async def look(self):
        if self.foe <= 0:
            return look({1: "Victory!"})
        return look(dict(enumerate([f"Slime {self.foe}", *self.cards, "End turn"], 1)))

    async def click(self, n, now):
        self.clicked.append(now.names[n])
        if self.dead:
            return
        if now.names[n] == "End turn":
            self.cards = ["Strike", "Strike", "Defend"]
        else:
            self.cards.remove(now.names[n])
            self.foe -= 6 * (now.names[n] == "Strike")

    def play(self, *replies, stop=lambda: False):
        left = list(replies)

        async def ask(system, user):
            self.asked.append(user)
            return left.pop(0) if left else ""

        return asyncio.run(turns.Game(self.look, self.click, None, ask, stop).play())


def test_he_plays_a_turn_with_one_thought_and_reads_that_he_won():
    f = Fight()
    assert f.play("think: 12 left, two Strike finish it.\nclick 2 Strike\nclick 3 Strike\nclick 5 End turn") == "I won. That took 2 moves."
    assert f.clicked == ["Strike", "Strike"] and len(f.asked) == 1


def test_the_next_thought_knows_what_the_last_one_did():
    f = Fight()
    f.play("click 4 Defend\nclick 2 Strike\nclick 5 End turn", "click 2 Strike")
    assert f.foe <= 0 and "Slime 12 -> Slime 6" in f.asked[1]


def test_he_never_says_that_he_won_when_it_is_not_there():
    f = Fight(dead=True)
    said = f.play("think: I won.\nclick 2 Strike", "click 2 Strike", "click 5 End turn")
    assert "I don't know how to go on" in said and "won" not in said


def test_stop_stops_at_once():
    f = Fight()
    assert f.play("click 2 Strike", stop=lambda: True) == "I stopped." and not f.clicked


def test_the_lines_of_a_card_are_one_thing():
    said = [(1, "Slime", (60, 60, 90, 34)), (2, "Health 38 of 38", (60, 110, 200, 28)), (3, "Strike", (115, 480, 60, 24)), (4, "Strike", (301, 480, 60, 24)), (5, "Damage 6", (100, 540, 90, 24)), (6, "Damage 6", (286, 540, 90, 24)), (7, "Cost 1", (113, 600, 64, 24)), (8, "Cost 1", (299, 600, 64, 24)), (9, "End turn", (960, 395, 100, 24))]
    assert [name for _, name, _ in turns.cards(said)] == ["Slime", "Health 38 of 38", "End turn", "Strike, Damage 6, Cost 1", "Strike, Damage 6, Cost 1"]


def test_only_one_turn_when_he_is_asked_for_one():
    f = Fight()

    async def ask(system, user):
        return "click 2 Strike\nclick 4 End turn"

    assert asyncio.run(turns.Game(f.look, f.click, None, ask, lambda: False).play(1)) == "I played this turn: Strike, End turn." and f.foe == 6


def hand(*cards, power=3, health=36, block=0, foe=38, coming="attacks for 14"):
    names = ["Slime (fight 1 of 2)", f"Health {foe} of 38", f"Next: {coming}", f"You Health {health} of 36 Block {block}", f"Energy {power} of 3 Turn 1", *cards, "End turn"]
    return look(dict(enumerate(names, 1)))


STRIKE, DEFEND, SMASH, WALL = "Strike, Damage 6, Cost 1", "Defend, Block 6, Cost 1", "Smash, Damage 13, Cost 2", "Shield Wall, Block 14, Cost 2"


@pytest.mark.parametrize("seen, does", [
    (hand(DEFEND, WALL, STRIKE, STRIKE), ["Shield Wall", "Strike", "End turn"]),  # 14 comes, 14 blocked, and the last energy hits
    (hand(DEFEND, STRIKE, SMASH, STRIKE, foe=19), ["Smash", "Strike"]),  # it is over with these: nothing is blocked
    (hand(DEFEND, STRIKE, SMASH, STRIKE, coming="rests"), ["Smash", "Strike", "End turn"]), (hand(DEFEND, DEFEND, SMASH, health=8), ["Defend", "Defend", "End turn"]), (hand(STRIKE, power=0), ["End turn"]),
])  # fmt: skip
def test_the_sums_of_a_turn(seen, does):
    assert [m.name.split(",")[0] for m in turns.sums(seen)[1]] == does


@pytest.mark.parametrize("seen", [hand(STRIKE, "Trick, Draw 2 cards, Cost 1"), hand("Poison, 3 each turn, Cost 1"), look(), look({1: "Your move", 2: "Rock", 3: "Paper"}), look({**hand(STRIKE).names, 40: "Goblin Health 9 of 9"})])
def test_what_cannot_be_added_up_is_thought_about(seen):
    assert turns.sums(seen) is None


def test_he_wins_the_card_fight_most_of_the_time():
    """The rules of night-tests/godot/projects/duel: any cards win 11 of 100."""
    import random

    cards, foes = {"Strike": (1, 6, 0), "Defend": (1, 0, 6), "Smash": (2, 13, 0), "Shield Wall": (2, 0, 14)}, [(38, [14, 6, 20]), (56, [12, 24, 6, 16])]
    rng, won = random.Random(5), 0
    for _ in range(60):
        health, pile = 36, []
        for foe, moves in foes:
            t = 0
            while foe > 0 and health > 0:
                drawn = []
                for _ in range(5):
                    pile = pile or rng.sample(["Strike"] * 4 + ["Defend"] * 3 + ["Smash"] * 2 + ["Shield Wall"], 10)
                    drawn.append(pile.pop())
                coming = moves[t % len(moves)]
                shown = [f"{c}, {'Damage' if cards[c][1] else 'Block'} {cards[c][1] or cards[c][2]}, Cost {cards[c][0]}" for c in drawn]
                chosen = [m.name.split(",")[0] for m in turns.sums(hand(*shown, health=health, foe=foe, coming=f"attacks for {coming}"))[1] if m.name != "End turn"]
                assert sum(cards[c][0] for c in chosen) <= 3
                foe -= sum(cards[c][1] for c in chosen)
                if foe > 0:
                    health -= max(0, coming - sum(cards[c][2] for c in chosen))
                t += 1
            health = min(36, health + 6) if health > 0 else 0
        won += health > 0
    assert won >= 54


def test_what_the_real_game_looked_like():
    """Read from the real window on 2026-12-24: a zero as the letter O, the
    button on the line of the energy, two lines of the enemy as one."""
    names = ["Slime (fight 1 of 2)", "Health 38 of 38", "Next: attacks for 14", "A Slime stands in your way.", "You", "Health 36 of 36", "Block O", "Energy 3 of 3", "Turn 1", "End turn", WALL, STRIKE, STRIKE, STRIKE, DEFEND]
    lines = ["Slime (fight 1 of 2)", "Health 38 of 38", "Next: attacks for 14, The Slime hits you for 6.", "Health 36 of 36 Block O You", "Energy 3 of 3 Turn 1 End turn", "", WALL, STRIKE, STRIKE, STRIKE, DEFEND]
    why, moves = turns.sums(turns.Look([], dict(enumerate(names, 1)), lines=lines))
    assert why == "14 comes, 14 blocked, 6 of 38 hit" and [m.name.split(",")[0] for m in moves] == ["Shield Wall", "Strike", "End turn"]


@pytest.mark.parametrize("said, n", [("Block O", 0), ("Block 1O", 10), ("Health 36 of 36 Block O You", 0), ("Block 6", 6), ("Gain 5 block", 5), ("Health 30/36 Block 12", 12), ("Health 30/36", None)])
def test_a_number_as_it_is_read(said, n):
    assert turns._number(turns._BLOCK, said) == n
