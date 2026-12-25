#!/usr/bin/env python3
"""The first minutes: an empty chest, empty hands, and a furnace with stone tools wanted. python tests/pretend_start.py 6 16

What tests/chain.py does on a server, here with trees and stone that lie about, ways that are walked and blocks that take
their time, so that a change to the scheduler can be tried in a second in many worlds. The recipes are vanilla's. The times
are set to runs on a small server (a log 4 to 7 s with the way to it, a stone 5 to 15, 1.1 to 2.7 blocks a second, 2 to
8 s for a thing at a table), and some jobs go three times as slow as others; it is a model, not the game.
"""
import argparse, math, os, random, sys, tempfile
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pretend import BASE, Fake, ORES, stack
from scheduler.dispatch import Scheduler, data
from scheduler.world import World

GOAL = {"minecraft:furnace@0": 1, "minecraft:stone_pickaxe@0": 1, "minecraft:stone_axe@0": 1, "minecraft:stone_shovel@0": 1, "minecraft:stone_sword@0": 1}
PLANK, STICK, COBBLE = "ore:plankWood", "minecraft:stick@0", "minecraft:cobblestone@0"
# {what: (how many, of what, on a table?)}
CRAFTS = {"minecraft:planks@0": (4, {"minecraft:log@0": 1}, False), "minecraft:planks@2": (4, {"minecraft:log@2": 1}, False), STICK: (4, {PLANK: 2}, False), "minecraft:crafting_table@0": (1, {PLANK: 4}, False),
          "minecraft:chest@0": (1, {PLANK: 8}, True), "minecraft:wooden_pickaxe@0": (1, {PLANK: 3, STICK: 2}, True), "minecraft:furnace@0": (1, {COBBLE: 8}, True),
          "minecraft:stone_pickaxe@0": (1, {COBBLE: 3, STICK: 2}, True), "minecraft:stone_axe@0": (1, {COBBLE: 3, STICK: 2}, True),
          "minecraft:stone_shovel@0": (1, {COBBLE: 1, STICK: 2}, True), "minecraft:stone_sword@0": (1, {COBBLE: 2, STICK: 1}, True)}
TABLE = "minecraft:crafting_table@0"
WALK = 2.3                  # blocks a second as the crow flies, pauses and all
CHOP, DIG = 4, 6            # seconds a log by hand, a stone with a wooden pickaxe, picked up and all
STONE = (0.5, 0.5, 0.7, 1, 1.5, 2, 3)   # how many times as long, by where one happens to dig: 14 to 147 s for a job in the game
CHESTS = 3                  # seconds at the chests, each time


