# Setting up and running GTNH Agents

This file is for whoever sets the mod up or works with it, and is written so that an AI coding session (Claude Code
or another) can follow it start to finish. `README.md` says what the mod is and lists every order;
`brain/PLAYBOOK.md` is what a planner should know before it gives the agents work.

If a person asked you to "set this up", do steps 1 to 5 in order and run each check before going on. Ask the
person only for what step 1 lists.

## What gets set up

| Part | Where it runs | What it is |
|---|---|---|
| The mod | the GT New Horizons server's `mods/` | one jar; clients need nothing, and one that has the same jar shows the agents' pins, job board and tasks ("The board in the game") |
| The planner | wherever Claude Code runs | Claude Code with the mod's MCP server added: the agents' orders are its tools |
| `brain/agentd.py` (optional) | beside the planner | hands what players type in chat to headless Claude Code sessions |

The mod serves its control API on `127.0.0.1:25620` of the server's machine. Everything else talks to that port.

## 1. What to find out first

- **The server's directory** (the one holding `mods/`, `config/`, `server.properties`) and **how it is started and
  stopped**. The mod is loaded only at a start, so installing it means one restart.
- **Whether people are playing on it now.** Do not restart a server somebody is on without the owner's word.
- **Whether Claude Code runs on the server's machine.** If not, see "The server on another machine" below.

