"""One round through the planted dark oaks: every tree that has grown is felled and planted again, those still young are left.
'squares': [[x, z], ...], the northwest corner of each 2x2 of saplings, all with their feet at 'y'. Nothing but these is touched: a planted tree
counts as the agents' own home and `gather` leaves it alone, so it is told `built` here, and looks no farther than 3 blocks from the
middle of the square (4 for the tops), or it would take from the next tree.
'spare': [[x0, z0, x1, z1], ...], where other trees have their wood: by these he looks less far, so that none of it is taken.
'tops': the logs too high to be had from the ground as well. They are a fifth of the wood and three quarters of the time, but only a tree
without any log lets its leaves fall. Two trees gave 79 logs in nine minutes that way, and two saplings each. What is left up there is no loss:
the next tree grows into it.
'leaves': the low leaves round each felled tree cut from the ground, for the saplings in them, till there are four or 'cut' seconds are over. One leaf in
twenty has one, and it takes about a second with a hatchet, which does not wear. Unless told, that is done while fewer than 'few' saplings are left.
'least': with fewer squares than that to fell or to plant, by what has been seen, he does not set out, and that is no failure.
There is never more than one at it: a second one is told who is.
'tool': what to fell with, out of the 'store' if none is carried; a flint hatchet lasts for two trees."""
import time

from gtnh import Failed

LONG = True         # (Fed first, and with food along.)
HAND, TOP = 3, 4    # so far from the middle of a square, sideways
LOW, HIGH = 170, 300    # seconds for a trunk and for a top
FALL = 75           # seconds till the leaves of a felled tree are down
RIPE = 26 * 60      # after so long a tree has grown, as far as is known; for squares that nobody has in sight
BUSY = 15 * 60      # who has not come to the next square for so long is not at it any more
GROWS = 30 * 60     # a square that has stood so long is not growing: something is beside or above it
TREE, HUNGRY = 60, 6
WOOD, USES = 48, 113     # logs of a tree with its top; uses of a flint hatchet
CLIMB = 8
ARM = 5             # so far over the saplings' height a log is had from the ground; for more he would climb the trunk, and stand up there
DROP = 7            # he lets himself fall so far at the most, and only with the health for it
EARTH = ("minecraft:grass", "minecraft:dirt")


async def run(body, squares, store, y=65, sapling="minecraft:sapling@5", log="minecraft:log2", tool="TConstruct:hatchet", tops=False, few=72, wait=FALL, spare=(), least=0, leaves=None, leaf="minecraft:leaves2", cut=100):
    if not squares or any(len(s) != 2 for s in squares):
        raise Failed("squares: [[x, z], ...], the northwest corner of each", "args")
    squares, planted = [tuple(s) for s in squares], body.memory("grove")
    cells = lambda s: [(s[0] + a, y, s[1] + b) for a in (0, 1) for b in (0, 1)]
    name = lambda s: "%d %d" % s

    def far(s, most):
        """So far he may look about the middle of a square without coming to what is spared."""
        x, z = s[0] + 1, s[1] + 1
        return min([most] + [max(b[0] - x, x - b[2], b[1] - z, z - b[3]) - 1 for b in spare])

    if any(len(b) != 4 or b[0] > b[2] or b[1] > b[3] for b in spare):
        raise Failed("spare: [[x0, z0, x1, z1], ...], the lower corner first", "args")
    is_log = lambda i: bool(i) and i.split("@")[0] == log.split("@")[0]
    is_young = lambda i: bool(i) and i.split("@")[0] == sapling.split("@")[0]

    async def stands(s):
        """What the four cells of a square hold, by their ids; None for one that nobody has seen."""
        there = [await body.block(list(c)) for c in cells(s)]
        return ["air" if b.get("air") else b.get("id") for b in there]

    async def ripe(s):
        """Whether there is something to do at a square: a tree, or a gap to plant in."""
        now = await stands(s)
        return time.time() - planted.get(name(s), 0) > RIPE if None in now else not all(is_young(i) for i in now)

    if least:
        ready = [name(s) for s in squares if await ripe(s)]
        if len(ready) < least:
            body.got(logs=0, felled=[], planted=0, waits=f"{len(ready)} of {len(squares)} squares are ready, and {least} are to be")
            return
    at_it = body.memory("in the grove")     # {who: when he was last at a square}
    if other := next((w for w, t in at_it.items() if w != body.name and time.time() - t < BUSY), None):
        raise Failed(f"{other} is at the trees", "other")
    at_it[body.name] = time.time()
    try:
        await round_(body, squares, store, y, sapling, log, tool, tops, few, wait, leaves, leaf, cut, planted, cells, name, far, stands, is_log, is_young)
    finally:
        at_it.pop(body.name, None)


