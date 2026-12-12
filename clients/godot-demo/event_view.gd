extends Control
## Special events (특수 이벤트) on screen: the omen (전조) as a newspaper-style
## slip in the corner, the decision card with its choices, and the consequence
## card (right after a choice, when an unanswered decision took its default,
## or when an old choice comes back weeks later).
##
## Data: the bridge's "decisions", "notices" and "club" in an advance reply,
## and "choose" replies. Event pictures are optional, swappable files:
## art/<style>/events/<event>.png (e.g. art/pixel/events/bullying.png). Without
## one the card shows the portraits of the players involved.

signal finished   # every queued card has been closed

const OMEN_SECONDS := 7.0
const DECIDE := Color("#b8693a")      # decision band
const AFTER := Color("#7a2e1c")       # consequence band
const OMEN := Color("#4a3f6b")        # 전조 ink
const GROUP_KO := {"school": "학교", "alumni": "동문회", "parents": "학부모회"}
const FOLLOW_KO := "그때의 선택이 돌아왔다"

var m   # main.gd
var queue: Array = []           # [{"type": "decision"/"result", ...}]
var current := {}
var card: PanelContainer
var band: PanelContainer
var band_label: Label
var art_row: HBoxContainer
var title: Label
var text: Label
var body: VBoxContainer
var foot: HBoxContainer
var omen_slip: PanelContainer
var omen_text: Label
var omen_timer: Timer
var confirm: ConfirmationDialog
var _confirm_answer := false
var _option_buttons: Array = []


func build(main) -> void:
	m = main
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE

	# --- the card (modal)
	var modal := Control.new()
	modal.name = "Modal"
	modal.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	modal.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(modal)
	var dim := ColorRect.new()
	dim.color = Color(0.08, 0.06, 0.04, 0.6)
	dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	modal.add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	modal.add_child(center)
	card = m._panel()
	card.custom_minimum_size = Vector2(720, 0)
	center.add_child(card)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	card.add_child(v)
	band = PanelContainer.new()
	v.add_child(band)
	band_label = m._label("", 14, Color("#f6f1e6"), m.bold_font)
	band.add_child(m._pad(band_label, 18, 0))
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 18)
	v.add_child(m._pad(top, 22, 18))
	art_row = HBoxContainer.new()
	art_row.add_theme_constant_override("separation", 8)
	art_row.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	top.add_child(art_row)
	var words := VBoxContainer.new()
	words.add_theme_constant_override("separation", 8)
	top.add_child(words)
	title = m._label("", 30, m.INK, m.title_font)
	words.add_child(title)
	text = m._label("", 16)
	text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	text.custom_minimum_size.x = 460
	words.add_child(text)
	v.add_child(m._rule())
	body = VBoxContainer.new()
	body.add_theme_constant_override("separation", 8)
	v.add_child(m._pad(body, 22, 14))
	v.add_child(m._rule())
	foot = HBoxContainer.new()
	foot.add_theme_constant_override("separation", 12)
	v.add_child(m._pad(foot, 18, 10))
	modal.hide()

	# --- the omen slip (not modal: the week goes on)
	omen_slip = PanelContainer.new()
	omen_slip.add_theme_stylebox_override("panel", m._box(Color("#f7f1df"), OMEN, 4, 12, 2))
	omen_slip.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
	omen_slip.offset_left = -440
	omen_slip.offset_right = -24
	omen_slip.offset_top = -170
	omen_slip.offset_bottom = -24
	omen_slip.grow_vertical = Control.GROW_DIRECTION_BEGIN
	omen_slip.mouse_filter = Control.MOUSE_FILTER_STOP
	omen_slip.tooltip_text = "클릭하면 닫힙니다"
	omen_slip.gui_input.connect(func(ev):
		if ev is InputEventMouseButton and ev.pressed:
			omen_slip.hide())
	add_child(omen_slip)
	var ov := VBoxContainer.new()
	ov.add_theme_constant_override("separation", 4)
	omen_slip.add_child(ov)
	ov.add_child(m._label("전조  ·  눈여겨볼 일", 13, OMEN, m.bold_font))
	omen_text = m._label("", 15, m.INK)
	omen_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	omen_text.custom_minimum_size.x = 370
	ov.add_child(omen_text)
	ov.add_child(m._label("지금 손을 쓰면 막을 수 있을지도 모른다.", 12, m.MUTED))
	omen_slip.hide()
	omen_timer = Timer.new()
	omen_timer.one_shot = true
	omen_timer.timeout.connect(omen_slip.hide)
	add_child(omen_timer)

	confirm = ConfirmationDialog.new()
	confirm.title = "정하지 않은 일"
	confirm.ok_button_text = "그대로 진행"
	confirm.cancel_button_text = "결정하러 가기"
	confirm.add_theme_stylebox_override("panel", m._box(m.CARD, Color.TRANSPARENT, 0, 16))
	var frame: StyleBoxFlat = m._box(DECIDE, Color.TRANSPARENT, 8, 0)
	frame.expand_margin_top = 34
	frame.set_expand_margin(SIDE_LEFT, 4)
	frame.set_expand_margin(SIDE_RIGHT, 4)
	frame.set_expand_margin(SIDE_BOTTOM, 4)
	confirm.add_theme_stylebox_override("embedded_border", frame)
	confirm.add_theme_stylebox_override("embedded_unfocused_border", frame)
	confirm.add_theme_color_override("title_color", Color.WHITE)
	confirm.add_theme_font_override("title_font", m.bold_font)
	confirm.get_label().add_theme_color_override("font_color", m.INK)
	for pair in [[confirm.get_ok_button(), m.SEL, m.INK], [confirm.get_cancel_button(), DECIDE, Color.WHITE]]:
		var b: Button = pair[0]
		b.custom_minimum_size = Vector2(130, 40)
		for st in ["normal", "hover", "pressed", "focus"]:
			b.add_theme_stylebox_override(st, m._box(pair[1] if st != "focus" else Color.TRANSPARENT, m.HI if st == "focus" else Color.TRANSPARENT, 8, 10, 2 if st == "focus" else 0))
		for st in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
			b.add_theme_color_override(st, pair[2])
		b.add_theme_font_override("font", m.bold_font)
	add_child(confirm)


