#!/usr/bin/env python3
"""scripts/routines/tap.py against a pretend grove: python tests/tap.py   Nothing here is shown to work in the game."""
import asyncio, importlib.util, math, pathlib, random, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
from gtnh import Failed
spec = importlib.util.spec_from_file_location("tap", ROOT / "scripts" / "routines" / "tap.py")
tap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tap)
STORE, FAR = [0, 64, 0], {2: (0, -1), 3: (0, 1), 4: (-1, 0), 5: (1, 0)}


class Body:
    """Ground at y 63, trunks on it, and water where told. A click counts only from the side it is meant for, within 4.5 of the eyes."""

    def __init__(self, wood, water=(), chest=1, uses=99, carried=None, breaks=()):
        self.wood, self.water, self.uses, self.breaks = dict(wood), set(water), uses, list(breaks)
        self.has, self.chest, self.pos, self.lies, self.clicks, self.result, self.orders = dict(carried or {}), chest, [0.5, 64, 0.5], [], [], {}, []
        self.asked, self.hand, self.deep, self.free, self.slow = [], None, False, 9, 0

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    async def sleep(self, *_): pass
    async def pulse(self): return {"pos": self.pos, "carries": dict(self.has), "free": self.free}
    async def count(self, kind): return sum(n for k, n in self.has.items() if k == kind or k.split("@")[0] == kind)
    async def come_to(self, p): self.pos = [p[0] + .5, 64, p[2] + .5]

    async def fetch(self, store, take):
        if not self.chest:
            return {}
        self.chest -= 1
        self.has["IC2:itemTreetap@1"] = 1
        return {"IC2:itemTreetap@1": 1}

    async def stow(self, store, what):
        self.stowed = {k: self.has.pop(k) for k in what}

    async def block(self, at):
        at = tuple(at)
        if at in getattr(self, "leaves", ()):
            return {"id": tap.LEAF, "hardness": .2}
        if at in self.wood:
            return {"id": tap.WOOD, "meta": self.wood[at], "hardness": 1}
        if at in self.water:
            return {"id": "minecraft:water", "meta": 0, "hardness": 100}
        return {"id": "minecraft:grass", "hardness": .6} if at[1] <= 63 else {"id": "minecraft:air", "air": True}

    async def attempt(self, o, **a):
        self.orders.append(o)
        self.asked.append((o, a))
        if o == "find":
            hits = [{"at": list(c), "id": tap.WOOD, "meta": 0, "blockMeta": m} for c, m in self.wood.items() if math.dist(c, self.pos) <= a["radius"]]
            return {"ok": True, "nearest": sorted(hits, key=lambda h: math.dist(h["at"], self.pos))[:a["limit"]]}
        if o == "goto":
            if self.breaks and tuple(a["to"][::2]) in self.breaks:
                return {"ok": False, "error": "no way to it", "kind": "unreachable"}
            if self.slow and math.dist(self.pos, a["to"]) > 50:
                self.slow -= 1
                self.pos = [(p + q) / 2 for p, q in zip(self.pos, a["to"])]
                return {"ok": False, "error": "out of time on the way", "kind": "time"}
            self.pos = list(a["to"]) if len(a["to"]) == 3 else [a["to"][0], 64, a["to"][1]]
            for e in [e for e in self.lies if math.dist(e[0], self.pos) < 1.4]:
                self.lies.remove(e)
                k = tap.RESIN if e[1] else tap.SAPLING + "@0"
                self.has[k] = self.has.get(k, 0) + (e[1] or 1)
        if o == "dig":
            self.leaves.remove(tuple(a["at"]))
            self.lies.append([[a["at"][0] + .5, 64, a["at"][2] + .5], 0])
        if o == "equip":
            self.hand = a["what"]
        if o == "entities":
            return {"ok": True, "entities": [{"pos": p, "item": {"id": "IC2:itemHarz" if n else tap.SAPLING, "count": n or 1}} for p, n in self.lies] + [{"pos": self.pos, "item": {"id": "minecraft:egg"}}, {"pos": self.pos, "type": "Cow"}]}
        if o == "use":
            c, side = tuple(a["at"]), a["side"]
            dx, dz = FAR[side]
            off = (self.pos[0] - c[0] - .5) * dx + (self.pos[2] - c[2] - .5) * dz
            if off < .5 or math.dist((self.pos[0], self.pos[1] + 1.62, self.pos[2]), (c[0] + .5, c[1] + .5, c[2] + .5)) > 5 or not self.uses or self.hand != tap.TAP:
                return {"ok": False, "error": "side %d is not in sight" % side, "kind": "unreachable"}
            for l in getattr(self, "leaves", ()):
                if l[1] == c[1] and any(l[0] == c[0] + k * dx and l[2] == c[2] + k * dz for k in (1, 2)):
                    return {"ok": False, "error": "the block at %d %d %d is not in sight: IC2:blockRubLeaves at %d %d %d is in the way" % (*c, *l), "kind": "unreachable"}
            self.clicks.append((c, self.wood[c]))
            self.uses -= 1
            if not self.uses:
                self.has = {k: n for k, n in self.has.items() if "Treetap" not in k}
            if self.wood[c] == side:
                self.wood[c] += 6
                self.lies.append([[c[0] + .5 + 1.5 * dx, 59 if self.deep else 64, c[2] + .5 + 1.5 * dz], random.randint(1, 3)])
        return {"ok": True}


