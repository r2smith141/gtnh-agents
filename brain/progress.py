#!/usr/bin/env python3
"""The route and the job board as graphs, on a page in the browser. Only looks: it changes nothing on the board or on disk.

    python brain/progress.py --port 25660            then open http://127.0.0.1:28660
    python brain/progress.py --port 25660 --board <the world's folder>/gtnhagents-board.json    also while the server is off

The page is on the control port + 3000 (--page for another), for this computer alone. The mod is asked one thing, `jobs`, every
10 seconds at most, and only while a page is open. With the server off the page shows what was last seen of the board,
or the file given with --board, and in any case the milestones that the scheduler has written down as reached."""
import argparse
import http.server
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from scheduler.dispatch import GOING, data  # noqa: E402
from scheduler.world import Down, Mod, World, read_json  # noqa: E402

EVERY = 10      # seconds between two looks at the board
ROUTES = [os.path.join(HERE, "route", f + ".json") for f in ("start", "lv", "mv")]
TITLES = {"start": "Start", "lv": "LV", "mv": "MV"}
EXTRA = "Extra goals"
KEPT = "all there, and kept"    # how the scheduler's note on a goal begins whose things wait for a builder


def base(id):
    """The milestone that a job's belongs to: one there several `times` is "take_pick 3" on the board."""
    return re.sub(r" \d+$", "", id)


def read_routes(paths):
    """([(name, route)], what is wrong). The usual three in their order, then the world's own files. Where the world has one
    of the three from another place, that one is taken."""
    files = {}
    for path in [*ROUTES, *paths]:
        name = os.path.splitext(os.path.basename(path.replace("\\", "/")))[0]
        if name not in files or os.path.exists(path):
            files[name] = path
    out, wrong = [], []
    for name, path in files.items():
        try:
            out.append((name, read_json(path)))
        except (OSError, ValueError) as e:
            wrong.append("%s.json cannot be read (%s)." % (name, getattr(e, "strerror", None) or e))
    return out, wrong


def labels(routes):
    """What things are called, by the route's word for them and by the game's."""
    out = {}
    for _, d in routes:
        for k, i in d.get("items", {}).items():
            out[k] = out[i.get("id", k)] = i.get("name", k)
    return out


def things(needs, names):
    def name(k):
        return " or ".join(dict.fromkeys(names.get(p) or p.split(":", 1)[-1] for p in k.split("|")))
    return [[name(k), n] for k, n in (needs or {}).items()]


def state(jobs, reached, times):
    """How a milestone stands by its jobs on the board, but for whether its turn has come."""
    if reached >= times:
        return "done"
    going = [j for j in jobs if j["status"] in GOING]
    if any(j["status"] == "blocked" for j in going):
        return "stuck"
    taken = [j for j in going if j["status"] == "taken"]
    if any((j.get("note") or "").startswith(KEPT) for j in taken):
        return "build"
    if taken:
        return "doing"
    if not going and any(j["status"] == "dropped" for j in jobs):
        return "dropped"
    return None


def milestones(routes, jobs, config):
    """Every milestone of the routes, and those the board alone knows: what it comes after and how it stands."""
    names, there, over = labels(routes), {}, set(config["reached"])
    stands = {name for name, m in config["machines"].items() if m}
    for j in jobs:
        if m := data(j).get("milestone"):
            there.setdefault(base(m), []).append(j)
            if j["status"] == "done":
                over.add(m)
    out = {}

    def add(id, phase, name, after, m, times=1, skipped=False):
        mine = there.get(id, [])
        got = sum(1 for o in over if base(o) == id)
        out[id] = {"id": id, "phase": phase, "name": name, "after": list(dict.fromkeys(base(a) for a in after)), "times": times, "reached": times if skipped else min(got, times),
                   "state": "done" if skipped else state(mine, got, times), "posted": bool(mine), "needs": things(m.get("needs"), names), "note": m.get("note"),
                   "module": m.get("module"), "jobs": [j["id"] for j in mine if j["status"] in GOING]}

    for file, d in routes:
        phase = TITLES.get(file, file)
        for m in d.get("milestones", ()):
            after, first = m.get("after", []), m.get("first")
            if first:
                # (What opens the way to it is a goal of its own on the board.)
                add(m["id"] + " first", phase, first["name"], after, first)
                after = [m["id"] + " first"]
            add(m["id"], phase, m.get("name", m["id"]), after, m, m.get("times", 1), m.get("unless") in stands)
            if first and out[m["id"]]["state"] == "done":
                out[m["id"] + " first"].update(state="done", reached=1)
    by = {j["id"]: data(j).get("milestone") for j in jobs}
    for id in dict.fromkeys([*there, *map(base, sorted(over))]):
        if id not in out:
            # (One that waits for a job names the job.)
            d = data(there[id][0]) if id in there else {}
            add(id, EXTRA, there[id][0]["goal"] if id in there else id.replace("_", " ").capitalize(), [by.get(a) or a for a in d.get("after") or ()], d)
    for m in out.values():
        m["after"] = [a for a in m["after"] if a in out]
    for m in out.values():
        if not m["state"]:
            m["state"] = "next" if all(out[a]["state"] == "done" for a in m["after"]) else "later"
    return list(out.values())


