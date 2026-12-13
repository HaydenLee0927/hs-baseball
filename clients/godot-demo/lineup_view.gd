extends Control
## 라인업: batting order 1-9, positions, bench swaps and the starting rotation.
## Default is 자동 (the head coach picks); any edit makes it 수동, and
## "자동으로 되돌리기" hands it back. Engine side: Team.lineup_plan / staff_plan,
## bridge commands lineup, set_lineup, lineup_auto, set_rotation, rotation_auto.

const POS_LONG := {"C": "포수", "1B": "1루", "2B": "2루", "3B": "3루", "SS": "유격",
	"LF": "좌익", "CF": "중견", "RF": "우익", "DH": "지명", "P": "투수"}
const WARN_KO := {"injured": "부상", "suspended": "출장정지", "tired": "피로"}
const ROLE_KO := {"starter": "선발", "long": "롱릴리프", "setup": "셋업", "closer": "마무리", "": "불펜"}

var m   # main.gd
var view := {}
var swap_slot := -1          # order row waiting for a bench player (-1: none)
var side := "bench"          # right column: "bench" or "rotation"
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
	panel.custom_minimum_size = Vector2(1236, 0)
	center.add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	panel.add_child(v)
	var band := PanelContainer.new()
	var s: StyleBoxFlat = m._box(m.GRASS, Color.TRANSPARENT, 0, 6)
	s.corner_radius_top_left = 11
	s.corner_radius_top_right = 11
	band.add_theme_stylebox_override("panel", s)
	band.add_child(m._pad(m._label("라인업", 14, Color("#f6f1e6"), m.bold_font), 18, 0))
	v.add_child(band)
	body = VBoxContainer.new()
	body.add_theme_constant_override("separation", 8)
	v.add_child(m._pad(body, 20, 10))
	v.add_child(m._rule())
	var foot := HBoxContainer.new()
	foot.add_child(m._label("Esc 로 닫기. 바꾸는 즉시 적용되고, 경기 때 이 라인업과 선발진을 그대로 씁니다.", 13, m.MUTED))
	var gap := Control.new()
	gap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	foot.add_child(gap)
	var ok: Button = m._button("닫기", m.HI, m.INK, hide)
	ok.custom_minimum_size.x = 120
	foot.add_child(ok)
	v.add_child(m._pad(foot, 18, 8))
	hide()


func _unhandled_key_input(ev: InputEvent) -> void:
	if visible and ev.pressed and (ev.is_action("ui_accept") or ev.is_action("ui_cancel")):
		hide()
		get_viewport().set_input_as_handled()


func open() -> void:
	var reply: Dictionary = m._call({"cmd": "lineup"})
	if reply.is_empty():
		return
	view = reply["lineup"]
	swap_slot = -1
	_render()
	show()
	m.tutorial.tip("lineup", true)


func _take(reply: Dictionary) -> void:
	if reply.is_empty():
		return
	view = reply["lineup"]
	swap_slot = -1
	_render()


func _render() -> void:
	for c in body.get_children():
		c.queue_free()
	body.add_child(_mode_bar())
	var warns := _warnings()
	if warns != "":
		body.add_child(m._label("⚠ " + warns, 14, Color("#b23a1e"), m.bold_font))
	var cols := HBoxContainer.new()
	cols.add_theme_constant_override("separation", 16)
	body.add_child(cols)
	cols.add_child(_order_box())
	cols.add_child(_side_box())


func _mode_bar() -> Control:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 10)
	h.add_child(m._label("타선", 16, m.INK, m.bold_font))
	h.add_child(_mode_chip(view["auto"], "자동 · 코치 추천", "수동 · 직접 짠 라인업"))
	if not view["auto"]:
		h.add_child(_small("자동으로 되돌리기", func(): _take(m._call({"cmd": "lineup_auto"}))))
	var gap := Control.new()
	gap.custom_minimum_size.x = 30
	h.add_child(gap)
	h.add_child(m._label("선발진", 16, m.INK, m.bold_font))
	h.add_child(_mode_chip(view["rotation_auto"], "자동 · 코치 추천", "수동 · 직접 정한 선발진"))
	if not view["rotation_auto"]:
		h.add_child(_small("자동으로 되돌리기", func(): _take(m._call({"cmd": "rotation_auto"}))))
	return h


