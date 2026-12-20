"""Run with: python -m pytest   (or: python -m pytest -q tests/test_engine.py)"""
from __future__ import annotations

import copy
import random
from collections import Counter

import pytest

from hsb import Assignment, Engine
from hsb import rules
from hsb.calendar import TOURNAMENTS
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
    assert rules.required_rest_days(45) == 0
    assert rules.required_rest_days(46) == 1
    assert rules.required_rest_days(60) == 1
    assert rules.required_rest_days(61) == 2
    assert rules.required_rest_days(76) == 3
    assert rules.required_rest_days(90) == 3
    assert rules.required_rest_days(91) == 4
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
    assert {h["tournament"] for h in w.history} == set(TOURNAMENTS)
    grades = Counter(p.grade for p in w.user_team.roster)
    assert set(grades) == {1, 2, 3}
    assert w.graduates and all(g.year == w.start_year for g in w.graduates)


def test_recruit_week_tells_the_user_how_many_freshmen(year_engine):
    eng, reports = year_engine
    commit = next(r for r in reports if r.label == "신입생 입학 확정")
    news = [e for e in commit.events if e.kind == "recruit" and e.team_id == eng.world.user_team_id]
    freshmen = sum(p.grade == 1 for p in eng.world.user_team.roster)
    assert len(news) == 1 and news[0].text.startswith(f"신입생 {freshmen}명")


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
    eng.advance_week()                   # week 0 is preseason training
    report = eng.advance_week()
    data = to_data(report)
    assert data["games"]
    p = eng.world.user_team.roster[0]
    assert "con" not in to_data(p)
    assert "con" in to_data(p, reveal_hidden=True)
    assert to_json(report)


def _next_user_game(eng, team):
    """Advance until the user's school plays (league rounds have byes)."""
    while True:
        games = eng.advance_week().user_games(team.id)
        if games:
            return games[0]


def test_rest_week_keeps_tired_ace_off_the_mound():
    eng = Engine.new(seed=42)
    team = eng.world.user_team
    ace = team.pitchers_for(0)[0]
    eng.advance_week()                   # preseason week
    ace.fatigue = 75.0
    eng.set_assignment(ace.id, Assignment("rest"))
    for _ in range(2):
        before = ace.fatigue
        game = _next_user_game(eng, team)
        assert ace.id not in {line.player_id for line in game.pitching[team.id]}
        assert ace.fatigue <= max(0.0, before - 25)
    eng.set_assignment(ace.id, Assignment("control"))
    ace.fatigue = 0.0
    game = _next_user_game(eng, team)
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


def test_user_pitching_plan_is_followed():
    from hsb.staff import PitchingPlan
    eng = Engine.new(seed=5)
    team = eng.world.user_team
    arms = [p for p in team.roster if p.is_pitcher]
    worst = min(arms, key=lambda p: p.pitching_rating())
    others = [p.id for p in arms if p is not worst]
    eng.set_pitching_plan(PitchingPlan(roles={worst.id: "starter"}, rotation=[worst.id],
                                       bullpen=others, pitch_targets={worst.id: 40}))
    game = _next_user_game(eng, team)
    lines = game.pitching[team.id]
    assert lines[0].player_id == worst.id
    assert lines[0].pitches < 40 + 9          # pulled near his target
    assert len(lines) > 1


def test_next_starter_override_and_ace_guideline():
    eng = Engine.new(seed=6)
    team = eng.world.user_team
    arms = sorted((p for p in team.roster if p.is_pitcher), key=lambda p: -p.pitching_rating())
    eng.set_next_starter(arms[-1].id)
    game = _next_user_game(eng, team)
    assert game.pitching[team.id][0].player_id == arms[-1].id
    team.staff_plan.ace_in_league = False
    game = _next_user_game(eng, team)
    assert game.pitching[team.id][0].player_id != team.staff_plan.rotation[0]


def test_bullpen_warmup_adds_fatigue():
    from hsb.game import play_game
    from hsb.staff import WARMUP_FATIGUE, PitchingPlan
    eng = Engine.new(seed=8)
    a, b = eng.world.teams[0], eng.world.teams[1]
    arms = sorted((p for p in a.roster if p.is_pitcher), key=lambda p: -p.pitching_rating())
    a.staff_plan = PitchingPlan(rotation=[arms[0].id], bullpen=[p.id for p in arms[1:]],
                                pitch_targets={arms[0].id: 105}, hook_runs=99)
    for p in a.roster:
        p.fatigue = 0.0
    game = play_game(a, b, random.Random(3), day=0)
    pitched = {l.player_id for l in game.pitching[a.id]}
    idle = [p for p in a.roster if p.id in a.staff_plan.bullpen and p.id not in pitched]
    warmed = [p for p in idle if p.fatigue == WARMUP_FATIGUE]
    assert warmed and len(warmed) <= 3


