#!/usr/bin/env python3
"""A tested module built in the real world: its blocks moved and turned to a lot, and cut into jobs for the board.

    modules/build.py plan boiler_steam --at 100 64 200                the jobs, told and not posted; asks no server
    modules/build.py post boiler_steam --at 100 64 200 --south east --port 25630   the materials, the jobs and a check at the end
    modules/build.py check boiler_steam --at 100 64 200 --south east --port 25630  only the check of what stands there

`--at` is the lot's north-west corner on the floor: the lowest x and z of the module as it is to stand, and the y of its
lowest blocks. `--south` is the way the module's south side (its ports, the corridor) is to look; south leaves it as drawn.

`post` given again goes by the last check: only what that found missing or wrong is posted. modules/README.md, "Building
one for real", has the whole of it.

What is built is what the lab was sent (Module.orders), so what passed there is what stands here. Everything is worked out
with a body in mind: where it stands, which face it clicks, what it then looks at (a machine turns its front to whoever
puts it down) and what must not be in the way yet. The rules of the clicks are read from GT5-Unofficial 5.09.54.265:
ItemMachines.placeBlockAt, BaseTileEntity.getSideForPlayerPlacing, GTUtility.determineWrenchingSide, MTEBasicMachine.
"""
import argparse
import json
import math
import os
import sys
from collections import Counter
from pathlib import Path

FEW = 14000              # characters of what one look is to go by (20000 is the most a job takes)
HERE = Path(__file__).resolve().parent
sys.path[:0] = [p for p in (str(HERE), str(HERE.parent)) if p not in sys.path]
import modules as lib  # noqa: E402
from modules import KINDS, META, OTHER, SIDES, step  # noqa: E402

ORD = {"down": 0, "up": 1, "north": 2, "south": 3, "west": 4, "east": 5}
ROUND = ("north", "east", "south", "west")
GT = "gregtech:gt.blockmachines"
FILL = "minecraft:dirt"          # (a bare hand has it back at once)
TOOLS = "gregtech:gt.metatool.01@"
WRENCH, SCREWDRIVER, CUTTER = 16, 22, 26
BY_ID = {k["id"]: k for k in KINDS.values() if "id" in k}
# What a player sweeps away with a hand before building there: `place` does it by itself.
SWEPT = ("minecraft:tallgrass", "minecraft:deadbush", "minecraft:yellow_flower", "minecraft:red_flower", "minecraft:snow_layer", "minecraft:double_plant",
         "BiomesOPlenty:foliage", "BiomesOPlenty:flowers", "BiomesOPlenty:flowers2", "BiomesOPlenty:plants")
# What a lot may lie on. Of any other ground only a person can say that it is firm (--anyway).
FIRM = {"minecraft:" + n for n in ("stone grass dirt mycelium cobblestone mossy_cobblestone sand gravel clay sandstone red_sandstone hardened_clay stained_hardened_clay snow planks log log2 "
                                   "stonebrick brick_block double_stone_slab obsidian netherrack nether_brick end_stone coal_ore iron_ore gold_ore").split()} | {
        "BiomesOPlenty:" + n for n in "bopGrass newBopGrass newBopDirt originGrass longGrass driedDirt hardDirt hardSand rocks planks".split()}
FIRM_TOO = ("gregtech:gt.blockcasings", "gregtech:gt.blockconcretes", "gregtech:gt.blockstones", "gregtech:gt.blockgranites", "gregtech:gt.blockores")
# What looks like ground on a map and holds nobody up: BiomesOPlenty's mud (its other sort, @1, is quicksand) and what flows.
LOOSE = ("BiomesOPlenty:mud", "minecraft:water", "minecraft:flowing_water", "minecraft:lava", "minecraft:flowing_lava", "minecraft:web", "minecraft:fire")
FAUCET = "TConstruct:SearedBlock@1"
HOLDS = ("TConstruct:LavaTank", "TConstruct:SearedBlock", "minecraft:torch", "gregtech:gt.blockframes", "Railcraft:machine.alpha@14", "Forestry:factory")  # what has a tank or an inventory, besides GregTech's, or is no wall to stand on
EYE, ARM = 1.62, 4.5
SLACK = 0.2             # how far from the middle of its cell a body may come to stand
STEEP = 60              # degrees; from 65 on a machine takes it for looking up or down
HIGHEST = 6             # blocks a body raises itself
MOST = (12, 8, 6, 4)    # steps in one job, at the most: `shared` takes what is over soonest
LEAST = (3, 2, 1)       # steps that are ready to be begun, for each body that is sent: the same
LOOK = 60               # cells that one body looks over: of more, several look at a part each, up to LOOKS
LOOKS = 4
JOBS = 80               # of one module, at the most (the board holds 200 for everybody)
# Seconds, from the first build on the full pack (boiler_steam, 2026-12-25): a block put down, a click, a thing put in, each
# with the way to it; to the chests and back; from one job over till the next begins.
PLACE, CLICK, PUT, TRIP, BETWEEN = 1.3, 3.2, 1.5, 6, 2
OVER = 2                # cells over it that are looked at too
NEAR = 2                # of a base that is spread out: level ground is asked for so far about each block
MARGIN = 4              # cells about the module that are looked at too


class Cannot(Exception):
    """This module cannot be built there, or not by this program; in words that say why."""


# ---------------------------------------------------------------------------------------------------- the module, turned

def turned(side, quarters):
    return side if side in ("up", "down") else ROUND[(ROUND.index(side) + quarters) % 4]


def spun(at, size, quarters):
    """A cell of a box turned clockwise, as seen from above, so many quarters."""
    (x, y, z), (w, _, d) = at, size
    for _ in range(quarters % 4):
        x, z, w, d = d - 1 - z, x, d, w
    return x, y, z


class Block:
    """One block of the module where it is to stand."""

    def __init__(self, at, id):
        self.at, self.id = at, id
        self.known = BY_ID.get(id, {})
        self.role = self.known.get("role")
        self.gt = id.startswith(GT + "@")
        self.face = self.out = self.to = None       # its front; the side it gives out or vents by; where a hopper points
        self.joins = None                           # of a pipe or cable: the sides it holds to
        self.on = None                              # the side it has to be put against, if only one will do
        self.drawers = id.startswith("StorageDrawers:")

    @property
    def pipe(self):
        return self.joins is not None

    @property
    def full(self):
        """Whether it fills its cell and may be stood on: only what is nothing but wall."""
        return not (self.gt or self.drawers or self.face or self.to or self.on or self.id.startswith(HOLDS)) and not self.pipe

    def tool(self):
        return CUTTER if self.known.get("net") in ("power", "cable") else WRENCH

    def front(self):
        """What it shows once it is put down the right way: [key, value, the bits that count]."""
        if self.to:
            return [["meta", ORD[self.to], 7]]
        if self.id == FAUCET:
            # (It keeps the face it was hung on: Tinkers' FaucetLogic, Mantle's InventoryBlock.)
            return [["Direction", ORD[OTHER[self.on]], 7]] if self.on else []
        if not self.face:
            return []
        if self.drawers:
            return [["Dir", ORD[self.face], 7]]
        if self.gt:
            return [["mMainFacing" if self.out else "mFacing", ORD[self.face], 7]]
        return [["meta", ORD[self.face], 7]]


