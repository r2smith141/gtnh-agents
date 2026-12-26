#!/usr/bin/env python3
"""The building modules (modules/), first by their rules and then in the lab of a live server with the pack.

    tests/modules.py                          the rules alone: no server is asked
    tests/modules.py PORT [module ...]        each module's own tests in the lab; all of them unless some are named
    tests/modules.py PORT [module ...] -k     the same, and the plots (named m_*) are kept to be looked at

The lab is sent modules/lab/*.json just as they are, so any one of its lists can be sent by hand too. Needs PyYAML for the
rules; for the lab alone, nothing.
"""
import copy
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

MODULES = Path(__file__).resolve().parent.parent / "modules"
LOOK = 200  # ticks between two looks at whether a test's "first" is so
failed = []


def check(what, good, told=None):
    print(("ok    " if good else "FAIL  ") + what)
    if not good:
        failed.append(what)
        print("      " + json.dumps(told)[:1500])


def rules():
    sys.path.insert(0, str(MODULES))
    import modules as m
    for one in m.everything():
        wrong = one.check()
        check(one.name + " keeps the rules", not wrong, wrong)
        kept = MODULES / "lab" / (one.name + ".json")
        check(one.name + ": what the lab is sent is up to date (modules/modules.py write)", kept.exists() and kept.read_text(encoding="utf8") == m.text(m.compiled(one)))
        spots = [tuple(b["at"]) for b in m.compiled(one)["do"] if "place" in b]
        check(one.name + ": each block has a cell of its own on the plot", len(spots) == len(set(spots)) and all(0 <= c < m.PLOT for s in spots for c in s))

    def broken(name, what, words, change):
        """A module with one thing made wrong is told as wrong, in words that say what."""
        raw = copy.deepcopy(m.read(name))
        change(raw)
        wrong = m.Module(name, raw).check()
        check(what, any(words in w for w in wrong), wrong)

    def cell(raw, x, y, z, c):
        row = raw["layers"][y][z]
        raw["layers"][y][z] = row[:x] + c + row[x + 1:]

    broken("lv_machines", "a powered machine under the open sky is found", "under the open sky", lambda r: r.pop("roof"))
    broken("lv_power", "a turbine with a block over it and none beside it is found", "steam_turbine at [1, 1, 2] stands under the open sky", lambda r: (r.pop("roof"), r["legend"].update(r={"is": "cobblestone"}), cell(r, 1, 2, 2, "r")))
    broken("mv_power", "a roof where a body has to stand is found", "the roof at", lambda r: r["roof"].update(at=1))
    broken("ore_line", "a block on a vent is found", "vent of the machine", lambda r: cell(r, 1, 3, 1, "O"))
    broken("ore_line", "a machine off the steam is found", "no steam", lambda r: cell(r, 2, 1, 2, "."))
    broken("ore_line", "a hopper that points at nothing is found", "points at nothing", lambda r: r["legend"]["h"].update(to="west"))
    broken("ore_line", "a wrong rate is found", "come to", lambda r: r["ports"][0].update(rate=6))
    broken("ore_line", "a steam port at the wrong height is found", "at height 0", lambda r: r["ports"][0].update(at=[1, 2, 1], face="north"))
    broken("twin_blast_furnace", "a missing firebrick is found", "wants firebricks at [2, 2, 2]", lambda r: cell(r, 2, 2, 2, "."))
    broken("twin_blast_furnace", "a stopped-up furnace is found", "wants nothing", lambda r: cell(r, 1, 3, 2, "F"))
    broken("twin_blast_furnace", "feeding a furnace without naming a slot is found", "name the slot", lambda r: r["tests"][0]["steps"][0].pop("slot"))
    broken("twin_blast_furnace", "a furnace port by hopper is found", "served only by hand", lambda r: r["ports"][0].update(by="hopper"))
    broken("boiler_steam", "a pipe on a boiler's front is found", "front of the machine", lambda r: r["legend"]["B"].update(facing="south"))
    broken("steam_works", "waiting for more steam than a machine says it holds is found", "counts by 2 L", lambda r: r["tests"][0]["first"]["expect"][0].update(min=20000))
    broken("ore_line", "a screwdriver on the wrong side is found", "front of a machine", lambda r: r["setup"][0].update(side="south"))
    broken("brickworks", "a compressor off the steam is found", "no steam", lambda r: cell(r, 1, 2, 1, "."))
    broken("storage", "an overflow too near is found", "it would take what the drawer should", lambda r: (cell(r, 6, 2, 2, "."), cell(r, 6, 1, 2, "."), cell(r, 6, 0, 2, "O"), r["legend"]["p"]["joins"].append("O"), r["legend"].pop("q")))
    broken("storage", "a drawer with an empty place is found", "nothing in it", lambda r: r["setup"][0]["put"].pop())

    broken("coke_ovens", "a missing oven brick is found", "wants coke_oven_bricks at [2, 1, 2]", lambda r: cell(r, 2, 1, 2, "."))
    broken("lv_power", "a turbine turned from its buffer is found", "nothing there takes it", lambda r: r["legend"]["t"].update(facing="west"))
    broken("lv_power", "a buffer without batteries is found", "no battery", lambda r: r.pop("setup"))
    broken("lv_power", "too few boilers for the turbines are found", "steam are used", lambda r: cell(r, 0, 0, 1, "."))
    broken("lv_machines", "a machine off the cable is found", "no power comes to the machine", lambda r: cell(r, 4, 0, 2, "."))
    broken("lv_machines", "a cable on a machine's front is found", "takes no power", lambda r: r["legend"]["B"].update(facing="south"))
    broken("workshop", "a pump on a side by which the machine gives nothing is found", "a pump goes on the side", lambda r: r["setup"][0].update(side="up"))
    broken("workshop", "a pump with no machine to take the fluid is found", "a pump goes on the side", lambda r: (cell(r, 3, 0, 1, "."), r["legend"]["w"]["joins"].remove("A"), r["legend"].pop("A")))
    broken("workshop", "a pump put on without sneaking is found", "sneaking click", lambda r: r["setup"][0].pop("sneak"))
    broken("workshop", "two pumps that push into one machine at once are found", "holds one fluid", lambda r: r.update(setup=[s for s in r["setup"] if "metatool" not in s["use"]]))
    broken("workshop", "a pump set half way is found", "two sneaking clicks", lambda r: r["setup"].remove(next(s for s in r["setup"] if "metatool" in s["use"])))
    broken("workshop", "a faucet that hangs on no tank is found", "hangs on no tank", lambda r: cell(r, 1, 1, 3, "."))
    broken("workshop", "a faucet over nothing is found", "pours into nothing", lambda r: (cell(r, 2, 0, 3, "."), r["legend"]["w"]["joins"].remove("D"), r["legend"].pop("D")))
    broken("workshop", "a fluid by a name that is not its own is found", "by no such name", lambda r: r["tests"][0]["expect"].append({"fluid": "glue", "at": [1, 1, 1]}))
    broken("storage_wall", "a drawer missing from the great store's list is found", "nothing in it", lambda r: r["setup"].pop())
    broken("electric_blast_furnace", "a furnace without its maintenance hatch is found", "no hatch for maintenance", lambda r: (cell(r, 1, 0, 2, "F"), r["legend"].pop("m"), r.pop("finish")))
    broken("electric_blast_furnace", "a furnace that takes oxygen without a hatch for it is found", "no hatch for fluid in", lambda r: (cell(r, 3, 0, 2, "F"), r["legend"].pop("q")))
    broken("electric_blast_furnace", "a furnace of which nobody says what it makes is found", "has no run", lambda r: r.pop("runs"))
    broken("electric_blast_furnace", "an energy hatch turned from its power is found", "front of the energy hatch", lambda r: r["legend"]["e"].update(facing="up"))
    broken("electric_blast_furnace", "a stopped smoke hatch is found", "is shut by", lambda r: cell(r, 2, 4, 2, "F"))
    broken("electric_blast_furnace_steam", "a turbine turned from its hatch is found", "no power comes to the front of the energy hatch", lambda r: r["legend"]["u"].update(facing="east"))
    broken("electric_blast_furnace_steam", "a turbine off the steam is found", "no steam comes to the turbine", lambda r: cell(r, 4, 0, 3, "."))
    broken("mv_power", "an LV machine on a cable of 128 volts is found", "blows up the lower", lambda r: r["legend"]["X"].update({"is": "wiremill"}))
    broken("electric_blast_furnace_mv", "a turbine of MV on an energy hatch of LV is found", "blows up the lower", lambda r: r["legend"]["e"].update({"is": "energy_hatch"}))
    broken("electric_blast_furnace_mv", "a pump against an input hatch that looks elsewhere is found", "a pump goes on the side", lambda r: r["legend"]["q"].update(facing="up"))
    broken("electric_blast_furnace_hv", "three turbines for 480 EU are found too few", "and 378 come through", lambda r: (cell(r, 4, 0, 4, "."), r["runs"].pop(4), r["legend"].pop("b")))
    broken("electric_blast_furnace_hv", "a cable too thin for four turbines is found", "burns at more than 1", lambda r: r["legend"]["k"].update({"is": "copper_cable"}))
    broken("large_bronze_boiler", "a large boiler drawn from the wrong side is found", "the large boiler at", lambda r: r.update(layers=[[row[::-1] for row in l] for l in r["layers"]]))
    broken("water_works", "a hatch with a pipe that does not hold to it is found", "is shut by", lambda r: r["legend"]["s"].update(joins=[]))
    broken("electric_blast_furnace_mv", "steel of iron without a hatch for its gas is found", "no hatch for fluid out", lambda r: (cell(r, 1, 0, 3, "F"), r["legend"].pop("g")))
    line = [b["place"] for at, b in sorted(m.Base("base_mv_power").lines().items()) if at[1] == 0 and at[2] == 7 and at[0] in (15, 16, 24)]
    check("a line's wide stretch has its own pipe, and only there", [p[-4:] for p in line] == ["5123", "5133", "5133"], line)
    for name, words, change in (
            ("work that must take turns is found when nobody says so", "a line for steam gives 480 and is asked for", lambda r: r["joins"][3].pop("turns")),
            ("a line of a pipe too thin is found", "its pipe carries 240", lambda r: r["joins"][0].update(pipe="large_bronze_pipe")),
            ("a boiler whose lines together ask too much is found", "gives 960 steam in all", lambda r: (r["joins"][2]["ports"].remove("NE2.steam"), r["joins"][5]["ports"].append("NE2.steam"))),
            ("lines that cross are found", "two lines cross", lambda r: r["joins"][1].pop("high"))):
        raw = copy.deepcopy(m.read("base_hv"))
        change(raw)
        wrong = m.Base("base_hv", raw).check()
        check(name, any(words in w for w in wrong), wrong)
    spread = m.read("base_mv_spread")
    near = copy.deepcopy(spread)
    near["lines"][-1]["row"] = 7
    wrong = m.base("base_mv_spread", near).check()
    check("lines that meet where they must not are found", any("two lines meet" in w for w in wrong), wrong)
    away = copy.deepcopy(spread)
    away["lots"]["FIRST"]["at"] = [-20, 16]
    away["lots"]["SHOP"]["at"] = [-19, 10]
    b = m.base("base_mv_spread", away)
    check("a lot may be moved, and its line grows", len(b.lines()) == len(m.base("base_mv_spread").lines()) + 12, len(b.lines()))
    late = copy.deepcopy(m.read("base_lv"))
    late["tests"][1]["steps"].append({"put": "minecraft:iron_ingot", "slot": 5, "at": ["NE", 3, 0, 1], "tick": 7000})
    wrong = m.Base("base_lv", late).check()
    check("a step after the end of a base's test is found", any("after the end" in w for w in wrong), wrong)
    far = m.Module("lv_machines")
    far.check()
    far.check_volts((0, 0, 1), 14)
    check("a machine too far down a cable is found", any("too few" in w for w in far.wrong), far.wrong)

    out, chunk = m.sites(100, -200, 2), lambda s: (s[0] - 6, s[1] + 13)
    check("a base of two chunks has room for twelve outposts, none in reach of another's smoke or its own",
          len(out) >= 12 and all(max(abs(a[0] - b[0]), abs(a[1] - b[1])) >= 3 for a in out for b in out if a != b)
          and all(max(-x, x - 1, abs(z)) >= 4 and max(abs(x), abs(x - 1), abs(z)) <= 5 for x, z in map(chunk, out)), out)
    broken("blast_furnace_outpost", "an outpost that smokes too much for its chunk is found", "too much for one chunk", lambda r: r["site"].update(to_a_chunk=2))

    first, made = m.boiler(64, 20000)
    check("a cold boiler gives its first steam between tick 1200 and 1400", 1200 < first < 1400, first)
    check("and 6 L a tick from then on", (20000 - first) * 6 - made in (0, 60), made)  # it falls back to 100 degrees once, at the start
    first, made = m.boiler(64, 20000, "high_pressure_boiler")
    check("a high pressure boiler gives its first steam between tick 1300 and 1500, and 15 L a tick from then on", 1300 < first < 1500 and (20000 - first) * 15 - made in (0, 150, 300), [first, made])
    check("the alloy smelter wants 9600 L before it is loaded, with a third of three boilers coming", m.ready(m.RECIPES["bronze"], 6) == 9600)


