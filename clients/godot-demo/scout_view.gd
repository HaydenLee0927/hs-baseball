extends HBoxContainer
## Map scouting screen (지도 스카우트): the national map of middle schools and
## their tournaments, this week's coach-hour plan, rumors and the prospects
## found so far. Talks to the engine through main.gd's bridge (cmd "scout",
## "scout_plan", "scout_config"). Placeholder pixel look: flat shapes only.

const STAGE_KO := {"unknown": "미발견", "rumor": "소문", "clue": "단서", "observed": "관찰", "confirmed": "확인"}
const STAGE_COLOR := {"unknown": "#bfb5a5", "rumor": "#8d8478", "clue": "#b8860b", "observed": "#1f6f8b", "confirmed": "#1f5c3a"}
const REGION_COLOR := {"경인권": "#cfe0c3", "충청·강원권": "#e3d9b8", "영남권": "#e8cbb5", "호남·제주권": "#c9d8df"}
const STAT_KO := {"velocity": "구속", "stuff": "구위", "control": "제구", "stamina": "스태미나",
	"contact": "컨택", "power": "파워", "eye": "선구안", "speed": "주력", "fielding": "수비"}

# Rough outline of the peninsula, same 0-1 space as the engine's city positions.
const LAND := [[0.30, 0.02], [0.47, 0.03], [0.58, 0.08], [0.66, 0.20], [0.74, 0.34], [0.80, 0.50],
	[0.82, 0.62], [0.80, 0.72], [0.72, 0.78], [0.60, 0.79], [0.48, 0.81], [0.36, 0.83], [0.26, 0.80],
	[0.24, 0.70], [0.28, 0.60], [0.26, 0.50], [0.30, 0.40], [0.24, 0.32], [0.16, 0.26], [0.20, 0.16]]
const JEJU := [[0.17, 0.92], [0.31, 0.91], [0.32, 0.97], [0.18, 0.98]]

var m   # main.gd
var data := {}
var selected_map := {}     # {"kind": "school"/"tournament", ...}
var selected_prospect := ""
var offer := {}            # promise key -> true, for the next interview

var canvas: Control
var hours_box: VBoxContainer
var pick_box: VBoxContainer
var plan_box: VBoxContainer
var rumor_text: RichTextLabel
var list_box: VBoxContainer
var detail_box: VBoxContainer
var legend_toggle: CheckBox


func build(main) -> void:
	m = main
	add_theme_constant_override("separation", 12)
	size_flags_vertical = Control.SIZE_EXPAND_FILL

	# map
	var mp: PanelContainer = m._panel()
	mp.custom_minimum_size.x = 380
	add_child(mp)
	var mv := VBoxContainer.new()
	mv.add_theme_constant_override("separation", 0)
	mp.add_child(mv)
	var mh := HBoxContainer.new()
	mv.add_child(m._pad(mh, 12, 8))
	var t: Label = m._label("전국 중학 야구 지도", 20, m.INK, m.title_font)
	t.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	mh.add_child(t)
	legend_toggle = CheckBox.new()
	legend_toggle.text = "레전드 표시 (입문)"
	legend_toggle.add_theme_font_size_override("font_size", 13)
	legend_toggle.toggled.connect(func(on): _send({"cmd": "scout_config", "mark_legends": on}))
	mh.add_child(legend_toggle)
	mv.add_child(m._rule())
	canvas = Control.new()
	canvas.size_flags_vertical = Control.SIZE_EXPAND_FILL
	canvas.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	canvas.draw.connect(_draw_map)
	canvas.gui_input.connect(_on_map_input)
	mv.add_child(canvas)
	mv.add_child(m._pad(m._label("■ 중학교  ▲ 이번 주 대회  △ 예정 대회  ? 소문  노란 테두리 = 단서 후보", 12, m.MUTED), 12, 6))

	# middle column: hours, selection, plan, rumors
	var mid := VBoxContainer.new()
	mid.custom_minimum_size.x = 280
	mid.add_theme_constant_override("separation", 10)
	add_child(mid)
	hours_box = _card(mid, "이번 주 코치 시간")
	pick_box = _card(mid, "선택한 곳")
	plan_box = _card(mid, "이번 주 스카우트 계획")
	var rp: PanelContainer = m._panel()
	rp.size_flags_vertical = Control.SIZE_EXPAND_FILL
	mid.add_child(rp)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 0)
	rp.add_child(rv)
	rv.add_child(m._pad(m._label("소문·제보", 17, m.INK, m.title_font), 12, 6))
	rv.add_child(m._rule())
	rumor_text = RichTextLabel.new()
	rumor_text.bbcode_enabled = true
	rumor_text.size_flags_vertical = Control.SIZE_EXPAND_FILL
	rumor_text.add_theme_font_size_override("normal_font_size", 13)
	rv.add_child(rumor_text)

	# right: prospects + detail
	var right: PanelContainer = m._panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	add_child(right)
	var dv := VBoxContainer.new()
	dv.add_theme_constant_override("separation", 0)
	right.add_child(dv)
	dv.add_child(m._pad(m._label("찾은 유망주 (내년 신입생 후보)", 17, m.INK, m.title_font), 12, 6))
	dv.add_child(m._rule())
	var sc := ScrollContainer.new()
	sc.custom_minimum_size.y = 170
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	dv.add_child(sc)
	list_box = VBoxContainer.new()
	list_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	list_box.add_theme_constant_override("separation", 0)
	sc.add_child(list_box)
	dv.add_child(m._rule())
	var ds := ScrollContainer.new()
	ds.size_flags_vertical = Control.SIZE_EXPAND_FILL
	ds.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	dv.add_child(ds)
	detail_box = VBoxContainer.new()
	detail_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	detail_box.add_theme_constant_override("separation", 6)
	ds.add_child(m._pad(detail_box, 14, 10))


