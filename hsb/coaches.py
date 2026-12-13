"""수석코치: hiring, salary against the club's budget, growth over the years,
and running games while the manager is away.

Design report ("동문회·후원금 경제", "자동 육성 옵션", "감독 부재 시"):

    - The user's school always has one head coach. Candidates differ in
      training philosophy (구속파/제구파/기본기파/근력파), 지도력 (teaching) and
      용병술 (game sense), and ask a salary that must fit the club's budget.
    - The budget is income (parent fees, alumni donations, the school's grant,
      prize money) minus fixed costs (the manager, assistant coaches,
      travel and equipment). Alumni money follows results, so a good run
      pays for a better coach.
    - Auto training is the head coach's work: his philosophy picks the
      drills, his 지도력 sets how well auto players train and how quickly he
      notices fatigue. Players the manager plans himself are not affected.
    - When the manager is away at a middle-school tournament (map scouting),
      the head coach runs that weekend's games. He follows only the
      guidelines the manager left: the pitching plan (pitch targets, runs
      before a hook, ace in league games) and one small-ball setting
      (번트·도루 적게/보통/많이). How well he applies them depends on 용병술.
    - Coaches grow each year (young ones more), ask for a raise when they get
      better, and leave if the club cannot pay. Graduates of the school come
      back as candidates 8-15 years after leaving (선수 시절 장점 = 전문 분야).

Money is in 만원 a year. The sizes are design assumptions anchored on one
reported club (Incheon 2019, fn뉴스): parents paid 35-55만원 a month each,
mostly for four coaches' pay; three coaches earned about 5,000만원 a year,
the manager 7,000-9,600만원.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .game import GameObserver, GamePlan, tired_factor
from .hooks import Event
from .player import random_name
from .policies import AutoCoach, PHILOSOPHIES
from .staff import TIRED_PULL

if TYPE_CHECKING:
    from .engine import Engine
    from .team import Team
    from .world import GraduateRecord

PHILOSOPHY_KO = {"velocity": "구속파", "control": "제구파", "fundamentals": "기본기파", "strength": "근력파"}
BACKGROUND_KO = {"hs": "고교 코치 출신", "college": "대학 코치 출신", "pro": "프로 출신",
                 "alumni": "우리 학교 출신"}
SMALL_BALL_KO = {"less": "번트·도루 적게", "normal": "보통", "more": "번트·도루 많이"}

CANDIDATES_PER_YEAR = 4
RETIRE_AGE = 66
ALUMNI_RETURN_YEARS = (8, 15)       # a graduate comes back as a coach this long after leaving
ALUMNI_CHANCE = 0.5                 # per eligible graduate per year
ALUMNI_DISCOUNT = 0.85              # he takes less to coach his old school

# Budget (만원 a year). PLACEHOLDER sizes, see the module docstring.
PARENT_FEE = 540                    # per player: 45만원 a month
SCHOOL_GRANT = (6000, 1500)         # base + per reputation (covers most of the manager's pay)
ALUMNI_BASE = (2000, 5000)          # base + per reputation^2
ALUMNI_PER_PRO = 400                # per graduate drafted in the last 5 years (up to 10)
PRIZE_PER_TITLE = 1500              # national titles last school year
MANAGER_SALARY = (6000, 2000)       # base + per reputation
ASSISTANT_SALARY = 4000             # assistant coaches besides the head coach: 1 per 20 players
OPERATING_PER_PLAYER = 270          # travel, equipment, tournament fees the fees must cover

# Teaching -> auto-training efficiency (auto players only): 0.85 ... 1.15.
AUTO_EFFICIENCY = (0.85, 0.30)


@dataclass
class Coach:
    id: str
    name: str
    age: int
    philosophy: str                 # policies.PHILOSOPHIES key
    teaching: float                 # 지도력 0-1: auto-training quality
    game_sense: float               # 용병술 0-1: games he runs alone
    potential: float                # how much he can still grow, 0-1
    background: str                 # BACKGROUND_KO key
    salary: int = 0                 # 만원 a year (asked, or paid once hired)
    years: int = 0                  # seasons at this school
    alumni_of: str | None = None    # graduate player id, for a returning OB

    @property
    def lag_weeks(self) -> int:
        """Weeks he takes to notice a player wearing down (AutoCoach.LAG_WEEKS)."""
        return 3 if self.teaching < 0.35 else 1 if self.teaching >= 0.7 else 2

    @property
    def auto_efficiency(self) -> float:
        return AUTO_EFFICIENCY[0] + AUTO_EFFICIENCY[1] * self.teaching

    @property
    def extra_hours(self) -> float:
        """Weekly coach hours he adds for scouting and transfers: 0 ... 3 by 지도력."""
        return float(round(3 * self.teaching))

    @property
    def tired_pull(self) -> float:
        """When he notices a tiring pitcher in a game he runs alone (manager: 0.75)."""
        return TIRED_PULL - 0.12 * (1 - self.game_sense)

    def view(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "age": self.age,
                "philosophy": self.philosophy, "philosophy_ko": PHILOSOPHY_KO[self.philosophy],
                "teaching": round(self.teaching * 100), "game_sense": round(self.game_sense * 100),
                "background": self.background, "background_ko": BACKGROUND_KO[self.background],
                "extra_hours": self.extra_hours, "salary": self.salary, "years": self.years, "alumni": self.alumni_of is not None}


def market_salary(c: Coach) -> int:
    """What a coach of this quality asks, rounded to 100만원."""
    s = 2600 + 4000 * (0.6 * c.teaching + 0.4 * c.game_sense) + (500 if c.background == "pro" else 0)
    if c.alumni_of:
        s *= ALUMNI_DISCOUNT
    return int(round(s / 100) * 100)


def budget(engine: "Engine", team: "Team | None" = None) -> dict[str, int]:
    """This school year's money, 만원. `available` is what a head coach may cost."""
    w = engine.world
    team = team or w.user_team
    n = len(team.roster)
    rep = team.reputation
    pros = sum(1 for g in w.graduates if g.school_id == team.id and g.draft_round is not None
               and g.year >= w.year - 5)
    titles = sum(1 for h in w.history if h["year"] == w.year - 1 and h["champion"] == team.id)
    income = {
        "parent_fees": PARENT_FEE * n,
        "alumni": int(ALUMNI_BASE[0] + ALUMNI_BASE[1] * rep ** 2 + ALUMNI_PER_PRO * min(10, pros)),
        "school": int(SCHOOL_GRANT[0] + SCHOOL_GRANT[1] * rep),
        "prizes": PRIZE_PER_TITLE * titles,
    }
    costs = {
        "manager": int(MANAGER_SALARY[0] + MANAGER_SALARY[1] * rep),
        "assistants": int(ASSISTANT_SALARY * n / 20),   # part-time coaches count pro rata
        "operating": OPERATING_PER_PLAYER * n,
    }
    total_in, total_out = sum(income.values()), sum(costs.values())
    return {**income, **costs, "income": total_in, "costs": total_out,
            "available": max(0, total_in - total_out)}


