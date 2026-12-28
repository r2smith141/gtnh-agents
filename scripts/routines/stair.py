"""Dig a stair that can be walked both ways, to look for ore: down along the edge of a box round a place, one down for each one
along, round and round it. Ends with a walk back up on foot, which shows that it is a stair. Given again with the same place, box,
start and top it goes on where it ended. A small ore in its way that the pickaxe is too weak for is broken for nothing ('lost').
It stops of itself before the next block at lava, water or a cave, as far as they can be seen: what a block opens on is known only
once it is out, and then the hole is shut again. The answer says where and why ('stopped'), and is no failure: the same would come of
it a second time. 'at': [x, z] of the middle; 'bottom': the height the feet are to come to; 'top': the height they start from (the
ground at the start, unless given); 'box': [x0, z0, x1, z1] instead of 'at', 3 wide at least; 'start': [x, z] on its edge; from the
south-west corner, where it starts unless told, it goes east. 'old': [[x0, y0, z0, x1, y1, z1], ...] known hollows, dug before, that are
no caves; those that gravel left by sliding into the stair ('gaps' in the answer) are kept in mind for the next run. 'way': the
cells of the feet from the ground on, one after another, instead of a box: level or one down each; the first 'given' of them are there
already (`tunnel` gives them). 'take': ore out of the walls, once all is dug (`vein` gives it). 'look': after so many steps it looks for 'ore', 'far' blocks round. 'hard': an ore in the way that
the pickaxe is too weak for is broken for nothing too, if it takes no more than so many ticks (2000 is 100 seconds; 0: it stops there, as
ever); only 'ore', no other rock, and what was lost is in 'lost'. 'spare': the uses a pickaxe is left with. 'pocket': a hollow of so many
cells at the most, every side of it seen and solid, is no cave: he goes on past it ('pockets'; 0: any is one). Any other
hollow beside the way, in its walls, roof or floor, is shut at its mouth with a block, and he goes on ('walled': where, how many cells and
what else than rock was seen of it); not where lava, water or something made (a chest, a spawner, planks) was seen in it: there he stops,
and tells what ('in_it'). 'stay': stopped, but
not by lava, water or what cannot be seen, he waits three steps back and does not go home."""
import asyncio
import re
import time
from gtnh import Failed
from gtnh.body import WEARS

LONG = True  # (Fed first, and with food along.)
PICK, FLINT, STATION = "TConstruct:pickaxe", "minecraft:flint", "TConstruct:ToolStationBlock@0"
FILL = "minecraft:cobblestone|minecraft:dirt"
LIQUID = re.compile(r"lava|water|oil|fluid|quicksand|poison|sludge|acid|honey|blood", re.I)
PLANT = re.compile(r"tallgrass|foliage|flower|mushroom|sapling|vine|deadbush|double_plant|snow_layer", re.I)
# What may have come up on a way under the sky since it was dug, and he walks through unhurt and unheld; of some, not every sort (by meta):
# poison ivy, a deathbloom (it withers) and a burning blossom look like the rest, and more than one layer of snow is a step up.
GROWN = {**{f"minecraft:{k}": range(16) for k in ("tallgrass", "deadbush", "double_plant", "yellow_flower", "red_flower", "brown_mushroom", "red_mushroom", "sapling")},
         "minecraft:snow_layer": {0}, "BiomesOPlenty:foliage": {*range(1, 16)} - {7}, "BiomesOPlenty:flowers": {*range(16)} - {2},
         "BiomesOPlenty:flowers2": {*range(16)} - {2}}
SIDES = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0))
MADE = re.compile(r"chest|spawner|web|torch|plank|fence|rail(?!s?tone)|brick|mossy|door|barrel|crate|coffin|urn|table|loot", re.I)  # seen in a hollow: no plain cave
WALLS, SPARE = 40, 8    # so many blocks go into the mouths of hollows beside one stair or tunnel; with fewer blocks than so many left none is
LAVA = 6     # nearer than so many blocks to lava no ore is taken out of a wall
CLAIM, FULL = 180, 32  # seconds an ore, and what is about it, is one miner's; stacks carried with which he goes home first
GASP, SHORT = 3, 200    # so often it is looked at how much breath he has; with fewer than so many ticks of his 300 he goes up
STRIDE = 8   # so many steps are walked at a time
LOOSE = re.compile(r"gravel|sand(?!stone)|falling", re.I)
RUBBLE = re.compile(r"cobble|:(?:dirt|stone|gravel|sand|flint|netherrack|end_stone)(?:@|$)|blockstones|blockgranites", re.I)  # (No ore's drop. A diamond is not GregTech's own.)
STAYS = ("a cave", "a cave under the floor", "ore all over the way", "loose ground that keeps coming down")  # with 'stay' he waits at these
LANDS = 8    # tenths of a second that loose ground is given to come down
SLOW = 40    # ticks that a block may take from his own cell, two seconds where the server keeps up
FALLS = 24   # so much gravel may come down into one cell


def edge(box, start=None):
    """The cells of a box's edge in the order they are gone round: from the south-west corner east, north, west and south."""
    x0, z0, x1, z1 = box
    ring = [(x, z1) for x in range(x0, x1)] + [(x1, z) for z in range(z1, z0, -1)] + [(x, z0) for x in range(x1, x0, -1)] + [(x0, z) for z in range(z0, z1)]
    if start is None:
        return ring
    i = ring.index(tuple(start))
    return ring[i:] + ring[:i]


def opened(cell):
    """What has to be open at a step, from above: the height of a head that comes down to it from the step before, or jumps up from it."""
    x, y, z = cell
    return [(x, y + 2, z), (x, y + 1, z), (x, y, z)]


