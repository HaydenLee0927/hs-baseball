class_name Portrait
extends Control
## A player portrait stacked from part images: art/<style>/<part>/<id>.png.
##
## The engine (via the bridge) only sends part ids, so swapping the whole art
## style (pixel -> anime) means adding a new art/<style>/ folder and changing
## ART_STYLE. Missing parts are skipped, so a style can be filled in gradually.

const ART_STYLE := "pixel"
const LAYERS := ["skin", "hair", "eyes", "mouth", "cap"]

static var _cache := {}


func _init() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST   # crisp pixels at any size
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func set_look(look: Dictionary) -> void:
	for c in get_children():
		c.queue_free()
	for part in LAYERS:
		if not look.has(part):
			continue
		var tex := _texture(part, str(look[part]))
		if tex == null:
			continue
		var r := TextureRect.new()
		r.texture = tex
		r.set_anchors_preset(Control.PRESET_FULL_RECT)
		r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		r.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		r.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(r)


static func _texture(part: String, id: String) -> Texture2D:
	var path := "res://art/%s/%s/%s.png" % [ART_STYLE, part, id]
	if not _cache.has(path):
		_cache[path] = load(path) if ResourceLoader.exists(path) else null
	return _cache[path]
