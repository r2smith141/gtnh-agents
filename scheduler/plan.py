"""From what is wanted and what there is to the steps still to do, the longest chain first. Pure: no server, no clock.

`Planner(book, machines).plan(wants, stock)` works in three passes:
  1. `_explore` + `_costs`: the ways to come by everything wanted, down to what is gathered, and what each costs;
  2. `_need`: how many runs of which way, stock and leftovers used up first;
  3. `_rank`: how long there is still to go from the start of each step to the end of what it is for.
"""
import math
from collections import Counter
from dataclasses import dataclass, field

from .book import FILL, GATHER, HAND, narrow_first

INF = float("inf")
DEAD = 1e9          # what a thing costs that there is no way to: a plan goes through one only if every way does


@dataclass
class Want:
    """`needs` {kind: how many}, for the job on the board called `id`. A higher `urgency` goes first, whatever its length."""
    id: str
    needs: dict
    urgency: float = 0
    then: float = 0             # seconds of work that wait for it
    lay: bool = False           # laid by for the wants after it, which may use it up


@dataclass
class Step:
    recipe: object
    runs: int = 0
    wants: set = field(default_factory=set)
    users: set = field(default_factory=set)     # the steps (by id) that wait for what this one makes
    rank: float = 0                             # seconds from its start to the end of the longest chain it is in, urgency on top
    seconds: float = 0

    @property
    def id(self):
        return self.recipe.id


@dataclass
class Plan:
    steps: dict = field(default_factory=dict)
    missing: dict = field(default_factory=dict)     # {want: {kind: why there is no way to it}}
    eta: dict = field(default_factory=dict)         # {want: seconds}
    machines: dict = field(default_factory=dict)    # {machine: seconds of work for it}

    def gathered(self):
        """The shopping list: what has to come out of the world for it, {item: how many}."""
        out = Counter()
        for s in self.steps.values():
            if s.recipe.at == GATHER:
                out.update({item: n * s.runs for item, n in s.recipe.out.items() if not item.startswith("fluid:")})
        return dict(out)

    def order(self):
        return sorted(self.steps.values(), key=lambda s: -s.rank)


