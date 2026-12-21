import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "..", "bin", "hivemux-hook")

# Fake tmux: pane options are files in $FAKE_DIR
FAKE_TMUX = r'''#!/bin/bash
# a call chained with ";" is several commands / ";" 로 이은 호출은 여러 명령
for a in "$@"; do if [ "$a" = ";" ]; then
  seg=(); rest=(); hit=0
  for b in "$@"; do if [ $hit = 0 ] && [ "$b" = ";" ]; then hit=1; elif [ $hit = 0 ]; then seg+=("$b"); else rest+=("$b"); fi; done
  "$0" "${seg[@]}"; exec "$0" "${rest[@]}"
fi; done
d="$FAKE_DIR"
case "$1" in
  set) shift; while [ $# -gt 0 ] && [ "$1" != "-t" ]; do shift; done; name="$3"; val="$4"; printf '%s' "$val" > "$d/opt_$name" ;;
  show) shift; name="${@: -1}"; [ -f "$d/opt_$name" ] && cat "$d/opt_$name" ;;
  display)
    for a in "$@"; do
      [ "$a" = '#{pane_pid}' ] && echo "$PANE_SHELL_PID"
    done ;;
esac
exit 0
'''

FAKE_PS = r'''#!/bin/bash
case "$*" in
  *pid=,ppid=*) echo "$PPID $PANE_SHELL_PID" ;;
  *ppid=*) echo "$PANE_SHELL_PID" ;;
  *comm=*|*args=*) echo claude ;;
esac
exit 0
'''

# Stands in for bin/hivemux-account: records that the hook asked it to move work off the subscription
FAKE_ACCOUNT = '#!/bin/bash\necho "$@" >> "$FAKE_DIR/account_calls"\n'


class EarlyMoveAt95Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bin = os.path.join(self.tmp.name, "bin")
        os.mkdir(self.bin)
        for name, body in (("tmux", FAKE_TMUX), ("ps", FAKE_PS)):
            self.put(self.bin, name, body)
        # the hook finds hivemux-account next to itself
        self.hook_dir = os.path.join(self.tmp.name, "hookbin")
        os.mkdir(self.hook_dir)
        shutil.copy(HOOK, os.path.join(self.hook_dir, "hivemux-hook"))
        self.put(self.hook_dir, "hivemux-account", FAKE_ACCOUNT)

    @staticmethod
    def put(d, name, body):
        p = os.path.join(d, name)
        with open(p, "w") as f:
            f.write(body)
        os.chmod(p, 0o755)

    def stop_with(self, week, five_hours):
        # the figures as a Claude on this account last wrote them: <week %> <resets> <5h %> <resets> <read at>
        d = os.path.join(self.tmp.name, "data", "hivemux", "limits")
        os.makedirs(d)
        with open(os.path.join(d, "default.tsv"), "w") as f:
            f.write("\t".join([week, "2099-01-01T00:00:00Z", five_hours, "2099-01-01T00:00:00Z", "0"]) + "\n")
        env = dict(os.environ)
        env.update({
            "PATH": self.bin + os.pathsep + env.get("PATH", ""),
            "FAKE_DIR": self.tmp.name,
            "TMUX": "x,1,0",
            "TMUX_PANE": "%1",
            "PANE_SHELL_PID": str(os.getpid()),
            "TMPDIR": self.tmp.name,
            "HOME": self.tmp.name,
            "XDG_DATA_HOME": os.path.join(self.tmp.name, "data"),
        })
        env.pop("HIVEMUX_CLAUDE", None)
        env.pop("HIVEMUX_SDK", None)
        env.pop("CLAUDE_CONFIG_DIR", None)   # a session started by hivemux has it: the hook would look for that account's limits file
        data = json.dumps({"session_id": "s1", "cwd": "/proj"})
        subprocess.run(["bash", os.path.join(self.hook_dir, "hivemux-hook"), "Stop"],
                       input=data.encode(), env=env, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=60)

    def calls(self, wait):
        p = os.path.join(self.tmp.name, "account_calls")
        end = time.time() + wait
        while time.time() < end:
            if os.path.exists(p) and os.path.getsize(p):
                break
            time.sleep(0.05)
        try:
            with open(p) as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def test_week_at_95_starts_the_early_move(self):
        self.stop_with("95", "10")
        self.assertEqual(self.calls(10).strip(), "early %1")

    def test_five_hours_at_95_starts_the_early_move(self):
        self.stop_with("10", "95")
        self.assertEqual(self.calls(10).strip(), "early %1")

    def test_below_95_does_nothing(self):
        self.stop_with("94.9", "94.9")
        self.assertEqual(self.calls(1.5), "")


if __name__ == "__main__":
    unittest.main()
