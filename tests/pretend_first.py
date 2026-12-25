#!/usr/bin/env python3
"""The start before the route (brain/route/start.json, with lv.json after it): python tests/pretend_first.py 16 [--chest FILE]

From bare hands, or from a chest and tables as they are found, till four pickaxes break iron. As in pretend_route.py the
counting is tried, and the order; how long things take is measured for logs and stone, and guessed for the rest.
"""
import argparse, json, os, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pretend import BASE, stack
from pretend_route import ROOT, RouteWorld
from scheduler.__main__ import milestones
from scheduler.book import Book
from scheduler.dispatch import Scheduler, data
from scheduler.world import World

ROUTE = os.path.join(ROOT, "brain", "route")
# The first real session's chest and tables (all 27 slots of the chest were taken).
FIRST = {"minecraft:flint@0": 13, "minecraft:gravel@0": 5, "minecraft:cobblestone@0": 17, "minecraft:dirt@0": 7, "minecraft:clay_ball@0": 4, "minecraft:log2@1": 10, "minecraft:log@0": 11,
         "Natura:barleyFood@3": 2, "TConstruct:blankPattern@0": 3, "IguanaTweaksTConstruct:clayBucketFired@0": 1, "gregtech:gt.metatool.01@24": 1, "gregtech:gt.metatool.01@14": 1,
         "minecraft:wooden_pickaxe@0": 1, "minecraft:wooden_shovel@0": 1, "minecraft:sapling@0": 32, "minecraft:sapling@5": 1, "minecraft:reeds@0": 6, "minecraft:cactus@0": 2,
         **{"harvestcraft:odd%dItem@0" % i: 1 for i in range(9)}}
STANDS = ("tool station", "stencil table")
PICK, LEVEL_UP = "TConstruct:pickaxe@0", 300


class First(RouteWorld):
    def __init__(self, bodies, start, lv, chest, slots=1):
        super().__init__(bodies, {**lv, "items": {**lv["items"], **start["items"]}, "gather": lv["gather"] + start["gather"], "recipes": lv["recipes"] + start["recipes"]})
        self.chests, self.wear = slots, {}
        self.chest.update(chest)
        self.level = {}

    def do_agents(self):
        a = super().do_agents()
        for b in a["agents"]:
            b["inventory"] = [i for i in b["inventory"] if i["slot"] < 34]
            if b["name"] in self.level:
                b["inventory"].append({"id": "TConstruct:pickaxe", "meta": 0, "count": 1, "slot": 35, "label": "Pickaxe", "tool": {"HarvestLevel": self.level[b["name"]]}})
        return a

    def do_items(self, what, limit=20):
        kinds = {"ore:logWood": ["minecraft:log@0", "minecraft:log@2", "minecraft:log2@1"], "ore:stickWood": ["minecraft:stick@0"], "ore:plankWood": ["minecraft:planks@0", "minecraft:planks@5"],
                 "ore:cobblestone": ["minecraft:cobblestone@0"]}
        return {"ok": True, "items": [{"kind": i, "label": i} for i in kinds.get(what, ())]}

    def start(self, body, job):
        j = self.all[job]
        a = super().start(body, job)
        run, routine = self.runs[body], j["routine"]
        run.pop("bad", None) if "tool TConstruct" in run.get("bad", "") and (body in self.level or any("pickaxe" in i and n > 0 for i, n in self.chest.items())) else None
        if not run.get("bad"):
            run["until"] = {"flint_tools": self.now + 60 + 15 * (j["args"].get("count") or 1), "ensure": self.now + 10, "more_chests": self.now + 60, "wild_fibre": self.now + 240, "level_pick": self.now + 90 + LEVEL_UP * self.each.get("minecraft:cobblestone@0", 6)}.get(routine, run["until"])
        return a

    def built(self, j, used):
        had = self.chests
        super().built(j, used)
        if data(j).get("extra") == "room":
            self.chests = had + (2 if j.get("routine") == "more_chests" else 8)
        if j.get("routine") == "flint_tools":
            self.chest[PICK] += j["args"]["count"]
            self.chest["TConstruct:blankPattern@0"] += 0
        elif j.get("routine") == "wild_fibre" and j["args"]["heading"] == "northeast":
            self.chest["Natura:barleyFood@3"] += 4      # (Who finds it is a guess; it lies there as cotton.)
        elif j.get("routine") in ("ensure", "level_pick"):
            self.level[j["who"]] = j["args"].get("level", 0)
            if j["routine"] == "level_pick":
                self.chest["minecraft:cobblestone@0"] += 96      # (As much as the routine brings home.)


def play(bodies, chest=None, stands=(), hours=2, log=None, only=("stone_kit", "earthworks", "first_hammer", "cauldron", "first_tools", "more_tools", "more_furnaces", "coke_oven")):
    start, lv = (json.load(open(os.path.join(ROUTE, f), encoding="utf-8")) for f in ("start.json", "lv.json"))
    world = World(tempfile.mkdtemp())
    fake = First(bodies, start, lv, chest or {})
    with open(os.path.join(ROOT, "scheduler", "gather.json"), encoding="utf-8") as f:
        gather = json.load(f)
    world.change(lambda c: c.update(base=BASE, gather=gather, levels={}, routes=[os.path.join(ROUTE, "start.json"), os.path.join(ROUTE, "lv.json")],
                                    machines={"furnace": {"at": []}, **{t: {"at": [[1, 64, 1]]} for t in stands}}))
    s = fake.sched = Scheduler(fake, world, runner=fake, clock=fake.clock, log=lambda *a: None)
    kind = Book().load_route
    milestones(s, start, kind(start))
    milestones(s, lv, kind(lv), only=only)
    fake.d = {**lv, "milestones": start["milestones"] + lv["milestones"]}
    said, looked = None, 0
    when, first = {}, sum(m.get("times", 1) for m in start["milestones"])
    while fake.now < fake.begun + 3600 * hours and len(when) < first:
        fake.now += 5
        fake.work()
        fake.answer()
        now = (fake.asked["job"], sum(data(j).get("ready", 0) <= fake.do_time()["tick"] for j in fake.all.values() if j["status"] == "open"))
        if now != said or fake.now - looked >= 30:
            s.tick()
            said, looked = (fake.asked["job"], now[1]), fake.now
        for m in world.config()["reached"]:
            if m not in when and m.rsplit(" ", 1)[0] in {x["id"] for x in start["milestones"]} | {x["id"] + " first" for x in ()}:
                when[m] = (fake.now - fake.begun) / 60
                if log:
                    log("%6.1f min  %s" % (when[m], m))
    return when, fake


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bodies", type=int, nargs="+")
    p.add_argument("--first", action="store_true", help="from the first session's chest and tables, not from nothing")
    p.add_argument("-v", action="store_true", help="and all jobs")
    a = p.parse_args()
    for n in a.bodies:
        print("%d agents, %s:" % (n, "from the first session's chest" if a.first else "from nothing"))
        when, fake = play(n, FIRST if a.first else None, STANDS if a.first else (), log=print)
        for j in fake.all.values():
            if data(j).get("milestone", "").split(" ")[0] in ("flint_picks", "flint_picks_rest", "take_pick", "level_1") and j["status"] != "done":
                print("  not reached:", j["id"], j["status"], j["goal"], "|", j.get("note"))
        if a.v:
            for t, *x in fake.log[:150]:
                print("  %6.1f" % ((t - fake.begun) / 60), *x)


if __name__ == "__main__":
    main()