def _philosophy_for(position: str, frame: float, command: float) -> str:
    """A returning player coaches what made him good."""
    if position == "P":
        return "control" if command > 0.6 else "velocity" if frame > 0.5 else "fundamentals"
    return "strength" if frame > 0.6 else "fundamentals"


class HeadCoachGame(GameObserver):
    """The head coach running a game alone, from the manager's guidelines.

    The pitching plan's guidelines (pitch targets, hook_runs, ace_in_league)
    apply through the plan itself; this adds the small-ball setting. A coach
    with good 용병술 picks his spots (fast runners, weak hitters, late and
    close); a poor one applies the guideline everywhere. Other plays are
    passed on to `inner` (the live screen), which never gets to decide.
    """

    def __init__(self, coach: Coach, small_ball: str, team_id: str, engine: "Engine",
                 rng: random.Random, inner: GameObserver | None = None):
        self.coach, self.small_ball, self.team_id = coach, small_ball, team_id
        self.engine, self.rng, self.inner = engine, rng, inner

    def event(self, e: dict) -> None:
        if self.inner is not None:
            self.inner.event(e)

    def decide(self, sit: dict) -> str | None:
        if sit["bat_team"] != self.team_id:
            return None
        sense, rng = self.coach.game_sense, self.rng
        mult = {"less": 0.4, "normal": 1.0, "more": 1.8}[self.small_ball]
        away, home = sit["score"]
        diff = (home - away) if sit["half"] == "bottom" else (away - home)
        player = self.engine.world.player
        if sit["can_steal"]:
            runner = player(sit["bases"][0]["id"])
            # A poor reader of the game sends slow runners too.
            if runner.speed >= 62 - 22 * (1 - sense) and rng.random() < 0.22 * mult:
                return "steal"
            if self.small_ball == "less" and rng.random() < 0.6:
                return "hit"                        # holds the runner
        if sit["can_bunt"] and sit["outs"] == 0:
            batter = player(sit["batter"]["id"])
            spot = sit["inning"] >= 6 and abs(diff) <= 2
            weak = batter.hitting_rating() < 45
            # Good coaches bunt late, close, with weak hitters; poor ones anywhere.
            fit = (spot and weak) if rng.random() < sense else rng.random() < 0.5
            if fit and rng.random() < min(1.0, 0.5 * mult):
                return "bunt"
        return None


