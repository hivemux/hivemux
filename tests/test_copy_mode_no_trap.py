"""Copy mode must not trap the person: no key in either copy-mode table opens a tmux prompt, typing into a
scrolled pane leaves copy mode and reaches the pane, Esc / C-c just leave (share/copy-mode.tmux)."""
import os
import shutil
import subprocess
import time
import unittest
from pathlib import Path

SHARE = Path(__file__).resolve().parent.parent / "share"
SOCK = f"hmcm{os.getpid()}"
# tests/__init__ points TMUX_TMPDIR at a long path; a socket path there is too long, so use the default dir
ENV = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_TMPDIR")}
TABLES = {"copy-mode": "emacs", "copy-mode-vi": "vi"}
# g opened "(goto line)"; : / ? and digits opened vi prompts; ; " ' # ~ { need quoting in the conf
TYPED = "g:/?5;\"'#~{fT q"


def tmux(*a):
    return subprocess.run(["tmux", "-f", "/dev/null", "-L", SOCK, *a], capture_output=True, text=True, timeout=20, env=ENV)


@unittest.skipUnless(shutil.which("tmux"), "tmux missing")
class CopyModeNoTrap(unittest.TestCase):
    def setUp(self):
        self.assertEqual(tmux("new-session", "-d", "-x", "80", "-y", "20", "cat").returncode, 0)
        r = tmux("source-file", str(SHARE / "copy-mode.tmux"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def tearDown(self):
        tmux("kill-server")

    def keys(self, table):
        return tmux("list-keys", "-T", table).stdout

    def test_hivemux_conf_sources_it(self):
        self.assertIn('source-file -F "#{d:current_file}/copy-mode.tmux"', (SHARE / "hivemux.tmux").read_text())

    def test_no_prompt(self):
        for t in TABLES:
            self.assertNotIn("command-prompt", self.keys(t), t)

    def test_escape_and_ctrl_c_cancel(self):
        for t in TABLES:
            for k in ("Escape", "C-c"):
                self.assertRegex(self.keys(t), rf"-T {t} +{k} +send-keys -X cancel\n")

    def test_wheel_and_arrows_kept(self):
        for t in TABLES:
            for k in ("WheelUpPane", "WheelDownPane", "PPage", "NPage", "Up", "Down"):
                self.assertRegex(self.keys(t), rf"-T {t} +{k} +\S", f"{t} {k}")

    def test_typing_leaves_copy_mode_and_reaches_pane(self):
        for t, mode in TABLES.items():
            w = tmux("new-window", "-P", "-F", "#{pane_id}", "cat").stdout.strip()
            tmux("set", "-g", "mode-keys", mode)
            for ch in TYPED + "\r":
                tmux("copy-mode", "-t", w)
                self.assertEqual(tmux("display", "-p", "-t", w, "#{pane_in_mode}").stdout.strip(), "1")
                tmux("send-keys", "-t", w, "-H", f"{ord(ch):02x}")  # as typed: through the copy-mode table
                self.assertEqual(tmux("display", "-p", "-t", w, "#{pane_in_mode}").stdout.strip(), "0", f"{t} {ch!r}")
            for _ in range(50):
                if tmux("capture-pane", "-p", "-t", w).stdout.count(TYPED) == 2:  # the terminal's echo and cat's line
                    break
                time.sleep(0.05)
            self.assertEqual(tmux("capture-pane", "-p", "-t", w).stdout.count(TYPED), 2, t)


if __name__ == "__main__":
    unittest.main()
