#!/usr/bin/env python3
"""Who eats what, by the pack's rule that a food eaten often gives less: python tests/meals.py   The rule is written after SpiceOfLife.cfg; nothing
here is shown to work in the game."""
import asyncio, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
from gtnh import body as module

HOME, H = [184, 64, 377], "harvestcraft:%sItem@0"
WORTH = {H % "grilledasparagus": 6, H % "grilledeggplant": 6, "minecraft:bread@0": 5, H % "popcorn": 3, H % "onion": 2, H % "peas": 2, H % "cucumber": 2, H % "barley": 1, H % "oats": 1,
         H % "corn": 2, "minecraft:porkchop@0": 3, "minecraft:rotten_flesh@0": 4, H % "beefraw": 3}
bad = 0


class Run:
    def __init__(self): self.memory = {}


class Him(module.Body):
    """One who works hard: every round he is hungrier by `works`. A food gives (1 - (count - 4) / 8) of its worth, floored; what gives nothing does not go down."""

    def __init__(self, chest, food=20, at=(184, 64, 379), knows=True):
        super().__init__(None, "Ada", Run(), {})
        self.food, self.chest, self.bag, self.pos, self.knows = food, dict(chest), {}, list(at), knows
        self.last, self.full, self.less, self.refused, self.eaten, self.fetches = [], 0, 0, 0, [], 0

    def say(self, what): pass
    async def pulse(self): return {"pos": self.pos, "food": self.food, "carries": dict(self.bag), "free": 20}
    async def come_to(self, place): self.pos = list(place)

    async def attempt(self, order, /, **a):
        food = lambda d: {k: n for k, n in d.items() if k in WORTH and n > 0}
        if order == "items":
            return {"ok": True, "items": [{"kind": k} for k in WORTH]} if self.knows else {"ok": False, "kind": "other", "error": "unknown order"}
        if order == "store":
            return {"ok": True, "holds": dict(self.chest)}
        if order == "count":
            return {"ok": True, "carried": {w: sum(food(self.bag).values()) for w in a["what"]}, "stored": {w: sum(food(self.chest).values()) for w in a["what"]}}
        if order == "fetch":
            self.fetches += 1
            for t in a["take"]:
                n = t["count"]
                for k in [t["what"]] if t["what"] != "any:food" else sorted(food(self.chest), key=lambda k: -self.chest[k]):
                    m = min(n, self.chest.get(k, 0))
                    if m > 0:
                        self.chest[k] -= m
                        self.bag[k] = self.bag.get(k, 0) + m
                        n -= m
            return {"ok": True}
        assert order == "eat", order
        no, was = set(), self.food
        while self.food < a.get("upTo", 20):
            ks = [k for k in food(self.bag) if k not in no and a.get("what") in (None, k)]
            if not ks:
                break
            k = max(ks, key=lambda k: WORTH[k])
            c = self.last.count(k)
            gives = int(WORTH[k] * max(0, 1 - max(0, c - 4) / 8))
            if not gives:
                self.refused += 1
                no.add(k)
                continue
            self.full, self.less = self.full + (gives == WORTH[k]), self.less + (gives < WORTH[k])
            self.food = min(20, self.food + gives)
            self.bag[k] -= 1
            if not self.bag[k]:
                del self.bag[k]
            self.last = (self.last + [k])[-20:]
            self.eaten.append(k)
        return {"ok": True} if self.food > was else {"ok": False, "kind": "other", "error": "would not go down"}

    async def order(self, order, /, **a):
        return await self.attempt(order, **a)


async def old(self, store):
    p = await self.pulse()
    carried = await self.count("any:food")
    if carried < 4 and self.chest:
        await self.attempt("fetch", take=[{"what": "any:food", "count": 8 - carried}])
    if p["food"] <= 14:
        await self.attempt("eat")


def check(what, ok, told=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "BAD  ") + what + ("" if ok else "  " + str(told)))


async def days(him, rounds=60, works=7, how=None):
    for _ in range(rounds):
        him.food = max(0, him.food - works)
        him.pos = [184, 64, 379]
        await (how(him, HOME) if how else him.provide(HOME))
    return him


async def main():
    chest = {H % "grilledasparagus": 690, H % "grilledeggplant": 460, "minecraft:bread@0": 126, H % "popcorn": 44, H % "onion": 233, H % "peas": 275, H % "cucumber": 102, H % "barley": 1144, H % "oats": 942,
             "minecraft:porkchop@0": 900, "minecraft:rotten_flesh@0": 900, "minecraft:stone@0": 900}
    before, him = await days(Him(chest), how=old), await days(Him(chest))
    print("     as it was: %d meals whole, %d for less, %d not down; now: %d, %d, %d; sorts eaten now: %d" % (before.full, before.less, before.refused, him.full, him.less, him.refused, len(set(him.eaten))))
    check("with many sorts there nearly every meal gives all it has", him.refused == 0 and him.less <= him.full // 10, him.last)
    check("  the way it was did not", before.less + before.refused > him.less + him.refused)
    check("  no grain, raw meat or what makes ill", not any(module.GRAIN.search(k) or module.UNFIT.search(k) for k in him.eaten), set(him.eaten))
    check("  and no more than a few of each are carried", sum(him.bag.values()) <= 10 and len(him.bag) <= 7, him.bag)
    him = Him(chest, food=20)
    await him.provide(HOME)
    check("not hungry: two each of four sorts along, cooked ones, and nothing eaten", sorted(him.bag.values()) == [2, 2, 2, 2] and all(module.COOKED.search(k) for k in him.bag) and not him.eaten, him.bag)
    him = await days(Him({H % "barley": 1144, H % "oats": 942}), 3, 3)
    check("nothing but grain: that, for as long as it does him good", him.eaten and him.food > 0, (him.eaten, him.bag))
    him = await days(Him({H % "grilledasparagus": 300}), 8, 5)
    check("one sort only: eight along, and it is eaten as long as it does him good", him.eaten and him.fetches, him.eaten)
    him = Him({}, food=6)
    await him.provide(HOME)
    check("nothing there and nothing carried: he goes to work all the same", not him.eaten and him.food == 6)
    him = Him({"minecraft:rotten_flesh@0": 9}, food=6)
    him.bag = {"minecraft:porkchop@0": 3}
    await him.provide(HOME)
    check("raw meat alone, carried and hungry: better that than nothing", him.food > 6, him.food)
    him = Him(chest, food=6, at=(500, 64, 900))
    him.bag = {H % "onion": 5, H % "corn": 5}
    await him.provide(HOME)
    check("far from the store: of what he carries, and not a grain while there are onions", not him.fetches and set(him.eaten[:5]) == {H % "onion"}, him.eaten)
    module._foods.clear()
    him = Him({"minecraft:bread@0": 40}, food=6, knows=False)
    await him.provide(HOME)
    check("a mod that does not say what food is: as before", him.food > 6 and him.fetches == 1, (him.food, him.bag))
    print("bad:", bad)
    return bad

if __name__ == "__main__":
    sys.exit(bool(asyncio.run(main())))
