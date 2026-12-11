"""Training policies: who decides each player's weekly assignment.

The human manager's choices come from the UI. AI schools, and the batch
runner, use a policy object instead. Any class with a `choose` method works.
"""
from __future__ import annotations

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
