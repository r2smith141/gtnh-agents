#!/usr/bin/env python3
"""The skills: whole errands done by one order (find, gather, break through to, build up to, place).

Needs the test server (~/fun/gtnh-testserver29) up with this mod and the factory harness, as spike.py does; the
props are built by the harness and items handed over by /give: scaffolding. What is checked is done by the agent.

  ./skills.py            all checks
  ./skills.py gather     the named ones (setup always runs)
"""
import sys, time

import spike
from spike import agent, blk, build, check, count, give, harness, home, rcon, state, wait, NAME, X0, Z0

spike.CHECKS.clear()


def clear():
    harness('/clear', {'dim': 0, 'from': [X0, 4, Z0], 'to': [X0 + 16, 14, Z0 + 16]})
    rcon(f'clear {NAME}')
    rcon('kill @e[type=Item]')
    home()


def at(x, y, z):
    return agent('block', at=[x, y, z])['id']


@check('find')
def t_find():
    clear()
    build([blk(210, 4, -1172, 'minecraft:wool', 3), blk(204, 4, -1176, 'minecraft:wool'), blk(214, 6, -1166, 'minecraft:wool', 3)])
    f = agent('find', what='minecraft:wool', radius=12)
    assert f['count'] == 3 and f['nearest'][0]['at'] == [210, 4, -1172] and f['nearest'][0]['meta'] == 3, f
    one = agent('find', what='minecraft:wool@3', radius=12)
    label = agent('find', what='~light blue wool', radius=12)
    ore = agent('find', what='ore:blockWool*|ore:wool*', radius=12)
    bad = agent('find', what='minecraft:woool')
    assert one['count'] == 2 and label['count'] == 2 and not bad['ok'] and 'nothing is called' in bad['error'], (one, label, bad)
    return f"3 wool found, the nearest first; 2 by kind (@3), 2 by what they are called; {ore['count']} by the ore dictionary; a wrong name refused"


@check('gather')
def t_gather():
    clear()
    spots = [(203, 4, -1178), (213, 4, -1177), (214, 4, -1166), (202, 4, -1167), (208, 4, -1168)]
    build([blk(x, y, z, 'minecraft:dirt') for x, y, z in spots])
    t0 = time.time()
    g = agent('gather', what='minecraft:dirt', count=4, radius=12, y=[4, 20])
    s = state()
    assert g['ok'] and g['broken'] == 4 and count(s, 'minecraft:dirt') == 4, (g, s['inventory'])
    more = agent('gather', what='minecraft:dirt', count=3, radius=12, y=[4, 20])
    assert not more['ok'] and more['broken'] == 1 and 'no more' in more['error'] and count(state(), 'minecraft:dirt') == 5, more
    return f"4 of 5 dirt blocks about the square gathered in {time.time() - t0:.0f} s; then 3 asked for: the 1 left got, and said so"


@check('tool')
def t_tool():
    clear()
    build([blk(210, 4, -1170, 'minecraft:wool'), blk(206, 4, -1170, 'minecraft:wool'), blk(206, 4, -1175, 'minecraft:stone')])
    give('minecraft:shears')
    give('minecraft:stick', 3)
    # The shears out of the hotbar, a stick in hand.
    s = state()
    sh = [i['slot'] for i in s['inventory'] if i['id'] == 'minecraft:shears'][0]
    agent('click', slot=36 + sh)
    agent('click', slot=20)
    agent('select', slot=[i['slot'] for i in state()['inventory'] if i['id'] == 'minecraft:stick'][0])
    g = agent('gather', what='minecraft:wool', count=2, radius=12)
    s = state()
    shears = [i for i in s['inventory'] if i['id'] == 'minecraft:shears']
    assert g['ok'] and count(s, 'minecraft:wool') == 2 and shears[0]['slot'] < 9 and shears[0]['meta'] == 2, (g, s['inventory'])
    stone = agent('gather', what='minecraft:stone', count=1, radius=12, y=[4, 8])
    assert not stone['ok'] and stone['broken'] == 0 and 'pickaxe' in stone['error'], stone
    return f"shears taken from the inventory into the hand for wool (worn by 2); stone refused with no pickaxe: {stone['error'][:90]}"


@check('buried')
def t_buried():
    clear()
    # A mound of dirt, five by five and four high, with wool at the heart of it.
    build([blk(x, y, z, 'minecraft:dirt') for x in range(210, 215) for y in range(4, 8) for z in range(-1178, -1173)] + [blk(212, 5, -1176, 'minecraft:wool')])
    t0 = time.time()
    b = agent('break', at=[212, 5, -1176])
    s = state()
    assert b['ok'] and count(s, 'minecraft:wool') == 1, (b, s['inventory'])
    return f"wool in the heart of a mound of dirt: dug through to and brought out in {time.time() - t0:.0f} s, with {count(s, 'minecraft:dirt')} dirt"


@check('high')
def t_high():
    clear()
    # Wool out of reach overhead, on a glass post: up to it on a pillar of its own dirt.
    build([blk(204, y, -1170, 'minecraft:glass') for y in range(4, 11)] + [blk(204, 11, -1170, 'minecraft:wool')])
    none = agent('break', at=[204, 11, -1170], ticks=600)
    give('minecraft:dirt', 12)
    t0 = time.time()
    b = agent('break', at=[204, 11, -1170])
    s = state()
    assert not none['ok'] and b['ok'] and count(s, 'minecraft:wool') == 1, (none, b, s['inventory'])
    return f"wool seven up a glass post: no way with nothing to build with ({none['error'][:60]}); with dirt, a pillar built and the wool got in {time.time() - t0:.0f} s"


@check('pillars')
def t_pillars():
    clear()
    # Two trunks eight high, ten apart: both felled to the top, and the dirt climbed with is taken back each time.
    build([blk(x, y, -1170, 'minecraft:log') for x in (204, 214) for y in range(4, 12)])
    give('minecraft:dirt', 8)
    t0 = time.time()
    g = agent('gather', what='minecraft:log', count=16, radius=24)
    s = state()
    left = agent('find', what='minecraft:dirt', radius=16, y=[4, 14])
    assert g['ok'] and count(s, 'minecraft:log') == 16 and count(s, 'minecraft:dirt') == 8 and not left.get('nearest'), (g, s['inventory'], left)
    return f"two trunks eight high felled, ten apart: no dirt left standing, all 8 in hand again, in {time.time() - t0:.0f} s"


@check('place')
def t_place():
    clear()
    give('minecraft:dirt', 4)
    a = agent('place', at=[210, 4, -1170], what='minecraft:dirt')
    b = agent('place', at=[210, 5, -1170], what='minecraft:dirt')
    c = agent('place', at=[210, 8, -1170], what='minecraft:dirt')
    d = agent('place', at=[210, 4, -1170], what='minecraft:dirt')
    assert a['ok'] and b['ok'] and at(210, 4, -1170) == at(210, 5, -1170) == 'minecraft:dirt', (a, b)
    assert not c['ok'] and not d['ok'] and 'already' in d['error'], (c, d)
    return f"dirt put down on the floor and on itself from across the square; in mid air refused ({c['error'][:50]}), and where a block is"


