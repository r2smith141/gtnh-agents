"""Tap rubber trees: the treetap on each spot of the trunks that is wet, from the side it is on, and what falls out picked up. No tree is
felled, and a spot tapped already is left alone (IC2: one click in five on a dry one ends it for good). It fills again in its own time.
A leaf or two that hang before a spot are broken from where he stands, and a sapling that falls of it is brought home.
All of it on foot, as far as the way home: `goto` without "walk", `use` with "with" and `collect` break a way where none goes, trunk or not.
'near': where trees have been seen; without it, about himself. 'avoid': [[x0, z0, x1, z1], ...], where nobody is to go."""
import math, re

from gtnh import Failed
from gtnh.body import near as close

LONG = True  # (Fed first, and with food along.)

WOOD, RESIN, TAP = "IC2:blockRubWood", "IC2:itemHarz@0", "IC2:itemTreetap"
LEAF, SAPLING = "IC2:blockRubLeaves", "IC2:blockRubSapling"
LEAVES = 3    # (No more of them for one spot, and none further from it than that.)
WET = re.compile("water|lava|(?<!s)oil|quicksand|mud(?!stone)", re.I)  # (No ground, and no place to stand in.)
TOP = re.compile("leaves|leaf|:log|rubwood", re.I)  # (No ground either: nobody climbs into the treetops.)
SIDES = {2: (0, -1), 3: (0, 1), 4: (-1, 0), 5: (1, 0)}  # (The meta of a wet spot is the side it is on; tapped, it is six more.)
HIGH, LOW = 5, 4  # (A spot so many blocks over the feet is in reach; ground so many under it is looked for.)
NARROW = 8
DOWN = 3      # (So far below him is gone after resin; what fell deeper stays there: a hole is no place to follow it.)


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
                seen[y] = None if b.get("seen") is False or WET.search(b.get("id") or "") or TOP.search(b.get("id") or "") else bool(b.get("air")) or b.get("hardness") == 0
            return seen[y]
        for y in range(at[1] + 1, at[1] - HIGH - 1, -1):
            if await soft(y) and await soft(y + 1) and await soft(y - 1) is False:
                out.append([x, y, z])
                break
    return out


async def walk(body, to, range):
    """There on foot, nothing broken: the answer of the last order. (One walks 2400 ticks at the most: from further off it is given
    again, as long as it brings him nearer.)"""
    left = math.inf
    while (a := await body.attempt("goto", to=list(to), range=range, walk=True)).get("ok") is False and a["kind"] == "time":
        pos = (await body.pulse())["pos"]
        now = max(abs(pos[0] - to[0]), abs(pos[2] - to[2]))
        if now > left - 16:
            break
        left = now
    if a.get("ok") is False and a["kind"] in ("died", "hungry", "full"):
        raise Failed(a["error"], a["kind"], answer=a)
    return a


async def click(body, at, side):
    """The treetap on that spot: the answer. What leaves are in the way go first, each where the answer says it is."""
    for n in range(LEAVES + 1):
        # (Once, and not `times`: a second click is one on a dry spot.)
        a = await body.attempt("equip", what=TAP)
        if a.get("ok") is not False:
            a = await body.attempt("use", at=at, side=side)
        m = re.search(re.escape(LEAF) + r" at (-?\d+) (-?\d+) (-?\d+) is in the way", a.get("error") or "")
        if a.get("ok") is not False or not m or n == LEAVES:
            return a
        leaf = [int(v) for v in m.groups()]
        b = await body.block(leaf)
        if b.get("id") != LEAF or max(abs(p - q) for p, q in zip(leaf, at)) > LEAVES:
            return a
        # (`dig` breaks the one block and takes no step.)
        if (await body.attempt("dig", at=leaf)).get("ok") is False:
            return a


async def pick_up(body, avoid):
    """The resin that he sees lying about him, and saplings."""
    for _ in range(3):
        y = (await body.pulse())["pos"][1]
        seen = (await body.attempt("entities", range=6)).get("entities") or ()
        lies = [e["pos"] for e in seen if (e.get("item") or {}).get("id") in (RESIN.split("@")[0], SAPLING) and e["pos"][1] >= y - DOWN and gap(e["pos"], avoid) > 0]
        if not lies:
            return
        for at in lies:
            await walk(body, at, .9)
            await body.sleep(.5, "it to be picked up")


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
        if near and not close((await body.pulse())["pos"], near, 6) and (a := await walk(body, near, 6)).get("ok") is False:
            raise Failed(a["error"], a["kind"], answer=a)
        why = None
        while await got() < count:
            him = await body.pulse()
            pos = him["pos"]
            if not him.get("free", 1) and RESIN not in him["carries"]:
                raise Failed("no room for resin in what he carries", "full")
            about = near or pos
            hits = (await body.attempt("find", what=WOOD, radius=min(96, radius + 16), limit=200)).get("nearest") or ()
            wet = [h for h in hits if meta(h) in SIDES and not h.get("built") and tuple(h["at"]) not in left and close(h["at"], about, radius) and gap(h["at"], avoid) >= NARROW]
            if not wet:
                break
            spot = min(wet, key=lambda h: sum((a - b) ** 2 for a, b in zip(h["at"], pos)))
            at, side = spot["at"], meta(spot)
            left[tuple(at)] = "no place to stand before it"
            for cell in await stands(body, at, side):
                a = await walk(body, [cell[0] + .5, cell[1], cell[2] + .5], .7)
                if a.get("ok") is False:
                    left[tuple(at)] = a["error"]
                    continue
                b = await body.block(at)
                if b.get("id") != WOOD or b.get("meta") != side:
                    left[tuple(at)] = "it is wet no more"
                    break
                if not await body.count(TAP):
                    raise Failed("the treetap is worn out", "missing", {TAP: 1})
                a = await click(body, at, side)
                if (await body.block(at)).get("meta") == side + 6:
                    tapped, left[tuple(at)] = tapped + 1, "done"
                    await body.sleep(.6, "the resin to fall")
                    await pick_up(body, avoid)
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
        if store and (back := [k for k in (await body.pulse())["carries"] if k == RESIN or k.split("@")[0] == SAPLING or k.rsplit("@", 1)[0] in kinds]):
            body.say("putting it in the store")
            # (On foot out of the trees first. Only where no way goes is one broken: home he has to come.)
            await body.attempt("goto", to=list(store), range=6, walk=True)
            await body.stow(store, back)

    try:
        told = await round_the_trees()
    except Failed as e:
        if e.kind != "died":
            await bring()
        raise
    await bring()
    return told
