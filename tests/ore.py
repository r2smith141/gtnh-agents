#!/usr/bin/env python3
"""scripts/routines/ore.py in the pretend world of tests/vein.py, with no server: python tests/ore.py
Nothing here is shown to work in the game."""
import asyncio, importlib.util, inspect, pathlib

HERE = pathlib.Path(__file__).resolve().parent
text = (HERE / "vein.py").read_text(encoding="utf-8").split("\nfor where, c in PLACES.items():", 1)[0]
exec(compile(text.replace("__file__", repr(str(HERE / "vein.py"))), "vein.py", "exec"))
spec = importlib.util.spec_from_file_location("ore", HERE.parent / "scripts" / "routines" / "ore.py")
one = importlib.util.module_from_spec(spec)
spec.loader.exec_module(one)


def take(w, c, **q):
    """(what came of it, the failure or None, what is open now and was not, or the other way round)"""
    w.result = {}
    w.pos = q.pop("pos", S)
    q.setdefault("near", 0)     # (What comes after that check is tried here with lava and water right by; the check itself at the end.)
    w.run.routines.bind = lambda name, args: lambda body: stair.run(body, **args)
    was = {c for c, k in w.cells.items() if k == "air"}
    try:
        asyncio.run(asyncio.wait_for(one.run(w, list(c), **q), 30))
        f = None
    except Failed as e:
        f = e
    return w.result, f, {c for c, k in w.cells.items() if k == "air"} ^ was


def place(c, what="Limonite Ore"):
    w = ready()
    w.put(c, what)
    [w.see(p) for p in tunnel.corners(WAY)]
    w.seen.add(c)
    return w


for where, c in PLACES.items():
    r, f, changed = take(place(c), c, stand=list(S))
    check(f"ore {where}: had, and the hole filled", f is None and sum(r["got"].values()) == 1 and not changed, (r, f, changed))
r, f, changed = take(place((11, 52, 0)), (11, 52, 0), pos=(9, 52, -1))
check("no place told: he finds one himself", f is None and sum(r["got"].values()) == 1 and not changed, (r, f, changed))
w = place((11, 52, 0))
w.cells[(11, 53, 0)] = "air"; w.seen.add((11, 53, 0))
r, f, changed = take(w, (11, 52, 0), stand=list(S))
check("the cell over it stands open already: had all the same, and that one left as it was", f is None and not changed, (r, f, changed))
w = place((11, 52, 0), "Iron Ore")
r, f, changed = take(w, (11, 52, 0), stand=list(S))
check("a pickaxe too weak: refused, the ore stands", f and f.kind == "tool" and "too weak" in f.why and w.get((11, 52, 0)) == "Iron Ore" and not changed, (r, f, changed))
w = place((11, 52, 0))
w.nothing = True
r, f, changed = take(w, (11, 52, 0), stand=list(S))
check("nothing came to hand: said plainly", f and "nothing of it came" in f.why, (r, f))
for key, mine in ("TConstruct:pickaxe@8", False), ("minecraft:cobblestone@0", False), ("minecraft:diamond@0", True):
    w = place((11, 52, 0))
    w.nothing = True
    was = w.attempt

    async def attempt(o, was=was, w=w, key=key, **q):
        a = await was(o, **q)
        if o == "dig" and a.get("ok") is not False:
            w.raw = {**w.raw, key: 1}
        return a

    w.attempt = attempt
    r, f, changed = take(w, (11, 52, 0), stand=list(S))
    check(f"only {key} is more than before: " + ("had" if mine else "nothing of the ore came to hand"), (f is None and r["got"] == {key: 1}) if mine else (f and "nothing of it came" in f.why), (r, f))
for what in "lava", "flowing_water", "air":
    w = place((11, 52, 0))
    w.put((11, 52, 1), what)
    r, f, changed = take(w, (11, 52, 0), stand=list(S))
    check(f"{what} behind it, unseen before: the hole is shut at once", f and "is left" in f.why and not {c for c in changed if c != (11, 52, 0)} and w.get((11, 52, 0)) != "air", (r, f, changed))
w = place((11, 52, 0))
w.put((14, 52, 0), "lava"); w.seen.add((14, 52, 0))
r, f, changed = take(w, (11, 52, 0), stand=list(S))
check("lava known near by: not begun", f and "lava too near" in f.why and w.get((11, 52, 0)) == "Limonite Ore", (r, f))
w = place((11, 40, 0))
r, f, changed = take(w, (11, 40, 0))
check("no place to stand beside it: said, and nothing dug", f and f.kind == "unreachable" and not DIGS(w), (r, f))

# ---- behind one block, two of a bunch, and out of a cave's roof

STEP = (11, 52, 1)
for where, c in {"at the feet": STEP, "at the head": (11, 53, 1), "one lower": (11, 51, 1)}.items():
    w = place(c)
    r, f, changed = take(w, c)
    check(f"behind one block, {where}: one step in, had, and only that step stays open", f is None and sum(r["got"].values()) == 1 and changed == {(11, 52, 0), (11, 53, 0)} and r["step"] == [11, 52, 0], (r, f, changed))
for what in "lava", "flowing_water", "air":
    w = place(STEP)
    w.put((12, 52, 0), what)
    r, f, changed = take(w, STEP)
    check(f"  {what} beside that step, unseen before: shut, nobody goes in, the ore stands", f and not changed & {(11, 52, 0), (11, 53, 0)} and w.get(STEP) == "Limonite Ore", (r, f, changed))
