"""More room in the store: chests made of what it holds, or else of what is got for them, and put up beside it. It needs no
free slot to begin with, as what is made stays in the hands till it stands."""
from gtnh import Failed

CHEST = "minecraft:chest"
SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))


async def run(body, store, count=1, radius=5):
    x0, y0, z0 = (int(v) for v in store)
    seen = {}

    async def block(x, y, z):
        if (x, y, z) not in seen:
            seen[x, y, z] = await body.block([x, y, z])
        return seen[x, y, z]

    async def fits(x, y, z):
        """Air on a firm block, with air above for the lid, and in nobody's way."""
        if not (await block(x, y, z)).get("air") or not (await block(x, y + 1, z)).get("air"):
            return False
        under = await block(x, y - 1, z)
        if under.get("air") or not under.get("seen", True) or any(w in under.get("id", "") for w in ("water", "lava", "chest", "sand", "leaves")):
            return False
        beside = [await block(x + a, y, z + b) for a, b in SIDES]
        if any("door" in b.get("id", "") or "gate" in b.get("id", "") for b in beside):
            return False
        open_ = [b.get("air", False) for b in beside]
        # (Not in a passage one wide, which it would shut; and somebody has to come to it.)
        return any(open_) and not (open_ == [True, True, False, False] or open_ == [False, False, True, True])

    await body.do("ensure", items={CHEST: count}, store=store, sources={"minecraft:flint": "minecraft:gravel"})
    await body.come_to(store)
    cells = sorted(((x0 + a, y0 + h, z0 + b) for a in range(-radius, radius + 1) for b in range(-radius, radius + 1) for h in (0, -1, 1)),
                   key=lambda c: (abs(c[0] - x0) + abs(c[2] - z0) + 3 * abs(c[1] - y0), c))
    stand, why = [], "no free place seen"
    for c in cells:
        if len(stand) == count:
            break
        if c == (x0, y0, z0) or not await fits(*c):
            continue
        body.say(f"putting a chest at {c[0]} {c[1]} {c[2]}")
        a = await body.attempt("place", at=list(c), what=CHEST)
        if a.get("ok") is False:
            why = a["error"]
            continue
        seen.clear()
        stand.append(list(c))
        # (Looked into: the room in a chest that nobody has opened is not counted.)
        await body.fetch(c, {CHEST: 1}, radius=1)
        await body.stow(store, [CHEST]) if len(stand) == count and await body.count(CHEST) else None
        body.got(at=stand)
    if len(stand) < count:
        raise Failed(f"{len(stand)} of {count} chests stand within {radius} blocks of {x0} {y0} {z0}: {why}", "unreachable")
    return {"at": stand}
