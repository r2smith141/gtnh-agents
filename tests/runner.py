#!/usr/bin/env python3
"""The runner and its routines against the stand-in for the mod (fakemod.py): no server is wanted. A few seconds."""
import asyncio
import pathlib
import shutil
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from fakemod import ORES, RECIPES, World, match  # noqa: E402
from gtnh import Broken, Line, classify, lacks  # noqa: E402
from gtnh.ground import Ground  # noqa: E402
from gtnh.runner import Runner  # noqa: E402

failed = []
PORT = 25710


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"   got: {str(got)[:700]}"), flush=True)
    if not ok:
        failed.append(what)


def words():
    w = "cannot make 1 gregtech:gt.metatool.01@24 from what is carried: missing 2 Flint [minecraft:flint@0], 5 ore:stone (Stone [minecraft:stone@0] or 18 more)"
    check("what a craft lacks is read", lacks(w) == {"minecraft:flint@0": 2, "ore:stone": 5}, lacks(w))
    w = "cannot make 118 Clay Dust [a:b@1] from what is carried: missing 118 ore:craftingToolMortar (Flint Mortar [gregtech:gt.metatool.01@24] or 80 more)"
    check("  a tool is lacking once, however often it is wanted", lacks(w) == {"ore:craftingToolMortar": 1}, lacks(w))
    w = "cannot make 1 T:B@10 from what is carried: missing 2 ore:fenceWood (Eucalyptus Fence [Natura:Natura.fence] or 19 more), 3 Water Bucket [minecraft:water_bucket@0]"
    check("  with an ore first", lacks(w) == {"ore:fenceWood": 2, "minecraft:water_bucket@0": 3}, lacks(w))
    for kind, said in {
        "tool": "no more dreamcraft:ZincGravelOre has been seen within 32 blocks that could be got (1 could not: nothing carried gets the drops of dreamcraft:ZincGravelOre (it wants a pickaxe of level 1))",
        "unseen": "no more minecraft:log@0 has been seen within 24 blocks", "missing": "no minecraft:dirt is carried", "busy": "busy: goto (stop it first)", "died": "died",
        "unreachable": "ended at order 3 of 4 (goto): stuck on the way to 186.0 64.0 378.0: could not walk to 185 62 390", "args": "at must be 2 numbers",
        "time": "no oak found within 512 blocks of 1 2 (out of time)", "full": "no room in the chests about for 3 of the 9 things (1 chests)", "other": "the server did not break it"}.items():
        check(f"'{said[:50]}' is {kind}", classify(said) == kind, classify(said))


async def grounds():
    """Where something may be put up: '#' is wall, 'D' a door, 'F' a machine, '.' free ground, 'x' the cell asked about."""
    for what, rows, house, fine in (
            ("open ground", ("...", ".x.", "..."), 0, True), ("a wall behind", ("###", ".x.", "..."), 0, True), ("a room's corner", ("###", "#x.", "#.."), 0, True),
            ("a dead end", ("###", "#x.", "###"), 0, True), ("a passage", ("###", ".x.", "###"), 0, False), ("its bend", ("###", "#x.", "#.#"), 0, False),
            ("where three meet", ("###", ".x.", "#.#"), 0, False), ("before a door", ("#D#", ".x.", "..."), 0, False), ("before a machine", ("#F#", ".x.", "..."), 0, False),
            ("in somebody's house", ("...", ".x.", "..."), 1, False), ("in the house the store is in", ("...", ".x.", "..."), 2, True)):
        def block(at):
            c = rows[at[2]][at[0]] if at[1] in (64, 65) and 0 <= at[0] < 3 and 0 <= at[2] < 3 else "#" if at[1] == 63 else "."
            return {"seen": True, "air": c in ".x", "id": {"#": "minecraft:planks", "D": "minecraft:wooden_door", "F": "minecraft:furnace"}.get(c, "minecraft:air"), **({"tile": "furnace"} if c == "F" else {})}

        class Body:
            async def block(self, at):
                return block(at)

            async def order(self, order, near, radius):
                return {"built": [{"box": [0, 60, 0, 2 if house == 1 else 9, 70, 2]}] if house else []}
        got = await Ground(Body(), [5, 64, 1]).fits(1, 64, 1)
        check(f"ground: {what}: {'free' if fine else 'left'}", got is fine, got)


async def crowded_store(w, line, go):
    """The start in the pack: one chest, 13 flint, tables and chests that take flint, and neighbours who pick up what others drop."""
    was, blocks, craft, at_once, chest = dict(RECIPES), dict(w.blocks), w.do_craft, w.at_once, dict(w.chest)
    TABLE, FLINT, CHEST = "minecraft:crafting_table@0", "minecraft:flint@0", "minecraft:chest@0"
    RECIPES.update({TABLE: (1, {"minecraft:log@0": 2, FLINT: 2}), CHEST: (1, {"minecraft:log@0": 4, "minecraft:planks@0": 4, FLINT: 1}),
                    "minecraft:furnace@0": (1, {"minecraft:cobblestone@0": 6, FLINT: 3})})
    big, stolen = (CHEST, "minecraft:furnace@0"), []

    async def do_craft(a, q):
        kind = q["what"] if "@" in q["what"] else q["what"] + "@0"
        if kind == "minecraft:planks@0" and not w.has(a["carries"], "ore:logWood"):
            return {"ok": False, "error": "cannot make planks from what is carried: missing 1 Giant Log [chisel:giant_log@0]"}
        need = RECIPES.get(kind, (1, {}))[1]
        if kind in big and all(a["carries"].get(k, 0) >= n for k, n in need.items()) and TABLE not in [v for k, v in w.blocks.items() if abs(k[0] - a["pos"][0]) <= 12 and abs(k[2] - a["pos"][2]) <= 12]:
            # (Put down for this once, and broken again to take it along: whoever stands near has it.)
            if not a["carries"].get(TABLE):
                made = await craft(a, {**q, "what": TABLE, "count": 1})
                if not made.get("made"):
                    return made
            w.shift(a["carries"], {}, TABLE, 1)
            stolen.append(kind)
        return await craft(a, q)

    def orders(order, q):
        r = at_once(order, q)
        if order == "recipes" and q.get("what") in (*big, *(b[:-2] for b in big)):
            for c in r["crafting"]:
                c["table"] = True
        return r
    w.do_craft, w.at_once = do_craft, orders
    for k in [k for k, v in w.blocks.items() if v in (CHEST, TABLE)]:
        del w.blocks[k]
    for x in range(-6, 7):
        for z in range(-6, 7):
            w.blocks[(x, 63, z)] = "minecraft:planks@0"
    try:
        for a in w.agents.values():
            a["carries"].clear()
        w.chest = {"minecraft:log@0": 40, "minecraft:cobblestone@0": 64, FLINT: 13}
        # Before any table stands, one puts up the chests, and two more come to craft beside it.
        jobs = [await line.order("start", body=b, routine=r, args={"store": [0, 64, 0], **a}) for b, r, a in (
            ("Ada", "more_chests", {"count": 2}), ("Bram", "craft", {"what": "minecraft:furnace", "count": 1, "parts": {"minecraft:cobblestone@0": 6, FLINT: 3}}),
            ("Cleo", "craft", {"what": "minecraft:furnace", "count": 1}))]
        ends = [await line.order("wait", run=r["run"], seconds=30) for r in jobs]
        stand = [v for v in w.blocks.values()]
        check("a crowded store: two chests and two furnaces, though others take what is dropped", all(r["state"] == "done" for r in ends) and stand.count(CHEST) == 2 and w.chest.get("minecraft:furnace@0") == 2, ends)
        check("  at one crafting table, which stays, and no flint lost", stand.count(TABLE) == 1 and not stolen and w.chest.get(FLINT) == 13 - 2 - 2 - 6 and not any(w.has(a["carries"], TABLE) for a in w.agents.values()), (stolen, w.chest))
        w.chest = {"minecraft:log@0": 5}
        r = await go("Bram", "craft", what="minecraft:planks@0", count=18, store=[0, 64, 0], parts={"minecraft:log@0": 9})
        check("planks: as many as there are logs left for", r["state"] == "done" and r["result"]["made"] == 10 and w.chest == {"minecraft:planks@0": 10}, (r, w.chest))
        r = await go("Bram", "craft", what="minecraft:planks@0", count=18, store=[0, 64, 0], parts={"minecraft:log@0": 9})
        check("  and with none left it is told so, and nobody looks for a giant's log", r["state"] == "failed" and r["kind"] == "missing" and r["lacks"] == {"minecraft:log@0": 9}, r)
    finally:
        RECIPES.clear()
        RECIPES.update(was)
        w.blocks, w.do_craft, w.at_once, w.chest = blocks, craft, at_once, chest


