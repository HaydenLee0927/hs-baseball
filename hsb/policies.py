"""Training policies: who decides each player's weekly assignment.

The human manager's choices come from the UI. AI schools, and the batch
runner, use a policy object instead. Any class with a `choose` method works.
"""
from __future__ import annotations

import copy
from typing import Protocol, Sequence

from .player import Player
from .training import Assignment, max_pitches


class TrainingPolicy(Protocol):
    def choose(self, p: Player, week_of_year: int) -> Assignment: ...


class FixedRotation:
    """Cycle through a fixed list of drills. This is 'the formula'."""

    def __init__(self, plan: Sequence[str], rest_above: float = 60.0, intensity: str = "normal"):
        self.plan = list(plan)
        self.rest_above = rest_above
        self.intensity = intensity

    def choose(self, p: Player, week_of_year: int) -> Assignment:
        if p.fatigue >= self.rest_above:
            return Assignment("rest")
        return Assignment(self.plan[week_of_year % len(self.plan)], self.intensity)


# How much one point of each rating is worth to a player of this type.
PITCHER_VALUE = {"velocity": 1.6, "stuff": 1.0, "control": 1.1, "pitch": 1.0, "stamina": 0.8}
HITTER_VALUE = {"contact": 1.0, "power": 0.9, "eye": 0.7, "speed": 0.5, "fielding": 0.6}


class AdaptiveCoach:
    """A reasonable AI coach: works on whatever has the most room left.

    It looks at hidden caps, so it plays like a coach who already knows his
    players well. It is the yardstick for "does fitting the plan to the
    player beat a fixed formula?".
    """

    def __init__(self, rest_above: float = 60.0):
        self.rest_above = rest_above

    def choose(self, p: Player, week_of_year: int) -> Assignment:
        if p.fatigue >= self.rest_above:
            return Assignment("rest")
        if p.is_pitcher:
            room = {
                "velocity": (p.velocity_cap() - p.velocity) * 3.0,   # km/h count more than points
                "stuff": p.stuff_cap() - p.stuff,
                "control": p.control_cap() - p.control,
                "stamina": p.stamina_cap() - p.stamina,
                "pitch": self._pitch_room(p),
            }
            values = PITCHER_VALUE
        else:
            room = {r: p.cap(r) - getattr(p, r) for r in HITTER_VALUE}
            values = HITTER_VALUE
        focus = max(room, key=lambda k: room[k] * values[k])
        # Strength raises the velocity/power caps; use it when the cap is the wall.
        if p.is_pitcher and focus == "velocity" and p.velocity_cap() - p.velocity < 2:
            focus = "strength"
        return Assignment(focus)

    @staticmethod
    def _pitch_room(p: Player) -> float:
        """Room on the pitch that training.pick_pitch would work on."""
        owned = sorted(p.pitches, key=lambda k: -p.pitches[k])
        if owned and p.pitches[owned[0]] < 0.7 * p.pitch_cap(owned[0]):
            k = owned[0]
            return (p.pitch_cap(k) - p.pitches[k]) * p.pitch_learn_rate(k)
        if len(owned) < max_pitches(p):
            return 30.0
        return max(((p.pitch_cap(k) - p.pitches[k]) * p.pitch_learn_rate(k) for k in owned), default=0.0)


# ---------------------------------------------------------------- auto training
# The head coach's training philosophy (육성 철학) for auto training: how much
# each drill is worth to him. "strength" means weight-room work.
PHILOSOPHIES: dict[str, dict[str, dict[str, float]]] = {
    "velocity": {      # 구속파: arm speed and bat speed
        "pitcher": {"velocity": 2.5, "strength": 1.2, "stuff": 1.0, "control": 0.4, "pitch": 0.5, "stamina": 0.3},
        "hitter": {"power": 2.0, "speed": 1.6, "strength": 1.0, "contact": 0.5, "eye": 0.3, "fielding": 0.3},
    },
    "control": {       # 제구파: command and the strike zone
        "pitcher": {"control": 2.2, "pitch": 1.4, "velocity": 0.6, "stuff": 0.6, "stamina": 0.5, "strength": 0.2},
        "hitter": {"eye": 2.0, "contact": 1.8, "power": 0.4, "speed": 0.3, "fielding": 0.4, "strength": 0.2},
    },
    "fundamentals": {  # 기본기파: stamina, defense and contact
        "pitcher": {"control": 1.3, "stamina": 1.3, "velocity": 1.0, "stuff": 1.0, "pitch": 0.8, "strength": 0.5},
        "hitter": {"fielding": 2.0, "contact": 1.5, "speed": 1.0, "eye": 0.7, "power": 0.4, "strength": 0.3},
    },
    "strength": {      # 근력파: weight room first
        "pitcher": {"strength": 2.0, "velocity": 1.6, "stuff": 1.3, "stamina": 0.8, "control": 0.4, "pitch": 0.4},
        "hitter": {"strength": 2.0, "power": 2.0, "contact": 0.6, "speed": 0.2, "eye": 0.3, "fielding": 0.3},
    },
}


