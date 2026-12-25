#!/usr/bin/env python3
"""What the agents may know: only what one of them has seen (sight/Sight.java).

    tests/sight.py [server directory] [port]

A stone box is put up in the air with an agent in a cell inside it, an ore buried beside the cell and a sealed room
behind a wall. None of the orders may tell of either until a face is opened. The server is commanded through the file
its console reads (console.in, see run-headless.sh). Do not run it on a world that matters: it leaves its box there.
"""
import json, sys, time, urllib.request

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/test-server"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25620
NAME, failed = "Peeker", []
ORE, TREASURE = "minecraft:diamond_ore", "minecraft:gold_block"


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
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:600]), flush=True)
    if not ok:
        failed.append(what)


def me(order, **q):
    return ask(order, name=NAME, **q)


def cell(x, y, z):
    r = ask("region", box=[x, y, z, x, y, z])
    return r["kinds"][0]


def unseen(x0, y0, z0, x1, y1, z1):
    return ask("region", box=[x0, y0, z0, x1, y1, z1])["kinds"] == ["unseen"]


def near(what):
    return me("find", what=what, radius=12, y=[Y - 6, Y + 12]).get("count")


me("despawn")
# Deep in the rock under the world's spawn (those chunks are always loaded), where nobody has seen anything yet: a new
# place each time, for what an earlier run saw is remembered.
SX, SZ = (int(v) for v in sys.argv[3:5]) if len(sys.argv) > 4 else (134, -71)


def fresh_place():
    for y in (14, 26, 38):
        for dx in (0, 20, -20, 40, -40):
            for dz in (0, 16, -16, 32, -32):
                x, z = SX + dx, SZ + dz
                if unseen(x - 6, y - 2, z - 6, x + 16, y + 8, z + 6):
                    return x, y, z
    sys.exit("no unseen place left under the spawn: use a fresh world")


X, Y, Z = fresh_place()
print("the box is at", X, Y, Z)

# The box, x -4..14, y 0..6, z -4..4 about X Y Z. The agent's cell is X, Y+1..Y+2, Z.
ore, room = (X + 2, Y + 2, Z), (X + 6, Y + 1, Z)
lines = []
for x in range(-4, 15):
    for y in range(0, 7):
        for z in range(-4, 5):
            at = (X + x, Y + y, Z + z)
            b = "minecraft:stone"
            if at in ((X, Y + 1, Z), (X, Y + 2, Z)):
                b = "minecraft:air"
            if at == ore:
                b = ORE
            if x in (10, 11) and y in (1, 2) and z in (-1, 0, 1):
                b = "minecraft:lava"
            if x == 13 and y in (1, 2) and z == 0:
                b = "minecraft:air"
            if x in (5, 6, 7) and y in (1, 2) and z in (-1, 0, 1):
                b = "minecraft:air"
            if at == (X + 7, Y + 1, Z + 1):
                b = TREASURE
            if b != "minecraft:air" or y in (1, 2):
                lines.append("setblock %d %d %d %s" % (*at, b))
# (Built with nobody about, or it would be seen going up: the agent is out of the world meanwhile.)
me("despawn")
console(*lines)
time.sleep(6)
me("spawn", at=[X + 0.5, Y + 1.0, Z + 0.5])
time.sleep(4)
s = me("state")
if not s["alive"]:
    me("respawn")
    console("tp %s %d %d %d" % (NAME, X, Y + 1, Z))
    time.sleep(3)
    s = me("state")
deaths = s["deaths"]
check("the agent stands in its cell", abs(s["pos"][0] - X - 0.5) < 0.4 and abs(s["pos"][1] - Y - 1) < 0.2, s["pos"])
check("the cell's wall is seen", cell(X + 1, Y + 2, Z).startswith("minecraft:stone"), cell(X + 1, Y + 2, Z))

