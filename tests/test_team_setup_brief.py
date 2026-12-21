import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, tempfile, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_b", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_b", l)); l.exec_module(T)


class SetupBrief(unittest.TestCase):
    def test_saved_and_pointed_to_by_every_role(self):
        with tempfile.TemporaryDirectory() as d:
            T.save_setup(d, {"asks": ["AWS and Terraform, all features"], "analysis": "6 roles: lead, infra, ..."})
            text = open(T.setup_path(d)).read()
            self.assertIn("AWS and Terraform", text)
            self.assertIn("6 roles", text)
            team = T.load(os.path.join(os.path.dirname(BIN), "share", "teams", "web-app"))
            for r in team["role"]:
                self.assertIn(T.setup_path(d), T.build_prompt("p", d, team, r))
            os.remove(T.setup_path(d))
            self.assertNotIn("setup.md", T.build_prompt("p", d, team, team["role"][0]))

    def test_nothing_without_analysis(self):
        with tempfile.TemporaryDirectory() as d:
            T.save_setup(d, {"asks": ["x"], "analysis": ""})
            self.assertFalse(os.path.exists(T.setup_path(d)))


if __name__ == "__main__":
    unittest.main()
