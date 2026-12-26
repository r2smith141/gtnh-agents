#!/usr/bin/env python3
"""A module built by several agents on a running server with the full pack: the planner, the scheduler and the runner as they
are, no LLM. Then it is spoilt in two places, and the same order given again must mend those and nothing else.

    tests/assemble_live.py <control port> <server directory> [module] [agents] [minutes] [south]
    tests/assemble_live.py 25630 C:/GTNH/lab-server boiler_steam 6 20 east     (from the module on, these unless given)

Needs GregTech, the mod with `use`'s "toward", room for the agents in the config (agents.max) and PyYAML. A stone platform is
put up in the air near the world's spawn, with chests that hold the materials, and taken away after. The server is commanded
through the file its console reads (console.in). Every open job on that server's board is dropped, so do not run it on a
world that matters: it refuses the server of the game that is played, and any that is not the one in the folder named."""
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "modules"), str(ROOT / "tests")]
import build  # noqa: E402
import same_server  # noqa: E402

if len(sys.argv) < 3:
    sys.exit("say which server: tests/assemble_live.py <control port> <server directory> [module] [agents] [minutes] [south]")
given = sys.argv[1:] + [None] * 6
PORT, SERVER = int(given[0]), pathlib.Path(given[1])
TOKEN = os.environ.get("GTNH_TOKEN") or os.environ.get("GTNH_AGENTS_TOKEN", "")
MODULE, MANY, MINUTES, SOUTH = given[2] or "boiler_steam", int(given[3] or 6), float(given[4] or 20), given[5] or "east"
Y = 200
STATS = '{GT.ToolStats:{PrimaryMaterial:"Steel",SecondaryMaterial:"Wood",MaxDamage:51200L,Damage:0L}}'
failed = []


def ask(order, **q):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}/{order}", json.dumps(q).encode())
    if TOKEN:
        r.add_header("Authorization", "Bearer " + TOKEN)
    try:
        return json.load(urllib.request.urlopen(r, timeout=120))
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines, wait=1.5):
    # (In parts, so that no tick has thousands of them.)
    for i in range(0, len(lines), 400):
        with open(SERVER / "console.in", "a", newline="\n") as f:
            f.write("".join(s + "\n" for s in lines[i:i + 400]))
        time.sleep(1)
    time.sleep(wait)


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"   got: {str(got)[:1500]}"), flush=True)
    if not ok:
        failed.append(what)
    return ok


