import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PANES = os.path.join(HERE, "..", "bin", "hivemux-panes")

# A fake tmux. Before the "reboot" it lists two panes that run a Claude; after it, both panes are plain shells.
# Typed keys are recorded; nothing else answers.
FAKE_TMUX = r'''#!/bin/bash
# bin/hivemux_type.py send: `if -F ... ; send-keys ...` counts as the send-keys after ';'; "#{pane_id} #{pane_current_command}"
# is answered from this fake's own pane_current_command answer
case "$1" in if|if-shell) while [ $# -gt 0 ] && [ "$1" != ";" ]; do shift; done; [ $# -gt 0 ] || exit 0; shift; exec "$0" "$@" ;; esac
case "$*" in *'#{pane_id} #{pane_current_command}'*)
  t=; p=; for a; do [ "$p" = -t ] && t="$a"; p="$a"; done
  c="$("$0" display -p -t "$t" '#{pane_current_command}')" || exit 1
  [ -n "$c" ] || exit 0
  case "$t" in %*) echo "$t $c" ;; *) echo "%$t $c" ;; esac; exit 0 ;;   # stand-in id: % and the target
esac
case "$1" in
  list-panes) case "$*" in *claude_session*) printf 'main:0.1\tsidA\t\t\nmain:1.0\tsidB\t\t\nmain:1.2\t\t\t\n' ;; esac ;;
  display-message|display) case "$*" in *pane_current_command*) echo zsh ;; *) echo 4242 ;; esac ;;
  send-keys) shift; printf '%s\n' "$*" >> "$FAKE_DIR/typed" ;;
  show-environment|show) exit 1 ;;
esac
exit 0
'''


class SurviveRebootTest(unittest.TestCase):
    def test_save_then_restore_resumes_each_claude_in_its_pane(self):
        with tempfile.TemporaryDirectory() as tmp:
            bindir = os.path.join(tmp, "bin")
            os.mkdir(bindir)
            with open(os.path.join(bindir, "tmux"), "w") as f:
                f.write(FAKE_TMUX)
            os.chmod(os.path.join(bindir, "tmux"), 0o755)
            home = os.path.join(tmp, "home")
            data = os.path.join(tmp, "data")
            proj = os.path.join(home, ".claude", "projects", "-some-folder")
            os.makedirs(proj)
            for sid in ("sidA", "sidB"):
                with open(os.path.join(proj, sid + ".jsonl"), "w") as f:
                    f.write('{"type":"user","message":"hi"}\n')
            env = {
                "PATH": bindir + os.pathsep + os.environ.get("PATH", ""),
                "HOME": home,
                "XDG_DATA_HOME": data,
                "FAKE_DIR": tmp,
                "TMPDIR": tmp,
            }
            run = lambda arg: subprocess.run(["bash", PANES, arg], env=env, stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            # before closing the terminal: the snapshot remembers pane -> conversation
            run("save")
            with open(os.path.join(data, "hivemux", "panes.tsv")) as f:
                saved = f.read()
            self.assertIn("main:0.1\tsidA", saved)
            self.assertIn("main:1.0\tsidB", saved)
            self.assertEqual(len(saved.strip().splitlines()), 2)  # the pane without a Claude is not kept
            # after the reboot: each pane gets its own conversation back
            run("restore")
            with open(os.path.join(tmp, "typed")) as f:
                typed = f.read().splitlines()
            self.assertEqual(len(typed), 2)
            self.assertTrue(any(l.startswith("-t %main:0.1") and "claude --resume sidA" in l for l in typed), typed)
            self.assertTrue(any(l.startswith("-t %main:1.0") and "claude --resume sidB" in l for l in typed), typed)


if __name__ == "__main__":
    unittest.main()
