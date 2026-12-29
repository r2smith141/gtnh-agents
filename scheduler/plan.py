"""From what is wanted and what there is to the steps still to do, the longest chain first. Pure: no server, no clock.

`Planner(book, machines).plan(wants, stock)` works in three passes:
  1. `_explore` + `_costs`: the ways to come by everything wanted, down to what is gathered, and what each costs;
  2. `_need`: how many runs of which way, stock and leftovers used up first;
  3. `_rank`: how long there is still to go from the start of each step to the end of all that waits for it, through
     every goal after its own.
"""
import math, sys
from collections import Counter
from dataclasses import dataclass, field

from .book import BACK, BENCH, FILL, FURNACE, GATHER, HAND, TABLE, narrow_first

INF = float("inf")
# What a unit costs more that is made where nothing stands yet: only what no standing machine can make waits for one.
COMING = 1e5
IDLE = "+stock"     # goes after the id of a step that is for the stock
ALSO = 8            # so many things that turn out too little are looked up one by one, before all that is wanted is
DEAD = 1e9          # what a thing costs that there is no way to: a plan goes through one only if every way does
BIT = 900           # seconds between the bits of what is gathered for a machine that is long at it
LACK = 1e5          # and on top of that, by what such a way fails for: what is told of is the least out of reach
# How many things a hand tool makes before it breaks, for one that may be of flint: 12800 of wear in it (the pack's recipe list), 400 a
# craft (GT5-Unofficial's ToolMortar); and for a hammer that may be of bronze: 19200, one of iron does 64. What the mod says of the chests
# does not tell how worn it is, nor of what it is made.
WEARS = {"ore:craftingToolMortar": 32, "ore:craftingToolHardHammer": 48, "ore:craftingToolFile": 64, "ore:craftingToolSaw": 128,
         "ore:craftingToolWrench": 32, "ore:craftingToolScrewdriver": 64, "ore:craftingToolWireCutter": 64}
# What only goes round: {an empty bucket: itself and all it may be full of}.
LENT = {empty: (empty, *(full for full, e in BACK.items() if e == empty)) for empty in BACK.values()}


def mould(r, kind):
    """Whether a tool of a recipe is one that goes into the machine and comes out again as it was. (A circuit is set and stays in there.)"""
    return r.at not in (HAND, GATHER, FILL) and "circuit" not in kind and kind not in WEARS


@dataclass
class Want:
    """`needs` {kind: how many}, for the job on the board called `id`. A higher `urgency` goes first, whatever its length."""
    id: str
    needs: dict
    urgency: float = 0
    then: float = 0             # seconds of work that wait for it
    lay: bool = False           # laid by for the wants after it, which may use it up
    after: tuple = ()           # the wants (by id) that must be over before what is built with it
    gives: dict = field(default_factory=dict)       # {machine or gate: how many} that will stand once it is over
    idle: bool = False          # for hands with nothing else to do: its steps are kept apart from those of the goals
    keep: bool = False          # held, not used: a mould of it may be lent meanwhile
    back: tuple = ()            # what a machine job of somebody's own gives back: its mould
    lies: dict = field(default_factory=dict)        # {kind: how many} of the stock are held and nobody else's: before all others, and never made


