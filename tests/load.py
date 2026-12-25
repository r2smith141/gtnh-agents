#!/usr/bin/env python3
"""How many agents a server bears: agents at real work over the map, more of them step by step, and what a tick costs.

    tests/load.py [--server C:/GTNH/load-server] [--port 25670] [--steps 4,8,16,24,32] [--apart 48] [--within 300]
                  [--roam 0] [--settle 15] [--count 40] [--try "think=0 view=8; think=15 view=4"] [--out load.jsonl]

Each agent has its trade by its number: logs, stone at the surface, stone deep down, dirt, long walks, short ones, and
one in eight looks for new land. At each step the new ones are set down over the map (spreadplayers, by the server's
console: console.in, see run-headless.sh), given tools, left to settle, and then the ticks are counted (the order
"load"). With --try, each of its settings is counted at each step, one after another
(empty ones too: --count 55 --settle 5 --try ";;;;" is five minutes, each told by itself). Never on a world that matters.
"""
import argparse, json, random, threading, time, urllib.error, urllib.request

a = argparse.ArgumentParser()
a.add_argument('--server', default='C:/GTNH/load-server')
a.add_argument('--port', type=int, default=25670)
a.add_argument('--steps', default='4,8,16,24,32')
a.add_argument('--apart', type=int, default=48)
a.add_argument('--within', type=int, default=300)
a.add_argument('--roam', type=float, default=0, help='how often (0 to 1) any of them goes off over new land instead of its trade')
a.add_argument('--settle', type=float, default=15)
a.add_argument('--count', type=float, default=40)
a.add_argument('--try', dest='tries', default='')
a.add_argument('--least', type=float, default=12, help='stop when fewer ticks a second are left')
a.add_argument('--stay', action='store_true', help='leave the agents in the world at the end')
a.add_argument('--out', default='load.jsonl')
a = a.parse_args()
TOOL = ('{InfiTool:{Head:2,RenderHead:2,Handle:0,RenderHandle:0,Accessory:0,RenderAccessory:0,BaseDurability:9000,TotalDurability:9000,'
        'Damage:0,MiningSpeed:900,HarvestLevel:5,Attack:3,Modifiers:0,Broken:0b}}')
stop, lock = threading.Event(), threading.Lock()
done = {'orders': 0, 'failed': 0, 'broken': 0, 'why': {}}


def ask(order, timeout=60, **q):
    req = urllib.request.Request(f'http://127.0.0.1:{a.port}/{order}', json.dumps(q).encode())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines):
    with open(a.server + '/console.in', 'a', newline='\n') as f:
        f.write(''.join(l + '\n' for l in lines))


def order(i, dice, pos):
    """The next thing the agent of this number does."""
    x, z = pos[0], pos[2]
    trade = i % 8
    if dice.random() < a.roam:
        return 'explore', dict(what='minecraft:emerald_block', far=300, heading=dice.choice(['north', 'south', 'east', 'west']), ticks=900)
    if trade in (0, 6):
        return 'gather', dict(what='minecraft:log|minecraft:log2|ore:logWood', count=8, radius=48)
    if trade == 1:
        return 'gather', dict(what='minecraft:stone|ore:stone', count=16, radius=32, exposed=True)
    if trade == 4:
        return 'gather', dict(what='minecraft:stone|ore:stone', count=24, radius=16, y=[5, max(10, int(pos[1]) - 8)])
    if trade == 3:
        return 'gather', dict(what='minecraft:dirt|minecraft:grass', count=16, radius=24)
    if trade == 5:
        return 'explore', dict(what='minecraft:emerald_block', far=512, heading=dice.choice(['north', 'south', 'east', 'west']), ticks=1200)
    far = 100 if trade == 2 else 35
    return 'goto', dict(to=[x + dice.uniform(-far, far), z + dice.uniform(-far, far)], ticks=900)


