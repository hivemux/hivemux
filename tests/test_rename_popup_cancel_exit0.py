import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")

# A fake tmux whose popup is cancelled: display-popup exits 1, as tmux does when Esc is pressed
FAKE_TMUX = r'''#!/bin/bash
case "$1" in
  display-popup) exit 1 ;;
  list-commands) echo "display-popup (popup) [-BCE] [-b border-lines] [-c target-client]" ;;
  -V) echo "tmux 3.8" ;;
esac
exit 0
'''


class CancelledRenamePopupTest(unittest.TestCase):
    def test_cancelling_the_popup_exits_zero(self):
        script = os.path.join(BIN, "hivemux-rename")
        if not os.path.exists(script):
            script = os.path.join(BIN, "claude-rename")
        with tempfile.TemporaryDirectory() as tmp:
            bin_ = os.path.join(tmp, "bin")
            os.makedirs(bin_)
            with open(os.path.join(bin_, "tmux"), "w") as f:
                f.write(FAKE_TMUX)
            os.chmod(os.path.join(bin_, "tmux"), 0o755)
            env = dict(os.environ, HOME=tmp, HIVEMUX_LANG="en",
                       PATH=bin_ + os.pathsep + os.environ.get("PATH", ""))
            r = subprocess.run(["bash", script, "prompt", "%1", ""], env=env, timeout=60,
                               stdin=subprocess.DEVNULL, capture_output=True)
            self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