w = place(STEP, "Iron Ore")
r, f, changed = take(w, STEP)
check("  too weak a pickaxe: said, and the ore stands", f and f.kind == "tool" and w.get(STEP) == "Iron Ore", (r, f, changed))
# (Milo's at 177 28 501, two under a gallery with a niche beside it.)
for niche in (), ((11, 52, 0), (11, 53, 0)):
    c = (11, 50, 0) if niche else (12, 50, 0)
    w = place(c)
    w.cells.update({q: "air" for q in niche}); [w.see(q) for q in niche]
    r, f, changed = take(w, c, pos=(9, 52, -1))
    check(f"two under the floor beside a gallery{', in a niche' if niche else ''}: one step down, had", f is None and sum(r["got"].values()) == 1 and w.get(c) != "Limonite Ore" and len(changed) <= 3, (r, f, changed))
for high in 3, 4:
    c = (12, 50, -1)
    w = place(c)
    w.cells.update({(x, 51 + k, -1): "air" for x in range(5, 16) for k in range(3, high + 1)})
    [w.see((x, 51 + k, -1)) for x in range(5, 16) for k in range(1, high + 1)]
    r, f, changed = take(w, c, pos=(9, 52, -1))
    check(f"two under the floor of a corridor {high} high: had", f is None and sum(r["got"].values()) == 1 and w.get(c) != "Limonite Ore", (r, f, changed))
for seen in True, False:
    c = (12, 50, 0)
    w = place(c)
    hollow = {(x, y, z) for x in (11, 12) for y in (54, 55) for z in (-1, 0, 1)}
    w.cells.update({q: "air" for q in hollow})
    if seen:
        [w.see(q) for q in hollow]
    r, f, changed = take(w, c, pos=(9, 52, -1))
    check(f"a cave right over the step, {'known' if seen else 'not known'}: nothing is opened into it", not changed & {(11, 53, 0), (12, 53, 0)}, (r, f, changed))
w = place(STEP)
for y in range(45, 54):
    w.put((12, y, 0), "air")
w.seen |= {(12, y, 0) for y in range(44, 54)}
r, f, changed = take(w, STEP)
check("  a shaft known beside the step: not through there", not {(11, 52, 0), (11, 53, 0)} <= changed or f, (r, f, changed))
for name, seen in ("whose bottom nobody has seen", {(12, 52, 0), (12, 53, 0)}), ("seen two down, and no further", {(12, y, 0) for y in (50, 51, 52, 53)}), ("that nobody has seen at all", set()):
    w = place(STEP)
    for y in range(45, 54):
        w.put((12, y, 0), "air")
        w.seen.discard((12, y, 0))
    w.seen.discard((12, 44, 0))
    w.seen |= seen
    r, f, changed = take(w, STEP)
    check(f"  a shaft beside it {name}: the ore is left, and nothing stays open", f and w.get(STEP) == "Limonite Ore" and not w.open((11, 52, 0)) and not w.open((11, 53, 0)), (r, f, changed))

# ---- one over his head behind the wall, through the block under it
OVER, UNDER = (11, 54, 0), (11, 53, 0)


