"""A school's baseball team: roster, lineup and pitching choices."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .player import Player
from .policies import AdaptiveCoach, TrainingPolicy
from .staff import PitchingPlan


def class_size(reputation: float) -> int:
    """Players a school takes in one grade. Real rosters (2026: 4,137 players
    on 104 teams): powerhouses 50-70, regional strong schools 30-40, about a
    fifth of schools under 28. Weak ~7 a grade, average ~12, best ~21."""
    return 5 + round(18 * max(0.0, reputation) ** 1.1)


def grade_positions(n: int) -> list[str]:
    """Positions for n players of one grade: about 40% pitchers, a catcher or two."""
    pitchers = round(0.4 * n)
    catchers = max(1, round(0.1 * n))
    field = ["SS", "CF", "2B", "3B", "1B", "LF", "RF"]
    rest = [field[i % len(field)] for i in range(max(0, n - pitchers - catchers))]
    return ["P"] * pitchers + ["C"] * catchers + rest


# How much each position's glove counts toward team defense.
POSITION_DEFENSE_WEIGHT = {"C": 1.6, "SS": 1.8, "2B": 1.4, "CF": 1.5, "3B": 1.0,
                           "LF": 0.6, "RF": 0.7, "1B": 0.4, "P": 0.4}


def draw_coach(team_id: str, year: int, reputation: float) -> tuple[float, float]:
    """An AI school's head coach (지도력, 용병술): better schools tend to have better
    coaches, with a lot of spread. Own RNG, so it never shifts the world's stream."""
    rng = random.Random(f"aicoach:{team_id}:{year}")
    q = 0.3 + 0.5 * reputation
    return tuple(min(0.95, max(0.05, rng.gauss(q, 0.15))) for _ in range(2))  # type: ignore[return-value]


FIELD_POSITIONS = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH")
# Order in which unmatched players fill the hard positions first, DH last.
_HARD_FIRST = ("C", "SS", "CF", "2B", "3B", "RF", "LF", "1B", "DH")
OFF_POSITION_GLOVE = 0.85   # fielding multiplier away from a player's own position


@dataclass
class LineupPlan:
    """The manager's own lineup: batting order (9 ids) and where each one plays.
    Every position in FIELD_POSITIONS appears exactly once."""
    order: list[str]
    positions: dict[str, str]


