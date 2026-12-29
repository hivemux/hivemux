"""Kill guard reads through $(...), backticks, sh -c and eval (QA 12-19)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import subprocess
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
ENV = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "HIVEMUX_CLAUDE")}


def hook(cmd):
    d = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": "t"}
    r = subprocess.run([os.path.join(BIN, "hivemux-hook"), "PreToolUse"], input=json.dumps(d), capture_output=True,
                       text=True, env=ENV, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def denied(cmd):
    out = hook(cmd)
    return bool(out) and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


class KillGuardSubshell(unittest.TestCase):
    def test_denied(self):
        for cmd in ['pkill -9 -f "$(pwd)/x.js" -P 1', 'echo "at $(date)"; pkill -9 node',
                    'bash -c "pkill -9 node"', 'eval "pkill -9 node"']:
            with self.subTest(cmd=cmd):
                self.assertTrue(denied(cmd))

    def test_allowed(self):
        for cmd in ['echo "at $(date)"; pkill -f "/Users/me/proj/server.js"', 'bash -c "npm test"']:
            with self.subTest(cmd=cmd):
                self.assertFalse(denied(cmd))


if __name__ == "__main__":
    unittest.main()
