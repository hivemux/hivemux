"""Copy mode must not trap the person in tmux's one-key jump prompt (f F t T): those keys are unbound
and Esc / C-c always cancel, in both key tables."""
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

CONF = Path(__file__).resolve().parent.parent / "share" / "hivemux.tmux"
SOCK = f"hmcm{os.getpid()}"
# tests/__init__ points TMUX_TMPDIR at a long path; a socket path there is too long, so use the default dir
ENV = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_TMPDIR")}
TABLES = ("copy-mode", "copy-mode-vi")


def tmux(*a):
    return subprocess.run(["tmux", "-f", "/dev/null", "-L", SOCK, *a], capture_output=True, text=True, timeout=20, env=ENV)


@unittest.skipUnless(shutil.which("tmux"), "tmux missing")
class CopyModeNoTrap(unittest.TestCase):
    def setUp(self):
        self.assertEqual(tmux("new-session", "-d", "cat").returncode, 0)
        lines = [l for l in CONF.read_text().splitlines()
                 if re.match(r"^(un)?bind -T copy-mode(-vi)?\s+(f|F|t|T|Escape|C-c)(\s|$)", l)]
        self.assertEqual(len(lines), 12)
        p = Path(__import__("tempfile").mkdtemp()) / "c.conf"
        p.write_text("\n".join(lines) + "\n")
        self.assertEqual(tmux("source-file", str(p)).returncode, 0)

    def tearDown(self):
        tmux("kill-server")

    def keys(self, table):
        return tmux("list-keys", "-T", table).stdout

    def test_jump_keys_unbound(self):
        for t in TABLES:
            for k in "fFtT":
                self.assertIsNone(re.search(rf"-T {t} +{k} ", self.keys(t)), f"{t} {k} still bound")

    def test_escape_and_ctrl_c_cancel(self):
        for t in TABLES:
            for k in ("Escape", "C-c"):
                self.assertRegex(self.keys(t), rf"-T {t} +{k} +send-keys -X cancel")


if __name__ == "__main__":
    unittest.main()
