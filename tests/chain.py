#!/usr/bin/env python3
"""The whole chain on a running server: an empty chest on the ground, bodies with empty hands, and a goal. The scheduler plans,
the runner carries out, and no LLM has a say. Not on a world that matters.

    tests/chain.py <control port> <server directory> [bodies] [minutes] [idle]     (6 and 8 unless given)

A vanilla goal, for a server with Forge and this mod: a furnace and stone tools. With "idle"
the hands left over lay in stocks meanwhile, as the scheduler has them do. Needs the branch the scheduler is on."""
import json
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT, SERVER = int(sys.argv[1]), pathlib.Path(sys.argv[2])
IDLE = "idle" in sys.argv
MANY, MINUTES = int(sys.argv[3]) if len(sys.argv) > 3 else 6, float(sys.argv[4]) if len(sys.argv) > 4 else 8
GOAL = {"minecraft:furnace": 1, "minecraft:stone_pickaxe": 1, "minecraft:stone_axe": 1, "minecraft:stone_shovel": 1, "minecraft:stone_sword": 1}


def ask(order, **q):
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/{order}", json.dumps(q).encode()), timeout=60) as r:
        return json.loads(r.read())


def console(*lines):
    with open(SERVER / "console.in", "a", newline="\n") as f:
        f.write("".join(s + "\n" for s in lines))


def main():
    names = [f"Hand{i}" for i in range(1, MANY + 1)]
    console("difficulty 0", "gamerule doMobSpawning false", "time set 1000")
    for n in names:
        ask("spawn", name=n)
    console(*[f"clear {n}" for n in names])
    for j in ask("jobs")["jobs"]:
        if j["status"] in ("open", "taken", "blocked"):
            ask("job", id=j["id"], status="dropped")
    time.sleep(3)
    at = ask("state", name=names[0])["pos"]
    base = [int(at[0]) + 2, int(at[1]), int(at[2])]
    x, y, z = base
    console(f"setblock {x} {y - 1} {z} minecraft:stone", f"setblock {x} {y} {z} minecraft:chest", f"setblock {x} {y + 1} {z} minecraft:air")
    time.sleep(1)
    ask("store", name=names[0], near=base, radius=4)
    ask("tend", name=names[0], at=base)
    here = tempfile.mkdtemp(prefix="chain-")
    print("chest at", base, " world's directory", here, flush=True)

    def scheduler(*a, **kw):
        return subprocess.run([sys.executable, "-m", "scheduler", "--port", str(PORT), "--dir", here, *map(str, a)], cwd=ROOT, text=True, capture_output=True, timeout=120, **kw)

    going = []
    for args in (["base", *base], ["gather", "minecraft:cobblestone@0", "--what", "minecraft:stone", "--seconds", 3, "--tool", "minecraft:wooden_pickaxe"],
                 *([] if IDLE else [["level", k, 0] for k in ("ore:logWood", "minecraft:cobblestone@0", "minecraft:gravel@0", "minecraft:coal@0", "any:food")]),
                 ["plan", *(w for p in GOAL.items() for w in p)], ["want", *(w for p in GOAL.items() for w in p)]):
        r = scheduler(*args)
        print("$", args[0], r.stdout.strip()[-1800:], r.stderr.strip()[-800:], flush=True)
        if r.returncode:
            return 1
    began, last, done = time.monotonic(), {}, False
    log = open(pathlib.Path(here) / "scheduler.log", "w")
    try:
        going.append(subprocess.Popen([sys.executable, str(ROOT / "scripts" / "run.py"), "--port", str(PORT), "serve"], stdout=log, stderr=log))
        time.sleep(2)
        going.append(subprocess.Popen([sys.executable, "-u", "-m", "scheduler", "--port", str(PORT), "--dir", here, "run"], cwd=ROOT, stdout=log, stderr=log))
        while time.monotonic() - began < 60 * MINUTES and not done:
            time.sleep(1)
            for j in ask("jobs")["jobs"]:
                now = (j["status"], j.get("who"))
                if last.get(j["id"]) != now:
                    last[j["id"]] = now
                    print(f"{time.monotonic() - began:6.1f} s  {j['id']:5} {j['status']:8} {str(j.get('who') or ''):9} {j['goal'][:90]}  {(j.get('note') or '')[:200] if j['status'] == 'blocked' else ''}", flush=True)
            for p in going:
                if p.poll() is not None:
                    print("ended by itself:", p.args[1:4], p.returncode)
                    return 1
            holds = ask("store", name=names[0], near=base, radius=8).get("holds", {})
            done = all(sum(c for i, c in holds.items() if i.split("@")[0] == k) >= n for k, n in GOAL.items())
        print(("ok    " if done else "FAIL  ") + f"chain: {MANY} bodies from an empty chest to a furnace and stone tools, {time.monotonic() - began:.0f} s", holds)
        return 0 if done else 1
    finally:
        for p in going:
            p.terminate()
        log.close()
        print("--- what the runner and the scheduler said last\n" + open(log.name).read()[-1500:])
        for n in names:
            ask("despawn", name=n)


if __name__ == "__main__":
    sys.exit(main())
