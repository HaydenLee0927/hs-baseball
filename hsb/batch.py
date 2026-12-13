"""Headless batch runner: balance checks without any UI.

    python -m hsb.batch formula            # does one training order win for everyone?
    python -m hsb.batch formula --hitters  # same for position players
    python -m hsb.batch league --seeds 5   # are league stats believable?
    python -m hsb.batch calibrate          # measure league-average inputs for atbat.CENTRE
    python -m hsb.batch seasons --years 3  # run whole seasons, print champions and the user's team
    python -m hsb.batch careers --seeds 6  # contract reviews of an auto-run manager: scores, renewals

The formula test is the main tool. It takes N random players, raises a
copy of each under every fixed training strategy for three years, and checks
which strategy turned out best for that player. If one strategy is best for
most players and following it costs little, the game has a formula (bad).
If the best answer depends on the player's hidden type, the design works.
"""
from __future__ import annotations

import argparse
import copy
import random
import statistics as st
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from typing import Sequence

from .atbat import CENTRE, DEFENSE_HIT_COEF, PAContext, plate_appearance
from .calendar import WEEKS_PER_YEAR
from .constitution import spin_label
from .engine import Engine
from .game import ERROR_COEF, steal_attempt_chance, steal_success_chance, tired_factor
from .player import Player, generate_player
from .policies import PHILOSOPHIES, AdaptiveCoach, AutoCoach, FixedRotation, TrainingPolicy
from .team import POSITION_DEFENSE_WEIGHT
from .stats import league_totals
from .training import end_of_week, grow_body, train_week
from .world import develop

# Linear weights for a wOBA-style run value per outcome.
WOBA = {"BB": 0.69, "HBP": 0.72, "1B": 0.88, "2B": 1.25, "3B": 1.58, "HR": 2.03}

PITCHER_STRATEGIES: dict[str, list[str]] = {
    "velocity first": ["velocity"] * 4 + ["stuff"] * 2 + ["control", "pitch", "rest"],
    "control first": ["control"] * 4 + ["velocity", "stuff", "pitch", "rest"],
    "pitches first": ["pitch"] * 4 + ["velocity", "control", "stuff", "rest"],
    "strength+velocity": ["strength"] * 2 + ["velocity"] * 3 + ["control", "pitch", "stuff", "rest"],
    "stuff first": ["stuff"] * 4 + ["velocity", "control", "pitch", "rest"],
    "balanced": ["velocity", "stuff", "control", "pitch", "strength", "stamina", "rest"],
}
HITTER_STRATEGIES: dict[str, list[str]] = {
    "speed first": ["speed"] * 3 + ["contact"] * 2 + ["fielding", "rest"],
    "defense first": ["fielding"] * 3 + ["contact"] * 2 + ["power", "rest"],
    "contact first": ["contact"] * 4 + ["power", "eye", "fielding", "rest"],
    "power first": ["strength"] * 2 + ["power"] * 3 + ["contact", "rest"],
    "eye first": ["eye"] * 3 + ["contact"] * 2 + ["power", "rest"],
    "balanced": ["contact", "power", "eye", "speed", "fielding", "strength", "rest"],
}


# ---------------------------------------------------------------- helpers
def raise_three_years(p: Player, policy: TrainingPolicy, rng: random.Random) -> None:
    for year in range(3):
        p.grade = year + 1
        for w in range(WEEKS_PER_YEAR):
            grow_body(p, w)
            train_week(p, policy.choose(p, w), rng)
            end_of_week(p)
    p.fatigue = 0.0
    p.injury_weeks = 0


def woba(outcomes: list[str]) -> float:
    return sum(WOBA.get(o, 0.0) for o in outcomes) / len(outcomes)


