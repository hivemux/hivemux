import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HM = os.path.join(ROOT, "bin", "hm")

# A stand-in tmux: records every call (tab separated) and says "no such session".
FAKE_TMUX = """#!/bin/sh
printf '%s\\t' "$@" >> "$FAKE_TMUX_LOG"
printf '\\n' >> "$FAKE_TMUX_LOG"
case "$1" in
  has-session) exit 1 ;;
  if|if-shell)
    # bin/hivemux_type.py send: `if -F ... ; send-keys ...`, the send-keys after the ';' is what counts
    while [ $# -gt 0 ] && [ "$1" != ";" ]; do shift; done
    [ $# -gt 0 ] && shift && exec "$0" "$@" ;;
  display|display-message) case "$*" in *pane_current_command*) echo "%1 zsh" ;; esac ;;
esac
exit 0
"""


class HmOpensProjectTest(unittest.TestCase):
    def test_hm_on_a_folder_starts_a_claude_and_shell_session_there(self):
        with tempfile.TemporaryDirectory() as d:
            proj = os.path.join(d, "my.app")
            os.mkdir(proj)
            fakebin = os.path.join(d, "bin")
            os.mkdir(fakebin)
            tmux = os.path.join(fakebin, "tmux")
            with open(tmux, "w") as f:
                f.write(FAKE_TMUX)
            os.chmod(tmux, 0o755)
            log = os.path.join(d, "tmux.log")
            home = os.path.join(d, "home")
            os.mkdir(home)
            env = {"PATH": fakebin + ":/usr/bin:/bin", "HOME": home, "HIVEMUX_LANG": "en",
                   "FAKE_TMUX_LOG": log, "HM_CLIENT": "/dev/fake-client"}
            r = subprocess.run(["bash", HM, proj], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("new session 'my-app'", r.stdout)   # . in the folder name becomes - (tmux names)
            with open(log) as f:
                calls = [l.rstrip("\n").split("\t")[:-1] for l in f]
            new_session = [c for c in calls if c[0] == "new-session"]
            self.assertEqual(len(new_session), 1)
            self.assertEqual(new_session[0], ["new-session", "-d", "-s", "my-app", "-c", proj, "-n", "claude"])
            new_window = [c for c in calls if c[0] == "new-window"]
            self.assertEqual(len(new_window), 1)
            self.assertEqual(new_window[0][-4:], ["-c", proj, "-n", "shell"])
            keys = [c for c in calls if c[0] == "send-keys"]
            self.assertEqual(len(keys), 1)
            self.assertIn("hivemux-claude -n my-app", keys[0][-2])
            self.assertEqual(calls[-1], ["switch-client", "-c", "/dev/fake-client", "-t", "=my-app"])

    def test_hm_on_a_missing_folder_fails_and_starts_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            fakebin = os.path.join(d, "bin")
            os.mkdir(fakebin)
            with open(os.path.join(fakebin, "tmux"), "w") as f:
                f.write(FAKE_TMUX)
            os.chmod(os.path.join(fakebin, "tmux"), 0o755)
            log = os.path.join(d, "tmux.log")
            env = {"PATH": fakebin + ":/usr/bin:/bin", "HOME": d, "HIVEMUX_LANG": "en", "FAKE_TMUX_LOG": log}
            r = subprocess.run(["bash", HM, os.path.join(d, "nope")], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 1)
            self.assertIn("no such directory", r.stderr)
            self.assertFalse(os.path.exists(log) and "new-session" in open(log).read())


if __name__ == "__main__":
    unittest.main()
