"""Dig a level tunnel, two high and one wide, from the foot of a stair that `stair` dug, and walk back up on foot. It is dug by the
stair's own code, with all its checks: before each block it looks for lava, water and caves as far as they can be seen, under the floor
too; what a block opens on is shut again; gravel is dug away; the pickaxe is mended in time. It stops of itself, which is no failure:
'stopped' says where and why, "ore all over the way" too. Ore in the walls is listed ('ores') and left alone. Given again it goes on
where it ended.
'way': the corners of the tunnel, [[x, y, z], ...], all at the height of the feet, the first of them the stair's last step, each on a
line with the one before. 'stairs': the stairs down to it from the ground, in order, each as it was given to `stair`: {"box" or "at",
"start", "top"}; "top" is needed (the answer of `stair` tells it), and each begins on a step of the one before. 'old', 'look', 'ore',
'far', 'spare', 'hard': as for `stair`; with 'hard' it goes on through ore all over the way too."""
from gtnh import Failed

LONG = True  # (Fed first, and with food along.)


def corners(way):
    """All the cells from corner to corner."""
    out = [tuple(way[0])]
    for a, b in zip(way, way[1:]):
        if a[1] != b[1] or (a[0] != b[0]) == (a[2] != b[2]):
            raise Failed(f"way: from {list(a)} to {list(b)} is not level and straight", "args")
        d = [(q > p) - (q < p) for p, q in zip(a, b)]
        while out[-1] != tuple(b):
            out.append(tuple(p + s for p, s in zip(out[-1], d)))
    return out


def down(stairs, foot, edge):
    """The steps of the stairs one after another, from the ground to the foot."""
    out = []
    for i, s in enumerate(stairs):
        if s.get("top") is None:
            raise Failed("stairs: each needs its 'top', the height it was begun at", "args")
        x, z = s.get("at") or (0, 0)
        b = s.get("box") or [x - 4, z - 2, x + 4, z + 2]
        b = [min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3])]
        if s.get("start") and tuple(s["start"]) not in edge(b):
            raise Failed(f"stairs: {s['start']} is not on the edge of {b}", "args")
        ring = edge(b, s.get("start"))
        nxt = stairs[i + 1] if i + 1 < len(stairs) else None
        if nxt and not nxt.get("start"):
            raise Failed("stairs: one that begins on another needs its 'start'", "args")
        end = (nxt["start"][0], nxt["top"], nxt["start"][1]) if nxt else tuple(foot)
        n = s["top"] - end[1]
        steps = [(ring[k % len(ring)][0], s["top"] - k, ring[k % len(ring)][1]) for k in range(n + 1)]
        if not steps or steps[-1] != end:
            raise Failed(f"stairs: number {i + 1} does not come to {list(end)}" + (f", but to {list(steps[-1])}" if steps else ""), "args")
        out += steps[:-1]
    return out + [tuple(foot)]


async def run(body, way, stairs, store=None, old=(), look=4, ore="~ ore", far=24, spare=12, hard=0, pocket=3, stay=False):
    if len(way) < 2 or any(len(c) != 3 for c in way) or not stairs:
        raise Failed("way: two corners [x, y, z] or more; stairs: one or more", "args")
    routines = body.run.routines
    above = down(stairs, way[0], routines.get("stair").edge)
    cells = above + corners(way)[1:]
    if len(set(cells)) < len(cells):
        raise Failed("way: it crosses itself or the stairs", "args")
    # (With this very body, not as a part: what it has found is told while it digs, and if it fails.)
    return await routines.bind("stair", {"way": [list(c) for c in cells], "given": len(above) - 1, "store": store, "old": old, "look": look, "ore": ore, "far": far, "spare": spare, "hard": hard, "pocket": pocket, "stay": stay})(body)
