#!/usr/bin/env python3
"""A picture of what is about an agent, for a Claude that drives it through something delicate. Only looks: it gives no
order that moves anything, and it is drawn here, not by the server.

    python brain/picture.py --port 25660 Ada                      drawn as its head is turned
    python brain/picture.py --port 25660 Ada --toward east        or north, south, west, up, down
    python brain/picture.py --port 25660 Ada --toward 120 11 -40  toward a block
    python brain/picture.py --port 25660 Ada --at 120 11 -40      the maps about that place instead of about its feet

It prints the picture's path (open it with Read) and, in words with their places, the dangers that are near. In the picture:

    FROM ITS EYES   what stands before it, with the places of what matters
    FROM ABOVE      each column at the height of the feet: a wall, the floor and how far it drops, lava, water
    TWO CUTS        through the same place, one from west to east and one from north to south

All of it is what the agents have seen (`region`, which reads the seen map alone), as it was when last seen: lava may have run
on since. What nobody has seen is striped violet, and is never left out: lava or a drop may well be there. Slabs, stairs, fences and
machines are drawn as whole blocks."""
import argparse
import math
import os
import re
import struct
import sys
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from scheduler.world import Down, Mod  # noqa: E402

UNSEEN, AIR = 0, 1
SLAB = 3000  # cells asked for in one order: a fraction of a millisecond of the server's thread, and a tick between two
SIDES = {"south": (0, 0), "west": (90, 0), "north": (180, 0), "east": (-90, 0), "up": (None, -89), "down": (None, 89)}

# ---------------------------------------------------------------------------------------------------- what blocks are

SOLID, LIQUID, GLASSY, SMALL = range(4)
# (part of the name, colour, how it is drawn, its letter on the maps); the first that fits.
LOOKS = (
    ("lava_cauldron", (255, 96, 0), SMALL, "!"), ("lava", (255, 96, 0), LIQUID, "L"), ("water", (48, 104, 224), LIQUID, "W"),
    ("fire", (255, 170, 30), SMALL, "!"), ("cactus", (60, 140, 50), SOLID, "!"),
    ("torch", (255, 225, 110), SMALL, "t"), ("ladder", (170, 130, 80), SMALL, "H"), ("vine", (70, 130, 50), SMALL, "H"),
    ("glass", (200, 230, 235), GLASSY, ""), ("leaves", (62, 122, 48), SOLID, ""), ("ice", (160, 200, 250), GLASSY, ""),
    ("web", (225, 225, 225), GLASSY, "!"), ("portal", (150, 60, 220), GLASSY, ""),
    ("rail", (150, 130, 110), SMALL, ""), ("sapling", (90, 160, 60), SMALL, ""), ("flower", (220, 90, 90), SMALL, ""),
    ("tallgrass", (100, 160, 70), SMALL, ""), ("mushroom", (190, 130, 100), SMALL, ""), ("reeds", (130, 190, 90), SMALL, ""),
    ("granites", (96, 78, 88), SOLID, ""), ("ore", (222, 184, 60), SOLID, "o"),
    ("chest", (176, 112, 40), SOLID, "M"), ("furnace", (120, 120, 130), SOLID, "M"), ("machine", (120, 140, 170), SOLID, "M"),
    ("crafting_table", (170, 120, 70), SOLID, "M"),
    ("gravel", (140, 128, 124), SOLID, "F"), ("sandstone", (214, 200, 150), SOLID, ""), ("soul_sand", (92, 70, 56), SOLID, ""),
    ("sand", (226, 212, 158), SOLID, "F"),
    ("bedrock", (50, 50, 50), SOLID, ""), ("cobble", (122, 122, 122), SOLID, ""), ("obsidian", (40, 28, 60), SOLID, ""),
    ("netherrack", (120, 50, 48), SOLID, ""), ("stone", (140, 140, 140), SOLID, ""),
    ("farmland", (110, 74, 44), SOLID, ""), ("mycelium", (120, 104, 116), SOLID, ""),
    ("grass", (100, 154, 64), SOLID, ""), ("dirt", (134, 96, 67), SOLID, ""), ("clay", (160, 166, 180), SOLID, ""), ("mud", (86, 66, 50), SOLID, ""),
    ("plank", (178, 144, 90), SOLID, ""), ("log", (110, 86, 52), SOLID, ""), ("wood", (130, 100, 60), SOLID, ""),
    ("brick", (150, 90, 76), SOLID, ""), ("snow", (240, 245, 250), SOLID, ""),
)


