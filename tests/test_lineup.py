"""The manager's own lineup (hsb/team.py LineupPlan): manual vs auto, injury
stand-ins, the game really using it, and old saves."""
from __future__ import annotations

import pytest

from hsb import Engine
from hsb.bridge import Session, handle
from hsb.team import FIELD_POSITIONS


def _nine(eng):
    team = eng.world.user_team
    players = team.auto_lineup()
    return team, players, team.suggest_positions(players)


def test_new_team_is_auto_with_a_valid_suggestion():
    eng = Engine.new(seed=3)
    team, players, pos = _nine(eng)
    assert team.lineup_plan is None
    assert sorted(pos.values()) == sorted(FIELD_POSITIONS)
    assert team.lineup() == players


def test_manual_lineup_order_is_used_and_auto_restores():
    eng = Engine.new(seed=3)
    team, players, pos = _nine(eng)
    order = [p.id for p in reversed(players)]
    eng.set_lineup(order, pos)
    assert [p.id for p in team.lineup()] == order
    eng.clear_lineup()
    assert team.lineup() == players


def test_bad_lineups_are_refused():
    eng = Engine.new(seed=3)
    team, players, pos = _nine(eng)
    ids = [p.id for p in players]
    with pytest.raises(ValueError):
        eng.set_lineup(ids[:8], pos)
    with pytest.raises(ValueError):
        eng.set_lineup(ids, {**pos, ids[0]: pos[ids[1]]})   # two at one position


def test_injured_starter_is_replaced_by_the_bench():
    eng = Engine.new(seed=3)
    team, players, pos = _nine(eng)
    ids = [p.id for p in players]
    eng.set_lineup(ids, pos)
    players[2].injury_weeks = 3
    got, slots, replaced = team.resolve_lineup()
    assert got[2].id != ids[2] and got[2].available
    assert slots[got[2].id] == pos[ids[2]] and replaced[got[2].id] == ids[2]
    assert team.lineup_plan.order == ids        # the plan itself is untouched


def test_off_position_glove_lowers_defense():
    eng = Engine.new(seed=3)
    team, players, pos = _nine(eng)
    ids = [p.id for p in players]
    eng.set_lineup(ids, pos)
    base = team.defense(team.lineup())
    # Put the best-fielding player at DH (no glove counted) and the worst at SS.
    best = max(players, key=lambda p: p.fielding)
    worst = min(players, key=lambda p: p.fielding)
    swapped = dict(pos)
    swapped[best.id], swapped[worst.id] = pos[worst.id], pos[best.id]
    eng.set_lineup(ids, swapped)
    assert team.defense(team.lineup()) != base


def test_game_uses_the_manual_order():
    import random
    from hsb.game import play_game
    eng = Engine.new(seed=3)
    team, players, pos = _nine(eng)
    order = [p.id for p in reversed(players)]
    eng.set_lineup(order, pos)
    other = next(t for t in eng.world.teams if t is not team)
    res = play_game(team, other, random.Random(1))
    assert [b.player_id for b in res.batting[team.id]][:9] == order


def test_rotation_and_bridge_round_trip():
    s = Session("", 3)
    eng = s.engine
    view = handle(s, {"cmd": "lineup"})["lineup"]
    assert view["auto"] and len(view["order"]) == 9 and view["rotation_auto"]
    ids = [r["id"] for r in view["order"]]
    pos = {r["id"]: r["slot"] for r in view["order"]}
    v = handle(s, {"cmd": "set_lineup", "order": list(reversed(ids)), "positions": pos})["lineup"]
    assert not v["auto"] and [r["id"] for r in v["order"]] == list(reversed(ids))
    arms = [r["id"] for r in v["rotation"]] + [r["id"] for r in v["other_pitchers"]]
    v = handle(s, {"cmd": "set_rotation", "ids": [arms[-1], arms[0]]})["lineup"]
    assert [r["id"] for r in v["rotation"]] == [arms[-1], arms[0]] and not v["rotation_auto"]
    v = handle(s, {"cmd": "lineup_auto"})["lineup"]
    v = handle(s, {"cmd": "rotation_auto"})["lineup"]
    assert v["auto"] and v["rotation_auto"]


def test_old_save_without_a_plan_is_auto():
    import pickle
    eng = Engine.new(seed=3)
    team = eng.world.user_team
    del team.__dict__["lineup_plan"]          # what a pre-lineup pickle looks like
    again = pickle.loads(pickle.dumps(eng))
    assert again.world.user_team.lineup_plan is None
    assert len(again.world.user_team.lineup()) == 9
