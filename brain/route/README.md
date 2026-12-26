# The route to LV

From a flint pickaxe to the first LV machines in GT New Horizons 2.9.0, for a swarm on Peaceful. `lv.json` is the
same route as data, `route.py` counts it, and `tests/route.py` checks that this page and the data agree. [MV.md](MV.md)
goes on from here to the first MV machines.

**The route has not been played.** Its main recipes and pick levels were checked in the running game and are listed at
the end. The rest were read from the 2.9.0 sources, and those that are still open say `"checked": false` in `lv.json`.
Minutes are estimates.

It starts with a flint pickaxe in hand for each agent. How they come by one is `start.json`, posted before `lv.json`
and not counted in the times below:

1. One agent puts up two more chests, before anything is stowed: the first session's chest was full. Meanwhile eight
   look eight ways for wild cotton or flax, the string for the Part Builder's barricades. All turn back when there are 6
   cotton (or 18 flax), counted with what the store holds.
2. One agent makes the Tinkers tables that do not stand yet, two patterns and four flint pickaxes (`flint_tools`),
   then twelve more. Each agent then takes one.
3. Four agents dig till their pickaxe has harvest level 1, which copper ore, brown limonite and cassiterite sand want (the other iron ores want 2, tin ore 3). A new flint one
   has level 0 and holds for 113 blocks, and one flint gives 96 back: 4 are laid by for each. Any block counts, so when no
   more stone is in sight they put one cobblestone down and break it, again and again. The playbook's 300
   blocks are **not measured**.

In a pretend world (`tests/pretend_first.py`), with guessed times and 16 agents, the first four pickaxes are there after
about 7 minutes from the first session's chest and tables, and after about 30 from nothing. It has not been played.

### Putting it up in the play world

From the clone, once the server and the script runner are up. Look first where the things stand: MCP `find {name: "Ada",
what: "TConstruct:ToolStationBlock"}` lists Tinkers' tables by their damage value (`meta`): 0 is the Tool Station, 1 to 4 a Part
Builder, 10 to 13 a Stencil Table. Then in this order, leaving out what does not stand:

    python -m scheduler --port 25660 base 184 64 377
    python -m scheduler --port 25660 machine "tool station" --at ___ ___ ___
    python -m scheduler --port 25660 machine "stencil table" --at ___ ___ ___
    python -m scheduler --port 25660 machine "part builder" --at ___ ___ ___     # only if one stands
    python -m scheduler --port 25660 route brain/route/start.json --post
    python -m scheduler --port 25660 route brain/route/lv.json --post
    python -m scheduler --port 25660 run                                         # in a window of its own; it stays open

- `base` is the chest: here that of the first session. Furnaces near it are found without being told.
- Name the tables **before** `start.json` is posted. A milestone on the board keeps what it asked for.
- Posting twice does no harm. `start.json` goes first only so that its jobs stand first on the board.
- Good when eight agents set out, each its own way. That "flint_tools makes them, for all at once" stands as missing beside
  the jobs that take a pickaxe is right until they are made.
- "The first two furnaces" is held for building: they put them down, then `release ID`. Furnaces within 16 blocks of the base
  are found; one farther off is named with `--machine furnace X Y Z`, and counts besides those that are found.

## The goal

1. A Basic Steam Turbine, the first LV machine: 32 steel.
2. A Basic Wiremill, then a Basic Bending Machine, which the quest book advises first: 76 steel more.

## What decides the time

The longest chain is about 3 h 05 min to the turbine and 4 h 40 min to the bender. The first 100 minutes rest on
guesses at how long finding things takes; the steel waits after that are counted from the recipes.

smeltery > bronze pick > alloy smelter > compressors > firebricks > blast furnaces > steel > turbine

Beside it, only minutes shorter: bronze pick > 4 diamonds > macerators > stone dust > blast furnaces.

