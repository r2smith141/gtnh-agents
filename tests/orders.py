#!/usr/bin/env python3
"""The jobs of a module done in every order that chance brings, by reckoning alone: whatever the other bodies have put down
by then, each stand can be come to, what is clicked is in sight from it, and whoever is at one has a way home. Blocks only: how bodies stand in each other's way
is for tests/assemble.py. Needs no server.

    tests/orders.py [-s SECONDS] [module ...]     (all unless given, each four ways round, for 6 and for 16 bodies;
                                                   SECONDS for each of those, 1 unless given)
"""
import multiprocessing
import os
import pathlib
import random
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "modules")]
import build  # noqa: E402
import modules as lib  # noqa: E402

AT = (100, 64, 200)


def foot(stand, high):
    return stand[0], stand[1] - high, stand[2]


def once(site, ground, jobs, hands, chance):
    """One building, a step of somebody's at a time: what went wrong, in words."""
    blocks, left, over, going, bad = {}, list(jobs), set(), [], set()
    room = build.Room(site, ground, blocks)
    while left or going:
        ready = [j for j in left if all(id(a) in over for a in j.after)]
        while ready and len(going) < hands and chance.random() < .8:
            job = ready.pop(chance.randrange(len(ready)))
            left.remove(job)
            going.append({"job": job, "did": 0, "at": None})
        if not going:
            continue
        g = chance.choice(going)
        job, n = g["job"], g["did"]
        if n == len(job.steps):
            over.add(id(job))
            going.remove(g)
            continue
        s = job.steps[n]
        g["did"] += 1
        if "put" in s.do:           # (the mod finds where from)
            continue
        ways = [foot(c, h) for _, c, h in s.do["from"]] if "place" in s.do else [foot(s.do["stand"], s.do.get("high", 0))]
        for w in ways:
            if w not in room.stands():
                bad.add(f"part {jobs.index(job) + 1}, step {n + 1}: no way to {w}")
        g["at"] = chance.choice(ways)
        if "place" in s.do:
            blocks = {**blocks, s.at: site.blocks[s.at]}
            room = build.Room(site, ground, blocks)
            bad |= {f"part {jobs.index(o['job']) + 1}, step {o['did']}: walled in at {o['at']} by part {jobs.index(job) + 1}" for o in going if o["at"] and o["at"] not in room.stands()}
    return bad


def crowded(site, ground, jobs):
    """Each click with all standing that can stand by then: whether the body is told what the block shows. Chance alone seldom
    comes upon the one order in which a view is shut."""
    bad, waits = [], {}
    for j in jobs:                  # (each comes after those it waits for)
        waits[id(j)] = {id(a) for a in j.after}.union(*(waits[id(a)] for a in j.after))
    for i, j in enumerate(jobs):
        later = {id(o) for o in jobs if id(j) in waits[id(o)]}
        there = {s.at for o in jobs if id(o) not in later and o is not j for s in o.steps if "place" in s.do}
        for n, s in enumerate(j.steps):
            if "place" in s.do:
                there.add(s.at)
            elif s.do.get("want"):
                room = build.Room(site, ground, {c: site.blocks[c] for c in there})
                if not all(build.in_view(eye, s.at, room.solid) for eye in room.eyes(s.do["stand"])):
                    bad.append(f"part {i + 1}, step {n + 1}: {s.at} may be out of sight from {tuple(s.do['stand'])}")
    return bad


def tried(what):
    name, south, hands, seconds = what
    try:
        site, ground = build.Site(build.read(name), AT, south), build.Ground(AT[1])
        jobs = build.shared(build.sequence(site, ground), hands)
    except build.Cannot as e:
        return what, 0, [str(e)]
    end, runs, bad = time.time() + seconds, 0, set(crowded(site, ground, jobs))
    while not runs or time.time() < end:
        runs += 1
        bad |= once(site, ground, jobs, hands, random.Random(runs))
    return what, runs, sorted(bad)


def main(given):
    seconds = 1
    if given[:1] == ["-s"]:
        seconds, given = float(given[1]), given[2:]
    names = given or [m.name for m in lib.everything()]
    todo, total, failed = [(n, s, h, seconds) for n in names for s in build.ROUND for h in (6, 16)], 0, 0
    with multiprocessing.Pool(os.cpu_count()) as pool:
        for (name, south, hands, _), runs, bad in pool.imap_unordered(tried, todo):
            total += runs
            failed += bool(bad)
            if bad:
                print(f"FAIL  {name}, its south to the {south}, {hands} bodies: {len(bad)} faults in {runs} orders, such as {'; '.join(bad[:3])}", flush=True)
    print(f"{len(todo)} plans, {total} orders: " + (f"{failed} plans failed" if failed else "all well"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
