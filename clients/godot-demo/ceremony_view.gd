extends Control
## Year-end moments of our school: draft day (picks called one by one),
## graduation (third-years say goodbye) and freshmen arrival (siblings of
## graduates and scouted recruits first). Data comes from the bridge's
## "ceremony" field of an advance reply.

signal closed

const COLS := 4
const REVEAL_SECONDS := 1.1

var m   # main.gd
var title: Label
var subtitle: Label
var grid: GridContainer
var ok: Button
var pending: Array = []     # draft: [card, result row] still to be called
var timer: Timer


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
	panel.custom_minimum_size = Vector2(1000, 0)
	center.add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	panel.add_child(v)
	var head := VBoxContainer.new()
	head.add_theme_constant_override("separation", 4)
	v.add_child(m._pad(head, 24, 16))
	title = m._label("", 28, m.INK, m.title_font)
	head.add_child(title)
	subtitle = m._label("", 16, m.MUTED, m.bold_font)
	head.add_child(subtitle)
	v.add_child(m._rule())
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0, 520)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	v.add_child(scroll)
	grid = GridContainer.new()
	grid.columns = COLS
	grid.add_theme_constant_override("h_separation", 12)
	grid.add_theme_constant_override("v_separation", 12)
	scroll.add_child(m._pad(grid, 20, 16))
	v.add_child(m._rule())
	var foot := HBoxContainer.new()
	foot.alignment = BoxContainer.ALIGNMENT_END
	v.add_child(m._pad(foot, 16, 10))
	ok = m._button("확인", m.HI, m.INK, _on_ok)
	ok.custom_minimum_size.x = 140
	foot.add_child(ok)
	timer = Timer.new()
	timer.wait_time = REVEAL_SECONDS
	timer.timeout.connect(_reveal_next)
	add_child(timer)
	hide()


func _unhandled_key_input(ev: InputEvent) -> void:
	if visible and ev.pressed and (ev.is_action("ui_accept") or ev.is_action("ui_cancel")):
		_on_ok()
		get_viewport().set_input_as_handled()


## The button first calls every remaining pick at once, then closes.
func _on_ok() -> void:
	if pending.size():
		while pending.size():
			_reveal_next()
		return
	hide()
	closed.emit()


func open(c: Dictionary) -> void:
	for ch in grid.get_children():
		ch.queue_free()
	pending.clear()
	timer.stop()
	ok.text = "확인"
	match c["kind"]:
		"draft":
			_draft(c)
		"graduation":
			_graduation(c)
		"freshmen":
			_freshmen(c)
	show()


# ---------------------------------------------------------------- draft day
func _draft(c: Dictionary) -> void:
	title.text = "%d 신인 드래프트" % c["year"]
	var top = c.get("top")
	var sub := "전체 %d명 지명" % c["total"]
	var kinds: Dictionary = c.get("kinds", {})
	if kinds.size():
		var parts := []
		for k in ["고졸", "대졸", "얼리", "해외·독립"]:
			if kinds.has(k):
				parts.append("%s %d" % [k, kinds[k]])
		sub += " (%s)" % " · ".join(parts)
	if top != null:
		sub += " · 전체 1순위 %s (%s, %s)" % [top["name"], top["school"], m.POS_KO.get(top["position"], top["position"])]
	for a in c.get("alumni", []):   # our graduates drafted out of college
		sub += "\n졸업생 %s, %s에서 %d라운드 지명 (전체 %d순위)" % [a["name"], a["college"], a["round"], a["pick"]]
	subtitle.text = sub
	var drafted: Array = c["players"].filter(func(p): return p["pick"] != null)
	for p in c["players"]:
		var card := _card(p, "호명을 기다리는 중…", m.MUTED, p["season"], "")
		grid.add_child(card)
		card.modulate = Color(1, 1, 1, 0.55)
		if p["pick"] != null:
			pending.append([card, p])
	if c["players"].is_empty():
		grid.add_child(m._label("올해는 3학년이 없습니다.", 16, m.MUTED))
	elif drafted.is_empty():
		subtitle.text += " · 우리 학교 지명 없음"
		for card in grid.get_children():
			card.modulate = Color.WHITE
			_set_tag(card, "지명되지 않음", m.MUTED)
			_set_quote(card, _quote(card.get_meta("name"), ["아직 끝이 아닙니다. 다시 도전하겠습니다.",
				"여기서 배운 야구, 어디서든 이어가겠습니다.", "아쉽지만 후회는 없습니다."]))
	else:
		ok.text = "모두 보기"
		timer.start()


func _reveal_next() -> void:
	if pending.is_empty():
		timer.stop()
		ok.text = "확인"
		for card in grid.get_children():   # the rest were not called
			if card.modulate.a < 1.0:
				card.modulate = Color.WHITE
				_set_tag(card, "지명되지 않음", m.MUTED)
		return
	var item: Array = pending.pop_front()
	var card: Control = item[0]
	var p: Dictionary = item[1]
	card.modulate = Color.WHITE
	_set_tag(card, "%d라운드 지명! (전체 %d순위)" % [p["round"], p["pick"]], m.WARN)
	var lines := ["감독님, 프로에서 꼭 인사드리러 오겠습니다!", "꿈이 이루어졌습니다…!", "후배들아, 다음은 너희 차례다!"]
	if p["round"] == 1:
		lines = ["1라운드…! 믿기지가 않습니다!", "어머니, 해냈어요!"]
	_set_quote(card, _quote(p["name"], lines))
	var tw := create_tween()
	card.pivot_offset = card.size / 2
	card.scale = Vector2(1.08, 1.08)
	tw.tween_property(card, "scale", Vector2.ONE, 0.35).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	if pending.is_empty():
		_reveal_next()


