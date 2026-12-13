"""Draw the placeholder pixel-art portrait parts into art-src/pixel/portrait.aseprite.

Every portrait is a stack of 32x32 layers, one image per part id. In the
Aseprite file each part is a group and each id a layer inside it;
tools/export_art.py writes them out as
    art/<style>/<part>/<id>.png    part = skin, eyes, mouth, hair, cap
A new art style (e.g. anime) only has to provide the same files under
art/<style>/ at any size; the game code does not change.

Run from clients/godot-demo:  python tools/make_pixel_parts.py [--force]
An existing portrait.aseprite is kept unless --force (it may hold hand edits).
"""
import sys
from pathlib import Path

from PIL import Image

import ase

SRC = Path(__file__).resolve().parents[1] / "art-src" / "pixel"
W = H = 32
OUTLINE = (40, 28, 22, 255)

SKINS = [(247, 214, 182), (233, 190, 150), (204, 156, 114)]
HAIR_COLORS = [(30, 26, 24), (64, 44, 32), (96, 66, 42)]
CAP = (31, 92, 58)          # school green
CAP_DARK = (20, 64, 40)
JERSEY = (246, 241, 230)
TRIM = (31, 92, 58)


def img():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def rect(im, x0, y0, x1, y1, c):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if 0 <= x < W and 0 <= y < H:
                im.putpixel((x, y), (*c[:3], 255))


def outline(im):
    """Dark 1px outline around every opaque pixel, for the pixel-art look."""
    src = im.copy()
    for y in range(H):
        for x in range(W):
            if src.getpixel((x, y))[3]:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H and src.getpixel((nx, ny))[3]:
                    im.putpixel((x, y), OUTLINE)
                    break
    return im


def head_rows(shape):
    """(y, x0, x1) spans of the head for each face shape."""
    if shape == 0:   # round
        spans = {9: (12, 19), 10: (11, 20), 11: (10, 21)}
        spans.update({y: (10, 21) for y in range(12, 20)})
        spans.update({20: (11, 20), 21: (12, 19), 22: (13, 18)})
    elif shape == 1:  # long
        spans = {9: (12, 19), 10: (11, 20)}
        spans.update({y: (11, 20) for y in range(11, 21)})
        spans.update({21: (12, 19), 22: (12, 19), 23: (13, 18)})
    else:             # square jaw
        spans = {9: (11, 20)}
        spans.update({y: (10, 21) for y in range(10, 21)})
        spans.update({21: (11, 20), 22: (12, 19)})
    return spans


def skin_layer(shape, tone):
    im = img()
    c = SKINS[tone]
    # jersey and neck
    rect(im, 4, 26, 27, 31, JERSEY)
    rect(im, 4, 26, 27, 26, TRIM)
    rect(im, 14, 27, 17, 31, TRIM)       # v-neck placket
    rect(im, 13, 22, 18, 26, [int(v * 0.9) for v in c])
    for y, (x0, x1) in head_rows(shape).items():
        rect(im, x0, y, x1, y, c)
    rect(im, 9, 15, 9, 17, c)            # ears
    rect(im, 22, 15, 22, 17, c)
    return outline(im)


def eyes_layer(kind):
    im = img()
    dark = (30, 24, 20)
    if kind == 0:     # dots
        rect(im, 13, 16, 13, 17, dark); rect(im, 18, 16, 18, 17, dark)
    elif kind == 1:   # big with shine
        rect(im, 12, 15, 14, 17, dark); rect(im, 17, 15, 19, 17, dark)
        rect(im, 12, 15, 12, 15, (255, 255, 255)); rect(im, 17, 15, 17, 15, (255, 255, 255))
    elif kind == 2:   # narrow / sharp
        rect(im, 12, 16, 14, 16, dark); rect(im, 17, 16, 19, 16, dark)
    else:             # determined, with brows
        rect(im, 13, 16, 14, 17, dark); rect(im, 17, 16, 18, 17, dark)
        rect(im, 12, 14, 14, 14, dark); rect(im, 17, 14, 19, 14, dark)
    return im


def mouth_layer(kind):
    im = img()
    c = (120, 54, 44)
    if kind == 0:
        rect(im, 15, 20, 16, 20, c)
    elif kind == 1:   # grin
        rect(im, 14, 20, 17, 20, c); rect(im, 15, 21, 16, 21, c)
    else:             # flat, serious
        rect(im, 14, 20, 17, 20, (90, 44, 36))
    return im


def hair_layer(style, color):
    """Only the hair that shows under the cap: sideburns, fringe, back."""
    im = img()
    c = HAIR_COLORS[color]
    if style == 0:    # buzz: thin sides
        rect(im, 10, 12, 10, 14, c); rect(im, 21, 12, 21, 14, c)
    elif style == 1:  # short with fringe
        rect(im, 10, 12, 11, 15, c); rect(im, 20, 12, 21, 15, c); rect(im, 12, 12, 16, 13, c)
    elif style == 2:  # longer sides
        rect(im, 9, 11, 10, 19, c); rect(im, 21, 11, 22, 19, c)
    else:             # spiky fringe
        rect(im, 10, 12, 11, 14, c); rect(im, 20, 12, 21, 14, c)
        for x in (12, 14, 16, 18):
            rect(im, x, 12, x + 1, 13, c); rect(im, x, 14, x, 14, c)
    return outline(im)


def cap_layer():
    im = img()
    rect(im, 11, 6, 20, 6, CAP)
    rect(im, 10, 7, 21, 11, CAP)
    rect(im, 9, 11, 23, 11, CAP_DARK)     # brim
    rect(im, 20, 12, 25, 12, CAP_DARK)
    rect(im, 15, 8, 16, 9, (246, 241, 230))   # badge
    return outline(im)


def main():
    parts = {   # bottom to top, the order Portrait stacks them
        "skin": {f"{s}{t}": skin_layer(s, t) for s in range(3) for t in range(3)},
        "hair": {f"{s}{c}": hair_layer(s, c) for s in range(4) for c in range(3)},
        "eyes": {str(k): eyes_layer(k) for k in range(4)},
        "mouth": {str(k): mouth_layer(k) for k in range(3)},
        "cap": {"0": cap_layer()},
    }
    path = SRC / "portrait.aseprite"
    if path.exists() and "--force" not in sys.argv:
        print("kept", path, "(already exists; --force overwrites hand edits)")
        return
    # one group per part, one layer per part id; the first id of each part is
    # shown so the file opens as a whole face
    layers, cels = [], {}
    for part, images in parts.items():
        layers.append(ase.Layer(part, group=True))
        for n, (pid, im) in enumerate(images.items()):
            cels[len(layers)] = ase.Cel(0, 0, im)
            layers.append(ase.Layer(pid, level=1, visible=n == 0))
    SRC.mkdir(parents=True, exist_ok=True)
    ase.write(path, ase.Sprite(W, H, layers, [cels], [100]))
    print("wrote", sum(len(v) for v in parts.values()), "parts to", path)


if __name__ == "__main__":
    main()
