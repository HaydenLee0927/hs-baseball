extends Control
## In-game screen. Plays back the engine's play-by-play for the user's games:
## a center-field broadcast view for each pitch, an angled field view on
## contact, and a decision panel at key moments (the engine waits for it).
##
## Weekend-league games show only highlights (scoring plays, extra-base hits,
## the last inning); national tournament games show every plate appearance.

signal decided(choice)
signal closed

const VIEW := Vector2i(320, 180)       # pixel-art resolution, scaled up 3x
const ART := "res://art/pixel/game/"
const CALL_KO := {"ball": "볼", "strike": "스트라이크", "swing": "헛스윙", "foul": "파울",
	"inplay": "타격!", "hbp": "몸에 맞는 공", "bunt": "번트"}
const OUTCOME_KO := {"K": "삼진", "BB": "볼넷", "IBB": "고의사구", "HBP": "몸에 맞는 공", "1B": "안타",
	"2B": "2루타", "3B": "3루타", "HR": "홈런!", "OUT": "아웃", "ROE": "실책 출루",
	"SAC": "희생번트 성공", "BUNT_OUT": "번트 실패"}
const PITCH_KO := {"fastball": "직구", "slider": "슬라이더", "curve": "커브", "cutter": "커터",
	"sinker": "투심", "changeup": "체인지업", "splitter": "스플리터"}

var m   # main.gd
var stage: Stage
var score_box: HBoxContainer
var count_label: Label
var matchup_label: Label
var call_label: Label
var log_text: RichTextLabel
var decision_box: VBoxContainer
var end_box: VBoxContainer
var speed_bar: HBoxContainer
var speed := 1.0
var skip_to_stop := false          # "다음 작전까지": no animation until a decision or the end
var full_mode := false             # national tournament: show every plate appearance
var force_full := false            # screenshots / testing
var auto_decide := false           # testing: pick the second option at every decision
var user_home := false
var names := ["", ""]              # away, home
var line := [[], []]               # runs per inning, away/home
var last_score := [0, 0]
var balls := 0
var strikes := 0


func build(main) -> void:
	m = main
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	var bg := ColorRect.new()
	bg.color = Color("#14110d")
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var root := VBoxContainer.new()
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.add_theme_constant_override("separation", 8)
	add_child(root)

	# scoreboard
	var top := PanelContainer.new()
	top.add_theme_stylebox_override("panel", m._box(m.GRASS.darkened(0.35), Color.TRANSPARENT, 0, 10))
	root.add_child(top)
	var th := HBoxContainer.new()
	th.add_theme_constant_override("separation", 24)
	top.add_child(th)
	score_box = HBoxContainer.new()
	th.add_child(score_box)
	var info := VBoxContainer.new()
	info.add_theme_constant_override("separation", 2)
	info.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	th.add_child(info)
	count_label = m._label("", 20, Color("#f6f1e6"), m.title_font)
	info.add_child(count_label)
	matchup_label = m._label("", 14, Color(0.96, 0.94, 0.9, 0.85))
	info.add_child(matchup_label)

	var mid := HBoxContainer.new()
	mid.size_flags_vertical = Control.SIZE_EXPAND_FILL
	mid.add_theme_constant_override("separation", 10)
	root.add_child(m._pad(mid, 10, 0))

	var view_col := VBoxContainer.new()
	mid.add_child(view_col)
	var holder := SubViewportContainer.new()
	holder.stretch = true
	holder.stretch_shrink = 3
	holder.custom_minimum_size = Vector2(VIEW * 3)   # 960x540
	holder.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	view_col.add_child(holder)
	var vp := SubViewport.new()
	vp.size = VIEW
	vp.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	holder.add_child(vp)
	stage = Stage.new()
	stage.skipping = func(): return skip_to_stop
	vp.add_child(stage)
	call_label = m._label("", 26, Color("#f6f1e6"), m.title_font)
	call_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	view_col.add_child(call_label)

	var side := VBoxContainer.new()
	side.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	side.custom_minimum_size.x = 270
	side.add_theme_constant_override("separation", 8)
	mid.add_child(side)
	var lp: PanelContainer = m._panel()
	lp.size_flags_vertical = Control.SIZE_EXPAND_FILL
	side.add_child(lp)
	log_text = RichTextLabel.new()
	log_text.bbcode_enabled = true
	log_text.scroll_following = true
	log_text.add_theme_font_size_override("normal_font_size", 13)
	log_text.add_theme_font_override("bold_font", m.bold_font)
	lp.add_child(log_text)
	decision_box = VBoxContainer.new()
	decision_box.add_theme_constant_override("separation", 6)
	side.add_child(decision_box)
	end_box = VBoxContainer.new()
	side.add_child(end_box)
	var ctl := HBoxContainer.new()
	ctl.add_theme_constant_override("separation", 6)
	side.add_child(ctl)
	speed_bar = ctl
	for s in [1.0, 2.0, 4.0]:
		var b: Button = m._toggle("x%d" % s, _set_speed.bind(s), true)
		b.custom_minimum_size.x = 42
		b.name = "speed%d" % s
		ctl.add_child(b)
	var skip: Button = m._button("작전까지 ▶▶", Color.TRANSPARENT, Color("#f6f1e6"), func(): skip_to_stop = true)
	skip.tooltip_text = "다음 작전 타임이나 경기 끝까지 넘깁니다"
	ctl.add_child(skip)
	_set_speed(1.0)
	hide()


