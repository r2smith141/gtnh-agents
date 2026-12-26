# The route from MV to HV

From the first MV turbine, where the [route to MV](MV.md) ends, to the first HV machines and HV power, for 16 to 32
agents on Peaceful. `hv.json` is the same route as data. It `follows` `mv.json`, so `route.py --route hv` counts all three
together, and `tests/route.py` checks that this page and the data agree.

**The route has not been played, and none of it has been in the lab.** The recipes were read from the pack's own recipe
list and the 2.9.0 sources; those reckoned or guessed say `"checked": false`. How long finding and building take is
guessed throughout. Minutes count from the flint pickaxe.

## The goal

1. An electric blast furnace (EBF) on 480 EU a tick with oxygen, which stainless steel and kanthal want.
2. Sixteen kanthal coils, four HV circuits and a transformer from MV to HV.
3. An Advanced Electrolyzer II, which splits alumina without cryolite, and a Universal Macerator, the first that gives the
   by-products of ores.

No cleanroom is needed for any of it. Titanium, the first HV energy hatch, a cleanroom and a fuel better than coal come after.

## What decides the time

`route.py --route hv --agents 8 12 16 24 32` plays all three routes together.

| Agents | First MV turbine | EBF on 480 EU | Kanthal done | First HV machines |
|---|---|---|---|---|
| 8 | 11 h 46 | 15 h 06 | 18 h 01 | 18 h 30 |
| 12 | 8 h 34 | 11 h 00 | 13 h 28 | 13 h 58 |
| 16 | 7 h 18 | 9 h 12 | 11 h 34 | 12 h 02 |
| 24 | 6 h 44 | 8 h 35 | 10 h 56 | 11 h 25 |
| 32 | 6 h 44 | 8 h 14 | 10 h 36 | 11 h 04 |

So HV comes about four and a half hours after MV with 16 agents or more. Differences of ten minutes are within the guesses. No carrying, no tending of
boilers and no shortage of power is counted.

steel > circuits > cutting machine and lathe > first chips > MV hatches > 480 EU > stainless > kanthal > coils > transistors > HV circuits

1. **Search and dig during the MV route.** Beginning the searches and the coke ovens only when the steel of MV is done
   costs an hour and a half. None of it wants a new machine.
2. **Steel is the first wait again,** 594 more ingots at two coke each. So keep the 24 blast furnaces at work without a
   break when the steel of MV is done, and build six more coke ovens in the first two hours. Without them the route takes about
   an hour longer; twelve gain nothing.
3. **Kanthal is the second long wait:** 128 ingots at 45 seconds each, 96 minutes. Sixteen coils take all of it, and only silicon
   for transistors needs them (2,273 K, where cupronickel reaches 1,801).
4. **Make the boilers' bronze parts ahead,** bricks, casings and 61 huge pipes, as soon as the second bender stands
   (`hv_boiler_parts`). They want no steel and no circuit. Left until the circuits are done they hold 480 EU up by half an hour.
5. **One electric furnace is enough.** See below.
6. **The ender pearl is luck.** See below, and send somebody early.

### More furnaces and boilers

Minutes until all is done, with 16, 24 and 32 agents, counted before a third pair of blast furnaces went into the LV route
(with it, the MV base spread out and the smaller first goals, and one boiler at first, the plan takes 722, 685 and 664):

| | 16 | 24 | 32 |
|---|---|---|---|
| **The plan:** one EBF, two large boilers, six more coke ovens, steam lines of bronze, plastic from saplings | 721 | 676 | 662 |
| The boilers' bronze parts not made ahead | 757 | 714 | 695 |
| Steam lines of 24 huge steel pipes, 288 steel | 779 | 731 | 718 |
| Plastic from wood in a pyrolyse oven, 476 steel | 746 | 712 | 710 |
| The same with twelve more coke ovens | 723 | 679 | 666 |
| No more coke ovens than MV has | 773 | 744 | 741 |
| Twelve more coke ovens | 721 | 676 | 665 |
| A second EBF on 120 EU | 713 | 684 | 668 |
| A second EBF on 480 EU, three large boilers | 727 | 698 | 696 |
| Searches and ovens only after the steel of MV | 808 | 774 | 770 |

