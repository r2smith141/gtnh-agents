"""The first tools of the pack: flint pickaxes (shovels, hatchets) of Tinkers' Construct, out of logs, flint, clay, cobblestone
and string. What stands of the three tables about the store is used, what is missing of them is built; patterns, blank or cut,
paper, pulp and parts that lie in the store are used first. What is short is told all at once, before anything is made.
One body makes them for all. What lies in a table's window anybody can take, so whoever is at one has his turn at it (`body.turn`):
others come to mend their pickaxes at the Tool Station meanwhile."""
from gtnh import Failed
from gtnh.ground import Ground

LONG = True

BLANK, PAPER, PULP = "TConstruct:blankPattern@0", "minecraft:paper", "gregtech:gt.metaitem.01@2809"
MORTAR, MALLET = "gregtech:gt.metatool.01@24", "gregtech:gt.metatool.01@14"
EMPTY, FULL, RAW = "IguanaTweaksTConstruct:clayBucketFired", "IguanaTweaksTConstruct:clayBucketWater", "IguanaTweaksTConstruct:clayBucketUnfired"
LOG, PLANK, STICK, FLINT, CLAY = "ore:logWood", "ore:plankWood", "minecraft:stick", "minecraft:flint", "minecraft:clay_ball"
STONE, COBBLE, GRAVEL, STRING = "ore:stone", "minecraft:cobblestone", "minecraft:gravel", "minecraft:string"
COTTON, FLAX = "Natura:barleyFood@3", "BiomesOPlenty:foliage@3"
BENCH, FURNACE = "minecraft:crafting_table", "minecraft:furnace"
TABLE = "TConstruct:ToolStationBlock"
STATION, BUILDER, STENCIL = f"{TABLE}@0", "|".join(f"{TABLE}@{i}" for i in (1, 2, 3, 4)), "|".join(f"{TABLE}@{i}" for i in (10, 11, 12, 13))
BINDING, BINDING_CUT = "TConstruct:binding@0", "TConstruct:woodPattern@9"
# What each is: the pattern of its head, the head, whether it takes a binding.
TOOLS = {"pickaxe": ("TConstruct:woodPattern@2", "TConstruct:pickaxeHead@3", True),
         "shovel": ("TConstruct:woodPattern@3", "TConstruct:shovelHead@3", False),
         "hatchet": ("TConstruct:woodPattern@4", "TConstruct:hatchetHead@3", False)}
WOODS = [f"minecraft:log@{i}" for i in range(4)]  # (Barricades there are of these four only.)
BARRICADES = [f"TConstruct:trap.barricade.{w}" for w in ("oak", "spruce", "birch", "jungle")]
FENCES = ["minecraft:fence@0"] + [f"ExtraTrees:fence@{i}" for i in range(1, 6)]
DRY = [62, 255]  # gravel and clay are dug only from the water's top up: under it bodies drown
GRINDS, GRIND = 32, 400  # what a flint mortar is good for, and what one grinding wears of it
KINDS = [BLANK, PAPER, PULP, MORTAR, MALLET, EMPTY, FULL, RAW, "minecraft:bucket", "minecraft:water_bucket", LOG, PLANK, STICK, FLINT, CLAY, STONE, COBBLE, GRAVEL,
         STRING, COTTON, FLAX, BENCH, FURNACE, STATION, BUILDER, STENCIL, BINDING, BINDING_CUT, "ore:fenceWood", "minecraft:coal", *WOODS, *BARRICADES, *(k for t in TOOLS.values() for k in t[:2])]


