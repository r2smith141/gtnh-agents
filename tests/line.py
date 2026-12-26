#!/usr/bin/env python3
"""The scripts' line and the routines on a running server. Not on a world that matters: it builds a floor in the air and
leaves it there.

    tests/line.py <control port> <server directory> [line] [jobs] [errands] [crowd] [more] [scout] [cast] [lives] [tidy] [machine] [mend] [far] [cotton] [flint] [bare]     (the first four unless some are named)

The server's console is written to by its console.in (run-headless.sh). Each part has a floor of its own and may be run
beside the others. "cast" needs Tinkers' Construct on the server, "machine" GregTech, "mend", "cotton", "flint" and "bare" the whole pack; "lives" makes the world
an easy one for a while, for hunger."""
import asyncio
import json
import pathlib
import random
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts")]
from gtnh import Line  # noqa: E402
from gtnh.runner import Runner  # noqa: E402

PORT, SERVER = int(sys.argv[1]), pathlib.Path(sys.argv[2])
PARTS = sys.argv[3:] or ["line", "jobs", "errands", "crowd"]
failed = []
Y = 200


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"   got: {str(got)[:900]}"), flush=True)
    if not ok:
        failed.append(what)


def console(*lines):
    with open(SERVER / "console.in", "a", newline="\n") as f:
        f.write("".join(s + "\n" for s in lines))


async def floor(line, name, x, z, half=8):
    """An agent on a floor of its own in the air, by the world's spawn (loaded always)."""
    if not (await line.order("state", name=name)).get("ok"):
        a = await line.order("spawn", name=name)
        assert a.get("ok"), a
    out = [f"setblock {x + i} {Y - 1} {z + j} minecraft:stone" for i in range(-half, half + 1) for j in range(-half, half + 1)]
    out += [f"setblock {x + i} {Y + k} {z + j} minecraft:air" for k in range(4) for i in range(-half, half + 1) for j in range(-half, half + 1)]
    console(*out, f"clear {name}", f"tp {name} {x + .5} {Y} {z + .5}")
    for _ in range(100):
        await asyncio.sleep(0.2)
        s = await line.order("state", name=name)
        if not s["alive"]:
            await line.order("respawn", name=name)
            console(f"tp {name} {x + .5} {Y} {z + .5}")
        if abs(s["pos"][0] - x) < 2 and abs(s["pos"][2] - z) < 2 and abs(s["pos"][1] - Y) < 1:
            break
    else:
        raise RuntimeError(f"{name} did not come to its floor: {s['pos']}")
    await asyncio.sleep(0.5)


