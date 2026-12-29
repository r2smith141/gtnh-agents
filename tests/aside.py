#!/usr/bin/env python3
"""Whether the idle go out of the way, against the stand-in for the mod: python tests/aside.py   Nothing here is shown to work in the game."""
import asyncio, pathlib, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from fakemod import World  # noqa: E402
from gtnh import aside  # noqa: E402
from gtnh.runner import Runner  # noqa: E402

PORT, STORE = 25712, [0, 64, 0]
failed = 0


def check(what, ok, told=""):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else " " + str(told)))


async def main():
    aside.AFTER, aside.AGAIN = 0.2, 0.6
    w = World(speed=20)
    names = "Ada", "Bram", "Cleo", "Dov"
    for n in names:
        w.spawn(n)
    once, asked, onfoot, crowd = w.at_once, [], [], []

    def at_once(order, q):
        if order == "ground":
            # (Built ground eight blocks about the store, water in the west, a step in the south.)
            r = q["radius"]
            asked.append(q)
            if crowd:
                # (All built but one small green 14 blocks north, and a field from 27 blocks north on.)
                return {"west": -r, "north": -r, "low": 62, "high": 67, "rows": ["".join("1" if z <= -27 or -16 <= z <= -12 and abs(x) <= 2 else "#" for x in range(-r, r + 1)) for z in range(-r, r + 1)]}
            row = lambda z: "".join("#" if max(abs(x), abs(z)) <= 8 else "~" if x < -12 else "5" if z > 11 else "1" for x in range(-r, r + 1))
            return {"west": -r, "north": -r, "low": 62, "high": 67, "rows": [row(z) for z in range(-r, r + 1)]}
        if order == "block":
            y = q["at"][1]
            return {"seen": True, "id": "minecraft:grass" if y < 64 else "minecraft:air", "meta": 0, "air": y >= 64}
        return once(order, q)
    w.at_once = at_once
    goes = w.do_goto

    def do_goto(a, q):
        if q.get("range") == 0.7:
            onfoot.append(q.get("walk"))
        return goes(a, q)
    w.do_goto = do_goto
    mod = await w.serve(PORT)
    runner = Runner(PORT)
    runner.LOOK, runner.larder = 0.05, STORE
    runner.aside.kept = lambda: {"Dov"}
    keep = asyncio.create_task(runner.keep_line())
    while not runner.pulse:
        await asyncio.sleep(0.02)
    for i, n in enumerate(names):
        w.agents[n]["pos"] = [0.5 + i, 64.0, 2.5]
    w.agents["Cleo"]["pos"] = [1.5, 50.0, 2.5]
    here = lambda n: w.agents[n]["pos"]
    far = lambda n: max(abs(here(n)[0]), abs(here(n)[2]))
    await asyncio.sleep(3)
    check("two who are idle by the store go out of the way", far("Ada") > 10 and far("Bram") > 10, (here("Ada"), here("Bram")))
    check("  each to a place of his own, on free level ground", max(abs(here("Ada")[i] - here("Bram")[i]) for i in (0, 2)) >= 1.5 and all(here(n)[0] >= -10 and here(n)[2] <= 10 for n in ("Ada", "Bram")), (here("Ada"), here("Bram")))
    check("who is deep down stays", here("Cleo")[2] == 2.5, here("Cleo"))
    check("whom a team has for itself is left alone", here("Dov")[2] == 2.5, here("Dov"))
    # (However long it is: Hana was walked off from the portal so, five minutes after her last order.)
    runner.aside.since["Dov"] = runner.aside.hand["Dov"] = time.monotonic() - 100000
    await asyncio.sleep(1)
    check("  hours later too", here("Dov")[2] == 2.5, here("Dov"))
    kept = runner.aside.kept
    runner.aside.kept = lambda: None
    await asyncio.sleep(1)
    check("nobody is walked while it cannot be told who is reserved", here("Dov")[2] == 2.5, here("Dov"))
    # (Reserved between the look and the walk.)
    asks = iter([set()])
    runner.aside.kept = lambda: next(asks, {"Dov"})
    await asyncio.sleep(1.5)
    check("nor who is reserved while a spot is looked for", here("Dov")[2] == 2.5 and "Dov" not in runner.aside.spots and next(asks, None) is None, here("Dov"))
    runner.aside.kept = kept
    with tempfile.TemporaryDirectory() as d:
        a = aside.Aside(runner)
        a.scheduler = pathlib.Path(d) / "scheduler.json"
        got = [a.kept()]
        for told in ('{"reserved": ["Hana"]}', '{"reserved": ["Ha', '{}', ''):
            a.scheduler.write_text(told, encoding="utf-8")
            got.append(a.kept())
        check("who is reserved is read from the scheduler's file, and half a file tells nothing", got == [set(), {"Hana"}, None, set(), None], got)
    was, n = [list(here(k)) for k in names], len(w.log)
    await asyncio.sleep(1.5)
    check("who stands there stays there", [here(k) for k in names] == was, was)
    check("the ground is not looked at each time", len(asked) == 1, len(asked))
    w.speed = 2
    w.agents["Ada"]["pos"] = [0.5, 64.0, 2.5]
    while "Ada" not in runner.aside.walks or not w.agents["Ada"]["task"]:
        await asyncio.sleep(0.02)
    b = (await runner.ask("bodies", {}))["bodies"]["Ada"]
    check("on his way there he counts as free", b["task"] and b["free"], b)
    a = await runner.start(body="Ada", routine="rounds", args={"orders": [{"order": "count", "what": ["minecraft:log"]}]})
    r = runner.runs[a["run"]]
    await asyncio.wait_for(r.over.wait(), 5)
    check("  a run given him ends the walk, and is done", r.state == "done" and far("Ada") < 10, (r.json(), here("Ada")))
    w.speed = 20
    await asyncio.sleep(2)
    w.agents["Bram"]["pos"] = [0.5, 64.0, 2.5]
    line = runner.line
    t = asyncio.create_task(line.order("goto", name="Bram", to=[3, 64, 3]))
    await t
    runner.aside.hand["Bram"] = asyncio.get_running_loop().time()
    await asyncio.sleep(1.5)
    check("whom somebody orders about by hand is left alone", far("Bram") <= 3.5, here("Bram"))
    runner.aside.hand.clear()
    w.agents["Bram"]["health"] = 5
    await asyncio.sleep(1)
    check("who is hurt too", far("Bram") <= 3.5, here("Bram"))
    w.agents["Bram"]["health"] = 20
    w.tell({"event": "ended", "name": "Bram", "order": "tend", "answer": {"ok": True}})
    await asyncio.sleep(1.5)
    check("nor whose orders are over between two looks", far("Bram") <= 3.5, here("Bram"))
    runner.aside.hand.clear()
    await asyncio.sleep(1.5)
    check("  and he goes once nobody has him in hand", far("Bram") > 10, here("Bram"))
    looked = runner.aside.look
    runner.aside.look = lambda bodies: 1 / 0
    line = runner.line
    await asyncio.sleep(0.3)
    check("a fault in it does not cost the runner its line", runner.line is line and line is not None and not line.closed.done())
    runner.aside.look = looked
    check("they go on foot, and break nothing on the way", onfoot and all(onfoot), onfoot)
    # More of them than there are places near by: the others go farther, but not into ground that is shut.
    crowd += ["Eli", "Fay", "Gus", "Hana"]
    for n in crowd:
        w.spawn(n)
    runner.aside.map = None
    runner.aside.shut = lambda: [[-40, -30, 40, -27]]
    runner.aside.spots.clear()
    runner.aside.bad.clear()
    for i, n in enumerate(["Ada", "Bram", *crowd]):
        w.agents[n]["pos"] = [0.5 + i % 3, 64.0, 2.5 + i // 3]
    await asyncio.sleep(8)
    z = {n: round(here(n)[2], 1) for n in ("Ada", "Bram", *crowd)}
    check("more idle than places near by: nobody stays by the store", max(z.values()) < -10, z)
    check("  one on the near place, the others farther off", sum(v > -20 for v in z.values()) == 1, z)
    check("  and none in ground that is shut", not any(-30 <= v // 1 <= -27 for v in z.values()), z)
    keep.cancel()
    mod.close()
    print("all well" if not failed else "%d failed" % failed)


asyncio.run(asyncio.wait_for(main(), 60))
sys.exit(bool(failed))
