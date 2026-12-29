#!/usr/bin/env python3
"""Out of a cauldron by a jump, and out of plants and leaves that hide everything, against a pretend mod: python tests/hop.py   Nothing here is shown to work in the game."""
import asyncio, pathlib, sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
from gtnh.body import Body

IN = (178, 63, 379)
SIDE = {-90: (1, 0), 90: (-1, 0), 0: (0, 1), 180: (0, -1)}
bad = 0


class Line:
    """The floor is at 62. `blocks` are what stands on it; `unseen` cells have been seen by nobody."""

    blind = ()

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
            return {"ok": True, "seen": True, "id": id, "air": id == "minecraft:air", "hardness": 0.6 if id in ("minecraft:grass", "BiomesOPlenty:bopGrass") else 0.2 if "leaves" in id else 0}
        if o == "look":
            self.yaw = a["yaw"]
        if o == "hold":
            dx, dz = SIDE[self.yaw]
            assert a["jump"] and a["forward"] == 1
            if self.blocks.get((cell[0] + dx, 64, cell[2] + dz), "minecraft:air") == "minecraft:air":
                self.pos = [self.pos[0] + dx, 63.0, self.pos[2] + dz]
        if o == "dig":
            self.blocks.pop(tuple(a["at"]))
        if o == "goto" and self.blind and any(self.blocks.get(c) for c in self.blind):
            return {"ok": False, "error": "no way to there: the nearest a body gets is 1 2 3 (the search stopped where nothing has been seen yet); and no way to there, even breaking through (3 cells looked at)"}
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
H, E, W = (120, 64, 228), (121, 64, 228), (119, 64, 228)
P = (120.5, 63.0, 228.5)
l = Line({H: "harvestcraft:foliage", E: "minecraft:leaves", W: "minecraft:log", (120, 62, 228): "minecraft:leaves"}, pos=P)
l.blind = [H]
check("a plant at the height of his eyes is broken, and no more than that", go(l)["ok"] and l.asked.count("dig") == 1 and E in l.blocks, l.asked)
l.blocks[H], l.blind = "BiomesOPlenty:plants", [H, E]
check("  and the leaves behind it, if it is not enough", go(l)["ok"] and l.asked.count("dig") == 3 and W in l.blocks and (120, 62, 228) in l.blocks, l.asked)
l = Line({W: "minecraft:log", E: "minecraft:grass"}, pos=P)
l.blind = [W]
check("wood and ground are left alone, and the error stays", not go(l)["ok"] and "dig" not in l.asked, l.asked)
for k in "BiomesOPlenty:bopGrass", "harvestcraft:pameggplantCrop", "minecraft:reeds", "minecraft:flower_pot":
    l = Line({E: k}, pos=P)
    l.blind = [E]
    check("  nor is " + k, not go(l)["ok"] and "dig" not in l.asked, l.asked)
l = Line({H: "minecraft:tallgrass", E: "minecraft:lava"}, pos=P)
l.blind = [H]
check("nothing is broken beside lava", not go(l)["ok"] and "dig" not in l.asked, l.asked)
# Water is taken where the world's own file says, and nowhere else.
import json, tempfile, types
import gtnh.body
gtnh.body.WORLDS = pathlib.Path(tempfile.mkdtemp())
(gtnh.body.WORLDS / "127.0.0.1-25999").mkdir()
WELL = {"at": [150, 63, 370], "range": 4, "radius": 14, "not": [170, 388, 193, 398]}


class Lake:
    def __init__(self, way=True):
        self.way, self.asked = way, []
        self._out = types.SimpleNamespace(get_extra_info=lambda what: ("127.0.0.1", 26999))

    async def order(self, o, name=None, **a):
        self.asked.append((o, a))
        return {"ok": True} if o != "goto" or self.way else {"ok": False, "error": "no way to there"}


def dip(l, **a):
    return asyncio.run(Body(l, "Bram").attempt("use", **a))


