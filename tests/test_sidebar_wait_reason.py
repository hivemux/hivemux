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


def card_text(wait):
    now = int(time.time())
    p = {"pane_id": "%1", "session_name": "proj", "@claude_state": "wait",
         "@claude_state_at": str(now - 60), "pane_title": "", "window_name": "w1",
         "@claude_wait": wait}
    lines, _ = sv.render([p], "", 60, 20)
    return re.sub(r"\x1b\[[0-9;]*m", "", "\n".join(str(x) for x in lines))


class WaitReasonTest(unittest.TestCase):
    def test_reason_shown_under_the_line(self):
        self.assertIn("approve · Run the build", card_text("approve\tBash\tRun the build"))
        self.assertIn("plan", card_text("plan\tExitPlanMode\t"))
        self.assertIn("question · Which db?", card_text("ask\tAskUserQuestion\tWhich db?"))
        self.assertIn("error · rate limited", card_text("error\t\trate limited"))

    def test_file_edit_shows_file_name_only(self):
        self.assertIn("approve · app.py", card_text("approve\tEdit\t/src/deep/app.py"))
        self.assertNotIn("/src/deep", card_text("approve\tEdit\t/src/deep/app.py"))


if __name__ == "__main__":
    unittest.main()
