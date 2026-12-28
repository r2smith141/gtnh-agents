"""One agent's body, as a script has it in hand. Every call is one of the mod's orders, which knows only what the agents
have seen; a call that fails raises Failed (attempt() gives the answer instead). Reloaded when changed, as routines are."""
import asyncio
import contextlib
import json
import pathlib
import re
import time

from gtnh.outcome import Failed, classify, lacks

# Not for scripts: who is in the world, and the reads made for testing the mod.
_KEPT = {"spawn", "despawn", "region", "made", "tell", "agents"}


def near(a, b, far):
    return max(abs(a[0] - b[0]), abs(a[2] - b[2])) <= far


_wells = {}     # {port: what its water.json said last}
WORLDS = pathlib.Path(__file__).resolve().parents[2] / "brain" / "worlds"
# What sets out for somewhere, and may break a way there.
WALKS = {"goto", "fetch", "stow", "gather", "craft", "smelt", "mend", "break", "place"}
ORE = re.compile(r"(?:[:._]|block|[a-z](?=O))[oO]res?\d*$")   # (An ore block, by its id.)
LEVELS = {"wooden": 0, "golden": 0, "stone": 1, "iron": 2, "diamond": 3}   # (Of the plain pickaxes, which tell of none.)
NUMBERED = re.compile(r"(TConstruct:\w+)@(\d+)")     # (A tool by its wear.)
HIDDEN = re.compile(r"is not in sight$")    # (Not one with an advice after it: "go to where it is first".)
FOOD = "any:food"
# By the pack's Spice of Life: of the last 20 things eaten a food gives all it has till it is among them four times, then an eighth less for
# each time more, and it takes as much longer to eat. (Whoever has eaten of more than five food groups lately is spared that.)
LATELY, OFTEN = 20, 4
SORTS, EACH = 4, 2    # (So many sorts of food are taken along, and so many of each.)
COOKED = re.compile(r"grilled|roast|baked|cooked|steamed|fried|toast|bread|popcorn|pie|cake|cookie|pizza|sandwich|waffle|soup|stew|wrap|salad|pasta|jelly", re.I)
GRAIN = re.compile(r":(barley|oats|rye|corn|rice|wheat|millet|sorghum|sesameseeds|cotton)(Item|Food)?@", re.I)
UNFIT = re.compile(r"raw(Item)?@|_raw@|rotten|poison|spider_eye|zombie|^minecraft:(porkchop|beef|chicken|fish|golden_\w+)@", re.I)   # (Or too good for it.)
_foods = set()      # (Every kind that can be eaten, once the mod has said.)
HOLD = 5       # (Seconds before a way home is looked for once more: others see more of the place meanwhile, or are out of it.)
# What wears with use, and has another number each time: not a thing gained, though the count says so.
WEARS = re.compile(r":(?:\w*(?:pickaxe|shovel|hatchet|axe|mattock|hammer|excavator|hoe|sword)|gt\.metatool\.\d+)(?:@\d+)?$", re.I)
POCKET = "minecraft:dirt|minecraft:cobblestone"
QUIET, LOOK = 150, 5  # (Seconds at the place without one more of what is gathered, and it is given up; how often that is looked at.)
COUNT = re.compile(r"\((\d+) of \d+\)$")
LOW, FULL = 200, 280  # (Ticks of breath, 300 when full: below the first he leaves his work and comes up, till he has the second again.)
WATER = re.compile(r"water|kelp|coral|sea_?grass|algae", re.I)
LOOSE = {"minecraft:gravel", "minecraft:clay", "minecraft:sand"}  # (What lies in the beds of lakes and ponds.)
DEEP = 8              # (So many blocks up it is looked for water.)
NEAREST = re.compile(r"the nearest a body gets is (-?\d+) (-?\d+) (-?\d+)")
HOLLOW = re.compile(r"cauldron|hopper", re.I)   # (Who walks over one falls in, and no way is found over its rim: seen in the game.)
WALLED, FEW = re.compile(r"even breaking through \((\d+) cells looked at\)"), 12  # (So few: he stands in something that hides all about him.)
SOFT = re.compile(r"leaves|foliage|grass(?!_?block)|plant|flower|vine|sapling|shrub|bush|fern|web|reed|ivy|moss", re.I)
SOLID = re.compile(r"^minecraft:(grass|reeds)$|stone|dirt|log|wood|plank|crop|pot$|planter", re.I)     # (Nor what is grown: sugar cane, `pameggplantCrop`.)
LIGHT = 0.3           # (As hard as leaves are at most: a plant has 0, but `bopGrass` is ground, with 0.6.)
BAD = re.compile(r"lava|water|fire|cactus|web|cauldron|hopper", re.I)
PART = ("got", "gained", "lost", "took", "put", "made", "times")  # (What tells that an order was done in part: all of it again would be too much.)
GOING = re.compile(r"^going to \S+ at (-?\d+) -?\d+ (-?\d+) ")
EARTH = "minecraft:dirt"
NONE_LEFT = re.compile(r"^no more \S+ within \d+ blocks$")      # (The mod says more where there was some he could not use, or that is somebody's.)


