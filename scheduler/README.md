# The scheduler

Code, not an LLM. It takes goals ("4 steel plates in the chests"), works out from the recipes and the stock what is
still needed and in what order, and gives the jobs to whichever agents are free. LLM planners set the goals and step in
when something is stuck. Needs only python3. `--port` is the control port of the server that is meant; without one
it does not start, or it might be the test server's that answers. The way it talks to routines is `scripts/INTERFACE.md`.

    python -m scheduler --port P base 184 64 377            # where the chests are
    python -m scheduler --port P route brain/route/lv.json  # optional: a route file's recipes go before the recipe book's
    python -m scheduler --port P run                        # beside the server and the script runner
    python -m scheduler --port P want gregtech:gt.metaitem.01@17305 4 --team production
    python -m scheduler --port P plan gregtech:gt.metaitem.01@17305 4   # the shopping list and the steps; starts nothing
    python -m scheduler --port P stuck --claim smith        # a blocked job for one planner, and for no other
    python -m scheduler --help                     # the rest

## How it works

- **The board is the only list.** Goals, steps and what became of them are jobs on the mod's board. The scheduler keeps
  nothing else that matters, so it can be stopped, started again or run twice.
- Every two seconds it looks at the stock and the board and **plans afresh**. Steps that are no longer needed and not yet
  begun are dropped. A step is posted once its things are in the chests, or enough of them to be worth a trip.
- **The longest chain goes first**: a step's rank is the time from its start to the end of everything that waits for it,
  through all goals that come `--after` its own. `--urgency` goes before length, and what an urgent goal waits for is as
  urgent. What a goal waiting for others needs is made meanwhile; it is only handed over when they are over.
- **How far off a goal is counts too**: from the rank of a goal that waits for others goes the time till those are over, so the last goals of
  a route, with the most to make, do not take the hands of the first. Fuel for hours of a machine's work is fetched bit by bit.
- **Hand tools wear out** (`WEARS` in plan.py): what the next hammers and mortars take is planned with the rest.
- What a goal lays by that nothing comes after (coke for the stock) is for the goals beside it too, and is not made twice.
- **At one machine** it is another matter: there the share of a step goes first that most has to come after, however short
  it is itself. One steel ingot that opens the Nether goes before thirty that end the route.
- **Any log will do** where any plank does. A thing of a certain sort is asked for only where the recipe names the sort.
- **Machines still to come are planned with** (`gives`): what no standing machine can make waits for them, and the rest of
  the chain is done already. The same holds for pick levels (seen on the picks the agents carry) and for the Nether.
- **One more machine** is asked for when all would end sooner with it, its parts and building counted: a goal for the
  building team, for machines with a kit in the route's `machines` (`extras 0` turns it off). It is asked for while a
  quarter of the hands are free, a quarter as many at once as there are agents, and is made of what the goals leave over.
- **A tool counts by the blocks it still breaks.** A gathering is no larger than that, a wooden pickaxe with 14 or fewer
  uses left is none, and a worn flint one is mended at the Tool Station when its owner is free.
- **More hands get more tools** where digging would end sooner so, and large lots are shared out among who is free. The
  one with the shortest way goes; who is far away is left alone when somebody near is free in a moment.
- **Gathering jobs** are half a minute's work at least, for the walk is the same for one log as for five. What is only for
  the stock, and nobody has brought any of yet, one agent tries for; if there is none in sight, scouts look.
- **No block takes all hands.** While others are short too, half of those who may be away gather one kind of block at most, and a
  quarter if it is for later only: for goals that wait for others, or for machines that do not stand. What places the others
  leave go to it all the same.
- **Trees**: while logs are to be got everybody may keep 8 dirt or cobblestone to climb with, and who goes for logs fetches them.
- **Stock comes last.** `level`s are kept apart from the goals' steps and take nothing from the chests while there is a goal, but to
  load a machine that no goal has work for with what idle hands can gather again (logs into a coke oven). A place that was found
  and approved is given to them by `task vein ARGS --idle --level 2 --upto KIND N`. Whoever lays in stock is called off when a goal lacks hands. Nothing is begun there that could not be ended.
- **The room left** in the chests (`freeSlots`) is kept for what is made: under 27 slots (a fifth, where there are few)
  nothing is dug but what all wait for. A goal for more chests goes to the building team, but not while a goal is open
  whose own things still fit.
