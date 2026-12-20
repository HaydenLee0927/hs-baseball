"""The Engine: the one object a UI (web, Electron, Godot, ...) talks to.

    engine = Engine.new(seed=42)
    engine.set_team_plan("velocity", "normal")   # manager's weekly commands
    report = engine.advance_week()                # simulate one week
    data = to_data(report)                        # JSON-ready dict for the UI

Each week runs in this order:
    1. training and body growth for every player in every school
    2. this week's games or calendar event (league round, tournament,
       draft, transfer window, recruiting, graduation)
    3. special events hook (events.py; open decisions settle before step 1)
    4. weekly recovery
    5. move the date forward (and roll over the school year after week 51)

Everything random comes from the one seeded RNG in the Engine, so a save
created with the same seed plays out the same way (no rerolling).
"""
from __future__ import annotations

import copy
import dataclasses
import os
import pickle
import random
from dataclasses import dataclass, field

from .career import Career
from .coaches import CoachingStaff
from .calendar import CALENDAR, TOURNAMENTS, WEEKS_PER_YEAR, WeekSpec, is_quiet
from .competitions import KnockoutResult, Standings, round_robin_rounds, run_knockout
from .dialogue import say
from .draft import go_to_college, run_draft
from .game import GamePlan, GameResult, play_game
from .hooks import AlumniReturn, Event, Hooks
from .player import Player
from .stats import add_game
from .team import FIELD_POSITIONS, LineupPlan, Team
from .policies import AutoCoach
from .staff import PitchingPlan, auto_plan
from .training import Assignment, end_of_week, game_experience, grow_body, train_week
from .world import GraduateRecord, World, create_world, reputation_at

LEAGUE_DAY = 5   # weekend league games are on Saturday (weekday 5)

# National tournaments play a round every other day, so the rest rule lets an
# ace start about every other round: spend him early or save him for the final.
TOURNAMENT_DAYS_BETWEEN_ROUNDS = 2

# One weekly budget of coach time shared by training and scouting.
COACH_HOURS_PER_WEEK = 10.0
# Coach hours of watching one of your own players per hidden trait revealed.
OBSERVE_HOURS_PER_TRAIT = 6.0
# Share of training efficiency lost when every hour goes to scouting.
SCOUTING_TRAINING_COST = 0.6


@dataclass
class WeekReport:
    year: int
    week: int
    month: str
    phase: str
    label: str
    games: list[GameResult] = field(default_factory=list)       # every game this week
    events: list[Event] = field(default_factory=list)
    tournament: KnockoutResult | None = None

    def user_games(self, team_id: str) -> list[GameResult]:
        return [g for g in self.games if team_id in (g.home_id, g.away_id)]


