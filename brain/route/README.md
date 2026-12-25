# The route to LV

From a flint pickaxe to the first LV machines in GT New Horizons 2.9.0, for a swarm on Peaceful. `lv.json` is the
same route as data, `route.py` counts it, and `tests/route.py` checks that this page and the data agree. [MV.md](MV.md)
goes on from here to the first MV machines.

**The route has not been played.** Its main recipes and pick levels were checked in the running game and are listed at
the end. The rest were read from the 2.9.0 sources, and those not found there say `"checked": false` in `lv.json`.
Minutes are estimates.

It starts with a flint pickaxe in hand. Making that is not counted: it takes three blank patterns (head, binding, rod).

## The goal

1. A Basic Steam Turbine, the first LV machine: 24 steel.
2. A Basic Wiremill, then a Basic Bending Machine, which the quest book advises first: 69 steel more.

## What decides the time

The longest chain is about 2 h 50 min to the turbine and 4 h 10 min to the bender. The first 100 minutes rest on
guesses at how long finding things takes; the steel waits after that are counted from the recipes.

smeltery > bronze pick > 4 diamonds > macerators > stone dust > blast furnaces > steel > turbine

1. **Diamonds are the hidden gate.** A firebrick casing wants concrete, concrete wants stone dust, and no practical way
   to stone dust was found without a macerator. A steam macerator takes two diamonds. A flint or new iron pick (level
   2) does not break diamond ore; a new bronze one (level 3) breaks the small ore. So build the one-block smeltery
   early and cast bronze heads in clay casts, which need no zinc.
2. **Make stone dust from cobblestone, not gravel.** One takes 10 seconds in a steam macerator, against 40 from
   gravel. The first furnace wants 36: 6 minutes in one macerator. So the first two diamonds are enough to start, and
   stone dust goes before any ore.
3. **Coke makes steel in 4 minutes, coal in 6**, and takes 2 a steel in place of 4. Light the first coke oven within
   the first half hour. Three ovens keep four blast furnaces.
4. **Light each blast furnace the moment it stands.** Use the first ingot for flint and steel, so that sulfur is
   fetched while the furnaces go on. No sulfur means no rubber, no cable and no circuit.

## Order of work

| When | What | Agents | Can go on beside it |
|---|---|---|---|
| Start | Mortars, flint knives, brick forms, 16 furnaces | 4 | everyone else digs clay and sand, fells trees |
| Then, all at once | Dust and brick stock | up to 12 | needs no metal and no steam |
| | Look for zinc gravel on the surface, one block | scouts | |
| | Iron hand tools, then gypsum and calcite | 4 | |
| | First coke oven, then two more on shared walls | 3 | |
| Iron tools ready | The one-block smeltery with a basin, then its casting table (the table wants seared stone cast in the basin), three bronze pickaxe heads, then 4 diamonds | 3 | rubber trees |
| Bronze picks ready | `brickworks`: 3 boilers, 3 compressors, 3 furnaces; firebricks | 5 | |
| Next | `boiler_steam`: 3 boilers, forge hammer, alloy smelter, extractor | 5 | raw rubber, which needs no sulfur |
| Diamonds in | `ore_line`: 2 macerators, 2 steam furnaces; stone dust | 4 | |
| 36 casings | Blast furnace 1, lit; then 2 on a shared wall (`twin_blast_furnace`) | 4 | |
| First ingot | Flint and steel, portal, sulfur | 3 | the furnace makes 4 steel for the ball mould |
| Sulfur back | Cables, circuit, hull, turbine | 4 | stock for blast furnaces 3 and 4 |
| Last | Wiremill, bender | 4 | |

Names in `code` are the building modules.

## How much

Raw materials, with nothing taken off for quest rewards or for doubling ore in a macerator.

| Material | To the turbine | With wiremill and bender |
|---|---|---|
| Clay | 2,272 | 3,952 |
| Raw Chalcopyrite Ore | 543 | 819 |
| Raw Brown Limonite Ore | 610 | 815 |
| Sand | 573 | 641 |
| Cobblestone | 394 | 502 |
| Gravel | 244 | 276 |
| Raw Cassiterite Sand Ore | 191 | 245 |
| Raw Gypsum Ore | 120 | 240 |
| Raw Calcite Ore | 120 | 240 |
| Raw Coal Ore | 50 | 196 |
| Logs | 161 | 173 |
| Sticky Resin | 30 | 130 |
| Raw Sulfur Ore | 98 | 98 |
| Raw Redstone Ore | 10 | 39 |
| Raw Diamond Ore | 4 | 4 |
| Zinc Gravel Ore | 1 | 1 |
| Steel Ingot | 24 | 93 |

Also two blank patterns for the brick forms (five from nothing, with the three for the flint pickaxe) and about 101 buckets of water (161 for all), not counting the 16 that fill
each boiler. Water in the open is finite, so work by a large lake.

The second column includes a second pair of blast furnaces.

## How many blast furnaces

| Steel wait | 1 furnace | 2 | 4 |
|---|---|---|---|
| Turbine (24) | 96 min | 48 | 24 |
| Wiremill and bender (69) | 276 min | 138 | 69 |

