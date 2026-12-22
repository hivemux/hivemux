"""Two repos with one label (same folder name, or session name) never share worktree places; a foreign directory is not reused."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
import hivemux_ident
loader = importlib.machinery.SourceFileLoader("hivemux_team_wl", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_wl", loader))
loader.exec_module(team)


def repo(path):
    os.makedirs(path)
    subprocess.run(["git", "init", "-q", path], check=True)
    subprocess.run(["git", "-C", path, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "x"], check=True)


class Collide(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.a, self.b = os.path.join(self.tmp, "x", "app"), os.path.join(self.tmp, "y", "app")
        repo(self.a), repo(self.b)
        self.root = os.path.join(self.tmp, "wts")
        self.saved = (team.worktrees_root, team.old_worktrees_root, os.environ.get("XDG_DATA_HOME"), team.project_label)
        team.worktrees_root, team.old_worktrees_root = (lambda: self.root), (lambda: "")
        os.environ["XDG_DATA_HOME"] = os.path.join(self.tmp, "data")

    def tearDown(self):
        team.worktrees_root, team.old_worktrees_root, x, team.project_label = self.saved
        if x is None:
            del os.environ["XDG_DATA_HOME"]
        else:
            os.environ["XDG_DATA_HOME"] = x

    def test_same_basename_gets_its_own_place(self):
        role = {"id": "dev", "worktree": True}
        pa = team.ensure_worktree(self.a, role)
        self.assertTrue(pa.startswith(os.path.join(self.root, "app") + os.sep))
        self.assertNotEqual(team.project_label(self.b), "app")
        pb = team.ensure_worktree(self.b, role)
        self.assertNotEqual(pa, pb)
        self.assertEqual(hivemux_ident.common_dir(pb), os.path.join(self.b, ".git"))
        self.assertEqual(team.project_label(self.a), "app")          # the first keeps its name

    def test_a_foreign_directory_is_not_reused(self):
        role = {"id": "dev", "worktree": True}
        foreign = os.path.join(self.root, "app", "team-dev")
        subprocess.run(["git", "-C", self.b, "worktree", "add", "-q", "-b", "other", foreign], check=True)
        team.project_label = lambda f: "app"                          # a label that was handed out wrongly
        with self.assertRaises(SystemExit):
            team.ensure_worktree(self.a, role)


if __name__ == "__main__":
    unittest.main()
