extends Control
## Roster + player detail screen, driven by the real Python engine.
##
## The engine runs as a child process (`hsb.bridge`), and this script talks to
## it with one JSON line per command over stdin/stdout. See README.md.

const BG := Color("#f4efe6")
const INK := Color("#1d1a16")
const DIRT := Color("#b8693a")
const GRASS := Color("#1f5c3a")
const CARD := Color("#fffaf2")
const LINE := Color("#d9cfbf")
const MUTED := Color("#6b6155")
const SEL := Color("#e9dcc4")
const HI := Color("#f2c230")
const UP := Color("#1f7a45")
const WARN := Color("#b23a1e")

const PITCH_KO := {"slider": "슬라이더", "curve": "커브", "cutter": "커터",
	"sinker": "투심", "changeup": "체인지업", "splitter": "스플리터"}
const POS_KO := {"P": "투수", "C": "포수", "1B": "1루", "2B": "2루", "3B": "3루",
	"SS": "유격", "LF": "좌익", "CF": "중견", "RF": "우익"}
const FIELD_POS := ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"]
const ARM_SLOT_KO := {"over": "오버핸드", "three_quarter": "스리쿼터", "side": "사이드암", "under": "언더핸드"}
const ORIGIN_KO := {"random": "일반 입학", "legend": "전설 유망주", "sibling": "졸업생 동생",
	"son": "졸업생 아들", "transfer": "전학생", "scouted": "스카우트 영입"}
const PITCHER_COLS := [["", 30], ["이름", 96], ["학년", 40], ["투", 30], ["구속", 50], ["구위", 44],
	["제구", 44], ["스태", 44], ["주무기", 108], ["피로", 44], ["이번 주 훈련", 0]]
const HITTER_COLS := [["", 30], ["이름", 96], ["학년", 40], ["위치", 44], ["컨택", 44], ["파워", 44],
	["선구", 44], ["주력", 44], ["수비", 44], ["피로", 44], ["이번 주 훈련", 0]]

## In-game lines from the engine (data/dialogue.json): slot id -> [variants]. Use say().
var dialogue := {}
var title_font: Font
var body_font: Font
var bold_font: FontVariation

var _io: FileAccess
var _pid := -1

var state := {}
var schedule := []          # 52 weeks, from the bridge
var group := "pitcher"
var selected_id := ""
var tab_index := 0
var last_deltas := {}   # player id -> {"stat": delta}

var week_label: Label
var school_label: Label
var roster_box: VBoxContainer
var all_auto_button: Button   # 전원 자동: every player grows on the head coach's plan
var header_row: HBoxContainer
var group_buttons := {}
var detail_name: Label
var detail_info: Label
var tabs: TabContainer
var log_text: RichTextLabel
var detail_portrait: Portrait
var roster_view: Control
var home_view
var season_view
var scout_view
var transfer_view
var result_popup
var save_popup
var game_screen
var ceremony_view
var event_view
var career_view
var coach_view
var lineup_view
var rival_view
var settings_popup
var tutorial
var decisions := []         # special-event decisions waiting for the manager
var club := {}              # discipline, support (bridge "events" minus decisions)
var decision_btn: Button
var watch_games := true     # play our games on the in-game screen
var busy := false
var intro
var view_buttons := {}
var timeline: HBoxContainer


func _ready() -> void:
	title_font = load("res://fonts/BlackHanSans-Regular.ttf")
	body_font = load("res://fonts/IBMPlexSansKR-Regular.ttf")
	bold_font = FontVariation.new()
	bold_font.base_font = body_font
	bold_font.variation_embolden = 0.6
	theme = _make_theme()
	_build_ui()
	if not _start_bridge():
		_run_automation()
		return
	state = _call({"cmd": "state"})
	if state.is_empty():
		_show_error("엔진은 시작됐지만 응답이 없습니다. Godot 출력 창의 오류를 확인하세요.")
		_run_automation()
		return
	dialogue = _call({"cmd": "dialogue"}).get("lines", {})
	schedule = _call({"cmd": "schedule"}).get("weeks", [])
	on_events(_call({"cmd": "events"}))
	_render()
	_log("[color=#6b6155]엔진 연결됨. 훈련을 정하고 '한 주 진행'을 누르세요.[/color]")
	intro.start(not _call({"cmd": "saves"}).get("slots", {}).is_empty())
	_run_automation()


func _exit_tree() -> void:
	if _io:
		_io.store_line(JSON.stringify({"cmd": "quit"}))
		_io.flush()
	if _pid > 0:
		OS.kill(_pid)


# ---------------------------------------------------------------- engine bridge
func _engine_root() -> String:
	var env := OS.get_environment("HSB_ENGINE_ROOT")
	if env != "":
		return env
	return ProjectSettings.globalize_path("res://").path_join("../..").simplify_path()


func _python_candidates() -> Array:
	var env := OS.get_environment("HSB_PYTHON")
	if env != "":
		return [[env, []]]
	if OS.get_name() == "Windows":
		return [["py", ["-3"]], ["python", []], ["python3", []]]
	# Apps started from Finder/the dock don't get the shell PATH, so try the usual spots too.
	return [["python3", []], ["/opt/homebrew/bin/python3", []], ["/usr/local/bin/python3", []],
		["/usr/bin/python3", []], ["python", []]]


func _start_bridge() -> bool:
	var root := _engine_root()
	var setup := "import sys; sys.path.insert(0, r'%s'); " % root
	var probe := setup + "assert sys.version_info >= (3, 11), 'Python 3.11+ needed, found ' + sys.version.split()[0]; import hsb.bridge"
	var tried := []
	# Packaged build: the frozen engine sits next to the game exe (tools/build_windows.py).
	var packaged := OS.get_executable_path().get_base_dir().path_join("engine/hsb_engine.exe")
	if OS.get_name() == "Windows" and FileAccess.file_exists(packaged):
		var proc := OS.execute_with_pipe(packaged, ["--saves-dir", OS.get_user_data_dir().path_join("saves")])
		if not proc.is_empty():
			_io = proc["stdio"]
			_pid = proc["pid"]
			return true
		tried.append("%s → 실행 실패" % packaged)
	for c in _python_candidates():
		var out := []
		var code := OS.execute(c[0], c[1] + ["-c", probe], out, true)
		if code == 0:
			var args: Array = c[1] + ["-u", "-c", setup + "from hsb.bridge import main; main()",
				"--saves-dir", OS.get_user_data_dir().path_join("saves")]
			var proc := OS.execute_with_pipe(c[0], args)
			if not proc.is_empty():
				_io = proc["stdio"]
				_pid = proc["pid"]
				return true
		var msg := "".join(out).strip_edges()
		var last := msg.get_slice("\n", msg.get_slice_count("\n") - 1) if msg != "" else "실행 파일을 찾지 못함"
		tried.append("%s → %s" % [c[0], last])
	_show_error("파이썬 엔진을 시작하지 못했습니다.\n엔진 폴더: %s\n\n%s\n\n파이썬 3.11 이상을 설치하거나, 환경 변수 HSB_PYTHON 에 python 실행 파일 경로를 넣고 다시 실행하세요." % [root, "\n".join(tried)])
	return false


