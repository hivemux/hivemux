import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
os.environ["HIVEMUX_LANG"] = "en"
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view_board", os.path.join(BIN, "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)

# stand-in tmux: logs every call, answers the session and window of the clicked pane
FAKE = r'''#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_LOG"
case "$1" in
  display)
    case "$4" in %7) s=proj-a; w=@3 ;; *) s=other; w=@0 ;; esac
    case "$5" in *session_name*) echo "$s" ;; *window_id*) echo "$w" ;; esac ;;
esac
exit 0
'''


def pane(pid, state, at):
    return {"pane_id": pid, "@claude_state": state, "@claude_state_at": str(at)}


class PickupBoardTest(unittest.TestCase):
    def test_badges_show_waiting_and_done_and_click_goes_there(self):
        items = [pane("%5", "run", 1), pane("%7", "wait", 100), pane("%9", "done", 50), pane("%11", "idle", 1)]
        text, _ = sv.board(items, 1000, False)
        ranges = re.findall(r"#\[range=user\|(\w+)\]", text)
        # the waiting task (badge 2) comes first, then the finished one (badge 3); running/idle are not on it
        self.assertEqual(ranges, ["hm7", "hm9"])
        plain = re.sub(r"#\[[^\]]*\]", "", text)
        self.assertEqual(plain.split(), ["2", "3"])

        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            log = os.path.join(d, "log")
            open(log, "w").close()
            env = dict(os.environ, PATH=d + os.pathsep + os.environ.get("PATH", ""),
                       FAKE_LOG=log, HOME=d, XDG_DATA_HOME=d, HIVEMUX_LANG="en")
            # what MouseDown1Status runs for a click on the first badge
            r = subprocess.run(["bash", os.path.join(BIN, "hivemux-agents"), "go", ranges[0], "client1"],
                               env=env, capture_output=True, text=True, timeout=60)
            with open(log) as f:
                calls = f.read().splitlines()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("switch-client -c client1 -t =proj-a", calls)
        self.assertIn("select-window -t @3", calls)
        self.assertIn("select-pane -t %7", calls)


if __name__ == "__main__":
    unittest.main()
