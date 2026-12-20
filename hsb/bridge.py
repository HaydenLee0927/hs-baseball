"""JSON-lines bridge: lets a non-Python client (Godot, Electron, ...) drive the Engine.

Run `python -m hsb.bridge [--seed N]`. The client writes one JSON command per
line to stdin and reads one JSON reply per line from stdout:

    {"cmd": "state"}
    {"cmd": "assign", "player_id": "p1a2b", "focus": "pitch", "pitch": "slider"}
    {"cmd": "auto", "player_id": "p1a2b", "on": true}   -> auto training on/off, new state
    {"cmd": "lineup"}   -> the lineup screen: batting order, positions, bench, rotation, warnings
    {"cmd": "set_lineup", "order": [9 ids], "positions": {id: "SS", ...}}  -> manual lineup (수동)
    {"cmd": "lineup_auto"}   -> the head coach picks the lineup again (자동)
    {"cmd": "set_rotation", "ids": [...]} / {"cmd": "rotation_auto"}   -> starting rotation, same idea
    {"cmd": "auto_all", "on": true}   -> every player on auto (off: each keeps this week's drill)
    {"cmd": "advance"}         -> games, box scores, news, tournament, new state, and for
                                  special events "decisions", "notices" (omen / decision /
                                  event_result / follow-up, with kind) and "club"
    {"cmd": "schedule"}        -> the 52-week calendar
    {"cmd": "scout"}           -> map scouting screen data (scouting.MapScouting.view)
    {"cmd": "scout_plan", "actions": [{"kind": "school", "id": "m03"}, ...]}  -> this week's trips
    {"cmd": "scout_config", "mark_legends": true}   -> beginner toggle, cap display
    {"cmd": "transfers"}       -> stove-league screen data (transfers.TransferMarket.view)
    {"cmd": "transfer_plan", "actions": [{"kind": "interview", "id": "p1a2b", "offer": ["starter"]}]}
                               -> this week's talks (keep our player / recruit theirs)
    {"cmd": "events"}          -> club state (discipline, support) and open event decisions
    {"cmd": "choose", "id": "ev3", "option": "protect"}   -> answer a decision, returns its news
    {"cmd": "saves"}           -> every save slot and what is in it
    {"cmd": "save", "slot": "1"}
    {"cmd": "load", "slot": "1"}
    {"cmd": "new", "ironman": false, "seed": null}
    {"cmd": "advance", "live": true, "stops": true}
                               -> plays the week with the user's games watched: replies
                                  {"live": true, "events": [...], "decision": {...}} at each
                                  key moment, else the normal advance reply plus "events"
    {"cmd": "decide", "choice": "bunt"}   -> answer the pending decision, same replies
    {"cmd": "manager_options"} -> stats and backgrounds for making the manager (origins)
    {"cmd": "meeting", "seed": null} -> the principal's opening lines, a seed, and the default school name
    {"cmd": "new", "seed": 5, "manager": {...}, "school_name": "", "ironman": false}
                               -> take over the low-ranked school (without manager: a plain world)
    {"cmd": "dialogue"}        -> {"lines": {slot id: [variants]}} for slots the client shows itself
                               (ceremony quotes, first-play tips; data/dialogue.json)
    {"cmd": "intro"}           -> appointment scene, first squad, first goal (origins.intro)
    {"cmd": "career"}          -> contract, this year's review so far, past reviews, job offers
    {"cmd": "career_choose", "offer": 0}   -> after a firing: take that school's offer
    {"cmd": "retire"}          -> end the manager's career (only ever the user's choice)
    {"cmd": "rival", "id": "t012"}   -> a rival school's coach and what it knows about us
    {"cmd": "coaches"}         -> head coach, this year's candidates, budget, away guideline
    {"cmd": "hire_coach", "coach_id": "c004"}   -> hire a candidate (salary must fit the budget)
    {"cmd": "away_guideline", "small_ball": "less"}   -> less / normal / more bunts and steals
                                  when the head coach runs the games (manager away scouting)
    {"cmd": "quit"}

Saves go to --saves-dir. Every advance also writes the "auto" slot (in ironman
mode the single "ironman" slot, and manual save/load is refused).

Every reply is {"ok": true, ...} or {"ok": false, "error": "..."}.
Nothing else is ever printed to stdout, so the client can parse every line.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import zlib

from .calendar import CALENDAR, TOURNAMENTS
from .draft import KIND_KO
from .engine import COACH_HOURS_PER_WEEK, Engine
from . import dialogue, origins
from .game import GameResult
from .live import LiveWeek
from .player import Player
from .saves import SaveError, list_slots, load_slot, save_slot
from .staff import auto_plan
from .team import FIELD_POSITIONS
from .stats import batting_line, pitching_line
from .training import DRILLS, Assignment

# Loading a save draws new luck for the future, so reloading re-rolls results
# (Pro Spirits style). Legend placement is already fixed when the world is made.
RESEED_ON_LOAD = True

PITCHER_DRILLS = ("velocity", "stuff", "control", "stamina", "pitch", "strength", "rest")
HITTER_DRILLS = ("contact", "power", "eye", "speed", "fielding", "strength", "rest")


def look(p: Player) -> dict:
    """Portrait part ids. Placeholder until the engine stores appearance itself.

    Face, skin and hair follow the family, so a graduate's younger brother or son
    looks related. The client maps each id to art/<style>/<part>/<id>.png.
    """
    return look_of(p.id, p.family_id)


def look_of(player_id: str, family_id: str) -> dict:
    """look() for anyone with an id and a family, graduates included."""
    fam = zlib.crc32((family_id or player_id).encode())
    own = zlib.crc32(player_id.encode())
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
        "sub_fielding": {k: r(v) for k, v in p.sub_fielding.items()},   # 부포지션 -> its own fielding
        "fatigue": r(p.fatigue), "morale": r(p.morale), "injury_weeks": p.injury_weeks,
        "origin": p.origin, "look": look(p),
        # with throws this picks one of the 8 pitching-form sprites
        "arm_slot": getattr(p, "arm_slot", "three_quarter"),
        "plan": {"focus": a.focus, "intensity": a.intensity, "pitch": a.pitch, "position": a.position},
        "auto": engine.is_auto(p.id),   # the head coach picks the drill each week
    }


def lineup_view(engine: Engine) -> dict:
    """What the lineup screen shows. `auto` is true while the head coach picks."""
    team = engine.world.user_team
    r = lambda x: round(x, 1)
    players, slots, replaced = team.resolve_lineup()
    if team.lineup_plan is None:
        slots = team.suggest_positions(players)

    def row(p: Player) -> dict:
        warn = ("injured" if p.injured else "suspended" if p.suspended_weeks else
                "tired" if p.fatigue >= 70 else "")
        return {"id": p.id, "name": p.name, "grade": p.grade, "position": p.position, "bats": p.bats,
                "contact": r(p.contact), "power": r(p.power), "eye": r(p.eye), "speed": r(p.speed),
                "fielding": r(p.fielding), "sub_fielding": {k: r(v) for k, v in p.sub_fielding.items()},
                "fatigue": r(p.fatigue), "injury_weeks": p.injury_weeks,
                "suspended_weeks": p.suspended_weeks, "warn": warn, "is_pitcher": p.is_pitcher,
                "promised": p.id in team.promised, "replaces": "", "look": look(p)}
    in_lineup = {p.id for p in players} | (set(team.lineup_plan.order) if team.lineup_plan else set())
    # Manual slots whose player is out show who was meant to play (the stand-in is in `order`).
    names = {p.id: p.name for p in team.roster}
    order = [{**row(p), "slot": slots.get(p.id, p.position),
              "replaces": names.get(replaced[p.id], "") if p.id in replaced else "",
              "plan_id": replaced.get(p.id, p.id)} for p in players]
    bench = [row(p) for p in sorted(team.roster, key=lambda p: -p.hitting_rating())
             if p.id not in in_lineup and not p.is_pitcher]
    plan = team.staff_plan or auto_plan(team)
    ready = [p for p in team.roster if p.is_pitcher]
    pitcher_row = lambda p: {**row(p), "velocity": r(p.velocity), "stuff": r(p.stuff), "control": r(p.control),
                             "stamina": r(p.stamina), "role": plan.role(p.id) or "", "resting": p.resting,
                             "rest_until_day": p.rest_until_day}
    by_id = {p.id: p for p in ready}
    rotation = [pitcher_row(by_id[i]) for i in plan.rotation if i in by_id]
    others = [pitcher_row(p) for p in sorted(ready, key=lambda p: -p.pitching_rating())
              if p.id not in plan.rotation]
    return {"auto": team.lineup_plan is None, "rotation_auto": team.staff_plan is None,
            "order": order, "bench": bench, "rotation": rotation, "other_pitchers": others,
            "positions": list(FIELD_POSITIONS), "next_starter": plan.next_starter or ""}


def standings(engine: Engine) -> dict:
    """User group's table for each weekend league, best first."""
    w = engine.world
    group = w.user_team.group
    ids = [t.id for t in w.group_teams(group)]
    out = {}
    for league, by_group in w.standings.items():
        table = by_group.get(group)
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
        "opp_ace_rested": next((n for tid, n in g.rested_aces if tid == opp), None),
    }