def work(i, name):
    dice = random.Random(i)
    fails = 0
    while not stop.is_set():
        try:
            s = ask('state', name=name)
            if not s.get('ok', True) or not s.get('alive', True):
                ask('respawn', name=name)
                time.sleep(3)
                continue
            what, q = order(i, dice, s['pos'])
            if fails:  # (Nothing of the kind here, or no way to it: some way off, and again.)
                what, q = 'goto', dict(to=[s['pos'][0] + dice.uniform(-40, 40), s['pos'][2] + dice.uniform(-40, 40)], ticks=600)
            r = ask(what, name=name, wait=300, timeout=400, **q)
            with lock:
                done['orders'] += 1
                done['broken'] += r.get('broken', 0) or 0
                if not r.get('ok'):
                    done['failed'] += 1
                    k = what + ': ' + str(r.get('error'))[:50]
                    done['why'][k] = done['why'].get(k, 0) + 1
            fails = 0 if fails or r.get('ok') else 1
            time.sleep(0.2)
        except (OSError, ValueError, KeyError) as e:
            if stop.is_set():
                return
            with lock:
                done['why'][repr(e)[:60]] = done['why'].get(repr(e)[:60], 0) + 1
            time.sleep(1)


def crew(n0, n):
    names = [f'Load{i:02d}' for i in range(n0, n)]
    for name in names:
        r = ask('spawn', name=name)
        if 'here already' not in str(r.get('error')) and not r.get('ok', True):
            raise SystemExit(f'{name}: {r}')
    if not names:
        return
    for name in names:  # (What an earlier run left them at.)
        ask('stop', name=name)
    for k in range(0, len(names), 8):
        console(f'spreadplayers 0 0 {a.apart} {a.within} false ' + ' '.join(names[k:k + 8]))
    for name in names:
        console(*(f'give {name} TConstruct:{t} 1 0 {TOOL}' for t in ('pickaxe', 'hatchet', 'shovel')), f'give {name} minecraft:cobblestone 64', f'give {name} minecraft:bread 32')
    time.sleep(4)
    for i, name in zip(range(n0, n), names):
        threading.Thread(target=work, args=(i, name), daemon=True).start()


def count(n, setting):
    q = {k: int(v) for k, v in (p.split('=') for p in setting.split())}
    ask('load', **q)
    time.sleep(a.settle)
    with lock:
        done.update(orders=0, failed=0, broken=0, why={})
    ask('load', anew=True)
    time.sleep(a.count)
    r = ask('load')
    with lock:
        r.update(n=n, setting=setting, work=json.loads(json.dumps(done)), apart=a.apart, within=a.within, at=time.strftime('%F %T'))
    with open(a.out, 'a') as f:
        f.write(json.dumps(r) + '\n')
    m = lambda k: r[k]['mean']
    print(f"{n:>3} {setting or '-':<18} tps {r['tps']:5.2f}  tick {m('tick'):6.1f} p95 {r['tick']['p95']:6.1f} max {r['tick']['max']:6.0f} |"
          f" agents {m('agents'):5.1f}: eyes {m('eyes'):5.1f} (lines each {r.get('linesEach', 0):.0f}) search {m('search'):5.1f} other tasks {m('tasks') - m('search'):5.1f} bodies {m('bodies'):5.1f}"
          f" (chunks {m('chunks'):4.1f}) asked {m('asked'):4.1f} | {r['loadedChunks']} chunks |"
          f" heap {r['heapMB']}/{r['heapMaxMB']} gc {r['collectingMs']} ms | orders {done['orders']} failed {done['failed']} broken {done['broken']}", flush=True)
    return r['tps']


n0 = 0
try:
    for n in (int(s) for s in a.steps.split(',')):
        crew(n0, n)
        n0 = n
        # (All of them, or the slow ones would be taken for the count's end.)
        if min([count(n, s.strip()) for s in a.tries.split(';')]) < a.least:
            print('too slow to go on')
            break
finally:
    stop.set()
    print('ended short:', json.dumps(sorted(done['why'].items(), key=lambda p: -p[1])[:8]))
    if not a.stay:
        for i in range(n0):
            try:
                ask('despawn', name=f'Load{i:02d}')
            except OSError:
                break