func _mode_chip(auto: bool, on_text: String, off_text: String) -> Control:
	var chip := PanelContainer.new()
	chip.add_theme_stylebox_override("panel", m._box(m.SEL if auto else m.HI, Color.TRANSPARENT, 12, 4))
	chip.add_child(m._label(on_text if auto else off_text, 13, m.MUTED if auto else m.INK, m.bold_font))
	chip.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	return chip


func _small(text: String, cb: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(0, 30)
	b.add_theme_font_size_override("font_size", 13)
	b.add_theme_stylebox_override("normal", m._box(m.BG, m.LINE, 6, 5, 1))
	b.add_theme_stylebox_override("hover", m._box(m.SEL, m.LINE, 6, 5, 1))
	b.add_theme_stylebox_override("pressed", m._box(m.SEL, m.DIRT, 6, 5, 1))
	b.add_theme_stylebox_override("disabled", m._box(m.BG, m.LINE, 6, 5, 1))
	b.add_theme_stylebox_override("focus", m._box(Color.TRANSPARENT, m.HI, 6, 5, 2))
	b.pressed.connect(cb)
	return b


func _warnings() -> String:
	var out := []
	for r in view["order"]:
		if r["replaces"] != "":
			out.append("%s 대신 %s" % [r["replaces"], r["name"]])
		elif r["warn"] == "tired":
			out.append("%s 피로 %d" % [r["name"], int(r["fatigue"])])
	for r in view["rotation"]:
		if r["warn"] == "injured":
			out.append("선발 %s 부상 %d주" % [r["name"], int(r["injury_weeks"])])
		elif r["warn"] == "tired":
			out.append("선발 %s 피로 %d" % [r["name"], int(r["fatigue"])])
	if out.is_empty():
		return ""
	return "  ·  ".join(out.slice(0, 4)) + ("  외 %d명" % (out.size() - 4) if out.size() > 4 else "")


# ---------------------------------------------------------------- stats cells
func _stat(v: float, width := 52) -> Control:
	var g: Array = m._grade(v)
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 3)
	h.custom_minimum_size.x = width
	h.add_child(m._label(g[0], 17, g[1], m.title_font, 16))
	h.add_child(m._label(str(int(round(v))), 13, m.INK))
	return h


func _head(cols: Array) -> Control:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 6)
	for c in cols:
		h.add_child(m._label(c[0], 12, m.MUTED, null, c[1]))
	return h


func _status(r: Dictionary) -> String:
	if r["warn"] == "injured":
		return "부상 %d주" % int(r["injury_weeks"])
	if r["warn"] == "suspended":
		return "정지 %d주" % int(r["suspended_weeks"])
	if r["replaces"] != "":
		return "대체 출전"
	if r["warn"] == "tired":
		return "피로 높음"
	return "주전 약속" if r["promised"] else ""


func _status_color(r: Dictionary) -> Color:
	return Color("#b23a1e") if r["warn"] in ["injured", "suspended"] or r["replaces"] != "" else \
		(Color("#b8860b") if r["warn"] == "tired" else m.MUTED)


# ---------------------------------------------------------------- batting order
func _order_box() -> Control:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 3)
	v.custom_minimum_size.x = 750
	v.add_child(_head([["", 22], ["이름", 84], ["학년", 30], ["포지션", 72], ["컨택", 52], ["파워", 52],
		["선구", 52], ["주력", 52], ["수비", 52], ["피로", 34], ["상태", 76]]))
	var rows: Array = view["order"]
	for i in rows.size():
		v.add_child(_order_row(i, rows[i]))
	var hint := "교체를 누르고 오른쪽 벤치에서 '넣기'를 고르세요." if swap_slot >= 0 else "포지션을 바꾸면 그 포지션을 맡던 선수와 서로 바뀝니다."
	v.add_child(m._label(hint, 13, m.DIRT if swap_slot >= 0 else m.MUTED))
	return v


