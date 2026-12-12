"""Special events (특수 이벤트): crises that come out of the team's state.

Plugs into the engine as Hooks.events. Design (report "특수 이벤트 상세 설계"):
events grow from team state, not dice; every big event shows an omen (전조)
first, so the manager can head it off; a choice can come back weeks or years
later; at most one big event about every month, small things are news.

All wording and numbers are in data/events.json. This file holds:
    TRIGGERS  when each event can start (reads the team's state)
    EFFECTS   what an option does (the ops the JSON may use)
    SeasonEvents  the hook: state, the weekly step, the manager's choices

State kept here (only the user's school has events): team discipline (기강),
support of school / alumni / parents (지지도), and per player a character
(인성) and academic standing that are fixed from the player id.

A big event becomes a decision. The UI shows it and calls
Engine.choose_event(id, option); if the manager has not chosen by the next
week, the event's default option is taken.
"""
from __future__ import annotations

import json
import random
import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from .calendar import TOURNAMENTS
from .draft import DRAFT_SHARE, pro_value
from .hooks import Event, move_player

if TYPE_CHECKING:
    from .calendar import WeekSpec
    from .engine import Engine
    from .player import Player
    from .team import Team

DATA_PATH = Path(__file__).with_name("data") / "events.json"


def load_data(path: str | Path = DATA_PATH) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- text
_JOSA = {"이": ("이", "가"), "가": ("이", "가"), "은": ("은", "는"), "는": ("은", "는"),
         "을": ("을", "를"), "를": ("을", "를"), "과": ("과", "와"), "와": ("과", "와")}
_SLOT = re.compile(r"\{(\w+)\}(이|가|은|는|을|를|과|와)?")


def _batchim(word: str) -> bool:
    c = word[-1] if word else ""
    return "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 != 0


def fill(template: str, names: dict[str, str]) -> str:
    """Put names into a template and fix the particle after each one:
    "{player}가" gives "김민준이" or "박지호가"."""
    def repl(m: re.Match) -> str:
        name = names.get(m.group(1), m.group(0))
        josa = m.group(2)
        if not josa:
            return name
        with_b, without = _JOSA[josa]
        return name + (with_b if _batchim(name) else without)
    return _SLOT.sub(repl, template)


def _trait(pid: str, salt: str) -> float:
    """0-100, fixed for a player (the same in every reload)."""
    return zlib.crc32(f"{salt}:{pid}".encode()) % 10_000 / 100


def character(p: "Player") -> float:
    """인성. Low character in a senior is what bullying grows from."""
    return _trait(p.id, "character")


# ---------------------------------------------------------------- triggers
# trigger(engine, state, params, actors) -> actors or None.
# actors=None: may the event start now, and with whom? Otherwise: does it still
# hold for these actors (checked again when the omen's lead time is up)?
Actors = dict[str, str]
Trigger = Callable[["Engine", "SeasonEvents", dict, "Actors | None"], "Actors | None"]


def _roster(engine: "Engine") -> dict[str, "Player"]:
    return {p.id: p for p in engine.world.user_team.roster}


def _has(engine: "Engine", actors: Actors, *roles: str) -> bool:
    ids = _roster(engine)
    return all(actors.get(r) in ids for r in roles)


def _academics(engine, st, prm, actors):
    roster = _roster(engine)
    if actors is not None:
        p = roster.get(actors["player"])
        return actors if p and st.academics(p) < prm["threshold"] else None
    if engine.world.week not in prm["warn_weeks"]:
        return None
    regulars = sorted(roster.values(), key=lambda p: -p.overall())[:12]
    low = [p for p in regulars if st.academics(p) < prm["threshold"]]
    return {"player": min(low, key=st.academics).id} if low else None


def _overuse(engine, st, prm, actors):
    roster = _roster(engine)
    if actors is not None:
        p = roster.get(actors["player"])
        ok = p and not p.injured and (p.fatigue >= prm["fatigue"] - 15 or p.arm_health < prm["arm_health"] + 5)
        return actors if ok else None
    at_risk = {r.actors.get("player") for r in st.risks}
    tired = [p for p in roster.values() if p.is_pitcher and not p.injured and p.id not in at_risk
             and (p.fatigue >= prm["fatigue"] or p.arm_health < prm["arm_health"])]
    return {"player": min(tired, key=lambda p: p.arm_health - p.fatigue).id} if tired else None


