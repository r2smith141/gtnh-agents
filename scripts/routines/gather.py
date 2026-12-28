"""Get a number of something out of the world, going to look for it if need be, and put it in the store.
'tools': kinds it takes; what is not carried of them is fetched from the store, and brought back after.
'worn': {kind: [id@meta of those that count for none, having too few uses left]}; 'fresh': {kind: the one to fetch for it}.
'quiet': so many seconds at the place without one more of it, and he comes home with what he has: more for what breaks slowly.
Resin out of rubber wood is tapped (tap.py), and no tree felled for it: one felled gives next to none, and no more ever after.
'avoid': [[x0, z0, x1, z1], ...], where nothing is gathered, nor within a few blocks of it: lava, an oil pool."""
from gtnh import Failed
from gtnh.body import LOOSE, POCKET, near as close

LONG = True  # (Fed first, and with food along.)

# What lies in lake beds: dug under two deep of water, three drowned in five minutes (2026-12-25). So only from the lake's top up, and
# (there are ponds higher up) none with water on it: `body.dry`.
FEW = 4  # (So many in sight are worth staying for where he stands, far from the store.)
CLIMB, SPARE = 8, 32  # (Blocks to climb trees with, fetched before going for logs if the store has so many.)

BARE, OVER = 45, 5  # (Seconds without a log for one who has no blocks to climb with; how high over his feet he reaches without.)
ABOUT = 32  # (So far about the place he is told of he looks for logs: from a poor one they strayed 60 blocks, to the edge of the oil.)

DRY = [62, 255]
HUNGRY = 6  # (From so little food on he eats before he goes on, or goes home.)


NARROW = 8  # (No nearer than that to what is to be kept away from.)
RUBBER, RESIN = "IC2:blockRubWood", "IC2:itemHarz"
ANY, PLAIN = "ore:logWood", ["minecraft:log", "minecraft:log2"]


def gap(p, boxes):
    """How many blocks a place is from the nearest of these stretches, the longer way of the two."""
    return min((max(b[0] - p[0], p[0] - b[2], b[1] - p[2], p[2] - b[3], 0) for b in boxes), default=1e9)


async def resin(body, what, count, near, radius, store, avoid):
    """By the treetap that he carries by now. What there is of it at the place is good, though it be less than was asked for."""
    try:
        return await body.run.routines.bind("tap", {"count": count, "near": near, "radius": min(radius, 48), "store": store, "avoid": list(avoid)})(body)
    except Failed as f:
        # (Worn out on the way, the treetap ends it as the last wet spot does: what came till then is in the store.)
        got = body.result.get("got")
        if got and (f.kind == "unseen" and near or f.kind == "missing"):
            return {"got": got}
        if f.kind != "unseen" or not near:
            raise
        if near == store or not (await body.attempt("find", what=what, radius=min(radius, 48) + 16, limit=1)).get("nearest"):
            raise
        # (There are trees, tapped out: nobody need look for the first one. In these words the next is sent to others.)
        raise Failed(f"nothing new of resin at {' '.join(str(round(v)) for v in near)}, it was tapped out: {f.why}", "unreachable", answer=f.answer)


