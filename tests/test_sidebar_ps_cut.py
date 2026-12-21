import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import stat
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view", os.path.join(BIN, "hivemux_sidebar_view.py"))
view = importlib.util.module_from_spec(spec)
spec.loader.exec_module(view)


class BgShellsCutLineTest(unittest.TestCase):
    def test_ps_line_cut_mid_letter(self):
        with tempfile.TemporaryDirectory() as d:
            ps = os.path.join(d, "ps")
            with open(ps, "w") as f:
                # a Korean letter (3 bytes in UTF-8) cut after 2 bytes, as ps does with a long command line
                f.write("#!/bin/sh\nprintf '10 1 0:00 0:00 node /x/\\355\\225\\n11 10 0:00 0:00 bash -c ok\\n'\n")
            os.chmod(ps, os.stat(ps).st_mode | stat.S_IXUSR)
            old = os.environ.get("PATH", "")
            os.environ["PATH"] = d + os.pathsep + old
            try:
                result = view.bg_shells([])
            finally:
                os.environ["PATH"] = old
            self.assertEqual(result, {})


if __name__ == "__main__":
    unittest.main()
