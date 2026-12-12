"""A school's baseball team: roster, lineup and pitching choices."""
from __future__ import annotations

from dataclasses import dataclass, field

from .player import Player
from .policies import AdaptiveCoach, TrainingPolicy


@dataclass
class Team:
    id: str
    name: str
    region: str
    reputation: float                      # 0 weak ... 1 powerhouse
    roster: list[Player] = field(default_factory=list)
    policy: TrainingPolicy = field(default_factory=AdaptiveCoach)
    is_user: bool = False

    def healthy(self) -> list[Player]:
        return [p for p in self.roster if p.available]

    def lineup(self) -> list[Player]:
        """Best nine healthy hitters. Pitchers fill in if short."""
        healthy = self.healthy()
        hitters = sorted((p for p in healthy if not p.is_pitcher),
                         key=Player.hitting_rating, reverse=True)[:9]
        if len(hitters) < 9:
            extra = sorted((p for p in healthy if p.is_pitcher and p not in hitters),
                           key=Player.hitting_rating, reverse=True)
            hitters += extra[: 9 - len(hitters)]
        if len(hitters) < 9:
            # Forfeit-level emergency: reuse hitters so the sim never crashes.
            hitters += hitters[: 9 - len(hitters)] or self.roster[:9]
        return hitters

    def defense(self, lineup: list[Player]) -> float:
        return sum(p.fielding for p in lineup) / max(1, len(lineup))

    def pitchers_for(self, day: int) -> list[Player]:
        """Pitchers allowed to throw on `day` (healthy and past mandatory rest), best first."""
        ok = [p for p in self.healthy() if p.is_pitcher and p.rest_until_day <= day]
        return sorted(ok, key=lambda p: (p.fatigue < 70, p.pitching_rating()), reverse=True)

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
