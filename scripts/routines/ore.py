"""One block of ore that has been seen, taken as it should be: with the best pickaxe carried, or not at all if that does not get its
drop. Lava within six blocks, or lava, water, a cave or a side nobody can see beside it: it is left, or the hole is shut again at once.
What dropped is picked up, and 'got' says what came into the bag. For the single ore in sight; for several beside a tunnel give `vein`.
(The mod's own `dig` takes what is in hand, a stone too, and its `break` and `collect` go after a drop as far as twelve blocks down, with
no eye for lava or a current: so neither is used here.) He takes it, whichever goes first:
- from a cell beside it that he can walk to; the hole is filled again;
- from one step dug for it, where it lies a block behind the wall ('step' in the answer); the step stays open;
- from up to three blocks off, if it is in the roof or high in the wall of a cave ('from'): only if all the floor its drop can come down on
  has been seen, and is level, firm and dry. That is where he goes for it, on foot, and nowhere else.
Another ore that covers it is taken before it.
'at': [x, y, z] of the ore; 'stand': the cell of the feet to take it from, beside it with the ore at the height of the head, the feet or
one lower, or right under it (two over the feet); unless told, the nearest such cell he can walk to. 'store': where to mend the pickaxe
and put things away, if it comes to that. 'spare': the uses the pickaxe is left with."""
import asyncio
import math
import re
from gtnh import Failed
from gtnh.hands import put_from

FILL = "minecraft:cobblestone|minecraft:dirt"
LIQUID = re.compile(r"lava|water|oil|fluid|quicksand|poison|sludge|acid|honey|blood", re.I)
PLANT = re.compile(r"tallgrass|foliage|flower|mushroom|sapling|vine|deadbush|double_plant|snow_layer", re.I)
LOOSE = re.compile(r"gravel|sand(?!stone)", re.I)
RUBBLE = re.compile(r"cobble|:dirt|:stone\b|pickaxe", re.I)
LAVA = 6            # nearer than so many blocks to lava no ore is taken
HOPS = 60           # so often two seconds of the way home, at the most
VAIN = 5            # so many of them that bring him no nearer, and he is held by a current
STUCK = "HE STANDS IN IT"   # (In what flows: somebody has to help him.)
DEEP = 6            # the drop comes down so far at the most
SIDES = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0))
ROUND = SIDES[:4]
REACH = [(a, h, c) for a, c in ((1, 0), (-1, 0), (0, 1), (0, -1)) for h in (0, -1, 1)] + [(0, -2, 0)]   # from the ore to the feet


add = lambda c, d: tuple(p + q for p, q in zip(c, d))
firm = lambda b: bool(b.get("id")) and not b.get("air") and not LIQUID.search(b["id"]) and not PLANT.search(b["id"])


async def look(body, cells):
    """{cell: what is known to be there}"""
    cells, out = sorted(set(cells)), {}
    for i in range(0, len(cells), 40):
        out.update(zip(cells[i:i + 40], await asyncio.gather(*(body.block(list(c)) for c in cells[i:i + 40]))))
    return out


async def lava_by(body, c):
    """The lava seen nearer to a cell than LAVA, or None."""
    return next((h["at"] for h in await body.find("~lava", radius=48, limit=200) if max(abs(p - q) for p, q in zip(h["at"], c)) < LAVA), None)


