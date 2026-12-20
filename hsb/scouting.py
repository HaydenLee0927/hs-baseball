"""Map scouting and legend recruiting (지도 스카우트·레전드 영입).

Plugs into the engine through hooks.py: it is the ScoutingModel (what the
manager sees, what a week of scouting does) and a RecruitSource (who enrolls
where). Design: report "레전드 영입 상세 규칙" and "지도 스카우트 플레이 흐름".

The manager meets next spring's class (middle-school third years) on a map:

    rumor     region     tips from OB and middle-school coaches (legends only)
    clue      city       a middle-school tournament in the region narrows him
                         down to 2-3 schools
    observed  school     watching him gives ratings as ranges, narrower each look
    confirmed            after enough looks: name and face

Each scouting action costs coach hours from the same weekly 10 hours that
training uses (engine.COACH_HOURS_PER_WEEK). An interview needs a confirmed
player; it shows his values and the other schools' offers, and carries the
manager's promises. Promises become obligations once he enrolls.

At the commit week every prospect picks the school whose offer fits his
values best. AI powerhouses make offers too. Nothing here draws from the
engine's RNG: the map, the classes and the legends' schools come from a
generator seeded by the world seed, and choices are deterministic, so
reloading a save cannot reroll who goes where.
"""
from __future__ import annotations

import math
import random
import zlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .calendar import CALENDAR
from .dialogue import say
from .constitution import Constitution, roll_constitution
from .hooks import Event, LegendSeed, freshman_target
from .career import TIER_MID
from .legends import LEGEND_SEEDS, PER_CLASS, generated_seeds
from .player import POSITIONS, Player, generate_player

if TYPE_CHECKING:
    from .engine import Engine
    from .team import Team

# ---------------------------------------------------------------- tuning
ACTION_HOURS = {"tournament": 4.0, "school": 2.0, "interview": 3.0, "network": 1.0}
ACTION_KO = {"tournament": "중학 대회 관람", "school": "학교 방문", "interview": "선수·학부모 면담",
             "network": "제보망 관리"}

PROMISES = {
    "starter": "1학년부터 주전 보장",
    "dorm": "기숙사·가족 지원",
    "coaching": "감독 개인 지도 (매주 1시간)",
    "academics": "학업 지원 (훈련 15% 감소)",
}
MAX_PROMISES = 2                # per offer: pick what fits his values, not everything
COACHING_HOURS = 1.0            # weekly coach hours a coaching promise reserves
ACADEMICS_TRAINING = 0.85       # training share left for a player with the academics promise

VALUES_KO = {"playing_time": "출전 기회형", "prestige": "명문 지향형", "hometown": "고향형",
             "coach_trust": "지도자 신뢰형", "academics": "학업 병행형"}

TOURNAMENT_LOOK = 0.5           # looks per player seen at a tournament (many players, less each)
SCHOOL_LOOK = 1.0               # looks per player at a school visit
CONFIRM_LOOKS = 2.0
CAP_MIN_WIDTH = 8.0             # a hidden limit is never known to better than about one letter
SKILL_PER_HOUR = 0.004          # scouting eye gained per hour spent scouting (0.2 -> 1.0 in ~200 h)             # looks until name and face are known
COMMIT_WEEK = next(s.week for s in CALENDAR if s.event == "recruit_commit")
# The class after next becomes scoutable the week after commits.
NEW_CLASS_WEEK = COMMIT_WEEK + 1

# Middle-school tournament weeks (before commits); each region is shifted so
# the trips collide with different weeks of the user's own season.
TOURNAMENT_WEEKS = (2, 8, 14, 20, 27, 33)

# Grade letters, the same scale as the client's (Pro Spirits style).
GRADES = ((90, "S"), (80, "A"), (70, "B"), (60, "C"), (50, "D"), (40, "E"), (20, "F"), (0, "G"))

# ---------------------------------------------------------------- map
# Positions are 0-1 on a rough map of the peninsula (x right, y down).
CITIES = {
    "경인권": [("서울", 0.33, 0.20), ("인천", 0.22, 0.23), ("수원", 0.34, 0.31)],
    "충청·강원권": [("춘천", 0.52, 0.14), ("청주", 0.47, 0.40), ("대전", 0.42, 0.49)],
    "영남권": [("대구", 0.66, 0.55), ("창원", 0.63, 0.72), ("부산", 0.76, 0.71)],
    "호남·제주권": [("전주", 0.35, 0.60), ("광주", 0.30, 0.73), ("제주", 0.24, 0.95)],
}
MS_NAMES = ["솔내", "가온", "늘빛", "새말", "한내", "돌담", "큰샘", "들꽃", "푸른솔", "바람",
            "은빛", "모래", "느티", "참샘", "구름", "새길", "한빛", "온누리", "별내", "꽃뫼",
            "해오름", "차돌", "물빛", "새봄", "산들", "달빛", "고운", "너른", "단풍", "파도",
            "백양", "청솔", "다솜", "누리", "샛별", "아침"]
