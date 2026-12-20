"""Build a double-clickable Windows package: Godot client + frozen Python engine.

Run on Windows (PyInstaller can't cross-compile):

    py -3 tools/build_windows.py                 # engine + game -> dist/hs-baseball/
    py -3 tools/build_windows.py --engine-only   # just the frozen engine
    py -3 tools/build_windows.py --godot C:\\path\\Godot_v4.8-stable_win64.exe

Needs: Python 3.11+, Godot 4.8 (path via --godot or env GODOT) with the Windows
export templates installed (Editor > Manage Export Templates). PyInstaller is
installed into build/venv automatically. Result layout:

    dist/hs-baseball/hs-baseball.exe          Godot client (pck embedded)
    dist/hs-baseball/engine/hsb_engine.exe    Python engine (+ _internal/)
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DIST = ROOT / "dist" / "hs-baseball"
CLIENT = ROOT / "clients" / "godot-demo"
IS_WIN = os.name == "nt"


def run(cmd: list, **kw) -> None:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def build_engine() -> Path:
    venv = BUILD / "venv"
    py = venv / ("Scripts/python.exe" if IS_WIN else "bin/python")
    if not py.exists():
        run([sys.executable, "-m", "venv", venv])
    run([py, "-m", "pip", "install", "-q", "pyinstaller"])
    sep = ";" if IS_WIN else ":"
    out = BUILD / "engine"
    run([py, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--console",
         "--name", "hsb_engine", "--paths", ROOT,
         "--add-data", f"{ROOT / 'hsb' / 'data'}{sep}hsb/data",
         "--distpath", out, "--workpath", BUILD / "pyi-work", "--specpath", BUILD,
         ROOT / "tools" / "engine_entry.py"])
    return out / "hsb_engine"


def find_godot(arg: str | None) -> str:
    for c in (arg, os.environ.get("GODOT"), shutil.which("godot"), shutil.which("Godot")):
        if c and Path(c).exists():
            return c
    sys.exit("Godot 4.8 실행 파일을 찾지 못했습니다. --godot <경로> 또는 환경 변수 GODOT 를 지정하세요.")


def build_game(godot: str) -> None:
    exe = DIST / "hs-baseball.exe"
    DIST.mkdir(parents=True, exist_ok=True)
    try:
        run([godot, "--headless", "--path", CLIENT, "--export-release", "Windows Desktop", exe])
    except subprocess.CalledProcessError:
        sys.exit("Godot 내보내기 실패. 에디터의 '내보내기 템플릿 관리'에서 4.8 템플릿을 설치했는지 확인하세요.")
    if not exe.exists():
        sys.exit(f"내보내기 결과가 없습니다: {exe}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--godot", help="Godot 4.8 executable")
    ap.add_argument("--engine-only", action="store_true")
    args = ap.parse_args()

    if DIST.exists():
        shutil.rmtree(DIST)
    engine = build_engine()
    shutil.copytree(engine, DIST / "engine")
    if not args.engine_only:
        build_game(find_godot(args.godot))
    print(f"\n완료: {DIST}")


if __name__ == "__main__":
    main()
