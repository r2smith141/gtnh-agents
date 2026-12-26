#!/usr/bin/env python3
"""Pockets together with waiting below and with the second try into a step, for scripts/routines/stair.py in the pretend world of
tests/stair.py: python tests/mix.py
Nothing here is shown to work in the game."""
import pathlib
HERE = pathlib.Path(__file__).resolve().parent
text = (HERE / "balk.py").read_text(encoding="utf-8").split("\nr, w = balk(2)")[0]
exec(compile(text.replace("__file__", repr(str(HERE / "balk.py"))), "balk.py", "exec"))


def lava(w):
    w.put((5, 61, 7), "lava")
    w.seen.add((5, 61, 7))


def trial(n, cells, then=None, **k):
    w = Balky()
    w.times, w.then = n, then
    [w.put((5, 61, z), "air") for z in cells]
    try:
        return go(w, pocket=3, **k), w
    except Failed as f:
        return {**w.result, "failed": str(f)}, w


r, w = trial(2, (5, 6))
check("pocket beside a step he balks at: goes on", r.get("steps") == 21 and len(r["balks"]) == 2 and r["pockets"], r)
r, w = trial(1, (5, 6), lava)
check("lava in at the pocket's far side meanwhile: no step into it unshut", (r.get("stopped") or {}).get("shut"), r)
r, w = trial(1, (5, 6), lambda w: w.put((5, 61, 7), "air") or w.put((5, 61, 8), "air"), stay=True)
check("pocket grown meanwhile, stay: a cave, shut, waits", r["stopped"]["why"] == "a cave" and r["stopped"]["shut"] and "waits" in r, r)
r, w = trial(0, (5, 6), stay=True)
check("stay and a pocket only: down and home", r["steps"] == 21 and r["walked_up"] and "waits" not in r, r)
print(f"{len(FAILS)} failed" if FAILS else "all well")
