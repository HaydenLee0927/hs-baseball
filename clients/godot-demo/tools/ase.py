"""Read and write Aseprite files (.aseprite / .ase) without Aseprite itself.

Format: https://github.com/aseprite/aseprite/blob/main/docs/ase-file-specs.md

Writing covers what our generators need: RGBA, image layers and groups,
frame durations, tags and slices. Reading also handles what Aseprite saves
after you edit a file: indexed/grayscale colour modes, linked cels, layer
and cel opacity, hidden layers and groups, cel z-index. Blend modes other
than Normal and tilemap layers are not supported (an error says so).
"""
import struct
import zlib
from dataclasses import dataclass, field

from PIL import Image

MAGIC, FRAME_MAGIC = 0xA5E0, 0xF1FA
LAYER, CEL, CEL_EXTRA, PROFILE, TAGS, PALETTE, OLD_PALETTE, USER_DATA, SLICE = (
    0x2004, 0x2005, 0x2006, 0x2007, 0x2018, 0x2019, 0x0004, 0x2020, 0x2022)
VISIBLE, EDITABLE = 1, 2


@dataclass
class Layer:
    name: str
    group: bool = False
    level: int = 0             # child level: 1 = inside the group above it
    visible: bool = True
    opacity: int = 255
    blend: int = 0


@dataclass
class Cel:
    x: int
    y: int
    image: Image.Image         # RGBA, cel-sized
    opacity: int = 255
    z: int = 0


@dataclass
class Sprite:
    width: int
    height: int
    layers: list = field(default_factory=list)          # [Layer]
    frames: list = field(default_factory=list)          # [{layer index: Cel}]
    durations: list = field(default_factory=list)       # ms per frame
    tags: list = field(default_factory=list)            # [(name, from, to)]
    slices: list = field(default_factory=list)          # [(name, [(frame, x, y, w, h)])]


# ------------------------------------------------------------------ write
def _string(s):
    b = s.encode("utf-8")
    return struct.pack("<H", len(b)) + b


def _chunk(kind, data):
    return struct.pack("<IH", len(data) + 6, kind) + data


def write(path, sprite):
    """Save `sprite`. Cels may be full-canvas images: they are cropped to their content."""
    colors = []
    for cels in sprite.frames:
        for c in cels.values():
            for col in c.image.getcolors(1 << 24) or ():
                if col[1][3] and col[1] not in colors:
                    colors.append(col[1])
    colors = [(0, 0, 0, 0)] + colors[:255]
    frames = []
    for i, cels in enumerate(sprite.frames):
        chunks = []
        if i == 0:
            chunks.append(_chunk(PROFILE, struct.pack("<HHi8x", 1, 0, 0)))
            pal = struct.pack("<III8x", len(colors), 0, len(colors) - 1)
            pal += b"".join(struct.pack("<H4B", 0, *c) for c in colors)
            chunks.append(_chunk(PALETTE, pal))
            for ly in sprite.layers:
                flags = (VISIBLE if ly.visible else 0) | EDITABLE
                chunks.append(_chunk(LAYER, struct.pack("<HHHHHHB3x", flags, 1 if ly.group else 0, ly.level,
                                                        0, 0, ly.blend, ly.opacity) + _string(ly.name)))
            if sprite.tags:
                data = struct.pack("<H8x", len(sprite.tags))
                for name, a, b in sprite.tags:
                    data += struct.pack("<HHBH6x3Bx", a, b, 0, 0, 0, 0, 0) + _string(name)
                chunks.append(_chunk(TAGS, data))
            for name, keys in sprite.slices:
                data = struct.pack("<III", len(keys), 0, 0) + _string(name)
                for f, x, y, w, h in keys:
                    data += struct.pack("<IiiII", f, x, y, w, h)
                chunks.append(_chunk(SLICE, data))
        for li in sorted(cels):
            c = cels[li]
            box = c.image.getbbox()
            if not box:
                continue
            img = c.image.crop(box).convert("RGBA")
            data = struct.pack("<HhhBHh5xHH", li, c.x + box[0], c.y + box[1], c.opacity, 2, c.z, *img.size)
            chunks.append(_chunk(CEL, data + zlib.compress(img.tobytes())))
        body = b"".join(chunks)
        n = len(chunks)
        frames.append(struct.pack("<IHHH2xI", len(body) + 16, FRAME_MAGIC, min(n, 0xFFFF),
                                  sprite.durations[i] if i < len(sprite.durations) else 100, n) + body)
    body = b"".join(frames)
    header = struct.pack("<IHHHHHIHII B3x H BB hh HH 84x".replace(" ", ""),
                         128 + len(body), MAGIC, len(sprite.frames), sprite.width, sprite.height, 32,
                         1, 100, 0, 0, 0, len(colors), 1, 1, 0, 0, 16, 16)
    with open(path, "wb") as f:
        f.write(header + body)


# ------------------------------------------------------------------ read
class _Buf:
    def __init__(self, data):
        self.d, self.p = data, 0

    def take(self, fmt):
        v = struct.unpack_from("<" + fmt, self.d, self.p)
        self.p += struct.calcsize("<" + fmt)
        return v if len(v) > 1 else v[0]

    def string(self):
        n = self.take("H")
        s = self.d[self.p:self.p + n].decode("utf-8")
        self.p += n
        return s

    def rest(self):
        return self.d[self.p:]


