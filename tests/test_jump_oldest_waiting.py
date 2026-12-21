import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
AGENTS = os.path.join(HERE, "..", "bin", "hivemux-agents")
TMUX_CONF = os.path.join(HERE, "..", "share", "hivemux.tmux")

# A stand-in tmux: Claudes in %1 (done since 10, oldest of all), %2 (waiting since 300),
# %3 (waiting since 100 = longest), %4 (waiting since 200).
FAKE = r'''#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_LOG"
S=$(printf '\037')
row() { printf '%s\n' "$1$S$2$S$3$S$4$S$5$S$6$S$7$S$8$S$9$S${10}$S${11}$S"; }
case "$1" in
  list-panes)
    row %1 alpha 0 claude done 10 s1 0 0 1 claude
    row %2 beta 0 claude wait 300 s2 0 0 1 claude
    row %3 gamma 0 claude wait 100 s3 0 0 1 claude
    row %4 delta 0 claude wait 200 s4 0 0 1 claude
    ;;
  display)
    case "$4" in
      %1) s=alpha; w=@1 ;;
      %2) s=beta;  w=@2 ;;
      %3) s=gamma; w=@3 ;;
      %4) s=delta; w=@4 ;;
    esac
    case "$5" in
      *session_name*) echo "$s" ;;
      *window_id*) echo "$w" ;;
    esac
    ;;
  show) echo "" ;;
esac
exit 0
'''


class JumpOldestWaitingTest(unittest.TestCase):
    def test_option_0_goes_to_longest_waiting_claude(self):
        # Option+0 is bound to `hivemux-agents next` in the tmux config
        with open(TMUX_CONF, encoding="utf-8") as f:
            self.assertTrue([l for l in f if l.startswith("bind -n M-0 ") and "hivemux-agents next" in l])

        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            log = os.path.join(d, "log")
            open(log, "w").close()
            env = dict(os.environ, PATH=d + os.pathsep + os.environ.get("PATH", ""),
                       FAKE_LOG=log, HOME=d, XDG_DATA_HOME=d, HIVEMUX_LANG="en")
            r = subprocess.run(["bash", AGENTS, "next", "client1"], env=env,
                               capture_output=True, text=True, timeout=60)
            with open(log) as f:
                calls = f.read().splitlines()
        self.assertEqual(r.returncode, 0, r.stderr)
        # the waiting one since 100 wins, not the older finished one nor the other waiters
        self.assertIn("switch-client -c client1 -t =gamma", calls)
        self.assertIn("select-window -t @3", calls)
        self.assertIn("select-pane -t %3", calls)
        self.assertEqual([c for c in calls if c.startswith("select-pane")], ["select-pane -t %3"])


if __name__ == "__main__":
    unittest.main()
