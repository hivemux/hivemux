import tests  # noqa: F401  guard
import os
import subprocess
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-claude")


class AgentViewOff(unittest.TestCase):
    def run_claude(self, **extra):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "fakebin")
            os.makedirs(fake)
            with open(os.path.join(fake, "claude"), "w") as f:
                f.write('#!/bin/bash\necho "view=${CLAUDE_CODE_DISABLE_AGENT_VIEW:-unset}"\n')
            os.chmod(os.path.join(fake, "claude"), 0o755)
            env = {"PATH": fake + ":/usr/bin:/bin", "HOME": d, "XDG_DATA_HOME": os.path.join(d, "data")}
            env.update(extra)
            for k in ("TMUX", "TMUX_PANE"):
                env.pop(k, None)
            return subprocess.run(["bash", BIN], env=env, capture_output=True, text=True, timeout=60), d

    def test_exec_env_disables_agent_view(self):
        r, _ = self.run_claude()
        self.assertEqual(r.stdout.strip(), "view=1", r.stderr)

    def test_knob_allows_it_back(self):
        r, _ = self.run_claude(HIVEMUX_AGENT_VIEW="on")
        self.assertEqual(r.stdout.strip(), "view=unset", r.stderr)

    def test_knob_on_clears_an_inherited_disable(self):
        r, _ = self.run_claude(HIVEMUX_AGENT_VIEW="on", CLAUDE_CODE_DISABLE_AGENT_VIEW="1")
        self.assertEqual(r.stdout.strip(), "view=unset", r.stderr)

    def test_file_knob_allows_it_back(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "data", "hivemux"))
            open(os.path.join(d, "data", "hivemux", "agent-view"), "w").write("on\n")
            fake = os.path.join(d, "fakebin")
            os.makedirs(fake)
            with open(os.path.join(fake, "claude"), "w") as f:
                f.write('#!/bin/bash\necho "view=${CLAUDE_CODE_DISABLE_AGENT_VIEW:-unset}"\n')
            os.chmod(os.path.join(fake, "claude"), 0o755)
            env = {"PATH": fake + ":/usr/bin:/bin", "HOME": d, "XDG_DATA_HOME": os.path.join(d, "data")}
            r = subprocess.run(["bash", BIN], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.stdout.strip(), "view=unset", r.stderr)


if __name__ == "__main__":
    unittest.main()
