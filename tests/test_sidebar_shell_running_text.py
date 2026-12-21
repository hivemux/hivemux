import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import re
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
os.environ["HIVEMUX_LANG"] = "en"
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view", os.path.join(BIN, "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


def card_text(busy_ago):
    now = int(time.time())
    p = {"pane_id": "%1", "session_name": "proj", "@claude_state": "run",
         "@claude_state_at": str(now - 60), "pane_title": "", "window_name": "w1",
         "@claude_bg": "0 1", "@claude_bg_what": "npm run build",
         "@claude_bg_cpu": f"10|{now}|{now - busy_ago}|0"}
    lines, _ = sv.render([p], "", 60, 20)
    return re.sub(r"\x1b\[[0-9;]*m", "", "\n".join(str(x) for x in lines))


class ShellCardTextTest(unittest.TestCase):
    def test_running_shell_says_shell_running(self):
        self.assertIn("shell running", card_text(10))

    def test_quiet_shell_says_shell_quiet(self):
        self.assertIn("shell quiet", card_text(3600))


if __name__ == "__main__":
    unittest.main()
