#!/usr/bin/env python3
"""brain/progress.py against the pretend server: python tests/progress_test.py

The page's numbers and graphs; how it looks is not tried here."""
import json, os, sys, tempfile, unittest, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tests"), os.path.join(ROOT, "brain")]
import threading
import progress
from pretend import Fake, serve
from scheduler.world import Down, Mod, World


def job(id, status="open", **q):
    return {"id": id, "status": status, "goal": id, "updated": 0, **q}


def config(**q):
    return {**World.NEW, **q}


class Graphs(unittest.TestCase):
    ROUTE = [("lv", {"items": {"dust": {"name": "Stone Dust", "id": "x:dust@1"}}, "milestones": [
        {"id": "kit", "after": [], "needs": {"dust": 2}}, {"id": "pick", "after": ["kit"], "times": 3}, {"id": "oven", "after": ["kit"], "unless": "cokeoven"},
        {"id": "nether", "after": ["pick"], "first": {"name": "The way there", "needs": {}, "gives": {}}}, {"id": "end", "after": ["nether", "oven"]}]})]

    def look(self, jobs=(), **q):
        return {m["id"]: m for m in progress.milestones(self.ROUTE, list(jobs), config(**q))}

    def states(self, *a, **q):
        return {k: m["state"] for k, m in self.look(*a, **q).items()}

    def test_nothing_begun(self):
        self.assertEqual({"kit": "next", "pick": "later", "oven": "later", "nether first": "later", "nether": "later", "end": "later"}, self.states())
        self.assertEqual([["Stone Dust", 2]], self.look()["kit"]["needs"])

    def test_reached_counts_whether_the_board_or_the_file_says_so(self):
        got = self.look([job("j1", "done", data={"milestone": "pick 2"})], reached=["kit", "pick 1"], machines={"cokeoven": {"count": 1}})
        self.assertEqual(("next", 2, 3), (got["pick"]["state"], got["pick"]["reached"], got["pick"]["times"]))
        self.assertEqual("done", got["oven"]["state"])
        self.assertEqual("later", got["nether first"]["state"])

    def test_how_a_goal_on_the_board_stands(self):
        for status, note, state in (("open", None, "next"), ("taken", "about 6 s", "doing"), ("taken", "all there, and kept for you: release it when it is used", "build"),
                                    ("blocked", "missing: x", "stuck"), ("dropped", None, "dropped"), ("done", None, "done")):
            self.assertEqual(state, self.states([job("j1", status, note=note, data={"milestone": "kit"})])["kit"])

    def test_one_put_up_again_is_not_dropped(self):
        self.assertEqual("next", self.states([job("j1", "dropped", data={"milestone": "kit"}), job("j2", data={"milestone": "kit"})])["kit"])

    def test_a_way_there_is_done_with_what_it_led_to(self):
        self.assertEqual("done", self.states(reached=["nether"])["nether first"])

    def test_a_milestone_of_no_route(self):
        got = self.look([job("j9", "taken", data={"milestone": "more", "after": ["kit", "j3"]}), job("j3", data={"milestone": "pick 1"})], reached=["old_one"])
        self.assertEqual((progress.EXTRA, ["kit", "pick"], "doing"), tuple(got["more"][k] for k in ("phase", "after", "state")))
        self.assertEqual("Old one", got["old_one"]["name"])

    def test_steps_lead_to_what_takes_what_they_make(self):
        jobs = [job("j1", data={"milestone": "kit"}), job("j2", data={"after": ["kit", "gone"]}), job("j3", "taken", data={"step": "a", "for": ["j1"], "makes": {"x:dust@1": 1}}),
                job("j4", data={"step": "b", "for": ["j1", "stock x:dust@1"], "takes": {"x:dust@1": 1}}), job("j5", data={"step": "c", "for": ["j2"], "takes": {"x:dust@1": 1}})]
        got = {n["id"]: n for n in progress.board(jobs, self.ROUTE)}
        self.assertEqual({"j1": ["j3", "j4"], "j2": ["j1", "j5"], "j3": [], "j4": ["j3"], "j5": [], "stock x:dust@1": ["j4"]}, {k: n["after"] for k, n in got.items()})
        self.assertEqual("Stock: Stone Dust", got["stock x:dust@1"]["name"])

    def test_the_real_routes_have_no_loose_ends(self):
        routes, wrong = progress.read_routes(["C:\\nowhere\\own.json"])
        self.assertEqual((["start", "lv", "mv"], 1), ([n for n, _ in routes], len(wrong)))
        all_ = {m["id"]: m for m in progress.milestones(routes, [], config())}
        for _, d in routes:
            for m in d["milestones"]:
                self.assertLessEqual({m["id"] + " first"} if m.get("first") else set(m["after"]), set(all_[m["id"]]["after"]))


class Served(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.fake, self.now = tmp.name, Fake(2), 1000
        s = serve(self.fake)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.page = progress.Page(Mod(s.server_address[1]), self.dir, clock=lambda: self.now)

    def test_the_mod_is_asked_for_jobs_alone_and_seldom(self):
        self.fake("job", goal="a chest")
        self.fake.asked.clear()
        for self.now in range(1000, 1025):
            a = self.page.all()
        self.assertEqual(({"jobs": 3}, "server", ["a chest"]), (dict(self.fake.asked), a["source"], [j["name"] for j in a["jobs"]]))
        self.assertEqual([], os.listdir(self.dir))

    def test_the_server_goes_off(self):
        self.fake("job", goal="a chest")
        self.page.all()
        def off(*a, **q):
            raise Down("off")
        self.page.mod, self.now = off, 1011
        a = self.page.all()
        self.assertEqual(("before", 1000, 1), (a["source"], a["seen"], len(a["jobs"])))

    def test_a_file_while_it_is_off(self):
        def off(*a, **q):
            raise Down("off")
        file = os.path.join(self.dir, "board.json")
        with open(file, "w") as f:
            json.dump({"pins": [], "jobs": [job("j1")]}, f)
        a = progress.Page(off, os.path.join(self.dir, "none"), file).all()
        self.assertEqual(("file", 1, False), (a["source"], len(a["jobs"]), a["planned"]))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "none")))

    def test_over_http(self):
        s = progress.serve(self.page, 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.assertEqual("127.0.0.1", s.server_address[0])
        def get(path, **headers):
            with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d%s" % (s.server_address[1], path), headers=headers)) as r:
                return r.read()
        self.assertIn(b"<title>", get("/"))
        self.assertIn("milestones", json.loads(get("/data")))
        for path, headers, code in (("/data", {"Host": "evil.example"}, 403), ("/../lv.json", {}, 404)):
            with self.assertRaises(urllib.error.HTTPError) as e:
                get(path, **headers)
            self.assertEqual(code, e.exception.code)
            e.exception.close()


if __name__ == "__main__":
    unittest.main()
