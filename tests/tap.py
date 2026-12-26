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
        self.has, self.chest, self.pos, self.lies, self.clicks, self.result, self.orders = dict(carried or {}), chest, [0.5, 64, 0.5], 0, [], {}, []

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    async def sleep(self, *_): pass
    async def pulse(self): return {"pos": self.pos, "carries": dict(self.has)}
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
        if at in self.wood:
            return {"id": tap.WOOD, "meta": self.wood[at], "hardness": 1}
        if at in self.water:
            return {"id": "minecraft:water", "meta": 0, "hardness": 100}
        return {"id": "minecraft:grass", "hardness": .6} if at[1] <= 63 else {"id": "minecraft:air", "air": True}

    async def attempt(self, o, **a):
        self.orders.append(o)
        if o == "find":
            hits = [{"at": list(c), "id": tap.WOOD, "meta": 0, "blockMeta": m} for c, m in self.wood.items() if math.dist(c, self.pos) <= a["radius"]]
            return {"ok": True, "nearest": sorted(hits, key=lambda h: math.dist(h["at"], self.pos))[:a["limit"]]}
        if o == "goto":
            if self.breaks and tuple(a["to"][::2]) in self.breaks:
                return {"ok": False, "error": "no way to it", "kind": "unreachable"}
            self.pos = list(a["to"])
        if o == "use":
            c, side = tuple(a["at"]), a["side"]
            dx, dz = FAR[side]
            off = (self.pos[0] - c[0] - .5) * dx + (self.pos[2] - c[2] - .5) * dz
            if off < .5 or math.dist((self.pos[0], self.pos[1] + 1.62, self.pos[2]), (c[0] + .5, c[1] + .5, c[2] + .5)) > 5 or not self.uses:
                return {"ok": False, "error": "side %d is not in sight" % side, "kind": "unreachable"}
            self.clicks.append((c, self.wood[c]))
            self.uses -= 1
            if not self.uses:
                self.has = {k: n for k, n in self.has.items() if "Treetap" not in k}
            if self.wood[c] == side:
                self.wood[c] += 6
                self.lies += random.randint(1, 3)
        if o == "collect":
            self.has[tap.RESIN] = self.has.get(tap.RESIN, 0) + self.lies
            self.lies = 0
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
check("the treetap goes back", "IC2:itemTreetap@1" in b.stowed, b.stowed)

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
print("all well" if not failed else "%d BAD" % failed)
sys.exit(bool(failed))
