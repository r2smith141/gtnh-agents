# How a job is given to a routine, and what comes back

For whoever writes the scheduler. Version 1.

- A **routine** is a Python file in `scripts/routines/`: one errand of one body (`gather`, `craft`, `ensure`, ...).
  Changed on disk, the next start uses the new text; nothing restarts.
- A **run** is one start of a routine on one body.
- The **runner** (`python scripts/run.py --port N serve`, which does not start without the port) is one process a server. It holds the bodies, runs all the routines
  side by side, and is the only one that starts them, so several planners and a scheduler can use it at once.
- The **board** (the mod's `job` / `jobs`) stays the one list of jobs.

## A job on the board

    {"id": "j12", "goal": "32 logs at the hut", "status": "open", "team": "production", "data": {...},
     "routine": "gather", "args": {"what": "ore:logWood", "count": 32, "store": [184, 64, 377]}}

| Field of `job` | |
|---|---|
| `routine`, `args` | which script, and what it takes (20000 characters at most). A job without them is for people and planners |
| `team` | who put it up (32 characters), and hears of it when it is stuck |
| `data` | an object the mod keeps and tells back as it is (2000 characters at most) |
| `expect` | with `id`: the status the job must have now. If it has another, nothing is changed and the answer is `{"ok": false, "kind": "expect", ...}`. Looked at and changed in one step, so of two who go for a job one gets it |

`args` and `data` are not sent to the players' games.

## Starting a run

The runner listens on loopback, on the control port + 2000 (25660 -> 27660), one JSON object a line. The first line
is `{"hello": 1}` (with `"token"` if the server has one). Then `{"id": <any>, "order": <name>, "args": {...}}`,
answered by `{"id": <same>, "answer": {...}}`, in any order; events come between as `{"event": ..., ...}`. The mod's own
line speaks the same on the control port + 1000. In Python, with `scripts/` on the path:

    from gtnh import Line
    runner = await Line.open(27660)
    runner.hear(lambda event: ...)
    r = await runner.order("start", body="Ada", job="j12")
    # {"ok": true, "run": "r7"}       or {"ok": false, "error": "Ada is busy with r5 (craft)", "kind": "busy"}

| Order | Takes | Answers |
|---|---|---|
| `start` | `body`, and `job` (routine and args are read from the board) or `routine` and `args`; `minutes`: give up after (60); `team`: whose it is (the job's, unless given) | `run`, at once |
| `wait` | `run`, `seconds`? | the run (below), when it is over or the time is up |
| `runs` | `body`?, `state`? | `runs`: those going, and the last 200 over |
| `stop` | `run` or `body`, `why`? | the run, `stopped` |
| `bodies` | | `bodies`: each with `free`, its `run`, `pos`, `health`, `food`, `task`, `doing`, `carries`: {id@meta: n}, and `slots`, how many are empty |
| `hear` | `teams`: [names], `""` for what is of no team | from now on this connection gets only the events of those teams; without `teams`: all of them again |
| `routines` | | each routine: what it does, its arguments, and why it does not load if it does not |

A `start` that is refused changes nothing on the board, and its `kind` is `busy` (another body), `expect` (somebody
else has the job), `args` or `bug` (the job is wrong, or the script does not load) or `other`.

## What comes back

A run, as `wait` and `runs` tell it and as the event `run` brings it when it starts and when it is over:

    {"run": "r7", "routine": "gather", "body": "Ada", "job": "j12", "team": "production", "args": {...},
     "state": "failed", "kind": "unseen", "why": "no more ore:logWood has been seen within 96 blocks",
     "lacks": {}, "result": {"got": 20}, "seconds": 212.4}

| State | Means | The scheduler should |
|---|---|---|
| `running` | at it; `doing` says at what in words; `waiting` is there while it waits on purpose (a crop, a furnace) | nothing |
| `done` | what was asked is so; `result` says what came of it | go on |
| `failed` | the world stood in the way; `kind` says how, `why` in words, `result` what was got all the same | re-plan by `kind` |
| `stuck` | `kind` `still`: nothing moved for 90 seconds (place, things carried, what it says it does). `kind` `bug`: the script itself broke | `still`: another try, as a rule by another body, and after three an LLM. `bug`: ask an LLM; do not start it again unchanged |
| `stopped` | somebody called it off | nothing, or start it later |

Who has had nothing to do for 5 seconds and stands within 20 blocks of the store, no deeper than 3 under it, is sent by the runner
to a free spot of his own a few blocks off (`scripts/gtnh/aside.py`); one whom a team has reserved after a minute, one who had an order
from outside a run after five. He counts as free on the way, and a run given him ends the walk.

| `kind` of a failure | Means | Helps |
|---|---|---|
| `missing` | things lacking to go on; `lacks`: {kind in the mod's words: how many} where it is known | jobs for those |
| `unseen` | nobody has seen any (more) of it within reach | a `scout` job |
| `unreachable` | seen, but no way there | another place |
| `tool` | the tool is worn out or too weak | mend it, bring another |
| `full` | no room: in the hands, the chests or the furnaces | a chest, `bring_home` |
| `died` | the body died | nothing: the runner brings it back; its things lie where it fell |
| `hungry` | nothing to eat | food |
| `time` | the time given was up | more time, or another way |
| `busy` | the body was given an order by somebody else | another body |
| `args` | the arguments made no sense | fix the job |
| `other` | none of these; read `why` | an LLM |

The kinds are read off the mod's sentences (`scripts/gtnh/outcome.py`), so a sentence nobody thought of is `other`.

With a `job` given, the runner writes the board itself: `taken` with the body's name at the start, `done` at the end,
`blocked` with "kind: why" as the note when it failed or is stuck, `open` again when stopped. When the runner starts,
jobs that are `taken` and name a routine are opened again: nobody is at them.

Events of the mod are passed on too: `job` {job, status, who} at every change on the board, `died`, `hurt`, `joined`,
`left`, `ask` (a player said something to an agent).

An event is of a team if its run or its job is; `died`, `hurt` and the like are of the team whose run the body is at.
`revived` {name, deaths} tells that a dead body was brought back: the runner does so 5 seconds after a first death, and
waits longer after each more in ten minutes. What it carried lies where it died (`pos` in `died`).

## Food

Before `gather`, `scout`, `harvest`, `build` and `haul` the runner has the body eat if it is hungry, and take up to 8
of any food along if the store (the job's, or the last one named) was seen to hold some and is within 16 blocks, or
48 for the hungry. With none to be had the work
begins all the same. A routine asks for this with `LONG = True`.

## The routines and their arguments

A kind of thing is written as everywhere in the mod (`minecraft:log@1`, `ore:logWood`, `~copper ore`, with `|`).
`store` is a place [x, y, z] with chests about it; `?` marks what may be left out.

| Routine | Arguments | Result |
|---|---|---|
| `ensure` | `items`: {kind: how many to carry}, `store`?, `table`?, `furnaces`?, `gather`? (true), `smelt`? (true), `sources`? {kind: block it comes of}, `scout`? | `held`; failing, `lacks` names the raw things short |
| `gather` | `what` (block), `count`, `want`? (item to count; `IC2:itemHarz@0` out of `IC2:blockRubWood` is tapped, as `tap` does it, and no tree felled), `near`?, `radius`? (64), `scout`? (how far to go looking; 0: not), `store`? (put it there after), `tools`? ([kinds] it takes: fetched from the store if not carried, and brought back), `quiet`? (150: so many seconds at the place without one more, and it is given up as `unreachable`, "nothing new of ...": say more for what breaks slowly), `avoid`? ([[x0, z0, x1, z1], ...] where nothing is gathered, nor within 8 blocks). Gravel, sand and clay only where no water stands on them, whatever 'y' says; whoever is down to 200 of his 300 ticks of breath leaves his work and comes up | `got` (while it runs, too), `gained` |
| `craft` | `what`, `count`, `store`? (take what is lacking, or what it is made of; put the thing made and borrowed tools back), `table`?, `using`?, `keep`?, `parts`? ({kind: how many} in all that it is to be made of, when the store has them) | `made` |
| `smelt` | `what`, `count`, `store`?, `furnaces`? (place), `fuel`?, `leave`?, `without`? ([[x, y, z], ...], furnaces to leave out; one that was found not to burn is left out by itself for ten minutes, or till it is seen alight). A log on top without fuel in the furnace named goes into the store (`cleared`) | `made`, `left_out`, `others_took` (done, but somebody else has them); with `leave`: `loaded`, `ready_in` (seconds, reckoned) |
| `boiler` | `at`, `store`, `machines`: [[x, y, z], ...] that live on its steam, `fuel`? (charcoal), `most`? pieces a visit (4), `minutes`? there is to be steam for (25). One visit to a small coal boiler, for a job with `--every`. Water when it is under 6000 mB, fuel only while a machine wants steam. Hot and dry it gets no water: its fuel is taken out, and the job fails | `water`, `heat`, `put`, `steams_for` (s), `rests` |
| `collect` | `what`, `count`, `from` (furnace or machine), `store`?, `wait`? (120 s) | `got`; `empty` and `gone`, if nothing more is in it: so many another had taken out before |
| `machine` | `at`, `put`: [{what, count, slot?}], `machine`? (a name, for the log), `take`?, `store`?, `leave`?, `wait`?, `steam`? (litres it is to hold before it is loaded with all of it). Without `steam`, one that runs on it is fed as its tank fills, and never more rounds than there is steam for; with `leave` till the last is in. A cauldron too: each stack in `put` is washed with a click on it, and it is filled with a bucket of the store's when it is empty | `made`; with `leave`: `ready_in`, `running`, and of one fed so `done_in`: seconds till all that is in it is done |
| `cast` | `what`, `metal` (the item melted), `count` (how many of it), `mb`, `at` (table or basin), `into`?, `cast`? (laid on it, and put back), `store`?, `smeltery`? (the controller; the nearest seen). Waits as long as it burns; fails at once, as `missing`, with too little lava for all of it; pieces it leaves when the lava runs out are gone on with by the next `cast` | `made` |
| `flint_tools` | `what`? ("pickaxe", "shovel", "hatchet", or several: {"pickaxe": 16, "shovel": 2}), `count`? (of a single `what`; 1), `store`?, `at`? (where the tables stand or are to stand, looked for within 16 blocks; the store unless given), `gather`? | `made`, `tables`; chests full: done all the same, tools put away first, `in_hand`: what found no room; short of raw things: `missing` with all of them in `lacks`, before anything is made |
| `haul` | `take`: [{what, count}], `from`, `to` | `moved` |
| `bring_home` | `store`, `keep`?: [kinds] | `put` |
| `scout` | `what` (one kind or a list), `far`? (512), `heading`?, `pin`?, `least`? (1: with fewer blocks of it in sight he looks on, and tells of the best such place at the end), `avoid`? ([[x0, z0, x1, z1], ...] where he does not go to look) | `found`: {kind: place}, `many`: {kind: how many in sight there}, `looked` |
| `build` | `blocks`: [[x, y, z, kind], ...], or `box` + `kind` + `shape` (walls, floor, hollow, fill); `but`?: cells left open; `store`? | `placed`, `stood`, `left` |
| `assemble` | `steps`: what `modules/build.py` has worked out (facings, joints, tools, covers), `store`, `tools`? | `did`, `had` (done already), `left`, `wrong` (facings that came out otherwise) |
| `look_over` | `site`, `cells`: [{at, is, want?, once?}], `clear`? | `checked`, `missing`, `wrong`, `clear`, `unseen`. It fails unless all is right |
| `tidy` | `near`, `store`? (`near` unless given), `radius`? (32), `crowns`? (3 at most in one go), `most`? (240 s for each, then it is given up for two hours), `high`? (5): takes down the treetops left hanging where trunks were cut, nearest first, and the pillars it stood on. Fetches 16 dirt or cobblestone to climb with; with fewer than 8 nobody goes up | `got`, `hanging`, `cleared`, `given_up`, `left` (logs still up) |
| `harvest` | `at`: [places], `ripe` (block with its meta), `want`, `count`, `store`?, `built`? (true: a field somebody tilled, known to be ours to pick; else it is left and the run fails) | `got` |
| `level_pick` | `store`, `level`? (1), `what`? (stone), `most`? (1000 blocks), `radius`? (32), `bring`? (96), `spare`? (30 uses): uses a Tinkers' pickaxe till it has that harvest level. First stone in sight near the store, as much as `bring`, then one cobblestone put down beside the store and broken again and again. It mends the pickaxe with flint at the Tool Station (`mend`, or else `tend`) and keeps it | `dug`, `level` |
| `stair` | `at`: [x, z] of the middle, or `box`: [x0, z0, x1, z1] (3 wide at least; 9 by 5 about `at` unless given); `bottom`: the height the feet come to; `top`? (the ground at the start), `start`? ([x, z] on the box's edge; its south-west corner), `store`? (needed to mend the pickaxe and to put away what was dug), `old`? ([[x0, y0, z0, x1, y1, z1], ...]: hollows known of, which are no caves), `look`? (4: looks for ore after so many steps), `ore`?, `far`? (24), `spare`? (12 uses), `hard`? (0; 2000: an ore in the way that the pickaxe is too weak for is broken for nothing, if it takes no more than so many ticks), `pocket`? (3: a hollow of so many cells at the most, every side seen and solid, is gone past and told in `pockets`; any other beside the way, in walls, roof or floor, is shut at its mouth with a block and gone past, told in `walled`: [{at, cells, sight}], each hollow once by its first mouth, `sight` the kinds of blocks seen in it but plain rock; not where lava, water or something made, as a chest or a spawner, was seen in it: he stops there, `stopped` with `in_it`: {cells, sight}. 0: every hollow is a cave), `stay`? (true: stopped, but not by lava, water or what cannot be seen, he waits three steps back, `waits`, instead of going home): digs a stair down round the box's edge, one down for each one along, and walks back up it. Given again with the same box, start and `top` it goes on where it ended | `steps` of `of`, `feet`, `top`, `dug`, `level`, `ores`: {name: {seen, at, from}}, `walked_up`, `lost`?, `balks`? (steps he found no way into at first though they lay open, and what was seen there), `stopped`: null, or {why, at, step, feet, shut} at lava, water (also when he runs short of air), a cave or what cannot be broken: the job is done all the same, and the same would come of it again |
| `tunnel` | `way`: [[x, y, z], ...] the corners, all at the height of the feet, the first the last step of the stair; `stairs`: [{`box` or `at`, `start`, `top`}, ...] the stairs down to it from the ground, as they were given to `stair`, `top` always; `store`?, `old`?, `look`?, `ore`?, `far`?, `spare`?, `hard`?, `pocket`?, `stay`? as for `stair` (with `hard` it goes on through ore all over the way) | a level tunnel two high from the foot of a stair, dug by the stair's own code with all its checks, and a look under the floor too; ends with the walk up on foot. Ore in the walls is only listed. `stopped` as for `stair`, and "ore all over the way" |
| `ore` | `at`: [x, y, z] of one ore that has been seen, he being within 24 blocks; `stand`?: the cell of the feet to take it from; `store`?, `spare`? as for `stair` | takes that one with the best pickaxe carried, shuts the hole, and tells `got`: {item: n}. Fails, with the ore left standing, at a pickaxe too weak, lava within 6 blocks, or water, a cave or lava beside it; fails too if nothing came to hand. The way to take a single ore: the mod's own `dig` uses whatever is in hand |
| `vein` | `ores`: [{`ore`: [x, y, z], `stand`: [x, y, z]}, ...], `stand` a cell of the feet in the tunnel or stair, the ore one block to its side (at the head, the feet or one lower) or right over the head; `way` (one cell if there is only a stair) and `stairs` as for `tunnel`, all of it dug; `store`?, `old`?, `ore`?, `far`?, `spare`? as for `stair` | takes just those blocks, each with a pickaxe that gets its drop, and fills every hole; two miners never within three blocks. Tells `taken`, `raw`: {item: n}, `left`: [{at, why}], `lost`? (broken, and nothing came to hand), `ores`: what else was seen, `stopped`: null, or {why, at, feet, shut} at lava, water, a cave or a side nobody can see |
| `more_chests` | `store`, `count`? (1), `radius`? (5): makes chests and puts them up on firm ground beside the store; needs no free slot in it | `at` |
| `tap` | `count`, `near`? (where rubber trees have been seen), `radius`? (48), `store`?, `avoid`?: the treetap, out of the store if need be, once on each wet resin spot from its own side; what falls out is picked up. On foot only, so it breaks nothing at the trees; resin more than three blocks below him is left. Fells nothing, leaves dry spots alone (`gather` fells the trees) | `got`, `tapped` |
| `wild_fibre` | `store`, `string`? (2), `heading`, `far`? (512): looks for ripe wild cotton and flax. Several at once, each its own way, turn back when together they have enough | `enough` |
| `rounds` | `orders`: the mod's own orders one after another, `times`? A `use` by hand `on` the plants of an `area` picks them one by one, and what falls is taken up | `answers` |

`scout` keeps, for all bodies together, where was looked for which kind, so no ground is searched twice. `build` given
again goes on where it ended. `assemble` and `look_over` are posted by `modules/build.py`, not by hand
(modules/README.md, "Building one for real"); what is walled in they judge by what a body saw of it last.

## Trying a scheduler without a server

`python tests/fakemod.py 25700 10` is a stand-in for the mod with three bodies in a toy world, ten times as fast
as the game; then `python scripts/run.py --port 25700 serve`. It knows few orders and nothing of GregTech: what
passes there is not shown to work in the game.

## Rules

- A routine reaches the world only through the mod's orders, so it knows only what the agents have seen. Scripts give
  no commands (`chat` with `/` is refused) and do not spawn bodies.
- One body, one run. An LLM may still give a free body orders over MCP; the runner sees that and answers `busy`.
