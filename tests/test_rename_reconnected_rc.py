import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
RENAME = os.path.join(HERE, "..", "bin", "hivemux-rename")

# A fake tmux: pane options live in files, typed keys are recorded, the screen shows the Remote Control menu
FAKE_TMUX = r'''#!/bin/bash
d="$FAKE_DIR"
case "$1" in
  show)
    for a; do last="$a"; done
    case "$last" in
      @claude_state) echo done ;;
      @*) cat "$d/opt_$last" 2>/dev/null ;;
    esac ;;
  set)
    shift; unset_=0; name=""; val=""
    while [ $# -gt 0 ]; do
      case "$1" in
        -t) shift ;;
        -*u*) unset_=1 ;;
        -*) ;;
        *) if [ -z "$name" ]; then name="$1"; else val="$1"; fi ;;
      esac
      shift
    done
    if [ $unset_ = 1 ]; then rm -f "$d/opt_$name"; else printf '%s' "$val" > "$d/opt_$name"; fi ;;
  send-keys)
    printf '%s\n' "$*" >> "$d/typed" ;;
  capture-pane)
    n_cmd=$(grep -c -- '-l /remote-control$' "$d/typed" 2>/dev/null)
    n_enter=$(grep -c -- ' Enter$' "$d/typed" 2>/dev/null)
    if [ "${n_cmd:-0}" = 1 ] && [ "${n_enter:-0}" = 1 ]; then
      printf '  ❯ Disconnect this session\n    Show QR code\n    Continue\n'
    else
      printf '\n❯ \n'
    fi ;;
  if|if-shell)
    # bin/hivemux_type.py send: `if -F ... ; send-keys ...`, the send-keys after the ';' is what counts
    while [ $# -gt 0 ] && [ "$1" != ";" ]; do shift; done
    [ $# -gt 0 ] && shift && exec "$0" "$@" ;;
  display) case "$*" in *pane_current_command*) echo "%1 claude" ;; esac ;;
  display-message) echo "" ;;
esac
exit 0
'''


class ReconnectedRemoteControlTest(unittest.TestCase):
    def test_new_bridge_session_is_reconnected_with_the_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_ = os.path.join(tmp, "bin")
            os.makedirs(bin_)
            with open(os.path.join(bin_, "tmux"), "w") as f:
                f.write(FAKE_TMUX)
            os.chmod(os.path.join(bin_, "tmux"), 0o755)
            tr = os.path.join(tmp, "s1.jsonl")
            env = dict(os.environ, HOME=tmp, XDG_DATA_HOME=os.path.join(tmp, "data"), FAKE_DIR=tmp,
                       PATH=bin_ + os.pathsep + os.environ.get("PATH", ""))
            env.pop("TMUX", None)

            def stop(bridge):
                with open(tr, "w") as f:
                    f.write(json.dumps({"type": "custom-title", "customTitle": "my-task", "sessionId": "s1"}, separators=(",", ":")) + "\n")
                    f.write(json.dumps({"type": "system", "bridgeSessionId": bridge}, separators=(",", ":")) + "\n")
                subprocess.run(["bash", RENAME, "auto", "%1", "s1", tr], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)

            def typed():
                p = os.path.join(tmp, "typed")
                if not os.path.exists(p):
                    return ""
                with open(p) as fh:
                    return fh.read()

            stop("bridge-A")
            self.assertNotIn("/remote-control", typed())
            stop("bridge-B")
            out = typed()
            self.assertIn("/remote-control my-task", out)


if __name__ == "__main__":
    unittest.main()
