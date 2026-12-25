"""More room in the store: chests made of what it holds, or else of what is got for them, and put up beside it, at a crafting
table that stays there. It needs no free slot to begin with, as what is made stays in the hands till it stands."""
from gtnh import Failed, bench
from gtnh.ground import Ground

CHEST = "minecraft:chest"
FLINT = {"minecraft:flint": "minecraft:gravel"}


async def run(body, store, count=1, radius=5):
    x0, y0, z0 = (int(v) for v in store)
    ground = Ground(body, store)
    if await body.count(CHEST) < count:
        await bench.stand(body, store, FLINT)
    await body.do("ensure", items={CHEST: count}, store=store, sources=FLINT)
    await body.come_to(store)
    cells = sorted(((x0 + a, y0 + h, z0 + b) for a in range(-radius, radius + 1) for b in range(-radius, radius + 1) for h in (0, -1, 1)),
                   key=lambda c: (abs(c[0] - x0) + abs(c[2] - z0) + 3 * abs(c[1] - y0), c))
    stand, why = [], "no free place seen"
    for c in cells:
        if len(stand) == count:
            break
        if c == (x0, y0, z0) or not await ground.fits(*c):
            continue
        body.say(f"putting a chest at {c[0]} {c[1]} {c[2]}")
        a = await body.attempt("place", at=list(c), what=CHEST)
        if a.get("ok") is False:
            why = a["error"]
            continue
        ground.forget()
        stand.append(list(c))
        # (Looked into: the room in a chest that nobody has opened is not counted.)
        await body.fetch(c, {CHEST: 1}, radius=1)
        await body.stow(store, [CHEST]) if len(stand) == count and await body.count(CHEST) else None
        body.got(at=stand)
    if len(stand) < count:
        raise Failed(f"{len(stand)} of {count} chests stand within {radius} blocks of {x0} {y0} {z0}: {why}", "unreachable")
    return {"at": stand}
