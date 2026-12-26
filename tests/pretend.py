"""A pretend server for the scheduler's tests: the mod's orders and the script runner's, with a made-up recipe book.

No Minecraft in it. The board keeps to the rules of Board.java and to scripts/INTERFACE.md (routine, args, team, data,
expect). Bodies carry out their jobs in simulated time, from chests that hold only what was brought, and a job whose
things are not there fails, so a scheduler that counts wrong is found out. The recipes are NOT the pack's.
"""
import http.server, json, math, os, socketserver, sys, threading
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scheduler.book import Kinds

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = [0, 64, 0]
NAMES = {"minecraft:log@0": "Oak Wood", "minecraft:log@2": "Birch Wood", "minecraft:planks@0": "Oak Planks", "minecraft:planks@2": "Birch Planks", "minecraft:stick@0": "Stick",
         "minecraft:cobblestone@0": "Cobblestone", "minecraft:iron_ore@0": "Iron Ore", "minecraft:iron_ingot@0": "Iron Ingot", "minecraft:coal@0": "Coal", "minecraft:coal@1": "Charcoal",
         "minecraft:iron_block@0": "Iron Block", "gt:steel@0": "Steel Ingot", "gt:hammer@0": "Hammer", "gt:plate@32": "Iron Plate", "gt:plate@305": "Steel Plate", "gt:hull@0": "Hull",
         "gt:ash@0": "Ash", "minecraft:chest@0": "Chest", "gt:orphan@0": "Orphan", "gt:head@0": "Pick Head", "gt:claycast@0": "Clay Cast"}
ORES = {"ore:logWood": ["minecraft:log@0", "minecraft:log@2"], "ore:plankWood": ["minecraft:planks@0", "minecraft:planks@2"], "ore:craftingToolHardHammer": ["gt:hammer@0"],
        "ore:ingotIron": ["minecraft:iron_ingot@0"], "ore:plateIron": ["gt:plate@32"], "ore:plateSteel": ["gt:plate@305"]}
# (what is made, how many, what it takes, the hammer?)
CRAFTS = [("minecraft:planks@0", 2, {"minecraft:log@0": 1}, 0), ("minecraft:planks@2", 2, {"minecraft:log@2": 1}, 0), ("minecraft:stick@0", 2, {"ore:plankWood": 2}, 0),
          ("minecraft:chest@0", 1, {"ore:plankWood": 8}, 0), ("gt:hammer@0", 1, {"ore:ingotIron": 6, "minecraft:stick@0": 1}, 0), ("gt:plate@32", 1, {"ore:ingotIron": 2}, 1),
          ("gt:plate@305", 1, {"gt:steel@0": 2}, 1), ("gt:hull@0", 1, {"ore:plateSteel": 4, "ore:plateIron": 4, "minecraft:chest@0": 1}, 1),
          ("minecraft:iron_block@0", 1, {"ore:ingotIron": 9}, 0), ("minecraft:iron_ingot@0", 9, {"minecraft:iron_block@0": 1}, 0), ("gt:orphan@0", 1, {"gt:unknown@0": 1}, 0)]
SMELTS = {"minecraft:iron_ore@0": "minecraft:iron_ingot@0", "minecraft:log@0": "minecraft:coal@1", "minecraft:log@2": "minecraft:coal@1"}
STEEL = {"machine": "primitiveblastfurnace", "makes": ["1 Steel Ingot [gt:steel@0]", "1 Ash [gt:ash@0] (50% of the time)"],
         "takes": ["1 Iron Ingot [minecraft:iron_ingot@0]", "4 Coal [minecraft:coal]"], "ticks": 7200, "eut": 0}
HEAD = {"machine": "casting table", "makes": ["1 Pick Head [gt:head@0]"], "takes": ["1 Clay Cast [gt:claycast@0]", "288 mB iron.molten"], "ticks": 50, "eut": 0,
        "note": "the metal is poured from a smeltery's drain by a faucet onto the casting table with the cast lying on it; 1 Iron Ingot [minecraft:iron_ingot@0] melts to 144 mB at 800\u00b0"}
SPEED = {"ore:logWood": 6, "minecraft:log@0": 6, "minecraft:log@2": 6, "minecraft:iron_ore": 10, "minecraft:coal_ore": 12}


def stack(item, n):
    id, meta = item.split("@")
    return {"id": id, "meta": int(meta), "count": n, "label": NAMES.get(item, item)}


def words(kind):
    if kind.startswith("ore:"):
        one = ORES[kind]
        return "%s (%s [%s]%s)" % (kind, NAMES[one[0]], one[0], " or %d more" % (len(one) - 1) if len(one) > 1 else "")
    return "%s [%s]" % (NAMES.get(kind, "Unknown"), kind)


