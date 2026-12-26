#!/usr/bin/env python3
"""scripts/nether/rise.py in a pretend piece of the Nether, with no server: python tests/nether_rise.py
Lava runs a cell in ten ticks and seven cells far, falls first, and burns; eyes go over what is near twice a second, cell by cell, as in the mod's Sight.near;
gravel falls a cell in two ticks, smothers whom it buries and breaks up on a torch; a cobblestone takes seven ticks and goes only from the cell named; a body walks a cell in five ticks. Nothing here is shown to work in the game."""
import collections, math, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts" / "nether"))
import nether as N, rise as R

ROCK, COB, LAVA, GRAVEL, SOUL = "minecraft:netherrack@0", "minecraft:cobblestone@0", "minecraft:lava@0", "minecraft:gravel@0", "minecraft:soul_sand@0"
FAILS = []
ONLY = sys.argv[1] if len(sys.argv) > 1 else ""                 # "rest": without the lava at every place, which takes minutes


def check(what, good, more=""):
    print("ok  " if good else "FAIL", what, "" if good else more)
    if not good: FAILS.append(what)


class World:
    slow = False                                               # gravel falls as the game's falling block does: seven ticks for the first cell, and no block goes where it is on its way
    about = ()                                                 # the kinds of things near him
    def __init__(w, blocks=(), a=(0, 10, 0), b=(-3, 10, 0), call=1):
        w.c, w.lava, w.t, w.call, w.log, w.seen = dict(blocks), {}, 0, call, [], {}
        w.lava = {k: 0 for k, v in w.c.items() if v == LAVA}
        for k in w.lava: del w.c[k]
        w.next, w.v, w.looked, w.falls, w.due = {}, 0, {}, [], {}
        w.pos, w.hp, w.task, w.done, w.no_cobble, w.push, w.eyes = {"A": a, "B": b}, {"A": 20, "B": 20}, {}, {}, set(), None, 10
        for n in "AB": w.near(n)
        for k in w.lava: w.seen.pop(k, None) if not w.open_beside(k) else None

    def open_beside(w, k): return any(w.kind(R.add(k, d)) == "air" for d in R.SIDES)

    # the shelf is open for x <= 0 over a floor at y 9; everything beyond is rock
    def kind(w, k):
        if k in w.lava: return "minecraft:lava@%d" % w.lava[k]
        if k in w.c: return w.c[k]
        return "air" if k[0] <= 0 and k[1] >= 10 else ROCK

    def flows_into(w, k): return k not in w.lava and (w.kind(k) == "air" or "torch" in w.kind(k))

    def set(w, k, v):
        w.lava.pop(k, None)
        w.c[k] = v
        w.v += 1

    def tick(w):
        w.t += 1
        # lava: each cell looks at what is free round it, and runs there ten ticks later
        for k, m in list(w.lava.items()):
            down = R.add(k, (0, -1, 0))
            if m:
                sides = [w.lava.get(R.add(k, d)) for d in R.SIDES[:4]]
                if not (R.add(k, (0, 1, 0)) in w.lava or m < 8 and any(s is not None and (0 if s >= 8 else s) < m for s in sides)):
                    if w.t >= w.next.setdefault(k, w.t + 10): w.set(k, "air"); w.next.pop(k)
                    continue
            to = [(down, 8)] if w.flows_into(down) else [(R.add(k, d), (m % 8) + 1) for d in R.SIDES[:4] if w.flows_into(R.add(k, d)) and m % 8 < 7] if m == 0 or down not in w.lava else []
            if not to: w.next.pop(k, None)
            elif w.t >= w.next.setdefault(k, w.t + 10):
                for c, l in to: w.set(c, "air"); w.lava[c] = l; w.next.pop(c, None)
                w.next.pop(k)
        if w.slow:
            for k in [k for k, v in w.c.items() if v == GRAVEL]:
                d = R.add(k, (0, -1, 0))
                if w.kind(d) == "air" or d in w.lava:
                    if w.t >= w.due.setdefault(k, w.t + 2): w.due.pop(k); w.falls.append([k[0], float(k[1]), k[2], 0.0]); w.set(k, "air")
                elif "torch" in w.kind(d): w.set(k, "air")
            for f in w.falls[:]:
                f[3] += .04; f[1] -= f[3]; f[3] *= .98
                c = (f[0], math.floor(f[1]), f[2])
                if w.kind(c) != "air" and c not in w.lava:
                    w.falls.remove(f); u = R.add(c, (0, 1, 0))
                    if "torch" not in w.kind(c) and (w.kind(u) == "air" or u in w.lava): w.set(u, GRAVEL)
        else:
            if w.t % 2 == 0:
                for k in sorted((k for k, v in w.c.items() if v == GRAVEL), key=lambda k: k[1]):
                    d = R.add(k, (0, -1, 0))
                    if w.kind(d) == "air" or d in w.lava: w.set(d, GRAVEL); w.set(k, "air")
                    elif "torch" in w.kind(d): w.set(k, "air")     # (it breaks up on a torch)
        for n, p in w.pos.items():
            if w.t % 10 == 0 and any(c in w.lava for c in (p, R.add(p, (0, 1, 0)))): w.hp[n] -= 4
            if w.t % 10 == 0 and w.kind(p) == GRAVEL == w.kind(R.add(p, (0, 1, 0))): w.hp[n] -= 1
            if w.t % w.eyes == 0: w.near(n)
            if n in w.task:
                try: r = next(w.task[n])
                except StopIteration as e: r = e.value or dict(ok=True)
                if r: w.done[n] = r; del w.task[n]

    def cast(w, e, to, far=None):
        """The cells on the way from the eye to a point, ending with the first that stops it."""
        d = [b - a for a, b in zip(e, to)]
        x = [math.floor(v) for v in e]
        s = [1 if v > 0 else -1 for v in d]
        t = [((c + (v > 0)) - a) / v if v else 1e9 for a, v, c in zip(e, d, x)]
        while True:
            yield tuple(x)
            if w.kind(tuple(x)) != "air" and "torch" not in w.kind(tuple(x)): return
            i = t.index(min(t))
            if t[i] > 1: return
            x[i] += s[i]
            t[i] += abs(1 / d[i]) if d[i] else 0

    def near(w, n):
        p = w.pos[n]
        if w.looked.get(n) == (p, w.v): return
        w.looked[n] = p, w.v
        e = (p[0] + .5, p[1] + 1.62, p[2] + .5)
        c = [math.floor(v) for v in e]
        for h in 0, 1, -1: w.seen[(p[0], p[1] + h, p[2])] = w.kind((p[0], p[1] + h, p[2]))
        for x in range(c[0] - 6, c[0] + 7):
            for y in range(c[1] - 6, c[1] + 7):
                for z in range(c[2] - 6, c[2] + 7):
                    k, mid = (x, y, z), (x + .5, y + .5, z + .5)
                    if math.dist(mid, e) > 6: continue
                    for i in range(3):
                        if k[i] == c[i]: continue
                        q = list(mid)
                        q[i] = k[i] + (.01 if mid[i] > e[i] else .99)
                        for s in w.cast(e, q): w.seen[s] = w.kind(s)

    def stands(w, k): return w.kind(k) in ("air",) or "torch" in w.kind(k)

    def walk(w, n, to):
        good = lambda k: w.stands(k) and w.stands(R.add(k, (0, 1, 0))) and w.kind(R.add(k, (0, -1, 0))) not in ("air",) and "lava" not in w.kind(R.add(k, (0, -1, 0)))
        from_, todo = {w.pos[n]: None}, collections.deque([w.pos[n]])
        while todo and to not in from_:
            k = todo.popleft()
            for d in R.SIDES[:4]:
                for h in 0, 1, -1:
                    m = (k[0] + d[0], k[1] + h, k[2] + d[2])
                    if m in from_ or not good(m) or h == 1 and not w.stands(R.add(k, (0, 2, 0))) or h == -1 and not w.stands(R.add(m, (0, 2, 0))) or abs(m[0]) + abs(m[2]) > 60: continue
                    from_[m] = k
                    todo.append(m)
        if to not in from_: return dict(ok=False, error="no way")
        way = [to]
        while from_[way[-1]]: way.append(from_[way[-1]])
        for k in way[-2::-1]:
            for _ in range(5): yield None
            if not (w.stands(k) or k in w.lava): return dict(ok=False, error="shut")
            w.pos[n] = k
        yield None

    def dig(w, n, at):
        was = w.kind(at)
        for _ in range(12):
            if w.kind(at) != was: return dict(ok=False, error="the block changed under the dig")
            yield None
        w.set(at, "air")
        w.log.append((w.t, "dug", at))
        return dict(ok=True, ticks=12)

    def place(w, n, at, what, cell):
        if w.push and w.push(at): w.pos[n] = R.add(w.pos[n], (-1, 0, 0)) if w.stands(R.add(w.pos[n], (-1, 0, 0))) else R.add(w.pos[n], (-1, -1, 0))
        if w.pos[n] != cell:
            w.log.append((w.t, "WANDERS", at))
            for _ in range(400): yield None
        for _ in range(7): yield None
        e = (cell[0] + .5, cell[1] + 1.62, cell[2] + .5)
        face = False
        for d in R.SIDES:                                      # a face of a neighbour that is seen through the cell itself
            b = R.add(at, d)
            if w.stands(b) or b in w.lava: continue
            q = [at[i] + .5 + .505 * d[i] for i in range(3)]
            cells = [c for c in w.thin(e, q)]
            face |= bool(cells) and cells[-1] == b and at in cells and math.dist(e, q) <= 4.5
        if not face: return dict(ok=False, error="no face")
        if any((f[0], f[2]) == (at[0], at[2]) and at[1] - 1 < f[1] < at[1] + 1 for f in w.falls): return dict(ok=False, error="gravel in the way")
        if at in w.no_cobble or not (w.kind(at) == "air" or at in w.lava): return dict(ok=False, error="there is something already")
        if any(at in (p, R.add(p, (0, 1, 0))) for p in w.pos.values()) and "torch" not in what: return dict(ok=False, error="somebody stands there")
        w.set(at, what + "@0")
        w.log.append((w.t, "set", at))
        return dict(ok=True)

    def thin(w, e, q):
        """(as cast, but seeing through lava, as a hand does)"""
        was, w.lava = w.lava, {}
        held = {k: w.c.get(k) for k in was}
        for k in was: w.c[k] = "air"
        out = list(w.cast(e, q))
        for k, v in held.items():
            if v is None: w.c.pop(k)
            else: w.c[k] = v
        w.lava = was
        return out

    def q(w, order, name=None, wait=None, **a):
        for _ in range(w.call): w.tick()
        if order == "time": return dict(ok=True, tick=w.t)
        if order == "state":
            p = w.pos[name]
            return dict(pos=[p[0] + .5, p[1], p[2] + .5], health=w.hp[name], alive=w.hp[name] > 0, dimension=-1, inventory=[])
        if order == "region":
            b = a["box"]
            kinds = ["unseen"]; cells = []
            for x in range(b[0], b[3] + 1):
                for z in range(b[2], b[5] + 1):
                    for y in range(b[1], b[4] + 1):
                        v = w.seen.get((x, y, z), "unseen")
                        if v not in kinds: kinds.append(v)
                        cells.append(kinds.index(v))
            return dict(ok=True, kinds=kinds, cells=cells)
        if order == "entities": return dict(entities=[dict(type=t, distance=2) for t in w.about])
        if order == "equip": return dict(ok=True)
        if order == "stop":
            if name in w.task: del w.task[name]; w.done[name] = dict(ok=False, error="stopped")
            return dict(ok=True)
        if order != "wait":
            if name in w.task: return dict(ok=False, error="busy")
            w.done.pop(name, None)
            w.task[name] = dict(goto=lambda: w.walk(name, tuple(math.floor(v) for v in a["to"])), dig=lambda: w.dig(name, tuple(a["at"])), place=lambda: w.place(name, tuple(a["at"]), a["what"], tuple(a["from"])))[order]()
        for i in range(int((45 if wait is None else wait) * 20) + 1):
            if name not in w.task: return w.done.get(name, dict(ok=True))
            w.tick()
        return dict(ok=True, running=order, ticks=int((wait or 0) * 20), pos=w.pos[name])