@check('recipes')
def t_recipes():
    r = agent('recipes', what='minecraft:crafting_table')
    st = agent('recipes', what='minecraft:stone', limit=2)
    one = r['crafting'][0]
    assert r['ok'] and one['makes']['id'] == 'minecraft:crafting_table' and any(c and 'flint' in c for c in one['takes']), r
    assert st['furnace'] and 'cobblestone' in st['furnace'][0]['of'].lower(), st
    return f"the crafting table as this pack makes it: {[c for c in one['takes'] if c]}; stone, of a furnace: {st['furnace'][0]['of']}"


@check('craft')
def t_craft():
    clear()
    give('minecraft:log', 5)
    give('minecraft:flint', 2)
    t0 = time.time()
    c = agent('craft', what='minecraft:wooden_pickaxe')
    s = state()
    assert c['ok'] and count(s, 'minecraft:wooden_pickaxe') == 1 and count(s, 'minecraft:crafting_table') == 1 and count(s, 'minecraft:log') == 0, (c, s['inventory'])
    assert s['window']['own'] and not agent('find', what='minecraft:crafting_table', radius=12)['count'], s['window']
    many = agent('craft', what='minecraft:stick', count=6)
    none = agent('craft', what='minecraft:furnace')
    odd = agent('craft', what='minecraft:stone')
    assert not many['ok'] and not none['ok'] and 'missing' in none['error'] and 'obble' in none['error'] and not odd['ok'] and 'no crafting recipe' in odd['error'], (many, none, odd)
    return f"a wooden pickaxe of 5 logs and 2 flint by one order in {time.time() - t0:.0f} s ({c['steps']}), the table put down and taken up; a furnace refused: {none['error'][:110]}"


@check('tend')
def t_tend():
    clear()
    build([blk(210, 4, -1170, 'minecraft:chest')])
    give('minecraft:dirt', 40)
    give('minecraft:stick', 5)
    a = agent('tend', at=[210, 4, -1170], put=['minecraft:dirt', {'what': 'minecraft:stick', 'count': 2}])
    s = state()
    assert a['ok'] and count(s, 'minecraft:dirt') == 0 and count(s, 'minecraft:stick') == 3 and sum(i['count'] for i in a['holds']) == 42, (a, s['inventory'])
    b = agent('tend', at=[210, 4, -1170], take=[{'what': 'minecraft:dirt', 'count': 7}])
    s = state()
    assert b['ok'] and count(s, 'minecraft:dirt') == 7 and s['window']['own'], (b, s['inventory'])
    c = agent('tend', at=[210, 4, -1170], take='all')
    s = state()
    assert c['ok'] and count(s, 'minecraft:dirt') == 40 and count(s, 'minecraft:stick') == 5 and not c['holds'], (c, s['inventory'])
    return "a chest across the square: 40 dirt and 2 of 5 sticks put in by one order, 7 dirt taken by the next, all by a third"


@check('smelt')
def t_smelt():
    clear()
    build([blk(210, 4, -1170, 'minecraft:furnace'), blk(205, 4, -1176, 'minecraft:furnace')])
    give('minecraft:cobblestone', 8)
    none = agent('smelt', what='minecraft:cobblestone', stay=True)
    give('minecraft:coal', 2)
    t0 = time.time()
    m = agent('smelt', what='minecraft:cobblestone', stay=True)
    s = state()
    assert not none['ok'] and 'fuel' in none['error'], none
    assert m['ok'] and count(s, 'minecraft:stone') == 8 and count(s, 'minecraft:cobblestone') == 0, (m, s['inventory'])
    return f"8 cobblestone shared between 2 furnaces with the coal for it and brought out as stone in {time.time() - t0:.0f} s; with no fuel refused"


@check('store')
def t_store():
    clear()
    build([blk(210, 4, -1170, 'minecraft:chest'), blk(206, 4, -1170, 'minecraft:chest'), blk(204, 4, -1176, 'minecraft:chest')])
    give('minecraft:cobblestone', 64)
    give('minecraft:cobblestone', 20)
    give('minecraft:stick', 5)
    give('minecraft:wooden_pickaxe')
    a = agent('stow')
    s = state()
    assert a['ok'] and a['put'] == {'minecraft:cobblestone@0': 84, 'minecraft:stick@0': 5} and count(s, 'minecraft:wooden_pickaxe') == 1, (a, s['inventory'])
    told = agent('store')
    assert told['chests'] == 3 and told['holds'] == {'minecraft:cobblestone@0': 84, 'minecraft:stick@0': 5}, told
    f = agent('fetch', take=[{'what': 'minecraft:cobblestone', 'count': 66}, {'what': 'minecraft:stick', 'count': 2}])
    s = state()
    assert f['ok'] and count(s, 'minecraft:cobblestone') == 66 and count(s, 'minecraft:stick') == 2, (f, s['inventory'])
    none = agent('fetch', what='minecraft:coal', count=2)
    assert not none['ok'] and 'coal' in none['error'], none
    build([blk(212, 4, -1174, 'minecraft:chest')])
    before = agent('store')
    looked = agent('store', look='new')
    assert before['notOpenedYet'] == 1 and looked['ok'] and looked['opened'] == 1 and looked['notOpenedYet'] == 0 and looked['chests'] == 4, (before, looked)
    return f"84 cobblestone and 5 sticks stowed (the pickaxe kept), remembered by 'store'; 66 and 2 fetched back; coal there is none of: {none['error'][:60]}; a chest new to them looked into on the asking"


@check('parts')
def t_parts():
    clear()
    build([blk(210, 4, -1170, 'TConstruct:ToolStationBlock', 1), blk(206, 4, -1170, 'TConstruct:ToolStationBlock', 0)])
    give('TConstruct:woodPattern', 1, 2)
    give('TConstruct:woodPattern', 1, 9)
    give('minecraft:flint', 1)
    give('minecraft:planks', 1)
    give('minecraft:stick', 1)
    h = agent('tend', at=[210, 4, -1170], put=[{'what': 'TConstruct:woodPattern@2', 'slot': 0}, {'what': 'minecraft:flint', 'slot': 2}], then=[4, 5, 0])
    b = agent('tend', at=[210, 4, -1170], put=[{'what': 'TConstruct:woodPattern@9', 'slot': 0}, {'what': 'minecraft:planks', 'slot': 2}], then=[4, 5, 0])
    t = agent('tend', at=[206, 4, -1170], put=[{'what': 'TConstruct:pickaxeHead', 'slot': 1}, {'what': 'minecraft:stick', 'count': 1, 'slot': 2},
                                               {'what': 'TConstruct:binding', 'slot': 3}], then=[0])
    pick = [i for i in state()['inventory'] if i['id'] == 'TConstruct:pickaxe']
    assert h['ok'] and b['ok'] and t['ok'] and pick and pick[0]['tool']['HarvestLevel'] == 0 and pick[0]['tool']['TotalDurability'] > 0, (h, b, t, pick)
    return f"a flint pickaxe head and a binding cut at the Part Builder, the pickaxe put together at the Tool Station: three orders; it tells its state: {pick[0]['tool']}"


@check('bucket')
def t_bucket():
    clear()
    build([blk(x, 3, -1166, 'minecraft:water') for x in (212, 213, 214)])
    give('minecraft:bucket', 2)
    r = agent('use', on='minecraft:water@0', times=2, radius=16, **{'with': 'minecraft:bucket'})
    s = state()
    build([blk(x, 3, -1166, 'minecraft:grass') for x in (212, 213, 214)])
    assert r['ok'] and r['times'] == 2 and count(s, 'minecraft:water_bucket') == 2, (r, s['inventory'])
    return f"2 buckets filled at the nearest still water, one order: {r['at']}"


