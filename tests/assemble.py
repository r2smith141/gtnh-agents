#!/usr/bin/env python3
"""Tested modules built by several bodies in a made-up world, with no server: the planner (modules/build.py), the scheduler,
the runner and the routines `assemble` and `look_over` are the real ones; the game is not. It knows the rules read from
GT5-Unofficial 5.09.54.265: a machine turns to whoever puts it down, a pipe takes hold of what it is put against, a tool
means the side its click points to. What passes here is not shown to work in the game: tests/assemble_live.py is for that.

    tests/assemble.py [module ...]     (all of them unless given, each all four ways round; some minutes on four processors)
    tests/assemble.py -n 20 [module ...]    the same so many times over: who meets whom is chance, and one pass can miss a fault
"""
import asyncio
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "modules"), str(ROOT / "scripts"), str(ROOT / "tests")]
import build  # noqa: E402
import fakemod  # noqa: E402
import modules as lib  # noqa: E402
import same_server  # noqa: E402
from gtnh.body import Body  # noqa: E402
from gtnh.runner import Runner  # noqa: E402
from routines.assemble import get_out  # noqa: E402
from scheduler.dispatch import Scheduler  # noqa: E402
from scheduler.world import World as Kept  # noqa: E402

failed = []
PORT = 25730
NAMES = ["Ada", "Bram", "Cleo", "Dov", "Eva", "Finn"]
F = [(0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1), (-1, 0, 0), (1, 0, 0)]      # by the game's number of a side
GT, FILL = "gregtech:gt.blockmachines", "minecraft:dirt"
CHEST = (92, 64, 200)
AT = (100, 64, 200)


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"   got: {str(got)[:900]}"), flush=True)
    if not ok:
        failed.append(what)


def add(a, f):
    return tuple(x + y for x, y in zip(a, F[f]))