def bits(sides):
    return sum(1 << ORD[s] for s in sides)


class Site:
    """A module on its lot: `blocks` {cell: Block} and `acts`, what is clicked or put in when they stand, in the world's cells."""

    def __init__(self, module, at, south="south", only=None):
        self.module, self.corner, self.south = module, tuple(at), south
        if south not in ROUND:
            raise Cannot("--south is north, east, south or west")
        self.quarters = (ROUND.index(south) - ROUND.index("south")) % 4
        base = isinstance(module, lib.Base)
        size = self.drawn = module.extent() if base else module.size
        self.size = (size[2], size[1], size[0]) if self.quarters % 2 else size
        self.name = module.name + ("" if not only else ":" + "+".join(sorted(only)))
        self.key = "%s %d %d %d %s" % (self.name, *self.corner, south)
        self.blocks, self.acts = {}, []
        lots, self.of = {w.upper() for w in only or ()}, module.owners() if base else {}
        if lots and (not base or lots - set(module.lots) - {"LINES"}):
            raise Cannot("--only takes lots of a base (%s) and lines" % ", ".join(module.lots) if base else "--only is for a base")
        for o in [*self.walls(), *module.orders([0, 0, 0]), *self.finish()]:
            if "layout" not in o and (not lots or self.of.get(tuple(o["at"])) in lots):
                self.take(o)
        clear = [(lot, m, c) for lot, m in module.lots.items() for c in m.clear()] if base else [(None, module, c) for c in module.clear()]
        self.columns = {(c[0], c[2]) for c in self.blocks}
        # (Of a base that is spread out, what lies between its lots and lines is as the land has it.)
        about = {(x + i, z + j) for x, z in self.columns for i in range(-NEAR, NEAR + 1) for j in range(-NEAR, NEAR + 1)}
        (x, _, z), (w, _, d) = self.corner, self.size
        self.floor = [(cx, cz) for cx in range(x, x + w) for cz in range(z, z + d) if not isinstance(module, lib.Spread) or (cx, cz) in about]
        self.clear = sorted(self.cell(module.spot([lot, *c]) if base else c) for lot, _, c in clear if not lots or lot in lots)
        self.checked()

    def parts(self):
        """Its modules, each with where it stands in it and whether it is turned about there."""
        m = self.module
        return [(m.lots[lot], m.off(lot), m.about(lot)) for lot in m.lots] if isinstance(m, lib.Base) else [(m, (0, 0, 0), False)]

    def walls(self):
        """The walls the lab leaves to the mod's own plan, as the map has them."""
        for m, off, about in self.parts():
            for at, b in m.blocks(about) if any(m.kind(c).get("layout") for c in m.cells) else ():
                if BY_ID[b["place"]]["role"] == "casing":
                    yield dict(b, at=[a + o for a, o in zip(at, off)])

    def finish(self):
        """What is used on it when it stands, which is no part of what the lab keeps."""
        for m, off, about in self.parts():
            for s in m.raw.get("finish", []):
                yield dict(s, at=[a + o for a, o in zip(m.spot(s["at"], about), off)], finish=True, **({"side": lib.turned(s["side"])} if about else {}))

    def cell(self, at):
        return tuple(a + b for a, b in zip(spun(tuple(at), self.drawn, self.quarters), self.corner))

    def take(self, o):
        at, way = self.cell(o["at"]), lambda s: turned(s, self.quarters)
        if "place" in o and "to" not in o and "nbt" not in o:
            b = self.blocks[at] = Block(at, o["place"])
            if "connect" in o:
                b.joins = {way(s) for s in o["connect"]}
            if "side" in o:
                # (The face of the neighbour that it is put against.)
                b.on = OTHER[way(o["side"])]
            if "facing" in o:
                b.face = way(o["facing"])
            if "output" in o:
                b.out = way(o["output"])
            if "meta" in o:
                side = next((s for s, m in META.items() if m == o["meta"]), None)
                if b.id == "minecraft:hopper" and side:
                    b.to = way(side)
                elif b.id in ("minecraft:chest", "minecraft:trapped_chest", "minecraft:furnace") and side:
                    b.face = way(side)
                else:
                    raise Cannot("%s is placed with meta %s, and build.py does not know which way a hand would have to put it" % (b.id, o["meta"]))
            if b.drawers and not b.face:
                b.face = way("north")               # (as the lab's own hand puts them)
        elif "put" in o or "use" in o:
            side = way(o["side"]) if o.get("side") else None
            hit = o.get("hit")
            self.acts.append({"do": "put" if "put" in o else "use", "at": at, "item": o.get("put") or o.get("use"), "count": o.get("count", 1), "side": side, "sneak": bool(o.get("sneak")), "finish": bool(o.get("finish")), "slot": o.get("slot"),
                              "toward": way(grid(o["side"], hit)) if hit and side else side})
        else:
            raise Cannot("the lab was told %s, and build.py knows no way to do that by hand" % json.dumps(o))

    def checked(self):
        """The acts made ready: which are done with a tool, and what each shows when it is done."""
        filled, again = Counter(), Counter()
        for b in self.blocks.values():
            if b.id == FAUCET and b.on not in ROUND:
                raise Cannot("the faucet at %s is to hang on a side of something: say which" % list(b.at))
        for a in self.acts:
            b = self.blocks.get(a["at"])
            if b is None:
                raise Cannot("%s is used at %s, where nothing stands" % (a["item"], list(a["at"])))
            a["tool"] = int(a["item"][len(TOOLS):]) if a["item"].startswith(TOOLS) else None
            if a["do"] == "put" and b.drawers:
                # A drawer takes what is used on its front: the upper half is one kind, the lower half the other.
                if b.known.get("kinds", 2) != 2 or filled[b.at] > 1:
                    raise Cannot("build.py fills only drawers for two kinds")
                a.update(do="use", side=b.face, toward=("up", "down")[filled[b.at]])
                filled[b.at] += 1
            elif a["do"] == "use" and not a["side"]:
                a["side"] = a["toward"] = "up"      # (what the lab does when it is told none)
            # What it shows, where it shows something; otherwise it is remembered that it was done.
            a["want"] = [["mDisableFilter", 0, 1]] if a["tool"] == SCREWDRIVER and a["sneak"] and b.out and a["side"] == b.face else []
            a["key"] = " ".join(map(str, (*a["at"], a["toward"] if a["slot"] is None else a["slot"], a["item"])))
            # (Told twice, it is done twice: a second click of a screwdriver sets a cover another step on.)
            again[a["key"]] += 1
            if again[a["key"]] > 1:
                a["key"] += " #%d" % again[a["key"]]
            # (A controller that finds itself out of repair turns itself off: what mends it is used before it is there.)
            ends = [c for c, o in self.blocks.items() if o.role == "controller"] if a["finish"] else []
            a["before"] = min(ends, key=lambda c: math.dist(c, a["at"])) if ends else None

    def shows(self, b):
        """All a block has to show in the end."""
        want = b.front()
        if b.gt and b.out:
            want = want + [["mFacing", ORD[b.out], 7]]
        if b.pipe:
            # (An end that is open at the edge of the module may be joined to a line later: it is nobody's fault.)
            want = want + [["mConnections", bits(self.held(b)), bits(s for s in SIDES if step(b.at, s) in self.blocks)]]
        if b.role == "controller":
            want = want + [["mMachine", 1, 1]] + ([["isAllowedToWork", 1, 1]] if b.known.get("hatches") else [])
        for a in self.acts:
            if a["at"] == b.at:
                want = want + a["want"]
        return want

    def held(self, b):
        """The sides a pipe is joined by to what is built here."""
        return {s for s in b.joins if step(b.at, s) in self.blocks}

    def joints(self):
        """Every joint, once: (the cell of a pipe, the side of it)."""
        out = set()
        for b in self.blocks.values():
            for s in self.held(b) if b.pipe else ():
                o = self.blocks[step(b.at, s)]
                if not (o.pipe and (o.at, OTHER[s]) in out):
                    out.add((b.at, s))
        return sorted(out)

    def spec(self):
        """What the check goes by."""
        cells = []
        for at, b in sorted(self.blocks.items(), key=lambda c: (c[0][1], c[0][2], c[0][0])):
            c = {"at": list(at), "is": b.id}
            want, once = self.shows(b), [a["key"] for a in self.acts if a["at"] == at and not a["want"]]
            c.update({k: v for k, v in (("want", want), ("once", once)) if v})
            cells.append(c)
        return {"cells": cells, "clear": [list(c) for c in self.clear]}


