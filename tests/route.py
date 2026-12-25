#!/usr/bin/env python3
"""The routes in brain/route: that lv.json, mv.json and hv.json hold together, and that README.md, MV.md and HV.md say
what they come to. Needs no server.

  ./route.py             all checks
  ./route.py --modules DIR   also that its milestones build what the building modules in DIR (modules/lab) hold
"""
import collections, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROUTE = os.path.join(HERE, '..', 'brain', 'route')
sys.path.insert(0, ROUTE)
import route

bad = []


def check(ok, what):
    if not ok:
        bad.append(what)


def check_route(file, page, until=None):
    """One route file and its page. The first column of the page's table counts to `until`, or to where the file that
    this one follows ends."""
    own = json.load(open(os.path.join(ROUTE, file)))
    data = route.load(os.path.join(ROUTE, file))
    r = route.Route(data)
    items = data['items']

    def known(k):
        return k in items or ':' in k

    # Each file is whole in itself, as the scheduler reads them one by one, and says the same of an item as the other.
    used = {k for x in own['recipes'] for k in [*x['in'], *x['out'], *x.get('also', {}), *x.get('tools', [])]}
    used |= {k for m in own['milestones'] for k in [*m['needs'], *m['keep']]} | {g['item'] for g in own['gather']}
    check(all(k in own['items'] or ':' in k for k in used), f'{file}: items of its own missing')
    if 'follows' in own:
        first = route.load(os.path.join(ROUTE, own['follows']))['items']
        check(all(first.get(k, v) == v for k, v in own['items'].items()), f'{file}: an item differs from {own["follows"]}')

    ids = collections.Counter(x['id'] for x in data['recipes'])
    check(max(ids.values()) == 1, f'recipe ids twice: {[i for i, n in ids.items() if n > 1]}')
    seen = collections.Counter(v['id'] for v in items.values())
    check(max(seen.values()) == 1, f'item ids twice: {[i for i, n in seen.items() if n > 1]}')
    for k, v in items.items():
        check(re.fullmatch(r'[\w.-]+:[\w.-]+@\d+', v['id']), f'{k}: odd id {v["id"]}')
    # One preferred way to each thing; a second stands for as long as the machine of the first does not, or where the scheduler is to choose by what is at hand.
    best = collections.Counter(o for x in own['recipes'] if not x.get('alt') for o in x['out'] if x['id'] not in ('steel_plate_hand', 'clay_block_iron_bucket', 'clay_dust_block') and not x['id'].endswith(('_clay_bucket', '_at_hand')))
    check(not best or max(best.values()) == 1, f'two preferred ways: {[o for o, n in best.items() if n > 1]}')
    for x in data['recipes']:
        for k in [*x['in'], *x['out'], *x.get('also', {}), *x.get('tools', [])]:
            check(known(k), f'{x["id"]}: no item {k}')
        check(all(n > 0 for n in [*x['in'].values(), *x['out'].values(), *x.get('also', {}).values()]), f'{x["id"]}: amounts')
        check({'at', 'ticks', 'source', 'checked'} <= set(x), f'{x["id"]}: fields missing')
        check(x['at'] in route.STATIONS or x['at'] == 'hand', f'{x["id"]}: at {x["at"]}')
    for g in data['gather']:
        check(known(g['item']) and not re.search(r'-?\d+, *-?\d+', g['hint']), f'gather {g["item"]}')
    # What a milestone leaves standing has to be known to the scheduler as the machine that recipes ask for.
    if 'machines' in own:
        stand = {k for m in data['milestones'] for k in m['keep']}
        for at, x in own['machines'].items():
            check(at in route.STATIONS and route.STATIONS[at] == x['item'], f'{file}: machine {at} is no {x["item"]}')
            check(all(k in own['items'] for k in [x['item'], *x.get('kit', {})]), f'{file}: machine {at}: items missing')
            check(x['item'] in stand, f'{file}: no milestone brings {at}')
        for x in own['recipes']:
            check(x['at'] in own['machines'] or x['at'] == 'hand', f'{file}: {x["id"]}: no machine {x["at"]}')
        opened = {k for m in data['milestones'] for k in [*m.get('gives', {}), *m.get('first', {}).get('gives', {})]}
        for g in own['gather']:
            check(g.get('in') in (None, 'nether') or g['in'] in opened, f'gather {g["item"]}: nothing opens {g.get("in")}')
    kept = collections.Counter()
    for m in data['milestones']:
        for k in list(m['needs']) + list(m['keep']):
            check(k in items or k.startswith('fluid:'), f'{m["id"]}: no item {k}')
        for a in m['after']:
            check(a in r.milestones, f'{m["id"]}: after {a}')
        kept.update(m['keep'])
    order = r.order()
    raw, runs = r.totals()
    for k in raw:
        check(k in r.gather or k == 'fluid:water', f'nothing says how to get {k}')
    # What is made at a machine, or with a tool of iron, waits for one that stands or is carried by then.
    made = {x['id']: x for x in data['recipes']}
    for id, p in r.plan().items():
        before = r.before(id)
        stand = {k for b in before for k in r.milestones[b]['keep']}
        carried = {k for b in before | {id} for k in r.milestones[b]['needs']} | stand
        for x in (made[i] for i in p['runs']):
            need = route.STATIONS.get(x['at'])
            check(need is None or need in stand or need == 'furnace', f'{id}: {x["id"]} wants a {need} before one stands')
            for t in x.get('tools', []):
                t = route.TOOLS.get(t.replace('ore:craftingTool', ''), t)
                check(t in carried, f'{id}: {x["id"]} wants a {t} before there is one')
    for g in data['gather']:
        t = g.get('tool')
        check(not t or t in items or '|' in t or any(v['id'].startswith(t + '@') for v in items.values()), f'gather {g["item"]}: tool {t}')
    # The steel laid by is the steel used: nothing over, nothing short.
    steel = sum(m['needs'].get('steel_ingot', 0) for m in data['milestones'])
    plan = r.plan()
    loose = {id: p['runs']['steel_ingot'] for id, p in plan.items() if p['runs']['steel_ingot'] and 'steel_ingot' not in r.milestones[id]['needs']}
    check(set(loose) == {'flint_and_steel', 'block_mold', 'ball_mold'}, f'steel made outside its milestones: {loose}')

    # Many agents who share the machines get through it too, and more of them take no longer.
    ends = [max(r.share(n)[0].values()) for n in (8, 16, 32)]
    check(ends == sorted(ends, reverse=True), f'{file}: more agents take longer: {ends}')

    # The tables of the page are what the data comes to: "| Clay | 2,008 | 3,940 |".
    text = open(os.path.join(ROUTE, page)).read()
    before = r if until else route.Route(route.load(os.path.join(ROUTE, own['follows'])))
    one, _ = before.totals(until)
    rows = {n: (int(a.replace(',', '')), int(b.replace(',', ''))) for n, a, b in re.findall(r'^\| ([^|]+?) \| ([\d,]+) \| ([\d,]+) \|$', text, re.M)}
    names = {items.get(k, {}).get('name', k): k for k in raw}
    names['Logs'] = names.pop('ore:logWood')
    check(len(rows) > 10, f'no table of materials in {page}')
    for n, (a, b) in rows.items():
        if n == 'Steel Ingot':
            got = (before.steel(until), r.steel())
        else:
            k = names.get(n)
            check(k, f'{page}: what is {n}?')
            got = (one[k], raw[k])
        check((a, b) == got, f'{page}: {n} is {got}, not {(a, b)}')
    for n, k in names.items():
        check(n in rows or k in ('fluid:water', 'blank_pattern'), f'{page} leaves out {n}')
    return r, f'{file} {len(items)} items, {len(data["recipes"])} recipes, {len(order)} milestones, {runs["steel_ingot"]} steel'


