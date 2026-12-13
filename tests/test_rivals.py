"""Rivals that adapt to the user's team (hsb/rivals.py)."""
from __future__ import annotations

import random

from hsb import Engine
from hsb.game import GamePlan, play_game
from hsb.rivals import MEETING_YEARS, RivalAI
from hsb.staff import auto_plan


def setup(seed: int = 3):
    eng = Engine.new(seed=seed)
    eng.run_weeks(10)
    user = eng.world.user_team
    rival = next(t for t in eng.world.teams if t.group == user.group and not t.is_user)
    return eng, user, rival


def test_rivals_who_play_you_and_share_your_group_know_you_better():
    eng, user, rival = setup()
    ai = eng.hooks.opponent_ai
    assert isinstance(ai, RivalAI)
    far = next(t for t in eng.world.teams if t.group != user.group and not t.is_user
               and abs(t.reputation - rival.reputation) < 0.1)
    assert ai.knowledge(eng, rival) > ai.knowledge(eng, far)
    before = ai.knowledge(eng, rival)
    eng.play(user, rival, 300, allow_tie=True)
    assert ai.knowledge(eng, rival) > before
    eng.world.year += MEETING_YEARS
    assert ai.knowledge(eng, rival) <= before + 1e-9   # old meetings are forgotten


def test_only_the_users_opponents_adapt():
    eng, user, rival = setup()
    calls = []
    ai = eng.hooks.opponent_ai
    real = ai.game_plan
    ai.game_plan = lambda *a: calls.append(a[1].id) or real(*a)
    other = [t for t in eng.world.teams if not t.is_user][:2]
    eng.play(other[0], other[1], 300, allow_tie=True)
    assert calls == []
    eng.play(rival, user, 301, allow_tie=True)
    assert calls == [rival.id]


def test_well_scouted_rivals_pitch_around_sluggers_and_grind_the_expected_starter():
    eng, user, rival = setup()
    ai = eng.hooks.opponent_ai
    for p in user.lineup()[:2]:
        p.power = 90
    ai.knowledge = lambda e, t: 0.0
    assert ai.game_plan(eng, rival, user, 300, True) is None
    ai.knowledge = lambda e, t: 1.0
    gp = ai.game_plan(eng, rival, user, 300, True)
    assert {p.id for p in user.lineup()[:2]} <= gp.pitch_around
    starter = RivalAI.expected_starter(user, 300, True)
    assert gp.grind == {starter.id}
    # A surprise starter is not the pitcher they prepared for.
    plan = user.staff_plan = auto_plan(user)
    surprise = next(pid for pid in plan.rotation + plan.bullpen if pid != starter.id)
    plan.next_starter = surprise
    assert ai.game_plan(eng, rival, user, 300, True).grind == {starter.id}
    assert plan.next_starter == surprise                  # predicting did not use up the surprise


def test_grinding_runs_up_the_pitch_count():
    eng, user, rival = setup()
    def pitches_per_batter(grind: bool) -> float:
        total = faced = 0
        for i in range(40):
            for p in user.roster + rival.roster:
                p.fatigue, p.rest_until_day = 0.0, 0
            starter = RivalAI.expected_starter(user, 1000, True)
            plans = {rival.id: GamePlan(grind=frozenset([starter.id]))} if grind else {}
            g = play_game(user, rival, random.Random(i), day=1000, allow_tie=True, plans=plans)
            line = g.pitching[user.id][0]
            total += line.pitches
            faced += line.outs + line.hits + line.bb
        return total / faced
    assert pitches_per_batter(True) > pitches_per_batter(False) + 0.5


def test_a_rival_goes_after_the_prospect_you_chase():
    eng, user, rival = setup()
    sc, ai = eng.hooks.scouting, eng.hooks.opponent_ai
    pr = max((p for p in sc.prospects if p.region == user.region), key=lambda p: p.player.overall())
    pr.ai_offers.clear()
    for t in eng.world.teams:
        if t.region == user.region and not t.is_user:
            t.reputation = max(t.reputation, 0.5)
    ai.knowledge = lambda e, t: 1.0
    pr.interviews, pr.offer = 0, None
    assert not [e for e in ai.on_week(eng, random.Random(0)) if e.player_id == pr.id]   # no interest yet
    pr.interviews = 1
    news = []
    rng = random.Random(1)
    for _ in range(30):
        news += ai.on_week(eng, rng)
    mine = [e for e in news if e.player_id == pr.id]
    assert len(mine) == 1 and mine[0].kind == "rival_recruit"
    offer = pr.ai_offers[mine[0].data["team"]]
    assert offer == {"playing_time": ["starter"], "hometown": ["dorm"], "coach_trust": ["coaching"],
                     "academics": ["academics"], "prestige": []}[pr.values]


# ---------------------------------------------------------------- AI school coaches
def test_every_school_has_a_coach_and_better_schools_tend_to_have_better_ones():
    eng = Engine.new(seed=3)
    ts = [t for t in eng.world.teams if not t.is_user]
    assert all(0.05 <= t.coach_teaching <= 0.95 and 0.05 <= t.coach_sense <= 0.95 for t in ts)
    top = [t.coach_teaching for t in ts if t.reputation > 0.6]
    low = [t.coach_teaching for t in ts if t.reputation < 0.2]
    assert sum(top) / len(top) > sum(low) / len(low)


