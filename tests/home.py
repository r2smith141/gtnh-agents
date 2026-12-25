#!/usr/bin/env python3
"""The agents' own home, their chests, and the small faults of the first day's play.

    tests/home.py [server directory] [port] [full]

On a floor of clay in the air an agent builds a hut of plain earth by hand, and is then sent for clay and dirt: none
may come out of the hut. Then chests that fill up, a table with no room for it, and furnaces with nothing said of the
fuel. With 'full' (the whole pack) a mortar that wears out as well. The server is commanded through the file its console
reads (console.in). Do not run it on a world that matters.
"""
import json, sys, time, urllib.request, urllib.error

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/base-lite"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25661
full = "full" in sys.argv
NAME, failed = "Homer", []


def ask(order, timeout=90, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines):
    with open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:700]), flush=True)
    if not ok:
        failed.append(what)


def me(order, **q):
    return ask(order, name=NAME, **q)


def do(order, wait=45, **q):
    r = me(order, wait=wait, **q)
    end = time.time() + 25
    while r.get("running") and time.time() < end:
        r = me("wait", wait=10)
    if r.get("running"):
        me("stop")
    return r


def kinds(x0, y0, z0, x1, y1, z1):
    return ask("region", box=[x0, y0, z0, x1, y1, z1])


def stands(was, box):
    """Whether what was seen of a box then is there now (a cell seen since is no change)."""
    now = kinds(*box)
    a, b = ([r["kinds"][i] for i in r["cells"]] for r in (was, now))
    return sorted({(p, q) for p, q in zip(a, b) if p != q and p != "unseen"})


def give(*what):
    console("clear " + NAME, *("give %s %s" % (NAME, w) for w in what))
    time.sleep(1.5)


def carried(kind):
    return sum(i["count"] for i in me("state")["inventory"] if i["id"] == kind)


# ---------------------------------------------------------------------------------------------- the floor
me("despawn")
s = me("spawn")
if not s.get("alive", True):
    me("respawn")
X, Z = int(me("state")["pos"][0]) // 16 * 16 + 2, int(me("state")["pos"][2]) // 16 * 16 + 2
Y = 150  # the floor's top block
console(*("setblock %d %d %d minecraft:clay" % (X + x, y, Z + z) for x in range(-6, 19) for z in range(-6, 19) for y in (Y - 1, Y)))
# (Bedrock under it: what is dropped into a hole must not fall to the world below, or it is gone after.)
console(*("setblock %d %d %d minecraft:bedrock" % (X + x, Y - 2, Z + z) for x in range(-6, 19) for z in range(-6, 19)))
time.sleep(3)
console("tp %s %d %d %d" % (NAME, X + 10, Y + 1, Z + 10))
time.sleep(3)
print("the floor is at", X, Y, Z, "the agent at", me("state")["pos"])

# ---------------------------------------------------------------------------------------------- the hut, by hand
give("minecraft:dirt 64", "minecraft:chest 1", "minecraft:furnace 1", "minecraft:crafting_table 1")
walls = [(x, y, z) for y in (1, 2) for x in range(5) for z in range(5) if (x in (0, 4) or z in (0, 4)) and (x, z) != (2, 4)]
roof = [(x, 3, z) for x in range(5) for z in range(5)]
orders = [{"order": "place", "at": [X + x, Y + y, Z + z], "what": "minecraft:dirt"} for x, y, z in walls]
orders += [{"order": "place", "at": [X + 1, Y + 1, Z + 1], "what": "minecraft:chest"}, {"order": "place", "at": [X + 1, Y + 1, Z + 3], "what": "minecraft:furnace"},
           {"order": "place", "at": [X + 3, Y + 1, Z + 1], "what": "minecraft:crafting_table"}]
orders += [{"order": "place", "at": [X + x, Y + y, Z + z], "what": "minecraft:dirt"} for x, y, z in roof]
for i in range(0, len(orders), 12):
    r = do("queue", orders=orders[i:i + 12])
    if not r["ok"]:
        print("building:", json.dumps(r)[:500])
do("goto", to=[X + 2, Y + 1, Z + 7])
time.sleep(2)
hut = [X, Y - 1, Z, X + 4, Y + 3, Z + 4]
stood = kinds(*hut)
print("the hut holds", {k: stood["cells"].count(i) for i, k in enumerate(stood["kinds"])})

r = me("base")
check("base tells of the agents' home", any(h[0] == X and h[3] == X + 4 for h in r.get("homes", [])), r)
r = me("break", at=[X, Y + 1, Z + 1], wait=20)
check("a wall is not broken without 'built'", not r["ok"] and "home" in r["error"], r)

