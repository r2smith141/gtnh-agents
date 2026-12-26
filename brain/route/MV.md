# The route from LV to MV

From the Basic Bending Machine, where the [route to LV](README.md) ends, through the electric blast furnace (EBF) to
the first MV machines and MV power, for 16 to 32 agents on Peaceful. `mv.json` is the same route as data. It `follows`
`lv.json`, so `route.py --route mv` counts both together, and `tests/route.py` checks that this page and the data agree.

**The route has not been played.** What was checked in the running game is listed at the end. The other recipes were read from the
2.9.0 sources; those not found there say `"checked": false`. Minutes are estimates, and count from the flint pickaxe.

## The goal

1. An electric blast furnace that can run without a stop: 128 EU a tick, four LV turbines, twenty high pressure boilers.
2. An Advanced Steam Turbine, the first MV power.
3. An Advanced Electrolyzer and an Advanced Extruder. The quest book advises the electrolyzer for aluminium out of clay. By
   the source it gives alumina, 5 from 16 clay dust in 8 s, and that still goes through the EBF, with cryolite.

## What decides the time

`route.py --route mv --agents 8 12 16 24 32` plays the route with that many agents, who share the machines.

| Agents | Assembler | EBF | All | All, with four set apart |
|---|---|---|---|---|
| 8 | 5 h 46 | 9 h 50 | 10 h 36 | 16 h 23 |
| 12 | 4 h 56 | 7 h 26 | 8 h 00 | 9 h 57 |
| 16 | 4 h 36 | 6 h 38 | 7 h 12 | 7 h 42 |
| 24 | 4 h 21 | 6 h 15 | 6 h 49 | 6 h 53 |
| 32 or 48 | 4 h 20 | 6 h 14 | 6 h 48 | 6 h 49 |

The four are two who go round the blast furnaces, one on either side of the lake, and two who stay in place, from the first pair on (see Smoke).

steel > assembler > more steel > the other LV machines > still more steel > hatches > EBF > MV circuits > MV

Differences of ten minutes are within the guesses. No carrying between machines and no tending of boilers is counted,
so 24 to 32 agents have more to do than this shows.

**The scheduler's own simulation takes about twice as long:** 12 to 13 hours to the first MV machines with 32 agents, 14 with
24, 17 with 16, several sets of guessed times each. It counts trips. Also, hands stand idle in the hour before the turbine, and
once the whole of `mv.json` is up they dig coal for the coke of its last goals before the clay of the next blast furnaces.

1. **Dig for the blast furnaces from the first hour.** This is what many agents are for. The route takes 967 steel at
   four minutes each, and the first 100 minutes are a narrow chain (smeltery, bronze pick, diamonds, stone dust) that
   three or four agents walk. The others dig the clay, sand, gypsum and calcite of eleven more pairs meanwhile, which
   takes no machine, so that the furnaces go up as fast as bricks are fired. Digging only after the second pair stands
   costs 50 minutes with 32 agents.
2. **Build twenty-four blast furnaces and no more.** See the table below.
3. **Add steam machines first.** Three compressors, three extractors, two alloy smelters and ten boilers cost bronze, no steel, and
   save two hours. In one extractor the rubber of the first assembler alone takes an hour. The compressors do not wait
   for the extractors, whose glass comes only after the first steel: waiting costs about 25 minutes with 32 agents.
   An alloy smelter drinks 30 L of steam a tick (measured in the lab) and a small boiler makes 6, so lay all sixteen small boilers to one
   pipe. With four more in place of ten the route takes ten minutes longer; past ten more nothing is saved.
4. **Assembler, reactor, centrifuge, in that order.** With molten rubber a cable takes one raw rubber dust, not six.
5. **Begin early what waits by itself:** coke, lubricant (50 minutes in a distillery), alumina, and the search for
   mica, asbestos, gold and lapis, which wants no machine at all. Sphalerite comes with the sulfur.
