extends Control
## First-play tips: a small card in the bottom-right corner that appears the first
## time each screen is in front of the player. It never blocks the game (mouse passes
## through everywhere except the card), waits while intro / matches / ceremonies are on
## screen, and remembers what it has shown in user://settings.cfg (per player, not per
## save). Settings: tips on/off, and "replay".
##
## Screens ask with m.tutorial.tip("key"); the three roster tips and the per-tab tips
## are asked here from _process, so no screen needs to know about the tutorial.

const PATH := "user://settings.cfg"

## Tip texts live in the engine's data/dialogue.json (slots tip.<key>.title / tip.<key>.body):
## roster lineup training auto calendar events scout transfer coach contract.
const ROSTER_KEYS := ["roster", "training", "auto"]

var m   # main.gd
var enabled := true
var _persist := true
var seen := {}               # key -> true
var _queue: Array = []       # [key, modal]
var _current := ""
var _card: PanelContainer
var _title: Label
var _body: Label
var _count: Label


func build(main) -> void:
	m = main
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_load()
	var args := OS.get_cmdline_user_args()
	if args.size():   # screenshot automation: nothing stored, and no tips unless asked for
		_persist = false
		enabled = "--tips" in args
		for a in args:   # --tipseen=roster,training: treat those as already shown
			if a.begins_with("--tipseen="):
				for k in a.substr(10).split(","):
					seen[k] = true
	_card = m._panel()
	_card.custom_minimum_size = Vector2(430, 0)
	_card.mouse_filter = Control.MOUSE_FILTER_STOP
	_card.anchor_left = 1.0
	_card.anchor_right = 1.0
	_card.anchor_top = 1.0
	_card.anchor_bottom = 1.0
	_card.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	_card.grow_vertical = Control.GROW_DIRECTION_BEGIN
	_card.offset_right = -20
	_card.offset_bottom = -20
	add_child(_card)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	_card.add_child(m._pad(v, 16, 12))
	var top := HBoxContainer.new()
	v.add_child(top)
	_title = m._label("", 20, m.INK, m.title_font)
	_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top.add_child(_title)
	top.add_child(m._label("도움말", 12, m.DIRT, m.bold_font))
	_body = m._label("", 14, m.INK)
	_body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_body.custom_minimum_size.x = 396
	v.add_child(_body)
	var foot := HBoxContainer.new()
	foot.add_theme_constant_override("separation", 8)
	v.add_child(foot)
	_count = m._label("", 12, m.MUTED)
	_count.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	foot.add_child(_count)
	var off: Button = m._button("팁 끄기", Color.TRANSPARENT, m.MUTED, _turn_off)
	off.tooltip_text = "설정에서 다시 켤 수 있습니다"
	foot.add_child(off)
	foot.add_child(m._button("알겠어요", m.HI, m.INK, _dismiss))
	_card.hide()


func _load() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(PATH) != OK:
		return
	enabled = cfg.get_value("tips", "enabled", true)
	for k in cfg.get_value("tips", "seen", []):
		seen[k] = true


func _save() -> void:
	var cfg := ConfigFile.new()
	cfg.load(PATH)   # keep anything else stored there
	cfg.set_value("tips", "enabled", enabled)
	cfg.set_value("tips", "seen", seen.keys())
	if _persist:
		cfg.save(PATH)


## Ask for a tip. Shown once ever; modal tips belong to a popup that is itself on screen.
func tip(key: String, modal := false) -> void:
	if not enabled or seen.has(key) or key == _current or _queue.any(func(q): return q[0] == key):
		return
	_queue.append([key, modal])


func _blocked(modal: bool) -> bool:
	if m.intro.visible or m.game_screen.visible or m.state.is_empty():
		return true
	if modal:
		return false
	return m.result_popup.visible or m.ceremony_view.visible or m.event_view.is_open() \
		or m.settings_popup.visible or m.save_popup.visible or m.career_view.visible or m.coach_view.visible


func _process(_dt: float) -> void:
	if not enabled:
		if _card.visible:
			_card.hide()
		return
	if _current != "":
		return
	# Tips tied to the screen in front: asked every frame, cheap, and shown once.
	if m.roster_view.visible:
		for k in ROSTER_KEYS:
			tip(k)
	elif m.season_view.visible:
		tip("calendar")
	elif m.scout_view.visible:
		tip("scout")
	elif m.transfer_view.visible:
		tip("transfer")
	if _queue.is_empty():
		return
	var next: Array = _queue[0]
	if _blocked(next[1]):
		return
	_queue.pop_front()
	_show(next[0])


func _show(key: String) -> void:
	_current = key
	_title.text = m.say("tip.%s.title" % key)
	_body.text = m.say("tip.%s.body" % key)
	var rest := _queue.size()
	_count.text = "이어서 %d개" % rest if rest > 0 else ""
	_card.show()


func _dismiss() -> void:
	if _current != "":
		seen[_current] = true
	_current = ""
	_card.hide()
	_save()


func _turn_off() -> void:
	_dismiss()
	set_enabled(false)


func set_enabled(on: bool) -> void:
	enabled = on
	if not on:
		_queue.clear()
		if _current != "":
			_current = ""
		_card.hide()
	_save()


## Settings: forget everything shown so far and show it all again.
func replay() -> void:
	seen.clear()
	_queue.clear()
	_current = ""
	_card.hide()
	enabled = true
	_save()
