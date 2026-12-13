"""Full-game simulation built on plate appearances.

Tracks pitch counts so the KBSA pitch limit and mandatory rest days shape how
a team uses its staff over a tournament week. Also handles the called-game
(mercy) rule, extra-inning tie-breaks, walk-offs and a basic box score.
"""
from __future__ import annotations

import random
import copy
from dataclasses import dataclass, field

from . import rules
from .atbat import CENTRE, HITS, PAContext, plate_appearance

# Error chance change per point of team defense.
ERROR_COEF = 0.0035
from . import staff
from .player import Player
from .team import Team


# ---------------------------------------------------------------- box score
@dataclass
class PitcherLine:
    player_id: str
    name: str
    outs: int = 0
    hits: int = 0
    runs: int = 0
    bb: int = 0
    k: int = 0
    hr: int = 0
    pitches: int = 0

    @property
    def innings(self) -> str:
        return f"{self.outs // 3}.{self.outs % 3}"


@dataclass
class BatLine:
    player_id: str
    name: str
    pa: int = 0
    ab: int = 0
    h: int = 0
    d2: int = 0
    d3: int = 0
    hr: int = 0
    bb: int = 0
    hbp: int = 0
    k: int = 0
    r: int = 0
    rbi: int = 0
    sb: int = 0
    cs: int = 0
    roe: int = 0        # reached on error


@dataclass
class GameResult:
    day: int
    home_id: str
    away_id: str
    home_name: str
    away_name: str
    home_runs: int
    away_runs: int
    innings: int
    called: bool = False                 # ended early by the mercy rule
    line_score: dict[str, list[int]] = field(default_factory=dict)
    errors: dict[str, int] = field(default_factory=dict)
    pitching: dict[str, list[PitcherLine]] = field(default_factory=dict)
    batting: dict[str, list[BatLine]] = field(default_factory=dict)
    injuries: list[str] = field(default_factory=list)   # player ids hurt in this game
    rested_aces: tuple[tuple[str, str], ...] = ()       # (team id, ace name) kept out by his coach

    @property
    def winner_id(self) -> str | None:
        if self.home_runs == self.away_runs:
            return None
        return self.home_id if self.home_runs > self.away_runs else self.away_id

    @property
    def loser_id(self) -> str | None:
        w = self.winner_id
        if w is None:
            return None
        return self.away_id if w == self.home_id else self.home_id

    def summary(self) -> str:
        tag = " (called)" if self.called else ""
        extra = f" {self.innings} inn" if self.innings != rules.REGULATION_INNINGS else ""
        return f"{self.away_name} {self.away_runs} - {self.home_runs} {self.home_name}{extra}{tag}"


# ---------------------------------------------------------------- live view
class GameObserver:
    """Optional watcher for one game, used by the UI's in-game screen.

    event() gets every play as a plain dict. decide() is asked before each
    plate appearance with the situation and the legal choices; returning None
    keeps the head coach's default. The observer never touches the RNG, so a
    game it only watches plays out exactly as an unwatched one.
    """

    def event(self, e: dict) -> None: ...

    def decide(self, situation: dict) -> str | None:
        return None


def _who(p: Player | None) -> dict | None:
    if p is None:
        return None
    return {"id": p.id, "name": p.name, "throws": p.throws, "bats": p.bats,
            "arm_slot": p.arm_slot, "position": p.position}


# ---------------------------------------------------------------- one side
@dataclass
class GamePlan:
    """One side's game-day changes from its defaults (all optional).

    pitch_around: batter ids this side pitches around (atbat "around").
    grind: pitcher ids this side's hitters work deep counts against (one more
    pitch per plate appearance), to run a scouted ace's pitch count up.
    tired_pull: pull a pitcher once his tired factor falls below this; a head
    coach running the game alone may notice later (coaches.py).
    """

    pitch_around: frozenset[str] = frozenset()
    grind: frozenset[str] = frozenset()
    tired_pull: float = staff.TIRED_PULL
    hold_ace: bool = False      # league game: the ace is saved for a bigger one (rivals.py)


