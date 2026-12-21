import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "..", "bin", "hivemux-hook")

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

FAKE_PS = r'''#!/bin/bash
case "$*" in
  *pid=,ppid=*) echo "$PPID $PANE_SHELL_PID" ;;
  *ppid=*) echo "$PANE_SHELL_PID" ;;
  *comm=*|*args=*) echo claude ;;
esac
exit 0
'''


class SubagentToolCallKeepsWaitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bin = os.path.join(self.tmp.name, "bin")
        os.mkdir(self.bin)
        for name, body in (("tmux", FAKE_TMUX), ("ps", FAKE_PS)):
            p = os.path.join(self.bin, name)
            with open(p, "w") as f:
                f.write(body)
            os.chmod(p, 0o755)

    def opt(self, name):
        try:
            with open(os.path.join(self.tmp.name, "opt_" + name)) as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def fire(self, event, payload):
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
        data = json.dumps(dict({"session_id": "s1", "cwd": "/proj"}, **payload))
        subprocess.run(["bash", HOOK, event], input=data.encode(), env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

    def ask(self):
        self.fire("SessionStart", {"source": "startup"})
        self.fire("PreToolUse", {"tool_name": "AskUserQuestion",
                                 "tool_input": {"question": "ok?"}})
        self.assertEqual(self.opt("@claude_state"), "wait")

    def test_subagent_tool_calls_keep_main_wait(self):
        self.ask()
        self.fire("PreToolUse", {"tool_name": "Read", "agent_id": "a1"})
        self.assertEqual(self.opt("@claude_state"), "wait")
        self.fire("PostToolUse", {"tool_name": "Read", "agent_id": "a1"})
        self.assertEqual(self.opt("@claude_state"), "wait")

    def test_main_tool_call_ends_wait(self):
        self.ask()
        self.fire("PostToolUse", {"tool_name": "AskUserQuestion"})
        self.assertEqual(self.opt("@claude_state"), "run")


if __name__ == "__main__":
    unittest.main()