async def by_stair(body, way, at, old, store, spare):
    """The ore taken from the last cell of the way by the rules of the stair, and what covers it before it: None, or why it was left. True
    as the second: something was dug or shut there, and nothing else is to be tried."""
    take, had, r = [list(at)], {}, {}
    for turn in range(3):
        if turn:    # (He may have been at the store meanwhile. On foot: the stair itself would come back by any way, and break through.)
            a = await body.attempt("goto", to=[way[0][0] + 0.5, way[0][1], way[0][2] + 0.5], range=0.4, walk=True)
            if a.get("ok") is False:
                return f"what covered it is out, and there is no way back on foot: {a['error']}", True
        body.got(taken=None, left=None, stopped=None, raw=None, lost=None, dug=0)
        await body.run.routines.bind("stair", {"way": [list(c) for c in way], "take": [{"ore": c, "stand": list(way[-1])} for c in take], "store": store, "old": old, "spare": spare, "pocket": 0})(body)
        r = body.result
        for k, n in (r.get("raw") or {}).items():
            had[k] = had.get(k, 0) + n
        if had:
            body.got(got=had)
        if r.get("lost"):
            raise Failed(f"the ore at {r['lost'][0]} is out, and nothing of it came to hand", "other")
        if list(at) in (r.get("taken") or []):
            return None, True
        why = next((v["why"] for v in r.get("left") or [] if v["at"] == list(at)), None) or (r.get("stopped") or {}).get("why") or "it was not taken"
        first = re.search(r"another ore is in the way at \[(-?\d+), (-?\d+), (-?\d+)\]", why)
        if r.get("stopped") or not first or (first := [int(v) for v in first.groups()]) in take:
            break
        take = [first, *take]
    return why, bool(r.get("stopped") or r.get("dug") or r.get("taken"))


def floor_for(there, at):
    """Where what drops out of a roof or a high wall comes down: (the cell of the feet there, None), or (None, why it is not to be had). It
    flies off a little as it falls, so all the nine cells round that place count, and what lies round those."""
    x, y, z = at
    if not there[x, y - 1, z].get("air"):
        return None, "its drop would lie in the hole"
    low = next((h for h in range(y - 1, y - DEEP - 1, -1) if not there[x, h - 1, z].get("air")), None)
    if low is None or low > y - 2:
        return None, "the floor under it is too far down" if low is None else "no room for him where its drop comes down"
    for a in range(-2, 3):
        for b in range(-2, 3):
            inner = max(abs(a), abs(b)) < 2
            for h in range(low - 1, y + 1) if inner else (low - 1, low, low + 1):
                q = there[x + a, h, z + b]
                if LIQUID.search(q.get("id") or ""):
                    return None, f"{q['id']} where its drop comes down, at {[x + a, h, z + b]}"
                if inner and "id" not in q and h < y:
                    return None, f"nobody has seen all of the ground its drop comes down on: {[x + a, h, z + b]}"
            if inner and there[x + a, low, z + b].get("air") and not firm(there[x + a, low - 1, z + b]):
                return None, f"the ground its drop comes down on is not level, at {[x + a, low - 1, z + b]}"
    return (x, low, z), None


def dry(there, c, sure=False):
    """Whether a cell is known to be good to walk in, with nothing wet beside it; `sure`: and nothing beside it that nobody has seen."""
    return (there.get(c, {}).get("air") and there.get(add(c, (0, 1, 0)), {}).get("air") and firm(there.get(add(c, (0, -1, 0)), {}))
            and not any(LIQUID.search(there.get(add(add(c, d), (0, k, 0)), {}).get("id") or "") for d in (*ROUND, (0, 0, 0)) for k in (-1, 0, 1))
            and not (sure and any("id" not in there.get(add(add(c, d), (0, k, 0)), {}) for d in ROUND for k in (0, 1))))


def path(there, a, b, sure=False):
    """The cells from one to the other, each beside the last and at most one up or down, all of it `dry`; or None."""
    came, todo = {a: None}, [a]
    while todo:
        c = todo.pop(0)
        if c == b:
            out = []
            while c:
                out.append(c)
                c = came[c]
            return out[::-1]
        for d in ROUND:
            for h in (0, 1, -1):
                n = add(add(c, d), (0, h, 0))
                if n not in came and dry(there, n, sure) and there.get(add(max(c, n, key=lambda q: q[1]), (0, 1, 0)), {}).get("air") and (h == 0 or there.get(add(min((c, n), key=lambda q: q[1]), (0, 2, 0)), {}).get("air")):
                    came[n] = c
                    todo.append(n)
    return None