class Field(fakemod.World):
    """Level ground with its top at y 63, and what the bodies put on it."""

    def __init__(self, speed):
        super().__init__(speed)
        self.cells, self.chest, self.at_once_most, self.old = {}, {}, 0, False
        self.cells[CHEST] = {"id": "minecraft:chest", "meta": 3}
        self.bad, self.used, self.dark, self.under = [], [], set(), {}
        self.closed = set()                          # what may be broken by who is walled in
        self.barred, self.short = 0, False           # so many ways to the chests are refused; who goes to a block stays where he is

    def spawn(self, name):
        super().spawn(name)
        self.agents[name]["cell"] = (94, 64, 196 + len(self.agents))
        self.agents[name]["pos"] = [c + .5 for c in self.agents[name]["cell"]]

    # ---- the world

    def solid(self, c):
        return c[1] < 64 or c in self.cells

    def floor(self, c):
        b = self.cells.get(c)
        return c[1] < 64 or bool(b) and (b["id"] == FILL or b["id"].split(":")[1].startswith(("cobble", "stone", "gt.blockcasings")))

    def stand(self, c, me=None):
        up = (c[0], c[1] + 1, c[2])
        return not self.solid(c) and not self.solid(up) and self.floor((c[0], c[1] - 1, c[2])) and not any(a["cell"] in (c, up) for a in self.agents.values() if a is not me)

    def way(self, a, met):
        """On foot to a cell that will do: up one, down three."""
        seen, todo = {a["cell"]}, [a["cell"]]
        for c in todo:
            if met(c):
                return c
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                for up in (0, 1, -1, -2, -3):
                    n = (c[0] + dx, c[1] + up, c[2] + dz)
                    if n not in seen and 89 < n[0] < 145 and 185 < n[2] < 245 and self.stand(n, a) and not (up > 0 and self.solid((c[0], c[1] + 2, c[2]))) \
                            and not any(self.solid((n[0], y, n[2])) for y in range(n[1], c[1] + 2)):
                        seen.add(n)
                        todo.append(n)
        return None

    async def go(self, a, c):
        d = math.dist(a["cell"], c)
        a["cell"], a["pos"] = c, [c[0] + .5, float(c[1]), c[2] + .5]
        await self.spend(d / 4.3)

    @staticmethod
    def eye(a):
        x, y, z = a["cell"]
        return x + .5, y + 1.62, z + .5

    def ray(self, a, to, at, reach=4.5):
        """The side of the block at `at` that a look at a point falls on first, if nothing is before it."""
        hit = build.cast(self.eye(a), to, reach, lambda c: c != at and self.solid(c), at, build.FULL)
        return hit and build.ORD[hit[0]]

    def face(self, a, at, side=None):
        """The side seen, and where: any, or the one asked for."""
        for f in range(6) if side is None else [side]:
            for u in (.5, .15, .85):
                for v in (.5, .15, .85):
                    p, k = [], iter((u, v))
                    for i in range(3):
                        p.append(at[i] + (max(F[f][i], 0) if F[f][i] else next(k)))
                    if self.ray(a, p, at) == f:
                        return f, p
        return None

    def raise_to(self, a, c):
        """A pillar of earth carried, under the feet."""
        y = c[1]
        while not self.solid((c[0], y - 1, c[2])):
            y -= 1
        foot, high = (c[0], y, c[2]), c[1] - y
        if not self.floor((c[0], y - 1, c[2])) or self.has(a["carries"], FILL) < high or any(self.solid((c[0], k, c[2])) for k in range(y, c[1] + 2)):
            return None
        return self.way(a, lambda n: n == foot) and [(c[0], k, c[2]) for k in range(y, c[1])]

    # ---- orders

    async def do_goto(self, a, q):
        if self.barred and not any(j["routine"] == "assemble" and j["status"] == "open" for j in self.jobs.values() if j.get("routine")) and q.get("to") and math.dist(q["to"][::len(q["to"]) - 1], CHEST[::2]) < 1:
            self.barred -= 1
            return {"ok": False, "error": f"no way to {q['to']}"}
        if q.get("block") and self.short:
            return {"arrived": True}
        if q.get("block"):
            at = tuple(q["block"])

            def near(c):
                if math.dist((c[0] + .5, c[1] + 1.6, c[2] + .5), [v + .5 for v in at]) > 5:
                    return False
                was, a["cell"] = a["cell"], c
                try:
                    return self.face(a, at) is not None
                finally:
                    a["cell"] = was
            c = self.way(a, near)
        else:
            to, far = tuple(math.floor(v) for v in q["to"]), q.get("range") or .75
            c = self.way(a, lambda n: math.dist(n[::2], to) <= far) if len(to) == 2 else self.way(a, (lambda n: n == to) if far < 1 else lambda n: math.dist(n, to) <= far)
            if c is None and far < 1 and not q.get("walk") and (up := self.raise_to(a, to)):
                await self.go(a, up[0])
                self.shift(a["carries"], {}, FILL, len(up))
                self.cells.update({u: {"id": FILL, "meta": 0} for u in up})
                await self.go(a, to)
                return {"arrived": True}
        if c is None:
            return {"ok": False, "error": f"no way to {q.get('block') or q.get('to')}"}
        await self.go(a, c)
        return {"arrived": True}

    def joins(self, at):
        b = self.cells.get(at)
        return b and "mConnections" in b

    def join(self, at, side, on=None):
        """A pipe's hold on what is beside it; another pipe holds back."""
        b, o = self.cells[at], self.cells.get(add(at, side))
        was = b["mConnections"] >> side & 1
        now = (not was) if on is None else on
        if now and (o is None or o["id"] != GT and not o["id"].startswith(("StorageDrawers", "Railcraft:machine", "Forestry:factory", "minecraft:chest", "minecraft:hopper", "minecraft:furnace"))):
            return
        b["mConnections"] = b["mConnections"] & ~(1 << side) | now << side
        if o and "mConnections" in o:
            o["mConnections"] = o["mConnections"] & ~(1 << (side ^ 1)) | now << (side ^ 1)

    async def do_place(self, a, q):
        at, side = tuple(q["at"]), q.get("side")
        if self.has(a["carries"], q["what"]) < 1:
            return {"ok": False, "error": f"no {q['what']} is carried"}
        if at in self.cells:
            return {"ok": False, "error": f"there is {self.cells[at]['id']} at {at} already"}
        up = []
        if q.get("from"):
            c = tuple(q["from"])
            if a["cell"] != c:
                if self.way(a, lambda n: n == c):
                    await self.go(a, c)
                elif up := self.raise_to(a, c):
                    await self.go(a, up[0])
                    self.shift(a["carries"], {}, FILL, len(up))
                    self.cells.update({u: {"id": FILL, "meta": 0} for u in up})
                    await self.go(a, c)
                else:
                    return {"ok": False, "error": f"no way to the cell at {c}"}
        if side is None:
            # (Unless it is said, any face in sight from where a body can go.)
            def near(c):
                was, a["cell"] = a["cell"], c
                try:
                    return at not in (c, add(c, 1)) and any(self.solid(add(at, f)) and math.dist(self.eye(a), at) < 5 and self.face(a, add(at, f), f ^ 1) for f in range(6))
                finally:
                    a["cell"] = was
            if not (c := self.way(a, near)):
                return {"ok": False, "error": f"no way to where a block can be put at {at}"}
            await self.go(a, c)
            side = next(f ^ 1 for f in range(6) if self.solid(add(at, f)) and self.face(a, add(at, f), f ^ 1))
        try:
            n = add(at, side ^ 1)
            if not self.solid(n):
                return {"ok": False, "error": f"there is no block at {n}"}
            seen = self.face(a, n, side)
            if not seen:
                return {"ok": False, "error": f"no face to put a block on at {at} is in sight from {a['cell']}"}
            if any(at in (o["cell"], add(o["cell"], 1)) for o in self.agents.values()):
                return {"ok": False, "error": f"the block did not go down at {at} (something in the way, or the place is protected)"}
            kind = next(iter(self.shift(a["carries"], {}, q["what"], 1)))
            self.cells[at] = self.new(at, kind, side ^ 1, [p - e for p, e in zip(seen[1], self.eye(a))])
            await self.spend(.6)
            return {"placed": q["what"]}
        finally:
            if up:
                for u in up:
                    del self.cells[u]
                a["carries"][FILL + "@0"] = a["carries"].get(FILL + "@0", 0) + len(up)
                await self.go(a, up[0])

    def new(self, at, kind, to, look):
        """What a block is once it is put down against its neighbour on the side `to` by one who looks that way."""
        id, _, meta = kind.partition("@")
        pitch = -math.degrees(math.atan2(look[1], math.hypot(look[0], look[2])))
        level = max(range(2, 6), key=lambda f: -(look[0] * F[f][0] + look[2] * F[f][2]))
        front = 1 if pitch >= 65 else 0 if pitch <= -65 else level
        if id == "minecraft:hopper":
            return {"id": id, "meta": to}
        if id in ("minecraft:chest", "minecraft:furnace", "minecraft:trapped_chest"):
            return {"id": id, "meta": level}
        if kind == build.FAUCET:
            # (It is told the side clicked, and heeds it if that is a wall; else it goes by the look.)
            return {"id": id, "meta": 1, "Direction": to ^ 1 if to > 1 else level}
        if id.startswith("StorageDrawers:"):
            return {"id": id, "meta": 0, "Dir": front, "holds": [None, None], "last": 0}
        if id != GT:
            return {"id": id, "meta": int(meta or 0)}
        k = build.BY_ID.get(kind, {})
        b = {"id": id, "meta": 4, "mID": int(meta)}
        self.cells[at] = b
        if k.get("role") == "pipe":
            b["mConnections"] = 0
            self.join(at, to, True)
            return b
        n = self.cells.get(add(at, to))
        if n and "mConnections" in n:
            self.join(add(at, to), to ^ 1, True)
        if k.get("role") in ("steam_machine", "electric_machine"):
            return {**b, "mMainFacing": front, "mFacing": front ^ 1, "mDisableFilter": 1}
        if k.get("role") == "controller":
            b["wants"] = True
        return {**b, "mFacing": front, "holds": {}}

    async def do_use(self, a, q):
        at, b = tuple(q["at"]), self.cells.get(tuple(q["at"]))
        if not b:
            return {"ok": False, "error": f"there is no block at {at}"}
        kind, toward = q["with"], q.get("toward")
        have = next((k for k in a["carries"] if fakemod.match(kind, k)), None)
        if not have:
            return {"ok": False, "error": f"carries no {kind}"}
        await self.spend(.6)
        side = None
        for f in range(6) if q.get("side") is None else [q["side"]]:
            for p in build.points(list(build.ORD)[f], list(build.ORD)[toward]):
                if self.ray(a, [x + y for x, y in zip(p, at)], at) == f:
                    side = f
        if side is None:
            return {"ok": False, "error": f"no point of {at} that means {toward} is in sight"}
        said = []
        n, lost = int(have.split("@")[1]) if "metatool" in have else None, {}
        self.used.append((a["name"], have, at, toward))
        if n in (16, 17, 26, 27) and "mConnections" in b:
            if (n < 20) != (build.BY_ID[f"{GT}@{b['mID']}"]["net"] not in ("power", "cable")):
                return {"ok": False, "error": "the wrong tool"}
            self.join(at, toward)
        elif n in (16, 17) and "mMainFacing" in b:
            b["mMainFacing" if q.get("sneak") else "mFacing"] = toward
        elif n in (16, 17) and "mFacing" in b:
            b["mFacing"] = toward
        elif n in (22, 23) and q.get("sneak") and side in b.get("covers", {}):
            b.setdefault("clicks", {}).setdefault(side, 0)
            b["clicks"][side] += 1
            said = ["Export, Conditional"]
        elif n in (22, 23) and q.get("sneak") and side in (b["mMainFacing"], b["mFacing"]):
            b["mDisableFilter"] ^= 1
        elif "Dir" in b and side == b["Dir"]:
            now, slot = asyncio.get_running_loop().time() * self.speed * 20, 0 if toward == 1 else 1
            if b["holds"][slot] is None and now - b["last"] >= 10:
                b["holds"][slot], lost = have, self.shift(a["carries"], {}, have, 1)
            b["last"] = now
        elif b.get("mID") == 90 and side == b["mFacing"]:
            b["taped"], lost = True, self.shift(a["carries"], {}, have, 1)
        elif have.endswith("@32610") and side == toward and q.get("sneak") and "mFacing" in b:
            b.setdefault("covers", {})[toward], lost = have, self.shift(a["carries"], {}, have, 1)
        else:
            self.bad.append((have, at, toward))
        if n and not n % 2:                                                                  # (Worn from the first use.)
            self.shift(a["carries"], a["carries"], have, 0)
            a["carries"].pop(have)
            a["carries"][have.replace(f"@{n}", f"@{n + 1}")] = 1
        return {"times": 1, "gained": {}, "lost": lost, **({"told": said} if said else {}), **({} if self.old else {"side": side, "toward": toward})}

    async def do_tend(self, a, q):
        b, put = self.cells[tuple(q["at"])], {}
        for p in q.get("put", ()):
            if p.get("slot") not in b["holds"]:
                moved = self.shift(a["carries"], {}, p["what"], p["count"])
                put.update(moved)
                b["holds"][p.get("slot")] = next(iter(moved), None)
        await self.spend(1)
        return {"took": {}, "put": put, "holds": [{"slot": s} for s in b["holds"]]}

    async def do_break(self, a, q):
        at = tuple(q["at"])
        if q.get("built") and at in self.closed:
            b = self.cells.pop(at)
            if not q.get("anyhow"):
                self.cells[at] = b
                return {"ok": False, "error": "nothing carried would get its drops"}
            return {}
        if self.cells.get(at, {}).get("id") != FILL:
            self.bad.append(("broke", at))
            return {"ok": False, "error": "it is left standing"}
        del self.cells[at]
        for o in self.agents.values():
            if o["cell"] == add(at, 1):
                o["cell"], o["pos"] = at, [at[0] + .5, float(at[1]), at[2] + .5]
        a["carries"][FILL + "@0"] = a["carries"].get(FILL + "@0", 0) + 1
        await self.spend(.8)
        return {}

    async def walk(self, a, to):
        """(Of the stand-in's own orders only those at the chest are used here.)"""
        c = self.way(a, lambda n: math.dist(n, CHEST) < 4)
        if c is None:
            raise asyncio.CancelledError("no way to the chests")
        await self.go(a, c)

    def whole(self, at):
        """Whether a controller finds its walls about it, by the facts' own drawing."""
        b = self.cells[at]
        k = build.BY_ID[f"{GT}@{b['mID']}"]
        cy, cz, cx = next((y, z, x) for y, l in enumerate(k["structure"]) for z, r in enumerate(l) for x, c in enumerate(r) if c == "C")
        back = F[b["mFacing"] ^ 1]
        for y, l in enumerate(k["structure"]):
            for z, r in enumerate(l):
                for x, c in enumerate(r):
                    p = tuple(at[i] + back[i] * (z - cz) + (-back[2], 0, back[0])[i] * (x - cx) + (y - cy if i == 1 else 0) for i in range(3))
                    o = self.cells.get(p)
                    kind = o and (f"{GT}@{o['mID']}" if "mID" in o else f"{o['id']}@{o['meta']}")
                    if c != "C" and kind not in ([lib.KINDS[w]["id"] for w in k["walls"][c]] if c in k["walls"] else [None]):
                        return False
        return True

    def at_once(self, order, q):
        if order == "agents":
            return {"agents": [{"name": n, "alive": True, "task": a["task"] and a["what"], "inventory": [
                {"slot": i, "id": k.split("@")[0], "meta": int((k + "@0").split("@")[1]), "count": c, **({"tool": {}} if "metatool" in k else {})} for i, (k, c) in enumerate(a["carries"].items())]} for n, a in self.agents.items()]}
        if order == "store":
            return {"holds": dict(self.chest)}
        if order == "base":
            return {"built": []}
        if order == "time":
            return {"tick": int(asyncio.get_running_loop().time() * 20 * self.speed), "ticksPerSecond": 20 * self.speed, "now": "usual"}
        if order in ("items", "recipes"):
            return {"items": [], "crafting": []}
        if order == "region":
            b = q["box"]
            kinds, cells = ["air", "minecraft:dirt@0"], []
            for x in range(b[0], b[3] + 1):
                for z in range(b[2], b[5] + 1):
                    for y in range(b[1], b[4] + 1):
                        c = self.cells.get((x, y, z))
                        k = "unseen" if (x, y, z) in self.dark else f"{c['id']}@{c['meta']}" if c else self.under.get((x, y, z), kinds[y < 64])
                        if k not in kinds:
                            kinds.append(k)
                        cells.append(kinds.index(k))
            return {"box": b, "kinds": kinds, "cells": cells}
        if order == "job" and (len(json.dumps(q.get("args") or {})) > 20000 or len(json.dumps(q.get("data") or {})) > 2000 or len(q.get("note") or "") > 300 or len(q.get("items") or "") > 300):
            return {"ok": False, "error": "too long"}
        if order == "block":
            at = tuple(q["at"])
            b, a = self.cells.get(at), self.agents[q["name"]]
            out = {"seen": True, "id": b["id"] if b else "minecraft:dirt" if at[1] < 64 else "minecraft:air", "meta": b["meta"] if b else 0, "air": not self.solid(at)}
            if not b:
                return out
            if math.dist(self.eye(a), at) > 40 or not self.face_far(a, at):
                return {**out, "inSight": False}
            keeps = {k: v for k, v in b.items() if k.startswith("m") and k != "meta" or k in ("Dir", "Direction")}
            return {**out, "hardness": 1, "keeps": keeps, **({"gregtech": {"mMachine": self.whole(at), "isAllowedToWork": self.repaired(at)}} if b.get("wants") else {})}
        a = super().at_once(order, q)
        if order == "job" and a.get("ok") is not False:
            self.jobs[a["job"]["id"]]["updated"] = a["job"]["updated"] = time.time() * 1000
        return a

    def repaired(self, at):
        return "maintenance" not in build.BY_ID[f"{GT}@{self.cells[at]['mID']}"].get("hatches", []) or any(c.get("taped") for c in self.cells.values())

    def face_far(self, a, at):
        for f in range(6):
            p = [at[i] + .5 + F[f][i] * .5 for i in range(3)]
            if self.ray(a, p, at, 48) == f:
                return True
        return False

    async def order(self, order, q):
        self.at_once_most = max(self.at_once_most, len({j.get("who") for j in self.jobs.values() if j["status"] == "taken" and j.get("routine") == "assemble"}))
        return await super().order(order, q)


