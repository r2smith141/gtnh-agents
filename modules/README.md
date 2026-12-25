# Building modules

A module is a small build with known ways in and out: a puzzle solved once, tried in the lab, and then put down as one
piece. A base is modules on lots with lines between their ports, so most of building is joining ports of one type.

All but `blast_furnace_outpost`, `electric_blast_furnace_mv`, `mv_power`, `base_mv_power`, `base_mv_spread`, `large_bronze_boiler`, `water_works`, `electric_blast_furnace_hv`, `alloy_line`, `chip_line`, `plastic_line` and `base_hv` have passed their tests in the lab on the full pack, and say `status: passed`. A new or changed one says
`untested` until its lamps are all green. The figures are read from the source of
GTNH 2.9.0's own mod versions, and `facts.yaml` names the file for each.

The roofs over powered machines came after those tests. **No module has been in the lab with its roof on, nor in the rain.**
Four have a test for it, `in_the_rain`: `lv_machines`, `lv_power`, `workshop` and `electric_blast_furnace_steam`.

| Module | Size (x, y, z) | What it does |
|---|---|---|
| `boiler_steam` | 4 x 2 x 5 | 3 small coal boilers, 18 L of steam a tick, with an alloy smelter, a forge hammer and an extractor |
| `steam_works` | 6 x 2 x 7 | 10 small coal boilers, 60 L of steam a tick, with 2 alloy smelters, 3 compressors and a coal chest: both smelters run without a stop while the compressors rest |
| `twin_blast_furnace` | 5 x 5 x 4 | 2 Bricked Blast Furnaces with a wall in common: 52 firebricks for 64, 20 steel an hour with coal, 30 with coke |
| `blast_furnace_outpost` | 7 x 5 x 6 | the same pair standing alone, for its smoke: a chest each for iron, fuel and steel, torches and a yard. One visit every four hours |
| `brickworks` | 4 x 4 x 4 | 3 small coal boilers, and 3 lanes of compressor and furnace: fireclay dust to firebricks, 360 in about 21 minutes |
| `storage` | 7 x 4 x 3 | 10 drawers for 20 kinds, filled by a pipe that sorts, and a chest for the rest |
| `ore_line` | 5 x 4 x 5 | 2 lanes of macerator and furnace: 180 raw copper ore an hour to 400 ingots' worth of nuggets, where a furnace makes 180; or cobblestone to stone dust |
| `base` | one chunk | boilers, storage, ore line and blast furnaces, the boilers feeding the ore line |
| `coke_ovens` | 7 x 3 x 4 | 3 coke ovens on shared walls: 57 bricks for 75, 120 coke an hour |
| `lv_power` | 5 x 3 x 5 | 10 high pressure coal boilers, 2 steam turbines and a battery buffer: 64 EU a tick, and 4 amps at most |
| `lv_machines` | 5 x 3 x 3 | electrolyzer, fluid extractor, wiremill, bender and assembler on one cable |
| `electric_blast_furnace` | 5 x 5 x 5 | an Electric Blast Furnace with cupronickel coils and a battery buffer on each of its 3 energy hatches |
| `electric_blast_furnace_steam` | 5 x 5 x 5 | the same furnace without cable or batteries: 4 turbines with their fronts on 4 energy hatches, no input hatch |
| `steam_boilers` | 6 x 2 x 5 | 10 high pressure coal boilers, 150 L of steam a tick, for turbines that stand elsewhere |
| `lv_power_direct` | 6 x 3 x 5 | the same with two turbines on the pipe and no battery: 64 EU a tick, or its steam for others |
| `lv_power_split` | 5 x 3 x 5 | `lv_power` without its battery, each turbine on a line of its own: 32 EU a tick on each, so batteries on one never starve the other |
| `base_furnace` | one chunk | the furnace on steam, `steam_boilers`, `lv_power_direct` and `lv_machines` |
| `base_lv` | one chunk | `lv_power_split`, `lv_machines`, the furnace with batteries and the coke ovens. Half the power goes to the furnace |
| `workshop` | 7 x 3 x 5 | the 14 LV machines of the way to MV on one cable; pumps and faucets bring rubber, tin, lubricant and the rest into them |
| `storage_wall`, `storage_parts` | 8 x 5 x 3 | 18 drawers for 36 kinds each, one for raw materials and one for parts, sorted as `storage` is |
| `base_mv` | two chunks | 30 boilers on one steam line, so that furnace and workshop run together, and the two walls. One lot is free |
| `electric_blast_furnace_mv` | 6 x 5 x 5 | the electric furnace on one MV turbine, with hatches for gas in and out and an electrolyzer that pumps its oxygen: a steel in 5 s of cast iron dust |
| `large_bronze_boiler` | 5 x 7 x 4 | 960 L of steam a tick for the smoke of seven high pressure boilers. It must never burn without water |
| `water_works` | 7 x 4 x 6 | a steam pump and a wooden tank of 400 buckets: water for two large boilers with no hand in it |
| `electric_blast_furnace_hv` | 6 x 5 x 7 | the electric furnace on four MV turbines, for recipes of 480 EU: stainless steel and kanthal |
| `alloy_line` | 3 x 2 x 5 | an MV electrolyzer, mixer and chemical bath on one turbine: chrome from ruby, the dusts of stainless steel and kanthal, coolant, and kanthal cooled |
| `chip_line` | 6 x 2 x 5 | wafers to chips to the circuits of HV: laser engraver, cutting machine and assembler of MV, and an LV circuit assembler with its own solder |
| `plastic_line` | 5 x 2 x 5 | polyethylene from saplings: a Forestry fermenter, a distillery and two chemical reactors. It needs no pyrolyse oven, which costs about 500 steel |
| `mv_power` | 3 x 2 x 5 | the first MV power: a steam turbine of 128 EU a tick, an electrolyzer that takes alumina out of clay, and an extruder |
| `base_mv_power` | two chunks | `base_mv` with `mv_power` on its free lot. The furnace and the MV machines take turns |
| `base_mv_spread` | about 32 x 30 | the same work as `base_mv_power` in clean air: each ten boilers and the furnace in a chunk of its own, on three steam lines that never meet. Build this one and not `base_mv` |
| `base_hv` | two chunks | `electric_blast_furnace_hv` in one, two large boilers, the water works and `alloy_line` in the other. It stays clear of smog for five hours at full work. `chip_line` and `plastic_line` stand by the furnace and work while it rests. One lot is free |

    modules/modules.py                    check everything against the rules (needs PyYAML)
    modules/modules.py show ore_line      its orders and its materials
    modules/modules.py write              write lab/*.json again after a change
    tests/pipes.py                        the steam of a base with long lines, pipe by pipe
    tests/modules.py                      the checks, and that each kind of mistake is caught
    tests/modules.py 25620 boiler_steam   build it in the lab of a running server and run its tests

`lab/*.json` holds what the lab is sent, with exact ids and the plot's cells: `do` is a list for `lab_do`, and each of
`tests` has the `ticks`, `steps` and `expect` of a `lab_test`. A test with a `first` begins with that one: its steps are done
once, and `tests/modules.py` looks every 200 ticks whether what it expects is so. Only then, on the same plot and without a
reset, does the test itself run. So a furnace is loaded when its batteries are ready and not at a guessed tick. The `ticks` of
`first` are the longest it waits.

## Building one for real

    modules/build.py plan boiler_steam --at 100 64 200 --south east     the jobs, told and not posted; asks no server
    modules/build.py post boiler_steam --at 100 64 200 --south east --port 25630     the materials, the jobs, and a look at the end
    modules/build.py check boiler_steam --at 100 64 200 --south east --port 25630    only the look
    tests/assemble.py [module ...]                                      builds in a made-up world, without a server
    tests/assemble.py -n 20 [module ...]                                the same many times: who meets whom is chance
    tests/orders.py [module ...]                                        the jobs in orders of chance: no blocks close a builder in
    tests/assemble_live.py 25630 C:/GTNH/lab-server boiler_steam 6      builds one on a running server, with 6 agents

`--at` is the north-west corner of the lot on the floor (the lowest x and z, and the y of the lowest blocks), and `--south`
the way its south side, the one with the ports, is to look. It needs level ground, and room for a
body all round. Agents must have seen the whole lot, the air in it too, or it is refused, with `--anyway` as well. So is
ground that is not known to be firm: quicksand (`BiomesOPlenty:mud`), water, or a block that `build.py` has not on its list;
for that last, look yourself and say `--anyway`. `--port` is the server's control port: none is guessed. The scheduler (`python -m scheduler run`), the runner (`scripts/run.py serve`) and `scheduler base` have to
be there. If a goal holds the materials already (a milestone, `want --keep`), say so with `--held ID`: it is released as
the jobs are posted, or everything would be made twice.

`post` puts up a goal for the materials, which the scheduler has made, then jobs for the routine `assemble`, several at a
time, and last one for `look_over`. Nobody need release anything. **Give the same `post` again and it goes by the last
look**: only what that found missing or wrong is posted. If the look has not been taken yet, it posts that first. A job that
is blocked stops the rest: read its note, `retry` or `drop` it, then `post` again.

What agents may not do is left and told: they take up nothing that stands (but for one who is walled in with no other way
out: a casing that `assemble` itself put down there, which goes back after; the job then tells it as "broke"), so a wrong block, or a chest that looks the
wrong way, is for a person. What is walled in is judged by what an agent saw of it last. What nobody saw is told as "unseen".

It is cut into jobs for as many agents as there are (`--hands N` for fewer), in the way that is over soonest by the times
of the first real build. `plan` says how long. Small modules keep only a few busy: most of their blocks wait for the one before.
Building several modules at once, or a whole base, is what gives sixteen agents something to do.

To find a fault more easily, build a base lot by lot: `--only NW lines`. That is slower.

How it is worked out: from the whole module backwards, always taking away a block that a body could have put there last,
from a stand it can walk to and back from. A machine turns its front to whoever places it. A pipe takes hold of what it is
put against, so most joints come of themselves and the rest take a wrench (cables: a wire cutter). The mod's `use` needs
`toward` for that; without it the job stops and says so. A block that comes with a `side` (a faucet) is put against that
face of its neighbour and no other, so after it.

`tests/assemble_live.py` drops every open job on the board of the server it is given. It refuses the played game (its
ports, 25660 and its fellows, and its folder), the mod's own port 25620, and any server that is not the one in the folder named.

## What the source says that shapes them

- **Boilers and blast furnaces are served by hand only.** The pack turns boiler automation off, and a Bricked Blast
  Furnace takes and gives nothing by any side. No hopper or pipe helps, so a body has to call. Their ports say `by: hand`.
- **A call is seldom needed.** A full boiler has water for almost 6 hours, and a stack of coal lasts it longer.
- **Steam is scarcer than machines.** A small boiler makes 6 L a tick. An alloy smelter uses 30 while it works, a furnace
  8, a macerator 4.
- **A steam machine that runs short starts its recipe over**, and the steam it burnt is lost. It begins at 1000 L whether
  or not that is enough. So steam first, then the load: `tend` says how much.
- **A steam machine takes what it cannot use**, and is stopped up by it, until a screwdriver turns its filter on: used on its front while sneaking.
- **A furnace burns its fuel while it waits.** Where things come to it slowly, fuel it last.
- **A vent must stay free**, or the machine stops after one recipe.
- **Hot and dry, then watered, a boiler explodes.**
- **A tin cable takes a volt of the 32 from each amp for every block.** The great users stand nearest the turbines.
- **128 volts blow up what is made for 32.** No cable of `mv_power` ever meets a tin one, and it has no port for power.
- **An electric blast furnace draws more than its line brings**, so it works in bursts from batteries that touch its energy
  hatches. Short of power in the middle of a recipe it loses the recipe and turns itself off.
- **It must be whole and in repair 5 seconds after its controller is placed**, or it turns itself off and wants a soft
  mallet. So the controller goes in last, and what `finish` says comes straight after.
- **Smoke gathers by the chunk, and hurts.** The pack has GregTech's pollution on. Over 550,000 in a chunk everybody there
  is slow, weak and mines slowly, over 750,000 poisoned and blind too, and over a million its plants die. A Bricked Blast
  Furnace gives 200 a second, the electric one 400, a high pressure boiler 30, a small boiler and a burning furnace 20.
  `modules/modules.py` tells what each module and each chunk of a base gives. A lone chunk stays clear up to about 520.
  **So blast furnaces past the first pair are each a `blast_furnace_outpost`**, by the rule on its page (`site`): one pair in
  a chunk, three chunks (48 blocks) to the next, four or five chunks from the base. Then twelve of them stay clear for six
  hours. Four pairs in each chunk bring smog within half an hour, and poison after it. This is a simulation of the source's
  own rule, and was not measured in the game. `modules/modules.py sites X Z [wide]` lists the chunks that keep the rule
  round a base whose north-west corner is at X Z, with 2 for a base of two chunks. It knows nothing of the ground there, nor of
  other smoke outside those chunks. For the route to MV the places of outposts, first base and `base_mv` are all in
  `brain/route/places.json`, so ask `brain/route/smog.py --first X Z` there. Five is for a view-distance of 6 (`within`: the setting less one).
- **Rain burns and bursts what holds power.** The pack has GregTech's rain, thunder and fire explosions on. In a land where it
  rains, about every 50 seconds of rain each turbine, battery buffer, energy hatch and electric machine that the rain reaches
  bursts one time in ten and sets fire about itself otherwise, and fire beside it may burst it as well. It need not be at work,
  nor hold any power. The rain reaches it by its top, unless a block is somewhere above it, and by each of its four sides,
  unless in the column beside it there is a block no lower than itself. Any block that stops a body counts, at any height:
  glass, pipes, cables and machines too. A torch does not. (`BaseMetaTileEntity.isRainExposed`; a GregTech cover on that side does as well.)
  So a block straight on top is not enough. Cables, pipes, boilers and steam machines have nothing to fear.
- **A battery buffer gives an amp for each battery in it**, and without any does nothing.

## The format

`x` goes east, `y` up and `z` south, from the module's north-west corner on the floor.

| Key | |
|---|---|
| `size` | the whole of it, with the room a body needs to stand and work |
| `legend` | what each letter is: a kind from `facts.yaml` (`is`), its `facing`, a steam machine's `vent`, the side an electric one `gives` by, where a hopper points (`to`), what a pipe `joins` |
| `layers` | maps seen from above, the floor first, north on top; `.` is air |
| `ports` | `type` (steam, item, fluid, power), `way` (in, out, both), the cells (`at`, `to`), the `face`, who serves it (`by`: pipe, hopper, hand), `rate` in L a tick for steam and in EU for power |
| `keep_clear` | cells where nothing may stand, and why |
| `roof` | what the roof `is` of and its height (`at`). Every module with powered machines needs one, or `modules.py` refuses it |
| `runs` | which recipe runs where and how much of the time: the steam rates are reckoned from it |
| `setup` | what is put in, or used on a machine, once when it is built |
| `finish` | what is used on it straight after the last block, which a saved build does not keep |
| `steps` | how an agent does by hand what `setup` says, where the way of doing it matters |
| `overflow` | the store that is to be reached last |
| `tend` | what whoever works it has to know |
| `tests` | lab tests with the module's own cells; a fault is a test too |

A multiblock whose controller says `layout` in `facts.yaml` is set in the lab by the mod's own plan, with its hatches put in
after. Its first test, `as_drawn`, then holds that against the map, which is what agents build from.

Pipes and cables hold to their own kind and to what they `join`, and to nothing else. The orders say so for each pipe.

Nobody draws a roof: `modules.py` reckons the cells where rain would come in, and the few more that hold these up. It lies at
height 2, so that a body walks and works under it, and is open at the sides for light. It may reach one cell out of the module.
In a base a line or a neighbour that keeps the rain off as well takes its place.
**Where `build.py` builds, the roof goes up with the rest. By hand, put it up before the first power comes, best before the machines.**

## Lots

A chunk is four lots of 8 by 7 and a corridor two wide between them (z 7 and 8). Lots north of it take a module as
drawn. Lots south of it take the module turned half about. So a module's south side is always to the corridor and its
north side to the way round the outside, where bodies walk. The chunk to the east
has the same lots with a 2 to their names, and the corridor and its lines go on into it.

A line runs along the corridor at its type's own height, and a port for a pipe is on the south side at that height:
steam 0, items 1, power 2, other fluids 3. Joining two ports is then a straight pipe from each to the corridor and one
between them, which `base.yaml` asks for with one line under `joins`.
A steam port and its line may also have `high: true` and go at the items' height, where four lines pass one another as in
`base_hv`. `all` on several ports is what they give together. `turns` names the ports that draw on a line only while all
the rest of it stands still, one at a time.

### Lots apart from each other

`base_mv_spread` has `lines` in place of `joins`. Its `lots` say where each stands (`at`: x and z of its north-west corner, in
blocks from that of the middle chunk; `about` turns it so that its ports look north), and each line goes straight out of its
port to a `row` (z), along it, and straight to the other port. So move a lot by its two numbers and the line grows with it.
`modules.py` tells the smoke of each chunk, and `tests/pipes.py` reckons whether the steam still comes: run both after a move.
`lab` has the places for the lab, whose plot is 32 by 32. `--only FIRST SHOP` builds two of its lots with the lines that are theirs.
`--at` is, as ever, the lowest corner of the whole, roofs too. With `--south south` that is 9 blocks west and 8 north of the middle chunk's corner, as
it is drawn now. Keep that corner on a chunk's own, or the smoke is not where it was reckoned. Another way round, reckon it anew.

**Steam in long lines.** A GregTech pipe loses nothing. It looks every 5 ticks and hands steam on every second time, so a block
takes half a second. It also hands steam back when nothing came from that side since, so a line does not simply carry what its
pipe says. By `tests/pipes.py`, which does it pipe by pipe as `MTEFluidPipe.java` has it, a line of 40 blocks with one source and one
user carries 150 L a tick. Three such lines joined left half of the furnace dry in most runs, with steam to spare.
None of this was measured in the game.

## Adding one

Write `modules/<name>.yaml`, run `modules/modules.py` until it has nothing to say, then `write`, then the lab. A block
that no module has used yet goes into `facts.yaml` first, with where its figures were read. Give each module a test of what
it is for and one of each fault that could cost a base something.
