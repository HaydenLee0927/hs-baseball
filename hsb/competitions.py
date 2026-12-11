"""Leagues and knockout tournaments."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable

from .game import GameResult, play_game
from .team import Team

# A function that plays one game. The season passes one that adds tactics.
PlayFn = Callable[[Team, Team, int, bool], GameResult]


def round_robin_rounds(teams: list[Team]) -> list[list[tuple[Team, Team]]]:
    """Circle-method schedule: every team plays every other team once.

    Returns a list of rounds; each round is a list of (home, away) pairs.
    With an odd number of teams one team sits out each round.
    """
    ts: list[Team | None] = list(teams)
    if len(ts) % 2:
        ts.append(None)
    n = len(ts)
    rounds = []
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = ts[i], ts[n - 1 - i]
            if a is not None and b is not None:
                pairs.append((a, b) if r % 2 == 0 else (b, a))
        rounds.append(pairs)
        ts = [ts[0], ts[-1]] + ts[1:-1]      # rotate everyone but the first
    return rounds


@dataclass
class Record:
    w: int = 0
    l: int = 0
    t: int = 0
    rs: int = 0
    ra: int = 0

    @property
    def pct(self) -> float:
        g = self.w + self.l + self.t
        return (self.w + 0.5 * self.t) / g if g else 0.0


@dataclass
class Standings:
    records: dict[str, Record] = field(default_factory=dict)

    def add(self, g: GameResult) -> None:
        home = self.records.setdefault(g.home_id, Record())
        away = self.records.setdefault(g.away_id, Record())
        home.rs += g.home_runs
        home.ra += g.away_runs
        away.rs += g.away_runs
        away.ra += g.home_runs
        if g.winner_id is None:
            home.t += 1
            away.t += 1
        elif g.winner_id == g.home_id:
            home.w += 1
            away.l += 1
        else:
            away.w += 1
            home.l += 1

    def order(self, team_ids: list[str]) -> list[str]:
        """Team ids best first: win pct, then run difference."""
        def key(tid: str):
            r = self.records.get(tid, Record())
            return (r.pct, r.rs - r.ra)
        return sorted(team_ids, key=key, reverse=True)


@dataclass
class KnockoutResult:
    name: str
    champion: Team
    runner_up: Team
    games: list[GameResult]
    rounds_reached: dict[str, int]     # team id -> rounds won (champion = len(rounds))


def bracket_order(n: int) -> list[int]:
    """Standard seeding so seeds 1 and 2 can only meet in the final."""
    order = [0]
    while len(order) < n:
        size = len(order) * 2
        order = [x for s in order for x in (s, size - 1 - s)]
    return order


def run_knockout(name: str, seeded: list[Team], start_day: int, play: PlayFn,
                 days_between_rounds: int = 1) -> KnockoutResult:
    """Single elimination. `seeded` is best seed first; byes go to top seeds."""
    size = 1
    while size < len(seeded):
        size *= 2
    slots: list[Team | None] = [None] * size
    for slot, seed in enumerate(bracket_order(size)):
        if seed < len(seeded):
            slots[slot] = seeded[seed]
    alive = slots
    games: list[GameResult] = []
    reached = {t.id: 0 for t in seeded}
    day = start_day
    runner_up = None
    while len(alive) > 1:
        nxt: list[Team | None] = []
        for a, b in zip(alive[::2], alive[1::2]):
            if a is None or b is None:
                nxt.append(a or b)            # bye
                continue
            g = play(a, b, day, False)
            games.append(g)
            winner = a if g.winner_id == a.id else b
            loser = b if winner is a else a
            nxt.append(winner)
            if len(alive) == 2:
                runner_up = loser
        for t in nxt:
            if t is not None:
                reached[t.id] += 1
        alive = nxt
        day += days_between_rounds
    champion = alive[0]
    assert champion is not None
    return KnockoutResult(name, champion, runner_up or champion, games, reached)


def simple_play(rng: random.Random) -> PlayFn:
    """A PlayFn without tactics, for tests and quick scripts."""
    def play(home: Team, away: Team, day: int, allow_tie: bool) -> GameResult:
        return play_game(home, away, rng, day=day, allow_tie=allow_tie)
    return play
