import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, tempfile, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_env", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_env", l)); l.exec_module(T)


class EnvMd(unittest.TestCase):
    """G: .hivemux/env.md (addresses, how to get in, logins) is in every role's start text; without it nothing changes."""
    def test_every_role_gets_it_and_a_long_one_is_cut(self):
        with tempfile.TemporaryDirectory() as d:
            team = T.load(os.path.join(os.path.dirname(BIN), "share", "teams", "web-app"))
            self.assertNotIn("## Environment", T.build_prompt("p", d, team, team["role"][0]))
            os.makedirs(T.team_dir(d), exist_ok=True)
            open(os.path.join(T.team_dir(d), "env.md"), "w").write("staging: https://stg.example.test\nlogin: see vault\n")
            for r in team["role"]:
                t = T.build_prompt("p", d, team, r)
                self.assertIn("staging: https://stg.example.test", t)
                self.assertNotIn("cut at", t)
            open(os.path.join(T.team_dir(d), "env.md"), "w").write("x" * (T.ENV_MAX + 50))
            self.assertIn("cut at", T.build_prompt("p", d, team, team["role"][0]))


if __name__ == "__main__":
    unittest.main()