@check('fullhands')
def t_fullhands():
    clear()
    build([blk(210, 4, -1170, 'minecraft:chest')])
    give('minecraft:dirt', 30)
    give('minecraft:stick', 4)
    put = agent('tend', at=[210, 4, -1170], put=[{'what': 'minecraft:dirt', 'count': 20}, 'minecraft:stick'])
    for _ in range(35):
        rcon(f'give {NAME} minecraft:wooden_pickaxe 1 0')
    wait(10)
    s = state()
    assert put['ok'] and len(s['inventory']) == 36 and count(s, 'minecraft:dirt') == 10, (put, len(s['inventory']))
    f = agent('fetch', what='minecraft:dirt', count=5)
    none = agent('fetch', what='minecraft:stick', count=1)
    s = state()
    assert f['ok'] and count(s, 'minecraft:dirt') == 15 and len(s['inventory']) == 36, (f, s['inventory'])
    assert not none['ok'] and 'no room' in none['error'] and count(s, 'minecraft:stick') == 0, none
    return f"every place taken, 10 dirt among it: 5 more fetched onto that stack; a stick there is no place for: {none['error'][:60]}"


@check('solver')
def t_solver():
    clear()
    G = 'gregtech:gt.metaitem.01'
    build([blk(210, 4, -1170, 'minecraft:crafting_table')])
    give('minecraft:water_bucket', 1)
    give('minecraft:water_bucket', 1)
    give('minecraft:bucket', 1)
    for meta, n in ((2823, 4), (2299, 2), (2939, 2), (2805, 2)):
        give(G, n, meta)
    c = agent('craft', what='dreamcraft:dreamcraft_Concrete_bucket', count=2)
    s = state()
    assert c['ok'] and c['made'] == 2 and count(s, 'minecraft:bucket') == 1 and count(s, 'minecraft:water_bucket') == 0, (c, s['inventory'])
    rcon(f'clear {NAME}')
    give(G, 8, 1805)
    more = agent('craft', what=G + '@1805', count=12)
    s = state()
    assert not more['ok'] and 'missing' in more['error'] and count(s, G) == 8 and all(i['meta'] == 1805 for i in s['inventory'] if i['id'] == G), (more, s['inventory'])
    return f"2 buckets of concrete of 2 water buckets and 1 empty (the water's bucket serves the next); more small piles are not made of the small piles carried: {more['error'][:90]}"


@check('others')
def t_others():
    clear()
    G = 'gregtech:gt.metaitem.01'
    build([blk(210, 4, -1170, 'minecraft:furnace'), blk(205, 4, -1176, 'minecraft:furnace')])
    give('minecraft:cobblestone', 2)
    give('minecraft:coal', 2)
    a = agent('smelt', what='minecraft:cobblestone')
    give(G, 2, 2300)
    wait(450)
    b = agent('smelt', what=G + '@2300', stay=True)
    s = state()
    assert a['ok'] and b['ok'] and sum(i['count'] for i in s['inventory'] if i['meta'] == 11300) == 2 and count(s, 'minecraft:stone') == 0, (a, b, s['inventory'])
    c = agent('smelt')
    s = state()
    assert c['ok'] and count(s, 'minecraft:stone') == 2, (c, s['inventory'])
    return "2 cobblestone left in a furnace by one order; the next smelts its bronze dust in the other and leaves the stone lying; an order naming nothing brings out all there is"


@check('sources')
def t_sources():
    clear()
    # A trench in the ground: a source at its far end, what flows from it nearer the agent; and a source under a roof.
    build([blk(x, 3, -1166, 'minecraft:air') for x in (211, 212, 213)] + [blk(214, 3, -1166, 'minecraft:flowing_water'), blk(208, 3, -1168, 'minecraft:water'), blk(208, 4, -1168, 'minecraft:glass')])
    wait(100)
    flows = agent('block', at=[212, 3, -1166])
    give('minecraft:bucket', 2)
    r = agent('use', on='minecraft:water|minecraft:flowing_water', times=2, radius=10, **{'with': 'minecraft:bucket'})
    s = state()
    build([blk(x, 3, -1166, 'minecraft:grass') for x in (211, 212, 213, 214)] + [blk(208, 3, -1168, 'minecraft:grass'), blk(208, 4, -1168, 'minecraft:air')])
    assert 'water' in flows['id'] and flows['meta'] != 0, flows
    assert r.get('times') == 1 and r['at'] == [[214, 3, -1166]] and count(s, 'minecraft:water_bucket') == 1 and count(s, 'minecraft:bucket') == 1, (r, s['inventory'])
    return f"water flowing down a trench, and a source under glass: the one bucket filled is filled at the open source at the trench's end ({r.get('error') or r.get('note') or 'one of two'})"


@check('scaffold')
def t_scaffold():
    clear()
    # A post three high: a block to go on top of it, out of sight from the ground.
    build([blk(204, y, -1170, 'minecraft:glass') for y in range(4, 7)])
    give('minecraft:wool', 1)
    none = agent('place', what='minecraft:wool', at=[204, 7, -1170])
    give('minecraft:dirt', 8)
    t0 = time.time()
    r = agent('place', what='minecraft:wool', at=[204, 7, -1170])
    s = state()
    assert not none['ok'] and 'scaffold' in none['error'], none
    assert r['ok'] and at(204, 7, -1170) == 'minecraft:wool' and count(s, 'minecraft:dirt') == 8 and s['pos'][1] < 4.5, (r, s['pos'], s['inventory'])
    return f"wool put on a post three high: no face of it in sight from the ground ({none['error'][-70:]}); with dirt a scaffold built, the wool put, the scaffold taken down again in {time.time() - t0:.0f} s"


@check('give')
def t_give():
    clear()
    other = 'Bob'
    if other not in [a['name'] for a in agent('agents')['agents']]:
        agent('spawn', name=other)
    rcon(f'gamemode 0 {other}')
    rcon(f'clear {other}')
    rcon(f'tp {other} {X0 + 14.5} 4 {Z0 + 14.5}')
    give('minecraft:stick', 12)
    give('minecraft:dirt', 5)
    wait(10)
    r = agent('give', to=other, take=[{'what': 'minecraft:stick', 'count': 7}, {'what': 'minecraft:dirt'}])
    wait(70)
    s = state()
    theirs = [a for a in agent('agents')['agents'] if a['name'] == other][0]
    agent('despawn', name=other)
    assert r['ok'] and count(s, 'minecraft:stick') == 5 and count(s, 'minecraft:dirt') == 0, (r, s['inventory'])
    assert count(theirs, 'minecraft:stick') == 7 and count(theirs, 'minecraft:dirt') == 5, theirs['inventory']
    return f"7 of 12 sticks and all the dirt handed to another across the square: gone to, thrown at its feet, taken up by it ({r['gave']})"


