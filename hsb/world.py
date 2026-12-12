"""World state and world creation.

The World holds everything that would go into a save file: schools, the
date, standings, graduates and history. It has no game logic of its own;
the Engine (engine.py) moves it forward.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from .calendar import WEEKS_PER_YEAR
from .competitions import Standings
from .constitution import Constitution
from .player import Player, generate_player, new_id
from .policies import AdaptiveCoach, AutoCoach, TrainingPolicy
from .team import Team, class_size, grade_positions
from .training import end_of_week, grow_body, train_week

# Four invented regions of seven schools: a round robin of 7 gives each school
# 6 games per half, 12 a year, as in the real weekend league. A real map with
# regions and middle schools comes with the scouting design.
REGIONS = ("경인권", "충청·강원권", "영남권", "호남·제주권")

SCHOOL_NAMES = ["한빛", "청람", "동해", "서림", "남강", "북악", "새벽", "은하", "가람", "솔뫼",
                "하늘", "바다", "누리", "다온", "온새", "미르", "해솔", "별빛", "푸른", "단비",
                "보람", "한울", "나래", "초록", "아라", "새솔", "늘봄", "도담", "라온", "가온",
                "윤슬", "마루", "한결", "여울", "소담", "다솜"]



@dataclass
class GraduateRecord:
    """A player after graduation: kept for alumni returns and pro careers."""

    player_id: str
    name: str
    school_id: str
    year: int                      # graduation year
    position: str
    overall: float
    family_id: str
    constitution: Constitution
    legend_id: str | None = None
    arm_slot: str = "three_quarter"
    draft_round: int | None = None
    draft_pick: int | None = None
    college: str | None = None     # drafted out of this college, after it
    pro_seasons: list[dict[str, Any]] = field(default_factory=list)
    sibling_done: bool = False
    son_done: bool = False


@dataclass
class World:
    seed: int
    start_year: int
    year: int
    week: int                                  # 0-51, week 0 = first week of March
    teams: list[Team]
    user_team_id: str
    standings: dict[str, dict[str, Standings]] = field(default_factory=dict)  # league -> region -> table
    league_rounds: dict[str, list] = field(default_factory=dict)              # region -> rounds
    incoming: dict[str, list[Player]] = field(default_factory=dict)          # team id -> next spring's class
    graduates: list[GraduateRecord] = field(default_factory=list)
    draft_results: dict[str, tuple[int, int]] = field(default_factory=dict)  # player id -> (round, pick)
    draft_board: list[dict] = field(default_factory=list)   # this year's 110 picks (draft.run_draft)
    college: list = field(default_factory=list)              # draft.CollegePlayer: graduates still playing
    season_stats: dict[str, dict[str, float]] = field(default_factory=dict)  # player id -> totals
    history: list[dict[str, Any]] = field(default_factory=list)              # tournament results by year
    origin: str | None = None                  # school's situation (origins.SITUATIONS), None = plain world
    manager: dict[str, Any] | None = None      # name, background, stats (origins.make_manager)
    coach_bonus: float = 1.0                   # user team's training efficiency from the manager

    @property
    def abs_week(self) -> int:
        return (self.year - self.start_year) * WEEKS_PER_YEAR + self.week

    def day(self, weekday: int = 0) -> int:
        """Absolute day number, used by the pitcher rest rule."""
        return self.abs_week * 7 + weekday

    def team(self, team_id: str) -> Team:
        for t in self.teams:
            if t.id == team_id:
                return t
        raise KeyError(team_id)

    @property
    def user_team(self) -> Team:
        return self.team(self.user_team_id)

    def region_teams(self, region: str) -> list[Team]:
        return [t for t in self.teams if t.region == region]

    def player(self, player_id: str) -> Player:
        for t in self.teams:
            for p in t.roster:
                if p.id == player_id:
                    return p
        raise KeyError(player_id)


# ---------------------------------------------------------------- creation
def develop(p: Player, weeks: int, policy: TrainingPolicy, rng: random.Random) -> None:
    """Fast-forward a player's development (used to age AI rosters at world start)."""
    for w in range(weeks):
        grow_body(p, w % WEEKS_PER_YEAR)
        train_week(p, policy.choose(p, w), rng)
        end_of_week(p)
    p.fatigue = 0.0
    p.injury_weeks = 0
    p.resting = False


def make_team(rng: random.Random, team_id: str, name: str, region: str,
              reputation: float) -> Team:
    team = Team(id=team_id, name=name, region=region, reputation=reputation)
    coach = AdaptiveCoach()
    for grade in (1, 2, 3):
        for pos in grade_positions(class_size(reputation)):
            q = max(0.0, min(1.0, reputation + rng.gauss(0, 0.1)))
            p = generate_player(rng, grade=1, position=pos, quality=q)
            develop(p, WEEKS_PER_YEAR * (grade - 1), coach, rng)
            p.grade = grade
            p.school_id = team.id
            team.roster.append(p)
    return team


def create_world(seed: int = 1, start_year: int = 2027, schools_per_region: int = 7,
                 user_region: str = REGIONS[0], user_reputation: float = 0.25,
                 user_school_name: str = "우리고") -> World:
    """Build a fresh save: regions of schools, one of them the user's."""
    rng = random.Random(seed)
    names = rng.sample(SCHOOL_NAMES, len(REGIONS) * schools_per_region)
    teams: list[Team] = []
    user_id = ""
    for r_i, region in enumerate(REGIONS):
        for s_i in range(schools_per_region):
            is_user = region == user_region and s_i == 0
            name = user_school_name if is_user else f"{names[r_i * schools_per_region + s_i]}고"
            rep = user_reputation if is_user else rng.betavariate(2, 2.5)
            tid = new_id(rng, "t")
            t = make_team(rng, tid, name, region, rep)
            t.is_user = is_user
            if is_user:
                t.policy = AutoCoach()          # auto training; the manager overrides per player
                user_id = tid
            teams.append(t)
    return World(seed=seed, start_year=start_year, year=start_year, week=0,
                 teams=teams, user_team_id=user_id)