def pitcher_score(p: Player, lineup: Sequence[Player], seed: int, n_pa: int) -> float:
    """wOBA allowed vs a fixed lineup over fresh outings (lower is better)."""
    rng = random.Random(seed)
    outs, pitches = [], 0
    for i in range(n_pa):
        if i % 27 == 0:
            pitches = 0                     # new outing
        ctx = PAContext(tired=tired_factor(p, pitches))
        o, n = plate_appearance(p, lineup[i % len(lineup)], ctx, rng)
        pitches += n
        outs.append(o)
    return woba(outs)


WOBA_SCALE = 1.15        # wOBA points per run per PA (rough)
RUNS_PER_HIT = 0.75      # runs a prevented single is worth (rough)
SB_RUNS, CS_RUNS = 0.20, -0.45
LINEUP_DEFENSE_WEIGHT = 10.0  # sum of position weights in a typical lineup
OUT_IN_PLAY_SHARE = 0.47      # share of PAs that end in a ball-in-play out


def hitter_score(p: Player, staff: Sequence[Player], seed: int, n_pa: int) -> float:
    """Runs per 600 PA from batting, base stealing and defense (higher is better).

    Batting comes from simulated plate appearances vs a fixed staff. Steals
    and defense use the same formulas the game sim uses, turned into runs.
    """
    rng = random.Random(seed)
    outs = [plate_appearance(staff[i % len(staff)], p, PAContext(), rng)[0] for i in range(n_pa)]
    per600 = 600 / n_pa
    batting = woba(outs) / WOBA_SCALE * 600
    on_first = sum(o in ("1B", "BB", "HBP") for o in outs) * per600 * 0.7   # 2nd base open ~70%
    s = steal_success_chance(p)
    stealing = on_first * steal_attempt_chance(p) * (s * SB_RUNS + (1 - s) * CS_RUNS)
    weight = POSITION_DEFENSE_WEIGHT.get(p.position, 1.0) / LINEUP_DEFENSE_WEIGHT
    team_points = (p.fielding - CENTRE["defense"]) * weight
    hits_saved = team_points * DEFENSE_HIT_COEF * 600
    errors_saved = team_points * ERROR_COEF * 600 * OUT_IN_PLAY_SHARE
    defense = (hits_saved + errors_saved) * RUNS_PER_HIT
    return batting + stealing + defense


def opponents(hitters: bool, seed: int = 100) -> list[Player]:
    """Fixed, developed third-year opponents (a lineup or a staff)."""
    coach = AdaptiveCoach()
    out = []
    for i in range(9):
        rng = random.Random(seed + i)
        p = generate_player(rng, position="P" if hitters else "CF", quality=0.6)
        develop(p, WEEKS_PER_YEAR * 2, coach, rng)
        p.grade = 3
        out.append(p)
    return out


def player_type(p: Player) -> str:
    c = p.con
    if p.is_pitcher:
        frame = "big" if c.height_final_cm > 183 else "small" if c.height_final_cm < 177 else "mid"
        ctrl = "cmd+" if c.command_talent > 0.6 else "cmd-"
        return f"{spin_label(c):<10}{frame:<6}{ctrl}"
    pos = "up-middle" if p.position in ("C", "SS", "2B", "CF") else "corner"
    pw = "frame+" if c.frame > 0.6 else "frame-"
    eye = "eye+" if c.eye_talent > 0.6 else "eye-"
    return f"{pos:<10}{pw:<7}{eye}"