print("-- sent for clay and dirt")
give("minecraft:diamond_shovel 1")
do("goto", to=[X + 2, Y + 1, Z + 2])  # (Standing in it, as on the day the floor was dug: its own clay is the nearest.)
r = do("gather", what="minecraft:clay", count=30, near=[X + 2, Y, Z + 2], radius=5, y=[Y - 3, Y + 5], ticks=1500)
check("clay is got from about the hut", r.get("broken", 0) > 10, r)
check("the hut and its floor stand as they stood (clay)", not stands(stood, hut), stands(stood, hut))
r = do("gather", what="minecraft:clay", count=6, near=[X + 2, Y, Z + 2], radius=2, y=[Y - 3, Y + 5], ticks=900)
check("clay from the floor alone: none is dug", not r["ok"] and r["broken"] == 0 and r.get("leftBuilt", 0) > 0, r)
r = do("gather", what="minecraft:dirt", count=4, near=[X + 2, Y, Z + 2], radius=5, y=[Y - 3, Y + 5], ticks=900)
check("dirt: the walls are left, and it says so", not r["ok"] and r.get("leftBuilt", 0) > 0 and r["broken"] == 0, r)
check("the hut stands as it stood (dirt)", not stands(stood, hut), stands(stood, hut))
r = do("goto", to=[X + 2, Y + 1, Z + 2])
check("the agent walks in by the doorway", r["ok"], r)
r = me("break", at=[X, Y + 2, Z + 1], built=True, wait=20)
check("with 'built' the home can be altered", r["ok"], r)
console("setblock %d %d %d minecraft:dirt" % (X, Y + 2, Z + 1))

# ---------------------------------------------------------------------------------------------- the chest
print("-- the chests")
AT = [X + 1, Y + 1, Z + 1]
give("minecraft:dirt 4", "minecraft:cobblestone 5")
r = do("tend", at=AT, put=["minecraft:dirt"])
give("minecraft:dirt 4", "minecraft:cobblestone 5", "minecraft:stick 3")
r = do("stow", near=[X + 2, Y + 1, Z + 2], radius=6)
check("a chest that holds one kind takes the others too", r["ok"] and carried("minecraft:cobblestone") == 0, r)
dyes = ["minecraft:dye 1 %d" % i for i in range(16)] + ["minecraft:wool 1 %d" % i for i in range(10)]
give(*dyes)
r = do("stow", near=[X + 2, Y + 1, Z + 2], radius=6)
check("a full chest says what would help", not r["ok"] and "carry a chest" in r["error"], r)
console("give %s minecraft:chest 1" % NAME)
time.sleep(1)
r = do("stow", near=[X + 2, Y + 1, Z + 2], radius=6)
check("a chest carried is put down beside the full one, and filled", r["ok"] and "newChest" in r, r)
SECOND = r.get("newChest") or AT
r = do("goto", to=[X + 2, Y + 1, Z + 7])
check("the way out is not shut by it", r["ok"], r)

CX, CZ = X + 10, Z + 1  # a chest of the agents', the first place beside it (north) seen through glass but not to be got at
give("minecraft:chest 1")
r = do("place", at=[CX, Y + 1, CZ], what="minecraft:chest")
time.sleep(2)
glass = [(CX + dx, y, CZ - 1 + dz) for y in (Y + 1, Y + 2) for dx in (-1, 0, 1) for dz in (-1, 0, 1) if (dx, dz) not in ((0, 0), (0, 1))]
console(*("setblock %d %d %d minecraft:glass" % c for c in glass + [(CX, Y + 3, CZ - 1), (CX, Y + 2, CZ)]))
do("goto", to=[CX + 3, Y + 1, CZ])
give(*(dyes + ["minecraft:stone"]))
r = do("stow", near=[CX, Y + 1, CZ], radius=2)
print("filled:", r["ok"], ask("region", box=[CX, Y + 1, CZ - 1, CX, Y + 1, CZ - 1])["kinds"])
give("minecraft:sand 3", "minecraft:chest 1")
r = do("stow", near=[CX, Y + 1, CZ], radius=2, wait=60)
check("one place not to be got at, the next is taken", r["ok"] and "newChest" in r and r["newChest"] != [CX, Y + 1, CZ - 1], r)
PXC, PZC = X + 12, Z + 7  # a player's (no agent put it down), full
console("setblock %d %d %d minecraft:chest 0 replace {Items:[%s]}" % (PXC, Y + 1, PZC, ",".join("{Slot:%db,id:3s,Count:64b,Damage:0s}" % i for i in range(27))))
do("goto", to=[PXC, Y + 1, PZC + 3])
give("minecraft:sand 3", "minecraft:chest 1")
r = do("stow", near=[PXC, Y + 1, PZC], radius=2)
check("no chest is put against a player's", not r["ok"] and "newChest" not in r and carried("minecraft:chest") == 1, r)