def right(world, module, at, south):
    """What stands, held against the lab's own orders, turned here and by this file's own reckoning."""
    turns = ["south", "west", "north", "east"].index(south)
    w, _, d = (module.wide(), 0, 16) if isinstance(module, lib.Base) else module.size
    way = lambda s: s if s in ("up", "down") else ["north", "east", "south", "west"][(["north", "east", "south", "west"].index(s) + turns) % 4]
    num = {"down": 0, "up": 1, "north": 2, "south": 3, "west": 4, "east": 5}

    def cell(c):
        x, y, z = c
        x, z = [(x, z), (d - 1 - z, x), (w - 1 - x, d - 1 - z), (z, w - 1 - x)][turns]
        return x + at[0], y + at[1], z + at[2]
    wrong, cells = [], set()
    orders = [o for o in module.orders([0, 0, 0]) if "place" in o]
    for o in orders:
        c = cell(o["at"])
        cells.add(c)
        b = world.cells.get(c)
        if not b or f"{b['id']}@{b.get('mID', b['meta'])}" != o["place"] and ("@" in o["place"] or b["id"] != o["place"]):
            wrong.append((c, o["place"], b))
        elif "connect" in o:
            # (An end that waits for a line has nothing to hold to yet.)
            want = sum(1 << num[way(s)] for s in o["connect"] if add(c, num[way(s)]) in world.cells)
            if b["mConnections"] != want:
                wrong.append((c, "holds", want, b["mConnections"]))
        elif "output" in o and (b["mMainFacing"], b["mFacing"]) != (num[way(o["facing"])], num[way(o["output"])]) or "facing" in o and "output" not in o and b["mFacing"] != num[way(o["facing"])]:
            wrong.append((c, o, b))
        elif "side" in o and b.get("Direction") != num[way(o["side"])]:
            wrong.append((c, o, b))
        elif "meta" in o and not o["place"].startswith("StorageDrawers") and b["meta"] != num[way(list(num)[o["meta"]])]:
            wrong.append((c, o, b))
    for s in module.orders([0, 0, 0]):
        b = world.cells.get(cell(s["at"])) or {} if "at" in s else {}
        held = b.get("holds") or []
        if "put" in s and not any(h and fakemod.match(s["put"], h) for h in (held.values() if isinstance(held, dict) else held)):
            wrong.append((s, b))
        if "use" in s and "metatool" in s["use"] and num[way(s["side"])] in b.get("covers", {}):
            if b.get("clicks", {}).get(num[way(s["side"])], 0) != sum(o == s for o in module.orders([0, 0, 0])):
                wrong.append((s, "clicked", b.get("clicks")))
        elif "use" in s and (b.get("mDisableFilter", 1) if "metatool" in s["use"] else num[way(s["side"])] not in b.get("covers", {})):
            wrong.append((s, "filter"))
    for c, b in world.cells.items():
        if c not in cells and c != CHEST and build.BY_ID.get(f"{b['id']}@{b['meta']}", {}).get("role") != "casing":
            wrong.append((c, "left there", b))
        if b.get("wants") and not (world.whole(c) and world.repaired(c)):
            wrong.append((c, "not whole", b))
    return wrong