@check('explore')
def t_explore():
    clear()
    # Wool far off, beyond what a look round sees from here: one way along, 300 blocks on.
    build([blk(X0 + 8, 4, Z0 + 308, 'minecraft:wool', 5)])
    near = agent('find', what='minecraft:wool@5', radius=96)
    t0 = time.time()
    r = agent('explore', what='minecraft:wool@5', far=512, heading='south', ticks=6000)
    s = state()
    build([blk(X0 + 8, 4, Z0 + 308, 'minecraft:air')])
    home()
    assert near['count'] == 0, near
    assert r['ok'] and r['nearest'][0]['at'] == [X0 + 8, 4, Z0 + 308] and s['pos'][2] > Z0 + 200, (r, s['pos'])
    return f"wool 300 blocks to the south, not to be found from the square: walked towards and found from the {r['lookedFrom']}th place looked from, in {time.time() - t0:.0f} s"


@check('field')
def t_field():
    clear()
    # (This pack tills only where water is near: dry, a hoe does nothing to earth.)
    build([blk(x, 3, z, 'minecraft:dirt') for x in (210, 211, 212) for z in (-1168, -1167)])
    give('minecraft:stone_hoe', 1)
    dry = agent('use', on='minecraft:dirt|minecraft:grass', area=[210, 3, -1168, 212, 3, -1167], **{'with': 'minecraft:stone_hoe'})
    build([blk(211, 3, -1166, 'minecraft:water')])
    wait(20)
    r = agent('use', on='minecraft:dirt|minecraft:grass', area=[210, 3, -1168, 212, 3, -1167], **{'with': 'minecraft:stone_hoe'})
    tilled = sum(1 for x in (210, 211, 212) for z in (-1168, -1167) if at(x, 3, z) == 'minecraft:farmland')
    give('minecraft:wheat_seeds', 6)
    sow = agent('use', on='minecraft:farmland', area=[210, 3, -1168, 212, 3, -1167], **{'with': 'minecraft:wheat_seeds'})
    sown = sum(1 for x in (210, 211, 212) for z in (-1168, -1167) if at(x, 4, z) == 'minecraft:wheat')
    build([blk(x, 4, z, 'minecraft:air') for x in (210, 211, 212) for z in (-1168, -1167)] + [blk(x, 3, z, 'minecraft:stone') for x in (210, 211, 212) for z in (-1168, -1167, -1166)])
    assert not dry['ok'] and dry['times'] == 0 and 'nothing came of it' in str(dry['failed']), dry
    assert r['ok'] and r['times'] == 6 and tilled == 6, (r, tilled)
    assert sow['ok'] and sow['times'] == 6 and sown == 6 and count(state(), 'minecraft:wheat_seeds') == 0, (sow, sown)
    return "a field of 6 by water: tilled with a hoe by one order over its box, sown by a second; dry, the hoe did nothing, and the order said so"


@check('eat')
def t_eat():
    clear()
    for _ in range(8):
        if state()['food'] <= 10:
            break
        rcon(f'effect {NAME} 17 2 40')
        wait(50)
    rcon(f'effect {NAME} clear')
    low = state()['food']
    none = agent('eat')
    give('minecraft:bread', 12)
    build([blk(x, 4, -1176, 'minecraft:dirt') for x in (203, 205, 207)])
    g = agent('gather', what='minecraft:dirt', count=3, radius=12, y=[4, 20])
    mid = state()['food']
    e = agent('eat')
    s = state()
    rcon(f'effect {NAME} 23 2 20')
    assert low <= 10 and not none['ok'] and 'nothing to eat' in none['error'], (low, none)
    assert g['ok'] and mid > low and e['ok'] and s['food'] >= mid and count(s, 'minecraft:bread') < 12, (low, mid, g, e, s['food'])
    return f"hungry ({low} of 20) and nothing carried: said so; with bread, a bite taken of itself in the middle of gathering ({mid}), and the rest eaten on the order ({s['food']})"


@check('aloft')
def t_aloft():
    clear()
    # On one block in the air, six over the ground: no way down that does not hurt.
    build([blk(208, 9, -1172, 'minecraft:wool')])
    rcon(f'tp {NAME} 208.5 10 -1171.5')
    wait(10)
    walk = agent('goto', to=[204.5, 4, -1176.5], walk=True, ticks=200)
    t0 = time.time()
    r = agent('goto', to=[204.5, 4, -1176.5])
    s = state()
    rcon(f'effect {NAME} 6 1 4')
    build([blk(208, 9, -1172, 'minecraft:air')])
    assert not walk['ok'], walk
    assert r['ok'] and s['pos'][1] < 4.5 and 14 <= s['health'] < 20, (r, s['pos'], s['health'])
    return f"on a block six up in the air: on foot no way; as a journey, the drop taken for want of another way down ({20 - s['health']:.0f} of 20 health it cost), and on to the place in {time.time() - t0:.0f} s"


def region(box):
    r = agent('region', box=box)
    # (A gate shut again may hang the other way round: the same gate, shut.)
    kinds = [k.replace('fence_gate@2', 'fence_gate@0').replace('fence_gate@3', 'fence_gate@1') for k in r['kinds']]
    return [kinds[i] for i in r['cells']]


def differ(a, b):
    return sum(1 for x, y in zip(a, b) if x != y)


HOUSE = [209, 3, -1179, 213, 8, -1174]


def house(door=True):
    """A hut of planks, five by five, roofed, a door in its south wall, a chest and a crafting table inside."""
    b = []
    for x in range(209, 214):
        for z in range(-1178, -1173):
            if x in (209, 213) or z in (-1178, -1174):
                b += [blk(x, y, z, 'minecraft:planks') for y in (4, 5, 6)]
            b.append(blk(x, 7, z, 'minecraft:planks'))
    b = [c for c in b if not (c['at'][0] == 211 and c['at'][2] == -1174 and c['at'][1] in (4, 5))]
    if door:
        b += [blk(211, 4, -1174, 'minecraft:wooden_door', 1), blk(211, 5, -1174, 'minecraft:wooden_door', 8)]
    else:
        b += [blk(211, 4, -1174, 'minecraft:planks'), blk(211, 5, -1174, 'minecraft:planks')]
    build(b + [blk(210, 4, -1177, 'minecraft:chest'), blk(212, 4, -1177, 'minecraft:crafting_table')])


