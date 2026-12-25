#!/usr/bin/env python3
"""Whether a fired clay bucket carries lava: filled at a source, walked about with for a minute, emptied into a seared tank.

    tests/claybucket.py [server directory] [port] [seconds]

Wants the full pack (Tinkers' Construct and Iguana Tweaks), and a world that does not matter: a floor is put up in the
air by the spawn. The server is commanded through the file its console reads (console.in, see run-headless.sh). Done on
Peaceful and again on Normal, since Peaceful heals what the bucket burns; the difficulty is put back to Peaceful.
Every step the agent takes is an order that routines give too (use, goto, block, count).
"""
import json, sys, time, urllib.error, urllib.request
server, port = (sys.argv[1:] + ["C:/GTNH/test-server"])[0], int((sys.argv[2:] + [25620])[0])
span, failed = float((sys.argv[3:] + [60])[0]), []
EMPTY, FULL, TANK = "IguanaTweaksTConstruct:clayBucketFired", "IguanaTweaksTConstruct:clayBucketLava", "TConstruct:LavaTank"
N = "Peeker"


def ask(order, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try: return json.load(urllib.request.urlopen(req, timeout=120))
    except urllib.error.HTTPError as e: return json.load(e)


def console(*lines, wait=1.5):
    with open(server + "/console.in", "a", newline="\n") as f: f.write("".join(l + "\n" for l in lines))
    time.sleep(wait)


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:900]), flush=True)
    if not ok: failed.append(what)
    return ok


def health(): return ask("state", name=N).get("health", 0)
def bag(): return {i.get("id"): i.get("count") for i in ask("state", name=N).get("inventory", [])}


def tank():
    # (What a machine shows is told only to one who has it in sight.)
    ask("look", name=N, at=[X + 2.5, 201.5, Z + .5])
    time.sleep(0.5)
    return ask("block", name=N, at=[X + 2, 201, Z], machine=True)


def walk(seconds):
    """To and fro over the floor, the health read about each half second: (health at the start, least, sum of the losses, [(second, loss)])."""
    begun, was, least, lost, when, leg = time.monotonic(), health(), 99, 0, [], 0
    first = was
    while time.monotonic() - begun < seconds:
        leg += 1
        ask("goto", name=N, to=[X + (12 if leg % 2 else 4) + .5, 201, Z + .5], wait=0)
        for _ in range(6):
            time.sleep(0.5)
            now = health()
            if now < was:
                lost += was - now
                when.append((round(time.monotonic() - begun, 1), round(was - now, 1)))
            was, least = now, min(least, now)
        if now < 6:
            print("      stopped at %.1f health, after %d s" % (now, time.monotonic() - begun))
            break
    ask("stop", name=N)
    return first, least, round(lost, 1), when


print("spawned:", ask("spawn", name=N).get("ok"))
console("gamemode 1 " + N)
p = ask("state", name=N)["pos"]
X, Z = int(p[0]) + 20, int(p[2]) + 20
console("tp %s %d 210 %d" % (N, X, Z), wait=8)
console(*["setblock %d %d %d minecraft:stone" % (X + a, y, Z + b) for y in (199, 200) for a in range(-2, 16) for b in range(-3, 6)], wait=3)
try:
    for name, level in (("Peaceful", 0), ("Normal", 2)):
        print("--", name)
        console("difficulty %d" % level, "clear " + N, "gamemode 1 " + N, "setblock %d 201 %d minecraft:air" % (X + 2, Z), "setblock %d 200 %d minecraft:lava" % (X, Z + 3),
                "tp %s %.1f 201 %.1f" % (N, X + .5, Z + .5), wait=2)
        console("setblock %d 201 %d %s" % (X + 2, Z, TANK), "give %s %s 2" % (N, EMPTY), "gamemode 0 " + N, wait=3)
        t = tank()
        check("the tank stands empty", t.get("id") == TANK and all(not i["amount"] for i in t.get("tanks", [])) and t.get("tanks") is not None, t)
        check("two clay buckets in the bag", bag().get(EMPTY) == 2, bag())
        print("      without lava, health at the start, least, lost, when:", walk(min(20, span)))
        r = ask("use", name=N, **{"on": "minecraft:lava", "with": EMPTY, "times": 1, "radius": 16, "wait": 40})
        if not check("filled at the source", r.get("ok") is True and bag().get(FULL) == 1 and bag().get(EMPTY) == 1, [r, bag()]): continue
        print("      gained", r.get("gained"), "lost", r.get("lost"))
        print("      with the full bucket, health at the start, least, lost, when:", walk(span))
        check("alive, and the bucket still full", health() > 0 and bag().get(FULL) == 1, [health(), bag()])
        r = ask("use", name=N, **{"at": [X + 2, 201, Z], "with": FULL, "go": True, "wait": 40})
        t = tank()
        check("emptied into the tank: 1000 of lava", r.get("ok") is True and [(i["fluid"], i["amount"]) for i in t.get("tanks", [])] == [("lava", 1000)], [r, t.get("tanks")])
        check("the bucket is used up", FULL not in bag() and bag().get(EMPTY) == 1, bag())
        print("      gained", r.get("gained"), "lost", r.get("lost"), "health", health(), "bag", bag())
        console("setblock %d 200 %d minecraft:stone" % (X, Z + 3))
finally:
    console("difficulty 0", "clear " + N)
    ask("despawn", name=N)
print("%d failed" % len(failed) if failed else "all passed", flush=True)
sys.exit(1 if failed else 0)