class Engine:
    transfer_hours = 0.0      # this week's stove-league interviews (class default: older saves)

    def __init__(self, world: World, hooks: Hooks | None = None, seed: int | None = None):
        self.world = world
        self.hooks = hooks or Hooks()
        self.rng = random.Random(world.seed if seed is None else seed)
        self.user_plan: dict[str, Assignment] = {}     # player id -> assignment
        self.user_default: Assignment | None = None    # None = auto training plans the week
        self.auto_players: set[str] = set()            # always auto, even with a team plan
        self.user_approach = "normal"
        self.scouting_hours = 0.0                      # of COACH_HOURS_PER_WEEK
        self.observation_hours: dict[str, float] = {}  # own player id -> hours a week watching him
        self.results: list[GameResult] = []            # this school year's games
        if not world.league_rounds:
            self._start_year()
        if hasattr(self.hooks.scouting, "setup"):
            self.hooks.scouting.setup(self)   # map, legends' schools: fixed per save
        self.career = Career()                         # contract, reviews, moving schools
        self.career.start(self)
        self.coaching = CoachingStaff()                # head coach, candidates, away guidelines
        self.coaching.start(self)

    @classmethod
    def new(cls, seed: int = 1, hooks: Hooks | None = None, **world_kwargs) -> "Engine":
        return cls(create_world(seed=seed, **world_kwargs), hooks)

    # ------------------------------------------------------------ manager commands
    def set_assignment(self, player_id: str, a: Assignment) -> None:
        """Give one player of the user's team a weekly assignment (kept until changed)."""
        if player_id not in {p.id for p in self.world.user_team.roster}:
            raise KeyError(f"{player_id} is not on the user's team")
        self.user_plan[player_id] = a
        self.auto_players.discard(player_id)

    def set_auto(self, player_id: str, on: bool = True) -> None:
        """Turn auto training (the head coach's philosophy) on or off for one player.
        Off: he keeps this week's auto drill as his own plan until the manager
        changes it, so turning auto off never changes his menu by itself."""
        if on:
            self.user_plan.pop(player_id, None)
            self.auto_players.add(player_id)
        elif self.is_auto(player_id):
            team = self.world.user_team
            p = next(p for p in team.roster if p.id == player_id)
            a = self._assignment(team, p)
            self.auto_players.discard(player_id)
            self.user_plan[player_id] = a

    def is_auto(self, player_id: str) -> bool:
        """True when the head coach picks this player's drill each week."""
        if player_id in self.auto_players:
            return True
        return player_id not in self.user_plan and self.user_default is None

    def set_all_auto(self, on: bool = True) -> None:
        """Team-wide switch: every player on auto training, or every player
        keeps this week's drill as his own plan."""
        if on:
            self.clear_plans()
            self.auto_players.clear()
        else:
            for p in self.world.user_team.roster:
                self.set_auto(p.id, False)

    def set_coach_philosophy(self, philosophy: str) -> None:
        """The head coach's training philosophy for auto training:
        "velocity" (구속파), "control" (제구파), "fundamentals" (기본기파), "strength" (근력파)."""
        self.world.user_team.policy = AutoCoach(philosophy)

    def hire_coach(self, coach_id: str) -> list[Event]:
        """Hire one of this year's head-coach candidates (coaches.py). His salary
        must fit the club's budget; the current head coach leaves."""
        return self.coaching.hire(self, coach_id)

    def set_away_guideline(self, small_ball: str) -> None:
        """What the head coach does when the manager is away scouting:
        "less" / "normal" / "more" bunts and steals. Pitching guidelines are
        the pitching plan's (pitch targets, hook_runs, ace_in_league)."""
        self.coaching.set_small_ball(small_ball)

    def set_team_plan(self, focus: str, intensity: str = "normal") -> None:
        """Default assignment for every user player without his own plan."""
        self.user_default = Assignment(focus, intensity)

    def clear_plans(self) -> None:
        """Hand the whole user team back to auto training."""
        self.user_plan.clear()
        self.user_default = None

    def set_pitching_plan(self, plan: PitchingPlan | None) -> None:
        """Roles, starter and bullpen order, pitch targets and guidelines for the
        user's staff. None hands the staff back to the head coach's auto plan."""
        self.world.user_team.staff_plan = plan

    def set_next_starter(self, player_id: str) -> None:
        """Start this pitcher in the user's next game (if the rest rule allows)."""
        team = self.world.user_team
        if team.staff_plan is None:
            team.staff_plan = auto_plan(team)
        team.staff_plan.next_starter = player_id

    def set_lineup(self, order: list[str], positions: dict[str, str]) -> None:
        """The manager's own lineup: nine players in batting order, each with a
        position (C 1B 2B 3B SS LF CF RF DH, every one once). Stays until
        clear_lineup(); a player who is hurt on game day is replaced for that game."""
        team = self.world.user_team
        ids = {p.id for p in team.roster}
        if len(order) != 9 or len(set(order)) != 9 or not set(order) <= ids:
            raise ValueError("라인업은 서로 다른 선수 9명이어야 합니다")
        if sorted(positions.get(i, "") for i in order) != sorted(FIELD_POSITIONS):
            raise ValueError("포지션(포수·1루·2루·3루·유격·좌·중·우·지명)을 한 명씩 맡겨야 합니다")
        team.lineup_plan = LineupPlan(list(order), {i: positions[i] for i in order})

    def clear_lineup(self) -> None:
        """Hand the lineup back to the head coach (자동)."""
        self.world.user_team.lineup_plan = None

    def set_rotation(self, ids: list[str]) -> None:
        """The manager's starting rotation, first choice first. Everyone else keeps
        his bullpen role; a starter left out moves to long relief."""
        team = self.world.user_team
        pitchers = {p.id for p in team.roster if p.is_pitcher}
        if not ids or len(set(ids)) != len(ids) or not set(ids) <= pitchers:
            raise ValueError("선발진은 서로 다른 투수여야 합니다")
        plan = copy.copy(team.staff_plan or auto_plan(team))
        plan.roles = dict(plan.roles)
        old_starters = [i for i in plan.rotation if i not in ids]
        plan.bullpen = [i for i in plan.bullpen if i not in ids] + [i for i in old_starters if i in pitchers]
        for i in old_starters:
            plan.roles[i] = "long"
        for i in ids:
            plan.roles[i] = "starter"
        plan.rotation = list(ids)
        team.staff_plan = plan

    def set_approach(self, approach: str) -> None:
        """How the user's pitchers attack hitters ("normal", "attack", "careful")."""
        self.user_approach = approach

    def set_scouting_hours(self, hours: float) -> None:
        """Spend part of the weekly coach-time budget on scouting (kept until changed).

        Hours spent scouting are hours not spent at practice, so the user's
        team trains less efficiently that week.
        """
        self._check_budget(hours + self.transfer_hours + sum(self.observation_hours.values())
                           + self.reserved_hours())
        self.scouting_hours = hours

    def set_scout_actions(self, actions: list[dict]) -> None:
        """Plan this week's map scouting (scouting.MapScouting), for this week only:
        {"kind": "tournament" | "school" | "interview" | "network", "id": ..., "offer": [...]}.
        Each action costs coach hours (scouting.ACTION_HOURS) from the weekly budget."""
        hours = self.hooks.scouting.plan(self, actions)
        self._check_budget(hours + self.transfer_hours + sum(self.observation_hours.values())
                           + self.reserved_hours())
        self.hooks.scouting.actions = [dict(a) for a in actions]
        self.scouting_hours = hours

    def set_transfer_actions(self, actions: list[dict]) -> None:
        """Plan this week's stove-league talks (transfers.TransferMarket), this week only:
        {"kind": "interview" | "watch", "id": player id, "offer": [promise keys]}.
        Interviewing your own player can keep him; another school's, recruits him.
        Costs coach hours (transfers.ACTION_HOURS) from the weekly budget."""
        hours = self.hooks.transfers.plan(self, actions)
        self._check_budget(self.scouting_hours + hours + sum(self.observation_hours.values())
                           + self.reserved_hours())
        self.hooks.transfers.actions = [dict(a) for a in actions]
        self.transfer_hours = hours

    def reserved_hours(self) -> float:
        """Coach hours owed every week to promises (개인 지도 약속)."""
        f = getattr(self.hooks.scouting, "reserved_hours", None)
        return f(self) if f else 0.0

    def set_observation(self, player_id: str, hours: float) -> None:
        """Spend coach hours each week watching one of your own players (선수 관찰).
        Every OBSERVE_HOURS_PER_TRAIT hours reveal one hidden trait. 0 stops."""
        if player_id not in {p.id for p in self.world.user_team.roster}:
            raise KeyError(f"{player_id} is not on the user's team")
        others = sum(h for pid, h in self.observation_hours.items() if pid != player_id)
        self._check_budget(self.scouting_hours + self.transfer_hours + others + hours + self.reserved_hours())
        if hours:
            self.observation_hours[player_id] = hours
        else:
            self.observation_hours.pop(player_id, None)

    def choose_event(self, decision_id: str, option: str) -> list[Event]:
        """Answer an open special-event decision (see events.py). Returns the news it makes."""
        news = self.hooks.events.choose(self, decision_id, option)
        return news + self.career.check(self)

    def take_offer(self, offer: int) -> list[Event]:
        """Accept one of the job offers that came after a firing (career.py)."""
        return self.career.take_offer(self, offer)

    def retire(self) -> list[Event]:
        """End the manager's career. Only ever by the user's choice."""
        return self.career.retire(self)

    def coach_hours(self) -> float:
        """Weekly coach hours: 10 plus what the head coach adds (extra_hours)."""
        head = self.coaching.head
        return COACH_HOURS_PER_WEEK + (head.extra_hours if head else 0.0)

    def _check_budget(self, total: float) -> None:
        if not 0 <= total <= self.coach_hours():
            raise ValueError(f"coach hours must add up to 0-{self.coach_hours():g} a week")

    def coach_hours_away(self) -> float:
        """Coach hours not spent at practice this week (scouting + observation)."""
        return (self.scouting_hours + self.transfer_hours + sum(self.observation_hours.values())
                + self.reserved_hours())

    def training_factor(self, team: Team) -> float:
        """Share of the week's training this team actually gets."""
        f = self.spec.training_days
        if team.is_user:
            # the head coach's extra hours are free: only hours beyond them cost practice
            away = max(0.0, self.coach_hours_away() - (self.coaching.head.extra_hours if self.coaching.head else 0.0))
            f *= 1 - SCOUTING_TRAINING_COST * away / COACH_HOURS_PER_WEEK
        return f

    def _observe(self, report: WeekReport) -> None:
        """Placeholder reveal rule until the scouting design lands: one random
        unknown trait per OBSERVE_HOURS_PER_TRAIT hours of watching."""
        team = self.world.user_team
        by_id = {p.id: p for p in team.roster}
        for pid, hours in list(self.observation_hours.items()):
            p = by_id.get(pid)
            if p is None:                       # graduated or transferred
                self.observation_hours.pop(pid)
                continue
            p.observed_hours += hours
            while p.observed_hours >= OBSERVE_HOURS_PER_TRAIT:
                hidden = [k for k in vars(p.con) if k not in p.known_traits]
                if not hidden:
                    break
                p.observed_hours -= OBSERVE_HOURS_PER_TRAIT
                trait = self.rng.choice(sorted(hidden))
                p.known_traits.add(trait)
                report.events.append(Event("trait_revealed", f"{p.name} 관찰 결과: {trait} 파악",
                                           team.id, p.id, {"trait": trait}))

    def _assignment(self, team: Team, p: Player) -> Assignment:
        if team.is_user and p.id not in self.auto_players:
            if p.id in self.user_plan:
                return self.user_plan[p.id]
            if self.user_default is not None:
                return self.user_default
        return team.policy.choose(p, self.world.week)

    # ------------------------------------------------------------ saving
    # Ironman: one save slot, written by the UI after every week. The RNG
    # state is part of the save, so reloading replays the same future and
    # rerolling a recruit class is impossible.
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump(self, f)

    @staticmethod
    def load(path: str) -> "Engine":
        with open(path, "rb") as f:
            return pickle.load(f)

    # ------------------------------------------------------------ the week
    @property
    def spec(self) -> WeekSpec:
        return CALENDAR[self.world.week]

    def advance_week(self) -> WeekReport:
        w, spec = self.world, self.spec
        report = WeekReport(w.year, w.week, spec.month, spec.phase, spec.label)

        report.events += self.career.start_week(self)          # offers left open: take the first
        report.events += self.hooks.events.start_week(self)   # open decisions take their default
        if hasattr(self.hooks.transfers, "start_week"):
            self.hooks.transfers.start_week(self)            # the stove league opens

        # 1. training, scouting and growth
        scout = self.hooks.scouting
        one_week = bool(getattr(scout, "actions", None))     # map actions last one week
        if self.scouting_hours or hasattr(scout, "actions"):
            report.events += scout.scout_week(self, self.scouting_hours, self.rng)
        self._observe(report)
        player_factor = getattr(scout, "training_factor", lambda p: 1.0)
        for team in w.teams:
            days = self.training_factor(team)
            for p in team.roster:
                d = days * player_factor(p) * self.hooks.events.training_factor(self, p) if team.is_user else days
                cb = w.coach_bonus if team.is_user else team.coach_efficiency
                if team.is_user and self.coaching.head and (
                        p.id in self.auto_players or (p.id not in self.user_plan and self.user_default is None)):
                    cb *= self.coaching.head.auto_efficiency    # auto training is the head coach's work
                if train_week(p, self._assignment(team, p), self.rng, days_factor=d, coach_bonus=cb) == "injury":
                    report.events.append(Event("injury", f"{p.name} 훈련 중 부상 ({p.injury_weeks}주)",
                                               team.id, p.id))
                grow_body(p, w.week)

        # 2. calendar event
        if spec.event == "league1" or spec.event == "league2":
            self._league_round(spec, report)
        elif spec.event in TOURNAMENTS:
            self._tournament(spec.event, report)
        elif spec.event == "draft":
            self._draft(report)
        elif spec.event == "transfer_window":
            report.events += self.hooks.transfers.on_window_week(self, self.rng)
        elif spec.event == "recruit_commit":
            self._recruit(report)
        elif spec.event == "graduation":
            self._graduate(report)

        if hasattr(scout, "after_week"):                     # promises made while recruiting
            report.events += scout.after_week(self, report.user_games(w.user_team_id))
        if one_week:
            self.scouting_hours = 0.0
        self.transfer_hours = 0.0                            # talks last one week too

        # 3. special events
        report.events += self.hooks.events.on_week(self, spec, self.rng)
        report.events += self.career.on_week(self, spec)        # review, firing, offers
        if hasattr(self.hooks.opponent_ai, "on_week"):          # rivals chase our recruits
            report.events += self.hooks.opponent_ai.on_week(self, self.rng)

        # 4. recovery
        for team in w.teams:
            for p in team.roster:
                end_of_week(p)

        # 5. date
        w.week += 1
        if w.week >= WEEKS_PER_YEAR:
            self._roll_over(report)
        return report

    def auto_advance(self, max_weeks: int = WEEKS_PER_YEAR) -> list[WeekReport]:
        """Skip quiet weeks on the standing plan (자동 진행).

        Plays weeks while the current week has no calendar event, and stops
        before the next week that has one, or after a week that brought news
        for the user's school (an injury, say), so the manager can react.
        """
        reports: list[WeekReport] = []
        uid = self.world.user_team_id
        while len(reports) < max_weeks and is_quiet(self.spec):
            r = self.advance_week()
            reports.append(r)
            if any(e.team_id == uid for e in r.events):
                break
        return reports

    def run_weeks(self, n: int) -> list[WeekReport]:
        return [self.advance_week() for _ in range(n)]

    def run_year(self) -> list[WeekReport]:
        """Simulate from now until the start of next school year."""
        reports = [self.advance_week()]
        while self.world.week != 0:
            reports.append(self.advance_week())
        return reports

    # ------------------------------------------------------------ games
    def play(self, home: Team, away: Team, day: int, allow_tie: bool) -> GameResult:
        """Play one game with each side's pitching approach, and record it."""
        def approach(defense: Team, offense: Team) -> str:
            if defense.is_user:
                return self.user_approach
            return self.hooks.opponent_ai.choose_approach(defense, offense)

        # The UI's in-game screen watches the user's games (set only while it is open).
        watcher = getattr(self, "game_observer", None)
        user_game = home.is_user or away.is_user
        obs = watcher if user_game else None
        plans = {}
        ai = self.hooks.opponent_ai
        if user_game and hasattr(ai, "game_plan"):           # rivals adapt to the user's team
            for t, opp in ((home, away), (away, home)):
                if not t.is_user:
                    gp = ai.game_plan(self, t, opp, day, allow_tie)
                    if gp is not None:
                        plans[t.id] = gp
        if hasattr(ai, "coach_plan"):                         # every AI school's own head coach
            for t, opp in ((home, away), (away, home)):
                if not t.is_user:
                    cp = ai.coach_plan(self, t, opp, allow_tie)
                    plans[t.id] = dataclasses.replace(plans.get(t.id) or GamePlan(), **cp)
        if user_game and getattr(self.hooks.scouting, "away", False):
            # The manager is at a middle-school tournament: the head coach runs
            # the game from the guidelines; the live screen only watches.
            user = home if home.is_user else away
            obs, plans[user.id] = self.coaching.away_game(self, watcher)
        where = {**home.slots(home.lineup()), **away.slots(away.lineup())}   # for fielding experience
        g = play_game(home, away, self.rng, day=day, allow_tie=allow_tie,
                      home_approach=approach(home, away), away_approach=approach(away, home),
                      observer=obs, plans=plans)
        players = {p.id: p for t in (home, away) for p in t.roster}
        for lines in g.pitching.values():
            for line in lines:
                game_experience(players[line.player_id], self.rng, outs=line.outs)
        for lines in g.batting.values():
            for bl in lines:
                if bl.player_id in players:
                    game_experience(players[bl.player_id], self.rng, pa=bl.pa, pos=where.get(bl.player_id))
        if hasattr(ai, "note_game") and user_game:
            ai.note_game(self, g)
        self.results.append(g)
        self.career.note_game(self.world.user_team_id, g)
        add_game(self.world.season_stats, g)
        return g

    def _league_round(self, spec: WeekSpec, report: WeekReport) -> None:
        league = spec.event
        first = next(s.week for s in CALENDAR if s.event == league)
        idx = spec.week - first
        day = self.world.day(LEAGUE_DAY)
        for group, rounds in self.world.league_rounds.items():
            if idx >= len(rounds):
                continue
            table = self.world.standings[league][group]
            for home, away in rounds[idx]:
                g = self.play(home, away, day, allow_tie=True)
                table.add(g)
                report.games.append(g)

    def qualifiers(self, key: str) -> list[Team]:
        """Seeded field for a tournament: best first."""
        t = TOURNAMENTS[key]
        w = self.world
        if t["qualify"] == "all":
            return sorted(w.teams, key=Team.strength, reverse=True)
        if t["qualify"] == "reputation":
            return sorted(w.teams, key=lambda x: -x.reputation)[: t["size"]]
        if t["qualify"] == "mixed":
            # Quarterfinalists of an earlier tournament get in first, then the
            # best league finishers who are not in yet.
            prior = next((h for h in w.history if h["year"] == w.year and h["tournament"] == t["from"]), None)
            rounds = prior["rounds"] if prior else {}
            n_rounds = max(rounds.values(), default=0)
            qf = [w.team(tid) for tid, r in sorted(rounds.items(), key=lambda kv: -kv[1])
                  if r >= n_rounds - 2]
            rest = [x for x in self._league_qualifiers("league2", t["per_group"]) if x not in qf]
            return qf + rest
        return self._league_qualifiers(t["qualify"], t["per_group"])

    def _league_qualifiers(self, league: str, per_group: int) -> list[Team]:
        w = self.world
        table = w.standings[league]
        by_rank: list[list[tuple[float, Team]]] = [[] for _ in range(per_group)]
        for group, standings in table.items():
            ids = standings.order([x.id for x in w.group_teams(group)])
            for rank, tid in enumerate(ids[:per_group]):
                by_rank[rank].append((standings.records[tid].pct, w.team(tid)))
        # Group winners seeded first, then runners-up, and so on.
        return [team for tier in by_rank for _, team in sorted(tier, key=lambda x: -x[0])]

    def _tournament(self, key: str, report: WeekReport) -> None:
        field_ = self.qualifiers(key)
        banned = [t for t in field_ if self.hooks.events.banned(self, t)]
        field_ = [t for t in field_ if t not in banned]
        for t in banned:
            report.events.append(Event("banned", f"{t.name}: 출전정지로 {TOURNAMENTS[key]['name']} 불참", t.id))
        res = run_knockout(TOURNAMENTS[key]["name"], field_, self.world.day(0), self.play,
                           days_between_rounds=TOURNAMENT_DAYS_BETWEEN_ROUNDS)
        report.games += res.games
        report.tournament = res
        self.world.history.append({
            "year": self.world.year, "tournament": key, "name": res.name,
            "champion": res.champion.id, "champion_name": res.champion.name,
            "runner_up": res.runner_up.id, "rounds": res.rounds_reached,
        })
        if res.champion.is_user:
            self.career.note_title(f"{self.world.year} {res.name}")
        report.events.append(Event("tournament", say("news.tournament_champion", tournament=res.name, school=res.champion.name),
                                   res.champion.id))

    # ------------------------------------------------------------ calendar events
    def _draft(self, report: WeekReport) -> None:
        """The national draft (draft.py): 110 picks, this world's seniors among
        the country's, plus college players, our graduates included."""
        ev, w = self.hooks.events, self.world
        everyone = [p for t in w.teams for p in t.roster if p.grade == 3]
        seniors = ev.draft_pool(self, everyone)
        school_of = lambda p: w.team(p.school_id).name
        picks, board = run_draft(seniors, self.rng, getattr(ev, "draft_adjust", None), school_of,
                                 len(w.teams), w.college, w.year)
        report.events += ev.after_draft(self, picks)
        w.draft_board = board
        college = {c.player_id: c for c in w.college if c.draft_year == w.year}
        by_grad = {g.player_id: g for g in w.graduates}
        for pid, (rnd, pick) in picks.items():
            c = college.get(pid)
            if c is None:
                continue
            g = by_grad.get(pid)
            if g is not None:
                g.draft_round, g.draft_pick, g.college = rnd, pick, c.college
            if g is not None and g.school_id == w.user_team_id:
                kind = "얼리 드래프트" if c.early else "대졸"
                report.events.append(Event("draft_alumni", say("news.draft_alumni", player=c.name, kind=kind,
                                                                     college=c.college, round=rnd, pick=pick),
                                           w.user_team_id, pid, {"round": rnd, "pick": pick}))
        picks = {pid: v for pid, v in picks.items() if pid not in college}
        w.draft_results.update(picks)
        overseas = {pid for pid, why in getattr(ev, "skip_draft", {}).items() if why == "overseas"}
        w.college = [c for c in w.college if c.draft_year > w.year]
        w.college += go_to_college([p for p in everyone if p.id not in overseas], picks, w.year,
                                   self.rng, school_of)
        user_ids = {p.id for p in self.world.user_team.roster}
        for pid, (rnd, pick) in sorted(picks.items(), key=lambda kv: kv[1][1]):
            if pid in user_ids:
                p = self.world.player(pid)
                report.events.append(Event("draft", say("news.draft", player=p.name, round=rnd, pick=pick),
                                           self.world.user_team_id, pid, {"round": rnd, "pick": pick}))

    def _recruit(self, report: WeekReport) -> None:
        w = self.world
        next_year = w.year + 1
        for source in self.hooks.recruits:
            for team_id, p in source.recruits(self, next_year, self.rng):
                p.school_id = team_id
                w.incoming.setdefault(team_id, []).append(p)
                if p.origin not in ("random", "scouted"):     # scouting reports its own
                    kind = {"legend": "legend_arrival", "sibling": "alumni_return",
                            "son": "alumni_return"}.get(p.origin, p.origin)
                    report.events.append(Event(kind, say("news.alumni_arrival", school=w.team(team_id).name, player=p.name,
                                                  origin=p.origin),
                                               team_id, p.id))
        n = len(w.incoming.get(w.user_team_id, []))
        report.events.append(Event("recruit", say("news.recruit", n=n), w.user_team_id))
        scout = self.hooks.scouting
        if hasattr(scout, "after_commit"):
            report.events += scout.news
            scout.news = []
            scout.after_commit(self)          # next class (now 중2) becomes scoutable

    def _graduate(self, report: WeekReport) -> None:
        w = self.world
        for team in w.teams:
            leaving = [p for p in team.roster if p.grade == 3]
            team.roster = [p for p in team.roster if p.grade != 3]
            team.promised = tuple(pid for pid in team.promised if pid not in {p.id for p in leaving})
            for p in leaving:
                rnd, pick = w.draft_results.get(p.id, (None, None))
                w.graduates.append(GraduateRecord(
                    player_id=p.id, name=p.name, school_id=team.id, year=w.year,
                    position=p.position, overall=p.overall(), family_id=p.family_id,
                    constitution=p.con, legend_id=p.legend_id, arm_slot=p.arm_slot,
                    draft_round=rnd, draft_pick=pick))
                self.user_plan.pop(p.id, None)
            if team.is_user:
                report.events.append(Event("graduation", say("news.graduation", n=len(leaving)), team.id))

    def _roll_over(self, report: WeekReport) -> None:
        """End of school year: reputation, pro seasons, grades up, freshmen in."""
        w = self.world
        self._update_reputation()
        pro = self.hooks.pro_career
        for g in w.graduates:
            if g.draft_round is not None and not pro.retired(g):
                g.pro_seasons.append(pro.season_line(g, self.rng))
        w.year += 1
        w.week = 0
        self._forget_old_graduates()
        for team in w.teams:
            for p in team.roster:
                p.grade += 1
            for p in w.incoming.pop(team.id, []):
                p.grade = 1
                p.joined_week = w.abs_week
                team.roster.append(p)
        w.draft_results.clear()
        w.draft_board = []
        w.season_stats.clear()
        self.results.clear()
        self._start_year()
        if hasattr(self.hooks.scouting, "new_year"):
            self.hooks.scouting.new_year(self)
        report.events += self.coaching.new_year(self)
        if hasattr(self.hooks.opponent_ai, "coaches_new_year"):
            self.hooks.opponent_ai.coaches_new_year(self)

    def _forget_old_graduates(self) -> None:
        """Drop graduates nothing reads any more, so long careers keep small saves:
        past the son window of AlumniReturn, never drafted, not legends, and from
        a school the manager never led. Every other record stays."""
        alumni = next((r for r in self.hooks.recruits if isinstance(r, AlumniReturn)), None)
        if alumni is None:
            return
        w = self.world
        last_son = w.year + 1 - alumni.son_after_years - alumni.SON_WINDOW_YEARS   # next class's window
        led = {s.school_id for s in self.career.stints} | {w.user_team_id}
        w.graduates = [g for g in w.graduates
                       if g.year > last_son or g.school_id in led or g.draft_round is not None
                       or g.legend_id is not None]

    def _start_year(self) -> None:
        w = self.world
        groups = sorted({t.group for t in w.teams})
        w.league_rounds = {}
        w.standings = {"league1": {}, "league2": {}}
        for group in groups:
            teams = w.group_teams(group)
            self.rng.shuffle(teams)
            w.league_rounds[group] = round_robin_rounds(teams)
            for league in ("league1", "league2"):
                w.standings[league][group] = Standings()

    def _update_reputation(self) -> None:
        """Reputation drifts toward this year's results. It sets recruit quality."""
        w = self.world
        best_rounds: dict[str, int] = {}
        for h in w.history:
            if h["year"] != w.year:
                continue
            # Counted from the end: the last four rounds matter, however big the field.
            skip = max(h["rounds"].values(), default=0) - 5
            for tid, r in h["rounds"].items():
                best_rounds[tid] = max(best_rounds.get(tid, 0), r - max(0, skip))
        perf: dict[str, float] = {}
        for t in w.teams:
            pcts = [w.standings[lg][t.group].records.get(t.id) for lg in ("league1", "league2")]
            league = sum(r.pct for r in pcts if r) / 2
            tourney = min(1.0, max(0, best_rounds.get(t.id, 0)) / 4)
            perf[t.id] = 0.5 * league + 0.5 * tourney
        # The year is judged by national rank, so the spread of reputations stays
        # as it started instead of sinking (most schools win no tournament rounds).
        ranked = sorted(w.teams, key=lambda t: (perf[t.id], t.reputation))
        for i, t in enumerate(ranked):
            target = reputation_at((i + 0.5) / len(ranked))
            t.reputation = max(0.02, min(0.98, t.reputation + 0.2 * (target - t.reputation)))
