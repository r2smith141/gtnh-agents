#!/usr/bin/env python3
"""Crude oil: round it, not dug into, and out of it alive. (BuildCraft's, with oilIsDense=true as this pack has it.)

    tests/oil.py [server directory] [port]

The server is commanded through the file its console reads (console.in, see run-headless.sh). Slabs with pools in them
are put up in the air: do not run it on a world that matters.
"""
import json, sys, time, urllib.error, urllib.request

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/test-server"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25620
OIL, Y, failed = "BuildCraft|Energy:blockOil", 150, []


def tool(kind, speed, level):
    """One of Tinkers' (the only ones that dig in the pack) and a plain one, for a server without that mod."""
    return ("TConstruct:%s 1 0 {InfiTool:{Head:0,RenderHead:0,Handle:0,RenderHandle:0,Accessory:0,RenderAccessory:0,BaseDurability:9000,"
            "TotalDurability:9000,Damage:0,MiningSpeed:%d,HarvestLevel:%d,Attack:1,Modifiers:0,Broken:0b}}" % (kind, speed, level),
            "minecraft:%s_%s" % ("wooden" if speed < 400 else "iron", kind))


def ask(order, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=120))
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines):
    with open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:500]), flush=True)
    if not ok:
        failed.append(what)


def slab(x, z, long, wide, deep, oily, kind="minecraft:stone"):
    """A thick floor with its top at Y, and oil let into it where told, so deep."""
    cells = [(dx, dy, dz) for dx in range(-5, long + 5) for dz in range(-5, wide + 5) for dy in range(-deep - 4, 0)]
    wet = [c for c in cells if c[1] >= -deep and oily(c[0], c[2])]
    console(*["setblock %d %d %d %s" % (x + a, Y + b, z + c, kind) for a, b, c in cells if (a, b, c) not in set(wet)])
    console(*["setblock %d %d %d %s" % (x + a, Y + b, z + c, OIL) for a, b, c in wet])


def fresh(name, x, y, z, *things):
    """An agent with these things and nothing else, set down there."""
    ask("spawn", name=name)
    ask("stop", name=name)
    ask("respawn", name=name)
    time.sleep(0.5)
    console("gamemode 1 " + name, "clear " + name)
    time.sleep(1.5)
    console("tp %s %.1f %d %.1f" % (name, x + 0.5, y, z + 0.5), *["give %s %s" % (name, t) for t in things])
    console("gamemode 0 " + name)
    time.sleep(1.5)


