import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
RESUME = os.path.join(HERE, "..", "bin", "hivemux-resume")

# A fake tmux that records what is typed into the pane
FAKE_TMUX = r'''#!/bin/bash
case "$1" in
  if|if-shell)
    # bin/hivemux_type.py send: `if -F ... ; send-keys ...`, the send-keys after the ';' is what counts
    while [ $# -gt 0 ] && [ "$1" != ";" ]; do shift; done
    [ $# -gt 0 ] && shift && exec "$0" "$@" ;;
  display|display-message) case "$*" in *pane_id*pane_current_command*) echo "%1 zsh" ;; *pane_current_command*) echo zsh ;; esac ;;
esac
[ "$1" = send-keys ] && printf '%s\n' "$*" >> "$FAKE_DIR/typed"
exit 0
'''


class ResumeNameTest(unittest.TestCase):
    def typed(self, *lines):
        with tempfile.TemporaryDirectory() as tmp:
            bin_ = os.path.join(tmp, "bin")
            proj = os.path.join(tmp, ".claude", "projects", "p")
            os.makedirs(bin_)
            os.makedirs(proj)
            with open(os.path.join(bin_, "tmux"), "w") as f:
                f.write(FAKE_TMUX)
            os.chmod(os.path.join(bin_, "tmux"), 0o755)
            with open(os.path.join(proj, "s1.jsonl"), "w") as f:
                f.write("\n".join(('{"type":"user"}',) + lines) + "\n")
            env = dict(os.environ, HOME=tmp, XDG_DATA_HOME=os.path.join(tmp, "data"), FAKE_DIR=tmp,
                       PATH=bin_ + os.pathsep + os.environ.get("PATH", ""))
            env.pop("HIVEMUX_CLAUDE", None)
            env.pop("CLAUDE_CONFIG_DIR", None)
            subprocess.run(["bash", RESUME, "%1", "s1", ""], env=env, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            with open(os.path.join(tmp, "typed")) as f:
                return f.read()

    def test_the_last_name_wins_in_either_json_spacing(self):
        old = json.dumps({"type": "custom-title", "customTitle": "old", "sessionId": "s1"}, separators=(",", ":"))
        # as the API terminal wrote it up to 0.1.111
        new = json.dumps({"type": "custom-title", "customTitle": "new", "sessionId": "s1"})
        self.assertIn("-n new", self.typed(old, new))


if __name__ == "__main__":
    unittest.main()
