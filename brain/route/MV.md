# The route from LV to MV

From the Basic Bending Machine, where the [route to LV](README.md) ends, through the electric blast furnace (EBF) to
the first MV machines and MV power, for 16 to 32 agents on Peaceful. `mv.json` is the same route as data. It `follows`
`lv.json`, so `route.py --route mv` counts both together, and `tests/route.py` checks that this page and the data agree.

**The route has not been played.** What was checked in the running game is listed at the end. The other recipes were read from the
2.9.0 sources; those not found there say `"checked": false`. Minutes are estimates, and count from the flint pickaxe.

## The goal

1. An electric blast furnace that can run without a stop: 128 EU a tick, four LV turbines, twenty high pressure boilers.
2. An Advanced Steam Turbine, the first MV power.
3. An Advanced Electrolyzer, which the quest book advises for aluminium out of clay without the Twilight Forest, and an
   Advanced Extruder.

## What decides the time

`route.py --route mv --agents 8 12 16 24 32` plays the route with that many agents, who share the machines.

| Agents | Assembler | EBF | All |
|---|---|---|---|
| 8 | 5 h 24 | 9 h 26 | 10 h 04 |
| 12 | 4 h 38 | 7 h 00 | 7 h 33 |
| 16 | 4 h 16 | 6 h 23 | 6 h 58 |
| 24 | 4 h 02 | 5 h 56 | 6 h 28 |
| 32 or 48 | 3 h 54 | 5 h 48 | 6 h 22 |

steel > assembler > more steel > the other LV machines > still more steel > hatches > EBF > MV circuits > MV

Differences of ten minutes are within the guesses. No carrying between machines and no tending of boilers is counted,
so 24 to 32 agents have more to do than this shows.

1. **Dig for the blast furnaces from the first hour.** This is what many agents are for. The route takes 887 steel at
   four minutes each, and the first 100 minutes are a narrow chain (smeltery, bronze pick, diamonds, stone dust) that
   three or four agents walk. The others dig the clay, sand, gypsum and calcite of ten more pairs meanwhile, which
   takes no machine, so that the furnaces go up as fast as bricks are fired. Digging only after the second pair stands
   costs half an hour with 32 agents.
2. **Build twenty-four blast furnaces and no more.** See the table below.
3. **Add steam machines first.** Three compressors, two extractors and two alloy smelters cost bronze, no steel, and
   save two hours. In one extractor the rubber of the first assembler alone takes an hour.
4. **Assembler, reactor, centrifuge, in that order.** With molten rubber a cable takes one raw rubber dust, not six.
5. **Begin early what waits by itself:** coke, lubricant (50 minutes in a distillery), alumina, and the search for
   mica, sphalerite, asbestos, gold and lapis, which wants no machine at all.
6. **No steel for MV before the EBF has its share.** Its last ten boilers and the MV machines come after.

Past 32 agents nothing gets quicker. What is left is the first 100 minutes, the wait for steel while the furnaces go up,
and one machine after another. More agents want a second goal, such as storage.

## Where more machines save time

Minutes until all is done, with 16, 24 and 32 agents. The bricks, coke, digging and building are counted.

| Bricked blast furnaces | 16 agents | 24 | 32 |
|---|---|---|---|
| 4 | 1043 | 1043 | 1043 |
| 8 | 612 | 609 | 609 |
| 12 | 478 | 471 | 470 |
| 16 | 430 | 416 | 414 |
| 20 | 418 | 396 | 392 |
| **24** | 418 | 388 | 382 |
| 28 | 428 | 392 | 384 |
| 32 | 432 | 402 | 388 |
| 48 | 536 | 440 | 388 |

**Twenty-four is where more stop helping,** and the last four save only a few minutes. Later ones come too late to pay
for their 3,400 clay, 240 gypsum and 240 calcite a set of four. With 16 agents stop at twenty.

| Machines | The plan | With fewer | With more |
|---|---|---|---|
| Coke ovens | 9: 382 | 3: 1103; 6: 509 | 12: 382 |
| Steam compressors, extractors, alloy smelters | 6, 3, 3: 382 | 3, 1, 1: 513 | 9, 4, 5: 380 |
| Furnaces | 32: 382 | 16: 390 | 48: 380 |
| Assemblers; electrolyzers; wiremill and bender; distilleries | 2; 2; 1 each; 1: 382 | | one more: 398; 388; 398; 388 |

This second table is for 32 agents. A further LV machine costs more in steel than it saves before MV. One EBF is
enough: it works 16 minutes on this route.

**Steel from the EBF does not hasten it.** The EBF stands when more than four fifths of the steel is made, and by then
twenty-four blast furnaces make six a minute. It makes a steel in 5 seconds from cast iron dust, but with a bucket of
oxygen, and an LV electrolyzer takes 100 seconds for that. Even if the rest of the steel came for nothing the moment the
EBF stands, waiting for it would take longer than not waiting. After MV it is the way to go on.

