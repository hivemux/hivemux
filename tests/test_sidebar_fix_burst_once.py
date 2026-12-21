import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SIDEBAR = os.path.join(HERE, "..", "bin", "hivemux-sidebar")

FAKE = r'''#!/bin/sh
case "$1" in
  show) exit 0 ;;
  display) echo 4242 ;;
  list-panes) echo "%1 hivemux-sidebar 10" ;;
  resize-pane) echo resize >> "$FAKE_LOG" ;;
esac
exit 0
'''


class FixBurstTest(unittest.TestCase):
    def test_burst_of_fix_calls_resizes_in_few_passes(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            log = os.path.join(d, "log")
            open(log, "w").close()
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"],
                       FAKE_LOG=log, TMPDIR=d)
            procs = [subprocess.Popen(["bash", SIDEBAR, "fix"], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                     for _ in range(8)]
            for p in procs:
                p.wait(timeout=30)
            with open(log) as f:
                n = len(f.read().split())
            self.assertGreaterEqual(n, 1)
            self.assertLessEqual(n, 3, "a burst of fix calls must collapse into one pass (+ one more)")


if __name__ == "__main__":
    unittest.main()
