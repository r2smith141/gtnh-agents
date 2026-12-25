#!/usr/bin/env python3
"""A stand-in for the mod, for trying scripts and schedulers with no server: the scripts' line (Line.java) and a toy
world behind it. It knows few orders and little of the game: bodies walk 5 blocks a second, trees are logs, a chest
at 0 64 0 is a store. What passes here is not shown to work in the game.

    python tests/fakemod.py [control port] [speed]     (25700 and 10 unless given; the line is on the port + 1000)
"""
import asyncio
import json
import sys

LABELS = {"minecraft:log": "Oak Wood"}
ORES = {"ore:logWood": ("minecraft:log",), "ore:plankWood": ("minecraft:planks",), "minecraft:coal": ("minecraft:coal",), "any:food": ("minecraft:bread",)}
RECIPES = {"minecraft:planks@0": (2, {"minecraft:log@0": 1}), "minecraft:chest@0": (1, {"minecraft:planks@0": 8}),
           "gregtech:gt.metatool.01@24": (1, {"minecraft:flint@0": 2, "minecraft:stone@0": 5}), "minecraft:string@0": (1, {"Natura:barleyFood@3": 3})}
# (As in the pack: what is told to be lacking is of the first way, and no twig ever grew here; planks do as well.)
WAYS = {"minecraft:stick@0": [*((2, {f"StevesCarts:twig@{i}": 1}) for i in range(12)), (4, {"minecraft:planks@0": 2})]}


def match(spec, kind):
    for s in spec.split("|"):
        ids = ORES.get(s, (s.split("@")[0],))
        if kind.split("@")[0] in ids and ("@" not in s or s == kind):
            return True
    return False