STAIR = R.way((0, 10, 0), [(1, 0, 1, 8), (1, 0, 0, 12)])       # level from (8, 18, 0) on
FLAT = R.way((0, 10, 0), [(1, 0, 0, 20)])
BEND = R.way((0, 10, 0), [(1, 0, 0, 4), (1, 0, 1, 5), (1, 0, 0, 3)])       # the foot of the climb is (4, 10, 0)


def run(way=STAIR, blocks=(), **more):
    w = World({k: v for k, v in dict(blocks).items()}, call=more.pop("call", 1))
    for k, v in more.items(): setattr(w, k, v)
    N.q, N.say = w.q, lambda *a: w.log.append((w.t, *a))
    clock = lambda: w.t / 20
    def sleep(s): [w.tick() for _ in range(max(1, round(s * 20)))]
    R.time = N.time = type("clock", (), dict(time=staticmethod(clock), sleep=staticmethod(sleep)))
    r = R.Dig("A", way, "B", 4000).run()
    for _ in range(600): w.tick()                              # (and half a minute after they are home)
    return w, r


def home(w, r): return r["ok"] and w.hp == {"A": 20, "B": 20} and w.pos["A"][0] <= 1 and w.pos["B"][0] <= 0


def dry(w): return not any(k[0] <= 0 for k in w.lava)


