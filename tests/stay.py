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
w = dug()
w.put((12, 53, 0), "air")
r = bore(w, stay=True)
check("a tunnel: he waits in it, and may go on from there", r["stopped"] and "walked_up" not in r and list(w.pos) == r["waits"], (r, w.pos))
w = World()
r = go(w, stay=True)
check("not stopped: home as ever", r["stopped"] is None and r["walked_up"] and "waits" not in r and w.pos == tuple(STORE), (r, w.pos))
print(f"{len(FAILS)} failed" if FAILS else "all well")
