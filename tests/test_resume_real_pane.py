"""hivemux-resume on a real tmux pane: a pane in copy mode is let out first (keys went to copy mode: "(goto line)"),
and a narrow pane whose Claude starts slowly (HIVEMUX_CLAUDE is a bash wrapper, still "a shell" while it starts) is
never typed into again."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import shutil
import subprocess
import tempfile
import time
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
SOCK = f"hmrs{os.getpid()}"
# tests/__init__ points TMUX_TMPDIR at a long path; a socket path there is too long, so use the default dir
ENV = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_TMPDIR")}
# the pane's shell has the tmux server's environment, not the test's: the paths are written in
FAKE_CLAUDE = """#!/bin/bash
echo run >> '{dir}/runs'
sleep {delay}
printf '\\033[?1049h'
exec sleep 60
"""


def tmux(*a):
    return subprocess.run(["tmux", "-f", "/dev/null", "-L", SOCK, *a], capture_output=True, text=True, timeout=20, env=ENV)


@unittest.skipUnless(shutil.which("tmux") and shutil.which("zsh"), "tmux or zsh missing")
class ResumeRealPane(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        # a long folder: the command wraps over several lines of a 40-column pane
        self.cwd = os.path.join(self.tmp, "a-project-folder-with-a-rather-long-name-for-wrapping")
        os.makedirs(self.cwd)
        r = tmux("new-session", "-d", "-x", "40", "-y", "15", "env", "PS1=%% ", "zsh", "-f")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.pane = tmux("display", "-p", "#{pane_id}").stdout.strip()
        for _ in range(40):
            if tmux("capture-pane", "-p").stdout.strip():
                break
            time.sleep(0.05)
        self.log = os.path.join(self.tmp, "resume.log")

    def tearDown(self):
        tmux("kill-server")

    def resume(self, delay):
        claude = os.path.join(self.tmp, "hivemux-claude")
        with open(claude, "w") as f:
            f.write(FAKE_CLAUDE.format(dir=self.tmp, delay=delay))
        os.chmod(claude, 0o755)
        sock = tmux("display", "-p", "#{socket_path}").stdout.strip()
        env = {**ENV, "TMUX": f"{sock},0,0", "HOME": self.tmp, "XDG_DATA_HOME": self.tmp, "HIVEMUX_CLAUDE": claude}
        subprocess.run(["bash", os.path.join(BIN, "hivemux-resume"), self.pane, "none-test", self.cwd, self.log],
                       env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)

    def runs(self):
        p = os.path.join(self.tmp, "runs")
        return len(open(p).read().splitlines()) if os.path.exists(p) else 0

    def logged(self):
        return open(self.log).read() if os.path.exists(self.log) else ""

    def test_copy_mode_left_first(self):
        tmux("copy-mode", "-t", self.pane)
        self.assertEqual(tmux("display", "-p", "-t", self.pane, "#{pane_in_mode}").stdout.strip(), "1")
        self.resume(0)
        for _ in range(40):
            if self.runs():
                break
            time.sleep(0.1)
        self.assertEqual(self.runs(), 1, self.logged())
        self.assertEqual(tmux("display", "-p", "-t", self.pane, "#{pane_in_mode}").stdout.strip(), "0")
        self.assertNotIn("retype", self.logged())

    def test_narrow_pane_slow_start_not_typed_again(self):
        self.resume(10)
        time.sleep(11)  # past the start, and past the old 6 s judgement
        self.assertEqual(self.runs(), 1, self.logged())
        self.assertNotIn("retype", self.logged())
        self.assertEqual(tmux("display", "-p", "-t", self.pane, "#{alternate_on}").stdout.strip(), "1")


if __name__ == "__main__":
    unittest.main()