# ---------------------------------------------------------------------------------------------- smelting
print("-- the furnace")
give("minecraft:cobblestone 3", "minecraft:log 4")
r = do("smelt", what="minecraft:cobblestone", stay=True, near=[X + 2, Y + 1, Z + 2])
check("with no fuel named and no coal, logs are burnt", r["ok"] and carried("minecraft:stone") == 3, r)
give("minecraft:log 4")
r = do("smelt", what="minecraft:log", stay=True, near=[X + 2, Y + 1, Z + 2])
check("but not the logs that are to be smelted", not r["ok"] and "would burn" not in r["error"] or not r["ok"] and carried("minecraft:log") == 4, r)
give("minecraft:cobblestone 3", "minecraft:planks 4")
r = do("smelt", what="minecraft:cobblestone", stay=True, near=[X + 2, Y + 1, Z + 2])
check("what else would burn is told", not r["ok"] and "minecraft:planks@0" in r["error"], r)

# ---------------------------------------------------------------------------------------------- the table
print("-- a table with no room for it")
PX, PZ = X + 16, Z + 16  # a pillar's top, with nothing round it: 13 blocks from the hut's table
console(*("setblock %d %d %d minecraft:air" % (PX + dx, y, PZ + dz) for dx in range(-5, 3) for dz in range(-5, 3) for y in (Y - 2, Y - 1, Y) if (dx, dz) != (0, 0)))
console(*("setblock %d %d %d minecraft:clay" % (PX - d, Y, PZ) for d in range(1, 6)))
time.sleep(2)
give("minecraft:cobblestone 8", "minecraft:crafting_table 1", *(["minecraft:flint 3"] if full else []))  # (The pack's furnace takes flint.)
console("tp %s %d %d %d" % (NAME, PX, Y + 1, PZ))
# (A walk one block wide, and carpets on it, which a table cannot be put in place of.)
console(*("setblock %d %d %d minecraft:carpet" % (PX - d, Y + 1, PZ) for d in range(0, 6)))
time.sleep(2)
r = do("craft", what="minecraft:furnace")
check("the table seen farther off is gone to", r["ok"] and carried("minecraft:furnace") == 1, r)

# ---------------------------------------------------------------------------------------------- crops
print("-- a crop's growth")
console("setblock %d %d %d minecraft:farmland 7" % (X + 8, Y, Z + 2), "setblock %d %d %d minecraft:wheat 5" % (X + 8, Y + 1, Z + 2))
time.sleep(1)
do("goto", to=[X + 8, Y + 1, Z + 5])
time.sleep(3)
r = me("find", what="minecraft:wheat", radius=16)
check("find tells the block's own number", r["count"] == 1 and r["nearest"][0].get("blockMeta", r["nearest"][0]["meta"]) == 5, r)
r = me("find", what="minecraft:wheat@7", radius=16)
check("and unripe wheat is not ripe wheat", r["count"] == 0, r)
# (A log laid on its side: 5 in the world, 1 as the thing in a hand.)
console("setblock %d %d %d minecraft:log 5" % (X + 9, Y + 1, Z + 2))
time.sleep(3)
r = me("find", what="minecraft:log@5", radius=16)
check("both numbers are told where they differ", r["count"] == 1 and (r["nearest"][0]["meta"], r["nearest"][0].get("blockMeta")) == (1, 5), r)

# ---------------------------------------------------------------------------------------------- behind their backs
print("-- what is done to the home out of the agents' sight")
do("goto", to=[X + 9, Y + 1, Z + 6])
do("look", at=[X + 14, Y + 1, Z + 6])
homes = lambda: [h for h in me("base").get("homes", []) if h[0] == X and h[3] == X + 4]
check("the home is there still", homes(), me("base"))
console(*("setblock %d %d %d minecraft:air" % c for c in [tuple(AT), tuple(SECOND), (X + 1, Y + 1, Z + 3), (X + 3, Y + 1, Z + 1)]))
time.sleep(8)
check("its chests gone with nobody there: nothing is told of it", homes(), me("base"))
r = me("break", at=[X + 4, Y + 1, Z + 2], wait=20)
check("and its wall is refused as before", not r["ok"] and "home" in r["error"], r)
do("goto", to=[X + 2, Y + 1, Z + 2])
time.sleep(8)
check("seen to be gone, it is a home no more", not homes(), me("base"))

if full:
    print("-- a tool that wears out")
    MORTAR = "gregtech:gt.metatool.01"
    give("%s 1 24 {GT.ToolStats:{MaxDamage:100L,Damage:50L}}" % MORTAR, "minecraft:log 32")
    print("carried:", [(i["label"], i["count"]) for i in me("state")["inventory"]])
    r = do("craft", what="gregtech:gt.metaitem.01@2809", count=40, near=[X + 2, Y + 1, Z + 2])
    check("the answer says the mortar wore out", "Mortar" in json.dumps(r) and ("wornOut" in r or "worn out" in r.get("error", "")), r)
    r = do("craft", what="gregtech:gt.metaitem.01@2809", count=2)
    check("without one, it is the tool that is missing", not r["ok"] and "Mortar" in r["error"], r)

me("despawn")
print("%d failed" % len(failed) if failed else "all passed")
sys.exit(1 if failed else 0)