func _set_speed(s: float) -> void:
	speed = s
	for b in speed_bar.get_children():
		if b.name.begins_with("speed"):
			b.button_pressed = b.name == "speed%d" % s


func _wait(sec: float) -> void:
	if skip_to_stop:
		return
	await get_tree().create_timer(sec / speed).timeout


## Play the live reply of an advance; returns the final (week) reply.
func run(reply: Dictionary) -> Dictionary:
	log_text.clear()
	for c in end_box.get_children():
		c.queue_free()
	show()
	while true:
		await _play(reply.get("events", []))
		if not reply.get("live", false):
			break
		skip_to_stop = false
		_show_decision(reply["decision"])
		if auto_decide:
			get_tree().create_timer(0.3).timeout.connect(func(): _choose(reply["decision"]["options"][-1][0], "auto"))
		var choice = await decided
		reply = m._call({"cmd": "decide", "choice": choice})
		skip_to_stop = auto_decide
		if reply.is_empty():
			break
	skip_to_stop = false
	_update_board()
	call_label.text = "경기 종료"
	var b: Button = m._button("결과 보기", m.HI, m.INK, func(): closed.emit())
	end_box.add_child(b)
	if auto_decide:
		get_tree().create_timer(0.3).timeout.connect(func(): closed.emit())
	await closed
	hide()
	return reply


# ---------------------------------------------------------------- playback
func _play(events: Array) -> void:
	for e in events:
		match e["type"]:
			"game_start":
				user_home = e["user_home"]
				names = [e["away"], e["home"]]
				line = [[], []]
				last_score = [0, 0]
				full_mode = force_full or not e["league"]
				_log("[b]%s vs %s[/b]  %s" % [e["away"], e["home"], "전국대회" if not e["league"] else "주말리그 (하이라이트)"])
				stage.show_broadcast()
			"half_start":
				var i: int = 0 if e["half"] == "top" else 1
				while line[i].size() < e["inning"]:
					line[i].append(0)
				_log("[color=#f2c230]%d회%s[/color] %s 공격" % [e["inning"], "초" if i == 0 else "말", e["batting"]])
				_update_board(e)
			"pitching_change":
				_log("투수 교체 (%s): %s → %s" % [e["team"], e["out"]["name"] if e["out"] else "", e["new"]["name"]])
				call_label.text = "투수 교체"
				await _wait(0.6)
			"steal":
				_log("%s 도루 %s" % [e["runner"]["name"], "성공" if e["safe"] else "실패"])
				if not skip_to_stop:
					await _show_steal(e)
				_update_board(e)
			"pa":
				await _play_pa(e)
			"game_end":
				_log("[b]경기 종료 %s %d : %d %s[/b]" % [names[0], e["score"][0], e["score"][1], names[1]])
				_update_board(e)


func _highlight(e: Dictionary) -> bool:
	return e["scored"].size() > 0 or e["outcome"] in ["HR", "2B", "3B", "SAC", "BUNT_OUT", "IBB"] or e["inning"] >= 9


