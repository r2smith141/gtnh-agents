#!/usr/bin/env python3
"""Where scripts/routines/gather.py and scout.py look, against a pretend body: python tests/gather.py   Nothing here is shown to work in the game."""
import asyncio, importlib.util, math, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
HOME, FAR = [0, 64, 0], [300.5, 70, 300.5]
RUB = "IC2:blockRubWood"


def routine(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "routines" / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Body:
    name = "Ada"

    def __init__(self, blocks, pos):
        self.blocks, self.pos, self.kept, self.went, self.result = blocks, pos, {}, [], {}

    def say(self, *w): self.said = [*getattr(self, "said", []), *w]
    def got(self, **k): self.result.update(k)
    def memory(self, name): return self.kept.setdefault(name, {})
    async def view(self): return None
    async def state(self): return {"pos": self.pos}
    async def pulse(self): return {"pos": self.pos, "carries": {}}
    async def sleep(self, *_): pass
    async def come_to(self, place): self.pos = list(place)
    async def stow(self, *_): pass
    async def free_slots(self): return 30
    async def count(self, kind): return 8
    async def pocket(self, *_, **k): pass
    async def counts(self, kinds): return {k: 1 for k in kinds}

    async def attempt(self, o, **a):
        if o == "find":
            return await self.order(o, **a)
        self.trod = [*getattr(self, "trod", []), tuple(a["to"])]
        self.pos = [a["to"][0], 64, a["to"][1]]
        return {"ok": True}

    async def order(self, o, what, radius, limit, y=None):
        hits = sorted((h for h in self.blocks if math.dist(h["at"], self.pos) <= radius and (not y or y[0] <= h["at"][1] <= y[1])), key=lambda h: math.dist(h["at"], self.pos))
        return {"ok": True, "count": len(hits), "nearest": hits[:limit]}

    async def dry(self, what, count, near=None, **a):
        return await self.get(count, near, **a)

    async def get(self, count, near, **a):
        self.asked = a.get("what")
        self.radius = a.get("radius")
        if a.get("heard"):
            a["heard"](1)
        self.went.append(near)
        return {"ok": True, "got": count}


failed = 0


def check(what, ok, told=""):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else " " + str(told)))


