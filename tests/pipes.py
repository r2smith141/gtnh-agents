#!/usr/bin/env python3
"""The steam in the pipes of a base, pipe by pipe and tick by tick as GregTech moves it (GT5U MTEFluidPipe.java: each pipe looks
every 5 ticks, hands on ten times its flow at most, never back to where it had it from, and only when nothing new came from another
side since). Whether users far from the boilers get what they drink. By the source alone: it was not measured in the game.

    tests/pipes.py [base ...]     (base_mv_spread unless given; needs no server)
"""
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "modules"))
import modules as lib  # noqa: E402

BY = {k["id"]: k for k in lib.KINDS.values()}
FACE = {s: i for i, s in enumerate(lib.SIDES)}


class Net:
    """The steam pipes of a base, with a boiler or a turbine at the ends. `boilers`: the lots that are lit;
    `without`: those that are not built yet."""

    def __init__(self, base, boilers, seed=1, without=()):
        self.chance, lots = random.Random(seed), base.owners()
        place = {tuple(o["at"]): o for o in base.orders([0, 0, 0]) if "place" in o and lots.get(tuple(o["at"])) not in without}
        kind = {at: BY.get(o["place"], {}) for at, o in place.items()}
        self.pipes = {at: [kind[at]["flow"], 0, 0, 0] for at in place if kind[at].get("net") == "steam"}       # flow, holds, from now, from then
        self.sinks = {at: [0, 0, kind[at]["tank"], lots[at]] for at in place if kind[at]["role"] == "turbine"}    # holds, drinks a tick, room, lot
        self.boilers = {at: 0 for at in place if kind[at]["role"] == "boiler" and lots[at] in boilers}
        self.steam = {at: kind[at]["steam"] for at in self.boilers}
        self.room = {at: kind[at]["tank"] for at in self.boilers}
        joins = lambda at: {s: lib.step(at, s) for s in place[at]["connect"]}
        self.near = {at: [(s, n) for s, n in joins(at).items() if n in self.pipes or n in self.sinks] for at in self.pipes}
        self.out = {b: [(s, at) for at in self.pipes for s, n in joins(at).items() if n == b] for b in self.boilers}
        self.phase = {at: self.chance.randrange(5) for at in self.pipes}
        self.now, self.dry = 0, 0

    def fill(self, at, side, amount, really=True):
        """What goes into a pipe or a turbine by a side."""
        t = self.sinks.get(at)
        if t:
            n = min(amount, t[2] - t[0])
            t[0] += n if really else 0
            return n
        p = self.pipes[at]
        n = min(amount, p[0] * 20 - p[1])
        if really and n > 0:
            p[1] += n
            p[2] |= 1 << FACE[side]
        return n

    def tick(self):
        self.now += 1
        for b, ends in self.out.items():
            for side, at in ends:           # (a boiler gives half of what it has each tick, and makes some every tenth)
                if self.boilers[b]:
                    self.boilers[b] -= self.fill(at, side, max(1, self.boilers[b] // 2))
            if self.now % 10 == 0:
                self.boilers[b] += self.steam[b] * 10
                if self.boilers[b] > self.room[b]:          # (it lets off what is over three quarters)
                    self.boilers[b] = self.room[b] * 3 // 4
        order = list(self.pipes)
        for at in order:
            if (self.now + self.phase[at]) % 5:
                continue
            p = self.pipes[at]
            p[2] = 0 if p[2] == 63 else p[2]
            if p[2] == p[3] and p[1]:
                can = [(s, n, self.fill(n, lib.OTHER[s], 1 << 30, False)) for s, n in self.near[at] if not p[2] >> FACE[s] & 1]
                can = [c for c in can if c[2] > 0]
                most, room = max(1, min(p[0] * 10, p[1])), sum(c[2] for c in can)
                self.chance.shuffle(can)
                for s, n, r in can:
                    give = max(1, int(r * most / room)) if room > most else r
                    p[1] -= self.fill(n, lib.OTHER[s], min(give, p[1]))
                p[2] = 0
            p[3] = p[2]
        for t in self.sinks.values():
            self.dry += t[0] < t[1]
            t[0] = max(0, t[0] - t[1])


def ran(base, boilers, users, warm, ticks, seed):
    """The boilers burn alone for `warm` ticks, then the users ({lot: L a tick for each turbine}) work: (the ticks a turbine
    was short, the least one held)."""
    net = Net(base, boilers, seed)
    for _ in range(warm):
        net.tick()
    for t in net.sinks.values():
        t[1] = users.get(t[3], 0)
    least = 1 << 30
    for _ in range(ticks):
        net.tick()
        least = min([least] + [t[0] for t in net.sinks.values() if t[1]])
    return net.dry, round(least)


WARM, SEEDS = 4000, 10
SPIN, SPIN_MV = lib.RECIPES["spin"]["steam"], lib.RECIPES["spin_mv"]["steam"]
CASES = {"base_mv_spread": [
    ("a whole aluminium", ("FIRST", "SECOND"), {"FURNACE": SPIN}, 1600),
    ("six of them one after another", ("FIRST", "SECOND"), {"FURNACE": SPIN}, 9600),
    ("eight runs of the MV electrolyzer", ("THIRD",), {"MIDDLE": SPIN_MV}, 1280),
]}


def main(names):
    failed = 0
    for name in names or CASES:
        for where, b in (("as built", lib.base(name)), ("in the lab", lib.base(name).lab())):
            for what, boilers, users, ticks in CASES[name]:
                got = [ran(b, boilers, users, WARM, ticks, seed) for seed in range(SEEDS)]
                good = not any(dry for dry, _ in got)
                failed += not good
                print("%s  %s, %s: %s" % ("ok  " if good else "FAIL", what, where, "a turbine holds %d L at the least" % min(l for _, l in got) if good else "short for %s ticks" % [d for d, _ in got]), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
