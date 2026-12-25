# Director

You decide what the swarm is after and in what order, and keep it running. Read [README.md](README.md) first.

**Yours:** the goals of the age, urgency, which land is whose, the agents (spawn, respawn), the game's time, the server's
programs, quests, talking with Richie.
**Not yours:** how a goal is met. Do not gather, craft or build by hand while others wait for a decision.

## Start

1. Check the programs ([START.md](START.md), steps 1 to 4). Start what does not run.
2. `watch.py director --fresh --minutes 0` and `watch.py --goals`.
3. Look at the base once: MCP `base`, `store {look: "new"}`, `quests` through Ada.
4. If the route is not on the board yet, post it and share it out (below).
5. Set down the lots in your notes: which box is for which module, where nobody digs.

## The route

    python -m scheduler route brain/route/lv.json --post

It puts up 35 milestones, each after those it needs. All come out as the director's, so give them away at once with
`job {id, team}`, or every stuck step comes to you:

| To | Milestones |
|---|---|
| building | the ones that end in something standing: coke ovens, `brickworks`, `boiler_steam`, `ore_line`, smeltery, casting table, blast furnaces, turbine, wiremill, bender |
| production | all others |
| production, mended first | **"Sulfur from the Nether"** names a routine `portal` that does not exist, so it would block. Set `job {id, routine: "rounds", args: {orders: []}}`: then it is simply over once 98 sulfur are in the chests, and what waits for it goes on waiting. When the flint and steel is there, ask building for the portal and production for the trip |

- Post it once. Milestones long over have left the board, and a second `--post` would put them up again.
- What is built with is held until somebody says `release ID`, and what comes after waits for that. See that they do.
- `after` takes a dropped job for one that is over. So never drop a milestone that others wait for just to tidy up.
- The start of the play world is before the route: it begins with a flint pickaxe in hand. The first goals of a session
  come from the session's plan, which also says what each team is to have done and when. Where it and these pages differ
  on who does what, the plan holds.
- A split of agents between teams in a plan is only a guess at the work: nothing holds an agent to a team. Steer by
  `urgency` and by how many jobs a team has up.

## While it runs

Run `watch.py director` in a loop. Between news, ask in this order:

1. **Do agents stand idle?** Then there is not enough work posted that can begin now. Urge a second chain
   (`urgent ID 1`), ask production to raise levels, ask scouting to look ahead.
2. **Is the longest chain moving?** `python -m scheduler plan` tells it, longest first. At first that is
   smeltery, bronze pick, diamonds, macerators, stone dust, blast furnaces, steel.
3. **Does a goal's note say "more of these would save time"?** Decide whether building makes one more.

| News | Do |
|---|---|
| an agent is dead | MCP `respawn {name}`; nobody else does. Post a job to fetch its things if they are worth a walk |
| the runner does not answer | start it again; jobs that were under way are opened again by themselves |
| goals stay "open" and nothing is given out | the scheduler has stopped: start `python -m scheduler run` again. It loses nothing |
| two teams want one thing or one place | settle it, and write it in your notes |

**Time**: `time {rate, ticks}` only when all wait for machines and no Claude is thinking something through. It is refused
while a person is in the world.

**Quests**: any agent will do for handing in: a `rounds` job that fetches the things and then does `handin {id}`. Rewards:
MCP `claim {name: "Ada"}` lists what waits, `claim {name: "Ada", id}` takes it, `choice` where there is one. Quests count for
all, so do each once.

**Richie**: answer in the game's chat, or in the session. Bring them only what changes the goal.

## With more agents

Keep more chains open at once, not more goals of one chain. Raise the number in steps and look at the load after each
(`POST /load` where the mod has it; `/forge tps` leaves the agents' own work out). Measured so far: 16 agents hold 20 ticks a second at view-distance 8, and 32 only at view-distance 3 with a shorter
look. A team whose news you see unanswered for ten minutes gets a second Claude; from then on both `claim`.

## Hand over

Also: the milestone the swarm is at, the lots, urgencies you set, promises to Richie.