CLAY = "IguanaTweaksTConstruct:clayBucketFired@0"
l = Lake()
dip(l, on="minecraft:water", with_=CLAY, times=2, radius=64)
check("no place told: the nearest water, as ever", [o for o, _ in l.asked] == ["use"] and l.asked[0][1]["radius"] == 64, l.asked)
(gtnh.body.WORLDS / "127.0.0.1-25999" / "water.json").write_text(json.dumps(WELL))
l = Lake()
a = dip(l, on="minecraft:water", with_=CLAY, times=2, radius=64)
check("told: he goes there first, and looks no farther than 14 about it", a["ok"] and [o for o, _ in l.asked] == ["goto", "use"] and l.asked[0][1] == {"to": [150, 63, 370], "range": 4} and l.asked[1][1]["radius"] == 14 and l.asked[1][1]["times"] == 2, l.asked)
l = Lake(way=False)
a = dip(l, on="minecraft:water", with_=CLAY, times=2)
check("no way there: no water is taken at all", not a["ok"] and "none is taken elsewhere" in a["error"] and [o for o, _ in l.asked] == ["goto"], (a, l.asked))
l = Lake()
check("a bucket on the field's water by its place: refused", not dip(l, at=[180, 62, 390], with_=CLAY)["ok"] and not l.asked, l.asked)
for a in ({"at": [150, 62, 372], "with_": CLAY}, {"at": [180, 63, 390], "with_": "hand"}, {"at": [180, 62, 390], "with_": "minecraft:water_bucket"}, {"on": "minecraft:farmland", "with_": "x:seed"}):
    l = Lake()
    check(f"as ever: {a}", dip(l, **a)["ok"] and [o for o, _ in l.asked] == ["use"], l.asked)
file = gtnh.body.WORLDS / "127.0.0.1-25999" / "water.json"
file.write_text('{"at": [150, 63')
l = Lake()
check("the file half written: what it said before holds", dip(l, on="minecraft:water", with_=CLAY)["ok"] and [o for o, _ in l.asked] == ["goto", "use"], l.asked)

# A place used up: the next one told.
A, B, C = [150, 63, 370], [131, 63, 361], [123, 63, 401]
file.write_text(json.dumps({**WELL, "more": [B, C]}))


class Shores(Lake):
    """So many buckets are left at each place."""
    late, but = 0, ""

    def __init__(self, left, shut=()):
        super().__init__()
        self.left, self.shut, self.here = {tuple(k): n for k, n in left}, [tuple(s) for s in shut], None

    async def order(self, o, name=None, **a):
        self.asked.append((o, a))
        if o == "goto":
            if tuple(a["to"]) in self.shut:
                return {"ok": False, "kind": "unreachable", "error": "no way to there"}
            self.here = tuple(a["to"])
            return {"ok": True}
        n = min(a.get("times", 1), self.left[self.here])
        if self.late:       # (Not seen yet by who has just come.)
            self.late -= 1
            n = 0
        self.left[self.here] -= n
        r = {"ok": n == a.get("times", 1), "times": n, "at": [list(self.here)] * n, "gained": {"full": n} if n else {}, "lost": {"empty": n} if n else {}}
        return r if r["ok"] else {**r, "kind": "unseen", "error": "no more minecraft:water within 14 blocks" + self.but}


def fill(l, n, memory):
    b = Body(l, "Bram")
    b.run = types.SimpleNamespace(memory=memory, note=None, doing="", waiting=None)
    a = asyncio.run(b.attempt("use", on="minecraft:water", with_=CLAY, times=n, radius=64))
    went, l.asked = [q["to"] for o, q in l.asked if o == "goto"], []
    return a, went


