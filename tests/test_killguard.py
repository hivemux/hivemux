"""bin/hivemux-killguard through bin/hivemux-hook: a kill that reaches far more than meant is refused before it runs,
for any Claude (no tmux needed: subagents, claude -p). 12-19 20:00 `pkill -9 -f "build-(a|base)/index.js" -P 1`
killed every Claude, Chrome tab and Slack helper: macOS pkill read -P and 1 as more patterns."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import subprocess
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
ENV = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "HIVEMUX_CLAUDE")}

INCIDENT = ('kill $(cat /tmp/t2088-sb.pid) $(cat /tmp/t2088-sa.pid); sleep 2; '
            'pkill -9 -f "build-(a|base)/index.js" -P 1 2>/dev/null; pgrep -fl "serve.mjs|build-(a|base)/index" | cut -c1-70')
DENY = [
    INCIDENT,
    'pkill -f "build-base/index.js" -P $(cat /tmp/t2088-sb.pid) 2>/dev/null',
    'kill $(pgrep -f x -P 1)',
    'pkill -f "hivemux-office serve" -n',
    'pkill node', 'pkill -f claude', 'pkill -9 -f .', 'pkill -f "npm run dev"', 'sudo pkill -9 -f tmux',
    'cd /x && pkill -f "a" "b"', 'pkill -u esteban',
    'killall node', 'killall "Google Chrome"', 'kill -9 -1', 'kill -- -1',
    # $(...) / backticks no longer switch the check off; sh -c and eval are read (QA 12-19)
    'pkill -9 -f "$(pwd)/build/index.js" -P 1', 'echo "at $(date)"; pkill -9 node', 'pkill -9 -f $(pwd)/b.js -P 1',
    'echo "$(pkill -9 node)"', 'echo "`killall node`"', 'x=$(echo "$(date)"); pkill -f claude',
    'bash -c "pkill -9 node"', "sh -c 'pkill -f node'", 'bash -lc "cd /x && killall node"', 'sudo sh -c "kill -9 -1"',
    'bash -o pipefail -c "pkill node"', 'eval "pkill -9 node"',
    'timeout 5 pkill -9 node', 'gtimeout -k 2 5 killall node', 'nice -n 5 pkill -f claude', 'echo x | xargs -n 1 pkill -f',
    'sudo -u root kill -9 -1',
]
ALLOW = [
    'pkill -P 123 -f "build-a/index.js"', 'pkill -9 -P 1 -f "build-(a|base)/index.js"', 'pkill -P $(cat /tmp/x.pid) 2>/dev/null',
    'pkill -f "/Users/me/work/chrome-"', 'pgrep -f -- "--app=http://127.0.0.1:47399"',
    'kill 123 456', 'kill -1 123', 'kill -9 87616 87617', 'pgrep -fl "serve.mjs|build-(a|b|c)/index" | cut -c1-80',
    # text that only mentions such a command
    'hivemux team send lead "pkill -9 -f \\"build-(a|base)/index.js\\" -P 1 killed all"',
    "grep -rl 'pkill -9 -f x -P 1' ~/.claude/projects",
    "python3 - <<'EOF'\npkill -9 -f x -P 1\nkillall node\nEOF\necho ok",
    'git commit -m "fix\npkill -f x -P 1 was bad"',
    'ls; echo "unbalanced', 'npm test',
    'kill $(cat /tmp/x.pid)', 'echo "at $(date)"; pkill -f "/Users/me/proj/server.js"', 'kill `cat /tmp/x.pid`',
    'pkill -f "$HOME/proj/server.js"', 'bash -c "npm test"', 'bash script.sh pkill', 'sh -c \'echo "pkill node"\'',
    'echo $((1 + 2)); kill 123',
    'timeout 5 pkill -f "/Users/me/proj/server.js"', 'nice -n 5 npm test',
]


def hook(cmd, tool="Bash"):
    d = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"command": cmd}, "session_id": "t"}
    r = subprocess.run([os.path.join(BIN, "hivemux-hook"), "PreToolUse"], input=json.dumps(d), capture_output=True,
                       text=True, env=ENV, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


class KillGuard(unittest.TestCase):
    def test_incident_refused_without_tmux(self):
        out = json.loads(hook(INCIDENT))["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("-P", out["permissionDecisionReason"])
        self.assertIn("BEFORE the pattern", out["permissionDecisionReason"])

    def test_deny(self):
        for c in DENY:
            with self.subTest(c=c):
                self.assertIn('"deny"', hook(c))

    def test_allow(self):
        for c in ALLOW:
            with self.subTest(c=c):
                self.assertEqual(hook(c), "")

    def test_other_tools_pass(self):
        self.assertEqual(hook("pkill node", tool="Write"), "")

    def test_rule_for_every_claude(self):
        src = open(os.path.join(BIN, "hivemux-team"), encoding="utf-8").read()
        self.assertIn("WORKTREE_RULE, KILL_RULE", src)


if __name__ == "__main__":
    unittest.main()
