"""The line to the mod and to the script runner, the lock between planners, and what a world's scheduler is told."""
import contextlib, json, os, socket, threading, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def patient(how, seconds=2):
    """how(), tried again for a while if it is refused: Windows opens no file that is being replaced, and replaces none that
    somebody has open."""
    end = time.monotonic() + seconds
    while True:
        try:
            return how()
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.02)


def read_json(path):
    def read():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return patient(read)


class Down(Exception):
    """The server (or the runner) does not answer."""


class Mod:
    def __init__(self, port, host="127.0.0.1", token=""):
        self.base, self.token = "http://%s:%d/" % (host, port), token

    def __call__(self, order, timeout=60, **q):
        req = urllib.request.Request(self.base + order, json.dumps(q).encode(), {"Content-Type": "application/json"})
        if self.token:
            req.add_header("Authorization", "Bearer " + self.token)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            # (The order broke in the mod, or the token is wrong: the server is there.)
            try:
                return dict(json.loads(e.read().decode()), ok=False, code=e.code)
            except ValueError:
                return {"ok": False, "code": e.code, "error": "%s: %s" % (order, e)}
        except (OSError, ValueError) as e:
            raise Down("%s: %s" % (order, e)) from e


class Runner:
    """The script runner (scripts/INTERFACE.md): one JSON object a line, on the control port + 2000."""

    def __init__(self, port, host="127.0.0.1", token=""):
        self.hello = json.dumps({"hello": 1, **({"token": token} if token else {})}) + "\n"
        self.host, self.port, self.sock, self.n = host, port, None, 0

    def order(self, name, **args):
        for again in (True, False):
            try:
                if self.sock is None:
                    self.sock = socket.create_connection((self.host, self.port), timeout=30)
                    self.sock.sendall(self.hello.encode())
                    self.lines = self.sock.makefile("r", encoding="utf-8")
                self.n += 1
                self.sock.sendall((json.dumps({"id": self.n, "order": name, "args": args}) + "\n").encode())
                for line in self.lines:
                    got = json.loads(line)
                    if got.get("id") == self.n:
                        return got["answer"]
                raise OSError("the line was closed")
            except (OSError, ValueError) as e:
                if self.sock:
                    self.sock.close()
                self.sock = None
                # (A `start` that may have arrived is not sent twice.)
                if not again or name in ("start", "stop"):
                    raise Down("runner: %s" % e) from e

    def start(self, body, job):
        return self.order("start", body=body, job=job)

    def takes(self, routine):
        """What a routine takes, {argument: "needed" or its default}; None if there is no such routine."""
        return ((self.order("routines").get("routines") or {}).get(routine) or {}).get("takes")

    def free(self):
        """The bodies that are free."""
        a = self.order("bodies")
        if not a.get("ok"):
            raise Down("runner: %s" % a.get("error"))
        return {name for name, b in a["bodies"].items() if b["free"]}

    def stop(self, body, why):
        """Call a body off what it is at; its job is open again."""
        return self.order("stop", body=body, why=why).get("ok")

    def found(self, job):
        """What a scout's run found, {kind: (place, how many blocks of it are in sight there; None if it did not say)}: that is
        not on the board."""
        for r in self.order("runs", state="done").get("runs", ()):
            if r.get("job") == job:
                a = r.get("result") or {}
                return {k: (at, (a.get("many") or {}).get(k)) for k, at in (a.get("found") or {}).items()}
        return {}

    def hole(self, body, job):
        """The hole that his last run for a job left open, {why, at, feet} as the run tells it; None if there is none, or no run is known."""
        for r in reversed(self.order("runs", body=body).get("runs", ())):
            if r.get("job") == job:
                stopped = (r.get("result") or {}).get("stopped")
                return stopped if isinstance(stopped, dict) and stopped.get("shut") is False else None
        return None

    def done_in(self, body, job):
        """Seconds till a machine has done all of a load, as whoever loaded it saw when he left; None if his run does not say."""
        for r in self.order("runs", body=body, state="done").get("runs", ()):
            if r.get("job") == job:
                return (r.get("result") or {}).get("done_in")