l, kept = Shores([(A, 5), (B, 4), (C, 9)]), {}
a, went = fill(l, 2, kept)
check("water at the first place: only there", a["ok"] and a["times"] == 2 and went == [A], (a, went))
a, went = fill(l, 5, kept)
check("it runs out on the way: the rest at the next, and all of it told", a["ok"] and a["times"] == 5 and went == [A, B] and a["gained"] == {"full": 5} and a["lost"] == {"empty": 5} and len(a["at"]) == 5, (a, went))
a, went = fill(l, 1, kept)
check("the next bucket: straight to where there is some", a["ok"] and went == [B], (a, went))
a, went = fill(l, 12, kept)
check("all used up: said, with what was got", not a["ok"] and a["times"] == 10 and "NO WATER IS LEFT" in a["error"] and a["kind"] == "unseen" and went == [B, C], (a, went))
l.left[tuple(A)] = 3
kept["dry"] = {k: t - 3700 for k, t in kept["dry"].items()}
a, went = fill(l, 1, kept)
check("  and after an hour all are asked anew", a["ok"] and went == [A], (a, went))
l, kept = Shores([(A, 5), (B, 4), (C, 0)], shut=[A]), {}
a, went = fill(l, 1, kept)
check("no way to the first: the next, and the first is not taken for a dry one", a["ok"] and went == [A, B] and not kept["dry"], (a, went, kept))
l = Shores([(A, 5), (B, 4), (C, 0)], shut=[A, B, C])
a, went = fill(l, 1, {})
check("no way to any: none is taken", not a["ok"] and "none is taken elsewhere" in a["error"] and went == [A, B, C], (a, went))

l, kept = Shores([(A, 0), (B, 4), (C, 0)]), {}
fill(l, 1, kept)
check("the mark of a place used up can be written down with the rest that is kept", list(json.loads(json.dumps(kept))["dry"]) == ["150 63 370"], kept)
l, kept = Shores([(A, 5), (B, 4), (C, 0)]), {}
l.late = 1
a, went = fill(l, 1, kept)
check("water that only shows after a moment: taken there, and nothing marked", a["ok"] and went == [A] and not kept["dry"], (a, went, kept))
l, kept = Shores([(A, 0), (B, 4), (C, 0)]), {}
l.but = " that could be used (2 could not)"
a, went = fill(l, 1, kept)
check("water there that could not be used: the next place, and the first is not taken for a dry one", a["ok"] and went == [A, B] and not kept["dry"], (a, went, kept))


async def both(l, kept, n):
    """Several at once, and what each got."""
    async def one(name):
        b = Body(Turns(l), name)
        b.run = types.SimpleNamespace(memory=kept, note=None, doing="", waiting=None)
        return await b.attempt("use", on="minecraft:water", with_=CLAY, times=n, radius=64)
    return await asyncio.gather(*(one(f"n{i}") for i in range(4)))


class Turns:
    """One agent's line to the shores all share: each stands where he went, and every answer lets the others go on."""
    def __init__(self, shores):
        self.shores, self.here, self._out = shores, None, shores._out

    async def order(self, o, name=None, **a):
        await asyncio.sleep(0.01)
        self.shores.here = self.here
        r = await self.shores.order(o, name, **a)
        self.here = self.shores.here
        return r


l, kept = Shores([(A, 5), (B, 4), (C, 9)]), {}
got = asyncio.run(both(l, kept, 4))
check("four at once while two places run out: each gets all he wants, and just those two are marked", all(a["ok"] and a["times"] == 4 for a in got) and sorted(kept["dry"]) == sorted(["150 63 370", "131 63 361"]), (got, kept, l.left))

HALL = [222, 63, 478]
file.write_text(json.dumps({**WELL, "more": [B], "there": [{"box": [176, 440, 240, 530], "at": HALL}]}))
for pos, left, to, ok in ([203, 65, 502], 3, [HALL], True), ([203, 65, 502], 0, [HALL], False), ([184, 64, 377], 3, [A, B], True), (None, 3, [A, B], True):
    l = Shores([(A, 0), (B, 5), (HALL, left)])
    was = l.order

    async def order(o, name=None, was=was, pos=pos, **a):
        return {"ok": bool(pos), "pos": pos} if o == "state" else await was(o, name, **a)

    l.order = order
    a, went = fill(l, 1, {})
    check(f"who is at {pos}: taken at {to}", a["ok"] == ok and went == to, (a, went))

