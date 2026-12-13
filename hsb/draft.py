"""The fall draft (KBO 신인드래프트), at the real scale.

Kept light on purpose: pro careers are a draft slot and yearly lines only.
Pro scouts see current ability plus a fuzzy read on upside.

The 2027 KBO draft (21 Sep 2026) took 110 players, 10 clubs x 11 rounds:
87 high-school seniors, 22 college players (4 of them early-draft) and 1
other (an ex-major-leaguer from an independent club). 1,280 applied: 891
high-school seniors, 326 college seniors, 43 early and 20 overseas or other
(마이데일리 2026-09-21, 엑스포츠뉴스 2026-09-22).

This world follows 28 of the country's 102 weekend-league schools, so the
board is filled out with the rest of the country: seniors of schools off the
map, college players and returnees, generated as names and values only.
Our own undrafted seniors can keep playing in college and come back to the
draft two (early) or four years later.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from .player import Player, random_name

PRO_TEAMS = 10              # one pick per pro club per round
ROUNDS = 11
PICKS = PRO_TEAMS * ROUNDS  # 110, as in the 2027 draft
NATIONAL_SCHOOLS = 102      # 2026 weekend league
APPLY_SHARE = 0.7           # seniors who apply (891 applicants from 102 schools of ~13 a grade)
COLLEGE_SHARE = 0.45        # undrafted applicants who keep playing in college
EARLY_SHARE = 0.12          # of them, back after two years (43 early of 369 college applicants)
COLLEGE_GROWTH = -1.0       # mean pro-value gain from college years (tuned: about 22 college picks)
OTHERS = 20                 # overseas returnees, independent leagues: applicants a year
# Pro clubs take arms first: 62 of the 110 picks in 2027 were pitchers. Pitching
# and hitting ratings are on different scales, so this lifts pitchers to that share.
PITCHER_PREMIUM = 15.0
# Expected share of a world's seniors drafted out of high school (87 of 891 applicants).
DRAFT_SHARE = APPLY_SHARE * 87 / 891
KIND_KO = {"hs": "고졸", "college": "대졸", "early": "얼리", "other": "해외·독립"}

OFF_MAP_SCHOOLS = ["강변", "개나리", "구름", "금빛", "꽃뫼", "너울", "녹원", "느티", "달빛", "대숲",
                   "들꽃", "모래", "무지개", "물빛", "반석", "백양", "버들", "빛고을", "산들", "새길",
                   "샛별", "석류", "송림", "수정", "아침", "옥천", "우듬지", "은솔", "이슬", "청솔"]
COLLEGES = ["한누리대", "가온대", "새빛대", "청솔대", "해오름대", "누리대", "동녘대", "바람대",
            "백두대", "한별대", "서해대", "남도대"]


@dataclass
class CollegePlayer:
    """One of our graduates still playing, in college, for a later draft."""

    player_id: str
    name: str
    hs_name: str               # his high school
    position: str
    college: str
    value: float               # pro value when he comes back (college years included)
    draft_year: int
    early: bool


def pro_value(p: Player, rng: random.Random | None = None) -> float:
    """Pro scouts' value. Without rng: the expected value (no scout noise)."""
    upside = 18 * p.con.potential + (6 if p.con.growth_type == "late" else 0)
    velo_bonus = max(0.0, p.velocity - 140) * 0.8 if p.is_pitcher else 0.0
    arm = PITCHER_PREMIUM if p.is_pitcher else 0.0
    return p.overall() + upside + velo_bonus + arm + (rng.gauss(0, 4) if rng else 0.0)


