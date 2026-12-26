#!/usr/bin/env python3
"""scripts/routines/vein.py in the pretend world of tests/stair.py, with no server: python tests/vein.py [another stair.py]
Nothing here is shown to work in the game."""
import asyncio, importlib.util, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
# (Its world and its two stairs, without its own checks.)
text = (HERE / "stair.py").read_text(encoding="utf-8")
head, rest = text.split("\nw = World()\n", 1)
exec(compile(head.replace("__file__", repr(str(HERE / "stair.py"))), "stair.py", "exec"))
exec(compile("A, B" + rest.split("\nA, B", 1)[1].split("\nCELLS = ", 1)[0], "stair.py", "exec"))
spec = importlib.util.spec_from_file_location("vein", HERE.parent / "scripts" / "routines" / "vein.py")
vein = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vein)
LEVEL = {"Limonite Ore": 0, "Iron Ore": 2}


class Mine(World):
    """With drops, which lie where the block was, and pickaxes of a level."""

    def __init__(self):
        super().__init__()
        self.level, self.raw, self.drops, self.extra, self.stops = 0, {}, {}, 0, None
        self.run.routines.get = lambda n: {"stair": stair, "tunnel": tunnel}[n]

    async def state(self):
        s = await super().state()
        for i in s["inventory"]:
            i["meta"], i["tool"]["HarvestLevel"] = 7, self.level
        return {"inventory": s["inventory"] + [{"id": "x", "meta": 0}] * self.extra}

    async def stow(self, store, what=None):
        await super().stow(store, what)
        self.extra = 0

    async def pulse(self):
        self.pick_up()
        return {**await super().pulse(), "carries": dict(self.raw)}

    def pick_up(self):
        for c, k in list(self.drops.items()):
            # (Of what lies one lower nothing is had but by going in.)
            if abs(c[0] - self.pos[0]) + abs(c[2] - self.pos[2]) <= 1 and 0 <= c[1] - self.pos[1] <= 2:
                self.raw[k] = self.raw.get(k, 0) + 1
                del self.drops[c]

    async def block(self, at):
        return {**await super().block(at), "hardness": 1.5}

    async def find(self, what, **k):
        if "lava" in what:
            return [{"at": list(c)} for c, b in self.cells.items() if b == "lava" and c in self.seen]
        if what == "~water":
            return [{"at": list(c), "id": b} for c, b in self.cells.items() if "water" in b and c in self.seen]
        return await super().find(what, **k)

    async def attempt(self, o, **q):
        if o == "equip":
            self.hand = q["what"]
        if o == "place":
            self.hand = q["what"]
        if o == "goto":
            a = await super().attempt(o, **q)
            self.pick_up()
            return a
        if o in ("dig", "break"):
            assert o == "dig", "break goes after its drop by a way of its own"
            c = tuple(q["at"])
            k = self.get(c)
            need = 1500 if LEVEL.get(k, 0) > self.level or self.hand != PICK + "@7" else 40
            if need > q.get("ticks", 1200):
                return {"ok": False, "error": f"{k} would take {need} ticks with what is in hand (the limit given: {q.get('ticks', 1200)})", "kind": "other"}
            if c == self.stops:
                self.cells[c] = "air"
                await asyncio.sleep(3600)
            a = await super().attempt(o, **q)
            if k in LEVEL and need == 40 and not getattr(self, "nothing", False):
                self.drops[c] = "gregtech:raw " + k
            return a
        return await super().attempt(o, **q)


def ready(**cells):
    w = Mine()
    steps = tunnel.down([A, B], FOOT, stair.edge) + tunnel.corners(WAY)[1:]
    w.cells.update({c: "air" for s in steps[:14] for c in stair.opened(s)})
    w.cells.update({(x, y + k, z): "air" for x, y, z in steps[13:] for k in (0, 1)})
    for x, y, z in steps:
        w.see((x, y, z))
    return w