class _Side:
    """Per-team state during a game."""

    def __init__(self, team: Team, day: int, approach: str, league: bool, is_home: bool = False,
                 gp: GamePlan | None = None):
        gp = gp or GamePlan()
        self.team = team
        self.is_home = is_home
        self.day = day
        self.plan = team.staff_plan or staff.auto_plan(team)
        self.rested_ace: str | None = None  # the ace's name, when hold_ace kept him out today
        normal = None
        if gp.hold_ace:
            normal = staff.choose_starter(team, copy.copy(self.plan), day, league)
            self.plan = copy.copy(self.plan)
            self.plan.ace_in_league = False
        self.approach = approach            # how this side pitches when on defense
        self.pitch_around = gp.pitch_around
        self.grind = gp.grind
        self.tired_pull = gp.tired_pull
        self.lineup = team.lineup()
        self.defense = team.defense(self.lineup)
        self.errors = 0                     # errors this side made in the field
        self.order = 0
        self.runs = 0
        self.innings: list[int] = []
        self.bat: dict[str, BatLine] = {}
        self.lines: list[PitcherLine] = []
        self.pitchers: dict[str, Player] = {}
        self._bring_in(staff.choose_starter(team, self.plan, day, league))
        if normal is not None and normal.id != self.pitcher.id:
            self.rested_ace = normal.name

    def _bring_in(self, p: Player) -> None:
        self.lines.append(PitcherLine(p.id, p.name))
        self.pitchers[p.id] = p

    @property
    def pitcher(self) -> Player:
        return self.pitchers[self.lines[-1].player_id]

    @property
    def line(self) -> PitcherLine:
        return self.lines[-1]

    def next_batter(self) -> Player:
        b = self.lineup[self.order % len(self.lineup)]
        self.order += 1
        return b

    def bat_line(self, p: Player) -> BatLine:
        return self.bat.setdefault(p.id, BatLine(p.id, p.name))

    def relievers(self) -> list[Player]:
        """Pitchers who may still enter this game (legal today, not used yet)."""
        return [p for p in self.team.pitchers_for(self.day) if p.id not in self.pitchers]

    def maybe_change_pitcher(self, inning: int, lead: int) -> None:
        """Head coach follows the plan: pull at the pitch target, after too many
        runs, or when gassed. The pitch limit is a rule, never a choice."""
        line = self.line
        at_limit = line.pitches >= rules.PITCH_LIMIT_PER_DAY
        tired = tired_factor(self.pitcher, line.pitches)
        if not at_limit and not staff.should_pull(self.plan, self.pitcher, line.pitches,
                                                   line.runs, tired, self.tired_pull):
            return
        nxt = staff.choose_reliever(self.team, self.plan, self.day, set(self.pitchers), inning, lead)
        if nxt is None and at_limit:
            options = [p for p in self.team.emergency_pitchers(self.day) if p.id not in self.pitchers]
            nxt = options[0] if options else None
        if nxt is not None:
            self._bring_in(nxt)


def tired_factor(p: Player, pitches: int) -> float:
    """1.0 when fresh, falls once the pitch count passes what stamina supports."""
    comfort = 45 + p.stamina * 0.7
    over = max(0, pitches - comfort)
    return max(0.6, 1.0 - over * 0.008 - p.fatigue / 400)


# ---------------------------------------------------------------- base running
def steal_attempt_chance(runner: Player) -> float:
    """Chance a runner on 1st (2nd open) tries to steal before a plate appearance.

    High-school teams run a lot, but only runners with real speed go.
    """
    if runner.speed < 40:
        return 0.0
    return 0.04 + (runner.speed - 40) / 100 * 0.6


def steal_success_chance(runner: Player) -> float:
    return max(0.4, min(0.92, 0.66 + (runner.speed - 50) * 0.01))


def error_chance(defense: float) -> float:
    """Chance a ball-in-play out becomes an error. High-school gloves are shaky.

    PLACEHOLDER rate: check errors per game against real high-school stats.
    """
    return max(0.01, min(0.12, 0.045 - (defense - CENTRE["defense"]) * ERROR_COEF))


def double_play_chance(batter: Player) -> float:
    """Ground-ball double play with a runner on 1st and fewer than two outs."""
    return 0.12 * max(0.4, 1.3 - batter.speed / 100)



