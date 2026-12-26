"""python -m scheduler --port P <command>. One `run` a world does the work; the other commands are for the planners.

  base X Y Z [--radius N]             where the chests are that all is brought to
  machine NAME [--at X Y Z] [--label L] [--count N]
                                      a machine that stands; NAME as the mod's `recipes` gives it
  gather ITEM --what BLOCK --seconds S    how a thing is had that no recipe makes
  pin KIND PART | unpin KIND          make KIND only by the recipe whose id has PART (`plan` shows the ids); it waits for the machine for that
  route FILE [--post [--only ID ...] [--team T]]
                                      use a route file's recipes; with --post put its milestones on the board as goals
  want KIND N [KIND N ...]            a goal: so many in the chests (--keep: held till `release`)
  task ROUTINE ARGS_JSON [--needs KIND N ...]    a job of your own, begun when what it needs is there
                                      (--not NAME ...: whom it is never given to; --in S: not before; --every S: again each time, so long after it was done;
                                      seconds of the game's time, 20 ticks each; --level N: only for one whose pickaxe has it; --idle: for hands that
                                      nothing else has work for, an ore place that was found and approved, say, with --upto KIND N only while the
                                      chests have fewer to spare)
  begin ID ROUTINE ARGS_JSON [--machine NAME X Y Z ...]
                                      build with what a goal holds: the goal becomes that job, and its things stay kept for it
  level KIND N                        what idle hands lay in, up to so many for every eight agents (0: none)
  extras N                            how many more of one machine the scheduler may ask for at once (0: none)
  stay X Z [X Z ...] [--view N]       from the first blast furnace on somebody is always there, so that it stays loaded: not told, that is
                                      the base. N is the server's view-distance (6). It takes more than four agents to each place
  searched                            what ground has been gone over for what
  search BLOCK off | on               no more scouts for BLOCK, as the blocked job's `what` names it, and those out are called home; the
                                      plan goes by other ways where there are any. on: they go again, where nobody has been yet
  plan [KIND N ...]                   the shopping list and what is still to do, the longest chain first (with KIND N: as if that were wanted)
  stuck [ID] [--claim NAME]           blocked jobs; with --claim one (or the one named) is yours, and nobody else is given it
  reserve NAME | free NAME            keep an agent for yourself, and give it back; after ten minutes at nothing above ground it is given back
                                      by itself, unless `reserve` is said again
  avoid [X0 Z0 X1 Z1 | --clear]       a stretch of ground nobody is sent to nor looks for anything in, an oil pool say: give it with
                                      some blocks to spare. Alone it tells those there are
  home NAME                           give this agent only jobs near the base, none below ground (`free NAME` ends that too). Who
                                      alone has the best pickaxe is kept so by itself, but for what only he can dig
  retry ID [--args JSON] | drop ID | release ID [--machine NAME X Y Z ...] | urgent ID U
  limits                              what all of it waits for, link by link, and which machines are the busiest
  run [--no-runner] [--once]
"""
import argparse, json, os, sys, time

from .book import FILL, GATHER, HAND, Book, tidy
from .dispatch import LATER, Scheduler, data, span
from .world import Down, Mod, Runner, World

TEAMS = ("director", "scouting", "production", "building", "engineering")


def pairs(words):
    if not words or len(words) % 2:
        raise SystemExit("KIND N, in pairs")
    return {tidy(k): int(n) for k, n in zip(words[::2], words[1::2])}