SCHOOLS_PER_CITY = 3


def grade(v: float) -> str:
    for lo, letter in GRADES:
        if v >= lo:
            return letter
    return "G"


@dataclass
class MiddleSchool:
    id: str
    name: str
    region: str
    city: str
    x: float
    y: float


@dataclass
class Tournament:
    id: str
    name: str
    region: str
    city: str
    week: int
    schools: list[str]              # middle-school ids that play in it


PLAYING_TIME_WEIGHT = 2.0     # weight of playing time for kids whose main value is something else

@dataclass
class Prospect:
    player: Player                  # as he will enroll (grade 1)
    school_id: str                  # middle school
    region: str
    city: str
    enroll_year: int
    values: str                     # main value, key of VALUES_KO
    legend_id: str | None = None
    elite: bool = False
    # what other schools offer: team id -> promises (fixed when the class is made)
    ai_offers: dict[str, list[str]] = field(default_factory=dict)
    # what the user knows and did
    stage: str = "unknown"          # unknown / rumor / clue / observed / confirmed
    looks: float = 0.0
    candidates: list[str] = field(default_factory=list)   # middle schools, at the clue stage
    interviews: int = 0
    offer: list[str] | None = None  # user's promises; None = no offer made
    committed_to: str | None = None

    @property
    def id(self) -> str:
        return self.player.id


@dataclass
class ScoutConfig:
    mark_legends: bool = False      # beginner toggle: tag legends in the UI
    # Hidden limits (caps) are shown as letter ranges ("B~A"), never exact
    # (Hayden, Dec 12). None hides them.
    cap_display: str | None = "letters"
    rumor_chance: float = 0.07      # weekly chance per legend, before the network bonus
    prospects_per_school: tuple[int, int] = (1, 2)


@dataclass
class Obligation:
    """A promise the user made to a player who enrolled."""

    player_id: str
    name: str
    promises: list[str]
    misses: int = 0                 # user games in a row he was fit but did not play
    broken: int = 0


