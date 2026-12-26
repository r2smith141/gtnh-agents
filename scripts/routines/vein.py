"""Take named blocks of ore out of the walls, the floor and the roof of a tunnel or stair that is there, one after another, and fill
each hole again. Only the ore named is taken, and only with a pickaxe that gets its drop; other ore that comes to light is listed
('ores') and left. Before a block is dug and after, every side of the hole is looked at: lava, water, a cave or a side that nobody can
see, and the hole is filled at once and he goes up; 'stopped' says why. That is no failure: the same would come of it again. Two
miners are never at work within three blocks of each other: what another is at is left ('left': each with why).
'ores': [{"ore": [x, y, z], "stand": [x, y, z]}, ...]: 'stand' is a cell of the feet in the tunnel or stair. The ore is one block to
the side of it, at the height of the head, of the feet or one lower, or right over the head (two over the feet). For one that is lower
the two blocks over it are opened too. Nothing deeper in is taken: dig a tunnel to it. 'way' (one cell, the foot, if there is only a
stair) and 'stairs': as for `tunnel`, all of it dug. 'store', 'old', 'ore', 'far', 'spare': as for `stair`."""
from gtnh import Failed

LONG = True  # (Fed first, and with food along.)


async def run(body, ores, way, stairs, store=None, old=(), ore="~ ore", far=24, spare=12):
    if not ores or not way or any(len(c) != 3 for c in way) or not stairs:
        raise Failed("ores: one or more; way: the corners [x, y, z] of the tunnel; stairs: one or more", "args")
    routines = body.run.routines
    tunnel = routines.get("tunnel")
    cells = tunnel.down(stairs, way[0], routines.get("stair").edge) + tunnel.corners(way)[1:]
    if len(set(cells)) < len(cells):
        raise Failed("way: it crosses itself or the stairs", "args")
    for o in ores:
        if not isinstance(o, dict) or len(o.get("ore") or ()) != 3 or tuple(o.get("stand") or ()) not in cells:
            raise Failed(f"ores: {o} needs an 'ore' and a 'stand' that is a cell of the feet in the tunnel or stair", "args")
        (x, y, z), (a, b, c) = o["ore"], o["stand"]
        aside, high = abs(x - a) + abs(z - c), y - b
        if not (aside == 1 and -1 <= high <= 1 or aside == 0 and high == 2):
            raise Failed(f"ores: {o['ore']} is not beside {o['stand']}, at the height of the head, the feet or one lower, nor right over it", "args")
        if any((x, y, z) in ((p, q, r), (p, q + 1, r)) for p, q, r in cells):
            raise Failed(f"ores: {o['ore']} lies in the tunnel or stair itself", "args")
    return await routines.bind("stair", {"way": [list(c) for c in cells], "given": len(cells) - 1, "take": ores, "store": store, "old": old, "ore": ore, "far": far, "spare": spare, "pocket": 0})(body)