def arguments():
    ap = argparse.ArgumentParser(prog="scheduler", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, required=True, help="the mod's control port; there is no usual one, or the test server would be taken for the real one")
    ap.add_argument("--token", default=os.environ.get("GTNH_TOKEN") or os.environ.get("GTNH_AGENTS_TOKEN", ""), help="the control API token, if one is set (or GTNH_TOKEN, as for the script runner)")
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
            A("--after", nargs="*", default=[], help="jobs that must be over first"), A("--not", nargs="+", dest="but", default=[], metavar="NAME", help="agents it is never given to; of a goal, the job it becomes by `begin`"), A("--goal", help="in words"))
    cmd("base", A("at", type=int, nargs=3), A("--radius", type=int, default=16))
    cmd("machine", A("name"), A("--at", **place), A("--label"), A("--count", type=int))
    cmd("gather", A("item"), A("--what"), A("--seconds", type=float, default=10), A("--batch", type=int, default=32), A("--tool"))
    cmd("pin", A("kind"), A("part"))
    cmd("unpin", A("kind"))
    stands = A("--machine", nargs=4, action="append", default=[], metavar=("NAME", "X", "Y", "Z"), help="done, it has put this machine there")
    cmd("route", A("file"), A("--post", action="store_true"), A("--only", nargs="+"), A("--team", choices=TEAMS))
    cmd("want", A("things", nargs="+"), A("--keep", action="store_true"), *goal)
    cmd("task", A("routine"), A("args", type=json.loads), A("--needs", nargs="+", default=[]), stands,
        A("--in", type=float, dest="wait", default=0), A("--every", type=float), A("--idle", action="store_true"), A("--level", type=int),
        A("--upto", nargs=2, metavar=("KIND", "N")), *goal)
    cmd("plan", A("things", nargs="*"))
    cmd("level", A("kind"), A("n", type=int))
    cmd("begin", A("id"), A("routine"), A("args", type=json.loads), stands)
    cmd("extras", A("n", type=int))
    cmd("stay", A("at", type=int, nargs="*"), A("--view", type=int, default=6))
    cmd("limits")
    cmd("searched")
    cmd("search", A("block"), A("whether", choices=("on", "off")))
    whose = (A("--team", choices=TEAMS, help="yours: nobody else takes him or gives him back"), A("--force", action="store_true", help="though he is another team's"))
    cmd("reserve", A("name"), *whose)
    cmd("home", A("name"))
    cmd("avoid", A("box", type=int, nargs="*", metavar="X0 Z0 X1 Z1"), A("--clear", action="store_true"))
    cmd("free", A("name"), *whose)
    cmd("stuck", A("id", nargs="?"), A("--claim"), A("--team"))
    cmd("retry", A("id"), A("--args", type=json.loads))
    cmd("drop", A("id"))
    cmd("release", A("id"), stands)
    cmd("urgent", A("id"), A("urgency", type=float))
    cmd("run", A("--no-runner", action="store_true"), A("--once", action="store_true"), A("--runner-port", type=int))
    return ap.parse_args()


def milestones(sched, d, kind, team=None, only=None):
    """A route's milestones as goals, or `only` those named. Each names those it comes after, so the teams may post theirs
    in any order and at the same time. Those on the board or reached already are left as they are."""
    with sched.world.lock():
        return _milestones(sched, d, kind, team, only)


