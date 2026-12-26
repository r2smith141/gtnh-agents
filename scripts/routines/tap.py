"""Tap rubber trees: the treetap on each spot of the trunks that is wet, from the side it is on, and what falls out picked up. No tree is
felled, and a spot tapped already is left alone (IC2: one click in five on a dry one ends it for good). It fills again in its own time.
'near': where trees have been seen; without it, about himself. 'avoid': [[x0, z0, x1, z1], ...], where nobody is to go."""
import re

from gtnh import Failed
from gtnh.body import near as close

LONG = True  # (Fed first, and with food along.)

WOOD, RESIN, TAP = "IC2:blockRubWood", "IC2:itemHarz@0", "IC2:itemTreetap"
WET = re.compile("water|lava|oil|quicksand|mud", re.I)  # (No ground, and no place to stand in.)
SIDES = {2: (0, -1), 3: (0, 1), 4: (-1, 0), 5: (1, 0)}  # (The meta of a wet spot is the side it is on; tapped, it is six more.)
HIGH, LOW = 5, 4  # (A spot so many blocks over the feet is in reach; ground so many under it is looked for.)
NARROW = 8


def gap(p, boxes):
    """How many blocks a place is from the nearest of these stretches, the longer way of the two."""
    return min((max(b[0] - p[0], p[0] - b[2], b[1] - p[2], p[2] - b[3], 0) for b in boxes), default=1e9)


def meta(hit):
    """The block's own: `find` tells the item's as "meta", and the block's beside it where it is another."""
    return hit.get("blockMeta", hit.get("meta", 0))


async def stands(body, at, side):
    """The cells before that side to click from, the best first: firm ground with room for a body on it, all of it seen."""
    dx, dz = SIDES[side]
    out = []
    for far in 2, 1, 3:
        x, z = at[0] + dx * far, at[2] + dz * far
        seen = {}

        async def soft(y):
            if y not in seen:
                b = await body.block([x, y, z])
                seen[y] = None if b.get("seen") is False or WET.search(b.get("id") or "") else bool(b.get("air")) or b.get("hardness") == 0
            return seen[y]
        for y in range(at[1] + 1, at[1] - HIGH - 1, -1):
            if await soft(y) and await soft(y + 1) and await soft(y - 1) is False:
                out.append([x, y, z])
                break
    return out


async def run(body, count, near=None, radius=48, store=None, avoid=()):
    if near and gap(near, avoid) < NARROW:
        raise Failed(f"{[round(v) for v in near]} is in ground to keep away from, or right by it", "args")
    lent, begun, tapped, left = {}, await body.count(RESIN), 0, {}

    async def got():
        n = await body.count(RESIN) - begun
        body.got(got=n, tapped=tapped)
        body.say(f"tapping rubber trees: {n} of {count} resin")
        return n

    if not await body.count(TAP):
        if store:
            body.say("fetching a treetap")
            await body.come_to(store)
            lent = await body.fetch(store, {TAP: 1})
        if not lent:
            raise Failed("no treetap", "missing", {TAP: 1})

    async def round_the_trees():
        nonlocal tapped
        if near:
            await body.come_to(near)
        why = None
        while await got() < count:
            pos = (await body.pulse())["pos"]
            about = near or pos
            hits = (await body.attempt("find", what=WOOD, radius=min(96, radius + 16), limit=200)).get("nearest") or ()
            wet = [h for h in hits if meta(h) in SIDES and not h.get("built") and tuple(h["at"]) not in left and close(h["at"], about, radius) and gap(h["at"], avoid) >= NARROW]
            if not wet:
                break
            spot = min(wet, key=lambda h: sum((a - b) ** 2 for a, b in zip(h["at"], pos)))
            at, side = spot["at"], meta(spot)
            left[tuple(at)] = "no place to stand before it"
            for cell in await stands(body, at, side):
                a = await body.attempt("goto", to=[cell[0] + .5, cell[1], cell[2] + .5], range=.7)
                if a.get("ok") is False:
                    if a["kind"] in ("died", "hungry", "full"):
                        raise Failed(a["error"], a["kind"], answer=a)
                    left[tuple(at)] = a["error"]
                    continue
                b = await body.block(at)
                if b.get("id") != WOOD or b.get("meta") != side:
                    left[tuple(at)] = "it is wet no more"
                    break
                if not await body.count(TAP):
                    raise Failed("the treetap is worn out", "missing", {TAP: 1})
                # (Once, and not `times`: a second click is one on a dry spot.)
                a = await body.attempt("use", at=at, side=side, **{"with": TAP})
                if (await body.block(at)).get("meta") == side + 6:
                    tapped, left[tuple(at)] = tapped + 1, "done"
                    await body.sleep(.6, "the resin to fall")
                    await body.attempt("collect", what=RESIN, range=5, ticks=100)
                    break
                left[tuple(at)] = a.get("error") or "the treetap did nothing"
        n = await got()
        if n < count:
            why = f"; {len(left) - tapped} could not be tapped, the first: {next(w for k, w in left.items() if w != 'done')}" if len(left) > tapped else ""
            raise Failed(f"{n} of {count} resin: no more wet spot has been seen within {radius} blocks{why}", "unseen")
        return {"got": n, "tapped": tapped}

    async def bring():
        kinds = {k.rsplit("@", 1)[0] for k in lent}
        # (Its number is its wear: it goes back with another than it came with.)
        if store and (back := [k for k in (await body.pulse())["carries"] if k == RESIN or k.rsplit("@", 1)[0] in kinds]):
            body.say("putting it in the store")
            await body.stow(store, back)

    try:
        told = await round_the_trees()
    except Failed as e:
        if e.kind != "died":
            await bring()
        raise
    await bring()
    return told
