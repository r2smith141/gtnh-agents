"""Dig stone with a Tinkers' pickaxe till it is good enough: it gets better with use. The pickaxe stays with who dug with it.
'level': the harvest level wanted; 'most': so many blocks at most, if it takes longer than thought; 'bring': so much of the
stone goes into the store, which has little room so early. The rest is left at the dig, but for less than a stack."""
from gtnh import Failed

LONG = True  # (Fed first, and with food along.)
PICK, FLINT, COBBLE = "TConstruct:pickaxe", "minecraft:flint", "minecraft:cobblestone"


async def run(body, store, level=1, what="minecraft:stone", most=1000, radius=64, bring=96):
    async def reached():
        return max((int((i.get("tool") or {}).get("HarvestLevel") or 0) for i in (await body.state())["inventory"] if i["id"] == PICK), default=-1)

    dug, mended, brought = 0, 0, 0
    if (now := await reached()) < 0:
        body.say("fetching a pickaxe")
        await body.come_to(store)
        await body.fetch(store, {PICK: 1})
        if (now := await reached()) < 0:
            raise Failed(f"no {PICK} in the store", "missing", {PICK: 1})
    while now < level:
        if dug >= most:
            raise Failed(f"{dug} blocks dug, and the pickaxe is still of level {now}")
        body.say(f"digging for a pickaxe of level {level}: {dug} blocks, level {now}")
        a = await body.attempt("gather", what=what, count=min(48, most - dug), near=store, radius=radius)
        dug += a.get("got", 0)
        body.got(dug=dug, level=now)
        if a.get("gained") and brought < bring:
            brought += sum((await body.stow(store, a["gained"])).values())
        now = await reached()
        if a.get("ok") or now >= level or a.get("kind") == "time" and a.get("got"):
            continue
        if a["kind"] != "tool" or mended > 9:
            raise Failed(a["error"], a["kind"], answer=a)
        # Worn: mended with flint at the Tool Station it came from, it keeps what it has learnt.
        mended += 1
        await body.come_to(store)
        await body.fetch(store, {FLINT: 4 - await body.count(FLINT)})
        await body.order("mend", what=PICK, with_=FLINT, near=store)
    while brought >= bring and await body.count(COBBLE) >= 64:
        await body.equip(COBBLE)
        if (await body.attempt("drop", stack=True)).get("ok") is False:
            break
    return {"dug": dug, "level": now}
