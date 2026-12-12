"""The fall transfer market (스토브리그: 전학·영입 면담).

Plugs into the engine as Hooks.transfers. Design: report "전학: 고교야구의
스토브리그" and "출전 기회와 전학 6개월 페널티".

The manager is on both sides of one system:

    keep      powerhouses approach the user's 1st/2nd-years; the manager can
              interview his own player (3 h), learn what he wants and who is
              calling, and make promises to keep him
    recruit   players at other schools who want out show up as rumors; the
              manager can watch one (2 h, ratings as ranges) and interview him
              with an offer (3 h)

Each player weighs "remaining years x chance to start x the school's
exposure" (see desire()). Nobody's wish is visible: the manager sees his own
players' wish as a range that narrows with interviews. Two weeks after the
first offer the player (and his parents) decide by comparing every school,
his own included, against his values. The six-month ban (rules.py) costs
more the later in the window he moves, so waiting has a price too.

Actions cost coach hours from the weekly budget shared with training and
scouting (engine.COACH_HOURS_PER_WEEK), in the weeks that also hold the
middle-school commits. Promises made here are the same obligations as
recruiting promises (scouting.Obligation).
"""
from __future__ import annotations

import random
import zlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from . import rules
from .calendar import CALENDAR, WEEKS_PER_YEAR
from .hooks import Event, move_player, transfer_ban_weeks
from .events import fill
from .player import Player
from .scouting import (COACHING_HOURS, MAX_PROMISES, PROMISES, VALUES_KO, Obligation,
                       _ai_style, _describe)

if TYPE_CHECKING:
    from .engine import Engine
    from .team import Team

WINDOW = [s.week for s in CALENDAR if s.event == "transfer_window"]

ACTION_HOURS = {"interview": 3.0, "watch": 2.0}
ACTION_KO = {"interview": "선수·학부모 면담", "watch": "연습 관찰"}
# Promises to keep one of our own ("dorm" only matters for a move).
RETAIN_PROMISES = {"starter": "내년 주전 보장", "coaching": PROMISES["coaching"],
                   "academics": PROMISES["academics"]}
DECIDE_AFTER = 2            # weeks from the first offer to the family's decision
WANT_OUT = 0.55             # desire from which a player tells people he wants to move
NOTABLE = 30.0              # overall from which a wish to move gets talked about
VALUES = list(VALUES_KO)


@dataclass
class Case:
    """One player in play during this window."""

    player_id: str
    from_team: str
    offers: dict[str, list[str]] = field(default_factory=dict)   # AI team id -> promises
    user_offer: list[str] | None = None    # the user's recruiting offer (None = none)
    decide_week: int | None = None
    market: bool = False                   # he wants out and people know it
    known: bool = False                    # the user has heard of him
    result: str | None = None              # team id he ended up at


