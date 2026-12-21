import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")

# A fake tmux: window @1 holds the Claude pane %1, a second work pane %2 and the sidebar %3.
# It records every command it is given.
FAKE_TMUX = r'''#!/bin/bash
printf '%s\n' "$*" >> "$FAKE_DIR/calls"
case "$1" in
  display) echo %1 ;;
  list-panes) printf '%%1 claude\n%%2 shell\n%%3 hivemux-sidebar\n' ;;
  list-sessions) printf 'a\nb\n' ;;
  list-windows) echo '@1 main' ;;
esac
exit 0
'''


class CloseClaudeTest(unittest.TestCase):
    def test_close_now_kills_its_pane_when_the_window_has_another(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_ = os.path.join(tmp, "bin")
            os.makedirs(bin_)
            fake = os.path.join(bin_, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE_TMUX)
            os.chmod(fake, 0o755)
            env = dict(os.environ, HOME=tmp, FAKE_DIR=tmp, HIVEMUX_LANG="en",
                       PATH=bin_ + os.pathsep + os.environ.get("PATH", ""))
            subprocess.run(["bash", os.path.join(BIN, "hivemux-close-claude"), "--now", "%1"], env=env,
                           check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=60)
            with open(os.path.join(tmp, "calls")) as f:
                calls = f.read().splitlines()
        self.assertIn("kill-pane -t %1", calls)
        self.assertFalse([c for c in calls if c.startswith("kill-window")])


if __name__ == "__main__":
    unittest.main()
