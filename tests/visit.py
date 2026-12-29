#!/usr/bin/env python3
"""Going to a chest that is hard to come to: on foot or not at all, and no block broken on the way to it.

For a test server only: it builds in the air, hands out things, and asks for blocks by the server's console.
  CONSOLE=<file the console reads> LOG=<the server's logs/latest.log> PORT=25620 python tests/visit.py
"""
import json, os, re, sys, threading, time, urllib.error, urllib.request

PORT, CONSOLE, LOG = int(os.environ.get('PORT', '25620')), os.environ['CONSOLE'], os.environ['LOG']
if PORT == 25660: sys.exit('not on the server of a real run')
N, M, K = 'Pip', 'Mia', 'Kay'
GOLD = 'minecraft:gold_ingot'
X, Y, Z = 2000 + 64 * (int(time.time()) // 60 % 60), 150, 800      # (somewhere else each time)
bad = []


def q(order, **b):
    r = urllib.request.Request(f'http://127.0.0.1:{PORT}/{order}', json.dumps(b).encode(), {'Content-Type': 'application/json'})
    try:
        return json.load(urllib.request.urlopen(r, timeout=300))
    except urllib.error.HTTPError as e:
        return json.load(e)


def con(*lines, wait=.8):
    with open(CONSOLE, 'a', newline='\n') as f: f.write(''.join(l + '\n' for l in lines))
    time.sleep(wait)


def check(what, ok, *more):
    print('ok  ' if ok else 'BAD ', what, *(more if not ok or os.environ.get('ALL') else ()), flush=True)
    if not ok: bad.append(what)


def has(name, kind):
    return sum(s['count'] for s in q('state', name=name)['inventory'] if s and (s['id'] == kind or s['id'].startswith(kind + '@')))


def at(name, x, y, z):
    con(f'tp {name} {x + .5} {y} {z + .5}')


def changed(cells):
    """Which of {cell: block} are something else now, by the console's own word."""
    start = os.path.getsize(LOG)
    con(*(f'testforblock {x} {y} {z} minecraft:{b}' for (x, y, z), b in cells.items()), wait=2)
    with open(LOG, encoding='utf-8', errors='replace') as f:
        f.seek(start)
        found = {tuple(map(int, m)) for m in re.findall(r'found the block at (-?\d+), ?(-?\d+), ?(-?\d+)', f.read())}
    if not found: sys.exit('the log tells nothing of testforblock: is LOG the right file?')
    return sorted(set(cells) - found)


def build(cells):
    con(*(f'setblock {x} {y} {z} minecraft:{b}' for (x, y, z), b in cells.items()), wait=2)


def fetch(chest, wait=200):
    return q('fetch', name=N, what=GOLD, count=1, near=list(chest), radius=1, wait=wait)


def stocked(chest):
    """A bar of gold in the chest, put there by an agent, so that all of them know of it."""
    x, y, z = chest
    at(N, x, y, z + 2)
    for _ in range(6):      # (what is given lies on the ground first, and he picks it up)
        con(f'clear {N}', f'give {N} {GOLD} 8', wait=1.5)
        if has(N, GOLD) == 8: break
    else: sys.exit('the gold does not come to hand')
    for _ in range(6):      # (a chest just put there has to be seen first)
        q('look', name=N, at=[x + .5, y + .5, z + .5])
        r = q('stow', name=N, what=GOLD, near=list(chest), radius=1, wait=60)
        if r.get('ok') or 'no chest' not in str(r.get('error')): break
        time.sleep(1)
    check('  (the chest is stocked)', r.get('ok') and r.get('put'), r)
    con(f'clear {N}', f'give {N} minecraft:iron_pickaxe 1', f'give {N} minecraft:dirt 32')


for name in (N, M):
    if not any(a['name'] == name for a in q('agents')['agents']): q('spawn', name=name)
con('gamerule doMobSpawning false', 'difficulty 0', 'time set 1000')
for name in (N, M):
    for _ in range(8):      # (the ground is made under one who hangs in the air there: whoever falls first comes back)
        if q('state', name=name)['health'] <= 0: q('respawn', name=name)
        con(f'tp {name} {X}.5 {Y + 20} {Z}.5', wait=.3)
        con(f'setblock {X} {Y - 1} {Z} minecraft:stone', f'tp {name} {X}.5 {Y} {Z}.5', wait=1.5)
        s = q('state', name=name)
        if s['health'] > 0 and abs(s['pos'][1] - Y) < 1: break
    else: sys.exit(f'{name} does not come to stand there')
time.sleep(3)
floor = {(X + dx, Y - 1, Z + dz): 'stone' for dx in range(-6, 46) for dz in range(-6, 9)}
build(floor)

# ---- a row of chests with a strip behind it, a step lower than the grass beyond (as at the camp)
row = {(X + dx, Y, Z): 'chest' for dx in (0, 1, 3, 4)} | {(X + dx, Y, Z): 'stone' for dx in (-1, 2, 5)}
hedge = {(X + dx, Y, Z - 2): 'grass' for dx in range(-2, 7)} | {(X + dx, Y, Z - 1): 'stone' for dx in (-2, 6)}
build(row | hedge)
stocked((X, Y, Z))
at(N, X + 5, Y, Z - 1)
at(M, X, Y, Z + 1)
r = fetch((X, Y, Z))
check('from the strip behind the chests', r.get('ok') and has(N, GOLD) == 1, r)
check('  and every block as it was', not changed(row | hedge | floor), changed(row | hedge | floor))

# ---- a chest at the end of a passage, with one place to use it from, and that taken
end = (X + 14, Y, Z)
walls = {(X + 14 + dx, Y + dy, Z + dz): 'stone' for dx in (-1, 0, 1) for dy in (0, 1, 2) for dz in range(0, 6) if dx or dy == 2 or not dz}
walls |= {(X + 14 + dx, Y + dy, Z - 1): 'stone' for dx in (-1, 0, 1) for dy in (0, 1, 2)}
walls[end] = 'chest'
walls[(X + 14, Y + 1, Z)] = 'air'
build(walls)
stocked(end)
at(N, X + 14, Y, Z + 8)
at(M, X + 14, Y, Z + 1)
began = time.time()
r = fetch(end)
took = time.time() - began
check('one place taken: from another place in the passage, or a no that says who stands there', r.get('ok') or M in str(r.get('error')), r)
check(f'  within three minutes ({took:.0f} s)', took < 180)
check('  and every block as it was', not changed(walls), changed(walls))

# ---- every place in the passage taken: he pushes them closer together till he reaches the chest, or a no with the names;
# and once they move on, he comes to it
crowd = (M, K, 'Lou', 'Max', 'Ned')      # (the fifth place is still within reach of the chest)
for n in crowd:
    if not any(a['name'] == n for a in q('agents')['agents']): q('spawn', name=n)


def fill():
    con(f'clear {N}', f'give {N} minecraft:iron_pickaxe 1')
    at(N, X + 14, Y, Z + 8)
    for i, n in enumerate(crowd):
        if q('state', name=n)['health'] <= 0: q('respawn', name=n)
        at(n, X + 14, Y, Z + 1 + i)


fill()
began = time.time()
r = fetch(end)
took = time.time() - began
check('all five places taken: come to it by pushing in, or a no that names one of them', r.get('ok') or any(n in str(r.get('error')) for n in crowd), r)
check(f'  after some waiting, and within three minutes ({took:.0f} s)', 3 < took < 180)
check('  and every block as it was', not changed(walls), changed(walls))
fill()
t = threading.Timer(4, lambda: con(*(f'tp {n} {X + 18 + 2 * i}.5 {Y} {Z + 6}.5' for i, n in enumerate(crowd))))
t.start()
r = fetch(end)
t.join()
check('taken for four seconds: come to all the same', r.get('ok') and has(N, GOLD) == 1, r)
check('  and every block as it was', not changed(walls), changed(walls))

# ---- somebody where the way drops down, with nothing beside him: named, or gone round
ledge = {(X + 22 + dx, Y + 1, Z + dz): 'stone' for dx in range(0, 3) for dz in range(0, 3)}
build(ledge | {(X + 25, Y - 1, Z + dz): 'air' for dz in (-1, 0, 2, 3)} | {(X + 26, Y - 1, Z + dz): 'air' for dz in (-1, 0, 2, 3)})
far = (X + 28, Y, Z + 1)
build({far: 'chest'})
stocked(far)
at(N, X + 23, Y + 2, Z + 1)
at(M, X + 25, Y, Z + 1)
r = fetch(far)
check('somebody under the drop: gone round him, or a no with his name', r.get('ok') or M in str(r.get('error')), r)
check('  and every block as it was', not changed(ledge), changed(ledge))

# ---- a pillar with two ways down, somebody under each: waited for five seconds at the first, and as long at the second
if not any(a['name'] == K for a in q('agents')['agents']): q('spawn', name=K)
patch = {(X + dx, Y - 1, Z + dz): 'stone' for dx in range(0, 13) for dz in range(18, 25)}
patch |= {(X + dx, Y - 1, Z + dz): 'air' for dx in (5, 7) for dz in (20, 22)}
pillar = {(X + 6, Y + dy, Z + 21): 'stone' for dy in (0, 1)} | {(X + 6, Y + dy, Z + dz): 'stone' for dy in range(0, 5) for dz in (20, 22)}
build(patch | pillar)
for name, dx, dy in ((N, 6, 2), (M, 7, 0), (K, 5, 0)): at(name, X + dx, Y + dy, Z + 21)
r = q('goto', name=N, to=[X + 11, Y, Z + 21], walk=True, wait=60)
check('both ways down taken: a no with a name, and he still stands above', not r.get('ok') and any(n in str(r.get('error')) for n in (M, K)) and r.get('pos', [0, 0])[1] > Y + 1, r)
check('  waited at the second as long as at the first', 200 <= r.get('ticks', 0) < 400, r)
at(M, X + 12, Y, Z + 18)
r = q('goto', name=N, to=[X + 11, Y, Z + 21], walk=True, wait=60)
check('  one of them gone: down there', r.get('ok'), r)

# ---- shut in: near the chest nothing is broken, far from it a way out into the open
def cell(dx):
    c = {(X + dx + a, Y + b, Z + d): 'stone' for a in range(-2, 3) for b in range(0, 6) for d in range(-2, 3)}
    for b in range(0, 2): c[(X + dx, Y + b, Z)] = 'air'
    return c


at(M, X + 40, Y, Z + 6)
for dx, broken in ((12, False), (36, True)):
    build({(x, y, z): 'air' for x in range(X + dx - 3, X + dx + 4) for y in range(Y, Y + 7) for z in range(Z - 2, Z + 7)})
    box = cell(dx)
    at(N, X + 1, Y, Z + 2)
    build(box)
    con(f'clear {N}', f'give {N} minecraft:iron_pickaxe 1')
    at(N, X + dx, Y, Z)
    r = fetch((X, Y, Z))
    gone = changed(box)
    if broken:
        check('shut in 36 blocks off: out into the open and to the chest', r.get('ok') and gone, r, gone)
        check('  and the chests stand', not changed(row | hedge), changed(row | hedge))
    else:
        check('shut in 12 blocks off: a no, and nothing broken', not r.get('ok') and not gone, r, gone)
        check('  which says that there is no way', 'no way' in str(r.get('error')), r)

print(f'{len(bad)} bad' if bad else 'all well')
sys.exit(bool(bad))
