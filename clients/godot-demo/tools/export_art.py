"""Export the Aseprite sources in art-src/ to the PNG (+ JSON) files the game loads.

    art-src/<style>/game/<name>.aseprite  ->  art/<style>/game/<name>[_R|_L][_us|_them].png
                                              art/<style>/game/<name>.json
    art-src/<style>/portrait.aseprite     ->  art/<style>/<part>/<id>.png

Game sprites become a horizontal strip, one frame after another. Sprites
drawn in the user's school colours get an opponent copy with those colours
swapped (TEAM_COLORS); pitchers and batters, drawn right-handed, get a
mirrored left-handed copy. The JSON next to them carries what game_screen.gd
reads from the Aseprite file: frame size and count, frame durations (ms),
tags (name -> [from, to]) and slices as points (name -> [x, y], the centre of
the slice's first key).

The portrait file has one group per part (skin, hair, eyes, mouth, cap) and
one layer per part id; each layer is written out on its own, shown or hidden.

Needs Pillow (pip install pillow); Aseprite itself is not needed.
Run from clients/godot-demo:
    python tools/export_art.py            export everything
    python tools/export_art.py --check    only report files that are out of date
"""
import json
import sys
from pathlib import Path

from PIL import Image

import ase

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / "art-src", ROOT / "art"
# the user's school colours as drawn, and what they become for the opponent
TEAM_COLORS = {(31, 92, 58): (40, 62, 120), (20, 64, 40): (26, 40, 84)}
HANDED = ("pitcher_", "batter")


def strip(sprite):
    w, h = sprite.width, sprite.height
    sheet = Image.new("RGBA", (w * len(sprite.frames), h), (0, 0, 0, 0))
    for i in range(len(sprite.frames)):
        sheet.paste(ase.render(sprite, i), (i * w, 0))
    return sheet


def mirror(sheet, frame_w):
    """Mirror each frame in place (frame order kept)."""
    out = sheet.copy()
    for x in range(0, sheet.width, frame_w):
        box = (x, 0, x + frame_w, sheet.height)
        out.paste(sheet.crop(box).transpose(Image.FLIP_LEFT_RIGHT), box)
    return out


def recolor(sheet):
    out = sheet.copy()
    px = out.load()
    for y in range(out.height):
        for x in range(out.width):
            p = px[x, y]
            if p[:3] in TEAM_COLORS:
                px[x, y] = (*TEAM_COLORS[p[:3]], p[3])
    return out


def meta(sprite):
    points = {}
    for name, keys in sprite.slices:
        _, x, y, w, h = keys[0]
        points[name] = [x + (w - 1) // 2, y + (h - 1) // 2]
    return {"frame_size": [sprite.width, sprite.height], "frames": len(sprite.frames),
            "durations_ms": sprite.durations, "tags": {n: [a, b] for n, a, b in sprite.tags},
            "points": points}


def game_outputs(path):
    """{output path: Image or JSON text} for one game sprite source."""
    sprite = ase.read(path)
    name = path.stem
    sheet = strip(sprite)
    teamed = any(p[:3] in TEAM_COLORS for _, p in sheet.getcolors(1 << 24) if p[3])
    hands = {"R": sheet, "L": mirror(sheet, sprite.width)} if name.startswith(HANDED) else {"": sheet}
    folder = OUT / path.parent.relative_to(SRC)
    out = {}
    for hand, img in hands.items():
        base = name + (f"_{hand}" if hand else "")
        if teamed:
            out[folder / f"{base}_us.png"] = img
            out[folder / f"{base}_them.png"] = recolor(img)
        else:
            out[folder / f"{base}.png"] = img
    out[folder / f"{name}.json"] = json.dumps(meta(sprite), sort_keys=True) + "\n"
    return out


def portrait_outputs(path):
    sprite = ase.read(path)
    folder = OUT / path.parent.relative_to(SRC)
    out, group = {}, None
    for i, ly in enumerate(sprite.layers):
        if ly.group:
            group = ly.name
        elif group and ly.level == 1:
            out[folder / group / f"{ly.name}.png"] = ase.render(sprite, 0, [i])
    return out


def same(path, value):
    if not path.exists():
        return False
    if isinstance(value, str):
        return path.read_text(encoding="utf-8") == value
    old = Image.open(path).convert("RGBA")
    return old.size == value.size and old.tobytes() == value.convert("RGBA").tobytes()


def main():
    check = "--check" in sys.argv
    outputs = {}
    for path in sorted(SRC.glob("*/game/*.aseprite")):
        outputs.update(game_outputs(path))
    for path in sorted(SRC.glob("*/portrait.aseprite")):
        outputs.update(portrait_outputs(path))
    stale = [p for p, v in outputs.items() if not same(p, v)]
    for p in stale:
        if check:
            print("out of date:", p.relative_to(ROOT))
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(outputs[p], str):
            p.write_text(outputs[p], encoding="utf-8", newline="\n")
        else:
            outputs[p].save(p)
        print("wrote", p.relative_to(ROOT))
    print(f"{len(outputs)} files, {len(stale)} {'out of date' if check else 'written'}")
    if check and stale:
        sys.exit(1)


if __name__ == "__main__":
    main()