def grid(side, hit):
    """The side that a click at `hit` on `side` means to a tool (GTUtility.determineWrenchingSide)."""
    flat = [i for i in range(3) if not SIDES[side][i]]
    off = [(i, -1 if hit[i] < 0.25 else 1 if hit[i] >= 0.75 else 0) for i in flat]
    off = [(i, d) for i, d in off if d]
    if not off:
        return side
    if len(off) == 2:
        return OTHER[side]
    return next(s for s, v in SIDES.items() if v[off[0][0]] == off[0][1])


# ---------------------------------------------------------------------------------------------------- the ground

class Ground:
    """What was there before: level ground under the module and air over it, unless a survey says otherwise."""

    def __init__(self, floor, solid=None, unseen=()):
        self.floor, self.known, self.unseen = floor, solid, set(unseen)

    def solid(self, at):
        # (What nobody has seen is nobody's to walk through, look through or build in.)
        if at in self.unseen:
            return True
        if self.known is None or at not in self.known:
            return at[1] < self.floor
        return self.known[at] is not None

    def firm(self, at):
        """Whether a body may stand on it, or a block be put against it (nothing with a will of its own)."""
        if not self.solid(at) or at in self.unseen:
            return False
        k = self.known.get(at) if self.known else None
        return k is None or k.split("@")[0] not in LOOSE and not k.startswith((GT, "minecraft:chest", "minecraft:hopper", "minecraft:furnace", "StorageDrawers:"))


def survey(mod, site):
    """The lot as the agents have seen it, by the mod's `region`, which tells nothing that nobody has seen."""
    (x, y, z), (w, h, d) = site.corner, site.size
    box = [x - MARGIN - 1, y - 1, z - MARGIN - 1, x + w + MARGIN, y + h + OVER, z + d + MARGIN]
    a = mod("region", box=box)
    if not a.get("ok"):
        raise Cannot("the lot cannot be looked at: %s" % a.get("error"))
    b, kinds, cells = a["box"], a["kinds"], iter(a["cells"])
    solid, unseen = {}, set()
    for cx in range(b[0], b[3] + 1):
        for cz in range(b[2], b[5] + 1):
            for cy in range(b[1], b[4] + 1):
                k = kinds[next(cells)]
                if k == "unseen":
                    unseen.add((cx, cy, cz))
                solid[cx, cy, cz] = None if k in ("air", "unseen") or k.split("@")[0] in SWEPT else k
    return Ground(y, solid, unseen)


def unlooked(site, ground):
    """The cells of the lot, and of the ground under it, that no agent has ever seen."""
    y, floor = site.corner[1], set(site.floor)
    return sorted(c for c in ground.unseen if (c[0], c[2]) in floor and y - 1 <= c[1] < y + site.size[1])


def fits(site, ground):
    """What is wrong with the lot, in words; and the module's cells where something stands already."""
    wrong, stands = [], []
    y = site.corner[1]
    holes = [c for c in ((cx, y - 1, cz) for cx, cz in site.floor) if c not in ground.unseen and not ground.solid(c)]
    if holes:
        wrong.append("the ground is not level: nothing under %d cells (as %s)" % (len(holes), list(holes[0])))
    under = {}
    for cx, cz in site.floor:
        k = (ground.known or {}).get((cx, y - 1, cz))
        if k and k.split("@")[0] not in FIRM and not k.startswith(FIRM_TOO):
            under.setdefault(k, []).append([cx, y - 1, cz])
    for k, at in sorted(under.items()):
        loose = k.split("@")[0] in LOOSE
        wrong.append("the ground is %s under %d cells (as %s): %s" % (k, len(at), at[0], "that holds nothing up" if loose else "build.py does not know whether that is firm"))
    for c in sorted(set(site.blocks) | set(site.clear)):
        if c not in ground.unseen and ground.solid(c):
            if c in site.blocks:
                stands.append(c)
            else:
                wrong.append("%s stands at %s, which has to be kept clear" % (ground.known[c], list(c)))
    return wrong, stands


# ---------------------------------------------------------------------------------------------------- eye and arm

AT = (0.5, 0.15, 0.85)
JITTER = ((0, 0), (-SLACK, -SLACK), (-SLACK, SLACK), (SLACK, -SLACK), (SLACK, SLACK))


def cast(eye, to, reach, solid, target=None, box=None):
    """A line from an eye through a point: (the side of `target` it meets first, where, the cells it goes through), or
    None if it meets something else, or nothing within reach. Without `target`: the cells up to the point, all free."""
    way = [b - a for a, b in zip(eye, to)]
    long = math.sqrt(sum(v * v for v in way))
    way = [v / long for v in way]
    end = reach if target else long - 1e-4
    cell = [math.floor(e) for e in eye]
    turn = [1 if v > 0 else -1 for v in way]
    each = [abs(1 / v) if v else math.inf for v in way]
    nxt = [((c + (t > 0)) - e) / v if v else math.inf for c, t, e, v in zip(cell, turn, eye, way)]
    cells = []
    gone = 0.0
    while gone <= end:
        at = tuple(cell)
        if at == target:
            near, far, axis = -math.inf, math.inf, 0
            for i in range(3):
                lo, hi = at[i] + box[0][i], at[i] + box[1][i]
                if not way[i]:
                    if not lo <= eye[i] <= hi:
                        near = math.inf
                    continue
                a, b = sorted(((lo - eye[i]) / way[i], (hi - eye[i]) / way[i]))
                if a > near:
                    near, axis = a, i
                far = min(far, b)
            if near <= far and near > 0:
                if near > end:
                    return None
                side = next(s for s, v in SIDES.items() if v[axis] == -turn[axis])
                return side, [e + v * near for e, v in zip(eye, way)], cells
        elif solid(at):
            return None
        cells.append(at)
        i = nxt.index(min(nxt))
        gone = nxt[i]
        nxt[i] += each[i]
        cell[i] += turn[i]
    return None if target else (None, to, cells)


def in_view(eye, at, solid):
    """Whether the mod tells a body what the block at `at` shows (Sight.inView: the same points)."""
    return any(cast(eye, [at[0] + fx, at[1] + fy, at[2] + fz], math.inf, lambda c: c != at and solid(c)) for fx in VIEW for fy in VIEW for fz in VIEW)


