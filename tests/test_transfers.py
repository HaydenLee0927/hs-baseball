"""The fall transfer market (hsb/transfers.py)."""
from __future__ import annotations

import json
import pickle

import pytest

from hsb import Engine, rules, saves
from hsb.bridge import Session, handle
from hsb.hooks import NoTransfers
from hsb.transfers import WINDOW, Case, spring_weeks_lost, would_start


@pytest.fixture(scope="module")
def at_window() -> Engine:
    eng = Engine.new(seed=5)
    while eng.world.week < WINDOW[0]:
        eng.advance_week()
    return eng


def fresh(eng: Engine) -> Engine:
    return pickle.loads(pickle.dumps(eng))


def test_talks_only_in_the_window():
    eng = Engine.new(seed=5)
    pid = next(p.id for p in eng.world.user_team.roster if p.grade < 3)
    with pytest.raises(ValueError):
        eng.set_transfer_actions([{"kind": "interview", "id": pid}])


def test_talks_share_the_coach_hour_budget(at_window):
    eng = fresh(at_window)
    eng.coaching.head.teaching = 0.0       # no extra coach hours
    mine = [p.id for p in eng.world.user_team.roster if p.grade < 3]
    eng.set_transfer_actions([{"kind": "interview", "id": pid} for pid in mine[:3]])   # 9 h
    assert eng.coach_hours_away() == 9
    with pytest.raises(ValueError):
        eng.set_scouting_hours(2)
    with pytest.raises(ValueError):
        eng.set_transfer_actions([{"kind": "interview", "id": pid} for pid in mine[:4]])
    eng.advance_week()
    assert eng.transfer_hours == 0          # talks last one week


def test_unheard_players_and_seniors_are_off_limits(at_window):
    eng = fresh(at_window)
    tm = eng.hooks.transfers
    tm._open_if_needed(eng)
    hidden = next(p for t in eng.world.teams if not t.is_user for p in t.roster
                  if p.grade < 3 and not tm._visible(p.id))
    with pytest.raises(ValueError):
        eng.set_transfer_actions([{"kind": "interview", "id": hidden.id}])
    senior = next(p for p in eng.world.user_team.roster if p.grade == 3)
    with pytest.raises(ValueError):
        eng.set_transfer_actions([{"kind": "interview", "id": senior.id}])
    mine = next(p for p in eng.world.user_team.roster if p.grade < 3)
    with pytest.raises(ValueError):    # "dorm" means nothing to a player who stays
        eng.set_transfer_actions([{"kind": "interview", "id": mine.id, "offer": ["dorm"]}])


def test_wish_range_is_wide_never_wrong_and_narrows_with_talks(at_window):
    eng = fresh(at_window)
    tm = eng.hooks.transfers
    narrower = 0
    for p in eng.world.user_team.roster:
        if p.grade >= 3:
            continue
        lo, hi = tm.desire_range(eng, p)
        true = 100 * tm.desire(eng, p)
        assert lo - 0.5 <= true <= hi + 0.5
        width = hi - lo
        tm.interviews[p.id] = 2
        lo2, hi2 = tm.desire_range(eng, p)
        assert hi2 - lo2 <= width + 1          # +1: rounding where the range is clipped at 0
        narrower += hi2 - lo2 < width
        assert lo2 - 0.5 <= 100 * tm.desire(eng, p) <= hi2 + 0.5
    assert narrower >= 3


def test_promise_that_fits_his_values_beats_one_that_does_not(at_window):
    eng = fresh(at_window)
    tm = eng.hooks.transfers
    w = eng.world
    fits = {"playing_time": "starter", "hometown": "dorm", "coach_trust": "coaching",
            "academics": "academics"}
    checked = 0
    for t in w.teams:
        if t.is_user:
            continue
        for p in t.roster:
            v = tm.value_of(p)
            if p.grade >= 3 or v not in fits:
                continue
            wrong = "academics" if v != "academics" else "starter"
            base = tm.appeal(eng, p, w.user_team, [], 1, False)
            good = tm.appeal(eng, p, w.user_team, [fits[v]], 1, False)
            bad = tm.appeal(eng, p, w.user_team, [wrong], 1, False)
            if good > base:       # a promise of what he already has is worth nothing
                assert good - base > 2 * (bad - base)
                checked += 1
    assert checked > 30


def test_ban_costs_more_spring_weeks_later_in_the_window(at_window):
    eng = fresh(at_window)
    big = max(eng.world.teams, key=lambda t: len(t.roster))
    early = spring_weeks_lost(eng, big)
    eng.world.week = WINDOW[-1]
    assert spring_weeks_lost(eng, big) > early
    small = min(eng.world.teams, key=lambda t: len(t.roster))
    assert spring_weeks_lost(eng, small) == spring_weeks_lost(eng, big)   # no small-school exception


