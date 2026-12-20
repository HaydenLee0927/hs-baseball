# Windows 빌드 (더블클릭 실행)

Godot 클라이언트와 파이썬 엔진을 한 폴더로 묶습니다. 플레이어는 파이썬을 설치할 필요가 없습니다.

## 만들기 (Windows에서)

준비물: Python 3.11+, Godot 4.8, 그리고 Godot 에디터의 **편집기 → 내보내기 템플릿 관리**에서 4.8 템플릿 설치.

```
py -3 tools/build_windows.py --godot "C:\경로\Godot_v4.8-stable_win64.exe"
```

환경 변수 `GODOT` 에 경로를 넣어 두면 `--godot` 은 생략해도 됩니다. 엔진만 다시 묶으려면 `--engine-only`.

결과는 `dist/hs-baseball/`:

```
hs-baseball.exe            Godot 클라이언트 (리소스 내장)
engine/hsb_engine.exe      파이썬 엔진 (PyInstaller, _internal/ 포함)
```

폴더째 압축해서 배포합니다. `hs-baseball.exe` 를 더블클릭하면 됩니다.

## 동작 방식

- 클라이언트는 `engine/hsb_engine.exe` 가 exe 옆에 있으면 그것을 실행하고, 없으면 기존처럼 시스템 파이썬을 찾습니다 (개발용).
- 세이브는 Godot 사용자 폴더(`%APPDATA%\Godot\app_userdata\...\saves`)에 저장됩니다.
- 엔진 데이터(`hsb/data/*.json`)는 빌드 때 같이 묶입니다. 새 데이터 파일을 추가하면 `tools/build_windows.py` 의 `--add-data` 가 폴더째 가져가는지 확인하세요.

## 알려진 한계

- 리눅스에서 엔진 묶기와 JSON 통신까지는 확인했지만, Windows exe 와 Godot 내보내기는 이 환경에서 돌려보지 못했습니다. 첫 빌드는 Windows에서 확인이 필요합니다.
- 서명이 없어 Windows Defender SmartScreen 경고가 뜰 수 있습니다. Steam 배포 시에는 Steam이 처리합니다.
- `hsb_engine.exe` 는 콘솔 앱이라 환경에 따라 검은 창이 잠깐 보일 수 있습니다 (Godot가 숨기는지 확인 필요).