def over(what="Limonite Ore"):
    """What drops out of it falls into the cell under it, which is right before him."""
    w = place(OVER, what)
    w.see(UNDER)
    was = w.attempt

    async def attempt(o, **q):
        if o == "walk":     # (Up to the wall, in his own cell: nothing here knows of less than a cell.)
            assert [int(v // 1) for v in q["to"]] == [w.pos[0], w.pos[2]]
            return {"ok": True}
        a = await was(o, **q)
        if OVER in w.drops:
            w.drops[UNDER] = w.drops.pop(OVER)
            w.pick_up()
        return a

    w.attempt = attempt
    return w


w = over()
r, f, changed = take(w, OVER, pos=(9, 52, -1))
check("one over his head, behind the wall: had through one block, and that one shut again", f is None and sum(r["got"].values()) == 1 and changed <= {OVER} and w.get(UNDER) != "air" and r["under"] == list(UNDER) and "step" not in r, (r, f, changed))
for what in "lava", "flowing_water", "air":
    for where, c in ("the first block", (11, 53, 1)), ("the ore", (11, 55, 0)):
        w = over()
        w.put(c, what); w.seen.discard(c)
        r, f, changed = take(w, OVER, pos=(9, 52, -1))
        check(f"  {what} by {where}, unseen before: the block under it is shut, nothing stays open to him, and the drop is told as had if it is in the bag", (r["got"] if where == "the ore" else f) and w.get(UNDER) != "air" and r["shut"] is True and not r.get("stopped") and (where == "the ore" or w.get(OVER) == "Limonite Ore"), (r, f, changed))
        if where == "the ore":
            check("    the drop is in the bag and the hole shut: that is no failure", sum(r["got"].values()) == 1 and f is None, (r, f))
w = over("Iron Ore")
r, f, changed = take(w, OVER, pos=(9, 52, -1))
check("  too weak a pickaxe: the ore stands, and the block is put back", f and f.kind == "tool" and w.get(OVER) == "Iron Ore" and w.get(UNDER) != "air", (r, f, changed))
w = over()
w.put((11, 55, 0), "minecraft:gravel"); w.seen.add((11, 55, 0))
r, f, changed = take(w, OVER, pos=(9, 52, -1))
check("  gravel over it: that way is not taken", w.get(OVER) == "Limonite Ore" and "under" not in r, (r, f, changed))
for when in "at once", "after a moment":
    w = over()
    was = w.attempt

    async def attempt(o, was=was, w=w, **q):
        a = await was(o, **q)
        if o == "dig" and tuple(q["at"]) == OVER:
            async def down():
                await asyncio.sleep(0 if when == "at once" else 0.25)
                w.cells.update({UNDER: "minecraft:gravel", OVER: "minecraft:gravel"})
            w.falls = asyncio.ensure_future(down())
        return a

    w.attempt = attempt
    r, f, changed = take(w, OVER, pos=(9, 52, -1))
    check(f"  gravel that nobody knew of comes down after the ore, {when}: it fills the hole, or that is shut", not w.open(UNDER) and r["shut"] is True and not r.get("stopped"), (r, f, changed))
    check("    the drop is in the bag, so it is no failure, and nothing is said to be left behind", sum(r["got"].values()) == 1 and f is None, (r, f))
w = over()
was, fails = w.attempt, [0]


async def attempt(o, **q):
    if o == "place" and fails[0] < 2:
        fails[0] += 1
        return {"ok": False, "kind": "other", "error": "the block did not go down at 11 53 0 (something in the way, or the place is protected)"}
    return await was(o, **q)


w.attempt = attempt
w.put((11, 53, 1), "air"); w.seen.discard((11, 53, 1))
r, f, changed = take(w, OVER, pos=(9, 52, -1))
check("  a block that does not go down for what is falling there: tried again, and shut", f and w.get(UNDER) != "air" and r["shut"] is True and fails == [2], (r, f, fails))
for name, after, wants in ("lava comes down behind it: no second try beside it", "lava", 1), ("nothing behind it: three tries", None, 3):
    w = over()
    was, puts = w.attempt, []

    async def attempt(o, was=was, w=w, puts=puts, after=after, **q):
        if o == "place":
            puts.append(tuple(q["at"]))
            if after:
                w.cells[UNDER] = after
                w.seen.add(UNDER)
            return {"ok": False, "kind": "other", "error": "the block did not go down at 11 53 0 (something in the way, or the place is protected)"}
        return await was(o, **q)

    w.attempt = attempt
    w.put((11, 53, 1), "air"); w.seen.discard((11, 53, 1))
    r, f, changed = take(w, OVER, pos=(9, 52, -1))
    check(f"  gravel keeps the block out, and {name}", f and puts and (len(puts) == wants if after else len(puts) >= wants) and r["stopped"]["shut"] is False, (r, f, puts, w.pos))
w = over()
was = w.attempt


async def attempt(o, **q):
    a = await was(o, **q)
    if o == "dig" and tuple(q["at"]) == OVER:
        w.drops.clear()
        w.raw = {}

        async def down():
            await asyncio.sleep(0.4)        # (He has looked by then, and found all well.)
            w.cells[(11, 55, 0)] = "flowing_water"
            w.seen.add((11, 55, 0))
        w.falls = asyncio.ensure_future(down())
    return a


w.attempt = attempt
r, f, changed = take(w, OVER, pos=(9, 52, -1))
check("  water comes after all while he waits for the drop: shut at once, and said", f and "flowing_water" in f.why and " is out, and " in f.why and "is left: " not in f.why and w.get(UNDER) == COBBLE and r["shut"] is True, (r, f, changed))
w = over()
w.nothing = True
r, f, changed = take(w, OVER, pos=(9, 52, -1))
check("  nothing came to hand: said, and shut again", f and "nothing of it came" in f.why and w.get(UNDER) != "air", (r, f, changed))
w = place((11, 51, 0))
w.put((11, 52, 0), "Limonite Ore"); w.seen.add((11, 52, 0))
r, f, changed = take(w, (11, 51, 0), stand=list(S))
check("another ore over it: that one first, both had, all filled", f is None and sum(r["got"].values()) == 2 and not changed, (r, f, changed))


class Cave(Mine):
    """A room, feet at 52, with its roof from `roof` on. He digs what he sees within reach, and what drops comes down to the floor."""
    misses = 0
    waited = None       # (ticks since the ore went, as he spends them)

    def __init__(self, roof=56, skew=(0, 0)):
        super().__init__()
        self.after, self.skew, self.went = {}, skew, []
        for x in range(5, 16):
            for z in range(-5, 6):
                for y in range(52, roof):
                    self.cells[x, y, z] = "air"
        self.pos = (7, 52, 0)
        self.sights()

    def sights(self):
        for c in [c for c, k in self.cells.items() if k == "air"]:
            self.seen |= {c, *(tuple(p + d for p, d in zip(c, s)) for s in SIDES)}

    async def attempt(self, o, **q):
        if o == "goto" and q.get("walk"):
            self.went.append(tuple(int(v // 1) for v in q["to"]))
        if o == "hold":
            assert not q.get("forward") and not q.get("strafe") and not q.get("jump"), "he would walk"
            self.waited = (self.waited or 0) + q["ticks"]
            return {"ok": True}
        if o == "place":
            assert tuple(q["from_"]) == self.pos, "he would walk for it"
            if self.waited is not None:
                # (In the game the block is in after eight or nine ticks. The drop is out of the hole after thirteen at the latest, else it is
                # pushed up into the rock; and after twenty water spreads on the floor.)
                self.shut_at, self.waited = self.waited + 8, None
                assert self.shut_at < 20, "water is at his feet"
                if self.shut_at < 13:
                    self.drops.clear()
            if self.misses:     # (The block doesn't go in at once: what he does then is what he did before it was tried at once.)
                self.misses -= 1
                return {"ok": False, "error": "the block did not go down", "kind": "other"}
        if o != "dig":
            return await super().attempt(o, **q)
        c = tuple(q["at"])
        self.log.append((o, c))
        k = self.get(c)
        if LEVEL.get(k, 0) > self.level:
            return {"ok": False, "error": "nothing carried gets the drops of it: too weak", "kind": "tool"}
        if not self.looks(c) or math.dist((self.pos[0] + .5, self.pos[1] + 1.62, self.pos[2] + .5), [v + .5 for v in c]) > 4.6:
            return {"ok": False, "error": "not in sight", "kind": "other"}
        assert (self.pos[0], self.pos[2]) != (c[0], c[2]), "under it"
        self.cells[c] = "air"
        self.cells.update(self.after)
        x, y, z = c[0] + self.skew[0], c[1] - 1, c[2] + self.skew[1]
        while self.open((x, y - 1, z)):
            y -= 1
        self.drops[x, y, z] = "gregtech:raw " + k
        self.waited = 0
        self.sights()
        return {"ok": True}


import math
ROOF = (10, 56, 0)


def cave(ore=ROOF, what="Limonite Ore", **k):
    w = Cave(**k)
    w.put(ore, what)
    return w


for skew in (0, 0), (1, 0), (-1, 1):
    w = cave(skew=skew)
    r, f, changed = take(w, ROOF, pos=(7, 52, 0))
    check(f"in a cave's roof, 4 over the floor, the drop {skew} off: dug from aside, had, and the hole filled", f is None and sum(r["got"].values()) == 1 and not changed and w.get(ROOF) == COBBLE and r["from"][0::2] != [10, 0], (r, f, changed))
for name, c in ("a source", "lava"), ("flowing", "minecraft:flowing_lava"), ("water", "flowing_water"):
    w = cave()
    w.after = {(10, 57, 0): c}
    r, f, changed = take(w, ROOF, pos=(7, 52, 0))
    check(f"  {name} behind it: shut before it is even seen, and the drop had", f is None and not changed and r["shut"] is True and sum(r["got"].values()) == 1, (r, f, changed))
    w = cave()
    w.misses, w.after = 1, {(10, 57, 0): c}
    r, f, changed = take(w, ROOF, pos=(7, 52, 0))
    check(f"  {name} behind it, and the first block does not go in: shut with the next, and nobody goes for the drop", f and "is shut" in f.why and w.get(ROOF) == COBBLE and (10, 52, 0) not in w.went, (r, f, w.went))
w = cave()
w.misses, w.after = 1, {(10, 57, 0): "air"}
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
check("  a cave behind it, and the first block does not go in: shut with the next, and nobody goes for the drop", f and "a cave" in f.why and "is shut" in f.why and w.get(ROOF) == COBBLE and (10, 52, 0) not in w.went, (r, f))


class CalledOff(Cave):
    """He is called off while the drop falls out of the hole."""
    async def attempt(self, o, **q):
        if o == "hold":
            raise asyncio.CancelledError
        return await super().attempt(o, **q)


w = CalledOff()
w.put(ROOF, "Limonite Ore")
w.after = {(10, 57, 0): "lava"}
try:
    take(w, ROOF, pos=(7, 52, 0))
    off = False
except asyncio.CancelledError:
    off = True
check("  called off while the drop falls: the hole is shut before he goes", off and w.get(ROOF) == COBBLE, w.get(ROOF))


class Open(Cave):
    """The hole cannot be shut."""
    async def attempt(self, o, **q):
        if o == "place":
            return {"ok": False, "error": "it does not hold", "kind": "other"}
        return await super().attempt(o, **q)


w = Open()
w.put(ROOF, "Limonite Ore")
w.after = {(10, 57, 0): "lava"}
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
far = lambda c, cells: min(max(abs(p - q) for p, q in zip(c, l)) for l in cells)
check("  lava behind it, and the hole cannot be shut: said, and he does not wait three steps from it", f and "could not be shut" in f.why and "but LAVA is 5 blocks away" in f.why and far(w.pos, [ROOF]) == 5 and r["shut"] is False, (r, f, w.pos))


class Pushed(Cave):
    """Water behind the ore takes him along before the hole is shut."""
    async def attempt(self, o, **q):
        if o == "place":
            self.placed = True
        a = await super().attempt(o, **q)
        if o == "dig":
            self.pos = (self.pos[0] - 1, self.pos[1], self.pos[2] + 1)
        return a


w = Pushed()
w.put(ROOF, "Limonite Ore")
w.after = {(10, 57, 0): "flowing_water"}
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
check("  pushed from his cell: nothing is put, he goes, and it says the hole is open", f and "stands open" in f.why and not hasattr(w, "placed") and w.pos == (7, 52, 0) and r["shut"] is False, (r, f, w.pos))


class Long(Pushed):
    """The way home takes four turns. Told of no end to a turn, he would walk on by the way first reckoned."""
    turns = 0

    async def attempt(self, o, **q):
        if o == "goto" and q["range"] == 1:
            assert q.get("walk") and q.get("ticks", 9999) <= 40
            self.turns += 1
            if self.turns < 4:
                return {"ok": False, "error": "out of time on the way", "kind": "time"}
            if self.barred:
                return {"ok": False, "error": "no way there", "kind": "unreachable"}
        return await super().attempt(o, **q)


for barred in False, True:
    w = Long()
    w.barred = barred
    w.put(ROOF, "Limonite Ore")
    w.after = {(10, 57, 0): "flowing_water"}
    r, f, changed = take(w, ROOF, pos=(7, 52, 0))
    check(f"  the way home is reckoned anew every two seconds{', and said when there is none any more' if barred else ''}", f and w.turns == 4 and ("no way back on foot" in f.why) == barred, (r, f, w.turns))


class Afloat(Cave):
    """He bobs a little under the floor of his cell, as in water or on soul sand: to the mod he is in it."""
    async def pulse(self):
        a = await super().pulse()
        return {**a, "pos": [a["pos"][0], a["pos"][1] - 0.12, a["pos"][2]]}


w = Afloat()
w.misses = 1
w.put(ROOF, "Limonite Ore")
w.after = {(10, 57, 0): "flowing_water"}
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
check("  a little low in his own cell: he is in it, and shuts the hole", f and "is shut" in f.why and w.get(ROOF) == COBBLE, (r, f))


class Creeps(Cave):
    """Water comes in by the way while he goes for the drop."""
    steps = 0

    async def attempt(self, o, **q):
        a = await super().attempt(o, **q)
        if o == "goto" and "ticks" in q and q["range"] < 1:     # (not the way home)
            self.steps += 1
            if self.steps == 1:
                self.put((10, 52, 0), "flowing_water")
                self.sights()
        return a


w = Creeps()
w.put(ROOF, "Limonite Ore")
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
check("  water comes in while he is on the way to the drop: he turns back, and what is in his bag by then is not told as left", f is None and sum(r["got"].values()) == 1 and w.steps == 1 and w.pos == (7, 52, 0), (r, f, w.pos, w.went))
room = {(x, y, z): {"id": "minecraft:air", "air": True} if 0 < x < 5 and 0 < y < 3 and z == 0 else {"id": "minecraft:stone"} for x in range(6) for y in range(4) for z in (-1, 0, 1)}
check("a way between walls that have been seen", len(one.path(room, (1, 1, 0), (4, 1, 0), True)) == 4)
room[3, 1, 1] = {}
check("  a side of it that nobody has seen: he may set out, but digs nothing for it", one.path(room, (1, 1, 0), (4, 1, 0)) and one.path(room, (1, 1, 0), (4, 1, 0), True) is None)
for name, cells in {"water on the floor": {(11, 52, 1): "flowing_water"}, "water two off": {(12, 52, 0): "flowing_water"}, "a hole in the floor": {(11, 51, 0): "air"}}.items():
    w = cave()
    w.cells.update(cells); w.sights()
    r, f, changed = take(w, ROOF, pos=(7, 52, 0))
    check(f"  {name} where the drop comes down: not begun", f and "is left" in f.why and not DIGS(w), (r, f))
w = cave()
w.seen.discard((9, 51, 1))
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
check("  floor that nobody has seen: not begun", f and "nobody has seen" in f.why and not DIGS(w), (r, f))
w = cave()
w.after = {(9, 52, 0): "flowing_water"}
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
check("  water runs in there after the dig: the drop is left", f and "its drop is left" in f.why and (10, 52, 0) not in w.went, (r, f, w.went))
w = cave()
w.put((14, 53, 0), "lava"); w.seen.add((14, 53, 0))
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
check("  lava near where it comes down: nobody sets out", f and "lava too near" in f.why and not w.went, (r, f, w.went))
w = cave(what="Iron Ore")
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
check("  too weak a pickaxe: the ore stands", f and f.kind == "tool" and not changed, (r, f))
w = cave(roof=62, ore=(10, 62, 0))
r, f, changed = take(w, (10, 62, 0), pos=(7, 52, 0))
check("  too high: left", f and not DIGS(w), (r, f))
for w in (cave(), cave((10, 56, 0))):
    for x in range(5, 16):
        w.put((x, 52, 3), "flowing_water")
    w.sights()
    r, f, changed = take(w, ROOF, pos=(7, 52, 5))
    check("  a current between him and it: he does not cross it for the drop", all(c[2] != 3 for c in w.went), (r, f, w.went))
    break


from gtnh import runner as runner_module


class Held(Pushed):
    """A current that no way home leads out of: he is pushed about, and gets no nearer. `out`: he does get to a dry cell."""
    out, homeward, others = True, 0, ()

    async def attempt(self, o, **q):
        if o == "goto" and q["range"] == 1:
            self.homeward += 1
            return {"ok": False, "error": "out of time on the way", "kind": "time"}
        if o == "goto" and self.homeward:
            self.others = (*self.others, tuple(int(v // 1) for v in q["to"]))
            if not self.out:
                return {"ok": False, "error": "out of time on the way", "kind": "time"}
        return await super().attempt(o, **q)


for out, more in (True, {}), (False, {}), (True, {(5, 52, -5): "lava"}):
    w = Held()
    w.out = out
    w.put(ROOF, "Limonite Ore")
    w.after = {(10, 57, 0): "flowing_water", **{(x, 52, z): "flowing_water" for x in range(7, 14) for z in range(-3, 4)}}
    r, f, changed = take(w, ROOF, pos=(7, 52, 0))
    check(f"  a current that keeps him from the way home{', lava in sight' if more else ''}: given up after six turns, and {'he waits where it is dry' if out else 'said that he stands in it'}",
          f and w.homeward == 6 and "a current keeps him" in f.why and (f"he waits at {list(w.pos)}" in f.why if out else "HE STANDS IN IT" in f.why and len(w.others) <= 8), (r, f, w.homeward, w.others, w.pos))
    check("    where he waits nothing is wet", not out or w.others and not any("water" in str(w.get(tuple(p + d for p, d in zip(w.pos, s)))) for s in ((0, 0, 0), *SIDES)), (w.pos, w.others))
    note = runner_module.Runner.hole(type("Run", (), {"result": r, "why": f.why}))
    check("    the runner blocks its job for the hole, and that he stands in it is not cut off", note["status"] == "blocked" and note["note"].startswith("hole: LEFT OPEN at 10 56 0") and ("HE STANDS IN IT at [" in note["note"]) != out, note)
    check("    and the open hole is in the answer as the runner reads it", r["stopped"]["shut"] is False and r["stopped"]["at"] == list(ROOF) and "water" in r["stopped"]["why"], r)
w = cave()
w.after = {(10, 57, 0): "lava"}
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
check("  a hole that was shut is not told as an open one", "stopped" not in r or r["stopped"] is None, r)


class Late(type(cave())):
    """Nothing is behind the ore at first. As he waits for the drop, it comes: by the hole. `pushed`: and takes him from his cell."""
    pushed, times = False, 0

    async def attempt(self, o, **q):
        a = await super().attempt(o, **q)
        if o == "dig" and tuple(q["at"]) == ROOF:
            self.dug = True
        return a

    async def block(self, at, **q):
        if getattr(self, "dug", False):
            self.times += tuple(at) == ROOF
            if self.times == 2:
                self.dug = False
                for c in (10, 57, 0), (10, 52, 0):
                    self.put(c, "flowing_water"); self.see(c)
                if self.pushed:
                    self.pos = (7, 52, 0)
        return await super().block(at, **q)


for pushed in False, True:
    w = cave()
    w.misses = 9 if pushed else 3       # (The hole stays open till then.)
    w.__class__, w.pushed = Late, pushed
    r, f, changed = take(w, ROOF, pos=(7, 52, 0))
    check(f"water that comes by the hole only later, {'he is pushed off: the open hole is told' if pushed else 'the hole is shut'}", f and "its drop is left" in f.why and (r["stopped"]["shut"] is False and "water" in r["stopped"]["why"] if pushed else r["shut"] and not r.get("stopped") and w.get(ROOF) != "air"), (r, f, w.times, w.get(ROOF)))


class Brought:
    """The current brings him the drop as he shuts the hole or on his way back, wherever it lay."""
    async def attempt(self, o, **q):
        a = await super().attempt(o, **q)
        if o in ("goto", "place") and a.get("ok") and self.drops:
            for k in self.drops.values():
                self.raw[k] = self.raw.get(k, 0) + 1
            self.drops.clear()
        return a


for name, kind, misses, home in ("the hole shut with the second block: no failure", Cave, 1, True), ("the hole stands open: still told", Pushed, 0, False), ("he does not get home: still told", Held, 0, False):
    w = type("Got", (Brought, kind), {})()
    w.misses = misses
    w.put(ROOF, "Limonite Ore")
    w.after = {(10, 57, 0): "flowing_water", **({(x, 52, z): "flowing_water" for x in range(7, 14) for z in range(-3, 4)} if kind is Held else {})}
    r, f, changed = take(w, ROOF, pos=(7, 52, 0))
    check(f"the drop comes into the bag by itself, {name}", sum(r.get("got", {}).values()) == 1 and (f is None and r["shut"] is True if home else f and "he has its drop" in f.why and "is left at" not in f.why and r["stopped"]["shut"] is False), (r, f))


class Drifts:
    """He is in his cell as `place` begins; then a current takes him along, and the mod would walk and dig its way back."""
    def __init__(self, drift=True, slow=0, at=(5.5, 52.0, 5.5)):
        self.pos, self.drift, self.slow, self.log = list(at), drift, slow, []

    async def pulse(self):
        return {"pos": self.pos}

    async def attempt(self, o, **q):
        self.log.append(o)
        if o == "goto":
            return {"ok": False, "kind": "time"}
        if o == "place" and self.drift:
            self.pos = [8.5, 52.0, 5.5]
        if o in ("place", "wait"):
            self.slow -= 1
            return {"ok": True, "running": True, "ticks": 5, "pos": self.pos, "doing": "placing"} if self.drift or self.slow > 0 else {"ok": True}
        return {"ok": True}


from gtnh.hands import put_from
for name, b, back, orders, tried in (("taken along meanwhile: ended at once", Drifts(), True, ["place", "stop"], True), ("a slow server: waited for", Drifts(False, 4), True, ["place", "wait", "wait", "wait"], True),
                                     ("not in his cell: one short try, and no order", Drifts(at=(8.5, 52.0, 5.5)), True, ["goto"], False), ("  and none where he is not to go back", Drifts(at=(8.5, 52.0, 5.5)), False, [], False)):
    got = asyncio.run(put_from(b, (5, 54, 5), "minecraft:dirt", (5, 52, 5), back))
    check(f"a block put from his cell, {name}", (got, b.log) == (tried, orders), (got, b.log))


class Back(Pushed):
    """Water pushes him off before the hole is shut, lava follows by it and spreads on the floor, and what he does towards home brings him into
    his cell again (`back`), or not. He goes where he is sent by the shortest way, past lava too: the cells he comes through are kept."""
    back, turns, trod = True, 0, ()

    async def attempt(self, o, **q):
        if o == "goto" and q["range"] == 1:
            self.turns += 1
            for c in [(10, 53, 0), (10, 52, 0)] + [(10 + a, 52, b) for a in range(-1, 2) for b in range(-1, 2)] * (self.turns > 1):
                self.put(c, "lava"); self.see(c)
            if self.back and self.turns == 1:
                self.pos = self.cell
            return {"ok": False, "error": "out of time on the way", "kind": "time"}
        if o == "dig":
            self.cell = self.pos
        was, a = self.pos, await super().attempt(o, **q)
        if o == "goto" and self.turns:
            n = max(1, *(abs(p - q) for p, q in zip(was, self.pos)))
            self.trod = (*self.trod, *(tuple(round(p + (q - p) * i / n) for p, q in zip(was, self.pos)) for i in range(n + 1)))
        return a


for back in True, False:
    w = Back()
    w.back = back
    w.put(ROOF, "Limonite Ore")
    w.after = {(10, 57, 0): "lava"}
    r, f, changed = take(w, ROOF, pos=(6, 52, 0))
    burns = [c for c, k in w.cells.items() if k == "lava"]
    if back:
        check("lava follows after he was pushed off, and he comes by his cell again: the hole is shut then, and not told as open",
              w.get(ROOF) == COBBLE and r["shut"] is True and not r.get("stopped") and "shut after all" in f.why, (r, f, w.get(ROOF)))
    else:
        check("lava follows after he was pushed off: no third turn towards home", w.turns <= 2 and r["stopped"]["shut"] is False, (r, f, w.turns))
    check("  he keeps away from it, and never comes by it", f and "he waits at" in f.why and far(w.pos, burns) >= 4 and all(far(c, burns) > 1 for c in w.trod[1:]), (r, f, w.pos, w.trod))


class Floor:
    """A flat cave three high at y 52, and what else is told: only what `shelter` asks of a body. Sent somewhere, he goes there by all the cells
    of the box between, as far as it can be known."""
    def __init__(self, pos, lava=(), solid=(), air=(), wet=()):
        self.feet, self.lava, self.solid, self.air, self.wet, self.trod, self.lag = pos, set(lava), set(solid), set(air), set(wet), [], 0

    async def pulse(self):
        return {"pos": [self.feet[0] + 0.5, self.feet[1], self.feet[2] + 0.5]}

    async def block(self, c):
        c = tuple(c)
        if c in self.lava:
            return {"id": "minecraft:lava"}
        if c in self.wet:
            return {"id": "minecraft:flowing_water"}
        return {"id": "minecraft:air", "air": True} if c in self.air or c not in self.solid and 52 <= c[1] <= 55 else {"id": "minecraft:stone"}

    async def find(self, what, **q):
        return [{"at": list(c)} for c in self.lava]

    async def attempt(self, o, to, **q):
        c = tuple(int(v // 1) for v in to)
        self.trod += one.between(self.feet, c)
        self.feet = c
        return {"ok": True}


# He stands on the wrong side of the open hole: walls leave a way beside it and one under it.
HOLE = (10, 56, 0)
under = [(10, y, 0) for y in range(52, 56)]
b = Floor((8, 52, 0), wet=[(8, 52, 0), (7, 52, 0)])
said = asyncio.run(one.shelter(b, "so", HOLE))
check("nothing has come out of the open hole yet: he waits well off, and never comes under it", "he waits at" in said and far(b.feet, under) >= 6 and all(far(c, under) > 1 for c in b.trod), (said, b.trod))
corridor = [(x, y, z) for x in range(-2, 25) for z in range(-9, 10) for y in range(52, 56) if z != 0]
b = Floor((8, 52, 0), solid=corridor + [(5, y, 0) for y in range(52, 56)], wet=[(8, 52, 0)])
said = asyncio.run(one.shelter(b, "so", HOLE))
check("  the only way is under it, and a dead end on his side: he does not go under it", all(far(c, under) > 1 for c in b.trod), (said, b.trod))
pit = [(x, 51, z) for x in range(1, 5) for z in range(-7, 8)]
b = Floor((8, 52, 0), lava=under, air=pit, wet=[(8, 52, 0)])
said = asyncio.run(one.shelter(b, "so", HOLE))
check("lava runs, and the farthest place is a pit it would run into: he stays on the level", "he waits at" in said and b.feet[1] == 52 and far(b.feet, under) >= 4, (said, b.feet))


class Under(Back):
    """(As above, but pushed to the other side of the hole: home lies beyond it.)"""
    async def attempt(self, o, **q):
        if o == "goto" and q["range"] == 1:
            self.homeward = getattr(self, "homeward", 0) + 1
        a = await super().attempt(o, **q)
        if o == "dig":
            self.pos = (7, 52, 0)
        return a


w = Under()
w.back = False
w.put(ROOF, "Limonite Ore")
w.after = {(10, 57, 0): "lava"}
r, f, changed = take(w, ROOF, pos=(13, 52, 0))
check("pushed to the other side of the open hole: not sent home under it, and told where the drop lies", f and "its drop is left at [10, 52, 0]" in f.why and "he waits at" in f.why and w.pos[0] < 8 and not getattr(w, "homeward", 0), (r, f, w.pos, getattr(w, "homeward", 0)))


class LateHeld(Held):
    """The hole is dry. Water comes from elsewhere while he waits for the drop, and he does not get out of it."""
    async def attempt(self, o, **q):
        a = await super(Pushed, self).attempt(o, **q) if o == "dig" else await super().attempt(o, **q)
        self.dug = getattr(self, "dug", 0) or o == "dig"
        return a

    async def block(self, at, **q):
        if getattr(self, "dug", 0) and tuple(at) == ROOF:
            self.dug += 1
            if self.dug == 3:
                for x in range(6, 14):
                    for z in range(-3, 4):
                        self.put((x, 52, z), "flowing_water")
                self.sights()
        return await super().block(at, **q)


w = LateHeld()
w.out = False
w.put(ROOF, "Limonite Ore")
r, f, changed = take(w, ROOF, pos=(7, 52, 0))
note = runner_module.Runner.hole(type("Run", (), {"result": r, "why": f.why}))
check("water from elsewhere that he does not get out of: that is said first, in the failure and on the board",
      f and f.why.startswith("HE STANDS IN IT at [") and r["stopped"]["why"].startswith("HE STANDS IN IT") and r["stopped"]["shut"] is True and w.get(ROOF) == COBBLE, (r, f, note))
for c, ys in ((12, 51, 2), (53, 54)), ((12, 50, 2), (53, 54)):
    w = place(c)
    hollow = {(x, y, z) for x in range(9, 16) for y in ys for z in range(1, 6)}
    w.cells.update({q: "air" for q in hollow}); [w.see(q) for q in hollow]
    was = w.attempt

    async def attempt(o, was=was, **q):
        return {"ok": False, "error": "no way there", "kind": "unreachable"} if o == "goto" and (q["to"][1] > 52 or q["to"][2] >= 1) else await was(o, **q)

    w.attempt = attempt
    r, f, changed = take(w, c, pos=(9, 52, -1))
    check("a known cave over the step, and no way into it: it is named, and nothing dug", f and "a cave or a gallery, at [1" in f.why and f.kind == "unreachable" and not changed, (r, f, changed))
# ---- known water and lava within ten blocks
for what in "lava", "water", "flowing_water":
    for far, left in (10, True), (11, False):
        w = place((11, 52, 0))
        w.put((11, 52, far), what); w.seen.add((11, 52, far))
        r, f, changed = take(w, (11, 52, 0), stand=list(S), near=one.NEAR)
        check(f"{what} known {far} blocks off: {'left, and nothing dug' if left else 'taken'}", (f and f"{what.split('_')[-1]} 10 blocks from it" in f.why and not DIGS(w) and not changed) if left else (f is None and sum(r["got"].values()) == 1), (r, f, changed))
check("that check is on unless somebody says otherwise", one.NEAR == 10 and inspect.signature(one.run).parameters["near"].default == 10)
w = place((11, 52, 0))
w.put((11, 52, 9), "water"); w.seen.discard((11, 52, 9))
r, f, changed = take(w, (11, 52, 0), stand=list(S), near=one.NEAR)
check("water nine blocks off that nobody has seen does not count: he can't know of it", f is None, (r, f))
w = place((11, 52, 0))
w.put((11, 52, 9), "water"); w.seen.discard((11, 52, 9))
was = w.attempt


async def attempt(o, was=was, w=w, **q):
    if o == "goto":
        w.seen.add((11, 52, 9))
    return await was(o, **q)


w.attempt = attempt
r, f, changed = take(w, (11, 52, 0), pos=(9, 52, -1), near=one.NEAR)
check("  seen only on his way there: left all the same", f and "water 9 blocks from it" in f.why and not DIGS(w), (r, f))
# ---- a wall at his back
back = {(4, 52, 0): {"id": "minecraft:stone"}, (5, 52, 1): {"id": "minecraft:stone"}}
check("a wall behind him, seen from the hole: braced; one beside him only: not", one.braced(back, (5, 52, 0), (8, 52, 0)) and not one.braced(back, (6, 52, 0), (8, 52, 0)) and one.braced(back, (5, 52, 0), (8, 52, 0)) and not one.braced(back, (5, 52, 0), (5, 52, 3)))
# In the floor of the gallery, one lower than his feet: he goes in for the drop, and only where it is shut in.
LOW = (12, 51, -1)
for what in "air", "lava", "flowing_water":
    for b in (12, 50, -1), (12, 51, 0), (12, 51, -2), (13, 51, -1):
        # (The last lies under the gallery: he sees it on his way there, and it is as with one known before.)
        w = place(LOW)
        w.seen.discard(b)
        w.put(b, what)
        r, f, changed = take(w, LOW, stand=list(S)) if b[0] == 12 else (None, None, None)
        b[0] == 12 and check(f"in the floor, {what} at {b} that nobody saw before: shut at once, and he does not go in", f and "is left" in f.why and w.get(LOW) == "minecraft:cobblestone" and changed <= {b} and w.pos != LOW, (r, f, changed))
        w = place(LOW)
        w.put(b, what)
        w.seen.add(b)
        r, f, changed = take(w, LOW, stand=list(S))
        check(f"  known before: not begun", f and w.get(LOW) == "Limonite Ore" and not DIGS(w), (r, f, changed))
w = place(LOW)
w.put((12, 50, -1), "minecraft:gravel"), w.put((12, 51, 0), "minecraft:gravel")
r, f, changed = take(w, LOW, stand=list(S))
check("in the floor, gravel under and beside it: had, and filled", f is None and sum(r["got"].values()) == 1 and not changed, (r, f, changed))
w = place(LOW)
w.put((13, 51, -1), "Limonite Ore"), w.seen.add((13, 51, -1))
r, f, changed = take(w, LOW, stand=list(S))
check("in the floor, the next cell is ore too: this one is had and filled, that one stands", f is None and not changed and w.get(LOW) == "minecraft:cobblestone" and w.get((13, 51, -1)) == "Limonite Ore", (r, f, changed))
r, f, changed = take(w, (13, 51, -1), stand=[12, 52, -1], pos=S)
check("  then that one, from the filled cell", f is None and not changed and sum(r["got"].values()) == 1, (r, f, changed))
for had in True, False:
    w = place(LOW)
    was = w.attempt

    async def attempt(o, was=was, w=w, had=had, **q):
        if o == "goto" and tuple(int(v // 1) for v in q["to"]) == LOW:
            if had:
                w.raw["gregtech:raw Limonite Ore"] = 1
            return {"ok": False, "error": "no way to it", "kind": "unreachable"}
        return await was(o, **q)

    w.attempt = attempt
    r, f, changed = take(w, LOW, stand=list(S))
    check(f"no way into the hole, {'but the drop came' if had else 'and no drop'}: told as it is, and filled", f and " is out, " in f.why and ("he has its drop" in f.why) == had and "is shut" in f.why and r["shut"] and bool(r.get("got")) == had and not changed, (r, f, changed))
# 'plain': nothing but the ore is opened, whatever else would do.
for name, w, c in (("a block behind the wall, where a step would do", place(STEP), STEP), ("over his head behind the wall", over(), OVER), ("in a cave's roof", cave(), ROOF)):
    r, f, changed = take(w, c, plain=True, **({"pos": (7, 52, 0)} if c == ROOF else {}))
    check(f"plain, {name}: left, and nothing opened", f and f.kind == "unreachable" and w.get(c) == "Limonite Ore" and not changed and not DIGS(w), (r, f, changed))
w = place((11, 52, 0))
r, f, changed = take(w, (11, 52, 0), plain=True, pos=(9, 52, -1))
check("plain, and beside a cell he can stand in: had, and filled", f is None and sum(r["got"].values()) == 1 and not changed, (r, f, changed))
for plain in False, True:
    w = place((11, 51, 0))
    w.put((11, 52, 0), "Limonite Ore"), w.seen.add((11, 52, 0))
    r, f, changed = take(w, (11, 51, 0), stand=list(S), plain=plain)
    check(f"covered by another ore, plain={plain}: that one is {'left, and so is this' if plain else 'taken first'}", (w.get((11, 52, 0)) == w.get((11, 51, 0)) == "Limonite Ore" and f and "another ore is in the way" in f.why and not changed) if plain else f is None and sum(r["got"].values()) == 2, (r, f, changed))
print(f"{len(FAILS)} failed" if FAILS else "all well")