- **Hands to spare** are used: small lots go out sooner, two or three crafting tables are made, and when a gatherer is long
  over his time another goes for what he has not got yet.
- **Furnaces** within 24 blocks of each other are one bank, lit and emptied as one lot. So build banks of 8 to 16, more than
  24 blocks apart: each then does a lot of its own.
- **Nobody stands by a machine.** What takes over 45 seconds is loaded, left, and collected by whoever is free later.
  Such waits are counted in the game's ticks (the mod's `time`), so they hold when time is warped.
- **A machine that somebody was sent to by hand** is his for as long as he is at it: a job that is taken, with the routine `machine`,
  `cast` or `smelt` and the machine's place as `at` (`furnaces` for `smelt`). It counts as in use, and what is to go in waits
  or goes to another. Not one that he loads and leaves (`leave`): once his job is done, others come.
- **The first chests** (`more_chests`, while the store is one or two) come before all that is crafted: their flint and logs are
  kept for them, and nobody crafts at the store till they stand, for five minutes a try at most, begun or not, and three tries.
  Whoever finds the chests full tries again after a minute and is given other work meanwhile. The crafting table that is put
  up first stays there for everybody.
- **Somebody is always there** for the blast furnaces, as a machine stands still while its chunk is not loaded. From the first
  one told on (`machine`, `release --machine`), one agent who keeps the chunks of them all loaded stays at the base. Who is
  the last there gets only work that keeps him there (crafts, furnaces, machines) till another has come, and one goes if
  there is none. `stay X Z [X Z ...] [--view N]` names other places, for the server's view-distance. Blast furnaces too far from
  there move the place, or add one, and the director finds a blocked job that says so. The same if some have no place told,
  or stand still for want of agents: it takes more than four to each place.
- **Stock** is what the chests about the base held when an agent last opened them, and what the agents carry. Items a
  job is about to fetch are spoken for. Items on order are counted once, so nothing is made twice.
- **`search BLOCK off`**: no scouts go for it any more, those out come home, and the blocked job stays blocked, so that the plan
  takes another way, charcoal for coal say. `search BLOCK on` lifts it.
- **Failures** (`died`, `time`, `missing`, `still`, ...) are tried three times. `unseen` sends two scouts, each to a side nobody
  has been to (`searched`), and the job goes back to its team when they have found it, claimed or not. Fewer
  than 8 blocks in sight (or than are needed, if less), or a place over 600 blocks from the base, is no find to plan with: the
  search goes on, and only with nowhere left to look and no other way for the goal is the best such place taken. Anything else, and what fails three times, stays `blocked` with the team whose goal it was
  for. If nobody claims it, it is tried once more after 10 minutes, then after 20, then every 30; not what is `unseen`, has cost three lives, or is wrong by its
  `args` or a `bug`. Meanwhile another way is taken if there is one,
  and if another agent has done the same since, the way stays open for all. A `gather` alone is scouted for; what else is
  `unseen` waits like the others. If a round breaks off by an error of the scheduler's own, it says so and begins the next.
- **A full board** (200 jobs that are not over) is told of, and what is on it goes on.
- **Pickaxes of level 1** that were all lost are made and levelled again, once nobody has had one for five minutes.
- **Several planners at once**: every change is made under one lock for the world and with the board's `expect`. An LLM
  that changes jobs with the bare `job` order should give `expect` too.

## Jobs of a team's own

A job on the board with a `routine` is started as soon as someone is free. In its `data`:

| | |
|---|---|
| `needs` {kind: n} | made or gathered first; the job begins when they are in the chests. Without a `routine` this is a goal |
| `after` [ids or milestones] | not before those are over; a milestone may be named before it is on the board |
| `gives` {machine: n} | what will stand (or be had) once it is over; others plan with it already |
| `urgency`, `then` | goes before others; seconds of work that wait for it |
| `lay` | a goal laid by for others, which may use it up: it is not counted twice |
| `keep` | a goal's things are held for the planner until `release` |
| `ready`, `every` | not before that tick of the game; again so many seconds (20 ticks each) after it was done |
| `machine_new` [{name, at}] | when it is done, those machines stand there and are used |