async def worn_and_sorted(w, line, go):
    """A mortar that breaks in the middle of a job, and a machine whose one slot takes logs of one sort."""
    was, ores, craft, tend, at_once, chest = dict(RECIPES), dict(ORES), w.do_craft, w.do_tend, w.at_once, dict(w.chest)
    CLAY, DUST, MORTAR = "minecraft:clay_ball@0", "gregtech:gt.metaitem.01@1805", "gregtech:gt.metatool.01@24"
    KIND, OAK, BIRCH = "ore:craftingToolMortar", "minecraft:log@0", "minecraft:log@2"
    ORES[KIND] = ("gregtech:gt.metatool.01",)
    RECIPES[DUST] = (1, {CLAY: 1})
    uses, slot = [32], {}

    async def do_craft(a, q):
        if q["what"] != DUST:
            return await craft(a, q)
        n = min(q["count"], uses[0]) if a["carries"].get(MORTAR) else 0
        if n:
            await craft(a, {**q, "count": n})
            uses[0] -= n
            if not uses[0]:
                w.shift(a["carries"], {}, MORTAR, 1)
                uses[0] = 32
        left = q["count"] - n
        return {"made": n, "gained": {DUST: n}} if not left else {"ok": False, "error": f"cannot make {left} {DUST} from what is carried: missing {left} {KIND} (Flint Mortar [{MORTAR}] or 80 more)"}

    async def do_tend(a, q):
        await w.walk(a, q["at"])
        put, short, took = {}, [], {}
        for t in q.get("take", ()):
            for k in [k for k in slot if "what" not in t or match(t["what"], k)]:
                took |= w.shift(slot, a["carries"], k, t["count"])
        for p in q.get("put", ()):
            kind = next((k for k in slot if slot[k]), None) or next((k for k in a["carries"] if match(p["what"], k)), None)
            n = min(p["count"], 64 - sum(slot.values()), a["carries"].get(kind, 0)) if kind and match(p["what"], kind) else 0
            if n:
                put |= w.shift(a["carries"], slot, kind, n)
            if n < p["count"]:
                short.append(f"put {n} of {p['count']} {p['what']}")
        return {"took": took, "put": put, "short": short, "holds": [{"slot": 0, "id": k.split("@")[0], "meta": int(k.split("@")[1]), "count": n} for k, n in slot.items() if n]}

    oven = {}

    def orders(order, q):
        if order == "items":
            return {"items": [{"kind": k, "label": k} for k in (OAK, BIRCH)]}
        if order == "block" and q.get("machine") and oven:
            return {"seen": True, "id": "gregtech:gt.blockmachines", "meta": 0, "air": False, "gregtech": dict(oven)}
        return at_once(order, q)
    w.do_craft, w.do_tend, w.at_once = do_craft, do_tend, orders
    try:
        COAL = "minecraft:coal@1"
        for a_ in w.agents.values():
            a_["carries"].clear()
        w.chest, slot[COAL] = {}, 13
        oven.update(isActive=False, mMaxProgresstime=0)
        r = await go("Ada", "collect", what=COAL, count=16, from_=[4, 64, 0], store=[0, 64, 0])
        check("an oven that has given all it had is no failure", r["state"] == "done" and r["result"]["got"] == 13 and r["result"].get("empty") and w.chest == {COAL: 13}, (r, w.chest))
        oven.update(isActive=True, mMaxProgresstime=1800)
        r = await go("Ada", "collect", what=COAL, count=16, from_=[4, 64, 0], store=[0, 64, 0], wait=3)
        check("one that is at work is not empty, though nothing lies in it", r["state"] == "failed" and r["kind"] == "time" and r["why"].startswith("0 of 16"), r)
        slot[COAL], slot[OAK] = 3, 9
        oven.update(isActive=False, mMaxProgresstime=0)
        r = await go("Ada", "collect", what=COAL, count=16, from_=[4, 64, 0], store=[0, 64, 0], wait=3)
        check("nor is one that has something to burn", r["state"] == "failed" and r["why"].startswith("3 of 16"), r)
        slot.clear()
        oven.clear()
        w.agents["Ada"]["carries"].clear()
        parts = {CLAY: 118, KIND: 1}
        w.chest = {CLAY: 118, MORTAR: 1}
        r = await go("Ada", "craft", what=DUST, count=118, store=[0, 64, 0], parts=parts)
        check("a mortar breaks after 32 of 118: those are made, and the rest is brought back", r["state"] == "done" and r["result"]["made"] == 32 and w.chest == {CLAY: 86, DUST: 32}, (r, w.chest))
        w.chest = {CLAY: 40, MORTAR: 2}
        r = await go("Ada", "craft", what=DUST, count=40, store=[0, 64, 0], parts={CLAY: 40, KIND: 1})
        check("  with another in the chests he goes on, and makes no more than was asked", r["state"] == "done" and r["result"]["made"] == 40 and w.chest == {DUST: 40, MORTAR: 1}, (r, w.chest))
        w.chest = {CLAY: 40}
        r = await go("Ada", "craft", what=DUST, count=40, store=[0, 64, 0], parts={CLAY: 40, KIND: 1})
        check("  with none at all one is missing, not forty", r["state"] == "failed" and r["lacks"] == {KIND: 1} and w.chest == {CLAY: 40}, (r, w.chest))
        load = dict(at=[4, 64, 0], machine="cokeoven", store=[0, 64, 0], leave=True)
        w.chest = {OAK: 17, BIRCH: 70}
        r = await go("Ada", "machine", put=[{"what": "ore:logWood", "count": 64}], **load)
        check("a coke oven is loaded with logs of one sort", r["state"] == "done" and slot == {BIRCH: 64} and w.chest == {OAK: 17, BIRCH: 6}, (r, slot, w.chest))
        w.chest = {OAK: 17, BIRCH: 47}
        slot.clear()
        r = await go("Ada", "machine", put=[{"what": "ore:logWood", "count": 64}], **load)
        check("  with too few of any one it says so, and nothing goes in", r["state"] == "failed" and r["kind"] == "missing" and not slot and w.chest == {OAK: 17, BIRCH: 47}, (r, slot, w.chest))
        w.chest, slot[OAK] = {OAK: 64}, 17
        r = await go("Ada", "machine", put=[{"what": OAK, "count": 64}], **load)
        check("  what lay in it already counts, and what is over goes back", r["state"] == "done" and slot == {OAK: 64} and w.chest == {OAK: 17}, (r, slot, w.chest))
    finally:
        for now, old in (RECIPES, was), (ORES, ores):
            now.clear()
            now.update(old)
        w.do_craft, w.do_tend, w.at_once, w.chest = craft, tend, at_once, chest


