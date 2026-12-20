import json

import pytest

from hsb import saves
from hsb.bridge import Session, handle, state


def advance(s, n=1):
    return [handle(s, {"cmd": "advance"}) for _ in range(n)]


def test_save_and_load_round_trip(tmp_path):
    s = Session(str(tmp_path), seed=5)
    advance(s, 3)
    before = json.loads(json.dumps(state(s.engine)))   # state shares lists with the engine
    handle(s, {"cmd": "save", "slot": "1"})
    advance(s, 2)
    handle(s, {"cmd": "load", "slot": "1"})
    assert json.loads(json.dumps(state(s.engine))) == before
    slots = handle(s, {"cmd": "saves"})["slots"]
    assert slots["1"]["week"] == before["week"] and slots["1"]["school"] == before["school"]
    assert "auto" in slots                      # every advance writes the autosave


def test_reload_rerolls_the_future_but_ironman_does_not(tmp_path):
    def outcomes(ironman):
        s = Session(str(tmp_path), seed=9)
        saves.save_slot(tmp_path, "x", s.engine, {"ironman": ironman})
        runs = set()
        for _ in range(3):
            s.ironman = False                      # let the test reload the same point
            handle(s, {"cmd": "load", "slot": "x"})
            runs.add(json.dumps([r["games"] for r in advance(s, 4)]))
        return runs
    assert len(outcomes(ironman=False)) > 1
    assert len(outcomes(ironman=True)) == 1


def test_ironman_refuses_manual_save_and_other_slots(tmp_path):
    s = Session(str(tmp_path), seed=2)
    handle(s, {"cmd": "save", "slot": "1"})
    handle(s, {"cmd": "new", "ironman": True})
    with pytest.raises(saves.SaveError):
        handle(s, {"cmd": "save", "slot": "2"})
    with pytest.raises(saves.SaveError):
        handle(s, {"cmd": "load", "slot": "1"})


def test_corrupt_save_falls_back_to_backup(tmp_path):
    s = Session(str(tmp_path), seed=3)
    handle(s, {"cmd": "save", "slot": "1"})          # first save
    good = json.loads(json.dumps(state(s.engine)))
    advance(s)
    handle(s, {"cmd": "save", "slot": "1"})          # second save; first becomes .bak
    path = tmp_path / "1.hsbsave"
    path.write_bytes(path.read_bytes()[:200])        # simulate a crash mid-write
    handle(s, {"cmd": "load", "slot": "1"})
    assert json.loads(json.dumps(state(s.engine))) == good


def test_newer_save_version_is_refused(tmp_path, monkeypatch):
    s = Session(str(tmp_path), seed=4)
    monkeypatch.setattr(saves, "SAVE_VERSION", 99)
    handle(s, {"cmd": "save", "slot": "1"})
    monkeypatch.setattr(saves, "SAVE_VERSION", 1)
    with pytest.raises(saves.SaveError, match="새로운 버전"):
        handle(s, {"cmd": "load", "slot": "1"})


def test_bad_slot_names_are_refused(tmp_path):
    s = Session(str(tmp_path), seed=1)
    for bad in ("../x", "auto", ""):
        with pytest.raises(saves.SaveError):
            handle(s, {"cmd": "save", "slot": bad})


def test_saves_are_compressed_and_old_uncompressed_saves_still_load(tmp_path):
    import pickle
    s = Session(str(tmp_path), seed=4)
    advance(s, 2)
    handle(s, {"cmd": "save", "slot": "1"})
    raw = len(pickle.dumps(s.engine, protocol=pickle.HIGHEST_PROTOCOL))
    assert (tmp_path / "1.hsbsave").stat().st_size < raw / 2
    before = json.loads(json.dumps(state(s.engine)))
    header = json.dumps({"format": "hsb-save", "version": saves.SAVE_VERSION,
                         "meta": saves.describe(s.engine)})              # written before compression
    (tmp_path / "old.hsbsave").write_bytes(header.encode() + b"\n" + pickle.dumps(s.engine))
    engine, _ = saves.load_slot(tmp_path, "old")
    assert json.loads(json.dumps(state(engine))) == before


def test_v9_save_grows_bodies(tmp_path):
    from hsb.engine import Engine
    old = Engine.new(seed=4)
    saves.save_slot(str(tmp_path), "1", old, {})
    path = next(tmp_path.glob("1*"))
    head, _, body = path.read_bytes().partition(b"\n")
    path.write_bytes(head.replace(f'"version": {saves.SAVE_VERSION}'.encode(), b'"version": 9') + b"\n" + body)
    eng, _ = saves.load_slot(str(tmp_path), "1")
    before = {p.id: p for t in old.world.teams for p in t.roster}
    for p in (p for t in eng.world.teams for p in t.roster):
        b = before[p.id]
        assert p.height_cm == pytest.approx(b.height_cm + 4)
        assert 8.99 <= p.weight_kg - b.weight_kg <= 16.01


def test_v10_save_gets_sub_positions(tmp_path):
    from hsb.engine import Engine
    old = Engine.new(seed=4)
    saves.save_slot(str(tmp_path), "1", old, {})
    path = next(tmp_path.glob("1*"))
    head, _, body = path.read_bytes().partition(b"\n")
    path.write_bytes(head.replace(f'"version": {saves.SAVE_VERSION}'.encode(), b'"version": 10') + b"\n" + body)
    eng, _ = saves.load_slot(str(tmp_path), "1")
    fielders = [p for t in eng.world.teams for p in t.roster if not p.is_pitcher]
    assert any(p.sub_fielding for p in fielders)
    assert all(p.position not in p.sub_fielding for p in fielders)
