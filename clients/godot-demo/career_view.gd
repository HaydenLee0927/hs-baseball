extends Control
## The manager's career (hsb/career.py): the year-end contract review
## (재계약 평가) with its four parts, and after a firing or a refused renewal
## the job offers from other schools. Retiring is only ever a button here.
##
## Data: the bridge's "career" (in state) and "career_news" (advance reply).

const PARTS := [["results", "성적", 40], ["career", "진학·드래프트", 15],
	["incidents", "사건사고", 15], ["support", "학교·동문·학부모 지지", 30]]
const VERDICT := {"renewed": ["재계약", Color("#1f7a45")], "not_renewed": ["재계약 불가", Color("#b23a1e")],
	"continue": ["계약 유지", Color("#6b6155")]}

var m   # main.gd
var band: PanelContainer
var band_label: Label
var body: VBoxContainer
var foot: HBoxContainer
var confirm: ConfirmationDialog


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
	band = PanelContainer.new()
	v.add_child(band)
	band_label = m._label("", 14, Color("#f6f1e6"), m.bold_font)
	band.add_child(m._pad(band_label, 18, 0))
	body = VBoxContainer.new()
	body.add_theme_constant_override("separation", 12)
	v.add_child(m._pad(body, 24, 18))
	v.add_child(m._rule())
	foot = HBoxContainer.new()
	foot.add_theme_constant_override("separation", 12)
	v.add_child(m._pad(foot, 18, 10))
	confirm = ConfirmationDialog.new()
	confirm.title = "은퇴"
	confirm.dialog_text = "감독 생활을 여기서 마칩니다. 이 게임은 더 진행할 수 없습니다 (저장은 남습니다)."
	confirm.ok_button_text = "은퇴한다"
	confirm.cancel_button_text = "돌아가기"
	confirm.confirmed.connect(_retire)
	add_child(confirm)
	hide()


func _unhandled_key_input(ev: InputEvent) -> void:
	if visible and ev.pressed and not _offers().size() and (ev.is_action("ui_accept") or ev.is_action("ui_cancel")):
		hide()
		get_viewport().set_input_as_handled()


func _career() -> Dictionary:
	return m.state.get("career", {})


func _offers() -> Array:
	return _career().get("offers", [])


## After a week with career news (review, offers, the move), or from the header.
func open(news: Array = []) -> void:
	for c in body.get_children() + foot.get_children():
		c.queue_free()
	var c := _career()
	var review := {}
	for n in news:
		if n["kind"] == "contract_review":
			review = n
	var title: String
	if review.size():
		title = "재계약 평가  ·  %d년" % int(review["year"])
		_review(review)
	elif _offers().is_empty():
		title = "감독 계약  ·  %s" % c.get("school", "")
		_contract(c)
	else:
		title = "새 학교 제안"
	_set_band(Color("#7a2e1c") if _offers().size() else m.GRASS, title)
	if _offers().size():
		_offer_row(c)
	var gap := Control.new()
	gap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	if _offers().size():
		foot.add_child(m._label("다음 주까지 정하지 않으면 첫 번째 제안으로 갑니다.", 13, m.MUTED))
		foot.add_child(gap)
		foot.add_child(m._button("은퇴하기", m.SEL, m.INK, func(): confirm.popup_centered()))
	else:
		foot.add_child(gap)
		var ok: Button = m._button("확인", m.HI, m.INK, hide)
		ok.custom_minimum_size.x = 140
		foot.add_child(ok)
	show()
	m.tutorial.tip("contract", true)


func _set_band(color: Color, words: String) -> void:
	var s: StyleBoxFlat = m._box(color, Color.TRANSPARENT, 0, 8)
	s.corner_radius_top_left = 11
	s.corner_radius_top_right = 11
	band.add_theme_stylebox_override("panel", s)
	band_label.text = words


## One year's review: the score against the bar, its parts, the verdict.
func _review(r: Dictionary) -> void:
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 28)
	body.add_child(top)
	var left := VBoxContainer.new()
	left.add_theme_constant_override("separation", 2)
	top.add_child(left)
	left.add_child(m._label("근무평가", 14, m.MUTED, m.bold_font))
	left.add_child(m._label("%d점" % int(r["score"]), 46, m.INK, m.title_font))
	left.add_child(m._label("재계약 기준 %d점" % int(_career().get("renew_score", 60)), 14, m.MUTED))
	var vd: Array = VERDICT.get(r.get("verdict", "continue"), VERDICT["continue"])
	var chip := PanelContainer.new()
	chip.add_theme_stylebox_override("panel", m._box(vd[1], Color.TRANSPARENT, 6, 8))
	chip.add_child(m._label(vd[0], 18, Color.WHITE, m.bold_font))
	chip.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	left.add_child(chip)
	var bars := VBoxContainer.new()
	bars.add_theme_constant_override("separation", 6)
	bars.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top.add_child(bars)
	for p in PARTS:
		bars.add_child(_bar(p[1], int(r["parts"][p[0]]), int(p[2])))
	var t: Label = m._label(r["text"], 16)
	t.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	t.custom_minimum_size.x = 900
	body.add_child(t)
	if r.get("incidents", []).size():
		left.add_child(m._label("올해 사건사고 %d건" % r["incidents"].size(), 13, m.WARN, m.bold_font))


