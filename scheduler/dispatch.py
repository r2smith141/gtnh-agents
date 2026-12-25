"""The scheduler: looks at the stock and the board, plans, posts the steps that can be begun and gives them to free bodies.

Nothing is remembered here that matters. What is wanted, what is being done and how often it was tried stand on the
board, so a scheduler may be stopped, started again, or run twice. Each round plans afresh from what is so now.
"""
import json, math, time
from collections import Counter

from .book import CASTING, FILL, FURNACE, GATHER, HAND, Book, narrow_first, tidy, whole
from .plan import Planner, Want, more_machines
from .world import Down

GOING = ("open", "taken", "blocked")
# Failures worth another go as they are (scripts/INTERFACE.md); the others go to the team at once.
AGAIN = {"missing", "unreachable", "tool", "full", "died", "hungry", "time", "busy"}
TRIES = 3
FORGET = 1800           # seconds after which old failures of a step count no more
STOCK = "stock"         # who wants what idle hands lay in
HEADINGS = ("north", "east", "south", "west", "northeast", "southeast", "southwest", "northwest")
LATER = -1000           # the urgency of what waits for other jobs: done only by hands with nothing better to do


def data(job):
    return job.get("data") or {}


def why(job):
    """(kind, words) of a blocked job's note, which the runner writes as "kind: why"."""
    kind, _, words = (job.get("note") or "").partition(": ")
    return (kind, words) if words and " " not in kind else ("other", job.get("note") or "")


class Pool(Counter):
    """Things that are there now, by item, asked for by kind."""

    def __init__(self, kinds, *a):
        super().__init__(*a)
        self.kinds = kinds

    def have(self, kind):
        return sum(n for item, n in self.items() if n > 0 and self.kinds.match(kind, item))

    def take(self, kind, n):
        for item in sorted((i for i, c in self.items() if c > 0 and self.kinds.match(kind, i)), key=lambda i: -self[i]):
            got = min(n, self[item])
            self[item] -= got
            n -= got
            if n <= 0:
                return True
        return n <= 0

    def fits(self, takes):
        """Whether all of it is there at once: a log is not both the thing smelted and the fuel."""
        left = Pool(self.kinds, self)
        return all([left.take(k, takes[k]) for k in narrow_first(takes)])


class Seen:
    """What one look at the server told."""