func _card(parent: Control, title: String) -> VBoxContainer:
	var p: PanelContainer = m._panel()
	parent.add_child(p)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 6)
	p.add_child(m._pad(v, 12, 8))
	v.add_child(m._label(title, 15, m.MUTED, m.bold_font))
	var body := VBoxContainer.new()
	body.add_theme_constant_override("separation", 4)
	v.add_child(body)
	return body


# ---------------------------------------------------------------- engine
func refresh() -> void:
	_set_data(m._call({"cmd": "scout"}))


func _send(msg: Dictionary) -> void:
	_set_data(m._call(msg))


func _set_data(d: Dictionary) -> void:
	if d.is_empty():
		return
	data = d
	_render()


func _plan_with(extra: Array, drop := -1) -> void:
	var acts: Array = []
	for i in data.get("actions", []).size():
		if i != drop:
			acts.append(data["actions"][i])
	acts.append_array(extra)
	_send({"cmd": "scout_plan", "actions": acts})


func _hours_left() -> float:
	var h: Dictionary = data["hours"]
	return h["budget"] - h["planned"] - h.get("transfer", 0) - h["observation"] - h["reserved"]


# ---------------------------------------------------------------- render
func _clear(box: Node) -> void:
	for c in box.get_children():
		box.remove_child(c)
		c.queue_free()


func _render() -> void:
	if data.is_empty():
		return
	legend_toggle.set_pressed_no_signal(data["config"]["mark_legends"])
	_render_hours()
	_render_pick()
	_render_plan()
	_render_rumors()
	_render_list()
	_render_detail()
	canvas.queue_redraw()


func _render_hours() -> void:
	_clear(hours_box)
	var h: Dictionary = data["hours"]
	var bar := HBoxContainer.new()
	bar.add_theme_constant_override("separation", 2)
	hours_box.add_child(bar)
	var used := [[h["planned"], m.DIRT], [h.get("transfer", 0), Color("#8d6e3f")], [h["observation"], Color("#1f6f8b")], [h["reserved"], m.WARN]]
	var n := 0
	for u in used:
		for i in int(u[0]):
			bar.add_child(_cell(u[1]))
			n += 1
	for i in int(h["budget"]) - n:
		bar.add_child(_cell(m.GRASS))
	var away: float = maxf(0.0, h["budget"] - _hours_left() - h.get("extra", 0))
	var lost := roundi(60.0 * away / (h["budget"] - h.get("extra", 0)))
	hours_box.add_child(m._label("스카우트 %d시간 · 훈련 %d시간 (훈련 효율 -%d%%)" % [h["planned"], _hours_left(), lost], 13, m.INK))
	if h["reserved"] > 0:
		hours_box.add_child(m._label("약속으로 묶인 시간 %d시간 (개인 지도)" % h["reserved"], 12, m.WARN))
	hours_box.add_child(m._label("스카우트 안목 %d%% · 제보망 %.1f/5" % [roundi(data["skill"] * 100), data["network"]], 12, m.MUTED))


