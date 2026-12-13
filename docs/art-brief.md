# 고교야구 키우기: Art brief for AI image models

Paste this file into ChatGPT or Gemini at the start of a new chat, then ask for one asset at a
time with the prompts in section 5. The model's output is a **draft**: every image still goes
through the cleanup in section 7 and is finished by hand in Aseprite before it goes into
`clients/godot-demo/art/pixel/`.

---

## 1. How to use this file

1. Start a fresh chat. Paste sections 2 to 4 (style bible, specs, palette) as the first message
   and say: "Read this. Don't draw yet. Confirm the rules in 5 bullet points."
2. Generate the **style anchor** first (prompt 5.1). Pick the best one. From then on, attach that
   image to every request and say "match this reference exactly".
3. Ask for one asset per message. Paste the prompt block, fill in the `{…}` slots.
4. When a result drifts (wrong proportions, new colors, smooth shading), don't argue with the
   model. Start a new chat with the anchor image attached.
5. Run the cleanup script (section 7), then fix by hand in Aseprite.

---

## 2. Style bible (paste this)

```
PROJECT: a PC management sim about raising a fictional Korean high school baseball club.
The player is the manager; matches are watched, not played.

LOOK
- True pixel art, low resolution, hard edges, no anti-aliasing, no blur, no gradients,
  no glow, no soft brush strokes, no painted texture.
- 1-pixel dark outline (#221a14) around every figure; inner lines may use darker shades
  of the fill color instead of the outline color.
- Flat cel shading: each material uses at most 3 tones (shadow, base, highlight).
  Light comes from the top-left.
- Characters are chibi-leaning but athletic: 4 to 5 heads tall, big readable head,
  clear silhouette, in the spirit of sports-management pixel games (team-manager style).
- Tone: youth sports drama, warm and earnest, a little anime, never cringe or fan-service.
  Faces are simple: dot or small eyes, a short line mouth.

SETTING (very important)
- Korean high school baseball, fictional schools. Text on signs, banners and uniforms is
  Korean (Hangul) or plain block letters. Never Japanese text.
- Do NOT draw the Japanese Koshien look: no shaved-head-only teams, no brass band or
  cheer squad in matching hats, no ivy-covered walls, no all-dirt infield with a black
  scoreboard, no "甲子園"-style banners.
- Korean HS feel: artificial-turf infield with dirt cutouts around bases and mound,
  green outfield fence with padding, modest concrete stands with a few parents, a team bus,
  a school building with a clock, cold early-spring and hot summer light.
- No real people, no real teams, no real logos or brands (no KBO, MLB, Nike, etc.).
  School emblems are simple original shapes plus a Hangul syllable.

OUTPUT
- Flat solid background in pure magenta #FF00FF unless I ask otherwise (I key it out later).
  No shadows on the background, no floor, no frame, no text, no watermark.
- Draw on a visible pixel grid: every art pixel is a square block of identical color.
- Only use colors from the palette I give you.
```

---

## 3. Technical specs

The game renders at **320 x 180 art pixels**, scaled up 3x (960 x 540) with nearest-neighbor
filtering. Every sprite shares that pixel grid: never draw at a higher "density" than this.

| Asset | Frame size (art px) | Frames | File | Notes |
|---|---|---|---|---|
| Pitcher, broadcast view (from behind, center-field camera) | 80 x 92 | 15, horizontal strip (1200 x 92) | `game/pitcher_<slot>_R_<team>.png` | slot = `over`, `three_quarter`, `side`, `under`. Stride lands on frame 8, ball leaves the hand on frame 10, arm smear on 10-11. Ground line at y = 88. |
| Batter, broadcast view | 44 x 40 | 14, strip (616 x 40) | `game/batter_R_<team>.png` | stance 0-1, load 2-4, swing 5-13, contact = frame 8. Ground at y = 37. |
| Fielder, quarter-view field | 10 x 14 | 5, strip (50 x 14) | `game/fielder_<team>.png` | idle 0, run 1-4 |
| Runner, quarter-view field | 10 x 14 | 5, strip (50 x 14) | `game/runner_<team>.png` | idle 0, run 1-4 |
| Catcher (crouched, from behind the pitcher) | 22 x 20 | 1 | `game/catcher_<team>.png` | |
| Umpire | 18 x 22 | 1 | `game/umpire.png` | dark navy, no team color |
| Portrait part layers | 32 x 32 | 1 per id | `<part>/<id>.png` | stacked in order skin, hair, eyes, mouth, cap. All layers share one head position. |
| Full-body figure (menus, ceremonies) | 32 x 80 | 1 | (body not split yet) | top 25 rows = the portrait head |
| Background: broadcast view | 320 x 180 | 1 | `bg/broadcast.png` (new) | camera behind and above the mound, looking at home plate |
| Background: quarter-view field | 320 x 180 | 1 | `bg/field.png` (new) | home plate at (160, 168), 1B (216, 134), 2B (160, 104), 3B (104, 134) |