def sight(eye, at, box, want, solid):
    """Where the mod's own `sight` (Agent.java) would click a side of a block: the same points in the same order."""
    for fy in AT:
        for fx in AT:
            for fz in AT:
                to = [at[i] + box[0][i] + (box[1][i] - box[0][i]) * f for i, f in enumerate((fx, fy, fz))]
                hit = cast(eye, to, ARM, solid, at, box)
                if hit and hit[0] == want:
                    return hit
    return None


VIEW = 0.5, 0.05, 0.95
FULL, THIN = ((0, 0, 0), (1, 1, 1)), ((0.375,) * 3, (0.625,) * 3)


def points(side, toward):
    """Where on a face a tool is to land to mean `toward`."""
    v, t = SIDES[side], SIDES[toward]
    mid = [0.5 + 0.5 * a for a in v]
    if toward == side:
        return [mid]
    if toward == OTHER[side]:
        i, j = (i for i in range(3) if not v[i])
        return [[c + (0.38 * a if k == i else 0.38 * b if k == j else 0) for k, c in enumerate(mid)] for a in (-1, 1) for b in (-1, 1)]
    return [[c + 0.38 * a for c, a in zip(mid, t)]]


class Room:
    """What stands at one moment of the building, and where a body can go in it."""

    def __init__(self, site, ground, blocks):
        self.site, self.ground, self.blocks = site, ground, blocks
        self._stands = None

    def solid(self, at):
        return at in self.blocks or self.ground.solid(at)

    def floor(self, at):
        b = self.blocks.get(at)
        return b.full if b else self.ground.firm(at)

    def stand(self, at):
        x, y, z = at
        return not self.solid(at) and not self.solid((x, y + 1, z)) and self.floor((x, y - 1, z)) and (x, y - 1, z) not in self.ground.unseen

    def stands(self):
        """The cells a body can walk to from outside the lot, and back from: a block up or down at a time, for a drop is no way out."""
        if self._stands is None:
            (x, y, z), (w, h, d) = self.site.corner, self.site.size
            x0, x1, z0, z1 = x - MARGIN, x + w + MARGIN, z - MARGIN, z + d + MARGIN
            todo = [(cx, y + up, cz) for cx in range(x0, x1) for cz in range(z0, z1) if cx in (x0, x1 - 1) or cz in (z0, z1 - 1) for up in (0, 1)]
            todo = [c for c in todo if self.stand(c)]
            seen = dict.fromkeys(todo)               # (each with the cell it is come to from)
            # (Round the module if there is a way round: a way through where blocks are to be holds up whoever puts them.)
            later, final = [], self.site.blocks
            while todo or later:
                if not todo:
                    todo, later = later, []
                    todo = [n for n, c in todo if n not in seen and not seen.update({n: c})]
                    continue
                cx, cy, cz = todo.pop(0)
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    for up in (1, 0, -1):
                        n = (cx + dx, cy + up, cz + dz)
                        if n in seen or not (x0 <= n[0] < x1 and z0 <= n[2] < z1) or not self.stand(n):
                            continue
                        high = (cx, cy + 2, cz) if up > 0 else (n[0], cy + 1, n[2])
                        if self.solid(high) or any(self.solid((n[0], k, n[2])) for k in range(n[1], cy)):
                            continue
                        if n in final or (n[0], n[1] + 1, n[2]) in final:
                            later.append((n, (cx, cy, cz)))
                            continue
                        seen[n] = cx, cy, cz
                        todo.append(n)
            self._stands = seen
        return self._stands

    def route(self, s):
        """The way of a body from outside the lot to a stand: the cells nobody is to build in before it is done, and what
        it walks on."""
        c, free, on = (self.column(s) or [s])[-1], set(), set()
        while c:
            free |= {c, step(c, "up")}
            on.add(step(c, "down"))
            last, c = c, self.stands()[c]
            # (A step up or down wants room for the head over the lower of the two.)
            if c and c[1] != last[1]:
                low = min(c, last, key=lambda s: s[1])
                free.add((low[0], low[1] + 2, low[2]))
        return free, on

    def about(self, at):
        """Stands from which a cell may be reached, the handiest first: two away, on its own height, inside the lot. After those
        on foot come those a body raises itself to: `place` and `goto` build a pillar underfoot of cobblestone carried."""
        (x, _, z), (w, _, d) = self.site.corner, self.site.size

        def far(s):
            out = max(x - s[0], s[0] - x - w + 1, z - s[2], s[2] - z - d + 1, 0)
            within = 2 if s in self.site.blocks or (s[0], s[1] + 1, s[2]) in self.site.blocks else 0
            return abs(math.hypot(s[0] - at[0], s[2] - at[2]) - 2) + 0.5 * abs(s[1] - at[1]) + 0.3 * out + within
        near = lambda s: math.dist((s[0], s[1] + EYE, s[2]), (at[0], at[1] + 0.5, at[2])) < ARM + 0.9
        ground = sorted((s for s in self.stands() if near(s)), key=lambda s: (far(s), s))
        high = {}
        for s in self.stands():
            # (Not from on top of the module: over a home of the agents' own the mod lets no pillar be raised but for `place`.)
            for up in range(1, HIGHEST + 1) if (s[0], s[2]) not in self.site.columns else ():
                c = (s[0], s[1] + up, s[2])
                if self.solid((c[0], c[1] + 1, c[2])):
                    break
                if near(c) and c not in self.stands():
                    high[c] = min(up, high.get(c, 99))
        return ground + sorted(high, key=lambda s: (high[s], far(s), s))

    def column(self, s):
        """The cells under a stand up in the air that a body fills to get there, and empties again after (cobblestone)."""
        x, y, z = s
        out = []
        while not self.solid((x, y - 1, z)):
            y -= 1
            out.append((x, y, z))
        return out

    @staticmethod
    def eyes(s):
        return [(s[0] + 0.5 + a, s[1] + EYE, s[2] + 0.5 + b) for a, b in JITTER]

    def put(self, b, to, s):
        """Whether `b` can be put down from the stand `s` by a click on its neighbour on the side `to`: the cells that must
        be free for it, or None. Its front comes out right from anywhere the body may stand in that cell."""
        x, y, z = s
        if b.at in (s, (x, y + 1, z)):
            return None
        other, face, free = step(b.at, to), OTHER[to], {s, (x, y + 1, z), b.at, *self.column(s)}
        if b.at in self.column(s):
            return None
        # (Most stands are ruled out at a glance: behind the face, or to the wrong side of what is to turn to it.)
        eye = self.eyes(s)[0]
        if sum((e - c - 0.5) * v for e, c, v in zip(eye, other, SIDES[face])) < 0.12:
            return None
        if b.face in ROUND:
            dx, dz = eye[0] - b.at[0] - 0.5, eye[2] - b.at[2] - 0.5
            if dx * SIDES[b.face][0] + dz * SIDES[b.face][2] < 0.5 * math.hypot(dx, dz):
                return None
        o = self.blocks.get(other)
        for eye in self.eyes(s):
            # (A pipe is thinner than its cell, by how much this does not ask: the thinnest and the thickest must both do.)
            for box in (FULL, THIN) if o and o.pipe else (FULL,):
                hit = sight(eye, other, box, face, self.solid)
                if hit is None:
                    return None
                look = [h - e for h, e in zip(hit[1], eye)]
                if b.face in ROUND:
                    level = math.hypot(look[0], look[2])
                    ahead = -sum(v * f for v, f in zip(look, SIDES[b.face]))
                    if abs(math.degrees(math.atan2(look[1], level))) > STEEP or ahead < level * 0.78:
                        return None
                free.update(hit[2])
        return free

    def click(self, at, toward, side, s):
        """Whether a click on `at` that means `toward` can be given from `s`: the cells that must be free for it, or None."""
        x, y, z = s
        for f in [side] if side else SIDES:
            for p in points(f, toward):
                p = [a + b for a, b in zip(p, at)]
                free = {s, (x, y + 1, z), *self.column(s)}
                for eye in self.eyes(s):
                    if sum((e - q) * v for e, q, v in zip(eye, p, SIDES[f])) < 0.05 or math.dist(eye, p) > ARM - 0.1:
                        break
                    hit = cast(eye, p, ARM, lambda c: c != at and self.solid(c))
                    if hit is None:
                        break
                    free.update(c for c in hit[2] if c != at)
                else:
                    return free
        return None


