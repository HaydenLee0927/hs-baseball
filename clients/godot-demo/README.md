# Godot 클라이언트 (프로토타입)

웹 데모(한 줄에 한 선수 명단 + 프로스피식 상세 탭)와 같은 화면을 Godot 4.8로 만든 비교용 데모입니다.
웹 데모와 달리 **가짜 데이터가 아니라 실제 파이썬 엔진(`hsb`)** 에 붙어 있습니다.

![투수 명단과 구종 탭](screenshots/godot-pitchers.png)

## 실행

1. [Godot 4.8](https://godotengine.org/download) 을 받습니다 (설치 없이 실행 파일 하나).
2. 파이썬 3.11 이상이 `python`(Windows) 또는 `python3`(macOS/Linux)로 실행되는지 확인합니다.
   다른 파이썬을 쓰려면 환경 변수 `HSB_PYTHON` 에 경로를 넣습니다.
3. Godot에서 `clients/godot-demo/project.godot` 를 열고 F5.

명단에서 훈련을 고르고 **한 주 진행** (Space) 을 누르면 엔진이 한 주를 돌리고, 오른 능력치는 ↑ 와 +수치로 표시됩니다.

## 첫 플레이 루프

1. **선수단**: 선수마다 이번 주 훈련을 고릅니다.
2. **한 주 진행** / **다음 경기까지**: 경기가 있던 주에는 결과 창(라인스코어, 투수·타자 기록, 대회 결과)이 뜹니다. 다음 경기까지는 조용한 주를 건너뜁니다 (최대 12주).
3. **시즌**: 지역 주말리그 순위(전반기/후반기)와 52주 일정, 지난 경기 결과. 헤더 아래 띠는 한 해의 진행 상황입니다.

![경기 결과](screenshots/loop-result.png)
![시즌](screenshots/loop-season.png)

## 저장 / 불러오기

- 헤더의 **저장** (Ctrl+S): 자동 저장 1칸 + 직접 저장 5칸. 저장은 주와 주 사이에만 됩니다 (매주 진행 후 자동 저장).
- 불러오면 앞으로의 운은 새로 뽑힙니다 (프로스피처럼 리세 가능). 전설 선수 배치는 세계를 만들 때 정해져서 바뀌지 않습니다.
- **아이언맨 모드**: 새 게임을 시작할 때 고릅니다. 저장 1칸, 매주 자동 저장, 직접 저장/다른 저장 불러오기 없음, 불러와도 운이 그대로.
- 저장 파일은 Godot 사용자 폴더의 `saves/` 에 있습니다 (Windows: `%APPDATA%/Godot/app_userdata/고교야구 키우기 - Godot 데모/saves`).
- 형식: 첫 줄 JSON 헤더(버전, 학교, 날짜) + 엔진 상태. 엔진 구조가 바뀌어 옛 저장이 깨지면 `hsb/saves.py` 의 `SAVE_VERSION` 을 올립니다.

![저장](screenshots/saves.png)

## 그림 교체 (도트 → 다른 화풍)

엔진(브리지)은 초상화의 **부위 번호** 만 보냅니다: `{"skin": "12", "hair": "30", "eyes": "1", "mouth": "2", "cap": "0"}`.
`portrait.gd` 가 `art/<화풍>/<부위>/<번호>.png` 를 겹쳐 그립니다.

- 지금 그림은 `tools/make_pixel_parts.py` 로 만든 32x32 임시 도트입니다.
- 새 화풍은 `art/anime/` 에 같은 이름으로 그림을 넣고 `portrait.gd` 의 `ART_STYLE` 만 바꾸면 됩니다. 없는 부위는 건너뛰므로 조금씩 채워도 됩니다.
- 얼굴·피부·머리는 가족(`family_id`) 기준이라 졸업생의 동생이나 아들은 닮아 보입니다.

스크린샷 자동 촬영 (문서용):
`godot --path . -- --weeks=4 --group=pitcher --select=2 --tab=1 --shot=out.png`

## Godot ↔ 파이썬 엔진 연결 방식

```
Godot (main.gd)  ── stdin: {"cmd":"advance"} ──▶  python -m hsb.bridge  ──▶ hsb.engine.Engine
                 ◀── stdout: {"ok":true,"state":{...}} ──
```

- `hsb/bridge.py` 가 엔진을 자식 프로세스로 띄우고 한 줄에 JSON 하나씩 주고받습니다 (`state`, `assign`, `advance`, `quit`).
- Godot은 `OS.execute_with_pipe()` 로 그 프로세스를 띄웁니다. 엔진 코드는 한 줄도 바뀌지 않았습니다.
- 같은 브리지를 Electron/Tauri 클라이언트도 그대로 쓸 수 있습니다.

## 스팀 출시 시 차이

| | Godot | 웹 (Electron / Tauri) |
|---|---|---|
| 화면 만들기 | 노드 + GDScript (파이썬과 문법이 비슷) | HTML/CSS/JS, 표·텍스트가 많은 화면에 가장 강함 |
| 파이썬 엔진 | 자식 프로세스 + 이 브리지 | 똑같이 자식 프로세스 + 이 브리지 |
| 파이썬 동봉 | PyInstaller로 엔진을 exe 하나로 묶어 게임 폴더에 같이 넣음 (두 방식 동일) | 동일 |
| 스팀 기능(업적, 클라우드) | GodotSteam GDExtension 플러그인 | steamworks.js (오버레이는 Electron에서 손이 더 감) |
| 빌드 크기 | 약 70~90MB (+ 파이썬 엔진 20~40MB) | Electron 약 150MB+, Tauri 10MB 안팎 (+ 파이썬) |
| 나중에 애니메이션·연출 | 강함 (경기 장면, 트윈, 셰이더) | CSS/캔버스로 가능하지만 직접 짜야 함 |