func is_open() -> bool:
	return $Modal.visible


func _unhandled_key_input(ev: InputEvent) -> void:
	if not is_open() or not ev.pressed or ev.echo:
		return
	if current.get("type") == "decision" and ev.keycode >= KEY_1 and ev.keycode < KEY_1 + _option_buttons.size():
		_option_buttons[ev.keycode - KEY_1].pressed.emit()
	elif current.get("type") == "decision" and ev.is_action("ui_cancel"):
		_later()
	elif current.get("type") == "result" and (ev.is_action("ui_accept") or ev.is_action("ui_cancel")):
		_next()
	else:
		return
	get_viewport().set_input_as_handled()


# ---------------------------------------------------------------- entry points
## After a week: omens go to the slip; consequences first, then new decisions.
## Waits for the week's other screens (result, ceremony) to close.
func show_week(reply: Dictionary) -> void:
	var omens: Array = []
	var results: Array = []
	for n in reply.get("notices", []):
		match n["kind"]:
			"omen":
				omens.append(n["text"])
			"decision":
				pass
			_:
				results.append(n)
	if omens.size():
		_show_omen("\n".join(omens))
	for n in results:
		queue.append({"type": "result", "notices": [n]})
	for d in reply.get("decisions", []):
		queue.append({"type": "decision", "decision": d})
	if queue.is_empty():
		return
	while m.result_popup.visible or m.ceremony_view.visible:
		await get_tree().process_frame
	if not is_open():
		_next()


## Reopen an open decision from the header button.
func open_decision(d: Dictionary) -> void:
	queue.push_front({"type": "decision", "decision": d})
	_next()


## Before advancing with decisions left open. Returns true to advance anyway.
func confirm_open_decisions() -> bool:
	var ds: Array = m.decisions
	if ds.is_empty():
		return true
	var lines := []
	for d in ds:
		lines.append("· %s → '%s'" % [d["title"], _label_of(d, d["default"])])
	confirm.dialog_text = "아직 정하지 않은 일이 있습니다. 이대로 진행하면 기본 선택으로 처리됩니다.\n\n" + "\n".join(lines)
	_confirm_answer = false
	var ok := func(): _confirm_answer = true
	confirm.confirmed.connect(ok, CONNECT_ONE_SHOT)
	confirm.popup_centered()
	await confirm.visibility_changed
	if confirm.confirmed.is_connected(ok):
		confirm.confirmed.disconnect(ok)
	if not _confirm_answer:
		open_decision(ds[0])
	return _confirm_answer


