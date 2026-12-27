# The five Claudes

Five Claude sessions run the swarm: **director**, **scouting**, **production**, **building**, **engineering**. This page is
what all five share. Then read your own: [director](director.md), [scouting](scouting.md), [production](production.md),
[building](building.md), [engineering](engineering.md). How the five are started: [START.md](START.md).

*Not yet played.* What is said here was read from the code and tried on a pretend server, not on the full pack. Lines
marked **(unconfirmed)** are the ones to doubt first.

## How it fits together

- **No team owns agents.** You post goals and jobs. The scheduler, which is code, works out the steps and gives each to
  whichever agent is free. These pages are written for 16 agents, with 32 as the next step.
- **The board is the one list**: goals, steps, asks. Every goal and job carries its team's name.
- **The script runner** starts the routines (`gather`, `craft`, `build`, ...) on the agents' bodies.

| | |
|---|---|
| The mod | `127.0.0.1:25660`, and as MCP tools (`gtnh-agents`) |
| Scripts' line, script runner | ports 26660 and 27660 |
| Routines and their arguments | `scripts/INTERFACE.md` |
| Commands of the scheduler | `python -m scheduler --help`, `scheduler/README.md` |
| The pack, and orders by hand | `brain/PLAYBOOK.md` |
| The way to LV, and from there to MV | `brain/route/README.md`, `brain/route/MV.md` |
| What building a module takes | `modules/README.md` |

All five work in **the same clone**, the one the runner and scheduler were started from: the lock, the base and the
machines are kept in its `brain/worlds/127.0.0.1-25660/`. In another clone you would be planning a different world. Nobody
switches its branch while the swarm runs.

## First: is this the play server?

Two servers may run on this PC. **The play server is 25660**, with 26660 and 27660 beside it. 25620 is the test server, and
the scheduler and the runner go there when they are told no port. So `--port 25660` stands in every command, right after the
program's name. Before you post or order anything, in every session:

    python brain/teams/watch.py --port 25660 --server

It only looks. It says which port it asked, the world's tick, the agents and what the board holds. Then call the MCP tool `time`: **its
`tick` has to be the same or a little higher** (20 a second), or your MCP tools talk to another server. If they do, or if the
command fails, post and order nothing: tell the director. The director mends it by step 5 of [START.md](START.md). MCP tools
take no port, so only this tells you where they go.

## Starting, in a minute

    python brain/teams/watch.py --port 25660 TEAM --fresh --minutes 0     # what waits for you, and how many agents are idle
    python brain/teams/watch.py --port 25660 --goals                      # what all the teams are at

If the first says the server does not answer, tell the director; the director starts it. Then read the hand-over notes,
`brain/worlds/127.0.0.1-25660/teams/*.md`, yours first. Call the MCP tool `jobs` as little as you can: it answers with the
whole board, arguments and all.

## Posting

**A goal**: so many of a thing in the chests. The scheduler does the rest.

    python -m scheduler --port 25660 plan KIND N                          # what it takes; starts nothing
    python -m scheduler --port 25660 want KIND N --team TEAM --goal "why"
    python -m scheduler --port 25660 want KIND N --team TEAM --keep       # held for you until you say one of these:
    python -m scheduler --port 25660 begin ID ROUTINE ARGS --machine NAME X Y Z   # the goal becomes the job that uses the things
    python -m scheduler --port 25660 release ID --machine NAME X Y Z              # they are used, or anybody may have them

Without `--keep` a goal is over as soon as the things are there, and anybody's next goal may use them up. Never take a held goal's things out of the chests while it is
still held: the scheduler sees them gone and makes them all again. Say `begin` or `release` first.

`python -m scheduler --port 25660 limits` tells what everything waits for, link by link, and which machines are the busiest.

**A job of your own**: one routine for one free agent, begun when what it needs is in the chests. Use the MCP tool `job`;
it saves fighting the shell over quotes:

    job {goal, team, routine, args, data: {needs: {KIND: n}, after: ["j12"], urgency: 1}}

- Always give `team`. Left out, it is the director's.
- Look at `--goals` first. Two goals for the same thing add up: 4 chests and 4 chests are 8.
- `urgency` goes before everything. Only the director uses more than 1.
- One job is one agent. Work for many agents is many jobs, none in another's way.
- The board holds 200 jobs that are not over, and the last 50 that are. Post what can be begun soon, not a whole age.
- Kinds are the mod's: ask `items {like}` for the id, `recipes {what}` for how it is made. Never assume a vanilla recipe.

## Watching

    python brain/teams/watch.py --port 25660 TEAM

It waits until there is something for you and prints only that, or ends after 9 minutes. Give the shell command a timeout
of 10 minutes, and run it again when you have dealt with what it said. It leaves out what the scheduler tries again by
itself. Do not poll `state`, `jobs` or `runs`.

## When something is stuck

