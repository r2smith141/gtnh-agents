#!/usr/bin/env python3
"""The step out of a portal goes by what was seen, not by what is behind the wall.

    tests/portal.py [server directory] [port]

For a server with allow-nether=false (server.properties): the agent then stays in the portal it stands in, steps out of
it to a place clear of portals, and tries again. The only such place has another portal hidden round its corner, in the
rock. Do not run it on a world that matters: it leaves its rock and its portals there.
"""
import json, sys, time, urllib.request

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/test-server"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25620
NAME = "Porter"
if "allow-nether=false" not in open(server + "/server.properties").read():
    sys.exit("this server lets agents through to the Nether: allow-nether=false is wanted")


def ask(order, timeout=90, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines):
    with open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))


ask("despawn", name=NAME)
ask("spawn", name=NAME)
console("gamemode 1 " + NAME)
time.sleep(1)
X, _, Z = (int(v) for v in ask("state", name=NAME)["pos"])
Y = 150
# The portal stands along x in the plane z = 0, open cells x 0..1, y 0..2. Before its cell x = 0 a passage two deep
# (z 1, 2), and nothing else. The hidden one stands along z in the plane x = 1, open cells z 4..5 and round the corner
# at z 3 (so its frame is z 2 and z 5): never in sight from the passage.
first = {(x, y, 0) for x in (0, 1) for y in (0, 1, 2)}
hidden = {(1, y, z) for y in (0, 1, 2) for z in (3, 4)}
frames = {(x, y, 0) for x in range(-1, 3) for y in range(-1, 4)} | {(1, y, z) for y in range(-1, 4) for z in range(2, 6)}
passage = {(0, y, z) for y in (0, 1) for z in (1, 2)}
rock = [(x, y, z) for x in range(-3, 5) for y in range(-3, 6) for z in range(-3, 9)]
console(*["setblock %d %d %d minecraft:%s" % (X + x, Y + y, Z + z, "air" if (x, y, z) in passage else "obsidian" if (x, y, z) in frames else "stone") for x, y, z in rock])
time.sleep(1)
for cells, meta in ((first, 1), (hidden, 2)):
    console(*["setblock %d %d %d minecraft:air" % (X + x, Y + y, Z + z) for x, y, z in sorted(cells)])
    time.sleep(0.5)
    # (Lit as a hand lights it.)
    x, y, z = min(cells)
    console("setblock %d %d %d minecraft:fire" % (X + x, Y + y, Z + z))
    time.sleep(1)
console("tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y, Z + 2.5), "gamemode 0 " + NAME)
time.sleep(3)
kind = lambda x, y, z: ask("region", box=[X + x, Y + y, Z + z] * 2)["kinds"][0]
print("the portal: %s, the hidden one: %s" % (kind(0, 0, 0), kind(1, 0, 3)))
ready = kind(0, 0, 0).startswith("minecraft:portal") and not kind(1, 0, 3).startswith("minecraft:portal")  # (nor known of: rock nobody saw, or the open air that was there)
ask("through", name=NAME, at=[X, Y, Z], wait=0)
been, out = False, False
for _ in range(150):
    z = ask("state", name=NAME)["pos"][2] - Z
    been |= z < 1
    out |= been and z > 2.2
    if out:
        break
    time.sleep(0.15)
ask("stop", name=NAME)
ask("despawn", name=NAME)
ok = ready and out
print(("ok    " if ok else "FAIL  ") + "out of the portal to the one clear place, whatever is hidden beside it" + ("" if ok else "   got: %s" % [ready, been, out]))
sys.exit(not ok)
