"""hivemux-resume types its command again when the keys were lost (the shell redrew its prompt): nothing on the screen
and still a shell. It must not type again once the command shows or Claude is up."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")

# FAKE_LOSE = how many Enter-typed commands vanish before one shows on the screen
FAKE = r'''#!/bin/bash
n() { cat "$FAKE_DIR/$1" 2>/dev/null || echo 0; }
case "$1" in
  if|if-shell)
    # bin/hivemux_type.py send: `if -F ... ; send-keys ...`, the send-keys after the ';' is what counts
    while [ $# -gt 0 ] && [ "$1" != ";" ]; do shift; done
    [ $# -gt 0 ] && shift && exec "$0" "$@" ;;
  display|display-message)
    case "$*" in
      *pane_id*pane_current_command*) echo "%1 zsh" ;;
      *pane_current_command*) echo zsh ;;
      *alternate_on*) echo 0 ;;
    esac ;;
  send-keys)
    shift
    case "$*" in *Enter) echo $(( $(n sent) + 1 )) > "$FAKE_DIR/sent"; printf '%s\n' "$*" >> "$FAKE_DIR/typed" ;; esac ;;
  capture-pane)
    echo "Resume this session with: claude --resume none-x"
    [ "$(n sent)" -gt "$FAKE_LOSE" ] && echo "% claude --resume none-x" ;;
esac
exit 0
'''


class RetypeLostKeys(unittest.TestCase):
    def run_resume(self, lose):
        tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(tmp, "bin"))
        fake = os.path.join(tmp, "bin", "tmux")
        with open(fake, "w") as f:
            f.write(FAKE)
        os.chmod(fake, 0o755)
        env = {"PATH": os.path.join(tmp, "bin") + os.pathsep + os.environ["PATH"], "HOME": tmp, "XDG_DATA_HOME": tmp,
               "FAKE_DIR": tmp, "FAKE_LOSE": str(lose), "HIVEMUX_PANE_PIDS": "", "HIVEMUX_CLAUDE": "claude",
               "HIVEMUX_RESUME_LOOKS": "2", "HIVEMUX_RESUME_LOOK_EVERY": "0.1"}
        subprocess.run(["bash", os.path.join(BIN, "hivemux-resume"), "%1", "none-x", ""], env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        p = os.path.join(tmp, "typed")
        return len(open(p).read().splitlines()) if os.path.exists(p) else 0

    def test_typed_once_when_it_shows(self):
        self.assertEqual(self.run_resume(0), 1)

    def test_lost_once_is_typed_again(self):
        self.assertEqual(self.run_resume(1), 2)

    def test_lost_always_stops_at_three(self):
        self.assertEqual(self.run_resume(99), 3)


if __name__ == "__main__":
    unittest.main()