# Blocks named after lava or water that are none, as the pack has them (Tinkers' tanks, Chisel's stones, plants, pumps). Any other name
# with lava or water in it is taken for the thing itself: better a stone too many drawn as lava than lava drawn as stone.
DRY = re.compile(r"tank|stone|steel|crop|garden|lily|pump|cauldron|obsidian")


class Kind:
    def __init__(self, name):
        self.name = name
        bare, _, meta = name.rpartition("@")
        low, meta = bare.lower(), int(meta) if meta.lstrip("-").isdigit() else 0
        self.short = (bare.split(":")[-1] + ("@%d" % meta if meta else "")).replace("tile.", "")
        last = low.split(":")[-1]
        dry = bool(DRY.search(last))
        self.lava, self.water = "lava" in last and not dry, "water" in last and not dry
        if low == "biomesoplenty:mud" and meta == 1:
            self.short, look = "quicksand", ((186, 160, 90), SOLID, "Q")
        else:
            look = next((l[1:] for l in LOOKS if l[0] in last and not (dry and l[2] == LIQUID)), None)
        if look is None:
            h = zlib.crc32(low.encode())
            look = ((90 + h % 110, 90 + (h >> 8) % 110, 90 + (h >> 16) % 110), SOLID, "")
        self.colour, self.form, self.letter = look
        self.full = not self.form == LIQUID or meta == 0
        if self.form == LIQUID:
            # (Meta 0 is a source; any other runs, and can come nearer.)
            self.short = ("lava" if self.lava else "water" if self.water else self.short) + ("" if self.full else ", running")
            if not self.full:
                self.letter, self.colour = "~", tuple((c + 90) if c < 165 else 255 for c in self.colour)

    @property
    def stands(self):
        """Whether it bears or stops a body."""
        return self.form in (SOLID, GLASSY)


