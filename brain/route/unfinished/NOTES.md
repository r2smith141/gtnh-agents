# The first LV goals cut small: unfinished, as of 2026-12-25, 09:05 UTC

`UNFINISHED-first-goals.patch` goes on start-2 at 63d97d7 with `0003-no-gravel-by-hammer.patch` on top. Not to be merged yet.
`tests/route.py` still fails, on seven totals in README.md; the scheduler tests have not been run on it.

## What is in it
- Order of goals: `first_hammer`, `cauldron`, `first_tools` (file, saw, wrench, screwdriver, wire cutter), `more_tools` in place of `iron_tools`;
  `smeltery` and `casting_table` right after `stone_kit`; `first_bronze_pick` (one head), then `better_pick` (two more);
  `diamonds` (two), `diamonds_2`; `first_macerator` after `alloy_smelter`, `cauldron` and `diamonds`; `stone_dust` after it alone.
- Clay bucket recipes for grout, seared bricks and brick blocks (pack source).
- Scheduler: the last flint is not kept for grinding while the mortar for it is still to be made. A milestone may have `urgency`.

## Simulated from about where the live run stands
16 agents, no iron tools, copper found late and dug at half the pace, mortars wearing out. Minutes, for three seeds:

| | First macerator | First furnace |
|---|---|---|
| start-2 with the hammer recipe out | 153, 183, 162 (both macerators) | 180, 211, 194 |
| This patch, three boilers first | 139, 136, 134 | 173, 179, 178 |
| The same, macerator urgent | 104, 109, 110 | 187, 187, 186 |
| Macerator urgent, one boiler first | 102, 114, 104 | 184, 181, 189 |

So the patch as it is brings the first furnace 7 to 32 minutes sooner. Urgency and one boiler bring the macerator sooner still but the
furnace later, for the firebricks then wait. In the runs of start-2 the steam turbine was never reached, in all others it was.

## Left to do
1. One boiler or three: with one, the copper to the first macerator is 94 raw copper in place of 139. Weigh it with copper slower still.
   (`boilers_2_3` after `first_macerator`, as tried.)
2. Whether what is already made by hand counts, and the change-over of the running session (drop the goals not done, then post again).
3. A test for the flint and mortar stall; the scheduler tests; the totals and the order of work in README.md, and MV.md's totals.
4. The same on `claude/project-thread-ueqw3s`, whose lv.json has the MV work.
5. After that: MV base and furnace pairs on the south shore (`mv_ground_chunks.csv` from f4154805, places.json, MV.md, tests); MV.md line 141,
   the three steam lines must not meet: lots one and two each to the furnace, lot three alone to the MV turbine, 2200 ticks at a time and 3700 of rest;
   check whether these pauses cost time.
