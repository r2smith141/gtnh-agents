"""Take down the treetops left hanging where the trunks were cut: those whose lowest log is more than 'high' blocks over the ground,
the nearest to 'near' first, 'crowns' of them at most. Trees that still stand are left alone. One with no open ground under it (over
what somebody built or claimed, where no pillar may stand) comes after all others.

To each log the mod reckons a way, breaks through leaves and builds up under itself, which is slow. So nobody goes up without
blocks in hand, and a crown that takes more than 'most' seconds is given up, and not tried again for two hours."""
import asyncio
import time

from gtnh import Failed
from gtnh.body import POCKET

LONG = True  # (Fed first, and with food along.)
LOGS = "ore:logWood"
FILL, LEAST, SPARE = 16, 8, 32      # blocks to climb with: so many fetched, so many needed, so many the store has to have
AGAIN = 7200                        # seconds till a crown given up is tried again
EACH = 30                           # seconds for one log: a way reckoned longer is hardly ever found, and all agents share the time for it
GRACE = 5                           # seconds more, for one who has the way and is about to break it
ASIDE = 3                           # a log so much farther to the side is another pillar's
FIGURES = "0123456789abcdefghijklmnopqrstuvwxyz"


def crowns_of(logs):
    """The logs in heaps: those with no more than one block between them are of one tree."""
    left, out = set(logs), []
    while left:
        todo = [left.pop()]
        heap = list(todo)
        while todo:
            x, y, z = todo.pop()
            for q in [q for q in left if max(abs(q[0] - x), abs(q[1] - y), abs(q[2] - z)) <= 2]:
                left.remove(q)
                heap.append(q)
                todo.append(q)
        out.append(heap)
    return out


async def broken(body, at, seconds):
    """A block broken, or given up. (The mod looks at the time only between one reckoning and the next, and a single one may go on
    for minutes: told to stop, it leaves off at once.)"""
    try:
        return await asyncio.wait_for(body.attempt("break", at=list(at), ticks=int(seconds * 20)), seconds + GRACE)
    except asyncio.TimeoutError:
        await body.attempt("stop")
        return {"ok": False, "kind": "time", "error": f"no way found within {seconds:.0f} s"}


