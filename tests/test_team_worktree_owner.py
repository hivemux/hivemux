"""A role's own team-<id> worktree (made by team up) belongs to that role, with no registry line."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, tempfile, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")


def load():
    import sys
    sys.path.insert(0, BIN)
    loader = importlib.machinery.SourceFileLoader("hivemux_team", os.path.join(BIN, "hivemux-team"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team", loader))
    loader.exec_module(m)
    return m


class Owner(unittest.TestCase):
    def test_team_worktree_is_owned_by_its_role(self):
        m = load()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
            wt = os.path.join(d, "wt")
            os.makedirs(wt)
            team = {"role": [{"id": "dev1"}, {"id": "dev2"}]}
            with mock.patch.object(m, "worktree_of", side_effect=lambda f, r: wt if r["id"] == "dev1" else os.path.join(d, "none")):
                self.assertEqual(m.registry_owners(d, team), {os.path.realpath(wt): "dev1"})


if __name__ == "__main__":
    unittest.main()
