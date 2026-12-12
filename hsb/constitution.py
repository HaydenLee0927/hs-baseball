"""A player's hidden 'constitution' (성장 체질).

These traits never show up as numbers on the player card. They decide how
fast each rating grows and where it tops out, so the best training order is
different for different players. A scouting layer (see hooks.py) decides how
much of this the manager gets to see.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

GROWTH_TYPES = ("early", "normal", "late")


@dataclass
class Constitution:
    growth_type: str          # "early", "normal" or "late" bloomer
    height_final_cm: float    # adult height the body is heading toward
    frame: float              # 0-1: how much muscle the frame can carry
    spin_tendency: float      # -1 strong supinator (외회전) ... +1 strong pronator (내회전)
    command_talent: float     # 0-1: innate ceiling for control
    eye_talent: float         # 0-1: innate ceiling for plate discipline
    durability: float         # 0-1: resistance to injury from hard work
    potential: float          # 0-1: overall ceiling multiplier
    speed_talent: float = 0.5   # 0-1: fast-twitch legs; ceiling for speed
    pull_tendency: float = 0.0  # -1 spray/opposite-field (밀어치기) ... +1 pull (당겨치기)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def roll_constitution(rng: random.Random, quality: float = 0.5) -> Constitution:
    """Roll a random constitution.

    quality (0-1) shifts potential upward. Schools with a better reputation
    attract better recruits, so they pass a higher quality.
    """
    potential = _clamp(rng.betavariate(2 + 3 * quality, 5 - 2 * quality), 0.05, 1.0)
    return Constitution(
        growth_type=rng.choices(GROWTH_TYPES, weights=[25, 50, 25])[0],
        height_final_cm=rng.gauss(180, 5.5),
        frame=rng.random(),
        spin_tendency=_clamp(rng.gauss(0, 0.5), -1.0, 1.0),
        command_talent=rng.betavariate(2.2, 2.2),
        eye_talent=rng.betavariate(2.2, 2.2),
        durability=rng.betavariate(3, 2),
        potential=potential,
        speed_talent=rng.betavariate(2, 2),
        pull_tendency=_clamp(rng.gauss(0, 0.5), -1.0, 1.0),
    )


def spin_label(c: Constitution) -> str:
    """Human-readable spin tendency, for debug output and tests."""
    if c.spin_tendency < -0.3:
        return "supinator"
    if c.spin_tendency > 0.3:
        return "pronator"
    return "neutral"
