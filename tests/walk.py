#!/usr/bin/env python3
"""Walking where not all is seen: out of mud and shallow water, and over ground nobody has looked at yet.

    tests/walk.py [server directory] [port]

Forge and the mod are enough, no pack is needed. The server is commanded through the file its console reads
(console.in, see run-headless.sh). Pools are put up in the air over the spawn and trips are walked over the land about:
do not run it on a world that matters, and take a fresh one for the trips (what an earlier run saw is remembered).
"""
import json, math, sys, threading, time, urllib.request

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/test-server"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25620
failed, lock = [], threading.Lock()


def ask(order, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=120))
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines):
    with lock, open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))


def check(what, ok, got=""):
    with lock:
        print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:400]), flush=True)
        if not ok:
            failed.append(what)


def pools():
    """Out of a pool by its bank. What is under the bed has been seen by nobody: that is what held bodies fast."""
    name = "Wader"
    ask("spawn", name=name)
    console("gamemode 1 " + name)
    time.sleep(1)
    x0, _, z0 = (int(v) for v in ask("state", name=name)["pos"])
    # (Soul sand is lower than a block, as mud is: feet are in its own cell, not in the one above.)
    kinds, y, z = (("soul_sand", 1), ("stone", 2), ("soul_sand", 2)), 200, z0
    # (Where nobody has looked yet: in a world that has been used, further on.)
    for z in range(z0, z0 - 200, -20):
        if all(ask("region", box=[x0 + 12 * n, y - 1, z] * 2)["kinds"] == ["unseen"] for n in range(len(kinds))):
            break
    else:
        check("pools: a place nobody has looked at yet (this test wants a fresh world)", False, None)
        return ask("despawn", name=name)
    # (All put up before the first is gone to: from there the places of the others are in sight.)
    lines = []
    for n, (bed, deep) in enumerate(kinds):
        x = x0 + 12 * n
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                pool = abs(dx) < 2 and abs(dz) < 2
                for dy in range(-2, deep + 1):
                    b = "stone" if not pool or dy < 0 else bed if dy == 0 else "water"
                    lines.append("setblock %d %d %d minecraft:%s" % (x + dx, y + dy, z + dz, b))
    console(*lines)
    time.sleep(3)
    for n, (bed, deep) in enumerate(kinds):
        x = x0 + 12 * n
        console("tp %s %.1f %d %.1f" % (name, x + 0.5, y + 1, z + 0.5), "gamemode 0 " + name)
        time.sleep(3)
        under = ask("region", box=[x, y - 1, z, x, y - 1, z])["kinds"]
        r = ask("goto", name=name, to=[x + 3, y + deep + 1, z], walk=True, wait=20)
        check("out of a pool %d deep over %s" % (deep, bed), r.get("arrived") is True and under == ["unseen"], [under, r])
        ask("stop", name=name)
        if bed == "soul_sand":
            # (Told to go while its feet are in the bed's own cell: it swims in the one above.)
            console("tp %s %.1f %.2f %.1f" % (name, x + 0.5, y + 0.9, z + 0.5))
            for _ in range(100):
                if ask("state", name=name)["pos"][0] < x + 1:
                    break
            r = ask("goto", name=name, to=[x + 3, y + deep + 1, z], walk=True, wait=20)
            check("out of it again, from the bed", r.get("arrived") is True, r)
            ask("stop", name=name)
        console("gamemode 1 " + name)
    ask("despawn", name=name)


