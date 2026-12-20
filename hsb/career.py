"""The manager's career: contract, yearly review (근무평가), firing, moving schools.

Design (report "동문회·후원금 경제", confirmed by Hayden on Dec 12):
  * The manager is on a 1-3 year contract. Only the principal can fire him;
    alumni and parents press through their support (지지도).
  * Every school year ends with a review (calendar week "재계약 평가"). The
    score (0-100) has four parts: results against what the school expects,
    graduates drafted or going to college, incidents, and the support of the
    school, alumni and parents. In the contract's last year the principal
    renews if the contract's average score is at least RENEW_SCORE.
  * Firing during the season happens only after a serious incident (violence,
    a cover-up, money): events.py decides that and sets its `dismissed` flag.
  * A fired manager is never out of the game: schools with an opening send
    offers, and he moves. Retiring happens only when the user chooses it.

The engine calls start_week / on_week / check every week; the UI reads
view() and answers offers with Engine.take_offer(i) or Engine.retire().
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .dialogue import say
from .hooks import Event
from .policies import AdaptiveCoach, AutoCoach

if TYPE_CHECKING:
    from .engine import Engine
    from .team import Team

RENEW_SCORE = 60            # 배재고: not renewed below 60 points
WARN_SCHOOL_SUPPORT = 25    # the principal calls the manager in (해임 직전 경고)
HIRED_LATE_WEEK = 26        # hired after this week: the contract counts from next year

# Weights of the review (they add up to 100).
RESULTS_MAX, CAREER_MAX, INCIDENT_MAX, SUPPORT_MAX = 40, 15, 15, 30
SUPPORT_WEIGHTS = {"school": 0.4, "alumni": 0.3, "parents": 0.3}
RESULTS_PAR = 30            # results points for doing exactly what the school expects
RESULTS_PER_PERF = 60       # points per 1.0 of season_perf above or below it
# Schools expect a little less than their reputation: across the country the
# season result runs ~0.06 under it (measured, `batch careers`).
EXPECT_SCALE = 0.85


# School tiers by reputation. Reputation follows national rank (world.reputation_at),
# so these cut the 102 schools like the real country: ~5 national powers
# (덕수고-like), ~15 regional powers, ~40 mid-table schools, ~42 weak ones.
TIER_NATIONAL, TIER_REGIONAL, TIER_MID = 0.80, 0.65, 0.38


def contract_years_for(reputation: float) -> int:
    """Strong schools give short contracts, weak ones are patient."""
    return 1 if reputation >= TIER_REGIONAL else 2 if reputation >= TIER_MID else 3


def expectation_text(reputation: float) -> str:
    if reputation >= TIER_NATIONAL:
        return "전국대회 우승"
    if reputation >= TIER_REGIONAL:
        return "전국대회 4강, 주말리그 조 1위"
    if reputation >= TIER_MID:
        return "전국대회 본선에서 이기기, 주말리그 상위권"
    if reputation >= 0.2:
        return "주말리그 5할 승률"
    return "공식전 승리를 하나씩 쌓아 가기"


def situation_name(reputation: float) -> str:
    return ("전국 명문" if reputation >= TIER_NATIONAL else "지역 강호" if reputation >= TIER_REGIONAL
            else "중위권 학교" if reputation >= TIER_MID else "약체 학교")


def expectation(engine: "Engine", team: "Team") -> float:
    """What the school expects this year, on the season_perf scale: half its
    name (reputation), half its squad (the reputation that goes with its
    national strength rank, so a fallen powerhouse with a thin roster is not
    held to its old standard)."""
    teams = engine.world.teams
    reps = sorted((t.reputation for t in teams), reverse=True)
    rank = sorted(teams, key=lambda t: -t.strength()).index(team)
    return EXPECT_SCALE * (0.5 * team.reputation + 0.5 * reps[rank])


def season_perf(engine: "Engine", team: "Team") -> float:
    """0-1 result of this school year: half league win share, half the best
    national tournament run (last four rounds count). Reputation drifts to it."""
    w = engine.world
    best = 0
    for h in w.history:
        if h["year"] != w.year:
            continue
        skip = max(h["rounds"].values(), default=0) - 5
        best = max(best, h["rounds"].get(team.id, 0) - max(0, skip))
    recs = [w.standings[lg][team.group].records.get(team.id) for lg in ("league1", "league2")]
    league = sum(r.pct for r in recs if r) / 2
    return 0.5 * league + 0.5 * min(1.0, max(0, best) / 4)


@dataclass
class Stint:
    """One school in the manager's career (감독 이력)."""
    school_id: str
    name: str
    from_year: int
    to_year: int | None = None
    left: str | None = None          # "fired", "not_renewed", "retired"
    wins: int = 0
    losses: int = 0
    titles: list[str] = field(default_factory=list)


