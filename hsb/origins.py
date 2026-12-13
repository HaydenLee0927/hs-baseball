"""How a new game starts: make the manager, then pick one of the job offers.

    1. Manager: a name, a background (+1 to one stat) and points spread over
       three stats. Each stat does something in the engine:
           coaching  지도력        the user team's training efficiency
           scouting  스카우트 안목  starting scouting eye (narrower ranges)
           network   인맥          starting scouting network, and better offers
    2. Offers (부임 제안서): real schools of this world ask the manager to take
       over. Each comes with its situation (fallen powerhouse, new team, rural
       underdog, ...): the situation shapes the roster, the appointment scene,
       the squad's first words and a short first goal.

Everything shown is plain data in STATS / BACKGROUNDS / SITUATIONS; the client
only draws what `manager_options()`, `offers()` and `intro()` return.

Fixed per seed whatever the choices: legend placement (scouting has its own
world-seeded RNG) and the other schools. Roster changes use their own RNG.
"""
from __future__ import annotations

import random
import zlib

from .calendar import CALENDAR, WEEKS_PER_YEAR
from .constitution import roll_constitution
from .engine import Engine
from .player import generate_player
from .policies import AdaptiveCoach, AutoCoach
from .team import class_size, grade_positions
from .world import SCHOOL_NAMES, World, create_world, develop

# Last week of the first-half weekend league: deadline of every first goal.
FIRST_HALF_END = max(s.week for s in CALENDAR if s.event == "league1")

STATS = {
    "coaching": {"name": "지도력", "desc": "훈련 효율이 오른다"},
    "scouting": {"name": "스카우트 안목", "desc": "유망주 능력 범위가 처음부터 좁게 보인다"},
    "network": {"name": "인맥", "desc": "소문을 빨리 듣고, 더 좋은 학교에서 제안이 온다"},
}
STAT_MIN, STAT_MAX, FREE_POINTS = 1, 5, 5

BACKGROUNDS = {
    "pro": {"name": "전직 프로 선수", "line": "프로에서 7년. 몸으로 배운 야구를 가르친다.", "bonus": "coaching"},
    "scout": {"name": "스카우트 출신", "line": "전국 중학교 운동장은 거의 다 가 봤다.", "bonus": "scouting"},
    "ob": {"name": "모교 코치 출신", "line": "휴대폰에 야구부 선후배 연락처가 가득하다.", "bonus": "network"},
}

SITUATIONS = {
    "fallen": {
        "name": "몰락한 명문",
        "tagline": "우승기는 진열장에, 선수는 떠났다",
        "contract_years": 2,       # 계약 기간 (career.py): patient schools give longer
        "rep_rank": 0.45,           # which school of the world writes (0 strongest, 1 weakest)
        "roster_quality": 0.3,      # who is left
        "reputation": 0.6,          # what the name still pulls in at recruiting
        "grade_sizes": {1: 8, 2: 7, 3: 5},
        "facts": ["명성 높음: 좋은 신입생이 관심을 보인다", "3학년이 적고 선수층이 얇다"],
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
        "contract_years": 3,
        "rep_rank": 1.0,
        "roster_quality": 0.22,
        "reputation": 0.1,
        "grade_sizes": {1: 10, 2: 10},   # founded last year: no 3rd graders
        "facts": ["3학년이 없다: 1·2학년만", "명성 거의 없음"],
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
        "contract_years": 3,
        "rep_rank": 0.95,
        "roster_quality": 0.12,
        "reputation": 0.12,
        "gem": True,                # one first-year pitcher with real talent
        "facts": ["부원이 적고 명성 낮음", "숨은 재능이 있는 1학년 투수 한 명"],
        "goal": {"kind": "wins", "target": 2, "text": "전반기 주말리그 2승"},
        "appointment": [
            ["교장", "버스가 하루에 네 번 들어오는 동네입니다. 먼 길 오셨어요."],
            ["교장", "부원은 스무 명 남짓입니다. 그래도 애들이 야구를 정말 좋아해요."],
            ["", "운동장 펜스 너머로 논이 펼쳐져 있었다."],
        ],
        "captain_line": "주장 {captain}입니다. 감독님, 1학년 {rookie} 공을 꼭 한번 봐 주세요.",
    },
    "steady": {
        "name": "중위권 학교",
        "tagline": "늘 중간. 한 끗이 모자랐다",
        "contract_years": 2,
        "rep_rank": 0.5,
        "facts": ["선수단은 그대로", "학교도 학부모도 '이번엔 다르길' 바란다"],
        "goal": {"kind": "wins", "target": 4, "text": "전반기 주말리그 4승"},
        "appointment": [
            ["교장", "우리 학교는 늘 중간이었습니다. 못하지도, 잘하지도 않고요."],
            ["교장", "전임 감독님은 '이 정도면 됐다'고 하셨죠. 저는 생각이 좀 다릅니다."],
            ["", "평범한 운동장. 평범하지 않은 한 해를 만들 수 있을까."],
        ],
        "captain_line": "주장 {captain}입니다. 올해는 한 단계 더 올라가 보고 싶습니다.",
    },
    "powerhouse": {
        "name": "지역 강호",
        "tagline": "이기는 게 당연한 학교",
        "contract_years": 1,
        "rep_rank": 0.05,
        "facts": ["강한 선수단, 높은 명성", "기대만큼 압박도 크다"],
        "goal": {"kind": "rank", "league": "league1", "target": 1, "text": "전반기 주말리그 1위"},
        "appointment": [
            ["교장", "이 학교에서 2위는 칭찬받는 성적이 아닙니다."],
            ["교장", "선수는 충분합니다. 감독님은 이기기만 하시면 돼요."],
            ["", "전광판에 학교 이름이 걸린 야구장. 실패할 핑계는 없다."],
        ],
        "captain_line": "주장 {captain}입니다. 저희는 우승하러 왔습니다.",
    },
}