def _advance(bases: list[Player | None], outcome: str, batter: Player,
             rng: random.Random) -> list[Player]:
    """Move runners for a hit, walk or HBP. Returns the players who scored.

    bases[0] = 1B, bases[1] = 2B, bases[2] = 3B.
    """
    scored: list[Player] = []
    r1, r2, r3 = bases
    if outcome in ("BB", "HBP"):
        if r1:
            if r2:
                if r3:
                    scored.append(r3)
                bases[2] = r2
            bases[1] = r1
        bases[0] = batter
    elif outcome == "HR":
        scored += [r for r in (r3, r2, r1) if r] + [batter]
        bases[:] = [None, None, None]
    elif outcome == "3B":
        scored += [r for r in (r3, r2, r1) if r]
        bases[:] = [None, None, batter]
    elif outcome == "2B":
        scored += [r for r in (r3, r2) if r]
        bases[:] = [None, batter, None]
        if r1:
            if rng.random() < 0.3 + r1.speed / 250:
                scored.append(r1)
            else:
                bases[2] = r1
    elif outcome == "1B":
        if r3:
            scored.append(r3)
        bases[:] = [batter, None, None]
        if r2:
            if rng.random() < 0.45 + r2.speed / 200:
                scored.append(r2)
            else:
                bases[2] = r2
        if r1:
            if bases[2] is None and rng.random() < 0.2 + r1.speed / 300:
                bases[2] = r1
            else:
                bases[1] = r1
    return scored


# ---------------------------------------------------------------- half inning
def bunt_success_chance(batter: Player) -> float:
    return min(0.9, 0.55 + batter.contact / 250)


