#!/usr/bin/env python3
"""Whether who looks busy and gets nothing is stopped, and who gets something is not: python tests/quiet.py
A pretend line and pretend seconds. Nothing here is shown to work in the game."""
import asyncio, importlib.util, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
import gtnh.body as B  # noqa: E402

LOGS = "ore:logWood"


class Clock:
    now = 1000.0
    def monotonic(self): return self.now
    def time(self): return self.now


class Line:
    """A gather that goes by a story: story(seconds since it began) -> (doing, place, carried)."""
    def __init__(self, clock, story, dirt=8, over=None):
        self.clock, self.story, self.dirt, self.over, self.began, self.done, self.orders, self.begun = clock, story, dirt, over, None, None, [], []

    def at(self):
        return self.story(self.clock.now - self.began) if self.began is not None else (None, (0, 64, 0), {})

    async def order(self, o, **a):
        self.orders.append((o, a))
        doing, pos, has = self.at() if self.began is not None else getattr(self, "left", (None, (0, 64, 0), {}))
        carries = {**has, **({"minecraft:dirt@0": self.dirt} if self.dirt else {})}
        if o == "pulse":
            return {"ok": True, "agents": {"Ada": {"pos": list(pos), "doing": doing, "carries": carries, "food": 20, "free": 30}}}
        if o == "count":
            n = lambda k: self.dirt if "dirt" in k else 8 if k == "any:food" else sum(m for i, m in has.items() if i.startswith(k) or k == LOGS and "log" in i)
            return {"ok": True, "carried": {k: n(k) for k in a["what"]}, "stored": {k: 0 for k in a["what"]}}
        if o == "gather" and "dirt" in a["what"]:
            self.dirt += a["count"]
            return {"ok": True, "got": a["count"], "gained": {}}
        if o == "gather":
            self.begun.append(a)
            self.began, self.done = self.clock.now, asyncio.get_running_loop().create_future()
            return await self.done
        if o == "stop":
            self.left, self.began = (None, pos, has), None
            self.done.set_result({"ok": False, "error": "stopped"})
        return {"ok": True, "put": {}}


async def ran(line, clock, coro, most=2000):
    """The answer, and how many pretend seconds it took. (Every look at the clock is LOOK seconds later.)"""
    real, t0 = asyncio.wait, clock.now

    async def wait(fs, timeout=None, **k):
        for _ in range(5):
            await asyncio.sleep(0)
        if any(f.done() for f in fs):
            return {f for f in fs if f.done()}, set()
        clock.now += timeout
        if line.began is not None and line.over and clock.now - line.began >= line.over and not line.done.done():
            line.left, line.began = line.at(), None
            line.done.set_result({"ok": True, "got": 32, "gained": {"minecraft:log@0": 32}, "broken": 32})
            await asyncio.sleep(0)
            await asyncio.sleep(0)
        if clock.now - t0 > most:
            raise RuntimeError("never ended")
        done = {f for f in fs if f.done()}
        return done, set(fs) - done
    B.asyncio = type("A", (), {**{k: getattr(asyncio, k) for k in dir(asyncio) if not k.startswith("__")}, "wait": staticmethod(wait)})
    try:
        return await coro, clock.now - t0
    except B.Failed as f:
        return f, clock.now - t0
    finally:
        B.asyncio = asyncio


failed = 0


def check(what, ok, told=""):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else " " + str(told)))


def going(n, x=5, z=5):
    return f"going to minecraft:log at {x} 72 {z} ({n} of 32)"


