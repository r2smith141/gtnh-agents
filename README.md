# GTNH Agents

A server-side mod for GT New Horizons (Minecraft 1.7.10): helper agents that are players in every way but the
account. An agent is a real `EntityPlayerMP` on a connection that leads nowhere. The server's own code moves it,
feeds it, hurts it and checks what it does; mods see a player. A planner (Claude Code) gives the orders.

Status: the body works and finds its way; the skills (find, explore, gather, break, place, craft by the server's
recipes, tend, smelt, store, give, mend, eat) make whole errands of one order; a planner (Claude Code) says what is
wanted and the mod sees to how. A player can ask for things in the game's chat ("Ada, go get some iron") and have
them done (see "Asking in chat"). With the mod ten agents went from bare hands to a Basic Steam Turbine full of EU
in a generated survival world in four hours (see "The LV run").

## Quick start

For a GT New Horizons 2.9.0 server you run yourself, with Claude Code on the same machine. Clients install
nothing.

1. Put `gtnhagents-<version>.jar` from the [releases](https://github.com/philipxjm/gtnh-agents/releases/latest) in
   the server's `mods/` and restart the server.
2. Check it: `curl -s http://127.0.0.1:25620/agents` answers `{"ok":true,"agents":[]}`.
3. Give Claude Code the agents' orders as tools:

       claude mcp add --transport http gtnh-agents http://127.0.0.1:25620/mcp

4. Ask, in Claude Code: "Spawn an agent called Ada, have it gather 8 logs from the nearest trees and craft a
   crafting table." A planner does better having read `brain/PLAYBOOK.md` first.
5. To ask in the game's chat instead ("Ada, go get some iron"): clone this repository and run `brain/agentd.py`.

[AGENTS.md](AGENTS.md) is the whole of this with its checks, the config, a server on another machine, what to keep
safe and what does not work yet. It is written to be followed by an AI session: clone the repository and tell
Claude Code "follow AGENTS.md and set this up on my server at <path>".

## How it works

- **Joining** goes through `ServerConfigurationManager.initializeConnectionToPlayer`, so every mod's login
  handler runs. The profile is offline-style: the id is made from the name (`Agent:<name>`), so an agent keeps its
  playerdata (inventory, place, quests) between sessions.
- **The body** is ticked by the mod where a client's movement packets would tick it: keys in (forward, strafe, jump,
  sneak, sprint), the server's physics out. Nothing is teleported.
- **Acts** are a client's packets handed to the server's own handlers (dig, place, use, click a window, attack), so
  the server's rules and the mods' hooks apply. On top, the mod checks what a client's own code would: the arm's
  reach, a clear line of sight to the block's face, the ticks a block takes to break with what is in hand.
- **Orders** come over local HTTP (`config/gtnhagents.cfg`: 127.0.0.1:25620 by default). The mod's own log is
  `logs/gtnhagents.log`.

## Asking in chat

    brain/agentd.py                 # listens to the server on 127.0.0.1:25620; needs python3 and `claude`, logged in
    brain/agentd.py --port 25621 --model sonnet

Then, in the game:

    Ada, go get some iron                      (or "@Ada …", "Ada: …")
    Bea, find rubber trees and tell me where
    agents, set up a wheat farm by the lake    (whichever agents suit; "agents, spawn a helper called Cyd")
    Ada, smelt the ore in the big chest and put the ingots in this chest     ("this": what you are looking at)
    Ada, harvest my wheat and replant it
    Ada, follow me        …        Ada, wait here
    Ada, stop

A line that begins with an agent's name is kept by the mod (`/inbox`); `agentd.py` hands it to a headless Claude
Code session, which looks the world over, plans, gives the agent its orders over MCP, and answers in chat as the
agent: a line when it starts, at the turns of a long task, and when it is done (things asked for are brought to
the asker and thrown at their feet). What it knows of the pack it looks up as it goes (`recipes`, `items`,
`quests`); what it learns of the world it writes in `brain/worlds/<server>/NOTES.md` for the next task.

