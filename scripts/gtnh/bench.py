"""The store's own crafting table: put up beside it once, and left standing for all who craft there. (One put down for a craft
and broken again lies on the ground for a moment, and whoever stands near picks it up. In the pack each costs two flint.)"""
import time

from gtnh import Failed
from gtnh.ground import Ground

TABLE = "minecraft:crafting_table"
FAR, NEAR = 8, 5        # blocks from the store in which one is used that stands, and in which one is put up


async def stand(body, store, sources=None):
    """Where the table stands, put up if there is none: carried, or out of the store, or made of what it holds. None if there is no
    way to one, or no place for it."""
    putting = body.memory("bench")      # {who puts one up now: since when}
    x0, y0, z0 = (int(v) for v in store)

    async def seen():
        await body.come_to(store)
        hits = (await body.attempt("find", what=TABLE, radius=FAR + 6, limit=8)).get("nearest", [])
        return next((h["at"] for h in hits if max(abs(h["at"][0] - x0), abs(h["at"][2] - z0)) <= FAR and abs(h["at"][1] - y0) <= 3), None)

    for _ in range(30):
        if at := await seen():
            return at
        if not any(time.time() - t < 60 for who, t in putting.items() if who != body.name):
            break
        await body.sleep(1, "the crafting table")
    putting[body.name] = time.time()
    try:
        try:
            await body.do("ensure", items={TABLE: 1}, store=store, gather=bool(sources), smelt=False, sources=sources)
        except Failed as f:
            if f.kind in ("died", "busy"):
                raise
            return None
        await body.come_to(store)
        ground = Ground(body, store)
        # (A little off: the places right beside the store are for its chests.)
        cells = sorted(((x0 + a, y0 + h, z0 + b) for a in range(-NEAR, NEAR + 1) for b in range(-NEAR, NEAR + 1) for h in (0, -1, 1) if max(abs(a), abs(b)) > 1),
                       key=lambda c: (abs(abs(c[0] - x0) + abs(c[2] - z0) - 3) + 3 * abs(c[1] - y0), c))
        for c in cells:
            if not await ground.fits(*c):
                continue
            body.say(f"putting up the store's crafting table at {c[0]} {c[1]} {c[2]}")
            if (await body.attempt("place", at=list(c), what=TABLE)).get("ok") is not False:
                return list(c)
        return None
    finally:
        putting.pop(body.name, None)
