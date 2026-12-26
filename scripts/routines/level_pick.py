"""Use a Tinkers' pickaxe till it is good enough: it learns by every block it breaks, whichever. It stays with who dug with it.
First the stone in sight near the store, which is wanted anyway; then, as there may be little of that, one block of
cobblestone put down and broken again and again, near the Tool Station where the pickaxe is mended with flint, but outside the home, whose blocks stay.
'level': the harvest level wanted; 'most': so many blocks at most, if it takes longer than thought; 'bring': so much stone is
got for the store first, if there is any in sight; 'spare': the uses it is left with before it is mended, enough for the way home."""
from gtnh import Failed
from gtnh.ground import RING, Ground

FRESH = 80
# How far from the store the block is put down, and how far from the others' blocks. The mod's `break` picks up what lies within 4
# blocks of its own, so nearer than 8 each runs after the others' cobblestone and then stands where they want to put theirs.
# Farther out only every second cell is looked at, for a base may have grown over all that is near. Then closer to the others.
ROOM = ((16, 8), (24, 8), (48, 8), (24, 6), (24, 5))
AGAIN = 5  # so many times, a second apart, it is tried again where the block did not go down: whoever stood there has gone on
LONG = True  # (Fed first, and with food along.)
PICK, FLINT, COBBLE, STATION = "TConstruct:pickaxe", "minecraft:flint", "minecraft:cobblestone", "TConstruct:ToolStationBlock@0"


