#!/usr/bin/env python3
"""A machine on steam fed as the steam comes, against a pretend one: python tests/steam.py   Nothing here is shown to work in the game."""
import asyncio, contextlib, importlib.util, pathlib, sys, types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("machine", ROOT / "scripts" / "routines" / "machine.py")
machine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(machine)
from gtnh import Failed

AT, STORE, CU, SN, BZ = [144, 69, 325], [184, 64, 377], "gregtech:gt.metaitem.01@11035", "gregtech:gt.metaitem.01@2057", "gregtech:gt.metaitem.01@11300"
LISTED = [{"machine": "alloysmelter", "makes": [f"4 Bronze Ingot [{BZ}]"], "takes": [f"9 Tin Nugget [gregtech:gt.metaitem.01@9057]", f"3 Copper Ingot [{CU}]"], "ticks": 200, "eut": 15},
          {"machine": "alloysmelter", "makes": [f"4 Bronze Ingot [{BZ}]"], "takes": [f"3 Copper Ingot [{CU}]", f"1 Tin Dust [{SN}]"], "ticks": 200, "eut": 15}]
DUST, MOULD, GLASS = "gregtech:gt.metaitem.01@2890", "gregtech:gt.metaitem.01@32308", "minecraft:glass@0"
MELTS = [{"machine": "alloysmelter", "makes": ["1 Glass Bottle [minecraft:glass_bottle@0]"], "takes": [f"1 Glass Dust [{DUST}]", "Mold (Bottle) [gregtech:gt.metaitem.01@32305] (not used up)"], "ticks": 640, "eut": 40},
         {"machine": "alloysmelter", "makes": [f"1 Glass [{GLASS}]"], "takes": [f"1 Glass Dust [{DUST}]", f"Mold (Block) [{MOULD}] (not used up)"], "ticks": 200, "eut": 15}]
bad = 0