6. **No steel for MV before the EBF has its share.** Its last ten boilers and the MV machines come after.

Past 32 agents nothing gets quicker. What is left is the first 100 minutes, the wait for steel while the furnaces go up,
and one machine after another. More agents want a second goal, such as storage.

## Where more machines save time

Reckoned before the long steam lines of the south shore and the smaller first goals; the whole now takes with 16 agents some 25 minutes less, with 32 some 15 more. Minutes until all is done, with 16, 24 and 32 agents. The bricks, coke, digging and building are counted.

| Bricked blast furnaces | 16 agents | 24 | 32 |
|---|---|---|---|
| 4 | 1132 | 1132 | 1132 |
| 8 | 656 | 654 | 654 |
| 12 | 513 | 504 | 500 |
| 16 | 456 | 434 | 428 |
| 20 | 450 | 416 | 406 |
| **24** | 456 | 408 | 391 |
| 28 | 456 | 415 | 396 |
| 32 | 467 | 422 | 397 |
| 48 | 579 | 454 | 403 |

**Twenty-four is where more stop helping,** and the last four save 8 to 15 minutes, and none with 16 agents. Later ones come too late to pay
for their 3,400 clay, 240 gypsum and 240 calcite a set of four. With 16 agents stop at twenty.

| Machines | The plan | With fewer | With more |
|---|---|---|---|
| Coke ovens | 12: 391 | 3: 1195; 6: 550; 9: 413 | 15: 392 |
| Steam compressors, extractors, alloy smelters | 6, 4, 3: 391 | 3, 1, 1: 532; 6, 3, 3: 398 | 9, 6, 5: 387 |
| Small boilers | 16: 391 | 6: 482; 10: 396; 12: 392 | 20: 391 |
| Furnaces | 48: 391 | 32: 392 | 64: 391 |
| Assemblers; electrolyzers; wiremill and bender; distilleries | 2; 2; 1 each; 1: 391 | | one more: 416; 390; 384; 392 |

This second table is for 32 agents. A further LV machine saves seven minutes at most, for its steel. One EBF is
enough: it works 16 minutes on this route.

**Steel from the EBF does not hasten it.** By the time the EBF stands the last steel is made or nearly so, because
twenty-four blast furnaces make six a minute. It makes a steel in 5 seconds from cast iron dust, but with a bucket of
oxygen, and an LV electrolyzer takes 100 seconds for that. Even if the rest of the steel came for nothing the moment the
EBF stands, waiting for it would take longer than not waiting. After MV it is the way to go on.

## Smoke

GregTech's pollution is on in this pack. Each chunk (16 by 16 blocks) keeps a count: over 550,000 everybody in it gets slow,
weak and tired at mining, over 750,000 poisoned and blind too, over 1,000,000 plants die. A second gives 200 from a
Bricked Blast Furnace at work, 400 from the EBF, 30 from a high pressure boiler, 20 from a small boiler or a burning
furnace, 10 from a coke oven. The chunk of the controller counts. `smog.py` plays the route with these figures and
GregTech's own rule of spreading. **It has not been measured in the game.**

| Twelve pairs of blast furnaces | At the end of the route, 32 agents |
|---|---|
| Four pairs to a chunk | smog 45 minutes after the first pair, poison 10 minutes later |
| One pair to a chunk, chunks side by side | smog 80 minutes after the first pair, poison half an hour later |
| Every second chunk each way | smog in the last hour and a half |
| **Every third chunk each way** | none, nor three hours later |

- **`places.json` is the one list of where all of this stands,** in chunks from a middle one, and `smog.py --places` tells it in
  blocks, with the corner of each lot. In the play world the MV base stands on the south shore of the lake, round the chunk of x 176, z 480.
  The starter camp, the coke ovens and the steam base stay on the north shore, and the blast furnaces stand about both, each pair a
  `blast_furnace_outpost`, the first at 248 66 399.