def mine(w, *ores, **q):
    w.result = {}
    asyncio.run(asyncio.wait_for(vein.run(w, **{"ores": [{"ore": list(o), "stand": list(s)} for o, s in ores], "way": WAY, "stairs": [A, B], "store": STORE, **q}), 30))
    return w.result


DIGS = lambda w: [c for o, c in w.log if o == "dig"]
S = (11, 52, -1)    # (In the tunnel, which goes east there: feet at 52.)
PLACES = {"at the feet": (11, 52, 0), "at the head": (11, 53, 0), "one lower": (11, 51, 0), "in the floor": (12, 51, -1), "over the head": (11, 54, -1)}


def shut(w, was):
    return {c for c, k in w.cells.items() if k == "air"} == was


for where, c in PLACES.items():
    w = ready()
    w.put(c, "Limonite Ore")
    [w.see((x, y, z)) for x, y, z in tunnel.corners(WAY)]; w.seen.add(c)
    was = {c for c, k in w.cells.items() if k == "air"}
    r = mine(w, (c, S))
    check(f"ore {where}: taken, its drop had, the hole filled, home", r.get("taken") == [list(c)] and sum(w.raw.values()) == 1 and shut(w, was) and r["stopped"] is None and w.pos == tuple(STORE) and "lost" not in r, r)
    order = list(dict.fromkeys(DIGS(w)))
    check("  only it, and what is over it down from the head", order == {"one lower": [(11, 53, 0), (11, 52, 0), c], "at the feet": [(11, 53, 0), c]}.get(where, [c]), order)
    # (Eli's at 219 54 315, at the feet: past it the eyes see nothing while the block over it stands.)
    w = ready()
    w.eyes = True
    w.put(c, "Limonite Ore")
    w.seen = {q for q, k in w.cells.items() if k == "air"} | {c}
    w.seen |= {tuple(p + d for p, d in zip(q, s)) for q in list(w.seen) if w.open(q) for s in SIDES}
    was = {c for c, k in w.cells.items() if k == "air"}
    r = mine(w, (c, S))
    check(f"  with eyes that see no more than eyes do: the same", r.get("taken") == [list(c)] and shut(w, was) and r["stopped"] is None, r)
    for what in "lava", "flowing_water", "air", "unseen":
        for s in SIDES:
            b = tuple(p + d for p, d in zip(c, s))
            w = ready()
            w.put(c, "Limonite Ore")
            [w.see((x, y, z)) for x, y, z in tunnel.corners(WAY)]; w.seen.add(c)
            if b in w.seen:
                continue
            w.put(b, "minecraft:stone" if what == "unseen" else what)
            if what == "unseen":
                w.dark[b] = 10 ** 9
            was = {c for c, k in w.cells.items() if k == "air"}
            r = mine(w, (c, S), ((9, 52, 0), (9, 52, -1)))
            check(f"  {what} behind it at {b}: filled at once, no step in, up", r["stopped"] and r["stopped"]["shut"] and shut(w, was) and "taken" not in r and ("goto", None) in w.log and r["walked_up"] and (9, 52, 0) not in DIGS(w), r)

