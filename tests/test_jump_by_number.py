import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
AGENTS = os.path.join(HERE, "..", "bin", "hivemux-agents")

# A stand-in tmux: four panes, the 2nd one is a shell (a Claude that quit), so it is not numbered.
# Every call is logged. / 가짜 tmux: 칸 4개, 둘째는 셸이라 번호가 없다. 모든 호출을 기록한다.
FAKE = r'''#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_LOG"
S=$(printf '\037')
row() { printf '%s\n' "$1$S$2$S$3$S$4$S$5$S$6$S$7$S$8$S$9$S${10}$S${11}$S"; }
case "$1" in
  list-panes)
    row %1 alpha 0 claude run 100 s1 1 1 1 claude
    row %9 shelly 0 claude idle 100 s9 0 0 1 zsh
    row %2 beta 0 claude wait 100 s2 0 0 1 claude
    row %3 gamma 1 claude idle 100 s3 0 0 1 claude
    ;;
  display)
    case "$4" in
      %1) s=alpha; w=@5 ;;
      %2) s=beta;  w=@7 ;;
      %3) s=gamma; w=@8 ;;
      *)  s=other; w=@0 ;;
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


class JumpByNumberTest(unittest.TestCase):
    def test_option_2_goes_to_second_claude(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            log = os.path.join(d, "log")
            open(log, "w").close()
            env = dict(os.environ, PATH=d + os.pathsep + os.environ.get("PATH", ""),
                       FAKE_LOG=log, HOME=d, XDG_DATA_HOME=d, HIVEMUX_LANG="en")

            # the board a user sees: each Claude line carries its number and is clickable
            bar = subprocess.run(["bash", AGENTS, "bar"], env=env, capture_output=True,
                                 text=True, timeout=60).stdout
            self.assertIn("#[range=user|2]", bar)
            self.assertIn(" 2 ⏳ beta", bar)
            self.assertNotIn("shelly", bar, "a quit Claude (shell in front) is not numbered")

            # what Option+2 runs (share/hivemux.tmux binds M-2 to this)
            open(log, "w").close()
            r = subprocess.run(["bash", AGENTS, "jump", "2", "client1"], env=env,
                               capture_output=True, text=True, timeout=60)
            with open(log) as f:
                calls = f.read().splitlines()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("switch-client -c client1 -t =beta", calls)
        self.assertIn("select-window -t @7", calls)
        self.assertIn("select-pane -t %2", calls)
        self.assertFalse([c for c in calls if c.startswith("select-pane") and c != "select-pane -t %2"])


if __name__ == "__main__":
    unittest.main()
