"""One block of ore that has been seen, taken as it should be: with the best pickaxe carried, or not at all if that does not get its
drop. Lava within six blocks, or lava, water, a cave or a side nobody can see beside it: it is left, or the hole is shut again at once.
What dropped is picked up, and 'got' says what came into the bag. For the single ore in sight; for several beside a tunnel give `vein`.
(The mod's own `dig` takes what is in hand, a stone too, and its `break` and `collect` go after a drop as far as twelve blocks down, with
no eye for lava or a current: so neither is used here.) He takes it, whichever goes first:
- from a cell beside it that he can walk to; the hole is filled again;
- from one step dug for it, where it lies a block behind the wall ('step' in the answer); the step stays open;
- from the cell before the wall, where it lies one over his head behind the wall: the block under it is opened ('under' in the answer), the
  drop falls into that, and it is shut again. No step is dug;
- from up to three blocks off, if it is in the roof or high in the wall of a cave ('from'): only if all the floor its drop can come down on
  has been seen, and is level, firm and dry. That is where he goes for it, on foot, and nowhere else.
Another ore that covers it is taken before it. One that lies lower than his feet, in the floor of a gallery say, is left if anything
under it or on its four sides is known to be open. What nobody has seen there is looked at once it is out: he steps down into the hole for its
drop, one block, and out again before the hole is filled, only if all of that has been seen by then and is firm.
'at': [x, y, z] of the ore; 'stand': the cell of the feet to take it from, beside it with the ore at the height of the head, the feet or
one lower, or right under it (two over the feet); unless told, the nearest such cell he can walk to. 'store': where to mend the pickaxe
and put things away, if it comes to that. 'spare': the uses the pickaxe is left with. With water or lava known within ten blocks of it, it is
left; 'near' is that distance, and only trials on a test server set it lower.
'plain': nothing is opened but the ore itself: no step, no block under it, and no other ore that covers it. Then it is left instead."""
import asyncio
import math
import re
from gtnh import Failed
from gtnh.hands import put_from

FILL = "minecraft:cobblestone|minecraft:dirt"
LIQUID = re.compile(r"lava|water|oil|fluid|quicksand|poison|sludge|acid|honey|blood", re.I)
PLANT = re.compile(r"tallgrass|foliage|flower|mushroom|sapling|vine|deadbush|double_plant|snow_layer", re.I)
LOOSE = re.compile(r"gravel|sand(?!stone)", re.I)
PLAIN = re.compile(r"stone\b|cobble|granite|basalt|andesite|diorite|deepslate|tuff|marble|:dirt|netherrack", re.I)      # (What may be opened to get at it.)
RUBBLE = re.compile(r"cobble|:dirt|:stone\b|pickaxe", re.I)
ORE = re.compile(r"ore", re.I)
NEAR = 10           # with water or lava known no more than so many blocks from it no ore is taken
LAVA = 6            # nearer than so many blocks to lava no ore is taken, whatever `near` says
WADES = 90          # so many single steps out of a current with lava near, at the most
HOPS = 60           # so often two seconds of the way home, at the most
VAIN = 5            # so many of them that bring him no nearer, and he is held by a current
HASTE = 2           # with lava coming there are but so many of them at all
AGAIN = 3           # so often a hole that he left open is tried again from his own cell, if he comes by it
STUCK = "HE STANDS IN IT"   # (In what flows: somebody has to help him.)
FALLS = 5           # ticks that he waits before he shuts a hole in a roof (the block takes eight or nine itself): its drop is out of it after thirteen at the latest
DEEP = 6            # the drop comes down so far at the most
SIDES = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0))
ROUND = SIDES[:4]
REACH = [(a, h, c) for a, c in ((1, 0), (-1, 0), (0, 1), (0, -1)) for h in (0, -1, 1)] + [(0, -2, 0)]   # from the ore to the feet


