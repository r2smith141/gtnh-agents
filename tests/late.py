#!/usr/bin/env python3
"""Gravel that takes its time to fall, for scripts/routines/stair.py in the pretend world of tests/stair.py: python tests/late.py
Nothing here is shown to work in the game."""
import pathlib, time

HERE = pathlib.Path(__file__).resolve().parent
text = (HERE / "stair.py").read_text(encoding="utf-8")
head, rest = text.split("\nw = World()\n", 1)
exec(compile(head.replace("__file__", repr(str(HERE / "stair.py"))), "stair.py", "exec"))
exec(compile("A, B" + rest.split("\nA, B", 1)[1].split("\nCELLS = ", 1)[0], "stair.py", "exec"))


class Slow(World):
    """What hangs over a hole is on its way for a while, and is nothing at all till it lands."""
    falls, after, then = 0.35, 0.1, None

    def get(self, c):
        now = time.monotonic()
        for f in list(self.__dict__.setdefault("falling", [])):
            if now > f[0]:
                self.falling.remove(f)
                x, y, z = f[1]
                while World.get(self, (x, y - 1, z)) == "air":
                    y -= 1
                self.cells[(x, y, z)] = "minecraft:gravel"
                self.seen.add((x, y, z))
                self.loosen((x, f[1][1], z))
                self.then and self.then(self)
        return World.get(self, c)

    def loosen(self, c):
        up = (c[0], c[1] + 1, c[2])
        if World.get(self, up) == "minecraft:gravel" and World.get(self, c) == "air":
            self.cells[up] = "air"
            self.falling.append((time.monotonic() + self.falls, up))

    async def attempt(self, o, **q):
        if o in ("dig", "break") and "at" in q:
            c = tuple(q["at"])
            held = {}
            up = (c[0], c[1] + 1, c[2])
            while self.get(up) == "minecraft:gravel":
                held[up] = self.cells.pop(up)
                self.cells[up] = "minecraft:stone"
                up = (up[0], up[1] + 1, up[2])
            a = await super().attempt(o, **q)
            self.cells.update(held)
            self.loosen(c)
            return a
        return await super().attempt(o, **q)


for high in 1, 2, 4:
    w = Slow()
    [w.put((5, y, 4), "minecraft:gravel") for y in range(63, 63 + high)]
    r = go(w)
    check(f"{high} gravel over a step of the stair, falling: waited for and dug away, no cave", r["steps"] == 21 and r["stopped"] is None and "balks" not in r and r.get("gaps") == [[5, 63, 4, 5, 62 + high, 4]], r)
    w = dug()
    w.__class__ = Slow
    [w.put((x, y, -1), "minecraft:gravel") for x in (12, 13) for y in range(54, 54 + high)]
    r = bore(w)
    check(f"  and over two steps of a tunnel", r["steps"] == r["of"] and r["stopped"] is None and "balks" not in r and len(r.get("gaps", [])) == 2, r)
w = Slow()
w.put((5, 63, 4), "air")
r = go(w)
check("a true hollow over the step is a cave still", r["stopped"] and r["stopped"]["why"] == "a cave" and r["stopped"]["at"] == [5, 63, 4] and r["stopped"]["shut"], r)
w = Slow()
w.put((5, 63, 4), "minecraft:gravel")
w.put((6, 63, 4), "lava")
t = time.monotonic()
r = go(w)
check("lava behind the gravel: stops there, and shuts it", r["stopped"] and r["stopped"]["why"] == "lava" and r["stopped"]["shut"] and w.pos == tuple(STORE), r)
print(f"{len(FAILS)} failed" if FAILS else "all well")