def grove(n, at=(100, 100), spots=(3, 1, 9, 5)):
    """Trees of six logs in a row, eight apart, with these metas from the second log up."""
    return {(at[0] + 8 * i, 64 + k, at[1]): ([1, *spots, 0] + [0] * 6)[k] for i in range(n) for k in range(6)}


failed = 0


def check(name, ok, *what):
    global failed
    failed += not ok
    print("ok " if ok else "BAD", name, *(what if not ok else ()))


def go(b, count, **a):
    try:
        return asyncio.run(tap.run(b, count, **a)), None
    except Failed as e:
        return None, e


random.seed(4)
b = Body(grove(12)); wood = set(b.wood)
r, e = go(b, 16, near=[100, 64, 100], store=STORE, radius=100)
check("enough is brought", r and r["got"] >= 16 and b.stowed[tap.RESIN] == r["got"], r, e)
check("no more than one spot over", r and r["got"] < 16 + 3, r)
check("only wet spots are clicked, each once", all(m in FAR for _, m in b.clicks) and len(b.clicks) == len(set(b.clicks)), b.clicks)
check("nothing is broken", set(b.wood) == wood and not {"gather", "dig", "break", "place"} & set(b.orders), set(b.orders))
on_foot = lambda b: all(a.get("walk") for o, a in b.asked if o == "goto") and not any({"with", "go", "times"} & set(a) for o, a in b.asked if o == "use") and "collect" not in b.orders
check("nothing is asked for that breaks a way where none goes", on_foot(b), b.asked)
check("the treetap goes back", "IC2:itemTreetap@1" in b.stowed, b.stowed)

b = Body(grove(1, spots=(3, 0, 0, 0))); b.leaves = {(100, 65, 101), (100, 65, 102), (100, 66, 101)}; wood = set(b.wood)
r, e = go(b, 1, near=[100, 64, 100], store=STORE)
dug = [a["at"] for o, a in b.asked if o == "dig"]
check("leaves before a spot are broken, no other, and the sapling is brought", r and r["tapped"] == 1 and b.leaves == {(100, 66, 101)} and len(dug) == 2 and set(b.wood) == wood and b.stowed.get(tap.SAPLING + "@0"), r, e, dug)
b = Body(grove(1, spots=(3, 0, 0, 0))); b.leaves = {(100, 65, 101), (100, 65, 102)}
tap.LEAVES = 1
r, e = go(b, 1, near=[100, 64, 100], store=STORE)
check("  but not many", e and not b.clicks and b.leaves, r, e, b.leaves)
tap.LEAVES = 3
b = Body(grove(1, spots=(3, 0, 0, 0))); b.leaves = {(100, 63, 101 + k) for k in range(3)}
r, e = go(b, 1, near=[100, 64, 100], store=STORE)
check("nobody stands on leaves", e and "no place to stand" in str(e) and len(b.leaves) == 3, e)

