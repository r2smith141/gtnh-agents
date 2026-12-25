"""How things are made: recipes as the mod's `recipes` order tells them, a route file's, and what is gathered.

A *kind* is written as everywhere in the mod: "mod:name@meta" (one item), "mod:name" (any meta), "ore:logWood",
several with | between, and here also "fluid:water" (in mB).
"""
import hashlib, json, math, os, re
from dataclasses import dataclass, field

from .world import Down

HAND, FURNACE, GATHER, FILL = "hand", "furnace", "gather", "fill"
# Where a casting is poured. One smeltery feeds them, one item at a time.
CASTING = ("casting table", "casting basin")
# What a craft gives back of what it took: the same few buckets go round.
BACK = {"minecraft:water_bucket@0": "minecraft:bucket@0", "minecraft:lava_bucket@0": "minecraft:bucket@0", "minecraft:milk_bucket@0": "minecraft:bucket@0",
        "gregtech:gt.bucket.concrete@0": "minecraft:bucket@0"}
# The hand tools by the names the route file has for them.
TOOLS = {"hammer": "HardHammer", "file": "File", "saw": "Saw", "wrench": "Wrench", "screwdriver": "Screwdriver", "wire_cutter": "WireCutter", "knife": "Knife",
         "soft_mallet": "SoftMallet", "mortar": "Mortar"}
# What GregTech files its hand tools under: laid in the grid, worn a little, not used up.
TOOL = re.compile(r"^ore:craftingTool\w+$")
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

    @property
    def back(self):
        """{item: how many a run gives back}; what it is for is in `out` alone."""
        back = {}
        for k, n in self.takes.items() if self.at == HAND else ():
            empty = BACK.get(k if "@" in k else k + "@0")
            if empty:
                back[empty] = back.get(empty, 0) + n
        return back

    @property
    def id(self):
        some = lambda d: " + ".join("%g %s" % (n, k) for k, n in sorted(d.items()))
        return "%s: %s < %s" % (self.at, some(self.out), some(self.takes)) if self.takes else "%s: %s" % (self.at, some(self.out))

    @property
    def key(self):
        """Short enough for the board."""
        return "%s:%s" % (self.at[:24], hashlib.sha1(self.id.encode()).hexdigest()[:10])

    def yields(self, kinds, kind):
        return sum(n for item, n in self.out.items() if kinds.match(kind, item))


def tidy(kind):
    """One way to write a kind: with its mod, and without "@*"."""
    def one(k):
        k = k.strip()
        if k.startswith("~") or k.startswith(("ore:", "any:", "fluid:")):
            return k
        if ":" not in k:
            k = "minecraft:" + k
        return k[:-2] if k.endswith("@*") else k
    return "|".join(one(k) for k in kind.split("|"))


def narrow_first(kinds):
    """One item before any of several, or the loose ask takes what the strict one needs."""
    return sorted(kinds, key=lambda k: ("|" in k or k.startswith(("ore:", "any:", "~")), "@" not in k))


