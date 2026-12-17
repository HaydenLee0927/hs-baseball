"""Legend seeds: "this world's superstars", the same in every save.

Most legends are RNG-generated per class (generated_seeds) with a high
average ceiling, so they never run out. A handful of hand-written ones in
data/legends.json are homages to real KBO players: original names, but stat
profile, form and growth constitution modelled on the player. Fixed: identity,
values, arm slot, constitution; the middle school and enrollment year inside
the window change from save to save (scouting.MapScouting).

About three legends enroll per class nationwide, one of them elite, as in the
design report ("레전드 수와 흐름"). Values (가치관) decide which offers work:
    playing_time  출전 기회형   prestige  명문 지향형   hometown  고향형
    coach_trust   지도자 신뢰형 academics 학업 병행형
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from .hooks import LegendSeed
from .player import ARM_SLOT_WEIGHTS, ARM_SLOTS, LEFTY_PITCHER_SHARE, SURNAMES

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

PER_CLASS = 3

# Given names for generated legends: rarer than player.GIVEN, so a legend
# still sounds like one. Hand-written legends' full names are never reused.
LEGEND_GIVEN = ["가빈", "강율", "겨레", "늘봄", "다솔", "단비", "담헌", "도운", "라온", "류하",
                "무진", "미르", "범준", "벼리", "비오", "빛찬", "산들", "새한", "서율", "선율",
                "솔찬", "시안", "아론", "여름", "예찬", "온새", "율", "은결", "이든", "재희",
                "주안", "지율", "찬솔", "태하", "푸름", "하성", "한빛", "해찬", "현무", "휘"]
REGIONS = ("경인권", "영남권", "호남·제주권", "충청·강원권")
VALUES = ("playing_time", "prestige", "hometown", "coach_trust", "academics")
ELITE_POSITIONS = ("P", "P", "P", "SS", "C", "CF", "3B")
POSITION_WEIGHTS = {"P": 29, "SS": 9, "C": 8, "CF": 7, "1B": 5, "2B": 5, "3B": 5, "RF": 4, "LF": 3}
_WRITTEN_NAMES = {s.name for s in LEGEND_SEEDS}


def generated_seeds(offset: int) -> list[LegendSeed]:
    """Generated legends for a class: one elite, then two more (scouting
    trims them to fit around the homage legends who arrive that year). They depend on the class offset only, not on the save, so like the
    hand-written ones they are the same superstars in every save."""
    rng = random.Random(f"legend-gen:{offset}")
    out: list[LegendSeed] = []
    for k in range(PER_CLASS):
        elite = k == 0
        while True:
            name = rng.choice(SURNAMES) + rng.choice(LEGEND_GIVEN)
            if name not in _WRITTEN_NAMES and name not in {s.name for s in out}:
                break
        pos = (rng.choice(ELITE_POSITIONS) if elite
               else rng.choices(list(POSITION_WEIGHTS), weights=list(POSITION_WEIGHTS.values()))[0])
        throws = "L" if rng.random() < (LEFTY_PITCHER_SHARE if pos == "P" else 0.15 if pos in ("LF", "RF") else 0.0) else "R"
        bats = "L" if throws == "L" or rng.random() < 0.35 else "R"
        # Mean well above a normal prospect's; the spread keeps legends uneven.
        con: dict[str, float | str] = {"potential": round(
            min(0.99, max(0.93, rng.gauss(0.965, 0.015))) if elite
            else min(0.96, max(0.8, rng.gauss(0.91, 0.03))), 2)}
        if pos == "P":
            con.update(rng.choice([
                {"height_final_cm": round(rng.uniform(186, 193)), "frame": 0.9},     # power arm
                {"command_talent": round(rng.uniform(0.93, 0.99), 2)},              # pinpoint
                {"spin_tendency": rng.choice([-0.8, 0.8]), "frame": 0.75},          # spin
            ]))
            arm_slot = rng.choices(ARM_SLOTS, weights=ARM_SLOT_WEIGHTS[throws])[0]
        else:
            con.update(rng.choice([
                {"eye_talent": round(rng.uniform(0.9, 0.97), 2), "speed_talent": 0.85},  # table setter
                {"frame": 0.95, "pull_tendency": 0.7},                                    # slugger
                {"speed_talent": round(rng.uniform(0.93, 0.98), 2), "durability": 0.85},  # legs, glove
            ]))
            arm_slot = None
        out.append(LegendSeed(f"G{offset:03d}{k}", name, pos, throws, bats, rng.choice(REGIONS),
                              offset, 1, con=con, values=rng.choice(VALUES), elite=elite,
                              arm_slot=arm_slot))
    return out


# Kept for older imports.
EXAMPLE_SEEDS = LEGEND_SEEDS