1. **The alloy smelter comes before every other steam machine.** Compressor, macerator, extractor and forge hammer all
   hold a piston, and this pack's piston wants a red alloy plate, which only an alloy smelter gives. It has no piston
   itself. The forge hammer comes last: its anvil wants five blocks of iron, and those want a compressor. The twelve
   pistons take 24 red alloy (some 20 raw redstone ore), so mine redstone as soon as the first bronze pick is there.
2. **Diamonds are the hidden gate.** A firebrick casing wants concrete, concrete wants stone dust, and no practical way
   to stone dust was found without a macerator. A steam macerator takes two diamonds. A flint or new iron pick (level
   2) does not break diamond ore; a new bronze one (level 3) breaks the small ore. So build the one-block smeltery
   early and cast bronze heads in clay casts, which need no zinc.
3. **Make stone dust from cobblestone, not gravel.** One takes 10 seconds in a steam macerator, against 40 from
   gravel. The first furnace wants 36: 6 minutes in one macerator. So the first two diamonds are enough to start, and
   stone dust goes before any ore.
4. **Coke makes steel in 4 minutes, coal in 6**, and takes 2 a steel in place of 4. Light the first coke oven within
   the first half hour. Three ovens keep four blast furnaces.
   Where no coal is found (the lab saw none within 256 blocks in five directions) the scheduler makes charcoal in the
   same ovens, 4 a steel. In the simulation the turbine then comes after 309 minutes, not 298, with 16 agents (one run each).
5. **Light each blast furnace the moment it stands.** The first five steel are for flint and steel, which here takes a
   small steel gear and a small steel spring: 20 minutes in one furnace, 10 in two. Meanwhile two agents
   build the portal's frame, which needs no flint and steel. Then sulfur is fetched while the furnaces go on. No sulfur means no rubber, no cable and no circuit.

## Order of work

| When | What | Agents | Can go on beside it |
|---|---|---|---|
| Start | Mortars, flint knives, brick forms, 16 furnaces | 4 | everyone else digs clay and sand, fells trees |
| Then, all at once | Dust and brick stock | up to 12 | needs no metal and no steam |
| | Look for zinc gravel on the surface, one block | scouts | |
| | The one-block smeltery with a basin, then its casting table (the table wants seared stone cast in the basin), then one bronze pickaxe head. None of it wants iron: clay buckets do for the water and the lava. The first copper goes into that head | 3 | |
| | The first six iron: a hammer. Then the cauldron, for redstone and calcite, then one each of the other hand tools; then gypsum and calcite | 4 | |
| | First coke oven, then two more on shared walls | 3 | |
| | Sixteen more furnaces, two banks: bricks, copper and tin all wait for furnaces in the first hour and a half | 2 | |
| The first bronze pick ready | 2 diamonds and redstone at once; four more heads | 3 | rubber trees |
| First tools and that pick | `boiler_steam` with one boiler and the alloy smelter alone; red alloy for the pistons | 5 | |
| Diamonds, red alloy and cauldron in | One macerator on the steam of that boiler; stone dust at once | 2 | two more diamonds |
| The same | One compressor (`first_compressor`) on that boiler; the first 216 firebricks | 2 | the macerator, turn about |
| When there is copper | `ore_line`: the second macerator, 2 steam furnaces | 4 | |
| 36 casings | Blast furnace 1, lit; then 2 on a shared wall (`twin_blast_furnace`) | 4 | the stock is laid by for the first alone; the second's 24 casings follow |
| Iron at hand; while it is short, only once blast furnace 1 is lit | `brickworks`: 3 boilers, the other 2 compressors, 3 furnaces; then the forge hammer of `boiler_steam` | 5 | the other two boilers of `boiler_steam` |
| Blast furnace 1 lit | The frame of the Nether portal, not lit yet: `portal` with `light` false | 2 | |
| Five steel | Flint and steel, light the portal, sulfur | 3 | the furnaces make 4 steel for the block mould, then 4 for the ball mould |
| Block mould cast | Glass in the alloy smelter, the extractor of `boiler_steam` | 2 | raw rubber, which needs no sulfur |
| Sulfur back | Cables, circuit, hull, turbine | 4 | blast furnaces 5 and 6, dug for since the first gypsum; stock for 3 and 4 |
| Last | Wiremill, bender | 4 | |