def _evaluate_one(args: tuple) -> tuple[str, dict[str, float], bool]:
    """Raise one player under every strategy. Top-level so worker processes can run it."""
    seed, hitters, n_pa = args
    rng = random.Random(seed)
    pos = rng.choice(("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF")) if hitters else "P"
    base = generate_player(rng, position=pos, quality=0.5)
    strategies = HITTER_STRATEGIES if hitters else PITCHER_STRATEGIES
    opp = opponents(hitters)
    def score(p: Player) -> float:
        s = hitter_score(p, opp, seed + 2, n_pa) if hitters else pitcher_score(p, opp, seed + 2, n_pa)
        return -s if hitters else s                                # lower is better for both now

    policies: dict[str, TrainingPolicy] = {name: FixedRotation(plan) for name, plan in strategies.items()}
    policies["fitted coach"] = AdaptiveCoach()
    for phil in PHILOSOPHIES:
        policies[f"auto:{phil}"] = AutoCoach(phil)                 # nothing scouted
    scores: dict[str, float] = {"untrained": score(base)}
    for name, policy in policies.items():
        p = copy.deepcopy(base)
        raise_three_years(p, policy, random.Random(seed + 1))   # same luck for every strategy
        scores[name] = score(p)
    for phil in PHILOSOPHIES:                                      # everything scouted
        p = copy.deepcopy(base)
        p.known_traits = set(vars(p.con))
        raise_three_years(p, AutoCoach(phil), random.Random(seed + 1))
        scores[f"auto:{phil}+scouted"] = score(p)
    return player_type(base), scores, hitters


# ---------------------------------------------------------------- commands
def cmd_formula(args: argparse.Namespace) -> None:
    t0 = time.time()
    jobs = [(args.seed * 100_000 + i, args.hitters, args.pa) for i in range(args.n)]
    if args.workers > 1:
        with ProcessPoolExecutor(args.workers) as ex:
            results = list(ex.map(_evaluate_one, jobs, chunksize=8))
    else:
        results = [_evaluate_one(j) for j in jobs]

    fixed = list((HITTER_STRATEGIES if args.hitters else PITCHER_STRATEGIES))
    best = Counter()
    by_type: dict[str, Counter] = defaultdict(Counter)
    regret: dict[str, list[float]] = defaultdict(list)
    coach_wins = 0
    coach_vs: dict[str, int] = Counter()
    for ptype, scores, _ in results:
        fixed_scores = {k: scores[k] for k in fixed}
        b = min(fixed_scores, key=fixed_scores.get)
        best[b] += 1
        by_type[ptype][b] += 1
        for k in fixed:
            regret[k].append((fixed_scores[k] - fixed_scores[b]) * (1 if args.hitters else 1000))
        coach_wins += scores["fitted coach"] <= fixed_scores[b]
        for k in fixed:
            coach_vs[k] += scores["fitted coach"] < fixed_scores[k]

    who = "hitters" if args.hitters else "pitchers"
    print(f"== Training formula test: {args.n} {who}, 3 years, {args.pa} PA each "
          f"({time.time() - t0:.1f}s) ==")
    unit = "runs per 600 PA" if args.hitters else "wOBA allowed, points x1000"
    print("Share of players for whom each fixed strategy was the best, and the average")
    print(f"cost of always using it instead of that player's best ({unit}):")
    for k in sorted(fixed, key=lambda k: -best[k]):
        print(f"  {k:<18} best for {best[k] / args.n:5.0%}   avg cost {st.mean(regret[k]):5.1f}")
    print(f"  fitted coach (reads hidden caps) matched or beat the best fixed plan for "
          f"{coach_wins / args.n:.0%}")
    print("\nBest fixed strategy by hidden type:")
    for ptype in sorted(by_type):
        c = by_type[ptype]
        n = sum(c.values())
        top, cnt = c.most_common(1)[0]
        print(f"  {ptype:<26} n={n:3d}  most often: {top:<18} ({cnt / n:.0%})")

    top_share = best.most_common(1)[0][1] / args.n
    formula = min(fixed, key=lambda k: st.mean(regret[k]))
    print(f"  fitted coach beat the safest fixed plan ('{formula}') for "
          f"{coach_vs[formula] / args.n:.0%}")
    cost = st.mean(regret[formula])

    # Auto training: share of the best manual plan's improvement it reaches.
    # "Manual best" = the best of every fixed plan and the fitted coach, a
    # stand-in for a careful manager. Design targets: 60-75% with nothing
    # scouted, ~85% fully scouted with a matching coach, 65-70% mismatched.
    manual = fixed + ["fitted coach"]
    print("\nAuto training: growth as a share of each player's best manual plan (median):")
    autos = [k for k in results[0][1] if k.startswith("auto:")]
    for k in autos:
        shares, wins = [], 0
        for _, scores, _ in results:
            best_manual = min(scores[f] for f in manual)
            gain_best = scores["untrained"] - best_manual
            if gain_best > 0:
                shares.append((scores["untrained"] - scores[k]) / gain_best)
            wins += scores[k] < best_manual
        print(f"  {k:<26} {st.median(shares):5.0%}   beat the best manual plan for {wins / args.n:.0%}")
    # Per player, the philosophy that suits him best (matched) and worst (mismatched).
    for tag, label in (("", "nothing scouted"), ("+scouted", "fully scouted")):
        hi, lo = [], []
        for _, scores, _ in results:
            gain_best = scores["untrained"] - min(scores[f] for f in manual)
            if gain_best <= 0:
                continue
            shares = [(scores["untrained"] - scores[f"auto:{ph}{tag}"]) / gain_best for ph in PHILOSOPHIES]
            hi.append(max(shares))
            lo.append(min(shares))
        print(f"  {label}: matched coach {st.median(hi):.0%}, mismatched coach {st.median(lo):.0%}")

    print("\nVerdict:", end=" ")
    # 5 wOBA points is about 2.6 runs per 600 PA.
    if top_share > 0.5 or cost < (2.6 if args.hitters else 5):
        print(f"FORMULA RISK. '{formula}' is a safe default (avg cost {cost:.1f}).")
    else:
        print(f"OK. No strategy is best for most players; the safest one ('{formula}') "
              f"still costs {cost:.1f} ({unit}) on average.")


