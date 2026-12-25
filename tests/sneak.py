#!/usr/bin/env python3
"""A block clicked crouching ('use' with "sneak"): it is a player's sneak click, and reach and sight hold as for any.
And what the game says in chat to a click ("told"), and nothing else that is said.

    tests/sneak.py [server directory] [port]

A small stone platform is put up in the air by the world's spawn, and taken away after. The server is commanded through
the file its console reads (console.in, see run-headless.sh). Do not run it on a world that matters.
"""
import json, sys, time, urllib.error, urllib.request

server = sys.argv[1] if len(sys.argv) > 1 else "C:/GTNH/test-server"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25620
NAME, failed = "Croucher", []


def ask(order, **q):
    r = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(r, timeout=90))
    except urllib.error.HTTPError as e:
        return json.load(e)


def me(order, **q):
    return ask(order, name=NAME, **q)


def console(*lines, wait=1.5):
    with open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))
    time.sleep(wait)


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:600]), flush=True)
    if not ok:
        failed.append(what)


def cell(at):
    return ask("region", box=[*at, *at])["kinds"][0]


me("spawn")
time.sleep(3)
if not me("state")["alive"]:
    me("respawn")
    time.sleep(3)
X, GROUND, Z = (int(v // 1) for v in me("state")["pos"])
Y = 200


def fill(y0, y1, block):
    return ["setblock %d %d %d %s" % (X + x, y, Z + z, block) for y in range(y0, y1 + 1) for x in range(-3, 9) for z in range(-3, 4)]


# The floor, a chest to the east of the agent, another behind a wall, and one too far off to touch.
chest, hidden, far = [X + 2, Y + 1, Z], [X, Y + 1, Z + 3], [X + 8, Y + 1, Z]
console(*fill(Y, Y, "minecraft:stone"), *fill(Y + 1, Y + 3, "minecraft:air"), *["setblock %d %d %d minecraft:chest" % tuple(c) for c in (chest, hidden, far)],
        *["setblock %d %d %d minecraft:stone" % (X + x, y, Z + 2) for x in range(-3, 4) for y in (Y + 1, Y + 2, Y + 3)],
        "tp %s %d %d %d" % (NAME, X, Y + 1, Z), "clear " + NAME, "give %s minecraft:dirt 8" % NAME, wait=4)
top = [chest[0], Y + 2, Z]


def upright(what):
    time.sleep(0.3)
    r = me("use", at=chest, side=1)
    check(what, r["ok"] and r["opened"], r)
    me("close")


try:
    me("equip", what="minecraft:dirt")
    r = me("use", at=chest, side=1)
    check("a plain click opens the chest, with dirt in hand too", r["ok"] and r["opened"], r)
    me("close")
    r = me("use", at=chest, side=1, sneak=True)
    check("a sneak click does not open it, and puts the dirt on it", r["ok"] and not r["opened"] and cell(top).startswith("minecraft:dirt"), [r, cell(top)])
    console("setblock %d %d %d minecraft:air" % tuple(top))
    upright("and the next click is a plain one again")

    r = me("use", at=chest, side=1, sneak=True, **{"with": "minecraft:dirt"})
    check("the same when the thing is named and brought to hand", r["ok"] and not r["opened"] and cell(top).startswith("minecraft:dirt"), [r, cell(top)])
    console("setblock %d %d %d minecraft:air" % tuple(top))
    upright("and the agent stands upright after")

    for what, at in (("behind a wall", hidden), ("out of reach", far)):
        plain, r = me("use", at=at), me("use", at=at, sneak=True)
        check("a chest %s is refused to a sneak click as to a plain one" % what, not plain["ok"] and not r["ok"] and r["error"] == plain["error"], [plain, r])
    # A bed by day answers a click in chat: that nobody sleeps now, or (with Hodgepodge) that the agent will come back
    # to life there, which it says only when that is new.
    bed = [X, Y + 1, Z - 2]
    console("time set 1000", "setblock %d %d %d minecraft:bed 0" % (X, Y + 1, Z - 3), "setblock %d %d %d minecraft:bed 8" % tuple(bed))
    for how in ({}, {"with": "hand"}):
        console("spawnpoint %s %d %d %d" % (NAME, X, GROUND, Z))
        r = me("use", at=bed, **how)
        check("what the bed says to a click is told%s" % (" (gone to)" if how else ""), r["ok"] and len(r.get("told", [])) == 1 and any(w in r["told"][0].lower() for w in ("sleep", "respawn")), r)
    console("say something else", wait=0.5)
    r = me("use", at=chest, side=1)
    me("close")
    check("a click that nothing is said to tells nothing, whatever else was said", r["ok"] and r["opened"] and "told" not in r, r)

    r = me("use", sneak=True)
    check("sneak without a block is refused", not r["ok"] and "sneak" in r["error"], r)
finally:
    # (Set down where it came in: it comes back where it left, and there will be no floor up here.)
    console("tp %s %d %d %d" % (NAME, X, GROUND, Z))
    me("despawn")
    console(*fill(Y, Y + 3, "minecraft:air"))
print("%d failed" % len(failed) if failed else "all passed")
sys.exit(bool(failed))
