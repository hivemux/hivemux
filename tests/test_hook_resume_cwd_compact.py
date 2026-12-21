import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "..", "bin", "hivemux-hook")

# A fake tmux that keeps pane options as files in $FAKE_DIR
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
  display) for a in "$@"; do [ "$a" = '#{pane_pid}' ] && echo "$PANE_SHELL_PID"; done ;;
esac
exit 0
'''

# A fake ps: the hook only wants to know it runs below the pane's shell
FAKE_PS = r'''#!/bin/bash
case "$*" in
  *pid=,ppid=*) echo "$PPID $PANE_SHELL_PID" ;;
  *ppid=*) echo "$PANE_SHELL_PID" ;;
  *comm=*|*args=*) echo claude ;;
esac
exit 0
'''


class HookResumeCwdTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bin = os.path.join(self.tmp.name, "bin")
        os.mkdir(self.bin)
        for name, body in (("tmux", FAKE_TMUX), ("ps", FAKE_PS)):
            with open(os.path.join(self.bin, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(self.bin, name), 0o755)

    def opt(self, name):
        try:
            with open(os.path.join(self.tmp.name, "opt_" + name)) as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def session_start(self, cwd, source):
        env = dict(os.environ)
        env.update({
            "PATH": self.bin + os.pathsep + env.get("PATH", ""),
            "FAKE_DIR": self.tmp.name,
            "TMUX": "x,1,0",
            "TMUX_PANE": "%1",
            "PANE_SHELL_PID": str(os.getpid()),
            "TMPDIR": self.tmp.name,
        })
        env.pop("HIVEMUX_CLAUDE", None)
        data = json.dumps({"session_id": "s1", "cwd": cwd, "source": source})
        subprocess.run(["bash", HOOK, "SessionStart"], input=data.encode(), env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

    def test_compact_and_clear_keep_start_folder(self):
        self.session_start("/proj", "startup")
        self.assertEqual(self.opt("@claude_cwd"), "/proj")
        for source in ("compact", "clear"):
            self.session_start("/proj/.worktrees/deep", source)
            self.assertEqual(self.opt("@claude_cwd"), "/proj", source)
            self.assertEqual(self.opt("@claude_pwd"), "/proj/.worktrees/deep", source)

    def test_resume_moves_to_new_folder(self):
        self.session_start("/proj", "startup")
        self.session_start("/other", "resume")
        self.assertEqual(self.opt("@claude_cwd"), "/other")


if __name__ == "__main__":
    unittest.main()
