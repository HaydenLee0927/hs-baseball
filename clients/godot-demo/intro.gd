extends Control
## Intro and new-game flow, drawn over the main screen:
##     title -> choose a school (origin cards) -> appointment scene
##     -> first meeting with the squad -> first goal -> the season starts
##
## All text and choices come from the engine (`origins`, `intro` commands of
## hsb.bridge, see hsb/origins.py), so a different start system only changes
## the Python side. Screenshots: godot --path . -- --intro=choose|appoint|squad|goal
## [--origin=rural] [--line=N] --shot=out.png

const EMBLEM := {"fallen": Color("#8a6a2e"), "new": Color("#2a6fb0"), "rural": Color("#5b7f2a")}

var m   # main.gd
var backdrop: Backdrop
var page: Control           # the current step's content
var cards := []
var chosen := ""
var school_edit: LineEdit
var seed_edit: LineEdit
var ironman_box: CheckBox
var data := {}              # reply of the "intro" command
var lines := []             # [{speaker, text, focus}] of the current scene
var line_i := 0
var on_lines_done: Callable
var speaker_label: Label
var text_label: Label
var figures := {}           # player id or "principal" -> Figure
var _tween: Tween


func build(main) -> void:
	m = main
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	backdrop = Backdrop.new()
	backdrop.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(backdrop)
	hide()


## Called once at startup. Returns without showing anything when screenshot
## automation runs for another screen.
func start(has_saves: bool) -> void:
	var args := {}
	for a in OS.get_cmdline_user_args():
		var kv: PackedStringArray = a.trim_prefix("--").split("=", true, 1)
		args[kv[0]] = kv[1] if kv.size() > 1 else ""
	if not args.has("intro"):
		if args.is_empty():
			show_title(has_saves)
		return
	var step: String = args["intro"]
	if step == "title":
		show_title(has_saves)
		return
	show_choose()
	if args.has("origin"):
		_choose(args["origin"])
	seed_edit.text = args.get("seed", "")
	if step == "choose":
		return
	_begin()
	if step == "squad":
		show_squad()
	elif step == "goal":
		show_goal()
	for i in int(args.get("line", "0")):
		_next_line()
	if _tween:
		_tween.kill()
	if text_label:
		text_label.visible_ratio = 1.0


# ---------------------------------------------------------------- steps
func show_title(has_saves: bool) -> void:
	_clear("title")
	var v := _center_column(Vector2(0, 0))
	var t: Label = m._label("고교야구 키우기", 76, Color("#fff6e0"), m.title_font)
	t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	t.add_theme_constant_override("outline_size", 12)
	t.add_theme_color_override("font_outline_color", Color("#3a2430"))
	v.add_child(t)
	var sub: Label = m._label("감독이 되어, 이름 없는 야구부를 전국 무대로.", 20, Color("#fff6e0"))
	sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	sub.add_theme_constant_override("outline_size", 6)
	sub.add_theme_color_override("font_outline_color", Color("#3a2430"))
	v.add_child(sub)
	v.add_child(_gap(36))
	var nb: Button = m._button("새 게임", m.HI, m.INK, show_choose)
	nb.custom_minimum_size = Vector2(260, 52)
	v.add_child(nb)
	if has_saves:
		v.add_child(m._button("이어하기", Color("#fff6e0"), m.INK, func():
			hide()
			m.save_popup.open("이어하기")))
	nb.grab_focus.call_deferred()
	show()


