"""Extension points for systems that are still being designed.

The engine calls these objects at fixed moments in the year. Each one has a
small default so the season runs today; the scouting, legend-recruit,
transfer and event designs can replace them later without touching the
season loop. Any class with the right methods works (these are Protocols,
so there is no base class to inherit).

    Hooks.recruits     who joins which school each spring
    Hooks.scouting     what the manager is allowed to see about a player
    Hooks.opponent_ai  how a team pitches against a given lineup (rivals.py adapts to the user)
    Hooks.transfers    the fall transfer window (스토브리그, transfers.py)
    Hooks.events       special events each week (events.py, text in data/events.json)
    Hooks.pro_career   yearly pro stats for drafted graduates
"""
from __future__ import annotations

import random
import zlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

from . import rules
from .constitution import Constitution, roll_constitution
from .player import POSITIONS, Player, generate_player, random_name

if TYPE_CHECKING:
    from .engine import Engine
    from .team import Team
    from .calendar import WeekSpec
    from .world import GraduateRecord


@dataclass
class Event:
    """Something that happened, for the UI's news feed."""

    kind: str                       # injury / legend_arrival / transfer / draft / ...
    text: str                       # Korean, ready to show
    team_id: str | None = None
    player_id: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


# ================================================================ recruits
class RecruitSource(Protocol):
    def recruits(self, engine: "Engine", year: int, rng: random.Random) -> list[tuple[str, Player]]:
        """Return (team_id, first-year player) pairs for next spring."""
        ...


def freshman_target(team: "Team") -> int:
    """How many first-years a school gets. Better reputation, bigger class."""
    from .team import class_size
    return class_size(team.reputation)


class RandomRecruits:
    """Default: fill each school's class with random kids of matching quality.

    Runs last, so it only fills what the other sources left open.
    """

    def recruits(self, engine: "Engine", year: int, rng: random.Random) -> list[tuple[str, Player]]:
        out = []
        for team in engine.world.teams:
            have = len(engine.world.incoming.get(team.id, []))
            need = freshman_target(team) + rng.randint(-1, 1) - have
            have_p = sum(p.is_pitcher for p in engine.world.incoming.get(team.id, []))
            for i in range(max(0, need)):
                pos = "P" if i < round(0.4 * (need + have)) - have_p else rng.choice(POSITIONS[1:])
                q = max(0.0, min(1.0, team.reputation + rng.gauss(0, 0.1)))
                out.append((team.id, generate_player(rng, position=pos, quality=q)))
        return out


@dataclass
class LegendSeed:
    """A fixed 'this world's superstar' who appears in every save.

    Identity is fixed; the exact year inside the window and the school he
    ends up at change from save to save (see the design report).
    """

    legend_id: str
    name: str
    position: str
    throws: str
    bats: str
    region: str
    first_year_offset: int          # window start, years after the save begins
    window: int = 3                 # window length in years
    con: dict[str, float | str] = field(default_factory=dict)   # constitution overrides
    values: str = "playing_time"    # what he cares about when picking a school
    elite: bool = False             # the one 특급 of his class (more buzz, higher ceiling)
    arm_slot: str | None = None     # pitchers: fixed form (player.ARM_SLOTS); None = rolled


class LegendSeedSource:
    """Places legend seeds. Placeholder rule until the scouting design lands:
    the legend goes to a school in his region, weighted by reputation, and the
    user's school gets extra weight if it scouted him (scouting.interest)."""

    def __init__(self, seeds: list[LegendSeed]):
        self.seeds = seeds
        self.arrival: dict[str, int] = {}     # legend_id -> year, rolled per save

    def roll_arrivals(self, start_year: int, rng: random.Random) -> None:
        for s in self.seeds:
            self.arrival[s.legend_id] = start_year + s.first_year_offset + rng.randrange(s.window)

    def recruits(self, engine: "Engine", year: int, rng: random.Random) -> list[tuple[str, Player]]:
        if not self.arrival:
            self.roll_arrivals(engine.world.start_year, rng)
        out = []
        for s in self.seeds:
            if self.arrival.get(s.legend_id) != year:
                continue
            base = roll_constitution(rng, quality=0.9)
            con = Constitution(**{**base.__dict__, **s.con})
            p = generate_player(rng, position=s.position, con=con, name=s.name)
            p.throws, p.bats, p.legend_id, p.origin = s.throws, s.bats, s.legend_id, "legend"
            schools = [t for t in engine.world.teams if t.region == s.region] or engine.world.teams
            weights = [t.reputation ** 2 * (1 + engine.hooks.scouting.interest(engine, t, p))
                       for t in schools]
            team = rng.choices(schools, weights=weights)[0]
            out.append((team.id, p))
        return out