- **The ground is known from the survey of 2026-12-25** (`mv_ground_chunks.csv`), which is what agents had seen: no liquid, quicksand or building on
  any of these lots. It does not know trees or caves. Of the lots round the middle one agent has walked: a trunk at 175 467, some low
  leaves, and a small opening at x 169 to 170, z 509 to 511 to keep off. Look at each other lot before the first block.
- **The lots of the MV base,** 8 by 7 blocks, by their north-west corner and the ground's height, with how many blocks it takes to level each:

| Lot | Corner x z | Ground y | To dig or fill |
|---|---|---|---|
| First ten boilers (the workshop north of them, about 200 499, was not measured as a lot) | 199 505 | 64 | 9 |
| EBF with its four turbines | 199 472 | 63 | 4 |
| Second ten boilers | 161 469 | 66 | 32 |
| Third ten boilers | 164 499 | 65 | 0 |
| MV turbine and machines | 183 489 | 65 | 9 |

- **From shore to shore goes a causeway,** x 194 to 195, z 394 to 447: 23 to 45 seconds a crossing. The west shore joins the south by dry land.
- **There is room for nine pairs three chunks apart.** The last three stand two chunks from another. Nowhere is smog, to the end of the route
  and three hours on with everything at work.
- **Two bodies stay in place from the first pair on,** one in the middle chunk and one in the chunk of x 176, z 352, by the starter camp (`bodies` in
  `places.json`). A machine stands still when its chunk is not loaded, and at view-distance 6 a body keeps five chunks each way
  going: those two keep the whole plan. Each can craft and serve what stands there, but not go away until another has come.
- **At view-distance 3 it takes seven,** as a body then keeps only two chunks each way: in the chunks -2 1, 2 1, -3 -6, 4 -11, 6 -4,
  -2 -11 and -2 -8 from the middle one. With the two of the round that makes 6 h 49 with 32 agents and 9 h 42 with 16.
- **Whoever builds a first base anew can do it at the world's spawn,** and needs nobody in the middle. In 1.7.10 the chunks up to 128 blocks
  from the overworld's spawn are kept loaded with nobody near, at any view-distance, and the pack leaves that on (`archaicfix.cfg`,
  `disableSpawnChunks=false`). Seven chunks each way are sure, so the middle may be two chunks off it. Not tried on our server.
- **Do not move only the MV base there.** Every goal that is handed over then takes a walk there and back. At the 2 blocks a
  second that agents made in the load test, 300 blocks between the two cost about 50 minutes with 32 agents, 200 about 30, and 100
  about 20. The body in the middle costs next to nothing.
- **Other ways to keep chunks loaded are not for this route.** ServerUtilities could, but the pack turns claiming off
  (`chunk_claiming=false`). Railcraft's Personal Anchor is an LV machine for 3 by 3 chunks. It burns an ender pearl in four hours,
  and only while its owner is on the server.
- **Two agents do nothing but the round of the furnaces,** from the second pair on: iron and coke out, steel home. One has the six pairs north
  and east of the lake, from the camp, some 440 blocks, and one the six west and south of it, from the MV base, some 410, as the crow flies. The times
  above count the longer way to build, but neither these two nor the steel that waits for them, some five minutes. Rounds and bodies together
  cost a minute with 32 agents, 3 with 24, and 30 with 16.
- **The first base must be split too.** The furnaces of the camp, `boiler_steam` with `brickworks` and `ore_line`, the coke
  ovens, and the later steam works with the last 16 furnaces have chunks of their own. All in one chunk
  gives smog before the second hour is over.
- **Ten boilers to a chunk, and none beside the EBF.** The module `base_mv` puts twenty high pressure boilers and the EBF, 1,000 a
  second, in one chunk and ten boilers in the next. That is not safe: smog four minutes after the EBF is lit, and poison 80 minutes
  after it at full work, about three hours at half. Moving only the third ten boilers puts the poison off by one to three hours and the
  smog hardly at all, because the first ten and the EBF make 700 by themselves.
