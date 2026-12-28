#!/usr/bin/env python3
"""A round through the planted trees, against a pretend grove: python tests/grove.py   Nothing here is shown to work in the game."""
import asyncio, importlib.util, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("grove", ROOT / "scripts" / "routines" / "grove.py")
grove = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grove)
from gtnh import Failed

STORE, SAP, LOG, HAT, DIRT = [184, 64, 377], "minecraft:sapling@5", "minecraft:log2", "TConstruct:hatchet", "minecraft:dirt"
SQ = [[209, 369], [209, 375], [209, 381]]
bad = 0


class Him:
    climbs, name, leaves = False, "Dov", []

    def __init__(self, chest, grown=(), young=(), bare=(), uses=113):
        self.chest, self.bag, self.result, self.notes, self.food, self.uses, self.asked, self.short = dict(chest), {}, {}, {}, 20, uses, [], False
        self.world, self.high, self.lies, self.up, self.health, self.fell = {}, {}, 0, False, 24.0, 0
        for squares, what in ((grown, LOG), (young, "minecraft:sapling"), (bare, None)):
            for x, z in squares:
                for a in (0, 1):
                    for b in (0, 1):
                        self.world[x + a, 65, z + b], self.world[x + a, 64, z + b] = what, "minecraft:grass"
                self.high[x, z] = (38, 10) if what == LOG else (0, 0)

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    def memory(self, name): return self.notes.setdefault(name, {})
    async def pulse(self): return {"food": self.food, "pos": [0, 71 if self.up else 65, 0], "health": self.health, "carries": dict(self.bag)}
    async def provide(self, store): self.food = 20
    async def come_to(self, place): pass
    async def sleep(self, s, on=None): self.slept = s
    async def count(self, k): return self.bag.get(k, 0)
    async def stock(self, store, *kinds): return {k: self.bag.get(k, 0) for k in kinds}, {k: self.chest.get(k, 0) for k in kinds}, {}
    async def block(self, at): return {"id": i} if (i := self.world.get(tuple(at))) else {"air": True, "id": "minecraft:air"}

    async def fetch(self, store, take):
        for k, n in take.items():
            assert self.chest.get(k, 0) >= n, k
            self.chest[k] -= n
            self.bag[k] = self.bag.get(k, 0) + n

    async def stow(self, store, kinds):
        for k in kinds:
            self.chest[k] = self.chest.get(k, 0) + self.bag.pop(k, 0)

    async def attempt(self, order, /, **a):
        self.asked.append((order, a))
        if order == "gather":
            if a["what"] == "minecraft:leaves2":
                assert a["built"] and a["want"] == SAP and a["radius"] <= 4 and a["y"] == [65, 70] and self.high[a["near"][0] - 1, a["near"][2] - 1][0] == 0, a
                got, n = self.leaves.pop(0) if self.leaves else (0, 0)
                self.bag[SAP] = self.bag.get(SAP, 0) + min(got, a["count"])
                return {"ok": got >= a["count"], "error": "no more", "got": got, "broken": n}
            assert a["built"] and a["radius"] <= 4 and (a.get("hanging") or a["y"] == [65, 70]), a
            self.up = self.climbs
            s = (a["near"][0] - 1, a["near"][2] - 1)
            low, top = self.high[s]
            n = min(top if a.get("hanging") else low, self.uses)
            self.uses -= n
            self.high[s] = (low, top - n) if a.get("hanging") else (low - n, top)
            self.bag[LOG] = self.bag.get(LOG, 0) + n
            if not self.uses:
                self.bag[HAT] -= 1
                self.uses = 113
            if self.high[s][0] == 0:
                for x in (0, 1):
                    for z in (0, 1):
                        self.world[s[0] + x, 65, s[1] + z] = None
            if self.high[s] == (0, 0):
                self.lies += 4
            return {"ok": False, "kind": "unreachable", "error": "no more"}
        if order == "goto" and self.up:
            if a.get("maxFall", 3) < 6:
                return {"ok": False, "kind": "unreachable", "error": "no way"}
            self.up, self.fell = False, self.fell + 1
        if order == "place":
            assert not self.up
            self.bag[SAP] -= 1
            assert self.world[a["at"][0], 64, a["at"][2]] == "minecraft:grass" and not self.world[tuple(a["at"])]
            self.world[tuple(a["at"])] = "minecraft:sapling"
        if order == "collect" and getattr(self, "slept", 0):
            self.bag[SAP], self.lies = self.bag.get(SAP, 0) + self.lies, 0
        return {"ok": True}


def check(what, ok, told=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "BAD  ") + what + ("" if ok else "  " + str(told)))


async def go(b, squares=SQ, **more):
    try:
        await grove.run(b, squares, STORE, **more)
    except Failed as f:
        return f


