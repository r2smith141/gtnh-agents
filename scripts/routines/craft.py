"""Make a thing by hand, with what the store holds for it; the thing made, what is left over and borrowed tools go back."""
import math
import time

from gtnh import Failed, bench

TABLE = bench.TABLE


async def run(body, what, count=1, store=None, table=None, using=None, keep=False, parts=None):
    # parts: {kind: how many} that it is to be made of, all of it together, tools too; without them, the first way that the store has the things for
    fetched, before = {}, (await body.pulse())["carries"]

    async def fetch(need):
        got = await body.fetch(store, need)
        for k, n in got.items():
            fetched[k] = fetched.get(k, 0) + n
        return got

    async def back(also=()):
        if store:
            # (A worn tool has another number than it came with: by its kind, whatever the number.)
            now = (await body.pulse())["carries"]
            carried = {k.rsplit("@", 1)[0] for k in now}
            tools = {k.rsplit("@", 1)[0] for k in fetched if "metatool" in k} & carried
            # (What was made on the way is not of 'fetched': by what there is more of than there was.)
            more = [k for k, n in now.items() if n > before.get(k, 0) and (k in also or not any(k == m for m in made))]
            if put := [*dict.fromkeys([*(k for k in fetched if k in now), *more, *tools])]:
                await body.stow(store, put)

    made, e, benched, crafting = {}, None, {}, body.memory("crafting")  # {who is at it now: since when}
    had = None
    try:
        if store:
            await body.come_to(store)
            # A way whose parts are at hand already, before the mod works one out from the raw stuff.
            if parts:
                # (Of these and of nothing else: what the store was last seen to hold may be gone, and the mod would ask for the
                # first way in its list then, a giant's log for planks. As many are made as there are parts for.)
                want = {k: (1 if "metatool" in k or "craftingTool" in k else n) for k, n in parts.items()}
                carried = await body.counts(want)
                await fetch({k: n - carried[k] for k, n in want.items()})
                carried = await body.counts(want)
                times = math.gcd(count, *(n for k, n in parts.items() if want[k] == n))
                share = min(carried[k] * times // n for k, n in want.items())
                if share < 1:
                    lacks = {k: n - carried[k] for k, n in want.items() if carried[k] < n}
                    raise Failed(f"others have taken what {what} was to be made of: missing " + ", ".join(f"{n} {k}" for k, n in lacks.items()), "missing", lacks)
                count = count // times * min(times, share)
            for need, makes in [] if parts else await body.ingredients(what):
                rounds = -(-count // makes)
                carried, stored, _ = await body.stock(store, *need)
                want = {k: (1 if "metatool" in k or "craftingTool" in k else n * rounds) for k, n in need.items()}
                if all(carried[k] + stored[k] >= n for k, n in want.items()):
                    await fetch({k: n - carried[k] for k, n in want.items()})
                    break
            # The store's own table, put up for good, before the mod makes one more of the planks that are for the thing itself.
            if not table and await body.takes_table(what):
                table = await bench.stand(body, store)
        if table:
            await body.reach(table)
        had, done = await body.count(what), 0
        for tries in range(8):
            body.say(f"making {count} {what}")
            crafting[body.name] = time.time()
            a = await body.attempt("craft", what=what, count=count - done, using=using)
            crafting.pop(body.name, None)
            if a.get("ok"):
                made = a["gained"]
                body.got(made=done + a["made"])
                return {"made": done + a["made"], "gained": made}
            e = Failed(a["error"], a["kind"], a["lacks"], a)
            # (A tool that wore out in the making is told as "tool", and what it takes as ever: the next one, for what is left to be made.)
            if e.kind not in ("missing", "tool") or not e.lacks or not store:
                raise e
            # (A tool that broke on the way: what was made till then counts.)
            done = max(0, min(count - 1, await body.count(what) - had))
            if "takes a crafting table" in e.why and not benched:
                # One out of the store, carried and brought back; those who craft beside us may have it for the moment.
                for _ in range(10):
                    if benched := await fetch({TABLE: 1}):
                        break
                    if not any(time.time() - t < 60 for t in crafting.values()):
                        break
                    await body.sleep(2, "a crafting table")
                if benched:
                    continue
            body.say("fetching " + ", ".join(f"{n} {k}" for k, n in e.lacks.items()))
            got = await fetch(e.lacks)
            if table and got:
                await body.reach(table)
            if not got:
                if done and all("craftingTool" in k or "metatool" in k for k in e.lacks):
                    # No other to go on with. The rest is a job for whoever has a new one.
                    now = (await body.pulse())["carries"]
                    made = {k: n - before.get(k, 0) for k, n in now.items() if n > before.get(k, 0) and k not in fetched}
                    body.got(made=done)
                    return {"made": done, "gained": made}
                # Not in the store as it is: made of what the store has, if it can be.
                for k, n in e.lacks.items():
                    if k == what:
                        raise e
                    try:
                        await body.do("ensure", items={k: n + await body.count(k)}, store=store, table=table, gather=False, smelt=False)
                    except Failed as f:
                        if f.kind in ("died", "busy"):
                            raise
                        raise Failed(f"{e.why}; {f.why}", "missing", f.lacks or e.lacks) from f
        raise Failed(f"8 times fetched, and still lacking for {what}", "missing", e.lacks)
    except Failed as f:
        # (What was made till then is brought home, and told, so that nobody makes it a second time: 54 rods were asked for, a file broke after
        # 43, and the next try made 54 more. By these words the scheduler asks for the rest only.)
        if had is None or f.kind in ("died", "busy") or (n := min(count, await body.count(what) - had)) < 1:
            raise
        body.got(made=n)
        raise Failed(f"{n} of {count} were made: {f.why}", f.kind, f.lacks, f.answer) from f
    finally:
        body.say("putting back what is left")
        if not (body.run and body.run.ending):
            await back([] if keep else made)
        crafting.pop(body.name, None)
