#!/usr/bin/env python3
"""The whole chain on a running server: an empty chest on the ground, bodies with empty hands, and a goal. The scheduler plans,
the runner carries out, and no LLM has a say. Not on a world that matters.

    tests/chain.py <control port> <server directory> [bodies] [minutes] [idle] [goal='{"id": n}']     (6 and 8 unless given)

A vanilla goal, for a server with Forge and this mod: a furnace and stone tools. With "idle"
the hands left over lay in stocks meanwhile, as the scheduler has them do. Needs the branch the scheduler is on."""
import asyncio
import json
import math
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts")]
from gtnh import Line  # noqa: E402

PORT, SERVER = int(sys.argv[1]), pathlib.Path(sys.argv[2])
IDLE = "idle" in sys.argv
MANY, MINUTES = int(sys.argv[3]) if len(sys.argv) > 3 else 6, float(sys.argv[4]) if len(sys.argv) > 4 else 8
GOAL = {"minecraft:furnace": 1, "minecraft:stone_pickaxe": 1, "minecraft:stone_axe": 1, "minecraft:stone_shovel": 1, "minecraft:stone_sword": 1}
GOAL = next((json.loads(a[5:]) for a in sys.argv if a.startswith("goal=")), GOAL)


def ask(order, **q):
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/{order}", json.dumps(q).encode()), timeout=60) as r:
        return json.loads(r.read())


def console(*lines):
    with open(SERVER / "console.in", "a", newline="\n") as f:
        f.write("".join(s + "\n" for s in lines))


class Watch(threading.Thread):
    """What each body is at, four times a second, and how far it walks: where the time goes."""

    KINDS = (("going to", "walk"), ("breaking a way", "dig a way"), ("breaking", "break"), ("picking up", "pick up"), ("looking for", "look"))

    def __init__(self, names):
        super().__init__(daemon=True)
        self.names, self.over, self.spent, self.walked = names, False, {n: {} for n in names}, {n: 0.0 for n in names}

    def run(self):
        line = asyncio.new_event_loop()
        line.run_until_complete(self.look())

    async def look(self):
        line = await Line.open(PORT + 1000)
        was, then = {}, time.monotonic()
        while not self.over:
            p, now = (await line.order("pulse"))["agents"], time.monotonic()
            for n in self.names:
                b = p.get(n)
                if b is None:
                    continue
                doing = str(b["doing"] or "")
                kind = next((k for w, k in self.KINDS if doing.startswith(w)), "other work") if b["task"] else "idle"
                self.spent[n][kind] = self.spent[n].get(kind, 0) + now - then
                if n in was and kind == "walk":
                    self.walked[n] += math.dist(was[n][::2], b["pos"][::2])
                was[n] = b["pos"]
            then = now
            await asyncio.sleep(0.25)
        line.close()

    def tell(self, since):
        """And of the runner's own log: how long each order took for what it brought."""
        kinds = [*dict.fromkeys(k for s in self.spent.values() for k in s)]
        print("--- seconds each body spent, and blocks walked\n" + "".join(f"{k:>12}" for k in ["", *kinds, "blocks", "blocks/s"]))
        for n, s in self.spent.items():
            print("".join(f"{v:>12}" for v in [n, *(f"{s.get(k, 0):.0f}" for k in kinds), f"{self.walked[n]:.0f}", f"{self.walked[n] / s['walk']:.1f}" if s.get("walk") else "-"]))
        print("--- each gathering and crafting: body, kind, made, seconds, seconds each")
        for l in open(ROOT / "scripts" / "runs" / f"{PORT}.jsonl", encoding="utf-8"):
            o = json.loads(l)
            if o["at"] >= since and o.get("routine") in ("gather", "craft") and o["state"] != "running":
                made = o["result"].get("got" if o["routine"] == "gather" else "made") or 0
                print(f"  {o['body']:7} {o['routine']:6} {str(o['args'].get('want') or o['args'].get('what')):30} {made:4} {o['seconds']:7.1f} {o['seconds'] / made if made else 0:7.1f}  {o['state'] if o['state'] != 'done' else ''}")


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
    began, last, done, since = time.monotonic(), {}, False, time.strftime("%F %T")
    watch = Watch(names)
    watch.start()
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
        print(("ok    " if done else "FAIL  ") + f"chain: {MANY} bodies from an empty chest to {', '.join(GOAL)}, {time.monotonic() - began:.0f} s", holds)
        return 0 if done else 1
    finally:
        watch.over = True
        for p in going:
            p.terminate()
        log.close()
        print("--- what the runner and the scheduler said last\n" + open(log.name).read()[-1500:])
        watch.tell(since)
        for n in names:
            ask("despawn", name=n)


if __name__ == "__main__":
    sys.exit(main())