def _bullying(engine, st, prm, actors):
    if not st.options.get("bullying", True):
        return None
    if actors is not None:
        ok = _has(engine, actors, "senior", "junior") and st.discipline < prm["still_discipline"]
        return actors if ok else None
    if st.discipline >= prm["discipline"]:
        return None
    roster = _roster(engine).values()
    before = {e["actors"].get("senior") for e in st.log if e["event"] == "bullying"}
    seniors = [p for p in roster if p.grade >= 2 and character(p) < prm["character"] and p.id not in before]
    juniors = [p for p in roster if p.grade == 1]
    if not seniors or not juniors:
        return None
    return {"senior": min(seniors, key=character).id,
            "junior": min(juniors, key=lambda p: (p.morale, p.id)).id}


def _team_discipline(engine, st, prm, actors):
    if st.banned(engine, engine.world.user_team):
        return None
    if actors is not None:
        return actors if st.discipline < prm["discipline"] + 5 else None
    if engine.spec.phase not in ("league", "tournament") or st.discipline >= prm["discipline"]:
        return None
    return {}


def _slush_fund(engine, st, prm, actors):
    if actors is not None:
        return actors
    lo, hi = prm["weeks"]
    team = engine.world.user_team
    if not lo <= engine.world.week <= hi or team.reputation < prm["min_reputation"]:
        return None
    return {}


def _donor(engine, st, prm, actors):
    if actors is not None:
        return actors
    w = engine.world
    best = max((h["rounds"].get(w.user_team_id, 0) for h in w.history if h["year"] == w.year), default=0)
    return {} if best >= prm["min_round"] else None


def _poach(engine, st, prm, actors):
    w = engine.world
    team = w.user_team
    if actors is not None:
        return actors if _has(engine, actors, "player") else None
    if engine.spec.phase != "stove":
        return None
    young = [p for p in team.roster if p.grade < 3 and p.id not in team.promised]
    rivals = [t for t in w.teams if not t.is_user and t.reputation > team.reputation + prm["reputation_gap"]]
    if not young or not rivals:
        return None
    star = max(young, key=lambda p: p.overall())
    return {"player": star.id, "rival": max(rivals, key=lambda t: t.reputation).id}


def _overseas(engine, st, prm, actors):
    if actors is not None:
        return actors if _has(engine, actors, "player") else None
    lo, hi = prm["weeks"]
    if not lo <= engine.world.week <= hi:
        return None
    stars = [p for p in _roster(engine).values() if p.grade == 3 and p.id not in st.skip_draft
             and ((p.is_pitcher and p.velocity >= prm["velocity"]) or p.overall() >= prm["overall"])]
    return {"player": max(stars, key=lambda p: p.overall()).id} if stars else None


def _career(engine, st, prm, actors):
    if actors is not None:
        return actors if _has(engine, actors, "player") else None
    lo, hi = prm["weeks"]
    if not lo <= engine.world.week <= hi:
        return None
    seniors = [p for t in engine.world.teams for p in t.roster if p.grade == 3]
    slots = max(1, round(len(seniors) * DRAFT_SHARE))
    ranked = sorted(seniors, key=lambda p: -pro_value(p))
    rank = {p.id: i + 1 for i, p in enumerate(ranked)}
    near = [p for p in _roster(engine).values() if p.grade == 3 and p.id not in st.skip_draft
            and prm["low"] <= rank[p.id] / slots <= prm["high"]]
    return {"player": min(near, key=lambda p: abs(rank[p.id] / slots - 1)).id} if near else None


TRIGGERS: dict[str, Trigger] = {
    "academics": _academics, "overuse": _overuse, "bullying": _bullying,
    "team_discipline": _team_discipline, "slush_fund": _slush_fund, "donor": _donor,
    "poach": _poach, "overseas": _overseas, "career": _career,
}


def _pick_weak_regular(engine: "Engine") -> Actors | None:
    hitters = [p for p in engine.world.user_team.roster if not p.is_pitcher and p.grade >= 2]
    return {"player": min(hitters, key=lambda p: p.hitting_rating()).id} if hitters else None


PICKS = {"weak_regular": _pick_weak_regular}


# ---------------------------------------------------------------- state
@dataclass
class Pending:
    """A decision waiting for the manager."""

    id: str
    event: str
    actors: Actors
    week: int                          # absolute week it came up
    text: str = ""


@dataclass
class Risk:
    """A choice that may come back: each week `chance` of firing `then`, until `until`.
    at_draft: extra chance it comes out when the player is drafted."""

    then: str
    actors: Actors
    chance: float
    until: int
    at_draft: float = 0.0