def season_results(engine: Engine) -> dict:
    """This school year's results for the user team, by week (survives save/load)."""
    w, uid = engine.world, engine.world.user_team_id
    first_day = (w.year - w.start_year) * len(CALENDAR) * 7
    out: dict[str, list] = {}
    for g in engine.results:
        if uid in (g.home_id, g.away_id):
            b = box_score(g, uid)
            out.setdefault(str((g.day - first_day) // 7), []).append(
                {k: b[k] for k in ("result", "us", "them", "opponent")})
    return out


def state(engine: Engine) -> dict:
    w, spec, team = engine.world, engine.spec, engine.world.user_team
    return {
        "school": team.name, "region": team.region, "group": team.group,
        "year": w.year, "week": w.week, "month": spec.month, "label": spec.label,
        "drills": {k: d.label for k, d in DRILLS.items()},
        "pitcher_drills": PITCHER_DRILLS, "hitter_drills": HITTER_DRILLS,
        "phase": spec.phase, "standings": standings(engine), "history": w.history,
        "results": season_results(engine), "first_goal": origins.goal_status(engine),
        "career": engine.career.view(engine),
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
    v["hours"] = {"budget": engine.coach_hours(), "extra": engine.coach_hours() - COACH_HOURS_PER_WEEK, "planned": planned,
                  "transfer": engine.transfer_hours,
                  "observation": sum(engine.observation_hours.values()),
                  "reserved": engine.reserved_hours()}
    v["phase"], v["label"], v["region"] = engine.spec.phase, engine.spec.label, engine.world.user_team.region
    return v


def transfers(engine: Engine) -> dict:
    tm = engine.hooks.transfers
    v = tm.view(engine)
    for d in v["mine"] + v["market"]:
        p = engine.world.player(d["id"])
        d["look"] = look(p)
        d["season"] = season_line(engine, p.id, p.is_pitcher)
    v["hours"] = {"budget": engine.coach_hours(), "extra": engine.coach_hours() - COACH_HOURS_PER_WEEK, "planned": tm.plan(engine, tm.actions),
                  "scouting": engine.scouting_hours,
                  "observation": sum(engine.observation_hours.values()),
                  "reserved": engine.reserved_hours()}
    v["label"] = engine.spec.label
    return v


def season_line(engine: Engine, player_id: str, is_pitcher: bool) -> str:
    """This school year's line in a few words, for the year-end screens."""
    t = engine.world.season_stats.get(player_id)
    if not t:
        return "올해 출전 기록 없음"
    if is_pitcher and t.get("p_outs"):
        x = pitching_line(t)
        return f"{x['IP']:.0f}이닝 · 평균자책 {x['ERA']:.2f} · 9이닝당 삼진 {x['K9']:.1f}"
    if t.get("ab"):
        x = batting_line(t)
        return f"타율 {x['AVG']:.3f} · 홈런 {x['HR']:.0f} · 출루율 {x['OBP']:.3f}".replace("0.", ".")
    return "올해 출전 기록 없음"


def ceremony(engine: Engine, report) -> dict | None:
    """The user's school on draft day, at graduation, or as freshmen arrive.

    Freshmen arrive when the week rolled the school year over (March).
    Legends are tagged only with the beginner toggle, as on the scouting map.
    """
    w, uid = engine.world, engine.world.user_team_id
    if w.year != report.year:
        family = {g.family_id: g for g in w.graduates}   # later graduates win: the latest relative
        marked = getattr(getattr(engine.hooks.scouting, "config", None), "mark_legends", False)
        rows = []
        for p in w.user_team.roster:
            if p.grade != 1:
                continue
            g = family.get(p.family_id) if p.origin in ("sibling", "son") else None
            rows.append({"name": p.name, "position": p.position, "throws": p.throws, "bats": p.bats,
                         "is_pitcher": p.is_pitcher, "overall": round(p.overall(), 1), "look": look(p),
                         "origin": p.origin, "legend": bool(marked and p.legend_id),
                         "relative": None if g is None else {
                             "name": g.name, "year": g.year, "kind": p.origin,
                             "drafted": g.draft_round is not None}})
        rows.sort(key=lambda r: (r["relative"] is None, r["origin"] != "scouted", -r["overall"]))
        return {"kind": "freshmen", "year": w.year, "players": rows}
    event = CALENDAR[report.week].event
    if event == "draft":
        seniors = [p for p in w.user_team.roster if p.grade == 3]
        rows = []
        for p in seniors:
            rnd, pick = w.draft_results.get(p.id, (None, None))
            rows.append({"name": p.name, "position": p.position, "is_pitcher": p.is_pitcher,
                         "overall": round(p.overall(), 1), "look": look(p),
                         "round": rnd, "pick": pick, "season": season_line(engine, p.id, p.is_pitcher)})
        rows.sort(key=lambda r: (r["pick"] is None, r["pick"] or 0, -r["overall"]))
        board = w.draft_board
        top = ({k: board[0][k] for k in ("name", "school", "position")} if board else None)
        kinds = {}
        for x in board:
            label = KIND_KO[x["kind"]]
            kinds[label] = kinds.get(label, 0) + 1
        alumni = [{"name": g.name, "college": g.college, "round": g.draft_round, "pick": g.draft_pick}
                  for g in w.graduates if g.school_id == uid and g.college and g.draft_pick
                  and any(x.get("player_id") == g.player_id for x in board)]
        return {"kind": "draft", "year": w.year, "total": len(board), "top": top, "players": rows,
                "kinds": kinds, "world": sum(1 for x in board if x.get("player_id")), "alumni": alumni}
    if event == "graduation":
        rows = []
        for g in w.graduates:
            if g.school_id != uid or g.year != report.year:
                continue
            is_pitcher = g.position == "P"
            rows.append({"name": g.name, "position": g.position, "overall": round(g.overall, 1),
                         "look": look_of(g.player_id, g.family_id),
                         "round": g.draft_round, "pick": g.draft_pick,
                         "season": season_line(engine, g.player_id, is_pitcher)})
        rows.sort(key=lambda r: (r["pick"] is None, r["pick"] or 0, -r["overall"]))
        return {"kind": "graduation", "year": w.year, "players": rows}
    return None


def new_seed() -> int:
    return random.SystemRandom().randrange(1, 2**31)


def manager_from(msg: dict) -> dict:
    m = msg.get("manager") or {}
    return origins.make_manager(m.get("name", ""), m.get("background", ""), m.get("points", {}))


class Session:
    """The engine being played plus how it is saved."""

    def __init__(self, saves_dir: str, seed: int | None = None, ironman: bool = False):
        self.saves_dir = saves_dir
        self.live: LiveWeek | None = None   # a week being watched, paused at a decision
        self.goal_before: str | None = None  # first-goal state before this week, for its news line
        self.new_game(seed, ironman)

    def new_game(self, seed: int | None, ironman: bool, manager: dict | None = None,
                 school_name: str | None = None) -> None:
        if seed is None:
            seed = new_seed()
        if manager is None:
            self.engine = Engine.new(seed=seed)
        else:
            self.engine = origins.new_engine(seed, manager, school_name)
        self.ironman = ironman

    def autosave(self) -> None:
        if self.saves_dir:
            slot = "ironman" if self.ironman else "auto"
            save_slot(self.saves_dir, slot, self.engine, {"ironman": self.ironman})

    def save(self, slot: str) -> dict:
        if self.ironman:
            raise SaveError("아이언맨 모드에서는 직접 저장할 수 없습니다.")
        if slot in ("auto", "ironman"):
            raise SaveError("자동 저장 칸에는 직접 저장할 수 없습니다.")
        return save_slot(self.saves_dir, slot, self.engine, {"ironman": False})

    def load(self, slot: str) -> None:
        if self.ironman and slot != "ironman":
            raise SaveError("아이언맨 모드에서는 다른 저장을 불러올 수 없습니다.")
        engine, meta = load_slot(self.saves_dir, slot)
        self.engine, self.ironman = engine, bool(meta.get("ironman"))
        if RESEED_ON_LOAD and not self.ironman:
            engine.rng.seed(random.SystemRandom().randrange(2**62))


# Event-system news the client shows as cards, not just log lines.
NOTICE_KINDS = {"omen", "decision", "event_result", "undrafted", "draft_withdrawn", "dismissal",
                "career_warning"}
# Career news the client shows on its own screen (review, offers, the move).
CAREER_KINDS = ("contract_review", "career_offers", "career_move", "career_retired")


def notices(engine: Engine, events) -> list[dict]:
    """Omens, decisions, results and follow-ups of special events, with their kind
    so the client can tell a 전조 from a consequence."""
    hook = engine.hooks.events
    out = []
    for e in events:
        if e.team_id not in (None, engine.world.user_team_id):
            continue
        if e.kind not in NOTICE_KINDS and e.kind not in hook.events:
            continue
        ev = e.data.get("event")
        out.append({"kind": e.kind, "text": e.text, "event": ev,
                    "title": e.data.get("title") or hook.events.get(ev or "", {}).get("title", ""),
                    "player_id": e.player_id, "choice": e.data.get("choice"),
                    "defaulted": bool(e.data.get("defaulted"))})
    return out


def career_news(engine: Engine, events) -> list[dict]:
    return [{"kind": e.kind, "text": e.text, **e.data} for e in events
            if e.kind in CAREER_KINDS and e.team_id in (None, engine.world.user_team_id)]


def club(engine: Engine) -> dict:
    """Team discipline and support, without the open decisions."""
    v = engine.hooks.events.view(engine)
    v.pop("decisions")
    return v


def week_reply(session: Session, report) -> dict:
    session.autosave()   # saves only happen between weeks
    engine = session.engine
    uid = engine.world.user_team_id
    user_games = report.user_games(uid)
    games = [f"{g.away_name} {g.away_runs} : {g.home_runs} {g.home_name}" for g in user_games]
    news = [e.text for e in report.events if e.team_id in (None, uid)]
    goal = origins.goal_status(engine)
    if goal and goal["state"] != session.goal_before:
        news.append(f"첫 목표 {'달성' if goal['state'] == 'done' else '실패'}: {goal['text']}")
    tour = None
    if report.tournament is not None:
        t = report.tournament
        tour = {"name": t.name, "champion": t.champion.name,
                "user_rounds": t.rounds_reached.get(uid), "total_rounds": t.rounds_reached.get(t.champion.id)}
    # Stove-league news the calendar skip stops on: the window opens, or a
    # school calls one of our players.
    alerts = [e.text for e in report.events if e.team_id == uid
              and e.kind in ("transfer_open", "transfer_approach")]
    return {"label": report.label, "games": games, "news": news, "tournament": tour,
            "transfer_alerts": alerts, "career_news": career_news(engine, report.events),
            "decisions": engine.hooks.events.view(engine)["decisions"],
            "notices": notices(engine, report.events), "club": club(engine),
            "box": [box_score(g, uid) for g in user_games],
            "ceremony": ceremony(engine, report),
            "state": {**state(engine), "ironman": session.ironman}}


def live_reply(session: Session) -> dict:
    live = session.live
    kind, payload = live.wait()
    events = live.watcher.take()
    if kind == "decision":
        return {"live": True, "events": events, "decision": payload}
    session.live = None
    return {**week_reply(session, payload), "live": False, "events": events}


def handle(session: Session, msg: dict) -> dict:
    engine = session.engine
    cmd = msg.get("cmd")
    if session.live is not None:              # a watched game is paused at a decision
        if cmd != "decide":
            raise ValueError("경기 중입니다. 먼저 작전을 정하세요.")
        session.live.answer(msg.get("choice"))
        return live_reply(session)
    if cmd == "advance" and msg.get("live"):
        session.goal_before = (origins.goal_status(engine) or {}).get("state")
        session.live = LiveWeek(engine, stops=msg.get("stops", True))
        return live_reply(session)
    if cmd == "state":
        return {**state(engine), "ironman": session.ironman}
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
    if cmd == "transfers":
        return transfers(engine)
    if cmd == "transfer_plan":
        engine.set_transfer_actions(msg.get("actions", []))
        return transfers(engine)
    if cmd == "events":
        return engine.hooks.events.view(engine)
    if cmd == "choose":
        news = engine.choose_event(str(msg["id"]), str(msg["option"]))
        return {"news": [e.text for e in news], "notices": notices(engine, news),
                "events": engine.hooks.events.view(engine)}
    if cmd == "manager_options":
        return origins.manager_options()
    if cmd == "meeting":
        seed = msg.get("seed") or new_seed()
        return {**origins.meeting(), "seed": seed, "school_name": origins.default_school_name(seed)}
    if cmd == "dialogue":
        return {"lines": dialogue.client_lines()}
    if cmd == "intro":
        return origins.intro(engine)
    if cmd == "career":
        return engine.career.view(engine)
    if cmd in ("career_choose", "retire"):
        news = engine.take_offer(int(msg["offer"])) if cmd == "career_choose" else engine.retire()
        session.autosave()
        return {"career_news": career_news(engine, news), "events": engine.hooks.events.view(engine),
                "state": {**state(engine), "ironman": session.ironman}}
    if cmd == "rival":
        ai = engine.hooks.opponent_ai
        team = engine.world.team(msg["id"])
        if team.is_user or not hasattr(ai, "view"):
            return {"error": "no rival info"}
        return {"rival": ai.view(engine, team)}
    if cmd == "coaches":
        return {"coaches": engine.coaching.view(engine)}
    if cmd == "hire_coach":
        news = engine.hire_coach(str(msg["coach_id"]))
        return {"news": [e.text for e in news], "coaches": engine.coaching.view(engine)}
    if cmd == "away_guideline":
        engine.set_away_guideline(str(msg["small_ball"]))
        return {"coaches": engine.coaching.view(engine)}
    if cmd == "saves":
        return {"slots": list_slots(session.saves_dir), "ironman": session.ironman}
    if cmd == "save":
        return {"meta": session.save(str(msg["slot"]))}
    if cmd == "load":
        session.load(str(msg["slot"]))
        return {"state": {**state(session.engine), "ironman": session.ironman}}
    if cmd == "new":
        manager = manager_from(msg) if "manager" in msg else None
        session.new_game(msg.get("seed"), bool(msg.get("ironman", False)),
                         manager, msg.get("school_name"))
        session.autosave()
        return {"state": {**state(session.engine), "ironman": session.ironman}}
    if cmd == "assign":
        engine.set_assignment(msg["player_id"], Assignment(
            msg["focus"], msg.get("intensity", "normal"), msg.get("pitch"), msg.get("position")))
        return {}
    if cmd == "auto":
        engine.set_auto(msg["player_id"], bool(msg.get("on", True)))
        return {"state": {**state(engine), "ironman": session.ironman}}
    if cmd == "lineup":
        return {"lineup": lineup_view(engine)}
    if cmd == "set_lineup":
        engine.set_lineup(list(msg["order"]), dict(msg["positions"]))
        return {"lineup": lineup_view(engine)}
    if cmd == "lineup_auto":
        engine.clear_lineup()
        return {"lineup": lineup_view(engine)}
    if cmd == "set_rotation":
        engine.set_rotation(list(msg["ids"]))
        return {"lineup": lineup_view(engine)}
    if cmd == "rotation_auto":
        engine.set_pitching_plan(None)
        return {"lineup": lineup_view(engine)}
    if cmd == "auto_all":
        engine.set_all_auto(bool(msg.get("on", True)))
        return {"state": {**state(engine), "ironman": session.ironman}}
    if cmd == "advance":
        session.goal_before = (origins.goal_status(engine) or {}).get("state")
        return week_reply(session, engine.advance_week())
    raise ValueError(f"unknown command {cmd!r}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=None, help="world seed (default: random)")
    ap.add_argument("--saves-dir", default="", help="folder for save slots (default: no saving)")
    args = ap.parse_args()
    # Pipes use the locale encoding by default (cp949 on Korean Windows); the
    # client always speaks UTF-8.
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    session = Session(args.saves_dir, args.seed)
    out = sys.stdout
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
            if msg.get("cmd") == "quit":
                break
            reply = {"ok": True, **handle(session, msg)}
        except SaveError as e:   # already worded for the player
            reply = {"ok": False, "error": str(e)}
        except Exception as e:  # report every failure to the client, keep running
            reply = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        out.write(json.dumps(reply, ensure_ascii=False) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
