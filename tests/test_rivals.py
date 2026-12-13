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
