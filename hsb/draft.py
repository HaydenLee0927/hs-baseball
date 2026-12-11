"""The fall draft for third-years.

Kept light on purpose: pro careers are a draft slot and yearly lines only.
Pro scouts see current ability plus a fuzzy read on upside.
"""
from __future__ import annotations

import random

from .player import Player

PRO_TEAMS = 10      # one pick per pro team per round
DRAFT_SHARE = 0.12  # share of this world's seniors who get drafted (tuning knob)


def pro_value(p: Player, rng: random.Random) -> float:
    upside = 18 * p.con.potential + (6 if p.con.growth_type == "late" else 0)
    velo_bonus = max(0.0, p.velocity - 140) * 0.8 if p.is_pitcher else 0.0
    return p.overall() + upside + velo_bonus + rng.gauss(0, 4)


def run_draft(seniors: list[Player], rng: random.Random) -> dict[str, tuple[int, int]]:
    """Returns player id -> (round, overall pick) for drafted players."""
    ranked = sorted(seniors, key=lambda p: pro_value(p, rng), reverse=True)
    n = round(len(seniors) * DRAFT_SHARE)
    return {p.id: (i // PRO_TEAMS + 1, i + 1) for i, p in enumerate(ranked[:n])}
