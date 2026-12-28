"""Give a machine its things and bring out what it makes. With 'leave' it is only loaded: 'collect' brings it out.
Things put in and still there are not taken for its work. The machine's power is somebody else's care; but one that runs on steam is
emptied first of what others left in it, and given no more at a time than its tank has steam for: a round that runs short begins again, and again, and eats all the steam there is.
'tools': kinds that go in with the rest and are not used up, a mould: they are brought back after.
A cauldron has no window: what is to be washed is clicked on it, and it is filled from a bucket when it is empty."""
import asyncio
import contextlib
import math
import re
import time

from gtnh import Failed

WATER = "minecraft:water"
FULL = {"IguanaTweaksTConstruct:clayBucketWater@0": "IguanaTweaksTConstruct:clayBucketFired@0", "minecraft:water_bucket@0": "minecraft:bucket@0"}


async def fill(body, at, store, lent):
    """A bucket of water into the cauldron: a full one that is there, or an empty one filled at the nearest water. The bucket is noted in
    'lent' if it is the store's."""
    kinds = [*FULL, *FULL.values()]
    carried, stored = (await body.stock(store, *kinds))[:2] if store else (await body.counts(kinds), {})
    kind = next((k for k in kinds if carried[k]), None)
    if not kind:
        kind = next((k for k in kinds if stored.get(k)), None)
        if not kind or not await body.fetch(store, {kind: 1}):
            raise Failed("the cauldron is empty, and there is no bucket", "missing", {"minecraft:bucket@0": 1})
        lent.update({kind, FULL.get(kind, kind)})
    if kind not in FULL:
        full = next(f for f, e in FULL.items() if e == kind)
        await body.order("use", on=WATER, with_=kind, times=1)
        if store and FULL[full] in lent:
            lent.add(full)
        kind = full
    await body.reach(at)
    if (await body.block(at)).get("meta", 0) < 3:       # (Another may have filled it meanwhile.)
        await body.order("use", at=at, side=1, with_=kind)


async def wash(body, at, put, store, before):
    """Dust or crushed ore made clean: one click washes the whole stack in the hand, for one of the three levels of water."""
    lent, made = set(), {}
    try:
        async with body.turn("cauldron %s %s %s" % tuple(at)):
            for p in put:
                dry = 0
                while await body.count(p["what"]):
                    await body.reach(at)
                    if (await body.block(at)).get("meta", 0) < 1:
                        await fill(body, at, store, lent)
                    a = await body.attempt("use", at=at, side=1, with_=p["what"])
                    for k, n in (a.get("gained") or {}).items():
                        made[k] = made.get(k, 0) + n
                    body.got(made=made)
                    dry = 0 if a.get("gained") else dry + 1
                    if dry > 1:
                        raise Failed(a.get("error") or f"the cauldron washes no {p['what']}", a.get("kind") or "other")
    finally:
        if store and (back := [*made, *before, *lent]):
            await body.attempt("stow", what=back, near=list(store), radius=16)
    return {}


def moves(kinds):
    return [{"what": k["what"], "count": k.get("count", 1), **({"slot": k["slot"]} if "slot" in k else {})} for k in kinds]


async def one_sort(body, store, put):
    """`put` with one sort for each thing that may be of several: oak and birch are both logs, but do not lie in one slot. The sort of
    which there is the most; none if no one sort will do."""
    out = []
    for p in put:
        if p["what"].startswith(("ore:", "any:")) or "|" in p["what"]:
            sorts = [i["kind"] for k in p["what"].split("|") for i in (await body.order("items", what=k, limit=2000)).get("items", []) if "kind" in i]
            if sorts:
                carried, stored, _ = await body.stock(store, *sorts)
                best = max(sorts, key=lambda k: carried[k] + stored[k])
                if (there := carried[best] + stored[best]) < p.get("count", 1):
                    raise Failed(f"no one sort of {p['what']} for all of it, and they do not go into one slot: the most is {there} {best}", "missing", {p["what"]: p.get("count", 1) - there})
                p = {**p, "what": best}
        out.append(p)
    return out


MARGIN = 1.05       # others may draw on the same boiler
LEAST = 1050        # litres without which it begins nothing, however little a round takes
PATIENCE = 400      # seconds without any more steam, till it is said that there is none (a neighbour on the pipe fills its tank first: 270)
THIRST = 60         # seconds without more steam, till a machine that somebody loaded and left is taken to stand still for good
ROUND = 900         # seconds that what was put in may take
DARK = 45           # seconds that an electric machine stands still with work in it, till it is taken to have no power (after a gap it waits 5 itself)


