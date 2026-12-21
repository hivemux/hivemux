import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util, os, subprocess, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
spec = importlib.util.spec_from_file_location("hivemux_procs", os.path.join(BIN, "hivemux_procs.py"))
procs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(procs)

FAKE = r'''#!/bin/bash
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
  display|display-message) case "$*" in *pane_current_command*) echo "${FAKE_CMD:-zsh}" ;; esac ;;
  send-keys) shift; printf '%s\n' "$*" >> "$FAKE_DIR/typed" ;;
esac
exit 0
'''


class OrphanSdk(unittest.TestCase):
    def test_only_a_sdk_left_by_init_is_an_orphan(self):
        sdk = "python3.12 /x/bin/hivemux-sdk run --resume sidA"
        table = {10: (1, "??", 9000, 5, sdk), 11: (500, "??", 9000, 5, sdk),
                 12: (1, "??", 9000, 5, "claude --resume sidA"), 13: (1, "??", 9000, 5, sdk.replace("sidA", "sidB"))}
        os.environ["HIVEMUX_PANE_PIDS"] = ""
        self.assertEqual(procs.orphans("sidA", table, panes=set()), [10])


class NotTypedIntoClaude(unittest.TestCase):
    def run_resume(self, cmd):
        tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(tmp, "bin"))
        with open(os.path.join(tmp, "bin", "tmux"), "w") as f:
            f.write(FAKE)
        os.chmod(os.path.join(tmp, "bin", "tmux"), 0o755)
        env = {"PATH": os.path.join(tmp, "bin") + os.pathsep + os.environ["PATH"], "HOME": tmp, "XDG_DATA_HOME": tmp,
               "FAKE_DIR": tmp, "FAKE_CMD": cmd, "HIVEMUX_PANE_PIDS": ""}
        r = subprocess.run(["bash", os.path.join(BIN, "hivemux-resume"), "%1", "none-x", ""], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        typed = os.path.join(tmp, "typed")
        return r.returncode, os.path.exists(typed)

    def test_running_claude_gets_nothing_typed(self):
        rc, typed = self.run_resume("2.1.0")
        self.assertEqual((rc, typed), (5, False))

    def test_shell_gets_the_command(self):
        rc, typed = self.run_resume("zsh")
        self.assertTrue(typed)


if __name__ == "__main__":
    unittest.main()