print("-- shut in")
check("find: no ore", near(ORE) == 0, near(ORE))
check("find: no treasure in the sealed room", near(TREASURE) == 0)
check("region: the ore's cell is unseen", cell(*ore) == "unseen", cell(*ore))
check("region: the sealed room is unseen", cell(*room) == "unseen", cell(*room))
r = me("block", at=list(ore))
check("block: tells nothing", r.get("seen") is False and "id" not in r, r)
r = me("ground", at=[X + 6, Z], radius=2)
for i, row in enumerate(r["rows"]):
    for j, c in enumerate(row):
        x, z = r["west"] + j, r["north"] + i
        if unseen(x, 0, z, x, 255, z) and c != "?":
            check("ground: a column nobody has seen", False, [x, z, c])
r = me("gather", what=ORE, count=1, radius=12, y=[Y - 6, Y + 12], wait=30)
check("gather: has seen none", not r["ok"] and "seen" in r["error"], r)
r = me("dig", at=list(ore), wait=10)
check("dig: does not say what is there", not r["ok"] and "nobody has seen" in r["error"], r)
r = me("break", at=list(ore), wait=10)
check("break: does not say what is there", not r["ok"] and "nobody has seen" in r["error"], r)
a = me("goto", to=[room[0] + 0.5, room[1], room[2] + 0.5], walk=True, wait=20)
b = me("goto", to=[X - 2.5, Y + 1, Z + 0.5], walk=True, wait=20)
cut = lambda r: r.get("error", "").split(":", 1)[-1]
check("goto: a sealed room and solid rock are answered alike", not a["ok"] and not b["ok"] and cut(a) == cut(b), [a, b])

print("-- a face opened")
console("setblock %d %d %d minecraft:air" % (X + 1, Y + 2, Z))
time.sleep(2)
check("find: the ore", near(ORE) == 1, near(ORE))
check("region: the ore's cell", cell(*ore).startswith(ORE), cell(*ore))
check("find: still no treasure", near(TREASURE) == 0)
check("region: the room is unseen still", cell(*room) == "unseen", cell(*room))

print("-- shut again, and changed behind the wall")
console("setblock %d %d %d minecraft:stone" % (X + 1, Y + 2, Z), "setblock %d %d %d minecraft:gold_block" % ore)
time.sleep(2)
check("region: it is remembered as it was seen", cell(*ore).startswith(ORE), cell(*ore))
check("find: the change is not known", near(TREASURE) == 0)
console("setblock %d %d %d %s" % (*ore, ORE))

print("-- a way dug on through what is not seen")
# (A Tinkers one: no other digs in this pack.)
console('give %s TConstruct:pickaxe 1 0 {InfiTool:{Head:2,RenderHead:2,Handle:0,RenderHandle:0,Accessory:0,RenderAccessory:0,'
        'BaseDurability:900,TotalDurability:900,Damage:0,MiningSpeed:900,HarvestLevel:5,Attack:3,Modifiers:0,Broken:0b}}' % NAME)
# (Not before it is in the bag. A server without Tinkers gives none: a plain one does there.)
for i in range(20):
    time.sleep(0.5)
    if "pickaxe" in json.dumps(me("state")["inventory"]).lower():
        break
    if i == 9:
        console("give %s minecraft:diamond_pickaxe" % NAME)
else:
    sys.exit("the agent got no pickaxe")
r = me("gather", what=ORE, count=1, radius=12, y=[Y - 6, Y + 12], wait=40)
check("gather: digs to the ore it remembers", r["ok"] and r["broken"] == 1, r)


def bore(x0, x1):
    """A tunnel dug eastward by hand, a body high, and walked into."""
    for x in range(x0, x1 + 1):
        for y in (Y + 1, Y + 2):  # (The lower first: what drops onto a ledge is climbed after, on a block put down.)
            if cell(x, y, Z) != "air":
                r = me("break", at=[x, y, Z], wait=20)
                if not r["ok"]:
                    return r
        r = me("goto", to=[x + 0.5, Y + 1, Z + 0.5], walk=True, wait=10)
        if not r["ok"]:
            return r
    return r