def _half_inning(bat: _Side, field_: _Side, inning: int, rng: random.Random,
                 walkoff_over: int | None, obs: GameObserver | None = None) -> None:
    """Play one half inning. walkoff_over: stop as soon as bat.runs exceeds it."""
    half = "bottom" if bat.is_home else "top"

    def score() -> list[int]:   # [away, home]
        return [field_.runs, bat.runs] if bat.is_home else [bat.runs, field_.runs]

    def emit(kind: str, **kw) -> None:
        if obs is not None:
            obs.event({"type": kind, "inning": inning, "half": half, "outs": outs,
                       "bases": [_who(b) for b in bases], "score": score(), **kw})
    outs = 0
    bases: list[Player | None] = [None, None, None]
    if inning >= rules.TIEBREAK_FROM_INNING:
        # Tie-break: the two batters before the leadoff man start on 1st and 2nd.
        n = len(bat.lineup)
        bases[1] = bat.lineup[(bat.order - 2) % n]
        bases[0] = bat.lineup[(bat.order - 1) % n]
    runs_this_inning = 0
    emit("half_start", batting=bat.team.name, fielding=field_.team.name)
    while outs < 3:
        before = field_.pitcher
        field_.maybe_change_pitcher(inning, field_.runs - bat.runs)
        choice = None
        if obs is not None:
            if field_.pitcher is not before:
                emit("pitching_change", team=field_.team.name, out=_who(before), new=_who(field_.pitcher))
            choice = obs.decide({
                "inning": inning, "half": half, "outs": outs, "bases": [_who(b) for b in bases],
                "score": score(), "bat_team": bat.team.id, "field_team": field_.team.id,
                "batter": _who(bat.lineup[bat.order % len(bat.lineup)]), "pitcher": _who(field_.pitcher),
                "pitches": field_.line.pitches,
                "relievers": [_who(p) for p in field_.relievers()],
                "can_steal": bool(bases[0] and not bases[1]), "can_bunt": bool(any(bases[:2]) and outs < 2),
            })
            if choice and choice.startswith("change:"):
                new = next((p for p in field_.relievers() if p.id == choice[7:]), None)
                if new is not None:
                    old = field_.pitcher
                    field_._bring_in(new)
                    emit("pitching_change", team=field_.team.name, out=_who(old), new=_who(new))
                choice = None
        pitcher, pline = field_.pitcher, field_.line
        runner = bases[0]
        if choice == "steal" and runner and not bases[1]:
            bases[0] = None
            if rng.random() < steal_success_chance(runner):
                bases[1] = runner
                bat.bat_line(runner).sb += 1
                emit("steal", runner=_who(runner), safe=True)
            else:
                bat.bat_line(runner).cs += 1
                outs += 1
                pline.outs += 1
                emit("steal", runner=_who(runner), safe=False)
                continue
            choice = None
        elif runner and not bases[1] and outs < 2 and choice is None and rng.random() < steal_attempt_chance(runner):
            bases[0] = None
            if rng.random() < steal_success_chance(runner):
                bases[1] = runner
                bat.bat_line(runner).sb += 1
                emit("steal", runner=_who(runner), safe=True)
            else:
                bat.bat_line(runner).cs += 1
                outs += 1
                pline.outs += 1
                emit("steal", runner=_who(runner), safe=False)
                continue
        batter = bat.next_batter()
        if choice in ("bunt", "ibb"):
            bases_before, outs_before = [_who(b) for b in bases], outs
            bl = bat.bat_line(batter)
            bl.pa += 1
            scored = []
            if choice == "ibb":                     # intentional walk: no pitches (auto IBB)
                outcome = "IBB"
                bl.bb += 1
                pline.bb += 1
                scored = _advance(bases, "BB", batter, rng)
                n_pitches = 0
            else:
                n_pitches = rng.randint(1, 3)
                pline.pitches += n_pitches
                outs += 1
                pline.outs += 1
                if rng.random() < bunt_success_chance(batter):
                    outcome = "SAC"                 # sacrifice: every runner moves up one base
                    if bases[2] and outs < 3:
                        scored.append(bases[2])     # squeeze
                    bases[2], bases[1], bases[0] = bases[1], bases[0], None
                else:
                    outcome = "BUNT_OUT"
                    bl.ab += 1
            for r in scored:
                bat.bat_line(r).r += 1
            bl.rbi += len(scored)
            pline.runs += len(scored)
            bat.runs += len(scored)
            runs_this_inning += len(scored)
            if obs is not None:
                obs.event({"type": "pa", "inning": inning, "half": half, "outs_before": outs_before,
                           "bases_before": bases_before, "outs": outs, "bases": [_who(b) for b in bases],
                           "score": score(), "batter": _who(batter), "pitcher": _who(pitcher),
                           "outcome": outcome, "pitches": n_pitches, "pitch_count": pline.pitches,
                           "scored": [r.name for r in scored]})
            if walkoff_over is not None and bat.runs > walkoff_over:
                break
            continue
        bases_before, outs_before = [_who(b) for b in bases], outs
        ctx = PAContext(tired=tired_factor(pitcher, pline.pitches),
                        defense=field_.defense,
                        approach="around" if batter.id in field_.pitch_around else field_.approach)
        outcome, n_pitches = plate_appearance(pitcher, batter, ctx, rng)
        n_pitches += pitcher.id in bat.grind
        pline.pitches += n_pitches
        if outcome == "OUT" and rng.random() < error_chance(field_.defense):
            outcome = "ROE"                        # reached on error: runners move like a single
            field_.errors += 1
        bl = bat.bat_line(batter)
        bl.pa += 1
        if outcome not in ("BB", "HBP"):
            bl.ab += 1

        scored: list[Player] = []
        if outcome in ("K", "OUT"):
            pline.k += outcome == "K"
            bl.k += outcome == "K"
            if outcome == "OUT" and outs < 2 and bases[2] and rng.random() < 0.35:
                scored.append(bases[2])            # sacrifice fly / productive out
                bases[2] = None
                bl.ab -= 1
            elif outcome == "OUT" and outs < 2 and bases[0] and rng.random() < double_play_chance(batter):
                bases[0] = None                    # double play
                outs += 1
                pline.outs += 1
            outs += 1
            pline.outs += 1
        else:
            if outcome in HITS:
                bl.h += 1
                pline.hits += 1
                bl.d2 += outcome == "2B"
                bl.d3 += outcome == "3B"
                bl.hr += outcome == "HR"
                pline.hr += outcome == "HR"
            bl.bb += outcome == "BB"
            bl.hbp += outcome == "HBP"
            bl.roe += outcome == "ROE"
            pline.bb += outcome == "BB"
            scored = _advance(bases, "1B" if outcome == "ROE" else outcome, batter, rng)

        for runner in scored:
            bat.bat_line(runner).r += 1
        bl.rbi += len(scored)
        pline.runs += len(scored)
        bat.runs += len(scored)
        runs_this_inning += len(scored)
        if obs is not None:
            obs.event({"type": "pa", "inning": inning, "half": half, "outs_before": outs_before,
                       "bases_before": bases_before, "outs": outs, "bases": [_who(b) for b in bases],
                       "score": score(), "batter": _who(batter), "pitcher": _who(pitcher),
                       "outcome": outcome, "pitches": n_pitches, "pitch_count": pline.pitches,
                       "scored": [r.name for r in scored]})
        if walkoff_over is not None and bat.runs > walkoff_over:
            break
    bat.innings.append(runs_this_inning)


def _mercy(inning: int, lead: int) -> bool:
    return any(inning >= inn and lead >= margin for inn, margin in rules.MERCY_RULES)


