"""After tmux restarted nothing pins the project's folder; a shell that had gone into a worktree must not make the
project look like it has no team: the folder that holds the team wins."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_f", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_f", l)); l.exec_module(T)


class FolderOf(unittest.TestCase):
    def test_team_folder_beats_an_earlier_shell_in_a_worktree(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        proj, wt = os.path.join(d, "proj"), os.path.join(d, "proj", "worktrees", "x", "repo")
        os.makedirs(os.path.join(proj, ".hivemux")); os.makedirs(wt)
        open(os.path.join(proj, ".hivemux", "team.toml"), "w").write("")
        # session, pinned, session_path, window, pane, title, role, claude cwd, pane path
        rows = [["s", "", d, "1", "1", "", "", "", wt], ["s", "", d, "2", "1", "", "", "", proj]]
        self.assertEqual(T.folder_of("s", rows), proj)

    def test_home_shells_only_do_not_take_another_projects_session_path(self):
        home, other = os.path.expanduser("~"), "/Users/x/other-project"
        rows = [["appcon", "", other, "1", "1", "", "", "", home], ["appcon", "", other, "1", "2", "", "", "", home]]
        self.assertEqual(T.folder_of("appcon", rows), "")
        self.assertEqual(T.folder_of("other-project", [["other-project", "", other, "1", "1", "", "", "", home]]), other)

    def test_unknown_folder_has_no_team_dir_in_the_cwd(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, ".hivemux")); open(os.path.join(d, ".hivemux", "team.toml"), "w").write("")
        old = os.getcwd(); os.chdir(d); self.addCleanup(os.chdir, old)
        self.assertFalse(os.path.isfile(os.path.join(T.team_dir(""), "team.toml")))
        self.assertIsNone(T.find_team(""))   # root, not the cwd


if __name__ == "__main__":
    unittest.main()


class Pinned(unittest.TestCase):
    def test_pin_in_the_file_survives_a_tmux_restart(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        old = os.environ.get("XDG_DATA_HOME")
        os.environ["XDG_DATA_HOME"] = os.path.join(d, "data")
        self.addCleanup(lambda: os.environ.__setitem__("XDG_DATA_HOME", old) if old else os.environ.pop("XDG_DATA_HOME", None))
        saved = T.tmux
        T.tmux = lambda *a: ""
        self.addCleanup(setattr, T, "tmux", saved)
        proj, wt = os.path.join(d, "proj"), os.path.join(d, "proj", "worktrees", "x")
        os.makedirs(os.path.join(proj, ".hivemux")); os.makedirs(wt)
        open(os.path.join(proj, ".hivemux", "team.toml"), "w").write("")
        T.pin_folder("s", proj)
        rows = [["s", "", d, "1", "1", "", "", "", wt]]       # tmux's own pin is gone; the shell is in a worktree
        self.assertEqual(T.folder_of("s", rows), proj)
        self.assertEqual(T.folder_of("other", [["other", "", d, "1", "1", "", "", "", d]]), d)   # another name: not taken