async def from_afar(body, at, there, home, spare):
    """The ore dug from a few blocks off, and its drop fetched where it came down. None, or why it was left."""
    x, y, z = at
    there.update(await look(body, [(x + a, h, z + b) for a in range(-4, 5) for b in range(-4, 5) for h in range(y - DEEP - 2, y + 2)]))
    land, why = floor_for(there, at)
    if not land:
        return why
    if LOOSE.search(there[x, y + 1, z].get("id") or ""):
        return "loose ground over it"
    for c in (add(at, d) for d in SIDES):
        if LIQUID.search(there[c].get("id") or ""):
            return f"{there[c]['id']} beside it at {list(c)}"
    if not any((t := i.get("tool") or {}) and not t.get("Broken") and t.get("TotalDurability", 0) - t.get("Damage", 0) > spare for i in (await body.state())["inventory"] if "pickaxe" in i["id"]):
        return "no pickaxe with uses left"
    if await body.count(FILL) < 4:
        return "without blocks to fill with"
    known = {c for c, b in there.items() if b.get("air")}
    # (Never under it: what the ore held back comes down there. And no further than he can still reach the far side of the hole, to shut it.)
    spots = [(x + a, h, z + b) for a in range(-3, 4) for b in range(-3, 4) for h in range(y - 5, y) if max(abs(a), abs(b)) > 1 and a * a + b * b + (y - h - 1.1) ** 2 < 14]
    spots = [c for c in spots if c in known and add(c, (0, 1, 0)) in known and path(there, c, land)]
    if lava := await lava_by(body, land):
        return f"lava too near where its drop comes down, at {lava}"
    why = "no place within reach to dig it from, with a dry way to where its drop comes down"
    for c in sorted(spots, key=lambda c: (abs(c[1] - land[1]), sum((p - q) ** 2 for p, q in zip(c, home))))[:4]:
        a = await body.attempt("goto", to=[c[0] + 0.5, c[1], c[2] + 0.5], range=0.4, walk=True, maxFall=1)
        if a.get("ok") is False:
            why = f"no way on foot to {list(c)}: {a['error']}"
            continue
        # (From there more is seen than from afar.)
        if lava := await lava_by(body, at) or await lava_by(body, land):
            return f"lava too near, at {lava}"
        there.update(await look(body, there))
        if not path(there, c, land, True):
            why = "no dry way to where its drop comes down"
            continue
        again, why = floor_for(there, at)
        if again != land:
            return why or "the ground under it is not what it was"
        had = (await body.pulse())["carries"]
        a = await body.attempt("dig", at=list(at))
        if not a.get("ok"):
            why = a["error"]
            if a.get("kind") == "busy":
                raise Failed(why, "busy", answer=a)
            if a.get("kind") == "tool":
                return why
            if not (await body.block(list(at))).get("air"):
                continue    # (Not in sight from there: from the next one.)
        body.got(**{"from": list(c)})
        return await afterwards(body, at, there, land, c, had, home)
    return why