@dataclass
class Career:
    contract_years: int = 2
    contract_start: int = 0          # first school year the contract counts
    reviews: list[dict[str, Any]] = field(default_factory=list)
    stints: list[Stint] = field(default_factory=list)
    offers: list[dict[str, Any]] = field(default_factory=list)   # open job offers
    offer_week: int = 0              # abs week the offers came
    fired_for: str | None = None     # why the last job ended
    scandal: bool = False            # last job ended over an incident
    warned_year: int | None = None
    retired: bool = False
    expect: float = 0.5              # this school year's expectation, on the season_perf scale

    # ------------------------------------------------------------ setup
    def start(self, engine: "Engine", years: int | None = None) -> None:
        w = engine.world
        team = w.user_team
        self.contract_years = years or contract_years_for(team.reputation)
        self.contract_start = w.year if w.week <= HIRED_LATE_WEEK else w.year + 1
        self.stints.append(Stint(team.id, team.name, w.year))
        self.expect = expectation(engine, team)

    @property
    def contract_end(self) -> int:
        return self.contract_start + self.contract_years - 1

    @property
    def stint(self) -> Stint:
        return self.stints[-1]

    # ------------------------------------------------------------ engine calls
    def start_week(self, engine: "Engine") -> list[Event]:
        """Offers left open for a week: the first (best) one is taken."""
        if self.retired:
            raise RuntimeError("감독이 은퇴했습니다. 새 게임을 시작하세요.")
        if self.offers and engine.world.abs_week > self.offer_week:
            return self.take_offer(engine, 0, defaulted=True)
        return []

    def on_week(self, engine: "Engine", spec) -> list[Event]:
        out = []
        if spec.week == 0:
            self.expect = expectation(engine, engine.world.user_team)
        if spec.event == "contract_review" and not self.offers:
            out += self.review(engine)
        return out + self.check(engine)

    def check(self, engine: "Engine") -> list[Event]:
        """React to a firing (events.py) and warn when the principal loses patience."""
        ev, w = engine.hooks.events, engine.world
        if getattr(ev, "dismissed", False) and not self.offers:
            return self._let_go(engine, "fired", getattr(ev, "dismiss_reason", None) or "사건 책임", scandal=True)
        support = getattr(ev, "support", {}).get("school", 100)
        if support <= WARN_SCHOOL_SUPPORT and self.warned_year != w.year and not self.offers:
            self.warned_year = w.year
            return [Event("career_warning", say("career.warning"), w.user_team_id, None,
                          {"title": "해임 경고", "support": round(support)})]
        return []

    # ------------------------------------------------------------ the review
    def evaluate(self, engine: "Engine") -> dict[str, Any]:
        """This school year's review score and its parts."""
        w, team = engine.world, engine.world.user_team
        ev = engine.hooks.events
        expect = self.expect
        perf = season_perf(engine, team)
        results = max(0.0, min(RESULTS_MAX, RESULTS_PAR + RESULTS_PER_PERF * (perf - expect)))
        grads = [g for g in w.graduates if g.year == w.year and g.school_id == team.id]
        drafted = sum(g.draft_round is not None for g in grads)
        college = sum(1 for c in w.college if c.player_id in {g.player_id for g in grads})
        career = min(CAREER_MAX, 6 + 4 * drafted + college)
        incidents = ev.incidents(w.year) if hasattr(ev, "incidents") else []
        incident = max(0.0, INCIDENT_MAX - sum(wt for _, wt in incidents))
        sup = getattr(ev, "support", {k: 50 for k in SUPPORT_WEIGHTS})
        support = SUPPORT_MAX * sum(SUPPORT_WEIGHTS[k] * sup[k] for k in SUPPORT_WEIGHTS) / 100
        parts = {"results": round(results), "career": round(career),
                 "incidents": round(incident), "support": round(support)}
        return {"year": w.year, "school": team.name, "score": sum(parts.values()), "parts": parts,
                "perf": round(perf, 3), "expect": round(expect, 3), "drafted": drafted, "college": college,
                "incidents": [n for n, _ in incidents],
                "counted": w.year >= self.contract_start}

    def review(self, engine: "Engine") -> list[Event]:
        w = engine.world
        r = self.evaluate(engine)
        last = w.year >= self.contract_end
        term = [x["score"] for x in self.reviews + [r]
                if x["counted"] and x["school"] == r["school"] and x["year"] >= self.contract_start]
        avg = sum(term) / len(term) if term else r["score"]
        r["contract_avg"] = round(avg)
        r["contract_last_year"] = last
        p = r["parts"]
        detail = f"성적 {p['results']} · 진학 {p['career']} · 사건 {p['incidents']} · 지지 {p['support']}"
        data = {"title": "재계약 평가", **r}
        if not last:
            r["verdict"] = "continue"
            left = self.contract_end - w.year
            line = (say("career.review.continue", score=r["score"], detail=detail, left=left)
                    + (" " + say("career.review.continue_warn", standard=RENEW_SCORE) if avg < RENEW_SCORE else ""))
            self.reviews.append(r)
            return [Event("contract_review", line, w.user_team_id, None, {**data, "verdict": "continue"})]
        if avg >= RENEW_SCORE:
            r["verdict"] = "renewed"
            self.contract_years = 3 if avg >= 80 else 2 if avg >= 70 else 1
            self.contract_start = w.year + 1
            self.reviews.append(r)
            return [Event("contract_review", say("career.review.renewed", avg=round(avg), detail=detail,
                                                       years=self.contract_years), w.user_team_id, None,
                          {**data, "verdict": "renewed", "years": self.contract_years})]
        r["verdict"] = "not_renewed"
        self.reviews.append(r)
        out = [Event("contract_review", say("career.review.not_renewed", avg=round(avg), standard=RENEW_SCORE,
                                                      detail=detail), w.user_team_id, None, {**data, "verdict": "not_renewed"})]
        return out + self._let_go(engine, "not_renewed", "재계약 불가", scandal=False)

    # ------------------------------------------------------------ leaving, offers, moving
    def _let_go(self, engine: "Engine", how: str, reason: str, scandal: bool) -> list[Event]:
        w = engine.world
        self.stint.to_year, self.stint.left = w.year, how
        self.fired_for, self.scandal = reason, scandal
        self.offers = self.make_offers(engine)
        self.offer_week = w.abs_week
        names = ", ".join(o["school"] for o in self.offers)
        return [Event("career_offers", say("career.offers", schools=names, first=self.offers[0]["school"]),
                      w.user_team_id, None,
                      {"title": "새 학교 제안", "offers": len(self.offers)})]

    def standing(self, engine: "Engine") -> float:
        """0-1: how good a school this manager can get (감독 평판)."""
        scores = [r["score"] for r in self.reviews[-2:]] or [55]
        m = (sum(scores) / len(scores) - 35) / 55
        net = ((engine.world.manager or {}).get("stats") or {}).get("network", 3)
        m += 0.05 * (net - 3) + 0.08 * min(3, sum(len(s.titles) for s in self.stints))
        m = max(0.0, min(1.0, m))
        return min(m, 0.3) if self.scandal else m

    def make_offers(self, engine: "Engine") -> list[dict[str, Any]]:
        """Two or three schools with an opening, around what the manager's record is worth.
        Never empty: some school always wants a manager."""
        w = engine.world
        rng = random.Random(f"offers:{w.seed}:{w.year}:{w.week}:{len(self.stints)}")
        ai = sorted((t for t in w.teams if t.id != w.user_team_id), key=lambda t: -t.reputation)
        top = round((1 - self.standing(engine)) * (len(ai) - 1) * 0.9)
        pool = ai[top: top + max(6, len(ai) // 6)] or ai[-6:]
        picks = sorted(rng.sample(pool, min(2 if self.scandal else 3, len(pool))), key=lambda t: -t.reputation)
        return [self._offer_data(engine, i, t) for i, t in enumerate(picks)]

    def _offer_data(self, engine: "Engine", i: int, t: "Team") -> dict[str, Any]:
        w = engine.world
        region = sorted(w.group_teams(t.group), key=lambda x: -x.strength())
        return {"id": i, "team_id": t.id, "school": t.name, "region": t.region, "group": t.group,
                "name": situation_name(t.reputation), "reputation": round(t.reputation, 2),
                "players": len(t.roster), "by_grade": [sum(p.grade == g for p in t.roster) for g in (1, 2, 3)],
                "strength_rank": region.index(t) + 1, "region_size": len(region),
                "contract_years": contract_years_for(t.reputation),
                "expectation": expectation_text(t.reputation)}

    def take_offer(self, engine: "Engine", i: int, defaulted: bool = False) -> list[Event]:
        if not self.offers:
            raise ValueError("받을 수 있는 제안이 없습니다")
        offer = self.offers[i]
        move_to(engine, offer["team_id"])
        self.offers = []
        self.start(engine, offer["contract_years"])
        w = engine.world
        note = say("career.move.defaulted") + " " if defaulted else ""
        return [Event("career_move", say("career.move", note=note, school=w.user_team.name,
                                             years=self.contract_years, expectation=offer["expectation"]),
                      w.user_team_id, None,
                      {"title": "새 학교 부임", "school": w.user_team.name, "years": self.contract_years})]

    def retire(self, engine: "Engine") -> list[Event]:
        """Only by the user's choice. Ends the career (the save stays readable)."""
        if self.stint.to_year is None:
            self.stint.to_year, self.stint.left = engine.world.year, "retired"
        self.offers = []
        self.retired = True
        return [Event("career_retired", say("career.retired"), engine.world.user_team_id, None,
                      {"title": "은퇴"})]

    # ------------------------------------------------------------ records, view
    def note_game(self, uid: str, g) -> None:
        if uid not in (g.home_id, g.away_id) or not self.stints:
            return
        us, them = (g.home_runs, g.away_runs) if g.home_id == uid else (g.away_runs, g.home_runs)
        self.stint.wins += us > them
        self.stint.losses += us < them

    def note_title(self, name: str) -> None:
        if self.stints:
            self.stint.titles.append(name)

    def view(self, engine: "Engine") -> dict[str, Any]:
        w = engine.world
        cur = self.evaluate(engine)
        return {
            "school": w.user_team.name, "contract_years": self.contract_years,
            "contract_start": self.contract_start, "contract_end": self.contract_end,
            "years_left": max(0, self.contract_end - w.year + 1),
            "renew_score": RENEW_SCORE, "expectation": expectation_text(w.user_team.reputation),
            "current": cur, "reviews": list(self.reviews),
            "warned": self.warned_year == w.year,
            "offers": list(self.offers), "fired_for": self.fired_for if self.offers else None,
            "retired": self.retired,
            "stints": [vars(s) | {"titles": list(s.titles)} for s in self.stints],
        }


def move_to(engine: "Engine", team_id: str) -> None:
    """The manager takes over another school: it becomes the user's team, the
    old one goes back to an AI coach. What was tied to the old players (plans,
    promises, watched players) stays behind, and so does the head coach (the
    new school has its own, coaches.py); scouting knowledge comes along."""
    w = engine.world
    old, new = w.user_team, w.team(team_id)
    old.is_user, old.policy, old.staff_plan = False, AdaptiveCoach(), None
    new.is_user, new.policy, new.staff_plan = True, AutoCoach(), None
    w.user_team_id = new.id
    engine.coaching.start(engine)           # that school's head coach, its budget and candidates
    w.origin = None                         # the first goal belonged to the first school
    engine.user_plan.clear()
    engine.auto_players.clear()
    engine.user_default = None
    engine.observation_hours.clear()
    sc = engine.hooks.scouting
    if hasattr(sc, "obligations"):
        sc.obligations.clear()               # promises were made to the old school's players
    tr = engine.hooks.transfers
    for attr in ("retain", "interviews", "looks"):
        if isinstance(getattr(tr, attr, None), dict):
            getattr(tr, attr).clear()
    ev = engine.hooks.events
    if hasattr(ev, "options"):               # a new club: fresh support and locker room
        engine.hooks.events = type(ev)(ev._custom, **ev.options)