def read(path):
    with open(path, "rb") as f:
        data = f.read()
    h = _Buf(data)
    _, magic, nframes, w, hgt, depth, flags = h.take("IHHHHHI")
    if magic != MAGIC:
        raise ValueError(f"{path}: not an Aseprite file")
    speed = h.take("H")
    h.p = 28
    transparent = h.take("B")
    sprite = Sprite(w, hgt)
    palette = {}
    layer_opacity_valid = bool(flags & 1)
    pos = 128
    raw_cels = []     # per frame: {layer: (x, y, opacity, z, kind, payload)}
    for fi in range(nframes):
        size, fmagic, old_n, dur = struct.unpack_from("<IHHH", data, pos)
        new_n = struct.unpack_from("<I", data, pos + 12)[0]
        if fmagic != FRAME_MAGIC:
            raise ValueError(f"{path}: bad frame {fi}")
        sprite.durations.append(dur or speed)
        cels = {}
        p, end = pos + 16, pos + size
        for _ in range(new_n or old_n):
            csize, kind = struct.unpack_from("<IH", data, p)
            c = _Buf(data[p + 6:p + csize])
            if kind == LAYER:
                lflags, ltype, level, _, _, blend, opacity = c.take("HHHHHHB")
                c.p += 3
                if ltype == 2:
                    raise ValueError(f"{path}: tilemap layers are not supported")
                sprite.layers.append(Layer(c.string(), ltype == 1, level, bool(lflags & VISIBLE),
                                           opacity if layer_opacity_valid else 255, blend))
            elif kind == CEL:
                li, x, y, opacity, ctype, z = c.take("HhhBHh")
                c.p += 5
                if ctype == 1:
                    cels[li] = (x, y, opacity, z, "link", c.take("H"))
                elif ctype in (0, 2):
                    cw, ch = c.take("HH")
                    pix = c.rest() if ctype == 0 else zlib.decompress(c.rest())
                    cels[li] = (x, y, opacity, z, "image", (cw, ch, pix))
                else:
                    raise ValueError(f"{path}: tilemap cels are not supported")
            elif kind == PALETTE:
                _, first, last = c.take("III")
                c.p += 8
                for i in range(first, last + 1):
                    eflags, r, g, b, a = c.take("H4B")
                    if eflags & 1:
                        c.string()
                    palette[i] = (r, g, b, a)
            elif kind == OLD_PALETTE and not palette:
                idx = 0
                for _ in range(c.take("H")):
                    idx += c.take("B")
                    n = c.take("B") or 256
                    for _ in range(n):
                        palette.setdefault(idx, (*c.take("3B"), 255))
                        idx += 1
            elif kind == TAGS:
                n = c.take("H")
                c.p += 8
                for _ in range(n):
                    a, b = c.take("HH")
                    c.p += 1 + 2 + 6 + 3 + 1
                    sprite.tags.append((c.string(), a, b))
            elif kind == SLICE:
                nkeys, sflags, _ = c.take("III")
                name = c.string()
                keys = []
                for _ in range(nkeys):
                    keys.append(c.take("IiiII"))
                    if sflags & 1:
                        c.p += 16
                    if sflags & 2:
                        c.p += 8
                sprite.slices.append((name, keys))
            p += csize
        raw_cels.append(cels)
        pos = end
    for li, ly in enumerate(sprite.layers):
        if ly.blend != 0 and not ly.group:
            raise ValueError(f"{path}: layer '{ly.name}' uses a blend mode other than Normal")
    for cels in raw_cels:
        out = {}
        for li, (x, y, opacity, z, kind, payload) in cels.items():
            if kind == "link":
                lx, ly_, lop, lz, _, lp = raw_cels[payload][li]
                x, y, payload = lx, ly_, lp
            cw, ch, pix = payload
            out[li] = Cel(x, y, _to_rgba(cw, ch, pix, depth, palette, transparent), opacity, z)
        sprite.frames.append(out)
    return sprite


def _to_rgba(w, h, pix, depth, palette, transparent):
    if depth == 32:
        return Image.frombytes("RGBA", (w, h), pix[:w * h * 4])
    if depth == 16:
        return Image.frombytes("LA", (w, h), pix[:w * h * 2]).convert("RGBA")
    out = Image.new("RGBA", (w, h))
    out.putdata([(0, 0, 0, 0) if i == transparent else palette.get(i, (0, 0, 0, 255)) for i in pix[:w * h]])
    return out


# ------------------------------------------------------------------ render
def visible_layers(sprite):
    """Indices of image layers that show (their own and every parent group's eye is on)."""
    out, stack = [], []        # stack[level] = is that ancestor visible
    for i, ly in enumerate(sprite.layers):
        del stack[ly.level:]
        shown = ly.visible and all(stack)
        if ly.group:
            stack.append(shown)
        elif shown:
            out.append(i)
    return out


def render(sprite, frame, layers=None):
    """Composite one frame (Normal blend) from the visible layers, or from `layers` only."""
    img = Image.new("RGBA", (sprite.width, sprite.height), (0, 0, 0, 0))
    cels = sprite.frames[frame]
    use = visible_layers(sprite) if layers is None else layers
    order = sorted((li for li in use if li in cels), key=lambda li: (li + cels[li].z, cels[li].z))
    for li in order:
        c = cels[li]
        alpha = c.opacity * sprite.layers[li].opacity / (255 * 255)
        src = c.image
        if alpha < 1:
            src = src.copy()
            src.putalpha(src.getchannel("A").point(lambda a: round(a * alpha)))
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        layer.paste(src, (c.x, c.y))
        img = Image.alpha_composite(img, layer)
    return img
