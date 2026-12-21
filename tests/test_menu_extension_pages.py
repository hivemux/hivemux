import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view", os.path.join(HERE, "..", "bin", "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


class MenuExtensionPages(unittest.TestCase):
    def setUp(self):
        self.pages, self.items = sv.hivemux_ext.pages, sv.ext_items

    def tearDown(self):
        sv.hivemux_ext.pages, sv.ext_items = self.pages, self.items

    def test_one_item_per_page_in_the_menu_language(self):
        sv.hivemux_ext.pages = lambda d, wait=0: [("Inbox", "http://127.0.0.1:4100/in"), ("Docs", "http://localhost:4101/")]
        got = sv.ext_page_items("/p")
        self.assertEqual([g[0] for g in got], [sv.tr("Inbox 열기", "Open Inbox"), sv.tr("Docs 열기", "Open Docs")])
        self.assertIn("http://127.0.0.1:4100/in", got[0][2])
        self.assertEqual(got[0][1], "-")

    def test_nothing_or_failure_leaves_the_menu_as_it_was(self):
        sv.hivemux_ext.pages = lambda d, wait=0: []
        self.assertEqual(sv.ext_page_items("/p"), [])
        def boom(d, wait=0):
            raise RuntimeError("x")
        sv.hivemux_ext.pages = boom
        sv.ext_items = lambda d: []
        self.assertEqual(sv.ext_all("/p"), [])

    def test_a_slow_extension_does_not_hold_the_menu(self):
        sv.hivemux_ext.pages = lambda d, wait=0: time.sleep(30) or []
        sv.ext_items = lambda d: [("A", "-", "true")]
        t = time.time()
        self.assertEqual(sv.ext_all("/p"), [("A", "-", "true")])
        self.assertLess(time.time() - t, 2.5)

    def test_address_with_quote_is_not_a_command(self):
        sv.hivemux_ext.pages = lambda d, wait=0: [("X", "http://127.0.0.1:4100/a'b;rm")]
        cmd = sv.ext_page_items("/p")[0][2]
        self.assertIn("'http://127.0.0.1:4100/a'\"'\"'b;rm'", cmd)


    def test_a_page_the_extension_has_an_item_for_is_not_offered_twice(self):
        sv.hivemux_ext.pages = lambda d, wait=0: [("Autopilot inbox", "http://127.0.0.1:4100/in"), ("Docs", "http://localhost:4101/")]
        sv.ext_items = lambda d: [("Autopilot inbox", "-", "run")]
        got = sv.ext_all("/p")
        self.assertEqual([g[0] if g else None for g in got], ["Autopilot inbox", None, sv.tr("Docs 열기", "Open Docs")])

    def test_rows_of_two_extensions_follow_each_other_under_one_heading(self):
        rows = sv.ext_rows([("A: x", "on", "a"), ("A: y", "-", "b"), None, ("B: z", "off", "c")], "s", "/p", "")
        self.assertEqual([r[0] if r else None for r in rows], [sv.tr("확장", "Extensions"), "● A: x", "A: y", "○ B: z"])
        self.assertEqual([r[1] for r in rows if r and r[1] is not None], ["1", "2", "3"])


if __name__ == "__main__":
    unittest.main()
