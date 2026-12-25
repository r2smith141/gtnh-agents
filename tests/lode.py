#!/usr/bin/env python3
"""A lode is followed: what comes to light behind a block is taken before what is far off, and no way is begun that is
too long to be finished. And redstone ore, which lights up at a touch, is broken like any other.

    tests/lode.py [server directory] [port]

Forge and the mod are enough, no pack is needed. The server is commanded through the file its console reads
(console.in, see run-headless.sh). Blocks are put up in the air by the spawn: use a world that does not matter.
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


N = "Follower"
ask("spawn", name=N)
console("gamemode 1 " + N)
p = ask("state", name=N)["pos"]
X, Z, Y = int(p[0]) + 30, int(p[2]) + 30, 200
console("tp %s %d 230 %d" % (N, X, Z), wait=6)


def box(x0, x1, y0, y1, z0, z1, what):
    lines = ["setblock %d %d %d minecraft:%s" % (X + x, y, Z + z, what) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)]
    for i in range(0, len(lines), 400):
        console(*lines[i:i + 400], wait=0.3)


# A floor, a wall of stone with a lode of clay in it that shows one block, and another block of clay in the open, farther off.
box(-13, 12, Y - 1, Y - 1, -3, 3, "stone")
box(3, 9, Y, Y + 4, -3, 3, "stone")
lode = [(3, 0), (4, 0), (5, 0), (5, 1), (6, 1), (7, 1)]
for x, z in lode:
    box(x, x, Y + 1, Y + 1, z, z, "clay")
box(-13, -13, Y, Y, 3, 3, "clay")
console("tp %s %.1f %d %.1f" % (N, X + .5, Y, Z + .5), "give %s minecraft:iron_pickaxe" % N, "give %s minecraft:iron_shovel" % N, "gamemode 0 " + N, wait=4)
r = ask("gather", name=N, what="minecraft:clay", count=6, radius=16, y=[Y - 2, Y + 6], wait=60)
left = [c for c in lode if ask("block", name=N, at=[X + c[0], Y + 1, Z + c[1]]).get("id") == "minecraft:clay"]
check("the lode is followed to its end", r.get("ok") is True and r.get("broken") == 6 and not left, [r, left])
check("and the block farther off is left", ask("block", name=N, at=[X - 13, Y, Z + 3]).get("id") == "minecraft:clay", ask("block", name=N, at=[X - 13, Y, Z + 3]))

console("setblock %d %d %d minecraft:redstone_ore" % (X, Y, Z + 2), "tp %s %.1f %d %.1f" % (N, X + .5, Y, Z + .5), wait=2)
r = ask("break", name=N, at=[X, Y, Z + 2], wait=20)
check("redstone ore: broken, though it lights up", r.get("ok") is True and "minecraft:redstone@0" in r.get("gained", {}), r)

ask("despawn", name=N)
print("%d failed" % len(failed) if failed else "all passed", flush=True)
sys.exit(1 if failed else 0)
