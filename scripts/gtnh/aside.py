"""Whoever has nothing to do does not stand about by the chests and furnaces, where the others have to pass: a few seconds after his
last run he goes to a free spot out of the way, each to one of his own. A run that is given him meanwhile ends that walk at once.
Whom a team has reserved is never walked anywhere: he may be waiting there for something, as at a portal."""
import asyncio
import json
import pathlib
import time

from .ground import Ground
from .outcome import Failed

AFTER = 5               # seconds with nothing to do till he goes
HAND = 300              # seconds he is left alone after an order that came from no run: somebody has him in hand
WAY, FAR = 20, 32       # blocks about the store in which he may be in the way; how far off a spot may be (24 gave nine spots at the camp, for sixteen)
DOWN = 3                # who is so much lower than the store is at work under ground, or shut in there
AGAIN, FRESH = 60, 300  # seconds till it is tried again with him; for so long a look at the ground does
CLEAR, APART = 2, 2     # so many blocks round a spot are free, level ground; so far it is from other spots and bodies
FIGURES = "0123456789abcdefghijklmnopqrstuvwxyz"


class Aside:

    def __init__(self, runner):
        self.runner = runner
        self.walks, self.spots = {}, {}             # {body: the task that walks it}, {body: its spot}
        self.since, self.hand, self.bad = {}, {}, {}  # {body: idle since}, {body: when in another's hand}, {spot: not before}
        self.map, self.seen = None, 0
        self.scheduler = pathlib.Path(__file__).resolve().parents[2] / "brain" / "worlds" / f"127.0.0.1-{runner.control}" / "scheduler.json"

    def kept(self):
        """Those whom the scheduler gives nothing: a team has them for itself. None: that cannot be told just now, and nobody is walked."""
        try:
            return set(json.loads(self.scheduler.read_text(encoding="utf-8")).get("reserved") or ())
        except FileNotFoundError:
            return set()        # (No scheduler has ever been here.)
        except (OSError, ValueError, AttributeError, TypeError):
            return None

    def shut(self):
        """The areas [x0, z0, x1, z1] the scheduler keeps everyone out of: nobody waits there either."""
        try:
            return json.loads(self.scheduler.read_text(encoding="utf-8")).get("avoid") or []
        except (OSError, ValueError, AttributeError):
            return []

    def heard(self, name):
        """An order of his is over. If it was of no run and no walk of ours, somebody has him in hand; many of those are over between two
        looks, and he is not to be walked off while whoever gave them thinks of the next."""
        if name not in self.runner.holds and name not in self.walks:
            self.hand[name] = time.monotonic()

    def look(self, bodies):
        """At every look at the bodies: who has stood idle long enough is sent off, one at a time."""
        now, store = time.monotonic(), self.runner.larder
        for n, b in bodies.items():
            if n in self.runner.holds:
                self.since.pop(n, None)
                self.spots.pop(n, None)
            elif b["task"] and n not in self.walks:
                self.hand[n] = now
                self.since.pop(n, None)
            else:
                self.since.setdefault(n, now)
        for n in [n for n in self.spots if n not in bodies]:
            del self.spots[n]
        if not store or self.walks:
            return
        kept = self.kept()
        if kept is None:
            return
        for n, b in bodies.items():
            if n in kept or n not in self.since or now - self.since[n] < AFTER or now - self.hand.get(n, -HAND) < HAND:
                continue
            x, y, z = b["pos"]
            if not b["alive"] or b["health"] < 10 or b.get("dimension") or max(abs(x - store[0]), abs(z - store[2])) > WAY or y < store[1] - DOWN:
                continue
            self.walks[n] = asyncio.create_task(self.go(n, b["pos"], store))
            return

    def level(self, x, z):
        """The height feet have on free ground there; None on what is built, on water, or where nobody has seen it."""
        r, c = z - self.map["north"], x - self.map["west"]
        rows = self.map["rows"]
        v = FIGURES.find(rows[r][c]) if 0 <= r < len(rows) and 0 <= c < len(rows[r]) else -1
        return None if v < 0 else self.map["low"] + v + 1

    def clear(self, x, z):
        ys = [self.level(x + a, z + b) for a in range(-CLEAR, CLEAR + 1) for b in range(-CLEAR, CLEAR + 1)]
        return None not in ys and max(ys) - min(ys) <= 1

    def others(self, name):
        """Where nobody else is to stand: the spots given out, and where bodies are."""
        return [s for n, s in self.spots.items() if n != name] + [b["pos"] for n, b in self.runner.pulse.items() if n != name]

    async def go(self, name, pos, store):
        line, spot = self.runner.line, None
        self.since[name] = time.monotonic() + AGAIN - AFTER
        try:
            held = (await line.order("jobs", status="taken")).get("jobs", [])
            if any(j.get("who") == name for j in held):
                return      # (He has a job that somebody sees to by hand.)
            if self.map is None or time.monotonic() - self.seen > FRESH:
                a = await line.order("ground", name=name, at=[int(store[0]), int(store[2])], radius=min(40, FAR + CLEAR))
                if not a.get("rows"):
                    return
                self.map, self.seen = a, time.monotonic()
            free = lambda x, z: all(max(abs(int(o[0] // 1) - x), abs(int(o[2] // 1) - z)) >= APART for o in self.others(name))
            here = int(pos[0] // 1), int(pos[2] // 1)
            if self.clear(*here) and free(*here):
                self.spots[name] = [here[0], pos[1], here[1]]
                return      # (He is in nobody's way.)
            shut = self.shut()
            west, north, n = self.map["west"], self.map["north"], len(self.map["rows"])
            cells = [(x, z) for x in range(west, west + n) for z in range(north, north + n) if self.clear(x, z) and free(x, z)
                     and time.monotonic() > self.bad.get((x, z), 0) and not any(a[0] <= x <= a[2] and a[1] <= z <= a[3] for a in shut)]
            cells.sort(key=lambda c: abs(c[0] - pos[0]) + abs(c[1] - pos[2]))
            from .body import Body
            ground = Ground(Body(line, name), store)
            for x, z in cells[:12]:
                if await ground.fits(x, self.level(x, z), z):
                    spot = [x, self.level(x, z), z]
                    break
                self.bad[x, z] = time.monotonic() + 600
            if spot is None:
                return
            kept = self.kept()
            if kept is None or name in kept:
                return      # (Reserved while a spot was looked for.)
            self.spots[name] = spot
            # (On foot only: else the mod breaks a way through what stands about the base, for no more than to be out of the way.)
            a = await line.order("goto", name=name, to=[spot[0] + 0.5, spot[1], spot[2] + 0.5], range=0.7, walk=True, ticks=600)
            if a.get("ok") is False:
                self.bad[spot[0], spot[2]] = time.monotonic() + 600
                self.spots.pop(name, None)
        except asyncio.CancelledError:
            self.spots.pop(name, None)
            raise
        except Failed:
            self.spots.pop(name, None)
        except Exception as e:      # (Never a reason for the runner to stop looking.)
            self.spots.pop(name, None)
            print(f"{name} was not sent aside: {type(e).__name__}: {e}", flush=True)
        finally:
            if self.walks.get(name) is asyncio.current_task():
                del self.walks[name]

    async def drop(self, name):
        """There is work for him: he stops where he is."""
        t = self.walks.pop(name, None)
        self.since.pop(name, None)
        if t is None:
            return
        t.cancel()
        await asyncio.wait({t})
        await self.runner.line.order("stop", name=name)
