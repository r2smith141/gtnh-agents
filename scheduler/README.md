# The scheduler

Code, not an LLM. It takes goals ("4 steel plates in the chests"), works out from the recipes and the stock what is
still needed and in what order, and gives the jobs to whichever agents are free. LLM planners set the goals and step in
when something is stuck. Needs only python3. The way it talks to routines is `scripts/INTERFACE.md`.

    python -m scheduler base 184 64 377            # where the chests are
    python -m scheduler route brain/route/lv.json  # optional: a route file's recipes go before the recipe book's
    python -m scheduler run                        # beside the server and the script runner
    python -m scheduler want gregtech:gt.metaitem.01@17305 4 --team production
    python -m scheduler plan gregtech:gt.metaitem.01@17305 4   # the shopping list and the steps; starts nothing
    python -m scheduler stuck --claim smith        # a blocked job for one planner, and for no other
    python -m scheduler --help                     # the rest

## How it works

- **The board is the only list.** Goals, steps and what became of them are jobs on the mod's board. The scheduler keeps
  nothing else that matters, so it can be stopped, started again or run twice.
- Every two seconds it looks at the stock and the board and **plans afresh**. Steps that are no longer needed and not yet
  begun are dropped. A step is posted once its things are in the chests, or enough of them to be worth a trip.
- **The longest chain goes first**: a step's rank is the time from its start to the end of the goal. `--urgency` goes
  before length. What waits `--after` other jobs, and then the stock levels (`level`), are for hands with nothing else.
- **Nobody stands by a machine.** What takes over 45 seconds is loaded, left, and collected by whoever is free later.
  Such waits are counted in the game's ticks (the mod's `time`), so they hold when time is warped.
- **Stock** is what the chests about the base held when an agent last opened them, and what the agents carry. Items a
  job is about to fetch are spoken for. Items on order are counted once, so nothing is made twice.
- **Failures** (`died`, `time`, `missing`, ...) are tried three times. `unseen` sends two scouts, each to a side nobody
  has been to (`searched`). Anything else, and what fails three times, stays `blocked` with the team whose goal it was
  for. Meanwhile another way is taken if there is one.
- **Several planners at once**: every change is made under one lock for the world and with the board's `expect`. An LLM
  that changes jobs with the bare `job` order should give `expect` too.

## Jobs of a team's own

A job on the board with a `routine` is started as soon as someone is free. In its `data`:

| | |
|---|---|
| `needs` {kind: n} | made or gathered first; the job begins when they are in the chests. Without a `routine` this is a goal |
| `after` [ids] | not before those are over |
| `urgency`, `then` | goes before others; seconds of work that wait for it |
| `lay` | a goal laid by for others, which may use it up: it is not counted twice |
| `keep` | a goal's things are held for the planner until `release` |
| `ready`, `every` | not before that tick of the game; again so many seconds (20 ticks each) after it was done |
| `machine_new` {name, at} | when it is done, that machine stands there and is used |

`route FILE --post` puts a route's milestones up as goals. Those marked `stock` are met when the things lie in the
chests. The others are held for whoever builds with them, and what comes after waits for their `release ID`; say with
`machine` where the new machine stands. A milestone's `shortcut` is for a person and is not scheduled.

A tilled field counts as built, so `harvest` leaves it alone unless its `args` say `"built": true`. The scheduler never adds
that. Whoever posts the job does, and only for a field our own agents planted.

## What it does not know

- Liquids and power: water is taken to be there, a machine to be fed.
- Alloys that mix in a smeltery. A casting is planned as a job of the routine `cast`, one item at a time, from things
  that melt to its metal. A metal left over in the smeltery is used up before another is melted, while there is use for
  it; else the job for the other fails and says so, and somebody has to empty it. It needs `machine "casting table"` (or `basin`) to be told of.
- Which of a machine's recipes its tier can run. Only machines that `machine` or the base's furnaces name are used.
- How long gathering takes: `gather.json` holds guesses. It sees no faster way by building one more machine unless the
  goal's note says so ("more of these would save time"); that is for a planner to decide.
- Tools that wear out. A hammer in the chests counts as good.
- An older mod's `items` does not take `what`. Then ore names are known only as far as recipes show them, and stock
  levels for such names are left alone.