func _show_error(text: String) -> void:
	push_error(text)
	var l := _label(text, 14, WARN)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size.x = 600
	roster_box.add_child(_pad(l, 14, 14))
	_log("[color=#b23a1e]엔진 연결 실패. 위 명단 칸의 안내를 보세요.[/color]")


## One variant of a dialogue slot, picked by `key` (same key, same variant).
func say(id: String, key := "") -> String:
	var v: Array = dialogue.get(id, [])
	if v.is_empty():
		return ""
	return v[absi(hash(key)) % v.size()]


func _call(msg: Dictionary) -> Dictionary:
	_io.store_line(JSON.stringify(msg))
	_io.flush()
	var line := _io.get_line()
	var reply = JSON.parse_string(line)
	if typeof(reply) != TYPE_DICTIONARY or not reply.get("ok", false):
		_log("[color=#b23a1e]엔진 오류: %s[/color]" % (line if reply == null else str(reply.get("error"))))
		return {}
	return reply


# ---------------------------------------------------------------- theme
func _box(bg: Color, border := Color.TRANSPARENT, radius := 8, pad := 8, bw := 0) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = bg
	s.border_color = border
	s.set_border_width_all(bw)
	s.set_corner_radius_all(radius)
	s.set_content_margin_all(pad)
	return s


func _make_theme() -> Theme:
	var t := Theme.new()
	t.default_font = body_font
	t.default_font_size = 15
	t.set_color("font_color", "Label", INK)
	for kind in ["Button", "OptionButton"]:
		t.set_color("font_color", kind, INK)
		t.set_color("font_hover_color", kind, INK)
		t.set_color("font_pressed_color", kind, INK)
		t.set_color("font_focus_color", kind, INK)
	t.set_stylebox("normal", "OptionButton", _box(BG, LINE, 6, 5, 1))
	t.set_stylebox("hover", "OptionButton", _box(SEL, LINE, 6, 5, 1))
	t.set_stylebox("pressed", "OptionButton", _box(SEL, DIRT, 6, 5, 1))
	t.set_stylebox("focus", "OptionButton", _box(Color.TRANSPARENT, HI, 6, 5, 2))
	t.set_font_size("font_size", "OptionButton", 14)
	t.set_stylebox("panel", "PopupMenu", _box(CARD, LINE, 6, 4, 1))
	t.set_color("font_color", "PopupMenu", INK)
	t.set_color("font_hover_color", "PopupMenu", INK)
	t.set_stylebox("hover", "PopupMenu", _box(SEL, Color.TRANSPARENT, 4, 4))
	var tab_panel := _box(CARD, Color.TRANSPARENT, 0, 14)
	tab_panel.corner_radius_bottom_left = 11
	tab_panel.corner_radius_bottom_right = 11
	t.set_stylebox("panel", "TabContainer", tab_panel)
	t.set_stylebox("tab_selected", "TabContainer", _box(CARD, Color.TRANSPARENT, 0, 10))
	t.set_stylebox("tab_unselected", "TabContainer", _box(SEL, Color.TRANSPARENT, 0, 10))
	t.set_stylebox("tab_hovered", "TabContainer", _box(LINE, Color.TRANSPARENT, 0, 10))
	t.set_stylebox("tabbar_background", "TabContainer", _box(SEL, Color.TRANSPARENT, 0, 0))
	t.set_color("font_selected_color", "TabContainer", INK)
	t.set_color("font_unselected_color", "TabContainer", MUTED)
	t.set_color("font_hovered_color", "TabContainer", INK)
	t.set_font("font", "TabContainer", bold_font)
	t.set_stylebox("normal", "RichTextLabel", _box(Color.TRANSPARENT, Color.TRANSPARENT, 0, 10))
	t.set_color("default_color", "RichTextLabel", INK)
	t.set_font_size("normal_font_size", "RichTextLabel", 14)
	return t


func _label(text: String, size := 15, color := INK, font: Font = null, width := 0) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	if font:
		l.add_theme_font_override("font", font)
	if width > 0:
		l.custom_minimum_size.x = width
		l.clip_text = true
	return l


