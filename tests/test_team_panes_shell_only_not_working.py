import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_shell", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_shell", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


def fake_tmux(rows):
    """A tmux that answers list-panes: each row maps a format field name to its value."""
    def tmux(*a):
        if a and a[0] == "list-panes":
            fmt = a[a.index("-F") + 1]
            names = [f[2:-1] for f in fmt.split("\t")]
            return "\n".join("\t".join(r.get(n, "") for n in names) for r in rows) + "\n"
        return ""
    return tmux


class PanesShellOnlyTest(unittest.TestCase):
    def states(self, bg, state="run"):
        rows = [{"pane_id": "%1", "@claude_state": state, "@claude_bg": bg, "@hivemux-role": "dev"}]
        saved = team.tmux
        team.tmux = fake_tmux(rows)
        try:
            return team.panes("s")[0]["state"]
        finally:
            team.tmux = saved

    def test_only_shells_left_is_not_working(self):
        self.assertNotEqual(self.states("0 2"), "run")

    def test_subagents_or_nothing_still_working(self):
        self.assertEqual(self.states("1 2"), "run")
        self.assertEqual(self.states(""), "run")

    def test_other_states_untouched(self):
        self.assertEqual(self.states("0 2", "wait"), "wait")


if __name__ == "__main__":
    unittest.main()
