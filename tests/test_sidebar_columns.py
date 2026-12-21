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
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view", os.path.join(BIN, "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


def pane(i, sess, extra=False):
    p = {"pane_id": f"%{i}", "session_name": sess, "@claude_state": "done",
         "@claude_state_at": str(int(time.time())), "pane_title": "", "window_name": f"w{i}"}
    if extra:   # a shell left behind: one more line on the card
        p["@claude_bg_cpu"] = f"1|1|{int(time.time())}"
        p["@claude_bg_what"] = "npm run dev"
    return p


def columns(extra):
    items = [pane(1, "a", extra), pane(2, "b"), pane(3, "c"), pane(4, "d"), pane(5, "e")]
    _, (targets, _heads) = sv.render(items, "", 70, 60)
    cols = {}
    for spans in targets.values():
        for x0, _x1, pid in spans:
            cols[pid] = x0
    return cols


class ColumnsTest(unittest.TestCase):
    def test_projects_keep_their_column_when_a_line_comes(self):
        without, with_line = columns(False), columns(True)
        self.assertEqual(len(set(without.values())), 2)   # two columns in play
        self.assertEqual(without, with_line)


if __name__ == "__main__":
    unittest.main()