# All places used up: nobody walks to them again for an hour, but a fresh one counts at once.
class Dry(Lake):
    async def order(self, o, name=None, **a):
        self.asked.append((o, a))
        if o == "use" and self.asked[-2][1].get("to") != [9, 63, 9]:
            return {"ok": False, "error": "no more minecraft:water within 14 blocks"}
        return {"ok": True, "times": a.get("times", 1)}


def thirsty(l, keep):
    b = Body(l, "Bram", types.SimpleNamespace(memory=keep, result={}, note=None))

    async def sleep(*_): pass
    b.sleep = sleep
    return asyncio.run(b.attempt("use", on="minecraft:water", with_=CLAY, times=2))


file.write_text(json.dumps({**WELL, "more": [[126, 63, 401]]}))
keep, l = {}, Dry()
a = thirsty(l, keep)
check("both places are found used up, and that is said", "NO WATER IS LEFT" in a["error"] and len(keep["dry"]) == 2, (a, keep))
l = Dry()
a = thirsty(l, keep)
check("  the next one does not walk there at all", "no water known at [150, 63, 370], [126, 63, 401]" in a["error"] and not l.asked, (a, l.asked))
file.write_text(json.dumps({**WELL, "more": [[126, 63, 401], [9, 63, 9]]}))
l = Dry()
a = thirsty(l, keep)
check("  a fresh place told is gone to at once, and to no other", a["ok"] and [q["to"] for o, q in l.asked if o == "goto"] == [[9, 63, 9]], (a, l.asked))
file.write_text(json.dumps({**WELL, "more": [[126, 63, 401]]}))
for k in keep["dry"]:
    keep["dry"][k] -= 3700
l = Dry()
thirsty(l, keep)
check("  after an hour they are tried again", sum(o == "goto" for o, _ in l.asked) == 2, l.asked)

# Over the dry points told of a place, there and back.
class Walk(Lake):
    def __init__(self, pos, bad=()):
        super().__init__()
        self.pos, self.bad = pos, [list(b) for b in bad]

    async def order(self, o, name=None, **a):
        if o == "state":
            return {"ok": True, "pos": self.pos}
        self.asked.append((o, a))
        if o == "goto":
            if a["to"] in self.bad:
                return {"ok": False, "error": "no way to there"}
            self.pos = a["to"]
        return {"ok": True, "times": a.get("times", 1)}


P = [[188, 64, 376], [195, 64, 393], [195, 64, 411], [194, 64, 440], [185, 63, 438]]
Q = [[190, 65, 500], [185, 64, 470], [185, 63, 438]]
file.write_text(json.dumps({**WELL, "at": P[-1], "approach": {"185 63 438": [P, Q]}}))
walked = lambda l: [q["to"] for o, q in l.asked if o == "goto"]
for what, pos, there in (("from the chests, all the way", [184, 64, 377], P), ("from halfway, the nearest point first", [196, 64, 409], P[2:]), ("from the hall, by the hall's way", [203, 65, 502], Q), ("who is there walks nowhere far", [185, 63, 438], P[-1:])):
    l = Walk(pos)
    a = dip(l, on="minecraft:water", with_=CLAY, times=2)
    check(f"dry points: {what}", a["ok"] and a["times"] == 2 and walked(l) == there + there[::-1] and all(q["walk"] for o, q in l.asked if o == "goto"), l.asked)
l = Walk([184, 64, 377], [P[1]])
a = dip(l, on="minecraft:water", with_=CLAY, times=2)
check("  one that cannot be come to is passed over", a["ok"] and "use" in [o for o, _ in l.asked], l.asked)
l = Walk([184, 64, 377], P[1:3])
a = dip(l, on="minecraft:water", with_=CLAY, times=2)
check("  two on end: no water, and no way of his own", not a["ok"] and "no way to where water is taken" in a["error"] and walked(l) == P[:3], (a, l.asked))
l = Walk([184, 64, 377], P[-2:])
a = dip(l, on="minecraft:water", with_=CLAY, times=2)
check("  nor when he does not come to the place itself", not a["ok"] and "use" not in [o for o, _ in l.asked], (a, l.asked))
l = Walk([184, 64, 377], P[-1:])
a = dip(l, on="minecraft:water", with_=CLAY, times=2)
check("  nor with the last point alone out of reach", not a["ok"] and "use" not in [o for o, _ in l.asked], (a, l.asked))
file.write_text(json.dumps({**WELL, "approach": {"185 63 438": [P]}}))
l = Walk([184, 64, 377])
a = dip(l, on="minecraft:water", with_=CLAY, times=2)
check("  a place without any: as ever", a["ok"] and [o for o, _ in l.asked] == ["goto", "use"] and "walk" not in l.asked[0][1], l.asked)