b = Body(grove(3))
r, e = go(b, 40, near=[100, 64, 100], store=STORE)
check("a grove tapped out: what there is is brought, and it says so", e and e.kind == "unseen" and b.stowed[tap.RESIN] == b.result["got"] and b.result["tapped"] == 6, e, b.result)

b = Body(grove(1, spots=(9, 8, 10, 11)))
r, e = go(b, 4, near=[100, 64, 100], store=STORE)
check("dry spots are left alone", e and e.kind == "unseen" and not b.clicks, e, b.clicks)

b = Body(grove(1, spots=(3, 0, 0, 0)), water=[(100, y, 100 + k) for y in (63, 62, 61, 60, 59, 58) for k in (1, 2, 3)])
r, e = go(b, 1, near=[100, 64, 100], store=STORE)
check("nobody stands on water", e and "no place to stand" in str(e) and not b.clicks, e)

b = Body(grove(1, spots=(3, 0, 0, 0)), breaks=[(100.5, 102.5)])
r, e = go(b, 1, near=[100, 64, 100], store=STORE)
check("no way to one place: the next is tried", r and r["got"] >= 1 and b.pos[2] == 101.5 or b.stowed, r, e)

b = Body(grove(12), uses=3)
r, e = go(b, 40, near=[100, 64, 100], store=STORE, radius=100)
check("a worn out treetap: what there is is brought", e and e.kind == "missing" and b.stowed[tap.RESIN] >= 3 and len(b.clicks) == 3, e)

b = Body(grove(2), chest=0)
check("no treetap", (e := go(b, 4, near=[100, 64, 100], store=STORE)[1]) and e.kind == "missing" and not b.clicks, e)
b = Body(grove(2), carried={"IC2:itemTreetap@0": 1})
r, e = go(b, 2, near=[100, 64, 100], store=STORE)
check("his own treetap he keeps", r and "IC2:itemTreetap@0" in b.has, r, b.has)

b = Body(grove(1))
check("kept away from", (e := go(b, 4, near=[100, 64, 100], store=STORE, avoid=[[90, 90, 110, 110]])[1]) and e.kind == "args" and not b.orders, e)
b = Body({**grove(1), **grove(1, at=(130, 100))})
r, e = go(b, 40, near=[100, 64, 100], store=STORE, avoid=[[120, 90, 140, 110]])
check("trees in ground to keep away from are left", e and all(c[0] == 100 for c, _ in b.clicks) and b.clicks, b.clicks)
b = Body(grove(2)); b.deep = True
r, e = go(b, 4, near=[100, 64, 100], store=STORE)
check("nobody goes down a hole after resin", e and e.kind == "unseen" and all(a["to"][1] >= 61 for o, a in b.asked if o == "goto") and len(b.clicks) == 4, e, b.asked)
b = Body(grove(2)); b.free = 0
r, e = go(b, 4, near=[100, 64, 100], store=STORE)
check("no room: no spot is tapped for nothing", e and e.kind == "full" and not b.clicks, e, b.clicks)
b = Body(grove(2, at=(300, 300))); b.slow = 2
r, e = go(b, 2, near=[300, 64, 300], store=STORE)
check("a long way is walked in several goes", r and on_foot(b), r, e)
b = Body(grove(2), breaks=[(100, 100)])
r, e = go(b, 2, near=[100, 64, 100], store=STORE)
check("no way on foot to the grove: it says so, and the treetap goes home", e and e.kind == "unreachable" and not b.clicks and "IC2:itemTreetap@1" in b.stowed, e)
check("soil and mudstone are ground, oil and mud are none", [bool(tap.WET.search(i)) for i in ("a:soil", "a:mudstone", "a:oil", "BiomesOPlenty:mud", "minecraft:water")] == [False, False, True, True, True])

