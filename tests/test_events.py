"""Special events (hsb/events.py, text in hsb/data/events.json)."""
from __future__ import annotations

import pickle
import re

import pytest

from hsb import Engine
from hsb.bridge import Session, handle
from hsb.events import EFFECTS, TRIGGERS, SeasonEvents, character, fill, load_data
from hsb.hooks import NoEvents


def run_until(eng: Engine, pred, weeks: int = 200):
    """Advance week by week (manager never answers) until pred(report) is true."""
    for _ in range(weeks):
        r = eng.advance_week()
        if pred(r):
            return r
    raise AssertionError("condition never met")


def force_bullying(eng: Engine) -> tuple[str, str]:
    """Make the locker room bad enough for the bullying event, return (senior, junior)."""
    st = eng.hooks.events
    st.discipline = 0.0
    st.last_big = -999
    team = eng.world.user_team
    senior = min((p for p in team.roster if p.grade >= 2), key=character)
    assert character(senior) < 25, "seed has no low-character senior"
    return senior.id, min((p for p in team.roster if p.grade == 1), key=lambda p: (p.morale, p.id)).id


def bullying_decision(eng: Engine):
    force_bullying(eng)
    st = eng.hooks.events
    def hit(r):
        st.discipline = 0.0                     # keep it low while the omen plays out
        return any(e.kind == "decision" and e.data["event"] == "bullying" for e in r.events)
    r = run_until(eng, hit, 30)
    return next(e for e in r.events if e.kind == "decision" and e.data["event"] == "bullying")


def test_particles_follow_the_name():
    assert fill("{a}가 {b}를 {a}와", {"a": "김민준", "b": "박지호"}) == "김민준이 박지호를 김민준과"
    assert fill("{a}는 {b}은", {"a": "한빛고", "b": "서준"}) == "한빛고는 서준은"
    assert fill("{a}의 {missing}", {"a": "우리고"}) == "우리고의 {missing}"


def test_data_file_is_consistent():
    data = load_data()
    events = data["events"]
    real = [k for k, e in events.items() if e.get("trigger")]
    assert len(real) == 8      # the nine designed events; 선수 빼가기 is now the transfer market
    roles = {"player", "senior", "junior", "rival", "school", "reason"}

    def check_effects(effects):
        for e in effects:
            assert e["op"] in EFFECTS, e
            if e["op"] in ("risk",):
                assert e["then"] in events
            if e["op"] == "schedule":
                assert e["event"] in events
            if e["op"] == "if_undrafted":
                check_effects(e["effects"])

    for name, ev in events.items():
        if ev.get("trigger"):
            assert ev["trigger"] in TRIGGERS and ev["omen"]
            assert ev["default"] in {o["key"] for o in ev["options"]}
        texts = ev["text"] + ev.get("omen", []) + [o[k] for o in ev.get("options", [])
                                                   for k in ("label", "hint", "result")]
        for t in texts:
            assert set(re.findall(r"\{(\w+)\}", t)) <= roles, (name, t)
        check_effects(ev.get("effects", []))
        for o in ev.get("options", []):
            check_effects(o["effects"])


def test_omen_comes_before_the_event_and_default_applies():
    eng = Engine.new(seed=1)
    seen_omen: set[str] = set()
    decision = None
    for _ in range(60):
        r = eng.advance_week()
        for e in r.events:
            if e.kind == "omen":
                seen_omen.add(e.data["event"])
            if e.kind == "decision" and decision is None:
                decision = e
        if decision:
            break
    assert decision and decision.data["event"] in seen_omen
    assert decision.data["id"] in {d["id"] for d in eng.hooks.events.view(eng)["decisions"]}
    r = eng.advance_week()                                   # manager did not answer
    assert not any(d["id"] == decision.data["id"] for d in eng.hooks.events.view(eng)["decisions"])
    assert any(e.kind == "event_result" and e.data["choice"] == decision.data["default"] for e in r.events)


def test_big_events_are_spaced_out():
    eng = Engine.new(seed=2)
    weeks = [r.year * 52 + r.week for r in eng.run_weeks(104) for e in r.events
             if e.kind == "decision" and e.data["event"] in TRIGGERS]
    gap = eng.hooks.events.settings["big_event_gap_weeks"]
    assert len(weeks) >= 4
    assert all(b - a >= gap for a, b in zip(weeks, weeks[1:]))


def test_protecting_the_victim_suspends_the_senior():
    eng = Engine.new(seed=1)
    d = bullying_decision(eng)
    senior = eng.world.player(d.data["actors"]["senior"])
    eng.choose_event(d.data["id"], "protect")
    assert senior.suspended_weeks == 8 and not senior.available
    assert eng.hooks.events.draft_adjust[senior.id] < 0