# Nobody breaks a way through a field.
(gtnh.body.WORLDS / "127.0.0.1-25999" / "water.json").write_text(json.dumps({**WELL, "fields": [{"box": [170, 385, 193, 398], "out": [175, 63, 385]}]}))


class Field(Lake):
    def __init__(self, at, wet, way=True):
        super().__init__(way)
        self.at, self.wet = at, wet

    async def order(self, o, name=None, **a):
        if o in ("state", "block"):
            return {"ok": True, "pos": self.at, "id": "minecraft:water" if self.wet else "minecraft:air"}
        return await super().order(o, name, **a)


def send(l, order, **a):
    return asyncio.run(Body(l, "Nia").attempt(order, **a))


OUT, CHESTS = ("goto", {"to": [175, 63, 385], "range": 1, "walk": True}), [184, 64, 377]
l = Field([181.5, 62.2, 389.5], True)
send(l, "stow", what=["x"], near=CHESTS)
check("in the field's water: he swims to its bank first", l.asked == [OUT, ("stow", {"what": ["x"], "near": CHESTS})], l.asked)
l = Field([181.5, 62.2, 389.5], True, way=False)
a = send(l, "stow", what=["x"], near=CHESTS)
check("no way to the bank: he stays, and breaks none", not a["ok"] and l.asked == [OUT], (a, l.asked))
l = Field([181.5, 63, 389.5], False)
send(l, "goto", to=CHESTS)
check("on the field's ground: on foot only", l.asked == [("goto", {"to": CHESTS, "walk": True})], l.asked)
l = Field([184.5, 64, 377.5], False)
send(l, "goto", to=[180, 63, 390])
check("to the field: on foot only", l.asked == [("goto", {"to": [180, 63, 390], "walk": True})], l.asked)
l = Field([181.5, 62.2, 389.5], True)
send(l, "use", on="minecraft:water", with_=CLAY, times=1)
check("from the field's water to the well: out by the bank as well", [o for o, _ in l.asked] == ["goto", "goto", "use"] and l.asked[0] == OUT and l.asked[1][1].get("walk"), l.asked)
for at, wet in (([184.5, 64, 377.5], False), ([150.5, 62, 372.5], True)):
    l = Field(at, wet)
    send(l, "goto", to=[150, 63, 360])
    check(f"elsewhere as ever, {at}", l.asked == [("goto", {"to": [150, 63, 360]})], l.asked)

# A dig of an ore takes the pickaxe to hand, and none is broken for nothing.
STONE = {"slot": 3, "id": "minecraft:cobblestone", "meta": 0}
TOOL = lambda slot, meta, level, broken=0: {"slot": slot, "id": "TConstruct:pickaxe", "meta": meta, "tool": {"HarvestLevel": level, "TotalDurability": 285, "Damage": 9, "Broken": broken}}


class Mine:
    def __init__(self, *bag, id="gregtech:gt.blockores2", ticks=7):
        self.bag, self.id, self.ticks, self.asked = bag, id, ticks, []

    async def order(self, o, name=None, **a):
        if o == "state":
            return {"ok": True, "held": 3, "inventory": list(self.bag)}
        if o == "block":
            return {"ok": True, "id": self.id, "hardness": 1.5}
        self.asked.append((o, a))
        if o == "dig" and self.ticks > a.get("ticks", 1200):
            return {"ok": False, "error": f"{self.id} would take {self.ticks} ticks with what is in hand (the limit given: {a['ticks']})"}
        return {"ok": True}


