#!/usr/bin/env python3
"""Waiting below when stopped, for scripts/routines/stair.py in the pretend world of tests/stair.py: python tests/stay.py
Nothing here is shown to work in the game."""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
text = (HERE / "stair.py").read_text(encoding="utf-8")
head, rest = text.split("\nw = World()\n", 1)
exec(compile(head.replace("__file__", repr(str(HERE / "stair.py"))), "stair.py", "exec"))
exec(compile("A, B" + rest.split("\nA, B", 1)[1].split("\nCELLS = ", 1)[0], "stair.py", "exec"))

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
for more in "lava", "flowing_water":
    w = World()
    [w.put((5, 61, z), "air") for z in (5, 6, 7, 8)]
    w.put((5, 61, 3), more)
    r = go(w, stay=True)
    check(f"  a cave on one side and {more} on the other: home", r["stopped"] and r["walked_up"] and w.pos == tuple(STORE), (r, w.pos))


class Loses(World):
    """What he puts into the hole does not stay."""
    async def attempt(self, o, **q):
        if o == "place":
            return {"ok": False, "error": "it does not hold", "kind": "other"}
        return await super().attempt(o, **q)


w = Loses()
[w.put((5, 61, z), "air") for z in (5, 6, 7, 8)]
r = go(w, stay=True)
check("  a hole that cannot be shut: nobody waits by it", r["stopped"] and not r["stopped"]["shut"] and "waits" not in r and r["walked_up"], (r, w.pos))
w = dug()
w.put((12, 53, 0), "air")
r = bore(w, stay=True)
check("a tunnel: he waits in it, and may go on from there", r["stopped"] and "walked_up" not in r and list(w.pos) == r["waits"], (r, w.pos))
w = World()
r = go(w, stay=True)
check("not stopped: home as ever", r["stopped"] is None and r["walked_up"] and "waits" not in r and w.pos == tuple(STORE), (r, w.pos))
print(f"{len(FAILS)} failed" if FAILS else "all well")
