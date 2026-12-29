"""Keep a small coal boiler in water and charcoal: one visit, as a job that comes back. It is given no more than it needs till the next
visits, and nothing at all while there is steam enough everywhere: then the fire goes down, and it is lit again when steam is used.

A boiler that is hot and has run dry EXPLODES when it gets water (seen in the lab, and read in GregTech): it gets none till it is cool."""
from gtnh import Failed

WATER = "minecraft:water"
CLAY = ("IguanaTweaksTConstruct:clayBucketWater@0", "IguanaTweaksTConstruct:clayBucketFired@0")
IRON = ("minecraft:water_bucket@0", "minecraft:bucket@0")
IN, FIRE = 0, 3     # the slots of its window, as `tend` numbers them: where a full bucket goes, and the fuel
# By GregTech's code (MTEBoiler, MTEBoilerBronze): it steams above 100 degrees, however hot, 6 L a tick. A degree costs one of its
# units of heat and is lost in 46 ticks; a piece of charcoal is 160 units. At 500 it burns nothing it does not need: a piece lasts 6 minutes
# then, and 95 s while it heats up (both seen on the real one).
BOILS, UNIT, PIECE = 100, 46 / 20, 160
DRY = 100           # mB: with less it may run dry before the water is in (it boils off 3 in 4 s; he may wait twice for a clear view, and for who is at its window)
COOL = 60           # degrees: dry and with a fire in it, it gets water only up to here, as it gains a degree in 12 ticks and is not to boil before the water is in
LOW, FULL = 6000, 15000
REST = 3600         # seconds till a boiler is looked at again that is cold, unlit and wet while nobody wants its steam (the scheduler sends somebody at once when one of its machines is to be loaded)
ENOUGH = 0.9        # of a machine's tank: it wants no more steam


def lasts(b):
    """For how many seconds it goes on steaming with what is in it."""
    return max(0.0, (b["heat"] + b["burning"] + PIECE * b["fuel"] - BOILS) * UNIT)


def dangerous(b):
    """Whether water might make it explode: dry, or nearly, and hot, or soon to be so by its own fire."""
    return b["water"] < DRY and b["heat"] >= (COOL if b["burning"] or b["fuel"] else BOILS - 5)


async def read(body, at, fuel):
    for left in (3, 2, 1, 0):
        await body.reach(at)
        a = await body.block(at, machine=True)
        if a.get("inSight") is not False or not left:
            break
        await body.sleep(1, "a clear view of the boiler")       # (Somebody walks between.)
    g = a.get("gregtech") or {}
    if "Boiler" not in g.get("kind", "") or not a.get("tanks") or "mTemperature" not in g:
        # (What cannot be read is never taken for empty or for cold.)
        raise Failed(f"no boiler that can be read at {at}: {a.get('note') or a.get('id')}", "unreachable" if a.get("inSight") is False else "args")
    held = {h["slot"]: h for h in (await body.order("tend", at=at)).get("holds") or ()}
    tank = {t["fluid"]: t["amount"] for t in a.get("tanks") or () if t.get("fluid")}
    in_fire = held.get(FIRE) or {}
    return {"water": tank.get("water", 0), "steam": tank.get("steam", 0), "heat": g["mTemperature"], "burning": max(0, (a.get("keeps") or {}).get("mProcessingEnergy", 0)),
            "fuel": in_fire.get("count", 0) if f"{in_fire.get('id')}@{in_fire.get('meta', 0)}" == fuel else 0}


async def sated(body, machines):
    """Whether none of the machines wants steam: each has its tank full, none is at work, and nobody is to load one just now. (A cold boiler
    takes minutes to steam again, and a load drinks a full tank in less.)"""
    jobs = (await body.line.order("jobs")).get("jobs") or ()
    if any(j.get("status") in ("open", "taken") and (j.get("args") or {}).get("put") and (j.get("args") or {}).get("at") in [list(m) for m in machines] for j in jobs):
        return False
    for at in machines:
        await body.reach(at)
        a = await body.block(at, machine=True)
        tank = next((t for t in a.get("tanks") or () if t.get("fluid") in ("steam", None)), None)
        if not tank or tank["amount"] < ENOUGH * tank["capacity"] or (a.get("gregtech") or {}).get("isActive"):
            return False
    return bool(machines)


