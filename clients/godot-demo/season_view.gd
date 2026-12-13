extends HBoxContainer
## Season screen: the region's weekend-league table and the 52-week schedule.
## Built with main.gd's style helpers so both screens look the same.

const PHASE_COLOR := {"league": "#b8693a", "tournament": "#b23a1e", "training": "#8d8478",
	"draft": "#1f6f8b", "stove": "#1f6f8b", "recruit": "#1f6f8b",
	"offseason": "#bfb5a5", "graduation": "#1f5c3a"}

var h2: Label
var m   # main.gd, for colors, fonts and helpers
var league := "league1"
var table_box: VBoxContainer
var sched_box: VBoxContainer
var sched_scroll: ScrollContainer
var league_buttons := {}


func build(main) -> void:
	m = main
	add_theme_constant_override("separation", 14)
	size_flags_vertical = Control.SIZE_EXPAND_FILL

	var left: PanelContainer = m._panel()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	add_child(left)
	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 0)
	left.add_child(lv)
	var head := HBoxContainer.new()
	lv.add_child(m._pad(head, 12, 8))
	h2 = m._label("주말리그 순위", 22, m.INK, m.title_font)
	h2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	head.add_child(h2)
	for g in [["league1", "전반기"], ["league2", "후반기"]]:
		var b: Button = m._toggle(g[1], _set_league.bind(g[0]))
		head.add_child(b)
		league_buttons[g[0]] = b
	lv.add_child(m._rule())
	table_box = VBoxContainer.new()
	table_box.add_theme_constant_override("separation", 0)
	lv.add_child(table_box)

	var right: PanelContainer = m._panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	add_child(right)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 0)
	right.add_child(rv)
	rv.add_child(m._pad(m._label("일정", 22, m.INK, m.title_font), 12, 12))
	rv.add_child(m._rule())
	sched_scroll = ScrollContainer.new()
	sched_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sched_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	rv.add_child(sched_scroll)
	sched_box = VBoxContainer.new()
	sched_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sched_box.add_theme_constant_override("separation", 0)
	sched_scroll.add_child(sched_box)


func _set_league(key: String) -> void:
	league = key
	refresh()


func refresh() -> void:
	if m.state.is_empty():
		return
	for k in league_buttons:
		league_buttons[k].button_pressed = (k == league)
	h2.text = "주말리그 순위 · %s" % m.state.get("group", m.state["region"])
	_table()
	_schedule()


func _table() -> void:
	for c in table_box.get_children():
		c.queue_free()
	var cols := [["순위", 44], ["학교", 0], ["승", 40], ["패", 40], ["무", 40], ["득점", 50], ["실점", 50], ["승률", 56], ["", 56]]
	var hr := HBoxContainer.new()
	for c in cols:
		var l: Label = m._label(c[0], 13, m.MUTED, m.bold_font, c[1])
		if c[1] == 0:
			l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		hr.add_child(l)
	table_box.add_child(m._pad(hr, 12, 6))
	table_box.add_child(m._rule())
	var rows: Array = m.state["standings"].get(league, [])
	for i in rows.size():
		var r: Dictionary = rows[i]
		var g: int = r["w"] + r["l"] + r["t"]
		var pct := "-" if g == 0 else "%.3f" % ((r["w"] + 0.5 * r["t"]) / g)
		var row := PanelContainer.new()
		row.add_theme_stylebox_override("panel", m._box(m.SEL if r["is_user"] else Color.TRANSPARENT, Color.TRANSPARENT, 0, 0))
		var h := HBoxContainer.new()
		row.add_child(m._pad(h, 12, 7))
		var f: Font = m.bold_font if r["is_user"] else null
		var cells := ["%d" % (i + 1), r["name"], "%d" % r["w"], "%d" % r["l"], "%d" % r["t"], "%d" % r["rs"], "%d" % r["ra"], pct]
		for j in cells.size():
			var l: Label = m._label(cells[j], 15, m.INK, f, cols[j][1])
			if cols[j][1] == 0:
				l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			h.add_child(l)
		if r["is_user"]:
			h.add_child(Control.new())
			h.get_child(-1).custom_minimum_size.x = 56
		else:
			var info := Button.new()
			info.text = "정보"
			info.flat = true
			info.add_theme_font_override("font", m.bold_font)
			info.add_theme_font_size_override("font_size", 13)
			info.add_theme_color_override("font_color", m.DIRT)
			for st in ["normal", "hover", "pressed", "focus"]:
				info.add_theme_stylebox_override(st, StyleBoxEmpty.new())
			info.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
			info.custom_minimum_size.x = 56
			info.pressed.connect(m.rival_view.open.bind(r["id"]))
			h.add_child(info)
		table_box.add_child(row)
		table_box.add_child(m._rule())
	var note: Label = m._label("조 상위권 학교가 전국대회에 나갑니다 (대회마다 조별 2~3개교, 새봄배는 명성 상위 32개교, 무궁기는 전 학교).", 13, m.MUTED)
	table_box.add_child(m._pad(note, 12, 8))


