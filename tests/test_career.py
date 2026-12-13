"""The manager's career (hsb/career.py): contract review, firing, moving schools."""
from __future__ import annotations

import pickle

import pytest

from hsb import Engine, origins, saves
from hsb.bridge import Session, handle
from hsb.calendar import CALENDAR
from hsb.career import RENEW_SCORE, Career

REVIEW_WEEK = next(s.week for s in CALENDAR if s.event == "contract_review")


def to_week(eng: Engine, week: int) -> list:
    events = []
    while eng.world.week != week:
        events += eng.advance_week().events
    return events


def fixed_score(eng: Engine, monkeypatch, score: int) -> None:
    real = Career.evaluate
    monkeypatch.setattr(Career, "evaluate", lambda self, e: {**real(self, e), "score": score})


def test_every_year_ends_with_a_review_whose_parts_add_up():
    eng = Engine.new(seed=2)
    eng.career.contract_years = 3
    events = to_week(eng, REVIEW_WEEK + 1)
    r = next(e for e in events if e.kind == "contract_review")
    assert r.data["score"] == sum(r.data["parts"].values())
    assert r.data["verdict"] == "continue" and eng.career.reviews[-1]["year"] == eng.world.year


def test_good_score_at_contract_end_renews(monkeypatch):
    eng = Engine.new(seed=2)
    eng.career.contract_years = 1
    fixed_score(eng, monkeypatch, 75)
    uid = eng.world.user_team_id
    events = to_week(eng, REVIEW_WEEK + 1)
    r = next(e for e in events if e.kind == "contract_review")
    assert r.data["verdict"] == "renewed" and eng.career.contract_years == 2
    assert eng.career.contract_start == eng.world.year + 1 and not eng.career.offers
    assert eng.world.user_team_id == uid


def test_low_score_at_contract_end_means_offers_and_a_move_never_game_over(monkeypatch):
    eng = Engine.new(seed=2)
    eng.career.contract_years = 1
    fixed_score(eng, monkeypatch, RENEW_SCORE - 1)
    old = eng.world.user_team
    events = to_week(eng, REVIEW_WEEK + 1)
    assert next(e for e in events if e.kind == "contract_review").data["verdict"] == "not_renewed"
    offers = eng.career.offers
    assert 2 <= len(offers) <= 3 and old.id not in {o["team_id"] for o in offers}
    news = eng.take_offer(1)
    new = eng.world.user_team
    assert new.id == offers[1]["team_id"] and news[0].kind == "career_move"
    assert [t.id for t in eng.world.teams if t.is_user] == [new.id] and not old.is_user
    assert eng.career.contract_years == offers[1]["contract_years"]
    assert eng.career.stints[0].left == "not_renewed" and eng.career.stints[-1].school_id == new.id
    assert not eng.hooks.events.dismissed and not eng.user_plan
    eng.advance_week()                                   # the new school plays on


def test_unanswered_offers_take_the_first_one_next_week(monkeypatch):
    eng = Engine.new(seed=2)
    eng.career.contract_years = 1
    fixed_score(eng, monkeypatch, 10)
    to_week(eng, REVIEW_WEEK + 1)
    first = eng.career.offers[0]["team_id"]
    r = eng.advance_week()
    assert any(e.kind == "career_move" for e in r.events) and eng.world.user_team_id == first


def test_low_support_alone_warns_but_does_not_fire_mid_season():
    eng = Engine.new(seed=1)
    st = eng.hooks.events
    for g in st.support:
        st.support[g] = 5.0
    st.last_big = 10**6                                  # no new events in the way
    r = eng.advance_week()
    assert not st.dismissed and not eng.career.offers
    assert any(e.kind == "career_warning" for e in r.events)


def test_covered_up_bullying_coming_out_can_get_the_manager_fired():
    eng = Engine.new(seed=1)
    st = eng.hooks.events
    st.support["school"] = 50.0
    senior = next(p for p in eng.world.user_team.roster if p.grade == 3)
    st.fire(eng, "coverup_exposed", {"senior": senior.id}, eng.rng)   # 45 points of the school's trust gone
    assert st.support["school"] <= 10
    assert any(e.kind == "dismissal" for e in st._check_support(eng, eng.rng))
    events = eng.career.check(eng)
    assert any(e.kind == "career_offers" for e in events)
    assert len(eng.career.offers) == 2 and eng.career.standing(eng) <= 0.3   # scandal: fewer, weaker offers
    assert eng.career.stints[-1].left == "fired" and eng.career.fired_for


def test_retiring_is_only_the_users_choice_and_ends_the_game():
    eng = Engine.new(seed=1)
    eng.retire()
    assert eng.career.retired and eng.career.stints[-1].left == "retired"
    with pytest.raises(RuntimeError):
        eng.advance_week()


def test_first_contract_length_comes_from_the_offer():
    mgr = origins.make_manager("", "pro", {"coaching": 2, "scouting": 1, "network": 2})
    for o in origins.offers(3, mgr):
        e = origins.new_engine(3, mgr, o["id"])
        assert e.career.contract_years == o["contract_years"] == origins.SITUATIONS[o["situation"]]["contract_years"]


def test_bridge_career_screen_and_choosing_an_offer(tmp_path, monkeypatch):
    s = Session(str(tmp_path), seed=2)
    eng = s.engine
    eng.career.contract_years = 1
    fixed_score(eng, monkeypatch, 10)
    while eng.world.week != REVIEW_WEEK:
        handle(s, {"cmd": "advance"})
    r = handle(s, {"cmd": "advance"})
    assert {n["kind"] for n in r["career_news"]} >= {"contract_review", "career_offers"}
    assert r["state"]["career"]["offers"]
    reply = handle(s, {"cmd": "career_choose", "offer": 0})
    assert reply["career_news"][0]["kind"] == "career_move"
    assert reply["state"]["school"] == r["state"]["career"]["offers"][0]["school"]
    assert handle(s, {"cmd": "career"})["offers"] == []


def test_v5_saves_get_a_career(tmp_path):
    eng = Engine.new(seed=1)
    del eng.career
    migrated = saves.MIGRATIONS[5](pickle.loads(pickle.dumps(eng)))
    assert isinstance(migrated.career, Career) and migrated.career.stints[0].school_id == eng.world.user_team_id
