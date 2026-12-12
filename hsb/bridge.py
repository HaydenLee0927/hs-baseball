"""JSON-lines bridge: lets a non-Python client (Godot, Electron, ...) drive the Engine.

Run `python -m hsb.bridge [--seed N]`. The client writes one JSON command per
line to stdin and reads one JSON reply per line from stdout:

    {"cmd": "state"}
    {"cmd": "assign", "player_id": "p1a2b", "focus": "pitch", "pitch": "slider"}
    {"cmd": "advance"}
    {"cmd": "quit"}

Every reply is {"ok": true, ...} or {"ok": false, "error": "..."}.
Nothing else is ever printed to stdout, so the client can parse every line.
"""
from __future__ import annotations

import argparse
import json
import sys

from .engine import Engine
from .player import Player
from .training import DRILLS, Assignment

PITCHER_DRILLS = ("velocity", "stuff", "control", "stamina", "pitch", "strength", "rest")
HITTER_DRILLS = ("contact", "power", "eye", "speed", "fielding", "strength", "rest")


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
        "origin": p.origin,
        "plan": {"focus": a.focus, "intensity": a.intensity, "pitch": a.pitch},
    }


def state(engine: Engine) -> dict:
    w, spec, team = engine.world, engine.spec, engine.world.user_team
    return {
        "school": team.name, "region": team.region,
        "year": w.year, "week": w.week, "month": spec.month, "label": spec.label,
        "drills": {k: d.label for k, d in DRILLS.items()},
        "pitcher_drills": PITCHER_DRILLS, "hitter_drills": HITTER_DRILLS,
        "roster": [player_row(engine, p) for p in
                   sorted(team.roster, key=lambda p: (not p.is_pitcher, -p.grade, p.name))],
    }


def handle(engine: Engine, msg: dict) -> dict:
    cmd = msg.get("cmd")
    if cmd == "state":
        return state(engine)
    if cmd == "assign":
        engine.set_assignment(msg["player_id"], Assignment(
            msg["focus"], msg.get("intensity", "normal"), msg.get("pitch")))
        return {}
    if cmd == "advance":
        report = engine.advance_week()
        uid = engine.world.user_team_id
        games = [f"{g.away_name} {g.away_runs} : {g.home_runs} {g.home_name}"
                 for g in report.user_games(uid)]
        news = [e.text for e in report.events if e.team_id in (None, uid)]
        return {"games": games, "news": news, "state": state(engine)}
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