me("goto", to=[X + 0.5, Y + 1, Z + 0.5], walk=True, wait=20)
r = bore(X + 1, X + 5)
check("a tunnel is dug through unseen rock into the room", r["ok"] and me("state")["pos"][0] > X + 5, r)
time.sleep(1)
check("the treasure is seen from inside", near(TREASURE) == 1, near(TREASURE))
print("-- lava nobody has seen, in the way")
r = bore(X + 6, X + 8)
check("on through the room", r["ok"], r)
console("give %s minecraft:cobblestone 32" % NAME)
time.sleep(1)
hole = [X + 9, Y + 2, Z]
r = me("break", at=hole, wait=20)
time.sleep(3)
check("the hole with lava behind it is shut again", cell(*hole) not in ("air", "unseen") and "lava" not in cell(*hole), [r, cell(*hole)])
check("the lava behind it was seen", "lava" in cell(X + 10, Y + 2, Z), cell(X + 10, Y + 2, Z))
r = me("break", at=hole, wait=20)
check("break: left standing now, for the lava", not r["ok"] and "lava" in json.dumps(r), r)
s = me("state")
check("the agent lives", s["alive"] and s["deaths"] == deaths, [s["pos"], s.get("hurt")])
me("despawn")

print("-- an unlit hall (the agents see in the dark)")
X, Y, Z = fresh_place()
END = (X + 13, Y + 1, Z)
lines = []
for x in range(-2, 16):
    for y in range(-1, 5):
        for z in range(-2, 3):
            b = "minecraft:air" if 0 <= x <= 13 and y in (1, 2) and z == 0 else "minecraft:stone"
            at = (X + x, Y + y, Z + z)
            lines.append("setblock %d %d %d %s" % (*at, TREASURE if at == END else b))
console(*lines)
time.sleep(5)
check("nobody has seen its end yet", cell(*END) == "unseen", cell(*END))
me("spawn")
console("tp %s %d %d %d" % (NAME, X, Y + 1, Z))
time.sleep(5)
check("the agent stands in the hall", abs(me("state")["pos"][0] - X) < 1.5, me("state")["pos"])
check("its end is seen without a light", cell(*END).startswith(TREASURE), cell(*END))
me("despawn")

print("-- somebody's workshop, walled up in the rock")
X, Y, Z = fresh_place()
PLANKS, TABLE = "minecraft:planks", "minecraft:crafting_table"
lines = []
for x in range(-5, 11):
    for y in range(-4, 7):
        for z in range(-4, 5):
            b = "minecraft:stone"
            if x == 0 and z == 0 and y in (1, 2):
                b = "minecraft:air"
            if x in (3, 4, 5) and y in (1, 2, 3) and z in (-1, 0, 1):
                b = PLANKS
            if (x, y, z) in ((-3, 1, 0), (0, -2, 0)):
                b = "minecraft:air"
            if (x, y, z) == (4, 2, 0):
                b = TABLE
            lines.append("setblock %d %d %d %s" % (X + x, Y + y, Z + z, b))
console(*lines)
time.sleep(5)
me("spawn")
console("tp %s %d %d %d" % (NAME, X, Y + 1, Z))
time.sleep(3)
# A diamond lies in a hollow behind the wall, and another in one under the floor.
console(*["summon Item %s %s %s {Item:{id:264,Count:1,Damage:0}}" % (X + x + 0.5, Y + y + 0.2, Z + 0.5) for x, y in ((-3, 1), (0, -2))])
time.sleep(2)
r = me("collect", range=8, what="minecraft:diamond", wait=30)
check("collect: goes for nothing it has not seen", r.get("pickedUp") == 0 and cell(X - 2, Y + 1, Z) == "unseen", r)
console(*["setblock %d %d %d minecraft:air" % (X + x, Y + y, Z) for x in (-1, -2, -3) for y in (1, 2)])
time.sleep(1)
r = me("collect", range=8, what="minecraft:diamond", wait=30)
check("collect: what lies in the open is picked up, and only that", r.get("pickedUp") == 1,
      [r, [cell(X + x, Y + 1, Z) for x in (-3, -2, -1)], me("state")["pos"], [X, Y, Z]])