def run_draft(seniors: list[Player], rng: random.Random, adjust: dict[str, float] | None = None,
              school_of=None, n_schools: int = NATIONAL_SCHOOLS, college: list[CollegePlayer] = (),
              year: int = 0) -> tuple[dict[str, tuple[int, int]], list[dict]]:
    """The national draft. Returns (player id -> (round, overall pick) for this
    world's players, college ones included, and the 110-pick board).

    seniors: this world's third-years in the draft pool. school_of(player) gives
    his school's name for the board. n_schools: schools this world follows.
    adjust: player id -> change to his value (e.g. a discipline record)."""
    adjust = adjust or {}
    school_of = school_of or (lambda p: "")
    pool: list[dict] = []
    # This world's seniors: the weakest don't apply (college or work instead).
    scored = sorted(((pro_value(p, rng) + adjust.get(p.id, 0.0), p) for p in seniors),
                    key=lambda x: -x[0])
    applying = scored[:round(len(scored) * APPLY_SHARE)]
    for v, p in applying:
        pool.append({"value": v, "name": p.name, "school": school_of(p), "kind": "hs",
                     "position": p.position, "player_id": p.id})
    # Seniors of the schools off the map, like ours.
    extra = round(len(applying) * (NATIONAL_SCHOOLS / max(1, n_schools) - 1))
    for _ in range(extra if applying else 0):
        v, p = rng.choice(applying)
        pool.append({"value": v + rng.gauss(0, 3), "name": random_name(rng),
                     "school": f"{rng.choice(OFF_MAP_SCHOOLS)}고", "kind": "hs", "position": p.position})
    # College players: ours who come back this year, and the country's.
    ours = [c for c in college if c.draft_year == year]
    for c in ours:
        pool.append({"value": c.value + rng.gauss(0, 4), "name": c.name,
                     "school": f"{c.college} ({c.hs_name} 출신)", "kind": "early" if c.early else "college",
                     "position": c.position, "player_id": c.player_id})
    hs_values = sorted(x["value"] for x in pool if x["kind"] == "hs")
    undrafted = hs_values[:max(1, len(hs_values) - PICKS)]       # who a college gets
    n_college = round(len(undrafted) * COLLEGE_SHARE) - len(ours)
    for _ in range(max(0, n_college)):
        early = rng.random() < EARLY_SHARE
        grow = rng.gauss(COLLEGE_GROWTH * (0.6 if early else 1.0), 5)
        pool.append({"value": rng.choice(undrafted) + grow, "name": random_name(rng),
                     "school": rng.choice(COLLEGES), "kind": "early" if early else "college",
                     "position": rng.choice(["P", "P", "C", "SS", "2B", "3B", "CF", "LF", "RF", "1B"])})
    # Overseas returnees and independent leaguers: a few are ready now.
    top = sorted(hs_values)[-PICKS:] or [0.0]
    for _ in range(OTHERS):
        pool.append({"value": rng.choice(top) - abs(rng.gauss(20, 8)), "name": random_name(rng),
                     "school": rng.choice(["독립리그", "해외 복귀", "해외 복귀"]), "kind": "other",
                     "position": rng.choice(["P", "P", "C", "SS", "CF", "1B"])})
    pool.sort(key=lambda x: -x["value"])
    board = []
    picks: dict[str, tuple[int, int]] = {}
    for i, x in enumerate(pool[:PICKS]):
        rnd = i // PRO_TEAMS + 1
        board.append({"pick": i + 1, "round": rnd, "name": x["name"], "school": x["school"],
                      "kind": x["kind"], "position": x["position"], "player_id": x.get("player_id")})
        if x.get("player_id"):
            picks[x["player_id"]] = (rnd, i + 1)
    return picks, board


def go_to_college(seniors: list[Player], picks: dict[str, tuple[int, int]], year: int,
                  rng: random.Random, school_of=None) -> list[CollegePlayer]:
    """Undrafted seniors of this world who keep playing in college (the
    applicants: the weakest seniors stop playing)."""
    school_of = school_of or (lambda p: "")
    ranked = sorted(seniors, key=lambda p: -pro_value(p))
    out = []
    for p in ranked[:round(len(ranked) * APPLY_SHARE)]:
        if p.id in picks or rng.random() >= COLLEGE_SHARE:
            continue
        early = rng.random() < EARLY_SHARE
        grow = rng.gauss(COLLEGE_GROWTH * (0.6 if early else 1.0), 5) + 4 * (p.con.potential - 0.5)
        out.append(CollegePlayer(p.id, p.name, school_of(p), p.position, rng.choice(COLLEGES),
                                 pro_value(p) + grow, year + (2 if early else 4), early))
    return out
