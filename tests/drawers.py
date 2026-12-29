#!/usr/bin/env python3
"""Drawers (Storage Drawers) as a part of the store: looked into, taken out of and put into by `store`, `fetch` and `stow`.

For a test server of the whole pack only: it hands out things and clears the ground by the server's console.
  CONSOLE=<file the console reads> PORT=25620 python tests/drawers.py
"""
import json, os, sys, time, urllib.error, urllib.request

PORT, CONSOLE = int(os.environ.get('PORT', '25620')), os.environ['CONSOLE']
if PORT == 25660: sys.exit('not on the server of a real run')
N, M = 'Pip', 'Mia'
NUGGET, COBBLE, SAND, GOLD = 'minecraft:gold_nugget', 'minecraft:cobblestone', 'minecraft:sand', 'minecraft:gold_ingot'
X, Y, Z = 2000 + 64 * (int(time.time()) // 60 % 60), 150, 400      # (somewhere else each time: what lay about the last time is picked up)
bad = []


def q(order, **b):
    r = urllib.request.Request(f'http://127.0.0.1:{PORT}/{order}', json.dumps(b).encode(), {'Content-Type': 'application/json'})
    try:
        return json.load(urllib.request.urlopen(r, timeout=200))
    except urllib.error.HTTPError as e:
        return json.load(e)


def con(*lines, wait=.8):
    with open(CONSOLE, 'a', newline='\n') as f: f.write(''.join(l + '\n' for l in lines))
    time.sleep(wait)


def check(what, ok, *more):
    print('ok  ' if ok else 'BAD ', what, *(more if not ok else ()), flush=True)
    if not ok: bad.append(what)


def has(name, kind):
    return sum(s['count'] for s in q('state', name=name)['inventory'] if s and (s['id'] == kind or s['id'].startswith(kind + '@')))


def floor(name, dx, dz=0):
    con(f'tp {name} {X + dx + .5} {Y} {Z + dz + .5}')


def fresh(name, *give):
    con(f'clear {name}', *(f'give {name} {g}' for g in give), wait=1)
    for _ in range(20):      # (what is given lies on the ground first, and is picked up a moment later)
        if all(has(name, g.split()[0]) for g in give): break
        time.sleep(.2)


def put_down(at, block, meta):
    """Drawers put down by hand, so that they face who puts them down; he stands south of them."""
    fresh(N, f'{block} 1 {meta}')
    floor(N, at[0] - X, 2)
    r = q('place', name=N, at=at, what=block, wait=60)
    check(f'{block}@{meta} put down', r.get('ok'), r)


def seen(at):
    r = q('store', name=N, near=at, radius=1)
    return next((c for c in r.get('each', []) if c.get('at') == at), None), r


for name in (N, M):
    if not any(a['name'] == name for a in q('agents')['agents']): q('spawn', name=name)
con('gamerule doMobSpawning false', 'difficulty 0')
for name in (N, M):
    for _ in range(8):      # (the ground is made under one who hangs in the air there: whoever falls first comes back)
        if q('state', name=name)['health'] <= 0: q('respawn', name=name)
        con(f'tp {name} {X}.5 {Y + 20} {Z}.5', wait=.3)
        con(f'setblock {X} {Y - 1} {Z} minecraft:stone', f'tp {name} {X}.5 {Y} {Z}.5', wait=1.5)
        s = q('state', name=name)
        if s['health'] > 0 and abs(s['pos'][1] - Y) < 1: break
    else: sys.exit(f'{name} does not come to stand there')
time.sleep(3)
con(*(f'setblock {X + dx} {Y + dy} {Z + dz} minecraft:{"stone" if dy < 0 else "air"}' for dy in (-1, 0, 1, 2) for dx in range(-3, 28) for dz in range(-3, 6)), wait=3)
floor(N, 0, 2)
floor(M, 3, 3)

one, two, four, chest = [X, Y, Z], [X + 6, Y, Z], [X + 12, Y, Z], [X + 18, Y, Z]
FULL1, FULL2, FULL4 = ('StorageDrawers:fullDrawers%d' % i for i in (1, 2, 4))

# ---- one drawer: begun, looked into, filled, emptied
put_down(one, FULL1, 0)
s, r = seen(one)
check('nothing is told of drawers nobody has opened', s is None or s.get('holds') is None, r)
fresh(N, f'{NUGGET} 64', f'{NUGGET} 64', f'{NUGGET} 60', f'{COBBLE} 10')
r = q('stow', name=N, what=NUGGET, near=one, radius=1, wait=90)
check('an empty drawer is not begun unasked', not r.get('ok') and has(N, NUGGET) == 188, r)
r = q('stow', name=N, what=NUGGET, near=one, radius=1, **{'in': FULL1}, wait=90)
s, all_ = seen(one)
check('begun when the order names it: all 188 in', r.get('ok') and has(N, NUGGET) == 0 and has(N, COBBLE) == 10, r)
check('told: 188 and the room left', s and s['drawers'][0]['count'] == 188 and s['drawers'][0]['room'] == 64 * 64 - 188, s)
check('no slot of it is told as free', all_.get('freeSlots') == 0, all_)
r = q('fetch', name=N, what=NUGGET, count=135, near=one, radius=1, wait=90)
check('135 fetched: two stacks and seven', r.get('ok') and has(N, NUGGET) == 135, r)
check('53 left, as told', seen(one)[0]['drawers'][0]['count'] == 53, seen(one)[0])
r = q('fetch', name=N, what=NUGGET, count=100, near=one, radius=1, wait=90)
check('more than there is: what there is, and no', not r.get('ok') and has(N, NUGGET) == 188, r)

# ---- what it is not for goes past it
fresh(N, f'{NUGGET} 64', f'{NUGGET} 3')
q('stow', name=N, what=NUGGET, near=one, radius=1, **{'in': FULL1}, wait=90)
con(f'setblock {chest[0]} {chest[1]} {chest[2]} minecraft:chest')
fresh(N, f'{NUGGET} 20', f'{COBBLE} 33', 'minecraft:iron_pickaxe 1')
r = q('stow', name=N, near=[X + 9, Y, Z], radius=12, wait=120)
check('nuggets into the drawer, cobblestone into the chest, the pickaxe kept', r.get('ok') and seen(one)[0]['drawers'][0]['count'] == 87 and has(N, COBBLE) == 0 and has(N, 'minecraft:iron_pickaxe') == 1, r, seen(one)[0])
r = q('fetch', name=N, take=[{'what': NUGGET, 'count': 30}, {'what': COBBLE, 'count': 33}], near=[X + 9, Y, Z], radius=12, wait=120)
check('and both fetched again in one errand', r.get('ok') and has(N, NUGGET) == 30 and has(N, COBBLE) == 33, r)

# ---- somebody else at it: not known till looked into again
fresh(M)
floor(M, 0, 2)
q('fetch', name=M, what=NUGGET, count=7, near=one, radius=1, wait=90)
check('what one takes out, all know', seen(one)[0]['drawers'][0]['count'] == 50, seen(one)[0])
fresh(N)
import threading
t = threading.Thread(target=lambda: q('fetch', name=M, what=NUGGET, count=20, near=one, radius=1, wait=120))
t.start()
r = q('fetch', name=N, what=NUGGET, count=20, near=one, radius=1, wait=120)
t.join()
check('two at one drawer at once: none lost, none doubled', has(N, NUGGET) == 20 and has(M, NUGGET) == 27, r, has(N, NUGGET), has(M, NUGGET))
floor(M, 3, 3)

# ---- two and four: each kind its own
for at, block, kinds in ((two, FULL2, (SAND, GOLD)), (four, FULL4, (SAND, GOLD, COBBLE, NUGGET))):
    put_down(at, block, 1)
    fresh(N, *(f'{k} {5 + 3 * i}' for i, k in enumerate(kinds)))
    for k in kinds: r = q('stow', name=N, what=k, near=at, radius=1, **{'in': block}, wait=90)
    s, _ = seen(at)
    told = {d['kind'].split('@')[0]: d['count'] for d in s['drawers'] if d['kind']} if s else None
    check(f'{len(kinds)} kinds, each in a drawer of its own', told == {k: 5 + 3 * i for i, k in enumerate(kinds)}, told, r)
    for i, k in enumerate(kinds):
        r = q('fetch', name=N, what=k, count=2, near=at, radius=1, wait=90)
        check(f'two of {k} out of {block}', r.get('ok') and has(N, k) == 2, r)

# ---- the bag full, the hand full, the window
fresh(N, *[f'{COBBLE} 64'] * 36)
r = q('fetch', name=N, what=GOLD, count=1, near=four, radius=1, wait=90)
lying = [e for e in q('entities', name=N, range=6).get('entities', []) if e.get('type') == 'Item']
check('with a full bag nothing is taken, and nothing thrown down', not r.get('ok') and not lying, r, lying)
con(f'setblock {X + 24} {Y} {Z} {FULL1} 0')
floor(N, 24, 2)
r = q('store', name=N, near=[X + 24, Y, Z], radius=1, look='all', wait=60)
check('a full bag cannot look into drawers, and loses nothing at them', has(N, COBBLE) == 36 * 64, r)

# ---- half drawers, from behind, a full one, and one handled without the store's orders
half = [X + 27, Y, Z]
HALF = 'StorageDrawers:halfDrawers2'
con(*(f'setblock {X + dx} {Y + dy} {Z + dz} minecraft:{"stone" if dy < 0 else "air"}' for dy in (-1, 0, 1, 2) for dx in range(28, 32) for dz in range(-3, 6)))
put_down(half, HALF, 0)
fresh(N, *[f'{SAND} 64'] * 10, *[f'{COBBLE} 64'] * 10)
floor(N, 27, -2)
r = q('stow', name=N, what=SAND, near=half, radius=1, **{'in': HALF}, wait=90)
s, _ = seen(half)
check('begun from behind, ten stacks by a double click', r.get('ok') and s['drawers'][0]['count'] + (s['drawers'][1].get('count') or 0) == 640, r, s)
kept = s['drawers'][0]['room'] + (s['drawers'][1].get('room') or 0) if s['drawers'][0]['kind'] else 0
con(f'clear {N}', *[f'give {N} {SAND} 64'] * 10, wait=1)
q('stow', name=N, what=SAND, near=half, radius=1, wait=90)
s, _ = seen(half)
one_ = next(d for d in s['drawers'] if d['kind'])
check('filled up to what it holds, the rest kept', one_['room'] == 0 and has(N, SAND) == 1280 - one_['count'], s, has(N, SAND))
fresh(N, f'{SAND} 5')
r = q('stow', name=N, near=half, radius=1, wait=90)
check('a full one takes no more, and says so', not r.get('ok') and has(N, SAND) == 5, r)
fresh(N)
r = q('fetch', name=N, what=SAND, near=half, radius=1, wait=120)
check('all of it out', r.get('ok') and has(N, SAND) == one_['count'], r)
check('an emptied one has forgotten its kind', seen(half)[0]['drawers'][0]['kind'] is None, seen(half)[0])
fresh(N, f'{GOLD} 9', f'{SAND} 9')
floor(N, 6, 2)
b = seen(two)[0]
r = [q('use', name=N, at=two, side=3, **{'with': k}, wait=30) for k in (GOLD, SAND)]
s, _ = seen(two)
check('handled past the store: what it holds is not known any more', b.get('seen', True) and has(N, GOLD) + has(N, SAND) < 18 and not s.get('seen', True), r, b, s, has(N, GOLD), has(N, SAND))
fresh(N, f'{GOLD} 5')
q('store', name=N, near=two, radius=1, look='new', wait=60)
check('known again after a look', seen(two)[0].get('seen', True) and seen(two)[0].get('drawers'), seen(two)[0])

# ---- the window lays nothing away
fresh(N)
floor(N, 27, 2)
r = q('use', name=N, at=half, sneak=True, **{'with': 'hand'}, wait=30)
w = q('state', name=N).get('window')
con(f'give {N} {GOLD} 7')
mine = next((i for i in range(60) if (q('click', name=N, slot=i).get('cursor') or {}).get('count') == 7), None) if w else None
r = q('click', name=N, slot=0)
check('a stack from the mouse is not laid into the window', w and mine is not None and not r.get('ok') and 'lost' in str(r), str(w)[:200], mine, r)
q('close', name=N)
lying = [e for e in q('entities', name=N, range=6).get('entities', []) if e.get('type') == 'Item']
print('    (gold after that:', has(N, GOLD), 'carried,', len(lying), 'lying)')

print('drawers at', one, two, four, half)
print('all well' if not bad else f'{len(bad)} BAD: {bad}')
sys.exit(1 if bad else 0)
