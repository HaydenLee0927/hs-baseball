extends HBoxContainer
## Home screen: where the manager lands after the intro, a load, and each week.
## A calm summary (this week, next game, last result, the year's goal, what
## needs attention) plus big tiles to every other screen. Few numbers on purpose:
## the detail lives on the screens the tiles open.

var m   # main.gd, for colors, fonts and helpers
var when_label: Label
var phase_label: Label
var next_box: VBoxContainer
var last_box: VBoxContainer
var goal_box: VBoxContainer
var spot_figure: Figure
var spot_box: VBoxContainer
var todo_box: VBoxContainer
var news_box: VBoxContainer
var tiles := {}             # key -> [title Label, subtitle Label]
var news := []              # last week's lines, plain text, set by main.gd


func build(main) -> void:
	m = main
	add_theme_constant_override("separation", 14)
	size_flags_vertical = Control.SIZE_EXPAND_FILL

	# left: this week, next game, last result, goal
	var left: PanelContainer = m._panel()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left.size_flags_stretch_ratio = 1.3
	add_child(left)
	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 14)
	left.add_child(m._pad(lv, 22, 18))
	when_label = m._label("", 30, m.INK, m.title_font)
	lv.add_child(when_label)
	phase_label = m._label("", 16, m.MUTED)
	lv.add_child(phase_label)
	lv.add_child(m._rule())
	var cards := HBoxContainer.new()
	cards.add_theme_constant_override("separation", 14)
	lv.add_child(cards)
	next_box = _card(cards, "다음 경기")
	last_box = _card(cards, "지난 경기")
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 14)
	lv.add_child(row)
	goal_box = _card(row, "올해 목표")
	# a face, not a table: one player with a pixel figure
	var sp := PanelContainer.new()
	sp.add_theme_stylebox_override("panel", m._box(m.BG, m.LINE, 10, 14, 1))
	sp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(sp)
	var sh := HBoxContainer.new()
	sh.add_theme_constant_override("separation", 14)
	sp.add_child(sh)
	spot_figure = Figure.new()
	spot_figure.custom_minimum_size = Vector2(64, 160)
	sh.add_child(spot_figure)
	spot_box = VBoxContainer.new()
	spot_box.add_theme_constant_override("separation", 2)
	spot_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	spot_box.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	sh.add_child(spot_box)
	var spacer := Control.new()
	spacer.size_flags_vertical = Control.SIZE_EXPAND_FILL
	lv.add_child(spacer)
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 10)
	grid.add_theme_constant_override("v_separation", 10)
	lv.add_child(grid)
	for t in [["roster", "선수단·훈련"], ["lineup", "라인업"], ["season", "시즌·일정"], ["scout", "스카우트"],
			["transfer", "전학"], ["coach", "코치"], ["career", "계약"], ["save", "저장"]]:
		grid.add_child(_tile(t[0], t[1]))

	# right: what needs attention, then last week's news
	var right: PanelContainer = m._panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	add_child(right)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 0)
	right.add_child(rv)
	rv.add_child(m._pad(m._label("챙길 일", 22, m.INK, m.title_font), 16, 12))
	rv.add_child(m._rule())
	todo_box = VBoxContainer.new()
	todo_box.add_theme_constant_override("separation", 8)
	rv.add_child(m._pad(todo_box, 16, 12))
	rv.add_child(m._rule())
	rv.add_child(m._pad(m._label("지난주 소식", 22, m.INK, m.title_font), 16, 12))
	rv.add_child(m._rule())
	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	rv.add_child(scroll)
	news_box = VBoxContainer.new()
	news_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	news_box.add_theme_constant_override("separation", 8)
	scroll.add_child(m._pad(news_box, 16, 12))
	news_box.get_parent().size_flags_horizontal = Control.SIZE_EXPAND_FILL


func _card(parent: Control, title: String) -> VBoxContainer:
	var p := PanelContainer.new()
	p.add_theme_stylebox_override("panel", m._box(m.BG, m.LINE, 10, 14, 1))
	p.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	parent.add_child(p)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	p.add_child(v)
	v.add_child(m._label(title, 14, m.MUTED, m.bold_font))
	var body := VBoxContainer.new()
	body.add_theme_constant_override("separation", 2)
	v.add_child(body)
	return body