async def until(fn, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if r := await fn():
            return r
        await asyncio.sleep(0.2)
    return None




async def there(line, name):
    """What the console was told so far is done (it takes its lines in turn, and late on a busy computer), and the body has had a look at it."""
    console(f"give {name} minecraft:feather 1")
    for wanted in (True, False):
        for _ in range(150):
            if ("minecraft:feather@0" in (await line.order("pulse"))["agents"][name]["carries"]) == wanted:
                break
            await asyncio.sleep(0.2)
        else:
            raise RuntimeError("the console does not answer")
        if wanted:
            console(f"clear {name} minecraft:feather")
    await asyncio.sleep(2)


async def part_line(line, x, z):
    r, w = await asyncio.open_connection("127.0.0.1", PORT + 1000)
    w.write(b"POST /spawn HTTP/1.1\r\nHost: x\r\n\r\n{}")
    check("line: a browser's request is cut off", await r.read() == b"")
    await floor(line, "Lena", x, z)
    t = time.monotonic()
    for _ in range(20):
        await line.order("look", name="Lena", yaw=1)
    one = (time.monotonic() - t) / 20
    t = time.monotonic()
    many = await asyncio.gather(*(line.order("look", name="Lena", yaw=i) for i in range(200)))
    took = time.monotonic() - t
    check(f"line: an order after an order, {one * 1000:.0f} ms each; 200 together, {took * 1000:.0f} ms", one < 0.09 and took < 0.5 and all(a["ok"] for a in many))
    e = asyncio.create_task(line.event(lambda e: e["event"] == "ended" and e["name"] == "Lena", 10))
    a = await line.order("hold", name="Lena", ticks=5)
    e = await e
    check("line: an order that takes time, and its event", a["ok"] and e["order"] == "hold", (a, e))
    a = await line.order("nonsense", name="Lena")
    check("line: an order there is not", a["ok"] is False and "no such order" in a["error"], a)
    a = await line.order("pulse")
    check("line: pulse", a["agents"]["Lena"]["alive"] and a["agents"]["Lena"]["free"] <= 36, a)
    # A watch tells of what is seen, and of nothing buried.
    # (A cube of stone with ore in its heart, a few blocks off.)
    console(*[f"setblock {x + 4 + i} {Y + k} {z + j} minecraft:stone" for i in range(3) for k in range(3) for j in (-1, 0, 1)], f"setblock {x + 5} {Y + 1} {z} minecraft:diamond_ore")
    a = await line.order("watch", name="Lena", what="minecraft:diamond_ore", radius=16)
    try:
        e = await line.event(lambda e: e["event"] == "seen" and e["name"] == "Lena" and [x + 5, Y + 1, z] in [b["at"] for b in e["blocks"]], 4)
    except asyncio.TimeoutError:
        e = None
    check("line: a watch says nothing of buried ore", e is None, e)
    e = asyncio.create_task(line.event(lambda e: e["event"] == "seen" and e["watch"] == a["watch"] and [x + 5, Y + 1, z] in [b["at"] for b in e["blocks"]], 10))
    await asyncio.sleep(0.1)
    console(f"setblock {x + 4} {Y + 1} {z} minecraft:air")
    try:
        await e
        check("line: laid open, it is told of", True)
    except asyncio.TimeoutError:
        check("line: laid open, it is told of", False, await line.order("find", name="Lena", what="minecraft:diamond_ore"))
    await line.order("unwatch", watch=a["watch"])
    # More of a kind than one event tells of: all of them come, though nobody moves.
    lots = [[x + i, Y - 1, z + j] for i in range(-8, 4) for j in range(-8, -2)]
    seen, off = set(), line.hear(lambda e: e["event"] == "seen" and seen.update(tuple(b["at"]) for b in e["blocks"]))
    console(*[f"setblock {i} {j} {k} minecraft:gold_block" for i, j, k in lots])
    a = await line.order("watch", name="Lena", what="minecraft:gold_block", radius=16)
    async def every():
        return seen >= {tuple(b) for b in lots}  # (There may be more, of an earlier run.)
    await until(every, 10)
    off()
    check(f"line: all {len(lots)} of many are told of", seen >= {tuple(b) for b in lots}, len(seen))
    await line.order("unwatch", watch=a["watch"])
    e = asyncio.create_task(line.event(lambda e: e["event"] == "ask", 5))
    await asyncio.sleep(0.1)
    await line.order("tell", to="Lena", text="come here", **{"from": "test"})
    check("line: an ask is told", (await e)["ask"]["text"] == "come here")
    hurt = asyncio.create_task(line.event(lambda e: e["event"] == "hurt" and e["name"] == "Lena", 20))
    died = asyncio.create_task(line.event(lambda e: e["event"] == "died" and e["name"] == "Lena", 20))
    await asyncio.sleep(0.1)
    console(f"tp Lena {x + .5} {Y + 45} {z + .5}")
    h, d = await asyncio.gather(hurt, died, return_exceptions=True)
    check("line: hurt and died are told", isinstance(h, dict) and h["by"] == "fall" and isinstance(d, dict) and d["by"] == "fall", (h, d))
    await line.order("respawn", name="Lena")


async def part_jobs(line, x, z):
    a = (await line.order("job", goal="a test's", routine="hold", args={"n": [1, {"a": 2}]}, team="testing", data={"tries": 1}))["job"]
    j = next(j for j in (await line.order("jobs"))["jobs"] if j["id"] == a["id"])
    check("jobs: routine, args, team and data are kept", j["args"] == {"n": [1, {"a": 2}]} and j["data"] == {"tries": 1} and j["team"] == "testing" and j["routine"] == "hold", j)
    got = await asyncio.gather(*(line.order("job", id=a["id"], who=f"B{i}", expect="open", status="taken") for i in range(12)))
    check("jobs: of twelve who go for one, one gets it", sum(g["ok"] for g in got) == 1 and all(g["ok"] or g["kind"] == "expect" for g in got), got)
    b = await line.order("job", id=a["id"], status="dropped")
    check("jobs: what is not named stays", b["job"]["data"] == {"tries": 1} and b["job"]["status"] == "dropped", b)
    c = await line.order("job", goal="too much", data={"x": "y" * 2100})
    check("jobs: too much data is refused", c["ok"] is False and "2000" in c["error"], c)


async def part_errands(line, x, z, runner):
    await floor(line, "Ella", x, z)
    chest, table, oven = [x - 6, Y, z - 6], [x - 4, Y, z - 6], [x - 2, Y, z - 6]
    logs = [(x + i, Y, z + 6) for i in range(-6, 7, 2)] + [(x + i, Y + 1, z + 6) for i in range(-6, 7, 2)]
    console(f"setblock {x - 6} {Y} {z - 6} minecraft:chest", f"setblock {x - 4} {Y} {z - 6} minecraft:crafting_table", f"setblock {x - 2} {Y} {z - 6} minecraft:furnace 3",
            *[f"setblock {a} {b} {c} minecraft:log" for a, b, c in logs], "give Ella minecraft:cobblestone 40", "give Ella minecraft:flint 8", "give Ella minecraft:coal 2", "give Ella minecraft:bread 5", "give Ella minecraft:stone_pickaxe 1")

    async def go(routine, seconds=60, job=None, **args):
        r = await runner.order("start", body="Ella", routine=routine, args=args, job=job)
        if not r["ok"]:
            return {"state": "refused", **r}
        r = await runner.order("wait", run=r["run"], seconds=seconds)
        print(f"      {routine}: {r['state']} in {r['seconds']} s", flush=True)
        return r

    async def bag():
        return (await line.order("pulse"))["agents"]["Ella"]["carries"]

    async def held():
        return (await line.order("store", name="Ella", near=chest, radius=4)).get("holds", {})

    await there(line, "Ella")
    j = (await line.order("job", goal="8 logs", routine="gather", args={"what": "minecraft:log", "count": 8, "radius": 16, "y": [Y, Y + 3], "store": chest}))["job"]["id"]
    r = await runner.order("start", body="Ella", job=j)
    r = await runner.order("wait", run=r.get("run"), seconds=90)
    job = next(k for k in (await line.order("jobs"))["jobs"] if k["id"] == j)
    check(f"errands: a job on the board: 8 logs into the chest ({r.get('seconds')} s)", r["state"] == "done" and (await held()).get("minecraft:log@0") == 8 and job["status"] == "done" and job["who"] == "Ella", (r, job, await held()))
    r = await go("craft", what="minecraft:chest", count=1, store=chest, table=table)
    check("errands: a chest made of the logs in the store", r["state"] == "done" and (await held()).get("minecraft:chest@0") == 1, (r, await held()))
    r = await go("ensure", items={"minecraft:wooden_shovel": 1, "minecraft:stick": 4}, store=chest, table=table)
    b = await bag()
    check("errands: ensure works its way to a shovel and sticks", r["state"] == "done" and b.get("minecraft:wooden_shovel@0") == 1 and b.get("minecraft:stick@0", 0) >= 4, (r, b))
    r = await go("ensure", items={"minecraft:diamond_pickaxe": 1}, store=chest, table=table)
    check("errands: ensure says what it is short of", r["state"] == "failed" and r["kind"] == "missing" and sum(n for k, n in r["lacks"].items() if "diamond" in k.lower()) in (2, 3), r)  # (The pack takes two, a plate and tools.)
    r = await go("build", box=[x + 2, Y, z - 3, x + 5, Y + 1, z], kind="minecraft:cobblestone", but=[[x + 3, Y, z], [x + 3, Y + 1, z]], seconds=90, store=chest)
    check("errands: walls with a doorway", r["state"] == "done" and r["result"]["placed"] == 22, r)
    r = await go("bring_home", store=chest, keep=["minecraft:bread"])
    b = await bag()
    check("errands: bring_home keeps the bread and the tools", r["state"] == "done" and b.get("minecraft:bread@0") == 5 and "minecraft:cobblestone@0" not in b and any("pickaxe" in k for k in b), (r, b))
    # A kind the chest has none of, along with one it has.
    console("give Ella minecraft:sapling 2", "give Ella minecraft:cobblestone 1")
    await there(line, "Ella")
    a = await line.order("stow", name="Ella", what=["minecraft:sapling", "minecraft:cobblestone"], near=chest)
    check("errands: one chest takes kinds it had and kinds it had not", a["ok"] and (await held()).get("minecraft:sapling@0") == 2, a)
    r = await go("smelt", what="minecraft:cobblestone", count=3, store=chest, furnaces=oven, leave=True)
    check("errands: lit and left", r["state"] == "done" and 20 <= r["result"]["ready_in"] <= 60, r)
    r = await go("collect", what="minecraft:stone", count=3, store=chest, **{"from": oven})
    check("errands: and collected, into the chest", r["state"] == "done" and (await held()).get("minecraft:stone@0") == 3, (r, await held()))
    # (On this floor only: the trees far below are in sight too, and each is tried for a way to it.)
    # ('ensure' may have taken some.)
    stand = [(await line.order("block", name="Ella", at=list(p)))["id"] for p in logs].count("minecraft:log")
    r = await go("gather", what="minecraft:log", count=50, radius=16, y=[Y, Y + 3])
    check("errands: too many logs asked for: unseen, and how many it got", r["state"] == "failed" and r["kind"] == "unseen" and r["result"]["got"] == stand > 0, (stand, r))


async def part_crowd(line, x, z, runner):
    names = [f"Crowd{i}" for i in range(6)]
    for i, n in enumerate(names):
        await floor(line, n, x + (i % 3) * 14, z + (i // 3) * 14, half=6)
        cx, cz = x + (i % 3) * 14, z + (i // 3) * 14
        console(*[f"setblock {cx + k} {Y} {cz + 4} minecraft:log" for k in range(-4, 5, 2)])
    await asyncio.gather(*(there(line, n) for n in names))
    t = time.monotonic()
    starts = await asyncio.gather(*(runner.order("start", body=n, routine="gather", args={"what": "minecraft:log", "count": 5, "radius": 6, "y": [Y, Y + 3]}) for n in names))
    runs = await asyncio.gather(*(runner.order("wait", run=s.get("run"), seconds=60) for s in starts))
    check(f"crowd: six at once, {time.monotonic() - t:.0f} s for all, {sum(r.get('seconds', 0) for r in runs):.0f} s of work", all(r.get("state") == "done" for r in runs), runs)


def routine(line, runner, name):
    async def go(what, /, seconds=60, **args):
        r = await runner.order("start", body=name, routine=what, args=args)
        if not r["ok"]:
            return {"state": "refused", **r}
        r = await runner.order("wait", run=r["run"], seconds=seconds)
        print(f"      {what}: {r['state']} in {r['seconds']} s", flush=True)
        return r
    return go


async def part_more(line, x, z, runner):
    """Hauling from store to store, and a crop picked as it ripens."""
    await floor(line, "Mona", x, z)
    a, b = [x, Y, z - 4], [x + 28, Y, z - 4]
    console(*[f"setblock {x + i} {Y - 1} {z + j} minecraft:stone" for i in range(9, 32) for j in range(-6, 3)],
            f"setblock {a[0]} {Y} {a[2]} minecraft:chest 0 replace {{Items:[" + ",".join(f"{{Slot:{i}b,id:4s,Count:64b,Damage:0s}}" for i in range(3)) + "]}",
            f"setblock {b[0]} {Y} {b[2]} minecraft:chest",
            *[f"setblock {x + i} {Y - 1} {z + 4} minecraft:farmland 7" for i in (0, 2)],
            f"setblock {x} {Y} {z + 4} minecraft:wheat 7", f"setblock {x + 2} {Y} {z + 4} minecraft:wheat 3")
    await there(line, "Mona")
    go = routine(line, runner, "Mona")
    r = await go("haul", take=[{"what": "minecraft:cobblestone", "count": 150}], **{"from": a, "to": b})
    h = (await line.order("store", name="Mona", near=b, radius=4)).get("holds", {})
    check("more: hauled from store to store", r["state"] == "done" and h.get("minecraft:cobblestone@0") == 150, (r, h))
    r = await go("harvest", at=[[x, Y, z + 4]], ripe="minecraft:wheat@7", want="minecraft:wheat", count=1)
    check("more: a field somebody built is left, and that is said", r["state"] == "failed" and "built" in r["why"], r)
    g = asyncio.create_task(go("harvest", built=True, at=[[x, Y, z + 4], [x + 2, Y, z + 4]], ripe="minecraft:wheat@7", want="minecraft:wheat", count=2, store=b, every=2))
    await asyncio.sleep(12)
    console(f"setblock {x + 2} {Y} {z + 4} minecraft:wheat 7")
    r = await g
    h = (await line.order("store", name="Mona", near=b, radius=4)).get("holds", {})
    check("more: a crop picked, and the next when it ripened", r["state"] == "done" and h.get("minecraft:wheat@0", 0) >= 2, (r, h))


async def part_machine(line, x, z, runner):
    """A GregTech alloy smelter, put down by hand and run off a battery: three copper and a tin to bronze. Then a load that does not go in whole."""
    await floor(line, "Greg", x, z)

    async def named(like, *words):
        found = (await line.order("items", like=like, limit=60)).get("items", [])
        hit = next((i for i in found if all(w in str(i).lower() for w in words)), None)
        print(f"      {like}: {hit or found[:12]}", flush=True)
        return next((v for v in hit.values() if isinstance(v, str) and "@" in v), None) if isinstance(hit, dict) else hit

    smelter = await named("basic alloy smelter")
    battery = await named("small lithium battery") or await named("lithium battery")
    if not smelter or not battery:
        return check("machine: the smelter and the battery are known by name", False, (smelter, battery))
    store, at = [x - 6, Y, z - 6], [x + 3, Y, z]
    console(f"setblock {x - 6} {Y} {z - 6} minecraft:chest", f"give Greg {smelter.split('@')[0]} 1 {smelter.split('@')[1]}",
            f"give Greg {battery.split('@')[0]} 1 {battery.split('@')[1]} {{GT.ItemCharge:50000L}}",
            "give Greg gregtech:gt.metaitem.01 6 11035", "give Greg gregtech:gt.metaitem.01 2 11057")
    await there(line, "Greg")
    print("      carried:", (await line.order("pulse"))["agents"]["Greg"]["carries"], flush=True)
    a = await line.order("place", name="Greg", at=at, what=smelter)
    check("machine: the smelter is put down", a.get("ok"), a)
    a = await line.order("tend", name="Greg", at=at, put=[{"what": battery, "slot": 1}])  # (Put in without a slot it lies where an ingredient should.)
    print("      with the battery in:", json.dumps(a)[:600], flush=True)
    await line.order("stow", name="Greg", what="ore:ingotCopper|ore:ingotTin", near=store, radius=4)
    r = await routine(line, runner, "Greg")("machine", seconds=120, at=at, machine="alloy smelter", store=store, wait=90,
                                            put=[{"what": "ore:ingotCopper", "count": 3}, {"what": "ore:ingotTin", "count": 1}])
    h = (await line.order("store", name="Greg", near=store, radius=4)).get("holds", {})
    check(f"machine: bronze made and in the store ({r.get('seconds')} s)", r["state"] == "done" and any("ronze" in str(k) or k.endswith("@11300") for k in h), (r, h, a))
    # Three kinds, and room for two: the two that went in come out again.
    console("give Greg gregtech:gt.metaitem.01 1 11032")
    await there(line, "Greg")
    await line.order("stow", name="Greg", what="gregtech:gt.metaitem.01@11032", near=store, radius=4)
    r = await routine(line, runner, "Greg")("machine", seconds=60, at=at, machine="alloy smelter", store=store, wait=30,
                                            put=[{"what": k, "count": 1} for k in ("ore:ingotCopper", "ore:ingotTin", "gregtech:gt.metaitem.01@11032")])
    a = await line.order("tend", name="Greg", at=at)
    check("machine: a load that does not fit is taken out again", r["state"] == "failed" and [x["slot"] for x in a["holds"]] == [1], (r, a))


async def part_flint(line, x, z, runner, bare=False):
    """Flint pickaxes on the full pack: from what a first session left there, or (bare) from raw things only."""
    name, n = ("Bare", 16) if bare else ("Flinta", 4)
    await floor(line, name, x, z)
    store, table = [x - 6, Y, z - 6], "TConstruct:ToolStationBlock"
    # (What another try left standing would be used.)
    old = [h["at"] for h in (await line.order("find", name=name, what=f"{table}|minecraft:furnace|minecraft:crafting_table|minecraft:chest", radius=48, limit=40))["nearest"] if h["at"][1] == Y]
    con = [f"clear {name}"] + [f"setblock {a[0]} {a[1]} {a[2]} minecraft:air" for a in old] + [f"setblock {store[0]} {Y} {store[2]} minecraft:chest"]
    if bare:
        con += [f"setblock {x + 7} {Y - 1} {z + j} minecraft:water" for j in range(-6, 7)]
        gifts = [("minecraft:log", 64, 0), ("minecraft:log", 46, 0), ("minecraft:gravel", 64, 0), ("minecraft:gravel", 26, 0), ("minecraft:clay_ball", 20, 0), ("minecraft:cobblestone", 16, 0), ("Natura:barleyFood", 6, 3)]
    else:
        con += [f"setblock {x - 6} {Y} {z - 2} {table} 10", f"setblock {x - 6} {Y} {z} {table} 0"]
        con += ['give Flinta gregtech:gt.metatool.01 1 14 {GT.ToolStats:{PrimaryMaterial:"Wood",SecondaryMaterial:"Wood",MaxDamage:12800L}}',
                'give Flinta gregtech:gt.metatool.01 1 24 {GT.ToolStats:{PrimaryMaterial:"Flint",SecondaryMaterial:"Stone",MaxDamage:12800L,Damage:12400L}}']
        gifts = [("TConstruct:blankPattern", 3, 0), ("minecraft:flint", 13, 0), ("minecraft:gravel", 5, 0), ("minecraft:log", 21, 0), ("IguanaTweaksTConstruct:clayBucketFired", 1, 0), ("Natura:barleyFood", 2, 3)]
    console(*con, *[f"give {name} {k} {c} {m}" for k, c, m in gifts])
    await there(line, name)
    go = routine(line, runner, name)
    await line.order("stow", name=name, near=store, radius=4)
    if not bare:
        r = await go("flint_tools", seconds=60, count=n, store=store)
        check("flint: says the string it is short of, and nothing else", r["state"] == "failed" and r["kind"] == "missing" and r["lacks"] == {"minecraft:string": 2}, r)
        console(f"give {name} Natura:barleyFood 4 3")
        await there(line, name)
        await line.order("stow", name=name, near=store, radius=4)
    if not bare:
        # (A chest with no room but what the makings leave, as after a first session.)
        room = (await line.order("store", name=name, near=store, radius=16))["freeSlots"]
        for i in range(0, room, 16):
            console(*[f"give {name} minecraft:wool 64 {k}" for k in range(i, min(i + 16, room))] if room <= 16 else [f"give {name} minecraft:dirt 64"] * min(16, room - i))
            await there(line, name)
            await line.order("stow", name=name, near=store, radius=4)
        print("      free in the chest:", (await line.order("store", name=name, near=store, radius=16))["freeSlots"], flush=True)
    had = (await line.order("store", name=name, near=store, radius=16)).get("holds", {}).get("TConstruct:pickaxe@0", 0)
    r = await go("flint_tools", seconds=900, count=n, store=store)
    print("     ", r.get("result"), flush=True)
    hand = (r.get("result") or {}).get("in_hand", {})
    # (All the chests it may go to: those of other tries stand near.)
    h = (await line.order("store", name=name, near=store, radius=16)).get("holds", {})
    print("      the store holds:", h, flush=True)
    check(f"flint: {n} pickaxes, in the store or told to be in the hand ({r.get('seconds')} s)", r["state"] == "done" and h.get("TConstruct:pickaxe@0", 0) - had + hand.get("TConstruct:pickaxe@0", 0) == n, r)
    has = (await line.order("pulse"))["agents"][name]["carries"]
    check("flint: what is in the hand and what is told of it agree", all(has.get(k) == m for k, m in hand.items()) and bool(hand) != bare, (hand, has))
    r = await go("ensure", seconds=60, items={"TConstruct:pickaxe": 1}, store=store, gather=False)
    check("flint: and one taken along", r["state"] == "done" and (await line.order("pulse"))["agents"][name]["carries"].get("TConstruct:pickaxe@0") == 1, r)


async def part_cotton(line, x, z, runner):
    """Natura's cotton gives at a touch and stays standing: what it gave is counted, with 'want' and without."""
    name = "Cotta"
    await floor(line, name, x, z)
    places = [[x + 3, Y, z], [x + 5, Y, z]]
    console(f"clear {name}", *[f"setblock {p[0]} {p[1] + d} {p[2]} {what}" for p in places for d, what in ((0, "minecraft:air"), (-1, "minecraft:farmland 7"))])

    async def ripen():
        console(f"give {name} Natura:barley.seed 4 1", f"give {name} minecraft:dye 64 15")
        await there(line, name)
        for p in places:
            if (await line.order("block", name=name, at=p)).get("air"):
                await line.order("use", name=name, at=[p[0], p[1] - 1, p[2]], side=1, go=True, **{"with": "Natura:barley.seed@1"})
            for _ in range(16):
                if (await line.order("block", name=name, at=p)).get("meta") == 8:
                    break
                await line.order("use", name=name, at=p, go=True, **{"with": "minecraft:dye@15"})
        # (Wild it stands on grass; a field would count as built.)
        console(f"clear {name}", *[f"setblock {p[0]} {p[1] - 1} {p[2]} minecraft:grass" for p in places])
        await there(line, name)
        return [(await line.order("block", name=name, at=p)).get("meta") for p in places]

    go = routine(line, runner, name)
    for q in {}, {"want": "Natura:barleyFood@3"}:
        was = await ripen()
        await line.order("goto", name=name, to=[x - 3, Y, z], range=1)
        r = await go("harvest", at=places, ripe="Natura:N Crops@8", count=2, **q) if q else await go("gather", what="Natura:N Crops@8", count=2, near=places[0], radius=6)
        now = [(await line.order("block", name=name, at=p)).get("meta") for p in places]
        check(f"cotton: two picked are two got, and the plants stand ({q or 'counted by itself'})", was == [8, 8] and now == [6, 6] and r["state"] == "done" and r["result"]["got"] == 2, (was, now, r))
async def part_mend(line, x, z, runner):
    """On the full pack: a worn flint pickaxe is mended at the Tool Station, though other tables of the same block stand nearer."""
    name, table = "Menda", "TConstruct:ToolStationBlock"
    await floor(line, name, x, z)
    station, near = [x + 5, Y, z], [x + 2, Y, z]
    console(f"clear {name}", f"setblock {x + 5} {Y} {z} {table} 0", f"setblock {x + 2} {Y} {z} {table} 1", f"setblock {x + 2} {Y} {z + 2} {table} 10", f"setblock {x + 2} {Y} {z - 2} {table} 5",
            f"give {name} TConstruct:pickaxeHead 1 3", f"give {name} TConstruct:binding 1 0", f"give {name} minecraft:stick 1", f"give {name} minecraft:flint 4",
            *[f"setblock {x - 4} {Y} {z + j} minecraft:cobblestone" for j in range(-3, 4)])
    await there(line, name)
    await line.order("tend", name=name, at=station, put=[{"what": "TConstruct:pickaxeHead@3", "count": 1, "slot": 1}, {"what": "minecraft:stick", "count": 1, "slot": 2}, {"what": "TConstruct:binding@0", "count": 1, "slot": 3}], then=[{"slot": 0}])
    for j in range(-3, 4):
        r = await line.order("break", name=name, at=[x - 4, Y, z + j], built=True)
        if not r["ok"]:
            print("     ", r, flush=True)

    async def damage():
        return [i.get("tool", {}).get("Damage", 0) for i in (await line.order("state", name=name))["inventory"] if i["id"] == "TConstruct:pickaxe"]

    was = await damage()
    r = await line.order("mend", name=name, near=near)
    now = await damage()
    check("mend: the station among the other tables is found, and the pickaxe mended", len(was) == 1 and was[0] > 0 and r["ok"] and r["mended"] and len(now) == 1 and now[0] < was[0], (was, now, r))


async def part_ways(line, x, z, runner):
    """On the full pack 'ensure' goes the way that can be gone: its first recipes ask for twigs and giant logs."""
    name = "Ensa"
    await floor(line, name, x, z)
    store = [x - 4, Y, z - 4]
    console(f"clear {name}", f"setblock {store[0]} {Y} {store[2]} minecraft:chest", f"setblock {x + 4} {Y} {z - 4} minecraft:furnace",
            f"give {name} minecraft:log 32 1", f"give {name} minecraft:cobblestone 40", f"give {name} minecraft:flint 12", f"give {name} minecraft:coal 8")
    await there(line, name)
    await line.order("stow", name=name, near=store, radius=4)
    go = routine(line, runner, name)
    for kind in "minecraft:wooden_shovel", "minecraft:stick", "minecraft:wooden_pickaxe", "gregtech:gt.metatool.01@24":
        r = await go("ensure", seconds=120, items={kind: 1}, store=store, gather=False)
        check(f"ways: {kind} out of logs, stone and flint", r["state"] == "done", r)
    r = await go("ensure", seconds=120, items={"minecraft:paper": 1}, store=store, gather=False)
    check("ways: paper wants for a bucket of water and nothing else", r["state"] == "failed" and r["lacks"] == {"minecraft:water_bucket@0": 1}, r)


async def part_tidy(line, x, z, runner):
    """A top left hanging comes down, a tree that stands is left."""
    await floor(line, "Tess", x, z)
    store, top, tree = [x - 6, Y, z - 6], [(x + 4, Y + k, z + 4) for k in (5, 6, 7)], [(x - 4, Y + k, z + 4) for k in range(4)]
    console(f"setblock {x - 6} {Y} {z - 6} minecraft:chest", *[f"setblock {a} {b} {c} minecraft:log" for a, b, c in top + tree], "give Tess minecraft:dirt 48")
    await there(line, "Tess")
    await line.order("stow", name="Tess", what="minecraft:dirt", near=store, radius=4)
    r = await routine(line, runner, "Tess")("tidy", seconds=100, near=store, radius=16)
    h = (await line.order("store", name="Tess", near=store, radius=4)).get("holds", {})
    left = (await line.order("find", name="Tess", what="minecraft:log", radius=9))["nearest"]
    dirt = (await line.order("pulse"))["agents"]["Tess"]["carries"].get("minecraft:dirt@0", 0) + h.get("minecraft:dirt@0", 0)
    check(f"tidy: the hanging top is in the store, the tree stands, the dirt is all had back ({r.get('seconds')} s)", r["state"] == "done" and h.get("minecraft:log@0") == 3 and dirt == 48 and sum(b["at"][1] >= Y for b in left) == 4, (r, h, dirt, left))


async def part_scout(line, x, z, runner, memory):
    """On the ground, from the world's spawn: a pillar of diamond too far off to be seen from there."""
    memory.pop("looked", None)  # (Of another run, maybe in another world.)
    await line.order("spawn", name="Skye")
    px, py, pz = (await line.order("state", name="Skye"))["pos"]
    console(*[f"setblock {int(px) + 112} {k} {int(pz)} minecraft:diamond_block" for k in range(60, 110)])
    go = routine(line, runner, "Skye")
    r = await go("scout", seconds=150, what="minecraft:diamond_block", far=256, heading="east")
    check(f"scout: found what was out of sight ({r.get('seconds')} s)", r["state"] == "done" and abs(r["result"]["found"]["minecraft:diamond_block"][0] - int(px) - 112) < 2, r)


async def part_lives(line, x, z, runner):
    """Hungry, to work, dead, and back at work."""
    await floor(line, "Mort", x, z)
    store = [x - 6, Y, z - 6]
    console("difficulty 1", f"setblock {x - 6} {Y} {z - 6} minecraft:chest", *[f"setblock {x + i} {Y} {z + 6} minecraft:log" for i in range(-6, 7, 2)], "give Mort minecraft:bread 12")
    await there(line, "Mort")
    a = await line.order("stow", name="Mort", what="minecraft:bread", near=store, radius=4)
    check("lives: 12 bread in the store", a.get("ok"), a)
    console("effect Mort 17 3 100")
    body = {}
    for _ in range(50):
        await asyncio.sleep(0.2)
        body = (await line.order("pulse"))["agents"]["Mort"]
        if body["food"] <= 12:
            break
    console("effect Mort clear")
    hungry = body["food"]
    r = await routine(line, runner, "Mort")("gather", seconds=90, what="ore:logWood", count=2, store=store)
    body = (await line.order("pulse"))["agents"]["Mort"]
    check(f"lives: it ate before the work, and has bread along (food {hungry}, then {body['food']})", r["state"] == "done" and hungry <= 12 and body["food"] >= 15 and body["carries"].get("minecraft:bread@0", 0) >= 1, (r, body))
    told = []
    runner.hear(told.append)
    console("effect Mort 7 1 10")
    began = time.monotonic()
    while time.monotonic() - began < 40 and not any(e["event"] == "revived" and e["name"] == "Mort" for e in told):
        await asyncio.sleep(0.2)
    body = (await line.order("pulse"))["agents"]["Mort"]
    check(f"lives: dead, and brought back ({time.monotonic() - began:.1f} s)", any(e["event"] == "died" for e in told) and body["alive"], (told[-5:], body))
    r = await runner.order("start", body="Mort", routine="scout", args={"what": "minecraft:bedrock", "far": 32})
    check("lives: and takes work again", r["ok"], r)
    await runner.order("stop", body="Mort")
    console("difficulty 0")


async def part_cast(line, x, z, runner):
    """A smeltery of three by three with a table and a basin; a pickaxe head and a block of iron."""
    await floor(line, "Vera", x, z)
    sx, sz, up = x, z - 4, Y + 1
    walls = [(sx + i, sz + j) for i in (-1, 0, 1) for j in (-2, 2)] + [(sx + i, sz + j) for i in (-2, 2) for j in (-1, 0, 1)]
    special = {(sx - 2, sz), (sx - 1, sz + 2), (sx + 1, sz + 2), (sx + 2, sz)}
    console(*[f"setblock {sx + i} {Y} {sz + j} TConstruct:Smeltery 2" for i in (-1, 0, 1) for j in (-1, 0, 1)],
            *[f"setblock {i} {up} {j} TConstruct:Smeltery 2" for i, j in walls if (i, j) not in special],
            f"setblock {sx + 2} {up} {sz} TConstruct:LavaTank 0 replace {{hasFluid:1b,fluidName:\"lava\",amount:4000}}",
            *[f"setblock {sx + i} {up} {sz + 2} TConstruct:Smeltery 1" for i in (-1, 1)],
            f"setblock {sx - 1} {Y} {sz + 3} TConstruct:SearedBlock 0", f"setblock {sx + 1} {Y} {sz + 3} TConstruct:SearedBlock 2",
            *[f"setblock {sx + i} {up} {sz + 3} TConstruct:SearedBlock 1 replace {{Direction:3b}}" for i in (-1, 1)],
            f"setblock {sx - 2} {up} {sz} TConstruct:Smeltery 0 replace {{Direction:4b}}",
            f"setblock {x + 6} {Y} {z + 6} minecraft:chest 0 replace {{Items:[{{Slot:0b,id:265s,Count:12b,Damage:0s}}]}}",
            "give Vera TConstruct:metalPattern 1 2")
    await there(line, "Vera")
    await asyncio.sleep(2)
    store, table, basin = [x + 6, Y, z + 6], [sx - 1, Y, sz + 3], [sx + 1, Y, sz + 3]
    # (The controller looks west, away from where she stands: she walks by it once, as anybody would who is to use it.)
    await line.order("goto", name="Vera", to=[sx - 4, Y, sz], range=1)
    go = routine(line, runner, "Vera")
    print("     ", json.dumps(await line.order("recipes", what="TConstruct:pickaxeHead@2", machine="casting", limit=3))[:700])
    await go("bring_home", store=store, keep=[])

    async def held():
        return (await line.order("store", name="Vera", near=store, radius=4)).get("holds", {})

    r = await go("cast", seconds=150, what="TConstruct:pickaxeHead@2", metal="minecraft:iron_ingot", count=1, mb=144, into="casting table", cast="TConstruct:metalPattern@2", at=table, store=store)
    h = await held()
    check(f"cast: a pickaxe head, and the cast is back ({r.get('seconds')} s)", r["state"] == "done" and h.get("TConstruct:pickaxeHead@2") == 1 and h.get("TConstruct:metalPattern@2") == 1 and h.get("minecraft:iron_ingot@0") == 11, (r, h))
    r = await go("cast", seconds=150, what="minecraft:iron_block", metal="minecraft:iron_ingot", count=9, mb=1296, into="casting basin", at=basin, store=store)
    h = await held()
    check(f"cast: a block of iron in the basin ({r.get('seconds')} s)", r["state"] == "done" and h.get("minecraft:iron_block@0") == 1 and h.get("minecraft:iron_ingot@0") == 2, (r, h))


async def part_far(line, x, z, runner):
    """'gather' with a place: it goes there first, past what stands on the way; from near by it does not."""
    name = "Fara"
    await floor(line, name, x, z, half=15)
    for n, (sx, how) in enumerate(((-12, "20 blocks away"), (2, "6 blocks away"))):
        place, way = [x + 8, Y, z], [x - 8, Y, z + 3]
        logs = [[x + 8, Y, z + k] for k in (-1, 0, 1)]
        console(f"clear {name}", *(f"setblock {a} {b} {c} minecraft:log" for a, b, c in [way, *logs]), f"tp {name} {x + sx + .5} {Y} {z + .5}")
        await there(line, name)
        go = routine(line, runner, name)
        r = await go("gather", what="minecraft:log", count=3, near=place, radius=24, y=[Y, Y + 3])
        left = [(await line.order("block", name=name, at=p))["id"] for p in logs]
        w = (await line.order("block", name=name, at=way))["id"]
        check(f"far: from {how} the three by the place, and not the one on the way ({r.get('seconds')} s)", r["state"] == "done" and r["result"]["got"] == 3 and w == "minecraft:log" and "minecraft:log" not in left, (r, left, w))


async def main():
    line = await Line.open(PORT + 1000)
    log = ROOT / "scripts" / "runs"
    log.mkdir(exist_ok=True)
    r = Runner(PORT, log=log / f"{PORT}.jsonl")
    whole = asyncio.create_task(r.serve())
    await until(lambda: asyncio.sleep(0, r.line))
    runner = await Line.open(PORT + 2000)
    # (Somebody new comes in at the world's spawn, and about that the chunks are always loaded.)
    new = f"New{random.randrange(10 ** 6)}"
    px, _, pz = (await line.order("spawn", name=new))["pos"]
    await line.order("despawn", name=new)
    console("difficulty 0", "gamerule doMobSpawning false", "gamerule sendCommandFeedback false", "time set 1000")
    # (By the world's spawn, a new place each time: what was seen before is remembered.)
    sx, sz = SPAWN = (int(px) + random.randrange(-60, 20), int(pz) + random.randrange(-60, 20))
    print("at", SPAWN, flush=True)
    parts = {"line": lambda: part_line(line, sx, sz), "jobs": lambda: part_jobs(line, sx, sz), "errands": lambda: part_errands(line, sx + 76, sz, runner),
             "crowd": lambda: part_crowd(line, sx, sz + 40, runner),
             "more": lambda: part_more(line, sx, sz - 24, runner), "scout": lambda: part_scout(line, sx, sz, runner, r.memory), "machine": lambda: part_machine(line, sx - 40, sz + 24, runner), "cotton": lambda: part_cotton(line, sx, sz + 24, runner), "ways": lambda: part_ways(line, sx + 24, sz, runner), "far": lambda: part_far(line, sx, sz + 40, runner), "mend": lambda: part_mend(line, sx + 24, sz - 24, runner), "flint": lambda: part_flint(line, sx, sz + 24, runner), "bare": lambda: part_flint(line, sx + 24, sz + 24, runner, True), "tidy": lambda: part_tidy(line, sx - 40, sz - 24, runner), "lives": lambda: part_lives(line, sx - 40, sz, runner),
             "cast": lambda: part_cast(line, sx + 40, sz + 24, runner)}
    for p, e in zip(PARTS, await asyncio.gather(*(asyncio.wait_for(parts[p](), 400) for p in PARTS), return_exceptions=True)):
        if e is not None:
            import traceback
            traceback.print_exception(e)
            check(f"{p}: went through", False, repr(e))
    for n in list((await line.order("pulse"))["agents"]):
        await line.order("despawn", name=n)
    runner.close()
    whole.cancel()
    print("FAILED: " + "; ".join(failed) if failed else "all passed")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
