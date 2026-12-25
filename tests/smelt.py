#!/usr/bin/env python3
"""scripts/routines/smelt.py against a pretend bank of furnaces, with a clock of its own: python tests/smelt.py [another smelt.py]
Nothing here is shown to work in the game."""
import asyncio, contextlib, importlib.util, pathlib, re, sys, types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("smelt", sys.argv[1] if len(sys.argv) > 1 else ROOT / "scripts" / "routines" / "smelt.py")
smelt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smelt)
smelt.LOOK = 0
CLAY, COAL, BRICK, STORE = "minecraft:clay_ball", "minecraft:coal", "minecraft:brick", [0, 64, 0]
LOG = "minecraft:log@0"


class Bank:
    """Furnaces that take ten seconds a thing and an eighth of a coal, and a body by them. 'share': how many the order puts into each;
    'dead': those that do not burn; 'early': the order ends at once; 'blind': he does not see which are alight."""

    def __init__(self, furnaces, share, dead=(), early=False, blind=False, fuel=1):
        self.all = {f: {"in": 0, "fuel": 0, "burn": 0, "out": 0, "cook": 0} for f in furnaces}
        self.share, self.dead, self.early, self.blind, self.fuel = share, set(dead), early, blind, fuel
        self.now, self.pos, self.has, self.chest, self.result = 0, STORE, {}, {CLAY: 200, COAL: 64}, {}
        self.thief = False      # another takes out all that is done before he does
        self.top = {}   # {furnace: how much wood lies on top in it}
        self.kept, self.halt, self.doing, self.log = {}, False, None, []

    def pass_(self, s):
        for _ in range(int(s)):
            self.now += 1
            for f, t in self.all.items():
                if f in self.dead:
                    continue
                if not t["burn"] and t["in"] and t["fuel"]:
                    t["fuel"], t["burn"] = t["fuel"] - 1, 80
                if t["burn"]:
                    t["burn"] -= 1
                    if t["in"]:
                        t["cook"] += 1
                        if t["cook"] == 10:
                            t["in"], t["out"], t["cook"] = t["in"] - 1, t["out"] + 1, 0

    def give(self, k, n):
        if n:
            self.has[k] = self.has.get(k, 0) + n

    def say(self, *_): pass
    def got(self, **k): self.result.update(k)
    def memory(self, name): return self.kept.setdefault(name, {})
    def waiting(self, *_): return contextlib.nullcontext()
    async def come_to(self, place): self.pos = list(place)
    async def goto(self, to, **k): self.pos = list(to)
    async def count(self, k): return self.has.get(k, 0)

    async def sleep(self, s, *_):
        self.pass_(s)
        await asyncio.sleep(0)

    async def pulse(self):
        self.pass_(1)
        return {"pos": self.pos, "carries": dict(self.has), "doing": self.doing}

    async def fetch(self, store, take):
        for k, n in take.items():
            self.chest[k] -= n
            self.give(k, n)

    async def stow(self, store, what):
        for k in list(what):
            self.chest[k] = self.chest.get(k, 0) + self.has.pop(k, 0)

    async def order(self, o, **a):
        r = await self.attempt(o, **a)
        if r.get("ok") is False:
            raise smelt.Failed(r["error"], r["kind"])
        return r

    async def block(self, at, machine=False):
        t = self.all[tuple(at)]
        return {"id": smelt.LIT if t["burn"] else smelt.FURNACE, "keeps": {"BurnTime": t["burn"]}}

    async def attempt(self, o, **a):
        if o == "find":
            lit = a["what"] == smelt.LIT
            return {"nearest": [{"at": list(f), "id": smelt.LIT if t["burn"] and not self.blind else smelt.FURNACE} for f, t in self.all.items() if not lit or t["burn"] and not self.blind]}
        if o == "stop":
            self.halt = True
            return {"ok": True}
        if o == "tend":
            t = self.all[tuple(a["at"])]
            self.pass_(3)
            if n := self.top.get(tuple(a["at"])):
                if a.get("take"):
                    self.give(LOG, self.top.pop(tuple(a["at"])))
                    return {"ok": True, "took": {LOG: n}, "holds": []}
                return {"ok": True, "took": {}, "holds": [{"id": "minecraft:log", "meta": 0, "count": n, "slot": 0}] + [{"id": COAL, "meta": 0, "count": 1, "slot": 1}] * bool(t["fuel"])}
            took = {}
            for m in a.get("take") or ():
                assert m["slot"] == 0 and m["what"].split("@")[0] == CLAY, m
                n = min(m["count"], t["in"])
                t["in"] -= n
                self.give(CLAY, n)
                took = {CLAY: n}
            return {"ok": True, "took": took, "holds": [{"id": k, "meta": 0, "count": t[s], "slot": i} for i, (s, k) in enumerate((("in", CLAY), ("fuel", COAL), ("out", BRICK))) if t[s]]}
        assert o == "smelt", o
        near = [f for f in self.all if f not in self.top and max(abs(f[0] - self.pos[0]), abs(f[2] - self.pos[2])) <= a.get("radius", 16)]
        self.log.append((a.get("what"), near))
        if "what" not in a:
            n = 0
            for f in near:
                n, self.all[f]["out"] = n + self.all[f]["out"], 0
            self.give(BRICK, n)
            return {"ok": True, "took": {BRICK: n} if n else {}, "burning": sum(self.all[f]["in"] > 0 for f in near)}
        left, ours, took = a["count"], [], 0
        for f, n in zip(near, self.share):
            n = min(n, left)
            t = self.all[f]
            t["in"] += n
            t["fuel"] += self.fuel * -(-n // 8)
            self.give(COAL, -min(self.has.get(COAL, 0), self.fuel * -(-n // 8)))
            left -= n
            ours.append(f)
        into = a["count"] - left
        self.give(CLAY, -into)
        while a["stay"] and not self.early and any(self.all[f]["in"] or self.all[f]["out"] for f in ours) and self.now < 5000:
            self.doing = f"waiting on {sum(self.all[f]['in'] > 0 for f in ours)} furnaces ({into} of {a['count']} in)"
            await asyncio.sleep(0)
            if self.halt:
                self.doing = None
                return {"ok": None, "error": "stopped"}
            for f in ours:
                if not self.all[f]["in"]:
                    self.give(BRICK, self.all[f]["out"])
                    took, self.all[f]["out"] = took + self.all[f]["out"], 0
        for f in ours if self.thief else ():
            self.all[f].update({"in": 0, "out": 0})
        notes = {"notes": ["nothing more could be done at the furnaces"]} if any(self.all[f]["in"] for f in ours) else {}
        return {**notes, "ok": True, "loaded": into, "furnaces": len(ours), "took": {BRICK: took} if took else {}}


bad = 0


def check(what, ok, told=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else " " + str(told)))


def run(b, count, **q):
    smelt.time = types.SimpleNamespace(monotonic=lambda: b.now, time=lambda: b.now)
    b.has, b.halt, b.log, b.result, b.pos, b.now, was = {}, False, [], {}, STORE, b.now, b.now
    try:
        return asyncio.run(smelt.run(b, CLAY, count, store=STORE, furnaces=[2, 64, 0], fuel=COAL, **q)), b.now - was
    except smelt.Failed as f:
        return f.why, b.now - was


ROW = [(2, 64, 0)] + [(14 + i, 64, 0) for i in range(6)]
for count, share in (8, [8]), (16, [16]), (16, [8, 8]), (29, [8, 8, 13]), (36, [8, 8, 8, 12]), (40, [8, 8, 8, 16]):
    for early in False, True:
        b = Bank(ROW, share, early=early)
        a, s = run(b, count)
        check(f"{count} as {share}{', the order over at once' if early else ''}: all come out and are put away", a == {"made": count} and b.chest[BRICK] == count and s < 230, (a, s, b.chest))
b = Bank(ROW, [16], dead=ROW[:1])
a, s = run(b, 16)
check("16 in one that does not burn: over within a minute, all taken out again and put away, and it is named", "2 64 0 does not burn" in str(a) and s < 60 and b.chest.get(CLAY) == 200 and not b.all[ROW[0]]["in"], (a, s, b.chest))
a, s = run(b, 16)
check("  the next one stands where that one is not taken, and all come out", a == {"made": 16} and ROW[0] not in b.log[0][1] and b.result.get("left_out") == [list(ROW[0])], (a, b.log, b.result))
b.dead, b.now = set(), b.now + 700
a, s = run(b, 16)
check("  after ten minutes it is tried again", a == {"made": 16} and ROW[0] in b.log[0][1] and "left_out" not in b.result, (a, b.log))
b = Bank(ROW, [16], dead=ROW[:1])
run(b, 16)
b.dead, b.all[ROW[0]] = set(), {"in": 9, "fuel": 2, "burn": 9, "out": 0, "cook": 0}
a, s = run(b, 16)
check("  seen alight again it is taken again at once", not b.memory("dead furnaces") and ROW[0] in b.log[0][1], (a, b.kept, b.log))
b = Bank(ROW, [8, 8], dead=ROW[:1])
a, s = run(b, 16)
check("16 in two, one of them dead: what burnt is put away, the rest back in the store", "does not burn" in str(a) and "8 of 16" in a and b.chest[BRICK] == 8 and b.chest[CLAY] == 192 and s < 180, (a, s, b.chest))
b = Bank(ROW, [16], dead=ROW[:1])
b.all[ROW[0]]["in"] = 10
a, s = run(b, 16)
check("another's ten of the same kind in the dead one: his own sixteen are taken out and no more", "does not burn" in str(a) and b.all[ROW[0]]["in"] == 10 and b.chest[CLAY] == 200, (a, b.all[ROW[0]], b.chest))
b = Bank(ROW, [16], fuel=0)
a, s = run(b, 16)
check("no fuel went in: told, and none is called dead", "out of fuel" in str(a) and not b.memory("dead furnaces") and b.chest[CLAY] == 200, (a, b.kept))
for early in False, True:
    b = Bank(ROW, [16], blind=True, early=early)
    a, s = run(b, 16)
    check("he does not see that it is alight: looked at from near before anything is said of it, and all come out", a == {"made": 16} and not b.memory("dead furnaces"), (a, s, b.kept))
b = Bank(ROW, [8, 8])
a, s = run(b, 16, without=[[2, 64, 0]])
check("one named to be left out is", a == {"made": 16} and ROW[0] not in b.log[0][1], (a, b.log))
b = Bank(ROW[:1], [8])
a, s = run(b, 8, without=[[2, 64, 0]])
check("  and if it is the only one, that is said, and nothing is put in", "of use" in str(a) and not b.log, a)
b = Bank(ROW, [16])
b.top[ROW[0]] = 1
a, s = run(b, 16)
check("a log on top without fuel: taken out and put away, and the furnace used", a == {"made": 16} and b.chest.get(LOG) == 1 and ROW[0] in b.log[0][1] and "cleared" in b.result, (a, b.chest, b.log))
b = Bank(ROW, [16])
b.top[ROW[0]], b.all[ROW[0]]["fuel"] = 5, 1
a, s = run(b, 16)
check("  with fuel under it, it is somebody's charcoal, and stays", a == {"made": 16} and b.top == {ROW[0]: 5} and "cleared" not in b.result, (a, b.chest))
b = Bank(ROW, [10], early=True)
b.thief = True
a, s = run(b, 10)
check("another has taken all of it out: that is told at once, and is no failure", a == {"made": 0, "others_took": 10} and s < 30, (a, s))
print("%d FAILED" % bad if bad else "all well")
sys.exit(bool(bad))
