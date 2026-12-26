"""Go and look for one kind of block or several, over ground no other scout has looked at for them, and mark where they are."""
import math

from gtnh import Failed

LOOK = 2  # (Seconds the eyes take to go round.)
STEP = 128  # (A look reaches 96 blocks each way, or as far as the server has the world about a body: then less.)
WAYS = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}

LONG = True  # (Fed first, and with food along.)


RUBBER, WOOD = "IC2:blockRubWood", "ore:logWood"


def fit(hit, veins, kind=""):
    """(What stands in a base or by it is not dug: it is no find. Nor is small ore for who wants raw ore, which only a vein gives, nor a
    rubber tree for who wants any wood: those are left to be tapped.)"""
    return not (hit.get("id") == RUBBER and WOOD in kind.split("|")) and not hit.get("built") and not (veins and str(hit.get("label")).startswith("Small "))


async def run(body, what, far=512, heading=None, pin=False, y=None, least=1, veins=False, avoid=()):
    left = [what] if isinstance(what, str) else list(what)
    way = None
    if heading:
        way = [sum(WAYS[w][i] for w in WAYS if w in heading) for i in (0, 1)]
        if way == [0, 0]:
            raise Failed("heading: north, south, east, west, or two of them", "args")
    found, many, few, looked, missed = {}, {}, {}, 0, 0  # (few: {kind: (how many, place)}, the best of those with less than `least` in sight)
    start = (await body.state())["pos"]
    view = await body.view()
    step = STEP if view is None else max(32, min(STEP, 2 * view))
    seen_from = body.memory("looked" if step == STEP else f"looked {step}")  # {kind: [[cell x, cell z], ...]}, shared by all bodies and kept

    async def look():
        for kind in list(left):
            a = await body.order("find", what=kind, radius=96, limit=1, y=y)
            hits, n = a["nearest"], a.get("count", 1)
            if hits and (least > 1 or not fit(hits[0], veins, kind)):
                # (Of so many the mod tells the nearest only.)
                every = (await body.order("find", what=kind, radius=96, limit=200, y=y))["nearest"]
                hits = [h for h in every if fit(h, veins, kind)]
                n -= len(every) - len(hits)
            if hits and n < least:
                few[kind] = max(few.get(kind, (0, None)), (n, hits[0]["at"]), key=lambda f: f[0])
            elif hits:
                await take(kind, n, hits[0]["at"], hits[0].get("label"))
        body.got(found=found, many=many, looked=looked)

    async def take(kind, n, at, label=None):
        found[kind], many[kind] = at, n
        left.remove(kind)
        if pin:
            await body.order("pin", at=at, label=(label or kind)[:40], note=f"found by {body.name}")

    await look()
    r = far // step
    cx, cz = (math.floor(start[i] / step) for i in (0, 2))
    cells = [(x, z) for x in range(cx - r, cx + r + 1) for z in range(cz - r, cz + r + 1)]
    if way:
        cells = [c for c in cells if (d := math.hypot(c[0] - cx, c[1] - cz)) and ((c[0] - cx) * way[0] + (c[1] - cz) * way[1]) / d / math.hypot(*way) > 0.9]
    # ('avoid': [[x0, z0, x1, z1], ...], where he does not go to look: an oil pool, say.)
    cells = [c for c in cells if not any(b[0] <= (c[0] + .5) * step <= b[2] and b[1] <= (c[1] + .5) * step <= b[3] for b in avoid)]
    while left:
        done = [{tuple(c) for c in seen_from.get(k, [])} for k in left]
        todo = [c for c in cells if not all(c in d for d in done)]
        if not todo:
            for k in [k for k in left if k in few]:
                await take(k, *few[k])
            body.got(found=found, many=many, looked=looked)
            if not left:
                break
            raise Failed(f"no {', '.join(left)} found within {far} blocks" + (f"; {missed} places could not be come to" if missed else ""), "unseen")
        pos = (await body.pulse())["pos"]
        # The nearest, and of those as near the ones by the start: a widening round, not a long line.
        c = min(todo, key=lambda c: math.hypot((c[0] + .5) * step - pos[0], (c[1] + .5) * step - pos[2]) + 0.5 * math.hypot((c[0] + .5) * step - start[0], (c[1] + .5) * step - start[2]))
        # Told of on setting out, so that no other goes there meanwhile.
        for k in left:
            seen_from.setdefault(k, []).append(list(c))
        body.say(f"looking for {', '.join(left)}: going to {(c[0] + .5) * step:.0f} {(c[1] + .5) * step:.0f} ({looked} places looked at)")
        try:
            a = await body.attempt("goto", to=[(c[0] + .5) * step, (c[1] + .5) * step], range=12)
            if a.get("ok") is False:
                if a["kind"] == "busy":
                    raise Failed(a["error"], "busy")
                missed += 1
            await body.sleep(LOOK, "a look round")
        except BaseException:
            for k in left:
                seen_from[k].remove(list(c))  # (Not looked at after all.)
            raise
        looked += 1
        await look()
    return {"found": found, "many": many}
