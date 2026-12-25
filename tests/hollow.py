#!/usr/bin/env python3
"""A cauldron, a hopper and the like: whoever stands in one gets out over its rim, and no way leads into one.

    tests/hollow.py [server directory] [port] [more blocks: "TConstruct:SearedBlock 2" ...]

Forge and the mod are enough for the two of the plain game. The server is commanded through the file its console reads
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


N = "Hollow"
ask("spawn", name=N)
console("gamemode 1 " + N)
p = ask("state", name=N)["pos"]
X, Z, Y = int(p[0]) + 60, int(p[2]) + 30, 200
console("tp %s %d 230 %d" % (N, X, Z), wait=6)


def box(x0, x1, y0, y1, z0, z1, what):
    lines = ["setblock %d %d %d %s" % (X + x, y, Z + z, what) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)]
    for i in range(0, len(lines), 400):
        console(*lines[i:i + 400], wait=0.3)


def put(x, y, z): console("gamemode 0 " + N, "effect %s 6 1 10" % N, "tp %s %.1f %.2f %.1f" % (N, X + x + .5, y, Z + z + .5), wait=2.5)
def at(): return [round(c - o, 2) for c, o in zip(ask("state", name=N)["pos"], (X, 0, Z))]
def within(x, z, a): return int(a[0] // 1) == x and int(a[2] // 1) == z


for block in ["minecraft:cauldron", "minecraft:hopper"] + sys.argv[3:]:
    name = block.split(":")[1]
    box(-8, 8, Y, Y + 3, -4, 4, "minecraft:air")
    box(-8, 8, Y - 1, Y - 1, -4, 4, "minecraft:stone")
    box(0, 0, Y, Y, 0, 0, block)
    put(0, Y + 1.1, 0)
    a, h = at(), ask("state", name=N)["health"]
    if not (within(0, 0, a) and a[1] < Y + 0.95):
        print("      %s: a body does not sink into it (it stands at %s): left out" % (name, a), flush=True)
        continue
    r = ask("goto", name=N, to=[X + 5.5, Y, Z + .5], wait=30)
    b = at()
    check("%s: out of it, and there" % name, r.get("ok") is True and "running" not in r and abs(b[0] - 5.5) < 1 and b[1] == Y, [a, b, r])
    if "running" in r: ask("stop", name=N)
    check("%s: unhurt" % name, ask("state", name=N)["health"] >= h, [h, ask("state", name=N)["health"]])
    # Out of it where the only free side is one block down, and where it is walled in to the rim.
    box(-1, 1, Y, Y, -1, 1, "minecraft:stone")
    box(0, 0, Y, Y, 0, 0, block)
    put(0, Y + 1.1, 0)
    r = ask("goto", name=N, to=[X + 5.5, Y, Z + .5], wait=30)
    check("%s: out of it, set in a floor" % name, r.get("ok") is True and "running" not in r and abs(at()[0] - 5.5) < 1, [at(), r])
    if "running" in r: ask("stop", name=N)
    # A step up, the block one lower behind it, and open floor beside: it goes round.
    box(-8, 8, Y, Y, -4, 4, "minecraft:air")
    box(-8, -1, Y, Y, -4, 4, "minecraft:stone")
    box(0, 0, Y, Y, 0, 0, block)
    put(-5, Y + 1, 0)
    ask("goto", name=N, to=[X + 5.5, Y, Z + .5], wait=0)
    met, seen = False, []
    for _ in range(80):
        a = at()
        seen.append(a)
        met |= within(0, 0, a) and a[1] < Y + 0.95
        if abs(a[0] - 5.5) < 0.6: break
        time.sleep(0.15)
    check("%s: gone round, not through" % name, abs(at()[0] - 5.5) < 1 and not met, seen[-12:])
    ask("stop", name=N)
    # Dug through to what lies behind a wall, begun in the hollow block itself.
    box(-8, 8, Y, Y + 3, -4, 4, "minecraft:air")
    box(4, 5, Y, Y + 3, -4, 4, "minecraft:stone")
    box(0, 0, Y, Y, 0, 0, block)
    box(8, 8, Y, Y, 0, 0, "minecraft:clay")
    console("give %s minecraft:iron_pickaxe" % N)
    put(0, Y + 1.1, 0)
    r = ask("break", name=N, at=[X + 8, Y, Z], wait=60)
    check("%s: out of it to dig" % name, r.get("ok") is True and "running" not in r, [at(), r])
    if "running" in r: ask("stop", name=N)
    box(8, 8, Y, Y, 0, 0, "minecraft:air")
    console("clear " + N)

ask("despawn", name=N)
print("%d failed" % len(failed) if failed else "all passed", flush=True)
sys.exit(1 if failed else 0)
