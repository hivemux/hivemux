"""S2: a renamed check says so (watch add --replaces <old>): its pass closes the old one's open fail / not-yet, along the chain,
same team, exact names. Without the flag nothing is linked; an unknown name is a loud error that adds nothing."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_wr", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_wr", loader))
loader.exec_module(team)


class Replaces(unittest.TestCase):
    def setUp(self):
        self.a, self.b = tempfile.mkdtemp(), tempfile.mkdtemp()
        for d in (self.a, self.b):
            self.addCleanup(shutil.rmtree, d, True)
        self.saved = {k: getattr(team, k) for k in ("role_of", "project", "load", "watch_runner")}
        role = {"id": "lead", "worktree": False}
        team.role_of = lambda pane: None
        team.project = lambda s: (s, {"A": self.a, "B": self.b}[s])
        team.load = lambda d, **k: {"role": [role]}
        team.watch_runner = lambda f: None

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(team, k, v)

    def add(self, name, run, team_="A", **kw):
        team.watch_add("", name, run, every="2m", until="never", rid="lead", only=team_, **kw)

    def read(self, name, folder=None):
        return team._watch_read(os.path.join(team.watch_dir(folder or self.a), name + ".json"))

    def run_once(self, name, folder=None):
        folder = folder or self.a
        path = os.path.join(team.watch_dir(folder), name + ".json")
        team._watch_once(folder, path, int(time.time()) + 10)
        return self.read(name, folder)

    def test_a_pass_of_the_renamed_check_closes_the_old_fail(self):
        self.add("smoke", "echo broken; exit 1")
        self.assertTrue(self.run_once("smoke")["fail_since"])
        self.add("smoke-v2", "true", replaces="smoke")
        self.assertEqual(self.read("smoke-v2")["replaces"], "smoke")
        self.assertTrue(self.read("smoke")["fail_since"])            # linking alone closes nothing
        self.run_once("smoke-v2")
        old = self.read("smoke")
        self.assertEqual((old["fail_since"], old["last"]["how"], old["on"]), (0, "replaced", False))

    def test_without_replaces_the_old_fail_stays_open(self):
        self.add("smoke", "exit 1")
        self.run_once("smoke")
        self.add("smoke-v2", "true")
        self.run_once("smoke-v2")
        self.assertTrue(self.read("smoke")["fail_since"])

    def test_an_unknown_old_name_is_loud_and_adds_nothing(self):
        with self.assertRaises(SystemExit):
            self.add("smoke-v2", "true", replaces="smok")
        self.assertIsNone(self.read("smoke-v2"))
        with self.assertRaises(SystemExit):
            self.add("smoke-v2", "true", replaces="smoke-v2")

    def test_a_fail_or_not_yet_of_the_new_one_closes_nothing(self):
        self.add("smoke", "exit 1")
        self.run_once("smoke")
        self.add("smoke-v2", "exit 3", replaces="smoke")
        self.run_once("smoke-v2")
        self.assertTrue(self.read("smoke")["fail_since"])
        self.add("smoke-v3", "exit 1", replaces="smoke")
        self.run_once("smoke-v3")
        self.assertTrue(self.read("smoke")["fail_since"])

    def test_the_chain_is_followed_forward(self):
        self.add("c1", "exit 1")
        self.run_once("c1")
        self.add("c2", "true", replaces="c1")                        # c2 never ran
        self.add("c3", "true", replaces="c2")
        self.run_once("c3")
        self.assertEqual((self.read("c1")["fail_since"], self.read("c1")["on"]), (0, False))

    def test_only_this_teams_watch_of_that_name_is_closed(self):
        self.add("smoke", "exit 1", "A")
        self.add("smoke", "exit 1", "B")
        self.run_once("smoke", self.a)
        self.run_once("smoke", self.b)
        self.add("smoke-v2", "true", "B", replaces="smoke")
        self.run_once("smoke-v2", self.b)
        self.assertEqual(self.read("smoke", self.b)["fail_since"], 0)
        self.assertTrue(self.read("smoke", self.a)["fail_since"])


if __name__ == "__main__":
    unittest.main()
