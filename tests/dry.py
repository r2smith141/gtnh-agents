#!/usr/bin/env python3
"""Digging gravel, sand and clay where no water stands on it, and coming up for air (`dry`, `breath` and `watched` of scripts/gtnh/body.py),
against a pretend pond: python tests/dry.py   Nothing here is shown to work in the game."""
import asyncio, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
from gtnh import body as B

GRAVEL, WATER = "minecraft:gravel", "minecraft:water"
failed = 0


def check(what, ok, told=""):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else " " + str(told)))


class Pond:
    """A line to a world of blocks: {place: id}; what is not in it is air. 'drowns': breaking these takes long and is done under water."""

    def __init__(self, blocks, drowns=(), blind=(), pos=(0, 70, 0)):
        self.blocks, self.drowns, self.blind = dict(blocks), set(drowns), set(blind)
        self.me = {"pos": list(pos), "carries": {}, "free": 30, "doing": None}
        self.hidden = set()
        self.air, self.lowest, self.under, self.halt, self.broke, self.idle = 300, 300, False, False, [], True

    async def order(self, o, **q):
        await asyncio.sleep(0)
        if o == "pulse":
            return {"agents": {"Ada": {**self.me, "carries": dict(self.me["carries"])}}}
        if o == "state":
            return {"ok": True, "air": self.air, "pos": self.me["pos"]}
        if o == "stop":
            self.halt, self.under = True, False
            return {"ok": True}
        if o == "count":
            return {"ok": True, "carried": {k: sum(n for i, n in self.me["carries"].items() if i.split("@")[0] == k.split("@")[0]) for k in q["what"]}}
        if o == "block":
            c = tuple(q["at"])
            return {"ok": True, "seen": False} if c in self.blind else {"ok": True, "seen": True, "id": self.blocks.get(c, "minecraft:air"), "air": c not in self.blocks}
        if o == "goto":
            self.me["pos"] = list(q["to"])
            return {"ok": True}
        if o == "find":
            p = self.me["pos"]
            hits = [c for c, k in self.blocks.items() if k == q["what"] and (not q.get("y") or q["y"][0] <= c[1] <= q["y"][1])]
            hits.sort(key=lambda c: sum((a - b) ** 2 for a, b in zip(c, p)))
            return {"ok": True, "nearest": [{"at": list(c)} for c in hits[:q["limit"]]]}
        if o in ("break", "gather"):
            at = tuple(q["at"]) if o == "break" else next(iter(self.drowns))
            self.halt = False
            self.me["doing"] = f"breaking at {at} (0 of 8)"
            if at in self.drowns:
                self.under = True
                while not self.halt:
                    await asyncio.sleep(0)
                return {"ok": None, "error": "stopped"}
            if at in self.hidden:
                return {"ok": False, "error": f"the block at {at} is not in sight: minecraft:tallgrass is in the way"}
            self.broke.append(at)
            kind = self.blocks.pop(at)
            up = (at[0], at[1] + 1, at[2])
            while self.blocks.get(up) == GRAVEL:    # (It slides after.)
                self.blocks[(up[0], up[1] - 1, up[2])] = self.blocks.pop(up)
                up = (up[0], up[1] + 1, up[2])
            self.me["carries"][kind + "@0"] = self.me["carries"].get(kind + "@0", 0) + 1
            return {"ok": True}
        raise AssertionError(o)


def body(pond):
    b = B.Body.__new__(B.Body)
    b.line, b.name, b.run, b.said = pond, "Ada", None, []
    b.say = b.said.append

    async def sleep(s, *_):
        pond.air = min(300, pond.air + 60) if not pond.under else pond.air
    b.sleep = sleep
    return b


