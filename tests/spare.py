#!/usr/bin/env python3
"""The good pick is spared: what a weaker one does as well is broken with that.

    tests/spare.py [server directory] [port]

Forge and the mod are enough, no pack is needed. The server is commanded through the file its console reads
(console.in, see run-headless.sh). Use a world that does not matter.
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


ask("spawn", name="Sparer")
console("gamemode 1 Sparer")
p = ask("state", name="Sparer")["pos"]
X, Z = int(p[0]) + 20, int(p[2]) + 20
console("tp Sparer %d 210 %d" % (X, Z), wait=6)
console(*["setblock %d 200 %d minecraft:glass" % (X + a, Z + b) for a in range(-3, 4) for b in range(-3, 4)])


def worn(block, *tools, order=("break", {})):
    """What each tool (its name, the wear on it) has been used by the breaking of one block; and the answer."""
    console("gamemode 1 Sparer", "clear Sparer", "tp Sparer %.1f 201 %.1f" % (X + .5, Z + .5), "setblock %d 201 %d %s" % (X + 2, Z, block),
            *["give Sparer minecraft:%s 1 %d" % t for t in tools], "gamemode 0 Sparer", wait=2)
    r = ask(order[0], name="Sparer", at=[X + 2, 201, Z], wait=20, **order[1])
    has = {i["id"]: i["meta"] for i in ask("state", name="Sparer")["inventory"]}
    return [has.get("minecraft:" + n, 9999) - d for n, d in tools], r


IRON, STONE, WOOD = ("iron_pickaxe", 0), ("stone_pickaxe", 0), ("wooden_pickaxe", 0)
for what, block, tools, want in (
        ("stone: with the stone pick, the iron one spared", "minecraft:stone", (IRON, STONE), [0, 1]),
        ("and in whatever order they are carried", "minecraft:stone", (STONE, IRON), [1, 0]),
        ("iron ore: the stone pick gets it too", "minecraft:iron_ore", (IRON, STONE), [0, 1]),
        ("gold ore: only the iron pick gets it", "minecraft:gold_ore", (IRON, STONE), [1, 0]),
        ("stone: not with a pick that is nearly worn out", "minecraft:stone", (IRON, ("stone_pickaxe", 120)), [1, 0]),
        ("stone: not with one that is far slower", "minecraft:stone", (IRON, WOOD), [1, 0]),
        ("stone: the iron pick, with nothing else", "minecraft:stone", (IRON,), [1])):
    got, r = worn(block, *tools)
    check(what, r.get("ok") is True and got == want, [got, r])
# The one that is asked for: taken in hand, and dug with as it is.
console("gamemode 1 Sparer", "clear Sparer", "setblock %d 201 %d minecraft:stone" % (X + 2, Z), "give Sparer minecraft:stone_pickaxe", "give Sparer minecraft:iron_pickaxe", "gamemode 0 Sparer", wait=2)
h = ask("equip", name="Sparer", what="minecraft:iron_pickaxe")
r = ask("dig", name="Sparer", at=[X + 2, 201, Z], wait=20)
has = {i["id"]: i["meta"] for i in ask("state", name="Sparer")["inventory"]}
check("the iron pick, when that is taken in hand and dug with", r.get("ok") is True and has.get("minecraft:iron_pickaxe") == 1 and has.get("minecraft:stone_pickaxe") == 0, [h, r, has])
ask("despawn", name="Sparer")
print("%d failed" % len(failed) if failed else "all passed", flush=True)
sys.exit(1 if failed else 0)
