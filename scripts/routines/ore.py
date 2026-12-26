"""One block of ore that has been seen, taken as it should be: with the best pickaxe carried, or not at all if that does not get its
drop. Lava within six blocks, or lava, water, a cave or a side nobody can see beside it: it is left, or the hole is shut again at once.
The hole is filled, what dropped is picked up, and 'got' says what came into the bag. For the single ore in sight; for several beside a
tunnel give `vein`. (The mod's own `dig` takes what is in hand, a stone too, and its `break` goes after the drop with no eye for lava.)
'at': [x, y, z] of the ore; 'stand': the cell of the feet to take it from, beside it with the ore at the height of the head, the feet or
one lower, or right under it (two over the feet); unless told, the nearest such cell he can walk to. 'store': where to mend the pickaxe
and put things away, if it comes to that. 'spare': the uses the pickaxe is left with."""
import asyncio
from gtnh import Failed

REACH = [(a, h, c) for a, c in ((1, 0), (-1, 0), (0, 1), (0, -1)) for h in (0, -1, 1)] + [(0, -2, 0)]   # from the ore to the feet


async def run(body, at, stand=None, store=None, spare=12):
    if len(at) != 3 or stand and tuple(s - a for s, a in zip(stand, at)) not in REACH:
        raise Failed("at: [x, y, z] of the ore; stand: a cell of the feet beside it, or two under it", "args")
    x, y, z = at
    if not stand and max(abs(p - q) for p, q in zip((await body.pulse())["pos"], at)) > 24:
        raise Failed(f"too far from {list(at)}: go there first", "args")
    box = [(x + a, y + b, z + c) for a in range(-2, 3) for b in range(-3, 4) for c in range(-2, 3)]
    there = {}
    for i in range(0, len(box), 40):
        there.update(zip(box[i:i + 40], await asyncio.gather(*(body.block(list(c)) for c in box[i:i + 40]))))
    if not there[(x, y, z)].get("id"):
        raise Failed(f"nobody has seen what is at {list(at)}", "unseen")
    air = {c for c, b in there.items() if b.get("air")}
    pos = (await body.pulse())["pos"]
    spots = [tuple(stand)] if stand else sorted(((x + a, y + b, z + c) for a, b, c in REACH), key=lambda c: sum((p + 0.5 - q) ** 2 for p, q in zip(c, pos)))
    why = f"no place to stand beside {list(at)}: dig a tunnel to it"
    for c in spots:
        below = there[(c[0], c[1] - 1, c[2])]
        if c not in air or (c[0], c[1] + 1, c[2]) not in air or below.get("air") or not below.get("id") or "lava" in below["id"].lower():
            continue
        a = await body.attempt("goto", to=[c[0] + 0.5, c[1], c[2] + 0.5], range=0.4, walk=True)
        if a.get("ok") is False:
            why = f"no way on foot to {list(c)} beside it: {a['error']}"
            continue
        # (What is open there now is no cave to stop at: he stands in it. What opens behind the ore is.)
        await body.run.routines.bind("stair", {"way": [list(c)], "take": [{"ore": list(at), "stand": list(c)}], "store": store, "old": [[*q, *q] for q in sorted(air)], "spare": spare, "pocket": 0})(body)
        r = body.result
        if r.get("lost"):
            raise Failed(f"the ore at {list(at)} is out, and nothing of it came to hand", "other")
        if r.get("taken"):
            body.got(got=r.get("raw"))
            return {}
        why = (r.get("left") or [{}])[0].get("why") or (r.get("stopped") or {}).get("why") or "it was not taken"
        raise Failed(f"the ore at {list(at)} is left: {why}", "tool" if "pickaxe" in why or "worn" in why else "other")
    raise Failed(why, "unreachable")
