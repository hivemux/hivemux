import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_webapp", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_webapp", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)

WEBAPP = os.path.join(HERE, "..", "share", "teams", "web-app")


class WebAppLeadBoardTest(unittest.TestCase):
    def setUp(self):
        self.t = team.load(WEBAPP)

    def test_lead_has_no_board_file(self):
        lead = next(r for r in self.t["role"] if r["lead"])
        self.assertNotIn("board.md", lead["owns"])
        prompt = team.build_prompt("proj", "/tmp/proj", self.t, lead)
        self.assertNotIn("docs/board.md", prompt)

    def test_readonly_role_may_keep_check_scripts(self):
        ro = next(r for r in self.t["role"] if r["readonly"])
        prompt = team.build_prompt("proj", "/tmp/proj", self.t, ro)
        self.assertIn("check scripts", prompt)


if __name__ == "__main__":
    unittest.main()
