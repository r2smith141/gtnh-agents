"""One agent's body, as a script has it in hand. Every call is one of the mod's orders, which knows only what the agents
have seen; a call that fails raises Failed (attempt() gives the answer instead). Reloaded when changed, as routines are."""
import asyncio
import contextlib
import re
import time

from gtnh.outcome import Failed, classify, lacks

# Not for scripts: who is in the world, and the reads made for testing the mod.
_KEPT = {"spawn", "despawn", "region", "made", "tell", "agents"}


def near(a, b, far):
    return max(abs(a[0] - b[0]), abs(a[2] - b[2])) <= far


FOOD = "any:food"
# What wears with use, and has another number each time: not a thing gained, though the count says so.
WEARS = re.compile(r":(?:\w*(?:pickaxe|shovel|hatchet|axe|mattock|hammer|excavator|hoe|sword)|gt\.metatool\.\d+)(?:@\d+)?$", re.I)
POCKET = "minecraft:dirt|minecraft:cobblestone"
QUIET, LOOK = 150, 5  # (Seconds at the place without one more of what is gathered, and it is given up; how often that is looked at.)
COUNT = re.compile(r"\((\d+) of \d+\)$")
GOING = re.compile(r"^going to \S+ at (-?\d+) -?\d+ (-?\d+) ")
EARTH = "minecraft:dirt"


