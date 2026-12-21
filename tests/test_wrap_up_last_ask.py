"""A role past its diet line whose turns end on background shells is asked to wrap up twice; at twice its line once more, the last time."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, time, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_wrap", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)


class WrapTest(unittest.TestCase):
    def run_wrap(self, n, times):
        opts = {"@hivemux-diet-wrap": f"{int(time.time()) - team.WRAP_AGAIN - 1} {times}"}

        def tmux(*a):
            if a[0] == "show":
                return opts.get(a[-1], "")
            if a[0] == "set":
                opts[a[-2]] = a[-1]
            return ""
        with mock.patch.object(team, "tmux", tmux), mock.patch.object(team, "diet_line", return_value=100_000), \
             mock.patch.object(team, "prompt_free", return_value=True), mock.patch.object(team, "watched", return_value=False), \
             mock.patch.object(team, "type_in") as t:
            team.wrap_up("%1", "/f", {"id": "dev"}, n, "wrap", False)
            return t

    def test_after_two_asks_no_more_below_twice_the_line(self):
        self.run_wrap(150_000, team.WRAP_ASKS).assert_not_called()

    def test_twice_the_line_gets_one_last_ask(self):
        t = self.run_wrap(200_000, team.WRAP_ASKS)
        self.assertIn("last ask", t.call_args[0][1])
        self.run_wrap(250_000, team.WRAP_ASKS + 1).assert_not_called()


if __name__ == "__main__":
    unittest.main()
