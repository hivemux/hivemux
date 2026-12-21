"""The suite's own temporary folders (extension fixtures, the private tmux socket folder) are removed when a run
ends, pass or fail: leftovers once filled the temp folder with thousands of entries."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MODULES = ["tests.test_extensions_start", "tests.test_sidebar_ext_menu", "tests.test_office_extensions",
           "tests.test_team_page_extension_tabs", "tests.test_team_project_file"]


class LeaveNoTemp(unittest.TestCase):
    def test_run_leaves_nothing_in_tmpdir(self):
        tmp = tempfile.mkdtemp(prefix="hivemux-leftcheck-")
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "TMUX_TMPDIR")}
        env["TMPDIR"] = tmp
        r = subprocess.run([sys.executable, "-m", "unittest", *MODULES], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertEqual(sorted(os.listdir(tmp)), [], "temp entries left behind")


if __name__ == "__main__":
    unittest.main()
