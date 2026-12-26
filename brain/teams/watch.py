#!/usr/bin/env python3
"""What on the board a team has to know of, and nothing else. Only looks; changes nothing on the board.

    python brain/teams/watch.py --port 25660 production              waits till there is news for the team, 9 minutes at most
    python brain/teams/watch.py --port 25660 production --minutes 0  what is new, at once
    python brain/teams/watch.py --port 25660 production --fresh      all that stands, told or not (at a start)
    python brain/teams/watch.py --port 25660 --goals                 the goals and own jobs of all the teams, a line each
    python brain/teams/watch.py --port 25660 --server                 which server that is, before anything is posted there

The port has to be said: 25660 is the play server, and any other is not.

News for a team: a job or goal of its own that is stuck and that the scheduler does not try again, an ask from another
team, a goal whose things are there and kept, a goal or job of its own that is over. For engineering also what a broken
script or a job the scheduler made wrongly has stopped, whosever it is. For the director also agents that are dead, a
runner that does not answer, a scheduler that has stopped and agents that are reserved and have had nothing to do for two
minutes. Of one that is shut in the director is told every two minutes, and after four all the teams. The last line is always how many agents have nothing to do."""
import argparse
import json
import os
import socket
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from scheduler.__main__ import TEAMS  # noqa: E402
from scheduler.dispatch import AGAIN, TRIES, data, why  # noqa: E402
from scheduler.world import Down, Mod, Runner, World  # noqa: E402

PLAY = 25660  # the control port of the server that holds the real run
SILENT = 120  # seconds without a round of the scheduler after which the director is told
KEPT = 120  # seconds a reserved agent may stand about before the director is told: nobody else gives it work
SHOUT, ALL = 120, 240  # seconds after which it is told again that an agent is shut in, as long as it is so; after which all teams are told
LATE = 60  # seconds after which what the scheduler should have seen to is told all the same: perhaps it does not run


def left_to_scheduler(j, by, now):
    """Whether it will be tried again, or scouts are out for it, with nobody's help."""
    d, (kind, _) = data(j), why(j)
    if not j.get("routine"):
        return False
    if kind != "hole" and any(by[i]["status"] in ("open", "taken") for i in d.get("scouts") or () if i in by):
        return True
    if d.get("claim"):
        return False
    again = kind == "unseen" or kind in AGAIN and d.get("tries", 0) + 1 < TRIES
    return again and now - j["updated"] / 1000 < LATE


def whose(j):
    kind, _ = why(j)
    if j["status"] == "blocked" and j.get("routine") and (kind == "bug" or kind == "args" and "step" in data(j)):
        return "engineering"
    return j["team"] if j.get("team") in TEAMS else "director"


def line(j):
    return "%s %s: %s%s" % (j["id"], j["status"], j["goal"], " | " + j["note"] if j.get("note") else "")


def news(team, jobs, was, now):
    """(lines to tell, what to remember). `was`: what was remembered last time."""
    by, out, told, mine = {j["id"]: j for j in jobs}, [], {}, {}
    for j in jobs:
        over = j["status"] in ("done", "dropped")
        if j.get("team") == team and "step" not in data(j) and not over and j.get("routine") != "scout":
            mine[j["id"]] = j["goal"]
        ready = j["status"] == "taken" and (j.get("note") or "").startswith("all there, and kept")
        if team != whose(j) and not (team == "director" and j["status"] == "blocked" and why(j)[0] == "hole") or not (ready or j["status"] == "blocked" and not left_to_scheduler(j, by, now)):
            continue
        told[j["id"]] = "%s %s" % (j["status"], j.get("note"))
        if was.get("told", {}).get(j["id"]) != told[j["id"]]:
            out.append(line(j))
    for id, goal in was.get("mine", {}).items():
        if id not in by:
            out.append("%s over, and no longer on the board: %s" % (id, goal))
        elif id not in mine and by[id]["status"] in ("done", "dropped"):
            out.append(line(by[id]))
    return out, {"told": told, "mine": mine}


