#!/usr/bin/env python3
"""The scheduler against a pretend server (tests/pretend.py): python tests/scheduler_test.py

Made-up recipes and simulated time: it shows that the counting, the order and the sharing out hold together, not that
the pack's recipes are read rightly nor how long anything takes in the game.
"""
import contextlib, io, json, math, os, subprocess, sys, tempfile, threading, time, types, unittest, unittest.mock
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pretend import BASE, CRAFTS, NAMES, Fake, serve, serve_runner
from scheduler.__main__ import milestones, pinned, take
from scheduler.book import BACK, Book, tidy, whole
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
        self.assertEqual(24, sum(n for k, n in self.made.items() if "plank" in k))
        self.assertEqual(12, sum(n for k, n in self.made.items() if "log" in k))

    def test_stock_is_used_first(self):
        plan = self.plan({"minecraft:chest@0": 1}, {"minecraft:planks@0": 3, "minecraft:planks@2": 1, "minecraft:log@2": 2})
        self.assertEqual({"minecraft:chest@0": 1, "ore:plankWood": 4}, self.made)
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

    def test_what_comes_later_waits_for_what_comes_first(self):
        """The logs of a goal that waits for another had more to come after them, and took the hands of the first."""
        p = Planner(book(Fake()), {"primitiveblastfurnace": 1, "furnace": 1})
        late = Want("late", {"gt:steel@0": 8}, after=("first",))
        plan = p.plan([Want("first", {"minecraft:chest@0": 4}, then=3600), late, Want("last", {"minecraft:stick@0": 2}, after=("late",))], {"minecraft:iron_ingot@0": 60})
        ranks = {w: max(s.ranks[w] for s in plan.steps.values() if w in s.ranks) for w in ("first", "late")}
        self.assertGreater(ranks["first"], ranks["late"])
        # (Urgent is urgent all the same.)
        late.urgency = 1
        plan = p.plan([Want("first", {"minecraft:chest@0": 4}, then=3600), late], {"minecraft:iron_ingot@0": 60})
        self.assertGreater(min(r for s in plan.steps.values() for r in s.ranks.values()), Planner.URGENT / 2)

    def test_fuel_for_hours_is_fetched_bit_by_bit(self):
        """What a machine is hours at is not all wanted at once: the last of its coal does when it comes to it."""
        p = Planner(book(Fake()), {"primitiveblastfurnace": 1})
        plan = p.plan([Want("w", {"gt:steel@0": 40})], {"minecraft:iron_ingot@0": 40})
        coal = next(s for s in plan.steps.values() if "minecraft:coal@0" in s.recipe.out)
        bits = coal.slices()
        self.assertGreater(len(bits), 3)
        self.assertEqual(coal.runs, sum(n for _, n, _ in bits))
        self.assertEqual(sorted((r for r, _, _ in bits), reverse=True), [r for r, _, _ in bits])
        self.assertGreater(bits[0][0] - bits[-1][0], 3 * 3600)
        # (For what is done in one go it is.)
        few = p.plan([Want("w", {"minecraft:coal@0": 200})], {})
        self.assertEqual(1, len(next(iter(few.steps.values())).slices()))

    def test_worn_out_tools_are_reckoned_with(self):
        """Two hundred plates wear out four hammers and part of a fifth. Their iron is dug with the rest."""
        self.plan({"gt:plate@32": 200}, {"gt:hammer@0": 1})
        self.assertEqual(4, self.made["gt:hammer@0"])
        self.assertEqual(200 * 2 + 4 * 6, self.made["minecraft:iron_ingot@0"])
        self.plan({"gt:plate@32": 40}, {"gt:hammer@0": 1})
        self.assertNotIn("gt:hammer@0", self.made)

    def test_what_turns_out_too_little_is_looked_up_by_itself(self):
        """The hammer to be held in reserve lies there, but the plates take it. That does not have all of the route looked up."""
        p, stock = Planner(book(Fake()), {"primitiveblastfurnace": 1, "furnace": 1}), {"minecraft:iron_ingot@0": 2000, "gt:hammer@0": 1, "gt:steel@0": 5}
        seen, look = [], p._explore
        p._explore = lambda kinds: seen.append(list(kinds)) or look(kinds)
        plan = p.plan([Want("reserve", {"gt:hammer@0": 1, "gt:steel@0": 5}), Want("plates", {"gt:plate@32": 200}, urgency=1)], stock)
        self.assertEqual(5, sum(s.runs for s in plan.steps.values() if "gt:hammer@0" in s.recipe.out))
        self.assertIn(["gt:plate@32", "gt:hammer@0"], seen)
        self.assertFalse(any("gt:steel@0" in kinds for kinds in seen), seen)

    def test_what_is_laid_by_for_nobody_is_for_those_beside_it(self):
        """Coal for the stock of a route, and steel beside it that burns coal: it is not dug twice."""
        p, coal = Planner(book(Fake()), {"primitiveblastfurnace": 1}), {"minecraft:coal@0": 100}
        dug = lambda *wants: sum(s.runs for s in p.plan(list(wants), {"minecraft:iron_ingot@0": 40}).steps.values() if "minecraft:coal@0" in s.recipe.out)
        steel = lambda n: Want("steel", {"gt:steel@0": n})
        self.assertEqual(100, dug(Want("stock", coal, lay=True), steel(10)))
        self.assertEqual(160, dug(Want("stock", coal, lay=True), steel(40)))
        # (One that something comes after goes first, and what is laid by then is there for the others.)
        self.assertEqual(100, dug(Want("stock", coal, lay=True), steel(10), Want("next", {"minecraft:stick@0": 1}, after=("stock",))))

    def test_a_pin_and_a_ban(self):
        ways = {next(iter(r.out)): r for r in book(Fake()).ways("ore:plankWood")}
        self.assertEqual({"ore:plankWood", "minecraft:planks@0", "minecraft:planks@2"}, set(ways))
        for one, other in ("minecraft:planks@0", "minecraft:planks@2"), ("minecraft:planks@2", "minecraft:planks@0"):
            self.plan({"ore:plankWood": 2}, pins={"ore:plankWood": "2 " + other})
            self.assertIn(other, self.made)
            self.plan({"ore:plankWood": 2}, banned=[ways[one].key])
            self.assertIn(other, self.made)

    def test_logs_that_make_no_planks_do_not_count(self):
        """The route says any log makes oak planks. The pack knows better: birch makes birch planks, and a dead log none."""
        fake = Fake()

        def ask(order, **q):
            a = fake(order, **q)
            if order == "items" and q["what"] == "ore:logWood":
                a["items"].append({"kind": "x:dead@0", "label": "Dead Log"})
            return a
        for ask, sorts in (ask, {"minecraft:log@0", "minecraft:log@2"}), (None, set()):
            b = book(ask)
            b.load_route({"recipes": [{"out": {"minecraft:planks@0": 2}, "in": {"ore:logWood": 1}, "at": "hand", "each": True}]})
            b.kinds.learn("ore:plankWood", "minecraft:planks@0")
            plan = Planner(b).plan([Want("w", {"minecraft:stick@0": 8})], {"x:dead@0": 30, "minecraft:log@2": 1})
            made = next(s for s in plan.steps.values() if "minecraft:stick@0" not in s.recipe.out and s.recipe.at == "hand") if ask else None
            if ask:
                self.assertEqual((4, sorts), (made.runs, {k for k, _ in made.recipe.sorts}))
                self.assertEqual({"ore:logWood": 3}, plan.gathered())
            else:
                self.assertEqual([()], [r.sorts for r in b.ways("ore:plankWood") if r.at == "hand"])

    def test_any_log_will_do_where_any_plank_does(self):
        self.plan({"minecraft:chest@0": 2})
        self.assertEqual({"ore:logWood": 8}, self.plan({"minecraft:chest@0": 2}).gathered())
        self.assertEqual({"minecraft:log@0": 8}, self.plan({"minecraft:planks@0": 16}).gathered())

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
        self.assertEqual(12, sum(s.runs * n for s in plan.steps.values() for k, n in s.recipe.out.items() if "plank" in k))

    def test_a_few_buckets_go_round(self):
        b = Book()
        b.add_recipe({"out": {"gt:brick@0": 2}, "in": {"minecraft:water_bucket": 1, "gt:clay@0": 8}, "at": "hand"})
        b.add_recipe({"out": {"minecraft:water_bucket@0": 1}, "in": {"minecraft:bucket@0": 1, "fluid:water": 1000}, "at": "hand"})
        b.add_source({"item": "gt:clay@0"}), b.add_source({"item": "minecraft:bucket@0"})
        plan = Planner(b).plan([Want("w", {"gt:brick@0": 40})], {})
        self.assertFalse(plan.missing)
        self.assertEqual({"gt:clay@0": 160, "minecraft:bucket@0": 4}, plan.gathered())

    def odd(self, *recipes):
        """A book whose recipe page for a plate has these machine recipes on it."""
        told = io.StringIO()
        with contextlib.redirect_stderr(told):
            b = Book(lambda order, **q: {"ok": True, "machines": list(recipes)} if q["what"] == "gt:plate@1" else {"ok": True, "items": []})
            ways = b.ways("gt:plate@1", ("mixer",)) + b.ways("gt:plate@1", ("mixer", "bath"))
        return ways, told.getvalue()

    def test_a_liquid_with_spaces_in_its_name(self):
        for name in "formic acid", "ammonium chloride", "naquadah based liquid fuel mkv", "molten.iron", "acid (weak)":
            ways, told = self.odd({"machine": "mixer", "makes": ["2 Plate [gt:plate@1] (50% of the time)", "1000 mB " + name], "ticks": 20,
                                   "takes": ["400 mB " + name, "3 Dust [gt:dust@1]", "Mold [gt:mold@0] (not used up)"]})
            self.assertEqual({"gt:plate@1": 1, "fluid:" + name: 1000}, ways[0].out)
            self.assertEqual({"gt:dust@1": 3, "fluid:" + name: 400}, ways[0].takes)
            self.assertEqual((("gt:mold@0",), ""), (ways[0].tools, told))

    def test_a_recipe_nobody_can_read_is_left_out_and_told_once(self):
        good = {"machine": "mixer", "makes": ["1 Plate [gt:plate@1]"], "takes": ["1 Dust [gt:dust@1]"], "ticks": 20}
        ways, told = self.odd({**good, "takes": ["some of this and that"]}, good, {"machine": "mixer"}, {**good, "makes": [None]})
        self.assertEqual([{"gt:dust@1": 1}], [r.takes for r in ways[:1]])
        self.assertEqual(1, told.count("some of this and that"))
        self.assertIn("a recipe for gt:plate@1 was left out", told)

    def pack(self):
        """A book with a few pages as the pack has them: {kind: [(how many, [cells])]}."""
        pages = {
            "minecraft:planks@0": [(64, ["Giant Log [tf:giant_log@0]"]), (2, ["Oak Wood [minecraft:log@0]"])],
            "minecraft:stick@0": [(2, ["Oak Twig [carts:parts@73]"]), (2, ["Oak Wood Planks [minecraft:planks@0]"] * 2)],
            "minecraft:flint@0": [(1, ["Flaming Arrow [bg:arrow@4]"]), (1, ["Gravel [minecraft:gravel@0]"] * 3)],
            # (Fifty metals nobody has, and the one in reach last.)
            "ore:craftingToolHardHammer": [(1, ["ore:toolHeadHammerOdd%d (Odd Hammer Head [gt:head@%d])" % (i, i), "Stick [minecraft:stick@0]"]) for i in range(50)] + [(1, ["ore:ingotIron (Iron Ingot [minecraft:iron_ingot@0])"] * 6 + ["Stick [minecraft:stick@0]"])],
            "ore:ingotIron": [(1, ["Iron Thing %d [gt:thing@%d]" % (i, i)]) for i in range(9)],
            "gt:pick@0": [(1, ["Stick [minecraft:stick@0]", "ore:craftingToolHardHammer (Hammer [gt:hammer@0] or 4 more)"])]}
        made = {"ore:ingotIron": "minecraft:iron_ingot@0", "ore:craftingToolHardHammer": "gt:hammer@0"}

        def ask(order, **q):
            if order == "items":
                return {"ok": True, "items": [{"kind": made[q["what"]], "label": "it"}] if q["what"] in made else []}
            id, _, meta = made.get(q["what"], q["what"]).partition("@")
            return {"ok": True, "crafting": [{"makes": {"id": id, "meta": meta or 0, "count": n, "label": id}, "takes": cells} for n, cells in pages.get(q["what"], ())][:q["limit"]]}

        b = Book(ask)
        for item, seconds, what in ("minecraft:log@0", 6, None), ("minecraft:gravel@0", 3, None), ("minecraft:flint@0", 15, "minecraft:gravel"):
            b.add_source({"item": item, "seconds": seconds, "what": what})
        return b

    def test_what_can_be_had_goes_before_the_first_in_the_list(self):
        """64 planks of a giant's log, sticks of twigs, and flint dug for: each stands before the way that can be gone."""
        plan = Planner(self.pack()).plan([Want("w", {"minecraft:stick@0": 4, "minecraft:flint@0": 2})], {})
        self.assertFalse(plan.missing)
        self.assertEqual({"minecraft:log@0": 2, "minecraft:gravel@0": 6}, plan.gathered())

    def test_what_the_pack_does_not_have_is_not_gathered(self):
        """No vanilla ore (WorldGeneration.cfg: disableVanillaOres), no flint out of gravel (IguanaTinkerTweaks: removeFlintDrop). With
        no coal to be found steel is made with charcoal, and flint is crafted."""
        def read(*path):
            with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
                return json.load(f)

        b = Book()
        for g in read("scheduler", "gather.json"):
            self.assertNotRegex(g.get("what") or g["item"], r"^minecraft:\w+_ore")
            b.add_source(g)
        for f in "start.json", "lv.json":
            kind = b.load_route(read("brain", "route", f))
        coal = {r.key for r in b.sources if kind("raw_coal") in r.out}
        stand = {"furnace": 4, "cokeoven": 4, "primitiveblastfurnace": 2, "pick level 1": 4}
        for banned in set(), coal:
            plan = Planner(b, stand, 8, banned).plan([Want("w", {kind("steel_ingot"): 8, kind("flint"): 2})], {"TConstruct:pickaxe@0": 1})
            self.assertFalse(plan.missing)
            # (Three gravel by hand, or one with a mortar, where there is one.)
            self.assertEqual(2, Planner(b, stand, 8, banned).plan([Want("w", {kind("flint"): 2})], {kind("mortar"): 1}).gathered()["minecraft:gravel@0"])
            made = {k for t in plan.steps.values() for k in t.recipe.out}
            self.assertEqual(not banned, kind("coke") in made)
            self.assertEqual(bool(banned), kind("charcoal") in made)
            self.assertEqual(6, plan.gathered()["minecraft:gravel@0"])

    def test_what_is_missing_is_the_plain_thing(self):
        """No way to a hammer: for want of iron, not of a head of the first metal in the list, nor of one of the things that melt to iron."""
        plan = Planner(self.pack()).plan([Want("w", {"gt:pick@0": 1})], {})
        self.assertEqual(["ore:ingotIron"], list(plan.missing["w"]))
        b = self.pack()
        b.add_source({"item": "minecraft:iron_ingot@0", "seconds": 5})
        plan = Planner(b).plan([Want("w", {"gt:pick@0": 1})], {})
        self.assertFalse(plan.missing)
        self.assertEqual(6, plan.gathered()["minecraft:iron_ingot@0"])

    def test_nobody_digs_for_what_may_be_crafted(self):
        """Till the book has told how flint is made, only the logs are gathered."""
        b = self.pack()

        def late(key, how):
            b.late += 1

        b._get = late
        plan = Planner(b).plan([Want("w", {"minecraft:flint@0": 2}), Want("logs", {"minecraft:log@0": 2})], {})
        self.assertTrue(plan.reading)
        self.assertEqual({"minecraft:log@0": 2}, plan.gathered())
        self.assertIn("still being read", plan.missing["w"]["minecraft:flint@0"])

    def test_what_lies_there_is_used_and_nothing_is_made_or_asked_for_it(self):
        """The dusts of nine ores as a way to iron: the live world's scheduler read the pack's book for them, down to what a minecart
        gives in a macerator, and set somebody to craft piles of dust."""
        asked, items = [], {"iron": {"id": "minecraft:iron_ingot@0"}, "raw": {"id": "gt:raw@1"}}
        b = Book(lambda order, **q: asked.append(q["what"]) or {"ok": True, "items": []})
        b.load_route({"items": items, "gather": [{"item": "raw", "what": "~iron ore", "by": "mine", "seconds": 5}], "recipes": [
            {"out": {"iron": 1}, "in": {"raw": 1}, "at": "furnace", "ticks": 200},
            {"out": {"iron": 1}, "in": {"gt:dust@1|gt:dust@2": 1}, "at": "furnace", "ticks": 200, "lying": True}]})
        for there, dug in (({}, 8), ({"gt:dust@1": 3, "gt:dust@2": 2}, 3), ({"gt:dust@2": 20}, 0)):
            asked.clear()
            plan = Planner(b, {"furnace": 1}).plan([Want("w", {"minecraft:iron_ingot@0": 8})], {"minecraft:coal@0": 8, **there})
            self.assertFalse(plan.missing)
            self.assertEqual(dug, plan.gathered().get("gt:raw@1", 0))
            self.assertEqual({"minecraft:iron_ingot@0"}, {k for s in plan.steps.values() if s.recipe.takes for k in s.recipe.out})
            self.assertFalse([k for k in asked if "gt:dust" in k])

    def test_raw_sand_that_lies_there_is_ground_before_it_is_smelted(self):
        """38 raw mineral sands lay in the chests, two iron in each, while seven goals waited for iron."""
        b = Book(lambda order, **q: {"ok": True, "items": []})
        b.load_route({"items": {"iron": {"id": "minecraft:iron_ingot@0"}, "raw": {"id": "gt:raw@1"}}, "gather": [{"item": "raw", "what": "~iron ore", "by": "mine", "seconds": 5}], "recipes": [
            {"out": {"iron": 1}, "in": {"raw": 1}, "at": "furnace", "ticks": 200},
            {"out": {"gt:ground@5": 2}, "in": {"gt:sand@5": 1}, "at": "macerator", "ticks": 800, "lying": True},
            {"out": {"iron": 1}, "in": {"gt:dust@1|gt:ground@5": 1}, "at": "furnace", "ticks": 200, "lying": True},
            {"out": {"iron": 1}, "in": {"gt:sand@5": 1}, "at": "furnace", "ticks": 200, "lying": True}]})
        for mills, there, ground, dug in ((1, {"gt:sand@5": 38}, 4, 0), (1, {"gt:sand@5": 3}, 3, 2), (1, {"gt:sand@5": 3, "gt:dust@1": 5}, 2, 0), (1, {}, 0, 8), (0, {"gt:sand@5": 5}, 0, 3)):
            plan = Planner(b, {"furnace": 1, "macerator": mills}).plan([Want("w", {"minecraft:iron_ingot@0": 8})], {"minecraft:coal@0": 8, **there})
            self.assertFalse(plan.missing)
            self.assertEqual((ground, dug), (sum(s.runs for s in plan.steps.values() if s.recipe.at == "macerator"), plan.gathered().get("gt:raw@1", 0)), there)
        # (Seven are kept for a quest: only by a goal that goes before those that want iron.)
        for urgency, ground in (10, 0), (0, 4), (-10, 4):
            wants = [Want("iron", {"minecraft:iron_ingot@0": 8}), Want("quest", {"gt:sand@5": 7}, urgency)]
            plan = Planner(b, {"furnace": 1, "macerator": 1}).plan(wants, {"minecraft:coal@0": 8, "gt:sand@5": 7})
            self.assertEqual(ground, sum(s.runs for s in plan.steps.values() if s.recipe.at == "macerator"), urgency)
            self.assertEqual(urgency < 10, "quest" in plan.missing, urgency)

    def test_one_thing_not_read_yet_holds_back_only_what_it_may_be_better_for(self):
        """One dust that the book had not told of yet, and all that is made with charcoal for want of coal stood still."""
        b = Book(lambda order, **q: {"ok": True})
        b.load_route({"items": {}, "gather": [{"item": "gt:raw@1", "by": "mine", "seconds": 5}, {"item": "gt:charcoal@0", "by": "mine", "seconds": 5}], "recipes": [
            {"out": {"gt:iron@0": 1}, "in": {"gt:raw@1": 1}, "at": "hand"},
            {"out": {"gt:iron@0": 1}, "in": {"gt:dust@1": 1}, "at": "hand"},
            {"out": {"gt:new@0": 1}, "in": {"gt:dust@1": 1}, "at": "hand"},
            {"out": {"gt:steel@0": 1}, "in": {"gt:iron@0": 1, "fluid:coal": 1}, "at": "hand"},
            {"out": {"gt:steel@0": 1}, "in": {"gt:iron@0": 1, "gt:charcoal@0": 1}, "at": "hand", "alt": True}]})
        tell = b._get

        def late(key, how):
            if "dust" not in key:
                return tell(key, how)
            b.late += 1

        b._get = late
        plan = Planner(b).plan([Want("steel", {"gt:steel@0": 2}), Want("new", {"gt:new@0": 1})], {})
        self.assertTrue(plan.reading)
        self.assertEqual(["new"], list(plan.missing))
        self.assertIn("still being read", plan.missing["new"]["gt:new@0"])
        self.assertEqual({"gt:raw@1": 2, "gt:charcoal@0": 2}, plan.gathered())

    def test_a_bucket_that_comes_back_is_not_paid_for(self):
        """Clay blocks take a bucket of water, which comes back, and one use of a mortar; clay balls take four. With buckets in the chest
        the blocks are the way to clay dust, even for a bucket of clay dust, and no iron is looked for to make more buckets."""
        b = Book()
        for name in ("start", "lv"):
            with open(os.path.join(ROOT, "brain", "route", name + ".json"), encoding="utf-8") as f:
                kind = b.load_route(json.load(f))
        fired = "IguanaTweaksTConstruct:clayBucketFired@0"
        ways = {r.key: r for r in b.ways(kind("clay_dust"))}
        small = next(k for k, r in ways.items() if kind("clay_small_dust") in r.takes)
        for bucket, had, banned in ((fired, 7, ()), ("bucket", 6, ()), (fired, 7, (small,))):
            plan = Planner(b, {"furnace": 16, "crafting table": 1}, 16, banned).plan([Want("w", {kind("clay_dust"): 36})], {kind(bucket): had, kind("mortar"): 1})
            self.assertEqual(({}, {kind("clay_ball"): 144}), (plan.missing, {k: n for k, n in plan.gathered().items() if "gravel" not in k and "log" not in k and "cobble" not in k}), bucket)
            self.assertIn(kind("clay_block"), {k for s in plan.steps.values() for k in s.recipe.out})
        # Without one the first is made of clay dust got the other way.
        plan = Planner(b, {"furnace": 16, "crafting table": 1}, 16).plan([Want("w", {kind("clay_dust"): 36})], {kind("mortar"): 1})
        self.assertEqual({}, plan.missing)

    def test_the_buckets_of_the_route_go_round(self):
        """What a craft of the route takes out of a full bucket leaves the empty one, by the name the route has for it."""
        for name in "start.json", "lv.json":
            with open(os.path.join(ROOT, "brain", "route", name), encoding="utf-8") as f:
                items = json.load(f)["items"]
            for k in ("water_bucket", "concrete_bucket", "clay_bucket_water"):
                if k in items:
                    self.assertIn(items[k]["id"], BACK, name)

    def test_a_worn_tool_is_that_tool(self):
        self.assertEqual("gregtech:gt.metatool.01@12", whole("gregtech:gt.metatool.01@13"))
        self.assertEqual("gregtech:gt.metaitem.01@13", whole("gregtech:gt.metaitem.01@13"))


