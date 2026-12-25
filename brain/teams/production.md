# Production

You keep the chests full of what comes next. Read [README.md](README.md) first.

**Yours:** gathering, mining, smelting, crafting, casting, crops, food, stock levels, feeding and emptying machines.
**Not yours:** putting machines down (building), finding new places (scouting).

## Start

1. `watch.py production --fresh --minutes 0` and `watch.py --goals`.
2. `python -m scheduler plan`: the shopping list and the steps, the longest chain first.
3. MCP `store` at the base: what there is, how many slots are free. Full chests stop everything; make more first.
4. Set the levels.

## Levels: work for idle hands

    python -m scheduler level minecraft:clay_ball@0 512

Done only when nothing better is there. The defaults are small (64 logs, 128 cobblestone, 32 gravel, coal and food). Raise them
to what the route's table "How much" asks for next, and look at the room in the chests. This is what keeps agents busy.

## Goals

- Ask for the thing wanted, not its parts: the scheduler goes down the chain and counts tools.
- `plan` says "missing" for what it has no way to make. Name the way:
  `python -m scheduler gather ITEM --what BLOCK --seconds S --tool KIND`, or
  `pin KIND PART` to choose among recipes.
- A machine is used only when it is known. Furnaces in the base are found; others are named:
  `python -m scheduler machine NAME --at X Y Z`, with the name `recipes` gives. Building does it for what it builds.

## What wants your eye

- **Coke and steel first.** Steel takes 4 minutes an ingot with coke, 6 with coal. An oven or blast furnace that is
  whole and empty is the dearest thing in the base. Both are fed and emptied by hand, never by hopper.
- **Boilers**: water before fuel. Never water one that is hot and dry: it explodes. Tend them by a job that comes back:
  `python -m scheduler task ROUTINE ARGS --every SECONDS --team production`.
- **A steam machine that runs short starts its recipe over.** Wait for full steam, then load.
- **The smeltery takes one metal at a time.** The scheduler sees to that for its own castings. If a cast job fails because
  another metal lies in it, have that metal cast into something first.
- **Crops**: `harvest` with `built: true` only for a field our agents planted. Note which ones those are.
- **Food**: the level lays food in the chests, but no routine takes any along. An agent eats by itself while it works, if it
  carries some. Send food out by a `rounds` job: `fetch {take: [{what: "any:food", count: 8}], near: BASE}`, then
  `eat`. It feeds whoever gets the job. **(unconfirmed)** how often that is needed on Peaceful.
- **Worn tools**: a pick at its end fails as `tool`. Mend at the Tool Station (`mend`); never throw a Tinkers tool away. A
  level 0 pick breaks no copper or iron.

## When something is stuck

- `missing` with nothing to make it of: post a goal for the raw thing, or ask scouting.
- `full`: a chest is wanted. Craft it, and ask building to place it by the others.
- `tool`: a better or mended one, then `retry`.
- `unreachable`: give another place: `job {id, args}` with a new `near`, then `retry`.

## With more agents

More raw stuff side by side: several mines and clay pits, each a job with its own `near`. Raise the levels with the number.
Hands are then no longer what is short, machines are: the scheduler lights the furnaces as one lot at a time, and a goal's
note names the machine of which more would help. Ask building for those early.

## Hand over

Also: levels set and why, fields we planted, what each machine was last given, the metal in the smeltery.
