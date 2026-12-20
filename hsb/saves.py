"""Save slots: Pro Spirits-style save points the player can save to and load from.

File layout (one file per slot, `<slot>.hsbsave`):
    line 1   JSON header: {"format": "hsb-save", "version": N, "meta": {...}}
    rest     pickled Engine (world + RNG state), zlib-compressed when the
             header says "compress": "zlib" (saves before that are raw pickle)

The header is plain JSON so the slot list can be shown without unpickling a
whole world. Writes are crash-safe: temp file + fsync, the previous save is
kept as `.bak`, then the temp file replaces the slot atomically.

Pickle ties a save to the engine's class layout. SAVE_VERSION must go up when
a change to the engine breaks old saves; add a step to MIGRATIONS if they can
be upgraded, otherwise load_slot refuses them with a clear error.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import pickle
import re
import zlib
from pathlib import Path
from typing import Callable

from .engine import Engine

SAVE_VERSION = 11
SUFFIX = ".hsbsave"


def _v1_map_scouting(engine: Engine) -> Engine:
    """v2 added map scouting: give a v1 save a fresh MapScouting (map and
    legends seeded from the world, as for a new save)."""
    from .hooks import LegendSeedSource
    from .scouting import MapScouting
    sc = MapScouting()
    engine.hooks.scouting = sc
    engine.hooks.recruits = [sc] + [r for r in engine.hooks.recruits if not isinstance(r, LegendSeedSource)]
    sc.setup(engine)
    return engine


def _v2_season_events(engine: Engine) -> Engine:
    """v3 added special events: a v2 save starts them fresh."""
    from .events import SeasonEvents
    engine.hooks.events = SeasonEvents()
    return engine


def _v3_transfer_market(engine: Engine) -> Engine:
    """v4 added the transfer market (스토브리그)."""
    from .transfers import TransferMarket
    engine.hooks.transfers = TransferMarket()
    return engine


def _v4_national_draft(engine: Engine) -> Engine:
    """v5 made the draft national (110 picks) with a college route."""
    engine.world.draft_board = []
    engine.world.college = []
    return engine


def _v5_career(engine: Engine) -> Engine:
    """v6 added the manager's career (contract, reviews, moving schools):
    the contract starts with the save's current school year."""
    from .career import Career
    engine.career = Career()
    engine.career.start(engine)
    return engine


def _v6_coaches_rivals(engine: Engine) -> Engine:
    """v7 added the head coach (hiring, budget, away games) and rivals that
    adapt to the user's team. The school's current coach is generated fresh."""
    from .coaches import CoachingStaff
    from .rivals import RivalAI
    engine.coaching = CoachingStaff()
    engine.coaching.start(engine)
    engine.hooks.opponent_ai = RivalAI()
    return engine


def _v7_ai_coaches(engine: Engine) -> Engine:
    """v8 gave every AI school a head coach (지도력, 용병술) drawn from its reputation."""
    from .team import draw_coach
    for t in engine.world.teams:
        t.coach_teaching, t.coach_sense = draw_coach(t.id, engine.world.year, t.reputation)
    return engine


def _v8_rng_legends(engine: Engine) -> Engine:
    """v9 replaced the hand-written legends with generated ones plus KBO homages:
    legends who have not enrolled yet are dropped, and the top-up in
    MapScouting adds the new ones from the next class on."""
    sc = engine.hooks.scouting
    if not hasattr(sc, "arrival") or not getattr(sc, "default_seeds", False):
        return engine
    last = max([p.enroll_year for p in sc.prospects] or [engine.world.year + 1])
    gone = {i for i, y in sc.arrival.items() if y > last}
    sc.seeds = [s for s in sc.seeds if s.legend_id not in gone]
    for i in gone:
        sc.arrival.pop(i, None)
        sc.legend_school.pop(i, None)
    return engine


def _v9_real_bodies(engine: Engine) -> Engine:
    """v10 made bodies like real HS players (+4 cm adult height, ~+9-16 kg) and
    re-centred the velocity and power caps on them: grow the old save's players
    the same way, so their caps stay where they were."""
    w = engine.world
    players = [p for t in w.teams for p in t.roster] + [p for ps in w.incoming.values() for p in ps]
    players += [pr.player for pr in getattr(engine.hooks.scouting, "prospects", [])]
    for p in players:
        p.con.height_final_cm += 4
        p.height_cm += 4
        p.weight_kg += 9 + 3.5 * (min(3, max(1, p.grade)) - 1)
    for g in w.graduates:
        g.constitution.height_final_cm += 4
    return engine


