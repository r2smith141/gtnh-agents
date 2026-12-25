#!/usr/bin/env python3
"""GregTech's pollution on the route to MV: where the machines stand, and whether anybody there gets sick.

  ./smog.py                  the places of places.json, with 16, 24 and 32 agents
  ./smog.py --after 180      and three hours on, with every blast furnace, boiler and the EBF at work
  ./smog.py --places         where each milestone builds, in blocks, with its lot's north-west corner where one is known,
                             and where agents have to stay
  ./smog.py --middle 100 -200   and where it would with this block in the middle chunk, round which the MV base goes

Every chunk has a count of its own. Over 550,000 whoever is in it gets slow, weak and tired at mining, over 750,000
poisoned and blind as well. The rates are those of the pack's Pollution.cfg, and the rule by which it fades and spreads
is that of GregTech's Pollution.java. The route is played by route.py, so a furnace pollutes only while it has work;
boilers are taken to burn from the day they stand. None of it was measured in the game.
"""
import argparse, json, os, random
from collections import Counter
from route import HERE, Route, load

# What a burning one gives, a second.
RATE = {'bbf_controller': 200, 'ebf_controller': 400, 'coke_oven_controller': 10, 'furnace': 20,
        'small_coal_boiler': 20, 'hp_coal_boiler': 30}
SMOG, POISON = 550_000, 750_000
# Where things stand: chunks east and south of the middle one, by the milestone that builds there. One
# with several takes an equal share in each. What is not named stands with the first base.
with open(os.path.join(HERE, 'places.json')) as f:
    WORLD = json.load(f)
PLACES = {id: [tuple(c) for c in chunks] for id, chunks in WORLD['places'].items()}
BODIES = [tuple(c) for c in WORLD['bodies']]      # where an agent stays, so that all of it stays loaded
LOTS = WORLD['lots']
FIRST = PLACES['stone_kit'][0]


def sources(route, agents, places):
    """What goes into each chunk in a minute of the route, by the second, as a function of the minute; and how many
    minutes the route takes. After its end the furnaces burn a quarter of the time and all else goes on."""
    log = []
    end, _ = route.share(agents, log=log)
    last = int(max(end.values()))
    worked = [Counter() for _ in range(last + 1)]
    for now, used in log:
        worked[min(int(now - 0.25), last)].update(used)
    stand = [(end[id], places.get(id, [FIRST]), k, n) for id in end for k, n in route.milestones[id]['keep'].items() if k in RATE]

    def at(minute):
        here = [s for s in stand if s[0] <= minute]
        count, out = Counter(), Counter()
        for _, _, k, n in here:
            count[k] += n
        for _, chunks, k, n in here:
            if k.endswith('boiler'):
                busy = 1
            elif minute < last:
                busy = min(1, worked[minute][k] / count[k])
            else:
                busy = 0.25 if k == 'furnace' else 1
            for c in chunks:
                out[c] += n * RATE[k] * busy / len(chunks)
        return out
    return at, last


def smog(at, minutes):
    """The highest count of every chunk, and by chunk and limit the minute it first went over it."""
    rng, count, peak, over = random.Random(1), Counter(), Counter(), {}
    for minute in range(minutes):
        for c, n in at(minute).items():
            count[c] += int(n * 60)
        for c in rng.sample(sorted(count), len(count)):     # the game takes each chunk once a minute, in no order
            left = int(0.9945 * count[c])
            if left > 400_000:
                for near in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)):
                    if count[near] * 6 < left * 5:
                        goes = (left - count[near]) // 20
                        count[near] += goes
                        left -= goes
            count[c] = left
        for c, n in count.items():
            peak[c] = max(peak[c], n)
            for limit in (SMOG, POISON):
                if n > limit:
                    over.setdefault((c, limit), minute)
    return peak, over


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    a.add_argument('--agents', type=int, nargs='+', default=[16, 24, 32])
    a.add_argument('--after', type=int, default=0, help='minutes to go on after the route')
    a.add_argument('--places', action='store_true', help='only tell the places')
    a.add_argument('--middle', type=int, nargs=2, metavar=('X', 'Z'), help='only tell the places, for a middle here')
    a = a.parse_args()
    if a.places or a.middle:
        middle = [n // 16 for n in a.middle or WORLD['middle']]
        spots = lambda chunks: ', '.join(f'x {x} to {x + 15}, z {z} to {z + 15}' for x, z in ([(n + d) * 16 for n, d in zip(middle, c)] for c in chunks))
        for id, chunks in PLACES.items():
            lots = '' if a.middle else ', '.join(f'{x} {z} on ground y {y}' for x, z, y in LOTS.get(id, []))
            print(f'{id:24}{spots(chunks)}' + (f'; lot at {lots}' if lots else ''))
        print(f"{'an agent stays in':24}{spots(BODIES)}")
        return
    r = Route(load(os.path.join(HERE, 'mv.json')))
    for n in a.agents:
        at, last = sources(r, n, PLACES)
        peak, over = smog(at, last + a.after)
        print(f'{n} agents, {last + a.after} minutes. The highest, chunk by chunk:')
        for c in sorted({c for p in PLACES.values() for c in p}):
            says = [f'{what} from minute {over[c, limit]}' for limit, what in ((SMOG, 'smog'), (POISON, 'poison')) if (c, limit) in over]
            print(f'  {str(c):9}{peak[c]:9,}  {", ".join(says)}')


if __name__ == '__main__':
    main()