- One session per agent, so two agents can be at two tasks at once; a session is taken up again for the next
  ask, so "no, the other chest" is understood. After an hour of quiet, or a dozen asks, it starts afresh from the
  notes.
- A new line to an agent at work interrupts its planner, not its hands: the agent goes on with its order while
  the planner reads the line and decides. "stop" ends the task and the order.
- `brain/route` is the way from a flint pickaxe to the first LV machines, as a page (`README.md`) and as data for a
  scheduler (`lv.json`). `MV.md` and `mv.json` go on from there to the electric blast furnace and the first MV
  machines, and `HV.md` and `hv.json` from those to the first HV machines.
- `brain/PLAYBOOK.md` is what the planner is told: how a task goes, and what was learned of this pack. Edit it
  to change how the agents think.
- `config/gtnhagents.cfg`: `masters` (who may ask; anyone unless set), `rejoin` (the agents in the world when the
  server stops come back when it starts).
- `/tell {to, text, from, at}` puts an ask in the inbox from outside the game (another front end, a test);
  `/say {text, player}` says a line to players from the mod.
- The session has only the agents' tools and its one notes file (the only file it may read or write): no shell,
  no web, none of your own Claude Code settings, hooks or MCP servers. Whoever may ask in chat steers a planner on
  your machine and spends your tokens: set `masters` on a server that is not yours alone. `--budget` caps what one ask may cost; logs are under `brain/worlds/<server>/logs/`.

### In a player's base

A player has a house, chests, furnaces, a field; an agent works there as a guest (`Built.java`).

- **What is built is known without being declared.** Blocks of a made kind (planks, bricks, glass, fences, stairs,
  tilled earth, whatever holds things) near each other are a building; one with a sign of use in it (a door, a
  bed, a crafting table, a chest or machine, a field) is somebody's, with the rooms inside its walls, the ground
  under it and three blocks about it. `/base` tells a planner what stands there: chests (and what the agents
  remember of each), furnaces, tables and machines by name, beds, doors, fields and what is ripe.
- **Only what has been seen of it counts.** Till a sign of use in it is seen, no order tells of a building, and the
  plain ground beside it may be dug. A made block of it is left standing from the first, sign or no sign: that refusal
  is the one thing that hints at what is behind it.