async def run(body, near, store=None, radius=32, crowns=3, most=240, high=5):
    store = store or near
    await body.come_to(near)
    a = await body.order("ground", at=[int(near[0] // 1), int(near[2] // 1)], radius=min(40, radius + 4))
    land = {(a["west"] + i, a["north"] + k): a["low"] + FIGURES.index(c) for k, row in enumerate(a["rows"]) for i, c in enumerate(row) if c in FIGURES}

    def over(p):
        """How high it hangs over the ground about it; None where no ground was seen."""
        # (All cells for a few blocks round: over the camp most show no height, and a shaft beside it is not the ground.)
        about = sorted(land[q] for q in ((p[0] + i, p[2] + k) for i in range(-4, 5) for k in range(-4, 5)) if q in land)
        return p[1] - about[len(about) // 2] if about else None

    seen = [tuple(h["at"]) for h in await body.find(LOGS, radius=radius, limit=200) if not h.get("built")]
    far = lambda heap: min(abs(x - near[0]) + abs(z - near[2]) for x, _, z in heap)
    given_up = body.memory("crowns")
    for k in [k for k, t in given_up.items() if time.time() - t > AGAIN]:
        del given_up[k]
    name = lambda heap: " ".join(map(str, min(heap, key=lambda p: (p[1], p))))
    # (A log over ground that nobody saw may stand on it: its tree is left.)
    hanging = [h for h in crowns_of(seen) if all((o := over(p)) is not None and o > high for p in h)]
    # (By the place, as some of its logs may be gone since.)
    lately = lambda heap: any(abs(x - int(k.split()[0])) + abs(z - int(k.split()[2])) <= 3 for k in given_up for x, _, z in heap)
    # (Over the furnaces by the camp two of three logs were out of reach, after minutes of reckoning.)
    footing = lambda heap: any((x + i, z + k) in land for x, _, z in heap for i in range(-2, 3) for k in range(-2, 3))
    todo = sorted((h for h in hanging if not lately(h)), key=lambda h: (not footing(h), far(h)))[:crowns]
    got, gained, cleared, left = 0, {}, 0, 0
    body.got(got=0, hanging=len(hanging), cleared=0, given_up=0)
    if not todo:
        return {"note": "no treetop hangs here" if not hanging else "those that hang here were all given up lately"}
    if await body.count(POCKET) < FILL:
        body.say("fetching blocks to climb with")
        await body.pocket(store, count=FILL, spare=SPARE)
    for heap in todo:
        if await body.count(POCKET) < LEAST:
            body.got(note=f"fewer than {LEAST} dirt or cobblestone in hand, and the store has none to spare: nobody goes up without")
            break
        end, logs, failed, done, stood = time.monotonic() + most, set(heap), 0, name(heap), []
        while logs and failed < 3 and (rest := end - time.monotonic()) > 5:
            x, y, z = (await body.pulse())["pos"]
            p = min(logs, key=lambda q: ((q[0] + .5 - x) ** 2 + (q[1] - y) ** 2 + (q[2] + .5 - z) ** 2, q))
            logs.remove(p)
            b = await body.block(list(p))
            if b.get("seen") and ("log" not in b.get("id", "").lower()):
                continue  # (Down already: another was here, or it was broken on the way up.)
            if stood and max(abs(p[0] + .5 - x), abs(p[2] + .5 - z)) > ASIDE:
                # (Too far to reach from here. From the ground the top of this pillar is got at only by raising another beside it.)
                await down(body, land, stood[::-1])
                stood = []
            body.say(f"taking down a treetop at {done}: {len(logs) + 1} logs left")
            a = await broken(body, p, min(rest, EACH))
            x, y, z = (int(v // 1) for v in (await body.pulse())["pos"])
            stood = [s for s in stood if s[::2] != (x, z)] + [(x, y, z)]
            if a.get("ok") is False:
                if a["kind"] == "busy":
                    raise Failed(a["error"], "busy", answer=a)
                failed += 1
                left += 1
                continue
            failed, got = 0, got + 1
            for k, n in (a.get("gained") or {}).items():
                gained[k] = gained.get(k, 0) + n
            body.got(got=got, gained=gained)
        left += len(logs)
        if logs or failed:
            given_up[done] = time.time()
        else:
            cleared += 1
        body.got(cleared=cleared, given_up=len(todo[:todo.index(heap) + 1]) - cleared)
        await down(body, land, stood[::-1])
    body.say("putting the logs in the store")
    await body.come_to(store)
    # (The blocks to climb with stay with him; the scheduler takes what he has too many of.)
    if wood := [k for k, n in gained.items() if n > 0 and k.rsplit("@", 1)[0] not in POCKET.split("|")]:
        try:
            await body.stow(store, wood)
        except Failed as f:
            if f.kind != "full":
                raise
            body.got(note="the chests are full: the logs are still in hand")
    return {"left": left}


async def down(body, land, stood, most=60):
    """The pillars it stood on taken down from their tops, the one under the feet first, and the blocks had back."""
    end = time.monotonic() + most
    for x, y, z in stood:
        while (x, z) in land and (y := y - 1) > land[x, z] and time.monotonic() < end:
            b = await body.block([x, y, z])
            if b.get("id") == "minecraft:air":
                continue  # (Its top went when he came down for what had dropped; the foot may stand yet.)
            if b.get("id") not in POCKET.split("|"):
                break
            a = await broken(body, [x, y, z], 10)
            if a.get("kind") == "busy":
                raise Failed(a["error"], "busy", answer=a)
            if a.get("ok") is False:
                break
