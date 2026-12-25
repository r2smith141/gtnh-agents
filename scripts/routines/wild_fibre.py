"""String for the first barricades: from wild cotton (three a string) or flax (nine). Several go at once, each its own way, and all
turn back when together they have enough. Who finds none has done its part too: 'enough' says whether there is any need left."""
import math
import time

from gtnh import Failed

LONG = True  # (Fed first, and with food along.)
WAYS = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}
CROPS, COTTON, FLAX, STRING = "Natura:N Crops", "Natura:barleyFood@3", "BiomesOPlenty:foliage@3", "minecraft:string"
# ('blockMeta' tells how far it has grown; 'meta' is the number of the thing in a hand. What was seen from afar may be long ago, so
# such a plant is looked at from beside it. Picked, it stays and grows again.)
RIPE, NEAR = 8, 24
# (The same block is barley at 0 to 3 and cotton at 4 to 8: asked for by number, so that nobody walks to barley, nor does it fill the answer.)
PLANTS = "|".join(f"{CROPS}@{n}" for n in range(4, RIPE + 1))
AGAIN = 1200  # (Seconds till a plant that was not ripe is worth another look.)
STEP = 96


async def run(body, store, string=2, heading=None, far=512):
    way = [sum(WAYS[w][i] for w in WAYS if w in (heading or "")) for i in (0, 1)]
    if way == [0, 0]:
        raise Failed("heading: north, south, east, west, or two of them", "args")
    length = math.hypot(*way)
    hands, tried = body.memory("fibre in hand"), body.memory("fibre tried")  # {name: [cotton, flax]}; {"x y z": when}
    stored = [0, 0, 0]

    async def enough():
        nonlocal stored
        now = (await body.stock(store, COTTON, FLAX, STRING))[1]
        # (Out of sight the chests may not be known of: then as they were.)
        stored = [now[COTTON], now[FLAX], now[STRING]] if any(now.values()) else stored
        mine = await body.counts([COTTON, FLAX])
        hands[body.name] = [mine[COTTON], mine[FLAX]]
        body.got(cotton=mine[COTTON], flax=mine[FLAX])
        cotton, flax = (stored[i] + sum(h[i] for h in hands.values()) for i in (0, 1))
        return stored[2] + cotton // 3 + flax // 9 >= string

    async def pick():
        """Whatever of it is known of hereabouts and nobody has tried lately."""
        for what in (PLANTS, FLAX):
            for hit in await body.find(what, radius=96, limit=16):
                key = " ".join(str(v) for v in hit["at"])
                if time.time() - tried.get(key, 0) < AGAIN:
                    continue
                tried[key] = time.time()
                if what == PLANTS and hit.get("distance", NEAR + 1) <= NEAR and hit.get("blockMeta", RIPE) != RIPE:
                    continue
                body.say(f"going to the {'cotton' if what == PLANTS else 'flax'} at {key}")
                if what == PLANTS:
                    if (await body.attempt("goto", to=hit["at"], range=3)).get("ok") is False:
                        continue
                    b = await body.block(hit["at"])
                    if b.get("id") != CROPS or b.get("meta") != RIPE:
                        continue
                    a = await body.attempt("gather", what=f"{CROPS}@{RIPE}", want=COTTON, count=1, near=hit["at"], radius=2)
                else:
                    a = await body.attempt("gather", what=FLAX, want=FLAX, count=9, near=hit["at"], radius=24)
                if a.get("kind") == "busy":
                    raise Failed(a["error"], "busy")
                if await enough():
                    return True
        return False

    async def bring():
        await body.come_to(store)
        await body.stow(store, [k for k, n in zip((COTTON, FLAX), hands[body.name]) if n])
        hands[body.name] = [0, 0]

    try:
        if not await enough() and any(hands[body.name]):
            # (Left in his hands by a search that was cut short: home with it, before he goes anywhere else.)
            await bring()
        start = (await body.state())["pos"]
        done, looked = await enough() or await pick(), 0
        while not done and (looked + 1) * STEP <= far:
            looked += 1
            to = [start[0] + way[0] / length * looked * STEP, start[2] + way[1] / length * looked * STEP]
            body.say(f"looking for cotton and flax: {heading}, {looked * STEP} of {far} blocks")
            a = await body.attempt("goto", to=to, range=12)
            if a.get("kind") == "busy":
                raise Failed(a["error"], "busy")
            await body.sleep(2, "a look round")
            done = await enough() or await pick()
        if any(hands[body.name]):
            await bring()
        else:
            try:
                await body.come_to(store, far=24)
            except Failed as f:
                if f.kind in ("died", "busy"):
                    raise
                # (He has looked, and brings nothing: that he is not home yet is no reason to look all over again.)
    finally:
        hands.pop(body.name, None)
    # Twisted at once, whichever of the two there is: a goal would wait for all of one kind.
    now = (await body.stock(store, COTTON, FLAX, STRING))[1]
    for n in range(min(now[COTTON] // 3 + now[FLAX] // 9, max(0, string - now[STRING]))):
        try:
            await body.do("craft", what=STRING, count=1, store=store)
        except Failed as f:
            if f.kind in ("died", "busy"):
                raise
            break  # (Another was quicker.)
    return {"enough": bool(done)}
