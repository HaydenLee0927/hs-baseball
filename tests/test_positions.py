"""부포지션: a fielding rating per position, practice and games there."""
import random

from hsb.player import generate_player
from hsb.training import Assignment, game_experience, train_week
from hsb.world import create_world


def test_fielding_at_own_sub_and_untrained():
    p = generate_player(random.Random(1), position="SS")
    p.sub_fielding = {"2B": 30.0}
    assert p.fielding_at("SS") == p.fielding
    assert p.fielding_at("2B") == 30.0
    assert p.fielding_at("C") < 0.5 * p.fielding        # never practised at catcher
    assert p.positions() == {"SS": p.fielding, "2B": 30.0}


def test_practising_a_new_position_makes_it_a_sub_position():
    p = generate_player(random.Random(2), position="CF")
    p.sub_fielding = {}
    rng = random.Random(3)
    for _ in range(20):
        train_week(p, Assignment("fielding", position="LF"), rng)
        p.fatigue = 0
    assert p.fielding_at("LF") > p.fielding * 0.75 and "LF" in p.sub_fielding
    assert p.sub_fielding["LF"] <= p.sub_fielding_cap("LF")


def test_games_at_a_spot_raise_that_spot():
    p = generate_player(random.Random(4), position="3B", quality=0.9)
    p.grade, p.sub_fielding = 2, {"1B": 20.0}
    own = p.fielding
    game_experience(p, random.Random(5), pa=40, pos="1B")
    assert p.sub_fielding["1B"] > 20.0 and p.fielding == own


def test_auto_lineup_fills_every_spot_with_a_glove():
    w = create_world(seed=3)
    for t in w.teams[:10]:
        lineup = t.lineup()
        slots = t.slots(lineup)
        assert sorted(slots.values()) == sorted(["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH"])
