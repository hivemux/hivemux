"""Keys go into a pane one way (bin/hivemux_type.py send): no other raw send-keys in the code, and on a real tmux a
pane in copy mode is let out first and gets the keys, for each kind (shell, claude, any); a pane of the wrong kind
gets nothing."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import re
import shutil
import subprocess
import time
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HELPER = os.path.join(ROOT, "bin", "hivemux_type.py")
SOCK = f"hmsk{os.getpid()}"
ENV = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_TMPDIR", "TMUX_PANE")}
RAW = re.compile(r"send-keys|[\"'\s]send[\"']?\s*,?\s*[\"']?-t\b|\bt send\b")
# user key bindings (tmux runs them on a key the person pressed), page previews, the Autopilot driver
ALLOWED = (re.compile(r"^share/.*\.tmux$"), re.compile(r"^docs/"), re.compile(r"^\.hivemux-autopilot/"),
           re.compile(r"^tests/"), re.compile(r"\.md$"), re.compile(r"^bin/hivemux_type\.py$"))


class NoRawSendKeys(unittest.TestCase):
    def test_only_the_helper_sends_keys(self):
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        if not files:
            self.skipTest("not a git checkout")
        found = []
        for f in files:
            if any(a.search(f) for a in ALLOWED):
                continue
            try:
                with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
                    lines = fh.read().splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            for n, line in enumerate(lines, 1):
                code = line.strip()
                if code.startswith(("#", "//")) or not RAW.search(code):
                    continue
                found.append(f"{f}:{n}: {code[:100]}")
        self.assertEqual(found, [], "keys into a pane go through bin/hivemux_type.py send")


def tmux(*a):
    return subprocess.run(["tmux", "-f", "/dev/null", "-L", SOCK, *a], capture_output=True, text=True, timeout=20, env=ENV)


@unittest.skipUnless(shutil.which("tmux") and shutil.which("zsh"), "tmux or zsh missing")
class SendRealPane(unittest.TestCase):
    def setUp(self):
        r = tmux("new-session", "-d", "-x", "80", "-y", "20", "env", "PS1=%% ", "zsh", "-f")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.shell = tmux("display", "-p", "#{pane_id}").stdout.strip()
        self.prog = tmux("new-window", "-P", "-F", "#{pane_id}", "cat").stdout.strip()
        for p in (self.shell, self.prog):
            tmux("set", "-p", "-t", p, "history-limit", "100")
        for _ in range(40):
            if tmux("capture-pane", "-p", "-t", self.shell).stdout.strip() and \
                    tmux("display", "-p", "-t", self.prog, "#{pane_current_command}").stdout.strip() == "cat":
                break
            time.sleep(0.05)

    def tearDown(self):
        tmux("kill-server")

    def send(self, pane, kind, *keys):
        return subprocess.run(["python3", HELPER, "send", pane, kind, *keys], env={**ENV, "HIVEMUX_SOCKET": SOCK},
                              capture_output=True, text=True, timeout=30).returncode

    def shows(self, pane, text):
        for _ in range(40):
            if text in tmux("capture-pane", "-p", "-t", pane).stdout:
                return True
            time.sleep(0.05)
        return False

    def in_mode(self, pane):
        return tmux("display", "-p", "-t", pane, "#{pane_in_mode}").stdout.strip()

    def check(self, pane, kind, word):
        tmux("copy-mode", "-t", pane)
        self.assertEqual(self.in_mode(pane), "1")
        self.assertEqual(self.send(pane, kind, "-l", word), 0)
        self.assertEqual(self.in_mode(pane), "0")
        self.assertTrue(self.shows(pane, word), tmux("capture-pane", "-p", "-t", pane).stdout)
        self.assertNotIn("goto line", tmux("capture-pane", "-p", "-t", pane).stdout)

    def test_shell(self):
        self.check(self.shell, "shell", "gshellword")

    def test_claude(self):
        self.check(self.prog, "claude", "gprogword")

    def test_any(self):
        self.check(self.prog, "any", "ganyword")

    def test_wrong_kind_gets_nothing(self):
        self.assertEqual(self.send(self.shell, "claude", "-l", "notforshell"), 3)
        self.assertEqual(self.send(self.prog, "shell", "-l", "notforprog"), 3)
        time.sleep(0.3)
        self.assertNotIn("notforshell", tmux("capture-pane", "-p", "-t", self.shell).stdout)
        self.assertNotIn("notforprog", tmux("capture-pane", "-p", "-t", self.prog).stdout)

    def test_no_mode_no_error(self):
        # `-X cancel` on a pane in no mode errors and drops the rest of the call: the keys must still arrive
        self.assertEqual(self.in_mode(self.shell), "0")
        self.assertEqual(self.send(self.shell, "shell", "-l", "plainword"), 0)
        self.assertTrue(self.shows(self.shell, "plainword"))


if __name__ == "__main__":
    unittest.main()