r, lv = check_route('lv.json', 'README.md', until='steam_turbine')
data = route.load()
items = data['items']
_, mv = check_route('mv.json', 'MV.md')
_, hv = check_route('hv.json', 'HV.md')

# The smoke makes nobody sick, not to the end of the route nor in the hour after it.
import smog
whole = route.Route(route.load(os.path.join(ROUTE, 'mv.json')))
check(set(smog.PLACES) <= set(whole.milestones), f'smog.py places what is not on the route: {set(smog.PLACES) - set(whole.milestones)}')
spots = [c for chunks in smog.PLACES.values() for c in chunks]
check(all(any(max(abs(c[0] - b[0]), abs(c[1] - b[1])) <= 5 for b in smog.BODIES) for c in spots), f'too far from every body to stay loaded: {spots}')
for id, lots in smog.LOTS.items():
    check([(x // 16 - smog.WORLD['middle'][0] // 16, z // 16 - smog.WORLD['middle'][1] // 16) for x, z, _ in lots] == smog.PLACES[id],
          f'places.json: the lots of {id} are not in its chunks')
pairs = {c for id, chunks in smog.PLACES.items() if id.startswith('blast_furnace') for c in chunks}
check(len(pairs) == 12 and all(max(abs(c[0] - d[0]), abs(c[1] - d[1])) >= 2 for c in pairs for d in spots if c != d),
      f'a pair of blast furnaces near something else: {sorted(pairs)}')
for n in (16, 32):
    at, last = smog.sources(whole, n, smog.PLACES)
    _, over = smog.smog(at, last + 60)
    check(not over,
          f'{n} agents: smog {over}')

if '--modules' in sys.argv:
    where = sys.argv[sys.argv.index('--modules') + 1]
    keys = {v['id']: k for k, v in items.items()}
    for name in ('boiler_steam', 'brickworks', 'ore_line', 'twin_blast_furnace'):
        blocks = json.dumps(json.load(open(os.path.join(where, name + '.json'))))
        want = collections.Counter()
        for m in data['milestones']:
            if m.get('module') == name:
                want.update(m['needs'])
        for k, n in want.items():
            have = blocks.count(f'"{items[k]["id"]}"') or blocks.count(f'"{items[k]["id"].split("@0")[0]}"')
            print(f'  {name:20} {k:22} route {n:3}  module {have:3}' + ('' if n == have else '   DIFFERENT'))

print('\n'.join(bad) or f'ok: {lv}; {mv}; {hv}')
sys.exit(1 if bad else 0)