me("goto", to=[X + 0.5, Y + 1, Z + 0.5], walk=True, wait=10)


def tagged(what):
    return [h["at"] for h in me("find", what=what, radius=4, limit=64, y=[Y - 3, Y + 6])["nearest"] if h.get("built")]


def base():
    """The buildings told of that reach into this place (others stand about from earlier runs)."""
    return [s for s in me("base", radius=16)["built"]
            if s["box"][0] <= X + 10 and s["box"][3] >= X - 4 and s["box"][2] <= Z + 4 and s["box"][5] >= Z - 4
            and s["box"][1] <= Y + 6 and s["box"][4] >= Y - 3]


check("the agent stands in its cell", cell(X, Y + 1, Z) == "air" and cell(X + 1, Y + 2, Z).startswith("minecraft:stone"))
check("find: no stone is called built", not tagged("minecraft:stone"), tagged("minecraft:stone"))
check("base: no building is told of", not base(), base())
r = [me("break", at=[X + x, Y + 2, Z], wait=20) for x in (1, 2)]
check("break: the rock before it is not refused", r[0]["ok"] and r[1]["ok"], r)
# (It may have gone into the hole for what fell there, and from up there the wall or the table is out of its sight.)
r = me("goto", to=[X + 0.5, Y + 1, Z + 0.5], wait=20)
check("and it goes back to its place", r.get("ok"), r)
time.sleep(1)
check("its wall is seen", cell(X + 3, Y + 2, Z).startswith(PLANKS), cell(X + 3, Y + 2, Z))
r = me("break", at=[X + 3, Y + 2, Z], wait=20)
check("break: the wall, once seen, is left standing", not r["ok"] and "may be part of a building" in r["error"], r)
check("and nothing is said of the table behind it", "crafting" not in json.dumps(r) and not base(), [r, base()])
check("find: the wall is not called built yet", not tagged(PLANKS), tagged(PLANKS))
console("setblock %d %d %d minecraft:air" % (X + 3, Y + 2, Z))
time.sleep(2)
check("the table is seen", cell(X + 4, Y + 2, Z).startswith(TABLE), [cell(X + 4, Y + 2, Z), me("state")["pos"], [X, Y, Z]])
b = base()
check("base: the table seen, the workshop is told of", len(b) == 1 and TABLE.split(":")[1].split("_")[0] in json.dumps(b).lower(), b)
check("find: and its walls are called built", len(tagged(PLANKS)) > 0)
r = me("break", at=[X + 3, Y + 1, Z], wait=20)
check("break: refused as part of what is built", not r["ok"] and "part of what is built" in r["error"], r)
me("despawn")

print("-- a dropped thing that goes out of sight on the way to it")
X, Y, Z = fresh_place()
FALL = X + 13
lines = []
for x in range(-2, 17):
    for y in range(-1, 8):
        for z in range(-2, 3):
            hall, shaft = 0 <= x <= 13 and y in (4, 5) and z == 0, x == 13 and y in (0, 1, 2) and z == 0
            lines.append("setblock %d %d %d minecraft:%s" % (X + x, Y + y, Z + z, "air" if hall or shaft else "stone"))
