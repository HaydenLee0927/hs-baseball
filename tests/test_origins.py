from hsb import origins
from hsb.bridge import Session, handle
from hsb.saves import load_slot


def test_every_card_starts_a_game_with_its_intro():
    for card in origins.cards():
        e = origins.new_engine(3, card["id"])
        team = e.world.user_team
        assert team.name == card["school"] and team.region == card["region"]
        intro = origins.intro(e)
        ids = {p.id for p in team.roster}
        assert [s["role"] for s in intro["squad"]] == ["주장", "에이스", "1학년"]
        assert all(s["id"] in ids for s in intro["squad"])
        assert intro["appointment"] and intro["goal"]["state"] == "open"


def test_new_team_has_no_seniors_but_a_full_squad():
    team = origins.new_engine(3, "new").world.user_team
    assert {p.grade for p in team.roster} == {1, 2}
    assert sum(p.is_pitcher for p in team.roster) >= 4 and len(team.roster) >= 18


def test_legend_placement_does_not_depend_on_the_card():
    placed = {o: origins.new_engine(11, o).hooks.scouting.legend_school for o in origins.ORIGINS}
    first = next(iter(placed.values()))
    assert all(p == first for p in placed.values())


def test_bridge_new_game_from_card_survives_save_and_load(tmp_path):
    s = Session(str(tmp_path), seed=1)
    reply = handle(s, {"cmd": "new", "origin": "rural", "school_name": "  우리고 ", "seed": 4})
    assert reply["state"]["school"] == "우리고"
    assert reply["state"]["first_goal"]["text"] == origins.ORIGINS["rural"]["goal"]["text"]
    for _ in range(origins.FIRST_HALF_END + 1):
        handle(s, {"cmd": "advance"})
    engine, _ = load_slot(str(tmp_path), "auto")
    assert engine.world.origin == "rural"
    assert origins.goal_status(engine)["state"] in ("done", "missed")


def test_plain_new_game_has_no_first_goal(tmp_path):
    s = Session(str(tmp_path), seed=1)
    assert handle(s, {"cmd": "state"})["first_goal"] is None