The second EBF saves eight minutes at most, for its steel, wire and circuits, and gives another 400 of pollution a second. It pays after this
route, when titanium and the next coils want hours of furnace time.

## The ender pearl

The HV circuit needs chips cut with a red and a cyan lens in an MV laser engraver, and that machine's emitter takes **one ender
pearl**. Peaceful has no endermen. The vending machine sells 16 pearls, but its quest wants the first HV circuits
already made. So there are three ways, by the pack's files:

- **Dungeon chests (the plan).** Each chest on the third level of a roguelike dungeon holds pearls about one time in five, on the
  fourth two times in five, three to five together. The entrance is a small building at the surface. Take
  torches and a pick; on Peaceful the spawners make nothing. About ten chests of the third level give nine chances in ten.
- **Two enderman eggs from the vending machine** cost 10 Survivor coins from the steam age on. They only work with the
  difficulty raised for some minutes, which is Richie's to decide.
- Stronghold chests can hold pearls too.

## Order of work

| When | What | Agents | Can go on beside it |
|---|---|---|---|
| The twelve coke ovens of MV stand | Six more (`coke_ovens`, twice) | 8 | everything of the MV route |
| Sixteen blast furnaces stand | Rubies, cassiterite sand, clay, gold, resin, coal, saplings and a little grain; salt, manganese, mica, asbestos and lapis | up to 24 | everything of the MV route |
| The same | An ender pearl, diamonds; certus quartz, saltpeter and sphalerite from the Nether | 14 | |
| Twilight Forest open | Small emerald, ruby and green sapphire ore; nickel, silver, cryolite, one cobaltite | 24 | |
| MV steel done | A second wiremill, bender and centrifuge; gallium arsenide | 5 | more steel; then the bronze parts of the large boilers |
| MV extruder stands | A shape for rods, two MV circuits by hand, the circuit assembler, then 20 circuits in it | 6 | the first half of the aluminium, silicon |
| Circuits and aluminium | Cutting machine, lathe, MV assembler, LV laser engraver | 16 | the water pump, two large boilers, four turbines |
| Those stand | Silicon boule, wafers, emerald lens, low power chips, then two MV energy hatches | 3 | mixer, chemical bath, distillery |
| Hatches, turbines, boilers | The EBF gets its new hatches | 6 | oxygen, coolant |
| EBF on 480 EU | 27 stainless, then 128 kanthal | 1 | Fermenter, MV chemical reactor, MV laser engraver, chips |
| Kanthal | Sixteen coils into the furnace, plastic meanwhile, a few silicon ingots, transistors | 3 | good integrated circuits, transformer |
| Last | Four HV circuits, electrolyzer, macerator | 8 | |

Names in `code` are the building modules.

## How much

Raw materials from the start, with nothing taken off for quest rewards or for doubling ore in a macerator.

| Material | To MV | To HV |
|---|---|---|
| Clay | 23,572 | 29,468 |
| Raw Coal Ore | 2,086 | 12,908 |
| Raw Chalcopyrite Ore | 3,768 | 7,242 |
| Raw Brown Limonite Ore | 3,668 | 4,511 |
| Sand | 2,730 | 3,866 |
| Cobblestone | 2,315 | 2,351 |
| Sticky Resin | 1,102 | 2,023 |
| Logs | 803 | 1,479 |
| Raw Gypsum Ore | 1,440 | 1,440 |
| Raw Calcite Ore | 1,440 | 1,440 |
| Gravel | 1,054 | 1,370 |
| Raw Cassiterite Sand Ore | 563 | 1,004 |
| Raw Redstone Ore | 502 | 1,015 |
| Raw Sulfur Ore | 564 | 678 |
| Raw Ruby Ore | 0 | 282 |
| Raw Gold Ore | 26 | 201 |
| Raw Garnierite Ore | 134 | 192 |
| Raw Sphalerite Ore | 60 | 176 |
| Raw Cryolite Ore | 14 | 93 |
| Raw Mica Ore | 24 | 78 |
| Oak Sapling | 0 | 40 |
| Lapis Lazuli | 4 | 37 |
| Raw Silver Ore | 2 | 27 |
| Raw Asbestos Ore | 8 | 22 |
| Raw Realgar Ore | 2 | 16 |
| Diamond | 6 | 13 |
| Dandelion | 12 | 12 |
| Raw Pyrolusite Ore | 0 | 12 |
| Emerald | 0 | 9 |
| Ruby | 0 | 9 |
| Green Sapphire | 0 | 9 |
| Raw Salt Ore | 0 | 4 |
| Wheat | 0 | 4 |
| Certus Quartz | 2 | 3 |
| Raw Saltpeter Ore | 0 | 1 |
| Zinc Gravel Ore | 2 | 2 |
| Flawless Diamond | 0 | 1 |
| Ender Pearl | 0 | 1 |
| Raw Cobaltite Ore | 0 | 1 |
| Dirt | 0 | 1 |
| Steel Ingot | 967 | 1,561 |

