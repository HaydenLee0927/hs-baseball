"""One plate appearance: pitcher vs batter -> outcome.

Outcome probabilities start from rough high-school baselines and shift with
the matchup. Every adjustment is centred on league-average inputs (CENTRE),
so an average pitcher vs an average hitter gives roughly the BASE rates.
Re-measure CENTRE with `python -m hsb.batch calibrate` after changing growth.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from .player import Player

# PLACEHOLDER per-PA baselines for an average matchup. Compare with real
# Korean high-school stats and tune.
BASE = {"K": 0.19, "BB": 0.095, "HBP": 0.025, "1B": 0.166, "2B": 0.045, "3B": 0.01, "HR": 0.0045}

# League-average inputs, usage-weighted (measured with `batch calibrate`).
# Pitcher inputs come from Player.pitching_profile(); hitter inputs are ratings.
CENTRE = {"miss": 42.8, "command": 41.9, "weak": 34.1,
          "contact": 52.5, "power": 47.4, "eye": 47.9, "speed": 50.9, "defense": 46.8}

# Hits taken away per PA for each point of team defense above average.
DEFENSE_HIT_COEF = 0.0025

OUTCOMES = ("K", "BB", "HBP", "1B", "2B", "3B", "HR", "OUT")
HITS = ("1B", "2B", "3B", "HR")

# Pitching approach chosen by the defensive team's tactics (see hooks.OpponentAI).
# Each entry multiplies outcome weights.
APPROACHES: dict[str, dict[str, float]] = {
    "normal": {},
    # Pound the zone: fewer walks, more balls in play and hard contact.
    "attack": {"BB": 0.8, "HBP": 0.9, "1B": 1.04, "2B": 1.06, "HR": 1.12},
    # Work the corners vs a power lineup: more walks, fewer extra-base hits.
    "careful": {"BB": 1.25, "K": 1.03, "2B": 0.9, "HR": 0.72},
    # Pitch around one scouted slugger (rivals.py): nothing good to hit, many walks.
    "around": {"BB": 1.6, "1B": 0.85, "2B": 0.75, "3B": 0.8, "HR": 0.5},
}


# How strongly the platoon split applies for each arm slot.
PLATOON_BY_SLOT = {"over": 1.0, "three_quarter": 1.0, "side": 2.0, "under": 2.5}


@dataclass
class PAContext:
    """Everything about the moment that is not the two players."""

    tired: float = 1.0          # pitcher's effectiveness multiplier (1 = fresh)
    defense: float = 45.0       # average fielding of the defense
    approach: str = "normal"


def outcome_weights(pitcher: Player, batter: Player, ctx: PAContext) -> dict[str, float]:
    prof = pitcher.pitching_profile()
    miss = prof.miss * ctx.tired
    ctrl = prof.command * ctx.tired
    weak = prof.weak_contact * ctx.tired

    c = CENTRE
    k_adj = (miss - c["miss"]) * 0.0045 - (batter.contact - c["contact"]) * 0.0030
    bb_adj = -(ctrl - c["command"]) * 0.0020 + (batter.eye - c["eye"]) * 0.0018
    # Hard contact (power) also turns some outs into hits, not only into homers.
    hit_adj = ((batter.contact - c["contact"]) * 0.0024 + (batter.power - c["power"]) * 0.0007
               - (weak - c["weak"]) * 0.0030
               - (ctx.defense - c["defense"]) * DEFENSE_HIT_COEF)
    pow_adj = (batter.power - c["power"]) * 0.022 - (weak - c["weak"]) * 0.015
    # Platoon: same-side matchups favor the pitcher a little.
    platoon = 0.01 if pitcher.throws == batter.bats else -0.005
    platoon *= PLATOON_BY_SLOT[pitcher.arm_slot]

    w = {
        "K": max(0.03, BASE["K"] + k_adj + platoon),
        "BB": max(0.02, BASE["BB"] + bb_adj),
        "HBP": BASE["HBP"] * max(0.3, 1.5 - ctrl / 100),
        # Fast runners beat out some grounders (infield hits).
        "1B": max(0.06, BASE["1B"] + hit_adj - platoon + (batter.speed - c["speed"]) * 0.0006),
        "2B": max(0.01, BASE["2B"] * (1 + pow_adj * 0.9)),
        "3B": BASE["3B"] * (0.5 + batter.speed / 60),
        "HR": max(0.001, BASE["HR"] * max(0.1, 1 + pow_adj) ** 2),
    }
    for k, m in APPROACHES[ctx.approach].items():
        w[k] *= m
    w["OUT"] = max(0.2, 1 - sum(w.values()))
    return w


def pitches_for(outcome: str, rng: random.Random) -> int:
    """Rough pitch count for a plate appearance with this outcome."""
    if outcome == "K":
        return rng.randint(3, 7)
    if outcome == "BB":
        return rng.randint(4, 8)
    return rng.randint(1, 6)


def plate_appearance(pitcher: Player, batter: Player, ctx: PAContext,
                     rng: random.Random) -> tuple[str, int]:
    """Returns (outcome, pitches thrown)."""
    w = outcome_weights(pitcher, batter, ctx)
    outcome = rng.choices(OUTCOMES, weights=[w[o] for o in OUTCOMES])[0]
    return outcome, pitches_for(outcome, rng)
