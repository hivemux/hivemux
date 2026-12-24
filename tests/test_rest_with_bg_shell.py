"""A role whose turn is over with only background shells left (state run, bg "0 N") counts as resting: inbox text is typed.
A real turn (run, bg "0 0") or a live subagent (run, bg "1 0") still holds it."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, subprocess, sys, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
import hivemux_type as T
loader = importlib.machinery.SourceFileLoader("hivemux_team_rbs", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_rbs", loader))
loader.exec_module(team)


def fake_tmux(state, bg):
    def f(*a):
        if a[:2] == ("show", "-pqv"):
            return {"@claude_state": state, "@claude_bg": bg}.get(a[-1], "") + "\n"
        return ""
    return f


class RestWithBgShell(unittest.TestCase):
    def typed(self, state, bg):
        sent = []
        with mock.patch.object(T, "tmux", fake_tmux(state, bg)), mock.patch.object(T, "prompt_free", return_value=True), \
             mock.patch.object(T.hivemux_ident, "stale_context", return_value=False), mock.patch.object(T, "mark_typed"), \
             mock.patch.object(T, "on_screen", return_value=False), mock.patch.object(T.time, "sleep"), \
             mock.patch.object(T.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)), \
             mock.patch.object(T, "send", side_effect=lambda pane, text, **k: sent.append(text) or True):
            T.type_in("%5", "[m1] hi", free=True)
        return bool(sent)

    def test_typed_when_only_bg_shells_remain(self):
        self.assertTrue(self.typed("run", "0 1"))

    def test_held_in_a_real_turn_or_with_a_subagent(self):
        self.assertFalse(self.typed("run", "0 0"))
        self.assertFalse(self.typed("run", ""))
        self.assertFalse(self.typed("run", "1 1"))

    def test_idle_still_typed(self):
        self.assertTrue(self.typed("idle", "0 0"))

    def resting(self, state, bg):
        pane = {"role": "qa", "cmd": "node", "pane": "%5", "state": state}
        with mock.patch.object(team, "panes", return_value=[pane]), mock.patch.object(team, "tmux", fake_tmux(state, bg)):
            return team.inbox_resting("s")("qa")

    def test_resting_for_inbox_delivery(self):
        self.assertTrue(self.resting("run", "0 1"))
        self.assertTrue(self.resting("idle", ""))
        self.assertFalse(self.resting("run", "0 0"))
        self.assertFalse(self.resting("run", "2 1"))


if __name__ == "__main__":
    unittest.main()