console(*lines)
time.sleep(4)
me("spawn")
console("tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y + 4, Z + 0.5))
time.sleep(2)
console(*["summon Item %.1f %.1f %.1f {Item:{id:264,Count:1,Damage:0}}" % (x + 0.5, Y + 4.2, Z + 0.5) for x in (X + 7, FALL)])
time.sleep(1.5)
# Both are seen, and the nearer is gone for. Meanwhile the floor under the other opens, and shuts over it.
me("collect", range=16, what="minecraft:diamond", wait=0)
time.sleep(0.4)
console("setblock %d %d %d minecraft:air" % (FALL, Y + 3, Z))
time.sleep(1)
console("setblock %d %d %d minecraft:stone" % (FALL, Y + 3, Z))
time.sleep(0.2)
at = me("state")["pos"][0] - X
r = me("wait", wait=40)
check("collect: the far one fell before it was gone for", at < 8.5, at)
check("collect: it goes to where the thing was seen last", abs(me("state")["pos"][0] - FALL - 0.5) < 2, [me("state")["pos"], FALL])
check("collect: and does not know where it went", r.get("pickedUp") == 1 and cell(FALL, Y + 1, Z) == "unseen", [r, cell(FALL, Y + 1, Z)])
me("despawn")

print("-- a dropped thing that comes to its end out of sight")
X, Y, Z = fresh_place()
FALL = X + 13
lines = []
for x in range(-2, 17):
    for y in range(-1, 8):
        for z in range(-2, 3):
            hall, shaft = 0 <= x <= 13 and y in (4, 5) and z == 0, x == 13 and y in (0, 1, 2) and z == 0
            lines.append("setblock %d %d %d minecraft:%s" % (X + x, Y + y, Z + z, "lava" if shaft and y == 0 else "air" if hall or shaft else "stone"))
console(*lines)
time.sleep(4)
me("spawn")
console("tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y + 4, Z + 0.5))
time.sleep(2)
console(*["summon Item %.1f %.1f %.1f {Item:{id:264,Count:1,Damage:0}}" % (x + 0.5, Y + 4.2, Z + 0.5) for x in (X + 7, FALL)])
time.sleep(1.5)
me("collect", range=16, what="minecraft:diamond", wait=0)
time.sleep(0.4)
console("setblock %d %d %d minecraft:air" % (FALL, Y + 3, Z))
time.sleep(1)
console("setblock %d %d %d minecraft:stone" % (FALL, Y + 3, Z))
r = me("wait", wait=40)
check("collect: it goes there though the thing has burnt", abs(me("state")["pos"][0] - FALL - 0.5) < 2.6 and r.get("pickedUp") == 1, [me("state")["pos"], FALL, r])
me("despawn")

print("-- a dropped thing in a hole that lava runs into, and that is shut")
X, Y, Z = fresh_place()
HOLE = X + 9
lines = []
for x in range(-2, 14):
    for y in range(-2, 6):
        for z in range(-2, 3):
            open_ = z == 0 and (0 <= x <= 8 and y in (1, 2) or x in (9, 10) and y == 2)
            lines.append("setblock %d %d %d minecraft:%s" % (X + x, Y + y, Z + z, "air" if open_ else "stone"))
console(*lines)
time.sleep(4)
me("spawn")
console("tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y + 1, Z + 0.5), "give %s minecraft:diamond_pickaxe" % NAME, "give %s minecraft:cobblestone 32" % NAME)
time.sleep(2)
console("summon Item %.1f %.1f %.1f {Item:{id:264,Count:1,Damage:0}}" % (HOLE + 1.5, Y + 2.2, Z + 0.5))
time.sleep(1.5)
me("collect", range=16, what="minecraft:diamond", wait=0)
time.sleep(0.2)
console("setblock %d %d %d minecraft:lava" % (HOLE + 1, Y + 2, Z))
time.sleep(0.7)
console("setblock %d %d %d minecraft:stone" % (HOLE, Y + 2, Z))
r = me("wait", wait=40)
s = me("state")
check("collect: what lava came over is given up soon", "running" not in r and r.get("pickedUp") == 0 and r.get("ticks", 0) < 120, r)  # (over before it was waited for: no ticks told)
check("collect: and the wall before the lava is left alone", cell(HOLE, Y + 2, Z).startswith("minecraft:stone") and s["health"] >= 20, [cell(HOLE, Y + 2, Z), cell(HOLE + 1, Y + 2, Z), s["health"]])
me("stop")
me("despawn")

print("-- a place to touch a block from, and what lies between")
X, Y, Z = fresh_place()
# Two halls with rock between, and in it, behind a niche of the near hall, a block that is seen from the far one only.
lines = []
for x in range(-2, 13):
    for y in range(-1, 5):
        for z in range(-2, 8):
            hall = 0 <= x <= 10 and y in (1, 2) and z in (0, 4)
            niche = x == 7 and y in (1, 2) and z in (1, 2)
            lines.append("setblock %d %d %d minecraft:%s" % (X + x, Y + y, Z + z, "air" if hall or niche else "gold_block" if (x, z) == (7, 3) and y in (1, 2) else "stone"))
console(*lines)
time.sleep(4)
me("spawn")
console("gamemode 0 " + NAME, "tp %s %.1f %d %.1f" % (NAME, X + 7.5, Y + 1, Z + 4.5))
time.sleep(2)
console("tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y + 1, Z + 0.5))
time.sleep(2)
gold = [X + 7, Y + 2, Z + 3]
check("the block is known, what is before it is not", cell(*gold).startswith("minecraft:gold") and cell(X + 7, Y + 2, Z + 2) == "unseen", [cell(*gold), cell(X + 7, Y + 2, Z + 2)])
r = me("goto", block=gold, walk=True, wait=20)
# (It may walk nearer and look, and know one then: known from the start, it would be one search.)
check("goto: a place to touch it from is found by looking only", r.get("arrived") is not True or r["searches"] > 1, r)
console("tp %s %.1f %d %.1f" % (NAME, X + 7.5, Y + 1, Z + 0.5))
time.sleep(2)
console("tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y + 1, Z + 0.5))
time.sleep(1)
r = me("goto", block=gold, walk=True, wait=20)
check("goto: and one is, once the niche was looked into", r.get("arrived") is True, r)

print("-- a way over what was seen and has changed since")
me("despawn")
X, Y, Z = fresh_place()
# A hall three high with a slab across it (stepped over; a whole block there would shut the way), and a side room to be out of sight in.
lines = []
for x in range(-2, 13):
    for y in range(-1, 6):
        for z in range(-2, 7):
            hall, side = 0 <= x <= 10 and 1 <= y <= 3 and z == 0, x == 0 and 1 <= y <= 3 and 0 < z <= 4
            lines.append("setblock %d %d %d minecraft:%s" % (X + x, Y + y, Z + z, "stone_slab" if (x, y, z) == (5, 1, 0) else "air" if hall or side else "stone"))
console(*lines)
time.sleep(4)
me("spawn")
console("gamemode 0 " + NAME, "tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y + 1, Z + 0.5))
time.sleep(2)
r = me("goto", to=[X + 9.5, Y + 1, Z + 0.5], walk=True, wait=20)
check("goto: over the slab", r.get("arrived") is True, r)
console("tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y + 1, Z + 4.5))
time.sleep(1.5)
console("setblock %d %d %d minecraft:wooden_slab" % (X + 5, Y + 1, Z))
time.sleep(1)
seen = cell(X + 5, Y + 1, Z)
r = me("goto", to=[X + 9.5, Y + 1, Z + 0.5], walk=True, wait=20)
check("goto: that it is another slab by now changes nothing before it is seen", seen.startswith("minecraft:stone_slab") and r.get("arrived") is True and r["searches"] == 1, [seen, r])
console("tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y + 1, Z + 4.5))
time.sleep(1.5)
console("setblock %d %d %d minecraft:air" % (X + 5, Y + 1, Z))
time.sleep(1)
r = me("goto", to=[X + 9.5, Y + 1, Z + 0.5], walk=True, wait=20)
check("goto: that it is gone is found out on the way, and gone on from", r.get("arrived") is True and r["ticks"] < 110, r)

print("-- orders about a cell nobody has seen")
hid = [X + 3, Y + 1, Z + 6]
for order, q in (("through", {}), ("cast", {}), ("portal", {})):
    r = me(order, at=hid, wait=20, **q)
    check(order + ": says only that nobody has seen it", not r["ok"] and "nobody has seen" in r["error"], r)
me("despawn")
print("%d failed" % len(failed) if failed else "all passed")
sys.exit(bool(failed))
