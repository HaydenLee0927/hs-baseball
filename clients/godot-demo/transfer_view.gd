extends HBoxContainer
## Stove-league screen (스토브리그: 전학·영입 면담). Two lists in one system:
## our 1st/2nd-years (keep them: their wish to move is a range, who called
## them, what we promised) and the transfer market (players at other schools
## who want out). Talks cost this week's coach hours, like map scouting.
## Talks to the engine through main.gd's bridge ("transfers", "transfer_plan").

const STAT_KO := {"velocity": "구속", "stuff": "구위", "control": "제구", "stamina": "스태미나",
	"contact": "컨택", "power": "파워", "eye": "선구안", "speed": "주력", "fielding": "수비"}

var m   # main.gd
var data := {}
var side := "mine"         # "mine" (지킬 선수) or "market" (데려올 선수)
var selected := ""
var offer := {}            # promise key -> true, for the next talk

var hours_box: VBoxContainer
var plan_box: VBoxContainer
var rule_box: VBoxContainer
var log_text: RichTextLabel
var side_buttons := {}
var banner: Label
var list_box: VBoxContainer
var detail_box: VBoxContainer


func build(main) -> void:
	m = main
	add_theme_constant_override("separation", 12)
	size_flags_vertical = Control.SIZE_EXPAND_FILL

	var left := VBoxContainer.new()
	left.custom_minimum_size.x = 300
	left.add_theme_constant_override("separation", 10)
	add_child(left)
	hours_box = _card(left, "이번 주 코치 시간")
	plan_box = _card(left, "이번 주 면담 계획")
	rule_box = _card(left, "전학 규정 (6개월 출장정지)")
	var lp: PanelContainer = m._panel()
	lp.size_flags_vertical = Control.SIZE_EXPAND_FILL
	left.add_child(lp)
	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 0)
	lp.add_child(lv)
	lv.add_child(m._pad(m._label("스토브리그 소식", 17, m.INK, m.title_font), 12, 6))
	lv.add_child(m._rule())
	log_text = RichTextLabel.new()
	log_text.bbcode_enabled = true
	log_text.size_flags_vertical = Control.SIZE_EXPAND_FILL
	log_text.add_theme_font_size_override("normal_font_size", 13)
	var lpad: Control = m._pad(log_text, 10, 6)
	lpad.size_flags_vertical = Control.SIZE_EXPAND_FILL
	lv.add_child(lpad)

	var right: PanelContainer = m._panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	add_child(right)
	var dv := VBoxContainer.new()
	dv.add_theme_constant_override("separation", 0)
	right.add_child(dv)
	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 8)
	dv.add_child(m._pad(head, 12, 8))
	var t: Label = m._label("스토브리그", 20, m.INK, m.title_font)
	t.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	head.add_child(t)
	for s in [["mine", "지킬 선수 (우리 팀)"], ["market", "데려올 선수 (전학 시장)"]]:
		var b: Button = m._toggle(s[1], _set_side.bind(s[0]))
		head.add_child(b)
		side_buttons[s[0]] = b
	dv.add_child(m._rule())
	banner = m._label("", 13, m.MUTED)
	banner.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	dv.add_child(m._pad(banner, 12, 6))
	var sc := ScrollContainer.new()
	sc.custom_minimum_size.y = 220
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
	_set_data(m._call({"cmd": "transfers"}))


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
	_set_data(m._call({"cmd": "transfer_plan", "actions": acts}))


func _hours_left() -> float:
	var h: Dictionary = data["hours"]
	return h["budget"] - h["planned"] - h["scouting"] - h["observation"] - h["reserved"]


func _set_side(s: String) -> void:
	side = s
	selected = ""
	offer = {}
	_render()


# ---------------------------------------------------------------- render
func _clear(box: Node) -> void:
	for c in box.get_children():
		box.remove_child(c)
		c.queue_free()


func _render() -> void:
	if data.is_empty():
		return
	for s in side_buttons:
		side_buttons[s].set_pressed_no_signal(s == side)
	_render_hours()
	_render_plan()
	_render_rule()
	_render_log()
	_render_list()
	_render_detail()


