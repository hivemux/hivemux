"""After tmux restarted, a pane whose Claude had never been asked anything (no recorded folder, a new conversation id,
the pane's role marks gone) still comes back as its team's role: the folder is where the pane is, the role is the
window's name."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_r", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_r", l)); l.exec_module(T)


class LostMarks(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.folder = self.d
        self.saved = (T.tmux, T.find_team, T.load, T.sessions, T.mark, T.flags, T.lang)
        self.addCleanup(lambda: (setattr(T, "tmux", self.saved[0]), setattr(T, "find_team", self.saved[1]), setattr(T, "load", self.saved[2]),
                                 setattr(T, "sessions", self.saved[3]), setattr(T, "mark", self.saved[4]), setattr(T, "flags", self.saved[5]), setattr(T, "lang", self.saved[6])))
        self.window, self.marked = "조사", []
        team = {"role": [{"id": "researcher", "name": "조사"}, {"id": "planner", "name": "기획"}, {"id": "dev", "name": "개발"}]}

        def tmux(*a):
            f = a[-1]
            return {"#{pane_current_path}": self.folder, "#{window_name}": self.window, "#{session_name}": "sess"}.get(f, "")
        T.tmux, T.lang = tmux, lambda: "ko"
        T.find_team = lambda cwd: self.folder if cwd == self.folder else ""
        T.load, T.sessions = (lambda d: team), (lambda f: {})
        T.mark = lambda pane, folder, team, role: self.marked.append(role["id"])
        T.flags = lambda *a: ["--flag"]

    def test_empty_folder_and_unknown_id_use_the_pane_place_and_window_name(self):
        self.assertEqual(T.resume_args("%1", "new-id", ""), "--flag")
        self.assertEqual(self.marked, ["researcher"])

    def test_a_window_that_is_no_role_stays_out(self):
        self.window = "마케팅"
        self.assertEqual(T.resume_args("%1", "new-id", ""), "")
        self.assertEqual(self.marked, [])

    def test_a_lead_star_in_the_window_name_is_ignored(self):
        self.window = "⭐ 기획"
        T.resume_args("%1", "new-id", "")
        self.assertEqual(self.marked, ["planner"])


class TeamFromSessionNotCwd(LostMarks):
    def test_cwd_in_another_team_is_refused(self):
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other, True)
        os.makedirs(os.path.join(self.folder, ".hivemux")); open(os.path.join(self.folder, ".hivemux", "team.toml"), "w").close()
        os.makedirs(os.path.join(other, ".hivemux")); open(os.path.join(other, ".hivemux", "team.toml"), "w").close()
        T.find_team = lambda cwd: cwd if os.path.isfile(os.path.join(cwd, ".hivemux", "team.toml")) else ""
        saved = T.folder_of
        self.addCleanup(setattr, T, "folder_of", saved)
        T.folder_of = lambda s: self.folder
        self.assertEqual(T.resume_args("%1", "new-id", other), "")      # the pane's session is one team, the cwd another
        self.assertEqual(self.marked, [])
        self.assertEqual(T.resume_args("%1", "new-id", self.folder), "--flag")


if __name__ == "__main__":
    unittest.main()
