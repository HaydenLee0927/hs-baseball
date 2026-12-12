"""Legend seeds: "this world's superstars", the same in every save.

Names are fully original (no real-player parodies). Identity, values and
the growth constitution are fixed; the exact middle school and enrollment
year inside the window change from save to save (scouting.MapScouting).

About three legends enroll per class nationwide, one of them elite, as in the
design report ("레전드 수와 흐름"). Values (가치관) decide which offers work:
    playing_time  출전 기회형   prestige  명문 지향형   hometown  고향형
    coach_trust   지도자 신뢰형 academics 학업 병행형
"""
from __future__ import annotations

from .hooks import LegendSeed

S = LegendSeed

LEGEND_SEEDS = [
    # window 1 (offset 0)
    S("L001", "강태산", "P", "R", "R", "영남권", 0, 2, elite=True, values="prestige",
      con={"height_final_cm": 191.0, "frame": 0.9, "potential": 0.99, "spin_tendency": -0.7,
           "growth_type": "late"}),
    S("L002", "서도겸", "SS", "R", "L", "호남·제주권", 0, 2, values="playing_time",
      con={"eye_talent": 0.95, "potential": 0.94, "frame": 0.4, "speed_talent": 0.9}),
    S("L003", "문가람", "C", "R", "R", "충청·강원권", 0, 2, values="hometown",
      con={"potential": 0.92, "frame": 0.8, "durability": 0.9}),
    # window 2 (offset 1)
    S("L004", "윤하람", "P", "L", "L", "경인권", 1, 2, elite=True, values="coach_trust",
      con={"height_final_cm": 180.0, "command_talent": 0.98, "potential": 0.97, "spin_tendency": 0.8}),
    S("L005", "백승우", "CF", "L", "L", "영남권", 1, 2, values="playing_time",
      con={"potential": 0.93, "speed_talent": 0.97, "pull_tendency": -0.6}),
    S("L006", "도해솔", "1B", "R", "R", "경인권", 1, 2, values="academics",
      con={"potential": 0.92, "frame": 0.95, "pull_tendency": 0.8, "height_final_cm": 188.0}),
    # window 3 (offset 2)
    S("L007", "차온결", "P", "R", "R", "호남·제주권", 2, 2, elite=True, values="hometown",
      con={"height_final_cm": 186.0, "frame": 0.75, "potential": 0.98, "spin_tendency": 0.6,
           "command_talent": 0.8}),
    S("L008", "남궁별", "2B", "R", "L", "충청·강원권", 2, 2, values="coach_trust",
      con={"potential": 0.91, "eye_talent": 0.9, "speed_talent": 0.8}),
    S("L009", "주시헌", "P", "L", "L", "영남권", 2, 2, values="playing_time",
      con={"height_final_cm": 183.0, "potential": 0.92, "spin_tendency": -0.9,
           "growth_type": "early"}),
    # window 4 (offset 3)
    S("L010", "하로운", "3B", "R", "R", "경인권", 3, 2, elite=True, values="prestige",
      con={"potential": 0.98, "frame": 0.9, "pull_tendency": 0.5, "eye_talent": 0.85}),
    S("L011", "권이안", "P", "R", "R", "충청·강원권", 3, 2, values="academics",
      con={"height_final_cm": 189.0, "potential": 0.92, "command_talent": 0.9, "spin_tendency": 0.2}),
    S("L012", "엄다온", "RF", "L", "R", "호남·제주권", 3, 2, values="hometown",
      con={"potential": 0.91, "frame": 0.7, "speed_talent": 0.75}),
    # window 5 (offset 4)
    S("L013", "류태오", "P", "L", "L", "경인권", 4, 2, elite=True, values="playing_time",
      con={"height_final_cm": 187.0, "frame": 0.85, "potential": 0.99, "spin_tendency": -0.5,
           "growth_type": "late"}),
    S("L014", "탁윤슬", "SS", "R", "R", "영남권", 4, 2, values="coach_trust",
      con={"potential": 0.93, "speed_talent": 0.85, "eye_talent": 0.8}),
    S("L015", "변마루", "C", "R", "L", "충청·강원권", 4, 2, values="prestige",
      con={"potential": 0.91, "eye_talent": 0.92, "durability": 0.85}),
]

# Kept for older imports.
EXAMPLE_SEEDS = LEGEND_SEEDS