for name, way in ("stair", STAIR), ("tunnel", FLAT):
    w, r = run(way)
    check(name + ": dug to its end, both home, nothing shut", home(w, r) and r["why"] == "all of it is dug" and not r["shut"], (r, w.pos, w.log[-6:]))
# lava at every place round the way, unseen till the hole beside it is opened
for name, way in (("stair", STAIR), ("tunnel", FLAT)) if ONLY != "rest" else ():
    for i in 1, 2, 3, 5, 9, 12:
        c = way[i]
        for d in (0, -1, 0), (0, 0, 1), (0, 1, -1), (0, 2, 0), (0, 3, 0), (1, 1, 0), (1, 0, 0):
            if World().open_beside(R.add(c, d)) or R.add(c, d)[0] <= 0: continue
            for call in 1, 2:
                w, r = run(way, {R.add(c, d): LAVA}, call=call)
                far = d[1] == 3 and way[i][1] == way[i + 1][1]  # (a cell of rock between: it need not be found)
                first = r["steps"] == 0 and call > 1 or r["steps"] == 1 and way is FLAT            # (nowhere to run to: he may be touched, once)
                check(f"{name}: lava {d} from cell {i}, {call} ticks an order: " + ("not killed" if first else "unhurt") + ", both home",
                      (w.hp["A"] >= 16 and r["home"] if first else home(w, r)) and (far or "lava" in r["why"]) and dry(w), (r, w.hp, w.pos, w.log[-8:]))
    # the cobblestone for the hole doesn't go: only the plug holds it
    for i in 2, 3, 5, 6, 7, 9, 12:
        c = way[i]
        for d in (0, 0, 1), (0, 1, -1), (1, 1, 0), (0, 2, 0):
            l = R.add(c, d)
            if World().open_beside(l): continue
            w, r = run(way, {l: LAVA}, no_cobble={R.add(way[j], (0, h, 0)) for j in (i, i + 1) for h in (0, 1, 2)})
            if "NOT SHUT" in r["why"]:
                check(f"{name}: lava {d} from cell {i} and the hole can't be shut: a plug, both home, " + ("not killed" if i < 4 and way is FLAT else "unhurt"), w.hp["A"] >= (16 if i < 4 and way is FLAT else 20) and w.hp["B"] == 20 and r["home"] and (dry(w) or i < 2) and (all(r.get("plug", [False])) or i < 2), (r, w.hp, w.pos, w.log[-8:]))
