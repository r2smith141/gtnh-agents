"""Go round a module and tell what is missing or wrong, by what a body sees of it. It ends well only if nothing is; if not,
the result has all of it, from which modules/build.py posts just what is still to be done. Nothing is touched.
What is walled in is judged by what the builders saw of it last; of what nobody saw, the result says so ("unseen") and no more.

cells: [{"at", "is": kind, "want"?: [[name, value, the bits that count], ...], "once"?: [names of uses]}, ...]
clear: cells that are to be empty. site: what it is called."""
import asyncio

from gtnh import Failed
from gtnh.standing import AIR, MACHINES, come_near, is_kind, kept, look, near_look, off, recalled

NEAR = 8        # cells no further than this are looked at again from each new place
ATONCE = 32     # cells asked about together: an answer takes a tick of the server, for one or for many
SETTLES = 15    # seconds a multiblock is given to find itself whole
SLOW = {"mMachine", "isAllowedToWork"}


async def seen(body, cells):
    """{cell: the block, with all it shows}: gone up to where it has to be. Of what is walled in on all sides, what was
    last seen there."""
    out, left = {}, list(cells)

    async def glance(cells):
        """Those of them that are not in sight."""
        for i in range(0, len(cells), ATONCE):
            some = cells[i:i + ATONCE]
            for at, b in zip(some, await asyncio.gather(*(look(body, at) for at in some))):
                if b.get("seen") and b.get("inSight") is not False:
                    out[at] = b
        return [at for at in cells if at not in out]

    left = await glance(left)
    while left:
        x, y, z = (await body.pulse())["pos"]
        at = min(left, key=lambda c: (c[0] + .5 - x) ** 2 + (c[1] - y) ** 2 + (c[2] + .5 - z) ** 2)
        body.say(f"looking at {at[0]} {at[1]} {at[2]} ({len(left)} left)")
        left.remove(at)
        # (On foot: no way is broken only to look.)
        await body.attempt("goto", block=list(at), walk=True)
        if await glance([at]):
            b = await look(body, at)
            # (In reach and not in sight. If nobody ever saw what it is, it is looked at from other spots.)
            if b.get("seen") and b.get("id") == MACHINES and "%d %d %d" % at not in body.memory("seen"):
                b = await near_look(body, at)
            out[at] = b
        await glance([c for c in left if max(abs(a - b) for a, b in zip(c, at)) <= NEAR])
        left = [c for c in left if c not in out]
    return out


def judge(b, c, known, before):
    """What is to be said of one cell: ("missing", "wrong" or "unseen", what), or None if it is as it should be."""
    if not b.get("seen") or b["id"] == AIR or b.get("air"):
        return "missing", {"at": c["at"], "is": c["is"]}
    if b.get("inSight") is False and (was := recalled(b, before, c["at"])):
        b = {**b, "keeps": was}
    same = is_kind(b, c["is"])
    if same is False:
        return "wrong", {"at": c["at"], "is": b["id"] + ("@%s" % ((b.get("keeps") or {}).get("mID", b.get("meta"))))}
    o = {"shows": off(b, c.get("want", ())), "once": [k for k in c.get("once", ()) if k not in known]}
    dark = [s[0] for s in o["shows"] if s[3] is None]
    o["shows"] = [s for s in o["shows"] if s[3] is not None]
    o = {k: v for k, v in o.items() if v}
    if o:
        return "wrong", {"at": c["at"], **o}
    return ("unseen", {"at": c["at"], "is": c["is"]}) if dark or same is None else None


def words(o, c):
    at = "%d %d %d" % tuple(o["at"])
    if "is" in o:
        return f"{o['is']} at {at}, not {c['is']}"
    if "shows" in o:
        return f"{c['is']} at {at}: " + ", ".join(f"{k} is {got & care}, not {v & care}" for k, v, care, got in o["shows"])
    return f"{c['is']} at {at}: not yet used on it: " + ", ".join(k.split(" ")[-1] for k in o["once"])


async def run(body, site, cells, clear=()):
    cells = {tuple(c["at"]): c for c in cells}
    known = body.memory("built")
    await come_near(body, next(iter(cells)), 8)
    there = await seen(body, [*cells, *map(tuple, clear)])
    before = body.memory("seen")
    before.update({"%d %d %d" % at: kept(b) for at, b in there.items() if b.get("inSight") is not False and b.get("id") and kept(b)})
    found = {at: judge(there[at], c, known, before) for at, c in cells.items()}
    slow = [at for at, f in found.items() if f and {s[0] for s in f[1].get("shows", ())} & SLOW]
    if slow and not any(f and f[0] == "missing" for f in found.values()):
        body.say("waiting for it to find itself whole")
        for _ in range(SETTLES // 3):
            await body.sleep(3, on="the machines to look at themselves")
            for at in slow:
                await body.attempt("goto", block=list(at), walk=True)
                found[at] = judge(await look(body, at), cells[at], known, before)
            if not any(found[at] for at in slow):
                break
    out = {"checked": True, "missing": [f[1] for f in found.values() if f and f[0] == "missing"], "wrong": [f[1] for f in found.values() if f and f[0] == "wrong"], "unseen": [f[1]["at"] for f in found.values() if f and f[0] == "unseen"],
           "clear": [{"at": list(at), "id": there[tuple(at)]["id"]} for at in clear if there[tuple(at)].get("seen") and not there[tuple(at)].get("air") and there[tuple(at)]["id"] != AIR]}
    body.got(**out)
    n = len(out["missing"]) + len(out["wrong"]) + len(out["clear"])
    if n:
        first = ["%s missing at %d %d %d" % (m["is"], *m["at"]) for m in out["missing"]] + [words(w, cells[tuple(w["at"])]) for w in out["wrong"]] + ["%s in the way at %d %d %d" % (c["id"], *c["at"]) for c in out["clear"]]
        raise Failed(f"{n} of {len(cells)} not right: " + "; ".join(first[:3]), "other")
    return {}