async def side_by_side(w, line):
    """Four with pickaxes to be levelled at once, in a world where what is broken drops, and no block goes down where somebody stands."""
    blocks, chest, seen, breaks, places = dict(w.blocks), dict(w.chest), set(w.seen), w.do_break, w.do_place
    mine, was = {}, {n: (dict(a["carries"]), a["pos"], a["food"]) for n, a in w.agents.items()}
    homes = w.homes
    lying, refused, took, cells = [], [], [], {}

    async def do_place(a, q):
        at = tuple(q["at"])
        for b in w.agents.values():
            if b is not a and (int(b["pos"][0] // 1), int(b["pos"][2] // 1)) == (at[0], at[2]):
                refused.append((a["name"], b["name"]))
                await w.spend(1)
                return {"ok": False, "error": f"the block did not go down at {at} (something in the way, or the place is protected)"}
        cells[a["name"]] = at
        return await places(a, q)

    async def do_break(a, q):
        at = tuple(q["at"])
        if at not in w.blocks:
            return {"ok": False, "error": f"nothing to break at {at}"}
        await w.walk(a, (at[0] + 1, 64, at[2]))
        w.blocks.pop(at)
        mine[a["name"]] = mine.get(a["name"], 0) + 1
        lying.append(at)
        await w.spend(1)
        while near := [d for d in lying if max(abs(d[0] - at[0]), abs(d[2] - at[2])) <= 4]:
            await w.walk(a, near[0])
            if near[0] in lying:
                lying.remove(near[0])
                took.append((a["name"], near[0] == at))
                a["carries"]["minecraft:cobblestone@0"] = a["carries"].get("minecraft:cobblestone@0", 0) + 1
        return {}
    once = w.at_once

    def at_once(order, q):
        r = once(order, q)
        if order == "state":
            r["inventory"] = [{"id": "TConstruct:pickaxe", "meta": 0, "count": 1, "slot": 0, "tool": {"HarvestLevel": int(mine.get(q["name"], 0) >= 40), "TotalDurability": 113, "Damage": 0}}]
        return r
    w.at_once, w.do_place, w.do_break, w.homes = at_once, do_place, do_break, []
    try:
        w.blocks.clear()
        w.blocks.update({(x, 63, z): "minecraft:planks@0" for x in range(-26, 27) for z in range(-26, 27)})
        w.chest = {"minecraft:cobblestone@0": 64, "minecraft:flint@0": 8}
        for a in w.agents.values():
            a.update(carries={}, pos=[0.5, 64.0, 2.5], food=20)
        runs = [await line.order("start", body=b, routine="level_pick", args={"store": [0, 64, 0]}) for b in ("Ada", "Bram", "Cleo", "Dov")]
        ends = [await line.order("wait", run=r["run"], seconds=60) for r in runs]
        check("level_pick: four side by side, at least 8 blocks apart", all(r["state"] == "done" for r in ends) and len(cells) == 4 and all(max(abs(c[0] - d[0]), abs(c[2] - d[2])) >= 8 for c in cells.values() for d in cells.values() if c != d), (cells, ends))
        check("  none stands in another's place, nor takes another's stone", not refused and len(took) >= 160 and all(own for _, own in took), (refused, [t for t in took if not t[1]]))
        # The home has grown over all that is near, and beside it is a lake: farther out, on dry ground.
        mine.clear()
        cells.clear()
        w.homes, near = [[-26, 60, -26, 26, 68, 26]], dict(w.blocks)
        w.blocks.update({(x, 63, z): "minecraft:planks@0" if x == 30 else "minecraft:water@0" for x in range(30, 36) for z in range(-6, 7)})
        w.blocks.update({(x, 63, z): "minecraft:planks@0" for x in range(-46, -36) for z in range(-6, 7)})
        w.chest["minecraft:cobblestone@0"] = 64
        run = await line.order("start", body="Ada", routine="level_pick", args={"store": [0, 64, 0]})
        r = await line.order("wait", run=run["run"], seconds=60)
        c = cells.get("Ada") or [0, 0, 0]
        check("  where the home is large and a lake is by it, farther out on dry ground", r["state"] == "done" and -46 <= c[0] <= -37, (c, r))
        w.homes = []
        w.blocks.clear()
        w.blocks.update(near)
        # Somebody stands in the place for a while, and goes on.
        mine.clear()
        cells.clear()
        refused.clear()
        for b in ("Bram", "Cleo", "Dov"):
            w.agents[b]["pos"] = [40.0, 64.0, 40.0]
        run = await line.order("start", body="Ada", routine="level_pick", args={"store": [0, 64, 0]})
        while not cells:
            await asyncio.sleep(0.005)
        at = cells["Ada"]
        w.agents["Bram"]["pos"] = [at[0] + 0.5, 64.0, at[2] + 0.5]
        while not refused:
            await asyncio.sleep(0.005)
        w.agents["Bram"]["pos"] = [40.0, 64.0, 40.0]
        r = await line.order("wait", run=run["run"], seconds=60)
        check("  where somebody stood in the way it goes on in the same place", r["state"] == "done" and cells["Ada"] == at and refused, (r, at, cells, refused))
    finally:
        w.blocks.clear()
        w.blocks.update(blocks)
        w.seen.clear()
        w.seen.update(seen)
        w.at_once, w.do_place, w.do_break, w.chest = once, places, breaks, chest
        w.homes = homes
        for n, (carries, pos, food) in was.items():
            w.agents[n].update(carries=carries, pos=pos, food=food)


async def main():
    words()
    await grounds()
    here = pathlib.Path(tempfile.mkdtemp(prefix="routines-"))
    shutil.copytree(ROOT / "scripts" / "routines", here, dirs_exist_ok=True)
    (here / "sit.py").write_text("async def run(body, n=1):\n    import asyncio\n    await asyncio.sleep(600)\n")
    (here / "bad.py").write_text("async def run(body):\n    return 1 / 0\n")
    (here / "hog.py").write_text("async def run(body):\n    while True: pass\n")
    (here / "live.py").write_text("async def run(body):\n    return {'v': 1}\n")
    scout = (here / "scout.py").read_text(encoding="utf-8")
    (here / "scout.py").write_text(scout.replace("LOOK = 2", "LOOK = 0.02"), encoding="utf-8")
    w = World(speed=200)
    for n in ("Ada", "Bram", "Cleo", "Dov"):
        w.spawn(n)
    mod = await w.serve(PORT)
    runner = Runner(PORT, routines=here)
    runner.STUCK, runner.LOOK, runner.HOG, runner.REVIVE = 2, 0.2, 2, 1
    runner.aside.look = lambda bodies: None     # (tests/aside.py; here it would be in the way of what is counted.)
    w.order_job = lambda **q: w.at_once("job", q)["job"]["id"]
    old = w.order_job(goal="left over", routine="gather", args={}, who="Ada")
    ready = asyncio.Event()
    whole = asyncio.create_task(runner.serve(ready))
    await ready.wait()
    while not runner.line:
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.3)
    line = await Line.open(PORT + 2000)
    told = []
    line.hear(told.append)

    async def go(body, routine, seconds=20, job=None, **args):
        r = await line.order("start", body=body, routine=routine, args=args, job=job)
        return await line.order("wait", run=r["run"], seconds=seconds) if r["ok"] else r

    check("a job a dead runner had begun is open again", w.jobs[old]["status"] == "open", w.jobs[old])
    try:
        await Runner(PORT).serve()
        check("a second runner does not start", False)
    except OSError:
        check("a second runner does not start", True)
    r, wr = await asyncio.open_connection("127.0.0.1", PORT + 2000)
    wr.write(b"POST /start HTTP/1.1\r\n\r\n")
    check("what says no hello is cut off", await r.read() == b"")

    r = await go("Ada", "gather", what="ore:logWood", count=8, store=[0, 64, 0])
    check("gather, and into the store", r["state"] == "done" and r["result"]["got"] == 8 and w.chest.get("minecraft:log@0") == 8, r)
    # (Who goes for logs has blocks to climb with, if the store can spare them.)
    check("  with blocks to climb with", w.agents["Ada"]["carries"] == {"minecraft:cobblestone@0": 8} and w.chest["minecraft:cobblestone@0"] == 56, (w.chest, w.agents["Ada"]))
    w.chest["minecraft:cobblestone@0"] += w.agents["Ada"]["carries"].pop("minecraft:cobblestone@0", 0)
    r = await go("Ada", "craft", what="minecraft:chest", count=1, store=[0, 64, 0])
    check("craft by way of what the store holds only the raw stuff for", r["state"] == "done" and w.chest.get("minecraft:chest@0") == 1 and w.chest["minecraft:log@0"] == 4, (r, w.chest))
    del w.chest["minecraft:chest@0"]
    r = await go("Ada", "craft", what="minecraft:chest", count=2, store=[0, 64, 0])
    check("a craft the store cannot feed says the raw stuff it lacks", r["state"] == "failed" and r["kind"] == "missing" and r["lacks"] == {"minecraft:log@0": 4}, r)
    check("  and what was taken for it is back", w.chest["minecraft:log@0"] == 4 and not w.agents["Ada"]["carries"], (w.chest, w.agents["Ada"]))
    r = await go("Ada", "craft", what="minecraft:planks", count=8, store=[0, 64, 0])
    check("craft from the store and back", r["state"] == "done" and w.chest.get("minecraft:planks@0") == 8 and "minecraft:log@0" not in w.chest and not w.agents["Ada"]["carries"], (r, w.chest))
    w.chest["minecraft:coal@0"] = 4
    r = await go("Ada", "smelt", what="minecraft:cobblestone", count=8, store=[0, 64, 0])
    check("smelt and wait", r["state"] == "done" and w.chest.get("minecraft:stone@0") == 8, r)
    r = await go("Ada", "smelt", what="minecraft:cobblestone", count=8, store=[0, 64, 0], leave=True)
    check("smelt and leave", r["state"] == "done" and r["result"]["ready_in"] == 85, r)
    r = await go("Bram", "collect", what="minecraft:stone", count=8, from_=[2, 64, 0], store=[0, 64, 0], **{})
    w.chest["glass_dust@0"] = 2
    glass = dict(at=[9, 64, 9], put=[{"what": "glass_dust@0", "count": 2}], store=[0, 64, 0], leave=True, steam=21600)
    w.steam, w.boils = 3000, 3000
    s = await go("Bram", "machine", **glass)
    check("machine: loaded once there is steam for all of it", s["state"] == "done" and 2 * w.steam >= 21600 and not w.chest.get("glass_dust@0"), (s, w.steam))
    w.smeltery.clear()
    check("collect by another", r["state"] == "done" and w.chest["minecraft:stone@0"] == 16, r)
    before = time.monotonic()
    r = await go("Bram", "collect", what="minecraft:stone", count=8, from_=[2, 64, 0], store=[0, 64, 0])
    check("collect from a furnace that is empty is over at once", r["state"] == "done" and r["result"].get("empty") and r["result"]["got"] == 0 and time.monotonic() - before < 10, r)
    r = await go("Bram", "gather", what="ore:logWood", count=1, store=[0, 64, 0], tools=["axe@0"])
    check("gather: no tool for it", r["state"] == "failed" and r["kind"] == "missing" and r["lacks"] == {"axe@0": 1}, r)
    w.chest["axe@0"] = 1
    began = len(w.log)      # (By the run itself, not by the last dozen orders: a slower machine looks after him more often in between.)
    r = await go("Bram", "gather", what="ore:logWood", count=1, store=[0, 64, 0], tools=["axe@0"])
    check("gather: the tool fetched, and brought back", r["state"] == "done" and w.chest.get("axe@0") == 1 and ("fetch" in [o for o, _ in w.log[began:]]), (r, w.chest, [o for o, _ in w.log[began:]]))
    del w.chest["axe@0"]
    w.chest.update({"minecraft:axe@50": 1, "minecraft:axe@7": 1})
    w.agents["Bram"]["carries"]["minecraft:axe@55"] = 1
    began = len(w.log)
    r = await go("Bram", "gather", what="ore:logWood", count=1, store=[0, 64, 0], tools=["minecraft:axe"], worn={"minecraft:axe": ["minecraft:axe@50", "minecraft:axe@55"]}, fresh={"minecraft:axe": "minecraft:axe@7"})
    check("gather: a worn tool in the hand counts for none, and the fresh one is fetched", r["state"] == "done" and ["minecraft:axe@7"] in [[t["what"] for t in q["take"]] for o, q in w.log[began:] if o == "fetch"], (r, w.log[began:]))
    w.agents["Bram"]["carries"].clear()
    for k in [k for k in w.chest if "axe" in k]:
        del w.chest[k]
    w.chest.update({"minecraft:iron_ingot@0": 5, "cast@0": 1})
    casting = dict(what="head@0", metal="minecraft:iron_ingot", count=2, mb=288, into="casting table", cast="cast@0", at=[6, 64, 0], store=[0, 64, 0])
    r = await go("Bram", "cast", **casting)
    check("cast: poured, the head and the cast in the store", r["state"] == "done" and r["result"]["made"] == 1 and w.chest.get("head@0") == 1 and w.chest.get("cast@0") == 1 and w.chest["minecraft:iron_ingot@0"] == 3, (r, w.chest))
    w.molten.append(["iron.molten", 144])
    r = await go("Bram", "cast", **casting)
    check("cast: what is molten already is used first", r["state"] == "done" and w.chest["minecraft:iron_ingot@0"] == 2, (r, w.chest))
    w.molten[:] = [["tin.molten", 144]]
    r = await go("Bram", "cast", **casting)
    check("cast: another metal lying lowest is told, and nothing taken", r["state"] == "failed" and "tin.molten" in r["why"] and w.chest["minecraft:iron_ingot@0"] == 2, (r, w.chest))
    w.molten.clear()
    r = await go("Bram", "cast", **{**casting, "at": [30, 64, 0]})
    check("cast: no faucet there", r["state"] == "failed" and r["kind"] == "missing" and "faucet" in r["why"], r)
    w.fuel = False
    r = await go("Bram", "cast", **casting)
    check("cast: no lava, and nothing is begun", r["state"] == "failed" and r["kind"] == "missing" and "lava" in r["why"] and w.chest["minecraft:iron_ingot@0"] == 2 and w.chest["cast@0"] == 1, (r, w.chest))
    r = await go("Bram", "haul", take=[{"what": "minecraft:cobblestone", "count": 40}], **{"from": [0, 64, 0], "to": [0, 64, 0]})
    check("haul", r["state"] == "done" and r["result"]["moved"] == {"minecraft:cobblestone": 40}, r)
    r = await go("Bram", "haul", take=[{"what": "minecraft:dirt", "count": 4}], **{"from": [0, 64, 0], "to": [0, 64, 0]})
    check("haul says what is not there", r["state"] == "failed" and r["kind"] == "missing" and r["lacks"] == {"minecraft:dirt": 4}, r)
    r = await go("Bram", "ensure", items={"minecraft:chest": 1}, store=[0, 64, 0])
    check("ensure: a chest out of what the store has", r["state"] == "done" and w.agents["Bram"]["carries"].get("minecraft:chest@0") == 1, r)
    r = await go("Bram", "ensure", items={"minecraft:chest": 3}, store=[0, 64, 0])
    check("ensure: the logs for it gathered too", r["state"] == "done" and w.agents["Bram"]["carries"].get("minecraft:chest@0") == 3, r)
    w.deaf = True
    r = await go("Bram", "ensure", items={"minecraft:stick": 4}, store=[0, 64, 0])
    check("ensure: says that the recipes could not be read", r["state"] == "failed" and "recipes" in r["why"], r)
    w.deaf = False  # (And the next time it reads them.)
    r = await go("Bram", "ensure", items={"minecraft:stick": 4}, store=[0, 64, 0])
    check("ensure: of two ways the one that can be gone here, not the first", r["state"] == "done" and w.agents["Bram"]["carries"].get("minecraft:stick@0") == 4, r)
    r = await go("Bram", "ensure", items={"gregtech:gt.metatool.01@24": 1}, store=[0, 64, 0])
    check("ensure: says the raw thing it is short of", r.get("kind") == "missing" and r["lacks"] == {"minecraft:flint@0": 2}, r)
    r = await go("Bram", "bring_home", store=[0, 64, 0], keep=["minecraft:chest"])
    check("bring_home keeps what it is told to", r["state"] == "done" and list(w.agents["Bram"]["carries"]) == ["minecraft:chest@0"], (r, w.agents["Bram"]))
    r = await go("Bram", "build", box=[5, 64, 5, 7, 65, 7], kind="minecraft:cobblestone", but=[[6, 64, 5], [6, 65, 5]], store=[0, 64, 0])
    check("build walls with a doorway", r["state"] == "done" and r["result"]["placed"] == 14, r)
    r = await go("Bram", "build", box=[5, 64, 5, 7, 65, 7], kind="minecraft:cobblestone")
    check("the same again goes on where it ended", r["kind"] == "missing" and r["result"] == {} or r["result"].get("stood") == 14, r)
    r = await go("Cleo", "gather", what="ore:logWood", count=30, scout=512, radius=96)
    check("gather goes looking when it sees no more", r["state"] == "done" and r["result"]["got"] == 30 and w.agents["Cleo"]["pos"][0] > 200, r)
    a, b = await asyncio.gather(go("Cleo", "scout", 75, what="minecraft:gravel", far=256), go("Dov", "scout", 75, what="minecraft:gravel", far=256))
    cells = [tuple(c) for c in runner.memory["looked"]["minecraft:gravel"]]
    check("two scouts look nowhere twice, and say unseen", a.get("kind") == b.get("kind") == "unseen" and len(cells) == len(set(cells)) > 25 and a["result"]["looked"] and b["result"]["looked"], (a, b, len(cells)))
    # (A place with fewer than he is told to find is passed over, and told of when there is none better.)
    w.agents["Dov"]["pos"] = [0.5, 64.0, 0.5]
    runner.memory["looked"].pop("minecraft:gravel")
    w.blocks[(20, 64, 20)] = "minecraft:gravel@0"
    w.seen.add((20, 64, 20))
    r = await go("Dov", "scout", 75, what="minecraft:gravel", far=256, least=2)
    check("a scout looks on past too small a find, and tells of it at last", r["state"] == "done" and r["result"]["found"] == {"minecraft:gravel": [20, 64, 20]} and r["result"]["many"] == {"minecraft:gravel": 1} and r["result"]["looked"] > 5, r)
    runner.memory["looked"].pop("minecraft:gravel")
    w.agents["Dov"]["pos"] = [0.5, 64.0, 0.5]
    r = await go("Dov", "scout", 75, what="minecraft:gravel", far=256)
    check("and stops at it if one is enough", r["state"] == "done" and r["result"]["looked"] == 0, r)
    del w.blocks[(20, 64, 20)]
    w.seen.discard((20, 64, 20))
    r = await go("Dov", "gather", what="ore:logWood", count=99)
    check("without scouting it says unseen, and what it got", r["state"] == "failed" and r["kind"] in ("unseen",), r)

    # Many at once, and one body once.
    t = time.monotonic()
    a, b = await asyncio.gather(line.order("start", body="Ada", routine="sit"), line.order("start", body="Ada", routine="sit"))
    check("two who ask for one body: one gets it", a["ok"] != b["ok"] and (a if not a["ok"] else b)["kind"] == "busy", (a, b))
    r = await line.order("stop", body="Ada")
    check("stop", r["state"] == "stopped", r)
    j = w.order_job(goal="logs", routine="sit", args={"n": 2})
    a, b = await asyncio.gather(line.order("start", body="Ada", job=j), line.order("start", body="Bram", job=j))
    check("two bodies for one job: one gets it", a["ok"] != b["ok"] and (a if not a["ok"] else b)["kind"] == "expect", (a, b))
    r = await line.order("wait", run=(a if a["ok"] else b)["run"], seconds=10)
    check("one that stands still is stuck", r["state"] == "stuck" and r["kind"] == "still", r)
    check("  and its job is blocked, with why", w.jobs[j]["status"] == "blocked" and "still: nothing moved" in w.jobs[j]["note"], w.jobs[j])
    j = w.order_job(goal="wood", routine="rounds", args={"orders": [{"order": "hold", "ticks": 200}]})
    r = await line.order("start", body="Ada", job=j)
    check("a job taken is told on the board", w.jobs[j]["status"] == "taken" and w.jobs[j]["who"] == "Ada", w.jobs[j])
    r = await line.order("wait", run=r["run"], seconds=10)
    check("a job done is told on the board", r["state"] == "done" and w.jobs[j]["status"] == "done", (r, w.jobs[j]))
    (here / "digs.py").write_text("from gtnh import Failed\nasync def run(body, shut=None, how=''):\n"
                                  "    body.got(stopped=None if shut is None else {'why': 'lava', 'at': [1, 2, 3], 'feet': [1, 3, 4], 'shut': shut})\n"
                                  "    if how:\n        raise Failed('no way to the chests', 'unreachable')\n")
    for shut, how, ends in (False, "", "hole: LEFT OPEN at 1 2 3, dug from 1 3 4: lava"), (False, "fails", "no way to the chests"), (True, "", None), (None, "", None):
        d = w.order_job(goal="a hole", routine="digs", args={"shut": shut, "how": how})
        q = await line.order("start", body="Ada", job=d)
        await line.order("wait", run=q["run"], seconds=20)
        note = w.jobs[d].get("note") or ""
        check(f"a hole left open is told on the board (shut: {shut}, {how or 'ends well'})", w.jobs[d]["status"] == ("blocked" if ends else "done") and (not ends or note.startswith("hole: LEFT OPEN") and ends in note), w.jobs[d])
    check("the changes were told as events", any(e["event"] == "run" and e.get("job") == j and e["state"] == "done" for e in told), told[-3:])

    r = await go("Ada", "bad")
    check("a broken script is stuck, kind bug, with its line", r["state"] == "stuck" and r["kind"] == "bug" and "bad.py, line 2" in r["why"], r)
    r = await go("Ada", "gather", wat=1)
    check("wrong arguments are refused at once", not r.get("ok") and r["kind"] == "args", r)
    r = await go("Ada", "rounds", orders=[{"order": "chat", "text": "/give me"}])
    check("no commands from scripts", r["kind"] == "args", r)
    was, w.agents["Ada"]["carries"] = w.agents["Ada"]["carries"], {"minecraft:cobblestone@0": 90, "minecraft:coal@0": 12}
    r = await go("Ada", "rounds", orders=[{"order": "smelt", "what": "minecraft:cobblestone", "count": 90, "fuel": "minecraft:coal", "near": [2, 64, 0], "stay": True}])
    check("an order that stands waiting at a furnace is not taken for stuck", r["state"] == "done" and r["seconds"] > runner.STUCK + 1, r)
    w.agents["Ada"]["carries"] = was
    r = await go("Ada", "live")
    (here / "live.py").write_text("async def run(body):\n    return {'v': 2}\n")
    s = await go("Ada", "live")
    check("a script changed on disk is the one run next", r["result"]["v"] == 1 and s["result"]["v"] == 2, (r, s))
    (here / "live.py").write_text("async def run(body:\n")
    r = await go("Ada", "live")
    check("one that does not load says why", r["ok"] is False and "live.py does not load" in r["error"], r)

    busy = asyncio.create_task(w.order("hold", {"name": "Dov", "ticks": 4000}))
    await asyncio.sleep(0.05)
    r = await go("Dov", "sit")
    check("a body at somebody else's order is left to it", r["ok"] is False and r["kind"] == "busy" and w.agents["Dov"]["task"], r)
    busy.cancel()
    x = await line.order("start", body="Bram", routine="sit")
    w.die("Bram")
    r = await line.order("wait", run=x["run"], seconds=5)
    check("a death ends the run", r["state"] == "failed" and r["kind"] == "died", r)
    r = await go("Bram", "rounds", orders=[{"order": "hold"}])
    check("a dead body is not started", r["ok"] is False and r["kind"] == "busy" and "dead" in r["error"], r)
    for _ in range(100):
        if w.agents["Bram"]["health"] > 0:
            break
        await asyncio.sleep(0.1)
    await asyncio.sleep(0.2)
    check("the dead are brought back, and told of", w.agents["Bram"]["health"] > 0 and any(e["event"] == "revived" and e["name"] == "Bram" for e in told), told[-3:])

    w.agents["Bram"].update(food=5, carries={"minecraft:bread@0": 5})
    r = await go("Bram", "gather", what="ore:logWood", count=1)
    check("the hungry eat before long work", w.agents["Bram"]["food"] == 20, (r, w.agents["Bram"]))

    ears = {}
    for t in ("red", "blue"):
        o = await Line.open(PORT + 2000)
        ears[t] = (o, [])
        o.hear(ears[t][1].append)
        await o.order("hear", teams=[t])
    j = w.order_job(goal="red's", routine="rounds", args={"orders": [{"order": "hold"}]}, team="red")
    r = await line.order("start", body="Bram", job=j)
    await line.order("wait", run=r["run"], seconds=10)
    await go("Bram", "rounds", orders=[{"order": "hold"}])
    await asyncio.sleep(0.2)
    red, blue = (ears[t][1] for t in ("red", "blue"))
    check("a team hears of its own runs, and of no others", {e.get("run") for e in red if e["event"] == "run"} == {r["run"]} and all(e["team"] == "red" for e in red if e["event"] == "run") and not blue, (red, blue))
    check("  and one that asked for nothing special hears all", any(e["event"] == "run" and e["team"] is None for e in told), told[-2:])
    for o, _ in ears.values():
        o.close()

    # The start of the route: chests put up, wild cotton for string, a pickaxe that learns.
    for a in w.agents.values():
        a["carries"].clear()
    w.chest = {"minecraft:log@0": 12, "minecraft:cobblestone@0": 64}
    r = await go("Ada", "more_chests", store=[0, 64, 0], count=2)
    check("more_chests: none where there is no firm ground", r["state"] == "failed" and r["kind"] == "unreachable", r)
    for a in w.agents.values():
        a["carries"].clear()
    w.chest["minecraft:log@0"] = 12
    for x in range(-2, 3):
        for z in range(-2, 3):
            w.blocks[(x, 63, z)] = "minecraft:planks@0"
    w.blocks.update({(1, 64, 0): "minecraft:wooden_door@0"})
    r = await go("Ada", "more_chests", store=[0, 64, 0], count=2)
    stand = r.get("result", {}).get("at", [])
    check("more_chests: two made and put up", r["state"] == "done" and len(stand) == 2 and all(w.blocks.get(tuple(c)) == "minecraft:chest@0" for c in stand), r)
    check("  on the ground, and not before the door", all(c[1] == 64 and max(map(abs, (c[0], c[2]))) <= 2 and abs(c[0] - 1) + abs(c[2]) > 1 for c in stand), stand)
    await crowded_store(w, line, go)
    await worn_and_sorted(w, line, go)
    for n in (3, 1):
        gather, tries = w.do_gather, []

        async def none(a, q):
            tries.append(q)
            if len(tries) < n:
                return {"ok": False, "error": "24 minecraft:gravel broken and no minecraft:flint came of them: they do not drop it here (or too seldom to be got so)", "got": 0, "broken": 24, "gained": {"minecraft:gravel@0": 24}}
            return {"got": 1, "broken": 5, "gained": {"minecraft:flint@0": 1}} if n == 3 else {"ok": False, "error": "24 x broken and no y came of them", "got": 0, "broken": 24, "gained": {}}
        w.do_gather = none
        r = await go("Ada", "gather", what="minecraft:tallgrass", want="minecraft:flint", count=1)
        check("gather: what seldom gives is broken on for, " + ("and it comes" if n == 3 else "up to 72"), r["state"] == ("done" if n == 3 else "failed") and len(tries) == 3, (r, tries))
        w.do_gather = gather
    # What lies in lake beds is dug from the water's top up, though a place under water was named; other things anywhere.
    w.log.clear()
    await go("Ada", "gather", what="minecraft:gravel", count=1, near=[20, 50, 0])
    w.agents["Ada"]["carries"]["minecraft:dirt@0"] = 8     # (With blocks to climb by he need not dig for any.)
    await go("Ada", "gather", what="minecraft:log", count=1)
    asked = [(o, q["what"], q.get("y")) for o, q in w.log if o == "gather" or o == "find" and q["what"] == "minecraft:gravel"]
    check("gather: gravel only from above the water, and block by block", [k for o, k, _ in asked if o == "gather"] == ["minecraft:log"] and all(y == [62, 255] for o, k, y in asked if o == "find") and len(asked) > 1, asked)
    for x in (4, 6):
        w.blocks[(x, 64, 40)] = "Natura:N Crops@8"
        w.seen.add((x, 64, 40))
    r = await go("Ada", "gather", what="Natura:N Crops@8", count=2, near=[5, 64, 40], radius=4)
    check("gather: what a plant gave that stays standing is counted", r["state"] == "done" and r["result"]["got"] == 2, r)
    for x in (4, 6):
        del w.blocks[(x, 64, 40)]
        w.seen.discard((x, 64, 40))
    w.agents["Ada"]["carries"].pop("Natura:barleyFood@3")
    w.chest["Natura:barleyFood@3"] = 2
    for x, meta in (50, 8), (-60, 8), (-50, 6), (62, 8), (64, 8), (-62, 8), (-64, 8):
        w.blocks[(x, 64, 0)] = "Natura:N Crops@%d" % meta
        w.seen.add((x, 64, 0))
    runs = [await line.order("start", body=b, routine="wild_fibre", args={"store": [0, 64, 0], "string": 2, "heading": h}) for b, h in (("Ada", "east"), ("Bram", "west"))]
    ends = [await line.order("wait", run=r["run"], seconds=30) for r in runs]
    check("wild_fibre: two look, and four more cotton make two string", all(r["state"] == "done" and r["result"]["enough"] for r in ends) and w.chest.get("minecraft:string@0") == 2, (ends, w.chest))
    check("  the unripe plant is left, and what is in hand brought home", w.blocks[(-50, 64, 0)] == "Natura:N Crops@6" and not any("barleyFood" in k for a in w.agents.values() for k in a["carries"]), w.agents)
    w.agents["Ada"]["pos"], w.blocks[(6, 64, 40)], found = [0.0, 64.0, 40.0], "Natura:N Crops@6", w.found
    w.seen.add((6, 64, 40))
    w.found = lambda *a: [{**h, "meta": 1, "blockMeta": h["meta"]} for h in found(*a)]
    w.log.clear()
    await go("Ada", "wild_fibre", store=[0, 64, 0], string=9, heading="south", far=40)
    check("  a plant close by that is seen to be unripe is not gone to", not any(o == "goto" and q["to"] == [6, 64, 40] for o, q in w.log), w.log)
    # Twenty of barley, the same block, nearer than one of cotton: only the cotton is gone to.
    barley = {(x, 64, z) for x in range(1, 11) for z in (44, 46)}
    w.blocks.update({at: "Natura:N Crops@3" for at in barley} | {(30, 64, 45): "Natura:N Crops@8"})
    w.seen.update(barley | {(30, 64, 45)})
    w.log.clear()
    w.agents["Ada"]["pos"] = [0.0, 64.0, 40.0]
    await go("Ada", "wild_fibre", store=[0, 64, 0], string=9, heading="south", far=40)
    to = {tuple(q["to"]) for o, q in w.log if o == "goto" and len(q["to"]) == 3}
    check("  barley is not gone to, and cotton behind it is", not to & barley and (30, 64, 45) in to, to)
    for at in (*barley, (30, 64, 45)):
        del w.blocks[at]
        w.seen.discard(at)
    w.found = found
    r = await go("Ada", "wild_fibre", store=[0, 64, 0], string=2, heading="north")
    check("  and nobody goes when there is enough", r["state"] == "done" and r["result"]["enough"] and w.agents["Ada"]["pos"][2] > -48, (r, w.agents["Ada"]))
    # An order walks so far and no farther: from a long way off it is given again, while it brings the body nearer.
    goto, tired = w.do_goto, []

    async def short(a, q, most=400):
        to = [q["to"][0], q["to"][-1]]
        d = max(abs(a["pos"][0] - to[0]), abs(a["pos"][2] - to[1]))
        if d <= most:
            return await goto(a, q)
        tired.append(d)
        a["pos"] = [round(p + (t - p) * most / d, 2) for p, t in zip(a["pos"], (to[0], 64, to[1]))]
        return {"ok": False, "error": "out of time on the way to 0 64 0"}
    w.do_goto = short
    w.agents["Ada"]["pos"], w.agents["Ada"]["carries"]["gt:junk@0"] = [0.5, 64.0, 1000.5], 1
    r = await go("Ada", "bring_home", store=[0, 64, 0])
    check("come_to: out of time twice on the way, and home all the same", r["state"] == "done" and len(tired) == 2 and w.chest.pop("gt:junk@0", 0) == 1, (r, tired))
    tired.clear()
    w.do_goto = lambda a, q: short(a, q, 10)
    w.agents["Ada"]["pos"] = [0.5, 64.0, 1000.5]
    r = await go("Ada", "bring_home", store=[0, 64, 0])
    check("  but it is not given for ever where it brings him no nearer", r["state"] == "failed" and r["kind"] == "time" and len(tired) == 1, (r, tired))
    # A search begun with cotton in hand, far from home: home with it first, and the search goes out from there.
    w.do_goto = goto
    w.agents["Ada"].update(pos=[0.5, 64.0, 300.5])
    w.agents["Ada"]["carries"]["Natura:barleyFood@3"] = 2
    w.chest.pop("Natura:barleyFood@3", 0)
    w.log.clear()
    r = await go("Ada", "wild_fibre", store=[0, 64, 0], string=9, heading="north", far=100)
    did = [(o, q.get("to")) for o, q in w.log if o in ("goto", "stow")]
    check("wild_fibre: cotton in hand at the start is brought home first", r["state"] == "done" and w.chest.pop("Natura:barleyFood@3", 0) == 2 and [o for o, _ in did[:2]] == ["goto", "stow"] and did[0][1] == [0, 64, 0], (r, did))
    out = [to for o, to in did[2:] if o == "goto" and len(to) == 2]
    check("  and the search goes out from there", out and all(-100 <= to[1] <= -90 for to in out), did)
    w.dug = 0
    w.chest["TConstruct:pickaxe@0"] = 1
    for i in range(130):
        w.blocks[(-12 - i % 13, 64, 10 + i // 13)] = "minecraft:stone@0"
        w.seen.add((-12 - i % 13, 64, 10 + i // 13))
    had = w.chest.get("minecraft:stone@0", 0)
    w.learns, w.wear, stood = 300, 0, list(w.blocks.values()).count("minecraft:cobblestone@0")
    w.blocks[(4, 64, 4)] = "TConstruct:ToolStationBlock@0"
    w.seen.add((4, 64, 4))
    for x in range(-9, 10):
        for z in range(-9, 10):
            w.blocks.setdefault((x, 63, z), "minecraft:planks@0")
    w.chest["minecraft:flint@0"] = 8
    w.homes = [[-4, 60, -4, 4, 68, 4]]
    r = await go("Ada", "level_pick", store=[0, 64, 0], seconds=90)
    check("level_pick: uses the pickaxe till it has learnt it, mends it on the way, and keeps it",
          r["state"] == "done" and r["result"]["level"] == 1 and 300 <= r["result"]["dug"] < 320 and w.has(w.agents["Ada"]["carries"], "TConstruct:pickaxe") == 1 and not w.has(w.chest, "TConstruct:pickaxe"), (r, w.agents["Ada"], w.chest))
    check("  and does not fill the store with stone", 96 <= w.chest.get("minecraft:stone@0", 0) - had < 96 + 48, (had, w.chest))
    check("  and leaves no block standing", list(w.blocks.values()).count("minecraft:cobblestone@0") == stood, w.blocks)
    stow, w.dug = w.do_stow, 0

    async def full(a, q):
        return {"ok": False, "error": "no room in the chests about for 1 of the 1 things", "opened": 1, "put": {}}
    w.do_stow, w.chest["minecraft:flint@0"], w.mends = full, 8, False
    for k in [k for k in w.blocks if w.blocks[k] == "minecraft:stone@0"][20:]:
        del w.blocks[k]
    r = await go("Ada", "level_pick", store=[0, 64, 0], seconds=90)
    check("  a full chest does not stop it, nor too little stone in sight, nor a mod that cannot mend", r["state"] == "done" and r["result"]["dug"] >= 300, r)
    placed = [tuple(q["at"]) for o, q in w.log if o == "place"]
    w.do_stow, w.dug, w.shut = stow, 0, {placed[-1]}
    r = await go("Ada", "level_pick", store=[0, 64, 0], seconds=90)
    check("  a place where the block does not go down is tried six times, and left for another", r["state"] == "done" and r["result"]["level"] == 1 and sum(o == "place" and tuple(q["at"]) in w.shut for o, q in w.log) == placed.count(placed[-1]) + 6, r)
    w.shut, w.homes = set(), []
    await side_by_side(w, line)
    w.dug, w.learns, w.thief = 0, 120, "Dov"
    w.chest.update({"minecraft:cobblestone@0": 400, "minecraft:flint@0": 8})
    r = await go("Ada", "level_pick", store=[0, 64, 0], seconds=90)
    check("  nor does a neighbour who picks up the block each time", r["state"] == "done" and w.agents["Dov"]["carries"]["minecraft:cobblestone@0"] >= 40, r)
    w.chest["minecraft:coal@0"], had = 9, w.chest.get("minecraft:stone@0", 0)
    r = await go("Ada", "smelt", what="minecraft:cobblestone", count=8, store=[0, 64, 0])
    check("smelt: done, though another took half of it out with his", r["state"] == "done" and r["result"] == {"made": 4, "gained": {"minecraft:stone@0": 4}, "others_took": 4} and w.chest["minecraft:stone@0"] == had + 8, r)
    w.furnace.clear()
    r = await go("Ada", "collect", what="minecraft:stone", count=8, store=[0, 64, 0], **{"from": [2, 64, 0]})
    check("collect: does not wait at furnaces that another has emptied", r["state"] == "done" and r["result"] == {"got": 0, "gained": {}, "empty": True, "gone": 8}, r)
    w.thief, w.learns = None, 1 << 30
    # (Two mend at the Tool Station again and again, while a third makes twelve pickaxes at it.)
    count = lambda: sum(w.has(b, "TConstruct:pickaxe") for b in [w.chest, w.station, *(a["carries"] for a in w.agents.values())])
    w.chest.update({"minecraft:flint@0": 60, "TConstruct:pickaxeHead@3": 12, "TConstruct:binding@0": 12, "minecraft:stick@0": 12, "TConstruct:pickaxe@0": 2})
    had, w.wear, w.mends = count(), 80, True
    runs = [await line.order("start", body=b, routine="level_pick", args={"store": [0, 64, 0], "most": 200}) for b in ("Bram", "Cleo")]
    mending = {"order": "mend", "with": "minecraft:flint", "near": [4, 64, 4], "anyway": True}
    w.agents["Dov"]["carries"].update({"TConstruct:pickaxe@7": 1, "minecraft:flint@0": 20})
    had += 1
    runs.append(await line.order("start", body="Dov", routine="rounds", args={"orders": [mending], "times": 20}))
    r = await go("Ada", "flint_tools", store=[0, 64, 0], count=12, seconds=60)
    ends = [await line.order("wait", run=x["run"], seconds=60) for x in runs]
    check("flint_tools: makes all its pickaxes while others mend theirs at the same Tool Station", r["state"] == "done" and sum(r["result"]["made"].values()) == 12 and count() == had + 12 and not w.station, (r, had, count(), w.station, ends))
    # (Called off, or dead, in the middle of his turn: the next one need not wait for the minute to be over.)
    was, w.do_mend = w.do_mend, lambda a, q: asyncio.sleep(30, {"mended": []})
    for how in ("stop", "die"):
        run = (await line.order("start", body="Dov", routine="rounds", args={"orders": [{**mending, "anyway": False}]}))["run"]
        while not runner.memory.get("turns"):
            await asyncio.sleep(0.01)
        if how == "stop":
            await line.order("stop", run=run)
        else:
            runner.runs[run].task.cancel()
        await line.order("wait", run=run, seconds=5)
        check(f"a turn at the Tool Station is given back by one who has to {how}", not runner.memory["turns"], runner.memory["turns"])
    w.do_mend = was
    w.learns = 100

    w.chest.pop("minecraft:dirt@0", None)  # (Dirt there would do as well: what the runs before put away.)
    w.chest["minecraft:cobblestone@0"], w.agents["Bram"]["carries"] = 200, {"minecraft:dirt@0": 1, "minecraft:log@0": 5}
    r = await go("Bram", "bring_home", store=[0, 64, 0], keep=["minecraft:dirt"])
    check("whoever puts things away keeps four blocks for its own safety", r["state"] == "done" and w.agents["Bram"]["carries"] == {"minecraft:dirt@0": 1, "minecraft:cobblestone@0": 3} and w.chest["minecraft:cobblestone@0"] == 197, (r, w.agents["Bram"], w.chest))

    good = await line.order("start", body="Cleo", routine="rounds", args={"orders": [{"order": "hold", "ticks": 2000}]})
    r = await go("Ada", "hog")
    check("a script that hogs is thrown out", r["state"] == "stuck" and r["kind"] == "bug", r)
    r = await line.order("wait", run=good["run"], seconds=5)
    check("  and the others go on", r["state"] in ("done", "running"), r)

    x = await line.order("start", body="Ada", routine="sit")
    for c in list(w.callers):
        c.close()
    r = await line.order("wait", run=x["run"], seconds=5)
    check("the server gone: the run has failed", r["state"] == "failed" and "went away" in r["why"], r)
    await asyncio.sleep(2)
    r = await go("Ada", "rounds", orders=[{"order": "hold"}])
    check("the server back: on it goes", r["state"] == "done", r)
    r = await line.order("routines")
    check("the routines are told of", r["routines"]["gather"]["takes"]["what"] == "needed" and "broken" in r["routines"]["live"], r)

    line.close()
    whole.cancel()
    mod.close()
    shutil.rmtree(here)
    print("FAILED: " + "; ".join(failed) if failed else "all passed")
    return bool(failed)


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(asyncio.wait_for(main(), 240)))
    except Broken as e:
        sys.exit(f"broke: {e}")
