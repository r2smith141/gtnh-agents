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
    """The part of a GregTech block's own account that is worth knowing after it is out of sight."""
    return {k: int(v) for k, v in (b.get("keeps") or {}).items() if k in ("mID", "mFacing", "mMainFacing", "mConnections", "mDisableFilter")}


async def remember(body, at, touched=None):
    """What stands in a cell and about it now, kept by the routines as last seen: when the module is whole much of it is
    walled in. `touched`: a cell that was changed without being looked at; if it is out of sight, what was known goes."""
    seen = body.memory("seen")
    cells = [tuple(at)] + [tuple(a + d for a, d in zip(at, f)) for f in ((0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1), (-1, 0, 0), (1, 0, 0))]
    for c, b in zip(cells, await asyncio.gather(*(look(body, c) for c in cells))):
        name = "%d %d %d" % c
        if b.get("inSight") is not False and b.get("seen"):
            if b.get("id") == MACHINES and kept(b):
                seen[name] = kept(b)
            else:
                seen.pop(name, None)
        elif c == touched or c == cells[0]:
            seen.pop(name, None)


async def come_near(body, at, far):
    """To the ground about a cell, whatever its height: nothing is broken or raised to come up to it."""
    x, _, z = (await body.pulse())["pos"]
    if max(abs(x - at[0]), abs(z - at[2])) > far:
        await body.goto([at[0] + .5, at[2] + .5], range=6)


async def look(body, at):
    """The block in a cell with all it shows; its "inSight" is false when the body has it not in view."""
    return await body.block(at, machine=True)


async def near_look(body, at):
    """The same, gone up to if need be."""
    b = await look(body, at)
    if not b.get("seen") or b.get("inSight") is False:
        if (await body.attempt("goto", block=list(at), walk=True)).get("ok"):
            b = await look(body, at)
    return b
