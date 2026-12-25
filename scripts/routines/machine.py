"""Give a machine its things and bring out what it makes. With 'leave' it is only loaded: 'collect' brings it out.
Things put in and still there are not taken for its work. The machine's power is somebody else's care, but a steam machine
is loaded only once it holds 'steam' litres, enough for its whole work with what comes meanwhile: one that runs dry
forgets what it has done and begins again, and with too few boilers it never ends.
A cauldron has no window: what is to be washed is clicked on it, and it is filled from a bucket when it is empty."""
from gtnh import Failed

PATIENCE = 300  # seconds that steam is waited for
WATER = "minecraft:water"
FULL = {"IguanaTweaksTConstruct:clayBucketWater@0": "IguanaTweaksTConstruct:clayBucketFired@0", "minecraft:water_bucket@0": "minecraft:bucket@0"}


async def fill(body, at, store, lent):
    """A bucket of water into the cauldron: a full one that is there, or an empty one filled at the nearest water. The bucket is noted in
    'lent' if it is the store's."""
    kinds = [*FULL, *FULL.values()]
    carried, stored = (await body.stock(store, *kinds))[:2] if store else (await body.counts(kinds), {})
    kind = next((k for k in kinds if carried[k]), None)
    if not kind:
        kind = next((k for k in kinds if stored.get(k)), None)
        if not kind or not await body.fetch(store, {kind: 1}):
            raise Failed("the cauldron is empty, and there is no bucket", "missing", {"minecraft:bucket@0": 1})
        lent.update({kind, FULL.get(kind, kind)})
    if kind not in FULL:
        full = next(f for f, e in FULL.items() if e == kind)
        await body.order("use", on=WATER, with_=kind, times=1)
        if store and FULL[full] in lent:
            lent.add(full)
        kind = full
    await body.reach(at)
    if (await body.block(at)).get("meta", 0) < 3:       # (Another may have filled it meanwhile.)
        await body.order("use", at=at, side=1, with_=kind)


async def wash(body, at, put, store, before):
    """Dust or crushed ore made clean: one click washes the whole stack in the hand, for one of the three levels of water."""
    lent, made = set(), {}
    try:
        async with body.turn("cauldron %s %s %s" % tuple(at)):
            for p in put:
                dry = 0
                while await body.count(p["what"]):
                    await body.reach(at)
                    if (await body.block(at)).get("meta", 0) < 1:
                        await fill(body, at, store, lent)
                    a = await body.attempt("use", at=at, side=1, with_=p["what"])
                    for k, n in (a.get("gained") or {}).items():
                        made[k] = made.get(k, 0) + n
                    body.got(made=made)
                    dry = 0 if a.get("gained") else dry + 1
                    if dry > 1:
                        raise Failed(a.get("error") or f"the cauldron washes no {p['what']}", a.get("kind") or "other")
    finally:
        if store and (back := [*made, *before, *lent]):
            await body.attempt("stow", what=back, near=list(store), radius=16)
    return {}


def moves(kinds):
    return [{"what": k["what"], "count": k.get("count", 1), **({"slot": k["slot"]} if "slot" in k else {})} for k in kinds]


async def one_sort(body, store, put):
    """`put` with one sort for each thing that may be of several: oak and birch are both logs, but do not lie in one slot. The sort of
    which there is the most; none if no one sort will do."""
    out = []
    for p in put:
        if p["what"].startswith(("ore:", "any:")) or "|" in p["what"]:
            sorts = [i["kind"] for k in p["what"].split("|") for i in (await body.order("items", what=k, limit=2000)).get("items", []) if "kind" in i]
            if sorts:
                carried, stored, _ = await body.stock(store, *sorts)
                best = max(sorts, key=lambda k: carried[k] + stored[k])
                if (there := carried[best] + stored[best]) < p.get("count", 1):
                    raise Failed(f"no one sort of {p['what']} for all of it, and they do not go into one slot: the most is {there} {best}", "missing", {p["what"]: p.get("count", 1) - there})
                p = {**p, "what": best}
        out.append(p)
    return out


