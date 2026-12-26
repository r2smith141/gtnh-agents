#!/usr/bin/env python3
"""What the route in lv.json comes to: raw materials, machine time, steel, and the longest chain of milestones.

  ./route.py                     the whole route
  ./route.py lv_steam_turbine    what one item takes, from nothing
  ./route.py --until steam_turbine   the route up to one milestone
  ./route.py --route mv          mv.json, with the lv.json that it goes on from
  ./route.py --route hv          hv.json, with both of them
  ./route.py --route mv --agents 16 24 32    how long it takes so many agents, who share the machines

The times of machines are read from the recipes. The times of gathering ("seconds") and
of finding, walking and building ("overhead", minutes) are guesses, and two milestones at the same machine are not
seen to share it, so the chain compares plans and is no promise. With --agents they do share: see `share`.
"""
import argparse, json, math, os
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
# Which standing thing runs the recipes of a machine, as recipes' "at" names it.
STATIONS = {'furnace': 'furnace', 'cauldron': 'cauldron', 'cokeoven': 'coke_oven_controller',
            'compressor': 'steam_compressor', 'macerator': 'steam_macerator', 'extractor': 'steam_extractor',
            'hammer': 'steam_forge_hammer', 'alloysmelter': 'steam_alloy_smelter',
            'primitiveblastfurnace': 'bbf_controller', 'smeltery': 'smeltery_controller',
            'casting table': 'casting_table', 'casting basin': 'casting_basin',
            'assembler': 'lv_assembler', 'metalbender': 'lv_bender', 'wiremill': 'lv_wiremill', 'mixer': 'lv_mixer',
            'press': 'lv_forming_press', 'centrifuge': 'lv_centrifuge', 'electrolyzer': 'lv_electrolyzer',
            'chemicalreactor': 'lv_chemical_reactor', 'distillery': 'lv_distillery', 'polarizer': 'lv_polarizer',
            'fluidextractor': 'lv_fluid_extractor', 'blastfurnace': 'ebf_controller',
            'extruder': 'mv_extruder', 'mv mixer': 'mv_mixer', 'mv electrolyzer': 'mv_electrolyzer',
            'mv distillery': 'mv_distillery', 'mv assembler': 'mv_assembler', 'mv laserengraver': 'mv_laser_engraver',
            'chemicalbath': 'mv_chemical_bath', 'cuttingmachine': 'mv_cutting_machine', 'lathe': 'mv_lathe',
            'laserengraver': 'lv_laser_engraver', 'circuitassembler': 'lv_circuit_assembler',
            'pyrolyseoven': 'pyrolyse_oven', 'fermenter': 'fermenter', 'mv chemicalreactor': 'mv_chemical_reactor',
            # The electric furnace once it has 480 EU: the hatch stands for it, as its controller is the old one.
            'hv blastfurnace': 'mv_energy_hatch'}
# Machines that do the work of another: whose, and how many of it they are worth. (Steam takes twice as long.)
AS_GOOD_AS = {'lv_alloy_smelter': ('steam_alloy_smelter', 2)}
# What makes steam for the steam machines, in L a tick, and what one holds. (The high pressure ones feed the turbines.)
STEAM, STEAM_HELD = {'small_coal_boiler': 6}, 16000
# The hand tools by the item of the route that is one.
TOOLS = {'HardHammer': 'hammer', 'File': 'file', 'Saw': 'saw', 'Wrench': 'wrench', 'Screwdriver': 'screwdriver',
         'WireCutter': 'wire_cutter', 'Knife': 'knife', 'Mortar': 'mortar', 'SoftMallet': 'soft_mallet'}
BUCKET_BACK = {'concrete_bucket', 'brick_block', 'grout', 'firebrick_casing', 'paper', 'seared_bricks'}   # crafts that give their buckets back


