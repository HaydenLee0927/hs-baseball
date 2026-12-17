"""How a new game starts: meet the principal, make the manager, name the school.

    Every game starts the same way: the manager takes over one low-ranked
    school. In the first meeting with the principal the player gives the
    manager's name, background (+1 to one stat) and points spread over three
    stats, names the school and picks the ironman setting. Each stat does
    something in the engine:
           coaching  지도력        the user team's training efficiency
           scouting  스카우트 안목  starting scouting eye (narrower ranges)
           network   인맥          starting scouting network (rumours come sooner)

The meeting, the appointment lines and the first goal are plain data in
STATS / BACKGROUNDS / START; the client only draws what `manager_options()`,
`meeting()` and `intro()` return.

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
    "network": {"name": "인맥", "desc": "소문을 빨리 듣는다"},
}
STAT_MIN, STAT_MAX, FREE_POINTS = 1, 5, 5

BACKGROUNDS = {
    "pro": {"name": "전직 프로 선수", "line": "프로에서 7년. 몸으로 배운 야구를 가르친다.", "bonus": "coaching"},
    "scout": {"name": "스카우트 출신", "line": "전국 중학교 운동장은 거의 다 가 봤다.", "bonus": "scouting"},
    "ob": {"name": "모교 코치 출신", "line": "휴대폰에 야구부 선후배 연락처가 가득하다.", "bonus": "network"},
}

START = {
    "name": "하위권 학교",
    "contract_years": 3,        # 계약 기간 (career.py)
    "rep_rank": 0.92,           # which school of the world is yours (0 strongest, 1 weakest)
    "roster_quality": 0.15,     # who is on the team
    "reputation": 0.12,         # what the name pulls in at recruiting
    "goal": {"kind": "wins", "target": 2, "text": "전반기 주말리그 2승"},
    # First meeting, before the manager is made. {school} = the school's default name.
    "meeting": [
        ["교장", "어서 오세요. 새로 부임하시는 감독님이시군요."],
        ["교장", "솔직히 말씀드리면, 우리 야구부는 이 지역 리그에서 하위권입니다."],
        ["교장", "그래도 아이들은 야구를 좋아해요. 감독님께 몇 가지만 여쭙겠습니다."],
    ],
    # After the questions, with the real roster's names filled in.
    "appointment": [
        ["교장", "좋습니다. 그럼 {school}의 야구부를 부탁드립니다."],
        ["", "낡은 운동장 너머로, 야구부 아이들이 기다리고 있었다."],
    ],
    "captain_line": "주장 {captain}입니다. 저희, 올해는 제대로 한번 해보고 싶습니다.",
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


# ---------------------------------------------------------------- new game
def meeting() -> dict:
    """The principal's opening lines, and the default school name offered for the form."""
    return {"principal_look": staff_look("principal"),
            "lines": [{"speaker": sp, "text": t.format(school="우리 학교")} for sp, t in START["meeting"]]}


def default_school_name(seed: int) -> str:
    """The school the manager would take over in this world, by its own name."""
    world, tid = _build(seed)
    return world.team(tid).name


def _build(seed: int) -> tuple[World, str]:
    """The world with its low-ranked school reshaped, and that school's id."""
    world = create_world(seed=seed)
    ai = sorted((t for t in world.teams if not t.is_user), key=lambda t: -t.reputation)
    team = ai[round(START["rep_rank"] * (len(ai) - 1))]
    _reshape(team, START, random.Random(f"origin:{seed}"))
    return world, team.id


def new_engine(seed: int, manager: dict, school_name: str | None = None) -> Engine:
    """The manager takes over the low-ranked school, under the name the player gave."""
    world, tid = _build(seed)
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
    world.origin, world.manager = "start", manager
    world.coach_bonus = 0.9 + 0.05 * manager["stats"]["coaching"]      # 0.95 ... 1.15
    engine = Engine(world)
    engine.career.contract_years = START["contract_years"]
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
    if getattr(engine.world, "origin", None) != "start":     # plain world, or a save from before
        return None
    g, w = START["goal"], engine.world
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
    s = START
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
    return {"name": s["name"], "school": team.name, "region": team.region,
            "manager": w.manager,
            "appointment": [{"speaker": sp, "text": t.format(**names)} for sp, t in s["appointment"]],
            "principal_look": staff_look("principal"),
            "squad": squad, "goal": goal_status(engine)}