def whole(item):
    """A GregTech tool as it was new: worn, it goes by the odd number after its own."""
    m = re.match(r"(gregtech:gt\.metatool\.\d+)@(\d+)$", item)
    return "%s@%d" % (m.group(1), int(m.group(2)) // 2 * 2) if m else item


class Kinds:
    """Which items a kind stands for, as far as the answers seen so far tell it."""

    def __init__(self):
        self.ores, self.labels = {}, {}

    def learn(self, ore, item):
        self.ores.setdefault(ore, set()).add(item)

    def match(self, kind, item):
        if kind == item:
            return True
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


class Book:
    """All that is known of how to come by things. `ask(order, **q)` reaches the mod (None: only what is given)."""

    def __init__(self, ask=None, cache=None, fuels=(("minecraft:coal", 0.125), ("ore:logWood", 0.75))):
        self.ask, self.cachef, self.fuels = ask, cache, [(tidy(k), n) for k, n in fuels]
        self.kinds, self.route, self.sources, self.hints = Kinds(), [], [], {}
        self.answers, self.known, self.dirty, self.deaf = {}, {}, False, False
        if cache and os.path.exists(cache):
            with open(cache, encoding="utf-8") as f:
                self.answers = json.load(f)
        for kind, answer in self.answers.items():
            if not kind.startswith("items\t"):
                self._names(kind.split("\t")[0], answer)

    # ---- what is given in files

    def add_source(self, s):
        """{item, what, seconds, batch, tools, ...}: a thing had by gathering `what`, so many seconds each."""
        item, what = tidy(s["item"]), tidy(s.get("what") or s["item"])
        self.sources = [r for r in self.sources if item not in r.out]
        args = {"what": what}
        if what != item:
            args["want"] = item
        args.update(s.get("args") or {})
        self.sources.append(Recipe(GATHER, {item: 1}, tools=tuple(tidy(t) for t in s.get("tools", ())),
                                   ticks=20 * float(s.get("seconds", 10)), args=args, batch=int(s.get("batch", 32))))
        self.known.clear()

    def add_recipe(self, r):
        """One of a route file: {out, in, tools, at, ticks, alt}."""
        if tidy(next(iter(r["out"]))) in BACK and "fluid:water" in r.get("in", {}):
            return      # (Filling a bucket: `ways` knows of it.)
        self.route += self._fuelled(Recipe(r.get("at") or HAND, {tidy(k): n for k, n in r["out"].items()}, {tidy(k): n for k, n in r.get("in", {}).items()},
                                           tuple(tidy(t) for t in r.get("tools", ())), r.get("ticks") or 0, bool(r.get("alt"))))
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
        return [Recipe(r.at, r.out, {**r.takes, k: r.takes.get(k, 0) + n}, r.tools, r.ticks or 200, r.alt) for k, n in self.fuels]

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
        ways = []
        self.members(kind)
        for s in self.sources:
            item = next(iter(s.out))
            self.members(item)
            if item == kind or self.kinds.match(kind, item):
                ways.append(s)
            elif "@" in kind and "|" not in kind and self.kinds.match(item, kind) and "want" not in s.args:
                # (Logs of any sort can be gathered: so can one sort.)
                ways.append(Recipe(GATHER, {kind: 1}, tools=s.tools, ticks=s.ticks, args={**s.args, "what": kind}, batch=s.batch))
        if kind.startswith("minecraft:water_bucket"):
            ways.append(Recipe(FILL, {"minecraft:water_bucket@0": 1}, {"minecraft:bucket@0": 1}))
        # (A liquid is in no chest to be counted, so only what is there for the taking counts as a way to one.)
        routed = [r for r in self.route if r.yields(self.kinds, kind) and not kind.startswith("fluid:")]
        ways += routed
        if not routed and self.ask and not kind.startswith("fluid:"):
            ways += self._asked(kind, machines)
        self.known[key] = ways
        return ways

    def members(self, kind):
        """Learn which items go by "ore:..." or "any:...". False if that cannot be told (and so not be counted)."""
        ok = True
        for k in kind.split("|"):
            if k.startswith(("ore:", "any:")):
                key = "items\t" + k
                if key not in self.answers and self.ask and not self.deaf:
                    a = self.ask("items", what=k, limit=2000)
                    if a.get("ok"):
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
        out = list(self._read(kind, answer))
        if any("more" in m for m in answer.get("machines", ())):
            # (Too many to list: those of the machines there are, asked for by name.)
            for m in machines:
                if m not in (HAND, FURNACE):
                    out += [r for r in self._read(kind, self._answer(kind, m)) if r.at == m]
        seen, ways = set(), []
        for r in out:
            if r.id not in seen and r.yields(self.kinds, kind):
                seen.add(r.id)
                ways.append(r)
        return ways

    def _answer(self, kind, machine=None):
        key = kind + ("\t" + machine if machine else "")
        if key not in self.answers:
            a = self.ask("recipes", what=kind, limit=40, **({"machine": machine} if machine else {}))
            if a.get("code"):
                raise Down("recipes %s: %s" % (kind, a.get("error")))
            if not a.get("ok"):
                # (No such thing: that is an answer, and stays one.)
                a = {"error": a.get("error")}
            self.answers[key] = {k: a[k] for k in ("crafting", "furnace", "machines", "error") if k in a}
            self.dirty = True
            self._names(kind, self.answers[key])
        return self.answers[key]

    def save(self):
        if self.cachef and self.dirty:
            tmp = "%s.%d" % (self.cachef, os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.answers, f)
            os.replace(tmp, self.cachef)
            self.dirty = False

    def _names(self, kind, answer):
        """Learn from an answer which items go by an ore name: those it says are made for it, and those cells name."""
        for r in answer.get("crafting", []) + answer.get("furnace", []):
            self._made(kind, r["makes"])
            for cell in r.get("takes", ()):
                if cell:
                    self._cell(cell)
        if "|" not in kind and kind.startswith("ore:"):
            for r in answer.get("machines", ()):
                made = [self._words(w) for w in r.get("makes", ())]
                # (Which of several outputs goes by the name is not said.)
                if len(made) == 1:
                    self.kinds.learn(kind, made[0][0])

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
        m = re.match(r"(\d+) mB (\S+)$", w)
        if m:
            return "fluid:" + m.group(2), int(m.group(1))
        ids = self._label(w)
        n = re.match(r"(\d+) ", w)
        chance = re.search(r"\((\d+)% of the time\)$", w)
        if w.endswith("(not used up)"):
            return ids[-1], 0
        return ids[-1], (int(n.group(1)) if n else 1) * (int(chance.group(1)) / 100 if chance else 1)

    def _read(self, kind, answer):
        for r in answer.get("crafting", ()):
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
            yield Recipe(HAND, {self._made(kind, r["makes"]): r["makes"]["count"]}, takes, tuple(tools))
        for r in answer.get("furnace", ()):
            of = self._label(r["of"])[-1]
            yield from self._fuelled(Recipe(FURNACE, {self._made(kind, r["makes"]): r["makes"]["count"]}, {of: 1}, ticks=200))
        for r in answer.get("machines", ()):
            if "more" in r:
                continue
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
                yield from self._cast(made, {k: (m.group(1), int(m.group(2))) for k in takes if k.startswith("fluid:")} if m else {})
            elif out:
                yield made