- **So the four stand in the corners round the middle chunk:** the first ten boilers with the workshop in 1 1, the EBF with its
  turbines in 1 -1, the second ten in -1 -1 and the third in -1 1. All stays clear to the end of the route and three hours on with
  everything at full work. After that, let boilers go out when nothing wants their steam. The MV machines stand in the middle chunk.
- **Three steam lines, which never meet.** The first and the second ten boilers each have a line of large bronze pipe to two of the furnace's
  turbines, and the third ten one of huge bronze pipe to the MV turbine alone. GregTech's pipes push steam back as well: by simulation half of the
  furnace runs dry in most runs once the lines are joined, with steam to spare. The module is `base_mv_spread`, but **it is drawn for flat
  ground and for lots that stand another way round.** With the lots of this shore put into it `modules.py` finds nothing wrong, and by
  `tests/pipes.py` the steam still comes: 105 large bronze pipes with those between the boilers, 26 huge ones and 2 of steel, on the flat. The lots differ by three blocks in height, so
  each line wants a few more to go up and down, and that has not been drawn. Nothing of it was measured in the game.
- *Pollution What....?* takes 64 rubber sheets for a whole hazmat suit, which keeps its wearer from all of it. By Richie's
  decision on rewards it can dress two at most: Richie and Ada.

## Order of work

| When | What | Agents | Can go on beside it |
|---|---|---|---|
| Iron pick has gypsum | Stock for the fourth to sixth pair of blast furnaces, beside that for the third, then for the seventh to twelfth | up to 32 | everything of the LV route |
| Brick stock in | Nine more coke ovens (`coke_ovens`, three times) | 8 | the rest of the LV route |
| First iron tools made | Mica, asbestos and lapis, each its own search, with a pick of level 1 | 8 | everything of the LV route |
| Bronze picks levelled | Gold | 2 | |
| Sulfur trip | 140 more sulfur dust, 60 raw sphalerite from the same vein, two realgar and two certus quartz on the same trip | 3 | |
| `ore_line` stands | Three compressors, two alloy smelters, ten boilers, sixteen furnaces | 6 | |
| First extractor stands | Three more extractors | 3 | |
| Then, five times | Fire the bricks of two pairs, the first time of one, and build them (`blast_furnace_outpost`) | 8 | resin; clay for alumina |
| Bender stands, too | 930 bronze as pipe for the long steam lines, laid by: begun late it costs half an hour | 4 | everything that waits for steel |
| Bender stands | 219 steel, then the Basic Miner on an ore vein (see The miner); the first assembler and ten boilers with a second turbine (`lv_power_direct`), with the whole cable of the `workshop` | 10 | cast iron |
| Assembler stands | Chemical reactor beside it, then the centrifuge | 4 | two Twilight Crystals, the portal |
| Portal open | Nickel, cryolite and silver | 12 | somebody must stay with the machines |
| 246 steel more | Distillery, fluid extractor, then the second assembler, alloy smelter, two electrolyzers, mixer, forming press | 12 | lubricant, alumina and gallium the moment their machine stands |
| 72 steel more | The sixteen coils with their tin, then a soft mallet on the distillery, then the four energy hatches | 3 | |
| 157 steel more | Ten boilers (`steam_boilers`); casings, buses, the other hatches; the EBF with its four turbines (`electric_blast_furnace_steam`) | 14 | phenolic boards |
| EBF lit | One gallium arsenide, then eleven runs of aluminium | 1 | 166 steel; ten more boilers, polarizer |
| Last | MV circuits, turbine, electrolyzer, extruder | 8 | |

Names in `code` are the building modules.

## How much

Raw materials from the start, with nothing taken off for quest rewards or for doubling ore in a macerator.