class MapScouting:
    """ScoutingModel + RecruitSource for the map design. One per save."""

    def __init__(self, seeds: list[LegendSeed] | None = None, config: ScoutConfig | None = None):
        self.seeds = list(LEGEND_SEEDS if seeds is None else seeds)
        self.default_seeds = seeds is None             # top up from LEGEND_SEEDS on load
        self.config = config or ScoutConfig()
        self.ready = False
        self.schools: list[MiddleSchool] = []
        self.tournaments: list[Tournament] = []        # this school year's
        self.prospects: list[Prospect] = []            # the class currently being recruited
        self.arrival: dict[str, int] = {}              # legend id -> enroll year
        self.legend_school: dict[str, str] = {}        # legend id -> middle school id
        self.network = 1.0                             # 0-5 relationship with OB / coaches
        self.skill = 0.2                               # manager's scouting eye, 0-1: grows with hours
        self.rumors: list[dict[str, Any]] = []         # newest last, for the UI feed
        self.actions: list[dict[str, Any]] = []        # this week's plan
        self.obligations: dict[str, Obligation] = {}
        self.news: list[Event] = []                    # commit news, flushed by the engine
        self.away = False                              # manager at a tournament this weekend
        self.rng = random.Random(0)

    # ------------------------------------------------------------ setup
    def setup(self, engine: "Engine") -> None:
        """Build the map and the first class. Runs once, when the save is created."""
        if self.ready:
            return
        w = engine.world
        self.rng = random.Random(f"scouting:{w.seed}")
        names = self.rng.sample(MS_NAMES, len(MS_NAMES))
        for region, cities in CITIES.items():
            for city, x, y in cities:
                for k in range(SCHOOLS_PER_CITY):
                    ang = k * 2.1 + self.rng.random()
                    self.schools.append(MiddleSchool(
                        f"m{len(self.schools):02d}", f"{names.pop()}중", region, city,
                        round(x + 0.035 * math.cos(ang), 3), round(y + 0.03 * math.sin(ang), 3)))
        self._roll_arrivals(w.start_year + 1)
        for s in self.seeds:
            pool = [m for m in self.schools if m.region == s.region] or self.schools
            self.legend_school[s.legend_id] = self.rng.choice(pool).id
        self._make_tournaments(w.year)
        self._make_class(engine, w.year + 1)
        self.ready = True

    def _roll_arrivals(self, first_class: int, seeds: list[LegendSeed] | None = None,
                       rng: random.Random | None = None) -> None:
        """Pick each legend's enrollment year inside his window, so that every
        class gets about the same number (elites spread one per class)."""
        seeds = self.seeds if seeds is None else seeds
        rng = rng or self.rng
        for elite in (True, False):
            group = [s for s in seeds if s.elite == elite]
            per_class = max(1, round(len(group) / max(1, len({s.first_year_offset for s in group}))))
            left = list(group)
            year = 0
            while left:
                # Must go now: window ends this year. Then fill up with others that fit.
                fits = [s for s in left if s.first_year_offset <= year]
                must = [s for s in fits if s.first_year_offset + s.window - 1 <= year]
                rest = [s for s in fits if s not in must]
                rng.shuffle(rest)
                for s in (must + rest)[:max(per_class, len(must))]:
                    self.arrival[s.legend_id] = first_class + year
                    left.remove(s)
                year += 1

    def _make_tournaments(self, year: int) -> None:
        self.tournaments = []
        for r_i, region in enumerate(CITIES):
            members = [m for m in self.schools if m.region == region]
            for t_i, week in enumerate(TOURNAMENT_WEEKS):
                city = CITIES[region][(t_i + r_i) % len(CITIES[region])][0]
                # Host city's schools always play; about half of the others do.
                playing = [m.id for m in members if m.city == city or self.rng.random() < 0.5]
                self.tournaments.append(Tournament(
                    f"t{year}-{r_i}{t_i}", f"{city} 중학야구 {'춘계' if week < 14 else '추계' if week > 24 else '하계'}대회",
                    region, city, week + r_i, playing))

    def _add_new_legends(self, engine: "Engine", enroll_year: int) -> None:
        """A save made with a shorter legend list gets the legends added since,
        placed by the same rules with their own world-seeded RNG. A save
        already past a new legend's window gets him in a later class."""
        if not getattr(self, "default_seeds", True):
            return
        have = {s.legend_id for s in self.seeds}
        new = [s for s in LEGEND_SEEDS if s.legend_id not in have]
        if not new:
            return
        rng = random.Random(f"legends:{engine.world.seed}:{len(have)}")
        self.seeds += new
        self._roll_arrivals(engine.world.start_year + 1, new, rng)
        late = enroll_year - min(self.arrival[s.legend_id] for s in new)
        for s in new:
            self.arrival[s.legend_id] += max(0, late)
            pool = [m for m in self.schools if m.region == s.region] or self.schools
            self.legend_school[s.legend_id] = rng.choice(pool).id

    def _add_generated_legends(self, engine: "Engine", enroll_year: int) -> None:
        """Top each class up to three legends, one elite, from
        legends.generated_seeds (after the homage legends arriving that year). Their schools come from a
        world-seeded RNG of their own, so reloads cannot move them."""
        if not getattr(self, "default_seeds", True):
            return
        offset = enroll_year - (engine.world.start_year + 1)
        if offset < 0:
            return
        have = {s.legend_id for s in self.seeds}
        arriving = [s for s in self.seeds if self.arrival.get(s.legend_id) == enroll_year]
        gen = [s for s in generated_seeds(offset) if s.legend_id not in have]
        if not any(s.elite for s in arriving):
            pick = [s for s in gen if s.elite][:1]
        else:
            pick = []
        pick += [s for s in gen if not s.elite][:max(0, PER_CLASS - len(arriving) - len(pick))]
        rng = random.Random(f"legends:{engine.world.seed}:gen:{offset}")
        for s in pick:
            self.seeds.append(s)
            self.arrival[s.legend_id] = enroll_year
            pool = [m for m in self.schools if m.region == s.region] or self.schools
            self.legend_school[s.legend_id] = rng.choice(pool).id

    def _make_class(self, engine: "Engine", enroll_year: int) -> None:
        self._add_new_legends(engine, enroll_year)
        self._add_generated_legends(engine, enroll_year)
        rng = self.rng
        by_id = {m.id: m for m in self.schools}
        out: list[Prospect] = []
        for s in self.seeds:
            if self.arrival.get(s.legend_id) != enroll_year:
                continue
            base = roll_constitution(rng, quality=0.9)
            con = Constitution(**{**base.__dict__, **s.con})
            p = generate_player(rng, position=s.position, con=con, name=s.name)
            p.throws, p.bats, p.legend_id = s.throws, s.bats, s.legend_id
            if p.is_pitcher and s.arm_slot:
                p.arm_slot = s.arm_slot
            ms = by_id[self.legend_school[s.legend_id]]
            out.append(Prospect(p, ms.id, ms.region, ms.city, enroll_year, s.values,
                                legend_id=s.legend_id, elite=s.elite))
        lo, hi = self.config.prospects_per_school
        for ms in self.schools:
            for _ in range(rng.randint(lo, hi)):
                pos = "P" if rng.random() < 0.4 else rng.choice(POSITIONS[1:])
                p = generate_player(rng, position=pos, quality=rng.uniform(0.35, 0.8))
                out.append(Prospect(p, ms.id, ms.region, ms.city, enroll_year,
                                    rng.choice(list(VALUES_KO))))
        for pr in out:
            pr.player.origin = "scouted"
        self.prospects = out
        self._ai_offers(engine)

    def _ai_offers(self, engine: "Engine") -> None:
        """Powerhouses chase the best kids: the top schools of his region chase
        anyone good, the national top five (전국 명문) chase legends. Offer styles differ."""
        teams = [t for t in engine.world.teams if not t.is_user]
        national = sorted(teams, key=lambda t: -t.reputation)[:5]
        for pr in self.prospects:
            local = sorted((t for t in teams if t.region == pr.region), key=lambda t: -t.reputation)[:3]
            chasers = set(t.id for t in local if t.reputation >= 0.45 and
                          (pr.legend_id or pr.player.overall() >= 30))
            if pr.legend_id:
                # Everyone hears of a legend: the national powers, and every
                # mid-table-or-better school of his region (it can offer him the field).
                chasers |= {t.id for t in national}
                chasers |= {t.id for t in teams if t.region == pr.region and t.reputation >= TIER_MID}
            for t in teams:
                if t.id in chasers:
                    pr.ai_offers[t.id] = _ai_style(t)

    # ------------------------------------------------------------ manager commands
    def plan(self, engine: "Engine", actions: list[dict[str, Any]]) -> float:
        """Validate this week's actions; return their total hours."""
        week = engine.world.week
        seen_t = set()
        total = 0.0
        for a in actions:
            kind = a.get("kind")
            if kind not in ACTION_HOURS:
                raise ValueError(f"unknown scouting action {kind!r}")
            if kind == "tournament":
                t = self._tournament(a.get("id"))
                if t.week != week:
                    raise ValueError(f"{t.name} is not this week")
                if t.id in seen_t:
                    raise ValueError("same tournament twice")
                seen_t.add(t.id)
            elif kind == "school":
                self._school(a.get("id"))
            elif kind == "interview":
                pr = self.prospect(a.get("id"))
                if pr.stage != "confirmed":
                    raise ValueError("interview needs a confirmed player")
                offer = a.get("offer") or []
                if len(offer) > MAX_PROMISES:
                    raise ValueError(f"at most {MAX_PROMISES} promises per offer")
                for k in offer:
                    if k not in PROMISES:
                        raise ValueError(f"unknown promise {k!r}")
            total += ACTION_HOURS[kind]
        return total

    def set_config(self, **kwargs) -> None:
        for k, v in kwargs.items():
            if not hasattr(self.config, k):
                raise ValueError(f"unknown scouting option {k!r}")
            setattr(self.config, k, v)

    def reserved_hours(self, engine: "Engine") -> float:
        """Weekly coach hours already owed to promises (개인 지도)."""
        ids = {p.id for p in engine.world.user_team.roster}
        return sum(COACHING_HOURS for o in self.obligations.values()
                   if o.player_id in ids and "coaching" in o.promises)

    def training_factor(self, p: Player) -> float:
        o = self.obligations.get(p.id)
        return ACADEMICS_TRAINING if o and "academics" in o.promises else 1.0

    # ------------------------------------------------------------ ScoutingModel
    def interest(self, engine: "Engine", team: "Team", player: Player) -> float:
        return 0.0

    def report(self, player: Player, looks: float) -> dict[str, Any]:
        """Ratings as ranges that narrow with each look; caps as letter ranges."""
        # A sharper eye (skill) narrows every range; caps never get exact.
        # Ranges always contain the true value (Hayden: wide, never wrong).
        eye = 2.2 - 1.6 * getattr(self, "skill", 0.2)   # rookie eye: very wide ranges
        width = 20 * eye / (1 + looks)
        noise = random.Random(zlib.crc32(f"{player.id}:{looks}".encode()))

        def span(v: float, w: float, lo: float = 1, hi: float = 99) -> tuple[int, int]:
            c = v + noise.uniform(-w / 2, w / 2)
            return int(max(lo, round(c - w / 2))), int(min(hi, round(c + w / 2)))

        if player.is_pitcher:
            keys = ("stuff", "control", "stamina")
            out: dict[str, Any] = {"velocity": span(player.velocity, width * 0.6, 90, 165)}
        else:
            keys = ("contact", "power", "eye", "speed", "fielding")
            out = {}
        for k in keys:
            out[k] = span(getattr(player, k), width)
        if self.config.cap_display:
            cw = max(CAP_MIN_WIDTH, 30 * eye / (1 + looks))
            caps = ({"velocity": _adult_velocity_cap(player), "stuff": player.stuff_cap(),
                     "control": player.control_cap()} if player.is_pitcher else
                    {"contact": player.contact_cap(), "power": _adult_power_cap(player),
                     "eye": player.eye_cap(), "speed": player.speed_cap()})
            out["caps"] = {}
            for k, v in caps.items():
                if k == "velocity":
                    out["caps"][k] = list(span(v, max(4.0, cw * 0.5), 100, 165))
                else:
                    lo, hi = span(v, cw)
                    out["caps"][k] = [grade(lo), grade(hi)]
        hints = []
        if looks >= 1 and player.is_pitcher:
            t = player.con.spin_tendency
            hints.append("손목이 바깥으로 도는 경향" if t < -0.3 else
                         "손목이 안쪽으로 도는 경향" if t > 0.3 else "팔 회전은 무난한 편")
        if looks >= 2 and player.con.growth_type == "late":
            hints.append("아직 몸이 덜 자란 듯")
        if looks >= 2 and player.con.command_talent < 0.3 and player.is_pitcher:
            hints.append("제구 불안")
        out["hints"] = hints
        return out

    def scout_week(self, engine: "Engine", hours: float, rng: random.Random) -> list[Event]:
        """Run this week's actions and the rumor mill. Called every week."""
        if not self.ready:
            self.setup(engine)
        w, uid = engine.world, engine.world.user_team_id
        events: list[Event] = self.news
        self.news = []
        away = False
        for a in self.actions:
            kind = a["kind"]
            if kind == "tournament":
                t = self._tournament(a["id"])
                away = True
                events += self._visit_tournament(t, uid)
            elif kind == "school":                 # weekday practice: no game missed
                ms = self._school(a["id"])
                for pr in self._at(ms.id):
                    events += self._look(pr, SCHOOL_LOOK, uid, f"{ms.name} 방문")
            elif kind == "interview":
                pr = self.prospect(a["id"])
                pr.interviews += 1
                if a.get("offer") is not None:
                    pr.offer = list(a["offer"])
                rivals = ", ".join(w.team(t).name for t in pr.ai_offers) or "없음"
                events.append(Event("scout_interview",
                                    f"[면담] {pr.player.name}: {VALUES_KO[pr.values]}. 다른 제안: {rivals}",
                                    uid, pr.id))
            elif kind == "network":
                self.network = min(5.0, self.network + 1.0)
        spent = sum(ACTION_HOURS[a["kind"]] for a in self.actions)
        self.skill = min(1.0, getattr(self, "skill", 0.2) + SKILL_PER_HOUR * spent)
        self.actions = []
        self.network = max(0.0, self.network - 0.05)
        self.away = away
        if w.week < COMMIT_WEEK or w.week >= NEW_CLASS_WEEK:
            events += self._rumors(uid)
        return events

    # ------------------------------------------------------------ the steps
    def _rumors(self, uid: str) -> list[Event]:
        out = []
        for pr in self.prospects:
            if not pr.legend_id or pr.stage != "unknown":
                continue
            chance = (self.config.rumor_chance + 0.03 * self.network) * (1.5 if pr.elite else 1.0)
            if self.rng.random() >= chance:
                continue
            desc = _describe(pr.player)
            if self.rng.random() < self.network / 8:      # good tipsters name the city
                self._give_clue(pr)
                text = say("scout.rumor.city", city=pr.city, desc=desc)
            else:
                pr.stage = "rumor"
                text = say("scout.rumor.region", region=pr.region, desc=desc)
            self.rumors.append({"prospect": pr.id, "text": text, "region": pr.region,
                                "city": pr.city if pr.stage == "clue" else None})
            out.append(Event("scout_rumor", text, uid, None, {"region": pr.region}))
        return out

    def _give_clue(self, pr: Prospect) -> None:
        same_city = [m.id for m in self.schools if m.city == pr.city and m.id != pr.school_id]
        n = self.rng.randint(1, 2)
        cands = [pr.school_id] + self.rng.sample(same_city, min(n, len(same_city)))
        self.rng.shuffle(cands)
        pr.candidates = cands
        pr.stage = "clue"

    def _visit_tournament(self, t: Tournament, uid: str) -> list[Event]:
        out: list[Event] = []
        for pr in self.prospects:
            if pr.region != t.region:
                continue
            if pr.legend_id and pr.stage == "rumor":
                self._give_clue(pr)
                names = ", ".join(self._school(m).name for m in pr.candidates)
                out.append(Event("scout_clue", say("scout.clue", tournament=t.name, desc=_describe(pr.player), schools=names),
                                 uid, None, {"schools": pr.candidates}))
            if pr.school_id in t.schools:
                out += self._look(pr, TOURNAMENT_LOOK, uid, t.name)
        return out

    def _look(self, pr: Prospect, amount: float, uid: str, where: str) -> list[Event]:
        before = pr.stage
        pr.looks += amount
        pr.stage = "confirmed" if pr.looks >= CONFIRM_LOOKS else "observed"
        if pr.stage == "confirmed" and before != "confirmed" and (pr.legend_id or pr.player.overall() >= 35):
            return [Event("scout_confirmed", say("scout.confirmed", where=where, school=self._school(pr.school_id).name,
                                              player=pr.player.name, desc=_describe(pr.player)), uid, pr.id)]
        return []

    # ------------------------------------------------------------ commits
    @staticmethod
    def playing_time(p: Player, team: "Team", classmates: list[Player] = ()) -> float:
        """0-1: his chance to start by his second year. Freshman-year depth does not
        matter (he expects to wait a year), so the rivals are this school's current
        first-years and the classmates already coming, about as good as he is.
        A 부포지션 is a way onto the field too (at its own, lower glove)."""
        rivals = [q for q in team.roster if q.grade == 1] + list(classmates)
        if p.is_pitcher:
            n = sum(1 for q in rivals if q.is_pitcher and q.pitching_rating() >= 0.9 * p.pitching_rating())
            return 1 / (1 + n / 2)              # a staff has room for two or three real arms
        bar = 0.9 * p.overall()
        best = 0.0
        for pos, glove in p.positions().items():
            n = sum(1 for q in rivals if not q.is_pitcher and q.position == pos and q.overall() >= bar)
            best = max(best, (glove / max(1.0, p.fielding)) / (1 + n))
        return best

    def appeal(self, engine: "Engine", pr: Prospect, team: "Team", classmates: list[Player] = ()) -> float:
        """How much this school's offer fits the kid. Highest wins."""
        user = team.is_user
        offer = (pr.offer or []) if user else pr.ai_offers.get(team.id, [])
        approached = (pr.offer is not None) if user else team.id in pr.ai_offers
        interviews = pr.interviews if user else (2 if approached else 0)
        p = pr.player
        terms = {
            "prestige": team.reputation,
            "hometown": 1.0 if team.region == pr.region else 0.6 if "dorm" in offer else 0.0,
            "playing_time": 1.0 if "starter" in offer else self.playing_time(p, team, classmates),
            "coach_trust": min(1.0, 0.4 * interviews) + (0.5 if "coaching" in offer else 0.0),
            "academics": 1.0 if "academics" in offer else 0.2,
        }
        # Every kid knows that who plays is who grows: playing time weighs for all.
        score = sum((3.0 if k == pr.values else PLAYING_TIME_WEIGHT if k == "playing_time" else 0.5) * v
                    for k, v in terms.items())
        score += 0.6 * team.reputation          # everyone likes a good school a little
        score += 0.4 if approached else -0.8    # walk-ins are rare
        # this save's family situation (부모 전근, 형의 진로 ...): fixed per kid and school
        score += (zlib.crc32(f"{pr.id}:{team.id}".encode()) % 1000) / 1000 * 0.5
        return score

    def recruits(self, engine: "Engine", year: int, rng: random.Random) -> list[tuple[str, Player]]:
        if not self.ready:
            self.setup(engine)
        w = engine.world
        out: list[tuple[str, Player]] = []
        room = {t.id: freshman_target(t) for t in w.teams}
        coming: dict[str, list[Player]] = {t.id: [] for t in w.teams}   # classmates committed so far
        for pr in sorted(self.prospects, key=lambda x: (not x.legend_id, -x.player.overall())):
            if pr.enroll_year != year:
                continue
            options = [t for t in w.teams if room[t.id] > 0 and
                       (t.region == pr.region or t.id in pr.ai_offers or (t.is_user and pr.offer is not None))]
            if not options:
                continue
            team = max(options, key=lambda t: self.appeal(engine, pr, t, coming[t.id]))
            room[team.id] -= 1
            coming[team.id].append(pr.player)
            pr.committed_to = team.id
            values = getattr(engine.hooks.transfers, "values", None)
            if values is not None:       # the same kid wants the same things at 16
                values[pr.id] = pr.values
            out.append((team.id, pr.player))
            known = pr.stage == "confirmed"
            if team.is_user:
                if pr.offer:
                    self.obligations[pr.id] = Obligation(pr.id, pr.player.name, list(pr.offer))
                    if "starter" in pr.offer:
                        team.promised = tuple(team.promised) + (pr.id,)
                self.news.append(Event("scout_commit", say("scout.commit.ours", player=pr.player.name, school=team.name),
                                       team.id, pr.id))
            elif known or (self.config.mark_legends and pr.legend_id):
                slot = "scout.commit.other_refused" if pr.offer is not None else "scout.commit.other"
                self.news.append(Event("scout_commit", say(slot, player=pr.player.name, school=team.name),
                                       w.user_team_id, pr.id))
        return out

    def after_commit(self, engine: "Engine") -> None:
        """The week after commits: next class appears (they were 중2 until now)."""
        self._make_class(engine, engine.world.year + 2)

    def new_year(self, engine: "Engine") -> None:
        self._make_tournaments(engine.world.year)

    # ------------------------------------------------------------ obligations
    def after_week(self, engine: "Engine", user_games: list) -> list[Event]:
        """Check starter promises after the user's games."""
        team = engine.world.user_team
        by_id = {p.id: p for p in team.roster}
        out = []
        if getattr(self, "away", False) and user_games:
            # Middle-school tournaments are on weekends, like our games.
            out.append(Event("manager_away", say("news.manager_away"), team.id))
        self.away = False
        for o in self.obligations.values():
            p = by_id.get(o.player_id)
            if p is None or "starter" not in o.promises or not user_games:
                continue
            for g in user_games:
                played = any(b.player_id == p.id for b in g.batting.get(team.id, [])) or \
                         any(x.player_id == p.id for x in g.pitching.get(team.id, []))
                if played or not p.available:
                    o.misses = 0
                    continue
                o.misses += 1
                if o.misses >= 3:
                    o.misses = 0
                    o.broken += 1
                    p.morale = max(0.0, p.morale - 25)
                    text = say("news.promise_broken.1" if o.broken == 1 else "news.promise_broken.2", player=p.name)
                    out.append(Event("promise_broken", text, team.id, p.id, {"broken": o.broken}))
        return out

    # ------------------------------------------------------------ lookups
    def prospect(self, pid: str) -> Prospect:
        for pr in self.prospects:
            if pr.id == pid:
                return pr
        raise KeyError(pid)

    def _school(self, mid: str) -> MiddleSchool:
        for m in self.schools:
            if m.id == mid:
                return m
        raise KeyError(mid)

    def _tournament(self, tid: str) -> Tournament:
        for t in self.tournaments:
            if t.id == tid:
                return t
        raise KeyError(tid)

    def _at(self, mid: str) -> list[Prospect]:
        return [p for p in self.prospects if p.school_id == mid]

    # ------------------------------------------------------------ UI data
    def view(self, engine: "Engine") -> dict[str, Any]:
        """Everything the map screen shows, without anything the manager has not found."""
        w = engine.world
        week = w.week
        by_id = {m.id: m for m in self.schools}
        prospects = []
        for pr in self.prospects:
            marked = self.config.mark_legends and pr.legend_id is not None
            if pr.stage == "unknown" and not marked:
                continue
            ms = by_id[pr.school_id]
            d: dict[str, Any] = {"id": pr.id, "stage": pr.stage, "region": pr.region,
                                 "position": pr.player.position, "throws": pr.player.throws,
                                 "bats": pr.player.bats, "desc": _describe(pr.player),
                                 "looks": pr.looks, "legend": marked, "elite": marked and pr.elite}
            if pr.stage in ("clue", "rumor"):
                d["city"] = pr.city if pr.stage == "clue" else None
                d["candidates"] = pr.candidates
            if pr.stage in ("observed", "confirmed"):
                d.update(school_id=ms.id, school=ms.name, city=ms.city,
                         height_cm=round(pr.player.height_cm), report=self.report(pr.player, pr.looks))
            if pr.stage == "confirmed":
                d.update(name=pr.player.name, family_id=pr.player.family_id, interviews=pr.interviews,
                         offer=pr.offer)
            if pr.interviews:
                d["values"] = VALUES_KO[pr.values]
                d["rivals"] = [w.team(t).name for t in pr.ai_offers]
            prospects.append(d)
        stage_order = {"confirmed": 0, "observed": 1, "clue": 2, "rumor": 3, "unknown": 4}
        prospects.sort(key=lambda d: (not d["legend"], stage_order[d["stage"]], -d["looks"]))
        return {
            "week": week, "commit_week": COMMIT_WEEK,
            "cities": [{"name": c, "region": r, "x": x, "y": y} for r, cs in CITIES.items() for c, x, y in cs],
            "schools": [{"id": m.id, "name": m.name, "region": m.region, "city": m.city, "x": m.x, "y": m.y,
                         "seen": sum(1 for p in self._at(m.id) if p.stage in ("observed", "confirmed"))}
                        for m in self.schools],
            "tournaments": [{"id": t.id, "name": t.name, "region": t.region, "city": t.city, "week": t.week,
                             "this_week": t.week == week}
                            for t in self.tournaments if week <= t.week < week + 6],
            "rumors": self.rumors[-8:],
            "prospects": prospects,
            "actions": self.actions,
            "costs": ACTION_HOURS, "action_names": ACTION_KO, "promises": PROMISES,
            "max_promises": MAX_PROMISES,
            "network": round(self.network, 1), "skill": round(self.skill, 2),
            "config": {"mark_legends": self.config.mark_legends, "cap_display": self.config.cap_display},
            "obligations": [{"name": o.name, "promises": [PROMISES[k] for k in o.promises], "broken": o.broken}
                            for o in self.obligations.values()],
        }