# ---------------------------------------------------------------------------------------------------- the order of it

class Step:
    """One thing a body does: `do` is its order to the routine `assemble`, `after` the steps that must be over before it."""

    def __init__(self, at, do, uses=None, tool=None):
        self.at, self.do, self.uses, self.tool = at, do, uses or {}, tool
        self.free, self.needs, self.after = set(), set(), set()
        self.before = None                          # the cell of a block that is put down only after it
        self.high = 0                               # how far a body raises itself for it


def tool(n):
    # (Worn, a tool of GregTech's has the number after its own.)
    return "%s%d|%s%d" % (TOOLS, n, TOOLS, n + 1)


def joining(b, o, to, site):
    """What a click that puts `b` against `o` (on its side `to`) does to pipes: True a joint that is wanted, False one that
    is not, None nothing. A pipe takes hold of what it is put against, and of a machine put against it."""
    if b.pipe:
        if to in b.joins:
            return True
        # (It takes hold of anything with a tank or an inventory; a wall has neither.)
        return None if o.full else False
    if o.pipe and b.gt:
        return OTHER[to] in o.joins
    return None


def sequence(site, ground, missing=None, joints=None, acts=None, turns=()):
    """The steps in an order that works, found backwards: from the whole build that block is taken away which a body could
    have put there last, again and again. What is taken away only opens the view, so this seldom runs into a corner."""
    blocks = site.blocks
    missing = set(blocks) if missing is None else set(missing)
    joints = site.joints() if joints is None else joints
    acts = site.acts if acts is None else acts
    ranks = {"controller": 9, "pipe": 1, "hopper": 2}

    def last(b):
        return (b.role == "controller", b.at[1], ranks.get(b.role, 0 if b.full else 3), b.at)

    left, back, made, turns = dict(blocks), [], set(), list(turns)  # (`made`: joints that the putting down makes)
    todo = sorted((blocks[c] for c in missing), key=last, reverse=True)
    # What is put on a side that another block then hides: that one comes after.
    hides = {}
    for a in acts:
        if a["side"] and step(a["at"], a["side"]) in blocks:
            hides.setdefault(a["at"], set()).add(step(a["at"], a["side"]))
    while todo:
        gone = {b.at for b in todo}
        got = next(((b, how) for b in todo if not hides.get(b.at, set()) & gone and (how := lay(site, ground, left, b, todo))), None)
        if got is None:
            raise Cannot("no body gets to put %s at %s, with what stands about it" % (todo[0].id, list(todo[0].at)))
        b, (to, ways, room) = got
        after = Room(site, ground, left)
        todo.remove(b)
        left = room.blocks
        s = Step(b.at, {"place": b.id, "at": list(b.at)}, {b.id: 1})
        o = blocks.get(step(b.at, to))
        s.do["from"] = [[ORD[OTHER[t]], list(c), len(room.column(c))] for t, c, _ in ways]
        roads = [after.route(w[1]) for w in ways]      # (as they are with the block there: it is the way back too)
        s.free, s.high = ways[0][2].union(*(r[0] for r in roads)), max(w[2] for w in s.do["from"])
        s.needs = {step(b.at, to)}.union(*(r[1] for r in roads)) & set(blocks)
        if o and joining(b, o, to, site):
            made |= {(b.at, to), (o.at, OTHER[to])}
        front = b.front()
        if b.face not in ("up", "down"):
            s.do.update({"want": front} if front else {})
        elif front:
            turns.append(b.at)
        back.append(s)
    order = back[::-1]
    place = {s.at: i for i, s in enumerate(order)}

    # The clicks: each as late as it can be done, for then most of the hands are free to place.
    clicks = []
    for at in turns:
        b = blocks[at]
        clicks.append((at, b.face, None, WRENCH, {"sneak": True} if b.out else {}, b.front(), {at}, {}))
    for at in sorted(missing | set(turns)):
        b = blocks[at]
        if b.gt and b.out:
            clicks.append(vent(b))
    for at, side in joints:
        if (at, side) not in made:
            on = 1 << ORD[side]
            now = [["mConnections", on if side in blocks[at].joins else 0, on]]
            clicks.append((at, side, None, blocks[at].tool(), {}, now, {at, step(at, side)}, {}))
    for a in acts:
        clicks.append(a)
    rooms, slots, limit = {}, [], {}
    for c in reversed(clicks):
        if isinstance(c, dict) and c["do"] == "put":
            s = Step(c["at"], {"put": c["item"], "count": c["count"], "at": list(c["at"]), "once": c["key"], **({} if c["slot"] is None else {"slot": c["slot"]})}, {c["item"]: c["count"]})
            s.needs = {c["at"]}
            slots.append((len(order), s))
            continue
        if isinstance(c, dict):
            at, toward, side, n = c["at"], c["toward"], c["side"], c["tool"]
            more, want, needs, uses = {"sneak": True} if c["sneak"] else {}, c["want"], {at}, {} if n else {c["item"]: c["count"]}
            if not want:
                more["once"] = c["key"]
            item = tool(n) if n in (WRENCH, SCREWDRIVER, CUTTER) else c["item"]
        else:
            at, toward, side, n, more, want, needs, uses = c
            item = tool(n)
        first = max([place[p] + 1 for p in needs if p in place] or [0])
        before = c["before"] if isinstance(c, dict) else None
        for t in range(min(limit.get(at, len(order)), place.get(before, len(order))), first - 1, -1):
            if t not in rooms:
                rooms[t] = Room(site, ground, {k: b for k, b in blocks.items() if place.get(k, -1) < t})
            room = rooms[t]
            # (A joint is the same from either of two pipes.)
            ends = [(at, toward, want)]
            if not isinstance(c, dict) and want[0][0] == "mConnections" and blocks[step(at, toward)].pipe:
                on = 1 << ORD[OTHER[toward]]
                ends.append((step(at, toward), OTHER[toward], [["mConnections", on if want[0][1] else 0, on]]))
            found = next(((e, s, free) for e in ends for s in room.about(e[0]) if (free := room.click(e[0], e[1], side, s))), None)
            if found:
                break
        else:
            raise Cannot("no body gets to use %s on %s so that it means %s" % (item.split("|")[0], list(at), toward))
        (end, way, show), stand, free = found
        s = Step(end, {"use": item, "at": list(end), "toward": ORD[way], "stand": list(stand), **({"side": ORD[side]} if side else {}), **more, **({"want": show} if show else {})}, uses, n)
        s.free, s.needs, s.high = free | room.route(stand)[0], needs | (room.route(stand)[1] & set(blocks)), len(room.column(stand))
        if s.high:
            s.do["high"] = s.high
        s.before = before
        slots.append((t, s))
        limit[at] = t
    slots.reverse()
    out = []
    for t in range(len(order) + 1):
        out += [s for u, s in slots if u == t] + order[t:t + 1]
    return ordered(out)


