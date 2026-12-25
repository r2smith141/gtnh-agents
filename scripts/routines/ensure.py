"""Hold these things: out of the store, else made, else smelted, else got out of the world where some has been seen.
'sources' says what block a thing comes of where its name does not: {"minecraft:flint": "minecraft:gravel"}."""
import math

from gtnh import Failed

FAR = 40  # (What getting a block out of the world costs, against one of a thing at hand.)
DEEP, WIDE = 4, 6  # how many makings deep a way is reckoned, and how many of the likeliest ways of each thing are followed


async def run(body, items, store=None, table=None, furnaces=None, gather=True, smelt=True, sources=None, scout=0):
    short, why, sources = {}, [], sources or {}

    known = {"ways": {}, "about": {}, "at": {}, "bad": set()}

    def raw_of(way):
        raw = way["of"].split(" (")[0]
        return raw if raw.startswith("ore:") else raw[raw.rfind("[") + 1:].rstrip("]")

    async def ways_of(kind):
        """How it is made by hand and what is smelted to it, asked once: ([({kind: n}, makes)], [raw])."""
        if kind not in known["ways"]:
            r = await body.attempt("recipes", what=kind, limit=1) if smelt else {}
            try:
                by_hand = await body.ingredients(kind, limit=600)
            except Failed as f:
                if f.kind in ("died", "busy"):
                    raise
                by_hand = []
            known["ways"][kind] = (by_hand, [raw_of(w) for w in r.get("furnace", [])])
        return known["ways"][kind]

    async def at_hand(kinds):
        """How many of each are carried and in the store together."""
        if new := [k for k in dict.fromkeys(kinds) if k not in known["at"]]:
            for i in range(0, len(new), 100):
                some = new[i:i + 100]
                carried, stored = (await body.stock(store, *some))[:2] if store else (await body.counts(some), {})
                known["at"].update({k: carried.get(k, 0) + stored.get(k, 0) for k in some})
        return known["at"]

    async def about(kind):
        """Whether some of it has been seen in the world that is nobody's."""
        if not gather:
            return False
        block = sources.get(kind) or sources.get(kind.partition("@")[0]) or kind
        if block not in known["about"]:
            hits = await body.attempt("find", what=block, radius=96, limit=4)
            known["about"][block] = any(not h.get("built") for h in hits.get("nearest", []))
        return known["about"][block]

    async def cost(kind, n, above):
        """What it takes to come by so many: nothing for what is at hand; without end where no way is known."""
        need = n - (await at_hand([kind]))[kind]
        if need <= 0:
            return 0
        if await about(kind):
            return FAR + need
        if len(above) >= DEEP or kind in above:
            return math.inf
        best = (await best_way(kind, need, above))[0]
        for raw in (await ways_of(kind))[1][:WIDE]:
            if raw not in above:
                best = min(best, 10 + need + await cost(raw, need, above + (kind,)))
        return best

    async def best_way(kind, need, above):
        """The cheapest way to make it by hand: (cost, {kind: n} for all of it)."""
        ways = [({k: (1 if "metatool" in k or "craftingTool" in k else m * -(-need // makes)) for k, m in w.items()}, makes)
                for w, makes in (await ways_of(kind))[0] if not any(k == kind or k in above for k in w)]
        have = await at_hand([k for w, _ in ways for k in w])
        # (First those the least is wanting for. Of hundreds of ways most want what nobody here has seen.)
        seen, order = [], []
        for w, _ in ways:
            if w in seen:
                continue
            seen.append(w)
            lack = [k for k, m in w.items() if have[k] < m]
            if (kind, tuple(sorted(w))) not in known["bad"]:
                order.append((len(lack), sum(max(0, m - have[k]) for k, m in w.items()), len(order), w))
        order.sort(key=lambda o: o[:3])
        near = [o for o in order if o[0] == 0][:1] or order
        if near and near[0][0]:
            # (Besides the first few, those whose every part grows or lies about here.)
            near = order[:WIDE] + [o for o in order[WIDE:60] if all([have[k] >= m or await about(k) for k, m in o[3].items()])][:WIDE]
        best = (math.inf, None)
        for *_, w in near:
            c = 1
            for k, m in w.items():
                c += await cost(k, m, above + (kind,))
                if c >= best[0]:
                    break
            if c < best[0]:
                best = (c, w)
        return best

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
                # The mod names what its first way lacks, and the pack has hundreds: of them all the one that can be gone from here.
                known["at"].clear()
                way = (await best_way(kind, need, above))[1]
                if way:
                    parts = sorted(way.items(), key=lambda p: known["at"].get(p[0], 0) >= p[1])
                    if not [k for k, m in parts if await hold(k, m, above + (kind,)) > 0]:
                        a = await body.attempt("craft", what=kind, count=need, using=parts[0][0])
                        if a.get("ok") is False:
                            a = await body.attempt("craft", what=kind, count=need)
                        need = await lacking(kind, n)
                        if need <= 0:
                            return 0
                    known["bad"].add((kind, tuple(sorted(way))))
                    continue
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
                raw = raw_of(way)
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