def cmd_league(args: argparse.Namespace) -> None:
    rows = []
    for s in range(args.seeds):
        eng = Engine.new(seed=args.seed + s)
        games = [g for r in eng.run_weeks(22) for g in r.games]
        rows.append(league_totals(games))
    print(f"== League stats: {args.seeds} worlds, spring and summer season ==")
    for k in rows[0]:
        vals = [r[k] for r in rows]
        fmt = "{:.3f}" if k == "AVG" else "{:.1%}" if "%" in k else "{:.2f}"
        print(f"  {k:<12} {fmt.format(st.mean(vals))}")
    print("Rough targets (to verify against real Korean HS stats): AVG .270-.300, "
          "K% 15-19%, BB% 9-12%, HR/G 0.2-0.5")


def cmd_calibrate(args: argparse.Namespace) -> None:
    """Usage-weighted league averages of the at-bat inputs (paste into atbat.CENTRE)."""
    acc: dict[str, float] = defaultdict(float)
    bat_w = pit_w = 0.0
    for s in range(args.seeds):
        eng = Engine.new(seed=args.seed + s)
        players = {p.id: p for t in eng.world.teams for p in t.roster}
        defense = {t.id: t.defense(t.lineup()) for t in eng.world.teams}
        for r in eng.run_weeks(22):
            for g in r.games:
                for tid, lines in g.batting.items():
                    for bl in lines:
                        p = players[bl.player_id]
                        for k in ("contact", "power", "eye", "speed"):
                            acc[k] += getattr(p, k) * bl.pa
                        bat_w += bl.pa
                for tid, lines in g.pitching.items():
                    for pl in lines:
                        prof = players[pl.player_id].pitching_profile()
                        w = pl.outs + 1
                        acc["miss"] += prof.miss * w
                        acc["command"] += prof.command * w
                        acc["weak"] += prof.weak_contact * w
                        acc["defense"] += defense[tid] * w
                        pit_w += w
    out = {k: round(v / (bat_w if k in ("contact", "power", "eye", "speed") else pit_w), 1)
           for k, v in acc.items()}
    print("CENTRE =", out)


