"""One casting out of a Tinkers' smeltery: metal melted, poured onto a table or into a basin, the thing brought to the store.
'at' is the table or basin: a faucet hangs over it, on a drain of a smeltery that stands, with fuel in its tank. 'count' is
how many of 'metal' are melted for it, 'mb' how much it takes. Metal left over in the smeltery is used before more is melted."""
from gtnh import Failed

HAND = "hand"
SIDES = ((0, -1), (0, 1), (-1, 0), (1, 0))


async def run(body, what, metal, count, mb, at, into="casting table", cast=None, store=None, smeltery=None, wait=300):
    faucet = [at[0], at[1] + 1, at[2]]
    back = {}

    def keep(got):
        for k, n in got.items():
            back[k] = back.get(k, 0) + n

    async def tanks(place):
        a = await body.block(place, machine=True)
        if a.get("inSight") is False:
            raise Failed(f"the block at {place} is not in sight from the {into}", "unreachable")
        return [t for t in a.get("tanks", []) if t["fluid"] and t["amount"] > 0]

    async def drain():
        for x, z in SIDES:
            place = [faucet[0] + x, faucet[1], faucet[2] + z]
            a = await body.block(place, machine=True)
            if a.get("tile", "").endswith("SmelteryDrainLogic"):
                if a.get("inSight") is False:
                    raise Failed(f"the drain at {place} is not in sight", "unreachable")
                if not a.get("tanks"):
                    raise Failed(f"the drain at {place} is of no smeltery that stands whole", "other")
                return place
        raise Failed(f"no drain of a smeltery by the faucet at {faucet}", "missing")

    async def emptied():
        """What lies on the table taken off it; it may be the made thing and then the cast."""
        got = {}
        for _ in range(2):
            a = await body.use(at, with_=HAND)
            if not a["gained"]:
                break
            for k, n in a["gained"].items():
                got[k] = got.get(k, 0) + n
        keep(got)
        return got

    # What it melts to, and how much one gives: as the recipes tell.
    melts = (await body.recipes(of=metal, machine="smeltery", limit=4)).get("machines", [])
    gives = next((o.split(" mB ") for m in melts for o in m["makes"] if " mB " in o), None)
    if not gives:
        raise Failed(f"{metal} melts to nothing in a smeltery", "args")
    each, fluid = int(gives[0]), gives[1]

    try:
        await body.reach(at)
        if (await body.block(faucet))["air"]:
            raise Failed(f"no faucet over the {into} at {at}", "missing")
        source = await drain()
        if smeltery is None:
            seen = await body.find("TConstruct:Smeltery@0|TConstruct:SmelteryNether@0", radius=24, limit=1)
            if not seen:
                raise Failed("no smeltery controller has been seen within 24 blocks", "unseen")
            smeltery = seen[0]["at"]

        async def molten():
            """How much of the metal is in the smeltery. It runs out by the lowest: that must be this one, or none."""
            held = await tanks(source)
            if held and held[0]["fluid"] != fluid:
                raise Failed(f"{held[0]['amount']} mB {held[0]['fluid']} lies lowest in the smeltery, and would run out before the {fluid}", "other")
            return held[0]["amount"] if held else 0

        have = await molten()
        need = min(count, max(0, -(-(mb - have) // each)))
        if store:
            wants = {**({metal: need} if need else {}), **({cast: 1} if cast else {})}
            carried = await body.counts(wants) if wants else {}
            lack = {k: n - carried[k] for k, n in wants.items() if carried[k] < n}
            if lack:
                await body.come_to(store)
                keep(await body.fetch(store, lack))
        lack = {}
        for k, n in {metal: need, **({cast: 1} if cast else {})}.items():
            if n and (c := await body.count(k)) < n:
                lack[k] = n - c
        if lack:
            raise Failed("not at hand: " + ", ".join(f"{n} {k}" for k, n in lack.items()), "missing", lack)

        if need:
            body.say(f"melting {need} {metal}")
            a = await body.order("tend", at=smeltery, put=[{"what": metal, "count": need}])
            put = sum(a["put"].values())
            await body.reach(at)
            waited, last, still = 0, have, 0
            while (now := await molten()) < mb:
                if waited >= wait or still >= 90:
                    # What has not melted is taken out again: the next to come does not find a smeltery full of it.
                    left = await body.attempt("tend", at=smeltery, take=[metal])
                    keep(left.get("took", {}))
                    raise Failed(f"{now} of {mb} mB {fluid} after {waited} s ({put} of {need} {metal} went in): too little fuel, or too little room", "time")
                await body.sleep(1, "the smeltery")
                waited, still, last = waited + 1, 0 if now != last else still + 1, now

        body.say(f"casting {what}")
        for _ in range(60):
            if not await tanks(at):
                break
            await body.sleep(1, f"the {into}, still in use")
        else:
            raise Failed(f"metal has stood in the {into} at {at} for a minute", "time")
        if other := await emptied():
            body.got(cleared=other)
        if cast:
            a = await body.use(at, with_=cast)
            if not a["lost"]:
                raise Failed(f"the {cast} would not lie on the {into}", "other")
        await body.reach(faucet)
        await body.use(faucet, with_=HAND)
        waited = 0
        while await tanks(at):
            if waited >= 120:
                raise Failed(f"the {into} is not full, or not cool, after 120 s", "time")
            await body.sleep(0.5, "the casting to cool")
            waited += 0.5
        before = await body.count(what)
        got = await emptied()
        made = await body.count(what) - before
        if made <= 0:
            raise Failed(f"no {what} came of it, but {got or 'nothing'}", "other")
        body.got(made=made)
        return {"made": made}
    finally:
        if store and back and not (body.run and body.run.ending):
            body.say("putting it in the store")
            carried = (await body.pulse())["carries"]
            if put_back := [k for k in back if k in carried]:
                await body.stow(store, put_back)