class AlumniReturn:
    """A graduate's younger brother enrolls a few years later, or much later his son.

    The kid shares the family name, family_id and part of the constitution.
    A son can come only in a window of years, so that relatives stay a small
    share of each class instead of growing every year with the alumni list.
    """

    SON_WINDOW_YEARS = 5      # son_after_years .. +4: about 1 graduate in 5 has a son

    def __init__(self, sibling_chance: float = 0.06, son_chance: float = 0.04,
                 son_after_years: int = 25):
        self.sibling_chance = sibling_chance
        self.son_chance = son_chance
        self.son_after_years = son_after_years

    def recruits(self, engine: "Engine", year: int, rng: random.Random) -> list[tuple[str, Player]]:
        out = []
        for g in engine.world.graduates:
            gap = year - g.year
            if 1 <= gap <= 3 and not g.sibling_done and rng.random() < self.sibling_chance:
                g.sibling_done = True
                out.append((g.school_id, self._relative(g, rng, "sibling")))
            elif (self.son_after_years <= gap < self.son_after_years + self.SON_WINDOW_YEARS
                  and not g.son_done and rng.random() < self.son_chance):
                g.son_done = True
                out.append((g.school_id, self._relative(g, rng, "son")))
        return out

    @staticmethod
    def _relative(g: "GraduateRecord", rng: random.Random, kind: str) -> Player:
        parent = g.constitution
        base = roll_constitution(rng, quality=0.5)
        # Body type and arm action run in families; talent only partly.
        con = Constitution(
            growth_type=parent.growth_type if rng.random() < 0.6 else base.growth_type,
            height_final_cm=(parent.height_final_cm + base.height_final_cm) / 2 + rng.gauss(0, 2),
            frame=(parent.frame + base.frame) / 2,
            spin_tendency=max(-1.0, min(1.0, 0.7 * parent.spin_tendency + 0.3 * base.spin_tendency)),
            command_talent=(parent.command_talent + base.command_talent) / 2,
            eye_talent=(parent.eye_talent + base.eye_talent) / 2,
            durability=base.durability,
            potential=max(0.05, min(1.0, 0.5 * parent.potential + 0.5 * base.potential)),
            speed_talent=(parent.speed_talent + base.speed_talent) / 2,
            pull_tendency=max(-1.0, min(1.0, 0.5 * parent.pull_tendency + 0.5 * base.pull_tendency)),
        )
        pos = g.position if rng.random() < 0.5 else rng.choice(POSITIONS)
        p = generate_player(rng, position=pos, con=con, name=random_name(rng, g.name[0]))
        p.family_id, p.origin = g.family_id, kind
        # arm action often runs in the family (but a lefty submariner stays a near-myth)
        if rng.random() < 0.5 and not (p.throws == "L" and g.arm_slot == "under"):
            p.arm_slot = g.arm_slot
        return p


# ================================================================ scouting
class ScoutingModel(Protocol):
    def report(self, player: Player, looks: int) -> dict[str, Any]:
        """What the manager sees after `looks` observations."""
        ...

    def interest(self, engine: "Engine", team: "Team", player: Player) -> float:
        """How much this school's scouting raises its pull on a recruit (0 = none)."""
        ...

    def scout_week(self, engine: "Engine", hours: float, rng: random.Random) -> list[Event]:
        """The user spent `hours` of this week's coach time scouting."""
        ...


