extends Control
## The head coach (hsb/coaches.py): who runs auto training and the games the
## manager misses while scouting, this year's candidates against the club's
## budget, and the one away-game guideline (번트·도루 적게/보통/많이).
##
## Data: the bridge's "coaches" command; "hire_coach" and "away_guideline".

const MONEY := [["parent_fees", "학부모 회비"], ["alumni", "동문회 후원"], ["school", "학교 지원금"], ["prizes", "대회 포상"]]
const COSTS := [["manager", "감독 급여"], ["assistants", "코치진 급여"], ["operating", "원정·장비·대회비"]]
const SMALL_BALL := [["less", "적게"], ["normal", "보통"], ["more", "많이"]]

var m   # main.gd
var body: VBoxContainer
var view := {}


func build(main) -> void:
	m = main
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	var dim := ColorRect.new()
	dim.color = Color(0.08, 0.06, 0.04, 0.6)
	dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(center)
	var panel: PanelContainer = m._panel()
	panel.custom_minimum_size = Vector2(1180, 0)
	center.add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	panel.add_child(v)
	var band := PanelContainer.new()
	var s: StyleBoxFlat = m._box(m.GRASS, Color.TRANSPARENT, 0, 8)
	s.corner_radius_top_left = 11
	s.corner_radius_top_right = 11
	band.add_theme_stylebox_override("panel", s)
	band.add_child(m._pad(m._label("수석코치", 14, Color("#f6f1e6"), m.bold_font), 18, 0))
	v.add_child(band)
	body = VBoxContainer.new()
	body.add_theme_constant_override("separation", 14)
	v.add_child(m._pad(body, 24, 18))
	v.add_child(m._rule())
	var foot := HBoxContainer.new()
	var gap := Control.new()
	gap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	foot.add_child(gap)
	var ok: Button = m._button("닫기", m.HI, m.INK, hide)
	ok.custom_minimum_size.x = 140
	foot.add_child(ok)
	v.add_child(m._pad(foot, 18, 10))
	hide()


func _unhandled_key_input(ev: InputEvent) -> void:
	if visible and ev.pressed and (ev.is_action("ui_accept") or ev.is_action("ui_cancel")):
		hide()
		get_viewport().set_input_as_handled()


func open() -> void:
	var reply: Dictionary = m._call({"cmd": "coaches"})
	if reply.is_empty():
		return
	view = reply["coaches"]
	_render()
	show()
	m.tutorial.tip("coach", true)


func _render() -> void:
	for c in body.get_children():
		c.queue_free()
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 18)
	body.add_child(top)
	var head = view.get("head")
	if head != null:
		var card := _coach_card(head, true)
		card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		top.add_child(card)
	top.add_child(_budget_box(view["budget"]))
	body.add_child(_guideline_row())
	body.add_child(m._label("올해 후보  ·  연봉이 남는 예산(%s만원) 안이어야 영입할 수 있다" % _won(view["budget"]["available"]),
		14, m.MUTED, m.bold_font))
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	body.add_child(row)
	for c in view["candidates"]:
		var card := _coach_card(c, false)
		card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_child(card)


func _won(v) -> String:
	var n := int(v)
	return "%d,%03d" % [n / 1000, n % 1000] if n >= 1000 else str(n)


func _stat(name: String, v: int) -> Control:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 8)
	h.add_child(m._label(name, 14, m.MUTED, null, 56))
	var g: Array = m._grade(v)
	h.add_child(m._label(g[0], 20, g[1], m.title_font, 22))
	h.add_child(m._label(str(v), 14, m.INK, m.bold_font))
	return h


func _coach_card(c: Dictionary, current: bool) -> Control:
	var b := PanelContainer.new()
	b.add_theme_stylebox_override("panel", m._box(m.CARD, m.GRASS if current else m.LINE, 12, 14, 2))
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	b.add_child(v)
	var name_row := HBoxContainer.new()
	name_row.add_theme_constant_override("separation", 10)
	name_row.add_child(m._label(c["name"], 24 if current else 20, m.INK, m.title_font))
	name_row.add_child(m._label("%d세" % int(c["age"]), 14, m.MUTED))
	v.add_child(name_row)
	var tag := "%s · %s" % [c["philosophy_ko"], c["background_ko"]]
	v.add_child(m._label(tag, 14, m.DIRT if c.get("alumni", false) else m.MUTED, m.bold_font))
	v.add_child(m._rule())
	var stats := HBoxContainer.new()
	stats.add_theme_constant_override("separation", 18)
	stats.add_child(_stat("지도력", int(c["teaching"])))
	stats.add_child(_stat("용병술", int(c["game_sense"])))
	v.add_child(stats)
	v.add_child(m._kv("주간 코치 시간", "+%d시간 (스카우트·전학용)" % int(c["extra_hours"])))
	v.add_child(m._kv("연봉", "%s만원" % _won(c["salary"])))
	if current:
		v.add_child(m._kv("재임", "%d년째" % (int(c["years"]) + 1)))
		var note: Label = m._label("자동 훈련은 이 코치의 방침(%s)을 따르고, 지도력만큼 효과가 난다. 감독이 스카우트로 자리를 비운 주의 경기는 이 코치가 지침대로 지휘한다." % c["philosophy_ko"], 13, m.MUTED)
		note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		note.custom_minimum_size.x = 560
		v.add_child(note)
	else:
		var ok: bool = c.get("affordable", false)
		var hire: Button = m._button("영입하기" if ok else "예산 부족", m.GRASS if ok else m.SEL,
			Color.WHITE if ok else m.MUTED, _hire.bind(c["id"]))
		hire.disabled = not ok
		v.add_child(hire)
	return b


func _budget_box(bud: Dictionary) -> Control:
	var b := PanelContainer.new()
	b.custom_minimum_size.x = 360
	b.add_theme_stylebox_override("panel", m._box(m.BG, m.LINE, 12, 14, 1))
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 2)
	b.add_child(v)
	v.add_child(m._label("올해 야구부 예산 (만원)", 14, m.MUTED, m.bold_font))
	for row in MONEY:
		if int(bud[row[0]]) > 0:
			v.add_child(m._kv(row[1], "+" + _won(bud[row[0]])))
	for row in COSTS:
		v.add_child(m._kv(row[1], "−" + _won(bud[row[0]])))
	v.add_child(m._rule())
	v.add_child(m._kv("수석코치 몫", _won(bud["available"])))
	var hint: Label = m._label("동문회 후원은 성적과 프로에 간 졸업생 수를 따라 오르내린다.", 12, m.MUTED)
	hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(hint)
	return b


func _guideline_row() -> Control:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 8)
	h.add_child(m._label("감독 부재 시 지침  ·  번트·도루", 15, m.INK, m.bold_font))
	for opt in SMALL_BALL:
		var t: Button = m._toggle(opt[1], _set_small_ball.bind(opt[0]))
		t.button_pressed = view["small_ball"] == opt[0]
		h.add_child(t)
	h.add_child(m._label("  투수 교체 기준과 에이스 등판은 투수 운영 계획을 따른다", 13, m.MUTED))
	return h


func _set_small_ball(key: String) -> void:
	var reply: Dictionary = m._call({"cmd": "away_guideline", "small_ball": key})
	if reply.is_empty():
		return
	view = reply["coaches"]
	_render()


func _hire(id: String) -> void:
	var reply: Dictionary = m._call({"cmd": "hire_coach", "coach_id": id})
	if reply.is_empty():
		return
	view = reply["coaches"]
	for n in reply.get("news", []):
		m._log("[b][color=#1f5c3a]%s[/color][/b]" % n)
	_render()