cave = lambda xs, ys, zs: {(x, y, z): "air" for x in xs for y in ys for z in zs}
w, r = run(STAIR, cave(range(12, 16), range(18, 22), range(-2, 3)))
check("a cave ahead: shut, both home", home(w, r) and "open space" in r["why"] and r["shut"] == 1 and all(r["plug"]), (r, w.log[-6:]))
w, r = run(STAIR, cave(range(11, 15), range(12, 18), range(-2, 3)))
check("a cave under the floor: not stepped on, both home", home(w, r) and "open space" in r["why"], (r, w.log[-6:]))
w, r = run(STAIR, {(11, 17, 0): "air"})
check("a small hollow under the floor: filled, and on", home(w, r) and r["why"] == "all of it is dug" and w.kind((11, 17, 0)) == COB, (r, w.log[-6:]))
w, r = run(STAIR, {(11, 18, 1): "air", (12, 18, 1): LAVA})
check("a small hollow beside it with lava behind: shut", home(w, r) and "lava" in r["why"], (r, w.log[-6:]))
w, r = run(STAIR, {**{(10, y, 0): GRAVEL for y in (20, 21, 22)}, (12, 17, 0): SOUL, (14, 17, 0): GRAVEL})
check("gravel over the tunnel, soul sand and gravel under it: taken out, cobblestone for a floor", home(w, r) and w.kind((12, 17, 0)) == COB == w.kind((14, 17, 0)), (r, w.log[-6:]))
w, r = run(STAIR, {(5, y, 0): GRAVEL for y in (18, 19)})
check("gravel over the uppermost cell of the stair falls past it: taken out of the way", home(w, r) and r["steps"] > 5, (r, w.log[-6:]))
w, r = run(STAIR, {(12, 18, 1): LAVA}, push=lambda at: at[0] >= 11 and "torch" not in str(at) and at[1] != 18 or at == (12, 18, 0))
check("pushed out of his cell as he shuts it: ended at once, the plug holds, unhurt", w.hp == {"A": 20, "B": 20} and dry(w) and r["home"], (r, w.hp, w.log[-8:]))
w, r = run(FLAT, about=("EntityPlayerMP", "Item", "XPOrb"))
check("dropped things on the ground, as the game names them: on", home(w, r) and r["why"] == "all of it is dug", (r, w.log[-6:]))
w, r = run(FLAT, about=("Item", "Ghast"))
check("a ghast near: home before the first step", home(w, r) and "Ghast" in r["why"] and not r["steps"], (r, w.log[-6:]))
w, r = run(BEND)
check("level, then a climb: dug to its end, both home, nothing shut", home(w, r) and r["why"] == "all of it is dug" and not r["shut"], (r, w.pos, w.log[-6:]))
for i in 3, 4, 5:
    c = BEND[i]
    for d in (0, 3, 0), (0, 2, 1), (1, 2, 0), (1, 3, 0):
        for call in 1, 2:
            w, r = run(BEND, {R.add(c, d): LAVA}, call=call)
            check(f"lava {d} from cell {i} at the foot of a climb, {call} ticks an order: unhurt, both home", home(w, r) and dry(w) and ("lava" in r["why"] or r["why"] == "all of it is dug"), (r, w.hp, w.pos, w.log[-8:]))
