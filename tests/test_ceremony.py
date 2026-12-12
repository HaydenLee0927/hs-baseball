"""Year-end screens: the bridge's "ceremony" field on draft day, graduation and freshmen arrival."""
from hsb.bridge import Session, week_reply


def test_year_end_ceremonies():
    s = Session("", seed=5)          # seed 5: one of ours drafted, a sibling arrives in year two (special events on)
    seen, drafted, relatives = [], 0, 0
    for _ in range(52 * 2):
        c = week_reply(s, s.engine.advance_week())["ceremony"]
        if c is None:
            continue
        seen.append(c["kind"])
        w = s.engine.world
        if c["kind"] == "draft":
            ours = {p.name for p in w.user_team.roster if p.grade == 3}
            assert {r["name"] for r in c["players"]} == ours
            assert c["total"] == 110 and c["top"] is not None      # the national board
            assert sum(c["kinds"].values()) == 110
            picks = [r["pick"] for r in c["players"] if r["pick"] is not None]
            drafted += len(picks)
            assert picks == sorted(picks)         # called in draft order, undrafted last
        elif c["kind"] == "graduation":
            assert not any(p.grade == 3 for p in w.user_team.roster)
            assert all(r["season"] for r in c["players"])
        else:
            assert {r["name"] for r in c["players"]} == {p.name for p in w.user_team.roster if p.grade == 1}
            for r in c["players"]:
                if r["relative"]:
                    relatives += 1
                    assert r["origin"] in ("sibling", "son")
                    assert any(g.name == r["relative"]["name"] for g in w.graduates)
    assert seen == ["draft", "graduation", "freshmen"] * 2
    assert drafted and relatives