class World:
    """A world's own directory: what the scheduler was told (scheduler.json), the recipes read, and the lock."""

    NEW = {"base": None, "radius": 16, "machines": {}, "gather": [], "pins": {}, "reserved": [], "since": {}, "home": [], "avoid": [], "good": {}, "routes": [], "found": {}, "poor": {}, "seen": [],
           # Milestones that are over (the board forgets old jobs); how many more of a machine may be under way at once, and their kits.
           "reached": [], "extras": 4, "kits": {},
           # Where somebody always has to be, [[x, z]], for the blast furnaces (none told: at the base), and how many chunks each way
           # he keeps loaded.
           "stay": [], "reach": 5, "told": "",     # (told: what the director last heard of it)
           # What nobody is to look for any more, though there be none in sight.
           "unsought": [],
           # What idle hands lay in, up to so many for every eight agents.
           "levels": {"ore:logWood": 64, "minecraft:cobblestone@0": 128, "minecraft:gravel@0": 32, "minecraft:flint@0": 8, "minecraft:coal@0": 32, "any:food": 32}}

    def __init__(self, path):
        self.dir = os.path.abspath(path)
        os.makedirs(self.dir, exist_ok=True)
        self.file, self.mutex = os.path.join(self.dir, "scheduler.json"), threading.RLock()
        self.held = 0

    def config(self):
        got = json.loads(json.dumps(self.NEW))
        with open(os.path.join(HERE, "gather.json"), encoding="utf-8") as f:
            got["gather"] = json.load(f)
        if os.path.exists(self.file):
            own = read_json(self.file)
            first = {g["item"] for g in own.get("gather", ())}
            own["gather"] = [g for g in got["gather"] if g["item"] not in first] + own.get("gather", [])
            got.update(own)
        return got

    def change(self, how):
        """Change scheduler.json: `how` is given what is in the file and changes it in place."""
        with self.lock():
            own = {}
            if os.path.exists(self.file):
                own = read_json(self.file)
            how(own)
            with open(self.file + ".new", "w", encoding="utf-8") as f:
                json.dump(own, f, indent=2)
            patient(lambda: os.replace(self.file + ".new", self.file))

    # When the scheduler last began a round: watch.py tells the director if that is long ago.
    def beat(self):
        with open(os.path.join(self.dir, "scheduler.beat"), "w", encoding="utf-8") as f:
            f.write("%d" % time.time())

    def silent(self):
        """Seconds since a scheduler began a round here; None if none ever did."""
        try:
            return time.time() - os.path.getmtime(os.path.join(self.dir, "scheduler.beat"))
        except OSError:
            return None

    # What ground has been gone over for what: {what: ["north 256", ...]}. It is no job, so it is not on the board.
    def searched(self, what=None, add=None):
        path = os.path.join(self.dir, "searched.json")
        with self.lock():
            got = {}
            if os.path.exists(path):
                got = read_json(path)
            if add == "clear":
                got.pop(what, None)
            elif add and add not in got.setdefault(what, []):
                got[what].append(add)
            if add:
                with open(path + ".new", "w", encoding="utf-8") as f:
                    json.dump(got, f, indent=1)
                patient(lambda: os.replace(path + ".new", path))
        return got if what is None else got.get(what, [])

    @contextlib.contextmanager
    def lock(self, seconds=60):
        """One at a time, of all the processes and threads that plan for this world. (The system lets go of it if one dies.)"""
        with self.mutex:
            if self.held:
                self.held += 1
                try:
                    yield
                finally:
                    self.held -= 1
                return
            with open(os.path.join(self.dir, "scheduler.lock"), "a+b") as f:
                end = time.time() + seconds
                while not _grab(f):
                    if time.time() > end:
                        raise Down("another planner has held the lock for %d s" % seconds)
                    time.sleep(0.02)
                self.held = 1
                try:
                    yield
                finally:
                    self.held = 0
                    _drop(f)


if os.name == "nt":
    import msvcrt

    def _grab(f):
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _drop(f):
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _grab(f):
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def _drop(f):
        fcntl.flock(f, fcntl.LOCK_UN)