func _cell(c: Color) -> ColorRect:
	var r := ColorRect.new()
	r.color = c
	r.custom_minimum_size = Vector2(24, 14)
	return r


func _render_pick() -> void:
	_clear(pick_box)
	var costs: Dictionary = data["costs"]
	if selected_map.is_empty():
		pick_box.add_child(m._label("지도에서 학교나 대회를 누르세요.", 13, m.MUTED))
	elif selected_map["kind"] == "school":
		var s: Dictionary = selected_map["item"]
		pick_box.add_child(m._label("%s (%s)" % [s["name"], s["city"]], 16, m.INK, m.bold_font))
		pick_box.add_child(m._label("연습을 보고 이 학교 선수를 자세히 관찰", 12, m.MUTED))
		pick_box.add_child(_act_button("학교 방문  +%d시간" % costs["school"], costs["school"],
			{"kind": "school", "id": s["id"]}))
	else:
		var t: Dictionary = selected_map["item"]
		pick_box.add_child(m._label(t["name"], 16, m.INK, m.bold_font))
		if t["this_week"]:
			pick_box.add_child(m._label("권역 선수 여럿을 한 번에, 소문의 단서도 (주말: 경기는 수석코치가)", 12, m.MUTED))
			pick_box.add_child(_act_button("대회 관람  +%d시간" % costs["tournament"], costs["tournament"],
				{"kind": "tournament", "id": t["id"]}))
		else:
			pick_box.add_child(m._label("%d주 뒤 열림" % (t["week"] - data["week"]), 13, m.MUTED))
	pick_box.add_child(_act_button("제보망 관리  +%d시간" % costs["network"], costs["network"], {"kind": "network"}))


func _act_button(text: String, cost: float, action: Dictionary) -> Button:
	var b: Button = m._button(text, m.GRASS, Color.WHITE, _plan_with.bind([action]))
	b.custom_minimum_size.y = 34
	if cost > _hours_left():
		b.disabled = true
		b.tooltip_text = "이번 주 코치 시간이 부족합니다"
	for a in data.get("actions", []):
		if a.get("kind") != "network" and a.get("kind") == action.get("kind") and a.get("id") == action.get("id"):
			b.disabled = true
			b.text = "계획에 있음"
	return b


func _render_plan() -> void:
	_clear(plan_box)
	var acts: Array = data.get("actions", [])
	if acts.is_empty():
		plan_box.add_child(m._label("없음: 감독은 이번 주 훈련만 지도합니다.", 13, m.MUTED))
	for i in acts.size():
		var a: Dictionary = acts[i]
		var h := HBoxContainer.new()
		plan_box.add_child(h)
		var l: Label = m._label("%s · %s  %d시간" % [data["action_names"][a["kind"]], _action_target(a), data["costs"][a["kind"]]], 13, m.INK)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		l.clip_text = true
		h.add_child(l)
		var x := Button.new()
		x.text = "×"
		x.flat = true
		x.pressed.connect(_plan_with.bind([], i))
		h.add_child(x)


func _action_target(a: Dictionary) -> String:
	var id = a.get("id")
	for s in data["schools"]:
		if s["id"] == id:
			return s["name"]
	for t in data["tournaments"]:
		if t["id"] == id:
			return t["city"]
	for p in data["prospects"]:
		if p["id"] == id:
			return p.get("name", p["desc"])
	return ""


func _render_rumors() -> void:
	rumor_text.clear()
	var rs: Array = data["rumors"].duplicate()
	rs.reverse()
	if rs.is_empty():
		rumor_text.append_text("[color=#6b6155]아직 들어온 소문이 없습니다. 제보망을 관리하면 소문이 잦아지고 정확해집니다.[/color]")
	for r in rs:
		rumor_text.append_text(r["text"] + "\n")


