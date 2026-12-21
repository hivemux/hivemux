"""The team page's worktree card: the project's checkouts from the cached `hivemux worktree status --json`."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, sys, tempfile, time, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_wtv", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)


class ViewTest(unittest.TestCase):
    def test_only_this_projects_rows_counted(self):
        d = tempfile.mkdtemp()
        folder, other = os.path.join(d, "proj"), os.path.join(d, "other")
        os.makedirs(os.path.join(d, "data", "hivemux"))
        rows = [{"path": f"{folder}/worktrees/a", "size": 1.5, "flags": ["stale"], "why": []},
                {"path": f"{folder}/worktrees/b", "size": 0.5, "flags": [], "why": ["something is running in it: pid 9 (vite, port 5173, 2h)"]},
                {"path": f"{d}/wt/proj/c", "size": 1.0, "flags": [], "why": []},
                {"path": f"{other}/worktrees/x", "size": 9.0, "flags": ["stale"], "why": []}]
        json.dump({"worktrees": rows}, open(os.path.join(d, "data", "hivemux", "worktree-status.json"), "w"))
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": os.path.join(d, "data"), "HIVEMUX_WORKTREES": os.path.join(d, "wt")}), \
             mock.patch.object(team, "project_label", return_value="proj"), mock.patch.object(team.subprocess, "Popen") as run:
            v = team.worktrees_view(folder)
        run.assert_not_called()                         # fresh cache: no refresh
        self.assertEqual((v["count"], v["size"]), (3, 3.0))
        self.assertEqual([r["path"] for r in v["removable"]], [f"{folder}/worktrees/a"])
        self.assertIn("pid 9", v["held"][0]["why"])


if __name__ == "__main__":
    unittest.main()