async def gathered(body, at, machine, steam):
    """Wait till a machine has its steam. (A mod from before 2026-12-25 does not tell how much there is.)"""
    waited, last = 0, None
    while steam:
        gt = (await body.block(at, machine=True)).get("gregtech", {})
        if "getStoredSteam" not in gt:
            return
        # (GregTech's count is of two litres each. The last little is not waited for: a full tank is never quite full.)
        has, room = 2 * gt["getStoredSteam"], 2 * gt.get("getSteamCapacity", 16000)
        if has >= min(steam, 0.95 * room):
            return
        if waited >= PATIENCE or waited >= 60 and has <= last:
            raise Failed(f"only {has} of {steam} L of steam in the {machine or 'machine'}, " + ("and no more comes: are its boilers lit, watered and joined to it?" if has <= last else "too few boilers for it"), "time")
        if waited % 30 == 0:
            last = has
        await body.sleep(5, f"steam for the {machine or 'machine'}")
        waited += 5


async def run(body, at, put=(), machine=None, take=None, store=None, leave=False, wait=600, steam=0):
    need = {}
    if store and put:
        await body.come_to(store)
        put = await one_sort(body, store, put)
    for p in put:
        need[p["what"]] = need.get(p["what"], 0) + p.get("count", 1)
    before = {}
    if store and need:
        carried, _, _ = await body.stock(store, *need)
        before = await body.fetch(store, {k: n - carried[k] for k, n in need.items()})
    if need:
        have = await body.counts(need)
        lack = {k: n - have[k] for k, n in need.items() if have[k] < n}
        if lack:
            if store:
                await body.stow(store, before)
            raise Failed("not at hand: " + ", ".join(lack), "missing", lack)
    if machine == "cauldron" or (await body.block(at)).get("id") == "minecraft:cauldron":
        body.say("washing")
        return await wash(body, at, put, store, before)
    body.say(f"loading the {machine or 'machine'}")
    stood = {}  # (what was in it before is not ours to take back)
    lay = {}  # (slot: what lay there: its battery, its circuit)
    for h in (await body.order("tend", at=at))["holds"]:
        k = f"{h['id']}@{h['meta']}"
        stood[k] = stood.get(k, 0) + h["count"]
        lay[h["slot"]] = (k, h["count"])
    # (Some of the same lies in it still, of a load before: it counts, and only what a stack leaves room for goes in.)
    over = {}
    for i, p in enumerate(put):
        there = sum(n for k, n in lay.values() if k == p["what"] and "slot" not in p)
        if 0 < 64 - there < p.get("count", 1):
            over[p["what"]] = p["count"] - (64 - there)
            put = [*put[:i], {**p, "count": 64 - there}, *put[i + 1:]]
    try:
        # (Only now, as he stands at it: what a machine holds is told to nobody who does not see it.)
        await gathered(body, at, machine, steam)
    except Failed:
        if store and before:
            await body.come_to(store)
            await body.stow(store, before)
        raise
    try:
        a = await body.order("tend", at=at, put=moves(put))
        if a.get("short"):
            raise Failed("; ".join(a["short"]), "full")
    except Failed:
        # Half loaded is of no use to anybody: what did go in comes out again.
        for h in (await body.order("tend", at=at))["holds"]:
            k = f"{h['id']}@{h['meta']}"
            more = h["count"] - stood.get(k, 0)
            stood[k] = max(0, -more)
            if more > 0:
                back = (await body.attempt("tend", at=at, take=[{"slot": h["slot"], "count": more}])) or {}
                for w, n in (back.get("took") or {}).items():
                    before[w] = before.get(w, 0) + n
        if store and before:
            await body.stow(store, before)
        raise
    ours = {k for k in a["put"]}
    if store and over:
        await body.stow(store, over)
    gt = (await body.block(at, machine=True)).get("gregtech", {})
    left = max(0, gt.get("mMaxProgresstime", 0) - gt.get("mProgresstime", 0)) / 20
    if leave:
        return {"ready_in": round(left + 1), "running": bool(gt.get("isActive"))}
    waited = 0
    while True:
        gt = (await body.block(at, machine=True)).get("gregtech", {})
        if not gt.get("isActive") and waited >= 3:
            break
        if waited >= wait:
            raise Failed(f"the machine was not done in {wait} s", "time")
        await body.sleep(1, f"the {machine or 'machine'}")
        waited += 1
    holds = (await body.order("tend", at=at))["holds"]
    if take:
        out = moves(take)
    else:
        out = [{"slot": h["slot"], "count": h["count"]} for h in holds
               if f"{h['id']}@{h['meta']}" not in ours and lay.get(h["slot"]) != (f"{h['id']}@{h['meta']}", h["count"])]
    if not out:
        raise Failed("it made nothing (no power, or not a recipe of its)", "other")
    made = (await body.order("tend", at=at, take=out))["took"]
    body.got(made=made)
    if store:
        await body.stow(store, made)
    return {}