def test_overuse_wears_arm_and_can_cut_velocity_cap():
    from hsb.game import play_game
    eng = Engine.new(seed=9)
    a, b = eng.world.teams[0], eng.world.teams[1]
    rng = random.Random(1)
    ace = max((p for p in a.roster if p.is_pitcher), key=lambda p: p.pitching_rating())
    cap0 = ace.velocity_cap()
    for day in range(0, 600, 6):          # start him every time the rules allow
        ace.fatigue, ace.injury_weeks = 90.0, 0
        a.staff_plan = None
        play_game(a, b, rng, day=day)
    assert ace.arm_health < 100
    assert ace.velo_cap_loss > 0 and ace.velocity_cap() < cap0


def test_auto_advance_stops_before_events():
    from hsb.calendar import CALENDAR
    eng = Engine.new(seed=2)
    eng.run_weeks(23)                     # past the last summer tournament
    reports = eng.auto_advance()
    assert reports
    assert all(CALENDAR[r.week].event is None for r in reports)
    assert CALENDAR[eng.world.week].event is not None or reports[-1].events


def test_arm_slots_split_and_side_arms_have_bigger_platoon():
    from hsb.atbat import PAContext, outcome_weights
    rng = random.Random(4)
    slots = Counter(generate_player(rng, position="P").arm_slot for _ in range(2000))
    assert slots["three_quarter"] > slots["over"] > slots["side"] > slots["under"] > 0
    forms = Counter((p.throws, p.arm_slot) for p in (generate_player(rng, position="P") for _ in range(5000)))
    assert 0.2 < sum(v for (h, _), v in forms.items() if h == "L") / 5000 < 0.3
    assert forms[("L", "under")] < 10 < forms[("R", "under")]   # lefty submariners: almost never
    fielders = [generate_player(rng, position=pos) for pos in ("C", "1B", "2B", "3B", "SS") for _ in range(400)]
    assert all(p.throws == "R" for p in fielders)               # no lefty catchers or infielders
    lefties = [p for p in (generate_player(rng) for _ in range(5000)) if p.throws == "L"]
    assert sum(p.bats == "R" for p in lefties) < 5               # 좌투우타: all but never
    p = generate_player(random.Random(1), position="P")
    same, other = generate_player(random.Random(2), position="CF"), generate_player(random.Random(3), position="CF")
    same.bats, other.bats = p.throws, "L" if p.throws == "R" else "R"
    def gap(slot):
        p.arm_slot = slot
        return outcome_weights(p, same, PAContext())["K"] - outcome_weights(p, other, PAContext())["K"]
    assert gap("side") > gap("over")


def test_auto_coach_only_uses_scouted_traits_and_never_overworks():
    from hsb.policies import AVERAGE_TRAITS, AutoCoach
    coach = AutoCoach("velocity")
    p = generate_player(random.Random(11), position="P")
    p.con.command_talent = 0.95
    assert coach.believed(p).con.command_talent == AVERAGE_TRAITS["command_talent"]
    p.known_traits.add("command_talent")
    assert coach.believed(p).con.command_talent == 0.95
    p.fatigue = 90.0
    assert coach.choose(p, 0).focus == "rest"            # safety: no overuse
    q = generate_player(random.Random(12), position="P")
    q.fatigue = 0.0
    coach.choose(q, 0)
    q.fatigue = 70.0
    assert coach.choose(q, 1).focus != "rest"            # notices fatigue a couple of weeks late
    assert all(coach.choose(q, w).intensity != "hard" for w in range(2, 6))


def test_auto_training_toggle_per_player():
    eng = Engine.new(seed=3)
    team = eng.world.user_team
    p = team.roster[0]
    eng.set_team_plan("rest")
    assert eng._assignment(team, p).focus == "rest"
    eng.set_auto(p.id)
    assert eng._assignment(team, p) == team.policy.choose(p, eng.world.week)
    eng.set_assignment(p.id, Assignment("speed"))
    assert eng._assignment(team, p).focus == "speed"
    eng.set_coach_philosophy("strength")
    assert team.policy.philosophy == "strength"


def test_observation_reveals_traits_and_costs_training():
    eng = Engine.new(seed=10)
    eng.coaching.head.teaching = 0.0       # no extra coach hours
    p = eng.world.user_team.roster[0]
    eng.set_observation(p.id, 6)
    with pytest.raises(ValueError):
        eng.set_scouting_hours(5)          # 6 + 5 is over the 10-hour budget
    assert eng.training_factor(eng.world.user_team) < eng.spec.training_days
    events = [e for r in eng.run_weeks(3) for e in r.events if e.kind == "trait_revealed"]
    assert len(p.known_traits) == 3 and len(events) == 3


