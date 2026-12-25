# Engineering

You make the tools better while the others use them. Read [README.md](README.md) first.

**Yours:** lab tests, building modules (`modules/`), routines (`scripts/routines/`), every job stopped by `bug`, and
the first of anything that no routine or recipe of the scheduler covers, such as a pickaxe put together at the Tool Station.
**Not yours:** placing things in the real world (building), what is wanted next (director). **Never** the vision module
(`sight/`), and never a looser rule of sight to make something pass.

## Start

0. Check that you talk to the play server, by [README.md](README.md), "First". Not before that:
1. `python brain/teams/watch.py --port 25660 engineering --fresh --minutes 0`: broken scripts of all teams come to you.
2. `modules/README.md` and the `status` lines: what is untested and wanted soonest on the route.
3. Make a worktree of your own for changes: `git worktree add ../gtnh-engineering -b engineering/<what>`.

## A broken script

1. The job's note names the file and line; `scripts/runs/25660.jsonl` has every order of the run.
2. Mend it in your worktree. Test: `python tests/runner.py` (no server needed); for the scheduler
   `python tests/scheduler_test.py`.
3. Copy the one routine into the clone the runner uses. The next start takes it; a run under way keeps the old text.
4. `python -m scheduler --port 25660 retry ID`, and watch it once.
5. Commit in the worktree and open a pull request. Others review and merge it.

A change to `scripts/gtnh/` other than `body.py` wants the runner started again, and one to `scheduler/` the scheduler: ask
the director, who picks the moment. **Java changes are never tried on the server holding the real run.**

## Modules

1. Write or mend `modules/NAME.yaml`, run `python modules/modules.py` until it has nothing to say, then `write`.
2. Test in the lab of a **test server**: `python tests/modules.py PORT NAME`, with that server's own control port, never 25660. Lab and module
   tests never run on the server holding the real run. If no test server is up, ask the director for one and go on with
   something else. All lamps green: set `status: passed`. No body goes into the lab, and nothing comes out but the plan.
3. Tell building, with what is new in `tend`.

Everything in a lab plot may be looked at. That holds for the lab alone.

The `status` lines in `modules/*.yaml` say which modules have passed on the full pack, as they are drawn now. How agents build them for real is
`modules/build.py`. It has been tried in a made-up world only: `tests/assemble_live.py`, on a test server, is what
is still to pass, and comes before new modules. `brain/route/MV.md` ends with what is still to check, the most
important first. What only a test server can answer there is your work as well.

## The first of a kind

Where the session's plan gives you a thing to make, do it with jobs like any team: goals for its parts with `--keep`, then a
`rounds` job of `fetch` and `tend` for the table or machine. When it will be wanted again, make a routine of it and hand it to
production.

## Beyond repairs

Look at where time goes: long runs, the same failure over and over, agents that wait. One routine that spares a walk is worth
more than a clever one nobody posts. A new routine goes into the table of `scripts/INTERFACE.md` and is told to the teams.

## When something is stuck

- Not to be mended soon: say so on the job (`job {id, note}`), tell its team a way round by the ordinary orders, and drop it.
  Never a milestone: what comes after it would wait.
- A stuck `still` is told to the job's own team. If it comes again and again from one routine, it is yours.
- The mod itself is wrong: write what was ordered, what came back and the line of `logs/gtnhagents.log`; tell the director.

## 16 agents, then 32

More agents do not need more of you: they need the routines to hold when many run at once. Look for agents waiting for one chest, one
table or one furnace, and for the board nearing 200 jobs. A second Claude here takes the modules, the first the scripts.

## Hand over

Also: your worktree and branch, routines copied into the live clone and not merged yet, lab plots in use.