@check('built')
def t_built():
    clear()
    house()
    build([blk(202, 4, -1166, 'minecraft:planks'), blk(203, 4, -1166, 'minecraft:planks')])
    before = region(HOUSE)
    b = agent('base')
    site = b['built'][0]
    assert len(b['built']) == 1 and len(site['chests']) == 1 and site['doors'] == [[211, 4, -1174]], b
    assert any('rafting' in k for k in site.get('stations', {})), site
    f = agent('find', what='minecraft:planks', radius=14, limit=200)
    theirs = [h for h in f['nearest'] if h.get('built')]
    assert len(theirs) == f['count'] - 2 and len(theirs) > 60, (f['count'], len(theirs))
    g = agent('gather', what='minecraft:planks', count=4, radius=14)
    assert not g['ok'] and g['broken'] == 2 and g['leftBuilt'] == len(theirs) and 'built' in g['error'], g
    br = agent('break', at=[209, 5, -1176])
    dg = agent('goto', block=[211, 5, -1174])
    dg = agent('dig', at=[213, 5, -1174]) if dg['ok'] else dg
    assert not br['ok'] and 'built' in br['error'] and not dg['ok'] and 'built' in dg['error'], (br, dg)
    # In by the door, which is shut again behind.
    inn = agent('goto', to=[211.5, 4, -1175.5])
    wait(10)
    assert inn['ok'] and region(HOUSE) == before, (inn, differ(region(HOUSE), before))
    # Left standing just inside the door, it steps out of the doorway of itself, and the door is shut.
    agent('goto', to=[211.5, 4, -1174.5], range=0.3)
    time.sleep(5)
    stood = state()['pos']
    assert abs(stood[2] + 1174.5) > 0.9 or abs(stood[0] - 211.5) > 0.9, stood
    assert region(HOUSE) == before, differ(region(HOUSE), before)
    # Walled in (the door made a wall): no way out is broken, with or without blocks to build of.
    build([blk(211, 4, -1174, 'minecraft:planks'), blk(211, 5, -1174, 'minecraft:planks')])
    sealed = region(HOUSE)
    give('minecraft:dirt', 8)
    out = agent('goto', to=[208.5, 4, -1172.5], ticks=600)
    assert not out['ok'] and "somebody's building" in out['error'] and region(HOUSE) == sealed, (out, differ(region(HOUSE), sealed))
    # At the player's word, the two blocks named are broken, and no more.
    y1 = agent('break', at=[211, 5, -1174], built=True)
    y2 = agent('break', at=[211, 4, -1174], built=True)
    out2 = agent('goto', to=[208.5, 4, -1172.5])
    assert y1['ok'] and y2['ok'] and out2['ok'] and differ(region(HOUSE), sealed) == 2, (y1, y2, out2, differ(region(HOUSE), sealed))
    return (f"a hut with a door, a chest and a table is known for somebody's ({len(theirs)} planks marked built, 2 loose ones not): gather takes the 2 and leaves the "
            f"hut, break and dig refuse; in by the door and the door shut again; walled in, no way is broken out ({out['error'][-80:]}); with built: true the two blocks named are broken")


@check('yard')
def t_yard():
    clear()
    ring = [(x, z) for x in range(200, 209) for z in range(-1173, -1164) if x in (200, 208) or z in (-1173, -1165)]
    build([blk(x, 4, z, 'minecraft:fence') for x, z in ring if (x, z) != (204, -1173)]
          + [blk(204, 4, -1173, 'minecraft:fence_gate', 0), blk(204, 4, -1169, 'minecraft:dirt'), blk(213, 4, -1168, 'minecraft:dirt')])
    home((212.5, 4, -1176.5))
    PEN = [200, 3, -1173, 208, 6, -1165]
    before = region(PEN)
    g = agent('gather', what='minecraft:dirt', count=2, radius=14, y=[4, 8])
    assert not g['ok'] and g['broken'] == 1 and g['leftBuilt'] == 1 and region(PEN) == before, (g, differ(region(PEN), before))
    inn = agent('goto', to=[204.5, 4, -1170.5])
    wait(10)
    assert inn['ok'] and region(PEN) == before, (inn, differ(region(PEN), before))
    g2 = agent('gather', what='minecraft:dirt', count=1, radius=6, y=[4, 8], built=True)
    out = agent('goto', to=[204.5, 4, -1175.5])
    wait(10)
    assert g2['ok'] and out['ok'] and differ(region(PEN), before) == 1, (g2, out, differ(region(PEN), before))
    return "a pen of fence with a gate: the dirt in the middle of it (four blocks from any fence) is left by gather, the one outside taken; in by the gate and out again, the gate shut behind each time; with built: true the dirt inside is taken"


@check('follow')
def t_follow():
    clear()
    other = 'Bob'
    if other not in [a['name'] for a in agent('agents')['agents']]:
        agent('spawn', name=other)
    rcon(f'gamemode 0 {other}')
    rcon(f'tp {other} {X0 + 2.5} 4 {Z0 + 2.5}')
    r = agent('follow', player=other, range=2, ticks=600, wait=3)
    near = state()['pos']
    walk = agent('goto', name=other, to=[X0 + 14.5, 4, Z0 + 14.5])
    time.sleep(4)
    me, they = state()['pos'], [a for a in agent('agents')['agents'] if a['name'] == other][0]['pos']
    far = ((me[0] - they[0]) ** 2 + (me[2] - they[2]) ** 2) ** 0.5
    agent('stop')
    agent('despawn', name=other)
    assert r.get('running') == 'follow' and abs(near[0] - (X0 + 2.5)) < 4 and walk['ok'] and far < 4.5, (r, near, walk, me, they)
    return f"another followed: come to where they stood, and after them when they crossed the square ({far:.1f} blocks off at the end)"


@check('camp')
def t_camp():
    clear()
    give('minecraft:chest', 2)
    give('minecraft:furnace', 1)
    a = [agent('place', what='minecraft:chest', at=[204, 4, -1168]), agent('place', what='minecraft:chest', at=[205, 4, -1168]), agent('place', what='minecraft:furnace', at=[204, 4, -1166])]
    build([blk(206, 4, -1167, 'minecraft:dirt')])
    b = agent('base', radius=10)
    g = agent('gather', what='minecraft:dirt', count=1, radius=8, y=[4, 8])
    assert all(x['ok'] for x in a) and b['built'] == [] and g['ok'] and 'leftBuilt' not in g, (a, b, g)
    return "two chests and a furnace put down by the agent itself are no player's building: nothing is told as built there, and the dirt beside them is gathered"


@check('bystander')
def t_bystander():
    clear()
    other = 'Bob'
    if other not in [a['name'] for a in agent('agents')['agents']]:
        agent('spawn', name=other)
    rcon(f'gamemode 0 {other}')
    # A flower, and another standing right by the line from here to it: a swing at a plant past somebody lands on them.
    build([blk(204, 4, -1169, 'minecraft:red_flower')])
    rcon(f'tp {other} 206.5 4 -1170.5')
    wait(10)
    was = [a for a in agent('agents')['agents'] if a['name'] == other][0]['health']
    near = agent('dig', at=[204, 4, -1169]) if agent('goto', to=[207.5, 4, -1171.5], range=0.2)['ok'] else {'ok': True}
    g = agent('gather', what='minecraft:red_flower', count=1, radius=12)
    now = [a for a in agent('agents')['agents'] if a['name'] == other][0]['health']
    agent('despawn', name=other)
    assert not near['ok'] and 'stands in the way' in near['error'], near
    assert g['ok'] and count(state(), 'minecraft:red_flower') == 1 and now == was, (g, was, now)
    return f"a flower past where another stands: not swung at from there ({near['error'][-60:]}); gathered from where nobody is near the line, and nobody hit"


@check('pointing')
def t_pointing():
    clear()
    build([blk(206, 4, -1170, 'minecraft:chest')])
    seq = agent('inbox', wait=0)['seq']
    agent('tell', to=NAME, text='put it in this chest', at=[208.5, 4, -1172.5], looking=[206, 4, -1170], **{'from': 'tester'})
    got = agent('inbox', after=seq, wait=2)['asks']
    assert got and got[-1]['looking'] == {'at': [206, 4, -1170], 'id': 'minecraft:chest'}, got
    return "an ask carries what the asker was looking at as they said it (\"this chest\")"


