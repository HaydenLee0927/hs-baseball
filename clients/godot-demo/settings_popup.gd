extends Control
## Game settings. For now: whether the bullying event (팀 내 괴롭힘) can happen.
## The choice lives in the engine, so it is kept in saves.

var m   # main.gd
var bullying: Button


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
	body.add_child(m._label("특수 이벤트", 14, m.MUTED, m.bold_font))
	var row := HBoxContainer.new()
	body.add_child(row)
	var name: Label = m._label("팀 내 괴롭힘 이벤트", 16, m.INK, m.bold_font)
	name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(name)
	bullying = m._toggle("켜짐", func(): pass)
	bullying.custom_minimum_size.x = 84
	bullying.toggled.connect(_on_bullying)
	row.add_child(bullying)
	var note: Label = m._label("선배의 괴롭힘을 감독이 어떻게 처리할지 고르는 이벤트입니다. 끄면 앞으로 일어나지 않고, 이미 보인 전조도 사라집니다. 이 학교의 저장에 함께 기록됩니다.", 13, m.MUTED)
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	note.custom_minimum_size.x = 500
	body.add_child(note)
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
	bullying.set_pressed_no_signal(m.club.get("options", {}).get("bullying", true))
	bullying.text = "켜짐" if bullying.button_pressed else "꺼짐"
	show()


func _on_bullying(on: bool) -> void:
	bullying.text = "켜짐" if on else "꺼짐"
	var reply: Dictionary = m._call({"cmd": "event_config", "bullying": on})
	if not reply.is_empty():
		m.on_events(reply)
