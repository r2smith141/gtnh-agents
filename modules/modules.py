#!/usr/bin/env python3
"""The building modules: read, checked, and written out as orders the lab takes.

    modules/modules.py                 check every module and the base, and tell their rates
    modules/modules.py show NAME       a module's orders and materials
    modules/modules.py write           write lab/NAME.json for each: what tests/modules.py sends to the lab

Needs PyYAML (pip install pyyaml) and nothing of the game. What it can say is that a build fits the rules read from
source (facts.yaml). Whether the game agrees, only the lab says.
"""
import json
import math
import sys
from collections import Counter, deque
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("modules.py needs PyYAML: pip install pyyaml")

HERE = Path(__file__).resolve().parent
SIDES = {"down": (0, -1, 0), "up": (0, 1, 0), "north": (0, 0, -1), "south": (0, 0, 1), "west": (-1, 0, 0), "east": (1, 0, 0)}
OTHER = {"down": "up", "up": "down", "north": "south", "south": "north", "west": "east", "east": "west"}
# The way a hopper or a chest is turned, as the game keeps it.
META = {"down": 0, "north": 2, "south": 3, "west": 4, "east": 5}

# A chunk is four lots about a corridor two wide. Every type of line has its height there, and a port its line's height.
LOT = (8, 7)
HIGH = 8
CORRIDOR = (7, 8)
LINE = {"steam": 0, "item": 1, "power": 2, "fluid": 3}


def height(what):
    """The height of a port or a line. Steam may also go by the items' height, with `high`, where four lines pass one another."""
    return LINE["item"] if what.get("high") and what["type"] == "steam" else LINE[what["type"]]

LOTS = {"NW": (0, "north"), "NE": (8, "north"), "SW": (0, "south"), "SE": (8, "south")}
# The next chunk to the east has the same lots, and the corridor goes on into it.
LOTS.update({k + "2": (x + 16, row) for k, (x, row) in list(LOTS.items())})
PLOT = 32
PUMP = "gregtech:gt.metaitem.01@32610"
SCREWDRIVER = "gregtech:gt.metatool.01@22"
WORDS = ("place", "put", "fluid", "take", "use", "eu", "rain")


def read(name):
    with open(HERE / (name + ".yaml"), encoding="utf8") as f:
        return yaml.safe_load(f)


FACTS = read("facts")
KINDS, MACHINE, RECIPES = FACTS["kinds"], FACTS["steam_machine"], FACTS["recipes"]


def step(at, side):
    return tuple(a + b for a, b in zip(at, SIDES[side]))


def box(o):
    a, b = o["at"], o.get("to", o["at"])
    return [(x, y, z) for y in range(min(a[1], b[1]), max(a[1], b[1]) + 1) for z in range(min(a[2], b[2]), max(a[2], b[2]) + 1) for x in range(min(a[0], b[0]), max(a[0], b[0]) + 1)]


def flat(steps):
    """Steps with the lists that a YAML alias brings in laid out among them."""
    out = []
    for s in steps:
        out += flat(s) if isinstance(s, list) else [s]
    return out


def heights(cells):
    """The highest block of each column. All that a module is made of keeps the rain off what is under it, pipes and cables too:
    they are of materials that block movement."""
    out = {}
    for x, y, z in cells:
        out[x, z] = max(y, out.get((x, z), y))
    return out


def sheltered(cells):
    """How high a block has to stand in each column to keep these cells out of the rain, by BaseMetaTileEntity.isRainExposed:
    one over it, and on each of the four sides one no lower than itself."""
    out = {}
    for x, y, z in cells:
        for c, high in (((x, z), y + 1), ((x + 1, z), y), ((x - 1, z), y), ((x, z + 1), y), ((x, z - 1), y)):
            out[c] = max(high, out.get(c, 0))
    return out


def rained_on(at, tops):
    return any(tops.get(c, -1) < high for c, high in sheltered([at]).items())


def turned(side):
    return side if side in ("up", "down") else OTHER[side]


