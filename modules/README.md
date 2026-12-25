# Building modules

A module is a small build with known ways in and out: a puzzle solved once, tried in the lab, and then put down as one
piece. A base is modules on lots with lines between their ports, so most of building is joining ports of one type.

Those that say `status: passed` have passed all their tests in the lab on the full pack. The others say `untested` until
their lamps are green: `lv_power_split`, `base_lv`, `workshop` and `base_mv`. The figures are read from the source of
GTNH 2.9.0's own mod versions, and `facts.yaml` names the file for each.

| Module | Size (x, y, z) | What it does |
|---|---|---|
| `boiler_steam` | 4 x 2 x 5 | 3 small coal boilers, 18 L of steam a tick, with an alloy smelter, a forge hammer and an extractor |
| `twin_blast_furnace` | 5 x 5 x 4 | 2 Bricked Blast Furnaces with a wall in common: 52 firebricks for 64, 20 steel an hour with coal, 30 with coke |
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
| `workshop` | 7 x 3 x 5 | the 14 LV machines of the way to MV on one cable; pumps bring rubber and lubricant into the assemblers beside |
| `storage_wall`, `storage_parts` | 8 x 5 x 3 | 18 drawers for 36 kinds each, one for raw materials and one for parts, sorted as `storage` is |
| `base_mv` | two chunks | 30 boilers on one steam line, so that furnace and workshop run together, and the two walls. One lot is free |

    modules/modules.py                    check everything against the rules (needs PyYAML)
    modules/modules.py show ore_line      its orders and its materials
    modules/modules.py write              write lab/*.json again after a change
    tests/modules.py                      the checks, and that each kind of mistake is caught
    tests/modules.py 25620 boiler_steam   build it in the lab of a running server and run its tests

`lab/*.json` holds what the lab is sent, with exact ids and the plot's cells: `do` is a list for `lab_do`, and each of
`tests` has the `ticks`, `steps` and `expect` of a `lab_test`. A test with a `first` begins with that one: its steps are done
once, and `tests/modules.py` looks every 200 ticks whether what it expects is so. Only then, on the same plot and without a
reset, does the test itself run. So a furnace is loaded when its batteries are ready and not at a guessed tick. The `ticks` of
`first` are the longest it waits.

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
- **An electric blast furnace draws more than its line brings**, so it works in bursts from batteries that touch its energy
  hatches. Short of power in the middle of a recipe it loses the recipe and turns itself off.
- **It must be whole and in repair 5 seconds after its controller is placed**, or it turns itself off and wants a soft
  mallet. So the controller goes in last, and what `finish` says comes straight after.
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

## Lots

A chunk is four lots of 8 by 7 and a corridor two wide between them (z 7 and 8). Lots north of it take a module as
drawn. Lots south of it take the module turned half about. So a module's south side is always to the corridor and its
north side to the way round the outside, where bodies walk. The chunk to the east
has the same lots with a 2 to their names, and the corridor and its lines go on into it.

A line runs along the corridor at its type's own height, and a port for a pipe is on the south side at that height:
steam 0, items 1, power 2, other fluids 3. Joining two ports is then a straight pipe from each to the corridor and one
between them, which `base.yaml` asks for with one line under `joins`.

## Adding one

Write `modules/<name>.yaml`, run `modules/modules.py` until it has nothing to say, then `write`, then the lab. A block
that no module has used yet goes into `facts.yaml` first, with where its figures were read. Give each module a test of what
it is for and one of each fault that could cost a base something.
