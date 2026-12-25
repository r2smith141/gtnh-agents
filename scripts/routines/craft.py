"""Make a thing by hand, with what the store holds for it; the thing made, what is left over and borrowed tools go back."""
from gtnh import Failed


async def run(body, what, count=1, store=None, table=None, using=None, keep=False):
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

    made, e = {}, None
    try:
        if store:
            await body.come_to(store)
            # A way whose parts are at hand already, before the mod works one out from the raw stuff.
            for need, makes in await body.ingredients(what):
                rounds = -(-count // makes)
                carried, stored, _ = await body.stock(store, *need)
                want = {k: (1 if "metatool" in k or "craftingTool" in k else n * rounds) for k, n in need.items()}
                if all(carried[k] + stored[k] >= n for k, n in want.items()):
                    await fetch({k: n - carried[k] for k, n in want.items()})
                    break
        if table:
            await body.reach(table)
        for tries in range(8):
            body.say(f"making {count} {what}")
            a = await body.attempt("craft", what=what, count=count, using=using)
            if a.get("ok"):
                made = a["gained"]
                body.got(made=a["made"])
                return {"made": a["made"], "gained": made}
            e = Failed(a["error"], a["kind"], a["lacks"], a)
            if e.kind != "missing" or not e.lacks or not store:
                raise e
            body.say("fetching " + ", ".join(f"{n} {k}" for k, n in e.lacks.items()))
            got = await fetch(e.lacks)
            if table and got:
                await body.reach(table)
            if not got:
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
    finally:
        body.say("putting back what is left")
        if not (body.run and body.run.ending):
            await back([] if keep else made)