# ---------------------------------------------------------------- manager
def manager_options() -> dict:
    """What the make-the-manager screen shows."""
    return {"stats": STATS, "backgrounds": BACKGROUNDS,
            "min": STAT_MIN, "max": STAT_MAX, "points": FREE_POINTS}


def make_manager(name: str, background: str, points: dict[str, int]) -> dict:
    """Check the player's choices. points: extra levels bought per stat."""
    if background not in BACKGROUNDS:
        raise ValueError(f"unknown background {background!r}")
    if any(k not in STATS or int(v) < 0 for k, v in points.items()):
        raise ValueError(f"bad stat points {points!r}")
    if sum(int(v) for v in points.values()) > FREE_POINTS:
        raise ValueError(f"at most {FREE_POINTS} points")
    bonus = BACKGROUNDS[background]["bonus"]
    stats = {k: min(STAT_MAX, STAT_MIN + int(points.get(k, 0)) + (k == bonus)) for k in STATS}
    return {"name": (name or "").strip(), "background": background, "stats": stats}


# ---------------------------------------------------------------- offers
def _offer_plan(manager: dict, rng: random.Random) -> list[str]:
    """Which situations write to this manager. A better network reaches better schools."""
    low = rng.sample(["new", "rural"], 2)
    net = manager["stats"]["network"]
    third = "powerhouse" if net >= 5 else "steady" if net >= 3 else low[1]
    return ["fallen", low[0], third]


def _build(seed: int, manager: dict) -> tuple[World, list[tuple[str, str]]]:
    """The world and its offers as (situation, team id). Same inputs, same result."""
    world = create_world(seed=seed)
    rng = random.Random(f"offers:{seed}")
    ai = sorted((t for t in world.teams if not t.is_user), key=lambda t: -t.reputation)
    out, used = [], set()
    for sit in _offer_plan(manager, rng):
        i = round(SITUATIONS[sit]["rep_rank"] * (len(ai) - 1))
        pick = next(t for t in ai[i:] + ai[:i][::-1] if t.id not in used)
        used.add(pick.id)
        out.append((sit, pick.id))
    for sit, tid in out:   # each offered school already looks like its situation
        _reshape(world.team(tid), SITUATIONS[sit], random.Random(f"origin:{seed}:{sit}"))
    return world, out


def offers(seed: int, manager: dict) -> list[dict]:
    """The job offers the new-game screen shows (real schools of the seed's world)."""
    world, plan = _build(seed, manager)
    result = []
    for i, (sit, tid) in enumerate(plan):
        s, t = SITUATIONS[sit], world.team(tid)
        region = sorted(world.group_teams(t.group), key=lambda x: -x.strength())
        result.append({"id": i, "situation": sit, "name": s["name"], "tagline": s["tagline"],
                       "school": t.name, "region": t.region, "group": t.group, "facts": s["facts"],
                       "goal": s["goal"]["text"], "contract_years": s["contract_years"],
                       "players": len(t.roster),
                       "by_grade": [sum(p.grade == g for p in t.roster) for g in (1, 2, 3)],
                       "strength_rank": region.index(t) + 1, "region_size": len(region),
                       "reputation": round(t.reputation, 2)})
    return result