func show_choose() -> void:
	_clear("ground")
	var reply: Dictionary = m._call({"cmd": "origins"})
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 14)
	var outer: MarginContainer = m._pad(v, 40, 26)
	outer.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	page.add_child(outer)
	var h: Label = m._label("어떤 학교로 부임할까?", 34, Color("#fff6e0"), m.title_font)
	h.add_theme_constant_override("outline_size", 8)
	h.add_theme_color_override("font_outline_color", Color("#3a2430"))
	v.add_child(h)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 16)
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(row)
	cards = []
	for c in reply.get("cards", []):
		var card := _card(c)
		row.add_child(card)
		cards.append([c["id"], card, c])

	var foot := PanelContainer.new()
	foot.add_theme_stylebox_override("panel", m._box(m.CARD, m.LINE, 10, 14, 1))
	v.add_child(foot)
	var f := HBoxContainer.new()
	f.add_theme_constant_override("separation", 12)
	foot.add_child(f)
	f.add_child(m._label("학교 이름", 15, m.MUTED))
	school_edit = LineEdit.new()
	school_edit.custom_minimum_size = Vector2(160, 0)
	school_edit.max_length = 8
	f.add_child(school_edit)
	f.add_child(m._label("세계 번호", 15, m.MUTED))
	seed_edit = LineEdit.new()
	seed_edit.placeholder_text = "비우면 무작위"
	seed_edit.custom_minimum_size = Vector2(130, 0)
	seed_edit.tooltip_text = "같은 번호면 전설 유망주가 같은 중학교, 같은 해에 나옵니다. 고른 학교와는 상관없습니다."
	f.add_child(seed_edit)
	ironman_box = CheckBox.new()
	ironman_box.text = "아이언맨"
	ironman_box.tooltip_text = "저장 1칸, 매주 자동 저장, 불러오기 없음"
	for st in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		ironman_box.add_theme_color_override(st, m.INK)
	ironman_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	f.add_child(ironman_box)
	f.add_child(m._button("뒤로", m.SEL, m.INK, func(): show_title(not m._call({"cmd": "saves"}).get("slots", {}).is_empty())))
	var go: Button = m._button("이 학교로 부임하기  ▶", m.GRASS, Color.WHITE, _begin)
	go.name = "Go"
	f.add_child(go)
	if not cards.is_empty():
		_choose(cards[0][0])
	show()


func _card(c: Dictionary) -> Control:
	var b := PanelContainer.new()
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.size_flags_stretch_ratio = 1.0
	b.mouse_filter = Control.MOUSE_FILTER_STOP
	b.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	b.gui_input.connect(func(ev):
		if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
			_choose(c["id"]))
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	b.add_child(v)
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 12)
	top.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(top)
	var em := Emblem.new()
	em.color = EMBLEM.get(c["id"], m.GRASS)
	em.letter = String(c["school"]).left(1)
	em.custom_minimum_size = Vector2(64, 72)
	top.add_child(em)
	var tv := VBoxContainer.new()
	tv.add_theme_constant_override("separation", 0)
	tv.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	tv.mouse_filter = Control.MOUSE_FILTER_IGNORE
	top.add_child(tv)
	tv.add_child(m._label(c["name"], 30, m.INK, m.title_font))
	tv.add_child(m._label("%s · %s" % [c["school"], c["region"]], 14, m.MUTED))
	var tag: Label = m._label(c["tagline"], 16, m.DIRT, m.bold_font)
	tag.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(tag)
	v.add_child(m._rule())
	for fact in c["facts"]:
		var l: Label = m._label("·  " + fact, 15)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		v.add_child(l)
	var sp := Control.new()
	sp.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sp.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(sp)
	var gp := PanelContainer.new()
	gp.add_theme_stylebox_override("panel", m._box(m.SEL, Color.TRANSPARENT, 8, 10))
	gp.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(gp)
	var gv := VBoxContainer.new()
	gv.add_theme_constant_override("separation", 2)
	gv.mouse_filter = Control.MOUSE_FILTER_IGNORE
	gp.add_child(gv)
	gv.add_child(m._label("첫 목표", 13, m.MUTED, m.bold_font))
	var gl: Label = m._label(c["goal"], 15, m.INK, m.bold_font)
	gl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	gv.add_child(gl)
	for n in _all(v):
		if n is Control:
			n.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return b


func _choose(id: String) -> void:
	chosen = id
	for c in cards:
		var on: bool = c[0] == id
		c[1].add_theme_stylebox_override("panel", m._box(m.CARD, m.HI if on else m.LINE, 12, 20, 5 if on else 2))
		c[1].modulate = Color.WHITE if on else Color(0.9, 0.9, 0.9)
		if on:
			school_edit.text = c[2]["school"]


func _begin() -> void:
	var msg := {"cmd": "new", "origin": chosen, "school_name": school_edit.text,
		"ironman": ironman_box.button_pressed}
	if seed_edit.text.strip_edges().is_valid_int():
		msg["seed"] = int(seed_edit.text)
	var reply: Dictionary = m._call(msg)
	if reply.is_empty():
		return
	m._on_new_state(reply["state"], "%s 감독으로 부임했습니다%s." % [reply["state"]["school"],
		" (아이언맨)" if ironman_box.button_pressed else ""])
	data = m._call({"cmd": "intro"})
	show_appointment()