func _button(text: String, bg: Color, fg: Color, cb: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(0, 42)
	b.add_theme_font_override("font", bold_font)
	for st in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		b.add_theme_color_override(st, fg)
	b.add_theme_stylebox_override("normal", _box(bg, fg if bg.a == 0 else Color.TRANSPARENT, 8, 14, 2 if bg.a == 0 else 0))
	b.add_theme_stylebox_override("hover", _box(bg.lightened(0.12) if bg.a > 0 else Color(1, 1, 1, 0.12), fg if bg.a == 0 else Color.TRANSPARENT, 8, 14, 2 if bg.a == 0 else 0))
	b.add_theme_stylebox_override("pressed", _box(bg.darkened(0.1) if bg.a > 0 else Color(0, 0, 0, 0.15), fg if bg.a == 0 else Color.TRANSPARENT, 8, 14, 2 if bg.a == 0 else 0))
	b.add_theme_stylebox_override("focus", _box(Color.TRANSPARENT, HI, 8, 14, 3))
	b.pressed.connect(cb)
	return b


# ---------------------------------------------------------------- layout
func _build_ui() -> void:
	var bg := Panel.new()
	bg.add_theme_stylebox_override("panel", _box(BG, Color.TRANSPARENT, 0, 0))
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)

	var root := VBoxContainer.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_theme_constant_override("separation", 0)
	add_child(root)

	# header
	var head := PanelContainer.new()
	head.add_theme_stylebox_override("panel", _box(GRASS, Color.TRANSPARENT, 0, 16))
	root.add_child(head)
	var hb := HBoxContainer.new()
	hb.add_theme_constant_override("separation", 14)
	head.add_child(hb)
	var titles := VBoxContainer.new()
	titles.add_theme_constant_override("separation", 0)
	titles.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hb.add_child(titles)
	school_label = _label("", 34, Color("#f6f1e6"), title_font)
	titles.add_child(school_label)
	var nav := HBoxContainer.new()
	nav.add_theme_constant_override("separation", 6)
	titles.add_child(nav)
	for v in [["home", "홈"], ["roster", "선수단"], ["season", "시즌"], ["scout", "스카우트"], ["transfer", "전학"]]:
		var b := _toggle(v[1], _set_view.bind(v[0]), true)
		nav.add_child(b)
		view_buttons[v[0]] = b
	var wk := PanelContainer.new()
	wk.add_theme_stylebox_override("panel", _box(DIRT, Color.TRANSPARENT, 8, 10))
	wk.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	hb.add_child(wk)
	week_label = _label("", 19, Color.WHITE, title_font)
	week_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS   # long phase names must not push the header wider
	week_label.custom_minimum_size.x = 290
	wk.add_child(week_label)
	var adv := _button("한 주 진행  ▶", HI, INK, _on_advance)
	adv.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	adv.tooltip_text = "단축키: Space"
	hb.add_child(adv)
	var watch := _toggle("경기 관전", func(): watch_games = not watch_games, true)
	watch.button_pressed = true
	watch.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	watch.tooltip_text = "끄면 경기는 수석코치가 맡고 결과만 봅니다"
	hb.add_child(watch)
	decision_btn = _button("", DIRT, Color.WHITE, func(): if decisions.size(): event_view.open_decision(decisions[0]))
	decision_btn.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	decision_btn.tooltip_text = "정하지 않은 일. 다음 주까지 두면 기본 선택으로 처리됩니다"
	decision_btn.hide()
	hb.add_child(decision_btn)
	var lu := _button("라인업", Color.TRANSPARENT, Color("#f6f1e6"), func(): lineup_view.open())
	lu.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	lu.tooltip_text = "타순·포지션·벤치 교체와 선발진. 기본은 코치 추천(자동)"
	hb.add_child(lu)
	var co := _button("코치", Color.TRANSPARENT, Color("#f6f1e6"), func(): coach_view.open())
	co.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	co.tooltip_text = "수석코치, 올해 후보와 예산, 감독 부재 시 지침"
	hb.add_child(co)
	var ct := _button("계약", Color.TRANSPARENT, Color("#f6f1e6"), func(): career_view.open())
	ct.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	ct.tooltip_text = "감독 계약, 올해 근무평가, 지난 평가"
	hb.add_child(ct)
	var st := _button("설정", Color.TRANSPARENT, Color("#f6f1e6"), func(): settings_popup.open())
	st.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	hb.add_child(st)
	var sv := _button("저장", Color.TRANSPARENT, Color("#f6f1e6"), func(): save_popup.open())
	sv.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	sv.tooltip_text = "저장 / 불러오기 (Ctrl+S)"
	hb.add_child(sv)

	# season timeline: one cell per week, coloured by phase
	var tl := PanelContainer.new()
	tl.add_theme_stylebox_override("panel", _box(GRASS.darkened(0.25), Color.TRANSPARENT, 0, 6))
	root.add_child(tl)
	timeline = HBoxContainer.new()
	timeline.add_theme_constant_override("separation", 2)
	tl.add_child(_pad(timeline, 10, 0))

	# body
	var body := HBoxContainer.new()
	body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	body.add_theme_constant_override("separation", 14)
	var margin := MarginContainer.new()
	margin.size_flags_vertical = Control.SIZE_EXPAND_FILL
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, 14)
	root.add_child(margin)
	var views := VBoxContainer.new()
	margin.add_child(views)
	roster_view = body
	roster_view.hide()
	views.add_child(body)
	home_view = preload("res://home_view.gd").new()
	home_view.build(self)
	views.add_child(home_view)
	season_view = preload("res://season_view.gd").new()
	season_view.build(self)
	season_view.hide()
	views.add_child(season_view)
	scout_view = preload("res://scout_view.gd").new()
	scout_view.build(self)
	scout_view.hide()
	views.add_child(scout_view)
	transfer_view = preload("res://transfer_view.gd").new()
	transfer_view.build(self)
	transfer_view.hide()
	views.add_child(transfer_view)
	result_popup = preload("res://result_popup.gd").new()
	add_child(result_popup)
	result_popup.build(self)
	save_popup = preload("res://save_popup.gd").new()
	add_child(save_popup)
	save_popup.build(self)
	ceremony_view = preload("res://ceremony_view.gd").new()
	add_child(ceremony_view)
	ceremony_view.build(self)
	game_screen = preload("res://game_screen.gd").new()
	add_child(game_screen)
	game_screen.build(self)
	event_view = preload("res://event_view.gd").new()
	add_child(event_view)
	event_view.build(self)
	career_view = preload("res://career_view.gd").new()
	add_child(career_view)
	career_view.build(self)
	lineup_view = preload("res://lineup_view.gd").new()
	add_child(lineup_view)
	lineup_view.build(self)
	coach_view = preload("res://coach_view.gd").new()
	add_child(coach_view)
	coach_view.build(self)
	rival_view = preload("res://rival_view.gd").new()
	add_child(rival_view)
	rival_view.build(self)
	settings_popup = preload("res://settings_popup.gd").new()
	add_child(settings_popup)
	settings_popup.build(self)

	# left column: roster + log
	var left := VBoxContainer.new()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left.size_flags_stretch_ratio = 1.45
	left.add_theme_constant_override("separation", 14)
	body.add_child(left)

	var roster_panel := _panel()
	roster_panel.size_flags_vertical = Control.SIZE_EXPAND_FILL
	left.add_child(roster_panel)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 0)
	roster_panel.add_child(rv)
	var rhead := HBoxContainer.new()
	rhead.add_theme_constant_override("separation", 8)
	var rhead_pad := _pad(rhead, 12, 8)
	rv.add_child(rhead_pad)
	var h2 := _label("선수단", 22, INK, title_font)
	h2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	rhead.add_child(h2)
	for g in [["pitcher", "투수"], ["hitter", "야수"]]:
		var gb := _toggle(g[1], _set_group.bind(g[0]))
		rhead.add_child(gb)
		group_buttons[g[0]] = gb
	all_auto_button = _toggle("전원 자동", _on_all_auto)
	all_auto_button.tooltip_text = "모든 선수의 훈련을 수석코치에게 맡깁니다. 끄면 이번 주 훈련이 각자의 계획으로 남습니다."
	rhead.add_child(all_auto_button)
	rv.add_child(_rule())
	header_row = HBoxContainer.new()
	header_row.add_theme_constant_override("separation", 6)
	rv.add_child(_pad(header_row, 12, 6))
	rv.add_child(_rule())
	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	rv.add_child(scroll)
	roster_box = VBoxContainer.new()
	roster_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	roster_box.add_theme_constant_override("separation", 0)
	scroll.add_child(roster_box)

	var log_panel := _panel()
	log_panel.custom_minimum_size.y = 150
	left.add_child(log_panel)
	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 0)
	log_panel.add_child(lv)
	lv.add_child(_pad(_label("이번 주 소식", 18, INK, title_font), 12, 6))
	lv.add_child(_rule())
	log_text = RichTextLabel.new()
	log_text.bbcode_enabled = true
	log_text.scroll_following = true
	log_text.size_flags_vertical = Control.SIZE_EXPAND_FILL
	log_text.add_theme_font_override("bold_font", bold_font)
	lv.add_child(log_text)

	# right column: detail
	var right := _panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	body.add_child(right)
	var dv := VBoxContainer.new()
	dv.add_theme_constant_override("separation", 0)
	var inset := _pad(dv, 1, 1)
	right.add_child(inset)
	var who_row := HBoxContainer.new()
	who_row.add_theme_constant_override("separation", 12)
	dv.add_child(_pad(who_row, 14, 10))
	var frame := PanelContainer.new()
	frame.add_theme_stylebox_override("panel", _box(SEL, LINE, 8, 2, 1))
	who_row.add_child(frame)
	detail_portrait = Portrait.new()
	detail_portrait.custom_minimum_size = Vector2(72, 72)
	frame.add_child(detail_portrait)
	var who := VBoxContainer.new()
	who.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	who.add_theme_constant_override("separation", 0)
	who_row.add_child(who)
	detail_name = _label("", 28, INK, title_font)
	who.add_child(detail_name)
	detail_info = _label("", 14, MUTED)
	who.add_child(detail_info)
	tabs = TabContainer.new()
	tabs.size_flags_vertical = Control.SIZE_EXPAND_FILL
	tabs.tab_changed.connect(func(i): tab_index = i)
	dv.add_child(tabs)

	# intro / new-game flow, drawn over everything else
	intro = preload("res://intro.gd").new()
	add_child(intro)
	intro.build(self)
	# first-play tips, above every popup
	tutorial = preload("res://tutorial.gd").new()
	add_child(tutorial)
	tutorial.build(self)