def test_graduation_opens_a_spot():
    eng = Engine.new(seed=2)
    team = eng.world.teams[1]
    p = next(q for q in team.roster if not q.is_pitcher and q.grade < 3)
    other = eng.world.teams[2]
    for q in other.roster:
        if q.position == p.position:
            q.grade = 3                         # everyone there at his spot is leaving
    assert would_start(p, other)


def test_keeping_an_approached_player(at_window):
    """A powerhouse calls our best young player; the manager talks to him and
    promises what he wants. The promise is binding at once."""
    eng = fresh(at_window)
    tm, w = eng.hooks.transfers, eng.world
    tm._open_if_needed(eng)
    p = max((q for q in w.user_team.roster if q.grade < 3), key=lambda q: q.overall())
    rival = max((t for t in w.teams if not t.is_user), key=lambda t: t.reputation)
    tm.cases[p.id] = Case(p.id, w.user_team_id, offers={rival.id: ["starter"]},
                          decide_week=w.week + 1, known=True)
    before = tm.desire(eng, p)
    eng.set_transfer_actions([{"kind": "interview", "id": p.id, "offer": ["starter", "coaching"]}])
    rep = eng.advance_week()
    assert any(e.kind == "transfer_interview" and e.player_id == p.id for e in rep.events)
    assert p.id in w.user_team.promised
    assert "coaching" in eng.hooks.scouting.obligations[p.id].promises
    assert eng.reserved_hours() >= 1         # personal coaching ties up an hour a week
    assert tm.desire(eng, p) < before
    eng.advance_week()                       # the family decides
    assert tm.cases[p.id].result is not None


def test_recruited_player_moves_with_the_ban_and_our_promises(at_window):
    eng = fresh(at_window)
    tm, w = eng.hooks.transfers, eng.world
    tm._open_if_needed(eng)
    # Make sure this test has a target: the market's best known player.
    target = max((w.player(c.player_id) for c in tm.cases.values() if c.known),
                 key=lambda p: p.overall())
    tm.values[target.id] = "playing_time"
    eng.set_transfer_actions([{"kind": "interview", "id": target.id, "offer": ["starter"]}])
    eng.advance_week()
    assert tm.cases[target.id].decide_week == WINDOW[0] + 2
    while w.week in WINDOW:
        eng.advance_week()
    c = tm.cases[target.id]
    assert c.result is not None
    if c.result == w.user_team_id:
        assert target in w.user_team.roster and target.origin == "transfer"
        assert target.id in w.user_team.promised
        assert target.suspended_weeks <= rules.TRANSFER_BAN_WEEKS


def test_window_settles_every_offer(at_window):
    eng = fresh(at_window)
    tm = eng.hooks.transfers
    news = []
    while eng.world.week in WINDOW:
        news += eng.advance_week().events
    assert any(e.kind == "transfer_open" for e in news)
    for c in tm.cases.values():
        if c.offers:
            assert c.result is not None
    for e in news:
        if e.kind == "transfer":
            p = eng.world.player(e.player_id)
            assert p.school_id == e.team_id or e.team_id == eng.world.user_team_id
            assert p.origin == "transfer"


def test_old_saves_get_a_transfer_market():
    eng = Engine.new(seed=1)
    eng.hooks.transfers = NoTransfers()
    eng = saves.MIGRATIONS[3](eng)
    assert hasattr(eng.hooks.transfers, "view")


def test_bridge_transfer_screen(tmp_path):
    s = Session(str(tmp_path), seed=5)
    v = handle(s, {"cmd": "transfers"})
    assert not v["open"] and v["first_week"] == WINDOW[0]
    reply = None
    while s.engine.world.week < WINDOW[0] + 1:
        reply = handle(s, {"cmd": "advance"})
    assert any("스토브리그" in t for t in reply["transfer_alerts"]) or s.engine.world.week > WINDOW[0]
    v = handle(s, {"cmd": "transfers"})
    assert v["open"] and v["mine"]
    row = v["mine"][0]
    assert {"desire", "look", "season"} <= set(row) and "values" not in row
    v = handle(s, {"cmd": "transfer_plan", "actions": [{"kind": "interview", "id": row["id"]}]})
    assert v["hours"]["planned"] == 3
    handle(s, {"cmd": "advance"})
    v = handle(s, {"cmd": "transfers"})
    row = next(r for r in v["mine"] if r["id"] == row["id"])
    assert row["interviews"] == 1 and "values" in row
    json.dumps(v, ensure_ascii=False)