`route FILE --post` puts a route's milestones up as goals, each to its team: what leaves machines standing to building, the
rest to production (`--team` says otherwise, `"team"` in the file too). `--only ID ...` posts some, so five teams can post theirs in
any order and at once. None is posted twice, also not when the board has forgotten it (`reached` in scheduler.json). Those
marked `stock` are met when the things lie in the chests. The others are held for whoever builds with them, and what comes
after waits for `release ID`; give `--machine NAME X Y Z` with it for each machine that stands now. Or turn the goal
into the building job itself, its things still kept for it: `begin ID build ARGS --machine NAME X Y Z`. A milestone
with a `routine` (and its `args`) is no building but a job for one agent, or with `times` for so many, `each` with its own
of some arguments; `without` a tool: only for those who do not carry one; `may_fail`: failed three times, it counts as over; `once`: what it takes besides for a machine that
does not stand yet; `unless` that machine stands: not put up at all. A milestone's
`shortcut`, a quest that can save some of it, is not scheduled: whoever does it puts what it gives in the chests.

`limits` tells what all of it waits for, link by link, and which machines are the busiest. `reserve NAME` keeps an agent
for yourself, `free NAME` gives it back; one that does nothing for ten minutes, other than below ground, is given back by itself. `home NAME` keeps it near the base, and `--not NAME` leaves it out of a job. Who alone
has the best pickaxe, in a swarm of more than three, is kept near the base unasked: he digs only what nobody else can.

A tilled field counts as built, so `harvest` leaves it alone unless its `args` say `"built": true`. The scheduler never adds
that. Whoever posts the job does, and only for a field our own agents planted.

A route's recipe with `"each": true` (planks of any log) stands for one of each sort: which logs make which planks is taken from
the pack's own recipes, and logs that make none, like dead ones, are not counted.

Resin is tapped by the same `gather` job. Rubber trees where a wet spot was seen go before those that are tapped out.

No more than three gather within 16 blocks of each other (`CROWD`, `SPOT` in dispatch.py): in the game eleven in one gravel hill
dug the ground from under each other, and two died. The next ones are sent to the next place where it has been seen, by the
mod's `find`. With no other place known they get other work.
Where the mod has seen more than it lists, they are sent beside the full place, to look within 8 blocks there (`beside` in the
job's `data`). Whoever finds none there is given other work, and nobody is sent there again for half an hour.

The recipe book is read from the mod as it is needed, one question at a time on a thread of its own, with a pause after each
one that the mod was slow to answer: a round waits 3 s for it at most. What can be begun
now is read and planned first, then what comes after that, and so on: the goals that are left out meanwhile have no jobs yet.
What is gathered in 10 s or less each (`QUICKLY` in book.py), like cobblestone, logs or food, is not looked up at all. The first read of the full
pack takes some minutes. The answers are kept in `recipes.json` in the world's directory. A copy from another world of the same
pack may be put there before the start; six of its recipes are held against the server's, and if one differs all are read
anew. That finds another pack, not a version that differs in a few recipes: delete the file after an update. A recipe that
cannot be made out is left out, with a warning.

A craft or a machine's job goes to whoever is there first: to one far off only if nobody at the chests is done sooner. When
nobody has work, one clears logs left hanging in the trees, every ten minutes, if the runner has a routine `tidy`.

## What it does not know

- Liquids and power: water is taken to be there, a machine to be fed. A kit for one more steam machine has boilers in it.
  A steam machine is given no more than its tank and one boiler see it through (`steam` of the route's recipe), and is loaded
  only once it holds that much: the routine `machine` waits up to 5 minutes for it. Recipes that are not the route's have no such figure.
- Smoke, but for where one more goes: a goal of the scheduler's own for a machine that burns names the nearest chunk with air
  for it, by the places it was told (`--machine NAME X Y Z`). Nothing was measured in the game. Where a route's machines go is up to who builds.
- Alloys that mix in a smeltery. A casting is planned as a job of the routine `cast`, one item at a time, from things
  that melt to its metal. A metal left over in the smeltery is used up before another is melted, while there is use for
  it; else the job for the other fails and says so, and somebody has to empty it. It needs `machine "casting table"` (or `basin`) to be told of.
- All of a very common thing's recipes, with a mod from before 2026-12-25: that never tells more than 40, and a warning says so.
- Which of a machine's recipes its tier can run. Only machines that `machine` or the base's furnaces name are used.
- How long gathering takes: `gather.json` holds guesses.
- How worn a hammer or mortar is. One in the chests counts as new.
- An older mod's `items` does not take `what`. Then ore names are known only as far as recipes show them, and stock
  levels for such names are left alone.
