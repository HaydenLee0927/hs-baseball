extends Control
## Game settings. For now: the first-play tips.

var m   # main.gd
var tips: Button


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
	panel.custom_minimum_size = Vector2(560, 0)
	center.add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	panel.add_child(v)
	v.add_child(m._pad(m._label("설정", 26, m.INK, m.title_font), 20, 14))
	v.add_child(m._rule())
	var body := VBoxContainer.new()
	body.add_theme_constant_override("separation", 6)
	v.add_child(m._pad(body, 20, 14))
	body.add_child(m._label("도움말", 14, m.MUTED, m.bold_font))
	var trow := HBoxContainer.new()
	trow.add_theme_constant_override("separation", 8)
	body.add_child(trow)
	var tname: Label = m._label("첫 플레이 팁", 16, m.INK, m.bold_font)
	tname.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	trow.add_child(tname)
	trow.add_child(m._button("다시 보기", m.SEL, m.INK, _on_replay))
	tips = m._toggle("켜짐", func(): pass)
	tips.custom_minimum_size.x = 84
	tips.toggled.connect(_on_tips)
	trow.add_child(tips)
	var tnote: Label = m._label("각 화면을 처음 열 때 짧은 안내가 한 번씩 나옵니다. 본 팁은 이 컴퓨터에 기억됩니다. 다시 보기는 처음부터 다시 보여 줍니다.", 13, m.MUTED)
	tnote.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	tnote.custom_minimum_size.x = 500
	body.add_child(tnote)
	v.add_child(m._rule())
	var foot := HBoxContainer.new()
	foot.alignment = BoxContainer.ALIGNMENT_END
	v.add_child(m._pad(foot, 16, 10))
	foot.add_child(m._button("닫기", m.SEL, m.INK, hide))
	hide()


func _unhandled_key_input(ev: InputEvent) -> void:
	if visible and ev.pressed and ev.is_action("ui_cancel"):
		hide()
		get_viewport().set_input_as_handled()


func open() -> void:
	tips.set_pressed_no_signal(m.tutorial.enabled)
	tips.text = "켜짐" if tips.button_pressed else "꺼짐"
	show()


func _on_tips(on: bool) -> void:
	tips.text = "켜짐" if on else "꺼짐"
	m.tutorial.set_enabled(on)


func _on_replay() -> void:
	m.tutorial.replay()
	tips.set_pressed_no_signal(true)
	tips.text = "켜짐"
	hide()

