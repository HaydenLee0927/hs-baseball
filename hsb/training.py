"""Weekly training, body growth, recovery and training injuries.

Each week every player gets one Assignment: a drill (focus) and an intensity.
Gains shrink as a rating nears its cap, and caps come from the hidden
constitution, so a fixed order such as "velocity to 150 first" is the wrong
answer for many players.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from .player import ALL_PITCHES, PITCH_POPULARITY, POSITIONS, Player, clamp


@dataclass(frozen=True)
class Drill:
    key: str
    label: str        # Korean label for the UI
    fatigue: float    # fatigue added at normal intensity (negative = recovery)
    rating: str | None = None   # which rating it raises, if it maps to one
    pace: float = 1.0           # some ratings are naturally slower to move


DRILLS: dict[str, Drill] = {d.key: d for d in (
    Drill("velocity", "구속: 하체·투구 메커니즘", 9, None, 1.0),
    Drill("stuff", "구위: 회전수·릴리스", 8, "stuff"),
    Drill("control", "제구: 불펜 반복 투구", 6, "control"),
    Drill("stamina", "스태미나: 러닝·장거리 투구", 10, "stamina"),
    Drill("pitch", "변화구 습득·연마", 7, None, 0.7),
    Drill("contact", "컨택: 배팅 연습", 7, "contact"),
    Drill("power", "파워: 웨이트·장타 연습", 9, "power"),
    Drill("eye", "선구안: 영상 분석·라이브 배팅", 6, "eye", 0.6),
    Drill("speed", "주력: 스프린트·주루", 8, "speed", 0.6),
    Drill("fielding", "수비: 펑고·포구", 6, "fielding", 1.3),
    Drill("strength", "근력: 웨이트 트레이닝(체중 증가)", 8, None),
    Drill("rest", "휴식", -25, None),
)}

# intensity -> (gain multiplier, fatigue multiplier, injury multiplier)
INTENSITY = {
    "light": (0.6, 0.5, 0.3),
    "normal": (1.0, 1.0, 1.0),
    "hard": (1.35, 1.6, 2.5),
}

WEEKS_PER_YEAR = 52
BASE_GAIN = 2.0
# Hitters learn more in games (game_experience) than before, so practice gives
# a little less: regulars end up ahead of the old curve, the bench behind it.
HITTER_PRACTICE = 0.85


@dataclass
class Assignment:
    """What one player does this week. The UI or a policy builds these."""

    focus: str = "rest"
    intensity: str = "normal"
    pitch: str | None = None    # for focus == "pitch": which pitch to work on
    position: str | None = None  # for focus == "fielding": a 부포지션 to practise (None: his own)

    def __post_init__(self) -> None:
        if self.focus not in DRILLS:
            raise ValueError(f"unknown drill {self.focus!r}")
        if self.intensity not in INTENSITY:
            raise ValueError(f"unknown intensity {self.intensity!r}")
        if self.position is not None and (self.position not in POSITIONS or self.position == "P"):
            raise ValueError(f"unknown fielding position {self.position!r}")


def gain(current: float, cap: float, base: float, rng: random.Random) -> float:
    """Gain that slows near the cap. Zero at or above the cap."""
    room = cap - current
    if room <= 0:
        return 0.0
    return base * (room / (room + 25)) * rng.uniform(0.6, 1.4)


def practise_position(p: Player, pos: str, base: float, rng: random.Random) -> None:
    """Fielding work at another spot: it becomes (or grows as) a 부포지션."""
    cur = p.fielding_at(pos)
    p.sub_fielding[pos] = clamp(cur + gain(cur, p.sub_fielding_cap(pos), base, rng))


def weight_limit(p: Player) -> float:
    """The most weight his frame holds (strength work and natural filling out stop here)."""
    return 70 + (p.height_cm - 170) * 0.8 + 18 * p.con.frame


NATURAL_WEIGHT_GAIN = 0.06     # kg a week: teenagers fill out (~3 kg a year) without weight work


def grow_body(p: Player, week_of_year: int) -> None:
    """Natural growth: weight fills out, height grows (late bloomers into their third year)."""
    if p.weight_kg < weight_limit(p):
        p.weight_kg += NATURAL_WEIGHT_GAIN
    remaining = p.con.height_final_cm - p.height_cm
    if remaining <= 0:
        return
    years_in = (p.grade - 1) + week_of_year / WEEKS_PER_YEAR
    speed = {"early": 0.010, "normal": 0.017, "late": 0.028}[p.con.growth_type]
    if p.con.growth_type == "late" and years_in < 1.0:
        speed *= 0.4  # late bloomers barely grow in the first year, then spurt
    step = remaining * speed
    p.height_cm += step
    p.weight_kg += step * 0.45


def max_pitches(p: Player) -> int:
    """How many secondary pitches he can carry well. Talent and feel add one each."""
    return 2 + (p.con.potential > 0.55) + (p.con.command_talent > 0.7)


def pick_pitch(p: Player, rng: random.Random) -> str:
    """Default pitch choice when the manager does not name one.

    Deepen the best pitch into a real weapon first, then add a new pitch
    (picked by fit and popularity, so two similar kids can still diverge),
    then polish whichever pitch has the most room.
    """
    owned = sorted(p.pitches, key=lambda k: -p.pitches[k])
    if owned and p.pitches[owned[0]] < 0.7 * p.pitch_cap(owned[0]):
        return owned[0]
    if len(owned) < max_pitches(p):
        pool = [k for k in ALL_PITCHES if k not in p.pitches]
        weights = [PITCH_POPULARITY[k] * p.pitch_learn_rate(k) ** 3 for k in pool]
        return rng.choices(pool, weights=weights)[0]
    return max(owned, key=lambda k: (p.pitch_cap(k) - p.pitches[k]) * p.pitch_learn_rate(k))


def injury_chance(p: Player, intensity: str) -> float:
    """Weekly chance of a training injury. Tired, fragile players on hard work get hurt."""
    _, _, inj_mult = INTENSITY[intensity]
    over = max(0.0, p.fatigue - 55) / 45            # 0 when fresh, 1 when exhausted
    return 0.002 + 0.05 * over * inj_mult * (1.4 - p.con.durability)


def train_week(p: Player, a: Assignment, rng: random.Random,
               days_factor: float = 1.0, coach_bonus: float = 1.0) -> str | None:
    """Apply one week of training. Returns "injury" if he got hurt, else None.

    days_factor: share of a normal training week available (game weeks are shorter).
    coach_bonus: hook for coaching staff quality later.
    """
    p.resting = a.focus == "rest"
    if p.injured:
        return None
    drill = DRILLS[a.focus]
    gain_mult, fat_mult, _ = INTENSITY[a.intensity]
    efficiency = coach_bonus * days_factor * gain_mult * (1.0 - p.fatigue / 160) * (0.5 + p.con.potential)
    base = BASE_GAIN * efficiency * drill.pace * (1.0 if p.is_pitcher else HITTER_PRACTICE)

    if a.focus == "velocity":
        # km/h, not a 1-99 rating, so it gets its own step size.
        p.velocity += gain(p.velocity, p.velocity_cap(), base * 0.6, rng)
    elif a.focus == "pitch":
        pitch = a.pitch or pick_pitch(p, rng)
        cur = p.pitches.get(pitch, 0.0)
        p.pitches[pitch] = cur + gain(cur, p.pitch_cap(pitch), base * p.pitch_learn_rate(pitch), rng)
    elif a.focus == "strength":
        # Adds weight the frame can hold: raises the velocity and power caps.
        if p.weight_kg < weight_limit(p):
            p.weight_kg += rng.uniform(0.2, 0.6) * efficiency
        # A stronger body also adds some 구위 and stamina, at a small cost in speed.
        p.stuff = clamp(p.stuff + gain(p.stuff, p.stuff_cap(), base * 0.4, rng))
        p.stamina = clamp(p.stamina + gain(p.stamina, p.stamina_cap(), base * 0.3, rng))
        p.speed = clamp(p.speed - 0.05)
    elif a.focus == "fielding" and a.position and a.position != p.position:
        practise_position(p, a.position, base * drill.pace, rng)
    elif drill.rating:
        r = drill.rating
        setattr(p, r, clamp(getattr(p, r) + gain(getattr(p, r), p.cap(r), base, rng)))

    if drill.fatigue > 0:
        p.fatigue = clamp(p.fatigue + drill.fatigue * fat_mult * days_factor, 0.0, 100.0)
        if rng.random() < injury_chance(p, a.intensity):
            p.injury_weeks = rng.randint(1, 4)
            return "injury"
    else:
        p.fatigue = clamp(p.fatigue + drill.fatigue, 0.0, 100.0)
    return None


# Rating points per out recorded / per plate appearance in real games, before
# the cap slowdown. Tuned so games are ~25-30% of a regular's yearly growth:
# who plays grows, the bench grows slower (and players choose schools by it).
EXPERIENCE_PER_OUT = {"control": 0.09, "stamina": 0.07, "stuff": 0.06}
EXPERIENCE_PER_PA = {"contact": 0.12, "eye": 0.10, "power": 0.08, "fielding": 0.10}
# First-years mostly learn in practice: missing games costs them little.
EXPERIENCE_GRADE = {1: 0.5, 2: 1.0, 3: 1.0}


def game_experience(p: Player, rng: random.Random, outs: int = 0, pa: int = 0,
                    pos: str | None = None) -> None:
    """Real games teach what practice can't. This is why giving the No. 2
    starter and the bench weekend-league innings pays off, instead of
    riding the ace in every game. `pos`: where he fielded (DH: nowhere)."""
    g = EXPERIENCE_GRADE.get(p.grade, 1.0)
    if outs:
        for r, k in EXPERIENCE_PER_OUT.items():
            setattr(p, r, clamp(getattr(p, r) + gain(getattr(p, r), p.cap(r), k * outs * g, rng)))
    if pa:
        for r, k in EXPERIENCE_PER_PA.items():
            if r != "fielding":
                setattr(p, r, clamp(getattr(p, r) + gain(getattr(p, r), p.cap(r), k * pa * g, rng)))
            elif pos and pos not in ("DH", "P"):
                if pos == p.position:
                    p.fielding = clamp(p.fielding + gain(p.fielding, p.fielding_cap(), k * pa * g, rng))
                else:
                    practise_position(p, pos, k * pa * g, rng)


def end_of_week(p: Player) -> None:
    """Weekly recovery and injury countdown."""
    p.fatigue = max(0.0, p.fatigue - 6)
    if p.injury_weeks > 0:
        p.injury_weeks -= 1
        p.fatigue = max(0.0, p.fatigue - 10)
    if p.suspended_weeks > 0:
        p.suspended_weeks -= 1
    # The arm recovers slowly, faster on a rest week.
    p.arm_health = min(100.0, p.arm_health + (3.0 if p.resting else 1.0))
