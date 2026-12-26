#!/usr/bin/env python3
"""scripts/routines/cast.py against a pretend smeltery, with a clock of its own: python tests/cast.py   Nothing here is shown to work in the game.
What the smeltery does is written after Tinkers' own code: one step of heat in four ticks for all that lies in it, 15 mB of lava every
80 ticks as long as anything does, and what is in it keeps its heat when the fire is out."""
import asyncio, importlib.util, pathlib, sys, types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("cast", ROOT / "scripts" / "routines" / "cast.py")
cast = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cast)
STONE, BRONZE, OTHER, DEEP = "minecraft:cobblestone@0", "gt:bronze@0", "minecraft:iron_ore@0", "etfuturum:cobbled_deepslate@0"
BASIN, FAUCET, DRAIN, CONTROL, TANK, STORE = [2, 63, 0], [2, 64, 0], [1, 64, 0], [0, 64, 1], [-1, 64, 0], [9, 64, 0]
MELTS = {STONE: (800, 18, "stone.seared"), "ore:cobblestone": (800, 18, "stone.seared"), BRONZE: (450, 144, "bronze")}


class Smeltery:
    run = None
    passing = 0     # (How many looks at the controller are hidden by somebody.)

    def __init__(self, places=3, lava=4000, broken=False):
        self.places, self.lava, self.broken = places, lava, broken
        self.now, self.pos, self.has, self.chest, self.result, self.kept = 0, STORE, {}, {DEEP: 96, STONE: 200, BRONZE: 20}, {}, {}
        self.belt, self.lies, self.hides = False, None, False
        self.slots, self.heat, self.fire, self.liquid, self.fluid, self.basin, self.most, self.drunk = {}, {}, 0, 0, "stone.seared", 0, 0, 0

    def pass_(self, seconds):
        for _ in range(round(seconds * 5)):     # (four ticks)
            self.now += 0.2
            self.fire = max(0, self.fire - 4)
            if not self.fire and self.slots and self.lava >= 15 and not self.broken:
                self.lava, self.fire, self.drunk = self.lava - 15, 80, self.drunk + 15
            for s, k in list(self.slots.items()):
                if self.fire and k in MELTS:
                    self.heat[s] += 13
                    if self.heat[s] >= MELTS[k][0] * 10 and self.liquid + MELTS[k][1] <= self.places * 1440:
                        self.liquid += MELTS[k][1]
                        self.fluid = MELTS[k][2]
                        del self.slots[s], self.heat[s]

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    def memory(self, name): return self.kept.setdefault(name, {})
    async def come_to(self, p): self.pos = p
    async def reach(self, p): self.pos = p

    async def sleep(self, s, *_):
        self.pass_(s)
        await asyncio.sleep(0)

    @staticmethod
    def match(what, kind):
        return kind.split("@")[0] == what.split("@")[0] or what == "ore:cobblestone" and kind in (STONE, DEEP)

    async def counts(self, kinds): return {w: sum(n for k, n in self.has.items() if self.match(w, k)) for w in kinds}
    async def count(self, w): return (await self.counts([w]))[w]

    async def fetch(self, store, take):
        got = {}
        for w, n in take.items():
            for k in self.chest:
                if self.match(w, k):
                    got[k] = min(n, self.chest[k])
                    self.chest[k] -= got[k]
                    self.has[k] = self.has.get(k, 0) + got[k]
        return got

    async def stow(self, store, kinds):
        for k in list(kinds):
            self.chest[k] = self.chest.get(k, 0) + self.has.pop(k, 0)

    async def pulse(self): return {"carries": dict(self.has), "pos": self.pos}

    async def recipes(self, of, **_):
        h, n, f = MELTS[of]
        return {"machines": [{"makes": [f"{n} mB {f}"], "takes": [f"1 It [{STONE if of.startswith('ore:') else of}]"], "note": f"melts at {h}° in a Tinkers' smeltery (its fuels: lava 1300°)"}]}

    async def find(self, what, **_):
        return [{"at": TANK if "LavaTank" in what else CONTROL}]

    async def block(self, at, machine=None):
        self.pass_(0.2)
        if at == CONTROL and self.passing:
            self.passing -= 1
            return {"inSight": False}
        if at == CONTROL:
            return {"keeps": {"ValidStructure": 1, "CurrentLiquid": self.liquid, "MaxLiquid": self.places * 1440, "UseTime": self.fire}}
        if at == TANK:
            return {"inSight": False} if self.pos != TANK else {"tanks": [{"fluid": "lava", "amount": self.lava}]}
        if at == DRAIN and self.hides and self.pos != DRAIN:
            return {"tile": "x.SmelteryDrainLogic", "inSight": False}
        if at == DRAIN:
            return {"tile": "x.SmelteryDrainLogic", "tanks": [{"fluid": self.fluid, "amount": self.liquid}, {"fluid": None, "amount": 0}]}
        if at == BASIN:
            return {"tanks": [{"fluid": self.fluid, "amount": 1 if self.now < self.basin else 0}]}
        return {"air": at != FAUCET}

    async def use(self, at, with_=None): return await self.used(at)
    async def used(self, at):
        if at == FAUCET:
            self.liquid -= 360
            self.basin = self.now + 5
            return {}
        if at == BASIN and self.basin and self.now >= self.basin:
            self.basin, self.has["block@0"] = 0, 1
            return {"gained": {"block@0": 1}, "lost": {}}
        if at == BASIN and self.lies:
            k, self.lies = self.lies, None
            self.has[k] = self.has.get(k, 0) + 1
            return {"gained": {k: 1}, "lost": {}}
        if at == BASIN and self.belt and not self.basin:
            # (No free place at the belt: what is in hand goes in, the last thing got or a tool.)
            k = "block@0" if self.has.get("block@0") else "tool@0"
            self.has[k] = self.has.get(k, 0) - 1
            self.lies = k
            return {"gained": {}, "lost": {k: 1}}
        return {"gained": {}, "lost": {}}

    async def attempt(self, o, at=None, block=None, put=(), take=(), **_):
        if o == "goto":
            self.pos = block
            return {"ok": True}
        assert o == "tend" and at == CONTROL, o
        self.pos = CONTROL
        self.pass_(1)
        took, had = {}, {}
        for s in take:
            if s in self.slots:
                k = self.slots.pop(s)
                self.heat.pop(s)
                took[k] = took.get(k, 0) + 1
                self.has[k] = self.has.get(k, 0) + 1
        for p in put:
            k = next((k for k, n in self.has.items() if n and self.match(p["what"], k)), None)
            if k and p["slot"] not in self.slots and p["slot"] < self.places:
                self.has[k] -= 1
                self.slots[p["slot"]], self.heat[p["slot"]] = k, 200
                had[k] = had.get(k, 0) + 1
        self.most = max(self.most, len(self.slots))
        return {"ok": True, "took": took, "put": had, "holds": [{"id": k.split("@")[0], "meta": 0, "count": 1, "slot": s} for s, k in self.slots.items()]}

    async def order(self, o, **q): return await self.attempt(o, **q)