func _order_row(i: int, r: Dictionary) -> Control:
	var pc := PanelContainer.new()
	var hot := swap_slot == i
	pc.add_theme_stylebox_override("panel", m._box(m.HI if hot else (m.CARD if i % 2 == 0 else m.BG), Color.TRANSPARENT, 6, 3))
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 6)
	pc.add_child(h)
	h.add_child(m._label(str(i + 1), 16, m.INK, m.title_font, 22))
	h.add_child(m._label(r["name"], 15, m.INK, m.bold_font, 84))
	h.add_child(m._label("%d학년" % int(r["grade"]), 13, m.MUTED, null, 30 if false else 36))
	var opt := OptionButton.new()
	opt.custom_minimum_size = Vector2(68, 28)
	var sel := 0
	for k in view["positions"].size():
		var key: String = view["positions"][k]
		opt.add_item(POS_LONG[key], k)
		if key == r["slot"]:
			sel = k
	opt.select(sel)
	opt.tooltip_text = "본래 포지션: %s. 다른 곳을 맡으면 수비가 15%% 떨어집니다." % POS_LONG[r["position"]]
	opt.item_selected.connect(func(idx: int): _pick_position(i, view["positions"][idx]))
	h.add_child(opt)
	for key in ["contact", "power", "eye", "speed", "fielding"]:
		h.add_child(_stat(r[key]))
	h.add_child(m._label(str(int(r["fatigue"])), 13, Color("#b8860b") if r["fatigue"] >= 70 else m.INK, null, 34))
	h.add_child(m._label(_status(r), 12, _status_color(r), m.bold_font, 76))
	var up := _small("▲", func(): _move(i, -1))
	up.disabled = i == 0
	var down := _small("▼", func(): _move(i, 1))
	down.disabled = i == view["order"].size() - 1
	h.add_child(up)
	h.add_child(down)
	h.add_child(_small("교체" if not hot else "취소", func(): _toggle_swap(i)))
	return pc


func _plan_state() -> Array:
	var ids := []
	var pos := {}
	for r in view["order"]:
		ids.append(r["plan_id"])
		pos[r["plan_id"]] = r["slot"]
	return [ids, pos]


func _push(ids: Array, pos: Dictionary) -> void:
	_take(m._call({"cmd": "set_lineup", "order": ids, "positions": pos}))


func _move(i: int, d: int) -> void:
	var st := _plan_state()
	var ids: Array = st[0]
	var t: String = ids[i]
	ids[i] = ids[i + d]
	ids[i + d] = t
	_push(ids, st[1])


func _pick_position(i: int, new_pos: String) -> void:
	var st := _plan_state()
	var ids: Array = st[0]
	var pos: Dictionary = st[1]
	var mine: String = ids[i]
	for other in ids:
		if other != mine and pos[other] == new_pos:
			pos[other] = pos[mine]
	pos[mine] = new_pos
	_push(ids, pos)


func _toggle_swap(i: int) -> void:
	swap_slot = -1 if swap_slot == i else i
	side = "bench"
	_render()


func _swap_in(bench_id: String) -> void:
	var st := _plan_state()
	var ids: Array = st[0]
	var pos: Dictionary = st[1]
	var old: String = ids[swap_slot]
	pos[bench_id] = pos[old]
	pos.erase(old)
	ids[swap_slot] = bench_id
	_push(ids, pos)


# ---------------------------------------------------------------- right column
func _side_box() -> Control:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 6)
	v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var tabs := HBoxContainer.new()
	tabs.add_theme_constant_override("separation", 6)
	for t in [["bench", "벤치 (야수)"], ["rotation", "선발 투수"]]:
		var b: Button = m._toggle(t[1], func(): side = t[0]; swap_slot = -1; _render())
		b.button_pressed = side == t[0]
		tabs.add_child(b)
	v.add_child(tabs)
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0, 372)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	var list := VBoxContainer.new()
	list.add_theme_constant_override("separation", 3)
	list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(list)
	v.add_child(scroll)
	if side == "bench":
		_fill_bench(list)
	else:
		_fill_rotation(list)
	return v