class RangeScouting:
    """Default: ratings show as ranges that narrow with more looks.
    Hidden traits turn into hints after enough looks."""

    def report(self, player: Player, looks: int) -> dict[str, Any]:
        width = 20 / (1 + looks)
        rng = random.Random(zlib.crc32(f"{player.id}:{looks}".encode()))
        def rng_range(v: float) -> tuple[int, int]:
            centre = v + rng.uniform(-width / 2, width / 2)
            return round(centre - width / 2), round(centre + width / 2)
        keys = (("velocity", "stuff", "control", "stamina") if player.is_pitcher
                else ("contact", "power", "eye", "speed", "fielding"))
        out: dict[str, Any] = {k: rng_range(getattr(player, k)) for k in keys}
        hints = []
        if looks >= 3 and player.is_pitcher:
            t = player.con.spin_tendency
            if t < -0.3:
                hints.append("손목이 바깥으로 도는 경향")
            elif t > 0.3:
                hints.append("손목이 안쪽으로 도는 경향")
        if looks >= 4 and player.con.growth_type == "late":
            hints.append("아직 몸이 덜 자란 듯")
        out["hints"] = hints
        return out

    def interest(self, engine: "Engine", team: "Team", player: Player) -> float:
        return 0.0

    def scout_week(self, engine: "Engine", hours: float, rng: random.Random) -> list[Event]:
        return []   # the map-based scouting design plugs in here


# ================================================================ opponents
class OpponentAI(Protocol):
    def choose_approach(self, defense: "Team", offense: "Team") -> str:
        """Pitching approach ("normal", "attack", "careful") vs this lineup."""
        ...


class ScoutingReportAI:
    """Default: read the other lineup and adjust. Power-heavy lineups get
    careful pitching (fewer HR, more walks); weak, contact-only lineups get
    attacked in the zone. This is what makes a one-note offense counterable."""

    def choose_approach(self, defense: "Team", offense: "Team") -> str:
        lineup = offense.lineup()
        power = sum(p.power for p in lineup) / len(lineup)
        contact = sum(p.contact for p in lineup) / len(lineup)
        if power - contact > 6:
            return "careful"
        if power < 40:
            return "attack"
        return "normal"


# ================================================================ transfers
class TransferMarket(Protocol):
    def on_window_week(self, engine: "Engine", rng: random.Random) -> list[Event]: ...


def transfer_ban_weeks(to_team: "Team") -> int:
    """Weeks a transfer sits out under the rules in rules.py."""
    if len(to_team.roster) < rules.SMALL_ROSTER_EXCEPTION:
        return 0
    return rules.TRANSFER_BAN_WEEKS


def move_player(engine: "Engine", p: Player, to_team: "Team") -> Event:
    """Move a player between schools and apply the eligibility ban."""
    src = engine.world.team(p.school_id)
    src.roster.remove(p)
    ban = transfer_ban_weeks(to_team)
    to_team.roster.append(p)
    p.school_id, p.origin = to_team.id, "transfer"
    p.joined_week = engine.world.abs_week
    p.suspended_weeks = max(p.suspended_weeks, ban)
    return Event("transfer", f"{p.name}: {src.name} → {to_team.name} 전학 (출장정지 {ban}주)",
                 to_team.id, p.id, {"from": src.id, "ban_weeks": ban})


class NoTransfers:
    """Default: nobody moves. The design thread will replace this."""

    def on_window_week(self, engine: "Engine", rng: random.Random) -> list[Event]:
        return []


# ================================================================ events
class EventHook(Protocol):
    def start_week(self, engine: "Engine") -> list[Event]:
        """Before the week: settle decisions the manager left open."""
        ...

    def on_week(self, engine: "Engine", spec: "WeekSpec", rng: random.Random) -> list[Event]: ...

    def training_factor(self, engine: "Engine", p: Player) -> float:
        """Training share for one of the user's players (1.0 = no change)."""
        ...

    def banned(self, engine: "Engine", team: "Team") -> bool:
        """True while the team is barred from national tournaments."""
        ...

    def draft_pool(self, engine: "Engine", seniors: list[Player]) -> list[Player]: ...

    def after_draft(self, engine: "Engine", picks: dict[str, tuple[int, int]]) -> list[Event]:
        """May remove picks (in place) before they are final."""
        ...


