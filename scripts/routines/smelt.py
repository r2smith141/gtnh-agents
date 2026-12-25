"""Smelt things in the furnaces about a place. With 'leave' the body lights them and is done: 'collect' brings it out."""
import math
import time

from gtnh import Failed

# How many things one of each burns for.
FUELS = [("minecraft:coal", 8), ("ore:logWood", 1.5), ("ore:plankWood", 1.5)]


SLOWEST = 180   # seconds: so long the last furnace may take for its sixteen, and some over


def enough(count, each, furnaces):
    """The pieces of fuel that do however many of the furnaces are free: each burns whole pieces, so 8 bricks take 6 logs, not 5 and
    a third, and 152 in nineteen furnaces 114, not 102. (The mod puts up to 16 into one, else 8 or more into each.)"""
    def of(n):
        share = count if count <= 16 else min(64, max(8, -(-count // n)))
        return count // share * math.ceil(share / each) + math.ceil(count % share / each)
    return max(of(n) for n in range(1, max(1, furnaces) + 1))


async def run(body, what, count, store=None, furnaces=None, fuel=None, leave=False):
    place = furnaces or store
    if store:
        await body.come_to(store)
        have = await body.count(what)
        if have < count:
            await body.fetch(store, {what: count - have})
    have = await body.count(what)
    if have < count:
        raise Failed(f"{have} of {count} {what} at hand", "missing", {what: count - have})
    there = len((await body.attempt("find", what="minecraft:furnace|minecraft:lit_furnace", radius=32, limit=64)).get("nearest") or ()) or -(-count // 8)
    ways = [(fuel, dict(FUELS).get(fuel, 1.5))] if fuel else FUELS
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
    with body.waiting("the furnaces"):
        a = await body.order("smelt", what=what, count=count, fuel=kind, near=place, stay=not leave)
    if store and (over := {k: n for k in lent if (n := min(lent[k], await body.count(k))) > 0 and k != what}):
        # (With fewer furnaces free it took less than was fetched for it. Full chests are no reason to fail: it is lit.)
        try:
            await body.stow(store, over)
        except Failed as f:
            if f.kind in ("died", "busy"):
                raise
    if a.get("loaded", 0) < count:
        body.got(loaded=a.get("loaded", 0))
        raise Failed("; ".join(a.get("notes", [])) or "not all of it went in: the furnaces free for it are full")
    if leave:
        # (Shared out evenly, ten seconds each; a little over.)
        return {"loaded": a["loaded"], "ready_in": round(-(-a["loaded"] // max(1, a["furnaces"])) * 10 + 5), "furnaces": a["furnaces"]}
    took = dict(a["took"])
    made, news, empty = sum(took.values()), time.monotonic(), False
    while made < count and time.monotonic() - news < SLOWEST:
        # (All of it went in and the order is over before it came out: it ends at once where a dozen or more lie in the last furnace,
        # others stand empty and fuel is left over; and calls a furnace short of fuel whose coal caught fire as it was put in.)
        # (What another left there comes out too, as by 'collect': so it is over when there is enough of one kind.)
        await body.sleep(5, "the furnaces")
        b = await body.attempt("smelt", near=place)
        if b.get("ok") is False:
            break
        if b.get("took"):
            news = time.monotonic()
            for k, n in b["took"].items():
                took[k] = took.get(k, 0) + n
            made = max(took.values())
            body.got(made=made, gained=took)
        elif not b.get("burning"):
            empty = True
            break
    body.got(made=made, gained=took)
    if store and took:
        await body.stow(store, took)
    if made < count and empty and store and not a.get("notes"):
        # (All of it went in and nothing is left in there: somebody who smelts the same took it out with his, for the store.)
        return {"made": made, "others": count - made}
    if made < count:
        raise Failed("; ".join(a.get("notes", [])) or f"{made} of {count} came out", "missing")
    return {"made": made}
