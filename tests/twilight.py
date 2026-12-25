#!/usr/bin/env python3
"""Through the Twilight Forest's portal and back, and back again after dying there.

    tests/twilight.py [server directory] [port]

For the whole pack (a server with the Twilight Forest). Do not run it on a world that matters: it leaves a floor of
grass with a portal in it, and the portal the mod makes on the far side.
"""
import json, sys, time, urllib.request

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/test-server"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25620
NAME, FOREST, POOL = "Woodsman", 7, "TwilightForest:tile.TFPortal"
failed = []


def ask(order, timeout=200, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(dict(q, name=NAME)).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines):
    with open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:500]), flush=True)
    if not ok:
        failed.append(what)


def rests():
    """Where it stands, and whether it still stands there three seconds on."""
    p = ask("state")["pos"]
    time.sleep(3)
    q = ask("state")["pos"]
    return max(abs(a - b) for a, b in zip(p, q)) < 0.1, p, q


ask("despawn")
ask("spawn")
console("gamemode 1 " + NAME)
time.sleep(1)
X, _, Z = (int(v) for v in ask("state")["pos"])
Y = 120
console(*["setblock %d %d %d minecraft:%s" % (X + x, Y + y, Z + z, "dirt" if y == -2 else "grass") for x in range(-4, 12) for z in range(-4, 6) for y in (-2, -1)])
# (One cell of it: a pool of four, set one by one, turns back to water at the second. The far side's is of four.)
console("setblock %d %d %d %s" % (X + 6, Y - 1, Z, POOL))
console("tp %s %.1f %d %.1f" % (NAME, X + 0.5, Y, Z + 0.5), "gamemode 0 " + NAME)
time.sleep(3)
print("the pool:", ask("region", box=[X + 6, Y - 1, Z, X + 6, Y - 1, Z]).get("kinds"))
r = ask("goto", to=[X + 6.5, Y - 1, Z + 0.5], wait=20)
check("goto: keeps out of it, and names the order that does not", not r["ok"] and "through" in r["error"], r)
r = ask("walk", to=[X + 5.8, Z + 0.5], range=0.05, wait=20)
time.sleep(3)
check("on the pool's rim nothing happens", ask("state")["dimension"] == 0, r)
r = ask("through", wait=120)
check("through: into the forest", r.get("ok") is True and r.get("dimension") == FOREST and "portal" in r, r)
check("through: and stands still there", rests()[0], rests())
there = r.get("portal")
back = ask("through", at=there, wait=120) if there else {"ok": False}
check("through: and back", back.get("ok") is True and back.get("dimension") == 0, back)
check("through: and stands still here", rests()[0], rests())
console("tp %s %.1f %d %.1f" % (NAME, X + 2.5, Y, Z + 0.5))
time.sleep(2)
r = ask("walk", to=[X + 6.5, Z + 0.5], wait=30)
check("walk: ends where a portal took it to another world", not r["ok"] and "another world" in r["error"] and ask("state")["dimension"] == FOREST, r)
check("walk: and stands still there", rests()[0], rests())
r = ask("through", wait=120)
check("through: back from that", r.get("dimension") == 0, r)
r = ask("through", wait=120)
check("through: in again", r.get("dimension") == FOREST, r)
console("kill " + NAME)
time.sleep(2)
s = ask("respawn")
time.sleep(5)
s = ask("state")
print("back from dying: dimension %s at %s, the portal at %s" % (s.get("dimension"), s.get("pos"), r.get("portal")))
if s.get("dimension") == FOREST:
    r = ask("through", wait=120)
    check("through: back after dying there", r.get("ok") is True and r.get("dimension") == 0, r)
ask("despawn")
print("%d failed" % len(failed) if failed else "all passed")
sys.exit(bool(failed))