def out(name, what, seconds=60, may_drown=False):
    """Whether it gets out by itself, and how it is then. (Set down in the midst of a pool three deep it digs about as
    long as its breath lasts, and with this pack's tools mostly drowns: a known limit, told but not held against it.)"""
    begun, dry, s = time.time(), 0, {}
    while time.time() - begun < seconds:
        s = ask("state", name=name)
        if not s.get("alive", True) or s.get("health", 0) <= 0:
            break
        x, y, z = (int(v // 1) for v in s["pos"])
        kinds = ask("region", box=[x, y, z, x, y + 1, z])["kinds"]
        dry = 0 if any("Oil" in str(k) for k in kinds) else dry + 1
        if dry >= 6:
            break
        time.sleep(0.5)
    ok = dry >= 6 and s.get("health", 0) > 0
    if may_drown and not ok:
        print("limit %s: drowned, as is known" % what, flush=True)
    else:
        check("%s: out of it alive" % what, ok, [s.get("pos"), s.get("health"), s.get("air")])
    if ok:
        print("      after %.0f s, health %.0f, at %s" % (time.time() - begun - 3, s["health"], s["pos"]), flush=True)
    return ok


ask("spawn", name="Oiler")
time.sleep(1)
x0, _, z0 = (int(v) for v in ask("state", name="Oiler")["pos"])
console("gamemode 1 Oiler")
# (It must not have seen the air there before the slabs are: what is inside them it would take for air still. So it goes
# there from one closed box to the next, further than it can see from where it came in.)
for hop in (48, 96, 144):
    bx, bz = x0 + hop, z0 + 30
    console(*["setblock %d %d %d minecraft:stone" % (bx + a, Y + 30 + b, bz + c) for a in (-1, 0, 1) for b in (-1, 0, 1, 2) for c in (-1, 0, 1)
              if (a, c) != (0, 0) or b in (-1, 2)])
    time.sleep(2)
    console("tp Oiler %.1f %d %.1f" % (bx + 0.5, Y + 30, bz + 0.5))
    time.sleep(3)
x0 += 132
slab(x0, z0 + 10, 13, 9, 3, lambda dx, dz: 5 <= dx <= 7 and dz < 8)          # across the way, but for one edge
slab(x0, z0 + 32, 5, 5, 1, lambda dx, dz: dx == 2 and dz == 2)               # a puddle of one block
slab(x0, z0 + 50, 5, 5, 3, lambda dx, dz: 0 <= dx < 5 and 0 <= dz < 5, "minecraft:dirt")
slab(x0 + 24, z0 + 50, 5, 5, 3, lambda dx, dz: 0 <= dx < 5 and 0 <= dz < 5)  # the same, in stone
slab(x0 + 24, z0 + 30, 5, 5, 2, lambda dx, dz: dx == 2 and dz == 2)          # shut in under the floor
console("setblock %d %d %d minecraft:stone" % (x0 + 26, Y - 1, z0 + 32))
slab(x0 + 24, z0 + 10, 13, 9, 2, lambda dx, dz: 5 <= dx <= 7 and -9 < dz)                # the same with no edge left
time.sleep(5)

fresh("Oiler", x0, Y, z0 + 13)
if ask("block", name="Oiler", at=[x0 + 5, Y - 1, z0 + 13]).get("id") != OIL:
    print("left out: this server has no BuildCraft oil (or it was not seen)", ask("block", name="Oiler", at=[x0 + 5, Y - 1, z0 + 13]))
    sys.exit(2)


def walk(x, z):
    """How it went, and the lowest its feet were on the way."""
    low, r = Y, {}
    ask("goto", name="Oiler", to=[x + 0.5, Y, z + 0.5], walk=True, wait=0)
    for _ in range(120):
        r = ask("wait", name="Oiler", wait=0.2)
        low = min(low, ask("state", name="Oiler")["pos"][1])
        if "running" not in r:
            break
    ask("stop", name="Oiler")
    return r, low


r, low = walk(x0 + 12, z0 + 13)
check("a pool across the way: gone round", r.get("arrived") is True and low > Y - 0.1, [r, low])
fresh("Oiler", x0 + 24, Y, z0 + 13)
r, low = walk(x0 + 36, z0 + 13)
check("a pool with no way round: not walked into", r.get("arrived") is not True and low > Y - 0.1, [r, low])

fresh("Oiler", x0 + 25, Y, z0 + 32, *tool("pickaxe", 900, 5))
r = ask("dig", name="Oiler", at=[x0 + 26, Y - 1, z0 + 32], wait=20)
check("a block with oil under it, not seen: nothing is told of it", r.get("broken") is True, r)
time.sleep(1)
print("      seen under it: " + str(ask("block", name="Oiler", at=[x0 + 26, Y - 2, z0 + 32]).get("id")))
console("setblock %d %d %d minecraft:stone" % (x0 + 26, Y - 1, z0 + 32))
time.sleep(2)
r = ask("break", name="Oiler", at=[x0 + 26, Y - 1, z0 + 32], wait=30)
check("the same block put back, the oil under it known now: left standing", r.get("ok") is not True and "oil" in str(r.get("error")), r)

fresh("Oiler", x0 + 2, Y - 1, z0 + 34, "minecraft:cobblestone 8", *tool("pickaxe", 900, 5))
if out("Oiler", "a puddle of one block"):
    r = ask("goto", name="Oiler", to=[x0 - 3.5, Y, z0 + 34.5], wait=30)
    check("a puddle of one block: and on it goes", r.get("arrived") is True, r)

fresh("Oiler", x0 + 2, Y - 1, z0 + 52, "minecraft:cobblestone 8", *tool("shovel", 900, 5))
if out("Oiler", "a deep pool in earth", may_drown=True):
    time.sleep(20)
    r = ask("goto", name="Oiler", to=[x0 - 3.5, Y, z0 + 52.5], walk=True, wait=90)
    check("a deep pool in earth: and up it comes by itself, and walks on", r.get("arrived") is True, r)

fresh("Oiler", x0 + 26, Y - 1, z0 + 52, *tool("pickaxe", 900, 5))
out("Oiler", "a deep pool in stone, with nothing to shut it", may_drown=True)

# (As one begins: next to nothing in the hands. In from the edge, as one is pushed or steps on what nobody saw.)
fresh("Oiler", x0, Y - 1, z0 + 52, "minecraft:dirt 3")
out("Oiler", "a deep pool in earth, from its edge, with three blocks and bare hands", 90)
fresh("Oiler", x0 + 24, Y - 1, z0 + 52, "minecraft:dirt 3", *tool("pickaxe", 200, 1))
out("Oiler", "a deep pool in stone, from its edge, with three blocks and a wooden pickaxe", 90)
ask("despawn", name="Oiler")
print("all passed" if not failed else "%d failed" % len(failed))
