#!/usr/bin/env python3
"""scripts/routines/ore.py, the way out of a current with lava coming, in a pretend world that keeps the time: python tests/ore_current.py [rooms]
A room of random shape, a spring one block behind him, and lava that comes down out of a hole two or three blocks before him a second after
the water. Every room is played, also those out of which there is no way. Nothing here is shown to work in the game, and three things are
harder than there: the lava never turns to stone in the water, it kills at the first touch, and the hole stays open for six seconds."""
import asyncio, importlib.util, math, pathlib, random, sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
spec = importlib.util.spec_from_file_location("ore", HERE.parent / "scripts" / "routines" / "ore.py")
one = importlib.util.module_from_spec(spec)
spec.loader.exec_module(one)
TICK, STAND, WADE = 0.05, 0.2, 0.07     # (blocks a tick, on dry ground and in water)


class Room:
    def __init__(self, seed, push):
        r = random.Random(seed)
        self.t, self.push, self.dead, self.to, self.lava = 0, push, None, None, {}
        wide, deep = r.randint(9, 17), r.randint(5, 13)
        self.floor = {(x, z) for x in range(wide) for z in range(deep)}
        for _ in range(r.randint(0, 14)):
            self.floor.discard((r.randrange(wide), r.randrange(deep)))
        self.hole = r.choice(sorted(self.floor))
        cells = [c for c in sorted(self.floor) if 2 <= max(abs(c[0] - self.hole[0]), abs(c[1] - self.hole[1])) <= 3 and self.by(c)]
        self.fits = bool(cells)
        if cells:
            c = r.choice(cells)
            self.pos = [c[0] + 0.5, c[1] + 0.5]
            self.water = self.spread(max(self.by(c), key=lambda q: math.dist(q, self.hole)), 7)
            self.hot = self.spread(self.hole, 3)

    def by(self, c):
        return [q for q in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)) if q in self.floor]

    def spread(self, spring, far):
        out, todo = {spring: 0}, [spring]
        for c in todo:
            for q in self.by(c) if out[c] < far else ():
                if q not in out:
                    out[q] = out[c] + 1
                    todo.append(q)
        return out

    def wet(self):
        return {c: n for c, n in self.water.items() if n * 5 <= self.t}

    def tick(self):
        self.t += 1
        if 20 < self.t < 140 and self.t % 10 == 0:
            self.lava = {c: n for c, n in self.hot.items() if 20 + n * 30 <= self.t}
        here, wet = tuple(math.floor(v) for v in self.pos), self.wet()
        push = [sum((q[i] - here[i]) * (wet[q] - wet[here]) for q in self.by(here) if q in wet) if here in wet else 0 for i in (0, 1)]
        n = math.hypot(*push)
        go = [v / n * self.push if n else 0 for v in push]
        if self.to and (far := math.dist(self.to, self.pos)) > 1e-6:
            step = min(far, WADE if here in wet else STAND)
            go = [v + (a - b) / far * step for v, a, b in zip(go, self.to, self.pos)]
        for i in (0, 1):
            pos = list(self.pos)
            pos[i] += go[i]
            if tuple(math.floor(v) for v in pos) in self.floor:
                self.pos = pos
        if tuple(math.floor(v) for v in self.pos) in self.lava and not self.dead:
            self.dead = self.t

    # ---- what the routine asks of a body, a tick each

    async def pulse(self):
        await asyncio.sleep(TICK)
        return {"pos": [self.pos[0], 52, self.pos[1]]}

    async def block(self, at):
        await asyncio.sleep(TICK)
        x, y, z = at
        if (x, z) not in self.floor or not 52 <= y <= 56:
            return {"id": "minecraft:stone"}
        if y == 52 and (x, z) in self.lava or (x, z) == self.hole and self.t > 20:
            return {"id": "minecraft:lava", "meta": 0}
        if y == 52 and (x, z) in self.wet():
            return {"id": "minecraft:flowing_water", "meta": self.water[x, z]}
        return {"id": "minecraft:air", "air": True}

    async def find(self, what, **q):
        await asyncio.sleep(TICK)
        return [{"at": [x, 52, z], "id": "minecraft:lava"} for x, z in self.lava] if "lava" in what else []

    async def attempt(self, order, to, ticks=40, range=0.4, **q):
        self.to = to[0], to[2]
        for _ in [None] * ticks:
            await asyncio.sleep(TICK)
            if math.dist(self.to, self.pos) < range:
                self.to = None
                return {"ok": True}
        self.to = None
        return {"ok": False, "kind": "time", "error": "out of time"}


class Quick(asyncio.SelectorEventLoop):
    """A loop whose clock jumps to the next thing there is to do."""
    def __init__(self):
        super().__init__()
        self.now, select = 0.0, self._selector.select

        def jump(timeout=None):
            self.now += timeout or 0
            return select(0)

        self._selector.select = jump

    def time(self):
        return self.now


def play(seed, push):
    """dead, dry or wet at the end, half a minute after he has said where he waits; None for a room with no place for him"""
    room = Room(seed, push)
    if not room.fits:
        return None
    [room.tick() for _ in range(18)]

    async def main():
        async def world():
            while True:
                room.tick()
                await asyncio.sleep(TICK)

        clock = asyncio.ensure_future(world())
        said = await one.shelter(room, "so", (room.hole[0], 56, room.hole[1]))
        room.to = None
        await asyncio.sleep(30)
        clock.cancel()
        return "dead" if room.dead else "dry" if "where it is dry" in said else "wet"

    loop = Quick()
    try:
        return loop.run_until_complete(main())
    finally:
        loop.close()


if __name__ == "__main__":
    rooms, bad = int(sys.argv[1]) if len(sys.argv) > 1 else 40, 0
    for push in 0.07, 0.1:
        n = Counter(play(seed, push) for seed in range(rooms))
        n.pop(None, None)
        ok = n["dead"] <= sum(n.values()) / 4       # (With the current not reckoned with it was more than half.)
        bad += not ok
        print("ok  " if ok else "FAIL", f"a current of {push} a tick beside lava, {sum(n.values())} rooms: {n['dry']} dry, {n['wet']} still in the wet, {n['dead']} dead")
    print(f"{bad} failed" if bad else "all well")
    sys.exit(bool(bad))
