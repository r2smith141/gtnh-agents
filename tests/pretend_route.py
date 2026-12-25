#!/usr/bin/env python3
"""The LV route (brain/route/lv.json) played by the scheduler in a pretend world: python tests/pretend_route.py 16

Five teams post their milestones at once, each a thread of its own; one scheduler hands out the work; the teams' planners
take a minute to answer. Bodies fetch and bring what the jobs say, so nothing comes of nothing: a job whose things are
not in the chests fails. The recipes and machine times are the route's.

HOW LONG THE HANDS TAKE IS GUESSED, but for logs and cobblestone: the route's seconds for gathering, its minutes for finding and building, and the
numbers below. What it shows is which number of agents waits for what, not how long the real game will take.
"""
import argparse, json, math, os, sys, tempfile, threading
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pretend import BASE, ROOT, Fake
from scheduler.__main__ import milestones
from scheduler.book import Book
from scheduler.dispatch import Scheduler, data, span
from scheduler.world import World

TRIP = 60                   # seconds there and back, for every gathering job
SERVE = 25                  # to load or empty a machine
EACH = {"ore:logWood": 5.5, "cobblestone": 6}    # seconds a piece, as measured on a small server, where the route guesses less
ANSWER = 60                 # till a team's planner has seen that its things are there
STEAM = 6                   # litres a tick from one boiler
# Minutes till the first of a thing is found (the route's `overhead` of the milestones that lay it by); 5 for the others.
FIND = {"clay_ball": 10, "sand": 10, "raw_gypsum": 20, "raw_calcite": 20, "resin": 15, "cobblestone": 0, "ore:logWood": 0, "gravel": 2, "blank_pattern": 0, "raw_diamond": 10, "diamond": 10}
# Whose the milestones are; all others are the building team's.
TEAMS = {"production": ("earthworks", "coke_stock", "stone_dust", "gypsum_calcite", "firebricks", "cast_iron", "second_pair_stock", "third_pair_stock", "lv_steel", "turbine_steel"),
         "scouting": ("zinc", "diamonds", "diamonds_2", "rubber_trees", "nether_sulfur"),
         "engineering": ("turbine_rubber", "turbine_cables", "turbine_circuit", "more_rubber", "block_mold", "ball_mold", "flint_and_steel"),
         "director": ("steam_turbine", "wiremill", "bender")}


