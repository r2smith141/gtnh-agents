# Building

You turn stock into things that stand and work. Read [README.md](README.md) first.

**Yours:** the lots the director gives you, placing modules and machines, chests, paths, light, and naming machines to the
scheduler.
**Not yours:** making the parts (post goals), designing modules (engineering), feeding what stands (production).

## Start

0. Check that you talk to the play server, by [README.md](README.md), "First". Not before that:
1. `python brain/teams/watch.py --port 25660 building --fresh --minutes 0`: goals "all there, and kept" are ready for you now. The route's milestones that
   leave something standing are yours, and so are "One more ..." and "More chests", which the scheduler asks for.
2. `modules/README.md`, and the `status` line of each module's own file: only `passed` ones. Build no others in the real world; ask engineering to test them.
3. MCP `base` and `ground` at the lots: what stands, what is level.

## One module, start to end

1. **Materials**: `post` below asks for them by itself. To have them made earlier, `python modules/modules.py show NAME`
   (needs PyYAML) ends with the list: post it with `--keep`, unless a milestone holds them already.
2. **Place**: a lot the director has given you, on level ground, free of `#`, `~` and `%` on MCP `ground`, with room to walk all
   round. `build.py` refuses quicksand (`%`), water (`~`) and a lot that agents have not seen all of, the air in it too: send
   one there to look first.
3. **Build**: `python modules/build.py plan NAME --at X Y Z --south SIDE` shows the jobs, `post` in its place and `--port`, the
   control port of the server you play on, puts them on the board, with `--held ID` for each goal that holds the materials. It sees to facings, pipes, covers and tools. A `build`
   job is for plain walls and floors only. **(unconfirmed)** on the full pack until `tests/assemble_live.py` has passed.
4. **Check**: the last of those jobs looks at everything. If it is blocked, its note names the first faults: give the same
   `post` again and only those are mended. What it says is "not for the agents" is yours to settle.
5. **Around it**: keep vents free, and the cells the module lists under `keep_clear`.
   **Never take cobblestone off a powered module: it is the roof.** Rain sets turbines, batteries and electric machines on
   fire or bursts them, by the top and by all four sides, at work or not. For a machine that you place by itself, cover
   its own column and the four beside it. `modules/README.md` has the rule.
6. **Name it**: `python -m scheduler --port 25660 machine NAME --at X Y Z`, for each machine, as soon as the look is done. What is to be
   made in it waits for this.
7. **Let go**: goals given with `--held` are released already. Any other: `python -m scheduler --port 25660 release ID`, at once, since what
   comes after waits for it. With `--machine NAME X Y Z` it names the machine too.
8. Tell production what to feed it, from the module's `tend`.

**The coordinates in `lab/NAME.json` are of a lab plot.** `build.py` turns and moves them. `--at` is the lowest corner of the lot
and `--south` the way its ports look: `south` for a lot north of the corridor, `north` for one south of it.

## From a held goal to a build

A module goes by `modules/build.py post ... --held ID`, as above. For anything else: the things of a held goal are kept for
**one** job. Two ways:

- **One job does it all**: `python -m scheduler --port 25660 begin ID build ARGS --machine NAME X Y Z`, or `begin ID rounds ARGS` with all
  steps in one list. The things stay kept for it.
- **Several jobs**: `release ID` first, then at once the jobs, each with its own part under `needs` and `urgency: 1`. What
  comes after the milestone then begins before the build is done, and the parts are no longer kept. So use this for large
  builds only, and name the machines with `machine` as each stands.

Never post jobs that take a goal's things while it is still held: it would have them all made again.

## Special ones

- **The cauldron** is a goal of its own, after the first iron hammer. The hand tools of iron are laid by for all: nothing to release.
- **The way to the Nether** is two goals of yours. The order `portal {at, axis}` builds and lights it on level ground.
  - **The frame** is held for you, with nothing to fetch, once the first blast furnace stands. It wants 10 buckets of lava, 1 of
    water and 8 dirt or cobblestone carried. No goal asks for these, so have them in the chests first. Then one job does it:
    `begin ID rounds {"orders": [fetch all of it, portal with "light": false]}`, **without** `--machine`. Note its `at` and `axis`.
    With fewer buckets give the order again: what stands is kept.
  - **Lighting it** is held once the flint and steel is there: `begin ID rounds {"orders": [fetch the flint and steel, portal]}`
    with the same `at` and `axis`, again without `--machine`. Then the Nether is open to the scheduler, and production's sulfur
    goes on. It waits for both goals. **(unconfirmed)** in a real run.
- **Furnaces**: banks of 8 to 16, more than 24 blocks apart. Closer ones count as one bank, which is lit and emptied as one lot.
  Those within 16 blocks of the base are found; name each of the others.
- **Blast furnaces**: light each the moment it stands. Every pair past the first is a `blast_furnace_outpost`, one in a chunk
  and three chunks from the next, four or five from the base (farther off nobody at the base keeps them loaded at view-distance 6): closer together their smoke slows and then poisons whoever is
  there. On the MV route their places, and all others, are in
  `brain/route/places.json`: `brain/route/smog.py --places` tells them in blocks. The furnaces
  stand still unless somebody is in reach. The scheduler keeps one agent there for that, once it was told where each of them stands
  (`machine`), and moves the place as more are told of. A blocked job tells the director of it. For any other base `modules/modules.py sites X Z` lists the chunks.

## Mind

- Two jobs must not build in one box. Split a big one by rows or walls, never by "whoever is first".
- `after` puts what stands on something behind it: the floor, then the machines, then the pipes.
- A firebrick casing broken comes back as bricks. Lay it where it is to stay.
- Build beside what players and agents have built, never through it.

## When something is stuck

- "could not be put": usually no room to stand, or an agent in the way. Clear it, then `retry`; it goes on where it ended.
- `missing`: somebody used the parts. For a module give the same `post` again, after `retry` or `drop` of the blocked job. For
  anything else post them again, this time with `--keep`.
- It stands but does not work: look at `block {machine: true}`, compare with the module, then ask engineering, with
  the coordinates and what it shows.

## 16 agents, then 32

With 16, two sites at once; with 32, four or more, each its own jobs and its own box, rather than more hands on one. Lots for
twenty blast furnaces (twenty-four with 32 agents) and three furnace banks want room, so ask the director for them early.
Ask for the materials of the next two modules while the first goes up. Chests first: they are what more agents run out of.

## Hand over

Also: each lot, what stands on it, what is half built and by which job, materials still held.
