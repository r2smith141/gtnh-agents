"""How things are made: recipes as the mod's `recipes` order tells them, a route file's, and what is gathered.

A *kind* is written as everywhere in the mod: "mod:name@meta" (one item), "mod:name" (any meta), "ore:logWood",
several with | between, and here also "fluid:water" (in mB).
"""
import functools, hashlib, json, math, os, queue, random, re, sys, threading, time
from dataclasses import dataclass, field, replace

from .world import Down, patient, read_json

HAND, FURNACE, GATHER, FILL = "hand", "furnace", "gather", "fill"
# Where a casting is poured. One smeltery feeds them, one item at a time.
CASTING = ("casting table", "casting basin")
# What crafts of more than two by two cells are laid out on, as an item and as a thing that stands.
TABLE, BENCH = "minecraft:crafting_table@0", "crafting table"
# What a craft gives back of what it took: the same few buckets go round.
BACK = {"minecraft:water_bucket@0": "minecraft:bucket@0", "minecraft:lava_bucket@0": "minecraft:bucket@0", "minecraft:milk_bucket@0": "minecraft:bucket@0",
        "gregtech:gt.bucket.concrete@0": "minecraft:bucket@0", "dreamcraft:dreamcraft_Concrete_bucket@0": "minecraft:bucket@0",
        "IguanaTweaksTConstruct:clayBucketWater@0": "IguanaTweaksTConstruct:clayBucketFired@0", "dreamcraft:clayBucketConcrete@0": "IguanaTweaksTConstruct:clayBucketFired@0"}
# What is had by holding a thing into water.
WATER = {full: empty for full, empty in BACK.items() if "ucketWater@" in full or "water_bucket@" in full}
# The hand tools by the names the route file has for them.
TOOLS = {"hammer": "HardHammer", "file": "File", "saw": "Saw", "wrench": "Wrench", "screwdriver": "Screwdriver", "wire_cutter": "WireCutter", "knife": "Knife",
         "soft_mallet": "SoftMallet", "mortar": "Mortar"}
# What GregTech files its hand tools under: laid in the grid, worn a little, not used up.
TOOL = re.compile(r"^ore:craftingTool\w+$")
# "ore:plateIron", "ore:toolHeadFileBronze": of a metal that is had by hand and in a furnace.
EARLY = re.compile(r"ore:[a-z]+(?:[A-Z][a-z]+)*?(?:Iron|Copper|Tin|Bronze|Gold|Lead|Silver|Flint|Stone|Wood)\b")
# The mod lists the first so many recipes of a sort, more if asked (one from before 2026-12-25 never does).
FIRST, ALL = 40, 1000
QUICK = 0.07            # seconds: a question that took longer is followed by a pause, so that the agents get their ticks
# What is gathered so quickly (ticks each) is not made of anything else. To ask how, the answers led from cobblestone by way of dyes
# and flowers through half the pack's book: a thousand questions before the first job.
QUICKLY = 200
# What lies in lake beds too, and the heights where it is dug, as scripts/routines/gather.py has them: seen and looked for only there.
WET, DRY = {"minecraft:gravel", "minecraft:clay", "minecraft:sand"}, [62, 255]
IN_BRACKETS = re.compile(r"\[([^\[\]]+)\]")


