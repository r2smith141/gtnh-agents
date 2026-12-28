#!/usr/bin/env python3
"""scripts/routines/stair.py and tunnel.py in a pretend world of cells, with no server: python tests/stair.py

The body sees what lies open to a cell it has been in or has opened. Nothing here is shown to work in the game."""
import asyncio, contextlib, importlib.util, math, pathlib, re, sys, time, types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
from gtnh import Failed  # noqa: E402

spec = importlib.util.spec_from_file_location("stair", sys.argv[1] if len(sys.argv) > 1 else ROOT / "scripts" / "routines" / "stair.py")
stair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stair)
spec = importlib.util.spec_from_file_location("tunnel", ROOT / "scripts" / "routines" / "tunnel.py")
tunnel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tunnel)
PICK, COBBLE, STORE = "TConstruct:pickaxe", "minecraft:cobblestone", [-20, 65, 0]
SIDES = stair.SIDES


class World:
    def __init__(self, high=64, **cells):
        self.high, self.cells, self.seen = high, {}, set()
        self.pos, self.left, self.cobble, self.flint, self.chest = (-20, 65, 0), 113, 16, 0, {PICK: 2, "minecraft:flint": 3, COBBLE: 64}
        self.log, self.result, self.trips, self.hang, self.gone, self.name = [], {}, 0, None, None, "Ada"
        self.kept, self.late = {}, None  # (late: gravel that slides into a cell once the next one is out.)
        self.slow, self.stale = 0, {}    # (slow: so many looks at a block just dug still tell what it was, as in the game)
        self.run = types.SimpleNamespace(routines=types.SimpleNamespace(get=lambda n: stair, bind=lambda n, a: lambda body: stair.run(body, **a)))
        self.drowns, self.under, self.breath = None, False, 300     # (drowns: at so many blocks dug water stands over him, and the dig hangs)
        self.took, self.second, self.wore, self.runs, self.ran, self.shut_after = [], 0, 0, None, None, None
        self.dark = {}      # {cell: so many looks at it, once it lies open, tell nothing yet}
        self.eyes = False   # (Whether he sees only what a line from his eyes comes to, as in the game, and not round corners.)
        self.stuck = False  # (No way out of a cave, by a pillar neither.)

    def get(self, c):
        return self.cells.get(c) or ("air" if c[1] > self.high else "minecraft:stone")

    def put(self, c, k):
        self.cells[c] = k

    def open(self, c):
        return self.get(c) == "air"

    def see(self, c):
        """From an open cell: all that is open with it for a few cells, and what stands round that."""
        if self.eyes:
            return self.seen.add(c)
        todo, been = [(c, 0)], {c}
        while todo:
            c, d = todo.pop()
            self.seen.add(c)
            for s in SIDES:
                n = tuple(a + b for a, b in zip(c, s))
                self.seen.add(n)
                if self.open(n) and n not in been and d < 4:
                    been.add(n)
                    todo.append((n, d + 1))

    def looks(self, c):
        """Whether a line from his eyes comes to a side of a block through open cells only."""
        eye = self.pos[0] + .5, self.pos[1] + 1.62, self.pos[2] + .5
        if math.dist(eye, c) > 6:
            return False
        for s in SIDES:
            if not self.open(tuple(a + b for a, b in zip(c, s))):
                continue
            for u in (.1, .5, .9):
                for v in (.1, .5, .9):
                    r = iter((u, v))
                    to = [p + (.5 + .501 * d if d else next(r)) for p, d in zip(c, s)]
                    if all(self.open(q) for q in {tuple(math.floor(e + (t - e) * k / 60) for e, t in zip(eye, to)) for k in range(61)}):
                        return True
        return False

    def way(self, a, b, walk):
        """Whether a body gets there on foot: one up with room to jump, or one down."""
        fits = lambda c: self.open(c) and self.open((c[0], c[1] + 1, c[2])) and not self.open((c[0], c[1] - 1, c[2]))
        todo, been = [a], {a}
        while todo:
            c = todo.pop(0)
            if c == b:
                return True
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                for dy in (0, 1, -1):
                    n = (c[0] + dx, c[1] + dy, c[2] + dz)
                    if n in been or not fits(n) or dy == 1 and not self.open((c[0], c[1] + 2, c[2])) or dy == -1 and not self.open((n[0], n[1] + 2, n[2])):
                        continue
                    been.add(n)
                    todo.append(n)
        return False

    # ---- the body

    def say(self, *_):
        pass

    def memory(self, name):
        return self.kept.setdefault(name, {})

    def got(self, **k):
        self.result.update(k)

    @contextlib.asynccontextmanager
    async def turn(self, *_, **k):
        yield

    @contextlib.contextmanager
    def waiting(self, on):
        self.waits = True
        try:
            yield
        finally:
            self.waits = False

    async def air(self):
        """Full, till he digs with water over his head: then it goes down at every look."""
        if self.drowns and self.under:
            self.breath -= 20
        return self.breath

    async def pulse(self):
        return {"pos": [self.pos[0] + .5, self.pos[1], self.pos[2] + .5]}

    async def state(self):
        worn = [{"id": PICK, "meta": 99, "tool": {"TotalDurability": 113, "Damage": 113 - self.second, "HarvestLevel": 0}}] * bool(self.second)
        return {"inventory": worn + [{"id": PICK, "meta": 1, "tool": {"TotalDurability": 113, "Damage": 113 - self.left, "HarvestLevel": 0}}] * (self.left > 0)}

    async def block(self, at):
        await asyncio.sleep(0)
        c = tuple(at)
        if self.runs and c == self.runs[0] and self.get(c) == "air":
            self.runs = (c, self.runs[1] - 1)
            if self.runs[1] < 0:
                self.cells[c], self.ran, self.runs = "lava", time.monotonic(), None
        if self.dark.get(c) and any(self.open(tuple(a + b for a, b in zip(c, s))) for s in SIDES):
            self.dark[c] -= 1
            return {"ok": True, "seen": False}
        if self.eyes and c not in self.seen and self.looks(c):
            self.seen.add(c)
        if c not in self.seen:
            return {"ok": True, "seen": False}
        k = self.get(c)
        if self.stale.get(c, (0,))[0]:
            n, k = self.stale[c]
            self.stale[c] = n - 1, k
        k, _, meta = k.partition("@")
        return {"ok": True, "seen": True, "id": "minecraft:" + k if ":" not in k else k, "meta": int(meta or 0), "air": k == "air", "hardness": 1}

    async def find(self, what, **k):
        if what == stair.STATION:
            return [{"at": [-18, 65, 0]}]
        return [{"at": list(c), "id": k, "label": k} for c, k in self.cells.items() if "Ore" in k and c in self.seen]

    async def count(self, what):
        return self.cobble if "cobble" in what else self.flint

    async def fetch(self, store, take):
        assert self.pos == tuple(STORE), "not at the store"
        for k, n in take.items():
            if k == PICK and self.chest[PICK]:
                self.chest[PICK] -= 1
                self.left = 113
            elif "cobble" in k:
                self.cobble += n
            elif "flint" in k:
                n = min(n, self.chest[k])
                self.chest[k] -= n
                self.flint += n
        return {}

    async def come_to(self, place):
        assert self.pos == tuple(STORE) or self.pos[1] > self.high - 1, "left the stair other than by its head"
        self.trips += 1
        self.pos = tuple(place)

    async def stow(self, store, what=None):
        self.log.append(("stowed", None))

    async def goto(self, to, range=None, walk=False, **k):
        a = await self.attempt("goto", to=to, walk=walk)
        if not a["ok"]:
            raise Failed(a["error"], "unreachable")

    async def order(self, o, **q):
        a = await self.attempt(o, **q)
        if a.get("ok") is False:
            raise Failed(a["error"], a["kind"])
        return a

    async def attempt(self, o, **q):
        await asyncio.sleep(0)
        self.log.append((o, tuple(q["at"]) if "at" in q else None))
        if o == "ground":
            r = q["radius"]
            return {"west": q["at"][0] - r, "north": q["at"][1] - r, "low": self.high, "rows": ["0" * (2 * r + 1)] * (2 * r + 1)}
        if o == "goto":
            to = q["to"] if len(q["to"]) == 3 else [q["to"][0], self.high + 1, q["to"][1]]
            to = tuple(int(v // 1) for v in to)
            if (q.get("walk") or self.stuck and self.pos[1] < to[1] < self.high) and not self.way(self.pos, to, True):
                return {"ok": False, "error": f"no way to {to}", "kind": "unreachable"}
            if not q.get("walk") and self.pos[1] < to[1] < self.high:
                # (Out of a cave under a step: the mod breaks its way through the step's floor.)
                self.cells[(to[0], to[1] - 1, to[2])] = "air"
            self.pos = to
            self.see(to)
            self.see((to[0], to[1] + 1, to[2]))
            return {"ok": True}
        if o == "equip":
            self.hand = q["what"]
            return {"ok": True}
        if o in ("break", "dig"):
            c = tuple(q["at"])
            assert c in self.seen and not self.open(c), f"nothing to break at {c}"
            if self.late and c == (5, 60, 4):
                # (It hides the one below.)
                (up, into), self.late = self.late, None
                self.cells[into], self.cells[up] = "minecraft:gravel", "air"
                self.see(into)
                return {"ok": False, "error": f"the block at {c} is not in sight: minecraft:gravel is in the way", "kind": "other"}
            assert abs(c[0] - self.pos[0]) + abs(c[2] - self.pos[2]) <= 1, f"{c} is out of reach of {self.pos}"
            assert c != (self.pos[0], self.pos[1] - 1, self.pos[2]), "the block it stands on"
            if o == "break" and self.get(c) in ("hard", "Small Hard Ore") and not q.get("anyhow"):
                return {"ok": False, "error": "nothing carried gets the drops of hard (it wants a pickaxe of level 2)", "kind": "tool"}
            t = {"Tough Ore": 1500, "Small Tough Ore": 1500, "granite": 4500, "tough rock": 1500, "hard": 1500, "Small Hard Ore": 1500}.get(self.get(c), 30)
            if "ard" in self.get(c) and (o == "break" or not getattr(self, "hand", PICK).startswith(PICK)):
                t = 150  # (By hand: a pickaxe too weak for a block is ten times slower than that.)
            if t > 30 and o == "break" and not q.get("anyhow"):
                return {"ok": False, "error": f"nothing carried gets the drops of tough at {c} (it wants a pickaxe of level 2)", "kind": "tool"}
            if t > (q.get("ticks") or 1200 if o == "dig" else 1200):
                return {"ok": False, "error": f"tough would take {t} ticks with what is in hand", "kind": "other"}
            self.took.append(t)
            self.wore += getattr(self, "hand", PICK) in (PICK, PICK + "@99") and bool(self.second)
            assert t < 1201 or getattr(self, "waits", False), "the runner would take him for stuck"
            self.left -= 1
            assert self.left > 0, "the pickaxe broke"
            self.stale[c] = self.slow, self.get(c)
            self.cells[c] = "air"
            self.cobble += 1
            up = (c[0], c[1] + 1, c[2])
            while self.get(up) == "minecraft:gravel":  # (All above it comes down by one.)
                self.cells[(up[0], up[1] - 1, up[2])], self.cells[up] = "minecraft:gravel", "air"
                up = (up[0], up[1] + 1, up[2])
            self.see(c)
            if o == "dig":
                return {"ok": self.gone != c, "error": "", "kind": "other"}
            if self.open(c) and self.open((c[0], c[1] + 1, c[2])) and self.get((c[0], c[1] - 1, c[2])) not in ("air", "lava", "flowing_water"):
                self.pos = c  # (After what it dropped.)
            elif self.get((c[0], c[1] - 1, c[2])) == "air":
                while self.get((c[0], c[1] - 1, c[2])) == "air":  # (And down into the cave it opened on.)
                    c = (c[0], c[1] - 1, c[2])
                self.pos = c
                self.see(c)
                return {"ok": True}
            if self.gone == c:
                return {"ok": False, "error": "could not come to what fell of it", "kind": "unreachable"}
            if c[1] >= self.pos[1] and not self.open(up) and self.hang != c:
                # (What it dropped lies in a hole one block high: the mod digs its way in, through the block over it.)
                if "Tough" in self.get(up):
                    return {"ok": False, "error": "could not come to what fell of it", "kind": "unreachable"}
                self.cells[up] = "air"
                self.see(up)
                self.pos = c
            if self.hang == c:
                await asyncio.sleep(3600)
            return {"ok": True}
        if o == "place":
            c = tuple(q["at"])
            if not self.cobble:
                return {"ok": False, "error": "no cobblestone is carried", "kind": "missing"}
            assert c not in (self.pos, (self.pos[0], self.pos[1] + 1, self.pos[2])), "it stands there"
            self.cobble -= 1
            if self.ran and self.shut_after is None:
                self.shut_after = time.monotonic() - self.ran
            self.cells[c] = COBBLE
            return {"ok": True}
        if o == "mend":
            if self.flint:
                self.flint -= 1
                self.left = min(113, self.left + 96)
            return {"ok": True}
        if o == "stop":
            return {"ok": True}
        raise AssertionError(o)


FAILS = []


def check(what, ok, got=""):
    print("ok  " if ok else "FAIL", what, "" if ok else got)
    if not ok:
        FAILS.append(what)


def go(w, **q):
    w.result = {}
    asyncio.run(asyncio.wait_for(stair.run(w, **{"at": [4, 2], "bottom": 44, "store": STORE, "pocket": 0, **q}), 60))
    return w.result


def shape(w, r):
    """Every step of it there, and no block out but those of the stair."""
    x0, z0 = r["start"]
    ring = stair.edge(r["box"], r["start"])
    steps = [(ring[i % len(ring)][0], r["top"] - i, ring[i % len(ring)][1]) for i in range(r["steps"] + 1)]
    want = {c for s in steps[1:] for c in stair.opened(s)}
    out = {c for c, k in w.cells.items() if k == "air"}
    return {c for c in want if not w.open(c)}, {c for c in out if c not in want and c not in set(stair.opened(steps[0]))}


w = World()
r = go(w)
check("down 21 steps and back up on foot", r["steps"] == r["of"] == 21 and r["walked_up"] and r["stopped"] is None and w.pos == tuple(STORE) and w.log[-1][0] == "stowed", r)
check("  nothing is dug but the stair, though the mod digs its way to what a block dropped", shape(w, r) == (set(), set()), shape(w, r))
check("  the edge of [212, 358, 220, 360] from 212 360 is the way scouting went", stair.edge([212, 358, 220, 360])[:12] == [(x, 360) for x in range(212, 221)] + [(220, 359), (220, 358), (219, 358)])
w = World()
r = go(w, bottom=10)
check("55 steps, three times round: the pickaxe is mended on the way, and never broken", r["steps"] == 55 and r["walked_up"] and shape(w, r) == (set(), set()) and w.chest["minecraft:flint"] < 3, (r, w.chest))
w = World()
w.chest["minecraft:flint"] = 0
r = go(w, bottom=10)
check("  with no flint another one is fetched", r["steps"] == 55 and w.chest[PICK] < 2, (r, w.chest))
w = World()
w.chest.update({"minecraft:flint": 0, PICK: 0})
try:
    go(w, bottom=10)
    check("  with neither it fails, out of the stair", False)
except Failed as f:
    check("  with neither it fails, out of the stair", f.kind == "missing" and w.pos == tuple(STORE), (f.kind, w.pos))

# (From 0 4 the stair goes east: step 5 has its feet at 5 60 4. What lies beside, over and under it, and in it.)
for what, block, why in (("lava", "lava", "lava"), ("flowing water", "flowing_water", "water"), ("a cave", "air", "a cave")):
    for where, c in (("beside", (5, 61, 5)), ("under", (5, 59, 4)), ("over", (5, 63, 4)), ("in", (5, 61, 4))):
        w = World()
        w.put(c, block)
        if block == "air":
            w.put((c[0], c[1], c[2] + (1 if where != "in" else 0)), "air")
        r = go(w)
        s = r["stopped"]
        opened = [x for x in stair.opened((5, 60, 4)) if w.open(x) and x != c]
        check(f"{what} {where} a step: stops before it, says where, shuts it, walks up", s and s["why"] == why and s["shut"] and s["step"] in (4, 5) and r["walked_up"] and not (opened and s["step"] == 5), (s, opened))
        before = len([1 for o in w.log if o[0] in ("break", "dig")])
        s2 = go(w)["stopped"]
        check("  a second time it stops there again, and opens nothing", s2 and s2["at"] == s["at"] and len([1 for o in w.log if o[0] in ("break", "dig")]) == before, (s, s2))
for roof in "minecraft:stone", "Big Ore":
    w = World()
    for y in (56, 57, 58, 59):
        w.put((5, y, 4), "air")
    w.put((5, 60, 4), roof)
    r = go(w)
    s = r["stopped"]
    check(f"the last cell of a step ({roof}) is the roof of a deep cave: he stays on his step, shuts it, and walks up", s["why"] == "a cave" and s["step"] == 5 and s["shut"] and r["walked_up"] and not w.open((5, 60, 4)) and "open" not in r and not [c for c in w.log if c[0] == "goto" and c[1]], s)
for y in 62, 61, 60:
    for kind in "Tough Ore", "Small Tough Ore":
        w = World()
        w.put((5, y, 4), kind)
        r = go(w, hard=2000)
        check(f"{kind} in a step at {y}, hard: broken for nothing, and on", r["steps"] == 21 and r["lost"] == [[5, y, 4]] and shape(w, r) == (set(), set()), r)
        w = World()
        w.put((5, y, 4), kind)
        r = go(w)
        check(f"  not asked for, it stops there", r["stopped"]["step"] == 5 and not w.open((5, y, 4)), r)
for y in 62, 61, 60:
    # (Hana's at 266 61 410: broken for nothing at the height of the feet, its far side is past what the eyes can see from the step before.)
    w = World()
    w.eyes = True
    w.put((5, y, 4), "Tough Ore")
    r = go(w, hard=2000)
    check(f"  with eyes that see no more than eyes do, at {y}: the same", r["steps"] == 21 and r["lost"] == [[5, y, 4]] and shape(w, r) == (set(), set()), r)
    if y == 61:
        check("    filled at once, before anything else is opened", ("place", (5, 61, 4)) in w.log and w.log[w.log.index(("place", (5, 61, 4))) - 1] == ("dig", (5, 61, 4)) and w.log.index(("place", (5, 61, 4))) < w.log.index(("dig", (5, 62, 4))), w.log)
        digs = [o[1] for o in w.log if o[0] in ("dig", "break") and o[1][0] == 5]
        check("    and dug again only once the block over it is out", (5, 62, 4) in digs and digs.index((5, 62, 4)) < len(digs) - 1 - digs[::-1].index((5, 61, 4)) and (5, 63, 4) not in digs, digs)
w = World()
w.eyes = True
w.put((5, 61, 4), "Tough Ore")
w.put((6, 61, 4), "lava")
r = go(w, hard=2000)
s = r["stopped"]
check("  lava past it that he cannot see from there: seen before he goes in, and shut", s and s["why"] == "lava" and s["shut"] and not w.open((5, 61, 4)) and s["feet"] == [4, 61, 4] and r["walked_up"], s)
w = World()
w.eyes = True
w.put((5, 61, 4), "Tough Ore")
w.put((6, 61, 4), "lava")
w.dark[(6, 61, 4)] = 10 ** 9
s = go(w, hard=2000)["stopped"]
check("  and what nobody ever sees there is not gone in beside", s and s["why"] == "what is beside it cannot be seen" and s["shut"] and not w.open((5, 61, 4)) and s["feet"] == [4, 61, 4], s)
for stuck in (False, True):
    # (In the game at 216 33 346 the digger went down into a cave after the cobblestone. The cell in the middle may still be such a roof.)
    w = World()
    for y in (56, 57, 58, 59, 60):
        w.put((5, y, 4), "air")
    w.stuck = stuck
    r = go(w)
    s = r["stopped"]
    if stuck:
        check("  even with no way out of there: he does not go down after what it dropped, shuts the hole from his step, and walks up",
              s["why"] == "a cave" and s["shut"] and not w.open((5, 61, 4)) and r["walked_up"] and w.pos == tuple(STORE), (r, w.pos))
    else:
        check("  the cell before it is the roof: he stays on his step, shuts it, and walks up",
              s["why"] == "a cave" and s["step"] == 5 and s["shut"] and r["walked_up"] and not w.open((5, 61, 4)) and not w.open((4, 60, 4)) and "open" not in r, (s, w.pos, r.get("open")))
for c, by in ((5, 61, 4), (5, 61, 5)), ((5, 60, 4), (5, 60, 5)):
    w = World()
    w.put(by, "flowing_water")
    w.gone = c
    s = go(w)["stopped"]
    check("water let in by a block whose drop is not to be had: it is shut all the same", s and s["why"] == "water" and s["step"] == 5 and s["shut"] and not w.open(c), s)
w = World()
w.cobble, w.chest[COBBLE] = 0, 0
try:
    go(w, store=None)
    check("with nothing to shut a hole with, none is dug", False)
except Failed as f:
    check("with nothing to shut a hole with, none is dug", f.kind == "missing" and "break" not in [o for o, _ in w.log], f.kind)
w = World()
w.put((5, 61, 5), "air")
check("a hollow told of is no cave", go(w, old=[[5, 61, 5, 5, 61, 5]])["steps"] == 21)
for top in (62, 63, 64):
    w = World()
    for y in range(62, top + 1):
        w.put((5, y, 4), "minecraft:gravel")
    r = go(w)
    check(f"{top - 61} gravel that comes down is dug away, and what it leaves is no cave", r["steps"] == 21 and r["stopped"] is None, r)
for into in ((5, 61, 4), (5, 62, 4)):
    w = World()
    w.put((5, 63, 4), "minecraft:gravel")
    w.late = ((5, 63, 4), into)
    w.cells[(5, 63, 4)] = "loose"   # (It comes down only when the lowest cell is to be dug.)
    r = go(w)
    check(f"gravel that slides in at {into} before the last cell is dug: it is dug away, and the stair goes on", r["steps"] == 21 and r["stopped"] is None and w.late is None and r["gaps"] == [[5, 63, 4, 5, 63, 4]], r)
w = World()
for y in (62, 63, 64):
    w.put((5, y, 4), "minecraft:gravel")
w.put((6, 64, 4), "lava")
w.seen.add((6, 64, 4))
s = go(w)["stopped"]
check("lava beside the room that gravel left: stops there, and shuts the step", s and s["why"] == "lava" and s["at"] == [6, 64, 4] and s["shut"], s)
w = World()
for y in (62, 63, 64):
    w.put((5, y, 4), "minecraft:gravel")
w.put((5, 60, 4), "hard")
r = go(w)
check("a run that stops under the room gravel left names it", "too weak" in r["stopped"]["why"] and r["gaps"], r)
kept, w.kept = w.kept, {}
check("  and the gap over the step is shut as well, so the next one meets no cave", not w.open((5, 63, 4)) and "too weak" in go(w)["stopped"]["why"], w.result)
w.kept = kept
check("  and does not, as it is kept in mind", "too weak" in go(w)["stopped"]["why"], w.result)
w = World()
w.put((5, 61, 4), "hard")
r = go(w)
check("a block too hard for the pickaxe stops it", r["stopped"] and "too weak" in r["stopped"]["why"] and r["walked_up"], r)
w = World()
w.put((5, 61, 4), "Small Hard Ore")
r = go(w)
check("  a small ore too hard for it is broken for nothing", r["steps"] == 21 and r["lost"] == [[5, 61, 4]], r)
check("    by hand, which is quicker than a pickaxe too weak for it", 1500 not in w.took and 150 in w.took, w.took)
w = World()
w.second = 14  # (The worn one is the first of the two.)
r = go(w)
check("of two pickaxes carried the one that is not worn is taken to hand, each time", r["steps"] == 21 and w.wore == 0, (r, w.wore))
for c, side in ((5, 61, 4), (5, 61, 3)), ((5, 60, 4), (5, 60, 3)):
    # (The lava is behind a side that is never seen: it is known only once it has run into the hole.)
    w = World()
    w.put(side, "lava")
    w.dark[side], w.runs = 10 ** 9, (c, 3)
    began = time.monotonic()
    r = go(w, top=65)
    s = r["stopped"]
    check(f"lava out of a side nobody sees, into the hole at {c}: it is shut as soon as it is in it", s and s["why"] == "lava" and s["shut"] and not w.open(c) and w.ran and w.shut_after < 0.6, (r, w.shut_after))
w = World()
w.put((5, 61, 5), "Limonite Ore")
w.put((5, 60, 5), "Limonite Ore")
w.put((9, 50, 9), "Hidden Ore")
r = go(w)
check("ore in its walls is told of, and none that nobody saw", list(r["ores"]) == ["Limonite Ore"] and r["ores"]["Limonite Ore"]["seen"] == 2, r["ores"])
w = World()
r = go(w, bottom=55)
n = len(w.log)
r = go(w, bottom=44, top=65)
again = [c for o, c in w.log[n:] if o in ("break", "dig")]
check("given again it goes on where it ended", r["steps"] == 21 and 22 <= len(set(again)) <= 33 and max(c[1] for c in again) <= 56, (r, len(again)))
w = World()
w.high = 64
w.put((3, 61, 4), "air")
w.put((3, 60, 4), "air")
r = go(w, start=[4, 4])
check("another start, on the edge", r["start"] == [4, 4] and r["steps"] == 21, r)


async def called_off():
    w = World()
    w.put((5, 61, 5), "lava")
    w.hang = (5, 61, 4)
    t = asyncio.ensure_future(stair.run(w, at=[4, 2], bottom=44))
    for _ in range(4000):
        await asyncio.sleep(0)
        if w.open(w.hang):
            break
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        pass
    return w, t.cancelled()


w, off = asyncio.run(called_off())
check("called off just as lava is let in: it is shut, and the body stands on a step", off and not w.open((5, 61, 4)) and w.pos == (4, 61, 4), (off, w.get((5, 61, 4)), w.pos))
for q in ({"at": None}, {"box": [0, 0, 1, 9]}, {"bottom": 3}, {"start": [4, 2]}, {"bottom": 90}):
    try:
        go(World(), **q)
        check(f"{q} is refused", False)
    except Failed as f:
        check(f"{q} is refused", f.kind == "args", f.kind)
w = World()
w.slow = 2
r = go(w)
check("a block just dug is still told as it was for a moment: that is no gravel", r["steps"] == 21 and "gaps" not in r and shape(w, r) == (set(), set()), r)

# ---- the tunnel: from the foot of a stair and of a branch off it, 8 east and 4 north, with a look at each side of it

A, B = {"box": [0, 0, 8, 4], "start": [0, 4], "top": 65}, {"box": [4, -4, 8, 4], "start": [8, 4], "top": 57}
FOOT, WAY = [8, 52, -1], [[8, 52, -1], [16, 52, -1], [16, 52, -5]]


def dug():
    w = World()
    steps = tunnel.down([A, B], FOOT, stair.edge)
    w.cells.update({c: "air" for s in steps for c in stair.opened(s)})
    for x, y, z in steps:
        w.see((x, y, z))
    return w


def bore(w, **q):
    w.result = {}
    asyncio.run(asyncio.wait_for(tunnel.run(w, **{"way": WAY, "stairs": [A, B], "store": STORE, "pocket": 0, **q}), 60))
    return w.result


CELLS = tunnel.corners(WAY)[1:]
TWO = {(x, y + k, z) for x, y, z in CELLS for k in (0, 1)}
opens = lambda w, was: {c for c, k in w.cells.items() if k == "air"} - was
N = 13      # (steps down to the foot)
w = dug()
was = opens(w, set())
w.slow = 2
r = bore(w)
check("12 blocks of tunnel from the foot of two stairs, and back up on foot", r["steps"] == r["of"] == N + 12 and r["walked_up"] and r["stopped"] is None and w.pos == tuple(STORE), r)
check("  two high, and nothing else is opened", opens(w, was) == TWO and "gaps" not in r, opens(w, was) ^ TWO)
n = len(w.log)
r = bore(w)
check("  given again there is nothing left to dig", r["dug"] == 0 and r["walked_up"] and not [o for o, c in w.log[n:] if o in ("break", "dig")], r)
# (Plants come up on an old ramp under the sky, and he walks through them: not through those that hurt or hold him.)
spot = next(c for c, k in sorted(w.cells.items(), key=lambda e: -e[0][1]) if k == "air" and w.high - 4 < c[1] < w.high and c in w.seen)
bare = w.open
for what, goes in (("minecraft:tallgrass@1", True), ("minecraft:snow_layer@0", True), ("BiomesOPlenty:foliage@1", True), ("BiomesOPlenty:foliage@7", False),
                   ("BiomesOPlenty:flowers@2", False), ("BiomesOPlenty:flowers2@2", False), ("minecraft:snow_layer@3", False), ("minecraft:fire@0", False),
                   ("minecraft:web@0", False), ("minecraft:cactus@0", False), ("minecraft:vine@1", False), ("minecraft:brown_mushroom_block@0", False),
                   ("minecraft:gravel@0", False)):
    w.cells[spot] = what
    w.open = lambda c: bare(c) or c == spot and not re.search("layer@3|cactus|block|gravel", what)     # (The rest lets a body in, to its harm.)
    n, r, why = len(w.log), None, None
    try:
        r = bore(w)
    except Failed as f:
        why = str(f)
    dug_there = [o for o, c in w.log[n:] if o in ("break", "dig")]
    if goes:
        check(f"  {what} on the old way: he goes through it, and digs nothing", r and r["dug"] == 0 and r["walked_up"] and not dug_there, (r, why, spot))
    else:
        check(f"  {what} on the old way: refused before anything is dug, and the words name it", why and f"({what.removesuffix('@0')} at {list(spot)})" in why and not dug_there, (r, why))
for what, block, why in (("lava", "lava", "lava"), ("water", "flowing_water", "water"), ("a cave", "air", "a cave")):
    for where, c in (("beside", (12, 53, 0)), ("over", (12, 54, -1)), ("under the floor", (12, 50, -1)), ("in the floor", (12, 51, -1)), ("in", (12, 52, -1))):
        w = dug()
        was = opens(w, set())
        w.put(c, block)
        w.seen.add(c) if where == "under the floor" else None    # (Seen from a cave below. What nobody has seen under a floor cannot be told.)
        r = bore(w)
        s = r["stopped"]
        left = opens(w, was) - {c}
        ok = s and s["why"] == why + (" under the floor" if where == "under the floor" and block == "air" else "") and s["at"] == list(c) and s["shut"] and r["walked_up"]
        check(f"{what} {where} of the tunnel: stops, shuts, walks up", ok and left <= {(x, 52 + k, -1) for x in range(9, 12) for k in (0, 1)}, (s, left))
for c in (12, 53, 0), (12, 52, -2), (13, 52, -1):
    for looks in 4, 14, 10 ** 9:
        w = dug()
        was = opens(w, set())
        w.put(c, "lava" if looks < 100 else "minecraft:stone")
        w.dark[c] = looks
        r = bore(w)
        s, left = r["stopped"], opens(w, was) - {c}
        check(f"{'lava' if looks < 100 else 'rock'} at {c} seen {'after %d looks' % looks if looks < 100 else 'by nobody'}: he does not go in beside it",
              s and s["why"] == ("lava" if looks < 100 else "what is beside it cannot be seen") and s["at"] == list(c) and s["shut"] and left <= {(x, 52 + k, -1) for x in range(9, 12) for k in (0, 1)}, (s, left))
for hard, seen in (((12, 53, -1),), "head"), (((12, 52, -1),), "feet"):
    w = dug()
    was = opens(w, set())
    for c in hard:
        w.put(c, "Limonite Ore")
    r = bore(w)
    check(f"an ore in the way at the {seen}: it is had, and nothing over it is opened", r["steps"] == N + 12 and opens(w, was) == TWO and ("dig", hard[0]) in w.log, opens(w, was) ^ TWO)
w = dug()
w.put((12, 53, -1), "Limonite Ore")
w.put((12, 52, -1), "Limonite Ore")
r = bore(w)
check("ore in both cells: it ends there, and leaves them", r["stopped"]["why"] == "ore all over the way" and not w.open((12, 52, -1)) and r["ores"]["Limonite Ore"]["seen"] == 2 and r["walked_up"], r)
for cells in ((12, 53, -1),), ((12, 52, -1),), ((12, 53, -1), (12, 52, -1)):
    for kind, hard, why in ("Tough Ore", 0, "too weak"), ("Tough Ore", 2000, None), ("Tough Ore", 1400, "would take 1500"), ("granite", 2000, "too weak"), ("tough rock", 2000, "too weak"):
        w = dug()
        was = opens(w, set())
        for c in cells:
            w.put(c, kind)
        r = bore(w, hard=hard)
        s = r["stopped"]
        if why:
            check(f"{kind} at {cells}, hard {hard}: it stops there", s and (why in s["why"] or "all over" in s["why"]) and "lost" not in r and all(not w.open(c) for c in cells) and r["walked_up"], r)
        else:
            check(f"{kind} at {cells}, hard {hard}: broken for nothing, told, and on; nothing else opened", s is None and r["steps"] == N + 12 and sorted(map(tuple, r["lost"])) == sorted(cells) and opens(w, was) == TWO, r)
w = dug()
was = opens(w, set())
w.put((12, 53, -1), "Limonite Ore")
w.put((12, 52, -1), "Limonite Ore")
r = bore(w, hard=2000)
check("ore in both cells that the pickaxe can get, hard 2000: on through it, nothing lost, nothing opened over it", r["stopped"] is None and r["steps"] == N + 12 and "lost" not in r and opens(w, was) == TWO, (r, opens(w, was) ^ TWO))
w = dug()
w.put((12, 53, -1), "Tough Ore")
w.put((12, 53, 0), "lava")
w.dark[(12, 53, 0)] = 3
s = bore(w, hard=2000)["stopped"]
check("  with lava behind it that shows only then: shut again", s and s["why"] == "lava" and s["shut"] and not w.open((12, 53, -1)), s)
w = dug()
w.put((12, 53, -1), "Tough Ore")
w.put((12, 53, 0), "lava")
w.dark[(12, 53, 0)] = 1000
s = bore(w, hard=2000)["stopped"]
check("  with something behind it that stays dark: shut again within a second, not left open till it shows", s and s["why"] == "what is beside it cannot be seen" and s["shut"] and not w.open((12, 53, -1)) and w.dark[(12, 53, 0)] > 980, (s, w.dark))
w = dug()
w.put((12, 53, -1), "Tough Ore")
w.put((12, 53, 0), "lava")
real, w.lit = w.attempt, False
async def told(order, **q):
    if order in ("break", "dig") and tuple(q["at"]) == (12, 53, -1) and not w.lit:
        w.lit = True
        w.seen.add((12, 53, 0))
    return await real(order, **q)
w.attempt = told
s = bore(w, hard=2000)["stopped"]
check("  with lava behind it that comes to be known after the step was begun: it is not broken at all", w.lit and s and s["why"] == "lava" and w.get((12, 53, -1)) == "Tough Ore", (s, w.get((12, 53, -1))))
w = dug()
for y in (54, 55):
    w.put((12, y, -1), "minecraft:gravel")
r = bore(w)
check("gravel over the tunnel is dug away, its room is told, and the tunnel goes on", r["steps"] == N + 12 and r["gaps"] and r["stopped"] is None, r)
w = dug()
w.left = 20
r = bore(w)
check("the pickaxe worn on the way: up on foot, mended, and on", r["steps"] == N + 12 and w.chest["minecraft:flint"] < 3 and r["walked_up"], (r, w.chest))
w = dug()
w.put((8, 58, 4), COBBLE)
for q, kind in (({}, "unreachable"), ({"stairs": [A]}, "args"), ({"stairs": [{**A, "top": None}, B]}, "args"), ({"way": [[8, 52, -1], [9, 52, -4]]}, "args"), ({"way": [FOOT]}, "args"), ({"way": [[8, 52, -1], [8, 51, -5]]}, "args")):
    n = len(w.log)
    try:
        bore(w, **q)
        got = None
    except Failed as f:
        got = f.kind
    check(f"{q or 'the stair is shut somewhere'}: refused before anything is dug", got == kind and not [o for o, c in w.log[n:] if o in ("break", "dig")], got)
w = World()
stair.GASP, plain = 0.005, w.attempt


async def wet(o, **a):
    if o in ("break", "dig") and w.drowns is not None and not w.under:
        w.drowns -= 1
        if w.drowns < 0:
            w.under = True
            await asyncio.sleep(60)
    if o == "stop":
        w.under = False
    return await plain(o, **a)
w.attempt, w.drowns = wet, 25
r = go(w)
check("short of air under water: the dig is left at once, and he goes up by the stair", (r["stopped"] or {}).get("why", "").startswith("water: he was short of air") and w.breath >= 160 and r["walked_up"] is True and 5 < r["steps"] < 15 and w.pos == tuple(STORE), (r, w.breath, w.pos))


class LateTop(World):
    """The cell over the one just dug is told as gravel for some looks yet, and one side of the cell under it lies behind the gravel that came down."""
    lags = 6

    async def block(self, at):
        if tuple(at) == (6, 61, 4) and not self.open((5, 61, 4)):
            return {"ok": True, "seen": False}
        if tuple(at) == (5, 62, 4) and self.get((5, 62, 4)) == "air" and self.lags:
            self.lags -= 1
            return {"ok": True, "seen": True, "id": "minecraft:gravel", "air": False, "hardness": 1}
        return await super().block(at)


for what in "lava", "flowing_water":
    w = LateTop()
    w.cells.update({(5, y, 4): "minecraft:gravel" for y in (60, 61, 62)})
    w.put((5, 62, 5), what)
    r = go(w)
    check(f"gravel slides down inside the step and leaves its top cell open, {what} beside that: that one is shut as well", r["stopped"] and r["stopped"]["shut"] is True and r["stopped"]["step"] == 5 and not any(w.open((5, y, 4)) for y in (60, 61, 62)), (r, [w.get((5, y, 4)) for y in (60, 61, 62)]))
print(f"{len(FAILS)} failed" if FAILS else "all well")
sys.exit(bool(FAILS))