def vent(b):
    """A steam machine lets off, and any machine gives out, by the side a wrench is used toward."""
    return b.at, b.out, None, WRENCH, {}, [["mFacing", ORD[b.out], 7]], {b.at}, {}


def against(site, ground, blocks, b):
    """The sides on which `b` may be put against something: [(0 if that makes a joint that is wanted, else 1, side)]."""
    sides = []
    # (A hopper points at what it is put against.)
    for to in [b.to or b.on] if b.to or b.on else ("down", "north", "south", "west", "east", "up"):
        n = step(b.at, to)
        if n in blocks:
            j = joining(b, blocks[n], to, site)
            if j is not False:
                sides.append((0 if j else 1, to))
        elif ground.firm(n) and n not in ground.unseen:
            sides.append((1, to))
    return sides


def held_up(site, ground, blocks, todo):
    """Whether each block still to be put down has something to be put against, that itself has, down to the ground."""
    fast = {c for c in blocks if c not in todo}
    left = set(todo)
    while left:
        now = {c for c in left if any((n := step(c, to)) in fast or n not in blocks for _, to in against(site, ground, blocks, blocks[c]))}
        if not now:
            return False
        fast |= now
        left -= now
    return True


def lay(site, ground, left, b, todo):
    """How `b` could be the last block put down of those in `left`: (the side clicked, the ways to do it, the room), or None."""
    room = Room(site, ground, {k: v for k, v in left.items() if k != b.at})
    if not held_up(site, ground, room.blocks, {o.at for o in todo if o is not b}):
        return None
    sides, after = against(site, ground, room.blocks, b), Room(site, ground, left)
    ways = []
    for to in [t for _, t in sorted(sides, key=lambda s: s[0])]:
        # (Ways that make another joint, or none, are no stand-in for this one.)
        if ways and ways[0][0] != to and (b.pipe or b.gt):
            break
        for s in room.about(b.at):
            free = room.put(b, to, s)
            # (Nor does a body wall itself in.)
            if free and (room.column(s) or [s])[-1] in after.stands():
                ways.append((to, s, free))
                if len(ways) == 3:
                    return ways[0][0], ways, room
    return (ways[0][0], ways, room) if ways else None


def ordered(steps):
    """What must be over before what: a step comes after the blocks it needs, and before those that would stand in its way."""
    puts = {s.at: s for s in steps if "place" in s.do}
    place = {id(s): i for i, s in enumerate(steps)}
    for i, s in enumerate(steps):
        if s.before in puts:
            puts[s.before].after.add(s)
        for c in s.needs:
            if c in puts and puts[c] is not s:
                s.after.add(puts[c])
        for c in s.free:
            o = puts.get(c)
            if o and place[id(o)] > i:
                o.after.add(s)
    seen = {}
    for s in steps:
        if "place" not in s.do:
            if s.at in seen:
                s.after.add(seen[s.at])
            seen[s.at] = s
    return steps


# ---------------------------------------------------------------------------------------------------- cut into jobs

class Job:
    def __init__(self, level):
        self.level, self.steps, self.after = level, [], []

    def needs(self):
        out = Counter()
        for s in self.steps:
            out.update(s.uses)
        high = max(s.high for s in self.steps)
        if high:
            out[FILL] += high + 2                    # (to stand on; taken up again and brought back)
        return dict(out)

    def tools(self):
        return sorted({s.do["use"] for s in self.steps if s.tool})

    def box(self):
        cells = [s.at for s in self.steps]
        return [min(c[i] for c in cells) for i in range(3)] + [max(c[i] for c in cells) for i in range(3)]


def cut(steps, hands=4, spare=2, most=12, least=3):
    """Jobs that several bodies can do at once. Round by round: of what can be done by now, as many clumps as there are
    hands, begun far from each other and grown a step at a time, each waiting for nothing in a job that is not over.
    `spare`: how many of each tool there will be; jobs that want one go in as many rows."""
    rank = {id(s): i for i, s in enumerate(steps)}
    jobs, home, left, level = [], {}, list(steps), 0
    while left:
        new = []
        for clicks in (False, True):
            ready = [s for s in left if bool(s.tool) == clicks and all(a in home for a in s.after)]
            grown = []
            for _ in range(min(hands if not clicks else spare, math.ceil(len(ready) / least))):
                far = lambda s: min((math.dist(s.at, j.steps[0].at) for j in grown), default=0)
                seed = max(ready, key=lambda s: (far(s), -rank[id(s)]))
                ready.remove(seed)
                grown.append(Job(level))
                grown[-1].steps = [seed]
            taken, going = {s for j in grown for s in j.steps}, list(grown)
            while going:
                for job in list(going):
                    more = [s for s in left if s not in taken and bool(s.tool) == clicks and all(a in home or a in job.steps for a in s.after)]
                    if not more or len(job.steps) >= most:
                        going.remove(job)
                        continue
                    seed = job.steps[0].at
                    s = min(more, key=lambda s: (math.dist(s.at[::2], seed[::2]) + 0.5 * abs(s.at[1] - seed[1]), rank[id(s)]))
                    job.steps.append(s)
                    taken.add(s)
            new += grown
        for job in new:
            job.steps.sort(key=lambda s: rank[id(s)])
            home.update({s: job for s in job.steps})
        left = [s for s in left if s not in home]
        jobs += new
        level += 1
    for job in jobs:
        job.after = [j for j in jobs if any(home[a] is j for s in job.steps for a in s.after) and j is not job]
    rows = {}
    for job in jobs:
        for t in job.tools():
            row = rows.setdefault(t, [])
            if len(row) >= spare and row[-spare] not in job.after:
                job.after.append(row[-spare])
            row.append(job)
    return jobs


def lasts(jobs, hands):
    """Seconds till all is built by so many hands, reckoned: whoever is free takes the first job that waits for nothing."""
    cost = lambda s: PLACE if "place" in s.do else PUT if "put" in s.do else CLICK
    left, at, over, now = list(jobs), [], set(), 0
    while left or at:
        for j in [j for j in left if all(id(a) in over for a in j.after)][:hands - len(at)]:
            at.append((now + BETWEEN + TRIP + sum(map(cost, j.steps)), id(j)))
            left.remove(j)
        at.sort()
        now, done = at.pop(0)
        over.add(done)
    return now


