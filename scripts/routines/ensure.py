"""Hold these things: out of the store, else made, else smelted, else got out of the world where some has been seen.
'sources' says what block a thing comes of where its name does not: {"minecraft:flint": "minecraft:gravel"}."""
from gtnh import Failed


async def run(body, items, store=None, table=None, furnaces=None, gather=True, smelt=True, sources=None, scout=0):
    short, why, sources = {}, [], sources or {}

    async def lacking(kind, n):
        return n - await body.count(kind)

    async def hold(kind, n, above):
        """Come to carry n of a kind; how many are still lacking. 'above': what this is for, so that nothing is made of itself."""
        body.say(f"getting {n} {kind}")
        need, circle = await lacking(kind, n), False
        if need > 0 and store:
            await body.come_to(store)
            await body.fetch(store, {kind: need})
            need = await lacking(kind, n)
        if need <= 0:
            return 0
        if len(above) < 6 and kind not in above:
            # The mod works out the chain from what is carried, and says what raw stuff is short for it.
            for tries in range(4):
                if table or store:
                    await body.come_to(table or store)
                a = await body.attempt("craft", what=kind, count=need)
                need = await lacking(kind, n)
                if need <= 0:
                    return 0
                e = a.get("lacks")
                if not e:
                    break
                got = True
                for k, m in e.items():
                    # (Diamonds of a block of diamonds, and that of diamonds: no way to come by either.)
                    if k == kind or k in above:
                        got, circle = False, True
                        continue
                    # (Lacks tell how many more than are carried.)
                    if await hold(k, m + await body.count(k), above + (kind,)) > 0:
                        got = False
                if not got:
                    break
            r = await body.attempt("recipes", what=kind, limit=4) if smelt else {}
            for way in r.get("furnace", []):
                raw = way["of"].split(" (")[0]
                raw = raw if raw.startswith("ore:") else raw[raw.rfind("[") + 1:].rstrip("]")
                if raw in above or await hold(raw, need, above + (kind,)) > 0:
                    continue
                try:
                    await body.do("smelt", what=raw, count=need, store=None, furnaces=furnaces or store)
                except Failed as f:
                    if f.kind in ("died", "busy"):
                        raise
                    why.append(f"smelting {raw}: {f.why}")
                need = await lacking(kind, n)
                if need <= 0:
                    return 0
        if gather:
            block = sources.get(kind) or sources.get(kind.partition("@")[0]) or kind
            if block != kind or scout or await body.find(block, radius=96, limit=1):
                a = await body.attempt("gather", what=block, count=need, want=kind if block != kind else None, radius=96)
                if a.get("ok") is False and a["kind"] == "unseen" and scout:
                    try:
                        await body.do("scout", what=block, far=scout)
                        a = await body.attempt("gather", what=block, count=need - a.get("got", 0), want=kind if block != kind else None, radius=96)
                    except Failed as f:
                        if f.kind in ("died", "busy"):
                            raise
                if a.get("ok") is False:
                    why.append(f"{block}: {a['error']}")
        need = max(0, await lacking(kind, n))
        if need and (not circle or kind in made_of):
            # (The rawest of what is short is the news, not all that was to be made of it.)
            if not any(k in short for k in above) and not raws(kind):
                short[kind] = max(need, short.get(kind, 0))
            made_of.setdefault(above[-1] if above else None, set()).add(kind)
        return need

    made_of = {}

    def raws(kind):
        return kind in made_of

    held = {}
    for kind, n in items.items():
        await hold(kind, n, ())
        held[kind] = await body.count(kind)
        body.got(held=held)
    lack = {k: n - held[k] for k, n in items.items() if held[k] < n}
    if lack:
        raise Failed("still short: " + ", ".join(f"{n} {k}" for k, n in lack.items()) + "; for want of " + ", ".join(f"{n} {k}" for k, n in (short or lack).items())
                     + ("; " + "; ".join(why[-3:]) if why else ""), "missing", short or lack)
    return {"held": held}
