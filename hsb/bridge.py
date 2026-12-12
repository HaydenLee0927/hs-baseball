"""JSON-lines bridge: lets a non-Python client (Godot, Electron, ...) drive the Engine.

Run `python -m hsb.bridge [--seed N]`. The client writes one JSON command per
line to stdin and reads one JSON reply per line from stdout:

    {"cmd": "state"}
    {"cmd": "assign", "player_id": "p1a2b", "focus": "pitch", "pitch": "slider"}
    {"cmd": "advance"}         -> games, box scores, news, tournament, new state
    {"cmd": "schedule"}        -> the 52-week calendar
    {"cmd": "scout"}           -> map scouting screen data (scouting.MapScouting.view)
    {"cmd": "scout_plan", "actions": [{"kind": "school", "id": "m03"}, ...]}  -> this week's trips
    {"cmd": "scout_config", "mark_legends": true}   -> beginner toggle, cap display
    {"cmd": "quit"}

Every reply is {"ok": true, ...} or {"ok": false, "error": "..."}.
Nothing else is ever printed to stdout, so the client can parse every line.
"""
from __future__ import annotations

import argparse
import json
import sys
import zlib

from .calendar import CALENDAR, TOURNAMENTS
from .engine import COACH_HOURS_PER_WEEK, Engine
from .game import GameResult
from .player import Player
from .training import DRILLS, Assignment

PITCHER_DRILLS = ("velocity", "stuff", "control", "stamina", "pitch", "strength", "rest")
HITTER_DRILLS = ("contact", "power", "eye", "speed", "fielding", "strength", "rest")


