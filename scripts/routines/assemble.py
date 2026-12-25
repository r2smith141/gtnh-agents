"""Build a part of a module: blocks put down from a cell to stand in, tools used on them, things put in, one step after
another, as modules/build.py has worked them out. A step that is done already is left, so the same job given again goes on
where it ended. What it takes comes from the store and what is left goes back. Nothing is ever broken but its own footing,
and by one who is walled in and has no other way out, a block that a body of this routine put down there ("broke" tells it).

steps: {"place": kind, "at", "from": [[face of the neighbour, stand, how far raised], ...], "want"?}
       {"use": kind, "at", "toward", "stand", "side"?, "sneak"?, "high"?, "want" or "once"}
       {"put": kind, "count", "at", "slot"?, "once"}
want: [[name, value, the bits that count], ...] the block then shows; once: a name under which it is remembered as done."""
import math
from collections import Counter

from gtnh import Failed
from gtnh.standing import AIR, come_near, is_kind, look, near_look, off, remember

FILL = "minecraft:dirt"         # what a body raises itself on
TRIES = 6                       # of one step, with a wait between: another may be standing in the way
HOME = 5                        # of the way back to the chests, the same
PLAIN = "gregtech:gt.blockcasings"  # blocks with nothing in them: the only ones that a body walled in may take down
BETWEEN = 12                    # ticks from one use to the next (two within 10 are one double click to a drawer)


class Final(Failed):
    """Not to be tried again: waiting makes it no better."""


def told(at):
    return "%d %d %d" % tuple(at)


def raised(s):
    return max([s.get("high", 0)] + [w[2] for w in s.get("from", ())])


def takes(steps):
    """What steps use up, and earth to stand on for those done from above."""
    need = Counter()
    for s in steps:
        if "place" in s:
            need[s["place"]] += 1
        elif "put" in s:
            need[s["put"]] += s["count"]
        elif "once" in s:
            need[s["use"]] += 1
    if high := max(map(raised, steps), default=0):
        need[FILL] += high + 2
    return need


def on_foot(s):
    return [stand for _, stand, high in s["from"] if not high]


def side_of(at, side):
    f = ((0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1), (-1, 0, 0), (1, 0, 0))[side]
    return tuple(a + d for a, d in zip(at, f))


