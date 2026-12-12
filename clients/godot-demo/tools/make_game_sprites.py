"""Draw placeholder pixel sprites for the in-game screen into art/pixel/game/.

Bodies are about 4.5 heads tall. Pitchers are seen from behind (center-field
broadcast camera) with one release pose per arm slot, mirrored for lefties:
    pitcher_set_<hand>_<team>.png
    pitcher_<slot>_<hand>_<team>.png      slot = over/three_quarter/side/under
    batter_<frame>_<hand>_<team>.png      frame = stance/swing
    catcher_<team>.png, umpire.png, fielder_<team>.png, runner_<team>.png
team = home colours of the user's school ("us") or the opponent ("them").

Run from clients/godot-demo:  python tools/make_game_sprites.py
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "art" / "pixel" / "game"
OUTLINE = (34, 26, 20, 255)
SKIN = (232, 190, 150, 255)
WHITE = (246, 241, 230, 255)
SHADE = (214, 206, 192, 255)
TEAMS = {"us": ((31, 92, 58, 255), (20, 64, 40, 255)), "them": ((40, 62, 120, 255), (26, 40, 84, 255))}
GLOVE = (150, 90, 40, 255)
BAT = (196, 150, 90, 255)


def outline(im):
    src = im.copy()
    w, h = im.size
    px, sp = im.load(), src.load()
    for y in range(h):
        for x in range(w):
            if sp[x, y][3]:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and sp[nx, ny][3] and sp[nx, ny] != OUTLINE:
                    px[x, y] = OUTLINE
                    break
    return im


def limb(d, p0, p1, width, color):
    d.line([p0, p1], fill=color, width=width)


def pitcher(team, pose):
    """Back view, 24x44. pose = 'set' or an arm slot. Drawn right-handed."""
    cap, dark = TEAMS[team]
    im = Image.new("RGBA", (40, 48), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = 20
    # legs and pants (stride on release)
    if pose == "set":
        d.rectangle([cx - 5, 30, cx - 1, 44], fill=WHITE)
        d.rectangle([cx + 1, 30, cx + 5, 44], fill=WHITE)
    else:
        limb(d, (cx - 2, 31), (cx - 8, 44), 5, WHITE)    # stride leg (glove side)
        limb(d, (cx + 2, 31), (cx + 6, 44), 5, WHITE)
    d.rectangle([cx - 6, 45, cx - 1, 46], fill=dark)
    d.rectangle([cx + 1, 45, cx + 6, 46], fill=dark)
    # torso (back): jersey with number
    d.rectangle([cx - 7, 15, cx + 7, 31], fill=WHITE)
    d.rectangle([cx - 7, 29, cx + 7, 31], fill=dark)          # belt
    d.rectangle([cx - 2, 19, cx + 2, 25], fill=cap)           # number
    d.rectangle([cx - 1, 20, cx + 1, 24], fill=WHITE)
    # head from behind: cap and neck
    d.ellipse([cx - 5, 3, cx + 5, 14], fill=SKIN)
    d.pieslice([cx - 6, 2, cx + 6, 14], 180, 360, fill=cap)
    d.rectangle([cx - 6, 7, cx + 6, 9], fill=cap)
    d.rectangle([cx - 3, 10, cx + 3, 13], fill=(60, 44, 32, 255))   # hair under cap
    # arms. Throwing arm on the right of the image (right-hander from behind).
    if pose == "set":
        limb(d, (cx - 7, 17), (cx - 3, 24), 3, WHITE)
        limb(d, (cx + 7, 17), (cx + 3, 24), 3, WHITE)
        d.ellipse([cx - 3, 21, cx + 3, 27], fill=GLOVE)
    else:
        angle = {"over": 80, "three_quarter": 45, "side": 5, "under": -30}[pose]
        sx, sy = cx + 7, 17
        ex = sx + 13 * math.cos(math.radians(angle))
        ey = sy - 13 * math.sin(math.radians(angle))
        limb(d, (sx, sy), (ex, ey), 3, WHITE)
        d.rectangle([ex - 1, ey - 1, ex + 1, ey + 1], fill=SKIN)
        limb(d, (cx - 7, 17), (cx - 14, 24), 3, WHITE)       # glove arm tucks
        d.ellipse([cx - 17, 22, cx - 12, 27], fill=GLOVE)
    return outline(im)


def batter(team, frame):
    """Seen from the pitcher's side, 28x34. Drawn right-handed (stands right of the plate)."""
    cap, dark = TEAMS[team]
    im = Image.new("RGBA", (32, 34), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = 16
    d.rectangle([cx - 4, 21, cx - 1, 32], fill=WHITE)
    d.rectangle([cx + 1, 21, cx + 4, 32], fill=WHITE)
    d.rectangle([cx - 5, 10, cx + 5, 22], fill=WHITE)
    d.rectangle([cx - 5, 20, cx + 5, 21], fill=dark)
    d.ellipse([cx - 4, 1, cx + 4, 10], fill=SKIN)
    d.pieslice([cx - 5, 0, cx + 5, 10], 180, 360, fill=dark)    # helmet
    d.rectangle([cx - 6, 4, cx - 3, 6], fill=dark)               # ear flap (toward pitcher)
    d.point([(cx - 2, 6), (cx + 1, 6)], fill=OUTLINE)
    if frame == "stance":
        limb(d, (cx + 4, 12), (cx + 7, 8), 2, WHITE)
        limb(d, (cx + 7, 8), (cx + 12, 0), 2, BAT)
    else:
        limb(d, (cx - 4, 13), (cx - 9, 13), 2, WHITE)
        limb(d, (cx - 9, 13), (cx - 15, 10), 2, BAT)
    return outline(im)


def catcher(team):
    cap, dark = TEAMS[team]
    im = Image.new("RGBA", (22, 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([4, 9, 17, 17], fill=dark)                    # squat, gear
    d.rectangle([6, 6, 15, 12], fill=(70, 70, 76, 255))       # chest protector
    d.ellipse([7, 0, 14, 7], fill=(60, 60, 66, 255))          # mask
    d.ellipse([15, 7, 20, 13], fill=GLOVE)                     # mitt as a target
    return outline(im)


def umpire():
    im = Image.new("RGBA", (18, 22), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([4, 7, 13, 21], fill=(30, 34, 44, 255))
    d.ellipse([5, 0, 12, 7], fill=(40, 40, 46, 255))
    return outline(im)


def small(team, runner):
    """Tiny figure for the quarter-view field, 8x12."""
    cap, dark = TEAMS[team]
    im = Image.new("RGBA", (10, 14), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([3, 5, 6, 10], fill=WHITE)
    d.rectangle([3, 11, 4, 12] if runner else [3, 11, 6, 12], fill=WHITE)
    d.ellipse([3, 1, 6, 4], fill=SKIN)
    d.rectangle([3, 1, 6, 2], fill=dark if runner else cap)
    return outline(im)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    n = 0
    for team in TEAMS:
        for pose in ("set", "over", "three_quarter", "side", "under"):
            im = pitcher(team, pose)
            name = "pitcher_set" if pose == "set" else f"pitcher_{pose}"
            im.save(OUT / f"{name}_R_{team}.png")
            im.transpose(Image.FLIP_LEFT_RIGHT).save(OUT / f"{name}_L_{team}.png")
            n += 2
        for frame in ("stance", "swing"):
            im = batter(team, frame)
            im.save(OUT / f"batter_{frame}_R_{team}.png")
            im.transpose(Image.FLIP_LEFT_RIGHT).save(OUT / f"batter_{frame}_L_{team}.png")
            n += 2
        catcher(team).save(OUT / f"catcher_{team}.png")
        small(team, False).save(OUT / f"fielder_{team}.png")
        small(team, True).save(OUT / f"runner_{team}.png")
        n += 3
    umpire().save(OUT / "umpire.png")
    print("wrote", n + 1, "sprites to", OUT)


if __name__ == "__main__":
    main()