async def main():
    real = asyncio.wait

    async def wait(tasks, timeout=None):    # (So many seconds of the pond's are over at once.)
        done = await real(tasks, timeout=0.002)
        p = Pond.now
        if not done[0] and p.under:
            p.air = max(-20, p.air - 20 * timeout)
            p.lowest = min(p.lowest, p.air)
        return done
    B.asyncio = type("A", (), {**{k: getattr(asyncio, k) for k in ("ensure_future", "gather", "CancelledError")}, "wait": staticmethod(wait)})
    floor = {(x, y, z): GRAVEL for x in range(1, 6) for z in range(5) for y in (67, 68)}
    water = {(x, y, z): WATER for x in range(1, 6) for z in range(5) for y in (69, 70, 71)}
    bank = {(x, 71, z): GRAVEL for x in range(12, 16) for z in range(4)}

    async def dig(pond, count, **q):
        Pond.now = pond
        return await asyncio.wait_for(body(pond).dry(GRAVEL, count, **q), 20)

    p = Pond({**floor, **water, **bank})
    a = await dig(p, 8, y=[62, 100])
    check("a pond's floor at y 67 is let lie, though nearer, and the bank is dug", a["ok"] and a["got"] == 8 and all(c in bank for c in p.broke) and a["gained"] == {GRAVEL + "@0": 8}, (a, p.broke))
    a = await dig(p, 20, y=[62, 100])
    check("  when the bank is used up, that is said, and the floor stays whole", a["kind"] == "unseen" and a["got"] == 8 and all(c in p.blocks for c in floor), a)
    low = {(x, 60, 0): GRAVEL for x in range(6)}
    p = Pond({**low, **bank})
    a = await dig(p, 4, y=[62, 100])
    check("dry ground below y 62 is left all the same, as the world's own rule has it", a["ok"] and all(c[1] >= 62 for c in p.broke), p.broke)
    wall = {(0, y, 9): GRAVEL for y in range(66, 72)}
    p = Pond({**wall, **{(1, y, 9): WATER for y in range(66, 71)}})
    a = await dig(p, 9)
    check("of a wall in the water only what stands out of it, and what the water comes just level with", {c[1] for c in p.broke} <= {70, 71} and p.broke, p.broke)
    heap = {(3, y, 0): GRAVEL for y in range(66, 70)}
    p = Pond({**heap, (3, 70, 0): WATER})
    a = await dig(p, 4)
    check("gravel under gravel under water is under water", not p.broke and a["kind"] == "unseen", (a, p.broke))
    p = Pond(heap, blind={(3, 70, 0)})
    a = await dig(p, 4)
    check("where it is not seen what stands on it, it is let lie", not p.broke, p.broke)
    p = Pond(heap)
    a = await dig(p, 4)
    check("a dry heap comes down from the top", [c[1] for c in p.broke] == [69, 68, 67, 66], p.broke)
    p = Pond({**heap, **{(9, y, 9): GRAVEL for y in (90, 91)}})
    a = await dig(p, 4)
    check("one near by goes before one high up on a hill", all(c[0] == 3 for c in p.broke), p.broke)
    p = Pond(bank)
    a = await dig(p, 4, keep=lambda c: c[0] > 13)
    check("what is to be kept away from is", a["ok"] and all(c[0] > 13 for c in p.broke), p.broke)
    a = await dig(Pond({**bank, **{(x, 70, z): GRAVEL for x in range(12, 40) for z in range(4)}}), 1, want="minecraft:flint")
    check("gravel that gives no flint is given up after 72", a["kind"] == "unseen" and a["broken"] == 72, a)
    p = Pond(bank, drowns=[(12, 71, 0)])
    a = await dig(p, 4)
    check("if the way to one goes under water he comes up with half his breath, and digs another", a["ok"] and a["got"] == 4 and p.lowest >= 150 and p.air >= 280, (a, p.lowest, p.air))
    wide = {(x, 71, z): GRAVEL for x in range(12, 22) for z in range(4)}
    p = Pond(wide)
    p.hidden = set(sorted(wide)[:12])
    a = await dig(p, 4)
    check("a dozen he does not get into sight are passed over, and the next ones dug", a["ok"] and a["got"] == 4, a)
    p = Pond(wide)
    p.hidden = set(wide)
    a = await dig(p, 4)
    check("  but not for ever", a.get("stalled") and len(p.broke) == 0, a)
    p = Pond(bank, drowns=list(bank))
    a = await dig(p, 4)
    check("  five such, and he leaves it", a.get("stalled") and a["kind"] == "unreachable", a)
    p = Pond.now = Pond({(1, 60, 1): "minecraft:iron_ore"}, drowns=[(1, 60, 1)])
    a = await asyncio.wait_for(body(p).watched("minecraft:iron_ore", 8), 20)
    check("any other gathering under water ends in time too, and says why", a.get("stalled") and "short of air" in a["error"] and p.lowest >= 80, (a, p.lowest))
    print("all well" if not failed else "%d failed" % failed)
    return failed


sys.exit(bool(asyncio.run(main())))
