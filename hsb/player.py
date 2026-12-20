"""Player model: visible ratings, body, and the hidden constitution.

Ratings are on a 1-99 scale, except velocity, which is in km/h.
Every rating has a *cap* computed from the body and the constitution. The
caps are what break the "one training formula" problem: a small-framed kid
cannot be trained to 150 km/h no matter how many velocity weeks he gets.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .constitution import Constitution, roll_constitution

# Pitches split by the forearm motion they favor.
SUPINATION_PITCHES = ("slider", "curve", "cutter")       # 외회전형이 잘 익힘
PRONATION_PITCHES = ("sinker", "changeup", "splitter")   # 내회전형이 잘 익힘
ALL_PITCHES = SUPINATION_PITCHES + PRONATION_PITCHES

# Arm slot (투구폼), split by throwing hand. About a quarter of pitchers are
# lefties (MLB: lefties face 25-29% of PAs since 2002). Korean pro and high-school
# staffs have a sidearm or two each, true submariners are rare, a lefty sidearm
# is a curiosity and a lefty submariner is almost unheard of. So lefties keep a
# 0.2% under weight, about one in the whole country every four classes.
# Side and under arms are tougher on same-side hitters (see atbat.py).
ARM_SLOTS = ("over", "three_quarter", "side", "under")
ARM_SLOT_WEIGHTS = {"R": (18, 66, 13, 3), "L": (22, 73.8, 4, 0.2)}
LEFTY_PITCHER_SHARE = 0.25

# Who throws left, by position: no lefty catchers or infielders (Hayden's rule,
# 1B included), outfielders as before. A lefty thrower who bats right is all but
# unheard of: he bats left too, save one in a thousand.
LEFTY_THROW_SHARE = {"P": LEFTY_PITCHER_SHARE, "C": 0.0, "1B": 0.0, "2B": 0.0, "3B": 0.0, "SS": 0.0,
                     "LF": 0.22, "CF": 0.22, "RF": 0.22}
LEFTY_BATS_RIGHT_SHARE = 0.001

POSITIONS = ("P", "C", "1B", "2B", "3B", "SS", "LF", "CF", "RF")

# 부포지션: how close a fielder's glove at another spot can come to his own
# (natural moves first: SS -> 2B/3B, CF -> corners, C -> 1B). Each 부포지션 has
# its own rating (프로스피 style) that grows with practice and games there.
SUB_POSITION_APTITUDE: dict[str, dict[str, float]] = {
    "SS": {"2B": 0.95, "3B": 0.9, "CF": 0.75},
    "2B": {"SS": 0.85, "3B": 0.85, "1B": 0.85},
    "3B": {"1B": 0.9, "SS": 0.8, "2B": 0.8},
    "1B": {"3B": 0.75, "LF": 0.75, "RF": 0.75},
    "C": {"1B": 0.85, "3B": 0.75},
    "CF": {"LF": 0.95, "RF": 0.95, "2B": 0.7},
    "LF": {"RF": 0.9, "1B": 0.8, "CF": 0.8},
    "RF": {"LF": 0.9, "1B": 0.8, "CF": 0.8},
}
OTHER_APTITUDE = 0.65        # cap share at a spot that is no natural move
# Never practised there: share of his own glove. Corners are easy to fill in
# at; catcher and shortstop are not (E-G grade).
UNTRAINED_GLOVE = {"1B": 0.75, "LF": 0.75, "RF": 0.75, "3B": 0.6, "2B": 0.55, "CF": 0.55,
                   "SS": 0.4, "C": 0.35}
SUB_START = 0.85             # a natural 부포지션 starts at this share of the aptitude


def roll_sub_positions(p: "Player") -> None:
    """0-2 부포지션 from the natural moves of his own position. Own RNG (by
    player id), so it never shifts the world's stream and old saves get the same."""
    rng = random.Random(f"sub:{p.id}")
    table = SUB_POSITION_APTITUDE.get(p.position)
    if not table:
        return
    n = rng.choices([0, 1, 2], weights=[30, 50, 20])[0]
    picks = rng.sample(list(table), min(n, len(table)))
    p.sub_fielding = {pos: clamp(p.fielding * table[pos] * SUB_START + rng.gauss(0, 3), 5.0, 99.0)
                      for pos in picks}


# Ratings that live on the 1-99 scale (velocity is km/h and handled apart).
RATINGS = ("stuff", "control", "stamina", "contact", "power", "eye", "speed", "fielding")