func _render_hours() -> void:
	_clear(hours_box)
	var h: Dictionary = data["hours"]
	var bar := HBoxContainer.new()
	bar.add_theme_constant_override("separation", 2)
	hours_box.add_child(bar)
	var used := [[h["planned"], m.DIRT], [h["scouting"], Color("#8d6e3f")], [h["observation"], Color("#1f6f8b")], [h["reserved"], m.WARN]]
	var n := 0
	for u in used:
		for i in int(u[0]):
			bar.add_child(_cell(u[1]))
			n += 1
	for i in int(h["budget"]) - n:
		bar.add_child(_cell(m.GRASS))
	var lost := roundi(60.0 * (h["budget"] - _hours_left()) / h["budget"])
	hours_box.add_child(m._label("면담 %d시간 · 스카우트 %d시간 · 훈련 %d시간 (훈련 효율 -%d%%)" % [h["planned"], h["scouting"], _hours_left(), lost], 13, m.INK))
	if h["reserved"] > 0:
		hours_box.add_child(m._label("약속으로 묶인 시간 %d시간 (개인 지도)" % h["reserved"], 12, m.WARN))


func _cell(c: Color) -> ColorRect:
	var r := ColorRect.new()
	r.color = c
	r.custom_minimum_size = Vector2(22, 14)
	return r


func _render_plan() -> void:
	_clear(plan_box)
	var acts: Array = data.get("actions", [])
	if not data["open"]:
		plan_box.add_child(m._label("스토브리그 기간에만 면담할 수 있습니다.", 13, m.MUTED))
		return
	if acts.is_empty():
		plan_box.add_child(m._label("없음: 감독은 이번 주 훈련만 지도합니다.", 13, m.MUTED))
	for i in acts.size():
		var a: Dictionary = acts[i]
		var h := HBoxContainer.new()
		plan_box.add_child(h)
		var p := _find(a["id"])
		var l: Label = m._label("%s · %s  %d시간" % [data["action_names"][a["kind"]], p.get("name", ""), data["costs"][a["kind"]]], 13, m.INK)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		l.clip_text = true
		h.add_child(l)
		var x := Button.new()
		x.text = "×"
		x.flat = true
		x.pressed.connect(_plan_with.bind([], i))
		h.add_child(x)


func _render_rule() -> void:
	_clear(rule_box)
	var b: Dictionary = data["ban"]
	var l: Label
	if b["weeks"] == 0:
		l = m._label("우리 학교 등록 %d명 (%d명 미만): 데려온 선수는 %s." % [b["roster"], b["limit"], b["until"]], 13, m.INK)
	else:
		l = m._label("우리 학교 등록 %d명 (%d명 이상): 데려온 선수는 %d주 출장정지, %s 출전." % [b["roster"], b["limit"], b["weeks"], b["until"]], 13, m.INK)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	rule_box.add_child(l)
	if b["lost_weeks"] > 0:
		var w: Label = m._label("지금 전학하면 내년 시즌 %d주를 놓칩니다. 늦을수록 더 놓칩니다." % b["lost_weeks"], 12, m.WARN)
		w.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		rule_box.add_child(w)


func _render_log() -> void:
	log_text.clear()
	var rs: Array = data["log"].duplicate()
	rs.reverse()
	if rs.is_empty():
		log_text.append_text("[color=#6b6155]스토브리그는 드래프트 다음 주부터 %d주 동안 열립니다.[/color]" % (data["last_week"] - data["first_week"] + 1))
	for r in rs:
		log_text.append_text(r + "\n")


func _rows() -> Array:
	return data["mine"] if side == "mine" else data["market"]


func _find(id: String) -> Dictionary:
	for p in data["mine"] + data["market"]:
		if p["id"] == id:
			return p
	return {}


