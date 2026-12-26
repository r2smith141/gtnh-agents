"""The scheduler: looks at the stock and the board, plans, posts the steps that can be begun and gives them to free bodies.

Nothing is remembered here that matters. What is wanted, what is being done and how often it was tried stand on the
board, so a scheduler may be stopped, started again, or run twice. Each round plans afresh from what is so now.
"""
import contextlib, json, math, re, time, traceback
from collections import Counter, defaultdict
from dataclasses import replace

from .book import BENCH, CASTING, FILL, FURNACE, GATHER, HAND, Book, USES, narrow_first, pick, tidy, uses, whole
from .plan import IDLE, Planner, WEARS, Want, more_machines
from .world import Down

GOING = ("open", "taken", "blocked")
# Failures worth another go as they are (scripts/INTERFACE.md); the others go to the team at once.
# (Who stood still is as a rule in a bad place himself: the next one goes from elsewhere.)
AGAIN = {"still", "missing", "unreachable", "tool", "full", "died", "hungry", "time", "busy"}
TRIES = 3
KEPT, SLOW = 1000, 20   # so many answers of the recipe book kept from last time are most of it; a round of so many seconds is told of in the log
SOME = re.compile(r"\b(\d+) of \d+ .* were done after")    # what `collect` says when not all of it was there
PATIENCE = 600          # seconds till what failed so often is tried once more; each time so much later, up to half an hour
FORGET = 1800           # seconds after which old failures of a step count no more
STOCK = "stock "        # who wants what idle hands lay in: this and the kind
PICK = "TConstruct:pickaxe"
MINES = PICK, "TConstruct:hammer"   # what ore is broken with: a hatchet or a shovel has a level too, and it says nothing of ore
STATION = "tool station"
BOILER = 5              # litres of steam a tick that are counted on: a small coal boiler makes 6 when hot
TANK = 32000            # litres of steam that a bronze machine holds (GregTech counts 16000, each of them two litres)
APART = 24              # furnaces farther from each other are lit and emptied by themselves (the mod looks 16 blocks about it)
WALK = 2.3              # blocks a second, pauses for doors and trees and all (1.6 to 3.1 were measured)
SOON = 8                # seconds of walking that are not worth waiting for anybody
HEADINGS = ("north", "east", "south", "west", "northeast", "southeast", "southwest", "northwest")
TALL, GROVE, MAPS, MOST = 5, 8, 8, 24         # a log so high over the ground is got from it; so many of them at a spot are worth the way; so many maps of the ground are asked for in a round, and so many while no such spot is known
LEFT = re.compile(r"^no more .* has been seen within \d+ blocks that could be got")     # (The mod's: what is left there hangs in the air, or no way goes to it.)
NOTHING = re.compile(r"^nothing new of .* at (-?\d+) (-?\d+) (-?\d+), it was")     # (gtnh/body.py says so of who looked busy and got none)
DRY = 1200              # for so many seconds nobody is sent where that was, if there is any elsewhere
GOOD = 2                # a pickaxe of that level is too good for stone
COBBLE, BEGIN = "minecraft:cobblestone@0", 16       # so much of it is enough for new pickaxes of flint
UNDER = 6               # so far under the chests stone is dug, no deeper
WIDE = 64               # as far as `gather` looks about its place, unless told
NARROW = 8              # nobody is sent nearer than that to a stretch that is kept away from: about a place so near there is no room to look
NEARBY, DEEP = 48, 16   # who is kept by the base goes so far from it at most, and so far under it
RISKY = ("scout", "stair", "tunnel", "level_pick", "tidy")     # what he does not do at all: far off, below ground or up in the trees
RUBBER = "IC2:blockRubWood"
WOOD = "ore:logWood"      # any wood at all, and rubber wood by its name in the ore dictionary
CROWD, SPOT = 3, 16         # so many at most gather within so many blocks of each other: more dig the ground from under each other
UNDERGROUND = ("stair", "tunnel", "vein")
KEEN = 64                   # with fewer uses left in his pickaxe none of the idle is sent below ground of the scheduler's own accord
FOOD = "any:food"
LATER = -1000           # the urgency of what is not to begin yet: done only by hands with nothing better to do
CHEST = "minecraft:chest@0"
SMALL = 54              # slots of a store that is no more than a chest or two
FIRST = {"minecraft:flint@0": 2, "ore:logWood": 7}      # what a new chest there takes, with its share of the first crafting table: 4 logs and 4 planks at 2 a log
WHILE = 300             # seconds that others keep out of the way of whoever puts the first chests up
ENOUGH, AFAR = 8, 600   # so many blocks in sight are a find worth a plan (or all that is needed, if less), and so many blocks from the base at most
GROWS = re.compile(r"garden|crop|flower|sapling|bush|berr|reed|cactus|pumpkin|melon|mushroom|cotton|flax|web$", re.I)    # what stands singly: one of it is a find
CLIMB = 8               # dirt or cobblestone left with everybody while trees are to be felled: to climb with
FULLY = 60              # seconds till somebody who found the chests full tries to put his things away again
BLAST = "primitiveblastfurnace"


def data(job):
    return job.get("data") or {}


def why(job):
    """(kind, words) of a blocked job's note, which the runner writes as "kind: why"."""
    kind, _, words = (job.get("note") or "").partition(": ")
    return (kind, words) if words and " " not in kind else ("other", job.get("note") or "")


def names(job):
    """The things a job's `what` names: scouts may be told of several."""
    what = (job.get("args") or {}).get("what")
    return [what] if isinstance(what, str) else [k for k in what if isinstance(k, str)] if isinstance(what, (list, tuple)) else []


def unsought(job, off):
    """Whether it is a scout of the scheduler's own for what a planner wants looked for no more."""
    return job.get("routine") == "scout" and bool(data(job).get("for") and names(job)) and {tidy(k) for k in names(job)} <= set(off)


def wet(hit):
    """Whether a block of rubber wood has a spot with resin in it: by its number, the side it is on. Tapped, that is six more."""
    return hit.get("blockMeta", hit.get("meta")) in (2, 3, 4, 5)


def tree(block):
    """Whether a block to gather is the wood of trees."""
    return any(k.split(":")[-1].startswith("log") for k in block.split("|"))


def raw(want):
    """Whether what is wanted is raw ore, which only a vein gives: small ore gives crushed ore or dust."""
    return str(want).startswith("gregtech:gt.metaitem.03@")


def went(job):
    """Which way a scout was sent and how far, as `searched` keeps it. (512 is the routine's own.)"""
    return "%s %d" % (job["args"].get("heading") or "about", job["args"].get("far") or 512)


# How many blocks a plain tool breaks; its number says how many it has broken.
LASTS = {"wooden": 59, "stone": 131, "iron": 250, "golden": 32, "diamond": 1561}
KEPT = 10               # uses the mod's `gather` leaves in a tool, to get home with
WORN, MEND = 14, 30     # with so few left nobody is sent out with it; with so few it is mended when its owner is free
# What `flint_tools` finds done already in the chests, and what it is made of; `pickaxe` and so on: one a tool, else one for all.
PLANK, BLANK, CUT = "ore:plankWood", "TConstruct:blankPattern", "TConstruct:woodPattern@"
PARTS = {"pickaxe": (("TConstruct:pickaxeHead@3", "minecraft:flint"), ("TConstruct:binding@0", PLANK)), "shovel": (("TConstruct:shovelHead@3", "minecraft:flint"),),
         "hatchet": (("TConstruct:hatchetHead@3", "minecraft:flint"),)}
CUTS = {"pickaxe": (2, 9), "shovel": (3,), "hatchet": (4,)}
TABLES = {"Tool Station": "tool station", "Part Builder": "part builder", "Stencil Table": "stencil table"}    # as the game calls them, and as a route's `once` does
PIECES = {"Flint": "minecraft:flint", "Bronze": "ore:ingotBronze", "Iron": "ore:ingotIron"}      # what mends a tool, by the first word of its name


def short(r):
    """Litres of steam that a run draws beyond what one boiler makes meanwhile."""
    return max(0, r.steam - BOILER * r.ticks)


# What a burning one gives a second (the pack's Pollution.cfg), and what a chunk by itself takes for good without smog. By
# GregTech's rule, not measured: brain/route/smog.py plays it.
SMOKE = {FURNACE: 20, "cokeoven": 10, BLAST: 200}
BOILERS, SMOG = 20, 520


def left(item, tool=None):
    """How many more blocks a tool breaks, as far as its number or what the mod says of it (`tool`) tells; without end if they do not."""
    m = re.match(r"minecraft:(\w+)_(?:pickaxe|shovel|axe)@(\d+)$", item)
    if m and m.group(1) in LASTS:
        return LASTS[m.group(1)] - int(m.group(2))
    if (n := uses(item)) is not None:
        # (Not blocks, but clicks or crafts. With an eighth left or less it is as good as worn out.)
        return n if n > USES[item.split("@")[0]] // 8 else 0
    if tool and "TotalDurability" in tool:
        return 0 if tool.get("Broken") else tool["TotalDurability"] - tool.get("Damage", 0)
    return math.inf


WALLED = re.compile(r"even breaking through \((\d+) cells looked at\)")
AFLOAT = "in the water of a field"      # what a body says (gtnh/body.py) that finds no way to the bank
FILLERS, TRIP = 2, 12       # so many go for water at once, with so many buckets at most (a full one takes a slot of its own)
SHORT = 60                  # seconds that a craft for the stock, or the loading of an oven, is let end before a goal calls him off
HOLDS = 300             # seconds that what was last seen in a chest still counts, once it is not known any more
LOT = 180               # seconds that a lot in the furnaces takes at most
LAPSE = 600             # seconds that a reserved one may stand about before he is given back
FEW, REST = 12, 300         # so few cells to look at: he is shut in himself, whatever he was sent for; seconds that he is left out then
NOROOM = "there was no room"
STAY = {"craft", "smelt", "collect", "machine", "cast"}     # routines that keep a body where the job is
FULL = object()             # (no place for one more)


class Beside(list):
    """A place beside a full one, where nobody has yet told of any: there may be none."""


class Pool(Counter):
    """Things that are there now, by item, asked for by kind."""

    def __init__(self, kinds, *a):
        super().__init__(*a)
        self.kinds = kinds

    def have(self, kind):
        return sum(n for item, n in self.items() if n > 0 and self.kinds.match(kind, item))

    def take(self, kind, n):
        for item in sorted((i for i, c in self.items() if c > 0 and self.kinds.match(kind, i)), key=lambda i: -self[i]):
            got = min(n, self[item])
            self[item] -= got
            n -= got
            if n <= 0:
                return True
        return n <= 0

    def fits(self, takes):
        """Whether all of it is there at once: a log is not both the thing smelted and the fuel."""
        left = Pool(self.kinds, self)
        return all([left.take(k, takes[k]) for k in narrow_first(takes)])


class Seen:
    """What one look at the server told."""