func _fill_bench(list: VBoxContainer) -> void:
	list.add_child(_head([["이름", 76], ["위치", 34], ["컨택", 46], ["파워", 46], ["선구", 46], ["주력", 46], ["수비", 46]]))
	if view["bench"].is_empty():
		list.add_child(m._label("벤치에 남은 야수가 없습니다.", 14, m.MUTED))
	for r in view["bench"]:
		var h := HBoxContainer.new()
		h.add_theme_constant_override("separation", 6)
		h.add_child(m._label(r["name"], 14, m.INK, m.bold_font, 76))
		h.add_child(m._label(POS_LONG.get(r["position"], r["position"]), 13, m.MUTED, null, 34))
		for key in ["contact", "power", "eye", "speed", "fielding"]:
			h.add_child(_stat(r[key], 46))
		var st := _status(r)
		if st != "":
			h.add_child(m._label(st, 12, _status_color(r), m.bold_font))
		var gap := Control.new()
		gap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		h.add_child(gap)
		var put := _small("넣기", _swap_in.bind(r["id"]))
		put.disabled = swap_slot < 0 or r["warn"] in ["injured", "suspended"]
		h.add_child(put)
		list.add_child(h)


func _fill_rotation(list: VBoxContainer) -> void:
	list.add_child(m._label("위에서부터 차례로 등판, 쉬어야 하는 투수는 건너뜀", 13, m.MUTED))
	list.add_child(_head([["", 18], ["이름", 62], ["구속", 34], ["구위", 40], ["제구", 40], ["스태", 40], ["상태", 50]]))
	var rot: Array = view["rotation"]
	for i in rot.size():
		list.add_child(_arm_row(rot[i], i, rot.size()))
	if rot.is_empty():
		list.add_child(m._label("선발이 없으면 코치가 그때그때 고릅니다.", 13, m.MUTED))
	list.add_child(m._rule())
	list.add_child(m._label("그 밖의 투수", 13, m.MUTED, m.bold_font))
	for r in view["other_pitchers"]:
		list.add_child(_arm_row(r, -1, 0))


func _arm_row(r: Dictionary, i: int, n: int) -> Control:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 4)
	h.add_child(m._label(str(i + 1) if i >= 0 else "", 14, m.INK, m.title_font, 18))
	h.add_child(m._label(r["name"], 14, m.INK, m.bold_font, 62))
	h.add_child(m._label("%d" % int(r["velocity"]), 13, m.INK, null, 34))
	for key in ["stuff", "control", "stamina"]:
		h.add_child(_stat(r[key], 40))
	var st := _status(r)
	if st == "" and i < 0:
		st = ROLE_KO.get(r["role"], "")
	h.add_child(m._label(st, 12, _status_color(r), m.bold_font, 50))
	if i >= 0:
		var up := _small("▲", _rot_move.bind(i, -1))
		up.disabled = i == 0
		var down := _small("▼", _rot_move.bind(i, 1))
		down.disabled = i == n - 1
		h.add_child(up)
		h.add_child(down)
		h.add_child(_small("✕", _rot_remove.bind(i)))
	else:
		h.add_child(_small("선발로", _rot_add.bind(r["id"])))
	return h


func _rot_ids() -> Array:
	return view["rotation"].map(func(r): return r["id"])


func _rot_push(ids: Array) -> void:
	if ids.is_empty():
		m._log("[color=#b23a1e]선발 투수는 한 명 이상 있어야 합니다. 자동으로 되돌리려면 '자동으로 되돌리기'를 누르세요.[/color]")
		return
	_take(m._call({"cmd": "set_rotation", "ids": ids}))


func _rot_move(i: int, d: int) -> void:
	var ids := _rot_ids()
	var t = ids[i]
	ids[i] = ids[i + d]
	ids[i + d] = t
	_rot_push(ids)


func _rot_remove(i: int) -> void:
	var ids := _rot_ids()
	ids.remove_at(i)
	_rot_push(ids)


func _rot_add(id: String) -> void:
	var ids := _rot_ids()
	ids.append(id)
	_rot_push(ids)
