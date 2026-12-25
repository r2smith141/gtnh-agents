#!/usr/bin/env python3
"""GregTech's pollution on the route to MV: where the machines stand, and whether anybody there gets sick.

  ./smog.py                  the places below, with 16, 24 and 32 agents
  ./smog.py --after 180      and three hours on, with every blast furnace, boiler and the EBF at work

Every chunk has a count of its own. Over 550,000 whoever is in it gets slow, weak and tired at mining, over 750,000
poisoned and blind as well. The rates are those of the pack's Pollution.cfg, and the rule by which it fades and spreads
is that of GregTech's Pollution.java. The route is played by route.py, so a furnace pollutes only while it has work;
boilers are taken to burn from the day they stand. None of it was measured in the game.
"""
import argparse, os, random
from collections import Counter
from route import HERE, Route, load

# What a burning one gives, a second.
RATE = {'bbf_controller': 200, 'ebf_controller': 400, 'coke_oven_controller': 10, 'furnace': 20,
        'small_coal_boiler': 20, 'hp_coal_boiler': 30}
SMOG, POISON = 550_000, 750_000
# Where things stand, in chunks from the first base, east and south. A place is that of all a milestone builds there;
# where it has several, each takes an equal share. What is not named stands in the first base.
STEAM_WORKS, SECOND_BANK, MV_WEST, MV_EAST = (0, 2), (2, 0), (4, 0), (5, 0)
TWINS = [(3 * (i % 4), -3 - 3 * (i // 4)) for i in range(12)]       # every third chunk, 48 blocks from the next
PLACES = {
    'more_furnaces': [SECOND_BANK], 'coke_ovens_4_12': [SECOND_BANK], 'more_steam_machines': [STEAM_WORKS],
    'power_1': [MV_WEST], 'power_2': [MV_EAST], 'power_3': [MV_WEST], 'electric_blast_furnace': [MV_WEST],
    'blast_furnace_1': TWINS[:1], 'blast_furnace_2': TWINS[:1], 'blast_furnaces_3_4': TWINS[1:2],
    **{f'blast_furnaces_{4 * i + 1}_{4 * i + 4}': TWINS[2 * i:2 * i + 2] for i in range(1, 6)}}


def sources(route, agents, places):
    """What goes into each chunk in a minute of the route, by the second, as a function of the minute; and how many
    minutes the route takes. After its end the furnaces burn a quarter of the time and all else goes on."""
    log = []
    end, _ = route.share(agents, log=log)
    last = int(max(end.values()))
    worked = [Counter() for _ in range(last + 1)]
    for now, used in log:
        worked[min(int(now - 0.25), last)].update(used)
    stand = [(end[id], places.get(id, [(0, 0)]), k, n) for id in end for k, n in route.milestones[id]['keep'].items() if k in RATE]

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
    a = a.parse_args()
    r = Route(load(os.path.join(HERE, 'mv.json')))
    for n in a.agents:
        at, last = sources(r, n, PLACES)
        peak, over = smog(at, last + a.after)
        print(f'{n} agents, {last + a.after} minutes. The highest, chunk by chunk:')
        for c in sorted({c for p in PLACES.values() for c in p} | {(0, 0)}):
            says = [f'{what} from minute {over[c, limit]}' for limit, what in ((SMOG, 'smog'), (POISON, 'poison')) if (c, limit) in over]
            print(f'  {str(c):9}{peak[c]:9,}  {", ".join(says)}')


if __name__ == '__main__':
    main()