func _toggle(text: String, cb: Callable, on_dark := false) -> Button:
	var b := Button.new()
	b.text = text
	b.toggle_mode = true
	b.custom_minimum_size = Vector2(64, 34)
	var off_bg := Color(1, 1, 1, 0.12) if on_dark else BG
	var off_line := Color(1, 1, 1, 0.3) if on_dark else LINE
	var on_bg := HI if on_dark else GRASS
	b.add_theme_stylebox_override("normal", _box(off_bg, off_line, 6, 6, 1))
	b.add_theme_stylebox_override("hover", _box(off_bg.lightened(0.1), off_line, 6, 6, 1))
	b.add_theme_stylebox_override("pressed", _box(on_bg, on_bg, 6, 6, 1))
	b.add_theme_stylebox_override("hover_pressed", _box(on_bg, on_bg, 6, 6, 1))
	b.add_theme_stylebox_override("focus", _box(Color.TRANSPARENT, HI, 6, 6, 2))
	var off_fg := Color("#f6f1e6") if on_dark else INK
	var on_fg := INK if on_dark else Color.WHITE
	for st in ["font_color", "font_hover_color", "font_focus_color"]:
		b.add_theme_color_override(st, off_fg)
	b.add_theme_color_override("font_pressed_color", on_fg)
	b.add_theme_color_override("font_hover_pressed_color", on_fg)
	b.add_theme_font_override("font", bold_font)
	b.pressed.connect(cb)
	return b


func _panel() -> PanelContainer:
	var p := PanelContainer.new()
	var s := _box(CARD, LINE, 12, 0, 1)
	p.add_theme_stylebox_override("panel", s)
	return p


func _pad(c: Control, h: int, v: int) -> MarginContainer:
	var m := MarginContainer.new()
	m.add_theme_constant_override("margin_left", h)
	m.add_theme_constant_override("margin_right", h)
	m.add_theme_constant_override("margin_top", v)
	m.add_theme_constant_override("margin_bottom", v)
	m.add_child(c)
	return m


func _rule() -> ColorRect:
	var r := ColorRect.new()
	r.color = LINE
	r.custom_minimum_size.y = 1
	return r


# ---------------------------------------------------------------- render
func _players() -> Array:
	var out := []
	for p in state.get("roster", []):
		if p["is_pitcher"] == (group == "pitcher"):
			out.append(p)
	return out


func _find(id: String) -> Dictionary:
	for p in state.get("roster", []):
		if p["id"] == id:
			return p
	return {}


func _render() -> void:
	if state.is_empty():
		return
	school_label.text = "%s 야구부" % state["school"]
	week_label.text = "%d년 %s · %s" % [state["year"], state["month"], state["label"]]
	if state.get("ironman", false):
		week_label.text += " · 아이언맨"
	for g in group_buttons:
		group_buttons[g].button_pressed = (g == group)
	all_auto_button.button_pressed = state["roster"].all(func(p): return p["auto"])
	for v in view_buttons:
		view_buttons[v].button_pressed = {"home": home_view, "roster": roster_view, "season": season_view, "scout": scout_view,
			"transfer": transfer_view}[v].visible
	_render_timeline()
	if home_view.visible:
		home_view.refresh()
	if season_view.visible:
		season_view.refresh()
	if scout_view.visible:
		scout_view.refresh()
	if transfer_view.visible:
		transfer_view.refresh()
	var players := _players()
	if _find(selected_id).is_empty() or _find(selected_id)["is_pitcher"] != (group == "pitcher"):
		selected_id = players[0]["id"] if players.size() else ""
	_render_roster(players)
	_render_detail()


func _render_timeline() -> void:
	for c in timeline.get_children():
		c.queue_free()
	for s in schedule:
		var cell := ColorRect.new()
		var now: bool = s["week"] == state["week"]
		cell.color = HI if now else Color(season_view.PHASE_COLOR.get(s["phase"], "#8d8478"))
		if s["week"] < state["week"]:
			cell.color = cell.color.darkened(0.45)
		cell.custom_minimum_size = Vector2(0, 12 if now else 8)
		cell.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		cell.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		cell.tooltip_text = "%s · %s" % [s["month"], s["label"]]
		timeline.add_child(cell)


func _render_roster(players: Array) -> void:
	for c in header_row.get_children():
		c.queue_free()
	var cols: Array = PITCHER_COLS if group == "pitcher" else HITTER_COLS
	for col in cols:
		var l := _label(col[0], 13, MUTED, bold_font, col[1])
		if col[1] == 0:
			l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		header_row.add_child(l)
	for c in roster_box.get_children():
		c.queue_free()
	for p in players:
		roster_box.add_child(_row(p))


func _row(p: Dictionary) -> Control:
	var on: bool = p["id"] == selected_id
	var row := PanelContainer.new()
	row.add_theme_stylebox_override("panel", _box(SEL if on else Color.TRANSPARENT, Color.TRANSPARENT, 0, 0))
	row.mouse_filter = Control.MOUSE_FILTER_STOP
	row.gui_input.connect(_on_row_input.bind(p["id"]))
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	row.add_child(v)
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 6)
	v.add_child(_pad(h, 12, 5))
	v.add_child(_rule())
	if on:
		var bar := ColorRect.new()
		bar.color = DIRT
		bar.custom_minimum_size.x = 4
		bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
		row.add_child(bar)
		bar.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	var d: Dictionary = last_deltas.get(p["id"], {})
	var face := Portrait.new()
	face.custom_minimum_size = Vector2(30, 30)
	face.set_look(p["look"])
	h.add_child(face)
	h.add_child(_label(p["name"], 15, INK, bold_font, 96))
	h.add_child(_label("%d" % p["grade"], 15, INK, null, 40))
	if p["is_pitcher"]:
		h.add_child(_label("좌" if p["throws"] == "L" else "우", 15, INK, null, 30))
		h.add_child(_stat_cell(p["velocity"], d.get("velocity", 0.0), 50))
		for k in ["stuff", "control", "stamina"]:
			h.add_child(_stat_cell(p[k], d.get(k, 0.0), 44))
		var best := _best_pitch(p)
		h.add_child(_label("-" if best.is_empty() else "%s %d" % [PITCH_KO[best[0]], best[1]], 15, INK, null, 108))
	else:
		h.add_child(_label(POS_KO.get(p["position"], p["position"]), 15, INK, null, 44))
		for k in ["contact", "power", "eye", "speed", "fielding"]:
			h.add_child(_stat_cell(p[k], d.get(k, 0.0), 44))
	var fat := _label("%d" % roundi(p["fatigue"]), 15, WARN if p["fatigue"] > 55 else INK, bold_font if p["fatigue"] > 55 else null, 44)
	h.add_child(fat)
	var opt := _plan_option(p)
	opt.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	if p["auto"]:   # "자동" is selected; muted so the coach's pick never looks like the manager's own
		for st in ["font_color", "font_hover_color", "font_focus_color"]:
			opt.add_theme_color_override(st, MUTED)
	h.add_child(opt)
	return row


