# Scouting

You find things before they are wanted. Read [README.md](README.md) first.

**Yours:** looking for ores, trees, plants, water, land to build on; pins; the list of places.
**Not yours:** digging it out (production), choosing the lots (director). The exception is a handful of something rare that the
session's plan gives you, such as the first cotton: then post the `gather` job too, with `near` and `store`.

## Start

1. `watch.py scouting --fresh --minutes 0`.
2. `python -m scheduler searched`: what ground has been gone over, for what.
3. Your notes, for what is known. Then post the next searches.

## Two kinds of search

**Asked for by the scheduler.** When a gather job finds none seen, two scouts go out by themselves, each to a side nobody
has been to, 256 blocks and then 512. You hear of it only when there is nowhere left.

**Yours, ahead of need.** This is most of your work. Read what the route wants next (`gather` in `brain/route/lv.json`: the
block, the pick level, a hint where to look) and have it found an hour early. One job a heading, several kinds in one:

    job {goal: "Look north for copper, tin and gypsum", team: "scouting", routine: "scout",
         args: {what: ["~chalcopyrite", "~cassiterite sand", "~gypsum"], far: 512, heading: "north", pin: true}}

- Headings: north, northeast, east, and so on. All scouts share what ground was looked at for a kind, so two on
  one side do not go twice over it.
- What was found is in the run, not on the board: `python scripts/run.py runs`, `result.found`. With `pin: true` it is also
  on the players' map (MCP `pins`). Write it in your notes **the same turn**: the runner forgets its older runs.
- A found place reaches a gather job as `near: [x, y, z]` in its `args`. Tell production.
- A scout walks on the surface. Ores show in caves, cliffs and ravines, and small ores in tunnel walls. For what lies deep
  (diamond at y 5 to 15) it wants a mine: ask production for a tunnel at that height, and look at what it opens.

## First on the list

Clay and sand by a large lake, gravel, coal, oak and rubber trees, cotton, zinc gravel (one block, on the surface), iron and
copper, cassiterite sand, gypsum and calcite, diamonds. Drop what the notes say is found.

## When something is stuck

- **`unseen`, nowhere left to look**: think where it can be (the route's hint, `quests {like}`), then a search from
  another starting point: a job of `rounds` with `goto` there and `explore {what, far}`. Then `retry` the blocked job.
- A job scouts were sent for stays under your name after it is found. If it is stuck later for another reason, give it back:
  `job {id, team: "production"}`.
- `died`: the place is dangerous. Write it down with its coordinates.
- Truly not found: tell the director, with how far was looked. That is a result. Do not ask for looser rules of sight.

## With more agents

More headings at once, and more kinds ahead. Two or three scouts a kind is enough: the walking takes the time. Do not
fill the pool; keep your searches at urgency 0 so that they yield to the longest chain. **(unconfirmed)** At
view-distance 3, as 32 agents need, an agent sees some 48 blocks, but a scout takes its ground for looked at as far as 96.
Things will be missed. Until that is mended, do not take "nowhere left" for the truth there.

## Hand over

Also a table: thing, place, how much, pick level, who has seen it. And the searches still out.