func _render_list() -> void:
	_clear(list_box)
	if not data["open"]:
		banner.text = "지금은 %s. 스토브리그(전학·영입 면담)는 드래프트 다음 주부터 열립니다. 전학 의향은 범위로만 보이고, 면담할수록 좁아집니다." % data["label"]
	elif side == "mine":
		banner.text = "스토브리그 %d주 남음. 다른 학교가 접촉하면 2주 뒤 선수와 가족이 결정합니다. 면담하면 가치관과 접촉한 학교를 알 수 있고, 약속은 바로 의무가 됩니다." % data["weeks_left"]
	else:
		banner.text = "스토브리그 %d주 남음. 전학을 원한다는 소문이 난 선수들입니다. 면담하면 2주 뒤 결정하고, 그 선수의 가치관에 맞는 제안이어야 옵니다." % data["weeks_left"]
	var rows := _rows()
	if rows.is_empty():
		var empty := "1·2학년이 없습니다." if side == "mine" else "아직 들려온 소문이 없습니다."
		list_box.add_child(m._pad(m._label(empty, 13, m.MUTED), 12, 10))
	for p in rows:
		list_box.add_child(_row(p))


func _row(p: Dictionary) -> Control:
	var pc := PanelContainer.new()
	var on: bool = p["id"] == selected
	pc.add_theme_stylebox_override("panel", m._box(m.SEL if on else Color.TRANSPARENT, Color.TRANSPARENT, 0, 6))
	pc.mouse_filter = Control.MOUSE_FILTER_STOP
	pc.gui_input.connect(func(ev):
		if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT:
			if selected != p["id"]:
				offer = {}
			selected = p["id"]
			_render())
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 8)
	pc.add_child(m._pad(h, 10, 2))
	h.add_child(m._label(p["name"], 15, m.INK, m.bold_font, 70))
	h.add_child(m._label("%d학년" % p["grade"], 13, m.MUTED, null, 40))
	h.add_child(m._label(p["desc"], 13, m.MUTED, null, 84))
	if side == "mine":
		h.add_child(_wish(p["desire"], 130))
		var calls: Array = p.get("approaches", [])
		var status := ""
		if calls.size():
			status = "접촉: " + ", ".join(calls)
			if p.get("decide_in") != null:
				status += "  (결정 %s)" % ("이번 주" if p["decide_in"] == 0 else "%d주 뒤" % p["decide_in"])
		elif p["retain"].size():
			status = "약속: " + ", ".join(p["retain"])
		h.add_child(m._label(status, 13, m.WARN if calls.size() else m.INK))
	else:
		h.add_child(m._label(p["school"], 13, m.INK, null, 60))
		var r: Dictionary = p["report"]
		var sum := ""
		if r.has("velocity"):
			sum = "%d~%dkm · 제구 %s" % [r["velocity"][0], r["velocity"][1], _letters(r["control"])]
		elif r.has("contact"):
			sum = "컨택 %s · 파워 %s" % [_letters(r["contact"]), _letters(r["power"])]
		h.add_child(m._label(sum, 13, m.INK, null, 150))
		h.add_child(m._label(_market_status(p), 13, m.WARN if p.get("joined_us") else m.MUTED))
	return pc


func _market_status(p: Dictionary) -> String:
	if p["result"] != null:
		if p["joined_us"]:
			return "우리 학교로 전학"
		return "잔류" if p["result"] == p["school"] else "%s(으)로 전학" % p["result"]
	if p["decide_in"] != null:
		return "결정 %s" % ("이번 주" if p["decide_in"] == 0 else "%d주 뒤" % p["decide_in"])
	return ""


## A 0-100 wish range as a small bar: the shaded part is where it may be.
func _wish(r: Array, width: int) -> Control:
	var box := HBoxContainer.new()
	box.add_theme_constant_override("separation", 6)
	var bar := Control.new()
	bar.custom_minimum_size = Vector2(width - 50, 12)
	bar.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	bar.draw.connect(func():
		var w := bar.size.x
		bar.draw_rect(Rect2(0, 0, w, 12), m.LINE)
		var c: Color = m.WARN if r[0] >= 50 else m.DIRT if r[1] >= 50 else m.GRASS
		bar.draw_rect(Rect2(w * r[0] / 100.0, 0, max(2.0, w * (r[1] - r[0]) / 100.0), 12), c)
		bar.draw_line(Vector2(w * 0.5, -2), Vector2(w * 0.5, 14), m.INK, 1.0))
	box.add_child(bar)
	box.add_child(m._label("%d~%d" % r, 12, m.INK))
	return box


func _letters(r: Array) -> String:
	var a: String = m._grade(r[0])[0]
	var b: String = m._grade(r[1])[0]
	return a if a == b else "%s~%s" % [a, b]


