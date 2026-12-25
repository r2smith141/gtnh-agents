#!/usr/bin/env python3
"""The scheduler against a pretend server (tests/pretend.py): python tests/scheduler_test.py

Made-up recipes and simulated time: it shows that the counting, the order and the sharing out hold together, not that
the pack's recipes are read rightly nor how long anything takes in the game.
"""
import json, os, subprocess, sys, tempfile, threading, time, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pretend import BASE, Fake, serve, serve_runner
from scheduler.__main__ import milestones
from scheduler.book import Book, tidy, whole
from scheduler.dispatch import Scheduler, data
from scheduler.plan import Planner, Want
from scheduler.world import Down, Mod, Runner, World

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATHER = [{"item": "minecraft:iron_ore@0", "what": "minecraft:iron_ore", "seconds": 10, "batch": 16}]


def book(fake, gather=GATHER):
    b = Book(fake)
    for g in [{"item": "ore:logWood", "seconds": 6}, {"item": "minecraft:coal@0", "what": "minecraft:coal_ore", "seconds": 12, "batch": 16}, *gather]:
        b.add_source(g)
    return b


class Planning(unittest.TestCase):
    def plan(self, needs, stock=None, machines=None, tools=None, **kw):
        self.planner = Planner(book(Fake()), {"furnace": 2, "primitiveblastfurnace": 1} if machines is None else machines, **kw)
        plan = self.planner.plan([Want("w", needs)], stock or {}, tools)
        self.made = {}
        for s in plan.steps.values():
            for item, n in s.recipe.out.items():
                self.made[item] = self.made.get(item, 0) + n * s.runs
        return plan

    def test_counts_and_batches(self):
        self.plan({"minecraft:chest@0": 3})
        self.assertEqual(24, sum(n for k, n in self.made.items() if "planks" in k))
        self.assertEqual(12, sum(n for k, n in self.made.items() if "log" in k))

    def test_stock_is_used_first(self):
        plan = self.plan({"minecraft:chest@0": 1}, {"minecraft:planks@0": 3, "minecraft:planks@2": 1, "minecraft:log@2": 2})
        self.assertEqual({"minecraft:chest@0": 1, "minecraft:planks@2": 4}, self.made)
        self.assertFalse(plan.missing)

    def test_nothing_to_do(self):
        self.assertFalse(self.plan({"ore:plankWood": 4}, {"minecraft:planks@2": 4}).steps)

    def test_a_tool_is_made_once(self):
        self.plan({"gt:plate@32": 5, "gt:plate@305": 2})
        self.assertEqual(1, self.made["gt:hammer@0"])
        self.assertEqual(5 * 2 + 6 + 4, self.made["minecraft:iron_ingot@0"])

    def test_a_tool_had_is_not_made(self):
        self.plan({"gt:plate@32": 5}, tools={"gt:hammer@0": 1})
        self.assertNotIn("gt:hammer@0", self.made)

    def test_never_out_of_itself(self):
        # Ingots from blocks, blocks from ingots; charcoal wants fuel, which is charcoal.
        plan = self.plan({"minecraft:iron_block@0": 1, "minecraft:iron_ingot@0": 3, "minecraft:coal@1": 8})
        self.assertFalse(plan.missing)
        self.assertEqual(12, self.made["minecraft:iron_ingot@0"])

    def test_what_nobody_can_make_is_told(self):
        plan = self.plan({"gt:orphan@0": 1, "minecraft:stick@0": 2})
        self.assertEqual(["gt:unknown@0"], list(plan.missing["w"]))
        self.assertIn("minecraft:stick@0", self.made)

    def test_a_machine_that_does_not_stand(self):
        plan = self.plan({"gt:steel@0": 1}, machines={"furnace": 1})
        self.assertIn("primitiveblastfurnace", plan.missing["w"]["gt:steel@0"])

    def test_longest_chain_first(self):
        plan = self.plan({"gt:hull@0": 1}, {"minecraft:iron_ingot@0": 40, "minecraft:coal@0": 64, "gt:hammer@0": 1})
        order = [s.recipe.at + " " + min(s.recipe.out) for s in plan.order()]
        self.assertEqual("primitiveblastfurnace gt:ash@0", order[0])
        self.assertEqual("hand gt:hull@0", order[-1])
        self.assertGreater(plan.eta["w"], 8 * 360)

    def test_urgent_goes_before_long(self):
        p = Planner(book(Fake()), {"primitiveblastfurnace": 1, "furnace": 1})
        plan = p.plan([Want("a", {"gt:steel@0": 8}), Want("b", {"minecraft:chest@0": 1}, urgency=1)], {})
        self.assertIn("b", plan.order()[0].wants)

    def test_a_pin_and_a_ban(self):
        p = self.plan({"ore:plankWood": 2})
        first = next(k for k in self.made if "planks" in k)
        other = {"minecraft:planks@0": "minecraft:planks@2", "minecraft:planks@2": "minecraft:planks@0"}[first]
        self.plan({"ore:plankWood": 2}, pins={"ore:plankWood": "2 " + other})
        self.assertIn(other, self.made)
        self.plan({"ore:plankWood": 2}, banned=[s.recipe.key for s in p.steps.values() if s.recipe.at == "hand"])
        self.assertIn(other, self.made)

    def test_a_route_file(self):
        b = Book()
        b.load_route({"items": {"plate": {"name": "Plate", "id": "gt:plate@1"}, "ingot": {"name": "Ingot", "id": "gt:ingot@1"}, "hammer": {"id": "gt:hammer@0"}},
                      "recipes": [{"id": "a", "out": {"plate": 1}, "in": {"ingot": 2}, "tools": ["hammer"], "at": "hand"}, {"id": "b", "out": {"plate": 1}, "in": {"ingot": 1}, "at": "hand", "alt": True}],
                      "gather": [{"item": "ingot", "what": "~ingot heap", "seconds": 5}, {"item": "hammer", "seconds": 50}]})
        plan = Planner(b).plan([Want("w", {"gt:plate@1": 3})], {})
        self.assertEqual({"gt:ingot@1": 6, "gt:hammer@0": 1, "gt:plate@1": 3}, {min(s.recipe.out): s.runs for s in plan.steps.values()})

    def test_what_is_laid_by_is_not_asked_for_twice(self):
        p = Planner(book(Fake()))
        plan = p.plan([Want("later", {"minecraft:chest@0": 1}, urgency=-1), Want("stock", {"ore:plankWood": 12}, lay=True)], {})
        self.assertEqual(12, sum(s.runs * n for s in plan.steps.values() for k, n in s.recipe.out.items() if "planks" in k))

    def test_a_few_buckets_go_round(self):
        b = Book()
        b.add_recipe({"out": {"gt:brick@0": 2}, "in": {"minecraft:water_bucket": 1, "gt:clay@0": 8}, "at": "hand"})
        b.add_recipe({"out": {"minecraft:water_bucket@0": 1}, "in": {"minecraft:bucket@0": 1, "fluid:water": 1000}, "at": "hand"})
        b.add_source({"item": "gt:clay@0"}), b.add_source({"item": "minecraft:bucket@0"})
        plan = Planner(b).plan([Want("w", {"gt:brick@0": 40})], {})
        self.assertFalse(plan.missing)
        self.assertEqual({"gt:clay@0": 160, "minecraft:bucket@0": 4}, plan.gathered())

    def test_a_worn_tool_is_that_tool(self):
        self.assertEqual("gregtech:gt.metatool.01@12", whole("gregtech:gt.metatool.01@13"))
        self.assertEqual("gregtech:gt.metaitem.01@13", whole("gregtech:gt.metaitem.01@13"))


