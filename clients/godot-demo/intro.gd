extends Control
## Intro and new-game flow, drawn over the main screen:
##     title -> make the manager (background + stat points) -> job offers from
##     real schools -> appointment scene -> first meeting with the squad
##     -> first goal -> the season starts
##
## All text and choices come from the engine (`manager_options`, `offers`,
## `intro` commands of hsb.bridge, see hsb/origins.py), so a different start
## system only changes the Python side. Screenshots:
## godot --path . -- --intro=manager|offers|appoint|squad|goal [--seed=N]
##     [--background=pro] [--points=coaching:2,network:3] [--offer=N] [--line=N] --shot=out.png

const EMBLEM := {"fallen": Color("#8a6a2e"), "new": Color("#2a6fb0"), "rural": Color("#5b7f2a"),
	"steady": Color("#6a4a8a"), "powerhouse": Color("#a8322a")}
const CREAM := Color("#fff6e0")

var m   # main.gd
var backdrop: Backdrop
var page: Control           # the current step's content
var options := {}           # reply of "manager_options"
var background := ""
var points := {}            # stat -> extra levels bought
var bg_cards := []          # [id, panel]
var stat_rows := {}         # stat -> [pips HBox, value Label]
var points_label: Label
var name_edit: LineEdit
var seed_edit: LineEdit
var ironman_box: CheckBox
var mgr_name := ""          # what the manager screen held, kept across the steps
var seed_text := ""
var ironman := false
var manager_figure: Figure
var offer_reply := {}       # reply of "offers": seed, manager, offers
var cards := []             # [offer id, panel, offer]
var chosen := 0
var school_edit: LineEdit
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
	show_manager()
	name_edit.text = args.get("name", "")
	seed_edit.text = args.get("seed", "")
	if args.has("background"):
		_set_background(args["background"])
	for kv in String(args.get("points", "")).split(",", false):
		for i in int(kv.get_slice(":", 1)):
			_add_point(kv.get_slice(":", 0), 1)
	if step == "manager":
		return
	show_offers()
	_choose(int(args.get("offer", "0")))
	if step == "offers":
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
	var nb: Button = m._button("새 게임", m.HI, m.INK, show_manager)
	nb.custom_minimum_size = Vector2(260, 52)
	v.add_child(nb)
	if has_saves:
		v.add_child(m._button("이어하기", Color("#fff6e0"), m.INK, func():
			hide()
			m.save_popup.open("이어하기")))
	nb.grab_focus.call_deferred()
	show()




func show_manager() -> void:
	_clear("ground")
	options = m._call({"cmd": "manager_options"})
	for k in options.get("stats", {}):
		points[k] = points.get(k, 0)    # kept when coming back from the offers
	var v := _page_column("어떤 감독인가?")
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 16)
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(row)

	# left: who (name, figure, background)
	var left: PanelContainer = m._panel()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(left)
	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 10)
	left.add_child(m._pad(lv, 20, 16))
	var nr := HBoxContainer.new()
	nr.add_theme_constant_override("separation", 10)
	lv.add_child(nr)
	nr.add_child(m._label("이름", 15, m.MUTED))
	name_edit = LineEdit.new()
	name_edit.placeholder_text = "감독"
	name_edit.max_length = 6
	name_edit.custom_minimum_size.x = 160
	name_edit.text_changed.connect(func(_t): _update_figure())
	nr.add_child(name_edit)
	var who := HBoxContainer.new()
	who.add_theme_constant_override("separation", 16)
	who.size_flags_vertical = Control.SIZE_EXPAND_FILL
	lv.add_child(who)
	manager_figure = Figure.new()
	manager_figure.custom_minimum_size = Vector2(96, 240)
	manager_figure.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	who.add_child(manager_figure)
	var bgs := VBoxContainer.new()
	bgs.add_theme_constant_override("separation", 8)
	bgs.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	who.add_child(bgs)
	bgs.add_child(m._label("경력", 16, m.DIRT, m.bold_font))
	bg_cards = []
	var bgd: Dictionary = options.get("backgrounds", {})
	for id in bgd:
		var b: Dictionary = bgd[id]
		var card := PanelContainer.new()
		card.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		card.gui_input.connect(func(ev):
			if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
				_set_background(id))
		var cv := VBoxContainer.new()
		cv.add_theme_constant_override("separation", 2)
		card.add_child(cv)
		cv.add_child(m._label(b["name"], 18, m.INK, m.bold_font))
		var line: Label = m._label(b["line"], 14, m.MUTED)
		line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		cv.add_child(line)
		cv.add_child(m._label("%s +1" % options["stats"][b["bonus"]]["name"], 13, m.GRASS, m.bold_font))
		for n in _all(cv):
			n.mouse_filter = Control.MOUSE_FILTER_IGNORE
		bgs.add_child(card)
		bg_cards.append([id, card])

	# right: stats
	var right: PanelContainer = m._panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(right)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 14)
	right.add_child(m._pad(rv, 20, 16))
	var ph := HBoxContainer.new()
	rv.add_child(ph)
	var pt: Label = m._label("능력치", 16, m.DIRT, m.bold_font)
	pt.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ph.add_child(pt)
	points_label = m._label("", 16, m.INK, m.bold_font)
	ph.add_child(points_label)
	stat_rows = {}
	var stats: Dictionary = options.get("stats", {})
	for k in stats:
		var sv := VBoxContainer.new()
		sv.add_theme_constant_override("separation", 4)
		rv.add_child(sv)
		var sh := HBoxContainer.new()
		sh.add_theme_constant_override("separation", 8)
		sv.add_child(sh)
		sh.add_child(m._label(stats[k]["name"], 20, m.INK, m.title_font, 130))
		var pips := HBoxContainer.new()
		pips.add_theme_constant_override("separation", 4)
		pips.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		pips.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		sh.add_child(pips)
		for i in int(options["max"]):
			var pip := ColorRect.new()
			pip.custom_minimum_size = Vector2(26, 18)
			pips.add_child(pip)
		var minus: Button = m._button("−", m.SEL, m.INK, _add_point.bind(k, -1))
		minus.custom_minimum_size = Vector2(40, 36)
		sh.add_child(minus)
		var plus: Button = m._button("+", m.HI, m.INK, _add_point.bind(k, 1))
		plus.custom_minimum_size = Vector2(40, 36)
		sh.add_child(plus)
		sv.add_child(m._label(stats[k]["desc"], 14, m.MUTED))
		stat_rows[k] = pips

	var f := _footer(v)
	f.add_child(m._label("세계 번호", 15, m.MUTED))
	seed_edit = LineEdit.new()
	seed_edit.placeholder_text = "비우면 무작위"
	seed_edit.custom_minimum_size = Vector2(130, 0)
	seed_edit.tooltip_text = "같은 번호면 같은 세계: 다른 학교들과 전설 유망주(어느 중학교, 몇 년에)가 같습니다."
	f.add_child(seed_edit)
	ironman_box = CheckBox.new()
	ironman_box.text = "아이언맨"
	ironman_box.tooltip_text = "저장 1칸, 매주 자동 저장, 불러오기 없음"
	for st in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		ironman_box.add_theme_color_override(st, m.INK)
	ironman_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	f.add_child(ironman_box)
	f.add_child(m._button("뒤로", m.SEL, m.INK, _back_to_title))
	f.add_child(m._button("부임 제안 받기  ▶", m.GRASS, Color.WHITE, show_offers))
	name_edit.text = mgr_name
	seed_edit.text = seed_text
	ironman_box.button_pressed = ironman
	_set_background(background if background != "" else bg_cards[0][0])
	show()