@dataclass(frozen=True, eq=False)
class Recipe:
    at: str                                     # "hand", "furnace", "gather", "fill", or the machine as `recipes` names it
    out: dict                                   # {item: how many a run, a chance counted in}
    takes: dict = field(default_factory=dict)   # {kind: how many a run}
    tools: tuple = ()                           # kinds that must be there and are not used up
    ticks: float = 0                            # one run
    alt: bool = False                           # only when the others are out of the question
    args: dict = field(default_factory=dict)    # gather: what the routine is told
    batch: int = 64
    spill: float = 0                            # a casting: mB melted for it and not poured
    table: bool = False                         # wants a crafting table
    sorts: tuple = ()                           # one for any sort of a thing: ((the sort, its recipe), ...)
    steam: float = 0                            # litres a run draws out of the boilers
    gate: str = ""                              # what must be had before, counted like a machine: "pick level 3", "nether"
    lying: bool = False                         # for what lies there anyway: nothing is made for it, nor asked how it could be

    @functools.cached_property
    def back(self):
        """{item: how many a run gives back}; what it is for is in `out` alone."""
        back = {}
        for k, n in self.takes.items() if self.at == HAND else ():
            empty = BACK.get(k if "@" in k else k + "@0")
            if empty:
                back[empty] = back.get(empty, 0) + n
        return back

    @functools.cached_property
    def id(self):
        some = lambda d: " + ".join("%g %s" % (n, k) for k, n in sorted(d.items()))
        return "%s: %s < %s" % (self.at, some(self.out), some(self.takes)) if self.takes else "%s: %s" % (self.at, some(self.out))

    @functools.cached_property
    def key(self):
        """Short enough for the board."""
        return "%s:%s" % (self.at[:24], hashlib.sha1(self.id.encode()).hexdigest()[:10])

    def yields(self, kinds, kind):
        return sum(n for item, n in self.out.items() if kinds.match(kind, item))


def pick(level):
    """The gate that a thing wanting this pickaxe is behind. (Level 0 is any pickaxe, a wooden or a new flint one.)"""
    return "pick level %d" % level if level > 0 else ""


# Tools whose number is how often they were used, and how often they can be: whatever its number, each is one.
USES = {"IC2:itemTreetap": 16, "dreamcraft:WoodenBrickForm": 300}


def uses(item):
    """How often it may still be used; None if it is no tool of that sort."""
    id, _, n = item.partition("@")
    return USES[id] - int(n or 0) if id in USES and (n or "0").isdigit() else None


def tidy(kind):
    """One way to write a kind: with its mod, and without "@*". A tool that wears by its number goes without the number: a used one is
    one too. (Taken for new ones only, there were 39 brick forms in the chests, and the next bricks had one more made.)"""
    def one(k):
        k = k.strip()
        if k.startswith("~") or k.startswith(("ore:", "any:", "fluid:")):
            return k
        if ":" not in k:
            k = "minecraft:" + k
        return k[:-2] if k.endswith("@*") else k.split("@")[0] if uses(k) is not None else k
    return "|".join(one(k) for k in kind.split("|"))


@functools.lru_cache(maxsize=None)
def _loose(kind):
    return "|" in kind or kind.startswith(("ore:", "any:", "~")), "@" not in kind


def narrow_first(kinds):
    """One item before any of several, or the loose ask takes what the strict one needs."""
    return sorted(kinds, key=_loose)


