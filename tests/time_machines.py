#!/usr/bin/env python3
"""The game's time warped on the full pack (Time.java): the same machines, the same journeys, and the pace reached.

    tests/time_machines.py [port]                                                               port 25690 unless given

Against a running server with GregTech, the lab, time.enabled on and time.most 100. Spare world only: it spawns agents
and sends them about. tests/time_warp.py tries the order itself.
"""
import json, sys, time, urllib.request

port = int(sys.argv[1]) if len(sys.argv) > 1 else 25690
GT, failed = "gregtech:gt.blockmachines@", []
NAMES = ["Wanda", "Willem", "Wilma"]


def ask(order, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=200))
    except urllib.error.HTTPError as e:
        return json.load(e)


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:900]), flush=True)
    if not ok:
        failed.append(what)


def reached(rate, seconds, **more):
    ask("time", rate=rate, ticks=72000, idle=True, **more) if rate > 1 else ask("time", rate=1)
    a, t = ask("time")["tick"], time.time()
    time.sleep(seconds)
    v = (ask("time")["tick"] - a) / (time.time() - t)
    ask("time", rate=1)
    return v


print("      nobody in the world: %.0f ticks a second (asked for 2000)" % reached(100, 8))

# ---- a GregTech machine: steam through three pipes to an alloy smelter, two makings of 400 ticks (as in tests/lab.py)
ask("lab_reset", plot="w_gt")
r = ask("lab_do", plot="w_gt", do=[{"place": GT + "5122", "at": [2 + i, 0, 5], "connect": ["west", "east"] if i else ["east"]} for i in range(3)] + [
    {"place": GT + "118", "at": [5, 0, 5], "facing": "north", "output": "east"},
    {"put": "gregtech:gt.metaitem.01@11035", "count": 48, "at": [5, 0, 5]}, {"put": "gregtech:gt.metaitem.01@11057", "count": 16, "at": [5, 0, 5]}])
check("the alloy smelter is built", r["ok"], r)
ask("lab_save", plot="w_gt")
found = {}
for rate in (1, 5, 20):
    if rate > 1:
        ask("time", rate=rate, ticks=5000, idle=True)
    t = time.time()
    r = ask("lab_test", plot="w_gt", ticks=1000, steps=[{"fluid": "steam", "count": 100, "at": [2, 0, 5], "every": 1}],
            expect=[{"item": "ore:ingotBronze", "min": 8, "at": [5, 0, 5]}], **{"from": "w_gt"})
    ask("time", rate=1)
    found[rate] = [r.get("passed"), r.get("expect"), r.get("steps")]
    print("      rate %d: 1000 ticks in %.1f s, %s" % (rate, time.time() - t, json.dumps(found[rate])[:300]))
check("GregTech: the same makings, at the same ticks, for the same steam", found[1][0] is True and found[1] == found[5] == found[20], found)

# ---- several agents on the way
for n in NAMES:
    ask("spawn", name=n)
time.sleep(5)
home = ask("state", name=NAMES[0])["pos"]
seq = ask("next", wait=0)["seq"]


def journey(to, rate):
    """All sent off at once; how each fared: whether it came there, and in how many ticks."""
    global seq
    a = ask("time", auto=rate)["tick"]
    t, out = time.time(), {}
    for i, n in enumerate(NAMES):
        ask("goto", name=n, to=[to[0] + 3 * i, to[1]], range=2, wait=0)
    while len(out) < len(NAMES) and time.time() - t < 240:
        r = ask("next", after=seq, wait=20)
        seq = r["seq"]
        for e in r["ended"]:
            out[e["name"]] = (e["answer"].get("ok"), ask("time")["tick"] - a, "" if e["answer"].get("ok") else e["answer"].get("error"))
    ask("time", auto=1)
    return out, time.time() - t


far = [home[0] + 60, home[2] + 20]
for leg, (to, rate) in enumerate([(far, 1), (home[::2], 1), (far, 10), (home[::2], 10), (far, 1), (home[::2], 1)]):
    out, took = journey(to, rate)
    print("      leg %d, auto %d: %.1f s  %s" % (leg + 1, rate, took, json.dumps(out)), flush=True)
    found["leg", leg] = out
came = lambda leg: sum(1 for o in found["leg", leg].values() if o[0])
check("as many arrive warped as not", came(2) + came(3) >= max(came(0) + came(1), came(4) + came(5)), [came(i) for i in range(6)])

print("      three agents standing about: %.0f ticks a second (asked for 2000)" % reached(100, 8))
print("%d failed" % len(failed) if failed else "all ok")
sys.exit(1 if failed else 0)
