extends Control
## First-play tips: a small card in the bottom-right corner that appears the first
## time each screen is in front of the player. It never blocks the game (mouse passes
## through everywhere except the card), waits while intro / matches / ceremonies are on
## screen, and remembers what it has shown in user://settings.cfg (per player, not per
## save). Settings: tips on/off, and "replay".
##
## Screens ask with m.tutorial.tip("key"); the three roster tips and the per-tab tips
## are asked here from _process, so no screen needs to know about the tutorial.

const PATH := "user://settings.cfg"

## key -> [title, body]. Two or three lines each; order of ROSTER_KEYS is the order shown.
const TIPS := {
	"roster": ["선수단", "부원 한 명 한 명이 여러분의 팀입니다. 선수를 누르면 오른쪽에 능력치가 나옵니다.\n라인업은 위쪽 '라인업' 버튼에서 직접 짭니다. 건드리지 않으면 코치가 능력치 순으로 짜 주고, 주전 보장을 약속한 선수는 먼저 들어갑니다."],
	"lineup": ["라인업", "타순을 ▲▼로, 포지션은 목록에서, 벤치 선수는 '교체' 뒤 '넣기'로 바꿉니다. 선발 투수 탭에서 선발진 순서도 정해요.\n직접 바꾸면 수동이 되고, '자동으로 되돌리기'를 누르면 코치가 다시 짭니다. 부상 선수는 경기 날 벤치 선수가 대신 나가고, 본래 포지션이 아닌 곳을 맡으면 수비가 떨어져요."],
	"training": ["주간 훈련", "시간은 한 주씩 흐릅니다. 선수마다 이번 주 훈련을 고르고 '한 주 진행'(Space)을 누르면, 땀이 능력치로 돌아와요."],
	"auto": ["자동 훈련", "훈련 메뉴 맨 위의 '자동'을 고르면 수석코치가 그 선수의 훈련을 대신 고르고, '전원 자동'은 모두를 한 번에 켜고 끕니다.\n다른 훈련을 직접 고르면 그 선수만 수동이 되고, 언제든 다시 '자동'을 고를 수 있어요. 코치는 일부러 완벽하지 않으니 아끼는 선수는 직접!"],
	"calendar": ["시즌 달력", "한 해는 52주, 오프시즌도 한 주씩 갑니다. 건너뛰려면 가려는 주 옆의 '여기까지 ▶▶'를 누르세요.\n졸업식이나 결정할 일이 생기면 알아서 멈춥니다."],
	"events": ["특수 이벤트", "가끔 부원들 사이에 일이 벌어집니다. 전조가 먼저 소문처럼 돌고, 정할 일은 위쪽 '결정 대기'에 뜹니다.\n다음 주까지 두면 기본 선택으로 처리돼요."],
	"scout": ["스카우트", "내년 신입생이 될 중3 유망주를 찾는 곳입니다. 소문, 단서, 관찰, 확인 순서로 알아가요.\n한 주 코치 시간 10시간을 훈련과 나눠 씁니다."],
	"transfer": ["전학", "드래프트 다음 주부터 7주간 전학 시장이 열립니다. 우리 선수를 붙잡거나 다른 학교 선수를 데려올 수 있어요.\n면담에는 코치 시간이 들고, 한 약속은 지켜야 합니다."],
	"coach": ["수석코치", "자동 훈련을 맡고, 감독이 자리를 비우는 주에는 정해 둔 지침대로 경기를 이끕니다.\n올해 후보와 예산도 여기서 정해요."],
	"contract": ["감독 계약", "감독도 평가를 받습니다. 한 해 성적과 근무평가로 재계약이 정해지고, 해임되면 다른 학교로 옮기게 됩니다."],
}
const ROSTER_KEYS := ["roster", "training", "auto"]

var m   # main.gd
var enabled := true
var _persist := true
var seen := {}               # key -> true
var _queue: Array = []       # [key, modal]
var _current := ""
var _card: PanelContainer
var _title: Label
var _body: Label
var _count: Label