class Builder:

    def __init__(self, body):
        self.body, self.known, self.wrong = body, body.memory("built"), []

    async def over(self, s):
        """Whether a step is done already, by what can be told from here."""
        if "once" in s:
            return s["once"] in self.known
        b = await look(self.body, s["at"])
        if "place" in s:
            if not b.get("seen") or b["id"] == AIR:
                return False
            same = is_kind(b, s["place"])
            return is_kind(await near_look(self.body, s["at"], on_foot(s)), s["place"]) if same is None else same
        return b.get("inSight") is not False and not off(b, s["want"])

    async def step(self, s):
        """One step done, or Failed."""
        if "place" in s:
            await self.place(s)
        elif "put" in s:
            await self.put(s)
        else:
            await self.use(s)

    async def place(self, s):
        body, at, kind = self.body, s["at"], s["place"]
        b = await look(body, at)
        if b.get("seen") and not b.get("air") and b["id"] != AIR:
            if (same := is_kind(b, kind)) is None:
                b = await near_look(body, at, on_foot(s))
                same = is_kind(b, kind)
            if same:
                return
            # (Grass and the like `place` sweeps away by itself, and says so if it may not.)
            if same is None:
                raise Failed(f"cannot see whether {kind} stands at {told(at)}", "unreachable")
            if b.get("tile") or b.get("hardness", 1):
                raise Final(f"{b['id']} stands at {told(at)}, where {kind} belongs", "other")
        why = None
        for side, stand, high in s["from"]:
            if not high:
                # (On foot, and before `place` is asked: that would break a way where none goes.)
                why = await body.attempt("goto", to=[stand[0] + .5, stand[1], stand[2] + .5], range=.3, walk=True)
                if why.get("ok") is False:
                    continue
            why = await body.attempt("place", at=at, what=kind, side=side, from_=stand)
            if why.get("ok") is not False:
                break
            if why["kind"] == "missing":
                raise Failed(why["error"], "missing", {kind: 1})
        else:
            # (From nowhere else: the plan keeps the way to these stands and back open, and to no others.)
            # (What did not go down had somebody standing there, and that passes: it is worth another try.)
            raise Failed(f"{kind} at {told(at)}: {why['error']}", "unreachable" if "did not go down" in why["error"] else why["kind"], answer=why)
        body.memory("laid")[told(at)] = kind
        await remember(body, at, side_of(at, side ^ 1))
        for k in [k for k in self.known if k.startswith(told(at) + " ")]:
            del self.known[k]                   # (A new block: what was put in the one before it is gone.)
        if s.get("want") and (bad := off(await near_look(body, at, on_foot(s)), s["want"])):
            self.wrong.append({"at": at, "shows": bad})

    async def use(self, s):
        body, at, want = self.body, s["at"], s.get("want")
        if s.get("once") in self.known or want and not off(await look(body, at), want):
            return
        stand, high = s["stand"], s.get("high", 0)
        try:
            await body.goto([stand[0] + .5, stand[1], stand[2] + .5], range=.3, walk=not high or None)
            for _ in range(2):
                # (Most tools toggle: what cannot be seen is not clicked, for it may be right already.)
                if want:
                    bad = off(await look(body, at), want)
                    if not bad:
                        return
                    if any(got is None for *_, got in bad):
                        raise Failed(f"{told(at)} cannot be seen from {told(stand)}", "unreachable")
                a = await body.use(at, with_=s["use"], side=s.get("side"), toward=s["toward"], sneak=s.get("sneak"))
                if a.get("toward") != s["toward"]:
                    raise Final("this server's mod is too old: its 'use' knows no 'toward', and a tool cannot be aimed without", "other")
                if "once" in s:
                    # (A tool is not used up: that it did something to a cover the player is told in chat. Kept before
                    # anything else, for once more would set it another step on.)
                    if not a.get("told" if "metatool" in s["use"] else "lost"):
                        raise Final(f"{told(at)} took no {s['use'].split('|')[0]}", "other")
                    self.known[s["once"]] = True
                await body.hold(ticks=BETWEEN)
                await remember(body, at, side_of(at, s["toward"]))
                if "once" in s:
                    return
                bad = off(await look(body, at), want)
                if not bad:
                    return
            raise Final(f"{s['use'].split('|')[0]} used on {told(at)} and it still shows {bad[0][0]} {bad[0][3]}, not {bad[0][1]}" + (f"; told: {'; '.join(a['told'])}" if a.get("told") else ""), "other")
        finally:
            if high:
                await self.down(stand, high)

    async def down(self, stand, high):
        """The footing taken away again, from the top."""
        x, y, z = stand
        for i in range(1, high + 1):
            if (await self.body.block([x, y - i, z])).get("id") == FILL:
                await self.body.attempt("break", at=[x, y - i, z])

    async def put(self, s):
        if s["once"] in self.known:
            return
        slot = s.get("slot")
        a = await self.body.tend(s["at"])
        if slot is None or not any(h.get("slot") == slot for h in a.get("holds", ())):
            a = await self.body.tend(s["at"], put=[{"what": s["put"], "count": s["count"], **({} if slot is None else {"slot": slot})}])
            if not a.get("put"):
                raise Final(f"{told(s['at'])} took no {s['put']}", "other")
        self.known[s["once"]] = True


async def run(body, steps, store, tools=()):
    b, tools = Builder(body), list(tools or ())
    total, had = len(steps), 0
    try:
        await come_near(body, steps[0]["at"], 24)
        todo, new = [], set()
        for s in steps:
            # (What is used on a block that is only now put down is used anew.)
            if tuple(s["at"]) in new or not await b.over(s):
                todo.append(s)
                new |= {tuple(s["at"])} if "place" in s else set()
        had = total - len(todo)
        body.got(did=0, had=had, left=len(todo))
        if not todo:
            return {}
        need = {**takes(todo), **{t: 1 for t in tools if any(s.get("use") == t for s in todo)}}
        lack = {k: need[k] - n for k, n in (await body.counts(need)).items() if n < need[k]}
        if lack:
            body.say("fetching " + ", ".join(f"{n} {k}" for k, n in lack.items()))
            await body.come_to(store)
            await body.fetch(store, lack)
            lack = {k: need[k] - n for k, n in (await body.counts(need)).items() if n < need[k]}
            if lack:
                raise Failed("the store holds too little: " + ", ".join(f"{n} {k}" for k, n in lack.items()), "missing", lack)
            await come_near(body, steps[0]["at"], 8)
        while todo:
            s = todo[0]
            what = next(k for k in ("place", "use", "put") if k in s)
            body.say(f"{what} {s[what].split('|')[0]} at {told(s['at'])} ({total - len(todo) + 1} of {total})")
            for left in range(TRIES - 1, -1, -1):
                try:
                    await b.step(s)
                    break
                except Failed as f:
                    if not left or f.kind in ("died", "busy", "missing", "hungry", "tool", "args") or isinstance(f, Final):
                        raise
                if left < TRIES - 1:
                    # (Two who each wait for the other to go wait for ever: whoever waits does so off the lot.)
                    await body.attempt("goto", to=list(store), range=3, walk=True)
                await body.sleep(3, on="others to be out of the way")
            todo.pop(0)
            body.got(did=total - had - len(todo), left=len(todo), **({"wrong": b.wrong} if b.wrong else {}))
    except Failed as f:
        if f.kind not in ("died", "busy"):
            await bring_back(body, steps, store, tools)
            await tell_needs(body, todo)
        raise
    await bring_back(body, steps, store, tools)
    return {}


