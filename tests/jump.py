#!/usr/bin/env python3
"""Set down far off and back again: the world goes on ticking the body, and what it digs breaks.

    tests/jump.py [server directory] [port]

Forge and the mod are enough, no pack is needed. The server is commanded through the file its console reads
(console.in, see run-headless.sh). Use a view-distance of 4 or so, and a world that does not matter.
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


ask("spawn", name="Jumper")
console("gamemode 1 Jumper")
p = ask("state", name="Jumper")["pos"]
X, Z = int(p[0]) + 30, int(p[2]) - 120
console("tp Jumper %d 220 %d" % (X, Z), wait=8)
console(*["setblock %d 200 %d minecraft:stone" % (X + a, Z + b) for a in range(-3, 4) for b in range(-3, 4)], *["setblock %d 201 %d minecraft:stone" % (X + 2, Z + b) for b in range(-3, 4)])
for how, b in (("where it was", -2), ("carried off 160 blocks and back", 0), ("and once more", 2)):
    if b > -2:
        console("gamemode 1 Jumper", "tp Jumper %d 220 %d" % (X + 160, Z), wait=10)
    console("gamemode 1 Jumper", "tp Jumper %.1f 201 %.1f" % (X + .5, Z + .5), "give Jumper minecraft:iron_pickaxe", "gamemode 0 Jumper", wait=1)
    end, r = time.time() + 20, {}
    while time.time() < end and not (r.get("ok") is True and "running" not in r):
        r = ask("break", name="Jumper", at=[X + 2, 201, Z + b], wait=10)
        ask("stop", name="Jumper")
        time.sleep(1)
    check("a block breaks: " + how, r.get("ok") is True and "running" not in r, r)
ask("despawn", name="Jumper")
print("%d failed" % len(failed) if failed else "all passed", flush=True)
sys.exit(1 if failed else 0)
