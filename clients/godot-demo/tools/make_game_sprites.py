"""Draw the placeholder pixel sprites for the in-game screen as Aseprite files
in art-src/pixel/game/ (the source the game art is exported from).

Bodies are about 4.5 heads tall. Players are drawn from a small 2D skeleton
(joint angles) so an action can have many in-between frames. Each animated
sprite is a horizontal strip of equal frames:
    pitcher_<slot>_<hand>_<team>.png   15 frames, 72x88 each, seen from behind
                                       (center-field broadcast camera)
                                       slot = over/three_quarter/side/under
    batter_<hand>_<team>.png           14 frames, 44x40 each: stance 0-1,
                                       load 2-4, swing 5-13 (contact = 8)
    fielder_<team>.png, runner_<team>.png   5 frames, 10x14: idle, run 1-4
    catcher_<team>.png, umpire.png     single frame
team = home colours of the user's school ("us") or the opponent ("them").
Only the right-handed "us" version is drawn; tools/export_art.py mirrors it
for left-handers and recolours it for the opponent.

The pitcher is drawn at its on-screen size (no scaling in Godot), so every
sprite shares one pixel grid.

Run from clients/godot-demo:  python tools/make_game_sprites.py [--force]
An existing .aseprite file is kept unless --force (it may hold hand edits).
"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

import ase

SRC = Path(__file__).resolve().parents[1] / "art-src" / "pixel" / "game"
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
SMEAR_FRAMES = (10, 11)  # arm whips through: smear over the last two hand positions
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


# ------------------------------------------------------------------ pitcher
# A small 3D skeleton seen from the center-field camera, behind and a little
# above the mound. World axes (pixels): x = screen right (third-base side),
# y = up, z = toward home plate. A right-hander sets up side-on, chest toward
# third base, glove shoulder toward the plate, and turns to face the plate as
# he throws: leg lift -> stride toward the plate (up the screen) -> hips open
# before the shoulders -> release -> arm finishes across the body while the
# back leg comes off the rubber -> fielding position.
# Hands and feet are targets (two-bone IK keeps limb lengths); `yh`/`ys` are
# the facing of hips and shoulders in degrees (0 = third base, 90 = home).
CAM_ELEV = math.radians(24)
CAM_YAW = 0.0    # camera straight behind the mound, so a stride at the plate goes straight up the screen
PITCHER_W, PITCHER_H, GROUND, RUBBER_X = 80, 92, 88, 38
THIGH = SHIN = 17
UPPER = FORE = 12
SPINE = 21

PITCH_KEYS = {   # frame: pose (vectors are (x, y, z))
    0: dict(pelvis=(0, 33, 0), yh=8, ys=4, lean=(0, 0, 0),
            lfoot=(1, 0, 9), rfoot=(-1, 0, -3), lknee=(1, 0, 0.3), rknee=(1, 0, -0.3),
            lhand=(5, -9, 3), rhand=(5, -9, -3), lelb=(0.3, -1, 0.5), relb=(0.3, -1, -0.5)),
    2: dict(pelvis=(0, 34, 0), yh=4, ys=0, lean=(0, 0, 0),
            lfoot=(2, 3, 6), rfoot=(-1, 0, -3), lknee=(1, 0.3, 0.2), rknee=(1, 0, -0.3),
            lhand=(6, -4, 2), rhand=(6, -4, -2), lelb=(0.2, -1, 0.6), relb=(0.2, -1, -0.6)),
    4: dict(pelvis=(-1, 35, -1), yh=-14, ys=-18, lean=(-1, 0, -1),
            lfoot=(4, 16, 2), rfoot=(-1, 0, -3), lknee=(1, 1, 0), rknee=(1, 0, -0.3),
            lhand=(6, -3, 2), rhand=(6, -3, -2), lelb=(0, -1, 0.7), relb=(0, -1, -0.7)),
    5: dict(pelvis=(-1, 35, 0), yh=-16, ys=-20, lean=(-1, 0, -1),
            lfoot=(5, 19, 3), rfoot=(-1, 0, -3), lknee=(1, 1, 0), rknee=(1, 0, -0.3),
            lhand=(6, -3, 2), rhand=(6, -3, -2), lelb=(0, -1, 0.7), relb=(0, -1, -0.7)),
    6: dict(pelvis=(0, 31, 10), yh=-8, ys=-14, lean=(-1, 0, 0),
            lfoot=(2, 9, 32), rfoot=(0, 0, -2), lknee=(1, 0.5, 0.5), rknee=(1, 0, 0),
            lhand=(0, 1, 12), rhand=(3, -10, -7), lelb=(0, -0.3, 1), relb=(1, -0.5, -1)),
    8: dict(pelvis=(0, 24, 22), yh=20, ys=-10, lean=(0, 0, 1),
            lfoot=(2, 0, 50), rfoot=(1, 1, 0), lknee=(0.6, 0, 1), rknee=(0.5, -0.2, 1),
            lhand=(-1, -1, 12), rhand=(5, 7, -6), lelb=(0, 0, 1), relb=(1, -0.2, -1)),
    9: dict(pelvis=(0, 23, 27), yh=55, ys=30, lean=(0, -1, 4),
            lfoot=(2, 0, 50), rfoot=(2, 2, 6), lknee=(0.3, 0, 1), rknee=(0.4, -0.3, 1),
            lhand=(-3, -3, 8), rhand=(5, 9, -9), lelb=(-1, -1, 0.5), relb=(1, 0, -0.5)),
    10: dict(pelvis=(0, 22, 31), yh=80, ys=88, lean=(0, -2, 8),
             lfoot=(2, 0, 50), rfoot=(3, 4, 10), lknee=(0, 0, 1), rknee=(0.3, -0.5, 1),
             lhand=(-5, -6, 4), rhand=(2, 10, 9), lelb=(-1, -1, 0), relb=(1, 0, -0.3)),
    11: dict(pelvis=(0, 20, 34), yh=92, ys=104, lean=(-1, -6, 15),
             lfoot=(2, 0, 50), rfoot=(4, 8, 14), lknee=(-0.1, 0, 1), rknee=(0.3, -0.8, 0.6),
             lhand=(-6, -8, 3), rhand=(-3, -6, 14), lelb=(-1, -1, -0.2), relb=(0.5, -0.5, 1)),
    12: dict(pelvis=(-1, 19, 37), yh=100, ys=118, lean=(-2, -9, 17),
             lfoot=(2, 0, 50), rfoot=(4, 13, 20), lknee=(-0.2, 0, 1), rknee=(0.2, -1, 0.3),
             lhand=(-6, -9, 2), rhand=(-12, -16, 10), lelb=(-1, -1, -0.3), relb=(0, -1, 1)),
    14: dict(pelvis=(0, 27, 42), yh=90, ys=92, lean=(0, -1, 4),
             lfoot=(-5, 0, 50), rfoot=(6, 0, 46), lknee=(-0.5, 0, 1), rknee=(0.5, 0, 1),
             lhand=(-3, -4, 6), rhand=(3, -4, 6), lelb=(-1, -1, 0), relb=(1, -1, 0)),
}
# Throwing hand (from the right shoulder) and trunk tilt at release, per arm slot.
# tilt = lean of the head toward the glove side (+) or the throwing side (-).
SLOTS = {
    "over": dict(rhand=(1, 11, 9), tilt=7, drop=0),
    "three_quarter": dict(rhand=(7, 8, 9), tilt=2, drop=0),
    "side": dict(rhand=(12, 1, 8), tilt=-5, drop=3),
    "under": dict(rhand=(9, -9, 9), tilt=-11, drop=6),
}


def _v(*a):
    return tuple(float(x) for x in a)


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    n = math.sqrt(dot(a, a)) or 1.0
    return mul(a, 1 / n)


def ik(root, target, l1, l2, hint):
    """Two-bone IK: middle joint between root and target, bent toward hint."""
    d_vec = sub(target, root)
    d = min(math.sqrt(dot(d_vec, d_vec)), l1 + l2 - 0.01) or 0.01
    u = norm(d_vec)
    target = add(root, mul(u, d))
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    pole = sub(hint, mul(u, dot(hint, u)))
    pole = norm(pole) if dot(pole, pole) > 1e-6 else norm((0, 1, 0))
    return add(add(root, mul(u, a)), mul(pole, h)), target


def facing(deg):
    r = math.radians(deg)
    return (math.cos(r), 0.0, math.sin(r))


def left_of(deg):
    r = math.radians(deg)
    return (-math.sin(r), 0.0, math.cos(r))


def tween_vec(keys, n):
    frames = sorted(keys)
    out = []
    for f in range(n):
        k0 = max(k for k in frames if k <= f)
        later = [k for k in frames if k > f]
        if not later:
            out.append(keys[k0])
            continue
        k1 = later[0]
        t = (f - k0) / (k1 - k0)
        t = t * t * (3 - 2 * t)
        a, b = keys[k0], keys[k1]
        out.append({k: (a[k] + (b[k] - a[k]) * t) if isinstance(a[k], (int, float))
                    else tuple(x + (y - x) * t for x, y in zip(a[k], b[k])) for k in a})
    return out


def pitch_poses(slot):
    keys = {f: dict(p) for f, p in PITCH_KEYS.items()}
    s = SLOTS[slot]
    rel = keys[10]
    rel["rhand"] = s["rhand"]
    rel["lean"] = (rel["lean"][0] - s["tilt"], rel["lean"][1] - abs(s["tilt"]) * 0.3, rel["lean"][2])
    rel["pelvis"] = add(rel["pelvis"], (0, -s["drop"], 0))
    keys[9]["pelvis"] = add(keys[9]["pelvis"], (0, -s["drop"] * 0.6, 0))
    if slot in ("side", "under"):          # arm lays back lower and wider for low slots
        keys[9]["rhand"] = (9, 2 if slot == "side" else -5, -7)
        keys[9]["lean"] = add(keys[9]["lean"], (-s["tilt"] * 0.5, 0, 0))
    return tween_vec(keys, PITCH_FRAMES)


def project(p):
    """World point -> sprite pixel (x, y) and depth (bigger = farther)."""
    x, y, z = p
    sx = RUBBER_X + x * math.cos(CAM_YAW) - z * math.sin(CAM_YAW)
    depth = x * math.sin(CAM_YAW) + z * math.cos(CAM_YAW)
    sy = GROUND - (y * math.cos(CAM_ELEV) + depth * math.sin(CAM_ELEV))
    return (sx, sy), depth


def skeleton(p):
    pelvis = _v(*p["pelvis"])
    fh, lh = facing(p["yh"]), left_of(p["yh"])
    fs, ls = facing(p["ys"]), left_of(p["ys"])
    lhip, rhip = add(pelvis, mul(lh, 5)), add(pelvis, mul(lh, -5))
    chest = add(add(pelvis, (0, SPINE, 0)), p["lean"])
    lsh, rsh = add(chest, mul(ls, 8)), add(chest, mul(ls, -8))
    head = add(chest, add((0, 9, 0), mul(p["lean"], 0.4)))
    lknee, lfoot = ik(lhip, _v(*p["lfoot"]), THIGH, SHIN, _v(*p["lknee"]))
    rknee, rfoot = ik(rhip, _v(*p["rfoot"]), THIGH, SHIN, _v(*p["rknee"]))
    lelb, lhand = ik(lsh, add(lsh, p["lhand"]), UPPER, FORE, _v(*p["lelb"]))
    relb, rhand = ik(rsh, add(rsh, p["rhand"]), UPPER, FORE, _v(*p["relb"]))
    return dict(pelvis=pelvis, chest=chest, head=head, fs=fs, lhip=lhip, rhip=rhip, lsh=lsh, rsh=rsh,
                lknee=lknee, lfoot=lfoot, rknee=rknee, rfoot=rfoot, lelb=lelb, lhand=lhand, relb=relb, rhand=rhand)


def draw_pitcher(team, p, frame, trail=()):
    """trail: throwing-hand points of the previous frames, for the arm smear."""
    cap, dark = TEAMS[team]
    im = Image.new("RGBA", (PITCHER_W, PITCHER_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = skeleton(p)
    P = {k: project(v)[0] for k, v in s.items() if k != "fs"}
    Z = {k: project(v)[1] for k, v in s.items() if k != "fs"}
    fs = s["fs"]
    parts = []   # (depth, draw function); far parts drawn first

    def leg(side, col):
        hip, kn, ft = P[side + "hip"], P[side + "knee"], P[side + "foot"]

        def f():
            limb(d, hip, kn, 7, col)
            limb(d, kn, ft, 6, col)
            limb(d, ((kn[0] + 2 * ft[0]) / 3, (kn[1] + 2 * ft[1]) / 3), ft, 6, dark)   # sock
            d.rectangle([ft[0] - 3, ft[1] - 1, ft[0] + 3, ft[1] + 1], fill=OUTLINE)   # spikes
        parts.append(((Z[side + "hip"] + Z[side + "knee"] + Z[side + "foot"]) / 3, f))

    def arm(side, col):
        sh, el, hd = P[side + "sh"], P[side + "elb"], P[side + "hand"]

        def f():
            limb(d, sh, el, 5, col)
            limb(d, el, hd, 4, col)
            if side == "l":
                d.ellipse([hd[0] - 3.5, hd[1] - 3, hd[0] + 3.5, hd[1] + 3], fill=GLOVE)
            else:
                d.rectangle([hd[0] - 1.5, hd[1] - 1.5, hd[0] + 1.5, hd[1] + 1.5], fill=SKIN)
                if frame < RELEASE_FRAME:
                    d.point([hd], fill=WHITE)
        parts.append(((Z[side + "sh"] + Z[side + "elb"] + Z[side + "hand"]) / 3, f))

    # the far leg/arm of each pair is shaded so the two read apart
    lfar = Z["lhip"] > Z["rhip"]
    leg("l", SHADE if lfar else WHITE)
    leg("r", WHITE if lfar else SHADE)
    afar = Z["lsh"] > Z["rsh"]
    arm("l", SHADE if afar else WHITE)
    arm("r", WHITE if afar else SHADE)

    def torso():
        lsh, rsh, lhip, rhip = P["lsh"], P["rsh"], P["lhip"], P["rhip"]
        # widen the outline a little so a side-on body still has volume
        cx = (lsh[0] + rsh[0] + lhip[0] + rhip[0]) / 4
        def wid(pt, k):
            return (cx + (pt[0] - cx) * k + (3 if pt[0] >= cx else -3), pt[1])
        quad = [wid(lsh, 1), wid(rsh, 1), wid(rhip, 1), wid(lhip, 1)]
        top = ((lsh[0] + rsh[0]) / 2, (lsh[1] + rsh[1]) / 2)
        bot = ((lhip[0] + rhip[0]) / 2, (lhip[1] + rhip[1]) / 2)
        d.line([top, bot], fill=WHITE, width=12)          # chest depth when side-on
        d.polygon(quad, fill=WHITE)
        belt = [(lhip[0], lhip[1] - 2), (rhip[0], rhip[1] - 2)]
        d.line([wid(belt[0], 1), wid(belt[1], 1)], fill=dark, width=3)
        back = fs[2]           # >0: chest faces away, the back (and number) faces the camera
        if back > 0.35:
            mid = ((lsh[0] + rsh[0] + lhip[0] + rhip[0]) / 4, (lsh[1] + rsh[1]) / 2 * 0.45 + (lhip[1] + rhip[1]) / 2 * 0.55)
            w = 3 * back
            d.rectangle([mid[0] - w, mid[1] - 4, mid[0] + w, mid[1] + 4], fill=cap)
            if w >= 2:
                d.rectangle([mid[0] - w + 2, mid[1] - 2, mid[0] + w - 2, mid[1] + 2], fill=WHITE)
    parts.append(((Z["lsh"] + Z["rsh"] + Z["lhip"] + Z["rhip"]) / 4, torso))

    def head():
        h = P["head"]
        d.ellipse([h[0] - 7, h[1] - 8, h[0] + 7, h[1] + 7], fill=SKIN)
        # hair on the back of the head, away from where he looks (home plate, up the screen)
        d.rectangle([h[0] - 5, h[1] - 1, h[0] + 5, h[1] + 5], fill=HAIR)
        d.pieslice([h[0] - 8, h[1] - 9, h[0] + 8, h[1] + 7], 180, 360, fill=cap)
        d.rectangle([h[0] - 8, h[1] - 2, h[0] + 8, h[1]], fill=cap)
        side = 1 if fs[0] >= 0 else -1          # brim sticks out toward the side he faces
        if abs(fs[0]) > 0.3:
            x0, x1 = sorted((h[0] + side * 6, h[0] + side * 10))
            d.rectangle([x0, h[1] - 2, x1, h[1]], fill=cap)
    parts.append((Z["head"] - 0.5, head))

    if trail:   # arm smear: a pale fan from the shoulder through the hand's recent path
        def smear():
            d.polygon([P["rsh"]] + [project(t)[0] for t in trail] + [P["rhand"]], fill=SMEAR)
        parts.append((Z["rsh"] + 0.1, smear))
    for _, f in sorted(parts, key=lambda t: -t[0]):
        f()
    return outline(im)


# ------------------------------------------------------------------ batter
# Same skeleton, smaller, seen from the same camera. A right-handed batter
# stands on the third-base side of the plate (screen right), side-on: chest
# toward the plate (screen left), front shoulder toward the pitcher and the
# camera, feet one behind the other along the pitch line. z grows toward the
# catcher here, so the back foot sits higher on screen than the front foot.
BATTER_W, BATTER_H, BAT_GROUND, BAT_X, BAT_K = 44, 40, 37, 22, 0.42
BAT_LEN = 30
BAT_KEYS = {
    0: dict(pelvis=(3, 30, 0), yh=185, ys=190, lean=(-1, 0, 1), lfoot=(-1, 0, -11), rfoot=(2, 0, 11),
            lknee=(-1, 0, -0.3), rknee=(-1, 0, 0.3), hands=(3, -1, 9), bat=(0.2, 0.85, 0.45)),
    1: dict(pelvis=(3, 30, 0), yh=185, ys=190, lean=(-1, 0, 1), lfoot=(-1, 0, -11), rfoot=(2, 0, 11),
            lknee=(-1, 0, -0.3), rknee=(-1, 0, 0.3), hands=(3, 0, 9), bat=(0.05, 0.9, 0.4)),
    3: dict(pelvis=(4, 31, 2), yh=188, ys=200, lean=(0, 0, 2), lfoot=(0, 5, -8), rfoot=(1, 0, 11),
            lknee=(-1, 0.3, -0.3), rknee=(-1, 0, 0.3), hands=(4, 0, 12), bat=(0.3, 0.7, 0.65)),
    4: dict(pelvis=(4, 31, 2), yh=188, ys=202, lean=(0, 0, 2), lfoot=(0, 5, -8), rfoot=(1, 0, 11),
            lknee=(-1, 0.3, -0.3), rknee=(-1, 0, 0.3), hands=(4, 0, 13), bat=(0.3, 0.65, 0.7)),
    5: dict(pelvis=(2, 28, -2), yh=192, ys=198, lean=(-1, 0, 1), lfoot=(0, 0, -17), rfoot=(1, 0, 11),
            lknee=(-1, 0, -0.5), rknee=(-1, 0, 0.3), hands=(3, -1, 11), bat=(0.25, 0.6, 0.75)),
    6: dict(pelvis=(1, 27, -3), yh=228, ys=212, lean=(-1, 0, 0), lfoot=(0, 0, -17), rfoot=(1, 0, 11),
            lknee=(-1, 0, -0.5), rknee=(-1, 0, 0), hands=(0, -3, 7), bat=(0.6, 0.3, 0.75)),
    7: dict(pelvis=(0, 27, -3), yh=252, ys=238, lean=(-2, 0, -1), lfoot=(0, 0, -17), rfoot=(1, 1, 10),
            lknee=(-1, 0, -0.5), rknee=(-1, -0.3, -0.3), hands=(-4, -6, 2), bat=(0.4, 0.05, 0.9)),
    8: dict(pelvis=(-1, 27, -3), yh=266, ys=264, lean=(-2, 0, -2), lfoot=(0, 0, -17), rfoot=(0, 2, 9),
            lknee=(-1, 0, -0.5), rknee=(-0.5, -0.5, -0.5), hands=(-8, -7, -2), bat=(-0.9, 0.05, -0.4)),
    10: dict(pelvis=(-1, 27, -3), yh=275, ys=292, lean=(-2, 0, -3), lfoot=(0, 0, -17), rfoot=(0, 3, 8),
             lknee=(-1, 0, -0.5), rknee=(-0.3, -0.5, -0.8), hands=(-8, -3, -8), bat=(-0.3, 0.15, -0.95)),
    13: dict(pelvis=(-1, 28, -3), yh=275, ys=312, lean=(-1, 0, -2), lfoot=(0, 0, -17), rfoot=(0, 3, 8),
             lknee=(-1, 0, -0.5), rknee=(-0.3, -0.5, -0.8), hands=(-2, 3, -6), bat=(0.6, 0.5, 0.6)),
}


def batter_skeleton(p):
    pelvis = _v(*p["pelvis"])
    lh, ls = left_of(p["yh"]), left_of(p["ys"])
    lhip, rhip = add(pelvis, mul(lh, 5)), add(pelvis, mul(lh, -5))
    chest = add(add(pelvis, (0, SPINE, 0)), p["lean"])
    lsh, rsh = add(chest, mul(ls, 8)), add(chest, mul(ls, -8))
    head = add(chest, (0, 9, 0))
    hands = add(chest, p["hands"])
    lknee, lfoot = ik(lhip, _v(*p["lfoot"]), THIGH, SHIN, _v(*p["lknee"]))
    rknee, rfoot = ik(rhip, _v(*p["rfoot"]), THIGH, SHIN, _v(*p["rknee"]))
    lelb, lhand = ik(lsh, hands, UPPER, FORE, (0, -1, 0))
    relb, rhand = ik(rsh, add(hands, (0, 2, 0)), UPPER, FORE, (0, -1, 0.3))
    tip = add(hands, mul(norm(_v(*p["bat"])), BAT_LEN))
    return dict(chest=chest, head=head, fs=facing(p["ys"]), lhip=lhip, rhip=rhip, lsh=lsh, rsh=rsh,
                lknee=lknee, lfoot=lfoot, rknee=rknee, rfoot=rfoot, lelb=lelb, lhand=lhand,
                relb=relb, rhand=rhand, hands=hands, tip=tip)


def project_batter(p):
    x, y, z = p
    e = math.radians(28)
    return (BAT_X + x * BAT_K, BAT_GROUND - (y * math.cos(e) + z * math.sin(e)) * BAT_K), z


def draw_batter(team, p, frame, prev_tips=()):
    cap, dark = TEAMS[team]
    im = Image.new("RGBA", (BATTER_W, BATTER_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = batter_skeleton(p)
    P = {k: project_batter(v)[0] for k, v in s.items() if k != "fs"}
    Z = {k: project_batter(v)[1] for k, v in s.items() if k != "fs"}
    parts = []

    def leg(side):
        def f():
            limb(d, P[side + "hip"], P[side + "knee"], 3, WHITE)
            limb(d, P[side + "knee"], P[side + "foot"], 3, WHITE)
            d.point([P[side + "foot"]], fill=dark)
        parts.append(((Z[side + "hip"] + Z[side + "foot"]) / 2, f))

    def arm(side):
        def f():
            limb(d, P[side + "sh"], P[side + "elb"], 2, WHITE)
            limb(d, P[side + "elb"], P[side + "hand"], 2, WHITE)
        parts.append(((Z[side + "sh"] + Z[side + "hand"]) / 2, f))

    def torso():
        top = ((P["lsh"][0] + P["rsh"][0]) / 2, (P["lsh"][1] + P["rsh"][1]) / 2)
        bot = ((P["lhip"][0] + P["rhip"][0]) / 2, (P["lhip"][1] + P["rhip"][1]) / 2)
        d.line([top, bot], fill=WHITE, width=5)
        d.polygon([P["lsh"], P["rsh"], P["rhip"], P["lhip"]], fill=WHITE)
        d.line([P["lhip"], P["rhip"]], fill=dark, width=1)

    def head():
        h = P["head"]
        d.ellipse([h[0] - 4, h[1] - 4, h[0] + 4, h[1] + 4], fill=SKIN)
        d.pieslice([h[0] - 5, h[1] - 5, h[0] + 5, h[1] + 4], 180, 360, fill=dark)    # helmet
        side = 1 if s["fs"][0] >= 0 else -1
        x0, x1 = sorted((h[0] + side * 3, h[0] + side * 6))
        d.rectangle([x0, h[1] - 1, x1, h[1]], fill=dark)                              # brim
        d.point([(h[0] + side * 2, h[1] + 1)], fill=OUTLINE)                           # eye

    def bat():
        if prev_tips:
            d.polygon([P["hands"]] + [project_batter(t)[0] for t in prev_tips] + [P["tip"]], fill=SMEAR)
        limb(d, P["hands"], P["tip"], 2, BAT)
        d.point([P["hands"]], fill=SKIN)

    leg("l")
    leg("r")
    arm("l")
    arm("r")
    parts.append(((Z["lsh"] + Z["rsh"] + Z["lhip"] + Z["rhip"]) / 4, torso))
    parts.append((Z["head"] - 0.5, head))
    parts.append(((Z["hands"] + Z["tip"]) / 2, bat))
    for _, f in sorted(parts, key=lambda t: -t[0]):
        f()
    return outline(im)


def batter_frames(team):
    poses = tween_vec(BAT_KEYS, BATTER_FRAMES)
    tips = [batter_skeleton(q)["tip"] for q in poses]
    return [draw_batter(team, p, i, tips[i - 2:i] if i in (CONTACT_FRAME, CONTACT_FRAME + 1) else ())
            for i, p in enumerate(poses)]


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


# ms per frame, saved as Aseprite frame durations. The pitcher's are the pose-to-pose
# timing of the delivery: hold the set and the top of the leg lift, then whip
# through stride -> release in a few quick frames (as in pixel baseball games
# like 야구9단). The batter's stance/load frames are paced by the pitcher in
# game_screen.gd; only the follow-through (after contact) uses its durations.
PITCH_MS = [300, 50, 50, 60, 80, 200, 40, 40, 50, 30, 70, 50, 80, 80, 120]
BATTER_MS = [333, 333, 100, 100, 100, 50, 50, 50, 80, 50, 50, 50, 50, 50]
SMALL_MS = [200, 83, 83, 83, 83]


def sprite(frames, ms, tags=(), points=()):
    """One-layer Aseprite sprite. points: (name, frame, (x, y)) as 1x1 slices."""
    w, h = frames[0].size
    return ase.Sprite(w, h, [ase.Layer("body")], [{0: ase.Cel(0, 0, f)} for f in frames], list(ms),
                      list(tags), [(name, [(f, x, y, 1, 1)]) for name, f, (x, y) in points])


def main():
    force = "--force" in sys.argv
    SRC.mkdir(parents=True, exist_ok=True)
    team = "us"      # tools/export_art.py makes the opponent colours and the left-handers
    out = {}
    for slot in SLOTS:
        poses = pitch_poses(slot)
        hands = [skeleton(q)["rhand"] for q in poses]
        frames = [draw_pitcher(team, p, i, hands[i - 2:i] if i in SMEAR_FRAMES else ())
                  for i, p in enumerate(poses)]
        hand = project(skeleton(poses[RELEASE_FRAME])["rhand"])[0]
        foot = project(skeleton(poses[STRIDE_FRAME])["lfoot"])[0]
        out[f"pitcher_{slot}"] = sprite(
            frames, PITCH_MS, [("stride", STRIDE_FRAME, STRIDE_FRAME), ("release", RELEASE_FRAME, RELEASE_FRAME)],
            [("hand", RELEASE_FRAME, tuple(round(v) for v in hand)),
             ("stride_foot", STRIDE_FRAME, tuple(round(v) for v in foot))])
    out["batter"] = sprite(batter_frames(team), BATTER_MS, [("stance", 0, 1), ("load", 2, 4), ("swing", 5, 13),
                                                            ("contact", CONTACT_FRAME, CONTACT_FRAME)])
    out["catcher"] = sprite([catcher(team)], [100])
    out["fielder"] = sprite(small_frames(team, False), SMALL_MS, [("idle", 0, 0), ("run", 1, 4)])
    out["runner"] = sprite(small_frames(team, True), SMALL_MS, [("idle", 0, 0), ("run", 1, 4)])
    out["umpire"] = sprite([umpire()], [100])
    for name, spr in out.items():
        path = SRC / f"{name}.aseprite"
        if path.exists() and not force:
            print("kept", path.name, "(already exists; --force overwrites hand edits)")
            continue
        ase.write(path, spr)
        print("wrote", path.name)


if __name__ == "__main__":
    main()