- **Nothing of it is broken.** No way is dug through it (`Burrow` goes round, `Navigate` goes in by the door and
  shuts it again behind, gates too), no pillar is left in it, `gather` passes over its blocks (the logs of a
  cabin, the crops of a field, a yard's trees: counted in `leftBuilt`), `break` and `dig` refuse them, and a
  bucket is not filled at its water. `"built": true` on an order lifts this for exactly what that order names,
  for when the player asked for it ("harvest my wheat", "take that wall down"). A place the mod cannot know for
  built (an orchard) is kept by word: `/base {claim: [box], as: "Phil's orchard"}`.
- **The agents' own home is kept too** (`Home.java`), though it may be of plain earth: a dozen blocks or more that
  they put down near each other with a chest, a furnace, a table, a bed or a door among them, what those shut in,
  and two blocks of the ground under them. `/base` lists it in `homes`. Crops, leaves and tall grass in it are
  still for the taking, and `"built": true` alters it.
- **The chests are used as a player uses them**: `/store`, `/fetch`, `/stow` (like to like;
  a chest carried is put down beside full ones) and `/tend` for the
  one chest meant; chests of every sort count. The asker's eye says which: an ask carries the block they were
  looking at (`looking`), which is what "this chest" and "that tree" mean.
- **Manners of the body**: it does not swing at a crop or at grass past somebody (this pack turns that into a blow
  at them), does not stand about in a doorway (it steps aside of itself), and treads no field out.
- What the agents themselves put down (a camp's chest and furnace by their own mine) makes no site; tilled earth
  does, whoever tilled it.

Without `agentd.py`: a Claude Code session with the MCP server added (below) can be asked to "watch the inbox
and do what players ask" (the `inbox` tool waits for the next line), with `brain/PLAYBOOK.md` given it to read.

## Hooking up Claude Code

The control port speaks the Model Context Protocol at `/mcp` (plain HTTP, JSON answers): each order below is a tool
of the same name, with what it does and takes written for a planner.

    claude mcp add --transport http gtnh-agents http://127.0.0.1:25620/mcp

and then, in Claude Code: "spawn an agent called Ada and walk it to the chest at 120 64 -30". With `token` set in
`config/gtnhagents.cfg`, every request must carry it (`--header "Authorization: Bearer <token>"`); set one whenever
anything but the planner can reach the port. Requests naming a foreign `Origin` (a web page) are refused.

An order that takes time answers when it is over, or after `wait` seconds (45 over MCP unless given; over plain HTTP
only when given) with `running`; `/wait` takes up the waiting and `/stop` ends the order.

## Orders

GET with a query or POST with JSON; every answer has `ok`, and `error` when not. All but the first two take `name`.

| | |
|---|---|
| `/agents` | who is on |
| `/spawn {name, dimension?, at?}` | join (where it left off, if it has been before) |
| `/despawn` | leave |
| `/load {anew?, think?, look?, eyes?, view?}` | what a tick is spent on, in ms, the agents' own turn counted in (`/forge tps` leaves it out); `anew` counts from now on, the rest try a setting till the next start |
| `/state` | place, health, food, inventory, the open window, what it heard |
| `/block {at}`, `/entities {range}` | the world round it |
| `/hold {forward, strafe, jump, sneak, sprint, ticks}` | keys held for a time |
| `/walk {to:[x,z], range, sprint, ticks}` | a straight line, stopped at rest on the mark, or before lava, quicksand and the like that was seen |
| `/goto {to:[x,y,z] or [x,z], range, maxFall, sprint, ticks}` | a way found and walked: round walls, up by jumps and ladders, down by drops that do not hurt (`maxFall`, 3 unless said), through water, through wooden doors and gates, never through lava, fire or cactus, nor into a portal |
| `/goto {block:[x,y,z]}` | to where the block can be touched |
| `/through {at?, radius?}` | through a Nether portal: walked into, stood in till the world changes, stepped out of on the far side (no other order walks into one) |
| `/look {at}` or `{yaw, pitch}` | |
| `/dig {at, ticks}` | break a block at the speed of what is in hand |
| `/use {at, side?, toward?, sneak?}` | right click a block (place, open, sleep), crouching with `sneak`; `told` is what the game said to it in chat |
| `/use {release?}` | use what is in hand (eat, draw a bow) |
| `/select {slot}` | the hotbar slot in hand |
| `/click {slot, button, mode}`, `/close` | the open window, as a mouse does (slot -999: outside) |
| `/attack {entity}`, `/interact {entity}` | |
| `/drop {stack?}`, `/wake`, `/respawn`, `/stop` | |
| `/wait {wait}` | the answer of what the agent is at, when it is over (or of what it did last) |
| `/chat {text}` | say it (a leading `/` runs a command as the agent) |

The skills: each a whole errand, the way to it found by the mod (the tool descriptions at `/mcp` say all each takes).

| | |
|---|---|
| `/find {what, radius, exposed?, y?}` | where the blocks of a kind are, the nearest first, of those the agents have seen |
| `/explore {what, far, heading?}` | the same farther off than has been seen: walked outward in a widening square till some are found |
| `/items {like}` | things by what they are called: the kind ("mod:name@meta") every other order takes |
| `/quests {player?, like?, id?}` | the pack's quest book: what is open, what each quest wants, a quest's text |
| `/tick {id}`, `/handin {id}` | a quest's box ticked; what a quest takes handed in out of what is carried |
| `/claim {id?, choice?}` | a done quest's reward claimed, by the one agent the config names (`agents.claims`); with no id, the rewards that wait |
| `/party {accept?}` | the agent's party in the quest book and its invitations; with a party's id, that invitation accepted |
| `/base {near?, player?, radius?}` | what somebody has built about a place: chests, furnaces, tables, machines, beds, doors, fields; `{claim: [box], as}` keeps a place by word |
| `/follow {player, range?}` | keep by a player wherever they walk, till stopped |
| `/pin {label, at?, note?, color?}`, `/unpin {id}`, `/pins` | a place marked on the players' map (JourneyMap) for somebody to come and look at |
| `/job {goal, done?, items?, area?, at?, who?, status?, note?, routine?, args?, team?, data?}` or `{id, expect?, …}`, `/jobs {status?}` | the swarm's job board, which players see in the game; `routine` and `args` say which script does it, `expect` changes a job only while its status is that |
| `/players`, `/inbox {after, wait}` | who is in the world; what players have asked of the agents in chat |
| `/give {to, what, count}` | carried things handed to a player: gone to, thrown at their feet |
| `/ground {at?, radius?}` | the lie of the land: a map of heights, with water and things made marked |
| `/gather {what, count, want?, near?, spare?}` | the nearest blocks of a kind gone to (through what is in the way), broken with the weakest tool carried that does it (the good pick is spared, unless the other is nearly worn out or far slower), the drops picked up, till there is enough |
| `/break {at}`, `/collect {range, what?}` | one block broken and its drop picked up; items lying about picked up (not what fell out of another agent's block in the last ten seconds) |
| `/place {what, at, from?, side?, stay?}` | a carried block put into a cell; where no face is in sight from the ground a scaffold is built of the dirt or cobblestone carried, and taken down again; with `stay` it is put from where the agent stands (in `from`, if that is given), without a step, a dig or a scaffold, or refused; in still water also afloat |
| `/cast {at, from?}` | one block of obsidian made where it is wanted: a bucket of lava poured into the cell, a bucket of water at the feet, the water taken up again |
| `/portal {at, axis?, light?}` | a Nether portal built on level ground of ten such casts (10 buckets of lava, 1 of water, 8 dirt) and lit with flint and steel |
| `/equip {what}`, `/eat {what?}` | a carried thing brought to hand; eating till fed |
| `/recipes {what}` or `{of}` | what makes a thing (crafting, furnace, GregTech's machines), or what a thing is good for |
| `/craft {what, count, using?}` | made from what is carried: the way worked out through the things between, laid out by hand in the grid or at a crafting table |
| `/tend {at, take?, put?, then?}` | one visit to a chest, furnace, machine or table of parts: things taken out and put in by slot or by kind |
| `/smelt {what, count?, fuel?, stay?}` | what is carried shared between the furnaces near, each with the fuel for its share |
| `/use {at or on, with, side?, toward?, times?, area?, sneak?}` | a carried thing used on a block (with `toward`, where GregTech's wrenches and cutters take it for that side), on the nearest blocks of a kind (buckets filled at water sources), or on every block of a kind in a box (a field tilled, sown) |
| `/fetch`, `/stow`, `/store` | the chests about a place as a store: what the agents saw in them is remembered by all |
| `/mend {what?, with?}` | worn Tinkers tools mended at a Tool Station near |
| `/queue {orders:[…]}` | orders one after another as one task (`"anyway": true` to go on past one that fails) |
| `/time {rate, ticks, idle?}`, `{auto}`, `{hold}` | the game's time run faster through a wait, or held while a planner thinks (off unless the config has `time.enabled`); with nothing, how it runs and the tick it is |
| `/next {after, wait}` | wait for any agent's task to end: for a planner with several agents at long tasks |

A kind is written `minecraft:log` (any sort), `minecraft:log@1`, `ore:logWood`, `~copper ore` (what is called so),
`any:food`, `any:fuel`, or several with `|` between.

## Scripts

Routines in Python run whole errands on many bodies at once, with no planner between the steps, and are read again
when changed, without a restart: [scripts/README.md](scripts/README.md). They use the same orders over one connection
held open (the control port + 1000, this machine only), on which events come too: `ended`, `hurt`, `died`, `joined`,
`left`, `ask`, `job`, and `seen` for blocks an agent was told to `watch` for, once they have been seen.

## What an agent being a player means

- It counts for sleeping, mob spawning, chunk loading and the player list, and mobs hunt it.
- It dies like a player and stays dead until told to `/respawn`.
- A kick or a ban removes it. An account logging in under its name makes it leave, and it cannot join while that
  account is on.
- It is not held to the whitelist or the player limit: whoever may reach the control port may add players. With the
  whitelist on, an agent is put on it as it joins (ServerUtilities ends the server over a player who is not on it).
  Keep the port on the loopback.

## What the agents know

No x-ray. `sight/Sight` casts lines from each agent's eyes (96 blocks far, a share of each tick) and writes down every
cell a line passes and the block it ends on. `find`, `gather`, `explore`, `block`, `region`, `ground`, `base` and the
reckoning of ways, on foot or dug, read that map and not the world. What was never seen is unknown: no way on foot leads
through it, and a tunnel takes it for rock and finds out what it is by digging. What was seen is remembered as it was
then, by all the agents together, and kept with the world (`gtnhagents-seen.dat`). A machine's numbers are told only to
one who has it in sight. What lives is heard within 16 blocks through walls; farther off, and dropped things, must be in
sight. The dark is not reckoned with, and an agent is held to look all round itself. The config's `sight` section sets
the ranges. That package is the referee: it is not loosened to make something work.

## Finding the way

`Terrain` reads each block as the boxes the game's own collision code gives for it (so a slab, a fence, a chest and a
mod's machine need no names), `Pathfinder` searches places a body can stand, float or cling (A*, a few milliseconds
of each tick, 40000 places at most; a search cut short by that or by what nobody has seen yet gives the part of the way
found, and the rest is searched from its end), and `Navigate` walks it with a player's keys, opening doors by hand
and searching again when the world is not as planned. Over open ground nobody has seen it
guesses that a way goes on, walks only as far as is seen, looks, and searches again: it learns of the ground by
looking, never beforehand, and gives the guessing up when it leads nowhere or far round (`tests/walk.py`). An answer says how long it took (`ticks`), how much of that
was search (`thought`), and, when there is no way, the nearest place a body gets to.

Where no way goes on foot, `Burrow` searches over whole cells whose steps may break what is in the way (a tunnel, a
stair down to an ore, out of a hole into the open) or build a pillar under the feet of the dirt or cobblestone
carried. It never breaks what holds something (a chest, a machine), nor what wants a better tool than is carried
(an ore, a casing: broken so, it would be lost), nor glass, nor a block with lava against it, nor anything of
what somebody has built (see "In a player's base").

## The Nether

Obsidian cannot be mined early in this pack, so a portal is cast where it stands (`Portal.java`), and the agents go
through it as players do.

- **`/portal`** builds the frame (four wide, five high, no corners) on level ground: the bottom two blocks cast on
  the ground from before them, each side from a pillar of earth raised beside it (up a block, a cast, three
  times), the top two over two blocks of earth put between the sides' tops, from on top of the frame; the earth
  comes down again but for two blocks under the sides. About half a minute. Carried: 10 buckets of lava (iron or
  clay; a clay one is used up by the pouring), one bucket of water, 8 dirt or cobblestone, flint and steel. What
  is obsidian already is kept, so an order cut short can be given again; given for a frame that stands, it only
  lights it. Flint and steel lights about one time in three in this pack: it is struck till the portal stands.
- **`/cast`** is the one block: lava poured into the cell from the cell beside it at its height, water poured at
  the agent's own feet (the lava is obsidian that moment), the water taken up again before it has run anywhere.
  Lava begins to run a second and a half after it is poured; the water is down within a quarter of one. Where the
  cell to stand in is up in the air, a pillar is raised to it of the dirt or cobblestone carried (and left).
- **`/through`** is the only order that walks into a portal: every way found keeps out of them (a body that stands
  four seconds in one is in the other world, and one this pack shields after a death or a crossing is taken at
  the first touch), and `goto` into one is refused. It answers with the portal it came out of.
- The far side sets a body down against the portal's post as often as in it. A client pushes its player out of a
  block; the mod does the same for an agent (one smothered there before it did).
- Under a roof there is no sky to dig out to: the caverns are the open, the ground is the floor at the agent's own
  height (`/ground` maps that, lava marked `!`), and a way is broken on towards a far place only where none goes
  on foot. A long reckoning of such a way no longer stops the server: all the agents together reckon for half a
  tick at the most, and a way that got nowhere is tried once more and then given up.
- `gather` and `break` leave a block with lava against it standing, as a way broken has always left it; and a
  block is never broken from under the one who stands on it with nothing near below to land on (an ore in a
  cavern's roof, a cloud over the lava lake): it is gone to from beside, or left.
- What this pack does to whoever carries lava: on any difficulty but Peaceful a bucket of lava burns its carrier
  (GT New Horizons' hazardous items: a point and a half as often as four times a second, by how many players are
  on); breaking GregTech ores in the Nether angers the pigmen within 16 blocks. `state` tells what last hurt an
  agent (`hurt`), and the log tells what it died of.

## The lab

A dimension of its own (number 125 unless the config's `lab` section says otherwise) where builds are tried before
anybody pays for one: plots of 32 by 32 blocks and 64 high over nothing, each with a lamp and a sign. The orders place
blocks, fill machines and feed steam or power for nothing and at once, need no agent, and reach nothing outside the
plots. What leaves the lab is a blueprint and its list of materials, never items; agents are not let in.

    curl -s 127.0.0.1:25620/lab_reset -d '{"plot": "smelter"}'
    curl -s 127.0.0.1:25620/lab_do -d '{"plot": "smelter", "do": [
      {"place": "gregtech:gt.blockmachines@118", "at": [5, 0, 5], "facing": "north"},
      {"put": "gregtech:gt.metaitem.01@11035", "count": 48, "at": [5, 0, 5]},
      {"put": "gregtech:gt.metaitem.01@11057", "count": 16, "at": [5, 0, 5]}]}'
    curl -s 127.0.0.1:25620/lab_save -d '{"plot": "smelter"}'
    curl -s 127.0.0.1:25620/lab_test -d '{"plot": "smelter", "from": "smelter", "ticks": 900,
      "steps": [{"fluid": "steam", "count": 100, "at": [5, 0, 5], "every": 1}],
      "expect": [{"item": "ore:ingotBronze", "min": 8}]}'

| Order | |
|---|---|
| `/lab` | the plots with their lights, the builds saved |
| `/lab_reset {plot, to?}` | an empty plot, made if there is none; with `to`, a saved build on it |
| `/lab_do {plot, do}` | a list of actions: `place`, `connect`, `face`, `output`, `use`, `put`, `fluid`, `eu`, `take`, `layout` |
| `/lab_see {plot, at?, all?}` | the blueprint and what it takes; with `at`, one block and everything it keeps; with `all`, every machine and chest at once. Nothing on a plot is hidden, and nothing off it is told |
| `/lab_save {plot, as?}` | the build kept as it stands, what is in it too |
| `/lab_test {plot, ticks, steps, expect, from?, loss?}` | a test: yellow while it runs, then green or red |
| `/lab_stop {plot}`, `/lab_remove {plot}` | the test ended; the plot given up |

A test's steps are the same actions at their ticks, over and over with `every`, so a fault is a step too: steam that
stops (`until`), a pipe taken away (`{"place": "air"}`), `{"rain": true}` (on every plot: it is one sky). A build
that blows up or loses a block fails whatever it made; a blast does not leave its plot. A plot's chunks are held loaded
while it is used and for a minute after. The lab ticks as fast as the server does and no faster.

Give the orders `"by": "Ada"` and whoever visits sees a figure by that name go from block to block with what it places in
its hand, and stand by while its test runs (without `by` it is a "Lab hand"). It is a picture the clients are sent, not a
player: it has no inventory and gets no quests. The work itself is done at once, so the figure goes over it just after.

Whatever reaches out of its plot is refused, because what is put in it for nothing would come out in the real world:
ender chests and tanks, wireless hatches, covers and redstone, AE2's quantum rings, wireless and spatial blocks,
transceivers, teleporters, portals, mirrors, quest and vending machines, command blocks. They are not placed, used or put
into anything, a saved build comes back without them (`refused` in the answer says which), and one that gets onto a plot
some other way is taken off within a tick. They are told by name (`LabLinks`), so a mod nobody has looked at may have one that is missing: add it to
`lab.refused` in the config, an id, a label or a class name with `*` for anything. That list only adds. Machines that
use GregTech's wireless energy net by themselves (the Lapotronic Supercapacitor, the Eye of Harmony) are let in: they
belong to the lab's own hand, so the net they use is one that no player has.

An operator in the game goes to see with `/lab go <plot or agent>` and returns with `/lab back`. The client needs no mod: it is
told the lab is a surface world.

A multiblock is built block by block and forms by itself a moment after its last one: `{"field": "mMachine", "at":
[..]}` tells whether it has. `{"layout": 1, "at": [..]}` on a controller sets all its blocks by the mod's own plan,
and `/lab_see` then tells them one by one; it is refused if any would fall outside the plot. Hatches and buses are not
part of it: put them in place of casings after. The larger ones look at themselves only some 100 ticks after they are
loaded, so give a test from a saved build that long. What a maintenance hatch wants done is done with duct tape: `use`
it on the hatch's front.

Not written in a blueprint: covers, and what is set inside other mods' blocks (`notes` says where that is so). A saved
build has all of it.

## Building and testing

    ./gradlew build          # JDK 21; the jar is build/libs/gtnhagents-<version>.jar

The tests drive a live server and are tied to the author's two test servers (see "Working on the code" in
[AGENTS.md](AGENTS.md) for what they expect):

    ./deploy.sh              # build, install on ~/fun/gtnh-testserver29 (a flat world), restart it
    ./deploy.sh terrain      # the same on ~/fun/gtnh-minetest (a generated world; control port 25621)
    tests/spike.py           # the body: walk, dig, place, chest, craft, a GT machine, fall, eat, fight, sleep, die
    tests/path.py            # the way: walls, a one-wide lane, steps, slabs, drops, water, a ladder, doors, lava
    tests/terrain.py         # the way over real ground: round the compass and home (needs ./deploy.sh terrain)
    tests/skills.py          # the skills: gather, break through, build up, place, craft, tend, smelt, store, scaffold,
                             # a player's building left whole (built, yard, camp, bystander, follow), and the
                             # Nether (cast, portal, nether: through a portal and back)
    tests/home.sh            # what counts as the agents' own home, by geometry alone (no server)
    tests/home.py            # that home, full chests, fuel and tables on a small server of its own
    tests/drops.py           # what falls out of a block an agent broke is left to it by the others for ten seconds (the same small server)
    tests/base.py build      # a player's base on the terrain server (a hut, chests, a field), and `diff`: what an errand changed in it
    tests/scheduler_test.py  # the scheduler, on a pretend server (needs no server)
    tests/pretend_start.py 6 16    # the first minutes with so many agents in many made-up worlds: how long till stone tools and a furnace
    tests/pretend_route.py 16      # the whole route to LV with 16 agents, five teams posting at once; gathering and building times are guesses
    tests/modules.py         # the building modules by their rules, with no server; with a port, each one's tests in the lab
    tests/orders.py          # the jobs of each module in orders of chance: no blocks ever close a builder in (needs no server)
    tests/route.py           # the routes to LV and MV in brain/route: the data holds together (needs no server)
    tests/sneak.py DIR PORT  # a block clicked crouching (`use` with `sneak`), under the same rules of reach and sight
    tests/walk.py            # out of mud and shallow water, and trips over unseen land (Forge and the mod are enough)
    tests/mcp.py             # the MCP server: the handshake, the tools, refusals in words, a long order waited on, the inbox
    node tests/player.js     # a client that joins, asks in chat and prints what it hears and is given: for trying the brain
    node tests/seen.js       # what a real client sees of it; a kick; an account of its name

The tests need the factory harness mod on the test server (it builds their props; `factory/harness` in
[gtnh-blueprint](https://github.com/philipxjm/gtnh-blueprint)) and, for `player.js` and `seen.js`, a Mineflayer
client that is not published.

## The Bricked Blast Furnace run

The mod's proof: the Stone Age speedrun of the author's earlier Mineflayer bots (from nothing to a Bricked Blast
Furnace) done again with this mod, Claude Code planning over the control port and eight agents (Ada to Hal) doing.
On `~/fun/gtnh-minetest` (a generated world), 2026-11-12:

- Survival, Peaceful, `keepInventory` on, hunger real and fed from the wild gardens. Nothing given, nothing built
  for them, no protection: the harness only read machine states. One death (an agent suffocated in a wall).
- Flint picks at a Tinkers Tool Station, iron and coal and copper and tin from veins found by `find`, a hammer and
  the other GregTech tools, bronze by mortar and by hand, a Small Coal Boiler watered by bucket from a lake, a Steam
  Alloy Smelter (red alloy for the pistons), a Steam Compressor, 216 fireclay dust pressed and fired to firebricks,
  36 buckets of concrete, 36 firebrick casings, the furnace built 3 x 3 x 4 with the controller in its front.
- The controller went in 3 h 39 min after the start by the clock (restarts of the server for fixes to the mod, and
  the planner's own thinking, included), took iron and coal by an agent's hand, and made steel.
- The old run took 115.6 min with 23 Mineflayer bots, a script written for that one
  goal, and the harness keeping the bots alive. This one had no script: the planner's orders were of the kind
  "gather 40 of this ore near there", "craft 6 of these", "smelt that", "place a casing here".

What the run taught went into the mod as it went: sources only for a bucket, a solver that does not make a thing of
itself and reuses a bucket given back, scaffolds for what cannot be reached from the ground, casings never broken to
get by, furnaces shared between agents without one taking another's work.

## The LV run

From bare hands to the electric age, 2026-11-13: ten agents (Ada to Jon) on `~/fun/gtnh-minetest`, Claude Code
planning over the control port. The goal was the quest book's: a Basic Steam Turbine crafted ("Steam-a-licious!",
which opens "Welcome to Tier 1, LV"), then stood against a boiler with EU in it.

- The turbine was crafted 3 h 59 min 45 s after the first agent spawned, and stood full of EU (3072) at 4 h 01 min.
  The clock includes four restarts of the server for fixes to the mod (about 14 min) and the planner's thinking.
- Survival, Peaceful, `keepInventory` on, hunger real. Nothing given. Three deaths (one drowned at underwater
  clay, one fell and one burned in the Nether), nothing lost by them.
- The world was the old Mineflayer speedrun's start world, and the planner used what that project knew of it
  (where the village's Tinkers tables and smeltery stand, where veins lie), and the harness surveyed lava, rubber
  trees and ores before the start. During the run the harness only read machine states. So this is a set-seed
  run with a map, not a blind one.
- By the clock: flint picks 14 min, an iron hammer 22, a boiler under steam 39, the alloy smelter 43, the
  compressor 59, a Tinkers' smeltery 100, the Bricked Blast Furnace 106, the first steel 113, a Nether portal lit
  144 (obsidian cast in place, flint and steel of the first five ingots), sulfur home 155, a second blast furnace
  on the first one's wall 162, the Mold (Ball) 170, the Electronic Circuit 186, and then 54 minutes of nothing but
  waiting for steel: the turbine wants 33 ingots at six minutes each.
- What cost time that need not have: the second blast furnace should have been lit with the first (about 25 min),
  all three boilers ran dry unseen (10 min), a deploy script started the server over the old one (5 min).

What the run taught went into the mod as it went: a reflex that swims or digs to air; a drop out of a doorway;
berry bushes and magma kept off; a solver that says what is really missing and takes two sorts of plank; plants
swept out of a cell built in; double chests counted once; furnaces' long tails spread; sight past another agent's
body; the Tinkers' smeltery in `recipes`; and, rehearsed by a second session on the flat server meanwhile, the
Nether (`cast`, `portal`, `through`). The planner's notes on the age are in `brain/PLAYBOOK.md`.

## License

MIT (see [LICENSE](LICENSE)). The build is the GT New Horizons mod template's.