class Playing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def world(self, **more):
        w = World(self.tmp.name)
        w.change(lambda c: c.update({"base": BASE, "levels": {}, "gather": GATHER, "machines": {"primitiveblastfurnace": {"label": "Bricked Blast Furnace"}}, **more}))
        return w

    def sched(self, fake, world=None):
        return Scheduler(fake, world or self.world(), runner=fake, clock=fake.clock, log=lambda *a: None)

    def play(self, fake, sched, until, hours=8, each=None):
        begun = fake.now
        while not until():
            fake.now += 5
            fake.work()
            sched.tick()
            if each:
                each()
            if fake.now - begun > hours * 3600:
                self.fail("not done in %d h\n%s\n%s" % (hours, "\n".join(map(str, fake.log[-15:])), json.dumps([j for j in fake.all.values() if j["status"] not in ("done", "dropped")], indent=1)[:5000]))
        return fake.now - begun

    def goal(self, fake, needs, **more):
        return fake("job", goal="test", team="director", data={"needs": needs, **more})["job"]["id"]

    def failures(self, fake):
        return [l for l in fake.log if l[2] == "FAILED"]

    def test_from_nothing_to_a_hull(self):
        fake = Fake(12)
        id = self.goal(fake, {"gt:hull@0": 1})
        took = self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")
        self.assertEqual(1, fake.chest["gt:hull@0"])
        self.assertEqual([], self.failures(fake))
        # Eight steel in one furnace are 48 minutes, whatever else; all the rest is to fit about it.
        self.assertLess(took, 75 * 60)

    def test_more_hands_are_not_slower(self):
        # 32 steel in two furnaces are 96 minutes. (Once, with many free, one furnace got the iron and the other stood idle.)
        for n in (12, 32):
            fake = Fake(n)
            fake.blast = [[9, 64, 0], [9, 64, 5]]
            ids = [self.goal(fake, {"gt:hull@0": 1}) for _ in range(4)]
            took = self.play(fake, self.sched(fake), lambda: all(fake.all[i]["status"] == "done" for i in ids))
            self.assertLess(took, 120 * 60)
            self.assertEqual([], self.failures(fake))

    def test_two_schedulers_and_restarts(self):
        fake, world = Fake(12), self.world()
        id = self.goal(fake, {"gt:hull@0": 2})
        two = [self.sched(fake, world), self.sched(fake, World(self.tmp.name))]

        def each():
            two[1].tick()
            if fake.now % 600 < 5:
                two[0].__init__(fake, world, runner=fake, clock=fake.clock, log=lambda *a: None)
        self.play(fake, two[0], lambda: fake.all[id]["status"] == "done", each=each)
        self.assertEqual([], self.failures(fake))
        # (Nothing made twice over: no more steel than was wanted.)
        self.assertEqual(0, fake.chest["gt:steel@0"])
        self.assertEqual(2, fake.chest["gt:hull@0"])

    def test_goals_do_not_share_what_only_one_can_have(self):
        fake = Fake(6)
        a, b = self.goal(fake, {"gt:plate@32": 4}, keep=True), self.goal(fake, {"gt:plate@32": 4})
        self.play(fake, self.sched(fake), lambda: fake.all[b]["status"] == "done")
        self.assertGreaterEqual(fake.chest["gt:plate@32"], 8)
        self.assertEqual("taken", fake.all[a]["status"])

    def test_a_job_of_a_teams_own_waits_for_its_things(self):
        fake = Fake(4)
        id = fake("job", goal="look about", team="building", routine="rounds", args={}, data={"needs": {"minecraft:chest@0": 2}})["job"]["id"]
        seen = []
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done", each=lambda: fake.all[id]["status"] == "taken" and seen.append(fake.chest["minecraft:chest@0"]))
        self.assertGreaterEqual(min(seen), 2)

    def test_after(self):
        fake = Fake(4)
        a = self.goal(fake, {"minecraft:chest@0": 1})
        b = self.goal(fake, {"minecraft:stick@0": 2}, after=[a])
        self.play(fake, self.sched(fake), lambda: fake.all[b]["status"] == "done", each=lambda: self.assertFalse(fake.all[b]["status"] == "done" and fake.all[a]["status"] != "done"))

    def test_casting(self):
        fake = Fake(5, {"gt:claycast@0": 3})
        world = self.world(machines={"casting table": {"at": [[3, 64, 3]]}})
        id = self.goal(fake, {"gt:head@0": 3})
        self.play(fake, self.sched(fake, world), lambda: fake.all[id]["status"] == "done")
        self.assertEqual([], self.failures(fake))
        self.assertEqual((3, 0, 0), (fake.chest["gt:head@0"], fake.chest["gt:claycast@0"], fake.chest["minecraft:iron_ingot@0"]))
        job = next(j for j in fake.all.values() if j.get("routine") == "cast")
        self.assertEqual({"what": "gt:head@0", "metal": "minecraft:iron_ingot@0", "count": 2, "mb": 288, "into": "casting table", "cast": "gt:claycast@0", "at": [3, 64, 3], "store": BASE}, job["args"])

    def test_one_metal_at_a_time(self):
        """Of two metals in one smeltery, each leaving some behind, one is cast to its end before the other."""
        fake = Fake(5, {"gt:a@0": 30, "gt:b@0": 30})
        world, line = self.world(machines={"casting table": {"at": [[3, 64, 3]]}}), []
        route = {"items": {k: {"id": "gt:%s@0" % k} for k in ("a", "b", "x", "y")},
                 "recipes": [{"out": {"fluid:" + m: 144}, "in": {m: 1}, "at": "smeltery"} for m in "ab"]
                 + [{"out": {o: 1}, "in": {"fluid:" + m: 200}, "at": "casting table"} for m, o in ("ax", "by")]}
        path = os.path.join(self.tmp.name, "route.json")
        with open(path, "w") as f:
            json.dump(route, f)
        world.change(lambda c: c.update(routes=[path]))
        self.goal(fake, {"gt:x@0": 3, "gt:y@0": 3})
        self.goal(fake, {"gt:x@0": 2})
        self.play(fake, self.sched(fake, world), lambda: sum(l[2] == "cast" for l in fake.log) >= 6 and not fake.runs)
        cast = [l[3][-1] for l in fake.log if l[2] == "cast"]
        first = 5 if cast[0] == "x" else 3
        self.assertEqual([cast[0]] * first, cast[:first])
        self.assertNotEqual(cast[0], cast[first])

    def test_warped_time(self):
        """The game at twenty times its pace: what takes 6 minutes an ingot is fetched when it is done, not by the clock."""
        fake = Fake(6, {"minecraft:iron_ingot@0": 4, "minecraft:coal@0": 40})
        fake.warp = 20
        id = self.goal(fake, {"gt:steel@0": 4})
        took = self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")
        self.assertLess(took, 4 * 360 / 20 + 60)
        self.assertEqual([], self.failures(fake))

    def test_held_time_is_left_alone(self):
        fake = Fake(2)
        self.goal(fake, {"minecraft:chest@0": 1})
        fake.held, fake.asked = True, type(fake.asked)()
        self.sched(fake).tick()
        self.assertEqual({"time"}, set(fake.asked))

    def test_a_mod_without_time(self):
        fake = Fake(6, {"minecraft:iron_ingot@0": 4, "minecraft:coal@0": 40})
        fake.do_time = lambda: {"ok": False, "code": 404}
        id = self.goal(fake, {"gt:steel@0": 4})
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")
        self.assertEqual([], self.failures(fake))

    def test_the_lv_route_plans(self):
        """All but what no recipe of the route tells of; and the bronze heads are cast."""
        with open(os.path.join(ROOT, "brain", "route", "lv.json"), encoding="utf-8") as f:
            d = json.load(f)
        b = Book()
        with open(os.path.join(ROOT, "scheduler", "gather.json"), encoding="utf-8") as f:
            for g in json.load(f):
                b.add_source(g)
        kind = b.load_route(d)
        machines = {r["at"]: 1 for r in d["recipes"]}
        for m in d["milestones"]:
            plan = Planner(b, machines).plan([Want(m["id"], {kind(k): n for k, n in m["needs"].items()})], {}, {"TConstruct:shovel@0": 1})
            self.assertLessEqual(set(plan.missing.get(m["id"], ())), {"ore:platePaper", "ore:craftingToolShovel"}, m["id"])
            if m["id"] == "better_pick":
                self.assertEqual([3], [s.runs for s in plan.steps.values() if kind("bronze_pick_head") in s.recipe.out])

    def test_milestones(self):
        fake = Fake(4)
        d = {"milestones": [{"id": "b", "needs": {"minecraft:stick": 2}, "after": ["a"]}, {"id": "a", "needs": {"minecraft:chest@0": 1}, "stock": True, "shortcut": {"needs_person": True}}]}
        s = self.sched(fake)
        a, b = [j["id"] for j in milestones(s, d, tidy)]
        self.assertEqual([], milestones(s, d, tidy))
        self.play(fake, s, lambda: "release" in (fake.all[b].get("note") or ""))
        self.assertEqual("done", fake.all[a]["status"])

    def test_a_tool_for_gathering_is_named(self):
        fake = Fake(2, {"gt:hammer@0": 1})
        world = self.world(gather=[{**GATHER[0], "tools": ["ore:craftingToolHardHammer"]}])
        id = self.goal(fake, {"minecraft:iron_ore@0": 4})
        self.play(fake, self.sched(fake, world), lambda: fake.all[id]["status"] == "done")
        self.assertEqual([["ore:craftingToolHardHammer"]], [j["args"].get("tools") for j in fake.all.values() if j.get("routine") == "gather"])

    def test_failures_are_tried_again(self):
        fake = Fake(6)
        fake.breaks = {"craft": ["died: fell", "hungry: nothing to eat"], "gather": ["time: too slow"]}
        id = self.goal(fake, {"minecraft:chest@0": 2})
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")

    def test_stuck_goes_to_the_team(self):
        fake = Fake(4)
        fake.breaks = {"craft": ["bug: the script broke"] * 9}
        id = self.goal(fake, {"minecraft:chest@0": 1})
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "blocked")
        stuck = [j for j in fake.all.values() if j["status"] == "blocked" and j.get("routine")]
        self.assertEqual({"director"}, {j["team"] for j in stuck})
        self.assertEqual([0] * len(stuck), [data(j)["tries"] for j in stuck])

    def test_unseen_is_scouted_for(self):
        fake, world = Fake(4), self.world()
        fake.unseen, fake.where = {"minecraft:iron_ore"}, {"minecraft:iron_ore": "southeast"}
        id = self.goal(fake, {"minecraft:iron_ingot@0": 4})
        self.play(fake, self.sched(fake, world), lambda: fake.all[id]["status"] == "done")
        gone = [l[3] for l in fake.log if l[2] == "scout"]
        self.assertEqual(len(gone), len(set(gone)))
        self.assertLessEqual(len(gone), 7)
        self.assertIn("southeast 256", world.searched("minecraft:iron_ore"))

    def test_nowhere_left_to_look(self):
        fake = Fake(4)
        fake.unseen = {"minecraft:iron_ore"}
        self.goal(fake, {"minecraft:iron_ingot@0": 4})
        self.play(fake, self.sched(fake), lambda: sum(l[2] == "scout" for l in fake.log) == 16 and not fake.runs)
        for _ in range(100):
            fake.now += 5
            fake.work()
        self.assertEqual({"scouting"}, {j["team"] for j in fake.all.values() if j["status"] == "blocked" and j.get("routine")})

    def test_idle_hands_lay_in_stock(self):
        fake, world = Fake(4), self.world(levels={"ore:logWood": 40, "any:food": 9})
        self.play(fake, self.sched(fake, world), lambda: fake.chest["minecraft:log@2"] >= 40 and not fake.runs)
        for _ in range(50):
            fake.now += 5
            fake.work()
        self.assertEqual(40, sum(fake.chest.values()))

    def test_come_back_later(self):
        fake = Fake(2)
        fake("job", goal="harvest", routine="rounds", args={}, data={"every": 600})
        self.play(fake, self.sched(fake), lambda: len(fake.log) == 3)
        times = [l[0] for l in fake.log]
        self.assertGreaterEqual(min(b - a for a, b in zip(times, times[1:])), 600)

    def test_no_way_is_told_and_mended(self):
        fake, world = Fake(4), self.world(gather=[])
        id, s = self.goal(fake, {"minecraft:iron_ingot@0": 1}), self.sched(fake, world)
        self.play(fake, s, lambda: fake.all[id]["status"] == "blocked")
        self.assertIn("Iron Ore", fake.all[id]["note"])
        world.change(lambda c: c.update(gather=GATHER))
        self.play(fake, s, lambda: fake.all[id]["status"] == "done")

    def test_what_a_free_body_carries_is_put_away(self):
        fake = Fake(3)
        fake.carried["Body01"]["minecraft:planks@0"] = 8
        id = self.goal(fake, {"minecraft:chest@0": 1})
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")
        self.assertEqual({"rounds", "craft"}, {l[2] for l in fake.log})

    def test_a_body_that_is_gone(self):
        fake = Fake(2)
        id, s = self.goal(fake, {"ore:logWood": 40}), self.sched(fake)
        fake.now += 5
        s.tick()
        fake.runs.pop("Body01")
        fake.names.remove("Body01")
        self.play(fake, s, lambda: fake.all[id]["status"] == "done")

    def test_a_mod_too_old(self):
        fake = Fake(2)
        self.goal(fake, {"minecraft:chest@0": 1})
        keep = fake.do_job
        fake.do_job = lambda data=None, **q: keep(**q)
        with self.assertRaises(Down):
            self.sched(fake).tick()
        self.assertEqual(["open", "dropped"], [j["status"] for j in fake.all.values()])

    def test_the_board_does_not_fill(self):
        fake, s = Fake(4), None
        for i in range(20):
            self.goal(fake, {"gt:hull@0": 1})
        s = self.sched(fake)
        s.tick()
        self.assertLess(sum(j["status"] in ("open", "taken") and "step" in data(j) for j in fake.all.values()), 16)

    def test_processes_over_the_wire(self):
        """Three schedulers in processes of their own, and three threads that post goals, on one server in real time."""
        begun = time.time()
        fake = Fake(16, {"minecraft:log@0": 400}, clock=lambda: 1e9 + (time.time() - begun) * 200)
        http = serve(fake)
        port = http.server_address[1]
        line = serve_runner(fake, 0)
        for server in (line, http):
            self.addCleanup(server.server_close), self.addCleanup(server.shutdown)
        self.world()
        start = [sys.executable, "-m", "scheduler", "--port", str(port), "--dir", self.tmp.name]
        procs = [subprocess.Popen(start + ["run", "--runner-port", str(line.server_address[1])], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(3)]
        try:
            ids = []
            post = lambda: ids.extend(Mod(port=port)("job", goal="chests", data={"needs": {"minecraft:chest@0": 1}, "keep": True})["job"]["id"] for _ in range(5))
            threads = [threading.Thread(target=post) for _ in range(3)]
            [t.start() for t in threads], [t.join() for t in threads]
            while time.time() - begun < 60 and not all((fake.all[i].get("note") or "").startswith("all there") for i in ids):
                fake.work()
                time.sleep(0.02)
        finally:
            for p in procs:
                p.terminate()
        said = [p.communicate()[0] for p in procs]
        self.assertEqual(15, fake.chest["minecraft:chest@0"], said)
        self.assertEqual([], self.failures(fake))


if __name__ == "__main__":
    unittest.main()
