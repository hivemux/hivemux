import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view", os.path.join(HERE, "..", "bin", "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


class PaneListSharedTest(unittest.TestCase):
    def test_second_read_uses_shared_copy_and_fresh_skips_it(self):
        calls = []
        old_tmux, old_dir, old_env = sv.tmux, sv.DATA_DIR, os.environ.get("TMUX")
        sv.tmux = lambda *a: calls.append(a) or "x\n"
        try:
            with tempfile.TemporaryDirectory() as d:
                sv.DATA_DIR = d
                os.environ["TMUX"] = "/tmp/sock,123,0"
                self.assertEqual(sv.pane_list("f"), "x\n")
                self.assertEqual(sv.pane_list("f"), "x\n")
                self.assertEqual(len(calls), 1)
                sv.FRESH.set()
                sv.pane_list("f")
                self.assertEqual(len(calls), 2)
        finally:
            sv.tmux, sv.DATA_DIR = old_tmux, old_dir
            if old_env is None:
                os.environ.pop("TMUX", None)
            else:
                os.environ["TMUX"] = old_env


if __name__ == "__main__":
    unittest.main()