func _stat_cell(v: float, delta: float, width: int) -> Control:
	var box := HBoxContainer.new()
	box.custom_minimum_size.x = width
	box.add_theme_constant_override("separation", 1)
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	box.add_child(_label("%d" % floori(v), 15))
	if delta >= 0.5:
		box.add_child(_label("↑", 13, UP, bold_font))
	return box


func _best_pitch(p: Dictionary) -> Array:
	var best := []
	for k in p["pitches"]:
		if best.is_empty() or p["pitches"][k] > best[1]:
			best = [k, p["pitches"][k]]
	return best


func _drill_short(key: String) -> String:
	return String(state["drills"][key]).split(":")[0]


func _plan_option(p: Dictionary) -> OptionButton:
	var opt := OptionButton.new()
	opt.fit_to_longest_item = false
	opt.custom_minimum_size.x = 160
	opt.add_theme_font_override("font", body_font)
	var keys := ["auto"]
	var drills: Array = state["pitcher_drills"] if p["is_pitcher"] else state["hitter_drills"]
	for k in drills:
		if k == "pitch":
			keys.append("pitch:")
			for pk in PITCH_KO:
				keys.append("pitch:" + pk)
		elif k == "fielding":
			keys.append(k)
			for pos in FIELD_POS:   # 부포지션 수비 연습
				if pos != p["position"]:
					keys.append("fielding:" + pos)
		else:
			keys.append(k)
	var plan: Dictionary = p["plan"]
	var current: String = plan["focus"]
	if current == "pitch":
		current = "pitch:" + ("" if plan["pitch"] == null else str(plan["pitch"]))
	elif current == "fielding" and plan.get("position") != null and plan["position"] != p["position"]:
		current = "fielding:" + str(plan["position"])
	var coach_pick := _plan_text(p, current)
	for i in keys.size():
		var k: String = keys[i]
		var text := ""
		if k == "auto":
			text = "자동 · " + coach_pick if p["auto"] else "자동 (코치에게 맡김)"
		elif k == "pitch:":
			text = "변화구: 코치에게 맡김"
		elif k.begins_with("pitch:"):
			var pk := k.substr(6)
			text = "변화구: " + PITCH_KO[pk] + ("" if p["pitches"].has(pk) else " (신규)")
		elif k.begins_with("fielding:"):
			var pos := k.substr(9)
			text = "부포지션 수비: " + POS_KO[pos] + ("" if p.get("sub_fielding", {}).has(pos) else " (신규)")
		else:
			text = _drill_short(k)
		opt.add_item(text, i)
		opt.set_item_metadata(i, k)
		if k == ("auto" if p["auto"] else current):
			opt.select(i)
	opt.item_selected.connect(_on_plan_selected.bind(p["id"], opt))
	return opt


## The drill name as the menu shows it, for the coach's current pick.
func _plan_text(p: Dictionary, current: String) -> String:
	if current.begins_with("pitch:"):
		var pk := current.substr(6)
		return "변화구" if pk == "" else "변화구: " + PITCH_KO[pk]
	if current.begins_with("fielding:"):
		return "부포지션 수비: " + POS_KO[current.substr(9)]
	return _drill_short(current)


func _render_detail() -> void:
	var want := tab_index   # removing pages fires tab_changed, so keep the choice
	for c in tabs.get_children():
		tabs.remove_child(c)
		c.queue_free()
	var p := _find(selected_id)
	if p.is_empty():
		return
	detail_name.text = p["name"]
	detail_portrait.set_look(p["look"])
	var hand := ("좌" if p["throws"] == "L" else "우") + "투" + ("좌" if p["bats"] == "L" else "우") + "타"
	detail_info.text = "%d학년 · %s · %s · %dcm %dkg" % [p["grade"], POS_KO.get(p["position"], p["position"]), hand, roundi(p["height_cm"]), roundi(p["weight_kg"])]
	if p["is_pitcher"]:
		detail_info.text += " · " + ARM_SLOT_KO.get(p.get("arm_slot", ""), "스리쿼터")
	var d: Dictionary = last_deltas.get(p["id"], {})

	var ab := _tab_page("능력치")
	if p["is_pitcher"]:
		ab.add_child(_section("투구"))
		ab.add_child(_bar_row("구속", p["velocity"], 110, 160, d.get("velocity", 0.0), "%d km/h" % floori(p["velocity"])))
		for k in [["stuff", "구위"], ["control", "제구"], ["stamina", "스태미나"]]:
			ab.add_child(_bar_row(k[1], p[k[0]], 0, 100, d.get(k[0], 0.0)))
	ab.add_child(_section("타격·수비"))
	for k in [["contact", "컨택"], ["power", "파워"], ["eye", "선구안"], ["speed", "주력"]]:
		ab.add_child(_bar_row(k[1], p[k[0]], 0, 100, d.get(k[0], 0.0)))
	ab.add_child(_bar_row("수비 (%s)" % POS_KO.get(p["position"], p["position"]), p["fielding"], 0, 100, d.get("fielding", 0.0)))
	var subs: Dictionary = p.get("sub_fielding", {})
	if not subs.is_empty():   # 부포지션: each with its own fielding rating
		ab.add_child(_section("부포지션 수비"))
		for pos in subs:
			ab.add_child(_bar_row(POS_KO.get(pos, pos), subs[pos], 0, 100, 0.0))

	if p["is_pitcher"]:
		var pi := _tab_page("구종")
		pi.add_child(_section("직구 %d km/h" % floori(p["velocity"])))
		if p["pitches"].is_empty():
			pi.add_child(_label("아직 변화구가 없습니다. 훈련에서 새 구종을 골라 보세요.", 14, MUTED))
		var ks: Array = p["pitches"].keys()
		ks.sort_custom(func(a, b): return p["pitches"][a] > p["pitches"][b])
		for k in ks:
			pi.add_child(_bar_row(PITCH_KO[k], p["pitches"][k], 0, 100, d.get("pitch:" + k, 0.0)))

	var bo := _tab_page("체격·상태")
	bo.add_child(_section("체격"))
	bo.add_child(_kv("키", "%.1f cm" % p["height_cm"]))
	bo.add_child(_kv("체중", "%.1f kg" % p["weight_kg"]))
	bo.add_child(_section("컨디션"))
	bo.add_child(_bar_row("피로", p["fatigue"], 0, 100, 0.0, "%d" % roundi(p["fatigue"]), WARN if p["fatigue"] > 55 else DIRT))
	bo.add_child(_bar_row("사기", p["morale"], 0, 100, 0.0))
	bo.add_child(_kv("부상", "없음" if p["injury_weeks"] == 0 else "%d주 결장" % p["injury_weeks"]))
	bo.add_child(_kv("입단 경로", ORIGIN_KO.get(p["origin"], p["origin"])))
	tab_index = clampi(want, 0, tabs.get_tab_count() - 1)
	tabs.current_tab = tab_index