class Body:

    def __init__(self, line, name, run=None, result=None):
        self.line, self.name, self.run = line, name, run
        self.result = result if result is not None else run.result if run else {}

    async def do(self, routine, /, **args):
        """Another routine, as a part of this one: what came of it."""
        part = Body(self.line, self.name, self.run, {})
        back = await self.run.routines.bind(routine, args)(part)
        return {**part.result, **(back or {})}

    def memory(self, name):
        """Something all the routines of this server's bodies know together, and keep: a dict, changed in place."""
        return self.run.memory.setdefault(name, {})

    @contextlib.asynccontextmanager
    async def turn(self, at, most=60):
        """Alone at a table whose window is one for all: what one lays in it another would take out. async with body.turn("tool station"):
        Hold it for one piece of work, not for a whole job. Who has it for more than 'most' seconds has left it, or is dead. For work that
        takes longer: as beat, and beat() now and then says that he is at it still."""
        turns = self.memory("turns")  # {at: {"who", "since"}}
        while (t := turns.get(at)) and t["who"] != self.name and time.time() - t["since"] < most:
            await self.sleep(0.5, f"the {at} to be free")
        mine = turns[at] = {"who": self.name, "since": time.time()}
        try:
            yield lambda: mine.update(since=time.time())
        finally:
            if turns.get(at) is mine:
                del turns[at]

    # ---- orders

    def well(self):
        """Where this world's water is taken, if somebody has said: brain/worlds/<server>/water.json, {"at": [x, y, z], "range": 4, "radius": 14,
        "more": [[x, y, z], ...], "not": [x0, z0, x1, z1]}. `more`: where next, once a place is used up. "there": [{"box": [x0, z0, x1, z1], "at", "more"}]: who stands in that box takes it
        there instead (a hall far from the camp, with a lake of its own). Read anew each time, so a change counts at once. (No water flows back here where a bucket took some, and
        the nearest was beside the field.)"""
        try:
            port = self.line._out.get_extra_info("peername")[1] - 1000
        except (AttributeError, TypeError, IndexError):
            return None
        file = WORLDS / f"127.0.0.1-{port}" / "water.json"
        try:
            _wells[port] = json.loads(file.read_text(encoding="utf-8")) if file.exists() else None
        except ValueError:      # (Just being written, or a comma too many: what it said before. Else every order of every script would fail.)
            if port not in _wells:
                raise Failed(f"{file} cannot be read: mend it, or take it away", "other")
        return _wells[port]

    async def _use(self, args):
        """A `use`, and its answer. Of water: at the place told and no other, or at the next one told when there is none left. Those used up
        are kept in mind, and are asked again only once all of them are."""
        well = self.well()
        if not well:
            return await self._sent("use", args)
        if "water" not in str(args.get("on")):
            at, no, what = args.get("at"), well.get("not"), str(args.get("with"))
            if at and no and "ucket" in what and not re.search(r"water|lava|concrete", what, re.I) and no[0] <= at[0] <= no[2] and no[1] <= at[2] <= no[3]:
                return {"ok": False, "kind": "args", "error": f"no bucket is filled at {at}: that is the field's water. It is taken at {well['at']}"}
            return await self._sent("use", args)
        if well.get("there") and (pos := (await self._asked("state", {})).get("pos")):
            well = {**well, **next(({"more": (), **t} for t in well["there"] if t["box"][0] <= pos[0] <= t["box"][2] and t["box"][1] <= pos[2] <= t["box"][3]), {})}
        # (By its name in words: what the routines know together is written to a file as JSON, where no key may be a list.)
        dry, places = self.memory("dry") if self.run is not None else {}, {" ".join(map(str, p)): p for p in (well["at"], *well.get("more", ()))}
        if all(k in dry for k in places):
            for k in places:
                dry.pop(k)
        want, done, end = args.get("times", 1), {"times": 0, "at": [], "gained": {}, "lost": {}}, None
        for name, place in [(k, p) for k, p in places.items() if k not in dry]:
            a = await self.attempt("goto", to=list(place), range=well.get("range", 4))    # (With all that helps who stands in a plant or a cauldron.)
            if not a.get("ok"):
                # (No way to it now does not make it a dry one: whoever comes next tries it again.)
                end = {**a, "error": f"no way to where water is taken, and none is taken elsewhere: {a.get('error')}"}
                if a.get("kind") in ("died", "busy"):
                    break
                continue
            ask = {**args, "radius": well.get("radius", 14), **({"times": want - done["times"]} if done["times"] else {})}
            end = await self._sent("use", ask)
            if NONE_LEFT.search(str(end.get("error"))) and not end.get("times"):
                await self.sleep(1, "a look about for water")       # (He has only just come, and may not have seen it yet.)
                end = await self._sent("use", ask)
            for k in ("gained", "lost"):
                for i, n in (end.get(k) or {}).items():
                    done[k][i] = done[k].get(i, 0) + n
            done["times"] += end.get("times") or 0
            done["at"] += end.get("at") or []
            if end.get("ok") or not str(end.get("error")).startswith("no more "):
                break
            # (Water he saw and could not use, for somebody was quicker or stood before it, is no sign that there is none.)
            if NONE_LEFT.search(end["error"]):
                dry[name] = time.time()
        if not end.get("ok") and all(k in dry for k in places):
            end = {**end, "error": f"{end['error']}. NO WATER IS LEFT AT ANY PLACE TOLD ({', '.join(str(list(p)) for p in places.values())}): none flows back, so a fresh shore is to be named in water.json"}
        return {**end, **done} if done["times"] else end

    async def _best_twin(self, id, meta):
        """A Tinkers' tool's number is its wear, so two just mended have the same, and `equip` takes the first of them: one too weak for the
        ore, where another could do it. Then the one that breaks the most is taken by its slot."""
        s = await self._asked("state", {})
        twins = [i for i in s.get("inventory") or [] if i.get("id") == id and i.get("meta") == meta and "HarvestLevel" in (t := i.get("tool") or {}) and not t.get("Broken") and 0 <= i.get("slot", -1) < 36]
        level = lambda i: int(i["tool"]["HarvestLevel"])
        held = next((i for i in twins if i["slot"] == s.get("held")), None)
        if held and (best := max(twins, key=level)) and level(best) > level(held):
            if best["slot"] < 9:
                await self._asked("select", {"slot": best["slot"]})
            else:   # (As by the number key over it: the two change places. In his own window: in a chest's the same number is a slot of the chest.)
                if not (s.get("window") or {}).get("own", True):
                    await self._asked("close", {})
                await self._asked("click", {"slot": best["slot"], "button": held["slot"], "mode": 2})

    async def _pick_to_hand(self, at):
        """Before a `dig` of an ore: a pickaxe that gets its drop to hand, for the mod digs with whatever is held, and one was left with a
        stone in his hand and dug redstone for nothing. The Tinkers' one that is held, if it does, for whoever took it may be sparing another
        that is nearly worn; or else the best carried. None if the dig may go on, or the answer in its place: no pickaxe, or one too weak (a
        dig of one tick tells it of a Tinkers' pickaxe: 1000 ticks and more for each point of hardness), or it came out at the trial."""
        b = await self._asked("block", {"at": list(at)}) if at else {}
        if not ORE.search(b.get("id") or ""):
            return None
        s = await self._asked("state", {})
        have = [(int(t["HarvestLevel"]) if "HarvestLevel" in t else LEVELS.get(i["id"].split(":")[-1].split("_")[0], 0), t.get("TotalDurability", 0) - t.get("Damage", 0), i)
                for i in s.get("inventory") or [] if i["id"].endswith("pickaxe") and not (t := i.get("tool") or {}).get("Broken")]
        held = next((i for i in s.get("inventory") or [] if i.get("slot") == s.get("held")), {"id": ""})
        lost = f"nothing carried gets the drops of {b['id']} at {list(at)}: %s (\"anyhow\": true digs it for nothing)"
        if not have and "metatool" not in held["id"]:
            return {"ok": False, "kind": "tool", "error": lost % "no pickaxe"}
        best = max(have, key=lambda h: h[:2])[2] if have else held
        first = [held] if any(i is held and "HarvestLevel" in (i.get("tool") or {}) for *_, i in have) else []
        hard = b.get("hardness") or 0
        for i in first + [best] * (best not in first):
            if i is not held and not (a := await self.attempt("equip", what=f"{i['id']}@{i['meta']}" if "meta" in i else i["id"])).get("ok"):
                return a
            a = await self._asked("dig", {"at": list(at), "ticks": 1})
            if a.get("ok"):
                return a
            n = re.search("would take ([0-9]+) ticks", a.get("error") or "")
            if not n or int(n[1]) <= (100 * hard if hard else 1000):
                return None
        return {"ok": False, "kind": "tool", "error": lost % f"the pickaxe is too weak ({n[1]} ticks)"}

    async def _round_the_field(self, order, args):
        """No way is broken through a field: `fields` in the same file, [{"box": [x0, z0, x1, z1], "out": [x, y, z]}]. Who is in one or goes to
        one goes on foot only; and who is in the water of one swims to its `out` first. (The mod does not spare crops there: from the water
        `goto` found no way for them, and began to break one.) (args, answer) as above."""
        fields = (self.well() or {}).get("fields")
        if not fields:
            return args, None
        inside = lambda p, f: f["box"][0] <= p[0] < f["box"][2] + 1 and f["box"][1] <= p[-1] < f["box"][3] + 1
        at = (await self._asked("state", {})).get("pos")
        here = next((f for f in fields if at and inside(at, f)), None)
        if here:
            cell = [int(v // 1) for v in at]
            if "water" in str((await self._asked("block", {"at": cell})).get("id")):
                a = await self.attempt("goto", to=here["out"], range=1, walk=True)
                if not a.get("ok"):
                    return args, {**a, "error": f"he is in the water of a field, and nothing is broken there: no way to its bank at {here['out']}: {a.get('error')}"}
        to = args.get("to")
        if order == "goto" and to and (here or any(inside(to, f) for f in fields)):
            args = {**args, "walk": True}
        return args, None

    async def attempt(self, order, /, **args):
        """An order, and its answer whatever it is: "ok", and "error" with "kind" when it is false."""
        if order in _KEPT:
            raise Failed(f"'{order}' is not for scripts", "args")
        if order == "chat" and str(args.get("text", "")).lstrip().startswith("/"):
            raise Failed("scripts give no commands", "args")
        args = {k.rstrip("_"): v for k, v in args.items() if v is not None}
        if order == "use":
            return await self._use(args)
        return await self._sent(order, args)

    async def _sent(self, order, args):
        if order == "dig" and not args.pop("anyhow", False) and "ticks" not in args:
            if done := await self._pick_to_hand(args.get("at")):
                return done
        if order in WALKS and not args.get("walk"):
            args, no = await self._round_the_field(order, args)
            if no:
                return no
        a = await self._asked(order, args)
        if order == "equip" and a.get("ok") and (m := NUMBERED.fullmatch(str(args.get("what")))):
            await self._best_twin(m[1], int(m[2]))
        for _ in range(3):
            # (Redstone ore lights up when it is struck, which is another block to the mod: the same one is struck again.)
            if order != "dig" or a.get("ok") or "changed under the dig" not in str(a.get("error")) or "redstone_ore" not in str((await self._asked("block", {"at": args["at"]})).get("id")):
                break
            a = await self._asked(order, args)
        for _ in range(3):
            # (Somebody walks between him and the machine: over in a moment, and the mod says so before it touches anything. More than one
            # `times` may have been done in part. He does not walk for it: that is for the script to say.)
            if a.get("ok") or not (order == "tend" or order == "use" and args.get("at") and args.get("times", 1) == 1) or not HIDDEN.search(str(a.get("error"))):
                break
            await self.sleep(1, "a clear view")
            a = await self._asked(order, args)
        if (m := NEAREST.search(str(a.get("error")))) and await self._hop([int(v) for v in m.groups()]) and not any(a.get(k) for k in PART):
            a = await self._asked(order, args)
        for _ in range(3):      # (What the first opens to view may be more of the same.)
            if not ((m := WALLED.search(str(a.get("error")))) and int(m.group(1)) <= FEW and await self._clear()) or any(a.get(k) for k in PART):
                break
            a = await self._asked(order, args)
        return a

    async def _clear(self):
        """The plants and leaves he stands in, and those before his face, broken: a tall one at the height of the eyes hides everything,
        and no way is found through what nobody has seen. Whether anything was broken."""
        at = (await self._asked("state", {})).get("pos")
        if not at:
            return False
        x, y, z = (int(v // 1) for v in at)
        async def soft(c):
            b = await self._asked("block", {"at": list(c)})
            id = b.get("id") or ""
            return bool(SOFT.search(id)) and not SOLID.search(id) and (0 <= b.get("hardness", 9) <= LIGHT or id.endswith("web"))
        async def lava(c):
            beside = [(c[0] + a, c[1] + b, c[2] + d) for a, b, d in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0))]
            return any(["lava" in str((await self._asked("block", {"at": list(n)})).get("id")).lower() for n in beside])
        broke = 0
        # (His own two cells first. Never what he stands on.)
        for cells in ([(x, y + 1, z), (x, y, z)], [(x + a, y + up, z + b) for up in (1, 0) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))]):
            for c in cells:
                if await soft(c) and not await lava(c):
                    broke += (await self._asked("dig", {"at": list(c)})).get("ok") is not False
            if broke:
                await self.sleep(0.6, "a look about")
                return True
        return False

    async def _hop(self, cell):
        """Out of a cauldron he stands in, by a jump over its rim. Whether he is out."""
        async def stands():
            return [int(v // 1) for v in (await self._asked("state", {})).get("pos") or ()]
        block = lambda x, y, z: self._asked("block", {"at": [x, y, z]})
        if await stands() != cell or not HOLLOW.search((await block(*cell)).get("id") or ""):
            return False
        x, y, z = cell
        if not (await block(x, y + 1, z)).get("air") or not (await block(x, y + 2, z)).get("air"):
            return False
        for dx, dz, yaw in (1, 0, -90), (-1, 0, 90), (0, 1, 0), (0, -1, 180):
            side = [await block(x + dx, y + up, z + dz) for up in (2, 1, 0, -1)]
            floor = next((b for b in side[2:] if not b.get("air")), None)
            # (Only to where all of it has been seen, and he lands a block lower at most.)
            if not all(b.get("seen") for b in side) or not (side[0].get("air") and side[1].get("air")) or floor is None or BAD.search(floor.get("id") or ""):
                continue
            await self._asked("look", {"yaw": yaw, "pitch": 0})
            await self._asked("hold", {"forward": 1, "jump": True, "ticks": 14})
            if await stands() != cell:
                return True
        return False

    async def _asked(self, order, args):
        began, a = time.monotonic(), {}
        try:
            a = await self.line.order(order, **{**args, "name": self.name})
            if a.get("ok") is False:
                a.setdefault("kind", classify(a.get("error")))
                if order == "craft":
                    a["lacks"] = lacks(a["error"])
        finally:
            if self.run is not None and self.run.note:
                self.run.note({"run": self.run.id, "body": self.name, "order": order, "args": args, "took": round(time.monotonic() - began, 2),
                               "ok": a.get("ok"), **({"kind": a["kind"], "error": a.get("error")} if "kind" in a else {})})
        if a.get("kind") == "died":
            raise Failed("died", "died", answer=a)
        if order == "gather" and "gained" in a:
            a["gained"] = {k: n for k, n in a["gained"].items() if not WEARS.search(k)}
        return a

    async def order(self, order, /, **args):
        a = await self.attempt(order, **args)
        if a.get("ok") is False:
            raise Failed(a.get("error"), a["kind"], lacks(a.get("error")), a)
        return a

    def __getattr__(self, order):
        """Any other order of the mod by its name: body.collect(range=8), body.interact(entity=12)."""
        if order.startswith("_"):
            raise AttributeError(order)
        return lambda **args: self.order(order.rstrip("_"), **args)

    # ---- moving and looking

    async def goto(self, to, range=None, **more):
        return await self.order("goto", to=list(to), range=range, **more)

    async def reach(self, block):
        """To where the block can be touched."""
        return await self.order("goto", block=list(block))

    async def look_at(self, at):
        return await self.order("look", at=list(at))

    async def block(self, at, machine=None):
        return await self.order("block", at=list(at), machine=machine)

    async def find(self, what, radius=None, limit=None, **more):
        """The nearest of a kind seen: [{"at", "id", "meta", "distance"}, ...]; empty if none."""
        return (await self.order("find", what=what, radius=radius, limit=limit, **more))["nearest"]

    # ---- hands

    async def dig(self, at):
        """One block within reach, with what is in hand; an ore with the best pickaxe, or not at all. (break_ goes to it, takes the right tool, picks up what drops.)"""
        return await self.order("dig", at=list(at))

    async def break_(self, at, **more):
        return await self.order("break", at=list(at), **more)

    async def place(self, at, what, **more):
        return await self.order("place", at=list(at), what=what, **more)

    async def use(self, at=None, **more):
        return await self.order("use", at=list(at) if at else None, **more)

    async def equip(self, what):
        return await self.order("equip", what=what)

    async def click(self, slot, button=0, mode=0):
        return await self.order("click", slot=slot, button=button, mode=mode)

    # ---- things

    async def state(self):
        return await self.order("state")

    async def counts(self, kinds):
        """How many of each of these kinds are carried: {kind: n}."""
        c = (await self.order("count", what=list(kinds)))["carried"]
        return {k: c[k.strip()] for k in kinds}

    async def count(self, kind):
        return (await self.counts([kind]))[kind]

    async def stock(self, store, *what, radius=16):
        """What is carried and what the chests about a place were last seen to hold: ({kind: n}, {kind: n}, the answer)."""
        a = await self.order("count", what=list(what), store=list(store), radius=radius)
        return a["carried"], a["stored"], a

    async def pulse(self):
        """Its place, health, food, what it carries ({id@meta: n}) and how many slots are free."""
        return (await self.line.order("pulse"))["agents"][self.name]

    async def view(self):
        """How many blocks round a body the server keeps the world (its view-distance); None from a mod that does not say."""
        return (await self.line.order("pulse")).get("view")

    async def free_slots(self):
        return (await self.pulse())["free"]

    async def gather(self, what, count, **more):
        return await self.order("gather", what=what, count=count, **more)

    async def air(self):
        """The ticks of breath left. (Asked past the log of orders: it is looked at every few seconds.)"""
        return (await self.line.order("state", name=self.name)).get("air", 300)

    async def breath(self):
        """Whether he was short of air, and has come up for it: whatever he was at is stopped (idle, a body swims up by itself)."""
        if await self.air() >= LOW:
            return False
        await self.attempt("stop")
        self.say("coming up for air")
        for _ in range(40):
            await self.sleep(1, "air")
            if await self.air() >= FULL:
                break
        return True

    async def under_water(self, at, wet):
        """Whether water stands on a block or over the ones beside it, or it is not known what does. 'wet': those found so, kept by the caller."""
        x, y, z = at
        if tuple(at) in wet or (x, y + 1, z) in wet:
            wet.add(tuple(at))
            return True

        async def over(dx, dz):
            for up in range(1, DEEP + 1):
                b = await self.line.order("block", name=self.name, at=[x + dx, y + up, z + dz])
                kind = b.get("id") or ""
                if WATER.search(kind) or not dx and not dz and (b.get("seen") is False or not kind):
                    return True
                if b.get("air") or kind.split("@")[0] not in LOOSE:
                    return False
            return False
        # (All five at once: an answer takes a tick, and with two hundred in sight he would stand so long that he is taken for stuck.)
        if any(await asyncio.gather(*(over(*d) for d in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))))):
            wet.add(tuple(at))
            return True
        return False

    async def dry(self, what, count, want=None, near=None, radius=64, y=None, heard=None, keep=None):
        """Gravel, sand or clay with no water on it, at whatever height, block by block; an answer like that of `get`. The mod's `gather`
        takes the nearest it knows of, and that may be a pond's floor: one came up from under three deep of water with a quarter of
        his breath. 'keep': a function that says of a place whether it may be dug."""
        if near:
            await self.come_to(near)
        before = (await self.pulse())["carries"]
        had = await self.count(want) if want else 0
        got = broken = short = since = blind = 0
        bad, wet, error, kind = set(), set(), None, None
        while got < count:
            await self.breath()     # (What is broken in less than two seconds is over before it is looked at below.)
            pos = (await self.pulse())["pos"]
            seen = (await self.attempt("find", what=what, radius=96, limit=200, y=y)).get("nearest") or ()
            hits = [h["at"] for h in seen if not h.get("built") and tuple(h["at"]) not in bad and (not near or max(abs(h["at"][0] - near[0]), abs(h["at"][2] - near[2])) <= radius)
                    and (not keep or keep(h["at"]))]
            # (The nearest first, and of a heap the uppermost.)
            hits.sort(key=lambda c: abs(c[0] - pos[0]) + abs(c[2] - pos[2]) + abs(c[1] - pos[1]))
            known, at = {tuple(c) for c in hits}, None
            for c in hits:
                while (c[0], c[1] + 1, c[2]) in known:
                    c = [c[0], c[1] + 1, c[2]]
                if not await self.under_water(c, wet):
                    at = c
                    break
            if at is None:
                error, kind = f"no more {what} has been seen within {radius} blocks but what lies under water ({len(hits)})", "unseen"
                break
            order = asyncio.ensure_future(self.attempt("break", at=at, ticks=800))
            choked = False
            try:
                while not (await asyncio.wait({order}, timeout=2))[0]:
                    if await self.breath():
                        choked = True
                        break
                a = await order
            finally:
                order.cancel()
            if choked:
                # (Wherever it lies, the way to it is under water.)
                bad.add(tuple(at))
                short += 1
            elif a.get("ok"):
                broken, short, blind = broken + 1, 0, 0
            elif a.get("kind") in ("busy", "args"):
                error, kind = a.get("error"), a["kind"]
                break
            elif "in sight" in str(a.get("error")) and blind < 20:
                # (Grass before it, or the ground: that says nothing of the next one.)
                bad.add(tuple(at))
                blind += 1
            else:
                bad.add(tuple(at))
                short += 1
            was, got = got, max(0, await self.count(want) - had) if want else broken
            since = 0 if got > was else since + bool(a.get("ok"))
            if heard:
                heard(got)
            if since >= 72:
                error, kind = f"{broken} {what} broken and no {want} came of the last {since}", "unseen"
                break
            if short >= 5:
                error, kind = f"five of {what} one after another could not be got: {a.get('error') or 'under water'}", "unreachable"
                break
            if not await self.free_slots():
                error, kind = "the hands are full", "full"
                break
        carries = (await self.pulse())["carries"]
        gained = {k: n - before.get(k, 0) for k, n in carries.items() if n > before.get(k, 0) and not WEARS.search(k)}
        out = {"ok": error is None, "got": got, "broken": broken, "gained": gained}
        return out if error is None else {**out, "error": error, "kind": kind, **({"stalled": True} if kind == "unreachable" else {})}

    async def watched(self, what, count, want=None, quiet=QUIET, bare=None, heard=None, **more):
        """`gather`, stopped when nothing new comes of it: who climbs, digs and lays blocks about a treetop looks busy for as long as he
        likes. The way to the place does not count, nor the way to the next block as long as it gets shorter (twice 'quiet' at the most).
        'quiet': the seconds, more for what takes long to break; 'bare': the seconds for one who has no blocks to climb with; 'heard'
        is told how many there are so far. Stopped so, the answer has "stalled", and what was got till then."""
        before = (await self.pulse())["carries"]
        had = await self.counts([want, what]) if want else {}
        order = asyncio.ensure_future(self.attempt("gather", what=what, count=count, want=want, **more))
        last = gain = time.monotonic()
        best, most, there, ways = 0, had.get(what, 0), False, {}
        try:
            while not (await asyncio.wait({order}, timeout=LOOK))[0]:
                try:
                    p, now = await self.pulse(), time.monotonic()
                except KeyError:
                    continue    # (Out of the world just now: the order's own answer says why.)
                doing = p.get("doing") or ""
                choked = await self.breath()
                if m := COUNT.search(doing):
                    there = True
                    if int(m.group(1)) > best:
                        best, last, gain = int(m.group(1)), now, now
                        if heard:
                            heard(best)
                there = there or doing.startswith("picking up")     # (That tells of no number, and may go on without one.)
                if not there and not choked:
                    last = gain = now
                    continue
                if want and (n := (await self.counts([what]))[what]) > most:
                    # (Gravel that gave no flint is work done too.)
                    most, last, gain = n, now, now
                if m := GOING.search(doing):
                    to = int(m.group(1)), int(m.group(2))
                    left = max(abs(p["pos"][0] - to[0]), abs(p["pos"][2] - to[1]))
                    if left > 6 and left < ways.get(to, 1e9) - 2:
                        ways[to], last = left, now
                most_quiet = min(quiet, bare) if bare and not await self.count(POCKET) else quiet
                if not choked and now - last < most_quiet and now - gain < 2 * quiet:
                    continue
                await self.attempt("stop")
                a = await order
                if a.get("ok") or "gained" in a:
                    return a    # (It was over just then.)
                carries = (await self.pulse())["carries"]
                gained = {k: n - before.get(k, 0) for k, n in carries.items() if n > before.get(k, 0) and not WEARS.search(k)}
                got = max(0, await self.count(want) - had[want]) if want else best
                return {"ok": False, "kind": "unreachable", "stalled": True, "got": got, "broken": best, "gained": gained,
                        "error": f"he ran short of air at {' '.join(str(round(v)) for v in p['pos'])}, it was {doing or 'at nothing'}" if choked else f"nothing new of {want or what} in {round(now - gain)} s at {' '.join(str(round(v)) for v in p['pos'])}, it was {doing or 'at nothing'}"}
            return await order
        finally:
            order.cancel()

    async def get(self, what, count, want=None, **more):
        """`gather`, `watched`, its answer whatever it is. The mod gives up after two dozen blocks that gave nothing of what was wanted, but a
        tenth of all gravel gives flint, and two dozen in every twelve give none: only after 72 is it said that none comes."""
        broken, dug = 0, {}
        while True:
            a = await self.watched(what, count, want, **more)
            broken += a.get("broken") or 0
            for k, n in (a.get("gained") or {}).items():
                dug[k] = dug.get(k, 0) + n
            a = {**a, "broken": broken, "gained": dug}
            if a.get("ok") or a.get("got") or a.get("stalled") or broken >= 60 or "came of them" not in a.get("error", ""):
                return a

    async def craft(self, what, count=1, **more):
        return await self.order("craft", what=what, count=count, **more)

    async def tend(self, at, **more):
        return await self.order("tend", at=list(at), **more)

    async def come_to(self, place, far=6):
        """Near a place, if it is not near already. (What is far off is not loaded, and its chests are not known of.)"""
        left = None
        while not near(pos := (await self.pulse())["pos"], place, far):
            # (An order walks 2400 ticks at the most, some 400 blocks: from further off it is given again, as long as it brings him nearer.)
            now = max(abs(pos[0] - place[0]), abs(pos[2] - place[2]))
            if left is not None and now > left - 16:
                raise Failed(a["error"], a["kind"], answer=a)
            left, a = now, await self.attempt("goto", to=list(place), range=3)
            if a.get("ok") is not False:
                return
            if a["kind"] != "time":
                raise Failed(a["error"], a["kind"], answer=a)

    async def fetch(self, store, take, radius=16):
        """Out of the chests about a place: take is {kind: how many}. What was got, though it be less: {id@meta: n}."""
        take = [{"what": k, "count": n} for k, n in take.items() if n > 0]
        if not take:
            return {}
        a = await self.attempt("fetch", take=take, near=list(store), radius=radius)
        if a.get("ok") is False and a["kind"] not in ("missing", "full"):
            raise Failed(a["error"], a["kind"], answer=a)
        return a.get("got", {})

    async def stow(self, store, what=None, radius=16, **more):
        """Into the chests about a place: a kind, several, or (none given) all that stacks. What was put: {id@meta: n}."""
        if what is not None and not isinstance(what, str):
            what = list(what)
            if not what:
                return {}
        # (Home first, by one order that says in seconds whether there is a way. `stow` looks for one to each chest in turn, up to three minutes for
        # each and three times over: two stood in a cave under the hut for thirteen minutes, one of them till he had nothing left in his belly.)
        for again in (True, False):
            pos = (await self.pulse())["pos"]
            if near(pos, store, 8) and abs(pos[1] - store[1]) <= 4:
                break
            a = await self.attempt("goto", to=list(store), range=3)
            if a.get("ok") is not False or a["kind"] == "time":
                break
            if a["kind"] in ("died", "busy") or not again:
                raise Failed(a["error"], a["kind"], answer=a)
            await asyncio.sleep(HOLD)
        a = await self.attempt("stow", what=what, near=list(store), radius=radius, **more)
        if a.get("ok") is False and not a.get("opened") and a["kind"] not in ("died", "busy", "args"):
            # (No chest was come to, out of a hole it dug, say. From where it got to there may be a way.)
            await self.come_to(store)
            a = await self.order("stow", what=what, near=list(store), radius=radius, **more)
        if a.get("ok") is False:
            raise Failed(a["error"], a["kind"], a.get("lacks"), answer=a)
        await self.pocket(store, radius)
        return a["put"]

    async def pocket(self, store, radius=16, count=4, spare=128):
        """A few blocks to have on it, once the store has plenty: one of them gets a body out of oil, up a wall, or shuts off lava.
        Never a reason to fail."""
        a = await self.attempt("count", what=[POCKET, EARTH], store=list(store), radius=radius)
        if a.get("ok") is not False and a["carried"][POCKET] < count and a["stored"][POCKET] >= spare:
            # (Earth if there is any: the cobblestone may lie there for a roof, which would wait for it.)
            what = EARTH if a["stored"][EARTH] >= count else POCKET
            await self.attempt("fetch", take=[{"what": what, "count": count - a["carried"][POCKET]}], near=list(store), radius=radius)

    async def edible(self, kinds):
        """Those of some kinds that are food, the best first: what would fill him wholly, cooked before raw, grain last of all, and of what
        there is most. Not raw meat nor what makes ill. (The mod's own bites between two trees are in nobody's book.)"""
        if not _foods:
            _foods.update(i["kind"] for i in (await self.attempt("items", what=FOOD, limit=5000)).get("items") or ())
        ate = self.memory("meals").get(self.name, [])
        return sorted((k for k in kinds if k in _foods and not UNFIT.search(k)),
                      key=lambda k: (bool(GRAIN.search(k)), max(0, ate.count(k) + 1 - OFTEN), not COOKED.search(k), -kinds[k], k))

    async def dine(self, till=18):
        """Eats one thing after the other, each time what he had least lately, till he is fed. Whether he got anything down."""
        ate, fed, no = self.memory("meals").setdefault(self.name, []), False, set()
        while True:
            p = await self.pulse()
            there = [k for k in await self.edible(p["carries"]) if k not in no]
            if p["food"] >= till or not there:
                return fed or p["food"] >= till
            kind = min(there, key=lambda k: (bool(GRAIN.search(k)), ate.count(k), there.index(k)))
            a = await self.attempt("eat", what=kind, upTo=p["food"] + 1)
            if a.get("ok") is False:
                if a["kind"] in ("died", "busy"):
                    return fed
                no.add(kind)
                continue
            fed = True
            ate.append(kind)
            del ate[:-LATELY]

    async def provide(self, store=None):
        """Before long work: fed, and with food of several sorts along out of the store if it has some. Never a reason not to begin."""
        p = await self.pulse()
        has = {k: p["carries"][k] for k in await self.edible(p["carries"])}
        good = {k: n for k, n in has.items() if not GRAIN.search(k)}
        if sum(good.values()) < 4 and store and near(p["pos"], store, 48 if p["food"] <= 8 else 16):
            there = (await self.attempt("store", near=list(store), radius=16)).get("holds") or {}
            if not _foods and (n := (await self.stock(store, FOOD))[1][FOOD]):
                there = {FOOD: n}   # (Nobody says what can be eaten: whatever comes.)
            sorts = [k for k in await self.edible(there) if k not in good] if _foods else list(there) if FOOD in there else []
            if fine := [k for k in sorts if not GRAIN.search(k)]:
                sorts = fine
            elif has:
                sorts = []      # (Nothing but grain there, and he has some.)
            if sorts:
                self.say("fetching food")
                await self.come_to(store)
                sorts = sorts[:max(1, SORTS - len(good))]
                each = -(-(SORTS * EACH - sum(good.values())) // len(sorts))     # (Of fewer sorts more of each.)
                await self.attempt("fetch", take=[{"what": k, "count": min(each, there[k])} for k in sorts], near=list(store), radius=16)
        if p["food"] <= 14 and await self.count(FOOD):
            self.say("eating")
            if not await self.dine():
                await self.attempt("eat")   # (Whatever goes down.)

    async def takes_table(self, what):
        """Whether every way to craft it by hand is too big for the body's own grid."""
        ways = (await self.order("recipes", what=what, limit=8)).get("crafting", [])
        return bool(ways) and all(r.get("table") for r in ways)

    async def ingredients(self, what, limit=200):
        """The ways to craft a thing by hand, as {kind: how many for one round}, each with how many a round makes. (The pack has ten
        ways to oak planks before the one of an oak log, and twenty to sticks before the one of planks.)"""
        out = []
        for r in (await self.order("recipes", what=what, limit=limit)).get("crafting", []):
            need = {}
            for cell in r["takes"]:
                if not cell:
                    continue
                m = re.match(r"(ore:\S+)", cell) or re.search(r"\[([^\]]+)\]", cell)
                if not m:
                    break
                need[m.group(1)] = need.get(m.group(1), 0) + 1
            else:
                out.append((need, r["makes"]["count"]))
        return out

    # ---- time and events

    @contextlib.contextmanager
    def waiting(self, on):
        """While it waits on purpose, standing still is not being stuck."""
        if self.run is None:
            yield
            return
        was, self.run.waiting = self.run.waiting, on
        try:
            yield
        finally:
            self.run.waiting = was

    async def sleep(self, seconds, on="time to pass"):
        with self.waiting(on):
            await asyncio.sleep(seconds)

    async def event(self, *kinds, seconds=None):
        """The next of these events about this body: "hurt", "ended", "seen" (after watch), ..."""
        return await self.line.event(lambda e: e["event"] in kinds and e.get("name") == self.name, seconds)

    @contextlib.asynccontextmanager
    async def watch(self, what, radius=48):
        """A queue of blocks of a kind, each put in as it comes to be seen: async with body.watch("ore:oreTin") as q"""
        q = asyncio.Queue()
        w = None

        def heard(e):
            if e["event"] == "seen" and e["name"] == self.name and (w is None or e["watch"] == w):
                for b in e["blocks"]:
                    q.put_nowait(b)

        off = self.line.hear(heard)
        try:
            w = (await self.order("watch", what=what, radius=radius))["watch"]
            yield q
        finally:
            off()
            if w is not None and not self.line.closed.done():
                await self.line.order("unwatch", watch=w)

    def say(self, doing):
        """What the routine is at, for whoever looks."""
        if self.run is not None:
            self.run.doing = doing

    def got(self, **what):
        """What came of it so far: kept though the routine should fail later."""
        self.result.update(what)