Build two for the turbine. The second is cheap, as it shares a wall: 20 casings and its controller. The second pair
costs about 1,700 clay, 120 gypsum, 120 calcite and 60 stone dust, and saves about an hour of the wait for wiremill
and bender. Skip it if gypsum or calcite is hard to find.

Press steel plates in the forge hammer: 3 ingots make 2 plates, by hand 4 do.

## Steam

A small coal boiler gives 6 L a tick. A compressor drinks 8, a macerator 4, an extractor 4 and an alloy smelter up to
32. The six boilers here run three compressors and two macerators, but not the alloy smelter as well: make firebricks
and stone dust first, cables after. Boilers and blast furnaces take nothing from hoppers or pipes, so someone must
bring fuel and water and carry off the steel. A boiler that ran dry while hot explodes when watered.

## Quests that help

The route needs none of these, and nothing is taken off the amounts for them. Rewards go to each player, not once to
the party. By Richie's decision only Richie and one agent claim them, so **count on two of each reward at most**. The
order that lets the agent claim is still being built; until it is in, a person has to do each quest.

| Quest | Gives | Without it |
|---|---|---|
| *Upgrade 2.0*, after *Your First Tool* and *Copper Sky, Iron Curtain* | an iron pickaxe head for 256 cobblestone, which it uses up | cast a bronze head: one bronze, a clay cast (4 clay) and the smeltery |
| *Options For Finding Zinc*, after *Upgrade 2.0* | one zinc dust for a tick, all the zinc wanted | one zinc gravel ore from the surface, or small zinc ore at y 80-210 |
| *Gypsum*; *Lapis, Lazurite, Sodalite, Calcite* | 16 gypsum or 16 calcite dust each | mine 16 more |
| *Time to Get Some Steel*; *Lit Way to Get Charred*; *Obzinite* | 32 coke; 2 steel; 8 steel, by choice | make them |

The first two are worth doing at the start. In `lv.json` they are the `shortcut` of `better_pick` and `zinc`, marked
`needs_person`, with `claimers` for how many can have the reward. A new pick with the iron head is level 2: it breaks
redstone at once, but not cassiterite or diamond until it is levelled by use. So it does not replace the bronze heads.

## Checked in the running game

| What | Result |
|---|---|
| Stone dust | cobblestone, stone and gravel macerate to one each: 98 ticks at 4 EU/t, gravel 400 at 2 (a steam macerator takes twice as long). No practical way without a macerator was found, though not every machine was looked through |
| Pick levels wanted | cassiterite sand 1, redstone 2, cassiterite 3, small diamond 3, diamond 4 |
| New Tinkers pickaxes | iron head level 2, bronze head level 3 |
| Bronze pickaxe head | 144 mB, one ingot; the clay cast is used up |
| Zinc gravel ore | wants a pickaxe of level 1, though it is gravel; one zinc ingot in a furnace, or 144 mB in a smeltery |
| Bricked Blast Furnace | 1 iron and 2 coal coke, 4800 ticks, 1 steel |
| Two on a shared wall | both form and make steel; 52 casings for the pair, 32 for one alone, controllers not counted |
| Seared stone | 360 mB in a casting basin; a stone or cobblestone melts to 18 mB, so 20 a block |
| Casting table | 1 seared stone, 4 seared bricks blocks, 2 seared brick items |

## Still to check

Recipes not read or not found in source: sticks, iron block, cauldron, coke oven bricks (block) and
controller, steel nuggets, seared bricks and channel, glass, and the power of the compressor for cast iron and wood
plates.

By source a Tinkers shovel of any level gets zinc gravel too.

## The data

- `items`: a key, its name and its id. `kinds`: which item stands for a kind such as `ore:sand` in the counts.
- `recipes`: `out`, `in`, `tools` (not used up), `at`, `ticks` for one run (in the bronze machine, twice the
  recipe's own), `steam` in L a run or `eu` in EU a run. `alt` marks a second way. `also`: what comes out besides, an
  average where chance decides.
- `gather`: what to break, the pick level, and how to look. Never where. `level_checked`: the level was seen in game.
- `milestones`: `needs`, `keep` (machines it leaves standing), `after` (the only order), `agents` (the most that
  help), `long` (waiting, not work), `stock` (what it makes is laid by for later milestones), `overhead` (guessed
  minutes for finding, walking and building), `module` (the building module it places), `shortcut` (a quest that
  can help; `instead` says what it saves).

    ./route.py                       # everything
    ./route.py --until steam_turbine
    ./route.py lv_bender             # one item, from nothing
    ./route.py --route mv            # this route and the one to MV
    ./route.py --agents 8 16 32      # how long it takes so many agents, who share the machines

`mv.json` has the same form, and says for the scheduler which machine each milestone brings: `machines` names the item
placed for each `at`, with `kit` where one more is worth building, `gives` what a milestone opens up besides, `first`
what must be built before it, and `in` the dimension a thing is gathered in. `follows` names the route before it, whose milestones its own may come `after`. It holds
every item it uses, so that it can be read alone. Where both have a recipe for an item, the count takes its own as soon
as the machines for it stand.