| Material | To the bender | To MV |
|---|---|---|
| Clay | 5,648 | 23,572 |
| Raw Brown Limonite Ore | 1,018 | 3,668 |
| Raw Chalcopyrite Ore | 896 | 3,768 |
| Sand | 706 | 2,730 |
| Cobblestone | 682 | 2,315 |
| Raw Coal Ore | 228 | 2,086 |
| Raw Gypsum Ore | 360 | 1,440 |
| Raw Calcite Ore | 360 | 1,440 |
| Sticky Resin | 140 | 1,102 |
| Gravel | 359 | 1,054 |
| Raw Cassiterite Sand Ore | 125 | 563 |
| Raw Sulfur Ore | 104 | 564 |
| Logs | 273 | 803 |
| Raw Redstone Ore | 61 | 502 |
| Raw Garnierite Ore | 0 | 134 |
| Raw Sphalerite Ore | 0 | 60 |
| Raw Gold Ore | 0 | 26 |
| Raw Mica Ore | 0 | 24 |
| Raw Cryolite Ore | 0 | 14 |
| Dandelion | 0 | 12 |
| Raw Asbestos Ore | 0 | 8 |
| Diamond | 4 | 6 |
| Lapis Lazuli | 0 | 4 |
| Raw Realgar Ore | 0 | 2 |
| Raw Silver Ore | 0 | 2 |
| Certus Quartz | 0 | 2 |
| Zinc Gravel Ore | 1 | 2 |
| Steel Ingot | 108 | 967 |

More than four fifths of the added clay is for blast furnaces, with all the added gypsum and calcite. Alumina takes 1,584
clay.
The coal is what becomes coke. Boilers kept hot to the end burn about 1,700 more: a small one ten an hour by the source, a
high pressure one 22 by the measure below. That is two hours of digging for one agent, and is not in the times above.

## Power

- An EBF recipe here takes 120 EU a tick, and 133 with one maintenance issue open. **Four turbines give 128 only if
  they touch the furnace,** each with its front against an energy hatch of its own. Every block of tin cable takes one
  volt from each amp, so four amps through more than two blocks fall short. Steam goes to them in pipes, and the boilers
  stand apart. All six repairs must be done, which one duct tape does.
- A turbine takes 75 L of steam a tick for 32 EU. A high pressure coal boiler makes 15, so five keep one turbine.
- `lv_power_direct` is ten boilers and two turbines, 64 EU, for the workshop. `steam_boilers` is ten boilers alone. Its ten and
  those of the workshop feed the four turbines at the furnace, so **the workshop rests while the furnace runs.** On this route the furnace runs 16 minutes in all, and that rest costs
  some ten. On the way to HV it runs an hour and a half before the large boilers stand, so there a fourth ten boilers for the furnace alone,
  ready before the MV turbine, would save about an hour. They are not on the route, and have no lot yet.
- **Lead each ten boilers to two of the turbines through a pipe of its own.** That is 150 L a tick, and a large bronze
  pipe carries 240. One pipe for all four needs large steel pipes, six steel each, and 21 of them are 126 steel, over
  twenty minutes of every blast furnace.
- **Build the MV base where it stays from the start:** the first ten boilers and the workshop's cable, the workshop a machine at a
  time, the second ten and the EBF, and the third ten last (their places are under Smoke). Then only the wiremill and bender move once, from the LV turbine. LV pumps as covers on the reactor, the
  distillery and the fluid extractor push the fluid into the assembler beside each. They go on only with a sneaking click, before
  the assembler hides that side.
- **The MV turbine has the third ten boilers to itself.** It takes 341 L a tick for 128 EU while a machine works, and they make 150. What boilers,
  line and turbine hold makes up the rest: by simulation 2,200 ticks of work at a stretch, a whole batch of eight in the electrolyzer, and
  then about 3,700 of rest. This route has no work for it that would wait, and on the way to HV the rests cost ten minutes at most.
  It gives one amp: one MV machine at a time, whatever the EBF does. **Never let its copper cable touch a tin one:** 128 volts blow up LV machines. The modules are
  `mv_power` and `base_mv_spread`, not tried in the lab yet.
