"""The runner: one process a server, which holds the bodies and runs the routines on them side by side.
What it takes and answers is in scripts/INTERFACE.md."""
import asyncio
import collections
import ctypes
import inspect
import json
import os
import pathlib
import sys
import threading
import time
import traceback
import types

from . import body as body_module
from .aside import Aside
from .line import Broken, Line
from .outcome import Failed

HERE = pathlib.Path(__file__).resolve().parent.parent
OVER = ("done", "failed", "stuck", "stopped")


class Hogging(Exception):
    """Raised inside a script that kept every other one waiting."""


def lasting(main):
    """asyncio.run; but a Hogging that hits the loop itself, and nobody's script, does not end it."""
    with asyncio.Runner() as loop:
        whole = None

        async def go():
            nonlocal whole
            whole = whole or asyncio.ensure_future(main)
            return await whole

        while True:
            try:
                return loop.run(go())
            except Hogging:
                if whole is None or whole.done():
                    raise
                print("a Hogging hit no script: on it goes", flush=True)


class No(Exception):

    def __init__(self, why, kind="args"):
        super().__init__(why)
        self.kind = kind


class Run:

    def __init__(self, n, body, routine, args, job, minutes):
        self.id, self.body, self.routine, self.args, self.job, self.minutes = f"r{n}", body, routine, args, job, minutes
        self.state, self.kind, self.why, self.lacks = "running", None, None, {}
        self.result, self.doing, self.waiting = {}, None, None
        self.began, self.ended = time.time(), None
        self.over = asyncio.Event()
        self.ending = None  # (state, kind, why) when it is ended from outside
        self.task, self.team, self.long = None, None, False
        self.note, self.routines, self.memory = None, None, {}
        self.mark, self.moved = None, time.monotonic()

    def json(self):
        o = {"run": self.id, "routine": self.routine, "body": self.body, "job": self.job, "team": self.team, "args": self.args, "state": self.state}
        for k in ("kind", "why", "doing", "waiting"):
            if getattr(self, k) and not (k in ("doing", "waiting") and self.state in OVER):
                o[k] = getattr(self, k)
        if self.state == "failed":
            o["lacks"] = self.lacks
        o["result"] = self.result
        o["seconds"] = round((self.ended or time.time()) - self.began, 1)
        return o


class Routines:
    """The scripts in a directory, each read again when it has changed."""

    def __init__(self, where):
        self.where, self.kept = pathlib.Path(where), {}
        self.body_stamp = self._stamp(body_module.__file__)

    @staticmethod
    def _stamp(path):
        s = os.stat(path)
        return s.st_mtime_ns, s.st_size

    def names(self):
        return sorted(p.stem for p in self.where.glob("*.py") if not p.stem.startswith("_"))

    def _fresh_body(self):
        now = self._stamp(body_module.__file__)
        if now != self.body_stamp:
            self.body_stamp = now
            text = pathlib.Path(body_module.__file__).read_text(encoding="utf-8")
            exec(compile(text, body_module.__file__, "exec"), body_module.__dict__)

    def get(self, name):
        if name not in self.names():
            raise No(f"no routine {name}: there are {', '.join(self.names())}")
        path = self.where / (name + ".py")
        stamp = self._stamp(path)
        kept = self.kept.get(name)
        if not kept or kept[0] != stamp:
            m = types.ModuleType("routine_" + name)
            m.__file__ = str(path)
            try:
                exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), m.__dict__)
                if not inspect.iscoroutinefunction(m.__dict__.get("run")):
                    raise TypeError("it has no 'async def run(body, ...)'")
            except Exception as e:
                raise No(f"{name}.py does not load: {type(e).__name__}: {e}", "bug") from e
            self.kept[name] = kept = (stamp, m)
        return kept[1]

    def bind(self, name, args):
        """The routine ready to be run with these arguments, or No. (An argument that is a word of Python's own, as
        'from', is from_ in the script.)"""
        try:
            self._fresh_body()
        except Exception as e:
            raise No(f"body.py does not load: {type(e).__name__}: {e}", "bug") from e
        fn = self.get(name).run
        takes = inspect.signature(fn).parameters
        kw = {k + "_" if k + "_" in takes else k: v for k, v in args.items()}
        try:
            inspect.signature(fn).bind(None, **kw)
        except TypeError as e:
            raise No(f"{name}: {e}") from e
        return lambda body: fn(body, **kw)

    def told(self):
        out = {}
        for n in self.names():
            try:
                m = self.get(n)
                ps = list(inspect.signature(m.run).parameters.values())[1:]
                out[n] = {"does": inspect.getdoc(m) or "", "takes": {p.name.rstrip("_"): "needed" if p.default is p.empty else p.default for p in ps}}
            except No as e:
                out[n] = {"broken": str(e)}
        return out