func _render_list() -> void:
	_clear(list_box)
	var ps: Array = data["prospects"]
	if ps.is_empty():
		list_box.add_child(m._pad(m._label("아직 찾은 선수가 없습니다. 대회나 학교를 찾아가 보세요.", 13, m.MUTED), 12, 10))
	for p in ps:
		list_box.add_child(_prospect_row(p))


func _prospect_row(p: Dictionary) -> Control:
	var pc := PanelContainer.new()
	var on: bool = p["id"] == selected_prospect
	pc.add_theme_stylebox_override("panel", m._box(m.SEL if on else Color.TRANSPARENT, Color.TRANSPARENT, 0, 6))
	pc.mouse_filter = Control.MOUSE_FILTER_STOP
	pc.gui_input.connect(func(ev):
		if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
			selected_prospect = p["id"]
			_render())
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 8)
	pc.add_child(m._pad(h, 8, 0))
	var badge := PanelContainer.new()
	badge.add_theme_stylebox_override("panel", m._box(Color(STAGE_COLOR[p["stage"]]), Color.TRANSPARENT, 4, 3))
	badge.add_child(m._label(STAGE_KO[p["stage"]], 12, Color.WHITE, m.bold_font))
	h.add_child(badge)
	h.add_child(m._label(p.get("name", "???"), 15, m.INK, m.bold_font, 70))
	h.add_child(m._label(p["desc"], 13, m.MUTED, null, 84))
	var where: String = p["region"]
	if p.has("school"):
		where = p["school"]
	elif p.get("city") != null:
		where = p["city"] + " 쪽"
	h.add_child(m._label(where, 13, m.INK, null, 76))
	var sum := ""
	if p.has("report"):
		var r: Dictionary = p["report"]
		if p["position"] == "P":
			sum = "%d~%dkm · 제구 %s" % [r["velocity"][0], r["velocity"][1], _letters(r["control"])]
		else:
			sum = "컨택 %s · 파워 %s" % [_letters(r["contact"]), _letters(r["power"])]
	h.add_child(m._label(sum, 13, m.INK))
	if p["legend"]:
		h.add_child(m._label("★특급" if p["elite"] else "★레전드", 13, m.WARN, m.bold_font))
	return pc


func _letters(r: Array) -> String:
	var a: String = m._grade(r[0])[0]
	var b: String = m._grade(r[1])[0]
	return a if a == b else "%s~%s" % [a, b]


func _find(id: String) -> Dictionary:
	for p in data["prospects"]:
		if p["id"] == id:
			return p
	return {}


