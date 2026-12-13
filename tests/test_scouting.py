import random
from collections import Counter

import pytest

from hsb.engine import Engine
from hsb.scouting import CONFIRM_LOOKS, COMMIT_WEEK, PROMISES


def _engine(seed=1):
    return Engine.new(seed=seed)


def _advance_to(eng, week):
    while eng.world.week != week:
        eng.advance_week()


def test_about_three_legends_per_class_one_elite():
    for seed in (1, 2, 3):
        sc = _engine(seed).hooks.scouting
        per_class = Counter(sc.arrival.values())
        elites = Counter(sc.arrival[s.legend_id] for s in sc.seeds if s.elite)
        assert set(per_class.values()) == {3}
        assert set(elites.values()) == {1}


def test_legend_placement_ignores_engine_luck():
    a, b = _engine(4), _engine(4)
    b.rng = random.Random(999)          # a reload that draws new luck
    for _ in range(10):
        a.advance_week()
        b.advance_week()
    sa, sb = a.hooks.scouting, b.hooks.scouting
    assert sa.legend_school == sb.legend_school and sa.arrival == sb.arrival
    assert [p.player.name for p in sa.prospects] == [p.player.name for p in sb.prospects]


def test_scout_actions_cost_shared_hours_and_last_one_week():
    eng = _engine()
    sc = eng.hooks.scouting
    school = sc.schools[0].id
    with pytest.raises(ValueError):           # 6 x 2h is over the 10-hour week
        eng.set_scout_actions([{"kind": "school", "id": school}] * 6)
    tour = next(t for t in sc.tournaments if t.week > 0)
    with pytest.raises(ValueError):           # tournament is not this week
        eng.set_scout_actions([{"kind": "tournament", "id": tour.id}])
    eng.set_scout_actions([{"kind": "school", "id": school}, {"kind": "network"}])
    assert eng.coach_hours_away() == 3
    eng.advance_week()
    assert eng.coach_hours_away() == 0 and sc.actions == []


def test_rumor_clue_observation_confirmation():
    eng = _engine(2)
    sc = eng.hooks.scouting
    legend = next(p for p in sc.prospects if p.legend_id)
    # Nobody sees a legend at the start, and the UI does not mark him.
    assert legend.stage == "unknown"
    assert legend.id not in {d["id"] for d in sc.view(eng)["prospects"]}
    legend.stage = "rumor"
    t = next(t for t in sc.tournaments if t.region == legend.region)
    _advance_to(eng, t.week)
    eng.set_scout_actions([{"kind": "tournament", "id": t.id}])
    eng.advance_week()
    assert legend.stage in ("clue", "observed", "confirmed")
    assert legend.school_id in legend.candidates
    while legend.stage != "confirmed":
        eng.set_scout_actions([{"kind": "school", "id": legend.school_id}])
        eng.advance_week()
    assert legend.looks >= CONFIRM_LOOKS
    view = next(d for d in sc.view(eng)["prospects"] if d["id"] == legend.id)
    assert view["name"] == legend.player.name and "values" not in view
    lo, hi = view["report"]["caps"]["control" if legend.player.is_pitcher else "eye"]
    assert {lo, hi} <= set("SABCDEFG")      # letters, never an exact number
    eng.set_scout_actions([{"kind": "interview", "id": legend.id, "offer": ["starter"]}])
    eng.advance_week()
    view = next(d for d in sc.view(eng)["prospects"] if d["id"] == legend.id)
    assert view["values"] and legend.offer == ["starter"]


def test_interview_needs_confirmation_and_at_most_two_promises():
    eng = _engine()
    sc = eng.hooks.scouting
    pr = sc.prospects[0]
    with pytest.raises(ValueError):
        eng.set_scout_actions([{"kind": "interview", "id": pr.id}])
    pr.stage = "confirmed"
    with pytest.raises(ValueError):
        eng.set_scout_actions([{"kind": "interview", "id": pr.id, "offer": list(PROMISES)[:3]}])