class Runner:

    STUCK = 90      # seconds with nothing moved
    LOOK = 3        # seconds between looks at the bodies
    REVIVE = 5      # seconds a dead body lies before it is brought back; longer after each death of the last ten minutes
    HOG = 5         # seconds a script may keep the others waiting

    def __init__(self, control, token="", line=None, port=None, routines=None, log=None):
        self.control, self.token = control, token
        self.line_port, self.port = line or control + 1000, port or control + 2000
        self.routines = Routines(routines or HERE / "routines")
        self.line = None
        self.runs = collections.OrderedDict()
        self.holds = {}     # body -> Run
        self.n = 0
        self.pulse = {}
        self.callers = {}   # writer -> the teams it wants to hear of, or None for all
        self.larder = None  # the store last named, for food; not kept: another world may be on this port next
        self.deaths = {}    # body -> [when, ...]
        self.beat = time.monotonic()
        self.aside = Aside(self)
        self.log = open(log, "a", encoding="utf-8") if log else None
        self.kept = pathlib.Path(str(log) + ".memory") if log else None
        self.memory = json.loads(self.kept.read_text(encoding="utf-8")) if self.kept and self.kept.exists() else {}

    # ---- the mod

    async def keep_line(self):
        """Hold a line to the mod; when it breaks, take it up again."""
        while True:
            try:
                self.line = await Line.open(self.line_port, self.token)
            except OSError:
                await asyncio.sleep(2)
                continue
            self.line.hear(self.heard)
            try:
                await self.sweep()
                print("the mod is there:", self.line.hello.get("version"), flush=True)
                await self.look_in()
            except Broken:
                pass
            except Exception:
                traceback.print_exc()
            self.line.close()
            self.line, self.pulse = None, {}
            print("the mod is gone", flush=True)
            for r in list(self.holds.values()):
                self.end(r, "failed", "other", "the server went away")
            await asyncio.sleep(1)

    async def sweep(self):
        """Jobs a runner before this one had begun: nobody is at them, so they are open again."""
        for j in (await self.line.order("jobs", status="taken")).get("jobs", []):
            if j.get("routine") and not any(r.job == j["id"] for r in self.holds.values()):
                await self.line.order("job", id=j["id"], expect="taken", status="open", note="the runner was started again")

    async def look_in(self):
        """Every few seconds all the bodies in one look: who stands still, whose time is up."""
        while not self.line.closed.done():
            self.pulse = (await self.line.order("pulse"))["agents"]
            now = time.monotonic()
            for n, b in self.pulse.items():
                if not b["alive"]:
                    await self.revive(n, now)
            for r in list(self.holds.values()):
                b = self.pulse.get(r.body)
                if b is None:
                    self.end(r, "failed", "died", f"{r.body} is not in the world")
                    continue
                mark = ([round(v) for v in b["pos"]], b["carries"], b["task"], b["doing"], r.doing, json.dumps(r.result, default=str))
                if mark != r.mark or r.waiting:
                    r.mark, r.moved = mark, now
                elif now - r.moved > self.STUCK:
                    self.end(r, "stuck", "still", f"nothing moved for {self.STUCK} s; it was at: {b['doing'] or b['task'] or r.doing or 'nothing the mod knows of'}")
                if time.time() - r.began > r.minutes * 60:
                    self.end(r, "failed", "time", f"the {r.minutes} minutes given were up")
            try:
                self.aside.look(self.pulse)
            except Exception:   # (Never a reason to let go of the line, and of all the runs with it.)
                traceback.print_exc()
            await asyncio.wait({self.line.closed}, timeout=self.LOOK)

    async def revive(self, name, now):
        """The dead are brought back by code. One that dies again and again is given longer each time."""
        d = self.deaths[name] = [t for t in self.deaths.get(name, []) if now - t < 600]
        if not d:
            d.append(now)  # (It was dead before we looked.)
        if now - d[-1] < min(300, self.REVIVE * 4 ** (len(d) - 1)):
            return
        a = await self.line.order("respawn", name=name)
        if a.get("ok"):
            self.tell({"event": "revived", "name": name, "deaths": len(d)}, name)
        else:
            print(f"{name} was not brought back: {a.get('error')}", flush=True)

    def heard(self, e):
        name, team = e.get("name"), e.get("team")
        if team is None and name in self.holds:
            team = self.holds[name].team
        if e["event"] == "died":
            self.deaths.setdefault(name, []).append(time.monotonic())
            if name in self.pulse:
                self.pulse[name]["alive"] = False
        if e["event"] in ("died", "left") and e["name"] in self.holds:
            self.end(self.holds[e["name"]], "failed", "died", "died" + (f" ({e['by']})" if e.get("by") else "") if e["event"] == "died" else "left the world")
        if e["event"] == "ended":
            self.aside.heard(name)
        if e["event"] not in ("seen", "ended"):
            self.tell(e, team=team)

    # ---- runs

    async def start(self, body=None, routine=None, args=None, job=None, minutes=60, team=None):
        if not self.line:
            raise No("the mod is not there", "other")
        if not body:
            raise No("body: whose hands")
        self.free(body)
        # Held from here on, before anything is waited for: two who ask at once do not both get it.
        self.n += 1
        r = Run(self.n, body, routine, args or {}, job, float(minutes))
        r.team = team
        self.holds[body] = r
        try:
            if job:
                j = next((j for j in (await self.line.order("jobs"))["jobs"] if j["id"] == job), None)
                if j is None:
                    raise No(f"no job {job}")
                r.routine = routine or j.get("routine")
                r.team = team or j.get("team")
                r.args = args if args is not None else j.get("args") or {}
            if not r.routine:
                raise No("routine: which" if not job else f"job {job} names no routine")
            if not isinstance(r.args, dict):
                raise No("args: an object")
            ready = self.routines.bind(r.routine, r.args)
            r.long = getattr(self.routines.get(r.routine), "LONG", False)
            if not self.pulse.get(body, {}).get("alive", True):
                self.pulse = (await self.line.order("pulse"))["agents"]
                if not self.pulse.get(body, {}).get("alive", True):
                    raise No(f"{body} is dead; it is brought back in a while", "busy")
            await self.aside.drop(body)
            now = await self.line.order("next", after=1 << 52, wait=0)
            if body in now["busy"]:
                raise No(f"{body} is at an order of somebody else's: {now['busy'][body]}", "busy")
            if body not in now["idle"]:
                raise No(f"no agent {body} in the world")
            if job:
                a = await self.line.order("job", id=job, who=body, status="taken", expect="open")
                if not a["ok"]:
                    raise No(a["error"], a.get("kind", "other"))
            if r.ending:
                raise No(r.ending[2], "other")
        except BaseException:
            if self.holds.get(body) is r:
                del self.holds[body]
            raise
        self.runs[r.id] = r
        over = [k for k, o in self.runs.items() if o.state in OVER]
        for k in over[:-200]:
            del self.runs[k]
        r.moved = time.monotonic()
        r.note, r.routines, r.memory = self.write, self.routines, self.memory
        r.task = asyncio.create_task(self.go(r, ready))
        self.changed(r)
        return {"ok": True, "run": r.id}

    def free(self, body):
        if body in self.holds:
            r = self.holds[body]
            raise No(f"{body} is busy with {r.id} ({r.routine})", "busy")

    async def go(self, r, ready):
        line = self.line
        try:
            body = body_module.Body(line, r.body, r)
            if isinstance(r.args.get("store"), list):
                self.larder = r.args["store"]
            if r.long:
                try:
                    await body.provide(r.args.get("store") or self.larder)
                except Failed as e:
                    if not r.args.get("store"):
                        self.larder = None  # (No way to it: the next is not sent there too.)
                    if e.kind in ("died", "busy"):
                        raise
            back = await ready(body)
            if isinstance(back, dict):
                r.result.update(back)
            out = ("done", None, None)
        except asyncio.CancelledError:
            out = r.ending or ("stopped", None, "the runner was stopped")
        except Failed as e:
            r.lacks = e.lacks
            out = ("failed", e.kind, e.why)
        except (Broken, asyncio.TimeoutError) as e:
            out = ("failed", "other" if isinstance(e, Broken) else "time", str(e) or "waited in vain")
        except Exception as e:
            at = [f for f in traceback.extract_tb(e.__traceback__) if "routines" in f.filename][-1:]
            out = ("stuck", "bug", f"{type(e).__name__}: {e}" + (f" ({pathlib.Path(at[0].filename).name}, line {at[0].lineno})" if at else ""))
            traceback.print_exc()
        if r.ending and out[0] != "done":
            out = r.ending
        await asyncio.shield(asyncio.ensure_future(self.finish(line, r, out)))

    async def finish(self, line, r, out):
        try:
            # (Busy: what the body is at was begun by somebody else. Otherwise: what it had begun is not left going, nor a window open: the next one finds the body free.)
            if out[0] != "done" and out[1] != "busy" and not line.closed.done():
                await asyncio.wait_for(line.order("stop", name=r.body), 30)
                await asyncio.wait_for(line.order("close", name=r.body), 30)
        except (Broken, asyncio.TimeoutError):
            pass
        r.state, r.kind, r.why = out
        r.ended = time.time()
        if r.job and not line.closed.done():
            told = {"done": {"status": "done"}, "stopped": {"status": "open", "note": "stopped"}}.get(r.state) or {"status": "blocked", "note": f"{r.kind}: {r.why}"[:300]}
            told = self.hole(r) or told
            try:
                a = await asyncio.wait_for(line.order("job", id=r.job, expect="taken", **told), 30)
                if not a["ok"]:
                    print(f"{r.job} was not told of {r.id}: {a['error']}", flush=True)
            except (Broken, asyncio.TimeoutError):
                pass
        if self.holds.get(r.body) is r:
            del self.holds[r.body]
        r.over.set()
        self.changed(r)

    @staticmethod
    def hole(r):
        """What the board is told of a run that left a hole open (`stair`, and what digs by it: 'stopped' in its result says "shut": false), however
        it ended; else None. Told here, where it is known: whoever asked later might find the runner begun anew, and take silence for shut."""
        stopped = r.result.get("stopped") if isinstance(r.result, dict) else None
        if not isinstance(stopped, dict) or stopped.get("shut") is not False:
            return None
        place = lambda c: " ".join(map(str, c)) if isinstance(c, (list, tuple)) else "a place it does not tell"
        return {"status": "blocked", "note": (f"hole: LEFT OPEN at {place(stopped.get('at'))}, dug from {place(stopped.get('feet'))}: {stopped.get('why')}. "
                                              "Nobody is sent there; shut it, then `release` this" + (f". The run: {r.why}" if r.why else ""))[:300]}

    def end(self, r, state, kind, why):
        if r.ending or r.state in OVER:
            return
        r.ending = (state, kind, why)
        if r.task:
            r.task.cancel()

    def changed(self, r):
        o = r.json()
        self.tell({"event": "run", **o}, team=r.team)
        self.write(o)
        if self.kept:
            new = self.kept.with_suffix(".new")
            new.write_text(json.dumps(self.memory), encoding="utf-8")
            try:
                os.replace(new, self.kept)
            except PermissionError:
                pass  # (Windows, while another program has it open: it is written again at the next change.)

    def write(self, o):
        """The log: every run and every order of every run, with how long it took."""
        if self.log:
            self.log.write(json.dumps({"at": time.strftime("%F %T"), **o}, default=str) + "\n")
            self.log.flush()

    def pick(self, run=None, body=None):
        r = self.runs.get(run) if run else self.holds.get(body)
        if r is None:
            raise No(f"no run {run}" if run else f"{body} is at nothing")
        return r

    # ---- those who ask

    async def ask(self, order, a):
        if order == "start":
            return await self.start(**a)
        if order == "wait":
            r = self.pick(a.get("run"))
            try:
                await asyncio.wait_for(r.over.wait(), a.get("seconds"))
            except asyncio.TimeoutError:
                pass
            return {"ok": True, **r.json()}
        if order == "runs":
            return {"ok": True, "runs": [r.json() for r in self.runs.values() if a.get("body") in (None, r.body) and a.get("state") in (None, r.state)]}
        if order == "stop":
            r = self.pick(a.get("run"), a.get("body"))
            self.end(r, "stopped", None, a.get("why") or "called off")
            await r.over.wait()
            return {"ok": True, **r.json()}
        if order == "bodies":
            if not self.line:
                raise No("the mod is not there", "other")
            self.pulse = (await self.line.order("pulse"))["agents"]
            return {"ok": True, "bodies": {n: {**b, "slots": b["free"], "free": n not in self.holds and (not b["task"] or n in self.aside.walks) and b["alive"], "run": self.holds[n].id if n in self.holds else None} for n, b in self.pulse.items()}}
        if order == "routines":
            return {"ok": True, "routines": self.routines.told()}
        raise No(f"no such order: {order} (start, wait, runs, stop, bodies, routines, hear)")

    def tell(self, e, name=None, team=None):
        """To all who listen, or who listen for this team ('' for what is of no team)."""
        if name in self.holds:
            team = team or self.holds[name].team
        raw = (json.dumps(e, default=str) + "\n").encode()
        for w, teams in list(self.callers.items()):
            if teams is not None and (team or "") not in teams:
                continue
            if w.transport.get_write_buffer_size() > 1 << 24:
                w.close()
            else:
                w.write(raw)

    async def serve_one(self, reader, writer):
        tasks = set()

        async def one(o):
            try:
                a = o.get("args") or {}
                if o.get("order") == "hear":
                    # (Of the one who asks, so not among the others' orders.)
                    if a.get("teams") is not None and not isinstance(a["teams"], list):
                        raise No("teams: a list of names ('' for what is of no team); none given: all")
                    self.callers[writer] = None if a.get("teams") is None else set(a["teams"])
                    out = {"ok": True, "teams": a.get("teams")}
                else:
                    out = await self.ask(o.get("order"), a)
            except No as e:
                out = {"ok": False, "error": str(e), "kind": e.kind}
            except TypeError as e:
                out = {"ok": False, "error": str(e), "kind": "args"}
            except Broken as e:
                out = {"ok": False, "error": str(e), "kind": "other"}
            except Exception as e:
                traceback.print_exc()
                out = {"ok": False, "error": repr(e), "kind": "bug"}
            writer.write((json.dumps({"id": o.get("id"), "answer": out}, default=str) + "\n").encode())

        try:
            first = json.loads(await asyncio.wait_for(reader.readline(), 5))
            if "hello" not in first or self.token and first.get("token") != self.token:
                return
            writer.write(b'{"hello": 1, "runner": true}\n')
            self.callers[writer] = None
            while raw := await reader.readline():
                t = asyncio.create_task(one(json.loads(raw)))
                tasks.add(t)
                t.add_done_callback(tasks.discard)
        except (OSError, ValueError, TypeError, asyncio.TimeoutError):
            pass  # (No hello, or it hung up.)
        finally:
            self.callers.pop(writer, None)
            for t in tasks:
                t.cancel()
            writer.close()

    # ---- the whole

    async def beats(self):
        while True:
            self.beat = time.monotonic()
            await asyncio.sleep(0.5)

    async def always(self, what):
        """What the runner cannot be without, begun again when a Hogging hit it."""
        while True:
            try:
                return await what()
            except Hogging:
                print(f"a Hogging hit {what.__name__}: begun again", flush=True)

    def at_script(self, thread):
        """Is a script what this thread is at now, or what scripts work with? (What a script sends off beside itself, `gather(body.block(..))`, is
        begun by the loop: of the script itself nothing is to be seen there, only of body.py. So all counts but the runner's own files.)"""
        f, name = sys._current_frames().get(thread), lambda path: os.path.normcase(str(path))
        there, own = (name(self.routines.where) + os.sep, name(HERE) + os.sep), {name(HERE / "run.py"), name(__file__), name(HERE / "gtnh" / "line.py")}
        while f and (name(f.f_code.co_filename) in own or not name(f.f_code.co_filename).startswith(there)):
            f = f.f_back
        return f is not None

    def guard(self, main):
        """A script that never waits for anything would hold up all the bodies: it is thrown out of its loop. The seconds are counted here and
        not read off the clock: when the whole process stood still (the PC froze or slept), that was nobody's script, and is one second."""
        beat, still = self.beat, 0
        while not self.done:
            time.sleep(1)
            beat, still = self.beat, still + 1 if self.beat == beat else 0
            if still > self.HOG and self.at_script(main):
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(main), ctypes.py_object(Hogging))
                still = 0
            elif still > self.HOG and still % 60 == self.HOG + 1:
                print(f"nothing has gone on for {still} s, and no script is what holds it up", flush=True)

    async def serve(self, ready=None):
        # (The port is the lock: a second runner for the same server does not start.)
        server = await asyncio.start_server(self.serve_one, "127.0.0.1", self.port, limit=1 << 22)
        self.done = False
        threading.Thread(target=self.guard, args=(threading.get_ident(),), daemon=True).start()
        print(f"the runner is on 127.0.0.1:{self.port}, for the server on {self.control}", flush=True)
        beats, keep = asyncio.create_task(self.always(self.beats)), asyncio.create_task(self.always(self.keep_line))
        try:
            if ready:
                ready.set()
            await keep
        finally:
            self.done = True
            for r in list(self.holds.values()):
                self.end(r, "stopped", None, "the runner was stopped")
            for r in list(self.holds.values()):
                if r.task:
                    await r.over.wait()
            beats.cancel()
            keep.cancel()
            server.close()
