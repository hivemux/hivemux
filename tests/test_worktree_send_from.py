import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_worktree_sf", os.path.join(BIN, "hivemux-worktree"))
wt = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_worktree_sf", loader))
loader.exec_module(wt)


class SendFrom(unittest.TestCase):
    """Tidy's messages are a tool speaking: --from hivemux, so team send never refuses them (no pane) nor calls them user"""

    def sent(self, fn, *a):
        with mock.patch.object(wt, "project_name", return_value="acme"), mock.patch.object(wt, "lead_of", return_value="lead"), \
             mock.patch.object(wt.subprocess, "run") as run:
            fn(*a)
        return run.call_args[0][0]

    def test_owner_note_and_lead_message_say_from_hivemux(self):
        for cmd in (self.sent(wt.notify_owner, "/m", {"role": "dev"}, "x"), self.sent(wt.tell_lead, "/m", "x")):
            self.assertEqual(cmd[cmd.index("--from") + 1], "hivemux")


if __name__ == "__main__":
    unittest.main()