func _play_pa(e: Dictionary) -> void:
	var show_it: bool = not skip_to_stop and (full_mode or _highlight(e))
	balls = 0
	strikes = 0
	if show_it:
		stage.set_matchup(e, user_home)
		matchup_label.text = "투수 %s (%d구)  ·  타자 %s" % [e["pitcher"]["name"], e["pitch_count"], e["batter"]["name"]]
		var seq: Array = e["seq"]
		var start := 0 if (full_mode and _highlight(e)) else maxi(0, seq.size() - 1)
		var during := {"outs": e["outs_before"], "bases": e["bases_before"], "inning": e["inning"], "half": e["half"]}
		for i in range(seq.size()):
			var p: Dictionary = seq[i]
			if i < start:
				_count(p["call"])
				continue
			_update_count(during)
			await _show_pitch(p)
			_count(p["call"])
			_update_count(during)
		if e["outcome"] in ["1B", "2B", "3B", "HR", "OUT", "ROE", "SAC", "BUNT_OUT"]:
			await _show_contact(e)
		call_label.text = OUTCOME_KO.get(e["outcome"], e["outcome"])
		await _wait(0.7)
		stage.show_broadcast()
	var txt := "%s: %s" % [e["batter"]["name"], OUTCOME_KO.get(e["outcome"], e["outcome"])]
	if e["scored"].size():
		txt += "  [color=#f2c230]%d점 (%s)[/color]" % [e["scored"].size(), ", ".join(e["scored"])]
	_log(txt)
	_update_board(e)


func _count(call: String) -> void:
	if call == "ball":
		balls = mini(3, balls + 1)
	elif call in ["strike", "swing"] or (call == "foul" and strikes < 2):
		strikes = mini(2, strikes + 1)


func _show_pitch(p: Dictionary) -> void:
	call_label.text = ""
	stage.speed = speed
	await stage.wind_up()
	call_label.text = "%s %dkm/h" % [PITCH_KO.get(p["pitch"], p["pitch"]), p["kmh"]]
	await stage.pitch_ball(0.3 / speed if not skip_to_stop else 0.0, p["call"])
	call_label.text = "%s %dkm/h · %s" % [PITCH_KO.get(p["pitch"], p["pitch"]), p["kmh"], CALL_KO.get(p["call"], p["call"])]
	await _wait(0.45)


func _show_contact(e: Dictionary) -> void:
	stage.speed = speed
	stage.show_field(e, user_home)
	await stage.play_field(1.1 / speed if not skip_to_stop else 0.0)


func _show_steal(e: Dictionary) -> void:
	var fake := {"bases_before": [e["runner"], null, null], "bases": e["bases"], "scored": [],
		"outcome": "STEAL", "batter": null, "half": e["half"], "inning": e["inning"]}
	stage.show_field(fake, user_home)
	await stage.play_field(0.8 / speed)
	stage.show_broadcast()


# ---------------------------------------------------------------- scoreboard
func _update_board(e: Dictionary = {}) -> void:
	if e.has("score"):
		var sc: Array = e["score"]
		var i: int = 0 if e.get("half", "top") == "top" else 1
		if e.has("inning"):
			while line[i].size() < e["inning"]:
				line[i].append(0)
			line[i][e["inning"] - 1] += int(sc[i]) - int(last_score[i])
		last_score = [int(sc[0]), int(sc[1])]
	for c in score_box.get_children():
		c.queue_free()
	var grid := GridContainer.new()
	var n := maxi(9, maxi(line[0].size(), line[1].size()))
	grid.columns = n + 2
	grid.add_theme_constant_override("h_separation", 0)
	score_box.add_child(grid)
	var fg := Color("#f6f1e6")
	grid.add_child(m._label("", 13, fg, null, 80))
	for k in n:
		var l: Label = m._label(str(k + 1), 13, Color(1, 1, 1, 0.6), null, 24)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		grid.add_child(l)
	grid.add_child(m._label("R", 13, Color(1, 1, 1, 0.6), null, 30))
	for t in 2:
		var mine := (t == 1) == user_home
		grid.add_child(m._label(names[t], 15, m.HI if mine else fg, m.bold_font, 80))
		for k in n:
			var l: Label = m._label(str(line[t][k]) if k < line[t].size() else "", 15, fg, null, 24)
			l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			grid.add_child(l)
		grid.add_child(m._label(str(last_score[t]), 17, m.HI, m.title_font, 30))
	if e.has("outs"):
		_update_count(e)