def new_engine(seed: int, manager: dict, offer: int, school_name: str | None = None) -> Engine:
    """Accept one offer: the manager takes over that school."""
    world, plan = _build(seed, manager)
    sit, tid = plan[offer]
    # The placeholder user school of create_world becomes an ordinary rival.
    old = world.user_team
    taken = {t.name for t in world.teams}
    old.name = next((f"{n}고" for n in SCHOOL_NAMES if f"{n}고" not in taken), "한마음고")
    old.is_user, old.policy = False, AdaptiveCoach()
    team = world.team(tid)
    team.is_user, team.policy = True, AutoCoach()
    world.user_team_id = tid
    if school_name and school_name.strip():
        team.name = school_name.strip()
    world.origin, world.manager = sit, manager
    world.coach_bonus = 0.9 + 0.05 * manager["stats"]["coaching"]      # 0.95 ... 1.15
    engine = Engine(world)
    engine.career.contract_years = SITUATIONS[sit]["contract_years"]
    sc = engine.hooks.scouting
    sc.skill = 0.1 + 0.08 * manager["stats"]["scouting"]               # 0.18 ... 0.5 (was 0.2)
    sc.network = 0.5 * manager["stats"]["network"]                     # 0.5 ... 2.5 (was 1.0)
    return engine


def _reshape(team, s: dict, rng: random.Random) -> None:
    """Make the roster match the situation (situations without roster keys keep it)."""
    if "roster_quality" in s:
        q = s["roster_quality"]
        sizes = s.get("grade_sizes") or {g: class_size(q) for g in (1, 2, 3)}
        team.roster = []
        for g, n in sizes.items():
            for pos in grade_positions(n):
                p = generate_player(rng, grade=1, position=pos, quality=q)
                develop(p, WEEKS_PER_YEAR * (g - 1), AdaptiveCoach(), rng)
                p.grade, p.school_id = g, team.id
                team.roster.append(p)
    if "reputation" in s:
        team.reputation = s["reputation"]
    if s.get("gem"):
        first = [p for p in team.roster if p.grade == 1 and p.is_pitcher]
        gem = generate_player(rng, grade=1, position="P", quality=0.95, con=roll_constitution(rng, 0.97))
        gem.school_id = team.id
        team.roster[team.roster.index(first[0])] = gem


# ---------------------------------------------------------------- intro + goal
def _pick(team) -> dict:
    """The three players the intro introduces by name."""
    roster = team.roster
    top = max(p.grade for p in roster)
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
    if origin not in SITUATIONS:
        return None
    g, w = SITUATIONS[origin]["goal"], engine.world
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
        table = w.standings.get(g["league"], {}).get(w.user_team.group)
        ids = [t.id for t in w.group_teams(w.user_team.group)]
        played = table is not None and uid in table.records
        rank = table.order(ids).index(uid) + 1 if played else len(ids)
        done = past_deadline and rank <= g["target"]
        progress = f"현재 {rank}위 (목표 {g['target']}위 안)" if played else "아직 경기 전"
    state = "done" if done else "missed" if past_deadline else "open"
    return {"text": g["text"], "progress": progress, "state": state,
            "deadline": CALENDAR[FIRST_HALF_END].label}


def intro(engine: Engine) -> dict:
    """Scenes of the new-game intro, names filled in from the real roster."""
    w = engine.world
    origin = w.origin if w.origin in SITUATIONS else "steady"
    s = SITUATIONS[origin]
    team = w.user_team
    who = _pick(team)
    names = {k: p.name for k, p in who.items()} | {"school": team.name}
    squad = [
        {"id": who["captain"].id, "role": "주장", "line": s["captain_line"].format(**names)},
        {"id": who["ace"].id, "role": "에이스",
         "line": f"{who['ace'].name}, {who['ace'].grade}학년 투수입니다. 마운드는 맡겨 주세요."},
        {"id": who["rookie"].id, "role": "1학년",
         "line": f"{who['rookie'].name}입니다! 아직 아무것도 모르지만, 열심히 하겠습니다."},
    ]
    return {"origin": origin, "name": s["name"], "school": team.name, "region": team.region,
            "manager": w.manager,
            "appointment": [{"speaker": sp, "text": t.format(**names)} for sp, t in s["appointment"]],
            "principal_look": staff_look(f"principal:{origin}"),
            "squad": squad, "goal": goal_status(engine)}