@dataclass
class Watch:
    """Effects to apply if the player is not drafted (if_undrafted)."""

    actors: Actors
    text: str
    effects: list[dict]


class SeasonEvents:
    """The special-events hook. Options: bullying=False turns the bullying event off."""

    def __init__(self, data: dict[str, Any] | None = None, bullying: bool = True):
        self._custom = data
        self._data = data or load_data()
        s = self.settings
        self.options: dict[str, bool] = {"bullying": bullying}
        self.discipline: float = s["start_discipline"]
        self.support: dict[str, float] = dict(s["start_support"])
        self.omens: dict[str, tuple[int, Actors]] = {}        # event -> (abs week due, actors)
        self.queue: list[tuple[int, str, Actors]] = []        # scheduled follow-ups
        self.pending: dict[str, Pending] = {}
        self.risks: list[Risk] = []
        self.boosts: dict[str, tuple[float, int]] = {}        # source -> (training mult, until)
        self.programs: dict[str, tuple[float, int]] = {}      # player -> (training mult, until)
        self.academic_bonus: dict[str, float] = {}
        self.bans: dict[str, int] = {}                        # team id -> abs week the ban ends
        self.skip_draft: dict[str, str] = {}                  # player -> "overseas" / "college"
        self.draft_adjust: dict[str, float] = {}              # player -> pro value change
        self.draft_blocked: set[str] = set()
        self.watch: dict[str, Watch] = {}
        self.fired: dict[tuple[int, str], int] = {}           # (year, event) -> times
        self.last_big = -999
        self.last_variant: dict[str, int] = {}
        self.dismissed = False
        self.log: list[dict[str, Any]] = []                   # (week, event, choice) history
        self._n = 0

    # Saves keep the state, not the text: a new events.json applies to old saves.
    def __getstate__(self) -> dict:
        d = dict(self.__dict__)
        if d["_custom"] is None:
            d.pop("_data")
        return d

    def __setstate__(self, d: dict) -> None:
        self.__dict__.update(d)
        if "_data" not in d:
            self._data = load_data()

    @property
    def settings(self) -> dict:
        return self._data["settings"]

    @property
    def events(self) -> dict[str, dict]:
        return self._data["events"]

    def set_options(self, **opts: bool) -> None:
        for k, v in opts.items():
            if k not in self.options:
                raise ValueError(f"unknown event option {k!r}")
            self.options[k] = bool(v)
        if not self.options["bullying"]:     # off means off, including what was on the way
            self.omens.pop("bullying", None)

    def academics(self, p: "Player") -> float:
        return _trait(p.id, "academics") + self.academic_bonus.get(p.id, 0.0)

    # ------------------------------------------------------------ engine calls
    def start_week(self, engine: "Engine") -> list[Event]:
        """Decisions left open take their default option."""
        out: list[Event] = []
        for uid in list(self.pending):
            pend = self.pending[uid]
            ev = self.events[pend.event]
            out += self.choose(engine, uid, ev["default"], defaulted=True)
        return out

    def on_week(self, engine: "Engine", spec: "WeekSpec", rng: random.Random) -> list[Event]:
        if self.dismissed:
            return []
        now = engine.world.abs_week
        out: list[Event] = []
        self._drift(engine, rng)

        for r in list(self.risks):                     # choices coming back
            pid = _main(r.actors)
            if now >= r.until or (pid and pid not in _roster(engine)):
                self.risks.remove(r)
            elif rng.random() < r.chance:
                self.risks.remove(r)
                out += self.fire(engine, r.then, r.actors, rng)
        for item in sorted(self.queue):                # scheduled follow-ups
            due, name, actors = item
            if due <= now:
                self.queue.remove(item)
                out += self.fire(engine, name, actors, rng)

        for name, (due, actors) in list(self.omens.items()):   # omen -> event
            if due > now or now - self.last_big < self.settings["big_event_gap_weeks"]:
                continue
            del self.omens[name]
            ev = self.events[name]
            still = TRIGGERS[ev["trigger"]](engine, self, ev.get("params", {}), actors)
            if still is not None:
                out += self.fire(engine, name, still, rng)
                break                                   # one big event a week at most

        out += self._new_omen(engine, rng)
        return out + self._check_support(engine, rng)

    def training_factor(self, engine: "Engine", p: "Player") -> float:
        now = engine.world.abs_week
        f = 1.0
        for mult, until in self.boosts.values():
            if now < until:
                f *= mult
        mult, until = self.programs.get(p.id, (1.0, 0))
        return f * (mult if now < until else 1.0)

    def banned(self, engine: "Engine", team: "Team") -> bool:
        return self.bans.get(team.id, 0) > engine.world.abs_week

    def draft_pool(self, engine: "Engine", seniors: list["Player"]) -> list["Player"]:
        return [p for p in seniors if p.id not in self.skip_draft and p.id not in self.draft_blocked]

    def after_draft(self, engine: "Engine", picks: dict[str, tuple[int, int]]) -> list[Event]:
        """Called with the picks before they are final: exposure at the draft can
        still take a pick away."""
        out: list[Event] = []
        rng = engine.rng
        for r in list(self.risks):
            if r.at_draft and _main(r.actors) in picks and rng.random() < r.at_draft:
                self.risks.remove(r)
                out += self.fire(engine, r.then, r.actors, rng)
        for pid in list(picks):
            if pid in self.draft_blocked:
                del picks[pid]
        for pid, wt in list(self.watch.items()):
            del self.watch[pid]
            if pid not in picks:
                out += self._news(engine, "undrafted", fill(wt.text, self._names(engine, wt.actors)), wt.actors)
                out += self.apply(engine, wt.effects, wt.actors, rng)
        return out

    # ------------------------------------------------------------ the manager's choice
    def choose(self, engine: "Engine", uid: str, key: str, defaulted: bool = False) -> list[Event]:
        if uid not in self.pending:
            raise KeyError(f"no open decision {uid!r}")
        pend = self.pending[uid]
        ev = self.events[pend.event]
        opt = next((o for o in ev["options"] if o["key"] == key), None)
        if opt is None:
            raise ValueError(f"{pend.event} has no option {key!r}")
        del self.pending[uid]
        names = self._names(engine, pend.actors)
        self.log.append({"week": engine.world.abs_week, "event": pend.event, "choice": key,
                         "actors": dict(pend.actors), "defaulted": defaulted})
        text = fill(opt["result"], names)
        if defaulted:
            text = f"(결정을 미뤄 '{fill(opt['label'], names)}'(으)로 처리) " + text
        out = self._news(engine, "event_result", text, pend.actors, {"event": pend.event, "choice": key,
                                                                      "defaulted": defaulted})
        out += self.apply(engine, opt.get("effects", []), pend.actors, engine.rng)
        return out + self._check_support(engine, engine.rng)

    def view(self, engine: "Engine") -> dict[str, Any]:
        """What the club screen shows: state, open decisions, options."""
        now = engine.world.abs_week
        return {
            "discipline": round(self.discipline), "support": {k: round(v) for k, v in self.support.items()},
            "options": dict(self.options), "dismissed": self.dismissed,
            "ban_weeks_left": max(0, self.bans.get(engine.world.user_team_id, 0) - now),
            "decisions": [self._decision_data(engine, p) for p in self.pending.values()],
        }

    # ------------------------------------------------------------ inner workings
    def fire(self, engine: "Engine", name: str, actors: Actors, rng: random.Random) -> list[Event]:
        ev = self.events[name]
        if ev.get("pick") and not actors:
            actors = PICKS[ev["pick"]](engine)
            if actors is None:
                return []
        year = engine.world.year
        self.fired[(year, name)] = self.fired.get((year, name), 0) + 1
        names = self._names(engine, actors)
        text = fill(self._variant(name, ev["text"], rng), names)
        if "options" not in ev:                         # news with effects
            out = self._news(engine, name, text, actors, {"event": name, "title": ev["title"]})
            return out + self.apply(engine, ev.get("effects", []), actors, rng)
        self.last_big = engine.world.abs_week
        self._n += 1
        pend = Pending(f"ev{self._n}", name, actors, engine.world.abs_week, text)
        self.pending[pend.id] = pend
        return [Event("decision", text, engine.world.user_team_id, _main(actors),
                      self._decision_data(engine, pend))]

    def apply(self, engine: "Engine", effects: list[dict], actors: Actors, rng: random.Random) -> list[Event]:
        out: list[Event] = []
        for e in effects:
            out += EFFECTS[e["op"]](self, engine, e, actors, rng) or []
        return out

    def _new_omen(self, engine: "Engine", rng: random.Random) -> list[Event]:
        busy = {p.event for p in self.pending.values()} | set(self.omens)
        for name, ev in self.events.items():
            trig = ev.get("trigger")
            if trig is None or name in busy:
                continue
            if ev.get("toggle") and not self.options.get(ev["toggle"], True):
                continue
            if self.fired.get((engine.world.year, name), 0) >= ev.get("per_year", 99):
                continue
            actors = TRIGGERS[trig](engine, self, ev.get("params", {}), None)
            if actors is None:
                continue
            lo, hi = ev["lead_weeks"]
            self.omens[name] = (engine.world.abs_week + rng.randint(lo, hi), actors)
            text = fill(self._variant(name + ":omen", ev["omen"], rng), self._names(engine, actors))
            return self._news(engine, "omen", text, actors, {"event": name})
        return []

    def _drift(self, engine: "Engine", rng: random.Random) -> None:
        """Discipline follows how hard the team is driven, who leads it and how it
        is doing: hard training, a couple of low-character seniors and losing
        pull it down."""
        team = engine.world.user_team
        if not team.roster:
            return
        hard = sum(engine._assignment(team, p).intensity == "hard" for p in team.roster) / len(team.roster)
        chars = sorted(character(p) for p in team.roster if p.grade >= 2) or [50.0]
        worst = sum(chars[:2]) / len(chars[:2])
        recs = [t.records[team.id] for t in (engine.world.standings.get(lg, {}).get(team.region)
                                              for lg in ("league1", "league2")) if t and team.id in t.records]
        played = sum(r.w + r.l + r.t for r in recs)
        losing = played >= 3 and sum(r.w + 0.5 * r.t for r in recs) / played < 0.4
        target = 72 - 30 * hard - 1.2 * max(0.0, 30 - worst) - 10 * losing
        self.discipline = max(0.0, min(100.0, self.discipline + 0.15 * (target - self.discipline)
                                       + rng.gauss(0, 1.5)))
        for k, v in self.support.items():                 # people forget, slowly
            self.support[k] = v + 0.02 * (50 - v)

    def _check_support(self, engine: "Engine", rng: random.Random) -> list[Event]:
        low = min(self.support, key=self.support.get)
        if not self.dismissed and self.support[low] <= self.settings["dismissal_support"]:
            group = {"school": "학교", "alumni": "동문회", "parents": "학부모회"}[low]
            return _dismiss(self, engine, {"reason": f"{group} 지지 상실"}, {}, rng)
        return []

    def _variant(self, key: str, variants: list[str], rng: random.Random) -> str:
        """A different wording from last time, so repeats do not read the same."""
        last = self.last_variant.get(key)
        choices = [i for i in range(len(variants)) if i != last] or [0]
        i = rng.choice(choices)
        self.last_variant[key] = i
        return variants[i]

    def _names(self, engine: "Engine", actors: Actors) -> dict[str, str]:
        w = engine.world
        names = {"school": w.user_team.name}
        for role, ident in actors.items():
            try:
                names[role] = w.player(ident).name
            except KeyError:
                try:
                    names[role] = w.team(ident).name
                except KeyError:
                    names[role] = str(ident)
        return names

    def _news(self, engine: "Engine", kind: str, text: str, actors: Actors,
              data: dict | None = None) -> list[Event]:
        return [Event(kind, text, engine.world.user_team_id, _main(actors), data or {})]

    def _decision_data(self, engine: "Engine", pend: Pending) -> dict[str, Any]:
        ev = self.events[pend.event]
        names = self._names(engine, pend.actors)
        return {"id": pend.id, "event": pend.event, "title": ev["title"],
                "text": pend.text, "default": ev["default"], "actors": dict(pend.actors),
                "options": [{"key": o["key"], "label": fill(o["label"], names), "hint": fill(o.get("hint", ""), names)}
                            for o in ev["options"]]}