Four fifths of the added coal is for the boilers. The electricity from the first MV turbine on comes to 128 million EU, two
fifths of it for kanthal in the furnace, and that burns some 7,000 coal. The goals ask for a third more. Charcoal does as well.

## Power

- **480 EU a tick needs four MV turbines and two MV energy hatches.** A hatch takes 2 amps, so two let in 512 EU. LV hatches would
  do by their sum, but eight of them leave no place for buses. Each hatch wants its two turbines close, as cable loses volts.
- Four turbines drink 1,365 L of steam a tick. The thirty high pressure boilers make 450. **Two Large Bronze Boilers** make
  1,920 together, for 400 of pollution a second. That feeds the four turbines, the water pump (75) and one more MV turbine or
  four LV ones, so **the thirty may go out.** Kept beside one large boiler they would give 1,410, which is too little.
- **Steam lines of huge bronze pipe,** 480 L a tick, by `base_hv`: three output hatches a boiler, two with a line to a turbine each
  and the third for its neighbour. With the line to the plastic that is 61 huge pipes, 732 bronze, and six medium ones for the water pump. By the source the
  boiler fills the first hatch that has room and gives the rest to the next. One huge steel pipe would carry a whole boiler, but
  24 of them take 288 steel, 45 to 65 minutes of the route.
- **Water comes by itself** from `water_works`: a steam pump and a wooden tank of 400 buckets. The two boilers drink 240 L a second.
  Pour in 32 buckets by hand before the first fire, as the pump wants steam and the boiler water.
- A large boiler gives about 38,000 L a coal by the source, a high pressure one 49,000 by the lab's measure. It takes its coal by a
  bus and its water by a hatch, so it can be fed by machine, which the small ones cannot. Never let it run dry
  while hot.
- The fifth turbine, the one of the MV route, serves the new machines of the workshop, which want 128 V.
- On 480 EU the furnace also does its 120 EU recipes in half the time, by the source.
- **HV power is the transformer:** four amps of 128 V become one of 512 V. An HV machine and the furnace cannot both run on four
  turbines.

## Pollution

Per second, by the pack's settings:

| | Each | On this route |
|---|---|---|
| Electric blast furnace | 400 | one |
| Large Bronze Boiler | 200 | two |
| Bricked blast furnace | 200 | 24, together 4,800 |
| High pressure boiler | 30 | thirty, together 900, until the large ones burn |
| Small boiler, furnace | 20 | sixteen and 48 |
| Coke oven | 10 | 18, together 180 |

