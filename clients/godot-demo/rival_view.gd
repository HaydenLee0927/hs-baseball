extends Control
## A rival school's head coach and how much it knows about us (hsb/rivals.py).
## Opened from the standings table. Grades are the same letters as everywhere
## else; what the school knows about us is shown in words plus a letter.
##
## Data: the bridge's "rival" command.

var m   # main.gd
var body: VBoxContainer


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
	panel.custom_minimum_size = Vector2(620, 0)
	center.add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	panel.add_child(v)
	body = VBoxContainer.new()
	body.add_theme_constant_override("separation", 10)
	v.add_child(m._pad(body, 24, 18))
	v.add_child(m._rule())
	var foot := HBoxContainer.new()
	foot.alignment = BoxContainer.ALIGNMENT_END
	var ok: Button = m._button("닫기", m.HI, m.INK, hide)
	ok.custom_minimum_size.x = 120
	foot.add_child(ok)
	v.add_child(m._pad(foot, 18, 10))
	hide()


func _unhandled_key_input(ev: InputEvent) -> void:
	if visible and ev.pressed and (ev.is_action("ui_accept") or ev.is_action("ui_cancel")):
		hide()
		get_viewport().set_input_as_handled()


func open(team_id: String) -> void:
	var reply: Dictionary = m._call({"cmd": "rival", "id": team_id})
	if reply.is_empty():
		return
	_render(reply["rival"])
	show()


func _grade_row(name: String, v: int) -> Control:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 8)
	h.add_child(m._label(name, 15, m.MUTED, null, 110))
	var g: Array = m._grade(v)
	h.add_child(m._label(g[0], 22, g[1], m.title_font, 24))
	h.add_child(m._label(str(v), 15, m.INK, m.bold_font))
	return h


func _words(k: int) -> String:
	if k >= 80:
		return "우리를 속속들이 연구했다"
	if k >= 60:
		return "우리 팀을 꽤 잘 알고 있다"
	if k >= 40:
		return "우리에 대해 조금 알고 있다"
	return "우리를 거의 모른다"


func _render(r: Dictionary) -> void:
	for c in body.get_children():
		c.queue_free()
	body.add_child(m._label(r["name"], 26, m.INK, m.title_font))
	body.add_child(m._label("%s · %s%s" % [r["region"], r["group"], " (같은 조)" if r["same_group"] else ""], 14, m.MUTED))
	body.add_child(m._rule())
	body.add_child(m._label("감독", 14, m.MUTED, m.bold_font))
	body.add_child(_grade_row("지도력", int(r["teaching"])))
	body.add_child(_grade_row("용병술", int(r["game_sense"])))
	var ace: Label = m._label("에이스: " + r["ace_note"], 14, m.INK)
	ace.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	ace.custom_minimum_size.x = 560
	body.add_child(ace)
	body.add_child(m._rule())
	body.add_child(m._label("우리에 대해", 14, m.MUTED, m.bold_font))
	var k := int(r["knowledge"])
	body.add_child(_grade_row("파악 정도", k))
	body.add_child(m._label(_words(k), 15, m.INK, m.bold_font))
	var notes := PackedStringArray()
	if int(r["meetings"]) > 0:
		notes.append("최근 2년간 %d번 맞붙었다." % int(r["meetings"]))
	if r["studies_starter"]:
		notes.append("우리 선발투수를 파악해 끈질기게 물고 늘어진다.")
	if int(r["pitch_around"]) > 0:
		notes.append("장타자 %d명은 정면승부를 피한다." % int(r["pitch_around"]))
	for n in notes:
		var l: Label = m._label("· " + n, 14, m.INK)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size.x = 560
		body.add_child(l)