func _tile(key: String, title: String) -> Button:
	var b := Button.new()
	b.custom_minimum_size = Vector2(0, 68)
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.add_theme_stylebox_override("normal", m._box(m.CARD, m.LINE, 10, 10, 1))
	b.add_theme_stylebox_override("hover", m._box(m.SEL, m.LINE, 10, 10, 1))
	b.add_theme_stylebox_override("pressed", m._box(m.SEL, m.DIRT, 10, 10, 1))
	b.add_theme_stylebox_override("focus", m._box(Color.TRANSPARENT, m.HI, 10, 10, 2))
	var v := VBoxContainer.new()
	v.set_anchors_preset(Control.PRESET_FULL_RECT)
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.add_theme_constant_override("separation", 0)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(v)
	var t: Label = m._label(title, 17, m.INK, m.title_font)
	var s: Label = m._label("", 12, m.MUTED)
	for l in [t, s]:
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		l.mouse_filter = Control.MOUSE_FILTER_IGNORE
		v.add_child(l)
	tiles[key] = [t, s]
	b.pressed.connect(_open.bind(key))
	return b


func _open(key: String) -> void:
	match key:
		"lineup":
			m.lineup_view.open()
		"coach":
			m.coach_view.open()
		"career":
			m.career_view.open()
		"save":
			m.save_popup.open()
		_:
			m._set_view(key)


func refresh() -> void:
	var s: Dictionary = m.state
	if s.is_empty():
		return
	when_label.text = "%d년 %s" % [s["year"], s["month"]]
	phase_label.text = "%s · %s" % [s["label"], s.get("group", s["region"])]
	_next(s)
	_last(s)
	_goal(s)
	_spot(s)
	_todo(s)
	_news()
	_subtitles(s)


func _clear(box: Control) -> void:
	for c in box.get_children():
		c.queue_free()


func _line(box: Control, text: String, size := 16, color: Color = Color.TRANSPARENT, font: Font = null) -> Label:
	var l: Label = m._label(text, size, m.INK if color.a == 0 else color, font)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_child(l)
	return l


func _next(s: Dictionary) -> void:
	_clear(next_box)
	for w in m.schedule:
		if int(w["week"]) >= int(s["week"]) and w["event"] != null and w["phase"] in ["league", "tournament"]:
			var gap := int(w["week"]) - int(s["week"])
			_line(next_box, w["label"], 19, m.INK, m.title_font)
			_line(next_box, "이번 주" if gap == 0 else "%d주 뒤 · %s" % [gap, w["month"]], 14, m.MUTED)
			return
	_line(next_box, "올해 남은 경기 없음", 19, m.INK, m.title_font)
	_line(next_box, "다음 시즌을 준비하는 시기", 14, m.MUTED)


func _last(s: Dictionary) -> void:
	_clear(last_box)
	var res: Dictionary = s.get("results", {})
	if res.is_empty():
		_line(last_box, "아직 경기 전", 19, m.INK, m.title_font)
		_line(last_box, "첫 경기를 기다리는 중", 14, m.MUTED)
		return
	var weeks := res.keys()
	weeks.sort_custom(func(a, b): return int(a) < int(b))
	var games: Array = res[weeks[-1]]
	var g: Dictionary = games[-1]
	var word: String = {"W": "승", "L": "패", "T": "무"}.get(g["result"], "")
	var col: Color = {"W": m.UP, "L": m.WARN}.get(g["result"], m.MUTED)
	_line(last_box, "%s  %d : %d  %s" % [g["opponent"], g["us"], g["them"], word], 19, col, m.title_font)
	var w := 0
	var l := 0
	for k in res:
		for x in res[k]:
			w += int(x["result"] == "W")
			l += int(x["result"] == "L")
	_line(last_box, "올해 %d승 %d패" % [w, l], 14, m.MUTED)


func _goal(s: Dictionary) -> void:
	_clear(goal_box)
	var fg = s.get("first_goal")
	if fg != null:
		_line(goal_box, fg.get("text", ""), 19, m.INK, m.title_font)
		_line(goal_box, "첫 목표 · %s까지" % fg.get("deadline", ""), 14, m.MUTED)
	var c: Dictionary = s.get("career", {})
	if c.get("expectation", "") != "":
		_line(goal_box, "학교의 기대: %s" % c["expectation"], 16 if fg != null else 19,
			m.INK, null if fg != null else m.title_font)
		_line(goal_box, "계약 %d년 남음" % c.get("years_left", 0), 14, m.MUTED)


## The player who grew most last week, else the first senior: a face, not a table.
func _spot(s: Dictionary) -> void:
	_clear(spot_box)
	var best := {}
	var best_gain := 0.0
	var best_stat := ""
	for p in s["roster"]:
		var d: Dictionary = m.last_deltas.get(p["id"], {})
		for k in d:
			if d[k] > best_gain:
				best_gain = d[k]
				best = p
				best_stat = k
	var head := "눈에 띄는 선수"
	if best.is_empty():
		best = s["roster"][0]
	else:
		head = "지난주 가장 많이 자란 선수 · %s" % _stat_ko(best_stat)
	spot_figure.setup(best["look"])
	_line(spot_box, head, 14, m.MUTED, m.bold_font)
	_line(spot_box, best["name"], 22, m.INK, m.title_font)
	_line(spot_box, "%d학년 · %s" % [best["grade"], m.POS_KO.get(best["position"], best["position"])], 14, m.MUTED)