@check('facing')
def t_facing():
    clear()
    give('gregtech:gt.blockmachines', 2, 100)
    a = agent('place', at=[208, 4, -1175], what='gregtech:gt.blockmachines@100', **{'from': [208, 4, -1173]})
    b = agent('place', at=[212, 4, -1175], what='gregtech:gt.blockmachines@100', **{'from': [214, 4, -1175]})
    ma, mb = agent('block', at=[208, 4, -1175], machine=True), agent('block', at=[212, 4, -1175], machine=True)
    assert a['ok'] and b['ok'] and ma['keeps']['mFacing'] == 3 and mb['keeps']['mFacing'] == 5, (a, b, ma, mb)
    assert ma['gregtech']['kind'] and ma['tanks'], ma
    harness('/clear', {'dim': 0, 'from': [X0, 4, Z0], 'to': [X0 + 16, 14, Z0 + 16]})
    return f"two boilers put down from cells named: one faces south, one east; a look at one tells its heat ({ma['keeps']['mTemperature']}) and tanks ({len(ma['tanks'])})"


@check('pit')
def t_pit():
    clear()
    # A shaft six deep in a block of dirt, open to the sky: its bottom is not the open, and the way out is dug.
    build([blk(x, y, z, 'minecraft:dirt') for x in range(210, 215) for y in range(4, 10) for z in range(-1178, -1173) if (x, z) != (212, -1176)])
    home((212.5, 4, -1175.5))
    t0 = time.time()
    g = agent('goto', to=[203, -1167], range=2)
    s = state()
    assert g['ok'] and abs(s['pos'][0] - 203.5) < 4 and abs(s['pos'][2] + 1166.5) < 4 and any('way out' in d for d in g.get('did', [])), g
    return f"out of the bottom of a shaft six deep and on to a place: {g['did']} in {time.time() - t0:.0f} s"


@check('wornout')
def t_wornout():
    clear()
    build([blk(206, 4, -1175, 'minecraft:stone'), blk(210, 4, -1170, 'minecraft:chest')])
    rcon('give ' + NAME + ' TConstruct:pickaxe 1 0 {InfiTool:{Broken:1b,Head:3,Handle:0,Accessory:0,TotalDurability:113,Damage:113,HarvestLevel:0,MiningSpeed:400}}')
    wait(8)
    t0 = time.time()
    g = agent('gather', what='minecraft:stone', count=1, radius=12, y=[4, 8])
    assert not g['ok'] and g['broken'] == 0 and 'pickaxe' in g['error'] and time.time() - t0 < 10 and at(206, 4, -1175) == 'minecraft:stone', g
    # And a visit that puts nothing of what it came to put is a failure, not a success with a note.
    t = agent('tend', at=[210, 4, -1170], put=[{'what': 'minecraft:coal', 'count': 1}])
    assert not t['ok'] and 'nothing of' in t['error'], t
    return f"a broken Tinkers pickaxe is no tool: stone not gone to ({g['error'][:80]}); a tend that put nothing fails: {t['error']}"


@check('turns')
def t_turns():
    clear()
    build([blk(210, 4, -1170, 'minecraft:chest')])
    other = 'Bea'
    if other not in [a['name'] for a in agent('agents')['agents']]:
        assert agent('spawn', name=other)['ok']
    rcon(f'tp {other} 211.5 4 -1172.5')
    agent('hold', name=other, ticks=5)
    give('minecraft:stick', 2)
    k = agent('tend', name=other, at=[210, 4, -1170], keep=True)
    a = agent('tend', at=[210, 4, -1170], put=[{'what': 'minecraft:stick'}], wait=3)
    doing = state().get('doing')
    shut = agent('tend', name=other, at=[210, 4, -1170])
    n = agent('wait', wait=30)
    s = state()
    agent('despawn', name=other)
    assert k['ok'] and not a.get('ok') or 'note' in a, (k, a)
    assert 'waiting for ' + other in str(doing) and shut['ok'] and count(s, 'minecraft:stick') == 0, (doing, shut, n, s['inventory'])
    return f"one at a time at a chest: '{doing}', and the sticks went in once the other was done"


@check('queue')
def t_queue():
    clear()
    build([blk(210, 4, -1170, 'minecraft:chest')] + [blk(x, 4, -1176, 'minecraft:dirt') for x in (203, 205, 207)])
    q = agent('queue', orders=[{'order': 'gather', 'what': 'minecraft:dirt', 'count': 3, 'radius': 12, 'y': [4, 20]},
                               {'order': 'stow', 'what': 'minecraft:dirt'},
                               {'order': 'fetch', 'what': 'minecraft:dirt', 'count': 2}])
    s = state()
    assert q['ok'] and q['ran'] == 3 and count(s, 'minecraft:dirt') == 2, (q, s['inventory'])
    bad = agent('queue', orders=[{'order': 'fetch', 'what': 'minecraft:coal', 'count': 1}, {'order': 'stow'}])
    assert not bad['ok'] and bad['ran'] == 1, bad
    n = agent('next', after=0)
    assert n['ok'] and any(e['name'] == NAME and e['order'] == 'queue' for e in n['ended']) and NAME in str(n['idle']), n
    return f"three orders in a row by one (3 dirt gathered, stowed, 2 fetched back); a row stops at the order that fails; 'next' tells of {len(n['ended'])} ended tasks"


@check('ledge')
def t_ledge():
    clear()
    # A walk of stone eleven up, a block of wool in the middle of it, and the agent standing on the wool: the wool
    # is broken from beside, not from on top of it (in the Nether an ore in a cavern's roof has a lake of lava under it).
    build([blk(x, 14, -1172, 'minecraft:stone') for x in (204, 205, 206, 208, 209)] + [blk(207, 14, -1172, 'minecraft:wool')])
    home((207.5, 15, -1171.5))
    was = state()['health']
    b = agent('break', at=[207, 14, -1172])
    s = state()
    assert b['ok'] and at(207, 14, -1172) == 'minecraft:air' and s['pos'][1] == 15 and s['health'] >= was, (b, s['pos'], s['health'], was)
    # The same of a thin block that holds the body up in its own cell (a slab; in the Nether, a cloud over the lava).
    build([blk(207, 14, -1172, 'minecraft:stone_slab')])
    home((207.5, 14.5, -1171.5))
    give('minecraft:wooden_pickaxe')
    t = agent('break', at=[207, 14, -1172])
    s = state()
    assert t['ok'] and at(207, 14, -1172) == 'minecraft:air' and s['pos'][1] == 15 and s['health'] >= was, (t, s['pos'], s['health'], was)
    # And one that can only be stood on is left: a post of one block over the drop.
    build([blk(212, 14, -1168, 'minecraft:wool')])
    home((212.5, 15, -1167.5))
    g = agent('gather', what='minecraft:wool', count=1, radius=3, ticks=200)
    s = state()
    assert not g['ok'] and at(212, 14, -1168) == 'minecraft:wool' and s['pos'][1] == 15, (g, s['pos'])
    rcon(f'tp {NAME} 208.5 4 -1172.5')
    return f"a block broken from beside by the one who stood on it eleven up, and a slab likewise (the agent did not fall); one that can only be stood on is left: {g['error'][:110]}"


LIQUIDS = 'minecraft:water|minecraft:flowing_water|minecraft:lava|minecraft:flowing_lava'