class NoEvents:
    def start_week(self, engine: "Engine") -> list[Event]:
        return []

    def on_week(self, engine: "Engine", spec: "WeekSpec", rng: random.Random) -> list[Event]:
        return []

    def training_factor(self, engine: "Engine", p: Player) -> float:
        return 1.0

    def banned(self, engine: "Engine", team: "Team") -> bool:
        return False

    def draft_pool(self, engine: "Engine", seniors: list[Player]) -> list[Player]:
        return seniors

    def after_draft(self, engine: "Engine", picks: dict[str, tuple[int, int]]) -> list[Event]:
        return []


# ================================================================ pro career
class ProCareerModel(Protocol):
    def season_line(self, g: "GraduateRecord", rng: random.Random) -> dict[str, Any]: ...

    def retired(self, g: "GraduateRecord") -> bool: ...


class SimpleProCareer:
    """Default: one rough stat line per pro year, from overall and potential.
    No pro-league sim, per the design decision. A career ends after
    MAX_SEASONS, or when he spends RELEASED_AFTER straight seasons in 2군."""

    MAX_SEASONS = 15
    RELEASED_AFTER = 3

    def retired(self, g: "GraduateRecord") -> bool:
        s = g.pro_seasons
        last = [x["level"] for x in s[-self.RELEASED_AFTER:]]
        return len(s) >= self.MAX_SEASONS or (len(last) == self.RELEASED_AFTER and set(last) == {"2군"})

    def season_line(self, g: "GraduateRecord", rng: random.Random) -> dict[str, Any]:
        yrs = len(g.pro_seasons)
        peak = 6 - abs(yrs - 7) * 0.5
        quality = g.overall / 60 + g.constitution.potential * 0.5 + peak * 0.05 + rng.gauss(0, 0.15)
        if g.position == "P":
            era = max(1.8, 6.5 - 3.0 * quality)
            return {"level": "1군" if quality > 1.0 else "2군", "ERA": round(era, 2),
                    "IP": round(max(5.0, 40 + 120 * (quality - 0.7)), 1)}
        avg = min(0.340, max(0.180, 0.200 + 0.07 * quality))
        return {"level": "1군" if quality > 1.0 else "2군", "AVG": round(avg, 3),
                "HR": max(0, round(20 * (quality - 0.6) + rng.gauss(0, 3)))}


# ================================================================ bundle
def _map_scouting() -> "ScoutingModel":
    from .scouting import MapScouting      # scouting.py imports this module
    return MapScouting()


def _transfer_market() -> "TransferMarket":
    from .transfers import TransferMarket as Market   # transfers.py imports this module
    return Market()


def _rival_ai() -> "OpponentAI":
    from .rivals import RivalAI            # rivals.py imports this module
    return RivalAI()


def _season_events() -> "EventHook":
    from .events import SeasonEvents       # events.py imports this module
    return SeasonEvents()


@dataclass
class Hooks:
    recruits: list[RecruitSource] = field(default_factory=lambda: [AlumniReturn(), RandomRecruits()])
    scouting: ScoutingModel = field(default_factory=_map_scouting)
    opponent_ai: OpponentAI = field(default_factory=_rival_ai)
    transfers: TransferMarket = field(default_factory=_transfer_market)
    events: EventHook = field(default_factory=_season_events)
    pro_career: ProCareerModel = field(default_factory=SimpleProCareer)

    def __post_init__(self) -> None:
        # Map scouting also decides where its prospects enroll: it runs first,
        # before alumni returns and the random fill.
        if hasattr(self.scouting, "recruits") and self.scouting not in self.recruits:
            self.recruits.insert(0, self.scouting)   # type: ignore[arg-type]