def shared(steps, hands=6, spare=2):
    """`cut` in the way that is over soonest. (Small jobs let others begin, and cost a trip to the chests each: which counts
    for more hangs on the module.) Of ways as good as each other, the one of fewest jobs."""
    ways = [(lasts(j, hands), len(j), i, j) for i, (m, l) in enumerate((m, l) for m in MOST for l in LEAST) for j in [cut(steps, hands, spare, m, l)]]
    ways = [w for w in ways if w[1] <= JOBS] or ways[:1]
    best = min(w[0] for w in ways)
    return min((w for w in ways if w[0] <= 1.03 * best), key=lambda w: w[1:3])[3]


def lent(jobs, spare=2):
    """The tools the jobs want of the chests, as new: as many as are used at once."""
    n = Counter(t for j in jobs for t in j.tools())
    return {t.split("|")[0]: min(spare, c) for t, c in n.items()}


def materials(jobs, spare=2):
    out = Counter()
    for j in jobs:
        out.update(j.needs())
    return {**out, **lent(jobs, spare)}


# ---------------------------------------------------------------------------------------------------- what a check found

def amends(site, found):
    """From what the check found to what is to be done: the arguments of `sequence`, and what only a person or an LLM can see to."""
    cells = {tuple(m["at"]) for m in found.get("missing", ())}
    joints, turns, acts, hand = set(), [], [], ["%s is in the way at %s: it is to be kept clear" % (w["id"], w["at"]) for w in found.get("clear", ())]
    formed = []
    for j in site.joints():
        if {j[0], step(*j)} & cells:
            joints.add(j)
    for w in found.get("wrong", ()):
        at = tuple(w["at"])
        b = site.blocks[at]
        if "is" in w:
            hand.append("%s stands at %s, where %s belongs: agents break nothing that somebody put there" % (w["is"], list(at), b.id))
            continue
        for key, want, care, got in w.get("shows", ()):
            if key == "mConnections":
                for s in SIDES:
                    if (got ^ want) & care & 1 << ORD[s] and step(at, s) not in cells and (step(at, s), OTHER[s]) not in joints:
                        joints.add((at, s))
            elif key == "mDisableFilter":
                acts += [a for a in site.acts if a["at"] == at and a["want"] and a not in acts]
            elif key == "mMachine":
                formed.append("%s at %s is not whole" % (b.id, list(at)))
            elif key == "isAllowedToWork":
                formed.append("%s at %s has turned itself off: mend what is wrong with it, then click it once with a soft mallet" % (b.id, list(at)))
            elif key in ("meta", "Dir", "Direction"):
                hand.append("%s at %s looks the wrong way: take it up and put it again" % (b.id, list(at)))
            elif at not in turns:
                turns.append(at)
        acts += [a for a in site.acts if a["key"] in w.get("once", ()) and a not in acts]
    acts += [a for a in site.acts if a["at"] in cells and a not in acts]
    acts.sort(key=site.acts.index)
    # (A machine turned to its front gives out behind it: `sequence` sees to the vent of each one it turns.)
    wrong = {k[0] for w in found.get("wrong", ()) for k in w.get("shows", ())}
    if formed and not (cells or joints or turns or hand or wrong - {"mMachine", "isAllowedToWork"}):
        hand += formed
    return {"missing": cells, "joints": sorted(joints), "acts": acts, "turns": turns}, hand


# ---------------------------------------------------------------------------------------------------- the board

GOING = ("open", "taken", "blocked")


def words(jobs, hands):
    """The plan as a person reads it."""
    out = ["materials: " + ", ".join("%d %s" % (n, k) for k, n in sorted(materials(jobs).items()))]
    for i, j in enumerate(jobs, 1):
        out.append("%2d. %d to put, %d clicks, from %s to %s%s" % (
            i, sum("place" in s.do for s in j.steps), sum("place" not in s.do for s in j.steps), j.box()[:3], j.box()[3:], "; after " + ", ".join(str(jobs.index(a) + 1) for a in j.after) if j.after else ""))
    wide = Counter(j.level for j in jobs)
    out.append("%d jobs in %d rounds, up to %d at once; about %d s for %d agents once the materials are there" % (len(jobs), len(wide), min(hands, max(wide.values() or [0])), lasts(jobs, hands), hands))
    return "\n".join(out)


class Crew:
    """The board, by way of the scheduler's own code: its lock, its base, its line to the mod and the runner."""

    def __init__(self, sched, runner):
        self.sched, self.runner = sched, runner

    def of(self, site):
        return [j for j in self.sched.jobs() if (j.get("data") or {}).get("site") == site.key]

    def store(self):
        base = self.sched.world.config()["base"]
        if not base:
            raise Cannot("nobody has said where the chests are: python -m scheduler base X Y Z")
        return base

    def check(self, site, after=(), urgency=0):
        """The looks at it: one job, or several, each at its own stretch of the lot's longer side, for a big module or for what
        is too much to tell in one. Those of one time carry one number."""
        spec, parts, batch = site.spec(), [], int(self.sched.clock() * 1000)
        cells, long = spec["cells"], 0 if site.size[0] >= site.size[2] else 2
        each = math.ceil(len(cells) / min(LOOKS, math.ceil(len(cells) / LOOK)))
        along = sorted(cells, key=lambda c: c["at"][long])
        for i in range(0, len(along), each):
            parts.append([])
            for c in sorted(along[i:i + each], key=cells.index):
                if len(json.dumps(parts[-1])) > FEW:
                    parts.append([])
                parts[-1].append(c)
        out = []
        for i, cells in enumerate(parts, 1):
            box = [f(c["at"][k] for c in cells) for f in (min, max) for k in range(3)]
            out.append(self.sched.post(goal="Check what stands of %s%s" % (site.name, ", part %d of %d" % (i, len(parts)) if parts[1:] else ""), done="every block is there, faces its way and is joined",
                                       routine="look_over", args={"site": site.key, "cells": cells, "clear": spec["clear"] if i == 1 else []}, team="building", at=box[:3], area=box,
                                       data={"site": site.key, "part": "check", "batch": batch, "after": list(after), "urgency": urgency}))
        return out

    def found(self, looks):
        """What the looks of one time had to say, together: the runner keeps it with the runs. None if any of it is lost."""
        said = {r.get("job"): r["result"] for r in self.runner.order("runs").get("runs", ()) if (r.get("result") or {}).get("checked")}
        if not looks or any(j["id"] not in said for j in looks):
            return None
        return {k: [x for j in looks for x in said[j["id"]].get(k, ())] for k in ("missing", "wrong", "clear", "unseen")}

    def post(self, site, jobs, urgency=0, spare=2):
        """The materials first, as a goal of their own that the jobs use up; then the jobs; then the check."""
        store, ids, out = self.store(), {}, []
        needs = materials(jobs, spare)
        data = {"site": site.key, "urgency": urgency}
        lots = [{}]
        for k, n in sorted(needs.items()):
            if len(json.dumps(lots[-1])) > 1500:     # (The mod keeps 2000 characters of data with a job.)
                lots.append({})
            lots[-1][k] = n
        for some in lots:
            out.append(self.sched.post(goal="Materials for %s" % site.name, done="all in the chests", team="building", data={**data, "part": "materials", "needs": some, "lay": True}))
        goods = [j["id"] for j in out]
        for i, j in enumerate(jobs, 1):
            args = {"steps": [s.do for s in j.steps], "store": store, **({"tools": j.tools()} if j.tools() else {})}
            puts = Counter(k for s in j.steps for k in s.uses)
            job = self.sched.post(goal=("Build %s, part %d of %d" % (site.name, i, len(jobs)))[:200], done="its blocks stand and face their way", routine="assemble", args=args, team="building",
                                  items=(", ".join("%d %s" % (n, k) for k, n in puts.items()) or "tools")[:300], at=list(j.steps[0].at), area=j.box(),
                                  data={**data, "part": "build", "needs": j.needs(), "after": goods + [ids[id(a)] for a in j.after]})
            ids[id(j)] = job["id"]
            out.append(job)
        # (A job is over only when all it waited for is: the last ones will do.)
        waited = {id(a) for j in jobs for a in j.after}
        return out + self.check(site, [ids[id(j)] for j in jobs if id(j) not in waited], urgency)


