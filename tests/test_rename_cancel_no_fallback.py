import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
SCRIPT = next(os.path.join(BIN, n) for n in ("hivemux-rename", "claude-rename") if os.path.exists(os.path.join(BIN, n)))

# A fake tmux whose popup ends non-zero, as when the person presses Esc
FAKE_TMUX = r'''#!/bin/bash
printf '%s\n' "$1" >> "$FAKE_DIR/calls"
case "$1" in
  list-commands) echo "display-popup (popup) [-BCE] [-b border-lines] [-c target-client] [shell-command]" ;;
  display-popup) exit 1 ;;
  show|display) exit 0 ;;
esac
exit 0
'''


class CancelTest(unittest.TestCase):
    def test_cancelled_popup_does_not_open_the_status_line_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_ = os.path.join(tmp, "bin")
            os.makedirs(bin_)
            with open(os.path.join(bin_, "tmux"), "w") as f:
                f.write(FAKE_TMUX)
            os.chmod(os.path.join(bin_, "tmux"), 0o755)
            env = dict(os.environ, HOME=tmp, FAKE_DIR=tmp, HIVEMUX_LANG="en",
                       PATH=bin_ + os.pathsep + os.environ.get("PATH", ""))
            subprocess.run(["bash", SCRIPT, "prompt", "%1", "client0"], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            with open(os.path.join(tmp, "calls")) as f:
                calls = f.read().split()
            self.assertNotIn("command-prompt", calls)


if __name__ == "__main__":
    unittest.main()
