import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
RESUME = os.path.join(HERE, "..", "bin", "hivemux-resume")

# A fake tmux: typed keys are recorded, nothing else answers
FAKE_TMUX = r'''#!/bin/bash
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
