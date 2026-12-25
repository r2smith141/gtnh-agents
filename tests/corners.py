#!/usr/bin/env python3
"""Lava and holes right behind corners: does who comes round one at a run see them in time?

    tests/corners.py [server directory] [port] [agents] [rounds]

Closed corridors two wide, put up in the air, turning every six blocks. Behind each corner half the width is a hole,
or lava, let into the floor; the other half is the way. Nobody has seen any of it before. Told are the agents that
came through, and those that fell, burned or died: a change to how often they look about must not raise that number.
Forge and the mod are enough. Each round is put up in a new place. Take a fresh world, and none that matters.
"""
import json, random, sys, threading, time, urllib.error, urllib.request

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/test-server"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25620
agents = int(sys.argv[3]) if len(sys.argv) > 3 else 6
rounds = int(sys.argv[4]) if len(sys.argv) > 4 else 5
TURNS, LEG = 8, 6
LAST, HAZ = [], {}
rnd, tally, lock = random.Random(5), {}, threading.Lock()


def ask(order, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=120))
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines):
    with open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))


def corridor(x0, Y, z0):
    """Its blocks, and its end. The legs go to +x and +z by turns."""
    way, bad, x, z = set(), {}, 0, 0
    for leg in range(TURNS):
        dx, dz = (1, 0) if leg % 2 == 0 else (0, 1)
        for i in range(LEG + 2):
            for side in (0, 1):
                way.add((x + dx * i + dz * side, z + dz * i + dx * side))
        if leg:
            side, what = rnd.randrange(2), rnd.choice(("air", "lava"))
            for i in (2, 3):
                bad[x + dx * i + dz * side, z + dz * i + dx * side] = what
        x, z = x + dx * LEG, z + dz * LEG
    shell = {(a + i, b + j) for a, b in way for i in (-1, 0, 1) for j in (-1, 0, 1)}
    lines = []
    for a, b in sorted(shell):
        # (A hole is six deep, with walls and a floor: nobody is to look out of it over where the next ones will be.)
        pit = bad.get((a, b)) == "air"
        deep = any(bad.get((a + i, b + j)) == "air" for i in (-1, 0, 1) for j in (-1, 0, 1))
        for y in range(-7 if deep else -2, 4):
            if (a, b) in way and 0 <= y < 3 or pit and -6 <= y < 0:
                continue
            kind = "lava" if (a, b) in bad and not pit and y == -1 else "stone"
            lines.append("setblock %d %d %d minecraft:%s" % (x0 + a, Y + y, z0 + b, kind))
    # (The solid ones first: lava runs into what is open yet.)
    lines.sort(key=lambda l: l.endswith("lava"))
    LAST[:] = [(x0 + a, z0 + b, k) for (a, b), k in sorted(bad.items())]
    return lines, (x0 + x, z0 + z)


def run(name, Y, end):
    r, low, health, begun = {}, Y, 20, time.time()
    track = []
    ask("goto", name=name, to=[end[0], Y, end[1]], wait=0)
    while time.time() - begun < 90:
        r = ask("wait", name=name, wait=0.03)
        s = ask("state", name=name)
        if "pos" in s:
            track.append([round(v, 1) for v in s["pos"]])
            low, health = min(low, s["pos"][1]), min(health, s.get("health", 0))
        if "running" not in r or low < Y - 3 or health <= 0:
            break
    how = "fell" if low < Y - 3 else "died" if health <= 0 else "burned" if health < 19 else "came through" if r.get("arrived") else "gave up"
    with lock:
        tally[how] = tally.get(how, 0) + 1
        print("%-8s %-12s %5.1f s  lowest %.1f  health %.0f  %s" % (name, how, time.time() - begun, low, health, r.get("error", "")), flush=True)
        if how in ("fell", "died", "burned"):
            print("   track", track[-45:], "hazards", HAZ[name], flush=True)


# Where nobody has looked: what was seen as air before the corridors were there would be taken for air still. So one goes
# there from one closed box to the next, to have the chunks loaded, and those who walk come in from the outside.
ask("spawn", name="Loader")
console("gamemode 1 Loader")
time.sleep(1)
ox, _, oz = (int(v) for v in ask("state", name="Loader")["pos"])
for hop in range(3):
    ox += 48
    console(*["setblock %d %d %d minecraft:stone" % (ox + a, 100 + b, oz + c) for a in (-1, 0, 1) for b in (-1, 0, 1, 2) for c in (-1, 0, 1)
              if (a, c) != (0, 0) or b in (-1, 2)])
    time.sleep(2)
    console("tp Loader %.1f 100 %.1f" % (ox + 0.5, oz + 0.5))
    time.sleep(3)

for n in range(rounds):
    Y = 125 + 20 * n
    names = ["Corner%d%s" % (n, chr(65 + i)) for i in range(agents)]
    works = []
    for i, name in enumerate(names):
        # (Side by side along the other diagonal, so that none runs into the next.)
        x, z = ox + 12 * i - 6 * agents - 6, oz - 12 * i + 6 * agents - 18
        works.append((name, x, z) + corridor(x, Y, z))
        HAZ[name] = list(LAST)
    for w in works:
        console(*w[3])
        time.sleep(0.5)
    time.sleep(3)
    for name in names:
        ask("spawn", name=name)
    time.sleep(1)
    for name, x, z, lines, end in works:
        console("tp %s %.1f %d %.1f" % (name, x + 0.5, Y, z + 0.5), "gamemode 0 " + name)
    time.sleep(3)
    ts = [threading.Thread(target=run, args=(w[0], Y, w[4])) for w in works]
    [t.start() for t in ts]
    [t.join() for t in ts]
    for name in names:
        ask("despawn", name=name)
ask("despawn", name="Loader")
load = ask("load")
print("of %d: %s" % (agents * rounds, ", ".join("%s %d" % (k, v) for k, v in sorted(tally.items()))) + "  (%s ticks a second)" % load.get("tps"))