def load(path=None):
    """A route file. One that `follows` another is joined to it, and its recipes go before those of the other."""
    path = path or os.path.join(HERE, 'lv.json')
    with open(path) as f:
        data = json.load(f)
    if 'follows' in data:
        first = load(os.path.join(os.path.dirname(path), data['follows']))
        data = {**data, 'kinds': {**first.get('kinds', {}), **data['kinds']}, 'items': {**first['items'], **data['items']},
                'machines': {**first.get('machines', {}), **data.get('machines', {})},
                'recipes': data['recipes'] + first['recipes'], 'gather': first['gather'] + data['gather'],
                'milestones': first['milestones'] + data['milestones']}
    return data


class Route:
    def __init__(self, data):
        self.items = data['items']
        self.kinds = data.get('kinds', {})      # a kind any member of which will do: the member counted here
        self.recipes = data['recipes']
        self.milestones = {m['id']: m for m in data['milestones']}
        self.gather = {g['item']: g for g in data['gather']}
        self.ways = defaultdict(list)       # by item, the best first
        self.others = defaultdict(list)     # the same, for as long as no machine of the best stands
        self.chosen = {}
        for r in self.recipes:
            for o in r['out']:
                (self.others if r.get('alt') else self.ways)[o].append(r)

    def usable(self, item, standing, above=()):
        """Can it be made, from nothing, with no machine but those standing?"""
        ways = [r for r in [*self.ways.get(item, ()), *self.others.get(item, ())] if item not in above]
        return item not in self.ways or any(self.runs_on(r, standing, (*above, item)) for r in ways)

    def runs_on(self, r, standing, above=()):
        station = STATIONS.get(r['at'], 'furnace')
        return (station == 'furnace' or station in standing) and all(self.usable(i, standing, above) for i in r['in'])

    def way(self, item, standing=None):
        """The recipe for an item: the first that the standing machines can do from the ground up, if it is told them."""
        ways = self.ways.get(item, ())
        if standing is None:
            return ways[0] if ways else None
        key = item, frozenset(standing)
        if key not in self.chosen:
            every = [*ways, *self.others.get(item, ())] if ways else ()
            self.chosen[key] = next((r for r in every if self.runs_on(r, standing)), ways[0] if ways else None)
        return self.chosen[key]

    def expand(self, needs, stock=None, standing=None):
        """What making `needs` takes: (raw things, runs by recipe id). `stock` is drawn on first and keeps what is
        left over, so give the same one again for the next lot. `standing`: the machines there are, or None for any."""
        stock = Counter() if stock is None else stock
        raw, runs = Counter(), Counter()

        def want(item, n, path):
            item = self.kinds.get(item, item)
            have = min(stock[item], n)
            stock[item] -= have
            n -= have
            if n <= 0:
                return
            if item in path:
                raise ValueError('goes round in a circle: ' + ' > '.join(path + (item,)))
            r = self.way(item, standing)
            if not r:
                raw[item] += n
                return
            times = math.ceil(n / r['out'][item])
            runs[r['id']] += times
            for i, k in r['in'].items():
                if 'bucket' in i and r['id'] in BUCKET_BACK:
                    # The same few buckets go round: one filling a run, no new bucket.
                    if i == 'water_bucket':
                        raw['fluid:water'] += 1000 * times
                    elif i == 'concrete_bucket':
                        want(i, k * times, path + (item,))
                    continue
                want(i, k * times, path + (item,))
            for o, k in [*r['out'].items(), *r.get('also', {}).items()]:
                stock[o] += k * times
            stock[item] -= n

        for i, n in needs.items():
            want(i, n, ())
        return raw, runs

    def order(self, until=None):
        """The milestones, each after what it waits for."""
        done, going = [], set()

        def visit(m):
            if m in done:
                return
            if m in going:
                raise ValueError(f'milestone {m} waits for itself')
            going.add(m)
            for a in self.milestones[m]['after']:
                visit(a)
            done.append(m)

        for m in [until] if until else self.milestones:
            visit(m)
        return done

    def plan(self, until=None):
        """Walk the milestones: by id, what each takes beyond the stock the ones before it laid by, and its time."""
        stock, standing, out, made = Counter(), Counter(), {}, {r['id']: r for r in self.recipes}
        for id in self.order(until):
            m = self.milestones[id]
            before = self.before(id)
            raw, runs = self.expand(m['needs'], stock, {k for b in before for k in self.milestones[b]['keep']})
            if m.get('stock'):
                stock.update(m['needs'])
            ticks, steam = defaultdict(float), defaultdict(float)
            for r, n in runs.items():
                if made[r]['ticks']:
                    ticks[made[r]['at']] += made[r]['ticks'] * n
                    steam[made[r]['at']] += made[r].get('steam', 0) * n
            machines = Counter()
            for b in before:
                machines.update(self.workers(b))
            hands = sum(self.gather[i]['seconds'] * n for i, n in raw.items() if i in self.gather) / 60 / m['agents']
            waits = {at: t / 1200 / max(1, machines[STATIONS.get(at, at)]) for at, t in ticks.items()}
            slow = max(waits, key=waits.get) if waits else None
            out[id] = {'raw': raw, 'runs': runs, 'ticks': dict(ticks), 'steam': dict(steam), 'eu': sum(made[r].get('eu', 0) * n for r, n in runs.items()),
                       'gather_minutes': hands,
                       'wait_minutes': waits.get(slow, 0), 'wait_at': slow, 'minutes': m.get('overhead', 0) + max(hands, waits.get(slow, 0))}
        return out

    def workers(self, id):
        """The machines a milestone leaves standing, each by the one whose work it does."""
        out = Counter()
        for k, n in self.milestones[id]['keep'].items():
            k, worth = AS_GOOD_AS.get(k, (k, 1))
            out[k] += n * worth
        return out

    def share(self, agents, until=None, step=0.5, log=None):
        """The route played by so many agents who share the machines: ({milestone: minute it ends}, {machine: minutes
        that work waited for it}). Each half minute the hands go to the milestones with the longest way behind them
        first, and so do the machines. Steam machines go no faster than the small boilers feed them, which fill up while
        nothing drinks. Finding, walking and building take their `overhead` before anything else. A `log`, a list, gets what each
        machine worked in every step, in minutes, all of a kind together."""
        plan = self.plan(until)
        behind = {}
        for id in reversed(list(plan)):
            behind[id] = plan[id]['minutes'] + max((behind[k] for k in behind if id in self.milestones[k]['after']), default=0)
        left = {id: {'walk': self.milestones[id].get('overhead', 0), 'hands': p['gather_minutes'] * self.milestones[id]['agents'],
                     'ticks': {at: t / 1200 for at, t in p['ticks'].items()}} for id, p in plan.items()}
        machines, end, waited, now, held = Counter(), {}, Counter(), 0, 0
        first = sorted(plan, key=behind.get, reverse=True)
        while left:
            free, idle = agents, Counter({k: n * step for k, n in machines.items()})
            going = [id for id in first if id in left and all(a in end for a in self.milestones[id]['after'])]
            now += step
            boilers = [(n, STEAM[k]) for k, n in machines.items() if k in STEAM]
            held = min(sum(n for n, _ in boilers) * STEAM_HELD, held + sum(n * made for n, made in boilers) * step * 1200)
            for id in going:
                p, most = left[id], min(free, self.milestones[id]['agents'])
                if p['walk'] > 0 or p['hands'] > 0:
                    if not most:
                        continue
                    if p['walk'] > 0:
                        p['walk'] -= step
                        free -= most
                        continue
                    used = min(most, math.ceil(p['hands'] / step))
                    free -= used
                    p['hands'] -= used * step
                for at, t in p['ticks'].items():
                    k = STATIONS[at]
                    if k == 'furnace':
                        idle.setdefault(k, 16 * step)
                    did = min(t, idle[k])
                    drinks = plan[id]['steam'][at] / plan[id]['ticks'][at] * 1200     # L for each minute of the machine
                    if drinks and t > 1e-9 and did * drinks > held + 1e-6:
                        did = held / drinks
                        waited['steam'] += step
                    held -= did * drinks
                    idle[k] -= did
                    p['ticks'][at] = t - did
                    if t - did > 1e-9 and p['hands'] <= 0:
                        waited[k] += step
            if log is not None:
                log.append((now, {k: n * step - idle[k] for k, n in machines.items() if n * step > idle[k]}))
            for id in going:
                p = left[id]
                if p['walk'] <= 0 and p['hands'] <= 1e-9 and all(t <= 1e-9 for t in p['ticks'].values()):
                    end[id] = now
                    machines.update(self.workers(id))
                    del left[id]
            if now > 1e5:
                raise ValueError('never done: ' + ', '.join(left))
        return end, waited

    def before(self, id):
        seen, todo = set(), list(self.milestones[id]['after'])
        while todo:
            m = todo.pop()
            if m not in seen:
                seen.add(m)
                todo += self.milestones[m]['after']
        return seen

    def chain(self, until=None):
        """The longest chain: [(milestone, minutes, minutes since the start when it ends)]."""
        plan, end, via = self.plan(until), {}, {}
        for id in plan:
            last = max(self.milestones[id]['after'], key=lambda a: end[a], default=None)
            via[id] = last
            end[id] = plan[id]['minutes'] + (end[last] if last else 0)
        id, path = max(end, key=end.get), []
        while id:
            path.append((id, plan[id]['minutes'], end[id]))
            id = via[id]
        return path[::-1]

    def totals(self, until=None):
        raw, runs = Counter(), Counter()
        for p in self.plan(until).values():
            raw.update(p['raw'])
            runs.update(p['runs'])
        return raw, runs

    def steel(self, until=None):
        return self.totals(until)[1]['steel_ingot']


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    a.add_argument('item', nargs='?')
    a.add_argument('--until', help='a milestone id')
    a.add_argument('--route', default='lv', help='lv, mv or hv')
    a.add_argument('--agents', type=int, nargs='+', help='play it with so many agents')
    a = a.parse_args()
    r = Route(load(os.path.join(HERE, a.route + '.json')))
    if a.agents:
        ends = {n: r.share(n, a.until) for n in a.agents}
        print('Minutes since the start when each milestone ends, by the number of agents')
        for id in sorted(ends[a.agents[0]][0], key=ends[a.agents[0]][0].get):
            print(f'  {id:24}' + ''.join(f'{ends[n][0][id]:7.0f}' for n in a.agents))
        print('Minutes that work waited for a machine')
        for k in sorted({k for _, w in ends.values() for k in w}, key=lambda k: -ends[a.agents[0]][1][k]):
            print(f'  {k:24}' + ''.join(f'{ends[n][1][k]:7.0f}' for n in a.agents))
        return
    raw, runs = r.expand({a.item: 1}) if a.item else r.totals(a.until)
    print('Raw materials')
    for i, n in raw.most_common():
        print(f'  {n:7.0f}  {r.items.get(i, {}).get("name", i)}')
    print(f'Steel ingots: {runs["steel_ingot"]}')
    eu = {x['id']: x.get('eu', 0) for x in r.recipes}
    if any(eu[i] for i in runs):
        print(f'Electricity: {sum(eu[i] * n for i, n in runs.items()):,.0f} EU')
    if a.item:
        return
    print('Milestones (minutes: the longer of gathering, a guess, and the slowest machine, with a guess for finding and building)')
    for id, p in r.plan(a.until).items():
        print(f'  {id:18} {p["minutes"]:6.0f}   gather {p["gather_minutes"]:.0f}, wait {p["wait_minutes"]:.0f} {p["wait_at"] or ""}')
    print('Longest chain')
    for id, m, end in r.chain(a.until):
        print(f'  {id:18} {m:6.0f}   ends at {end:.0f}')


if __name__ == '__main__':
    main()