class Scheduler:
    def __init__(self, mod, world, runner=None, ahead=8, clock=time.time, log=print):
        """`runner` None: bodies are only written on the board (`who`), for whoever carries the jobs out."""
        self.mod, self.world, self.runner, self.ahead, self.clock, self.log = mod, world, runner, ahead, clock, log
        self.pace, self.held = 20, False
        self.book, self.told, self.fetched, self.noted = None, None, set(), {}

    # ------------------------------------------------------------------------------------------ the board

    def jobs(self):
        return self.need("jobs")["jobs"]

    def need(self, order, **q):
        a = self.mod(order, **q)
        if not a.get("ok"):
            raise Down("%s: %s" % (order, a.get("error")))
        return a

    def post(self, **q):
        """Put a job on the board or change one; None if it is no longer as `expect` says."""
        a = self.mod("job", **q)
        if not a.get("ok"):
            if a.get("kind") == "expect":
                return None
            raise Down("job: %s" % a.get("error"))
        if q.get("data") and not a["job"].get("data"):
            # (Or it would not know its own jobs again, and post them anew every round.)
            self.mod("job", id=a["job"]["id"], status="dropped", note="the mod keeps no data with a job")
            raise Down("the mod is older than the scripts' interface: its board keeps no data with a job")
        return a["job"]

    def ticks(self):
        """(The game's tick, how many run in a second now.) What a furnace takes is counted in these: time may be warped."""
        a = self.mod("time")
        if a.get("ok"):
            self.held = a.get("now") == "held"
            return a["tick"], a.get("ticksPerSecond") or 20
        if a.get("code") != 404:
            raise Down("time: %s" % a.get("error"))
        # (A mod from before `time`: its ticks run by the clock.)
        return self.clock() * 20, 20

    # ------------------------------------------------------------------------------------------ one round

    def tick(self):
        """Look, plan and hand out once. Answers with the plan."""
        self.ticks()
        if self.held:
            # (A planner has stopped time to think. A job posted now would let it go on.)
            return None
        with self.world.lock():
            self.settle(self.jobs())
        seen = self.look()
        if seen is None:
            return None
        plan = self.think(seen)
        with self.world.lock():
            if self.mark(self.jobs()) != seen.mark:
                # (Somebody was quicker: once more, with the door shut.)
                seen = self.look()
                if seen is None:
                    return None
                plan = self.think(seen)
            self.act(seen, plan)
        self.book.save()
        return plan

    @staticmethod
    def mark(jobs):
        return frozenset((j["id"], j["status"]) for j in jobs if j["status"] in GOING)

    def rules(self):
        """scheduler.json as it is now, and the book that goes with it."""
        c = self.world.config()
        told = json.dumps([c["gather"], c["routes"], c.get("fuels")])
        if told != self.told:
            book = Book(self.mod, "%s/recipes.json" % self.world.dir, **({"fuels": c["fuels"]} if c.get("fuels") else {}))
            for g in c["gather"]:
                book.add_source(g)
            for path in c["routes"]:
                with open(path, encoding="utf-8") as f:
                    book.load_route(json.load(f))
            self.book, self.told = book, told
        return c

    def look(self):
        s = Seen()
        s.config = self.rules()
        if not s.config["base"]:
            raise Down("nobody has said where the base is: scheduler base X Y Z")
        s.jobs = self.jobs()
        s.mark = self.mark(s.jobs)
        bodies = [a for a in self.need("agents")["agents"] if a.get("alive", True)]
        s.now = self.clock()
        s.tick, self.pace = self.ticks()
        if not bodies:
            return None
        store = self.need("store", name=bodies[0]["name"], near=s.config["base"], radius=s.config["radius"])
        s.chest = Pool(self.book.kinds)
        for item, n in store["holds"].items():
            s.chest[whole(item)] += n
        s.carried, s.tools = {}, {}
        for a in bodies:
            s.carried[a["name"]], s.tools[a["name"]] = Pool(self.book.kinds), Pool(self.book.kinds)
            for st in a.get("inventory") or ():
                if st.get("slot", 0) < 100:
                    (s.tools if st.get("tool") else s.carried)[a["name"]][whole("%s@%s" % (st["id"], st["meta"]))] += st["count"]
        busy = {j.get("who") for j in s.jobs if j["status"] == "taken"} | set(s.config["reserved"])
        s.free = [a["name"] for a in bodies if a["name"] not in busy and not a.get("task")]
        if self.runner and s.free:
            free = self.runner.free()
            if free is not None:
                s.free = [n for n in s.free if n in free]
        s.bodies = [a["name"] for a in bodies if a["name"] not in s.config["reserved"]]
        s.machines, s.places = self.machines(s, bodies[0]["name"])
        self.running(s)
        return s

    def machines(self, s, body):
        """{machine: how many stand}, {machine: their places}: as told, and the furnaces and labelled ones `base` shows."""
        count, places, listed = {}, {}, s.config["machines"]
        for name, m in listed.items():
            places[name] = list(m.get("at") or [])
            count[name] = m.get("count") or len(places[name])
        labels = {m["label"]: name for name, m in listed.items() if m.get("label")}
        if FURNACE not in count or labels:
            for site in self.need("base", name=body, near=s.config["base"], radius=max(8, s.config["radius"])).get("built", ()):
                if FURNACE not in listed:
                    places.setdefault(FURNACE, []).extend(site.get("furnaces") or ())
                for label, st in (site.get("stations") or {}).items():
                    if label in labels:
                        places[labels[label]] += [p for p in st["at"] if p not in places[labels[label]]]
                        count[labels[label]] = max(count[labels[label]], st["count"])
            if FURNACE not in listed:
                count[FURNACE] = len(places.get(FURNACE, ()))
        return {k: n for k, n in count.items() if n}, places

    def running(self, s):
        """What the jobs under way have taken and will bring; which machines they hold."""
        s.coming, s.held, s.using, s.used = Counter(), Pool(self.book.kinds), Counter(), []
        for j in s.jobs:
            d = data(j)
            cooking = d.get("phase") == "load" and j["status"] == "done" and not d.get("next")
            if not (j["status"] == "taken" and "step" in d or cooking or d.get("phase") == "collect" and j["status"] in GOING):
                continue
            s.coming.update(d.get("makes") or {})
            if d.get("machine"):
                s.using[d["machine"]] += 1
                s.used.append((d["machine"], d.get("at")))
            who = j.get("who")
            if j["status"] != "taken" or who not in s.carried:
                continue
            mine, takes = s.carried[who], d.get("takes") or {}
            if any(mine.have(k) for k in takes):
                self.fetched.add(j["id"])
            elif j["id"] not in self.fetched and s.now - j["updated"] / 1000 < 120:
                # (Not fetched yet: still in the chests, and spoken for.)
                for k in narrow_first(takes):
                    s.chest.take(k, takes[k])
            for k in d.get("tools") or ():
                # (One borrowed is out of the chest while the job lasts; till it is, it is spoken for.)
                if not (mine.have(k) or s.tools[who].have(k)):
                    s.chest.take(k, 1)
            for item in list(mine):
                if any(self.book.kinds.match(k, item) for k in (*takes, *(d.get("makes") or {}))):
                    del mine[item]

    # ------------------------------------------------------------------------------------------ thinking

    def wishes(self, s):
        """What the teams want of the stock, the most urgent first: goals, and jobs of theirs that need things."""
        status = {j["id"]: j["status"] for j in s.jobs}
        out = []
        for j in s.jobs:
            d = data(j)
            if j["status"] not in GOING or "step" in d or not (d.get("needs") or j.get("routine")):
                continue
            if j.get("routine") and j["status"] != "open":
                continue
            waits = any(status.get(i) in GOING for i in d.get("after") or ()) or d.get("ready", 0) > s.tick
            out.append((j, waits, d.get("urgency", 0) + (LATER if waits else 0)))
        return sorted(out, key=lambda w: (-w[2], w[0].get("created", 0)))

    def think(self, s):
        stock, tools = Counter(s.chest), Counter()
        for name in s.bodies:
            stock.update(s.carried[name])
            tools.update(s.tools[name])
        stock.update(s.coming)
        banned = {data(j)["step"] for j in s.jobs if j["status"] == "blocked" and "step" in data(j)}
        s.wishes = self.wishes(s)
        # (What cannot be counted would be gathered for ever.)
        levels = {tidy(k): n for k, n in s.config["levels"].items() if self.book.members(tidy(k))}
        s.planner = Planner(self.book, s.machines, len(s.bodies), banned, s.config["pins"])
        return s.planner.plan([Want(j["id"], {tidy(k): n for k, n in (data(j).get("needs") or {}).items()}, urgency, data(j).get("then", 0), bool(data(j).get("lay")))
                               for j, _, urgency in s.wishes] + [Want(STOCK, levels, 2 * LATER)], stock, tools)

    # ------------------------------------------------------------------------------------------ what came of the jobs

    def settle(self, jobs):
        """Failures tried again or left to their team, bodies lost, loads that are to be collected."""
        (tick, pace), now, by = self.ticks(), self.clock(), {j["id"]: j for j in jobs}
        alive = {a["name"]: a for a in self.need("agents")["agents"] if a.get("alive", True)}
        free = self.runner.free() if self.runner else None
        self.fetched &= {j["id"] for j in jobs if j["status"] == "taken"}
        # (Scouts first: what they found, or did not, is to be known before anybody is sent again.)
        for j in sorted(jobs, key=lambda j: j.get("routine") != "scout"):
            d, idle = data(j), now - j["updated"] / 1000
            ours, ended = "step" in d, tick - idle * pace      # (the tick it changed at, as near as can be told)
            if j["status"] == "taken" and j.get("routine") and idle > 60:
                who = j.get("who")
                if who not in alive or free is not None and who in free and not alive[who].get("task"):
                    self.again(j, "%s left it" % who, "taken")
            elif j.get("routine") == "scout" and "heading" in (j.get("args") or {}) and (j["status"] == "done" or j["status"] == "blocked" and why(j)[0] == "unseen"):
                if not d.get("noted"):
                    self.world.searched(j["args"]["what"], "%(heading)s %(far)d" % j["args"])
                    # (Nothing there is an answer too: it is nobody's trouble.)
                    self.post(id=j["id"], data={**d, "noted": True}, **({"status": "dropped", "note": "none there"} if j["status"] == "blocked" else {}))
            elif j["status"] == "blocked" and (ours or j.get("routine")):
                kind, words = why(j)
                if kind == "unseen":
                    self.scout(j, by)
                elif kind in AGAIN and d.get("tries", 0) + 1 < TRIES and not d.get("claim"):
                    self.again(j, "%s: %s" % (kind, words), "blocked")
            elif j["status"] == "done" and d.get("machine_new"):
                m = d.pop("machine_new")
                self.world.change(lambda c: c.setdefault("machines", {}).setdefault(m["name"], {}).setdefault("at", []).append(m["at"]))
                self.post(id=j["id"], data=d)
            elif j["status"] == "done" and d.get("every") and not d.get("next"):
                # (What grows again: come back when it has.)
                new = self.post(**{k: j[k] for k in ("goal", "done", "routine", "args", "team", "at", "area") if k in j}, data={**d, "ready": round(ended + 20 * d["every"]), "tries": 0})
                self.post(id=j["id"], data={**d, "next": new["id"]})
            elif j["status"] == "done" and d.get("phase") == "load" and not d.get("next"):
                # (What comes only now and then is not waited for; it stays where it is.)
                sure = {k: int(n) for k, n in d["makes"].items() if n == int(n)} or {k: max(1, int(n)) for k, n in list(d["makes"].items())[:1]}
                late = round(ended + 20 * d["wait"])
                new = self.post(goal="Collect %s" % self.some(d["makes"]), routine="collect", team=j.get("team"),
                                args={"what": "|".join(sure), "count": sum(sure.values()), "from": d["at"], "store": self.rules()["base"]}, note="done in about %s of the game's time" % span(max(0, late - tick) / 20),
                                data={k: v for k, v in {**d, "phase": "collect", "step": "collect " + d["step"], "ready": late, "takes": {}, "tools": [], "tries": 0}.items() if k != "wait"})
                self.post(id=j["id"], data={**d, "next": new["id"]})

    def again(self, j, note, was):
        d = {**data(j), "tries": data(j).get("tries", 0) + 1}
        if d.get("phase") == "collect":
            d["ready"] = self.ticks()[0] + 600
        self.log("%s again (%d): %s" % (j["id"], d["tries"], note))
        self.post(id=j["id"], status="open", expect=was, note=("try %d after: %s" % (d["tries"] + 1, note))[:300], data=d)

    def scout(self, j, by):
        """Nobody has seen any of it: two go to look, each where nobody has, till it is found or there is nowhere left."""
        d = data(j)
        what = (j.get("args") or {}).get("what")
        if j.get("routine") == "scout" or not what or d.get("claim"):
            return
        out = [by[i] for i in d.get("scouts") or () if i in by]
        if any(o["status"] == "done" for o in out):
            for o in out:
                place = self.runner.found(o["id"]).get(what) if self.runner and o["status"] == "done" else None
                if place:
                    d = {**d, "near": place}
                if o["status"] == "open":
                    self.post(id=o["id"], status="dropped", expect="open", note="found elsewhere")
            if d.get("near"):
                # (Where it was found, those who gather it later go too; till there is none left there either.)
                self.world.change(lambda c: c.setdefault("found", {}).update({what: d["near"]}))
                self.post(id=j["id"], args={**j["args"], "near": d["near"]})
            return self.again({**j, "data": {**{k: v for k, v in d.items() if k not in ("scouts", "near")}, "tries": 0}}, "it has been found", "blocked")
        going = [o for o in out if o["status"] in ("open", "taken")]
        gone = set(self.world.searched(what)) | {"%(heading)s %(far)d" % o["args"] for o in going}
        left = [(h, far) for far in (256, 512) for h in HEADINGS if "%s %d" % (h, far) not in gone]
        new = [self.post(goal=("Find %s, going %s" % (what, h))[:200], routine="scout", args={"what": what, "far": far, "heading": h}, team="scouting", data={"then": 1e5, "for": [j["id"]]})["id"]
               for h, far in left[:2 - len(going)]]
        if new:
            self.post(id=j["id"], team="scouting", data={**d, "scouts": [o["id"] for o in going] + new})

    # ------------------------------------------------------------------------------------------ handing out

    def act(self, s, plan):
        s.left, s.steps = {}, list(plan.steps.values())
        for j in s.jobs:
            if j["status"] == "open" and "step" in data(j) and data(j).get("phase") != "collect":
                s.left.setdefault(data(j)["step"], []).append(j)
        s.tried = {}
        for j in sorted(s.jobs, key=lambda j: j["updated"]):
            if "step" in data(j) and s.now - j["updated"] / 1000 < FORGET:
                s.tried[data(j)["step"]] = 0 if j["status"] == "done" else data(j).get("tries", 0)
        s.posted = 0
        self.stow(s, plan)

        # Everything that may be begun or that keeps things back, the longest chain first.
        line = [(step.rank, 1, step) for step in plan.steps.values()]
        for j in s.jobs:
            if j["status"] == "open" and data(j).get("phase") == "collect" and data(j).get("ready", 0) <= s.tick:
                line.append((data(j).get("rank", 0), 2, j))
        for j, waits, urgency in s.wishes:
            line.append((urgency * Planner.URGENT + data(j).get("then", 0), 0, (j, waits)))
        for rank, what, x in sorted(line, key=lambda l: (-l[0], -l[1])):
            if what == 1:
                self.begin(s, x)
            elif what == 2:
                self.assign(s, x)
            else:
                self.wish(s, plan, *x)
        for js in s.left.values():
            for j in js:
                self.post(id=j["id"], status="dropped", expect="open", note="not needed any more, or not to be begun yet")

    def wish(self, s, plan, j, waits):
        """A goal is met, or a team's own job can begin, when all it needs is there; till then what is there is kept for it."""
        needs = {tidy(k): n for k, n in (data(j).get("needs") or {}).items()}
        near = Pool(self.book.kinds, s.chest)
        if not j.get("routine"):
            for name in s.free:
                near.update(s.carried[name])
        there = near.fits(needs)
        for k in narrow_first(needs):
            s.chest.take(k, needs[k])
        if waits:
            return
        if j.get("routine"):
            if there:
                self.assign(s, j)
            return
        if there and not data(j).get("keep"):
            self.post(id=j["id"], status="done", note="all there")
            self.log("%s is met: %s" % (j["id"], j["goal"]))
            return
        lost = plan.missing.get(j["id"])
        if there:
            status, note = "taken", "all there, and kept for you: release it when it is used"
        elif lost:
            k, reason = next(iter(lost.items()))
            status, note = "blocked", "missing: %s: %s%s" % (self.name(k), reason, " (and %d more)" % (len(lost) - 1) if len(lost) > 1 else "")
        else:
            first = [t for t in plan.order() if j["id"] in t.wants]
            most = max(first, key=lambda t: t.seconds, default=None)
            status, note = "taken", "about %s; %d kinds of step%s" % (span(plan.eta.get(j["id"], 0)), len(first), ", the longest: " + self.does(most.recipe, most.runs) if most else "")
            more = more_machines(plan, s.planner)
            if more:
                note += "; more of these would save time: " + ", ".join("%s (%d, not %d)" % (m, n, s.machines[m]) for m, n in more.items())
        note = note[:300]
        if status != j["status"] or note != j.get("note") and s.now - self.noted.get(j["id"], 0) > 30:
            self.noted[j["id"]] = s.now
            self.post(id=j["id"], status=status, who=j.get("who") or "scheduler", note=note)

    def begin(self, s, step):
        """Post as much of a step as there are things for, cut into jobs for the hands and machines there are."""
        r = step.recipe
        solid = {k: q for k, q in r.takes.items() if not k.startswith("fluid:")}
        if r.at == GATHER and all(k.startswith("fluid:") for k in r.out):
            return
        ready, over = 0, min([step.runs] + [int(s.chest.have(k) / q + 1e-9) for k, q in solid.items()]) + 1
        while over - ready > 1:
            half = (ready + over) // 2
            if s.chest.fits(cost(solid, half)):
                ready = half
            else:
                over = half
        each = r.ticks / 20
        # (Not a trip for every ingot; but what takes minutes a piece is begun with the first.)
        least = 1 if r.at in (GATHER, FILL) else 4 if r.back else 16 if r.at == HAND else max(1, math.ceil(60 / max(each, 0.1)))
        go = ready if ready >= min(step.runs, least) else 0
        if r.at == GATHER:
            size, most = r.batch, step.runs
        elif r.at in (HAND, FILL):
            size, most = max(1, int(1200 / max(1, sum(solid.values())))), step.runs
        elif r.at == FURNACE:
            # The furnaces are lit and emptied together (the mod shares a lot out among those near). A lot is no more than
            # three minutes' work, or something pressing would wait long for its turn.
            size, most = 16 * s.machines[r.at], 0 if s.using[r.at] else 1
        elif r.at in CASTING:
            size, most = 1, 0 if any(s.using[c] for c in CASTING) or self.fouled(s, r) else 1
        else:
            most = s.machines[r.at] - s.using[r.at]
            # (No more in one than its share of all that is to come: the others will be empty again before it is done.)
            size = min(64, math.ceil(go / most), math.ceil(step.runs / s.machines[r.at])) if most > 0 else 0
        rest = step.runs
        while go > 0 and most > 0:
            runs = min(go, size)
            if not self.step(s, step, runs, solid, each):
                break
            go, most, rest = go - runs, most - 1, rest - runs
        # What there is of its things but cannot be used yet is kept for its next turn.
        for k, q in solid.items():
            s.chest.take(k, min(s.chest.have(k), math.ceil(q * min(rest, max(least, size)))))

    def fouled(self, s, r):
        """Whether another metal is left in the smeltery that there is still use for. The lowest runs out first, whatever is
        wanted, so that one is used up before. (With no use for it left, the routine finds it there and says so.)"""
        last = max((j for j in s.jobs if j.get("routine") == "cast" and j["status"] in ("done", "blocked")), key=lambda j: j["updated"], default=None)
        if last is None or not (data(last).get("spill") or last["status"] == "blocked"):
            return False
        metal = last["args"]["metal"]
        return metal != r.args["metal"] and any(t.recipe.args.get("metal") == metal for t in s.steps)

    def step(self, s, step, runs, solid, each):
        """One job of a step: posted, and given to a body if one is free. False when no more of it is to be posted now."""
        r = step.recipe
        old = s.left.get(r.key) or []
        if not s.free and s.posted >= self.ahead:
            return False
        bodies = list(s.free)
        for k in r.tools:
            if s.chest.have(k) < 1:
                bodies = [b for b in bodies if s.tools[b].have(k)]
                if not bodies:
                    return False
        takes = cost(solid, runs)
        if not s.chest.fits(takes):
            return False
        makes = {k: runs * q for k, q in (*r.out.items(), *r.back.items()) if not k.startswith("fluid:")}
        d = {"step": r.key, "for": sorted(step.wants)[:8], "takes": takes, "makes": makes, "tries": s.tried.get(r.key, 0), "rank": round(step.rank)}
        if r.spill:
            d["spill"] = r.spill
        if r.tools:
            d["tools"] = list(r.tools)
        item = next(iter(makes))
        base = s.config["base"]
        if r.at == GATHER:
            routine, args = "gather", {**r.args, "count": runs, "store": base}
            if r.tools:
                args["tools"] = list(r.tools)
            if s.config["found"].get(args["what"]):
                args["near"] = s.config["found"][args["what"]]
        elif r.at == FILL:
            routine, args = "rounds", {"orders": [{"order": "fetch", "take": [{"what": k, "count": n} for k, n in takes.items()], "near": base},
                                                  {"order": "use", "on": "minecraft:water", "with": next(iter(takes)), "times": runs},
                                                  {"order": "stow", "what": [item], "near": base}]}
        elif r.at == HAND:
            routine, args = "craft", {"what": item, "count": int(makes[item]), "store": base}
        else:
            wait = math.ceil(runs / s.machines[r.at]) * each if r.at == FURNACE else runs * each
            free = [p for p in s.places.get(r.at, ()) if (r.at, p) not in s.used]
            d["machine"], leave = r.at, wait > 45 and r.at not in CASTING
            d["at"] = place = free[0] if free else base
            if leave:
                d["phase"], d["wait"] = "load", round(wait)
            if r.at == FURNACE:
                fuel = next((k for k, _ in self.book.fuels if k in takes and len(takes) > 1), None)
                what = next(k for k in takes if k != fuel)
                routine, args = "smelt", {"what": what, "count": takes[what], "store": base, "furnaces": place, "leave": leave}
                if fuel:
                    args["fuel"] = fuel
            elif r.at in CASTING:
                routine, args = "cast", {"what": item, **r.args, "at": place, "store": base}
            else:
                routine, args = "machine", {"machine": r.at, "at": place, "put": [{"what": k, "count": n} for k, n in takes.items()], "store": base, "leave": leave}
        top = max((w for w in s.wishes if w[0]["id"] in step.wants), key=lambda w: w[2], default=({},))[0]
        q = dict(goal=self.does(r, runs)[:200], routine=routine, args=args, data=d, team=top.get("team") or "production", at=d.get("at") or base,
                 done=("%s in the chests at %s" % (self.some(makes), " ".join(map(str, base))))[:300])
        if takes:
            q["items"] = self.some(takes)[:300]
        if old:
            j = old.pop(0)
            if any(j.get(k) != v for k, v in q.items() if k != "data") or data(j).get("takes") != takes:
                j = self.post(id=j["id"], expect="open", **q)
        else:
            j = self.post(**q)
        if j is None:
            return False
        for k in narrow_first(takes):
            s.chest.take(k, takes[k])
        for k in r.tools:
            if s.chest.have(k) >= 1:
                s.chest.take(k, 1)
        if d.get("machine"):
            s.using[r.at] += 1
            s.used.append((r.at, d["at"]))
        self.assign(s, j, bodies)
        return True

    def assign(self, s, j, bodies=None):
        """Give an open job to a free body; it stays open, for the next one free, when there is none."""
        for body in list(s.free if bodies is None else bodies):
            if self.runner:
                a = self.runner.start(body, j["id"])
                got = a.get("ok")
                if not got and a.get("kind") == "expect":
                    return False
                if not got and a.get("kind") not in ("busy", "args", "bug"):
                    raise Down("runner: %s" % a.get("error"))
                if not got and a["kind"] != "busy":
                    self.log("%s was not started: %s" % (j["id"], a.get("error")))
                    self.post(id=j["id"], status="blocked", expect="open", note=("%s: %s" % (a.get("kind") or "other", a.get("error")))[:300])
                    return False
            else:
                got = self.post(id=j["id"], who=body, status="taken", expect="open")
                if not got:
                    return False
            s.free.remove(body)
            if got:
                self.log("%s: %s %s" % (body, j["id"], j["goal"]))
                return True
        s.posted += 1
        return False

    def stow(self, s, plan):
        """What a free body still carries is of no use to the others: what is needed goes in the chests first."""
        needed = {k for t in plan.steps.values() for k in t.recipe.takes} | {tidy(k) for j, *_ in s.wishes if j.get("routine") for k in data(j).get("needs") or ()}
        for body in list(s.free):
            what = [i for i, n in s.carried[body].items() if n > 0 and any(self.book.kinds.match(k, i) for k in needed)]
            key = "stow " + body
            if not what or any(data(j).get("step") == key and j["status"] == "blocked" for j in s.jobs):
                continue
            base, old = s.config["base"], s.left.pop(key, None)
            q = dict(goal=("%s puts away %s" % (body, self.some({i: s.carried[body][i] for i in what})))[:200], routine="rounds", team="production",
                     args={"orders": [{"order": "stow", "what": what, "near": base}]}, data={"step": key, "tries": s.tried.get(key, 0)})
            j = self.post(id=old[0]["id"], expect="open", **q) if old else self.post(**q)
            if j:
                self.assign(s, j, [body])

    # ------------------------------------------------------------------------------------------ in words

    def name(self, kind):
        return self.book.kinds.labels.get(kind) or kind.replace("minecraft:", "")

    def some(self, things):
        return ", ".join("%s %s" % ("%g" % round(n, 2), self.name(k)) for k, n in things.items())

    def does(self, r, runs):
        made = self.some({k: n * runs for k, n in r.out.items()})
        return {GATHER: "Gather ", HAND: "Craft ", FURNACE: "Smelt ", **dict.fromkeys(CASTING, "Cast "), FILL: "Fill "}.get(r.at, "Make in the %s: " % r.at) + made

    # ------------------------------------------------------------------------------------------ for good

    def run(self, rest=2):
        down = None
        while True:
            try:
                self.tick()
                down = None
            except Down as e:
                if str(e) != down:
                    self.log("waiting: %s" % e)
                down = str(e)
            # (With time warped more happens in a second.)
            time.sleep(max(0.25, rest * min(1, 20 / self.pace)) if down is None else 5)


def cost(takes, runs):
    return {k: math.ceil(runs * q - 1e-9) for k, q in takes.items()}


def span(seconds):
    m = round(seconds / 60)
    return "%d s" % seconds if seconds < 60 else "%d min" % m if m < 60 else "%d h %02d min" % divmod(m, 60)