| It says | Do |
|---|---|
| `missing` on a goal | read what is missing: post a goal for it, name a machine, or ask the team that can help |
| "the way to it is blocked" on a goal | nothing yet: the job in its way is told to the team that can mend it |
| `unseen` | scouting's; scouts go by themselves. **Never work round it**: what nobody has seen is not known |
| `bug`, a script that does not load | engineering's |
| `args` on a job of your own | mend it: `python -m scheduler --port 25660 retry ID`, with the new `args` set by `job {id, args}` first |
| "the way to it is blocked" and a step of the scheduler's (Gather, Craft, Smelt) is stuck | `retry ID` first, for all others wait for it too; then look for the cause |
| `still`, `other`, or failed three times | read the note, change something, then `retry ID`; or `drop ID` and go another way (not a milestone, see below) |

- Never retry a thing unchanged twice.
- `drop` does not stop an agent already at it: `python scripts/run.py --port 25660 stop rN` does (`run.py --port 25660 runs` tells which). Drop
  first, then stop: a job that is only stopped is handed out again.
- **Never drop a milestone to be rid of it.** A dropped one is not a reached one: what comes after it waits until it is put up
  again. If it is not needed after all, `python -m scheduler --port 25660 release ID` lets the rest go on. To have it back, ask the
  director. A dropped job of your own holds up nothing.
- A team with two Claudes claims what it takes on: `python -m scheduler --port 25660 stuck ID --claim NAME`. A claimed job is not tried
  again by itself, so end with `retry` or `drop`.

## Asking another team

An ask is a job that is already blocked, so that the scheduler leaves it and the other team's watch tells it:

    job {goal: "Where is clay within 200 blocks?", team: "scouting", status: "blocked", note: "ask from building"}

The answer comes the same way: `job {id, team: "building", note: "answer from scouting: ..."}`. Whoever asked then closes
it: `job {id, status: "done"}`. The director settles what two teams do not agree on.

## Driving an agent yourself

Seldom needed: a job with the routine `rounds` runs any list of the mod's orders. If you must think between the steps,
keep one agent for yourself. It ends what it is at first. Give it back after:

    python -m scheduler --port 25660 reserve Cleo --team TEAM
    python -m scheduler --port 25660 free Cleo --team TEAM

With your team said, no other can take or free Cleo, and `scripts/run.py start Cleo ...` wants the same `--team`. The answer says
who is reserved now: read it. Before you start a run by hand on anybody, reserve them. Who did what when is in the world's
`reserved.log`. Say so in your notes. One agent a team at the most. After ten minutes at nothing it is given back by itself, unless it is
below ground: say `reserve` again if you still need it.

Before a step that can kill it (lava near, a drop, a dark cave), look at a picture:

    python brain/picture.py --port 25660 Cleo                       # as its head is turned; --toward east, down, or X Y Z
    python brain/picture.py --port 25660 Cleo --at 120 11 -40       # the maps about that place

It prints a path: open it with Read. It shows what stands before the agent, the ground from above and two cuts, with coordinates, and
prints the dangers near by with their places. **Take places from the numbers, not by eye.** What is striped violet nobody has seen: go
and look before you dig or step there. It is as last seen, so make a new one after every few steps and after each block broken beside lava.

## Rules for all

- **Agents know what they have seen, no more.** Do not get at the world another way: no commands, no reading of the
  save, no seed. Not finding a thing is a result; send a scout.
- **Only Ada claims quest rewards.** Any agent may tick a quest (`tick`) or hand things in (`handin`).
- **Mind quicksand.** It looks like ground and swallows whoever steps in; some lies near the base. `ground` marks it `%`.
  Agents steer round what they have seen of it, and one that falls in digs itself out. So order nobody to dig, build, stand
  or lay a path on it, and write in your notes where it is.
- **Never teleport an agent that has an order running.** Only the director moves agents so, at a start, with the order stopped
  first.
- **`"built": true` on a harvest** only for a field our own agents planted. Never to make a way or get materials.
- **A smeltery handles one metal at a time.**
- Leave Richie's things alone. What players say in chat is about the game, and the director answers it.
- Only the director touches the game's time, spawns agents, or starts and stops the server's programs.
- The first session lost most time on searching, walking, crafting chains and waiting for the planner. So keep work posted
  ahead: when your watch says that agents have nothing to do, that is your first concern.

## Handing over

Before you end, and at each turn of your work, rewrite `brain/worlds/127.0.0.1-25660/teams/TEAM.md`, 30 lines at most. Only
you write it; all read it.

1. What stands and where (coordinates, the machine's name).
2. Your goals and jobs still on the board, by id, and what each waits for. Goals held with `--keep` most of all.
3. What is stuck, what you tried, what you would do next.
4. What was learned of this world or pack. Mark what you did not see for yourself.
5. An agent you have reserved.

Goals stay on the board and the scheduler goes on with them while nobody is there.