SURNAMES = list("김이박최정강조윤장임한오서신권황안송류홍전고문양손배백허유남심노하곽성차주우구민")
GIVEN = ["민준", "서준", "도윤", "예준", "시우", "하준", "주원", "지호", "지후", "준우",
         "현우", "도현", "건우", "우진", "선우", "연우", "유준", "정우", "승우", "승현",
         "시윤", "준혁", "은우", "지환", "승민", "지우", "유찬", "윤우", "민재", "현준",
         "태윤", "재원", "동현", "성민", "한결", "로운", "이안", "시헌", "규민", "태오"]


def clamp(x: float, lo: float = 1.0, hi: float = 99.0) -> float:
    return max(lo, min(hi, x))


@dataclass
class PitchingProfile:
    """The three things a pitcher brings to a plate appearance (~0-100 each)."""

    miss: float          # ability to get swings and misses
    command: float       # strike throwing
    weak_contact: float  # ability to induce weak contact


@dataclass
class Player:
    id: str
    name: str
    grade: int                  # 1, 2 or 3
    position: str
    throws: str                 # "R" / "L"
    bats: str                   # "R" / "L"
    con: Constitution
    height_cm: float
    weight_kg: float
    # pitching
    velocity: float = 120.0     # km/h
    stuff: float = 20.0         # 구위
    control: float = 20.0       # 제구
    stamina: float = 20.0
    pitches: dict[str, float] = field(default_factory=dict)  # pitch -> 0-99 quality
    # hitting and fielding
    contact: float = 30.0
    power: float = 30.0
    eye: float = 30.0
    speed: float = 40.0
    fielding: float = 40.0      # at his own position
    sub_fielding: dict[str, float] = field(default_factory=dict)   # 부포지션 -> its own fielding
    # condition
    fatigue: float = 0.0        # 0-100
    morale: float = 60.0
    injury_weeks: int = 0       # weeks left on the injured list
    suspended_weeks: int = 0    # weeks barred from games (transfer ban, discipline)
    rest_until_day: int = 0     # first day this player may pitch again (rest rule)
    resting: bool = False       # on a rest week: pitches only if nobody else can
    arm_health: float = 100.0   # 0-100; worn down by pitching while tired
    velo_cap_loss: float = 0.0  # km/h lost for good to major arm injuries
    # identity and story hooks
    family_id: str = ""         # shared by siblings and father/son (alumni return)
    legend_id: str | None = None
    arm_slot: str = "three_quarter"   # one of ARM_SLOTS
    known_traits: set[str] = field(default_factory=set)  # constitution fields scouting has revealed
    observed_hours: float = 0.0  # coach hours spent watching him toward the next reveal
    origin: str = "random"      # random / legend / sibling / son / transfer
    school_id: str = ""
    joined_week: int = 0        # absolute week index when he joined this school

    # ------------------------------------------------------------ caps
    def velocity_cap(self) -> float:
        """Top velocity the current body can reach. Moves as he grows."""
        # Bodies as real HS players (3rd year ~182 cm, ~80 kg). The top talents
        # (potential > .75) climb steeply: 10-20 arms at 150 km/h nationwide, as in 2026.
        base = 120 + (self.height_cm - 169) * 0.55 + (self.weight_kg - 70) * 0.40
        return min(158.0, base + 22 * self.con.potential + 100 * max(0.0, self.con.potential - 0.75)) - self.velo_cap_loss

    def stuff_cap(self) -> float:
        return 35 + 45 * self.con.potential + 15 * self.con.frame

    def control_cap(self) -> float:
        return 30 + 65 * self.con.command_talent

    def stamina_cap(self) -> float:
        return 35 + 40 * self.con.frame + 20 * self.con.durability

    def contact_cap(self) -> float:
        # Spray hitters (pull_tendency < 0) can raise contact further, pull hitters power.
        return 35 + 50 * self.con.potential - 25 * self.con.pull_tendency

    def power_cap(self) -> float:
        return (25 + (self.weight_kg - 72) * 1.1 + 40 * self.con.frame * (0.5 + self.con.potential)
                + 28 * self.con.pull_tendency)

    def eye_cap(self) -> float:
        return 25 + 75 * self.con.eye_talent

    def speed_cap(self) -> float:
        # Heavier bodies are slower, so strength work has a cost for runners.
        return (35 + 20 * self.con.potential + 45 * self.con.speed_talent
                - max(0.0, self.weight_kg - 90) * 0.6)

    def fielding_cap(self) -> float:
        return 40 + 55 * self.con.potential

    def fielding_at(self, pos: str) -> float:
        """Fielding where he stands: his own position, a 부포지션 (own rating),
        or anywhere else (barely playable until he practises it)."""
        if pos == self.position:
            return self.fielding
        if pos in self.sub_fielding:
            return self.sub_fielding[pos]
        return self.fielding * UNTRAINED_GLOVE.get(pos, 0.5)

    def sub_fielding_cap(self, pos: str) -> float:
        """A natural move (SS -> 2B) can get close to his own glove; others less."""
        return self.fielding_cap() * SUB_POSITION_APTITUDE.get(self.position, {}).get(pos, OTHER_APTITUDE)

    def positions(self) -> dict[str, float]:
        """Every position he can field, own first: position -> fielding."""
        return {self.position: self.fielding, **self.sub_fielding}

    def cap(self, rating: str) -> float:
        return getattr(self, f"{rating}_cap")()

    def pitch_aligned(self, pitch: str) -> bool:
        """True if the pitch matches his natural forearm motion."""
        t = self.con.spin_tendency
        return (t <= 0 and pitch in SUPINATION_PITCHES) or (t >= 0 and pitch in PRONATION_PITCHES)

    def pitch_learn_rate(self, pitch: str) -> float:
        """Multiplier for learning a pitch. Opposite-motion pitches learn slowly."""
        t = self.con.spin_tendency
        if pitch in SUPINATION_PITCHES:
            return max(0.25, 1.0 - t * 0.75)
        return max(0.25, 1.0 + t * 0.75)

    def pitch_cap(self, pitch: str) -> float:
        aligned_cap = 90.0 if self.pitch_aligned(pitch) else 60.0 - abs(self.con.spin_tendency) * 20
        return aligned_cap * (0.6 + 0.4 * self.con.potential)

    # ------------------------------------------------------------ derived
    @property
    def is_pitcher(self) -> bool:
        return self.position == "P"

    @property
    def injured(self) -> bool:
        return self.injury_weeks > 0

    @property
    def available(self) -> bool:
        """Can play in a game this week."""
        return self.injury_weeks == 0 and self.suspended_weeks == 0

    def pitching_profile(self) -> PitchingProfile:
        """Turn raw ratings into the three matchup inputs.

        Velocity gives the most per km/h up to 140 and less after that, but
        it never goes flat. Command scales the other tools: a wild hard
        thrower walks people.
        """
        best = sorted(self.pitches.values(), reverse=True)
        top = best[0] if best else 15.0
        second = best[1] if len(best) > 1 else 10.0
        v = self.velocity
        velo = (v - 115) * 2.2 if v < 140 else 55 + (v - 140) * 2.2
        cmd_mult = 0.9 + self.control / 500          # about 0.9 .. 1.1
        miss = (0.50 * velo + 0.20 * self.stuff + 0.30 * top) * cmd_mult
        weak = (0.40 * self.stuff + 0.30 * velo + 0.30 * second) * cmd_mult
        return PitchingProfile(miss=miss, command=self.control, weak_contact=weak)

    def pitching_rating(self) -> float:
        p = self.pitching_profile()
        return 0.4 * p.miss + 0.3 * p.command + 0.3 * p.weak_contact

    def hitting_rating(self) -> float:
        return 0.35 * self.contact + 0.30 * self.power + 0.20 * self.eye + 0.15 * self.speed

    def overall(self) -> float:
        """One number for sorting and the draft. Not shown to the player."""
        if self.is_pitcher:
            return self.pitching_rating()
        return 0.8 * self.hitting_rating() + 0.2 * self.fielding

    def short(self) -> str:
        if self.is_pitcher:
            arsenal = ", ".join(f"{k} {v:.0f}" for k, v in
                                sorted(self.pitches.items(), key=lambda kv: -kv[1])[:3] if v >= 5)
            return (f"{self.name} G{self.grade} P {self.throws} | velo {self.velocity:.0f}"
                    f"/{self.velocity_cap():.0f} stuff {self.stuff:.0f} ctrl {self.control:.0f}"
                    f"/{self.control_cap():.0f} | {arsenal}")
        return (f"{self.name} G{self.grade} {self.position} | con {self.contact:.0f} "
                f"pow {self.power:.0f} eye {self.eye:.0f} spd {self.speed:.0f}")