A chunk standing alone clears about 520 a second (a simulation of GregTech's rule, not measured). So:

- **Build the 480 EU furnace by `base_hv`,** new and three chunks off, not in the MV base, where it would add
  to the smoke of thirty boilers. It takes two chunks: the furnace with its turbines in the one, both boilers with the water works in the other, 400
  a second in each. By simulation both stay clear for five hours at full work. The alloy line, the chip
  line and the plastic line stand beside them, and one lot stays free for machines that do not smoke.
- **Of the furnace, the chip line and the plastic line of `base_hv` only one works at a time,** since they hang on one steam line. The
  plastic is one batch, so make it while the coils are changed after the kanthal, which holds nothing up. For its two turbines
  take the MV one and an LV one from the workshop, once the chips are cut there. The first ultra low power chips
  come before that base, so make them in the workshop of MV, whose turbine is free. So may the others be.
- The six new coke ovens stay out of the chunks of the blast furnaces.
- Put the last blast furnaces out when the steel of this route is done. They smoke more than everything new together.
- An MV muffler hatch takes one eighth off, each tier above another eighth; an LV one takes nothing. The quest *Cough Cough* shows a
  pollution scrubber for MV, which was not looked into.

## Choices

- **Oxygen from cassiterite sand.** Three dust give 2,000 L and a tin dust in 132 ticks at 30 EU. A thousand litres
  from water take 100 seconds. The route wants 172,000 L.
- **Chrome from rubies.** Six ruby dust give one chrome and five alumina. The alumina saves clay, so more rubies than the 282 are
  welcome.
- **Coolant with distilled water.** A lapis gives 1,000 L with distilled water and 125 with plain. A hot kanthal takes 250.
- **Lenses from small ore.** Nine gems make a block, that nine plates, and a plate a lens in an MV lathe. An exquisite gem makes
  one in an LV lathe. With an LV sifter, which wants plastic for its filters, common ruby ore does too.
- **The lathe wants a flawless diamond,** which small diamond ore gives about one time in fifteen.
- **Plastic from saplings,** with `plastic_line`. Forty saplings and a compost make 2,000 L of biomass in a Fermenter, a Forestry machine at the price of
  an LV one. A distillery makes 1,000 L of ethanol of it, and an MV chemical reactor with sulfuric acid 1,000 L of ethylene.
  The route takes 720 of them. The acid is three short runs in the LV reactor, from one sulfur, oxygen and water. The pack plays
  Forestry in its hard mode, so a sapling gives 50 L. **If the Fermenter does not run on GregTech cable,** the way out is a pyrolyse oven:
  wood gas from 96 logs, 476 steel, and 300 of pollution a second for some minutes.
- **HV circuits by the first recipe,** a good integrated circuit with chips and plain transistors. Tin does for soldering
  alloy, at twice the amount.
- **Rods in the extruder.** Its shape costs four steel and halves the metal of every rod.

## Quests that help

The first HV circuits, 64 stainless steel and 124 plastic sheets lead to *Tier 3 (HV)*. After it the vending machine sells
chips, wafers, transistors and pearls for Technician coins, much cheaper than making them. After *Tier 2 (MV)* it sells certus
quartz, diodes and resistors. Only Richie and one agent claim.

## What is known, and how

- **From the pack's recipe list:** the machine hulls, HV circuit, good integrated circuit, HV motor, grinding head, transformer,
  sturdy casing, wires and stainless parts.
- **From the sources only:** everything in the furnace, the baths, the mixer, the engraver and the electrolyzers; hatches, the
  size of the large boiler, its steam and smoke; the Fermenter, ethanol, acid and ethylene; the water pump and its tank; ore heights and chest contents.
- **Reckoned or guessed:** all times of finding and building; how often small ore gives a gem; the smaller melting, cutting and
  grinding times marked `"checked": false`; that distilled water runs four times as fast in an MV distillery;
  how long the Fermenter takes.

## For the lab, the most important first

1. The EBF with two MV hatches and four MV turbines: does it take a 480 EU recipe, stainless with 1,000 L of oxygen?
2. Three cassiterite sand dust in an LV electrolyzer: 2,000 L of oxygen and a tin dust?
3. A Large Bronze Boiler: does it form with 24 bricks, 8 fireboxes and 4 pipe casings, how long does it heat, how much steam
   does a coal give? With three output hatches, does each get steam?
4. Kanthal from dust to coil: 45 seconds in the furnace, the bath with coolant, the coil with 12 mica foil and molten cupronickel.
5. The Fermenter: does it run on a tin cable, how long does it take for 40 saplings, and do they give 2,000 L? Then ethanol, acid and
   ethylene.
6. Six ruby dust and 16 clay dust in the MV electrolyzer.
7. A lens from a gem plate in an MV lathe, and the ultra low power chips with the green one.
8. Trichlorosilane: that the acid comes back whole.
9. HV circuit and good integrated circuit with `molten.tin` in place of solder.
10. The transformer: turned so that it takes 128 V and gives 512.
11. Pick levels by the source: small emerald ore 3, small ruby and green sapphire 1, ruby and pyrolusite 2; salt, saltpeter, cobaltite and certus quartz 1.