over = lambda h, more={}: {**{(4, 13 + j, 0): GRAVEL for j in range(h)}, **more}
for h in 1, 2:
    w, r = run(BEND, over(h))
    check(f"gravel, {h} high, over the foot of the climb: it breaks up on the torch, and on", home(w, r) and r["why"] == "all of it is dug", (r, w.hp, w.log[-8:]))
    for call in 1, 2, 3:
        w, r = run(BEND, over(h, {(4, 13 + h, 0): LAVA}), call=call)
        check(f"and lava over the gravel, {call} ticks an order: the hole or the way shut, unhurt, both home", w.hp == {"A": 20, "B": 20} and r["home"] and (all(r["plug"]) if "plug" in r else "NOT SHUT" not in r["why"]) and dry(w), (r, w.hp, w.log[-8:]))
for way, k in (STAIR, (4, 17, 0)), (BEND, (9, 17, 0)):
    for call in 2, 3:
        w, r = run(way, {k: GRAVEL, R.add(k, (0, 1, 0)): LAVA}, call=call)
        check(f"gravel in the roof at {k} and lava over it, {call} ticks an order: the hole or the way shut, unhurt, both home", w.hp == {"A": 20, "B": 20} and r["home"] and (all(r["plug"]) if "plug" in r else "NOT SHUT" not in r["why"]) and dry(w), (r, w.hp, w.log[-8:]))
# gravel of any height at every place over the way, and lava on it or beside its top: nobody sees that before the gravel is gone
GRAVELLED = [(name, way, i, x, y, h, top, slow) for name, way in (("tunnel", FLAT), ("stair", STAIR), ("bend", BEND)) for i in (1, 2, 4) for x, y in ((0, 2), (0, 3), (1, 1), (1, 2), (1, 3)) for h in (1, 2, 4) for top in (("lava", "side") if h == 1 else ("lava",)) for slow in (False, True)]
for name, way, i, x, y, h, top, slow in GRAVELLED if ONLY != "rest" else [g for g in GRAVELLED if g[2] == 2 and g[5] < 4 and g[6] == "lava"]:
    foot, k = {c for m in way[:i + 1] for c in (m, R.add(m, (0, 1, 0)))}, R.add(way[i], (x, y, 0))
    env = {R.add(k, (0, j, 0)): GRAVEL for j in range(h)} | {R.add(k, (0, h, 0) if top == "lava" else (0, h - 1, 1)): LAVA}
    if k in foot or any(R.add(c, d)[0] <= 0 for c in env for d in R.SIDES): continue
    for call in 1, 3:
        w, r = run(way[:i + 5], env, call=call, slow=slow)
        touched = top == "side" and call == 3       # (lava beside the cell itself is seen as late as behind rock)
        check(f"{name}: gravel {h} high {(x, y)} from cell {i}, falling {'slowly' if slow else 'fast'}, lava {'on it' if top == 'lava' else 'beside its top'}, {call} ticks an order: {'not killed' if touched else 'unhurt'}, both home",
              w.hp["B"] == 20 and w.hp["A"] >= (16 if touched else 20) and r["home"] and dry(w), (r, w.hp, w.log[-8:]))