def at(x, n, y=64, **more):
    return [{"at": [x + i % 5, y, i // 5], **more} for i in range(n)]


async def main():
    gather, scout = routine("gather").run, routine("scout").run
    scout.__globals__["LOOK"] = 0
    b = Body([], FAR)
    await gather(b, "minecraft:stone", 32, store=HOME)
    check("told of no place he gathers about the store, however far off he stands", b.went == [HOME], b.went)
    b = Body([], [20, 64, 5])
    await gather(b, "minecraft:stone", 32, store=HOME)
    check("  near it, about himself", b.went == [[20, 64, 5]], b.went)
    for hits, stays, what in (at(310, 6), True, "a grove in sight far off is not left"), (at(310, 2), False, "two logs are"), (at(310, 6, built=True), False, "and so is what stands built"):
        for h in hits:
            h["at"][2] += 300
        b = Body(hits, FAR)
        await gather(b, "minecraft:log", 32, store=HOME)
        check("  " + what, b.went == [FAR if stays else HOME], b.went)
    b = Body(at(5, 3, id="IC2:blockRubWood") + at(9, 3, id="BiomesOPlenty:logs1"), [0, 64, 0])
    await gather(b, "ore:logWood", 32, near=[5, 64, 0], store=HOME)
    check("ordinary wood is never rubber wood", b.asked == "minecraft:log|minecraft:log2|BiomesOPlenty:logs1", b.asked)
    b = Body(at(310, 6, id="IC2:blockRubWood"), [310, 64, 0])
    await gather(b, "ore:logWood", 32, store=HOME)
    check("  and a grove of rubber trees is no place for it", b.went == [HOME] and b.asked == "minecraft:log|minecraft:log2", (b.went, b.asked))
    class Grove(Body):
        """The mod goes to the place first, and gets only what it is asked for by name."""
        async def order(self, o, what, **a):
            f = await super().order(o, what, **a)
            f["nearest"] = [h for h in f["nearest"] if "ore:" in what or h["id"] in what.split("|")]
            return f

        async def get(self, count, near, **a):
            self.tries = getattr(self, "tries", 0) + 1
            assert self.tries < 5, "for ever"
            self.pos = near
            await super().get(count, near, **a)
            if any(h["id"] in a["what"].split("|") for h in self.blocks if math.dist(h["at"], near) <= a["radius"]):
                return {"ok": True, "got": count}
            return {"ok": False, "got": 0, "kind": "unseen", "error": "no more of it has been seen within 32 blocks"}

    b = Grove(at(300, 9, id="BiomesOPlenty:logs1") + at(306, 9, id=RUB), [0, 64, 0])
    r = await gather(b, "ore:logWood", 32, near=[300, 64, 0], store=HOME)
    check("wood of a name he learns only at the place, far off: had, and no rubber wood asked for", r == {"got": 32} and b.tries == 1 and RUB not in b.asked, (r, b.tries, b.asked))
    for name, trees, words in ("rubber trees alone", at(300, 9, id=RUB), "nothing new of ore:logWood at 300 64 0, it was rubber trees"), ("no trees at all", [], "no more logs within"):
        b = Grove(trees, [0, 64, 0])
        try:
            r = await gather(b, "ore:logWood", 32, near=[300, 64, 0], store=HOME)
        except Exception as e:
            r = e
        check(f"  {name} at the place he was told: left standing, and the next is sent elsewhere", words in str(r) and getattr(r, "kind", 0) == "unreachable" and b.tries == 1, repr(r))
    b = Grove(at(300, 9, id=RUB), [0, 64, 0])
    r = await gather(b, RUB, 5, near=[300, 64, 0], store=HOME)
    check("  a job for rubber wood itself fells it", r == {"got": 5} and b.asked == RUB, (r, b.asked))
    b = Body(at(300, 9, id=RUB), [300, 64, 0])
    await gather(b, "ore:logRubber", 5, store=HOME)
    check("  and one for it by its name in the ore dictionary stays by those he sees", b.went == [[300, 64, 0]] and b.asked == "ore:logRubber", (b.went, b.asked))
    for trees, ok in (at(5, 9, id=RUB), False), (at(5, 9, id=RUB) + at(40, 3, id="minecraft:log"), True):
        b = Body(trees, [0, 64, 0])
        try:
            r = await scout(b, "ore:logWood", far=128, heading="north")
        except Exception as e:
            r = e
        check(f"  rubber trees{' and others' if ok else ''} seen by a scout for wood: {'the others are' if ok else 'no'} find", (r["found"]["ore:logWood"][0] >= 40) if ok else getattr(r, "kind", 0) == "unseen", repr(r))
    b = Body([], FAR)
    await gather(b, "minecraft:clay", 32, near=[40, 61, 9], store=HOME)
    check("a place under water of which he sees nothing: the same, from the water's top up", b.went == [[40, 62, 9]], b.went)
    b = Body(at(0, 40, built=True), [0, 64, 0])
    a = await outcome(scout(b, "minecraft:clay", far=256, least=8))
    check("what stands in the base is no find", a == "unseen", a)
    b = Body(at(0, 40, built=True) + at(30, 5), [0, 64, 0])
    a = await scout(b, "minecraft:clay", far=256, least=8)
    check("  a few free ones by it are too few, and told of in the end", a["many"] == {"minecraft:clay": 5} and a["found"]["minecraft:clay"][0] >= 30, a)
    b = Body(at(0, 40, built=True) + at(30, 12), [0, 64, 0])
    a = await scout(b, "minecraft:clay", far=256, least=8)
    check("  enough of them are a find at once", a["many"] == {"minecraft:clay": 12} and b.result["looked"] == 0, a)
    b = Body([], [0, 64, 0])
    await gather(b, "~Garden", 32, want="any:food", store=HOME)
    check("what he has got so far is told while he is at it", "gathering any:food: 1 of 32" in b.said, b.said)
    ZONE = [[25, -50, 80, 50]]
    ORE = dict(label="Cassiterite Sand Ore")
    b = Body(at(30, 9, **ORE), [0, 64, 0])
    a = await outcome(gather(b, "~cassiterite", 4, want="gregtech:gt.metaitem.03@5937", store=HOME, avoid=ZONE))
    check("ore seen only where nobody is to go is not gone to: it is looked for elsewhere", a == "unseen" and not b.went, (a, b.went))
    b = Body([], [28, 64, 0])
    await gather(b, "minecraft:stone", 4, store=HOME, avoid=ZONE)
    check("  standing in there himself he looks about the store", b.went == [HOME] and b.radius == 25, (b.went, b.radius))
    b = Body(at(30, 9, **ORE) + at(-60, 9, **ORE), [0, 64, 0])
    await gather(b, "~cassiterite", 4, want="gregtech:gt.metaitem.03@5937", store=HOME, avoid=ZONE)
    check("  what lies elsewhere is", b.went and b.went[0][0] <= -55, b.went)
    b = Body([], [0, 64, 0])
    a = await outcome(gather(b, "minecraft:stone", 4, near=[20, 64, 0], store=HOME, avoid=ZONE))
    check("  sent right to it, he does not go", a == "args" and not b.went, (a, b.went))
    RAW, small = "gregtech:gt.metaitem.03@5855", dict(label="Small Chalcopyrite Ore")
    b = Body(at(10, 9, **small) + at(40, 9, label="Chalcopyrite Ore"), [0, 64, 0])
    await gather(b, "~chalcopyrite", 32, want=RAW, store=HOME)
    check("raw ore is got from a vein, not from the small ore before it", b.went == [[40, 64, 0]], b.went)
    b = Body(at(10, 9, **small), FAR)
    a = await outcome(gather(b, "~chalcopyrite", 32, want=RAW, store=HOME))
    check("  with small ore alone about the store it is unseen", a == "unseen" and not b.went, (a, b.went))
    await gather(b, "~chalcopyrite", 32, near=[90, 64, 0], want=RAW, store=HOME)
    check("  told of a place he goes there", b.went == [[90, 64, 0]], b.went)
    b = Body(at(10, 9, **small), [0, 64, 0])
    a = await outcome(scout(b, "~chalcopyrite", far=256, veins=True))
    check("  nor is it a find for a scout who looks for veins", a == "unseen", a)
    b = Body(at(10, 9, **small), [0, 64, 0])
    a = await scout(b, "~chalcopyrite", far=256)
    check("  but for any other", a["found"]["~chalcopyrite"][0] == 10, a)
    dry = Body([], [0, 64, 0])
    await outcome(scout(dry, "minecraft:clay", far=256, avoid=[[-400, -400, 0, 400]]))
    check("he does not go to look where nobody is to go", dry.trod and all(x > 0 for x, _ in dry.trod), dry.trod)
    print("all well" if not failed else "%d failed" % failed)
    return failed


async def outcome(run):
    from gtnh import Failed
    try:
        return await run
    except Failed as f:
        return f.kind

if __name__ == "__main__":
    sys.exit(bool(asyncio.run(main())))
