"""What stands in a cell, held against what ought to: for the routines that build a module and look it over."""
import asyncio

AIR = "minecraft:air"
MACHINES = "gregtech:gt.blockmachines"


def is_kind(b, kind):
    """Whether the block told is of this kind: True, False, or None when it cannot be known from what was told. (Of
    GregTech's machines and pipes the block's meta says nothing: which it is, only one who has it in sight is told.)"""
    name, _, meta = kind.partition("@")
    lit = {"minecraft:lit_furnace": "minecraft:furnace"}
    if lit.get(b.get("id"), b.get("id")) != name:
        return False
    if name == MACHINES:
        n = (b.get("keeps") or {}).get("mID")
        return None if n is None else n == int(meta)
    return not meta or meta == "*" or int(meta) == b.get("meta")


def shows(b, key):
    """What a block shows of itself by that name, as a whole number, or None."""
    if key == "meta":
        return b.get("meta")
    for part in ("gregtech", "keeps"):
        v = (b.get(part) or {}).get(key)
        if v is not None:
            return int(v)
    return None


def off(b, want):
    """What of [[key, value, the bits that count], ...] is not so: [[key, value, bits, what it shows or None], ...]."""
    out = []
    for key, value, care in want:
        got = shows(b, key)
        if got is None or (got ^ value) & care:
            out.append([key, value, care, got])
    return out


def kept(b):
    """The part of a block's own account that is worth knowing after it is out of sight: a GregTech one's, and which way a
    drawer or a faucet looks (with what it is: of a GregTech one mID says that)."""
    if b.get("id") != MACHINES:
        way = {k: int(v) for k, v in (b.get("keeps") or {}).items() if k in ("Dir", "Direction")}
        return {"id": b["id"], **way} if way else {}
    return {k: int(v) for k, v in (b.get("keeps") or {}).items() if k in ("mID", "mFacing", "mMainFacing", "mConnections", "mDisableFilter")}


def recalled(b, seen, at):
    """What was last seen of the block told, when that is of the same sort of block; or None."""
    was = seen.get("%d %d %d" % tuple(at))
    return was if was and was.get("id", MACHINES) == b.get("id") else None


async def remember(body, at, touched=None):
    """What stands in a cell and about it now, kept by the routines as last seen: when the module is whole much of it is
    walled in. `touched`: a cell whose joints may have changed with it; if it is out of sight, what was known of those goes,
    and of the cell itself all."""
    seen = body.memory("seen")
    cells = [tuple(at)] + [tuple(a + d for a, d in zip(at, f)) for f in ((0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1), (-1, 0, 0), (1, 0, 0))]
    for c, b in zip(cells, await asyncio.gather(*(look(body, c) for c in cells))):
        name = "%d %d %d" % c
        if b.get("inSight") is not False and b.get("seen"):
            if kept(b):
                seen[name] = kept(b)
            else:
                seen.pop(name, None)
        elif c == cells[0]:
            seen.pop(name, None)
        elif c == touched and name in seen:
            # (It is the same block and looks the same way, whatever was put on it.)
            seen[name] = {k: v for k, v in seen[name].items() if k != "mConnections"}


async def come_near(body, at, far):
    """To the ground about a cell, whatever its height: nothing is broken or raised to come up to it."""
    x, _, z = (await body.pulse())["pos"]
    if max(abs(x - at[0]), abs(z - at[2])) > far:
        await body.goto([at[0] + .5, at[2] + .5], range=6)


async def look(body, at):
    """The block in a cell with all it shows; its "inSight" is false when the body has it not in view."""
    return await body.block(at, machine=True)


def in_sight(b):
    return bool(b.get("seen")) and b.get("inSight") is not False


async def near_look(body, at, stands=()):
    """The same, gone up to if need be; and since what is in reach is not always in sight, looked at from other spots then:
    the `stands` given, and each of its four sides. Of a GregTech block out of sight from all of them, what was last seen
    there, if it still is one (as `look_over` judges it); "last" is true then."""
    b = await look(body, at)
    if in_sight(b):
        return b
    x, _, z = at
    spots = [{"block": list(at)}, *({"to": [s[0] + .5, s[1], s[2] + .5], "range": .3} for s in stands),
             *({"to": [x + dx + .5, z + dz + .5], "range": 1} for dx, dz in ((0, -2), (0, 2), (-2, 0), (2, 0)))]
    for spot in spots:
        # (On foot: no way is broken only to look.)
        if (await body.attempt("goto", walk=True, **spot)).get("ok") is not False:
            b = await look(body, at)
            if in_sight(b) or not b.get("seen") or b.get("id") == AIR:
                return b
    was = recalled(b, body.memory("seen"), at)
    return {**b, "keeps": was, "last": True} if was else b
