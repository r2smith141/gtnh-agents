#!/usr/bin/env python3
"""An electric machine whose power comes and goes, against a pretend one: python tests/bent.py   Nothing here is shown to work in the game."""
import asyncio, contextlib, importlib.util, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("machine", ROOT / "scripts" / "routines" / "machine.py")
machine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(machine)
from gtnh import Failed

AT, STORE, IRON, PLATE, CIRCUIT = [202, 66, 501], [184, 64, 377], "minecraft:iron_ingot@0", "gregtech:gt.metaitem.01@17032", "gregtech:gt.integrated_circuit@1"
bad = 0


class Bender:
    """As GregTech has it: 24 EU a tick; without them it waits 100 ticks and begins the piece again; with too little stored it begins none."""

    def __init__(self, power, iron, kind="MTEBasicMachineWithRecipe"):
        self.power, self.kind, self.chest, self.has, self.result = power, kind, {IRON: iron}, {}, {}
        self.slots, self.t, self.max, self.prog, self.on, self.gaps = {3: (CIRCUIT, 1)}, 0, 0, 0, False, 0

    def tick(self):
        self.t += 1
        live = self.power(self.t)
        if not self.max:
            self.on = False
            if live and 0 in self.slots:
                k, n = self.slots.pop(0)
                if n > 1:
                    self.slots[0] = (k, n - 1)
                self.max, self.prog, self.on = 56, 0, True
        elif self.prog >= 0 and not live:
            self.prog, self.gaps = -100, self.gaps + 1
        else:
            self.on = self.prog >= 0
            self.prog += 1
            if self.prog >= self.max:
                self.max, self.slots[4] = 0, (PLATE, self.slots.get(4, (PLATE, 0))[1] + 1)

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    @contextlib.asynccontextmanager
    async def turn(self, at): yield
    async def come_to(self, place): pass
    async def reach(self, at): pass
    async def sleep(self, seconds, on=None):
        for _ in range(int(20 * seconds)):
            self.tick()
    async def counts(self, kinds): return {k: self.has.get(k, 0) for k in kinds}
    async def stock(self, store, *kinds): return {k: self.has.get(k, 0) for k in kinds}, {k: self.chest.get(k, 0) for k in kinds}, {}

    def move(self, a, b, kinds):
        got = {}
        for k, n in kinds.items():
            n = min(n, a.get(k, 0))
            if n > 0:
                a[k], b[k], got[k] = a[k] - n, b.get(k, 0) + n, n
        return got

    async def fetch(self, store, take): return self.move(self.chest, self.has, take)
    async def stow(self, store, what): return self.move(self.has, self.chest, {k: self.has.get(k, 0) for k in what})
    async def block(self, at, machine=False): return {"id": "gregtech:gt.blockmachines", "gregtech": {"kind": self.kind, "mMaxProgresstime": self.max, "mProgresstime": self.prog, "isActive": self.on}}

    async def order(self, o, at, put=(), take=()):
        assert o == "tend", o
        a = {"put": {}, "took": {}, "short": []}
        for p in put:
            n = self.has.get(p["what"], 0)
            assert n >= p["count"]
            self.has[p["what"]] -= p["count"]
            self.slots[0] = (p["what"], self.slots.get(0, (0, 0))[1] + p["count"])
            a["put"][p["what"]] = p["count"]
        for p in take:
            k, n = self.slots.pop(p["slot"])
            m = min(n, p["count"])
            if n > m:
                self.slots[p["slot"]] = (k, n - m)
            self.has[k] = self.has.get(k, 0) + m
            a["took"][k] = a["took"].get(k, 0) + m
        a["holds"] = [{"slot": s, "id": k.split("@")[0], "meta": int(k.split("@")[1]), "count": n} for s, (k, n) in sorted(self.slots.items())]
        return a


def check(what, ok, told=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "BAD  ") + what + ("" if ok else " " + str(told)))


async def go(b, n=12, **more):
    try:
        return await machine.run(b, at=AT, machine="metalbender", put=[{"what": IRON, "count": n}], store=STORE, **more)
    except Failed as f:
        return f


async def main():
    b = Bender(lambda t: True, 12)
    a = await go(b)
    check("with power all twelve are pressed", b.chest.get(PLATE) == 12 and not isinstance(a, Failed), (a, b.chest, b.slots))
    check("  and the circuit stays in its slot", b.slots == {3: (CIRCUIT, 1)}, b.slots)
    b = Bender(lambda t: t % 400 < 250, 12)
    a = await go(b)
    check("power that goes three times and comes back: all twelve, only later", b.chest.get(PLATE) == 12 and b.gaps >= 2, (a, b.chest, b.slots, b.gaps))
    b = Bender(lambda t: t < 300 or t > 700, 12)
    a = await go(b)
    check("away for twenty seconds between two pieces: he waits", b.chest.get(PLATE) == 12, (a, b.chest, b.slots))
    b = Bender(lambda t: False, 12)
    a = await go(b)
    check("no power from the start: all of it comes back, and it is said", isinstance(a, Failed) and "no power: 12" in a.why and b.chest == {IRON: 12} and b.slots == {3: (CIRCUIT, 1)}, (a, b.chest, b.slots))
    check("  within a minute", b.t < 20 * 60, b.t / 20)
    b = Bender(lambda t: t < 300, 12)
    a = await go(b, wait=120)
    check("gone for good halfway: plates and iron come home, one piece is still in the works", isinstance(a, Failed) and b.chest[PLATE] + b.chest[IRON] == 11 and b.result["made"] == {PLATE: b.chest[PLATE]} and b.slots == {3: (CIRCUIT, 1)}, (a, b.chest, b.slots))
    b = Bender(lambda t: t < 100, 12, kind="MTECokeOven")
    a = await go(b)
    check("another sort of machine is taken as before", b.chest.get(PLATE), (a, b.chest, b.slots))
    print("bad:", bad)
    return bad

if __name__ == "__main__":
    sys.exit(bool(asyncio.run(main())))