def peaceful(fn):
    """Lava is carried in peace: on any harder setting this pack burns whoever carries a bucket of it (the run is on Peaceful)."""
    def wrap():
        rcon('difficulty 0')
        try:
            return fn()
        finally:
            rcon('difficulty 1')
    wrap.__name__ = fn.__name__
    return wrap


@check('cast')
@peaceful
def t_cast():
    clear()
    give('minecraft:lava_bucket')
    give('minecraft:water_bucket')
    t0 = time.time()
    c = agent('cast', at=[206, 4, -1172])
    took = time.time() - t0
    s = state()
    wet = agent('find', what=LIQUIDS, radius=8, y=[4, 8])
    assert c['ok'] and at(206, 4, -1172) == 'minecraft:obsidian' and s['health'] == 20, (c, s['health'])
    assert count(s, 'minecraft:water_bucket') == 1 and count(s, 'minecraft:bucket') == 1 and count(s, 'minecraft:lava_bucket') == 0 and wet['count'] == 0, (s['inventory'], wet)
    # Clay buckets (the pack's early ones): the lava's is used up, the water's comes back full.
    rcon(f'clear {NAME}')
    give('IguanaTweaksTConstruct:clayBucketLava')
    give('IguanaTweaksTConstruct:clayBucketWater')
    k = agent('cast', at=[208, 4, -1172])
    s = state()
    assert k['ok'] and at(208, 4, -1172) == 'minecraft:obsidian' and count(s, 'IguanaTweaksTConstruct:clayBucketWater') == 1 and len(s['inventory']) == 1, (k, s['inventory'])
    # A full bucket by 'use': emptied against the face clicked, as a client's right click does; and taken up again.
    rcon(f'clear {NAME}')
    give('minecraft:lava_bucket')
    u = agent('use', at=[210, 3, -1170], side=1, **{'with': 'minecraft:lava_bucket'})
    poured = at(210, 4, -1170)
    b = agent('use', at=[210, 4, -1170], **{'with': 'minecraft:bucket'})
    s = state()
    assert u['ok'] and 'lava' in poured and b['ok'] and count(s, 'minecraft:lava_bucket') == 1 and at(210, 4, -1170) == 'minecraft:air', (u, poured, b, s['inventory'])
    # A cell up off the ground, cast from a cell beside it that has to be built up to: a block of what is carried under the feet.
    give('minecraft:water_bucket')
    give('minecraft:dirt', 2)
    build([blk(214, 4, -1166, 'minecraft:stone')])
    up = agent('cast', at=[214, 5, -1166], **{'from': [215, 5, -1166]})
    s = state()
    assert up['ok'] and at(214, 5, -1166) == 'minecraft:obsidian' and at(215, 4, -1166) == 'minecraft:dirt' and s['pos'][1] == 5 and count(s, 'minecraft:water_bucket') == 1, (up, s['pos'], s['inventory'])
    rcon(f'clear {NAME}')
    give('minecraft:lava_bucket')
    # With no water carried nothing is poured.
    none = agent('cast', at=[212, 4, -1172])
    assert not none['ok'] and 'water' in none['error'] and at(212, 4, -1172) == 'minecraft:air' and count(state(), 'minecraft:lava_bucket') == 1, none
    return (f"a block of obsidian cast where it was wanted in {took:.0f} s (lava poured, water at the feet, the water up again; nothing left running); with clay "
            f"buckets the lava's is used up and the water's comes back; a full bucket emptied and filled again by 'use'; refused with no water: {none['error'][:60]}")


FRAME = [(1, 0), (2, 0), (0, 1), (0, 2), (0, 3), (3, 1), (3, 2), (3, 3), (1, 4), (2, 4)]


@check('portal')
@peaceful
def t_portal():
    clear()
    for _ in range(10):
        rcon(f'give {NAME} minecraft:lava_bucket 1')
    give('minecraft:water_bucket')
    give('minecraft:dirt', 8)
    x0, y0, z0 = 205, 4, -1172
    t0 = time.time()
    r = agent('portal', at=[x0, y0, z0], axis='x', light=False)
    took = time.time() - t0
    s = state()
    cells = {(i, j): at(x0 + i, y0 + j, z0) for i in range(-1, 5) for j in range(0, 6)}
    whole = all(cells[c] == 'minecraft:obsidian' for c in FRAME)
    rest = {c: b for c, b in cells.items() if c not in FRAME and b != 'minecraft:air'}
    wet = agent('find', what=LIQUIDS, radius=10, y=[4, 12])
    assert r['ok'] and r['cast'] == 10 and not r['lit'] and whole, (r, cells)
    # (Of the earth: two blocks stay under the sides, where the corners would be; the pillars and the blocks under the top are down again.)
    assert rest == {(0, 0): 'minecraft:dirt', (3, 0): 'minecraft:dirt'} and count(s, 'minecraft:dirt') == 6, (rest, s['inventory'])
    assert count(s, 'minecraft:bucket') == 10 and count(s, 'minecraft:water_bucket') == 1 and wet['count'] == 0 and s['health'] == 20 and s['pos'][1] < 4.5, (s['inventory'], wet, s['health'], s['pos'])
    # Given again with flint and steel: nothing more is cast, and it is lit.
    give('minecraft:flint_and_steel')
    again = agent('portal', at=[x0, y0, z0], axis='x')
    inside = [at(x0 + i, y0 + j, z0) for i in (1, 2) for j in (1, 2, 3)]
    assert again['ok'] and again['cast'] == 0 and again['lit'] and inside == ['minecraft:portal'] * 6, (again, inside)
    harness('/clear', {'dim': 0, 'from': [x0 - 1, 4, z0], 'to': [x0 + 4, 9, z0]})
    return f"a portal's frame cast of 10 buckets of lava and one of water in {took:.0f} s, the earth it was built from down again (2 blocks left under the sides); the order given again lights it"


def nether(blocks):
    r = harness('/build', {'name': 'agent skills', 'dim': -1, 'origin': [0, 0, 0], 'blocks': list(blocks), 'machines': []})
    bad = [x for x in r.get('results', []) if not x.get('ok', True)]
    assert not bad, bad


@check('nether')
def t_nether():
    clear()
    # A lit portal in the square, and the one it leads to: a walled room in the Nether an eighth as far out, with a
    # portal in it (the game joins a portal to the nearest on the other side, and the way back likewise).
    px, pz = 205, -1172
    build([blk(px + i, 4 + j, pz, 'minecraft:obsidian') for i in range(4) for j in range(5) if i in (0, 3) or j in (0, 4)])
    rcon(f'setblock {px + 1} 5 {pz} minecraft:fire')
    nx, ny, nz = 24, 41, -147
    room = [(x, y, z) for x in range(nx - 4, nx + 8) for y in range(ny - 1, ny + 7) for z in range(nz - 4, nz + 5)]
    shell = [c for c in room if c[0] in (nx - 4, nx + 7) or c[1] in (ny - 1, ny + 6) or c[2] in (nz - 4, nz + 4)]
    nether([blk(x, y, z, 'minecraft:nether_brick') for x, y, z in shell])
    harness('/clear', {'dim': -1, 'from': [nx - 3, ny, nz - 3], 'to': [nx + 6, ny + 5, nz + 3]})
    nether([blk(nx + i, ny + j, nz, 'minecraft:obsidian') for i in range(4) for j in range(5) if i in (0, 3) or j in (0, 4)])
    # (Lit by a fire set in it, as flint and steel would.)
    harness('/build', {'name': 'agent skills', 'dim': -1, 'origin': [0, 0, 0], 'blocks': [blk(nx + 1, ny + 1, nz, 'minecraft:fire')], 'machines': []})
    assert at(px + 1, 5, pz) == 'minecraft:portal', at(px + 1, 5, pz)
    home((px + 1.5, 4, pz + 3.5))
    try:
        return through_and_back(px, pz, nx, ny, nz)
    finally:
        # (Left in the Nether by a check that failed: back by the portal it came by, for the checks after this one;
        # the portals are taken away only behind it.)
        if state()['dimension'] != 0:
            agent('stop')
            agent('through')
        if state()['dimension'] == 0:
            harness('/clear', {'dim': 0, 'from': [px, 4, pz], 'to': [px + 3, 8, pz]})
            harness('/clear', {'dim': -1, 'from': [nx, ny, nz], 'to': [nx + 3, ny + 4, nz]})


