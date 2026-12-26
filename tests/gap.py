#!/usr/bin/env python3
"""The gap that fallen gravel leaves over a step, and how a hole is shut, for scripts/routines/stair.py in the pretend world of
tests/stair.py: python tests/gap.py. Nothing here is shown to work in the game."""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
text = (HERE / "stair.py").read_text(encoding="utf-8")
head, rest = text.split("\nw = World()\n", 1)
exec(compile(head.replace("__file__", repr(str(HERE / "stair.py"))), "stair.py", "exec"))
exec(compile("A, B" + rest.split("\nA, B", 1)[1].split("\nCELLS = ", 1)[0], "stair.py", "exec"))
OVER = (5, 63, 4)


class Told(World):
    """Notes from where each block was put; refuses as often as it is told to."""
    refuse, why = 0, "Falling Block stands in the way"

    async def attempt(self, o, **q):
        if o == "place":
            self.__dict__.setdefault("put_", []).append((tuple(q["at"]), tuple(q["from_"]) if q.get("from_") else None, self.pos))
            if self.refuse:
                self.refuse -= 1
                return {"ok": False, "error": self.why, "kind": "other"}
        return await super().attempt(o, **q)


def gravel(high, **q):
    w = Told()
    [w.put((5, y, 4), "minecraft:gravel") for y in range(62, 62 + high)]
    return w


w = gravel(3)
r = go(w)
check("gravel came down over a step: he goes on, and the gap over it is shut behind him", r["stopped"] is None and r["steps"] == 21 and r["walked_up"] and not w.open(OVER) and "open" not in r, (r, w.put_))
check("  from the step before", (OVER, (4, 61, 4), (4, 61, 4)) in w.put_, w.put_)
w = gravel(3)
w.refuse = 1
r = go(w)
check("out of sight from there: from the step itself", r["stopped"] is None and not w.open(OVER) and (OVER, (5, 60, 4), (5, 60, 4)) in w.put_, w.put_)
w = gravel(3)
w.refuse = 2
r = go(w)
check("nor from there: told as open", r["steps"] == 21 and w.open(OVER) and r["open"] == [list(OVER)], r)
w = gravel(3)
w.put((6, 64, 4), "lava")
w.seen.add((6, 64, 4))
r = go(w)
check("lava by the gap: the gap is shut first of all, then the step", r["stopped"]["why"] == "lava" and r["stopped"]["shut"] and not any(w.open(c) for c in (OVER, (5, 62, 4), (5, 61, 4))) and w.put_[0][0] == OVER, (r, w.put_))
for n in 1, 2:
    w = Told()
    w.put((5, 61, 5), "lava")
    w.refuse = n
    r = go(w)
    check(f"a block refused {n} times: tried again, and shut", r["stopped"]["shut"] and not w.open((5, 61, 4)) and all(f == p for _, f, p in w.put_), (r, w.put_))
w = Told()
w.put((5, 61, 5), "lava")
w.refuse = 99
r = go(w, stay=True)
check("refused for good: not shut, and with 'stay' too he goes home", r["stopped"]["shut"] is False and r["walked_up"] and "waits" not in r, r)


class Slid(Told):
    """Gravel fills the hole before the block does, and `place` says it is there already."""
    async def attempt(self, o, **q):
        if o == "place" and not self.__dict__.get("once"):
            self.once = True
            self.cells[tuple(q["at"])] = "minecraft:gravel"
            return {"ok": False, "error": "there is gravel already", "kind": "other"}
        return await super().attempt(o, **q)


w = Slid()
w.put((5, 61, 5), "lava")
r = go(w)
check("gravel in the hole already: that is shut", r["stopped"]["shut"], r)


class Coming(Told):
    """Gravel still lies over the step when he begins to shut it, and comes down into the hole while he does: the gap opens only then."""
    async def attempt(self, o, **q):
        a = await super().attempt(o, **q)
        if o == "place" and not self.__dict__.get("once"):
            self.once = True
            self.cells[OVER] = "air"
            self.cells[(5, 62, 4)] = "minecraft:gravel"
        return a


w = Coming()
w.put((5, 61, 5), "lava")
w.put(OVER, "minecraft:gravel")
r = go(w)
check("gravel comes down out of the cell over it only while he shuts the step: that cell is shut too", r["stopped"]["shut"] and not w.open(OVER), (r, w.__dict__.get("put_")))


