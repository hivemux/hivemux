import tests  # noqa: F401
import os
import re
import subprocess
import unittest

HERE = os.path.dirname(__file__)
JS = open(os.path.join(HERE, "..", "share", "office", "project.js"), encoding="utf-8").read()


class PickerOpensOnCurrent(unittest.TestCase):
    def test_highlight_indexes_the_shown_order(self):
        # cur indexes `shown` (sorted), so it is set from shown, never from the option order
        self.assertNotIn("cur = Math.max(0, items().findIndex(x => x.on))", JS)
        self.assertIn("if (home) cur = Math.max(0, shown.findIndex(x => x.on))", JS)

    def test_open_and_cleared_filter_go_home_centered(self):
        self.assertRegex(JS, r"q = ''; home = true;")
        self.assertIn("home = !q.trim()", JS)
        self.assertIn("block: home ? 'center' : 'nearest'", JS)

    def test_browser_picker(self):
        # tests/browser/picker_scroll.mjs against a preview: HX_PICKER_BASE=http://127.0.0.1:<port> HX_PICKER_PROJECT=<name>
        base = os.environ.get("HX_PICKER_BASE")
        if not base:
            self.skipTest("set HX_PICKER_BASE to a preview server to run the browser check")
        r = subprocess.run(["node", os.path.join(HERE, "browser", "picker_scroll.mjs"), base, os.environ.get("HX_PICKER_PROJECT", "hivemux")], capture_output=True, text=True, timeout=240)
        if r.returncode == 3:
            self.skipTest(r.stdout.strip())
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