func _tab_page(title: String) -> VBoxContainer:
	var v := VBoxContainer.new()
	v.name = title
	v.add_theme_constant_override("separation", 8)
	tabs.add_child(v)
	return v


func _section(text: String) -> Control:
	var l := _label(text, 14, MUTED, bold_font)
	return _pad(l, 0, 2)


func _kv(k: String, v: String) -> Control:
	var h := HBoxContainer.new()
	h.add_child(_label(k, 15, MUTED, null, 90))
	h.add_child(_label(v, 15, INK, bold_font))
	return h


func _grade(v: float) -> Array:
	var table := [[90, "S", "#c0392b"], [80, "A", "#d35400"], [70, "B", "#b8860b"], [60, "C", "#2e7d32"],
		[50, "D", "#1f6f8b"], [40, "E", "#3f51b5"], [20, "F", "#6b6155"], [0, "G", "#8d8478"]]
	for row in table:
		if v >= row[0]:
			return [row[1], Color(row[2])]
	return ["G", Color("#8d8478")]


func _bar_row(label: String, v: float, lo: float, hi: float, delta := 0.0, shown := "", color := GRASS) -> Control:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 10)
	h.add_child(_label(label, 15, INK, null, 72))
	var track := PanelContainer.new()
	track.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	track.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	track.custom_minimum_size.y = 12
	track.add_theme_stylebox_override("panel", _box(LINE, Color.TRANSPARENT, 6, 0))
	var bar := ProgressBar.new()
	bar.min_value = lo
	bar.max_value = hi
	bar.value = v
	bar.show_percentage = false
	bar.custom_minimum_size.y = 12
	bar.add_theme_stylebox_override("background", _box(LINE, Color.TRANSPARENT, 6, 0))
	bar.add_theme_stylebox_override("fill", _box(color, Color.TRANSPARENT, 6, 0))
	track.add_child(bar)
	h.add_child(track)
	if lo == 0 and hi == 100 and shown == "":
		var g := _grade(v)
		var badge := PanelContainer.new()
		badge.custom_minimum_size = Vector2(26, 0)
		badge.add_theme_stylebox_override("panel", _box(g[1], Color.TRANSPARENT, 4, 2))
		var gl := _label(g[0], 14, Color.WHITE, title_font)
		gl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		badge.add_child(gl)
		h.add_child(badge)
	var num := _label(shown if shown != "" else "%d" % floori(v), 15, INK, bold_font, 70 if shown != "" else 34)
	num.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	h.add_child(num)
	var dl := _label(("+%.1f" % delta) if delta >= 0.05 else "", 13, UP, bold_font, 40)
	h.add_child(dl)
	return h


# ---------------------------------------------------------------- input
func _set_view(v: String) -> void:
	home_view.visible = v == "home"
	roster_view.visible = v == "roster"
	season_view.visible = v == "season"
	scout_view.visible = v == "scout"
	transfer_view.visible = v == "transfer"
	_render()


func _unhandled_key_input(ev: InputEvent) -> void:
	if ev.pressed and not ev.echo and ev.keycode == KEY_S and ev.ctrl_pressed:
		save_popup.open()
		get_viewport().set_input_as_handled()
	elif ev.pressed and not ev.echo and ev.keycode == KEY_SPACE and not result_popup.visible and not save_popup.visible and not ceremony_view.visible and not event_view.is_open() and not settings_popup.visible and not career_view.visible and not coach_view.visible and not lineup_view.visible and not rival_view.visible and not busy:
		_on_advance()
		get_viewport().set_input_as_handled()


func _set_group(g: String) -> void:
	group = g
	tab_index = 0
	_render()


func _on_row_input(ev: InputEvent, id: String) -> void:
	if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
		_select(id)


func _select(id: String) -> void:
	selected_id = id
	_render()


func _on_plan_selected(index: int, id: String, opt: OptionButton) -> void:
	var key: String = opt.get_item_metadata(index)
	if key == "auto":
		_on_auto(id)
		return
	var msg := {"cmd": "assign", "player_id": id, "focus": key, "intensity": "normal"}
	if key.begins_with("pitch:"):
		msg["focus"] = "pitch"
		msg["pitch"] = null if key == "pitch:" else key.substr(6)
	elif key.begins_with("fielding:"):
		msg["focus"] = "fielding"
		msg["position"] = key.substr(9)
	if _call(msg).is_empty():
		return
	var p := _find(id)
	p["plan"] = {"focus": msg["focus"], "intensity": "normal", "pitch": msg.get("pitch"), "position": msg.get("position")}
	p["auto"] = false   # picking from the menu takes the player off auto
	_render()


func _on_auto(id: String) -> void:
	var reply := _call({"cmd": "auto", "player_id": id, "on": true})
	if not reply.is_empty():
		state = reply["state"]
	_render()


func _on_all_auto() -> void:
	var on: bool = not state["roster"].all(func(p): return p["auto"])
	var reply := _call({"cmd": "auto_all", "on": on})
	if not reply.is_empty():
		state = reply["state"]
	_render()


func _on_advance() -> void:
	if busy:
		return
	busy = true
	if not await event_view.confirm_open_decisions():
		busy = false
		return
	var reply: Dictionary
	if watch_games:
		reply = await _advance_watched()
	else:
		reply = _advance()
	busy = false
	_show_week(reply)
	if not reply.is_empty():
		_set_view("home")


## Skip from the season calendar (프로스피식): advance week by week without
## watching until the chosen week comes up. Stops early on a ceremony (draft,
## graduation, freshmen), a new decision, or stove-league news (the window
## opens, a school calls one of our players), so nothing is decided by default.
func _skip_to(target: int) -> void:
	if busy or target <= int(state["week"]):
		return
	busy = true
	if not await event_view.confirm_open_decisions():
		busy = false
		return
	var year: int = state["year"]
	var n := 0
	var reply := {}
	while int(state["week"]) < target and int(state["year"]) == year:
		reply = _advance()
		if reply.is_empty():
			break
		n += 1
		if reply.get("ceremony") != null or reply.get("decisions", []).size() or reply.get("transfer_alerts", []).size() or reply.get("career_news", []).size():
			break
	busy = false
	_log("[color=#1f6f8b][b]▶▶ %d주 진행[/b][/color]" % n)
	_set_view("home")
	if int(state["week"]) < target and not reply.is_empty():
		_show_week(reply)


## Games and tournament results in the week popup; draft day, graduation or
## freshmen arrival on their own screen.
func _show_week(reply: Dictionary) -> void:
	if reply.is_empty():
		return
	if reply.get("ceremony") != null:
		ceremony_view.open(reply["ceremony"])
	elif reply["box"].size() or reply["tournament"] != null:
		result_popup.show_week(reply)
	event_view.show_week(reply)
	if reply.get("career_news", []).size():
		_show_career(reply["career_news"])
	if reply.get("decisions", []).size() or reply.get("notices", []).any(func(n): return n["kind"] == "omen"):
		tutorial.tip("events", true)
	if reply.get("transfer_alerts", []).size():
		tutorial.tip("transfer", true)


## The contract review or job offers, once the week's other screens are closed.
func _show_career(news: Array) -> void:
	await get_tree().process_frame
	while result_popup.visible or ceremony_view.visible or event_view.is_open():
		await get_tree().process_frame
	career_view.open(news)