class Land(Fake):
    def __init__(self, bodies, seed=0):
        super().__init__(bodies)
        self.luck = random.Random(seed)
        far = lambda a, b: (lambda r, w: [round(r * math.cos(w)), 64, round(r * math.sin(w))])(self.luck.uniform(a, b), self.luck.uniform(0, 2 * math.pi))
        self.trees = {tuple(far(12, 48)): self.luck.randint(4, 6) for _ in range(40)}
        self.taken = {}
        self.wood = {t: "minecraft:log@%d" % self.luck.choice((0, 2)) for t in self.trees}
        self.rock = [far(12, 30) for _ in range(4)]
        self.pos = {n: far(0, 4) for n in self.names}
        self.furnaces, self.blast, self.table, self.tooled, self.chests = [], [], False, {}, 1
        for i in (*CRAFTS, "minecraft:log@0", "minecraft:log@2", COBBLE):
            self.kinds.labels.setdefault(i, i)

    def do_agents(self, brief=False):
        return {"ok": True, "agents": [{"name": n, "alive": True, "task": "at it" if n in self.runs else None, "pos": self.pos[n],
                                        "inventory": [dict(stack(i, c), slot=k, **({"tool": {"HarvestLevel": 0}} if "pickaxe" in i else {})) for k, (i, c) in enumerate(self.carried[n].items()) if c > 0]}
                                       for n in self.names]}

    def do_store(self, name, near, radius):
        return {**super().do_store(name, near, radius), "freeSlots": 27 * self.chests - sum(math.ceil(n / (1 if "pickaxe" in i else 64)) for i, n in self.chest.items() if n > 0)}

    def do_base(self, name, near, radius):
        return {"ok": True, "built": []}

    def do_items(self, what, limit=20):
        return {"ok": True, "items": [{"kind": i, "label": i} for i in ORES.get(what, ())]}

    def do_recipes(self, what, limit=8, machine=None):
        words = lambda k: "%s (Oak [%s])" % (k, ORES[k][0]) if k in ORES else "%s [%s]" % (k, k)
        return {"ok": True, "crafting": [{"makes": stack(out, n), "grid": "3x3", "table": table, "takes": [words(k) for k, c in takes.items() for _ in range(c)]}
                                         for out, (n, takes, table) in CRAFTS.items() if self.kinds.match(what, out)]}

    def start(self, body, job):
        a = super().start(body, job)
        if a["ok"]:
            j, run = self.all[job], self.runs[body]
            run["how"] = getattr(self, "on_" + j["routine"])(body, j["args"])
            run["until"] = self.now
        return a

    def work(self):
        for body, run in list(self.runs.items()):
            while self.runs.get(body) is run and run["until"] <= self.now:
                took = next(run["how"], None)
                if took is None:
                    self.end(body)
                elif isinstance(took, str):
                    self.end(body, took)
                else:
                    run["until"] += took

    def stop(self, body, why):
        """He puts away what he has first."""
        run = self.runs.get(body)
        if run and not run.get("off"):
            run.update(off=True, how=self.off(body, run, why))
            run["until"] = self.now
            return True
        return False

    def off(self, body, run, why):
        self.log.append((self.now, body, "STOPPED", self.all[run["job"]]["goal"]))
        if +self.carried[body]:
            yield self.go(body, BASE) + CHESTS

    def go(self, body, to):
        way = math.dist(self.pos[body], to) / WALK
        self.pos[body] = list(to)
        return way

    def on_gather(self, body, a):
        slow = self.luck.choice((1, 1, 1, 1, 1.5, 3))
        tools = a.get("tools") or ()
        for t in tools:
            yield self.go(body, BASE) + CHESTS
            if self.fetch(body, t, 1):
                yield "missing: no tool for it: %s" % t
        got, wood = 0, "log" in (a.get("want") or a["what"])
        if not wood:
            slow = self.luck.choice(STONE)
        if not wood and not tools:
            yield "unseen: none of it"
        while got < a["count"]:
            if wood:
                left = [t for t, n in self.trees.items() if n > 0 and self.taken.get(t, body) == body and self.kinds.match(a.get("want") or a["what"], self.wood[t])]
                at = min(left, key=lambda t: math.dist(t, self.pos[body]))
                # (Nobody goes to a tree that another is at.)
                self.taken = {t: b for t, b in self.taken.items() if b != body}
                self.taken[at] = body
                self.trees[at] -= 1
            else:
                at = min(self.rock, key=lambda t: math.dist(t, self.pos[body]))
            yield self.go(body, at) * min(slow, 1.5) + (CHOP if wood else DIG) * slow
            self.carried[body][self.wood[at] if wood else COBBLE] += 1
            got += 1
        self.taken = {t: b for t, b in self.taken.items() if b != body}
        yield self.go(body, BASE) + CHESTS

    def on_more_chests(self, body, a):
        """Two chests: the wood for them is found on the way."""
        yield self.go(body, BASE) + 60
        self.chests += 2

    def on_craft(self, body, a):
        n, takes, table = CRAFTS[a["what"]]
        yield self.go(body, BASE) + 1
        runs = -(-a["count"] // n)
        for k, c in ({**takes, TABLE: 1 / runs} if table else takes).items():
            if self.fetch(body, k, round(c * runs)):
                yield "missing: %s" % k
        yield CHESTS + 1 + (3 if table else 0)
        for k, c in takes.items():
            for i in list(self.carried[body]):
                if self.kinds.match(k, i):
                    self.carried[body][i] -= c * runs
        self.carried[body][a["what"]] += n * runs
        yield CHESTS / 2

    def on_rounds(self, body, a):
        yield self.go(body, BASE) + CHESTS

    def on_scout(self, body, a):
        yield 60
        yield "unseen: none that way"


def play(bodies, seed=0, goal=GOAL, minutes=8, say=False, levels=True):
    """(Seconds till all of the goal lies in the chest or None, the world, the scheduler.)"""
    land = Land(bodies, seed)
    world = World(tempfile.mkdtemp())
    world.change(lambda c: c.update(base=BASE, **({} if levels else {"levels": {}})))
    s = Scheduler(land, world, land, clock=land.clock, log=(lambda *a: print("%5.0f" % (land.now - 1e9), *a)) if say else lambda *a: None)
    land.do_job(goal="A furnace and stone tools", team="director", data={"needs": dict(goal), "keep": True})
    while land.now < 1e9 + 60 * minutes:
        land.work()
        if all(land.chest[k] >= n for k, n in goal.items()):
            return land.now - 1e9, land, s
        if (land.now - 1e9) % 2 == 0:
            s.tick()
        land.now += 1
    return None, land, s


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bodies", type=int, nargs="+")
    p.add_argument("--worlds", type=int, default=20)
    p.add_argument("--seed", type=int, help="this one world, and all that is done in it")
    a = p.parse_args()
    for n in a.bodies:
        if a.seed is not None:
            took, land, _ = play(n, a.seed, say=True)
            print(took, *["%5.0f %s %s: %s" % (t - 1e9, *x) for t, *x in land.log], sep="\n")
            continue
        took = sorted(play(n, seed)[0] or 9999 for seed in range(a.worlds))
        print("%d agents, %d worlds: half of them within %.0f s, nine in ten within %.0f s, the slowest %.0f s" % (n, len(took), took[len(took) // 2], took[len(took) * 9 // 10 - 1], took[-1]))


if __name__ == "__main__":
    main()