# ---------------------------------------------------------------- graduation
func _graduation(c: Dictionary) -> void:
	title.text = "졸업식"
	# the school year starts in March, so its graduation falls in February of the next year
	subtitle.text = "%d년 2월 · 3학년 %d명이 학교를 떠납니다" % [c["year"] + 1, c["players"].size()]
	for p in c["players"]:
		var tag := "프로 지명 %d라운드" % p["round"] if p["round"] != null else "졸업"
		var lines := ["감독님, 3년 동안 감사했습니다.", "이 유니폼, 평생 잊지 않겠습니다.", "후배들아, 전국 제패는 너희가 해라!"]
		if p["round"] != null:
			lines = ["프로 무대에서 학교 이름을 알리겠습니다.", "여기서 시작한 야구, 프로에서 이어가겠습니다."]
		elif p["season"].begins_with("올해 출전"):
			lines = ["벤치에서도 함께여서 행복했습니다.", "응원석에서 늘 지켜보겠습니다."]
		grid.add_child(_card(p, tag, m.WARN if p["round"] != null else m.GRASS, p["season"], _quote(p["name"], lines)))
	if c["players"].is_empty():
		grid.add_child(m._label("올해는 졸업생이 없습니다.", 16, m.MUTED))


# ---------------------------------------------------------------- freshmen
func _freshmen(c: Dictionary) -> void:
	title.text = "신입생 입학"
	subtitle.text = "%d년 3월 · 새 얼굴 %d명" % [c["year"], c["players"].size()]
	for p in c["players"]:
		var tag: String = m.ORIGIN_KO.get(p["origin"], p["origin"])
		var color: Color = m.MUTED
		var r = p.get("relative")
		if r != null:
			var who := "형" if r["kind"] == "sibling" else "아버지"
			tag = "%s %s (%d 졸업%s)" % [who, r["name"], r["year"], ", 프로" if r["drafted"] else ""]
			color = m.DIRT
		elif p["origin"] == "scouted":
			color = m.GRASS
		if p["legend"]:
			tag = "★ " + tag
			color = m.WARN
		var hand := "%s투%s타" % ["우" if p["throws"] == "R" else "좌", "우" if p["bats"] == "R" else ("좌" if p["bats"] == "L" else "양")]
		var lines := ["잘 부탁드립니다!", "3년 안에 전국 우승, 하고 싶습니다.", "선배들처럼 되고 싶어요."]
		if r != null:
			lines = ["%s 이야기 듣고 이 학교에 왔습니다." % ("형" if r["kind"] == "sibling" else "아버지"),
				"%s보다 잘하는 게 목표입니다!" % ("형" if r["kind"] == "sibling" else "아버지")]
		grid.add_child(_card(p, tag, color, hand, _quote(p["name"], lines)))
	if c["players"].is_empty():
		grid.add_child(m._label("올해는 신입생이 없습니다.", 16, m.MUTED))


# ---------------------------------------------------------------- cards
func _card(p: Dictionary, tag: String, tag_color: Color, info: String, quote: String) -> Control:
	var card := PanelContainer.new()
	card.custom_minimum_size = Vector2(222, 0)
	card.add_theme_stylebox_override("panel", m._box(m.CARD, m.LINE, 8, 10, 1))
	card.set_meta("name", p["name"])
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	card.add_child(v)
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 10)
	v.add_child(top)
	var frame := PanelContainer.new()
	frame.add_theme_stylebox_override("panel", m._box(m.SEL, Color.TRANSPARENT, 6, 2))
	var face := Portrait.new()
	face.custom_minimum_size = Vector2(64, 64)
	face.set_look(p["look"])
	frame.add_child(face)
	top.add_child(frame)
	var who := VBoxContainer.new()
	who.add_theme_constant_override("separation", 2)
	top.add_child(who)
	who.add_child(m._label(p["name"], 19, m.INK, m.title_font))
	var g: Array = m._grade(p["overall"])
	var pos := HBoxContainer.new()
	pos.add_theme_constant_override("separation", 6)
	pos.add_child(m._label(m.POS_KO.get(p["position"], p["position"]), 14, m.MUTED, m.bold_font))
	pos.add_child(m._label("종합 %s %d" % [g[0], int(p["overall"])], 14, g[1], m.bold_font))
	who.add_child(pos)
	var t := _wrapped(tag, 14, tag_color, m.bold_font)
	t.name = "Tag"
	v.add_child(t)
	v.add_child(_wrapped(info, 13, m.MUTED))
	var q := _wrapped(quote, 14, m.INK)
	q.name = "Quote"
	v.add_child(q)
	return card


func _wrapped(text: String, size: int, color: Color, font: Font = null) -> Label:
	var l: Label = m._label(text, size, color, font, 200)
	l.clip_text = false
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	return l


func _set_tag(card: Control, text: String, color: Color) -> void:
	var l: Label = card.find_child("Tag", true, false)
	l.text = text
	l.add_theme_color_override("font_color", color)


func _set_quote(card: Control, text: String) -> void:
	(card.find_child("Quote", true, false) as Label).text = text


## A line in quotes, picked by name so the same player always says the same.
func _quote(name: String, lines: Array) -> String:
	return "“%s”" % lines[absi(hash(name)) % lines.size()]