# Share of the philosophy in an auto plan; the rest is a balanced plan (all 1.0).
# Lower = a mismatched coach does less damage.
PHILOSOPHY_SHARE = {"pitcher": 0.15, "hitter": 0.28}

# What the coach assumes about a trait nobody has scouted yet.
AVERAGE_TRAITS = {"growth_type": "normal", "frame": 0.5, "spin_tendency": 0.0,
                  "command_talent": 0.5, "eye_talent": 0.5, "durability": 0.6, "potential": 0.5,
                  "speed_talent": 0.5, "pull_tendency": 0.0}


class AutoCoach:
    """Auto training (자동 육성) for the user's school: good, never the best.

    It follows one philosophy instead of fitting each player, sees only the
    traits in `p.known_traits` (everything else is assumed average), never
    trains hard, and reacts to fatigue a few weeks late. The target is about
    75-85% of the growth a careful manager gets (measured by `batch formula`).
    """

    LAG_WEEKS = 2
    HITTER_PLAN_WEEKS = 4  # a hitter's drill is re-planned once a month, not weekly
    REST_ABOVE = 60.0
    SAFETY_REST = 85.0     # never pushes an exhausted player (no overuse)

    def __init__(self, philosophy: str = "fundamentals"):
        if philosophy not in PHILOSOPHIES:
            raise ValueError(f"unknown philosophy {philosophy!r}")
        self.philosophy = philosophy
        self._fatigue_seen: dict[str, list[tuple[int, float]]] = {}   # id -> (week, fatigue)
        self._hitter_plan: dict[str, tuple[str, int, int]] = {}      # id -> (focus, weeks used, last week)

    def believed(self, p: Player) -> Player:
        """A copy of the player with unscouted traits replaced by averages."""
        con = copy.copy(p.con)
        for k, v in AVERAGE_TRAITS.items():
            if k not in p.known_traits:
                setattr(con, k, v)
        if "height_final_cm" not in p.known_traits:
            con.height_final_cm = max(p.height_cm, 180.0)
        q = copy.copy(p)
        q.con = con
        return q

    def choose(self, p: Player, week_of_year: int) -> Assignment:
        seen = self._fatigue_seen.setdefault(p.id, [])
        if not seen or seen[-1][0] != week_of_year:   # a UI may ask twice in one week
            seen.append((week_of_year, p.fatigue))
            del seen[:-(self.LAG_WEEKS + 1)]
        lagged = seen[0][1]                    # what he noticed a couple of weeks ago
        if lagged >= self.REST_ABOVE or p.fatigue >= self.SAFETY_REST:
            return Assignment("rest")
        if not p.is_pitcher and p.id in self._hitter_plan:
            focus, used, last = self._hitter_plan[p.id]
            if last != week_of_year:
                used += 1
            if used < self.HITTER_PLAN_WEEKS:
                self._hitter_plan[p.id] = (focus, used, week_of_year)
                return Assignment(focus)
        b = self.believed(p)
        weights = PHILOSOPHIES[self.philosophy]["pitcher" if p.is_pitcher else "hitter"]
        share = PHILOSOPHY_SHARE["pitcher" if p.is_pitcher else "hitter"]
        weights = {k: share * w + (1 - share) * 1.0 for k, w in weights.items()}
        room: dict[str, float] = {}
        for drill in weights:
            if drill == "velocity":
                room[drill] = (b.velocity_cap() - b.velocity) * 3.0
            elif drill == "pitch":
                room[drill] = AdaptiveCoach._pitch_room(b)
            elif drill == "strength":
                limit = 62 + (b.height_cm - 170) * 0.8 + 18 * b.con.frame
                room[drill] = max(0.0, limit - b.weight_kg) * 2.0
            else:
                room[drill] = b.cap(drill) - getattr(b, drill)
        focus = max(room, key=lambda k: room[k] * weights[k])
        if not p.is_pitcher:
            self._hitter_plan[p.id] = (focus, 0, week_of_year)
        pitch = None
        if focus == "pitch":
            # Without a scouted arm action he just polishes what the kid already throws.
            pitch = max(p.pitches, key=p.pitches.get) if p.pitches and "spin_tendency" not in p.known_traits else None
        return Assignment(focus, "normal", pitch)