class TransferMarket:
    """TransferMarket hook. One per save."""

    def __init__(self) -> None:
        self.year: int | None = None
        self.cases: dict[str, Case] = {}
        self.actions: list[dict[str, Any]] = []
        self.values: dict[str, str] = {}       # player id -> value (scouted kids keep theirs)
        self.home: dict[str, str] = {}         # player id -> home region
        self.interviews: dict[str, int] = {}   # player id -> user interviews this window
        self.looks: dict[str, float] = {}      # player id -> user watches this window
        self.retain: dict[str, list[str]] = {} # own player id -> promises made to keep him
        self.ai_used: dict[str, int] = {}      # AI team id -> approaches this window
        self.log: list[str] = []               # this window's news, for the screen
        self.announced: int | None = None      # year the opening news went out

    # ------------------------------------------------------------ what a player wants
    def value_of(self, p: Player) -> str:
        if p.id not in self.values:
            self.values[p.id] = VALUES[zlib.crc32(f"values:{p.id}".encode()) % len(VALUES)]
        return self.values[p.id]

    def home_of(self, engine: "Engine", p: Player) -> str:
        if p.id not in self.home:
            self.home[p.id] = engine.world.team(p.school_id).region
        return self.home[p.id]

    def desire(self, engine: "Engine", p: Player) -> float:
        """0-1: how much he wants to change schools this fall. Hidden from the UI."""
        if p.grade >= 3:
            return 0.0
        w = engine.world
        team = w.team(p.school_id)
        value = self.value_of(p)
        blocked = not would_start(p, team)
        good = min(1.5, p.overall() / 45)
        d = 0.12
        d += {"playing_time": 0.45, "prestige": 0.15, "coach_trust": 0.15,
              "hometown": 0.05, "academics": 0.05}[value] * blocked
        if value == "prestige":                       # a good player at a weak school
            d += 0.6 * max(0.0, 0.65 - team.reputation) * good
        if value == "coach_trust":
            d += 0.35 * (1 - p.morale / 100)
        if p.grade == 2:                              # next year is the draft year
            d += 0.12 * (1 - team.reputation) * good
        d += 0.3 * max(0.0, 50 - p.morale) / 50
        if team.is_user:
            if "starter" in self.retain.get(p.id, []):
                d -= 0.3
            d -= 0.02 * self.interviews.get(p.id, 0)
            ob = getattr(engine.hooks.scouting, "obligations", {}).get(p.id)
            if ob is not None:
                d += 0.3 * ob.broken
        if value in ("hometown", "academics"):
            d -= 0.1
        # this year's family situation (부모 전근, 형의 진로 ...)
        d += (zlib.crc32(f"{p.id}:{w.year}".encode()) % 1000) / 1000 * 0.24 - 0.12
        return max(0.0, min(1.0, d))

    def desire_range(self, engine: "Engine", p: Player) -> tuple[int, int]:
        """The manager's read of his own player's wish: wide, never wrong."""
        d = self.desire(engine, p)
        n = self.interviews.get(p.id, 0)
        width = max(0.12, 0.6 / (1 + 1.5 * n))
        noise = random.Random(zlib.crc32(f"{p.id}:{n}:{engine.world.year}".encode()))
        lo = d + noise.uniform(-width / 2, width / 2) - width / 2
        lo = max(0.0, min(1.0 - width, lo))     # slid inside 0-100: same width, still holds d
        return round(100 * lo), round(100 * (lo + width))

    def appeal(self, engine: "Engine", p: Player, team: "Team", promises: list[str],
               interviews: int, current: bool) -> float:
        """How well a school fits him (his current one included). Highest wins."""
        value = self.value_of(p)
        terms = {
            "prestige": team.reputation,
            "hometown": 1.0 if team.region == self.home_of(engine, p) else 0.6 if "dorm" in promises else 0.0,
            "playing_time": 1.0 if "starter" in promises or would_start(p, team) else 0.3,
            "coach_trust": min(1.0, 0.25 * interviews) + (0.5 if "coaching" in promises else 0.0),
            "academics": 1.0 if "academics" in promises else 0.2,
        }
        score = sum((3.0 if k == value else 0.5) * v for k, v in terms.items())
        score += 0.6 * team.reputation
        if current:                     # friends, family, the known coach
            score += 2.0 * (1 - self.desire(engine, p))
        else:
            score -= spring_weeks_lost(engine, team) / 10 * (1.5 if p.grade == 2 else 0.7)
        score += (zlib.crc32(f"{p.id}:{team.id}:{engine.world.year}".encode()) % 1000) / 1000 * 0.5
        return score

    # ------------------------------------------------------------ manager commands
    def plan(self, engine: "Engine", actions: list[dict[str, Any]]) -> float:
        """Validate this week's actions; return their total hours."""
        if actions and engine.world.week not in WINDOW:
            raise ValueError("전학 면담은 스토브리그 기간에만 할 수 있습니다")
        self._open_if_needed(engine)
        uid = engine.world.user_team_id
        seen = set()
        total = 0.0
        for a in actions:
            kind, pid = a.get("kind"), a.get("id")
            if kind not in ACTION_HOURS:
                raise ValueError(f"unknown transfer action {kind!r}")
            if (kind, pid) in seen:
                raise ValueError("same action twice")
            seen.add((kind, pid))
            p = engine.world.player(pid)
            mine = p.school_id == uid
            if p.grade >= 3:
                raise ValueError("3학년은 전학 대상이 아닙니다")
            if not mine and not self._visible(pid):
                raise ValueError("아직 소문을 듣지 못한 선수입니다")
            if kind == "watch" and mine:
                raise ValueError("우리 선수는 매일 봅니다")
            offer = a.get("offer") or []
            if len(offer) > MAX_PROMISES:
                raise ValueError(f"at most {MAX_PROMISES} promises")
            allowed = RETAIN_PROMISES if mine else tuple(PROMISES)
            for k in offer:
                if k not in allowed:
                    raise ValueError(f"unknown promise {k!r}")
            total += ACTION_HOURS[kind]
        return total

    def reserved_hours(self, engine: "Engine") -> float:
        return 0.0   # coaching promises live in scouting.obligations, counted there

    # ------------------------------------------------------------ the window
    def start_week(self, engine: "Engine") -> None:
        """Before the week's training: the window opens on the state the manager
        sees, whether or not he looked at the screen first."""
        self._open_if_needed(engine)

    def on_window_week(self, engine: "Engine", rng: random.Random) -> list[Event]:
        w = engine.world
        events: list[Event] = []
        self._open_if_needed(engine)
        if self.announced != w.year:
            self.announced = w.year
            events.append(self._opening(engine))
        events += self._run_actions(engine)
        self.actions = []
        events += self._ai_approaches(engine, rng)
        events += self._rumors(engine, rng)
        events += self._decide(engine, last=w.week == WINDOW[-1])
        for e in events:
            if e.team_id in (None, w.user_team_id):
                self.log.append(e.text)
        return events

    def _open_if_needed(self, engine: "Engine") -> bool:
        w = engine.world
        if self.year == w.year or w.week not in WINDOW:
            return False
        self.year = w.year
        self.cases, self.interviews, self.looks = {}, {}, {}
        self.ai_used, self.log = {}, []
        here = {p.id for t in w.teams for p in t.roster}     # graduates never come back: forget them
        self.values = {pid: v for pid, v in self.values.items() if pid in here}
        self.home = {pid: r for pid, r in self.home.items() if pid in here}
        for team in w.teams:
            for p in team.roster:
                self.home_of(engine, p)
                if team.is_user or p.grade >= 3:
                    continue
                if p.overall() >= NOTABLE and self.desire(engine, p) >= WANT_OUT:
                    self.cases[p.id] = Case(p.id, team.id, market=True,
                                            known=team.region == w.user_team.region)
        return True

    def _opening(self, engine: "Engine") -> Event:
        w = engine.world
        uneasy = sum(1 for p in w.user_team.roster if self.desire(engine, p) >= WANT_OUT)
        known = sum(1 for c in self.cases.values() if c.known)
        text = f"스토브리그 개막: {WINDOW[-1] - w.week + 1}주 동안 전학 시장이 열린다. 전학을 원하는 선수 소문 {known}건"
        if uneasy:
            text += ". 우리 팀에도 흔들리는 선수가 있다는 말이 돈다"
        return Event("transfer_open", text, w.user_team_id)

    def _visible(self, pid: str) -> bool:
        c = self.cases.get(pid)
        return c is not None and c.known and c.result is None

    def _case(self, p: Player) -> Case:
        if p.id not in self.cases:
            self.cases[p.id] = Case(p.id, p.school_id)
        return self.cases[p.id]

    def _run_actions(self, engine: "Engine") -> list[Event]:
        w = engine.world
        uid, week = w.user_team_id, w.week
        out = []
        for a in self.actions:
            p = w.player(a["id"])
            if a["kind"] == "watch":
                self.looks[p.id] = self.looks.get(p.id, 0.0) + 1.0
                continue
            self.interviews[p.id] = self.interviews.get(p.id, 0) + 1
            offer = list(a.get("offer") or [])
            c = self._case(p)
            value = VALUES_KO[self.value_of(p)]
            rivals = ", ".join(w.team(t).name for t in c.offers) or "없음"
            if p.school_id == uid:
                p.morale = min(100.0, p.morale + 2)
                if offer:
                    self._promise(engine, p, offer)
                out.append(Event("transfer_interview",
                                 f"[면담] {p.name}: {value}. 접촉한 학교: {rivals}", uid, p.id))
            else:
                c.user_offer = offer
                c.known = True
                if c.decide_week is None:
                    c.decide_week = min(week + DECIDE_AFTER, WINDOW[-1])
                out.append(Event("transfer_interview",
                                 f"[영입 면담] {w.team(p.school_id).name} {p.name}: {value}. "
                                 f"다른 제안: {rivals}. 결정까지 {c.decide_week - week}주", uid, p.id))
        return out

    def _promise(self, engine: "Engine", p: Player, promises: list[str]) -> None:
        """A promise to one of the user's players: binding at once."""
        team = engine.world.user_team
        have = self.retain.setdefault(p.id, [])
        for k in promises:
            if k not in have:
                have.append(k)
        obligations = getattr(engine.hooks.scouting, "obligations", None)
        if obligations is not None:
            ob = obligations.get(p.id)
            if ob is None:
                obligations[p.id] = Obligation(p.id, p.name, list(have))
            else:
                ob.promises = sorted(set(ob.promises) | set(have))
        if "starter" in have and p.id not in team.promised:
            team.promised = tuple(team.promised) + (p.id,)

    def _ai_approaches(self, engine: "Engine", rng: random.Random) -> list[Event]:
        """Powerhouses call players who would start for them, unhappy ones first."""
        w = engine.world
        out = []
        teams = sorted((t for t in w.teams if not t.is_user and t.reputation >= 0.4),
                       key=lambda t: -t.reputation)
        national = {t.id for t in teams[:4]}
        # Everyone worth a call this week, scored once (a country of ~3,800 players).
        young = [(o, p, p.overall()) for o in w.teams for p in o.roster if p.grade < 3]
        young = [(o, p, ov) for o, p, ov in young if ov >= 30]
        wish: dict[str, float] = {}
        for t in teams:
            budget = 2 + (t.reputation >= 0.55) + (t.reputation >= 0.75)
            if self.ai_used.get(t.id, 0) >= budget or rng.random() > 0.7:
                continue
            bar = start_bar(t)
            pool = []
            for o, p, ov in young:
                if o is t or (o.region != t.region and t.id not in national):
                    continue
                if not clears(p, bar):
                    continue
                c = self.cases.get(p.id)
                if c is not None and (c.result is not None or t.id in c.offers):
                    continue
                pool.append((p, ov))
            if not pool:
                continue
            for p, _ in pool:
                if p.id not in wish:
                    wish[p.id] = self.desire(engine, p)
            weights = [(ov / 45) ** 2 * (0.1 + wish[p.id]) ** 2 for p, ov in pool]
            pool = [p for p, _ in pool]
            p = rng.choices(pool, weights=weights)[0]
            self.ai_used[t.id] = self.ai_used.get(t.id, 0) + 1
            c = self._case(p)
            c.offers[t.id] = _ai_style(t)
            if c.decide_week is None:
                c.decide_week = min(w.week + DECIDE_AFTER, WINDOW[-1])
            if p.school_id == w.user_team_id:
                c.known = True
                left = c.decide_week - w.week
                when = f"{left}주 뒤 결정" if left else "이번 주 결정"
                out.append(Event("transfer_approach",
                                 fill(f"[접촉] {{rival}}가 {{player}}({p.grade}학년)에게 전학을 제안했다는 소문 ({when})",
                                      {"rival": t.name, "player": p.name}),
                                 w.user_team_id, p.id, {"from": t.id}))
        return out

    def _rumors(self, engine: "Engine", rng: random.Random) -> list[Event]:
        """This week's new names on the market, in one news line."""
        w = engine.world
        network = getattr(engine.hooks.scouting, "network", 1.0)
        heard = []
        for c in self.cases.values():
            if c.known or c.result is not None or c.from_team == w.user_team_id:
                continue
            if not c.market and not c.offers:
                continue
            if rng.random() >= 0.12 + 0.04 * network:
                continue
            c.known = True
            p = w.player(c.player_id)
            heard.append(f"{w.team(p.school_id).name} {p.grade}학년 {_describe(p)} {p.name}")
        if not heard:
            return []
        return [Event("transfer_rumor", "[전학 시장] 전학을 원한다는 소문: " + ", ".join(heard),
                      w.user_team_id, None, {"count": len(heard)})]

    def _decide(self, engine: "Engine", last: bool) -> list[Event]:
        w = engine.world
        uid = w.user_team_id
        out = []
        for c in list(self.cases.values()):
            if c.result is not None or c.decide_week is None:
                continue
            if c.decide_week > w.week and not last:
                continue
            p = w.player(c.player_id)
            here = w.team(p.school_id)
            n_user = self.interviews.get(p.id, 0)
            # His own coach knows him already (2); the user's talks this window add to that.
            options = [(here, self.retain.get(p.id, []) if here.is_user else [],
                        2 + n_user if here.is_user else 2, True)]
            options += [(w.team(t), pr, 2, False) for t, pr in c.offers.items()]
            if c.user_offer is not None and not here.is_user:
                options.append((w.user_team, c.user_offer, n_user, False))
            best = max(options, key=lambda o: self.appeal(engine, p, o[0], o[1], o[2], o[3]))
            to = best[0]
            c.result = to.id
            # The user hears about it if he was involved or had heard the rumor.
            involved = here.is_user or to.is_user or c.user_offer is not None or c.known
            if to is here:
                if here.is_user or c.user_offer is not None:
                    text = (f"{p.name}, 우리 학교에 남기로 했다" if here.is_user else
                            f"{p.name}, {here.name}에 남기로 했다")
                    out.append(Event("transfer_stay", text, uid, p.id))
                continue
            self._move(engine, p, to, best[1])
            ev = move_player(engine, p, to)
            if involved:
                ev.team_id = uid
            out.append(ev)
        if last:
            for c in self.cases.values():
                if c.result is None and c.known and c.from_team != uid:
                    c.result = c.from_team
        return out

    def _move(self, engine: "Engine", p: Player, to: "Team", promises: list[str]) -> None:
        """Bookkeeping before move_player: plans, promises, obligations."""
        w = engine.world
        src = w.team(p.school_id)
        src.promised = tuple(x for x in src.promised if x != p.id)
        obligations = getattr(engine.hooks.scouting, "obligations", None)
        if src.is_user:
            engine.user_plan.pop(p.id, None)
            engine.observation_hours.pop(p.id, None)
            getattr(engine, "auto_players", set()).discard(p.id)
            self.retain.pop(p.id, None)
            if obligations is not None:
                obligations.pop(p.id, None)
        if to.is_user and promises:
            self._promise(engine, p, promises)

    # ------------------------------------------------------------ UI data
    def view(self, engine: "Engine") -> dict[str, Any]:
        """Everything the stove-league screen shows, nothing the manager has not learned."""
        w = engine.world
        week, uid = w.week, w.user_team_id
        is_open = week in WINDOW
        if is_open:
            self._open_if_needed(engine)
        cur = self.year == w.year
        scouting = engine.hooks.scouting
        mine = []
        for p in w.user_team.roster:
            if p.grade >= 3:
                continue
            c = self.cases.get(p.id) if cur else None
            d: dict[str, Any] = {"id": p.id, "name": p.name, "grade": p.grade, "position": p.position,
                                 "is_pitcher": p.is_pitcher, "desc": _describe(p), "morale": round(p.morale),
                                 "desire": list(self.desire_range(engine, p)),
                                 "interviews": self.interviews.get(p.id, 0) if cur else 0,
                                 "retain": [RETAIN_PROMISES[k] for k in self.retain.get(p.id, [])]}
            if d["interviews"]:
                d["values"] = VALUES_KO[self.value_of(p)]
            if c is not None and c.offers and c.known:
                d["approaches"] = [w.team(t).name for t in c.offers] if d["interviews"] else ["소문만 들림"]
                d["decide_in"] = None if c.result else max(0, (c.decide_week or week) - week)
            mine.append(d)
        mine.sort(key=lambda d: (-len(d.get("approaches", [])), -d["desire"][1]))
        market = []
        for c in (self.cases.values() if cur else []):
            if not c.known or c.from_team == uid:
                continue
            p = w.player(c.player_id)
            n, looks = self.interviews.get(p.id, 0), self.looks.get(p.id, 0.0)
            d = {"id": p.id, "name": p.name, "grade": p.grade, "position": p.position,
                 "is_pitcher": p.is_pitcher, "desc": _describe(p), "school": w.team(c.from_team).name,
                 "region": w.team(c.from_team).region, "home": self.home_of(engine, p),
                 "looks": looks, "interviews": n,
                 "report": scouting.report(p, looks) if hasattr(scouting, "report") else {},
                 "offer": None if c.user_offer is None else [PROMISES[k] for k in c.user_offer],
                 "decide_in": None if c.decide_week is None or c.result else max(0, c.decide_week - week),
                 "result": None if c.result is None else w.team(c.result).name,
                 "joined_us": c.result == uid}
            if n:
                d["values"] = VALUES_KO[self.value_of(p)]
                d["rivals"] = [w.team(t).name for t in c.offers]
            market.append(d)
        market.sort(key=lambda d: (d["result"] is not None, d["decide_in"] is None, d["school"]))
        ban = transfer_ban_weeks(w.user_team)
        return {
            "open": is_open, "week": week, "first_week": WINDOW[0], "last_week": WINDOW[-1],
            "weeks_left": WINDOW[-1] - week + 1 if is_open else 0,
            "costs": ACTION_HOURS, "action_names": ACTION_KO, "max_promises": MAX_PROMISES,
            "promises_keep": RETAIN_PROMISES, "promises_recruit": PROMISES,
            "coaching_hours": COACHING_HOURS,
            "ban": {"weeks": ban, "roster": len(w.user_team.roster), "limit": rules.SMALL_ROSTER_EXCEPTION,
                    "lost_weeks": spring_weeks_lost(engine, w.user_team),
                    "until": resume_label(week, ban)},
            "actions": self.actions, "mine": mine, "market": market,
            "log": self.log[-12:] if cur else [],
        }