@dataclass
class Step:
    recipe: object
    runs: int = 0
    wants: set = field(default_factory=set)
    part: dict = field(default_factory=dict)    # {want: how many runs till it has its share; the first asked for come first}
    users: dict = field(default_factory=dict)   # {want: the steps (by id) that wait for what this one makes}
    rank: float = 0                             # seconds from its start to the end of the longest chain it is in, urgency on top
    seconds: float = 0
    idle: bool = False
    ranks: dict = field(default_factory=dict)   # {want: the same for its share alone}
    queue: dict = field(default_factory=dict)   # {want: whose share goes first at the machine: its rank without the share itself}
    lag: dict = field(default_factory=dict)     # {want: how many seconds later than the first of its share the last of it does}

    @property
    def id(self):
        return self.recipe.id + IDLE * self.idle

    def slices(self, near=600, least=0):
        """[(rank, runs, wants)]: the shares one by one, for what one goal wants now must not be used up, nor held up, for one
        that wants it much later. Those whose ranks lie less than `near` seconds apart go together, and what comes
        next fills one up that has fewer than `least` runs. A share that is used up bit by bit is cut: each bit as late as it will do."""
        out, had, bits = [], 0, []
        for want, upto in sorted(self.part.items(), key=lambda p: p[1]):
            rank, more, had, lag = self.queue[want], upto - had, max(had, upto), self.lag.get(want, 0)
            many = max(1, min(int(lag / BIT), math.ceil(more / self.recipe.batch)))
            bits += [(want, rank - lag * i / many, more * (i + 1) // many - more * i // many) for i in range(many)]
        for want, rank, more in bits:
            if out and (abs(out[-1][0] - rank) <= near or out[-1][1] < least):
                out[-1] = (max(out[-1][0], rank), out[-1][1] + more, out[-1][2] + [want] * (want not in out[-1][2]))
            else:
                out.append((rank, more, [want]))
        return out

    @property
    def key(self):
        """Short enough for the board."""
        return self.recipe.key + IDLE * self.idle


@dataclass
class Plan:
    steps: dict = field(default_factory=dict)
    missing: dict = field(default_factory=dict)     # {want: {kind: why there is no way to it}}
    eta: dict = field(default_factory=dict)         # {want: seconds till its things are there}
    ends: dict = field(default_factory=dict)        # {want: seconds till it is over, and what it comes after}
    spares: Counter = field(default_factory=Counter)    # {kind of tool: how many are for more hands, or for when others are worn out}
    base: dict = field(default_factory=dict)        # {want: seconds to go once its things are there, urgency on top}
    prio: dict = field(default_factory=dict)        # {want: the same from the start of its longest chain}
    limits: list = field(default_factory=list)      # the longest chain of all: [(want, step's id or None, seconds)]
    machines: dict = field(default_factory=dict)    # {machine: seconds of work for it}
    reading: bool = False                           # not all of the recipes were there in time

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

    def __init__(self, book, machines=None, agents=8, banned=(), pins=None, reach=4000, prio=None):
        """`machines` {name: how many stand}; `banned` keys of recipes not to be used; `pins` {kind: part of a recipe's id};
        `prio`: that of the plan before, which says whose turn at the stock comes first."""
        self.book, self.machines, self.agents = book, {HAND: 1, FILL: 1, **(machines or {})}, max(1, agents)
        self.banned, self.pins, self.reach, self.before = set(banned), pins or {}, reach, prio or {}
        self._ways, self._owns, self.coming, self.givers = {}, {}, {}, {}
        self.over, self.want = {}, None
        self.unsure = set()     # kinds that the book has not answered for yet
        self.unread = set()     # those, and what it knows some ways to but may know better ones

    # ------------------------------------------------------------------------------------------ what a way costs

    def places(self, r):
        """What has to stand (or be had) for a recipe."""
        return [p for p in (None if r.at == GATHER else r.at, r.gate) if p]

    def stands(self, r):
        return all(self.machines.get(p) for p in self.places(r))

    def tools(self, r):
        """What a recipe takes and does not use up: a crafting table too, where none stands."""
        # (Where nobody can tell how a table is made, there is one, or the craft will say so.)
        return r.tools + (TABLE,) if r.table and not self.machines.get(BENCH) and TABLE not in r.out and self.book.ways(TABLE) else r.tools

    def own(self, r):
        """The fuel a recipe takes of the very thing it makes: coal is smelted with coal. Once there is some it feeds itself."""
        if r.key not in self._owns:
            self._owns[r.key] = next((k for k, q in r.takes.items() if any(self.book.kinds.match(k, item) and n > q for item, n in r.out.items())), None)
        return self._owns[r.key]

    def nets(self, r, kind):
        """How much of a kind a run gives, its own fuel taken off."""
        return r.yields(self.book.kinds, kind) - (r.takes[self.own(r)] if self.own(r) else 0)

    def many(self, name):
        """How many there are, those to come counted too: by the time most of the work is done they stand."""
        return max(1, self.machines.get(name, 0) + self.coming.get(name, 0))

    def ways(self, kind):
        if kind not in self._ways:
            late = self.book.late
            every = self.book.ways(kind, tuple(m for m, n in {**self.machines, **self.coming}.items() if n))
            if self.book.late > late:
                self.unread.add(kind)
                # (Logs are gathered whatever the book says. Flint out of gravel may be the worst way to it.)
                if not every or any("want" in r.args for r in every if r.at == GATHER):
                    self.unsure.add(kind)
            every = [r for r in every if r.key not in self.banned and not any(o.key in self.banned for _, o in r.sorts) and all(self.machines.get(p) or self.coming.get(p) for p in self.places(r))]
            # (What is pinned is made so or not at all: with the machine for it not there yet it waits. Ten gypsum were hammered by hand,
            # though somebody had said that they were for the macerator.)
            every = [r for r in every if self.pinned(kind, r)]
            now = [r for r in every if self.stands(r)]
            later = [r for r in every if not self.stands(r)]
            ways = self._ways[kind] = ([r for r in now if not r.alt] or now) + ([r for r in later if not r.alt] or later)
            if len(ways) < len(every):
                self._second[kind] = [r for r in every if r not in ways]
        return self._ways[kind]

    def pinned(self, kind, r):
        """Whether a recipe is the one that a kind is pinned to, if it is; asked for by another name, a thing is pinned all the same."""
        # (Several with | between: any of them. So what a hammer and a bender make is made in the one that stands, and never by hand.)
        fits = lambda pin: any(p in r.id for p in pin.split("|"))
        pin = self.pins.get(kind)
        if pin:
            return fits(pin) and not r.sorts
        pin = self.pins.get(next(iter(r.out)))
        return not pin or fits(pin)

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
        return 40 + math.ceil(runs / min(runs, self.many(recipe.at))) * recipe.ticks / 20

    def _price(self, r):
        # (Per run in the long run. A machine's time counts for less than a body's, for bodies are free meanwhile.)
        late = 0 if self.stands(r) else COMING
        if r.at in (GATHER, HAND, FILL):
            return max(0.001, r.ticks / 20 if r.at == GATHER else 1) + late
        return 1 + 0.2 * r.ticks / 20 / self.many(r.at) + late

    def _explore(self, kinds):
        seen, layer = {}, list(kinds)
        while layer and len(seen) < self.reach:
            below = []
            for kind in layer:
                if kind in seen or len(seen) >= self.reach:
                    continue
                seen[kind] = self.ways(kind)
                for r in seen[kind]:
                    below += [k for k in (*r.takes, *self.tools(r)) if k not in seen]
            layer = below
        return seen

    def _costs(self, graph, shut=frozenset(), hope=False):
        """What one of each thing costs. With `hope`: if what the book has not told yet were to be had for nothing."""
        cost = {kind: 0 if hope and kind in self.unread else INF if rs else self._dead(kind) for kind, rs in graph.items()}
        ways = [(kind, r, self.nets(r, kind), self.own(r)) for kind, rs in graph.items() for r in rs if r.gate not in shut]
        most = {kind: self._dead(kind) for kind in graph if self._common(kind)}
        for _ in range(200):
            changed = False
            for kind, r, made, own in ways:
                # (A tool counts whole: dear, but then no thing can be cheapest by way of itself.)
                c = self._sum(self._price(r), [(n, cost.get(k, DEAD)) for k, n in r.takes.items() if k != own and not self._lent(r, k)] + [(1, cost.get(k, DEAD)) for k in self.tools(r) if not self._owned(k, r)], made)
                if c >= DEAD and kind in most:
                    c = min(c, most[kind])
                if c < cost[kind] - 1e-9:
                    cost[kind], changed = c, True
            if not changed:
                break
        # (What is left can only be made out of itself. The rest of its chain can be done all the same.)
        return {kind: min(c, 2 * DEAD) for kind, c in cost.items()}

    def _lent(self, r, kind):
        """Whether a recipe only fills this, and there is one: a bucket. What is made with it gives it back, so it costs no more than the
        filling. (Reckoned as used up, eight clay balls and water were the dear way to a clay block, and with a bucket made of clay dust,
        that of clay blocks, no way at all, with seven buckets in the chest.)"""
        return kind in LENT and next(iter(r.out)) in BACK and any(self._have(k) >= 1 for k in LENT[kind])

    @staticmethod
    def _sum(price, parts, made):
        """What one costs of `made`, with `parts` [(how many, what one costs)]. What cannot be had stays out of reach however many
        a run makes of it: a giant's log would be 64 planks."""
        live, dead = price, []
        for n, c in parts:
            if c < DEAD:
                live += n * c
            elif n:
                dead.append(c - DEAD)
        # (Two things that fail for want of the same iron are hardly worse than one.)
        return DEAD + max(dead) + LACK / 10 * len(dead) + min(live / made, LACK) / LACK if dead else live / made

    def _dead(self, kind):
        """What a thing costs that there is no way to. Best one of the plain game: somebody may say where it is had. Worst what
        only a machine makes that does not stand."""
        plain = self._plain(kind)
        return DEAD + LACK * (1 + 1 / (1 + len(self.ways(kind))) if plain else 10 if self.book.ways(kind, tuple(self.machines)) else 3)

    def _common(self, kind):
        """The ways to a thing of the plain game that comes of many others, or nothing. Iron ingots come of four hundred things: where
        each is out of reach, it is the iron that is missing, and not any one of those."""
        every = [r for r in self.book.ways(kind, tuple(self.machines)) if r.takes] if self._plain(kind) else []
        return every if len({narrow_first(r.takes)[0] for r in every}) > 5 else []

    def _plain(self, kind):
        return any(k.startswith("minecraft:") or any(i.startswith("minecraft:") for i in self.book.kinds.ores.get(k, ())) for k in kind.split("|"))

    # ------------------------------------------------------------------------------------------ what is to be made

    def plan(self, wants, stock, tools=None, idly=None):
        """`stock` {item: how many}: all that is had or being made. `tools`: of it (or besides), what is not to be used up.
        `idly`: what is being laid in for the stock. A goal does not wait for that."""
        # (What is had needs no recipe looked up, and the first look at the pack's book takes minutes.)
        # (A thing or two more is mostly all that turns out too little, like the hammers that the plates wear out. With all of a whole route
        # looked up for them each round took four seconds; one thing at a time gave the same plan in a tenth of one.)
        self.also = []
        for _ in range(ALSO):
            if (out := self._plan(wants, stock, tools, idly, False)) is not None:
                return out
            self.also.append(self.lacked)
        return self._plan(wants, stock, tools, idly, True)

    def _plan(self, wants, stock, tools, idly, whole):
        """With ways looked up for the `whole` of what is wanted, or only for what there is too little of: None if that was not
        enough, because one goal used up what another was thought to have."""
        self.pool, self.kept, self.digging, self.more = Counter({k: n for k, n in stock.items() if n > 0}), Counter(tools or {}), Counter(), False
        self.had, self.promised = set(self.kept), {}
        self.loan, self.moulds = Counter(), Counter()   # {kind: how many the holds have}; {mould: how many go into machines}
        self.used = Counter()       # {kind: how many the goals want that only are for something}
        self._of, self._order_of = {}, None
        for w in wants:
            for kind, n in w.lies.items():
                self.loan[kind] += n - self._take(kind, n)
        self.worn, self.spent = Counter(), Counter()    # {kind of hand tool: how many the crafts wear out; how many are made for that}
        self._ways.clear()
        self._second = {}       # {kind: the ways to it that are left out while there is a better one}
        self._lying = {}
        self.unsure.clear()
        self.unread.clear()
        self.whole, self.short, self.vain = whole, False, 0
        self._of, self._order_of, self.round = {}, None, set()
        out = self.out = Plan()
        self.coming, self.givers = {}, {}
        for w in wants:
            for name, n in w.gives.items():
                self.coming[name] = self.coming.get(name, 0) + n
                self.givers.setdefault(name, []).append(w.id)
        self.gives, self.lays = {w.id: w.gives for w in wants}, {w.id for w in wants if w.lay or w.idle}
        wants = self._order(wants)
        late, pool, look = self.book.late, Counter(self.pool), []
        for w in wants:
            for k in narrow_first(w.needs):
                if self._take(k, w.needs[k]) > 0 or whole:
                    look.append(k)
        look += self.also
        self.pool = pool
        self._of.clear()        # (Which items go by a kind may be known only once its ways are.)
        graph = self._explore(look)
        costs = {frozenset(): self._costs(graph)}
        # (Where no coal is found the better way to steel leads nowhere, and the second one, with charcoal, is a way after all.)
        # (What the book has not told yet may be the better way. But one dust that was not read stopped all that is made with charcoal,
        # and that was all: only what could still turn out well is waited for.)
        hope = lambda shut=frozenset(): self._costs(graph, shut, True) if self.book.late > late else costs[shut]
        hopes = {frozenset(): hope()}
        while vain := [k for k in self._second if hopes[frozenset()].get(k, 0) >= DEAD]:
            for k in vain:
                self._ways[k] = self._ways[k] + self._second.pop(k)
            graph = self._explore(look)
            costs = {frozenset(): self._costs(graph)}
            hopes = {frozenset(): hope()}
        self.cost = costs[frozenset()]
        self.reading = out.reading = self.book.late > late
        for w in wants:
            if w.idle and idly:
                for item, n in idly.items():
                    self.pool[item] += n
                idly = None
            self.want, self.idle = w.id, w.idle
            # (What is to be built with it cannot be made in what will only stand when that is built.)
            self.shut = {name for name, by in self.givers.items() if not self.machines.get(name) and all(w.id in self.over[g] for g in by)}
            # (Nor is a way cheap that begins behind it: iron for a bucket is out of reach for what the pickaxe for iron comes
            # after, and clay is not. Of the machines this is found out only on the way, or it would be reckoned for every goal.)
            shut = frozenset(name for name in self.shut if name.startswith("pick level"))
            if shut not in costs:
                costs[shut] = self._costs(graph, shut)
                hopes[shut] = hope(shut)
            self.cost, self.hope = costs[shut], hopes[shut]
            for kind in narrow_first(w.needs):
                # (What is laid by for no goal in particular is for those that use it now: their coke is not made twice.)
                # (Nor is a mould made for a hold that is only in use.)
                there = self._among(self.moulds, kind) if w.keep else self._among(self.loan, kind) if kind in w.back else 0
                self._need(kind, w.needs[kind] - (self.used_of(kind) if self.loose(w) else 0) - min(w.needs[kind], there), (), None)
                if self.short:
                    return None
                if w.lay and kind not in out.missing.get(w.id, ()):
                    self.pool[kind] += w.needs[kind]
                if w.keep and kind not in out.missing.get(w.id, ()):
                    self.loan[kind] += w.needs[kind]
                elif kind in w.back:
                    self.moulds[kind] += w.needs[kind]
        self._rank(wants)
        return out

    def _order(self, wants):
        """Whose turn at the stock comes first: the urgent, then those with most to go; but none before what it comes after,
        which is as urgent as itself. Fills `over` {want: itself and all it comes after} and `next` {want: those right after it}."""
        by = {w.id: w for w in wants}
        self.over, self.next, self.urgency = {}, {w.id: [] for w in wants}, {w.id: w.urgency for w in wants}

        def over(id, on=()):
            if id not in self.over:
                self.over[id] = {id}.union(*[over(a, on + (id,)) for a in by[id].after if a in by and a not in on])
            return self.over[id]

        for w in wants:
            for a in w.after:
                if a in by:
                    self.next[a].append(w.id)
        prio = {w.id: self.before.get(w.id, 0) for w in wants}
        for w in sorted(wants, key=lambda w: -len(over(w.id))):
            for a in w.after:
                if a in by:
                    self.urgency[a] = max(self.urgency[a], self.urgency[w.id])
                    prio[a] = max(prio[a], prio[w.id])
        return sorted(wants, key=lambda w: (-self.urgency[w.id], self.loose(w), -prio[w.id], len(self.over[w.id])))

    def loose(self, w):
        """Whether it is laid by, and nothing comes after it."""
        return w.lay and not w.idle and not self.next[w.id]

    def used_of(self, kind):
        """How many of a kind the goals use, by whatever name."""
        match = self.book.kinds.match
        return sum(n for k, n in self.used.items() if k == kind or match(kind, k) or match(k, kind))

    def _items(self, kind):
        """The items of the pool that go by a kind. (What comes into the pool new is looked at once for each kind.)"""
        seen, items = self._of.get(kind, (0, []))
        if seen < len(self.pool):
            if self._order_of is None or len(self._order_of) != len(self.pool):
                self._order_of = list(self.pool)
            items += [i for i in self._order_of[seen:] if self.book.kinds.match(kind, i)]
            self._of[kind] = len(self.pool), items
        return items

    def _have(self, kind):
        return sum(self.pool[i] for i in self._items(kind) if self.pool[i] > 0)

    def _owned(self, kind, r):
        """Whether there is such a tool: had, or made on the way to this very want or to what it comes after. (One that another
        goal is to make may itself wait for this one: the first flint must not take the mortar that the first furnace is for.)"""
        return (any(self.kept[item] > 0 and self.book.kinds.match(kind, item) for item in self.had) or self._have(kind) >= 1 or self._lends(kind, r)
                or any(self.kept[k] > 0 and self.book.kinds.match(kind, k) and not by.isdisjoint(self.over.get(self.want, ())) for k, by in self.promised.items()))

    def _lends(self, kind, r):
        """Whether a hold has the mould for a recipe. (It comes back as it was, so no other is made: for one glass tube a second mould was
        begun, since the first was held.)"""
        return mould(r, kind) and self._among(self.loan, kind) >= 1

    def _among(self, some, kind):
        return sum(n for k, n in some.items() if k == kind or self.book.kinds.match(kind, k))

    def _take(self, kind, n):
        for item in sorted((i for i in self._items(kind) if self.pool[i] > 0), key=lambda i: -self.pool[i]):
            got = min(n, self.pool[item])
            self.pool[item] -= got
            n -= got
            if n <= 1e-9:
                return 0
        return n

    def _need(self, kind, n, path, user):
        if self.want not in self.lays and n > 0:
            self.used[kind] += n
        n = self._take(kind, n)
        kinds = self.book.kinds
        if n > 1e-9:
            n = self._use_up(kind, n, path, user)
        if n > 1e-9 and (self.cost.get(kind, DEAD) >= DEAD or kind in self.unsure):
            if self.reading and self.hope.get(kind, 0) < DEAD:
                # (Any way taken now would be the first to come, not the best.)
                self.out.missing.setdefault(self.want, {})[kind] = "the recipe book is still being read"
                return
            if kind not in self.cost and not self.whole:
                self.short, self.lacked = True, kind
                return
            # (There is no whole way to it. What can be done of it is done all the same, but the pack has endless such chains.)
            many = self._common(kind) if kind not in self.pins else []
            if many:
                self.out.missing.setdefault(self.want, {})[kind] = self._why(kind, path) if not all(self.stands(r) for r in many) else "none of the %d ways to it can be begun, and nobody has said how to gather it or what it is made of" % len(many)
                return
            self.vain += 1
            if len(path) > 100 or self.vain > 3000:
                self.out.missing.setdefault(self.want, {})[kind] = "too many steps away"
                return
        while n > 1e-9:
            best, least, lit = None, INF, []
            ways = self.ways(kind)
            for r in ways:
                if next(iter(r.out)) in path or self.shut and not self.shut.isdisjoint(self.places(r)):
                    continue
                own = self.own(r)
                if own and self._have(own) < 1:
                    # (Nothing to light the first with.)
                    lit.append(r)
                    continue
                if len(ways) == 1:
                    best = r
                    break
                # (What is had is not free, for something else will want it: at half its price. Or a heap of logs is burnt for
                # want of coal, and more logs are felled for the heap.)
                c = self._sum(self._price(r), [(q, self.cost.get(k, DEAD) if self._have(k) < q else self.cost.get(k, 0) / 2 if self.cost.get(k, 0) < DEAD else 0) for k, q in r.takes.items() if k != own and not self._lent(r, k)]
                              + [(1, self.cost.get(k, DEAD)) for k in self.tools(r) if not self._owned(k, r)], self.nets(r, kind))
                if c < least:
                    best, least = r, c
            if best is None:
                self.out.missing.setdefault(self.want, {})[kind] = self._why(kind, path)
                return
            made = self.nets(best, kind)
            runs = math.ceil(n / made - 1e-9)
            if lit:
                # (The other way for the first few only. They light the rest.)
                runs = min(runs, 8)
            # As long as what is at hand for it lasts; then it is asked again which way is best.
            for k, q in best.takes.items():
                if q and self._have(k) >= q:
                    runs = min(runs, max(1, int(self._have(k) / q + 1e-9)))
            # (What the first few give back does for the next few, and so on: it is there again before it is asked for. With
            # more hands more go round.)
            few = max(4, self.agents // 2)
            there = [sum(self._have(k) for k in LENT[item]) for item in best.back]
            if there and min(there) >= 4:
                # (Four go round well enough: none is made besides, or clay dust waits for iron ore with six buckets in the chest.)
                few = min(few, int(min(there)))
            if best.back and best.id not in self.round:
                self.round.add(best.id)
                runs = min(runs, few)
            early = max(0, runs - few)
            for item, q in best.back.items() if early else ():
                self.pool[item] += early * q
            self._make(best, runs, path, user)
            own = self.own(best)
            for item, q in best.out.items():
                self.pool[item] += runs * (q - (best.takes[own] if own and kinds.match(own, item) else 0))
            for item, q in best.back.items():
                self.pool[item] += (runs - early) * q
            n = self._take(kind, n)

    def _lies(self, kind):
        """The ways to a thing for what lies there anyway."""
        if kind not in self._lying:
            self._lying[kind] = [r for r in self.book.lying(kind) if r.key not in self.banned and self.pinned(kind, r) and self.stands(r)]
        return self._lying[kind]

    def _at_hand(self, kind):
        """How much of a thing lies there, with what can be made of other things that lie there: raw sand is ground before it is smelted."""
        return self._have(kind) + sum(r.yields(self.book.kinds, kind) * min(int(self._have(k) / q + 1e-9) for k, q in r.takes.items()) for r in self._lies(kind) if r.at != FURNACE and r.takes)

    def _use_up(self, kind, n, path, user):
        """Makes a thing of what lies there anyway, as far as that goes. The number still wanted."""
        for r in self._lies(kind):
            if next(iter(r.out)) in path:
                continue
            # (The fuel is no part of it: that is made like any other thing.)
            things = {k: q for k, q in r.takes.items() if r.at != FURNACE or k not in dict(self.book.fuels)}
            runs = min([math.ceil(n / r.yields(self.book.kinds, kind) - 1e-9)] + [int(self._at_hand(k) / q + 1e-9) for k, q in things.items()])
            if runs < 1 or any(k not in things and self._have(k) < runs * q and self.cost.get(k, DEAD) >= DEAD for k, q in r.takes.items()):
                continue
            self._make(r, runs, path, user)
            for item, q in r.out.items():
                self.pool[item] += runs * q
            n = self._take(kind, n)
            if n <= 1e-9:
                return 0
        return n

    def _make(self, r, runs, path, user):
        step = Step(r, idle=self.idle)
        step = self.out.steps.setdefault(step.id, step)
        step.runs += runs
        step.wants.add(self.want)
        step.part[self.want] = step.runs
        if user:
            step.users.setdefault(self.want, set()).add(user)
        path = path + (next(iter(r.out)),)
        for k in self.tools(r):
            if not self.kept_of(k):
                lent = self._have(k) < 1 and self._lends(k, r)
                if lent or self._have(k) >= 1:
                    self.had.add(k)
                else:
                    self.promised.setdefault(k, set()).add(self.want)
                if not lent:
                    self._need(k, 1, path, step.id)
                    self.moulds[k] += mould(r, k)
                # (Whatever goes by the name now is kept: `_need` took it from the pool.)
                self.kept[k] += 1
            if r.at in (GATHER, HAND) and not self.idle and not self.more:
                # Where one tool is had, more hands could dig (or hammer) with more of them. Of n, digging takes work / n and
                # making them cost * n shared by all hands: together least at the root.
                self.digging[k] += self.work(r, runs) + 10 * (k == TABLE)
                most = min(self.agents, math.ceil(self.digging[k] / (20 if r.at == GATHER else 30 if k == TABLE else 120)), int(math.sqrt(self.digging[k] * self.agents / max(5, self.cost.get(k, DEAD)))))
                self.more = True
                while self.kept_of(k) < most:
                    self._spare(k)
                    self.kept[k] += 1
                self.more = False
            if r.at == HAND and k in WEARS and not self.idle and self.cost.get(k, DEAD) < DEAD:
                # So many crafts wear out so many of them: the iron for the next hammers is dug with the rest, not when the last is gone.
                self.worn[k] += runs / WEARS[k]
                while self.kept_of(k) + self.spent[k] < math.ceil(self.worn[k] - 1e-9):
                    self.spent[k] += 1
                    self._spare(k)
        for k in narrow_first(r.takes):
            q = r.takes[k]
            if k == self.own(r):
                continue
            self._need(k, math.ceil(runs * q - 1e-9), path, step.id)

    def _spare(self, kind):
        """One more of a tool of which there is one. Its things are got with the rest, but it need not be made yet: so it is counted."""
        self.out.spares[kind] += 1
        self._need(kind, 1, (), None)

    def kept_of(self, kind):
        return sum(n for item, n in self.kept.items() if n > 0 and self.book.kinds.match(kind, item))

    def _why(self, kind, path):
        if kind.startswith("fluid:"):
            return "liquids are not planned: somebody has to see to it"
        every = self.book.ways(kind, tuple(self.machines))
        held = sorted({p for k, p in self.pins.items() if k == kind or any(next(iter(r.out)) == k for r in every)})
        if held:
            lack = sorted({p for r in every if self.pinned(kind, r) for p in self.places(r) if not self.machines.get(p)})
            blocked = any(r.key in self.banned for r in every if self.pinned(kind, r))
            return "it is pinned to '%s', and %s" % ("', '".join(held), "that is blocked: see the blocked jobs" if blocked else "there is no %s yet" % ", ".join(lack) if lack else
                                                     "no recipe is called that" if not any(self.pinned(kind, r) for r in every) else "that cannot be done")
        if not every:
            hint = self.book.hints.get(kind)
            return hint or "no recipe makes it and nobody has said how to gather it"
        idle = sorted({p for r in every for p in self.places(r) if not self.machines.get(p) and (p in self.shut or not self.coming.get(p))})
        if any(r.key in self.banned for r in every):
            return "the way to it is blocked: see the blocked jobs"
        if idle:
            return "needs what does not stand yet: " + ", ".join(idle[:4])
        return "it can only be made out of itself (" + " < ".join(path[-3:]) + ")"

    # ------------------------------------------------------------------------------------------ what comes first

    def _rank(self, wants):
        """Every want has its own share of a step, and that share its own chain: twenty ingots for the first machine do not
        wait for the seventy of the next one."""
        steps, out, by = self.out.steps, self.out, {w.id: w for w in wants}
        sys.setrecursionlimit(max(20000, sys.getrecursionlimit()))
        feeds, at, tails, bases, starts, overs, lags = {}, {}, {}, {}, {}, {}, {}
        for s in steps.values():
            s.seconds = self.seconds(s.recipe, s.runs)
            if s.recipe.at not in (HAND, FILL, GATHER):
                out.machines[s.recipe.at] = out.machines.get(s.recipe.at, 0) + s.runs * s.recipe.ticks / 20
            for w, users in s.users.items():
                for u in users:
                    feeds.setdefault((u, w), []).append(s.id)
            for w in s.part:
                for p in self.places(s.recipe):
                    at.setdefault(p, []).append((s.id, w))
        # (Chains may close to a ring: two things made of each other, each out of stock; a machine for whose kit another
        # one like it is used. A ring is cut where it closes.)
        open = set()

        def once(memo, key, how):
            if key in memo:
                return memo[key]
            if (id(memo), key) in open:
                return None
            open.add((id(memo), key))
            memo[key] = how()
            open.discard((id(memo), key))
            return memo[key]

        most = lambda values: max((v for v in values if v is not None), default=0)
        span = lambda sid, w: self.seconds(steps[sid].recipe, steps[sid].part[w])

        def tail(sid, w):
            return once(tails, (sid, w), lambda: span(sid, w) + most([base(w)] + [tail(u, w) for u in steps[sid].users.get(w, ()) if u != sid]))

        # (What a machine is a gain to comes later in the route than the machine. Else two that gain by each other would go
        # round in a ring, and whichever was looked at first would count for nothing.)
        depth = {w.id: (len(self.over[w.id]), i) for i, w in enumerate(sorted(wants, key=lambda w: w.id))}

        def base(w):
            def how():
                # (What at least doubles a machine goes before all that is to be done in it; less shortens it by its share.)
                # The first there is opens the way to all of it.
                first = lambda m: not self.machines.get(m) and (self.next[w] or self.givers[m][0] == w)
                turns = [(1 if first(m) else min(1, 2 * n / self.many(m))) * (tail(*sw) or 0) for m, n in by[w].gives.items() for sw in at.get(m, ()) if depth[sw[1]] > depth[w] and self.urgency[sw[1]] >= 0]
                return by[w].then + most([base(d) for d in self.next[w]] + turns)
            return once(bases, w, how)

        def turn(sid, w):
            """How long the machines are at the shares that come before that of `w`."""
            before = max((n for n in steps[sid].part.values() if n < steps[sid].part[w]), default=0)
            return self.seconds(steps[sid].recipe, before) - 40 if before else 0

        def lag(sid, w):
            """How much later than all that is wanted at once the first of a share does, and the last of it."""
            # (Coal for a thousand coke is not wanted at once: the ovens are hours at it, and the last of it does when they come to
            # it. As long as whoever takes it soonest: for one long job, or to build with, all of it is wanted at the start.)
            def how():
                own = lambda u: (0, 0) if steps[u].recipe.at in (HAND, FILL, GATHER) else (turn(u, w), max(0, span(u, w) - 40 - steps[u].recipe.ticks / 20))
                each = [tuple(map(max, own(u), lag(u, w) or (0, 0))) for u in steps[sid].users.get(w, ()) if u != sid]
                return tuple(map(min, zip(*each))) if each else (0, 0)
            return once(lags, (sid, w), how)

        def start(sid, w):
            def how():
                waits = [min([e for e in (over(g) for g in self.givers.get(p, ())) if e is not None], default=0) for p in self.places(steps[sid].recipe) if not self.machines.get(p)]
                return most([(start(f, w) or 0) + span(f, w) for f in feeds.get((sid, w), ()) if f != sid] + waits)
            return once(starts, (sid, w), how)

        def over(w):
            return once(overs, w, lambda: by[w].then + most([out.eta.get(w) or ready(w)] + [over(a) for a in by[w].after if a in by]))

        mine = {}
        for s in steps.values():
            for w in s.part:
                mine.setdefault(w, []).append(s.id)

        def ready(w):
            return most([(start(sid, w) or 0) + span(sid, w) for sid in mine.get(w, ())])

        def far(w):
            """How long till the goals before this one are over: so much longer its own things can wait. (By the chains alone the last
            goals of a route, with the most to make, had every hand, and the first machine waited for them.)"""
            return max((over(a) or 0 for a in by[w].after if a in by), default=0)

        for w in wants:
            top = self.urgency[w.id] * self.URGENT
            out.base[w.id] = base(w.id) + top
            out.prio[w.id] = most([base(w.id)] + [tail(sid, w.id) for sid in mine.get(w.id, ())]) + top
        for s in steps.values():
            s.ranks = {w: tail(s.id, w) - far(w) + self.urgency[w] * self.URGENT for w in s.part}
            s.rank = max(s.ranks.values())
            # (Where shares wait for one machine the longest work is not the first: one ingot that much else waits for goes
            # before thirty that end the matter. Of hands there are many: there the whole chain counts.)
            alone = s.recipe.at in (HAND, FILL, GATHER)
            s.queue = {w: s.ranks[w] - (0 if alone else span(s.id, w)) for w in s.part}
            for w in s.part:
                first, last = lag(s.id, w) or (0, 0)
                s.queue[w] -= first
                if s.recipe.at == GATHER:
                    s.lag[w] = max(0, last - first)
        for w in wants:
            out.ends[w.id] = over(w.id)
            # (Never sooner than all hands together get through the work.)
            out.eta[w.id] = max(ready(w.id), sum(self.work(steps[sid].recipe, steps[sid].runs) for sid in mine.get(w.id, ())) / self.agents)
        self._starts, self._tails = starts, tails
        self._limits(wants, steps, by, feeds, mine, start, over, ready, span)

    def _limits(self, wants, steps, by, feeds, mine, start, over, ready, span):
        """What all of it waits for, from the last thing back to the first."""
        real, chain, seen = [w.id for w in wants if self.urgency[w.id] >= 0], self.out.limits, set()
        if not real:
            return
        w, sid = max(real, key=over), None
        while (w, sid) not in seen:
            seen.add((w, sid))
            if sid is None:
                if by[w].then:
                    chain.append((w, None, by[w].then))
                befores = [a for a in by[w].after if a in by]
                a = max(befores, key=over, default=None)
                last = max(mine.get(w, ()), key=lambda s: start(s, w) + span(s, w), default=None)
                if a is not None and over(a) >= ready(w):
                    w = a
                elif last:
                    sid = last
                else:
                    break
            else:
                chain.append((w, sid, span(sid, w)))
                fed = max((f for f in feeds.get((sid, w), ()) if f != sid), key=lambda f: start(f, w) + span(f, w), default=None)
                gates = [g for p in self.places(steps[sid].recipe) if not self.machines.get(p) for g in self.givers.get(p, ())]
                g = min(gates, key=over, default=None)
                if g is not None and (fed is None or over(g) >= start(fed, w) + span(fed, w)):
                    w, sid = g, None
                elif fed:
                    sid = fed
                else:
                    break
        chain.reverse()


def last_out(load, begins):
    """When machines that begin at those times are through with a load together."""
    begins, done = sorted(begins), INF
    for i in range(1, len(begins) + 1):
        done = min(done, max(begins[i - 1], (load + sum(begins[:i])) / i))
    return done


def more_machines(plan, planner, kits, most=4, worth=150):
    """Where more machines, their kits made first, would end all of it sooner: {machine: (how many more, seconds saved)}.
    One more has to save `worth` seconds, for it takes hands and things too. `kits` as in Book.kits."""
    out, end = {}, max([e for w, e in plan.ends.items() if planner.urgency[w] >= 0], default=0)
    for name, load in plan.machines.items():
        kit = kits.get(name)
        runs = [(s, w) for s in plan.steps.values() if s.recipe.at == name for w in s.part if planner.urgency[w] >= 0]
        if not kit or not runs:
            continue
        load = sum(max(s.part[w] for w in s.part if planner.urgency[w] >= 0) * s.recipe.ticks / 20 for s in {s.id: s for s, _ in runs}.values())
        begins = [0] * planner.machines.get(name, 0)
        for g in planner.givers.get(name, ()):
            begins += [plan.ends[g]] * next(n for m, n in planner.gives[g].items() if m == name)
        # How long all else could wait for this machine before the end moved.
        slack = max(0, end - max(planner._starts[s.id, w] + planner._tails[s.id, w] for s, w in runs))
        now = last_out(load, begins)
        if not begins or slack > worth or sum(s.runs for s in {s.id: s for s, _ in runs}.values()) <= len(begins):
            continue
        best = (0, 0)
        for n in range(1, most + 1):
            p = Planner(planner.book, {**{m: planner.many(m) for m in planner.coming}, **planner.machines}, planner.agents, planner.banned, planner.pins)
            sub = p.plan([Want("kit", {k: q * n for k, q in kit["needs"].items()})], {})
            if sub.missing:
                break
            waits = [min(plan.ends[g] for g in planner.givers[s.recipe.at]) for s in sub.steps.values() if s.recipe.at in planner.givers and not planner.machines.get(s.recipe.at)]
            there = max([0] + waits) + sub.eta["kit"] + kit["build"]
            saved = now - last_out(load, begins + [there] * (n * kit["gives"]))
            if saved - worth * n > best[1] - worth * best[0]:
                best = (n, saved)
        if best[0]:
            out[name] = (best[0], round(best[1]))
    return out