class Module:
    def __init__(self, name, raw=None):
        self.raw = raw or read(name)
        self.name, self.size, self.wrong = self.raw["name"], tuple(self.raw["size"]), []
        self.legend = self.raw["legend"]
        self.cells = {}
        self.draw()

    def bad(self, words):
        self.wrong.append(words)

    def draw(self):
        w, h, d = self.size
        layers = self.raw["layers"]
        if len(layers) != h:
            self.bad("size says %d high, the map has %d layers" % (h, len(layers)))
        for y, layer in enumerate(layers):
            if len(layer) != d or any(len(row) != w for row in layer):
                self.bad("layer %d is not %d by %d" % (y, w, d))
                continue
            for z, row in enumerate(layer):
                for x, c in enumerate(row):
                    if c == ".":
                        continue
                    if c not in self.legend:
                        self.bad("no %r in the legend (at %s)" % (c, [x, y, z]))
                        continue
                    self.cells[x, y, z] = c

    def kind(self, at):
        c = self.cells.get(tuple(at))
        return KINDS[self.legend[c]["is"]] if c else None

    def role(self, at):
        k = self.kind(at)
        return k["role"] if k else None

    def holds(self, at):
        """The sides a pipe holds to: its own kind of line, and what its legend entry says it joins."""
        me, out = self.legend[self.cells[at]], []
        for side in SIDES:
            c = self.cells.get(step(at, side))
            if c and (c in me["joins"] or (self.role(step(at, side)) == "pipe" and self.kind(step(at, side))["net"] == self.kind(at)["net"])):
                out.append(side)
        return out

    # ------------------------------------------------------------------------------------------------ the rules

    def check(self):
        for c, e in self.legend.items():
            if e["is"] not in KINDS:
                self.bad("%s: facts.yaml has no %r" % (c, e["is"]))
            elif c not in self.cells.values():
                self.bad("%s is in the legend and not in the map" % c)
        if self.wrong:
            return self.wrong
        if self.size[0] > LOT[0] or self.size[2] > LOT[1] or self.size[1] > HIGH:
            self.bad("%s does not fit a lot of %d by %d, %d high" % (list(self.size), LOT[0], LOT[1], HIGH))
        for at in self.cells:
            getattr(self, "check_" + self.role(at), lambda at: None)(at)
        self.check_clear()
        self.check_roof()
        self.check_ports()
        self.check_steam()
        self.check_power()
        self.check_short()
        self.check_overflow()
        self.check_setup()
        if "site" in self.raw and self.smoke() * self.raw["site"]["to_a_chunk"] > FACTS["smoke"]["clear"]:
            self.bad("site: %d to a chunk give %d a second, too much for one chunk" % (self.raw["site"]["to_a_chunk"], self.smoke() * self.raw["site"]["to_a_chunk"]))
        for t in self.raw.get("tests", []):
            self.check_test(t)
        if not self.raw.get("tests"):
            self.bad("a module has at least one test")
        return self.wrong

    def check_faucet(self, at):
        """It hangs on a tank and pours downward. A GregTech machine takes a fluid by every side but its front."""
        if self.role(step(at, self.legend[self.cells[at]]["hangs"])) != "tank":
            self.bad("the faucet at %s hangs on no tank" % list(at))
        if self.role(step(at, "down")) not in ("electric_machine", "tank"):
            self.bad("the faucet at %s pours into nothing" % list(at))

    def check_boiler(self, at):
        if self.legend[self.cells[at]]["facing"] in ("up", "down"):
            self.bad("a boiler's front is a wall side")
        if not any(self.role(step(at, s)) == "pipe" and OTHER[s] in self.holds(step(at, s)) for s in SIDES):
            self.bad("the boiler at %s gives its steam to no pipe" % list(at))

    def check_steam_machine(self, at):
        e = self.legend[self.cells[at]]
        if e["vent"] == e["facing"]:
            self.bad("the machine at %s cannot vent by its front" % list(at))
        v = step(at, e["vent"])
        if v in self.cells:
            self.bad("the vent of the machine at %s is shut by what stands at %s" % (list(at), list(v)))
        elif not self.inside(v):
            self.bad("the vent of the machine at %s is outside the module, where anything may be put" % list(at))
        elif v not in self.clear():
            self.bad("keep_clear leaves out %s, where the machine at %s vents" % (list(v), list(at)))
        if not any(self.role(step(at, s)) == "pipe" and self.kind(step(at, s))["net"] == "steam" for s in SIDES if s != e["facing"]):
            self.bad("no steam comes to the machine at %s" % list(at))

    def check_pipe(self, at):
        for side in self.holds(at):
            to = step(at, side)
            net, front = self.kind(at)["net"], self.legend[self.cells[to]].get("facing") == OTHER[side]
            if self.role(to) in ("steam_machine", "boiler", "turbine") and net == "steam" and front:
                self.bad("the pipe at %s holds to the front of the machine at %s, which neither gives nor takes steam" % (list(at), list(to)))
            if self.role(to) == "electric_machine" and front:
                self.bad("the cable at %s holds to the front of the machine at %s, which takes no power" % (list(at), list(to)))
            if self.kind(to).get("hatch") == "energy" and not front:
                self.bad("the cable at %s holds to a side of the energy hatch at %s, which takes power only by its front" % (list(at), list(to)))
            if self.role(to) == "boiler" and side == "up":
                self.bad("the pipe at %s is under a boiler, which gives no steam downward" % list(at))
            if self.kind(to).get("hand_only") and self.kind(at)["net"] == "item":
                self.bad("the item pipe at %s holds to what takes things only by hand" % list(at))

    def check_electric_machine(self, at):
        if not self.fed(at):
            self.bad("no power comes to the machine at %s" % list(at))

    def check_turbine(self, at):
        front = self.legend[self.cells[at]]["facing"]
        if not any(self.role(step(at, s)) == "pipe" and self.kind(step(at, s))["net"] == "steam" and OTHER[s] in self.holds(step(at, s)) for s in SIDES if s != front):
            self.bad("no steam comes to the turbine at %s" % list(at))
        if not self.gives(at):
            self.bad("the turbine at %s gives its power by its front, and nothing there takes it" % list(at))

    def check_buffer(self, at):
        if not self.gives(at):
            self.bad("the battery buffer at %s gives its power by its front, and nothing there takes it" % list(at))
        if not self.fed(at):
            self.bad("no power comes to the battery buffer at %s" % list(at))
        if not any(tuple(s["at"]) == at and "put" in s for s in self.raw.get("setup", [])):
            self.bad("the battery buffer at %s has no battery in setup, and gives nothing without one" % list(at))

    def check_hatch(self, at):
        """A hatch works by its front, so that must be free, or be where its power comes from."""
        k, e = self.kind(at), self.legend[self.cells[at]]
        front = step(at, e["facing"])
        if k["hatch"] == "energy":
            if not self.fed(at):
                self.bad("no power comes to the front of the energy hatch at %s" % list(at))
        elif self.lets_in(at, e["facing"]) and any(s.get("use") == PUMP and tuple(s["at"]) == front and s["side"] == OTHER[e["facing"]] for s in self.raw.get("setup", [])):
            pass            # what stands there pumps into it
        elif self.role(front) == "pipe" and self.kind(front)["net"] in ("steam", "water") and OTHER[e["facing"]] in self.holds(front) and k["hatch"] in ("steam in", "fluid in", "fluid out"):
            pass            # and so does a pipe that holds to it
        elif any(p["by"] == "pipe" and tuple(p["at"]) == at and p["face"] == e["facing"] for p in self.raw["ports"]):
            pass            # it meets the base's line itself
        elif front in self.cells:
            self.bad("the hatch at %s is shut by what stands at %s" % (list(at), list(front)))
        elif front not in self.clear():
            self.bad("keep_clear leaves out %s, in front of the hatch at %s" % (list(front), list(at)))
        if not any(self.role(step(at, s)) in ("casing", "controller") for s in SIDES):
            self.bad("the hatch at %s is part of no multiblock" % list(at))

    def takes_power(self, at, side):
        """Whether what stands here takes power by that side."""
        role, front = self.role(at), self.cells.get(at) and self.legend[self.cells[at]].get("facing")
        if role == "hatch":
            return self.kind(at)["hatch"] == "energy" and side == front
        return role in ("electric_machine", "buffer") and side != front

    def gives(self, at):
        """A turbine's or a buffer's front meets a cable that holds to it, or what takes power there."""
        side = self.legend[self.cells[at]]["facing"]
        to = step(at, side)
        if self.role(to) == "pipe":
            return self.kind(to)["net"] == "power" and OTHER[side] in self.holds(to)
        return self.takes_power(to, OTHER[side])

    def fed(self, at):
        """A cable holds to a side that takes power, or a turbine or a buffer has its front there."""
        for s in SIDES:
            to = step(at, s)
            if not self.takes_power(at, s) or to not in self.cells:
                continue
            if self.role(to) == "pipe" and self.kind(to)["net"] == "power" and OTHER[s] in self.holds(to):
                return True
            if self.role(to) in ("turbine", "buffer") and self.legend[self.cells[to]]["facing"] == OTHER[s]:
                return True
        return False

    def check_hopper(self, at):
        way = self.legend[self.cells[at]]["to"]
        if way == "up":
            self.bad("a hopper does not point up")
            return
        for what, side in (("into", way), ("out of", "up")):
            to = step(at, side)
            if to not in self.cells:
                if what == "into":
                    self.bad("the hopper at %s points at nothing" % list(at))
                continue
            k, e = self.kind(to), self.legend[self.cells[to]]
            if k.get("hand_only"):
                self.bad("the hopper at %s would move things %s what is served only by hand, at %s" % (list(at), what, list(to)))
            elif k["role"] == "steam_machine" and OTHER[side] in (e["facing"], e["vent"]):
                self.bad("the hopper at %s meets the front or the vent of the machine at %s" % (list(at), list(to)))
            elif k["role"] == "pipe" and k["net"] == "item" and OTHER[side] not in self.holds(to):
                self.bad("the pipe at %s does not hold to the hopper at %s, and takes nothing from it" % (list(to), list(at)))
            elif k["role"] in ("casing", "boiler") or k["role"] == "pipe" and k["net"] != "item":
                self.bad("the hopper at %s has no use for what stands at %s" % (list(at), list(to)))

    def check_store(self, at):
        if self.kind(at)["id"] == "minecraft:chest":
            if self.role(step(at, "up")):
                self.bad("the chest at %s does not open under a block" % list(at))
            if any(self.kind(step(at, s)) is self.kind(at) for s in ("east", "south")):
                self.bad("the chest at %s would join its neighbour into a double one" % list(at))

    def check_controller(self, at):
        """The pattern set about the controller, its front the way the controller faces."""
        k, front = self.kind(at), self.legend[self.cells[at]]["facing"]
        pattern = k["structure"]
        cy, cz, cx = next((y, z, x) for y, l in enumerate(pattern) for z, r in enumerate(l) for x, c in enumerate(r) if c == "C")
        # (Rows go from the front back, columns either way: the pattern is the same from both sides.)
        back = SIDES[OTHER[front]]
        side, found = (-back[2], 0, back[0]), []
        for y, layer in enumerate(pattern):
            for z, row in enumerate(layer):
                for x, c in enumerate(row):
                    p = tuple(at[i] + back[i] * (z - cz) + side[i] * (x - cx) + (y - cy if i == 1 else 0) for i in range(3))
                    is_ = self.legend[self.cells[p]]["is"] if p in self.cells else None
                    want = {"C": [self.legend[self.cells[at]]["is"]]}.get(c) or k.get("walls", {}).get(c) or [None]
                    if is_ not in want:
                        self.bad("the %s at %s wants %s at %s and finds %s" % (k.get("called", "furnace"), list(at), " or ".join(w or "nothing" for w in want), list(p), is_ or "nothing"))
                    elif is_ and KINDS[is_]["role"] == "hatch":
                        found.append(KINDS[is_]["hatch"])
        if not k.get("hatches"):
            return
        wanted, runs = list(k["hatches"]), [r["recipe"] for r in self.raw.get("runs", []) if tuple(r["at"]) == at]
        if not runs:
            self.bad("the %s at %s has no run, so nobody can tell what hatches it wants" % (k["called"], list(at)))
        # (A gas or another fluid goes in and out by hatches of its own, so which it wants hangs on what it makes.)
        for r in runs:
            for way, hatch in (("takes", "fluid in"), ("gives", "fluid out")):
                things = RECIPES[r].get(way, {})
                odd = [t for t, n in things.items() if n > 64 and t not in FACTS["fluids"]]
                if odd:
                    self.bad("%d %s in %s is more than a stack: name it under fluids in facts.yaml" % (things[odd[0]], odd[0], r))
                if hatch not in wanted and any(t in FACTS["fluids"] for t in things):
                    wanted.append(hatch)
        for h in wanted:
            if h not in found:
                self.bad("the %s at %s has no hatch for %s" % (k["called"], list(at), h))

    def inside(self, at):
        return all(0 <= a < s for a, s in zip(at, self.size))

    def clear(self):
        return {c for o in self.raw.get("keep_clear", []) for c in box(o)}

    def check_clear(self):
        for c in sorted(self.clear()):
            if c in self.cells:
                self.bad("keep_clear has %s, where a block stands" % list(c))
            if not self.inside(c):
                self.bad("keep_clear has %s, outside the module" % list(c))

    def check_ports(self):
        names = [p["name"] for p in self.raw["ports"]]
        for n in {n for n in names if names.count(n) > 1}:
            self.bad("two ports are called " + n)
        handy = {c for p in self.raw["ports"] if p["by"] == "hand" for c in box(p)}
        for at in self.cells:
            if self.kind(at).get("hand_only") and at not in handy:
                self.bad("%s is served only by hand and no port by hand has it" % list(at))
        for p in self.raw["ports"]:
            if p["type"] not in LINE:
                self.bad("port %s: no line carries %s" % (p["name"], p["type"]))
                continue
            for at in box(p):
                r = self.role(at)
                if r is None:
                    if p["by"] != "hand":
                        self.bad("port %s: nothing stands at %s" % (p["name"], list(at)))
                    continue
                if p["by"] == "hand":
                    continue
                if self.kind(at).get("hand_only"):
                    self.bad("port %s: %s is served only by hand" % (p["name"], list(at)))
                if self.inside(step(at, p["face"])):
                    self.bad("port %s is not on the module's %s side" % (p["name"], p["face"]))
                if p["face"] != "south" or at[1] != height(p):
                    self.bad("port %s: a line for %s is met on the south side at height %d" % (p["name"], p["type"], height(p)))

    def nets(self, net):
        """Pipes that hold together, each net a set of cells."""
        left, out = {a for a in self.cells if self.role(a) == "pipe" and self.kind(a)["net"] == net}, []
        while left:
            one, todo = set(), [left.pop()]
            while todo:
                a = todo.pop()
                one.add(a)
                for s in self.holds(a):
                    b = step(a, s)
                    if b in left:
                        left.discard(b)
                        todo.append(b)
            out.append(one)
        return out

    def smoke(self):
        """The pollution of a second with all of it at work."""
        return sum(self.kind(a).get("pollution", 0) for a in self.cells)

    def steam(self):
        """Steam made and used, in L a tick, with what runs now and then left out."""
        made = sum(self.kind(a).get("steam", 0) for a in self.cells)
        return made, sum(use(RECIPES[r["recipe"]])[0] * r["duty"] for r in self.raw.get("runs", []) if on_steam(r["recipe"]) and not r.get("instead"))

    def power(self, line=False):
        """Power made and used, in EU a tick, the same way. On the line only: without a turbine that feeds a multiblock straight."""
        runs = [(RECIPES[r["recipe"]], r["duty"]) for r in self.raw.get("runs", []) if not line or not self.straight(tuple(r["at"]))]
        return sum(r["gives_eu"] * d for r, d in runs if "gives_eu" in r), sum(r["eu"] * d for r, d in runs if KINDS[r["at"]].get("volts") and "gives_eu" not in r)

    def straight(self, at):
        fed = [a for a in self.cells if self.role(a) == "turbine" and self.role(step(a, self.legend[self.cells[a]]["facing"])) == "hatch"]
        fed += [a for _, turbines, hatches in self.short() if hatches for a in turbines]
        return at in fed or bool(fed) and self.role(at) == "controller"

    def short(self):
        """Each cable of the module's own that no port feeds: its cells, the turbines on it and the energy hatches."""
        ins = {tuple(p["at"]) for p in self.raw["ports"] if p["type"] == "power"}
        for net in self.nets("power"):
            if not net & ins:
                on = {step(a, s) for a in net for s in self.holds(a)} - net
                yield net, [a for a in on if self.role(a) == "turbine"], [a for a in on if self.role(a) == "hatch"]

    def check_short(self):
        """Whether what turbines send through a cable of their own is enough for the multiblock behind its hatches."""
        left = self.volts()
        for net, turbines, hatches in self.short():
            if not hatches:
                continue
            thin = min(self.kind(a)["amps"] for a in net)
            if len(turbines) > thin:
                self.bad("%d turbines send an amp each through the cable at %s, which burns at more than %d" % (len(turbines), list(min(net)), thin))
            comes = min(len(turbines), sum(self.kind(a)["amps"] for a in hatches)) * min(left[a] for a in hatches)
            for r in self.raw.get("runs", []):
                if self.role(tuple(r["at"])) == "controller" and RECIPES[r["recipe"]]["eu"] > comes:
                    self.bad("%s wants %d EU a tick, and %d come through the cable" % (r["recipe"], RECIPES[r["recipe"]]["eu"], comes))

    def check_rates(self, what, made, used):
        for way, want in (("out", made - used), ("in", used - made)):
            ports = [p for p in self.raw["ports"] if p["type"] == what and p["way"] == way]
            says = sum(p["rate"] for p in ports if "all" not in p) + max([p["all"] for p in ports if "all" in p], default=0)
            if ports and abs(says - want) > 0.01:
                self.bad("port %s says %g a tick, and the blocks come to %g" % (" and ".join(p["name"] for p in ports), says, want))

    def check_steam(self):
        for r in self.raw.get("runs", []):
            at = tuple(r["at"])
            if at not in self.cells or self.legend[self.cells[at]]["is"] != RECIPES[r["recipe"]]["at"]:
                self.bad("%s does not run at %s" % (r["recipe"], r["at"]))
                return
        users = {a for a in self.cells if self.role(a) == "steam_machine"}
        made, used = self.steam()
        ports = [p for p in self.raw["ports"] if p["type"] == "steam"]
        for net in self.nets("steam"):
            fed = any(self.role(step(a, s)) == "boiler" for a in net for s in self.holds(a)) or any(tuple(p["at"]) in net and p["way"] == "in" for p in ports)
            reached = {step(a, s) for a in net for s in self.holds(a)} & users
            if reached and not fed:
                self.bad("the machines at %s are on a pipe that nothing feeds" % sorted(map(list, reached)))
            users -= reached
        if users:
            self.bad("no steam pipe holds to %s" % sorted(map(list, users)))
        if not ports and used > made:
            self.bad("%g L of steam are used a tick and %g made" % (used, made))
        self.check_rates("steam", made, used)

    def check_power(self):
        self.check_rates("power", *self.power(line=True))
        ins = {tuple(p["at"]) for p in self.raw["ports"] if p["type"] == "power" and p["way"] == "in"}
        for net in self.nets("power"):
            if not net & ins and not any(self.sends(step(a, s), OTHER[s]) for a in net for s in self.holds(a)):
                self.bad("the cable at %s is fed by nothing" % list(min(net)))
        for at, v in self.volts().items():
            self.check_volts(at, v)
        # (What is joined by a cable, or stands front to side, has to be made for the same volts.)
        electric = lambda a: self.role(a) in ("turbine", "buffer", "electric_machine", "hatch")
        wired = [{step(a, s) for a in net for s in self.holds(a)} for net in self.nets("power")]
        wired += [{a, step(a, self.legend[self.cells[a]]["facing"])} for a in self.cells if self.role(a) in ("turbine", "buffer")]
        for one in wired:
            tiers = {self.kind(a)["volts"] for a in one if electric(a) and self.kind(a).get("volts")}
            if len(tiers) > 1:
                self.bad("things for %s volts are joined at %s, and the higher blows up the lower" % (" and ".join(map(str, sorted(tiers))), list(min(one))))

    def check_volts(self, at, v, where=""):
        """A machine takes so many amps, and by its recipe needs so much: too long a cable leaves it short."""
        for r in self.raw.get("runs", []):
            rec = RECIPES[r["recipe"]]
            if tuple(r["at"]) == at and self.role(at) == "electric_machine" and v * (rec["eu"] * 2 // self.kind(at)["volts"] + 1) < rec["eu"]:
                self.bad("%s%s at %s gets %d volts, too few for its %d EU a tick" % (where, r["recipe"], list(at), v, rec["eu"]))

    def sends(self, at, side):
        return self.role(at) in ("turbine", "buffer") and self.legend[self.cells[at]]["facing"] == side

    def volts(self, comes=32):
        """What is left of the volts, 32 or a turbine's own, at each thing on a cable: every block of cable takes its loss."""
        out, todo = {}, deque()
        for p in self.raw["ports"]:
            if p["type"] == "power" and p["way"] == "in":
                todo.append((tuple(p["at"]), comes))
        for a in self.cells:
            to = step(a, self.legend[self.cells[a]].get("facing", "up"))
            if self.role(a) in ("turbine", "buffer") and self.role(to) == "pipe":
                todo.append((to, self.kind(a).get("volts", 32)))
        best = {}
        while todo:
            at, v = todo.popleft()
            v -= self.kind(at)["loss"]
            if best.get(at, -99) >= v:
                continue
            best[at] = v
            for s in self.holds(at):
                to = step(at, s)
                if self.role(to) == "pipe":
                    todo.append((to, v))
                elif self.takes_power(to, OTHER[s]):
                    out[to] = max(v, out.get(to, -99))
        self.cable = best
        return out

    def check_overflow(self):
        if "overflow" not in self.raw:
            return
        starts = [step(a, self.legend[c]["to"]) for a, c in self.cells.items() if self.role(a) == "hopper"]
        far = {}
        todo = deque((s, 1) for s in starts if self.role(s) == "pipe")
        while todo:
            at, n = todo.popleft()
            if at in far and far[at] <= n:
                continue
            far[at] = n
            todo.extend((step(at, s), n + 1) for s in self.holds(at) if self.role(step(at, s)) == "pipe")
        near = {}
        for at, n in far.items():
            for s in self.holds(at):
                to = step(at, s)
                if self.role(to) in ("store", "drawers"):
                    near[to] = min(n, near.get(to, 99))
        last = [near.get(a, 0) for a, c in self.cells.items() if c == self.raw["overflow"]]
        others = [near.get(a) for a in self.cells if self.role(a) == "drawers"]
        if None in others:
            self.bad("a drawer is reached by no pipe")
        elif not last or min(last) <= max(others):
            self.bad("the overflow is %s pipes away and a drawer %s: it would take what the drawer should" % (last, max(others)))

    def check_pumps(self):
        """A machine holds one fluid, so of the pumps that push into one, all but one must wait to be let go."""
        into, clicks = {}, Counter((tuple(s["at"]), s["side"]) for s in self.raw.get("setup", []) if s.get("use") == SCREWDRIVER and s.get("sneak"))
        for s in self.raw.get("setup", []):
            if s.get("use") == PUMP:
                at = tuple(s["at"])
                # (CoverIOBase: each sneaking click is a step back from 0, through 11, to 10: out, while the machine is turned off.)
                if clicks[at, s["side"]] not in (0, 2):
                    self.bad("setup: the pump on %s wants two sneaking clicks of a screwdriver or none" % s["at"])
                elif not clicks[at, s["side"]]:
                    into.setdefault(step(at, s["side"]), []).append(at)
        for to, by in into.items():
            if len(by) > 1:
                self.bad("setup: %d pumps push into %s at once, which holds one fluid" % (len(by), list(to)))

    def lets_in(self, at, side):
        """An input hatch takes a fluid by its front."""
        return self.role(at) == "hatch" and self.kind(at)["hatch"] == "fluid in" and self.legend[self.cells[at]]["facing"] == side

    def check_setup(self):
        self.check_pumps()
        pumped = set()
        for s in self.raw.get("setup", []):
            if "use" in s:
                at = tuple(s["at"])
                e = self.legend[self.cells[at]] if at in self.cells else {}
                if s["use"] == SCREWDRIVER and (at, s["side"]) in pumped:
                    continue
                if s["use"] == PUMP:
                    pumped.add((at, s["side"]))
                    # (A pump on a machine's side puts out what fluid it has made, into what stands there.)
                    if not s.get("sneak"):
                        self.bad("setup: a pump goes on %s only with a sneaking click: say sneak" % s["at"])
                    if self.role(at) != "electric_machine" or s["side"] != e["gives"] or self.role(step(at, s["side"])) not in ("electric_machine", "tank") and not self.lets_in(step(at, s["side"]), OTHER[s["side"]]):
                        self.bad("setup: a pump goes on the side by which a machine gives, with another machine or a tank against it: %s of %s is none" % (s["side"], s["at"]))
                elif self.role(at) != "steam_machine" or self.legend[self.cells[at]]["facing"] != s["side"]:
                    self.bad("setup: %s is to be used on the front of a machine, and %s of %s is none" % (s["use"], s["side"], s["at"]))
            elif self.role(s["at"]) not in ("drawers", "store", "buffer"):
                self.bad("setup: nothing at %s holds things" % s["at"])
        for s in self.raw.get("finish", []):
            if self.role(s["at"]) != "hatch" or self.legend[self.cells[tuple(s["at"])]]["facing"] != s["side"]:
                self.bad("finish: %s is to be used on the front of a hatch, and %s of %s is none" % (s["use"], s["side"], s["at"]))
        if "overflow" in self.raw:
            seeds = {tuple(s["at"]): s["put"] for s in self.raw.get("setup", []) if "put" in s}
            for a in self.cells:
                if self.role(a) == "drawers" and len(set(seeds.get(a, []))) != self.kind(a)["kinds"]:
                    self.bad("the drawers at %s have a place with nothing in it, which would take the first thing that comes" % list(a))
            twice = [i for i, n in Counter(i for v in seeds.values() for i in v).items() if n > 1]
            if twice:
                self.bad("in two drawers: " + ", ".join(twice))

    def check_test(self, t):
        say = lambda w: self.bad("test %s: %s" % (t["name"], w))
        if "first" in t:
            self.check_test(dict(t["first"], name=t["name"] + ", first"))
        if not 1 <= t["ticks"] <= 72000:
            say("ticks are 1 to 72000")
        for s in flat(t["steps"]):
            word = [w for w in WORDS if w in s]
            if len(word) != 1:
                say("a step does one thing: %s" % s)
                continue
            if word[0] == "fluid" and s["fluid"] not in FACTS["fluids"].values():
                say("%s is under fluids in facts.yaml by no such name" % s["fluid"])
            if s.get("tick", 0) >= t["ticks"]:
                say("a step at tick %d comes after the end" % s["tick"])
            if word[0] == "rain":
                continue
            at = tuple(s["at"])
            if not self.inside(at):
                say("%s is outside the module" % s["at"])
            elif word[0] == "put" and self.kind(at) is None:
                say("nothing at %s holds things" % s["at"])
            elif word[0] == "put" and self.kind(at).get("hand_only") and "slot" not in s:
                say("%s takes things only by hand: name the slot" % s["at"])
        for e in t["expect"]:
            if e.get("field") == "getStoredSteam" and self.role(tuple(e["at"])) == "steam_machine" and e.get("min", 0) > MACHINE["tank"] / 2:
                say("getStoredSteam counts by 2 L, and never comes to %d at %s" % (e["min"], e["at"]))
            if "fluid" in e and e["fluid"] not in FACTS["fluids"].values():
                say("%s is under fluids in facts.yaml by no such name" % e["fluid"])
            if "at" in e and e.get("block") is None and tuple(e["at"]) not in self.cells:
                say("nothing stands at %s" % e["at"])
        if not t["expect"]:
            say("it expects nothing")

    # ------------------------------------------------------------------------------------------------ the orders

    def blocks(self, about=False):
        """Each block as the lab places it, and where; turned half about for a lot south of the corridor."""
        way = turned if about else lambda s: s
        out = []
        for at, c in self.cells.items():
            e, k = self.legend[c], self.kind(at)
            b = {"place": k["id"]}
            if k["role"] == "pipe":
                b["connect"] = [way(s) for s in self.holds(at)]
            elif k["role"] == "hopper":
                b["meta"] = META[way(e["to"])]
            elif k["id"] in ("minecraft:chest", "minecraft:furnace"):
                b["meta"] = META[way(e["facing"])]
            elif k["role"] == "faucet":
                # ("side" is the face of the tank that it is placed against.)
                b["side"] = way(OTHER[e["hangs"]])
            elif "facing" in e:
                b["facing"] = way(e["facing"])
                if "vent" in e or "gives" in e:
                    b["output"] = way(e.get("vent") or e["gives"])
            out.append((self.spot(at, about), b))
        # A controller looks at its walls when it is placed, so it comes after them; a faucet after the tank it hangs on.
        return sorted(out, key=lambda o: (o[1]["place"] in CONTROLLERS or o[1]["place"] == KINDS["seared_faucet"]["id"], o[0][1], o[0][2], o[0][0]))

    def powered(self):
        """What GregTech lets burn or burst in the rain: whatever has room for power in it. A cable has none, nor has another mod's machine."""
        return [a for a in self.cells if self.kind(a)["id"].startswith("gregtech:") and (self.role(a) in ("turbine", "buffer", "electric_machine") or self.kind(a).get("hatch") == "energy")]

    def roof(self):
        """The roof over what is powered, no larger than the rain asks: {cell: how high its column has to be,
        or -1 for one that only holds others up}. It may reach one
        cell out of the module, for a machine at the edge is rained on from beside it too."""
        if not self.raw.get("roof"):
            return {}
        tops, high = heights(self.cells), self.raw["roof"]["at"]
        out = {(x, high, z): y for (x, z), y in sheltered(self.powered()).items() if tops.get((x, z), -1) < y}
        # (Each part of it is put against something. One that touches nothing gets the few blocks that lead to what does.)
        todo, firm = set(out), set(self.cells)
        while todo:
            part, more = set(), [min(todo)]
            while more:
                c = more.pop()
                if c in todo:
                    todo.discard(c)
                    part.add(c)
                    more += [step(c, s) for s in SIDES]
            came, more = dict.fromkeys(sorted(part)), deque(sorted(part))
            while more:
                c = more.popleft()
                if any(step(c, s) in firm for s in SIDES):
                    while c not in part:
                        out[c] = -1
                        firm.add(c)
                        c = came[c]
                    break
                for n in (step(c, s) for s in SIDES):
                    if n not in came and n not in out and self.inside((n[0], 0, n[2])) and 0 < n[1] <= high and n not in self.clear():
                        came[n] = c
                        more.append(n)
            else:
                self.bad("the roof at %s has nothing to be put against" % list(min(part)))
            firm |= part
        return out

    def check_roof(self):
        roof = self.roof()
        for at in self.powered():
            if rained_on(at, heights([*self.cells, *roof])):
                self.bad("the %s at %s stands under the open sky, and burns or bursts in the rain: give the module a roof" % (self.legend[self.cells[at]]["is"], list(at)))
        for c in sorted(roof):
            if c in self.cells or c in self.clear():
                self.bad("the roof at %s is in the way" % list(c))

    def spot(self, at, about=False):
        x, y, z = at
        return (self.size[0] - 1 - x, y, self.size[2] - 1 - z) if about else (x, y, z)

    def orders(self, off, about=False, roof=True):
        """What to build and what to put in, in the plot's cells. A base sets the roofs of its modules itself."""
        put = lambda at: [a + b for a, b in zip(self.spot(at, about), off)]
        do = [dict(b, at=[a + o for a, o in zip(at, off)]) for at, b in self.blocks(about)]
        do += [{"place": self.tile(), "at": put(c)} for c in sorted(self.roof(), key=lambda c: (c[1], c[2], c[0]))] if roof else []
        planned = [b for b in do if CONTROLLERS.get(b["place"], {}).get("layout")]
        if planned:
            # (The mod's own plan sets the walls, and what it does not know of goes in their place after.)
            walls = {KINDS[e["is"]]["id"] for e in self.legend.values() if KINDS[e["is"]]["role"] == "casing"}
            do = planned + [{"layout": 1, "at": b["at"]} for b in planned] + [b for b in do if b not in planned and b["place"] not in walls]
        way = turned if about else lambda s: s
        for s in self.raw.get("setup", []):
            do += [dict({"put": i, "count": 1, "at": put(s["at"])}, **({"slot": n} if self.role(s["at"]) == "buffer" else {})) for n, i in enumerate(s.get("put", []))]
            if "use" in s:
                do.append({"use": s["use"], "side": way(s["side"]), "sneak": s.get("sneak", False), "at": put(s["at"])})
        return do

    def tile(self):
        return KINDS[self.raw["roof"]["is"]]["id"]

    def materials(self):
        return Counter(b["place"] for _, b in self.blocks()) + Counter(self.tile() for _ in self.roof())


    def drawn(self):
        """The walls a plan has set, one by one as the map has them, for the lab to hold against what stands."""
        if not any(self.kind(a).get("layout") for a in self.cells):
            return []
        return [{"block": self.kind(a)["id"], "at": list(a)} for a in self.cells if self.role(a) == "casing"]


BY_ID = {k["id"]: k for k in KINDS.values()}
CONTROLLERS = {k["id"]: k for k in KINDS.values() if k["role"] == "controller"}


def on_steam(recipe):
    return "steam" in RECIPES[recipe] or KINDS[RECIPES[recipe]["at"]]["role"] in ("steam_machine", "turbine")


def use(r):
    """A recipe at a bronze machine: L a tick, ticks, L in all."""
    if "steam" in r:
        return r["steam"], 1, r["steam"]
    ticks = r["ticks"] * (1 if r.get("fixed") else MACHINE["slow"])
    return r["eu"] * 2, ticks, r["eu"] * 2 * ticks


def ready(recipe, comes):
    """How much steam a machine must hold for a recipe to run through, when so much comes to it each tick."""
    a_tick, ticks, _ = use(recipe)
    return max(MACHINE["start"], math.ceil((a_tick - comes) * ticks))


def boiler(coal, ticks, kind="small_coal_boiler"):
    """A coal boiler from cold, tick by tick as MTEBoiler.onPostTick has it: (first steam, steam made)."""
    k, heat, fire, loss, first, made = KINDS[kind], 20, 0, 0, None, 0
    for t in range(21, ticks):
        if heat <= 20:
            heat, loss = 20, 0
        else:
            loss += 1
            if loss >= k["cool_every"]:
                heat, loss = heat - 1, 0
        if t % 10 == 0 and heat > 100:
            first = first or t
            made += k["steam"] * 10
        if fire <= 0 and coal:
            coal, fire = coal - 1, FACTS["fuel"]["coal"]["heat"]
        if heat < k["max_heat"] and fire > 0 and t % k["heat_every"] == 0:
            fire, heat = fire - k.get("fuel_a_degree", 1), heat + 1
    return first, made


class Base:
    """Modules on the lots of a chunk or of two side by side, and the lines between them."""

    def __init__(self, name="base", raw=None):
        self.raw = raw or read(name)
        self.name, self.wrong = self.raw["name"], []
        self.lots = {lot: Module(e["module"]) for lot, e in self.raw["lots"].items()}

    def extent(self):
        return self.wide(), HIGH, 16

    def out(self, lot):
        """The way its ports for pipes look."""
        return "north" if self.about(lot) else "south"

    def owners(self):
        """Which lot each block is built with: {cell: lot}, "LINES" for the lines."""
        out = {at: lot or "LINES" for at, lot in self.placed().items()}
        out.update({at: lot for at, (lot, _) in self.roof().items()})
        return out

    def wide(self):
        return 32 if any(LOTS[lot][0] >= 16 for lot in self.lots) else 16

    def smoke(self):
        """The pollution of a second in each chunk."""
        out = Counter()
        for lot, m in self.lots.items():
            out[LOTS[lot][0] // 16] += m.smoke()
        return [out[i] for i in range(self.wide() // 16)]

    def about(self, lot):
        return LOTS[lot][1] == "south"

    def off(self, lot):
        m, (x, row) = self.lots[lot], LOTS[lot]
        return (x, 0, CORRIDOR[0] - m.size[2]) if row == "north" else (x, 0, CORRIDOR[1] + 1)

    def port(self, words):
        lot, name = words.split(".")
        p = next(p for p in self.lots[lot].raw["ports"] if p["name"] == name)
        at = tuple(a + o for a, o in zip(self.lots[lot].spot(p["at"], self.about(lot)), self.off(lot)))
        return lot, p, at

    def lines(self):
        """The corridor's pipes: straight out of each port to the line's row, and along it."""
        out, shared, resting = {}, {}, set()
        for j in self.raw.get("joins", []):
            y, cells, ends, row = height(j), set(), {}, j.get("row", CORRIDOR[0])
            ports = [self.port(w) for w in j["ports"]]
            for lot, p, at in ports:
                if p["type"] != j["type"] or p["by"] != "pipe" or at[1] != y:
                    self.wrong.append("%s.%s does not go on a line for %s" % (lot, p["name"], j["type"]))
                rows = [z for z in CORRIDOR if (z <= row if at[2] < CORRIDOR[0] else z >= row)]
                cells |= {(at[0], y, z) for z in rows}
                ends[at] = "south" if at[2] < CORRIDOR[0] else "north"
            xs = [at[0] for _, _, at in ports]
            cells |= {(x, y, row) for x in range(min(xs), max(xs) + 1)}
            if cells & set(out):
                self.wrong.append("two lines cross at %s" % sorted(cells & set(out)))
            for c in cells:
                hold = [s for s in SIDES if step(c, s) in cells or step(c, s) in ends]
                # ("wide" is a stretch of the line that has more to carry, and a pipe of its own.)
                wide = j.get("wide")
                pipe = wide["pipe"] if wide and wide["from"] <= c[0] <= wide["to"] and c[2] == row or wide and wide["from"] < c[0] <= wide["to"] else j["pipe"]
                out[c] = {"place": KINDS[pipe]["id"], "connect": hold}
            made = sum(p["rate"] for _, p, _ in ports if p["way"] == "out")
            # (Each that `turns` names works only while the rest of the line stands still, the others it names too.)
            late = set(j.get("turns", []))
            asks = [(w, p["rate"]) for w, (_, p, _) in zip(j["ports"], ports) if p["way"] == "in"]
            used = max([sum(r for w, r in asks if w not in late)] + [r for w, r in asks if w in late])
            flow = KINDS[j["pipe"]].get("flow")
            if flow and "wide" not in j and sum(p["way"] == "out" for _, p, _ in ports) == 1 and used > flow * 1.02:
                self.wrong.append("a line for %s is asked for %g, and its pipe carries %g" % (j["type"], used, flow))
            # (A port with `all` is one of several of its module, which give that much together and no more.)
            resting |= {w.split(".")[0] for w, _ in asks if late and w not in late}
            for lot, p, _ in ports:
                if p["way"] == "out" and "all" in p:
                    shared.setdefault((lot, p["type"], p["all"]), []).append((asks, late))
            # (A few hundredths short is made up by what the machines hold: hours of it.)
            if j["type"] == "power":
                self.check_line(ports, set(cells), KINDS[j["pipe"]]["loss"])
            if used > made * 1.02:
                self.wrong.append("a line for %s gives %g and is asked for %g" % (j["type"], made, used))
            self.ends = getattr(self, "ends", {})
            self.ends.update(ends)
        for (lot, what, most), lines in shared.items():
            every = [(w, r, w in late) for asks, late in lines for w, r in asks]
            alone = sum(max([r for w, r in asks if w in late], default=0) for asks, late in lines)
            used = max(sum(r for _, r, turn in every if not turn), alone + sum(r for w, r, turn in every if not turn and w.split(".")[0] not in resting))
            if used > most * 1.02:
                self.wrong.append("%s gives %g %s in all, and its lines are asked for %g" % (lot, most, what, used))
        return out

    def check_line(self, ports, cells, loss):
        """What is left of 32 volts at each module on the line, and whether its machines can work on it."""
        self.left = getattr(self, "left", {})
        for lot, p, at in ports:
            if p["way"] != "out":
                continue
            m = self.lots[lot]
            m.volts()
            far, todo = {}, deque([(step(at, self.out(lot)), m.cable[tuple(p["at"])] - loss)])
            while todo:
                c, v = todo.popleft()
                if c in cells and far.get(c, -99) < v:
                    far[c] = v
                    todo.extend((step(c, s), v - loss) for s in SIDES)
            for to, q, end in ports:
                if q["way"] == "in":
                    v = far[step(end, self.out(to))]
                    n = self.lots[to]
                    self.left[to] = v
                    was = len(n.wrong)
                    for cell, got in n.volts(v).items():
                        n.check_volts(cell, got, "in the base ")
                    self.wrong += ["%s: %s" % (to, w) for w in n.wrong[was:]]

    def off_lot(self, lot, at):
        x0 = LOTS[lot][0]
        return not x0 <= at[0] < x0 + LOT[0] or at[2] in CORRIDOR or not 0 <= at[2] < 16

    def check(self):
        taken = set()
        for lot, m in self.lots.items():
            self.wrong += ["%s: %s" % (lot, w) for w in m.check()]
            if self.about(lot) and m.raw.get("turns") is False:
                self.wrong.append("%s stands only on a north lot" % m.name)
            cells = {tuple(a + o for a, o in zip(at, self.off(lot))) for at, _ in m.blocks(self.about(lot))}
            for at in cells:
                if self.off_lot(lot, at):
                    self.wrong.append("%s is off its lot at %s" % (m.name, list(at)))
            if taken & cells:
                self.wrong.append("two modules stand on %s" % sorted(taken & cells))
            taken |= cells
        self.lines()
        self.check_roof()
        for t in self.raw["tests"]:
            self.check_test(t)
        return self.wrong

    def check_test(self, t, part=""):
        """Each lot's module looks at the steps and the ends that are its own."""
        if "first" in t:
            self.check_test(dict(t["first"], name=t["name"]), ", first")
        for lot, m in self.lots.items():
            own = lambda what: [dict(o, at=o["at"][1:]) for o in flat(what) if o["at"][0] == lot]
            was = len(m.wrong)
            # (A lot of which nothing is expected is no fault: some lot is.)
            m.check_test({"name": t["name"] + part, "ticks": t["ticks"], "steps": own(t["steps"]), "expect": own(t["expect"]) or [{}]})
            self.wrong += ["%s: %s" % (lot, w) for w in m.wrong[was:]]
        if not t["expect"]:
            self.wrong.append("test %s: it expects nothing" % (t["name"] + part))

    def spot(self, at):
        lot, *cell = at
        return [a + o for a, o in zip(self.lots[lot].spot(cell, self.about(lot)), self.off(lot))]

    def placed(self):
        """All blocks but the roofs: {cell: lot}, and None for the lines."""
        out = dict.fromkeys(self.lines())
        for lot, m in self.lots.items():
            out.update({tuple(a + o for a, o in zip(at, self.off(lot))): lot for at, _ in m.blocks(self.about(lot))})
        return out

    def roof(self):
        """The roofs of its modules: {cell: (lot, block)}. Where a line or a neighbour keeps the rain off as well, they have a gap."""
        tops, out = heights(self.placed()), {}
        for lot, m in self.lots.items():
            for c, high in m.roof().items():
                at = tuple(self.spot([lot, *c]))
                if high < 0 or tops.get((at[0], at[2]), -1) < high:
                    out.setdefault(at, (lot, m.tile()))
        return out

    def check_roof(self):
        placed, roof = self.placed(), self.roof()
        tops = heights([*placed, *roof])
        for lot, m in self.lots.items():
            for at in m.powered():
                if rained_on(self.spot([lot, *at]), tops):
                    self.wrong.append("%s: what stands at %s is under the open sky in the base" % (lot, list(at)))
            for c in m.clear():
                if tuple(self.spot([lot, *c])) in roof:
                    self.wrong.append("%s: a roof is in the way at %s" % (lot, list(c)))
        if set(placed) & set(roof):
            self.wrong.append("a roof is in the way of what stands at %s" % sorted(set(placed) & set(roof)))

    def materials(self):
        roofs = Counter(tile for _, tile in self.roof().values())
        return sum((Counter(b["place"] for _, b in m.blocks()) for m in self.lots.values()), roofs) + Counter(b["place"] for b in self.lines().values())

    def orders(self, off):
        do = []
        for lot, m in self.lots.items():
            do += m.orders([a + b for a, b in zip(self.off(lot), off)], self.about(lot), roof=False)
        lines = self.lines()
        for at, side in getattr(self, "ends", {}).items():
            spot = [a + o for a, o in zip(at, off)]
            for b in do:
                if b["at"] == spot and "connect" in b:
                    b["connect"] = b["connect"] + [side]
        # (All blocks first: a pipe takes hold only of what already stands.)
        first = lambda b: "place" in b or "layout" in b
        lines = [*sorted(lines.items()), *((at, {"place": tile}) for at, (_, tile) in sorted(self.roof().items(), key=lambda r: (r[0][1], r[0][2], r[0][0])))]
        do = [b for b in do if first(b)] + [dict(b, at=[a + o for a, o in zip(at, off)]) for at, b in lines] + [b for b in do if not first(b)]
        return do


class Spread(Base):
    """Modules apart from each other round a middle chunk, for the smoke, and the lines between them on the ground. `lots` has where
    each stands, in blocks from the middle chunk's north-west corner, and may be changed: the lines grow with it."""

    def __init__(self, name, raw=None, lab=False):
        self.raw = raw or read(name)
        self.name, self.wrong = self.raw["name"], []
        put = {lot: e["at"] for lot, e in self.raw["lots"].items()}
        if lab:
            put = self.raw["lab"]
        self.south = {lot: self.raw["lots"][lot].get("about", False) for lot in put}
        self.lots = {lot: Module(self.raw["lots"][lot]["module"]) for lot in put}
        ends = [(x, z, x + self.lots[lot].size[0], z + self.lots[lot].size[2]) for lot, (x, z) in put.items()]
        # (Room for the roofs, which reach one cell out.)
        self.corner = min(e[0] for e in ends) - 1, min(e[1] for e in ends) - 1
        self.whole = max(e[2] for e in ends) + 1 - self.corner[0], HIGH, max(e[3] for e in ends) + 1 - self.corner[1]
        self.put = put
        self.lines()

    def lab(self):
        """The same drawn together, as the lab's plot has room for it."""
        return Spread(self.name, self.raw, True)

    def extent(self):
        return self.whole

    def wide(self):
        return self.whole[0]

    def chunk(self, lot):
        return tuple(v // 16 for v in self.put[lot])

    def smoke(self):
        out = Counter()
        for lot, m in self.lots.items():
            out[self.chunk(lot)] += m.smoke()
        return [n for _, n in sorted(out.items())]

    def about(self, lot):
        return self.south[lot]

    def off(self, lot):
        x, z = self.put[lot]
        return x - self.corner[0], 0, z - self.corner[1]

    def off_lot(self, lot, at):
        """Whether it stands in another chunk than its corner, whose smoke would then be reckoned wrong."""
        return self.put is not self.raw.get("lab") and tuple((at[i] + self.corner[i // 2]) // 16 for i in (0, 2)) != self.chunk(lot)

    def lines(self):
        """Each line goes straight out of its first port to its `row`, along it, and straight to its other port: {cell: block}."""
        if hasattr(self, "drawn_"):
            return self.drawn_
        out, self.of, self.ends = {}, {}, {}
        self.drawn_ = out
        dx, dz = self.corner
        for j in self.raw["lines"]:
            if j["for"] not in self.lots:
                continue
            y, row, cells = height(j), j["row"] - dz, set()
            ports = [self.port(j["from"]), self.port(j["to"])]
            for lot, p, at in ports:
                if p["type"] != j["type"] or p["by"] != "pipe" or at[1] != y:
                    self.wrong.append("%s.%s does not go on a line for %s" % (lot, p["name"], j["type"]))
                a = step(at, self.out(lot))[2]
                if (row - a) * SIDES[self.out(lot)][2] < 0:
                    self.wrong.append("%s.%s looks away from its row" % (lot, p["name"]))
                cells |= {(at[0], y, z) for z in range(min(a, row), max(a, row) + 1)}
            xs = [at[0] for _, _, at in ports]
            cells |= {(x, y, row) for x in range(min(xs), max(xs) + 1)}
            ends = {at: self.out(lot) for lot, _, at in ports}
            others = {c for c, b in out.items() if BY_ID[b["place"]]["net"] == KINDS[j["pipe"]]["net"]}
            for c in sorted(cells):
                near = {s: step(c, s) for s in SIDES}
                if c in out or others & set(near.values()):
                    self.wrong.append("two lines meet at %s" % list(c))
                out[c] = {"place": KINDS[j["pipe"]]["id"], "connect": [s for s, n in near.items() if n in cells or n in ends and ends[n] == OTHER[s]]}
                self.of[c] = j["for"]
            self.ends.update(ends)
            gives, takes = (p["rate"] for _, p, _ in ports)
            if [p["way"] for _, p, _ in ports] != ["out", "in"] or takes > gives * 1.02:
                self.wrong.append("%s gives %g to %s, which takes %g" % (j["from"], gives, j["to"], takes))
            if j["type"] == "power":
                self.check_line(ports, cells, KINDS[j["pipe"]]["loss"])
        return out

    def owners(self):
        return {**super().owners(), **self.of}


def base(name, raw=None):
    raw = raw or read(name)
    return (Spread if "lines" in raw else Base)(name, raw)


def compiled(m):
    """All that the lab is sent for a module or a base, with exact ids and the plot's own cells."""
    m = m.lab() if isinstance(m, Spread) else m
    size = m.extent() if isinstance(m, Base) else m.size
    off = [(PLOT - size[0]) // 2, 0, (PLOT - size[2]) // 2]
    spot = m.spot if isinstance(m, Base) else (lambda at: list(at))

    def about(o):
        return isinstance(m, Base) and m.about(o["at"][0])

    def cells(o):
        o = dict(o, side=turned(o["side"])) if "side" in o and about(o) else dict(o)
        for k in ("at", "to"):
            if k in o:
                o[k] = [a + b for a, b in zip(spot(o[k]), off)]
        return o
    part = lambda t: {"ticks": t["ticks"], "steps": [cells(s) for s in flat(t["steps"])], "expect": [cells(e) for e in t["expect"]]}
    tests = [dict({"name": t["name"], "about": t["about"]}, **part(t), **({"loss": True} if t.get("loss") else {}), **({"first": part(t["first"])} if "first" in t else {})) for t in m.raw["tests"]]
    if isinstance(m, Module) and m.drawn():
        tests.insert(0, {"name": "as_drawn", "about": "The mod's own plan sets each wall where the map has it.", "ticks": 20, "steps": [], "expect": [cells(e) for e in m.drawn()]})
    # (A plot is 32 wide. What a base of that width has hanging over its edge is left out there.)
    do = [b for b in m.orders(off) if all(0 <= c < PLOT for c in b["at"])]
    return {"name": m.name, "about": m.raw["about"], "status": m.raw["status"], "corner": off, "do": do, **({"finish": [cells(s) for s in m.raw["finish"]]} if "finish" in m.raw else {}), "tests": tests}


def everything():
    names = sorted(p.stem for p in HERE.glob("*.yaml") if p.stem != "facts")
    return [Module(n) for n in names if not n.startswith("base")] + [base(n) for n in names if n.startswith("base")]


def text(c):
    """JSON with an order to a line, so that a change shows as the line it is."""
    row = lambda o: json.dumps(o)
    lists = lambda t: ' "ticks": %d,%s\n   "steps": [\n    %s],\n   "expect": [\n    %s]' % (t["ticks"], ' "loss": true,' if t.get("loss") else "", ",\n    ".join(map(row, t["steps"])), ",\n    ".join(map(row, t["expect"])))
    tests = ",\n".join('  {"name": %s, "about": %s,%s%s}' % (row(t["name"]), row(t["about"]), '\n   "first": {%s},\n  ' % lists(t["first"]) if "first" in t else "", lists(t)) for t in c["tests"])
    finish = ' "finish": [\n  %s],\n' % ",\n  ".join(map(row, c["finish"])) if "finish" in c else ""
    return '{"name": %s, "status": %s, "corner": %s,\n "about": %s,\n "do": [\n  %s],\n%s "tests": [\n%s]}\n' % (row(c["name"]), row(c["status"]), row(c["corner"]), row(c["about"]), ",\n  ".join(map(row, c["do"])), finish, tests)


def sites(x, z, wide=1, rule=None):
    """The chunks where a blast furnace outpost may stand round a base whose north-west chunk holds x, z, and which is so many
    chunks wide to the east: as many as the rule allows, the nearest to a grid of its own first. [(chunk x, chunk z, how far)]"""
    rule = rule or read("blast_furnace_outpost")["site"]
    cx, cz, step_, near, far = x // 16, z // 16, rule["apart"], rule["from_base"], rule["within"]
    away = lambda i, j: max(-i, i - wide + 1, 0, abs(j))
    # (Seen from every chunk of the base, so that whoever stands in any of them keeps it loaded.)
    most = lambda i, j: max(abs(i), abs(i - wide + 1), abs(j))
    best = []
    for a in range(step_):
        for b in range(step_):
            grid = [(i, j) for i in range(-far, far + wide) for j in range(-far, far + 1) if i % step_ == a and j % step_ == b]
            best = max(best, [(cx + i, cz + j, away(i, j)) for i, j in grid if away(i, j) >= near and most(i, j) <= far], key=len)
    return sorted(best, key=lambda s: (s[2], s))


def main(args):
    if args[:1] == ["sites"]:
        for i, j, far in sites(int(args[1]), int(args[2]), int(args[3]) if args[3:] else 1):
            print("chunk %d %d, x %d to %d, z %d to %d, %d chunks from the base" % (i, j, i * 16, i * 16 + 15, j * 16, j * 16 + 15, far))
        return 0
    if args[:1] == ["show"]:
        m = base(args[1]) if args[1].startswith("base") else Module(args[1])
        print(text(compiled(m)))
        print("\n".join("%4d %s" % (n, i) for i, n in m.materials().most_common()))
        return 0
    bad = 0
    for m in everything():
        wrong = m.check()
        bad += len(wrong)
        print("%s %s" % ("FAIL " if wrong else "ok   ", m.name))
        for w in wrong:
            print("        " + w)
        if isinstance(m, Module) and not wrong:
            made, used = m.steam()
            print("        %s, %d blocks, steam made %g and used %g L a tick" % (" by ".join(map(str, m.size)), len(m.cells), made, used) + ("; power made %g and used %g EU" % m.power() if any(m.power()) else ""))
        smoke = m.smoke() if isinstance(m, Base) else [m.smoke()]
        if any(smoke) and not wrong:
            print("        smoke %s a second" % " and ".join(map(str, smoke)) + (", which makes smog in time" if max(smoke) > FACTS["smoke"]["clear"] else ""))
        if getattr(m, "left", None):
            print("        volts left at the ports: " + ", ".join("%s %d" % v for v in m.left.items()))
    if args[:1] == ["write"] and not bad:
        (HERE / "lab").mkdir(exist_ok=True)
        for m in everything():
            (HERE / "lab" / (m.name + ".json")).write_text(text(compiled(m)), encoding="utf8", newline="\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
