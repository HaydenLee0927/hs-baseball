"""Pitching staff management: roles, the manager's plan, and the head coach.

The manager decides who pitches: each pitcher's role, the starter order,
the bullpen order, pitch-count targets, and two guidelines (when to pull a
pitcher who is getting hit, and whether the ace may start weekend league
games). The engine only enforces the rules (pitch limit, rest days) and
follows the plan. During a game the head coach (수석코치) applies the plan.

AI schools, and a user who has not set a plan, get `auto_plan()`.

In-game decision stops (bases loaded, top of the order, ...) are not built
yet: the head coach always follows the guidelines for now.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from . import rules

if TYPE_CHECKING:
    from .player import Player
    from .team import Team

ROLES = ("starter", "long", "setup", "closer")

DEFAULT_TARGET = {"starter": 100, "long": 60, "setup": 30, "closer": 25}

# Fatigue from warming up in the bullpen without entering (불펜 몸풀기).
WARMUP_FATIGUE = 2.0
WARMUP_PITCHERS = 3      # how many bullpen arms get loose each game

# Pull a pitcher once his tired factor (game.tired_factor) falls below this.
TIRED_PULL = 0.75


@dataclass
class PitchingPlan:
    roles: dict[str, str] = field(default_factory=dict)        # player id -> role
    rotation: list[str] = field(default_factory=list)          # starters, first choice first
    bullpen: list[str] = field(default_factory=list)           # relievers, first choice first
    pitch_targets: dict[str, int] = field(default_factory=dict)  # player id -> planned max
    hook_runs: int = 4              # pull a pitcher once he has allowed this many runs
    ace_in_league: bool = True      # may the first starter start weekend league games?
    next_starter: str | None = None  # one-game override, used once and then cleared

    def role(self, pid: str) -> str | None:
        return self.roles.get(pid)

    def target(self, pid: str) -> int:
        t = self.pitch_targets.get(pid, DEFAULT_TARGET.get(self.roles.get(pid, ""), 80))
        return min(t, rules.PITCH_LIMIT_PER_DAY)


def auto_plan(team: "Team") -> PitchingPlan:
    """What a sensible head coach would set: best three start, the rest relieve."""
    # A pitcher promised a starting spot (scouting) goes into the rotation.
    arms = sorted((p for p in team.roster if p.is_pitcher),
                  key=lambda p: (p.id not in team.promised, -p.pitching_rating()))
    plan = PitchingPlan()
    for i, p in enumerate(arms):
        role = "starter" if i < 3 else "closer" if i == 3 else "setup" if i == 4 else "long"
        plan.roles[p.id] = role
        (plan.rotation if role == "starter" else plan.bullpen).append(p.id)
    return plan


def _usable(team: "Team", day: int, ids: list[str], used: set[str]) -> list["Player"]:
    ok = {p.id: p for p in team.pitchers_for(day) if p.id not in used}
    return [ok[i] for i in ids if i in ok]


def choose_starter(team: "Team", plan: PitchingPlan, day: int, league: bool) -> "Player":
    """First available pitcher in the plan's order. Rest-week players go last
    (pitchers_for already sorts them last), the rest rule is never broken."""
    if plan.next_starter:
        pick = _usable(team, day, [plan.next_starter], set())
        plan.next_starter = None
        if pick:
            return pick[0]
    order = list(plan.rotation)
    if league and not plan.ace_in_league and order:
        order = order[1:] + order[:1]          # ace only if nobody else can
    candidates = _usable(team, day, order, set())
    rested = [p for p in candidates if not p.resting]
    if rested or candidates:
        return (rested or candidates)[0]
    # Nobody from the rotation: any legal pitcher, then a position player.
    anyone = team.pitchers_for(day) or team.emergency_pitchers(day) or team.roster
    return anyone[0]


def choose_reliever(team: "Team", plan: PitchingPlan, day: int, used: set[str],
                    inning: int, lead: int) -> "Player | None":
    """Pick by situation: closer for a late save, setup late, long relief early."""
    pen = _usable(team, day, plan.bullpen, used)
    by_role = lambda r: [p for p in pen if plan.role(p.id) == r and not p.resting]
    if inning >= rules.REGULATION_INNINGS and 0 < lead <= 3 and by_role("closer"):
        return by_role("closer")[0]
    if inning >= 7 and by_role("setup"):
        return by_role("setup")[0]
    if inning < 6 and by_role("long"):
        return by_role("long")[0]
    rested = [p for p in pen if not p.resting and plan.role(p.id) != "closer"]
    if rested or pen:
        return (rested or pen)[0]
    # Bullpen empty: spare starters, then anyone legal.
    rest = [p for p in team.pitchers_for(day) if p.id not in used]
    return rest[0] if rest else None


def should_pull(plan: PitchingPlan, p: "Player", pitches: int, runs: int, tired: float,
                tired_pull: float = TIRED_PULL) -> bool:
    return (pitches >= plan.target(p.id) or runs >= plan.hook_runs or tired < tired_pull)


def warmup_arms(team: "Team", plan: PitchingPlan, day: int, used: set[str]) -> list["Player"]:
    """Relievers who got loose but never entered: they pay a little fatigue."""
    return _usable(team, day, plan.bullpen, used)[:WARMUP_PITCHERS]