func _render_detail() -> void:
	_clear(detail_box)
	var p := _find(selected_prospect)
	if p.is_empty():
		detail_box.add_child(m._label("목록에서 선수를 고르면 관찰 리포트가 나옵니다.", 13, m.MUTED))
		return
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 12)
	detail_box.add_child(top)
	if p.has("look"):
		var frame := PanelContainer.new()
		frame.add_theme_stylebox_override("panel", m._box(m.SEL, m.LINE, 8, 2, 1))
		var por := Portrait.new()
		por.custom_minimum_size = Vector2(64, 64)
		por.set_look(p["look"])
		frame.add_child(por)
		top.add_child(frame)
	var who := VBoxContainer.new()
	who.add_theme_constant_override("separation", 0)
	top.add_child(who)
	who.add_child(m._label(p.get("name", "이름 모름"), 24, m.INK, m.title_font))
	var info: String = p["desc"]
	if p.has("school"):
		info += " · %s (%s) · %dcm" % [p["school"], p["city"], p["height_cm"]]
	elif p.get("city") != null:
		info += " · %s 쪽 학교" % p["city"]
	else:
		info += " · %s 어딘가" % p["region"]
	who.add_child(m._label(info, 13, m.MUTED))

	if p["stage"] in ["unknown", "rumor", "clue"]:
		var txt := "레전드 표시로만 보이는 선수입니다. 아직 소문도 없으니 %s 쪽 제보망과 대회를 살펴보세요." % p["region"]
		if p["stage"] == "rumor":
			txt = "소문만 있습니다. %s 중학 대회를 보러 가면 학교 후보가 좁혀집니다." % p["region"]
		if p["stage"] == "clue":
			var names := []
			for s in data["schools"]:
				if s["id"] in p["candidates"]:
					names.append(s["name"])
			txt = "후보 학교: %s. 학교를 방문해 직접 확인하세요." % ", ".join(names)
		var l: Label = m._label(txt, 14, m.INK)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		detail_box.add_child(l)
		return

	var r: Dictionary = p["report"]
	detail_box.add_child(m._section("관찰 리포트 (관찰 %.1f회 · 볼수록 범위가 좁아짐)" % p["looks"]))
	for k in ["velocity", "stuff", "control", "stamina", "contact", "power", "eye", "speed", "fielding"]:
		if not r.has(k):
			continue
		var v: Array = r[k]
		var shown := ("%d~%d km/h" % [v[0], v[1]]) if k == "velocity" else ("%s  (%d~%d)" % [_letters(v), v[0], v[1]])
		detail_box.add_child(m._kv(STAT_KO[k], shown))
	if r.has("caps"):
		var caps := []
		for k in r["caps"]:
			var c: Array = r["caps"][k]
			caps.append(("%s %d~%d" % [STAT_KO[k], c[0], c[1]]) if k == "velocity" else ("%s %s" % [STAT_KO[k], c[0] if c[0] == c[1] else "%s~%s" % c]))
		detail_box.add_child(m._kv("한계 추정", " · ".join(caps)))
	if r["hints"].size():
		detail_box.add_child(m._kv("메모", ", ".join(r["hints"])))
	if p.has("values"):
		detail_box.add_child(m._kv("가치관", p["values"]))
		detail_box.add_child(m._kv("경쟁 학교", ", ".join(p["rivals"]) if p["rivals"].size() else "없음"))
	if p["stage"] != "confirmed":
		detail_box.add_child(m._label("한 번 더 보면 이름과 얼굴을 확인할 수 있습니다.", 13, m.MUTED))
		return
	if p.get("offer") != null:
		var names := []
		for k in p["offer"]:
			names.append(data["promises"][k])
		detail_box.add_child(m._kv("우리 제안", ", ".join(names) if names.size() else "면담만 (약속 없음)"))

	detail_box.add_child(m._section("면담에서 할 약속 (최대 %d개, 입학하면 의무가 됩니다)" % data["max_promises"]))
	var picked := 0
	for k in offer:
		if offer[k]:
			picked += 1
	for k in data["promises"]:
		var cb := CheckBox.new()
		cb.text = data["promises"][k]
		cb.add_theme_font_size_override("font_size", 13)
		cb.button_pressed = offer.get(k, false)
		cb.disabled = not cb.button_pressed and picked >= data["max_promises"]
		cb.toggled.connect(func(on):
			offer[k] = on
			_render_detail())
		detail_box.add_child(cb)
	var keys := []
	for k in offer:
		if offer[k]:
			keys.append(k)
	detail_box.add_child(_act_button("선수·학부모 면담  +%d시간" % data["costs"]["interview"], data["costs"]["interview"],
		{"kind": "interview", "id": p["id"], "offer": keys}))


# ---------------------------------------------------------------- map
func _to_px(x: float, y: float) -> Vector2:
	var s := canvas.size
	var side: float = min(s.x / 0.72, s.y)
	var off := Vector2((s.x - side * 0.72) / 2.0 - side * 0.13, (s.y - side) / 2.0)
	return off + Vector2(x * side, y * side)


func _poly(pts: Array) -> PackedVector2Array:
	var out := PackedVector2Array()
	for p in pts:
		out.append(_to_px(p[0], p[1]))
	return out


