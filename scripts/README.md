# Scripts

Routines in Python that drive the agents' bodies, so that no planner has to think through every step. No packages are
wanted, only Python 3.10 or later.

    python scripts/run.py --port 25620 serve
    python scripts/run.py --port 25620 start Ada gather '{"what": "ore:logWood", "count": 8}' --wait 50
    python scripts/run.py --port 25620 runs

`--port` is the server's control port, and is always needed. How jobs and routines fit together, all the routines and
what they take: [INTERFACE.md](INTERFACE.md). Every run and every order is logged in `scripts/runs/<port>.jsonl`.

## Writing one

A file in `scripts/routines/`, with a line on what it does and `async def run(body, ...)`:

    """Fill buckets at a lake and bring them home."""
    from gtnh import Failed

    async def run(body, count, store, water="minecraft:water"):
        await body.do("ensure", items={"minecraft:bucket": count}, store=store)   # another routine, as a part of this
        lake = await body.find(water, radius=96, limit=1)
        if not lake:
            raise Failed("no water has been seen", "unseen")
        await body.goto(lake[0]["at"], range=4)
        a = await body.use(on=water, with_="minecraft:bucket", times=count)       # any order of the mod, by its name
        body.got(filled=count)                                                    # kept though it should fail later
        await body.stow(store, "minecraft:water_bucket")

- Save it and start it; there is nothing to restart. A run that is going keeps the text it began with. `gtnh/body.py`
  is read again in the same way; the rest of `gtnh/` is not (stop and start the runner).
- Every call of `body` is one of the mod's orders ("The orders" in the main README) and raises `Failed` when the
  mod says no. `body.attempt("gather", ...)` gives the answer instead, with `ok`, `error` and `kind`. An argument
  that is a word of Python's own gets a `_`: `with_`, `from_`, `except_`.
- Walking, digging and all else that goes tick by tick stays in the mod: a script says *what*, one errand an order.
- Always `await`. Wait with `body.sleep(seconds, "what for")`: standing still without it for 90 seconds counts as
  stuck. A script that loops without awaiting holds up every body, and is thrown out after five seconds.
- Events: `await body.event("hurt", seconds=30)`; blocks as they come to be seen:
  `async with body.watch("ore:oreTin") as seen: block = await seen.get()`.
- `body.memory("name")` is a dict all runs of this server share, kept over restarts.
- `async with body.turn("tool station"):` is a turn at a table whose window is one for all (Tool Station, Part Builder, Stencil Table): what one
  lays in it, another would take out. For one piece of work, not for a whole job: others wait for it.

`python tests/runner.py` tries the runner and the routines without a server; `python tests/line.py <port> <dir>`
tries the mod's side on a running one.