# on a climb gravel can fall past the upper cell into the one before him, and hides it: no cobblestone goes into that one then
for h in 1, 2, 4:
    for top in ROCK, LAVA:
        for call in 1, 2, 3:
            for slow in False, True:
                k = R.add(STAIR[2], (0, 3, 0))
                w, r = run(STAIR[:6], {R.add(k, (0, j, 0)): GRAVEL for j in range(h)} | {R.add(k, (0, h, 0)): top}, call=call, slow=slow)
                check(f"gravel {h} high, {'lava' if top == LAVA else 'rock'} on it, that falls past the upper cell of a climb, {'slowly' if slow else 'fast'}, {call} ticks an order: " + ("unhurt, both home" if top == LAVA else "dug to the end"),
                      home(w, r) and dry(w) and " at c" not in r["why"] and (top == LAVA or r["why"] == "all of it is dug"), (r, w.hp, w.log[-8:]))
# ores taken on both sides at every step: the holes don't lead lava round the plug
VEIN = "gregtech:gt.blockores2@1022"
for name, way in ("tunnel", FLAT), ("stair", STAIR):
    for i in 5, 7:
        for d in (0, 2, 0), (1, 1, 0), (2, 1, 0):
            l = R.add(way[i], d)
            if World().open_beside(l): continue
            w, r = run(way, {**{R.add(way[j], (0, 1, z)): VEIN for j in range(1, i + 1) for z in (1, -1)}, l: LAVA}, no_cobble={R.add(way[j], (0, h, 0)) for j in (i, i + 1) for h in (0, 1, 2)})
            check(f"{name}: ores taken on both sides, and lava {d} from cell {i} that can't be shut out: the plug holds, unhurt", w.hp == {"A": 20, "B": 20} and r["home"] and dry(w), (r, w.hp, w.log[-8:]))
    for h in 0, 1:
        w, r = run(way[:12], {R.add(way[5], (0, h, 1)): VEIN})
        check(f"{name}: an ore beside the {'head' if h else 'feet'}: taken, its hole shut, and on", home(w, r) and r["ores"] == 1 and r["why"] == "all of it is dug" and w.kind(R.add(way[5], (0, h, 1))) == COB, (r, w.log[-8:]))
class NoTorch(World):
    def place(w, n, at, what, cell):
        if "torch" in what: yield None; return dict(ok=False, error="none left")
        return (yield from super().place(n, at, what, cell))
was, World = World, NoTorch
w, r = run(BEND, over(2))
World = was
check("no torch for the foot of the climb: not dug on from there", home(w, r) and "no torch" in r["why"] and r["steps"] == 3, (r, w.log[-6:]))
class Breaks(World):
    """The order for the first cobblestone by the lava goes wrong, once: it was sent, or it was not."""
    sent = broke = False
    def q(w, order, name=None, wait=None, **a):
        if order == "place" and not w.broke and "cobble" in a["what"] and a["at"][0] >= 9:
            w.broke = True
            if w.sent: super().q(order, name=name, wait=0, **a)
            raise RuntimeError("timed out")
        return super().q(order, name=name, wait=wait, **a)
World = Breaks
for sent in False, True:
    w, r = run(FLAT, {(9, 10, 1): LAVA}, sent=sent)
    check(f"a fault as he shuts the hole, the order {'sent' if sent else 'not sent'}: the plug set from where he went back to, unhurt", w.broke and "FAULT" in r["why"] and r.get("plug") == [True, True] and w.hp == {"A": 20, "B": 20} and dry(w) and r["home"], (r, w.hp, w.pos, w.log[-8:]))
print(f"{len(FAILS)} failed" if FAILS else "all well")
sys.exit(bool(FAILS))
