"""The school-year calendar, one entry per week.

The Korean school year starts in March, so week 0 is the first week of March
and graduation falls in February. Tournament names are invented for this
world (real tournament names belong to the newspapers that run them).

The structure follows real Korean high-school baseball loosely:
weekend league (first half) -> national tournament -> weekend league
(second half) -> national tournament -> open national tournament ->
draft and transfer season in the fall -> winter training -> graduation.
"""
from __future__ import annotations

from dataclasses import dataclass

WEEKS_PER_YEAR = 52

MONTHS = ["3월", "4월", "5월", "6월", "7월", "8월", "9월", "10월", "11월", "12월", "1월", "2월"]


@dataclass(frozen=True)
class WeekSpec:
    week: int                # 0-51
    phase: str               # league / tournament / offseason / ...
    label: str               # Korean label for the UI
    event: str | None = None   # event key the season loop reacts to
    training_days: float = 1.0  # share of a full training week

    @property
    def month(self) -> str:
        return MONTHS[min(11, self.week * 12 // WEEKS_PER_YEAR)]


# Named tournaments. qualify: "league1"/"league2" top N per region, or "all".
TOURNAMENTS = {
    "cheongun": {"name": "청운기 전국고교야구대회", "qualify": "league1", "per_region": 4},
    "baekrok": {"name": "백록기 전국고교야구대회", "qualify": "league2", "per_region": 4},
    "mugung": {"name": "무궁기 전국고교야구대회", "qualify": "all", "per_region": 0},
}


def _build() -> list[WeekSpec]:
    weeks: list[WeekSpec] = []

    def add(phase: str, label: str, event: str | None = None, days: float = 1.0) -> None:
        weeks.append(WeekSpec(len(weeks), phase, label, event, days))

    for i in range(7):                                   # Mar - mid Apr
        add("league", f"전반기 주말리그 {i + 1}라운드", "league1", 0.8)
    add("training", "훈련 주간")
    add("tournament", TOURNAMENTS["cheongun"]["name"], "cheongun", 0.4)   # early May
    add("training", "훈련 주간")
    for i in range(7):                                   # May - June
        add("league", f"후반기 주말리그 {i + 1}라운드", "league2", 0.8)
    add("training", "기말고사 주간", None, 0.6)
    add("tournament", TOURNAMENTS["baekrok"]["name"], "baekrok", 0.4)      # July
    for _ in range(2):
        add("training", "여름 합숙 훈련", None, 1.1)
    add("tournament", TOURNAMENTS["mugung"]["name"], "mugung", 0.4)        # August
    while len(weeks) < 26:
        add("training", "여름 훈련")
    add("draft", "신인 드래프트", "draft")                                   # September
    for _ in range(8):
        add("stove", "스토브리그 (전학·영입 면담)", "transfer_window")        # Sep - Oct
    add("recruit", "신입생 입학 확정", "recruit_commit")
    while len(weeks) < 49:
        add("offseason", "동계 훈련", None, 1.1)                            # Nov - Feb
    add("graduation", "졸업식", "graduation")
    while len(weeks) < WEEKS_PER_YEAR:
        add("offseason", "새 학년 준비")
    assert len(weeks) == WEEKS_PER_YEAR
    return weeks


CALENDAR: list[WeekSpec] = _build()
