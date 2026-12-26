#!/usr/bin/env python3
"""brain/picture.py against a made-up lava cave: python tests/picture_test.py [a file to keep the picture in]

The cave stands in here for the mod: `state`, `region` and `entities` answer in the shape of Control.java's, and only what
lines from the eyes come to is told, the rest is "unseen". Nothing here is shown to work in the game."""
import math, os, struct, subprocess, sys, tempfile, threading, unittest, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "brain")]
import picture
from pretend import serve
from scheduler.world import Down

OPAQUE = ("minecraft:stone", "minecraft:lava", "minecraft:gravel", "minecraft:flowing_lava", "minecraft:chest", "gregtech:gt.blockores", "BiomesOPlenty:mud")


class Cave:
    """A cavern with a lava pool in the east, a ledge, a drop, a pillar that hides what is behind it, and a sealed treasure."""

    def __init__(self, at=(100.5, 12.0, -40.5)):
        self.at, self.blocks, self.asked = at, {}, []
        ox, oy, oz = (picture.floor(v) for v in at)
        self.o = ox, oy, oz
        for x in range(-9, 10):
            for z in range(-7, 8):
                for y in range(0, 5 if abs(x) + abs(z) < 11 else 3):
                    self.blocks[ox + x, oy + y, oz + z] = "air"
        for x in range(3, 8):
            for z in range(-3, 3):
                self.blocks[ox + x, oy - 1, oz + z] = "minecraft:lava@0"
        self.blocks[ox + 2, oy - 1, oz] = "minecraft:flowing_lava@2"
        for d in range(1, 5):
            for x in (-4, -5):
                self.blocks[ox + x, oy - d, oz + 3] = "air"
        for y in range(0, 5):
            self.blocks[ox - 1, oy + y, oz - 3] = "minecraft:stone@0"
        self.blocks[ox + 4, oy + 5, oz + 1] = "minecraft:gravel@0"
        self.blocks[ox + 8, oy + 1, oz - 1] = "gregtech:gt.blockores@35"
        self.blocks[ox - 3, oy, oz + 5] = "minecraft:chest@2"
        self.blocks[ox + 1, oy + 1, oz - 5] = "minecraft:torch@5"
        self.blocks[ox - 6, oy - 1, oz - 1] = "BiomesOPlenty:mud@1"
        self.treasure = (ox, oy - 3, oz)
        self.blocks[self.treasure] = "minecraft:diamond_ore@0"
        self.seen = {}
        eye = (at[0], at[1] + 1.62, at[2])
        many = 60000
        for i in range(many):
            up = 1 - 2 * (i + 0.5) / many
            flat, turn = math.sqrt(1 - up * up), i * math.pi * (3 - math.sqrt(5))
            self.cast(eye, (math.cos(turn) * flat, up, math.sin(turn) * flat))

    def block(self, c):
        return self.blocks.get(c, "minecraft:stone@0")

    def cast(self, eye, d):
        for step in range(1, 24 * 12):
            c = tuple(picture.floor(e + v * step / 12) for e, v in zip(eye, d))
            self.seen[c] = self.block(c)
            if self.seen[c].split("@")[0] in OPAQUE:
                return

    def __call__(self, order, **q):
        self.asked.append((order, q))
        if order == "state":
            if q["name"] != "Ada":
                return {"ok": False, "error": "no agent " + q["name"]}
            return {"ok": True, "name": "Ada", "dimension": -1, "pos": list(self.at), "yaw": -90.0, "pitch": 15.0, "health": 20.0, "alive": True, "task": None}
        if order == "entities":
            ox, oy, oz = self.o
            return {"ok": True, "entities": [{"id": 5, "type": "Zombie", "name": "Zombie", "pos": [ox + 2.5, oy + 0.0, oz - 1.5], "distance": 3.0, "health": 20.0},
                                             {"id": 6, "type": "Item", "name": "item.x", "pos": [ox + 1.5, oy + 0.1, oz + 1.5], "distance": 1.6, "item": {"id": "minecraft:coal", "count": 1}}]}
        assert order == "region", order
        x0, y0, z0, x1, y1, z1 = q["box"]
        kinds, cells = {}, []
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                for y in range(y0, y1 + 1):
                    cells.append(kinds.setdefault(self.seen.get((x, y, z), "unseen"), len(kinds)))
        return {"ok": True, "box": q["box"], "kinds": list(kinds), "cells": cells}


