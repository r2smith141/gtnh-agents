#!/usr/bin/env python3
"""The boiler kept in water and charcoal, against a pretend one: python tests/boiler.py   Nothing here is shown to work in the game."""
import asyncio, importlib.util, pathlib, sys, types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("boiler", ROOT / "scripts" / "routines" / "boiler.py")
boiler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boiler)
from gtnh import Failed

AT, USER, STORE, COAL = [144, 69, 323], [144, 69, 325], [184, 64, 377], "minecraft:coal@1"
(WET, FIRED), (PAIL, BUCKET) = boiler.CLAY, boiler.IRON
bad = 0


class Boiler:
    """As GregTech has it: hot and without water it notes so, and what is poured in then is its end."""

    def __init__(self, water=16000, heat=400, burning=100, fuel=0, chest=None, user=(5000, False), blind=False, stopped=False):
        self.water, self.heat, self.burning, self.fuel, self.user, self.blind = water, heat, burning, fuel, user, blind
        self.chest, self.has, self.result, self.log, self.slot, self.boom, self.stopped = dict({COAL: 64, FIRED: 4} if chest is None else chest), {}, {}, [], None, False, stopped

    def move(self, a, b, k, n):
        a[k] = a.get(k, 0) - n
        b[k] = b.get(k, 0) + n

    passing = 0     # (How many looks at the boiler are hidden by somebody.)
    board = ()      # (The jobs on it.)

    @property
    def line(self):
        async def order(o):
            assert o == "jobs"
            return {"ok": True, "jobs": list(self.board)}
        return types.SimpleNamespace(order=order)

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    async def sleep(self, *_): pass
    async def reach(self, at): pass
    tank, holds, clogged = None, 0, False
    def well(self): return {"at": [1, 63, 1], **({"tank": self.tank} if self.tank else {})}
    async def count(self, k): return self.has.get(k, 0)
    async def counts(self, ks): return {k: self.has.get(k, 0) for k in ks}
    async def stock(self, store, *ks): return await self.counts(ks), {k: self.chest.get(k, 0) for k in ks}, {}

    async def block(self, at, machine=None):
        if self.tank and list(at) == self.tank["at"]:
            return {"tanks": [{"fluid": "water", "amount": self.holds, "capacity": 432000}] if self.holds is not None else []}
        if self.passing and list(at) == AT:
            self.passing -= 1
            return {"id": "gregtech:gt.blockmachines", "inSight": False, "note": "not in sight"}
        if self.blind:
            return {"id": "gregtech:gt.blockmachines", "inSight": False, "note": "not in sight"}
        if list(at) == USER:
            return {"tanks": [{"fluid": "steam", "amount": self.user[0], "capacity": 32000}], "gregtech": {"kind": "MTESteamAlloySmelterBronze", "isActive": self.user[1]}}
        return {"tanks": [{"fluid": "water" if self.water else None, "amount": self.water, "capacity": 16000}, {"fluid": None, "amount": 0, "capacity": 16000}],
                "keeps": {"mProcessingEnergy": self.burning}, "gregtech": {"kind": "MTEBoilerBronze", "mTemperature": self.heat}}

    async def fetch(self, store, take):
        got = {k: min(n, self.chest.get(k, 0)) for k, n in take.items()}
        for k, n in got.items():
            self.move(self.chest, self.has, k, n)
        return {k: n for k, n in got.items() if n}

    async def order(self, order, **a):
        self.log.append((order, a))
        if order == "use" and self.tank and a.get("at") == self.tank["at"]:
            if self.clogged:
                raise Failed("no way there", "unreachable")
            full = {FIRED: WET, BUCKET: PAIL}[a["with_"]]
            self.has[a["with_"]] -= a["times"]
            self.has[full] = self.has.get(full, 0) + a["times"]
            self.holds -= 1000 * a["times"]
            return {}
        if order == "use" and a.get("on") == boiler.WATER:
            full = {FIRED: WET, BUCKET: PAIL}[a["with_"]]
            self.has[a["with_"]] -= a["times"]
            self.has[full] = self.has.get(full, 0) + a["times"]
        elif order == "use":
            assert a["with_"] == PAIL       # (A click with a clay one pours nothing.)
            self.move(self.has, self.has, PAIL, 0)
            self.has[PAIL] -= 1
            self.has[BUCKET] = self.has.get(BUCKET, 0) + 1
            self.pour()
        elif order == "tend":
            for p in a.get("put") or ():
                if p["slot"] == 0:
                    assert p == {"what": WET, "count": 1, "slot": 0} and self.slot is None
                    self.has[WET] -= 1
                    self.slot = WET if self.stopped else FIRED
                    if not self.stopped:
                        self.pour()
                else:
                    assert p["slot"] == 3 and p["what"] == COAL
                    self.has[COAL] -= p["count"]
                    self.fuel += p["count"]
            for t in a.get("take") or ():
                if t == WET or isinstance(t, dict) and t["slot"] == 0:
                    if self.slot == WET:
                        self.has[WET], self.slot = self.has.get(WET, 0) + 1, None
                elif t == FIRED:
                    if self.slot != FIRED:
                        continue
                    self.has[FIRED], self.slot = self.has.get(FIRED, 0) + 1, None
                else:
                    self.has[COAL], self.fuel = self.has.get(COAL, 0) + t["count"], self.fuel - t["count"]
            lies = [{"slot": 0, "id": WET.split("@")[0], "meta": 0, "count": 1}] if self.slot == WET else []
            return {"holds": lies + ([{"slot": 3, "id": "minecraft:coal", "meta": 1, "count": self.fuel}] if self.fuel else [])}
        return {"ok": True}

    async def attempt(self, order, **a):
        if order == "stow":
            for k in a["what"]:
                self.move(self.has, self.chest, k, self.has.get(k, 0))
            return {"ok": True}
        try:
            return await self.order(order, **a)
        except Failed as e:
            return {"ok": False, "error": str(e)}

    def pour(self):
        self.boom |= self.heat > 100 and not self.water
        self.water = min(16000, self.water + 1000)


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("ok " if ok else "BAD", what, "" if ok else more)


