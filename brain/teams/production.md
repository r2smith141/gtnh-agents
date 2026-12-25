# Production

You keep the chests full of what comes next. Read [README.md](README.md) first.

**Yours:** gathering, mining, smelting, crafting, casting, crops, food, stock levels, feeding and emptying machines.
**Not yours:** putting machines down (building), finding new places (scouting).

## Start

0. Check that you talk to the play server, by [README.md](README.md), "First". Not before that:
1. `python brain/teams/watch.py --port 25660 production --fresh --minutes 0` and `python brain/teams/watch.py --port 25660 --goals`.
2. `python -m scheduler --port 25660 plan`: the shopping list and the steps, the longest chain first.
3. MCP `store` at the base: what there is, how many slots are free. Full chests stop everything; make more first.
4. Set the levels.

## Levels: work for idle hands

    python -m scheduler --port 25660 level minecraft:clay_ball@0 512
    python -m scheduler --port 25660 task vein ARGS_JSON --idle --level 2 --upto KIND 128    (an approved ore place, one job each: for
                                                                                             free hands, as long as fewer are there)

The number is for every eight agents: 512 is 1,024 with 16. Done only when no goal has work, and called off when one does.
The defaults are small (64 logs, 128 cobblestone, 32 gravel, coal and food). Raise them to what the route's table "How
much" asks for next. With fewer than 27 free slots in the chests nothing is dug but what all wait for: see that chests
come before that.

## Goals

- **Milestones held for you** are yours to use and end: put the bronze heads on the picks agents carry, and later
  build the Twilight portal, then `release ID`. The flint and steel and the ball mould you release as soon as they are there:
  building waits for the first, and what comes after for both.
- Ask for the thing wanted, not its parts: the scheduler goes down the chain and counts tools.
- `plan` says "missing" for what it has no way to make. Name the way:
  `python -m scheduler --port 25660 gather ITEM --what BLOCK --seconds S --tool KIND`, or
  `pin KIND PART` to choose among recipes.
- A machine is used only when it is known. Furnaces in the base are found; others are named:
  `python -m scheduler --port 25660 machine NAME --at X Y Z`, with the name `recipes` gives. Building does it for what it builds.
- The sulfur goal waits for building's portal by itself. Leave agents in the overworld when others go through, or the
  machines there stand still.

## What wants your eye

- **Coke and steel first.** Steel takes 4 minutes an ingot with coke, 6 with coal. An oven or blast furnace that is
  whole and empty is the dearest thing in the base. Both are fed and emptied by hand, never by hopper.
- **Boilers**: water before fuel. Never water one that is hot and dry: it explodes. Tend them by a job that comes back:
  `python -m scheduler --port 25660 task ROUTINE ARGS --every SECONDS --team production`.
- **A steam machine that runs short starts its recipe over.** Wait for full steam, then load.
- **The smeltery takes one metal at a time.** The scheduler sees to that for its own castings. If a cast job fails because
  another metal lies in it, have that metal cast into something first.
- **Crops**: `harvest` with `built: true` only for a field our agents planted. Note which ones those are.
- **Food**: keep some in the chests; the level sees to a little. Before `gather`, `scout`, `harvest`, `build` and `haul` the
  runner feeds the agent and gives it up to 8 along, if the chests hold any. With none it goes hungry, and nobody tells you.
- **Worn tools**: a pick at its end fails as `tool`. Mend at the Tool Station (`mend`); never throw a Tinkers tool away. A
  level 0 pick breaks no copper or iron.

- **Quicksand**: before you send many to a pit, look at it with MCP `ground`. Where `%` lies in it, give another `near`. An
  agent that falls in digs itself out, but it loses time.

## When something is stuck

- `missing` with nothing to make it of: post a goal for the raw thing, or ask scouting.
- `full`: a chest is wanted. Craft it, and ask building to place it by the others.
- `tool`: a better or mended one, then `retry`.
- `unreachable`: give another place: `job {id, args}` with a new `near`, then `retry`.

## 16 agents, then 32

Most hands dig: the bricks of a set of four blast furnaces take 3,400 clay, 240 gypsum and 240 calcite. Large lots are shared out among
who is free, and more shovels and picks are made when that pays, so ask for the whole amount and leave the splitting to
the scheduler. With 32, open several clay pits and mines far apart, each a job with its own `near`: one pit is crowded.

After the first hour machines are short, not hands. Furnaces within 24 blocks of each other are lit and emptied as one
lot, so ask building for banks of 8 to 16, more than 24 blocks apart. By the route's reckoning compressors, extractors and alloy
smelters come first: they cost bronze and no steel.

## Hand over

Also: levels set and why, fields we planted, what each machine was last given, the metal in the smeltery.