class Game:
    """One world with its runner and scheduler, and a planner's hand on build.py."""

    def __init__(self, port, speed=60):
        self.port, self.world = port, Field(speed)

    async def __aenter__(self):
        for n in NAMES:
            self.world.spawn(n)
        self.loop = asyncio.get_running_loop()
        self.server = await self.world.serve(self.port)
        self.runner = Runner(self.port)
        self.runner.LOOK, ready = 0.2, asyncio.Event()
        self.serving = asyncio.create_task(self.runner.serve(ready))
        await ready.wait()
        while not self.runner.line:
            await asyncio.sleep(.02)
        self.dir = tempfile.TemporaryDirectory()
        kept = Kept(self.dir.name)
        kept.change(lambda c: c.update(base=list(CHEST), levels={}))
        mod = lambda order, timeout=0, **q: asyncio.run_coroutine_threadsafe(self.world.order(order, q), self.loop).result(30)
        self.sched = Scheduler(mod, kept, runner=build_runner(self.port), log=lambda *a: None)
        self.crew = build.Crew(self.sched, self.sched.runner)
        return self

    async def __aexit__(self, *_):
        if self.sched.runner.sock:
            self.sched.runner.sock.close()
        self.serving.cancel()
        await asyncio.gather(self.serving, return_exceptions=True)
        self.server.close()
        self.dir.cleanup()

    async def tell(self, name, command="post", south="south", **more):
        a = type("A", (), {**dict(command=command, module=name, at=list(AT), south=south, only=None, hands=6, tools=2, urgency=0, untested=True, anyway=False, held=[]), **more})
        self.site = build.Site(build.read(name), AT, south)
        return await asyncio.to_thread(lambda: list(build.run(a, self.site, self.crew, self.sched.mod)))

    async def runs(self):
        """What the runner tells of its runs."""
        return (await asyncio.to_thread(self.sched.runner.order, "runs")).get("runs", ())

    def deliver(self):
        """What the materials' goal asks for, as production would bring it: no more than that, once."""
        for j in self.world.jobs.values():
            if (j.get("data") or {}).get("part") == "materials" and j["status"] == "open" and not j["data"].get("came"):
                j["data"]["came"] = True
                for k, n in j["data"]["needs"].items():
                    k = k if "@" in k else k + "@0"
                    self.world.chest[k] = self.world.chest.get(k, 0) + n
            elif j["status"] in ("open", "blocked") and (j.get("data") or {}).get("step", "").startswith("gather:") and list(j["data"].get("makes") or ()) == [FILL + "@0"]:
                # (Read at the moment that a body has its hands in the chests, they seem to hold too little, and the scheduler
                # sends for a few of earth more. This world has none to be dug: they are brought.)
                j["status"] = "done"
                self.world.chest[FILL + "@0"] = self.world.chest.get(FILL + "@0", 0) + j["data"]["makes"][FILL + "@0"]

    async def work(self, seconds=60):
        """The scheduler's rounds till nothing of it is open or under way."""
        end = self.loop.time() + seconds
        while self.loop.time() < end:
            self.deliver()
            await asyncio.to_thread(self.sched.tick)
            mine = [j for j in self.world.jobs.values() if j["status"] in ("open", "taken")]
            if not mine or not any(j["status"] == "taken" for j in mine) and any(j["status"] == "blocked" for j in self.world.jobs.values()):
                break
            await asyncio.sleep(.03)
        return [(j["id"], j["goal"], j["status"], j.get("note")) for j in self.world.jobs.values() if j["status"] not in ("done", "dropped")]