# ---------------------------------------------------------------- helpers
def would_start(p: Player, team: "Team") -> bool:
    """Would he start for this school next year? Only players who stay count
    (3rd-years graduate), so a hole left by graduation is an opening."""
    stay = [q for q in team.roster if q.grade < 3 and q is not p]
    if p.is_pitcher:
        better = sum(1 for q in stay if q.is_pitcher and q.pitching_rating() > p.pitching_rating())
        return better < 3                    # one of the top three arms
    return not any(q.position == p.position and q.hitting_rating() > p.hitting_rating() for q in stay)


def start_bar(team: "Team") -> dict[str, float]:
    """What it takes to start for this school next year: the third-best staying
    arm, and the best staying hitter at each position (would_start, precomputed)."""
    stay = [q for q in team.roster if q.grade < 3]
    arms = sorted((q.pitching_rating() for q in stay if q.is_pitcher), reverse=True)
    bar = {"P": arms[2] if len(arms) >= 3 else float("-inf")}
    for q in stay:
        if not q.is_pitcher:
            bar[q.position] = max(bar.get(q.position, float("-inf")), q.hitting_rating())
    return bar


def clears(p: Player, bar: dict[str, float]) -> bool:
    """would_start for a player from another school, against start_bar."""
    if p.is_pitcher:
        return p.pitching_rating() > bar["P"]
    return p.hitting_rating() > bar.get(p.position, float("-inf"))


def spring_weeks_lost(engine: "Engine", to_team: "Team") -> int:
    """Weeks of next season a transfer made this week would sit out."""
    ban = transfer_ban_weeks(to_team)
    until_season = WEEKS_PER_YEAR - engine.world.week   # next year's week 0 is preseason
    return max(0, ban - until_season)


def resume_label(week: int, ban: int) -> str:
    """When a transfer made this week may play again, as the calendar says it."""
    if ban == 0:
        return "바로 출전 가능"
    end = week + ban
    spec = CALENDAR[end % WEEKS_PER_YEAR]
    year = "내년 " if end >= WEEKS_PER_YEAR else ""
    return f"{year}{spec.month} ({spec.label})부터"
