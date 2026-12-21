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
  list-panes)
    echo "%0 shell"
    [ -e "$FAKE_STATE/sidebar" ] && echo "%9 hivemux-sidebar"
    ;;
  split-window)
    sleep 0.3
    echo split >> "$FAKE_STATE/log"
    : > "$FAKE_STATE/sidebar"
    echo %9
    ;;
esac
exit 0
'''


class EnsureConcurrentTest(unittest.TestCase):
    def test_concurrent_ensure_creates_one_sidebar(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            log = os.path.join(d, "log")
            open(log, "w").close()
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"],
                       FAKE_STATE=d, TMPDIR=d, HIVEMUX_LANG="en")
            procs = [subprocess.Popen(["bash", SIDEBAR, "ensure", "@1"], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                     for _ in range(8)]
            for p in procs:
                p.wait(timeout=30)
            with open(log) as f:
                n = len(f.read().split())
            self.assertEqual(n, 1, "concurrent ensure calls must create exactly one sidebar")


if __name__ == "__main__":
    unittest.main()
