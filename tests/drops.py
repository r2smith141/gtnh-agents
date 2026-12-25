#!/usr/bin/env python3
"""What falls out of a block that an agent has broken is left to that agent by the others for ten seconds.

    tests/drops.py [server directory] [port]

On a floor in the air one agent puts a crafting table down and breaks it, ten times over, with another standing in the
next cell. Then what is left lying is the other's after ten seconds. The server is commanded through the file its
console reads (console.in). Do not run it on a world that matters.
"""
import json, sys, time, urllib.request, urllib.error

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/base-lite"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25661
ONE, OTHER, TABLE, failed = "Digger", "Neighbour", "minecraft:crafting_table", []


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


def carried(who):
    return sum(i["count"] for i in ask("state", name=who)["inventory"] if i["id"] == TABLE)


for n in (ONE, OTHER):
    ask("despawn", name=n)
    ask("spawn", name=n)
    if not ask("state", name=n)["alive"]:  # (An earlier run may have taken the floor from under it.)
        ask("respawn", name=n)
at = ask("state", name=ONE)["pos"]
X, Y, Z = int(at[0]) // 16 * 16 + 8, 150, int(at[2]) // 16 * 16 + 8
console(*("setblock %d %d %d minecraft:stone" % (X + x, Y, Z + z) for x in range(-6, 7) for z in range(-6, 7)))
time.sleep(3)
console("clear " + ONE, "clear " + OTHER, "tp %s %d %d %d" % (ONE, X - 2, Y + 1, Z), "tp %s %d %d %d" % (OTHER, X + 1, Y + 1, Z), "give %s %s 1" % (ONE, TABLE))
time.sleep(3)
kept, said = 0, []
for i in range(10):
    a = ask("place", name=ONE, at=[X, Y + 1, Z], what=TABLE, wait=20)
    b = ask("break", name=ONE, at=[X, Y + 1, Z], built=True, wait=20)
    kept += carried(ONE) == 1 and carried(OTHER) == 0
    said.append([a.get("error"), b.get("error")])
    if carried(ONE) != 1:
        console("clear " + OTHER, "give %s %s 1" % (ONE, TABLE))
        time.sleep(1.5)
check("the table comes back to who broke it, ten times of ten", kept == 10, [kept, said])

# ('dig' does not pick up what drops: it is left where it falls, and its owner goes off.)
# (Out of the cell first: it may stand there, having fetched the table.)
ask("goto", name=ONE, to=[X - 2, Y + 1, Z], range=0.5, wait=20)
r0 = ask("place", name=ONE, at=[X, Y + 1, Z], what=TABLE, wait=20)
ask("goto", name=ONE, to=[X - 3, Y + 1, Z], range=0.5, wait=20)
r = ask("dig", name=ONE, at=[X, Y + 1, Z], wait=20)
ask("goto", name=ONE, to=[X - 6, Y + 1, Z], range=0.5, wait=20)
r2 = ask("collect", name=OTHER, range=4, what=TABLE, ticks=60, wait=20)
check("the other leaves it lying at first", carried(OTHER) == 0 and carried(ONE) == 0, [r0, r, r2, carried(ONE)])
time.sleep(11)
r = ask("collect", name=OTHER, range=6, what=TABLE, wait=20)
check("and takes it up after ten seconds", carried(OTHER) == 1, r)

for n in (ONE, OTHER):
    ask("despawn", name=n)
# (The floor stays: whoever comes back in would stand over nothing, and fall.)
print("FAILED: " + "; ".join(failed) if failed else "all passed")
sys.exit(bool(failed))