Names in `code` are the building modules.

## How much

Raw materials, with nothing taken off for quest rewards or for doubling ore in a macerator.

| Material | To the turbine | With wiremill and bender |
|---|---|---|
| Clay | 2,232 | 5,648 |
| Raw Chalcopyrite Ore | 429 | 896 |
| Raw Brown Limonite Ore | 516 | 1,018 |
| Sand | 576 | 706 |
| Cobblestone | 342 | 682 |
| Gravel | 225 | 359 |
| Raw Cassiterite Sand Ore | 74 | 125 |
| Raw Gypsum Ore | 120 | 360 |
| Raw Calcite Ore | 120 | 360 |
| Raw Coal Ore | 66 | 228 |
| Logs | 151 | 273 |
| Sticky Resin | 30 | 140 |
| Raw Sulfur Ore | 20 | 104 |
| Raw Redstone Ore | 24 | 61 |
| Diamond | 2 | 4 |
| Zinc Gravel Ore | 1 | 1 |
| Steel Ingot | 32 | 108 |

Also two blank patterns for the brick forms (five from nothing, with the three for the flint pickaxe) and about 113 buckets of water (173 for all), not counting the 16 that fill
each boiler. Water in the open is finite, so work by a large lake.

The second column includes a second and a third pair of blast furnaces. Of the first column, 94 raw copper and 16 tin go into what leads to the first
macerator: 3 and 1 for the first pickaxe head, 45 and 8 for a boiler and the alloy smelter, 46 and 7 for the macerator. With all three boilers
at once it would be 139.

## A route changed in the middle of a session

`route FILE --post` leaves alone what is on the board or reached, so a goal keeps the needs that it was posted with. To change over:

1. Stop the scheduler's `run` first, so that nothing new is handed out, and then let the jobs under way end: the runner goes on without it.
   A goal that somebody is just building is left till that is over.
2. Post what is being held for a goal as a hold of its own (`want KIND N --keep`), if it must not be used till the change is made.
3. `drop` every goal that came from the file and is not over. Never `release` one that was not built: that says it is done, frees its things, and lets
   what comes after it begin. Leave alone the goals that are done, and the jobs.
4. Say of every machine built by hand that it stands: `machine NAME --at X Y Z`. A goal with `unless` is then not put up.
5. `route FILE --post`. Things in the chests count for the new goals at once, those of a hold too if the goal only lays them by.
   `after` keeps nobody from making the things of a later goal ahead, where hands are free: with all of lv.json posted, 40 mortars were
   ground away for blast furnaces 3 and 4 before the first stood (simulated). So leave `blast_furnace_2`, `second_pair_stock` and
   `blast_furnaces_3_4` out with `--only` and the others' names, and post the file again without `--only` once `blast_furnace_1` is
   released. In two simulated runs that brought the first furnace 18 and 49 minutes sooner; posted any earlier, it was gone again.
6. `release` what is there in another form than the goal asks for, such as the first pickaxe head when it is on a pickaxe already.
7. Drop the holds of step 2, and start `run`.

## While iron is short

Up to the first blast furnace the route now takes 151 iron, everything counted. With the `brickworks` first it was 295. That goal no longer has to come first, but it is posted beside the rest, so hold it back as below. A boiler takes 14 (seven
plates in its little blast furnace), a compressor or macerator 18, a hopper 22, the blast furnace's controller 56.

- **One boiler does,** with the machines in turn. The first furnace wants some 360,000 L of steam: 280,000 for the firebricks, 56,000 for
  the stone dust, 26,000 for red alloy. That is 50 minutes of one small coal boiler,
  and 13 more if the controller's iron is macerated (below). A second one saves 20 of them at the most and costs 14 iron, so it pays only when
  iron comes in at some 40 an hour or more. Do not load the alloy smelter while compressor or macerator drink (see Steam).
