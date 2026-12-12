"""Watching the user's games live, for the in-game screen.

The week runs in a worker thread. A LiveWatcher records every play of the
user's games and, at key moments, pauses the game and hands the situation to
the client; the client's answer (bunt, steal, pitching change, ...) resumes it.
Everywhere else the head coach plays by the default rules.

Key moments: national tournaments stop more often than weekend-league games,
which are mostly shown as highlights.

Pitch-by-pitch sequences are cosmetic: they are drawn from the play's outcome
and pitch count with their own RNG, so watching never changes a result.
"""
from __future__ import annotations

import queue
import random
import threading
from typing import Any

from .engine import Engine, WeekReport
from .game import GameObserver
from .player import ALL_PITCHES

PITCH_SPEED = {"slider": 0.86, "curve": 0.78, "cutter": 0.93, "sinker": 0.95,
               "changeup": 0.84, "splitter": 0.88}


def pitch_sequence(outcome: str, n: int, pitcher, rng: random.Random) -> list[dict]:
    """A plausible pitch-by-pitch path to this outcome in n pitches (display only)."""
    if outcome == "IBB" or n <= 0:
        return []
    m = n - 1                                   # pitches before the deciding one
    if outcome == "K":
        s, b = min(2, m), min(3, max(0, m - 2))
    elif outcome == "BB":
        b, s = min(3, m), min(2, max(0, m - 3))
    else:
        b = min(3, rng.randint(0, m))
        s = min(2, m - b)
    tokens = ["ball"] * b + ["strike"] * s
    rng.shuffle(tokens)
    tokens += ["foul"] * (m - b - s)            # only once there are two strikes
    tokens = [rng.choice(["strike", "swing", "foul"]) if t == "strike" else t for t in tokens]
    final = {"K": rng.choice(["strike", "swing"]), "BB": "ball", "HBP": "hbp",
             "SAC": "bunt", "BUNT_OUT": "bunt"}.get(outcome, "inplay")
    arsenal = {k: v for k, v in pitcher.pitches.items() if k in ALL_PITCHES and v > 5}
    out = []
    for call in tokens + [final]:
        kind = "fastball"
        if arsenal and rng.random() < 0.45:
            kind = rng.choices(list(arsenal), weights=list(arsenal.values()))[0]
        kmh = pitcher.velocity * PITCH_SPEED.get(kind, 1.0) - rng.uniform(0, 3)
        out.append({"pitch": kind, "kmh": round(kmh), "call": call})
    return out


class LiveWatcher(GameObserver):
    def __init__(self, engine: Engine, stops: bool = True):
        self.engine = engine
        self.uid = engine.world.user_team_id
        self.stops = stops                 # False: watch only, the head coach decides everything
        self.events: list[dict] = []
        self.league = True
        self.to_client: queue.Queue = queue.Queue()
        self.from_client: queue.Queue = queue.Queue()
        self.cosmetic = random.Random(engine.world.abs_week)

    # ---- GameObserver
    def event(self, e: dict) -> None:
        if e["type"] == "game_start":
            self.league = e["league"]
            e["user_home"] = e["home_id"] == self.uid
        if e["type"] == "pa":
            p = self.engine.world.player(e["pitcher"]["id"])
            e["seq"] = pitch_sequence(e["outcome"], e["pitches"], p, self.cosmetic)
        self.events.append(e)

    def decide(self, sit: dict) -> str | None:
        if not self.stops:
            return None
        options = self.options(sit)
        if not options:
            return None
        self.to_client.put(("decision", {**sit, "options": options,
                                         "user_batting": sit["bat_team"] == self.uid}))
        choice = self.from_client.get()
        return None if choice in (None, "", "hit", "stay") else choice

    # ---- key moments
    def options(self, sit: dict) -> list[list[str]]:
        user_bat = sit["bat_team"] == self.uid
        if not user_bat and sit["field_team"] != self.uid:
            return []
        away, home = sit["score"]
        bat_runs, field_runs = (home, away) if sit["half"] == "bottom" else (away, home)
        diff = bat_runs - field_runs
        risp = bool(sit["bases"][1] or sit["bases"][2])
        early = 6 if self.league else 1          # weekend league: only late, close spots
        close = -3 <= diff <= 2 if not self.league else -2 <= diff <= 1
        if sit["inning"] < early or not close or sit["outs"] > 1 and not risp:
            if not (not user_bat and sit["pitches"] >= 95 and not self.league):
                return []
        if user_bat:
            if not risp and not (sit["can_steal"] and sit["inning"] >= 7):
                return []
            opts = [["hit", "강공"]]
            if sit["can_bunt"]:
                opts.append(["bunt", "번트"])
            if sit["can_steal"]:
                opts.append(["steal", "도루"])
            return opts if len(opts) > 1 else []
        if not risp and sit["pitches"] < 95:
            return []
        opts = [["stay", "그대로"]]
        if not sit["bases"][0]:
            opts.append(["ibb", "고의사구"])
        for p in sit["relievers"][:4]:
            opts.append(["change:" + p["id"], "교체: " + p["name"]])
        return opts if len(opts) > 1 else []

    def take(self) -> list[dict]:
        out, self.events = self.events, []
        return out


class LiveWeek:
    """One week played in a worker thread, paused at the watcher's decisions."""

    def __init__(self, engine: Engine, stops: bool = True):
        self.engine = engine
        self.watcher = LiveWatcher(engine, stops)
        self.done = False
        engine.game_observer = self.watcher
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        # Detach the watcher before reporting back: the client saves right after,
        # and the watcher (queues, locks) cannot be pickled.
        try:
            report = self.engine.advance_week()
            self.engine.game_observer = None
            self.watcher.to_client.put(("done", report))
        except Exception as e:   # surface engine errors to the client
            self.engine.game_observer = None
            self.watcher.to_client.put(("error", e))

    def wait(self) -> tuple[str, Any]:
        """('decision', situation) or ('done', WeekReport). Raises engine errors."""
        kind, payload = self.watcher.to_client.get()
        if kind == "error":
            self.done = True
            raise payload
        self.done = kind == "done"
        return kind, payload

    def answer(self, choice: str | None) -> None:
        self.watcher.from_client.put(choice)