class World:

    def __init__(self, speed=10):
        self.speed, self.agents, self.jobs, self.last, self.callers = speed, {}, {}, 0, set()
        self.blocks = {}
        for i in range(20):
            self.blocks[(20 + i, 64, 10)] = "minecraft:log@0"
        for i in range(60):  # (Not seen till somebody explores.)
            self.blocks[(300 + i, 64, 300)] = "minecraft:log@0"
        self.seen = {k for k in self.blocks if k[0] < 100}
        self.chest = {"minecraft:cobblestone@0": 64}
        self.furnace, self.lit = {}, 0
        # (A smeltery: what is in it to melt, what is molten, lowest first; the casting table; is there fuel.)
        self.smeltery, self.molten, self.table, self.fuel = {}, [], {"on": [], "metal": None}, True
        self.blocks[(8, 65, 0)] = "TConstruct:Smeltery@0"
        self.blocks[(9, 65, 0)] = "TConstruct:LavaTank@0"
        self.seen |= {(8, 65, 0), (9, 65, 0)}
        self.thief = None
        self.station = {}  # (What lies in the Tool Station: everybody's to take.)
        self.deaf = False  # (Asked for recipes it gives none, only an error.)
        self.log, self.dug, self.wear, self.learns, self.homes, self.mends, self.shut = [], 0, 0, 100, [], True, set()

    def spawn(self, name):
        self.agents[name] = {"name": name, "pos": [0.5, 64.0, 2.5], "carries": {}, "task": None, "doing": None, "health": 20.0, "food": 20}
        self.tell({"event": "joined", "name": name})

    def tell(self, e):
        for w in self.callers:
            w.write((json.dumps(e) + "\n").encode())

    def die(self, name):
        a = self.agents[name]
        a["health"] = 0.0
        self.tell({"event": "died", "name": name, "by": "lava", "pos": a["pos"]})
        if a["task"]:
            a["task"].cancel("died")

    # ---- what bodies do

    async def spend(self, seconds):
        await asyncio.sleep(seconds / self.speed)

    async def walk(self, a, to):
        while (d := max(abs(a["pos"][0] - to[0]), abs(a["pos"][2] - to[2]))) > 0.5:
            step = min(1.0, 5 / d)
            a["pos"] = [round(p + (t - p) * step, 2) for p, t in zip(a["pos"], to)]
            await self.spend(1)

    @staticmethod
    def has(bag, spec):
        return sum(n for k, n in bag.items() if match(spec, k))

    @staticmethod
    def shift(src, dst, spec, n):
        moved = {}
        for k in [k for k in src if match(spec, k)]:
            c = min(n, src[k])
            if c <= 0:
                continue
            src[k] -= c
            n -= c
            if not src[k]:
                del src[k]
            dst[k] = dst.get(k, 0) + c
            moved[k] = c
        return moved

    async def do_goto(self, a, q):
        await self.walk(a, (q.get("to") or q.get("block"))[:1] + [64] + (q.get("to") or q.get("block"))[-1:])
        return {"arrived": True}

    async def do_gather(self, a, q):
        got, gained, picked = 0, {}, 0
        c = q.get("near") or a["pos"]
        while got < q["count"]:
            if self.wear >= 113 - q.get("spare", 10) and self.has(a["carries"], "TConstruct:pickaxe"):
                return {"ok": False, "error": "the Flint Pickaxe is all but worn out: to be mended, or another brought", "got": got, "gained": gained}
            hits = [k for k in self.seen if match(q["what"], self.blocks.get(k, "")) and max(abs(k[0] - c[0]), abs(k[2] - c[2])) <= q.get("radius", 32)]
            if not hits:
                why = f" that could be got ({picked} could not: the block changed under the dig)" if picked else ""
                return {"ok": False, "error": f"no more {q['what']} has been seen within {q.get('radius', 32)} blocks{why}", "got": got, "broken": got, "gained": gained}
            at = min(hits, key=lambda k: abs(k[0] - a["pos"][0]) + abs(k[2] - a["pos"][2]))
            a["doing"] = f"breaking at {at} ({got} of {q['count']})"
            await self.walk(a, at)
            await self.spend(1)
            if at in self.blocks:
                kind = self.blocks.pop(at)
                if kind == "Natura:N Crops@8":  # (Cotton: picked, it stays and is no block of its own.)
                    self.blocks[at], kind = "Natura:N Crops@6", "Natura:barleyFood@3"
                    if not q.get("want"):
                        picked, got = picked + 1, got - 1  # (Counted in blocks broken, it is none.)
                else:
                    self.seen.discard(at)
                    self.use_pick(a, gained)
                a["carries"][kind] = a["carries"].get(kind, 0) + 1
                gained[kind] = gained.get(kind, 0) + 1
                got += 1
        return {"got": got, "gained": gained}

    def use_pick(self, a, gained=None):
        """A Tinkers' pickaxe that is carried learns by a block, and wears: its number is another then."""
        for k in [k for k in a["carries"] if k.startswith("TConstruct:pickaxe@")]:
            self.dug += 1
            self.wear += 1
            del a["carries"][k]
            a["carries"][k := "TConstruct:pickaxe@%d" % (self.wear * 100 // 113)] = 1
            if gained is not None:
                for old in [g for g in gained if g.startswith("TConstruct:pickaxe")]:
                    del gained[old]
                gained[k] = 1

    def mended(self, a):
        """One flint gives the pickaxe that is carried 96 uses back."""
        self.shift(a["carries"], {}, "minecraft:flint", 1)
        for k in [k for k in a["carries"] if k.startswith("TConstruct:pickaxe@")]:
            del a["carries"][k]
        self.wear = max(0, self.wear - 96)
        a["carries"][k := "TConstruct:pickaxe@%d" % (self.wear * 100 // 113)] = 1
        return {k: 1}

    async def do_mend(self, a, q):
        if not self.mends:
            return {"ok": False, "error": "the Flint Pickaxe would not go into the Tool Station"}
        if self.station:
            return {"ok": False, "error": "the Tool Station has a thing lying in it (another's work: left as it is)"}
        for k in [k for k in a["carries"] if k.startswith("TConstruct:pickaxe@")][:1]:
            self.station.update(self.shift(a["carries"], {}, k, 1))
        await self.spend(0.5)
        if not any(k.startswith("TConstruct:pickaxe@") for k in self.station):
            return {"ok": False, "error": "the flint does not mend the Flint Pickaxe"}
        a["carries"].update(self.station)
        self.station.clear()
        self.mended(a)
        return {"mended": [{"id": "TConstruct:pickaxe", "left": 113 - self.wear}]}

    async def do_break(self, a, q):
        at = tuple(q["at"])
        if at not in self.blocks or self.wear >= 113:
            return {"ok": False, "error": f"nothing to break at {at}"}
        if any(all(h[i] <= at[i] <= h[i + 3] for i in range(3)) for h in self.homes):
            return {"ok": False, "error": f"the block at {at} is part of the agents' own home"}
        kind = self.blocks.pop(at)
        # (Whoever walks by takes up what drops, if 'thief' says so.)
        to = self.agents[self.thief]["carries"] if self.thief else a["carries"]
        to[kind] = to.get(kind, 0) + 1
        self.use_pick(a)
        return {}

    async def do_explore(self, a, q):
        for at in [[128, 64, 0], [300, 64, 290]]:
            await self.walk(a, at)
            self.seen |= {k for k in self.blocks if max(abs(k[0] - a["pos"][0]), abs(k[2] - a["pos"][2])) <= 96}
            hits = self.found(a, q["what"], 96)
            if hits:
                return {"count": len(hits), "nearest": hits[:8]}
        return {"ok": False, "error": f"no {q['what']} found within {q.get('far', 512)} blocks of 0 0", "count": 0, "nearest": []}

    def found(self, a, what, radius):
        hits = [{"at": list(k), "id": self.blocks[k].split("@")[0], "meta": int(self.blocks[k].split("@")[1]), "distance": abs(k[0] - a["pos"][0]) + abs(k[2] - a["pos"][2])}
                for k in self.seen if k in self.blocks and match(what, self.blocks[k])]
        return sorted((h for h in hits if h["distance"] <= radius * 2), key=lambda h: h["distance"])

    async def do_craft(self, a, q):
        kind = q["what"] if "@" in q["what"] else q["what"] + "@0"
        ways = WAYS.get(kind) or [RECIPES[kind]] if kind in WAYS or kind in RECIPES else []
        if not ways:
            return {"ok": False, "error": f"no crafting recipe makes {q['what']} (see 'recipes' for what does)"}
        makes, needs = next((w for w in ways if all(a["carries"].get(k, 0) >= n * -(-q["count"] // w[0]) for k, n in w[1].items())), ways[0])
        rounds = -(-q["count"] // makes)
        lack = {k: n * rounds - a["carries"].get(k, 0) for k, n in needs.items() if a["carries"].get(k, 0) < n * rounds}
        if lack:
            return {"ok": False, "error": f"cannot make {q['count']} {q['what']} from what is carried: missing " + ", ".join(f"{n} Some Thing [{k}]" for k, n in lack.items())}
        await self.spend(1)
        for k, n in needs.items():
            self.shift(a["carries"], {}, k, n * rounds)
        a["carries"][kind] = a["carries"].get(kind, 0) + makes * rounds
        return {"made": makes * rounds, "gained": {kind: makes * rounds}}

    async def do_fetch(self, a, q):
        await self.walk(a, [0, 64, 0])
        got, short = {}, []
        for t in q["take"]:
            m = self.shift(self.chest, a["carries"], t["what"], t["count"])
            got.update(m)
            if sum(m.values()) < t["count"]:
                short.append(f"got {sum(m.values())} of {t['count']} {t['what']}")
        await self.spend(1)
        return {"got": got} if not short else {"ok": False, "error": "the chests about hold no more: " + "; ".join(short), "got": got}

    async def do_stow(self, a, q):
        await self.walk(a, [0, 64, 0])
        what = q.get("what") or list(a["carries"])
        put = {}
        for w in [what] if isinstance(what, str) else what:
            if not (q.get("except") and match(q["except"], w)):
                put.update(self.shift(a["carries"], self.chest, w, 1 << 30))
        await self.spend(1)
        return {"put": put}

    async def do_smelt(self, a, q):
        if "what" not in q:
            await self.walk(a, [2, 64, 0])
            done = min(self.has(self.furnace, "minecraft:stone"), int((asyncio.get_running_loop().time() - self.lit) * self.speed / 10))
            took = self.shift(self.furnace, a["carries"], "minecraft:stone", done)
            return {"took": took, **({"burning": 1} if self.has(self.furnace, "minecraft:stone") else {})}
        n = min(q["count"], self.has(a["carries"], q["what"]))
        self.shift(a["carries"], {}, q["what"], n)
        self.shift(a["carries"], {}, q["fuel"], -(-n // 8))
        if q.get("stay"):
            await self.spend(10 * n)
            if self.thief:  # (Another who smelts the same takes half of it out with his.)
                self.chest["minecraft:stone@0"] = self.chest.get("minecraft:stone@0", 0) + n // 2
                n -= n // 2
                a["carries"]["minecraft:stone@0"] = a["carries"].get("minecraft:stone@0", 0) + n
                return {"loaded": q["count"], "furnaces": 1, "took": {"minecraft:stone@0": n}}
            a["carries"]["minecraft:stone@0"] = a["carries"].get("minecraft:stone@0", 0) + n
            return {"loaded": n, "furnaces": 1, "took": {"minecraft:stone@0": n}}
        self.furnace["minecraft:stone@0"], self.lit = n, asyncio.get_running_loop().time()
        return {"loaded": n, "furnaces": 1, "took": {}, "burning": 1}

    async def do_place(self, a, q):
        at = tuple(q["at"])
        if at in self.shut:
            return {"ok": False, "error": f"the block did not go down at {at} (something in the way, or the place is protected)"}
        if self.has(a["carries"], q["what"]) < 1:
            return {"ok": False, "error": f"no {q['what']} is carried"}
        if at in self.blocks:
            return {"ok": False, "error": f"there is {self.blocks[at]} at {at} already"}
        await self.walk(a, at)
        self.blocks[at] = next(iter(self.shift(a["carries"], {}, q["what"], 1)))
        self.seen.add(at)
        return {"placed": q["what"]}

    async def do_hold(self, a, q):
        await self.spend(q.get("ticks", 20) / 20)
        return {}

    async def do_eat(self, a, q):
        ate = self.shift(a["carries"], {}, "any:food", 1)
        a["food"] = 20
        return {"ate": ate}

    async def do_use(self, a, q):
        await self.walk(a, q["at"])
        gained, lost, t = {}, {}, self.table
        if q["at"] == [6, 65, 0]:
            if "cast@0" in t["on"] and self.molten and self.molten[0] == ["iron.molten", 288]:
                self.molten.clear()
                t["metal"] = 288
                asyncio.get_running_loop().call_later(5 / self.speed, lambda: t.update(metal=None, on=["cast@0", "head@0"]))
        elif q["at"] == [6, 64, 0] and not t["metal"]:
            if t["on"]:
                gained[k := t["on"].pop()] = 1
                a["carries"][k] = a["carries"].get(k, 0) + 1
            elif q.get("with") not in (None, "hand"):
                lost = self.shift(a["carries"], {}, q["with"], 1)
                t["on"] += lost
        return {"times": 1, "gained": gained, "lost": lost}

    async def do_tend(self, a, q):
        await self.walk(a, q["at"])
        took, put = {}, {}
        if self.blocks.get(tuple(q["at"])) == "TConstruct:ToolStationBlock@0":
            # (What lies in it anybody can take, also while another is at it.)
            if q.get("take"):
                took, self.station = dict(self.station), {}
            for p in q.get("put", ()):
                put.update(self.shift(a["carries"], self.station, p["what"], p["count"]))
            if put:
                await self.spend(0.5)
                if {"TConstruct:pickaxeHead@3", "minecraft:stick@0", "TConstruct:binding@0"} == set(self.station):
                    self.station.clear()
                    took = {"TConstruct:pickaxe@0": 1}
                elif "minecraft:flint@0" in self.station and any(k.startswith("TConstruct:pickaxe@") for k in self.station):
                    for k in list(self.station):
                        self.shift(self.station, a["carries"], k, 1)
                    return {"took": self.mended(a), "put": put, "holds": []}
            for k, n in took.items():
                a["carries"][k] = a["carries"].get(k, 0) + n
            return {"took": took, "put": put, "holds": []}
        for k in q.get("take", []):
            took.update(self.shift(self.smeltery, a["carries"], k, 1 << 30))
        for p in q.get("put", []):
            for k, n in self.shift(a["carries"], self.smeltery, p["what"], p["count"]).items():
                put[k] = put.get(k, 0) + n
        if put and self.fuel:
            async def melt():
                await self.spend(10)
                was = sum(n for f, n in self.molten if f == "iron.molten")
                self.molten[:] = [m for m in self.molten if m[0] != "iron.molten"] + [["iron.molten", was + 144 * sum(self.smeltery.values())]]
                self.smeltery.clear()
            self.melting = asyncio.create_task(melt())
        return {"took": took, "put": put, "holds": [{"id": k.split("@")[0], "meta": int(k.split("@")[1]), "count": 1, "slot": i}
                                                    for i, k in enumerate(k for k, n in self.smeltery.items() for _ in range(n))]}

    # ---- orders over at once

    def at_once(self, order, q):
        a = self.agents.get(q.get("name"))
        if order == "pulse":
            return {"agents": {n: {"pos": o["pos"], "dimension": 0, "alive": o["health"] > 0, "health": o["health"], "food": o["food"], "task": o["task"] and o["what"],
                                   "doing": o["doing"], "carries": dict(o["carries"]), "free": 36 - len(o["carries"])} for n, o in self.agents.items()}}
        if order == "next":
            busy = {n: o["what"] for n, o in self.agents.items() if o["task"]}
            return {"seq": 0, "ended": [], "busy": busy, "idle": [n for n in self.agents if n not in busy]}
        if order == "spawn":
            self.spawn(q["name"])
            return {}
        if order == "jobs":
            return {"jobs": [dict(j) for j in self.jobs.values() if q.get("status") in (None, j["status"])]}
        if order == "job":
            j = self.jobs.get(q.get("id"))
            if q.get("id") and not j:
                return {"ok": False, "error": f"no job {q['id']}"}
            if j and q.get("expect") and j["status"] != q["expect"]:
                return {"ok": False, "error": f"job {j['id']} is {j['status']}, not {q['expect']}", "kind": "expect"}
            if not j:
                if not q.get("goal"):
                    return {"ok": False, "error": "goal: what the job is to bring about"}
                self.last += 1
                j = self.jobs[f"j{self.last}"] = {"id": f"j{self.last}", "status": "open"}
            if q.get("status", j["status"]) != j["status"]:
                j.pop("note", None)
            j.update({k: q[k] for k in "goal done items area at dimension who status note routine args team data".split() if q.get(k) is not None})
            if q.get("who") and not q.get("status") and j["status"] == "open":
                j["status"] = "taken"
            if j["status"] == "open":
                j.pop("who", None)
            self.tell({"event": "job", "job": j["id"], "status": j["status"], "who": j.get("who"), "team": j.get("team")})
            return {"job": dict(j)}
        if a is None:
            return {"ok": False, "error": f"no agent named {q.get('name')}"}
        if order == "state":
            return {"name": a["name"], "pos": a["pos"], "health": a["health"], "food": a["food"],
                    "inventory": [{"id": "TConstruct:pickaxe", "meta": 0, "count": 1, "slot": 0, "tool": {"HarvestLevel": int(self.dug >= self.learns), "TotalDurability": 113, "Damage": self.wear}}] if self.has(a["carries"], "TConstruct:pickaxe") else []}
        if order == "stop":
            if a["task"]:
                a["task"].cancel("stopped")
            return {}
        if order == "respawn":
            if a["health"] > 0:
                return {"ok": False, "error": "not dead"}
            a["health"], a["food"], a["carries"] = 20.0, 20, {}
            return {}
        if order in ("close", "look", "equip", "pin"):
            return {}
        if order == "base":
            return {"built": [], "homes": self.homes}
        if order == "block":
            k = self.blocks.get(tuple(q["at"]))
            at = q["at"]
            if at == [8, 65, 0]:
                return {"seen": True, "id": "TConstruct:Smeltery", "meta": 0, "air": False, "keeps": {
                    "ValidStructure": 1, "CurrentLiquid": sum(n for _, n in self.molten), "MaxLiquid": 4320, "UseTime": 80 if self.smeltery and self.fuel else 0}}
            if at == [9, 65, 0]:
                return {"seen": True, "id": "TConstruct:LavaTank", "meta": 0, "air": False, "tanks": [{"fluid": "lava", "amount": 4000 * self.fuel, "capacity": 4000}]}
            if at == [6, 65, 0]:
                return {"seen": True, "id": "TConstruct:SearedBlock", "meta": 1, "air": False}
            if at == [7, 65, 0]:
                return {"seen": True, "id": "TConstruct:Smeltery", "meta": 1, "air": False, "tile": "tconstruct.smeltery.logic.SmelteryDrainLogic",
                        "tanks": [{"fluid": f, "amount": n, "capacity": n} for f, n in self.molten] + [{"fluid": None, "amount": 0, "capacity": 9000}]}
            if at == [6, 64, 0]:
                n = self.table["metal"]
                return {"seen": True, "id": "TConstruct:SearedBlock", "meta": 0, "air": False, "tanks": [{"fluid": "iron.molten" if n else None, "amount": n or 0, "capacity": 288}]}
            if at == [9, 64, 9]:
                # (A steam machine, its boilers at work. The mod gives GregTech's count, of two litres each.)
                self.steam = min(16000, self.steam + self.boils)
                if max(abs(a["pos"][0] - at[0]), abs(a["pos"][2] - at[2])) > 5:
                    return {"seen": True, "id": "gregtech:gt.blockmachines", "meta": 118, "air": False, "inSight": False}
                return {"seen": True, "id": "gregtech:gt.blockmachines", "meta": 118, "air": False, "gregtech": {"isActive": False, "getStoredSteam": self.steam, "getSteamCapacity": 16000}}
            if at == [2, 64, 0]:
                return {"seen": True, "id": "minecraft:lit_furnace", "meta": 2, "air": False}
            return {"seen": True, "id": k.split("@")[0] if k else "minecraft:air", "meta": int(k.split("@")[1]) if k else 0, "air": not k}
        if order == "find":
            h = self.found(a, q["what"], q.get("radius") or 32)
            return {"count": len(h), "nearest": h[:q.get("limit") or 16]}
        if order == "ground":
            n = 2 * q.get("radius", 8) + 1  # (Flat all over: the blocks here stand on it, and none is told of.)
            return {"west": q["at"][0] - n // 2, "north": q["at"][-1] - n // 2, "low": 63, "high": 63, "rows": ["0" * n] * n}
        if order == "count":
            r = {"carried": {w: self.has(a["carries"], w) for w in q["what"]}}
            if q.get("store"):
                r |= {"stored": {w: self.has(self.chest, w) for w in q["what"]}, "chests": 1, "unopened": 0, "freeSlots": 20}
            return r
        if order == "recipes" and "of" in q:
            return {"crafting": [], "machines": [{"machine": "smeltery", "makes": ["144 mB iron.molten"], "takes": ["1 Iron Ingot [minecraft:iron_ingot@0]"]}] if "iron" in q["of"] else []}
        if order == "recipes" and self.deaf:
            return {"ok": False, "error": "no answer in 30 s"}
        if order == "recipes":
            kind = q["what"] if "@" in q["what"] else q["what"] + "@0"
            ways = WAYS.get(kind) or [RECIPES[k] for k in (kind,) if k in RECIPES]
            return {"crafting": [{"makes": {"count": r[0]}, "takes": [f"Some Thing [{k}]" for k, n in r[1].items() for _ in range(n)]} for r in ways]}
        return None

    async def order(self, order, q):
        self.log.append((order, q))
        do = getattr(self, "do_" + order, None)
        if not do:
            r = self.at_once(order, q)
            return {"ok": True, **r} if r is not None else {"ok": False, "error": f"no such order: {order}"}
        a = self.agents.get(q.get("name"))
        if not a:
            return {"ok": False, "error": f"no agent named {q.get('name')}"}
        if a["health"] <= 0:
            return {"ok": False, "error": "dead (respawn first)"}
        if a["task"]:
            return {"ok": False, "error": f"busy: {a['what']} (stop it first)"}
        a["what"], a["doing"] = order, None
        a["task"] = t = asyncio.ensure_future(do(a, q))
        try:
            return {"ok": True, **await t}
        except asyncio.CancelledError as e:
            return {"ok": False, "error": str(e.args[0] if e.args else "stopped")}
        finally:
            a["task"] = a["doing"] = None

    # ---- the line

    async def serve(self, port):
        async def one(o, w):
            w.write((json.dumps({"id": o.get("id"), "answer": await self.order(o["order"], o.get("args", {}))}) + "\n").encode())

        async def caller(r, w):
            try:
                if "hello" not in json.loads(await r.readline()):
                    return
                w.write(b'{"hello": 1, "version": "a stand-in"}\n')
                self.callers.add(w)
                while raw := await r.readline():
                    asyncio.create_task(one(json.loads(raw), w))
            except (OSError, ValueError):
                pass
            finally:
                self.callers.discard(w)
                w.close()

        return await asyncio.start_server(caller, "127.0.0.1", port + 1000, limit=1 << 22)


async def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 25700
    w = World(float(sys.argv[2]) if len(sys.argv) > 2 else 10)
    for n in ("Ada", "Bram", "Cleo"):
        w.spawn(n)
    s = await w.serve(port)
    print(f"the stand-in is on 127.0.0.1:{port + 1000}", flush=True)
    await s.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