def up(n, by):
    return -(-n // by)


async def run(body, count=1, what="pickaxe", store=None, at=None, gather=False):
    tools = {what: count} if isinstance(what, str) else dict(what)
    if odd := [t for t in tools if t not in TOOLS]:
        raise Failed(f"no way to make {', '.join(odd)}: {', '.join(TOOLS)} there are", "args")
    home = at or store or [int(v // 1) for v in (await body.pulse())["pos"]]
    stands, made = {}, {}

    async def look():
        for name, kind in (("station", STATION), ("builder", BUILDER), ("stencil", STENCIL), ("furnace", FURNACE), ("bench", BENCH)):
            near = [h for h in await body.find(kind, radius=32, limit=4) if max(abs(h["at"][0] - home[0]), abs(h["at"][1] - home[1]), abs(h["at"][2] - home[2])) <= 16]
            stands[name] = near[0]["at"] if near else None

    async def craft(kind, n=1):
        a = await body.order("craft", what=kind, count=n)
        return a

    async def one_of(kinds, n=1):
        """The first of these that can be made of what is carried."""
        for k in kinds:
            a = await body.attempt("craft", what=k, count=n)
            if a.get("ok"):
                return k
            if a["kind"] in ("died", "busy"):
                break
        raise Failed(a["error"], a["kind"], a.get("lacks"), answer=a)

    async def put_down(kind, name):
        """On free ground by the store, with a cell to walk between."""
        far = sorted(((x, z) for x in range(-5, 6) for z in range(-5, 6) if (x + home[0]) % 2 == 0 and (z + home[2]) % 2 == 0 and max(abs(x), abs(z)) > 1), key=lambda c: c[0] ** 2 + c[1] ** 2)
        a, ground = None, Ground(body, home)
        for dx, dz in far:
            for dy in (0, 1, -1):
                cell = [home[0] + dx, home[1] + dy, home[2] + dz]
                b, over, under = [await body.block([cell[0], cell[1] + i, cell[2]]) for i in (0, 1, -1)]
                if not (b.get("air") and over.get("air")) or under.get("air", True) or not under.get("hardness", 0) or "tile" in under or under["id"] == BENCH or not await ground.fits(*cell):
                    continue
                a = await body.attempt("place", at=cell, what=kind)
                if a.get("ok"):
                    stands[name] = cell
                    return cell
                if a["kind"] in ("died", "busy"):
                    raise Failed(a["error"], a["kind"], answer=a)
                break
        raise Failed(f"no free ground for the {name} within 5 blocks of {home}" + (f" ({a['error']})" if a else ""), "full")

    async def wear():
        """How many grindings are left in the mortars carried."""
        return sum(max(0, i["tool"]["MaxDamage"] - i["tool"].get("Damage", 0)) // GRIND for i in (await body.state())["inventory"]
                   if f"{i['id']}@{i['meta']}" == MORTAR and i.get("tool", {}).get("MaxDamage"))

    async def reckon():
        """What it takes, from the end back: what to bring out of the store, what to do, and what there is not."""
        carried, stored = (await body.counts(KINDS), {}) if not store else (await body.stock(store, *KINDS))[:2]
        has = {k: carried.get(k, 0) + stored.get(k, 0) for k in KINDS}
        used = dict.fromkeys(KINDS, 0)

        def take(kind, n):
            """So many of what is there; how many are still to be made."""
            u = min(max(0, has[kind] - used[kind]), max(0, n))
            used[kind] += u
            return max(0, n) - u

        do, lacks, first = {}, {}, 0
        do["heads"] = {t: take(TOOLS[t][1], n) for t, n in tools.items()}
        do["bindings"] = take(BINDING, sum(n for t, n in tools.items() if TOOLS[t][2]))
        cut = [TOOLS[t][0] for t, n in do["heads"].items() if n] + ([BINDING_CUT] if do["bindings"] else [])
        do["cut"] = [k for k in cut if take(k, 1)]
        need = [n for n, k, w in (("station", STATION, True), ("builder", BUILDER, bool(cut)), ("stencil", STENCIL, bool(do["cut"]))) if w and not stands[n] and take(k, 1)]
        do["tables"] = need
        do["blanks"] = take(BLANK, len(need) + len(do["cut"]))
        do["rounds"] = up(take(PAPER, 4 * do["blanks"]), 2)
        do["pulp"] = take(PULP, 8 * do["rounds"])
        bucket = next((k for k in (EMPTY, FULL, "minecraft:bucket", "minecraft:water_bucket") if has[k]), None)
        do["bucket"] = do["fire"] = False
        clay = 0
        if do["rounds"]:
            if bucket:
                take(bucket, 1)
            else:
                do["fire"] = True
                if take(RAW, 1):
                    do["bucket"], clay = True, 20
                    lacks[CLAY] = take(CLAY, 20)
        grinds = up(do["pulp"], 2) + clay
        if grinds and has[MORTAR]:
            take(MORTAR, has[MORTAR])
        do["mortars"] = up(max(0, grinds - await wear()), GRINDS) if grinds else 0
        do["stone"] = take(STONE, 5 * do["mortars"])
        fires = do["stone"] + do["fire"]
        do["furnace"] = bool(fires) and not stands["furnace"] and bool(take(FURNACE, 1))
        lacks[COBBLE] = take(COBBLE, do["stone"] + 6 * do["furnace"])
        do["mallet"] = bool(need) and bool(take(MALLET, 1))
        # (One goes into the Tool Station; one is to work at, if none stands here, and stays; one is for the water's side.)
        do["bench"] = not stands["bench"] and bool(need or do["mortars"] or do["furnace"] or do["blanks"])
        benches = do["benches"] = take(BENCH, ("station" in need) + do["bench"] + bool(do["rounds"]))
        do["fences"] = take("ore:fenceWood", 2) if "stencil" in need else 0
        do["barricades"] = max(0, 2 - max(has[b] for b in BARRICADES)) if "builder" in need else 0
        for b in BARRICADES:
            if "builder" in need and has[b]:
                take(b, 2)
        string = do["string"] = take(STRING, do["barricades"])
        for kind, each in ((COTTON, 3), (FLAX, 9)):
            n = min(string, has[kind] // each)
            take(kind, each * n)
            string -= n
        do["string"] -= string
        lacks[STRING] = string
        sticks = take(STICK, 4 * ("station" in need) + 3 * ("builder" in need) + 3 * ("stencil" in need) + 6 * do["fences"] + do["mallet"] + sum(tools.values()))
        planks = take(PLANK, 2 * up(sticks, 2) + 6 * do["mallet"] + 3 * do["fences"] + do["bindings"])
        if do["barricades"]:
            # (Of one kind of wood. The most there is of; else any of the four will do.)
            wood = max(WOODS, key=lambda k: has[k])
            lacks["|".join(WOODS) if not has[wood] else wood] = take(wood, 4 * do["barricades"])
            used[LOG] += used[wood]
            first = used[wood]
        coal = has["minecraft:coal"] and fires
        if coal:
            take("minecraft:coal", up(fires, 8) + 1)
        logs = up(planks, 2) + 2 * benches + up(do["pulp"], 2) + (0 if coal or not fires else up(2 * fires, 3) + 1)
        # (Planks go by twos of a kind, and fences want three of one kind: a little over.)
        lacks[LOG] = take(LOG, logs + (2 if planks else 0))
        flint = take(FLINT, sum(do["heads"].values()) + 2 * benches + 2 * do["mortars"] + 3 * do["furnace"])
        gravel = min(3 * flint, max(0, has[GRAVEL]) // 3 * 3)
        take(GRAVEL, gravel)
        lacks[FLINT] = flint - gravel // 3
        do["flint"] = gravel // 3
        used[LOG] -= first  # (Fetched by their own name.)
        return do, {k: n for k, n in lacks.items() if n > 0}, {k: n - carried.get(k, 0) for k, n in used.items() if n > carried.get(k, 0)}

    async def go_and_get(lacks):
        for kind, n in lacks.items():
            body.say(f"getting {n} {kind}")
            if kind == FLINT:
                await body.attempt("gather", what=GRAVEL, count=3 * n, radius=96, y=DRY)
            elif kind == CLAY:
                await body.attempt("gather", what="minecraft:clay", count=n, want=CLAY, radius=96, y=DRY)
            elif kind == COBBLE:
                if not await body.count("minecraft:wooden_pickaxe"):
                    if await body.count(LOG) < 4:
                        await body.attempt("gather", what=LOG, count=4, radius=96)
                    await craft("minecraft:wooden_pickaxe")
                await body.attempt("gather", what="minecraft:stone", count=n, want=COBBLE, radius=96)
            elif kind == STRING:
                # (Of flax nine, of cotton three.)
                if await body.find("BiomesOPlenty:foliage@3", radius=96, limit=1):
                    await body.attempt("gather", what="BiomesOPlenty:foliage@3", count=9 * n, radius=96)
            else:
                await body.attempt("gather", what=kind, count=n, radius=96)

    async def water():
        """A bucket filled, and by the water a bench to work at."""
        pail = EMPTY if await body.count(EMPTY) else "minecraft:bucket"
        if await body.count(f"{FULL}|minecraft:water_bucket"):
            return
        await body.order("use", on="minecraft:water", with_=pail, times=1, radius=64)

    async def paper(rounds):
        if not await body.find("minecraft:water", radius=64, limit=1):
            raise Failed("no water has been seen within 64 blocks, and paper takes a bucket of it", "unseen", {"minecraft:water": rounds})
        bench = None
        for i in range(rounds):
            body.say(f"paper: {2 * i} of {2 * rounds}")
            await water()
            if not bench and not await body.find(BENCH, radius=6, limit=1) and await body.count(BENCH):
                bench = await near_by(BENCH)
            await craft(PAPER, 2)
        if bench:
            await body.attempt("break", at=bench)  # (Refused among what is built: then it stays.)

    async def near_by(kind):
        """A thing put down on dry ground where the body stands; None if it will not go (craft finds a place itself then)."""
        x, y, z = (int(v // 1) for v in (await body.pulse())["pos"])
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1), (2, 0), (-2, 0), (0, 2), (0, -2)):
            cell = [x + dx, y, z + dz]
            if (await body.block(cell)).get("air") and (await body.block([cell[0], y - 1, cell[2]])).get("hardness", 0):
                a = await body.attempt("place", at=cell, what=kind)
                if a.get("ok"):
                    return cell
        return None

    # ---- what there is, and what there is not

    await body.come_to(home)
    await look()
    if store and (await body.stock(store, MORTAR))[1][MORTAR]:
        await body.fetch(store, {MORTAR: 8})  # (How worn they are shows only in the hand.)
    do, lacks, fetch = await reckon()
    for _ in range(3 if gather else 0):
        if not lacks:
            break
        await go_and_get(lacks)
        await body.come_to(home)
        do, lacks, fetch = await reckon()
    if lacks:
        if store:
            await body.attempt("stow", what=MORTAR, near=store, radius=16)
        raise Failed("short of " + ", ".join(f"{n} {k}" for k, n in lacks.items()), "missing", lacks)
    if store and fetch:
        body.say("fetching what it takes")
        got = await body.fetch(store, fetch)
        body.got(fetched=got)

    # ---- the makings

    if do["flint"]:
        await craft(FLINT, do["flint"])
    if do["benches"]:
        await craft(BENCH, do["benches"])
    # (Left standing by the store: put down and taken up for each thing made, it takes five seconds a time.)
    if do["bench"]:
        await put_down(BENCH, "bench")
    if do["furnace"]:
        await craft(FURNACE)
    if (do["stone"] or do["fire"]) and not stands["furnace"]:
        await put_down(FURNACE, "furnace")
    if do["stone"]:
        await body.do("smelt", what=COBBLE, count=do["stone"], store=None, furnaces=stands["furnace"])
    for _ in range(do["mortars"]):
        await craft(MORTAR)
    if do["bucket"]:
        await craft(RAW)
    if do["fire"]:
        await body.do("smelt", what=RAW, count=1, store=None, furnaces=stands["furnace"])
    if do["pulp"]:
        body.say(f"grinding {do['pulp']} wood pulp")
        await craft(PULP, do["pulp"])
    if do["rounds"]:
        await paper(do["rounds"])
        await body.come_to(home)
    if do["blanks"]:
        await craft(BLANK, do["blanks"])
    if do["mallet"]:
        await craft(MALLET)
    if "stencil" in do["tables"]:
        for _ in range(do["fences"]):
            await one_of(FENCES)
        await one_of(STENCIL.split("|"))
    if "builder" in do["tables"]:
        if do["string"]:
            await craft(STRING, do["string"])
        if do["barricades"]:
            await one_of(BARRICADES, do["barricades"])
        await one_of(BUILDER.split("|"))
    if "station" in do["tables"]:
        await craft(STATION)
    for name, kind, wanted in (("stencil", STENCIL, do["cut"]), ("builder", BUILDER, any(do["heads"].values()) or do["bindings"]), ("station", STATION, True)):
        if wanted and not stands[name]:
            await put_down(kind, name)

    # ---- at the tables

    for kind in do["cut"]:
        body.say(f"cutting {kind}")
        async with body.turn("stencil table"):
            await body.tend(stands["stencil"], put=[{"what": BLANK, "count": 1, "slot": 0}], keep=True)
            await body.order("choose", what=kind)
            await body.click(1, mode=1)
            await body.order("close")
        if not await body.count(kind):
            raise Failed(f"the Stencil Table did not give {kind}", "other")

    async def parts(pattern, of, n, made_of, row):
        """So many parts at the Part Builder; 'row' is which of its two patterns is used, their slots beside each other.
        Its slot takes one kind of a thing at a time, and planks may be of several woods: what one kind falls short of, the next makes."""
        have, short = await body.count(made_of) + n, n
        async with body.turn("part builder", most=180):
            await body.tend(stands["builder"], take=["all"])
            while short > 0 and await body.count(of):
                await body.tend(stands["builder"], put=[{"what": pattern, "count": 1, "slot": row}, {"what": of, "count": min(short, 64), "slot": 2 + row}])
                for _ in range(2 * short + 2):
                    a = await body.tend(stands["builder"], take=[{"slot": 4 + 2 * row}, {"slot": 5 + 2 * row}])
                    if not a["took"] or await body.count(made_of) >= have:
                        break
                await body.tend(stands["builder"], take=["all"])
                was, short = short, have - await body.count(made_of)
                if short >= was:
                    break
        if short > 0:
            raise Failed(f"the Part Builder gave too few {made_of}: {n - short} of {n}", "other")

    if (short := sum(do["heads"].values()) - await body.count(FLINT)) > 0:
        raise Failed(f"short of {short} {FLINT} for the heads: some went elsewhere on the way", "missing", {FLINT: short})
    for t, n in do["heads"].items():
        if n:
            await parts(TOOLS[t][0], FLINT, n, TOOLS[t][1], 0)
    if do["bindings"]:
        woods = [f"minecraft:planks@{i}" for i in range(6)] + [PLANK]
        while (few := do["bindings"] - await body.count(PLANK)) > 0:
            # (Of one wood, if there are the logs for it; else a log's worth at a time, of whichever there is.)
            try:
                await one_of(woods, few)
            except Failed as f:
                if few <= 2 or f.kind in ("died", "busy"):
                    raise
                await one_of(woods, 2)
        await parts(BINDING_CUT, PLANK, do["bindings"], BINDING, 1)
    sticks = sum(tools.values()) - await body.count(STICK)
    if sticks > 0:
        await craft(STICK, sticks)
    for t, n in tools.items():
        for i in range(n):
            body.say(f"putting a {t} together, {i + 1} of {n}")
            put = [{"what": TOOLS[t][1], "count": 1, "slot": 1}, {"what": STICK, "count": 1, "slot": 2}] + ([{"what": BINDING, "count": 1, "slot": 3}] if TOOLS[t][2] else [])
            # (A turn for each, so that nobody with a worn pickaxe waits for all of them.)
            async with body.turn("tool station"):
                await body.tend(stands["station"], take=["all"])
                a = await body.tend(stands["station"], put=put, then=[{"slot": 0}])
            if not a["took"]:
                raise Failed(f"the Tool Station made no {t} of {', '.join(a['put'])}", "other")
            for k, m in a["took"].items():
                made[k] = made.get(k, 0) + m
            body.got(made=made)
    out = {"made": made, "tables": {k: v for k, v in stands.items() if v}}
    if store:
        body.say("putting it in the store")
        # The tools first, then what makes the next ones, and what was left over last: a chest may be all but full.
        turns = (tuple(made), ("TConstruct:", "gregtech:gt.metatool.01", "IguanaTweaksTConstruct:"),
                 ("ExtraTrees:fence", "minecraft:fence", PULP, STICK, "minecraft:planks", PAPER, FLINT, "minecraft:log", BENCH, STRING))
        full = False
        for turn in turns:
            ours = [k for k in (await body.pulse())["carries"] if k.startswith(turn)]
            try:
                await body.stow(store, ours)
            except Failed as f:
                if f.kind != "full":
                    raise
                full = True
        if full:
            # (The tools are made: the job is done, and is not to be done again for want of room.)
            every = tuple(p for turn in turns for p in turn)
            out["in_hand"] = {k: n for k, n in (await body.pulse())["carries"].items() if k.startswith(every)}
            out["note"] = "the chests are full: what is in in_hand found no room"
    return out