func show_appointment() -> void:
	_clear("school")
	figures = {}
	var stage := _stage()
	var principal := Figure.new().setup(data["principal_look"], "suit")
	principal.size = Vector2(32 * 4, 80 * 4)
	principal.position = Vector2(stage.size.x / 2 - 64, 140)
	stage.add_child(principal)
	figures["principal"] = principal
	var ls := []
	for l in data["appointment"]:
		ls.append({"speaker": l["speaker"], "text": l["text"], "focus": "principal" if l["speaker"] != "" else ""})
	_dialogue(ls, show_squad)


func show_squad() -> void:
	_clear("ground")
	figures = {}
	var stage := _stage()
	var front_ids := []
	for s in data["squad"]:
		front_ids.append(s["id"])
	# everyone else in a two-row team photo, the three who speak in front
	var others := []
	for p in m.state["roster"]:
		if not front_ids.has(p["id"]):
			others.append(p)
	var per_row := ceili(others.size() / 2.0)
	for i in others.size():
		var r := i / per_row
		var k := i % per_row
		var f := Figure.new().setup(others[i]["look"])
		f.size = Vector2(64, 160)
		var w := per_row * 50.0
		f.position = Vector2(stage.size.x / 2 - w / 2 + k * 50 + (25 if r == 1 else 0), 70 + r * 70)
		f.modulate = Color(0.82, 0.82, 0.82) if r == 0 else Color(0.92, 0.92, 0.92)
		stage.add_child(f)
		figures[others[i]["id"]] = f
	for j in data["squad"].size():
		var s: Dictionary = data["squad"][j]
		var p: Dictionary = m._find(s["id"])
		var f := Figure.new().setup(p.get("look", {}))
		f.size = Vector2(96, 240)
		f.position = Vector2(stage.size.x / 2 - 200 + j * 160, 210)
		stage.add_child(f)
		figures[s["id"]] = f
		var tag := PanelContainer.new()
		tag.add_theme_stylebox_override("panel", m._box(m.INK, Color.TRANSPARENT, 6, 6))
		tag.position = f.position + Vector2(-12, 246)
		tag.custom_minimum_size.x = 120
		var tl: Label = m._label("%s  %s" % [s["role"], p.get("name", "")], 14, Color("#fff6e0"), m.bold_font)
		tl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		tag.add_child(tl)
		stage.add_child(tag)
	var ls := [{"speaker": "", "text": "%s 야구부, 부원 %d명. 운동장에 모두 모였다." % [data["school"], m.state["roster"].size()], "focus": ""}]
	for s in data["squad"]:
		ls.append({"speaker": "%s (%s)" % [m._find(s["id"]).get("name", ""), s["role"]], "text": s["line"], "focus": s["id"]})
	_dialogue(ls, show_goal)


func show_goal() -> void:
	_clear("ground")
	var g: Dictionary = data.get("goal", {})
	var v := _center_column(Vector2(560, 0))
	var panel: PanelContainer = m._panel()
	v.add_child(panel)
	var pv := VBoxContainer.new()
	pv.add_theme_constant_override("separation", 10)
	panel.add_child(m._pad(pv, 28, 22))
	pv.add_child(m._label("첫 목표", 16, m.DIRT, m.bold_font))
	var gl: Label = m._label(g.get("text", ""), 28, m.INK, m.title_font)
	gl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	pv.add_child(gl)
	pv.add_child(m._label("기한: %s까지" % g.get("deadline", ""), 15, m.MUTED))
	pv.add_child(m._rule())
	var note: Label = m._label("못 이뤄도 해고되지는 않는다. 다만 학교도, 선수들도 지켜보고 있다.", 15, m.MUTED)
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	pv.add_child(note)
	var go: Button = m._button("첫 주 시작하기  ▶", m.HI, m.INK, func():
		hide()
		m._log("[b]첫 목표[/b]  %s (%s까지)" % [g.get("text", ""), g.get("deadline", "")]))
	pv.add_child(go)
	go.grab_focus.call_deferred()


