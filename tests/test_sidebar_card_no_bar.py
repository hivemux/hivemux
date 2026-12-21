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
os.environ.setdefault("HIVEMUX_LANG", "en")
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view", os.path.join(BIN, "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


def pane(i, state):
    return {"pane_id": f"%{i}", "session_name": "proj", "@claude_state": state,
            "@claude_state_at": str(int(time.time())), "pane_title": "", "window_name": f"w{i}"}


class CardBarTest(unittest.TestCase):
    def test_cards_have_no_left_bar_or_side_frame(self):
        items = [pane(1, "run"), pane(2, "wait"), pane(3, "done")]
        for current in ("", "%1", "%2", "%3"):
            lines, _ = sv.render(items, current, 40, 40)
            text = "".join(str(x) for x in lines)
            text = re.sub(r"\x1b\[[0-9;]*m", "", text)
            for ch in "▎▌▐":
                self.assertNotIn(ch, text, f"bar {ch!r} drawn (current={current!r})")


if __name__ == "__main__":
    unittest.main()
