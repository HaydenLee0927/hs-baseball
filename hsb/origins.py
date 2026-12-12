"""Start options for a new game: "school origin cards" (학교 기원 카드).

Each card decides what kind of school the manager takes over, the scenes of
the intro (appointment, first meeting with the squad) and a short first goal.
Everything a card says is plain data in ORIGINS, so trying a different start
system (job offers, manager backgrounds, ...) means replacing this file and
`new_engine`, not the client: the client only draws what `cards()` and
`intro()` return.

Fixed per seed whatever the card: legend placement (scouting has its own
world-seeded RNG). The card's roster changes use their own RNG too.
"""
from __future__ import annotations

import random
import zlib

from .calendar import CALENDAR
from .constitution import roll_constitution
from .engine import Engine
from .player import generate_player
from .world import GRADE_PLAN, REGIONS, create_world

# Last week of the first-half weekend league: deadline of every first goal.
FIRST_HALF_END = max(s.week for s in CALENDAR if s.event == "league1")

ORIGINS = {
    "fallen": {
        "name": "몰락한 명문",
        "tagline": "우승기는 진열장에, 선수는 떠났다",
        "school": "청솔고",
        "region": REGIONS[2],
        "roster_quality": 0.3,      # who is left
        "reputation": 0.6,          # what the name still pulls in at recruiting
        "facts": ["명성 높음: 좋은 신입생이 관심을 보인다", "3학년이 적고 선수층이 얇다",
                  "옛 영광을 기억하는 3학년 주장 한 명"],
        "goal": {"kind": "rank", "league": "league1", "target": 4,
                 "text": "전반기 주말리그 4위 안에 들어 청운기 출전권 따기"},
        "appointment": [
            ["교장", "십 년 전만 해도 이 운동장에 우승기가 걸려 있었습니다."],
            ["교장", "지금은 3학년이 몇 명 안 남았어요. 잘하는 애들은 다 다른 학교로 갔고요."],
            ["교장", "동문회가 기다려 줄 시간은 길지 않을 겁니다. 그래도 부탁드립니다."],
            ["", "먼지 앉은 트로피 진열장 앞에서, 감독 생활이 시작됐다."],
        ],
        "captain_line": "주장 {captain}입니다. 남은 사람끼리라도, 제대로 한번 해보고 싶습니다.",
    },
    "new": {
        "name": "신생팀",
        "tagline": "창단 2년째, 아직 아무도 이겨 본 적 없다",
        "school": "새빛고",
        "region": REGIONS[0],
        "roster_quality": 0.22,
        "reputation": 0.1,
        "no_seniors": True,         # founded last year: 1st and 2nd graders only
        "facts": ["3학년이 없다: 1·2학년만", "명성 거의 없음", "모두가 같이 크는 팀"],
        "goal": {"kind": "wins", "target": 1, "text": "창단 첫 공식전 승리 (전반기 주말리그 안에)"},
        "appointment": [
            ["교장", "야구부를 만든 지 이제 1년입니다. 3학년은 아직 없어요."],
            ["교장", "장비도 새것, 유니폼도 새것입니다. 이기는 법만 아직 아무도 모르죠."],
            ["", "페인트 냄새가 덜 빠진 더그아웃. 이 팀의 첫 번째 감독이 됐다."],
        ],
        "captain_line": "주장 {captain}입니다. 저희, 공식전에서 아직 한 번도 못 이겼습니다.",
    },
    "rural": {
        "name": "시골 약체",
        "tagline": "부원 스무 명, 그리고 아무도 모르는 1학년",
        "school": "들녘고",
        "region": REGIONS[3],
        "roster_quality": 0.12,
        "reputation": 0.12,
        "gem": True,                # one first-year pitcher with real talent
        "facts": ["부원이 적다", "명성 낮음", "숨은 재능이 있는 1학년 투수 한 명"],
        "goal": {"kind": "wins", "target": 2, "text": "전반기 주말리그 2승"},
        "appointment": [
            ["교장", "버스가 하루에 네 번 들어오는 동네입니다. 먼 길 오셨어요."],
            ["교장", "부원은 스무 명 남짓입니다. 그래도 애들이 야구를 정말 좋아해요."],
            ["", "운동장 펜스 너머로 논이 펼쳐져 있었다."],
        ],
        "captain_line": "주장 {captain}입니다. 감독님, 1학년 {rookie} 공을 꼭 한번 봐 주세요.",
    },
}

DEFAULT_ORIGIN = "fallen"


def cards() -> list[dict]:
    """What the new-game screen shows, one card per origin."""
    return [{"id": k, "name": o["name"], "tagline": o["tagline"], "school": o["school"],
             "region": o["region"], "facts": o["facts"], "goal": o["goal"]["text"]}
            for k, o in ORIGINS.items()]


