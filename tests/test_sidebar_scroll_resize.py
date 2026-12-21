"""Sidebar: the wheel scrolls a long list (3 rows a notch), a wider sidebar holds more columns, and the grip sits in the last column."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
os.environ.setdefault("HIVEMUX_LANG", "en")
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view_scroll", os.path.join(BIN, "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


def pane(i):
    return {"pane_id": f"%{i}", "session_name": f"proj{i}", "@claude_state": "done",
            "@claude_state_at": str(int(time.time())), "pane_title": "", "window_name": f"w{i}"}


class ScrollResizeTest(unittest.TestCase):
    def setUp(self):
        self.items = [pane(i) for i in range(1, 13)]
        sv.SCROLL, sv.SCROLL_TO = 0, None

    def draw(self, w, h):
        out, (targets, _heads) = sv.render(self.items, "", w, h)
        return out, targets

    def test_wheel_scrolls_and_width_changes_columns(self):
        # Long list in a short window: the list does not fit, so the wheel has something to move.
        _, top_targets = self.draw(40, 24)
        first_rows = sorted(top_targets)
        self.assertTrue(first_rows)
        ids_top = {pid for spans in top_targets.values() for _, _, pid in spans}
        self.assertLess(len(ids_top), len(self.items))      # some projects are below the fold
        # One wheel notch down (button 65 adds 3 rows, as the event loop does).
        sv.SCROLL_TO = "%1"            # keep the render from jumping back to this window's card
        sv.SCROLL += 3
        out, down_targets = self.draw(40, 24)
        self.assertEqual(sv.SCROLL, 3)
        ids_down = {pid for spans in down_targets.values() for _, _, pid in spans}
        self.assertNotEqual(ids_top, ids_down)
        self.assertIn("▲", "".join(out))                    # "more above" arrow shows once scrolled
        # Wheel up (button 64) goes back to the top.
        sv.SCROLL = max(0, sv.SCROLL - 3)
        self.assertEqual(self.draw(40, 24)[1], top_targets)

        # Resize: a wider sidebar fits more columns of projects.
        def columns(w):
            _, t = self.draw(w, 60)
            return len({x0 for spans in t.values() for x0, _, _ in spans})
        self.assertLess(columns(40), columns(120))

        # The grip: the last column carries the pill dots at the vertical middle.
        out, _ = self.draw(60, 40)
        self.assertIn("⠿", out[20])


if __name__ == "__main__":
    unittest.main()