func build(main) -> void:
	m = main
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_load()
	var args := OS.get_cmdline_user_args()
	if args.size():   # screenshot automation: nothing stored, and no tips unless asked for
		_persist = false
		enabled = "--tips" in args
		for a in args:   # --tipseen=roster,training: treat those as already shown
			if a.begins_with("--tipseen="):
				for k in a.substr(10).split(","):
					seen[k] = true
	_card = m._panel()
	_card.custom_minimum_size = Vector2(430, 0)
	_card.mouse_filter = Control.MOUSE_FILTER_STOP
	_card.anchor_left = 1.0
	_card.anchor_right = 1.0
	_card.anchor_top = 1.0
	_card.anchor_bottom = 1.0
	_card.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	_card.grow_vertical = Control.GROW_DIRECTION_BEGIN
	_card.offset_right = -20
	_card.offset_bottom = -20
	add_child(_card)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	_card.add_child(m._pad(v, 16, 12))
	var top := HBoxContainer.new()
	v.add_child(top)
	_title = m._label("", 20, m.INK, m.title_font)
	_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top.add_child(_title)
	top.add_child(m._label("도움말", 12, m.DIRT, m.bold_font))
	_body = m._label("", 14, m.INK)
	_body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_body.custom_minimum_size.x = 396
	v.add_child(_body)
	var foot := HBoxContainer.new()
	foot.add_theme_constant_override("separation", 8)
	v.add_child(foot)
	_count = m._label("", 12, m.MUTED)
	_count.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	foot.add_child(_count)
	var off: Button = m._button("팁 끄기", Color.TRANSPARENT, m.MUTED, _turn_off)
	off.tooltip_text = "설정에서 다시 켤 수 있습니다"
	foot.add_child(off)
	foot.add_child(m._button("알겠어요", m.HI, m.INK, _dismiss))
	_card.hide()


func _load() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(PATH) != OK:
		return
	enabled = cfg.get_value("tips", "enabled", true)
	for k in cfg.get_value("tips", "seen", []):
		seen[k] = true


func _save() -> void:
	var cfg := ConfigFile.new()
	cfg.load(PATH)   # keep anything else stored there
	cfg.set_value("tips", "enabled", enabled)
	cfg.set_value("tips", "seen", seen.keys())
	if _persist:
		cfg.save(PATH)


## Ask for a tip. Shown once ever; modal tips belong to a popup that is itself on screen.
func tip(key: String, modal := false) -> void:
	if not enabled or seen.has(key) or key == _current or _queue.any(func(q): return q[0] == key):
		return
	_queue.append([key, modal])


func _blocked(modal: bool) -> bool:
	if m.intro.visible or m.game_screen.visible or m.state.is_empty():
		return true
	if modal:
		return false
	return m.result_popup.visible or m.ceremony_view.visible or m.event_view.is_open() \
		or m.settings_popup.visible or m.save_popup.visible or m.career_view.visible or m.coach_view.visible


func _process(_dt: float) -> void:
	if not enabled:
		if _card.visible:
			_card.hide()
		return
	if _current != "":
		return
	# Tips tied to the screen in front: asked every frame, cheap, and shown once.
	if m.roster_view.visible:
		for k in ROSTER_KEYS:
			tip(k)
	elif m.season_view.visible:
		tip("calendar")
	elif m.scout_view.visible:
		tip("scout")
	elif m.transfer_view.visible:
		tip("transfer")
	if _queue.is_empty():
		return
	var next: Array = _queue[0]
	if _blocked(next[1]):
		return
	_queue.pop_front()
	_show(next[0])


func _show(key: String) -> void:
	_current = key
	_title.text = TIPS[key][0]
	_body.text = TIPS[key][1]
	var rest := _queue.size()
	_count.text = "이어서 %d개" % rest if rest > 0 else ""
	_card.show()


func _dismiss() -> void:
	if _current != "":
		seen[_current] = true
	_current = ""
	_card.hide()
	_save()


func _turn_off() -> void:
	_dismiss()
	set_enabled(false)


func set_enabled(on: bool) -> void:
	enabled = on
	if not on:
		_queue.clear()
		if _current != "":
			_current = ""
		_card.hide()
	_save()


## Settings: forget everything shown so far and show it all again.
func replay() -> void:
	seen.clear()
	_queue.clear()
	_current = ""
	_card.hide()
	enabled = true
	_save()
