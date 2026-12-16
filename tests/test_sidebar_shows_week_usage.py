import importlib.util
import os
import re
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
os.environ.setdefault("HIVEMUX_LANG", "en")
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view_usage", os.path.join(BIN, "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


class WeekUsageInSidebarTest(unittest.TestCase):
    def test_each_account_week_percent_is_drawn(self):
        with tempfile.TemporaryDirectory() as tmp:
            limits = os.path.join(tmp, "limits")
            os.makedirs(limits)
            os.makedirs(os.path.join(tmp, "accounts", "work"))
            now = str(int(time.time()))
            for name, week, five in (("default", "42", "7"), ("work", "83", "12")):
                with open(os.path.join(limits, name + ".tsv"), "w") as f:
                    f.write("\t".join([week, "2099-01-01T00:00:00Z", five, "2099-01-01T00:00:00Z", now]) + "\n")
            old = sv.LIMITS, list(sv._limits)
            self.addCleanup(lambda: (setattr(sv, "LIMITS", old[0]), sv._limits.__setitem__(slice(None), old[1])))
            sv.LIMITS = limits
            sv._limits[:] = [0.0, []]
            item = {"pane_id": "%1", "session_name": "proj", "@claude_state": "run",
                    "@claude_state_at": str(int(time.time())), "pane_title": "", "window_name": "w1"}
            lines, _ = sv.render([item], "%1", 80, 40)
            text = re.sub(r"\x1b\[[0-9;]*m", "", "\n".join(str(x) for x in lines))
            self.assertIn("Usage", text)
            rows = [l for l in text.splitlines() if "default" in l and "work" in l] or text.splitlines()
            joined = "\n".join(rows)
            for want in ("default", " 42%", "work", " 83%"):
                self.assertIn(want, joined)


if __name__ == "__main__":
    unittest.main()