def read(name):
    if name.startswith("base"):
        return lib.base(name)
    if name not in {m.stem for m in HERE.glob("*.yaml")} - {"facts"}:
        raise Cannot("no module is called " + name)
    return lib.Module(name)


def untested(module, only=None):
    """What of it has not passed in the lab. A base's lines pass with the base: no lot's own tests ask anything of them."""
    lots = {w.upper() for w in only or ()}
    parts = [module] if not lots or "LINES" in lots else []
    parts += [module.lots[w] for w in sorted(lots) if w in module.lots]
    return [m.name for m in parts if str(m.raw["status"]) != "passed"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("plan", "post", "check"))
    ap.add_argument("module")
    ap.add_argument("--at", type=int, nargs=3, required=True, metavar=("X", "Y", "Z"))
    ap.add_argument("--south", default="south", choices=ROUND)
    ap.add_argument("--only", nargs="+", help="of a base: these lots (NW NE SW SE) or its lines")
    ap.add_argument("--hands", type=int, help="how many agents are to build at once, at the most (all there are; `plan`, which asks no server, takes 16)")
    ap.add_argument("--tools", type=int, default=2, help="how many wrenches (and the like) to have made, at the most")
    ap.add_argument("--urgency", type=float, default=0)
    ap.add_argument("--untested", action="store_true", help="also a module that has not passed in the lab")
    ap.add_argument("--held", nargs="+", default=[], metavar="ID", help="goals that hold what this is built of (a milestone, `want --keep`): released as the jobs that use it are posted")
    ap.add_argument("--anyway", action="store_true", help="though the lot is not clear and level")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, help="the mod's control port on the server meant; `post` and `check` guess none")
    ap.add_argument("--runner-port", type=int)
    ap.add_argument("--token", default=os.environ.get("GTNH_TOKEN") or os.environ.get("GTNH_AGENTS_TOKEN", ""))
    ap.add_argument("--dir", help="the world's directory (brain/worlds/<host>-<port>)")
    a = ap.parse_args(argv)
    if a.command != "plan" and a.port is None:
        ap.error("say --port: which server's agents are to do it")
    module = read(a.module)
    wrong = module.check()
    if wrong:
        raise Cannot("%s breaks the rules: %s" % (a.module, "; ".join(wrong[:3])))
    site = Site(module, a.at, a.south, a.only)
    if a.command == "plan":
        a.hands = a.hands or 16
        print(words(shared(sequence(site, Ground(a.at[1])), a.hands, a.tools), a.hands))
        return 0
    if a.command == "post" and not a.untested and (new := untested(module, a.only)):
        raise Cannot("%s has not passed in the lab: have engineering test it, or say --untested" % ", ".join(new))
    from scheduler.dispatch import Scheduler
    from scheduler.world import Mod, Runner, World
    world = World(a.dir or HERE.parent / "brain" / "worlds" / ("%s-%d" % (a.host, a.port)))
    sched = Scheduler(Mod(host=a.host, port=a.port, token=a.token), world)
    crew = Crew(sched, Runner(a.runner_port or a.port + 2000, a.host, a.token))
    with world.lock():
        for line in run(a, site, crew, sched.mod):
            print(line)
    return 0


def run(a, site, crew, mod):
    mine = crew.of(site)
    checks = [j for j in mine if j["data"].get("part") == "check"]
    busy = [j for j in mine if j["status"] in GOING and not (j["status"] == "blocked" and j in checks)]
    if busy:
        raise Cannot("it is still being built: " + ", ".join("%s (%s)" % (j["id"], j["status"]) for j in busy[:8]))
    over = [j for j in checks if j["status"] == "blocked"]
    drop = lambda: [crew.sched.post(id=j["id"], status="dropped", note="a new one has been posted") for j in over]
    names = lambda js: ", ".join(j["id"] for j in js)
    if a.command == "check":
        drop()
        yield "%s: the look at it" % names(crew.check(site, urgency=a.urgency))
        return
    ground = survey(mod, site)
    if dark := unlooked(site, ground):
        raise Cannot("nobody has seen %d of the lot's cells (as %s): send somebody there to look first" % (len(dark), list(dark[0])))
    wrong, stands = fits(site, ground)
    if wrong and not a.anyway:
        raise Cannot("the lot is not ready:\n  " + "\n  ".join(wrong[:8]))
    todo = {}
    if stands:
        last = max((j["data"].get("batch", 0) for j in checks if j["status"] in ("done", "blocked")), default=None)
        looks = [j for j in checks if j["data"].get("batch", 0) == last]
        found = crew.found(looks)
        if found is None or not over and len(stands) < len(site.blocks):
            drop()
            yield "something stands there already, so it is looked at first: %s. Give this again when that is over." % names(crew.check(site, urgency=a.urgency))
            return
        if found["unseen"]:
            yield "nobody has had these in sight since they were walled in: " + ", ".join(map(str, found["unseen"]))
        if not over:
            yield "%s found it whole%s. `check` has it looked at again." % (names(looks), ", but for those that nobody saw" if found["unseen"] else "")
            return
        todo, hand = amends(site, found)
        for w in hand:
            yield "not for the agents: " + w
        if not any(todo.values()):
            yield "nothing of it is for the agents to do"
            return
    # (What is built already is the module's own, and what is missing is reckoned as free.)
    for c in site.blocks:
        if ground.known is not None:
            ground.known[c] = None
    hands = a.hands or max(1, sum(b.get("alive", True) for b in mod("agents").get("agents", ())))
    jobs = shared(sequence(site, ground, **todo), hands, a.tools)
    # (Held by the goal and wanted by the jobs, it would all be made twice over.)
    held = {j["id"]: j for j in crew.sched.jobs() if j["id"] in a.held}
    if lost := set(a.held) - set(held):
        raise Cannot("no goal %s is on the board" % ", ".join(sorted(lost)))
    if early := [i for i, j in held.items() if not (j.get("data") or {}).get("keep") or j.get("routine")]:
        raise Cannot("%s holds nothing till it is released" % ", ".join(early))
    for i in held:
        crew.sched.post(id=i, status="done", note="released: used to build %s" % site.name)
    out = crew.post(site, jobs, a.urgency, a.tools)
    drop()
    yield words(jobs, hands)
    of = lambda part: names(j for j in out if j["data"]["part"] == part)
    yield "materials %s, building %s, check %s; nobody need release anything" % (of("materials"), of("build"), of("check"))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Cannot as e:
        sys.exit("error: %s" % e)
    except Exception as e:
        if type(e).__name__ != "Down":
            raise
        sys.exit("error: %s" % e)