def look(p: Player) -> dict:
    """Portrait part ids. Placeholder until the engine stores appearance itself.

    Face, skin and hair follow the family, so a graduate's younger brother or son
    looks related. The client maps each id to art/<style>/<part>/<id>.png.
    """
    fam = zlib.crc32((p.family_id or p.id).encode())
    own = zlib.crc32(p.id.encode())
    return {"skin": f"{fam % 3}{fam // 3 % 3}", "hair": f"{fam // 9 % 4}{fam // 36 % 3}",
            "eyes": str(own % 4), "mouth": str(own // 4 % 3), "cap": "0"}


def player_row(engine: Engine, p: Player) -> dict:
    a = engine._assignment(engine.world.user_team, p)
    r = lambda x: round(x, 1)
    return {
        "id": p.id, "name": p.name, "grade": p.grade, "position": p.position,
        "throws": p.throws, "bats": p.bats, "is_pitcher": p.is_pitcher,
        "height_cm": r(p.height_cm), "weight_kg": r(p.weight_kg),
        "velocity": r(p.velocity), "stuff": r(p.stuff), "control": r(p.control),
        "stamina": r(p.stamina), "pitches": {k: r(v) for k, v in p.pitches.items()},
        "contact": r(p.contact), "power": r(p.power), "eye": r(p.eye),
        "speed": r(p.speed), "fielding": r(p.fielding),
        "fatigue": r(p.fatigue), "morale": r(p.morale), "injury_weeks": p.injury_weeks,
        "origin": p.origin, "look": look(p),
        # with throws this picks one of the 8 pitching-form sprites
        "arm_slot": getattr(p, "arm_slot", "three_quarter"),
        "plan": {"focus": a.focus, "intensity": a.intensity, "pitch": a.pitch},
    }


def standings(engine: Engine) -> dict:
    """User region's table for each weekend league, best first."""
    w = engine.world
    region = w.user_team.region
    ids = [t.id for t in w.region_teams(region)]
    out = {}
    for league, by_region in w.standings.items():
        table = by_region.get(region)
        if table is None:
            continue
        rows = []
        for tid in table.order(ids):
            rec = table.records.get(tid)
            rows.append({"id": tid, "name": w.team(tid).name, "is_user": tid == w.user_team_id,
                         "w": rec.w if rec else 0, "l": rec.l if rec else 0, "t": rec.t if rec else 0,
                         "rs": rec.rs if rec else 0, "ra": rec.ra if rec else 0})
        out[league] = rows
    return out


def schedule() -> list[dict]:
    return [{"week": s.week, "month": s.month, "phase": s.phase, "label": s.label,
             "event": s.event} for s in CALENDAR]


def box_score(g: GameResult, uid: str) -> dict:
    home = g.home_id == uid
    opp = g.away_id if home else g.home_id
    us, them = (g.home_runs, g.away_runs) if home else (g.away_runs, g.home_runs)
    bat = [{"name": b.name, "ab": b.ab, "h": b.h, "hr": b.hr, "rbi": b.rbi, "bb": b.bb, "k": b.k}
           for b in g.batting.get(uid, [])]
    pit = [{"name": x.name, "ip": x.innings, "h": x.hits, "r": x.runs, "bb": x.bb, "k": x.k,
            "pitches": x.pitches} for x in g.pitching.get(uid, [])]
    return {
        "opponent": g.home_name if not home else g.away_name, "home": home,
        "us": us, "them": them, "result": "W" if us > them else "L" if us < them else "T",
        "innings": g.innings, "called": g.called,
        # away team bats first, so it is the top row of the line score
        "line": [{"name": g.away_name, "runs": g.line_score.get(g.away_id, []), "total": g.away_runs,
                  "is_user": not home},
                 {"name": g.home_name, "runs": g.line_score.get(g.home_id, []), "total": g.home_runs,
                  "is_user": home}],
        "batting": bat, "pitching": pit, "opponent_id": opp,
    }


def state(engine: Engine) -> dict:
    w, spec, team = engine.world, engine.spec, engine.world.user_team
    return {
        "school": team.name, "region": team.region,
        "year": w.year, "week": w.week, "month": spec.month, "label": spec.label,
        "drills": {k: d.label for k, d in DRILLS.items()},
        "pitcher_drills": PITCHER_DRILLS, "hitter_drills": HITTER_DRILLS,
        "phase": spec.phase, "standings": standings(engine), "history": w.history,
        "roster": [player_row(engine, p) for p in
                   sorted(team.roster, key=lambda p: (not p.is_pitcher, -p.grade, p.name))],
    }


def scout(engine: Engine) -> dict:
    sc = engine.hooks.scouting
    v = sc.view(engine)
    for d in v["prospects"]:
        if d["stage"] == "confirmed":
            d["look"] = look(sc.prospect(d["id"]).player)
    planned = sc.plan(engine, sc.actions)
    v["hours"] = {"budget": COACH_HOURS_PER_WEEK, "planned": planned,
                  "observation": sum(engine.observation_hours.values()),
                  "reserved": engine.reserved_hours()}
    v["phase"], v["label"], v["region"] = engine.spec.phase, engine.spec.label, engine.world.user_team.region
    return v


def handle(engine: Engine, msg: dict) -> dict:
    cmd = msg.get("cmd")
    if cmd == "state":
        return state(engine)
    if cmd == "schedule":
        return {"weeks": schedule(), "tournaments": {k: v["name"] for k, v in TOURNAMENTS.items()}}
    if cmd == "scout":
        return scout(engine)
    if cmd == "scout_plan":
        engine.set_scout_actions(msg.get("actions", []))
        return scout(engine)
    if cmd == "scout_config":
        engine.hooks.scouting.set_config(**{k: v for k, v in msg.items() if k != "cmd"})
        return scout(engine)
    if cmd == "assign":
        engine.set_assignment(msg["player_id"], Assignment(
            msg["focus"], msg.get("intensity", "normal"), msg.get("pitch")))
        return {}
    if cmd == "advance":
        report = engine.advance_week()
        uid = engine.world.user_team_id
        user_games = report.user_games(uid)
        games = [f"{g.away_name} {g.away_runs} : {g.home_runs} {g.home_name}" for g in user_games]
        news = [e.text for e in report.events if e.team_id in (None, uid)]
        tour = None
        if report.tournament is not None:
            t = report.tournament
            tour = {"name": t.name, "champion": t.champion.name,
                    "user_rounds": t.rounds_reached.get(uid), "total_rounds": t.rounds_reached.get(t.champion.id)}
        return {"label": report.label, "games": games, "news": news, "tournament": tour,
                "box": [box_score(g, uid) for g in user_games], "state": state(engine)}
    raise ValueError(f"unknown command {cmd!r}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    # Pipes use the locale encoding by default (cp949 on Korean Windows); the
    # client always speaks UTF-8.
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    engine = Engine.new(seed=ap.parse_args().seed)
    out = sys.stdout
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
            if msg.get("cmd") == "quit":
                break
            reply = {"ok": True, **handle(engine, msg)}
        except Exception as e:  # report every failure to the client, keep running
            reply = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        out.write(json.dumps(reply, ensure_ascii=False) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