# ---------------------------------------------------------------- cards
func _next() -> void:
	if queue.is_empty():
		current = {}
		$Modal.hide()
		finished.emit()
		return
	current = queue.pop_front()
	if current["type"] == "decision":
		_decision_card(current["decision"])
	else:
		_result_card(current["notices"], current.get("choice_label", ""), current.get("club_before", {}))
	omen_slip.hide()
	$Modal.show()


func _clear() -> void:
	for box in [art_row, body, foot]:
		for c in box.get_children():
			c.queue_free()
	_option_buttons = []


func _set_band(color: Color, words: String) -> void:
	band.add_theme_stylebox_override("panel", m._box(color, Color.TRANSPARENT, 0, 8))
	var s: StyleBoxFlat = band.get_theme_stylebox("panel")
	s.corner_radius_top_left = 11
	s.corner_radius_top_right = 11
	band_label.text = words


func _decision_card(d: Dictionary) -> void:
	_clear()
	_set_band(DECIDE, "감독의 결단  ·  %s" % m.state.get("label", ""))
	_art(d["event"], d.get("actors", {}).values())
	title.text = d["title"]
	text.text = d["text"]
	for i in d["options"].size():
		var o: Dictionary = d["options"][i]
		var b := _option_button(i + 1, o, o["key"] == d["default"])
		b.pressed.connect(_choose.bind(d, o))
		body.add_child(b)
		_option_buttons.append(b)
	foot.add_child(m._label("다음 주까지 정하지 않으면 '%s'(으)로 처리됩니다." % _label_of(d, d["default"]), 13, m.MUTED))
	var gap := Control.new()
	gap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	foot.add_child(gap)
	foot.add_child(m._button("나중에 정하기", m.SEL, m.INK, _later))


func _option_button(n: int, o: Dictionary, is_default: bool) -> Button:
	var b := Button.new()
	b.custom_minimum_size = Vector2(0, 58)
	b.add_theme_stylebox_override("normal", m._box(m.BG, m.LINE, 8, 12, 1))
	b.add_theme_stylebox_override("hover", m._box(m.SEL, DECIDE, 8, 12, 2))
	b.add_theme_stylebox_override("pressed", m._box(m.SEL, DECIDE, 8, 12, 2))
	b.add_theme_stylebox_override("focus", m._box(Color.TRANSPARENT, m.HI, 8, 12, 2))
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	row.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	row.offset_left = 12
	row.offset_right = -12
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(row)
	var num: Label = m._label(str(n), 22, DECIDE, m.title_font)
	num.mouse_filter = Control.MOUSE_FILTER_IGNORE
	num.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	row.add_child(num)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 0)
	col.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	col.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(col)
	col.add_child(m._label(o["label"] + ("   (기본)" if is_default else ""), 16, m.INK, m.bold_font))
	if o.get("hint", "") != "":
		col.add_child(m._label(o["hint"], 13, m.MUTED))
	return b


func _result_card(notices: Array, choice_label: String, before: Dictionary) -> void:
	_clear()
	var n: Dictionary = notices[0]
	var follow: bool = n["kind"] != "event_result"
	var band_words := "선택의 결과"
	if n.get("defaulted", false):
		band_words = "결정을 미룬 결과"
	elif follow:
		band_words = FOLLOW_KO
	_set_band(AFTER if follow else m.GRASS, band_words)
	var ids := []
	if n.get("player_id") != null:
		ids.append(n["player_id"])
	_art(str(n.get("event", "")), ids)
	title.text = n.get("title", "") if n.get("title", "") != "" else "소식"
	if choice_label != "":
		body.add_child(m._label("선택: " + choice_label, 13, m.MUTED, m.bold_font))
	var t: String = n["text"]
	if n.get("defaulted", false):   # the engine prefixes "(결정을 미뤄 ...) "
		var cut := t.find(") ")
		if t.begins_with("(") and cut > 0:
			body.add_child(m._label(t.substr(1, cut - 1), 13, m.MUTED, m.bold_font))
			t = t.substr(cut + 2)
	text.text = t
	for extra in notices.slice(1):
		var l: Label = m._label("· " + extra["text"], 14)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		body.add_child(l)
	_club_changes(before)
	if body.get_child_count() == 0:
		body.add_child(m._label("이 일은 오래 기억될 것이다.", 13, m.MUTED))
	var gap := Control.new()
	gap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	foot.add_child(gap)
	var ok: Button = m._button("확인", m.HI, m.INK, _next)
	ok.custom_minimum_size.x = 120
	foot.add_child(ok)