w = ready()
w.put((11, 52, 0), "Iron Ore")
w.put((9, 52, 0), "Limonite Ore")
w.see(S), w.see((9, 52, -1))
r = mine(w, ((11, 52, 0), S), ((9, 52, 0), (9, 52, -1)))
check("too hard for the pickaxe: left whole, and on to the next", w.get((11, 52, 0)) == "Iron Ore" and r["taken"] == [[9, 52, 0]] and "too weak" in r["left"][0]["why"], r)
w.level = 2
r = mine(w, ((11, 52, 0), S))
check("  with a better one it is taken", r["taken"] == [[11, 52, 0]] and w.raw == {"gregtech:raw Limonite Ore": 1, "gregtech:raw Iron Ore": 1}, r)
w = ready()
w.put((11, 51, 0), "Limonite Ore")
w.put((11, 52, 0), "Limonite Ore")
w.see(S)
w.seen.add((11, 51, 0))
r = mine(w, ((11, 51, 0), S))
check("another ore in the way: it is told, and nothing is dug", "another ore" in r["left"][0]["why"] and not DIGS(w), r)
w = ready()
w.see(S)
r = mine(w, ((11, 52, 0), S))
check("no ore there: nothing is dug", "no ore" in r["left"][0]["why"] and not DIGS(w), r)
w = ready()
w.put((11, 53, 0), "Limonite Ore"), w.put((11, 54, 0), "minecraft:gravel")
w.see(S), w.seen.add((11, 54, 0))
r = mine(w, ((11, 53, 0), S))
check("gravel over it: left", "loose" in r["left"][0]["why"] and not DIGS(w), r)
w = ready()
w.put((11, 53, 0), "Limonite Ore"), w.put((13, 53, 4), "lava")
w.see(S), w.seen.add((13, 53, 4))
r = mine(w, ((11, 53, 0), S))
check("lava known of four blocks off: left", "lava too near" in r["left"][0]["why"] and not DIGS(w), r)
for age, taken in (10, None), (1000, [[11, 53, 0]]):
    w = ready()
    w.put((11, 53, 0), "Limonite Ore")
    w.see(S)
    w.memory("vein claims")["12 52 0"] = {"who": "Lena", "since": time.time() - age}
    r = mine(w, ((11, 53, 0), S))
    check(f"another miner's claim beside it, {age} s old", r.get("taken") == taken and (taken or "Lena" in r["left"][0]["why"]), r)
check("  his own claim is given back", "11 53 0" not in w.memory("vein claims"))
for what in "worn", "full", "no blocks":
    w = ready()
    w.put((11, 53, 0), "Limonite Ore"), w.put((9, 53, 0), "Limonite Ore")
    w.see(S), w.see((9, 52, -1))
    n = w.trips
    if what == "worn":
        w.left = 14
    elif what == "full":
        w.extra = 33
    else:
        w.cobble = 3
    r = mine(w, ((11, 53, 0), S), ((9, 53, 0), (9, 52, -1)))
    check(f"{what}: home on foot by the stair and back, and both are taken", len(r["taken"]) == 2 and w.trips > n + 1 and w.pos == tuple(STORE), (r, w.trips))
w = ready()
for x in 9, 10, 11:
    w.put((x, 53, 0), "Limonite Ore"), w.see((x, 52, -1))
w.nothing = True
r = mine(w, *(((x, 53, 0), (x, 52, -1)) for x in (9, 10, 11)))
check("nothing comes to hand twice: it ends there", len(r["lost"]) == 2 and w.get((11, 53, 0)) == "Limonite Ore" and r["stopped"], r)


async def called_off():
    w = ready()
    w.put((11, 53, 0), "Limonite Ore")
    w.see(S)
    was = {c for c, k in w.cells.items() if k == "air"}
    w.stops = (11, 53, 0)
    t = asyncio.ensure_future(vein.run(w, ores=[{"ore": [11, 53, 0], "stand": list(S)}], way=WAY, stairs=[A, B], store=STORE))
    while w.open((11, 53, 0)) is False:
        await asyncio.sleep(0.05)
    t.cancel()
    await asyncio.wait({t})
    check("called off with the hole open: it is filled first", t.cancelled() and shut(w, was) and not w.memory("vein claims"))


asyncio.run(called_off())
for o in ((11, 50, 0), S), ((11, 52, 1), S), ((11, 52, 0), (30, 52, 0)), ((12, 52, -1), S), ((11, 51, -1), S), ((11, 55, -1), S):
    w = ready()
    try:
        mine(w, o)
        got = None
    except Failed as f:
        got = f.kind
    check(f"{o}: refused before he sets out", got == "args" and not w.log, got)
print(f"{len(FAILS)} failed" if FAILS else "all well")
sys.exit(bool(FAILS))