## Order of work

| When | What | Agents | Can go on beside it |
|---|---|---|---|
| Iron pick has gypsum | Stock for the third to sixth pair of blast furnaces, then for the seventh to twelfth | up to 32 | everything of the LV route |
| Brick stock in | Six more coke ovens (`coke_ovens`, twice) | 8 | the rest of the LV route |
| Bronze picks levelled | Mica, asbestos, sphalerite, gold and lapis, each its own search | 8 | |
| Sulfur trip | 60 more sulfur dust and two realgar on the same trip | 3 | |
| `ore_line` stands | Three compressors, two extractors, two alloy smelters, four boilers, sixteen furnaces | 6 | |
| Then, five times | Fire the bricks of two pairs and build them (`twin_blast_furnace`) | 8 | resin; clay for alumina |
| Bender stands | 165 steel, then the first assembler and ten boilers with a second turbine (`lv_power_direct`), with the whole cable of the `workshop` | 10 | cast iron |
| Assembler stands | Chemical reactor beside it, then the centrifuge | 4 | two Twilight Crystals, the portal |
| Portal open | Nickel, cryolite and silver | 12 | somebody must stay with the machines |
| 246 steel more | Distillery, fluid extractor, then the second assembler, alloy smelter, two electrolyzers, mixer, forming press | 12 | lubricant, alumina and gallium the moment their machine stands |
| 229 steel more | Ten boilers (`steam_boilers`); coils, casings, hatches; the EBF with its four turbines (`electric_blast_furnace_steam`) | 14 | phenolic boards |
| EBF lit | One gallium arsenide, then eleven runs of aluminium | 1 | 154 steel; ten more boilers, polarizer |
| Last | MV circuits, turbine, electrolyzer, extruder | 8 | |

Names in `code` are the building modules.

## How much

Raw materials from the start, with nothing taken off for quest rewards or for doubling ore in a macerator.

| Material | To the bender | To MV |
|---|---|---|
| Clay | 3,952 | 23,048 |
| Raw Brown Limonite Ore | 815 | 3,299 |
| Raw Chalcopyrite Ore | 819 | 2,676 |
| Sand | 641 | 2,227 |
| Cobblestone | 502 | 1,992 |
| Raw Coal Ore | 196 | 1,910 |
| Raw Gypsum Ore | 240 | 1,440 |
| Raw Calcite Ore | 240 | 1,440 |
| Sticky Resin | 130 | 969 |
| Gravel | 276 | 853 |
| Raw Cassiterite Sand Ore | 245 | 761 |
| Raw Sulfur Ore | 98 | 465 |
| Logs | 173 | 453 |
| Raw Redstone Ore | 39 | 436 |
| Raw Garnierite Ore | 0 | 134 |
| Raw Sphalerite Ore | 0 | 60 |
| Raw Gold Ore | 0 | 26 |
| Raw Mica Ore | 0 | 24 |
| Raw Cryolite Ore | 0 | 14 |
| Dandelion | 0 | 12 |
| Raw Asbestos Ore | 0 | 8 |
| Raw Diamond Ore | 4 | 6 |
| Lapis Lazuli | 0 | 3 |
| Raw Realgar Ore | 0 | 2 |
| Raw Silver Ore | 0 | 2 |
| Zinc Gravel Ore | 1 | 1 |
| Steel Ingot | 93 | 887 |

More than four fifths of the added clay is for blast furnaces, with all the added gypsum and calcite. Alumina takes 1,584
clay.
The coal is what becomes coke. Boilers burn at least 370 more, by their power alone, and more while they heat or idle.

## Power

- An EBF recipe here takes 120 EU a tick, and 133 with one maintenance issue open. **Four turbines give 128 only if
  they touch the furnace,** each with its front against an energy hatch of its own. Every block of tin cable takes one
  volt from each amp, so four amps through more than two blocks fall short. Steam goes to them in pipes, and the boilers
  stand apart. All six repairs must be done, which one duct tape does.
- A turbine takes 75 L of steam a tick for 32 EU. A high pressure coal boiler makes 15, so five keep one turbine.
- `lv_power_direct` is ten boilers and two turbines, 64 EU, for the workshop. `steam_boilers` is ten boilers alone. Its ten and
  those of the workshop feed the four turbines at the furnace, so **the workshop rests while the furnace runs** until
  the last ten boilers stand.
- **Lead each ten boilers to two of the turbines through a pipe of its own.** That is 150 L a tick, and a large bronze
  pipe carries 240. One pipe for all four needs large steel pipes, six steel each, and 21 of them are 126 steel, over
  twenty minutes of every blast furnace. `base_mv` is laid out that way.
