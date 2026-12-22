"""project() without -s finds the caller's team (its pane, else the team of its folder); never the tmux client's current session."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_pc", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_pc", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class Caller(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.a, self.b, self.none = (os.path.join(self.tmp, n) for n in ("a", "b", "none"))
        for d in (self.a, self.b):
            os.makedirs(os.path.join(d, ".hivemux"))
            open(os.path.join(d, ".hivemux", "team.toml"), "w").close()
        os.makedirs(self.none)
        self.saved = (team.tmux, team.folders, team.folder_of, os.getcwd(), os.environ.pop("TMUX_PANE", None))
        def fake(*a):
            if a[:2] == ("display", "-p") and "-t" not in a:
                return "B\n"            # the client is looking at team B
            if a[:3] == ("display", "-p", "-t"):
                return {"%a": "A\n", "%b": "B\n"}.get(a[3], "")
            return ""
        team.tmux = fake
        team.folders = lambda: {"A": self.a, "B": self.b}
        team.folder_of = lambda s: {"A": self.a, "B": self.b}.get(s, "")

    def tearDown(self):
        team.tmux, team.folders, team.folder_of, cwd, pane = self.saved
        os.chdir(cwd)
        if pane:
            os.environ["TMUX_PANE"] = pane

    def test_folder_of_a_team_gives_that_team_not_the_clients_session(self):
        os.chdir(self.a)
        self.assertEqual(team.project(None), ("A", self.a))

    def test_a_pane_gives_its_own_session(self):
        os.chdir(self.none)
        os.environ["TMUX_PANE"] = "%a"
        try:
            self.assertEqual(team.project(None)[0], "A")
        finally:
            del os.environ["TMUX_PANE"]

    def test_a_worktree_of_a_team_gives_that_team(self):
        subprocess.run(["git", "init", "-q", self.a], check=True)
        subprocess.run(["git", "-C", self.a, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        wt = os.path.join(self.tmp, "wt")
        subprocess.run(["git", "-C", self.a, "worktree", "add", "-q", wt], check=True)
        os.chdir(wt)
        self.assertEqual(team.project(None), ("A", self.a))

    def test_no_pane_and_no_team_folder_is_an_error(self):
        os.chdir(self.none)
        with self.assertRaises(SystemExit):
            team.project(None)


if __name__ == "__main__":
    unittest.main()