- The module `electric_blast_furnace` is built another way: batteries against three hatches, filled by one `lv_power`
  with its own battery buffer.
  It wants six batteries, for which this route fetches no lead, antimony or filling, and works at half the speed.
  Three `lv_power` through up to twelve blocks of cable would do too.
- A Railcraft boiler was left out: a big one takes about 100 minutes and nearly 1,000 coal to heat.

## The miner

**A Basic Miner brings what some ten agents dig.** It takes every ore in 17 by 17 below it, one in 8 seconds, for 8 EU a tick: vein ore and
small ore, whatever pickaxe they want. That is up to 450 ore an hour, some 600 raw, where a digger of the play world brought about 45 an hour of
iron and 10 to 15 of copper. Over the middle of the copper vein that was looked into, the generator's rule puts some 880 ore, 1,170 raw in two hours; twelve blocks beside the
middle it is a third less. So it pays only where a vein's middle is known, and has to move every few hours. In the simulation with 16 agents, 80 seconds an ore and fuel from charcoal, one miner after the workshop brought the first MV power 1 to 3 hours sooner in all three runs, two hours of about 30 on average; a second one gained nothing more in the one run made. With ore at 20 seconds it gained nothing, so it is worth its steel only while digging is slow.
All of this is by GregTech's source: **none of it has been seen in the game.**

- **What it takes beyond the machine:** 54 steel in all, with a turbine of its own, for a tin cable loses a volt a block and the base is too far.
  Its sensor wants a certus quartz gem, which lies only in the Nether: small ore, any pickaxe. The mining pipes come out of the wiremill, two
  from a small steel pipe, so it cannot stand before that.
- **Dig a room for it** four blocks or so above the middle of the vein, with stone over it: there it is out of the rain, needs ten to twenty pipes and
  not sixty, and digs from the first minute. Every machine that holds EU needs a solid block above it.
- **The turbine's front goes against the miner,** without a cable. Three small boilers give 18 L of steam a tick where 8 EU take 19. A load of 64 charcoal or coal
  lasts some six hours, and so does a full tank of water. Bring both along with the first visit.
- **The ore must leave at once,** because the miner stops while anything lies in its two output slots. It puts nothing out by itself until a button on its screen
  is clicked, which agents have no order for, and a hopper under it would stand where the pipe goes down. So put the LV conveyor as a cover on a free side, with a
  sneaking click, and a chest against that side. The cover gives out from the start and takes none of the miner's power.
- **Mining pipes go in by hand,** up to 64 in the one slot. At bedrock it stops and draws them back; a soft mallet makes it do so sooner. Take the pipes
  out before the machine is moved.
- **One visit an hour or two** brings the ore home and looks after water and fuel. Somebody has to be within five chunks, or it stands still.
- **An MV miner is not worth waiting for.** It digs 33 by 33 at twice the pace, but wants aluminium, an MV sensor with an emerald and MV power, all
  of which come with the end of this route.
- *Auto Mining* pays sixteen mining pipes to who holds the miner, once *You're Gonna Hate This #6* is done, which the sensor does.

## Roofs

**Every electric machine wants a roof.** In rain one that is wet takes fire or blows up, and in a thunderstorm it blows up: the pack
leaves GregTech's `machineRainExplosions`, `machineThunderExplosions` and `machineFireExplosions` on. By the source it is wet
when rain reaches the block over it or the one beside it on any side, so the roof reaches one block past the machine all round.
That goes for turbines, energy hatches and battery buffers too. Steam machines, boilers, coke ovens and bricked blast furnaces hold
no EU and want none.

Any block does that stops rain. Take cobblestone, because wood burns, and a fire beside a machine blows it up as well. The route
counts 206: 15 each for the first turbine, wiremill and bender, 21 at the first ten boilers, 56 over the workshop, 49 over the EBF
and 35 over the MV machines, posts not counted. **The muffler hatch of the EBF must have air above it,** so leave a block free there.

## Choices