func _render_detail() -> void:
	_clear(detail_box)
	var p := _find(selected)
	if p.is_empty():
		detail_box.add_child(m._label("목록에서 선수를 고르세요.", 13, m.MUTED))
		return
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 12)
	detail_box.add_child(top)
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
	who.add_child(m._label(p["name"], 24, m.INK, m.title_font))
	var info := "%d학년 %s" % [p["grade"], p["desc"]]
	if p.has("school"):
		info += " · %s (%s) · 고향 %s" % [p["school"], p["region"], p["home"]]
	who.add_child(m._label(info, 13, m.MUTED))
	detail_box.add_child(m._kv("올해 기록", p["season"]))
	if side == "mine":
		_detail_mine(p)
	else:
		_detail_market(p)


func _detail_mine(p: Dictionary) -> void:
	var row := HBoxContainer.new()
	row.add_child(m._label("전학 의향", 15, m.MUTED, null, 90))
	row.add_child(_wish(p["desire"], 220))
	detail_box.add_child(row)
	detail_box.add_child(m._kv("사기", "%d" % p["morale"]))
	detail_box.add_child(m._kv("가치관", p.get("values", "면담하면 알 수 있음")))
	if p.has("approaches"):
		detail_box.add_child(m._kv("접촉한 학교", ", ".join(p["approaches"])))
	if p["retain"].size():
		detail_box.add_child(m._kv("한 약속", ", ".join(p["retain"])))
	_talk_controls(p, data["promises_keep"], "남아 달라고 할 때 약속 (최대 %d개, 바로 의무가 됩니다)")


func _detail_market(p: Dictionary) -> void:
	var r: Dictionary = p["report"]
	detail_box.add_child(m._section("관찰 리포트 (연습 관찰 %d회 · 볼수록 범위가 좁아짐)" % int(p["looks"])))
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
	detail_box.add_child(m._kv("가치관", p.get("values", "면담하면 알 수 있음")))
	if p.has("rivals"):
		detail_box.add_child(m._kv("다른 제안", ", ".join(p["rivals"]) if p["rivals"].size() else "없음"))
	if p["offer"] != null:
		detail_box.add_child(m._kv("우리 제안", ", ".join(p["offer"]) if p["offer"].size() else "면담만 (약속 없음)"))
	var status := _market_status(p)
	if status != "":
		detail_box.add_child(m._kv("상태", status))
	if p["result"] != null:
		return
	if data["open"]:
		var cost: float = data["costs"]["watch"]
		detail_box.add_child(_act_button("연습 관찰  +%d시간" % cost, cost, {"kind": "watch", "id": p["id"]}))
	_talk_controls(p, data["promises_recruit"], "영입 제안 (최대 %d개, 오면 의무가 됩니다)")


func _talk_controls(p: Dictionary, promises: Dictionary, title: String) -> void:
	if not data["open"]:
		return
	detail_box.add_child(m._section(title % data["max_promises"]))
	var picked := 0
	for k in offer:
		if offer[k]:
			picked += 1
	for k in promises:
		var cb := CheckBox.new()
		cb.text = promises[k]
		cb.add_theme_font_size_override("font_size", 13)
		cb.button_pressed = offer.get(k, false)
		cb.disabled = not cb.button_pressed and picked >= data["max_promises"]
		cb.toggled.connect(func(on):
			offer[k] = on
			_render_detail())
		detail_box.add_child(cb)
	var keys := []
	for k in offer:
		if offer[k] and promises.has(k):
			keys.append(k)
	var cost: float = data["costs"]["interview"]
	detail_box.add_child(_act_button("선수·학부모 면담  +%d시간" % cost, cost, {"kind": "interview", "id": p["id"], "offer": keys}))


func _act_button(text: String, cost: float, action: Dictionary) -> Button:
	var b: Button = m._button(text, m.GRASS, Color.WHITE, _plan_with.bind([action]))
	b.custom_minimum_size.y = 34
	if cost > _hours_left():
		b.disabled = true
		b.tooltip_text = "이번 주 코치 시간이 부족합니다"
	for a in data.get("actions", []):
		if a.get("kind") == action.get("kind") and a.get("id") == action.get("id"):
			b.disabled = true
			b.text = "계획에 있음"
	return b