add = lambda c, d: tuple(p + q for p, q in zip(c, d))
feet_of = lambda pos: tuple(int(v // 1) for v in (pos[0], pos[1] + 0.2, pos[2]))
apart = lambda c, cells: min((max(abs(p - q) for p, q in zip(c, l)) for l in cells), default=99)
firm = lambda b: bool(b.get("id")) and not b.get("air") and not LIQUID.search(b["id"]) and not PLANT.search(b["id"])


async def look(body, cells):
    """{cell: what is known to be there}"""
    cells, out = sorted(set(cells)), {}
    for i in range(0, len(cells), 40):
        out.update(zip(cells[i:i + 40], await asyncio.gather(*(body.block(list(c)) for c in cells[i:i + 40]))))
    return out


async def round_about(body, feet, far=5):
    """{cell: what is known to be there} of what he could wade through, ring by ring from his feet, and what bounds it. (Every forty cells take
    a tick to be told of: the whole box about him would take three seconds, and lava does not wait for that.)"""
    there, ring, been = {}, [feet], {(feet[0], feet[2])}
    for _ in range(far + 1):
        there.update(await look(body, [(x, y + h, z) for x, y, z in ring for h in (-2, -1, 0, 1, 2)]))
        new = {}
        for x, y, z in ring:
            for h in (0, 1, -1):    # (The height he would have there.)
                if not firm(there[x, y + h, z]) and "id" in there[x, y + h, z] and not firm(there[x, y + h + 1, z]) and firm(there[x, y + h - 1, z]):
                    for a, _, b in ROUND:
                        if (x + a, z + b) not in been:
                            been.add((x + a, z + b))
                            new[x + a, y + h, z + b] = 1
                    break
        ring = list(new)
        if not ring:
            break
    return there


async def lava_by(body, c):
    """The lava seen nearer to a cell than LAVA, or None."""
    return next((h["at"] for h in await body.find("~lava", radius=48, limit=200) if max(abs(p - q) for p, q in zip(h["at"], c)) < LAVA), None)


async def flows_by(body, c, near):
    """The water or lava seen no more than `near` blocks from a cell, in words, or None. (Asked for each by itself: of a pond so much may be seen
    that the lava behind it would not be told of.)"""
    if near <= 0:
        return None
    far = min(96, near + 2 + math.ceil(math.dist((await body.pulse())["pos"], c)))
    for what in "lava", "water":
        for h in await body.find("~" + what, radius=far, limit=200):
            if max(abs(p - q) for p, q in zip(h["at"], c)) <= near and not re.search("lil", h.get("id") or "", re.I):
                return f"{what} {max(abs(p - q) for p, q in zip(h['at'], c))} blocks from it, at {h['at']}"
    return None


async def by_stair(body, way, at, old, store, spare, plain=False):
    """The ore taken from the last cell of the way by the rules of the stair, and what covers it before it: None, or why it was left. True
    as the second: something was dug or shut there, and nothing else is to be tried."""
    take, had, r = [list(at)], {}, {}
    for turn in range(1 if plain else 3):
        if turn:    # (He may have been at the store meanwhile. On foot: the stair itself would come back by any way, and break through.)
            a = await body.attempt("goto", to=[way[0][0] + 0.5, way[0][1], way[0][2] + 0.5], range=0.4, walk=True)
            if a.get("ok") is False:
                return f"what covered it is out, and there is no way back on foot: {a['error']}", True
        body.got(taken=None, left=None, stopped=None, raw=None, lost=None, dug=0)
        carried = (await body.pulse())["carries"]
        dig = body.run.routines.bind("stair", {"way": [list(c) for c in way], "take": [{"ore": c, "stand": list(way[-1])} for c in take], "store": store, "old": old, "spare": spare, "pocket": 0})
        try:
            await dig(body)
        except Failed as f:
            # (Seen at 264 40 547: the ore was out and its drop in the bag, but no way led into the hole, and the answer knew nothing of either.)
            if f.kind in ("died", "busy") or ORE.search((now := await body.block(list(at))).get("name") or now.get("id") or ""):
                raise
            for k, n in (await body.pulse())["carries"].items():
                if n > carried.get(k, 0) and not RUBBLE.search(k):
                    had[k] = had.get(k, 0) + n - carried.get(k, 0)
            shut = firm(now)
            body.got(shut=shut, **({"got": had, "taken": [list(at)]} if had else {}))
            raise Failed(f"the ore at {list(at)} is out, {'he has its drop' if had else 'and its drop is not in the bag'}, and the hole {'is shut' if shut else 'STANDS OPEN'}; then: {f.why}", f.kind, answer=f.answer) from f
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


def braced(there, c, land):
    """Whether a wall is at his back in that cell, seen from where the drop comes down: what runs out of the hole falls there and spreads, and
    would push him that way."""
    a, b = c[0] - land[0], c[2] - land[2]
    backs = [d for d, on in (((1 if a > 0 else -1, 0, 0), abs(a) >= abs(b)), ((0, 0, 1 if b > 0 else -1), abs(b) >= abs(a))) if on]
    return all(firm(there.get(add(c, d), {})) for d in backs)


async def from_afar(body, at, there, home, spare, near=NEAR):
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
    for c in sorted(spots, key=lambda c: (abs(c[1] - land[1]), not braced(there, c, land), sum((p - q) ** 2 for p, q in zip(c, home))))[:4]:
        a = await body.attempt("goto", to=[c[0] + 0.5, c[1], c[2] + 0.5], range=0.4, walk=True, maxFall=1)
        if a.get("ok") is False:
            why = f"no way on foot to {list(c)}: {a['error']}"
            continue
        # (From there more is seen than from afar.)
        if lava := await lava_by(body, at) or await lava_by(body, land):
            return f"lava too near, at {lava}"
        if wet := await flows_by(body, at, near):
            return wet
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
        # (Shut again before anybody looks what it held back: his eyes come to a new hole only twice a second, a block takes seven ticks, and a
        # current has taken him along by then. But not before the drop is out of the hole: it hops up first, and is out after eight to thirteen
        # ticks. A block that closes round it sends it up into the rock, and it is lost. Shut at about the fourteenth, nothing has come to
        # his feet: water takes five ticks a cell, so it is one cell under the hole by then and dries up, and lava is slower. The mod counts the ticks, not a clock here: a
        # slow server is slow with the drop too.)
        try:
            await body.attempt("hold", ticks=FALLS)
            await put_from(body, at, FILL, c, back=False)
        except asyncio.CancelledError:
            await body.attempt("stop")
            if not firm(await body.block(list(at))):
                await put_from(body, at, FILL, c, back=False)
                if not firm(await body.block(list(at))):
                    body.got(shut=False, stopped={"why": "called off before the hole was shut", "at": list(at), "feet": list(c), "shut": False})
            raise
        body.got(**{"from": list(c)})
        return await in_the_bag(body, had, await afterwards(body, at, there, land, c, had, home))
    return why


async def in_the_bag(body, had, why):
    """The last thing before the answer: whether what the ore dropped has come into the bag after all, a current may have brought it. Then it is
    told as had. None if that is all there is to say: the hole is shut, and he is where he came from; else why, with that in it."""
    if not why or " is out, and " not in why:
        return why
    new = {k: n - had.get(k, 0) for k, n in (await body.pulse())["carries"].items() if n > had.get(k, 0) and not RUBBLE.search(k)}
    if not new:
        return why
    body.got(got=new)
    if body.result.get("shut") and not body.result.get("stopped") and "; and " not in why:
        return None
    return re.sub(r"its drop is left (at \[[^]]*\]|behind it)|nothing of it came to hand", "he has its drop", why)


def between(a, b):
    """Every cell of the box that two cells span: where the mod may lead him from one to the other."""
    r = [range(min(p, q), max(p, q) + 1) for p, q in zip(a, b)]
    return [(x, y, z) for x in r[0] for y in r[1] for z in r[2]]


def current(there, c):
    """Which way the water in that cell pushes, as the game has it: towards the sides where it stands lower. (A length of one, or none.)"""
    level = lambda q: None if "water" not in (there.get(q, {}).get("id") or "") else 0 if (m := there[q].get("meta") or 0) >= 8 else m
    here, x, z = level(c), 0, 0
    if here is None:
        return 0, 0
    for a, _, b in ROUND:
        n, low = level(add(c, (a, 0, b))), level(add(c, (a, -1, b)))
        fall = n - here if n is not None else low + 8 - here if low is not None and not firm(there.get(add(c, (a, 0, b)), {})) else 0
        x, z = x + a * fall, z + b * fall
    far = math.hypot(x, z)
    return (x / far, z / far) if far else (0, 0)


def wade(there, a, lava):
    """({cell: how many steps off}, {cell: the one before it}) of all he gets to on foot, through water too, but not past lava: no cell that
    touches it, unless he comes from one that lies as near."""
    soft = lambda c: (b := there.get(c, {})).get("air") or "water" in (b.get("id") or "")
    steps, came, todo = {a: 0}, {}, [a]
    for c in todo:
        for d in ROUND:
            for h in (0, 1, -1):
                n = add(add(c, d), (0, h, 0))
                over = add(min(c, n, key=lambda q: q[1]), (0, 2, 0))
                if n in steps or not (soft(n) and soft(add(n, (0, 1, 0))) and (h == 0 or soft(over))):
                    continue
                under = there.get(add(n, (0, -1, 0)), {})
                if (firm(under) or "water" in (under.get("id") or "")) and (apart(n, lava) > 1 or apart(n, lava) > apart(c, lava)):
                    steps[n], came[n] = steps[c] + 1, c
                    todo.append(n)
    return steps, came


async def lava_near(body, source=None):
    """Where he has seen lava about him; `source`: an open hole that it comes out of counts too."""
    return [tuple(h["at"]) for h in await body.find("~lava", radius=16, limit=200)] + ([tuple(source)] if source else [])


def swims(there, c):
    """Whether what flows is in that cell itself, at the feet or the head."""
    return any(LIQUID.search(there.get(add(c, (0, k, 0)), {}).get("id") or "") for k in (0, 1))


async def wade_out(body, source):
    """He is in the wet, and lava is near: a little at a time, away from the lava, across the current or with it, till he is dry or the lava is
    far. There is no giving up before that: he would stand still in it and be taken to the lava, or that to him."""
    idle, far, vain = 0, 3, {}
    seen = lambda pos, far: asyncio.gather(round_about(body, feet_of(pos), far), lava_near(body, source))
    pos = (await body.pulse())["pos"]
    first = seen(pos, far)
    if source and (off := math.hypot(pos[0] - source[0] - 0.5, pos[2] - source[2] - 0.5)) > 0.5:
        # (Off from under the hole before anything is looked at: that takes half a second, and the current does not wait.)
        to = [pos[i] + 2 * (pos[i] - source[i] - 0.5) / off for i in (0, 2)]
        _, (there, lava) = await asyncio.gather(body.attempt("goto", to=[to[0], pos[1], to[1]], range=0.4, walk=True, maxFall=1, ticks=10), first)
        pos = (await body.pulse())["pos"]
    else:
        there, lava = await first
    for _ in range(WADES):
        feet, burning = feet_of(pos), lava + under_it(there, source)
        here = apart(feet, burning)
        if here >= LAVA + 2 or not swims(there, feet) and (here > 2 or idle > 9) or idle > 40:
            return
        c, last = way_out(there, pos, burning, vain), pos
        if c and c != feet:
            # (He looks about while he goes, and not between two steps: the current would have him for as long.)
            _, (there, lava) = await asyncio.gather(body.attempt("goto", to=[c[0] + 0.5, c[1], c[2] + 0.5], range=0.3, walk=True, maxFall=3, ticks=12), seen(pos, far))
        else:
            idle += 1       # (Nowhere better just now. The next look may show it.)
            await asyncio.sleep(0.2)
            there, lava = await seen(pos, far)
        pos, far = (await body.pulse())["pos"], 5
        if c:
            vain = {**vain, c: vain.get(c, 0) + 1} if math.dist(pos, last) < 0.2 else {}


def way_out(there, pos, lava, vain):
    """The cell to make for, or None if nobody has seen any. For each about him it is reckoned where he would come by going straight for it with
    the current pushing: in water that takes him along about as fast as he walks. The best keeps him farthest from the lava, which comes nearer
    meanwhile, and ends dry if it can."""
    feet, best = feet_of(pos), None
    soft = lambda c: (b := there.get(c, {})).get("air") or "water" in (b.get("id") or "")
    hot = sorted(lava, key=lambda l: math.dist(l, feet))[:12]
    gap = lambda x, z: min((math.hypot(max(l[0] - x, x - l[0] - 1, 0), max(l[2] - z, z - l[2] - 1, 0)) for l in hot), default=99)
    push = {}
    for a in range(-4, 5):
        for b in range(-4, 5):
            goal = next((q for h in (0, -1, 1) if soft(q := add(feet, (a, h, b))) and soft(add(q, (0, 1, 0))) and not soft(add(q, (0, -1, 0)))), None)
            if not goal or goal in lava:
                continue
            x, z, y, least = pos[0], pos[2], feet[1], 99
            for turn in range(1, 25):       # (Two ticks each.)
                c = (math.floor(x), y, math.floor(z))
                if c not in push:
                    push[c] = current(there, c)
                wet = "water" in (there.get(c, {}).get("id") or "")
                dx, dz = goal[0] + 0.5 - x, goal[2] + 0.5 - z
                off, pace = math.hypot(dx, dz), 0.14 if wet else 0.4
                step = min(1, pace / off) if off else 0
                for nx, nz in (x + dx * step + push[c][0] * 0.14, z), (None, z + dz * step + push[c][1] * 0.14):
                    q = (math.floor(x if nx is None else nx), y, math.floor(nz))
                    n = q if soft(q) and soft(add(q, (0, 1, 0))) else add(q, (0, 1, 0)) if (q[0], q[2]) == (goal[0], goal[2]) and goal[1] > y else None
                    if n:
                        x, z, y = x if nx is None else nx, nz, n[1]
                        while not firm(there.get((n[0], y - 1, n[2]), {})) and (n[0], y - 1, n[2]) in there:
                            y -= 1
                least = min(least, gap(x, z) - turn / 15)
            end = (math.floor(x), y, math.floor(z))
            rank = (min(least, 1.5) * 4 + min(gap(x, z), LAVA + 2) + 3 * bool(dry(there, end)) - vain.get(goal, 0), -abs(a) - abs(b))
            if best is None or rank > best[0]:
                best = rank, goal
    return best and best[1]


def under_it(there, source):
    """What comes out of an open hole comes straight down, to the floor under it: all that way counts as lava, also before it is there."""
    out, q = [], add(source, (0, -1, 0)) if source else None
    while q and "id" in there.get(q, {}) and not firm(there[q]):
        out.append(q)
        q = add(q, (0, -1, 0))
    return out


async def shelter(body, why, source=None):
    """Not home: out of what flows, to a dry cell that he gets to on foot and that is not by lava. What came of it, in words. `source`: the
    open hole that lava comes out of."""
    tried, before, waded = [], None, 0
    for _ in range(12):
        x, y, z = feet = feet_of((await body.pulse())["pos"])
        about, lava = await asyncio.gather(look(body, [feet, add(feet, (0, 1, 0))]), lava_near(body, source))
        if waded < 2 and swims(about, feet) and apart(feet, lava) < LAVA + 2:
            waded += 1
            await wade_out(body, source)
            continue
        there = await look(body, [(x + a, y + h, z + b) for a in range(-7, 8) for b in range(-7, 8) for h in range(-4, 6)])
        lava = await lava_near(body, source)
        lava += under_it(there, source)
        here = apart(feet, lava)
        floor = min((l[1] for l in lava), default=0)
        at_rest = dry(there, feet, True)
        if at_rest and here >= LAVA:
            return f"{why}: he waits at {list(feet)}, where it is dry"
        steps, came = wade(there, feet, lava)
        spots = [c for c in there if max(abs(p - q) for p, q in zip(c, feet)) <= 6 and dry(there, c, True) and apart(c, lava) > 2 and all(math.dist(c, t) >= 2 for t in tried)]
        if lava:    # (It comes after him by and by. Never past it, unless there is no other way out of the wet.)
            spots = [c for c in spots if c in steps] or [c for c in spots if not at_rest]
        # (On a level it runs three cells, but down a step it begins anew: first of all four off and no lower than it is. Then as far as there
        # is, and then the nearest.)
        reached = lambda c: apart(c, lava) < 4 or c[1] < floor
        spots.sort(key=lambda c: (reached(c), -min(apart(c, lava), LAVA), c[1] < floor, steps.get(c, 99), math.dist(c, feet)))
        if at_rest and here > 2 and (not spots or (reached(spots[0]), -apart(spots[0], lava)) >= (reached(feet), -here)):
            if before == (feet, here):
                return f"{why}: he waits at {list(feet)}, where it is dry, but LAVA is {here} blocks away"
            before = feet, here     # (No better place now. A little later it may have come nearer.)
            await asyncio.sleep(1.5)
            continue
        if not spots or len(tried) == 4:
            break
        c = goal = spots[0]
        if lava and goal in steps:
            # (The mod goes the shortest way, by lava too: so as far at once as there is none beside any way there, else a single cell.)
            way = [goal]
            while way[-1] in came:
                way.append(came[way[-1]])
            c = next((q for q in way[:-2] if all(apart(e, lava) > 1 for e in between(feet, q))), way[-2] if len(way) > 1 else goal)
        for _ in range(2):
            a = await body.attempt("goto", to=[c[0] + 0.5, c[1], c[2] + 0.5], range=0.4, walk=True, maxFall=3, ticks=40)
            if a.get("ok") or a.get("kind") != "time" or lava:  # (With lava about, the place is chosen anew.)
                break
        if not a.get("ok"):
            tried.append(goal)
    feet = feet_of((await body.pulse())["pos"])
    if apart(feet, lava) > 2 and dry(await look(body, [add(feet, (a, h, b)) for a in (-1, 0, 1) for b in (-1, 0, 1) for h in (-1, 0, 1)]), feet, True):
        return f"{why}: he waits at {list(feet)}, where it is dry" + (f", but LAVA is {apart(feet, lava)} blocks away" if apart(feet, lava) < LAVA else "")
    pos = [round(v, 1) for v in (await body.pulse())["pos"]]
    near = min(await lava_near(body), key=lambda l: math.dist(l, pos), default=None)
    # (For his breath the mod sees by itself: with nothing to do he floats, and swims to air.)
    return f"{why}, nor to a dry place: {STUCK} at {pos}" + (f", lava at {list(near)}" if near and math.dist(near, pos) < 2 * LAVA else "") + ", and wants help"


async def one_over(body, at, there, c, home, spare, near=NEAR):
    """The ore one over his head, behind the wall he stands before, taken through the block under it. (None or why it was left; whether anything
    was dug.) That one block shuts all of it again, right before his face."""
    v = add(at, (0, -1, 0))
    # (From here more is known than from where he came.)
    there = {**there, **await look(body, there)}
    if lava := await lava_by(body, at):
        return f"lava too near, at {lava}", False
    if wet := await flows_by(body, at, near):
        return wet, False
    if there[at].get("air") or not there[at].get("id"):
        return "it is not there any more", False
    if LOOSE.search(there[add(at, (0, 1, 0))].get("id") or ""):
        return "loose ground over it", False
    if not PLAIN.search(there[v].get("id") or "") or ORE.search(there[v]["id"]):
        return f"under it is {there[v].get('id') or 'what nobody has seen'}", False
    for q in (add(o, d) for o in (at, v) for d in SIDES):
        if LIQUID.search(there[q].get("id") or ""):
            return f"{there[q]['id']} beside it at {list(q)}", False
        if there[q].get("air") and q != add(c, (0, 1, 0)):
            return f"a cave or a gallery beside it at {list(q)}", False
    picks = [i for i in (await body.state())["inventory"] if "pickaxe" in i["id"] and (t := i.get("tool") or {}) and not t.get("Broken") and t.get("TotalDurability", 0) - t.get("Damage", 0) > spare + 1]
    if not picks:
        return "no pickaxe with uses left", False
    if await body.count(FILL) < 4:
        return "without blocks to fill with", False
    # (What lies over the ore nobody can know from here. If it is gravel, it comes down inside the wall and fills the hole, not on his head: so
    # it is never the block over his own cell that is opened. That was tried, at 261 40 560, and it threw her out of her cell.)
    # (Close up to the wall: from the middle of his cell the eyes come under the rim, and do not see what lies over the ore.)
    await body.attempt("walk", to=[c[0] + 0.5 + 0.19 * (at[0] - c[0]), c[2] + 0.5 + 0.19 * (at[2] - c[2])], range=0.05, ticks=20)
    had = (await body.pulse())["carries"]
    await body.attempt("equip", what=f"{picks[0]['id']}@{picks[0]['meta']}" if "meta" in picks[0] else picks[0]["id"])
    try:
        a = await body.attempt("dig", at=list(v))
        if not a.get("ok") and not (await body.block(list(v))).get("air"):
            return a["error"], False
        body.got(under=list(v))
        if why := await afterwards(body, v, there, None, c, had, home):
            return why, True
        there = {**there, v: {"id": "minecraft:air", "air": True}}
        a = await body.attempt("dig", at=list(at))
        if not a.get("ok") and not (await body.block(list(at))).get("air"):
            why = ("the pickaxe is too weak: " if "would take" in a["error"] else "") + a["error"]
        elif why := await afterwards(body, v, there, None, c, had, home, more=(at,)):
            return why, True
    except asyncio.CancelledError:
        await body.attempt("stop")
        if not firm(await body.block(list(v))):
            await put_from(body, v, FILL, c, back=False)
            if not firm(await body.block(list(v))):
                body.got(shut=False, stopped={"why": "called off before the hole was shut", "at": list(v), "feet": list(c), "shut": False})
        raise
    round_ = [q for q in dict.fromkeys(add(o, d) for o in (at, v) for d in SIDES) if q != add(c, (0, 1, 0))]     # (with the two themselves)

    async def wet():
        return any(LIQUID.search(b.get("id") or "") for b in (await look(body, round_)).values())

    new = {}
    for _ in range(0 if why else 20):
        # (Gravel over the ore may have been all that held something back: it comes down now, and that after it.)
        if await wet():
            break
        if new := {k: n - had.get(k, 0) for k, n in (await body.pulse())["carries"].items() if n > had.get(k, 0) and not RUBBLE.search(k)}:
            body.got(got=new)
            break
        await asyncio.sleep(0.1)
    for _ in range(3):
        # (It may be full of gravel that came down after the ore: then it is shut already, or will be in a moment.)
        if firm(await body.block(list(v))):
            break
        if await wet():
            # (As with any hole that something comes out of: shut, or told as open, and he goes.)
            flows = await afterwards(body, v, there, None, c, had, home, more=(at,))
            if flows and not (new and firm(await body.block(list(v)))):     # (With the drop in the bag and the hole shut, all is well.)
                return (why + "; " + flows if why else await in_the_bag(body, had, flows)), True
            break
        await put_from(body, v, FILL, c, back=not await lava_by(body, v))
        await asyncio.sleep(0.2)
    body.got(shut=firm(await body.block(list(v))))      # (Nothing flows in: if it stands open, that is a niche, no more.)
    return why or (None if new else await in_the_bag(body, had, "it is out, and nothing of it came to hand")), True


async def afterwards(body, at, there, land, c, had, home, more=()):
    """The ore is out, or going: what it held back is looked at, the hole shut if need be, and the drop fetched if the floor is still good.
    If something flows in, he does not stand there and wait for it: he goes back to where he came from. Without `land` it is looked at, and
    shut if need be, no more: None if all is well. `more`: cells behind `at` that are open too, and are shut off with it."""
    async def away(why, tried=None):
        """Home, or to where it is dry. `tried`: the hole is open and ought to be shut (and whether that was just tried from his cell)."""
        # (Two seconds at a time, and the way reckoned anew: on the way the mod does not look whether lava has come across it since.)
        open_, again = tried is not None, 0
        a, best, vain = {}, math.inf, 0
        for turn in range(HOPS):
            lava = await lava_near(body)
            hot = apart(at, lava) < LAVA or apart(home, lava) < LAVA
            feet = feet_of((await body.pulse())["pos"])
            # (What pushed him off may let him come by his cell again: then the hole is tried once more, but not with lava at his side.)
            if open_ and again < AGAIN and not (tried and not turn) and feet == tuple(c) and apart(feet, lava) > 1:
                again += 1
                if (await close())[0]:
                    open_ = False
                    body.got(shut=True, stopped=None)
                    why += "; a little later it was shut after all"
                # (That took a second or two.)
                lava, feet = await lava_near(body), feet_of((await body.pulse())["pos"])
            source = at if open_ and hot else None
            # (Under the open hole is no way home: the mod knows nothing of what is about to come down there.)
            under = source and any(max(abs(q[0] - at[0]), abs(q[2] - at[2])) < 2 for q in between(feet, feet_of(home)))
            if hot and (turn >= HASTE or apart(feet, lava) <= 2 or under):
                return why + "; and " + await shelter(body, "with lava coming he does not go on trying for the way home", source)
            a = await body.attempt("goto", to=list(home), range=1, walk=True, ticks=40)
            if a.get("ok") or a.get("kind") != "time":
                break
            left = math.dist((await body.pulse())["pos"], home)
            vain = 0 if left < best - 0.5 else vain + 1
            best = min(best, left)
            if vain >= VAIN:
                return why + "; and " + await shelter(body, "a current keeps him from the way home", source)
        lava = await lava_near(body)
        source = at if open_ and apart(at, lava) < LAVA else None
        if a.get("ok"):
            # (Three steps from where lava comes down is no place to wait.)
            return why if not open_ or apart(home, lava) >= LAVA else why + "; and " + await shelter(body, "lava is by the place he came from", source)
        return why + "; and " + await shelter(body, f"no way back on foot: {a.get('error')}", source)

    async def fill(back=False):
        """The hole shut from where he stands: whether that was tried. (Pushed from his cell, he is not sent back to it: but for `back`.)"""
        return await put_from(body, at, FILL, c, back=back)

    def left_open(why):
        """In the answer as the stair says it: the runner tells the board of a hole that stands open by this."""
        body.got(shut=False, stopped={"why": why, "at": list(at), "feet": list(c), "shut": False})

    async def close(back=False):
        """The hole filled from where he stands: (whether it is shut now, whether it was tried)."""
        for turn in range(3):
            # (Gravel on its way down is in the way of a block, and lies in the hole itself a moment later, or is past. So it is tried again
            # while he stands in his cell. But what the gravel held back comes after it: that is looked for before each new try. Lava at his
            # side is no more waited for, and where anything flows by now he does not step back.)
            if turn:
                lava = await lava_near(body)
                if min(apart(c, lava), apart(add(c, (0, 1, 0)), lava)) <= 1:
                    break
                if back:
                    back = apart(at, lava) >= LAVA and not any(LIQUID.search(b.get("id") or "") for b in (await look(body, [at, *more, *beside])).values())
            tried = await fill(back)
            for _ in range(6):
                if (shut := firm(await body.block(list(at)))) or not tried:
                    break
                await asyncio.sleep(0.1)
            if shut or not tried:
                break
        return shut, tried

    async def late(why):
        """Home, without the drop unless he has it by now. What came in only now may come by the hole, which was found good and stands open: then it is shut, or told."""
        now = await look(body, [at, *beside])
        if new := await came():
            why = re.sub(r"and its drop is left at \[[^]]*\]", "and he has its drop", why)
        if not firm(now[at]) and (wet := next((f"{b['id']} at {list(q)}" for q, b in now.items() if LIQUID.search(b.get("id") or "")), None)):
            shut, tried = await close()
            body.got(shut=shut)
            if not shut:
                return await open_and_away(wet, why, tried)
        out = await away(why)
        if STUCK in out:
            # (By the hole nothing comes, but it goes first here too.)
            body.got(stopped={"why": STUCK + out.split(STUCK, 1)[1], "at": list(at), "feet": list(c), "shut": firm(await body.block(list(at)))})
        elif new and out == why:
            return None     # (Home, and with it.)
        return out

    async def open_and_away(bad, why, tried):
        """He leaves a hole open. If he does not get out of what flows, that goes first: of the runner's note only the beginning is kept."""
        left_open(bad)
        out = await away(why, tried)
        if STUCK in out and body.result.get("shut"):
            body.got(stopped={"why": STUCK + out.split(STUCK, 1)[1], "at": list(at), "feet": list(c), "shut": True})
        elif STUCK in out:
            left_open(f"{STUCK}{out.split(STUCK, 1)[1]}; {bad}")
        return out

    async def came():
        """What has come into his bag since, the drop: it is told, and nothing of it is left behind then."""
        new = {k: n - had.get(k, 0) for k, n in (await body.pulse())["carries"].items() if n > had.get(k, 0) and not RUBBLE.search(k)}
        if new:
            body.got(got=new)
        return new

    beside = [q for q in dict.fromkeys(add(o, d) for o in (at, *more) for d in SIDES) if q not in (at, *more)]
    open_before = {q for q in beside if there[q].get("air")}
    bad, dark, closed = None, None, False
    try:
        for _ in range(8 if land else 0):       # (What he put in is told as it was for some looks yet.)
            if closed := firm(await body.block(list(at))):
                body.got(shut=True)
                break
            await asyncio.sleep(0.1)
        for _ in range(0 if closed else 16):
            now = await look(body, [at, *more, *beside])
            bad = next((f"{b['id']} at {list(q)}" for q, b in now.items() if LIQUID.search(b.get("id") or "")), None) or next((f"a cave at {list(q)}" for q in beside if now[q].get("air") and q not in open_before), None)
            dark = next((q for q in beside if "id" not in now[q]), None)
            if bad or not dark and all(now[q].get("air") for q in (at, *more)) or more and LOOSE.search(now[at].get("id") or ""):
                break
            await asyncio.sleep(0.1)
    except asyncio.CancelledError:
        await body.attempt("stop")
        await fill()
        if not firm(await body.block(list(at))) and any(not firm(b) for b in (await look(body, beside)).values() if "id" not in b or LIQUID.search(b["id"])):
            left_open("called off before the hole was shut")
        raise
    if bad or dark:
        left = f"the ore is out, and its drop is left at {list(land)}" if land else "the ore is out, and its drop is left behind it" if more else "the ore stands"
        # (Struck aside by gravel, he may step back into his cell. Not where anything flows: a current brings him anywhere.)
        flows = any(LIQUID.search(b.get("id") or "") for b in now.values()) or not bad or await lava_by(body, at)
        shut, tried = await close(back=not flows)
        body.got(shut=shut)
        if not shut:
            bad = bad or f"what is behind it at {list(dark)} cannot be seen"
            return await open_and_away(bad, f"{bad}, and the hole {'could not be shut' if tried else 'stands open: he was pushed from where he stood'}; {left}", tried)
        if bad:
            if more and await came():
                return None     # (Shut, and the drop is in the bag: all is well.)
            return f"{bad} behind it: the hole is shut, and {left}"
        if not land and not more:
            return f"what is behind it at {list(dark)} cannot be seen: the hole is shut, and {left}"
    if not land:
        return None
    # (What falls takes its time, and so does what flows.)
    await asyncio.sleep(1)
    there = {**there, **await look(body, there)}
    again, why = floor_for(there, at)
    way = path(there, c, land, True)
    if again != land or not way:
        return await late(f"it is out, and its drop is left at {list(land)}: {why or 'the ground there is not what it was'}")
    for q in way[1:]:   # (Cell by cell: told only of the end, the mod would choose the way itself. And looked at again before each: what flows does not wait.)
        near = await look(body, [add(add(q, d), (0, k, 0)) for d in (*ROUND, (0, 0, 0)) for k in (-1, 0, 1)])
        if not dry(near, q, True):
            return await late(f"it is out, and its drop is left at {list(land)}: something has come in at {list(q)}")
        a = await body.attempt("goto", to=[q[0] + 0.5, q[1], q[2] + 0.5], range=0.4, walk=True, maxFall=1, ticks=100)
        if a.get("ok") is False:
            return await late(f"it is out, and its drop is left at {list(land)}: {a['error']}")
    for _ in range(20):
        if await came():
            return None
        await asyncio.sleep(0.1)
    return "it is out, and nothing of it came to hand"


async def run(body, at, stand=None, store=None, spare=12, near=NEAR, plain=False):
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
    if wet := await flows_by(body, at, near):
        raise Failed(f"the ore at {list(at)} is left: {wet}", "other")
    air = {c for c, b in there.items() if b.get("air")}
    pos = (await body.pulse())["pos"]
    off = lambda c: sum((p + 0.5 - q) ** 2 for p, q in zip(c, pos))
    kind = lambda why: "tool" if "pickaxe" in why or "worn" in why or "gets the drops" in why else "other"

    async def pit(c):
        """Why an ore that lies lower than the feet in that cell is not taken from there, or None. What drops lies in the hole, and he goes in for it.
        Only what is known counts here; what nobody has seen the stair looks at when the ore is out, and shuts the hole if it is not firm."""
        if c[1] <= y:
            return None
        for q, b in (await look(body, [add(at, d) for d in SIDES if d[1] < 1])).items():
            if not firm(b) and "id" in b:
                return f"it lies lower than his feet, and {list(q)} beside or under it is open"
        return None

    def stands(c):
        below = there.get(add(c, (0, -1, 0)), {})
        return c in air and add(c, (0, 1, 0)) in air and firm(below)

    async def walk_to(c):
        a = await body.attempt("goto", to=[c[0] + 0.5, c[1], c[2] + 0.5], range=0.4, walk=True)
        if a.get("ok") is False:
            return a["error"]
        # (From there more is seen than from afar.)
        if wet := await flows_by(body, at, near):
            raise Failed(f"the ore at {list(at)} is left: {wet}", "other")

    why = f"no place to stand beside {list(at)}: dig a tunnel to it"
    for c in [tuple(stand)] if stand else sorted((add(at, d) for d in REACH), key=off):
        if not stands(c):
            continue
        if no := await walk_to(c):
            why = f"no way on foot to {list(c)} beside it: {no}"
            continue
        if no := await pit(c):
            why = f"the ore at {list(at)} is left: {no}"
            continue
        # (What is open there now is no cave to stop at: he stands in it. What opens behind the ore is.)
        no, _ = await by_stair(body, [c], at, [[*q, *q] for q in sorted(air)], store, spare, plain)
        if no:
            raise Failed(f"the ore at {list(at)} is left: {no}", kind(no))
        return {}
    if stand or plain:
        raise Failed(why, "unreachable")
    for c in sorted((add(at, (a, -2, b)) for a, _, b in ROUND), key=off):
        if not stands(c) or there[add(at, (0, -1, 0))].get("air") or await lava_by(body, c):
            continue
        if no := await walk_to(c):
            why = f"no way on foot to {list(c)}, before the wall under it: {no}"
            continue
        no, over = await one_over(body, at, there, c, pos, spare, near)
        if not no:
            return {}
        why = f"the ore at {list(at)} is left: {no}" if " is out, and " not in no else f"the ore at {list(at)}: {no}"
        if over:
            if STUCK in no:
                why = f"{STUCK}{no.split(STUCK, 1)[1]}; {why.split(STUCK, 1)[0].rstrip(' :')}"
            raise Failed(why, kind(no))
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
                ways.append((up, off(s), s, c, sorted(known)))
    for *_, s, c, known in sorted(ways)[:3]:
        if lava := await lava_by(body, c):
            why = f"lava too near, at {lava}"
            continue
        if no := await walk_to(s):
            why = f"no way on foot to {list(s)}, a step from it: {no}"
            continue
        if no := await pit(c):
            why = f"the ore at {list(at)} is left: {no}"
            continue
        body.got(step=list(c))
        no, over = await by_stair(body, [s, c], at, [[*q, *q] for q in known], store, spare)
        if not no:
            return {}
        why = f"the ore at {list(at)} is left: {no}"
        if over:
            raise Failed(why, kind(no))
    if (there[add(at, (0, -1, 0))]).get("air"):
        if not (no := await from_afar(body, at, there, pos, spare, near)):
            return {}
        why = f"the ore at {list(at)} is left: {no}" if " is out, and " not in no else f"the ore at {list(at)}: {no}"
        if STUCK in no:     # (That goes first: of long words only the beginning is kept.)
            why = f"{STUCK}{no.split(STUCK, 1)[1]}; {why.split(STUCK, 1)[0].rstrip(' :')}"
        raise Failed(why, kind(no))
    if cave:
        why = f"the ore at {list(at)} is left: the step to it would open into what lies over it, a cave or a gallery, at {list(cave)} ({why})"
    raise Failed(why, "unreachable")
