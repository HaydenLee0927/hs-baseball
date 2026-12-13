"""Rival schools that adapt to the user's team (Hooks.opponent_ai).

Every AI school reads the user's team from what it could know: how often it
has played the user lately, whether they share a weekend-league group, and
how famous each school is (a strong program studies more; a famous user
school gets studied by everyone). That knowledge, 0-1, sets how far it
adapts. Three adaptations, each with a counter:

    pitch around   A scouted slugger gets nothing good to hit (many walks,
                   few extra-base hits). Counter: who bats behind him.
    grind the ace  A rival that has studied the user's expected starter
                   works deep counts against him (one more pitch per plate
                   appearance), so he reaches his pitch target sooner and the
                   bullpen comes in earlier. It predicts the starter from the
                   user's rotation and rest days. Counter: a surprise starter
                   (다음 경기 선발 지정), a higher pitch target (more rest days
                   after), or a bullpen that can carry the late innings.
    recruiting     When the user goes after a good middle-school prospect,
                   word gets around: a strong rival in his region makes an
                   offer too, fitted to what the kid wants if the rival knows
                   the user well. Counter: interviews and the right promises.

Besides adapting, every AI school has its own head coach (Team.coach_teaching,
coach_sense), which RivalAI.coach_plan turns into game-day choices:

    training       지도력 sets how well the school's players grow (0.85-1.15x,
                   as for the user's own head coach), so school strength follows
                   the coach. Coaches turn over now and then (coaches_new_year).
    saving the ace A coach with some 용병술 keeps his ace out of league games
                   against clearly weaker schools. He starts the ace against a
                   peer or better, in tournaments, and against the user whenever
                   he knows the user's team well. So a well-informed rival's ace
                   is rested and ready when it plays us.
    pulling        Sharper 용병술 pulls a tiring pitcher sooner.

No meta shifts: nothing changes in games between AI schools, and nothing
league-wide drifts over the years. Only the user's opponents react, and
only to what the user actually does.
"""
from __future__ import annotations

import copy
import random
from typing import TYPE_CHECKING

from .atbat import CENTRE
from .game import GamePlan, GameResult
from .hooks import Event, ScoutingReportAI
from .staff import TIRED_PULL, auto_plan, choose_starter
from .team import draw_coach

if TYPE_CHECKING:
    from .engine import Engine
    from .player import Player
    from .team import Team

MEETING_YEARS = 2            # games against the user this recent count as scouting
GRIND_FROM = 0.5             # knowledge needed to have a plan against the user's starter
SLUGGER_POWER = CENTRE["power"] + 4   # pitched around only if this strong
MAX_PITCH_AROUND = 3
ACE_FOR_USER = 0.5           # knowledge at which a rival starts its ace against the user
HOLD_ACE_SENSE = 0.4         # 용병술 needed to think of saving the ace at all
PEER_GAP = 0.1               # a league opponent this far below is "clearly weaker"
TURNOVER = 0.1               # yearly chance an AI school changes head coach
RECRUIT_FROM = 0.35          # knowledge needed to notice the user's recruiting
RECRUIT_CHANCE = 0.35        # per week, once the user has shown interest
FIT_FROM = 0.6               # knowledge needed to fit the offer to the kid's values
VALUE_PROMISE = {"playing_time": ["starter"], "hometown": ["dorm"], "coach_trust": ["coaching"],
                 "academics": ["academics"], "prestige": []}