def new_engine(seed: int, origin: str | None = None, school_name: str | None = None) -> Engine:
    origin = origin or DEFAULT_ORIGIN
    o = ORIGINS[origin]
    world = create_world(seed=seed, user_region=o["region"], user_reputation=o["roster_quality"],
                         user_school_name=(school_name or "").strip() or o["school"])
    world.origin = origin
    team = world.user_team
    team.reputation = o["reputation"]
    rng = random.Random(f"origin:{seed}:{origin}")
    if o.get("no_seniors"):
        juniors = [p for p in team.roster if p.grade == 2]
        team.roster = [p for p in team.roster if p.grade < 3]
        # a second year's worth of first-years so a lineup and staff exist
        for pos in GRADE_PLAN[:len(juniors)]:
            p = generate_player(rng, grade=1, position=pos, quality=o["roster_quality"])
            p.school_id = team.id
            team.roster.append(p)
    if o.get("gem"):
        first = [p for p in team.roster if p.grade == 1 and p.is_pitcher]
        gem = generate_player(rng, grade=1, position="P", quality=0.95,
                              con=roll_constitution(rng, 0.97))
        gem.school_id = team.id
        team.roster[team.roster.index(first[0])] = gem
    return Engine(world)


def _pick(team) -> dict:
    """The three players the intro introduces by name."""
    roster = team.roster
    top = max(g for g in (p.grade for p in roster))
    captain = max((p for p in roster if p.grade == top and not p.is_pitcher),
                  key=lambda p: p.overall(), default=roster[0])
    ace = max((p for p in roster if p.is_pitcher), key=lambda p: p.overall())
    firsts = [p for p in roster if p.grade == 1 and p not in (captain, ace)]
    rookie = max(firsts, key=lambda p: p.con.potential) if firsts else captain
    return {"captain": captain, "ace": ace, "rookie": rookie}


def staff_look(role: str) -> dict:
    """Portrait part ids for a non-player character (principal, ...)."""
    h = zlib.crc32(role.encode())
    return {"skin": f"{h % 3}{h // 3 % 3}", "hair": f"{h // 9 % 4}2", "eyes": str(h // 36 % 4),
            "mouth": "1"}


def goal_status(engine: Engine) -> dict | None:
    """The first goal and how it stands: open, done or missed."""
    origin = getattr(engine.world, "origin", None)
    if origin not in ORIGINS:
        return None
    g, w = ORIGINS[origin]["goal"], engine.world
    if w.year != w.start_year:      # only the first school year has a first goal
        return None
    uid = w.user_team_id
    past_deadline = w.week > FIRST_HALF_END
    if g["kind"] == "wins":
        wins = 0
        for r in engine.results:
            if uid in (r.home_id, r.away_id) and r.day // 7 <= FIRST_HALF_END:
                us, them = (r.home_runs, r.away_runs) if r.home_id == uid else (r.away_runs, r.home_runs)
                wins += us > them
        done = wins >= g["target"]      # wins can't be lost again
        progress = f"{wins} / {g['target']}승"
    else:   # rank in the region table of a league half, final at the deadline
        table = w.standings.get(g["league"], {}).get(w.user_team.region)
        ids = [t.id for t in w.region_teams(w.user_team.region)]
        played = table is not None and uid in table.records
        rank = table.order(ids).index(uid) + 1 if played else len(ids)
        done = past_deadline and rank <= g["target"]
        progress = f"현재 {rank}위 (목표 {g['target']}위 안)" if played else "아직 경기 전"
    state = "done" if done else "missed" if past_deadline else "open"
    return {"text": g["text"], "progress": progress, "state": state,
            "deadline": CALENDAR[FIRST_HALF_END].label}


def intro(engine: Engine) -> dict:
    """Scenes of the new-game intro, names filled in from the real roster."""
    origin = getattr(engine.world, "origin", None) or DEFAULT_ORIGIN
    o = ORIGINS[origin]
    team = engine.world.user_team
    who = _pick(team)
    names = {k: p.name for k, p in who.items()} | {"school": team.name}
    squad = [
        {"id": who["captain"].id, "role": "주장", "line": o["captain_line"].format(**names)},
        {"id": who["ace"].id, "role": "에이스",
         "line": f"{who['ace'].name}, {who['ace'].grade}학년 투수입니다. 마운드는 맡겨 주세요."},
        {"id": who["rookie"].id, "role": "1학년",
         "line": f"{who['rookie'].name}입니다! 아직 아무것도 모르지만, 열심히 하겠습니다."},
    ]
    return {"origin": origin, "name": o["name"], "school": team.name, "region": team.region,
            "appointment": [{"speaker": s, "text": t.format(**names)} for s, t in o["appointment"]],
            "principal_look": staff_look(f"principal:{origin}"),
            "squad": squad, "goal": goal_status(engine)}