async def bring_back(body, steps, store, tools):
    """Tools, footing and what was not used, into the store. (Worn, a tool has another number than it came with.)"""
    kinds = {*takes(steps), *tools}
    left = [k for k, n in (await body.counts(kinds)).items() if n]
    # (What is built is built: that somebody stands in the way home for a while is no reason to have it all done again.)
    for more in range(HOME - 1, -1, -1):
        try:
            if not left:
                # (Whoever stands about idle on the lot stands where the next block is to go.)
                return await come_near(body, store, 6)
            body.say("bringing back what is left")
            await body.come_to(store)
            break
        except Failed as f:
            if f.kind in ("died", "busy"):
                raise
            if not more and not await get_out(body, store):
                body.got(**({"kept": left} if left else {}), far=f"{f}")
                return
        await body.sleep(3, on="the way to the chests to be free")
    if not left:
        return
    a = await body.attempt("stow", what=left, near=list(store), radius=16)
    if a.get("ok") is False:
        body.got(kept=left)


async def get_out(body, store):
    """Out of where blocks have closed a body in: one of them taken down that this routine put there, or two where it takes
    two, and put back from outside. Whether it is out; "broke" says what was taken down, and "open" what is not back.
    (Casings only: out of a chest, a drawer or a machine would fall what others, the player too, have put in since.)"""
    laid = body.memory("laid")
    x, y, z = map(math.floor, (await body.pulse())["pos"])
    sides = []
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        shut = []
        for at in ((x + dx, y, z + dz), (x + dx, y + 1, z + dz)):
            b = await look(body, at)
            if not b.get("seen"):
                break
            if b["id"] != AIR:
                kind = laid.get(told(at))
                # (Only what is known to be the agents' own, and still is what they put there.)
                if not kind or not kind.startswith(PLAIN) or not is_kind(b, kind):
                    break
                shut.append((at, kind))
        else:
            if shut:
                sides.append((len(shut), shut))
    for _, shut in sorted(sides):
        gone = []
        for at, kind in shut:
            a = await body.attempt("break", at=list(at), built=True)
            if a.get("ok") is False:
                # (With no tool for it the block is lost, and the body is not.)
                a = await body.attempt("break", at=list(at), built=True, anyhow=True)
            if a.get("ok") is False:
                break
            gone.append((at, kind))
            del laid[told(at)]
        if not gone:
            continue
        body.got(broke=[{"at": list(at), "is": kind} for at, kind in gone])
        out = (await body.attempt("goto", to=list(store), range=3, walk=True)).get("ok") is not False
        still = []
        for at, kind in gone:
            if out and (await body.attempt("place", at=list(at), what=kind)).get("ok") is not False:
                laid[told(at)] = kind
            else:
                still.append(list(at))
        body.got(**({"open": still} if still else {}))
        return out and (await body.attempt("goto", to=list(store), range=3, walk=True)).get("ok") is not False
    return False


async def tell_needs(body, todo):
    """On the board: what the job still needs, for the scheduler has all it asks for made again."""
    job = body.run and body.run.job
    if not job:
        return
    j = next((j for j in (await body.line.order("jobs")).get("jobs", []) if j["id"] == job), None)
    if j and (j.get("data") or {}).get("needs"):
        await body.line.order("job", id=job, data={**j["data"], "needs": dict(takes(todo))})
