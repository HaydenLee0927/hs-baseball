"""Run with: python -m pytest   (or: python -m pytest -q tests/test_engine.py)"""
from __future__ import annotations

import copy
import random
from collections import Counter

import pytest

from hsb import Assignment, Engine
from hsb import rules
from hsb.competitions import round_robin_rounds, run_knockout, simple_play
from hsb.constitution import roll_constitution
from hsb.player import SUPINATION_PITCHES, generate_player
from hsb.serialize import to_data, to_json
from hsb.training import train_week


@pytest.fixture(scope="module")
def year_engine() -> tuple[Engine, list]:
    eng = Engine.new(seed=7)
    return eng, eng.run_year()


def test_rest_days_table():
    assert rules.required_rest_days(30) == 0
    assert rules.required_rest_days(31) == 1
    assert rules.required_rest_days(46) == 2
    assert rules.required_rest_days(61) == 3
    assert rules.required_rest_days(75) == 3
    assert rules.required_rest_days(76) == 4
    assert rules.required_rest_days(105) == 4


def test_round_robin_plays_every_pair_once():
    eng = Engine.new(seed=1)
    teams = eng.world.region_teams(eng.world.user_team.region)
    pairs = Counter(frozenset((h.id, a.id)) for rnd in round_robin_rounds(teams) for h, a in rnd)
    n = len(teams)
    assert len(pairs) == n * (n - 1) // 2
    assert set(pairs.values()) == {1}


def test_pitch_limit_and_rest_rule(year_engine):
    _, reports = year_engine
    last_outing: dict[str, tuple[int, int]] = {}
    for r in reports:
        for g in sorted(r.games, key=lambda g: g.day):
            for lines in g.pitching.values():
                for line in lines:
                    # A pitcher is pulled before the next batter once he reaches the limit.
                    assert line.pitches < rules.PITCH_LIMIT_PER_DAY + 9
                    if line.player_id in last_outing:
                        day, pitches = last_outing[line.player_id]
                        assert g.day > day + rules.required_rest_days(pitches)
                    last_outing[line.player_id] = (g.day, line.pitches)


def test_same_seed_same_world():
    a, b = Engine.new(seed=3), Engine.new(seed=3)
    a.run_weeks(22)
    b.run_weeks(22)
    assert [h["champion"] for h in a.world.history] == [h["champion"] for h in b.world.history]


def test_year_rollover(year_engine):
    eng, reports = year_engine
    w = eng.world
    assert w.week == 0 and w.year == w.start_year + 1
    assert len(reports) == 52
    assert {h["tournament"] for h in w.history} == {"cheongun", "baekrok", "mugung"}
    grades = Counter(p.grade for p in w.user_team.roster)
    assert set(grades) == {1, 2, 3}
    assert w.graduates and all(g.year == w.start_year for g in w.graduates)


def test_ratings_respect_caps():
    rng = random.Random(5)
    for _ in range(30):
        p = generate_player(rng, position="P")
        for week in range(150):
            train_week(p, Assignment("velocity" if week % 2 else "control"), rng)
            p.fatigue = 0
        assert p.velocity <= p.velocity_cap() + 1e-6
        assert p.control <= p.control_cap() + 1e-6


def test_strong_supinators_start_with_breaking_balls():
    rng = random.Random(9)
    counts = Counter()
    for _ in range(300):
        con = roll_constitution(rng)
        con.spin_tendency = -0.8
        p = generate_player(rng, position="P", con=con)
        for k in p.pitches:
            counts["sup" if k in SUPINATION_PITCHES else "pro"] += 1
    assert counts["sup"] > 8 * counts["pro"]


def test_save_load_replays_same_future(tmp_path):
    eng = Engine.new(seed=4)
    eng.run_weeks(3)
    path = tmp_path / "save.bin"
    eng.save(str(path))
    first = [g.summary() for r in eng.run_weeks(6) for g in r.games]
    again = [g.summary() for r in Engine.load(str(path)).run_weeks(6) for g in r.games]
    assert first == again


def test_scouting_hours_cost_training():
    base = Engine.new(seed=2)
    scout = copy.deepcopy(base)
    scout.set_scouting_hours(10)
    for eng in (base, scout):
        eng.set_team_plan("contact")
        eng.run_weeks(1)
    def total(e):
        return sum(p.contact for p in e.world.user_team.roster)
    assert total(scout) < total(base)


def test_serialize_hides_constitution():
    eng = Engine.new(seed=1)
    report = eng.advance_week()
    data = to_data(report)
    assert data["games"]
    p = eng.world.user_team.roster[0]
    assert "con" not in to_data(p)
    assert "con" in to_data(p, reveal_hidden=True)
    assert to_json(report)


def test_rest_week_keeps_tired_ace_off_the_mound():
    eng = Engine.new(seed=42)
    team = eng.world.user_team
    ace = team.pitchers_for(0)[0]
    ace.fatigue = 75.0
    eng.set_assignment(ace.id, Assignment("rest"))
    for _ in range(2):   # both are league weeks
        before = ace.fatigue
        game, = eng.advance_week().user_games(team.id)
        assert ace.id not in {line.player_id for line in game.pitching[team.id]}
        assert ace.fatigue <= before - 25
    eng.set_assignment(ace.id, Assignment("control"))
    game, = eng.advance_week().user_games(team.id)
    assert game.pitching[team.id][0].player_id == ace.id


def test_knockout_has_champion():
    eng = Engine.new(seed=1)
    res = run_knockout("t", eng.world.teams[:13], 0, simple_play(random.Random(1)))
    assert res.champion in eng.world.teams[:13]
    assert res.rounds_reached[res.champion.id] == 4


def test_steals_and_errors_happen(year_engine):
    _, reports = year_engine
    games = [g for r in reports for g in r.games]
    sb = sum(bl.sb for g in games for lines in g.batting.values() for bl in lines)
    errors = sum(sum(g.errors.values()) for g in games)
    assert sb > 0 and errors > 0


def test_fielding_and_speed_count_in_hitter_score():
    from hsb.batch import hitter_score, opponents
    staff = opponents(True)
    p = generate_player(random.Random(3), position="SS")
    base = hitter_score(p, staff, seed=1, n_pa=300)
    glove = copy.deepcopy(p)
    glove.fielding += 20
    fast = copy.deepcopy(p)
    fast.speed += 25
    assert hitter_score(glove, staff, seed=1, n_pa=300) > base
    assert hitter_score(fast, staff, seed=1, n_pa=300) > base