# `gather` for resin, as the scheduler has it done.
from types import SimpleNamespace
from gtnh.runner import Routines
RUNS = Routines(ROOT / "scripts" / "routines")
KIND = "IC2:itemTreetap@0"


def gather(b, count=4, near=(100, 64, 100), **a):
    async def counts(kinds): return {k: await b.count(k.split("@")[0]) for k in kinds}
    b.run, b.counts = SimpleNamespace(routines=RUNS), counts
    try:
        return asyncio.run(RUNS.get("gather").run(b, tap.WOOD, count, want=tap.RESIN, near=list(near), store=STORE, tools=[KIND], **a)), None
    except Failed as e:
        return None, e


b = Body(grove(3), chest=9); wood = set(b.wood)
r, e = gather(b)
check("gather for resin taps", r and r["got"] >= 4 and tap.RESIN not in b.has and set(b.wood) == wood, r, e)
check("  the treetap goes back", not any("Treetap" in k for k in b.has), b.has)
r, e = gather(b, 40)
check("  less than was asked for is good too", r and 0 < r["got"] < 40, r, e)
r, e = gather(b)
check("  tapped out, the next is sent elsewhere, and nobody goes to look", e and e.kind == "unreachable" and str(e).startswith("nothing new of resin at 100 64 100, it was"), e)
check("  and the treetap goes back", not any("Treetap" in k for k in b.has), b.has)
b = Body(grove(3), chest=9, uses=2)
r, e = gather(b, 40)
check("  a treetap that breaks on the way: what came till then is home, and good", r and 2 <= r["got"] <= 6 and tap.RESIN not in b.has and b.stowed[tap.RESIN] == r["got"] and len(b.clicks) == 2, r, e)
b = Body(grove(3), chest=0)
r, e = gather(b, 40)
check("  none to be had: said, and nothing is good about it", e and e.kind == "missing", r, e)
r, e = gather(Body({}))
check("  no tree there at all: it is looked for", e and e.kind == "unseen", e)
r, e = gather(Body(grove(1, at=(8, 8), spots=(9, 0, 0, 0))), near=STORE)
check("  nor does the place by the chests count as one where it grows", e and e.kind == "unseen", e)


def logs(want, what=tap.WOOD):
    """What a job for logs asks the mod for: as ever, whatever the trees are."""
    b, asked = Body(grove(3), chest=9), []

    async def get(**a):
        asked.append((a["what"], a["want"]))
        b.has["IC2:blockRubWood@0"] = a["count"]
        return {"ok": True, "got": a["count"], "gained": {"IC2:blockRubWood@0": a["count"]}}

    async def counts(kinds): return {k: await b.count(k.split("@")[0]) for k in kinds}
    async def nothing(*_, **k): return {}
    b.run, b.counts, b.get, b.pocket, b.state = SimpleNamespace(routines=RUNS), counts, get, nothing, b.pulse
    b.has["minecraft:dirt"] = 64
    return asyncio.run(RUNS.get("gather").run(b, what, 4, want=want, near=[100, 64, 100], store=STORE)), asked, b.clicks


for want, what in (None, tap.WOOD), ("IC2:blockRubWood@0", tap.WOOD), (None, "ore:logWood"), ("minecraft:log@0", "minecraft:log"):
    try:
        r, asked, clicks = logs(want, what)
    except Exception as e:
        r, asked, clicks = None, repr(e), None
    check(f"a job for logs ({what}, {want}) is felled, and nothing tapped", r and asked == [("minecraft:log|minecraft:log2" if what == "ore:logWood" else what, want)] and not clicks, r, asked)
print("all well" if not failed else "%d BAD" % failed)
sys.exit(bool(failed))