class RivalAI(ScoutingReportAI):
    def __init__(self) -> None:
        self.met: dict[str, list[int]] = {}       # AI team id -> years of games vs the user
        self.countered: set[str] = set()          # prospect ids a rival already went after

    # ------------------------------------------------------------ knowledge
    def knowledge(self, engine: "Engine", rival: "Team") -> float:
        w = engine.world
        user = w.user_team
        years = [y for y in self.met.get(rival.id, []) if y > w.year - MEETING_YEARS]
        k = (0.3 * rival.reputation + 0.3 * user.reputation
             + 0.25 * (rival.group == user.group) + 0.15 * len(years))
        return min(1.0, k)

    def note_game(self, engine: "Engine", g: GameResult) -> None:
        uid = engine.world.user_team_id
        other = g.away_id if g.home_id == uid else g.home_id
        years = [y for y in self.met.get(other, []) if y > engine.world.year - MEETING_YEARS]
        self.met[other] = years + [engine.world.year]

    # ------------------------------------------------------------ games
    def game_plan(self, engine: "Engine", rival: "Team", user: "Team", day: int,
                  league: bool) -> GamePlan | None:
        k = self.knowledge(engine, rival)
        sluggers = sorted((p for p in user.lineup() if p.power >= SLUGGER_POWER),
                          key=lambda p: -p.power)[: round(MAX_PITCH_AROUND * k)]
        grind = frozenset([self.expected_starter(user, day, league).id]) if k >= GRIND_FROM else frozenset()
        if not sluggers and not grind:
            return None
        return GamePlan(pitch_around=frozenset(p.id for p in sluggers), grind=grind)

    def coach_plan(self, engine: "Engine", team: "Team", opp: "Team", league: bool) -> dict:
        """Game-day settings from an AI school's head coach (every game it plays)."""
        hold = False
        if league and team.coach_sense >= HOLD_ACE_SENSE:
            important = opp.reputation >= team.reputation - PEER_GAP or (
                opp.is_user and self.knowledge(engine, team) >= ACE_FOR_USER)
            hold = not important
        return {"hold_ace": hold, "tired_pull": TIRED_PULL - 0.12 * (1 - team.coach_sense)}

    def coaches_new_year(self, engine: "Engine") -> None:
        """Coaches stay and school and coach pull each other along, or the school hires anew."""
        w = engine.world
        rng = random.Random(f"aicoach-year:{w.seed}:{w.year}")
        for t in w.teams:
            if t.is_user:
                continue
            if rng.random() < TURNOVER:
                t.coach_teaching, t.coach_sense = draw_coach(f"{t.id}:{w.year}", w.year, t.reputation)
            else:
                goal = 0.3 + 0.5 * t.reputation
                t.coach_teaching += 0.1 * (goal - t.coach_teaching)
                t.coach_sense = min(0.95, t.coach_sense + 0.02 * (1 - t.coach_sense))

    def view(self, engine: "Engine", rival: "Team") -> dict:
        """What the rival-school panel shows: the rival's head coach and how well it knows us."""
        k = self.knowledge(engine, rival)
        user = engine.world.user_team
        saves = rival.coach_sense >= HOLD_ACE_SENSE
        if not saves:
            ace = "에이스를 아끼지 않는다"
        elif k >= ACE_FOR_USER:
            ace = "약한 팀 상대로는 에이스를 아끼지만, 우리와는 에이스로 맞붙는다"
        else:
            ace = "약한 팀 상대로는 에이스를 아낀다"
        seen = [y for y in self.met.get(rival.id, []) if y > engine.world.year - MEETING_YEARS]
        return {"id": rival.id, "name": rival.name, "region": rival.region, "group": rival.group,
                "teaching": round(rival.coach_teaching * 100), "game_sense": round(rival.coach_sense * 100),
                "knowledge": round(k * 100), "meetings": len(seen),
                "same_group": rival.group == user.group, "ace_note": ace,
                "studies_starter": k >= GRIND_FROM, "pitch_around": round(MAX_PITCH_AROUND * k)}

    @staticmethod
    def expected_starter(user: "Team", day: int, league: bool) -> "Player":
        """Who the user would start by his rotation and the rest rule. A one-game
        surprise (next_starter) is exactly what a rival cannot see coming."""
        plan = copy.copy(user.staff_plan or auto_plan(user))
        plan.next_starter = None
        return choose_starter(user, plan, day, league)

    # ------------------------------------------------------------ recruiting
    def on_week(self, engine: "Engine", rng: random.Random) -> list[Event]:
        sc = engine.hooks.scouting
        w = engine.world
        out: list[Event] = []
        for pr in getattr(sc, "prospects", []):
            if pr.id in self.countered or pr.committed_to:
                continue
            if pr.offer is None and pr.interviews == 0:
                continue                           # the user has not shown interest
            if not (pr.legend_id or pr.player.overall() >= 30):
                continue
            rivals = sorted((t for t in w.teams if not t.is_user and t.region == pr.region
                             and t.reputation >= 0.4 and t.id not in pr.ai_offers),
                            key=lambda t: -self.knowledge(engine, t) * t.reputation)
            if not rivals:
                continue
            t = rivals[0]
            k = self.knowledge(engine, t)
            if k < RECRUIT_FROM or rng.random() > RECRUIT_CHANCE:
                continue
            from .scouting import _ai_style         # scouting.py imports hooks, like this module
            pr.ai_offers[t.id] = list(VALUE_PROMISE[pr.values]) if k >= FIT_FROM else _ai_style(t)
            self.countered.add(pr.id)
            out.append(Event("rival_recruit", f"[소문] {t.name}도 {pr.player.name}에게 손을 뻗었다고 합니다",
                             w.user_team_id, pr.id, {"team": t.id}))
        return out