def build_runner(port):
    from scheduler.world import Runner as Asked
    return Asked(port + 2000)


async def whole(name, south, port):
    async with Game(port) as g:
        await g.tell(name, south=south)
        left = await g.work()
        wrong = right(g.world, g.site.module, AT, south)
        parts = sum(j.get("routine") == "assemble" for j in g.world.jobs.values())
        check(f"{name}, its south to the {south}: {parts} jobs, up to {g.world.at_once_most} bodies at once", not left and not wrong and not g.world.bad, (left, wrong[:3], g.world.bad[:3]))
        looks = [r["result"] for r in (await g.runs()) if (r.get("result") or {}).get("checked")]
        # (A pipe out of sight whose last joint came of what was put against it: nobody saw that, and the look says so.)
        dark = [(at, g.site.blocks[tuple(at)].id) for r in looks for at in r["unseen"] if not g.site.blocks[tuple(at)].pipe]
        check("  and all but some pipes were seen, when they were put there or after", looks and not dark, dark)
        if south == "south":
            stays = {k: n for k, n in g.world.chest.items() if n and "metatool" not in k and FILL not in k}
            check("  all that was asked for is used up, and tools and earth come back", not stays and not any(a["carries"] for a in g.world.agents.values()), (stays, [a["carries"] for a in g.world.agents.values()]))


