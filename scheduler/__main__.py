"""python -m scheduler <command>. One `run` a world does the work; the other commands are for the planners.

  base X Y Z [--radius N]             where the chests are that all is brought to
  machine NAME [--at X Y Z] [--label L] [--count N]
                                      a machine that stands; NAME as the mod's `recipes` gives it
  gather ITEM --what BLOCK --seconds S    how a thing is had that no recipe makes
  pin KIND PART | unpin KIND          make KIND only by the recipe whose id has PART (`plan` shows the ids)
  route FILE [--post]                 use a route file's recipes; with --post put its milestones on the board as goals
  want KIND N [KIND N ...]            a goal: so many in the chests (--keep: held till `release`)
  task ROUTINE ARGS_JSON [--needs KIND N ...]    a job of your own, begun when what it needs is there
                                      (--in S: not before; --every S: again each time, so long after it was done;
                                      seconds of the game's time, 20 ticks each)
  level KIND N                        what idle hands lay in, up to so many (0: none)
  searched                            what ground has been gone over for what
  plan [KIND N ...]                   the shopping list and what is still to do, the longest chain first (with KIND N: as if that were wanted)
  stuck [--claim NAME]                blocked jobs; with --claim one is yours, and nobody else is given it
  retry ID [--args JSON] | drop ID | release ID | urgent ID U
  run [--no-runner] [--once]
"""
import argparse, json, os, sys

from .book import Book, tidy
from .dispatch import Scheduler, data, span
from .world import Down, Mod, Runner, World

TEAMS = ("director", "scouting", "production", "building", "engineering")


def pairs(words):
    if not words or len(words) % 2:
        raise SystemExit("KIND N, in pairs")
    return {tidy(k): int(n) for k, n in zip(words[::2], words[1::2])}


def arguments():
    ap = argparse.ArgumentParser(prog="scheduler", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=25620, help="the mod's control port")
    ap.add_argument("--token", default=os.environ.get("GTNH_AGENTS_TOKEN", ""))
    ap.add_argument("--dir", help="the world's directory (brain/worlds/<host>-<port>)")
    sub = ap.add_subparsers(dest="command", required=True)

    def cmd(name, *args):
        p = sub.add_parser(name)
        for a in args:
            p.add_argument(*a[0], **a[1])
        return p

    A = lambda *names, **kw: (names, kw)
    place = dict(type=int, nargs=3, metavar=("X", "Y", "Z"))
    goal = (A("--team", choices=TEAMS, default="director"), A("--urgency", type=float, default=0, help="a higher one goes first"),
            A("--after", nargs="*", default=[], help="jobs that must be over first"), A("--goal", help="in words"))
    cmd("base", A("at", type=int, nargs=3), A("--radius", type=int, default=16))
    cmd("machine", A("name"), A("--at", **place), A("--label"), A("--count", type=int))
    cmd("gather", A("item"), A("--what"), A("--seconds", type=float, default=10), A("--batch", type=int, default=32), A("--tool"))
    cmd("pin", A("kind"), A("part"))
    cmd("unpin", A("kind"))
    cmd("route", A("file"), A("--post", action="store_true"))
    cmd("want", A("things", nargs="+"), A("--keep", action="store_true"), *goal)
    cmd("task", A("routine"), A("args", type=json.loads), A("--needs", nargs="+", default=[]), A("--machine", nargs=4, metavar=("NAME", "X", "Y", "Z"), help="done, it has put this machine there"),
        A("--in", type=float, dest="wait", default=0), A("--every", type=float), *goal)
    cmd("plan", A("things", nargs="*"))
    cmd("level", A("kind"), A("n", type=int))
    cmd("searched")
    cmd("stuck", A("--claim"), A("--team"))
    cmd("retry", A("id"), A("--args", type=json.loads))
    cmd("drop", A("id"))
    cmd("release", A("id"))
    cmd("urgent", A("id"), A("urgency", type=float))
    cmd("run", A("--no-runner", action="store_true"), A("--once", action="store_true"), A("--runner-port", type=int))
    return ap.parse_args()


def milestones(sched, d, kind):
    """A route's milestones as goals, each after those it names. Those already on the board are left as they are."""
    ids, new = {data(j).get("milestone"): j["id"] for j in sched.jobs() if data(j).get("milestone")}, []
    left = [m for m in d.get("milestones", ()) if m["id"] not in ids]
    while left:
        ready = [m for m in left if all(a in ids for a in m.get("after", ()))]
        if not ready:
            raise SystemExit("milestones that wait for each other, or for one that is not there: " + ", ".join(m["id"] for m in left))
        for m in ready:
            job = m.get("job") or {}
            q = {k: job[k] for k in ("routine", "args") if k in job}
            j = sched.post(goal=m.get("name", m["id"])[:200], team="building" if q else "director", **q,
                           data={"milestone": m["id"], "needs": {kind(k): n for k, n in m.get("needs", {}).items()}, "after": [ids[a] for a in m.get("after", ())],
                                 # What is built with is held till those who build say `release`; what is laid by is there for all.
                                 "then": 60 * m.get("overhead", 0), **({"lay": True} if m.get("stock") else {} if q else {"keep": True})})
            ids[m["id"]] = j["id"]
            new.append(j)
        left = [m for m in left if m["id"] not in ids]
    return new