class Seen:
    """The cells asked for, and nothing else: a cell nobody has seen, or that was not asked for, is told apart."""

    def __init__(self, mod, dimension):
        self.mod, self.dimension = mod, dimension
        self.kinds, self.number, self.boxes = [None, None], {"unseen": UNSEEN, "air": AIR}, []

    def ask(self, x0, y0, z0, x1, y1, z1):
        y0, y1 = max(0, y0), min(255, y1)
        ny, nz = y1 - y0 + 1, z1 - z0 + 1
        cells, step = [], max(1, SLAB // (ny * nz))
        for x in range(x0, x1 + 1, step):
            r = order(self.mod, "region", box=[x, y0, z0, min(x1, x + step - 1), y1, z1], dimension=self.dimension)
            for k in r["kinds"]:
                if k not in self.number:
                    self.number[k] = len(self.kinds)
                    self.kinds.append(Kind(k))
            here = [self.number[k] for k in r["kinds"]]
            cells += [here[c] for c in r["cells"]]
        if len(cells) != (x1 - x0 + 1) * ny * nz:
            raise Down("region: %d cells came for %d" % (len(cells), (x1 - x0 + 1) * ny * nz))
        self.boxes.append((x0, y0, z0, x1, y1, z1, ny, nz, cells))

    def get(self, x, y, z):
        """The number of its kind; None outside of what was asked for."""
        for x0, y0, z0, x1, y1, z1, ny, nz, cells in self.boxes:
            if x0 <= x <= x1 and y0 <= y <= y1 and z0 <= z <= z1:
                return cells[((x - x0) * nz + z - z0) * ny + y - y0]
        return None

    def holds(self, *box):
        return any(all(b[i] <= box[i] and box[i + 3] <= b[i + 3] for i in range(3)) for b in self.boxes)

    def kind(self, x, y, z):
        n = self.get(x, y, z)
        return self.kinds[n] if n and n > AIR else None


def order(mod, what, /, **q):
    r = mod(what, **q)
    if not r.get("ok"):
        raise Down("%s: %s" % (what, r.get("error")))
    return r


# ---------------------------------------------------------------------------------------------------- paper and letters

# The letters from space to ~, five columns each, the lowest bit on top.
FONT = bytes.fromhex(
    "0000000000" "00005f0000" "0007000700" "147f147f14" "242a7f2a12" "2313086462" "3649562050" "0008070300" "001c224100" "0041221c00"
    "2a1c7f1c2a" "08083e0808" "0080703000" "0808080808" "0000606000" "2010080402" "3e5149453e" "00427f4000" "7249494946" "2141494d33"
    "1814127f10" "2745454539" "3c4a494931" "4121110907" "3649494936" "464949291e" "0000140000" "0040340000" "0008142241" "1414141414"
    "0041221408" "0201590906" "3e415d594e" "7c1211127c" "7f49494936" "3e41414122" "7f4141413e" "7f49494941" "7f09090901" "3e41415173"
    "7f0808087f" "00417f4100" "2040413f01" "7f08142241" "7f40404040" "7f021c027f" "7f0408107f" "3e4141413e" "7f09090906" "3e4151215e"
    "7f09192946" "2649494932" "03017f0103" "3f4040403f" "1f2040201f" "3f4038403f" "6314081463" "0304780403" "6159494d43" "007f414141"
    "0204081020" "004141417f" "0402010204" "4040404040" "0003070800" "2054547840" "7f28444438" "3844444428" "384444287f" "3854545418"
    "00087e0902" "18a4a49c78" "7f08040478" "00447d4000" "2040403d00" "7f10284400" "00417f4000" "7c04780478" "7c08040478" "3844444438"
    "fc18242418" "18242418fc" "7c08040408" "4854545424" "04043f4424" "3c4040207c" "1c2040201c" "3c4030403c" "4428102844" "4c9090907c"
    "4464544c44" "0008364100" "0000770000" "0041360800" "0201020402")
INK, PAPER, DIM = (24, 26, 32), (246, 246, 242), (110, 112, 120)
VIOLET, PALE, OPEN, BEYOND = (150, 70, 190), (222, 200, 236), (250, 250, 250), (28, 34, 52)


class Paper:
    def __init__(self, w, h, colour=PAPER):
        self.w, self.h, self.px = w, h, bytearray(bytes(colour) * (w * h))

    def box(self, x, y, w, h, colour):
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.w, x + w), min(self.h, y + h)
        if x1 > x0:
            row = bytes(colour) * (x1 - x0)
            for yy in range(y0, y1):
                i = (yy * self.w + x0) * 3
                self.px[i:i + len(row)] = row

    def frame(self, x, y, w, h, colour, thick=1):
        for a in ((x, y, w, thick), (x, y + h - thick, w, thick), (x, y, thick, h), (x + w - thick, y, thick, h)):
            self.box(*a, colour)

    def striped(self, x, y, w, h):
        """What nobody has seen."""
        for yy in range(y, y + h):
            i = (yy * self.w + x) * 3
            self.px[i:i + 3 * w] = b"".join(bytes(stripe(xx, yy)) for xx in range(x, x + w))

    def text(self, x, y, words, colour=INK, size=2, behind=None):
        if behind:
            self.box(x - 2, y - 2, wide(words, size) + 3, 7 * size + 4, behind)
        for c in words:
            n = ord(c) - 32
            for i, column in enumerate(FONT[n * 5:n * 5 + 5] if 0 <= n < 95 else FONT[155:160]):
                for j in range(8):
                    if column >> j & 1:
                        self.box(x + i * size, y + j * size, size, size, colour)
            x += 6 * size

    def png(self):
        def part(name, data):
            return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
        n = self.w * 3
        rows = b"".join(b"\0" + bytes(self.px[i:i + n]) for i in range(0, len(self.px), n))
        return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows, 6)) + part(b"IEND", b"")


def stripe(x, y):
    return VIOLET if (x + y) % 12 < 4 else PALE


def wide(words, size):
    return len(words) * 6 * size


def shade(colour, by):
    return tuple(min(255, int(c * by)) for c in colour)


def on(colour):
    """Ink that can be read on it."""
    return INK if colour[0] * 3 + colour[1] * 6 + colour[2] > 1150 else (255, 255, 255)


def floor(v):
    return int(math.floor(v))


# ---------------------------------------------------------------------------------------------------- from its eyes

SMALL_BOX = (0.3, 0.0, 0.3, 0.7, 0.75, 0.7)


def into(box, px, py, pz, dx, dy, dz):
    """How far along a line the small box is, None if the line goes by."""
    near, far = 0.0, 1e9
    for p, d, lo, hi in ((px, dx, box[0], box[3]), (py, dy, box[1], box[4]), (pz, dz, box[2], box[5])):
        if abs(d) < 1e-9:
            if not lo <= p <= hi:
                return None
            continue
        a, b = (lo - p) / d, (hi - p) / d
        near, far = max(near, min(a, b)), min(far, max(a, b))
    return near if near <= far else None


