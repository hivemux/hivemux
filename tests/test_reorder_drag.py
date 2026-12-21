import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ORDER = os.path.join(HERE, "..", "bin", "hivemux-order")

# A fake tmux with three projects; project "alpha" has three Claude lines (windows @1..@3).
# The sidebar runs `hivemux-order group|card SRC DST` when a drop ends / 놓으면 사이드바가 이것을 실행한다
FAKE = r'''#!/usr/bin/env python3
import os, sys
a = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(" ".join(a) + "\n")
US = "\x1f"
if a[0] == "list-sessions":
    print("alpha\nbeta\ngamma")
elif a[0] == "list-panes" and "#{pane_id}" in a[-1]:
    for pane, sess, win, idx in (("%1", "alpha", "@1", "1"), ("%2", "alpha", "@2", "2"),
                                 ("%3", "alpha", "@3", "3"), ("%4", "beta", "@4", "1")):
        print(US.join([pane, sess, win, idx, "name", "run"]))
elif a[0] == "display":
    print("@1")
'''


class ReorderDragTest(unittest.TestCase):
    def run_drop(self, d, *args):
        env = dict(os.environ, PATH=d + os.pathsep + os.environ.get("PATH", ""),
                   FAKE_LOG=os.path.join(d, "log"), XDG_DATA_HOME=d, HOME=d)
        r = subprocess.run([sys.executable, ORDER, *args], env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_drop_project_header_and_claude_line(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            open(os.path.join(d, "log"), "w").close()

            # drag the project header "gamma" onto "alpha": it takes alpha's place
            self.run_drop(d, "group", "gamma", "alpha")
            with open(os.path.join(d, "hivemux", "session-order")) as f:
                self.assertEqual(f.read().split(), ["gamma", "alpha", "beta"])

            # drag the first Claude line of alpha onto its third: the window moves after it
            self.run_drop(d, "card", "%1", "%3")
            with open(os.path.join(d, "log")) as f:
                calls = f.read().splitlines()
            self.assertIn("move-window -a -s @1 -t @3", calls)


if __name__ == "__main__":
    unittest.main()