# ---------------------------------------------------------------- creation
def new_id(rng: random.Random, prefix: str = "p") -> str:
    return f"{prefix}{rng.getrandbits(40):010x}"


def random_name(rng: random.Random, surname: str | None = None) -> str:
    return (surname or rng.choice(SURNAMES)) + rng.choice(GIVEN)


# How often high-school kids already throw each pitch (before fit is applied).
PITCH_POPULARITY = {"slider": 1.0, "curve": 1.0, "changeup": 0.7,
                    "cutter": 0.35, "splitter": 0.35, "sinker": 0.3}


def starting_repertoire(p: Player, rng: random.Random) -> dict[str, float]:
    """The pitches a first-year shows up with, besides the fastball.

    Most kids bring one or two pitches that match their natural arm action:
    a supinator likely has a slider or curve, a pronator a changeup or
    splitter, a neutral arm anything. Opposite-motion pitches show up only
    rarely, and a few kids throw nothing but fastballs.
    """
    pot = p.con.potential
    count = rng.choices([0, 1, 2], weights=[0.5, 3, 1 + 2 * pot])[0]
    rep: dict[str, float] = {}
    pool = list(ALL_PITCHES)
    for _ in range(count):
        weights = [PITCH_POPULARITY[k] * p.pitch_learn_rate(k) ** 3 for k in pool]
        pitch = rng.choices(pool, weights=weights)[0]
        pool.remove(pitch)
        fit = 1.0 if p.pitch_aligned(pitch) else 0.6
        rep[pitch] = clamp((14 + 22 * pot) * fit + rng.gauss(0, 4), 5.0, 60.0)
    return rep


