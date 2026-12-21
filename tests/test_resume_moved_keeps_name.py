import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
RESUME = os.path.join(HERE, "..", "bin", "hivemux-resume")

# A fake tmux: typed keys are recorded, nothing else answers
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
  display|display-message) case "$*" in *pane_current_command*) echo zsh ;; esac ;;
  send-keys) shift; printf '%s\n' "$*" >> "$FAKE_DIR/typed" ;;
esac
exit 0
'''


class MovedConversationKeepsNameTest(unittest.TestCase):
    def test_resume_on_another_account_passes_the_conversation_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            bindir = os.path.join(tmp, "bin")
            os.mkdir(bindir)
            with open(os.path.join(bindir, "tmux"), "w") as f:
                f.write(FAKE_TMUX)
            os.chmod(os.path.join(bindir, "tmux"), 0o755)
            home = os.path.join(tmp, "home")
            data = os.path.join(tmp, "data")
            # the conversation lives in the account it moved to, not in ~/.claude
            proj = os.path.join(data, "hivemux", "accounts", "second", "projects", "-some-folder")
            os.makedirs(proj)
            os.makedirs(home)
            with open(os.path.join(proj, "sid1.jsonl"), "w") as f:
                f.write('{"type":"user","message":"hi"}\n')
                f.write('{"type":"custom-title","customTitle":"My Original Name","sessionId":"sid1"}\n')
            env = {
                "PATH": bindir + os.pathsep + os.environ.get("PATH", ""),
                "HOME": home,
                "XDG_DATA_HOME": data,
                "FAKE_DIR": tmp,
                "TMPDIR": tmp,
            }
            subprocess.run(["bash", RESUME, "%1", "sid1", "", os.path.join(tmp, "resume.log")],
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            with open(os.path.join(tmp, "typed")) as f:
                typed = f.read()
            self.assertIn("--resume sid1 -n My\\ Original\\ Name", typed)


if __name__ == "__main__":
    unittest.main()
