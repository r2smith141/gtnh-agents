#!/usr/bin/env python3
"""Washing in the cauldron, against a pretend one: python tests/wash.py   Nothing here is shown to work in the game."""
import asyncio, contextlib, importlib.util, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("machine", ROOT / "scripts" / "routines" / "machine.py")
machine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(machine)
AT, STORE, RAW, CLEAN = [178, 63, 379], [184, 64, 377], "gregtech:gt.metaitem.01@3934", "gregtech:gt.metaitem.01@2934"
(CLAY, IRON), (FIRED, PAIL) = machine.FULL, machine.FULL.values()
bad = 0


class Pot:
    """A cauldron by the store. 'level': its water; a click with a stack of dust in hand washes 64 at most and takes one level."""

    def __init__(self, level, chest, has=None):
        self.level, self.chest, self.has, self.result, self.log = level, dict(chest), dict(has or {}), {}, []

    def move(self, a, b, k, n):
        a[k] = a.get(k, 0) - n
        b[k] = b.get(k, 0) + n

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    @contextlib.asynccontextmanager
    async def turn(self, at): yield
    async def come_to(self, place): pass
    async def reach(self, at): assert list(at) == AT
    async def block(self, at, machine=None): return {"id": "minecraft:cauldron", "meta": self.level}
    async def count(self, k): return self.has.get(k, 0)
    async def counts(self, ks): return {k: self.has.get(k, 0) for k in ks}
    async def stock(self, store, *ks): return await self.counts(ks), {k: self.chest.get(k, 0) for k in ks}, {}

    async def fetch(self, store, take):
        got = {k: min(n, self.chest.get(k, 0)) for k, n in take.items()}
        for k, n in got.items():
            self.move(self.chest, self.has, k, n)
        return {k: n for k, n in got.items() if n}

    async def stow(self, store, what):
        for k in list(what):
            self.move(self.has, self.chest, k, self.has.get(k, 0))

    async def attempt(self, o, **a):
        if o == "stow":
            await self.stow(None, a["what"])
            return {"ok": True}
        assert o == "use", o
        k = a["with_"]
        self.log.append(k)
        assert self.has.get(k), k
        if a.get("on"):
            full = next(f for f, e in machine.FULL.items() if e == k)
            self.move(self.has, self.has, k, 1), self.has.update({k: self.has[k] - 1, full: self.has.get(full, 0) + 1})
            return {"ok": True, "gained": {full: 1}}
        if k in machine.FULL:
            self.level = 3
            self.has.update({k: self.has[k] - 1, machine.FULL[k]: self.has.get(machine.FULL[k], 0) + 1})
            return {"ok": True, "gained": {machine.FULL[k]: 1}}
        if k != RAW or not self.level:
            return {"ok": True, "gained": {}}
        n = min(64, self.has[k])
        self.level -= 1
        self.has.update({k: self.has[k] - n, CLEAN: self.has.get(CLEAN, 0) + n})
        return {"ok": True, "gained": {CLEAN: n}}

    async def order(self, o, **a):
        r = await self.attempt(o, **a)
        if r.get("ok") is False:
            raise machine.Failed(r["error"])
        return r


def check(what, ok, told=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else " " + str(told)))


def run(p, n, what=RAW):
    try:
        return asyncio.run(machine.run(p, AT, [{"what": what, "count": n}], machine="cauldron", store=STORE))
    except machine.Failed as f:
        return f


p = Pot(2, {RAW: 9})
a = run(p, 7)
check("a stack is washed with one click and one level, and put away", a == {} and p.log == [RAW] and p.level == 1 and p.chest[CLEAN] == 7 and p.chest[RAW] == 2, (a, p.log, p.chest))
p = Pot(1, {RAW: 150, FIRED: 1})
a = run(p, 150)
check("three stacks and one level: a bucket is taken, filled at the water, emptied into it, and brought back", a == {} and p.log == [RAW, FIRED, CLAY, RAW, RAW] and p.chest[CLEAN] == 150 and p.chest[FIRED] == 1 and not any(p.has.values()), (a, p.log, p.chest, p.has))
p = Pot(0, {RAW: 5, CLAY: 1, FIRED: 2})
a = run(p, 5)
check("a full bucket that is there spares the way to the water", a == {} and p.log == [CLAY, RAW] and p.chest[CLEAN] == 5 and p.chest[FIRED] == 3, (a, p.log, p.chest))
p = Pot(0, {RAW: 5}, {PAIL: 1})
a = run(p, 5)
check("his own bucket stays with him", a == {} and p.chest[CLEAN] == 5 and p.has[PAIL] == 1, (a, p.log, p.has))
p = Pot(0, {RAW: 5})
a = run(p, 5)
check("no bucket: that is said, as missing, and the dust is back", getattr(a, "kind", "") == "missing" and p.chest[RAW] == 5, (a, p.chest))
p = Pot(3, {"minecraft:dirt@0": 5})
a = run(p, 5, "minecraft:dirt@0")
check("what does not wash: given up after two clicks, and back", "washes no" in str(a) and len(p.log) == 2 and p.chest["minecraft:dirt@0"] == 5, (a, p.log, p.chest))
print("%d FAILED" % bad if bad else "all well")
sys.exit(bool(bad))
