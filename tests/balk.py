#!/usr/bin/env python3
"""No way into a step just opened, for scripts/routines/stair.py in the pretend world of tests/stair.py: python tests/balk.py
Nothing here is shown to work in the game."""
import asyncio
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
text = (HERE / "stair.py").read_text(encoding="utf-8")
head, rest = text.split("\nw = World()\n", 1)
exec(compile(head.replace("__file__", repr(str(HERE / "stair.py"))), "stair.py", "exec"))


class Balky(World):
    """The first walks into a step fail, though it lies open; `then` happens meanwhile."""
    times, then, at = 1, None, (5, 60, 4)

    async def attempt(self, o, **q):
        if o == "goto" and q.get("walk") and self.times and tuple(int(v // 1) for v in q["to"]) == self.at:
            self.times -= 1
            self.then and self.then(self)
            return {"ok": False, "error": f"no way to {self.at}", "kind": "unreachable"}
        return await super().attempt(o, **q)


def balk(times, then=None):
    w = Balky()
    w.times, w.then = times, then
    try:
        return go(w), w
    except Failed as f:
        return {**w.result, "failed": str(f)}, w


def lava(w):
    w.put((5, 61, 5), "lava")
    w.seen.add((5, 61, 5))


r, w = balk(2)
check("no way in, twice, though it lies open: tried again, told, and the stair goes on", r.get("steps") == 21 and len(r["balks"]) == 2 and set(r["balks"][0]["saw"].values()) == {"minecraft:air", "minecraft:stone"}, r)
r, w = balk(9)
check("  three times: that is said", "no way" in r.get("failed", ""), r)
r, w = balk(1, lambda w: w.put((5, 60, 4), "minecraft:gravel"))
check("  gravel fell in: dug away, and on it goes", r.get("steps") == 21 and r["stopped"] is None and len(r["balks"]) == 1 and r["gaps"] == [[5, 63, 4, 5, 63, 4]], r)


def upon(w):
    """The mod has walked him onto it."""
    w.put((5, 60, 4), "minecraft:gravel")
    w.pos = (5, 61, 4)


r, w = balk(1, upon)
check("  and he was led on top of it: back a step, dug away, and on it goes", r.get("steps") == 21 and r["stopped"] is None and len(r["balks"]) == 1, r)
r, w = balk(9, upon)
check("  again and again: said, after three times", "no way" in r.get("failed", "") and len(r["balks"]) == 4, r)
r, w = balk(1, lambda w: w.put((5, 60, 4), "minecraft:stone"))
check("  something else lies in it: said at once", "no way" in r.get("failed", "") and len(r["balks"]) == 1 and w.times == 0, r)
r, w = balk(1, lambda w: (upon(w), lava(w)))
check("  lava beside it, and he stands on the gravel: back a step, shut, and home", (r.get("stopped") or {}).get("why") == "lava" and r["stopped"]["shut"] and w.pos == tuple(STORE), (r, w.pos))


class Behind(Balky):
    """Lava that the gravel in the step hid, seen only once that is dug again."""
    async def attempt(self, o, **q):
        a = await super().attempt(o, **q)
        if self.then is None and not self.times and o == "dig" and tuple(q["at"]) == self.at and self.get(self.at) == "air":
            lava(self)
        return a


w = Behind()
def once(w):
    upon(w)
    w.then = None
w.then = once
r = go(w)
check("  and lava that shows as it is dug again: shut, and home", (r.get("stopped") or {}).get("why") == "lava" and r["stopped"]["shut"] and not any(w.open(c) for c in ((5, 60, 4), (5, 61, 4), (5, 62, 4))), (r, w.pos))


r, w = balk(1, lava)
check("  lava beside it meanwhile: stops, shuts it, and goes home", (r.get("stopped") or {}).get("why") == "lava" and r["stopped"]["shut"] and w.pos == tuple(STORE), (r, w.pos))
def led_off(w):
    w.pos = (5, 62, 5)


r, w = balk(1, led_off)
check("  led off to some other place by the mod: ends there, and does not go on from it", "no way" in r.get("failed", "") and "balks" not in r and w.times == 0, r)


class Late(Balky):
    """Lava comes in beside the open step while he waits to try again."""
    async def attempt(self, o, **q):
        a = await super().attempt(o, **q)
        if not a.get("ok") and "no way" in str(a.get("error")):
            asyncio.get_running_loop().call_later(0.3, lava, self)
        return a


w = Late()
r = go(w)
check("  lava that comes in as he waits is seen before he goes", (r.get("stopped") or {}).get("why") == "lava" and r["stopped"]["shut"], r)
r = go(w := World())
check("nothing of it otherwise", "balks" not in r and r["steps"] == 21, r)
print(f"{len(FAILS)} failed" if FAILS else "all well")
