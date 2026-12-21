import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import stat
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SIDEBAR = os.path.join(HERE, "..", "bin", "hivemux-sidebar")

TMUX = r'''#!/bin/sh
case "$1" in
  show) exit 0 ;;
  display) echo 4242 ;;
  list-panes) echo "%0 shell" ;;
  split-window) echo split >> "$FAKE_STATE/log"; echo %9 ;;
esac
exit 0
'''


def dead_pid():
    p = subprocess.Popen(["true"])
    p.wait()
    return p.pid


class LockOwnerTest(unittest.TestCase):
    """12-19 20:01: a split took over 10s under load, a second ensure took the lock
    over by age alone and every window got 2-3 sidebars."""

    def run_ensure(self, owner, age):
        with tempfile.TemporaryDirectory() as d:
            bindir = os.path.join(d, "bin")
            os.mkdir(bindir)
            p = os.path.join(bindir, "tmux")
            with open(p, "w") as f:
                f.write(TMUX)
            os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
            log = os.path.join(d, "log")
            open(log, "w").close()
            tmp = os.path.join(d, "tmp")
            os.mkdir(tmp)
            lock = os.path.join(tmp, "hivemux-ensure-%d-4242-1" % os.getuid())
            os.mkdir(lock)
            with open(os.path.join(lock, "pid"), "w") as f:
                f.write("%d\n" % owner)
            t = time.time() - age
            os.utime(lock, (t, t))
            env = dict(os.environ, PATH=bindir + os.pathsep + os.environ["PATH"],
                       FAKE_STATE=d, TMPDIR=tmp, HIVEMUX_LANG="en")
            subprocess.run(["bash", SIDEBAR, "ensure", "@1"], env=env, timeout=30,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open(log) as f:
                return f.read().split()

    def test_live_owner_keeps_lock_past_10s(self):
        self.assertEqual(self.run_ensure(os.getpid(), 15), [], "a slow live owner must not get a second sidebar")

    def test_dead_owner_lock_is_taken_over(self):
        self.assertEqual(self.run_ensure(dead_pid(), 15), ["split"])

    def test_stuck_live_owner_is_taken_over(self):
        self.assertEqual(self.run_ensure(os.getpid(), 200), ["split"])


if __name__ == "__main__":
    unittest.main()