async def round_(body, squares, store, y, sapling, log, tool, tops, few, wait, leaves, leaf, cut, planted, cells, name, far, stands, is_log, is_young):
    at_it = body.memory("in the grove")
    has, there, _ = await body.stock(store, sapling, tool, "minecraft:dirt")
    if leaves is None:
        leaves = has[sapling] + there[sapling] < few
    broken = back = 0
    want = {sapling: 4 * len(squares) - has[sapling], tool: 1 + len(squares) * WOOD // USES - has[tool], "minecraft:dirt": CLIMB - has["minecraft:dirt"]}
    want = {k: min(n, there[k]) for k, n in want.items() if n > 0 and there[k]}
    if want:
        body.say("fetching what the round takes")
        await body.come_to(store)
        await body.fetch(store, want)
    if not await body.count(tool):
        raise Failed(f"nothing to fell with: no {tool} is carried or in the chests", "missing", {tool: 1})
    logs, felled, young, stuck, trouble, plants, last = await body.count(log), [], [], [], [], 0, 0
    begun = logs

    def told():
        if leaves or tops:
            body.got(leaves=broken, saplings_back=back)
        body.got(logs=logs - begun, felled=[name(s) for s in felled], young=[name(s) for s in young], planted=plants, stuck=stuck, trouble=trouble)

    async def down(s):
        """On his feet beside the square again. (The first time out Dov was left standing six blocks up in the crown, and found no way.)"""
        beside = {"to": [s[0] + 2.5, y, s[1] + 2.5], "range": 2}
        a = await body.attempt("goto", **beside)
        p = await body.pulse()
        if a.get("ok") is False and p["pos"][1] > y + 1 and p["health"] > 12:
            body.say("coming down from the tree")
            a = await body.attempt("goto", maxFall=DROP, **beside)
        if a.get("ok") is False:
            raise Failed(f"{name(s)}: he stands at {[round(v) for v in p['pos']]} and does not come to the square: {a['error']}", a["kind"], answer=a)

    for s in squares:
        at_it[body.name] = time.time()
        if far(s, HAND) < 1:
            trouble.append(f"{name(s)}: what is to be spared stands too near")
            continue
        if (await body.pulse())["food"] <= HUNGRY:
            await body.provide(store)
        a = await body.attempt("goto", to=[s[0] + 2.5, y, s[1] + 2.5], range=2)
        if a.get("ok") is False:
            if a["kind"] in ("died", "busy"):
                raise Failed(a["error"], a["kind"], answer=a)
            trouble.append(f"{name(s)}: {a['error']}")
            continue
        now = await stands(s)
        if any(is_log(i) for i in now):
            if not await body.count(tool):
                # (Worn out at the last tree: what is felled till here is brought home, and the next comes with a new one.)
                if not (await body.stock(store, tool))[1][tool]:
                    trouble.append(f"{name(s)}: nothing left to fell with")
                    break
                await body.come_to(store)
                await body.fetch(store, {tool: 1})
            body.say(f"felling the tree at {name(s)}")
            middle = [s[0] + 1, y, s[1] + 1]
            for again in (True, False):     # (Once more with the next hatchet, if the first wore out in the middle of it.)
                a = await body.attempt("gather", what=log, count=TREE, near=middle, radius=far(s, HAND), y=[y, y + ARM], built=True, spare=0, ticks=20 * LOW)
                if a.get("kind") in ("died", "busy"):
                    raise Failed(a["error"], a["kind"], answer=a)
                if not again or not any(is_log(i) for i in await stands(s)) or not await body.count(tool):
                    break
            if tops:
                await body.attempt("gather", what=log, count=TREE, near=middle, radius=far(s, TOP), built=True, hanging=True, spare=0, ticks=20 * HIGH)
            if leaves:
                body.say(f"cutting leaves for saplings at {name(s)}")
                had, till = await body.count(sapling), time.time() + cut
                # (After two dozen without one the order ends by itself: bad luck, so it is given again.)
                while (short := 4 - (await body.count(sapling) - had)) > 0 and (left := till - time.time()) > 3:
                    a = await body.attempt("gather", what=leaf, want=sapling, count=short, near=middle, radius=far(s, TOP), y=[y, y + ARM], built=True, spare=0, ticks=int(20 * left))
                    if a.get("kind") in ("died", "busy"):
                        raise Failed(a["error"], a["kind"], answer=a)
                    broken += a.get("broken") or 0
                    if (a.get("broken") or 0) < 24:
                        break
                back += await body.count(sapling) - had
            await down(s)
            await body.attempt("collect", range=TOP + 2, ticks=300)
            last, logs = time.time(), await body.count(log)
            now = await stands(s)
            if any(is_log(i) for i in now):
                trouble.append(f"{name(s)}: the foot of the tree still stands ({a.get('error', 'no more to be had')})")
            else:
                felled.append(s)
        elif all(is_young(i) for i in now):
            young.append(s)
            if (since := planted.get(name(s))) and time.time() - since > GROWS:
                stuck.append(f"{name(s)}: planted {round((time.time() - since) / 60)} min ago and not grown; something beside or above it is in the way")
        set_ = 0
        for c, i in zip(cells(s), now):
            if is_log(i) or is_young(i):
                continue
            soil = (await body.block([c[0], y - 1, c[2]])).get("id")
            if i != "air" or soil not in EARTH:
                trouble.append(f"{name(s)}: nothing planted at {c[0]} {c[2]}: {i or 'not seen'} stands there on {soil or 'nothing seen'}")
            elif not await body.count(sapling):
                trouble.append(f"{name(s)}: no sapling left for {c[0]} {c[2]}")
            else:
                a = await body.attempt("place", at=list(c), what=sapling)
                if a.get("ok") is False:
                    trouble.append(f"{name(s)}: {a['error']}")
                else:
                    set_ += 1
        if set_:
            plants, planted[name(s)] = plants + set_, time.time()
        told()
    if tops and felled:
        if (left := wait - (time.time() - last)) > 0:
            body.say("waiting for the leaves to fall")
            await body.sleep(left, "the leaves to fall")
        before = await body.count(sapling)
        for s in felled:
            await body.attempt("goto", to=[s[0] + 2.5, y, s[1] + 2.5], range=2)
            await body.attempt("collect", range=TOP + 2, ticks=300)
        back += await body.count(sapling) - before
    told()
    body.say("bringing home the wood")
    await body.come_to(store)
    if put := [k for k in (log, sapling, "minecraft:sapling", "minecraft:dirt", "minecraft:stick", "minecraft:apple") if await body.count(k)]:
        await body.stow(store, put)
    if trouble and not felled and not plants:
        raise Failed("; ".join(trouble)[:400], "other")