def _main(actors: Actors) -> str | None:
    for role in ("player", "senior", "junior"):
        if role in actors:
            return actors[role]
    return None


# ---------------------------------------------------------------- effects
# effect(state, engine, params, actors, rng) -> news events (or None)
def _player(engine: "Engine", actors: Actors, e: dict) -> "Player | None":
    pid = actors.get(e["who"])
    return _roster(engine).get(pid) if pid else None


def _discipline(st, engine, e, actors, rng):
    st.discipline = max(0.0, min(100.0, st.discipline + e["value"]))


def _support(st, engine, e, actors, rng):
    st.support[e["group"]] = max(0.0, min(100.0, st.support[e["group"]] + e["value"]))


def _morale(st, engine, e, actors, rng):
    p = _player(engine, actors, e)
    if p:
        p.morale = max(0.0, min(100.0, p.morale + e["value"]))


def _suspend(st, engine, e, actors, rng):
    p = _player(engine, actors, e)
    if p:
        p.suspended_weeks = max(p.suspended_weeks, e["weeks"])


def _rest(st, engine, e, actors, rng):
    p = _player(engine, actors, e)
    if p:
        p.suspended_weeks = max(p.suspended_weeks, e["weeks"])
        p.fatigue = max(0.0, p.fatigue - 30)
        p.arm_health = min(100.0, p.arm_health + 10)