func _update_count(e: Dictionary) -> void:
	var outs: int = e.get("outs", 0)
	var b: Array = e.get("bases", [null, null, null])
	var on := []
	for i in 3:
		if b[i] != null:
			on.append(str(i + 1))
	var bases := "·".join(on) + "루" if on.size() else "없음"
	var inn := "%d회%s" % [e.get("inning", 1), "초" if e.get("half", "top") == "top" else "말"]
	count_label.text = "%s   B %s  S %s  O %s   주자 %s" % [inn, "●".repeat(balls) + "○".repeat(3 - balls),
		"●".repeat(strikes) + "○".repeat(2 - strikes), "●".repeat(outs) + "○".repeat(2 - mini(outs, 2)), bases]


func _log(t: String) -> void:
	log_text.append_text(t + "\n")


# ---------------------------------------------------------------- decisions
func _show_decision(d: Dictionary) -> void:
	for c in decision_box.get_children():
		c.queue_free()
	var head := "작전 타임 · %s" % ("공격" if d["user_batting"] else "수비")
	decision_box.add_child(m._label(head, 18, m.HI, m.title_font))
	var b: Array = d["bases"]
	var runners := []
	for i in 3:
		if b[i] != null:
			runners.append("%d루 %s" % [i + 1, b[i]["name"]])
	decision_box.add_child(m._label("%d회%s %d사 · %s" % [d["inning"], "초" if d["half"] == "top" else "말", d["outs"],
		", ".join(runners) if runners.size() else "주자 없음"], 14, Color("#f6f1e6")))
	decision_box.add_child(m._label("타자 %s · 투수 %s (%d구)" % [d["batter"]["name"], d["pitcher"]["name"], d["pitches"]], 14, Color("#f6f1e6")))
	var row := HFlowContainer.new()
	row.add_theme_constant_override("h_separation", 6)
	row.add_theme_constant_override("v_separation", 6)
	decision_box.add_child(row)
	for o in d["options"]:
		var first: bool = o == d["options"][0]
		var btn: Button = m._button(o[1], m.SEL if first else m.HI, m.INK, _choose.bind(o[0], o[1]))
		row.add_child(btn)
	_update_board(d)
	stage.set_matchup(d, user_home)
	call_label.text = "감독님, 작전을 정해 주세요"


func _choose(choice: String, label: String) -> void:
	for c in decision_box.get_children():
		c.queue_free()
	_log("[color=#f2c230]감독 작전: %s[/color]" % label)
	decided.emit(choice)


