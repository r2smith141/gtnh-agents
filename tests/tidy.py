#!/usr/bin/env python3
"""scripts/routines/tidy.py against a pretend body, with no server: python tests/tidy.py   Nothing here is shown to work in the game."""
import asyncio, importlib.util, pathlib, sys, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("tidy", ROOT / "scripts" / "routines" / "tidy.py")
tidy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tidy)
HOME = [0, 64, 0]


class Body:
    """Ground at y 63 everywhere. It goes up to a log on a pillar beside it."""

    def __init__(self, logs, dirt=0, chest=64, hard=(), slow=0):
        self.cells, self.dirt, self.chest, self.hard, self.slow = {tuple(p): "minecraft:log" for p in logs}, dirt, chest, set(hard), slow
        self.pos, self.result, self.kept, self.tried, self.stowed, self.clock, self.above = [0.5, 64, 0.5], {}, {}, [], None, 0, 0
        self.endless, self.stops = (), 0    # (logs to which a way is reckoned without end; how often he was told to stop)
        self.claimed, self.longest = (), 0  # (x of the ground that is somebody's; the most ticks a log was given)

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    def memory(self, name): return self.kept
    async def come_to(self, p): self.pos = [p[0] + .5, 64, p[2] + .5]
    async def pulse(self): return {"pos": self.pos}
    async def count(self, what): return self.dirt
    async def find(self, what, **k): return [{"at": list(p)} for p, k in self.cells.items() if "log" in k]
    async def block(self, at): return {"seen": True, "id": self.cells.get(tuple(at), "minecraft:air")}
    async def stow(self, store, what): self.stowed = what

    async def pocket(self, store, count, spare):
        if self.chest >= spare:
            self.chest, self.dirt = self.chest - (count - self.dirt), count

    async def order(self, o, at, radius):
        assert o == "ground"
        return {"west": at[0] - radius, "north": at[1] - radius, "low": 63, "rows": ["".join("#" if at[0] - radius + i in self.claimed else "0" for i in range(2 * radius + 1))] * (2 * radius + 1)}

    async def attempt(self, o, at=None, ticks=None):
        if o == "stop":
            self.stops += 1
            return {"ok": True}
        assert o == "break" and ticks > 0
        p = tuple(at)
        if self.cells.get(p) == "minecraft:dirt":
            del self.cells[p]
            on = [int(v // 1) for v in self.pos] == [p[0], p[1] + 1, p[2]]
            self.above += not on and p[1] > 67
            self.dirt, self.pos = self.dirt + 1, [self.pos[0], p[1], self.pos[2]] if on else self.pos
            return {"ok": True}
        self.tried.append(p)
        self.longest = max(self.longest, ticks)
        self.clock += self.slow
        if p in self.endless:
            await asyncio.sleep(60)
        if p in self.hard:
            return {"ok": False, "kind": "unreachable", "error": "no way"}
        top = max(64, p[1] - 4)
        if self.pos[1] >= top and abs(p[0] + .5 - self.pos[0]) <= 3 and abs(p[2] + .5 - self.pos[2]) <= 3:  # (within reach already)
            del self.cells[p]
            return {"ok": True, "gained": {"minecraft:log@0": 1}}
        for y in range(64, top):
            if self.dirt and (p[0] + 1, y, p[2]) not in self.cells:
                self.cells[p[0] + 1, y, p[2]], self.dirt = "minecraft:dirt", self.dirt - 1
        self.pos = [p[0] + 1.5, top, p[2] + .5]
        del self.cells[p]
        return {"ok": True, "gained": {"minecraft:log@0": 1, "minecraft:dirt@0": 1}}


failed = 0


def check(what, ok, got=""):
    global failed
    failed += not ok
    print("ok  " if ok else "FAIL", what, "" if ok else got)


def go(b, **q):
    b.result, real = {}, time.monotonic
    tidy.time.monotonic = lambda: real() + b.clock
    try:
        b.result.update(asyncio.run(asyncio.wait_for(tidy.run(b, HOME, **q), 20)) or {})
    finally:
        tidy.time.monotonic = real
    return b.result


top = lambda x, z, y=72: [(x, y, z), (x, y + 1, z), (x + 1, y + 2, z)]
tree = [(5, y, 5) for y in range(64, 74)]
b = Body(top(20, 0) + top(10, 0) + tree)
r = go(b)
check("both treetops come down, the nearest first", r["cleared"] == 2 and r["got"] == 6 and b.tried[0][0] in (10, 11), (r, b.tried))
check("  the tree that stands is left", all(p in b.cells for p in tree) and r["hanging"] == 2, b.cells)
check("  no pillar is left", "minecraft:dirt" not in b.cells.values() and b.dirt == 16, (b.cells, b.dirt))
check("  the logs go into the store, and not the blocks to climb with", b.stowed == ["minecraft:log@0"], b.stowed)
b = Body(top(10, 0) + [(10, y, 0) for y in range(67, 72)])
check("a top joined to logs near the ground is of a tree that stands", go(b)["hanging"] == 0 and not b.tried, b.tried)
b = Body([p for x in (10, 16, 22, 28) for p in top(x, 0)])
check("no more than three in one go", go(b)["cleared"] == 3 and len(b.tried) == 9, b.result)
b = Body([(x, 76, 0) for x in range(10, 19, 2)])
go(b)
check("  nor along a wide one: each comes down before the next goes up, not from beside it", "minecraft:dirt" not in b.cells.values() and not b.above, (b.above, b.cells))
b = Body(top(10, 0))
b.endless, each, grace = [(10, 72, 0)], tidy.EACH, tidy.GRACE
tidy.EACH = tidy.GRACE = .05
r = go(b)
tidy.EACH, tidy.GRACE = each, grace
check("a reckoning that does not end is called off, and the next log is gone to", b.stops == 1 and r["got"] == 2 and r["left"] == 1, (b.stops, r))
b = Body(top(10, 0) + top(24, 0))
b.claimed = range(7, 15)
go(b, crowns=1)
check("one over claimed ground comes after one farther off with open ground under it", b.tried[0][0] in (24, 25) and len(b.tried) == 3, b.tried)
check("  and no log gets more than half a minute", b.longest == 600, b.longest)
check("  but its turn comes", go(b, crowns=1)["got"] == 3 and b.tried[-1][0] in (10, 11), b.tried)
b = Body([])
b.cells = {(11, y, 0): "minecraft:dirt" for y in (64, 65)}
asyncio.run(tidy.down(b, {(11, 0): 63}, [(11, 70, 0)]))
check("  nor the foot of one whose top is gone", "minecraft:dirt" not in b.cells.values(), b.cells)
b = Body(top(10, 0), chest=20)
r = go(b)
check("with no blocks to climb with nobody goes up", not b.tried and "nobody goes up" in r["note"] and not b.kept, r)
b = Body(top(10, 0), dirt=9, chest=0)
check("  nine in hand are enough", go(b)["cleared"] == 1, b.result)
b = Body(top(10, 0) + top(20, 0), slow=130)
r = go(b)
check("a crown that takes too long is given up, and the next one begun", r["given_up"] == 2 and r["got"] == 4 and r["left"] == 2, r)
n = len(b.tried)
check("  and not tried again at once", go(b)["got"] == 0 and len(b.tried) == n, b.result)
b.kept = {k: t - 7300 for k, t in b.kept.items()}
b.slow = 0
check("  but two hours later", go(b)["got"] == 2, b.result)
many = [(10 + i, 72, 0) for i in range(8)]
b = Body(many, hard=many)
check("three logs in a row out of reach: given up", go(b)["given_up"] == 1 and len(b.tried) == 3 and b.result["left"] == 8, b.result)
check("nothing hangs: done, and says so", "no treetop" in go(Body(tree))["note"])
print("all well" if not failed else f"{failed} failed")
sys.exit(bool(failed))
