import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view_notify", os.path.join(HERE, "..", "bin", "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


def pane(state, at):
    return {"pane_id": "%1", "window_id": "@1", "session_name": "proj", "@claude_name": "Fix login",
            "@claude_state": state, "@claude_state_at": at}


class NotifyTest(unittest.TestCase):
    def poll_sequence(self, states):
        """Feed the sidebar's notifier one poll per state; return the desktop notices (OSC 777) it sent."""
        sent_osc = []
        old_tmux, old_raw = sv.tmux, sv.send_raw
        sv.tmux = lambda *a: ""            # no client looks at the window; no terminal titles
        sv.send_raw = sent_osc.append
        try:
            seen, sent = {}, {}
            for i, st in enumerate(states):
                sv.notify_changes([pane(st, str(100 + i))], seen, sent, 1000.0 + 100 * i, True)
        finally:
            sv.tmux, sv.send_raw = old_tmux, old_raw
        return sent_osc

    def test_desktop_notice_when_task_needs_input_then_finishes(self):
        out = self.poll_sequence(["run", "wait", "run", "done"])
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0], "\x1b]777;notify;Fix login;proj · %s\x07" % sv.STATE_TEXT["wait"])
        self.assertEqual(out[1], "\x1b]777;notify;Fix login;proj · %s\x07" % sv.STATE_TEXT["done"])

    def test_no_notice_while_task_just_runs(self):
        self.assertEqual(self.poll_sequence(["run", "run", "run"]), [])


if __name__ == "__main__":
    unittest.main()