async def run(body, store, level=1, what="minecraft:stone", most=1000, radius=32, bring=96, spare=30):
    dug, brought = 0, 0
    places = body.memory("levelling at")  # {name: cell}

    async def pick():
        """The best pickaxe carried: (its level, the uses left in it)."""
        have = [i.get("tool") or {} for i in (await body.state())["inventory"] if i["id"] == PICK]
        left = lambda t: 0 if t.get("Broken") else t.get("TotalDurability", 1 << 20) - t.get("Damage", 0)
        return max(((int(t.get("HarvestLevel") or 0), left(t)) for t in have), default=(-1, 0))

    async def put_away(gained):
        try:
            return sum((await body.stow(store, gained)).values()) if gained else 0
        except Failed as f:
            if f.kind in ("died", "busy"):
                raise
            return bring  # (No room: it stays in the hands, and no more of it is got.)

    async def mend():
        body.say("mending the pickaxe")
        await body.come_to(store)
        near = [h for h in await body.find(STATION, radius=32, limit=4) if all(abs(a - b) <= 16 for a, b in zip(h["at"], store))]
        if not near:
            raise Failed("no Tool Station has been seen by the store to mend the pickaxe at", "missing", {STATION: 1})
        at = near[0]["at"]
        if await body.count(FLINT) < 2:
            await body.fetch(store, {FLINT: 2 - await body.count(FLINT)})
        # (What lies in its window lies there for all: one at a time.)
        async with body.turn("tool station"):
            await body.tend(at, take=["all"])
            for _ in range(4):
                before = (await pick())[1]
                if before >= FRESH:
                    break  # (One flint gives a flint pickaxe 96 of its 113 uses back: the next would be wasted.)
                if await body.count(FLINT) < 1:
                    await body.fetch(store, {FLINT: 2})
                    if await body.count(FLINT) < 1:
                        if before > spare:
                            break
                        raise Failed("no flint in the store to mend the pickaxe with", "missing", {FLINT: 1})
                a = await body.attempt("mend", what=PICK, with_=FLINT, near=at, radius=2)
                if (await pick())[1] > before:
                    continue
                if a.get("kind") == "busy":
                    raise Failed(a["error"], "busy", answer=a)
                # (Mods from before start-2's last build do not find the station: laid in and taken out by hand.)
                a = await body.tend(at, put=[{"what": PICK, "count": 1, "slot": 1}, {"what": FLINT, "count": 1, "slot": 2}], then=[{"slot": 0}])
                if not any(k.startswith(PICK) for k in a.get("took", {})):
                    # (As good as new, or not of flint: nothing is made, and both come back.)
                    await body.tend(at, take=["all"])
                    break
                if (await pick())[1] <= before:
                    break
        if (left := (await pick())[1]) <= spare:
            raise Failed(f"the pickaxe is not to be mended with {FLINT}: {left} uses left", "tool")

    now, left = await pick()
    if now < 0:
        body.say("fetching a pickaxe")
        await body.come_to(store)
        await body.fetch(store, {PICK: 1})
        now, left = await pick()
        if now < 0:
            raise Failed(f"no {PICK} in the store", "missing", {PICK: 1})

    # ---- the stone in sight

    high = [int(store[1]) - 8, int(store[1]) + 24]
    while now < level and brought < bring:
        if left <= spare:
            await mend()
        body.say(f"digging for a pickaxe of level {level}: {dug} blocks, level {now}")
        a = await body.attempt("gather", what=what, count=min(32, bring - brought), near=store, radius=radius, y=high, exposed=True, spare=spare, ticks=2400)
        if a.get("kind") == "busy":
            raise Failed(a["error"], "busy", answer=a)
        dug += a.get("got", 0)
        brought += await put_away(a.get("gained"))
        now, left = await pick()
        body.got(dug=dug, level=now)
        if a.get("ok") is False and a["kind"] != "tool" or not a.get("got") and left > spare:
            break

    # ---- one block again and again

    cell, ground, bad = None, Ground(body, store), []

    async def choose():
        x0, y0, z0 = (int(v // 1) for v in store)
        # (Not in or right beside a home, a claim or a building: what stands there is not broken, not even one's own.)
        a = await body.order("base", near=list(store), radius=56)
        shut = [b if isinstance(b, list) else b["box"] for part in ("homes", "claims", "built") for b in a.get(part, ()) if isinstance(b, list) or b.get("box")]
        away = lambda c: not any(b[0] - 3 <= c[0] <= b[3] + 3 and b[2] - 3 <= c[2] <= b[5] + 3 for b in shut)

        async def dry(x, y, z):
            """No water beside it: what is broken there floats off, and who stands there falls in."""
            for dx, dz in RING:
                for h in (0, -1):
                    if "water" in (b := (await ground.block(x + dx, y + h, z + dz)).get("id", "")) or "lava" in b:
                        return False
            return True

        for far, apart in ROOM:
            step = 1 if far <= 24 else 2
            cells = sorted(((x0 + a, y0 + h, z0 + b) for a in range(-far, far + 1, step) for b in range(-far, far + 1, step) if step == 1 or max(abs(a), abs(b)) > 24 for h in (0, -1, 1, -2, 2, -3, 3)), key=lambda c: (abs(c[0] - x0) + abs(c[2] - z0) + 3 * abs(c[1] - y0), c))
            clear = lambda c: all(max(abs(c[0] - p[0]), abs(c[2] - p[2])) >= apart for n, p in places.items() if n != body.name)
            for c in filter(away, cells):
                if max(abs(c[0] - x0), abs(c[2] - z0)) > 2 and clear(c) and all(max(abs(c[0] - p[0]), abs(c[2] - p[2])) > wide for p, wide in bad) and await ground.fits(*c) and await dry(*c) and clear(c):
                    places[body.name] = list(c)  # (Taken before anybody else looks.)
                    return list(c)
        raise Failed("no free place by the store to break a block at", "unreachable")

    try:
        while now < level:
            if dug >= most:
                raise Failed(f"{dug} blocks broken, and the pickaxe is still of level {now}")
            if left <= spare:
                await mend()
                now, left = await pick()
            if await body.count(COBBLE) < 1:
                await body.come_to(store)
                await body.fetch(store, {COBBLE: 4})
                if await body.count(COBBLE) < 1:
                    raise Failed("no cobblestone to break again and again", "missing", {COBBLE: 1})
            cell = cell or await choose()
            body.say(f"breaking one block again and again for a pickaxe of level {level}: {dug} so far, level {now}")
            for _ in range(min(16, left - spare, most - dug)):
                for tries in range(1 + AGAIN):
                    a = await body.attempt("place", at=cell, what=COBBLE)
                    if a.get("ok") is not False or "did not go down" not in a["error"] or tries == AGAIN:
                        break
                    await body.sleep(1, "whoever stands there to go on")
                if a.get("ok") is not False:
                    a = await body.attempt("break", at=cell)
                if a.get("ok") is False:
                    if a["kind"] == "busy":
                        raise Failed(a["error"], "busy", answer=a)
                    if a["kind"] == "missing" and await body.count(COBBLE) < 1:
                        a = None  # (A neighbour has picked it up. Nothing is wrong with the place.)
                    break
                dug += 1
            if not a or a.get("ok") is not False:
                now, left = await pick()
                body.got(dug=dug, level=now)
                continue
            # (Somebody stands there, or it has become part of the home: once more from another place, not beside this one.)
            # (Where there is no way to, there is none to what lies about it either.)
            bad.append((cell, 6 if a["kind"] == "unreachable" else 2))
            if len(bad) > 5:
                raise Failed(a["error"], a["kind"], answer=a)
            await body.attempt("collect", range=2, what=COBBLE)
            ground.forget()
            cell, (now, left) = await choose(), await pick()
    finally:
        places.pop(body.name, None)
    return {"dug": dug, "level": now}