## The contract as it stands (from the header button).
func _contract(c: Dictionary) -> void:
	body.add_child(m._kv("계약", "%d~%d년 (%d년 남음)" % [int(c["contract_start"]), int(c["contract_end"]), int(c["years_left"])]))
	body.add_child(m._kv("학교의 기대", c.get("expectation", "")))
	var cur: Dictionary = c.get("current", {})
	if cur.size():
		body.add_child(m._label("올해 지금까지의 평가 (재계약 기준 %d점)" % int(c["renew_score"]), 14, m.MUTED, m.bold_font))
		for p in PARTS:
			body.add_child(_bar(p[1], int(cur["parts"][p[0]]), int(p[2])))
		body.add_child(m._label("합계 %d점" % int(cur["score"]), 20, m.INK, m.bold_font))
	if c.get("warned", false):
		body.add_child(m._label("교장 경고를 받았다. 사건이 한 번 더 나면 해임될 수 있다.", 14, m.WARN, m.bold_font))
	var past: Array = c.get("reviews", [])
	if past.size():
		var words := []
		for r in past:
			words.append("%d년 %d점" % [int(r["year"]), int(r["score"])])
		body.add_child(m._kv("지난 평가", ", ".join(words)))


func _bar(name: String, value: int, most: int) -> Control:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	row.add_child(m._label(name, 14, m.INK, m.bold_font, 170))
	var bg := PanelContainer.new()
	bg.custom_minimum_size = Vector2(420, 18)
	bg.add_theme_stylebox_override("panel", m._box(m.SEL, Color.TRANSPARENT, 4, 0))
	row.add_child(bg)
	var fill := ColorRect.new()
	var share := clampf(float(value) / most, 0.0, 1.0)
	fill.color = m.UP if share >= 0.6 else m.DIRT if share >= 0.35 else m.WARN
	fill.custom_minimum_size = Vector2(420 * share, 18)
	fill.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	bg.add_child(fill)
	row.add_child(m._label("%d / %d" % [value, most], 14, m.MUTED, null, 70))
	return row


## Schools with an opening. Each card's button takes the job.
func _offer_row(c: Dictionary) -> void:
	var why: String = c.get("fired_for", "") if c.get("fired_for") != null else ""
	if why != "":
		body.add_child(m._label("%s 감독직을 떠나게 됐다 (%s). 감독 자리를 제안한 학교:" % [c.get("school", ""), why], 15, m.INK, m.bold_font))
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 14)
	body.add_child(row)
	for o in _offers():
		row.add_child(_offer_card(o))


func _offer_card(o: Dictionary) -> Control:
	var b := PanelContainer.new()
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.add_theme_stylebox_override("panel", m._box(m.CARD, m.LINE, 12, 14, 2))
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	b.add_child(v)
	v.add_child(m._label(o["school"], 26, m.INK, m.title_font))
	v.add_child(m._label("%s · %s" % [o["region"], o["name"]], 14, m.MUTED))
	v.add_child(m._rule())
	v.add_child(m._kv("리그 전력", "%s %d개 중 %d위" % [o["group"], o["region_size"], o["strength_rank"]]))
	v.add_child(m._kv("명성 · 부원", "%s · %d명" % [m._grade(o["reputation"] * 100)[0], o["players"]]))
	v.add_child(m._kv("계약", "%d년" % int(o["contract_years"])))
	var ex: Label = m._label("학교의 기대: " + o["expectation"], 14, m.DIRT, m.bold_font)
	ex.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(ex)
	var go: Button = m._button("부임하기  ▶", m.GRASS, Color.WHITE, _take.bind(int(o["id"])))
	v.add_child(go)
	return b


func _take(i: int) -> void:
	var reply: Dictionary = m._call({"cmd": "career_choose", "offer": i})
	if reply.is_empty():
		return
	hide()
	m.on_events(reply["events"])
	var news: Array = reply.get("career_news", [])
	m._on_new_state(reply["state"], news[0]["text"] if news.size() else "새 학교 부임")


func _retire() -> void:
	var reply: Dictionary = m._call({"cmd": "retire"})
	if reply.is_empty():
		return
	hide()
	m._on_new_state(reply["state"], "감독 생활을 마무리했다. 수고하셨습니다.")