class Reading(unittest.TestCase):
    """A recipe book that is slow to come, cut short, or another server's."""

    def slow(self, seconds, asked, fake=None):
        fake = fake or Fake()

        def ask(order, **q):
            asked.append((order, q["what"]))
            time.sleep(seconds)
            return fake(order, **q)
        return ask

    def test_what_is_had_is_not_looked_up(self):
        asked = []
        plan = Planner(book(self.slow(0, asked))).plan([Want("w", {"gt:hull@0": 2})], {"gt:hull@0": 2})
        self.assertFalse(plan.steps or plan.missing or asked)

    def test_a_goal_that_used_up_what_another_counted_on(self):
        plan = Planner(book(Fake())).plan([Want("a", {"minecraft:chest@0": 1}, 1), Want("b", {"minecraft:planks@0": 8})], {"minecraft:planks@0": 8})
        self.assertFalse(plan.missing)
        self.assertEqual(8, sum(s.runs * n for s in plan.steps.values() for k, n in s.recipe.out.items() if "plank" in k))

    def test_work_goes_on_while_the_book_is_read(self):
        asked = []
        b = book(self.slow(0.05, asked))
        wants, notes = [Want("logs", {"ore:logWood": 5}), Want("hull", {"gt:hull@0": 1})], []
        for _ in range(100):
            begun = time.monotonic()
            b.hurry(0.02)
            plan = Planner(b, {"furnace": 2, "primitiveblastfurnace": 1}).plan(wants, {})
            self.assertLess(time.monotonic() - begun, 1)
            self.assertGreaterEqual(plan.gathered()["ore:logWood"], 5)
            if not plan.reading:
                break
            notes += plan.missing.get("hull", {}).values()
            time.sleep(0.02)
        b.close()
        self.assertEqual({"the recipe book is still being read"}, set(notes))
        self.assertFalse(plan.reading or plan.missing)
        self.assertEqual(len(asked), len(set(asked)))

    def test_the_order_in_which_the_game_lists_things_is_no_difference(self):
        a = {"crafting": [{"makes": ["A", "B"], "takes": ["C", "D"], "size": [1, 2]}, {"makes": ["E"], "takes": []}]}
        b = {"crafting": [{"takes": [], "makes": ["E"]}, {"size": [1, 2], "makes": ["B", "A"], "takes": ["D", "C"]}]}
        self.assertEqual(Book._sorted(a), Book._sorted(b))
        b["crafting"][1]["makes"] = ["B"]
        self.assertNotEqual(Book._sorted(a), Book._sorted(b))

    def test_a_book_of_another_server(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "recipes.json")
            b = Book(Fake(), path)
            b.ways("gt:hull@0"), b.ways("gt:steel@0"), b.save()
            with open(path) as f:
                kept = json.load(f)
            for foreign in False, True:
                if foreign:
                    for k, a in kept.items():
                        for r in a.get("crafting", ()):
                            r["takes"] = ["Mud [other:mud@0]"]
                        a.pop("machines", None)
                    with open(path, "w") as f:
                        json.dump(kept, f)
                asked, told = [], io.StringIO()
                with contextlib.redirect_stderr(told):
                    b = Book(self.slow(0, asked), path)
                    for _ in range(20):
                        b.hurry(1)
                        ways = b.ways("gt:hull@0")
                        time.sleep(0.01)
                    b.close()
                self.assertEqual(foreign, "are not this server's" in told.getvalue())
                self.assertFalse(any("other:mud@0" in r.takes for r in ways))

    def test_a_kept_book_with_machines_by_name(self):
        """What was asked for one machine is held against the answer for that machine: the mod knows no thing called "x@1<tab>wiremill"."""
        with tempfile.TemporaryDirectory() as d:
            path, asked = os.path.join(d, "recipes.json"), []

            def ask(order, what, limit=8, machine=None):
                asked.append((what, machine))
                return {"ok": False, "error": "after @ a number"} if "\t" in what else {"ok": True, "crafting": [{"makes": [what], "takes": [machine or "nothing"]}]}
            with open(path, "w") as f:
                json.dump({"gt:a@%d\twiremill" % i: {"crafting": [{"makes": ["gt:a@%d" % i], "takes": ["wiremill"]}]} for i in range(8)}, f)
            told = io.StringIO()
            with contextlib.redirect_stderr(told):
                b = Book(ask, path)
                for _ in range(20):
                    b.hurry(1)
                    time.sleep(0.01)
                b.close()
            self.assertNotIn("are not this server's", told.getvalue())
            self.assertEqual({"wiremill"}, {m for _, m in asked})

    def test_a_kept_book_that_was_cut_off(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "recipes.json")
            with open(path, "w") as f:
                f.write('{"gt:a@1": {"crafting": [{"ma')
            with contextlib.redirect_stderr(io.StringIO()) as told:
                b = Book(Fake(), path)
            self.assertIn("read anew", told.getvalue())
            self.assertTrue(b.ways("gt:hull@0"))

    def test_a_long_book_is_read_with_pauses(self):
        asked = []
        b = book(self.slow(0, asked))
        b.pause = 0.1
        b.hurry(0.25)
        for k in ("gt:hull@0", "gt:steel@0", "gt:ash@0", "gt:head@0", "gt:hammer@0"):
            b.ways(k)
        self.assertIn(len(asked), (2, 3))

    def test_a_long_book_is_not_written_down_each_round(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "recipes.json")
            b = Book(Fake(), path)
            b.ways("gt:hull@0"), b.save()
            first = os.path.getsize(path)
            b.ways("gt:steel@0"), b.save()
            self.assertEqual(first, os.path.getsize(path))
            b.close()
            self.assertGreater(os.path.getsize(path), first)

    def test_an_answer_that_was_cut(self):
        ores = [{"makes": {"id": "gt:ingot", "meta": 1, "count": 1}, "of": "Ore %d [gt:ore@%d]" % (i, i)} for i in range(90)]
        for most, there in (1000, 90), (40, 40):
            asks, told = [], io.StringIO()

            def ask(order, what, limit, machine=None):
                asks.append(what)
                return {"ok": True, "furnace": ores[:min(limit, most)], "crafting": []} if order == "recipes" else {"ok": True, "items": []}
            with contextlib.redirect_stderr(told):
                b = Book(ask)
                for i in range(1, 6):
                    self.assertEqual(there if i == 1 else 0, len({min(r.takes) for r in b.ways("gt:ingot@%d" % i)}))
            # (A mod that never tells more is not asked twice for ever.)
            self.assertEqual((10, False) if most == 1000 else (8, True), (len(asks), "gives no more than 40" in told.getvalue()))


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

    def test_a_hole_left_open(self):
        # (As the runner tells it: tests/runner.py. The words of a failure that would be tried again may stand behind it.)
        note = "hole: LEFT OPEN at 217 32 349, dug from 216 33 349: lava. Nobody is sent there; shut it, then `release` this. The run: %s"
        for routine, words in ("stair", "no way to the chests"), ("vein", "out of time"), ("tunnel", "no way to the open, even breaking through (3 cells looked at)"):
            fake = Fake(3)
            s = self.sched(fake, self.world(levels={}))
            id = fake("job", goal="a dig", team="scouting", routine=routine, args={"at": [216, 348]}, data={"may_fail": True})["job"]["id"]
            fake.breaks[routine] = [note % words]
            starts, start = [], fake.start
            fake.start = lambda body, job: (starts.append(job), start(body, job))[1]
            for _ in range(500):
                fake.now += 10
                fake.work()
                s.tick()
            j = fake.all[id]
            self.assertEqual(("blocked", note % words, [id]), (j["status"], j["note"], starts))
            self.assertEqual([], [k["goal"] for k in fake.all.values() if k["id"] != id])
            # (Released, it stays over, for a scheduler begun anew too.)
            fake.do_job(id=id, status="done", note="released")
            self.sched(fake, s.world).tick()
            self.assertEqual("done", j["status"])

    def taking(self, needs, chest, **more):
        """Goals that hold their things, and a mod that has `fetch` and `stop` for whoever is reserved."""
        fake = Fake(4, chest)
        def fetch(name, what, count, near, radius, wait):
            fake.waits.append(wait)
            lack = fake.fetch(name, what, min(count, fake.gets))
            return {"ok": not lack and fake.gets >= count, "error": "the chests are short"}
        fake.waits, fake.gets, fake.do_fetch, fake.do_stop = [], 999, fetch, lambda name: {"ok": True}
        ids = [self.goal(fake, n, keep=True, urgency=u, **m) for n, u, m in needs]
        s = self.sched(fake, self.world(reserved=["Body00"], **more))
        for _ in range(3):
            fake.now += 5
            s.tick()
        return fake, s, ids

    def made(self, fake, s, seconds=1800):
        end = fake.now + seconds
        while fake.now < end:
            fake.now += 5
            fake.work()
            s.tick()
        return [l[3] for l in fake.log]

    PLATE = "gt:plate@32"

    def test_what_is_taken_leaves_its_hold(self):
        needs = [({self.PLATE: 4, "minecraft:stick@0": 2}, 5, {}), ({self.PLATE: 3}, 1, {})]
        for by in "Body00", None:
            fake, s, (a, b) = self.taking(needs, {self.PLATE: 7, "minecraft:stick@0": 2})
            said = []
            # (Only told: nothing changes.)
            before = json.dumps([fake.all, fake.chest])
            self.assertEqual({b: 3, a: 1} if by else {}, take(s, self.PLATE, 4, by, say=said.append))
            self.assertEqual(before, json.dumps([fake.all, fake.chest]))
            if not by:
                fake.fetch("Body00", self.PLATE, 4)
            self.assertEqual({b: 3, a: 1}, take(s, self.PLATE, 4, by, why="a wall", go=True, say=said.append))
            self.assertEqual(4, fake.carried["Body00"][self.PLATE])
            # (Built with. Nothing is made for either from then on, and the one with nothing left is over.)
            fake.carried["Body00"].clear()
            self.assertEqual([], self.made(fake, s))
            self.assertEqual({self.PLATE: 3, "minecraft:stick@0": 2}, fake.all[a]["data"]["needs"])
            self.assertEqual(("taken", "done"), (fake.all[a]["status"], fake.all[b]["status"]))
            self.assertEqual([], [j["goal"] for j in fake.all.values() if j["status"] not in ("done", "dropped") and j["id"] != a])
            with open(os.path.join(s.world.dir, "taken.log")) as f:
                self.assertIn("4 " + self.PLATE, f.read())

    def test_without_it_the_thing_is_made_anew(self):
        fake, s, ids = self.taking([({self.PLATE: 4}, 0, {})], {self.PLATE: 4})
        fake.fetch("Body00", self.PLATE, 4)
        fake.carried["Body00"].clear()
        self.assertTrue(self.made(fake, s))

    def test_the_named_hold_first_and_no_more_than_is_missing(self):
        for chest, holds, less in (7, "a", {"a": 4}), (9, "", {"b": 2}), (9, "a", {"a": 4}), (20, "", {}), (7, "ba", {"b": 3, "a": 1}):
            fake, s, ids = self.taking([({self.PLATE: 4}, 5, {}), ({self.PLATE: 3}, 1, {})], {self.PLATE: chest})
            id = dict(zip("ab", ids))
            self.assertEqual({id[k]: n for k, n in less.items()}, take(s, self.PLATE, 4, "Body00", [id[h] for h in holds], go=True, say=lambda *a: None), (chest, holds))
            fake.carried["Body00"].clear()
            self.assertEqual([], self.made(fake, s, 600), (chest, holds))

    def test_fewer_come_than_were_asked_for(self):
        fake, s, (a,) = self.taking([({self.PLATE: 4}, 0, {})], {self.PLATE: 4})
        fake.gets = 1
        self.assertEqual({a: 1}, take(s, self.PLATE, 3, "Body00", go=True, say=lambda *a: None))
        self.assertEqual({self.PLATE: 3}, fake.all[a]["data"]["needs"])
        fake.gets = 0
        with self.assertRaises(SystemExit):
            take(s, self.PLATE, 3, "Body00", go=True, say=lambda *a: None)
        self.assertEqual({self.PLATE: 3}, fake.all[a]["data"]["needs"])

    def test_taking_is_refused(self):
        fake, s, (a, m) = self.taking([({self.PLATE: 4}, 0, {}), ({self.PLATE: 1}, 0, {"milestone": "wall"})], {self.PLATE: 5})
        for n, by, holds in (0, None, []), (6, "Body00", []), (1, "Body01", []), (1, "Nobody", []), (1, "Body00", ["j99"]):
            before = json.dumps([fake.all, fake.chest])
            with self.assertRaises(SystemExit):
                take(s, self.PLATE, n, by, holds, go=True, say=lambda *a: None)
            self.assertEqual(before, json.dumps([fake.all, fake.chest]))
        # (A milestone is left alone unless it is named.)
        self.assertEqual({a: 4}, take(s, self.PLATE, 5, "Body00", go=True, say=lambda *a: None))
        self.assertEqual({self.PLATE: 1}, fake.all[m]["data"]["needs"])

    def test_a_round_under_way_does_not_make_it_anew(self):
        """The scheduler has looked and not yet handed out when it is taken: it looks again."""
        fake, s, (a,) = self.taking([({self.PLATE: 4}, 0, {})], {self.PLATE: 4})
        think, once = s.think, []
        def late(seen):
            if not once:
                once.append(1)
                fake.fetch("Body00", self.PLATE, 2)
                seen = s.look()
                fake.chest[self.PLATE] += 2
                fake.carried["Body00"].clear()
                take(Scheduler(fake, World(self.tmp.name), clock=fake.clock), self.PLATE, 2, "Body00", go=True, say=lambda *a: None)
                fake.carried["Body00"].clear()
            return think(seen)
        s.think = late
        self.assertEqual([], self.made(fake, s, 600))
        self.assertEqual({self.PLATE: 2}, fake.all[a]["data"]["needs"])

    def failures(self, fake):
        return [l for l in fake.log if l[2] == "FAILED"]

    def test_from_nothing_to_a_hull(self):
        fake = Fake(12)
        id = self.goal(fake, {"gt:hull@0": 1})
        took = self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")
        self.assertEqual(1, fake.chest["gt:hull@0"])
        # (Two who fetch at once, one "any log" and one oak: now and then the first takes the oak. It is tried again.)
        self.assertLessEqual(len(self.failures(fake)), 1)
        self.assertTrue(all("missing" in l[3] for l in self.failures(fake)))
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

    def keeps(self, chest, needs, **more):
        fake = Fake(4, chest)
        fake.names.append("Mine")
        fake.carried["Mine"] = Counter()
        world = self.world(reserved=["Mine"], since={"Mine": 1e12})
        id = self.goal(fake, needs, keep=True, only=True, **more)
        return fake, id, self.sched(fake, world)

    def on(self, fake, s, seconds):
        until = fake.now + seconds
        self.play(fake, s, lambda: fake.now > until)

    def test_a_hold_that_only_keeps_orders_nothing_while_its_things_are_out(self):
        for back in (120, 1800):
            fake, id, s = self.keeps({"gt:plate@32": 4, "gt:steel@0": 2, "minecraft:iron_ingot@0": 64}, {"gt:plate@32": 4})
            self.on(fake, s, 30)
            self.assertIn("all there", fake.all[id]["note"])
            fake.chest["gt:plate@32"], fake.carried["Mine"]["gt:plate@32"] = 0, 4
            self.on(fake, s, back)
            self.assertIn("missing 4 of 4", fake.all[id]["note"])
            self.assertIn("4 in somebody's bag", fake.all[id]["note"])
            fake.chest["gt:plate@32"], fake.carried["Mine"]["gt:plate@32"] = 4, 0
            self.on(fake, s, 60)
            self.assertIn("all there", fake.all[id]["note"])
            self.assertEqual(([], 1), (fake.log, len(fake.all)))

    def test_the_other_kind_of_hold_still_makes_what_is_gone(self):
        fake = Fake(4, {"gt:plate@32": 4})
        self.goal(fake, {"gt:plate@32": 4}, keep=True)
        s = self.sched(fake)
        self.on(fake, s, 30)
        fake.chest["gt:plate@32"] = 0
        self.play(fake, s, lambda: fake.chest["gt:plate@32"] >= 4)

    def test_a_hold_that_only_keeps_takes_nothing_that_is_made_for_a_goal(self):
        # (Its own in a bag, or gone for good: either way the goal has its four made, and no more. Begun anew, it still knows.)
        for bag in (4, 0):
            fake, id, s = self.keeps({"gt:plate@32": 4}, {"gt:plate@32": 4})
            self.on(fake, s, 30)
            fake.chest["gt:plate@32"], fake.carried["Mine"]["gt:plate@32"] = 0, bag
            self.on(fake, s, 120)
            goal, s = self.goal(fake, {"gt:plate@32": 4}, urgency=-1), self.sched(fake, s.world)
            self.play(fake, s, lambda: fake.all[goal]["status"] == "done")
            self.assertEqual(4, fake.chest["gt:plate@32"])
            self.assertIn("missing 4 of 4", fake.all[id]["note"])
            # (Nobody wants them any more: those that are gone it makes good with them, those in the bag come back.)
            fake.chest["gt:plate@32"] += bag
            fake.carried["Mine"]["gt:plate@32"] = 0
            self.on(fake, s, 120)
            self.assertIn("all there", fake.all[id]["note"])
            self.assertEqual(4 + bag, fake.chest["gt:plate@32"])

    def test_what_a_hold_only_keeps_is_used_by_no_goal(self):
        fake, id, s = self.keeps({"gt:plate@32": 4}, {"gt:plate@32": 4})
        goal = self.goal(fake, {"gt:plate@32": 4}, urgency=5, keep=True)
        self.play(fake, s, lambda: "all there" in (fake.all[goal].get("note") or ""))
        self.assertEqual(8, fake.chest["gt:plate@32"])
        self.assertIn("all there", fake.all[id]["note"])

    def test_a_hold_that_only_keeps_what_was_never_there(self):
        fake, id, s = self.keeps({"gt:plate@32": 1}, {"gt:plate@32": 4, "minecraft:chest@0": 2})
        self.on(fake, s, 600)
        self.assertEqual("taken", fake.all[id]["status"])
        self.assertIn("missing 3 of 4", fake.all[id]["note"])
        self.assertIn("2 of 2", fake.all[id]["note"])
        self.assertEqual([], fake.log)
        self.assertLess(self.posts(fake, s, 600), 5)

    def posts(self, fake, s, seconds):
        was = fake.asked["job"]
        self.on(fake, s, seconds)
        return fake.asked["job"] - was

    def test_things_seen_nowhere_for_a_moment_are_still_held(self):
        fake, id, s = self.keeps({"gt:plate@32": 4}, {"gt:plate@32": 4})
        self.on(fake, s, 30)
        fake.chest["gt:plate@32"] = 0
        self.on(fake, s, 20)
        fake.chest["gt:plate@32"] = 4
        goal = self.goal(fake, {"gt:plate@32": 4})
        self.play(fake, s, lambda: fake.all[goal]["status"] == "done")
        self.assertEqual(8, fake.chest["gt:plate@32"])

    def test_the_command_hold(self):
        fake = Fake(2, {"gt:plate@32": 4})
        port = serve(fake).server_address[1]
        old, mile = self.goal(fake, {"gt:plate@32": 4}, keep=True), self.goal(fake, {"gt:plate@32": 4}, keep=True, milestone="x")

        def run(*args):
            return subprocess.run([sys.executable, "-m", "scheduler", "--port", str(port), "--dir", self.tmp.name, *args], cwd=ROOT, capture_output=True, text=True, timeout=60)
        a = run("hold", "gt:plate@32", "4", "--team", "production")
        self.assertEqual(0, a.returncode, a.stderr)
        d = fake.all[a.stdout.strip()]["data"]
        self.assertTrue(d["keep"] and d["only"] and d["needs"] == {"gt:plate@32": 4})
        two = self.goal(fake, {"gt:plate@32": 1}, keep=True)
        self.assertNotEqual(0, run("hold", old, mile).returncode)
        self.assertFalse(any("only" in fake.all[i]["data"] for i in (old, mile)))
        self.assertEqual(0, run("hold", old, two).returncode)
        self.assertTrue(fake.all[old]["data"]["only"] and fake.all[two]["data"]["only"])
        fake.all[old]["status"] = "taken"
        self.assertEqual(0, run("begin", old, "rounds", "{}").returncode)
        self.assertFalse({"keep", "only", "has"} & set(fake.all[old]["data"]))

    def test_what_is_taken_leaves_a_hold_that_only_keeps(self):
        only, quiet = {"only": True}, lambda *a: None
        for by in "Body00", None:           # (fetched with it, or in the bag already)
            for wait in 0, 90, 900:         # (built with at once, or carried about for a while)
                # (7 there, 4 and 3 held: a part of one, all of one, all of one and a part of the other by `--from`, all there is.)
                for n, holds, less in (2, "", {"b": 2}), (3, "", {"b": 3}), (4, "", {"b": 3, "a": 1}), (2, "a", {"a": 2}), (4, "a", {"a": 4}), (5, "ab", {"a": 4, "b": 1}), (7, "", {"b": 3, "a": 4}):
                    what = by, wait, n, holds
                    fake, s, ids = self.taking([({self.PLATE: 4}, 5, only), ({self.PLATE: 3}, 1, only)], {self.PLATE: 7, "minecraft:iron_ingot@0": 64, "gt:hammer@0": 1})
                    id = dict(zip("ab", ids))
                    if not by:
                        fake.fetch("Body00", self.PLATE, n)
                        self.on(fake, s, 90)
                    self.assertEqual({id[k]: m for k, m in less.items()}, take(s, self.PLATE, n, by, [id[h] for h in holds], go=True, say=quiet), what)
                    # (A goal for the same comes at that very moment, more urgent than both: it touches nothing that is still held.)
                    self.goal(fake, {self.PLATE: 2}, urgency=9, keep=True)
                    if not wait:
                        fake.carried["Body00"].clear()
                    self.on(fake, s, max(20, wait))
                    left = {k: {"a": 4, "b": 3}[k] - less.get(k, 0) for k in "ab"}
                    for k, m in left.items():
                        j = fake.all[id[k]]
                        self.assertEqual("taken" if m else "done", j["status"], what)
                        if m:
                            self.assertEqual({self.PLATE: m}, j["data"]["needs"], what)
                            self.assertIn("all there", j["note"], what)
                    fake.carried["Body00"].clear()
                    self.on(fake, s, 900)
                    self.assertTrue(all("all there" in fake.all[id[k]]["note"] for k, m in left.items() if m), what)
                    self.assertEqual(sum(left.values()) + 2, fake.chest[self.PLATE], what)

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

    def test_a_liquid_still_to_come_is_waited_for(self):
        """Nothing goes into a machine for a liquid whose goal is open; but the oil for the next ones, which comes after these, is not waited for."""
        route = {"items": {k: {"id": "gt:%s@0" % k} for k in "ax"}, "recipes": [{"out": {"x": 1}, "in": {"a": 1, "fluid:oil": 200}, "at": "primitiveblastfurnace"}]}
        path = os.path.join(self.tmp.name, "route.json")
        with open(path, "w") as f:
            json.dump(route, f)
        for next_too in False, True:
            fake, world = Fake(3, {"gt:a@0": 4}), self.world()
            fake.at_machine = lambda *a: None
            world.change(lambda c: c.update(routes=[path]))
            oil = self.goal(fake, {"fluid:oil": 800})
            x = self.goal(fake, {"gt:x@0": 4}, after=[oil] if next_too else [])
            if next_too:
                self.goal(fake, {"fluid:oil": 400}, after=[oil, x])
            sched = self.sched(fake, world)
            for _ in range(30):
                fake.now += 5
                fake.work()
                sched.tick()
            loaded = lambda: any(j.get("routine") == "machine" for j in fake.all.values())
            self.assertFalse(loaded())
            fake.all[oil]["status"] = "done"
            self.play(fake, sched, loaded, hours=1)

    def test_a_machine_gets_one_sort_of_each_thing(self):
        """Coal and charcoal do not lie in one slot: a load takes one of them, and no more than there is of it."""
        fake = Fake(6, {"minecraft:iron_ingot@0": 6, "minecraft:coal@0": 9, "minecraft:coal@1": 17})
        id = self.goal(fake, {"gt:steel@0": 6})
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")
        loads = [p for j in fake.all.values() if j.get("routine") == "machine" for p in j["args"]["put"]]
        self.assertTrue(loads)
        self.assertLessEqual({p["what"] for p in loads}, {"minecraft:iron_ingot@0", "minecraft:coal@0", "minecraft:coal@1"})
        self.assertEqual([], self.failures(fake))

    def test_no_more_in_one_job_than_a_tool_lasts_for(self):
        fake = Fake(6, {"minecraft:iron_ingot@0": 100, "gt:hammer@0": 1})
        self.goal(fake, {"gt:plate@32": 40})
        with unittest.mock.patch.dict("scheduler.dispatch.WEARS", {"ore:craftingToolHardHammer": 8}):
            self.sched(fake).tick()
        self.assertEqual([8], [j["args"]["count"] for j in fake.all.values() if j.get("routine") == "craft" and j["status"] == "taken"])

    def test_the_tool_goes_before_what_waits_for_it(self):
        """All the iron there is makes the hammer that the plates want. Kept for the plates, it would be made into neither."""
        for needs in ({"gt:plate@305": 1, "gt:hull@0": 1}, {"gt:hull@0": 1}, {"gt:plate@32": 4}):
            fake = Fake(4, {"minecraft:iron_ingot@0": 6, "gt:steel@0": 10, "minecraft:stick@0": 1, "minecraft:chest@0": 1})
            self.goal(fake, needs)
            self.sched(fake).tick()
            self.assertIn("gt:hammer@0", [j["args"]["what"] for j in fake.all.values() if j.get("routine") == "craft"], needs)

    def test_the_only_tool_is_kept_for_the_goals_whose_turn_it_is(self):
        """Thirty tin plates were made for cables hours before their turn, with the only hammer there was."""
        plates = lambda fake: Counter({data(j)["for"][0]: j["args"]["count"] for j in fake.all.values() if j.get("routine") == "craft" and j["args"]["what"] == "gt:plate@32"})
        for hammers, now, later in ((1, 0, 0), (1, 4, 0), (2, 4, 40), (1, None, 40)):
            fake = Fake(6, {"minecraft:iron_ingot@0": 200, "gt:hammer@0": hammers})
            # (What it waits for is nothing for the hammer; or, with None, there is nothing before it.)
            first = [] if now is None else [self.goal(fake, {"gt:plate@32": now} if now else {"minecraft:coal@0": 30})]
            self.goal(fake, {"gt:plate@32": 40}, after=first)
            with unittest.mock.patch.dict("scheduler.dispatch.WEARS", {"ore:craftingToolHardHammer": 48}):
                self.sched(fake).tick()
            made = plates(fake)
            self.assertEqual((now or 0) + later, sum(made.values()), (hammers, now, later))

    def test_flint_for_worn_pickaxes_is_not_held_back(self):
        """It is for no goal, but nobody digs till he has it."""
        fake = Fake(2, {"minecraft:gravel@0": 20, "gt:hammer@0": 1})
        agents = fake.do_agents

        def worn():
            a = agents()
            a["agents"][0]["inventory"][-1].update(label="Flint Pickaxe", tool={"HarvestLevel": 0, "TotalDurability": 113, "Damage": 105})
            return a
        fake.do_agents = worn
        self.goal(fake, {"minecraft:coal@0": 30})
        with unittest.mock.patch("pretend.CRAFTS", [*CRAFTS, ("minecraft:flint@0", 1, {"minecraft:gravel@0": 1}, 1)]):
            self.sched(fake, self.world(levels={})).tick()
        self.assertIn("minecraft:flint@0", [j["args"]["what"] for j in fake.all.values() if j.get("routine") == "craft"])

    BREAD = "minecraft:bread@0"
    food = unittest.mock.patch.dict("pretend.ORES", {"any:food": (BREAD,)}), unittest.mock.patch.dict("pretend.NAMES", {BREAD: "Bread"})

    def test_who_of_the_idle_is_not_sent_below_ground(self):
        """Not without food, nor with a pickaxe that is nearly worn, nor into ground that is kept away from."""
        way = {"way": [[40, 30, 0], [60, 30, 0]], "stairs": [{"at": [36, 0], "top": 64}], "ores": [{"ore": [50, 31, 1], "stand": [50, 30, 0]}]}
        def sent(args, avoid=(), chest=1, uses=200, idle=True):
            fake = Fake(4, {self.BREAD: chest})
            agents = fake.do_agents
            def worn():
                a = agents()
                for b in a["agents"]:
                    b["inventory"][-1]["tool"].update(TotalDurability=200, Damage=200 - uses)
                return a
            fake.do_agents, fake.at_vein = worn, lambda body, run, a: None
            j = fake.do_job(goal="ore", routine="vein", args=args, data={"idle": True, "urgency": -2000} if idle else {})["job"]["id"]
            self.sched(fake, self.world(levels={}, avoid=[list(b) for b in avoid])).tick()
            return fake.all[j]["status"], fake.all[j].get("note") or ""
        with self.food[0], self.food[1]:
            self.assertEqual("taken", sent(way)[0])
            for bad in ({"chest": 0}, {"uses": 40}):
                self.assertEqual(("open", True), (lambda st, note: (st, "with food" in note))(*sent(way, **bad)), bad)
            # (The tunnel goes under it, the stair begins in it, the ore lies in it, or it is right beside.)
            for zone, ok in (([48, -9, 52, 9], False), ([20, -9, 33, 9], False), ([50, 1, 50, 1], False), ([48, 2, 52, 9], True)):
                status, note = sent(way, avoid=[zone])
                self.assertEqual(("taken" if ok else "blocked", not ok), (status, "kept away" in note), zone)
            # (What a team puts up for now is its own affair.)
            self.assertEqual("taken", sent(way, avoid=[[48, -9, 52, 9]], chest=0, idle=False)[0])

    @food[0]
    @food[1]
    def test_free_hands_dig_at_the_places_that_are_listed(self):
        """Eleven of sixteen stood about beside ore places that were found and approved."""
        fake, chest = Fake(6, {"minecraft:coal@0": 10, self.BREAD: 4}), "minecraft:coal@0"
        s = self.sched(fake, self.world(levels={}))
        begun = lambda: sorted(l[1] for l in fake.log if l[2] == "vein")
        place = lambda **d: fake.do_job(goal="ore", routine="vein", args={}, data={"idle": True, "urgency": -2000, **d})["job"]["id"]
        fake.at_vein = lambda body, run, a: None
        a, b, c = place(level=1), place(level=3), place(upto={chest: 10})
        s.tick()
        self.assertEqual(["taken", "open", "open"], [fake.all[i]["status"] for i in (a, b, c)])
        self.assertIn("level 3", fake.all[b]["note"])
        # (A goal has what hands there are. Nobody is called out of the mine for it.)
        d = place()
        goals = [fake.do_job(goal="more", routine="hold", args={}, data={})["job"]["id"] for _ in range(6)]
        fake.at_hold = lambda body, run, a: None
        s.tick()
        self.assertEqual(("open", "taken"), (fake.all[d]["status"], fake.all[a]["status"]))
        self.assertEqual(5, sum(fake.all[g]["status"] == "taken" for g in goals))
        self.assertNotIn(a, s.called)

    def test_a_round_through_the_tree_farm(self):
        """Put up once by hand, for idle hands: as long as there is less wood than told, again and again, and nobody is called off it."""
        LOG = "minecraft:log2@1"
        fake = Fake(6, {LOG: 100})
        s = self.sched(fake, self.world(levels={}))
        put = lambda: fake.do_job(goal="A round through the tree farm", routine="grove", args={"squares": [[25, 0]], "store": [0, 64, 0]}, data={"needs": {}, "urgency": -2000, "idle": True, "upto": {LOG: 200}, "every": 900})["job"]["id"]
        fake.at_grove = lambda body, run, a: None
        a = put()
        s.tick()
        self.assertEqual("taken", fake.all[a]["status"])
        goals = [fake.do_job(goal="more", routine="hold", args={}, data={})["job"]["id"] for _ in range(6)]
        fake.at_hold = lambda body, run, a: None
        s.tick()
        s.tick()
        self.assertNotIn(a, s.called)
        self.assertEqual(5, sum(fake.all[g]["status"] == "taken" for g in goals))
        # (Over: the next one is put up, for later.)
        fake.do_job(id=a, status="done")
        s.tick()
        s.tick()
        rounds = [j for j in fake.all.values() if j.get("routine") == "grove"]
        self.assertEqual(["done", "open"], [j["status"] for j in rounds])
        self.assertGreater(data(rounds[1])["ready"], fake.do_time()["tick"] if hasattr(fake, "do_time") else 0)
        # (Wood enough: it waits.)
        fake = Fake(6, {LOG: 200})
        s, fake.at_grove = self.sched(fake, self.world(levels={})), lambda body, run, a: None
        a = put()
        s.tick()
        self.assertEqual("open", fake.all[a]["status"])

    def test_idle_hands_load_what_no_goal_has_work_for(self):
        """Three coke ovens stood empty, and nobody fetched wood for them, as there was a goal."""
        r = lambda at, **takes: types.SimpleNamespace(recipe=types.SimpleNamespace(at=at, takes=takes))
        s = self.sched(Fake(1))
        s.book = types.SimpleNamespace(ways=lambda k: [types.SimpleNamespace(at="gather")] if k == "log" else [])
        for step, at, ok in ((r("gather"), {"gather"}, True), (r("cokeoven", log=16), {"furnace"}, True), (r("cokeoven", log=16), {"cokeoven"}, False),
                             (r("cokeoven", log=16, iron=1), set(), False), (r("hand", log=1), set(), False)):
            self.assertEqual(ok, s.spares(step, at))
        fake = Fake(4)
        s = self.sched(fake, self.world(levels={"minecraft:coal@1": 16}))
        stuck = self.goal(fake, {"gt:orphan@0": 1})
        self.play(fake, s, lambda: fake.chest["minecraft:coal@1"] >= 16, hours=1)
        self.assertNotEqual("done", fake.all[stuck]["status"])

    def test_what_a_later_goal_waits_with_is_not_kept_from_the_first(self):
        """The third blast furnace kept the last clay dust till it had brick dust, for which the last mortar was not to be worn out before
        its turn. The first furnace waited for that clay dust, and the third for the first: sixteen stood still for good."""
        crafts = [("gt:clay@0", 1, {"minecraft:cobblestone@0": 1}, 1), ("gt:brick@0", 1, {"minecraft:iron_ore@0": 1}, 1), ("gt:fire@0", 1, {"gt:clay@0": 1, "gt:brick@0": 1}, 0),
                  ("gt:concrete@0", 1, {"gt:clay@0": 1}, 0)]
        with unittest.mock.patch("pretend.CRAFTS", [*CRAFTS, *crafts]), unittest.mock.patch.dict("pretend.SMELTS", {"gt:fire@0": "gt:baked@0"}):
            fake = Fake(4, {"gt:hammer@0": 1, "gt:clay@0": 8, "minecraft:cobblestone@0": 64, "minecraft:iron_ore@0": 64, "minecraft:coal@0": 64})
            first = self.goal(fake, {"gt:concrete@0": 8})
            self.goal(fake, {"gt:baked@0": 40}, after=[first], urgency=1)
            self.play(fake, self.sched(fake, self.world()), lambda: fake.all[first]["status"] == "done", hours=1)

    def test_small_lots_do_not_take_the_furnaces_from_what_lies_ready(self):
        """Three copper at a time took the only furnaces again and again, while 57 bronze dust that the first pickaxes waited for lay there."""
        def first(goals, iron, logs, together=True):
            fake = Fake(8, {"minecraft:iron_ore@0": iron, "minecraft:log@0": logs, "minecraft:coal@0": 400})
            fake.furnaces = [[5, 64, i] for i in range(4)]
            for g, urgency in goals:
                self.goal(fake, g, urgency=urgency)
            self.sched(fake, self.world()).tick()
            return next(j["args"]["what"] for j in fake.all.values() if j.get("routine") == "smelt")
        # (Iron has the longer chain here, steel being made of it.)
        steel, coal = "gt:steel@0", "minecraft:coal@1"
        self.assertIn("iron", first([({steel: 40, coal: 40}, 0)], 40, 40))
        self.assertIn("log", first([({steel: 40, coal: 40}, 0)], 3, 40))
        # (Not for a goal that can wait.)
        self.assertIn("iron", first([({steel: 40}, 5), ({coal: 40}, 0)], 3, 40))

    def test_what_comes_in_slowly_is_not_ordered_again_and_again(self):
        """Iron that came in at 30 an hour was told to take 4 s a piece: 400 to 800 were sent for where 145 were wanted."""
        fake, came, begun = Fake(16), [], 1e9

        def slow(body, run, a):
            # (One piece in 100 s, whoever is there for it.)
            if len(came) < (fake.now - begun) // 100:
                came.append(body)
                fake.carried[body]["minecraft:cobblestone@0"] += 1
                run["n"] = run.get("n", 0) + 1
            if run.get("n") == a["count"]:
                fake.end(body)
        fake.at_gather = slow
        self.goal(fake, {"minecraft:cobblestone@0": 128})
        s = self.sched(fake, self.world())
        self.play(fake, s, lambda: len(came) >= 90)
        ordered = sum(j["args"]["count"] for j in fake.all.values() if j.get("routine") == "gather" and j["status"] != "dropped")
        self.assertLessEqual(ordered, 160)

    def test_goods_in_drawers_are_counted_and_take_no_slots(self):
        """640 nuggets in a drawer are 640, not ten slots of a chest: neither for how large the store is nor for what is free."""
        fake = Fake(4, {"minecraft:gold_nugget@0": 640, "minecraft:cobblestone@0": 70})
        store, drawers = fake.do_store, [{"kind": "minecraft:gold_nugget@0", "count": 640, "room": 100}, {"kind": None}]
        fake.do_store = lambda **q: {**store(**q), "freeSlots": 20, "each": [{"at": [9, 64, 9], "free": 0, "holds": {"minecraft:gold_nugget@0": 640}, "drawers": drawers}]}
        s = self.sched(fake, self.world())
        seen = s.look()
        self.assertEqual((640, 20, 22), (seen.chest.have("minecraft:gold_nugget@0"), seen.room, seen.size))
        slots = lambda **n: s.slots(seen, {"minecraft:" + k + "@0": v for k, v in n.items()})
        self.assertEqual((0, 0, 1, 1), (slots(gold_nugget=64), slots(gold_nugget=100), slots(gold_nugget=101), slots(cobblestone=59)))
        # (A mod that says nothing of drawers, or one that nobody has looked into yet: as before.)
        drawers.clear()
        seen = s.look()
        self.assertEqual((640, 32, 1), (seen.chest.have("minecraft:gold_nugget@0"), seen.size, slots(gold_nugget=64)))

    def test_a_goal_met_by_what_lies_in_a_drawer_starts_nothing(self):
        for held, begun in (640, 0), (3, 1):
            fake = Fake(4, {"minecraft:cobblestone@0": held})
            store = fake.do_store
            fake.do_store = lambda **q: {**store(**q), "each": [{"at": [9, 64, 9], "free": 0, "holds": dict(fake.chest), "drawers": [{"kind": "minecraft:cobblestone@0", "count": held, "room": 1000}]}]}
            self.goal(fake, {"minecraft:cobblestone@0": 600})
            s = self.sched(fake, self.world(levels={}))
            s.tick()
            self.assertEqual(bool(begun), any(j.get("routine") == "gather" for j in fake.all.values()))

    def test_a_chest_nobody_has_opened_is_looked_into(self):
        """The mod had forgotten what a chest held: eleven dust in it counted as missing, and what they were kept for stopped."""
        fake, dark, looks = Fake(4, {"gt:crushed": 3}), [], []
        def store(name, near, radius):
            free = {"at": [9, 64, 9], "seen": False} if dark else {"at": [9, 64, 9], "free": 20, "holds": {"minecraft:iron_ingot@0": 11}}
            return {"ok": True, "notOpenedYet": len(dark), "freeSlots": 30 + free.get("free", 0), "holds": {"gt:crushed": 3, **free.get("holds", {})}, "each": [{"at": [1, 64, 1], "free": 30, "holds": {"gt:crushed": 3}}, free]}
        fake.do_store = store
        fake.at_rounds = lambda body, run, a: (looks.append((fake.now, a["orders"])), fake.end(body))
        s = self.sched(fake, self.world())
        iron = lambda seen: (seen.chest.have("minecraft:iron_ingot@0"), seen.room)
        self.assertEqual((11, 50), iron(s.look()))
        dark.append(1)
        begun = fake.now
        s.tick()
        self.assertEqual([], looks)         # (Somebody may have it open just now.)
        self.assertEqual((11, 50), iron(s.look()))
        def on(seconds):
            for _ in range(seconds // 5):
                fake.now += 5
                fake.work()
                s.tick()
        on(60)
        self.assertEqual([[{"order": "store", "near": BASE, "radius": 16, "look": "new"}]], [o for _, o in looks])
        # (It does not open. What it held is not counted on for long, and it is tried less and less often.)
        on(600)
        self.assertEqual((0, 30), iron(s.look()))
        on(3000)
        self.assertEqual(3, len(looks))
        dark.clear()
        s.tick()
        dark.append(1)
        on(60)
        self.assertEqual(4, len(looks))

    def test_who_is_reserved_and_does_nothing_is_given_back(self):
        """Ten of sixteen were reserved, and most of them stood about."""
        fake, world, top = Fake(4), self.world(reserved=["Body00", "Body01", "Body02", "Body03"]), {"Body01": "9"}
        fake.pos, low = {n: [i * 9.5, 64, 0.5] for i, n in enumerate(fake.names)}, 63
        fake.do_ground = lambda name, at, radius: {"ok": True, "low": low, "high": low + 9, "rows": [top.get(name, "0") * 5] * 5}
        fake.runs["Body02"] = {}
        s = self.sched(fake, world)
        s.tick()
        fake.now += 500
        world.change(lambda c: c.update(since={"Body03": fake.now}))
        s.tick()
        self.assertEqual(4, len(world.config()["reserved"]))
        fake.now += 150
        s.tick()
        # (One is below ground, one at a run, and one was asked for again.)
        self.assertEqual(["Body01", "Body02", "Body03"], world.config()["reserved"])
        del fake.runs["Body02"]
        top.clear()
        s.tick()
        self.assertEqual(["Body02", "Body03"], world.config()["reserved"])
        fake.now += 599
        s.tick()
        self.assertEqual(["Body02"], world.config()["reserved"])

    def test_several_jobs_are_dropped_in_one_go_or_none(self):
        fake = Fake(2)
        ids = [fake("job", goal="g%d" % i, data={"tries": 2, "of": "x", "claim": "Ada"})["job"]["id"] for i in range(4)]
        server, where = serve(fake), tempfile.mkdtemp()
        self.addCleanup(server.server_close), self.addCleanup(server.shutdown)
        def drop(*ids):
            return subprocess.run([sys.executable, "-B", "-m", "scheduler", "--port", str(server.server_address[1]), "--dir", where, "drop", *ids], cwd=ROOT, capture_output=True, text=True)
        was = lambda: [fake.all[i]["status"] for i in ids]
        r = drop(ids[0], "j999", ids[1])
        self.assertEqual((1, "no job j999", ["open"] * 4), (r.returncode, r.stderr.strip(), was()))
        r = drop(ids[0], ids[2], ids[0])
        self.assertEqual((0, ["dropped", "open", "dropped", "open"]), (r.returncode, was()), r.stderr)
        self.assertEqual(({"of": "x"}, "dropped by a planner"), (data(fake.all[ids[0]]), fake.all[ids[0]]["note"]))
        self.assertEqual(0, drop(ids[1]).returncode)
        self.assertEqual(["dropped"] * 3 + ["open"], was())
        self.assertNotEqual(0, drop().returncode)

    def test_who_is_one_teams_is_not_another_teams_to_take(self):
        """Agents were taken off the list, and started by hand by others, in the middle of what a team had them at."""
        server, where = serve(Fake(2)), tempfile.mkdtemp()
        self.addCleanup(server.server_close), self.addCleanup(server.shutdown)
        at = str(server.server_address[1])
        def do(*words):
            r = subprocess.run([sys.executable, "-B", "-m", "scheduler", "--port", at, "--dir", where, *words], cwd=ROOT, capture_output=True, text=True)
            return not r.returncode, r.stdout + r.stderr
        listed = lambda: World(where).config()["reserved"]
        self.assertTrue(do("reserve", "Body00", "--team", "building")[0])
        for words in ("reserve", "Body00", "--team", "production"), ("free", "Body00", "--team", "production"), ("free", "Body00"), ("home", "Body00"):
            ok, said = do(*words)
            self.assertEqual((False, True, ["Body00"]), (ok, "reserved for building" in said, listed()), words)
        self.assertTrue(do("free", "Body00", "--team", "building")[0])
        self.assertEqual([], listed())
        # (No team said: as it always was.)
        self.assertTrue(do("reserve", "Body01")[0] and do("free", "Body01")[0])
        self.assertTrue(do("reserve", "Body01", "--team", "building")[0] and do("free", "Body01", "--force")[0])
        with open(os.path.join(where, "reserved.log"), encoding="utf-8") as f:
            self.assertEqual(6, len(f.readlines()))

    def test_hammers_for_what_is_still_to_come_are_not_made_yet(self):
        """Twelve iron hammers were begun within a minute, for ore of which nobody had dug any."""
        made = lambda fake: sum(j["args"]["count"] for j in fake.all.values() if j.get("routine") == "craft" and j["args"]["what"] == "gt:hammer@0")
        for iron, needs, there, few in ((72, {"gt:hull@0": 60}, 0, (1, 5)), (200, {"gt:plate@32": 600}, 1, (1, 4)), (60, {"gt:hammer@0": 5}, 0, (5, 5))):
            fake = Fake(16, {"minecraft:iron_ingot@0": iron, "minecraft:stick@0": 64, **({"gt:hammer@0": there} if there else {})})
            self.goal(fake, needs)
            s = self.sched(fake)
            s.tick()
            self.assertTrue(few[0] <= made(fake) <= few[1], (needs, made(fake)))
            for _ in range(3):
                fake.now += 5
                s.tick()
            self.assertLessEqual(made(fake), few[1] , needs)
        # (All of it is done all the same: the next is made when one is worn out.)
        fake = Fake(6, {"minecraft:iron_ingot@0": 500, "minecraft:stick@0": 64, "gt:hammer@0": 1})
        id = self.goal(fake, {"gt:plate@32": 200})
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")
        self.assertEqual(200, fake.chest["gt:plate@32"])

    def test_the_last_hammer_gets_a_spare_for_what_is_made_ahead(self):
        """The last one is never given to work ahead of its turn, so without a second the plates for later goals waited. But a chest full of
        iron for them brings no flood of hammers: no more at once than one for every four agents, and one."""
        count = lambda fake, what: sum(j["args"]["count"] for j in fake.all.values() if j.get("routine") == "craft" and j["args"]["what"] == what and j["status"] != "dropped")
        for bodies, iron, plates in (6, 600, 100), (16, 3000, 2000), (32, 9000, 6000):
            fake = Fake(bodies, {"minecraft:iron_ingot@0": iron, "minecraft:stick@0": 64, "gt:hammer@0": 1})
            first = self.goal(fake, {"minecraft:coal@0": 3000})
            self.goal(fake, {"gt:plate@32": plates}, after=[first])
            s, most = self.sched(fake), 0
            for _ in range(40):
                s.tick()
                most = max(most, fake.chest.get("gt:hammer@0", 0) + sum(j["args"]["count"] for j in fake.all.values() if j.get("routine") == "craft" and j["args"]["what"] == "gt:hammer@0" and j["status"] in ("open", "taken")))
                fake.now += 5
                fake.work()
            self.assertGreater(count(fake, "gt:hammer@0"), 0, bodies)
            self.assertGreater(count(fake, "gt:plate@32"), 0, bodies)
            self.assertLessEqual(most, bodies // 4 + 2, bodies)

    def test_later_goals_get_their_plates_when_it_is_their_turn(self):
        fake = Fake(6, {"minecraft:iron_ingot@0": 200, "gt:hammer@0": 1})
        first = self.goal(fake, {"ore:logWood": 30})
        last = self.goal(fake, {"gt:plate@32": 40}, after=[first])
        self.play(fake, self.sched(fake), lambda: fake.all[last]["status"] == "done")
        self.assertEqual(40, fake.chest["gt:plate@32"])

    def test_what_stands_already_is_no_goal(self):
        """A machine built by hand, or a tool in the chests, before the route is posted anew."""
        with open(os.path.join(ROOT, "brain", "route", "lv.json"), encoding="utf-8") as f:
            d = json.load(f)
        kind = Book().load_route(d)
        fake = Fake(2)
        s = self.sched(fake, self.world(machines={"smeltery": {"at": [[1, 64, 1]]}, "casting table": {"at": [[1, 64, 2]]}}, reached=["stone_kit"]))
        goals = {data(j)["milestone"]: data(j) for j in milestones(s, d, kind)}
        self.assertFalse({"smeltery", "casting_table", "stone_kit"} & set(goals))
        self.assertEqual([], milestones(s, d, kind, only=["smeltery"]))
        self.assertRaises(SystemExit, milestones, s, d, kind, only=["smelter"])
        self.assertEqual([], goals["first_bronze_pick"]["after"])
        self.assertTrue(goals["first_hammer"]["lay"] and goals["first_hammer"]["urgency"] == 1 and not goals["first_hammer"].get("keep"))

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

    def test_any_raw_iron_is_smelted(self):
        """Raw iron ore and magnetite that lie in the chests are used like limonite; and without limonite they are dug, with a pickaxe of level 2."""
        ore = "gregtech:gt.metaitem.03@%d"
        for stock in ({ore % 5032: 3, ore % 5870: 2}, {}):
            b = Book()
            for f in ("start.json", "lv.json"):
                with open(os.path.join(ROOT, "brain", "route", f), encoding="utf-8") as file:
                    b.load_route(json.load(file))
            banned = {r.key for r in b.sources if r.args["what"] == "~brown limonite"}
            plan = Planner(b, {"furnace": 2, "pick level 1": 1, "pick level 2": 1}, banned=banned).plan([Want("w", {"minecraft:iron_ingot@0": 5})], {"minecraft:coal@0": 64, **stock}, {"TConstruct:pickaxe@0": 1})
            self.assertEqual({}, plan.missing)
            dug = {k for t in plan.steps.values() if t.recipe.at == "gather" for k in t.recipe.out}
            self.assertTrue(not dug if stock else dug and dug <= {ore % 5032, ore % 5870}, dug)

    def test_fences_want_no_oak(self):
        """Three planks make the piston's fence only if they are oak: it is made of Carpenter's Blocks, with neither steel nor screws of its own."""
        b = Book()
        for f in ("start.json", "lv.json"):
            with open(os.path.join(ROOT, "brain", "route", f), encoding="utf-8") as file:
                b.load_route(json.load(file))
        ways = [r for r in b.ways("minecraft:fence@0", ()) if r.at == "hand"]
        self.assertEqual([{"CarpentersBlocks:blockCarpentersBlock@0": 2, "minecraft:stick@0": 4}], [r.takes for r in ways])
        plan = Planner(b, {"furnace": 2, "pick level 1": 1, "alloysmelter": 1}).plan([Want("w", {"minecraft:piston@0": 6})], {"minecraft:redstone@0": 64}, {"TConstruct:pickaxe@0": 1})
        self.assertEqual({}, plan.missing)
        self.assertFalse([k for t in plan.steps.values() for k in (*t.recipe.takes, *t.recipe.out) if k.startswith("gregtech:gt.metaitem.01@") and k.endswith("305")])

    def test_ores_are_crushed_by_what_stands(self):
        """A hammer lasts 64 crafts, and 72 gypsum dust would take two and a bit. The macerator halves the ore; the forge hammer, once it stands,
        is forty times as fast, unless a pin says otherwise."""
        with open(os.path.join(ROOT, "brain", "route", "lv.json"), encoding="utf-8") as f:
            d = json.load(f)
        b = Book()
        kind = b.load_route(d)
        raw, crushed, dust = kind("raw_gypsum"), kind("gypsum_crushed"), kind("gypsum_dust")
        standing, tools = {"cauldron": 1, "pick level 1": 1, "pick level 2": 1}, {kind("hammer"): 1}
        for more, pins, at, ore in (({}, {}, {"hand"}, 72), ({"macerator": 1}, {}, {"macerator", "hand"}, 36), ({"hammer": 1, "macerator": 1}, {}, {"hammer"}, 72),
                                    ({"hammer": 1, "macerator": 1}, {crushed: "macerator"}, {"macerator", "hammer"}, 36)):
            # (That one will stand once the goal is over is no reason to wait for it.)
            plan = Planner(b, {**standing, **more}, pins=pins).plan([Want("w", {dust: 72}), Want("later", {}, gives={"hammer": 1})], {raw: 100}, tools)
            steps = [t for t in plan.steps.values() if {crushed, kind("gypsum_impure_dust")} & set(t.recipe.out)]
            self.assertEqual((at, ore), ({t.recipe.at for t in steps}, sum(t.runs for t in steps if raw in t.recipe.takes)), (more, pins))

    def test_what_is_pinned_is_not_made_in_another_way(self):
        """Ten gypsum were hammered by hand while the macerator that they were pinned to was still to come, and the hammer broke."""
        with open(os.path.join(ROOT, "brain", "route", "lv.json"), encoding="utf-8") as f:
            d = json.load(f)
        b = Book()
        kind = b.load_route(d)
        raw, crushed, dust = kind("raw_gypsum"), kind("gypsum_crushed"), kind("gypsum_dust")
        standing, stock, tools = {"cauldron": 1, "pick level 1": 1, "pick level 2": 1}, {raw: 100}, {kind("hammer"): 1}
        makes = lambda plan: {t.recipe.at for t in plan.steps.values() if crushed in t.recipe.out}
        self.assertEqual({"hand"}, makes(Planner(b, standing).plan([Want("w", {dust: 8})], stock, tools)))
        plan = Planner(b, standing, pins={crushed: "macerator"}).plan([Want("w", {dust: 8})], stock, tools)
        self.assertEqual(set(), makes(plan))
        self.assertEqual("it is pinned to 'macerator', and there is no macerator yet", plan.missing["w"][crushed])
        # (One that is to come is waited for.)
        plan = Planner(b, standing, pins={crushed: "macerator"}).plan([Want("w", {dust: 8}), Want("later", {}, gives={"macerator": 1})], stock, tools)
        self.assertEqual(({"macerator"}, {}), (makes(plan), plan.missing))
        plan = Planner(b, standing, pins={crushed: "mazerator"}).plan([Want("w", {dust: 8})], stock, tools)
        self.assertEqual("it is pinned to 'mazerator', and no recipe is called that", plan.missing["w"][crushed])

    def test_a_pin_by_another_name_and_one_that_is_blocked(self):
        ways = {next(iter(r.out)): r for r in book(Fake()).ways("ore:plankWood")}
        pins = {"minecraft:planks@0": "no such"}
        plan = Planner(book(Fake()), {}, pins=pins).plan([Want("w", {"ore:plankWood": 2})], {"minecraft:log@0": 1, "minecraft:log@2": 1})
        self.assertNotIn("minecraft:planks@0", [k for t in plan.steps.values() for k in t.recipe.out])
        key = ways["minecraft:planks@2"].key
        plan = Planner(book(Fake()), {}, pins={"minecraft:planks@2": "planks"}, banned=[key]).plan([Want("w", {"minecraft:planks@2": 2})], {"minecraft:log@2": 4})
        self.assertIn("blocked", plan.missing["w"]["minecraft:planks@2"])

    def test_a_pin_that_no_recipe_answers_to_is_refused(self):
        b = Book()
        with open(os.path.join(ROOT, "brain", "route", "lv.json"), encoding="utf-8") as f:
            crushed = b.load_route(json.load(f))("gypsum_crushed")
        sched = types.SimpleNamespace(book=b, rules=lambda: {"machines": {"hammer": {}}})
        self.assertEqual("pinned", pinned(sched, crushed, "hammer"))
        self.assertIn("no macerator", pinned(sched, crushed, "macerator"))
        with self.assertRaisesRegex(SystemExit, "not pinned.*(.|\n)*hammer"):
            pinned(sched, crushed, "mazerator")

    def test_the_first_blast_furnace_while_iron_is_short(self):
        """Concrete in clay buckets, not sixteen of iron; and with a pin the macerator makes two ingots of each raw ore."""
        b = Book()
        for f in ("start.json", "lv.json"):
            with open(os.path.join(ROOT, "brain", "route", f), encoding="utf-8") as file:
                kind = b.load_route(json.load(file))
        iron, raw = "minecraft:iron_ingot@0", kind("raw_iron")
        stock = {kind(k): n for k, n in dict(firebrick=216, gypsum_dust=72, calcite_dust=72, stone_dust=36, clay_dust=400, quartz_sand_dust=36, furnace=4, brick=64).items()} | {raw: 200, "minecraft:stick@0": 64}
        tools = {kind("hammer"): 1, kind("wrench"): 1, "TConstruct:shovel@0": 1}
        for pins, ore in ({}, 56), ({iron: "gt.metaitem.01@"}, 28):
            plan = Planner(b, {"furnace": 16, "macerator": 1, "pick level 1": 1}, pins=pins).plan([Want("w", {kind("firebrick_casing"): 32, kind("bbf_controller"): 1})], stock, tools)
            self.assertEqual({}, plan.missing)
            self.assertFalse([t.id for t in plan.steps.values() if "minecraft:bucket@0" in t.recipe.out])
            self.assertEqual(ore, sum(t.runs * n for t in plan.steps.values() for k, n in t.recipe.takes.items() if raw in k.split("|")))

    def test_the_lv_route_plans(self):
        """All but what no recipe of the route tells of; and the bronze heads are cast."""
        with open(os.path.join(ROOT, "brain", "route", "lv.json"), encoding="utf-8") as f:
            d = json.load(f)
        b = Book()
        with open(os.path.join(ROOT, "scheduler", "gather.json"), encoding="utf-8") as f:
            for g in json.load(f):
                b.add_source(g)
        # (The two are posted together. The first flint for a mortar is crafted by hand, by the recipe in start.json.)
        with open(os.path.join(ROOT, "brain", "route", "start.json"), encoding="utf-8") as f:
            b.load_route(json.load(f))
        kind = b.load_route(d)
        machines = {r["at"]: 1 for r in d["recipes"]} | {"nether": 1, "pick level 1": 8, "pick level 2": 3, "pick level 3": 3}
        for m in d["milestones"]:
            plan = Planner(b, machines).plan([Want(m["id"], {kind(k): n for k, n in m["needs"].items()})], {}, {"TConstruct:shovel@0": 1, "TConstruct:pickaxe@0": 1})
            self.assertLessEqual(set(plan.missing.get(m["id"], ())), {"ore:platePaper", "ore:craftingToolShovel"}, m["id"])
            if m["id"] == "better_pick":
                self.assertEqual([4], [s.runs for s in plan.steps.values() if kind("bronze_pick_head") in s.recipe.out])

    def test_milestones(self):
        fake = Fake(4)
        d = {"milestones": [{"id": "b", "needs": {"minecraft:stick": 2}, "after": ["a"]}, {"id": "a", "needs": {"minecraft:chest@0": 1}, "stock": True, "shortcut": {"needs_person": True}}]}
        s = self.sched(fake)
        b, a = [j["id"] for j in milestones(s, d, tidy)]
        self.assertEqual([], milestones(s, d, tidy))
        self.play(fake, s, lambda: "release" in (fake.all[b].get("note") or ""))
        self.assertEqual("done", fake.all[a]["status"])

    def test_milestones_that_are_routines(self):
        d = {"milestones": [{"id": "look", "routine": "wild_fibre", "times": 2, "each": {"heading": ["east", "west"]}, "args": {"string": 2}, "unless": "part builder"},
                            {"id": "make", "routine": "flint_tools", "after": ["look"], "needs": {"minecraft:flint": 4}, "once": {"part builder": {"minecraft:string": 2, "minecraft:flint": 1}}},
                            {"id": "take", "routine": "ensure", "times": 2, "after": ["make"], "without": "TConstruct:pickaxe"}]}
        jobs = milestones(self.sched(Fake(2)), d, tidy)
        self.assertEqual(["look 1", "look 2", "make", "take 1", "take 2"], [data(j)["milestone"] for j in jobs])
        self.assertEqual([{"string": 2, "heading": h, "store": BASE} for h in ("east", "west")], [j["args"] for j in jobs[:2]])
        self.assertEqual((["look 1", "look 2"], {"minecraft:flint": 5, "minecraft:string": 2}, [{"name": "part builder"}]), tuple(data(jobs[2])[k] for k in ("after", "needs", "machine_new")))
        # Where the table stands nothing is asked for it, and nobody goes looking.
        jobs = milestones(self.sched(Fake(2), self.world(machines={"part builder": {"at": [[1, 64, 1]]}})), d, tidy)
        self.assertEqual(["make", "take 1", "take 2"], [data(j)["milestone"] for j in jobs])
        self.assertEqual(([], {"minecraft:flint": 4}), tuple(data(jobs[0])[k] for k in ("after", "needs")))

    def test_who_has_a_pickaxe_is_not_given_one(self):
        fake = Fake(2)      # (All of the pretended have one.)
        fake.do_job(goal="Each takes one", routine="hold", args={}, data={"without": "TConstruct:pickaxe"})
        s = self.sched(fake)
        s.tick()
        self.assertEqual({}, fake.runs)

    def test_the_start_of_the_route(self):
        """From nothing and from the first session's full chest, to a flint pickaxe each and four that break copper."""
        from pretend_first import FIRST, STANDS, play
        for chest, stands, most in ((FIRST, STANDS, 60), (None, (), 100)):
            when, fake = play(16, chest, stands)
            self.assertEqual(27, len(when), [(j["goal"], j["status"], j.get("note")) for j in fake.all.values() if j["status"] != "done"][:20])
            self.assertLess(when["flint_picks"], most / 2)
            self.assertLess(max(when.values()), most)
            self.assertFalse([l for l in fake.log if l[2] == "FAILED" and not l[3].startswith("full")])

    def test_a_used_form_or_treetap_is_one(self):
        """Thirty-nine brick forms lay in the chests, each used a few times, and for the next bricks one more was made."""
        form, tap = "dreamcraft:WoodenBrickForm@%d", "IC2:itemTreetap@%d"
        route = {"items": {"brick": {"id": "gt:raw_brick@0"}, "form": {"id": form % 0}, "tap": {"id": tap % 0}, "clay": {"id": "gt:clay@0"}, "resin": {"id": "IC2:itemHarz@0"}},
                 "recipes": [{"out": {"brick": 1}, "in": {"clay": 1}, "tools": ["form"], "at": "hand"}, {"out": {"form": 1}, "in": {"minecraft:stick@0": 1}, "at": "hand"},
                             {"out": {"tap": 1}, "in": {"minecraft:stick@0": 1}, "at": "hand"}],
                 "gather": [{"item": "resin", "what": "IC2:blockRubWood", "tool": "tap", "seconds": 20}]}

        def jobs(has, needs):
            fake = Fake(1, {"minecraft:stick@0": 9, "gt:clay@0": 64, **has})
            self.goal(fake, needs)
            path = os.path.join(self.tmp.name, "route.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(route, f)
            self.sched(fake, self.world(routes=[path])).tick()
            return [(j["routine"], j["args"]) for j in fake.all.values() if j.get("routine") in ("craft", "gather")]
        # The most worn that lasts for all of it is taken, one all but through is none, and with none to be had one is made.
        for has, one in ({4: 1, 200: 1}, 200), ({0: 1, 9: 3}, 9), ({295: 1, 60: 1}, 60), ({295: 2}, None), ({}, None):
            made = jobs({form % n: k for n, k in has.items()}, {"gt:raw_brick@0": 8})
            what = {a["what"]: a for _, a in made}
            if one is None:
                self.assertEqual([form % 0], list(what), (has, made))
            else:
                self.assertEqual({"gt:raw_brick@0"}, set(what), (has, made))
                self.assertEqual({"gt:clay@0": 8, form % one: 1}, what["gt:raw_brick@0"]["parts"], has)
        for has, one in ({1: 1, 5: 1, 13: 1}, 5), ({12: 1}, 12), ({15: 3}, None):
            made = jobs({tap % n: k for n, k in has.items()}, {"IC2:itemHarz@0": 15})
            if one is None:
                self.assertEqual([("craft", tap % 0)], [(r, a["what"]) for r, a in made], has)
            else:
                self.assertEqual([("gather", ["IC2:itemTreetap"], {"IC2:itemTreetap": tap % one})], [(r, a.get("tools"), a.get("fresh")) for r, a in made], (has, made))
        # The next is not sent for the one that another is on his way to.
        fake = Fake(2, {"gt:clay@0": 64, form % 9: 3, form % 200: 1})
        path = os.path.join(self.tmp.name, "route.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({**route, "recipes": [*route["recipes"], {"out": {"gt:tile@0": 1}, "in": {"clay": 1}, "tools": ["form"], "at": "hand"}]}, f)
        s = self.sched(fake, self.world(routes=[path]))
        for thing in "gt:raw_brick@0", "gt:tile@0":
            self.goal(fake, {thing: 8})
            s.tick()
        self.assertEqual([form % 200, form % 9], [k for j in fake.all.values() if j.get("routine") == "craft" for k in j["args"]["parts"] if "Form" in k])
        # Is it gone or used by another when he comes for it, he is told anew by what lies there then.
        fake = Fake(1, {"gt:clay@0": 64, form % 200: 1})
        self.goal(fake, {"gt:raw_brick@0": 8})
        s = self.sched(fake, self.world(routes=[path]))
        s.tick()
        job = next(j for j in fake.all.values() if j.get("routine") == "craft")
        fake.runs.clear()
        fake.chest.clear()
        fake.chest.update({"gt:clay@0": 64, form % 207: 1})
        fake.do_job(id=job["id"], status="blocked", note="missing: others have taken what it was to be made of: missing 1 " + form % 200)
        s.tick()
        s.tick()
        self.assertEqual([[form % 207]], [[k for k in j["args"]["parts"] if "Form" in k] for j in fake.all.values() if j.get("routine") == "craft"])
        # Nor does a goal of so many of them want new ones, and used ones are not told as another thing.
        self.assertEqual([], jobs({form % 3: 1, form % 7: 1}, {form % 0: 2}))

    def test_a_mould_goes_into_the_machine(self):
        """Glass dust was put into the alloy smelter without its mould, and lay there."""
        mould, dust = "gregtech:gt.metaitem.01@32308", "gregtech:gt.metaitem.01@2890"
        fake = Fake(2, {mould: 1, dust: 9})
        path = os.path.join(self.tmp.name, "route.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"recipes": [{"out": {"minecraft:glass@0": 1}, "in": {dust: 1}, "tools": [mould], "at": "primitiveblastfurnace", "ticks": 400}]}, f)
        self.goal(fake, {"minecraft:glass@0": 6})
        self.sched(fake, self.world(routes=[path])).tick()
        self.assertEqual([([mould], False)], [(j["args"].get("tools"), j["args"]["leave"]) for j in fake.all.values() if j.get("routine") == "machine"])
        # While it lies in the machine it is in no chest and no hand. No other is made for that.
        for lies, made in (True, 0), (False, 1):
            fake = Fake(2, {dust: 9, "gt:steel@0": 9, **({} if lies else {"gt:none@0": 1})})
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"recipes": [{"out": {"minecraft:glass@0": 1}, "in": {dust: 1}, "tools": [mould], "at": "primitiveblastfurnace", "ticks": 400},
                                       {"out": {mould: 1}, "in": {"gt:steel@0": 4}, "at": "hand"}]}, f)
            self.goal(fake, {"minecraft:glass@0": 6})
            s = self.sched(fake, self.world(routes=[path]))
            if lies:
                fake.chest[mould] = 1
                s.tick()
                del fake.chest[mould]
                self.assertEqual(["taken"], [j["status"] for j in fake.all.values() if j.get("routine") == "machine"])
            self.goal(fake, {"minecraft:glass@0": 12})
            s.tick()
            s.tick()
            self.assertEqual(made, sum(j.get("routine") == "craft" and j["args"]["what"] == mould for j in fake.all.values()), lies)

    def test_a_held_mould_is_lent(self):
        """A mould was held, a glass tube was ordered, and for it a second mould was begun."""
        mould, dust, tube, steel = "gregtech:gt.metaitem.01@32307", "gregtech:gt.metaitem.01@2890", "gregtech:gt.metaitem.03@32012", "gt:steel@0"
        path = os.path.join(self.tmp.name, "route.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"recipes": [{"out": {tube: 1}, "in": {dust: 1}, "tools": [mould], "at": "primitiveblastfurnace", "ticks": 400},
                                   {"out": {mould: 1}, "in": {steel: 4}, "at": "hand"}]}, f)
        jobs = lambda fake, routine: [j for j in fake.all.values() if j.get("routine") == routine]
        for hold, tubes in (6, 2), (2, 6):          # (whichever is the more urgent)
            fake = Fake(3, {mould: 1, dust: 9, steel: 9})
            self.goal(fake, {mould: 1}, urgency=hold, keep=True)
            self.goal(fake, {tube: 2}, urgency=tubes)
            s = self.sched(fake, self.world(routes=[path]))
            s.tick()
            self.assertEqual([("taken", [mould])], [(j["status"], j["args"].get("tools")) for j in jobs(fake, "machine")])
            for where in "chest", "hand", "machine":
                if where == "hand":
                    fake.chest[mould] -= 1
                    fake.chest[dust] -= 2
                    who = jobs(fake, "machine")[0]["who"]
                    fake.carried[who] = {mould: 1, dust: 2}
                if where == "machine":
                    fake.carried[who] = {}
                s.tick()
                s.tick()
                self.assertEqual((1, 0), (len(jobs(fake, "machine")), len(jobs(fake, "craft"))), (hold, where))
        # With none there one is made, not two.
        fake = Fake(3, {dust: 9, steel: 9})
        self.goal(fake, {mould: 1}, urgency=6, keep=True)
        self.goal(fake, {tube: 2}, urgency=2)
        self.sched(fake, self.world(routes=[path])).tick()
        self.assertEqual([1], [j["args"]["count"] for j in jobs(fake, "craft")])
        # What is worn or used up is not lent: somebody holds it to have it.
        fake = Fake(3, {mould: 1, dust: 2, steel: 9})
        self.goal(fake, {dust: 2}, urgency=6, keep=True)
        self.goal(fake, {tube: 2}, urgency=2)
        self.sched(fake, self.world(routes=[path])).tick()
        self.assertEqual([], jobs(fake, "machine"))

    def test_the_mould_of_a_job_of_ones_own_comes_back(self):
        """In a machine job that a planner had put up the mould was in no chest and no hand, and the hold on it had another made."""
        mould, dust, steel = "gregtech:gt.metaitem.01@32307", "gregtech:gt.metaitem.01@2890", "gt:steel@0"
        path = os.path.join(self.tmp.name, "route.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"recipes": [{"out": {mould: 1}, "in": {steel: 4}, "at": "hand"}]}, f)
        for needs in {dust: 2}, {dust: 2, mould: 1}:
            fake = Fake(3, {mould: 1, dust: 9, steel: 9})
            self.goal(fake, {mould: 1}, urgency=6, keep=True)
            own = fake("job", goal="the 22nd glass tube", routine="machine", team="production", data={"needs": needs, "urgency": 7},
                           args={"machine": "alloysmelter", "at": [9, 64, 9], "put": [{"what": dust, "count": 2}], "tools": [mould]})["job"]["id"]
            s = self.sched(fake, self.world(routes=[path]))
            s.tick()
            self.assertEqual("taken", fake.all[own]["status"])
            who = fake.all[own]["who"]
            for carried in {}, {mould: 1, dust: 2}, {}:
                if carried:
                    fake.chest[mould], fake.chest[dust] = 0, 7
                fake.carried[who] = carried
                s.tick()
                s.tick()
                self.assertEqual([], [j["goal"] for j in fake.all.values() if j.get("routine") == "craft"], (needs, carried))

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

    def test_one_who_stands_still_does_not_stop_the_others(self):
        fake = Fake(8)
        fake.breaks = {"gather": ["still: nothing moved for 90 s"]}
        id = self.goal(fake, {"minecraft:log@0": 200})
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done", hours=1)

    def test_a_way_is_not_blocked_if_another_has_gone_it_since(self):
        for since, blocked in ((60, False), (-60, True)):
            fake = Fake(4)
            s = self.sched(fake)
            self.goal(fake, {"minecraft:log@0": 64})
            s.tick()
            step = next(data(j)["step"] for j in fake.all.values() if j.get("routine") == "gather")
            for body in list(fake.runs):
                fake.stop(body, "")
            for j in fake.all.values():
                if "step" in data(j):
                    fake.do_job(id=j["id"], status="dropped")
            fake.do_job(goal="stuck", routine="gather", args={"what": "minecraft:log@0"}, status="blocked", note="died: fell", data={"step": step, "tries": 2})
            fake.do_job(goal="done", routine="gather", args={"what": "minecraft:log@0"}, status="done", data={"step": step})
            fake.all["j%d" % fake.last]["updated"] += 1000 * since
            self.assertEqual(blocked, bool(s.think(s.look()).missing))

    def test_what_may_fail_is_not_waited_for(self):
        fake = Fake(4)
        fake.breaks = {"rounds": ["died: fell"] * 3}
        a = fake.do_job(goal="Look", routine="rounds", args={}, data={"may_fail": True})["job"]["id"]
        b = fake.do_job(goal="Go on", routine="rounds", args={}, data={"after": [a]})["job"]["id"]
        self.play(fake, self.sched(fake), lambda: fake.all[b]["status"] == "done", hours=1)
        self.assertIn("gone on without it", fake.all[a]["note"])

    def test_only_blocks_are_scouted_for(self):
        fake = Fake(4)
        fake.breaks = {"rounds": ["unseen: no water has been seen"]}
        id = fake.do_job(goal="Tools", routine="rounds", args={"what": "pickaxe"}, data={})["job"]["id"]
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done", hours=1)
        self.assertFalse([j for j in fake.all.values() if j.get("routine") == "scout"])

    def test_a_furnace_that_is_named_hides_no_others(self):
        fake = Fake(4)
        fake.furnaces = [[5, 64, i] for i in range(8)]
        for told, n in (({"at": [[5, 64, 0], [60, 64, 0]]}, 9), ({"at": [[5, 64, 0]], "count": 1}, 1)):
            self.assertEqual(n, self.sched(fake, self.world(machines={"furnace": told})).look().machines["furnace"])

    def test_lost_pickaxes_are_levelled_again(self):
        class Lost(Fake):
            def do_agents(self):
                a = super().do_agents()
                for b in a["agents"]:
                    b["inventory"] = [i for i in b["inventory"] if "pickaxe" not in i["id"]]
                return a
        fake = Lost(4, {"minecraft:flint@0": 64, "minecraft:planks@0": 64, "minecraft:stick@0": 64})
        s = self.sched(fake, self.world(reached=["level_1 1"]))
        fake.at_flint_tools = lambda body, run, a: (fake.chest.update({"TConstruct:pickaxe@0": a["count"]}), fake.end(body))
        fake.at_level_pick = lambda body, run, a: fake.end(body)
        s.tick()
        self.assertFalse([j for j in fake.all.values() if j.get("routine") in ("flint_tools", "level_pick")])
        fake.now += 301
        s.tick()
        self.assertEqual(["flint_tools", "level_pick", "level_pick"], [j["routine"] for j in fake.all.values() if data(j).get("urgency") == 1])
        self.play(fake, s, lambda: sum(j.get("routine") == "level_pick" and j["status"] == "done" for j in fake.all.values()) >= 2, hours=1)

    def test_a_board_all_but_full(self):
        fake = Fake(16)
        s = self.sched(fake)
        hold = self.goal(fake, {"gt:orphan@0": 1})
        for i in range(195):
            fake.do_job(goal="wait %d" % i, routine="rounds", args={}, data={"after": [hold]})
        id = self.goal(fake, {"minecraft:log@0": 200, "minecraft:iron_ore@0": 100, "minecraft:iron_ingot@0": 20})
        self.play(fake, s, lambda: fake.all[id]["status"] == "done", hours=2)

    def test_a_file_that_somebody_has_open(self):
        """Windows refuses to replace it."""
        real, refused = os.replace, []

        def replace(a, b):
            if len(refused) < 3:
                refused.append(b)
                raise PermissionError(13, "Access is denied", b)
            return real(a, b)
        world = self.world()
        with unittest.mock.patch("os.replace", replace):
            world.change(lambda c: c.update(extras=2))
        self.assertEqual((3, 2), (len(refused), world.config()["extras"]))

    def test_a_round_that_breaks_off_is_not_the_last(self):
        s, rounds = self.sched(Fake(2)), []

        def tick():
            rounds.append(1)
            if len(rounds) > 1:
                raise KeyboardInterrupt
            raise ValueError("odd")
        s.tick = tick
        with unittest.mock.patch("time.sleep"), unittest.mock.patch("traceback.print_exc"), self.assertRaises(KeyboardInterrupt):
            s.run()
        self.assertEqual(2, len(rounds))
        self.assertLess(s.world.silent(), 60)

    def test_unseen_is_scouted_for(self):
        fake, world = Fake(4), self.world()
        fake.unseen, fake.where = {"minecraft:iron_ore"}, {"minecraft:iron_ore": "southeast"}
        id = self.goal(fake, {"minecraft:iron_ingot@0": 4})
        self.play(fake, self.sched(fake, world), lambda: fake.all[id]["status"] == "done")
        gone = [l[3] for l in fake.log if l[2] == "scout"]
        self.assertEqual(len(gone), len(set(gone)))
        self.assertLessEqual(len(gone), 7)
        self.assertIn("southeast 256", world.searched("minecraft:iron_ore"))

    def test_a_scout_for_several_things(self):
        """One that a team sent for two things at once: the way is noted for both, however he fared, and nobody is held up."""
        for status, note in ("done", ""), ("blocked", "unseen: no b, c found within 512 blocks"):
            fake, world = Fake(2), self.world()
            id = fake("job", goal="look", team="scouting", routine="scout", args={"what": ["mod:b", "mod:c"], "heading": "north"})["job"]["id"]
            fake("job", id=id, status=status, note=note)
            goal = self.goal(fake, {"minecraft:cobblestone@0": 4})
            self.play(fake, self.sched(fake, world), lambda: fake.all[goal]["status"] == "done")
            self.assertEqual([["north 512"]] * 2, [world.searched(k) for k in ("mod:b", "mod:c")])
            self.assertEqual("done" if status == "done" else "dropped", fake.all[id]["status"])

    def test_one_odd_job_does_not_stop_the_others(self):
        """What the scheduler can make nothing of is blocked with the error, said once, and all the rest goes on."""
        fake, said = Fake(4), []
        odd = [fake("job", goal="odd", team="director", **q)["job"]["id"] for q in (
            {"data": {"needs": ["minecraft:cobblestone@0"]}}, {"data": {"needs": {"minecraft:cobblestone@0": "four"}}},
            {"routine": "scout", "args": {"what": "mod:b", "heading": "north", "far": "a long way"}, "status": "done"},
            {"data": {"every": "day"}, "status": "done"})]
        goal, s = self.goal(fake, {"minecraft:cobblestone@0": 4}), self.sched(fake)
        s.log = said.append
        with contextlib.redirect_stderr(io.StringIO()):
            self.play(fake, s, lambda: fake.all[goal]["status"] == "done")
            for _ in range(5):
                fake.now += 5
                s.tick()
        for id in odd:
            self.assertEqual("blocked", fake.all[id]["status"], fake.all[id])
            self.assertTrue(fake.all[id]["note"].startswith("bug: "), fake.all[id])
            self.assertEqual(1, sum(id + " is left out" in l for l in said), said)

    CLAY = [*GATHER, {"item": "minecraft:clay_ball@0", "what": "minecraft:clay", "seconds": 10, "batch": 16}]

    def crowds(self, fake, s, rounds=60):
        """How many are at each block, round by round."""
        for _ in range(rounds):
            fake.now += 5
            fake.work()
            s.tick()
            yield Counter(j["args"]["what"] for j in fake.all.values() if j["status"] == "taken" and j.get("routine") == "gather")

    def test_no_block_takes_all_hands(self):
        """The logs for the last goal come before all by their rank; the clay for the next one gets its hands all the same."""
        fake = Fake(16)
        s = self.sched(fake, self.world(levels={}, gather=self.CLAY))
        now = self.goal(fake, {"minecraft:clay_ball@0": 400})
        self.goal(fake, {"ore:logWood": 4000}, after=[now], urgency=5)
        seen = list(self.crowds(fake, s, 24))[2:]
        self.assertTrue(all(c["minecraft:clay"] >= 7 for c in seen), seen)
        # (And what the clay leaves over goes to the logs: nobody stands about.)
        self.assertTrue(all(sum(c.values()) >= 12 for c in seen), seen)

    def test_one_block_alone_takes_all(self):
        fake = Fake(16)
        s = self.sched(fake, self.world(levels={}))
        self.goal(fake, {"ore:logWood": 4000})
        self.assertEqual(14, max(sum(c.values()) for c in self.crowds(fake, s)))

    def test_a_lone_block_far_off_is_no_find(self):
        """One block of it, or a place beyond the hills, does not bring it back into the plan: the scouts go on, and find a better one."""
        for poor in ([300, 40, 300], 1), ([850, 40, 60], 99):
            self.setUp()        # (a world of its own)
            fake, world = Fake(4), self.world()
            what = "minecraft:iron_ore"
            fake.unseen, fake.where = {what}, {what: "north"}
            fake.finds = {what: poor}
            goal, s = self.goal(fake, {"minecraft:iron_ingot@0": 32}), self.sched(fake, world)
            self.play(fake, s, lambda: world.config()["poor"].get(what), hours=1)
            self.assertEqual({"at": poor[0], "many": poor[1]}, world.config()["poor"][what])
            self.assertEqual({}, world.config()["found"])
            self.assertEqual({"blocked"}, {j["status"] for j in fake.all.values() if j.get("routine") == "gather" and j["args"]["what"] == what})
            fake.unseen, fake.where, fake.finds = {what}, {what: "southeast"}, {what: ([200, 40, 200], 8)}
            self.play(fake, s, lambda: fake.all[goal]["status"] == "done", hours=2)
            self.assertEqual([200, 40, 200], world.config()["found"][what])

    def test_a_poor_find_is_taken_for_want_of_a_better(self):
        """With nowhere left to look, and no other way to what the goal needs."""
        fake, world = Fake(4), self.world()
        what = "minecraft:iron_ore"
        fake.unseen, fake.where, fake.finds = {what}, {what: "north"}, {what: ([850, 40, 60], 2)}
        goal = self.goal(fake, {"minecraft:iron_ingot@0": 32})
        self.play(fake, self.sched(fake, world), lambda: fake.all[goal]["status"] == "done", hours=3)
        self.assertEqual(16, sum(l[2] == "scout" for l in fake.log))
        self.assertEqual([850, 40, 60], world.config()["found"][what])
        # (Dug out, it is not taken again and again.)
        fake.unseen, tried = {what}, sum(l[2] == "gather" and "Iron Ore" in l[3] for l in fake.log)
        fake.chest["minecraft:iron_ingot@0"] = 0
        self.goal(fake, {"minecraft:iron_ingot@0": 1})
        s = self.sched(fake, world)
        for _ in range(100):
            fake.now += 5
            fake.at_gather = lambda body, run, a: fake.end(body, "unseen: none left")
            fake.work()
            s.tick()
        self.assertLessEqual(sum(l[2] == "gather" and "Iron Ore" in l[3] for l in fake.log) - tried, 2)

    def test_one_plant_is_a_find(self):
        """Gardens stand singly: the first one seen is gone to, and nobody looks for eight in one place."""
        what = "~Garden"
        fake, world = Fake(4), self.world(gather=[*GATHER, {"item": "gt:herb@0", "what": what, "seconds": 10, "batch": 16}])
        fake.unseen, fake.where, fake.finds = {what}, {what: "north"}, {what: ([99, 73, 497], 1)}
        goal = self.goal(fake, {"gt:herb@0": 16})
        self.play(fake, self.sched(fake, world), lambda: fake.all[goal]["status"] == "done", hours=1)
        self.assertEqual([99, 73, 497], world.config()["found"][what])
        self.assertEqual({}, world.config()["poor"])
        self.assertEqual({1}, {j["args"]["least"] for j in fake.all.values() if j.get("routine") == "scout"})

    def test_a_find_kept_as_too_little_is_taken_once_it_is_enough(self):
        """A garden passed over before one of them counted: gone to at once, with nobody sent to look."""
        what = "~Garden"
        fake, world = Fake(4), self.world(gather=[*GATHER, {"item": "gt:herb@0", "what": what, "seconds": 10, "batch": 16}], poor={what: {"at": [99, 73, 497], "many": 1}})
        fake.unseen, fake.where, fake.finds = {what}, {what: "nowhere"}, {}
        goal = self.goal(fake, {"gt:herb@0": 16})
        s = self.sched(fake, world)
        for _ in range(12):
            fake.now += 5
            fake.work()
            s.tick()
            near = [j["args"]["near"] for j in fake.all.values() if j.get("routine") == "gather" and j["args"]["what"] == what and j["args"].get("near")]
            if near:
                break
        self.assertEqual({(99, 73, 497)}, {tuple(p) for p in near})
        self.assertFalse([j for j in fake.all.values() if j.get("routine") == "scout"])

    def test_a_few_are_enough_for_a_small_need(self):
        fake, world = Fake(4), self.world()
        what = "minecraft:iron_ore"
        fake.unseen, fake.where, fake.finds = {what}, {what: "north"}, {what: ([300, 40, 300], 2)}
        goal = self.goal(fake, {"minecraft:iron_ingot@0": 2})
        self.play(fake, self.sched(fake, world), lambda: fake.all[goal]["status"] == "done", hours=1)
        self.assertLess(sum(l[2] == "scout" for l in fake.log), 4)

    def test_who_fells_trees_keeps_blocks_to_climb_with(self):
        """Eight are left with everybody while logs are wanted, four else."""
        for needs, left in ({"ore:logWood": 64, "minecraft:cobblestone@0": 64}, 8), ({"minecraft:cobblestone@0": 64}, 4):
            for n in left, left + 1:
                fake = Fake(2)
                fake.carried["Body00"]["minecraft:cobblestone@0"] = n
                s = self.sched(fake, self.world(levels={}))
                self.goal(fake, needs)
                fake("job", goal="a wall", team="building", routine="rounds", data={"needs": {"minecraft:cobblestone@0": 640}})
                s.tick()
                self.assertEqual(n > left, any((data(j).get("step") or "").startswith("stow") for j in fake.all.values()), (needs, n))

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

    PICK = {"item": "minecraft:cobblestone@0", "what": "minecraft:stone", "seconds": 3, "batch": 64, "tools": ["gt:pick@0"]}

    def test_goals_go_before_stock(self):
        """With idle hands laying in stock a goal takes no longer than without, and none of its planks wait for theirs."""
        took = {}
        for name, levels in ("alone", {}), ("with stock", {"ore:logWood": 200, "minecraft:cobblestone@0": 200, "minecraft:stick@0": 64}):
            fake = Fake(4)
            with tempfile.TemporaryDirectory() as tmp:
                world = World(tmp)
                world.change(lambda c: c.update(base=BASE, levels=levels, gather=GATHER))
                s = self.sched(fake, world)
                self.play(fake, s, lambda: levels == {} or len(fake.runs) == 4)
                id = self.goal(fake, {"minecraft:chest@0": 2})
                begun = fake.now
                self.play(fake, s, lambda: fake.all[id]["status"] == "done")
                took[name] = fake.now - begun
        self.assertLessEqual(took["with stock"], took["alone"] + 30)       # (a round or two till one is called off, and what he carried is put away)
        self.assertTrue(any(l[2] == "STOPPED" for l in fake.log))

    def test_the_first_does_not_wait_for_enough_for_all(self):
        fake = Fake(6, {"minecraft:log@0": 4})
        self.goal(fake, {"minecraft:chest@0": 9}, urgency=-1)
        id = self.goal(fake, {"minecraft:planks@0": 8}, urgency=1)
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done", hours=0.02)

    def test_stock_that_cannot_be_ended_is_not_begun(self):
        """Bowls, but nothing to fill them with."""
        fake, world = Fake(4), self.world(levels={"gt:soup@0": 8, "ore:logWood": 8})
        CRAFTS.append(("gt:soup@0", 1, {"minecraft:stick@0": 2, "gt:unknown@0": 1}, 0))
        NAMES["gt:soup@0"] = "Soup"
        self.addCleanup(CRAFTS.pop)
        self.addCleanup(NAMES.pop, "gt:soup@0")
        self.play(fake, self.sched(fake, world), lambda: sum(n for i, n in fake.chest.items() if "log" in i) >= 8)
        for _ in range(60):
            fake.now += 5
            fake.work()
        self.assertEqual({"gather"}, {l[2] for l in fake.log})

    def test_the_mines_want_a_pickaxe(self):
        with open(os.path.join(ROOT, "scheduler", "gather.json"), encoding="utf-8") as f:
            for g in json.load(f):
                if g.get("what") in ("minecraft:stone", "minecraft:coal_ore"):
                    self.assertIn("minecraft:wooden_pickaxe", g["tools"][0])

    def test_the_nearest_goes(self):
        fake = Fake(3, {"minecraft:log@0": 4})
        fake.pos = {"Body00": [400, 64, 0], "Body01": [3, 64, 0], "Body02": [-200, 64, 0]}
        id = self.goal(fake, {"minecraft:planks@0": 8})
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")
        self.assertEqual(["Body01"], [l[1] for l in fake.log if l[2] == "craft"])

    def test_who_is_far_off_is_not_called_while_one_near_is_soon_free(self):
        fake = Fake(2, {"minecraft:log@0": 40})
        fake.pos = {"Body00": [900, 64, 0], "Body01": [3, 64, 0]}
        ids = [self.goal(fake, {"minecraft:planks@0": 32}), self.goal(fake, {"minecraft:stick@0": 8})]
        self.play(fake, self.sched(fake), lambda: all(fake.all[i]["status"] == "done" for i in ids))
        self.assertEqual({"Body01"}, {l[1] for l in fake.log if l[2] == "craft"})

    def test_a_craft_waits_for_one_near_who_is_free_before_the_far_one_could_come(self):
        # (Seen in the game: 23 and 47 s for a craft of 2, by one who walked home for it.)
        for busy, far, goes in (8, 60, ["Body01"]), (8, 12, ["Body00"]), (60, 60, ["Body00"]):
            fake = Fake(2, {"minecraft:log@0": 4})
            fake.pos = {"Body00": [far, 64, 0], "Body01": [3, 64, 0]}
            s = self.sched(fake)
            at = s.post(goal="at the table", routine="craft", args={}, data={"secs": busy})
            fake.do_job(id=at["id"], status="taken", who="Body01")
            fake.runs["Body01"] = {"job": at["id"], "until": fake.now + busy, "phase": 9}
            fake.at_craft, craft = lambda b, run, a: fake.end(b) if run["phase"] == 9 else craft(b, run, a), fake.at_craft
            id = self.goal(fake, {"minecraft:planks@0": 8})
            self.play(fake, s, lambda: fake.all[id]["status"] == "done")
            self.assertEqual(goes, [l[1] for l in fake.log if l[2] == "craft"])

    def test_the_trees_are_tidied_when_nobody_has_work(self):
        fake, world = Fake(3), self.world()
        s = self.sched(fake, world)
        for _ in range(300):
            fake.now += 5
            fake.work(), s.tick()
        self.assertFalse([l for l in fake.log if l[2] == "tidy"])       # (The runner knows no such routine.)
        fake.at_tidy = lambda body, run, a: fake.end(body)
        for _ in range(300):
            fake.now += 5
            fake.work(), s.tick()
        self.assertEqual(2, len([l for l in fake.log if l[2] == "tidy"]))
        id = self.goal(fake, {"minecraft:planks@0": 8})
        self.play(fake, s, lambda: fake.all[id]["status"] == "done")

    def test_more_hands_get_more_tools(self):
        CRAFTS.append(("gt:pick@0", 1, {"ore:plankWood": 3, "minecraft:stick@0": 2}, 0))
        NAMES["gt:pick@0"] = "Pick"
        self.addCleanup(CRAFTS.pop)
        self.addCleanup(NAMES.pop, "gt:pick@0")
        most = []
        for bodies in 1, 6, 16:
            fake = Fake(bodies)
            with tempfile.TemporaryDirectory() as tmp:
                world = World(tmp)
                world.change(lambda c: c.update(base=BASE, levels={}, gather=[self.PICK]))
                id = self.goal(fake, {"minecraft:cobblestone@0": 100})
                at = [0]
                self.play(fake, self.sched(fake, world), lambda: fake.all[id]["status"] == "done",
                          each=lambda: at.append(sum(fake.all[r["job"]]["goal"].lower().count("cobblestone") for r in fake.runs.values())))
                most.append((max(at), sum(l[3].endswith("Pick") and l[2] == "craft" for l in fake.log)))
        self.assertEqual((1, 1), most[0])
        self.assertGreaterEqual(most[1][0], 3)
        self.assertGreater(most[2][0], most[1][0])

    def test_the_crafting_table_is_counted(self):
        """Four planks for it, once; and not where one stands."""
        CRAFTS.append(("minecraft:crafting_table@0", 1, {"ore:plankWood": 4}, 0))
        NAMES["minecraft:crafting_table@0"] = "Crafting Table"
        self.addCleanup(CRAFTS.pop)
        self.addCleanup(NAMES.pop, "minecraft:crafting_table@0")
        for stands in False, True:
            fake = Fake(4)
            fake.table = stands
            id = self.goal(fake, {"minecraft:chest@0": 1})
            with tempfile.TemporaryDirectory() as tmp:
                world = World(tmp)
                world.change(lambda c: c.update(base=BASE, levels={}, gather=GATHER))
                self.play(fake, self.sched(fake, world), lambda: fake.all[id]["status"] == "done")
            self.assertEqual(0 if stands else 1, fake.chest["minecraft:crafting_table@0"])
            self.assertEqual(8 if stands else 12, 2 * sum(int(l[3].split()[1]) for l in fake.log if l[2] == "gather"))

    # ---- many agents and five teams

    def test_a_later_goal_is_begun_early(self):
        """What waits for another goal is made meanwhile, but is not handed over before."""
        fake = Fake(8)
        first = self.goal(fake, {"gt:steel@0": 2})
        later = self.goal(fake, {"minecraft:chest@0": 4}, after=[first], keep=True)
        s, had = self.sched(fake), []

        def each():
            if fake.all[first]["status"] != "done":
                had.append(fake.chest["minecraft:chest@0"])
                self.assertNotIn("release", fake.all[later].get("note") or "")
        self.play(fake, s, lambda: "release" in (fake.all[later].get("note") or ""), each=each)
        self.assertEqual(4, had[-1])

    def test_what_a_goal_gives_is_waited_for(self):
        """Steel is planned before the furnace for it stands; nothing is loaded into it, and nobody calls it missing."""
        fake, world = Fake(6), self.world(machines={})
        a = self.goal(fake, {"minecraft:chest@0": 1}, gives={"primitiveblastfurnace": 1}, keep=True)
        b = self.goal(fake, {"gt:steel@0": 1}, after=[a])
        s = self.sched(fake, world)
        self.play(fake, s, lambda: "release" in (fake.all[a].get("note") or ""), each=lambda: self.assertNotEqual("blocked", fake.all[b]["status"]))
        self.assertFalse(any(l[2] == "machine" for l in fake.log))
        fake("job", id=a, status="done", data={**data(fake.all[a]), "machine_new": [{"name": "primitiveblastfurnace", "at": [9, 64, 0]}]})
        self.play(fake, s, lambda: fake.all[b]["status"] == "done")
        self.assertEqual([[9, 64, 0]], world.config()["machines"]["primitiveblastfurnace"]["at"])

    def test_a_tool_level_opens_what_wants_it(self):
        fake, world = Fake(3), self.world(gather=[{**GATHER[0], "tool_level": 3}])
        id = self.goal(fake, {"minecraft:iron_ore@0": 2})
        s = self.sched(fake, world)
        self.play(fake, s, lambda: fake.all[id]["status"] == "blocked")
        self.assertIn("pick level 3", fake.all[id]["note"])
        agents = fake.do_agents

        def with_pick():
            a = agents()
            a["agents"][1]["inventory"].append({"id": "TConstruct:pickaxe", "meta": 0, "count": 1, "slot": 9, "label": "Pickaxe", "tool": {"HarvestLevel": 3}})
            return a
        fake.do_agents = with_pick
        self.play(fake, s, lambda: fake.all[id]["status"] == "done")
        self.assertEqual({"Body01"}, {l[1] for l in fake.log if l[2] == "gather"})

    def test_one_more_machine_is_asked_for(self):
        fake, world = Fake(16), self.world(kits={"primitiveblastfurnace": {"needs": {"minecraft:chest@0": 2}}})
        self.goal(fake, {"gt:steel@0": 24})
        s = self.sched(fake, world)
        for _ in range(120):
            fake.now += 5
            fake.work()
            s.tick()
        more = [j for j in fake.all.values() if data(j).get("extra")]
        self.assertTrue(1 <= len(more) <= 4)
        self.assertEqual({"building"}, {j["team"] for j in more})
        # And not for what one furnace is through with before another would stand.
        fake, s.weighed = Fake(16), 0
        s.mod = s.runner = fake
        s.clock = fake.clock
        self.goal(fake, {"gt:steel@0": 1})
        for _ in range(20):
            fake.now += 5
            fake.work()
            s.tick()
        self.assertFalse([j for j in fake.all.values() if data(j).get("extra")])

    def test_what_can_be_begun_is_read_and_begun_first(self):
        """The far goals of a route have the book still read for them, slowly: what comes before them is under way."""
        class Slow(Fake):
            asks, gate = [], threading.Event()

            def __call__(self, order, **q):
                if order == "recipes":
                    self.asks.append(q["what"])
                    if q["what"] == "gt:hull@0":
                        self.gate.wait(20)
                return super().__call__(order, **q)
        fake = Slow(8)
        a = self.goal(fake, {"minecraft:chest@0": 2})
        b = self.goal(fake, {"minecraft:stick@0": 4}, after=[a])
        c = self.goal(fake, {"gt:hull@0": 1}, after=[b])
        s = self.sched(fake)
        s.patience = 0.2
        self.play(fake, s, lambda: fake.all[b]["status"] == "done", hours=1)
        self.assertEqual("done", fake.all[a]["status"])
        self.assertIsNotNone(s.deep)
        self.assertNotIn("gt:steel@0", fake.asks)
        fake.gate.set()
        self.play(fake, s, lambda: (time.sleep(0.01), fake.all[c]["status"])[1] == "done")
        self.assertIsNone(s.deep)
        # (Nor is it asked what cobblestone and logs are made of.)
        self.assertFalse({"minecraft:cobblestone@0", "ore:logWood"} & set(fake.asks))

    def test_what_failed_often_is_tried_again_later(self):
        """What is not tried again at once is after ten minutes; a job of a team's own like a step. Not what somebody has claimed."""
        for claim in {}, {"claim": "Eng"}:
            fake = Fake(4)
            fake.at_level_pick = lambda body, run, a: fake.end(body, "other: the block did not go down")
            id = fake("job", goal="level", routine="level_pick", args={}, data=dict(claim))["job"]["id"]
            s = self.sched(fake, self.world(levels={}))
            tried = lambda: sum(l[2] == "level_pick" for l in fake.log)
            for went, seconds in ((1, 500), (2 if not claim else 1, 400), (3 if not claim else 1, 600)):
                until = fake.now + seconds
                while fake.now < until:
                    fake.now += 5
                    fake.work(), s.tick()
                self.assertEqual(went, tried(), fake.all[id])

    def test_no_crowd_at_one_place(self):
        """Three at each place where it has been seen, and nobody more, till another is seen."""
        fake = Fake(12)
        fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
        hill = [[x, 64, z] for x in range(30, 42) for z in range(4)]
        fake.sights = {"ore:logWood": hill + [[-50 - i, 64, 0] for i in range(8)]}
        self.goal(fake, {"ore:logWood": 600})
        s = self.sched(fake, self.world(levels={}))
        for _ in range(3):
            s.tick()
        at = Counter(tuple(j["args"]["near"]) for j in fake.all.values() if j.get("routine") == "gather" and j["status"] == "taken")
        self.assertEqual({(30, 64, 0): 3, (-50, 64, 0): 3}, dict(at))
        fake.sights["ore:logWood"] += [[0, 64, 60 + i] for i in range(8)]
        fake.now += 40
        s.tick()
        self.assertEqual(9, sum(j.get("routine") == "gather" and j["status"] == "taken" for j in fake.all.values()))

    def test_of_plentiful_things_not_all_places_are_told(self):
        """The mod lists the nearest two hundred, all in one spot: the others dig round about it, not in it, and not none."""
        fake = Fake(16)
        fake.pos = {n: [i % 4, 64, i // 4] for i, n in enumerate(fake.names)}
        fake.sights = {"ore:logWood": [[x, 64, z] for x in range(-60, 60) for z in range(-60, 60)]}
        self.goal(fake, {"ore:logWood": 900})
        s = self.sched(fake, self.world(levels={}))
        for _ in range(4):
            s.tick()
        at = [j["args"].get("near") for j in fake.all.values() if j.get("routine") == "gather" and j["status"] == "taken"]
        self.assertGreaterEqual(len(at), 14)
        self.assertNotIn(None, at)
        self.assertLessEqual(max(sum(math.dist(p, q) <= 16 for q in at) for p in at), 3)

    def test_standing_trees_go_before_tops_left_hanging(self):
        """Tops by the chests, trees farther off: to the trees. With nothing but tops left, to those."""
        tops = [[x, 71, z] for x in range(4) for z in range(4)]
        trees = [[70 + 4 * i, 64 + y, 4 * k] for i in range(2) for k in range(2) for y in range(8)]
        for sights, far in (tops + trees, True), (tops + trees[:4], True), (tops, False):
            fake = Fake(3)
            fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
            fake.sights = {"ore:logWood": sights}
            self.goal(fake, {"ore:logWood": 90})
            s = self.sched(fake, self.world(levels={}))
            for _ in range(3):
                s.tick()
            at = [j["args"].get("near") for j in fake.all.values() if j.get("routine") == "gather" and j["status"] == "taken"]
            self.assertTrue(at and None not in at)
            self.assertEqual({far}, {p[0] > 40 for p in at}, at)

    def test_a_stand_nobody_has_looked_at_goes_before_two_logs_left_low(self):
        two, stand = [[20, 66, 0], [20, 67, 0]], [[90, 64 + y, 4 * k] for k in range(2) for y in range(8)]
        fake = Fake(3)
        fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
        s = self.sched(fake, self.world(levels={}))
        seen = s.look()
        ground = fake.do_ground
        fake.do_ground = lambda **q: ground(**q) if q["at"][0] < 60 else {"ok": False, "error": "not seen"}
        s.standing(seen, [tuple(p) for p in two + stand])
        self.assertTrue(s.groves <= {tuple(p) for p in stand})

    def test_nobody_is_sent_again_where_nothing_new_came(self):
        near, far = ([[x + 4 * i, 64 + y, 0] for i in range(2) for y in range(8)] for x in (30, 90))
        for note in ("unreachable: nothing new of ore:logWood in 150 s at 31 70 2, it was going to x at 1 2 3 (0 of 9)",
                     "unreachable: no more minecraft:log|minecraft:log2 has been seen within 16 blocks that could be got (1 could not: no way to within reach of the block at 30 71 0)"):
            with self.subTest(note):
                self.no_more_there(near, far, note)

        # (With nothing but such places left, he is sent there all the same.)
        fake = Fake(3)
        fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
        fake.sights = {"ore:logWood": near + far}
        s = self.sched(fake, self.world(levels={}))
        for x in 30, 90:
            id = fake.do_job(goal="g", routine="gather", args={"what": "ore:logWood", "count": 9, "near": [x, 64, 0]}, status="open", data={})["job"]["id"]
            fake.do_job(id=id, status="blocked", note=note)
        s.settle(list(fake.all.values()))
        self.assertEqual(2, len(s.dry["ore:logWood"]))
        first = s.look()
        first.given = []
        self.assertLess(s.spot(first, "ore:logWood")[0], 40)

    def test_what_is_no_fault_of_the_place(self):
        """A pickaxe too weak, or one who stands walled in: others may get what is left there."""
        no = "no more ore:oreIron has been seen within 16 blocks that could be got (3 could not: %s)"
        for note in ("tool: " + no % "nothing carried gets the drops of gregtech:gt.blockores (it wants a pickaxe of level 2)",
                     "unreachable: " + no % "no way to the block at 30 71 0, even breaking through (3 cells looked at)"):
            fake = Fake(3)
            s = self.sched(fake, self.world(levels={}))
            fake.do_job(goal="g", routine="gather", args={"what": "ore:oreIron", "count": 9, "near": [30, 64, 0]}, status="open", data={})
            fake.do_job(id=list(fake.all)[-1], status="blocked", note=note)
            s.settle(list(fake.all.values()))
            self.assertEqual({}, s.dry, note)

    def no_more_there(self, near, far, note):
        fake = Fake(3)
        fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
        fake.sights = {"ore:logWood": near + far}
        s = self.sched(fake, self.world(levels={}))
        first = s.look()
        first.given = []
        self.assertLess(s.spot(first, "ore:logWood")[0], 40)
        id = fake.do_job(goal="g", routine="gather", args={"what": "ore:logWood", "count": 9, "near": [30, 64, 0]}, status="open", data={})["job"]["id"]
        fake.do_job(id=id, status="blocked", note=note)
        s.tick()
        look, s.look = s.look, lambda: (x := look(), setattr(x, "given", []))[0]
        self.assertEqual([30, 64, 0], s.dry["ore:logWood"][0][1])
        self.assertGreater(s.spot(s.look(), "ore:logWood")[0], 80)
        self.assertGreater(s.spot(s.look(), "ore:logWood", tries=1)[0], 80)     # (Nor when it is tried once more.)
        s.tick()
        self.assertLessEqual(len(s.dry["ore:logWood"]), 1)      # (Blocked still or not, it came to that once.)

    def test_nobody_is_called_off_for_what_he_may_not_do(self):
        """All hands but one lay in stock, and a job waits that only that one may not take, or that only the others may not."""
        for barred, off in (("Body00", True), (None, False)):
            fake = Fake(3)
            s = self.sched(fake, self.world(levels={}))
            stock = fake.do_job(goal="stock", routine="gather", args={"what": "x", "near": [9, 64, 0]}, status="taken", who="Body01", data={"idle": True})["job"]["id"]
            fake.do_job(goal="more", routine="gather", args={"what": "x", "near": [9, 64, 0]}, status="taken", who="Body02", data={})
            fake.do_job(goal="urgent", routine="gather", args={"what": "x", "near": [9, 64, 0]}, status="open", data={"not": [barred] if barred else ["Body00", "Body01"]})
            s.runner, stopped = unittest.mock.Mock(), []
            s.runner.free.return_value, s.runner.takes.return_value = {"Body00"}, None
            s.runner.start.return_value = {"ok": False, "kind": "busy"}
            s.runner.stop.side_effect = lambda who, why: stopped.append(who)
            s.tick()
            self.assertEqual(off, "Body01" in stopped, (barred, stopped, fake.all[stock]["status"]))

    def test_who_clears_the_treetops_is_not_called_off(self):
        """He was, six times in a minute, and nothing was ever taken down."""
        for routine, off in (("gather", True), ("tidy", False)):
            fake = Fake(1)
            s = self.sched(fake, self.world(levels={}))
            fake.do_job(goal="idle", routine=routine, args={"what": "x"}, status="taken", who="Body00", data={"idle": True})
            fake.do_job(goal="more", routine="gather", args={"what": "x", "near": [9, 64, 0]}, status="open", data={})
            s.runner, stopped = unittest.mock.Mock(), []
            s.runner.free.return_value, s.runner.takes.return_value = set(), None
            s.runner.stop.side_effect = lambda who, why: stopped.append(who)
            s.tick()
            self.assertEqual(off, bool(stopped), routine)

    def test_who_has_the_things_in_hand_for_the_stock_may_end_it(self):
        """Loading an oven takes sixteen seconds, and he was called off it again and again."""
        for routine, at_it, off in (("machine", 10, False), ("craft", 10, False), ("machine", 70, True), ("gather", 10, True)):
            fake = Fake(1)
            s = self.sched(fake, self.world(levels={}))
            fake.do_job(goal="idle", routine=routine, args={"what": "x"}, status="taken", who="Body00", data={"idle": True})
            fake.now += at_it
            fake.do_job(goal="more", routine="gather", args={"what": "x", "near": [9, 64, 0]}, status="open", data={})
            s.runner, stopped = unittest.mock.Mock(), []
            s.runner.free.return_value, s.runner.takes.return_value = set(), None
            s.runner.stop.side_effect = lambda who, why: stopped.append(who)
            s.tick()
            self.assertEqual(off, bool(stopped), (routine, at_it))

    def test_two_go_for_water_and_not_with_a_bucket_each(self):
        full, empty = "IguanaTweaksTConstruct:clayBucketWater@0", "IguanaTweaksTConstruct:clayBucketFired@0"
        lots = lambda fake: [sum(j["data"]["makes"].values()) for j in fake.all.values() if (j["data"] or {}).get("step", "").startswith("fill:") and j["status"] in ("open", "taken")]
        fake = Fake(8, {empty: 30})
        self.goal(fake, {full: 30})
        s = self.sched(fake)
        s.tick()
        self.assertEqual([12, 12], lots(fake))
        fake = Fake(8, {empty: 2})
        self.goal(fake, {full: 12})
        s = self.sched(fake)
        s.tick()
        self.assertEqual([2], lots(fake))
        # (More come back while he is at it: not each for a trip of its own.)
        fake.chest[empty] += 2
        fake.now += 3
        s.tick()
        self.assertEqual([2], lots(fake))
        fake.chest[empty] += 4
        fake.now += 3
        s.tick()
        self.assertEqual(2, len(lots(fake)))

    def test_one_bucket_is_filled_beside_many(self):
        """Two at the water all the while for sixty buckets of the first goal: the one bucket of the last does not wait for them all."""
        clay, iron = ("IguanaTweaksTConstruct:clayBucketWater@0", "IguanaTweaksTConstruct:clayBucketFired@0"), ("minecraft:water_bucket@0", "minecraft:bucket@0")
        fake = Fake(8, {clay[1]: 60, iron[1]: 1})
        def at_rounds(body, run, a):
            """Fetched, filled and brought: a quarter of a minute for the way, and a second a bucket."""
            take, stow = a["orders"][0]["take"][0], a["orders"][2]["what"][0]
            run["left"] = run.get("left", 15 + take["count"]) - 2
            if run["left"] <= 0:
                fake.chest[take["what"]] -= take["count"]
                fake.chest[stow] += take["count"]
                fake.end(body)
        fake.at_rounds = at_rounds
        a = fake.do_job(goal="many", status="open", team="building", data={"needs": {clay[0]: 60}, "urgency": 5})["job"]["id"]
        b = fake.do_job(goal="one", status="open", team="building", data={"needs": {iron[0]: 1}})["job"]["id"]
        s, over = self.sched(fake, self.world(levels={})), {}
        begun = fake.now
        while len(over) < 2 and fake.now < begun + 3600:
            fake.now += 2
            fake.work()
            s.tick()
            for id in (a, b):
                if fake.all[id]["status"] == "done":
                    over.setdefault(id, fake.now - begun)
            self.assertLessEqual(sum((data(j).get("step") or "").startswith("fill:") and j["status"] == "taken" for j in fake.all.values()), 3)
        self.assertEqual(2, len(over))
        self.assertLess(over[b], 40)
        self.assertLess(over[a], 240)

    def test_nobody_is_sent_to_or_looks_in_what_is_kept_away_from(self):
        near, far = ([[x + 4 * i, 64 + y, 0] for i in range(2) for y in range(8)] for x in (30, -20))
        fake, world = Fake(3), self.world(levels={})
        fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
        fake.sights = {"ore:logWood": near + far}
        world.change(lambda c: c.update(avoid=[[20, -20, 45, 20]], found={"ore:logWood": [30, 64, 0]}))
        self.goal(fake, {"ore:logWood": 90})
        self.sched(fake, world).tick()
        jobs = [j["args"] for j in fake.all.values() if j.get("routine") == "gather"]
        self.assertTrue(jobs)
        for a in jobs:
            x = (a.get("near") or [0])[0]
            self.assertLessEqual(x + a.get("radius", 64), 20, a)
            self.assertNotEqual([30, 64, 0], a.get("near"))
        # All that is seen lies in there: about the base, then, and not about whoever stands by it.
        fake, world = Fake(3), self.world(levels={})
        fake.pos = {n: [30 + i, 64, 0] for i, n in enumerate(fake.names)}
        fake.sights = {"ore:logWood": near}
        world.change(lambda c: c.update(avoid=[[20, -20, 45, 20]]))
        self.goal(fake, {"ore:logWood": 90})
        self.sched(fake, world).tick()
        jobs = [j["args"] for j in fake.all.values() if j.get("routine") == "gather"]
        self.assertTrue(jobs)
        self.assertEqual([([0, 64, 0], 20)] * len(jobs), [(a.get("near"), a.get("radius")) for a in jobs])

    def test_one_log_is_no_place_while_there_are_stands(self):
        """Not even when at each of those there are as many as may be."""
        fake = Fake(12)
        fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
        fake.sights = {"ore:logWood": [[20, 64, 0]] + [[60 + 4 * i, 64 + y, 0] for i in range(2) for y in range(8)]}
        self.goal(fake, {"ore:logWood": 900})
        s = self.sched(fake, self.world(levels={}))
        for _ in range(4):
            s.tick()
        at = [j["args"].get("near") for j in fake.all.values() if j.get("routine") == "gather" and j["status"] == "taken"]
        self.assertTrue(at)
        self.assertNotIn([20, 64, 0], at)

    def test_the_good_pickaxe_stays_in_the_chest_when_stone_is_wanted(self):
        """The mod does not say what level one in a chest has: it is known from when somebody carried it, over a restart too."""
        pick, stone = "TConstruct:pickaxe", {"item": "minecraft:cobblestone@0", "what": "minecraft:stone", "seconds": 1, "batch": 64, "tools": ["TConstruct:pickaxe"]}
        fake, world = Fake(1, {}), self.world(levels={}, gather=[*GATHER, stone])
        agents, has = Fake.do_agents, [{"id": pick, "meta": 7, "count": 1, "slot": 9, "label": "Iron Pickaxe", "tool": {"HarvestLevel": 2}}]

        def do_agents():
            a = agents(fake)
            a["agents"][0]["inventory"] = list(has)
            return a
        fake.do_agents = do_agents
        self.assertEqual({}, self.sched(fake, world).look().good)
        has.clear()
        fake.chest = {pick + "@7": 1, "minecraft:cobblestone@0": 20}
        self.goal(fake, {"minecraft:cobblestone@0": 64})
        self.sched(fake, world).tick()
        self.assertFalse([j for j in fake.all.values() if j.get("routine") == "gather"])
        fake.chest[pick + "@3"] = 1
        self.sched(fake, world).tick()
        got = [j["args"] for j in fake.all.values() if j.get("routine") == "gather"]
        self.assertEqual([{pick: pick + "@3"}], [a.get("fresh") for a in got])

    def test_with_no_other_pickaxe_nor_stone_for_one_the_good_one_digs_it(self):
        pick, stone = "TConstruct:pickaxe", {"item": "minecraft:cobblestone@0", "what": "minecraft:stone", "seconds": 1, "batch": 64, "tools": ["TConstruct:pickaxe"]}
        fake, world = Fake(1, {pick + "@7": 1}), self.world(levels={}, good={pick + "@7": 2}, gather=[*GATHER, stone])
        fake.do_agents = lambda do=fake.do_agents: {**(a := do()), "agents": [{**b, "inventory": []} for b in a["agents"]]}
        self.goal(fake, {"minecraft:cobblestone@0": 64})
        self.sched(fake, world).tick()
        self.assertEqual([[pick]], [j["args"].get("tools") for j in fake.all.values() if j.get("routine") == "gather" and j["status"] == "taken"])

    def test_who_is_to_dig_what_wants_it_takes_the_good_pickaxe_out_of_the_chest(self):
        pick = "TConstruct:pickaxe"
        fake = Fake(3, {pick + "@7": 1, pick + "@3": 2, "minecraft:cobblestone@0": 64})
        level = [0]

        def do_agents(do=fake.do_agents):
            a = do()
            for i, b in enumerate(a["agents"]):
                b["inventory"] = [{"id": pick, "meta": 7, "count": 1, "slot": 9, "label": "Iron Pickaxe", "tool": {"HarvestLevel": 2}}] if level[0] and b["name"] == level[0] else []
            return a
        fake.do_agents = do_agents
        world = self.world(levels={}, good={pick + "@7": 2}, gather=[*GATHER, {"item": "gt:deep@0", "what": "gt:deepore", "seconds": 5, "tool_level": 2}])
        self.goal(fake, {"gt:deep@0": 8})
        s = self.sched(fake, world)
        for _ in range(3):
            s.tick()
        orders = [(j["args"]["orders"], j["who"], j["id"]) for j in fake.all.values() if j.get("routine") == "rounds"]
        self.assertEqual([[pick + "@7"]], [[o["what"] for o in w] for w, *_ in orders])
        fake.do_job(id=orders[0][2], status="done")
        fake.runs.clear()
        level[0], fake.chest = orders[0][1], {pick + "@3": 2, "minecraft:cobblestone@0": 64}
        s.tick()
        self.assertEqual([level[0]], [j.get("who") for j in fake.all.values() if j.get("routine") == "gather" and j["args"]["what"] == "gt:deepore" and j["status"] == "taken"])

    def picks(self, fake, level):
        """The first body has a pickaxe of this level, the others of level 1."""
        agents = fake.do_agents

        def do_agents():
            a = agents()
            for b in a["agents"][:1]:
                b["inventory"].append({"id": "TConstruct:pickaxe", "meta": 0, "count": 1, "slot": 9, "label": "Iron Pickaxe", "tool": {"HarvestLevel": level}})
            return a
        fake.do_agents = do_agents

    def test_who_alone_has_the_best_pickaxe_stays_by_the_base(self):
        def sent(level, needs=None, **job):
            fake = Fake(5)
            fake.pos = {n: [100 if i else 60, 64, 0] for i, n in enumerate(fake.names)}
            self.picks(fake, level)
            s = self.sched(fake, self.world(levels={}, gather=[*GATHER, {"item": "gt:deep@0", "what": "gt:deepore", "seconds": 5, "tool_level": 2}]))
            ids = [fake.do_job(status="open", team="scouting", data={}, **job)["job"]["id"] for _ in range(5)]
            s.tick()
            return {fake.all[i].get("who") for i in ids if fake.all[i]["status"] == "taken"}
        far, by, below = ({"goal": "g", "routine": "gather", "args": {"what": "x", "near": p}} for p in ([90, 64, 0], [20, 64, 0], [20, 34, 0]))
        self.assertEqual(4, len(sent(2, **far)))
        self.assertNotIn("Body00", sent(2, **far))
        self.assertNotIn("Body00", sent(2, **below))
        self.assertNotIn("Body00", sent(2, goal="g", routine="gather", args={"what": "x"}))
        self.assertNotIn("Body00", sent(2, goal="g", routine="scout", args={"what": "x"}))
        self.assertIn("Body00", sent(2, **by))
        self.assertIn("Body00", sent(1, **far))     # (All have one as good.)

    def test_what_only_the_best_pickaxe_digs_is_given_to_him(self):
        fake = Fake(5)
        self.picks(fake, 2)
        s = self.sched(fake)
        seen = s.look()
        j = {"id": "x", "routine": "gather", "args": {"near": [900, 20, 0]}, "data": {}}
        self.assertEqual({"Body00"}, seen.homely)
        self.assertTrue(s.may(seen, j, "Body00", 2))
        self.assertFalse(s.may(seen, j, "Body00", 1))
        self.assertTrue(s.may(seen, j, "Body01", 1))

    def test_the_one_kept_by_the_base_is_not_left_without_work(self):
        """The others are far off, and more waits there than may be posted at once: what can be done at the chests is his."""
        fake = Fake(5, {"minecraft:log@0": 64})
        fake.pos = {n: [0, 64, 0] for n in fake.names}
        self.picks(fake, 2)
        far = ["gt:far%d@0" % i for i in range(12)]
        fake.sights = {k: [[200, 64, 40 * i]] for i, k in enumerate(far)}
        for n in fake.names[1:]:
            fake.runs[n] = {"job": "x", "until": math.inf}
        for k in far:
            self.goal(fake, {k: 20}, urgency=9)
        self.goal(fake, {"minecraft:planks@0": 16})
        s = self.sched(fake, self.world(levels={}, gather=[*GATHER, *({"item": k, "seconds": 5} for k in far)]))
        s.tick()
        mine = [j["routine"] for j in fake.all.values() if j["status"] == "taken" and j.get("routine")]
        self.assertEqual(["craft"], mine)
        self.assertLessEqual(sum(j["status"] == "open" and j.get("routine") == "gather" for j in fake.all.values()), s.ahead)

    def test_a_worn_pickaxe_is_still_the_best_and_a_broken_one_is_not(self):
        for tool, kept in ({"TotalDurability": 250, "Damage": 245}, {"Body00"}), ({"TotalDurability": 250, "Damage": 250, "Broken": True}, set()):
            fake = Fake(5)
            self.picks(fake, 3)
            agents = fake.do_agents

            def worn(agents=agents, tool=tool):
                a = agents()
                a["agents"][0]["inventory"][-1]["tool"].update(tool)
                return a
            fake.do_agents = worn
            self.assertEqual(kept, self.sched(fake).look().homely)

    def test_a_job_that_nobody_may_take_says_so(self):
        fake, world = Fake(4), self.world(levels={})
        world.change(lambda c: c.update(home=["Body00"]))
        id = fake.do_job(goal="g", routine="scout", args={"what": "x"}, status="open", team="scouting", data={"not": fake.names[1:]})["job"]["id"]
        s = self.sched(fake, world)
        s.tick()
        self.assertEqual("open", fake.all[id]["status"])
        self.assertIn("nobody may take it", fake.all[id].get("note") or "")
        world.change(lambda c: c.update(home=[]))
        s.tick()
        self.assertEqual(("taken", "Body00"), (fake.all[id]["status"], fake.all[id].get("who")))

    def test_named_agents_are_left_out_or_kept_by_the_base(self):
        fake, world = Fake(4), self.world(levels={})
        world.change(lambda c: c.update(home=["Body02"]))
        s = self.sched(fake, world)
        ids = [fake.do_job(goal="g%d" % i, routine="gather", args={"what": "x", "near": [90, 64, 0]}, status="open", team="scouting", data={"not": ["Body01"]})["job"]["id"] for i in range(4)]
        s.tick()
        self.assertEqual({"Body00", "Body03"}, {fake.all[i].get("who") for i in ids if fake.all[i]["status"] == "taken"})
        self.assertEqual(2, sum(fake.all[i]["status"] == "open" for i in ids))

    def test_a_post_beside_a_top_does_not_make_it_a_tree(self):
        """Of the ground about a hut little is known: one high spot beside a top is not the ground under it."""
        tops = [[x, 72, z] for x in range(4) for z in range(4)]
        fake = Fake(3)
        fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
        fake.sights = {"ore:logWood": tops + [[70 + 4 * i, 64 + y, 4 * k] for i in range(2) for k in range(2) for y in range(8)]}
        ground = fake.do_ground

        def hut(name, at, radius=8):
            a = ground(name, at, radius)
            if max(map(abs, at)) < 40:
                a["rows"] = ["".join("8" if (a["west"] + i, a["north"] + k) == (1, 1) else "?" for i in range(len(r))) for k, r in enumerate(a["rows"])]
            return a
        fake.do_ground = hut
        self.goal(fake, {"ore:logWood": 90})
        s = self.sched(fake, self.world(levels={}))
        with unittest.mock.patch.object(sys.modules[type(s).__module__], "MAPS", 1):
            s.tick()
        at = [j["args"].get("near") for j in fake.all.values() if j.get("routine") == "gather" and j["status"] == "taken"]
        self.assertTrue(at and all(p and p[0] > 40 for p in at), at)

    def test_a_start_with_a_kept_book_takes_one_plan(self):
        """All goals at once when most recipes are known; and what a slow round spent its time on is told."""
        fake, world = Fake(3), self.world()
        last = None
        for i in range(5):
            last = fake.do_job(goal="g%d" % i, status="open", team="building", data={"needs": {"gt:hull@0": 1}, "after": [last] if last else []})["job"]["id"]
        first = self.sched(fake, world)
        first.think(first.look())
        first.book.save(0)
        s, told, plans = self.sched(fake, world), [], []
        dispatch, plan = sys.modules[type(s).__module__], Planner.plan
        s.log, s.patience = told.append, 3
        with unittest.mock.patch.object(dispatch, "KEPT", 1), unittest.mock.patch.object(dispatch, "SLOW", -1), \
                unittest.mock.patch.object(Planner, "plan", lambda self, *a, **k: plans.append(1) or plan(self, *a, **k)):
            s.tick()
        self.assertEqual(1, len(plans))
        self.assertIsNone(s.deep)
        self.assertTrue(any("this round took" in x and "planning" in x and "handing out" in x for x in told), told)

    def test_a_few_new_questions_to_a_kept_book_do_not_stop_the_rest(self):
        """A new route file asked for some dusts, and of 47 goals only the first few were planned till all was read."""
        fake, world = Fake(3), self.world()
        a = self.goal(fake, {"gt:hull@0": 1})
        first = self.sched(fake, world)
        first.think(first.look())
        first.book.save(0)
        b = self.goal(fake, {"minecraft:unheard_of@0": 1})
        c = self.goal(fake, {"minecraft:chest@0": 1}, after=[self.goal(fake, {"minecraft:log@0": 1})])
        s = self.sched(fake, world)
        s.patience = 3
        with unittest.mock.patch.object(sys.modules[type(s).__module__], "KEPT", 1), \
                unittest.mock.patch.object(Book, "_get", lambda self, key, how: setattr(self, "late", self.late + 1)):
            plan = s.think(s.look())
        self.assertTrue(plan.reading)
        self.assertEqual([b], list(plan.missing))
        self.assertTrue({a, c} <= {w for step in plan.steps.values() for w in step.wants})

    def test_trees_beyond_the_ground_looked_at_go_before_tops(self):
        """So many tops about the chests that no map of the ground was asked for of the trees yet: nobody is sent to a top."""
        tops = [[16 * i + 8 + k, 71, 8] for i in range(5) for k in range(3)]
        fake = Fake(3)
        fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
        fake.sights = {"ore:logWood": tops + [[8, 64 + y, 90 + k] for k in range(3) for y in range(5)]}
        self.goal(fake, {"ore:logWood": 90})
        s = self.sched(fake, self.world(levels={}))
        dispatch = sys.modules[type(s).__module__]
        most, dispatch.MAPS = dispatch.MAPS, 2
        try:
            s.tick()
        finally:
            dispatch.MAPS = most
        at = [j["args"].get("near") for j in fake.all.values() if j.get("routine") == "gather" and j["status"] == "taken"]
        self.assertTrue(at and all(p and tuple(p) not in {tuple(t) for t in tops[:6]} for p in at), at)

    def test_who_is_sent_beside_a_full_place_keeps_out_of_it(self):
        """One hill of plenty, and nothing round it: who is sent beside it looks there alone, and finds none. No scouts, and not again."""
        fake = Fake(12)
        fake.pos = {n: [i % 4, 64, i // 4] for i, n in enumerate(fake.names)}
        fake.sights = {"ore:logWood": [[x, 64, z] for x in range(20, 36) for z in range(-8, 8)]}
        self.goal(fake, {"ore:logWood": 600})
        gather = fake.at_gather

        def at(body, run, a):
            there = [p for p in fake.sights["ore:logWood"] if max(abs(p[0] - a["near"][0]), abs(p[2] - a["near"][2])) <= a.get("radius", 64)]
            return gather(body, run, a) if there else fake.end(body, "unseen: none has been seen there")
        fake.at_gather = at
        s, hill = self.sched(fake, self.world(levels={})), 0
        for _ in range(60):
            fake.now += 5
            fake.work()
            s.tick()
            going = [j["args"] for j in fake.all.values() if j.get("routine") == "gather" and j["status"] == "taken"]
            self.assertLessEqual(sum("radius" not in a for a in going), 3)
            self.assertTrue(all(a["radius"] == 8 for a in going if "radius" in a))
        beside = [tuple(j["args"]["near"]) for j in fake.all.values() if j.get("routine") == "gather" and "radius" in j["args"]]
        self.assertTrue(beside)
        self.assertLessEqual(max(Counter(beside).values()), 3)
        self.assertFalse([j for j in fake.all.values() if j.get("routine") == "scout" or j["status"] == "blocked"])

    def test_the_second_way_where_the_first_leads_nowhere(self):
        """No coal, so no coke: the steel is made with charcoal, and what is laid by is charcoal too."""
        with open(os.path.join(ROOT, "brain", "route", "lv.json"), encoding="utf-8") as f:
            d = json.load(f)
        stand = {"furnace": 2, "cokeoven": 3, "primitiveblastfurnace": 1, "macerator": 1, "pick level 3": 1}
        for found in True, False:
            b = Book()
            kind = b.load_route(d)
            b.add_source({"item": "ore:logWood", "seconds": 5})
            coal = {r.key for k in ("raw_coal", "coal") for r in b.ways(kind(k)) if r.at == "gather"}
            fuel = kind("coke") + "|" + kind("charcoal")
            plan = Planner(b, stand, 8, () if found else coal).plan([Want("a", {kind("steel_ingot"): 2, fuel: 5}, 0)], {kind("iron_ingot"): 2}, {"TConstruct:pickaxe@0": 1})
            made = {k for t in plan.steps.values() for k in t.recipe.out}
            self.assertEqual((found, not found), (kind("coke") in made, kind("charcoal") in made))
            self.assertFalse(plan.missing)

    def test_clay_is_looked_for_where_it_may_be_dug(self):
        """Clay on a lake's bed is no place to send anybody, and scouts are sent for what lies higher up."""
        fake = Fake(4)
        fake.sights = {"minecraft:clay": [[20 + i, 58, 0] for i in range(9)]}
        fake.pos = {n: [0, 64, 0] for n in fake.names}
        self.goal(fake, {"minecraft:clay_ball@0": 40})
        s = self.sched(fake, self.world(gather=self.CLAY))
        s.tick()
        jobs = [j for j in fake.all.values() if j.get("routine") == "gather"]
        self.assertTrue(jobs)
        self.assertTrue(all(j["args"]["y"] == [62, 255] and "near" not in j["args"] for j in jobs), jobs)
        fake, seen = Fake(4), [[20 + i, y, 0] for i in range(9) for y in (58, 64)]
        fake.sights, fake.pos = {"minecraft:clay": seen}, {n: [0, 64, 0] for n in fake.names}
        self.goal(fake, {"minecraft:clay_ball@0": 40})
        self.sched(fake, self.world(gather=self.CLAY)).tick()
        near = [j["args"].get("near") for j in fake.all.values() if j.get("routine") == "gather"]
        self.assertTrue(near and all(p and p[1] == 64 for p in near), near)

    def test_raw_ore_is_dug_in_veins(self):
        """Small ore gives none, so nobody is sent to it, however near it is."""
        fake, find = Fake(4), Fake.do_find
        small, vein, RAW = [[10 + i, 64, 0] for i in range(9)], [[70 + i, 64, 0] for i in range(9)], "gregtech:gt.metaitem.03@5855"

        def labelled(**q):
            a = find(fake, **q)
            for h in a.get("nearest", ()):
                h.update(id="gt:ore", meta=0, label="Small Chalcopyrite Ore" if h["at"] in small else "Chalcopyrite Ore")
            return a
        fake.do_find, fake.pos = labelled, {n: [0, 64, 0] for n in fake.names}
        fake.sights = {"~chalcopyrite": small + vein}
        self.goal(fake, {RAW: 40})
        self.sched(fake, self.world(gather=[*GATHER, {"item": RAW, "what": "~chalcopyrite", "seconds": 4}])).tick()
        near = [j["args"].get("near") for j in fake.all.values() if j.get("routine") == "gather"]
        self.assertTrue(near and all(p and p[0] >= 70 for p in near), near)

    def test_rubber_trees_with_resin_go_before_those_tapped_out(self):
        """However much nearer those are; and with none but those known he goes round them again."""
        near, far = [[20, 64 + y, 0] for y in range(6)], [[70, 64 + y, 0] for y in range(6)]
        resin = {"item": "IC2:itemHarz@0", "what": "IC2:blockRubWood", "seconds": 20}
        for spots, x in ({(20, 65, 0): 9, (70, 66, 0): 3}, 70), ({(20, 65, 0): 9, (70, 66, 0): 10}, 20), ({(20, 65, 0): 4, (70, 66, 0): 3}, 20):
            fake, find = Fake(1), Fake.do_find

            def numbered(**q):
                a = find(fake, **q)
                for h in a.get("nearest", ()):
                    h.update(id="IC2:blockRubWood", meta=0, blockMeta=spots.get(tuple(h["at"]), 1))
                return a
            fake.do_find, fake.pos = numbered, {n: [0, 64, 0] for n in fake.names}
            fake.sights = {"IC2:blockRubWood": near + far}
            self.goal(fake, {"IC2:itemHarz@0": 4})
            self.sched(fake, self.world(gather=[*GATHER, resin])).tick()
            at = [j["args"].get("near") for j in fake.all.values() if j.get("routine") == "gather"]
            self.assertTrue(at and all(p and p[0] == x for p in at), (spots, at))

    def test_nobody_is_sent_to_a_rubber_tree_for_wood(self):
        rubber, oak = [[20, 64 + y, 0] for y in range(6)], [[70, 64 + y, 0] for y in range(6)]
        fake, find = Fake(1), Fake.do_find

        def named(**q):
            a = find(fake, **q)
            for h in a.get("nearest", ()):
                h.update(id="IC2:blockRubWood" if h["at"] in rubber else "minecraft:log", meta=0)
            return a
        fake.do_find, fake.pos = named, {n: [0, 64, 0] for n in fake.names}
        fake.sights = {"ore:logWood": rubber + oak}
        self.goal(fake, {"ore:logWood": 8})
        self.sched(fake, self.world()).tick()
        at = [j["args"].get("near") for j in fake.all.values() if j.get("routine") == "gather" and j["args"]["what"] == "ore:logWood"]
        self.assertTrue(at and all(p and p[0] == 70 for p in at), at)

    def test_rubber_trees_are_none_for_wood_but_for_those_who_ask_for_them(self):
        rubber = [[20, 64 + y, 0] for y in range(6)]
        for what, found, there in ("ore:logWood", None, False), ("ore:logWood", [20, 64, 0], False), ("ore:logWood", [300, 64, 0], True), ("IC2:blockRubWood", None, True), ("ore:logRubber", None, True):
            fake, find = Fake(1), Fake.do_find

            def named(find=find, fake=fake, **q):
                a = find(fake, **q)
                for h in a.get("nearest", ()):
                    h.update(id="IC2:blockRubWood", meta=0)
                return a
            fake.do_find, fake.pos, fake.sights = named, {n: [0, 64, 0] for n in fake.names}, {what: rubber}
            w = self.world()
            if found:
                w.change(lambda c: c.setdefault("found", {}).update({what: found}))
            s = self.sched(fake, w)
            first = s.look()
            first.given = []
            place = s.spot(first, what)
            self.assertEqual(there, bool(place), (what, found, place))

    def test_stone_is_not_dug_far_under_the_chests(self):
        """The nearest that has been seen is down a shaft under the camp: none is sent there, nor may he dig so low where he is sent."""
        fake, find = Fake(2), Fake.do_find
        stone = {"item": "minecraft:cobblestone@0", "what": "minecraft:stone", "seconds": 1, "batch": 32}
        fake.do_find = lambda **q: {**(a := find(fake, **q)), "nearest": [h for h in a.get("nearest", ()) if not q.get("y") or q["y"][0] <= h["at"][1] <= q["y"][1]]}
        fake.pos = {n: [0, 64, 0] for n in fake.names}
        fake.sights = {"minecraft:stone": [[1, 53, 0], [40, 66, 0]]}
        world = self.world(gather=[*GATHER, stone])
        world.change(lambda c: c.setdefault("found", {}).update({"minecraft:stone": [1, 53, 0]}))
        self.goal(fake, {"minecraft:cobblestone@0": 32})
        s = self.sched(fake, world)
        s.tick()
        base = s.world.config()["base"]
        got = [j["args"] for j in fake.all.values() if j.get("routine") == "gather"]
        self.assertTrue(got and all(a["near"] == [40, 66, 0] and a["y"] == [base[1] - 6, 255] for a in got), got)

    def test_a_place_too_deep_is_not_gone_to_by_heart(self):
        """Nor when nobody can say what is in sight, or nobody is free to be asked."""
        for asked in True, False:
            fake = Fake(2)
            fake.do_find = lambda **q: {"ok": False, "error": "no such agent"}
            fake.pos = {n: [0, 64, 0] for n in fake.names}
            world = self.world(gather=[*GATHER, {"item": "minecraft:cobblestone@0", "what": "minecraft:stone", "seconds": 1, "batch": 32}])
            world.change(lambda c: c.setdefault("found", {}).update({"minecraft:stone": [1, 53, 0]}))
            s = self.sched(fake, world)
            if asked:
                self.goal(fake, {"minecraft:cobblestone@0": 32})
                s.tick()
                got = [j["args"] for j in fake.all.values() if j.get("routine") == "gather"]
                self.assertTrue(got and all("near" not in a for a in got), got)
            else:
                state = types.SimpleNamespace(config={"found": {"minecraft:stone": [1, 53, 0]}, "avoid": []})
                self.assertIsNone(s.minded(state, "minecraft:stone", [58, 255]))
                self.assertEqual([1, 53, 0], s.minded(state, "minecraft:stone"))

    def test_stone_seen_only_far_below_is_scouted_for(self):
        """Then it is looked for higher up, and had: the work does not stand still."""
        fake, world = Fake(4), self.world(gather=[*GATHER, {"item": "minecraft:cobblestone@0", "what": "minecraft:stone", "seconds": 1, "batch": 32}])
        fake.unseen, fake.where = {"minecraft:stone"}, {"minecraft:stone": "southeast"}
        fake.finds = {"minecraft:stone": ([300, 66, 300], 40)}
        world.change(lambda c: c.setdefault("found", {}).update({"minecraft:stone": [1, 40, 0]}))
        id = self.goal(fake, {"minecraft:cobblestone@0": 32})
        self.play(fake, self.sched(fake, world), lambda: fake.all[id]["status"] == "done")
        low = [j["args"]["y"][0] for j in fake.all.values() if j.get("routine") == "scout"]
        self.assertTrue(low and set(low) == {world.config()["base"][1] - 6}, low)

    def test_closed_ground_holds_for_jobs_from_before(self):
        """Put up by hand, or before the ground was closed: what lies in it is not given out, and the rest is told of it."""
        fake = Fake(4)
        world, zone = self.world(), [[270, 262, 287, 281]]
        ids = {}
        for name, routine, args in (("in", "gather", {"what": "~tin", "count": 1, "near": [278, 60, 272]}), ("by", "gather", {"what": "~tin", "count": 1, "near": [265, 60, 272]}),
                                    ("anywhere", "gather", {"what": "~tin", "count": 1}), ("look", "scout", {"what": "~tin", "heading": "east"})):
            ids[name] = fake.do_job(goal=name, routine=routine, args=args, team="production")["job"]["id"]
        # (Written by hand, and not as it should be: no reason for all to stand still.)
        fake.do_job(goal="odd", routine="harvest", args={"at": [278, 60, 272], "ripe": "x"}, team="production")
        world.change(lambda c: c.update(avoid=zone))
        self.sched(fake, world).tick()
        got = {n: fake.all[i] for n, i in ids.items()}
        for n in "in", "by":
            self.assertEqual("blocked", got[n]["status"], n)
            self.assertIn("kept away from", got[n]["note"])
        for n in "anywhere", "look":
            self.assertEqual(("taken", zone), (got[n]["status"], got[n]["args"].get("avoid")), n)

    def test_barred_ground_by_the_chests_does_not_end_the_search(self):
        """Where nobody knew a place, the job named the chests, was refused for the barred ground four blocks from them, and stayed so."""
        fake = Fake(4)
        what = "ore:logWood"
        fake.unseen, fake.where, fake.finds = {what}, {what: "north"}, {what: ([200, 64, 200], 40)}
        world, (x, _, z) = self.world(), BASE
        world.change(lambda c: c.update(avoid=[[x + 4, z - 11, x + 16, z + 3]]))
        id = self.goal(fake, {"ore:logWood": 8})
        self.play(fake, self.sched(fake, world), lambda: fake.all[id]["status"] == "done", hours=2)
        self.assertTrue(any(j.get("routine") == "scout" for j in fake.all.values()))
        self.assertFalse([j["goal"] for j in fake.all.values() if (j.get("note") or "").startswith("args")])

    def test_barred_ground_by_the_chests_sends_no_more_scouts_than_open_ground(self):
        """Two at once for each thing, each way once, and none where somebody has looked before; and in the end it is left alone."""
        fake = Fake(16)
        kinds, (x, _, z) = ["mod:thing%d@0" % i for i in range(3)], BASE
        fake.unseen = set(kinds)
        world = self.world(gather=[{"item": k, "what": k, "seconds": 5, "batch": 16} for k in kinds], avoid=[[x + 4, z - 11, x + 16, z + 3]])
        for h in "north", "east":
            world.searched(kinds[0], h + " 256")
        for k in kinds:
            self.goal(fake, {k: 8})
        sched, most = self.sched(fake, world), Counter()
        scouts = lambda: [j for j in fake.all.values() if j.get("routine") == "scout"]
        for _ in range(720):
            fake.now += 5
            fake.work()
            sched.tick()
            most |= Counter(j["args"]["what"] for j in scouts() if j["status"] in ("open", "taken"))
        self.assertEqual({k: 2 for k in kinds}, dict(most))
        went = Counter((j["args"]["what"], j["args"]["heading"], j["args"]["far"]) for j in scouts())
        self.assertEqual({1}, set(went.values()))
        self.assertEqual({kinds[0]: 14, kinds[1]: 16, kinds[2]: 16}, dict(Counter(w[0] for w in went)))
        self.assertFalse([w for w in went if w in ((kinds[0], "north", 256), (kinds[0], "east", 256))])
        self.assertEqual({"blocked"}, {j["status"] for j in fake.all.values() if j.get("routine") == "gather"})

    def test_flint_is_there_to_mend_with(self):
        fake = Fake(4)
        agents = fake.do_agents

        def worn():
            a = agents()
            a["agents"][0]["inventory"][-1].update(label="Flint Pickaxe", tool={"HarvestLevel": 0, "TotalDurability": 113, "Damage": 105})
            return a
        fake.do_agents = worn
        self.goal(fake, {"ore:logWood": 500})
        s = self.sched(fake, self.world(levels={}, machines={"tool station": {"at": [[1, 64, 1]]}}, gather=[*GATHER, {"item": "minecraft:flint@0", "what": "minecraft:gravel", "seconds": 15, "batch": 8}]))
        self.play(fake, s, lambda: any("a worn tool" in j["goal"] for j in fake.all.values()), hours=0.2)

    def test_no_worn_pickaxe_is_taken_along(self):
        """No more is asked of a wooden pickaxe than it still breaks, and one all but worn out is none."""
        kind, stone = "minecraft:wooden_pickaxe", {"item": "minecraft:cobblestone@0", "what": "minecraft:stone", "seconds": 1, "batch": 64, "tools": ["minecraft:wooden_pickaxe"]}

        def sent(chest):
            fake = Fake(1, chest)
            self.goal(fake, {"minecraft:cobblestone@0": 64})
            self.sched(fake, self.world(levels={}, gather=[*GATHER, stone])).tick()
            return [j["args"] for j in fake.all.values() if j.get("routine") == "gather" and j["args"]["what"] == "minecraft:stone"]
        self.assertFalse(sent({kind + "@50": 1}))
        a, = sent({kind + "@50": 1, kind + "@19": 1, kind + "@30": 1})
        self.assertEqual((30, {kind: kind + "@19"}, {kind: [kind + "@50"]}), (a["count"], a["fresh"], a["worn"]))

    def test_a_worn_pickaxe_is_mended_when_its_owner_is_free(self):
        fake = Fake(1, {"minecraft:flint@0": 2})
        agents = fake.do_agents

        def worn():
            a = agents()
            a["agents"][0]["inventory"][-1].update(label="Flint Pickaxe", tool={"HarvestLevel": 0, "TotalDurability": 113, "Damage": 105})
            return a
        fake.do_agents = worn
        s = self.sched(fake, self.world(levels={}, machines={"tool station": {"at": [[1, 64, 1]]}}))
        for _ in range(20):
            fake.now += 5
            fake.work()
            s.tick()
        # (Once, though it did not help.)
        self.assertEqual([["fetch", "mend"]], [[o["order"] for o in j["args"]["orders"]] for j in fake.all.values() if j.get("routine") == "rounds"])

    def test_chests_that_are_being_put_up_are_room(self):
        fake = Fake(4)
        store = fake.do_store
        fake.do_store = lambda **q: {**store(**q), "freeSlots": 0}
        self.goal(fake, {"ore:logWood": 20})
        s = self.sched(fake, self.world(levels={}))
        s.tick()
        self.assertFalse([j for j in fake.all.values() if j.get("routine") == "gather"])
        fake("job", goal="more chests", status="taken", who="Body00", routine="more_chests", args={"count": 2}, data={"extra": "room"})
        s.tick()
        self.assertTrue([j for j in fake.all.values() if j.get("routine") == "gather"])

    def test_the_first_chests_come_before_all_that_is_crafted(self):
        """One chest, full, and little flint: till two more stand nobody crafts, nobody tries to put things away over and over, and all have work."""
        fake = Fake(8, {**{"gt:junk@%d" % i: 1 for i in range(24)}, "minecraft:log@0": 40, "minecraft:flint@0": 13, "gt:hammer@0": 1})
        store, room, tries = fake.do_store, [1], []
        fake.do_store = lambda **q: {**store(**q), "freeSlots": room[0]}
        for n in fake.names[:2]:
            fake.carried[n]["minecraft:log@2"] = 3

        def chests(body, run, a):
            if run["phase"] == 0:
                return run.update(phase=1, until=fake.now + 105)
            room[0] = 54
            fake.end(body)

        def rounds(body, run, a):
            if room[0] > 1:
                return fake.end(body)
            tries.append(body)
            had = Counter(fake.carried[body])
            fake.end(body, "full: no room in the chests about for 1 of the 1 things")
            fake.chest.subtract(had)
            fake.carried[body] = had
        fake.at_more_chests, fake.at_rounds = chests, rounds
        self.goal(fake, {"ore:plankWood": 64, "minecraft:stick@0": 32, "ore:logWood": 200})
        fake("job", goal="Two more chests", routine="more_chests", args={"count": 2}, data={"milestone": "chest_room", "urgency": 1})
        s = self.sched(fake, self.world(levels={}))
        for _ in range(100):
            s.tick()
            fake.now += 1
            fake.work()
            self.assertFalse(room[0] == 1 and any(l[2] == "craft" for l in fake.log), fake.log)
        self.assertEqual(8, len(fake.runs), fake.runs)
        self.assertLessEqual(len(tries), 4)
        self.play(fake, s, lambda: any(l[2] == "craft" for l in fake.log), 600)

    def test_first_chests_that_nobody_can_make_hold_nobody_up_for_long(self):
        """Open and never taken, or stopped and opened again and again: after five minutes the others craft all the same."""
        for how in ("open", "stopped"):
            fake = Fake(4, {"minecraft:log@0": 40, "minecraft:flint@0": 13})
            store = fake.do_store
            fake.do_store = lambda **q: {**store(**q), "freeSlots": 30}
            id = fake("job", goal="Two more chests", routine="more_chests", args={"count": 2}, data={"urgency": 1})["job"]["id"]
            fake.at_more_chests = lambda body, run, a: None
            self.goal(fake, {"ore:plankWood": 16})
            s = self.sched(fake, self.world(levels={}))
            if how == "open":
                assign = s.assign
                s.assign = lambda look, j, *a, **k: False if j["id"] == id else assign(look, j, *a, **k)
            crafted = None
            for i in range(80):
                s.tick()
                fake.now += 5
                fake.work()
                if how == "stopped" and i % 10 == 9:
                    for body, run in list(fake.runs.items()):
                        if fake.all[id]["status"] == "taken" and run.get("job") == id:
                            fake.stop(body, "")
                    fake.do_job(id=id, status="open")
                if crafted is None and any(l[2] == "craft" for l in fake.log):
                    crafted = 5 * i
            self.assertIsNotNone(crafted, how)
            self.assertTrue(290 <= crafted <= 330, (how, crafted))

    def test_who_is_shut_in_gets_no_more_jobs(self):
        """On a block over a cave every order fails at once: that is no try of the job, and he is left out, tried now and then."""
        for words in "no way to the block at 9 9 9, even breaking through (3 cells looked at)", "he is in the water of a field, and nothing is broken there: no way to its bank at [1, 63, 2]: no way":
            with self.subTest(words):
                fake = Fake(3)
                fake.pos = {n: [i, 64, 0] for i, n in enumerate(fake.names)}
                out, gather = [False], fake.at_gather

                def at_gather(body, run, a):
                    if body == "Body00" and not out[0]:
                        return fake.end(body, "unreachable: " + words)
                    gather(body, run, a)
                fake.at_gather = at_gather
                self.goal(fake, {"ore:logWood": 900})
                s = self.sched(fake, self.world(levels={}))
                told = lambda: [j for j in fake.all.values() if data(j).get("shut in")]
                begun = fake.now
                while fake.now < begun + 1200:
                    fake.now += 2
                    fake.work()
                    s.tick()
                self.assertIn(sum(l[1:3] == ("Body00", "FAILED") for l in fake.log), range(3, 7))
                self.assertEqual([("director", "blocked")], [(j["team"], j["status"]) for j in told()])
                self.assertIn("0 64 0", told()[0]["goal"])
                self.assertFalse([j for j in fake.all.values() if j.get("routine") == "gather" and (j["status"] == "blocked" or data(j)["tries"])])
                # (A scheduler begun anew knows it from the board, and closes that job too.)
                s = self.sched(fake, s.world)
                s.tick()
                self.assertEqual(["Body00"], list(s.shut))
                out[0] = True
                while fake.now < begun + 2400:
                    fake.now += 2
                    fake.work()
                    s.tick()
                self.assertEqual(["done"], [j["status"] for j in told()])
                self.assertFalse(s.shut)

    def test_full_chests_stop_the_digging(self):
        fake, world = Fake(16), self.world(levels={"ore:logWood": 5000})
        store, slots = fake.do_store, lambda: sum(-(-n // 64) for n in fake.chest.values())
        fake.do_store = lambda **q: {**store(**q), "freeSlots": max(0, 54 - slots())}
        fake.at_more_chests = lambda body, run, a: fake.end(body, "unreachable: no place for it")
        s = self.sched(fake, world)
        for _ in range(400):
            fake.now += 5
            fake.work()
            s.tick()
        self.assertLessEqual(slots(), 37)       # (a third is kept free, of so few)
        self.assertEqual(1, sum(data(j).get("extra") == "room" for j in fake.all.values()))

    def test_the_first_minutes(self):
        """An empty chest, empty hands: a furnace and stone tools, the chests for the stock after them."""
        from pretend_start import play
        for bodies in 6, 16:
            took = []
            for seed in range(9):
                seconds, land, _ = play(bodies, seed)
                took.append(seconds or 9999)
                self.assertFalse([l for l in land.log if l[2] == "craft" and l[3].endswith("Chest")])
            self.assertLess(sorted(took)[4], 190)

    def test_who_is_long_over_his_time_gets_help(self):
        fake = Fake(3)
        id = self.goal(fake, {"ore:logWood": 2})
        s = self.sched(fake, self.world(levels={}))
        s.tick()
        first, = fake.runs
        fake.runs[first]["until"] = fake.now + 5000
        for _ in range(100):
            fake.now += 2
            s.tick()
            fake.work()
        self.assertEqual("done", fake.all[id]["status"])
        self.assertEqual(2, sum(l[2] == "gather" for l in fake.log))

    def test_who_stands_still_with_a_few_pieces_gets_help_too(self):
        """His own long standing must not count as the pace of the thing, or his time would never be over."""
        fake = Fake(3)

        def stuck(body, run, a):
            if body != fake.stuck:
                fake.carried[body]["minecraft:cobblestone@0"] += a["count"]
                return fake.end(body)
            if not run.get("n"):
                run["n"] = 1
                fake.carried[body]["minecraft:cobblestone@0"] += 1
        fake.at_gather, fake.stuck = stuck, None
        self.goal(fake, {"minecraft:cobblestone@0": 8})
        s = self.sched(fake, self.world())
        s.tick()
        fake.stuck = next(iter(fake.runs))
        # (The one that he has is still counted on.)
        self.play(fake, s, lambda: fake.chest["minecraft:cobblestone@0"] >= 7, hours=1)

    def test_a_slow_machine_is_waited_for(self):
        """Short of steam it takes longer than told: nobody gives it up after three looks, and nobody makes it all again."""
        fake = Fake(3, {"minecraft:iron_ingot@0": 8, "minecraft:coal@0": 32})
        fake.breaks["collect"] = ["time: not done yet"] * 5
        id = self.goal(fake, {"gt:steel@0": 4})
        self.play(fake, self.sched(fake, self.world(levels={})), lambda: fake.all[id]["status"] == "done")
        self.assertEqual(1, sum(l[2] == "machine" for l in fake.log))

    def test_what_was_fed_by_and_by_is_fetched_when_it_is_done(self):
        """Whoever feeds a machine on steam goes when the last is in: most is done by then, and he says how long the rest takes. What
        nobody says anything of, a coke oven's, takes all of its time from then on."""
        for says in 25, 400, None:
            fake, world = Fake(1), self.world(levels={}, machines={"primitiveblastfurnace": {"at": [[9, 64, 0]]}})
            s = self.sched(fake, world)
            s.rules()
            j = fake("job", goal="Make 4 steel", routine="machine", args={}, data={"step": "x", "for": [], "makes": {"gt:steel@0": 4}, "machine": "primitiveblastfurnace", "at": [9, 64, 0], "phase": "load", "wait": 360, "rank": 1})["job"]
            fake("job", id=j["id"], status="taken", who="Body00")
            fake("job", id=j["id"], status="done")
            fake.left = {j["id"]: says} if says else {}
            tick = fake.do_time()["tick"]
            s.settle(s.jobs())
            c = next(k for k in fake.all.values() if data(k).get("phase") == "collect")
            self.assertAlmostEqual(20 * (says or 360), data(c)["ready"] - tick, delta=40)

    def test_a_steam_machine_gets_no_more_than_ten_minutes_of_the_boiler(self):
        """Sixty rounds of bronze in one lot would have kept somebody standing there for an hour and a half."""
        for steam, runs in (12800, 5), (0, 9):
            fake = Fake(3, {"gt:copper@0": 27, "gt:tin@0": 9})
            self.goal(fake, {"gt:bronze@0": 36})
            s = self.sched(fake, self.world(levels={}, machines={"alloysmelter": {"at": [[9, 64, 9]]}}))
            s.rules()
            s.book.add_recipe({"out": {"gt:bronze@0": 4}, "in": {"gt:copper@0": 3, "gt:tin@0": 1}, "at": "alloysmelter", "ticks": 400, "steam": steam})
            s.tick()
            j = next(j for j in fake.all.values() if j.get("routine") == "machine")
            self.assertEqual({"gt:copper@0": 3 * runs, "gt:tin@0": runs}, {p["what"]: p["count"] for p in j["args"]["put"]})
            # (All but the last tankful is worked off by the time he goes.)
            self.assertEqual((not steam, None if steam else 180), (j["args"]["leave"], data(j).get("wait")))

    def test_a_bender_is_used_only_while_it_has_power(self):
        """One ingot a plate in the bender, two by hand; lots no larger than the steam that is there; and by hand while the fire is out."""
        for off, at, runs in (False, "machine", 12), (True, "craft", None):
            with self.subTest(off=off):
                fake = Fake(3, {"minecraft:iron_ingot@0": 80, "gt:hammer@0": 2})
                self.goal(fake, {"gt:plate@32": 30})
                s = self.sched(fake, self.world(levels={}, machines={"metalbender": {"at": [[9, 64, 9]], "off": off}}))
                s.rules()
                s.book.add_recipe({"out": {"gt:plate@32": 1}, "in": {"minecraft:iron_ingot@0": 1}, "at": "metalbender", "ticks": 56, "batch": 12})
                s.book.add_recipe({"out": {"gt:plate@32": 1}, "in": {"minecraft:iron_ingot@0": 2}, "tools": ["ore:craftingToolHardHammer"], "at": "hand"})
                s.tick()
                j = next(j for j in fake.all.values() if j.get("routine") in ("machine", "craft"))
                self.assertEqual(at, j["routine"])
                if runs:
                    self.assertEqual([{"what": "minecraft:iron_ingot@0", "count": runs}], [{k: p[k] for k in ("what", "count")} for p in j["args"]["put"]])

    def test_the_power_goes_and_comes_back(self):
        """Switched off, the plates are made by hand; switched on, in the bender again: its place was not forgotten."""
        fake = Fake(3, {"minecraft:iron_ingot@0": 80, "gt:hammer@0": 2})
        id = self.goal(fake, {"gt:plate@32": 30})
        world = self.world(levels={}, machines={"metalbender": {"at": [[9, 64, 9]], "off": True}})
        s = self.sched(fake, world)
        s.rules()
        s.book.add_recipe({"out": {"gt:plate@32": 1}, "in": {"minecraft:iron_ingot@0": 1}, "at": "metalbender", "ticks": 56, "batch": 12})
        s.book.add_recipe({"out": {"gt:plate@32": 1}, "in": {"minecraft:iron_ingot@0": 2}, "tools": ["ore:craftingToolHardHammer"], "at": "hand"})
        self.assertNotIn("metalbender", s.machines(types.SimpleNamespace(config=world.config()), "Body00")[0])
        self.assertEqual([[9, 64, 9]], s.machines(types.SimpleNamespace(config=world.config()), "Body00")[1]["metalbender"])
        self.play(fake, s, lambda: fake.all[id]["status"] == "done")
        self.assertEqual([], self.failures(fake))
        self.assertNotIn("machine", [j.get("routine") for j in fake.all.values()])

    def test_what_only_the_bender_makes_waits_for_its_power(self):
        fake = Fake(3, {"minecraft:iron_ingot@0": 80})
        id = self.goal(fake, {"gt:plate@32": 30})
        world = self.world(levels={}, machines={"metalbender": {"at": [[9, 64, 9]], "off": True}})
        s = self.sched(fake, world)
        s.rules()
        s.book.add_recipe({"out": {"gt:plate@32": 1}, "in": {"minecraft:iron_ingot@0": 1}, "at": "metalbender", "ticks": 56, "batch": 12})
        for _ in range(20):
            fake.now += 5
            s.tick()
        self.assertIn("metalbender", fake.all[id]["note"])
        world.change(lambda f: f["machines"]["metalbender"].update(off=False))
        self.assertEqual([], [j for j in fake.all.values() if j.get("routine") == "machine"])
        for _ in range(20):
            fake.now += 5
            s.tick()
        # (The pretend one makes nothing but steel: that somebody is sent to it is enough.)
        self.assertEqual([[9, 64, 9]], [j["args"]["at"] for j in fake.all.values() if j.get("routine") == "machine"][:1])

    def test_a_pin_to_either_of_two_machines(self):
        """The hammer while the bender has no power, the bender when it has: never by hand, which takes twice the metal."""
        for off, at in (False, "metalbender"), (True, "hammer"):
            with self.subTest(off=off):
                fake = Fake(3, {"minecraft:iron_ingot@0": 40, "gt:hammer@0": 2})
                self.goal(fake, {"gt:sheet@0": 8})
                s = self.sched(fake, self.world(levels={}, pins={"gt:sheet@0": "hammer|metalbender"}, machines={"metalbender": {"at": [[9, 64, 9]], "off": off}, "hammer": {"at": [[7, 64, 9]]}}))
                s.rules()
                for r in ({"in": {"minecraft:iron_ingot@0": 2}, "tools": ["ore:craftingToolHardHammer"], "at": "hand"}, {"in": {"minecraft:iron_ingot@0": 1}, "at": "metalbender", "ticks": 56, "batch": 12},
                          {"out": {"gt:sheet@0": 2}, "in": {"minecraft:iron_ingot@0": 3}, "at": "hammer", "ticks": 112, "steam": 3584}):
                    s.book.add_recipe({"out": {"gt:sheet@0": 1}, **r})
                s.tick()
                self.assertEqual([at], [j["args"].get("machine") for j in fake.all.values() if j.get("routine") in ("machine", "craft")])

    def test_a_machine_that_somebody_was_sent_to_by_hand_is_left_to_him(self):
        """Gypsum was brought to the macerator in which another ground iron sands, by a job that the director had posted."""
        one, two = [9, 64, 9], [19, 64, 9]
        for where, at, status, gets in (("the only one", [one], "taken", None), ("another stands", [one, two], "taken", two), ("he is done", [one], "done", one),
                                        ("nobody is at it yet", [one], "open", one), ("some other place", [two], "taken", two)):
            with self.subTest(where):
                fake = Fake(3, {"gt:copper@0": 3, "gt:tin@0": 1})
                hand = fake("job", goal="machine", routine="machine", args={"machine": "alloysmelter", "at": one, "put": [{"what": "gt:sand@0", "count": 12}], "store": BASE}, data={"after": ["j999"]})["job"]["id"]
                if status != "open":
                    fake("job", id=hand, status="taken", who="Zoe")
                    fake("job", id=hand, status=status)
                self.goal(fake, {"gt:bronze@0": 4})
                s = self.sched(fake, self.world(levels={}, machines={"alloysmelter": {"at": at}}))
                s.rules()
                s.book.add_recipe({"out": {"gt:bronze@0": 4}, "in": {"gt:copper@0": 3, "gt:tin@0": 1}, "at": "alloysmelter", "ticks": 400})
                s.tick()
                mine = [j["args"]["at"] for i, j in fake.all.items() if i != hand and j.get("routine") == "machine"]
                self.assertEqual([gets] if gets else [], mine)
                if not gets:
                    # (Once he is done, it is loaded.)
                    fake("job", id=hand, status="done")
                    fake.now += 60
                    s.tick()
                    self.assertEqual([one], [j["args"]["at"] for i, j in fake.all.items() if i != hand and j.get("routine") == "machine"])

    def test_a_machine_does_not_stay_with_somebody_who_is_gone(self):
        """Whatever ends a job posted by hand, others come to the machine again: it fails, or nobody is at it any more."""
        one = [9, 64, 9]
        for end in "blocked", "dropped", "open", "he is gone", "he is at nothing":
            with self.subTest(end):
                fake = Fake(3, {"gt:copper@0": 3, "gt:tin@0": 1})
                who = "Zoe" if end != "he is at nothing" else "Body02"
                hand = fake("job", goal="machine", routine="machine", args={"machine": "alloysmelter", "at": one, "store": BASE}, data={"after": ["j999"]})["job"]["id"]
                fake("job", id=hand, status="taken", who=who)
                self.goal(fake, {"gt:bronze@0": 4})
                s = self.sched(fake, self.world(levels={}, machines={"alloysmelter": {"at": [one]}}))
                s.rules()
                s.book.add_recipe({"out": {"gt:bronze@0": 4}, "in": {"gt:copper@0": 3, "gt:tin@0": 1}, "at": "alloysmelter", "ticks": 400})
                loads = lambda: [j for i, j in fake.all.items() if i != hand and j.get("routine") == "machine"]
                s.tick()
                self.assertEqual([], loads())
                if not end.startswith("he"):
                    fake("job", id=hand, status=end, note="other: it is broken")
                fake.now += 90
                for _ in range(3):
                    s.tick()
                self.assertEqual(1, len(loads()))

    def collecting(self, fake, at, n=8, machine="furnace", makes="minecraft:coal@1", **more):
        """A job to bring what a machine has made, as the scheduler posts it."""
        return fake("job", goal="Collect", routine="collect", args={"what": makes, "count": n, "from": at, "store": BASE}, status=more.pop("status", "open"), note=more.pop("note", None),
                    data={"step": "collect x", "phase": "collect", "machine": machine, "at": at, "makes": {makes: n}, "takes": {}, "tools": [], "ready": more.pop("ready", 1e12), "tries": 0, **more})["job"]["id"]

    def test_who_is_to_empty_a_machine_that_was_loaded_again_is_not_needed(self):
        """Seventeen such jobs stood on the board, and what they were to bring was counted as on its way."""
        fake = Fake(2, {})
        jobs = []
        for at, of in ([9, 64, 9], "j901"), ([19, 64, 9], "j901"), ([9, 64, 9], "j902"), ([9, 64, 9], "j902"):
            jobs.append(self.collecting(fake, at, of=of))
            fake.now += 60
        self.sched(fake).tick()
        # (Two who share the last load are both needed.)
        self.assertEqual(["dropped", "open", "open", "open"], [fake.all[i]["status"] for i in jobs])

    def test_what_was_brought_of_a_load_is_not_sent_for_again(self):
        fake = Fake(2, {})
        id = self.collecting(fake, [9, 64, 9], 14, "cokeoven", status="blocked", note="time: 6 of 14 minecraft:coal@1 were done after 120 s")
        self.sched(fake).tick()
        j = fake.all[id]
        self.assertEqual(("open", 8, {"minecraft:coal@1": 8}, 1), (j["status"], j["args"]["count"], data(j)["makes"], data(j)["tries"]))

    def test_what_was_made_before_a_craft_broke_off_is_not_made_again(self):
        """54 steel rods were asked for by hand, a file broke after 43, and the next try made 54 more."""
        ROD, BAR, FILE = "gt:rod@1", "gt:bar@1", "ore:craftingToolFile"
        for note, count, bars in (("tool: 43 of 54 were made: cannot make 11 gt:rod@1 from what is carried: missing 1 ore:craftingToolFile", 11, 11),
                                  ("tool: cannot make 54 gt:rod@1 from what is carried: missing 1 ore:craftingToolFile", 54, 54)):
            fake = Fake(0, {BAR: 200, FILE: 1})
            args = {"what": ROD, "count": 54, "store": [0, 64, 0], "parts": {BAR: 54, FILE: 1}}
            id = fake.do_job(goal="54 rods", routine="craft", status="blocked", note=note, args=args, data={"needs": {BAR: 54}, "urgency": 1.0})["job"]["id"]
            self.sched(fake).tick()
            j = fake.all[id]
            self.assertEqual(("open", count, {BAR: bars, FILE: 1}, {BAR: bars}), (j["status"], j["args"]["count"], j["args"]["parts"], data(j)["needs"]))

    def test_what_nobody_got_out_is_made_anew(self):
        """Counted as on its way for hours, so nobody lit the furnaces again."""
        note = "time: 0 of 8 minecraft:coal@1 were done after 120 s"
        for machine, was in ("furnace", "dropped"), ("cokeoven", "open"):
            fake = Fake(3, {"minecraft:log@0": 30, "minecraft:coal@0": 8})
            id = self.collecting(fake, [9, 64, 9], 8, machine, status="blocked", note=note, tries=2)
            self.goal(fake, {"minecraft:coal@1": 8})
            self.sched(fake).tick()
            self.assertEqual(was, fake.all[id]["status"])
            self.assertTrue([j for j in fake.all.values() if j.get("routine") == "smelt"], machine)

    def test_what_is_stuck_in_a_machine_is_not_counted_on(self):
        fake = Fake(3, {"minecraft:iron_ingot@0": 8, "minecraft:coal@0": 32})
        fake.blast.append([19, 64, 0])
        fake.breaks["collect"] = ["other: its door is walled up"]
        id = self.goal(fake, {"gt:steel@0": 2})
        self.play(fake, self.sched(fake, self.world(levels={})), lambda: fake.all[id]["status"] == "done")

    def test_what_is_laid_by_is_not_drawn_on_by_who_waits(self):
        """Sixty-four planks to lay by, and a chest that will use some: nobody is free to make it, for many rounds."""
        fake = Fake(1, {"minecraft:planks@0": 16})
        lay = self.goal(fake, {"ore:plankWood": 64}, lay=True)
        self.goal(fake, {"minecraft:chest@0": 2}, after=[lay])
        fake.do_job(goal="Something of a team's own", routine="rounds", args={}, status="taken", who="Body00", data={"needs": {}})
        fake.runs["Body00"] = {"job": "j3", "until": fake.now + 1e6, "phase": 0}
        s = self.sched(fake, self.world(levels={}))
        for _ in range(6):
            fake.now += 2
            s.tick()
        self.assertEqual(64, data(fake.all[lay])["needs"]["ore:plankWood"])
        self.assertNotEqual("done", fake.all[lay]["status"])

    def lossy(self, fake, lose):
        """The answer to the first post that `lose` holds for is lost, though it was carried out."""
        do, lost = fake.do_job, []

        def job(**q):
            a = do(**q)
            if not lost and lose(q):
                lost.append(q)
                return {"ok": False, "error": "timed out"}
            return a
        fake.do_job = job
        return lost

    def rounds(self, fake, s, done, most=3000):
        for _ in range(most):
            fake.now += 2
            fake.work()
            try:
                s.tick()
            except Down:
                pass
            if done():
                return
        self.fail("never done")

    def test_a_lost_answer_does_not_double_what_comes_after(self):
        fake = Fake(3, {"minecraft:iron_ingot@0": 8, "minecraft:coal@0": 32})
        lost = self.lossy(fake, lambda q: "id" not in q and (q.get("data") or {}).get("phase") == "collect")
        id = self.goal(fake, {"gt:steel@0": 2})
        self.rounds(fake, self.sched(fake, self.world(levels={})), lambda: fake.all[id]["status"] == "done")
        self.assertTrue(lost)
        self.assertEqual(1, sum(j.get("routine") == "collect" for j in fake.all.values()))

        fake = Fake(2)
        fake.do_job(goal="Water the field", routine="rounds", args={}, data={"every": 100})
        lost = self.lossy(fake, lambda q: "id" not in q and (q.get("data") or {}).get("every"))
        self.rounds(fake, self.sched(fake, self.world(levels={})), lambda: sum(j["status"] == "done" for j in fake.all.values()) == 4)
        self.assertTrue(lost)
        self.assertLessEqual(sum(j["status"] in ("open", "taken") for j in fake.all.values()), 1)

    def test_who_left_since_the_look_blocks_nothing(self):
        fake = Fake(2, {"minecraft:log@0": 4})
        start = fake.start

        def gone(body, job):
            if body == "Body00":
                fake.names = ["Body01"]
                return {"ok": False, "kind": "args", "error": "no agent Body00 in the world"}
            return start(body, job)
        fake.start = gone
        id = self.goal(fake, {"minecraft:planks@0": 8})
        s = self.sched(fake, self.world(levels={}))
        self.play(fake, s, lambda: fake.all[id]["status"] == "done")
        self.assertEqual([], [j for j in fake.all.values() if j["status"] == "blocked"])

    def test_a_dropped_milestone_can_be_put_up_again(self):
        fake, world = Fake(3), self.world(levels={})
        s, kind = self.sched(fake, world), Book().load_route(self.ROUTE)
        one, two = milestones(s, self.ROUTE, kind, "director", ["one", "two"])
        fake.do_job(id=one["id"], status="dropped")
        s.tick()
        self.assertEqual([], world.config()["reached"])
        self.assertEqual(["one"], [data(j)["milestone"] for j in milestones(s, self.ROUTE, kind, "director", ["one", "two"])])

    def test_a_dropped_way_to_a_milestone_can_be_put_up_again(self):
        fake, world = Fake(3), self.world(levels={})
        s, kind = self.sched(fake, world), Book().load_route(self.ROUTE)
        first = next(j for j in milestones(s, self.ROUTE, kind) if data(j)["milestone"] == "three first")
        self.assertEqual([], milestones(s, self.ROUTE, kind))
        fake.do_job(id=first["id"], status="dropped")
        self.assertEqual(["three first"], [data(j)["milestone"] for j in milestones(s, self.ROUTE, kind)])
        for j in list(fake.all.values()):
            if data(j)["milestone"] == "three" or data(j)["milestone"] == "three first" and j["status"] == "open":
                fake.do_job(id=j["id"], status="done" if data(j)["milestone"] == "three" else "dropped")
        self.assertEqual([], milestones(s, self.ROUTE, kind))

    def test_what_nobody_has_seen_is_tried_by_one(self):
        """What is laid in for the stock and may not be about: one goes for it, then scouts, not one after another."""
        fake = Fake(12)
        fake.unseen = {"minecraft:iron_ore"}
        s = self.sched(fake, self.world(levels={"minecraft:iron_ore@0": 64}, gather=[{"item": "minecraft:iron_ore@0", "what": "minecraft:iron_ore", "seconds": 10}]))
        for _ in range(100):
            fake.now += 2
            fake.work()
            s.tick()
        self.assertEqual(1, sum(l[2] == "gather" for l in fake.log))

    def test_a_route_broken_off_is_gone_on_with(self):
        """Between what opens the way to a milestone and the milestone itself."""
        fake, world = Fake(3), self.world(levels={})
        s, kind = self.sched(fake, world), Book().load_route(self.ROUTE)
        self.assertTrue(self.lossy(fake, lambda q: q["goal"] == "the way there") == [])
        with self.assertRaises(Down):
            milestones(s, self.ROUTE, kind)
        milestones(s, self.ROUTE, kind)
        self.assertEqual({"one", "two", "three first", "three"}, {data(j)["milestone"] for j in fake.all.values()})
        self.assertEqual(4, len(fake.all))

    def test_each_is_called_off_once(self):
        """He puts away what he has first, and is told no more than once meanwhile."""
        fake, told = Fake(2), []
        fake.stop = lambda body, why: told.append(body)
        s = self.sched(fake, self.world(levels={"minecraft:cobblestone@0": 500}))
        s.tick()
        for want in range(3):
            self.goal(fake, {"minecraft:log@0": 40 * (want + 1)})
        for _ in range(5):
            fake.now += 2
            s.tick()
        self.assertEqual(sorted(set(told)), sorted(told))
        self.assertTrue(told)

    ROUTE = {"items": {"box": {"id": "minecraft:chest@0"}, "rod": {"id": "minecraft:stick@0"}, "kiln": {"id": "minecraft:planks@0"}},
             "machines": {"primitiveblastfurnace": {"item": "kiln"}},
             "milestones": [{"id": "one", "needs": {"box": 1}, "stock": True, "after": []}, {"id": "two", "needs": {"kiln": 1}, "keep": {"kiln": 1}, "after": ["one"]},
                            {"id": "three", "needs": {"rod": 2}, "after": ["two"], "first": {"name": "the way there", "needs": {}, "gives": {"nether": 1}}}]}

    def test_teams_post_the_route_at_once(self):
        """Each its own milestones, in any order; each once; and each to its team."""
        fake, world, errors = Fake(6), self.world(), []

        def post(team, only):
            try:
                milestones(self.sched(fake, world), self.ROUTE, Book().load_route(self.ROUTE), team, only)
            except BaseException as e:
                errors.append(e)
        with world.lock():
            threads = [threading.Thread(target=post, args=a) for a in ((None, ["three"]), ("engineering", ["two"]), (None, ["one"]), (None, ["one", "two", "three"]), (None, None))]
            for t in threads:
                t.start()
        for t in threads:
            t.join()
        self.assertEqual([], errors)
        team = {data(j)["milestone"]: j["team"] for j in fake.all.values()}
        self.assertEqual((4, 4), (len(team), len(fake.all)))
        self.assertEqual(("production", "building"), (team["one"], team["three first"]))
        self.assertIn(team["two"], ("engineering", "building"))

    def test_a_milestone_waits_for_one_not_posted_yet_and_is_not_posted_twice(self):
        fake, world = Fake(4), self.world()
        s = self.sched(fake, world)
        two = milestones(s, self.ROUTE, Book().load_route(self.ROUTE), None, ["two"])[0]["id"]
        for _ in range(30):
            fake.now += 5
            fake.work()
            s.tick()
        self.assertEqual("open", fake.all[two]["status"])
        milestones(s, self.ROUTE, Book().load_route(self.ROUTE), None, ["one"])
        self.play(fake, s, lambda: "release" in (fake.all[two].get("note") or ""))
        fake.all = {i: j for i, j in fake.all.items() if j["status"] not in ("done", "dropped")}      # (the board forgets)
        self.assertEqual(["the way there", "three"], [j["goal"] for j in milestones(s, self.ROUTE, Book().load_route(self.ROUTE))])
        s.tick()
        self.assertIn("release", fake.all[two]["note"])

    def test_a_claimed_job_is_followed_up_and_goes_back_to_its_team(self):
        fake, world = Fake(4), self.world()
        fake.unseen, fake.where = {"minecraft:iron_ore"}, {"minecraft:iron_ore": "south"}
        id = fake("job", goal="dig", team="engineering", routine="gather", args={"what": "minecraft:iron_ore", "count": 2}, data={})["job"]["id"]
        s = self.sched(fake, world)
        self.play(fake, s, lambda: fake.all[id]["status"] == "blocked" and fake.all[id]["team"] == "scouting")
        fake("job", id=id, data={**data(fake.all[id]), "claim": "smith"})
        self.play(fake, s, lambda: fake.all[id]["status"] == "done")
        self.assertEqual("engineering", fake.all[id]["team"])

    def test_what_a_builder_is_to_use_is_kept_for_him(self):
        fake = Fake(4, {"minecraft:planks@0": 8})
        fake.at_build = lambda body, run, a: None
        fake("job", goal="build", team="building", routine="build", args={}, data={"needs": {"minecraft:planks@0": 8}})
        s = self.sched(fake)
        s.tick()
        self.goal(fake, {"minecraft:stick@0": 4})
        fake.now += 5
        s.tick()
        self.assertFalse([l for l in fake.log if l[2] == "craft"])

    def test_not_every_bucket_is_filled(self):
        """A craft that takes a full bucket and an empty one, with only full ones left and with only empty ones."""
        CRAFTS.append(("gt:mud@0", 1, {"minecraft:water_bucket@0": 1, "minecraft:bucket@0": 1}, 0))
        CRAFTS.append(("minecraft:bucket@0", 1, {"ore:ingotIron": 3}, 0))
        NAMES.update({"gt:mud@0": "Mud", "minecraft:bucket@0": "Bucket", "minecraft:water_bucket@0": "Water Bucket"})
        self.addCleanup(lambda: [CRAFTS.pop(), CRAFTS.pop()] + [NAMES.pop(k) for k in ("gt:mud@0", "minecraft:bucket@0", "minecraft:water_bucket@0")])
        for had in ({"minecraft:water_bucket@0": 6, "minecraft:iron_ingot@0": 64}, {"minecraft:bucket@0": 6, "minecraft:iron_ingot@0": 64}):
            fake = Fake(4, had)

            def rounds(body, run, a, fake=fake):
                fetch = next(o for o in a["orders"] if o["order"] == "fetch")["take"][0]
                self.assertEqual(0, fake.fetch(body, fetch["what"], fetch["count"]))
                fake.carried[body] = Counter({"minecraft:water_bucket@0": fetch["count"]})
                fake.end(body)
            fake.at_rounds = rounds
            id = self.goal(fake, {"gt:mud@0": 6})
            with tempfile.TemporaryDirectory() as tmp:
                world = World(tmp)
                world.change(lambda c: c.update(base=BASE, levels={}, gather=GATHER))
                self.play(fake, self.sched(fake, world), lambda: fake.all[id]["status"] == "done", hours=1)

    def test_come_back_later(self):
        fake = Fake(2)
        fake("job", goal="harvest", routine="rounds", args={}, data={"every": 600})
        self.play(fake, self.sched(fake), lambda: len(fake.log) == 3)
        times = [l[0] for l in fake.log]
        self.assertGreaterEqual(min(b - a for a, b in zip(times, times[1:])), 600)

    def test_who_says_so_is_sent_later_and_at_once_for_a_load(self):
        fake = Fake(2)
        s, says = self.sched(fake, self.world(levels={})), {}
        s.runner.done_in = lambda body, job, key="done_in": says.get(key)
        args = {"at": [144, 69, 323], "machines": [[144, 69, 325], [145, 69, 325]]}
        fake("job", goal="boiler", routine="rounds", args=args, data={"every": 300})
        self.play(fake, s, lambda: len(fake.log) == 2)
        self.assertLess(fake.log[1][0] - fake.log[0][0], 600)
        says["again_in"] = 3600
        self.play(fake, s, lambda: len(fake.log) == 4)
        self.assertGreaterEqual(fake.log[3][0] - fake.log[2][0], 3600)
        until, n = fake.now + 600, len(fake.log)
        self.play(fake, s, lambda: fake.now > until)
        self.assertEqual(n, len(fake.log))
        # (One of another machine changes nothing; one of its own brings him at once.)
        for at, more in ([1, 2, 3], 0), ([145, 69, 325], 1):
            fake("job", goal="load", args={"at": at, "put": [{"what": "x", "count": 1}]}, status="taken", who="somebody")
            until = fake.now + 200
            self.play(fake, s, lambda: fake.now > until)
            self.assertEqual(n + more, sum(l[2] == "rounds" for l in fake.log))

    def test_no_way_is_told_and_mended(self):
        fake, world = Fake(4), self.world(gather=[])
        id, s = self.goal(fake, {"minecraft:iron_ingot@0": 1}), self.sched(fake, world)
        self.play(fake, s, lambda: fake.all[id]["status"] == "blocked")
        self.assertIn("Iron Ore", fake.all[id]["note"])
        world.change(lambda c: c.update(gather=GATHER))
        self.play(fake, s, lambda: fake.all[id]["status"] == "done")

    def test_a_plan_beside_the_scheduler_asks_for_no_recipe(self):
        fake, world = Fake(3), self.world()
        self.goal(fake, {"gt:hull@0": 1})
        s, asked, recipes = self.sched(fake, world), [], fake.do_recipes
        fake.do_recipes = lambda **q: asked.append(q["what"]) or recipes(**q)
        s.aside = True
        path = os.path.join(world.dir, "recipes.json")
        self.assertTrue(s.think(s.look()).reading)      # (Nothing is kept yet: it says so.)
        s.book.save(0)
        self.assertFalse(asked or os.path.exists(path))
        s = self.sched(fake, world)
        whole = s.think(s.look())
        s.book.save(0)
        self.assertTrue(asked)
        asked.clear()
        s, was = self.sched(fake, world), os.path.getmtime(path)
        s.aside = True
        plan = s.think(s.look())
        s.book.save(0)
        self.assertEqual(sorted(whole.steps), sorted(plan.steps))
        self.assertFalse(asked or plan.reading or os.path.getmtime(path) != was)

    def test_a_body_that_is_busy_after_all_when_it_is_to_put_things_away(self):
        """The round goes on: it broke off there, once in the game."""
        fake = Fake(3)
        fake.carried["Body01"]["minecraft:planks@0"] = 8
        s = self.sched(fake)
        start = s.runner.start
        s.runner.start = lambda body, id: {"ok": False, "kind": "busy"} if fake.all[id].get("routine") in ("stow", "rounds") else start(body, id)
        self.goal(fake, {"minecraft:chest@0": 1})
        s.tick()
        self.assertTrue(any(j.get("routine") in ("stow", "rounds") for j in fake.all.values()))

    def test_what_a_free_body_carries_is_put_away(self):
        fake = Fake(3)
        fake.carried["Body01"]["minecraft:planks@0"] = 8
        id = self.goal(fake, {"minecraft:chest@0": 1})
        self.play(fake, self.sched(fake), lambda: fake.all[id]["status"] == "done")
        self.assertEqual({"rounds", "craft"}, {l[2] for l in fake.log})

    def test_only_what_mines_has_a_level(self):
        """An iron hatchet reads level 3: who carries it breaks no ore with it."""
        fake, agents = Fake(3), Fake.do_agents

        def do_agents():
            a = agents(fake)
            for b, more in zip(a["agents"], ("hatchet", "hammer", "shovel")):
                b["inventory"].append({"id": "TConstruct:" + more, "meta": 0, "count": 1, "slot": 9, "label": more, "tool": {"HarvestLevel": 3}})
            return a
        fake.do_agents = do_agents
        s = self.sched(fake, self.world(levels={})).look()
        self.assertEqual({"Body00": 1, "Body01": 3, "Body02": 1}, s.level)
        self.assertEqual([3, 1, 1], [s.machines["pick level %d" % n] for n in (1, 2, 3)])

    def test_the_pickaxes_made_for_all_go_in_the_chests(self):
        """Who made them and found no room has them in hand: he keeps one, and one that has learnt something is not touched."""
        fake, agents, store = Fake(2), Fake.do_agents, Fake.do_store
        level, room = {"Body00": 0, "Body01": 1}, {"freeSlots": 0}

        def do_agents():
            a = agents(fake)
            for b in a["agents"]:
                b["inventory"][-1].update(count=3, tool={"HarvestLevel": level[b["name"]]})
            return a
        fake.do_agents, fake.do_store = do_agents, lambda **q: {**store(fake, **q), **room}
        s = self.sched(fake, self.world(levels={}))
        s.tick()
        self.assertFalse([j for j in fake.all.values() if j.get("routine") == "rounds"])
        room["freeSlots"] = 40
        fake.now += 5
        s.tick()
        job, = [j for j in fake.all.values() if j.get("routine") == "rounds"]
        self.assertEqual(("Body00", ["stow", "fetch"], 1), (job["who"], [o["order"] for o in job["args"]["orders"]], job["args"]["orders"][1]["count"]))

    def test_all_busy_after_all_when_things_are_put_away(self):
        """The runner says that he is at something: he was the last one free, and the round goes on."""
        fake = Fake(1)
        fake.carried["Body00"]["minecraft:planks@0"] = 8
        self.goal(fake, {"minecraft:chest@0": 1})
        s = self.sched(fake)
        s.runner.start = lambda *a: {"ok": False, "kind": "busy", "error": "at something"}
        s.tick()
        self.assertEqual(["open"], [j["status"] for j in fake.all.values() if (j.get("data") or {}).get("step") == "stow Body00"])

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


class AvoidTest(unittest.TestCase):
    """One closed area is opened again, and the others are shut all the while."""
    def test_one_area_is_opened(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as d:
            def ask(*a):
                r = subprocess.run([sys.executable, "-m", "scheduler", "--port", "1", "--dir", d, "avoid", *map(str, a)], cwd=root, capture_output=True, text=True)
                return r.returncode, r.stdout + r.stderr
            def shut():
                with open(os.path.join(d, "scheduler.json"), encoding="utf-8") as f:
                    return json.load(f)["avoid"]
            pit, water, wood = [270, 262, 287, 281], [-80, 498, -52, 512], [195, 354, 214, 363]
            for b in (pit, water, wood):
                self.assertEqual(0, ask(*b)[0])
            self.assertEqual(0, ask(214, 363, 195, 354, "--off")[0])        # (the corners any way round, as when it was given)
            self.assertEqual([pit, water], shut())
            for wrong in ([195, 354, 214, 363], [270, 262, 287, 280]):      # gone already, and not quite the one
                self.assertNotEqual(0, ask(*wrong, "--off")[0])
            self.assertNotEqual(0, ask("--off")[0])
            self.assertNotEqual(0, ask(*pit, "--off", "--clear")[0])
            self.assertEqual([pit, water], shut())
            self.assertEqual(0, ask(*water, "--off")[0])
            self.assertEqual([pit], shut())


if __name__ == "__main__":
    unittest.main()