# ---------------------------------------------------------------- full game
def play_game(home: Team, away: Team, rng: random.Random, day: int = 0,
              allow_tie: bool = False, home_approach: str = "normal",
              away_approach: str = "normal", tie_after: int = 12,
              observer: GameObserver | None = None,
              plans: dict[str, GamePlan] | None = None) -> GameResult:
    """Simulate one game and apply its aftermath (rest days, fatigue, injuries).

    allow_tie: league games may end tied after `tie_after` innings.
    Knockout games keep going (with the tie-break) until someone wins.
    plans: team id -> GamePlan, for a side that changes its defaults today.
    """
    plans = plans or {}
    h = _Side(home, day, home_approach, league=allow_tie, is_home=True, gp=plans.get(home.id))
    a = _Side(away, day, away_approach, league=allow_tie, gp=plans.get(away.id))
    if observer is not None:
        observer.event({"type": "game_start", "home": home.name, "away": away.name,
                        "home_id": home.id, "away_id": away.id, "league": allow_tie,
                        "pitchers": [_who(a.pitcher), _who(h.pitcher)],
                        "lineups": [[_who(p) for p in a.lineup], [_who(p) for p in h.lineup]]})
    called = False
    inning = 0
    while True:
        inning += 1
        _half_inning(a, h, inning, rng, walkoff_over=None, obs=observer)
        if inning >= rules.REGULATION_INNINGS and h.runs > a.runs:
            break                                   # home leads: bottom half not needed
        if _mercy(inning, h.runs - a.runs):
            called = True
            break
        late = inning >= rules.REGULATION_INNINGS
        _half_inning(h, a, inning, rng, walkoff_over=a.runs if late else None, obs=observer)
        if late and h.runs != a.runs:
            break
        if _mercy(inning, abs(h.runs - a.runs)):
            called = True
            break
        if allow_tie and inning >= tie_after:
            break
        if inning >= rules.HARD_INNING_CAP:
            # Practically never happens; settle it so a knockout has a winner.
            if not allow_tie:
                (h if rng.random() < 0.5 else a).runs += 1
            break

    result = GameResult(
        day=day, home_id=home.id, away_id=away.id, home_name=home.name, away_name=away.name,
        home_runs=h.runs, away_runs=a.runs, innings=inning, called=called,
        line_score={away.id: a.innings, home.id: h.innings},
        errors={away.id: a.errors, home.id: h.errors},
        pitching={home.id: h.lines, away.id: a.lines},
        batting={home.id: list(h.bat.values()), away.id: list(a.bat.values())},
        rested_aces=tuple((x.team.id, x.rested_ace) for x in (h, a) if x.rested_ace),
    )
    for side in (h, a):
        _aftermath(side, day, rng, result)
    if observer is not None:
        observer.event({"type": "game_end", "score": [a.runs, h.runs], "innings": inning, "called": called})
    return result


def _aftermath(side: _Side, day: int, rng: random.Random, result: GameResult) -> None:
    """The three fatigue layers, for everyone who pitched or warmed up.

    1. game: the pitch count sets the mandatory rest days.
    2. cumulative: p.fatigue grows with pitches, more on short rest, and a
       little for bullpen arms who only warmed up.
    3. arm: pitching while already tired wears down arm_health. A worn arm
       gets hurt more, and a big injury lowers the velocity cap for good.
    """
    for line in side.lines:
        p = side.pitchers[line.player_id]
        short_rest = day < p.rest_until_day + 2          # pitched within the last few days
        tired_before = p.fatigue
        p.rest_until_day = day + 1 + rules.required_rest_days(line.pitches)
        p.fatigue = min(100.0, p.fatigue + line.pitches * (0.45 if short_rest else 0.35))
        p.arm_health = max(0.0, p.arm_health - line.pitches * max(0.0, tired_before - 50) / 300)
        risk = (max(0, line.pitches - 85) + max(0.0, p.fatigue - 70)
                + (100 - p.arm_health) * 0.3) * 0.0015 * (1.4 - p.con.durability)
        if rng.random() < risk:
            p.injury_weeks = rng.randint(2, 10)
            if p.injury_weeks >= 7:                     # major arm injury
                p.velo_cap_loss += rng.uniform(2, 5)
            result.injuries.append(p.id)
    for p in staff.warmup_arms(side.team, side.plan, day, set(side.pitchers)):
        p.fatigue = min(100.0, p.fatigue + staff.WARMUP_FATIGUE)
    for p in side.lineup:
        p.fatigue = min(100.0, p.fatigue + 3)
