# UNFINISHED: the order of work on the way to MV (stopped 2026-12-25, 09:00 UTC)

Not for merging. `experiment-k2.diff` applies to 05f5916 (claude/project-thread-ueqw3s) and is steered by environment variables:
it shows what helps and is no finished code. Scheduler tests were run on its first part (cutting a share into bits) and not on
the part with `JIT` and `DM`. Nothing here was tried in the game.

`whole.py REPO AGENTS SEED OUT start|steam_turbine` plays the way in the simulation (made from the route thread's script in
/mnt/project-files/next-build/way-to-mv; it reads nbbase.json and nbnew.json from there, by the paths at its top).

Minutes till the first bricked blast furnace, the LV turbine, the assembler, the electric blast furnace and the last MV machine:

| Code | mv.json put up | Agents, seed | Furnace | Turbine | Assembler | EBF | MV |
|---|---|---|---|---|---|---|---|
| as it was | when the turbine stands | 16, 0 | 196 | 280 | 811 | 993 | 1026 |
| as it was | when the turbine stands | 16, 1 | 221 | 342 | 843 | 1010 | 1043 |
| as it was | when the turbine stands | 32, 0 | 154 | 236 | 508 | 697 | 730 |
| as it was | when the turbine stands | 32, 1 | 164 | 282 | 543 | 701 | 733 |
| as it was | at the start | 16, 0 | 437 | 602 | 698 | 855 | 888 |
| as it was | at the start | 16, 1 | 468 | 640 | 707 | 889 | 922 |
| as it was | at the start | 32, 0 | 287 | 357 | 430 | 594 | 627 |
| as it was | at the start | 32, 1 | 290 | 362 | 428 | 610 | 643 |
| bits only (p2) | at the start | 32, 0 | 217 | 317 | 382 | 568 | 602 |
| bits only (p2) | at the start | 32, 1 | 239 | 350 | 415 | 590 | 624 |
| less the time till the goals before are over, no bits (JIT=E1) | at the start | 32, 0 | 209 | 273 | 378 | 571 | 604 |
| the same | at the start | 32, 1 | 221 | 325 | 402 | 592 | 626 |
| bits, and that (JIT=E1) | at the start | 32, 0 | 198 | 265 | 368 | 558 | **594** |
| bits, and twice that (JIT=E2) | at the start | 32, 0 | 181 | 264 | 364 | 558 | 600 |
| bits, that, and more hands to a pressing step (DM=n4) | at the start | 32, 0 | 183 | 278 | 373 | 564 | 598 |

Single runs. Differences of ten to fifteen minutes are likely within the noise. **No new order has been run with 16 agents yet.**

## Found

- Most of the gain comes from putting all of mv.json up at the start. Hands are idle in hours 3 and 4 because only two of its
  stocks are on the board until the turbine stands. In the old order that puts the turbine off by 1 h 20 to 5 h.
- The bits: coal for a machine that is hours at it is wanted a bit at a time, not all at once.
- The other half: from a step's rank is taken the time till the goals before its own are over.
- A finer reckoning of the same (`tried-p3-no-gain.diff`), and dividing by due dates (JIT=min), gained nothing.
- Nothing comes after `mv_coke`, so its 1,724 coke are made on top of what the steel uses. Leaving it out hardly changed when the MV
  machines stand (615 for 627, 621 for 643, old order, at the start).
- `lubricant`: the scheduler does not plan liquids. Somebody has to `release` that goal. `whole.py` now does so 55 minutes after
  the distillery and the ovens stand.

## Left

1. Write the best order properly (no environment variables), with tests, from next-build's tip.
2. Compare 16 and 32 agents, two seeds or more, both for mv.json at the start and at the turbine.
3. Bring the requests per round down: with the new order 18.5 to 18.8 (32 agents, at the start), over the 17.3 to 17.8 of the old one. They must not go up.
4. From the code only: steps that take a liquid, such as the energy hatches, are begun while the goal for that liquid is still open. Hold them.
5. Then propose a new line for brain/teams/director.md on when mv.json goes up, and tell the route thread about `mv_coke`.
