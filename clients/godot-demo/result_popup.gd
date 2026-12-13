extends Control
## Week result overlay: line score and box score of each of our games,
## tournament outcome and news. Closes with the button, Enter or Esc.

var m   # main.gd
var body: VBoxContainer


func build(main) -> void:
	m = main
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	var dim := ColorRect.new()
	dim.color = Color(0.08, 0.06, 0.04, 0.55)
	dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(center)
	var panel: PanelContainer = m._panel()
	panel.custom_minimum_size = Vector2(760, 0)
	center.add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	panel.add_child(v)
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0, 560)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	v.add_child(scroll)
	body = VBoxContainer.new()
	body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	body.add_theme_constant_override("separation", 10)
	scroll.add_child(m._pad(body, 20, 16))
	v.add_child(m._rule())
	var foot := HBoxContainer.new()
	foot.alignment = BoxContainer.ALIGNMENT_END
	v.add_child(m._pad(foot, 16, 10))
	var ok: Button = m._button("확인", m.HI, m.INK, close)
	ok.custom_minimum_size.x = 120
	foot.add_child(ok)
	hide()


func _unhandled_key_input(ev: InputEvent) -> void:
	if visible and ev.pressed and (ev.is_action("ui_accept") or ev.is_action("ui_cancel")):
		close()
		get_viewport().set_input_as_handled()


func close() -> void:
	hide()


func show_week(reply: Dictionary) -> void:
	for c in body.get_children():
		c.queue_free()
	body.add_child(m._label(reply["label"], 26, m.INK, m.title_font))
	var t = reply.get("tournament")
	if t != null and t["user_rounds"] == null:
		body.add_child(m._label("본선에 나가지 못했습니다. 우승: %s" % t["champion"], 18, m.MUTED, m.bold_font))
	elif t != null:
		var won: int = t["user_rounds"]
		var txt: String = "우승!" if t["champion"] == m.state["school"] else "%d승 후 탈락 (우승 %s)" % [won, t["champion"]]
		body.add_child(m._label(txt, 18, m.WARN if txt == "우승!" else m.INK, m.bold_font))
	for b in reply["box"]:
		body.add_child(_game(b))
	if reply["news"].size():
		body.add_child(m._label("소식", 14, m.MUTED, m.bold_font))
		for n in reply["news"]:
			body.add_child(m._label("· " + n, 14))
	show()


func _game(b: Dictionary) -> Control:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 10)
	v.add_child(head)
	var col: Color = {"W": m.GRASS, "L": m.WARN, "T": m.MUTED}[b["result"]]
	var chip := PanelContainer.new()
	chip.add_theme_stylebox_override("panel", m._box(col, Color.TRANSPARENT, 6, 6))
	chip.add_child(m._label({"W": "승리", "L": "패배", "T": "무승부"}[b["result"]], 16, Color.WHITE, m.title_font))
	head.add_child(chip)
	var called := " (콜드)" if b["called"] else ""
	head.add_child(m._label("vs %s  %d : %d%s" % [b["opponent"], b["us"], b["them"], called], 20, m.INK, m.title_font))

	if b.get("opp_ace_rested") != null:
		v.add_child(m._label("%s는 에이스를 아꼈다 (%s 결장)" % [b["opponent"], b["opp_ace_rested"]], 14, m.DIRT, m.bold_font))

	# line score
	var n := 9
	for r in b["line"]:
		n = maxi(n, r["runs"].size())
	var grid := GridContainer.new()
	grid.columns = n + 2
	grid.add_theme_constant_override("h_separation", 0)
	grid.add_theme_constant_override("v_separation", 0)
	var ls := PanelContainer.new()
	ls.add_theme_stylebox_override("panel", m._box(m.BG, m.LINE, 6, 6, 1))
	ls.add_child(grid)
	v.add_child(ls)
	grid.add_child(_cell("", 110, m.MUTED))
	for i in n:
		grid.add_child(_cell(str(i + 1), 34, m.MUTED))
	grid.add_child(_cell("R", 40, m.MUTED))
	for r in b["line"]:
		var f: Font = m.bold_font if r["is_user"] else null
		grid.add_child(_cell(r["name"], 110, m.INK, f, false))
		for i in n:
			var txt = "X" if i >= r["runs"].size() and i < b["innings"] and not b["called"] else ("" if i >= r["runs"].size() else r["runs"][i])
			grid.add_child(_cell(txt, 34, m.INK, f))
		grid.add_child(_cell(r["total"], 40, m.INK, m.title_font))

	# box score: our pitchers, and hitters who did something
	var cols := HBoxContainer.new()
	cols.add_theme_constant_override("separation", 20)
	v.add_child(cols)
	var pit := _table(["투수", "이닝", "안타", "실점", "볼넷", "삼진", "투구"], [92, 40, 40, 40, 40, 40, 40],
		b["pitching"].map(func(x): return [x["name"], x["ip"], x["h"], x["r"], x["bb"], x["k"], x["pitches"]]))
	cols.add_child(pit)
	var hitters: Array = b["batting"].filter(func(x): return x["h"] > 0 or x["rbi"] > 0 or x["bb"] > 0)
	var bat := _table(["타자", "타수", "안타", "홈런", "타점", "볼넷"], [92, 40, 40, 40, 40, 40],
		hitters.map(func(x): return [x["name"], x["ab"], x["h"], x["hr"], x["rbi"], x["bb"]]))
	cols.add_child(bat)
	v.add_child(m._rule())
	return v


func _cell(value, w: int, color: Color, font: Font = null, center := true) -> Label:
	# JSON numbers arrive as floats: show whole numbers without ".0"
	var text := "%d" % value if typeof(value) == TYPE_FLOAT and value == floorf(value) else str(value)
	var l: Label = m._label(text, 14, color, font, w)
	if center:
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	return l


func _table(head: Array, widths: Array, rows: Array) -> Control:
	var g := GridContainer.new()
	g.columns = head.size()
	g.add_theme_constant_override("v_separation", 2)
	for i in head.size():
		g.add_child(_cell(head[i], widths[i], m.MUTED, m.bold_font, i > 0))
	for r in rows:
		for i in r.size():
			g.add_child(_cell(r[i], widths[i], m.INK, null, i > 0))
	return g
