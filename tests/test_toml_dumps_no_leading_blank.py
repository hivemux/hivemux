"""team.toml written with only tables must not start with a blank line."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
P = os.path.join(os.path.dirname(__file__), "..", "bin", "hivemux-team")


class TomlDumpsTest(unittest.TestCase):
    def test_no_leading_blank(self):
        ld = importlib.machinery.SourceFileLoader("hivemux_team_t", P)
        m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_t", ld))
        ld.exec_module(m)
        self.assertEqual(m.toml_dumps({"queue": {"batch": 3}}), "[queue]\nbatch = 3\n")
        self.assertEqual(m.toml_dumps({"a": 1, "queue": {"batch": 3}}), "a = 1\n\n[queue]\nbatch = 3\n")


if __name__ == "__main__":
    unittest.main()