What it was made and tried on: GT New Horizons 2.9.0 (Minecraft 1.7.10, Forge 10.13.4.1614), a dedicated server
under Java 21 on Linux. The server's side of the mod compiles against Forge alone and finds GregTech, Tinkers' Construct and the quest
book as they stand on the server, so nearby versions of the pack are likely to work but have not been tried.
Single player (the client's built-in server) has not been tried either.

## 2. Install the mod

1. Get the jar: `gtnhagents-<version>.jar` from <https://github.com/philipxjm/gtnh-agents/releases/latest>

       gh release download --repo philipxjm/gtnh-agents --pattern 'gtnhagents-*.jar' --dir <server>/mods/

   or build it ("Working on the code" below).
2. It goes in `<server>/mods/`. Take out any older `gtnhagents-*.jar` there.
3. Restart the server.

## 3. Check that it is up

    tail -n 3 <server>/logs/gtnhagents.log
    curl -s http://127.0.0.1:25620/agents

The log's last line reads `control API on 127.0.0.1:25620 (MCP at /mcp)`, and the answer is
`{"ok":true,"agents":[]}`. The first start also writes `<server>/config/gtnhagents.cfg` ("The config" below).

If not:

- **No `logs/gtnhagents.log`**: the mod was not loaded. Is the jar in `mods/` of the server that was started? Look
  for `gtnhagents` in `logs/fml-server-latest.log`.
- **`control API failed to start`** in the log: the port is taken. Set another `I:port` in
  `config/gtnhagents.cfg` and restart; use that port everywhere below.
- **The log is fine but curl gets nothing**: curl is running on another machine than the server (see below).

## 4. Connect Claude Code

    claude mcp add --transport http gtnh-agents http://127.0.0.1:25620/mcp

Add `--scope user` to have it in every directory, and `--header "Authorization: Bearer <token>"` when a token is
set. `claude mcp list` should show `gtnh-agents` connected; a session started after that has the orders as tools
(`spawn`, `state`, `goto`, `gather`, `craft`, … 57 of them; each tool's description says what it takes).

A planner without MCP can use the same orders over plain HTTP: POST JSON to `http://127.0.0.1:25620/<order>`.

    curl -s http://127.0.0.1:25620/spawn -d '{"name":"Ada"}'
    curl -s http://127.0.0.1:25620/find -d '{"name":"Ada","what":"ore:logWood","radius":32}'
    curl -s http://127.0.0.1:25620/gather -d '{"name":"Ada","what":"ore:logWood","count":8,"wait":120}'
    curl -s http://127.0.0.1:25620/despawn -d '{"name":"Ada"}'

## 5. A first errand

In a Claude Code session with the MCP server connected (in a clone of this repository, so the playbook can be
read):

> Read brain/PLAYBOOK.md. Then spawn an agent called Ada, tell me where it is and what it carries, and have it
> gather 8 logs from the nearest trees and craft a crafting table.

What to expect: a new agent joins at the world's spawn in the server's game mode, like a new player, and is in the
player list; it walks to the trees (nothing is teleported), breaks logs at the speed of a bare hand, and crafts.
Players on the server see it do so. An agent keeps its inventory and place between sessions under its name.

## Tasks from the game's chat (optional)

    git clone https://github.com/philipxjm/gtnh-agents && cd gtnh-agents
    brain/agentd.py                              # the server on 127.0.0.1:25620
    brain/agentd.py --port 25621 --model sonnet --budget 2

Needs `python3` (no packages) and a recent `claude` command, logged in. Then, in the game: `Ada, go get some iron`.
The README's "Asking in chat" says what can be asked and how the sessions are kept.

`agentd.py` starts each planner with only the agents' tools and one notes file
(`brain/worlds/<host>-<port>/NOTES.md`): no shell, no web, none of the user's own settings, hooks or MCP servers.
What players type reaches that planner, so do not widen what it may touch. On a server with other people on it, set
`masters` in the config to the names that may ask; every ask spends the Claude account's tokens (`--budget` caps
one ask, in dollars).

## The board in the game (optional)

The agents can pin places on the players' map (`pin`, `unpin`, `pins`) and keep the swarm's jobs on a board (`job`,
`jobs`). A player sees them in the game with the same `gtnhagents-<version>.jar` in their own client's `mods/`:

- pins are JourneyMap waypoints: on the minimap, the full map, and marked in the world. They are never written to
  JourneyMap's files. One deleted in JourneyMap's list stays off that player's map until they join again.
- the key L (Controls, "GTNH Agents") opens the board: the jobs, and the pins with a button to remove one for all.
- looking at an agent (up to 48 blocks off, with nothing solid between) shows a bubble over its head: the goal of the
  job it has taken, and under it what its body is doing just now. Without either it says "Waiting for work". It needs
  the jar on both sides; with an older one on either, all but the bubble works.

A player without the jar can join as before and reads of each new pin in chat. Without JourneyMap the board still
works. Both are kept in the world's `gtnhagents-board.json`. In single player the client's jar serves the control API
too, on the port in the client's own config.

The board only records jobs: it starts nothing. A pin's answer says nothing of what stands there, so pinning is no
way for an agent to look at what it has not seen.

## Progress in the browser (optional)

    python brain/progress.py --port 25660        # then open http://127.0.0.1:28660

The milestones of the route as a graph (done, in progress, ready to build, stuck, can start, waiting) and the job board as
another: each step leads to the goal it is for. Click a box for what it needs, what it waits for and who is at it. It only looks,
and asks the mod for `jobs` every 10 seconds at most, while a page is open. Run it in the clone that the scheduler runs in,
where `brain/worlds/` holds the milestones reached. With the server off these still show; add `--board
<world folder>/gtnhagents-board.json` for the jobs as they were saved. The page is for that computer alone.

The board says which goals a step is for. That one step feeds another is worked out from what they take and make, so such a line
is missing where the two name a thing differently (`ore:plankWood` and a sort of planks).

## The config

`<server>/config/gtnhagents.cfg`, read at a start (written here as category.key):

| Key | Default | |
|---|---|---|
| `control.enabled` | `true` | serve the control API |
| `control.host` | `127.0.0.1` | the address it listens on; keep it local |
| `control.port` | `25620` | |
| `control.line` | `0` | port of the line scripts hold open, always on 127.0.0.1; 0: the control port + 1000, -1: none |
| `control.token` | empty | a secret every request must carry (`Authorization: Bearer <token>`) |
| `agents.max` | `8` | agents in the world at once |
| `agents.think` | `15` | ms of a tick all agents together may look for ways, in equal parts; `0`: no bound |
| `agents.look` | `10` | ms of a tick all agents together may look about (many of them: each less than `sight.micros`); `0`: no bound |
| `agents.rejoin` | `true` | agents in the world at a stop come back at the next start |
| `agents.masters` | empty | who may ask in chat, comma separated (operators always may); empty: anyone |
| `agents.party` | empty | the player whose quest party the agents belong to, by name (below); empty: none |
| `agents.claims` | empty | the one agent that may claim quest rewards, spelt exactly; empty: none |
| `agents.protect` | `true` | agents do not break what players have built |
| `sight.range` | `96` | how far the agents see, in blocks |
| `sight.hearing` | `16` | how far they know of what lives without seeing it |
| `sight.micros` | `700` | the time an agent's looking may take of a tick, in microseconds |
| `lab.enabled` | `true` | a dimension of plots where builds are tried for nothing (README, "The lab") |
| `lab.dimension` | `125` | its number, one no other mod has |
| `lab.plots` | `64` | how many plots there may be |
| `lab.refused` | empty | more that is not let into the lab because it reaches out of its plot, beside what never is (README) |
| `time.enabled` | `false` | planners may warp and hold the game's time (below) |
| `time.most` | `20` | the most times the usual pace that may be asked for |
| `time.withPlayers` | `false` | warp also while a person is in the world |

### Quests shared with a player

Members of a party in the quest book (BetterQuesting) share what they get done. With `agents.party` set to a player's
name, every agent in the world that is in no party is taken into that player's, one every two seconds, new ones too.
The player makes the party once (quest book, Party) and has to own it, be an admin of it or be an operator; they need
not be online.

- An agent joins on the terms the book has for anyone: the progress it made alone is wiped, the party's finished quests
  count as finished for it, and their rewards count as claimed.
- From then on what one member does counts for all, whoever is offline included. Each member claims rewards for
  themselves (the pack's `syncQuestRewards` is off). Of the agents only the one named in
  `agents.claims` may: the mod refuses the others, and keeps from them what a quest pays out by itself. Naming another
  agent later lets that one claim what is unclaimed for it, so choose one and keep to it.
- Any agent may tick a box (`tick`) or hand things in (`handin`), as a player does by the book's buttons.
- An agent put out of the party stays out, over restarts too, until it is invited from the quest book again.
- `party {name}` tells an agent's party and invitations. With `agents.party` empty, `party {name, accept}` accepts one.

### The game's time

With `time.enabled` on (a dedicated server only), the order `time` runs the server's ticks faster through a long wait,
or holds them while a planner thinks. A warped tick is a whole tick, so what takes 200 ticks still takes 200: count a
run in ticks (`time` tells the world's `tick`), not in minutes.

- `time {rate, ticks}` warps for so many ticks at the most. It ends early when any agent's task ends, one is hurt,
  something is asked in chat or a person joins. It is refused while an agent has nothing to do, unless `idle: true`.
- `time {auto: 10}` warps whenever every agent is at a task, till `auto: 1` or a restart.
- `time {hold: 30}` stops the ticks for up to 60 seconds. Orders that only look are answered; the first other order,
  from any planner, lets time go on.
- While a person is in the world time keeps its usual pace. `time.withPlayers` lifts that for the warp, not for the
  hold. That setting has not been tried with a real client.
- The server runs what it can: with ticks of 25 ms no more than 40 a second, whatever was asked.
- By their code, GregTech's and AE2's machines count ticks (a vanilla furnace was measured, theirs not yet). A few
  things go by the clock on the wall and so come round less often per tick in a warp: repeatable quests,
  ServerUtilities' timers and backups, cooldowns of the vending machine's trades. Chunks come from the disk by the
  clock too, so an agent on the move may wait more ticks for them.
- The world is saved every 900 ticks, warped or not: at 20 times the pace every 2 to 3 seconds.

The hook is a mixin on the server's loop, so the mod needs UniMixins (the pack has it).

## Keeping it safe

- Whoever reaches the control port commands the agents and may add players past the whitelist and the player
  limit. Leave `host` on the loopback. If anything but the planner can reach the port, set a `token`.
- Agents are players: they can die, be kicked or banned, count for sleeping and load chunks. They take nothing
  they were not told to and, with `protect` on, break nothing somebody built (the README's "In a player's base").
- There is no skill for fighting yet. On Peaceful the agents are safe; elsewhere they are hunted like any player
  and a planner has only `attack` and running. All the long runs in the README were on Peaceful.

### The server on another machine

Leave the port on the server's loopback and bring it over with a tunnel from the planner's machine:

    ssh -N -L 25620:127.0.0.1:25620 <user>@<server>

Then everything above works unchanged against `127.0.0.1:25620`. Set a `token` if other accounts share either
machine.

## Giving the agents work

- Read `brain/PLAYBOOK.md` first: how a task goes, how to work in a player's base, and what was learned of this
  pack (what tools the first ores want, how the steam machines are fed, where sulfur is). It is the system prompt
  `agentd.py` gives its planners.
- Order whole errands (`gather`, `craft`, `smelt`, `fetch`, `stow`, `queue`) and let the mod find the way; the
  single keys and clicks (`hold`, `click`, `dig`) are for what no skill covers.
- A long order answers `running` after its `wait` (45 seconds over MCP unless given). Go on with `wait` (one
  agent) or `next` (any of several), not by asking `state` over and over.
- `ok: false` comes with an `error` in words that is true of the world: change the plan rather than send the same
  order again.
- A kind of thing is written `minecraft:log`, `minecraft:log@1`, `ore:logWood`, `~copper ore` (by what it is
  called), `any:food`, `any:fuel`, or several with `|` between. `items {like}` finds the id of a thing by name;
  `recipes {what}` says what makes it, GregTech's machines included; `quests` reads the quest book.
- A dead agent stays dead until `respawn`.

## Known limits

- No defence against monsters (see above).
- An agent can hang walking in a strong water current; `stop` ends the order.
- An agent whose only pickaxe is broken will not dig its way home: mend the tool (`mend`) or bring it another.
- `give` in a crowd may be picked up by whoever stands nearest.
- The single `dig` order checks neither for lava behind the block nor for a drop under it; `gather` and `break` do.
- A pillar built to climb out of a shaft is left standing.
- An ask to "agents" at large is planned by one session for all free agents.

## Working on the code

    python tests/scheduler_test.py   # the scheduler, without a server
    ./gradlew build          # JDK 21; the jar is build/libs/gtnhagents-<version>.jar (not -dev, not -sources)

The version comes from the git tag (`git describe`). The build is the GT New Horizons mod template's
(RetroFuturaGradle); the first one downloads and decompiles Minecraft and takes some minutes.

Where things are (`src/main/java/com/philipxjm/agents/`):

| | |
|---|---|
| `AgentsMod`, `Agents`, `Agent`, `AgentConnection`, `Packets` | the mod, the roster, one agent's body, its connection to nowhere, its acts as a client's packets |
| `Line` | the scripts' way in: orders and events on one connection held open (`scripts/`) |
| `Control`, `Mcp`, `Tools` | the HTTP control API, the same as an MCP server, and the orders as a planner is told of them |
| `Terrain`, `Pathfinder`, `Navigate`, `Burrow` | the world as a body meets it, A* on foot, walking a way, a way dug or built where none goes |
| `Task`, `Tasks`, `Routine`, `Sequence` | things done over ticks: the simple ones, tasks written as straight-line code on their own thread, queues |
| `Skill`, `Skills`, `Scan`, `Spec`, `Inv` | the hands every skill is made of, the skills by name, finding blocks, kinds as written, the inventory |
| `Recipes`, `Craft`, `Machines`, `Smelt`, `Tend`, `Store`, `Mend` | the server's recipes and a solver, crafting by clicks, GregTech's recipe maps, furnaces, one visit to a window, chests as a store, Tinkers tools mended |
| `sight/Sight` | what the agents have seen, which is all they are told of the world (the referee: not to be loosened to make something work; `tests/sight.py` holds it to that) |
| `LabWorld`, `Lab`, `LabHands`, `LabLinks`, `LabLayout`, `LabTest`, `LabSave`, `LabOrders`, `LabFigure` | the lab: its dimension, its plots, what is done on one, what is not let onto one, a test run, a build kept or told, the orders, the figures visitors see at work (`tests/lab.py`) |
| `modules/` (not Java) | the building modules: machines with ports that fit on lots, their rules, what the lab is sent to build and test them, and `build.py`, which turns one into jobs that agents build it by in the real world (`modules/README.md`, `tests/modules.py`, `tests/assemble.py`, `tests/assemble_live.py`) |
| `Built` | what players have built, read off the world, and kept from the agents |
| `Portal` | obsidian cast in place, the portal built, the way through |
| `Board`, `Bubbles`, `Wire`, `GameSide`, `client/` | the pins and the job board, what each agent is at in plain words, the line to a player's game that has the mod, and what it does there: `PlayerGame`, `MapPins` (JourneyMap), `BoardScreen`, `TaskBubble` (over the agent looked at) |
| `Time`, `mixin/ServerLoop` | the game's time warped and held (`tests/time_warp.py`), and the place in the server's loop where that is done |
| `Inbox`, `Quests`, `Claims`, `Party`, `AgentLog` | chat asks kept for the planner, the quest book read, its buttons (and who may have rewards), its party shared with a player, `logs/gtnhagents.log` |

Outside the mod: `scheduler/` works out what a goal still needs and hands the jobs to free agents (`scheduler/README.md`).
`brain/teams/` is how five Claudes run a swarm together: `README.md` for all, a page for each, `START.md` to start them.

The mod writes its own log, `logs/gtnhagents.log`: look there first when an order did something odd.

The tests (`tests/*.py`) drive a live server and are tied to the author's two test servers: they expect the server
directory at `~/fun/gtnh-testserver29` (flat world, control port 25620) or `~/fun/gtnh-minetest` (generated world,
25621), an `rcon.py` in it, and the factory harness mod (it builds the tests' props; its source is
`factory/harness` in <https://github.com/philipxjm/gtnh-blueprint>). `deploy.sh` builds, installs and restarts
those servers. `tests/player.js` and `tests/seen.js` use a Mineflayer client that is not published. To try a
change without all that: build, put the jar on a server of your own, and drive it with curl as in step 4.