## Discipline and support that moved since `before`, as small chips.
func _club_changes(before: Dictionary) -> void:
	if before.is_empty():
		return
	var after: Dictionary = m.club
	var chips := HBoxContainer.new()
	chips.add_theme_constant_override("separation", 8)
	var rows := [["기강", before.get("discipline", 0), after.get("discipline", 0)]]
	for g in GROUP_KO:
		rows.append(["%s 지지" % GROUP_KO[g], before.get("support", {}).get(g, 0), after.get("support", {}).get(g, 0)])
	for r in rows:
		var dv := int(r[2]) - int(r[1])
		if dv == 0:
			continue
		var c := PanelContainer.new()
		c.add_theme_stylebox_override("panel", m._box(m.UP if dv > 0 else m.WARN, Color.TRANSPARENT, 6, 6))
		c.add_child(m._label("%s %+d" % [r[0], dv], 13, Color.WHITE, m.bold_font))
		chips.add_child(c)
	if after.get("ban_weeks_left", 0) > before.get("ban_weeks_left", 0):
		var c := PanelContainer.new()
		c.add_theme_stylebox_override("panel", m._box(m.WARN, Color.TRANSPARENT, 6, 6))
		c.add_child(m._label("대회 출전 정지 %d주" % after["ban_weeks_left"], 13, Color.WHITE, m.bold_font))
		chips.add_child(c)
	if chips.get_child_count():
		body.add_child(chips)
	else:
		chips.free()


## The event's picture if there is one, else the faces of the players involved.
func _art(event: String, ids: Array) -> void:
	var path := "res://art/%s/events/%s.png" % [Portrait.ART_STYLE, event]
	if event != "" and ResourceLoader.exists(path):
		var r := TextureRect.new()
		r.texture = load(path)
		r.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		r.custom_minimum_size = Vector2(160, 160)
		r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		r.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		art_row.add_child(r)
		return
	var shown := 0
	for id in ids:
		var p: Dictionary = m._find(str(id))
		if p.is_empty() or shown >= 2:
			continue
		shown += 1
		var col := VBoxContainer.new()
		col.add_theme_constant_override("separation", 4)
		art_row.add_child(col)
		var frame := PanelContainer.new()
		frame.add_theme_stylebox_override("panel", m._box(m.SEL, m.LINE, 8, 2, 1))
		col.add_child(frame)
		var face := Portrait.new()
		face.custom_minimum_size = Vector2(96, 96)
		face.set_look(p["look"])
		frame.add_child(face)
		var who: Label = m._label("%s · %d학년" % [p["name"], p["grade"]], 13, m.MUTED, m.bold_font)
		who.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		col.add_child(who)


# ---------------------------------------------------------------- actions
func _choose(d: Dictionary, o: Dictionary) -> void:
	var before: Dictionary = m.club.duplicate(true)
	var reply: Dictionary = m._call({"cmd": "choose", "id": d["id"], "option": o["key"]})
	if reply.is_empty():
		return
	m.on_events(reply["events"])
	var ns: Array = reply.get("notices", [])
	for n in ns:
		m._log("[color=#7a2e1c][b]결과[/b][/color]  " + n["text"])
	if ns.is_empty():
		_next()
		return
	queue.push_front({"type": "result", "notices": ns, "choice_label": o["label"], "club_before": before})
	_next()


func _later() -> void:
	queue = queue.filter(func(q): return q["type"] != "decision")
	_next()


func _label_of(d: Dictionary, key: String) -> String:
	for o in d["options"]:
		if o["key"] == key:
			return o["label"]
	return key


func _show_omen(words: String) -> void:
	omen_text.text = words
	omen_slip.show()
	omen_timer.start(OMEN_SECONDS)