def _milestones(sched, d, kind, team, only):
    # (One that is there several `times` is so many jobs, each for another agent, `each` with its own of some arguments. And
    # one that is there for the sake of a machine, `unless` that stands already, is not there at all where it does.)
    stands = {name for name, there in sched.world.config()["machines"].items() if there}
    left = [m for m in d["milestones"] if m.get("unless") not in stands]
    ids = {m["id"]: ["%s %d" % (m["id"], i + 1) for i in range(m["times"])] if "times" in m else [m["id"]] for m in left}
    ids.update({m["id"]: [] for m in d["milestones"] if m not in left})
    every = [({**m, "id": id, "after": [i for a in m.get("after", []) for i in ids.get(a, [a])], "args": {**m.get("args", {}), **{k: v[n] for k, v in m.get("each", {}).items()}}}, m["id"])
             for m in left for n, id in enumerate(ids[m["id"]])]
    # (What stands already is no mistake to ask for: there is only nothing to do.)
    if wrong := set(only or ()) - {id for m, base in every for id in (m["id"], base)} - set(ids):
        raise SystemExit("no such milestone: " + ", ".join(sorted(wrong)))
    d = {**d, "milestones": [m for m, base in every if not only or m["id"] in only or base in only]}
    over = {data(j).get("milestone") for j in sched.jobs() if j["status"] == "done"} | set(sched.world.config()["reached"])
    there = {data(j).get("milestone") for j in sched.jobs() if j["status"] != "dropped"} | over
    machine, new = {m["item"]: name for name, m in d.get("machines", {}).items()}, []
    for m in d["milestones"]:
        if m["id"] in over:
            continue
        gives = dict(m.get("gives", {}))
        for item, n in m.get("keep", {}).items():
            if item in machine:
                gives[machine[item]] = gives.get(machine[item], 0) + n
        after = m.get("after", [])
        def goal(name, usual, **more):
            new.append(sched.post(goal=name[:200], team=team or m.get("team") or usual, data=more))

        name, first = m.get("name", m["id"]), m.get("first")
        if first and m["id"] + " first" not in there:
            # (What opens the way to it: a portal, before the sulfur of the Nether.)
            goal(first["name"], "building", milestone=m["id"] + " first", needs={kind(k): n for k, n in first["needs"].items()}, after=after, gives=first["gives"], urgency=first.get("urgency", 0),
                 # (Where a machine stands has to be told on `release`; a dimension is simply open.)
                 machine_new=[{"name": g} for g in first["gives"] if g not in d.get("machines", {})], then=60 * first.get("minutes", m.get("overhead", 0)), keep=True)
        if first:
            after = [m["id"] + " first"]
        if m["id"] in there:
            continue        # (It was only the way to it that had been dropped.)
        # (`instead`: what will do as well, and is taken where the first is not to be had.)
        once, needs, new_ones = {}, {"|".join(kind(x) for x in (k, m.get("instead", {}).get(k)) if x): n for k, n in m.get("needs", {}).items()}, []
        # (What it sets up on the way, unless that stands already: `machine NAME --at` says so.)
        for table, takes in m.get("once", {}).items():
            if not sched.world.config()["machines"].get(table):
                new_ones.append({"name": table})
                once[table] = {kind(k): n for k, n in takes.items()}
                for k, n in takes.items():
                    needs[kind(k)] = needs.get(kind(k), 0) + n
        if m.get("routine"):
            # (No building: one agent does all of it with a routine, begun when its things are there.)
            new.append(sched.post(goal=name[:200], team=team or m.get("team") or "production", routine=m["routine"], args={**m.get("args", {}), "store": sched.world.config()["base"]},
                                  data={"milestone": m["id"], "needs": needs, "after": after, "gives": gives, "then": 60 * m.get("overhead", 0), "urgency": m.get("urgency", 0), **({"machine_new": new_ones, "once": once} if new_ones else {}), **{k: m[k] for k in ("without", "may_fail") if m.get(k)}}))
        elif m.get("stock"):
            goal(name, "production", milestone=m["id"], needs=needs, after=after, lay=True, urgency=m.get("urgency", 0))
        else:
            # What is built with is held till those who build say `release`; what is laid by is there for all.
            goal(name, "building" if m.get("keep") else "production", milestone=m["id"], needs=needs, after=after, keep=True, gives=gives, then=60 * m.get("overhead", 0), urgency=m.get("urgency", 0))
    return new


def known(sched, names):
    there = [b["name"] for b in sched.need("agents")["agents"]]
    if wrong := [n for n in names if n not in there]:
        raise SystemExit("no agent %s; there are: %s" % (", ".join(wrong), ", ".join(there)))
    return list(names)


def unread(sched):
    if sched.aside and sched.book.late:
        print("(The scheduler has not read all of the recipe book yet: some ways are left out.)")


def show(sched, plan):
    print("to gather: %s" % (sched.some(plan.gathered()) or "nothing"))
    for i, t in enumerate(plan.order(), 1):
        print("%3d. %-60s %-10s %s" % (i, sched.does(t.recipe, t.runs), span(t.seconds), t.recipe.id))
    for want, kinds in plan.missing.items():
        for kind, reason in kinds.items():
            print("missing for %s: %s: %s" % (want, kind, reason))
    for want, seconds in plan.eta.items():
        print("%s: about %s" % (want, span(seconds)))


def limits(sched, s, plan):
    goal = {j["id"]: j["goal"] for j in s.jobs}
    at = 0
    for w, sid, seconds in plan.limits:
        t = plan.steps.get(sid)
        at += seconds
        print("%-9s %-9s %s" % (span(at), "+" + span(seconds), "%s, for %s" % (sched.does(t.recipe, t.part[w]), goal.get(w, w)) if t else "Build: " + goal.get(w, w)))
    for m, load in sorted(plan.machines.items(), key=lambda x: -x[1] / s.planner.many(x[0])):
        print("%-24s %d stand, %d to come; work for %s" % (m, s.machines.get(m, 0), s.planner.coming.get(m, 0), span(load / s.planner.many(m))))