func _schedule() -> void:
	for c in sched_box.get_children():
		c.queue_free()
	var now: int = m.state["week"]
	var current_row: Control = null
	var month := ""
	for s in m.schedule:
		var row := PanelContainer.new()
		var on: bool = s["week"] == now
		row.add_theme_stylebox_override("panel", m._box(m.SEL if on else Color.TRANSPARENT, Color.TRANSPARENT, 0, 0))
		var h := HBoxContainer.new()
		h.add_theme_constant_override("separation", 8)
		row.add_child(m._pad(h, 12, 4))
		h.add_child(m._label(s["month"] if s["month"] != month else "", 14, m.MUTED, m.bold_font, 40))
		month = s["month"]
		var chip := ColorRect.new()
		chip.color = Color(PHASE_COLOR.get(s["phase"], "#8d8478"))
		chip.custom_minimum_size = Vector2(6, 18)
		chip.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		h.add_child(chip)
		var past: bool = s["week"] < now
		var name: Label = m._label(s["label"], 14, m.MUTED if past else m.INK, m.bold_font if on else null)
		name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		name.clip_text = true
		h.add_child(name)
		var parts := PackedStringArray()
		for b in m.state.get("results", {}).get(str(int(s["week"])), []):
			parts.append("%s %d:%d %s" % [{"W": "승", "L": "패", "T": "무"}[b["result"]], b["us"], b["them"], b["opponent"]])
		var txt := "  ".join(parts)
		if on:
			txt = "이번 주"
		var rl: Label = m._label(txt, 14, m.HI.darkened(0.35) if on else m.INK, m.bold_font)
		h.add_child(rl)
		if s["week"] > now:
			var go := Button.new()
			go.text = "여기까지 ▶▶"
			go.flat = true
			go.add_theme_font_override("font", m.bold_font)
			go.add_theme_font_size_override("font_size", 12)
			go.add_theme_color_override("font_color", m.MUTED)
			go.add_theme_color_override("font_hover_color", m.DIRT)
			for st in ["normal", "hover", "pressed", "focus"]:
				go.add_theme_stylebox_override(st, StyleBoxEmpty.new())
			go.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
			go.pressed.connect(m._skip_to.bind(int(s["week"])))
			go.tooltip_text = "경기는 관전 없이 결과만 보고, 드래프트·졸업식·결정할 일이 생기면 멈춥니다"
			h.add_child(go)
		sched_box.add_child(row)
		if on:
			current_row = row
	if current_row:
		await get_tree().process_frame
		if is_instance_valid(current_row) and sched_scroll.is_ancestor_of(current_row):
			sched_scroll.scroll_vertical = int(current_row.position.y) - 60   # the weeks ahead, to skip to