- **Build `base_mv` from the start:** NW and the workshop's cable, the workshop a machine at a time, SW2 and NE, and SE
  last. Then only the wiremill and bender move once, from the LV turbine. An LV pump as a cover on the reactor, and one
  on the distillery, pushes the fluid into the assembler beside it. It goes on
  only with a sneaking click.
- The MV turbine takes about 341 L for 128 EU, so 23 of the thirty boilers keep it.
- The module `electric_blast_furnace` is built another way: batteries against three hatches, filled by one `lv_power`
  with its own battery buffer.
  It wants six batteries, for which this route fetches no lead, antimony or filling, and works at half the speed.
  Three `lv_power` through up to twelve blocks of cable would do too.
- A Railcraft boiler was left out: a big one takes about 100 minutes and nearly 1,000 coal to heat.

## Choices

- **Aluminium comes from cryolite.** Alumina with carbon wants 2,054 K, more than cupronickel coils reach. Ten alumina
  with five cryolite dust want 963 K and give four. The alumina is electrolyzed from brick dust, 34 a run.
- **Coils take mica foil, not wool.** The wool of sixteen coils takes over an hour and a half in an alloy smelter.
- **A distillery makes the lubricant.** A brewery wants a blaze rod, and there is none on Peaceful.
- **The Twilight portal takes a Twilight Crystal,** a diamond and four LV circuits in the assembler. A bare diamond
  does nothing in this pack. Take a second one for the way home.
- **Glass is melted in the smeltery, tin is not.** An assembler takes the smeltery's `glass.molten`, but none of
  `tin.molten`, which by the sources is what the smeltery makes of tin. The coils want GregTech's `molten.tin`, so the
  route has a fluid extractor for the 16 ingots.
- **The gallium for the diodes comes from electrolyzed sphalerite.** By the source an LV electrolyzer does it. The lab has
  found it only from a macerator, after a thermal centrifuge that wants MV. **If the electrolyzer does not do it, this
  route has no way to MV circuits,** so this is the first thing to check.
- **The EBF has four energy hatches,** nine heat proof casings and no input hatch, so it cannot make steel with oxygen
  until one hatch gives way.

## Quests that help

*EBF Time* gives two duct tapes to each who claims, and by Richie's decision that is only Richie and one agent. One
tape does the whole maintenance hatch, where the tools include a soldering iron, and that wants a battery. The quest
wants the controller, the maintenance hatch and the muffler, so it can be claimed as the furnace is built. An assembler
of LV cannot make duct tape.

## Checked in the running game

"Ran" was done by the machines. "Recipe book" was read from the running server.

| What | Result |
|---|---|
| EBF on four turbines against its hatches, no battery | ran a 1,600 tick recipe at 120 EU without a stop; on half the steam it fails |
| Its maintenance hatch | nothing works until it is mended; duct tape does it |
| Aluminium | ran: 10 alumina and 5 cryolite dust give 4, 1,600 ticks |
| Alumina | recipe book: 17 brick dust give 5 alumina and 12 silicon dioxide, 1,092 ticks at 10 EU; a brick block gives 1 brick dust in 20 ticks |
| Molten rubber | recipe book: 9 raw rubber dust and 1 sulfur give 1,296 L, 600 ticks at 15 EU; 144 L a tin cable |
| Reactor to assembler | a pump as a cover, put on while sneaking |
| Fluids an assembler takes | poured in by the lab: `molten.tin`, `molten.glass` and `glass.molten`, but no `tin.molten` |
| Coil and its mica foil | recipe book: as counted here, all four steps |
| Resin in the centrifuge | recipe book: 3 raw rubber and 100 L of refined glue, 300 ticks at 5 EU |
| Gallium arsenide and diodes | recipe book: 1 gallium and 1 arsenic, 1,200 ticks at 120 EU; a small pile, 4 fine copper wire and 1,000 L `glass.molten` give 2 diodes |
| High pressure boiler | measured: a coal lasts about 950 ticks while it heats, and about 3,300 at full heat |
| Pick levels | GregTech's material table, not mined: gold and silver 2, cryolite and realgar 1 |

## Still to check

The most important first.

1. Two sphalerite dust in an LV electrolyzer give zinc, sulfur and, about one time in eleven, gallium.
2. An agent can open the Twilight portal with a Twilight Crystal, go through and come back.
3. Creosote distills to lubricant at 25 to 8, and an energy hatch takes 2,000 L.
4. What the smeltery's tin is called, and that a bucket or cell of `glass.molten` and `molten.tin` goes into an assembler.
5. A bus takes 720 L of refined glue.
6. Pick levels of garnierite, sphalerite, mica, asbestos and lapis, which have none in the material table. The route is
   careful and asks for 3 (2 for lapis).
7. *EBF Time* pays the two duct tapes.
8. Cryolite, mica and the other new ores by hammer and cauldron, and the frame box id `gt.blockframes@302`.