def test_ranges_narrow_with_looks_and_scouting_skill():
    sc = _engine().hooks.scouting
    p = sc.prospects[0].player
    key = "stuff" if p.is_pitcher else "contact"
    width = lambda r: r[key][1] - r[key][0]
    sc.skill = 0.2
    assert width(sc.report(p, 3)) < width(sc.report(p, 0.5))
    rookie = width(sc.report(p, 1))
    sc.skill = 1.0
    assert width(sc.report(p, 1)) < rookie


def _win_legend(seed):
    """Find, court and sign a playing-time legend with a starter promise."""
    for s in (seed, seed + 1, seed + 2, seed + 3):
        eng = _engine(s)
        sc = eng.hooks.scouting
        pr = next((p for p in sc.prospects if p.legend_id and p.values == "playing_time"), None)
        if pr is None:
            continue
        pr.stage, pr.looks, pr.interviews = "confirmed", CONFIRM_LOOKS, 2
        pr.offer = ["starter", "coaching"]
        if max(eng.world.teams, key=lambda t: sc.appeal(eng, pr, t)).is_user:
            return eng, pr
    pytest.skip("no seed where the offer wins")


def test_promises_win_a_legend_and_become_obligations():
    eng, pr = _win_legend(1)
    sc = eng.hooks.scouting
    _advance_to(eng, COMMIT_WEEK + 1)
    assert pr.committed_to == eng.world.user_team_id
    team = eng.world.user_team
    assert pr.id in team.promised and pr.id in sc.obligations
    assert eng.reserved_hours() == 0          # he is not on the roster until spring
    eng.run_year()
    assert any(p.id == pr.id for p in team.roster)
    assert eng.reserved_hours() == 1          # coaching promise: 1 coach hour every week
    assert pr.id in {p.id for p in team.lineup()} or pr.player.is_pitcher
    # The next class appeared right after commits.
    assert all(p.enroll_year == eng.world.year + 1 for p in sc.prospects)


def test_without_an_offer_a_legend_goes_elsewhere():
    eng = _engine(1)
    sc = eng.hooks.scouting
    legends = [p for p in sc.prospects if p.legend_id]
    _advance_to(eng, COMMIT_WEEK + 1)
    assert all(p.committed_to not in (None, eng.world.user_team_id) for p in legends)


def test_beginner_toggle_marks_legends():
    eng = _engine()
    sc = eng.hooks.scouting
    sc.set_config(mark_legends=True)
    marked = [d for d in sc.view(eng)["prospects"] if d["legend"]]
    assert len(marked) == 3 and sum(d["elite"] for d in marked) == 1
    assert all("name" not in d for d in marked)   # still has to be found


def test_ranges_always_contain_the_truth():
    sc = _engine(3).hooks.scouting
    for skill in (0.2, 1.0):
        sc.skill = skill
        for pr in sc.prospects[:20]:
            p = pr.player
            for looks in (0.5, 1, 3):
                r = sc.report(p, looks)
                for k in ("stuff", "control") if p.is_pitcher else ("contact", "eye"):
                    assert r[k][0] <= round(getattr(p, k)) <= r[k][1]


def test_bridge_scout_commands():
    import json, subprocess, sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    cmds = [{"cmd": "scout"}, {"cmd": "scout_plan", "actions": [{"kind": "network"}]},
            {"cmd": "scout_plan", "actions": [{"kind": "school", "id": "m00"}] * 6},
            {"cmd": "scout_config", "mark_legends": True}, {"cmd": "quit"}]
    proc = subprocess.run([sys.executable, "-m", "hsb.bridge", "--seed", "2"], cwd=root,
                          input="".join(json.dumps(c) + "\n" for c in cmds),
                          capture_output=True, text=True, timeout=60)
    view, planned, over, marked = [json.loads(l) for l in proc.stdout.splitlines()]
    assert view["ok"] and len(view["schools"]) == 36 and view["hours"]["budget"] >= 10
    assert planned["hours"]["planned"] == 1 and planned["actions"] == [{"kind": "network"}]
    assert not over["ok"]
    assert sum(p["legend"] for p in marked["prospects"]) == 3


