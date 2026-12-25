#!/usr/bin/env python3
"""Out of a cauldron by a jump, against a pretend mod: python tests/hop.py   Nothing here is shown to work in the game."""
import asyncio, pathlib, sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
from gtnh.body import Body

IN = (178, 63, 379)
SIDE = {-90: (1, 0), 90: (-1, 0), 0: (0, 1), 180: (0, -1)}
bad = 0


class Line:
    """The floor is at 62. `blocks` are what stands on it; `unseen` cells have been seen by nobody."""

    def __init__(self, blocks=None, unseen=(), pos=(178.5, 63.3, 379.5), part=None):
        self.part = part or {}
        self.blocks, self.unseen, self.pos, self.yaw, self.asked = {IN: "minecraft:cauldron", **(blocks or {})}, set(unseen), list(pos), 0, []

    async def order(self, o, name=None, **a):
        self.asked.append(o)
        cell = tuple(int(v // 1) for v in self.pos)
        if o == "state":
            return {"ok": True, "pos": self.pos}
        if o == "block":
            c = tuple(a["at"])
            if c in self.unseen:
                return {"ok": True, "seen": False}
            id = self.blocks.get(c, "minecraft:stone" if c[1] <= 62 else "minecraft:air")
            return {"ok": True, "seen": True, "id": id, "air": id == "minecraft:air"}
        if o == "look":
            self.yaw = a["yaw"]
        if o == "hold":
            dx, dz = SIDE[self.yaw]
            assert a["jump"] and a["forward"] == 1
            if self.blocks.get((cell[0] + dx, 64, cell[2] + dz), "minecraft:air") == "minecraft:air":
                self.pos = [self.pos[0] + dx, 63.0, self.pos[2] + dz]
        if o == "goto" and self.blocks.get(cell, "").endswith("cauldron") or o == "goto" and a["to"][1] > 90:
            return {"ok": False, **self.part, "error": "no way to there: the nearest a body gets is %d %d %d (the search stopped)" % cell}
        return {"ok": True}


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("ok " if ok else "BAD", what, "" if ok else more)


def go(line, to=(190, 63, 379)):
    return asyncio.run(Body(line, "Bram").attempt("goto", to=list(to)))


l = Line()
check("out to the east, and the order is given again", go(l)["ok"] and l.pos[0] == 179.5 and l.asked.count("goto") == 2, l.asked)
l = Line({(179, 64, 379): "TConstruct:Smeltery", (177, 63, 379): "minecraft:lava"})
check("a wall to the east and lava to the west: south", go(l)["ok"] and l.pos[2] == 380.5, l.pos)
l = Line(unseen=[(178 + a, y, 379 + b) for a, b in SIDE.values() for y in range(61, 67)])
check("nothing round it seen: no jump, and the error stays", not go(l)["ok"] and "hold" not in l.asked, l.asked)
l = Line({(178, 65, 379): "minecraft:stone"})
check("no room over his head: no jump", not go(l)["ok"] and "hold" not in l.asked, l.asked)
l = Line(pos=(170.5, 63.0, 379.5))
check("no way from where he stands free: no jump", not go(l, (170, 99, 379))["ok"] and "hold" not in l.asked and l.asked.count("goto") == 1, l.asked)
l = Line(pos=(170.5, 63.0, 379.5))
check("an order that goes well asks for nothing more", go(l)["ok"] and l.asked == ["goto"], l.asked)
l = Line(part={"got": {"minecraft:coal@0": 5}})
a = go(l)
check("an order done in part: he is out, but it is not done all over again", not a["ok"] and l.pos[0] == 179.5 and l.asked.count("goto") == 1, l.asked)
print("bad:", bad)
sys.exit(bad > 0)