def test_cover_up_comes_back_at_the_draft_and_can_cost_the_job():
    eng = Engine.new(seed=1)
    d = bullying_decision(eng)
    senior_id = d.data["actors"]["senior"]
    eng.choose_event(d.data["id"], "cover")
    st = eng.hooks.events
    risk = next(r for r in st.risks if r.then == "coverup_exposed")
    risk.chance, risk.at_draft = 0.0, 1.0                    # it comes out the moment he is picked
    picks = {senior_id: (1, 1)}
    news = st.after_draft(eng, picks)
    assert senior_id not in picks and senior_id in st.draft_blocked
    assert any(e.kind == "coverup_exposed" for e in news)
    assert st.support["school"] <= 15
    # Any later hit to the school's trust ends the job.
    EFFECTS["support"](st, eng, {"group": "school", "value": -10}, {}, eng.rng)
    assert any(e.kind == "dismissal" for e in st._check_support(eng, eng.rng)) and st.dismissed


def test_bullying_can_be_turned_off():
    eng = Engine.new(seed=1)
    eng.set_event_options(bullying=False)
    force_bullying(eng)
    for _ in range(30):
        eng.hooks.events.discipline = 0.0
        r = eng.advance_week()
        assert not any(e.data.get("event") == "bullying" for e in r.events)
    with pytest.raises(ValueError):
        eng.set_event_options(no_such_event=False)


def test_ban_keeps_the_team_out_of_nationals():
    eng = Engine.new(seed=4)
    st = eng.hooks.events
    EFFECTS["ban_nationals"](st, eng, {"weeks": 26}, {}, eng.rng)
    uid = eng.world.user_team_id
    r = run_until(eng, lambda r: r.tournament is not None and "무궁기" in r.tournament.name, 30)  # open to all
    assert uid not in r.tournament.rounds_reached
    assert any(e.kind == "banned" and e.team_id == uid for e in r.events)


def test_events_survive_a_save_without_storing_the_text(tmp_path):
    from hsb import saves
    eng = Engine.new(seed=1)
    eng.run_weeks(10)
    st = eng.hooks.events
    assert "_data" not in st.__getstate__()
    saves.save_slot(str(tmp_path), "1", eng, {})
    back, _ = saves.load_slot(str(tmp_path), "1")
    assert back.hooks.events.discipline == st.discipline and back.hooks.events.events


def test_v2_save_gets_events(tmp_path):
    from hsb import saves
    from hsb.hooks import Hooks
    old = Engine.new(seed=3, hooks=Hooks(events=NoEvents()))
    saves.save_slot(str(tmp_path), "1", old, {})
    path = next(tmp_path.glob("1*"))
    head, _, body = path.read_bytes().partition(b"\n")
    path.write_bytes(head.replace(f'"version": {saves.SAVE_VERSION}'.encode(), b'"version": 2') + b"\n" + body)
    eng, _ = saves.load_slot(str(tmp_path), "1")
    assert isinstance(eng.hooks.events, SeasonEvents)
    eng.advance_week()


def test_bridge_choose_and_config():
    s = Session("", seed=1)
    for _ in range(60):
        reply = handle(s, {"cmd": "advance"})
        if reply["decisions"]:
            break
    d = reply["decisions"][0]
    out = handle(s, {"cmd": "choose", "id": d["id"], "option": d["options"][-1]["key"]})
    assert out["news"] and not out["events"]["decisions"]
    assert handle(s, {"cmd": "event_config", "bullying": False})["options"]["bullying"] is False
    assert set(handle(s, {"cmd": "events"})["support"]) == {"school", "alumni", "parents"}


def test_bridge_notices_tell_omen_decision_and_default():
    s = Session("", seed=1)
    kinds = set()
    for _ in range(80):
        reply = handle(s, {"cmd": "advance"})
        kinds |= {n["kind"] for n in reply["notices"]}
        if reply["decisions"]:
            break
    assert {"omen", "decision"} <= kinds
    assert "discipline" in reply["club"] and "decisions" not in reply["club"]
    d = reply["decisions"][0]
    reply = handle(s, {"cmd": "advance"})        # left open: the default is taken
    res = [n for n in reply["notices"] if n["kind"] == "event_result" and n["event"] == d["event"]]
    assert res and res[0]["defaulted"] and res[0]["choice"] == d["default"] and res[0]["title"] == d["title"]