def show(sched, plan):
    print("to gather: %s" % (sched.some(plan.gathered()) or "nothing"))
    for i, t in enumerate(plan.order(), 1):
        print("%3d. %-60s %-10s %s" % (i, sched.does(t.recipe, t.runs), span(t.seconds), t.recipe.id))
    for want, kinds in plan.missing.items():
        for kind, reason in kinds.items():
            print("missing for %s: %s: %s" % (want, kind, reason))
    for want, seconds in plan.eta.items():
        print("%s: about %s" % (want, span(seconds)))


def main():
    a = arguments()
    world = World(a.dir or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "brain", "worlds", "%s-%d" % (a.host, a.port)))
    sched = Scheduler(Mod(a.host, a.port, a.token), world)
    find = lambda id: next((j for j in sched.jobs() if j["id"] == id), None) or sys.exit("no job " + id)
    c = a.command
    if c == "base":
        world.change(lambda f: f.update(base=a.at, radius=a.radius))
    elif c == "machine":
        def add(f):
            m = f.setdefault("machines", {}).setdefault(a.name, {})
            if a.at and a.at not in m.setdefault("at", []):
                m["at"].append(a.at)
            m.update({k: v for k, v in (("label", a.label), ("count", a.count)) if v is not None})
        world.change(add)
    elif c == "gather":
        s = {"item": tidy(a.item), "what": tidy(a.what or a.item), "seconds": a.seconds, "batch": a.batch, **({"tools": [a.tool]} if a.tool else {})}
        world.change(lambda f: f.update(gather=[g for g in f.get("gather", []) if g["item"] != s["item"]] + [s]))
    elif c == "pin":
        world.change(lambda f: f.setdefault("pins", {}).update({tidy(a.kind): a.part}))
    elif c == "unpin":
        world.change(lambda f: f.get("pins", {}).pop(tidy(a.kind), None))
    elif c == "route":
        path = os.path.abspath(a.file)
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        world.change(lambda f: f.update(routes=[r for r in f.get("routes", []) if r != path] + [path]))
        if a.post:
            with world.lock():
                for j in milestones(sched, d, Book().load_route(d)):
                    print(j["id"], j["goal"])
    elif c == "want":
        needs = pairs(a.things)
        j = sched.post(goal=a.goal or ", ".join("%d %s" % (n, k) for k, n in needs.items())[:200], team=a.team,
                       data={"needs": needs, "urgency": a.urgency, "after": a.after, **({"keep": True} if a.keep else {})})
        print(j["id"])
    elif c == "task":
        d = {"needs": pairs(a.needs) if a.needs else {}, "urgency": a.urgency, "after": a.after}
        if a.wait:
            d["ready"] = round(sched.ticks()[0] + 20 * a.wait)
        if a.every:
            d["every"] = a.every
        if a.machine:
            d["machine_new"] = {"name": a.machine[0], "at": [int(v) for v in a.machine[1:]]}
        print(sched.post(goal=a.goal or a.routine, team=a.team, routine=a.routine, args=a.args, data=d)["id"])
    elif c == "plan":
        s = sched.look() or sys.exit("no agent is in the world")
        if a.things:
            # (Alone: the other goals and the stock kept in are left out of it.)
            s.config["levels"], s.jobs = {}, [j for j in s.jobs if j["status"] != "open" and j.get("routine") or "step" in data(j)]
            s.jobs.append({"id": "this", "status": "open", "updated": 0, "data": {"needs": pairs(a.things)}})
        show(sched, sched.think(s))
        sched.book.save()
    elif c == "level":
        world.change(lambda f: f.setdefault("levels", dict(world.NEW["levels"])).update({tidy(a.kind): a.n}))
    elif c == "searched":
        print(json.dumps(world.searched(), indent=1))
    elif c == "stuck":
        with world.lock():
            for j in sched.jobs():
                d = data(j)
                if j["status"] != "blocked" or d.get("claim") not in (None, a.claim) or a.team and j.get("team") != a.team:
                    continue
                if a.claim and not d.get("claim"):
                    j = sched.post(id=j["id"], data={**d, "claim": a.claim}, expect="blocked") or j
                print(json.dumps(j))
                if a.claim:
                    break
    elif c in ("retry", "drop", "release", "urgent"):
        with world.lock():
            j = find(a.id)
            d = {k: v for k, v in data(j).items() if k not in ("claim", "tries", "scout")}
            if c == "retry":
                if j["status"] != "blocked":
                    sys.exit("%s is %s, not blocked" % (a.id, j["status"]))
                # (Tried anew from nothing; a step of the scheduler's own is made afresh in the next round.)
                sched.post(id=a.id, status="open", data=d, note="tried again at a planner's word", **({"args": a.args} if a.args else {}))
            elif c == "urgent":
                sched.post(id=a.id, data={**data(j), "urgency": a.urgency})
            else:
                sched.post(id=a.id, status="dropped" if c == "drop" else "done", data=d, note="dropped by a planner" if c == "drop" else "released")
    elif c == "run":
        if not a.no_runner:
            sched.runner = Runner(a.runner_port or a.port + 2000, a.host, a.token)
        if a.once:
            sched.tick()
        else:
            sched.run()


if __name__ == "__main__":
    try:
        main()
    except Down as e:
        sys.exit("error: %s" % e)
    except KeyboardInterrupt:
        pass