## Advance one week, watching our games on the in-game screen.
func _advance_watched() -> Dictionary:
	var before := _snapshot()
	var reply := _call({"cmd": "advance", "live": true})
	if not reply.is_empty() and (reply.get("live", false) or reply.get("events", []).size()):
		reply = await game_screen.run(reply)
	return _apply_week(reply, before)


func _advance() -> Dictionary:
	var before := _snapshot()
	return _apply_week(_call({"cmd": "advance"}), before)


func _snapshot() -> Dictionary:
	var before := {"label": state["label"]}
	for p in state["roster"]:
		before[p["id"]] = p
	return before


func _apply_week(reply: Dictionary, before: Dictionary) -> Dictionary:
	var label: String = before["label"]
	if reply.is_empty():
		return {}
	state = reply["state"]
	club = reply.get("club", club)
	decisions = reply.get("decisions", [])
	_update_decision_btn()

	last_deltas = {}
	var lines := []
	var order: Array = _players() + state["roster"].filter(func(q): return q["is_pitcher"] != (group == "pitcher"))
	for p in order:
		var old: Dictionary = before.get(p["id"], {})
		if old.is_empty():
			continue
		var d := {}
		var parts := []
		var keys := ["velocity", "stuff", "control", "stamina"] if p["is_pitcher"] else ["contact", "power", "eye", "speed", "fielding"]
		var names := {"velocity": "구속", "stuff": "구위", "control": "제구", "stamina": "스태미나",
			"contact": "컨택", "power": "파워", "eye": "선구안", "speed": "주력", "fielding": "수비"}
		for k in keys:
			var dv: float = p[k] - old[k]
			d[k] = dv
			if dv >= 0.3:
				parts.append("%s +%.1f" % [names[k], dv])
		for k in p["pitches"]:
			var dv: float = p["pitches"][k] - old["pitches"].get(k, 0.0)
			d["pitch:" + k] = dv
			if dv >= 0.3:
				parts.append("%s +%.1f" % [PITCH_KO[k], dv])
		last_deltas[p["id"]] = d
		if parts.size() and lines.size() < 4:
			lines.append("[b]%s[/b] %s" % [p["name"], ", ".join(parts)])
	_log("[b][color=#b8693a]%s[/color][/b]" % label)
	home_view.news = reply["games"] + reply["news"]
	for g in reply["games"]:
		_log("[color=#1f5c3a][b]경기[/b][/color]  " + g)
	var kinds := {}
	for n in reply.get("notices", []):
		kinds[n["text"]] = n["kind"]
	for n in reply["news"]:
		match kinds.get(n, ""):
			"omen":
				_log("[color=#4a3f6b][b]전조[/b][/color]  [i]" + n + "[/i]")
			"decision":
				_log("[color=#b8693a][b]결정[/b][/color]  " + n)
			"event_result":
				_log("[color=#7a2e1c][b]결과[/b][/color]  " + n)
			_:
				_log("[color=#b23a1e][b]소식[/b][/color]  " + n)
	for l in lines:
		_log("· " + l)
	_render()
	return reply


## After loading a save or starting a new game.
func _on_new_state(new_state: Dictionary, message: String) -> void:
	state = new_state
	last_deltas = {}
	selected_id = ""
	on_events(_call({"cmd": "events"}))
	home_view.news = []
	_set_view("home")
	_log("[b][color=#1f5c3a]%s[/color][/b]" % message)


## A bridge "events" view (club state + open decisions).
func on_events(view: Dictionary) -> void:
	if view.is_empty():
		return
	decisions = view.get("decisions", [])
	club = view.duplicate()
	club.erase("decisions")
	_update_decision_btn()


func _update_decision_btn() -> void:
	decision_btn.visible = decisions.size() > 0
	decision_btn.text = "결정 대기 %d" % decisions.size()


func _log(text: String) -> void:
	log_text.append_text(text + "\n")