async def mended(port):
    """A build that is then spoilt: the second time only that is posted."""
    async with Game(port) as g:
        w = g.world
        await g.tell("storage", south="west")
        await g.work()
        pipe = next(at for at, b in w.cells.items() if "mConnections" in b and b["mConnections"] and b["mID"] == 5592)
        drawer = next(at for at, b in w.cells.items() if "Dir" in b and any(b["holds"]))
        good = json.loads(json.dumps([[at, b] for at, b in w.cells.items() if at not in (pipe, drawer)]))
        for f in range(6):
            w.join(pipe, f, False)
        del w.cells[drawer]
        w.jobs.clear()
        said = await g.tell("storage", south="west")
        check("something stands there, so it is looked at first", len(w.jobs) == 1 and "looked at first" in said[-1], said)
        left = await g.work()
        check("the look finds it and says so", len(left) == 1 and " of 24 not right" in left[0][3], left)
        was = len(w.used)
        said = await g.tell("storage", south="west")
        needs = next(j for j in w.jobs.values() if j["data"].get("part") == "materials" and j["status"] == "open")["data"]["needs"]
        check("only what is missing is asked for", sum(n for k, n in needs.items() if "Storage" in k) == 1 and not any("blockmachines" in k for k in needs), needs)
        left = await g.work()
        now = json.loads(json.dumps([[at, b] for at, b in w.cells.items() if at not in (pipe, drawer)]))
        strip = lambda rows: [[at, {k: v for k, v in b.items() if k != "last"}] for at, b in rows]
        check("and it is whole again, with nothing else touched", not left and not right(w, g.site.module, AT, "west") and len(w.used) - was < 9, (left, right(w, g.site.module, AT, "west")[:2], w.used[was:]))
        check("  the rest is as it was", {str(a): b for a, b in strip(now)} == {str(a): b for a, b in strip(good)})


async def in_the_way(port):
    """Who cannot get home for a while has built all the same; and a job done over looks at what stands from where it shows."""
    async with Game(port) as g:
        w = g.world
        w.barred = 3
        await g.tell("boiler_steam")
        left = await g.work()
        jobs = [j for j in w.jobs.values() if j.get("routine") == "assemble"]
        check("nothing is built over for want of a way home", not left and not w.barred and not any(j["data"].get("tries") for j in jobs) and not right(w, g.site.module, AT, "south"), (left, w.barred, [j["data"] for j in jobs]))
        for known in (True, False):
            if not known:
                g.runner.memory["seen"].clear()
            w.short = True
            stood = json.dumps([[c, b.get("mID")] for c, b in w.cells.items()])
            for j in jobs:
                # (The scheduler would wait for its parts, which are used up.)
                j["status"], j["data"] = "open", {k: v for k, v in j["data"].items() if k != "needs"}
            left = await g.work()
            check("a job given again finds its machines standing" + ("" if known else ", with nothing remembered of them"), not left and stood == json.dumps([[c, b.get("mID")] for c, b in w.cells.items()]), left)


async def walled_in(port):
    """Shut in by blocks: out by one that the agents put there, and by nothing of anybody else's."""
    async with Game(port) as g:
        w, (x, y, z), casing = g.world, (120, 64, 220), "gregtech:gt.blockcasings@11"
        ring = [(x + dx, y + up, z + dz) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)) for up in (0, 1)]
        for ours in (True, False):
            w.agents["Ada"].update(cell=(x, y, z), pos=[x + .5, float(y), z + .5], carries={casing: 2})
            w.cells.update({c: {"id": "gregtech:gt.blockcasings", "meta": 11} for c in ring})
            w.closed, w.bad = set(ring[2:4]) if ours else set(), []
            g.runner.memory["laid"] = {"%d %d %d" % c: casing for c in w.closed}
            body = Body(g.runner.line, "Ada", types.SimpleNamespace(memory=g.runner.memory, result={}, job=None, note=None))
            body.say = lambda *a, **k: None
            out = await get_out(body, list(CHEST))
            stands = all(c in w.cells for c in ring)
            check("walled in, a body gets out by a block of the agents' own and puts it back" if ours else "and breaks nothing that somebody else put there",
                  out is ours and stands and not w.bad and bool(body.result.get("broke")) is ours and not body.result.get("open"), (out, stands, w.bad, body.result))
        for kind in ("minecraft:chest", "StorageDrawers:fullDrawers2", "gregtech:gt.blockmachines@101"):
            # (What is in it would fall out, and it may be the player's.)
            name, _, meta = kind.partition("@")
            w.agents["Ada"].update(cell=(x, y, z), pos=[x + .5, float(y), z + .5], carries={kind: 2})
            w.cells.update({c: {"id": name, "meta": int(meta or 0), "mID": int(meta or 0)} for c in ring})
            w.closed, w.bad = set(ring), []
            g.runner.memory["laid"] = {"%d %d %d" % c: kind for c in ring}
            body = Body(g.runner.line, "Ada", types.SimpleNamespace(memory=g.runner.memory, result={}, job=None, note=None))
            body.say = lambda *a, **k: None
            out = await get_out(body, list(CHEST))
            check(f"nor {kind}, though the agents' own", not out and all(c in w.cells for c in ring) and not body.result.get("broke"), (out, body.result))


