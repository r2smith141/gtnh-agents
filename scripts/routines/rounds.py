"""The mod's own orders one after another, each {"order": name, ...}; an order with "anyway" may fail."""
import contextlib
import math

from gtnh import Failed


async def staying(body, o, anyway):
    """Standing at a furnace that burns is not being stuck. It ends when none burns, or nothing comes for three minutes."""
    try:
        with body.waiting("the furnaces"):
            return await body.run.routines.get("smelt").stayed(body, **o)
    except Failed as f:
        if not anyway or f.kind in ("died", "busy"):
            raise
        return f.answer or {"ok": False, "error": str(f), "kind": f.kind}


async def glean(body, area, passes=3):
    """What still lies in a field is picked up. It is walked along, for the plants hide what lies behind them, till a whole way along
    it nothing is seen any more. What cannot be got is told in `left`."""
    (x0, x1), (y0, y1), (z0, z1) = (sorted((area[i], area[i + 3])) for i in range(3))
    long, across = ((x0, x1), (z0, z1)) if x1 - x0 >= z1 - z0 else ((z0, z1), (x0, x1))
    n = -(-(long[1] - long[0] + 1) // 4)
    stops = [(long[0] + (long[1] - long[0] + 1) * (i + 0.5) / n, (across[0] + across[1] + 1) / 2) for i in range(n)]
    stops = [[a, y0, b] if long == (x0, x1) else [b, y0, a] for a, b in stops]
    # (They fly a little, and from the edge of a field they fall into the water beside or under it.)
    ours = lambda p: x0 - 3 <= p[0] <= x1 + 4 and y0 - 4 <= p[1] <= y1 + 2 and z0 - 3 <= p[2] <= z1 + 4
    got, left = {}, {}
    for _ in range(passes):
        here = (await body.state())["pos"]
        if math.dist(here, stops[-1]) < math.dist(here, stops[0]):
            stops.reverse()
        left, took = {}, 0
        for to in stops:
            await body.attempt("goto", to=to, range=1.5, walk=True)

            async def lying():
                seen = (await body.attempt("entities", range=8)).get("entities") or ()
                return {e["id"]: f"{e['item']['id']}@{e['item'].get('meta', 0)}" for e in seen if e.get("item") and ours(e["pos"])}

            there = await lying()
            if there:
                a = await body.attempt("collect", what="|".join(sorted(set(there.values()))), range=6)
                took += a.get("pickedUp") or 0
                for k, m in (a.get("gained") or {}).items():
                    got[k] = got.get(k, 0) + m
                there = await lying()
            left.update(there)
        if not left or not took:
            break
    return {"gained": got, **({"left": sorted(left.values())} if left else {})}


async def pick(body, ask, o):
    """Plant after plant by hand, and what each drops taken up before the next. The mod's `use` clicks all of them on end and gets only
    what it happens to walk through (of two plants nothing), and what falls off the edge has by then sunk under the field."""
    end = {"ok": True, "times": 0, "at": [], "gained": {}, "lost": {}}

    def add(a):
        end["times"] += a.get("times") or 0
        end["at"] += a.get("at") or []
        for what in ("gained", "lost"):
            for k, n in (a.get(what) or {}).items():
                end[what][k] = end[what].get(k, 0) + n

    a = await ask("use", **o, times=1)
    if not a.get("times"):
        return a
    while a.get("times"):
        add(a)
        body.say("picking up what fell")
        add(await body.attempt("collect", range=4, ticks=200))
        if "failed" in end or end["times"] >= 256:
            break
        # (Where some plant cannot be come to, each order would try it anew: the rest is then done in one.)
        if a.get("failed"):
            end["failed"] = a["failed"]
        a = await body.attempt("use", **o, **({} if a.get("failed") else {"times": 1}))
    seen = await glean(body, o["area"])
    add({"gained": seen["gained"]})
    return {**end, **({"left": seen["left"]} if "left" in seen else {})}


async def run(body, orders, times=1):
    answers = []
    for _ in range(times):
        for o in orders:
            o = dict(o)
            name, anyway = o.pop("order"), o.pop("anyway", False)
            body.say(name)
            # (At the Tool Station others take out what lies in it.)
            async with body.turn("tool station") if name == "mend" else contextlib.nullcontext():
                if name == "smelt" and o.pop("stay", False):
                    a = await staying(body, o, anyway)
                else:
                    ask = body.attempt if anyway else body.order
                    field = name == "use" and o.get("area") and o.get("on") and o.get("with", "hand") == "hand" and "times" not in o
                    a = await (pick(body, ask, o) if field else ask(name, **o))
                answers = (answers + [a])[-20:]
            body.got(answers=answers)
    return {}