func _set_background(id: String) -> void:
	background = id
	for c in bg_cards:
		var on: bool = c[0] == id
		c[1].add_theme_stylebox_override("panel", m._box(m.CARD if on else m.BG, m.HI if on else m.LINE, 10, 12, 4 if on else 1))
	_render_stats()


func _add_point(stat: String, d: int) -> void:
	var used := 0
	for k in points:
		used += points[k]
	if d > 0 and (used >= int(options["points"]) or _level(stat) >= int(options["max"])):
		return
	points[stat] = maxi(0, points[stat] + d)
	_render_stats()


func _level(stat: String) -> int:
	var bonus: String = options["backgrounds"].get(background, {}).get("bonus", "")
	return mini(int(options["max"]), int(options["min"]) + points[stat] + (1 if stat == bonus else 0))


func _render_stats() -> void:
	var used := 0
	for k in points:
		used += points[k]
	points_label.text = "남은 포인트  %d" % (int(options["points"]) - used)
	var bonus: String = options["backgrounds"].get(background, {}).get("bonus", "")
	for k in stat_rows:
		var lv := _level(k)
		var pips: HBoxContainer = stat_rows[k]
		for i in pips.get_child_count():
			var base := int(options["min"]) + (1 if k == bonus else 0)
			pips.get_child(i).color = m.LINE if i >= lv else (m.GRASS if i < base else m.HI)
	_update_figure()


func _update_figure() -> void:
	var h := absi(hash(name_edit.text + background))
	manager_figure.setup({"skin": "%d%d" % [h % 3, h / 3 % 3], "hair": "%d%d" % [h / 9 % 4, h / 36 % 3],
		"eyes": str(h / 108 % 4), "mouth": str(h / 432 % 3), "cap": "0"})


func _manager_msg() -> Dictionary:
	return {"name": mgr_name, "background": background, "points": points}