def main():
    names = [f"Mason{i}" for i in range(1, MANY + 1)]
    # (Before anything is asked of the port: what follows wipes its board.)
    if why := same_server.other(PORT, SERVER):
        sys.exit(f"refused: {why}")
    if not same_server.joins(ask, names[0], SERVER):
        sys.exit(f"refused: an agent called on port {PORT} did not come into the server in {SERVER}")
    for n in names[1:]:
        a = ask("spawn", name=n)
        if a.get("ok") is False and "already" not in str(a.get("error")):
            sys.exit(f"{n} does not come: {a.get('error')} (agents.max?)")
    time.sleep(3)
    for n in names:
        if not ask("state", name=n).get("alive", True):
            ask("respawn", name=n)
    here = ask("state", name=names[0])["pos"]
    module = build.read(MODULE)
    x, z = math.floor(here[0]) + 12, math.floor(here[2])
    site = build.Site(module, (x, Y, z), SOUTH)
    w, h, d = site.size
    floor = [(a, b) for a in range(x - 14, x + w + 7) for b in range(z - 7, z + d + 7)]
    chests = [(x - 11, Y, z + 2 * i) for i in range(4)]
    clean = [f"setblock {a} {c} {b} minecraft:air" for c in range(Y + h + 1, Y - 1, -1) for a, b in floor if c > Y - 1 and (x - 1 <= a <= x + w and z - 1 <= b <= z + d or (a, c, b) in chests)]
    dir = tempfile.mkdtemp(prefix="assemble-")
    going, log = [], open(pathlib.Path(dir) / "said.log", "w")

    def tool(*a, ok=True):
        r = subprocess.run([sys.executable, *map(str, a)], cwd=ROOT, text=True, capture_output=True, timeout=300)
        print("$", " ".join(map(str, a[:4])), "\n" + r.stdout.strip()[-2500:], r.stderr.strip()[-1500:], flush=True)
        if ok and r.returncode:
            raise RuntimeError(r.stderr.strip()[-500:])
        return r.stdout

    def scheduler(*a):
        return tool("-m", "scheduler", "--port", PORT, "--dir", dir, *a)

    def order(command):
        return tool("modules/build.py", command, MODULE, "--at", *site.corner, "--south", SOUTH, "--hands", MANY, "--untested", "--port", PORT, "--dir", dir)

    def mine():
        return [j for j in ask("jobs")["jobs"] if (j.get("data") or {}).get("site") == site.key]

    def wait(minutes):
        """Till the jobs of this site are over, or nothing goes on: what is left of them."""
        began, last, most, still = time.monotonic(), {}, 0, time.monotonic()
        while time.monotonic() - began < 60 * minutes:
            time.sleep(1)
            jobs = mine()
            most = max(most, sum(j["status"] == "taken" for j in jobs))
            for j in jobs:
                now = (j["status"], j.get("who"))
                if last.get(j["id"]) != now:
                    last[j["id"]], still = now, time.monotonic()
                    print(f"{time.monotonic() - began:6.1f} s  {j['id']:5} {j['status']:8} {str(j.get('who') or ''):8} {j['goal'][:60]}  {(j.get('note') or '')[:300] if j['status'] == 'blocked' else ''}", flush=True)
            left = [j for j in jobs if j["status"] in ("open", "taken", "blocked")]
            if not left or not any(j["status"] == "taken" for j in left) and any(j["status"] == "blocked" for j in left) and (all(j.get("routine") == "look_over" for j in left) or time.monotonic() - still > 60):
                break
            for p in going:
                if p.poll() is not None:
                    raise RuntimeError(f"ended by itself: {p.args[1:4]}")
        print(f"at most {most} at once, {time.monotonic() - began:.0f} s", flush=True)
        return [(j["id"], j["status"], j["goal"], j.get("note")) for j in left], most

    try:
        for j in ask("jobs")["jobs"]:
            if j["status"] in ("open", "taken", "blocked"):
                ask("job", id=j["id"], status="dropped")
        console("difficulty 0", "gamerule doMobSpawning false", "time set 1000", "weather clear", *[f"setblock {a} {Y - 1} {b} minecraft:stone" for a, b in floor], *clean,
                *[f"setblock {a} {b} {c} minecraft:chest" for a, b, c in chests], wait=3)
        console(*[f"tp {n} {x - 9} {Y} {z + i}" for i, n in enumerate(names)], *[f"clear {n}" for n in names], wait=4)
        # What the jobs ask for, and nothing over: a plan that reckons wrong is found out.
        need = build.materials(build.shared(build.sequence(site, build.Ground(Y)), MANY, 2), 2)
        for i, (kind, n) in enumerate(sorted(need.items())):
            id, _, meta = kind.partition("@")
            many = 1 if "metatool" in kind else 64
            for k in range(0, n, many):
                console(f"give {names[0]} {id} {min(many, n - k)} {meta or 0}" + (" " + STATS if "metatool" in kind else ""), wait=0)
            if i % 12 == 11:
                time.sleep(2)
                ask("stow", name=names[0], near=chests[0], radius=12, what=sorted(need), wait=60)
        time.sleep(2)
        a = ask("stow", name=names[0], near=chests[0], radius=12, what=sorted(need), wait=60)
        for c in chests:
            ask("tend", name=names[0], at=c, wait=60)
        holds = ask("store", name=names[0], near=chests[0], radius=12).get("holds", {})
        full = lambda k: sum(n for i, n in holds.items() if i == k or "@" not in k and i.split("@")[0] == k or i == k.replace("@0", ""))
        short = {k: (n, full(k)) for k, n in need.items() if full(k) < n}
        if not check("the chests hold what the plan asks for", not short, (short, a, holds)):
            return 1

        scheduler("base", *chests[1])
        for k in ("ore:logWood", "minecraft:cobblestone@0", "minecraft:gravel@0", "minecraft:coal@0", "any:food"):
            scheduler("level", k, 0)
        env = {**os.environ, "GTNH_TOKEN": TOKEN}
        going.append(subprocess.Popen([sys.executable, str(ROOT / "scripts" / "run.py"), "--port", str(PORT), "serve"], stdout=log, stderr=log, env=env))
        time.sleep(3)
        # (Only what an agent has seen is planned with: one goes to each corner of the lot.)
        for n, (a, b) in zip(names, ((x - 1, z - 1), (x + w, z - 1), (x - 1, z + d), (x + w, z + d))):
            ask("goto", name=n, to=[a + .5, Y, b + .5], wait=30)
        time.sleep(2)
        order("post")
        going.append(subprocess.Popen([sys.executable, "-u", "-m", "scheduler", "--port", str(PORT), "--dir", dir, "run"], cwd=ROOT, stdout=log, stderr=log))
        left, most = wait(MINUTES)
        if not check(f"{MODULE}, its south to the {SOUTH}, is built and found whole", not left, left):
            for i, status, *_ in left:
                j = next(j for j in mine() if j["id"] == i)
                if status == "blocked":
                    print("   ", i, json.dumps(j.get("args"))[:3000])
            return 1
        check("more than one agent was at it", most > 1 or MANY == 1, most)
        order("post")

        # Two blocks with nothing over them go, behind the agents' backs.
        # (None of a multiblock: without one of its walls the machine may turn itself off, and only a person's mallet turns it on.)
        top = [c for c in sorted(site.blocks, key=lambda c: (-c[1], c)) if (c[0], c[1] + 1, c[2]) not in site.blocks and site.blocks[c].role not in ("controller", "casing", "hatch")]
        gone = top[:2]
        console(*[f"setblock {a} {b} {c} minecraft:air" for a, b, c in gone])
        print("taken away:", *[(c, site.blocks[c].id) for c in gone])
        for c in gone:
            k = site.blocks[c].id
            console(f"give {names[0]} {k.split('@')[0]} 1 {(k + '@0').split('@')[1]}", wait=0)
        for a in site.acts:
            if a["at"] in gone and not a["tool"]:
                console(f"give {names[0]} {a['item'].split('@')[0]} {a['count']} {(a['item'] + '@0').split('@')[1]}", wait=0)
        time.sleep(2)
        ask("stow", name=names[0], near=chests[0], radius=12, what=sorted(need), wait=60)
        order("check")
        left, _ = wait(MINUTES / 2)
        check("the look finds what is gone", left and left[0][1] == "blocked", left)
        was = {j["id"] for j in mine()}
        order("post")
        left, _ = wait(MINUTES / 2)
        put = [s["at"] for j in mine() if j["id"] not in was and j.get("routine") == "assemble" for s in j["args"]["steps"] if "place" in s]
        check("the same order again puts back what was gone, and only that", not left and sorted(map(tuple, put)) == sorted(gone), (left, put, gone))
        return 1 if failed else 0
    finally:
        for p in going:
            p.terminate()
        log.close()
        print("--- what the runner and the scheduler said last\n" + open(log.name).read()[-2000:])
        print("each order of each run is in scripts/runs/%d.jsonl" % PORT)
        for n in names:
            ask("despawn", name=n)
        if not failed or os.environ.get("CLEAN"):
            console(*clean, *[f"setblock {a} {Y - 1} {b} minecraft:air" for a, b in floor])
        else:
            print(f"left standing to be looked at: {site.corner}")


if __name__ == "__main__":
    code = main()
    print("all well" if not code else "failed: " + "; ".join(failed))
    sys.exit(code)