class Fake:
    def __init__(self, bodies=8, chest=None, clock=None):
        self.now, self.kinds, self.lock = 1e9, Kinds(), threading.RLock()
        self.clock = clock or (lambda: self.now)
        for ore, items in ORES.items():
            for i in items:
                self.kinds.learn(ore, i)
        self.kinds.labels.update(NAMES)
        self.names = ["Body%02d" % i for i in range(bodies)]
        self.chest, self.carried = Counter(chest or {}), {n: Counter() for n in self.names}
        self.all, self.last, self.runs, self.log = {}, 0, {}, []
        self.furnaces, self.blast = [[5, 64, i] for i in range(2)], [[9, 64, 0]]
        self.loads = {}                 # {(machine, place): (ready, {item: n})}
        self.unseen, self.where, self.breaks = set(), {}, {}     # kinds nobody has seen; {kind: the heading it lies in}; {routine: failures still to come (kind, why)}
        self.finds = {}                 # {what: (place, how many are there)}, for what does not lie at 300 40 300
        self.asked = Counter()
        self.open = {}                  # {job: the hole that its stair left open, as its run says}
        self.left = {}                  # {job: seconds till all of its load is done, as whoever loaded it says}
        self.table, self.pos = True, {}      # a crafting table stands; {body: where it is}
        self.old = False                # a mod whose `find` knows no `apart`
        self.sights = {}                # {what: places where it has been seen}
        self.warp, self.held, self.clogs = 1, False, None     # so many times the usual pace; the metal left in the smeltery

    # ---- the mod's orders
    def __call__(self, order, **q):
        with self.lock:
            self.asked[order] += 1
            a = getattr(self, "do_" + order)(**q)
            return json.loads(json.dumps(a))

    def do_agents(self):
        out = []
        for n in self.names:
            inv = [dict(stack(i, c), slot=k, **({"tool": {}} if "hammer" in i else {})) for k, (i, c) in enumerate(self.carried[n].items()) if c > 0]
            inv.append({"id": "TConstruct:pickaxe", "meta": 0, "count": 1, "slot": 35, "label": "Pickaxe", "tool": {"HarvestLevel": 1}})
            out.append({"name": n, "alive": True, "task": "at it" if n in self.runs else None, "inventory": inv, **({"pos": self.pos[n]} if n in self.pos else {})})
        return {"ok": True, "agents": out}

    def do_ground(self, name, at, radius=8):
        n = 2 * radius + 1
        return {"ok": True, "west": at[0] - radius, "north": at[1] - radius, "low": 63, "high": 63, "rows": ["0" * n] * n}

    def do_find(self, name, what, radius=32, limit=16, apart=0, y=None):
        if what not in self.sights:
            return {"ok": False, "error": "nothing is told of places here"}
        hits = sorted((p for p in self.sights[what] if math.dist(p, self.pos[name]) <= radius and (not y or y[0] <= p[1] <= y[1])), key=lambda p: math.dist(p, self.pos[name]))
        if not apart or self.old:
            return {"ok": True, "count": len(hits), "nearest": [{"at": p} for p in hits[:limit]]}
        kept = []
        for p in hits:
            if all(math.dist(p, k) >= apart for k in kept):
                kept.append(p)
        return {"ok": True, "count": len(hits), "apart": apart, "nearest": [{"at": p} for p in kept[:limit]]}

    def do_store(self, name, near, radius):
        return {"ok": True, "holds": {k: n for k, n in self.chest.items() if n > 0}}

    def do_base(self, name, near, radius):
        return {"ok": True, "built": [{"furnaces": self.furnaces, "stations": {"Bricked Blast Furnace": {"count": len(self.blast), "at": self.blast[:4]}, **({"Crafting Table": {"count": 1, "at": [[2, 64, 2]]}} if self.table else {})}}]}

    def do_time(self):
        return {"ok": True, "tick": round((self.clock() - 1e9) * 20 * self.warp) + 5000, "ticksPerSecond": 20 * self.warp, "now": "held" if self.held else "usual"}

    def do_items(self, what, limit=20):
        return {"ok": True, "items": [{"kind": i, "label": NAMES[i]} for i in ORES.get(what, ()) if i in NAMES][:limit]}

    def do_recipes(self, what, limit=8, machine=None):
        fits = lambda item: self.kinds.match(what, item)
        a = {"ok": True, "crafting": []}
        for out, n, takes, hammer in CRAFTS:
            if fits(out) and not machine:
                a["crafting"].append({"makes": stack(out, n), "grid": "3x3", "table": sum(takes.values()) + hammer > 4, "takes": [words(k) for k, c in takes.items() for _ in range(c)] + [None] + ([words("ore:craftingToolHardHammer")] if hammer else [])})
        burnt = [{"makes": stack(o, 1), "of": words(i)} for i, o in SMELTS.items() if fits(o)]
        if burnt and not machine:
            a["furnace"] = burnt
        if fits("gt:steel@0") or fits("gt:ash@0"):
            a["machines"] = [STEEL]
        if fits("gt:head@0"):
            a["machines"] = [HEAD]
        return a

    def do_jobs(self, status=None):
        return {"ok": True, "jobs": [j for j in self.all.values() if status in (None, j["status"])]}

    def do_job(self, id=None, expect=None, status=None, who=None, **q):
        j = self.all.get(id)
        if id and not j:
            return {"ok": False, "error": "no job " + id}
        if expect and j["status"] != expect:
            return {"ok": False, "kind": "expect", "error": "it is " + j["status"]}
        for k, most in (("goal", 200), ("done", 300), ("items", 300), ("note", 300), ("team", 32)):
            if len(q.get(k) or "") > most:
                return {"ok": False, "error": "too long: " + k}
        if len(json.dumps(q.get("data") or {})) > 2000:
            return {"ok": False, "error": "too long: data"}
        if not j:
            if not q.get("goal"):
                return {"ok": False, "error": "goal"}
            if sum(j["status"] not in ("done", "dropped") for j in self.all.values()) >= 200:
                return {"ok": False, "error": "the board holds 200 jobs"}
            self.last += 1
            j = self.all["j%d" % self.last] = {"id": "j%d" % self.last, "status": "open", "created": self.clock() * 1000}
        if status and status != j["status"]:
            j.pop("note", None)
        j.update({k: v for k, v in q.items() if v is not None})
        if who:
            j["who"] = who
            if not status and j["status"] == "open":
                status = "taken"
        if status:
            j["status"] = status
        if j["status"] == "open":
            j.pop("who", None)
        j["updated"] = self.clock() * 1000
        over = sorted((j for j in self.all.values() if j["status"] in ("done", "dropped")), key=lambda j: j["updated"])
        for o in over[:-50]:
            del self.all[o["id"]]
        return {"ok": True, "job": j}

    # ---- the runner's
    def takes(self, routine):
        return {"near": None, "store": None} if hasattr(self, "at_" + routine) else None

    def free(self):
        with self.lock:
            return {n for n in self.names if n not in self.runs}

    def hole(self, body, job):
        return self.open.get(job)

    def done_in(self, body, job):
        return self.left.get(job)

    def found(self, job):
        return {self.all[job]["args"]["what"]: self.finds.get(self.all[job]["args"]["what"], ([300, 40, 300], None))}

    def start(self, body, job):
        with self.lock:
            j = self.all.get(job)
            if body in self.runs:
                return {"ok": False, "kind": "busy", "error": "busy"}
            if not j or j["status"] != "open":
                raise AssertionError("started a job that is not open: %s" % j)
            self.do_job(id=job, status="taken", who=body)
            self.runs[body] = {"job": job, "until": self.clock() + 15, "phase": 0}
            self.log.append((self.clock(), body, j["routine"], j["goal"]))
            return {"ok": True, "run": "r"}

    def stop(self, body, why):
        with self.lock:
            run = self.runs.pop(body, None)
            if run:
                self.do_job(id=run["job"], status="open", note=why)
                self.log.append((self.clock(), body, "STOPPED", self.all[run["job"]]["goal"]))
            return bool(run)

    # ---- the bodies at work
    def fetch(self, body, kind, n):
        """Out of the chests into the hands, or how many lack."""
        for i in sorted(self.chest, key=lambda i: -self.chest[i]):
            if n > 0 and self.chest[i] > 0 and self.kinds.match(kind, i):
                got = min(n, self.chest[i])
                self.chest[i] -= got
                self.carried[body][i] += got
                n -= got
        return n

    def end(self, body, bad=None):
        job = self.runs.pop(body)["job"]
        for i, n in list(self.carried[body].items()):
            self.chest[i] += n
            del self.carried[body][i]
        self.do_job(id=job, status="blocked" if bad else "done", note=bad)
        if bad:
            self.log.append((self.clock(), body, "FAILED", bad))

    def work(self):
        """Whatever is due by now."""
        with self.lock:
            for body, run in list(self.runs.items()):
                if run["until"] <= self.clock():
                    j = self.all[run["job"]]
                    left = self.breaks.get(j["routine"])
                    if left:
                        self.end(body, left.pop(0))
                    else:
                        getattr(self, "at_" + j["routine"])(body, run, j["args"])

    def at_gather(self, body, run, a):
        if a["what"] in self.unseen:
            return self.end(body, "unseen: no %s has been seen" % a["what"])
        if a["what"] in self.where:
            assert a["near"] == list(self.finds.get(a["what"], ([300, 40, 300],))[0])
        if run["phase"] == 0:
            run.update(phase=1, until=self.clock() + a["count"] * SPEED.get(a["what"], 3))
            return
        item = a.get("want") or a["what"]
        self.chest[ORES[item][1] if item in ORES else item if "@" in item else item + "@0"] += a["count"]
        self.end(body)

    def at_stair(self, body, run, a):
        self.end(body)

    def at_scout(self, body, run, a):
        if a["heading"] != self.where.get(a["what"]):
            return self.end(body, "unseen: none that way")
        self.unseen.discard(a["what"])
        self.end(body)

    def at_craft(self, body, run, a):
        if run["phase"] == 1:
            self.carried[body] = Counter(run["made"])
            return self.end(body)
        ways, lacks = [c for c in CRAFTS if c[0] == a["what"]], None
        for out, n, takes, hammer in ways:
            runs = -(-a["count"] // n)
            if hammer:
                takes = {**takes, "ore:craftingToolHardHammer": 1 / runs}
            lacks = {k: c * runs for k, c in takes.items() if sum(m for i, m in self.chest.items() if self.kinds.match(k, i)) < c * runs - 1e-9}
            if lacks:
                continue
            for k, c in takes.items():
                self.fetch(body, k, round(c * runs))
            run.update(phase=1, until=self.clock() + runs, made={out: runs * n, **({"minecraft:bucket@0": runs * takes["minecraft:water_bucket@0"]} if "minecraft:water_bucket@0" in takes else {}), **({"gt:hammer@0": 1} if hammer else {})})
            return
        self.end(body, "missing: %s" % lacks)

    def load(self, body, machine, at, takes, seconds, makes):
        if (machine, tuple(at)) in self.loads:
            return self.end(body, "other: %s at %s is full already" % (machine, at))
        for k, n in takes:
            if self.fetch(body, k, n):
                return self.end(body, "missing: %s" % k)
        self.carried[body].clear()
        self.loads[machine, tuple(at)] = (self.clock() + seconds / self.warp, makes)
        self.end(body)

    def at_smelt(self, body, run, a):
        out = next(o for i, o in SMELTS.items() if self.kinds.match(a["what"], i))
        fuel = {"minecraft:coal": 0.125, "ore:logWood": 0.75}[a["fuel"]]
        self.load(body, "furnace", a["furnaces"], [(a["what"], a["count"]), (a["fuel"], -(-a["count"] * fuel // 1))], -(-a["count"] // len(self.furnaces)) * 10, {out: a["count"]})
        if not a["leave"]:
            self.chest.update(self.loads.pop(("furnace", tuple(a["furnaces"])), (0, {}))[1])

    def at_machine(self, body, run, a):
        n = next(p["count"] for p in a["put"] if p["what"] == "minecraft:iron_ingot@0")
        self.load(body, a["machine"], a["at"], [(p["what"], p["count"]) for p in a["put"]], n * 360, {"gt:steel@0": n})

    def at_cast(self, body, run, a):
        if run["phase"] == 0:
            assert sum(r["phase"] == 9 for r in self.runs.values()) == 0, "two at one smeltery"
            if self.fetch(body, a["metal"], a["count"]) or "cast" in a and self.fetch(body, a["cast"], 1):
                return self.end(body, "missing: metal or cast")
            if self.clogs not in (None, a["metal"]):
                return self.end(body, "other: %s lies lowest in the smeltery" % self.clogs)
            self.clogs = a["metal"] if a["mb"] % 144 else None
            run.update(phase=9, until=self.clock() + 40)
            return
        self.carried[body].clear()
        self.carried[body][a["what"]] = 1
        self.end(body)

    def at_collect(self, body, run, a):
        for key, (ready, makes) in list(self.loads.items()):
            if key[1] == tuple(a["from"]):
                if ready > self.clock():
                    return self.end(body, "time: not done yet")
                self.chest.update(makes)
                del self.loads[key]
                return self.end(body)
        self.end(body, "other: nothing there")

    def at_rounds(self, body, run, a):
        self.end(body)


def serve(fake, port=0):
    """The mod's orders over HTTP, as the real one answers them."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            q = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
            body = json.dumps(fake(self.path[1:], **q)).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def serve_runner(fake, port):
    """The runner's line."""
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            assert json.loads(self.rfile.readline())["hello"]
            for line in self.lines():
                q = json.loads(line)
                a = {"ok": True, "bodies": {n: {"free": n not in fake.runs} for n in fake.names}} if q["order"] == "bodies" else fake.start(**q["args"])
                self.wfile.write(b'{"event": "run"}\n' + json.dumps({"id": q["id"], "answer": a}).encode() + b"\n")

        def lines(self):
            try:
                yield from self.rfile
            except ConnectionError:
                pass        # (Hung up: Windows says so with an error.)

    s = socketserver.ThreadingTCPServer(("127.0.0.1", port), Handler)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s
