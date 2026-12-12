"""Season stat totals, built from box scores."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from .game import GameResult

BAT_KEYS = ("pa", "ab", "h", "d2", "d3", "hr", "bb", "hbp", "k", "r", "rbi", "sb", "cs", "roe")
PIT_KEYS = ("outs", "hits", "runs", "bb", "k", "hr", "pitches")


def add_game(totals: dict[str, dict[str, float]], g: GameResult) -> None:
    """Add one game's box score into per-player totals (in place)."""
    for lines in g.batting.values():
        for bl in lines:
            t = totals.setdefault(bl.player_id, {})
            for k in BAT_KEYS:
                t[k] = t.get(k, 0) + getattr(bl, k)
    for lines in g.pitching.values():
        for pl in lines:
            t = totals.setdefault(pl.player_id, {})
            t["g_p"] = t.get("g_p", 0) + 1
            for k in PIT_KEYS:
                t["p_" + k] = t.get("p_" + k, 0) + getattr(pl, k)


def batting_line(t: dict[str, float]) -> dict[str, float]:
    ab, pa = t.get("ab", 0), t.get("pa", 0)
    h = t.get("h", 0)
    tb = h + t.get("d2", 0) + 2 * t.get("d3", 0) + 3 * t.get("hr", 0)
    obp_den = ab + t.get("bb", 0) + t.get("hbp", 0)
    return {
        "AVG": h / ab if ab else 0.0,
        "OBP": (h + t.get("bb", 0) + t.get("hbp", 0)) / obp_den if obp_den else 0.0,
        "SLG": tb / ab if ab else 0.0,
        "HR": t.get("hr", 0),
        "PA": pa,
    }


def pitching_line(t: dict[str, float]) -> dict[str, float]:
    ip = t.get("p_outs", 0) / 3
    return {
        "IP": ip,
        "ERA": 9 * t.get("p_runs", 0) / ip if ip else 0.0,   # all runs as earned (no errors yet)
        "K9": 9 * t.get("p_k", 0) / ip if ip else 0.0,
        "BB9": 9 * t.get("p_bb", 0) / ip if ip else 0.0,
    }


def league_totals(games: Iterable[GameResult]) -> dict[str, float]:
    """Whole-league rates, for checking the sim against real numbers."""
    tot: dict[str, float] = defaultdict(float)
    n_games = 0
    for g in games:
        n_games += 1
        tot["runs"] += g.home_runs + g.away_runs
        tot["called"] += g.called
        tot["errors"] += sum(g.errors.values())
        for lines in g.batting.values():
            for bl in lines:
                for k in BAT_KEYS:
                    tot[k] += getattr(bl, k)
    pa, ab = tot["pa"] or 1, tot["ab"] or 1
    return {
        "games": n_games,
        "AVG": tot["h"] / ab,
        "K%": tot["k"] / pa,
        "BB%": tot["bb"] / pa,
        "SB/G": tot["sb"] / max(1, n_games),
        "SB%": tot["sb"] / max(1, tot["sb"] + tot["cs"]),
        "E/G (both)": tot["errors"] / max(1, n_games),
        "HR/G": tot["hr"] / max(1, n_games),
        "R/G (both)": tot["runs"] / max(1, n_games),
        "called%": tot["called"] / max(1, n_games),
    }
