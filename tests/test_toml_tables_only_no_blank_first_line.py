"""A team.toml rewrite holding only tables must not start with a blank line."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


def load():
    sys.path.insert(0, BIN)
    try:
        ld = importlib.machinery.SourceFileLoader("hivemux_team_tomlblank", os.path.join(BIN, "hivemux-team"))
        m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_tomlblank", ld))
        ld.exec_module(m)
        return m
    finally:
        sys.path.remove(BIN)


class TomlTablesOnly(unittest.TestCase):
    def test_tables_only(self):
        m = load()
        self.assertEqual(m.toml_dumps({"queue": {"batch": 3}}), "[queue]\nbatch = 3\n")
        self.assertEqual(m.toml_dumps({"r": [{"a": 1}]}), "[[r]]\na = 1\n")
        self.assertEqual(m.toml_dumps({"a": 1, "q": {"b": 2}}), "a = 1\n\n[q]\nb = 2\n")


if __name__ == "__main__":
    unittest.main()