async def run(body, what, count, want=None, near=None, radius=64, scout=0, store=None, y=None, tools=None, worn=None, fresh=None, quiet=150, avoid=()):
    got, gained, looked, lent, climbs = 0, {}, 0, {}, 0
    logs = any(k.split(":")[-1].startswith("log") for k in what.split("|"))
    raw = str(want).startswith("gregtech:gt.metaitem.03@")
    loose = any(k.split("@")[0] in LOOSE for k in what.split("|"))
    if loose:
        y = y or DRY
        if near and near[1] < y[0]:
            # (The place he was given is under water: the dry one nearest to it, of those seen.)
            seen = (await body.order("find", what=what, radius=96, y=y, limit=200)).get("nearest") or ()
            dry = [h["at"] for h in seen if not h.get("built") and gap(h["at"], avoid) >= NARROW]
            near = min(dry, key=lambda p: sum((a - b) ** 2 for a, b in zip(p, near))) if dry else [near[0], y[0], near[2]]

    async def give_back():
        # (Worn, it has another number than it came with; worn out, there is none to bring.)
        kinds = {k.rsplit("@", 1)[0] for k in lent}
        if left := [k for k in (await body.pulse())["carries"] if k.rsplit("@", 1)[0] in kinds]:
            await body.stow(store, left)

    async def in_sight(reach):
        """What is seen of it: (where it may be got, whether there is any at all). Small ore gives crushed ore or dust, never raw ore."""
        seen = (await body.attempt("find", what=what, radius=reach, limit=200, **({"y": y} if y else {}))).get("nearest") or ()
        return [h["at"] for h in seen if not h.get("built") and not (h.get("id") == RUBBER and ANY in what.split("|")) and gap(h["at"], avoid) >= NARROW and not (raw and str(h.get("label")).startswith("Small "))], bool(seen)

    async def blocks():
        """Whether he has blocks to climb with, dug where he stands if need be: a pillar or two and the eight he set out with are gone."""
        if (n := await body.count(POCKET)) < CLIMB // 2:
            body.say("digging a few blocks to climb with")
            feet = int((await body.pulse())["pos"][1])
            await body.attempt("gather", what="minecraft:dirt|minecraft:grass", want="minecraft:dirt", count=CLIMB - n, radius=16, y=[feet - 3, feet + 3])
            n = await body.count(POCKET)
        return n > 0

    async def woods():
        """What he fells: any wood seen about where he stands but rubber wood, which counts as "ore:logWood" too and is there to be tapped."""
        if ANY not in what.split("|"):
            return what
        seen = (await body.attempt("find", what=what, radius=96, limit=200)).get("nearest") or ()
        return "|".join(dict.fromkeys([k for k in what.split("|") if k != ANY] + PLAIN + [i for h in seen if (i := h.get("id")) and i != RUBBER]))

    told, asked = near, what
    if logs and told and not scout:
        radius = min(radius, ABOUT)
    if store and not near:
        # (Told of no place: about himself, but from far off only if he sees some there, a grove or a garden; else about the store.
        # One far off saw no stone, and scouts were sent for it.)
        near = (await body.state())["pos"]
        if not close(near, store, radius) and len((await in_sight(min(radius, 96)))[0]) < min(count, FEW):
            near = store
    if raw and not told and not scout:
        if near is store and store:
            await body.come_to(store)
        good, any_ = await in_sight(96)
        if good:
            near = good[0]
        elif any_:
            raise Failed(f"no {what} has been seen within 96 blocks but small ore, which gives none raw, or in ground to keep away from", "unseen")

    async def lacks(kinds):
        worn_out = await body.counts(all_worn) if (all_worn := [i for k in kinds for i in (worn or {}).get(k, ())]) else {}
        return {k: 1 for k, n in (await body.counts(kinds)).items() if n <= sum(worn_out[i] for i in (worn or {}).get(k, ()))}

    if tools and (lack := await lacks(tools)):
        if store:
            body.say("fetching " + ", ".join(lack))
            await body.come_to(store)
            lent = await body.fetch(store, {(fresh or {}).get(k, k): 1 for k in lack})
        if lack := await lacks(lack):
            if lent:
                await body.stow(store, lent)
            raise Failed("no tool for it: " + ", ".join(lack), "missing", lack)
    if str(want).split("@")[0] == RESIN and what.split("@")[0] == RUBBER:
        try:
            told = await resin(body, what, count, near, radius, store, avoid)
        except Failed as f:
            if lent and f.kind not in ("died", "busy"):
                await give_back()
            raise
        if lent:
            await give_back()
        return told
    if store and logs and close((await body.pulse())["pos"], store, 48):
        await body.pocket(store, count=CLIMB, spare=SPARE)
    def heard(n):
        body.got(got=got + n)
        body.say(f"gathering {want or what}: {got + n} of {count}")

    try:
        while got < count:
            if (await body.pulse()).get("food", 20) <= HUNGRY:
                # (Fed before he set out, but that may be long ago.)
                try:
                    await body.provide(store)
                except Failed as f:
                    if f.kind in ("died", "busy"):
                        raise
                if got and store and (await body.pulse()).get("food", 20) <= HUNGRY:
                    body.say("hungry, and nothing to eat along: home with what there is")
                    break
            body.say(f"gathering {want or what}: {got} of {count}")
            # (By the half hundred, so that full hands are emptied in time.)
            low = y
            if logs and (not near or close((await body.pulse())["pos"], near, 24)) and not await blocks():
                # (None to be had: only what he reaches from the ground.)
                low = [(y or (0, 255))[0], min((y or (0, 255))[1], int((await body.pulse())["pos"][1]) + OVER)]
            reach = radius
            if avoid:
                # (He digs anywhere within so many blocks of the place. So the place is outside, and the way about it ends before it.)
                if not near or gap(near, avoid) < NARROW and near is not told:
                    near = store or (await body.pulse())["pos"]
                if gap(near, avoid) < NARROW:
                    raise Failed(f"{[round(v) for v in near]} is in ground to keep away from, or right by it", "args")
                reach = min(radius, int(gap(near, avoid)))
            if logs:
                asked = await woods()
            a = await body.dry(what, min(count - got, 48), want=want, near=near, radius=reach, y=y, heard=heard,
                               keep=lambda c: gap(c, avoid) >= NARROW) if loose else await body.get(what=asked, count=min(count - got, 48), want=want, near=near, radius=reach, y=low, quiet=quiet,
                               bare=BARE if logs else None, heard=heard)
            got += a.get("got", 0)
            if not want and not a.get("broken") and "changed under the dig" in a.get("error", ""):
                # (A plant that gives at a touch and stays standing, as wild cotton does: none broken, but what it gave is in the hand.)
                got += max(0, sum(a.get("gained", {}).values()) - a.get("got", 0))
            for k, n in a.get("gained", {}).items():
                gained[k] = gained.get(k, 0) + n
            body.got(got=got, gained=gained)
            if a.get("ok") or got >= count:
                if store and got < count and await body.free_slots() < 6:
                    await body.stow(store, gained)
                continue
            if a["kind"] == "unseen" and logs and set((await woods()).split("|")) - set(asked.split("|")):
                # (The place was far off, and what wood stands there he has seen only now that he is there.)
                continue
            if a["kind"] == "unseen" and scout and looked < 6:
                looked += 1
                body.say(f"looking for {what}")
                near = (await body.order("explore", what=what, far=scout, y=y))["nearest"][0]["at"]
                continue
            if a["kind"] == "full" and store and gained and a.get("got"):
                # (Only if some came: with hands full of other things he would go to and fro for ever.)
                await body.stow(store, gained)
                continue
            if a["kind"] == "time" and a.get("got"):
                continue
            if a.get("stalled"):
                if logs and climbs < 3 and not await body.count(POCKET):
                    climbs += 1
                    continue
                # Down from where he stands, and home with what he has.
                body.say("coming away: nothing new comes of it here")
                try:
                    if store and gained:
                        await body.stow(store, gained)
                    elif store or told:
                        await body.come_to(store or told)
                except Failed as f:
                    if f.kind in ("died", "busy"):
                        raise
                    # (What stopped him stays the news: by it the next one is sent elsewhere.)
                    raise Failed(f"{a['error']}; and then: {f.why}", a["kind"], answer=a)
            if a["kind"] == "unseen" and logs and told and list(told) != list(store or ()):
                # (Others stand elsewhere: nobody need look for the first tree.)
                if store and gained:
                    await body.stow(store, gained)
                if not got and ANY in what.split("|") and (await body.attempt("find", what=RUBBER, radius=radius, limit=1)).get("nearest"):
                    # (In these words the scheduler sends the next ones to other trees for a while, and not here again.)
                    raise Failed(f"nothing new of {what} at {' '.join(str(round(v)) for v in told)}, it was rubber trees, which are left to be tapped", "unreachable", answer=a)
                raise Failed(f"no more logs within {radius} blocks of the place", "unreachable", answer=a)
            raise Failed(a["error"], a["kind"], answer=a)
    except Failed as f:
        if lent and f.kind not in ("died", "busy"):
            await give_back()
        raise
    finally:
        body.say("done gathering")
    if store:
        body.say("putting it in the store")
        await body.stow(store, gained)
        if lent:
            await give_back()
    return {"got": got}