class Hidden(Told):
    """Higher ground stands before the spot over the step: the map has no height there, only the lowest there is."""
    async def attempt(self, o, **q):
        a = await super().attempt(o, **q)
        if o == "ground":
            low, r = self.high - 6, q["radius"]
            west, north = q["at"][0] - r, q["at"][1] - r
            a = {"west": west, "north": north, "low": low, "rows": ["".join("~" if (west + i, north + k) == (5, 4) else "6" for i in range(2 * r + 1)) for k in range(2 * r + 1)]}
        return a


for lava in (6, 64, 4), (6, 63, 4), None:
    w = Hidden()
    [w.put((5, y, 4), "minecraft:gravel") for y in (62, 63, 64)]
    if lava:
        w.put(lava, "lava")
        w.seen.add(lava)
    r = go(w)
    check(f"no height on the map over the step, lava at {lava}: the gap is shut all the same", bool(r["stopped"]) == bool(lava) and (not lava or r["stopped"]["shut"]) and not w.open(OVER), (r, w.__dict__.get("put_")))


class Dim(World):
    """No height on the map over a cave beside the way, nor over what lies round it."""
    wide = 1

    async def attempt(self, o, **q):
        a = await super().attempt(o, **q)
        if o == "ground":
            low, r = self.high - 6, q["radius"]
            west, north = q["at"][0] - r, q["at"][1] - r
            a = {"west": west, "north": north, "low": low, "rows": ["".join("~" if abs(west + i - 5) < self.wide and abs(north + k - 5) < self.wide else "6" for i in range(2 * r + 1)) for k in range(2 * r + 1)]}
        return a


for wide in 1, 3:
    w = Dim()
    w.wide = wide
    [w.put((5, y, z), "air") for y in (61, 62) for z in (5, 6, 7)]
    r = go(w)
    check(f"a cave where the map has no height ({2 * wide - 1} wide): seen as one, and shut", r["stopped"] and r["stopped"]["why"] == "a cave" and r["stopped"]["shut"], r)
    w = Dim()
    w.wide = wide
    check("  and no cave where there is none", go(w)["stopped"] is None, w.result)
for liquid in "water", "flowing_water":
    w = gravel(3)
    w.put((6, 64, 4), liquid)
    w.seen.add((6, 64, 4))
    r = go(w)
    check(f"{liquid} by the gap: shut like lava, the gap first, and he walks home", r["stopped"]["why"] == "water" and r["stopped"]["shut"] and r["walked_up"] and w.put_[0][0] == OVER and not any(w.open(c) for c in (OVER, (5, 62, 4), (5, 61, 4))), (r, w.put_))
w = Told()
w.put((5, 61, 5), "lava")
w.refuse = 5
r = go(w)
check("gravel in the way at all five tries: he says that it is open, and goes home by the stair", r["stopped"]["shut"] is False and r["walked_up"] and r["steps"] == 4, r)
w = gravel(3)
w.put((5, 60, 4), "hard")
w.refuse = 99
r = go(w)
w.refuse, there, kept = 0, dict(w.cells), w.kept
check("the gap could not be shut: it stays open, and is told", w.open(OVER) and r["gaps"] == [[5, 63, 4, 5, 65, 4]] and not r["stopped"]["shut"], r)
w.kept = {}
check("  the next run would call it a cave", go(w)["stopped"]["why"] == "a cave", w.result)
w.cells, w.kept = there, kept
check("  and does not, as it is kept in mind", "too weak" in go(w)["stopped"]["why"], w.result)