async def main():
    clock = Clock()
    B.time = clock

    async def get(story, dirt=8, over=None, want=None, what=LOGS, **more):
        line = Line(clock, story, dirt, over)
        a, took = await ran(line, clock, B.Body(line, "Ada").get(what, 32, want, **more))
        return a, took, line

    shuffle = lambda t: (going(3) if t % 20 < 10 else "breaking a way to the block at 5 72 5 (3 steps)", (4 + t % 3, 66 + t % 4, 5), {"minecraft:log@0": 3})
    a, took, line = await get(shuffle)
    check("who climbs about a top without one more log is stopped", a.get("stalled") and 145 <= took <= 170, (a, took))
    check("  what he has counts", a["got"] == 3 and a["gained"] == {"minecraft:log@0": 3}, a)
    check("  and the answer says where, as a kind the scheduler tries again", a["kind"] == "unreachable" and a["error"].startswith("nothing new of ore:logWood in"), a)
    a, took, line = await get(shuffle, dirt=0, bare=45)
    check("without a block to climb with he is stopped sooner", a.get("stalled") and took <= 60, took)
    a, took, line = await get(lambda t: (going(int(t // 60)), (5, 66, 5), {}), over=600)
    check("a log a minute is slow, but no hanging", a.get("ok") and took >= 600, (a, took))
    a, took, line = await get(lambda t: ("going to the place", (t % 3, 64, 0), {}) if t < 900 else (going(1), (300, 64, 0), {}), over=1000)
    check("the way to the place does not count", a.get("ok"), a)
    a, took, line = await get(lambda t: (going(1, 400), (1.5 * t, 64, 5), {}), over=250)
    check("nor a long way to the next block, as long as it gets shorter", a.get("ok"), a)
    a, took, line = await get(lambda t: (going(1, 100 + 100 * int(t // 50), 5), (t % 50, 64, 5), {}))
    check("  but from one far block to the next without getting any is stopped too", a.get("stalled") and took <= 320, (a, took))
    a, took, line = await get(lambda t: ("breaking minecraft:gravel at 1 62 1 (0 of 32)", (1, 63, 1), {"minecraft:gravel@0": int(t // 30)}), over=500, want="minecraft:flint", what="minecraft:gravel")
    check("gravel that gives no flint is work done", a.get("ok"), a)
    a, took, line = await get(lambda t: ("breaking minecraft:obsidian at 1 62 1 (%d of 32)" % (t // 200), (1, 63, 1), {}), over=700, quiet=300)
    check("what breaks slowly has longer, if the routine says so", a.get("ok"), a)
    a, took, line = await get(lambda t: ("picking up Cobblestone", (185 + t % 2, 47, 375), {}), what="minecraft:stone", want="minecraft:cobblestone")
    check("picking up without an end, and never told a number: stopped", a.get("stalled") and 145 <= took <= 170, (a, took))
    told = []
    await get(lambda t: (going(int(t // 10)), (5, 66, 5), {}), over=100, heard=told.append)
    check("how many there are is told on the way", told and told == sorted(told) and told[-1] >= 8, told)

    spec = importlib.util.spec_from_file_location("gather", ROOT / "scripts/routines/gather.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    async def gather(story, dirt=8, over=None, **more):
        line = Line(clock, story, dirt, over)
        body = B.Body(line, "Ada")
        out, took = await ran(line, clock, m.run(body, LOGS, 32, near=[5, 72, 5], store=[184, 64, 377], **more))
        return out, line, body
    out, line, body = await gather(shuffle)
    names = [o for o, _ in line.orders]
    check("the routine ends as failed, and what was got goes home first", isinstance(out, B.Failed) and out.kind == "unreachable" and "stow" in names and names.index("stow") > names.index("stop"), (out, names))
    check("  with the count shown", body.result.get("got") == 3, body.result)
    check("  and it looks 32 blocks about the place, no farther", line.begun[0]["radius"] == 32, line.begun)
    line = Line(clock, shuffle)
    whole = line.order

    async def no_way(o, **a):
        return {"ok": False, "error": "no way to there"} if o in ("stow", "goto") else await whole(o, **a)
    line.order = no_way
    out, took = await ran(line, clock, m.run(B.Body(line, "Ada"), LOGS, 32, near=[5, 72, 5], store=[184, 64, 377]))
    check("with no way home what stopped him is still told", isinstance(out, B.Failed) and out.why.startswith("nothing new of") and "no way to there" in out.why, out)
    line = Line(clock, shuffle)
    looks, whole2 = [0], line.order

    async def gone(o, **a):
        looks[0] += o == "pulse"
        return {"ok": True, "agents": {}} if o == "pulse" and looks[0] in (4, 5) else await whole2(o, **a)
    line.order = gone
    a, took = await ran(line, clock, B.Body(line, "Ada").get(LOGS, 32))
    check("a look that does not find him is no end of it", a.get("stalled"), a)
    line = Line(clock, shuffle, 0)
    given = line.order

    async def uses_up(o, **a):
        if o == "gather" and "dirt" not in a["what"]:
            line.dirt = 0       # (The pillar took them all.)
        return await given(o, **a)
    line.order = uses_up
    await ran(line, clock, m.run(B.Body(line, "Ada"), LOGS, 32, near=[5, 72, 5], store=[184, 64, 377]))
    dug = [a for o, a in line.orders if o == "gather" and "dirt" in a["what"]]
    check("out of blocks he digs some and goes on", dug and len(line.begun) >= 2, (dug, line.begun))
    line = Line(clock, shuffle, 0)
    real = line.order

    async def none(o, **a):
        return {"ok": False, "error": "no more minecraft:dirt has been seen within 16 blocks"} if o == "gather" and "dirt" in a["what"] else await real(o, **a)
    line.order, line.left = none, (None, (5, 66, 5), {})
    await ran(line, clock, m.run(B.Body(line, "Ada"), LOGS, 32, near=[5, 72, 5], store=[184, 64, 377]))
    check("with none to be had he takes only what he reaches from the ground", line.begun[0]["y"] == [0, 71], line.begun[0])
    spec = importlib.util.spec_from_file_location("smelt", ROOT / "scripts/routines/smelt.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    check("fuel is reckoned by the furnace, in whole pieces", [m.enough(8, 1.5, 19), m.enough(152, 1.5, 19), m.enough(16, 1.5, 9), m.enough(8, 8, 5), m.enough(18, 8, 2)] == [6, 114, 11, 1, 4],
          [m.enough(8, 1.5, 19), m.enough(152, 1.5, 19), m.enough(16, 1.5, 9), m.enough(8, 8, 5), m.enough(18, 8, 2)])

    async def smelts(coal, logs, furnaces, count=20, full=False):
        """(what it was lit with, or the kind of failure; what was put back)"""
        chest, has, put = {"minecraft:coal": coal, "ore:logWood": logs, "ore:plankWood": 0, "gt:ore": count}, {}, {}

        class Hearth:
            async def order(self, o, **a):
                if o == "pulse":
                    return {"ok": True, "agents": {"Ada": {"pos": [0, 64, 0], "carries": {}, "free": 30, "food": 20}}}
                if o == "count":
                    return {"ok": True, "carried": {k: sum(has.get(i, 0) for i in k.split("|")) for k in a["what"]}, "stored": {k: 0 for k in a["what"]}}
                if o == "fetch":
                    for t in a["take"]:
                        n = min(t["count"], chest.get(t["what"], 0))
                        chest[t["what"]] = chest.get(t["what"], 0) - n
                        has[t["what"]] = has.get(t["what"], 0) + n
                    return {"ok": True, "got": {}}
                if o == "find":
                    return {"ok": True, "nearest": [{"at": [i, 64, 0]} for i in range(furnaces)]}
                if o == "smelt":
                    has[a["fuel"]] -= min(has[a["fuel"]], 3)
                    has["gt:ore"] = 0
                    self.lit = a["fuel"]
                    return {"ok": True, "loaded": count, "furnaces": 2}
                if o == "stow":
                    if full:
                        return {"ok": False, "opened": 1, "error": "the chests are full"}
                    put.update({k: has[k] for k in a["what"]})
                    return {"ok": True, "put": {}}
        hearth = Hearth()
        try:
            ada = B.Body(hearth, "Ada")
            ada.memory = lambda name: {}
            await m.run(ada, "gt:ore", count, store=[0, 64, 0], leave=True)
            return hearth.lit, put
        except B.Failed as f:
            return f.kind, put
    check("coal for fewer furnaces than are free will do, when there is nothing else", (await smelts(3, 0, 5))[0] == "minecraft:coal", await smelts(3, 0, 5))
    check("  but logs enough go before it, and the coal goes back", await smelts(3, 99, 5) == ("ore:logWood", {"minecraft:coal": 3, "ore:logWood": 12}), await smelts(3, 99, 5))
    check("  and too little of everything is said", (await smelts(1, 2, 5))[0] == "missing", await smelts(1, 2, 5))
    check("full chests do not undo what is lit", (await smelts(9, 0, 1, full=True))[0] == "minecraft:coal", await smelts(9, 0, 1, full=True))
    print("%d failed" % failed if failed else "all well")
    sys.exit(bool(failed))


asyncio.run(main())
