# How many agents a server bears

Measured 2026-12-24 with `tests/load.py` on an i7-9700K (8 cores), GTNH 2.9.0, JDK 21, 8 GB heap, Peaceful, no player
in the world. The agents gathered, dug, walked and explored within 300 blocks of the spawn. One count of 20 to 25 s
each, so small differences mean nothing. Times are ms of a 50 ms tick.

| Agents | view-distance | Ways, shared | Eyes, each | TPS | Tick | 95 % under | All eyes | Ways | World |
|---|---|---|---|---|---|---|---|---|---|
| 8 | 8 | no bound | 700 us | 20 | 25 | 41 | 7 | 3 | 13 |
| 8 | 8 | 15 ms | 700 us | 20 | 22 | 31 | 7 | 4 | 10 |
| 16 | 8 | no bound | 700 us | 20 | 43 | 71 | 14 | 4 | 21 |
| 16 | 8 | 15 ms | 700 us | 20 | 44 | 60 | 15 | 7 | 19 |
| 24 | 8 | no bound | 700 us | 17 | 58 | 77 | 22 | 7 | 23 |
| 24 | 8 | 15 ms | 700 us | 18 | 55 | 69 | 20 | 6 | 23 |
| 32 | 8 | no bound | 700 us | 13 | 76 | 102 | 28 | 13 | 27 |
| 32 | 8 | 15 ms | 700 us | 13 | 77 | 89 | 27 | 14 | 28 |
| 32 | 3 | 15 ms | 700 us | 15 | 66 | 78 | 29 | 16 | 15 |
| 32 | 3 | 15 ms | 200 us | 20 | 48 | 60 | 13 | 16 | 13 |
| 48 | 3 | 15 ms | 200 us | 16.5 | 60 | 71 | 19 | 16 | 16 |

- The server's one thread gives out first, not memory. What was in use of the heap went between 2 and 6 GB.
- The eyes cost most: about 0.9 ms an agent, 0.4 with 200 us (the look at what is within an arm's length is not in that bound).
- An agent sees no farther than the chunks loaded about it: view-distance 3 is 48 blocks, 6 is 96 (`sight.range`).
- `/forge tps` is taken before the agents' turn and does not tell what they cost. `/load` does.
- Not measured: with a game client running, longer than half a minute, the bounds `agents.look` and `agents.think` as they
  are now (they leave room for the eyes and bodies), a big base.

## Cheaper looks and searches, for 32

Not measured in the game yet. With `tests/sight_same.sh` (a made-up world, no game) the look within an arm's length took
0.27 ms where it took 0.7, a line far out 1.0 us where it took 1.6, and what was known after them was the same cell by
cell. The far lines have a time, not a number: that they cost less shows as more of them (`linesEach` in `/load`), not as
a shorter tick, until `agents.look` is set lower. So of two settings that are compared, `linesEach` is to be told too.

To try at 32 agents, each against the one before:

    tests/load.py --steps 16,24,32 --settle 15 --count 55 --try "look=10 threads=1; look=10 threads=4; look=7; look=5; look=7 view=6"

`agents.look` leaves the look within an arm's length out: that comes on top. `sight.range` 96 is six chunks, so with
view-distance 6 all of it is loaded, but for what lies at the very end while a body is on its way into the next chunk.

## The time for ways

24 agents that only walk, view-distance 6, three counts of 20 to 25 s each in turns, other programs running. How far
they get varies by a fifth and more from count to count.

| Eyes, each | Ways, shared | TPS | Tick, 95 % under | Ways, 95 % under | Walked, each |
|---|---|---|---|---|---|
| 400 us | no bound | 17 | 76 | 28 | 2.05 blocks/s |
| 400 us | 15 ms, equal parts | 20 | 60 | 13 | 1.2 |
| 100 us | no bound | 17 | 86 | 35 | 1.7 |
| 100 us | 15 ms, equal parts | 21 | 48 | 15 | 1.9 |

- The second pair was counted with an earlier form of the equal parts, not again with this one.
- In a full tick (first pair) the ways get what is left, and the agents stand longer. With eyes that cost less there is
  no such price: what is saved elsewhere is walked.
- Young searches first, before long ones, was tried: no better than equal parts.

## The chunk that loaded itself

Once, with 24 agents set down anew over land saved before, an 8 GB heap filled in seconds. Hodgepodge gives every thread
but the server's own a copy of the list of loaded chunks, up to a second old, and an agent's order runs on a thread of
its own: `ChunkOwner` tells the rest, and `tests/chunks.py` tries it.