def test_coach_teaching_scales_ai_training_efficiency():
    eng = Engine.new(seed=3)
    t = next(t for t in eng.world.teams if not t.is_user)
    t.coach_teaching = 0.0
    low = t.coach_efficiency
    t.coach_teaching = 1.0
    assert abs(low - 0.85) < 1e-9 and abs(t.coach_efficiency - 1.15) < 1e-9


def test_ai_coaches_turn_over_and_drift_with_the_school():
    eng = Engine.new(seed=3)
    ai = eng.hooks.opponent_ai
    ts = [t for t in eng.world.teams if not t.is_user]
    before = {t.id: (t.coach_teaching, t.coach_sense) for t in ts}
    for _ in range(5):
        eng.world.year += 1
        ai.coaches_new_year(eng)
    assert sum(before[t.id] != (t.coach_teaching, t.coach_sense) for t in ts) > len(ts) * 0.9
    assert all(0.05 <= t.coach_teaching <= 0.95 for t in ts)


def test_rival_saves_its_ace_against_weak_schools_but_not_for_peers_tournaments_or_us():
    eng, user, rival = setup()
    ai = eng.hooks.opponent_ai
    rival.coach_sense = 0.8
    rival.reputation = 0.8
    weak = next(t for t in eng.world.teams if not t.is_user and t is not rival)
    weak.reputation = 0.2
    peer = next(t for t in eng.world.teams if not t.is_user and t not in (rival, weak))
    peer.reputation = 0.75
    assert ai.coach_plan(eng, rival, weak, True)["hold_ace"]
    assert not ai.coach_plan(eng, rival, weak, False)["hold_ace"]      # tournament
    assert not ai.coach_plan(eng, rival, peer, True)["hold_ace"]
    user.reputation = 0.2
    ai.knowledge = lambda e, t: 0.1
    assert ai.coach_plan(eng, rival, user, True)["hold_ace"]           # does not know us
    ai.knowledge = lambda e, t: 0.9
    assert not ai.coach_plan(eng, rival, user, True)["hold_ace"]       # studied us: ace
    rival.coach_sense = 0.1
    ai.knowledge = lambda e, t: 0.0
    assert not ai.coach_plan(eng, rival, weak, True)["hold_ace"]       # never thinks of it


def test_hold_ace_moves_the_ace_to_the_back_of_the_rotation():
    eng, user, rival = setup()
    from hsb.staff import choose_starter
    from hsb.game import _Side
    plan = auto_plan(rival)
    ace_id = plan.rotation[0]
    for p in rival.roster:
        p.rest_until_day, p.resting, p.injury_weeks = 0, False, 0
    assert _Side(rival, 400, "normal", True, gp=GamePlan()).pitcher.id == ace_id
    assert _Side(rival, 400, "normal", True, gp=GamePlan(hold_ace=True)).pitcher.id != ace_id
    assert _Side(rival, 400, "normal", False, gp=GamePlan(hold_ace=True)).pitcher.id == ace_id
    assert rival.staff_plan is None                       # the school's own plan is untouched


def test_sharper_coach_pulls_a_tiring_pitcher_sooner_and_old_saves_migrate():
    eng, user, rival = setup()
    ai = eng.hooks.opponent_ai
    rival.coach_sense = 0.0
    low = ai.coach_plan(eng, rival, user, True)["tired_pull"]
    rival.coach_sense = 1.0
    assert ai.coach_plan(eng, rival, user, True)["tired_pull"] > low
    import pickle
    from hsb import saves
    for t in eng.world.teams:
        t.coach_teaching = t.coach_sense = 0.0
    m = saves.MIGRATIONS[7](pickle.loads(pickle.dumps(eng)))
    assert all(t.coach_teaching > 0 for t in m.world.teams)
    m.advance_week()


def test_rested_ace_is_recorded_and_rival_view_has_what_the_panel_shows():
    from hsb.bridge import box_score
    eng, user, rival = setup()
    for p in rival.roster:
        p.rest_until_day, p.resting, p.injury_weeks = 0, False, 0
    ace = rival.roster and next(p for p in rival.roster if p.id == auto_plan(rival).rotation[0])
    side = __import__("hsb.game", fromlist=["_Side"])._Side
    assert side(rival, 400, "normal", True, gp=GamePlan(hold_ace=True)).rested_ace == ace.name
    assert side(rival, 400, "normal", False, gp=GamePlan(hold_ace=True)).rested_ace is None
    assert side(rival, 400, "normal", True, gp=GamePlan()).rested_ace is None
    g = eng.play(rival, user, 401, allow_tie=True)
    assert "opp_ace_rested" in box_score(g, user.id)
    v = eng.hooks.opponent_ai.view(eng, rival)
    assert 0 <= v["teaching"] <= 100 and 0 <= v["knowledge"] <= 100 and v["ace_note"]
