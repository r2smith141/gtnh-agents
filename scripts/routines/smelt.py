"""Smelt things in the furnaces about a place. With 'leave' the body lights them and is done: 'collect' brings it out.
'without': [[x, y, z], ...], furnaces to leave out. One that was found not to burn, with things and fuel in it, is left out by itself
for ten minutes, or till it is seen alight, and named in the answer ('left_out')."""
import asyncio
import math
import re
import time

from gtnh import Failed

# How many things one of each burns for.
FUELS = [("minecraft:coal", 8), ("ore:logWood", 1.5), ("ore:plankWood", 1.5)]


SLOWEST = 180   # seconds: so long the last furnace may take for its sixteen, and some over
COLD = 15       # seconds: so long it may wait with no furnace alight anywhere in sight
DEAD = 600      # seconds: so long a furnace that did not burn is kept away from, if nobody sees it alight before
LOOK = 1
FURNACE, LIT = "minecraft:furnace", "minecraft:lit_furnace"


def enough(count, each, furnaces):
    """The pieces of fuel that do however many of the furnaces are free: each burns whole pieces, so 8 bricks take 6 logs, not 5 and
    a third, and 152 in nineteen furnaces 114, not 102. (The mod puts up to 16 into one, else 8 or more into each.)"""
    def of(n):
        share = count if count <= 16 else min(64, max(8, -(-count // n)))
        return count // share * math.ceil(share / each) + math.ceil(count % share / each)
    return max(of(n) for n in range(1, max(1, furnaces) + 1))


def apart(a, b):
    """How far two places are from each other as the mod's search has it: the longer way of the two."""
    return max(abs(a[0] - b[0]), abs(a[2] - b[2]))


async def alight(body):
    return bool((await body.attempt("find", what=LIT, radius=24, limit=1)).get("nearest"))


async def stayed(body, **q):
    """The mod's `smelt` that waits by the furnaces, and its answer; ended when for long nothing has come of it, or none burns. By
    itself it waits twelve minutes for a furnace that has things and fuel in it and does not burn, as one in the game did."""
    before = (await body.pulse())["carries"]
    order = asyncio.ensure_future(body.attempt("smelt", stay=True, **q))
    was, last, warm = None, time.monotonic(), time.monotonic()
    try:
        while not (await asyncio.wait({order}, timeout=LOOK))[0]:
            try:
                p, now = await body.pulse(), time.monotonic()
            except KeyError:
                continue    # (Out of the world just now: the order's own answer says why.)
            doing = p.get("doing") or ""
            if (mark := (doing, p["carries"], [round(v) for v in p["pos"]])) != was:
                was, last, warm = mark, now, now
            elif not doing.startswith("waiting on ") or await alight(body):
                warm = now
            if now - last < SLOWEST and now - warm < COLD:
                continue
            await body.attempt("stop")
            a = await order
            if "loaded" in a:
                break       # (It was over just then.)
            into = re.search(r"\((\d+) of \d+ in\)", doing)
            carries = (await body.pulse())["carries"]
            return {"loaded": int(into.group(1)) if into else 0, "notes": [f"it was {doing or 'at nothing'} for {round(now - last)} s, and nothing came"],
                    "took": {k: n - before.get(k, 0) for k, n in carries.items() if n > before.get(k, 0)}}
        a = await order
    finally:
        order.cancel()
    if a.get("ok") is False and "loaded" not in a:
        raise Failed(a["error"], a["kind"], answer=a)
    return a


async def unblock(body, f, what, store):
    """Wood lying on top in the furnace meant, with no fire and no fuel under it: it never burns so, and nothing else goes in. (One log
    lay like that in the game.) It is put into the store; wood with fuel under it, or a fire, is somebody's charcoal."""
    holds = {h.get("slot"): h for h in (await body.attempt("tend", at=list(f))).get("holds") or ()}
    top = holds.get(0)
    if not top or 1 in holds or not re.search(r":(log|planks|wood)", top["id"], re.I):
        return
    if {top["id"], f"{top['id']}@{top.get('meta', 0)}"} & {k.strip() for k in what.split("|")} or "ore:" in what:
        return
    # (Looked at twice: somebody may just be putting his wood in, and the fuel comes after it.)
    for again in (True, False):
        b = await body.block(list(f), machine=True)
        if b.get("id") != FURNACE or (b.get("keeps") or {}).get("BurnTime") != 0:
            return
        if again:
            await body.sleep(3, "whoever is at the furnace")
            holds = {h.get("slot"): h for h in (await body.attempt("tend", at=list(f))).get("holds") or ()}
            if 1 in holds or holds.get(0) != top:
                return
    a = await body.attempt("tend", at=list(f), take=[{"what": f"{top['id']}@{top.get('meta', 0)}", "count": top.get("count", 1), "slot": 0}])
    if a.get("took"):
        body.got(cleared={**a["took"], "at": list(f)})
        try:
            await body.stow(store, list(a["took"]))
        except Failed as f:     # (Full chests are no reason not to smelt.)
            if f.kind in ("died", "busy"):
                raise


async def look_in(body, what, short, there, dead):
    """What did not come is looked for in the furnaces, and taken out of those that do not burn: (how much of it was still raw, what is
    to be told, whether some of it burns yet)."""
    raw, told, burns, names = 0, [], False, {k.strip() for k in what.split("|")}
    lit = {tuple(h["at"]) for h in (await body.attempt("find", what=LIT, radius=32, limit=64)).get("nearest") or ()}
    for f in sorted(there, key=lambda f: f in lit):
        if raw >= short:
            break
        holds = {h.get("slot"): h for h in (await body.attempt("tend", at=list(f))).get("holds") or ()}
        if 0 not in holds or not names & {holds[0]["id"], f"{holds[0]['id']}@{holds[0].get('meta', 0)}"}:
            continue
        # (Asked three times, standing by it, and the last time right before it is taken out: between two pieces of fuel it may be out for a
        # moment, and another may just be putting his things in.)
        for again in range(3):
            if again:
                await body.sleep(2, "the furnace to light")
            b = await body.block(list(f), machine=True)
            if not (out := b.get("id") == FURNACE and (b.get("keeps") or {}).get("BurnTime") == 0):
                break
        if not out:
            burns = True
            continue
        # (No more than is his: the rest is another's, who waits for it. One of a kind is as good as another.)
        most = min(short - raw, holds[0].get("count", 1))
        a = await body.attempt("tend", at=list(f), take=[{"what": f"{holds[0]['id']}@{holds[0].get('meta', 0)}", "count": most, "slot": 0}])
        n = sum((a.get("took") or {}).values())
        raw += n
        if n and any(h.get("slot") == 1 for h in a.get("holds") or ()):
            dead[" ".join(map(str, f))] = time.time()
            told.append(f"the furnace at {f[0]} {f[1]} {f[2]} does not burn, though it has fuel: {n} taken out of it again, and it is left out from now on")
        elif n:
            told.append(f"the furnace at {f[0]} {f[1]} {f[2]} was out of fuel: {n} taken out of it again")
    return raw, told, burns


async def run(body, what, count, store=None, furnaces=None, fuel=None, leave=False, without=()):
    place = furnaces or store
    if store:
        await body.come_to(store)
        have = await body.count(what)
        if have < count:
            await body.fetch(store, {what: count - have})
    have = await body.count(what)
    if have < count:
        raise Failed(f"{have} of {count} {what} at hand", "missing", {what: count - have})
    seen = (await body.attempt("find", what=f"{FURNACE}|{LIT}", radius=32, limit=64)).get("nearest") or ()
    there, all_ = len(seen) or -(-count // 8), [tuple(h["at"]) for h in seen]
    dead = body.memory("dead furnaces")     # {"x y z": when it was found not to burn}
    for h in seen:
        if (k := " ".join(map(str, h["at"]))) in dead and (h.get("id") == LIT or time.time() - dead[k] > DEAD):
            del dead[k]
    bad, about = [f for f in all_ if " ".join(map(str, f)) in dead or list(f) in [list(w) for w in without]], {}
    if bad:
        body.got(left_out=[list(f) for f in bad])
    if bad and place:
        # (The mod takes any furnace within so many blocks of where he stands. So he stands where that leaves the dead one out.)
        reach = lambda f: min(16, min(apart(f, d) for d in bad) - 3)
        many = lambda f: sum(apart(f, o) <= reach(f) - 2 for o in all_ if o not in bad)
        best = max((f for f in all_ if f not in bad), key=lambda f: (many(f), -apart(f, place)), default=None)
        if best and many(best):
            place, about = list(best), {"radius": reach(best)}
        elif len(bad) == len(all_):
            raise Failed(f"none of the {len(bad)} furnaces about is of use: they do not burn, or are to be left out", "missing")
    ways = [(fuel, dict(FUELS).get(fuel, 1.5))] if fuel else FUELS
    if store and furnaces and not about and any(tuple(furnaces) == tuple(h["at"]) and h.get("id") == FURNACE for h in seen):
        await unblock(body, furnaces, what, store)
    lent, scant = {}, None
    for kind, each in ways:
        need = enough(count, each, there)
        if not fuel and kind != "minecraft:coal" and await body.count(f"{what}|{kind}") < await body.count(what) + await body.count(kind):
            continue  # (What is to be smelted is not burnt.)
        own = have = await body.count(kind)
        if have < need and store:
            await body.fetch(store, {kind: need - have})
            have = await body.count(kind)
            lent[kind] = have - own
        if have >= need:
            break
        if not scant and have * each >= count:
            scant = kind
    else:
        kind = scant    # (Enough for fewer furnaces than are free: the mod puts in no more than there is fire for.)
    if not kind:
        raise Failed("no fuel at hand", "missing", {fuel or "minecraft:coal": need})
    body.say(f"smelting {count} {what} with {kind}")
    if about:
        await body.goto(place, range=2)
    with body.waiting("the furnaces"):
        a = await (body.order("smelt", what=what, count=count, fuel=kind, near=place, stay=False, **about) if leave else stayed(body, what=what, count=count, fuel=kind, near=place, **about))
    if store and (over := {k: n for k in lent if (n := min(lent[k], await body.count(k))) > 0 and k != what}):
        # (With fewer furnaces free it took less than was fetched for it. Full chests are no reason to fail: it is lit.)
        try:
            await body.stow(store, over)
        except Failed as f:
            if f.kind in ("died", "busy"):
                raise
    if (into := a.get("loaded", 0)) < count:
        body.got(loaded=into)
    if into < count and (leave or not into):
        raise Failed("; ".join(a.get("notes", [])) or "not all of it went in: the furnaces free for it are full")
    if leave:
        # (Shared out evenly, ten seconds each; a little over.)
        return {"loaded": a["loaded"], "ready_in": round(-(-a["loaded"] // max(1, a["furnaces"])) * 10 + 5), "furnaces": a["furnaces"]}
    took = dict(a["took"])
    made, news = sum(took.values()), time.monotonic()
    warm, raw, told, burns, lost = news, 0, [], None, False
    # (Over without a word, with nothing of it left in its furnaces: what is short another has taken out, who smelts the same or
    # empties all of them. Eight of ten copper ingots went so, and he looked for them for three minutes and called it a failure.)
    gone = made < into and a.get("ok") is True and not a.get("notes")
    while made < into and not gone and time.monotonic() - news < SLOWEST:
        # (All of it went in and the order is over before it came out: it ends at once where a dozen or more lie in the last furnace,
        # others stand empty and fuel is left over; and calls a furnace short of fuel whose coal caught fire as it was put in.)
        # (What another left there comes out too, as by 'collect': so it is over when there is enough of one kind.)
        await body.sleep(5, "the furnaces")
        b = await body.attempt("smelt", near=place)
        if b.get("ok") is False:
            lost = True     # (He does not get to them: what lies there is not known, and nobody is said to have taken it.)
            break
        if b.get("took"):
            news = time.monotonic()
            for k, n in b["took"].items():
                took[k] = took.get(k, 0) + n
            made = max(took.values())
            body.got(made=made, gained=took)
        elif not b.get("burning"):
            break
        elif await alight(body):
            warm = time.monotonic()
        elif time.monotonic() - warm >= COLD:
            raw, told, burns = await look_in(body, what, into - made, all_, dead)
            if raw or not burns:
                break
            warm = time.monotonic()
    if made < into and not raw and not gone and burns is not False:
        raw, told, burns = await look_in(body, what, into - made, all_, dead)
    gone = made < into and not raw and not burns and not lost
    if store and (raw or into < count):
        await body.stow(store, [what])
    body.got(made=made, gained=took)
    if store and took:
        await body.stow(store, took)
    if gone and into == count:
        return {"made": made, "others_took": count - made}
    if made < count:
        raise Failed("; ".join([f"{made} of {count} came out", *told, *a.get("notes", [])]) if told else "; ".join(a.get("notes", [])) or f"{made} of {count} came out", "missing")
    return {"made": made}