def _injure(st, engine, e, actors, rng):
    p = _player(engine, actors, e)
    if p:
        p.injury_weeks = max(p.injury_weeks, rng.randint(*e["weeks"]))
        p.velo_cap_loss += rng.uniform(*e.get("velo_loss", (0, 0)))


def _risk(st, engine, e, actors, rng):
    now = engine.world.abs_week
    st.risks.append(Risk(e["then"], dict(actors), e["chance"], now + e["weeks"], e.get("at_draft", 0.0)))


def _schedule(st, engine, e, actors, rng):
    st.queue.append((engine.world.abs_week + rng.randint(*e["weeks"]), e["event"], {}))


def _program(st, engine, e, actors, rng):
    st.programs[actors[e["who"]]] = (e["mult"], engine.world.abs_week + e["weeks"])


def _academics_up(st, engine, e, actors, rng):
    pid = actors[e["who"]]
    st.academic_bonus[pid] = st.academic_bonus.get(pid, 0.0) + e["value"]


def _train_boost(st, engine, e, actors, rng):
    st.boosts[e["source"]] = (e["mult"], engine.world.abs_week + e["weeks"])


def _end_boost(st, engine, e, actors, rng):
    st.boosts.pop(e["source"], None)


def _ban_nationals(st, engine, e, actors, rng):
    uid = engine.world.user_team_id
    st.bans[uid] = max(st.bans.get(uid, 0), engine.world.abs_week + e["weeks"])


