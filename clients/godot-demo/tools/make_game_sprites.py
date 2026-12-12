"""Draw placeholder pixel sprites for the in-game screen into art/pixel/game/.

Bodies are about 4.5 heads tall. Players are drawn from a small 2D skeleton
(joint angles) so an action can have many in-between frames. Each animated
sprite is a horizontal strip of equal frames:
    pitcher_<slot>_<hand>_<team>.png   15 frames, 68x84 each, seen from behind
                                       (center-field broadcast camera)
                                       slot = over/three_quarter/side/under
    batter_<hand>_<team>.png           14 frames, 40x36 each: stance 0-1,
                                       load 2-4, swing 5-13 (contact = 8)
    fielder_<team>.png, runner_<team>.png   5 frames, 10x14: idle, run 1-4
    catcher_<team>.png, umpire.png     single frame
team = home colours of the user's school ("us") or the opponent ("them").
Left-handers are the right-handed strips mirrored.

The pitcher is drawn at its on-screen size (no scaling in Godot), so every
sprite shares one pixel grid.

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
HAIR = (60, 44, 32, 255)
TEAMS = {"us": ((31, 92, 58, 255), (20, 64, 40, 255)), "them": ((40, 62, 120, 255), (26, 40, 84, 255))}
GLOVE = (150, 90, 40, 255)
BAT = (196, 150, 90, 255)
SMEAR = (246, 241, 230, 150)

PITCH_FRAMES = 15
RELEASE_FRAME = 10      # ball leaves the hand (game_screen.gd uses the same numbers)
STRIDE_FRAME = 8        # front foot lands
BATTER_FRAMES = 14
CONTACT_FRAME = 8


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
                if 0 <= nx < w and 0 <= ny < h and sp[nx, ny][3] == 255 and sp[nx, ny] != OUTLINE:
                    px[x, y] = OUTLINE
                    break
    return im


def limb(d, p0, p1, width, color):
    d.line([p0, p1], fill=color, width=width)
    r = (width - 1) / 2
    d.ellipse([p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r], fill=color)


def step(p, angle, length):
    """Point `length` away from p at `angle` degrees (0 = right, 90 = up)."""
    a = math.radians(angle)
    return (p[0] + length * math.cos(a), p[1] - length * math.sin(a))


def lerp_angle(a, b, t):
    diff = (b - a + 180) % 360 - 180
    return a + diff * t


def tween(keys, n):
    """keys: {frame: pose dict}. Returns n poses; numbers ease between keyframes,
    other values (flags) hold from the previous keyframe."""
    frames = sorted(keys)
    out = []
    for f in range(n):
        k0 = max(k for k in frames if k <= f)
        later = [k for k in frames if k > f]
        if not later:
            out.append(dict(keys[k0]))
            continue
        k1 = later[0]
        t = (f - k0) / (k1 - k0)
        t = t * t * (3 - 2 * t)
        a, b = keys[k0], keys[k1]
        pose = {}
        for name, v in a.items():
            if isinstance(v, bool) or isinstance(v, str):
                pose[name] = v
            elif name.endswith("_a"):
                pose[name] = lerp_angle(v, b[name], t)
            else:
                pose[name] = v + (b[name] - v) * t
        out.append(pose)
    return out


# ------------------------------------------------------------------ pitcher
# Angles in degrees. Right-hander from behind: throwing arm on the image right,
# glove side (and the stride leg) on the image left.
PITCH_KEYS = {
    0: dict(hx=34, torso_a=90, lean=1.0, lth_a=262, lsh_a=268, rth_a=278, rsh_a=272,
            rup_a=235, rfo_a=160, lup_a=300, lfo_a=20, plant="both", arm_front=False),
    2: dict(hx=34, torso_a=90, lean=1.0, lth_a=262, lsh_a=268, rth_a=278, rsh_a=272,
            rup_a=220, rfo_a=130, lup_a=315, lfo_a=45, plant="both", arm_front=False),
    4: dict(hx=36, torso_a=86, lean=1.0, lth_a=175, lsh_a=255, rth_a=272, rsh_a=270,
            rup_a=215, rfo_a=120, lup_a=320, lfo_a=50, plant="r", arm_front=False),
    5: dict(hx=36, torso_a=85, lean=1.0, lth_a=172, lsh_a=252, rth_a=272, rsh_a=270,
            rup_a=215, rfo_a=120, lup_a=320, lfo_a=50, plant="r", arm_front=False),
    6: dict(hx=34, torso_a=88, lean=1.0, lth_a=205, lsh_a=245, rth_a=285, rsh_a=275,
            rup_a=290, rfo_a=285, lup_a=200, lfo_a=190, plant="r", arm_front=True),
    8: dict(hx=30, torso_a=94, lean=0.95, lth_a=222, lsh_a=258, rth_a=305, rsh_a=290,
            rup_a=15, rfo_a=95, lup_a=175, lfo_a=178, plant="both", arm_front=True),
    10: dict(hx=28, torso_a=100, lean=0.9, lth_a=228, lsh_a=262, rth_a=312, rsh_a=300,
             rup_a=45, rfo_a=45, lup_a=235, lfo_a=330, plant="both", arm_front=True),
    11: dict(hx=27, torso_a=104, lean=0.85, lth_a=230, lsh_a=264, rth_a=318, rsh_a=330,
             rup_a=10, rfo_a=345, lup_a=245, lfo_a=320, plant="l", arm_front=True),
    12: dict(hx=27, torso_a=106, lean=0.8, lth_a=232, lsh_a=266, rth_a=320, rsh_a=345,
             rup_a=225, rfo_a=245, lup_a=255, lfo_a=300, plant="l", arm_front=False),
    14: dict(hx=28, torso_a=98, lean=0.85, lth_a=240, lsh_a=268, rth_a=290, rsh_a=290,
             rup_a=240, rfo_a=250, lup_a=260, lfo_a=290, plant="both", arm_front=False),
}
# Release arm per slot: (upper arm, forearm) angles at frames 10 and 11, torso tilt.
SLOTS = {
    "over": ((80, 88), (60, 30), 102),
    "three_quarter": ((45, 45), (20, 350), 98),
    "side": ((8, 5), (350, 330), 86),
    "under": ((330, 325), (320, 300), 72),
}


def pitch_poses(slot):
    keys = {f: dict(p) for f, p in PITCH_KEYS.items()}
    (u10, f10), (u11, f11), tilt = SLOTS[slot]
    keys[10].update(rup_a=u10, rfo_a=f10, torso_a=tilt)
    keys[11].update(rup_a=u11, rfo_a=f11, torso_a=tilt + (4 if tilt >= 90 else -4))
    if slot in ("side", "under"):
        drop = 2 if slot == "side" else 4             # lower, wider stride
        keys[10]["lth_a"] += drop * 2
        keys[11]["lth_a"] += drop * 2
        keys[8]["rup_a"] = {"side": 0, "under": 340}[slot]
        keys[8]["rfo_a"] = {"side": 60, "under": 20}[slot]
    return tween(keys, PITCH_FRAMES)


def draw_pitcher(team, p, frame, slot):
    cap, dark = TEAMS[team]
    im = Image.new("RGBA", (68, 84), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    thigh, shin, up, fore, torso = 15, 15, 10, 10, 22 * p["lean"]
    # build with the hip at y=0, then drop so the planted foot touches the ground
    hip = (p["hx"], 0.0)
    perp = p["torso_a"] - 90
    lhip, rhip = step(hip, perp + 180, 5), step(hip, perp, 5)
    lknee = step(lhip, p["lth_a"], thigh)
    lfoot = step(lknee, p["lsh_a"], shin)
    rknee = step(rhip, p["rth_a"], thigh)
    rfoot = step(rknee, p["rsh_a"], shin)
    feet = {"l": lfoot[1], "r": rfoot[1], "both": max(lfoot[1], rfoot[1])}[p["plant"]]
    dy = 80 - feet

    def m(pt):
        return (pt[0], pt[1] + dy)
    hip, lhip, rhip, lknee, lfoot, rknee, rfoot = map(m, (hip, lhip, rhip, lknee, lfoot, rknee, rfoot))
    neck = step(hip, p["torso_a"], torso)
    lsh, rsh = step(neck, perp + 180, 8), step(neck, perp, 8)
    relb = step(rsh, p["rup_a"], up)
    rhand = step(relb, p["rfo_a"], fore)
    lelb = step(lsh, p["lup_a"], up)
    lhand = step(lelb, p["lfo_a"], fore)
    head = step(neck, p["torso_a"], 8)

    def throwing_arm():
        limb(d, rsh, relb, 5, WHITE)
        limb(d, relb, rhand, 4, WHITE)
        d.rectangle([rhand[0] - 1.5, rhand[1] - 1.5, rhand[0] + 1.5, rhand[1] + 1.5], fill=SKIN)
        if frame < RELEASE_FRAME:
            d.rectangle([rhand[0] - 0.5, rhand[1] - 0.5, rhand[0] + 0.5, rhand[1] + 0.5], fill=WHITE)

    def glove_arm():
        limb(d, lsh, lelb, 5, WHITE)
        limb(d, lelb, lhand, 4, WHITE)
        d.ellipse([lhand[0] - 3.5, lhand[1] - 3, lhand[0] + 3.5, lhand[1] + 3], fill=GLOVE)

    # legs: back (pivot) leg first, then the stride leg
    for hp, kn, ft in ((rhip, rknee, rfoot), (lhip, lknee, lfoot)):
        limb(d, hp, kn, 7, WHITE)
        limb(d, kn, ft, 6, WHITE)
        sock = step(ft, 90, 3)
        limb(d, sock, ft, 6, dark)
        d.rectangle([ft[0] - 3, ft[1] - 1, ft[0] + 3, ft[1] + 1], fill=OUTLINE)    # spikes
    if not p["arm_front"]:      # hands at the chest or arm across the body: hidden behind the back
        throwing_arm()
        if frame < RELEASE_FRAME:
            glove_arm()
    # torso: quad from shoulders to hips, shaded on the glove side
    d.polygon([lsh, rsh, step(rhip, p["torso_a"], 2), step(lhip, p["torso_a"], 2)], fill=WHITE)
    d.polygon([lsh, step(lsh, perp, 3), step(lhip, perp + 0, 3), lhip], fill=SHADE)
    belt0, belt1 = step(lhip, p["torso_a"], 2), step(rhip, p["torso_a"], 2)
    d.line([belt0, belt1], fill=dark, width=3)
    num = step(hip, p["torso_a"], torso * 0.55)
    d.rectangle([num[0] - 3, num[1] - 4, num[0] + 3, num[1] + 4], fill=cap)
    d.rectangle([num[0] - 1, num[1] - 2, num[0] + 1, num[1] + 2], fill=WHITE)
    # head from behind: neck, hair, cap with brim edge
    d.ellipse([head[0] - 7, head[1] - 8, head[0] + 7, head[1] + 8], fill=SKIN)
    d.rectangle([head[0] - 5, head[1] - 1, head[0] + 5, head[1] + 5], fill=HAIR)
    d.pieslice([head[0] - 8, head[1] - 9, head[0] + 8, head[1] + 7], 180, 360, fill=cap)
    d.rectangle([head[0] - 8, head[1] - 2, head[0] + 8, head[1]], fill=cap)
    if p["arm_front"] or frame >= RELEASE_FRAME:
        glove_arm()
    if p["arm_front"]:
        throwing_arm()
    return outline(im)


# ------------------------------------------------------------------ batter
# Seen from the pitcher's side; right-handed batter faces the plate (image left).
BAT_KEYS = {
    0: dict(hx=19, crouch=0, lth_a=250, lsh_a=270, rth_a=290, rsh_a=270, hand_dx=4, hand_dy=-3, bat_a=62, plant="both", smear=False),
    1: dict(hx=19, crouch=0, lth_a=250, lsh_a=270, rth_a=290, rsh_a=270, hand_dx=4, hand_dy=-4, bat_a=72, plant="both", smear=False),
    3: dict(hx=21, crouch=1, lth_a=225, lsh_a=255, rth_a=285, rsh_a=268, hand_dx=6, hand_dy=-4, bat_a=55, plant="r", smear=False),
    4: dict(hx=21, crouch=1, lth_a=225, lsh_a=255, rth_a=285, rsh_a=268, hand_dx=7, hand_dy=-4, bat_a=50, plant="r", smear=False),
    6: dict(hx=18, crouch=2, lth_a=235, lsh_a=260, rth_a=300, rsh_a=280, hand_dx=4, hand_dy=-2, bat_a=20, plant="both", smear=False),
    8: dict(hx=17, crouch=2, lth_a=240, lsh_a=262, rth_a=305, rsh_a=285, hand_dx=-2, hand_dy=0, bat_a=180, plant="both", smear=True),
    10: dict(hx=17, crouch=1, lth_a=245, lsh_a=265, rth_a=300, rsh_a=290, hand_dx=-6, hand_dy=-2, bat_a=150, plant="both", smear=False),
    13: dict(hx=18, crouch=0, lth_a=250, lsh_a=268, rth_a=295, rsh_a=300, hand_dx=-3, hand_dy=-6, bat_a=20, plant="both", smear=False),
}


def draw_batter(team, p):
    cap, dark = TEAMS[team]
    im = Image.new("RGBA", (40, 36), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    hip = (p["hx"], 0.0)
    lhip, rhip = (hip[0] - 2, 0.0), (hip[0] + 2, 0.0)
    lknee = step(lhip, p["lth_a"], 6)
    lfoot = step(lknee, p["lsh_a"], 6)
    rknee = step(rhip, p["rth_a"], 6)
    rfoot = step(rknee, p["rsh_a"], 6)
    feet = {"l": lfoot[1], "r": rfoot[1], "both": max(lfoot[1], rfoot[1])}[p["plant"]]
    dy = 34 - feet

    def m(pt):
        return (pt[0], pt[1] + dy)
    hip, lhip, rhip, lknee, lfoot, rknee, rfoot = map(m, (hip, lhip, rhip, lknee, lfoot, rknee, rfoot))
    neck = (hip[0] + p["crouch"] * -0.5, hip[1] - 11 + p["crouch"])
    head = (neck[0], neck[1] - 5)
    hands = (neck[0] + p["hand_dx"], neck[1] + 3 + p["hand_dy"])
    tip = step(hands, p["bat_a"], 13)
    for hp, kn, ft in ((rhip, rknee, rfoot), (lhip, lknee, lfoot)):
        limb(d, hp, kn, 3, WHITE)
        limb(d, kn, ft, 3, WHITE)
        d.point([ft], fill=dark)
    if p["smear"]:
        start = step(hands, p["bat_a"] - 40, 12)
        d.polygon([hands, start, step(hands, p["bat_a"] - 20, 14), tip], fill=SMEAR)
    d.polygon([(neck[0] - 5, neck[1] + 1), (neck[0] + 5, neck[1] + 1), (hip[0] + 4, hip[1]), (hip[0] - 4, hip[1])], fill=WHITE)
    d.line([(hip[0] - 4, hip[1] - 1), (hip[0] + 4, hip[1] - 1)], fill=dark, width=2)
    d.ellipse([head[0] - 4, head[1] - 4, head[0] + 4, head[1] + 4], fill=SKIN)
    d.pieslice([head[0] - 5, head[1] - 5, head[0] + 5, head[1] + 5], 180, 360, fill=dark)    # helmet
    d.rectangle([head[0] - 6, head[1] - 2, head[0] - 3, head[1]], fill=dark)               # brim toward pitcher
    d.point([(head[0] - 2, head[1]), (head[0] + 1, head[1])], fill=OUTLINE)
    behind = 90 < p["bat_a"] % 360 < 270
    if not behind:
        limb(d, hands, tip, 2, BAT)
    limb(d, (neck[0] + 4, neck[1] + 2), hands, 2, WHITE)
    limb(d, (neck[0] - 4, neck[1] + 2), hands, 2, WHITE)
    d.point([hands], fill=SKIN)
    if behind:
        limb(d, hands, tip, 2, BAT)
    return outline(im)


def small_frames(team, runner):
    """Tiny figures for the quarter-view field, 10x14: idle then a 4-frame run."""
    cap, dark = TEAMS[team]
    frames = []
    legs = [None, (-2, 1), (0, 0), (2, -1), (0, 0)]
    for i, lg in enumerate(legs):
        im = Image.new("RGBA", (10, 14), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        bob = 1 if lg and lg[0] == 0 else 0
        d.rectangle([3, 5 - bob, 6, 10 - bob], fill=WHITE)
        if lg is None:
            d.rectangle([3, 11, 6, 12] if not runner else [3, 11, 4, 12], fill=WHITE)
        else:
            d.line([(4, 10 - bob), (4 + lg[0], 12)], fill=WHITE)
            d.line([(5, 10 - bob), (5 + lg[1], 12)], fill=WHITE)
        d.ellipse([3, 1 - bob, 6, 4 - bob], fill=SKIN)
        d.rectangle([3, 1 - bob, 6, 2 - bob], fill=dark if runner else cap)
        frames.append(outline(im))
    return frames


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


def strip(frames):
    w, h = frames[0].size
    sheet = Image.new("RGBA", (w * len(frames), h), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.paste(f, (i * w, 0))
    return sheet


def save_both_hands(frames, name):
    """Save the right-handed strip and its mirror (frame order kept)."""
    strip(frames).save(OUT / name.format(hand="R"))
    strip([f.transpose(Image.FLIP_LEFT_RIGHT) for f in frames]).save(OUT / name.format(hand="L"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    n = 0
    bat_poses = tween(BAT_KEYS, BATTER_FRAMES)
    for team in TEAMS:
        for slot in SLOTS:
            frames = [draw_pitcher(team, p, i, slot) for i, p in enumerate(pitch_poses(slot))]
            save_both_hands(frames, f"pitcher_{slot}_{{hand}}_{team}.png")
            n += 2
        save_both_hands([draw_batter(team, p) for p in bat_poses], f"batter_{{hand}}_{team}.png")
        catcher(team).save(OUT / f"catcher_{team}.png")
        strip(small_frames(team, False)).save(OUT / f"fielder_{team}.png")
        strip(small_frames(team, True)).save(OUT / f"runner_{team}.png")
        n += 5
    umpire().save(OUT / "umpire.png")
    print("wrote", n + 1, "sprites to", OUT)


if __name__ == "__main__":
    main()
