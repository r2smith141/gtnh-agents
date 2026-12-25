# Starting the five

For whoever starts the sessions. All of it on the PC the server runs on: the ports are loopback only. Commands are
run in the one clone all share, called CLONE below.

## In this order

| | What | Good when |
|---|---|---|
| 1 | **Config** `config/gtnhagents.cfg`, before the server: `agents.max` 16 (32 is the next step), `agents.claims=Ada` (never another name later), `agents.party=` the player's name, `control.host=127.0.0.1`, `control.port=25660`. In `server.properties`, `max-players` well above the agents, so that a person can always join | |
| 2 | **Server**, world backed up first | `curl -s http://127.0.0.1:25660/agents` says `"ok":true`, and `python brain/teams/watch.py --port 25660 --server` shows the play world |
| 3 | **Script runner**, in a window of its own: `python scripts/run.py --port 25660 serve` | "the mod is there" |
| 4 | **Scheduler**: once for a world `python -m scheduler --port 25660 base X Y Z` (where the chests are); then in a window of its own `python -m scheduler --port 25660 run` | no line "waiting: ..." |
| 5 | **MCP**, once, in CLONE: `claude mcp add --scope local --transport http gtnh-agents http://127.0.0.1:25660/mcp` | in CLONE, `claude mcp get gtnh-agents` says connected, and port 25660 |
| 6 | **Agents**: `spawn` them, Ada first, four at a time | `python scripts/run.py --port 25660 bodies` lists them |
| 7 | **Director**, alone, until its first goals are up and shared out | `python brain/teams/watch.py --port 25660 --goals` |
| 8 | **The other four**, together: chests, searches and stock all begin in the first minutes | each has a job under its name in `--goals` |

- **25660 is the play server; 25620 is the test server**, and a program that is told no port goes there. The runner, too, is
  started with its port, or it serves the wrong world.
- The MCP entry holds for sessions started in CLONE, and there it goes before one of the same name for all folders, which may
  well name the test server. A session that ran already has to be started again to see it.
- Steps 3 and 4 in windows of their own, not inside a Claude session: they must outlive it.
- With a token in the config: set `GTNH_TOKEN` to it in every window. The runner, the scheduler, `watch.py` and
  `modules/build.py` all read it.
- `view-distance` and `sight.micros` go by the number of agents: the session's plan says what to set. 32 agents were
  measured at `view-distance=3` and 200.
- Before the goals go up: all agents at the hut and in the player's quest party (`party {name}`), then one quest done by one
  agent, to see that it counts for all.
- Do not run `brain/agentd.py` beside the five: it gives the same agents orders of its own.
- One runner and one scheduler a world. A second runner refuses to start; a second scheduler does no harm.
- To stop: the five write their notes, then the scheduler, the runner, the server.

## The briefs

Start each session in CLONE and give it its text as it stands, with the link to the session's plan under it if there is one.

**Director**

> You are the director of a swarm of agents playing GT New Horizons. Read brain/teams/README.md, then
> brain/teams/director.md, and work by them. First make sure that you talk to the play server, port 25660, as README.md says. Then check that server, script runner and scheduler run (brain/teams/START.md).
> Put up the goals for this session, give each to its team, and keep the swarm busy. The other four Claudes start once
> your goals are up. Go on until you are told to stop, then write your hand-over notes.

**Scouting**

> You are the scouting Claude of a swarm of agents playing GT New Horizons. Read brain/teams/README.md, then
> brain/teams/scouting.md, and work by them. Before you post or order anything, make sure that you talk to the play server, port 25660, as README.md says. Have found what the route needs next before anybody asks for it. You see only what
> agents have seen. Go on until you are told to stop, then write your hand-over notes.

**Production**

> You are the production Claude of a swarm of agents playing GT New Horizons. Read brain/teams/README.md, then
> brain/teams/production.md, and work by them. Before you post or order anything, make sure that you talk to the play server, port 25660, as README.md says. Keep the chests ahead of the goals on the board and leave no agent idle. Go on
> until you are told to stop, then write your hand-over notes.

**Building**

> You are the building Claude of a swarm of agents playing GT New Horizons. Read brain/teams/README.md, then
> brain/teams/building.md, and work by them. Before you post or order anything, make sure that you talk to the play server, port 25660, as README.md says. Build what the board holds materials for, on the director's lots, and name each
> machine to the scheduler. Go on until you are told to stop, then write your hand-over notes.

**Engineering**

> You are the engineering Claude of a swarm of agents playing GT New Horizons. Read brain/teams/README.md, then
> brain/teams/engineering.md, and work by them. Before you post or order anything, make sure that you talk to the play server, port 25660, as README.md says. Mend broken scripts first, then get the next modules through the lab of a
> test server, never the one holding the real run. Never touch the vision module. Go on until you are told to stop, then write your hand-over notes.

A second Claude for a team gets the same brief, with this added:

> You are the second Claude of this team. Before you work on a stuck job, claim it:
> `python -m scheduler --port 25660 stuck ID --claim TEAM-2`. Leave what the first has claimed. Agree with the first, in the team's notes, who does what.
