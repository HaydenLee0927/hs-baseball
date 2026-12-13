"""The school-year calendar, one entry per week.

The Korean school year starts in March, so week 0 is the first week of March
and graduation falls in February. Tournament names are invented for this
world (real tournament names belong to the newspapers that run them).

The rhythm follows the 2026 Korean high-school season (unofficial sources,
see the design report "연간 대회 일정"): weekend league first half from early
March, five national knockout tournaments between March and August woven
around the two league halves (the last one open to every school), the draft
in late September, transfers in September-October, winter training, graduation,
then the contract review (재계약 평가).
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


# Named tournaments (invented names). qualify:
#   "reputation"  the best `size` schools by reputation (spring invitational)
#   "league1"/"league2"  top `per_group` of each weekend-league group (조) of that half
#   "mixed"       quarterfinalists of `from` plus top `per_group` of league2
#   "all"         every school
TOURNAMENTS = {
    "saebom": {"name": "새봄배 전국고교야구대회", "qualify": "reputation", "size": 32},
    "cheongun": {"name": "청운기 전국고교야구대회", "qualify": "league1", "per_group": 3},
    "baekrok": {"name": "백록기 전국고교야구대회", "qualify": "league2", "per_group": 3},
    "nuri": {"name": "누리배 전국고교야구대회", "qualify": "mixed", "from": "saebom", "per_group": 2},
    "mugung": {"name": "무궁기 전국고교야구대회", "qualify": "all", "per_group": 0},
}


def _build() -> list[WeekSpec]:
    weeks: list[WeekSpec] = []

    def add(phase: str, label: str, event: str | None = None, days: float = 1.0) -> None:
        weeks.append(WeekSpec(len(weeks), phase, label, event, days))

    def league(half: int, rounds: range) -> None:
        name = "전반기" if half == 1 else "후반기"
        for r in rounds:
            add("league", f"{name} 주말리그 {r}라운드", f"league{half}", 0.8)

    def tournament(key: str) -> None:
        add("tournament", TOURNAMENTS[key]["name"], key, 0.4)

    add("training", "시즌 준비")                 # week 0: first week of March
    league(1, range(1, 4))                       # from March 7
    tournament("saebom")                         # late March
    league(1, range(4, 8))                       # April
    add("training", "훈련 주간")
    tournament("cheongun")                       # early-mid May
    league(2, range(1, 8))                       # mid May - June
    tournament("baekrok")                        # late June - mid July
    add("training", "훈련 주간")
    tournament("nuri")                           # late July
    add("training", "여름 합숙 훈련", None, 1.1)
    tournament("mugung")                         # August, every school
    while len(weeks) < 29:
        add("training", "여름·가을 훈련")
    add("draft", "신인 드래프트", "draft")          # late September
    while len(weeks) < 37:
        add("stove", "스토브리그 (전학·영입 면담)", "transfer_window")   # Sep - Oct
    add("recruit", "신입생 입학 확정", "recruit_commit")
    while len(weeks) < 49:
        add("offseason", "동계 훈련", None, 1.1)                         # Nov - Feb
    add("graduation", "졸업식", "graduation")
    add("offseason", "재계약 평가", "contract_review")                    # the principal's verdict
    while len(weeks) < WEEKS_PER_YEAR:
        add("offseason", "새 학년 준비")
    assert len(weeks) == WEEKS_PER_YEAR
    return weeks


CALENDAR: list[WeekSpec] = _build()


def is_quiet(spec: WeekSpec) -> bool:
    """A week with nothing for the manager to decide beyond the standing plan."""
    return spec.event is None