# ---------------------------------------------------------------- helpers
def _ai_style(t: "Team") -> list[str]:
    """Each school recruits its own way. Strong schools rarely promise playing time."""
    style = zlib.crc32(t.id.encode()) % 3
    if style == 0:
        return [] if t.reputation > 0.6 else ["starter"]
    if style == 1:
        return ["dorm"]
    return ["coaching"] if t.reputation > 0.6 else ["starter", "dorm"]


def _describe(p: Player) -> str:
    if p.is_pitcher:
        return f"{'좌완' if p.throws == 'L' else '우완'} 투수"
    names = {"C": "포수", "1B": "1루수", "2B": "2루수", "3B": "3루수", "SS": "유격수",
             "LF": "좌익수", "CF": "중견수", "RF": "우익수"}
    return f"{'좌타' if p.bats == 'L' else '우타'} {names.get(p.position, p.position)}"


def _adult_velocity_cap(p: Player) -> float:
    """Velocity cap once he is fully grown (scouts project the body)."""
    h, wt = p.height_cm, p.weight_kg
    p.height_cm, p.weight_kg = p.con.height_final_cm, wt + (p.con.height_final_cm - h) * 0.6 + 6 * p.con.frame + 8   # +8: filling out in HS
    try:
        return p.velocity_cap()
    finally:
        p.height_cm, p.weight_kg = h, wt


def _adult_power_cap(p: Player) -> float:
    wt = p.weight_kg
    p.weight_kg = wt + (p.con.height_final_cm - p.height_cm) * 0.6 + 6 * p.con.frame + 8
    try:
        return p.power_cap()
    finally:
        p.weight_kg = wt
