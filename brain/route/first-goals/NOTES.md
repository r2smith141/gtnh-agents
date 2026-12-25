# The first LV goals cut small (2026-12-25)

`0004-first-goals-small.patch` goes on start-2 at 11d76b8 (`git am`). It touches the route, the scheduler and tests; no Java.
Tested: tests/route.py, all 163 scheduler tests, tests/progress_test.py, tests/modules.py. Simulated only; not run in the game.

16 agents, from about where the live run stood on the morning of 25 December, three seeds, minutes to the first blast furnace:
start-2 as it is 233, 228, 221; with this patch 185, 194, 184. A simulation on guessed finding and digging times.

## Into the live board
The general steps are in brain/route/README.md, "A route changed in the middle of a session". For this world (job numbers from the
notes of 21:15 UTC; read the board again first, as it has moved since):

1. Take the patched files. Let jobs under way end, then stop the scheduler's `run`.
2. Keep the hold on the 11 iron ingots for now.
3. `drop` each goal of lv.json that is not done. By the notes these are j44 iron_tools (blocked, not done), j62 smeltery, j63 casting table,
   j49 better_pick, j51 diamonds, j52 alloy smelter, j56 ore line, j2275 gypsum and calcite, and whatever else of the file is still open
   (j67 among them, if it is one). Do not `release` them: that calls them done and opens what comes after.
   Leave alone the goals that are done, and goals from other files or put up by hand.
4. For each machine that really stands: `machine smeltery --at X Y Z`, `machine "casting table" --at X Y Z`, and the same for a cauldron.
   Not before it is built.
5. `route brain/route/lv.json --post`, then dry-digging.json again, as the director noted.
6. A hammer made by hand counts for `first_hammer` when it lies in a chest. `release` first_bronze_pick only if its pickaxe head is on a pickaxe.
   Nothing else is to be released. Tools are laid by: their goals are done as soon as all are there.
7. Drop the hold on the ingots, look at the board, start `run`.

A goal dropped while an agent was just making its last piece can leave one piece more than wanted. In simulated change-overs with this
patch at 45, 90, 130 and 170 minutes (one run each) a second cauldron came of it once, at 45, and two boilers more once, at 130; everything
else was made once. So let the jobs under way for a goal end before it is dropped. The second blast furnace came after 223 to 240 minutes, against 242
with the old file throughout: the sooner the change, the more it can help the first furnace, and a late one gains little.

## Known
- Tools that lie by can be used up by crafts, also the first hammer. The scheduler does not count what a tool costs that wears out.