def _v10_sub_positions(engine: Engine) -> Engine:
    """v11 gave fielders 부포지션 with their own fielding ratings (Player.sub_fielding)."""
    from .player import roll_sub_positions
    w = engine.world
    players = [p for t in w.teams for p in t.roster] + [p for ps in w.incoming.values() for p in ps]
    players += [pr.player for pr in getattr(engine.hooks.scouting, "prospects", [])]
    for p in players:
        p.sub_fielding = {}
        roll_sub_positions(p)
    return engine


# version -> function upgrading the unpickled engine to version + 1
MIGRATIONS: dict[int, Callable[[Engine], Engine]] = {1: _v1_map_scouting, 2: _v2_season_events,
                                                     3: _v3_transfer_market, 4: _v4_national_draft,
                                                     5: _v5_career, 6: _v6_coaches_rivals, 7: _v7_ai_coaches,
                                                     8: _v8_rng_legends, 9: _v9_real_bodies, 10: _v10_sub_positions}

_SLOT_RE = re.compile(r"^[a-z0-9_-]{1,32}$")


class SaveError(Exception):
    """A save could not be written or read. The message is shown to the player."""


def _path(folder: str | os.PathLike, slot: str) -> Path:
    if not _SLOT_RE.match(slot):
        raise SaveError(f"잘못된 슬롯 이름: {slot!r}")
    return Path(folder) / f"{slot}{SUFFIX}"


def describe(engine: Engine, extra: dict | None = None) -> dict:
    """What the slot list shows for a save."""
    w, spec = engine.world, engine.spec
    return {"school": w.user_team.name, "year": w.year, "week": w.week, "month": spec.month,
            "label": spec.label, "seed": w.seed,
            "saved_at": _dt.datetime.now().isoformat(timespec="seconds"), **(extra or {})}


def save_slot(folder: str | os.PathLike, slot: str, engine: Engine, extra: dict | None = None) -> dict:
    path = _path(folder, slot)
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = describe(engine, extra)
    header = json.dumps({"format": "hsb-save", "version": SAVE_VERSION, "compress": "zlib",
                         "meta": meta}, ensure_ascii=False)
    tmp = path.with_suffix(SUFFIX + ".tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(header.encode("utf-8") + b"\n")
            f.write(zlib.compress(pickle.dumps(engine, protocol=pickle.HIGHEST_PROTOCOL), 6))
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            os.replace(path, path.with_suffix(SUFFIX + ".bak"))
        os.replace(tmp, path)
    except OSError as e:
        raise SaveError(f"저장하지 못했습니다: {e}") from e
    return meta


def _read_header(f) -> dict:
    head = json.loads(f.readline().decode("utf-8"))
    if head.get("format") != "hsb-save":
        raise ValueError("not a save file")
    return head


def load_slot(folder: str | os.PathLike, slot: str) -> tuple[Engine, dict]:
    path = _path(folder, slot)
    errors = []
    for p in (path, path.with_suffix(SUFFIX + ".bak")):   # .bak covers a crash mid-save
        if not p.exists():
            continue
        try:
            with open(p, "rb") as f:
                head = _read_header(f)
                v = int(head["version"])
                if v > SAVE_VERSION:
                    raise SaveError("더 새로운 버전의 게임에서 만든 저장입니다.")
                if head.get("compress") == "zlib":
                    engine = pickle.loads(zlib.decompress(f.read()))
                else:
                    engine = pickle.load(f)
            while v < SAVE_VERSION:
                if v not in MIGRATIONS:
                    raise SaveError(f"이전 버전(v{v}) 저장은 이 버전에서 불러올 수 없습니다.")
                engine = MIGRATIONS[v](engine)
                v += 1
            return engine, head["meta"]
        except SaveError:
            raise
        except Exception as e:   # truncated or corrupt: try the backup next
            errors.append(f"{p.name}: {type(e).__name__}")
    raise SaveError("불러올 저장이 없습니다." if not errors else "저장 파일이 손상되었습니다 (" + ", ".join(errors) + ")")


def list_slots(folder: str | os.PathLike) -> dict[str, dict]:
    """slot -> header meta, for every readable slot in the folder."""
    out = {}
    folder = Path(folder)
    if not folder.is_dir():
        return out
    for p in sorted(folder.glob(f"*{SUFFIX}")):
        try:
            with open(p, "rb") as f:
                head = _read_header(f)
            out[p.name[: -len(SUFFIX)]] = {**head["meta"], "version": head["version"]}
        except Exception:
            out[p.name[: -len(SUFFIX)]] = {"broken": True}
    return out
