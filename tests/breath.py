#!/usr/bin/env python3
"""Coming up for air: under lily pads, out of a hole that is shut, and at work on a lake's bed.

    tests/breath.py [server directory] [port]

Forge and the mod are enough, no pack is needed. The server is commanded through the file its console reads
(console.in, see run-headless.sh). Tanks of stone are put up in the air by the spawn: do not run it on a world that
matters.
"""
import json, sys, time, urllib.error, urllib.request

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/test-server"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25620
failed = []


def ask(order, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=120))
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines, wait=1.5):
    with open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))
    time.sleep(wait)


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:500]), flush=True)
    if not ok:
        failed.append(what)


def state(name):
    s = ask("state", name=name)
    return s if "pos" in s else {"pos": [0, 0, 0], "health": 0, "alive": False}


ask("spawn", name="Diver")
console("gamemode 1 Diver")
X0, _, Z0 = (int(v) for v in state("Diver")["pos"])
BED = 200


def tank(n, bed="stone"):
    """A tank 5 by 5 inside, with water 4 deep on its bed."""
    x, z = X0 + 40 + 14 * n, Z0 - 40
    lines = ["setblock %d %d %d minecraft:stone" % (x + dx, y, z + dz) for y in range(BED - 1, BED + 5) for dx in range(-3, 4) for dz in range(-3, 4)
             if y == BED - 1 or max(abs(dx), abs(dz)) == 3]
    lines += ["setblock %d %d %d minecraft:%s" % (x + dx, BED, z + dz, bed) for dx in range(-2, 3) for dz in range(-2, 3)]
    lines += ["setblock %d %d %d minecraft:water" % (x + dx, y, z + dz) for y in range(BED + 1, BED + 5) for dx in range(-2, 3) for dz in range(-2, 3)]
    console(*lines, wait=1)
    return x, z


def dive(x, z, *lines, order=None, secs=50):
    """The least health and air of one put down on the bed, and what is over it after that; None if it died."""
    if not state("Diver")["alive"]:
        ask("respawn", name="Diver")
        time.sleep(1)
    console("gamemode 1 Diver", "clear Diver", "effect Diver clear", "tp Diver %.1f %d %.1f" % (x + .5, BED + 1, z + .5), "give Diver minecraft:iron_shovel", "gamemode 0 Diver", *lines, wait=0.5)
    if order:
        ask(order.pop("order"), name="Diver", wait=0, **order)
    health, air, end = 20, 300, time.time() + secs
    while time.time() < end:
        s = state("Diver")
        if not s["alive"]:
            return None
        health, air = min(health, s["health"]), min(air, s.get("air", 300))
        time.sleep(0.2)
    ask("stop", name="Diver")
    return [health, air]


lid = lambda x, z, y, what: ["setblock %d %d %d minecraft:%s" % (x + dx, y, z + dz, what) for dx in range(-2, 3) for dz in range(-2, 3)]

x, z = tank(0)
console(*lid(x, z, BED + 5, "waterlily"))
r = dive(x, z)
check("under a lake's face all grown over with lily pads", r is not None and r[0] >= 16, r)

x, z = tank(1)
console(*lid(x, z, BED + 5, "waterlily"), "setblock %d %d %d minecraft:air" % (x + 2, BED + 5, z + 2))
r = dive(x, z)
check("under lily pads with one gap in them", r is not None and r[0] >= 16, r)

x, z = tank(2)
hole = ["setblock %d %d %d minecraft:dirt" % (x + dx, y, z + dz) for y in range(BED + 1, BED + 5) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]
r = dive(x, z, *hole, "setblock %d %d %d minecraft:dirt" % (x, BED + 4, z))  # (over the head, not in it: a head that is in a block is dug out by another care)
check("in a hole that is shut", r is not None and r[0] >= 10, r)

x, z = tank(3, "gravel")
console(*lid(x, z, BED + 5, "waterlily"))
r = dive(x, z, order={"order": "gather", "what": "minecraft:gravel", "count": 20, "radius": 6}, secs=70)
check("at work on the bed, under lily pads", r is not None and r[0] >= 16, r)

# In water one deep, under a bank that hangs two blocks over it, with deep water all round.
x, z = tank(4)
console("setblock %d %d %d minecraft:stone" % (x + 2, BED + 3, z + 2), "setblock %d %d %d minecraft:stone" % (x + 2, BED + 6, z + 2))
console("gamemode 1 Diver", "effect Diver clear", "tp Diver %.1f %d %.1f" % (x + 2.5, BED + 4, z + 2.5), "gamemode 0 Diver", wait=3)
r = ask("goto", name="Diver", to=[x - 2.5, BED + 5, z + .5], wait=30)
s = state("Diver")
check("out from under a bank", r.get("arrived") is True and s["alive"], [r, s["pos"]])

ask("despawn", name="Diver")
print("%d failed" % len(failed) if failed else "all passed", flush=True)
sys.exit(1 if failed else 0)