async def window(body, at, **what):
    """`tend`, tried again when somebody walks between him and the machine: that is over in a moment, and nothing was done yet."""
    for left in (3, 2, 1, 0):
        try:
            return await body.order("tend", at=at, **what)
        except Failed as e:
            if e.kind != "unreachable" or "not in sight" not in str(e) or not left:
                raise
        await body.sleep(1, "a clear view of the machine")
        await body.reach(at)


def boiled(a):
    """(What it holds, what its tank takes) of a machine that runs on steam, by what `block` shows of it; None for any other."""
    if not re.match(r"MTESteam.*(Bronze|Steel)$", (a.get("gregtech") or {}).get("kind", "")):
        return None
    return next(((t["amount"], t["capacity"]) for t in a.get("tanks") or () if t.get("fluid") in ("steam", None)), None)


def whole(k):
    return k if "@" in k else k + "@0"


async def ways(body, machine, put):
    """The listed recipes that take just what `put` is, in its shares: [({kind: how many}, {what goes in and is not used up}, the recipe)]."""
    want = {}
    for p in put:
        want[whole(p["what"])] = want.get(whole(p["what"]), 0) + p.get("count", 1)
    fits = []
    # (What goes in whatever its number is listed without one, and found only if asked for so: cobblestone in the macerator.)
    first = put[0]["what"]
    asked = [first] + [first.split("@")[0]] * ("@" in first and not first.startswith(("ore:", "any:", "~", "gregtech:gt.metaitem")))
    for r in [r for of in asked for r in (await body.attempt("recipes", of=of, limit=2000, **({"machine": machine} if machine else {}))).get("machines") or ()]:
        takes, moulds = {}, set()
        for w in r.get("takes") or ():
            if m := re.search(r"\[([^\[\]]+)\] \(not used up\)$", w):
                moulds.add(whole(m.group(1)))
            m = re.match(r"(\d+) .*\[([^\[\]]+)\]$", w)     # (A mould is "not used up", and has no number.)
            if m:
                k = m.group(2) if "@" in m.group(2) else next((w for w in want if w.split("@")[0] == m.group(2)), whole(m.group(2)))
                takes[k] = takes.get(k, 0) + int(m.group(1))
        if takes.keys() == want.keys() and len({want[k] / n for k, n in takes.items()}) == 1 and all(want[k] % n == 0 for k, n in takes.items()):
            fits.append((takes, moulds, r))
    return want, fits