def quicksand():
    """Round it, never through it, and out of it again. (Only where Biomes O' Plenty is.)"""
    name, sand = "Sinker", "BiomesOPlenty:mud"
    ask("spawn", name=name)
    console("gamemode 1 " + name)
    time.sleep(1)
    x0, _, z0 = (int(v) for v in ask("state", name=name)["pos"])
    y, places = 170, []

    def slab(x, z, long, wide, deep, sunk):
        """A stone floor, thick enough to dig about in, with quicksand let into it."""
        console(*["setblock %d %d %d %s" % (x + dx, y + dy, z + dz, sand + " 1" if dy >= -deep and sunk(dx, dz) else "minecraft:stone")
                  for dx in range(-4, long + 4) for dz in range(-4, wide + 4) for dy in range(-8, 0)])

    def put(x, z):
        console("tp %s %.1f %d %.1f" % (name, x + 0.5, y, z + 0.5), "gamemode 0 " + name)
        time.sleep(3)

    def walk(x, z):
        """How it went, and the lowest its feet were on the way."""
        low = y
        ask("goto", name=name, to=[x + 0.5, y, z + 0.5], walk=True, wait=0)
        for _ in range(100):
            r = ask("wait", name=name, wait=0.2)
            low = min(low, ask("state", name=name)["pos"][1])
            if "running" not in r:
                break
        return r, low

    slab(x0, z0 + 20, 11, 7, 1, lambda dx, dz: 4 <= dx <= 6 and dz < 6)      # a way round, along the one edge
    slab(x0, z0 + 40, 11, 7, 1, lambda dx, dz: 4 <= dx <= 6)                 # none
    slab(x0, z0 + 60, 7, 7, 2, lambda dx, dz: 1 <= dx <= 5 and 1 <= dz <= 5)  # a pool of it
    time.sleep(2)
    put(x0 + 1, z0 + 21)
    if ask("block", name=name, at=[x0 + 5, y - 1, z0 + 21]).get("id") != sand:
        print("quicksand: left out, this server has no Biomes O' Plenty", flush=True)
        return ask("despawn", name=name)
    r, low = walk(x0 + 9, z0 + 21)
    check("quicksand: gone round", r.get("arrived") is True and low > y - 0.1, [r, low])
    ask("stop", name=name)
    put(x0 + 1, z0 + 43)
    r, low = walk(x0 + 9, z0 + 43)
    check("quicksand: with no way round it is not walked into", r.get("arrived") is not True and low > y - 0.1, [r, low])
    ask("stop", name=name)
    put(x0 + 3, z0 + 63)
    r = ask("goto", name=name, to=[x0, y, z0 + 63], wait=60)
    s = ask("state", name=name)
    check("quicksand: out of the middle of it, unhurt", r.get("arrived") is True and s["health"] >= 19, [r, s["pos"], s["health"]])
    ask("stop", name=name)
    # A pool of it put up where only open air has been seen: what is under it is remembered as air still.
    console("gamemode 1 " + name, "tp %s %.1f %d %.1f" % (name, x0 + 3.5, y - 1, z0 + 83.5))
    time.sleep(2)
    console("tp %s %.1f %d %.1f" % (name, x0 + 0.5, y + 1, z0 + 21.5))
    time.sleep(1)
    slab(x0, z0 + 80, 7, 7, 2, lambda dx, dz: 1 <= dx <= 5 and 1 <= dz <= 5)
    time.sleep(2)
    under = [ask("region", box=[x0 + 3 + dx, y - 3, z0 + 83 + dz] * 2)["kinds"] for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    put(x0 + 3, z0 + 83)
    r = ask("goto", name=name, to=[x0, y, z0 + 83], wait=60)
    s = ask("state", name=name)
    check("quicksand: out of it where the ground is remembered as air", r.get("arrived") is True and s["health"] >= 19 and under == [["air"]] * 4, [r, s["pos"], s["health"], under])
    ask("despawn", name=name)


def straight():
    """The order 'walk', which looks for no way, stops before what hurts."""
    name = "Strider"
    ask("spawn", name=name)
    console("gamemode 1 " + name)
    time.sleep(1)
    x0, _, z0 = (int(v) for v in ask("state", name=name)["pos"])
    y = 140
    console(*["setblock %d %d %d minecraft:%s" % (x0 + dx, y + dy, z0 + dz, "lava" if dx in (6, 7) and dy == -1 and 0 <= dz <= 2 else "stone")
              for dx in range(-1, 13) for dz in range(-1, 4) for dy in (-2, -1)])
    time.sleep(2)
    for sprint in (False, True):
        console("tp %s %.1f %d %.1f" % (name, x0 + 0.5, y, z0 + 1.5), "gamemode 0 " + name)
        time.sleep(3)
        r = ask("walk", name=name, to=[x0 + 11.5, z0 + 1.5], sprint=sprint, wait=15)
        time.sleep(1)
        s = ask("state", name=name)
        check("walk%s: stops before the lava" % (", running" if sprint else ""), not r["ok"] and "lava" in r["error"] and s["health"] >= 20 and x0 + 3 < s["pos"][0] < x0 + 6.3, [r, s["pos"], s["health"]])
    r = ask("walk", name=name, to=[x0 + 1.5, z0 + 1.5], wait=15)
    check("walk: and goes where there is none", r.get("arrived") is True, r)
    ask("despawn", name=name)


def snow():
    """Over level snow of one layer: what it lies on is never seen."""
    name = "Skier"
    ask("spawn", name=name)
    console("gamemode 1 " + name)
    time.sleep(1)
    x0, _, z0 = (int(v) for v in ask("state", name=name)["pos"])
    y, z0 = 220, z0 - 20  # (out of sight of the ground: a cell seen empty before is remembered so, snow over it or not)
    console(*["setblock %d %d %d minecraft:stone" % (x0 + dx, y - 1, z0 + dz) for dx in range(-3, 24) for dz in range(-3, 4)])
    console(*["setblock %d %d %d minecraft:snow_layer" % (x0 + dx, y, z0 + dz) for dx in range(-3, 24) for dz in range(-3, 4)])
    time.sleep(1)
    console("tp %s %.1f %d %.1f" % (name, x0 + 0.5, y, z0 + 0.5), "gamemode 0 " + name)
    time.sleep(3)
    under = ask("block", name=name, at=[x0 + 10, y - 1, z0])
    r = ask("goto", name=name, to=[x0 + 20.5, y, z0 + 0.5], walk=True, wait=30)
    s = ask("state", name=name)
    check("snow: over a level field of it", r.get("arrived") is True and s["pos"][1] > y - 0.1, [under, r, s["pos"]])
    ask("despawn", name=name)


def trips(name, ways):
    """Told, not judged: how long a trip takes and how far round it goes is the land's doing too."""
    ask("spawn", name=name)
    for (x, z), (dx, dz) in ways:
        console("gamemode 1 " + name, "spreadplayers %d %d 0 1 false %s" % (x, z, name))
        time.sleep(5)
        for _ in range(20):  # (Set down over land that is made yet, it falls a good way: to survival once it stands.)
            if ask("state", name=name).get("onGround"):
                break
            time.sleep(0.5)
        console("gamemode 0 " + name)
        time.sleep(1)
        s = ask("state", name=name)
        if s["health"] <= 0:
            with lock:
                print("trip  from %d %d: left out, it died of being set down there" % (x, z), flush=True)
            ask("respawn", name=name)
            continue
        p = q = s["pos"]
        if s["inWater"]:  # (From a lake's bed the way is made up of what is seen down there: another matter.)
            with lock:
                print("trip  from %d %d: left out, it begins in water" % (x, z), flush=True)
            continue
        begun, far, r = time.time(), 0, {}
        ask("goto", name=name, to=[p[0] + dx, p[2] + dz], walk=True, wait=0)
        while time.time() - begun < 60:
            r = ask("wait", name=name, wait=0.5)
            n = ask("state", name=name)["pos"]
            far, q = far + math.dist(n, q), n
            if "running" not in r:
                break
        ask("stop", name=name)
        with lock:
            print("trip  from %d %d by %d %d (%.0f blocks): %s after %.0f s and %.0f blocks, %.0f short" % (
                x, z, dx, dz, math.hypot(dx, dz), "there" if r.get("arrived") else "not there", time.time() - begun, far,
                math.hypot(p[0] + dx - q[0], p[2] + dz - q[2])), flush=True)
    ask("despawn", name=name)


console("time set 1000", "gamerule doDaylightCycle false")
# (One after the other: from the quicksand the places of the pools are in sight.)
work = [threading.Thread(target=lambda: (snow(), pools(), quicksand(), straight()))] + [threading.Thread(target=trips, args=a) for a in (
    ("Ann", [((900, 900), (45, 0)), ((1500, -300), (-40, 25))]), ("Ben", [((-900, 700), (0, 45)), ((-400, -1200), (30, -40)), ((-300, -1700), (30, -40))]),
    ("Cat", [((-1600, -600), (-45, 0)), ((-1700, 1200), (35, 35))]), ("Dan", [((300, 1900), (0, -45)), ((2300, 1000), (-30, -40)), ((2600, 600), (-30, -40))]))]
[t.start() for t in work]
[t.join() for t in work]
print("%d failed" % len(failed) if failed else "all passed")
sys.exit(bool(failed))
