import random

from hsb.bridge import Session, handle
from hsb.engine import Engine
from hsb.game import GameObserver
from hsb.live import pitch_sequence


class Recorder(GameObserver):
    def __init__(self, answer=None):
        self.events, self.asked, self.answer = [], [], answer

    def event(self, e):
        self.events.append(e)

    def decide(self, sit):
        self.asked.append(sit)
        return self.answer(sit) if self.answer else None


def week_results(engine, weeks=8):
    return [[g.summary() for g in engine.advance_week().games] for _ in range(weeks)]


def test_watching_without_deciding_changes_nothing():
    plain, watched = Engine.new(seed=11), Engine.new(seed=11)
    rec = Recorder()
    watched.game_observer = rec
    assert week_results(plain) == week_results(watched)
    kinds = {e["type"] for e in rec.events}
    assert {"game_start", "half_start", "pa", "game_end"} <= kinds
    assert rec.asked                                   # asked before plate appearances


def test_manager_choices_are_applied():
    def manager(sit):
        uid_bats = sit["bat_team"] == eng.world.user_team_id
        if uid_bats and sit["can_bunt"]:
            return "bunt"
        if not uid_bats and not sit["bases"][0] and sit["bases"][1]:
            return "ibb"
        return None
    eng = Engine.new(seed=4)
    rec = Recorder(manager)
    eng.game_observer = rec
    week_results(eng, 10)
    outcomes = {e["outcome"] for e in rec.events if e["type"] == "pa"}
    assert outcomes & {"SAC", "BUNT_OUT"} and "IBB" in outcomes


def test_pitch_sequence_matches_outcome():
    rng = random.Random(1)
    eng = Engine.new(seed=2)
    p = next(x for x in eng.world.user_team.roster if x.is_pitcher)
    for outcome, n in [("K", 3), ("K", 7), ("BB", 4), ("BB", 8), ("1B", 1), ("OUT", 5)]:
        seq = pitch_sequence(outcome, n, p, rng)
        assert len(seq) == n
        balls = sum(s["call"] == "ball" for s in seq[:-1])
        assert balls <= 3
        if outcome == "BB":
            assert balls == 3 and seq[-1]["call"] == "ball"
        if outcome == "K":
            assert seq[-1]["call"] in ("strike", "swing")


def test_bridge_live_week_pauses_and_resumes(tmp_path):
    s = Session(str(tmp_path), seed=21)      # autosaves after every watched week
    paused = 0
    for _ in range(10):
        r = handle(s, {"cmd": "advance", "live": True})
        while r.get("live"):
            paused += 1
            d = r["decision"]
            assert len(d["options"]) >= 2
            try:
                handle(s, {"cmd": "state"})
                assert False, "other commands must wait for the decision"
            except ValueError:
                pass
            r = handle(s, {"cmd": "decide", "choice": d["options"][-1][0]})
        assert "state" in r and s.live is None
    assert paused > 0
    assert getattr(s.engine, "game_observer", None) is None   # nothing unpicklable left behind