async def main():
    rich = {SAP: 136, HAT: 3, DIRT: 64}
    b = Him(rich, grown=SQ[:2], young=SQ[2:])
    f = await go(b)
    check("two grown, one young: both felled from the ground, planted again, the young one left", not f and b.result["felled"] == ["209 369", "209 375"] and b.result["young"] == ["209 381"] and b.result["planted"] == 8, (f, b.result))
    check("  the wood is home, and what saplings are left over", b.chest[LOG] == 76 and b.chest[SAP] == 128 and not b.bag.get(SAP), (b.chest, b.bag))
    check("  no top was climbed for, with so many saplings there", not any(a.get("hanging") for _, a in b.asked))
    b = Him(rich, grown=SQ[:1])
    b.climbs = True
    f = await go(b, SQ[:1])
    check("left standing up in the crown: he lets himself down, and plants", not f and b.fell == 1 and b.result["planted"] == 4 and b.chest[LOG] == 38, (f, b.result))
    b = Him(rich, grown=SQ[:1])
    b.climbs, b.health = True, 9.0
    f = await go(b, SQ[:1])
    check("  not with little health: he says where he stands", isinstance(f, Failed) and f.kind == "unreachable" and not b.fell, f)
    b = Him({SAP: 12, HAT: 3, DIRT: 64}, grown=SQ)
    f = await go(b, tops=True, leaves=False)
    check("told to: the tops too, and what falls with the leaves comes home", not f and b.result["saplings_back"] == 12 and b.chest[SAP] == 12 and b.chest[LOG] == 144, (f, b.result, b.chest))
    b = Him({**rich, HAT: 3}, grown=SQ, uses=40)
    f = await go(b, tops=False)
    check("the hatchet worn out in the middle of a tree: he goes on with the next", not f and len(b.result["felled"]) == 3 and not b.result["trouble"], (f, b.result))
    b = Him(rich, grown=[[215, 370], [221, 375], [209, 369], [217, 372]], uses=999)
    f = await go(b, [[215, 370], [221, 375], [209, 369], [217, 372]], tops=True, spare=[[217, 374, 219, 377]])
    wide = [(a["near"][0] - 1, a["near"][2] - 1, a["radius"]) for o, a in b.asked if o == "gather"]
    check("the oak that leans over between them is spared: he looks less far beside it, and not at all where it stands too near",
          not f and wide == [(215, 370, 2), (215, 370, 2), (221, 375, 2), (221, 375, 2), (209, 369, 3), (209, 369, 4)] and "217 372" in b.result["trouble"][0], (f, wide, b.result))
    b = Him({SAP: 136}, grown=SQ)
    f = await go(b)
    check("nothing to fell with: he does not set out", isinstance(f, Failed) and f.kind == "missing" and not b.asked, f)
    b = Him(rich, young=SQ)
    b.memory("grove")["209 375"] = grove.time.time() - 7200
    f = await go(b)
    check("nothing grown: nothing touched, and the square that has stood too long is told", not f and not b.result["felled"] and len(b.result["stuck"]) == 1 and "209 375" in b.result["stuck"][0], (f, b.result))
    b = Him(rich, bare=SQ[:1])
    b.world[209, 64, 369], b.world[210, 65, 370] = "minecraft:stone", "minecraft:torch"
    f = await go(b, SQ[:1])
    check("a bare square: planted where there is earth and nothing in the way, the rest is told", not f and b.result["planted"] == 2 and len(b.result["trouble"]) == 2, (f, b.result))
    b = Him(rich, grown=SQ[:1], young=SQ[1:])
    f = await go(b, least=2)
    check("fewer ready than are to be: he does not set out, and nothing has failed", not f and not b.asked and b.result["felled"] == [] and b.result["waits"].startswith("1 of 3"), (f, b.result))
    b = Him(rich, grown=SQ[:1], bare=SQ[1:2], young=SQ[2:])
    f = await go(b, least=2)
    check("  a tree and a bare square are two", not f and b.result["felled"] == ["209 369"] and b.result["planted"] == 8, (f, b.result))
    for ago, ok in (7200, True), (600, False):
        b = Him(rich, grown=SQ)
        seen, b.notes["grove"] = b.block, {name: grove.time.time() - ago for name in ("209 369", "209 375", "209 381")}
        async def block(at, b=b, seen=seen):
            return await seen(at) if b.asked else {}
        b.block = block
        f = await go(b, least=3)
        check(f"  nobody has them in sight, planted {ago // 60} min ago: {'he goes' if ok else 'he waits'}", not f and bool(b.asked) == ok, (f, b.result))
    b = Him(rich, grown=SQ)
    b.notes["in the grove"] = {"Ada": grove.time.time() - 60}
    f = await go(b)
    check("another one is at it: he stays away", isinstance(f, Failed) and "Ada" in f.why and not b.asked, f)
    b.notes["in the grove"] = {"Ada": grove.time.time() - 3600}
    f = await go(b)
    check("  unless that was an hour ago; and he strikes himself off at the end", not f and len(b.result["felled"]) == 3 and "Dov" not in b.notes["in the grove"], (f, b.notes))
    b = Him({SAP: 12, HAT: 3, DIRT: 64}, grown=SQ)
    b.leaves = [(0, 24), (4, 40), (2, 30), (0, 9), (4, 11)]
    f = await go(b)
    cut = [a["count"] for _, a in b.asked if a.get("what") == "minecraft:leaves2"]
    check("few saplings: leaves are cut, again after two dozen in vain, for no more than are short, and nobody climbs",
          not f and cut == [4, 4, 4, 2, 4] and b.result["leaves"] == 114 and b.result["saplings_back"] == 10 and b.result["planted"] == 12 and b.chest[SAP] == 10 and not any(a.get("hanging") for _, a in b.asked), (f, cut, b.result, b.chest))
    b = Him({SAP: 80, HAT: 3, DIRT: 64}, grown=SQ)
    f = await go(b)
    check("  with saplings enough none is cut", not f and "leaves" not in b.result and not any(a.get("what") == "minecraft:leaves2" for _, a in b.asked), b.result)
    print("bad:", bad)
    return bad

if __name__ == "__main__":
    sys.exit(bool(asyncio.run(main())))