class View:
    """What lies before the eyes, a line for each two by two dots, through the first of the boxes asked for."""

    WIDE = 95  # degrees from side to side

    def __init__(self, seen, eye, yaw, pitch, w, h):
        self.seen, self.eye, self.w, self.h = seen, eye, w // 2, h // 2
        a, b = math.radians(yaw), math.radians(pitch)
        self.ahead = (-math.sin(a) * math.cos(b), -math.sin(b), math.cos(a) * math.cos(b))
        self.right = (-math.cos(a), 0.0, -math.sin(a))
        r, f = self.right, self.ahead
        self.up = (r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0])
        self.scale = math.tan(math.radians(self.WIDE / 2)) / (self.w / 2)
        self.hits = {}  # cell: [dots, sum of x, sum of y, how far]
        self.depth = [0.0] * (self.w * self.h)

    def draw(self):
        rows = []
        for j in range(self.h):
            v = (self.h / 2 - j - 0.5) * self.scale
            row = bytearray()
            for i in range(self.w):
                u = (i + 0.5 - self.w / 2) * self.scale
                row += bytes(self.line(i, j, *(self.ahead[k] + u * self.right[k] + v * self.up[k] for k in range(3))))
            rows.append(row)
        return rows

    def line(self, i, j, dx, dy, dz):
        ex, ey, ez = self.eye
        x0, y0, z0, x1, y1, z1, ny, nz, cells = self.seen.boxes[0]
        kinds = self.seen.kinds
        x, y, z = floor(ex), floor(ey), floor(ez)
        big = 1e30
        ax, ay, az = abs(1 / dx) if dx else big, abs(1 / dy) if dy else big, abs(1 / dz) if dz else big
        sx, sy, sz = 1 if dx > 0 else -1, 1 if dy > 0 else -1, 1 if dz > 0 else -1
        tx = (x + (dx > 0) - ex) / dx if dx else big
        ty = (y + (dy > 0) - ey) / dy if dy else big
        tz = (z + (dz > 0) - ez) / dz if dz else big
        t, side, veil, last = 0.0, 1, [], AIR
        while True:
            if not (x0 <= x <= x1 and y0 <= y <= y1 and z0 <= z <= z1):
                colour = BEYOND
                break
            n = cells[((x - x0) * nz + z - z0) * ny + y - y0]
            if n == UNSEEN:
                colour = stripe(i * 2, j * 2)
                break
            if n != AIR and n != last:
                k = kinds[n]
                if k.form == SMALL:
                    s = into(SMALL_BOX, ex - x, ey - y, ez - z, dx, dy, dz)
                    if s is not None:
                        colour = shade(k.colour, 0.9)
                        self.hit(x, y, z, i, j, s)
                        break
                elif k.form == GLASSY or k.water:
                    veil.append((k.colour, 0.6 if k.water else 0.35))
                    self.hit(x, y, z, i, j, t)
                elif t > 0:
                    colour = self.face(k, x, y, z, t, side, dx, dy, dz)
                    self.hit(x, y, z, i, j, t)
                    break
            if n == AIR or kinds[n].form != SMALL:
                last = n
            if tx <= ty and tx <= tz:
                t, side, x, tx = tx, 0, x + sx, tx + ax
            elif ty <= tz:
                t, side, y, ty = ty, 1, y + sy, ty + ay
            else:
                t, side, z, tz = tz, 2, z + sz, tz + az
        self.depth[j * self.w + i] = t
        for c, much in reversed(veil):
            colour = tuple(int(a * (1 - much) + b * much) for a, b in zip(colour, c))
        return colour

    def face(self, k, x, y, z, t, side, dx, dy, dz):
        p = (self.eye[0] + dx * t - x, self.eye[1] + dy * t - y, self.eye[2] + dz * t - z)
        a, b = (q for n, q in enumerate(p) if n != side)
        light = (0.8, 1.0 if dy < 0 else 0.5, 0.65)[side] if not k.lava else 1.0
        edge = 0.03 + 0.004 * t
        if min(a, b) < edge or max(a, b) > 1 - edge:
            light *= 0.7
        return shade(k.colour, light * max(0.55, 1 - t * 0.02))

    def hit(self, x, y, z, i, j, t):
        h = self.hits.get((x, y, z))
        if h is None:
            self.hits[x, y, z] = [1, i, j, t]
        else:
            h[0] += 1
            h[1] += i
            h[2] += j

    def spot(self, x, y, z):
        """Where a place is in the picture and how far along the look; None behind the eyes or off the picture."""
        d = [a - b for a, b in zip((x, y, z), self.eye)]
        f = sum(a * b for a, b in zip(d, self.ahead))
        if f < 0.2:
            return None
        i = self.w / 2 + sum(a * b for a, b in zip(d, self.right)) / f / self.scale
        j = self.h / 2 - sum(a * b for a, b in zip(d, self.up)) / f / self.scale
        return (int(i), int(j), f) if 0 <= i < self.w and 0 <= j < self.h else None