func show_offers() -> void:
	mgr_name = name_edit.text
	seed_text = seed_edit.text.strip_edges()
	ironman = ironman_box.button_pressed
	var msg := {"cmd": "offers", "manager": _manager_msg()}
	if seed_text.is_valid_int():
		msg["seed"] = int(seed_text)
	offer_reply = m._call(msg)
	if offer_reply.is_empty():
		return
	_clear("ground")
	var mgr: Dictionary = offer_reply["manager"]
	var who: String = ("%s 감독님께" % mgr["name"]) if mgr["name"] != "" else "감독님께"
	var v := _page_column(who + ", 부임 제안서가 도착했다")
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 16)
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(row)
	cards = []
	for o in offer_reply["offers"]:
		var card := _card(o)
		row.add_child(card)
		cards.append([int(o["id"]), card, o])
	var f := _footer(v)
	f.add_child(m._label("학교 이름", 15, m.MUTED))
	school_edit = LineEdit.new()
	school_edit.custom_minimum_size = Vector2(160, 0)
	school_edit.max_length = 8
	school_edit.tooltip_text = "바꾸고 싶으면 고치세요"
	f.add_child(school_edit)
	var note: Label = m._label("세계 번호 %d%s" % [offer_reply["seed"], " · 아이언맨" if ironman else ""], 14, m.MUTED)
	note.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	f.add_child(note)
	f.add_child(m._button("뒤로", m.SEL, m.INK, show_manager))
	f.add_child(m._button("이 제안 수락하기  ▶", m.GRASS, Color.WHITE, _begin))
	_choose(0)
	show()


func _card(c: Dictionary) -> Control:
	var b := PanelContainer.new()
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.mouse_filter = Control.MOUSE_FILTER_STOP
	b.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	b.gui_input.connect(func(ev):
		if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
			_choose(int(c["id"])))
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	b.add_child(v)
	v.add_child(m._label("부임 제안서", 13, m.MUTED, m.bold_font))
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 12)
	v.add_child(top)
	var em := Emblem.new()
	em.color = EMBLEM.get(c["situation"], m.GRASS)
	em.letter = String(c["school"]).left(1)
	em.custom_minimum_size = Vector2(64, 72)
	top.add_child(em)
	var tv := VBoxContainer.new()
	tv.add_theme_constant_override("separation", 0)
	tv.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	top.add_child(tv)
	tv.add_child(m._label(c["school"], 30, m.INK, m.title_font))
	tv.add_child(m._label("%s · %s" % [c["region"], c["name"]], 14, m.MUTED))
	var tag: Label = m._label(c["tagline"], 16, m.DIRT, m.bold_font)
	tag.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(tag)
	v.add_child(m._rule())
	for fact in c["facts"]:
		var l: Label = m._label("·  " + fact, 15)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		v.add_child(l)
	v.add_child(_gap(6))
	var g: Array = c["by_grade"]
	v.add_child(m._kv("부원", "%d명  (1·2·3학년 %d·%d·%d)" % [c["players"], g[0], g[1], g[2]]))
	v.add_child(m._kv("지역 전력", "%s %d개 학교 중 %d위" % [c["region"], c["region_size"], c["strength_rank"]]))
	var gr: Array = m._grade(c["reputation"] * 100)
	v.add_child(m._kv("명성", gr[0]))
	var sp := Control.new()
	sp.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(sp)
	var gp := PanelContainer.new()
	gp.add_theme_stylebox_override("panel", m._box(m.SEL, Color.TRANSPARENT, 8, 10))
	v.add_child(gp)
	var gv := VBoxContainer.new()
	gv.add_theme_constant_override("separation", 2)
	gp.add_child(gv)
	gv.add_child(m._label("첫 목표", 13, m.MUTED, m.bold_font))
	var gl: Label = m._label(c["goal"], 15, m.INK, m.bold_font)
	gl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	gv.add_child(gl)
	for n in _all(v):
		n.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return b


func _choose(id: int) -> void:
	chosen = id
	for c in cards:
		var on: bool = c[0] == id
		c[1].add_theme_stylebox_override("panel", m._box(m.CARD, m.HI if on else m.LINE, 12, 20, 5 if on else 2))
		c[1].modulate = Color.WHITE if on else Color(0.9, 0.9, 0.9)
		if on:
			school_edit.text = c[2]["school"]


func _begin() -> void:
	var msg := {"cmd": "new", "seed": offer_reply["seed"], "manager": _manager_msg(), "offer": chosen,
		"school_name": school_edit.text, "ironman": ironman}
	var reply: Dictionary = m._call(msg)
	if reply.is_empty():
		return
	m._on_new_state(reply["state"], "%s 감독으로 부임했습니다%s." % [reply["state"]["school"],
		" (아이언맨)" if ironman else ""])
	data = m._call({"cmd": "intro"})
	show_appointment()


func _back_to_title() -> void:
	show_title(not m._call({"cmd": "saves"}).get("slots", {}).is_empty())


func _page_column(heading: String) -> VBoxContainer:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 14)
	var outer: MarginContainer = m._pad(v, 40, 26)
	outer.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	page.add_child(outer)
	var h: Label = m._label(heading, 34, CREAM, m.title_font)
	h.add_theme_constant_override("outline_size", 8)
	h.add_theme_color_override("font_outline_color", Color("#3a2430"))
	v.add_child(h)
	return v


func _footer(v: VBoxContainer) -> HBoxContainer:
	var foot := PanelContainer.new()
	foot.add_theme_stylebox_override("panel", m._box(m.CARD, m.LINE, 10, 14, 1))
	v.add_child(foot)
	var f := HBoxContainer.new()
	f.add_theme_constant_override("separation", 12)
	foot.add_child(f)
	return f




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