@dataclass
class CoachingStaff:
    """The user's head coach, this year's candidates and the away guidelines."""

    head: Coach | None = None
    candidates: list[Coach] = field(default_factory=list)
    small_ball: str = "normal"                    # away-game guideline
    away_games: int = 0                           # games the head coach ran alone
    offered_alumni: set[str] = field(default_factory=set)
    rng: random.Random = field(default_factory=lambda: random.Random(0))
    _next_id: int = 0

    # ------------------------------------------------------------ setup
    def start(self, engine: "Engine") -> None:
        """A new save or a new school: that school's current coach, fresh candidates."""
        w = engine.world
        if self._next_id == 0:
            self.rng = random.Random(f"coaches:{w.seed}")
        avail = budget(engine)["available"]
        for _ in range(50):                       # the coach the school already has
            c = self._make(quality=0.25 + 0.3 * w.user_team.reputation)
            if c.salary <= avail:
                break
        c.salary = min(c.salary, avail) if avail else c.salary
        self.head = c
        self.apply(engine)
        self.refresh(engine)

    def _make(self, quality: float, background: str | None = None) -> Coach:
        r = self.rng
        self._next_id += 1
        bg = background or r.choices(["hs", "college", "pro"], weights=[5, 3, 2])[0]
        age = r.randint(29, 58)
        lift = {"hs": 0.0, "college": 0.05, "pro": 0.08}[bg]
        teach = min(0.95, max(0.05, r.gauss(quality + lift, 0.15)))
        sense = min(0.95, max(0.05, r.gauss(quality + (0.1 if bg == "pro" else 0.0), 0.15)))
        c = Coach(f"c{self._next_id:03d}", random_name(r), age, r.choice(sorted(PHILOSOPHIES)),
                  teach, sense, potential=max(0.0, min(1.0, (60 - age) / 30 + r.gauss(0, 0.15))),
                  background=bg)
        c.salary = market_salary(c)
        return c

    def _alumni_coach(self, g: "GraduateRecord", year: int) -> Coach:
        r = self.rng
        self._next_id += 1
        pro = g.draft_round is not None
        quality = 0.35 + 0.004 * g.overall + (0.1 if pro else 0.0)
        c = Coach(f"c{self._next_id:03d}", g.name, 18 + year - g.year,
                  _philosophy_for(g.position, g.constitution.frame, g.constitution.command_talent),
                  min(0.9, max(0.1, r.gauss(quality, 0.1))), min(0.9, max(0.1, r.gauss(quality - 0.05, 0.1))),
                  potential=min(1.0, max(0.3, r.gauss(0.7, 0.15))),
                  background="pro" if pro else "alumni", alumni_of=g.player_id)
        c.salary = market_salary(c)
        return c

    def refresh(self, engine: "Engine") -> list[Event]:
        """New candidates for the year. Returns news about a returning graduate."""
        w = engine.world
        rep = w.user_team.reputation
        self.candidates = [self._make(quality=self.rng.uniform(0.2, 0.75) + 0.1 * rep)
                           for _ in range(CANDIDATES_PER_YEAR)]
        news = []
        lo, hi = ALUMNI_RETURN_YEARS
        for g in w.graduates:
            if (g.school_id != w.user_team_id or g.player_id in self.offered_alumni
                    or not lo <= w.year - g.year <= hi or self.rng.random() > ALUMNI_CHANCE):
                continue
            self.offered_alumni.add(g.player_id)
            c = self._alumni_coach(g, w.year)
            self.candidates.insert(0, c)
            news.append(Event("coach_alumni", f"{g.year}년 졸업생 {c.name}, 모교 수석코치 후보로 지원",
                              w.user_team_id, data={"coach": c.id}))
            break                                  # one returning OB a year at most
        return news

    def apply(self, engine: "Engine") -> None:
        """Auto training follows the head coach (philosophy, reaction lag)."""
        team = engine.world.user_team
        c = self.head
        if c is None:
            return
        team.policy = AutoCoach(c.philosophy)
        team.policy.LAG_WEEKS = c.lag_weeks

    # ------------------------------------------------------------ manager commands
    def hire(self, engine: "Engine", coach_id: str) -> list[Event]:
        c = next((x for x in self.candidates if x.id == coach_id), None)
        if c is None:
            raise KeyError(f"no candidate {coach_id}")
        avail = budget(engine)["available"]
        if c.salary > avail:
            raise ValueError(f"예산 부족: 연봉 {c.salary}만원 > 가능 {avail}만원")
        old = self.head
        self.candidates.remove(c)
        self.head = c
        self.apply(engine)
        uid = engine.world.user_team_id
        text = f"수석코치 {c.name} 부임 ({PHILOSOPHY_KO[c.philosophy]}, 연봉 {c.salary}만원)"
        if old is not None:
            text += f", {old.name} 코치 퇴임"
        return [Event("coach_hired", text, uid, data={"coach": c.id})]

    def set_small_ball(self, setting: str) -> None:
        if setting not in SMALL_BALL_KO:
            raise ValueError(f"unknown small-ball setting {setting!r}")
        self.small_ball = setting

    # ------------------------------------------------------------ games
    def away_game(self, engine: "Engine", inner: GameObserver | None) -> tuple[HeadCoachGame, GamePlan]:
        """The observer and game plan for a user game the head coach runs alone."""
        self.away_games += 1
        rng = random.Random(f"coach-game:{engine.world.seed}:{engine.world.abs_week}:{self.away_games}")
        obs = HeadCoachGame(self.head, self.small_ball, engine.world.user_team_id, engine, rng, inner)
        return obs, GamePlan(tired_pull=self.head.tired_pull)

    # ------------------------------------------------------------ the year
    def new_year(self, engine: "Engine") -> list[Event]:
        """Growth, raise or departure, retirement, new candidates."""
        c, uid, news = self.head, engine.world.user_team_id, []
        if c is not None:
            c.age += 1
            c.years += 1
            age_f = 1.0 if c.age < 40 else 0.6 if c.age < 55 else 0.2
            before = (c.teaching, c.game_sense)
            c.teaching = min(0.97, c.teaching + 0.08 * c.potential * age_f * (1 - c.teaching))
            c.game_sense = min(0.97, c.game_sense + (0.03 * age_f + 0.03 * min(1.0, self.away_games / 10))
                               * (1 - c.game_sense))
            self.away_games = 0
            if c.teaching - before[0] >= 0.005 or c.game_sense - before[1] >= 0.005:
                news.append(Event("coach_growth", f"수석코치 {c.name}: 지도력 {round(before[0]*100)}→"
                                  f"{round(c.teaching*100)}, 용병술 {round(before[1]*100)}→{round(c.game_sense*100)}",
                                  uid, data={"coach": c.id}))
            ask = market_salary(c)
            avail = budget(engine)["available"]
            if c.age >= RETIRE_AGE:
                news.append(Event("coach_left", f"수석코치 {c.name} 은퇴", uid))
                self.head = None
            elif ask > c.salary:
                if ask <= avail:
                    news.append(Event("coach_raise", f"수석코치 {c.name} 연봉 인상 {c.salary}→{ask}만원", uid))
                    c.salary = ask
                else:
                    news.append(Event("coach_left", f"수석코치 {c.name}, 더 좋은 조건으로 다른 학교에 감 "
                                      f"(요구 {ask}만원, 예산 {avail}만원)", uid))
                    self.head = None
        news += self.refresh(engine)
        if self.head is None:                     # never without a head coach: cheapest who fits
            avail = budget(engine)["available"]
            pick = min(self.candidates, key=lambda x: x.salary)
            if pick.salary > avail:
                pick.salary = avail
            news += self.hire(engine, pick.id)
        self.apply(engine)
        return news

    def view(self, engine: "Engine") -> dict[str, Any]:
        b = budget(engine)
        return {"head": self.head.view() if self.head else None,
                "candidates": [c.view() | {"affordable": c.salary <= b["available"]} for c in self.candidates],
                "budget": b, "small_ball": self.small_ball, "small_ball_ko": SMALL_BALL_KO[self.small_ball]}
