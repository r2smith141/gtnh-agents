#!/usr/bin/env python3
"""brain/teams/watch.py, and five teams on one board, against the pretend server: python tests/watch_test.py

Made-up recipes and simulated time (tests/pretend.py): nothing here is shown to work in the game."""
import contextlib, io, os, subprocess, sys, tempfile, time, unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "brain", "teams")]
from pretend import BASE, Fake, serve
from scheduler.__main__ import TEAMS
from scheduler.dispatch import Scheduler
from scheduler.world import World
import watch
from watch import news

GATHER = [{"item": "minecraft:iron_ore@0", "what": "minecraft:iron_ore", "seconds": 10, "batch": 16}]


class Watching(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.was, self.told = tmp.name, {t: {} for t in TEAMS}, {t: [] for t in TEAMS}

    def start(self, bodies=16):
        self.fake, world = Fake(bodies), World(self.dir)
        world.change(lambda c: c.update({"base": BASE, "levels": {}, "gather": GATHER, "machines": {"primitiveblastfurnace": {"label": "Bricked Blast Furnace"}}}))
        self.sched = Scheduler(self.fake, world, runner=self.fake, clock=self.fake.clock, log=lambda *a: None)

    def post(self, team, **q):
        return self.fake("job", **{"goal": "a goal of " + team, "team": team, **q})["job"]["id"]

    def look(self):
        for t in TEAMS:
            out, self.was[t] = news(t, self.fake("jobs")["jobs"], self.was[t], self.fake.now)
            self.told[t] += out

    def go(self, rounds):
        for _ in range(rounds):
            self.fake.now += 5
            self.fake.work()
            self.sched.tick()
            self.look()

    def test_each_hears_of_its_own_goal_once(self):
        for bodies in (16, 32):
            self.setUp()
            self.start(bodies)
            ids = {t: self.post(t, data={"needs": {"minecraft:chest@0": 2}, "keep": True}) for t in TEAMS}
            self.go(150)
            self.assertEqual(10, self.fake.chest["minecraft:chest@0"])
            for t in TEAMS:
                self.assertEqual(1, len(self.told[t]), self.told)
                self.assertIn(ids[t] + " taken", self.told[t][0])

    def test_a_goal_that_is_over(self):
        self.start()
        id = self.post("building", data={"needs": {"minecraft:chest@0": 1}})
        self.go(60)
        self.assertEqual(1, len(self.told["building"]))
        self.assertIn(id + " done", self.told["building"][0])
        self.assertFalse(self.told["production"])

    def test_one_that_left_the_board(self):
        out, _ = news("building", [], {"mine": {"j7": "a wall"}}, 0)
        self.assertEqual(["j7 over, and no longer on the board: a wall"], out)

    def test_a_broken_script_is_engineerings(self):
        self.start()
        self.fake.breaks = {"craft": ["bug: the script broke"] * 9}
        self.post("production", data={"needs": {"minecraft:chest@0": 1}})
        self.go(60)
        self.assertTrue(any("bug: the script broke" in l for l in self.told["engineering"]))
        self.assertFalse(any("bug: the script broke" in l for l in self.told["production"]))
        self.assertTrue(any("missing" in l for l in self.told["production"]), "the goal it holds up is told to its team")

    def test_a_hole_left_open_is_the_directors_too(self):
        self.start()
        self.post("scouting", routine="stair", status="blocked", note="hole: LEFT OPEN at 1 2 3: lava", data={"hole": [1, 2, 3]})
        self.look(), self.look()
        self.assertEqual([1, 1, 0], [len(self.told[t]) for t in ("director", "scouting", "building")])

    def test_scouts_that_are_out_are_no_news(self):
        self.start(4)
        self.fake.unseen, self.fake.where = {"minecraft:iron_ore"}, {"minecraft:iron_ore": "southeast"}
        self.post("production", data={"needs": {"minecraft:iron_ingot@0": 4}})
        self.go(300)
        self.assertEqual([], self.told["scouting"])
        # (That its goal is held up, and then that it is met.)
        self.assertEqual(["blocked", "done"], [l.split()[1].strip(":") for l in self.told["production"]])

    def test_scouts_that_are_out_for_a_claimed_job(self):
        job = {"id": "j1", "status": "blocked", "goal": "iron", "team": "scouting", "routine": "gather", "note": "unseen: none", "updated": 0, "data": {"claim": "me", "scouts": ["j2"]}}
        scout = {"id": "j2", "status": "taken", "goal": "north", "team": "scouting", "routine": "scout", "updated": 0}
        self.assertEqual([], news("scouting", [job, scout], {}, 1e6)[0])
        self.assertEqual(1, len(news("scouting", [job, {**scout, "status": "done"}], {}, 1e6)[0]))

    def test_nowhere_left_is_scoutings(self):
        self.start(4)
        self.fake.unseen = {"minecraft:iron_ore"}
        self.post("production", data={"needs": {"minecraft:iron_ingot@0": 4}})
        self.go(300)
        self.assertTrue(any("unseen" in l for l in self.told["scouting"]))

    def test_an_ask_goes_there_and_back(self):
        self.start()
        id = self.post("scouting", goal="where is clay?", status="blocked", note="ask from building")
        self.go(30)
        self.assertEqual(["%s blocked: where is clay? | ask from building" % id], self.told["scouting"])
        self.fake("job", id=id, team="building", note="answer from scouting: north of the hut")
        self.go(30)
        self.assertIn("answer from scouting", self.told["building"][0])
        self.assertEqual(1, len(self.told["building"]))

    def test_over_the_wire(self):
        self.start()
        server = serve(self.fake)
        self.addCleanup(server.server_close), self.addCleanup(server.shutdown)
        id = self.post("building", status="blocked", note="ask from director")
        run = lambda *a: subprocess.run([sys.executable, sys.modules["watch"].__file__, *a, "--port", str(server.server_address[1]), "--dir", self.dir],
                                        capture_output=True, text=True, timeout=30).stdout
        self.assertIn(id, run("building"))
        self.assertEqual("16 of 16 agents have nothing to do\n", run("building", "--minutes", "0"))
        self.assertIn(id, run("building", "--fresh"))
        self.assertIn("runner does not answer", run("director", "--minutes", "0", "--runner-port", "1"))
        self.assertIn("the scheduler has not begun a round yet", run("director", "--fresh", "--minutes", "0"))
        World(self.dir).beat()
        self.assertNotIn("the scheduler", run("director", "--fresh", "--minutes", "0"))
        os.utime(os.path.join(self.dir, "scheduler.beat"), (1, time.time() - 600))
        self.assertIn("the scheduler has not begun a round for 10 minutes", run("director", "--minutes", "0"))
        self.assertIn(id, run("--goals"))
        self.assertIn("NOT the play server", subprocess.run([sys.executable, sys.modules["watch"].__file__, "--server", "--port", str(server.server_address[1])],
                                                            capture_output=True, text=True, timeout=30).stderr)

    def test_one_that_is_shut_in_is_told_of_till_he_is_out(self):
        """Told of once, one stood there for twenty minutes."""
        j = {"id": "j1", "goal": "Get Otto out", "team": "director", "status": "blocked", "created": 1000 * 1000, "updated": 1000 * 1000, "data": {"shut in": "Otto"}}
        told, was = {"director": [], "building": []}, {"director": {}, "building": {}}
        for now in range(1000, 1500, 10):
            for team in told:
                out, was[team] = watch.shut_in(team, [j], was[team], now)
                told[team] += [now] * len(out)
        self.assertEqual({"director": [1000, 1120, 1240, 1360, 1480], "building": [1240, 1360, 1480]}, told)
        j["status"] = "done"
        self.assertEqual(([], {}), watch.shut_in("director", [j], was["director"], 2000))
        j["status"] = "taken"
        self.assertEqual([], watch.shut_in("director", [j], {}, 2000)[0])

    def test_a_reserved_one_that_stands_about_is_told_of_once(self):
        """Not one at a run (a level_pick, a furnace), nor one who is not reserved."""
        go = lambda free, was, now: watch.standing(["Ada", "Bo", "Cy"], ["Ada", "Bo"], free, was, now)
        out, was = go({"Ada", "Cy"}, {}, 1000)
        self.assertEqual([], out)
        out, was = go({"Ada", "Cy"}, was, 1130)
        self.assertEqual(1, len(out))
        self.assertIn("Ada is reserved", out[0])
        self.assertEqual([], go({"Ada", "Cy"}, was, 1300)[0])
        self.assertEqual({}, go({"Cy"}, was, 1310)[1])

    def test_no_port_is_guessed(self):
        r = subprocess.run([sys.executable, sys.modules["watch"].__file__, "--goals"], capture_output=True, text=True, timeout=30)
        self.assertEqual(2, r.returncode)
        self.assertIn("--port", r.stderr)

    def test_the_play_server_is_told_by_its_port(self):
        import watch
        self.start()
        server = serve(self.fake)
        self.addCleanup(server.server_close), self.addCleanup(server.shutdown)
        at = str(server.server_address[1])
        with mock.patch.object(watch, "PLAY", int(at)), mock.patch.object(sys, "argv", ["watch.py", "--server", "--port", at]), contextlib.redirect_stdout(io.StringIO()) as out:
            watch.main()
        self.assertIn("16 agents: ", out.getvalue())
        self.assertIn("this is the play server's port", out.getvalue())


if __name__ == "__main__":
    unittest.main()
