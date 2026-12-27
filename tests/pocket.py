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
        if what == "unseen":
            check("  with a side of it that nobody can see: shut, and gone past, or he stops where that side is beside the way itself",
                  (s is None and r["steps"] == 21 and list(c) in [q["at"] for q in r["walled"]] and not w.open(c) or s and s["shut"] and r["walked_up"]) and "pockets" not in r, (b, r))
            continue
        check(f"  with {what} at a side of it: stops, shuts, goes home", s and s["shut"] and r["walked_up"] and "pockets" not in r and w.pos == tuple(STORE), (b, r))
for z in 5, 6:
    w = World()
    [w.put((5, 61, k), "air") for k in range(5, z + 1)]
    w.put((5, 62, z), "minecraft:gravel")
    r = go(w, pocket=3)
    check(f"gravel over the {z - 4}. cell, which comes down with what is on it: no pocket, and shut", r["stopped"] is None and r["walled"][0]["at"] == [5, 61, 5] and "pockets" not in r and not w.open((5, 61, 5)), r)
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
check("four cells: shut at the mouth, told with their number, and gone past", r["stopped"] is None and r["steps"] == 21 and not w2.open((5, 61, 5)) and w2.open((5, 61, 6)) and r["walled"] == [{"at": [5, 61, 5], "cells": 4, "sight": []}], r)
FOUR = [(5, 61, z) for z in (5, 6, 7, 8)]


def cave(also=(), **q):
    w = World()
    for c in FOUR:
        w.put(c, "air")
    for c, what in also:
        w.put(c, what)
    return w, go(w, pocket=3, **q)


for made in "minecraft:chest", "minecraft:mob_spawner", "minecraft:mossy_cobblestone":
    w, r = cave([((5, 60, 5), made)])
    s = r["stopped"]
    check(f"{made} in it: he stops and tells of it", s and s["why"] == "a cave" and s["shut"] and made in s["in_it"]["sight"] and "walled" not in r, r)
w, r = cave([((5, 60, 5), "gregtech:Ore35")])
check("an ore in it: named, and gone past", r["stopped"] is None and r["walled"][0]["sight"] == ["gregtech:Ore35"], r)
w, r = cave([((5, 60, 7), "lava")])
check("lava far in it: he stops", r["stopped"] and r["stopped"]["why"] == "a cave" and r["stopped"]["shut"] and "walled" not in r, r)
spare, stair.SPARE = stair.SPARE, 10 ** 6
w, r = cave()
stair.SPARE = spare
check("too few blocks left to shut it with: a cave as ever", r["stopped"] and r["stopped"]["why"] == "a cave" and r["stopped"]["shut"] and "walled" not in r, r)
w = World()
[w.put((x, 60, z), "air") for x in (5, 6, 7) for z in (3, 4, 5)]
r = go(w, pocket=3)
check("open where the way itself goes: a cave, and nothing shut beside it", r["stopped"] and r["stopped"]["why"] == "a cave" and "walled" not in r, r)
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


class Bits(World):
    """A hollow over a tunnel that opens bit by bit: each cell of it only when he has come under it."""
    def get(self, c):
        if c[1] == 54 and c[2] == -1 and 12 <= c[0] <= 16 and World.get(self, c) != "air" and not self.__dict__.get("shut_", {}).get(c) and self.pos[0] >= c[0] - 1 and self.pos[1] == 52:
            self.cells[c] = "air"
            self.seen.add(c)
        return World.get(self, c)

    async def attempt(self, o, **q):
        if o == "place" and "at" in q:
            self.__dict__.setdefault("shut_", {})[tuple(q["at"])] = True
        return await super().attempt(o, **q)


w = dug()
w.__class__ = Bits
r = bore(w, pocket=3)
check("a hollow that opens cell by cell over a tunnel: three are gone past, the next is shut as part of a greater one", r["stopped"] is None and len(r.get("walled", [])) >= 1 and r["walled"][0]["at"][0] == 15, (r.get("pockets"), r.get("walled"), r["stopped"]))
w = dug()
[w.put((x, y, z), "air") for x in range(12, 17) for y in (52, 53) for z in (0, 1, 2)]
r = bore(w, pocket=3)
check("a wide cave along a tunnel, shut at every step: told once, by its first mouth, and what he shut it with is no find", r["stopped"] is None and len(r["walled"]) == 1 and r["walled"][0]["cells"] == 30 and r["walled"][0]["sight"] == [] and not any(w.open((x, y, 0)) for x in range(12, 17) for y in (52, 53)), (r.get("walled"), r["stopped"]))
w = dug()
[w.put((x, 53, z), "air") for x in (10, 16) for z in (0, 1, 2, 3)]
r = bore(w, pocket=3)
check("two hollows: told as two", r["stopped"] is None and [q["at"] for q in r["walled"]] == [[10, 53, 0], [16, 53, 0]] and [q["cells"] for q in r["walled"]] == [4, 4], (r.get("walled"), r["stopped"]))
async def called_off(w, open_):
    """The run called off once just these cells of the step at 4 60 4 are open; what came of it."""
    t, look = asyncio.ensure_future(stair.run(w, at=[4, 2], bottom=44, store=STORE, pocket=3)), w.block

    async def block(at):
        if {c for c in ((4, 62, 4), (4, 61, 4), (4, 60, 4)) if w.open(c)} >= open_:
            t.cancel()
            w.block = look
        return await look(at)
    w.block = block
    try:
        await t
    except asyncio.CancelledError:
        return "called off"
    except Exception as e:
        return repr(e)

for y, open_ in (62, {(4, 62, 4)}), (61, {(4, 61, 4)}), (62, {(4, 62, 4), (4, 61, 4)}):
    w = World()
    [w.put((4, y, z), "air") for z in (5, 6, 7, 8)]
    r = asyncio.run(called_off(w, open_))
    check(f"called off beside a hollow at height {y}, {len(open_)} of the step open: it ends as called off, and nothing is open to the hollow", r == "called off" and not (w.open((4, y, 4)) and w.open((4, y, 5))), (r, w.log[-4:]))
print(f"{len(FAILS)} failed" if FAILS else "all well")
