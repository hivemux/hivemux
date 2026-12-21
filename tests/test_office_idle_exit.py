import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import time
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_office_idle", os.path.join(BIN, "hivemux-office"))
office = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(office)


class IdleExitTest(unittest.TestCase):
    def test_waits_longer_only_after_a_browser_window_was_opened(self):
        with tempfile.TemporaryDirectory() as d:
            office.BROWSER_FILE = os.path.join(d, "browser-window")
            self.assertEqual(office.idle_limit(), office.IDLE_EXIT)
            office.mark_browser_window.__globals__["OFFICE_DIR"] = d
            office.mark_browser_window()
            self.assertEqual(office.idle_limit(), office.IDLE_BROWSER)
            self.assertEqual(office.idle_limit(time.time() + office.BROWSER_FOR + 5), office.IDLE_EXIT)

    def test_page_polls_are_timed_on_a_clock_that_skips_sleep(self):
        src = open(os.path.join(BIN, "hivemux-office")).read()
        self.assertNotIn("Handler.last = time.time()", src)
        self.assertIn("time.monotonic() - Handler.last", src)


if __name__ == "__main__":
    unittest.main()