async def visit(b, **more):
    try:
        a = await boiler.run(b, AT, STORE, machines=[USER], **more)
    except Failed as e:
        a = {"failed": str(e), "kind": e.kind, "lacks": getattr(e, "lacks", None)}
    return a, not b.boom and not any(b.has.values()) and b.slot is None


async def main():
    b = Boiler()
    a, clean = await visit(b)
    check("hot, a little left: it gets what it needs for 25 minutes and no more, the rest goes back", clean and a["put"] == 2 and 25 * 60 <= a["steams_for"] < 32 * 60 and b.chest[COAL] == 62, (a, b.chest))
    b = Boiler(burning=160, fuel=3)
    a, clean = await visit(b)
    check("fuel enough: none is put in", clean and a["put"] == 0 and b.chest[COAL] == 64, a)
    b = Boiler(user=(30000, False))
    a, clean = await visit(b)
    check("steam enough everywhere: the fire goes down", clean and a["put"] == 0 and a["rests"], a)
    b = Boiler(user=(30000, True))
    a, clean = await visit(b)
    check("  but not while a machine is at work", clean and a["put"] > 0 and "rests" not in a, a)
    for what, job, lit in (("  nor while one is about to be loaded", {"status": "taken"}, True), ("  or that waits on the board", {"status": "open"}, True), ("  a load that is stuck keeps no fire", {"status": "blocked"}, False),
                           ("  nor does that of a machine elsewhere", {"status": "taken", "at": [1, 2, 3]}, False), ("  nor a visit that only takes out", {"status": "taken", "put": []}, False)):
        b = Boiler(user=(30000, False), heat=20, burning=0)
        b.board = [{"status": job["status"], "args": {"at": job.get("at", USER), "put": job.get("put", [{"what": "x", "count": 5}])}}, {"status": "open"}]
        a, clean = await visit(b)
        check(what, clean and (a["put"] > 0) == lit and ("rests" in a) != lit, a)
    b = Boiler(heat=20, burning=0)
    a, clean = await visit(b)
    check("cold, with water in it: it is lit", clean and a["put"] == 4, a)
    b = Boiler(water=5500, heat=500)
    a, clean = await visit(b)
    check("low water: topped up out of clay buckets by its window, hot as it is, and the buckets go back", clean and b.water == 9500 and b.chest[FIRED] == 4, (a, b.water, b.chest))
    b = Boiler(water=5500, chest={COAL: 9, BUCKET: 2})
    a, clean = await visit(b)
    check("  or out of iron ones by a click", clean and b.water == 7500 and b.chest[BUCKET] == 2, (a, b.water, b.chest))
    for heat in (99, 130, 500):
        b = Boiler(water=0, heat=heat, fuel=3)
        a, clean = await visit(b)
        check(f"dry at {heat} degrees: no water, the fuel out, and it says so", clean and b.water == 0 and b.fuel == 0 and "EXPLODE" in a["failed"], (a, b.water, b.fuel))
    for heat, chest in (99, {COAL: 9, BUCKET: 2}), (500, {COAL: 9, BUCKET: 2}), (20, {COAL: 9}):
        b = Boiler(water=0, heat=heat, fuel=3 * (heat > 20), burning=0, chest=chest, user=(30000, False))
        b.board = [{"status": "taken", "args": {"at": USER, "put": [{"what": "x", "count": 5}]}}]
        a, clean = await visit(b)
        check(f"  dry at {heat} degrees with a load about to go in: neither water nor fire", clean and b.water == 0 and b.fuel == 0 and "failed" in a, (a, b.water, b.fuel))
    b = Boiler(water=80, heat=500, fuel=3)
    a, clean = await visit(b)
    check("all but dry, for no more than a minute and a half: no water either", clean and b.water == 80 and b.fuel == 0 and "EXPLODE" in a["failed"], (a, b.water, b.fuel))
    b = Boiler(water=0, heat=80, fuel=3)
    a, clean = await visit(b)
    check("dry, not yet boiling but with a fire under it: no water either", clean and b.water == 0 and b.fuel == 0 and "EXPLODE" in a["failed"], (a, b.water, b.fuel))
    b = Boiler(water=0, heat=300, stopped=True)
    b.slot = WET
    a, clean = await visit(b)
    check("hot and dry with a full bucket left in its window: that is taken out", clean and b.water == 0 and b.chest[WET] == 1, (a, b.water, b.chest))
    b = Boiler(water=3000, stopped=True)
    a, clean = await visit(b)
    check("a bucket that it does not drink is not left in it", clean and b.water == 3000 and "poured nothing" in a["failed"], (a, b.slot, b.has))
    b = Boiler(water=0, heat=60, burning=0)
    a, clean = await visit(b)
    check("dry and cool: water first, then the fire", clean and b.water == 4000 and a["put"] == 4 and [o for o, q in b.log if q.get("put")] and b.log.index(next(x for x in b.log if x[1].get("put") and x[1]["put"][0]["slot"] == 3)) > max(i for i, x in enumerate(b.log) if x[1].get("put") and x[1]["put"][0]["slot"] == 0), (a, b.log))
    b = Boiler(water=5500, heat=500)
    b.passing = 3
    a, clean = await visit(b)
    check("somebody walks before it for three seconds: he waits, and pours in the four buckets there are", clean and b.water == 9500, a)
    b = Boiler(water=0, heat=60, blind=True)
    a, clean = await visit(b)
    check("one that cannot be read is left alone", clean and a["kind"] == "unreachable" and not b.log, a)
    RAIN = {"at": [143, 70, 322], "keep": 200000, "box": [130, 310, 170, 340]}
    shore = lambda b: sum(q["times"] for o, q in b.log if o == "use" and q.get("on"))
    for what, holds, clogged, tank, drawn, dipped in (("water from the rain tank, none from the shore", 399000, False, RAIN, 4, 0), ("  down to its limit, the rest from the shore", 202500, False, RAIN, 2, 2), ("  nothing at the limit", 200999, False, RAIN, 0, 4),
            ("  nor below it", 5000, False, RAIN, 0, 4), ("  nor when it cannot be read", None, False, RAIN, 0, 4), ("  no way to it: the shore", 399000, True, RAIN, 0, 4), ("  a boiler elsewhere is not filled there", 399000, False, {**RAIN, "box": [190, 490, 210, 520]}, 0, 4)):
        b = Boiler(water=5500, heat=500)
        b.tank, b.holds, b.clogged = tank, holds, clogged
        a, clean = await visit(b)
        check(what, clean and b.water == 9500 and b.chest[FIRED] == 4 and b.holds == (holds and holds - 1000 * drawn) and shore(b) == dipped, (a, b.water, b.holds, b.log))
    for what, q, rest in (("cold, unlit, wet, nobody wants steam: come again in an hour", {}, True), ("  not while it is warm", {"heat": 90}, False), ("  nor with a fire in it", {"burning": 50}, False), ("  nor with fuel in it", {"fuel": 1}, False),
            ("  nor at 6,000 mB", {"water": 6000}, False), ("  nor when a machine wants steam", {"user": (5000, False)}, False)):
        b = Boiler(**{"heat": 20, "burning": 0, "user": (30000, False), "water": 7000, **q})
        a, clean = await visit(b)
        check(what, clean and (a.get("again_in") == 3600) == rest and ("again_in" in a) == rest, a)
    b = Boiler(chest={FIRED: 1})
    a, clean = await visit(b)
    check("no charcoal: it says how long it goes on", clean and a["kind"] == "missing" and "minutes more" in a["failed"], a)
    b = Boiler(water=3000, chest={COAL: 9})
    a, clean = await visit(b)
    check("no bucket: it says so", clean and a["kind"] == "missing" and "bucket" in a["failed"], a)


asyncio.run(main())
print("bad:", bad)
sys.exit(bad > 0)