- **Post only what leads to the first blast furnace** until that stands, as what is posted takes iron too:
  `--only stone_kit earthworks first_hammer first_tools cauldron more_furnaces coke_oven coke_ovens_more smeltery casting_table first_bronze_pick
  better_pick zinc diamonds alloy_smelter first_compressor first_macerator stone_dust gypsum_calcite firebricks blast_furnace_1`.
  With iron plentiful, only the three of step 5 above need to wait.
- **Hammers of bronze:** `pin gregtech:gt.metatool.01@12 gt.metaitem.01@11300`. Six bronze ingots make one that is good for 48 things (one of iron: 64).
  The 72 crushed gypsum and 72 crushed calcite are hammered to impure dust by hand, three such hammers, as the forge hammer comes only after the
  first blast furnace: so no pin to a machine on the impure dusts (`@3934`, `@3823`) till it stands. A macerator would do it without wear, but
  takes 40 s and 3,200 L of steam for each, an hour and a half and an hour's steam of one boiler. Crushing the raw ore (`@5934`, `@5823`) is worth
  its while: `pin gregtech:gt.metaitem.01@5934 macerator`, and the same for `@5823`, give two for one.
- **Once the macerator stands, iron ore goes through it:** `pin minecraft:iron_ingot@0 gt.metaitem.01@`. Raw brown limonite, magnetite and banded iron then
  give two ingots each, not one, at 40 seconds a piece, so the controller takes 28 ore in place of 56. Raw iron ore is left out by that pin: smelt it by hand. `unpin` when
  there is iron enough. For copper from chalcopyrite: `pin gregtech:gt.metaitem.01@11035 gt.metaitem.01@5855`.
- **Concrete is mixed in clay buckets.** With iron ones the scheduler had up to 16 made at once, 96 iron.

Simulated with 16 agents, two runs each, from about the live stock of 2026-12-25, 16:30, with 15 iron ore an hour, and 15 or 45 once a bronze pickaxe is there.
Minutes from then to the first blast furnace; only what leads to it is posted:

| | 15 an hour | 45 an hour |
|---|---|---|
| Four boilers, three compressors (`brickworks` first) | 1086, 1130 | 434, 449 |
| Two boilers, one compressor, ore macerated | 430, 439 | 228, 233 |
| One boiler, one compressor | 486, 486 | 236, 243 |
| **The same, ore macerated** | 382, 382 | 206, 213 |

With iron as free as the rest of the route takes it to be, the new order costs some 25 minutes by `route.py`, up to the bender and to MV alike.

## How many blast furnaces

| Steel wait | 1 furnace | 2 | 4 | 6 |
|---|---|---|---|---|
| Turbine (32) | 128 min | 64 | 32 | 21 |
| Wiremill and bender (69) | 276 min | 138 | 69 | 46 |

Build two for the turbine. The second is cheap, as it shares a wall: 20 casings and its controller. The second pair
costs about 1,700 clay, 120 gypsum, 120 calcite and 60 stone dust, and saves about an hour of the wait for wiremill
and bender. Skip it if gypsum or calcite is hard to find.

The third pair is for the way on to MV, with 16 agents or more. Its clay, sand, gypsum and calcite are dug by whoever is
free from the first gypsum on. In the scheduler's own simulation it brought the electric blast furnace 3 to 47 minutes sooner in each of
twelve pairs of runs. `route.py`, which hands the work out in another order, finds 16 minutes lost with 16 agents and 2 to 3 won
with more. With 8 or 12 it loses 17 there, and was not tried in the other.

`third_pair_stock` is not held back till the first furnace stands, as the second furnace and the second pair are (step 5 above): it is
posted with the rest. In the simulation with 16 agents, two runs each, holding it back too gave the first furnace after 178 and 183 minutes against 179
and 201, and the second after 275 both times against 229 and 243.

Press steel plates in the forge hammer: 3 ingots make 2 plates, by hand 4 do.

## Crushing ore

