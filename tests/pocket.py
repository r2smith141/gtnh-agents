#!/usr/bin/env python3
"""A pocket in the rock and waiting below, for scripts/routines/stair.py in the pretend world of tests/stair.py: python tests/pocket.py
(There every hollow is a cave, as with 'pocket': 0.) Nothing here is shown to work in the game."""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
text = (HERE / "stair.py").read_text(encoding="utf-8")
head, rest = text.split("\nw = World()\n", 1)
exec(compile(head.replace("__file__", repr(str(HERE / "stair.py"))), "stair.py", "exec"))
exec(compile("A, B" + rest.split("\nA, B", 1)[1].split("\nCELLS = ", 1)[0], "stair.py", "exec"))

P = {"beside": (5, 61, 5), "over": (5, 63, 4), "under": (5, 59, 4), "in the step": (5, 61, 4)}
for where, c in P.items():
    w = World()
    w.put(c, "air")
    r = go(w, pocket=3)
    check(f"one open cell {where}, all round it seen and solid: gone past, and told", r["stopped"] is None and r["steps"] == 21 and r["walked_up"] and list(c) in r["pockets"], r)
    for what in "lava", "flowing_water", "unseen":
        b = next(q for q in (tuple(p + d for p, d in zip(c, s)) for s in SIDES[::-1]) if q[2] > 4 or q[1] < 59 or q[1] > 63)
        w = World()
        w.put(c, "air")
        w.put(b, "minecraft:stone" if what == "unseen" else what)
        if what == "unseen":
            w.dark[b] = 10 ** 9
        r = go(w, pocket=3)
        s = r["stopped"]
        check(f"  with {what} at a side of it: stops, shuts, goes home", s and s["shut"] and r["walked_up"] and "pockets" not in r and w.pos == tuple(STORE), (b, r))
for z in 5, 6:
    w = World()
    [w.put((5, 61, k), "air") for k in range(5, z + 1)]
    w.put((5, 62, z), "minecraft:gravel")
    r = go(w, pocket=3)
    check(f"gravel over the {z - 4}. cell, which comes down with what is on it: a cave", r["stopped"] and r["stopped"]["why"] == "a cave" and r["stopped"]["shut"] and "pockets" not in r, r)
w = World()
w.put((5, 61, 5), "air")
w.put((5, 60, 5), "minecraft:gravel")
check("gravel under it, where it lies still: gone past", go(w, pocket=3)["stopped"] is None, w.result)


class Slides(World):
    """The wall of a pocket gives way once it has been told of as one, and lava stands behind."""
    def got(self, **q):
        super().got(**q)
        if "pockets" in q and self.get((5, 61, 6)) != "air":
            self.put((5, 61, 6), "air")
            self.put((5, 61, 7), "lava")


w = Slides()
w.put((5, 61, 5), "air")
r = go(w, pocket=3)
check("a pocket that has opened since: looked at anew, and he stops", r["stopped"] and r["stopped"]["shut"], r)
w = World()
[w.put((5, 61, z), "air") for z in (5, 6, 7)]
check("three cells: gone past", go(w, pocket=3)["stopped"] is None, w.result)
w.put((5, 61, 8), "air")
w.kept = {}
w2 = World()
[w2.put((5, 61, z), "air") for z in (5, 6, 7, 8)]
r = go(w2, pocket=3)
check("four cells: a cave", r["stopped"] and r["stopped"]["why"] == "a cave" and r["stopped"]["shut"], r)
r = go(w3 := World(), pocket=3)
check("no pocket: nothing of it in the answer", "pockets" not in r and r["steps"] == 21, r)

w = World()
[w.put((5, 61, z), "air") for z in (5, 6, 7, 8)]
r = go(w, stay=True)
s = r["stopped"]
check("told to stay: at a cave he waits three steps back, the hole shut", s["shut"] and "walked_up" not in r and list(w.pos) == r["waits"] and w.pos[1] == s["feet"][1] + 3, (r, w.pos))
for what in "lava", "flowing_water":
    w = World()
    w.put((5, 61, 5), what)
    r = go(w, stay=True)
    check(f"  at {what} he goes home all the same", r["stopped"] and r["walked_up"] and w.pos == tuple(STORE), (r, w.pos))
w = World()
w.dark[(5, 61, 5)] = 10 ** 9
r = go(w, stay=True)
check("  and where a side cannot be seen", r["stopped"] and r["walked_up"] and w.pos == tuple(STORE), (r, w.pos))
w = dug()
w.put((12, 53, 0), "air")
r = bore(w, pocket=3)
check("a tunnel goes past a pocket too", r["stopped"] is None and r["steps"] == r["of"] and r["pockets"] == [[12, 53, 0]], r)


class Cliff(World):
    """A drop of a hundred blocks at the map's edge: all of the ground is '+' in a map that takes it in."""
    def __init__(self, edge):
        super().__init__()
        self.edge, self.maps = edge, []

    async def attempt(self, o, **q):
        if o != "ground":
            return await super().attempt(o, **q)
        (x, z), r = q["at"], q["radius"]
        self.maps.append((x, z, r))
        deep = x - r <= self.edge
        low = self.high - 100 if deep else self.high
        return {"west": x - r, "north": z - r, "low": low, "rows": ["".join("0" if x + k <= self.edge or not deep else "+" for k in range(-r, r + 1))] * (2 * r + 1)}


for edge, where in (-3, "in the map"), (-1, "right beside the stair"):
    w = Cliff(edge)
    [w.put((5, 61, z), "air") for z in (5, 6, 7, 8)]
    r = go(w, pocket=3)
    check(f"a deep drop {where}: a cave under the ground is still one", len(w.maps) > 1 and r["stopped"] and r["stopped"]["why"] == "a cave" and r["stopped"]["shut"], (w.maps, r))
    w = Cliff(edge)
    r = go(w, pocket=3)
    check("  and without a cave he gets down", r["stopped"] is None and r["steps"] == 21, r)
print(f"{len(FAILS)} failed" if FAILS else "all well")