- **Aluminium comes from cryolite.** Alumina with carbon wants 2,054 K, more than cupronickel coils reach. Ten alumina
  with five cryolite dust want 963 K and give four. The alumina is electrolyzed from brick dust, 34 a run.
- **Coils take mica foil, not wool.** The wool of sixteen coils takes over an hour and a half in an alloy smelter.
  It is the way out if no mica turns up: 12 wool and two tin a coil in place of 8 foil and one.
- **A distillery makes the lubricant.** A brewery wants a blaze rod, and there is none on Peaceful.
- **The Twilight portal takes a Twilight Crystal,** a diamond and four LV circuits in the assembler. A bare diamond
  does nothing in this pack. A throw can miss, so look whether the portal opened. Take a second crystal for the way home.
- **To go through the portal, aim at the middle of one of its cells** and stop walking on arrival. The body must sink into
  it: an agent of the lab that stood on the rim was not taken back.
- **Glass is melted in the smeltery, tin is not.** An assembler takes the smeltery's `glass.molten`, but none of
  `tin.molten`, which is what the smeltery makes of tin. The coils want GregTech's `molten.tin`, so the
  route has a fluid extractor for the 16 ingots.
- **No bucket or cell empties into a machine.** In the lab neither using one on the assembler nor putting it in its slots
  did anything, and by the source no basic machine but a canner does it, for taking a fluid out either. A player can click
  the tank on the machine's screen with a bucket, which the agents have no order for. So a seared tank with
  a faucet stands over the second assembler for glue and glass, and another over the distillery for creosote: a bucket
  or cell is used on the tank, then a click on the faucet lets it run. The centrifuge pushes its glue by a pump on its
  top into a seared tank on that, where two cells take it. The fluid extractor stands beside the second assembler and
  pumps the tin straight into it. All of this has been seen to work.
- **The second assembler takes its fluids in this order:** tin for the coils, lubricant for the energy hatches, glue for
  the buses and boards, glass for the diodes. It holds one fluid at a time. Melt just
  the sixteen tin that the coils want, because what is left over keeps the lubricant out. The lubricant waits in the
  distillery: two sneaking clicks with a screwdriver set its pump to give only while the distillery is turned off, and one
  click on the distillery with a soft mallet turns it off when the coils are done. Two cells of glue
  leave 272 L over, which goes when the assembler is taken up with a wrench.
- **The gallium for the diodes comes from electrolyzed sphalerite,** in an LV electrolyzer. It came 9 times in 64 runs, so
  22 sphalerite dust is the average to count on, and 60 give one about 19 times in 20.
- **Sphalerite lies in the Nether's sulfur veins and nowhere else within reach,** by GregTech 5.09.54.265, the pack's own version; its config changes
  no vein. The fluorspar and galena veins that hold it are for other planets.
- **Zinc gravel gives gallium too, without the Nether.** Macerate it (two crushed zinc a block), wash the crushed ore in a cauldron, macerate it
  again and put the purified dust into the LV centrifuge: one gallium in nine tries, so 13 blocks give one about 19 times in 20. The quests *Gardener*
  and *The Right Tool for the Job* give 2 and 4 blocks to each who claims. Read in the recipe list and the quest files, not tried; the
  scheduler does not know of it.

## Gypsum and calcite, the tight ones

The whole way takes 1,440 raw of each with a hammer, or half with a macerator, and 1,320 of that is for blast furnaces 3 to 24, 120 a pair.
The blocks in a vein are reckoned from GregTech's rules in solid rock, not counted in the game.

| Ore | Where | One vein spot in | Blocks in one |
|---|---|---|---|
| Gypsum | mineral sand vein, overworld y 50-60 | 19 | 230 |
| Calcite | lapis vein, overworld y 20-50 | 38 | 220 |
| Calcite block, two dust each in a forge hammer | shell of an amethyst geode, y 5-46 | up to one chunk in 53 | 300 to 700 |
| Mica | kyanite vein, overworld y 20-40 | 76 | 580 |