class Finds(Told):
    """Lava or water comes into the gap just as he puts a block there, so that none goes in."""
    liquid, n, under = "lava", 1, False

    async def attempt(self, o, **q):
        if o == "place" and tuple(q["at"]) == OVER and self.n:
            self.n -= 1
            self.cells[OVER] = self.liquid
            self.seen.add(OVER)
            return {"ok": False, "error": "there is something in the way", "kind": "other"}
        if o == "goto" and tuple(int(v // 1) for v in q["to"]) == (5, 60, 4) and self.cells.get(OVER) == self.liquid:
            self.under = True
        return await super().attempt(o, **q)


for liquid in "lava", "water":
    for n in 1, 2, 99:
        w = gravel(3)
        w.__class__, w.liquid, w.n = Finds, liquid, n
        r = go(w)
        check(f"{liquid} finds the gap as he shuts it, {n} times in vain: he does not go in under it", not w.under and r["stopped"]["why"] == liquid and r["stopped"]["shut"] is (n < 99) and r["walked_up"], (w.under, r))


class Swept(Told):
    """Water behind the hole takes him a step along, and so many tries to walk back fail."""
    fails, gone = 0, False

    async def attempt(self, o, **q):
        if o == "goto" and q.get("ticks") == 40 and self.gone:
            self.tries = self.__dict__.get("tries", 0) + 1
            if self.tries <= self.fails:
                return {"ok": False, "error": "stuck on the way", "kind": "unreachable"}
        a = await super().attempt(o, **q)
        if o in ("dig", "break") and tuple(q["at"]) == (5, 61, 4) and not self.gone:
            self.gone, self.pos = True, (3, 62, 4)
        return a


for fails in 0, 1, 99:
    w = Swept()
    w.fails = fails
    w.put((5, 61, 5), "flowing_water")
    r = go(w, stay=True)
    check(f"a current takes him out of his cell, {fails} walks back fail: he shuts it from that cell or not at all, and goes home", r["stopped"]["why"] == "water" and r["stopped"]["shut"] == (fails < 5) and all(f == p == (4, 61, 4) for _, f, p in w.__dict__.get("put_", [])) and r["walked_up"], (r, w.__dict__.get("put_")))


class Lagging(Told):
    """The first blocks take long: he is on his way back to his cell, by whatever way."""
    lag, stops = 1, 0

    async def attempt(self, o, **q):
        if o == "place" and self.lag:
            assert q.get("wait"), "waits for it as long as it takes"
            self.lag -= 1
            return {"ok": True, "running": "placing"}
        self.stops += o == "stop"
        return await super().attempt(o, **q)


w = Lagging()
w.put((5, 61, 5), "flowing_water")
r = go(w)
check("a block that takes long is given up at once, and tried again from his cell", r["stopped"]["shut"] and w.stops == 1, (r, w.stops))
w = Lagging()
w.lag = 99
w.put((5, 61, 5), "flowing_water")
r = go(w)
check("  and if none ever goes in, it is told as not shut", r["stopped"]["shut"] is False and w.stops == 5 and r["walked_up"], (r, w.stops))


class Slow(Told):
    """A server at four ticks a second: a block from his own cell takes 1.8 s, unless he is told to stop before."""
    wants, away, doing = 7, False, ""

    async def attempt(self, o, **q):
        if o == "place":
            self.under, self.ticks = q, 0
        if o in ("place", "wait"):
            self.ticks += 4 * q["wait"]
            if self.ticks < self.wants:
                return {"ok": True, "running": "place", "doing": self.doing, "ticks": int(self.ticks), "pos": [p + 0.5 + 3 * self.away for p in self.pos]}
            return await super().attempt("place", **self.under)
        self.__dict__["stops"] = self.__dict__.get("stops", 0) + (o == "stop")
        return await super().attempt(o, **q)


w = Slow()
w.put((5, 61, 5), "lava")
r = go(w)
check("a slow server: he stands in his cell and waits for the block, and lava is shut out", r["stopped"]["why"] == "lava" and r["stopped"]["shut"] and not w.__dict__.get("stops"), (r, w.__dict__.get("stops")))
for what in {"away": True}, {"doing": "breaking a way to the cell (3 steps)"}, {"wants": 999}:
    w = Slow()
    w.__dict__.update(what)
    w.put((5, 61, 5), "lava")
    r = go(w)
    check(f"  but not out of his cell, nor when he breaks a way, nor for ever ({what})", r["stopped"]["shut"] is False and w.stops == 5 and r["walked_up"], (r, w.__dict__.get("stops")))


class Low(Told):
    """Farmland, mud: the feet are a little under the height of their cell."""

    async def pulse(self):
        a = await super().pulse()
        return {**a, "pos": [a["pos"][0], a["pos"][1] - 0.0625, a["pos"][2]]}


w = Low()
w.put((5, 61, 5), "lava")
r = go(w)
check("on a floor lower than a whole block he shuts it too", r["stopped"]["shut"], (r, w.__dict__.get("put_")))
print(f"{len(FAILS)} failed" if FAILS else "all well")