class RouteWorld(Fake):
    def __init__(self, bodies, route, fast=()):
        """`fast`: what costs no time, to see what the rest waits for: "machines", "gathering", "building"."""
        super().__init__(bodies)
        self.d, self.fast = route, fast
        self.kind = Book().load_route(route)
        self.find = {self.kind(g["item"]): 60 * FIND.get(g["item"], 5) for g in route["gather"]}
        self.each = {self.kind(g["item"]): EACH.get(g["item"], g["seconds"]) for g in route["gather"]}
        self.steam = {r["at"]: r["steam"] / r["ticks"] for r in route["recipes"] if r.get("steam")}
        self.stations = {*route["machines"], "nether"}
        self.found, self.stand, self.furnaces, self.blast = {}, {}, [], []
        self.chests, self.picks, self.busy, self.burn = 4, 0, Counter(), Counter()
        self.at, self.begun, self.boilers = {}, self.now, 0
        self.level, self.trace = {}, []

    def do_agents(self):
        a = {"ok": True, "agents": [{"name": n, "alive": True, "task": "at it" if n in self.runs else None,
                                     "inventory": [{"id": i.split("@")[0], "meta": int((i + "@0").split("@")[1]), "count": c, "slot": k} for k, (i, c) in enumerate(self.carried[n].items()) if c > 0]}
                                    for n in self.names]}
        for b in a["agents"]:
            b["inventory"].append({"id": "TConstruct:pickaxe", "meta": 0, "count": 1, "slot": 35, "label": "Pickaxe", "tool": {"HarvestLevel": self.level.get(b["name"], 1)}})
            b["inventory"].append({"id": "TConstruct:shovel", "meta": 0, "count": 1, "slot": 34, "label": "Shovel", "tool": {"HarvestLevel": 1}})
        return a

    def slots(self):
        return sum(math.ceil(n / 64) for n in self.chest.values() if n > 0)

    def do_store(self, name, near, radius):
        return {**super().do_store(name, near, radius), "freeSlots": max(0, 27 * self.chests - self.slots())}

    def do_base(self, name, near, radius):
        return {"ok": True, "built": [{"stations": {"Crafting Table": {"count": 1, "at": [[2, 64, 2]]}}}]}

    def do_items(self, what, limit=20):
        return {"ok": True, "items": []}

    def do_recipes(self, what, limit=8, machine=None):
        return {"ok": True}

    def free(self):
        return {n for n in self.names if n not in self.runs}

    def start(self, body, job):
        """Everything is fetched at once and brought at the end: it is the counting that is tried here."""
        j = self.all[job]
        if j["status"] != "open" or body in self.runs:
            raise AssertionError("%s started on %s" % (body, j))
        self.do_job(id=job, status="taken", who=body)
        d, a = data(j), j.get("args") or {}
        takes = d.get("takes") or d.get("needs") or {}
        run = self.runs[body] = {"job": job, "until": self.now + 5}
        for k, n in takes.items():
            if self.fetch(body, k, n):
                run["bad"] = "missing: %s" % k
                return {"ok": True}
        for k in d.get("tools") or ():
            if not any(self.kinds_of(k, i) for i in ["TConstruct:pickaxe@0", "TConstruct:shovel@0", *(i for i, n in self.chest.items() if n > 0)]):
                run["bad"] = "missing: tool %s" % k
                return {"ok": True}
        kind, makes = j["routine"], d.get("makes") or {}
        if kind == "gather":
            item = next(iter(makes))
            if item not in self.found:
                self.found[item] = self.now + self.find.get(item, 0)
            took = TRIP + max(0, self.found[item] - self.now) + a["count"] * self.each.get(item, 3)
            if "gathering" in self.fast:
                took = 5
        elif kind == "craft":
            took = 10 + a["count"] / 2
        elif kind in ("smelt", "machine", "collect"):
            took = SERVE + (0 if a.get("leave", True) else self.lasts(d, a))
        elif kind == "cast":
            took = 60
        elif kind in ("build", "help"):
            took = 5 if "building" in self.fast else 60 * a.get("minutes", 25)
        else:
            took = 15
        run["until"], run["takes"] = self.now + took, takes
        self.burn[kind] += took
        self.trace.append((self.now, took, body, j["goal"], d.get("for") or [], d.get("rank", 0)))
        return {"ok": True, "run": "r"}

    def kinds_of(self, kind, item):
        return self.sched.book.kinds.match(kind, item)

    def fetch(self, body, kind, n):
        for i in sorted(self.chest, key=lambda i: -self.chest[i]):
            if n > 0 and self.chest[i] > 0 and self.kinds_of(kind, i):
                got = min(n, self.chest[i])
                self.chest[i] -= got
                self.carried[body][i] += got
                n -= got
        return n

    def lasts(self, d, a):
        """Seconds a load takes: what the scheduler reckons with, longer where the boilers cannot keep up."""
        m = d["machine"]
        wait = d.get("wait") or 45
        if "machines" in self.fast:
            return 5
        if m in self.steam:
            drawn = self.steam[m] + sum(self.steam.get(k[0], 0) for k, (ready, _) in self.loads.items() if ready > self.now)
            wait *= max(1, drawn / max(1, STEAM * self.boilers))
        return wait

    def work(self):
        for body, run in list(self.runs.items()):
            if run["until"] > self.now:
                continue
            j = self.all[run["job"]]
            d, kind = data(j), j["routine"]
            if run.get("bad"):
                self.end(body, run["bad"])
                continue
            if kind == "collect":
                key = (d["machine"], tuple(d["at"]))
                ready, makes = self.loads.get(key, (0, {}))
                if ready > self.now:
                    self.end(body, "time: not done yet")
                    continue
                self.loads.pop(key, None)
                self.carried[body].update(makes)
            elif d.get("phase") == "load":
                key, took = (d["machine"], tuple(d["at"])), self.lasts(d, j["args"])
                if key in self.loads:
                    self.end(body, "full: %s is full" % (key,))
                    continue
                self.carried[body].clear()
                self.loads[key] = (self.now + took, d["makes"])
                self.busy[d["machine"]] += took
            elif d.get("makes"):
                self.carried[body] = Counter(d["makes"])
            elif d.get("needs") or j["routine"] in ("wild_fibre", "more_chests"):
                self.built(j, self.carried[body])
                self.carried[body].clear()
            if self.slots() + len(self.carried[body]) > 27 * self.chests and self.carried[body]:
                self.end(body, "full: no room in the chests")
                continue
            self.end(body)

    def built(self, j, used):
        self.boilers += round(used[self.kind("small_coal_boiler")])
        if data(j).get("extra") == "room" or data(j).get("milestone") == "ore_line":
            self.chests += 4
        if data(j).get("milestone") in ("first_bronze_pick", "better_pick"):
            for n in [n for n in self.names if self.level.get(n, 0) < 3][:next(iter(data(j)["gives"].values()))]:
                self.level[n] = 3

    # ---- the teams

    def team(self, name, world, errors):
        """One planner: puts its milestones on the board, whatever the others have posted by then."""
        try:
            mine = [m["id"] for m in self.d["milestones"] if (m["id"] in TEAMS[name] if name in TEAMS else not any(m["id"] in t for t in TEAMS.values()))]
            s = Scheduler(self, world, clock=self.clock, log=lambda *a: None)
            for j in milestones(s, self.d, self.kind, name, mine):
                assert j["team"] == name
        except BaseException as e:
            errors.append(e)

    def answer(self):
        """What a planner does when the things for a building are there: a job for each who helps, on the goal itself."""
        by = {m["id"]: m for m in self.d["milestones"]}
        for j in list(self.all.values()):
            d = data(j)
            if j["status"] != "taken" or j.get("routine") or not d.get("keep") or not (j.get("note") or "").startswith("all there"):
                self.at.pop(j["id"], None)
                continue
            if self.now - self.at.setdefault(j["id"], self.now) < ANSWER:
                continue
            m = by.get(d.get("milestone"), {"agents": 2, "overhead": d.get("then", 120) / 60})
            minutes = m.get("overhead") or 0
            if not minutes:
                self("job", id=j["id"], status="done", note="released", data=d)
                continue
            new = []
            for name, n in d.get("gives", {}).items():
                for _ in range(n if not name.startswith("pick") else 0):
                    self.stand[name] = self.stand.get(name, 0) + 1
                    new.append({"name": name} if name == "nether" else {"name": name, "at": [100 + 9 * sorted(self.stations).index(name), 64, self.stand[name] + (self.stand[name] - 1) // 8 * 30 * (name == "furnace")]})
            self("job", id=j["id"], status="open", expect="taken", routine="build", args={"minutes": minutes}, note="to be built",
                 data={**{k: v for k, v in d.items() if k != "keep"}, "machine_new": new})
            for _ in range(min(m["agents"], 4, len(self.names) // 4) - 1):
                self("job", goal="Help with: " + j["goal"][:150], team=j["team"], routine="help", args={"minutes": minutes}, data={"then": d.get("then", 0) + 1e5})


def play(bodies, extras=4, fast=(), step=5, log=None, hours=12, route=os.path.join(ROOT, "brain", "route", "lv.json")):
    with open(route, encoding="utf-8") as f:
        d = json.load(f)
    fake = RouteWorld(bodies, d, fast)
    # (Posted together with lv.json, as in play: flint for the first mortar is made by its recipe.)
    start = os.path.join(ROOT, "brain", "route", "start.json")
    with tempfile.TemporaryDirectory() as tmp:
        world = World(tmp)
        world.change(lambda c: c.update(base=BASE, extras=extras, machines={"furnace": {"at": []}}, routes=[start, route],
                                        gather=[{"item": "TConstruct:blankPattern@0", "seconds": 5}]))
        sched = fake.sched = Scheduler(fake, world, runner=fake, clock=fake.clock, log=lambda *a: None)
        errors = []
        teams = [threading.Thread(target=fake.team, args=(t, world, errors)) for t in (*TEAMS, "building")]
        for t in teams:
            t.start()
        for t in teams:
            t.join()
        if errors:
            raise errors[0]
        posted, reached, idle, said, looked = len(fake.all), {}, 0, None, 0
        everything = {m["id"] for m in d["milestones"]}
        while everything - set(reached):
            fake.now += step
            fake.work()
            fake.answer()
            # (Nothing new on the board and nothing ready: the plan would be the same.)
            now = (fake.asked["job"], sum(data(j).get("ready", 0) <= fake.do_time()["tick"] for j in fake.all.values() if j["status"] == "open"))
            if now != said or fake.now - looked >= 30:
                sched.tick()
                said, looked = (fake.asked["job"], now[1]), fake.now
            idle += step * (bodies - len(fake.runs))
            for m in world.config()["reached"]:
                if m not in reached:
                    reached[m] = (fake.now - fake.begun) / 60
                    if log:
                        log("  %5d %s" % (reached[m], m))
            if fake.now - fake.begun > hours * 3600:
                break
        fake.minutes, fake.reached, fake.posted, fake.left = (fake.now - fake.begun) / 60, reached, posted, everything - set(reached)
        fake.idle = idle / bodies / (fake.now - fake.begun)
    return fake


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bodies", type=int)
    ap.add_argument("--extras", type=int, default=4)
    ap.add_argument("--fast", nargs="*", default=[], choices=("machines", "gathering", "building"))
    ap.add_argument("--route", default=os.path.join(ROOT, "brain", "route", "lv.json"), help="another file than lv.json, to try a change of the route")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    f = play(a.bodies, a.extras, a.fast, route=a.route, log=(lambda l: print(l, flush=True)) if a.v else None)
    total = f.minutes * 60
    print("%d agents, extras %d, fast %s: %d min, turbine %d min; %d%% of the agents' time idle, %d failures, %d chests%s" % (
        a.bodies, a.extras, a.fast, f.minutes, f.reached.get("steam_turbine", 0), 100 * f.idle, sum(l[2] == "FAILED" for l in f.log), f.chests, "; NOT REACHED: %s" % sorted(f.left) if f.left else ""))
    print("  machines: " + ", ".join("%s %d (busy %d%%)" % (m, n, 100 * f.busy[m] / total / (n if m != "furnace" else -(-n // 8))) for m, n in sorted(f.stand.items()) if n))
    print("  hands' hours: " + ", ".join("%s %.1f" % (k, v / 3600) for k, v in f.burn.most_common()))
    if a.v:
        for l in [l for l in f.log if l[2] == "FAILED"][:20]:
            print("  ", round((l[0] - f.begun) / 60), *l[1:])
        for j in f.all.values():
            if f.left and j["status"] not in ("done", "dropped"):
                print("  ", j["id"], j["status"], j["goal"][:60], "|", j.get("note"))


if __name__ == "__main__":
    main()