AT = [729, 23, 96]
TRIAL, DIG = ("dig", {"at": AT, "ticks": 1}), ("dig", {"at": AT})
l = Mine(STONE, TOOL(4, 48, 3), TOOL(8, 2, 1))
check("a stone in hand, an ore before him: the best pickaxe first", send(l, "dig", at=AT)["ok"] and l.asked == [("equip", {"what": "TConstruct:pickaxe@48"}), TRIAL, DIG], l.asked)
l = Mine(TOOL(3, 48, 3))
check("  it is in hand already: not asked for again", send(l, "dig", at=AT)["ok"] and l.asked == [TRIAL, DIG], l.asked)
l = Mine(TOOL(3, 48, 1), TOOL(4, 2, 3))
check("  the one in hand does, and is not changed for a better one", send(l, "dig", at=AT)["ok"] and l.asked == [TRIAL, DIG], l.asked)


class Weak(Mine):
    """What is in hand at first is too weak, what is taken to hand is not."""
    async def order(self, o, name=None, **a):
        if o == "equip":
            self.ticks = 7
        return await super().order(o, name, **a)


l = Weak(TOOL(3, 48, 1), TOOL(4, 2, 3), ticks=1500)
check("  the one in hand is too weak: the better one", send(l, "dig", at=AT)["ok"] and l.asked == [TRIAL, ("equip", {"what": "TConstruct:pickaxe@2"}), TRIAL, DIG], l.asked)
l = Mine(STONE, TOOL(4, 48, 3, broken=1))
a = send(l, "dig", at=AT)
check("no pickaxe that works: refused in words", not a["ok"] and a["kind"] == "tool" and "gets the drops" in a["error"] and not l.asked, (a, l.asked))
l = Mine(STONE, TOOL(8, 2, 1), ticks=1500)
a = send(l, "dig", at=AT)
check("a pickaxe too weak: refused, and the ore stands", not a["ok"] and "too weak" in a["error"] and DIG not in l.asked, (a, l.asked))
l = Mine(STONE)
check("told that the drop may be lost: by hand", send(l, "dig", at=AT, anyhow=True)["ok"] and l.asked == [DIG], l.asked)
l = Mine(STONE, TOOL(4, 48, 3), id="minecraft:stone")
check("no ore: with what is held, as ever", send(l, "dig", at=AT)["ok"] and l.asked == [DIG], l.asked)


class Bag(Mine):
    """As the mod has it: `equip` takes the first of a number."""
    own = True      # (False: a chest stands open, whose slots come first.)

    def __init__(self, *bag, **k):
        super().__init__(*(dict(i) for i in bag), **k)
        self.held = 3

    async def order(self, o, name=None, **a):
        if o == "state":
            return {"ok": True, "held": self.held, "inventory": list(self.bag), "window": {"own": self.own}}
        slot = None
        if o == "close":
            self.own = True
        if o == "equip":
            slot = next(i["slot"] for i in self.bag if f"{i['id']}@{i['meta']}" == a["what"])
        if o == "select":
            self.held = a["slot"]
        if o == "click":
            assert self.own and a["mode"] == 2 and 9 <= a["slot"] < 36 and a["button"] < 9
            for i in self.bag:
                i["slot"] = {a["slot"]: a["button"], a["button"]: a["slot"]}.get(i["slot"], i["slot"])
        if slot is not None:
            self.held = slot
        now = next((i for i in self.bag if i["slot"] == self.held), {})
        self.ticks = 7 if (now.get("tool") or {}).get("HarvestLevel", 0) >= 1 else 1500
        return await super().order(o, name, **a)


for where, slot in ("at the belt", 5), ("in the bag", 20):
    l = Bag(TOOL(4, 0, 0), TOOL(slot, 0, 1), TOOL(6, 0, 0))
    send(l, "equip", what="TConstruct:pickaxe@0")
    now = next(i for i in l.bag if i["slot"] == l.held)
    check(f"two pickaxes worn alike, the better one {where}: that one comes to hand", now["tool"]["HarvestLevel"] == 1 and len(l.asked) == 2, l.asked)
    l = Bag(TOOL(4, 0, 0), TOOL(slot, 0, 1))
    check("  and so for the dig of an ore", send(l, "dig", at=AT)["ok"] and DIG in l.asked, l.asked)
