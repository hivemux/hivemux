import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SIDEBAR = os.path.join(HERE, "..", "bin", "hivemux-sidebar")

# A MacBook ("small") and a Mac Studio ("big"); "small" attached last and has the focus.
FAKE = r'''#!/bin/sh
echo "$*" >> "$FAKE_LOG"
case "$1" in
  list-clients)
    case "$*" in
      *client_width*) printf '1440 900 on\n2560 1440 on\n' ;;
      *) printf 'big\nsmall\n' ;;
    esac ;;
  list-windows) printf '@1 100 30 00\n' ;;
esac
exit 0
'''


class SizerLargestTest(unittest.TestCase):
    def run_sidebar(self, *args):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            log = os.path.join(d, "log")
            open(log, "w").close()
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], FAKE_LOG=log, TMPDIR=d)
            subprocess.run(["bash", SIDEBAR, *args], env=env, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30)
            return open(log).read().splitlines()

    def test_no_client_is_ignored_whoever_attaches_or_focuses(self):
        for args in (("sizer", "attach", "small"), ("sizer", "in", "small"), ("sizer",)):
            lines = self.run_sidebar(*args)
            self.assertIn("set -g window-size largest", lines)
            self.assertIn("refresh-client -t big -f !ignore-size", lines)
            self.assertIn("refresh-client -t small -f !ignore-size", lines)
            self.assertFalse([l for l in lines if l.endswith(" -f ignore-size")], args)

    def test_presize_uses_the_largest_screen(self):
        lines = self.run_sidebar("presize")
        self.assertIn("resize-window -t @1 -x 2560 -y 1439", lines)


if __name__ == "__main__":
    unittest.main()
