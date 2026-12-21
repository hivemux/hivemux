import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_bd", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_bd", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class BoardDoneTest(unittest.TestCase):
    def test_count_comes_from_headings(self):
        with tempfile.TemporaryDirectory() as d:
            tdir = team.team_dir(d)
            os.makedirs(tdir)
            open(os.path.join(tdir, "team.toml"), "w").write('[[role]]\nid = "planner"\nname = "기획"\n')
            open(os.path.join(tdir, "questions.md"), "w").write(
                "## 기획 · 1 (답변함 · 12월 08일 13:16)\n1. a\n\n## 기획 · 2 (waiting for an answer)\n1. b\n\n"
                "## 기획 · 3 (답을 기다림)\n1. c\n\n## perf · 4 (answered)\n")
            line = team.board_done_line("s", d)
            self.assertIn("2", line)
            self.assertTrue(line.startswith("Board updated"))


if __name__ == "__main__":
    unittest.main()