async def shelter(body, why):
    """Not home: out of what flows, to the nearest dry cell that he gets to on foot and that is not by lava. What came of it, in words."""
    pos = (await body.pulse())["pos"]
    x, y, z = feet = tuple(int(v // 1) for v in (pos[0], pos[1] + 0.2, pos[2]))
    there = await look(body, [(x + a, y + h, z + b) for a in range(-7, 8) for b in range(-7, 8) for h in range(-4, 6)])
    lava = [h["at"] for h in await body.find("~lava", radius=16, limit=200)]
    clear = lambda c: min((max(abs(p - q) for p, q in zip(c, l)) for l in lava), default=99)
    if dry(there, feet, True) and clear(feet) >= LAVA:
        return f"{why}: he waits at {list(feet)}, where it is dry"
    spots = [c for c in there if max(abs(p - q) for p, q in zip(c, feet)) <= 6 and dry(there, c, True) and clear(c) > 2]
    # (Lava comes after him by and by: rather a cell farther from it, if there is one. Then the nearest, and each of them in another place.)
    spots.sort(key=lambda c: (clear(c) < LAVA, math.dist(c, feet)))
    tried = []
    for c in spots:
        if any(math.dist(c, t) < 2 for t in tried):
            continue
        tried.append(c)
        for _ in range(2):
            a = await body.attempt("goto", to=[c[0] + 0.5, c[1], c[2] + 0.5], range=0.4, walk=True, maxFall=3, ticks=40)
            if a.get("ok"):
                return f"{why}: he waits at {list(c)}, where it is dry" + (f", but LAVA is {clear(c)} blocks away" if clear(c) < LAVA else "")
            if a.get("kind") != "time":
                break
        if len(tried) == 4:
            break
    pos = [round(v, 1) for v in (await body.pulse())["pos"]]
    near = min(lava, key=lambda l: math.dist(l, pos), default=None)
    # (For his breath the mod sees by itself: with nothing to do he floats, and swims to air.)
    return f"{why}, nor to a dry place: {STUCK} at {pos}" + (f", lava at {near}" if near and math.dist(near, pos) < 2 * LAVA else "") + ", and wants help"


async def afterwards(body, at, there, land, c, had, home):
    """The ore is out, or going: what it held back is looked at, the hole shut if need be, and the drop fetched if the floor is still good.
    If something flows in, he does not stand there and wait for it: he goes back to where he came from."""
    async def away(why):
        # (Two seconds at a time, and the way reckoned anew: on the way the mod does not look whether lava has come across it since.)
        a, best, vain = {}, math.inf, 0
        for _ in range(HOPS):
            a = await body.attempt("goto", to=list(home), range=1, walk=True, ticks=40)
            if a.get("ok") or a.get("kind") != "time":
                break
            left = math.dist((await body.pulse())["pos"], home)
            vain = 0 if left < best - 0.5 else vain + 1
            best = min(best, left)
            if vain >= VAIN:
                return why + "; and " + await shelter(body, "a current keeps him from the way home")
        if a.get("ok"):
            return why
        return why + "; and " + await shelter(body, f"no way back on foot: {a.get('error')}")

    async def fill():
        """The hole shut from where he stands: whether that was tried. (Pushed from his cell, he is not sent back to it.)"""
        return await put_from(body, at, FILL, c, back=False)

    def left_open(why):
        """In the answer as the stair says it: the runner tells the board of a hole that stands open by this."""
        body.got(shut=False, stopped={"why": why, "at": list(at), "feet": list(c), "shut": False})

    async def close():
        """The hole filled from where he stands: (whether it is shut now, whether it was tried)."""
        tried = await fill()
        for _ in range(6):
            if (shut := firm(await body.block(list(at)))) or not tried:
                break
            await asyncio.sleep(0.1)
        return shut, tried

    async def late(why):
        """Home without the drop. What came in only now may come by the hole, which was found good and stands open: then it is shut, or told."""
        now = await look(body, [at, *beside])
        if wet := next((f"{b['id']} at {list(q)}" for q, b in now.items() if LIQUID.search(b.get("id") or "")), None):
            shut, _ = await close()
            body.got(shut=shut)
            if not shut:
                return await open_and_away(wet, why)
        return await away(why)

    async def open_and_away(bad, why):
        """He leaves a hole open. If he does not get out of what flows, that goes first: of the runner's note only the beginning is kept."""
        left_open(bad)
        out = await away(why)
        if STUCK in out:
            left_open(f"{STUCK}{out.split(STUCK, 1)[1]}; {bad}")
        return out

    beside = [add(at, d) for d in SIDES]
    open_before = {q for q in beside if there[q].get("air")}
    bad, dark = None, None
    try:
        for _ in range(16):
            now = await look(body, [at, *beside])
            bad = next((f"{b['id']} at {list(q)}" for q, b in now.items() if LIQUID.search(b.get("id") or "")), None) or next((f"a cave at {list(q)}" for q in beside if now[q].get("air") and q not in open_before), None)
            dark = next((q for q in beside if "id" not in now[q]), None)
            if bad or not dark and now[at].get("air"):
                break
            await asyncio.sleep(0.1)
    except asyncio.CancelledError:
        await body.attempt("stop")
        await fill()
        if not firm(await body.block(list(at))) and any(not firm(b) for b in (await look(body, beside)).values() if "id" not in b or LIQUID.search(b["id"])):
            left_open("called off before the hole was shut")
        raise
    if bad or dark:
        shut, tried = await close()
        body.got(shut=shut)
        if not shut:
            bad = bad or f"what is behind it at {list(dark)} cannot be seen"
            return await open_and_away(bad, f"{bad}, and the hole {'could not be shut' if tried else 'stands open: he was pushed from where he stood'}")
        if bad:
            return f"{bad} behind it: the hole is shut, and its drop is left"
    # (What falls takes its time, and so does what flows.)
    await asyncio.sleep(1)
    there = {**there, **await look(body, there)}
    again, why = floor_for(there, at)
    way = path(there, c, land, True)
    if again != land or not way:
        return await late(f"it is out, and its drop is left: {why or 'the ground there is not what it was'}")
    for q in way[1:]:   # (Cell by cell: told only of the end, the mod would choose the way itself. And looked at again before each: what flows does not wait.)
        near = await look(body, [add(add(q, d), (0, k, 0)) for d in (*ROUND, (0, 0, 0)) for k in (-1, 0, 1)])
        if not dry(near, q, True):
            return await late(f"it is out, and its drop is left: something has come in at {list(q)}")
        a = await body.attempt("goto", to=[q[0] + 0.5, q[1], q[2] + 0.5], range=0.4, walk=True, maxFall=1, ticks=100)
        if a.get("ok") is False:
            return f"it is out, and its drop is left: {a['error']}"
    for _ in range(20):
        new = {k: n - had.get(k, 0) for k, n in (await body.pulse())["carries"].items() if n > had.get(k, 0) and not RUBBLE.search(k)}
        if new:
            body.got(got=new)
            return None
        await asyncio.sleep(0.1)
    return "it is out, and nothing of it came to hand"


async def run(body, at, stand=None, store=None, spare=12):
    if len(at) != 3 or stand and tuple(s - a for s, a in zip(stand, at)) not in REACH:
        raise Failed("at: [x, y, z] of the ore; stand: a cell of the feet beside it, or two under it", "args")
    x, y, z = at = tuple(at)
    if not stand and max(abs(p - q) for p, q in zip((await body.pulse())["pos"], at)) > 24:
        raise Failed(f"too far from {list(at)}: go there first", "args")
    # (Upward as far as over the head of who stands two higher, on the floor over it: the roof cell of a corridor three high was a cave.)
    box = [(x + a, y + b, z + c) for a in range(-2, 3) for b in range(-3, 7) for c in range(-2, 3)]
    there = await look(body, box)
    if not there[at].get("id"):
        raise Failed(f"nobody has seen what is at {list(at)}", "unseen")
    if there[at].get("air") or LIQUID.search(there[at]["id"]):
        raise Failed(f"no ore is at {list(at)} any more", "missing")
    # (Before anybody sets out: here the stair would ask it only on the spot.)
    if lava := await lava_by(body, at):
        raise Failed(f"the ore at {list(at)} is left: lava too near, at {lava}", "other")
    air = {c for c, b in there.items() if b.get("air")}
    pos = (await body.pulse())["pos"]
    near = lambda c: sum((p + 0.5 - q) ** 2 for p, q in zip(c, pos))
    kind = lambda why: "tool" if "pickaxe" in why or "worn" in why or "gets the drops" in why else "other"

    def stands(c):
        below = there.get(add(c, (0, -1, 0)), {})
        return c in air and add(c, (0, 1, 0)) in air and firm(below)

    async def walk_to(c):
        a = await body.attempt("goto", to=[c[0] + 0.5, c[1], c[2] + 0.5], range=0.4, walk=True)
        return a["error"] if a.get("ok") is False else None

    why = f"no place to stand beside {list(at)}: dig a tunnel to it"
    for c in [tuple(stand)] if stand else sorted((add(at, d) for d in REACH), key=near):
        if not stands(c):
            continue
        if no := await walk_to(c):
            why = f"no way on foot to {list(c)} beside it: {no}"
            continue
        # (What is open there now is no cave to stop at: he stands in it. What opens behind the ore is.)
        no, _ = await by_stair(body, [c], at, [[*q, *q] for q in sorted(air)], store, spare)
        if no:
            raise Failed(f"the ore at {list(at)} is left: {no}", kind(no))
        return {}
    if stand:
        raise Failed(why, "unreachable")
    # One step into the wall, to a cell beside it: from a cell level with that or one higher.
    ways, cave = [], None

    def shallow(low):
        """What lies open and comes to a firm floor no more than one under that height: a gallery or a niche, and no edge or shaft."""
        out = set()
        for q in air:
            f = q
            while f in air:
                f = add(f, (0, -1, 0))
            if f[1] >= low - 2 and firm(there.get(f, {})):
                out.add(q)
        return out

    for c in (add(at, d) for d in REACH):
        if at != add(c, (0, 1, 0)) not in air and add(c, (0, 2, 0)) in air:
            cave = cave or add(c, (0, 2, 0))    # (Told if nothing comes of it: "no way on foot" to a place in there said nothing of why.)
        for d in ROUND:
            for up in (0, 1):
                s = add(add(c, d), (0, up, 0))
                new = [add(c, (0, k, 0)) for k in range(2 + up)]
                if at in new or at in (s, add(s, (0, 1, 0))) or not stands(s) or (under := there.get(add(c, (0, -1, 0)), {})).get("id") and not firm(under):
                    continue
                # (What lies open beside it already may be the gallery he comes from. Where it goes down further, it is an edge: not there.)
                own = {s, add(s, (0, 1, 0)), *new}
                known = shallow(c[1])
                if new[-1] not in air and add(new[-1], (0, 1, 0)) in air:
                    continue    # (It would be dug out of the floor of what lies over it, a cave or a gallery that others walk in.)
                if all(q in air for q in new) or any(add(q, e) in air and add(q, e) not in known or LIQUID.search(there.get(add(q, e), {}).get("id") or "") for q in new for e in SIDES if add(q, e) not in own):
                    continue
                ways.append((up, near(s), s, c, sorted(known)))
    for *_, s, c, known in sorted(ways)[:3]:
        if lava := await lava_by(body, c):
            why = f"lava too near, at {lava}"
            continue
        if no := await walk_to(s):
            why = f"no way on foot to {list(s)}, a step from it: {no}"
            continue
        body.got(step=list(c))
        no, over = await by_stair(body, [s, c], at, [[*q, *q] for q in known], store, spare)
        if not no:
            return {}
        why = f"the ore at {list(at)} is left: {no}"
        if over:
            raise Failed(why, kind(no))
    if (there[add(at, (0, -1, 0))]).get("air"):
        if not (no := await from_afar(body, at, there, pos, spare)):
            return {}
        why = f"the ore at {list(at)} is left: {no}" if not no.startswith("it is out") else f"the ore at {list(at)}: {no}"
        raise Failed(why, kind(no))
    if cave:
        why = f"the ore at {list(at)} is left: the step to it would open into what lies over it, a cave or a gallery, at {list(cave)} ({why})"
    raise Failed(why, "unreachable")