async def refused(port):
    async with Game(port) as g:
        w = g.world
        x, y, z = next(iter(build.Site(build.read("boiler_steam"), AT).blocks))
        w.cells[x, y, z] = {"id": "minecraft:planks", "meta": 0}
        await g.tell("boiler_steam")
        await g.work()
        said = await g.tell("boiler_steam")
        await g.work()
        check("what somebody else put there is told of and left", any("not for the agents" in s and "planks" in s for s in said) and w.cells[x, y, z]["id"] == "minecraft:planks" and not w.bad, said)
    async with Game(port + 1) as g:
        g.world.old = True
        await g.tell("boiler_steam")
        left = await g.work()
        check("a mod too old to aim a tool is named", any("too old" in (n or "") for *_, n in left), left)
    async with Game(port + 3) as g:
        w = g.world
        a = w.at_once("job", {"goal": "held", "data": {"needs": {"minecraft:dirt": 1}, "keep": True}})["job"]
        b = w.at_once("job", {"goal": "not held", "data": {"needs": {"minecraft:dirt": 1}}})["job"]
        try:
            await g.tell("boiler_steam", held=[a["id"], b["id"]])
        except build.Cannot:
            pass
        check("a goal that holds nothing is not released, nor is anything posted", len(w.jobs) == 2 and w.jobs[a["id"]]["status"] == "open")
        await g.tell("boiler_steam", held=[a["id"]])
        check("the goal that held the materials is released with the posting", w.jobs[a["id"]]["status"] == "done" and w.jobs[b["id"]]["status"] == "open")
    async with Game(port + 4) as g:
        w = g.world

        async def why(**more):
            try:
                await g.tell("boiler_steam", **more)
            except build.Cannot as e:
                return str(e)
        w.dark = {(101, 65, 201)}
        told = [await why(), await why(anyway=True)]
        check("a cell over the ground that nobody has seen is not taken for free, whatever is said", all("nobody has seen 1 of" in (t or "") for t in told) and not w.jobs, told)
        w.dark = set()
        for k, says in (("BiomesOPlenty:mud@1", "holds nothing up"), ("minecraft:water@0", "holds nothing up"), ("chisel:thing@0", "does not know")):
            w.under = {(101, 63, 201): k}
            told = await why()
            check(f"ground of {k.split('@')[0]} is refused", says in (told or "") and not w.jobs, told)
        # Beside the lot it may be, but nobody is sent to stand on it.
        w.under = {(x, 63, z): "BiomesOPlenty:mud@1" for x in range(95, 108) for z in (199, 198)}
        told = await why()
        stood = {tuple(f[1]) for j in w.jobs.values() for s in (j.get("args") or {}).get("steps", ()) for f in s.get("from", [[0, s.get("stand", [0, 0, 0])]])}
        check("nobody stands on quicksand beside the lot", told is None and stood and not any((x, y - 1, z) in w.under for x, y, z in stood), (told, stood))
    async with Game(port + 2) as g:
        g.world.cells[(101, 64, 201)] = {"id": "minecraft:log", "meta": 0}
        await g.tell("boiler_steam", command="check")
        left = await g.work()
        check("an empty lot is told as such", left and "not right" in left[0][3], left)
        n = len(g.world.jobs)
        try:
            await g.tell("boiler_steam")
        except build.Cannot:
            pass
        check("no job is posted twice over", len(g.world.jobs) >= n)


class Hung:
    """What build.py asks of a module: machines in a row, a tank on the first and a faucet on the tank, over the second."""
    name, size, lots, cells, raw = "hung", (4, 2, 3), {}, {}, {"status": "passed"}
    row = [{"place": f"{GT}@551", "facing": "south", "output": "up", "at": [x, 0, 1]} for x in (1, 2)]

    # On the side that the second machine hides: a pump, and a screwdriver on it twice.
    pump = [{"use": i, "side": "east", "sneak": True, "at": [1, 0, 1]} for i in ("gregtech:gt.metaitem.01@32610", *["gregtech:gt.metatool.01@22"] * 2)]

    def __init__(self, side="east"):
        self.side = side

    def orders(self, corner):
        return [*self.row, {"place": "TConstruct:LavaTank@0", "at": [1, 1, 1]}, {"place": build.FAUCET, "side": self.side, "at": [2, 1, 1]}, *self.pump]

    def clear(self):
        return []


async def hung(port):
    """A block that is told by which face of its neighbour it is put there."""
    for south in ("south", "west", "north", "east"):
        async with Game(port) as g:
            w = g.world
            read, build.read = build.read, lambda name: Hung()
            try:
                await g.tell("hung", south=south)
                left = await g.work()
                wrong = right(w, Hung(), AT, south)
                check(f"a faucet hangs on its tank, and a hidden pump is clicked twice, the south side to the {south}", not left and not wrong and not w.bad, (left, wrong, w.bad))
                if south == "west":
                    at = next(c for c, b in w.cells.items() if "Direction" in b)
                    del w.cells[at]
                    await g.tell("hung", south=south, command="check")
                    await g.work()
                    await g.tell("hung", south=south)
                    left = await g.work()
                    check("  one that is gone is hung there again", not left and not right(w, Hung(), AT, south), left)
                    w.cells[at]["Direction"] ^= 1
                    await g.tell("hung", south=south, command="check")
                    await g.work()
                    said = await g.tell("hung", south=south)
                    check("  one that hangs the wrong way is told of, and no wrench is sent", any("looks the wrong way" in s for s in said) and not any(j["status"] == "open" and j.get("routine") == "assemble" for j in w.jobs.values()), said)
            finally:
                build.read = read
        port += 1
    try:
        build.Site(Hung("up"), AT)
        check("a faucet on top of something is refused", False)
    except build.Cannot:
        check("a faucet on top of something is refused", True)


