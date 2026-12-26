#!/usr/bin/env python3
"""scripts/routines/ore.py in the pretend world of tests/vein.py, with no server: python tests/ore.py
Nothing here is shown to work in the game."""
import asyncio, importlib.util, pathlib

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
print(f"{len(FAILS)} failed" if FAILS else "all well")
