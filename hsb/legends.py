"""Legend seeds: "this world's superstars", the same in every save.

The list lives in data/legends.json, one line per legend. Names are fully
original (no real-player parodies). Identity, values, arm slot and the growth
constitution are fixed; the exact middle school and enrollment year inside
the window change from save to save (scouting.MapScouting).

About three legends enroll per class nationwide, one of them elite, as in the
design report ("레전드 수와 흐름"). Values (가치관) decide which offers work:
    playing_time  출전 기회형   prestige  명문 지향형   hometown  고향형
    coach_trust   지도자 신뢰형 academics 학업 병행형
"""
from __future__ import annotations

import json
from pathlib import Path

from .hooks import LegendSeed

DATA_PATH = Path(__file__).with_name("data") / "legends.json"


def load_seeds(path: str | Path = DATA_PATH) -> list[LegendSeed]:
    with open(path, encoding="utf-8") as f:
        rows = json.load(f)["legends"]
    return [LegendSeed(r["id"], r["name"], r["position"], r["throws"], r["bats"], r["region"],
                       r["first_year_offset"], r.get("window", 2), con=r.get("con", {}),
                       values=r.get("values", "playing_time"), elite=r.get("elite", False),
                       arm_slot=r.get("arm_slot"))
            for r in rows]


LEGEND_SEEDS = load_seeds()

# Kept for older imports.
EXAMPLE_SEEDS = LEGEND_SEEDS
