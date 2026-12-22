"""The hook asks reap to stamp a subagent's background start, never a main session's, and never a plain command."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, re, shutil, subprocess, tempfile, time, unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-hook")


class AgentBg(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        os.makedirs(os.path.join(self.t, "bin"))
        self.got = os.path.join(self.t, "got")
        with open(os.path.join(self.t, "bin", "hivemux-reap"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {self.got}\n')
        os.chmod(os.path.join(self.t, "bin", "hivemux-reap"), 0o755)
        with open(HOOK) as f:
            fn = re.search(r"^agent_bg\(\) \{.*?^\}", f.read(), re.S | re.M).group(0)
        self.fn = fn.replace('$(dirname "$0")', os.path.join(self.t, "bin"))

    def call(self, which, **fields):
        payload = {"tool_name": "Bash", "tool_use_id": "tu1", "transcript_path": "/x/s.jsonl", "tool_input": {"command": "nohup vite --port 5198 &"}, **fields}
        script = 'JQ=jq; input="$1"; field() { printf "%s" "$input" | "$JQ" -r --arg k "$1" \'.[$k] // empty\'; }\n' + self.fn + f'\nagent_bg {which}\n'
        subprocess.run(["bash", "-c", script, "x", json.dumps(payload)], env=dict(os.environ, TMPDIR=self.t, CLAUDE_PID="4321"))

    def stamped(self):
        for _ in range(40):
            if os.path.exists(self.got):
                break
            time.sleep(0.2)
        return open(self.got).read() if os.path.exists(self.got) else ""

    def test_subagent_background_start_is_stamped_with_its_agent_id(self):
        self.call("pre", agent_id="A1")
        self.call("post", agent_id="A1")
        got = self.stamped()
        self.assertRegex(got, r"^stamp 4321 A1 /x/s\.jsonl \d+ nohup vite --port 5198 &")

    def test_main_session_and_plain_commands_are_not(self):
        self.call("pre")
        self.call("post")
        self.call("pre", agent_id="A1", tool_input={"command": "ls"})
        self.call("post", agent_id="A1", tool_input={"command": "ls"})
        time.sleep(3.5)
        self.assertEqual(self.stamped(), "")

    def test_redirects_and_and_are_not_a_background_start_but_a_failed_tool_drops_its_note(self):
        for cmd in ("cargo test 2>&1 | tail -5", "cd x && make", "make &> out.log"):
            self.call("pre", agent_id="A1", tool_input={"command": cmd})
            self.call("post", agent_id="A1", tool_input={"command": cmd})
        time.sleep(3.5)
        self.assertEqual(self.stamped(), "")
        self.call("pre", agent_id="A1")
        d = os.path.join(self.t, f"hivemux-{os.getuid()}-agentproc")
        self.assertTrue(os.path.exists(os.path.join(d, "tu1")))
        self.call("fail", agent_id="A1")
        self.assertFalse(os.path.exists(os.path.join(d, "tu1")))

    def test_without_a_claude_pid_nothing_is_stamped(self):
        script = 'JQ=jq; input="$1"; field() { printf "%s" "$input" | "$JQ" -r --arg k "$1" \'.[$k] // empty\'; }\n' + self.fn + '\nagent_bg pre; agent_bg post\n'
        payload = {"tool_name": "Bash", "tool_use_id": "tu1", "agent_id": "A1", "tool_input": {"command": "nohup x &"}}
        subprocess.run(["bash", "-c", script, "x", json.dumps(payload)], env={k: v for k, v in dict(os.environ, TMPDIR=self.t).items() if k != "CLAUDE_PID"})
        time.sleep(3.5)
        self.assertEqual(self.stamped(), "")


if __name__ == "__main__":
    unittest.main()
