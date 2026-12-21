"""Roles of a team with a queue are told to ship through it and run only related tests; others are not told."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, tempfile, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_q", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_q", l)); l.exec_module(T)


class QueuePrompt(unittest.TestCase):
    def test_queue_section_only_with_a_queue(self):
        with tempfile.TemporaryDirectory() as d:
            team = T.load(os.path.join(os.path.dirname(BIN), "share", "teams", "web-app"))
            r = team["role"][0]
            self.assertNotIn("## Shipping (queue)", T.build_prompt("p", d, team, r))
            team["queue"] = {"test": "npm test"}
            text = T.build_prompt("p", d, team, r)
            self.assertIn("## Shipping (queue)", text)
            self.assertIn("run only the tests related to what you changed", text)
            self.assertIn("One task, one turn", text)
            self.assertNotIn("Generated files", text)
            team["queue"]["generated"] = ["dist/*", "*.lock"]
            self.assertIn("Generated files (dist/* *.lock) are left out", T.build_prompt("p", d, team, r))


if __name__ == "__main__":
    unittest.main()