# ---------------------------------------------------------------- dialogue
func _dialogue(ls: Array, done: Callable) -> void:
	lines = ls
	line_i = 0
	on_lines_done = done
	var box := PanelContainer.new()
	box.add_theme_stylebox_override("panel", m._box(Color(0.11, 0.09, 0.08, 0.92), Color("#fff6e0"), 10, 18, 2))
	box.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	box.offset_top = -170
	box.offset_bottom = -24
	box.offset_left = 120
	box.offset_right = -120
	page.add_child(box)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 6)
	box.add_child(v)
	speaker_label = m._label("", 18, m.HI, m.bold_font)
	v.add_child(speaker_label)
	text_label = m._label("", 20, Color("#fff6e0"))
	text_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	text_label.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(text_label)
	var hint := HBoxContainer.new()
	v.add_child(hint)
	var hl: Label = m._label("클릭 또는 Space  ▶", 13, Color(1, 1, 1, 0.55))
	hl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	hint.add_child(hl)
	var skip: Button = m._button("건너뛰기", Color.TRANSPARENT, Color("#fff6e0"), func(): on_lines_done.call())
	skip.custom_minimum_size = Vector2(0, 30)
	skip.focus_mode = Control.FOCUS_NONE
	hint.add_child(skip)
	_show_line()


func _show_line() -> void:
	var l: Dictionary = lines[line_i]
	speaker_label.text = l["speaker"] if l["speaker"] != "" else " "
	text_label.text = l["text"]
	text_label.add_theme_color_override("font_color", Color("#fff6e0") if l["speaker"] != "" else Color("#d9cfbf"))
	for id in figures:
		var on: bool = l["focus"] == "" or l["focus"] == id
		figures[id].self_modulate = Color.WHITE if on else Color(0.55, 0.55, 0.6)
	text_label.visible_ratio = 0.0
	if _tween:
		_tween.kill()
	_tween = create_tween()
	_tween.tween_property(text_label, "visible_ratio", 1.0, 0.025 * l["text"].length())


func _next_line() -> void:
	if lines.is_empty():
		return
	if text_label.visible_ratio < 1.0:      # first press finishes the line
		_tween.kill()
		text_label.visible_ratio = 1.0
		return
	line_i += 1
	if line_i >= lines.size():
		lines = []
		on_lines_done.call()
	else:
		_show_line()


func _gui_input(ev: InputEvent) -> void:
	if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
		_next_line()


func _unhandled_key_input(ev: InputEvent) -> void:
	if not visible:
		return
	if ev.pressed and not ev.echo and ev.keycode in [KEY_SPACE, KEY_ENTER, KEY_KP_ENTER] and not lines.is_empty():
		_next_line()
	get_viewport().set_input_as_handled()   # keep the main screen's shortcuts off while the intro shows


# ---------------------------------------------------------------- helpers
func _clear(scene: String) -> void:
	lines = []
	text_label = null
	backdrop.scene = scene
	backdrop.queue_redraw()
	if page:
		page.queue_free()
	page = Control.new()
	page.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	page.mouse_filter = Control.MOUSE_FILTER_PASS
	add_child(page)


func _stage() -> Control:
	var stage := Control.new()
	stage.mouse_filter = Control.MOUSE_FILTER_IGNORE
	stage.size = get_viewport_rect().size
	page.add_child(stage)
	return stage


func _center_column(min_size: Vector2) -> VBoxContainer:
	var c := CenterContainer.new()
	c.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	c.mouse_filter = Control.MOUSE_FILTER_PASS
	page.add_child(c)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 12)
	v.custom_minimum_size = min_size
	c.add_child(v)
	return v


func _gap(h: int) -> Control:
	var c := Control.new()
	c.custom_minimum_size.y = h
	return c


func _all(n: Node) -> Array:
	var out := [n]
	for c in n.get_children():
		out += _all(c)
	return out


