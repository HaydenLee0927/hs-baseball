import json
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