def test_v1_save_migrates_to_map_scouting(tmp_path):
    import pickle
    from hsb import saves
    from hsb.hooks import Hooks, LegendSeedSource, RangeScouting
    from hsb.engine import Engine
    old = Engine.new(seed=3, hooks=Hooks(recruits=[LegendSeedSource([])], scouting=RangeScouting()))
    saves.save_slot(str(tmp_path), "1", old, {})
    path = next(tmp_path.glob("1*"))
    head, _, body = path.read_bytes().partition(b"\n")
    path.write_bytes(head.replace(f'"version": {saves.SAVE_VERSION}'.encode(), b'"version": 1') + b"\n" + body)
    eng, _ = saves.load_slot(str(tmp_path), "1")
    assert eng.hooks.scouting.ready and eng.hooks.recruits[0] is eng.hooks.scouting
    eng.set_scout_actions([{"kind": "network"}])
    eng.advance_week()


def test_legends_last_a_long_career():
    from hsb.legends import LEGEND_SEEDS
    from hsb.player import ARM_SLOTS, POSITIONS
    assert len({s.legend_id for s in LEGEND_SEEDS}) == len(LEGEND_SEEDS)
    assert len({s.name for s in LEGEND_SEEDS}) == len(LEGEND_SEEDS)
    assert all(s.position in POSITIONS and s.arm_slot in (None, *ARM_SLOTS) for s in LEGEND_SEEDS)
    sc = _engine(1).hooks.scouting
    assert len(set(sc.arrival.values())) >= 20


def test_old_save_gets_the_newer_legends():
    from hsb.legends import LEGEND_SEEDS
    eng = _engine(2)
    sc = eng.hooks.scouting
    old = {s.legend_id for s in LEGEND_SEEDS[:15]}
    before = {k: v for k, v in sc.arrival.items() if k in old}
    # What a save from the 15-legend list looked like.
    sc.seeds = [s for s in sc.seeds if s.legend_id in old]
    sc.arrival = dict(before)
    sc.legend_school = {k: v for k, v in sc.legend_school.items() if k in old}
    del sc.default_seeds
    sc._make_class(eng, eng.world.year + 3)
    assert len(sc.seeds) == len(LEGEND_SEEDS)
    assert {k: sc.arrival[k] for k in old} == before
    new_years = [sc.arrival[s.legend_id] for s in sc.seeds if s.legend_id not in old]
    assert min(new_years) > max(before.values())
    assert set(Counter(new_years).values()) == {3}


def test_legends_keep_coming_after_the_written_list():
    from hsb.legends import LAST_WRITTEN_OFFSET
    eng = _engine(2)
    sc = eng.hooks.scouting
    first = eng.world.start_year + 1
    names = {}
    for offset in range(LAST_WRITTEN_OFFSET + 1, LAST_WRITTEN_OFFSET + 31):
        sc._make_class(eng, first + offset)
        legends = [p for p in sc.prospects if p.legend_id]
        assert len(legends) == 3 and sum(p.elite for p in legends) == 1
        names[offset] = sorted(p.player.name for p in legends)
    # Same superstars in another save; schools still differ per world seed.
    other = _engine(3)
    sc3 = other.hooks.scouting
    sc3._make_class(other, first + LAST_WRITTEN_OFFSET + 5)
    assert sorted(p.player.name for p in sc3.prospects if p.legend_id) == names[LAST_WRITTEN_OFFSET + 5]
    # Making the same class again (a reload) adds nobody.
    n = len(sc.seeds)
    sc._make_class(eng, first + LAST_WRITTEN_OFFSET + 30)
    assert len(sc.seeds) == n