async def doses(body, machine, put, tools=()):
    """([what one round takes], how many rounds `put` is, the steam of one). By the listed recipe: a bronze machine takes twice as long as it
    says, and 2 L for each EU (3 copper and a tin: 4 x 200 ticks x 15 = 12,000 L, as was seen). None for the steam if none fits: then a
    round is the least that keeps the shares, and waits for a full tank. `tools` lie in it too, the mould."""
    want, listed = await ways(body, machine, put)
    fits = [([{"what": k, "count": n} for k, n in takes.items()], next(want[k] // n for k, n in takes.items()), 4 * r["ticks"] * r["eut"])
            for takes, moulds, r in listed if not tools or moulds == {whole(k) for k in tools}]
    if fits:        # (Of several, which differ by the mould, the one that takes the most.)
        return max(fits, key=lambda f: f[1] * f[2])
    rounds = math.gcd(*want.values())
    return [{"what": k, "count": n // rounds} for k, n in want.items()], rounds, None


async def steamed(body, at, put, machine, store, leave, tools, beat):
    """Fed as the steam comes, by one who stands there, and alone at it: `beat` says that he is at it still. With `leave` the last of it is
    left to work, and all it made is left in it. What others had left in it is brought to the store."""
    dose, rounds, need = await doses(body, machine, put, tools)
    inputs, made, others, laid = {d["what"] for d in dose} | set(tools), {}, {}, False
    # (A mould that lies in it, and that he was not told of: put there by hand for just this work. It stays.)
    stays = set() if tools else {k for _, moulds, _ in (await ways(body, machine, put))[1] for k in moulds}
    name = lambda h: f"{h['id']}@{h['meta']}"

    async def lying():
        beat()
        return [h for h in (await window(body, at)).get("holds") or () if name(h) not in stays]

    async def look():
        """What the machine says of itself, and (the steam it has, room for)."""
        beat()
        a = await body.block(at, machine=True)
        if boiled(a) is None:
            await body.reach(at)
            a = await body.block(at, machine=True)
            if boiled(a) is None:
                raise Failed(f"the {machine or 'machine'} cannot be read: {a.get('note') or a.get('id')}", "unreachable")
        return a, boiled(a)

    async def home(over=True):
        """Into the store with all that came out of it, and with what is left over of what he brought."""
        has = (await body.pulse())["carries"]
        if back := [k for k in dict.fromkeys([*inputs, *made, *others]) if has.get(whole(k)) and (over or k not in inputs)]:
            await body.stow(store, back)

    async def clear():
        """All that lies in it out. (One of two slots taken, and half of each load went in and stayed: 3 copper ingots and 9 copper dust
        in the end, and nothing worked there any more.)"""
        for again in False, True:
            if not (take := [{"slot": h["slot"], "count": h["count"]} for h in await lying()]):
                return
            if again:
                # (His hands were full.)
                if not store:
                    return
                await home(over=laid)
                await body.reach(at)
            for k, n in (await window(body, at, take=take)).get("took", {}).items():
                others[k] = others.get(k, 0) + n

    async def idle(end):
        """Wait till it is done with what somebody else put in. If it stands still for want of steam, for as long as some comes."""
        still, best, news = 0, -1, time.monotonic()
        while still < 3 and time.monotonic() < end:
            a, (steam, _) = await look()
            if steam > best:
                best, news = steam, time.monotonic()
            waits = steam < LEAST and time.monotonic() - news < THIRST
            still = 0 if a["gregtech"].get("mMaxProgresstime") or waits else still + 1
            await body.sleep(.5 if still else 2, f"the {machine or 'machine'}")

    async def done(end):
        """Wait till it has worked off what is in it. How much steam it has then, and room for."""
        still = 0
        while True:
            a, steam = await look()
            if not a["gregtech"].get("mMaxProgresstime"):
                # (Between two rounds it stands still for a moment.)
                still += 1
                if still > 1 and not any(name(h) in inputs - set(tools) for h in await lying()):
                    return steam
                if still > 15:
                    raise Failed(f"the {machine or 'machine'} does not work at what is in it (its vent is shut, or it is not a recipe of its)", "other")
            else:
                still = 0
            if time.monotonic() > end:
                raise Failed(f"the {machine or 'machine'} was not done in {ROUND} s: it runs short of steam and begins again and again", "time")
            await body.sleep(2, f"the {machine or 'machine'}")

    async def out():
        take = [{"slot": h["slot"], "count": h["count"]} for h in await lying() if name(h) not in inputs]
        if take:
            for k, n in (await window(body, at, take=take)).get("took", {}).items():
                made[k] = made.get(k, 0) + n
            body.got(made=dict(made))

    async def enough():
        """How many rounds there is steam for, once there is for one."""
        best, news = -1, time.monotonic()
        while True:
            steam, most = await done(time.monotonic() + ROUND)
            one = min(MARGIN * need, 0.97 * most) if need else 0.97 * most
            if steam >= max(LEAST, one):
                return max(1, int(steam // one)) if need else 1
            if steam > best:
                best, news = steam, time.monotonic()
            if time.monotonic() - news > PATIENCE:
                raise Failed(f"no steam comes: {steam} L in the {machine or 'machine'}, and a round takes {need or most}. Is the boiler lit?", "time")
            await body.sleep(3, "steam")

    async def at_work():
        """How long what he leaves in it will take."""
        for _ in range(5):
            await body.sleep(1, f"the {machine or 'machine'}")
            gt = (await body.block(at, machine=True)).get("gregtech", {})
            each, inside = gt.get("mMaxProgresstime", 0), {}
            try:
                holds = (await window(body, at)).get("holds") or ()
            except Failed as e:         # (All of it is in, and that is not undone for want of a look: he does not say how long, then.)
                if e.kind in ("died", "busy"):
                    raise
                return {"ready_in": round((each - gt.get("mProgresstime", 0)) / 20 + 1), "running": bool(gt.get("isActive"))}
            for h in holds:
                if (k := f"{h['id']}@{h['meta']}") in inputs:
                    inside[k] = inside.get(k, 0) + h["count"]
            if each or not inside:      # (Between two rounds it stands still for a moment.)
                break
        one = (each - gt.get("mProgresstime", 0)) / 20
        # (How long till all of it is done, for whoever is to come for it: what waits in it, and what it is at.)
        more = max((inside.get(d["what"], 0) // d["count"] for d in dose), default=0) * each / 20
        return {"ready_in": round(one + 1), "running": bool(gt.get("isActive")), **({"done_in": round(one + more + 1)} if each or not inside else {})}

    left = rounds
    try:
        if await lying():
            await idle(time.monotonic() + ROUND)
            await clear()
        while left:
            body.say(f"the {machine or 'machine'}: {rounds - left} of {rounds} rounds, waiting for steam")
            k = min(left, await enough(), *(max(1, 64 // d["count"]) for d in dose))
            if left < rounds and not leave:
                await out()
            laid = True
            a = await window(body, at, put=[{**d, "count": d["count"] * k} for d in dose] + [{"what": m, "count": 1} for m in tools if left == rounds])
            if a.get("short"):
                raise Failed("; ".join(a["short"]), "full")
            left -= k
            body.got(rounds=rounds - left)
        if leave:
            told = await at_work()
        else:
            told = {}
            await done(time.monotonic() + ROUND)
            await out()
            await clear()
            if not made:
                raise Failed("it made nothing (not a recipe of its)", "other")
    except Failed as e:
        if e.kind not in ("died", "busy"):
            # (Nobody comes for what is in it now. What it is still at comes out if it is soon done.)
            for bring in (lambda: done(time.monotonic() + 60), out, clear) if laid else ():
                try:
                    await bring()
                except Failed as f:
                    if f.kind in ("died", "busy"):
                        raise
            if store:
                try:
                    await home()
                except Failed as f:
                    if f.kind in ("died", "busy"):
                        raise
        raise
    except asyncio.CancelledError:
        if laid and tools:
            # (Called away: the mould at least comes along. In there nobody would know of it, and one more would be made.)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(rescue(body, at, tools), 5)
        raise
    if store and not leave:
        await home()
    elif store and others:
        try:
            await home()
        except Failed as f:     # (What he was sent for is in, and at work.)
            if f.kind in ("died", "busy"):
                raise
    return told


async def rescue(body, at, tools):
    if take := [{"slot": h["slot"], "count": 1} for h in (await window(body, at)).get("holds") or () if f"{h['id']}@{h['meta']}" in tools]:
        await window(body, at, take=take)


async def run(body, at, put=(), machine=None, take=None, store=None, leave=False, wait=600, tools=()):
    need = {}
    # (A mould named in both would be put in twice: the second found no room, and the round was broken off.)
    put = [p for p in put if p["what"] not in tools]
    if store and put:
        await body.come_to(store)
        put = await one_sort(body, store, put)
    for p in put:
        need[p["what"]] = need.get(p["what"], 0) + p.get("count", 1)
    for k in tools:
        need.setdefault(k, 1)
    before = {}
    if store and need:
        carried, _, _ = await body.stock(store, *need)
        before = await body.fetch(store, {k: n - carried[k] for k, n in need.items()})
    if need:
        have = await body.counts(need)
        lack = {k: n - have[k] for k, n in need.items() if have[k] < n}
        if lack:
            if store:
                await body.stow(store, before)
            raise Failed("not at hand: " + ", ".join(lack), "missing", lack)
    if machine == "cauldron" or (await body.block(at)).get("id") == "minecraft:cauldron":
        body.say("washing")
        return await wash(body, at, put, store, before)
    if put and not take:
        await body.reach(at)
        if boiled(await body.block(at, machine=True)):
            async with body.turn("machine %s %s %s" % tuple(at)) as beat:
                return await steamed(body, at, put, machine, store, leave, tools, beat)
    put = [*put, *({"what": k, "count": 1} for k in tools)]
    body.say(f"loading the {machine or 'machine'}")
    stood = {}  # (what was in it before is not ours to take back)
    lay = {}  # (slot: what lay there: its battery, its circuit)
    for h in (await window(body, at))["holds"]:
        k = f"{h['id']}@{h['meta']}"
        stood[k] = stood.get(k, 0) + h["count"]
        lay[h["slot"]] = (k, h["count"])
    # (Some of the same lies in it still, of a load before: it counts, and only what a stack leaves room for goes in.)
    over = {}
    for i, p in enumerate(put):
        there = sum(n for k, n in lay.values() if k == p["what"] and "slot" not in p)
        if 0 < 64 - there < p.get("count", 1):
            over[p["what"]] = p["count"] - (64 - there)
            put = [*put[:i], {**p, "count": 64 - there}, *put[i + 1:]]
    try:
        a = await window(body, at, put=moves(put))
        if a.get("short"):
            raise Failed("; ".join(a["short"]), "full")
    except Failed:
        # Half loaded is of no use to anybody: what did go in comes out again.
        for h in (await window(body, at))["holds"]:
            k = f"{h['id']}@{h['meta']}"
            more = h["count"] - stood.get(k, 0)
            stood[k] = max(0, -more)
            if more > 0:
                try:
                    back = await window(body, at, take=[{"slot": h["slot"], "count": more}])
                except Failed as f:     # (The rest of it comes out all the same.)
                    back = f.answer or {}
                for w, n in (back.get("took") or {}).items():
                    before[w] = before.get(w, 0) + n
        if store and before:
            await body.stow(store, before)
        raise
    ours = {*a["put"], *tools}
    if store and over:
        await body.stow(store, over)
    gt = (await body.block(at, machine=True)).get("gregtech", {})
    left = max(0, gt.get("mMaxProgresstime", 0) - gt.get("mProgresstime", 0)) / 20
    if leave:
        return {"ready_in": round(left + 1), "running": bool(gt.get("isActive"))}
    mine = {whole(p["what"]) for p in put} - {whole(k) for k in tools}

    async def lying():
        """What lies in it that did not before: (the slot, its kind, how many more)."""
        out = []
        for h in (await window(body, at))["holds"]:
            k = f"{h['id']}@{h['meta']}"
            n = h["count"] - (lay[h["slot"]][1] if lay.get(h["slot"], ("",))[0] == k else 0)
            if n > 0 and k not in tools:
                out.append((h["slot"], k, n))
        return out

    async def dark():
        """Out of a machine without power comes what it has made and what it has not begun; the words for it."""
        out = await lying()
        took = (await window(body, at, take=[{"slot": s, "count": n} for s, _, n in out])).get("took", {}) if out else {}
        body.got(made={k: n for k, n in took.items() if k not in mine})
        if store and took:
            await body.stow(store, took)
        return f"the {machine or 'machine'} has no power: {sum(n for k, n in took.items() if k in mine)} of what was put in came back unworked"

    try:
        waited, still = 0, 0
        while True:
            gt = (await body.block(at, machine=True)).get("gregtech", {})
            # (An electric one that runs short of power goes out for five seconds, keeps what it is at and begins it again, by GregTech's code:
            # who took it for done brought home half. Nor does it begin the next piece without power.)
            wired = gt.get("kind", "").startswith("MTEBasicMachine")
            still = 0 if gt.get("isActive") or wired and gt.get("mMaxProgresstime") else still + 1
            if still and waited >= 3 and not (wired and any(k in mine for _, k, _ in await lying())):
                break
            if still > DARK or wired and waited >= wait:
                raise Failed(await dark(), "time")
            if waited >= wait:
                raise Failed(f"the machine was not done in {wait} s", "time")
            await body.sleep(1, f"the {machine or 'machine'}")
            waited += 1
        holds = (await window(body, at))["holds"]
        if take:
            out = moves(take)
        else:
            out = [{"slot": h["slot"], "count": h["count"]} for h in holds
                   if f"{h['id']}@{h['meta']}" not in ours and lay.get(h["slot"]) != (f"{h['id']}@{h['meta']}", h["count"])]
        if not out:
            raise Failed("it made nothing (no power, or not a recipe of its)", "other")
        made = (await window(body, at, take=out))["took"]
        body.got(made=made)
        if back := [{"slot": h["slot"], "count": 1} for h in holds if f"{h['id']}@{h['meta']}" in tools and lay.get(h["slot"]) != (f"{h['id']}@{h['meta']}", h["count"])]:
            await window(body, at, take=back)
    except (Failed, asyncio.CancelledError) as e:
        # (The mould comes along whatever happened: in there nobody would know of it, and one more would be made.)
        if tools and getattr(e, "kind", None) not in ("died", "busy"):
            with contextlib.suppress(Exception):
                await asyncio.wait_for(rescue(body, at, tools), 5)
                if store and isinstance(e, Failed):
                    await body.stow(store, tools)
        raise
    if store:
        await body.stow(store, {**made, **dict.fromkeys(tools, 1)})
    return {}