# ---------------------------------------------------------------- screenshots (CI / docs)
# godot --path . -- --weeks=3 --group=pitcher --select=1 --tab=1 --shot=out.png
func _run_automation() -> void:
	var args := {}
	for a in OS.get_cmdline_user_args():
		var kv: PackedStringArray = a.trim_prefix("--").split("=", true, 1)
		args[kv[0]] = kv[1] if kv.size() > 1 else ""
	if args.is_empty():
		return
	group = args.get("group", group)
	if args.has("seed") and args.has("start"):   # --start: a new game as the intro makes it (low-ranked school)
		var mgr := {"name": "", "background": "pro", "points": {"coaching": 2, "scouting": 1, "network": 2}}
		state = _call({"cmd": "new", "seed": int(args["seed"]), "manager": mgr})["state"]
	elif args.has("seed"):
		state = _call({"cmd": "new", "seed": int(args["seed"])})["state"]
	_render()
	if args.has("ceremony"):   # --ceremony=draft|graduation|freshmen [--nth=N] [--shot-at=SEC]
		var seen := 0
		for i in 52 * 3:
			var r := _advance()
			var c = r.get("ceremony")
			if c != null and c["kind"] == args["ceremony"]:
				seen += 1
				if seen >= int(args.get("nth", "1")):
					_show_week(r)
					break
		get_tree().create_timer(float(args.get("shot-at", "0.5"))).timeout.connect(_shot.bind(args["shot"]))
		return
	if args.has("lineup"):   # --lineup[=edit|injury] [--weeks=N] [--side=rotation]: the lineup screen
		for i in int(args.get("weeks", "0")):
			_advance()
			result_popup.close()
		lineup_view.open()
		lineup_view.side = args.get("side", "bench")
		if args["lineup"] == "edit":   # move the cleanup hitter to leadoff, then swap in a bench bat at 9th
			lineup_view._move(3, -1)
			lineup_view._move(2, -1)
			lineup_view._toggle_swap(8)
		elif args["lineup"] == "rotation":
			lineup_view._rot_move(1, -1)
		lineup_view._render()
		for i in 8:
			await get_tree().process_frame
		_shot(args["shot"])
		return
	if args.has("coach"):   # --coach [--weeks=N]: the head-coach screen
		for i in int(args.get("weeks", "0")):
			_advance()
			result_popup.close()
		coach_view.open()
		for i in 8:
			await get_tree().process_frame
		_shot(args["shot"])
		return
	if args.has("rival"):   # --rival[=table] [--weeks=N]: the first rival school's panel
		for i in int(args.get("weeks", "0")):
			_advance()
			result_popup.close()
		var rows: Array = state["standings"].values()[0]
		if args["rival"] == "table":   # --rival=table: the standings with their 정보 buttons
			_set_view("season")
			for i in 8:
				await get_tree().process_frame
			_shot(args["shot"])
			return
		rival_view.open(rows.filter(func(r): return not r["is_user"])[0]["id"])
		for i in 8:
			await get_tree().process_frame
		_shot(args["shot"])
		return
	if args.has("ace"):   # --ace: the first week result where the opponent rested its ace
		for i in 52 * 3:
			var r := _advance()
			if r.get("box", []).any(func(b): return b.get("opp_ace_rested") != null):
				_show_week(r)
				break
			result_popup.close()
		for i in 8:
			await get_tree().process_frame
		_shot(args["shot"])
		return
	if args.has("career"):   # --career=review|offers [--take]: the first contract review, or the first job offers
		for i in 52 * 6:
			var r := _advance()
			result_popup.close()
			var news: Array = r.get("career_news", [])
			if news.size() and (args["career"] != "offers" or state["career"]["offers"].size()):
				print("career screen: %d %s" % [state["year"], state["career"]["offers"].size()])
				career_view.open(news)
				if args.has("take"):   # --take: accept the first offer, as its button would
					career_view._take(0)
				break
		for i in 8:
			await get_tree().process_frame
		_shot(args["shot"])
		return
	if args.has("event") or args.has("omen"):
		# --event[=NAME] [--choose=N | --defaulted]: the first decision (of that event), its card,
		# then the result of option N or of leaving it open. --omen: the first omen slip.
		var want: String = args.get("event", "")
		for i in 52 * 3:
			var r := _advance()
			result_popup.close()
			if args.has("omen"):
				if r["notices"].any(func(n): return n["kind"] == "omen" and (want == "" or n["event"] == want)):
					event_view.show_week({"notices": r["notices"].filter(func(n): return n["kind"] == "omen")})
					break
				continue
			var ds: Array = r["decisions"].filter(func(d): return want == "" or d["event"] == want)
			if ds.is_empty():
				continue
			if args.has("defaulted"):
				r = _advance()
				result_popup.close()
				r["decisions"] = []
				r["notices"] = r["notices"].filter(func(n): return n["kind"] == "event_result")
				event_view.show_week(r)
			else:
				event_view.queue.clear()
				event_view.show_week({"decisions": ds})
				if args.has("choose"):
					await get_tree().process_frame
					event_view._option_buttons[int(args["choose"]) - 1].pressed.emit()
			break
		for i in 8:
			await get_tree().process_frame
		_shot(args["shot"])
		return
	if args.has("plan"):   # --plan=ROW:KEY, e.g. 2:pitch:slider, picks it as a click would
		var parts: PackedStringArray = args["plan"].split(":", true, 1)
		var p: Dictionary = _players()[int(parts[0])]
		var opt := _plan_option(p)
		for i in opt.item_count:
			if opt.get_item_metadata(i) == parts[1]:
				_on_plan_selected(i, p["id"], opt)
		opt.free()
	if args.has("manual"):   # --manual=ROW,ROW: take those rows off auto (pick their current drill)
		for r in args["manual"].split(","):
			var mp: Dictionary = _players()[int(r)]
			var mo := _plan_option(mp)
			for i in mo.item_count:
				if mo.get_item_metadata(i) == (("pitch:" + str(mp["plan"]["pitch"] if mp["plan"]["pitch"] != null else "")) if mp["plan"]["focus"] == "pitch" else mp["plan"]["focus"]):
					_on_plan_selected(i, mp["id"], mo)
			mo.free()
	for i in int(args.get("weeks", "0")):
		_advance()
	if args.has("skip-to"):   # --skip-to=WEEK, as the season calendar's skip button
		await _skip_to(int(args["skip-to"]))
	if args.has("watch"):   # --watch [--full] [--ff] [--shot-at=SEC]: open the in-game screen
		game_screen.force_full = args.has("full")
		game_screen.skip_to_stop = args.has("ff")
		game_screen.auto_decide = args.has("auto-decide")
		if args.has("shot-at"):
			get_tree().create_timer(float(args["shot-at"])).timeout.connect(_shot.bind(args["shot"]))
		if args.has("auto-decide"):   # play several watched weeks end to end, then show the result
			for i in int(args.get("weeks-watched", "3")):
				game_screen.skip_to_stop = true
				var r: Dictionary = await _advance_watched()
				result_popup.show_week(r)
			_shot(args["shot"])
			return
		_advance_watched()
		return
	if not args.has("popup"):
		result_popup.close()
	# Old screenshot commands expect the roster; --view=home shows the home screen.
	_set_view("home" if args.get("view", "") == "home" else "roster")
	if args.get("view", "") == "season":
		_set_view("season")
	if args.get("view", "") == "scout":   # --scoutweeks=N: scout automatically for N weeks first
		_set_view("scout")
		if args.has("legends"):
			_call({"cmd": "scout_config", "mark_legends": true})
		for i in int(args.get("scoutweeks", "0")):
			scout_view.refresh()
			scout_view.auto_week()
			_advance()
			result_popup.close()
		scout_view.refresh()
		if args.has("scoutweeks"):      # show a plan for the current week too
			scout_view.auto_week()
			for t in scout_view.data.get("tournaments", []):
				if t["this_week"]:
					scout_view.selected_map = {"kind": "tournament", "item": t}
		if args.has("interview"):      # --interview: meet the first confirmed prospect, promise a spot
			for p in scout_view.data.get("prospects", []):
				if p["stage"] == "confirmed":
					_call({"cmd": "scout_plan", "actions": [{"kind": "interview", "id": p["id"], "offer": ["starter"]}]})
					_advance()
					result_popup.close()
					scout_view.refresh()
					scout_view.selected_prospect = p["id"]
					break
		if args.has("pick"):           # --pick=N selects the N-th prospect
			var ps: Array = scout_view.data.get("prospects", [])
			if int(args["pick"]) < ps.size():
				scout_view.selected_prospect = ps[int(args["pick"])]["id"]
	if args.get("view", "") == "transfer":
		# --tweeks=N: N weeks into the stove league; --tside=market; --tpick=N;
		# --ttalk: talk to the picked player (first promise) and play that week
		_set_view("transfer")
		if args.has("tweeks"):
			while int(state["week"]) < int(transfer_view.data.get("first_week", 30)) + int(args["tweeks"]):
				_advance()
				result_popup.close()
		transfer_view.side = args.get("tside", "mine")
		transfer_view.refresh()
		var rows: Array = transfer_view._rows()
		var pick := int(args.get("tpick", "0"))
		if pick < rows.size():
			transfer_view.selected = rows[pick]["id"]
			if args.has("ttalk"):
				var keys: Array = transfer_view.data["promises_keep" if transfer_view.side == "mine" else "promises_recruit"].keys()
				_call({"cmd": "transfer_plan", "actions": [{"kind": "interview", "id": rows[pick]["id"], "offer": [keys[0]]}]})
				_advance()
				result_popup.close()
		transfer_view.refresh()
		if args.has("toffer"):        # tick a promise box, as before a talk
			transfer_view.offer = {args["toffer"]: true}
			transfer_view._render()
	if args.has("save"):
		_call({"cmd": "save", "slot": args["save"]})
	if args.has("load"):
		save_popup._load(args["load"])
	if args.has("settings"):
		settings_popup.open()
	if args.has("saves"):
		save_popup.open()
	elif save_popup.visible:
		save_popup.hide()
	var players := _players()
	var idx := int(args.get("select", "0"))
	if idx < players.size():
		selected_id = players[idx]["id"]
	tab_index = int(args.get("tab", "0"))
	_render()
	if args.has("shot"):
		for i in 8:
			await get_tree().process_frame
		_shot(args["shot"])


func _shot(path: String) -> void:
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(path)
	get_tree().quit()