def lab(port, names, keep):
    def ask(order, **q):
        r = urllib.request.Request("http://127.0.0.1:%s/%s" % (port, order), json.dumps(q).encode())
        try:
            return json.load(urllib.request.urlopen(r, timeout=3700))
        except urllib.error.HTTPError as e:
            return json.load(e)

    def first(plot, t):
        """The steps done, and then looked at again and again until all that is expected is so, or its ticks are over."""
        r = ask("lab_test", plot=plot, by="Modules", ticks=LOOK, steps=t["steps"], expect=t["expect"], **{"from": plot})
        gone, steps = LOOK, r.get("steps", [])
        while r.get("ok") and not r.get("passed") and gone < t["ticks"] and not r.get("lost") and not r.get("explosions"):
            r = ask("lab_test", plot=plot, by="Modules", ticks=LOOK, steps=[], expect=t["expect"])
            gone += LOOK
        return dict(r, steps=steps), gone

    if not ask("lab").get("ok"):
        sys.exit("no lab on port " + port)
    files = sorted((MODULES / "lab").glob("*.json"))
    # (The base last: it is of no use to try it while a part of it fails.)
    files.sort(key=lambda f: f.stem.startswith("base"))
    for n in names:
        if n not in [f.stem for f in files]:
            sys.exit("no module is called " + n)
    for f in files:
        if names and f.stem not in names:
            continue
        c = json.loads(f.read_text(encoding="utf8"))
        plot = ("m_" + c["name"])[:24]
        print("-- " + c["name"])
        ask("lab_reset", plot=plot)
        r = ask("lab_do", plot=plot, do=c["do"], by="Modules")
        check("it is built", r.get("ok") and all(d.get("wentIn", 1) == d.get("asked", 1) and d.get("answered", True) for d in r.get("did", [])), r)
        if not r.get("ok"):
            continue
        ask("lab_save", plot=plot, **{"as": plot})
        for t in c["tests"]:
            q = {k: t[k] for k in ("ticks", "steps", "expect", "loss") if k in t}
            start, early = {"from": plot}, []
            if "first" in t:
                r, gone = first(plot, t["first"])
                early = [s for s in r.get("steps", []) if "error" in s]
                check(t["name"] + ": what it waits for came after %d ticks" % gone, r.get("passed") is True and not early, {k: r.get(k) for k in ("why", "error", "expect", "lostBlocks", "explodedAt")} | {"steps": early})
                if not r.get("passed"):
                    continue
                start = {}  # (it goes on with the plot as it stands)
            r = ask("lab_test", plot=plot, by="Modules", **q, **start)
            errors = [s for s in r.get("steps", []) if "error" in s]
            check(t["name"] + ": " + t["about"], r.get("passed") is True and not errors, {k: r.get(k) for k in ("why", "error", "expect", "lostBlocks", "explodedAt")} | {"steps": errors})
            print("      " + json.dumps([e.get("got") for e in r.get("expect", [])]) + " in %s ticks" % r.get("ticks"))
        if not keep:
            ask("lab_remove", plot=plot)


t = time.time()
args = [a for a in sys.argv[1:] if a != "-k"]
if args:
    lab(args[0], args[1:], "-k" in sys.argv)
else:
    rules()
print("%s in %.0f s" % ("all good" if not failed else "%d FAILED" % len(failed), time.time() - t))
sys.exit(1 if failed else 0)