- `<team>` = `us` (the player's school) or `them` (opponent). **Only draw `us`**: `them` is a
  palette swap (section 4). **Only draw right-handers**: left-handers are the strip mirrored.
- Transparent PNG, 32-bit, no premultiplied alpha, no partial alpha except the arm smear.
- Frames in a strip are equal width, left to right, no gaps, no padding. The figure's feet stay
  on the same ground row in every frame so the strip doesn't "bounce".
- Bodies: 4.5 heads tall. Pitching and batting use a **closed stride / closed stance** (front
  foot lands slightly toward the third-base side for a righty), compact motion like classic
  mobile baseball pixel games, not a realistic rotoscope.

---

## 4. Palette (paste this)

```
PALETTE (use only these, hex)
outline        #221a14
skin           #f7d6b6  #e9be96  #cc9c72   (light, mid, dark tone; shadow = next darker)
skin shadow    #b07c58
hair           #1e1a18  #402c20  #60422a   (black, dark brown, brown)
uniform white  #f6f1e6  shade #d6cec0  deep shade #a89e90
team color     #1f5c3a  dark #14402a  light #2f7d52      (our school: green)
opp. color     #283e78  dark #1a2854  light #3d5aa0      (opponent: navy; swap only)
glove leather  #965a28  dark #6a3c1a
bat wood       #c4965a  dark #8f6a3c
ball red stitch #c8463c
turf           #3f8a3a  #2f6e2e  #5aa64a
dirt           #b88a5a  #94683e
chalk / bases  #f6f1e6
fence padding  #1f4a3a
sky            #8ec6e8  #c9e4f2
concrete       #9a958c  #74706a
UI dark        #1b1d26  UI paper #efe6d2
```

Team colors live only on cap, sleeve trim, stirrups/socks, belt and the jersey's Hangul
letters, so a recolor is a single swap of the three team tones.

---

## 5. Asset prompts

Each block assumes sections 2 to 4 are already in the chat. Attach the style anchor image to
every prompt after 5.1.

### 5.1 Style anchor (do this first)

```
Draw a character lineup reference sheet: 5 high school baseball players from the same
fictional Korean school, standing in a row, front view, full body, 4.5 heads tall.
1) right-handed pitcher holding a glove, 2) catcher in gear holding the mask,
3) slugger resting a bat on the shoulder, 4) small speedy infielder, 5) the manager:
a man in his 40s in a team windbreaker and cap with a clipboard.
White home uniforms with green team color (#1f5c3a) on caps, sleeves and socks;
the jersey chest says "한빛" in green block letters.
Each figure is about 32 art pixels wide and 80 art pixels tall; draw each art pixel
as a 6x6 block. Magenta background. Pixel art rules from the style bible.
```

### 5.2 Portrait heads (for the part layers)

```
Pixel-art bust portrait, 32x32 art pixels (draw each art pixel as a 24x24 block,
canvas 768x768), front view, head centered, shoulders and a white jersey with green
v-neck trim at the bottom 6 rows. Face: {round | long | square jaw}, skin {light | mid | dark}
tone, eyes {small dots | big with a shine pixel | narrow and sharp | determined with brows},
mouth {small smile | grin | flat serious line}, hair {buzz cut | short with fringe |
longer sides | spiky fringe} in {black | dark brown | brown}, {no cap | green team cap}.
Same head size and position as the reference. Magenta background.
```

Make a grid of variants in one go if the model allows it ("a 3x3 grid of different faces,
same head position, each cell 32x32 art pixels"). Afterwards split each face in Aseprite into
the layers `skin`, `hair`, `eyes`, `mouth`, `cap`, and keep every layer aligned to the same
32 x 32 box. New ids just add files (e.g. `hair/40.png`); the game code doesn't change.

### 5.3 Pitcher key poses (one prompt per arm slot)

AI models cannot keep 15 consistent frames. Ask for **6 key poses**, then draw the in-betweens
yourself in Aseprite (the current placeholder strip shows the timing).

```
Pixel-art animation key poses of a right-handed high school pitcher seen FROM BEHIND
(center-field TV camera, slightly above), white uniform, green cap, green number on the back.
Arm slot: {overhand | three-quarter | sidearm | submarine/underhand}.
Six poses in one horizontal row, equal cells, feet on the same ground line:
1) set position, glove at the chest, 2) leg lift (knee up), 3) hands break, stride starts,
4) front foot lands toward home, closed stride, throwing arm cocked,
5) release: arm at the {top | 45 degrees | shoulder height | below the hip} slot,
   upper body tilted {toward the glove side | slightly | toward the throwing side | low},
6) follow-through, back leg swinging forward.
Each cell 80x92 art pixels, each art pixel a 4x4 block. Compact, snappy cartoon motion,
not realistic. Magenta background.
```

Map the six keys to strip frames 0, 3, 6, 8, 10, 13 and fill the rest by hand.

### 5.4 Batter key poses

```
Pixel-art key poses of a right-handed high school batter as seen from the center-field
TV camera (we see his front-left side across the plate), closed stance, white uniform,
green helmet. Five poses in one row, equal cells, feet on one ground line:
1) stance, bat up, 2) load, front heel lifts, 3) stride lands, hands back,
4) contact, bat level over the plate, 5) full follow-through, bat behind the head.
Each cell 44x40 art pixels, each art pixel an 8x8 block. Magenta background.
```

Keys go to frames 0, 3, 5, 8, 12.

### 5.5 Tiny field sprites

```
Tiny pixel-art baseball players for a quarter-view field map, angled from above.
Row 1: a fielder, idle + 4-frame run cycle. Row 2: a base runner in a batting helmet,
idle + 4-frame run cycle. Row 3: a crouched catcher from behind (larger, 22x20),
an umpire in dark navy (18x22). Small sprites are 10x14 art pixels, each art pixel a
12x12 block. White uniforms with green caps. Magenta background.
```

At 10 x 14, expect to redraw these by hand; use the AI result only for the pose idea.

### 5.6 Backgrounds

```
Pixel-art background, 320x180 art pixels (each art pixel a 4x4 block, 1280x720 canvas).
View from a TV camera behind and above the pitcher's mound, looking toward home plate.
Small Korean high school baseball stadium: artificial-turf infield, dirt circle at home,
backstop net, concrete stands with a few parents, a small electronic scoreboard with
Hangul, {spring afternoon | summer noon | autumn evening} light. The mound area in the
lower center is empty (the pitcher sprite goes there), the plate area is clear for the
batter and catcher sprites. No players. No text other than short Hangul signs.
```

```
Pixel-art background, 320x180 art pixels (each art pixel a 4x4 block), angled
quarter view of a whole baseball field from above and behind home plate.
Home plate at bottom center, the diamond as a rhombus: 1B to the right, 2B top center,
3B to the left, outfield fence curving across the top. Turf infield with dirt cutouts,
green padded fence, a few trees and a school building behind the fence. No players.
```

### 5.7 Illustrations (event cards, title screen)

These can be bigger and more detailed, but stay pixel art with the same palette.

```
Pixel-art event illustration, 160x90 art pixels (each art pixel an 8x8 block).
Scene: {e.g. two players arguing in the clubhouse | a freshman bowing to his seniors |
the manager alone in the dugout after a loss | rain delay, team under the roof}.
Same character style as the reference, warm youth-drama mood, no text.
```

```
Title screen key art, 320x180 art pixels (each art pixel a 4x4 block): a high school team
in white and green walking onto a field at sunrise, seen from behind, long shadows,
empty space in the upper third for the game logo. Magenta-free, full background.
```

### 5.8 School emblems

```
Set of 9 original high school baseball emblems in pixel art, each 24x24 art pixels
(each art pixel a 16x16 block), 3x3 grid on magenta. Simple shield, circle or diamond
shapes with one bold Hangul syllable or a simple motif (pine tree, wave, mountain, star,
crane). 2 colors + outline each. Nothing resembling real team logos.
```

---

## 6. Consistency tips

- **One anchor, always attached.** The model copies an image far better than it follows a
  description. Re-attach it every message; don't rely on chat memory.
- **Say the grid explicitly** ("each art pixel a 4x4 block, canvas 320x368") and keep the same
  block size for every asset of one type. Odd block sizes come back mushy.
- **Ask for rows of poses in one image**, never one frame per message: frames made separately
  never match.
- **Right-handers only, `us` colors only.** Mirroring and palette swaps are free and exact.
- **New chat when it drifts.** Long chats slowly add gradients, shine and extra colors.
- **Keep a log** of the prompt + seed/version that produced each kept image (a line in the
  Aseprite file name is enough), so a set can be extended later.
- Gemini tends to keep a character the same across edits better ("edit this image: raise
  the arm"); ChatGPT tends to follow layout and grid instructions better. Try both on the
  anchor and keep the one that fits.

---

## 7. What image models get wrong with pixel art, and the cleanup

What you will see:

- **Fake pixels.** The image looks pixelated but blocks are uneven (5, 6, 7 px), drift off the
  grid, and edges are anti-aliased. It is a painting of pixel art, not pixel art.
- **Too many colors.** Hundreds of near-identical shades, soft gradients, glow.
- **No real transparency.** "Transparent background" often returns a fake checkerboard or a
  gray halo. That's why the brief asks for magenta #FF00FF and keys it out.
- **Wrong scale.** It ignores "32 x 32" and draws far more detail than fits.
- **Inconsistent frames.** Limb lengths, hat, number and colors change between poses.
- **Text.** Hangul comes out garbled. Add text in Aseprite or in Godot, not in the image.
- **Baseball mistakes.** Glove on the throwing hand, bat held wrong, extra fingers,
  catcher gear on fielders. Check every frame.

Cleanup, in order:

1. Crop to the asset, then downscale to the target art size with **box/area** averaging
   (not nearest: nearest picks random pixels off a fake grid).
2. Key out magenta: every pixel close to #FF00FF becomes fully transparent; remove the
   leftover pink fringe.
3. Snap every pixel to the palette (section 4).
4. Open in Aseprite: fix the outline to 1 px, clean stray pixels, line up feet to the ground
   row, draw in-between frames, export as a horizontal strip with the file name from section 3.

A script for steps 1 to 3 (Python + Pillow, run from the repo root):

```python
# python clean_ai_sprite.py in.png out.png 80 92
import sys
from PIL import Image

PALETTE = """221a14 f7d6b6 e9be96 cc9c72 b07c58 1e1a18 402c20 60422a f6f1e6 d6cec0 a89e90
1f5c3a 14402a 2f7d52 283e78 1a2854 3d5aa0 965a28 6a3c1a c4965a 8f6a3c c8463c 3f8a3a
2f6e2e 5aa64a b88a5a 94683e 1f4a3a 8ec6e8 c9e4f2 9a958c 74706a 1b1d26 efe6d2""".split()
PAL = [tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in PALETTE]

src, dst, w, h = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
im = Image.open(src).convert("RGB").resize((w, h), Image.BOX)
out = Image.new("RGBA", (w, h))
for y in range(h):
    for x in range(w):
        r, g, b = im.getpixel((x, y))
        if r > 180 and b > 180 and g < 110:        # magenta key, incl. pink fringe
            continue
        out.putpixel((x, y), (*min(PAL, key=lambda p: sum((a - c) ** 2 for a, c in zip(p, (r, g, b)))), 255))
out.save(dst)
```

For a strip, cut the AI image into equal cells first and run the script per cell, or pass
the full strip size (e.g. `1200 92` for 15 pitcher frames) if the cells are already even.

---

## 8. Licensing note

Check the current terms of the image tool you use before selling the game (commercial use,
ownership of outputs). Keep the prompts and source images, and don't feed in other games'
sprites or art as references: use only this project's own anchor images.