def test_national_draft_board():
    """110 picks like the 2027 KBO draft: mostly high-schoolers, some college
    players and returnees."""
    from collections import Counter
    from hsb.draft import PICKS, CollegePlayer, go_to_college, run_draft
    eng = Engine.new(seed=4)
    w = eng.world
    seniors = [p for t in w.teams for p in t.roster if p.grade == 3]
    back = CollegePlayer("alum", "김대졸", "우리고", "P", "가온대", 200.0, w.year, False)
    picks, board = run_draft(seniors, random.Random(1), school_of=lambda p: w.team(p.school_id).name,
                             n_schools=len(w.teams), college=[back], year=w.year)
    assert len(board) == PICKS == 110
    kinds = Counter(x["kind"] for x in board)
    assert 70 <= kinds["hs"] <= 100 and kinds["college"] + kinds["early"] >= 5
    assert board[0]["player_id"] == "alum" and picks["alum"] == (1, 1)
    ours = {p.id for p in seniors}
    assert set(picks) - {"alum"} <= ours
    assert 70 <= len(picks) <= 101                # the world is the whole country (102 schools), + alum
    assert sum(x["position"] == "P" for x in board) >= 40
    gone = go_to_college(seniors, picks, w.year, random.Random(2))
    assert gone and all(c.draft_year in (w.year + 2, w.year + 4) for c in gone)
    assert not {c.player_id for c in gone} & set(picks)


def _grad(year: int, i: int = 0):
    from hsb.world import GraduateRecord
    con = roll_constitution(random.Random(i))
    return GraduateRecord(f"g{i}", "김선배", "s1", year, "P", 50.0, f"f{i}", con)


def test_sons_come_only_in_a_window():
    """Each graduate gets a few years' chances at a son, not one every year forever."""
    from hsb.hooks import AlumniReturn
    src, rng = AlumniReturn(sibling_chance=0.0), random.Random(3)
    eng = Engine.new(seed=1)
    eng.world.graduates = [_grad(2000, i) for i in range(2000)]
    sons = sum(len(src.recruits(eng, y, rng)) for y in range(2001, 2060))
    assert 0.12 < sons / 2000 < 0.25          # about 1 - 0.96**5 = 18%


def test_pro_careers_end():
    from hsb.hooks import SimpleProCareer
    pro, rng, g = SimpleProCareer(), random.Random(1), _grad(2000)
    g.draft_round = 1
    while not pro.retired(g):
        g.pro_seasons.append(pro.season_line(g, rng))
    assert 1 <= len(g.pro_seasons) <= SimpleProCareer.MAX_SEASONS
    g.pro_seasons = [{"level": "1군"}, {"level": "2군"}, {"level": "2군"}, {"level": "2군"}]
    assert pro.retired(g)


def test_old_graduates_are_forgotten_without_changing_anything():
    """Past the son window, other schools' undrafted graduates are dropped:
    the alumni draws for the next class come out exactly the same."""
    from hsb.hooks import AlumniReturn
    eng = Engine.new(seed=1)
    w = eng.world
    other = next(t.id for t in w.teams if t.id != w.user_team_id)
    grads = []
    for i, year in enumerate(range(w.year - 35, w.year + 1)):
        for j in range(30):
            g = _grad(year, i * 100 + j)
            g.school_id = other
            grads.append(g)
    old = [g for g in grads if g.year == w.year - 35]
    old[0].school_id, old[1].draft_round, old[2].legend_id = w.user_team_id, 3, "L001"
    w.graduates = list(grads)
    src = next(r for r in eng.hooks.recruits if isinstance(r, AlumniReturn))
    before = copy.deepcopy(eng)
    eng._forget_old_graduates()
    kept = {g.player_id for g in w.graduates}
    assert {g.player_id for g in old[:3]} <= kept and len(w.graduates) < len(grads)
    assert min(g.year for g in w.graduates if g.school_id == other and g.draft_round is None
               and g.legend_id is None) == w.year + 1 - 29
    picks = lambda e: [(t, p.name, p.family_id) for t, p in src.recruits(e, e.world.year + 1, random.Random(5))]
    src_before = next(r for r in before.hooks.recruits if isinstance(r, AlumniReturn))
    assert [(t, p.name, p.family_id) for t, p in src_before.recruits(before, w.year + 1, random.Random(5))] == picks(eng)


def test_reputation_spread_holds():
    """Reputation follows national rank, so the country does not sink year after year."""
    import statistics as st
    from hsb.world import reputation_at
    assert reputation_at(0.0) < reputation_at(0.5) < reputation_at(1.0)
    eng = Engine.new(seed=2)
    before = st.median(t.reputation for t in eng.world.teams)
    for _ in range(3):
        eng.run_year()
    assert abs(st.median(t.reputation for t in eng.world.teams) - before) < 0.03   # was -0.05


def test_auto_training_can_be_turned_back_on_and_off_keeps_the_drill():
    eng = Engine.new(seed=3)
    team = eng.world.user_team
    p = team.roster[0]
    assert eng.is_auto(p.id)                          # new teams start on auto
    auto_drill = eng._assignment(team, p)
    eng.set_auto(p.id, False)
    assert not eng.is_auto(p.id)
    assert eng._assignment(team, p) == auto_drill     # off keeps this week's menu
    eng.set_assignment(p.id, Assignment("rest"))
    eng.set_auto(p.id, True)                          # back on after a manual pick
    assert eng.is_auto(p.id) and p.id not in eng.user_plan
    eng.set_all_auto(False)
    assert not any(eng.is_auto(q.id) for q in team.roster)
    eng.set_all_auto(True)
    assert all(eng.is_auto(q.id) for q in team.roster)