def asked():
    """What the command line asks for before it does anything."""
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "modules" / "build.py"), *a, "--at", "0", "64", "0"], capture_output=True, text=True)
    r = [run(c, "boiler_steam") for c in ("post", "check")]
    check("no server is guessed", all(p.returncode == 2 and "say --port" in p.stderr for p in r), [p.stderr for p in r])

    class Of:
        def __init__(self, name, status, **lots):
            self.name, self.raw, self.lots = name, {"status": status}, lots
    base = Of("base", "untested", NW=Of("a", "passed"), NE=Of("b", "untested"))
    got = [build.untested(base, only) for only in (None, ["lines"], ["nw"], ["NW", "ne"], ["nw", "LINES"])]
    check("a base's lines count as tested with the base", got == [["base"], ["base"], [], ["b"], ["base"]], got)


def which():
    """tests/same_server.py: a test that wipes a board is let near no server but the one in the folder it names."""
    import threading
    with tempfile.TemporaryDirectory() as d:
        def folder(name, port, last="control API on 127.0.0.1:%d (MCP at /mcp)", more=""):
            s = pathlib.Path(d) / name
            (s / "config").mkdir(parents=True)
            (s / "logs").mkdir()
            (s / "config" / "gtnhagents.cfg").write_text("agents {\n    I:max=8\n%s}\n\ncontrol {\n    # Port\n    I:port=%d\n}\n\nlab {\n    I:port=1\n}\n" % (more, port))
            (s / "logs" / "gtnhagents.log").write_text("2026 control API on 127.0.0.1:%d (MCP at /mcp)\n2026 %s\n" % (port, last % port if "%d" in last else last))
            (s / "logs" / "console.log").write_text("There are 0/20 players online:\n")
            return s

        def console(s, stop):
            while not stop.wait(.05):
                if (s / "console.in").exists():
                    with open(s / "logs" / "console.log", "a") as f:
                        f.write("[Server thread/INFO]: There are 0/20 players online:\n")
                    return
        good, stop = folder("lab-server", 25630), threading.Event()
        threading.Thread(target=console, args=(good, stop), daemon=True).start()
        got = same_server.other(25630, good)
        check("the server in the folder named is known", got is None, got)
        for what, port, s, says in (
                *((f"port {p} of the played game", p, good, "is played") for p in (25660, 26660, 27660)),
                ("the played game's folder by another port", 25637, folder("w", 25660), "is played"),
                ("the mod's own port", 25620, good, "anybody's"),
                ("a folder of another port", 25631, good, "set to port 25630"),
                ("a folder of the played game", 25632, folder("play-server", 25632), "is played"),
                ("a server that belongs to a player's party", 25633, folder("x", 25633, more="    S:claims=Ada\n    S:party=somebody\n"), "is played"),
                ("a server that did not get the port", 25634, folder("y", 25634, "ERROR control API failed to start: in use"), "has not got port"),
                ("a server that does not run", 25635, folder("z", 25635), "not running"),
                ("a folder with no server", 25636, pathlib.Path(d) / "none", "no server's folder")):
            got = same_server.other(port, s, wait=1)
            check(f"{what} is refused", says in (got or ""), got)
        stop.set()


async def all_at_once(names):
    """Each module, each way round, in a process of its own: as many as there are processors."""
    room, bad = asyncio.Semaphore(os.cpu_count() or 2), []

    async def one(i, n):
        async with room:
            p = await asyncio.create_subprocess_exec(sys.executable, __file__, n, env={**os.environ, "ASSEMBLE_ROW": str(i)}, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            out = (await p.communicate())[0].decode()
            print("\n".join(s for s in out.splitlines() if p.returncode or s.startswith(("ok ", "FAIL"))), flush=True)
            if p.returncode:
                bad.append(n)
    await asyncio.gather(*(one(i, n) for i, n in enumerate(names)))
    print("all well" if not bad else "failed: " + ", ".join(bad))
    return 1 if bad else 0


async def main():
    given, times = sys.argv[1:], 1
    if given[:1] == ["-n"]:
        times, given = int(given[1]), given[2:]
    if times > 1 or len(given) != 1 or given[0] != "faults" and ":" not in given[0]:
        given = given or ["faults", *sorted((m.name for m in lib.everything()), key=lambda n: not n.startswith("base"))]
        return await all_at_once([n if n == "faults" or ":" in n else f"{n}:{s}" for n in given for s in (("south", "east", "north", "west") if n != "faults" and ":" not in n else [""])] * times)
    port = PORT + 11 * int(os.environ.get("ASSEMBLE_ROW", 0))
    if given == ["faults"]:
        await mended(port)
        await refused(port + 1)
        await hung(port + 6)
        await in_the_way(port + 5)
        await walled_in(port + 7)
        asked()
        which()
    else:
        name, south = given[0].split(":")
        try:
            await whole(name, south, port)
        except build.Cannot as e:
            check(f"{name}, its south to the {south}", False, e)
    print("all well" if not failed else f"{len(failed)} failed: " + "; ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