def board(jobs, routes):
    """The jobs as a graph: a goal comes after its steps, a step after those that make what it takes, a goal after the goals it
    waits for. The board says which goals a step is for; that one step feeds another is worked out from what they take and make."""
    names, nodes = labels(routes), {}
    goals = {data(j)["milestone"]: j["id"] for j in jobs if data(j).get("milestone")}
    ids = {j["id"] for j in jobs}
    for j in jobs:
        d, after = data(j), []
        for a in d.get("after") or ():
            after += [a] if a in ids else [goals[a]] if a in goals else []
        nodes[j["id"]] = {"id": j["id"], "name": j["goal"], "status": j["status"], "who": j.get("who") if j.get("who") != "scheduler" else None, "team": j.get("team"), "note": j.get("note"),
                          "kind": "step" if "step" in d else "scout" if j.get("routine") == "scout" else "goal", "step": d.get("step"), "milestone": d.get("milestone") and base(d["milestone"]),
                          "routine": j.get("routine"), "updated": j.get("updated"), "after": after, "for": d.get("for") or [], "takes": things(d.get("takes"), names), "makes": things(d.get("makes"), names), "needs": things(d.get("needs"), names)}
    for j in jobs:
        for f in data(j).get("for") or ():
            if f.startswith("stock "):
                nodes.setdefault(f, {"id": f, "name": "Stock: " + names.get(f[6:], f[6:].split(":", 1)[-1]), "status": "stock", "kind": "stock", "after": [], "for": [], "takes": [], "makes": [], "needs": []})
            if f in nodes:
                nodes[f]["after"].append(j["id"])
    makers = {}
    for j in jobs:
        for k in data(j).get("makes") or {} if j["status"] in GOING else ():
            makers.setdefault(k, []).append(j)
    for j in jobs:
        for k in data(j).get("takes") or {}:
            for m in makers.get(k, ()):
                if m is not j and set(data(m).get("for") or ()) & set(data(j).get("for") or ()):
                    nodes[j["id"]]["after"].append(m["id"])
    for n in nodes.values():
        n["after"] = list(dict.fromkeys(a for a in n["after"] if a != n["id"]))
    return list(nodes.values())


class Page:
    """What the page is told. The mod is asked no oftener than EVERY, however many pages are open."""

    def __init__(self, mod, where, file=None, clock=time.time):
        self.mod, self.dir, self.file, self.clock = mod, where, file, clock
        self.jobs, self.seen, self.source, self.error = [], None, "none", None
        self.next, self.lock = 0, threading.Lock()

    def look(self):
        if self.clock() < self.next:
            return
        try:
            r = self.mod("jobs", timeout=10)
            if not r.get("ok"):
                raise Down(r.get("error") or "the server refused")
            self.jobs, self.seen, self.source, self.error = r["jobs"], self.clock(), "server", None
        except Down as e:
            self.error = str(e)
            if self.source == "server":
                self.source = "before"      # (What it said last still shows, with its age.)
            if self.file and self.source != "before":
                try:
                    self.jobs, self.seen, self.source = read_json(self.file)["jobs"], os.path.getmtime(self.file), "file"
                except (OSError, ValueError, KeyError) as f:
                    self.error += "; and %s cannot be read: %s" % (self.file, f)
        self.next = self.clock() + EVERY

    def all(self):
        with self.lock:
            self.look()
            # (World makes the folder it is given: for a world nobody has planned for there is only the plain start.)
            world = World(self.dir) if os.path.isdir(self.dir) else None
            config = world.config() if world else World.NEW
            routes, wrong = read_routes(config["routes"])
            silent = world.silent() if world else None
            return {"source": self.source, "seen": self.seen, "now": self.clock(), "error": self.error, "scheduler": silent, "planned": bool(world), "wrong": wrong,
                    "milestones": milestones(routes, self.jobs, config), "jobs": board(self.jobs, routes)}


def serve(page, port):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            # (Only by this computer's own names: else a page from elsewhere could have its own name lead here and read along.)
            if (self.headers.get("Host") or "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
                return self.answer(403, b"only on this computer", "text/plain")
            if self.path == "/":
                with open(os.path.join(HERE, "progress.html"), "rb") as f:
                    return self.answer(200, f.read(), "text/html; charset=utf-8")
            if self.path == "/data":
                try:
                    return self.answer(200, json.dumps(page.all()).encode(), "application/json")
                except Exception as e:     # (Told on the page, which asks again.)
                    return self.answer(500, json.dumps({"error": "%s: %s" % (type(e).__name__, e)}).encode(), "application/json")
            self.answer(404, b"nothing here", "text/plain")

        def answer(self, code, body, kind):
            self.send_response(code)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                         ("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; frame-ancestors 'none'")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    s.daemon_threads = True
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, required=True, help="the mod's control port: 25660 is the play server")
    ap.add_argument("--page", type=int, help="the port of the page (the control port + 3000)")
    ap.add_argument("--board", help="gtnhagents-board.json in the world's folder, read when the server does not answer")
    ap.add_argument("--token", default=os.environ.get("GTNH_TOKEN") or os.environ.get("GTNH_AGENTS_TOKEN", ""))
    ap.add_argument("--dir", help="the world's directory (brain/worlds/<host>-<port>)")
    a = ap.parse_args()
    where = a.dir or os.path.join(HERE, "worlds", "%s-%d" % (a.host, a.port))
    try:
        s = serve(Page(Mod(a.port, a.host, a.token), where, a.board), a.page or a.port + 3000)
    except OSError as e:
        sys.exit("port %d cannot be had (is the page running already?): %s" % (a.page or a.port + 3000, e))
    print("http://127.0.0.1:%d  (Ctrl+C ends it)" % s.server_address[1], flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