l = Bag(TOOL(4, 0, 0), TOOL(20, 0, 1))
l.own = False
send(l, "equip", what="TConstruct:pickaxe@0")
check("  with a chest open: that is closed first, and nothing of it touched", l.own and next(i for i in l.bag if i["slot"] == l.held)["tool"]["HarvestLevel"] == 1, l.asked)
l = Bag(TOOL(4, 0, 1), TOOL(5, 0, 1))
send(l, "equip", what="TConstruct:pickaxe@0")
check("  both as good: no more is done", len(l.asked) == 1, l.asked)
l = Bag(TOOL(4, 0, 0), TOOL(5, 0, 2, broken=1))
send(l, "equip", what="TConstruct:pickaxe@0")
check("  the better one is broken: left alone", len(l.asked) == 1 and l.held == 4, l.asked)

# Redstone lights up under the first blow.
class Glow(Mine):
    def __init__(self, then, **k):
        super().__init__(TOOL(3, 48, 3), id="etfuturum:deepslate_redstone_ore", **k)
        self.then = then

    async def order(self, o, name=None, **a):
        if o == "dig" and "ticks" not in a and self.then:
            self.asked.append((o, a))
            self.id = self.then.pop(0)
            return {"ok": False, "error": "the block changed under the dig"}
        return await super().order(o, name, **a)


LIT = "etfuturum:deepslate_lit_redstone_ore"
l = Glow([LIT])
check("redstone that lights up under the dig: struck again", send(l, "dig", at=AT)["ok"] and l.asked == [TRIAL, DIG, DIG], l.asked)
l = Glow(["minecraft:gravel"])
check("something else has come there: said, and not dug", not send(l, "dig", at=AT)["ok"] and l.asked == [TRIAL, DIG], l.asked)
l = Glow([LIT] * 9)
check("  and not for ever", not send(l, "dig", at=AT)["ok"] and l.asked.count(DIG) == 4, l.asked)



# Somebody walks between him and the machine.
class Crowd(Line):
    def __init__(self, hidden, error="the gregtech:gt.blockmachines at 144 69 325 is not in sight"):
        super().__init__()
        self.hidden, self.error = hidden, error

    async def order(self, o, name=None, **a):
        if o in ("tend", "use") and self.hidden > 0:
            self.asked.append(o)
            self.hidden -= 1
            return {"ok": False, "error": self.error}
        return await super().order(o, name, **a)


async def at_once(self, *_): pass
SLEEPS, Body.sleep = Body.sleep, at_once
FROM = [144, 69, 325]
for order, more in ("tend", {}), ("use", {"with": "minecraft:stick"}):
    l = Crowd(2)
    check(f"{order}: hidden for two seconds, tried again, and he stays where he is", send(l, order, at=FROM, **more)["ok"] and l.asked == [order] * 3, l.asked)
l = Crowd(99)
check("  hidden for good: said after four times", not send(l, "tend", at=FROM)["ok"] and l.asked == ["tend"] * 4, l.asked)
l = Crowd(1)
check("  several clicks may be done in part: not again", not send(l, "use", at=FROM, times=3)["ok"] and l.asked == ["use"], l.asked)
l = Crowd(1, "side 1 of the minecraft:stone at 1 2 3 is not in sight: go to where it is first")
check("  nor what he has to walk for", not send(l, "use", at=FROM, side=1)["ok"] and l.asked == ["use"], l.asked)
l = Crowd(1, "the chest at 1 2 3 is in use by Bram all this while")
check("  nor any other refusal", not send(l, "tend", at=FROM)["ok"] and l.asked == ["tend"], l.asked)
Body.sleep = SLEEPS

print("bad:", bad)
sys.exit(bad > 0)
