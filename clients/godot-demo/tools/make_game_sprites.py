"""Draw placeholder pixel sprites for the in-game screen into art/pixel/game/.

Bodies are about 4.5 heads tall. Players are drawn from a small 2D skeleton
(joint angles) so an action can have many in-between frames. Each animated
sprite is a horizontal strip of equal frames:
    pitcher_<slot>_<hand>_<team>.png   15 frames, 72x88 each, seen from behind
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
CAM_YAW = math.radians(18)    # broadcast camera sits a little off center: the plate side drifts left
PITCHER_W, PITCHER_H, GROUND, RUBBER_X = 80, 92, 88, 48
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
            lfoot=(0, 0, 50), rfoot=(1, 1, 0), lknee=(0.6, 0, 1), rknee=(0.5, -0.2, 1),
            lhand=(-1, -1, 12), rhand=(5, 7, -6), lelb=(0, 0, 1), relb=(1, -0.2, -1)),
    9: dict(pelvis=(0, 23, 27), yh=55, ys=30, lean=(0, -1, 4),
            lfoot=(0, 0, 50), rfoot=(2, 2, 6), lknee=(0.3, 0, 1), rknee=(0.4, -0.3, 1),
            lhand=(-3, -3, 8), rhand=(5, 9, -9), lelb=(-1, -1, 0.5), relb=(1, 0, -0.5)),
    10: dict(pelvis=(0, 22, 31), yh=80, ys=88, lean=(0, -2, 8),
             lfoot=(0, 0, 50), rfoot=(3, 4, 10), lknee=(0, 0, 1), rknee=(0.3, -0.5, 1),
             lhand=(-5, -6, 4), rhand=(2, 10, 9), lelb=(-1, -1, 0), relb=(1, 0, -0.3)),
    11: dict(pelvis=(0, 20, 34), yh=92, ys=104, lean=(-1, -6, 15),
             lfoot=(0, 0, 50), rfoot=(4, 8, 14), lknee=(-0.1, 0, 1), rknee=(0.3, -0.8, 0.6),
             lhand=(-6, -8, 3), rhand=(-3, -6, 14), lelb=(-1, -1, -0.2), relb=(0.5, -0.5, 1)),
    12: dict(pelvis=(-1, 19, 37), yh=100, ys=118, lean=(-2, -9, 17),
             lfoot=(0, 0, 50), rfoot=(4, 13, 20), lknee=(-0.2, 0, 1), rknee=(0.2, -1, 0.3),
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


def release_points():
    """Hand at release and front foot at landing, in sprite pixels (for game_screen.gd)."""
    out = {}
    for slot in SLOTS:
        s = skeleton(pitch_poses(slot)[RELEASE_FRAME])
        out[slot] = tuple(round(v) for v in project(s["rhand"])[0])
    s = skeleton(pitch_poses("three_quarter")[STRIDE_FRAME])
    out["stride_foot"] = tuple(round(v) for v in project(s["lfoot"])[0])
    return out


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
            poses = pitch_poses(slot)
            hands = [skeleton(q)["rhand"] for q in poses]
            frames = [draw_pitcher(team, p, i, hands[i - 2:i] if i in SMEAR_FRAMES else ())
                      for i, p in enumerate(poses)]
            save_both_hands(frames, f"pitcher_{slot}_{{hand}}_{team}.png")
            n += 2
        save_both_hands([draw_batter(team, p) for p in bat_poses], f"batter_{{hand}}_{team}.png")
        catcher(team).save(OUT / f"catcher_{team}.png")
        strip(small_frames(team, False)).save(OUT / f"fielder_{team}.png")
        strip(small_frames(team, True)).save(OUT / f"runner_{team}.png")
        n += 5
    umpire().save(OUT / "umpire.png")
    print("wrote", n + 1, "sprites to", OUT)
    print("game_screen.gd RELEASE_HAND / stride foot:", release_points())


if __name__ == "__main__":
    main()
