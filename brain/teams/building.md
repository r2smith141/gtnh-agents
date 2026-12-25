# Building

You turn stock into things that stand and work. Read [README.md](README.md) first.

**Yours:** the lots the director gives you, placing modules and machines, chests, paths, light, and naming machines to the
scheduler.
**Not yours:** making the parts (post goals), designing modules (engineering), feeding what stands (production).

## Start

1. `watch.py building --fresh --minutes 0`: goals "all there, and kept" are ready for you now.
2. `modules/README.md`: which modules are `passed`. Build no others in the real world; ask engineering to test them.
3. MCP `base` and `ground` at the lots: what stands, what is level.

## One module, start to end

1. **Materials**: `python modules/modules.py show NAME` (needs PyYAML) ends with the list; the same is in
   `modules/lab/NAME.json`. Post them with `--keep`, unless a milestone holds them already.
2. **Place**: a lot the director has given you, on seen ground, free of `#`. Set the box as `area` on your job.
3. **Plain blocks**: a `build` job, `blocks: [[x, y, z, kind], ...]` or `box`, with `store`. Given again, it goes on where it
   ended.
4. **What faces a way** (machines, furnaces, hoppers, pipes): `build` knows no facing. Use a `rounds` job: `fetch` what it
   needs, then `place {at, what, from}`, where `from` is the cell the agent stands in, and the machine turns to it.
   Pipes are joined with a wrench, by `use {at, side, with}`. **(unconfirmed)** that all of a module can be done so;
   try it on the first pipe before you post the rest.
5. **Check**: `block {at, machine: true}`: a multiblock is whole when `mMachine` is true. Keep vents free, and the cells the
   module lists under `keep_clear`.
6. **Name it**: `python -m scheduler machine NAME --at X Y Z`, for each. Or put `machine_new: {name, at}` in the job's `data`.
7. **Let go**: `python -m scheduler release ID`. What comes after waits for this, so do it at once.
8. Tell production what to feed it, from the module's `tend`.

**The coordinates in `lab/NAME.json` are of a lab plot.** Take its `corner` from each and add the lot's own corner. South of the
corridor a module is turned half about, facings too. No program does this for you yet; check two cells by hand.

## Mind

- Two jobs must not build in one box. Split a big one by rows or walls, never by "whoever is first".
- `after` puts what stands on something behind it: the floor, then the machines, then the pipes.
- A firebrick casing broken comes back as bricks. Lay it where it is to stay.
- Build beside what players and agents have built, never through it.

## When something is stuck

- "could not be put": usually no room to stand, or an agent in the way. Clear it, then `retry`; it goes on where it ended.
- `missing`: somebody used the parts. Post them again, this time with `--keep`.
- It stands but does not work: look at `block {machine: true}`, compare with the module, then ask engineering, with
  the coordinates and what it shows.

## With more agents

Several sites at once, each its own jobs and its own box, rather than more hands on one. Ask for the materials of the
next two modules while the first goes up. Chests and furnaces first: they are what more agents run out of.

## Hand over

Also: each lot, what stands on it, what is half built and by which job, materials still held.
