import os
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SIDEBAR = os.path.join(HERE, "..", "bin", "hivemux-sidebar")

# Two focused screens: "old" (worked at) and "new" (just attached, most recent activity).
FAKE = r'''#!/bin/sh
case "$1" in
  show) exit 0 ;;
  list-clients)
    case "$*" in
      *client_flags*) printf '1 100 old\n1 200 new\n' ;;
      *) printf 'old\nnew\n' ;;
    esac ;;
  refresh-client) echo "$*" >> "$FAKE_LOG" ;;
esac
exit 0
'''


class SizerAttachTest(unittest.TestCase):
    def test_attached_screen_does_not_take_sizing(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            log = os.path.join(d, "log")
            open(log, "w").close()
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], FAKE_LOG=log, TMPDIR=d)
            subprocess.run(["bash", SIDEBAR, "sizer", "attach", "new"], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            with open(log) as f:
                lines = f.read().splitlines()
            self.assertIn("refresh-client -t old -f !ignore-size", lines)
            self.assertIn("refresh-client -t new -f ignore-size", lines)


if __name__ == "__main__":
    unittest.main()
