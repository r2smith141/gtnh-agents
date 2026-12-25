#!/usr/bin/env python3
"""scripts/routines/smelt.py where the mod's order ends before all is done, against a pretend body: python tests/smelt.py   Nothing here is shown to work in the game."""
import asyncio, importlib.util, pathlib, sys, time, types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("smelt", ROOT / "scripts" / "routines" / "smelt.py")
smelt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smelt)
CLAY, COAL, BRICK = "minecraft:clay_ball", "minecraft:coal", "minecraft:brick@0"


class Body:
    """A bank whose first order says what it is told to, and which then gives up its bricks one visit after another."""

    def __init__(self, first, later):
        self.has, self.first, self.later, self.now, self.stowed, self.result = {CLAY: 36, COAL: 8}, first, list(later), 0, {}, {}

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    def waiting(self, *_):
        return __import__("contextlib").nullcontext()
    async def come_to(self, *_): pass
    async def count(self, kind): return self.has.get(kind, 0)
    async def sleep(self, s, *_): self.now += s
    async def order(self, o, **a): return self.first
    async def stow(self, store, what): self.stowed.update(what)

    async def attempt(self, o, **a):
        if o == "find":
            return {"nearest": [{}] * 20}
        return {"ok": True, **(self.later.pop(0) if self.later else {"took": {}})}


async def run(first, later):
    b = Body(first, later)
    smelt.time = types.SimpleNamespace(monotonic=lambda: b.now)
    try:
        return b, await smelt.run(b, CLAY, 36, store=[0, 64, 0], fuel=COAL)
    except smelt.Failed as f:
        return b, f.why


async def main():
    bad = 0

    def check(what, ok, told):
        nonlocal bad
        bad += not ok
        print(("ok   " if ok else "FAIL ") + what + ("" if ok else " " + str(told)))

    early = {"loaded": 36, "furnaces": 4, "took": {}, "notes": ["short of fuel for 8 of the 8 in it"]}
    some = lambda n, burning=1, kind=BRICK: {"took": {kind: n} if n else {}, "burning": burning}
    b, a = await run(early, [some(0)] * 10 + [some(24)] + [some(0)] * 10 + [some(12, 0)])
    check("an order that ends early: the rest is waited for and put away", a == {"made": 36} and b.stowed == {BRICK: 36}, (a, b.stowed))
    b, a = await run(early, [some(30, 1, "minecraft:coal@1"), some(24), some(12, 0)])
    check("  another's things that come out are not taken for his", a == {"made": 36}, a)
    b, a = await run(early, [some(24, 1)] + [some(0, 1)] * 500)
    check("  what never burns is not waited for without end, and what came is put away", "short of fuel" in str(a) and b.now < 300 and b.stowed == {BRICK: 24}, (a, b.now))
    b, a = await run(early, [some(24, 0)])
    check("  nor is anything when nothing is left in them", "short of fuel" in str(a) and b.now <= 15, (a, b.now))
    b, a = await run({**early, "took": {BRICK: 36}}, [])
    check("one that waited for all of it is asked nothing more", a == {"made": 36} and b.now == 0, a)
    print("%d FAILED" % bad if bad else "all well")
    return bad

sys.exit(bool(asyncio.run(main())))
