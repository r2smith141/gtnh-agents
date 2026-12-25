#!/usr/bin/env python3
"""What a picked field drops is taken up, against a pretend field: python tests/glean.py   Nothing here is shown to work in the game."""
import asyncio, importlib.util, math, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("rounds", ROOT / "scripts" / "routines" / "rounds.py")
rounds = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rounds)
CORN, AREA = "harvestcraft:cornItem", [182, 63, 385, 193, 63, 388]
bad = 0


class Field:
    """Things that lie about: {id: [kind, place]}. One is seen from `sees` blocks off; `stuck`: those nobody gets. `ripe`: the plants,
    each of which drops two; what is not taken up before the next one is clicked sinks out of sight. `shut`: one nobody comes to."""

    def __init__(self, lie=(), sees=5, stuck=(), ripe=((185, 63, 385),), shut=None, at=(184, 64, 377)):
        self.lie = {i: [k, list(p)] for i, (k, p) in enumerate(lie)}
        self.sees, self.stuck, self.ripe, self.shut, self.at, self.n = sees, set(stuck), list(ripe), shut, list(at), 100
        self.log, self.result = [], {}

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    async def state(self): return {"pos": self.at}

    async def attempt(self, order, **a):
        self.log.append((order, a))
        if order == "goto":
            self.at = list(a["to"])
        elif order == "use":
            done, shut = [], [f"{self.shut}: no way"] if self.shut else []
            while self.ripe and len(done) < a.get("times", 4096):
                for i in [i for i in self.lie if i >= 100]:
                    del self.lie[i]
                p = self.ripe.pop(0)
                self.at, self.n = [p[0] + 0.5, p[1], p[2] + 0.5], self.n + 1
                self.lie[self.n] = [CORN, list(self.at)]
                done.append(p)
            ok = bool(done) and (not shut or "times" in a)
            return {"ok": ok, **({} if ok else {"error": "no x@7 in the area", "kind": "unseen"}), "times": len(done), "at": done, "gained": {}, "lost": {}, **({"failed": shut} if shut else {})}
        elif order == "entities":
            return {"ok": True, "entities": [{"id": 1000, "type": "Pig", "pos": self.at}] + [{"id": i, "item": {"id": k, "meta": 0}, "pos": p} for i, (k, p) in self.lie.items() if math.dist(p, self.at) <= self.sees]}
        elif order == "collect":
            got = [i for i, (k, p) in self.lie.items() if ("what" not in a or k + "@0" in a["what"].split("|")) and math.dist(p, self.at) <= self.sees and i not in self.stuck]
            for i in got:
                del self.lie[i]
            return {"ok": True, "pickedUp": len(got), "gained": {CORN + "@0": len(got)} if got else {}}
        return {"ok": True}
    order = attempt


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("ok " if ok else "BAD", what, "" if ok else more)


async def pick(f, **more):
    await rounds.run(f, [{"order": "use", "on": "x@7", "area": AREA, "with": "hand", "built": True, "anyway": True, **more}, {"order": "stow", "what": CORN, "anyway": True}])
    return f.result["answers"][0], [o for o, _ in f.log]


async def main():
    ripe = [(x, 63, z) for x in (182, 187, 193) for z in (385, 388)]
    f = Field(ripe=ripe)
    a, did = await pick(f)
    check("six ripe plants: what each drops is taken up before the next is clicked", a["gained"] == {CORN + "@0": 6} and a["times"] == 6 and a["ok"] and not f.lie and did[-1] == "stow", (a, did))
    check("  and it goes along the field on foot only", all(q.get("walk") for o, q in f.log if o == "goto"))
    f = Field([(CORN, p) for p in ripe] + [(CORN, (182.6, 60.1, 389.8))])
    a, did = await pick(f)
    check("what lay there from before is taken up too, and what fell into the water beside the field", not f.lie and a["gained"] == {CORN + "@0": 8} and "left" not in a, (f.lie, a))
    f = Field([(CORN, (187, 63, 386)), (CORN, (190, 61, 386))], stuck=[1])
    a, did = await pick(f)
    check("what cannot be got is told, and is no reason to go on for ever", a.get("left") == [CORN + "@0"] and did.count("goto") <= 9 and did[-1] == "stow", (a, did))
    f = Field([("minecraft:dye", (173, 63, 402)), ("minecraft:dye", (187, 63, 395))], sees=9)
    a, did = await pick(f)
    check("what lies away from the field is not gone for", "minecraft:dye@0" not in str([q for o, q in f.log if o == "collect"]) and "left" not in a, did)
    f = Field(ripe=ripe, shut="190 63 386")
    a, did = await pick(f)
    check("a plant nobody comes to is tried twice, not once for each other plant", did.count("use") == 2 and a["times"] == 6 and a["failed"], (a, did))
    f = Field([(CORN, (187, 63, 386))], ripe=())
    a, did = await pick(f)
    check("with nothing ripe nothing is looked for", did == ["use", "stow"] and not a["ok"], did)
    f = Field(ripe=ripe)
    a, did = await pick(f, **{"with": "seed"})
    check("after sowing neither", did == ["use", "stow"] and a["times"] == 6, did)


asyncio.run(main())
print("bad:", bad)
sys.exit(bad > 0)