failed = 0


def check(what, ok, told=""):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else " " + str(told)))


def run(b, metal="ore:cobblestone", count=20, mb=360):
    cast.time = types.SimpleNamespace(monotonic=lambda: b.now)
    b.fluid, began = MELTS[metal][2], b.now
    try:
        return asyncio.run(cast.run(b, "block@0", metal, count, mb, BASIN, into="casting basin", store=STORE)), b.now - began
    except cast.Failed as f:
        return f"{f.kind}: {f.why}", b.now - began


for places in 1, 3, 4, 7, 10:
    b = Smeltery(places, lava=20000)
    a, s = run(b)
    rounds = -(-20 // places)
    check(f"20 cobblestones with {places} places: all filled, each round waited for, nothing left in it", a == {"made": 1} and b.most == places and not b.slots and 120 * rounds < s < 135 * rounds + 60 and b.chest[STONE] == 180, (a, s, b.most, b.slots, b.chest))
    check(f"  and the lava asked for beforehand is enough ({b.drunk} mB drunk)", b.drunk <= -(-rounds * (120 + cast.ROUND) * cast.LAVA // cast.SIP) * cast.SIP, b.drunk)
b = Smeltery(10, lava=970)
a, s = run(b)
check("one bucket, short of two sips, does for one block of seared stone in ten places", a == {"made": 1} and not b.slots, (a, b.lava, b.slots))
b = Smeltery(4, lava=2000)
a, s = run(b)
check("too little lava for all of it: not begun, and told how much it takes", a.startswith("missing") and "2385 mB of lava" in a and not b.most and b.lava == 2000 and b.chest[STONE] == 200, (a, b.lava, b.chest))
b = Smeltery(4, lava=0)
a, s = run(b)
check("no lava: the same", a.startswith("missing") and not b.most, a)
b = Smeltery(4, lava=2600)
lose = b.sleep


async def lost(s, *w):
    if b.now > 200:
        b.lava = 0      # (Somebody takes the rest of it.)
    await lose(s, *w)
b.sleep = lost
a, s = run(b)
kept = dict(b.heat)
check("the lava runs out under way: the pieces stay in, with their heat, and it is told", a.startswith("missing") and "keep their heat" in a and len(b.slots) == 4 and min(kept.values()) > 200, (a, b.slots, kept))
b.sleep = lose
a, s = run(b)
check("  with no lava yet, the next leaves them so", a.startswith("missing") and b.heat == kept, (a, b.heat, kept))
b.lava, b.most = 4000, 0
a, s = run(b)
check("  with lava he goes on with them, and all is used", a == {"made": 1} and not b.slots and b.chest[STONE] == 180 and b.liquid == 0, (a, b.slots, b.chest, b.liquid))
b = Smeltery(4)
b.slots, b.heat = {0: OTHER, 1: STONE}, {0: 200, 1: 200}
a, s = run(b)
check("what another left in it comes out first", a == {"made": 1} and not b.slots and b.chest.get(OTHER) == 1 and b.chest[STONE] == 181, (a, b.slots, b.chest))
b = Smeltery(4, broken=True)
a, s = run(b)
check("it does not burn though there is lava: over soon, and all is out again", "does not burn" in a and s < 60 and not b.slots and b.chest[STONE] == 200, (a, s, b.chest))
b = Smeltery(3)
b.liquid = 360
a, s = run(b)
check("enough is molten already: nothing more is melted", a == {"made": 1} and not b.drunk, (a, b.drunk))
b = Smeltery(10, lava=1535)
b.liquid, b.has[DEEP] = 126, 3
a, s = run(b)
check("126 mB from the last time are counted in: 13 more in two loads", a == {"made": 1} and b.chest[STONE] == 187 and b.liquid == 0 and b.drunk <= 960, (a, b.chest, b.liquid, b.drunk))
check("  and no cobbled deepslate goes in, out of the chests or out of his pocket", b.chest[DEEP] == 96 and b.has[DEEP] == 3, (b.chest, b.has))
b = Smeltery(10)
b.belt, b.has["tool@0"] = True, 1
a, s = run(b)
check("no place free at the belt: what was cast does not go back into the basin, nor his tool", a == {"made": 1} and b.lies is None and b.chest.get("block@0") == 1 and b.has["tool@0"] == 1, (a, b.lies, b.has))
b = Smeltery(10)
b.hides = True
a, s = run(b)
check("the drain is not in sight from the basin: he goes to it", a == {"made": 1} and b.chest.get("block@0") == 1, a)
for n in (4, 99):
    b = Smeltery(10)
    b.passing = n
    a, s = run(b)
    check("somebody walks before the controller: he waits" if n == 4 else "  it stays hidden: that is said", a == {"made": 1} if n == 4 else "not in sight" in a, a)
b = Smeltery(1)
b.liquid = 1300
a, s = run(b, mb=1700)
check("more than it holds: said at once", "do not go into" in a and not b.drunk, a)
b = Smeltery(3)
b.has[BRONZE] = 3
a, s = run(b, metal=BRONZE, count=3, mb=360)
check("bronze takes 1,320 ticks or so", a == {"made": 1} and 66 < s < 100, (a, s))
print("all well" if not failed else "%d failed" % failed)
sys.exit(bool(failed))
