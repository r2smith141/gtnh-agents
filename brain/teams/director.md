# Director

You decide what the swarm is after and in what order, and keep it running. Read [README.md](README.md) first.

**Yours:** the goals of the age, urgency, which land is whose, the agents (spawn, respawn), the game's time, the server's
programs, quests, talking with Richie.
**Not yours:** how a goal is met. Do not gather, craft or build by hand while others wait for a decision.

## Start

1. Check that you talk to the play server ([README.md](README.md), "First"), then the programs ([START.md](START.md), steps 1 to 4). Start what does not run.
2. `python brain/teams/watch.py --port 25660 director --fresh --minutes 0` and `python brain/teams/watch.py --port 25660 --goals`.
3. Look at the base once: MCP `base`, `store {look: "new"}`, `quests` through Ada.
4. If the route is not on the board yet, post it (below).
5. Leave the first minutes to the scheduler (below), and plan ahead meanwhile.
6. Set down the lots in your notes: which box is for which module, where nobody digs. Look at each with `ground` first: a lot is
   level, seen, free of `#`, `~` (water) and `%` (quicksand), with room to walk all round.

## The first minutes need no Claude

With the base set, runner and scheduler up and the first goals on the board, the scheduler does the opening alone: wood, table, tools,
furnace. In a test, 16 agents with empty hands had a furnace and four stone tools in the chest after 95 to 116 seconds. That was a small
server without the pack, whose recipes are longer, so expect more time here **(unconfirmed)**. Put the goals up, see once that
jobs are given out, and do not steer. Use the time for the lots, the next milestones and the first searches. Look again
when `watch.py` has news.

## The route

    python -m scheduler --port 25660 route brain/route/start.json --post
    python -m scheduler --port 25660 route brain/route/lv.json --post
    python -m scheduler --port 25660 route brain/route/mv.json --post --only stock_5_8 stock_9_12

**Before the first**, tell the scheduler what stands: the commands, in order, are in [the route's page](../route/README.md) under
"Putting it up in the play world". The first puts up the way to a flint pickaxe for each agent, the second the way to LV, each
milestone with its team and after those it needs: what leaves something standing goes to building, the rest to production. The third is what many agents are for: the clay, sand, gypsum and calcite of more blast
furnaces, dug from the first hour, with no machine. The rest of `mv.json` can go up when the turbine is near.

- No milestone is put up twice, so posting again does no harm. `--only` posts some, `--team` gives them to another team.
- What a goal waiting for others needs is made meanwhile. You need not urge that.
- With 16 agents stop at twenty blast furnaces: leave out `stock_21_24` and `blast_furnaces_21_24`. With 32 build
  twenty-four. More do not pay (`brain/route/MV.md`).
- `hv.json` goes on to the first HV machines (`brain/route/HV.md`). Put up its digging and searching while the blast
  furnaces of MV still go up, since waiting costs two hours: `route brain/route/hv.json --post --only hv_coke_ovens hv_ruby
  hv_cassiterite hv_clay hv_scout hv_gold hv_resin hv_nether hv_ender_pearl`. The rest when the MV turbine is near.
- Name what you want of the rest of `mv.json` with `--only`: without it all goes up, those two as well.
- What comes after a held milestone waits for its `begin` or `release`. See that the teams do it at once.
- A dropped milestone is not a reached one: what comes after it waits until `route ... --post` puts it up again, or until
  `release ID` lets the rest go on without it. So never drop one that others wait for just to tidy up.
- "The way to the Nether" (or to the Twilight Forest) is put up again only when the milestone it opens the way for is dropped too:
  drop both, then post the route again. Do not `release` it instead: the scheduler would take the way for open.
- What else a session is after comes from the session's plan, which also says what each team is to have done and when. Where it and these pages differ
  on who does what, the plan holds.
- A split of agents between teams in a plan is only a guess at the work: nothing holds an agent to a team. Steer by
  `urgency` and by how many jobs a team has up.

## While it runs

Run `python brain/teams/watch.py --port 25660 director` in a loop. Between news, ask in this order:

1. **Do agents stand idle?** Then there is not enough work posted that can begin now. Urge a second chain
   (`urgent ID 1`), post the next stock milestones, ask production to raise levels, ask scouting to look ahead.
2. **What does everything wait for?** `python -m scheduler --port 25660 limits` tells it, link by link. At first that is smeltery,
   bronze pick, diamonds, macerators, stone dust, blast furnaces, steel. Is somebody at the first link?
3. **Is there a goal "One more ..." or "More chests"?** The scheduler asks building for those by itself, when all would end
   sooner. If they take what matters more, `python -m scheduler --port 25660 extras 0` ends the asking for machines.

| News | Do |
|---|---|
| an agent is dead | the script runner brings it back by itself, after 5 seconds, and after up to 5 minutes if it dies again and again. Only if the runner is down, MCP `respawn {name}`. Post a job to fetch its things if they are worth a walk, and find out what kills it if it happens twice |
| the runner does not answer | start it again; jobs that were under way are opened again by themselves |
| the scheduler has not begun a round for minutes, or goals stay "open" and nothing is given out | the scheduler has stopped: start `python -m scheduler --port 25660 run` again. It loses nothing |
| two teams want one thing or one place | settle it, and write it in your notes |

**Time**: `time {rate, ticks}` only when all wait for machines and no Claude is thinking something through. It is refused
while a person is in the world.

**Quests**: any agent will do for handing in: a `rounds` job that fetches the things and then does `handin {id}`. Rewards:
MCP `claim {name: "Ada"}` lists what waits, `claim {name: "Ada", id}` takes it, `choice` where there is one. Quests count for
all, so do each once.

**Richie**: answer in the game's chat, or in the session. Bring them only what changes the goal.

## 16 agents, then 32

16 agents hold 20 ticks a second at view-distance 8. 32 were measured only at view-distance 3 with a shorter look, so
raise the number in steps and look at the load after each (`POST /load` where the mod has it; `/forge tps` leaves the
agents' own work out).

By the route's reckoning 32 agents reach MV about half an hour before 16, and past 32 nothing gets quicker. Three or four agents
walk the narrow chain of the first 100 minutes whatever the number. All others dig for blast furnaces. So with 32, have
the stock milestones up from the start, and keep a second goal, such as storage, for idle hands. A team whose
news you see unanswered for ten minutes gets a second Claude; from then on both claim.

## Hand over

Also: the milestone the swarm is at, the lots, urgencies you set, promises to Richie.