@dataclass
class Team:
    id: str
    name: str
    region: str
    reputation: float                      # 0 weak ... 1 powerhouse
    roster: list[Player] = field(default_factory=list)
    policy: TrainingPolicy = field(default_factory=AdaptiveCoach)
    is_user: bool = False
    staff_plan: "PitchingPlan | None" = None   # None: head coach uses staff.auto_plan
    promised: tuple[str, ...] = ()          # player ids promised a starting spot (scouting)
    league_group: str = ""                  # weekend-league group (조); "" = the whole region
    coach_teaching: float = 0.45            # AI schools' head coach 지도력 / 용병술 (rivals.py);
    coach_sense: float = 0.45               # the user's own coach lives in coaches.py
    lineup_plan: "LineupPlan | None" = None  # None: the head coach picks (auto_lineup)

    @property
    def coach_efficiency(self) -> float:
        """Training efficiency from the head coach: 0.85 ... 1.15 (as the user's coach)."""
        return 0.85 + 0.3 * self.coach_teaching

    @property
    def group(self) -> str:
        """The weekend-league table this school plays in."""
        return self.league_group or self.region

    def healthy(self) -> list[Player]:
        return [p for p in self.roster if p.available]

    def auto_lineup(self) -> list[Player]:
        """Best nine healthy hitters. Pitchers fill in if short."""
        healthy = self.healthy()
        # Promised starters play first, even over a better senior.
        hitters = sorted((p for p in healthy if not p.is_pitcher),
                         key=lambda p: (p.id in self.promised, p.hitting_rating()), reverse=True)[:9]
        if len(hitters) < 9:
            extra = sorted((p for p in healthy if p.is_pitcher and p not in hitters),
                           key=Player.hitting_rating, reverse=True)
            hitters += extra[: 9 - len(hitters)]
        if len(hitters) < 9:
            # Forfeit-level emergency: reuse hitters so the sim never crashes.
            hitters += hitters[: 9 - len(hitters)] or self.roster[:9]
        return hitters

    def suggest_positions(self, players: list[Player]) -> dict[str, str]:
        """Give nine players nine different positions: own position first, then
        the best gloves take the hard spots and the worst bat-first player is DH."""
        free = list(FIELD_POSITIONS)
        out: dict[str, str] = {}
        for p in players:
            if p.position in free and p.position != "P" and p.id not in out:
                out[p.id] = p.position
                free.remove(p.position)
        rest = sorted((p for p in players if p.id not in out), key=lambda p: p.fielding, reverse=True)
        for p, pos in zip(rest, [x for x in _HARD_FIRST if x in free]):
            out[p.id] = pos
        return out

    def resolve_lineup(self) -> tuple[list[Player], dict[str, str], dict[str, str]]:
        """(nine players in batting order, id -> position, replaced) for the next game.
        With the manager's plan, a player who is injured, suspended or gone is
        replaced in his slot by the best healthy bench hitter (own position
        first); `replaced` maps the stand-in's id to the id he replaced."""
        plan = self.lineup_plan
        if plan is None:
            auto = self.auto_lineup()
            return auto, {}, {}
        by_id = {p.id: p for p in self.roster}
        reserved = set(plan.order)
        bench = sorted((p for p in self.healthy() if p.id not in reserved and not p.is_pitcher),
                       key=Player.hitting_rating, reverse=True)
        bench += sorted((p for p in self.healthy() if p.id not in reserved and p.is_pitcher),
                        key=Player.hitting_rating, reverse=True)
        out: list[Player] = []
        pos: dict[str, str] = {}
        replaced: dict[str, str] = {}
        for pid in plan.order:
            slot = plan.positions[pid]
            p = by_id.get(pid)
            if p is None or not p.available:
                same = [b for b in bench if b.position == slot]
                p = (same or bench or [None])[0]
                if p is None:           # nobody left: play the injured one, the sim must not crash
                    p = by_id.get(pid) or self.roster[0]
                else:
                    bench.remove(p)
                    replaced[p.id] = pid
            out.append(p)
            pos[p.id] = slot
        return out, pos, replaced

    def lineup(self) -> list[Player]:
        return self.resolve_lineup()[0]

    def defense(self, lineup: list[Player]) -> float:
        """Team defense: fielding averaged with more weight on the hard positions.
        A player away from his own position (manager's lineup) fields worse."""
        slots = self.resolve_lineup()[1] if self.lineup_plan else {}
        num = den = 0.0
        for p in lineup:
            where = slots.get(p.id, p.position)
            if where == "DH":
                continue
            w = POSITION_DEFENSE_WEIGHT.get(where, 1.0)
            glove = p.fielding * (1.0 if where == p.position else OFF_POSITION_GLOVE)
            num += glove * w
            den += w
        return num / max(1e-9, den)

    def pitchers_for(self, day: int) -> list[Player]:
        """Pitchers allowed to throw on `day` (healthy and past mandatory rest), best first.

        Pitchers on a rest week go last, so resting really lowers their fatigue.
        """
        ok = [p for p in self.healthy() if p.is_pitcher and p.rest_until_day <= day]
        return sorted(ok, key=lambda p: (not p.resting, p.fatigue < 70, p.pitching_rating()), reverse=True)

    def emergency_pitchers(self, day: int) -> list[Player]:
        """Position players who could pitch if every real pitcher is used up."""
        ok = [p for p in self.healthy() if not p.is_pitcher and p.rest_until_day <= day]
        return sorted(ok, key=Player.pitching_rating, reverse=True)

    def mean(self, attr: str, players: list[Player] | None = None) -> float:
        ps = players if players is not None else self.lineup()
        return sum(getattr(p, attr) for p in ps) / max(1, len(ps))

    def strength(self) -> float:
        """Rough team strength, for seeding and reputation updates."""
        staff = sorted((p.pitching_rating() for p in self.roster if p.is_pitcher), reverse=True)[:3]
        bats = [p.hitting_rating() for p in self.lineup()]
        return 0.45 * (sum(staff) / max(1, len(staff))) + 0.55 * (sum(bats) / max(1, len(bats)))