def through_and_back(px, pz, nx, ny, nz):
    # Past a portal the way goes round it, and into one no 'goto' goes.
    past = agent('goto', to=[px + 1.5, 4, pz - 2.5], range=0.4)
    s = state()
    into = agent('goto', to=[px + 1.5, 5, pz + 0.5])
    assert past['ok'] and s['dimension'] == 0 and abs(s['pos'][2] - (pz - 2.5)) < 1 and not into['ok'] and 'through' in into['error'], (past, s['pos'], into)
    t0 = time.time()
    there = agent('through')
    took = time.time() - t0
    s = state()
    near = agent('find', what='minecraft:portal', radius=6)
    assert there['ok'] and there['dimension'] == -1 and s['dimension'] == -1 and s['alive'] and s['health'] == 20, (there, s)
    assert nx - 3 <= s['pos'][0] <= nx + 7 and nz - 3 <= s['pos'][2] <= nz + 4 and near['count'] == 6 and near['nearest'][0]['distance'] > 1.2, (s['pos'], near)
    # In the Nether the orders are the same: a way found (round the portal, not through it), the lie of the land under the roof.
    walk = agent('goto', to=[nx + 1.5, ny, nz - 2.5] if s['pos'][2] > nz + 0.5 else [nx + 1.5, ny, nz + 2.5], range=0.4)
    g = agent('ground', radius=1)
    s2 = state()
    assert walk['ok'] and s2['dimension'] == -1 and g['ok'] and g['low'] == ny - 1 and '!' not in ''.join(g['rows']), (walk, s2['dimension'], g)
    # Sent away and brought back, it is where it was.
    agent('despawn')
    back = agent('spawn')
    rcon(f'gamemode 0 {NAME}')
    assert back['ok'] and back['dimension'] == -1 and abs(back['pos'][0] - s2['pos'][0]) < 0.5, back
    home_ = agent('through')
    s3 = state()
    assert home_['ok'] and s3['dimension'] == 0 and abs(s3['pos'][0] - (px + 2)) < 4 and abs(s3['pos'][2] - pz) < 4 and s3['health'] == 20, (home_, s3)
    return (f"past a portal the way goes round, and 'goto' into one is refused; 'through' walks in, stands {took:.0f} s and steps out in the Nether at "
            f"{[round(v) for v in s['pos']]}; a way found and the ground read there; sent away and back in the Nether; and through again to the overworld at {[round(v) for v in s3['pos']]}")


@check('sweep')
@peaceful
def t_sweep():
    clear()
    # What grows in a cell is no block in the way: a flower where a block is to go is swept off first, and grass in
    # the cell stood in to cast (it hid the block the water is poured on) likewise.
    build([blk(x, 4, -1170, 'minecraft:grass') for x in (209, 210)] + [blk(210, 5, -1170, 'minecraft:red_flower')]
          + [blk(x, 4, -1174, 'minecraft:grass') for x in (206, 207)] + [blk(207, 5, -1174, 'minecraft:tallgrass', 1)])
    was = (at(210, 5, -1170), at(207, 5, -1174))
    give('minecraft:dirt', 2)
    give('minecraft:lava_bucket')
    give('minecraft:water_bucket')
    a = agent('place', at=[210, 5, -1170], what='minecraft:dirt')
    c = agent('cast', at=[206, 5, -1174], **{'from': [207, 5, -1174]})
    s = state()
    assert was == ('minecraft:red_flower', 'minecraft:tallgrass'), was
    assert a['ok'] and at(210, 5, -1170) == 'minecraft:dirt', a
    assert c['ok'] and at(206, 5, -1174) == 'minecraft:obsidian' and count(s, 'minecraft:water_bucket') == 1 and s['health'] == 20, (c, s['inventory'])
    return "a block put where a flower grew, and obsidian cast from a cell of tall grass: both swept off first"


@check('double')
def t_double():
    clear()
    # The two halves of a double chest are one chest: what it holds is counted once.
    build([blk(210, 4, -1166, 'minecraft:chest'), blk(211, 4, -1166, 'minecraft:chest')])
    give('minecraft:stick', 10)
    a = agent('stow', what=['minecraft:stick'])
    told = agent('store')
    f = agent('fetch', what='minecraft:stick', count=10)
    assert a['ok'] and told['holds'].get('minecraft:stick@0') == 10 and told['chests'] == 1, (a, told)
    assert f['ok'] and count(state(), 'minecraft:stick') == 10, f
    return f"10 sticks in a double chest are 10 in 'store' (one chest of {told['chests']}), and all 10 come back"


@check('sorts')
def t_sorts():
    clear()
    # No one recipe makes them all: each way makes what it can of what is carried (planks of two sorts of log).
    give('minecraft:log', 1, 0)
    give('minecraft:log', 1, 1)
    one = agent('recipes', what='minecraft:planks@0')
    c = agent('craft', what='minecraft:planks', count=4)
    s = state()
    assert c['ok'] and c['made'] == 4 and count(s, 'minecraft:planks') == 4 and count(s, 'minecraft:log') == 0, (c, s['inventory'], one)
    return f"4 planks of an oak log and a spruce log in one order: {c['steps']}"


@check('surface')
def t_surface():
    clear()
    # Left under water with nothing to do, an agent comes up for air of itself before it has taken any harm.
    x, z = 212, -1172
    shell = [blk(x + dx, y, z + dz, 'minecraft:glass') for y in range(4, 10) for dx in (-1, 0, 1) for dz in (-1, 0, 1) if dx or dz]
    build(shell + [blk(x, y, z, 'minecraft:water') for y in range(4, 10)])
    rcon(f'tp {NAME} {x + 0.5} 4 {z + 0.5}')
    wait(40)
    under = state()
    low, top, s = 300, 0.0, under
    for _ in range(80):
        wait(10)
        s = state()
        low = min(low, s['air'])
        if low < 80 and s['air'] == 300: top = max(top, s['pos'][1])
        if top > 7.5: break
    assert under['pos'][1] < 6 and under['air'] < 300, under['pos']
    assert s['alive'] and s['health'] == 20 and top > 7.5 and low < 80, (s['pos'], s['air'], s['health'], low, top)
    return f"six blocks under water with no order: up to air at y {top:.1f} when its breath was down to {low} of 300, unhurt"


if __name__ == '__main__':
    spike.main()
