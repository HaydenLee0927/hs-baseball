import pytest

from hsb import origins
from hsb.bridge import Session, handle
from hsb.saves import load_slot

MGR = origins.make_manager("김감독", "pro", {"coaching": 2, "scouting": 1, "network": 2})


def test_manager_stats_follow_points_background_and_limits():
    assert MGR["stats"] == {"coaching": 4, "scouting": 2, "network": 3}
    capped = origins.make_manager("", "ob", {"network": 5})
    assert capped["stats"]["network"] == origins.STAT_MAX and capped["name"] == ""
    with pytest.raises(ValueError):
        origins.make_manager("", "pro", {"coaching": 3, "scouting": 3})


def test_new_game_is_one_low_ranked_school_with_its_intro():
    e = origins.new_engine(3, MGR, " 우리고 ")
    team = e.world.user_team
    assert team.name == "우리고"
    ranked = sorted((t for t in e.world.teams), key=lambda t: -t.reputation)
    assert ranked.index(team) > len(ranked) * 0.8
    assert sum(t.is_user for t in e.world.teams) == 1
    assert len({t.name for t in e.world.teams}) == len(e.world.teams)
    intro = origins.intro(e)
    ids = {p.id for p in team.roster}
    assert [s["role"] for s in intro["squad"]] == ["주장", "에이스", "1학년"]
    assert all(s["id"] in ids for s in intro["squad"])
    assert intro["goal"]["state"] == "open"


def test_manager_stats_reach_the_engine():
    e = origins.new_engine(3, MGR)
    assert e.world.coach_bonus == pytest.approx(1.1)
    assert e.hooks.scouting.skill == pytest.approx(0.26)
    assert e.hooks.scouting.network == pytest.approx(1.5)


def test_legends_and_rivals_do_not_depend_on_the_choices():
    a = origins.new_engine(11, MGR)
    b = origins.new_engine(11, origins.make_manager("", "scout", {"network": 4}))
    assert a.hooks.scouting.legend_school == b.hooks.scouting.legend_school
    rivals = lambda e: {t.id: t.name for t in e.world.teams if t.id not in
                        {a.world.user_team_id, b.world.user_team_id}}
    assert rivals(a) == rivals(b)


def test_bridge_meeting_then_new_game_survives_save_and_load(tmp_path):
    s = Session(str(tmp_path), seed=1)
    meet = handle(s, {"cmd": "meeting"})
    assert meet["lines"] and meet["school_name"] and meet["seed"]
    req = {"name": "김감독", "background": "scout", "points": {"scouting": 3, "network": 2}}
    reply = handle(s, {"cmd": "new", "seed": meet["seed"], "manager": req, "school_name": " 우리고 "})
    assert reply["state"]["school"] == "우리고"
    assert reply["state"]["first_goal"]["text"] == origins.START["goal"]["text"]
    for _ in range(origins.FIRST_HALF_END + 1):
        handle(s, {"cmd": "advance"})
    engine, _ = load_slot(str(tmp_path), "auto")
    assert engine.world.manager["name"] == "김감독"
    assert origins.goal_status(engine)["state"] in ("done", "missed")


def test_plain_new_game_has_no_first_goal(tmp_path):
    s = Session(str(tmp_path), seed=1)
    assert handle(s, {"cmd": "state"})["first_goal"] is None
