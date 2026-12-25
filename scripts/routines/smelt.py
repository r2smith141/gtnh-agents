"""Smelt things in the furnaces about a place. With 'leave' the body lights them and is done: 'collect' brings it out."""
from gtnh import Failed

# How many things one of each burns for.
FUELS = [("minecraft:coal", 8), ("ore:logWood", 1.5), ("ore:plankWood", 1.5)]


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
    ways = [(fuel, dict(FUELS).get(fuel, 1.5))] if fuel else FUELS
    for kind, each in ways:
        need = int(-(-count // each)) + 1
        if not fuel and kind != "minecraft:coal" and await body.count(f"{what}|{kind}") < await body.count(what) + await body.count(kind):
            continue  # (What is to be smelted is not burnt.)
        have = await body.count(kind)
        if have < need and store:
            await body.fetch(store, {kind: need - have})
            have = await body.count(kind)
        if have >= need - 1:
            break
    else:
        raise Failed("no fuel at hand", "missing", {fuel or "minecraft:coal": need})
    body.say(f"smelting {count} {what} with {kind}")
    with body.waiting("the furnaces"):
        a = await body.order("smelt", what=what, count=count, fuel=kind, near=place, stay=not leave)
    if a.get("loaded", 0) < count:
        body.got(loaded=a.get("loaded", 0))
        raise Failed("; ".join(a.get("notes", [])) or "not all of it went in: the furnaces free for it are full")
    if leave:
        # (Shared out evenly, ten seconds each; a little over.)
        return {"loaded": a["loaded"], "ready_in": round(-(-a["loaded"] // max(1, a["furnaces"])) * 10 + 5), "furnaces": a["furnaces"]}
    made = sum(a["took"].values())
    body.got(made=made, gained=a["took"])
    if store:
        await body.stow(store, a["took"])
    if made < count and store and not a.get("notes"):
        # (All of it went in and nothing is left in there: somebody who smelts the same took it out with his, for the store.)
        return {"made": made, "others": count - made}
    if made < count:
        raise Failed("; ".join(a.get("notes", [])) or f"{made} of {count} came out", "missing")
    return {"made": made}