A vein spot is 48 by 48 blocks. So hammered ore would take six or seven veins of each, and lapis veins are the rarer.
**One geode is worth more calcite than all of the route wants,** so scouts who see tuff, calcite or amethyst should report it at once. **Put up no more blast
furnaces than the gypsum and calcite found will build,** 120 dust of each a pair, and grind both in a macerator once one is free:
with 32 agents twelve furnaces take about a quarter longer than twenty-four, eight two thirds longer (table above).
- **The EBF has four energy hatches,** nine heat proof casings and no input hatch, so it cannot make steel with oxygen
  until one hatch gives way.

## Quests that help

*EBF Time* gives two duct tapes, a loot bag and 75 Technician coins to each who claims, and by Richie's decision that is
only Richie and one agent. One tape does the whole maintenance hatch, where the tools include a soldering iron, and that
wants a battery. By the quest file it wants to see the controller, the maintenance hatch, the muffler, two energy hatches
and the sixteen coils, and takes none of them. So whoever claims holds these **before they are placed.** The 128
cupronickel wires, the casings and the buses in it are optional. An assembler of LV cannot make duct tape.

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
| Fluids an assembler takes | poured in by the lab: `molten.tin`, `molten.glass` and `glass.molten`, but no `tin.molten`, the smeltery's tin |
| Bucket on an assembler | nothing goes in, neither by using it on the machine nor in its slots |
| Seared tank and faucet | a bucket of water or of `glass.molten` empties into the tank; at a click the faucet pours into a distillery and an assembler |
| Empty cell | takes 1,000 L of refined glue, water or creosote, and 144 L of `molten.tin`; no `tin.molten` |
| Pumps on extractor and distillery | they bring tin and lubricant into the assembler; the distillery's waits until the distillery is turned off |
| `base_mv` as a whole | ran: 4 aluminium, 20 alumina and 16 plates |
| Molten tin | a basic fluid extractor gives 144 L an ingot, 24 ticks at 30 EU |
| Lubricant | ran: 25 creosote to 8 in a basic distillery with circuit 24 |
| Energy hatch and buses | recipe book: 2,000 L of lubricant for a hatch, 720 L of refined glue for a bus |
| Gallium | ran: 64 runs of a basic electrolyzer on 2 sphalerite dust gave 9; 200 ticks at 30 EU |
| Centrifuge's pump | brings 100 L of refined glue up into the tank on it |
| Glass for the diodes | 1,000 L of `glass.molten` ran from the tank by the faucet into the assembler |
| The `workshop` module | passed all seven tests |
| Coil and its mica foil | recipe book: as counted here, all four steps |
| Resin in the centrifuge | recipe book: 3 raw rubber and 100 L of refined glue, 300 ticks at 5 EU |
| Gallium arsenide and diodes | recipe book: 1 gallium and 1 arsenic, 1,200 ticks at 120 EU; a small pile, 4 fine copper wire and 1,000 L `glass.molten` give 2 diodes |
| High pressure boiler | measured: a coal lasts about 950 ticks while it heats, and about 3,300 at full heat |
| Pick levels | mined, on the stone form of each ore: garnierite 3; gold and silver 2; cryolite, mica, asbestos, sphalerite and lapis 1. Realgar 1 is from GregTech's table |
| Hammer and cauldron | a raw ore gives one impure dust, raw cryolite four; eight become clean for one level of water. Of six throws two came back unwashed and worked the second time |
| Twilight portal | 2 by 2 water in grass with twelve flowers. A diamond did nothing, twice; the crystal opens it, though one throw missed. Agents went in and came back by the order `walk`; `through` does not know this portal |
| Heat proof casings | `gt.blockframes@302` is the invar frame box, which they take; steel would be @305 |

## Still to check

1. *EBF Time*, claimed in the game, pays the two duct tapes, and does not ask for the optional parts.
2. Realgar: its pick level, and by hammer and cauldron.