func _draw_map() -> void:
	if data.is_empty():
		return
	canvas.draw_rect(Rect2(Vector2.ZERO, canvas.size), Color("#a9c6d6"))
	for shape in [LAND, JEJU]:
		var poly := _poly(shape)
		canvas.draw_colored_polygon(poly, Color("#efe6d2"))
		poly.append(poly[0])
		canvas.draw_polyline(poly, m.INK, 2.0)
	var font: Font = m.body_font
	var region_pos := {}
	for c in data["cities"]:
		var at := _to_px(c["x"], c["y"])
		canvas.draw_circle(at, 30, Color(REGION_COLOR[c["region"]], 0.75))
		region_pos[c["region"]] = region_pos.get(c["region"], []) + [at]
	var clue := {}
	for p in data["prospects"]:
		if p["stage"] == "clue":
			for id in p["candidates"]:
				clue[id] = true
	for c in data["cities"]:
		var at := _to_px(c["x"], c["y"])
		canvas.draw_string(font, at + Vector2(-14, -26), c["name"], HORIZONTAL_ALIGNMENT_LEFT, -1, 13, m.INK)
	for s in data["schools"]:
		var at := _to_px(s["x"], s["y"])
		var r := Rect2(at - Vector2(5, 5), Vector2(10, 10))
		var col: Color = m.GRASS if s["seen"] > 0 else Color.WHITE
		canvas.draw_rect(r, col)
		canvas.draw_rect(r, m.INK, false, 1.0)
		if clue.has(s["id"]):
			canvas.draw_rect(r.grow(3), m.HI, false, 2.0)
		if selected_map.get("kind") == "school" and selected_map["item"]["id"] == s["id"]:
			canvas.draw_rect(r.grow(6), m.WARN, false, 2.0)
	for t in data["tournaments"]:
		var at := _city_px(t["city"]) + Vector2(16, -8)
		var tri := PackedVector2Array([at + Vector2(0, -9), at + Vector2(9, 6), at + Vector2(-9, 6)])
		if t["this_week"]:
			canvas.draw_colored_polygon(tri, m.WARN)
		else:
			tri.append(tri[0])
			canvas.draw_polyline(tri, m.WARN, 1.5)
			canvas.draw_string(font, at + Vector2(10, 6), "+%d주" % (t["week"] - data["week"]), HORIZONTAL_ALIGNMENT_LEFT, -1, 11, m.WARN)
	# rumors without a city yet float over the region
	var shown := {}
	for p in data["prospects"]:
		if p["stage"] == "rumor" and not shown.has(p["region"]):
			shown[p["region"]] = true
			var pts: Array = region_pos[p["region"]]
			var c := Vector2.ZERO
			for v in pts:
				c += v
			c /= pts.size()
			c += Vector2(26, 0)
			canvas.draw_circle(c, 13, m.HI)
			canvas.draw_arc(c, 13, 0, TAU, 24, m.INK, 1.5)
			canvas.draw_string(m.title_font, c + Vector2(-5, 7), "?", HORIZONTAL_ALIGNMENT_LEFT, -1, 18, m.INK)


func _city_px(name: String) -> Vector2:
	for c in data["cities"]:
		if c["name"] == name:
			return _to_px(c["x"], c["y"])
	return Vector2.ZERO


func _on_map_input(ev: InputEvent) -> void:
	var mb := ev as InputEventMouseButton
	if mb == null or not mb.pressed or mb.button_index != MOUSE_BUTTON_LEFT:
		return
	var best := {}
	var best_d := 14.0
	for t in data.get("tournaments", []):
		var d := mb.position.distance_to(_city_px(t["city"]) + Vector2(16, -8))
		if d < best_d and (best.is_empty() or t["this_week"]):
			best = {"kind": "tournament", "item": t}
			best_d = d
	for s in data.get("schools", []):
		var d := mb.position.distance_to(_to_px(s["x"], s["y"]))
		if d < best_d:
			best = {"kind": "school", "item": s}
			best_d = d
	if not best.is_empty():
		selected_map = best
		_render()


# ---------------------------------------------------------------- screenshots
## A simple scout for --scoutweeks: chase rumors and clues, else watch home-region kids.
func auto_week() -> void:
	var acts := []
	var left := _hours_left()
	var rumored := {}
	for p in data["prospects"]:
		if p["stage"] == "rumor":
			rumored[p["region"]] = true
	for t in data["tournaments"]:
		if t["this_week"] and (rumored.has(t["region"]) or t["region"] == data["region"]) and left >= 4:
			acts.append({"kind": "tournament", "id": t["id"]})
			left -= 4
			break
	var visit := {}
	for p in data["prospects"]:
		if p["stage"] == "clue":
			visit[p["candidates"][int(data["week"]) % p["candidates"].size()]] = true
		elif p["stage"] == "observed" and p["looks"] >= 1.0:
			visit[p["school_id"]] = true
	for id in visit:
		if left < 2:
			break
		acts.append({"kind": "school", "id": id})
		left -= 2
	_send({"cmd": "scout_plan", "actions": acts})