class Body:

    def __init__(self, line, name, run=None, result=None):
        self.line, self.name, self.run = line, name, run
        self.result = result if result is not None else run.result if run else {}

    async def do(self, routine, /, **args):
        """Another routine, as a part of this one: what came of it."""
        part = Body(self.line, self.name, self.run, {})
        back = await self.run.routines.bind(routine, args)(part)
        return {**part.result, **(back or {})}

    def memory(self, name):
        """Something all the routines of this server's bodies know together, and keep: a dict, changed in place."""
        return self.run.memory.setdefault(name, {})

    @contextlib.asynccontextmanager
    async def turn(self, at, most=60):
        """Alone at a table whose window is one for all: what one lays in it another would take out. async with body.turn("tool station"):
        Hold it for one piece of work, not for a whole job. Who has it for more than 'most' seconds has left it, or is dead."""
        turns = self.memory("turns")  # {at: {"who", "since"}}
        while (t := turns.get(at)) and t["who"] != self.name and time.time() - t["since"] < most:
            await self.sleep(0.5, f"the {at} to be free")
        mine = turns[at] = {"who": self.name, "since": time.time()}
        try:
            yield
        finally:
            if turns.get(at) is mine:
                del turns[at]

    # ---- orders

    async def attempt(self, order, /, **args):
        """An order, and its answer whatever it is: "ok", and "error" with "kind" when it is false."""
        if order in _KEPT:
            raise Failed(f"'{order}' is not for scripts", "args")
        if order == "chat" and str(args.get("text", "")).lstrip().startswith("/"):
            raise Failed("scripts give no commands", "args")
        args = {k.rstrip("_"): v for k, v in args.items() if v is not None}
        began, a = time.monotonic(), {}
        try:
            a = await self.line.order(order, **{**args, "name": self.name})
            if a.get("ok") is False:
                a.setdefault("kind", classify(a.get("error")))
                if order == "craft":
                    a["lacks"] = lacks(a["error"])
        finally:
            if self.run is not None and self.run.note:
                self.run.note({"run": self.run.id, "body": self.name, "order": order, "args": args, "took": round(time.monotonic() - began, 2),
                               "ok": a.get("ok"), **({"kind": a["kind"], "error": a.get("error")} if "kind" in a else {})})
        if a.get("kind") == "died":
            raise Failed("died", "died", answer=a)
        if order == "gather" and "gained" in a:
            a["gained"] = {k: n for k, n in a["gained"].items() if not WEARS.search(k)}
        return a

    async def order(self, order, /, **args):
        a = await self.attempt(order, **args)
        if a.get("ok") is False:
            raise Failed(a.get("error"), a["kind"], lacks(a.get("error")), a)
        return a

    def __getattr__(self, order):
        """Any other order of the mod by its name: body.collect(range=8), body.interact(entity=12)."""
        if order.startswith("_"):
            raise AttributeError(order)
        return lambda **args: self.order(order.rstrip("_"), **args)

    # ---- moving and looking

    async def goto(self, to, range=None, **more):
        return await self.order("goto", to=list(to), range=range, **more)

    async def reach(self, block):
        """To where the block can be touched."""
        return await self.order("goto", block=list(block))

    async def look_at(self, at):
        return await self.order("look", at=list(at))

    async def block(self, at, machine=None):
        return await self.order("block", at=list(at), machine=machine)

    async def find(self, what, radius=None, limit=None, **more):
        """The nearest of a kind seen: [{"at", "id", "meta", "distance"}, ...]; empty if none."""
        return (await self.order("find", what=what, radius=radius, limit=limit, **more))["nearest"]

    # ---- hands

    async def dig(self, at):
        """One block within reach, with what is in hand. (break_ goes to it, takes the right tool, picks up what drops.)"""
        return await self.order("dig", at=list(at))

    async def break_(self, at, **more):
        return await self.order("break", at=list(at), **more)

    async def place(self, at, what, **more):
        return await self.order("place", at=list(at), what=what, **more)

    async def use(self, at=None, **more):
        return await self.order("use", at=list(at) if at else None, **more)

    async def equip(self, what):
        return await self.order("equip", what=what)

    async def click(self, slot, button=0, mode=0):
        return await self.order("click", slot=slot, button=button, mode=mode)

    # ---- things

    async def state(self):
        return await self.order("state")

    async def counts(self, kinds):
        """How many of each of these kinds are carried: {kind: n}."""
        c = (await self.order("count", what=list(kinds)))["carried"]
        return {k: c[k.strip()] for k in kinds}

    async def count(self, kind):
        return (await self.counts([kind]))[kind]

    async def stock(self, store, *what, radius=16):
        """What is carried and what the chests about a place were last seen to hold: ({kind: n}, {kind: n}, the answer)."""
        a = await self.order("count", what=list(what), store=list(store), radius=radius)
        return a["carried"], a["stored"], a

    async def pulse(self):
        """Its place, health, food, what it carries ({id@meta: n}) and how many slots are free."""
        return (await self.line.order("pulse"))["agents"][self.name]

    async def view(self):
        """How many blocks round a body the server keeps the world (its view-distance); None from a mod that does not say."""
        return (await self.line.order("pulse")).get("view")

    async def free_slots(self):
        return (await self.pulse())["free"]

    async def gather(self, what, count, **more):
        return await self.order("gather", what=what, count=count, **more)

    async def watched(self, what, count, want=None, quiet=QUIET, bare=None, heard=None, **more):
        """`gather`, stopped when nothing new comes of it: who climbs, digs and lays blocks about a treetop looks busy for as long as he
        likes. The way to the place does not count, nor the way to the next block as long as it gets shorter (twice 'quiet' at the most).
        'quiet': the seconds, more for what takes long to break; 'bare': the seconds for one who has no blocks to climb with; 'heard'
        is told how many there are so far. Stopped so, the answer has "stalled", and what was got till then."""
        before = (await self.pulse())["carries"]
        had = await self.counts([want, what]) if want else {}
        order = asyncio.ensure_future(self.attempt("gather", what=what, count=count, want=want, **more))
        last = gain = time.monotonic()
        best, most, there, ways = 0, had.get(what, 0), False, {}
        try:
            while not (await asyncio.wait({order}, timeout=LOOK))[0]:
                try:
                    p, now = await self.pulse(), time.monotonic()
                except KeyError:
                    continue    # (Out of the world just now: the order's own answer says why.)
                doing = p.get("doing") or ""
                if m := COUNT.search(doing):
                    there = True
                    if int(m.group(1)) > best:
                        best, last, gain = int(m.group(1)), now, now
                        if heard:
                            heard(best)
                there = there or doing.startswith("picking up")     # (That tells of no number, and may go on without one.)
                if not there:
                    last = gain = now
                    continue
                if want and (n := (await self.counts([what]))[what]) > most:
                    # (Gravel that gave no flint is work done too.)
                    most, last, gain = n, now, now
                if m := GOING.search(doing):
                    to = int(m.group(1)), int(m.group(2))
                    left = max(abs(p["pos"][0] - to[0]), abs(p["pos"][2] - to[1]))
                    if left > 6 and left < ways.get(to, 1e9) - 2:
                        ways[to], last = left, now
                most_quiet = min(quiet, bare) if bare and not await self.count(POCKET) else quiet
                if now - last < most_quiet and now - gain < 2 * quiet:
                    continue
                await self.attempt("stop")
                a = await order
                if a.get("ok") or "gained" in a:
                    return a    # (It was over just then.)
                carries = (await self.pulse())["carries"]
                gained = {k: n - before.get(k, 0) for k, n in carries.items() if n > before.get(k, 0) and not WEARS.search(k)}
                got = max(0, await self.count(want) - had[want]) if want else best
                return {"ok": False, "kind": "unreachable", "stalled": True, "got": got, "broken": best, "gained": gained,
                        "error": f"nothing new of {want or what} in {round(now - gain)} s at {' '.join(str(round(v)) for v in p['pos'])}, it was {doing or 'at nothing'}"}
            return await order
        finally:
            order.cancel()

    async def get(self, what, count, want=None, **more):
        """`gather`, `watched`, its answer whatever it is. The mod gives up after two dozen blocks that gave nothing of what was wanted, but a
        tenth of all gravel gives flint, and two dozen in every twelve give none: only after 72 is it said that none comes."""
        broken, dug = 0, {}
        while True:
            a = await self.watched(what, count, want, **more)
            broken += a.get("broken") or 0
            for k, n in (a.get("gained") or {}).items():
                dug[k] = dug.get(k, 0) + n
            a = {**a, "broken": broken, "gained": dug}
            if a.get("ok") or a.get("got") or a.get("stalled") or broken >= 60 or "came of them" not in a.get("error", ""):
                return a

    async def craft(self, what, count=1, **more):
        return await self.order("craft", what=what, count=count, **more)

    async def tend(self, at, **more):
        return await self.order("tend", at=list(at), **more)

    async def come_to(self, place, far=6):
        """Near a place, if it is not near already. (What is far off is not loaded, and its chests are not known of.)"""
        left = None
        while not near(pos := (await self.pulse())["pos"], place, far):
            # (An order walks 2400 ticks at the most, some 400 blocks: from further off it is given again, as long as it brings him nearer.)
            now = max(abs(pos[0] - place[0]), abs(pos[2] - place[2]))
            if left is not None and now > left - 16:
                raise Failed(a["error"], a["kind"], answer=a)
            left, a = now, await self.attempt("goto", to=list(place), range=3)
            if a.get("ok") is not False:
                return
            if a["kind"] != "time":
                raise Failed(a["error"], a["kind"], answer=a)

    async def fetch(self, store, take, radius=16):
        """Out of the chests about a place: take is {kind: how many}. What was got, though it be less: {id@meta: n}."""
        take = [{"what": k, "count": n} for k, n in take.items() if n > 0]
        if not take:
            return {}
        a = await self.attempt("fetch", take=take, near=list(store), radius=radius)
        if a.get("ok") is False and a["kind"] not in ("missing", "full"):
            raise Failed(a["error"], a["kind"], answer=a)
        return a.get("got", {})

    async def stow(self, store, what=None, radius=16, **more):
        """Into the chests about a place: a kind, several, or (none given) all that stacks. What was put: {id@meta: n}."""
        if what is not None and not isinstance(what, str):
            what = list(what)
            if not what:
                return {}
        a = await self.attempt("stow", what=what, near=list(store), radius=radius, **more)
        if a.get("ok") is False and not a.get("opened") and a["kind"] not in ("died", "busy", "args"):
            # (No chest was come to, out of a hole it dug, say. From where it got to there may be a way.)
            await self.come_to(store)
            a = await self.order("stow", what=what, near=list(store), radius=radius, **more)
        if a.get("ok") is False:
            raise Failed(a["error"], a["kind"], a.get("lacks"), answer=a)
        await self.pocket(store, radius)
        return a["put"]

    async def pocket(self, store, radius=16, count=4, spare=128):
        """A few blocks to have on it, once the store has plenty: one of them gets a body out of oil, up a wall, or shuts off lava.
        Never a reason to fail."""
        a = await self.attempt("count", what=[POCKET, EARTH], store=list(store), radius=radius)
        if a.get("ok") is not False and a["carried"][POCKET] < count and a["stored"][POCKET] >= spare:
            # (Earth if there is any: the cobblestone may lie there for a roof, which would wait for it.)
            what = EARTH if a["stored"][EARTH] >= count else POCKET
            await self.attempt("fetch", take=[{"what": what, "count": count - a["carried"][POCKET]}], near=list(store), radius=radius)

    async def provide(self, store=None):
        """Before long work: fed, and with food along out of the store if it has some. Never a reason not to begin."""
        p = await self.pulse()
        carried = await self.count(FOOD)
        if carried < 4 and store and near(p["pos"], store, 48 if p["food"] <= 8 else 16):
            _, stored, _ = await self.stock(store, FOOD)
            if stored[FOOD]:
                self.say("fetching food")
                await self.come_to(store)
                await self.fetch(store, {FOOD: 8 - carried})
                carried = await self.count(FOOD)
        if carried and p["food"] <= 14:
            self.say("eating")
            await self.attempt("eat")

    async def takes_table(self, what):
        """Whether every way to craft it by hand is too big for the body's own grid."""
        ways = (await self.order("recipes", what=what, limit=8)).get("crafting", [])
        return bool(ways) and all(r.get("table") for r in ways)

    async def ingredients(self, what, limit=200):
        """The ways to craft a thing by hand, as {kind: how many for one round}, each with how many a round makes. (The pack has ten
        ways to oak planks before the one of an oak log, and twenty to sticks before the one of planks.)"""
        out = []
        for r in (await self.order("recipes", what=what, limit=limit)).get("crafting", []):
            need = {}
            for cell in r["takes"]:
                if not cell:
                    continue
                m = re.match(r"(ore:\S+)", cell) or re.search(r"\[([^\]]+)\]", cell)
                if not m:
                    break
                need[m.group(1)] = need.get(m.group(1), 0) + 1
            else:
                out.append((need, r["makes"]["count"]))
        return out

    # ---- time and events

    @contextlib.contextmanager
    def waiting(self, on):
        """While it waits on purpose, standing still is not being stuck."""
        if self.run is None:
            yield
            return
        was, self.run.waiting = self.run.waiting, on
        try:
            yield
        finally:
            self.run.waiting = was

    async def sleep(self, seconds, on="time to pass"):
        with self.waiting(on):
            await asyncio.sleep(seconds)

    async def event(self, *kinds, seconds=None):
        """The next of these events about this body: "hurt", "ended", "seen" (after watch), ..."""
        return await self.line.event(lambda e: e["event"] in kinds and e.get("name") == self.name, seconds)

    @contextlib.asynccontextmanager
    async def watch(self, what, radius=48):
        """A queue of blocks of a kind, each put in as it comes to be seen: async with body.watch("ore:oreTin") as q"""
        q = asyncio.Queue()
        w = None

        def heard(e):
            if e["event"] == "seen" and e["name"] == self.name and (w is None or e["watch"] == w):
                for b in e["blocks"]:
                    q.put_nowait(b)

        off = self.line.hear(heard)
        try:
            w = (await self.order("watch", what=what, radius=radius))["watch"]
            yield q
        finally:
            off()
            if w is not None and not self.line.closed.done():
                await self.line.order("unwatch", watch=w)

    def say(self, doing):
        """What the routine is at, for whoever looks."""
        if self.run is not None:
            self.run.doing = doing

    def got(self, **what):
        """What came of it so far: kept though the routine should fail later."""
        self.result.update(what)
