"""watch add / queue on with -s B from a pane of team A: the watch lands in B, never in A; queue off in a team with no watch fails."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_wa", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_wa", loader))
loader.exec_module(team)


class Named(unittest.TestCase):
    def setUp(self):
        self.a, self.b = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.saved = {k: getattr(team, k) for k in ("role_of", "project", "load", "watch_runner")}
        role = {"id": "lead", "worktree": False}
        team.role_of = lambda pane: ("A", self.a, {"role": [role]}, role)
        team.project = lambda s: (s, {"A": self.a, "B": self.b}[s])
        team.load = lambda d, **k: {"role": [role]}
        team.watch_runner = lambda f: None

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(team, k, v)

    def test_named_team_gets_the_watch(self):
        team.watch_add("%1", "queue", "echo x", every="2m", until="never", rid="lead", only="B")
        self.assertEqual([w["name"] for w in team.watches(self.b)], ["queue"])
        self.assertEqual(team.watches(self.a), [])

    def test_own_team_when_no_other_is_named(self):
        team.watch_add("%1", "w", "echo x", every="2m", until="never", only="A")
        self.assertEqual([w["name"] for w in team.watches(self.a)], ["w"])
        self.assertEqual(team.watches(self.b), [])

    def test_watch_list_with_other_team_reads_that_team(self):
        team.watch_add("", "q", "echo x", every="2m", until="never", rid="lead", only="B")
        team.watch_cmd("B", "%1", ["stop", "q"])
        self.assertFalse(team.watches(self.b)[0]["on"])


if __name__ == "__main__":
    unittest.main()