A hammer crushes one raw ore or one crushed ore a craft and lasts 64 crafts, so the 72 gypsum and 72 calcite dust of
the first furnace wear out four and a half. The steam forge hammer does the same crafts in a second each, for 640 L of
steam and no wear, so all ore is crushed there as soon as it stands.

The macerator gives two crushed from one raw ore, but takes 40 seconds. Between the first macerator and the forge hammer the
scheduler has it crush gypsum and calcite; before that they are crushed by hand. Nothing should wait for it: waiting with the
first gypsum made the first furnace 14 and 54 minutes later in two simulated runs, and with all later gypsum and calcite in it
the bender came some 40 minutes later by `route.py`. Where the ore is hard to find, `pin` the crushed ore to `macerator`; that
halves the digging. From crushed ore to dust it gives no more than the forge hammer, at 40 seconds each. (From GregTech's source;
production read the macerator's recipe for gypsum in the game.)

## Steam

A small coal boiler gives 6 L a tick. A compressor drinks 8, a macerator 4, an extractor 4 and an alloy smelter up to
32. The six boilers here run three compressors and two macerators, but not the alloy smelter as well: make firebricks
and stone dust first, cables after. Boilers and blast furnaces take nothing from hoppers or pipes, so someone must
bring fuel and water and carry off the steel. A boiler that ran dry while hot explodes when watered.

## Quests that help

The route needs none of these, and nothing is taken off the amounts for them. Rewards go to each player, not once to
the party. By Richie's decision only Richie and one agent claim them, so **count on two of each reward at most**.
The agent is Ada, and the config has to name her: `agents.claims = Ada`, and `agents.party` for the party she shares with
Richie. The mod refuses every other agent. Any agent may `tick` and `handin`, which count for the whole party. A quest the
party finished before Ada joined it pays her nothing.

| Quest | Gives | Without it |
|---|---|---|
| *Upgrade 2.0*, after *Your First Tool* and *Copper Sky, Iron Curtain* | an iron pickaxe head, and an iron shovel or hatchet head or a loot bag by choice, for 256 cobblestone, which it uses up | cast a bronze head: one bronze, a clay cast (4 clay) and the smeltery |
| *Options For Finding Zinc*, after *Upgrade 2.0* | one zinc dust for a tick, all the zinc wanted | one zinc gravel ore from the surface, or small zinc ore at y 80-210 |
| *Gypsum*; *Lapis, Lazurite, Sodalite, Calcite* | 16 gypsum or 16 calcite dust each | mine 16 more |
| *Time to Get Some Steel*; *Lit Way to Get Charred*; *Obzinite* | 32 coke; 2 steel; 8 steel, by choice | make them |

Ada's claim is enough for the first two. They open once the first coke oven stands: the quest for it leads by *Finally,
Some Powerful Fuel* (hand in 4 charcoal) to *Copper Sky*, a box to tick. So send scouts for zinc gravel from the start all
the same. In `lv.json` the two are the `shortcut` of `better_pick` and `zinc`, with Ada's `orders`. A new pick with the
iron head is level 2: it breaks redstone at once, but not cassiterite or diamond until it is levelled by use. So it does
not replace the bronze heads.

## Checked in the running game

| What | Result |
|---|---|
| Stone dust | cobblestone, stone and gravel macerate to one each: 98 ticks at 4 EU/t, gravel 400 at 2 (a steam macerator takes twice as long). No practical way without a macerator was found, though not every machine was looked through |
| Pick levels wanted | cassiterite sand 1, brown limonite 1, chalcopyrite 1, malachite 1, gypsum 1, yellow limonite 2, banded iron 2, iron ore 2, magnetite 2, redstone 2, cassiterite 3, small diamond 3, diamond 4 |
| New Tinkers pickaxes | iron head level 2, bronze head level 3 |
| Bronze pickaxe head | 144 mB, one ingot; the clay cast is used up |
| Zinc gravel ore | wants a pickaxe of level 1, though it is gravel; one zinc ingot in a furnace, or 144 mB in a smeltery |
| Bricked Blast Furnace | 1 iron and 2 coal coke, 4800 ticks, 1 steel |
| Two on a shared wall | both form and make steel; 52 casings for the pair, 32 for one alone, controllers not counted |
| Seared stone | 360 mB in a casting basin; a stone or cobblestone melts to 18 mB, so 20 a block |
| Casting table | 1 seared stone, 4 seared bricks blocks, 2 seared brick items |

## Still to check

The recipes were compared with the running pack's own list (2.9.0, 2026-12-25); what the list does not hold, such as
wood frames, small springs and saw blades, was read in the sources.

**Glass** for the extractor comes from glass dust in the alloy smelter with a block mould, four steel. A plain furnace
makes none (tried in the game). By the quest text the smeltery and a chisel do it without steel. No agent has used a
chisel yet, and in the simulation it saves at most 15 minutes.

**The pick levels of the early ores** come from GregTech's source and answers of the live game: 1 for brown limonite, chalcopyrite, malachite
and gypsum, 2 for yellow limonite, banded iron, iron ore and magnetite. So copper and iron can be dug with the first pickaxe that has
levelled once, as long as it goes for brown limonite. Each of the iron ores but yellow limonite, which was not tried, gives an ingot in a plain furnace.

**Small ore gives no raw ore**, only crushed ore, impure dust or gems (GregTech's source). So those who are to bring raw ore are sent to veins
alone, and the diamonds come out of small diamond ore, with a pickaxe of level 3. Diamond ore wants level 4, to which a bronze pickaxe rises after some 670 blocks.

By source a Tinkers shovel of any level gets zinc gravel too.

## The data

- `items`: a key, its name and its id. `kinds`: which item stands for a kind such as `ore:sand` in the counts.
- `recipes`: `out`, `in`, `tools` (not used up), `at`, `ticks` for one run (in the bronze machine, twice the
  recipe's own), `steam` in L a run or `eu` in EU a run. `alt` marks a second way, taken while the machine of
  the first does not stand or where the first leads nowhere. `lying` marks a use for what lies in the chests
  anyway: what goes into it is never made for it, nor looked up; but what lies there may be ground first by another `lying` one. Without it, whatever goes in and has no way here
  is looked up in the pack's book, with all that it is made of: minutes in a live world. `also`: what comes out
  besides, an average where chance decides.
- `gather`: what to break, the pick level, and how to look. Never where. `level_checked`: the level was seen in game;
  `level_unsure`: it may be one more, so plan for that.
  `in`: another dimension.
- `machines`: for each `at`, the item it is placed as; `kit`, what one more takes (with boilers for its steam), `gives`
  how many that is (1), `build` guessed minutes. The scheduler builds more of those that would save time.
- `milestones`: `needs`, `keep` (machines it leaves standing), `instead` (what will do as well
  where that is not to be had), `gives` (what else it opens up: pick
  levels), `first` (what somebody has to build before it, here the way to the Nether), `after` (the only order), `agents` (the most that
  help), `long` (waiting, not work), `stock` (what it makes is laid by for later milestones), `overhead` (guessed
  minutes for finding, walking and building), `module` (the building module it places), `shortcut` (a quest that
  can help: `orders` for the `agent` who claims it, once the milestones in its `after` and the quest in `after_quest` are
  done; `instead` says what it saves).

    ./route.py                       # everything
    ./route.py --until steam_turbine
    ./route.py lv_bender             # one item, from nothing
    ./route.py --route mv            # this route and the one to MV
    ./route.py --route hv            # and the one from there to HV
    ./route.py --agents 8 16 32      # how long it takes so many agents, who share the machines

`mv.json` has the same form, and says for the scheduler which machine each milestone brings: `machines` names the item
placed for each `at`, with `kit` where one more is worth building, `gives` what a milestone opens up besides, `first`
what must be built before it, and `in` the dimension a thing is gathered in. `follows` names the route before it, whose milestones its own may come `after`. It holds
every item it uses, so that it can be read alone. Where both have a recipe for an item, the count takes its own as soon
as the machines for it stand.
