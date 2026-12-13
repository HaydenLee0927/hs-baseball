"""The head coach (hsb/coaches.py): hiring against the budget, auto training,
growth over the years, and games he runs while the manager is away."""
from __future__ import annotations

import pickle

import pytest

from hsb import Engine, saves
from hsb.bridge import Session, handle
from hsb.career import move_to
from hsb.coaches import Coach, CoachingStaff, budget, market_salary
from hsb.game import GameObserver
from hsb.hooks import ScoutingReportAI
from hsb.rivals import RivalAI
from hsb.training import Assignment


def test_budget_grows_with_reputation_and_pays_for_a_coach():
    eng = Engine.new(seed=3)
    teams = sorted(eng.world.teams, key=lambda t: t.reputation)
    weak, strong = budget(eng, teams[0]), budget(eng, teams[-1])
    assert 2000 < weak["available"] < strong["available"]
    assert weak["income"] - weak["costs"] == weak["available"]
    assert eng.coaching.head.salary <= budget(eng)["available"]


def test_hiring_needs_the_budget_and_sets_auto_training():
    eng = Engine.new(seed=3)
    avail = budget(eng)["available"]
    cheap, dear = eng.coaching.candidates[0], eng.coaching.candidates[1]
    cheap.salary, dear.salary = avail, avail + 100
    with pytest.raises(ValueError):
        eng.hire_coach(dear.id)
    news = eng.hire_coach(cheap.id)
    assert eng.coaching.head is cheap and cheap not in eng.coaching.candidates
    assert news[0].kind == "coach_hired"
    pol = eng.world.user_team.policy
    assert pol.philosophy == cheap.philosophy and pol.LAG_WEEKS == cheap.lag_weeks


def test_better_teaching_trains_auto_players_more_but_not_planned_ones():
    def run(teaching: float, planned: bool) -> float:
        eng = Engine.new(seed=4)
        eng.coaching.head.teaching = teaching          # 0.4 and 0.65: same reaction lag
        team = eng.world.user_team
        if planned:
            for p in team.roster:
                eng.set_assignment(p.id, Assignment("rest" if p.fatigue > 60 else "contact"))
        eng.run_weeks(3)
        return sum(p.contact + p.control + p.stuff + p.velocity for p in team.roster)
    assert run(0.65, planned=False) > run(0.4, planned=False)
    assert run(0.65, planned=True) == run(0.4, planned=True)


def test_coaches_grow_ask_for_raises_and_leave_when_the_club_cannot_pay():
    eng = Engine.new(seed=5)
    st = eng.coaching
    c = st.head
    c.age, c.potential, c.teaching = 30, 1.0, 0.3
    news = st.new_year(eng)
    assert c.teaching > 0.3 and any(e.kind == "coach_growth" for e in news)
    if any(e.kind == "coach_raise" for e in news):
        assert c.salary == market_salary(c)
    # A coach who now asks more than the club has goes elsewhere; someone cheaper comes in.
    c.salary, c.teaching, c.game_sense = 100, 0.95, 0.95
    eng.world.user_team.reputation = 0.02
    news = st.new_year(eng)
    assert st.head is not c and any(e.kind == "coach_left" for e in news)
    assert any(e.kind == "coach_hired" for e in news)
    st.head.age = 65
    news = st.new_year(eng)
    assert any("은퇴" in e.text for e in news) and st.head is not None


def test_a_graduate_comes_back_as_a_candidate():
    eng = Engine.new(seed=6)
    w = eng.world
    while not any(g.school_id == w.user_team_id for g in w.graduates):
        eng.advance_week()
    grad = next(g for g in w.graduates if g.school_id == w.user_team_id)
    grad.year = w.year - 10
    st = eng.coaching
    st.rng.random = lambda: 0.0                        # he applies this year
    news = st.refresh(eng)
    first = st.candidates[0]
    assert first.alumni_of == grad.player_id and first.name == grad.name
    assert news and news[0].kind == "coach_alumni"
    st.refresh(eng)                                    # one offer per graduate, ever
    assert grad.player_id not in {c.alumni_of for c in st.candidates}


def test_a_new_school_has_its_own_head_coach():
    eng = Engine.new(seed=7)
    old = eng.coaching.head
    other = next(t for t in eng.world.teams if not t.is_user)
    move_to(eng, other.id)
    assert eng.coaching.head is not old
    assert eng.coaching.head.salary <= budget(eng)["available"]


class Spy(GameObserver):
    def __init__(self):
        self.events, self.asked = [], 0

    def event(self, e):
        self.events.append(e)

    def decide(self, sit):
        self.asked += 1
        return None


def test_away_manager_head_coach_runs_the_game_and_the_screen_only_watches():
    eng = Engine.new(seed=8)
    user = eng.world.user_team
    opp = next(t for t in eng.world.teams if t.group == user.group and not t.is_user)
    spy = Spy()
    eng.game_observer = spy
    eng.play(user, opp, 100, allow_tie=True)
    assert spy.asked > 0                               # manager present: the screen may decide
    spy2 = Spy()
    eng.game_observer = spy2
    eng.hooks.scouting.away = True
    eng.play(user, opp, 200, allow_tie=True)
    assert spy2.asked == 0 and spy2.events             # away: watched, never asked
    assert eng.coaching.away_games == 1
    eng.game_observer = None
    with pytest.raises(ValueError):
        eng.set_away_guideline("always")
    eng.set_away_guideline("less")
    assert eng.coaching.small_ball == "less"


def test_poor_game_sense_notices_a_tiring_pitcher_later():
    lo = Coach("a", "a", 40, "control", 0.5, 0.1, 0.5, "hs")
    hi = Coach("b", "b", 40, "control", 0.5, 0.9, 0.5, "hs")
    assert lo.tired_pull < hi.tired_pull <= 0.75


def test_bridge_coach_screen_and_commands(tmp_path):
    s = Session(str(tmp_path))
    handle(s, {"cmd": "new", "seed": 3})
    v = handle(s, {"cmd": "coaches"})["coaches"]
    assert v["head"]["name"] and len(v["candidates"]) >= 4 and v["budget"]["available"] > 0
    pick = next(c for c in v["candidates"] if c["affordable"])
    r = handle(s, {"cmd": "hire_coach", "coach_id": pick["id"]})
    assert r["coaches"]["head"]["id"] == pick["id"] and r["news"]
    r = handle(s, {"cmd": "away_guideline", "small_ball": "more"})
    assert r["coaches"]["small_ball"] == "more"


def test_v6_saves_get_a_head_coach_and_rivals():
    eng = Engine.new(seed=1)
    del eng.coaching
    eng.hooks.opponent_ai = ScoutingReportAI()
    migrated = saves.MIGRATIONS[6](pickle.loads(pickle.dumps(eng)))
    assert isinstance(migrated.coaching, CoachingStaff) and migrated.coaching.head is not None
    assert isinstance(migrated.hooks.opponent_ai, RivalAI)
    migrated.advance_week()


def test_head_coach_adds_free_weekly_hours():
    eng = Engine.new(seed=3)
    head = eng.coaching.head
    head.teaching = 1.0
    assert head.extra_hours == 3 and eng.coach_hours() == 13
    eng.set_scouting_hours(13)                       # over the old 10h cap
    assert eng.training_factor(eng.world.user_team) < eng.spec.training_days
    eng.set_scouting_hours(3)                        # the extra hours cost no practice
    assert eng.training_factor(eng.world.user_team) == eng.spec.training_days
    head.teaching = 0.0
    assert eng.coach_hours() == 10
    with pytest.raises(ValueError):
        eng.set_scouting_hours(11)