def eyes(paper, x, y, w, h, seen, me, yaw, pitch, creatures):
    view = View(seen, me, yaw, pitch, w, h)
    for j, row in enumerate(view.draw()):
        dots = b"".join(bytes(row[i:i + 3]) * 2 for i in range(0, len(row), 3))
        for yy in (y + 2 * j, y + 2 * j + 1):
            at = (yy * paper.w + x) * 3
            paper.px[at:at + len(dots)] = dots
    taken = []

    def label(i, j, words, colour, behind):
        i = max(x + 4, min(x + w - wide(words, 2) - 4, i - wide(words, 2) // 2))
        for off in (0, 20, -20, 40, -40, 60, -60):
            a = (i, j + off, i + wide(words, 2), j + off + 18)
            if y + 4 <= a[1] and a[3] <= y + h - 4 and not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for b in taken):
                taken.append(a)
                return paper.text(a[0], a[1], words, colour, 2, behind)

    cx, cy = x + w // 2, y + h // 2
    taken.append((cx - 8, cy - 8, cx + 8, cy + 8))
    paper.box(cx - 8, cy - 1, 16, 2, (255, 255, 255))
    paper.box(cx - 1, cy - 8, 2, 16, (255, 255, 255))
    for c in creatures:
        s = view.spot(c["pos"][0], c["pos"][1] + (0.15 if c.get("item") else 0.9), c["pos"][2])
        if s is None:
            continue
        hidden = view.depth[s[1] * view.w + s[0]] < s[2] - 0.6
        sx, sy, size = x + 2 * s[0], y + 2 * s[1], max(8, int(w / (9 if c.get("item") else 3) / s[2]))
        paper.frame(max(x, sx - size // 2), max(y, sy - size // 2), min(size, x + w - sx + size // 2), min(size, y + h - sy + size // 2), (230, 0, 90), 2)
        label(sx, sy + size // 2 + 4, name(c) + (" (hidden)" if hidden else ""), (255, 255, 255), (170, 0, 70))
    # The two nearest in sight of each thing that matters.
    told = {}
    for (bx, by, bz), (many, i, j, far) in sorted(view.hits.items(), key=lambda v: v[1][3]):
        k = seen.kind(bx, by, bz)
        if k.letter and many >= 12 and told.get(k.short, 0) < 2:
            told[k.short] = told.get(k.short, 0) + 1
            label(x + 2 * i // many, y + 2 * j // many - 7, "%s %d %d %d" % (k.short.replace(", running", "~"), bx, by, bz), on(k.colour), k.colour)
    paper.frame(x, y, w, h, INK)


# ---------------------------------------------------------------------------------------------------- the maps

class Map:
    """A sheet of cells: `at(i, j)` tells the place of the one in column i and row j."""

    def __init__(self, paper, seen, x, y, cell, columns, rows, met):
        self.paper, self.seen, self.x, self.y, self.cell, self.columns, self.rows, self.met = paper, seen, x, y, cell, columns, rows, met
        self.size = 2 if cell >= 28 else 1

    def put(self, i, j, k, words=None, light=1.0, wall=False):
        x, y, c = self.x + i * self.cell, self.y + j * self.cell, self.cell
        if k == UNSEEN:
            self.paper.striped(x, y, c, c)
        else:
            colour = OPEN if k == AIR else shade(k.colour, light)
            self.paper.box(x, y, c, c, colour)
            if k != AIR:
                self.met[k.short] = self.met.get(k.short, 0) + 1
                k.shown = True
            if wall:
                self.paper.frame(x, y, c, c, shade(k.colour, 0.35), max(2, c // 9))
        words = words if words is not None else "" if k in (UNSEEN, AIR) else k.letter
        lines, size = [words] if words else [], self.size
        if wide(words, size) > c - 3:
            # (The letter over the figure, where there is room for two lines.)
            lines = [v for v in re.split(r"([-+]?\d+)", words) if v]
            if size * 9 * len(lines) > c:
                lines, size = [words], 1
        for n, v in enumerate(lines):
            self.paper.text(x + (c - wide(v, size)) // 2 + 1, y + (c - 9 * size * len(lines)) // 2 + 9 * size * n + size, v, INK if k == UNSEEN else on(colour), size, PALE if k == UNSEEN else None)
        self.paper.frame(x, y, c, c, (196, 196, 200))

    def rim(self, title, across, down):
        p, c, s = self.paper, self.cell, self.size
        p.text(self.x, self.y - 40, title)
        every = max(1, -(-max(wide(str(v), 1) + 4 for v in across) // c))
        for i, v in enumerate(across):
            if v % every == 0:
                p.text(self.x + i * c + (c - wide(str(v), 1)) // 2, self.y - 11, str(v), DIM, 1)
        for j, v in enumerate(down):
            p.text(self.x - wide(str(v), 1) - 4, self.y + j * c + c // 2 - 3, str(v), DIM, 1)
        p.frame(self.x, self.y, self.columns * c, self.rows * c, INK, 2)

    def mark(self, i, j, words, colour):
        """Something that is not a block, at a place reckoned in cells."""
        if 0 <= i < self.columns and 0 <= j < self.rows:
            x, y, r = self.x + int(i * self.cell), self.y + int(j * self.cell), max(5, self.cell // 5)
            self.paper.box(x - r - 1, y - r - 1, 2 * r + 2, 2 * r + 2, (255, 255, 255))
            self.paper.box(x - r, y - r, 2 * r, 2 * r, colour)
            if words:
                self.paper.text(min(x + r + 3, self.x + self.columns * self.cell - wide(words, 1) - 3), y - 3, words, (255, 255, 255), 1, colour)


ME, OTHER = (0, 130, 120), (190, 0, 80)
DEEP = 8  # how far down FROM ABOVE looks for a floor


def name(c):
    item = c.get("item")
    words = item.get("name") or item.get("id") if isinstance(item, dict) else c.get("name") or c.get("type")
    return str(words).split(":")[-1][:18]


def column(seen, x, y, z):
    """What a body with its feet at y meets in a column: (kind, words, light, whether it is a wall)."""
    n = seen.get(x, y, z)
    if n == UNSEEN:
        return UNSEEN, "", 1, False
    k = seen.kinds[n]
    if k is not None and not k.stands and k.form == LIQUID:
        return k, k.letter, 1, False
    if k is not None and k.stands:
        for up in range(1, 4):
            over, more = seen.get(x, y + up, z), seen.kind(x, y + up, z)
            if over in (UNSEEN, None):
                break
            if more is None or not more.stands:
                if more is not None and more.form == LIQUID:
                    return more, more.letter + "+%d" % up, 1, False
                return k, "+%d" % up, 1.1, True
            k = more
        k = seen.kind(x, y, z)
        return k, k.letter, 0.6, True
    head, over = seen.get(x, y + 1, z), seen.kind(x, y + 1, z)
    if over is not None and over.form == LIQUID:
        return over, over.letter + "+1", 1, False
    if over is not None and over.stands:
        return over, "low", 0.8, False
    if head == UNSEEN:
        return UNSEEN, "+1?", 1, False
    if k is not None and k.letter:
        return k, k.letter, 1, False
    for down in range(1, DEEP + 1):
        n, k = seen.get(x, y - down, z), seen.kind(x, y - down, z)
        if n in (UNSEEN, None):
            return UNSEEN, "?" if down == 1 else "-%d?" % (down - 1), 1, False
        if k is not None and (k.stands or k.form == LIQUID):
            drop = down - 1 if k.stands else down
            return k, k.letter + ("-%d" % drop if drop else ""), max(0.6, 1 - 0.06 * drop), False
    return AIR, "-%d+" % DEEP, 1, False


def maps(paper, seen, at, radius, high, tops, cell, me, creatures):
    ax, ay, az = at
    n, met = 2 * radius + 1, {}
    xs, zs = range(ax - radius, ax + radius + 1), range(az - radius, az + radius + 1)
    ys = range(ay + high, ay - high - 1, -1)
    above = Map(paper, seen, *tops[0], cell, n, n, met)
    for j, z in enumerate(zs):
        for i, x in enumerate(xs):
            above.put(i, j, *column(seen, x, ay, z))
    above.rim("FROM ABOVE, feet at y %d (north is up)" % ay, xs, zs)
    row = Map(paper, seen, *tops[1], cell, n, len(ys), met)
    line = Map(paper, seen, *tops[2], cell, n, len(ys), met)
    for j, y in enumerate(ys):
        for i in range(n):
            for sheet, place in ((row, (xs[i], y, az)), (line, (ax, y, zs[i]))):
                k = seen.get(*place)
                sheet.put(i, j, UNSEEN if k in (UNSEEN, None) else k if k == AIR else seen.kinds[k])
    row.rim("CUT at z %d: west to east" % az, xs, ys)
    line.rim("CUT at x %d: north to south" % ax, zs, ys)
    for who in creatures + [me]:
        (px, py, pz), mine = who["pos"], who is me
        colour, words = (ME, "") if mine else (OTHER, name(who)[:10])
        if abs(py - ay) < 4:
            above.mark(px - xs[0], pz - zs[0], words, colour)
        for sheet, off, i in ((row, pz - az, px - xs[0]), (line, px - ax, pz - zs[0])):
            if -1 <= off < 2:
                for up in (0.4, 1.3) if mine else (0.4,):
                    sheet.mark(i, ys[0] + 1 - py - up, words, colour)
    return met


# ---------------------------------------------------------------------------------------------------- the whole sheet

KEY = ("L lava  W water", "~ the same, running", "F sand, gravel", "Q quicksand", "! hurts or holds", "o ore", "M chest, machine", "t torch  H ladder",
       "-2 floor 2 lower", "-2? unseen below it", "+1 a step up", "low: one block high", "dark rim: wall, step")


def draw(mod, who, toward=None, at=None, radius=6, far=16):
    """(the PNG, lines that tell of it)."""
    me = order(mod, "state", name=who)
    if not me.get("alive", True):
        raise Down("%s is dead" % who)
    (x, y, z), dimension = me["pos"], me.get("dimension", 0)
    feet = [floor(x), floor(y + 0.2), floor(z)]
    high = min(5, radius)
    seen, centre = Seen(mod, dimension), list(at or feet)
    seen.ask(feet[0] - far, feet[1] - 10, feet[2] - far, feet[0] + far, feet[1] + 12, feet[2] + far)
    # (FROM ABOVE looks up to DEEP below the feet, and three over them.)
    want = (centre[0] - radius, max(0, centre[1] - DEEP), centre[2] - radius, centre[0] + radius, min(255, centre[1] + high), centre[2] + radius)
    if not seen.holds(*want):
        seen.ask(*want)
    creatures = order(mod, "entities", name=who, range=far)["entities"]
    now = order(mod, "state", name=who)
    moved = math.dist(now["pos"], me["pos"])
    if now.get("dimension", 0) != dimension or moved > 3:
        raise Down("%s went %.0f blocks while the picture was made: stop it first" % (who, moved))
    me = now
    x, y, z = me["pos"]
    eye = (x, y + 1.62, z)
    yaw, pitch, words = me.get("yaw", 0), me.get("pitch", 0), "as its head is turned"
    if isinstance(toward, str):
        side = SIDES[toward]
        yaw, pitch, words = yaw if side[0] is None else side[0], side[1], "toward " + toward
    elif toward or at:
        d = [p + 0.5 - e for p, e in zip(toward or at, eye)]
        yaw, pitch = math.degrees(math.atan2(-d[0], d[2])), -math.degrees(math.atan2(d[1], math.hypot(d[0], d[2])))
        words = "toward %d %d %d" % tuple(toward or at)

    n = 2 * radius + 1
    cell = 468 // n
    side = cell * n
    tall = cell * (2 * high + 1)
    left, gap, top = 44, 46, 74
    w = left + 720 + gap + 468 + 14
    second = top + 500 + 60
    under = second + tall + 18
    paper = Paper(w, under + 5 * 24 + 8)
    paper.text(left, 10, "%s at %.1f %.1f %.1f  health %s  dimension %d" % (who, x, y, z, me.get("health"), dimension))
    paper.text(left, top - 40, "FROM ITS EYES, %s" % words)
    eyes(paper, left, top, 720, 500, seen, eye, yaw, pitch, creatures)
    met = maps(paper, seen, centre, radius, high, ((left + 720 + gap, top), (left, second), (left + side + gap, second)), cell, me, creatures)
    kx = left + 2 * side + 2 * gap - 24
    for i, line in enumerate(KEY):
        paper.text(kx, second + i * 22, line, INK, 1 if len(line) * 12 > w - kx else 2)
    swatches = [("not seen by anybody", None), ("farther than drawn", BEYOND), (who, ME), ("creature or item", OTHER)]
    swatches += [(k, next(q.colour for q in seen.kinds[2:] if q.short == k)) for k, _ in sorted(met.items(), key=lambda v: -v[1])]
    for i, (words, colour) in enumerate(swatches[:20]):
        sx, sy = left + i // 5 * 316, under + i % 5 * 24
        paper.striped(sx, sy, 18, 18) if colour is None else paper.box(sx, sy, 18, 18, colour)
        paper.frame(sx, sy, 18, 18, INK)
        paper.text(sx + 24, sy + 2, words[:23])
    return paper.png(), told(seen, me, centre, want, creatures, swatches[20:], feet)


def told(seen, me, centre, box, creatures, left_out, feet):
    x, y, z = me["pos"]
    near, unseen, cells = {}, 0, 0
    x0, y0, z0, x1, y1, z1 = box
    y1 = min(y1, 255)
    for cx in range(x0, x1 + 1):
        for cy in range(y0, y1 + 1):
            for cz in range(z0, z1 + 1):
                cells += 1
                n = seen.get(cx, cy, cz)
                if n == UNSEEN:
                    unseen += 1
                elif n and n > AIR and seen.kinds[n].letter in tuple("LW~FQ!"):
                    # (Sand and gravel are only told of where they hang over a hollow that was seen.)
                    if seen.kinds[n].letter != "F" or seen.get(cx, cy - 1, cz) == AIR:
                        near.setdefault(seen.kinds[n].short, []).append((math.dist((cx + 0.5, cy + 0.5, cz + 0.5), (x, y + 0.9, z)), cx, cy, cz))
    out = ["%s: feet at %d %d %d, health %s%s" % (me.get("name"), *feet, me.get("health"), ", at: " + str(me["task"]) if me.get("task") else "")]
    for k, places in sorted(near.items(), key=lambda v: min(v[1])):
        places.sort()
        out.append("%s, %d seen: %s" % (k, len(places), "; ".join("%d %d %d (%.1f off)" % (*p[1:], p[0]) for p in places[:4])))
    if not near:
        out.append("no lava, water or other danger has been seen in the maps")
    out.append("nobody has seen %d of the %d cells about %d %d %d: what is there is not known" % (unseen, cells, *centre))
    for c in creatures[:8]:
        out.append("%s at %.1f %.1f %.1f, %.0f off" % (name(c), *c["pos"], c.get("distance", 0)))
    if left_out:
        out.append("not in the key for want of room: " + ", ".join(k for k, _ in left_out))
    return out


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name", help="the agent")
    ap.add_argument("--port", type=int, required=True, help="the mod's control port: 25660 is the play server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--token", default=os.environ.get("GTNH_AGENTS_TOKEN") or os.environ.get("GTNH_TOKEN", ""))
    ap.add_argument("--toward", nargs="+", metavar="V", help="north, south, east, west, up, down, or a block's x y z")
    ap.add_argument("--at", nargs=3, type=int, metavar=("X", "Y", "Z"), help="the middle of the maps, if not the agent's feet")
    ap.add_argument("--radius", type=int, default=6, help="of the maps, 3 to 11 (6)")
    ap.add_argument("--far", type=int, default=16, help="how far the eyes are drawn, 6 to 32 blocks (16)")
    ap.add_argument("--out", help="the file (brain/worlds/<host>-<port>/pictures/<name>.png, written over each time)")
    a = ap.parse_args()
    toward = a.toward
    if toward and len(toward) == 1 and toward[0] in SIDES:
        toward = toward[0]
    elif toward:
        try:
            toward = [floor(float(v)) for v in toward]
        except ValueError:
            toward = []
        if len(toward) != 3:
            ap.error("--toward: north, south, east, west, up, down, or x y z")
    began = time.monotonic()
    png, lines = draw(Mod(host=a.host, port=a.port, token=a.token), a.name, toward, a.at, max(3, min(11, a.radius)), max(6, min(32, a.far)))
    safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in a.name)
    out = os.path.abspath(a.out or os.path.join(ROOT, "brain", "worlds", "%s-%d" % (a.host, a.port), "pictures", safe + ".png"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    # (Whole or not at all: another may be reading the last one.)
    with open(out + ".new", "wb") as f:
        f.write(png)
    os.replace(out + ".new", out)
    print(out)
    print("\n".join(lines))
    print("drawn in %.1f s" % (time.monotonic() - began))


if __name__ == "__main__":
    try:
        main()
    except Down as e:
        sys.exit("no picture: %s" % e)
