"""A role taken out of the team takes its Claude window with it, and a window that still carries a role the team no longer has
(taken out by hand, or by an older hivemux) is found and can be closed. The windows used to stay: plain windows with a role's name."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_rw", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_rw", l)); l.exec_module(T)


class RoleWindows(unittest.TestCase):
    def setUp(self):
        self.saved = (T.panes, T.project, T.load, T.subprocess.run)
        self.addCleanup(lambda: (setattr(T, "panes", self.saved[0]), setattr(T, "project", self.saved[1]), setattr(T, "load", self.saved[2]), setattr(T.subprocess, "run", self.saved[3])))
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.closed = []
        T.project = lambda s: ("p", self.d)
        T.load = lambda d, **k: {"role": [{"id": "planner"}, {"id": "dev"}]}
        T.panes = lambda s: [{"pane": "%1", "window": "기획", "role": "planner", "cmd": "claude"},
                             {"pane": "%2", "window": "마케팅", "role": "marketer", "cmd": "claude"},
                             {"pane": "%3", "window": "마케팅2", "role": "marketer", "cmd": "zsh"},
                             {"pane": "%4", "window": "shell", "role": "", "cmd": "zsh"}]
        class R:
            stdout = ""
        def run(cmd, **k):
            if "hivemux-close-claude" in cmd[0]:
                self.closed.append(cmd[-1])
            return R()
        T.subprocess.run = run

    def test_orphans_are_the_windows_of_roles_the_team_lacks_shells_included(self):
        self.assertEqual([o["pane"] for o in T.orphans("p")], ["%2", "%3"])

    def test_close_orphans_closes_exactly_those(self):
        T.close_orphans("p")
        self.assertEqual(sorted(self.closed), ["%2", "%3"])

    def test_close_role_windows_only_the_roles_asked(self):
        self.assertEqual(T.close_role_windows("p", {"planner"}), 1)
        self.assertEqual(self.closed, ["%1"])


if __name__ == "__main__":
    unittest.main()