async def run(body, bottom=None, at=None, top=None, box=None, start=None, store=None, old=(), look=4, ore="~ ore", far=24, spare=12, way=None, given=0, hard=0, take=(), pocket=3, stay=False):
    if not 0 <= hard <= 3000:
        raise Failed("hard: 3000 ticks at the most", "args")
    if way:
        way = [tuple(c) for c in way]
        if any(abs(a[0] - b[0]) + abs(a[2] - b[2]) != 1 or not 0 <= a[1] - b[1] <= 1 for a, b in zip(way, way[1:])) or not given < len(way):
            raise Failed("way: each cell beside the one before it, level with it or one lower", "args")
        box, start = [min(c[0] for c in way), min(c[2] for c in way), max(c[0] for c in way), max(c[2] for c in way)], None
        top, bottom = way[0][1], min(c[1] for c in way)
    elif bottom is None:
        raise Failed("bottom: the height the feet are to come to", "args")
    elif not box:
        if not at or len(at) != 2:
            raise Failed("at: [x, z] of the middle, or box: [x0, z0, x1, z1]", "args")
        box = [at[0] - 4, at[1] - 2, at[0] + 4, at[1] + 2]
    box = [min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])]
    if not way and min(box[2] - box[0], box[3] - box[1]) < 2 or max(box[2] - box[0], box[3] - box[1]) > 60:
        raise Failed("box must be 3 to 61 blocks wide each way", "args")
    if bottom < 6:
        raise Failed("bottom must be 6 at least: bedrock lies under it", "args")
    if start and tuple(start) not in edge(box):
        raise Failed(f"start must be on the edge of the box {box}", "args")
    ring = [(c[0], c[2]) for c in way] if way else edge(box, start)
    x0, z0 = ring[0]

    # ---- the ground, and where the stair goes

    pos = (await body.pulse())["pos"]
    if max(abs(pos[0] - x0), abs(pos[2] - z0)) > 24:
        body.say("going to where the stair begins")
        await body.goto([x0, z0], range=4)
    a = await body.order("ground", at=[(box[0] + box[2]) // 2, (box[1] + box[3]) // 2], radius=min(40, max(box[2] - box[0], box[3] - box[1]) // 2 + 3))
    figure = lambda c: "0123456789abcdefghijklmnopqrstuvwxyz".find(c)

    def shown(a, x, z):
        i, j = z - a["north"], x - a["west"]
        return a["rows"][i][j] if 0 <= i < len(a["rows"]) and 0 <= j < len(a["rows"][i]) else "?"

    # ('+' is any height from 36 over the lowest on. By a cliff or a deep shaft that is all of the ground, and taken for 36 every cave
    # between there and the true height would pass for open air over the ground: so those are asked for again, in maps of 3 by 3.)
    high_up = {}
    steep = {(x + k, z + m) for x, z in ring for k in (-1, 0, 1) for m in (-1, 0, 1) if shown(a, x + k, z + m) == "+"}
    tiles = sorted({(x // 3 * 3 + 1, z // 3 * 3 + 1) for x, z in steep})
    for i in range(0, len(tiles), 16):
        for b in await asyncio.gather(*(body.order("ground", at=list(t), radius=1) for t in tiles[i:i + 16])):
            for x, z in steep:
                if figure(c := shown(b, x, z)) >= 0:
                    high_up[x, z] = b["low"] + figure(c), c

    def ground(x, z):
        """(The height of the ground's top block, what the map has there.) Where it shows none, the lowest there is."""
        if (x, z) in high_up:
            return high_up[x, z]
        c = shown(a, x, z)
        high = a["low"] + (36 if c == "+" else max(0, figure(c)))
        # (Beside the drop itself, and by a drop where something built or a tree's foot is marked, no height is to be had: it is taken to
        # be no lower than the ground he begins on, so that a cave is one.)
        # (Where higher ground hides it, or a tree stands, it is about as high as what is known right beside it.)
        if top and c != "+" and figure(c) < 0 and a["low"] >= top - 8:
            near = [figure(shown(a, x + k, z + m)) for k in (-1, 0, 1) for m in (-1, 0, 1)]
            return max(a["low"] + max(near) if max(near) >= 0 else top - 1, high), c
        return max(high, top - 1) if top and (c == "+" or figure(c) < 0 and a["low"] < top - 8) else high, c

    if top is None:
        high, mark = ground(x0, z0)
        if figure(mark) < 0:
            raise Failed(f"no ground to begin on at {x0} {z0} ({mark} on the map): another start, or top", "args")
        top = high + 1
    if not (bottom < top or way and take):  # (One cell to stand on is enough to take an ore from: `ore`.)
        raise Failed(f"bottom must be under the top, {top}", "args")
    steps = [(*ring[i % len(ring)], top - i) for i in range(top - bottom + 1)]
    steps = way or [(x, y, z) for x, z, y in steps]
    level_at = lambda i: 0 < i and steps[i - 1][1] == steps[i][1]
    cells = lambda i: opened(steps[i])[level_at(i):]    # (Two high where it is level, three where it goes down.)
    mine = set(cells(0))
    ahead = {c for i in range(len(steps)) for c in cells(i)}
    walled, seen_in = [], {}    # (Hollows shut at their mouths, and what was in sight in one that was not.)
    rooms, mouths = [], set()   # (The cells of each of those hollows, as far as seen; and every block put in to shut one.)
    body.got(top=top, box=box, start=[x0, z0], steps=0, of=len(steps) - 1)

    async def blocks(cells):
        cells, out = list(cells), {}
        for i in range(0, len(cells), 40):
            some = cells[i:i + 40]
            out.update(zip(some, await asyncio.gather(*(body.block(list(c)) for c in some))))
        return out

    pockets, closed = [], set()     # (The same cells: as they are told, and those that still are pockets.)
    told = lambda c: any(b[0] <= c[0] <= b[3] and b[1] <= c[1] <= b[4] and b[2] <= c[2] <= b[5] for b in old)

    def outside(c):
        """Whether open air there is only that over the ground, or a hollow told of."""
        high, mark = ground(c[0], c[2])
        # (Far from the ground above, a tunnel is told of no height where the map has none: what is open there is a cave.)
        return c[1] > high and not (way and figure(mark) < 0) or told(c) or c in closed

    firm = lambda b: b.get("seen", True) and "id" in b and not b.get("air") and not LIQUID.search(b["id"]) and not PLANT.search(b["id"])

    async def harmless(c, own):
        """Whether the open cell c is a pocket, as gravel leaves it: `pocket` cells at the most, and every side of them seen and solid, or
        a cell of the stair's own. The eyes get half a second; lava, water, a plant, one cell more, or a side still dark then, and it is a
        cave. So it is with gravel or sand over it: that comes down, and what it held back up there with it. It is looked at anew
        whenever he looks beside it, for what is solid now may have slid away the next time."""
        if not pocket:
            return False
        for left in range(5, -1, -1):
            hollow, todo, dark = {c}, [c], False
            while todo:
                q = todo.pop()
                near = {tuple(p + d for p, d in zip(q, s)) for s in SIDES} - own - hollow
                for n, b in (await blocks(near)).items():
                    if b.get("air"):
                        hollow.add(n)
                        todo.append(n)
                    elif "id" not in b:
                        dark = True
                    elif not firm(b) or n[1] > q[1] and LOOSE.search(b["id"]):
                        closed.difference_update(hollow)
                        return False
                if len(hollow) > pocket:
                    closed.difference_update(hollow)
                    return False
            if not dark:
                # (A hollow that opens bit by bit, a few cells at each step, is one hollow: what was gone past beside it counts, and so
                # does what gravel left open there.)
                joined, todo = set(hollow), list(hollow)
                while todo and len(joined) <= pocket:
                    q = todo.pop()
                    near = {tuple(p + d for p, d in zip(q, s)) for s in SIDES} - joined
                    near = {n for n in near if n in closed or n not in ahead and told(n)}
                    for n in [n for n, b in (await blocks(near)).items() if b.get("air")]:
                        joined.add(n)
                        todo.append(n)
                if len(joined) > pocket:
                    closed.difference_update(hollow)
                    return False
                if not hollow <= closed:
                    closed.update(hollow)
                    pockets.extend(list(q) for q in sorted(hollow) if list(q) not in pockets)
                    body.got(pockets=pockets)
                return True
            if left:
                await asyncio.sleep(0.1)
        return False

    async def inside(c, cells):
        """What has been seen of a hollow from its mouth on: its cells (64 or a few more at the most), and the kinds of blocks about them,
        plain rock and what he shut it with himself left out."""
        hollow, todo, kinds = {c}, [c], set()
        while todo and len(hollow) < 64:
            near, todo = {tuple(p + d for p, d in zip(q, s)) for q in todo for s in SIDES} - mine - set(cells) - hollow, []
            for n, b in (await blocks(near)).items():
                if b.get("air"):
                    hollow.add(n)
                    todo.append(n)
                elif "id" in b and n not in mouths and ("cobble" in b["id"] or not RUBBLE.search(b["id"])):   # (Cobblestone is no rock of itself.)
                    kinds.add(b["id"])
        return hollow, sorted(kinds)

    async def wall_up(c, cells, there):
        """The mouth of a hollow beside the way shut with a block, whatever lies in there: the rock is whole again, as if it had not been
        opened. Not where the way goes. Whether it is shut, or will be once he has come to it."""
        if not pocket or c in ahead or len(mouths) >= WALLS or await body.count(FILL) < SPARE:
            return False
        if not any(there[q].get("air") for q in {tuple(p + d for p, d in zip(c, s)) for s in SIDES} & set(cells)):
            return True     # (Seen from elsewhere, with rock between yet: looked at again when that is out.)
        for left in range(5, -1, -1):
            # (The eyes get half a second for what is in it. No more: lava that nobody sees yet may be on its way.)
            hollow, sight = await inside(c, cells)
            if any(MADE.search(k) or LIQUID.search(k) for k in sight):
                seen_in[c] = {"cells": len(hollow), "sight": sight}
                return False    # (Somebody built there, or it is a dungeon: for others to look into, not to be shut away.)
            if left:
                await asyncio.sleep(0.1)
        i = next((i for i in range(1, len(steps)) if steps[i] == cells[-1]), None)
        if i is None:
            return False    # (No whole step, as when he is called off in the midst of one: what he opened is shut instead.)
        body.say(f"shutting a hollow at {list(c)}")
        await put(c, i - 1)
        if not firm(await settled(c)):
            if not all(there[q].get("air") for q in cells):
                return True     # (Out of sight from the step before. The rest of the step first: danger is looked for all the while.)
            x, y, z = steps[i]
            if not firm(await settled((x, y - 1, z))):
                return False
            # (All of the step is open, and no lava or water in sight of it: from in there, right by the mouth.)
            await put(c, i)
            if not firm(await settled(c)):
                return False
        mouths.add(c)
        # (One hollow along the way has a mouth at every step: it is told once, by the first of them.)
        k = next((k for k, room in enumerate(rooms) if room & hollow), None)
        if k is None:
            rooms.append(hollow)
            walled.append({"at": list(c), "cells": len(hollow), "sight": sight})
        else:
            rooms[k] |= hollow
            walled[k].update(cells=len(rooms[k]), sight=sorted({*walled[k]["sight"], *sight}))
        body.got(walled=walled)
        return True

    async def danger(cells, now=()):
        """What is known to lie in or against these cells that is not to be let in: (what, where), the worst of it; or None."""
        near = {tuple(p + d for p, d in zip(c, s)) for c in cells for s in SIDES} | set(cells)
        safe = set()
        while True:
            there = await blocks(near)
            found = [(0 if "lava" in b["id"].lower() else 1, "lava" if "lava" in b["id"].lower() else "water" if "water" in b["id"].lower() else b["id"], c)
                     for c, b in there.items() if LIQUID.search(b.get("id") or "")]
            if found:
                return min(found)[1:]   # (At once: a look about a pocket takes half a second, and lava does not wait.)
            open_ = sorted(c for c, b in there.items() if b.get("air") and c not in mine and c not in now and c not in safe and (c in closed or not outside(c)))
            if not open_:
                return None
            c = min(open_, key=lambda c: c not in ahead)    # (Nothing is shut for nothing where the way itself is open.)
            if not await harmless(c, {*mine, *now, *cells}) and not await wall_up(c, cells, there):
                return "a cave", c
            safe.add(c)  # (And all is looked at once more: something may have come in meanwhile.)

    async def hidden(cells, seconds):
        """Which cell beside these nobody has seen yet, after so long at the most; or None. The eyes take half a second to a hole that has
        just been opened, and are told of its sides one after another: till then no lava there is not to say that there is none."""
        near = {tuple(p + d for p, d in zip(c, s)) for c in cells for s in SIDES} - set(cells) - mine
        for left in range(int(seconds * 10), -1, -1):
            there = await blocks(near | set(cells))  # (And the hole itself: what comes from a side nobody sees is seen in it.)
            if any(LIQUID.search(b.get("id") or "") for b in there.values()):
                return None  # (Known already, and it comes nearer: no more waiting, `danger` tells of it and the hole is shut.)
            dark = sorted(c for c, b in there.items() if c in near and "id" not in b)
            if not dark or not left:
                return dark[0] if dark else None
            await asyncio.sleep(0.1)

    # ---- on foot in the stair

    async def stand(i, **more):
        x, y, z = steps[i]
        await body.goto([x + 0.5, y, z + 0.5], range=0.4, walk=True, maxFall=1, **more)

    async def walk(i, to):
        """From one step to another, on foot and by the stair only."""
        while i != to:
            i = min(i + STRIDE, to) if to > i else max(i - STRIDE, to)
            await stand(i)

    # ---- the pickaxe

    async def pick():
        """(The level, the uses left) of the pickaxe carried that has the most of them."""
        have = [i.get("tool") or {} for i in (await body.state())["inventory"] if i["id"] == PICK]
        return max(((0 if t.get("Broken") else t.get("TotalDurability", 1 << 20) - t.get("Damage", 0), int(t.get("HarvestLevel") or 0)) for t in have), default=(-1, 0))[::-1]

    async def renew():
        """At the store: the pickaxe mended, or else another one fetched."""
        if not store:
            raise Failed("the pickaxe is worn, and no store is named to mend it at", "tool")
        body.say("seeing to the pickaxe")
        await body.come_to(store)
        near = [h for h in await body.find(STATION, radius=32, limit=4) if all(abs(p - q) <= 16 for p, q in zip(h["at"], store))]
        if near and (await pick())[1] >= 0:
            if await body.count(FLINT) < 2:
                await body.fetch(store, {FLINT: 2 - await body.count(FLINT)})
            if await body.count(FLINT):
                async with body.turn("tool station"):
                    await body.attempt("mend", what=PICK, with_=FLINT, near=near[0]["at"], radius=2)
        if (await pick())[1] <= spare + 3:
            await body.fetch(store, {PICK: 1})
        if (await pick())[1] <= spare + 3:
            raise Failed("no pickaxe that is good for the work: none could be mended, and the store has no other", "missing", {PICK: 1})

    if (await pick())[1] <= spare + 3:
        await renew()
    if store and await body.count(FILL) < 8:
        await body.come_to(store)
        await body.fetch(store, {FILL: 16})
    if not await body.count(FILL):
        # (The mod shuts a hole on lava at once, in the order that opened it, but only with something in hand to shut it with.)
        raise Failed("nothing to shut a hole with, should there be lava behind it", "missing", {"minecraft:cobblestone": 8})

    # ---- how far it was dug before

    known = await blocks({c for i, s in enumerate(steps) if i for c in (*cells(i), (s[0], s[1] - 1, s[2]))})
    done = 0
    clear = lambda b: b.get("air") or b.get("meta") in GROWN.get(b.get("id"), ())
    while done < len(steps) - 1:
        s = steps[done + 1]
        if not all(clear(known[c]) for c in cells(done + 1)) or not firm(known[s[0], s[1] - 1, s[2]]):
            break
        done += 1
        mine.update(cells(done))
    if done < given:
        x, y, z = steps[done + 1]
        q = next((c for c in cells(done + 1) if not clear(known[c])), (x, y - 1, z))
        raise Failed(f"the way down that was dug before is not open at {[x, y, z]} ({known[q].get('id') or 'unseen'}{'@%d' % known[q]['meta'] if known[q].get('meta') else ''} at {list(q)}), or nobody has seen that it is: 'stairs' as they were given to `stair`?", "unreachable")
    body.say("going to the head of the stair")
    x, y, z = steps[0]
    await body.goto([x + 0.5, y, z + 0.5], range=0.8)
    if done:
        body.say(f"{done} steps are there: walking down them")
        await walk(0, done)
    began, dug, stopped = done, 0, None
    ores, spots = {}, set()

    async def look_about():
        """Ore in sight, all sorts of it: how many blocks, and the one nearest to the stair when it was first seen."""
        hits = await body.find(ore, radius=far, limit=200, y=[max(1, steps[done][1] - far), min(255, top)])
        for h in hits:
            if tuple(h["at"]) in spots:
                continue
            spots.add(tuple(h["at"]))
            o = ores.setdefault(h.get("label") or f"{h['id']}@{h.get('meta', 0)}", {"seen": 0, "at": h["at"], "from": list(steps[done])})
            o["seen"] += 1
        body.got(ores=ores)

    async def is_ore(c):
        return any(tuple(h["at"]) == c for h in await body.find(ore, radius=6, limit=200))

    def gone(c):
        lost.append(list(c))
        body.got(lost=lost)

    async def small(c):
        return any(tuple(h["at"]) == c and str(h.get("label")).startswith("Small ") for h in await body.find(ore, radius=6, limit=200))

    balks = []  # (Steps that lay open, and he was told there was no way in.)
    lost, gaps = [], body.memory("stair gravel").setdefault(" ".join(map(str, (*box, x0, z0))), [])
    old = [*old, *gaps]
    fit = set()  # (Kinds of blocks the pickaxe was found good enough for.)
    open_now = []  # (The cells of the step that is being dug, as far as they are open: to be shut again if it comes to that.)

    async def patch(i):
        """What is open by the last steps that nobody opened for the stair, floors too, is shut. What stays open of it is told."""
        ours = {c for k in range(max(0, i - 8), i + 1) for c in cells(k)}
        near = {tuple(p + d for p, d in zip(c, s)) for c in ours for s in SIDES} - ours - mine - set(open_now)
        holes = sorted(c for c, b in (await blocks(near)).items() if b.get("air") and not outside(c))
        still = [list(c) for c in holes if (await body.attempt("place", at=list(c), what=FILL)).get("ok") is False]
        if still:
            body.got(open=still)

    async def back(i):
        """On the step again: whoever breaks a block goes after what it drops."""
        if [int(v // 1) for v in (await body.pulse())["pos"]] == list(steps[i]):
            return
        try:
            await stand(i)
        except Failed as f:
            if f.kind != "unreachable":
                raise
            # (Down in a cave by the stair, where the drop fell: out of it as the mod finds a way, and that may be through the
            # floor of a step. So what it broke is shut behind him.)
            x, y, z = steps[i]
            await body.goto([x + 0.5, y, z + 0.5], range=0.4)
            await patch(i)
            await stand(i)

    async def put(c, i):
        """A block put there from that cell of the way, if he stands in it. Not in it any more (a current took him along), he may walk back,
        one short try; else there is no order: `place` told of a cell he is not in walks and digs its way to it."""
        s = steps[i]
        # (By the mod's own measure of the feet's cell: on farmland, mud or soul sand they are a little under the height of the cell.)
        on_it = lambda pos: [int(v // 1) for v in (pos[0], pos[1] + 0.2, pos[2])] == list(s)
        if not on_it((await body.pulse())["pos"]):
            await body.attempt("goto", to=[s[0] + 0.5, s[1], s[2] + 0.5], range=0.4, walk=True, maxFall=1, ticks=40)
            if not on_it((await body.pulse())["pos"]):
                return
        # (A block takes seven ticks. After a good second he may be on his way back to the cell, however far round and through whatever rock
        # that is: that is ended. But where he still stands in it, it is the server that is slow, and a hole on lava would never be shut.)
        a = await body.attempt("place", at=list(c), what=FILL, from_=list(s), wait=1.2)
        for _ in range(20):
            if not a.get("running") or a.get("ticks", SLOW) >= SLOW or not on_it(a["pos"]) or "breaking" in str(a.get("doing")):
                break
            a = await body.attempt("wait", wait=0.3)
        if a.get("running"):
            await body.attempt("stop")

    async def shut(cells, i):
        """Shut what was opened on something, from the step before it. Whether it is shut."""
        near = {tuple(p + d for p, d in zip(c, s)) for c in cells for s in SIDES} | set(cells)
        try:
            # (With something flowing in, no way is dug back to it.)
            if not any(LIQUID.search(b.get("id") or "") for b in (await blocks(near)).values()):
                await back(i)
        except Failed as f:
            if f.kind in ("died", "busy"):
                raise
            if (await body.pulse())["pos"][1] < steps[i][1] - 0.5:
                return False  # (Shut from below, the hole would be shut over his own head.)
        # (The gap that gravel leaves over the next step lies beside the room over his head: what comes down there runs into the stair, over
        # the blocks put below it. So it is the first, as lava fills what is open under it before it comes across.)
        over = over_step(i + 1) if i + 1 < len(steps) and not level_at(i + 1) else None
        for again in range(5):
            todo = [c for c in reversed(cells) if not firm(await body.block(list(c)))]
            if over and await gap_over(i + 1):
                todo.insert(0, over)
            for c in todo:
                # (From where he stands or not at all: not told so, `place` looks for a better spot, and walks or digs its way to it.)
                await put(c, i)
            # (By what is there, not by what `place` says: gravel that slid in before the block shuts it as well. But where there is gravel
            # more may be on its way, and the gap over it opens only then: so that is looked at once more, a moment later.)
            there = {**{c: await settled(c) for c in cells}, **(await blocks([over]) if over else {})}
            if all(firm(b) for c, b in there.items() if c != over) and not (over and await gap_over(i + 1)):
                if not todo or not any(LOOSE.search(b.get("id") or "") for b in there.values()):
                    return True
            await asyncio.sleep(0.4 if not todo else 0.2)    # (What is falling stands in the way of a block for a moment.)
        return False

    over_step = lambda i: (steps[i][0], cells(i)[0][1] + 1, steps[i][2])

    async def gap_over(i):
        """Whether the cell over a step lies open under the ground, as gravel leaves it that came down from there. (Lava is let in wherever it is,
        and where the map has no height nobody knows that it is open sky.)"""
        x, y, z = c = over_step(i)
        b, (high, mark) = await body.block(list(c)), ground(x, z)
        return bool(LIQUID.search(b.get("id") or "")) or bool(b.get("air")) and (y <= high or figure(mark) < 0)

    async def cap(i, stand):
        """The gap over a step shut with a block, from that cell of the feet: lava or water that finds its way in there later runs down the
        stair after him. Whether there is none any more."""
        if await gap_over(i):
            await put(over_step(i), stand)
            return firm(await settled(over_step(i)))
        return True

    async def runs_in(i):
        """The lava or water that has found its way into the gap over a step: (what, where), or None."""
        c = over_step(i)
        id = (await body.block(list(c))).get("id") or ""
        return ("lava" if "lava" in id.lower() else "water" if "water" in id.lower() else id, c) if LIQUID.search(id) else None

    async def stop_at(found, i):
        body.say(f"{found[0]} at {found[1]}")
        # (Gravel that slid down inside the step has filled the cell he dug and left the one over it open, which he never dug: that is shut too,
        # and first. Else the hole passes for shut, and lava comes over the gravel into the stair.)
        left = [c for c in cells(i) if c not in open_now and not known[c].get("air") and ((b := await body.block(list(c))).get("air") or LIQUID.search(b.get("id") or ""))] if open_now else []
        return {"why": found[0], "at": list(found[1]), "step": i, "feet": list(steps[i - 1]), **({"in_it": seen_in[found[1]]} if found[0] == "a cave" and found[1] in seen_in else {}), "shut": await shut([*open_now, *left], i - 1)}

    async def under(i):
        """What is known to lie under the floor of a level step: a floor one block thick over a hollow is not walked on."""
        x, y, z = steps[i]
        if not level_at(i):
            return None
        beside = [(x + a, y - 1, z + b) for a, _, b in SIDES if a or b]
        for c, b in (await blocks([(x, y - 2, z), (x, y - 3, z), *beside])).items():
            if LIQUID.search(b.get("id") or ""):
                return ("lava" if "lava" in b["id"].lower() else "water" if "water" in b["id"].lower() else b["id"], c)
            if c == (x, y - 2, z) and b.get("air") and c not in mine and not outside(c):
                return ("a cave under the floor", c)
        return None

    async def settled(c):
        """What is in a cell that something was just put in: for some looks yet it is told as it was."""
        for _ in range(6):
            if firm(b := await body.block(list(c))):
                break
            await asyncio.sleep(0.1)
        return b

    async def fallen(new, opened, was, b):
        """After b was dug. Gravel over a hole hangs for a moment, and is nothing at all while it falls: the gap it left was taken for a cave, and he was
        sent into a step that it lay in. So it is given time to land, if there is any right over what he opened, or a gap that he did not
        dig ('was': what lay open before); but not a look longer once something lies in what he opened, or lava or water is known beside
        it or beside what comes down."""
        over = (new[0][0], new[0][1] + 1, new[0][2])
        column = [(over[0], over[1] + k, over[2]) for k in range(4)]
        beside = {tuple(p + d for p, d in zip(q, s)) for q in (*new, *column) for s in SIDES} | {*new, *column}
        slid = lambda c: any(g[0] == c[0] and g[2] == c[2] and g[1] <= c[1] <= g[4] for g in gaps)  # (Where an earlier run had gravel come down.)
        for _ in range(LANDS):
            there = await blocks(beside)
            if any(LIQUID.search(q.get("id") or "") for q in there.values()):
                return
            if any(not there[o].get("air") for o in opened):
                return  # (It is down.)
            tops = {(o[0], o[1] + 1, o[2]) for o in opened} - set(opened)
            if not any(LOOSE.search(there[t].get("id") or "") or there[t].get("air") and t not in was and (t == over and (LOOSE.search(b.get("id") or "") or slid(t) and t not in mine) or not outside(t) and (t != over or t not in mine)) for t in tops):
                return
            await asyncio.sleep(0.1)

    async def step(i, again=None):
        """The cells of a step opened and gone down to. What stopped it, or None.

        The middle one first, which is level with the feet. Whoever breaks a block goes after what it drops, and where that lies in
        a hole one block high the mod breaks the block over it to get in (`collect` in Skill.java). Begun with the top one, that
        was a block over the stair, which nobody had looked at; so it is the top one, which has to go anyway.

        A level step has two cells, and nothing over them that has to go: both are dug from the step before, and what they drop lies
        on the floor, where he goes next. Only an ore is broken as the mod does it, which knows whether the pickaxe is good enough,
        and it comes last, with the other cell open for whoever goes after the drop.

        'again': gravel has landed in it after all was dug, and it goes on from there: (what was dug how often, what was filled, how many
        times so far)."""
        nonlocal dug
        s, new, flat = steps[i], cells(i), level_at(i)
        floor = (s[0], s[1] - 1, s[2])
        if not again:
            open_now.clear()
        # (What is open of the first of them may be from last time.)
        mine_now = {c for c in new if i == began + 1 and known[c].get("air")}
        if found := await danger(new, mine_now) or await under(i):
            return await stop_at(found, i)
        veins = {tuple(h["at"]) for h in await body.find(ore, radius=6, limit=200)} & set(new) if flat else set()
        if len(veins) == len(new) and not hard:
            return await stop_at(("ore all over the way", new[0]), i)
        dug_here, refilled, landed = again or ({}, set(), 0)  # {cell: how often it was dug}; (those filled at once, unseen what lay behind); gravel come down later
        hung, slid_in = 0, bool(landed)
        while True:
            # (All three looked at each time: gravel slides into those that were open, a while after, and hides the one below.)
            there = await blocks(new)
            order = sorted(new, key=lambda c: (c in refilled, c in veins)) if flat else [new[1], new[0], new[2]]
            # (After an ore broken for nothing level with the feet, the one over it: so the far side of the hole is seen the moment it is
            # open again, and no lava comes out of it unseen. By `dig`, which goes after no drop and so opens nothing over the stair.)
            over = not flat and new[1] in refilled
            if over:
                order = new
            c = next((c for c in order if not there[c].get("air")), None)
            if c is None:
                break
            b, blind = there[c], False
            if dug_here.get(c, 0) >= FALLS:
                return await stop_at(("loose ground that keeps coming down", c), i)
            await back(i - 1)
            if c not in open_now:
                open_now.append(c)
            # (All of them by `dig`, which is over the moment the block is out. `break` goes after the drop, for seconds, and lava that the
            # block held back comes to him meanwhile: one died so. What drops lies on the step, where he goes next.)
            # (`dig` does not say when a block would be lost: each kind is tried once, before the first of it. Where the trial tells
            # nothing, as with a block that is hidden just now, the dig itself says why.)
            kind = (b.get("id"), b.get("meta"))
            new_kind = firm(b) and kind not in fit
            weak = await best_pick(c) if new_kind else None
            if weak and "too weak" in weak:
                br = {"ok": False, "kind": "tool", "error": f"nothing carried gets the drops of it: {weak}"}
            elif new_kind and (await body.block(list(c))).get("air"):
                br, blind = {}, c == new[0] and over  # (So soft that it came out at the trial.)
            elif firm(b):
                # (The one that may be the roof of a cave: `break` would go down into it after the drop. `dig` stays where it is.
                # An ore too: what it drops lies on the step, where he goes next. One too hard for the pickaxe is lost.)
                if weak or not new_kind and await to_hand():
                    await body.attempt("equip", what=PICK)
                if not weak:
                    fit.add(kind)
                br = await body.attempt("dig", at=list(c))
                blind = c == new[0] and over and br.get("ok") is not False
            else:
                br = await body.attempt("break", at=list(c), anyhow=True if PLANT.search(b.get("id") or "") else None)
            if hard and br.get("ok") is False and re.search("gets the drops|would take [0-9]+ ticks", br["error"]) and await is_ore(c):
                # (By `dig`, as `break` takes no more than 1200 ticks. The body stands still for it on purpose, and longer than the
                # runner lets anybody stand.)
                await back(i - 1)
                # (`dig` neither refuses at lava behind the block nor shuts the hole on it, so all of that is seen to here: what
                # has come to be known since the step was begun, and something in hand to shut the hole with.)
                if found := await danger(new, {*mine_now, *open_now}):
                    return await stop_at(found, i)
                if not await body.count(FILL):
                    return await stop_at(("nothing left to shut a hole with", c), i)
                await body.attempt("equip", what=PICK)
                body.say(f"breaking the ore at {list(c)} for nothing")
                with body.waiting("an ore too hard for the pickaxe to break"):
                    br = await body.attempt("dig", at=list(c), ticks=hard)
                if br.get("ok") is not False:
                    gone(c)
                    blind = True
            elif br.get("ok") is False and "gets the drops" in br["error"] and await small(c):
                # (One small ore in the way, too hard to be had: it is not worth stopping for. A vein is.)
                # By hand, which a block in it is as good as: a pickaxe too weak for it takes ten times as long, and `dig` refuses.
                gone(c)
                await body.attempt("equip", what=FILL)
                with body.waiting("a small ore to break, by hand"):
                    br = await body.attempt("dig", at=list(c), anyhow=True)
            if br.get("ok") is False:
                if br["kind"] == "busy":
                    raise Failed(br["error"], "busy", answer=br)
                now = await blocks(new)
                if now[c].get("air"):
                    # (It is out; only what fell of it was not to be had: it may lie in what has come in.)
                    if found := await danger(new, {*mine_now, *open_now}):
                        return await stop_at(found, i)
                    continue
                if any(not now[o].get("air") for o in order[:order.index(c)]):
                    continue  # (Something slid in before it: that first.)
                if "Falling Block" in br["error"] and hung < LANDS:
                    hung += 1   # (Gravel on its way down, right before him: over in a moment. What is beside it counts first.)
                    if found := await danger(new, {*mine_now, *open_now}):
                        return await stop_at(found, i)
                    await asyncio.sleep(0.1)
                    continue
                return await stop_at(("lava" if "lava lies" in br["error"] else br["error"], c), i)
            dug += 1
            dug_here[c] = dug_here.get(c, 0) + 1
            for _ in range(6):
                now = await blocks(new)
                # (Redstone ore that lit up under the blow is another block by its id, and no sign that it is out.)
                if now[c].get("air") or now[c].get("id") != b.get("id") and "lit_redstone_ore" not in str(now[c].get("id")):
                    break
                await asyncio.sleep(0.1)    # (Just dug, it is still told as it was, till the eyes have been there again.)
            dark = await hidden([c], 1)     # (What is still dark then is looked at before he goes in.)
            if blind and dark:
                # (Lava comes a block nearer every second and a half: after `dig` the hole is not left open on what nobody sees.
                # From the step before, the eyes look down on a hole at the height of the feet and see nothing of its far wall while
                # the block over it stands. So the hole is filled, and he goes on as through any other rock, what he put in too: all
                # sides are looked at when the whole step is open, and before he goes in. With the rest of the step open already there
                # is no more to be seen, and he ends here.)
                if (found := await danger(new, {*mine_now, *open_now})) or c in refilled or all(now[o].get("air") for o in new if o != c):
                    return await stop_at(found or ("what is beside it cannot be seen", dark), i)
                if not await shut([c], i - 1) or not firm(await settled(c)):
                    return await stop_at(("the hole of an ore broken for nothing could not be filled", c), i)
                refilled.add(c)
                dug_here[c] -= 1
                continue
            if not dark:    # (With a side that nobody sees the hole has been open for a second already, and stays so no longer for this.)
                await fallen(new, [o for o in new if o == c or o in open_now and o not in refilled], {o for o in new if known[o].get("air")}, b)
                now = await blocks(new)
            # (Opened on the way to the drop: to be shut again with the others.)
            for o in new:
                if now[o].get("air") and o not in open_now and o not in mine_now:
                    open_now.append(o)
                    dug_here.setdefault(o, 1)
            # (What came down has left as much room above.)
            in_it = [now[o] for o in dug_here if not now[o].get("air")]
            fell = sum(dug_here.values()) - sum(bool(now[o].get("air")) for o in dug_here if o not in mine_now)
            if fell > 0 and all(LOOSE.search(o.get("id") or "") for o in in_it):
                mine.update((c[0], new[0][1] + k, c[2]) for k in range(1, fell + 1))
                gap = [c[0], new[0][1] + 1, c[2], c[0], new[0][1] + fell, c[2]]
                gaps[:] = [g for g in gaps if g[:3] != gap[:3]] + [gap]
                body.got(gaps=gaps)
                slid_in = True
                # (And what the gravel held back up there comes down to the stair now.)
                room = {(c[0], new[0][1] + k, c[2]) for k in range(1, fell + 1)}
                wet = [w for w in {tuple(p + d for p, d in zip(r, s)) for r in room for s in SIDES} | room if w not in new]
                if found := next(((b["id"], w) for w, b in (await blocks(wet)).items() if LIQUID.search(b.get("id") or "")), None):
                    return await stop_at(("lava" if "lava" in found[0].lower() else "water" if "water" in found[0].lower() else found[0], found[1]), i)
            if found := await danger(new, {*mine_now, *open_now}) or await under(i):
                return await stop_at(found, i)
        dark = await hidden(new, 5)
        if found := await danger(new, set(new)) or await under(i) or dark and ("what is beside it cannot be seen", dark):
            return await stop_at(found, i)
        b = await body.block(list(floor))
        if not firm(b):
            if (b.get("air") and outside(floor)) or PLANT.search(b.get("id") or ""):
                await body.order("place", at=list(floor), what=FILL)  # (Out of a slope: a step of its own.)
            else:
                return await stop_at(("no firm ground to stand on", floor), i)
        capped = not slid_in or await cap(i, i - 1)     # (Where it is out of sight from here, once more from in there.)
        if not capped and (found := await runs_in(i)):
            return await stop_at(found, i)  # (Not in under it.)
        mine.update(new)
        for left in (2, 1, 0):
            try:
                await stand(i, **({} if left == 2 else {"ticks": 200}))  # (One step: no long way round to it while the hole is open.)
                break
            except Failed as f:
                # (Seen in the game at one fresh step in ten: "no way" into a step that is open, and a minute later the next run walks in.
                # Why is not known: so what lies there is told, and it is tried again, unless something fell in. Whatever has come to be
                # known beside it meanwhile counts first.)
                if f.kind != "unreachable" or "no way" not in str(f) or not left:
                    raise
                # (Told of no way, the mod may yet walk to the nearest place it knows of. From anywhere but the step before, or the top of the gravel that
                # has landed in this one, the hole can be neither judged nor shut. And first the wait, then the look: what comes in meanwhile is seen before he goes.)
                await asyncio.sleep(0.5)
                here, last = (await body.pulse())["pos"], steps[i - 1]
                on_it = [int(v // 1) for v in here] == [s[0], s[1] + 1, s[2]]
                if not on_it and (max(abs(here[0] - last[0] - 0.5), abs(here[2] - last[2] - 0.5)) > 1 or abs(here[1] - last[1]) > 0.6):
                    raise
                there = await blocks((*new, floor))
                balks.append({"step": i, "saw": {" ".join(map(str, c)): b.get("id") or "unseen" for c, b in there.items()}})
                body.got(balks=balks)
                if found := await danger(new, set(new)):
                    return await stop_at(found, i)
                if inside := [there[c] for c in new if not there[c].get("air")]:
                    if landed < 3 and all(LOOSE.search(b.get("id") or "") for b in inside):
                        await back(i - 1)
                        return await step(i, (dug_here, refilled, landed + 1))
                    raise
        if slid_in and not capped and not await cap(i, i):
            if found := await runs_in(i):
                return await stop_at(found, i)
            body.got(open=[*(body.result.get("open") or []), list(over_step(i))])
        open_now.clear()
        return None

    async def to_hand():
        """The best pickaxe carried that is not worn is taken to hand: None, or why not. (By name alone the first carried would come,
        and that is the worn one once another was fetched.)"""
        have = [(int(t.get("HarvestLevel") or 0), t.get("TotalDurability", 1 << 20) - t.get("Damage", 0), i) for i in (await body.state())["inventory"] if i["id"] == PICK and not (t := i.get("tool") or {}).get("Broken")]
        have = [h for h in have if h[1] > spare]
        if not have:
            return "no pickaxe with uses left"
        i = max(have, key=lambda h: h[:2])[2]
        a = await body.attempt("equip", what=f"{PICK}@{i['meta']}" if "meta" in i else PICK)
        return a["error"] if a.get("ok") is False else None

    async def best_pick(c):
        """The best pickaxe carried that is not worn is taken to hand, and whether it gets the drop of the block at c: None, or why not.
        (The mod says so only of its own `break`, which would break it. So it is asked for a dig of one tick: a Tinkers' pickaxe
        too weak for a block digs at a tenth of a hand's pace, 1000 ticks and more for each point of hardness, any other in 30 at the most.)"""
        if why := await to_hand():
            return why
        # (Of one that changed since it was looked at no hardness is told: then a weak pickaxe is known by the thousand.)
        hardness = (await body.block(list(c))).get("hardness")
        a = await body.attempt("dig", at=list(c), ticks=1)
        if a.get("ok") is not False:
            return None
        n = re.search("would take ([0-9]+) ticks", a["error"])
        if not n:
            return a["error"]
        return None if int(n.group(1)) < (100 * hardness if hardness else 1000) + 1 else f"the pickaxe is too weak for it ({n.group(1)} ticks)"

    async def take_out(c, i):
        """One ore out of the wall, the floor or the roof beside a step, from that step, and the hole filled again: (why it was
        left, whether all ends here). Of what is under the height of the feet only the first block, with the two over it opened before;
        and with one at the height of the feet the one over it: past that, the eyes see nothing of what is behind it."""
        x, y, z = steps[i]
        hole = [q for q in ((c[0], y + 1, c[2]), (c[0], y, c[2])) if c[1] < q[1] and c[1] <= y and q not in mine and not (told(q) and (await body.block(list(q))).get("air"))] + [c]
        open_now.clear()
        if not await is_ore(c):
            return "there is no ore there that has been seen", False
        for q in hole[:-1]:
            if await is_ore(q):
                return f"another ore is in the way at {list(q)}", False
        if any(b.get("air") for b in (await blocks(hole)).values()):
            return "it lies open already", False
        top = (hole[0][0], hole[0][1] + 1, hole[0][2])
        if top not in mine and LOOSE.search((await body.block(list(top))).get("id") or ""):
            return "loose ground over it", False
        if found := await danger(hole):
            return f"{found[0]} beside it at {list(found[1])}", False
        near = [h["at"] for h in await body.find("~lava", radius=48, limit=200) if max(abs(p - q) for p, q in zip(h["at"], c)) < LAVA]
        if near:
            return f"lava too near, at {near[0]}", False
        had = (await body.pulse())["carries"]
        found = None
        for q in hole:
            if why := await best_pick(q):
                await fill(i)
                return why, False
            open_now.append(q)
            if not (await body.block(list(q))).get("air"):
                a = await body.attempt("dig", at=list(q))
                if a.get("ok") is False:
                    if a["kind"] == "busy":
                        raise Failed(a["error"], "busy", answer=a)
                    await fill(i)
                    return a["error"], True
            for _ in range(6):
                if (await body.block(list(q))).get("air"):
                    break
                await asyncio.sleep(0.1)
            dark = await hidden(open_now, 1.5)      # (No longer: lava comes a block nearer in that time.)
            if found := await danger(open_now, set(open_now)) or dark and ("what is beside it cannot be seen", dark):
                break
        if not found:
            if c[1] < y:
                # (Down for the drop, one block, and out again at once.)
                await body.goto([c[0] + 0.5, c[1], c[2] + 0.5], range=0.4, walk=True, maxFall=1)
            for _ in range(20):
                now = (await body.pulse())["carries"]
                if new := {k: n - had.get(k, 0) for k, n in now.items() if n > had.get(k, 0) and not RUBBLE.search(k) and not WEARS.search(k)}:
                    for k, n in new.items():
                        raw[k] = raw.get(k, 0) + n
                    break
                await asyncio.sleep(0.1)
            else:
                gone(c)
        shut_ = await fill(i)
        if not found:
            taken.append(list(c))
            body.got(taken=taken, raw=raw)
        if not shut_:
            return "the hole could not be filled", True
        return (f"{found[0]} at {list(found[1])}", True) if found else (None, False)

    async def fill(i):
        """What was opened beside the step is filled, the lowest first, and he stands on the step again."""
        good = await shut(open_now, i)
        still = [q for q in open_now if not firm(await body.block(list(q)))]
        if good and not still:
            open_now.clear()
        return good and not still

    async def breathing(work, i):
        """A piece of work, dropped when he runs short of air: (what came of it, whether it was). Then the way is up the stair, not to
        the hole that the water comes by: under water he has fifteen seconds, and swimming up only brings him to the roof."""
        t = asyncio.ensure_future(work)
        try:
            while not (await asyncio.wait({t}, timeout=GASP))[0]:
                if await body.air() < SHORT:
                    t.cancel()
                    await asyncio.wait({t})
                    await body.attempt("stop")
                    body.say("short of air: up the stair")
                    return {"why": "water: he was short of air", "at": list(steps[i]), "feet": list(steps[i]), "shut": not open_now}, True
            return t.result(), False
        finally:
            if not t.done():
                t.cancel()
                await asyncio.wait({t})

    async def up(i):
        """Back up by the stair on foot, which shows that it can be walked; out of it some other way if it cannot."""
        body.say("walking back up")
        try:
            await walk(i, 0)
        except Failed as f:
            if f.kind in ("died", "busy"):
                raise
            body.got(walked_up=False)
            feet = [int(v // 1) for v in (await body.pulse())["pos"]]
            on = any(abs(feet[0] - s[0]) + abs(feet[2] - s[2]) <= 1 and abs(feet[1] - s[1]) <= 1 for s in steps[:i + 1])
            x, y, z = steps[0]
            out = await body.attempt("goto", to=[x + 0.5, y, z + 0.5], range=2)
            why = f"the stair cannot be walked up: {f.why}" if on else f"he was not on the stair any more, but at {feet}: whether it can be walked up is not known, and the way out may have opened a floor of it"
            if stopped and out.get("ok") is not False:
                # (No failure: failed, it would be given to the next one, who would come to the same cave.)
                return body.got(note=why)
            raise Failed(why, "unreachable", answer=f.answer) from f
        body.got(walked_up=True)

    try:
        await look_about()
        while done < len(steps) - 1:
            level, left = await pick()
            body.got(level=level, dug=dug, steps=done, feet=list(steps[done]))
            if left <= spare + 3:
                await up(done)
                await renew()
                fit.clear()     # (Another pickaxe may be a weaker one.)
                await body.goto([x0 + 0.5, top, z0 + 0.5], range=0.8)
                await walk(0, done)
            body.say(f"step {done + 1} of {len(steps) - 1}, down to {steps[done + 1][1]}")
            stopped, _ = await breathing(step(done + 1), done)
            if stopped:
                break
            done += 1
            if done % look == 0:
                await look_about()
    except asyncio.CancelledError:
        # (Called off just as something was let in: that is shut before anything else. The body stands on the last step.)
        if open_now:
            await body.attempt("stop")
            if await danger(open_now, open_now):
                await shut(open_now, done)
        raise
    here, raw, taken, left_, claims = done, {}, [], [], body.memory("vein claims")
    try:
        for t in take if not stopped else ():
            c, i = tuple(t["ore"]), steps.index(tuple(t["stand"]))
            key = " ".join(map(str, c))
            if (await pick())[1] <= spare + 3 or len((await body.state())["inventory"]) > FULL or await body.count(FILL) < 4:
                await up(here)
                here = 0
                if not store:
                    left_.append({"at": list(c), "why": "worn, full or without blocks to fill with, and no store is named"})
                    body.got(left=left_)
                    break
                if (await pick())[1] <= spare + 3:
                    await renew()
                await body.come_to(store)
                await body.stow(store)
                if await body.count(FILL) < 8:
                    await body.fetch(store, {FILL: 16})
                await body.goto([x0 + 0.5, top, z0 + 0.5], range=0.8)
            if other := next((v["who"] for k, v in claims.items() if v["who"] != body.name and time.time() - v["since"] < CLAIM and max(abs(p - int(q)) for p, q in zip(c, k.split())) <= 3), None):
                left_.append({"at": list(c), "why": f"{other} is at work there"})
                body.got(left=left_)
                continue
            claims[key] = {"who": body.name, "since": time.time()}
            try:
                body.say(f"to the ore at {list(c)}")
                await walk(here, i)
                here = i
                got, choked = await breathing(take_out(c, i), i)
                if choked:
                    stopped = got
                    left_.append({"at": list(c), "why": got["why"]})
                    body.got(left=left_)
                    break
                why, over = got
                if why:
                    left_.append({"at": list(c), "why": why})
                    body.got(left=left_)
                if over:
                    stopped = {"why": why, "at": list(c), "feet": list(steps[i]), "shut": not open_now}
                    break
                if len(lost) > 1:
                    stopped = {"why": "two were broken and nothing of them came to hand", "at": list(c), "feet": list(steps[i]), "shut": True}
                    break
                done = i
                await look_about()
            finally:
                claims.pop(key, None)
    except (Failed, asyncio.CancelledError) as f:
        # (Whatever it was that ended it: no hole is left open, if he can still fill it.)
        if open_now and getattr(f, "kind", None) not in ("died", "busy"):
            await body.attempt("stop")
            await fill(here)
            await body.attempt("equip", what=PICK)  # (Not the stone he filled with: who digs on by single orders digs with what is held.)
        raise
    done = here
    await look_about()
    level, _ = await pick()
    body.got(level=level, dug=dug, steps=done, feet=list(steps[done]), stopped=stopped)
    if await to_hand():  # (As above; and where none is good for more work, the one there is.)
        await body.attempt("equip", what=PICK)
    if stay and stopped and stopped.get("shut") and stopped["why"] in STAYS:
        await walk(done, max(0, done - 3))
        body.got(waits=list(steps[max(0, done - 3)]))
        return {}
    await up(done)
    if store:
        body.say("putting away what was dug")
        await body.come_to(store)
        try:
            await body.stow(store)
        except Failed as f:
            if f.kind != "full":
                raise
            body.got(note="the chests are full: what was dug is still in hand")
    return {}
