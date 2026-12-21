import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import sys
import unittest

_BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
os.environ["HIVEMUX_LANG"] = "en"
sys.path.insert(0, _BIN)
_spec = importlib.util.spec_from_file_location("hivemux_sidebar_view_menu_t", os.path.join(_BIN, "hivemux_sidebar_view.py"))
view = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(view)


class ShortSidebarMenuTest(unittest.TestCase):
    def tearDown(self):
        view.MENU = None

    def test_menu_taller_than_sidebar_does_not_crash(self):
        w, h = 40, 8
        rows = []
        for i in range(6):
            rows.append((f"Item {i}", str(i), None))
            rows.append(None)
        rows.append(("Last", "z", None))
        view.MENU = {"rows": rows, "y": 5, "x": 1, "sel": None, "title": "T", "at": {}, "press": None, "kind": "card"}
        lines = [view.Line(w, view.C["bg"]).put(" ").fill(w) for _ in range(h)]
        view.draw_menu(lines, w, h)
        self.assertEqual(len(lines), h)
        self.assertTrue(view.MENU["at"])
        for y in view.MENU["at"]:
            self.assertTrue(0 <= y < h)


if __name__ == "__main__":
    unittest.main()
