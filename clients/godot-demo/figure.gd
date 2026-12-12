class_name Figure
extends Control
## A full-body pixel figure, about 4.7 heads tall: the head comes from the same
## portrait parts as Portrait (art/<style>/<part>/<id>.png, top 25 rows), the
## body is drawn here as a placeholder until body sprites exist.
##
## outfit: "uniform" (players) or "suit" (staff). Size: 32 x 80 art pixels,
## scaled by an integer factor to fit the control.

const ART_W := 32
const ART_H := 80
const HEAD_ROWS := 25       # rows of the portrait parts used for the head + neck
const OUTLINE := Color("#281c16")
const SCHOOL := Color("#1f5c3a")

var look := {}
var outfit := "uniform"
var number := ""            # back number placeholder, not drawn yet


func _init() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func setup(p_look: Dictionary, p_outfit := "uniform") -> Figure:
	look = p_look
	outfit = p_outfit
	queue_redraw()
	return self


func _draw() -> void:
	var s := floori(min(size.x / ART_W, size.y / ART_H))
	if s < 1:
		return
	var o := Vector2(floor((size.x - ART_W * s) / 2.0), size.y - ART_H * s)
	var px := func(x: int, y: int, w: int, h: int, c: Color) -> void:
		draw_rect(Rect2(o + Vector2(x, y) * s, Vector2(w, h) * s), c)
	var skin := _skin_color()
	var top := Color("#f6f1e6") if outfit == "uniform" else Color("#3a3f4a")
	var pants := Color("#f6f1e6") if outfit == "uniform" else Color("#2c3038")
	# outline first, one pixel bigger than each body block
	for b in [[6, 24, 20, 25], [4, 25, 4, 22], [24, 25, 4, 22], [8, 48, 16, 25], [7, 72, 8, 6], [17, 72, 8, 6]]:
		px.call(b[0] - 1, b[1] - 1, b[2] + 2, b[3] + 2, OUTLINE)
	px.call(6, 24, 20, 25, top)                     # torso
	px.call(4, 25, 4, 18, top)                      # sleeves / arms
	px.call(24, 25, 4, 18, top)
	px.call(4, 43, 4, 4, skin)                      # hands
	px.call(24, 43, 4, 4, skin)
	if outfit == "uniform":
		px.call(15, 25, 2, 23, SCHOOL)              # placket
		px.call(6, 24, 20, 1, SCHOOL)               # collar trim
		px.call(8, 47, 16, 2, OUTLINE)              # belt
	else:
		px.call(14, 25, 4, 10, Color("#f6f1e6"))    # shirt
		px.call(15, 26, 2, 9, Color("#8a2b22"))     # tie
	px.call(8, 49, 16, 23, pants)                   # legs
	px.call(15, 58, 2, 14, OUTLINE)                 # gap between legs
	if outfit == "uniform":
		px.call(8, 64, 7, 8, SCHOOL)                # socks
		px.call(17, 64, 7, 8, SCHOOL)
	px.call(7, 72, 8, 6, Color("#1d1a16"))          # shoes
	px.call(17, 72, 8, 6, Color("#1d1a16"))
	# head: the portrait parts' top rows
	for part in Portrait.LAYERS:
		if part == "cap" and outfit != "uniform":
			continue
		if not look.has(part):
			continue
		var tex := Portrait._texture(part, str(look[part]))
		if tex:
			draw_texture_rect_region(tex, Rect2(o, Vector2(ART_W, HEAD_ROWS) * s),
				Rect2(0, 0, ART_W, HEAD_ROWS))


func _skin_color() -> Color:
	var tex := Portrait._texture("skin", str(look.get("skin", "00")))
	if tex == null:
		return Color("#f0c8a0")
	return tex.get_image().get_pixel(16, 16)
