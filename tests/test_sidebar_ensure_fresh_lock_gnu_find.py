import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import stat
import subprocess
import tempfile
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

# GNU find (Linux) rejects "-mtime -10s": it prints an error and finds nothing
FIND = r'''#!/bin/sh
for a in "$@"; do
  case "$a" in -[0-9]*s) echo "find: invalid argument '$a' to '-mtime'" >&2; exit 1 ;; esac
done
exec /usr/bin/find "$@"
'''


def script(d, name, body):
    p = os.path.join(d, name)
    with open(p, "w") as f:
        f.write(body)
    os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)


class FreshLockTest(unittest.TestCase):
    def test_fresh_lock_is_respected_without_bsd_find(self):
        with tempfile.TemporaryDirectory() as d:
            bindir = os.path.join(d, "bin")
            os.mkdir(bindir)
            script(bindir, "tmux", TMUX)
            script(bindir, "find", FIND)
            log = os.path.join(d, "log")
            open(log, "w").close()
            tmp = os.path.join(d, "tmp")
            os.mkdir(tmp)
            # another ensure took the lock just now
            os.mkdir(os.path.join(tmp, "hivemux-ensure-%d-4242-1" % os.getuid()))
            env = dict(os.environ, PATH=bindir + os.pathsep + os.environ["PATH"],
                       FAKE_STATE=d, TMPDIR=tmp, HIVEMUX_LANG="en")
            subprocess.run(["bash", SIDEBAR, "ensure", "@1"], env=env, timeout=30,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open(log) as f:
                self.assertEqual(f.read().split(), [], "a fresh lock must stop a second sidebar")


if __name__ == "__main__":
    unittest.main()