class Smelter:
    """As GregTech has it: a round is begun whatever the steam; when it runs out, all that was done is lost and it begins again."""

    def __init__(self, steam=0, rate=6, chest=None, other=0, listed=LISTED, holds=None):
        self.steam, self.rate, self.other, self.listed = steam, rate, other, listed
        self.chest, self.has, self.result = dict({CU: 30, SN: 10} if chest is None else chest), {}, {}
        self.mould, self.full = None, {}
        self.slots, self.t, self.max, self.prog, self.lost, self.puts, self.walked = dict(holds or {}), 0, 0, 0, 0, [], 0

    def tick(self):
        self.t += 1
        self.steam = max(0, min(32000, self.steam + self.rate - self.other))
        lies = {k: n for s, (k, n) in self.slots.items() if s < 2}
        needs = ({DUST: 1}, MOULD, GLASS, 1) if DUST in lies else ({CU: 3, SN: 1}, None, BZ, 4)
        if not self.max and all(lies.get(k, 0) >= n for k, n in needs[0].items()) and (not needs[1] or needs[1] in lies):
            self.makes = needs[2:]
            for s, n in [(s, needs[0][k]) for s, (k, _) in list(self.slots.items()) if s < 2 and k in needs[0]]:
                k, m = self.slots.pop(s)
                if m > n:
                    self.slots[s] = (k, m - n)
            self.max, self.prog = 400, 0
        elif self.max:
            if self.prog >= 0 and self.steam < 30:
                self.lost += self.prog > 0
                self.prog = -100
                return
            self.steam -= 30 * (self.prog >= 0)
            self.prog += 1
            if self.prog >= self.max:
                self.max = self.prog = 0
                k, n = self.makes
                self.slots[2] = (k, self.slots.get(2, (k, 0))[1] + n)

    def move(self, a, b, k, n):
        a[k] = a.get(k, 0) - n
        b[k] = b.get(k, 0) + n

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    @contextlib.asynccontextmanager
    async def turn(self, at): yield lambda: None
    async def come_to(self, place): pass
    async def pulse(self): return {"carries": {k: n for k, n in self.has.items() if n > 0}}
    async def reach(self, at): pass
    async def sleep(self, seconds, on=None):
        for _ in range(int(20 * seconds)):
            self.tick()
    async def count(self, k): return self.has.get(k, 0)
    async def counts(self, ks): return {k: self.has.get(k, 0) for k in ks}
    async def stock(self, store, *ks): return await self.counts(ks), {k: self.chest.get(k, 0) for k in ks}, {}

    async def fetch(self, store, take):
        self.walked += 1
        for k, n in take.items():
            self.move(self.chest, self.has, k, min(n, self.chest.get(k, 0)))
        return dict(take)

    async def stow(self, store, what=None):
        for k in list(what):
            self.move(self.has, self.chest, k, self.has.get(k, 0))
        return {}

    tends, hidden = 0, ()       # (How often its window was asked for, and when somebody stood before it.)

    async def block(self, at, machine=None):
        return {"id": "gregtech:gt.blockmachines", "tanks": [{"fluid": "steam", "amount": self.steam, "capacity": 32000}],
                "gregtech": {"kind": "MTESteamAlloySmelterBronze", "mMaxProgresstime": self.max, "mProgresstime": self.prog, "isActive": self.max > 0}}

    async def order(self, order, **a):
        if order == "recipes":
            return {"ok": True, "machines": [r for r in self.listed if not r.get("only") or r["only"] == a["of"]]}
        if order == "stow":
            return await self.stow(None, a["what"])
        assert order == "tend"
        if self.tends in self.hidden:
            self.tends += 1
            raise Failed("the gregtech:gt.blockmachines at 144 69 325 is not in sight", "unreachable")
        self.tends += 1
        out = {}
        for t in a.get("take") or ():
            k, n = self.slots.pop(t["slot"])
            assert n == t["count"]
            self.has[k] = self.has.get(k, 0) + n
            out[k] = out.get(k, 0) + n
        for p in a.get("put") or ():
            # (As a click with shift: to its like, or to an empty one of the two slots.)
            s = next((s for s in (0, 1) if self.slots.get(s, (0,))[0] == p["what"]), next((s for s in (0, 1) if s not in self.slots), None))
            if s is None:
                raise Failed(f"nothing of {p['what']} went in", "missing")
            self.has[p["what"]] -= p["count"]
            assert self.has[p["what"]] >= 0
            self.slots[s] = (p["what"], self.slots.get(s, (0, 0))[1] + p["count"])
        if a.get("put"):
            self.puts.append((a["put"][0]["count"] // 3, self.steam))
        return {"took": out, "put": {p["what"]: p["count"] for p in a.get("put") or ()}, "holds": [{"slot": s, "id": k.split("@")[0], "meta": int(k.split("@")[1]), "count": n} for s, (k, n) in self.slots.items()]}

    async def attempt(self, order, **a):
        try:
            return await self.order(order, **a)
        except Failed as e:
            return {"ok": False, "error": str(e), "kind": e.kind}


def body_of(b):
    """Bodies at the one machine, each with his own hands, and the turns of the real body.py."""
    from gtnh.body import Body
    turns = {}

    def one(name):
        class His(Smelter):
            def __init__(self):
                self.__dict__.update({k: v for k, v in b.__dict__.items()})
                self.has, self.result, self.name = {}, {}, name

            def __setattr__(self, k, v):
                self.__dict__[k] = v
                if k in ("steam", "max", "prog", "t", "lost", "makes"):
                    b.__dict__[k] = v

            def __getattribute__(self, k):
                return getattr(b, k) if k in ("steam", "max", "prog", "t", "lost", "makes") else super().__getattribute__(k)

            def memory(self, _): return turns
            turn = Body.turn

            async def sleep(self, seconds, on=None):
                await super().sleep(seconds)
                await asyncio.sleep(0)
        return His()
    return one


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("ok " if ok else "BAD", what, "" if ok else more)


async def go(b, rounds, **more):
    machine.time = types.SimpleNamespace(monotonic=lambda: b.t / 20)
    try:
        return await machine.run(b, AT, [{"what": CU, "count": 3 * rounds}, {"what": SN, "count": rounds}], machine="alloysmelter", store=STORE, **more)
    except Failed as e:
        return {"failed": str(e), "kind": e.kind}


async def main():
    b = Smelter()
    a = await go(b, 3)
    check("three rounds from an empty tank: one at a time, each once there is steam for it, and none is lost", a == {} and b.chest[BZ] == 12 and not b.lost and [n for n, _ in b.puts] == [1, 1, 1] and min(s for _, s in b.puts) >= 12000, (a, b.chest, b.lost, b.puts))
    check(f"  in {b.t / 20:.0f} s, as fast as the boiler makes it", b.t / 20 < 3 * 100 + 60 and b.walked == 1, b.t / 20)
    n, lost = b.tends, []
    for i in range(n):          # (Whichever of them it is, the first look, a load, or what is taken out.)
        b = Smelter()
        b.hidden = (i, i + 1)
        a = await go(b, 3)
        if a != {} or b.chest[BZ] != 12 or b.lost:
            lost.append((i, a, b.chest))
    check(f"somebody walks before it at any of the {n} times its window is opened: nothing is lost", not lost, lost)
    b = Smelter()
    b.hidden = range(2, 1000)
    a = await go(b, 3)
    check("  it stays out of sight: he says so", a.get("kind") == "unreachable", a)

    class Jammed(Smelter):
        """One that runs on current, and lets no tin in."""
        async def block(self, at, machine=None):
            return {"id": "gregtech:gt.blockmachines", "gregtech": {"kind": "MTEAlloySmelter"}}

        async def order(self, order, **a):
            full = [p for p in a.get("put") or () if p["what"] == SN]
            if full:
                a["put"] = [p for p in a["put"] if p["what"] != SN]
            return {**await super().order(order, **a), **({"short": ["put 0 of 3 tin"]} if full else {})}

    b = Jammed()
    b.hidden = (3, 4)
    a = await go(b, 3)
    check("half loaded, and out of sight when that is to come out again: all of it is back in the chest", a.get("kind") == "full" and b.chest == {CU: 30, SN: 10} and not b.slots, (a, b.chest, b.slots))
    b = Smelter(steam=32000)
    a = await go(b, 4)
    check("a full tank: two rounds at once, for which it is enough", a == {} and b.puts[0][0] == 2 and b.chest[BZ] == 16 and not b.lost, (a, b.puts, b.lost))
    b = Smelter()
    a = await go(b, 2, leave=True)
    check("with `leave` the last of it is left at work", a["running"] and b.chest.get(BZ, 0) == 0 and not b.lost, (a, b.chest))
    check("  and he says how long that is", 15 <= a["done_in"] <= 21, a)
    await b.sleep(30)
    check("  and all it made lies in it", b.slots == {2: (BZ, 8)}, b.slots)
    b = Smelter(steam=32000)
    a = await go(b, 2, leave=True)
    check("two rounds put in at once: both are counted in what he says", 36 <= a["done_in"] <= 41 and a["ready_in"] <= 21, a)
    await b.sleep(a["done_in"])
    check("  and by then all of it is done", b.slots == {2: (BZ, 8)}, (a, b.slots))
    b = Smelter(steam=32000)
    b.hidden = range(3, 99)     # (the look at what stands in it, one before the steam, the load)
    a = await go(b, 2, leave=True)
    check("no look into it once all is in: loaded all the same, and how long is not said", len(b.puts) == 1 and "failed" not in a and a["running"] and "done_in" not in a, (a, b.puts, b.tends))
    b = Smelter(rate=0)
    a = await go(b, 2)
    check("no steam: it says so in seven minutes, and all is back in the chests", a["kind"] == "time" and "boiler" in a["failed"] and b.t / 20 < 480 and b.chest == {CU: 30, SN: 10} and not b.puts, (a, b.chest, b.t / 20))
    b = Smelter(steam=20000, rate=0)
    a = await go(b, 2)
    check("the boiler goes out after a round: what was made is brought too", a["kind"] == "time" and b.chest == {CU: 27, SN: 9, BZ: 4}, (a, b.chest))
    b = Smelter(steam=12700, rate=6, other=5, holds={2: (BZ, 2)})
    a = await go(b, 1)
    check("what lay in it before is not taken for its work, but it comes along with what fell on it", a == {} and b.chest.get(BZ, 0) in (4, 6), (a, b.chest))
    b = Smelter(listed=[])
    a = await go(b, 2)
    check("a recipe that is not listed: one round at a time, each with a full tank", a == {} and b.chest[BZ] == 8 and [n for n, _ in b.puts] == [1, 1] and min(s for _, s in b.puts) >= 31000, (a, b.puts))
    stone = [{"machine": "macerator", "only": "minecraft:cobblestone", "takes": ["1 Cobblestone [minecraft:cobblestone]"], "ticks": 98, "eut": 4}]
    a = await machine.doses(Smelter(listed=stone), "macerator", [{"what": "minecraft:cobblestone@0", "count": 45}])
    check("what is listed without a number, and found only if asked for so: 45 rounds of 1,568 L", a == ([{"what": "minecraft:cobblestone@0", "count": 1}], 45, 1568), a)
    glass = [{"machine": "alloysmelter", "takes": ["1 Glass Dust [x:dust@5]", f"Mold ({m}) [x:mold@{i}] (not used up)"], "ticks": t, "eut": e} for i, (m, t, e) in enumerate((("Bottle", 64, 4), ("Block", 200, 16)))]
    a = await machine.doses(Smelter(listed=glass), "alloysmelter", [{"what": "x:dust@5", "count": 3}])
    check("of two that differ by the mould, the one that takes the most", a[1:] == (3, 12800), a)
    a = await machine.doses(Smelter(listed=glass), "alloysmelter", [{"what": "x:dust@5", "count": 3}], ["x:mold@0"])
    check("  and with the mould known, the one it is for", a[1:] == (3, 1024), a)
    full = lambda b: {k: n for k, n in b.chest.items() if n}
    async def glasses(b, n, **more):
        machine.time = types.SimpleNamespace(monotonic=lambda: b.t / 20)
        try:
            return await machine.run(b, AT, [{"what": DUST, "count": n}], machine="alloysmelter", store=STORE, tools=[MOULD], **more)
        except Failed as e:
            return {"failed": str(e), "kind": e.kind}
    b = Smelter(steam=32000, listed=MELTS, chest={DUST: 5, MOULD: 1})
    a = await glasses(b, 3)
    check("glass: the mould goes in with the dust, and is back in the chests after", a == {} and full(b) == {DUST: 2, MOULD: 1, GLASS: 3} and not b.slots and b.result["made"] == {GLASS: 3}, (a, full(b), b.slots, b.result))
    b = Smelter(steam=32000, listed=MELTS, chest={DUST: 5})
    a = await glasses(b, 3)
    check("  no mould there: nothing goes in", a["kind"] == "missing" and MOULD in a["failed"] and full(b) == {DUST: 5} and not b.puts, (a, full(b)))
    # What others left in both slots: as it was found in the game, three copper ingots and nine copper dust.
    CD = "gregtech:gt.metaitem.01@2035"
    b = Smelter(steam=32000, holds={0: (CU, 3), 1: (CD, 9)})
    a = await go(b, 1)
    check("both slots taken by what others left: it goes to the chests, and the work is done", a == {} and full(b) == {CU: 30, SN: 9, CD: 9, BZ: 4} and not b.slots, (a, full(b), b.slots))
    b = Smelter(steam=32000, listed=MELTS, chest={DUST: 5, MOULD: 1}, holds={0: (CU, 3), 1: (CD, 9), 2: (BZ, 4)})
    a = await glasses(b, 1)
    check("  for glass too, with bronze where the glass is to come", a == {} and full(b) == {DUST: 4, MOULD: 1, GLASS: 1, CU: 3, CD: 9, BZ: 4} and not b.slots, (a, full(b), b.slots))
    b = Smelter(steam=32000, listed=MELTS, chest={DUST: 5, MOULD: 1}, holds={0: (CU, 3), 1: (CD, 9)})
    a = await glasses(b, 1, steam=12800)
    check("  and when he is told of the steam", a == {} and full(b) == {DUST: 4, MOULD: 1, GLASS: 1, CU: 3, CD: 9} and not b.slots, (a, full(b), b.slots))
    b = Smelter(steam=32000, listed=MELTS, chest={DUST: 5, MOULD: 1})
    a = await glasses(b, 2, steam=25600)
    check("  told of the steam, with nothing in it: the mould goes in and comes back", a == {} and full(b) == {DUST: 3, MOULD: 1, GLASS: 2} and not b.slots, (a, full(b), b.slots))
    b = Smelter(steam=32000, holds={0: (CU, 6), 1: (SN, 2)})
    a = await go(b, 1)
    check("  one that is at work for another is waited for first", a == {} and full(b) == {CU: 27, SN: 9, BZ: 12} and not b.slots, (a, full(b), b.slots))
    b = Smelter(steam=32000, holds={0: (CU, 1), 1: (CD, 9)})
    a = await go(b, 1, leave=True)
    check("  and it is not carried off when the machine is left at work", a.get("running") and full(b) == {CU: 28, SN: 9, CD: 9}, (a, full(b), b.slots))
    # Only half of a load goes in: none of it stays.
    b = Smelter(steam=32000)
    async def order(order, real=b.order, **a):
        if order == "tend" and a.get("put"):
            await real("tend", at=AT, put=a["put"][:1])
            raise Failed(f"nothing of {a['put'][1]['what']} went in", "missing")
        return await real(order, **a)
    b.order = order
    a = await go(b, 1)
    check("half of a load does not go in: the other half comes out again", a["kind"] == "missing" and full(b) == {CU: 30, SN: 10} and not b.slots, (a, full(b), b.slots))
    b = Smelter(steam=32000, listed=MELTS, chest={DUST: 5})
    machine.time = types.SimpleNamespace(monotonic=lambda: b.t / 20)
    try:
        a = await machine.run(b, AT, [{"what": DUST, "count": 1}], machine="alloysmelter", store=STORE)
    except Failed as e:
        a = str(e)
    check("dust without its mould: told, and out again", "does not work" in a and full(b) == {DUST: 5} and not b.slots, (a, full(b), b.slots))
    # The mould comes back whatever happens, and stays where a hand put it for work that says nothing of one.
    b = Smelter(steam=32000, listed=MELTS, chest={DUST: 5}, holds={1: (MOULD, 1)})
    machine.time = types.SimpleNamespace(monotonic=lambda: b.t / 20)
    a = await machine.run(b, AT, [{"what": DUST, "count": 2}], machine="alloysmelter", store=STORE)
    check("a mould put in by hand, and a job that does not name it: it stays, and the glass is made", a == {} and full(b) == {DUST: 3, GLASS: 2} and b.slots == {1: (MOULD, 1)}, (a, full(b), b.slots))
    b = Smelter(steam=32000, listed=MELTS, chest={DUST: 5, MOULD: 1})
    real, seen = b.sleep, []
    async def sleep(seconds, on=None):
        await real(seconds)
        if MOULD in [k for k, _ in b.slots.values()]:
            seen.append(1)
            raise asyncio.CancelledError
    b.sleep = sleep
    try:
        await glasses(b, 3)
    except asyncio.CancelledError:
        a = "called away"
    check("  called away with the mould in the machine: he takes it along", a == "called away" and seen and b.has.get(MOULD) == 1 and MOULD not in [k for k, _ in b.slots.values()], (a, b.has, b.slots))
    b = Smelter(steam=3000, rate=0, listed=MELTS, chest={DUST: 5, MOULD: 1})
    a = await glasses(b, 3)
    check("  no steam: the mould and the dust go home", "failed" in a and full(b) == {DUST: 5, MOULD: 1} and not b.slots, (a, full(b), b.slots))
    b = Smelter(steam=32000, listed=MELTS, chest={DUST: 5, MOULD: 1})
    b.block = lambda at, machine=None, real=b.block: electric(real, at)
    async def electric(real, at):
        a = await real(at)
        return {**a, "gregtech": {**a["gregtech"], "kind": "MTEAlloySmelter"}}
    a = await glasses(b, 3)
    check("  in a machine on current too", a == {} and full(b) == {DUST: 2, MOULD: 1, GLASS: 3} and not b.slots, (a, full(b), b.slots))
    b.listed, b.chest = [], {DUST: 5, MOULD: 1}
    a = await glasses(b, 60 // 20, wait=2)
    check("  and when that is not done in time", a["kind"] == "time" and full(b)[MOULD] == 1, (a, full(b), b.slots))
    # Full hands: only so many slots come out at a time.
    b = Smelter(steam=32000, holds={0: (CU, 3), 1: (CD, 9), 2: (BZ, 4)})
    async def order(order, real=b.order, **a):
        if order == "tend" and a.get("take"):
            a["take"] = a["take"][:max(0, 2 - sum(k in (CD, BZ) for k, n in b.has.items() if n))]
        return await real(order, **a)
    b.order = order
    a = await go(b, 1)
    check("hands too full for all that lies in it: he goes twice", a == {} and full(b) == {CU: 30, SN: 9, CD: 9, BZ: 8} and not b.slots, (a, full(b), b.slots))
    # What another loaded stands still for want of steam, and some comes: that is his work, not what is left over.
    b = Smelter(steam=0, rate=10, holds={0: (CU, 3), 1: (SN, 1)})
    def tick(real=b.tick):
        # (As in the game nothing is begun under 1000 L.)
        if b.steam < 1000 and not b.max:
            b.t, b.steam = b.t + 1, b.steam + 4
        else:
            b.rate = 70
            real()
    b.tick = tick
    a = await go(b, 1)
    check("another's load that waits for steam is not taken out", a == {} and full(b) == {CU: 27, SN: 9, BZ: 8} and not b.lost, (a, full(b), b.slots, b.lost))
    # Two at one machine, each with a mould of his own or none: one after the other.
    b = Smelter(steam=32000, rate=40, listed=[*LISTED, *MELTS], chest={CU: 30, SN: 10, DUST: 5, MOULD: 1})
    turns = body_of(b)
    two = [turns("Ada"), turns("Bo")]
    machine.time = types.SimpleNamespace(monotonic=lambda: b.t / 20)
    said = await asyncio.gather(machine.run(two[0], AT, [{"what": DUST, "count": 3}], machine="alloysmelter", store=STORE, tools=[MOULD]),
                                machine.run(two[1], AT, [{"what": CU, "count": 9}, {"what": SN, "count": 3}], machine="alloysmelter", store=STORE), return_exceptions=True)
    check("two at one machine: one after the other, and each has his own", said == [{}, {}] and full(b) == {CU: 21, SN: 7, DUST: 2, MOULD: 1, GLASS: 3, BZ: 12} and not b.slots, (said, full(b), b.slots))
    # Two on one pipe, 6 L a tick for both: the one that is asked first gets all it has room for.
    one, two = Smelter(rate=0), Smelter(rate=0)
    both = [one, two]
    def tick(self, real=Smelter.tick):
        real(self)
        if self is one:
            to = one if one.steam < 31990 else two
            to.steam += 6
    one.tick, two.tick = types.MethodType(tick, one), types.MethodType(tick, two)
    async def turns(b, seconds, on=None):
        for _ in range(int(2 * seconds)):       # (In step with each other, half a second at a time.)
            while b.t > min(x.t for x in both if not x.over):
                await asyncio.sleep(0)
            for _ in range(10):
                b.tick()
            await asyncio.sleep(0)
    async def feed(b):
        try:
            return await machine.run(b, AT, [{"what": CU, "count": 9}, {"what": SN, "count": 3}], machine="alloysmelter", store=STORE)
        except Failed as e:
            return str(e)
        finally:
            b.over = True
    for b in both:
        b.over, b.sleep = False, types.MethodType(turns, b)
    machine.time = types.SimpleNamespace(monotonic=lambda: max(b.t for b in both) / 20)
    a = await asyncio.wait_for(asyncio.gather(feed(one), feed(two)), 60)
    check("two on one pipe: neither loses a round, whoever gets the steam first", one.lost == two.lost == 0 and one.chest.get(BZ) == 12 and a[0] == {}, (a, one.chest, two.chest, one.lost, two.lost))
    print("   the second:", a[1], two.chest.get(BZ, 0), "bronze")


asyncio.run(main())
print("bad:", bad)
sys.exit(bad > 0)