# ================================================================ pixel stage
class Stage extends Node2D:
	const W := 320
	const H := 180
	# quarter-view field: base positions (home, 1B, 2B, 3B)
	const BASES := [Vector2(160, 168), Vector2(216, 134), Vector2(160, 104), Vector2(104, 134)]
	const FIELDERS := [Vector2(160, 140), Vector2(160, 176), Vector2(222, 126), Vector2(192, 108),
		Vector2(128, 108), Vector2(98, 126), Vector2(70, 62), Vector2(160, 40), Vector2(250, 62)]
	const PITCHER_AT := Vector2(122, 86)
	var mode := "broadcast"
	var tex := {}
	# Sprite strips exported from art-src/*.aseprite by tools/export_art.py. Each
	# has a JSON with what the Aseprite file says: frame size, frame durations
	# (ms), tags (pitcher: stride, release; batter: stance, load, swing, contact;
	# fielder/runner: idle, run) and slice points (pitcher: hand, stride_foot).
	var meta := {}
	var pm := {}               # current pitcher's sheet
	var bm := {}               # batter sheet
	var speed := 1.0
	var skipping := func(): return false   # set by the screen: "작전까지" skips animation
	var pitcher_key := "pitcher_three_quarter_R_us"
	var pitcher_slot := "three_quarter"
	var pitcher_right := true
	var pitcher_frame := 0
	var batter_key := "batter_R_them"
	var batter_frame := 0
	var batter_right := true
	var trail := []            # last ball positions, newest last
	var dust := []             # [{pos, vel, life}]
	var shake := 0.0           # screen shake in pixels, decays
	var flash := 0.0           # contact spark, seconds left
	var flash_at := Vector2.ZERO
	var anim_time := 0.0
	var landed := false
	var catcher_key := "catcher_them"
	var ball := Vector2(-10, -10)
	var ball_h := 0.0
	var ball_size := 2.0
	var bat_team := "them"
	var field_team := "us"
	var runners := []          # [{path: [Vector2], pos: Vector2}]
	var chaser := -1
	var land := Vector2.ZERO
	var crowd := []

	func _ready() -> void:
		var rng := RandomNumberGenerator.new()
		rng.seed = 7
		for i in 420:
			crowd.append([Vector2(rng.randi_range(0, W), rng.randi_range(2, 44)), rng.randi_range(0, 4)])
		pm = _meta("pitcher_" + pitcher_slot)
		bm = _meta("batter")

	func _meta(name: String) -> Dictionary:
		if not meta.has(name):
			var path := "res://art/pixel/game/%s.json" % name
			meta[name] = (load(path) as JSON).data if ResourceLoader.exists(path) else {}
		return meta[name]

	func _size(m: Dictionary) -> Vector2:
		return Vector2(m["frame_size"][0], m["frame_size"][1])

	func _tag(m: Dictionary, tag: String) -> Array[int]:   # [from, to]
		return [int(m["tags"][tag][0]), int(m["tags"][tag][1])]

	## A slice point of the pitcher sheet, mirrored for left-handers.
	func _pitcher_point(name: String) -> Vector2:
		var p := Vector2(pm["points"][name][0], pm["points"][name][1])
		return PITCHER_AT + (p if pitcher_right else Vector2(_size(pm).x - 1 - p.x, p.y))

	func _t(key: String) -> Texture2D:
		if not tex.has(key):
			var path: String = "res://art/pixel/game/%s.png" % key
			tex[key] = load(path) if ResourceLoader.exists(path) else null
		return tex[key]

	func set_matchup(e: Dictionary, user_home: bool) -> void:
		var user_bats: bool = (e["half"] == "bottom") == user_home
		bat_team = "us" if user_bats else "them"
		field_team = "them" if user_bats else "us"
		var hand: String = e["pitcher"]["throws"]
		pitcher_slot = e["pitcher"].get("arm_slot", "three_quarter")
		pitcher_right = hand == "R"
		pitcher_key = "pitcher_%s_%s_%s" % [pitcher_slot, hand, field_team]
		pm = _meta("pitcher_" + pitcher_slot)
		batter_right = e["batter"]["bats"] == "R"
		batter_key = "batter_%s_%s" % [e["batter"]["bats"], bat_team]
		catcher_key = "catcher_" + field_team
		pitcher_frame = 0
		batter_frame = 0
		ball = Vector2(-10, -10)
		trail = []
		queue_redraw()

	func show_broadcast() -> void:
		mode = "broadcast"
		ball = Vector2(-10, -10)
		trail = []
		pitcher_frame = 0
		batter_frame = 0
		queue_redraw()

	func _hold(sec: float) -> void:
		if sec > 0 and not skipping.call():
			await get_tree().create_timer(sec / speed).timeout

	func _process(delta: float) -> void:
		anim_time += delta * speed
		var busy := shake > 0 or flash > 0 or dust.size() > 0
		shake = maxf(0.0, shake - delta * 14 * speed)
		flash = maxf(0.0, flash - delta * speed)
		for p in dust:
			p["pos"] += p["vel"] * delta * speed
			p["life"] -= delta * speed
		dust = dust.filter(func(p): return p["life"] > 0)
		if busy:
			queue_redraw()

	func _puff(at: Vector2, n: int, spread: float) -> void:
		for i in n:
			var a := randf_range(PI * 0.9, PI * 2.1)
			dust.append({"pos": at, "vel": Vector2(cos(a), sin(a) * 0.4) * randf_range(8, spread), "life": randf_range(0.2, 0.4)})

	## Pitcher's delivery up to the release frame; the batter waggles, then loads.
	func wind_up() -> void:
		var stride: int = _tag(pm, "stride")[0]
		var stance := _tag(bm, "stance")
		var loading := _tag(bm, "load")
		for f in _tag(pm, "release")[0] + 1:
			pitcher_frame = f
			if f >= stride - 2:
				batter_frame = mini(loading[1], loading[0] + f - (stride - 2))   # load while the pitcher strides
			else:
				batter_frame = stance[0] + int(anim_time * 3) % (stance[1] - stance[0] + 1)
			if f == stride:
				_puff(_pitcher_point("stride_foot"), 5, 24)
			queue_redraw()
			await _hold(pm["durations_ms"][f] / 1000.0)

	func pitch_ball(sec: float, call: String) -> void:
		var from := _pitcher_point("hand")
		var release: int = _tag(pm, "release")[0]
		var last := int(pm["frames"]) - 1
		var swing := _tag(bm, "swing")
		var contact: int = _tag(bm, "contact")[0]
		var to := Vector2(160 + (randf_range(-6, 6) if call == "ball" else randf_range(-2, 2)), 70)
		var swings: bool = call in ["swing", "foul", "inplay", "bunt"]
		var steps := maxi(1, int(sec * 60))
		trail = []
		for i in steps + 1:
			var t := float(i) / steps
			ball = from.lerp(to, t)
			ball_size = lerpf(3.0, 1.5, t)
			trail.append(ball)
			if trail.size() > 5:
				trail.pop_front()
			# follow-through plays out under the ball flight
			pitcher_frame = mini(last, release + 1 + int(t * 4))
			if swings and t > 0.55:   # reach the contact frame as the ball arrives
				var n: int = contact - swing[0]
				batter_frame = swing[0] + mini(n, int((t - 0.55) / 0.45 * (n + 0.99)))
			queue_redraw()
			if sec > 0:
				await get_tree().process_frame
		trail = []
		if call in ["inplay", "bunt", "foul"]:
			batter_frame = contact
			ball = Vector2(-10, -10)
			flash = 0.12
			flash_at = to
			queue_redraw()
			await _hold(bm["durations_ms"][contact] / 1000.0)          # hit-stop
			shake = 3.0 if call == "inplay" else 1.5
		elif call in ["strike", "swing"]:
			flash = 0.08
			flash_at = to + Vector2(2, 0)
			shake = 1.0
		if swings:
			for f in range(contact + 1, swing[1] + 1):
				batter_frame = f
				queue_redraw()
				await _hold(bm["durations_ms"][f] / 1000.0)
		else:
			batter_frame = 0
		pitcher_frame = last
		queue_redraw()

	# ---- field view
	func show_field(e: Dictionary, user_home: bool) -> void:
		mode = "field"
		var user_bats: bool = (e["half"] == "bottom") == user_home
		bat_team = "us" if user_bats else "them"
		field_team = "them" if user_bats else "us"
		runners = []
		var after: Array = e["bases"]
		var before: Array = e["bases_before"]
		var movers := []
		for i in 3:
			if before[i] != null:
				movers.append([before[i], i + 1])
		if e["batter"] != null:
			movers.append([e["batter"], 0])
		for mv in movers:
			var who: Dictionary = mv[0]
			var start: int = mv[1]
			var dest := -1
			for j in 3:
				if after[j] != null and after[j]["id"] == who["id"]:
					dest = j + 1
			if dest == -1 and who["name"] in e["scored"]:
				dest = 4
			var path := [BASES[start % 4]]
			if dest > start:
				for k in range(start + 1, dest + 1):
					path.append(BASES[k % 4])
			elif dest == -1 and start == 0:
				path.append(BASES[0].lerp(BASES[1], 0.6))   # thrown out on the way to first
			runners.append({"path": path, "pos": path[0], "out": dest == -1})
		land = _landing(e)
		chaser = _nearest_fielder(land)
		ball = BASES[0]
		ball_h = 0.0
		landed = false
		queue_redraw()

	func _landing(e: Dictionary) -> Vector2:
		var r := RandomNumberGenerator.new()
		r.seed = hash(str(e.get("inning", 0)) + str(e.get("outs", 0)) + str(e.get("batter", {})))
		var side := -1.0 if r.randf() < 0.5 else 1.0
		match e["outcome"]:
			"HR":
				return Vector2(160 + side * r.randf_range(20, 110), r.randf_range(2, 10))
			"3B":
				return Vector2(160 + side * 125, 70)
			"2B":
				return Vector2(160 + side * r.randf_range(45, 80), r.randf_range(40, 55))
			"1B":
				return Vector2(160 + side * r.randf_range(20, 80), r.randf_range(78, 92))
			"SAC", "BUNT_OUT":
				return Vector2(160 + side * 12, 156)
			"STEAL":
				return BASES[2]
			_:
				if r.randf() < 0.5:
					return FIELDERS[r.randi_range(2, 5)] + Vector2(r.randf_range(-6, 6), 4)
				return FIELDERS[r.randi_range(6, 8)] + Vector2(r.randf_range(-10, 10), r.randf_range(-6, 6))

	func _nearest_fielder(p: Vector2) -> int:
		var best := 0
		for i in FIELDERS.size():
			if FIELDERS[i].distance_to(p) < FIELDERS[best].distance_to(p):
				best = i
		return best

	func play_field(sec: float) -> void:
		var steps := maxi(1, int(sec * 60))
		var high := 40.0 if land.y < 80 else 8.0
		for i in steps + 1:
			var t := float(i) / steps
			var tb := minf(1.0, t * 1.4)
			ball = BASES[0].lerp(land, tb)
			ball_h = sin(PI * tb) * high
			for r in runners:
				r["pos"] = _along(r["path"], t)
			if tb >= 1.0 and not landed:
				landed = true
				if land.y > 12:      # not over the fence
					_puff(land, 6, 20)
			queue_redraw()
			if sec > 0:
				await get_tree().process_frame

	func _along(path: Array, t: float) -> Vector2:
		if path.size() < 2:
			return path[0]
		var seg := t * (path.size() - 1)
		var k := mini(int(seg), path.size() - 2)
		return (path[k] as Vector2).lerp(path[k + 1], seg - k)

	# ---- drawing
	func _draw() -> void:
		if shake > 0:
			draw_set_transform(Vector2(randi_range(-1, 1), randi_range(-1, 1)) * roundf(shake))
		if mode == "broadcast":
			_draw_broadcast()
		else:
			_draw_field()
		for p in dust:
			draw_rect(Rect2((p["pos"] as Vector2).round(), Vector2(2, 2)), Color(0.85, 0.72, 0.55, clampf(p["life"] * 3, 0, 0.9)))
		if flash > 0:
			var c := flash_at.round()
			var col := Color(1, 1, 0.85, 0.95)
			draw_rect(Rect2(c - Vector2(1, 1), Vector2(3, 3)), col)
			for d in [Vector2(4, 0), Vector2(-4, 0), Vector2(0, 4), Vector2(0, -4)]:
				draw_line(c + d * 0.5, c + d * 1.5, col)
		draw_set_transform(Vector2.ZERO)

	func _run_frame(m: Dictionary) -> int:
		var run := _tag(m, "run")
		return run[0] + int(anim_time * 12) % (run[1] - run[0] + 1)

	func _frame(t: Texture2D, i: int, size: Vector2, at: Vector2) -> void:
		if t:
			draw_texture_rect_region(t, Rect2(at.round(), size), Rect2(Vector2(i * size.x, 0), size))

	func _draw_broadcast() -> void:
		draw_rect(Rect2(0, 0, W, 46), Color("#23302a"))
		var crowd_cols := [Color("#c9b79c"), Color("#8a5a44"), Color("#d8d2c4"), Color("#3d5a80"), Color("#a33b2a")]
		for c in crowd:
			draw_rect(Rect2(c[0], Vector2(2, 2)), crowd_cols[c[1]])
		draw_rect(Rect2(0, 44, W, 6), Color("#1d4a30"))
		for i in 7:
			draw_rect(Rect2(0, 50 + i * 19, W, 19), Color("#4f8a3c") if i % 2 == 0 else Color("#5a9645"))
		_ellipse(Vector2(160, 74), 52, 15, Color("#b07a4a"))
		draw_colored_polygon(PackedVector2Array([Vector2(156, 74), Vector2(164, 74), Vector2(164, 76),
			Vector2(160, 78), Vector2(156, 76)]), Color("#f6f1e6"))
		draw_rect(Rect2(142, 70, 10, 8), Color("#f6f1e6"), false)
		draw_rect(Rect2(168, 70, 10, 8), Color("#f6f1e6"), false)
		_ellipse(Vector2(160, 172), 70, 18, Color("#b07a4a"))
		draw_rect(Rect2(154, 160, 12, 2), Color("#f6f1e6"))
		_tex(_t("umpire"), Vector2(151, 50))
		_tex(_t(catcher_key), Vector2(149, 58))
		_frame(_t(batter_key), batter_frame, _size(bm), Vector2(164 if batter_right else 113, 37))
		for i in trail.size() - 1:
			draw_circle((trail[i] as Vector2).round(), ball_size * 0.7, Color(1, 1, 1, 0.15 + 0.12 * i))
		if ball.x > 0:
			draw_circle(ball.round(), ball_size, Color.WHITE)
		_frame(_t(pitcher_key), pitcher_frame, _size(pm), PITCHER_AT)

	func _draw_field() -> void:
		draw_rect(Rect2(0, 0, W, H), Color("#3f7a33"))
		draw_rect(Rect2(0, 0, W, 10), Color("#23302a"))
		var arc := PackedVector2Array()
		for i in 41:
			var a := PI + PI * i / 40.0
			arc.append(Vector2(160 + cos(a) * 150, 160 + sin(a) * 150 * 0.95))
		draw_polyline(arc, Color("#1d4a30"), 3)
		draw_colored_polygon(PackedVector2Array([BASES[0] + Vector2(0, 8), BASES[1] + Vector2(14, 0),
			BASES[2] + Vector2(0, -12), BASES[3] + Vector2(-14, 0)]), Color("#b07a4a"))
		draw_colored_polygon(PackedVector2Array([BASES[0] + Vector2(0, -6), BASES[1] + Vector2(-14, 0),
			BASES[2] + Vector2(0, 8), BASES[3] + Vector2(14, 0)]), Color("#4f8a3c"))
		draw_line(BASES[0], Vector2(10, 40), Color("#f6f1e6"))
		draw_line(BASES[0], Vector2(310, 40), Color("#f6f1e6"))
		_ellipse(Vector2(160, 140), 8, 4, Color("#b07a4a"))
		for b in BASES:
			draw_rect(Rect2(b - Vector2(2, 2), Vector2(4, 4)), Color("#f6f1e6"))
		var ft := _t("fielder_" + field_team)
		var fm := _meta("fielder")
		var rm := _meta("runner")
		for i in FIELDERS.size():
			var p: Vector2 = FIELDERS[i]
			if i == chaser:
				p = p.lerp(land, clampf(BASES[0].distance_to(ball) / maxf(1.0, BASES[0].distance_to(land)), 0, 1) * 0.8)
			_frame(ft, _run_frame(fm) if i == chaser else 0, _size(fm), p - Vector2(5, 13))
		var rt := _t("runner_" + bat_team)
		for r in runners:
			var moving: bool = (r["path"] as Array).size() > 1 and (r["pos"] as Vector2) != (r["path"] as Array)[-1]
			_frame(rt, _run_frame(rm) if moving else 0, _size(rm), (r["pos"] as Vector2) - Vector2(5, 13))
		draw_circle((ball + Vector2(0, 1)).round(), 1.5, Color(0, 0, 0, 0.35))
		draw_circle((ball - Vector2(0, ball_h)).round(), 2, Color.WHITE)

	func _tex(t: Texture2D, at: Vector2) -> void:
		if t:
			draw_texture(t, at.round())

	func _ellipse(c: Vector2, rx: float, ry: float, col: Color) -> void:
		var pts := PackedVector2Array()
		for i in 32:
			var a := TAU * i / 32.0
			pts.append(c + Vector2(cos(a) * rx, sin(a) * ry))
		draw_colored_polygon(pts, col)
