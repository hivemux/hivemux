import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")

FAKE_TMUX = r'''#!/bin/bash
echo "$*" >> "$FAKE_LOG"
case "$1" in
  if|if-shell)
    # bin/hivemux_type.py send: `if -F ... ; send-keys ...`, the send-keys after the ';' is what counts
    while [ $# -gt 0 ] && [ "$1" != ";" ]; do shift; done
    [ $# -gt 0 ] && shift && exec "$0" "$@" ;;
  display) case "$*" in *pane_id*pane_current_command*) echo "%7 zsh";; *session_name*) echo proj;; *client_name*) echo /dev/ttyfake;; esac ;;
  list-windows) printf 'a\nb\n' ;;
  new-window) echo %7 ;;
esac
exit 0
'''
# stands in for the popup: "types" the name FAKE_NAME (or accepts the default) and writes it to the answer file
FAKE_MODAL = r'''#!/bin/bash
eval "set -- ${@: -1}"          # the last argument is the quoted command line: ui sess dir default answer
name="${FAKE_NAME:-$4}"
printf '%s' "$name" > "$5"
'''


def put(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


class NewClaudeTest(unittest.TestCase):
    def run_new_claude(self, typed):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        hm = os.path.join(d, "bin")
        os.mkdir(hm)
        shutil.copy(os.path.join(BIN, "hivemux-new-claude"), hm)
        shutil.copy(os.path.join(BIN, "hivemux_type.py"), hm)     # keys go in through it
        shutil.copy(os.path.join(BIN, "hivemux_ident.py"), hm)    # which it imports
        put(os.path.join(hm, "hivemux-modal"), FAKE_MODAL)
        tb = os.path.join(d, "fakebin")
        os.mkdir(tb)
        put(os.path.join(tb, "tmux"), FAKE_TMUX)
        log = os.path.join(d, "tmux.log")
        env = {"PATH": tb + ":/usr/bin:/bin", "FAKE_LOG": log, "HIVEMUX_LANG": "en", "TMPDIR": d}
        if typed is not None:
            env["FAKE_NAME"] = typed
        r = subprocess.run(["bash", os.path.join(hm, "hivemux-new-claude"), "/work/proj"], env=env,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(log) as f:
            return f.read().splitlines()

    def test_named_claude_opens_in_project_folder_and_starts_claude_with_that_name(self):
        calls = self.run_new_claude("reviewer")
        new = [c for c in calls if c.startswith("new-window")]
        self.assertEqual(len(new), 1, calls)
        self.assertIn("-c /work/proj", new[0])
        self.assertIn("-n reviewer", new[0])
        self.assertIn("-t =proj:", new[0])
        keys = [c for c in calls if c.startswith("send-keys")]
        self.assertEqual(len(keys), 1, keys)
        self.assertRegex(keys[0], r"^send-keys -t %7  \S*/bin/hivemux-claude -n reviewer Enter$")   # wrapper: agent view off


if __name__ == "__main__":
    unittest.main()