def generate_player(rng: random.Random, grade: int = 1, position: str | None = None,
                    quality: float = 0.5, con: Constitution | None = None,
                    name: str | None = None) -> Player:
    """Create a first-year player.

    quality (0-1) shifts the talent distribution, usually the school's
    reputation. Pass `con` to force a constitution (legend seeds do this).
    """
    position = position or rng.choice(POSITIONS)
    con = con or roll_constitution(rng, quality)
    pot = con.potential
    # A first-year is partway to adult height depending on growth type.
    progress = {"early": 0.985, "normal": 0.965, "late": 0.93}[con.growth_type]
    height = con.height_final_cm * progress
    weight = 59 + (height - 165) * 0.6 + con.frame * 10 + rng.gauss(0, 3)
    p = Player(id=new_id(rng), name=name or random_name(rng), grade=grade, position=position,
               throws="L" if rng.random() < LEFTY_THROW_SHARE[position] else "R",
               bats="L" if rng.random() < 0.3 else "R",
               con=con, height_cm=height, weight_kg=weight)
    if p.throws == "L":
        p.bats = "R" if rng.random() < LEFTY_BATS_RIGHT_SHARE else "L"
    p.family_id = new_id(rng, "f")
    p.arm_slot = rng.choices(ARM_SLOTS, weights=ARM_SLOT_WEIGHTS[p.throws])[0]

    p.velocity = min(p.velocity_cap() - rng.uniform(4, 12), 118 + 18 * pot + rng.gauss(0, 3))
    p.stuff = 18 + 22 * pot + rng.gauss(0, 5)
    p.control = min(p.control_cap() - 5, 18 + 20 * con.command_talent + rng.gauss(0, 5))
    p.stamina = 22 + 18 * pot + rng.gauss(0, 6)
    if p.is_pitcher:
        p.pitches = starting_repertoire(p, rng)
    p.contact = 20 + 22 * pot + rng.gauss(0, 6)
    p.power = min(p.power_cap(), 15 + 22 * pot * (0.5 + con.frame) + rng.gauss(0, 6))
    p.eye = min(p.eye_cap(), 20 + 20 * con.eye_talent + rng.gauss(0, 5))
    p.speed = min(p.speed_cap(), 30 + 30 * rng.random())
    p.fielding = 25 + 22 * pot + rng.gauss(0, 6)
    if p.is_pitcher:  # pitchers hit worse
        p.contact *= 0.6
        p.power *= 0.6
    for r in RATINGS:
        setattr(p, r, clamp(getattr(p, r), 5.0, 99.0))
    roll_sub_positions(p)
    return p
