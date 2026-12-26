#!/usr/bin/env python3
"""A stair by a deep drop, for scripts/routines/stair.py in the pretend world of tests/stair.py: python tests/cliff.py
Nothing here is shown to work in the game."""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
text = (HERE / "stair.py").read_text(encoding="utf-8")
head, rest = text.split("\nw = World()\n", 1)
exec(compile(head.replace("__file__", repr(str(HERE / "stair.py"))), "stair.py", "exec"))
exec(compile("A, B" + rest.split("\nA, B", 1)[1].split("\nCELLS = ", 1)[0], "stair.py", "exec"))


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
    r = go(w)
    check(f"a deep drop {where}: a cave under the ground is still one", len(w.maps) > 1 and r["stopped"] and r["stopped"]["why"] == "a cave" and r["stopped"]["shut"], (w.maps, r))
    w = Cliff(edge)
    [w.put((5, 61, z), "air") for z in (5, 6, 7, 8)]
    r = go(w, top=w.high + 1)
    check("  with the top told as well, as a later run is", r["stopped"] and r["stopped"]["why"] == "a cave" and r["stopped"]["shut"], r)
    w = Cliff(edge)
    r = go(w)
    check("  and without a cave he gets down", r["stopped"] is None and r["steps"] == 21, r)
print(f"{len(FAILS)} failed" if FAILS else "all well")