def pixels(png):
    """Its width, its height and what colour a dot has."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    data, i = b"", 8
    while i < len(png):
        n, name = struct.unpack(">I4s", png[i:i + 8])
        if name == b"IDAT":
            data += png[i + 8:i + 8 + n]
        i += 12 + n
    raw = zlib.decompress(data)
    return w, h, lambda x, y: tuple(raw[y * (w * 3 + 1) + 1 + 3 * x:][:3])


class Pictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cave = Cave()
        cls.png, cls.lines = picture.draw(cls.cave, "Ada")

    def seen(self):
        s = picture.Seen(self.cave, -1)
        x, y, z = self.cave.o
        s.ask(x - 10, y - 10, z - 10, x + 10, y + 8, z + 10)
        return s

    def test_only_what_was_seen(self):
        self.assertIsNone(self.cave.seen.get(self.cave.treasure))
        self.assertEqual(picture.UNSEEN, self.seen().get(*self.cave.treasure))
        self.assertNotIn("diamond", " ".join(self.lines))
        self.assertEqual({"state", "region", "entities"}, {o for o, _ in self.cave.asked})

    def test_small_orders_in_its_own_dimension(self):
        for o, q in self.cave.asked:
            if o == "region":
                x0, y0, z0, x1, y1, z1 = q["box"]
                self.assertLessEqual((x1 - x0 + 1) * (y1 - y0 + 1) * (z1 - z0 + 1), picture.SLAB)
                self.assertEqual(-1, q["dimension"])

    def test_columns(self):
        s, (x, y, z) = self.seen(), self.cave.o
        self.assertEqual("", picture.column(s, x, y, z)[1])
        k, words, _, wall = picture.column(s, x + 5, y, z)
        self.assertEqual(("lava", "L-1", False), (k.short, words, wall))
        self.assertEqual("~-1", picture.column(s, x + 2, y, z)[1])
        self.assertTrue(picture.column(s, x - 1, y, z - 3)[3])
        self.assertIn("?", picture.column(s, x - 5, y, z + 3)[1])  # a hole whose floor is out of sight
        self.assertEqual("Q", picture.column(s, x - 6, y, z - 1)[1])

    def test_over_the_head(self):
        class Few(picture.Seen):
            def get(self, *c):
                return self.cells.get(c, picture.UNSEEN)

            def kind(self, *c):
                n = self.get(*c)
                return self.kinds[n] if n > picture.AIR else None
        s = Few(None, 0)
        s.kinds += [picture.Kind("minecraft:stone@0"), picture.Kind("minecraft:lava@0")]
        for over, words in ((picture.AIR, ""), (picture.UNSEEN, "+1?"), (2, "low"), (3, "L+1")):
            s.cells = {(0, 9, 0): 2, (0, 10, 0): picture.AIR, (0, 11, 0): over}
            self.assertEqual(words, picture.column(s, 0, 10, 0)[1])

    def test_the_unseen_is_striped(self):
        w, h, dot = pixels(self.png)
        # The cell under the floor in the first cut: feet's column, three lower.
        cell, n, high = 36, 13, 5
        cx, cy = 44 + 6 * cell, 74 + 500 + 60 + (high + 3) * cell
        got = {dot(cx + i, cy + 8) for i in range(4, 30)}
        self.assertEqual({picture.VIOLET, picture.PALE}, got)

    def test_which_way_is_which(self):
        s, eye = self.seen(), (0.5, 1.62, 0.5)
        for side, d in (("south", (0, 1)), ("north", (0, -1)), ("east", (1, 0)), ("west", (-1, 0))):
            v = picture.View(s, eye, picture.SIDES[side][0], 0, 100, 100)
            self.assertEqual((25, 25), v.spot(0.5 + 5 * d[0], 1.62, 0.5 + 5 * d[1])[:2])
        east = picture.View(s, eye, -90, 0, 100, 100)
        self.assertGreater(east.spot(5, 1.62, 2.5)[0], 25)  # south is on the right of one who looks east
        self.assertLess(east.spot(5, 3, 0.5)[1], 25)

    def test_named_after_lava_or_water(self):
        """What is only named so is none; a name nobody foresaw is taken for the thing itself."""
        for name in ("minecraft:lava@0", "minecraft:flowing_lava@3", "IC2:fluidPahoehoeLava@0", "some:newLava@0"):
            self.assertTrue(picture.Kind(name).lava and picture.Kind(name).form == picture.LIQUID, name)
        for name in ("minecraft:water@0", "hydroenergy:tile.water3@0", "GalaxySpace:unknowwater@0"):
            self.assertTrue(picture.Kind(name).water and picture.Kind(name).form == picture.LIQUID, name)
        for name in ("TConstruct:LavaTank@0", "TConstruct:LavaTankNether@1", "chisel:lavastone@0", "chisel:waterstone@1", "harvestcraft:watergarden@0"):
            k = picture.Kind(name)
            self.assertFalse(k.lava or k.water or k.form == picture.LIQUID, name)
        self.assertEqual(picture.Kind("etfuturum:lava_cauldron@0").letter, "!")

    def test_words(self):
        t = "\n".join(self.lines)
        x, y, z = self.cave.o
        self.assertIn("lava, running, 1 seen: %d %d %d" % (x + 2, y - 1, z), t)
        self.assertIn("gravel, 1 seen: %d %d %d" % (x + 4, y + 5, z + 1), t)
        self.assertRegex(t, r"nobody has seen \d+ of the \d+ cells")
        self.assertIn("Zombie at", t)

    def test_another_place_and_other_sizes(self):
        for kw in ({"toward": "down"}, {"toward": "up", "radius": 11}, {"at": [130, 12, -40], "radius": 3}, {"toward": [90, 5, -40], "far": 6}):
            pixels(picture.draw(self.cave, "Ada", **kw)[0])

    def test_nobody_of_that_name(self):
        with self.assertRaises(Down):
            picture.draw(self.cave, "Bob")

    def test_command(self):
        server = serve(self.cave)
        with tempfile.TemporaryDirectory() as d:
            out = sys.argv_out or os.path.join(d, "p.png")
            run = [sys.executable, os.path.join(os.path.dirname(HERE), "brain", "picture.py"), "--port", str(server.server_address[1]), "--out", out, "Ada"]
            r = subprocess.run(run, capture_output=True, text=True, timeout=120)
            self.assertEqual(0, r.returncode, r.stderr)
            self.assertEqual(os.path.abspath(out), r.stdout.splitlines()[0])
            with open(out, "rb") as f:
                pixels(f.read())
            print(r.stdout)
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    sys.argv_out = sys.argv.pop(1) if len(sys.argv) > 1 and sys.argv[1].endswith(".png") else None
    unittest.main()
