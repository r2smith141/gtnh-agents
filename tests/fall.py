#!/usr/bin/env python3
"""Digging where the ground is not what it seems: over a shaft nobody has seen, down an old one, under somebody's feet.

    tests/fall.py [server directory] [port]

Forge and the mod are enough, no pack is needed. The server is commanded through the file its console reads
(console.in, see run-headless.sh). Towers of stone are put up in the air by the spawn: do not run it on a world that
matters, and take a fresh one (what an earlier run saw is remembered).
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


def run(order, name="Miner", wait=60, **q):
    """The answer of an order, and the least health the agent had meanwhile (a fall is healed again soon)."""
    r, least, end = ask(order, name=name, wait=0, **q), 20, time.time() + wait
    while True:
        least = min(least, state(name)["health"])
        if "running" not in r or time.time() > end:
            return r, least
        r = ask("wait", name=name, wait=0.2)


ask("spawn", name="Miner")
console("gamemode 1 Miner")
X0, _, Z0 = (int(v) for v in state("Miner")["pos"])
TOP, DEEP = 200, 45


def tower(n, lid):
    """Stone 7 by 7 and 12 deep, and under its middle a shaft walled in, 45 deep: open from 'lid' blocks under the top."""
    x, z = X0 + 40 + 20 * n, Z0 + 40
    lines = ["setblock %d %d %d minecraft:stone" % (x + dx, y, z + dz) for y in range(TOP - 12, TOP) for dx in range(-3, 4) for dz in range(-3, 4)
             if dx or dz or y >= TOP - lid]
    lines += ["setblock %d %d %d minecraft:stone" % (x + dx, y, z + dz) for y in range(TOP - DEEP - 1, TOP - 12) for dx in range(-1, 2) for dz in range(-1, 2)
              if dx or dz or y == TOP - DEEP - 1]
    return x, z, lines


def put(name, x, z, y=TOP):
    if not state(name)["alive"]:  # (each case for itself, whatever became of the one before)
        ask("respawn", name=name)
        time.sleep(1)
    # (A body the chunks are not all loaded about is not ticked by the world, and breaks nothing: a while for that first.)
    at = "tp %s %.1f %d %.1f" % (name, x + .5, y, z + .5)
    console("gamemode 1 " + name, at, wait=6 if name == "Miner" else 1)
    console(at, "clear " + name, "give %s minecraft:diamond_pickaxe" % name, "gamemode 0 " + name, "effect %s 6 1 10" % name, wait=3)


def seen(x, z, y):
    """A block of lapis in the outer side of a tower, looked at from outside: known of, with nothing of the rock about it."""
    lines = ["setblock %d %d %d minecraft:lapis_block" % (x + 3, y, z)]
    lines += ["setblock %d %d %d minecraft:glass" % (x + 7 + dx, y - 1, z + dz) for dx in range(3) for dz in range(-1, 2)]
    console(*lines, wait=1)
    if not state("Miner")["alive"]:
        ask("respawn", name="Miner")
        time.sleep(1)
    console("gamemode 1 Miner", "tp Miner %.1f %d %.1f" % (x + 8.5, y, z + .5), wait=3)
    console(*[l.replace("glass", "air") for l in lines[1:]], wait=0.5)
    return [x + 3, y, z]


places = [tower(0, 1), tower(1, 3), tower(2, 0), tower(3, 1), tower(4, 12), tower(5, 0), tower(6, 0)]
for x, z, lines in places[::-1]:  # (the first last: from there it is a step to where the first case is)
    # (Blocks are put only where chunks are loaded: near enough for that, and too far off to see into the shafts.)
    console("tp Miner %.1f 120 %.1f" % (x + .5, Z0 + .5), wait=4)
    console(*lines, wait=1)
time.sleep(3)

# The block stood on, thin over a shaft nobody has seen.
x, z, _ = places[0]
put("Miner", x, z)
r, least = run("break", at=[x, TOP - 1, z], wait=40)
s = state("Miner")
check("the block underfoot, over a shaft nobody has seen: broken, and from beside it", r.get("ok") is True and least >= 14, [r, s["pos"], least])
ask("stop", name="Miner")
check("and what fell down the shaft is left there", s["pos"][1] > TOP - 7, [s["pos"]])

# Down through rock with a shaft in it, to a block under where the agent stands.
x, z, _ = places[1]
at = seen(x, z, TOP - 9)
put("Miner", x, z)
r, least = run("break", at=at, wait=60)
s = state("Miner")
check("down through rock with a shaft in it", r.get("ok") is True and least >= 14, [r, s["pos"], least])
ask("stop", name="Miner")

# An open shaft whose bottom is not in sight, with what is wanted in its wall.
x, z, _ = places[2]
at = seen(x, z, TOP - 8)
put("Miner", x - 2, z)
r, least = run("break", at=at, wait=60)
s = state("Miner")
check("down beside an open shaft", r.get("ok") is True and least >= 14, [r, s["pos"], least])
ask("stop", name="Miner")

# The block somebody else stands on.
x, z, _ = places[3]
ask("spawn", name="Mate")
put("Mate", x, z)
put("Miner", x - 2, z)
r, least = run("break", at=[x, TOP - 1, z], wait=30)
time.sleep(2)
s = state("Mate")
check("not from under another's feet", s["health"] >= 19 and s["pos"][1] > TOP - 3 and not r.get("ok"), [r, s["pos"], s["health"]])
ask("stop", name="Miner")
ask("despawn", name="Mate")

# Plain rock: down in it as before.
x, z, _ = places[4]
at = seen(x, z, TOP - 10)
put("Miner", x, z)
r, least = run("break", at=at, wait=60)
s = state("Miner")
check("down through sound rock", r.get("ok") is True and least >= 14, [r, s["pos"], least])
ask("stop", name="Miner")

# Ground that was there when it was last seen, round a corner, over the old shaft.
x, z, _ = places[5]
console("setblock %d %d %d minecraft:stone" % (x, TOP - 1, z), *["setblock %d %d %d minecraft:stone" % (x + dx, TOP + dy, z + dz) for dx, dz in ((-1, 1), (0, 1), (1, 1), (-1, -1), (0, -1), (1, -1), (-1, 2)) for dy in (0, 1)])
put("Miner", x + 1, z)
ask("goto", name="Miner", to=[x - 2.5, TOP, z + .5], walk=True, wait=20)
ask("goto", name="Miner", to=[x - 1.5, TOP, z + 3.5], walk=True, wait=20)
time.sleep(1)
console("setblock %d %d %d minecraft:air" % (x, TOP - 1, z))
r, least = run("goto", to=[x + 2.5, TOP, z + .5], walk=True, wait=30)
s = state("Miner")
check("not into a hole where there was ground before", s["health"] >= 19 and s["pos"][1] > TOP - 3, [r, s["pos"], s["health"]])
ask("stop", name="Miner")

# Left on one block in the air, ten over the ground: down by breaking it, as nothing else is left to do.
x, z, _ = places[4]
console("setblock %d %d %d minecraft:dirt" % (x, TOP + 9, z))
put("Miner", x, z, TOP + 10)
r, least = run("goto", to=[x + 2.5, TOP, z + .5], wait=60)
check("down from a single block in the air", r.get("ok") is True and least >= 8, [r, state("Miner")["pos"], least])
ask("stop", name="Miner")

# Many in one place, and pushed about, by an open shaft: out from its side, and past it.
x, z, _ = places[2]
crowd = ["Ash", "Bay", "Cob", "Dun"]
for n in crowd:
    ask("spawn", name=n)
    put(n, x + 1, z)
for n in crowd:
    ask("goto", name=n, to=[x - 1.5, TOP, z + .5], walk=True, wait=0)
low = 20
for _ in range(60):
    low = min([low] + [state(n)["health"] for n in crowd])
    time.sleep(0.2)
check("a crowd by an open shaft, and nobody in it", low >= 19, [low, [state(n)["pos"] for n in crowd]])
for n in crowd:
    ask("despawn", name=n)

# Told to walk straight over it.
put("Miner", x + 2, z)
r, least = run("walk", to=[x - 1.5, z + .5], wait=10)
check("walk: not into an open shaft", least >= 19 and state("Miner")["pos"][1] > TOP - 3, [r, least])

# A drop into a pit in which somebody stands, with an open shaft right beside it: come down on them, it would be pushed in.
x, z, _ = places[6]
ask("spawn", name="Mate")
put("Miner", x + 3, z)
console(*["setblock %d %d %d minecraft:air" % (x + 1, TOP - k, z) for k in (1, 2, 3)])
put("Mate", x + 1, z, TOP - 3)
r, least = run("goto", to=[x + 1.5, TOP - 3, z + .5], walk=True, maxFall=3, wait=30)
s, m = state("Miner"), state("Mate")
check("not down on another who stands beside a shaft", least >= 19 and s["pos"][1] > TOP - 4 and m["pos"][1] > TOP - 4 and m["health"] >= 19, [r, s["pos"], least, m["pos"], m["health"]])
ask("stop", name="Miner")
ask("despawn", name="Mate")
r, least = run("goto", to=[x + 1.5, TOP - 3, z + .5], walk=True, maxFall=3, wait=30)
s = state("Miner")
check("and down there once the place is free", r.get("arrived") is True and least >= 19, [r, s["pos"], least])

ask("despawn", name="Miner")
print("%d failed" % len(failed) if failed else "all passed")
sys.exit(bool(failed))