async def spare(body, at):
    """(The tank that this boiler fills from, how many buckets may be drawn there now): "tank" in water.json, {"at": [x, y, z], "keep": mB that stay
    in it, "box": [x0, z0, x1, z1] of the boilers it is for}. One that cannot be read gives nothing."""
    tank = (body.well() or {}).get("tank")
    if not tank or not (tank["box"][0] <= at[0] <= tank["box"][2] and tank["box"][1] <= at[2] <= tank["box"][3]):
        return None, 0
    try:
        await body.reach(tank["at"])
        a = await body.block(tank["at"], machine=True)
    except Failed:
        return tank["at"], 0
    return tank["at"], max(0, (sum(t["amount"] for t in a.get("tanks") or () if t.get("fluid") == "water") - tank["keep"]) // 1000)


async def water(body, at, store, want, fuel):
    """Bucket after bucket, as many at a time as there are, till there is enough. The buckets go back."""
    kinds = [*CLAY, *IRON]
    carried, stored = (await body.stock(store, *kinds))[:2] if store else (await body.counts(kinds), {})
    full, empty = next(((f, e) for f, e in (CLAY, IRON) if carried[f] + carried[e] + stored.get(f, 0) + stored.get(e, 0)), (None, None))
    if not full:
        raise Failed("the boiler wants water, and there is no bucket", "missing", {CLAY[1]: 1})
    n = min(8, -(-want // 1000))
    poured, lent = 0, {}
    try:
        for k in (full, empty):
            if store and (more := min(stored.get(k, 0), n - carried[full] - carried[empty] - sum(lent.values()))) > 0:
                lent.update(await body.fetch(store, {k: more}))
        have = await body.counts([full, empty])
        if (dip := min(have[empty], n - have[full])) > 0:
            tank, there = await spare(body, at)
            if there:
                await body.attempt("use", at=tank, with_=empty, times=min(dip, there))
                have = await body.counts([full, empty])
                dip = min(have[empty], n - have[full])
            if dip > 0:     # (The shore gives what the tank does not.)
                await body.order("use", on=WATER, with_=empty, times=dip, radius=64)
        for _ in range(min(n, (await body.counts([full]))[full])):
            # (Looked at before each: on the way it may have boiled dry.)
            b = await read(body, at, fuel)
            if dangerous(b) or b["water"] > FULL:
                break
            if full == IRON[0]:
                await body.order("use", at=list(at), with_=full)
            else:   # (A click with a clay one pours nothing.)
                await body.order("tend", at=list(at), put=[{"what": full, "count": 1, "slot": IN}])
                await body.sleep(1, "the boiler to drink")
                await body.order("tend", at=list(at), take=[empty])
            if (await read(body, at, fuel))["water"] <= b["water"]:
                if full != IRON[0]:     # (Not left there: it would be poured in whenever the empty ones before it are taken out, hot and dry or not.)
                    await body.attempt("tend", at=list(at), take=[full])
                raise Failed(f"a {full} poured nothing into the boiler", "other")
            poured += 1
            body.got(poured=poured)
    finally:
        if store and lent:
            await body.attempt("stow", what=[full, empty], near=list(store), radius=16)
    return poured


async def run(body, at, store, machines=(), fuel="minecraft:coal@1", most=4, minutes=25):
    """`machines`: those that live on its steam. `most`: pieces of fuel a visit, `minutes`: for how long there is to be steam."""
    at = list(at)
    had = await body.count(fuel)
    # (Taken along, or every other visit would be two ways. What is not needed goes back.)
    brought = sum((await body.fetch(store, {fuel: most - had})).values()) if had < most else 0
    try:
        b = await read(body, at, fuel)
        body.got(found=b)
        if dangerous(b):
            if b["fuel"]:
                await body.order("tend", at=at, take=[{"slot": FIRE, "count": b["fuel"]}])
                brought += b["fuel"]
            # (A full bucket left in its window would be poured in as soon as there is room for the empty one.)
            for h in (await body.order("tend", at=at)).get("holds") or ():
                if h["slot"] == IN:
                    await body.order("tend", at=at, take=[{"slot": IN, "count": h["count"]}])
                    await body.attempt("stow", what=[f"{h['id']}@{h.get('meta', 0)}"], near=list(store), radius=16)
            raise Failed(f"the boiler is {b['heat']} degrees hot and dry: its fuel is out, and it gets water only once it is cool. NOBODY POUR ANY IN, IT WOULD EXPLODE", "other")
        if b["water"] < LOW:
            body.say("watering the boiler")
            await water(body, at, store, 16000 - b["water"], fuel)
            b = await read(body, at, fuel)
        if b["water"] < 1000:
            raise Failed("the boiler has no water, and so gets no fire", "other")
        body.say("stoking the boiler")
        put, rests = 0, False
        if lasts(b) < 60 * minutes - PIECE * UNIT:      # (Not a piece at each visit.)
            rests = await sated(body, machines)
            if not rests:
                put = min(most, await body.count(fuel), -(-int(60 * minutes - lasts(b)) // int(PIECE * UNIT)))
                if put < 1:
                    raise Failed(f"no {fuel} for the boiler: it steams for {lasts(b) / 60:.0f} minutes more", "missing", {fuel: 1})
                a = await body.order("tend", at=at, put=[{"what": fuel, "count": put, "slot": FIRE}])
                if a.get("short"):
                    raise Failed("; ".join(a["short"]), "full")
                b = await read(body, at, fuel)
    finally:
        if brought and await body.count(fuel):
            await body.attempt("stow", what=[fuel], near=list(store), radius=16)
    return {**b, "put": put, "steams_for": round(lasts(b)), **({"rests": True} if rests else {}),
            **({"again_in": REST} if rests and b["heat"] < COOL and not b["burning"] and not b["fuel"] and b["water"] > LOW else {})}