def shut_in(team, jobs, was, now):
    """(lines to tell, {job: when it was told last}): agents that cannot get away from where they are. Told once, one stood there for 20 minutes."""
    out, new = [], {}
    for j in jobs:
        if data(j).get("shut in") and j["status"] in ("open", "blocked") and (team == "director" or now - j["created"] / 1000 >= ALL):
            last = was.get(j["id"], 0)
            if now - last >= SHOUT:
                last = now
                out.append("!!! %s HAS BEEN SHUT IN FOR %d MINUTES (whoever helps takes the job): %s" % (data(j)["shut in"], (now - j["created"] / 1000) // 60, line(j)))
            new[j["id"]] = last
    return out, new


def agents(mod, jobs, was):
    """(how many have nothing to do, in words; the dead not told of yet; all the dead)."""
    all_ = mod("agents").get("agents", [])
    dead = [a["name"] for a in all_ if not a.get("alive", True)]
    busy = {j.get("who") for j in jobs if j["status"] == "taken"}
    idle = [a["name"] for a in all_ if a["name"] not in dead and a["name"] not in busy and not a.get("task")]
    return "%d of %d agents have nothing to do" % (len(idle), len(all_)), [n for n in dead if n not in was.get("dead", [])], dead


def standing(names, reserved, free, was, now):
    """(lines to tell, {name: [since when, told]}): the reserved ones that nobody gives anything to do. `free`: those at no run, by the
    runner: who waits at a furnace has no task, but a run."""
    out, new = [], {}
    for n in sorted(set(reserved) & set(names) & set(free)):
        since, told = was.get(n) or (now, False)
        if not told and now - since >= KEPT:
            told = True
            out.append("%s is reserved and has had nothing to do for %d minutes: give it work, or `free %s`" % (n, (now - since) // 60, n))
        new[n] = [since, told]
    return out, new


def answers(host, port):
    try:
        socket.create_connection((host, port), timeout=3).close()
        return True
    except OSError:
        return False


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("team", nargs="?", choices=TEAMS)
    ap.add_argument("--goals", action="store_true")
    ap.add_argument("--server", action="store_true", help="which server this is; ends with an error if it is not the play server's port")
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--minutes", type=float, default=9)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, required=True, help="the mod's control port: %d is the play server" % PLAY)
    ap.add_argument("--runner-port", type=int)
    ap.add_argument("--token", default=os.environ.get("GTNH_AGENTS_TOKEN") or os.environ.get("GTNH_TOKEN", ""))
    ap.add_argument("--dir", help="the world's directory (brain/worlds/<host>-<port>)")
    a = ap.parse_args()
    if not a.team and not a.goals and not a.server:
        ap.error("which team, or --goals, or --server")
    mod = Mod(host=a.host, port=a.port, token=a.token)

    def jobs():
        r = mod("jobs")
        if not r.get("ok"):
            raise Down("jobs: %s" % r.get("error"))
        return r["jobs"]

    if a.server:
        now, all_ = mod("time"), mod("agents")
        for r in (now, all_):
            if not r.get("ok"):
                raise Down(r.get("error"))
        up = [j for j in jobs() if j["status"] not in ("done", "dropped")]
        print("port %d, tick %s: the MCP tool `time` has to say the same tick or a little more" % (a.port, now.get("tick")))
        print("%d agents: %s" % (len(all_["agents"]), ", ".join(sorted(g["name"] for g in all_["agents"])) or "none yet"))
        print("%d jobs not over%s" % (len(up), ", the latest: " + line(up[-1]) if up else ""))
        if a.port != PLAY:
            sys.exit("NOT the play server, which is on %d. Post nothing for the real run here." % PLAY)
        print("this is the play server's port")
        return
    if a.goals:
        for j in jobs():
            if "step" not in data(j) and j["status"] in ("open", "taken", "blocked"):
                print("%-11s %s" % (j.get("team") or "-", line(j)))
        return
    where = a.dir or os.path.join(ROOT, "brain", "worlds", "%s-%d" % (a.host, a.port))
    os.makedirs(where, exist_ok=True)
    kept, was = os.path.join(where, "watch-%s.json" % a.team), {}
    if os.path.exists(kept) and not a.fresh:
        with open(kept, encoding="utf-8") as f:
            was = json.load(f)
    world, end = World(where), time.time() + 60 * a.minutes
    while True:
        now = jobs()
        out, new = news(a.team, now, was, time.time())
        lines, new["shut in"] = shut_in(a.team, now, was.get("shut in", {}), time.time())
        out = lines + out
        idle, died, new["dead"] = agents(mod, now, was)
        if a.team == "director":
            out += ["%s is dead: the runner brings it back" % n for n in died]
            new["runner"] = answers(a.host, a.runner_port or a.port + 2000)
            if not new["runner"] and was.get("runner", True):
                out.append("the script runner does not answer: start it again")
            new["standing"] = was.get("standing", {})
            if new["runner"]:
                try:
                    free = Runner(a.runner_port or a.port + 2000, a.host, a.token).free()
                    lines, new["standing"] = standing(free, world.config().get("reserved") or (), free, new["standing"], time.time())
                    out += lines
                except Down:
                    pass    # (It goes away just now: told of at the next look.)
            quiet = world.silent()
            new["scheduler"] = quiet is not None and quiet < SILENT
            if not new["scheduler"] and was.get("scheduler", True):
                out.append("the scheduler has not begun a round %s: start it again" % ("yet" if quiet is None else "for %d minutes" % (quiet // 60)))
        was = new
        with open(kept, "w", encoding="utf-8") as f:
            json.dump(was, f)
        if out or time.time() >= end:
            print("\n".join(out + [idle]))
            return
        time.sleep(min(10, max(0.1, end - time.time())))


if __name__ == "__main__":
    try:
        main()
    except Down as e:
        sys.exit("the server does not answer: %s" % e)
    except KeyboardInterrupt:
        pass