func _stat_ko(k: String) -> String:
	if k.begins_with("pitch:"):
		return m.PITCH_KO.get(k.substr(6), "변화구")
	return {"velocity": "구속", "stuff": "구위", "control": "제구", "stamina": "스태미나", "contact": "컨택",
		"power": "파워", "eye": "선구안", "speed": "주력", "fielding": "수비"}.get(k, k)


func _todo(s: Dictionary) -> void:
	_clear(todo_box)
	var items := []
	if m.decisions.size():
		items.append(["결정할 일 %d건" % m.decisions.size(), "다음 주까지 두면 기본 선택으로 처리됩니다",
			func(): m.event_view.open_decision(m.decisions[0])])
	var hurt: Array = s["roster"].filter(func(p): return p["injury_weeks"] > 0)
	if hurt.size():
		items.append(["부상 %d명" % hurt.size(), ", ".join(hurt.slice(0, 3).map(func(p): return p["name"])),
			m._set_view.bind("roster")])
	var tired: Array = s["roster"].filter(func(p): return p["injury_weeks"] == 0 and p["fatigue"] >= 70)
	if tired.size():
		items.append(["많이 지친 선수 %d명" % tired.size(), "휴식을 고려해 보세요", m._set_view.bind("roster")])
	if s["phase"] == "stove":
		items.append(["스토브리그 진행 중", "우리 선수를 지키고, 데려올 선수를 찾을 때", m._set_view.bind("transfer")])
	if items.is_empty():
		_line(todo_box, "급한 일은 없습니다.", 17, m.INK, m.bold_font)
		_line(todo_box, "훈련을 확인하고 한 주를 진행하세요.", 14, m.MUTED)
		return
	for it in items:
		var b := Button.new()
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.custom_minimum_size = Vector2(0, 54)
		b.add_theme_stylebox_override("normal", m._box(m.BG, m.LINE, 8, 10, 1))
		b.add_theme_stylebox_override("hover", m._box(m.SEL, m.LINE, 8, 10, 1))
		b.add_theme_stylebox_override("pressed", m._box(m.SEL, m.DIRT, 8, 10, 1))
		b.add_theme_stylebox_override("focus", m._box(Color.TRANSPARENT, m.HI, 8, 10, 2))
		var v := VBoxContainer.new()
		v.set_anchors_preset(Control.PRESET_FULL_RECT)
		v.offset_left = 12
		v.alignment = BoxContainer.ALIGNMENT_CENTER
		v.add_theme_constant_override("separation", 0)
		v.mouse_filter = Control.MOUSE_FILTER_IGNORE
		b.add_child(v)
		for l in [m._label(it[0], 16, m.DIRT, m.bold_font), m._label(it[1], 13, m.MUTED)]:
			l.mouse_filter = Control.MOUSE_FILTER_IGNORE
			l.clip_text = true
			v.add_child(l)
		b.pressed.connect(it[2])
		todo_box.add_child(b)


func _news() -> void:
	_clear(news_box)
	if news.is_empty():
		_line(news_box, "아직 소식이 없습니다.", 15, m.MUTED)
		return
	for n in news.slice(0, 6):
		_line(news_box, "· " + (n if n.length() <= 120 else n.left(118) + "…"), 15)


func _subtitles(s: Dictionary) -> void:
	var auto := 0
	for p in s["roster"]:
		auto += int(p["auto"])
	tiles["roster"][1].text = "부원 %d명 · 자동 %d명" % [s["roster"].size(), auto]
	tiles["lineup"][1].text = "타순·선발진"
	var rank := _rank(s)
	tiles["season"][1].text = rank if rank != "" else "52주 일정"
	tiles["scout"][1].text = "내년 신입생 찾기"
	tiles["transfer"][1].text = "스토브리그 열림" if s["phase"] == "stove" else "드래프트 뒤 열림"
	tiles["coach"][1].text = "수석코치·예산"
	tiles["career"][1].text = "계약 %d년 남음" % s.get("career", {}).get("years_left", 0)
	tiles["save"][1].text = "저장·불러오기"


## "조 3위" in the league half that is on (or the last one played).
func _rank(s: Dictionary) -> String:
	var st: Dictionary = s.get("standings", {})
	for key in ["league2", "league1"]:
		var rows: Array = st.get(key, [])
		if rows.is_empty() or rows.all(func(r): return r["w"] + r["l"] + r["t"] == 0):
			continue
		for i in rows.size():
			if rows[i]["is_user"]:
				return "%s 조 %d위" % ["후반기" if key == "league2" else "전반기", i + 1]
	return ""