class Planner:
    URGENT = 1e7        # what one point of urgency is worth, in seconds: more than any chain is long

    def __init__(self, book, machines=None, agents=8, banned=(), pins=None, reach=4000):
        """`machines` {name: how many stand}; `banned` keys of recipes not to be used; `pins` {kind: part of a recipe's id}."""
        self.book, self.machines, self.agents = book, {HAND: 1, FILL: 1, **(machines or {})}, max(1, agents)
        self.banned, self.pins, self.reach = set(banned), pins or {}, reach
        self._ways = {}

    # ------------------------------------------------------------------------------------------ what a way costs

    def ways(self, kind):
        if kind not in self._ways:
            every = self.book.ways(kind, tuple(m for m, n in self.machines.items() if n))
            ways = [r for r in every if r.key not in self.banned and (r.at == GATHER or self.machines.get(r.at))]
            pin = self.pins.get(kind)
            if pin:
                ways = [r for r in ways if pin in r.id] or ways
            self._ways[kind] = [r for r in ways if not r.alt] or ways
        return self._ways[kind]

    @staticmethod
    def work(recipe, runs):
        """The seconds a body is busy with it (a machine works by itself; a body loads and empties it)."""
        if recipe.at == GATHER:
            return recipe.ticks / 20 * runs
        if recipe.at in (HAND, FILL):
            return 5 + runs
        return 40 + 0.5 * runs

    def seconds(self, recipe, runs):
        """How long till it is done, with all who can sharing it."""
        if recipe.at == GATHER:
            return self.work(recipe, runs) / min(self.agents, max(1, math.ceil(runs / recipe.batch)))
        if recipe.at in (HAND, FILL):
            return self.work(recipe, runs)
        return 40 + math.ceil(runs / min(runs, self.machines[recipe.at])) * recipe.ticks / 20

    def _price(self, r):
        # (Per run in the long run. A machine's time counts for less than a body's, for bodies are free meanwhile.)
        if r.at in (GATHER, HAND, FILL):
            return max(0.001, r.ticks / 20 if r.at == GATHER else 1)
        return 1 + 0.2 * r.ticks / 20 / self.machines[r.at]

    def _explore(self, kinds):
        seen, layer = {}, list(kinds)
        while layer and len(seen) < self.reach:
            below = []
            for kind in layer:
                if kind in seen or len(seen) >= self.reach:
                    continue
                seen[kind] = self.ways(kind)
                for r in seen[kind]:
                    below += [k for k in (*r.takes, *r.tools) if k not in seen]
            layer = below
        return seen

    def _costs(self, graph):
        cost = {kind: INF if rs else DEAD for kind, rs in graph.items()}
        ways = [(kind, r, r.yields(self.book.kinds, kind)) for kind, rs in graph.items() for r in rs]
        for _ in range(200):
            changed = False
            for kind, r, made in ways:
                # (A tool counts whole: dear, but then no thing can be cheapest by way of itself.)
                c = (self._price(r) + sum(n * cost.get(k, DEAD) for k, n in r.takes.items()) + sum(cost.get(k, DEAD) for k in r.tools if not self._owned(k))) / made
                if c < cost[kind] - 1e-9:
                    cost[kind], changed = c, True
            if not changed:
                break
        # (What is left can only be made out of itself. The rest of its chain can be done all the same.)
        return {kind: min(c, DEAD * 10) for kind, c in cost.items()}

    # ------------------------------------------------------------------------------------------ what is to be made

    def plan(self, wants, stock, tools=None):
        """`stock` {item: how many}: all that is had or being made. `tools`: of it (or besides), what is not to be used up."""
        self.pool, self.tools = Counter({k: n for k, n in stock.items() if n > 0}), Counter(tools or {})
        self._ways.clear()
        out = self.out = Plan()
        wants = sorted(wants, key=lambda w: -w.urgency)
        self.cost = self._costs(self._explore([k for w in wants for k in w.needs]))
        for w in wants:
            self.want = w.id
            for kind in narrow_first(w.needs):
                self._need(kind, w.needs[kind], (), None)
                if w.lay and kind not in out.missing.get(w.id, ()):
                    self.pool[kind] += w.needs[kind]
        self._rank(wants)
        return out

    def _have(self, kind):
        return sum(n for item, n in self.pool.items() if n > 0 and self.book.kinds.match(kind, item))

    def _owned(self, kind):
        return any(n > 0 and self.book.kinds.match(kind, item) for item, n in self.tools.items()) or self._have(kind) >= 1

    def _take(self, kind, n):
        for item in sorted((i for i, c in self.pool.items() if c > 0 and self.book.kinds.match(kind, i)), key=lambda i: -self.pool[i]):
            got = min(n, self.pool[item])
            self.pool[item] -= got
            n -= got
            if n <= 1e-9:
                return 0
        return n

    def _need(self, kind, n, path, user):
        n = self._take(kind, n)
        kinds = self.book.kinds
        while n > 1e-9:
            best, least = None, INF
            for r in self.ways(kind):
                if next(iter(r.out)) in path:
                    continue
                c = self._price(r) + sum(q * self.cost.get(k, DEAD) for k, q in r.takes.items() if self._have(k) < q)
                c = (c + sum(self.cost.get(k, DEAD) for k in r.tools if not self._owned(k))) / r.yields(kinds, kind)
                if c < least:
                    best, least = r, c
            if best is None:
                self.out.missing.setdefault(self.want, {})[kind] = self._why(kind, path)
                return
            made = best.yields(kinds, kind)
            runs = math.ceil(n / made - 1e-9)
            if best.back:
                # (A few at a time, for what comes back does for the next ones.)
                runs = min(runs, 4)
            # As long as what is at hand for it lasts; then it is asked again which way is best.
            for k, q in best.takes.items():
                if q and self._have(k) >= q:
                    runs = min(runs, max(1, int(self._have(k) / q + 1e-9)))
            self._make(best, runs, path, user)
            for item, q in (*best.out.items(), *best.back.items()):
                self.pool[item] += runs * q
            n = self._take(kind, n)

    def _make(self, r, runs, path, user):
        step = self.out.steps.setdefault(r.id, Step(r))
        step.runs += runs
        step.wants.add(self.want)
        if user:
            step.users.add(user)
        path = path + (next(iter(r.out)),)
        for k in r.tools:
            if any(n > 0 and self.book.kinds.match(k, item) for item, n in self.tools.items()):
                continue
            self._need(k, 1, path, r.id)
            # (Whatever goes by the name now is kept: `_need` took it from the pool.)
            self.tools[k] += 1
        for k in narrow_first(r.takes):
            q = r.takes[k]
            self._need(k, math.ceil(runs * q - 1e-9), path, r.id)

    def _why(self, kind, path):
        if kind.startswith("fluid:"):
            return "liquids are not planned: somebody has to see to it"
        every = self.book.ways(kind, tuple(self.machines))
        if not every:
            hint = self.book.hints.get(kind)
            return hint or "no recipe makes it and nobody has said how to gather it"
        idle = sorted({r.at for r in every if r.at != GATHER and not self.machines.get(r.at)})
        if any(r.key in self.banned for r in every):
            return "the way to it is blocked: see the blocked jobs"
        if idle:
            return "needs a machine that does not stand yet: " + ", ".join(idle[:4])
        return "it can only be made out of itself (" + " < ".join(path[-3:]) + ")"

    # ------------------------------------------------------------------------------------------ what comes first

    def _rank(self, wants):
        steps, base = self.out.steps, {w.id: w.urgency * self.URGENT + w.then for w in wants}
        done, feeds = {}, {}
        for s in steps.values():
            s.seconds = self.seconds(s.recipe, s.runs)
            if s.recipe.at not in (HAND, FILL, GATHER):
                self.out.machines[s.recipe.at] = self.out.machines.get(s.recipe.at, 0) + s.runs * s.recipe.ticks / 20
            for u in s.users:
                feeds.setdefault(u, set()).add(s.id)

        def tail(sid, on=()):
            if sid not in done:
                s = steps[sid]
                # (Two things made of each other, each out of stock, may stand in a ring: cut where it closes.)
                after = [tail(u, on + (sid,)) for u in s.users if u not in on and u != sid]
                done[sid] = s.seconds + max([base[w] for w in s.wants] + after)
            return done[sid]

        for sid in steps:
            steps[sid].rank = tail(sid)
        ends = {}

        def end(sid, on=()):
            if sid not in ends:
                ends[sid] = steps[sid].seconds + max([end(f, on + (sid,)) for f in feeds.get(sid, ()) if f not in on and f != sid] or [0])
            return ends[sid]

        for w in wants:
            mine = [s for s in steps.values() if w.id in s.wants]
            chain = max([end(s.id) for s in mine] or [0])
            # (Never sooner than all hands together get through the work.)
            self.out.eta[w.id] = max(chain, sum(self.work(s.recipe, s.runs) for s in mine) / self.agents)


def more_machines(plan, planner, build=600):
    """Where one more machine saves more time than the `build` seconds it costs: {machine: how many there should be}."""
    out = {}
    for name, load in plan.machines.items():
        have = n = planner.machines[name]
        runs = max(s.runs for s in plan.steps.values() if s.recipe.at == name)
        while n < runs and load / n - load / (n + 1) > build:
            n += 1
        if n > have:
            out[name] = n
    return out