def whole(item):
    """A GregTech tool as it was new: worn, it goes by the odd number after its own."""
    m = re.match(r"(gregtech:gt\.metatool\.\d+)@(\d+)$", item)
    return "%s@%d" % (m.group(1), int(m.group(2)) // 2 * 2) if m else item


class Labels(dict):
    """What items are called; `seen` goes up with every one that is new."""
    seen = 0

    def __setitem__(self, item, label):
        self.seen += 1
        super().__setitem__(item, label)

    def setdefault(self, item, label):
        if item not in self:
            self[item] = label
        return self[item]

    def update(self, more):
        for item in more:
            self[item] = more[item]


class Kinds:
    """Which items a kind stands for, as far as the answers seen so far tell it."""

    def __init__(self):
        self.ores, self.labels, self.known, self.of = {}, Labels(), {}, 0
        self.fit = {}           # {ore name: the only items that count for it}

    def only(self, ore, items):
        """Of all that goes by an ore name only these are of use: a dead log makes no planks."""
        if self.fit.get(ore) != items:
            self.fit[ore] = items
            self.ores[ore] = self.ores.get(ore, set()) & items
            self.known.clear()

    def learn(self, ore, item):
        if ore in self.fit and item not in self.fit[ore]:
            return
        if item not in self.ores.setdefault(ore, set()):
            self.ores[ore].add(item)
            self.known.clear()

    def match(self, kind, item):
        if kind == item:
            return True
        if self.of != self.labels.seen:
            self.of = self.labels.seen
            self.known.clear()
        got = self.known.get((kind, item))
        if got is None:
            got = self.known[kind, item] = self._match(kind, item)
        return got

    def _match(self, kind, item):
        for k in kind.split("|"):
            if k == item:
                return True
            if k.startswith(("ore:", "any:")):
                if item in self.ores.get(k, ()):
                    return True
            elif k.startswith("~"):
                if k[1:].lower() in self.labels.get(item, "").lower():
                    return True
            elif "@" not in k and not k.startswith("fluid:") and item.split("@")[0] == k:
                return True
        return False


class Reader:
    """Puts questions to the mod one after another, on a thread of its own, so that nobody has to wait for a long book."""

    def __init__(self, ask, pause=0):
        self.pause = pause      # seconds the server is left alone after each question
        self.ask, self.asked, self.line, self.news = ask, {}, queue.SimpleQueue(), threading.Condition()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while True:
            key, how = self.line.get()
            if how is None:
                return
            begun = time.monotonic()
            try:
                a = how(self.ask)
            except Exception as e:      # (Told to whoever wants the answer.)
                a = e
            took = time.monotonic() - begun
            with self.news:
                self.asked[key] = a
                self.news.notify_all()
            # (A mod from before the index of 2026-12-25 goes through every recipe there is for each question, and the whole server waits
            # meanwhile. Up to a tick and a bit is only the wait for the server's turn.)
            time.sleep(max(self.pause, min(2, 3 * took) if took > QUICK else 0))

    def get(self, key, how, until):
        """The answer, or None if it is not there by then: the question stays in the line."""
        with self.news:
            if key not in self.asked:
                self.asked[key] = None
                self.line.put((key, how))
            while self.asked[key] is None and time.monotonic() < until:
                self.news.wait(max(0.001, until - time.monotonic()))
            if self.asked[key] is None:
                return None
            a = self.asked.pop(key)
        if isinstance(a, Exception):
            raise a
        return a

    def close(self):
        self.line.put((None, None))


class Book:
    """All that is known of how to come by things. `ask(order, **q)` reaches the mod (None: only what is given)."""

    def __init__(self, ask=None, cache=None, fuels=(("minecraft:coal", 0.125), ("ore:logWood", 0.75))):
        self.ask, self.cachef, self.fuels = ask, cache, [(tidy(k), n) for k, n in fuels]
        self.kinds, self.route, self.sources, self.hints = Kinds(), [], [], {}
        self.each = set()       # recipes of the route that stand for one of each sort: planks of every wood
        self.kits = {}          # {machine: {needs, gives, build (seconds)}}: what one more takes
        self.answers, self.known, self.dirty, self.deaf = {}, {}, False, False
        self.unread = set()     # recipes that could not be made out, each told of once
        self.reader, self.until, self.late = None, 0, 0     # `late`: how often an answer was not there in time
        self.pause = 0          # seconds between one question and the next, while a long book is read beside the game
        self.kept_only = False  # what is not kept is not asked for, but left out: a scheduler asks for it already
        self.saved = -math.inf  # when the answers were last written down
        self.stubborn = 0       # how often in a row the mod gave no more than its first recipes
        if cache and os.path.exists(cache):
            # (What was cut short is asked for anew: the mod may tell all of it by now.)
            try:
                self.answers = {k: a for k, a in read_json(cache).items() if not self._cut(k, a)}
            except ValueError:
                # (Half of it, as when the machine went down over it. It is only kept to save time.)
                print("the recipes kept in %s cannot be read: read anew" % cache, file=sys.stderr, flush=True)
        for kind, answer in self.answers.items():
            if not kind.startswith("items\t"):
                self._names(kind.split("\t")[0], answer)

    def hurry(self, seconds):
        """From now on wait so long at most for the mod's answers, all of them together. What is not known by then is left out,
        `late` goes up, and it is asked for meanwhile. The first time, a book kept from before is held against the mod's."""
        if self.ask and not self.reader and not self.kept_only:
            self.reader = Reader(self.ask, self.pause)
            some = [k for k, a in self.answers.items() if not k.startswith("items\t") and "error" not in a and not any(len(v) >= FIRST for v in a.values())]
            some = random.sample(some, min(6, len(some)))
            self.sample = {k: self._sorted(self.answers[k]) for k in some}
            # (What is gathered goes first: whether a recipe is the better way to it is to be known before anybody sets out.)
            for k in [k for r in self.sources for k in r.out if "want" in r.args and r.ticks > QUICKLY and k not in self.answers]:
                self.reader.get(k, lambda ask, k=k: self._recipes(ask, k), 0)
            if some:
                self.reader.line.put(("the sample", lambda ask: [self._sorted(self._recipes(ask, *k.split("\t"))) for k in some]))
        self.until = time.monotonic() + seconds
        if self.reader and isinstance(self.reader.asked.get("the sample"), list):
            now = self.reader.asked.pop("the sample")
            wrong = [k for k, a in zip(self.sample, now) if a != self.sample[k]]
            if wrong:
                # (Another pack's, or another version's.)
                print("the recipes kept in %s are not this server's (%s, for one): read anew" % (self.cachef, wrong[0]), file=sys.stderr, flush=True)
                self.answers, self.known, self.kinds, self.dirty = {}, {}, Kinds(), True

    @staticmethod
    def _sorted(answer):
        """An answer in a form to be compared: the game lists neither the recipes nor what one makes in the same order each time."""
        def flat(v):
            if isinstance(v, list):
                return sorted((flat(x) for x in v), key=lambda x: json.dumps(x, sort_keys=True))
            return {k: flat(x) for k, x in v.items()} if isinstance(v, dict) else v
        return {k: flat(v) for k, v in answer.items() if v}

    def _get(self, key, how):
        """how(ask), or None if there is no time to wait for it."""
        if self.kept_only:
            self.late += 1
            return None
        if not self.reader:
            return how(self.ask)
        a = self.reader.get(key, how, self.until)
        if a is None:
            self.late += 1
        return a

    def close(self):
        self.save(0)
        if self.reader:
            self.reader.close()

    # ---- what is given in files

    def add_source(self, s):
        """{item, what, seconds, batch, tools, tool_level, in, ...}: a thing had by gathering `what`, so many seconds each."""
        item, what = tidy(s["item"]), tidy(s.get("what") or s["item"])
        self.sources = [r for r in self.sources if item not in r.out]
        args = {"what": what}
        if what != item:
            args["want"] = item
        if what.split("@")[0] in WET:
            args["y"] = DRY
        args.update(s.get("args") or {})
        self.sources.append(Recipe(GATHER, {item: 1}, tools=tuple(tidy(t) for t in s.get("tools", ())),
                                   ticks=20 * float(s.get("seconds", 10)), args=args, batch=int(s.get("batch", 32)),
                                   gate=s.get("in") or pick(s.get("tool_level") or 0)))
        self.known.clear()

    def add_recipe(self, r):
        """One of a route file: {out, in, tools, at, ticks, alt, lying}."""
        if tidy(next(iter(r["out"]))) in BACK and "fluid:water" in r.get("in", {}):
            return      # (Filling a bucket: `ways` knows of it.)
        made = self._fuelled(Recipe(r.get("at") or HAND, {o + "@0" if (o := tidy(k)) in USES else o: n for k, n in r["out"].items()}, {tidy(k): n for k, n in r.get("in", {}).items()},
                                           tuple(tidy(t) for t in r.get("tools", ())), r.get("ticks") or 0, bool(r.get("alt")),
                                    table=(r.get("at") or HAND) == HAND and sum(r.get("in", {}).values()) + len(r.get("tools", ())) > 4, steam=r.get("steam") or 0, lying=bool(r.get("lying"))))
        self.route += made
        if r.get("each"):
            self.each.update(m.key for m in made)
        self.known.clear()

    def load_route(self, d):
        ids = {k: tidy(v["id"]) for k, v in d.get("items", {}).items()}
        melts = {}
        for r in d.get("recipes", ()):
            if r.get("at") == "smeltery" and len(r["in"]) == 1:
                (item, n), (metal, mb) = *r["in"].items(), *r["out"].items()
                melts.setdefault(metal, (ids.get(item) or tidy(item), mb / n))
        for k, tool in TOOLS.items():
            if k in ids:
                self.kinds.learn("ore:craftingTool" + tool, ids[k])
        for ore, k in d.get("kinds", {}).items():
            if k in ids:
                self.kinds.learn(ore, ids[k])
        kind = lambda k: ids.get(k) or tidy(k)
        for k, v in d.get("items", {}).items():
            self.kinds.labels[ids[k]] = v.get("name", k)
            for ore in v.get("ores", ()):
                self.kinds.learn(ore if ore.startswith("ore:") else "ore:" + ore, ids[k])
        for r in d.get("recipes", ()):
            if r.get("at") in CASTING:
                self.route += self._cast(Recipe(r["at"], {kind(k): n for k, n in r["out"].items()}, {kind(k): n for k, n in r["in"].items()}, ticks=r.get("ticks") or 0, alt=bool(r.get("alt"))), melts)
                continue
            self.add_recipe(dict(r, out={kind(k): n for k, n in r["out"].items()}, tools=[kind(k) for k in r.get("tools", ())],
                                 **{"in": {kind(k): n for k, n in r.get("in", {}).items()}}))
        for name, m in d.get("machines", {}).items():
            if m.get("kit"):
                self.kits[name] = {"needs": {kind(k): n for k, n in m["kit"].items()}, "gives": m.get("gives", 1), "build": 60 * m.get("build", 5)}
        for g in d.get("gather", ()):
            self.hints[kind(g["item"])] = g.get("hint", "")
            if g.get("by") in ("quest", "craft"):
                continue        # (No routine for those: a planner sees to it, and reads the hint.)
            self.add_source(dict(g, item=kind(g["item"]), tools=[kind(g["tool"])] if g.get("tool") else ()))
        return kind

    def _fuelled(self, r):
        # (A furnace burns something too. Each fuel is a way of its own, or charcoal could never be the first fuel.)
        if r.at != FURNACE:
            return [r]
        return [Recipe(r.at, r.out, {**r.takes, k: r.takes.get(k, 0) + n}, r.tools, r.ticks or 200, r.alt, lying=r.lying) for k, n in self.fuels]

    @staticmethod
    def _cast(r, melts):
        """A casting, with what is melted for it in the metal's place: {metal: (item, mB one gives)}. None if nothing melts to it."""
        metal, mb = next(((k, n) for k, n in r.takes.items() if k.startswith("fluid:")), (None, 0))
        if metal not in melts:
            return []
        item, each = melts[metal]
        cast = next((k for k in r.takes if k != metal), None)
        count = math.ceil(mb / each - 1e-9)
        # (How long a thing takes to melt is a guess: 20 s.)
        return [Recipe(r.at, r.out, {item: count, **({cast: 1} if cast else {})}, r.tools, r.ticks + 400 * count, r.alt,
                       {"metal": item, "count": count, "mb": mb, "into": r.at, **({"cast": cast or r.tools[0]} if cast or r.tools else {})},
                       spill=count * each - mb)]

    # ---- what the mod says

    def ways(self, kind, machines=()):
        """Every way known to come by a kind. The route's word goes before the recipe book's."""
        key = (kind, tuple(sorted(machines)))
        if key in self.known:
            return self.known[key]
        ways, late = [], self.late
        self.members(kind)
        for s in self.sources:
            item = next(iter(s.out))
            self.members(item)
            if item == kind or self.kinds.match(kind, item):
                ways.append(s)
            elif "@" in kind and "|" not in kind and self.kinds.match(item, kind) and "want" not in s.args:
                # (Logs of any sort can be gathered: so can one sort.)
                # Whoever may take none but oak walks past the others: three times as long (16 to 22 s a log against 4 to 7,
                # measured in the game).
                ways.append(Recipe(GATHER, {kind: 1}, tools=s.tools, ticks=3 * s.ticks, args={**s.args, "what": kind}, batch=s.batch, gate=s.gate))
        ways += [Recipe(FILL, {full: 1}, {empty: 1}) for full, empty in WATER.items() if kind in (full, full.split("@")[0])]
        # (A liquid is in no chest to be counted, so only what is there for the taking counts as a way to one.)
        routed = [r for r in self.route if not r.lying and r.yields(self.kinds, kind) and not kind.startswith("fluid:")]
        ways += self._sorts(kind, routed) if self.ask and any(r.key in self.each for r in routed) else routed
        if not routed and self.ask and not kind.startswith("fluid:") and not any(r.at == GATHER and r.ticks <= QUICKLY for r in ways):
            ways += self._asked(kind, machines)
        ways = self._any(kind, ways) + ways
        if self.late == late:
            self.known[key] = ways
        return ways

    def lying(self, kind):
        """The route's ways to use up what lies there anyway. (They are none of `ways`: what goes into them would be looked up in the
        book, and what that is made of. Nine ores' dusts took the live world's scheduler minutes, and it made dust out of minecarts.)"""
        return [r for r in self.route if r.lying and r.yields(self.kinds, kind)]

    def _sorts(self, kind, routed):
        """The route says that any log makes planks. Which logs do, and planks of which sort, the pack's own recipes say. (Till they are
        read there is no way: whoever is sent to make oak planks of dead logs comes back with nothing.)"""
        late, out = self.late, [r for r in routed if r.key not in self.each]
        known = self._asked(kind, ())
        if self.late > late:
            return out
        ways = self._any(kind, known)
        for r in routed:
            if r.key in self.each:
                same = [replace(w, alt=r.alt) for w in ways if w.at == r.at and set(w.tools) == set(r.tools) and set(w.takes) == set(r.takes)]
                out += same or [r]
                if same and not r.alt and kind.startswith("ore:"):
                    self.kinds.only(next(iter(r.takes)), {k for w in same for k, _ in w.sorts})
        return out

    def _any(self, kind, ways):
        """Where each sort of a thing that is gathered has a recipe of its own (planks of every wood), one recipe for any
        sort goes before them: {any log} makes {any plank}. It is carried out as whichever of its `sorts` there is stuff for."""
        out = []
        for source in self.sources:
            any_, sisters = next(iter(source.out)), {}
            for r in ways:
                for k in r.takes if r.at in (HAND, FURNACE) else ():
                    if k != any_ and "@" in k and self.kinds.match(any_, k):
                        rest = tuple(sorted((o, n) for o, n in r.takes.items() if o != k))
                        sisters.setdefault((r.at, r.takes[k], r.tools, r.yields(self.kinds, kind), rest), []).append((k, r))
            for (at, n, tools, made, rest), those in sisters.items():
                if len({k for k, _ in those}) > 1 and any_ not in dict(rest):
                    one = {next(iter(r.out)) for _, r in those}
                    r = those[0][1]
                    out.append(Recipe(at, {one.pop() if len(one) == 1 else kind: made}, {any_: n, **dict(rest)}, tools, r.ticks, table=r.table, sorts=tuple(those)))
        return out

    def members(self, kind):
        """Learn which items go by "ore:..." or "any:...". False if that cannot be told (and so not be counted)."""
        ok = True
        for k in kind.split("|"):
            if k.startswith(("ore:", "any:")):
                key = "items\t" + k
                if key not in self.answers and self.ask and not self.deaf:
                    a = self._get(key, lambda ask, k=k: ask("items", what=k, limit=2000))
                    if a is None:
                        pass
                    elif a.get("ok"):
                        self.answers[key], self.dirty = {"items": a["items"]}, True
                    else:
                        # (A mod from before `items` took "what".)
                        self.deaf = True
                for i in self.answers.get(key, {}).get("items", ()):
                    if "kind" in i:
                        self.kinds.learn(k, i["kind"])
                        self.kinds.labels.setdefault(i["kind"], i["label"])
                ok = ok and bool(self.kinds.ores.get(k))
        return ok

    def _asked(self, kind, machines):
        answer = self._answer(kind)
        if kind.startswith("ore:craftingTool") and len(answer.get("crafting", ())) > FIRST:
            # (A hammer of every metal, bismutite first. To look all of them up takes minutes: those that take the plainest things.)
            answer = {**answer, "crafting": sorted(answer["crafting"], key=self._strange)[:FIRST]}
        out = list(self._read(kind, answer))
        if any("more" in m for m in answer.get("machines", ())):
            # (Too many to list: those of the machines there are, asked for by name.)
            for m in machines:
                # (What only goes by a machine's name here, no recipe is filed under.)
                if m not in (HAND, FURNACE, FILL, BENCH) and not m.startswith("pick level "):
                    out += [r for r in self._read(kind, self._answer(kind, m)) if r.at == m]
        seen, ways = set(), []
        for r in out:
            if r.id not in seen and r.yields(self.kinds, kind):
                seen.add(r.id)
                ways.append(r)
        return ways

    def _strange(self, r):
        """How many of a craft's things are neither the plain game's, nor of a metal had early, nor gathered or made by the route."""
        home = [item for r in (*self.sources, *self.route) for item in r.out]
        plain = lambda item: item.startswith("minecraft:") or any(self.kinds.match(k, item) for k in home)
        return sum(not (TOOL.match(cell.split(" ")[0]) or EARLY.match(cell) or any(plain(item) for item in IN_BRACKETS.findall(cell))) for cell in {c for c in r.get("takes", ()) if c})

    def _answer(self, kind, machine=None):
        key = kind + ("\t" + machine if machine else "")
        if key not in self.answers:
            a = self._get(key, lambda ask: self._recipes(ask, kind, machine))
            if a is None:
                return {}
            self.answers[key] = a
            self.dirty = True
            self._names(kind, a)
        return self.answers[key]

    @staticmethod
    def _cut(key, answer):
        """Which lists of an answer may go on. (Food can be made in hundreds of ways, one as good as another. Of the machines
        those that stand are asked for one by one.)"""
        if key.startswith(("any:", "items\t")):
            return []
        return [k for k in (("machines",) if "\t" in key else ("crafting", "furnace")) if len([r for r in answer.get(k, ()) if "more" not in r]) == FIRST]

    def _recipes(self, ask, kind, machine=None):
        """What the mod says makes a thing. It lists only the first recipes: where some were cut, all are asked for."""
        def put(limit):
            a = ask("recipes", what=kind, limit=limit, **({"machine": machine} if machine else {}))
            if a.get("code"):
                raise Down("recipes %s: %s" % (kind, a.get("error")))
            # (No such thing: that is an answer, and stays one.)
            return {k: a[k] for k in ("crafting", "furnace", "machines") if k in a} if a.get("ok") else {"error": a.get("error")}

        first = put(FIRST)
        cut = self._cut(kind + ("\t" + machine if machine else ""), first)
        if not cut or self.stubborn > 2:
            return first
        more = put(ALL)
        if all(len(more.get(k, ())) <= len(first[k]) for k in cut):
            self.stubborn += 1
            if self.stubborn > 2:
                print("the mod gives no more than %d recipes for a thing: ways to some (%s) may be missing" % (FIRST, kind), file=sys.stderr, flush=True)
            return first
        self.stubborn = 0
        return {**first, **{k: more[k] for k in cut if k in more}}

    def save(self, every=60):
        """(A long book is megabytes: while it is being read it is not written down after each round.)"""
        if self.cachef and self.dirty and not self.kept_only and time.monotonic() - self.saved >= every:
            self.saved = time.monotonic()
            tmp = "%s.%d" % (self.cachef, os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.answers, f)
            try:
                patient(lambda: os.replace(tmp, self.cachef))
            except PermissionError:
                return      # (Somebody has it open all the while: it is written after the next round.)
            self.dirty = False

    def _names(self, kind, answer):
        """Learn from an answer which items go by an ore name: those it says are made for it, and those cells name."""
        def made(r):
            self._made(kind, r["makes"])
            for cell in r.get("takes", ()):
                if cell:
                    self._cell(cell)

        def machine(r):
            made = [self._words(w) for w in r.get("makes", ())]
            # (Which of several outputs goes by the name is not said.)
            if len(made) == 1:
                self.kinds.learn(kind, made[0][0])

        for r in answer.get("crafting", []) + answer.get("furnace", []):
            self._try(kind, made, r)
        if "|" not in kind and kind.startswith("ore:"):
            for r in answer.get("machines", ()):
                self._try(kind, machine, r)

    def _try(self, kind, how, r):
        """how(r); None and a warning if the recipe cannot be made out. One that is odd must not stop all the others."""
        try:
            return how(r)
        except (LookupError, TypeError, ValueError, AttributeError) as e:
            words = json.dumps(r, default=str)
            if words not in self.unread:
                self.unread.add(words)
                print("a recipe for %s was left out, it could not be read (%s: %s): %s" % (kind, type(e).__name__, e, words[:300]), file=sys.stderr, flush=True)

    def _made(self, kind, st):
        item = "%s@%s" % (st["id"], st["meta"])
        if st.get("label"):
            self.kinds.labels.setdefault(item, st["label"])
        if kind.startswith("ore:") and "|" not in kind:
            self.kinds.learn(kind, item)
        return item

    def _label(self, words):
        """The ids in the words; and what the last of them is called is remembered."""
        ids = IN_BRACKETS.findall(words)
        if ids:
            m = re.search(r"(?:^|\()(?:\d+ )?([^()]*) \[%s\]" % re.escape(ids[-1]), words)
            if m:
                self.kinds.labels.setdefault(ids[-1], m.group(1))
        return ids

    def _cell(self, words):
        """"ore:plateIron (Iron Plate [gregtech:gt.metaitem.01@17032] or 3 more)", "Oak Wood [minecraft:log@0]"."""
        ids = self._label(words)
        item = ids[-1] if ids else None
        m = re.match(r"(ore:\S+) \(", words)
        if m:
            if item and "@" in item:
                self.kinds.learn(m.group(1), item)
            return m.group(1)
        return item

    def _words(self, w):
        """"3 Iron Ingot [minecraft:iron_ingot@0] (25% of the time)" or "144 mB molten.iron": (kind, how many)."""
        # (Some liquids go by names with spaces: "1000 mB formic acid". An item always has its id in brackets.)
        m = re.match(r"(\d+) mB ([^\[\]]+)$", w)
        if m:
            return "fluid:" + m.group(2), int(m.group(1))
        ids = self._label(w)
        n = re.match(r"(\d+) ", w)
        chance = re.search(r"\((\d+)% of the time\)$", w)
        if w.endswith("(not used up)"):
            return ids[-1], 0
        return ids[-1], (int(n.group(1)) if n else 1) * (int(chance.group(1)) / 100 if chance else 1)

    def _read(self, kind, answer):
        for sort, how in (("crafting", self._crafted), ("furnace", self._smelted), ("machines", self._machined)):
            for r in answer.get(sort, ()):
                yield from self._try(kind, functools.partial(how, kind), r) or ()

    def _crafted(self, kind, r):
        takes, tools = {}, []
        for cell in r.get("takes", ()):
            k = self._cell(cell) if cell else None
            if k is None:
                continue
            if TOOL.match(k):
                if k not in tools:
                    tools.append(k)
            else:
                takes[k] = takes.get(k, 0) + 1
        return [Recipe(HAND, {self._made(kind, r["makes"]): r["makes"]["count"]}, takes, tuple(tools), table=bool(r.get("table")))]

    def _smelted(self, kind, r):
        of = self._label(r["of"])[-1]
        return self._fuelled(Recipe(FURNACE, {self._made(kind, r["makes"]): r["makes"]["count"]}, {of: 1}, ticks=200))

    def _machined(self, kind, r):
        if "more" in r:
            return []
        out, takes, tools = {}, {}, []
        for w in r.get("makes", ()):
            k, n = self._words(w)
            if n > 0:
                out[k] = out.get(k, 0) + n
        for w in r.get("takes", ()):
            k, n = self._words(w)
            if n:
                takes[k] = takes.get(k, 0) + n
            else:
                tools.append(k)
        made = Recipe(r["machine"], out, takes, tuple(tools), r.get("ticks", 0))
        if r["machine"] in CASTING:
            # (The mod says in words what melts to the metal, if one thing does.)
            m = re.search(r"; 1 [^;]*\[([^\[\]]+)\] melts to (\d+) mB", r.get("note") or "")
            return self._cast(made, {k: (m.group(1), int(m.group(2))) for k in takes if k.startswith("fluid:")} if m else {})
        return [made] if out else []