## Pixel-art placeholder backgrounds, drawn in 4x4 screen-pixel blocks.
class Backdrop extends Control:
	const SKY := [Color("#f2b36b"), Color("#e8895a"), Color("#b8604e"), Color("#6e4a5e")]
	var scene := "title"

	func _init() -> void:
		mouse_filter = Control.MOUSE_FILTER_IGNORE

	func _draw() -> void:
		var w := size.x
		var h := size.y
		var horizon := h * 0.52
		# sky in flat bands (sunset)
		var bands := 12
		var band := horizon / bands
		for i in bands:   # top (dusk) to horizon (sunset), in flat pixel-art bands
			var t := float(i) / (bands - 1) * (SKY.size() - 1)
			var k := mini(int(t), SKY.size() - 2)
			draw_rect(Rect2(0, i * band, w, band + 1), SKY[SKY.size() - 1 - k].lerp(SKY[SKY.size() - 2 - k], t - k))
		draw_circle(Vector2(w * 0.72, horizon - 40), 46, Color("#ffe2a0"))
		# far hills
		for i in range(0, int(w), 8):
			var y := horizon - 30 - 18 * sin(i * 0.006) - 10 * sin(i * 0.017)
			draw_rect(Rect2(i, y, 8, horizon - y), Color("#5a4258"))
		if scene == "school":
			_school(w, horizon)
		# outfield grass, then the infield dirt
		draw_rect(Rect2(0, horizon, w, h - horizon), Color("#3f7a3a"))
		for i in range(0, int(w), 32):
			draw_rect(Rect2(i, horizon, 16, h - horizon), Color("#447f3e"))
		var dirt_top := horizon + (h - horizon) * 0.35
		draw_rect(Rect2(0, dirt_top, w, h - dirt_top), Color("#b8693a"))
		draw_rect(Rect2(0, dirt_top, w, 4), Color("#9c5530"))
		if scene != "school":
			_fence(w, horizon)
		draw_rect(Rect2(0, 0, w, h), Color(0, 0, 0, 0.12 if scene == "title" else 0.22))

	func _school(w: float, horizon: float) -> void:
		var bx := w * 0.18
		var bw := w * 0.64
		var top := horizon - 210
		draw_rect(Rect2(bx, top, bw, horizon - top), Color("#e9dcc4"))
		draw_rect(Rect2(bx, top, bw, 12), Color("#9c8f7a"))
		draw_rect(Rect2(w / 2 - 50, top - 46, 100, 46), Color("#e9dcc4"))
		draw_circle(Vector2(w / 2, top - 22), 14, Color("#fff6e0"))
		for fl in 3:
			for k in range(0, int(bw) - 40, 56):
				draw_rect(Rect2(bx + 24 + k, top + 30 + fl * 58, 32, 30), Color("#6f8fa8"))

	func _fence(w: float, horizon: float) -> void:
		var y0 := horizon - 70
		draw_rect(Rect2(0, y0, w, 4), Color("#3a3a3a"))
		for x in range(0, int(w), 24):
			draw_rect(Rect2(x, y0, 2, 70), Color(0.2, 0.2, 0.2, 0.6))
		for y in range(int(y0), int(horizon), 12):
			draw_rect(Rect2(0, y, w, 1), Color(0.2, 0.2, 0.2, 0.35))
		for x in [w * 0.12, w * 0.88]:   # light towers
			draw_rect(Rect2(x - 3, horizon - 260, 6, 190), Color("#3a3a3a"))
			draw_rect(Rect2(x - 28, horizon - 280, 56, 24), Color("#3a3a3a"))
			for k in 4:
				draw_rect(Rect2(x - 24 + k * 13, horizon - 276, 9, 16), Color("#fff3c4"))


## A school crest placeholder: shield in the card's colour with one letter.
class Emblem extends Control:
	var color := Color.DARK_GREEN
	var letter := ""

	func _init() -> void:
		mouse_filter = Control.MOUSE_FILTER_IGNORE

	func _draw() -> void:
		var w := size.x
		var h := size.y
		var pts := PackedVector2Array([Vector2(0, 0), Vector2(w, 0), Vector2(w, h * 0.6),
			Vector2(w / 2, h), Vector2(0, h * 0.6)])
		draw_colored_polygon(pts, color)
		var inner := PackedVector2Array()
		for p in pts:
			inner.append(Vector2(w / 2, h / 2) + (p - Vector2(w / 2, h / 2)) * 0.82)
		draw_polyline(inner + PackedVector2Array([inner[0]]), Color("#fff6e0"), 2)
		var font: Font = ThemeDB.fallback_font
		var root = get_tree().current_scene
		if root and root.get("title_font"):
			font = root.title_font
		var fs := int(h * 0.42)
		var tw := font.get_string_size(letter, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		draw_string(font, Vector2((w - tw) / 2, h * 0.58), letter, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color("#fff6e0"))
