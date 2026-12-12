extends Control
## Save points: auto slot + 5 manual slots, and starting a new game
## (optionally ironman: one slot, saved automatically every week, no manual save/load).

const MANUAL_SLOTS := ["1", "2", "3", "4", "5"]

var m   # main.gd
var title: Label
var body: VBoxContainer
var ironman_box: CheckBox
var confirm: ConfirmationDialog
var _pending: Callable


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
	panel.custom_minimum_size = Vector2(720, 0)
	center.add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	panel.add_child(v)
	title = m._label("저장 / 불러오기", 26, m.INK, m.title_font)
	v.add_child(m._pad(title, 20, 14))
	v.add_child(m._rule())
	body = VBoxContainer.new()
	body.add_theme_constant_override("separation", 0)
	v.add_child(body)
	v.add_child(m._rule())

	var foot := HBoxContainer.new()
	foot.add_theme_constant_override("separation", 12)
	v.add_child(m._pad(foot, 16, 12))
	ironman_box = CheckBox.new()
	ironman_box.text = "아이언맨 모드 (저장 1칸, 매주 자동 저장, 불러오기 없음)"
	ironman_box.add_theme_color_override("font_color", m.INK)
	ironman_box.add_theme_color_override("font_hover_color", m.INK)
	ironman_box.add_theme_color_override("font_pressed_color", m.INK)
	ironman_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	foot.add_child(ironman_box)
	foot.add_child(m._button("새 게임", m.GRASS, Color.WHITE, _ask.bind("새 게임을 시작할까요? 지금 진행은 자동 저장에만 남고, 새 게임이 자동 저장을 덮어씁니다.", _new_game)))
	foot.add_child(m._button("닫기", m.SEL, m.INK, hide))

	confirm = ConfirmationDialog.new()
	confirm.ok_button_text = "확인"
	confirm.cancel_button_text = "취소"
	confirm.confirmed.connect(func(): _pending.call())
	add_child(confirm)
	hide()


func _unhandled_key_input(ev: InputEvent) -> void:
	if visible and ev.pressed and ev.is_action("ui_cancel"):
		hide()
		get_viewport().set_input_as_handled()


func open(heading := "저장 / 불러오기") -> void:
	title.text = heading
	_refresh()
	show()


func _refresh() -> void:
	for c in body.get_children():
		c.queue_free()
	var reply: Dictionary = m._call({"cmd": "saves"})
	if reply.is_empty():
		return
	var slots: Dictionary = reply["slots"]
	if reply["ironman"]:
		body.add_child(_row("ironman", "아이언맨", slots.get("ironman", {}), false, false))
		var note: Label = m._label("아이언맨 모드입니다. 매주 자동으로 저장되며 직접 저장하거나 다른 저장을 불러올 수 없습니다.", 14, m.MUTED)
		note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		body.add_child(m._pad(note, 20, 10))
		return
	body.add_child(_row("auto", "자동 저장", slots.get("auto", {}), false, true))
	for s in MANUAL_SLOTS:
		body.add_child(_row(s, "저장 %s" % s, slots.get(s, {}), true, true))
	if slots.has("ironman"):
		body.add_child(_row("ironman", "아이언맨 게임", slots["ironman"], false, true))


func _row(slot: String, name: String, meta: Dictionary, can_save: bool, can_load: bool) -> Control:
	var wrap := VBoxContainer.new()
	wrap.add_theme_constant_override("separation", 0)
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 10)
	wrap.add_child(m._pad(h, 20, 8))
	wrap.add_child(m._rule())
	h.add_child(m._label(name, 16, m.INK, m.bold_font, 110))
	var info := VBoxContainer.new()
	info.add_theme_constant_override("separation", 0)
	info.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	h.add_child(info)
	var empty := meta.is_empty()
	if meta.get("broken", false):
		info.add_child(m._label("손상된 저장", 15, m.WARN))
	elif empty:
		info.add_child(m._label("비어 있음", 15, m.MUTED))
	else:
		info.add_child(m._label("%s · %d년 %s · %s" % [meta["school"], meta["year"], meta["month"], meta["label"]], 15))
		info.add_child(m._label(String(meta["saved_at"]).replace("T", " "), 13, m.MUTED))
	if can_save:
		var b: Button = m._button("저장", m.HI, m.INK, _save.bind(slot, empty))
		h.add_child(b)
	if can_load:
		var lb: Button = m._button("불러오기", m.SEL, m.INK, _ask.bind("%s 을(를) 불러올까요? 저장하지 않은 진행은 사라집니다." % name, _load.bind(slot)))
		lb.disabled = empty or meta.get("broken", false)
		h.add_child(lb)
	return wrap


func _ask(text: String, action: Callable) -> void:
	_pending = action
	confirm.dialog_text = text
	confirm.popup_centered()


func _save(slot: String, empty: bool) -> void:
	if not empty:
		_ask("저장 %s 을(를) 덮어쓸까요?" % slot, _do_save.bind(slot))
	else:
		_do_save(slot)


func _do_save(slot: String) -> void:
	if not m._call({"cmd": "save", "slot": slot}).is_empty():
		m._log("[color=#1f5c3a]저장 %s 에 저장했습니다.[/color]" % slot)
	_refresh()


func _load(slot: String) -> void:
	var reply: Dictionary = m._call({"cmd": "load", "slot": slot})
	if reply.is_empty():
		return
	m._on_new_state(reply["state"], "불러왔습니다: %s" % reply["state"]["label"])
	hide()


func _new_game() -> void:
	var reply: Dictionary = m._call({"cmd": "new", "ironman": ironman_box.button_pressed})
	if reply.is_empty():
		return
	m._on_new_state(reply["state"], "새 게임을 시작했습니다%s." % (" (아이언맨)" if ironman_box.button_pressed else ""))
	hide()