def pinned(sched, kind, part):
    """What to say of a pin; one that no recipe answers to is refused, since nothing would be made till it is taken off."""
    machines = sched.rules()["machines"]
    ways = sched.book.ways(kind, tuple({*machines, part.split(":")[0].strip()}))
    fits = [r for r in ways if part in r.id and not r.sorts]
    if not fits:
        raise SystemExit("not pinned: no recipe for %s has '%s' in its id. There are:\n%s" % (kind, part, "\n".join(sorted({"  " + r.id for r in ways})) or "  none"))
    lack = {r.at for r in fits} - {HAND, FILL, GATHER, *machines}
    if len(lack) < len({r.at for r in fits}):
        return "pinned"
    return "pinned; no %s is among the scheduler's machines, and till one is, %s is not made at all" % (" or ".join(sorted(lack)), kind)


BESIDE = 300    # seconds since a scheduler began a round here, till it counts as one that does not run


def main():
    a = arguments()
    world = World(a.dir or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "brain", "worlds", "%s-%d" % (a.host, a.port)))
    sched = Scheduler(Mod(a.port, a.host, a.token), world)
    find = lambda id: next((j for j in sched.jobs() if j["id"] == id), None) or sys.exit("no job " + id)
    c = a.command
    # (A `plan` beside the scheduler asked for thousands of recipes, and the server came down to 3 ticks a second.)
    silent = world.silent()
    sched.aside = c in ("plan", "limits") and silent is not None and silent < BESIDE
    new = [{"name": m[0], "at": [int(v) for v in m[1:]]} for m in getattr(a, "machine", ())]
    if c == "base":
        world.change(lambda f: f.update(base=a.at, radius=a.radius))
    elif c == "stay":
        if len(a.at) % 2 or a.view < 2:
            sys.exit("X Z, in pairs, and a view-distance of 2 at least")
        world.change(lambda f: f.update(stay=[a.at[i:i + 2] for i in range(0, len(a.at), 2)], reach=a.view - 1))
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
        try:
            print(pinned(sched, tidy(a.kind), a.part))
        except Down as e:
            print("not checked against the recipes, as the server does not answer: %s" % e, file=sys.stderr)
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
                for j in milestones(sched, d, Book().load_route(d), a.team, a.only):
                    print(j["id"], j["goal"])
    elif c == "want":
        needs = pairs(a.things)
        j = sched.post(goal=a.goal or ", ".join("%d %s" % (n, k) for k, n in needs.items())[:200], team=a.team,
                       data={"needs": needs, "urgency": a.urgency, "after": a.after, **({"keep": True} if a.keep else {}), **({"not": known(sched, a.but)} if a.but else {})})
        print(j["id"])
    elif c == "task":
        d = {"needs": pairs(a.needs) if a.needs else {}, "urgency": a.urgency, "after": a.after}
        if a.but:
            d["not"] = known(sched, a.but)
        if a.idle:
            d.update(idle=True, urgency=2 * LATER + a.urgency)
        if a.level:
            d["level"] = a.level
        if a.upto:
            if not a.idle:
                raise SystemExit("--upto is for a job with --idle")
            d["upto"] = pairs(a.upto)
        if a.wait:
            d["ready"] = round(sched.ticks()[0] + 20 * a.wait)
        if a.every:
            d["every"] = a.every
        if new:
            d["machine_new"] = new
        print(sched.post(goal=a.goal or a.routine, team=a.team, routine=a.routine, args=a.args, data=d)["id"])
    elif c == "plan":
        s = sched.look() or sys.exit("no agent is in the world")
        if a.things:
            # (Alone: the other goals and the stock kept in are left out of it.)
            s.config["levels"], s.jobs = {}, [j for j in s.jobs if j["status"] != "open" and j.get("routine") or "step" in data(j)]
            s.jobs.append({"id": "this", "status": "open", "updated": 0, "data": {"needs": pairs(a.things)}})
        show(sched, sched.think(s))
        unread(sched)
        sched.book.save(0)
    elif c == "limits":
        s = sched.look() or sys.exit("no agent is in the world")
        plan = sched.think(s)
        limits(sched, s, plan)
        unread(sched)
    elif c == "extras":
        world.change(lambda f: f.update(extras=a.n))
    elif c == "level":
        world.change(lambda f: f.setdefault("levels", dict(world.NEW["levels"])).update({tidy(a.kind): a.n}))
    elif c == "searched":
        print(json.dumps(world.searched(), indent=1))
    elif c == "search":
        block = tidy(a.block)
        world.change(lambda f: f.update(unsought=[k for k in f.get("unsought", []) if k != block] + [block] * (a.whether == "off")))
        # (So that a slip of the pen is seen.)
        print("not looked for: " + (", ".join(world.config()["unsought"]) or "nothing"))
    elif c == "avoid":
        if len(a.box) not in (0, 4):
            sys.exit("avoid X0 Z0 X1 Z1")
        if a.box or a.clear:
            (x0, z0, x1, z1) = a.box or (0, 0, 0, 0)
            new = [[min(x0, x1), min(z0, z1), max(x0, x1), max(z0, z1)]] if a.box else []
            world.change(lambda f: f.update(avoid=[b for b in f.get("avoid", []) if not a.clear and b not in new] + new))
        print("kept away from: %s" % (world.config()["avoid"] or "nowhere"))
    elif c in ("reserve", "home", "free"):
        if c != "free":
            known(sched, [a.name])
        # (What it is at now it brings to an end first.)
        put = lambda f, key, on: [n for n in f.get(key, []) if n != a.name] + [a.name] * on
        team, force = getattr(a, "team", None), getattr(a, "force", False)
        def change(f):
            whose = f.get("for", {}).get(a.name) if a.name in f.get("reserved", []) else None
            if whose and team != whose and not force:
                raise SystemExit("NOT DONE: %s is reserved for %s since %s. Take another, or ask them; `--team %s` if that is you" % (a.name, whose, time.strftime("%H:%M", time.localtime(f.get("since", {}).get(a.name, 0))), whose))
            f.update(reserved=put(f, "reserved", c == "reserve"), home=put(f, "home", c == "home"),
                     since={n: t for n, t in {**f.get("since", {}), a.name: sched.clock()}.items() if n in f.get("reserved", []) or n == a.name})
            f["for"] = {**{n: t for n, t in f.get("for", {}).items() if n in f["reserved"] and n != a.name}, **({a.name: team} if team and c == "reserve" else {})}
            # (Who did it: agents were off the list today, and nobody could tell since when.)
            with open(os.path.join(world.dir, "reserved.log"), "a", encoding="utf-8") as log:
                log.write("%s %s %s %s%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), c, a.name, team or "(no team said)", ", by force, was %s's" % whose if whose and team != whose else ""))
        world.change(change)
        print("%s: %s. Reserved now: %s" % (a.name, {"reserve": "reserved", "home": "kept by the base", "free": "free"}[c], ", ".join(world.config()["reserved"]) or "nobody"))
    elif c == "stuck":
        with world.lock():
            for j in sched.jobs():
                d = data(j)
                if j["status"] != "blocked" or d.get("claim") not in (None, a.claim) or a.team and j.get("team") != a.team or a.id not in (None, j["id"]):
                    continue
                if a.claim and not d.get("claim"):
                    j = sched.post(id=j["id"], data={**d, "claim": a.claim}, expect="blocked") or j
                print(json.dumps(j))
                if a.claim:
                    break
    elif c == "begin":
        with world.lock():
            j = find(a.id)
            if j["status"] != "taken" or j.get("routine") or not data(j).get("keep"):
                sys.exit("%s is no goal whose things are kept" % a.id)
            d = {k: v for k, v in data(j).items() if k != "keep"}
            sched.post(id=a.id, expect="taken", status="open", routine=a.routine, args=a.args, note="to be built", data={**d, **({"machine_new": new} if new else {})})
    elif c in ("retry", "drop", "release", "urgent"):
        with world.lock():
            j = find(a.id)
            d = {k: v for k, v in data(j).items() if k not in ("claim", "tries", "scouts")}
            if c == "retry":
                if j["status"] != "blocked":
                    sys.exit("%s is %s, not blocked" % (a.id, j["status"]))
                d.pop("hole", None)     # (He may leave another.)
                # (Tried anew from nothing; a step of the scheduler's own is made afresh in the next round.)
                sched.post(id=a.id, status="open", data=d, note="tried again at a planner's word", **({"args": a.args} if a.args else {}))
            elif c == "urgent":
                sched.post(id=a.id, data={**data(j), "urgency": a.urgency})
            else:
                if new:
                    d["machine_new"] = new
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