def _promise(st, engine, e, actors, rng):
    team = engine.world.user_team
    pid = actors[e["who"]]
    if pid not in team.promised:
        team.promised = tuple(team.promised) + (pid,)


def _transfer(st, engine, e, actors, rng):
    p = _player(engine, actors, e)
    if p is None:
        return None
    if rng.random() < e["chance"]:
        return [move_player(engine, p, engine.world.team(actors[e["to"]]))]
    return st._news(engine, "event_result", fill(e["stay"], st._names(engine, actors)), actors)


def _skip_draft(st, engine, e, actors, rng):
    st.skip_draft[actors[e["who"]]] = e["why"]


def _draft_penalty(st, engine, e, actors, rng):
    pid = actors[e["who"]]
    st.draft_adjust[pid] = st.draft_adjust.get(pid, 0.0) - e["value"]


def _draft_block(st, engine, e, actors, rng):
    pid = actors[e["who"]]
    st.draft_blocked.add(pid)
    if engine.world.draft_results.pop(pid, None) is not None:
        name = st._names(engine, actors)[e["who"]]
        return st._news(engine, "draft_withdrawn", f"{name} 신인 드래프트 지명 철회", actors)
    return None


def _if_undrafted(st, engine, e, actors, rng):
    st.watch[actors[e["who"]]] = Watch(dict(actors), e["text"], e["effects"])


def _dismiss(st, engine, e, actors, rng):
    if st.dismissed:
        return None
    st.dismissed = True
    st.pending.clear()
    ev = st.events["dismissal"]
    text = fill(st._variant("dismissal", ev["text"], rng), {**st._names(engine, actors), "reason": e["reason"]})
    return st._news(engine, "dismissal", text, actors, {"event": "dismissal", "reason": e["reason"]})


EFFECTS: dict[str, Callable] = {
    "discipline": _discipline, "support": _support, "morale": _morale, "suspend": _suspend,
    "rest": _rest, "injure": _injure, "risk": _risk, "schedule": _schedule, "program": _program,
    "academics": _academics_up, "train_boost": _train_boost, "end_boost": _end_boost,
    "ban_nationals": _ban_nationals, "promise": _promise, "transfer": _transfer,
    "skip_draft": _skip_draft, "draft_penalty": _draft_penalty, "draft_block": _draft_block,
    "if_undrafted": _if_undrafted, "dismiss": _dismiss,
}
