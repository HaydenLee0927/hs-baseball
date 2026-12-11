"""Example legend seeds.

PLACEHOLDERS: names and traits are invented here only to exercise the hook.
The real list comes from the legend-recruit design.
"""
from __future__ import annotations

from .hooks import LegendSeed

EXAMPLE_SEEDS = [
    LegendSeed("L001", "강태산", "P", "R", "R", "영남권", first_year_offset=0,
               con={"height_final_cm": 191.0, "frame": 0.9, "potential": 0.98,
                    "spin_tendency": -0.7, "growth_type": "late"}),
    LegendSeed("L002", "윤하람", "P", "L", "L", "경인권", first_year_offset=1,
               con={"height_final_cm": 178.0, "command_talent": 0.97, "potential": 0.92,
                    "spin_tendency": 0.8}),
    LegendSeed("L003", "서도겸", "SS", "R", "L", "호남·제주권", first_year_offset=0,
               con={"eye_talent": 0.95, "potential": 0.96, "frame": 0.4}),
]
