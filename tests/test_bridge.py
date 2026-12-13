import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_bridge_round_trip():
    cmds = [{"cmd": "state"}, {"cmd": "advance"}, {"cmd": "nope"}, {"cmd": "quit"}]
    proc = subprocess.run([sys.executable, "-m", "hsb.bridge", "--seed", "7"], cwd=ROOT,
                          input="".join(json.dumps(c) + "\n" for c in cmds),
                          capture_output=True, text=True, timeout=60)
    replies = [json.loads(l) for l in proc.stdout.splitlines()]
    assert len(replies) == 3
    first, adv, bad = replies
    pid = first["roster"][0]["id"]
    assert first["ok"] and first["week"] == 0 and first["roster"]
    assert adv["ok"] and adv["state"]["week"] == 1
    assert not bad["ok"] and "unknown command" in bad["error"]
    assert pid


def test_bridge_speaks_utf8_under_korean_windows_locale():
    env = {**os.environ, "PYTHONIOENCODING": "cp949"}
    proc = subprocess.run([sys.executable, "-m", "hsb.bridge"], cwd=ROOT, env=env,
                          input=b'{"cmd": "state"}\n', capture_output=True, timeout=60)
    reply = json.loads(proc.stdout.decode("utf-8"))
    assert reply["ok"] and reply["school"].endswith("고")


def test_bridge_week_loop_data():
    # Advance until our first game, so the test does not depend on the calendar layout.
    cmds = [{"cmd": "schedule"}] + [{"cmd": "advance"}] * 6
    proc = subprocess.run([sys.executable, "-m", "hsb.bridge", "--seed", "3"], cwd=ROOT,
                          input="".join(json.dumps(c) + "\n" for c in cmds),
                          capture_output=True, text=True, timeout=60)
    sched, *weeks = [json.loads(l) for l in proc.stdout.splitlines()]
    assert len(sched["weeks"]) == 52
    adv = next(w for w in weeks if w["box"])
    box = adv["box"][0]
    assert box["result"] in "WLT"
    assert sorted(r["total"] for r in box["line"]) == sorted([box["us"], box["them"]])
    table = adv["state"]["standings"]["league1"]
    assert sum(r["is_user"] for r in table) == 1
    assert all(r["w"] + r["l"] + r["t"] <= 6 for r in table)
    look = adv["state"]["roster"][0]["look"]
    assert set(look) == {"skin", "hair", "eyes", "mouth", "cap"}


def test_bridge_auto_training_toggle():
    proc = subprocess.run([sys.executable, "-m", "hsb.bridge", "--seed", "7"], cwd=ROOT,
                          input='{"cmd": "state"}\n', capture_output=True, text=True, timeout=60)
    pid = json.loads(proc.stdout)["roster"][0]["id"]
    cmds = [{"cmd": "assign", "player_id": pid, "focus": "rest"}, {"cmd": "state"},
            {"cmd": "auto", "player_id": pid, "on": True}, {"cmd": "auto_all", "on": False}]
    proc = subprocess.run([sys.executable, "-m", "hsb.bridge", "--seed", "7"], cwd=ROOT,
                          input="".join(json.dumps(c) + "\n" for c in cmds),
                          capture_output=True, text=True, timeout=60)
    _, manual, back_on, all_off = [json.loads(l) for l in proc.stdout.splitlines()]
    row = lambda s: next(r for r in s["roster"] if r["id"] == pid)
    assert row(manual)["auto"] is False
    assert row(back_on["state"])["auto"] is True
    assert not any(r["auto"] for r in all_off["state"]["roster"])


def test_bridge_rival_panel_and_rested_ace_field():
    cmds = [{"cmd": "state"}, {"cmd": "rival", "id": "none"}]
    proc = subprocess.run([sys.executable, "-m", "hsb.bridge", "--seed", "3"], cwd=ROOT,
                          input="".join(json.dumps(c) + "\n" for c in cmds),
                          capture_output=True, text=True, timeout=60)
    st, bad = [json.loads(l) for l in proc.stdout.splitlines()]
    rid = next(r["id"] for rows in st["standings"].values() for r in rows if not r["is_user"])
    cmds = [{"cmd": "rival", "id": rid}]
    proc = subprocess.run([sys.executable, "-m", "hsb.bridge", "--seed", "3"], cwd=ROOT,
                          input="".join(json.dumps(c) + "\n" for c in cmds),
                          capture_output=True, text=True, timeout=60)
    r = json.loads(proc.stdout.splitlines()[0])
    assert r["ok"] and r["rival"]["id"] == rid and "knowledge" in r["rival"] and r["rival"]["ace_note"]