def cmd_seasons(args: argparse.Namespace) -> None:
    eng = Engine.new(seed=args.seed)
    user = eng.world.user_team
    for _ in range(args.years):
        year = eng.world.year
        reports = eng.run_year()
        games = [g for r in reports for g in r.games]
        lt = league_totals(games)
        champs = [h for h in eng.world.history if h["year"] == year]
        print(f"== {year} ==  AVG {lt['AVG']:.3f}  K% {lt['K%']:.1%}  R/G {lt['R/G (both)']:.1f}")
        for h in champs:
            print(f"  {h['name']}: {h['champion_name']}")
        ug = [g for g in games if user.id in (g.home_id, g.away_id)]
        w = sum(g.winner_id == user.id for g in ug)
        l = sum(g.winner_id not in (None, user.id) for g in ug)
        print(f"  {user.name}: {w}-{l} (reputation {user.reputation:.2f})")
        for r in reports:
            for e in r.events:
                if e.team_id == user.id and e.kind != "injury":
                    print(f"    [{r.month}] {e.text}")
        aces = sorted((p for t in eng.world.teams for p in t.roster if p.is_pitcher),
                      key=lambda p: -p.velocity)[:3]
        print("  hardest throwers:", "; ".join(p.short() for p in aces))


def cmd_careers(args: argparse.Namespace) -> None:
    """Contract reviews (career.py) of a manager who leaves everything on auto
    and lets every event take its default: how often is he renewed or fired?"""
    from . import origins
    mgr = origins.make_manager("", "pro", {"coaching": 2, "scouting": 1, "network": 2})
    scores: list[int] = []
    parts: dict[str, list[int]] = defaultdict(list)
    verdicts: Counter = Counter()
    by_origin: dict[str, list[int]] = defaultdict(list)
    for s in range(args.seeds):
        for offer in range(3):
            eng = origins.new_engine(args.seed + s, mgr, offer)
            origin = eng.world.origin
            for _ in range(args.years):
                for r in eng.run_year():
                    for e in r.events:
                        if e.kind == "contract_review":
                            scores.append(e.data["score"])
                            by_origin[origin].append(e.data["score"])
                            for k, v in e.data["parts"].items():
                                parts[k].append(v)
                            verdicts[e.data["verdict"]] += 1
                        elif e.kind in ("career_offers", "career_move", "career_warning", "dismissal"):
                            verdicts[e.kind] += 1
    print(f"== Careers: {args.seeds} worlds x 3 offers x {args.years} years, auto manager ==")
    print(f"  review score  mean {st.mean(scores):.1f}  sd {st.pstdev(scores):.1f}  "
          f"below 60: {sum(x < 60 for x in scores) / len(scores):.0%}")
    print("  parts:", "  ".join(f"{k} {st.mean(v):.1f}" for k, v in parts.items()))
    print("  by first school:", "  ".join(f"{k} {st.mean(v):.1f}" for k, v in by_origin.items()))
    print("  verdicts:", dict(verdicts))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m hsb.batch", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("formula", help="training formula test")
    f.add_argument("--n", type=int, default=300, help="players to test")
    f.add_argument("--pa", type=int, default=900, help="plate appearances per evaluation")
    f.add_argument("--hitters", action="store_true", help="test position players instead")
    f.add_argument("--workers", type=int, default=1, help="processes to use")
    f.add_argument("--seed", type=int, default=11)
    f.set_defaults(fn=cmd_formula)
    for name, fn in (("league", cmd_league), ("calibrate", cmd_calibrate)):
        s = sub.add_parser(name)
        s.add_argument("--seeds", type=int, default=3)
        s.add_argument("--seed", type=int, default=1)
        s.set_defaults(fn=fn)
    s = sub.add_parser("seasons", help="run whole school years")
    s.add_argument("--years", type=int, default=3)
    s.add_argument("--seed", type=int, default=1)
    s.set_defaults(fn=cmd_seasons)
    s = sub.add_parser("careers", help="contract reviews and firings of an auto-run manager")
    s.add_argument("--seeds", type=int, default=6)
    s.add_argument("--years", type=int, default=4)
    s.add_argument("--seed", type=int, default=1)
    s.set_defaults(fn=cmd_careers)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