class Scheduler:
    def __init__(self, mod, world, runner=None, ahead=8, clock=time.time, log=print):
        """`runner` None: bodies are only written on the board (`who`), for whoever carries the jobs out."""
        self.mod, self.world, self.runner, self.ahead, self.clock, self.log = mod, world, runner, ahead, clock, log
        self.lit, self.dark = {}, {}    # {chest: (what it held, its free slots)}; {chest nobody has looked into: (since when, looks sent, the last)}
        self.gave = {}          # {step that let a fuller one go first to the furnaces: since when}
        self.begun, self.lately = {}, {}    # {gather job under way: since when}; {step: (seconds, pieces) of its last jobs}
        self.stood = {}         # {who is reserved and at nothing: (since when, where)}
        self.pace, self.held = 20, False
        self.book, self.told, self.fetched, self.noted = None, None, set(), {}
        self.prio, self.weighed, self.called, self.drew = {}, 0, set(), set()
        self.tidied = 0
        self.shut, self.asked = {}, False   # {who cannot get away from where he stands: [how often in a row, when last]}; whether the board was asked who that was
        self.odd = set()            # {(a job that nothing could be made of, what was said of it)}
        self.crammed = -math.inf    # when it was last said that the board is full
        self.unlevelled = None      # since when nobody has had a pickaxe of level 1, though there was one
        self.waited = {}            # {(a job for the first chests, its try): since when others keep out of its way}
        self.mended = {}            # {who: when he was last sent to mend his tool}
        self.lone = set()           # those that stand low, but one or two by themselves
        self.groves = set()         # the logs lately seen that stand low, a good few together
        self.lands = {}             # {a square of the map: (when, {(x, z): the ground's top block there})}
        self.sap = set()            # (rubber wood with resin in it, when last looked up)
        self.gum = {}               # {what is gathered: [where rubber wood stands that is none for it, when last looked up]}
        self.spots = {}             # {what is gathered: (when it was looked up, places where it was seen, whether there is more than was told)}
        self.short, self.lost = {}, set()    # {what is gathered: how many all want}, and the goals without a way, by the last plan
        self.dry = {}               # {what is gathered: [(when, a place where somebody got no more of it)]}
        self.barren = {}            # {what is gathered: [(when, a place beside a full one that had none)]}
        self.pause = 0              # seconds between one question for a recipe and the next
        self.aside = False          # this one only looks (`plan`, `limits`), beside another that runs: recipes are read out of its book, never asked for
        self.spans = {}             # {what a round does: the seconds it took}
        self.deep = None            # how many goals deep, one after another, the recipes are known so far; None: all of them
        self.patience = None        # seconds a round waits for recipes that are not known yet; None: till all are

    # ------------------------------------------------------------------------------------------ the board

    def jobs(self):
        return self.need("jobs")["jobs"]

    def need(self, order, **q):
        a = self.mod(order, **q)
        if not a.get("ok"):
            raise Down("%s: %s" % (order, a.get("error")))
        return a

    def post(self, **q):
        """Put a job on the board or change one; None if it is no longer as `expect` says."""
        a = self.mod("job", **q)
        if not a.get("ok"):
            if a.get("kind") == "expect":
                return None
            raise Down("job: %s" % a.get("error"))
        if q.get("data") and not a["job"].get("data"):
            # (Or it would not know its own jobs again, and post them anew every round.)
            self.mod("job", id=a["job"]["id"], status="dropped", note="the mod keeps no data with a job")
            raise Down("the mod is older than the scripts' interface: its board keeps no data with a job")
        return a["job"]

    def add(self, **q):
        """Put a job of the scheduler's own on the board; None if there is no room on it. (The round goes on: what is there can be
        handed out all the same, and makes room.)"""
        try:
            return self.post(**q)
        except Down as e:
            if "the board holds" not in str(e):
                raise
            if self.clock() - self.crammed > 600:
                self.crammed = self.clock()
                self.log("the board is full: what waits on it has to be done or dropped before more is posted")
            return None

    @contextlib.contextmanager
    def by_itself(self, j):
        """What goes wrong over one job is that job's trouble: it is blocked with the error, and the round goes on with the others."""
        try:
            yield
        except Down:
            raise
        except Exception as e:
            note = ("bug: the scheduler cannot make anything of it: %r" % e)[:300]
            if (j["id"], note) not in self.odd:
                self.odd.add((j["id"], note))
                traceback.print_exc()
                self.log("%s is left out: %r" % (j["id"], e))
            if (j["status"], j.get("note")) != ("blocked", note):
                self.post(id=j["id"], status="blocked", expect=j["status"], note=note)

    def ticks(self):
        """(The game's tick, how many run in a second now.) What a furnace takes is counted in these: time may be warped."""
        a = self.mod("time")
        if a.get("ok"):
            self.held = a.get("now") == "held"
            return a["tick"], a.get("ticksPerSecond") or 20
        if a.get("code") != 404:
            raise Down("time: %s" % a.get("error"))
        # (A mod from before `time`: its ticks run by the clock.)
        return self.clock() * 20, 20

    # ------------------------------------------------------------------------------------------ one round

    def tick(self):
        """Look, plan and hand out once. Answers with the plan."""
        self.spans, begun = {}, time.perf_counter()
        try:
            return self._tick()
        finally:
            if (took := time.perf_counter() - begun) > SLOW:
                self.log("this round took %.0f s: %s" % (took, ", ".join("%s %.0f" % x for x in self.spans.items())))
            # (Whatever broke off, what was read of the recipe book is kept.)
            if self.book:
                self.book.save()

    def _tick(self):
        self.ticks()
        if self.held:
            # (A planner has stopped time to think. A job posted now would let it go on.)
            return None
        with self.world.lock():
            self.timed("settling", self.settle, self.jobs())
        seen = self.timed("looking", self.look)
        if seen is None:
            return None
        plan = self.timed("planning", self.think, seen)
        with self.world.lock():
            if self.mark(self.jobs()) != seen.mark:
                # (Somebody was quicker: once more, with the door shut.)
                seen = self.timed("looking", self.look)
                if seen is None:
                    return None
                plan = self.timed("planning", self.think, seen)
            self.timed("handing out", self.act, seen, plan)
        return plan

    def timed(self, what, f, *a):
        begun = time.perf_counter()
        try:
            return f(*a)
        finally:
            self.spans[what] = self.spans.get(what, 0) + time.perf_counter() - begun

    @staticmethod
    def mark(jobs):
        return frozenset((j["id"], j["status"]) for j in jobs if j["status"] in GOING)

    def rules(self):
        """scheduler.json as it is now, and the book that goes with it."""
        c = self.world.config()
        told = json.dumps([c["gather"], c["routes"], c["kits"], c.get("fuels")])
        if told != self.told:
            if self.book:
                self.book.close()
            book = Book(self.mod, "%s/recipes.json" % self.world.dir, **({"fuels": c["fuels"]} if c.get("fuels") else {}))
            book.kept_only, book.pause = self.aside, self.pause
            for g in c["gather"]:
                book.add_source(g)
            for path in c["routes"]:
                with open(path, encoding="utf-8") as f:
                    book.load_route(json.load(f))
            book.kits.update({k: {"gives": 1, "build": 300, **v} for k, v in c["kits"].items()})
            self.book, self.told, self.deep = book, told, 0
        return c

    def look(self):
        s = Seen()
        s.config = self.rules()
        if self.patience is not None:
            self.book.hurry(self.patience)
        if not s.config["base"]:
            raise Down("nobody has said where the base is: scheduler base X Y Z")
        s.jobs = self.jobs()
        s.mark = self.mark(s.jobs)
        bodies = [a for a in self.need("agents")["agents"] if a.get("alive", True)]
        s.now = self.clock()
        s.tick, self.pace = self.ticks()
        if not bodies:
            return None
        store = self.need("store", name=bodies[0]["name"], near=s.config["base"], radius=s.config["radius"])
        self.unopened(s, store)
        self.good_picks(s, bodies, store["holds"])
        s.chest = Pool(self.book.kinds)
        s.spent = set()             # tools all but worn out, with their numbers
        s.lasts = {None: {}}        # {who has it (None: the chests): {tool: the blocks it still breaks}}
        for item, n in store["holds"].items():
            if whole(item) in s.good:
                if left(item) > WORN:
                    continue
                del s.good[whole(item)]
            # (A tool all but worn out is none: whoever took it came back with half of what he was sent for.)
            if left(item) > (WORN if uses(item) is None else 0):
                s.chest[whole(item)] += n
                s.lasts[None][whole(item)] = left(item)
            else:
                s.spent.add(whole(item))
        s.room = store.get("freeSlots")     # (None: a mod that does not say)
        # The slots kept free: from what is laid in for the stock, from what is not the most pressing, from what is. (Less of
        # them where there is but a chest or two, or nothing would be brought there at all.)
        size = (s.room or 0) + sum(math.ceil(n / 64) for n in s.chest.values())
        s.size, s.slots = size, s.room      # (`room` will count what is promised too; `slots` is what is free now)
        s.spare = min(max(27, 2 * len(bodies)), size // 3), min(27, size // 5), min(9, size // 9)
        s.owns, s.worn = {}, {}     # all he has, for whether he needs one more; {who: the names of his tools that want mending}
        s.picks = {}                # {who: the level of the best pickaxe he has, worn or not}: what would be lost with him
        s.carried, s.tools, s.level, s.pos = {}, {}, {}, {a["name"]: a["pos"] for a in bodies if a.get("pos")}
        for a in bodies:
            s.carried[a["name"]], s.tools[a["name"]], s.owns[a["name"]] = (Pool(self.book.kinds) for _ in range(3))
            s.lasts[a["name"]] = {}
            for st in a.get("inventory") or ():
                if st.get("slot", 0) < 100:
                    item, tool = whole("%s@%s" % (st["id"], st["meta"])), st.get("tool")
                    s.owns[a["name"]][item] += st["count"]
                    if tool and left(item, tool) <= MEND:
                        s.worn.setdefault(a["name"], []).append(st.get("label") or "")
                    if tool and st["id"] in MINES and not tool.get("Broken"):
                        s.picks[a["name"]] = max(s.picks.get(a["name"], 0), int(tool.get("HarvestLevel") or 0))
                    if left(item, tool) <= (WORN if uses(item) is None else 0):
                        s.spent.add(item)
                        continue
                    s.lasts[a["name"]][item] = left(item, tool)
                    if tool and st["id"] in MINES:
                        s.level[a["name"]] = max(s.level.get(a["name"], 0), int(tool.get("HarvestLevel") or 0))
                    (s.tools if tool else s.carried)[a["name"]][item] += st["count"]
        busy = {j.get("who") for j in s.jobs if j["status"] == "taken"}
        # (The runner sends the idle out of the way: they walk, and are free all the same. It is asked who is.)
        idle = [a for a in bodies if a["name"] not in busy and (self.runner or not a.get("task"))]
        free = self.runner.free() if self.runner and idle else None
        if free is not None:
            idle = [a for a in idle if a["name"] in free]
        if s.config["reserved"] and (free is not None or not idle):
            self.lapse(s, idle)
        s.free = [a["name"] for a in idle if a["name"] not in s.config["reserved"]]
        # (Two failures in a row for being shut in: one more try now and then.)
        s.free = [n for n in s.free if self.shut.get(n, [0])[0] < 2 or s.now - self.shut[n][1] > REST]
        s.bodies = [a["name"] for a in bodies if a["name"] not in s.config["reserved"]]
        # Who is kept by the base: those named so, and who alone has the best pickaxe there is. (Three times within minutes the one
        # with the iron pickaxe was sent far off for what anybody can do. With him it would have been gone for good.)
        s.homely, best = set(s.config["home"]), max((s.picks.get(b, 0) for b in s.bodies), default=0)
        if best and len(s.bodies) > 3 and len(only := [b for b in s.bodies if s.picks.get(b, 0) == best]) == 1:
            s.homely |= set(only)
        if s.good and not s.chest.have(PICK) and not any(s.tools[b].have(PICK) for b in s.bodies) and s.chest.have(COBBLE) < BEGIN:
            # (There is no other, and new ones are made with stone: too good or not, it is that or none for good.)
            for item in s.good:
                s.chest[item] += store["holds"].get(item, 1)
                s.lasts[None][item] = left(item)
            s.good = {}
        s.machines, s.places = self.machines(s, bodies[0]["name"])
        # (One in the chests counts: whoever is first to be asked for such a level fetches it, see good_pick.)
        for level in range(1, 1 + max((*s.level.values(), *s.good.values()), default=0)):
            s.machines[pick(level)] = sum(s.level.get(b, 0) >= level for b in s.bodies) + sum(n >= level for n in s.good.values())
        s.banks = banks(s.places.get(FURNACE) or [], s.machines.get(FURNACE, 0), s.config["base"])
        self.running(s)
        s.tied, s.given = {}, []
        s.kept, s.news = self.posts(s)
        self.tie(s)
        return s

    # ---- somebody always there

    def posts(self, s):
        """([(a place, the chunks of the blast furnaces that somebody there keeps going)], what the director is to know of it). A
        machine stands still while its chunk is not loaded, and the server loads those about a body: so many each way as `stay` was
        told, five at a view-distance of 6. The places told, or the base; what lies too far from them is given a place too."""
        reach, base, blast = s.config["reach"], s.config["base"], {chunk(p) for p in s.places.get(BLAST, ())}
        near = lambda c: {b for b in blast if apart(c, b) <= reach}
        way = lambda c: (math.dist(c, chunk(base)), c)
        about = {(x + a, z + b) for x, z in blast for a in range(-reach, reach + 1) for b in range(-reach, reach + 1)}
        told = [chunk((x, 0, z)) for x, z in s.config["stay"]]
        at = [c for c in told or [chunk(base)] if near(c)]
        left = blast - {b for c in at for b in near(c)}
        # (If nobody has said where, one place for all is better than two.)
        if left and not told and (one := [c for c in about if near(c) == blast]):
            at, left = [min(one, key=way)], set()
        while left:
            at.append(min(about, key=lambda c: (-len(near(c) & left), way(c))))
            left -= near(at[-1])
        news = ["Somebody stays at %d %d now: blast furnaces there are too far from %s" % (16 * x + 8, 16 * z + 8, "where `stay` keeps somebody" if told else "the base") for x, z in at if (x, z) not in (told or [chunk(base)])]
        # (With few hands every one is worth more than that.)
        most = (len(s.bodies) - 1) // 4 if s.pos else 0
        at = sorted(at, key=lambda c: -len(near(c)))
        if s.pos and (still := blast - {b for c in at[:most] for b in near(c)}):
            news.append("%d agents are too few to keep blast furnaces going in %d chunks: %s" % (len(s.bodies), len(still), "; ".join("%d %d" % (16 * x + 8, 16 * z + 8) for x, z in sorted(still))))
        if (lost := s.machines.get(BLAST, 0) - len(s.places.get(BLAST, ()))) > 0:
            news.append("Nobody has said where %d of the blast furnaces are, so nobody sees to it that they go on" % lost)
        # (He goes to the middle of the chunk where one step to the side would be too far.)
        place = lambda c: base if c == chunk(base) and all(apart(c, b) < reach for b in near(c)) else [16 * c[0] + 8, base[1], 16 * c[1] + 8]
        return [(place(c), near(c)) for c in at[:most]], news

    def tell(self, s):
        """The director hears once of each change of where somebody stays that nobody asked for."""
        key = "; ".join(s.news)[:300]
        for j in s.jobs:
            if "somebody stays" in data(j) and j["status"] in GOING and j.get("note") != key:
                self.post(id=j["id"], status="dropped", note="no longer so")
        if key and key != s.config["told"]:
            self.log(key)
            if not self.add(goal="Know where somebody stays for the blast furnaces, then drop this", team="director", status="blocked", note=key, data={"somebody stays": True}):
                return
        if key != s.config["told"]:
            self.world.change(lambda c: c.update(told=key))

    def stays(self, s, j, held):
        """Whether whoever does a job stays where he keeps those chunks loaded."""
        a = j.get("args") or {}
        place = a.get("at") or a.get("furnaces") or a.get("from") or a.get("store") or j.get("at") or s.config["base"]
        return (j.get("routine") in STAY or (data(j).get("step") or "").startswith(("stow ", "stay ", "good pick "))) and self.keeps(s, place, held)

    @staticmethod
    def keeps(s, place, held):
        return isinstance(place, list) and len(place) == 3 and all(apart(chunk(place), c) <= s.config["reach"] for c in held)

    def tie(self, s):
        """Where nobody else stays, one of the free bodies there is `tied`: he gets only work that keeps him there, till another has come."""
        s.free += [b for b in s.tied if b not in s.free]
        s.tied, s.bare = {}, []
        for place, held in s.kept:
            there = lambda b: b in s.pos and self.keeps(s, s.pos[b], held)
            if any(j["status"] == "taken" and there(j.get("who")) and self.stays(s, j, held) for j in (*s.jobs, *s.given)):
                continue
            if body := next((b for b in s.tied if there(b)), None):
                s.tied[body] = s.tied[body] | held
                continue
            free = [b for b in s.free if there(b)]
            if not free:
                s.bare.append((place, held))
                continue
            # (The one the others can spare best: the lowest pickaxe.)
            body = min(free, key=lambda b: s.level.get(b, 0))
            s.free.remove(body)
            s.tied[body] = held

    def guard(self, s):
        """Nobody is where somebody always has to be: one goes there."""
        for place, _ in s.bare:
            key = "stay %d %d" % (place[0], place[2])
            if any(data(j).get("step") == key and j["status"] in ("taken", "blocked") for j in s.jobs):
                continue
            old = s.left.pop(key, None)
            q = dict(goal="Be at %d %d, so that the blast furnaces about it go on" % (place[0], place[2]), routine="rounds", team="production", at=place,
                     args={"orders": [{"order": "goto", "to": [place[0], place[2]], "range": 6}]}, data={"step": key, "tries": s.tried.get(key, 0), "takes": {}, "makes": {}})
            j = self.post(id=old[0]["id"], expect="open", **q) if old else self.add(**q)
            if j:
                self.assign(s, j)

    def lapse(self, s, idle):
        """Who was reserved and has done nothing for ten minutes is given back. (Ten of sixteen stood about so, most of them forgotten.)
        Not one below ground: he would be sent off from wherever he was left. `reserve` said again counts from then on."""
        was, self.stood = self.stood, {}
        for a in idle:
            n, pos = a["name"], a.get("pos")
            if n not in s.config["reserved"]:
                continue
            since, at = was.get(n, (s.now, pos))
            if pos and at and math.dist(pos, at) > 1:
                since = s.now       # (Somebody walks him about, order by order.)
            since = max(since, s.config["since"].get(n, 0))
            self.stood[n] = since, pos
            if s.now - since < LAPSE or not pos or not self.outdoors(a):
                continue
            def back(c):
                if c.get("since", {}).get(n, 0) <= since:
                    c.update(reserved=[b for b in c["reserved"] if b != n])
            self.world.change(back)
            s.config = self.world.config()
            if n not in s.config["reserved"]:
                self.log("%s was reserved and did nothing for %d minutes: free again" % (n, (s.now - since) // 60))
                del self.stood[n]

    def outdoors(self, a):
        """Whether he stands on top of the ground, as far as is known: no more than a few blocks under what is about him."""
        if a.get("dimension", 0):
            return False
        x, y, z = (math.floor(v) for v in a["pos"])
        g = self.mod("ground", name=a["name"], at=[x, z], radius=2)
        if not g.get("ok"):
            return False
        cells = [c for row in g["rows"] for c in row]
        # (What is marked as water, a chest or built on has no figure of its own.)
        tops = [g["low"] + int(c, 36) for c in cells if c.isalnum()] or [g["low"]] * (set(cells) != {"?"})
        return 2 * cells.count("?") < len(cells) and 2 * sum(t > y + 2 for t in tops) < len(tops)

    def unopened(self, s, store):
        """Chests that no agent has looked into, as far as the mod knows. It forgets what one holds when anybody else has been at it, or
        a chest was put beside it: eleven dust in such a one counted as missing, and what they were kept for stopped. Somebody
        looks into it, and for so long what was last known of it holds."""
        s.unlit, was, now = [], self.dark, {}
        for e in store.get("each") or ():
            at = tuple(e["at"])
            if e.get("seen", True):
                self.lit[at] = e.get("holds") or {}, e.get("free") or 0
                continue
            now[at] = since, looks, last = was.get(at, (s.now, 0, 0))
            # (One that somebody has open just now is known again as he shuts it. One that does not open is tried less and less often.)
            if s.now - since >= 20 and s.now - last >= 60 * 5 ** looks:
                s.unlit.append(at)
            if at in self.lit and s.now - since < HOLDS:
                for k, n in self.lit[at][0].items():
                    store["holds"][k] = store["holds"].get(k, 0) + n
                if store.get("freeSlots") is not None:
                    store["freeSlots"] += self.lit[at][1]
        self.dark = now

    def look_into(self, s):
        if not s.unlit or not s.free or any(data(j).get("look") and j["status"] in GOING for j in s.jobs):
            return
        j = self.add(goal="Look into %d chests that nobody has opened yet, as far as is known" % len(s.unlit), routine="rounds", team="production", at=list(s.unlit[0]),
                     args={"orders": [{"order": "store", "near": s.config["base"], "radius": s.config["radius"], "look": "new"}]}, data={"look": True, "may_fail": True, "urgency": 9})
        if j:
            for at in s.unlit:
                since, looks, _ = self.dark[at]
                self.dark[at] = since, min(looks + 1, 4), s.now
            self.assign(s, j)

    def good_picks(self, s, bodies, holds):
        """The pickaxes in the chests that break more than copper and iron ore, {item: level}: left there by whoever is sent for stone,
        who took the only iron one. The mod does not tell the level of what lies in a chest, so it is kept in mind from when somebody
        carried it, by its number, which changes only with its wear. (Another pickaxe of that number stays there too.)"""
        old, now = self.world.config()["good"], {}
        for a in bodies:
            for st in a.get("inventory") or ():
                if st["id"] in MINES and (level := int((st.get("tool") or {}).get("HarvestLevel") or 0)) >= GOOD:
                    now[whole("%s@%s" % (st["id"], st["meta"]))] = level
        there = {whole(i) for i, n in holds.items() if n > 0}
        s.good = {i: n for i, n in {**old, **now}.items() if i in there}
        # (One that is neither carried nor in a chest just now may be on its way into one: forgotten only when its number is another.)
        kept = {**s.good, **now} if now else {**old, **s.good}
        if kept != old:
            self.world.change(lambda c: c.update(good=kept))

    def good_pick(self, s, level):
        """Nobody carries a pickaxe of this level, and one lies in the chests: one of the free ones goes and takes it for his own."""
        fit = sorted((n, item) for item, n in s.good.items() if n >= level)
        key = "good pick %d" % level
        if not fit or not (s.free or s.tied) or any(b in s.bodies and n >= level for b, n in s.level.items()):
            return
        if any((data(j).get("step") or "").startswith("good pick") and j["status"] in ("taken", "blocked") for j in s.jobs + s.given):
            return
        old = s.left.pop(key, None)
        q = dict(goal="Take the pickaxe of level %d out of the chests, for what only it can dig" % fit[0][0], routine="rounds", team="production", at=s.config["base"],
                 args={"orders": [{"order": "fetch", "what": fit[0][1], "count": 1, "near": s.config["base"]}]}, data={"step": key, "tries": s.tried.get(key, 0), "takes": {}, "makes": {}})
        j = self.post(id=old[0]["id"], expect="open", **q) if old else self.add(**q)
        if j:
            self.assign(s, j, [b for b in (*s.free, *s.tied) if not s.tools[b].have(PICK)] or None)

    def machines(self, s, body):
        """{machine: how many stand}, {machine: their places}: as told, and the furnaces and labelled ones `base` shows."""
        count, places, listed = {}, {}, s.config["machines"]
        # (Furnaces are found, and those that are named are so besides: one named must not hide the others. Only a `--count`
        # says that there are so many and no more.)
        found = not listed.get(FURNACE, {}).get("count")
        for name, m in listed.items():
            places[name] = list(m.get("at") or [])
            count[name] = m.get("count") or len(places[name])
        labels = {m["label"]: name for name, m in listed.items() if m.get("label")}
        # (A crafting table that stands serves everybody; else one is carried there from the chests.)
        labels.setdefault("Crafting Table", BENCH)
        s.tables = {name for name in TABLES.values() if places.get(name) or count.get(name)}
        places.setdefault(BENCH, [])
        count.setdefault(BENCH, 0)
        if found or labels:
            for site in self.need("base", name=body, near=s.config["base"], radius=max(8, s.config["radius"])).get("built", ()):
                if found:
                    at = places.setdefault(FURNACE, [])
                    at += [p for p in site.get("furnaces") or () if p not in at]
                s.tables |= {TABLES[label] for label in site.get("stations") or () if label in TABLES}
                for label, st in (site.get("stations") or {}).items():
                    if label in labels:
                        places[labels[label]] += [p for p in st["at"] if p not in places[labels[label]]]
                        count[labels[label]] = max(count[labels[label]], st["count"])
            if found:
                count[FURNACE] = len(places.get(FURNACE, ()))
        return {k: n for k, n in count.items() if n}, places

    def paces(self, s):
        """{gather job: the seconds that a piece really takes}, where that is much slower than was told: by what the others at the same
        have and what the last ones brought. Not by his own standing about, or whoever is stuck would never be over his time.
        (Iron that came in at 30 an hour was told to take 4 s. All were long over their time, others were sent for the same again and
        again, and 400 to 800 came where 145 were wanted.)"""
        at, by = defaultdict(list), {j["id"]: j for j in s.jobs}
        for j in s.jobs:
            d = data(j)
            if j.get("routine") == "gather" and j["status"] == "taken" and d.get("secs") and j.get("who") in s.carried:
                n = sum(d["makes"].values())
                at[d["step"]].append((j["id"], d["secs"] / n, s.now - j["updated"] / 1000, min(n, sum(s.carried[j["who"]].have(k) for k in d["makes"]))))
                self.begun[j["id"]] = j["updated"] / 1000
        for id, since in list(self.begun.items()):
            if id not in by or by[id]["status"] != "taken":
                del self.begun[id]
                if id in by and by[id]["status"] == "done":
                    d = data(by[id])
                    self.lately[d["step"]] = (self.lately.get(d["step"], []) + [(by[id]["updated"] / 1000 - since, sum(d["makes"].values()))])[-4:]
        out = {}
        for step, all_ in at.items():
            for id, told, *_ in all_:
                past = [(secs, n) for other, _, secs, n in all_ if other != id] + self.lately.get(step, [])
                secs, n = (sum(p[i] for p in past) for i in (0, 1))
                if n and secs / n > 3 * told:
                    out[id] = secs / n
        return out

    def manned(self, s, j):
        """(the machine, its place) that somebody was sent to by hand. (Iron sands were in the macerator by such a job, and gypsum
        was brought to it: "nothing went in".)"""
        a = j.get("args") or {}
        at = a.get("furnaces" if j["routine"] == "smelt" else "at")
        if j["routine"] in ("machine", "cast", "smelt") and isinstance(at, (list, tuple)):
            return next(((name, p) for name, all_ in s.places.items() for p in all_ if list(p) == list(at)), None)

    def running(self, s):
        """What the jobs under way have taken and will bring; which machines they hold."""
        s.idly, helped = Counter(), set()
        s.coming, s.begun, s.spoken, s.held, s.using, s.used = Counter(), Counter(), Counter(), Pool(self.book.kinds), Counter(), []
        paces = self.paces(s)
        for j in s.jobs:
            with self.by_itself(j):
                d = data(j)
                cooking = d.get("phase") == "load" and j["status"] == "done" and not d.get("next")
                own = j["status"] == "taken" and j.get("routine") and d.get("needs")
                if j["status"] == "taken" and j.get("routine") and "step" not in d and not d.get("machine") and (at := self.manned(s, j)):
                    s.using[at[0]] += 1
                    s.used.append(at)
                if s.room is not None and j["status"] == "taken" and j.get("routine") == "more_chests" and s.now - j["updated"] / 1000 < 180 and d.get("tries", 0) < TRIES:
                    # (They stand before anybody is back who sets out now. But not on the word of one who has failed again and again.)
                    s.room += 27 * (j["args"].get("count") or 1)
                if not (own or j["status"] == "taken" and "step" in d or cooking or d.get("phase") == "collect" and j["status"] in GOING):
                    continue
                # (What nobody can get out of a machine is not counted on; the machine is taken all the same.)
                # (Nor what nobody has got out in so many tries.)
                makes = {} if j["status"] == "blocked" or d.get("phase") == "collect" and d.get("tries", 0) >= TRIES else d.get("makes") or {}
                secs = max(d.get("secs") or 0, paces.get(j["id"], 0) * sum(makes.values()))
                over = s.now - j["updated"] / 1000 - secs if s.free and secs and j["status"] == "taken" else 0
                if over > 30 + secs or over > 15 and IDLE not in d["step"] and d["step"] not in helped:
                    # (He is over his time, and hands are free: only what he has already is counted on, and another goes too. The same
                    # few stones took 15 s or 100 in the game, by where one happened to dig. One of a step gets help soon, the
                    # others, and who came to help, only when they are long over.)
                    helped.add(d["step"])
                    mine = s.carried.get(j.get("who"), Pool(self.book.kinds))
                    makes = {k: min(n, mine.have(k)) for k, n in makes.items()}
                (s.idly if IDLE in (d.get("step") or "") else s.coming).update(makes)
                if s.room is not None and j["status"] == "taken":
                    s.room -= self.slots(s, d.get("makes") or {})
                if d.get("machine"):
                    s.using[d["machine"]] += 1
                    s.used.append((d["machine"], d.get("at")))
                if j["status"] == "taken" and (d.get("step") or "").replace(IDLE, "").startswith(FILL + ":"):
                    s.using[FILL] += 1
                who = j.get("who")
                if j["status"] != "taken" or who not in s.carried:
                    continue
                mine, takes = s.carried[who], {tidy(k): n for k, n in d["needs"].items()} if own else d.get("takes") or {}
                if any(mine.have(k) for k in takes):
                    self.fetched.add(j["id"])
                elif j["id"] not in self.fetched and s.now - j["updated"] / 1000 < 120:
                    # (Not fetched yet: still in the chests, and spoken for.)
                    for k in narrow_first(takes):
                        s.chest.take(k, takes[k])
                for k in d.get("tools") or ():
                    # (One borrowed is out of the chest while the job lasts; till it is, it is spoken for.)
                    # (One that wears by its number is the very one he was told of: else the next was sent for the same.)
                    if j.get("routine") == "machine" and k in (j["args"].get("tools") or ()) and not mine.have(k) and (j["id"] in self.fetched or not s.chest.have(k)):
                        # (A mould that lies in the machine comes back: no other need be made meanwhile, and no other in the chests is his.)
                        s.coming[k] += 1
                    elif not (mine.have(k) or s.tools[who].have(k)):
                        s.spoken[k] += s.chest.have(k) >= 1
                        s.chest.take(next((i for i in d.get("lent") or () if s.chest[i] > 0 and self.book.kinds.match(k, i)), k), 1)
                for item in list(mine):
                    if any(self.book.kinds.match(k, item) for k in (*takes, *(d.get("makes") or {}))):
                        del mine[item]

    # ------------------------------------------------------------------------------------------ thinking

    def wishes(self, s):
        """What the teams want of the stock: goals, and jobs of theirs that need things. [(job, the jobs and milestones it
        still waits for, whether it is not its time yet)]"""
        going = {j["id"]: j["id"] for j in s.jobs if j["status"] in GOING}
        names = {data(j)["milestone"]: j["id"] for j in s.jobs if data(j).get("milestone") and j["status"] in GOING}
        # (One that was dropped is not over: what comes after it waits till it is put up again.)
        over = {data(j).get("milestone") for j in s.jobs if j["status"] == "done"} | set(s.config["reached"])
        out = []
        for j in s.jobs:
            d = data(j)
            if j["status"] not in GOING or "step" in d or not (d.get("needs") or d.get("lay") or d.get("gives") or d.get("keep") or j.get("routine")):
                continue
            if j.get("routine") and j["status"] != "open" and not d.get("gives") or unsought(j, s.config["unsought"]):
                continue
            # (A milestone may be named before its team has put it on the board. A job that the board has forgotten is over.)
            waits = [going.get(a) or names.get(a) or a for a in d.get("after") or () if a in going or a in names or a not in over and not re.match(r"j\d+$", a)]
            out.append((j, waits, d.get("ready", 0) > s.tick))
        return sorted(out, key=lambda w: w[0].get("created", 0))

    def think(self, s):
        stock, tools = Counter(s.chest), Counter()
        for name in s.bodies:
            stock.update(s.carried[name])
            tools.update(s.tools[name])
        stock.update(s.coming)
        # (A way is blocked for all while a job of it is stuck, but not if another has done the same since: then it was that
        # one's place or hands, not the way.)
        way, done = lambda j: data(j)["step"].replace(IDLE, ""), {}
        for j in s.jobs:
            if j["status"] == "done" and "step" in data(j):
                done[way(j)] = max(done.get(way(j), 0), j["updated"])
        banned = {way(j) for j in s.jobs if j["status"] == "blocked" and "step" in data(j) and done.get(way(j), 0) <= j["updated"]}
        banned |= self.blind(s)
        s.parts, s.owed = Pool(self.book.kinds, s.chest), {}
        every, s.wishes, wants = self.wishes(s), [], []
        for wish in every:
            j, waits, early = wish
            with self.by_itself(j):
                d = data(j)
                # (What a body is busy with needs no more things; but others wait for what it will leave standing.)
                needs = {} if j.get("routine") and j["status"] == "taken" else self.needs(s, j)
                wants.append(Want(j["id"], needs, d.get("urgency", 0) + (LATER if early else 0), d.get("then", 0) + 0, bool(d.get("lay")), tuple(waits), dict(d.get("gives") or {})))
                s.wishes.append(wish)
        # (What cannot be counted would be gathered for ever. And nobody lays in what there is no room for.)
        s.cramped = s.room is not None and s.room < s.spare[0]
        levels = {} if s.cramped else {tidy(k): n * math.ceil(len(s.bodies) / 8) for k, n in s.config["levels"].items() if self.book.members(tidy(k))}
        s.planner = Planner(self.book, s.machines, len(s.bodies), banned, s.config["pins"], prio=self.prio)
        # (Each level by itself: with no way to one, the others are laid in all the same.)
        idle = [Want(STOCK + k, {k: n}, 2 * LATER, idle=True) for k, n in levels.items()]
        # (A pickaxe is flint mended again and again, and its owner digs nothing till it is.)
        flint = tidy(PIECES["Flint"])
        if worn := sum(any(name.startswith("Flint") for name in names) for names in s.worn.values()):
            idle = [w for w in idle if flint not in w.needs]
            wants.append(Want(STOCK + flint, {flint: 2 * worn}, 1))
        plan = s.planner.plan(wants + idle, stock, tools, s.idly) if self.patience is None or self.deep is None else self.nearest(s, wants, idle, stock, tools, banned)
        # (Only whose turn comes first hangs on it: without it the first round takes them as they come.)
        self.prio = {w: p - s.planner.urgency[w] * Planner.URGENT for w, p in plan.prio.items()}
        return plan

    def blind(self, s):
        """The ways to gather what nobody has seen any of: where one step found no such block, none that digs the same block will."""
        dug, lost = {}, {}
        for j in s.jobs:
            if j.get("routine") == "gather" and "step" in data(j) and (what := names(j)):
                if j["status"] == "done":
                    dug[what[0]] = max(dug.get(what[0], 0), j["updated"])
                elif j["status"] == "blocked" and why(j)[0] == "unseen":
                    lost[what[0]] = max(lost.get(what[0], 0), j["updated"])
        blocks = {k for what, when in lost.items() if dug.get(what, 0) <= when for k in what.split("|")}
        return {r.key for r in self.book.sources if blocks and blocks >= set(r.args["what"].split("|"))}

    def needs(self, s, j):
        """What a job still needs. What a first try has done is not to be done again: tables that stand by now, parts that lie in the
        chests already, the tool that he who was at it carries."""
        if j["id"] not in s.owed:
            d, a = data(j), j.get("args") or {}
            left = {tidy(k): n + 0 for k, n in (d.get("needs") or {}).items()}
            key = lambda kind: next((k for k in left if k in (kind, kind + "@0")), kind)
            for table, takes in (d.get("once") or {}).items():
                for k, n in takes.items() if table in s.tables else ():
                    left[key(tidy(k))] = left.get(key(tidy(k)), 0) - n
            if j.get("routine") == "flint_tools":
                what = a.get("what") or "pickaxe"
                tools = {what: a.get("count") or 1} if isinstance(what, str) else what
                there = [(part, of, n) for t, n in tools.items() for part, of in PARTS.get(t, ())] + [(CUT + str(m), BLANK, 1) for m in sorted({m for t in tools for m in CUTS.get(t, ())})]
                for part, of, n in there:
                    if (n := min(n, left.get(key(of), 0), s.parts.have(part))) > 0:
                        s.parts.take(part, n)
                        left[key(of)] -= n
            if self.owner(s, j):
                left.pop(tidy(d["without"]), None)
            s.owed[j["id"]] = {k: n for k, n in left.items() if n > 0}
        return dict(s.owed[j["id"]])

    @staticmethod
    def owner(s, j):
        """Who was at a job for those without a tool, and has got one by it: it is his to end, for what the tool has learnt is in it."""
        d = data(j)
        return d["last"] if d.get("without") and d.get("last") in s.owns and s.owns[d["last"]].have(d["without"]) else None

    def nearest(self, s, wants, idle, stock, tools, banned):
        """The plan of the goals that can be begun, and of as many that come after those as the recipes are known for. To read a full
        pack's book for a whole route takes minutes: nobody stands still meanwhile, and what is wanted first is asked first."""
        after, ranks = {w.id: w.after for w in wants}, {}

        def rank(id, seen=()):
            # (What waits for something nobody has put on the board yet comes last.)
            if id not in ranks:
                ranks[id] = max((99 if a not in after or a in seen else 1 + rank(a, (*seen, id)) for a in after[id]), default=0)
            return ranks[id]
        for w in wants:
            rank(w.id)
        far, plan = max([1, *ranks.values()]), None
        if self.deep == 0 and len(self.book.answers) >= KEPT:
            # (Most of it is known from last time: all goals at once, for a plan for each depth took 16 plans at a start in the game.)
            self.book.until = 0
            s.planner = Planner(self.book, s.machines, len(s.bodies), banned, s.config["pins"], prio=self.prio)
            plan = s.planner.plan(wants + idle, stock, tools, s.idly)
            if not plan.reading:
                self.deep = None
            # (A new route file asks for a few more: only what needs them waits, and they are read meanwhile.)
            return plan
        while True:
            some = [w for w in wants if ranks[w.id] <= self.deep] + (idle if self.deep else [])
            planner = Planner(self.book, s.machines, len(s.bodies), banned, s.config["pins"], prio=self.prio)
            got = planner.plan(some, stock, tools, s.idly)
            if plan is None or not got.reading:
                plan, s.planner, ids = got, planner, {w.id for w in some}
            if got.reading or self.deep >= far:
                break
            # (The rest is only asked for, not waited for.)
            self.deep = min(n for n in {1, *ranks.values()} if n > self.deep)
            self.book.until = 0
        if not got.reading:
            self.deep = None
        elif got is not plan:
            self.deep = max((ranks[w] for w in ids if w in ranks), default=0)
        s.wishes = [w for w in s.wishes if w[0]["id"] in ids]
        plan.reading = plan.reading or got.reading
        return plan

    # ------------------------------------------------------------------------------------------ what came of the jobs

    def settle(self, jobs):
        """Failures tried again or left to their team, bodies lost, loads that are to be collected."""
        self.rules()
        (tick, pace), now, by = self.ticks(), self.clock(), {j["id"]: j for j in jobs}
        alive = {a["name"]: a for a in self.need("agents")["agents"] if a.get("alive", True)}
        over = {data(j)["milestone"] for j in jobs if data(j).get("milestone") and j["status"] == "done"} - set(self.world.config()["reached"])
        if over:
            self.world.change(lambda c: c.update(reached=c.get("reached", []) + sorted(over)))
        free = self.runner.free() if self.runner else None
        self.fetched &= {j["id"] for j in jobs if j["status"] == "taken"}
        self.drew &= set(by)
        # (What follows on a job says so: if the answer to its post was lost, it is there all the same.)
        follows = {data(j)["of"]: j for j in jobs if data(j).get("of")}
        got = {k for j in jobs if j["status"] == "done" and j.get("routine") == "gather" for k in names(j)} - set(self.world.config()["seen"])
        if got:
            self.world.change(lambda c: c.update(seen=sorted({*c.get("seen", []), *got})))
        if not self.asked:
            # (Begun anew: those the director was told of before are shut in still, as far as anybody knows.)
            self.asked = True
            self.shut = {**{data(j)["shut in"]: [2, j["updated"] / 1000] for j in jobs if data(j).get("shut in") and j["status"] in GOING}, **self.shut}
        off = self.world.config()["unsought"]
        # (A machine that was loaded again was empty before: whoever was to empty it of an earlier load has nothing to bring.)
        ends, stale = {}, set()
        for j in jobs:
            if data(j).get("phase") == "collect" and data(j).get("machine") and data(j).get("at") and data(j).get("of") and j["status"] in GOING:
                ends.setdefault((data(j)["machine"], tuple(data(j)["at"])), []).append(j)
        for js in ends.values():
            last = max(js, key=lambda j: j.get("created", 0))
            stale |= {j["id"] for j in js if data(j)["of"] != data(last)["of"] and j["status"] != "taken" and not data(j).get("claim")}
        # (Scouts first: what they found, or did not, is to be known before anybody is sent again.)
        for j in sorted(jobs, key=lambda j: j.get("routine") != "scout"):
            with self.by_itself(j):
                d, idle = data(j), now - j["updated"] / 1000
                ours, ended = "step" in d, tick - idle * pace      # (the tick it changed at, as near as can be told)
                if j["status"] in ("open", "taken") and unsought(j, off):
                    # (A planner's word. One of a team's own goes on: it was sent for a reason.)
                    if j["status"] == "open":
                        self.post(id=j["id"], status="dropped", expect="open", note="not to be looked for any more")
                    elif self.runner:
                        self.runner.stop(j["who"], "it is not to be looked for any more")
                elif j["status"] == "taken" and j.get("routine") and idle > 60:
                    who = j.get("who")
                    if who not in alive or free is not None and who in free and not alive[who].get("task"):
                        self.again(j, "%s left it" % who, "taken")
                elif j.get("routine") == "scout" and "heading" in (j.get("args") or {}) and (j["status"] == "done" or j["status"] == "blocked" and why(j)[0] == "unseen"):
                    if not d.get("noted"):
                        for k in names(j):
                            self.world.searched(k, went(j))
                        # (Nothing there is an answer too: it is nobody's trouble.)
                        self.post(id=j["id"], data={**d, "noted": True}, **({"status": "dropped", "note": "none there"} if j["status"] == "blocked" else {}))
                elif j["id"] in stale:
                    self.post(id=j["id"], status="dropped", expect=j["status"], note="the same machine was loaded again since: what is in it is brought with that")
                elif j["status"] == "blocked" and why(j)[0] == "hole":
                    pass        # (Left open, on lava perhaps: nobody goes there again unless a planner says so. The director hears of it by brain/teams/watch.py.)
                elif j["status"] == "blocked" and (ours or j.get("routine")):
                    kind, words = why(j)
                    m = WALLED.search(words)
                    himself = m and int(m.group(1)) <= FEW or AFLOAT in words
                    # (Of what is left the mod tells why it could not be had. Only no way to it is the place's fault: not a pickaxe too weak, nor that he
                    # is shut in himself, and another one may get it.)
                    left = LEFT.search(words) and kind == "unreachable" and not himself and (j.get("args") or {}).get("near")
                    if ((n := NOTHING.search(words)) or left) and j.get("routine") == "gather" and (j.get("args") or {}).get("what"):
                        # (He looked busy and got none. The next ones go elsewhere, as long as there is anywhere else.)
                        # (Once for each time it came to that, though it stands blocked for many rounds.)
                        here, old = (j["updated"] / 1000, j["args"].get("near") or [int(v) for v in n.groups()]), self.dry.get(j["args"]["what"], [])
                        if here not in old:
                            self.dry[j["args"]["what"]] = [h for h in old if now - h[0] < DRY] + [here]
                    if himself and j.get("who") and not d.get("claim"):
                        self.shut_in(j, words, alive, jobs)
                    elif d.get("beside") and kind in ("unseen", "unreachable"):
                        # (It was a guess that there is some there. Nothing is wrong with the way, and nobody need look for it.)
                        self.barren.setdefault(j["args"]["what"], []).append((now, j["args"]["near"]))
                        self.post(id=j["id"], status="dropped", expect="blocked", note="none to be had there")
                    elif kind == "unseen" and j.get("routine") in ("gather", "scout"):
                        # (Of the others `what` is no block to look for: flint_tools that saw no water makes a "pickaxe".)
                        self.scout(j, by)
                    elif kind == "full" and ours and d.get("phase") != "collect":
                        # (Nothing is wrong with the way. It is begun afresh when there is room.)
                        self.post(id=j["id"], status="dropped", expect="blocked", note=NOROOM + ": begun again when there is")
                    elif kind == "time" and d.get("phase") == "collect" and d.get("machine") == FURNACE and d.get("tries", 0) + 1 >= TRIES and words.startswith("0 of"):
                        # (Whoever comes to the furnaces brings what all of them have done, so another has had it.)
                        self.post(id=j["id"], status="dropped", expect="blocked", note="nothing came of it any more: another has brought it")
                    elif kind in AGAIN and d.get("tries", 0) + 1 < (3 * TRIES if kind == "time" and d.get("phase") == "collect" else TRIES) and not d.get("claim"):
                        self.again(j, "%s: %s" % (kind, words), "blocked")
                    elif d.get("may_fail") and kind not in ("args", "bug") and not d.get("claim"):
                        # (One of several who look for the same: what comes after goes on without his word.)
                        self.post(id=j["id"], status="done", expect="blocked", note=("gone on without it, after %s: %s" % (kind, words))[:300])
                    elif kind in AGAIN - {"died"} | {"other", "unseen"} and not d.get("claim") and idle > (60 if j.get("routine") == "more_chests" else min(3, max(1, d.get("tries", 0) + 2 - TRIES)) * PATIENCE):
                        # (By then somebody else goes, the thing in the way is gone, or what was short is there.)
                        self.again(j, "%s: %s" % (kind, words), "blocked")
                elif j["status"] == "done" and j.get("routine") and j.get("who") in self.shut and j["updated"] / 1000 > self.shut[j["who"]][1]:
                    # (He got somewhere.)
                    del self.shut[j["who"]]
                    for k in jobs:
                        if data(k).get("shut in") == j["who"] and k["status"] in GOING:
                            self.post(id=k["id"], status="done", note="he is out")
                elif j["status"] == "done" and d.get("machine_new"):
                    new = d.pop("machine_new")
                    self.world.change(lambda c: stand(c, new if isinstance(new, list) else [new]))
                    self.post(id=j["id"], data=d)
                elif j["status"] == "done" and d.get("every") and not d.get("next"):
                    # (What grows again: come back when it has.)
                    new = follows.get(j["id"]) or self.add(**{k: j[k] for k in ("goal", "done", "routine", "args", "team", "at", "area") if k in j}, data={**d, "of": j["id"], "ready": round(ended + 20 * d["every"]), "tries": 0})
                    if new:
                        self.post(id=j["id"], data={**d, "next": new["id"]})
                elif j["status"] == "done" and d.get("phase") == "load" and not d.get("next"):
                    # (What comes only now and then is not waited for; it stays where it is.)
                    sure = {k: int(n) for k, n in d["makes"].items() if n == int(n)} or {k: max(1, int(n)) for k, n in list(d["makes"].items())[:1]}
                    late = round(ended + 20 * self.left_to_do(j))
                    new = follows.get(j["id"]) or self.add(goal="Collect %s" % self.some(d["makes"]), routine="collect", team=j.get("team"),
                                    args={"what": "|".join(sure), "count": sum(sure.values()), "from": d["at"], "store": self.rules()["base"]}, note="done in about %s of the game's time" % span(max(0, late - tick) / 20),
                                    data={k: v for k, v in {**d, "of": j["id"], "phase": "collect", "step": "collect " + d["step"], "ready": late, "takes": {}, "tools": [], "tries": 0}.items() if k != "wait"})
                    if new:
                        self.post(id=j["id"], data={**d, "next": new["id"]})

    def left_to_do(self, j):
        """Seconds that a machine is still at a load after whoever loaded it has left."""
        d = data(j)
        if d["machine"] != FURNACE and self.runner and j.get("who"):
            # (One on steam is fed as the steam comes, by one who stands there: most of it is done by then. Thirty gypsum that were
            # done lay in the macerator for seven minutes, for the time that all of them take was counted from there on.)
            try:
                there = self.runner.done_in(j["who"], j["id"])
            except Down:
                there = None
            if there is not None:
                return there
        return d["wait"]

    def shut_in(self, j, words, alive, jobs):
        """He cannot get away from where he is: that is not the job's fault, and no try of it. Twice in a row, and he is given nothing
        for some minutes, and the director is told where he stands."""
        who = j["who"]
        n = self.shut.get(who, [0])[0] + 1
        self.shut[who] = [n, self.clock()]
        self.log("%s again: %s cannot get away from where he is" % (j["id"], who))
        self.post(id=j["id"], status="open", expect="blocked", note=("%s could not get away: %s" % (who, words))[:300])
        if n >= 2 and not any(data(k).get("shut in") == who and k["status"] in GOING for k in jobs):
            at = " ".join(str(round(v)) for v in (alive.get(who) or {}).get("pos") or ()) or "a place nobody knows"
            self.log("%s is shut in at %s: he is left out for %s" % (who, at, span(REST)))
            jobs.append(self.add(goal="Get %s out: he is shut in at %s" % (who, at), team="director", status="blocked", data={"shut in": who},
                                 note=("unreachable: he gets no jobs, but for one every %s to see whether he is out: %s" % (span(REST), words))[:300]) or {"id": None, "status": "dropped", "updated": 0})

    def again(self, j, note, was, team=None):
        more = {"team": team} if team else {}
        d = {**data(j), "tries": data(j).get("tries", 0) + 1}
        if d.get("phase") == "collect":
            # (Slow for want of steam, say. Each time it is left alone for longer.)
            d["ready"] = self.ticks()[0] + 600 * min(16, 2 ** (d["tries"] - 1))
            some = SOME.search(note)
            if some and 0 < int(some.group(1)) < j["args"]["count"] and len(d["makes"]) == 1:
                # (What he brought is brought. Sent for all of it again, the next one took what others were to bring, and the last
                # of them stood before an empty oven.)
                more["args"] = {**j["args"], "count": j["args"]["count"] - int(some.group(1))}
                d["makes"] = {k: n - int(some.group(1)) for k, n in d["makes"].items()}
        self.log("%s again (%d): %s" % (j["id"], d["tries"], note))
        self.post(id=j["id"], status="open", expect=was, note=("try %d after: %s" % (d["tries"] + 1, note))[:300], data=d, **more)

    def scout(self, j, by):
        """Nobody has seen any of it: two go to look, each where nobody has, till it is found or there is nowhere left."""
        d = data(j)
        what = (j.get("args") or {}).get("what")
        if j.get("routine") == "scout" or not what:
            return
        out = [by[i] for i in d.get("scouts") or () if i in by]
        # (One block of it in the farthest corner turned the whole plan over. Such a find is kept in mind, and the search goes on.)
        need, poor = 1 if GROWS.search(what) else min(ENOUGH, max(self.short.get(what, 0), j["args"].get("count") or 1)), []
        for o in out:
            place, many = self.runner.found(o["id"]).get(what) or (None, None) if self.runner and o["status"] == "done" else (None, None)
            if place and (many is not None and many < need or self.afar(place)):
                poor.append(o)
                self.keep(what, place, many)
            elif place:
                d = {**d, "near": place}
        out = [o for o in out if o not in poor]
        last = self.world.config()["poor"].get(what)
        # (One kept as too little that is enough by now: for each job that waited then, so long as it is not dug out.)
        kept = bool(last) and (last["many"] or 0) >= need and not self.afar(last["at"]) and j["updated"] / 1000 <= last.get("taken", math.inf)
        if kept and not d.get("near"):
            d = {**d, "near": last["at"]}
            self.world.change(lambda c: c["poor"][what].setdefault("taken", self.clock()))
        if kept or any(o["status"] == "done" for o in out):
            for o in out:
                if o["status"] == "open":
                    self.post(id=o["id"], status="dropped", expect="open", note="found elsewhere")
            if d.get("near"):
                # (Where it was found, those who gather it later go too; till there is none left there either.)
                self.world.change(lambda c: c.setdefault("found", {}).update({what: d["near"]}))
                self.post(id=j["id"], args={**j["args"], "near": d["near"]})
            return self.come(j, d, "it has been found")
        if tidy(what) in self.world.config()["unsought"]:
            return      # (The job stays blocked, and so the plan goes another way.)
        # (Others lack the same: those who look for them look for this one too.)
        out += [o for o in by.values() if o not in out and o.get("routine") == "scout" and what in names(o) and o["status"] in ("open", "taken")]
        going = [o for o in out if o["status"] in ("open", "taken")]
        gone = set(self.world.searched(what)) | {went(o) for o in going}
        left = [(h, far) for far in (256, 512) for h in HEADINGS if "%s %d" % (h, far) not in gone]
        idle, y = IDLE in (d.get("step") or ""), j["args"].get("y")
        new = [self.add(goal=("Find %s, going %s" % (what, h))[:200], routine="scout", args={"what": what, "far": far, "heading": h, "least": need, **({"y": y} if y else {}), **({"veins": True} if raw(j["args"].get("want")) else {}), **({"avoid": self.rules()["avoid"]} if self.rules()["avoid"] else {})}, team="scouting", data={"for": [j["id"]], **({"urgency": 2 * LATER, "idle": True} if idle else {"then": 1e5})})
               for h, far in left[:2 - len(going)]]
        new = [o["id"] for o in new if o]
        by.update({i: {"id": i, "status": "open", "routine": "scout", "args": {"what": what, "far": far, "heading": h}} for i, (h, far) in zip(new, left)})
        # (Once for each job that waits by then. When it is dug out, it is looked for as ever.)
        if last and not going and not new and j["updated"] / 1000 <= last.get("taken", math.inf) and self.lost & set(d.get("for") or ()):
            # (Nowhere left to look, and the goal has no other way: then it is the best there is.)
            self.world.change(lambda c: (c.setdefault("found", {}).update({what: last["at"]}), c["poor"][what].setdefault("taken", self.clock())))
            self.post(id=j["id"], args={**j["args"], "near": last["at"]})
            return self.come(j, d, "there is no better place for it, nor another way")
        if new or poor or {o["id"] for o in going} - set(d.get("scouts") or ()):
            self.post(id=j["id"], team="scouting", data={**d, "team": d.get("team") or j.get("team") or "director", "scouts": [o["id"] for o in going] + new})

    def come(self, j, d, why):
        """A job whose blocks were looked for goes back to its team, as new."""
        self.again({**j, "data": {**{k: v for k, v in d.items() if k not in ("scouts", "near", "claim", "team")}, "tries": 0}}, why, "blocked", d.get("team"))

    def afar(self, place):
        base = self.world.config()["base"]
        return bool(base) and math.dist(place[::2], base[::2]) > AFAR

    def keep(self, what, place, many):
        """A find too small or too far for a plan: the best of those is kept, for want of any other."""
        old = self.world.config()["poor"].get(what)
        worth = lambda p: (not self.afar(p["at"]), p["many"] or 0)
        new = {"at": place, "many": many}
        if not old or "taken" in old or worth(new) > worth(old):
            self.world.change(lambda c: c.setdefault("poor", {}).update({what: new}))
            self.log("%s of %s at %s: too little or too far to plan with, the search goes on" % (many or "some", what, " ".join(str(round(v)) for v in place)))

    # ------------------------------------------------------------------------------------------ handing out

    def act(self, s, plan):
        s.waiting = 0                       # jobs nobody was free for (counted anew below: what is stowed waits for one body, and no other can do it)
        s.awaited = set()      # the jobs handed out this round; the bodies a job waits for
        s.left, s.plan, s.steps, s.shared = {}, plan, list(plan.steps.values()), True
        # (For the scouts of the next rounds: how much of each block all want, and the goals to which there is no way.)
        digs = [t for t in s.steps if t.recipe.at == GATHER]
        self.short.update({t.recipe.args["what"]: sum(u.runs for u in digs if u.recipe.args["what"] == t.recipe.args["what"]) for t in digs})
        self.lost = set(plan.missing)
        for j in s.jobs:
            if j["status"] == "open" and "step" in data(j) and data(j).get("phase") != "collect":
                s.left.setdefault(data(j)["step"], []).append(j)
        s.tried = {}
        for j in sorted(s.jobs, key=lambda j: j["updated"]):
            if "step" in data(j) and s.now - j["updated"] / 1000 < FORGET:
                s.tried[data(j)["step"]] = 0 if j["status"] == "done" else data(j).get("tries", 0)
        # In a store of a chest or two the next chests come before all that is made: what they take is kept for them, and nobody
        # crafts beside whoever makes them. (In the second rehearsal two furnaces and a table took their flint in the first 16 s.)
        chests = [j for j in s.jobs if j.get("routine") == "more_chests" and j["status"] in ("open", "taken") and data(j).get("tries", 0) < TRIES]
        # (Each try is given its five minutes from when it was first seen here, begun or not: a job that nobody can take, or that
        # is stopped and opened again and again, must not hold up the rest.)
        self.waited = {k: self.waited.get(k, s.now) for k in ((j["id"], data(j).get("tries", 0)) for j in chests)}
        chests = [j for j in chests if s.now - self.waited[j["id"], data(j).get("tries", 0)] < WHILE]
        s.first = s.room is not None and s.size <= SMALL and bool(chests)
        for j in chests if s.first else ():
            for k, n in FIRST.items():
                s.chest.take(k, n * (j["args"].get("count") or 1))
        s.posted, s.top = 0, max((t.rank for t in plan.steps.values()), default=0)
        self.tell(s)
        self.guard(s)
        self.look_into(s)
        self.stow(s, plan)
        self.laid(s)

        # Everything that may be begun or that keeps things back, the longest chain first. For the stock nothing is made
        # that could not be ended, nor anything that takes from the chests while there is a goal.
        goals = s.goals = any(not t.idle for t in plan.steps.values()) or any(w[0].get("routine") != "scout" and not data(w[0]).get("idle") and not w[2] for w in s.wishes)
        s.away = sum(j["status"] == "taken" and j.get("routine") in ("gather", "scout") and IDLE not in (data(j).get("step") or "") for j in s.jobs)
        # (Those at work for the stock, who can be called off it.)
        # (Not off the treetops: that is soon over, and left half done it is begun again and again. Nor out of a mine, from a hole
        # that he has not filled again.)
        s.idlers = [j for j in s.jobs if j["status"] == "taken" and j.get("routine") not in ("tidy", *UNDERGROUND) and (IDLE in (data(j).get("step") or "") or data(j).get("idle")) and data(j).get("phase") != "collect"
                    # (Nor, for a minute, who crafts or loads: he has the things in hand. Fourteen logs for the coke oven were fetched and put
                    # back five times in four minutes, for loading that takes sixteen seconds.)
                    and not (j.get("routine") in ("craft", "smelt", "machine") and s.now - j["updated"] / 1000 < SHORT)]
        # How many are at each block, and the steps that found their share of the hands out: they get what the others leave.
        s.gets = Counter(names(j)[0] for j in s.jobs if j["status"] == "taken" and j.get("routine") == "gather" and IDLE not in (data(j).get("step") or "") and names(j))
        # (A goal for a liquid is over when somebody says so, for no chest holds any. Till then nothing is put in a machine to wait for it.)
        s.liquids = [(tidy(k), j["id"]) for j, *_ in s.wishes for k in data(j).get("needs") or {} if k.startswith("fluid:")]
        s.over, s.now_for = [], {j["id"] for j, waits, early in s.wishes if not waits and not early}
        s.urgent = [(k, self.owing(s, t) * q) for t in s.steps if not t.idle for k, q in t.recipe.takes.items()]     # what the goals whose turn it is take of each thing
        s.calls = []                        # for each job that only some may take, who might be called off for it
        at = {t.recipe.at for t in plan.steps.values() if not t.idle}
        s.waiting, s.digs = 0, sum(t.recipe.at == GATHER and not t.idle and s.planner.stands(t.recipe) for t in plan.steps.values())
        line = [(rank, 1, (step, rank, runs, wants)) for step in plan.steps.values() for rank, runs, wants in step.slices(600 if step.recipe.ticks < 1200 else 0, 8 * max((n for _, n in s.banks), default=0) if step.recipe.at == FURNACE else 0) if not step.idle or not step.wants <= set(plan.missing) and (not goals or self.spares(step, at))]
        for j in s.jobs:
            if j["status"] == "open" and data(j).get("phase") == "collect" and data(j).get("ready", 0) <= s.tick:
                line.append((data(j).get("rank", 0), 2, j))
        for j, waits, early in s.wishes:
            if not (j.get("routine") and j["status"] == "taken"):
                line.append((plan.base[j["id"]], 0, (j, waits, early)))
        for rank, what, x in sorted(line, key=lambda l: (-l[0], -l[1])):
            if what == 1:
                self.begin(s, *x)
                continue
            with self.by_itself(x if what == 2 else x[0]):
                if what == 2:
                    self.assign(s, x)
                else:
                    self.wish(s, plan, *x)
        s.shared = False
        for x in sorted(s.over, key=lambda x: self.later(s, x[0], x[3])):
            self.begin(s, *x)
        for js in s.left.values():
            for j in js:
                self.post(id=j["id"], status="dropped", expect="open", note="not needed any more, or not to be begun yet")
        self.enlarge(s, plan)
        self.relevel(s)
        self.tidying(s)
        if self.runner:
            # Work for a goal, and nobody free: those who only lay in stock are called off it. (Each is told once, and is on
            # his way then.)
            self.called &= {j["id"] for j in s.idlers}
            for j in s.idlers:
                call = next((c for c in s.calls if j["who"] in c), None)
                if call is not None:
                    s.calls.remove(call)
                if (call is not None or s.waiting > len(self.called)) and j["id"] not in self.called:
                    self.log("%s is called off: %s" % (j["who"], j["goal"]))
                    self.runner.stop(j["who"], "there is work for a goal")
                    self.called.add(j["id"])

    def laid(self, s):
        """What is only laid by is met once it is all there, though those it is for have their hands on it already."""
        s.lays, left = {}, []
        for j, waits, early in s.wishes:
            needs = {tidy(k): n for k, n in (data(j).get("needs") or {}).items()}
            if data(j).get("lay") and not early and not j.get("routine"):
                if s.chest.fits(needs):
                    self.post(id=j["id"], status="done", note="all there")
                    self.log("%s is met: %s" % (j["id"], j["goal"]))
                    continue
                s.lays[j["id"]] = (j, needs)
            left.append((j, waits, early))
        s.wishes = left

    def drawn(self, s, wants, takes):
        """What a step uses up of what is still being laid by for it need not be laid by again."""
        for id, (j, needs) in s.lays.items():
            if not any((id in s.planner.over.get(w, ()) or not s.planner.next.get(id)) and id != w for w in wants):
                continue
            less = {k: max(0, n - sum(m for t, m in takes.items() if t == k or self.book.kinds.match(k, t))) for k, n in needs.items()}
            if less != needs:
                needs.update(less)
                self.post(id=id, data={**data(j), "needs": {k: n for k, n in less.items() if n}})

    def enlarge(self, s, plan):
        """Goals of the scheduler's own, for the building team: one more of a machine that all wait for, and more chests."""
        own = Counter(data(j).get("extra") or "room" for j in s.jobs if (data(j).get("extra") or j.get("routine") == "more_chests") and j["status"] in GOING)
        # (Chests cost a hundred planks. While there is a goal its own things go first, as long as there is room for them.)
        goals = [t for t in plan.steps.values() if not t.idle]
        brings = sum(math.ceil(sum(t.recipe.out.values()) * t.runs / 64) for t in goals if t.recipe.at == GATHER)
        if s.room is not None and s.room < (min(brings, max(27, 2 * len(s.bodies))) if goals else 27) and not own["room"]:
            goal = "More chests: only %d slots are free" % s.room
            if s.size > 54:
                self.add(goal=goal, team="building", data={"needs": {CHEST: 8}, "keep": True, "extra": "room", "urgency": 1})
            else:
                # (Next to a chest or two there is no room for the wood of eight more, and in a full one not even for the
                # planks: one agent makes two in its hands, fetches itself what is short for them, and puts them up.)
                self.add(goal=goal, team="building", routine="more_chests", args={"count": 2, "store": s.config["base"]}, data={"extra": "room", "urgency": 1, "then": 60})
        for j in s.jobs:
            m = data(j).get("extra")
            if m and m != "room" and j["status"] in GOING and not j.get("routine") and not plan.machines.get(m):
                self.post(id=j["id"], status="dropped", note="there is nothing left for it to do")
        s.more = {}
        # (Only while there are hands for it: before, all are at what the first machines take.)
        if s.now - self.weighed < 60 or not s.config["extras"] or len(s.free) + len(s.idlers) < len(s.bodies) / 4:
            return
        self.weighed = s.now
        s.more = more_machines(plan, s.planner, self.book.kits)
        # (A few at a time, those that save most first; and more of the same only once those asked for stand.)
        room = max(1, len(s.bodies) // 4) - sum(own.values()) + own["room"]
        for m, (n, saved) in sorted(s.more.items(), key=lambda x: -x[1][1]):
            kit = self.book.kits[m]
            if own[m]:
                continue
            where = self.clear(s, m, kit)
            for _ in range(min(n, s.config["extras"], room)):
                room -= 1
                self.log("one more %s would save about %s" % (m, span(saved)))
                self.add(goal="One more %s" % m if kit["gives"] == 1 else "%d more %s" % (kit["gives"], m), team="building", note="all would end about %s sooner with %d more%s" % (span(saved), n * kit["gives"], where and "; for the smoke, put it in the chunk about %d %d" % (where[0], where[2])),
                         **({"at": where} if where else {}),
                          data={"needs": kit["needs"], "keep": True, "extra": m, "gives": {m: kit["gives"]}, "then": kit["build"],
                                # (Of what the goals leave over: the first machines are not to wait for the second.)
                                "urgency": -1})

    def relevel(self, s):
        """The pickaxes that break copper and iron were levelled once, and all are lost: that is not in the route a second time."""
        gate = pick(1)
        for j in s.jobs:
            if j["status"] == "open" and data(j).get("with") == PICK and gate in (data(j).get("gives") or {}) and s.bodies and not any(s.owns[b].have(PICK) for b in s.bodies):
                # (They were for pickaxes that are lost as well by now: begun anew, with some out of the chests or new ones.)
                self.post(id=j["id"], status="dropped", expect="open", note="nobody carries a pickaxe any more")
                j["status"] = "dropped"
        if s.machines.get(gate) or not s.bodies or not any(m.split(" ")[0] == "level_1" for m in s.config["reached"]) or any(gate in (data(j).get("gives") or {}) for j in s.jobs if j["status"] in GOING):
            self.unlevelled = None
            return
        # (The dead come back within five minutes, in some worlds with all they had.)
        self.unlevelled = self.unlevelled or s.now
        if s.now - self.unlevelled < 300:
            return
        flint, base, own = tidy(PIECES["Flint"]), s.config["base"], sum(s.owns[b].have(PICK) > 0 for b in s.bodies)
        after, two = [], range(min(2, len(s.bodies)))
        self.log("nobody has a pickaxe of level 1 any more")
        if own < len(two) and s.chest.have(PICK) < len(two):
            made = self.add(goal="Flint pickaxes for those that were lost", routine="flint_tools", team="production", args={"what": "pickaxe", "count": len(two), "store": base},
                               data={"needs": {flint: len(two), "ore:plankWood": 4, "minecraft:stick@0": 4}, "urgency": 1, "then": 1200})
            if not made:
                return
            after = [made["id"]]
        for _ in two:
            # (Who has one uses his own; with too few of those they are taken from the chests.)
            self.add(goal="A pickaxe of level 1 again, by digging stone", routine="level_pick", team="production", args={"level": 1, "store": base},
                      data={"needs": {flint: 4, **({} if own >= len(two) else {PICK: 1})}, "after": after, "gives": {gate: 1}, "urgency": 1, "then": 1200, "without" if own < len(two) else "with": PICK})

    def smoke(self, name, kit=None):
        """What one machine gives into the air of its chunk, its kit's boilers counted in."""
        kit = kit or self.book.kits.get(name) or {}
        return SMOKE.get(name, 0) + BOILERS * sum(n for k, n in kit.get("needs", {}).items() if any("boiler" in x.lower() for x in (k, self.name(k)))) / kit.get("gives", 1)

    def clear(self, s, name, kit):
        """The middle of the nearest chunk to the base where there is air for one more kit of a machine; None if it does not smoke.
        Blast furnaces stand by twos, a wall shared, and three chunks from the next two."""
        more = self.smoke(name, kit) * kit["gives"]
        if not more or not s.config["base"]:
            return None
        base = s.config["base"]
        full, blast = Counter(), Counter(chunk(p) for p in s.places.get(BLAST, ()))
        for m, places in s.places.items():
            for p in places:
                full[chunk(p)] += self.smoke(m)
        cx, cz = chunk(base)
        free = [c for c in ((cx + x, cz + z) for x in range(-12, 13) for z in range(-12, 13)) if full[c] + more <= SMOG
                and (name != BLAST or blast[c] < 2 and all(d == c or apart(c, d) >= 3 for d in blast))]
        if name == BLAST:
            # (One that stands alone gets its twin first. And none beside the furnaces: those are more every hour.)
            # (Nor so far that nobody at the base keeps it loaded.)
            free = [c for c in free if blast[c]] or [c for c in free if not full[c] and apart(c, (cx, cz)) <= s.config["reach"]]
        if not free:
            return None
        c = min(free, key=lambda c: (c[0] - cx) ** 2 + (c[1] - cz) ** 2)
        return base if c == (cx, cz) else [16 * c[0] + 8, base[1], 16 * c[1] + 8]

    def wish(self, s, plan, j, waits, early):
        """A goal is met, or a team's own job can begin, when all it needs is there; till then what is there is kept for it."""
        needs = self.needs(s, j)
        near = Pool(self.book.kinds, s.chest)
        if not j.get("routine"):
            for name in s.free:
                near.update(s.carried[name])
        there = near.fits(needs)
        for k in narrow_first(needs):
            s.chest.take(k, needs[k])
        # (What is only laid by is met when it is there, whatever else is not over yet.)
        if early or waits and not (data(j).get("lay") and there):
            return
        if j.get("routine"):
            if there and j["status"] == "open" and (level := self.spared(s, j)) is not None:
                deep = data(j).get("idle") and j["routine"] in UNDERGROUND
                if level or deep:
                    bodies = [b for b in s.free if s.level.get(b, 0) >= level and (not deep or self.ready_below(s, b))]
                    if deep and s.free and not bodies:
                        self.remark(j, "it waits for one of the idle with a pickaxe good for %d blocks%s and with food, his own or in the chests" % (KEEN, " and of level %d" % level if level else ""))
                        return
                self.assign(s, j, bodies if level or deep else None, level)
            return
        if there and not data(j).get("keep"):
            self.post(id=j["id"], status="done", note="all there")
            self.log("%s is met: %s" % (j["id"], j["goal"]))
            return
        lost = plan.missing.get(j["id"])
        if there:
            status, note = "taken", "all there, and kept for you: release it when it is used"
        elif lost and plan.reading:
            status, note = "taken", "the recipe book is still being read"
        elif lost:
            k, reason = next(iter(lost.items()))
            status, note = "blocked", "missing: %s: %s%s" % (self.name(k), reason, " (and %d more)" % (len(lost) - 1) if len(lost) > 1 else "")
        else:
            first = [t for t in plan.order() if j["id"] in t.wants]
            most = max(first, key=lambda t: s.planner.seconds(t.recipe, t.part[j["id"]]), default=None)
            status, note = "taken", "about %s; %d kinds of step%s" % (span(plan.eta.get(j["id"], 0)), len(first), ", the longest: " + self.does(most.recipe, most.part[j["id"]]) if most else "")
        note = note[:300]
        if status != j["status"] or note != j.get("note") and s.now - self.noted.get(j["id"], 0) > 30:
            self.noted[j["id"]] = s.now
            self.post(id=j["id"], status=status, who=j.get("who") or "scheduler", note=note)

    def spares(self, step, at):
        """Whether a step for the stock may be taken while there is a goal: one that takes nothing, or that loads a machine no goal
        has work for (`at`: those one has) with what idle hands can get again. (Three coke ovens stood empty beside idle hands.)"""
        r = step.recipe
        return not r.takes or r.at not in (HAND, FILL, GATHER, *at) and all(any(w.at == GATHER for w in self.book.ways(k)) for k in r.takes)

    def spared(self, s, j):
        """The level of the pickaxe a team's own job wants (0: none), or None if it is not to be given out now. One for idle hands goes to
        them once all else has its own and some are left by the chests, and as long as there is less in the chests than it is to bring."""
        d = data(j)
        level = int(d.get("level") or 0)
        if d.get("idle") and (len(s.free) <= len(s.bodies) // 6 or any(s.chest.have(tidy(k)) + sum(m for i, m in s.coming.items() if self.book.kinds.match(tidy(k), i)) >= n for k, n in (d.get("upto") or {}).items())):
            return None
        if d.get("idle") and j["routine"] in UNDERGROUND and any(meets(a, b) for a in dug(j.get("args") or {}) for b in s.config["avoid"]):
            # (It may be meant so. But then somebody sends an agent there: this goes to whoever is idle.)
            self.post(id=j["id"], status="blocked", expect="open", note="args: it leads into ground that is kept away from, and nobody idle is sent there")
            return None
        if level and not any(s.level.get(b, 0) >= level for b in s.bodies):
            self.remark(j, "it waits for an agent with a pickaxe of level %d" % level)
            return None
        return level

    def remark(self, j, note):
        if note != j.get("note"):
            self.post(id=j["id"], expect="open", note=note)

    def ready_below(self, s, body):
        """Whether one of the idle may go below ground: his own pickaxe lasts a while, and there is something to eat for him."""
        own = [n for item, n in s.lasts.get(body, {}).items() if self.book.kinds.match(PICK, item)]
        return max(own, default=0) >= KEEN and self.book.members(FOOD) and (s.carried[body].have(FOOD) or s.chest.have(FOOD) or 0) >= 1

    def begin(self, s, step, rank, total, wants):
        """Post as much of a step's `total` runs for these wants as there are things for, cut into jobs for the hands and machines there are."""
        r = step.recipe
        if not s.planner.stands(r) or s.first and r.at == HAND:
            return      # (Its things are not kept back: whoever can use them now may.)
        if r.sorts:
            return self.sorted_out(s, step, rank, total, wants)
        solid = {k: q for k, q in r.takes.items() if not k.startswith("fluid:")}
        if r.at == GATHER and all(k.startswith("fluid:") for k in r.out) or self.dried(s, r, wants):
            return
        if r.at == HAND and (total := min(total, self.wearing(s, step, total, wants))) <= 0:
            return      # (Nor its things: they are for whoever is nearer.)
        for k in WEARS:
            if s.plan.spares[k] and r.yields(self.book.kinds, k) and (total := min(total, self.tools_now(s, k))) <= 0:
                return
        ready, over = 0, min([total] + [int(s.chest.have(k) / q + 1e-9) for k, q in solid.items()]) + 1
        while over - ready > 1:
            half = (ready + over) // 2
            if s.chest.fits(cost(solid, half)):
                ready = half
            else:
                over = half
        each = r.ticks / 20
        # (Not a trip for every ingot; but what takes minutes a piece is begun with the first.)
        # (With hands to spare every little helps.)
        hands = len(s.free) + len(s.idlers)
        many = hands > len(s.bodies) // 4
        least = 1 if r.at in (GATHER, FILL) or r.back or many and not step.idle else 16 if r.at == HAND else max(1, math.ceil(60 / max(each, 0.1)))
        go = ready if ready >= min(total, least) else 0
        kept = total
        if r.at == FILL and any(t.recipe.at != FILL and k in t.recipe.takes for t in s.steps for k in r.takes):
            # (Not every bucket is filled where a craft wants an empty one beside it.)
            full, empty = (sum(s.chest.have(k) for k in d) for d in (r.out, r.takes))
            go = kept = min(go, max(0, math.ceil((full + empty) / 2) - full))
        if r.at == FILL and s.using[FILL] and go < min(total, 4):
            # (Somebody is at the water: a bucket or two wait for the next trip.)
            go = 0
        if r.at == GATHER:
            # As many as can go at once, if it is worth the way: half a minute's work each, less with hands to spare: whoever is
            # slow then holds up less. (A log in a job of five took 4 to
            # 9 s, in a job of one to three up to 34: the walk is the same.)
            # What is for the stock is got a little at a time while there are goals: he is soon to be had again.
            if step.idle and s.goals and len(s.free) <= len(s.bodies) // 3:
                return
            if step.idle and r.args["what"] not in s.config["seen"]:
                # (Nobody has brought any yet, so there may be none in sight: one goes and sees, not five.)
                if any(j["status"] in GOING and (j.get("args") or {}).get("what") == r.args["what"] for j in s.jobs):
                    return
                go = total = min(total, max(1, int(30 / max(each, 0.01))))
            hands = max(1, hands // max(1, s.digs))
            for k in s.planner.tools(r):
                # (Those still to be made too: they get their share when there are.)
                hands = min(hands, max(1, s.planner.kept_of(k)))
            # (Nor long away: five minutes' work at most. And who is left of the hands stays by the chests, for what is
            # short there and waited for.)
            if s.away >= len(s.bodies) - len(s.bodies) // 6:
                return
            share = self.share(s, step, wants)
            if s.gets[r.args["what"]] >= share:
                s.over.append((step, rank, total, wants))
                return
            size, most = min(r.batch, max(1, int((30 if step.idle and s.goals else 300) / max(each, 0.01))), max(math.ceil((12 if many and not step.idle else 24 if many else 30) / max(each, 0.01)), math.ceil(total / hands))), total
            # (Nor more than the best tool there is still breaks.)
            for k in self.digs_with(s, r):
                best = max((self.lasting(s, b, k) for b in s.free), default=0)
                size = min(size, max(1, best - KEPT)) if best else size
        elif r.at == FILL:
            # (Eight went at once, with a bucket or two each, to the same few blocks of water: up to a minute each, and it ran out.)
            # One more for a few buckets of another sort: behind sixty that are wanted sooner, a goal's one bucket waited for the last of them.
            few = s.using[FILL] == FILLERS and total <= 4 and not any(j["status"] in ("open", "taken") and data(j).get("step") == step.id for j in s.jobs)
            size, most = TRIP, max(int(few), FILLERS - s.using[FILL])
        elif r.at == HAND:
            size, most = max(1, min([120, int(1200 / max(1, sum(solid.values())))] + [WEARS[k] for k in r.tools if k in WEARS]
                            + [int(s.lasts[None][i]) for k in r.tools if uses(k) is not None and (i := self.freshest(s, k))])), total
        elif r.at == FURNACE:
            # Those standing together are lit and emptied together (the mod shares a lot out among those near). A lot is no
            # more than three minutes' work, or something pressing would wait long for its turn.
            free = [n for at, n in s.banks if (FURNACE, at) not in s.used]
            size, most = 16 * max(free, default=0), len(free)
            # (A handful, less than one for each furnace, lets go first what lies there by the stack.)
            if most == 1 and 0 < 16 * go < size and self.yields(s, step, wants, go):
                most = 0
        elif r.at in CASTING:
            size, most = 1, 0 if any(s.using[c] for c in CASTING) or self.fouled(s, r) else 1
        else:
            most = s.machines[r.at] - s.using[r.at]
            # (No more in one than its share of all that is to come: the others will be empty again before it is done.)
            # Nor more than twenty minutes' work: others may stand by then.
            size = min(64, math.ceil(go / most), math.ceil(total / s.machines[r.at]), max(1, math.ceil(1200 / max(each, 0.1)))) if most > 0 else 0
            if r.steam:
                # (What it holds at once: begun with less, it runs dry, and begins again, for ever.)
                size = min(size, max(1, int(TANK / max(1, short(r)))))
        rest = total
        while go > 0 and most > 0:
            runs, things = min(go, size), solid
            if r.at not in (GATHER, HAND, FILL, FURNACE, *CASTING):
                runs, things = self.one_sort(s, solid, runs)
                if not runs:
                    break
            if r.at == GATHER and s.gets[r.args["what"]] >= share:
                s.over.append((step, rank, rest, wants))
                break
            if r.at == GATHER and s.away >= len(s.bodies) - len(s.bodies) // 6 or not self.step(s, step, rank, wants, runs, things, each):
                break
            if r.at == GATHER:
                s.away += 1
                s.gets[r.args["what"]] += 1
            go, most, rest = go - runs, most - 1, rest - runs
            s.begun[step.id] += runs
        # What there is of its things but cannot be used yet is kept for its next turn. (Not from the making of the tool that it waits
        # for: the last two flint, kept to be ground, were never made into the mortar to grind them with, and all stood still.)
        lacks = [k for k in r.tools if s.chest.have(k) < 1 and not any(s.tools[b].have(k) for b in s.bodies)]
        first = {k for t in s.steps if lacks and t is not step and any(t.recipe.yields(self.book.kinds, tool) for tool in lacks) for k in t.recipe.takes}
        like = lambda k, f: k == f or self.book.kinds.match(k, f) or self.book.kinds.match(f, k)
        later = s.goals and not any(self.due(s, w, step) for w in wants)
        for k, q in solid.items():
            if any(like(k, f) for f in first):
                continue
            there = s.chest.have(k)
            if later:
                # (Nor from a goal whose turn it is. Clay dust was kept for the third blast furnace till there was brick dust too; for
                # brick dust the last mortar was not to be worn out before its turn; and the first furnace waited for that clay dust.)
                there -= sum(n for f, n in s.urgent if like(k, f))
            s.chest.take(k, max(0, min(there, math.ceil(q * min(rest, max(least, size), kept)))))

    @staticmethod
    def due(s, want, step):
        """Whether a want of a step's is one for now: its turn has come, or, though laid in for no goal, nobody digs till he has it (the
        flint that worn pickaxes wait for)."""
        return want in s.now_for or want.startswith(STOCK) and not step.idle

    def owing(self, s, step, among=None):
        """How many runs of a step are for wants whose turn it is (`among`: only for these)."""
        had = out = 0
        for w, upto in sorted(step.part.items(), key=lambda p: p[1]):
            out += max(0, upto - had) if self.due(s, w, step) and (among is None or w in among) else 0
            had = max(had, upto)
        return out

    def yields(self, s, step, wants, runs):
        """Whether so few runs for these wants let another step go first to the only furnaces that are free: one that has twice as much
        lying ready, for a goal no less urgent whose turn it is. Not for longer than one such lot takes. (Three copper at a time took
        the furnaces again and again, as copper has the longer chain, while 57 bronze dust lay there that the pickaxes waited for.)"""
        first = max((s.planner.urgency.get(w, 0) for w in wants), default=0)

        def ready(t):
            due = max((n for w, n in t.part.items() if w in s.now_for and s.planner.urgency.get(w, 0) >= first), default=0)
            return min(due, *(int(s.chest.have(k) / q + 1e-9) for k, q in t.recipe.takes.items()))
        if not any(t is not step and t.recipe.at == FURNACE and not t.idle and ready(t) >= 2 * runs for t in s.steps):
            return False
        since = self.gave.setdefault(step.key, s.now)
        if s.now - since > 2 * LOT:
            del self.gave[step.key]
        return s.now - since <= LOT

    @staticmethod
    def dried(s, r, wants):
        """Whether a recipe takes a liquid that is still to come. (Not one of a goal that itself waits for what this makes: the lubricant for
        the next hatches comes after the first ones, and was waited for by them.)"""
        return any(k in r.takes and not any(w in s.planner.over.get(g, ()) for w in wants) for k, g in s.liquids)

    def wearing(self, s, step, total, wants):
        """How many of a step's runs its tools may be worn out for now. What nobody can use yet (the goals it is for wait for others) gets
        only what the tools have left over: after all that the goals whose turn it is still want of them, and never the last
        one. (The only iron hammer was half used up on tin plates for cables, hours before their turn, while the cauldron waited.)"""
        if not s.goals or not (tools := [k for k in step.recipe.tools if k in WEARS]) or all(self.due(s, w, step) for w in wants):
            return total
        left = min((s.chest.have(k) - 1) * WEARS[k] - sum(self.owing(s, t) for t in s.steps if t.recipe.at == HAND and k in t.recipe.tools) for k in tools)
        return self.owing(s, step, wants) + max(0, left)

    def tools_now(self, s, kind):
        """How many of a tool that wears out are to be made now: those that are wanted for themselves, and of the others only what the
        crafts wear out whose things lie there, and one more. (The ore and the plates of a whole route wear out twenty hammers. Twelve were
        begun within a minute, with 72 iron, for ore that nobody had dug.)"""
        makes = [t for t in s.steps if t.recipe.yields(self.book.kinds, kind)]
        near = sum(min(t.runs, *(int(s.chest.have(i) / q + 1e-9) for i, q in t.recipe.takes.items())) / WEARS[kind]
                   for t in s.steps if t.recipe.at == HAND and kind in t.recipe.tools and t.recipe.takes)
        few = min(math.ceil(near - 1e-9), max(1, len(s.bodies) // 4)) + 1 - max(1, sum(t.have(kind) for t in s.tools.values()))
        # (One that a crafter is on his way to is in no chest and in no hand, and is there all the same: for each a new one was ordered.)
        # (More spare ones than are still to be made: so many of them lie there, and do for what wants one for itself.)
        return sum(t.runs - s.begun[t.id] for t in makes) - s.plan.spares[kind] + max(0, few) - s.spoken[kind]

    @staticmethod
    def one_sort(s, solid, runs):
        """A machine's load of one sort of each thing: (how many runs, {item: how many a run}). Oak and birch are both logs, but
        they do not lie in one slot, and a coke oven has only one."""
        left, out = Pool(s.chest.kinds, s.chest), {}
        for k in narrow_first(solid):
            best = max((i for i, n in left.items() if n > 0 and left.kinds.match(k, i)), key=lambda i: left[i], default=None)
            if best is None:
                return 0, {}
            runs = min(runs, int(left[best] / solid[k] + 1e-9))
            left[best] -= math.ceil(runs * solid[k] - 1e-9)
            out[best] = out.get(best, 0) + solid[k]
        return runs, out

    def later(self, s, step, wants):
        """Whether nothing can be done yet with what a step gives: the goals it is for wait for others, or it goes into machines that
        do not stand."""
        def idle(w):
            users = [s.plan.steps[u].recipe for u in step.users.get(w, ()) if u in s.plan.steps]
            return w not in s.now_for or users and not any(s.planner.stands(r) for r in users)
        return all(idle(w) for w in wants)

    def share(self, s, step, wants):
        """How many may gather one thing at a time while others are short as well: half of all who may be away, or a quarter if it is
        for later only and something is wanted now. (By their ranks alone the logs for the last goals' charcoal, with the longest
        chain behind them, took every hand, and nobody dug the clay that the first coke oven waited for.)"""
        what, all_ = step.recipe.args["what"], len(s.bodies) - len(s.bodies) // 6
        others = [t for t in s.steps if t.recipe.at == GATHER and not t.idle and t.recipe.args["what"] != what and s.planner.stands(t.recipe)] if s.shared and not step.idle else ()
        if not others:
            return all_
        return max(1, math.ceil(all_ / (4 if self.later(s, step, wants) and not all(self.later(s, t, t.part) for t in others) else 2)))

    def sorted_out(self, s, step, rank, total, wants):
        """A step for any sort of a thing, as the recipes of the sorts there are."""
        there = sorted(((s.chest.have(k), k, r) for k, r in step.recipe.sorts), key=lambda x: -x[0])
        for have, k, r in there:
            runs = min(total, int(have / r.takes[k] + 1e-9))
            # (One odd log is not worth the way while the others are to come.)
            if runs > 0 and (runs == total or runs >= 4 or have == there[0][0]):
                self.begin(s, replace(step, recipe=r), rank, runs, wants)
                total -= runs

    @staticmethod
    def slots(s, makes):
        """How many slots of the chests goods will fill that are free now. (Stacks of 64: tools and the like take more.)"""
        return sum(math.ceil((s.chest[k] % 64 + n) / 64) - (s.chest[k] % 64 > 0) for k, n in makes.items())

    def fouled(self, s, r):
        """Whether another metal is left in the smeltery that there is still use for. The lowest runs out first, whatever is
        wanted, so that one is used up before. (With no use for it left, the routine finds it there and says so.)"""
        last = max((j for j in s.jobs if j.get("routine") == "cast" and j["status"] in ("done", "blocked")), key=lambda j: j["updated"], default=None)
        if last is None or not (data(last).get("spill") or last["status"] == "blocked"):
            return False
        metal = last["args"]["metal"]
        return metal != r.args["metal"] and any(t.recipe.args.get("metal") == metal for t in s.steps)

    def step(self, s, step, rank, wants, runs, solid, each):
        """One job of a step: posted, and given to a body if one is free. False when no more of it is to be posted now."""
        r = step.recipe
        old, tools = s.left.get(step.key) or [], s.planner.tools(r)
        if not s.free and s.posted >= self.ahead:
            return False
        level = next((n for n in range(9, 0, -1) if r.gate == pick(n)), 0)
        bodies = [b for b in (*s.free, *s.tied) if s.level.get(b, 0) >= level]
        if level and not bodies:
            self.good_pick(s, level)
            return False
        for k in tools:
            if s.chest.have(k) < 1:
                bodies = [b for b in bodies if s.tools[b].have(k)]
                if not bodies:
                    return False
        if r.at == GATHER:
            # (Those first whose tool lasts for all of it.)
            for k in self.digs_with(s, r):
                bodies = [b for b in bodies if self.lasting(s, b, k) - KEPT >= runs] or bodies
        takes = cost(solid, runs)
        if not s.chest.fits(takes):
            return False
        makes = {k: runs * q for k, q in (*r.out.items(), *r.back.items()) if not k.startswith("fluid:")}
        d = {"step": step.key, "for": sorted(wants)[:8], "takes": takes, "makes": makes, "tries": s.tried.get(step.key, 0), "rank": round(rank)}
        if r.spill:
            d["spill"] = r.spill
        if tools:
            d["tools"] = list(tools)
            if lent := [i for k in tools if uses(k) is not None and (i := self.fit_tool(s, r, k, runs))]:
                d["lent"] = lent
        item, fills = next(iter(makes)), 0
        base = s.config["base"]
        if s.room is not None:
            # (What is brought from outside has to leave room for what is made of it: less of it for what all wait for.)
            fills = self.slots(s, makes)
            if r.at == HAND:
                # (Its things are taken out first: the last planks of a stack make place for the chest made of them.)
                fills -= sum(math.ceil(s.chest[k] / 64) - math.ceil((s.chest[k] - n) / 64) for k, n in takes.items() if s.chest[k] >= n)
            if s.room - fills < (0 if r.at != GATHER else s.spare[0] if step.idle else s.spare[2] if rank >= 0.9 * s.top else s.spare[1]):
                return False
        if r.at == GATHER:
            routine, args = "gather", {**r.args, "count": runs, "store": base, **({"avoid": s.config["avoid"]} if s.config["avoid"] else {})}
            d["secs"] = round(runs * each)
            if r.tools:
                args["tools"] = list(r.tools)
                if s.spent or s.good or any(uses(k) is not None for k in r.tools):
                    # (By its number: told the kind alone, he would go with the worn one that he has, or take one from the chests.)
                    args["worn"] = {k: sorted(i for i in s.spent if self.book.kinds.match(k, i)) for k in r.tools}
                    args["fresh"] = {k: i for k in r.tools if (i := self.fit_tool(s, r, k, runs))}
            if any(k.split("@")[0] in ("minecraft:stone", "minecraft:cobblestone") for k in args["what"].split("|")):
                # (The nearest stone is under the chests: two went down a shaft there to seventeen under them.)
                args.setdefault("y", [int(base[1]) - UNDER, 255])
            place = self.spot(s, args["what"], d["tries"], args.get("y"), args.get("want")) if s.free else self.minded(s, args["what"], args.get("y"))
            if place is FULL:
                return False
            if place and gap(place, s.config["avoid"]) >= NARROW:
                args["near"] = place
            elif s.config["avoid"] and not raw(args.get("want")):
                # (Told of no place he would look about wherever he stands, in there too.)
                args["near"] = list(base)
            # (Nor does he look farther about it than up to where nobody is to go.)
            if (room := gap(args.get("near") or base, s.config["avoid"])) < WIDE:
                args["radius"] = max(NARROW, int(room))
            if isinstance(place, Beside):
                # (Narrow: else the mod does not send him there from the full place, and he digs what is nearest to him, which is there.)
                args["radius"], d["beside"] = SPOT // 2, True       # (no more than NARROW)
        elif r.at == FILL:
            routine, args = "rounds", {"orders": [{"order": "fetch", "take": [{"what": k, "count": n} for k, n in takes.items()], "near": base},
                                                  {"order": "use", "on": "minecraft:water", "with": next(iter(takes)), "times": runs},
                                                  {"order": "stow", "what": [item], "near": base}]}
        elif r.at == HAND:
            # (Told what it is made of, or he would try the first way in the pack's list: planks of a giant's log, sticks of twigs.)
            routine, args = "craft", {"what": item, "count": int(makes[item]), "store": base, "parts": {**takes, **{(uses(k) is not None and self.fit_tool(s, r, k, runs)) or k: 1 for k in r.tools}}}
            if r.table and s.places.get(BENCH):
                args["table"] = s.places[BENCH][0]
        else:
            bank = max((b for b in s.banks if (FURNACE, b[0]) not in s.used), key=lambda b: b[1], default=(base, 1))
            wait = math.ceil(runs / bank[1]) * each if r.at == FURNACE else runs * each
            free = [bank[0]] if r.at == FURNACE else [p for p in s.places.get(r.at, ()) if (r.at, p) not in s.used]
            # (A mould goes in with it, and is brought back by who put it in: glass dust alone lay in the smelter, and nothing was made. A
            # circuit is set in the machine itself.)
            moulds = [k for k in r.tools if "circuit" not in k]
            d["machine"], leave = r.at, wait > 45 and r.at not in CASTING and not moulds
            d["at"] = place = free[0] if free else base
            if leave:
                d["phase"], d["wait"] = "load", round(wait)
            if r.at == FURNACE:
                fuel = next((k for k, _ in self.book.fuels if k in takes and len(takes) > 1), None)
                what = next(k for k in takes if k != fuel)
                routine, args = "smelt", {"what": what, "count": takes[what], "store": base, "furnaces": place, "leave": leave}
                if fuel:
                    args["fuel"] = fuel
            elif r.at in CASTING:
                routine, args = "cast", {"what": item, **r.args, "at": place, "store": base}
            else:
                routine, args = "machine", {"machine": r.at, "at": place, "put": [{"what": k, "count": n} for k, n in takes.items()], "store": base, "leave": leave}
                if r.steam:
                    args["steam"] = max(2000, math.ceil(short(r) * runs))
                if moulds:
                    args["tools"] = moulds
        top = max((w for w in s.wishes if w[0]["id"] in wants), key=lambda w: s.planner.urgency[w[0]["id"]], default=({},))[0]
        q = dict(goal=self.does(r, runs)[:200], routine=routine, args=args, data=d, team=top.get("team") or "production", at=d.get("at") or base,
                 done=("%s in the chests at %s" % (self.some(makes), " ".join(map(str, base))))[:300])
        if takes:
            q["items"] = self.some(takes)[:300]
        if s.posted >= self.ahead and not any(self.may(s, q, b, level) for b in bodies):
            # (Free are only those who may not: enough wait already. What comes after this may be something for them.)
            return False
        if old:
            j = old.pop(0)
            if any(j.get(k) != v for k, v in q.items() if k != "data") or data(j).get("takes") != takes:
                j = self.post(id=j["id"], expect="open", **q)
        else:
            j = self.add(**q)
        if j is None:
            return False
        for k in narrow_first(takes):
            s.chest.take(k, takes[k])
        for k in tools:
            if s.chest.have(k) >= 1:
                s.chest.take(self.fit_tool(s, r, k, runs) or k, 1)
        if s.room is not None:
            s.room -= fills
        if d.get("machine"):
            s.using[r.at] += 1
            s.used.append((r.at, d["at"]))
        if r.at == FILL:
            s.using[FILL] += 1
        if self.assign(s, j, bodies, level) and j["id"] not in self.drew:
            # (Once somebody is at it, and once for all: not each round that it waits, nor when it is tried again.)
            self.drew.add(j["id"])
            self.drawn(s, wants, takes)
        return True

    def digs_with(self, s, r):
        """The kinds of tool that wear by a gathering."""
        return [*(k for k in s.planner.tools(r) if uses(k) is None), *([PICK] if r.gate.startswith("pick level") else [])]

    def lasting(self, s, body, kind):
        """How many blocks a body's own tool of a kind still breaks, or else the best in the chests. 0: there is none."""
        own = [n for item, n in s.lasts.get(body, {}).items() if self.book.kinds.match(kind, item)]
        return max(own) if own else s.lasts[None].get(self.freshest(s, kind), 0)

    def freshest(self, s, kind):
        """The tool of a kind in the chests that breaks the most blocks yet."""
        return max((item for item in s.lasts[None] if s.chest[item] > 0 and self.book.kinds.match(kind, item)), key=s.lasts[None].get, default=None)

    def fit_tool(self, s, r, kind, runs):
        """The one of the chests to be taken for so many runs. Of those that wear by their number the most used that lasts for all of it, or
        the freshest: so one is used up before the next is begun."""
        if uses(kind) is None:
            return self.freshest(s, kind)
        clicks = math.ceil(runs / 2) if r.at == GATHER else runs     # (A tap gives one to three.)
        enough = [i for i, n in s.lasts[None].items() if s.chest[i] > 0 and self.book.kinds.match(kind, i) and n >= clicks]
        return min(enough, key=s.lasts[None].get) if enough else self.freshest(s, kind)

    def by_the_base(self, s, j):
        """Whether a job is done near the base, as far as it says: one that names no place to dig may lead anywhere."""
        args, base = j.get("args") or {}, s.config["base"]
        if j.get("routine") in RISKY or j.get("routine") in ("gather", "harvest") and not args.get("near"):
            return False
        # (The orders of `rounds` name places too.)
        all_ = [args, *(o for o in args.get("orders") or () if isinstance(o, dict))]
        at = [a[k] for a in all_ for k in ("near", "at", "from", "to", "store") if a.get(k)] + [args["box"][i:i + 3] for i in range(0, len(args.get("box") or ()), 3)] + [j.get("at")]
        at = [p for p in at if isinstance(p, (list, tuple)) and len(p) == 3 and all(isinstance(v, (int, float)) for v in p)]
        return all(math.dist(p[::2], base[::2]) <= NEARBY and p[1] >= base[1] - DEEP for p in at)

    def may(self, s, j, body, level=0):
        """Whether this one is to be given that job: `not` names those who are not; and who is kept by the base goes far only for what
        nobody without a pickaxe like his can dig."""
        if body in (data(j).get("not") or ()):
            return False
        return body not in s.homely or level and not any(s.level.get(b, 0) >= level for b in s.bodies if b not in s.homely) or self.by_the_base(s, j)

    def assign(self, s, j, bodies=None, level=0, own=False):
        """Give an open job to a free body; it stays open, for the next one free, when there is none. `own`: it is his own affair, which
        nobody else can see to, wherever it leads."""
        # (Who is tied to a place does what keeps him there.)
        fit = [*s.free, *(b for b, held in s.tied.items() if self.stays(s, j, held))]
        some = fit if bodies is None else [b for b in bodies if b in fit]
        if not own and s.bodies and not any(self.may(s, j, b, level) for b in s.bodies):
            note = "nobody may take it: all agents are named in its `not` or kept by the base"
            if note != j.get("note"):
                self.post(id=j["id"], expect="open", note=note)
        if (bodies := [b for b in some if own or self.may(s, j, b, level)]) != some and not bodies:
            s.posted += 1
            if IDLE not in (data(j).get("step") or "") and not data(j).get("idle"):
                # (Only one who may take it is called off for it: another was, and got his old job back, every six seconds.)
                s.calls.append({b for b in s.bodies if s.level.get(b, 0) >= level and (own or self.may(s, j, b, level))})
            return False
        if data(j).get("without"):
            # (One for each agent, a pickaxe say: not for those who have theirs.)
            whose = self.owner(s, j)
            bodies = [b for b in bodies if (b == whose if whose else not s.owns[b].have(data(j)["without"]))]
            if not bodies:
                return False
        if data(j).get("with"):
            bodies = [b for b in bodies if s.owns[b].have(data(j)["with"])]
            if not bodies:
                return False
        bodies = self.near(s, j, bodies)
        if bodies is None:
            return False
        if bodies and (zones := s.config["avoid"]):
            # (Jobs put up by hand, and those from before the ground was closed, know nothing of it.)
            args = j.get("args") or {}
            if j.get("routine") in ("gather", "harvest"):
                places = [args.get("near"), *(args.get("at") or ())] if j["routine"] == "harvest" else [args.get("near")]
                if bad := next((p for p in places if isinstance(p, (list, tuple)) and len(p) == 3 and gap(p, zones) < (NARROW if j["routine"] == "gather" else 1)), None):
                    if j["routine"] == "gather" and "step" in data(j) and list(bad) == list(s.config["base"]) and gap(bad, zones):
                        # (The chests stand in for a place that nobody knows. Barred ground four blocks from them: no resin was
                        # ever sent for, nor did anybody look for it.)
                        self.post(id=j["id"], status="blocked", expect="open", note="unseen: nobody knows a place for %s, and near the chests is ground that is kept away from" % args.get("what"))
                        return False
                    self.log("%s is not given out: %s is in ground that is kept away from" % (j["id"], bad))
                    self.post(id=j["id"], status="blocked", expect="open", note="args: %s is in ground that is kept away from, or right by it" % (bad,))
                    return False
            if j.get("routine") in ("gather", "scout") and args.get("avoid") != zones:
                if (j := self.post(id=j["id"], expect="open", args={**args, "avoid": zones})) is None:
                    return False
        for body in bodies:
            if self.runner:
                a = self.runner.start(body, j["id"])
                got = a.get("ok")
                if not got and a.get("kind") == "expect":
                    return False
                if not got and a.get("kind") not in ("busy", "args", "bug"):
                    raise Down("runner: %s" % a.get("error"))
                if not got and a["kind"] == "args" and body not in {b["name"] for b in self.need("agents")["agents"]}:
                    # (Gone since we looked. The job is as good as it was.)
                    s.free = [b for b in s.free if b != body]
                    s.tied.pop(body, None)
                    continue
                if not got and a["kind"] != "busy":
                    self.log("%s was not started: %s" % (j["id"], a.get("error")))
                    self.post(id=j["id"], status="blocked", expect="open", note=("%s: %s" % (a.get("kind") or "other", a.get("error")))[:300])
                    return False
            else:
                got = self.post(id=j["id"], who=body, status="taken", expect="open")
                if not got:
                    return False
            s.free = [b for b in s.free if b != body]
            s.tied.pop(body, None)
            if got:
                s.given.append({**j, "status": "taken", "who": body})
                if data(j).get("without") and data(j).get("last") != body:
                    self.post(id=j["id"], expect="taken", data={**data(j), "last": body})
                self.tie(s)
                self.log("%s: %s %s" % (body, j["id"], j["goal"]))
                return True
        s.posted += 1
        s.waiting += not (s.free or IDLE in (data(j).get("step") or "") or data(j).get("idle"))
        return False

    def minded(self, s, what, y=None):
        """The place that is remembered for it, unless it lies too low or where nobody is to go."""
        place = s.config["found"].get(what)
        return place if place and gap(place, s.config["avoid"]) >= NARROW and not (y and place[1] < y[0]) else None

    def spot(self, s, what, tries=0, y=None, want=None):
        """A place where some of it has been seen and where few are at work: the one with the shortest way there and to the chests.
        FULL if there are enough hands at every one, None if none is known (then he goes and sees). Tried in vain, the next one."""
        base, told = s.config["base"], self.minded(s, what, y)
        at = [(j, (j.get("args") or {}).get("near") or s.pos.get(j.get("who"))) for j in (*s.jobs, *s.given) if j["status"] == "taken" and j.get("routine") in ("gather", "harvest")]
        when, hits, more = self.spots.get(what, (0, None, False))
        if hits is None or s.now - when > 30:
            # (Each tells of the nearest two hundred about him: those who dig for it already, and one at the chests.)
            who = [j["who"] for j, _ in at if j["args"].get("what") == what and j.get("who") in s.pos][-3:] + sorted((b for b in s.free if b in s.pos), key=lambda b: math.dist(s.pos[b], base))[:1]
            hits, known, asked, more, sap, gum = [], False, [], False, set(), []
            while who:
                name = who.pop(0)
                asked.append(name)
                a = self.mod("find", name=name, what=what, radius=96, limit=200, **({} if what in self.book.kinds.fit or tree(what) or what == RUBBER else {"apart": SPOT + 1}), **({"y": y} if y else {}))
                known = known or bool(a.get("ok"))
                # (A mod that knows `apart` tells of each place once, and so of all of them.)
                if len(a.get("nearest") or ()) >= 200 if a.get("apart") else a.get("count", 0) > len(a.get("nearest") or ()):
                    # (Of plentiful things the nearest two hundred lie all in one spot: whoever stands elsewhere tells of others.)
                    more = True
                    if not who and len(asked) < 6:
                        who += [b for b in s.pos if b in s.bodies and all(math.dist(s.pos[b], s.pos[c]) > SPOT for c in asked)][:1]
                # (A house is not dug up, and dead trees are left standing.)
                # (Nor is a rubber tree one for wood, though it counts as such: it is there to be tapped, and `gather` leaves it.)
                fit = lambda h: not (h.get("id") == RUBBER and WOOD in what.split("|")) and not (raw(want) and str(h.get("label")).startswith("Small ")) and (what not in self.book.kinds.fit or self.book.kinds.match(what, "%s@%s" % (h["id"], h["meta"])))
                hits += [h["at"] for h in a.get("nearest") or () if not h.get("built") and fit(h)]
                gum += [h["at"] for h in a.get("nearest") or () if h.get("id") == RUBBER and not fit(h)]
                sap |= {tuple(h["at"]) for h in a.get("nearest") or () if what == RUBBER and wet(h)}
            hits = sorted({tuple(p) for p in hits}, key=lambda p: math.dist(p, base))
            if tree(what):
                hits = self.standing(s, hits)
            hits = thin([list(p) for p in hits]) if known else None
            self.spots[what] = s.now, hits, more
            self.gum[what] = gum
            self.sap = sap if what == RUBBER else self.sap
        if told and WOOD in what.split("|") and any(math.dist(told[::2], p[::2]) <= SPOT for p in self.gum.get(what, ())) and not any(math.dist(told, p) <= SPOT for p in hits or ()):
            # (A scout once took rubber trees for a find.)
            told = None
        if hits is None:
            return told
        # (Where each is sent, and where he has got to: but at the chests all come and go.)
        busy = [[p for p in (near, s.pos.get(j.get("who"))) if p and (p is near or math.dist(p, base) > SPOT)] for j, near in at]
        crowded = lambda p: sum(any(math.dist(p, b) <= SPOT for b in his) for his in busy) >= CROWD
        hits = [p for p in hits if gap(p, s.config["avoid"]) >= NARROW]
        if tree(what) and (rest := [p for p in hits if tuple(p) not in self.lone]):
            # (One log lying by the coke ovens was gone to again and again, whenever the stands had their three each.)
            hits = rest
        places = hits + [told] * bool(told and all(math.dist(told, p) > SPOT for p in hits))
        free = [p for p in places if not crowded(p)]
        if not free and more:
            # (There is more of it than was told, nobody knows on which side: they go round the place, and dig only there.)
            ring = [[round(p[0] + 1.5 * SPOT * math.cos(k * math.pi / 4)), p[1], round(p[2] + 1.5 * SPOT * math.sin(k * math.pi / 4))] for p in places for k in range(8)]
            ring = [p for p in ring if gap(p, s.config["avoid"]) >= NARROW]
            barren = [p for t, p in self.barren.get(what, ()) if s.now - t < FORGET]
            free = [Beside(p) for p in thin(ring) if not crowded(p) and all(math.dist(p, q) > SPOT for q in barren)]
        if not free:
            return FULL if places else None
        # (A single log left low is not worth the way while there are trees: thin() has the trees first.)
        # (Nor to those two rather than to a stand whose ground nobody has looked at; and where one has just got none, only if there is nowhere else.)
        dry = [p for t, p in self.dry.get(what, ()) if s.now - t < DRY]
        free = [p for p in free if not any(math.dist(p[::2], q[::2]) <= SPOT for q in dry)] or free
        poor = lambda p: tree(what) and bool(self.groves) and tuple(p) not in self.groves
        # (To rubber trees that were tapped last time only when no others are known: it takes them long to fill again.)
        tapped = lambda p: what == RUBBER and bool(self.sap) and all(math.dist(p[::2], q[::2]) > SPOT for q in self.sap)
        free.sort(key=lambda p: 1000 * (poor(p) + tapped(p)) + math.dist(p, base) + min((math.dist(p, s.pos[b]) for b in s.free if b in s.pos), default=0))
        return free[min(tries, len(free) - 1)]

    def standing(self, s, logs):
        """Of the logs seen, those of trees that stand: where a good few can be got from the ground. (Of trees felled near the
        chests the tops are left hanging. Those are the nearest, and to each a way has to be reckoned and built: 32 of them took
        up to twenty minutes, 32 of standing trees two to five.) If there are none, those whose ground was not looked at yet; all of
        them, if there are no others."""
        low, later = [], []
        grove = lambda of: [p for p in of if sum(math.dist(p, q) <= SPOT for q in of) >= GROVE]
        asked, rich = 0, False
        for x, y, z in logs:
            square = x // SPOT, z // SPOT
            when, land = self.lands.get(square, (0, None))
            if land is None or s.now - when > 600:
                # (Asked but till there is one: to look through hundreds of logs for each log took longer than the maps.)
                rich = rich or MAPS <= asked < MOST and bool(grove(low))
                if s.pos and asked < (MAPS if rich else MOST):
                    asked += 1
                    middle = [c * SPOT + SPOT // 2 for c in square]
                    a = self.mod("ground", name=min(s.pos, key=lambda b: math.dist(s.pos[b][::2], middle)), at=middle, radius=SPOT // 2 + 3)
                    land = {(a["west"] + i, a["north"] + k): a["low"] + FIGURES.index(c) for k, row in enumerate(a["rows"]) for i, c in enumerate(row) if c in FIGURES} if a.get("ok") and a.get("rows") else {}
                    self.lands[square] = s.now, land
                elif land is None:
                    later.append((x, y, z))     # (Farther off than all those: next time.)
                    continue
            about = sorted(land[p] for p in ((x + i, z + k) for i in (-3, 0, 3) for k in (-3, 0, 3)) if p in land)
            # (Of the ground under a hut or a crown little is known: one post beside it made a treetop look like a tree.)
            if len(about) >= 5 and y - about[len(about) // 2] <= TALL:
                low.append((x, y, z))
        groves = grove(low)
        self.groves = set(groves) or set(grove(later))
        self.lone = {p for p in low if p not in self.groves}
        # (While there is ground nobody has looked at, a log or two left low are not all there is.)
        return groves + later + [p for p in low if p not in self.groves] or logs

    def near(self, s, j, bodies):
        """Those bodies, the one with the shortest way first; None to wait for one who will be free there sooner than any of
        them could walk. Who has no place to go to, nor anything to fetch, digs where he is: the farthest out goes first."""
        args, base = j.get("args") or {}, s.config["base"]
        place = args.get("near") or args.get("at") or j.get("at") or base
        if not isinstance(place, list) or len(place) != 3 or not all(isinstance(v, (int, float)) for v in place):
            place = base
        walk = lambda b: math.dist(s.pos[b], place) / WALK if b in s.pos else 0
        if j.get("routine") == "gather" and not args.get("near") and all(s.tools[b].have(k) for k in args.get("tools") or () for b in bodies):
            return sorted(bodies, key=lambda b: -walk(b))
        bodies = sorted(bodies, key=walk)
        if bodies and walk(bodies[0]) > SOON:
            # (Only those whose work is at the chests or the machines, for where another will end nobody knows; and each is
            # waited for by one job at a time.)
            for k in s.jobs + s.given:
                who, d = k.get("who"), data(k)
                if k["status"] != "taken" or k.get("routine") not in ("craft", "smelt", "collect", "machine") or who not in s.pos or who in s.awaited or not self.may(s, j, who):
                    continue
                since = 0 if any(k is g for g in s.given) else s.now - k["updated"] / 1000
                left = max(2, (d.get("secs") or 12) - since)
                if since < 2 * (d.get("secs") or 12) + 30 and left + walk(who) + 3 < walk(bodies[0]):
                    s.awaited.add(who)
                    return None
        return bodies

    def tidying(self, s):
        """Nobody has work: one clears the logs left hanging in the treetops, if the runner has a routine for it."""
        if not self.runner or not s.free or s.now - self.tidied < 600:
            return
        self.tidied = s.now
        takes = self.runner.takes("tidy")
        if takes is None or any(j.get("routine") == "tidy" and j["status"] in GOING for j in s.jobs):
            return
        j = self.add(goal="Take down logs left hanging in the trees", routine="tidy", team="production", args={k: s.config["base"] for k in ("near", "store") if k in takes},
                                 data={"urgency": 3 * LATER, "idle": True})
        if j:
            self.assign(s, j)

    def stow(self, s, plan):
        """What a free body still carries is of no use to the others: what is needed goes in the chests first."""
        needed = {k for t in plan.steps.values() for k in t.recipe.takes} | {tidy(k) for j, *_ in s.wishes if j.get("routine") for k in data(j).get("needs") or ()}
        few = CLIMB if any(t.recipe.at == GATHER and tree(t.recipe.args["what"]) for t in plan.steps.values()) else 4
        for body in [*s.free, *s.tied]:
            # (The few blocks that the scripts leave each body for its own safety are not taken from it: `pocket` in scripts/gtnh/body.py.
            # Who fells trees climbs with them, and the next errand may be for logs.)
            what = [i for i, n in s.carried[body].items() if n > (few if i in ("minecraft:dirt@0", "minecraft:cobblestone@0") else 0) and any(self.book.kinds.match(k, i) for k in needed)]
            orders = [{"order": "stow", "what": what, "near": s.config["base"]}] if what else []
            # (Who made pickaxes for all, and found the chests full, has the rest of them in hand: he keeps one. New ones only, as
            # a pickaxe that has learnt something is its owner's.)
            if s.tools[body].have(PICK) > 1 and not s.level.get(body) and body not in s.worn and s.room:
                orders += [{"order": "stow", "what": PICK, "near": s.config["base"]}, {"order": "fetch", "what": PICK, "count": 1, "near": s.config["base"]}]
            mending = False
            # (Worn out, it would lie in his pack for good. By name, as the mod does not say what the head is made of.)
            for piece in {PIECES.get(name.split(" ")[0]) for name in s.worn.get(body, ())} - {None}:
                # (Not again at once if it did not help.)
                if s.places.get(STATION) and s.chest.have(piece) and s.now - self.mended.get(body, -PATIENCE) >= PATIENCE:
                    mending = True
                    s.chest.take(piece, 1)
                    orders += [{"order": "fetch", "what": piece, "count": 1, "near": s.config["base"]}, {"order": "mend", "with": piece, "below": MEND + 1, "near": s.places[STATION][0], "anyway": True}]
            key = "stow " + body
            if not orders or s.slots == 0 or any(data(j).get("step") == key and (j["status"] == "blocked" or j["status"] == "dropped" and (j.get("note") or "").startswith(NOROOM) and s.now - j["updated"] / 1000 < FULLY) for j in s.jobs):
                # (He has other work meanwhile: with new chests on the way there is room for what he brings.)
                continue
            old = s.left.pop(key, None)
            q = dict(goal=("%s puts away %s" % (body, self.some({i: s.carried[body][i] for i in what}) or ("a worn tool, mended" if mending else "the pickaxes he has too many")))[:200], routine="rounds", team="production",
                     args={"orders": orders}, data={"step": key, "tries": s.tried.get(key, 0)})
            j = self.post(id=old[0]["id"], expect="open", **q) if old else self.add(**q)
            if j and self.assign(s, j, [body], own=True) and mending:
                self.mended[body] = s.now

    # ------------------------------------------------------------------------------------------ in words

    def name(self, kind):
        return self.book.kinds.labels.get(kind) or kind.replace("minecraft:", "")

    def some(self, things):
        return ", ".join("%s %s" % ("%g" % round(n, 2), self.name(k)) for k, n in things.items())

    def does(self, r, runs):
        made = self.some({k: n * runs for k, n in r.out.items()})
        return {GATHER: "Gather ", HAND: "Craft ", FURNACE: "Smelt ", **dict.fromkeys(CASTING, "Cast "), FILL: "Fill "}.get(r.at, "Make in the %s: " % r.at) + made

    # ------------------------------------------------------------------------------------------ for good

    def run(self, rest=2):
        # (Without a pause a long book took 5 to 30 ms of each tick, and those are the agents'.)
        down, self.patience, self.pause = None, 3, 0.15
        while True:
            try:
                self.world.beat()
                self.tick()
                down = None
            except Down as e:
                if str(e) != down:
                    self.log("waiting: %s" % e)
                down = str(e)
            except Exception as e:
                # (Sixteen agents would stand still for one odd answer. The next round looks at everything anew.)
                if repr(e) != down:
                    traceback.print_exc()
                    self.log("this round broke off, the next one begins afresh: %r" % e)
                down = repr(e)
            # (With time warped more happens in a second.)
            time.sleep(max(0.25, rest * min(1, 20 / self.pace)) if down is None else 5)


FIGURES = "0123456789abcdefghijklmnopqrstuvwxyz"     # a height on the mod's map of the ground


def gap(p, boxes):
    """How many blocks a place is from the nearest stretch that is kept away from (0: in it), the longer way of the two."""
    return min((max(b[0] - p[0], p[0] - b[2], b[1] - p[2], p[2] - b[3], 0) for b in boxes), default=math.inf)


def dug(args):
    """The stretches of ground, [x0, z0, x1, z1], that a `stair`, `tunnel` or `vein` with these arguments leads through. (What is no
    place is for the routine to refuse.)"""
    try:
        return _dug(args)
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        return []


def _dug(args):
    out = []
    for a in (args, *(args.get("stairs") or ())):
        if a.get("box"):
            x0, z0, x1, z1 = a["box"]
            out.append((min(x0, x1), min(z0, z1), max(x0, x1), max(z0, z1)))
        elif len(a.get("at") or ()) == 2:
            x, z = a["at"]
            out.append((x - 4, z - 2, x + 4, z + 2))
    way = args.get("way") or ()
    for (a, _, b), (c, _, d) in zip(way, (*way[1:], *way[-1:])):
        out.append((min(a, c), min(b, d), max(a, c), max(b, d)))
    return out + [(o["ore"][0], o["ore"][2]) * 2 for o in args.get("ores") or ()]


def meets(a, b):
    """Whether two stretches of ground have a block in common."""
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def thin(places):
    """Of places, the first and each that is farther than a spot's width from those kept already."""
    out = []
    for p in places:
        if all(math.dist(p, q) > SPOT for q in out):
            out.append(p)
    return out


def chunk(p):
    return int(p[0] // 16), int(p[2] // 16)


def apart(c, d):
    """How many chunks two chunks are from each other, the longer way."""
    return max(abs(c[0] - d[0]), abs(c[1] - d[1]))


def banks(places, count, base):
    """[(where, how many)]: the furnaces in groups that stand together."""
    if not places:
        return [(base, count)] if count else []
    left, out = [list(p) for p in places], []
    while left:
        group = [left.pop(0)]
        for p in group:
            near = [q for q in left if math.dist(p, q) <= APART]
            left = [q for q in left if q not in near]
            group += near
        out.append((group[0], len(group)))
    return out


def cost(takes, runs):
    return {k: math.ceil(runs * q - 1e-9) for k, q in takes.items()}


def span(seconds):
    m = round(seconds / 60)
    return "%d s" % seconds if seconds < 60 else "%d min" % m if m < 60 else "%d h %02d min" % divmod(m, 60)


def stand(config, machines):
    """Write down machines [{name, at}] that stand now; without a place (the way to another dimension) it is only there."""
    for m in machines:
        known = config.setdefault("machines", {}).setdefault(m["name"], {})
        if m.get("at"):
            known.setdefault("at", [])
            known["at"] += [m["at"]] if m["at"] not in known["at"] else []
        else:
            known["count"] = 1
