"""One casting out of a Tinkers' smeltery: metal melted, poured onto a table or into a basin, the thing brought to the store.
'at' is the table or basin: a faucet hangs over it, on a drain of a smeltery that stands, with fuel in its tank. 'count' is
how many of 'metal' are melted for it, 'mb' how much it takes. Metal left over in the smeltery is used before more is melted.
As many pieces lie in it at a time as it has places. It is not begun with too little lava for all of it, and is waited for as long as
the fire burns. With the lava out, the pieces stay in: there they keep their heat, and the next to come goes on with them."""
import math
import re
import time

from gtnh import Failed

HAND = "hand"
PLACE = 1440                # mB of metal a smeltery holds for each place in it (Tinkers' own number; its window has as many slots)
LAVA, SIP = 15 / 4, 15      # mB of lava a second, however much lies in it, as long as anything does; it is drunk so much at a time
LAVA_HEAT, ROUND = 1300, 7   # (seconds of fire that go by while the places are filled anew, one after another)
LONG = 150                  # seconds a piece is taken to need where the book tells no heat
COLD, LOOK = 10, 2          # seconds without fire till it is said to be out; how often that is looked at
SIDES = ((0, -1), (0, 1), (-1, 0), (1, 0))


async def run(body, what, metal, count, mb, at, into="casting table", cast=None, store=None, smeltery=None):
    faucet = [at[0], at[1] + 1, at[2]]
    back = {}

    def keep(got):
        for k, n in got.items():
            back[k] = back.get(k, 0) + n

    async def shown(place):
        """What the block there shows. From where the table can be touched it may be hidden: then he goes to it."""
        a = await body.block(place, machine=True)
        for left in (3, 2, 1, 0):
            if a.get("inSight") is not False:
                break
            await body.reach(place)
            a = await body.block(place, machine=True)
            if a.get("inSight") is False:
                if not left:
                    raise Failed(f"the block at {place} is not in sight, not even from beside it", "unreachable")
                await body.sleep(1, "a clear view")     # (Somebody walks between.)
        return a

    async def tanks(place):
        a = await shown(place)
        return [t for t in a.get("tanks", []) if t["fluid"] and t["amount"] > 0]

    async def drain():
        for x, z in SIDES:
            place = [faucet[0] + x, faucet[1], faucet[2] + z]
            if (await body.block(place)).get("tile", "").endswith("SmelteryDrainLogic"):
                a = await shown(place)
                if not a.get("tanks"):
                    raise Failed(f"the drain at {place} is of no smeltery that stands whole", "other")
                return place
        raise Failed(f"no drain of a smeltery by the faucet at {faucet}", "missing")

    async def emptied():
        """What lies on the table taken off it; it may be the made thing and then the cast."""
        got = {}
        for _ in range(2):
            a = await body.use(at, with_=HAND)
            if a["lost"]:
                # (Nothing lay there, and no place at the belt was free: what was in hand, maybe the thing just made, went in. Taken back.)
                a = await body.use(at, with_=HAND)
                if not a["gained"]:
                    raise Failed(f"something out of the hand lies on the {into} at {at} and does not come off", "other")
                break
            if not a["gained"]:
                break
            for k, n in a["gained"].items():
                got[k] = got.get(k, 0) + n
        keep(got)
        return got

    async def fire():
        """What the smeltery's controller tells: how much is molten, how much it holds, whether it burns."""
        a = await shown(smeltery)
        k = a.get("keeps") or {}
        if not k.get("ValidStructure"):
            raise Failed(f"the smeltery at {smeltery} does not stand whole, or is not in sight", "other")
        return k

    async def lava():
        """The lava in the tanks by the smeltery, in mB, and whether another fuel is there, of which it is not known how long it lasts."""
        n, other = 0, False
        for h in await body.find("TConstruct:LavaTank|TConstruct:LavaTankNether", radius=16, limit=16):
            if max(abs(a - b) for a, b in zip(h["at"], smeltery)) > 8:
                continue
            a = await body.block(h["at"], machine=True)
            if a.get("inSight") is False:
                if (await body.attempt("goto", block=h["at"])).get("ok") is False:
                    continue
                a = await body.block(h["at"], machine=True)
            for f in a.get("tanks") or ():
                if f["amount"] > 0:
                    n, other = n + f["amount"] * (f["fluid"] == "lava"), other or f["fluid"] != "lava"
        return n, other

    async def inside():
        return {h["slot"]: f"{h['id']}@{h.get('meta', 0)}" for h in (await body.order("tend", at=smeltery)).get("holds") or ()}

    async def out(slots):
        """Taken out again: whatever can melt keeps the fire burning as long as it lies there."""
        if slots:
            keep((await body.attempt("tend", at=smeltery, take=list(slots))).get("took") or {})

    async def melt(source, need, have):
        """So many pieces melted, as many at a time as there are places."""
        await body.reach(smeltery)
        k = await fire()
        begun, target = k["CurrentLiquid"], k["CurrentLiquid"] + need * each
        if target > k["MaxLiquid"]:
            raise Failed(f"{need * each} mB more do not go into the smeltery: {begun} of {k['MaxLiquid']} mB are in it", "other")
        # What lies in it already: what was left for us goes on, anything else comes out.
        note = body.memory("smelteries")
        spot = " ".join(map(str, smeltery))
        left = note.get(spot) or {}
        holds = await inside()
        ours = [s for s, kind in holds.items() if kind in metal.split("|") or left.get("metal") == metal and kind in left.get("kinds", ())]
        await out([s for s in holds if s not in ours[:need]])
        ours = ours[:need]
        heated = left.get("heated", 0) if ours else 0
        steps = math.ceil((heat * 10 - 200) / (LAVA_HEAT // 100)) if heat else 0
        takes = steps * 4 / 20 or LONG      # (seconds; all that lie in it warm at once, one step in four ticks)
        rounds = math.ceil(need / max(1, k["MaxLiquid"] // PLACE))
        lasts = rounds * (takes + ROUND) - heated
        there, other = await lava()
        there += k.get("UseTime", 0) / 20 * LAVA
        if there < (wants := math.ceil(lasts * LAVA / SIP) * SIP) and not other:
            raise Failed(f"{need} {metal} take about {round(lasts)} s to melt and {wants} mB of lava, and there are {int(there)} mB", "missing")
        wanted = {**({metal: n} if (n := need - len(ours)) else {}), **({cast: 1} if cast else {})}
        for fetched in (False, True):
            carried = await body.counts(wanted) if wanted else {}
            lack = {w: n - carried[w] for w, n in wanted.items() if carried[w] < n}
            if lack and store and not fetched:
                await body.come_to(store)
                keep(await body.fetch(store, lack))
        if lack:
            raise Failed("not at hand: " + ", ".join(f"{n} {w}" for w, n in lack.items()), "missing", lack)
        body.say(f"melting {need} {metal}")
        kinds, put, last, filled = set(left.get("kinds", ())) if ours else set(), len(ours), begun, False
        rose = seen = time.monotonic()
        warm, out_since = 0, rose
        while True:
            k = await fire()
            now, molten_ = time.monotonic(), k["CurrentLiquid"]
            if molten_ >= target:
                break
            if k.get("UseTime", 0) > 0:
                warm, out_since = warm + now - seen, now
            seen = now
            if molten_ > last or not filled:
                if molten_ > last:
                    last, rose, warm = molten_, now, 0
                holds, filled = await inside(), True
                free = [s for s in range(k["MaxLiquid"] // PLACE) if s not in holds][:need - put]
                if free:
                    # (One to a place, by its number: sent off by the stack, one goes in and no more.)
                    note[spot] = {"metal": metal, "kinds": sorted(kinds), "heated": 0}
                    a = await body.attempt("tend", at=smeltery, put=[{"what": metal, "count": 1, "slot": s} for s in free])
                    kinds |= set(a.get("put") or ())
                    put += sum((a.get("put") or {}).values())
                    note[spot] = {"metal": metal, "kinds": sorted(kinds), "heated": 0}
                    if not a.get("put") and not holds:
                        raise Failed(f"no {metal} would go into the smeltery: {a.get('error')}", "other")
                    out_since = max(out_since, time.monotonic())
                    continue
            if now - out_since > COLD:
                there, other = await lava()
                await body.reach(smeltery)
                if there < SIP and not other:
                    # (Left in, they keep their heat; and with no lava nothing burns for them.)
                    note[spot] = {"metal": metal, "kinds": sorted(kinds), "heated": round((heated + warm) * 0.9)}
                    raise Failed(f"the lava is out: {molten_ - begun} of {need * each} mB {fluid} molten, and {len(await inside())} {metal} left in the smeltery, where they keep their heat for the next", "missing")
                await out(await inside())
                note.pop(spot, None)
                raise Failed(f"the smeltery does not burn, though there are {there} mB of lava: what was in it is taken out again", "other")
            if warm > 3 * takes + 60:
                await out(await inside())
                note.pop(spot, None)
                raise Failed(f"nothing more melted in {round(now - rose)} s of fire, where {round(takes)} s should do: {molten_ - begun} of {need * each} mB", "time")
            await body.sleep(LOOK, "the smeltery")
        await out(await inside())
        note.pop(spot, None)

    # What it melts to, and how much one gives: as the recipes tell.
    melts = (await body.recipes(of=metal, machine="smeltery", limit=100)).get("machines", [])
    gives = next((o.split(" mB ") for m in melts for o in m["makes"] if " mB " in o), None)
    if not gives:
        raise Failed(f"{metal} melts to nothing in a smeltery", "args")
    each, fluid = int(gives[0]), gives[1]
    # Only what is listed goes in: cobbled deepslate is an `ore:cobblestone` too, and does not melt.
    listed = [k.group(1) for m in melts if f"{each} mB {fluid}" in m["makes"] and len(m.get("takes") or ()) == 1 and (k := re.search(r"\[([^\[\]]+)\]$", m["takes"][0]))]
    metal = "|".join(dict.fromkeys(listed)) or metal
    heat = next((int(h.group(1)) for m in melts if (h := re.search(r"melts at (\d+)", str(m.get("note"))))), 0)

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
        need = max(0, min(count, -(-(mb - have) // each)))
        if need:
            await melt(source, need, have)
        elif cast and store and not await body.count(cast):
            await body.come_to(store)
            keep(await body.fetch(store, {cast: 1}))
        if cast and not await body.count(cast):
            raise Failed(f"not at hand: 1 {cast}", "missing", {cast: 1})
        await body.reach(at)
        if (now := await molten()) < mb:
            raise Failed(f"only {now} of {mb} mB {fluid} is in the smeltery", "missing")

        body.say(f"casting {what}")
        await body.reach(at)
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
